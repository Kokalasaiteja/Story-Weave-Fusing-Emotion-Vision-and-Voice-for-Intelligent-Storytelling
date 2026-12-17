import asyncio
import concurrent.futures
import hashlib
import json
import os
import re
import threading
import time
import tomllib
import urllib.parse
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests

try:
    from google import genai
    from google.genai import errors as genai_errors
    HAVE_GENAI = True
except ImportError:
    genai = None
    genai_errors = None
    HAVE_GENAI = False

try:
    import edge_tts
    HAVE_EDGE_TTS = True
except ImportError:
    edge_tts = None
    HAVE_EDGE_TTS = False

try:
    from gtts import gTTS
    HAVE_GTTS = True
except ImportError:
    gTTS = None
    HAVE_GTTS = False

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.environ.get("STORY_DATA_DIR") or (BASE_DIR / "data"))
MEDIA_DIR = Path(os.environ.get("STORY_MEDIA_DIR") or (BASE_DIR / "media"))
STATIC_DIR = BASE_DIR / "static"
STORIES_FILE = DATA_DIR / "saved_stories.json"
SECRETS_FILE = BASE_DIR / ".streamlit" / "secrets.toml"

DATA_DIR.mkdir(parents=True, exist_ok=True)
MEDIA_DIR.mkdir(parents=True, exist_ok=True)
STATIC_DIR.mkdir(parents=True, exist_ok=True)

_STORE_LOCK = threading.Lock()
GEMINI_MODEL = "gemini-4-hydrogen"
DEFAULT_EDGE_TTS_VOICE = "te-IN-MohanNeural"
FALLBACK_EDGE_TTS_VOICE = "en-IN-PrabhatNeural"
_RUNTIME_SECRETS: Any = None


def set_runtime_secrets(secrets_obj: Any) -> None:
    global _RUNTIME_SECRETS
    _RUNTIME_SECRETS = secrets_obj

DEFAULT_STORIES: List[Dict[str, Any]] = [
    {
        "id": "story_rbc_wbc",
        "title": "RBC and WBC: Defenders of the Pulse",
        "genre": "Science",
        "concept": "Explain how red and white blood cells protect the human body in an engaging story.",
        "story": """Title:
RBC and WBC: Defenders of the Pulse

Genre:
Science

Concept:
How red and white blood cells protect the human body with courage and harmony.

Characters:
1. Ruby: A swift crimson voyager transporting life-giving oxygen.
2. Warren: A brave immune sentinel shielding the bloodstream.

Introduction:
Deep within the warm rivers of the human bloodstream, billions of tiny sentinels journeyed without pause. Among them, Ruby spun gracefully through the glowing arteries.

Story:
With each heartbeat, Ruby carried her golden cargo of oxygen to thirsty tissue cells. Suddenly, an alarm echoed across the vascular banks—dust microbes had slipped through a surface scratch! Ruby paused in alarm, but Warren stepped forward with calm resolve, expanding his luminous white pseudopods. With steady courage, Warren engulfed the invaders, neutralizing the threat into harmless mist. Ruby smiled warmly, delivering healing oxygen to repair the boundary. Together, hand in hand, the red voyager and white defender kept the rhythm of life beating strong.

Conclusion:
United by duty and harmony, the microscopic heroes returned to their ceaseless patrol, proud protectors of the human pulse.""",
        "visual_prompt": "Cinematic digital painting of a glowing red blood cell and white blood cell defender floating in bioluminescent fluid, 8k resolution, volumetric lighting.",
        "image_url": "https://image.pollinations.ai/prompt/Cinematic%20digital%20painting%20of%20a%20glowing%20red%20blood%20cell%20and%20white%20blood%20cell%20defender%20bioluminescent%208k?width=512&height=512&seed=42",
        "audio_url": None,
        "created_at": "2026-10-21T17:30:00",
        "updated_at": "2026-10-21T17:30:00",
        "source": "preset",
    },
    {
        "id": "story_clockwork",
        "title": "The Clockwork Forest",
        "genre": "Fantasy",
        "concept": "A young tinkerer discovers trees made of brass and amber that chime in the morning breeze.",
        "story": """Title:
The Clockwork Forest

Genre:
Fantasy

Concept:
A harmony between mechanical artistry and living ancient nature.

Characters:
1. Tessa: An inventive apprentice with a golden pocket wrench.
2. Bramble: A gentle amber-eyed brass owl who reads the winds.

Introduction:
At the edge of the Whispering Ridge, the leaves did not rustle; they chimed. Tessa held her breath as she stepped beneath the brass boughs of the Clockwork Forest.

Story:
Every branch was spun from polished bronze and warm copper, linked by smooth emerald gears that turned in rhythm with the subterranean waterfalls. High on a silver willow, Bramble the owl clicked his beak and fluttered down. 'The sunspring is overwound,' Bramble hooted with melodic resonance. Tessa stepped forward, spotting a trapped crystal pebble between the master gear teeth. Gently aligning her golden wrench, she eased the gear into free rotation. A luminous beam of sunlight struck the grove, setting thousands of brass leaves chiming in joyous symphony.

Conclusion:
With gears spinning in peaceful balance, Tessa knew that magic and machinery could live as one heart.""",
        "visual_prompt": "Enchanted forest with brass and copper mechanical trees, glowing amber leaves, clockwork owl, cinematic 8k render, soft ethereal lighting.",
        "image_url": "https://image.pollinations.ai/prompt/Enchanted%20forest%20with%20brass%20mechanical%20trees%20glowing%20amber%20leaves%20clockwork%20owl%20cinematic%208k?width=512&height=512&seed=88",
        "audio_url": None,
        "created_at": "2026-10-21T17:32:00",
        "updated_at": "2026-10-21T17:32:00",
        "source": "preset",
    },
]

# Genre-specific character pools so fallback stories never reuse the same names across different titles.
GENRE_CHARACTER_POOLS: Dict[str, List[Tuple[Tuple[str, str], Tuple[str, str], str]]] = {
    "Science": [
        (("Dr. Nadia", "a curious biochemist mapping hidden cellular pathways"), ("pip", "a quick-thinking micro-drone built to trace energy pulses"), "a sunlit research dome humming with glass instruments"),
        (("Aarav", "a young marine biologist listening to reef acoustics"), ("Coralie", "an observant oceanographer who sketches currents"), "a glowing tidal laboratory overlooking a coral bay"),
        (("Dr. Kenji", "a patient physicist studying magnetic aurora waves"), ("Sana", "an inventive engineer calibrating solar sails"), "a high-altitude observatory beneath shimmering skies"),
        (("Mira", "a botanist decoding how ancient roots share nutrients"), ("Theo", "a soil ecologist who follows underground mycelium trails"), "a misty glasshouse filled with bioluminescent ferns"),
        (("Caleb", "a curious young astronomer tracking comet dust"), ("Priya", "a sharp robotics designer with a pocket spectroscope"), "a rooftop star-deck buzzing with quiet telemetry"),
        (("Hana", "a dedicated immunologist watching microscopic defenses"), ("Rohan", "a steady lab navigator guiding nutrient streams"), "the luminous micro-world of living channels"),
    ],
    "Fantasy": [
        (("Rowan", "a lantern-maker's apprentice who catches stray sparks"), ("Sylvi", "a silver-winged fox who remembers forgotten paths"), "a mossy valley where lanterns float like fireflies"),
        (("Tamsin", "a mapmaker whose ink shimmers in moonlight"), ("Corvus", "a gentle clockwork raven with a brass compass"), "an ancient library built inside a hollow redwood"),
        (("Kaelen", "a glassblower shaping bells that hold echoes"), ("Nimue", "a river sprite tending crystal stepping-stones"), "a misty canyon where waterfalls sing in harmony"),
        (("Bryn", "a young herbalist brewing warm starlight tea"), ("Pippin", "a stone gargoyle who prefers gardening to guarding"), "a hidden courtyard atop cloud-wrapped cliffs"),
        (("Elodie", "a sky-weaver mending torn aurora ribbons"), ("Garrick", "a soft-spoken cloud-bear carrying spools of light"), "the floating islands above the velvet horizon"),
        (("Soren", "a young baker whose loaves glow with gentle warmth"), ("Faye", "a mischievous breeze spirit carrying mountain scents"), "a cobblestone village nestled beside singing pines"),
    ],
    "Education": [
        (("Ananya", "a thoughtful student who turns big questions into sketches"), ("Kabir", "a hands-on builder who tests every idea with paper and string"), "a bright workshop classroom full of wooden gears and books"),
        (("Mateo", "a young historian collecting neighborhood stories"), ("Zoe", "a curious reporter carrying a worn notebook"), "a sunlit community museum with brass magnifying glasses"),
        (("Noor", "a math puzzle enthusiast who spots patterns everywhere"), ("Samir", "a patient coder translating patterns into music"), "a quiet study corner overlooking a botanical garden"),
        (("Clara", "a young geologist collecting river pebbles"), ("Devon", "an amateur cartographer drawing contour maps"), "a winding canyon trail etched with ancient stone layers"),
        (("Lina", "an aspiring architect designing treehouse bridges"), ("Omar", "a clever carpenter measuring angles with chalk"), "a sunny courtyard strewn with blueprints and cedar planks"),
        (("Toby", "a young gardener tracking rainfall and seeds"), ("Meera", "a budding meteorologist watching cloud shapes"), "a school greenhouse bursting with seedlings"),
    ],
    "Mythology": [
        (("Arjun", "a fearless flute-player whose melody calms tempests"), ("Tara", "a steadfast guardian carrying a bronze sun-mirror"), "a marble sanctuary perched above mist-veiled peaks"),
        (("Kassandra", "a weaver of golden tapestries that foretell seasons"), ("Nikos", "a swift messenger wearing winged sandals of copper"), "an olive-lined ridge overlooking the sapphire sea"),
        (("Eir", "a quiet healer gathering dew from sacred ash leaves"), ("Fenrir", "a noble silver wolf bound by an oath of peace"), "a frost-kissed fjord lit by emerald northern lights"),
        (("Sol", "a humble torchbearer guarding the dawn ember"), ("Veda", "a wise scribe reading constellations on clay tablets"), "an ancient sandstone temple beneath desert stars"),
        (("Kiran", "a young charioteer racing the monsoon winds"), ("Nila", "a lotus-keeper guiding lost travelers across waters"), "a tranquil temple lake glowing with floating lamps"),
        (("Idris", "a mountain smith forging shields from fallen starlight"), ("Freya", "a falcon-keeper who knows every summit trail"), "the echoing anvil halls beneath snow-crowned spires"),
    ],
    "Sci-Fi": [
        (("Zara", "a starship navigator reading pulse-beacons across nebulae"), ("Kip", "a cheerful repair bot fluent in whistling signals"), "an orbital conservatory drifting beside Saturn's rings"),
        (("Tariq", "a terraforming botanist coaxing blooms on red dust"), ("Juno", "a rover pilot mapping subterranean ice caves"), "a sunlit glass biodome on the rim of a Martian crater"),
        (("Vesper", "a signal linguist decoding whale-like deep-space songs"), ("Milo", "a zero-gravity gardener tending floating citrus trees"), "a quiet deep-space relay station bathed in starlight"),
        (("Nadia", "a solar-array climber keeping orbital mirrors aligned"), ("Dex", "an AI archivist who speaks in gentle riddles"), "a gleaming ring-habitat curving across a blue planet"),
        (("Rafi", "a cryo-ship engineer awakening a peaceful colony"), ("Iris", "a holographic cartographer projecting new worlds"), "the bridge of a silent silver vessel entering orbit"),
        (("Sora", "a photon-sail racer riding solar winds"), ("Bram", "a cautious asteroid miner with a soft heart"), "a shimmering belt of crystal moons"),
    ],
    "Drama": [
        (("Meenakshi", "a determined violin restorer rebuilding a lost heirloom"), ("Vikram", "a retired stage carpenter who knows every theater secret"), "a rain-washed coastal town with a shuttered concert hall"),
        (("Julian", "a quiet lighthouse keeper writing letters to the horizon"), ("Hannah", "a returning painter unpacking boxes of old canvases"), "a wind-swept cliffside cottage smelling of cedar and salt"),
        (("Neha", "a young baker trying to save her grandmother's storefront"), ("Aravind", "a lifelong neighbor who remembers the first recipe"), "a warm corner street glowing with morning lantern light"),
        (("Lucas", "a city clockmaker racing to fix the town square chimes"), ("sofia", "a music teacher rallying children for the winter festival"), "a snow-dusted square beneath copper clock towers"),
        (("Farah", "a playwright searching for an honest ending"), ("Daniel", "a stagehand lighting candles before opening night"), "a quiet velvet theater moments before the curtain rises"),
        (("Elena", "a letter-carrier on her final autumn route"), ("Arthur", "a solitary gardener waiting for long-overdue news"), "a cobblestone lane blanketed in golden maple leaves"),
    ],
}


def _get_config_value(name: str, streamlit_secrets: Any = None) -> Optional[str]:
    val = os.environ.get(name)
    if val and str(val).strip():
        return str(val).strip()
    secrets_source = streamlit_secrets if streamlit_secrets is not None else _RUNTIME_SECRETS
    if secrets_source is not None:
        try:
            if name in secrets_source and secrets_source[name]:
                return str(secrets_source[name]).strip()
            general = secrets_source.get("general")
            if isinstance(general, dict) and general.get(name):
                return str(general[name]).strip()
        except Exception:
            pass
    if SECRETS_FILE.exists():
        try:
            with open(SECRETS_FILE, "rb") as f:
                data = tomllib.load(f)
            found = data.get(name) or (data.get("general") or {}).get(name)
            if found and str(found).strip() and "your_" not in str(found).lower():
                return str(found).strip()
        except Exception:
            pass
    return None


def resolve_gemini_key(explicit_key: Optional[str] = None, streamlit_secrets: Any = None) -> Optional[str]:
    if explicit_key and str(explicit_key).strip():
        return str(explicit_key).strip()
    return (
        _get_config_value("GEMINI_API_KEY", streamlit_secrets)
        or _get_config_value("GOOGLE_API_KEY", streamlit_secrets)
    )


# --------------------------------------------------
# RENDER / CLOUD PERSISTENT SYNC BACKENDS
# --------------------------------------------------
def _pull_from_gist() -> Optional[List[Dict[str, Any]]]:
    token = _get_config_value("GITHUB_SYNC_TOKEN")
    gist_id = _get_config_value("GITHUB_SYNC_GIST_ID")
    if not token or not gist_id:
        return None
    try:
        res = requests.get(
            f"https://api.github.com/gists/{gist_id}",
            headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"},
            timeout=6,
        )
        if res.status_code == 200:
            files = (res.json() or {}).get("files") or {}
            entry = files.get("saved_stories.json") or next(iter(files.values()), None)
            if entry and entry.get("content"):
                raw = json.loads(entry["content"])
                if isinstance(raw, list):
                    return [normalize_story(s) for s in raw if isinstance(s, dict)]
    except Exception:
        pass
    return None


def _push_to_gist(stories_list: List[Dict[str, Any]]) -> bool:
    token = _get_config_value("GITHUB_SYNC_TOKEN")
    gist_id = _get_config_value("GITHUB_SYNC_GIST_ID")
    if not token or not gist_id:
        return False
    try:
        res = requests.patch(
            f"https://api.github.com/gists/{gist_id}",
            headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"},
            json={
                "files": {
                    "saved_stories.json": {
                        "content": json.dumps(stories_list, indent=2, ensure_ascii=False)
                    }
                }
            },
            timeout=8,
        )
        return res.status_code in (200, 201)
    except Exception:
        return False


def _supabase_headers(key: str, extra: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    headers: Dict[str, str] = {"apikey": key}
    # Only legacy JWT keys (eyJ...) belong in Authorization: Bearer; sb_publishable_ keys use apikey only.
    if not key.startswith("sb_publishable_"):
        headers["Authorization"] = f"Bearer {key}"
    if extra:
        headers.update(extra)
    return headers


def _pull_from_supabase() -> Optional[List[Dict[str, Any]]]:
    url = _get_config_value("SUPABASE_URL")
    key = _get_config_value("SUPABASE_KEY")
    if not url or not key:
        return None
    try:
        res = requests.get(
            f"{url.rstrip('/')}/rest/v1/stories?select=*&order=created_at.desc",
            headers=_supabase_headers(key),
            timeout=6,
        )
        if res.status_code == 200:
            raw = res.json()
            if isinstance(raw, list):
                return [normalize_story(s) for s in raw if isinstance(s, dict)]
    except Exception:
        pass
    return None


def _upsert_to_supabase(stories_list: List[Dict[str, Any]]) -> bool:
    url = _get_config_value("SUPABASE_URL")
    key = _get_config_value("SUPABASE_KEY")
    if not url or not key or not stories_list:
        return False
    try:
        res = requests.post(
            f"{url.rstrip('/')}/rest/v1/stories?on_conflict=id",
            headers=_supabase_headers(
                key,
                {
                    "Content-Type": "application/json",
                    "Prefer": "resolution=merge-duplicates",
                },
            ),
            json=stories_list,
            timeout=8,
        )
        return res.status_code in (200, 201, 204)
    except Exception:
        return False


def _delete_from_supabase(story_ids: List[str]) -> bool:
    url = _get_config_value("SUPABASE_URL")
    key = _get_config_value("SUPABASE_KEY")
    if not url or not key or not story_ids:
        return False
    try:
        ids_csv = ",".join(urllib.parse.quote(str(i)) for i in story_ids)
        res = requests.delete(
            f"{url.rstrip('/')}/rest/v1/stories?id=in.({ids_csv})",
            headers=_supabase_headers(key),
            timeout=6,
        )
        return res.status_code in (200, 204)
    except Exception:
        return False


def _remote_api_base(api_base: Optional[str] = None) -> Optional[str]:
    if api_base and str(api_base).strip():
        return str(api_base).strip().rstrip("/")
    val = _get_config_value("STORY_WEAVE_API_URL")
    if not val:
        cfg_file = DATA_DIR / "sync_config.json"
        if cfg_file.exists():
            try:
                with open(cfg_file, "r", encoding="utf-8") as f:
                    cfg = json.load(f)
                if isinstance(cfg, dict) and cfg.get("api_url"):
                    val = str(cfg["api_url"]).strip()
            except Exception:
                pass
    if not val:
        return None
    return val.rstrip("/")


def save_runtime_sync_config(api_url: Optional[str] = None) -> bool:
    """Persists optional user-configured shared Backend Sync Server URL locally for Web/API sharing."""
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        cfg_file = DATA_DIR / "sync_config.json"
        cleaned = (api_url or "").strip().rstrip("/")
        with open(cfg_file, "w", encoding="utf-8") as f:
            json.dump({"api_url": cleaned}, f, indent=2)
        return True
    except Exception:
        return False


def get_storage_status(api_base: Optional[str] = None) -> Dict[str, Any]:
    """Reports active shared persistence backends without exposing secrets."""
    resolved_api = _remote_api_base(api_base)
    has_supabase = bool(_get_config_value("SUPABASE_URL") and _get_config_value("SUPABASE_KEY"))
    has_gist = bool(_get_config_value("GITHUB_SYNC_TOKEN") and _get_config_value("GITHUB_SYNC_GIST_ID"))
    return {
        "api_url": resolved_api or "",
        "supabase_configured": has_supabase,
        "gist_configured": has_gist,
        "cloud_persistent": bool(resolved_api or has_supabase or has_gist),
    }


def _push_cloud_snapshot(stories_list: List[Dict[str, Any]], upserted: Optional[List[Dict[str, Any]]] = None) -> None:
    _push_to_gist(stories_list)
    _upsert_to_supabase(upserted or stories_list)


def _merge_story_lists(base: List[Dict[str, Any]], incoming: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    merged: Dict[str, Dict[str, Any]] = {s["id"]: s for s in base}
    for item in incoming:
        sid = item["id"]
        if sid not in merged or item.get("updated_at", "") >= merged[sid].get("updated_at", ""):
            if not item.get("audio_url") and sid in merged and merged[sid].get("audio_url"):
                item["audio_url"] = merged[sid]["audio_url"]
            merged[sid] = item
    return sorted(merged.values(), key=lambda x: x.get("created_at", ""), reverse=True)


def _now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def normalize_story(raw: Dict[str, Any]) -> Dict[str, Any]:
    story_id = str(raw.get("id") or f"story_{int(time.time() * 1000)}")
    created_at = str(raw.get("created_at") or raw.get("createdAt") or _now_iso())
    updated_at = str(raw.get("updated_at") or raw.get("updatedAt") or created_at)
    return {
        "id": story_id,
        "title": str(raw.get("title") or "Untitled Story"),
        "genre": str(raw.get("genre") or "Science"),
        "concept": str(raw.get("concept") or ""),
        "story": str(raw.get("story") or raw.get("storyText") or ""),
        "visual_prompt": str(raw.get("visual_prompt") or raw.get("visualPrompt") or ""),
        "image_url": raw.get("image_url") or raw.get("imageUrl"),
        "audio_url": raw.get("audio_url") or raw.get("audioUrl"),
        "created_at": created_at,
        "updated_at": updated_at,
        "source": str(raw.get("source") or "web"),
    }


def _atomic_write_stories(stories_list: List[Dict[str, Any]]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    tmp_file = STORIES_FILE.with_suffix(".json.tmp")
    with open(tmp_file, "w", encoding="utf-8") as f:
        json.dump(stories_list, f, indent=2, ensure_ascii=False)
    os.replace(tmp_file, STORIES_FILE)


def load_saved_stories(api_base: Optional[str] = None) -> List[Dict[str, Any]]:
    resolved_api = _remote_api_base(api_base)
    remote_list: Optional[List[Dict[str, Any]]] = None
    if resolved_api:
        try:
            res = requests.get(f"{resolved_api}/api/stories", timeout=6)
            if res.status_code == 200:
                remote = (res.json() or {}).get("stories")
                if isinstance(remote, list):
                    remote_list = [normalize_story(s) for s in remote if isinstance(s, dict)]
        except Exception:
            pass

    cloud_list = _pull_from_supabase() or _pull_from_gist()
    with _STORE_LOCK:
        if not STORIES_FILE.exists():
            local_list = [normalize_story(s) for s in DEFAULT_STORIES]
        else:
            try:
                with open(STORIES_FILE, "r", encoding="utf-8") as f:
                    raw_list = json.load(f)
                local_list = [normalize_story(s) for s in raw_list if isinstance(s, dict)] if isinstance(raw_list, list) else [normalize_story(s) for s in DEFAULT_STORIES]
            except Exception:
                local_list = [normalize_story(s) for s in DEFAULT_STORIES]

        merged = local_list
        if cloud_list is not None:
            merged = _merge_story_lists(merged, cloud_list)
        if remote_list is not None:
            merged = _merge_story_lists(merged, remote_list)

        if cloud_list is not None or remote_list is not None or not STORIES_FILE.exists():
            _atomic_write_stories(merged)
        return merged


def save_all_stories(stories_list: List[Dict[str, Any]]) -> bool:
    with _STORE_LOCK:
        try:
            normalized = [normalize_story(s) for s in stories_list]
            _atomic_write_stories(normalized)
            _push_cloud_snapshot(normalized)
            return True
        except Exception:
            return False


def upsert_story(story_dict: Dict[str, Any], api_base: Optional[str] = None) -> Dict[str, Any]:
    normalized = normalize_story(story_dict)
    resolved_api = _remote_api_base(api_base)
    if resolved_api:
        try:
            res = requests.post(f"{resolved_api}/api/stories", json=normalized, timeout=8)
            if res.status_code == 200:
                saved = (res.json() or {}).get("story")
                if isinstance(saved, dict):
                    normalized = normalize_story(saved)
        except Exception:
            pass

    with _STORE_LOCK:
        try:
            if STORIES_FILE.exists():
                with open(STORIES_FILE, "r", encoding="utf-8") as f:
                    current = [normalize_story(s) for s in json.load(f) if isinstance(s, dict)]
            else:
                current = [normalize_story(s) for s in DEFAULT_STORIES]
        except Exception:
            current = [normalize_story(s) for s in DEFAULT_STORIES]

        current = [s for s in current if s.get("id") != normalized["id"]]
        current.insert(0, normalized)
        _atomic_write_stories(current)
        _push_cloud_snapshot(current, upserted=[normalized])
    return normalized


def sync_stories(incoming_stories: List[Dict[str, Any]], api_base: Optional[str] = None) -> List[Dict[str, Any]]:
    """Merge incoming stories (e.g., from Mobile or Web) with stored & cloud stories by id, preserving newest update."""
    resolved_api = _remote_api_base(api_base)
    remote_list: Optional[List[Dict[str, Any]]] = None
    if resolved_api:
        try:
            res = requests.post(
                f"{resolved_api}/api/stories/sync",
                json={"stories": [normalize_story(s) for s in incoming_stories if isinstance(s, dict)]},
                timeout=10,
            )
            if res.status_code == 200:
                raw_remote = (res.json() or {}).get("stories")
                if isinstance(raw_remote, list):
                    remote_list = [normalize_story(s) for s in raw_remote if isinstance(s, dict)]
        except Exception:
            pass

    cloud_list = _pull_from_supabase() or _pull_from_gist()
    with _STORE_LOCK:
        try:
            if STORIES_FILE.exists():
                with open(STORIES_FILE, "r", encoding="utf-8") as f:
                    existing = [normalize_story(s) for s in json.load(f) if isinstance(s, dict)]
            else:
                existing = [normalize_story(s) for s in DEFAULT_STORIES]
        except Exception:
            existing = [normalize_story(s) for s in DEFAULT_STORIES]

        if cloud_list is not None:
            existing = _merge_story_lists(existing, cloud_list)
        if remote_list is not None:
            existing = _merge_story_lists(existing, remote_list)

        incoming_norm = [normalize_story(raw) for raw in incoming_stories if isinstance(raw, dict)]
        ordered = _merge_story_lists(existing, incoming_norm)
        _atomic_write_stories(ordered)
        _push_cloud_snapshot(ordered)
        return ordered


def delete_saved_story(story_id: str, api_base: Optional[str] = None) -> bool:
    return delete_saved_stories([story_id], api_base=api_base) > 0


def delete_saved_stories(story_ids: List[str], api_base: Optional[str] = None) -> int:
    ids_set = {str(i) for i in story_ids}
    if not ids_set:
        return 0
    resolved_api = _remote_api_base(api_base)
    if resolved_api:
        try:
            requests.post(f"{resolved_api}/api/stories/delete", json={"ids": list(ids_set)}, timeout=6)
        except Exception:
            pass

    with _STORE_LOCK:
        try:
            if not STORIES_FILE.exists():
                return 0
            with open(STORIES_FILE, "r", encoding="utf-8") as f:
                current = [normalize_story(s) for s in json.load(f) if isinstance(s, dict)]
            kept = [s for s in current if s.get("id") not in ids_set]
            removed = len(current) - len(kept)
            _atomic_write_stories(kept)
            _push_to_gist(kept)
            _delete_from_supabase(list(ids_set))
            return removed
        except Exception:
            return 0


def call_gemini_text(prompt: str, api_key: Optional[str] = None, streamlit_secrets: Any = None) -> Tuple[Optional[str], Optional[str]]:
    key = resolve_gemini_key(api_key, streamlit_secrets)
    if not HAVE_GENAI:
        return None, "google-genai package is not installed."
    if not key:
        return None, "GEMINI_API_KEY is not configured."

    last_err = None
    for attempt in range(3):
        try:
            client = genai.Client(api_key=key)
            interaction = client.interactions.create(
                model=GEMINI_MODEL,
                input=prompt,
            )
            text = (getattr(interaction, "output_text", None) or "").strip()
            if text:
                return text, None
            last_err = "Gemini returned an empty response."
        except genai_errors.APIError as e:
            last_err = f"Gemini API error ({getattr(e, 'code', 'unknown')}): {e}"
            code = getattr(e, "code", None)
            if code in (429, 500, 503) and attempt < 2:
                time.sleep(1.5 * (attempt + 1))
                continue
            break
        except Exception as e:
            last_err = f"Gemini request error: {e}"
            break
    return None, last_err


def build_story_prompt(title: str, genre: str, description: str) -> str:
    seed_tag = hashlib.md5(f"{title}|{genre}".encode("utf-8")).hexdigest()[:6]
    return f"""Write a clear, emotionally engaging story suitable for all ages.

Rules:
- Simple vocabulary, short sentences, gentle emotional tone, no graphic violence.
- Use 2 to 4 original, distinct characters whose names fit the Title and Genre "{genre}" (Story seed: {seed_tag}).
- IMPORTANT: Invent fresh, title-appropriate character names every time. Do NOT reuse generic default names like Ruby, Warren, Orion, Lyra, Gideon, Maya, Leo, or Elena unless the title/concept explicitly asks for them.

FORMAT:

Title:
{title}

Genre:
{genre}

Concept:
Rewrite clearly in one sentence.

Original Concept:
{description}

Characters:
1. Name: one short line
2. Name: one short line

Introduction:
(4–5 lines)

Story:
(18–20 lines)

Conclusion:
(3–4 lines)

Keep under 500 words."""


def generate_dynamic_fallback_story(title: str, genre: str, description: str) -> str:
    clean_title = title.strip() or "An Unwritten Journey"
    clean_genre = genre.strip() if genre in GENRE_CHARACTER_POOLS else "Fantasy"
    clean_desc = description.strip() or f"A meaningful adventure centered around {clean_title}."

    pool = GENRE_CHARACTER_POOLS.get(clean_genre, GENRE_CHARACTER_POOLS["Fantasy"])
    digest = hashlib.sha256(f"{clean_title.lower()}|{clean_genre.lower()}".encode("utf-8")).hexdigest()
    idx = int(digest[:8], 16) % len(pool)
    (name1, role1), (name2, role2), setting = pool[idx]
    name1 = name1[0].upper() + name1[1:]
    name2 = name2[0].upper() + name2[1:]

    return f"""Title:
{clean_title}

Genre:
{clean_genre}

Concept:
{clean_desc}

Characters:
1. {name1}: {role1[0].upper() + role1[1:]}.
2. {name2}: {role2[0].upper() + role2[1:]}.

Introduction:
Inside {setting}, the story of {clean_title} began on a quiet morning filled with promise. {name1} paused to take in the horizon, knowing the day ahead would test both heart and curiosity. Beside them stood {name2}, ready to face whatever mystery waited beyond the first step.

Story:
Their shared purpose was clear: {clean_desc} As they moved deeper into {setting}, unexpected obstacles tested their patience and forced them to look closer at the hidden details around them. Whenever doubt crept in, {name1} offered steady encouragement while {name2} uncovered a clever new path forward. Together they pieced together clues woven into the heart of {clean_title}, learning that patience and empathy unlock doors that haste can never open. By dusk, what had once seemed impossible stood transformed through quiet courage and teamwork.

Conclusion:
As evening settled peacefully over {setting}, {name1} and {name2} looked back with gratitude, knowing the spirit of {clean_title} would continue to inspire everyone who heard their tale."""


def extract_visual_prompt_simple(story: str, title: str, genre: str = "") -> str:
    sections: Dict[str, List[str]] = {}
    current_section = ""
    header_map = {
        "title:": "title",
        "genre:": "genre",
        "concept:": "concept",
        "original concept:": "original_concept",
        "characters:": "characters",
        "introduction:": "introduction",
        "story:": "story",
        "conclusion:": "conclusion",
    }
    for raw in story.splitlines():
        s = raw.strip()
        if not s:
            continue
        low = s.lower()
        matched_header = None
        for prefix, sec_key in header_map.items():
            if low.startswith(prefix):
                matched_header = sec_key
                rest = s[len(prefix):].strip()
                sections.setdefault(sec_key, [])
                if rest:
                    sections[sec_key].append(rest)
                break
        if matched_header is not None:
            current_section = matched_header
        elif current_section:
            sections.setdefault(current_section, []).append(s)

    char_names: List[str] = []
    for line in sections.get("characters", [])[:3]:
        cleaned_line = re.sub(r"^\d+\.\s*", "", line).strip()
        name_part = cleaned_line.split(":", 1)[0].strip()
        if name_part:
            char_names.append(name_part)

    intro_text = " ".join(sections.get("introduction", [])).strip()
    story_body = " ".join(sections.get("story", [])).strip()
    concept_text = " ".join(sections.get("concept", []) or sections.get("original_concept", [])).strip()

    scene_source = intro_text or story_body or concept_text
    if scene_source:
        first_sentence = re.split(r"(?<=[.!?])\s+", scene_source)[0].strip()
        scene_snippet = (first_sentence if len(first_sentence) >= 25 else scene_source)[:155].strip()
    else:
        scene_snippet = title.strip()

    char_hint = f" with {' and '.join(char_names[:2])}" if char_names else ""
    genre_hint = f", {genre} atmosphere" if genre else ""
    return f"Cinematic digital illustration of {title}{char_hint}: {scene_snippet}{genre_hint}, volumetric lighting, 8k render."


def clean_visual_scene_text(visual_prompt: str, title: str = "", max_chars: int = 230) -> str:
    text = re.sub(r"[*_`#]+", "", visual_prompt or "").strip()
    text = re.sub(r"^(?:visual\s*(?:scene|prompt)|scene|prompt)\s*:\s*", "", text, flags=re.IGNORECASE).strip()
    text = re.sub(r"\s+", " ", text).strip().strip('"').strip("'")
    if len(text) > max_chars:
        cut = text[:max_chars]
        last_space = cut.rfind(" ")
        text = cut[:last_space] if last_space > 80 else cut
    return text or f"Cinematic illustration of {title}"


def build_pollinations_url(visual_prompt: str, title: str = "", seed: Optional[int] = None) -> str:
    clean_scene = clean_visual_scene_text(visual_prompt, title=title, max_chars=230)
    if seed is None:
        seed = int(hashlib.md5(f"{title}|{clean_scene}".encode("utf-8")).hexdigest()[:8], 16) % 100000
    full_prompt = f"High quality detailed cinematic illustration, sharp focus. {clean_scene}"
    encoded = urllib.parse.quote(full_prompt)
    return f"https://image.pollinations.ai/prompt/{encoded}?width=512&height=512&seed={seed}&nologo=true"


def clean_text_for_tts(text: str) -> str:
    cleaned = re.sub(r"^(Title|Genre|Concept|Original Concept|Characters|Introduction|Story|Conclusion):\s*", "", text, flags=re.IGNORECASE | re.MULTILINE)
    cleaned = re.sub(r"[#*_~`]+", "", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned or text


def _run_async_blocking(coro_fn):
    try:
        asyncio.get_running_loop()
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            return pool.submit(lambda: asyncio.run(coro_fn())).result(timeout=45)
    except RuntimeError:
        return asyncio.run(coro_fn())


def synthesize_audio_file(text: str, voice: str = DEFAULT_EDGE_TTS_VOICE) -> Tuple[Optional[str], Optional[str]]:
    if not HAVE_EDGE_TTS and not HAVE_GTTS:
        return None, "No TTS library (edge-tts or gTTS) is installed."
    spoken_text = clean_text_for_tts(text)
    if not spoken_text:
        return None, "No text available for narration."

    resolved_voice = (voice or DEFAULT_EDGE_TTS_VOICE).strip()
    file_hash = hashlib.md5(f"{resolved_voice}|{spoken_text}".encode("utf-8")).hexdigest()[:12]
    audio_filename = f"story_audio_{file_hash}.mp3"
    audio_path = MEDIA_DIR / audio_filename
    if audio_path.exists() and audio_path.stat().st_size > 512:
        return audio_filename, None

    edge_err: Optional[str] = None
    if HAVE_EDGE_TTS:
        for candidate_voice in (resolved_voice, FALLBACK_EDGE_TTS_VOICE):
            try:
                tmp_path = MEDIA_DIR / f".tmp_{audio_filename}"

                async def _save_edge(v=candidate_voice, out=str(tmp_path)):
                    comm = edge_tts.Communicate(spoken_text, voice=v)
                    await comm.save(out)

                _run_async_blocking(_save_edge)
                if tmp_path.exists() and tmp_path.stat().st_size > 512:
                    os.replace(tmp_path, audio_path)
                    return audio_filename, None
            except Exception as e:
                edge_err = str(e)

    if HAVE_GTTS:
        try:
            tts = gTTS(spoken_text, lang="en", tld="co.in")
            tts.save(str(audio_path))
            return audio_filename, None
        except Exception:
            try:
                tts = gTTS(spoken_text)
                tts.save(str(audio_path))
                return audio_filename, None
            except Exception as ge:
                return None, f"TTS error: {edge_err or ge}"

    return None, edge_err or "TTS synthesis failed."
