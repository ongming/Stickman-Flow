"""
server.py — Stickman Shorts Studio v3.0 Backend (Layered 8-Node Architecture)
Fast local web studio powered by Starlette + Uvicorn (zero Streamlit reloads).
Persists all projects to disk under ./projects/<project_id>/project.json.
"""

from collections import OrderedDict
from datetime import datetime
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import threading
import time
import uuid
import webbrowser
from typing import Optional

from dotenv import load_dotenv, set_key
from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles
import uvicorn

from modules.cartoon_engine import ACTOR_MODES, CAMERA_FX_LABELS, SCENE_VFX_LABELS, SHOT_TYPES, TRANSITION_LABELS, WORLD_PHYSICS, WORLD_THEMES, render_bg_layer, render_theme_thumbnail
from modules.foreground_rig import FG_CONTAINERS, LIQUID_STYLES, VISUAL_CALLOUTS, WATER_LEVELS
from modules.image_gen import generate_bg_prompt, generate_scene_backgrounds_batch, generate_scene_images_batch
from modules.svg_vector_engine import LAYOUT_VARIANTS, LIGHTING_MOODS, generate_scene_vector_bgs_batch
from modules.renderer import get_ffmpeg_bin, render_project_video
from modules.script_gen import (
    CAMERA_MOTION_LABELS,
    DEFAULT_CHARACTER,
    STORYBOARD_SYSTEM_PROMPT,
    STYLE_PRESETS,
    auto_direct_cameras,
    build_scene_prompts,
    generate_shorts_metadata,
    generate_storyboard,
    resolve_action_from_description,
    suggest_topics,
    sync_project_context,
)
from modules.sfx_gen import SFX_CATALOG, WORLD_AMBIENCE_CATALOG, ensure_sfx_library, get_ambience_meta, get_sfx_meta, suggest_sfx_for_scenes
from modules.stickman_rig import ANIM_PRESETS, CHARACTER_OPTIONS, HAND_PROPS
from modules.vector_assets import (
    ANCHOR_ZONES,
    ANIMATED_MOTIONS,
    CAR_COLORS,
    VECTOR_ASSET_CATALOG,
    get_asset_png_bytes,
    get_vector_assets_meta,
    infer_animated_assets,
)
from modules.voice_sync import SUBTITLE_FONTS, VOICES, generate_scene_voices

ROOT = Path(__file__).parent.resolve()
STATIC_DIR = ROOT / "static"
PROJECTS_DIR = ROOT / "projects"
ASSETS_DIR = ROOT / "assets"
BG_PREVIEWS_DIR = ASSETS_DIR / "bg_previews"
ENV_PATH = ROOT / ".env"

STATIC_DIR.mkdir(exist_ok=True)
PROJECTS_DIR.mkdir(exist_ok=True)
ASSETS_DIR.mkdir(exist_ok=True)
BG_PREVIEWS_DIR.mkdir(parents=True, exist_ok=True)

load_dotenv(ENV_PATH)
ensure_sfx_library(ASSETS_DIR)

# Live in-memory job progress trackers: project_id -> {status, pct, message, error, ...}
RENDER_JOBS: dict[str, dict] = {}
BG_JOBS: dict[str, dict] = {}
CANCEL_FLAGS: dict[str, threading.Event] = {}
ACTIVE_PROCS: dict[str, set[subprocess.Popen]] = {}
_STATE_LOCK = threading.Lock()


def _get_cancel_event(pid: str) -> threading.Event:
    with _STATE_LOCK:
        ev = CANCEL_FLAGS.get(pid)
        if ev is None:
            ev = threading.Event()
            CANCEL_FLAGS[pid] = ev
        return ev


def _clear_cancel_event(pid: str) -> threading.Event:
    with _STATE_LOCK:
        ev = threading.Event()
        CANCEL_FLAGS[pid] = ev
        return ev


def _register_proc(pid: str, proc: subprocess.Popen, add: bool) -> None:
    with _STATE_LOCK:
        if add:
            ACTIVE_PROCS.setdefault(pid, set()).add(proc)
        else:
            procs = ACTIVE_PROCS.get(pid)
            if procs is not None:
                procs.discard(proc)


def _now_iso() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _slugify(text: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "-", text.lower()).strip("-")
    s = s[:36] or "stickman-short"
    suffix = f"{int(time.time()) % 1000000:06d}"
    return f"{s}-{suffix}"


def _project_path(pid: str) -> Path:
    safe_id = re.sub(r"[^a-zA-Z0-9_-]", "", pid)
    return PROJECTS_DIR / safe_id


def _unique_project_slug(text: str) -> str:
    """Slug for a NEW project directory: 6-digit time suffix, bumped while the
    directory already exists, so two projects created in the same second (or
    with the same title) never share — and overwrite — one folder."""
    base = _slugify(text)
    slug = base
    n = 2
    while _project_path(slug).exists() and n < 1000:
        slug = f"{base}-{n}"
        n += 1
    if _project_path(slug).exists():
        slug = f"{base}-{uuid.uuid4().hex[:8]}"
    return slug


def _default_subtitle_style() -> dict:
    return {
        "enabled": True,
        "font": "Arial Black",
        "color": "white",
        "outline_color": "#000000",
        "outline_width": 6,
        "size": 74,
        "margin_v": 430,
        "words_per_chunk": 3,
        "uppercase": True,
    }


def _normalize_scene_v2(sc: dict) -> dict:
    """Ensure a scene dict carries v2 fields while preserving v1 backward compatibility."""
    if not sc.get("bg_mode"):
        vtype = str(sc.get("visual_type") or "cartoon2d").strip().lower()
        if vtype == "video":
            sc["bg_mode"] = "uploaded_video"
        elif vtype == "image":
            sc["bg_mode"] = "uploaded_image"
        else:
            sc["bg_mode"] = "vector_2d"

    if sc.get("bg_file") is None and sc.get("visual_file"):
        sc["bg_file"] = sc["visual_file"]
    if sc.get("bg_provider") is None:
        sc["bg_provider"] = sc.get("visual_provider") or sc["bg_mode"]
    if sc.get("bg_prompt") is None:
        desc = sc.get("bg_description") or sc.get("background") or str(sc.get("world_theme", "room")).replace("_", " ")
        sc["bg_prompt"] = generate_bg_prompt(desc)

    if "sfx_cues" not in sc or not isinstance(sc.get("sfx_cues"), list):
        legacy_sfx = str(sc.get("sfx") or "none").strip().lower()
        if legacy_sfx and legacy_sfx != "none":
            sc["sfx_cues"] = [
                {
                    "id": f"cue_{sc.get('scene_number', 1)}_1",
                    "type": legacy_sfx,
                    "offset_s": 0.0,
                    "anchor": "start",
                    "volume": 0.45,
                }
            ]
        else:
            sc["sfx_cues"] = []

    if "animated_assets" not in sc or sc.get("animated_assets") is None:
        sc["animated_assets"] = infer_animated_assets(sc)

    # R6 §1b/§2 + R5-C correction: the SERVER enforces the shot_spec
    # richness floor itself — it must not rely on contract check (k),
    # which is absolutely silent when a scene carries no shot_spec.
    # Absolutely silent here too when the scene carries no shot_spec
    # dict (legacy scenes stay unflagged). Flag-only: validate the
    # enums + the floor counts on declared objects[] + (l)
    # LIGHT/PALETTE; never rewrite a field, never guess a value.
    # Issues go to _shot_spec_issues + needs_review (never
    # review_reasons: rendering appends to an existing review_reasons
    # list, so creating it here would make rendering mutate its
    # input scene). No prose chunk counting, no asset-naming checks
    # (both rejected by R5-C). Runs on every normalize path (load,
    # build, update), so a spec saved through any API route is
    # checked here even if it bypassed generate_storyboard.
    if isinstance(sc.get("shot_spec"), dict):
        try:
            from modules.script_gen import richness_issues, validate_shot_spec

            _validated, _spec_issues = validate_shot_spec(sc["shot_spec"])
            _spec_issues.extend(
                richness_issues(
                    _validated,
                    str(sc.get("bg_description") or ""),
                    skip_object_checks=bool(sc.get("_plan_no_props") or sc.get("_plan_no_gfx")),
                )
            )
            if _spec_issues:
                sc["needs_review"] = True
                _existing = sc.get("_shot_spec_issues")
                if not isinstance(_existing, list):
                    _existing = []
                    sc["_shot_spec_issues"] = _existing
                for _iss in _spec_issues:
                    if _iss not in _existing:
                        _existing.append(_iss)
        except Exception:
            pass  # normalize must never break project load on a bad spec
    return sc


def _normalize_project_v2(proj: dict) -> dict:
    """Fill missing v2 top-level defaults on loaded projects without breaking legacy values."""
    char_defaults = {
        **dict(CHARACTER_OPTIONS["default"]),
        "prompt": "",
        "vector_description": "",
        "parts": {},
        "rig_spec": {},
        "svg_key": "",
        "archetype": "stickman",
        "species": "human",
        "asset_id": "",
        "body_color": CHARACTER_OPTIONS["default"].get("hoodie_color", "#e8263e"),
        "accent_color": "#facc15",
        "aura_fx": "none",
        "facing": "front",
    }
    if isinstance(proj.get("character"), dict):
        char_defaults.update(proj["character"])
    if not char_defaults.get("body_color"):
        char_defaults["body_color"] = char_defaults.get("hoodie_color", "#e8263e")
    proj["character"] = char_defaults

    sub_defaults = _default_subtitle_style()
    if isinstance(proj.get("subtitle_style"), dict):
        sub_defaults.update(proj["subtitle_style"])
    proj["subtitle_style"] = sub_defaults

    proj.setdefault("sfx_enabled", True)
    proj.setdefault("sfx_master_volume", 0.40)
    proj.setdefault("bgm_volume", 0.14)
    if not isinstance(proj.get("camera_plan"), str):
        from modules.script_gen import build_camera_motion_plan_text
        proj["camera_plan"] = build_camera_motion_plan_text(proj.get("scenes") or [], proj.get("language", "English"), topic=proj.get("topic", "")) if proj.get("scenes") else ""
    if not isinstance(proj.get("node_positions"), dict):
        proj["node_positions"] = {}
    if not isinstance(proj.get("custom_nodes"), list):
        proj["custom_nodes"] = []

    if "edges" in proj and not isinstance(proj.get("edges"), list):
        proj.pop("edges", None)
    if "active_nodes" in proj and not isinstance(proj.get("active_nodes"), list):
        proj.pop("active_nodes", None)

    if isinstance(proj.get("scenes"), list):
        proj["scenes"] = [_normalize_scene_v2(sc) for sc in proj["scenes"]]
    return proj


def _load_project(pid: str) -> dict:
    pdir = _project_path(pid)
    jpath = pdir / "project.json"
    if not jpath.exists():
        raise FileNotFoundError(f"Project '{pid}' not found.")
    data = json.loads(jpath.read_text(encoding="utf-8"))
    return _normalize_project_v2(data)


def _save_project(project: dict) -> dict:
    pid = project["id"]
    pdir = _project_path(pid)
    pdir.mkdir(parents=True, exist_ok=True)
    project["updated_at"] = _now_iso()
    # Renumber scenes cleanly in current drag-and-drop order
    for idx, sc in enumerate(project.get("scenes", []), start=1):
        sc["scene_number"] = idx
    (pdir / "project.json").write_text(
        json.dumps(project, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return project


# ── API Handlers ──────────────────────────────────────────────────────────────

async def homepage(request):
    return FileResponse(STATIC_DIR / "index.html")


async def api_get_config(request):
    key = os.getenv("GEMINI_API_KEY", "")
    masked = (key[:6] + "..." + key[-4:]) if len(key) > 12 else ("Đã cài" if key else "")
    return JSONResponse(
        {
            "voices": VOICES,
            "world_themes": WORLD_THEMES,
            "world_physics": WORLD_PHYSICS,
            "shot_types": SHOT_TYPES,
            "camera_motions": CAMERA_MOTION_LABELS,
            "camera_fx": CAMERA_FX_LABELS,
            "transitions": TRANSITION_LABELS,
            "actor_modes": ACTOR_MODES,
            "scene_vfx": SCENE_VFX_LABELS,
            "fg_containers": FG_CONTAINERS,
            "water_levels": WATER_LEVELS,
            "liquid_styles": LIQUID_STYLES,
            "visual_callouts": VISUAL_CALLOUTS,
            "hand_props": HAND_PROPS,
            "ambience_catalog": WORLD_AMBIENCE_CATALOG,
            "ambience_meta": get_ambience_meta(ASSETS_DIR),
            "vector_assets": get_vector_assets_meta(),
            "asset_motions": ANIMATED_MOTIONS,
            "lighting_moods": LIGHTING_MOODS,
            "layout_variants": list(LAYOUT_VARIANTS),
            "anchor_zones": ANCHOR_ZONES,
            "car_colors": CAR_COLORS,
            "anim_presets": ANIM_PRESETS,
            "sfx_catalog": SFX_CATALOG,
            "sfx_meta": get_sfx_meta(ASSETS_DIR),
            "character_options": CHARACTER_OPTIONS,
            "character_catalog": __import__("modules.character_director", fromlist=["get_character_catalog_meta"]).get_character_catalog_meta(),
            "subtitle_fonts": SUBTITLE_FONTS,
            "style_presets": {k: v["label"] for k, v in STYLE_PRESETS.items()},
            "style_chars": {k: v["char_desc"] for k, v in STYLE_PRESETS.items()},
            "default_character": DEFAULT_CHARACTER,
            "default_rules": STORYBOARD_SYSTEM_PROMPT,
            "has_api_key": bool(key),
            "masked_key": masked,
            "ffmpeg_bin": get_ffmpeg_bin(),
        }
    )


async def api_save_config(request):
    body = await request.json()
    new_key = str(body.get("api_key", "")).strip()
    if new_key:
        if not ENV_PATH.exists():
            ENV_PATH.write_text("", encoding="utf-8")
        set_key(str(ENV_PATH), "GEMINI_API_KEY", new_key)
        os.environ["GEMINI_API_KEY"] = new_key
    elif body.get("clear_key"):
        os.environ["GEMINI_API_KEY"] = ""
        if ENV_PATH.exists():
            set_key(str(ENV_PATH), "GEMINI_API_KEY", "")

    key = os.getenv("GEMINI_API_KEY", "")
    masked = (key[:6] + "..." + key[-4:]) if len(key) > 12 else ("Đã cài" if key else "")
    return JSONResponse({"ok": True, "has_api_key": bool(key), "masked_key": masked})


async def api_list_projects(request):
    items = []
    for sub in PROJECTS_DIR.iterdir():
        jpath = sub / "project.json"
        if sub.is_dir() and jpath.exists():
            try:
                data = json.loads(jpath.read_text(encoding="utf-8"))
                scenes = data.get("scenes", [])
                total_dur = round(sum(float(s.get("duration_s") or 0) for s in scenes), 1)
                items.append(
                    {
                        "id": data["id"],
                        "title": data.get("title", data["id"]),
                        "topic": data.get("topic", ""),
                        "scene_count": len(scenes),
                        "total_duration_s": total_dur,
                        "has_final_video": bool(
                            data.get("final_video") and (sub / data["final_video"]).exists()
                        ),
                        "updated_at": data.get("updated_at", ""),
                    }
                )
            except Exception:
                continue
    items.sort(key=lambda x: x["updated_at"], reverse=True)
    return JSONResponse({"projects": items})


async def api_get_project(request):
    pid = request.path_params["pid"]
    try:
        proj = _load_project(pid)
        return JSONResponse(proj)
    except FileNotFoundError as e:
        return JSONResponse({"error": str(e)}, status_code=404)


async def api_delete_project(request):
    pid = request.path_params["pid"]
    pdir = _project_path(pid)
    if pdir.exists():
        shutil.rmtree(pdir, ignore_errors=True)
    return JSONResponse({"ok": True})


async def api_suggest_topics(request):
    body = await request.json()
    language = body.get("language", "English")
    genre = body.get("genre", "mixed")
    recent_topics = body.get("recent_topics") or []
    try:
        res = await run_in_threadpool(suggest_topics, language, genre, recent_topics)
        return JSONResponse(res)
    except Exception as e:
        return JSONResponse({"error": str(e)}, status_code=500)


async def api_create_project(request):
    body = await request.json()
    topic = str(body.get("topic", "")).strip()
    if not topic:
        return JSONResponse({"error": "Vui lòng nhập chủ đề What If!"}, status_code=400)

    num_scenes = int(body.get("num_scenes", 6))
    language = body.get("language", "English")
    voice = body.get("voice", "en-US-GuyNeural")
    speed = float(body.get("speed", 1.05))
    style_preset = str(body.get("style_preset") or "cartoon2d").strip()
    system_rules = str(body.get("system_rules") or "").strip()
    camera_plan = str(body.get("camera_plan") or "").strip()
    character_prompt = str(
        body.get("character_prompt")
        or STYLE_PRESETS.get(style_preset, {}).get("char_desc")
        or DEFAULT_CHARACTER
    ).strip()
    character_seed = int(body.get("character_seed", 42))

    character_cfg = dict(CHARACTER_OPTIONS["default"])
    if isinstance(body.get("character"), dict):
        character_cfg.update(body["character"])

    subtitle_style = _default_subtitle_style()
    if isinstance(body.get("subtitle_style"), dict):
        subtitle_style.update(body["subtitle_style"])

    node_positions = body.get("node_positions") if isinstance(body.get("node_positions"), dict) else {}

    try:
        sb = await run_in_threadpool(
            generate_storyboard,
            topic,
            num_scenes,
            language,
            character_prompt,
            None,
            style_preset,
            system_rules,
            camera_plan,
        )
    except Exception as e:
        return JSONResponse({"error": str(e)}, status_code=500)

    pid = _unique_project_slug(topic)
    pdir = _project_path(pid)
    (pdir / "scenes").mkdir(parents=True, exist_ok=True)

    project = {
        "id": pid,
        "title": sb["title"],
        "topic": topic,
        "num_scenes": len(sb["scenes"]),
        "language": language,
        "voice": voice,
        "speed": speed,
        "style_preset": style_preset,
        "system_rules": system_rules,
        "camera_plan": sb.get("camera_plan") or camera_plan,
        "character_prompt": character_prompt,
        "character_seed": character_seed,
        "character": character_cfg,
        "node_positions": node_positions,
        "subtitle_style": subtitle_style,
        "sfx_enabled": bool(body.get("sfx_enabled", True)),
        "sfx_master_volume": float(body.get("sfx_master_volume", 0.40)),
        "bgm_file": None,
        "bgm_name": None,
        "bgm_volume": float(body.get("bgm_volume", 0.14)),
        "model_used": sb["model_used"],
        "elapsed_s": sb["elapsed_s"],
        "final_video": None,
        "created_at": _now_iso(),
        "updated_at": _now_iso(),
        "scenes": [_normalize_scene_v2(sc) for sc in sb["scenes"]],
    }
    if isinstance(body.get("edges"), list):
        project["edges"] = body["edges"]
    if isinstance(body.get("active_nodes"), list):
        project["active_nodes"] = body["active_nodes"]
    _save_project(project)
    return JSONResponse(project)


async def api_create_blank_project(request):
    raw_body = await request.body()
    body = {}
    if raw_body and raw_body.strip():
        try:
            parsed = json.loads(raw_body)
            if isinstance(parsed, dict):
                body = parsed
        except Exception:
            body = {}

    title = str(body.get("title") or "Blank Canvas").strip() or "Blank Canvas"
    topic = str(body.get("topic") or "").strip()
    language = body.get("language", "English")
    voice = body.get("voice", "en-US-GuyNeural")
    speed = float(body.get("speed", 1.05))
    style_preset = str(body.get("style_preset") or "cartoon2d").strip()
    system_rules = str(body.get("system_rules") or "").strip()
    camera_plan = str(body.get("camera_plan") or "").strip()
    character_prompt = str(
        body.get("character_prompt")
        or STYLE_PRESETS.get(style_preset, {}).get("char_desc")
        or DEFAULT_CHARACTER
    ).strip()
    character_seed = int(body.get("character_seed", 42))

    character_cfg = dict(CHARACTER_OPTIONS["default"])
    if isinstance(body.get("character"), dict):
        character_cfg.update(body["character"])

    subtitle_style = _default_subtitle_style()
    if isinstance(body.get("subtitle_style"), dict):
        subtitle_style.update(body["subtitle_style"])

    node_positions = body.get("node_positions") if isinstance(body.get("node_positions"), dict) else {}
    active_nodes = body["active_nodes"] if isinstance(body.get("active_nodes"), list) else ["node_script"]
    edges = body["edges"] if isinstance(body.get("edges"), list) else []

    pid = _unique_project_slug(title)
    pdir = _project_path(pid)
    (pdir / "scenes").mkdir(parents=True, exist_ok=True)

    bg_desc = "minimalist dark studio room with warm overhead spotlight"
    bg_prompt = generate_bg_prompt(bg_desc)
    starter_scene = _normalize_scene_v2(
        {
            "id": f"scene_1_{uuid.uuid4().hex[:8]}",
            "scene_number": 1,
            "title": "Scene 1",
            "narration": "What if everything started from a blank canvas?",
            "bg_mode": "vector_2d",
            "bg_file": None,
            "bg_description": bg_desc,
            "bg_prompt": bg_prompt,
            "bg_provider": "vector_2d",
            "visual_type": "cartoon2d",
            "world_theme": "dramatic_void",
            "world_physics": "normal",
            "shot_type": "medium",
            "stickman_anim": "idle_breathe",
            "stickman_x": 0.5,
            "stickman_y": 0.67,
            "stickman_scale": 1.05,
            "camera_motion": "zoom_in",
            "sfx": "none",
            "sfx_cues": [],
            "visual_action": "idle breathe",
            "background": bg_desc,
            "image_prompt": bg_prompt,
        }
    )

    project = {
        "id": pid,
        "title": title,
        "topic": topic,
        "language": language,
        "voice": voice,
        "speed": speed,
        "style_preset": style_preset,
        "system_rules": system_rules,
        "camera_plan": camera_plan,
        "character_prompt": character_prompt,
        "character_seed": character_seed,
        "character": character_cfg,
        "node_positions": node_positions,
        "active_nodes": active_nodes,
        "edges": edges,
        "subtitle_style": subtitle_style,
        "sfx_enabled": bool(body.get("sfx_enabled", True)),
        "sfx_master_volume": float(body.get("sfx_master_volume", 0.40)),
        "bgm_file": None,
        "bgm_name": None,
        "bgm_volume": float(body.get("bgm_volume", 0.14)),
        "model_used": "blank-canvas",
        "elapsed_s": 0.0,
        "final_video": None,
        "created_at": _now_iso(),
        "updated_at": _now_iso(),
        "scenes": [starter_scene],
    }
    _save_project(project)
    return JSONResponse(project)


async def api_stop_project(request):
    pid = request.path_params["pid"]
    ev = _get_cancel_event(pid)
    ev.set()

    with _STATE_LOCK:
        procs = list(ACTIVE_PROCS.get(pid, set()))
        ACTIVE_PROCS.pop(pid, None)

    stopped_procs = 0
    for proc in procs:
        try:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=0.5)
                except Exception:
                    if proc.poll() is None:
                        proc.kill()
                stopped_procs += 1
        except Exception:
            pass

    if BG_JOBS.get(pid, {}).get("status") == "running":
        BG_JOBS[pid] = {
            "status": "cancelled",
            "pct": BG_JOBS[pid].get("pct", 0),
            "message": "Stopped by user",
            "error": "Stopped by user",
        }

    if RENDER_JOBS.get(pid, {}).get("status") == "running":
        RENDER_JOBS[pid] = {
            "status": "cancelled",
            "pct": RENDER_JOBS[pid].get("pct", 0),
            "message": "Stopped by user",
            "error": "Stopped by user",
        }

    return JSONResponse({"status": "cancelled", "stopped_procs": stopped_procs})


async def api_generate_project_script(request):
    """Regenerate script & storyboard scenes in-place for an existing project, keeping graph edges & active_nodes."""
    pid = request.path_params["pid"]
    try:
        proj = _load_project(pid)
    except FileNotFoundError as e:
        return JSONResponse({"error": str(e)}, status_code=404)

    body = await request.json() if request.headers.get("content-length") else {}
    topic = str(body.get("topic") if "topic" in body else proj.get("topic", "")).strip()
    if not topic:
        return JSONResponse({"error": "Vui lòng nhập chủ đề What If!"}, status_code=400)

    num_scenes = int(body.get("num_scenes") or len(proj.get("scenes") or []) or 6)
    language = body.get("language") or proj.get("language", "English")
    style_preset = str(proj.get("style_preset") or "cartoon2d").strip()
    system_rules = str(proj.get("system_rules") or "").strip()
    camera_plan = str(body.get("camera_plan") if "camera_plan" in body else "").strip()
    char_prompt = str(
        proj.get("character_prompt")
        or STYLE_PRESETS.get(style_preset, {}).get("char_desc")
        or DEFAULT_CHARACTER
    ).strip()

    try:
        sb = await run_in_threadpool(
            generate_storyboard,
            topic,
            num_scenes,
            language,
            char_prompt,
            None,
            style_preset,
            system_rules,
            camera_plan,
        )
    except Exception as e:
        return JSONResponse({"error": str(e)}, status_code=500)

    proj["title"] = sb.get("title") or proj.get("title") or topic
    proj["topic"] = topic
    proj["num_scenes"] = len(sb["scenes"])
    proj["language"] = language
    proj["camera_plan"] = sb.get("camera_plan") or camera_plan
    proj["model_used"] = sb["model_used"]
    proj["elapsed_s"] = sb["elapsed_s"]
    proj["final_video"] = None
    proj["scenes"] = [_normalize_scene_v2(sc) for sc in sb["scenes"]]
    saved = _save_project(proj)
    return JSONResponse(saved)


async def api_update_project(request):
    pid = request.path_params["pid"]
    try:
        existing = _load_project(pid)
    except FileNotFoundError as e:
        return JSONResponse({"error": str(e)}, status_code=404)

    body = await request.json()
    for field in (
        "title",
        "topic",
        "num_scenes",
        "language",
        "voice",
        "speed",
        "style_preset",
        "system_rules",
        "camera_plan",
        "character_prompt",
        "character_seed",
        "node_positions",
        "custom_nodes",
        "sfx_enabled",
        "sfx_master_volume",
        "ambience_volume",
        "sfx_events",
        "bgm_volume",
        "_wires_cleared",
    ):
        if field in body:
            existing[field] = body[field]

    if "edges" in body and isinstance(body["edges"], list):
        existing["edges"] = body["edges"]

    if "active_nodes" in body and isinstance(body["active_nodes"], list):
        existing["active_nodes"] = body["active_nodes"]

    if "character" in body and isinstance(body["character"], dict):
        merged_char = dict(CHARACTER_OPTIONS["default"])
        if isinstance(existing.get("character"), dict):
            merged_char.update(existing["character"])
        merged_char.update(body["character"])
        existing["character"] = merged_char

    if "subtitle_style" in body and isinstance(body["subtitle_style"], dict):
        merged_sub = _default_subtitle_style()
        if isinstance(existing.get("subtitle_style"), dict):
            merged_sub.update(existing["subtitle_style"])
        merged_sub.update(body["subtitle_style"])
        existing["subtitle_style"] = merged_sub

    if "scenes" in body and isinstance(body["scenes"], list):
        char_desc = existing.get("character_prompt") or DEFAULT_CHARACTER
        style_preset = existing.get("style_preset") or "cartoon2d"
        updated_scenes = []
        for sc in body["scenes"]:
            sc = _normalize_scene_v2(dict(sc))
            v_act = str(sc.get("visual_action") or sc.get("stickman_anim") or "").strip()
            bg = str(sc.get("bg_description") or sc.get("background") or "").strip()
            cam = str(sc.get("camera_motion", "zoom_in")).strip()

            if sc.get("_refresh_prompts") or not sc.get("bg_prompt") or not sc.get("video_prompt"):
                img_p, vid_p = build_scene_prompts(v_act, bg, cam, char_desc, style_preset)
                sc["bg_prompt"] = img_p
                sc["image_prompt"] = img_p
                sc["video_prompt"] = vid_p
                sc.pop("_refresh_prompts", None)

            # Sync sfx summary with sfx_cues if sfx_cues provided
            if isinstance(sc.get("sfx_cues"), list):
                sc["sfx"] = sc["sfx_cues"][0]["type"] if sc["sfx_cues"] else "none"

            updated_scenes.append(sc)
        existing["scenes"] = updated_scenes

    saved = _save_project(existing)
    return JSONResponse(saved)


_VEC_PREVIEW_CACHE: OrderedDict[str, bytes] = OrderedDict()
_VEC_PREVIEW_LOCK = threading.Lock()


def _render_scene_vector_jpeg(scene: dict, project_dir: Optional[Path] = None) -> bytes:
    svg_rel = str(scene.get("vector_svg_file") or "")
    svg_mtime = ""
    if project_dir and svg_rel:
        svg_p = project_dir / svg_rel
        if svg_p.exists():
            svg_mtime = str(int(svg_p.stat().st_mtime_ns))

    sig_src = "|".join([
        "v3pro",
        str(project_dir.name) if project_dir else "",
        str(scene.get("world_theme") or ""),
        str(scene.get("world_physics") or ""),
        str(scene.get("shot_type") or "medium"),
        str(scene.get("layout_variant") or "auto"),
        str(scene.get("lighting_mood") or "auto"),
        str(scene.get("bg_seed") or ""),
        str(scene.get("bg_description") or ""),
        str(scene.get("narration") or ""),
        str(scene.get("title") or ""),
        str(scene.get("stickman_x") or 0.5),
        str(scene.get("stickman_y") or 0.67),
        str(scene.get("image_seed") or ""),
        # Phase 6: a preview must change when only the shot intent, the
        # recipe or the detail hints change — the old key ignored all three.
        json.dumps(scene.get("shot_intent") or {}, sort_keys=True, default=str),
        json.dumps(scene.get("world_recipe") or {}, sort_keys=True, default=str),
        json.dumps(scene.get("bg_detail_hints") or {}, sort_keys=True, default=str),
    ])
    key = hashlib.sha1(sig_src.encode("utf-8")).hexdigest()
    with _VEC_PREVIEW_LOCK:
        if key in _VEC_PREVIEW_CACHE:
            _VEC_PREVIEW_CACHE.move_to_end(key)
            return _VEC_PREVIEW_CACHE[key]

    stage = render_bg_layer(
        scene, t=0.45, dur=3.5, canvas_size=(405, 720),
        bg_image=None, project_dir=project_dir, include_animated=False,
    )
    buf = io.BytesIO()
    stage.convert("RGB").save(buf, format="JPEG", quality=86)
    data = buf.getvalue()
    with _VEC_PREVIEW_LOCK:
        _VEC_PREVIEW_CACHE[key] = data
        while len(_VEC_PREVIEW_CACHE) > 64:
            _VEC_PREVIEW_CACHE.popitem(last=False)
    return data


async def api_scene_vector_preview(request):
    pid = request.path_params["pid"]
    sid = request.path_params["sid"]
    try:
        proj = _load_project(pid)
    except FileNotFoundError as e:
        return JSONResponse({"error": str(e)}, status_code=404)

    sc = next((s for s in proj.get("scenes", []) if s.get("id") == sid), None)
    if sc is None:
        return JSONResponse({"error": f"Scene '{sid}' không tồn tại."}, status_code=404)

    pdir = _project_path(pid)
    jpg_bytes = await run_in_threadpool(_render_scene_vector_jpeg, sc, pdir)
    return Response(content=jpg_bytes, media_type="image/jpeg", headers={"Cache-Control": "no-cache"})


async def api_vector_asset_png(request):
    raw_id = str(request.path_params["asset_id"]).strip()
    aid = re.sub(r"[^a-z0-9_\-]", "", raw_id.lower())
    flip_q = str(request.query_params.get("flip") or "") == "1"
    from modules.iconify_engine import is_iconify_id, get_iconify_png_bytes
    if is_iconify_id(aid):
        png_bytes = await run_in_threadpool(get_iconify_png_bytes, aid, 240, flip_q)
        if not png_bytes:
            return JSONResponse({"error": f"Iconify asset '{raw_id}' không tải được."}, status_code=404)
        return Response(content=png_bytes, media_type="image/png", headers={"Cache-Control": "public, max-age=86400"})
    from modules.character_director import CHARACTER_ASSET_CATALOG, get_character_asset_png_bytes
    color_q = str(request.query_params.get("color") or "").strip()
    if color_q and not re.match(r"^#[0-9a-fA-F]{6}$", color_q):
        color_q = ""
    if aid in CHARACTER_ASSET_CATALOG:
        png_bytes = await run_in_threadpool(get_character_asset_png_bytes, aid, 240, color_q or None, flip_q)
        return Response(content=png_bytes, media_type="image/png", headers={"Cache-Control": "public, max-age=86400"})
    if aid not in VECTOR_ASSET_CATALOG:
        return JSONResponse({"error": f"Asset '{raw_id}' không tồn tại."}, status_code=404)
    png_bytes = await run_in_threadpool(get_asset_png_bytes, aid, 240, color_q or None, flip_q)
    return Response(content=png_bytes, media_type="image/png", headers={"Cache-Control": "public, max-age=86400"})


async def api_iconify_search(request):
    q = str(request.query_params.get("q") or "").strip()
    limit = int(request.query_params.get("limit") or 8)
    from modules.iconify_engine import search_iconify
    items = await run_in_threadpool(search_iconify, q, limit)
    return JSONResponse({"items": items})


async def api_match_vector_assets(request):
    pid = request.path_params["pid"]
    try:
        proj = _load_project(pid)
    except FileNotFoundError as e:
        return JSONResponse({"error": str(e)}, status_code=404)
    body = await request.json() if request.headers.get("content-length") else {}
    only_sid = body.get("scene_id")
    seed_bump = int(time.time() * 100) % 100000
    from modules.vector_assets import merge_render_assets
    for idx, sc in enumerate(proj.get("scenes", [])):
        if only_sid and sc.get("id") != only_sid:
            continue
        # Phase 6: route through the single merge head so the hero-first /
        # framing-cap rules match the other render paths.
        explicit = list(sc.get("animated_assets")) if isinstance(sc.get("animated_assets"), list) else []
        sc["animated_assets"] = merge_render_assets(sc, explicit=explicit, inferred=infer_animated_assets(sc))
        sc["image_seed"] = seed_bump + idx
    saved = _save_project(proj)
    return JSONResponse(saved)


async def api_auto_direct_cameras(request):
    pid = request.path_params["pid"]
    try:
        proj = _load_project(pid)
    except FileNotFoundError as e:
        return JSONResponse({"error": str(e)}, status_code=404)
    auto_direct_cameras(proj.get("scenes", []))
    saved = _save_project(proj)
    return JSONResponse(saved)


async def api_sync_project_context(request):
    pid = request.path_params["pid"]
    try:
        proj = _load_project(pid)
    except FileNotFoundError as e:
        return JSONResponse({"error": str(e)}, status_code=404)
    body = await request.json() if request.headers.get("content-length") else {}
    use_ai = bool(body.get("use_ai", True))
    await run_in_threadpool(sync_project_context, proj, use_ai)
    saved = _save_project(proj)
    return JSONResponse(saved)


async def api_architect_scenes(request):
    pid = request.path_params["pid"]
    try:
        proj = _load_project(pid)
    except FileNotFoundError as e:
        return JSONResponse({"error": str(e)}, status_code=404)
    body = await request.json() if request.headers.get("content-length") else {}
    only_sid = body.get("scene_id")
    use_ai = bool(body.get("use_ai", True))
    api_key = os.getenv("GEMINI_API_KEY", "").strip() or None
    topic = str(proj.get("topic") or proj.get("title") or "")
    from modules.scene_architect import think_and_architect_episode
    await run_in_threadpool(
        think_and_architect_episode,
        topic,
        proj.get("scenes", []),
        api_key,
        only_sid,
        use_ai,
    )
    saved = _save_project(proj)
    return JSONResponse(saved)


async def api_bg_preview(request):
    raw_theme = str(request.path_params["theme"]).strip().lower()
    theme = re.sub(r"[^a-z0-9_]", "", raw_theme)
    if theme not in WORLD_THEMES:
        return JSONResponse({"error": f"Theme '{raw_theme}' không hợp lệ."}, status_code=404)

    preview_path = BG_PREVIEWS_DIR / f"{theme}.jpg"
    if not preview_path.exists():
        await run_in_threadpool(render_theme_thumbnail, theme, preview_path)

    return FileResponse(preview_path, media_type="image/jpeg")


def _ai_bg_gate_options(body: dict) -> dict:
    """Gating options for the AI-background path (worker E, bg wiring only).

    ``ai_enabled``: request body ``ai_enabled``/``use_ai_bg`` wins when
    present, else env ``STICKMAN_AI_BG_ENABLED`` (default on; "0"/"false"/
    "off"/"no" switch the AI path off — no network is attempted and
    every targeted scene falls back to the local vector stage, flagged
    for review). ``timeout_s``: per-scene budget from env
    ``STICKMAN_AI_BG_TIMEOUT_S`` (default 120s); invalid/non-positive
    values fall back to 120. Direct library calls without these
    options keep their legacy behaviour (no overall cap).
    """
    if not isinstance(body, dict):
        body = {}
    raw_enabled = body.get("ai_enabled", body.get("use_ai_bg", None))
    if raw_enabled is None:
        env = os.getenv("STICKMAN_AI_BG_ENABLED", "1").strip().lower()
        enabled = env not in ("0", "false", "off", "no")
    else:
        enabled = bool(raw_enabled)
    try:
        timeout_s = float(os.getenv("STICKMAN_AI_BG_TIMEOUT_S", "120"))
    except (TypeError, ValueError):
        timeout_s = 120.0
    if timeout_s <= 0:
        timeout_s = 120.0
    return {"ai_enabled": enabled, "timeout_s": timeout_s}


async def api_generate_backgrounds(request):
    pid = request.path_params["pid"]
    try:
        _load_project(pid)
    except FileNotFoundError as e:
        return JSONResponse({"error": str(e)}, status_code=404)

    body = await request.json() if request.headers.get("content-length") else {}
    only_scene_id = body.get("scene_id")
    force_new_seed = bool(body.get("force_new_seed", False))

    if BG_JOBS.get(pid, {}).get("status") == "running":
        return JSONResponse({"ok": True, "status": "running"})

    pdir = _project_path(pid)
    cancel_ev = _clear_cancel_event(pid)
    BG_JOBS[pid] = {"status": "running", "pct": 0, "message": "Khởi tạo tạo nền 2D AI…"}

    def _worker():
        try:
            def _cb(pct: int, msg: str):
                if not cancel_ev.is_set():
                    BG_JOBS[pid] = {"status": "running", "pct": pct, "message": msg}

            latest_proj = _load_project(pid)
            base_seed = int(latest_proj.get("character_seed", 42))
            gate = _ai_bg_gate_options(body)
            generate_scene_backgrounds_batch(
                latest_proj["scenes"],
                pdir,
                base_seed=base_seed,
                only_scene_id=only_scene_id,
                force_new_seed=force_new_seed,
                progress_cb=_cb,
                cancel_event=cancel_ev,
                timeout_s=gate["timeout_s"],
                ai_enabled=gate["ai_enabled"],
            )
            if cancel_ev.is_set():
                raise InterruptedError("Stopped by user")
            _save_project(latest_proj)
            BG_JOBS[pid] = {
                "status": "done",
                "pct": 100,
                "message": "Hoàn tất tạo nền 2D AI!",
            }
        except InterruptedError as e:
            BG_JOBS[pid] = {
                "status": "cancelled",
                "pct": BG_JOBS.get(pid, {}).get("pct", 0),
                "message": str(e) or "Stopped by user",
                "error": str(e) or "Stopped by user",
            }
        except Exception as e:
            BG_JOBS[pid] = {
                "status": "error",
                "pct": 0,
                "message": str(e),
                "error": str(e),
            }

    threading.Thread(target=_worker, daemon=True).start()
    return JSONResponse({"ok": True, "status": "running"})


async def api_generate_vector_backgrounds(request):
    pid = request.path_params["pid"]
    try:
        _load_project(pid)
    except FileNotFoundError as e:
        return JSONResponse({"error": str(e)}, status_code=404)

    body = await request.json() if request.headers.get("content-length") else {}
    only_scene_id = body.get("scene_id")
    force_reroll = bool(body.get("force_reroll", False))

    if BG_JOBS.get(pid, {}).get("status") == "running":
        return JSONResponse({"ok": True, "status": "running"})

    pdir = _project_path(pid)
    cancel_ev = _clear_cancel_event(pid)
    BG_JOBS[pid] = {"status": "running", "pct": 0, "message": "Khởi tạo tạo nền SVG Vector chuẩn tỷ lệ…"}

    def _worker():
        try:
            def _cb(pct: int, msg: str):
                if not cancel_ev.is_set():
                    BG_JOBS[pid] = {"status": "running", "pct": pct, "message": msg}

            latest_proj = _load_project(pid)
            generate_scene_vector_bgs_batch(
                latest_proj["scenes"],
                pdir,
                only_scene_id=only_scene_id,
                use_ai_svg=False,
                force_reroll=force_reroll,
                progress_cb=_cb,
                cancel_event=cancel_ev,
            )
            if not only_scene_id:
                sync_project_context(latest_proj, use_ai=False)
            if cancel_ev.is_set():
                raise InterruptedError("Stopped by user")
            _save_project(latest_proj)
            BG_JOBS[pid] = {
                "status": "done",
                "pct": 100,
                "message": "Hoàn tất dựng nền SVG Vector!",
            }
        except InterruptedError as e:
            BG_JOBS[pid] = {
                "status": "cancelled",
                "pct": BG_JOBS.get(pid, {}).get("pct", 0),
                "message": str(e) or "Stopped by user",
                "error": str(e) or "Stopped by user",
            }
        except Exception as e:
            BG_JOBS[pid] = {
                "status": "error",
                "pct": 0,
                "message": str(e),
                "error": str(e),
            }

    threading.Thread(target=_worker, daemon=True).start()
    return JSONResponse({"ok": True, "status": "running"})


async def api_bg_status(request):
    pid = request.path_params["pid"]
    job = BG_JOBS.get(pid, {"status": "idle", "pct": 0, "message": ""})
    return JSONResponse(job)


async def api_generate_voices(request):
    pid = request.path_params["pid"]
    body = await request.json() if request.headers.get("content-length") else {}
    only_scene_id = body.get("scene_id")

    try:
        proj = _load_project(pid)
        pdir = _project_path(pid)
        voice = body.get("voice") or proj.get("voice", "en-US-GuyNeural")
        speed = float(body.get("speed") or proj.get("speed", 1.05))
        proj["voice"] = voice
        proj["speed"] = speed

        await run_in_threadpool(
            generate_scene_voices,
            proj["scenes"],
            pdir,
            voice,
            speed,
            only_scene_id,
        )
        saved = _save_project(proj)
        return JSONResponse(saved)
    except Exception as e:
        return JSONResponse({"error": str(e)}, status_code=500)


async def api_generate_images(request):
    pid = request.path_params["pid"]
    body = await request.json() if request.headers.get("content-length") else {}
    only_scene_id = body.get("scene_id")
    force_new_seed = bool(body.get("force_new_seed", False))

    try:
        proj = _load_project(pid)
        pdir = _project_path(pid)
        base_seed = int(proj.get("character_seed", 42))

        gate = _ai_bg_gate_options(body)
        await run_in_threadpool(
            generate_scene_images_batch,
            proj["scenes"],
            pdir,
            base_seed,
            only_scene_id,
            force_new_seed,
            timeout_s=gate["timeout_s"],
            ai_enabled=gate["ai_enabled"],
        )
        saved = _save_project(proj)
        return JSONResponse(saved)
    except Exception as e:
        return JSONResponse({"error": str(e)}, status_code=500)


async def api_upload_scene_media(request):
    pid = request.path_params["pid"]
    scene_id = request.path_params["scene_id"]
    try:
        proj = _load_project(pid)
    except FileNotFoundError as e:
        return JSONResponse({"error": str(e)}, status_code=404)

    form = await request.form()
    upload = form.get("file")
    if not upload:
        return JSONResponse({"error": "Không tìm thấy file tải lên."}, status_code=400)

    filename = upload.filename or "upload.mp4"
    ext = Path(filename).suffix.lower()
    video_exts = {".mp4", ".mov", ".webm", ".mkv"}
    image_exts = {".jpg", ".jpeg", ".png", ".webp"}

    if ext not in video_exts and ext not in image_exts:
        return JSONResponse(
            {"error": f"Định dạng '{ext}' không hỗ trợ. Hãy thả file MP4/MOV/WEBM hoặc PNG/JPG!"},
            status_code=400,
        )

    pdir = _project_path(pid)
    scenes_dir = pdir / "scenes"
    scenes_dir.mkdir(parents=True, exist_ok=True)

    ts = int(time.time() * 1000) % 100000
    dest_name = f"{scene_id}_custom_{ts}{ext}"
    dest_path = scenes_dir / dest_name
    content = await upload.read()
    dest_path.write_bytes(content)

    rel_path = f"scenes/{dest_name}"
    provider_label = f"uploaded ({filename})"
    found = False
    for sc in proj["scenes"]:
        if sc["id"] == scene_id:
            found = True
            if ext in video_exts:
                sc["bg_mode"] = "uploaded_video"
                sc["visual_type"] = "video"
                sc["stickman_anim"] = "none"
            else:
                # Static image upload preserves stickman_anim so character acts on top!
                sc["bg_mode"] = "uploaded_image"
                sc["visual_type"] = "image"
            sc["bg_file"] = rel_path
            sc["visual_file"] = rel_path
            sc["bg_provider"] = provider_label
            sc["visual_provider"] = provider_label
            break

    if not found:
        return JSONResponse({"error": f"Không tìm thấy cảnh '{scene_id}'."}, status_code=404)

    saved = _save_project(proj)
    return JSONResponse(saved)


async def api_suggest_sfx(request):
    pid = request.path_params["pid"]
    try:
        proj = _load_project(pid)
    except FileNotFoundError as e:
        return JSONResponse({"error": str(e)}, status_code=404)

    suggest_sfx_for_scenes(proj["scenes"])
    saved = _save_project(proj)
    return JSONResponse(saved)


async def api_upload_bgm(request):
    pid = request.path_params["pid"]
    proj = _load_project(pid)
    pdir = _project_path(pid)

    if request.method == "DELETE":
        proj["bgm_file"] = None
        proj["bgm_name"] = None
        return JSONResponse(_save_project(proj))

    form = await request.form()
    upload = form.get("file")
    if not upload:
        return JSONResponse({"error": "Chưa chọn file nhạc nền."}, status_code=400)

    ext = Path(upload.filename or "bgm.mp3").suffix.lower()
    dest_name = f"bgm{ext}"
    (pdir / dest_name).write_bytes(await upload.read())
    proj["bgm_file"] = dest_name
    proj["bgm_name"] = upload.filename
    return JSONResponse(_save_project(proj))


async def api_start_render(request):
    pid = request.path_params["pid"]
    try:
        _load_project(pid)
    except FileNotFoundError as e:
        return JSONResponse({"error": str(e)}, status_code=404)

    raw_body = await request.body()
    body = {}
    if raw_body and raw_body.strip():
        try:
            parsed = json.loads(raw_body)
            if isinstance(parsed, dict):
                body = parsed
        except Exception:
            body = {}

    use_subtitles = bool(body.get("use_subtitles", True))
    use_sfx = bool(body.get("use_sfx", True))
    use_character = bool(body.get("use_character", True))
    use_voice = bool(body.get("use_voice", True))
    use_background = bool(body.get("use_background", True))

    if RENDER_JOBS.get(pid, {}).get("status") == "running":
        return JSONResponse({"ok": True, "status": "running"})

    pdir = _project_path(pid)
    cancel_ev = _clear_cancel_event(pid)
    RENDER_JOBS[pid] = {"status": "running", "pct": 2, "message": "Khởi tạo bộ dựng FFmpeg…"}

    def _worker():
        try:
            def _cb(pct: int, msg: str):
                if not cancel_ev.is_set():
                    RENDER_JOBS[pid] = {"status": "running", "pct": pct, "message": msg}

            latest_proj = _load_project(pid)
            out_rel = render_project_video(
                latest_proj,
                pdir,
                ASSETS_DIR,
                progress_cb=_cb,
                cancel_event=cancel_ev,
                on_proc=lambda proc, add: _register_proc(pid, proc, add),
                use_subtitles=use_subtitles,
                use_sfx=use_sfx,
                use_character=use_character,
                use_voice=use_voice,
                use_background=use_background,
            )
            if cancel_ev.is_set():
                raise InterruptedError("Stopped by user")
            latest_proj["final_video"] = out_rel
            _save_project(latest_proj)
            RENDER_JOBS[pid] = {
                "status": "done",
                "pct": 100,
                "message": "Hoàn tất xuất MP4!",
                "final_video": out_rel,
            }
        except InterruptedError as e:
            RENDER_JOBS[pid] = {
                "status": "cancelled",
                "pct": RENDER_JOBS.get(pid, {}).get("pct", 0),
                "message": str(e) or "Stopped by user",
                "error": str(e) or "Stopped by user",
            }
        except Exception as e:
            RENDER_JOBS[pid] = {
                "status": "error",
                "pct": 0,
                "message": str(e),
                "error": str(e),
            }

    threading.Thread(target=_worker, daemon=True).start()
    return JSONResponse({"ok": True, "status": "running"})


async def api_render_status(request):
    pid = request.path_params["pid"]
    job = RENDER_JOBS.get(pid, {"status": "idle", "pct": 0, "message": ""})
    return JSONResponse(job)


async def api_character_catalog(request):
    from modules.character_director import get_character_catalog_meta
    return JSONResponse(get_character_catalog_meta())


def _char_cfg_from_query(q) -> tuple[dict, str, int]:
    species = str(q.get("species") or "dragon").strip().lower()
    asset_id = str(q.get("asset_id") or "").strip()
    facing = str(q.get("facing") or "front").strip().lower()
    c1 = str(q.get("c1") or "").strip()
    c2 = str(q.get("c2") or "").strip()
    svg_key = str(q.get("svg_key") or "").strip()
    size = max(64, min(512, int(q.get("size") or 384)))
    return {"species": species, "asset_id": asset_id, "body_color": c1, "accent_color": c2, "svg_key": svg_key}, facing, size


async def api_character_sprite_png(request):
    cfg, facing, size = _char_cfg_from_query(request.query_params)
    from modules.character_director import get_assembled_character_png_bytes
    data = await run_in_threadpool(get_assembled_character_png_bytes, cfg, size, facing)
    return Response(content=data, media_type="image/png", headers={"Cache-Control": "public, max-age=86400"})


async def api_character_rig_manifest(request):
    cfg, facing, _ = _char_cfg_from_query(request.query_params)
    from modules.character_director import get_rig_manifest
    manifest = await run_in_threadpool(get_rig_manifest, cfg, facing)
    return JSONResponse(manifest, headers={"Cache-Control": "public, max-age=3600"})


async def api_character_layer_png(request):
    q = request.query_params
    cfg, facing, size = _char_cfg_from_query(q)
    layer_name = str(q.get("layer") or "torso").strip().lower()
    from modules.character_director import get_rig_layer_png_bytes
    data = await run_in_threadpool(get_rig_layer_png_bytes, cfg, layer_name, size, facing)
    return Response(content=data, media_type="image/png", headers={"Cache-Control": "public, max-age=86400"})


async def api_rebuild_character_rig(request):
    body = await request.json() if await request.body() else {}
    species = str(body.get("species") or "cow").strip().lower()
    body_color = str(body.get("body_color") or "#f8fafc").strip()
    accent_color = str(body.get("accent_color") or "#1e293b").strip()
    rig_spec = body.get("rig_spec") if isinstance(body.get("rig_spec"), dict) else {}
    facing = str(body.get("facing") or "front").strip().lower()
    from modules.character_director import _save_rig_svgs_for_char, get_rig_manifest, PRESET_RIG_SPECS
    cfg = {"species": species, "body_color": body_color, "accent_color": accent_color, "rig_spec": rig_spec}
    svg_key = await run_in_threadpool(_save_rig_svgs_for_char, cfg)
    cfg["svg_key"] = svg_key
    manifest = await run_in_threadpool(get_rig_manifest, cfg, facing)
    base_spec = dict(PRESET_RIG_SPECS.get(species, PRESET_RIG_SPECS["cow"])["rig_spec"])
    base_spec.update({k: v for k, v in rig_spec.items() if v is not None and v != ""})
    parts = {
        "thân": f"{base_spec.get('body_shape', 'oval')} ({base_spec.get('body_pattern', 'none')})",
        "mắt": base_spec.get("eye_style", "normal"),
        "mõm": base_spec.get("muzzle", "none"),
        "cánh/đuôi": f"{base_spec.get('wings', 'none')} · {base_spec.get('tail', 'none')}",
    }
    return JSONResponse({"svg_key": svg_key, "rig_spec": base_spec, "parts": parts, "manifest": manifest})


async def api_generate_character_stateless(request):
    body = await request.json() if await request.body() else {}
    prompt = str(body.get("prompt") or "").strip()
    category = str(body.get("category") or "auto").strip().lower()
    render_mode = str(body.get("render_mode") or "rig").strip().lower()
    cur_facing = str(body.get("facing") or "front").strip().lower()
    from modules.character_director import generate_character_from_prompt
    new_char = await run_in_threadpool(
        generate_character_from_prompt,
        prompt,
        category,
        render_mode,
        os.getenv("GEMINI_API_KEY", ""),
        cur_facing,
    )
    return JSONResponse({"character": new_char})


async def api_generate_character(request):
    pid = request.path_params["pid"]
    try:
        proj = _load_project(pid)
    except FileNotFoundError as e:
        return JSONResponse({"error": str(e)}, status_code=404)
    body = await request.json() if await request.body() else {}
    prompt = str(body.get("prompt") or "").strip()
    category = str(body.get("category") or "auto").strip().lower()
    render_mode = str(body.get("render_mode") or "rig").strip().lower()
    from modules.character_director import generate_character_from_prompt
    cur_facing = str((proj.get("character") or {}).get("facing") or "front")
    new_char = await run_in_threadpool(
        generate_character_from_prompt,
        prompt,
        category,
        render_mode,
        os.getenv("GEMINI_API_KEY", ""),
        cur_facing,
    )
    merged = dict(proj.get("character") or {})
    merged.update(new_char)
    proj["character"] = merged
    if prompt:
        proj["character_prompt"] = prompt
    saved = _save_project(proj)
    return JSONResponse(saved)


async def api_online_character_library(request):
    q = str(request.query_params.get("q") or "").strip()
    limit = max(6, min(28, int(request.query_params.get("limit") or 16)))
    from modules.character_director import search_online_vector_library
    items = await run_in_threadpool(search_online_vector_library, q, limit)
    return JSONResponse({"items": items})


async def api_apply_online_character(request):
    body = await request.json() if await request.body() else {}
    aid = str(body.get("id") or "").strip()
    source = str(body.get("source") or "iconify").strip().lower()
    label = str(body.get("label") or "").strip()
    body_color = str(body.get("body_color") or "#e8263e").strip()
    accent_color = str(body.get("accent_color") or "#facc15").strip()
    facing = str(body.get("facing") or "front").strip().lower()
    from modules.character_director import apply_online_vector_asset, generate_character_from_prompt
    if source == "preset" or aid.startswith("char_"):
        sp = aid.replace("char_", "")
        new_char = await run_in_threadpool(generate_character_from_prompt, sp, "auto", "rig", "", facing)
    else:
        new_char = await run_in_threadpool(apply_online_vector_asset, aid, label, body_color, accent_color, facing)
    return JSONResponse({"character": new_char})


async def api_camera_plan(request):
    pid = request.path_params["pid"]
    try:
        proj = _load_project(pid)
    except FileNotFoundError as e:
        return JSONResponse({"error": str(e)}, status_code=404)
    body = await request.json() if await request.body() else {}
    mode = str(body.get("mode") or "generate").lower()
    topic = str(body.get("topic") or proj.get("topic") or "").strip()
    language = str(body.get("language") or proj.get("language") or "English").strip()
    num_scenes = int(body.get("num_scenes") or len(proj.get("scenes") or []) or 8)

    from modules.script_gen import apply_camera_plan_to_scenes, generate_camera_motion_plan

    if mode == "apply":
        plan_txt = str(body.get("camera_plan") if "camera_plan" in body else proj.get("camera_plan", "")).strip()
        proj["camera_plan"] = plan_txt
        apply_camera_plan_to_scenes(plan_txt, proj.get("scenes") or [])
    else:
        if topic:
            proj["topic"] = topic
        if language:
            proj["language"] = language
        proj["num_scenes"] = num_scenes
        plan_txt = await run_in_threadpool(
            generate_camera_motion_plan,
            topic,
            num_scenes,
            language,
            None,
            os.getenv("GEMINI_API_KEY", ""),
        )
        proj["camera_plan"] = plan_txt

    saved = _save_project(proj)
    return JSONResponse(saved)


async def api_interpret_action(request):
    body = await request.json() if request.headers.get("content-length") else {}
    text = str(body.get("text") or "").strip()
    cur_anim = body.get("current_anim")
    idx = int(body.get("index") or 0)
    res = resolve_action_from_description(text, current_anim=cur_anim, index=idx)
    return JSONResponse(res)


async def api_generate_shorts_title(request):
    pid = request.path_params["pid"]
    try:
        proj = _load_project(pid)
    except FileNotFoundError as e:
        return JSONResponse({"error": str(e)}, status_code=404)
    body = await request.json() if request.headers.get("content-length") else {}
    topic = str(body.get("topic") or proj.get("topic") or proj.get("title") or "").strip()
    lang = str(body.get("language") or proj.get("language") or "English").strip()
    api_key = os.getenv("GEMINI_API_KEY", "").strip() or None
    meta = await run_in_threadpool(
        generate_shorts_metadata,
        topic,
        proj.get("scenes") or [],
        lang,
        api_key,
    )
    proj["shorts_meta"] = meta
    _save_project(proj)
    return JSONResponse(meta)


routes = [
    Route("/", homepage),
    Route("/api/actions/interpret", api_interpret_action, methods=["POST"]),
    Route("/api/projects/{pid}/shorts-title", api_generate_shorts_title, methods=["POST"]),
    Route("/api/config", api_get_config, methods=["GET"]),
    Route("/api/config", api_save_config, methods=["POST"]),
    Route("/api/topics/suggest", api_suggest_topics, methods=["POST"]),
    Route("/api/backgrounds/preview/{theme}", api_bg_preview, methods=["GET"]),
    Route("/api/vector-assets/{asset_id}.png", api_vector_asset_png, methods=["GET"]),
    Route("/api/iconify/search", api_iconify_search, methods=["GET"]),
    Route("/api/projects/{pid}/vector-assets/match", api_match_vector_assets, methods=["POST"]),
    Route("/api/projects/{pid}/auto-camera", api_auto_direct_cameras, methods=["POST"]),
    Route("/api/projects/{pid}/sync-context", api_sync_project_context, methods=["POST"]),
    Route("/api/projects/{pid}/architect-scenes", api_architect_scenes, methods=["POST"]),
    Route("/api/projects", api_list_projects, methods=["GET"]),
    Route("/api/projects/create", api_create_project, methods=["POST"]),
    Route("/api/projects/blank", api_create_blank_project, methods=["POST"]),
    Route("/api/projects/{pid}", api_get_project, methods=["GET"]),
    Route("/api/projects/{pid}", api_update_project, methods=["PUT"]),
    Route("/api/projects/{pid}", api_delete_project, methods=["DELETE"]),
    Route("/api/projects/{pid}/script", api_generate_project_script, methods=["POST"]),
    Route("/api/projects/{pid}/camera-plan", api_camera_plan, methods=["POST"]),
    Route("/api/characters/catalog", api_character_catalog, methods=["GET"]),
    Route("/api/characters/online_library", api_online_character_library, methods=["GET"]),
    Route("/api/characters/apply_online", api_apply_online_character, methods=["POST"]),
    Route("/api/characters/rig_manifest", api_character_rig_manifest, methods=["GET"]),
    Route("/api/characters/layer.png", api_character_layer_png, methods=["GET"]),
    Route("/api/characters/rebuild_rig", api_rebuild_character_rig, methods=["POST"]),
    Route("/api/characters/sprite.png", api_character_sprite_png, methods=["GET"]),
    Route("/api/characters/generate", api_generate_character_stateless, methods=["POST"]),
    Route("/api/projects/{pid}/character/generate", api_generate_character, methods=["POST"]),
    Route("/api/projects/{pid}/stop", api_stop_project, methods=["POST"]),
    Route("/api/projects/{pid}/voices", api_generate_voices, methods=["POST"]),
    Route("/api/projects/{pid}/backgrounds", api_generate_backgrounds, methods=["POST"]),
    Route("/api/projects/{pid}/vector-bgs", api_generate_vector_backgrounds, methods=["POST"]),
    Route("/api/projects/{pid}/bg-status", api_bg_status, methods=["GET"]),
    Route("/api/projects/{pid}/scenes/{sid}/vector-preview", api_scene_vector_preview, methods=["GET"]),
    Route("/api/projects/{pid}/backgrounds/{scene_id}/upload", api_upload_scene_media, methods=["POST"]),
    Route("/api/projects/{pid}/images", api_generate_images, methods=["POST"]),
    Route("/api/projects/{pid}/scenes/{scene_id}/upload", api_upload_scene_media, methods=["POST"]),
    Route("/api/projects/{pid}/sfx/suggest", api_suggest_sfx, methods=["POST"]),
    Route("/api/projects/{pid}/bgm", api_upload_bgm, methods=["POST", "DELETE"]),
    Route("/api/projects/{pid}/render", api_start_render, methods=["POST"]),
    Route("/api/projects/{pid}/render-status", api_render_status, methods=["GET"]),
    Mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static"),
    Mount("/projects", StaticFiles(directory=str(PROJECTS_DIR)), name="projects"),
    Mount("/assets", StaticFiles(directory=str(ASSETS_DIR)), name="assets"),
]

app = Starlette(debug=False, routes=routes)


if __name__ == "__main__":
    port = int(os.getenv("STUDIO_PORT", "8502"))
    url = f"http://localhost:{port}"
    print(f"\n🎬 Stickman Shorts Studio v3.0 đang chạy tại: {url}\n")
    if os.getenv("NO_BROWSER") != "1":
        threading.Timer(1.2, lambda: webbrowser.open(url)).start()
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="info")
