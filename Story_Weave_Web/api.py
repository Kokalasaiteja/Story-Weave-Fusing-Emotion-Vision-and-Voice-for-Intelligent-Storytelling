import asyncio
import json
import re
import time
from typing import Any, Dict, List, Optional
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from story_store import (
    BASE_DIR,
    HAVE_EDGE_TTS,
    HAVE_GENAI,
    HAVE_GTTS,
    MEDIA_DIR,
    STATIC_DIR,
    build_pollinations_url,
    build_story_prompt,
    call_gemini_text,
    clean_visual_scene_text,
    delete_saved_stories,
    delete_saved_story,
    extract_visual_prompt_simple,
    generate_dynamic_fallback_story,
    load_saved_stories,
    resolve_gemini_key,
    sync_stories,
    synthesize_audio_file,
    upsert_story,
)

app = FastAPI(
    title="Story Weave API",
    description="Backend API for Story Weave: Multimodal Story, Vision, Voice, Sync & APK Distribution",
    version="1.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
app.mount("/media", StaticFiles(directory=str(MEDIA_DIR)), name="media")


class StoryRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    genre: str = Field(default="Science", min_length=1, max_length=60)
    description: str = Field(..., min_length=1, max_length=2000)
    gemini_api_key: Optional[str] = None
    source: str = Field(default="mobile", max_length=40)
    save: bool = True


class AudioRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=10000)


class SyncStoriesRequest(BaseModel):
    stories: List[Dict[str, Any]] = Field(default_factory=list)


class BatchDeleteRequest(BaseModel):
    ids: List[str] = Field(default_factory=list)


@app.get("/")
def read_root():
    return {
        "app": "Story Weave",
        "version": "1.1.0",
        "tagline": "Fusing Emotion, Vision & Voice for Intelligent Storytelling",
        "status": "online",
        "docs_url": "/docs",
        "download_apk_url": "/download-apk/app-arm64-v8a-release.apk",
    }


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "app": "Story Weave",
        "timestamp": time.time(),
        "gemini_available": HAVE_GENAI and bool(resolve_gemini_key()),
        "edge_tts_available": HAVE_EDGE_TTS,
        "gtts_available": HAVE_GTTS,
    }


@app.get("/api/samples")
def get_samples():
    stories = load_saved_stories()
    return {"samples": stories[:5]}


@app.get("/api/stories")
def get_stories():
    stories = load_saved_stories()
    return {"stories": stories, "count": len(stories)}


@app.post("/api/stories")
def save_story(story: Dict[str, Any]):
    saved = upsert_story(story)
    return {"story": saved}


@app.post("/api/stories/sync")
def sync_story_library(req: SyncStoriesRequest):
    merged = sync_stories(req.stories)
    return {"stories": merged, "count": len(merged)}


@app.delete("/api/stories/{story_id}")
def remove_story(story_id: str):
    deleted = delete_saved_story(story_id)
    return {"deleted": deleted, "id": story_id}


@app.post("/api/stories/delete")
def remove_stories(req: BatchDeleteRequest):
    removed_count = delete_saved_stories(req.ids)
    return {"deleted_count": removed_count}


def _generate_all_sync(req: StoryRequest) -> Dict[str, Any]:
    title = req.title.strip()
    genre = req.genre.strip() or "Science"
    description = req.description.strip()

    story_prompt = build_story_prompt(title, genre, description)
    story_text, gemini_err = call_gemini_text(story_prompt, api_key=req.gemini_api_key)
    used_fallback = False
    if not story_text:
        story_text = generate_dynamic_fallback_story(title, genre, description)
        used_fallback = True

    visual_gen_prompt = (
        f"Extract ONE clear cinematic visual illustration prompt matching this story (Title: {title}, Genre: {genre}). "
        "Describe only visible subjects, characters, setting, and action. No markdown or headings. Under 35 words:\n"
        f"{story_text}"
    )
    visual_prompt = None
    if not used_fallback:
        visual_prompt, _ = call_gemini_text(visual_gen_prompt, api_key=req.gemini_api_key)
    if not visual_prompt:
        visual_prompt = extract_visual_prompt_simple(story_text, title, genre)
    visual_prompt = clean_visual_scene_text(visual_prompt, title=title, max_chars=230)

    image_url = build_pollinations_url(visual_prompt, title)

    audio_url = None
    audio_filename, _ = synthesize_audio_file(story_text)
    if audio_filename:
        audio_url = f"/media/{audio_filename}"

    now_iso = time.strftime("%Y-%m-%dT%H:%M:%S")
    story_record = {
        "id": f"story_{int(time.time() * 1000)}",
        "title": title,
        "genre": genre,
        "concept": description,
        "story": story_text,
        "visual_prompt": visual_prompt,
        "image_url": image_url,
        "audio_url": audio_url,
        "created_at": now_iso,
        "updated_at": now_iso,
        "source": req.source or "mobile",
    }

    if req.save:
        story_record = upsert_story(story_record)

    return {
        **story_record,
        "used_fallback": used_fallback,
        "fallback_reason": gemini_err if used_fallback else None,
    }


@app.post("/api/generate")
async def generate_all(req: StoryRequest):
    return await asyncio.to_thread(_generate_all_sync, req)


@app.post("/api/generate_audio")
async def generate_audio(req: AudioRequest):
    if not HAVE_EDGE_TTS and not HAVE_GTTS:
        raise HTTPException(status_code=500, detail="No TTS engine is available on this server.")
    audio_filename, err = await asyncio.to_thread(synthesize_audio_file, req.text)
    if not audio_filename:
        raise HTTPException(status_code=500, detail=err or "Audio synthesis failed.")
    return {"audio_url": f"/media/{audio_filename}", "filename": audio_filename}


@app.get("/app-version")
@app.get("/api/app-version")
def app_version_check(request: Request):
    """Returns the latest Android APK version metadata for in-app update alerts."""
    manifest_path = MEDIA_DIR / "app_version.json"
    base_url = str(request.base_url).rstrip("/")
    data: Dict[str, Any] = {
        "latest_version": "1.0.0",
        "latest_build_number": 1,
        "version_display": "v1.0.0",
        "arm64_apk_url": f"{base_url}/download-apk/app-arm64-v8a-release.apk",
        "universal_apk_url": f"{base_url}/download-apk/app-release.apk",
        "armeabi_apk_url": f"{base_url}/download-apk/app-armeabi-v7a-release.apk",
        "x86_64_apk_url": f"{base_url}/download-apk/app-x86_64-release.apk",
        "release_notes": "Improved unique story characters, two-way Web & Mobile story sync, and stability fixes.",
    }

    if manifest_path.exists():
        try:
            with open(manifest_path, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict):
                for k, v in loaded.items():
                    if v is not None:
                        data[k] = v
        except Exception:
            pass
    else:
        pubspec_path = BASE_DIR.parent / "Story_Weave_Mobile_app" / "pubspec.yaml"
        if pubspec_path.exists():
            try:
                with open(pubspec_path, "r", encoding="utf-8") as f:
                    for line in f:
                        m = re.match(r"^\s*version:\s*([0-9]+\.[0-9]+\.[0-9]+)(?:\+([0-9]+))?", line)
                        if m:
                            data["latest_version"] = m.group(1)
                            if m.group(2):
                                data["latest_build_number"] = int(m.group(2))
                            data["version_display"] = f"v{data['latest_version']}"
                            break
            except Exception:
                pass

    # Prefer live server download URLs when paths exist in manifest
    for key, path_key, fname in [
        ("arm64_apk_url", "arm64_apk_path", "app-arm64-v8a-release.apk"),
        ("universal_apk_url", "universal_apk_path", "app-release.apk"),
        ("armeabi_apk_url", "armeabi_apk_path", "app-armeabi-v7a-release.apk"),
        ("x86_64_apk_url", "x86_64_apk_path", "app-x86_64-release.apk"),
    ]:
        if (MEDIA_DIR / fname).exists():
            rel = data.get(path_key) or f"/download-apk/{fname}"
            data[key] = f"{base_url}{rel}"

    for size_key, fname in [
        ("arm64_size", "app-arm64-v8a-release.apk"),
        ("universal_size", "app-release.apk"),
        ("armeabi_size", "app-armeabi-v7a-release.apk"),
        ("x86_64_size", "app-x86_64-release.apk"),
    ]:
        apk_path = MEDIA_DIR / fname
        if apk_path.exists() and not data.get(size_key):
            data[size_key] = f"{apk_path.stat().st_size / 1_000_000:.1f} MB"

    return JSONResponse(
        content={"success": True, **data},
        headers={"Cache-Control": "no-cache, no-store, must-revalidate"},
    )


@app.get("/api/apk-info")
def get_apk_info():
    apk_files = {
        "arm64-v8a": "app-arm64-v8a-release.apk",
        "armeabi-v7a": "app-armeabi-v7a-release.apk",
        "x86_64": "app-x86_64-release.apk",
        "universal": "app-release.apk",
    }
    builds = []
    for abi, fname in apk_files.items():
        apk_path = MEDIA_DIR / fname
        exists = apk_path.exists()
        size_bytes = apk_path.stat().st_size if exists else 0
        size_mb = round(size_bytes / 1_000_000, 1)
        builds.append({
            "abi": abi,
            "filename": fname,
            "download_url": f"/download-apk/{fname}",
            "available": exists,
            "size_mb": size_mb,
            "size_formatted": f"{size_mb} MB",
        })
    return {
        "version": "1.1.0",
        "app_name": "Story Weave",
        "builds": builds,
        "recommended": "app-arm64-v8a-release.apk",
    }


@app.get("/download-apk/{filename}")
def download_apk(filename: str):
    allowed = {
        "app-arm64-v8a-release.apk",
        "app-armeabi-v7a-release.apk",
        "app-x86_64-release.apk",
        "app-release.apk",
    }
    if filename not in allowed:
        raise HTTPException(status_code=400, detail="Invalid APK artifact requested.")

    file_path = MEDIA_DIR / filename
    if not file_path.exists():
        raise HTTPException(
            status_code=404,
            detail=f"Build artifact '{filename}' not yet compiled. Run 'flutter build apk --split-per-abi' first.",
        )

    return FileResponse(
        path=str(file_path),
        media_type="application/vnd.android.package-archive",
        filename=filename,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-cache",
        },
    )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("api:app", host="0.0.0.0", port=8000)
