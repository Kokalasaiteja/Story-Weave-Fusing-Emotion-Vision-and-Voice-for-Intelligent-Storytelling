import json
import os
import re
import sys

INITIAL_RELEASE_BUILD = 1
GITHUB_RAW_MEDIA_BASE = (
    "https://github.com/Kokalasaiteja/"
    "Story-Weave-Fusing-Emotion-Vision-and-Voice-for-Intelligent-Storytelling/"
    "raw/main/Story_Weave_Web/media"
)


def _parse_semver(ver_str):
    m = re.match(r'^v?(\d+)\.(\d+)\.(\d+)', (ver_str or '').strip())
    if not m:
        return (1, 0, 0)
    return (int(m.group(1)), int(m.group(2)), int(m.group(3)))


def step_version(ver_str, bump_type='patch'):
    major, minor, patch = _parse_semver(ver_str)
    bump = (bump_type or 'patch').strip().lower()
    if bump == 'major':
        return f"{major + 1}.0.0"
    if bump == 'minor':
        return f"{major}.{minor + 1}.0"
    return f"{major}.{minor}.{patch + 1}"


def detect_bump_type(commit_message=None, release_type=None):
    explicit = (release_type if release_type is not None else os.environ.get('RELEASE_TYPE', '')).strip().lower()
    if explicit in ('major', 'minor', 'patch'):
        return explicit

    msg = (commit_message if commit_message is not None else os.environ.get('COMMIT_MESSAGE', '')).strip()
    if not msg:
        return 'patch'

    if (
        re.search(r'\bBREAKING[ -]CHANGE\s*:', msg, re.IGNORECASE)
        or re.search(r'\[major\]|#major', msg, re.IGNORECASE)
        or re.match(r'^[a-zA-Z]+(?:\([^)]+\))?!:', msg)
    ):
        return 'major'

    if (
        re.search(r'\[minor\]|#minor', msg, re.IGNORECASE)
        or re.match(r'^feat(?:\([^)]+\))?:', msg, re.IGNORECASE)
    ):
        return 'minor'

    return 'patch'


def _read_pubspec_version(base_dir):
    pubspec_path = os.path.join(base_dir, 'Story_Weave_Mobile_app', 'pubspec.yaml')
    version_name = '1.0.0'
    build_number = INITIAL_RELEASE_BUILD
    if os.path.exists(pubspec_path):
        with open(pubspec_path, 'r', encoding='utf-8') as f:
            for line in f:
                m = re.match(r'^\s*version:\s*([0-9]+\.[0-9]+\.[0-9]+)(?:\+([0-9]+))?', line)
                if m:
                    version_name = m.group(1)
                    if m.group(2):
                        build_number = int(m.group(2))
                    break
    return version_name, build_number


def resolve_release_version(base_dir, run_number=None, release_type=None, commit_message=None):
    pub_ver, pub_build = _read_pubspec_version(base_dir)
    manifest_path = os.path.join(base_dir, 'Story_Weave_Web', 'media', 'app_version.json')

    current_build = run_number if run_number is not None else pub_build
    env_build = os.environ.get('APK_BUILD_NUMBER', '').strip()
    if run_number is None and env_build.isdigit():
        current_build = int(env_build)

    env_ver = os.environ.get('APK_VERSION_NAME', '').strip()
    if env_ver:
        return env_ver.lstrip('v'), current_build

    prev_ver = None
    prev_build = 0
    if os.path.exists(manifest_path):
        try:
            with open(manifest_path, 'r', encoding='utf-8') as f:
                loaded = json.load(f)
            if isinstance(loaded, dict):
                prev_ver = loaded.get('latest_version')
                prev_build = int(loaded.get('latest_build_number') or 0)
        except Exception:
            prev_ver = None
            prev_build = 0

    if prev_ver:
        bump = detect_bump_type(commit_message=commit_message, release_type=release_type)
        stepped = step_version(prev_ver, bump_type=bump)
        final_tuple = max(_parse_semver(stepped), _parse_semver(pub_ver))
        next_build = max(current_build, prev_build + 1)
        return f"{final_tuple[0]}.{final_tuple[1]}.{final_tuple[2]}", next_build

    return pub_ver, max(current_build, 1)


def get_apk_sizes():
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    media_dir = os.path.join(base_dir, 'Story_Weave_Web', 'media')

    apks = {
        'universal': 'app-release.apk',
        'arm64': 'app-arm64-v8a-release.apk',
        'arm32': 'app-armeabi-v7a-release.apk',
        'x86_64': 'app-x86_64-release.apk',
    }

    sizes = {}
    for key, filename in apks.items():
        path = os.path.join(media_dir, filename)
        if os.path.exists(path):
            size_mb = os.path.getsize(path) / 1000000.0
            sizes[key] = f"{size_mb:.1f} MB"
        else:
            sizes[key] = None
    return sizes


def update_files():
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sizes = get_apk_sizes()
    print(f"Calculated APK sizes: {sizes}")

    if not sizes['universal']:
        print("APKs not found in Story_Weave_Web/media, skipping.")
        return

    # 1. Update root README.md APK size badges/table
    readme_path = os.path.join(base_dir, 'README.md')
    if os.path.exists(readme_path):
        with open(readme_path, 'r', encoding='utf-8') as f:
            content = f.read()

        if sizes['arm64']:
            content = re.sub(
                r'(\|\s*\*\*ARM64 \(Modern\)\*\*\s*\|\s*`arm64-v8a`\s*\|\s*\*\*)[^*]+(\*\*)',
                rf'\g<1>{sizes["arm64"]}\g<2>',
                content,
            )
        if sizes['arm32']:
            content = re.sub(
                r'(\|\s*\*\*ARMv7a \(32-bit\)\*\*\s*\|\s*`armeabi-v7a`\s*\|\s*\*\*)[^*]+(\*\*)',
                rf'\g<1>{sizes["arm32"]}\g<2>',
                content,
            )
        if sizes['x86_64']:
            content = re.sub(
                r'(\|\s*\*\*x86_64 \(Emulators\)\*\*\s*\|\s*`x86_64`\s*\|\s*\*\*)[^*]+(\*\*)',
                rf'\g<1>{sizes["x86_64"]}\g<2>',
                content,
            )
        if sizes['universal']:
            content = re.sub(
                r'(\|\s*\*\*Universal Fat APK\*\*\s*\|\s*All ABIs\s*\|\s*\*\*)[^*]+(\*\*)',
                rf'\g<1>{sizes["universal"]}\g<2>',
                content,
            )

        with open(readme_path, 'w', encoding='utf-8') as f:
            f.write(content)
        print("Updated root README.md successfully.")

    # 2. Update Story_Weave_Web/media/app_version.json for mobile in-app update notifications
    version_name, build_number = resolve_release_version(base_dir)
    release_notes = os.environ.get(
        'APK_RELEASE_NOTES',
        'Improved unique story characters, two-way Web & Mobile story sync, mobile UI responsiveness, and automatic APK update alerts.',
    ).strip()

    version_manifest_path = os.path.join(base_dir, 'Story_Weave_Web', 'media', 'app_version.json')
    manifest = {
        'latest_version': version_name,
        'latest_build_number': build_number,
        'version_display': f'v{version_name}',
        'arm64_apk_path': '/download-apk/app-arm64-v8a-release.apk',
        'universal_apk_path': '/download-apk/app-release.apk',
        'armeabi_apk_path': '/download-apk/app-armeabi-v7a-release.apk',
        'x86_64_apk_path': '/download-apk/app-x86_64-release.apk',
        'arm64_apk_url': f'{GITHUB_RAW_MEDIA_BASE}/app-arm64-v8a-release.apk',
        'universal_apk_url': f'{GITHUB_RAW_MEDIA_BASE}/app-release.apk',
        'armeabi_apk_url': f'{GITHUB_RAW_MEDIA_BASE}/app-armeabi-v7a-release.apk',
        'x86_64_apk_url': f'{GITHUB_RAW_MEDIA_BASE}/app-x86_64-release.apk',
        'arm64_size': sizes.get('arm64') or '',
        'universal_size': sizes.get('universal') or '',
        'armeabi_size': sizes.get('arm32') or '',
        'x86_64_size': sizes.get('x86_64') or '',
        'release_notes': release_notes,
    }
    with open(version_manifest_path, 'w', encoding='utf-8') as f:
        json.dump(manifest, f, indent=2)
    print(f"Updated app_version.json successfully: {manifest['version_display']} (build {build_number})")


if __name__ == '__main__':
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if '--resolve-version' in sys.argv:
        run_arg = os.environ.get('GITHUB_RUN_NUMBER', '').strip()
        run_num = int(run_arg) if run_arg.isdigit() else None
        ver, bld = resolve_release_version(base_dir, run_number=run_num)
        print(f"version_name={ver}")
        print(f"build_number={bld}")
    else:
        update_files()
