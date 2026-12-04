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


# ── Gated AI-background plumbing (worker E) ───────────────────────────────
# The AI path is a gate, never a crash: any provider failure, timeout or
# HTTP 402 falls back to the local vector stage (bg_image=None in
# render_bg_layer) and the scene is flagged for review with a stable
# reason code. The vector path itself is untouched by this module.
# Fallback reason vocabulary (stable, user-facing via review_reasons):
AI_BG_FALLBACK_REASONS = (
    "ai_disabled",       # AI path switched off (ai_enabled=False): no network attempted.
    "ai_timeout",        # overall per-image timeout_s budget expired.
    "ai_http_402",       # provider refused with HTTP 402 (e.g. Pollinations quota/cooldown).
    "ai_provider_error",  # provider raised / returned not-ok / unreachable.
    "ai_image_invalid",  # provider returned bytes (or a file) that is not a decodable image.
)


class AiBgProviderError(Exception):
    """An injected/custom background provider failed. Carries a stable reason."""

    def __init__(self, message: str = "AI background provider failed",
                 reason: str = "ai_provider_error"):
        super().__init__(message)
        self.reason = reason if reason in AI_BG_FALLBACK_REASONS else "ai_provider_error"


class AiBgHttp402(AiBgProviderError):
    """An injected/custom background provider was refused with HTTP 402."""

    def __init__(self, message: str = "AI background provider refused with HTTP 402"):
        super().__init__(message, reason="ai_http_402")


def _fallback_result(seed: int, reason: str) -> dict:
    return {
        "ok": False,
        "path": None,
        "seed": seed,
        "fallback_vector": True,
        "provider": "vector_fallback",
        "reason": reason if reason in AI_BG_FALLBACK_REASONS else "ai_provider_error",
    }


def _mark_ai_bg_fallback(scene: dict, reason: str) -> None:
    """Flag a scene whose AI background fell back to vector.

    Mutates ONLY needs_review / review_reasons / bg_fallback_reason, in the
    same shape as the other flaggers (cartoon_engine / shot_contract).
    Never raises. Preserves pre-existing flags and reasons.
    """
    try:
        code = reason if reason in AI_BG_FALLBACK_REASONS else "ai_provider_error"
        scene["bg_fallback_reason"] = code
        scene["needs_review"] = True
        existing = scene.get("review_reasons")
        if not isinstance(existing, list):
            existing = []
            scene["review_reasons"] = existing
        token = f"ai_bg_fallback:{code}"
        if token not in existing:
            existing.append(token)
    except Exception:
        pass


def _clear_ai_bg_fallback(scene: dict) -> None:
    """Drop a stale AI-fallback flag after a later successful generation.

    Removes only this module's own token/field; needs_review itself is
    left untouched because other flaggers may own it. Never raises.
    """
    try:
        scene.pop("bg_fallback_reason", None)
        existing = scene.get("review_reasons")
        if isinstance(existing, list):
            scene["review_reasons"] = [r for r in existing if not str(r).startswith("ai_bg_fallback:")]
    except Exception:
        pass


def _deadline_remaining(deadline: Optional[float]) -> Optional[float]:
    if deadline is None:
        return None
    return deadline - time.monotonic()


def _deadline_expired(deadline: Optional[float]) -> bool:
    remaining = _deadline_remaining(deadline)
    return remaining is not None and remaining <= 0.0


def _save_bg_bytes(raw_bytes: bytes, output_path: str) -> bool:
    """Decode provider bytes and save as JPEG. False = undecodable, never raises."""
    try:
        if not raw_bytes:
            return False
        Image.open(io.BytesIO(raw_bytes)).convert("RGB").save(output_path, "JPEG", quality=94)
        return True
    except Exception:
        return False


def _saved_bg_is_valid(output_path: str) -> bool:
    """True when the file at output_path opens and decodes as an image. Never raises."""
    try:
        with Image.open(output_path) as im:
            im.load()
        return True
    except Exception:
        return False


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
    deadline: Optional[float] = None,
) -> tuple[Optional[bytes], str, Optional[str]]:
    """Pollinations with cooldown waits, bounded by an overall deadline.

    Returns ``(bytes|None, provider, reason|None)`` where reason is a
    stable fallback code (``ai_http_402`` / ``ai_timeout`` /
    ``ai_provider_error``) when no image was produced. The 402 wait is
    capped by the remaining deadline instead of sleeping up to 50s
    past it, so a gated caller never waits out a full cooldown queue.
    """
    encoded = quote(prompt.strip())
    saw_402 = False
    for attempt in range(3):
        _check_cancel(cancel_event)
        if _deadline_expired(deadline):
            return None, "none", "ai_timeout"
        model_name = "flux" if attempt < 2 else "turbo"
        url = (
            f"https://image.pollinations.ai/prompt/{encoded}"
            f"?width={width}&height={height}&seed={seed}&nologo=true&model={model_name}"
        )
        try:
            resp = requests.get(url, headers={"User-Agent": "StickmanStudio/6.0"}, timeout=(8, 45))
            _check_cancel(cancel_event)
            if resp.status_code == 200 and len(resp.content) > 4000:
                return resp.content, f"pollinations-{model_name}", None

            if resp.status_code == 402:
                saw_402 = True
                m = re.search(r"Retry after\s+(\d+)s", resp.text, re.IGNORECASE)
                wait_s = int(m.group(1)) + 2 if m else 46
                wait_s = min(wait_s, 50)
                remaining = _deadline_remaining(deadline)
                if remaining is not None:
                    if remaining <= 0.0:
                        return None, "none", "ai_timeout"
                    wait_s = min(wait_s, remaining)
                _sleep_cancelable(wait_s, cancel_event)
                continue

            if resp.status_code in (502, 503, 429):
                remaining = _deadline_remaining(deadline)
                if remaining is not None:
                    if remaining <= 0.0:
                        return None, "none", "ai_timeout"
                    _sleep_cancelable(min(8.0, remaining), cancel_event)
                else:
                    _sleep_cancelable(8, cancel_event)
                continue
        except InterruptedError:
            raise
        except Exception:
            remaining = _deadline_remaining(deadline)
            if remaining is not None and remaining <= 0.0:
                return None, "none", "ai_timeout"
            _sleep_cancelable(min(3.0, remaining) if remaining is not None else 3, cancel_event)
    if saw_402:
        return None, "none", "ai_http_402"
    return None, "none", "ai_provider_error"


def generate_single_image(
    prompt: str,
    output_path: str,
    seed: Optional[int] = None,
    width: int = 576,
    height: int = 1024,
    space_offset: int = 0,
    skip_hf: bool = False,
    cancel_event: Optional[threading.Event] = None,
    provider: Optional[Callable[..., dict]] = None,
    timeout_s: Optional[float] = None,
    ai_enabled: bool = True,
) -> dict:
    """Generate one AI background image, gated: never raises for provider failure.

    On any provider failure / timeout / HTTP 402 / undecodable image this
    returns the fallback dict (``ok=False, fallback_vector=True``) with a
    stable ``reason`` from :data:`AI_BG_FALLBACK_REASONS`; the caller
    (batch) turns that into ``bg_mode='vector_2d'`` + a review flag, so
    the render path draws the local vector stage instead of a blank
    frame. Only a user cancel (``InterruptedError``) propagates.

    ``provider`` is an injectable callable replacing the real providers
    (used by the offline mock in ``modules/ai_bg_mock.py`` and by tests;
    production code passes ``None``). Contract:
    ``provider(prompt, output_path, seed=..., width=..., height=...,
    cancel_event=...) -> dict`` with ``ok``/``provider`` keys; it must
    write a decodable image to ``output_path`` when ``ok`` is true. It
    may raise :class:`AiBgProviderError` / :class:`AiBgHttp402` /
    ``TimeoutError`` to name the failure, or return
    ``{"ok": False, "reason": <stable code>}``.

    ``timeout_s`` is a cooperative per-image budget (``None`` = legacy,
    no overall cap): checked between providers and enforced inside the
    Pollinations wait loop. A single in-flight HTTP request is still
    bounded by its own ``requests`` timeout, so the overrun is at most
    one request. ``ai_enabled=False`` attempts no network at all.
    """
    _check_cancel(cancel_event)
    used_seed = seed if seed is not None else random.randint(1000, 999999)
    deadline = None
    if timeout_s is not None:
        deadline = time.monotonic() + max(0.0, float(timeout_s))

    if not ai_enabled:
        return _fallback_result(used_seed, "ai_disabled")
    if _deadline_expired(deadline):
        return _fallback_result(used_seed, "ai_timeout")

    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)

    if provider is not None:
        try:
            res = provider(
                prompt, output_path, seed=used_seed,
                width=width, height=height, cancel_event=cancel_event,
            )
        except InterruptedError:
            raise
        except AiBgHttp402:
            return _fallback_result(used_seed, "ai_http_402")
        except TimeoutError:
            return _fallback_result(used_seed, "ai_timeout")
        except AiBgProviderError as exc:
            return _fallback_result(used_seed, exc.reason)
        except Exception:
            return _fallback_result(used_seed, "ai_provider_error")
        if isinstance(res, dict) and res.get("ok"):
            if _saved_bg_is_valid(output_path):
                return {
                    "ok": True,
                    "path": output_path,
                    "seed": used_seed,
                    "fallback_vector": False,
                    "provider": str(res.get("provider") or "custom"),
                    "reason": None,
                }
            return _fallback_result(used_seed, "ai_image_invalid")
        if isinstance(res, dict):
            return _fallback_result(used_seed, str(res.get("reason") or "ai_provider_error"))
        return _fallback_result(used_seed, "ai_provider_error")

    last_reason: Optional[str] = None
    try:
        # Priority 1: Gemini Native Image Generation (uses GEMINI_API_KEY, ~2-4s, ultra story-accurate)
        gem_bytes, gem_prov = _call_gemini_image_gen(prompt, width, height)
        _check_cancel(cancel_event)
        if gem_bytes:
            if _save_bg_bytes(gem_bytes, output_path):
                return {
                    "ok": True,
                    "path": output_path,
                    "seed": used_seed,
                    "fallback_vector": False,
                    "provider": gem_prov,
                    "reason": None,
                }
            last_reason = "ai_image_invalid"

        if not skip_hf:
            ordered = HF_FLUX_SPACES[space_offset % len(HF_FLUX_SPACES):] + HF_FLUX_SPACES[:space_offset % len(HF_FLUX_SPACES)]
            for sp_url in ordered:
                _check_cancel(cancel_event)
                if _deadline_expired(deadline):
                    return _fallback_result(used_seed, "ai_timeout")
                try:
                    raw_bytes = _call_hf_flux_space(sp_url, prompt, used_seed, width, height)
                    _check_cancel(cancel_event)
                    if raw_bytes:
                        if _save_bg_bytes(raw_bytes, output_path):
                            return {
                                "ok": True,
                                "path": output_path,
                                "seed": used_seed,
                                "fallback_vector": False,
                                "provider": sp_url.split("//")[1].split(".")[0],
                                "reason": None,
                            }
                        last_reason = "ai_image_invalid"
                except InterruptedError:
                    raise
                except Exception:
                    last_reason = last_reason or "ai_provider_error"
                    continue

        _check_cancel(cancel_event)
        if _deadline_expired(deadline):
            return _fallback_result(used_seed, "ai_timeout")
        raw_bytes, prov, poll_reason = _call_pollinations_with_wait(
            prompt, used_seed, width, height, cancel_event=cancel_event, deadline=deadline
        )
        _check_cancel(cancel_event)
        if raw_bytes:
            if _save_bg_bytes(raw_bytes, output_path):
                return {
                    "ok": True,
                    "path": output_path,
                    "seed": used_seed,
                    "fallback_vector": False,
                    "provider": prov,
                    "reason": None,
                }
            last_reason = "ai_image_invalid"
        elif poll_reason:
            last_reason = poll_reason
    except InterruptedError:
        raise
    except TimeoutError:
        return _fallback_result(used_seed, "ai_timeout")
    except Exception:
        last_reason = last_reason or "ai_provider_error"

    return _fallback_result(used_seed, last_reason or "ai_provider_error")


def generate_scene_backgrounds_batch(
    scenes: list[dict],
    project_dir: Path,
    base_seed: int = 42,
    only_scene_id: Optional[str] = None,
    force_new_seed: bool = False,
    progress_cb: Optional[Callable[[int, str], None]] = None,
    cancel_event: Optional[threading.Event] = None,
    provider: Optional[Callable[..., dict]] = None,
    timeout_s: Optional[float] = None,
    ai_enabled: bool = True,
) -> list[dict]:
    """
    Generate clean, character-free 2D flat cartoon backgrounds for scenes.
    Updates bg_mode, bg_file, bg_prompt, and bg_provider on each scene in-place;
    falls back cleanly to bg_mode='vector_2d' if cloud AI generation fails.

    Gated (worker E): a failed scene never aborts the batch and never
    raises — it is flagged ``needs_review`` with
    ``review_reasons=["ai_bg_fallback:<reason>"]`` and
    ``bg_fallback_reason`` so the render path draws the local vector
    stage. Only a user cancel (InterruptedError) propagates.
    ``provider`` / ``timeout_s`` / ``ai_enabled`` are forwarded per
    scene to :func:`generate_single_image` (see its docstring).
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
        try:
            res = generate_single_image(
                prompt,
                str(out_jpg),
                seed=seed,
                space_offset=idx,
                skip_hf=hf_exhausted,
                cancel_event=cancel_event,
                provider=provider,
                timeout_s=timeout_s,
                ai_enabled=ai_enabled,
            )
        except InterruptedError:
            raise
        except Exception:
            # Belt and braces: generate_single_image is specified never
            # to raise for provider failure; if it ever does, this
            # scene still falls back instead of losing the whole batch.
            res = _fallback_result(seed, "ai_provider_error")
        _check_cancel(cancel_event)
        if not res["provider"].endswith("schnell") and not res["provider"].endswith("merged"):
            hf_exhausted = True

        if res.get("ok"):
            sc["bg_mode"] = "ai_flat_2d"
            sc["bg_file"] = f"scenes/{sc['id']}_bg.jpg"
            sc["bg_provider"] = res["provider"]
            sc["image_seed"] = res["seed"]
            _clear_ai_bg_fallback(sc)
        else:
            sc["bg_mode"] = "vector_2d"
            sc["bg_file"] = None
            sc["bg_provider"] = "vector_fallback"
            _mark_ai_bg_fallback(sc, str(res.get("reason") or "ai_provider_error"))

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
    provider: Optional[Callable[..., dict]] = None,
    timeout_s: Optional[float] = None,
    ai_enabled: bool = True,
) -> list[dict]:
    """Legacy wrapper delegating to character-free 2D background generation.

    Same gating as :func:`generate_scene_backgrounds_batch`: a failed
    scene falls back to vector + a review flag instead of raising.
    """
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

        try:
            res = generate_single_image(
                prompt,
                str(out_jpg),
                seed=seed,
                space_offset=idx,
                skip_hf=hf_exhausted,
                cancel_event=cancel_event,
                provider=provider,
                timeout_s=timeout_s,
                ai_enabled=ai_enabled,
            )
        except InterruptedError:
            raise
        except Exception:
            res = _fallback_result(seed, "ai_provider_error")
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
            _clear_ai_bg_fallback(sc)
        else:
            sc["visual_type"] = "cartoon2d"
            sc["visual_file"] = None
            sc["bg_mode"] = "vector_2d"
            sc["bg_file"] = None
            sc["visual_provider"] = "vector_fallback"
            sc["bg_provider"] = "vector_fallback"
            _mark_ai_bg_fallback(sc, str(res.get("reason") or "ai_provider_error"))

    return scenes
