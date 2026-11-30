"""
image_gen.py (v6.0)
100% Free, Zero-Key 9:16 Character-Free 2D Cartoon Background Generator.
  1. Primary: FLUX.1-schnell Gradio Spaces (~3.5s/img when ZeroGPU IP quota is available)
  2. Reliable Free Fallback: Pollinations.ai (respects its 45s per-IP cooldown)
  3. Vector Fallback: If cloud AI fails, returns fallback_vector=True so the compositor
     uses the built-in 2D vector stage rather than drawing a fake placeholder stickman.
"""

import base64
import io
import json
import os
import random
import re
import threading
import time
from pathlib import Path
from typing import Callable, Optional
from urllib.parse import quote

from PIL import Image
import requests


def _check_cancel(cancel_event: Optional[threading.Event]) -> None:
    if cancel_event is not None and cancel_event.is_set():
        raise InterruptedError("Stopped by user")


def _sleep_cancelable(seconds: float, cancel_event: Optional[threading.Event]) -> None:
    remaining = max(0.0, float(seconds))
    if cancel_event is None:
        time.sleep(remaining)
        return
    while remaining > 0.0:
        _check_cancel(cancel_event)
        chunk = min(0.5, remaining)
        if cancel_event.wait(chunk):
            raise InterruptedError("Stopped by user")
        remaining -= chunk
    _check_cancel(cancel_event)

HF_FLUX_SPACES = [
    "https://black-forest-labs-flux-1-schnell.hf.space",
    "https://evalstate-flux1-schnell.hf.space",
]

BG_STYLE_SUFFIX = (
    "2D cel-shaded cartoon background illustration in Gravity Falls and Kurzgesagt art style, "
    "rich atmospheric lighting, painterly depth, THREE DEPTH LAYERS: detailed foreground silhouettes at bottom, "
    "midground with 4-6 concrete objects, distant horizon with atmospheric haze, "
    "clean flat floor plane at bottom 22% of frame, bold ink lines, consistent limited color palette, "
    "strictly empty scene with NO characters, NO people, NO stickman, NO text, NO watermark, NO photorealism, vertical 9:16"
)


def _call_gemini_image_gen(prompt: str, width: int = 576, height: int = 1024) -> tuple[Optional[bytes], str]:
    """Primary fast 2D painted background generator using configured GEMINI_API_KEY."""
    key = os.getenv("GEMINI_API_KEY", "").strip()
    if not key or key.startswith("gsk_"):
        return None, "none"

    # 1. Try Imagen 3 predict endpoint (vertical 9:16 native)
    try:
        url_im = f"https://generativelanguage.googleapis.com/v1beta/models/imagen-3.0-generate-002:predict?key={key}"
        resp = requests.post(
            url_im,
            json={
                "instances": [{"prompt": prompt}],
                "parameters": {"sampleCount": 1, "aspectRatio": "9:16"},
            },
            timeout=(5, 22),
        )
        if resp.status_code == 200:
            preds = resp.json().get("predictions") or []
            if preds and preds[0].get("bytesBase64Encoded"):
                raw = base64.b64decode(preds[0]["bytesBase64Encoded"])
                if len(raw) > 4000:
                    return raw, "gemini-imagen-3"
    except Exception:
        pass

    # 2. Fallback to Gemini Flash native image generation
    for model in ("gemini-2.0-flash-preview-image-generation", "gemini-2.0-flash-exp-image-generation"):
        try:
            url_gm = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
            resp = requests.post(
                url_gm,
                json={
                    "contents": [{"parts": [{"text": f"Generate a vertical 9:16 2D cartoon background image: {prompt}"}]}],
                    "generationConfig": {"responseModalities": ["TEXT", "IMAGE"]},
                },
                timeout=(5, 25),
            )
            if resp.status_code == 200:
                cands = resp.json().get("candidates") or []
                for cand in cands:
                    for part in (cand.get("content") or {}).get("parts") or []:
                        inline = part.get("inlineData") or {}
                        if inline.get("data"):
                            raw = base64.b64decode(inline["data"])
                            if len(raw) > 4000:
                                return raw, model
        except Exception:
            continue

    return None, "none"


def generate_bg_prompt(bg_description: str) -> str:
    """Build a strictly character-free 2D flat cartoon background prompt.

    The style suffix is ALWAYS appended: previously, descriptions that already
    contained the no-characters phrase returned verbatim and lost the whole
    style block (Gravity Falls/Kurzgesagt style, floor plane, ink lines).
    """
    desc = (bg_description or "").strip().rstrip(".,;:")
    if not desc:
        return BG_STYLE_SUFFIX
    if BG_STYLE_SUFFIX in desc:
        return desc
    return f"{desc}, {BG_STYLE_SUFFIX}"


def _call_hf_flux_space(
    base_url: str,
    prompt: str,
    seed: int,
    width: int = 576,
    height: int = 1024,
) -> Optional[bytes]:
    w32 = max(256, (width // 32) * 32)
    h32 = max(256, (height // 32) * 32)

    post_resp = requests.post(
        f"{base_url}/gradio_api/call/infer",
        json={"data": [prompt, int(seed) % 2147483647, False, w32, h32, 4]},
        timeout=(6, 15),
    )
    if post_resp.status_code != 200:
        return None
    event_id = post_resp.json().get("event_id")
    if not event_id:
        return None

    sse_resp = requests.get(f"{base_url}/gradio_api/call/infer/{event_id}", timeout=(6, 40))
    if sse_resp.status_code != 200 or "event: error" in sse_resp.text:
        return None

    img_url = None
    for line in sse_resp.text.splitlines():
        if line.startswith("data:"):
            try:
                arr = json.loads(line[5:].strip())
                if isinstance(arr, list) and arr and isinstance(arr[0], dict):
                    img_url = arr[0].get("url") or (
                        f"{base_url}/gradio_api/file={arr[0]['path']}" if arr[0].get("path") else None
                    )
                    break
            except Exception:
                continue

    if not img_url:
        return None

    dl = requests.get(img_url, timeout=(6, 25))
    return dl.content if (dl.status_code == 200 and len(dl.content) > 4000) else None


def _call_pollinations_with_wait(
    prompt: str,
    seed: int,
    width: int = 576,
    height: int = 1024,
    cancel_event: Optional[threading.Event] = None,
) -> tuple[Optional[bytes], str]:
    encoded = quote(prompt.strip())
    for attempt in range(3):
        _check_cancel(cancel_event)
        model_name = "flux" if attempt < 2 else "turbo"
        url = (
            f"https://image.pollinations.ai/prompt/{encoded}"
            f"?width={width}&height={height}&seed={seed}&nologo=true&model={model_name}"
        )
        try:
            resp = requests.get(url, headers={"User-Agent": "StickmanStudio/6.0"}, timeout=(8, 45))
            _check_cancel(cancel_event)
            if resp.status_code == 200 and len(resp.content) > 4000:
                return resp.content, f"pollinations-{model_name}"

            if resp.status_code == 402:
                m = re.search(r"Retry after\s+(\d+)s", resp.text, re.IGNORECASE)
                wait_s = int(m.group(1)) + 2 if m else 46
                wait_s = min(wait_s, 50)
                _sleep_cancelable(wait_s, cancel_event)
                continue

            if resp.status_code in (502, 503, 429):
                _sleep_cancelable(8, cancel_event)
                continue
        except InterruptedError:
            raise
        except Exception:
            _sleep_cancelable(3, cancel_event)
    return None, "none"


def generate_single_image(
    prompt: str,
    output_path: str,
    seed: Optional[int] = None,
    width: int = 576,
    height: int = 1024,
    space_offset: int = 0,
    skip_hf: bool = False,
    cancel_event: Optional[threading.Event] = None,
) -> dict:
    _check_cancel(cancel_event)
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    used_seed = seed if seed is not None else random.randint(1000, 999999)

    # Priority 1: Gemini Native Image Generation (uses GEMINI_API_KEY, ~2-4s, ultra story-accurate)
    gem_bytes, gem_prov = _call_gemini_image_gen(prompt, width, height)
    _check_cancel(cancel_event)
    if gem_bytes:
        Image.open(io.BytesIO(gem_bytes)).convert("RGB").save(output_path, "JPEG", quality=94)
        return {
            "ok": True,
            "path": output_path,
            "seed": used_seed,
            "fallback_vector": False,
            "provider": gem_prov,
        }

    if not skip_hf:
        ordered = HF_FLUX_SPACES[space_offset % len(HF_FLUX_SPACES):] + HF_FLUX_SPACES[:space_offset % len(HF_FLUX_SPACES)]
        for sp_url in ordered:
            _check_cancel(cancel_event)
            try:
                raw_bytes = _call_hf_flux_space(sp_url, prompt, used_seed, width, height)
                _check_cancel(cancel_event)
                if raw_bytes:
                    Image.open(io.BytesIO(raw_bytes)).convert("RGB").save(output_path, "JPEG", quality=94)
                    return {
                        "ok": True,
                        "path": output_path,
                        "seed": used_seed,
                        "fallback_vector": False,
                        "provider": sp_url.split("//")[1].split(".")[0],
                    }
            except InterruptedError:
                raise
            except Exception:
                continue

    _check_cancel(cancel_event)
    raw_bytes, prov = _call_pollinations_with_wait(
        prompt, used_seed, width, height, cancel_event=cancel_event
    )
    _check_cancel(cancel_event)
    if raw_bytes:
        Image.open(io.BytesIO(raw_bytes)).convert("RGB").save(output_path, "JPEG", quality=94)
        return {
            "ok": True,
            "path": output_path,
            "seed": used_seed,
            "fallback_vector": False,
            "provider": prov,
        }

    return {
        "ok": False,
        "path": None,
        "seed": used_seed,
        "fallback_vector": True,
        "provider": "vector_fallback",
    }


def generate_scene_backgrounds_batch(
    scenes: list[dict],
    project_dir: Path,
    base_seed: int = 42,
    only_scene_id: Optional[str] = None,
    force_new_seed: bool = False,
    progress_cb: Optional[Callable[[int, str], None]] = None,
    cancel_event: Optional[threading.Event] = None,
) -> list[dict]:
    """
    Generate clean, character-free 2D flat cartoon backgrounds for scenes.
    Updates bg_mode, bg_file, bg_prompt, and bg_provider on each scene in-place;
    falls back cleanly to bg_mode='vector_2d' if cloud AI generation fails.
    """
    _check_cancel(cancel_event)
    scenes_dir = Path(project_dir) / "scenes"
    scenes_dir.mkdir(parents=True, exist_ok=True)

    targets = [
        (idx, sc)
        for idx, sc in enumerate(scenes)
        if (not only_scene_id or sc["id"] == only_scene_id)
        and not (sc.get("bg_mode") == "uploaded_video" and not only_scene_id)
    ]
    total = max(len(targets), 1)
    hf_exhausted = False

    for done_idx, (idx, sc) in enumerate(targets):
        _check_cancel(cancel_event)
        if progress_cb:
            pct = int(round(100 * done_idx / total))
            progress_cb(pct, f"Đang tạo nền 2D AI cảnh {done_idx + 1}/{len(targets)}: {sc.get('title', sc['id'])}")

        seed = random.randint(1000, 999999) if force_new_seed else int(base_seed or 42) + idx
        desc = (
            sc.get("bg_description")
            or sc.get("background")
            or str(sc.get("world_theme", "room")).replace("_", " ")
        )
        prompt = generate_bg_prompt(desc)
        sc["bg_prompt"] = prompt

        out_jpg = scenes_dir / f"{sc['id']}_bg.jpg"
        res = generate_single_image(
            prompt,
            str(out_jpg),
            seed=seed,
            space_offset=idx,
            skip_hf=hf_exhausted,
            cancel_event=cancel_event,
        )
        _check_cancel(cancel_event)
        if not res["provider"].endswith("schnell") and not res["provider"].endswith("merged"):
            hf_exhausted = True

        if res.get("ok"):
            sc["bg_mode"] = "ai_flat_2d"
            sc["bg_file"] = f"scenes/{sc['id']}_bg.jpg"
            sc["bg_provider"] = res["provider"]
            sc["image_seed"] = res["seed"]
        else:
            sc["bg_mode"] = "vector_2d"
            sc["bg_file"] = None
            sc["bg_provider"] = "vector_fallback"

    _check_cancel(cancel_event)
    if progress_cb:
        progress_cb(100, "Hoàn tất tạo nền 2D!")

    return scenes


def generate_scene_images_batch(
    scenes: list[dict],
    project_dir: Path,
    base_seed: int = 42,
    only_scene_id: Optional[str] = None,
    force_new_seed: bool = False,
    overwrite_videos: bool = False,
    cancel_event: Optional[threading.Event] = None,
) -> list[dict]:
    """Legacy wrapper delegating to character-free 2D background generation."""
    _check_cancel(cancel_event)
    scenes_dir = Path(project_dir) / "scenes"
    scenes_dir.mkdir(parents=True, exist_ok=True)

    hf_exhausted = False
    for idx, sc in enumerate(scenes):
        _check_cancel(cancel_event)
        if only_scene_id and sc["id"] != only_scene_id:
            continue
        if sc.get("visual_type") == "video" and not overwrite_videos and not only_scene_id:
            continue

        seed = random.randint(1000, 999999) if force_new_seed else int(base_seed or 42)
        out_jpg = scenes_dir / f"{sc['id']}_bg.jpg"
        prompt = sc.get("bg_prompt") or generate_bg_prompt(
            sc.get("bg_description") or sc.get("background") or str(sc.get("world_theme", "room")).replace("_", " ")
        )

        res = generate_single_image(
            prompt,
            str(out_jpg),
            seed=seed,
            space_offset=idx,
            skip_hf=hf_exhausted,
            cancel_event=cancel_event,
        )
        _check_cancel(cancel_event)
        if not res["provider"].endswith("schnell") and not res["provider"].endswith("merged"):
            hf_exhausted = True

        if res.get("ok"):
            sc["visual_type"] = "image"
            sc["visual_file"] = f"scenes/{sc['id']}_bg.jpg"
            sc["bg_mode"] = "ai_flat_2d"
            sc["bg_file"] = f"scenes/{sc['id']}_bg.jpg"
            sc["image_seed"] = res["seed"]
            sc["visual_provider"] = res["provider"]
            sc["bg_provider"] = res["provider"]
        else:
            sc["visual_type"] = "cartoon2d"
            sc["visual_file"] = None
            sc["bg_mode"] = "vector_2d"
            sc["bg_file"] = None
            sc["visual_provider"] = "vector_fallback"
            sc["bg_provider"] = "vector_fallback"

    return scenes
