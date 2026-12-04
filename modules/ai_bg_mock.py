"""Deterministic mock AI-background provider — TEST ONLY.

This module exists solely so the gated AI-background plumbing in
``modules/image_gen.py`` can be proven end-to-end offline, on a VM
with no API key and no network (the situation in the algverify
report: most scenes ``world_recipe: null`` + Pollinations 402, AI
branch dead). It performs no network access and needs no key.

Production code (``server.py``, ``modules/image_gen.py``) NEVER
imports this module: the mock is injected only by tests, as the
``provider`` argument of ``generate_single_image`` /
``generate_scene_backgrounds_batch`` /
``generate_scene_images_batch``. If a grep ever shows a production
import of this module, that is a bug.

Modes (``MockBgProvider(mode=...)``):
  "ok"       — writes a deterministic image (seed-derived colours,
               same bytes for the same seed) and reports success.
  "error"    — raises ``RuntimeError`` (generic provider failure).
  "http_402" — raises :class:`AiBgHttp402` (quota/cooldown refusal).
  "timeout"  — raises ``TimeoutError``.
  "invalid"  — writes non-image bytes but reports success, so the
               caller's image validation must reject it.
  "slow"     — sleeps ``sleep_s`` seconds, then behaves like "ok".
               Honest limit (also true of the real providers): the
               ``timeout_s`` budget is checked BEFORE a provider is
               called and between providers / inside the Pollinations
               wait loop — a provider already running is NOT killed
               mid-call, so "slow" with a short budget still finishes
               its sleep. What the budget does guarantee: with an
               already-expired budget (``timeout_s=0``) the provider
               is never invoked at all.

Every call is recorded in ``provider.calls`` (prompt, seed, size)
so tests can assert the plumbing actually invoked the provider
with the scene's prompt, and assert it was NOT invoked when
``ai_enabled=False``.
"""

import hashlib
import time
import threading
from pathlib import Path
from typing import Optional

from PIL import Image, ImageDraw

from modules.image_gen import AiBgHttp402


def deterministic_bg_bytes(seed: int, width: int = 576, height: int = 1024) -> bytes:
    """Deterministic PNG bytes for a seed: same seed -> same bytes, always."""
    import io

    digest = hashlib.sha256(f"ai-bg-mock:{int(seed)}:{width}x{height}".encode()).digest()
    base = tuple(digest[i] for i in range(3))
    accent = tuple(digest[i + 3] for i in range(3))
    img = Image.new("RGB", (width, height), base)
    draw = ImageDraw.Draw(img)
    # Deterministic marker geometry: a diagonal band + a centred block
    # whose colours invert with the seed, so two seeds differ visibly.
    draw.rectangle([0, height // 3, width, height // 3 + height // 8], fill=accent)
    draw.rectangle([width // 4, height // 2, 3 * width // 4, 3 * height // 4], fill=accent)
    draw.rectangle([width // 2 - 4, 0, width // 2 + 4, height], fill=base)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def deterministic_bg_image(seed: int, width: int = 576, height: int = 1024) -> Image.Image:
    """The same deterministic image as a PIL Image (for pixel assertions)."""
    import io

    return Image.open(io.BytesIO(deterministic_bg_bytes(seed, width, height))).convert("RGB")


class MockBgProvider:
    """Callable matching the injected-provider contract of image_gen."""

    MODES = ("ok", "error", "http_402", "timeout", "invalid", "slow")

    def __init__(self, mode: str = "ok", sleep_s: float = 5.0):
        if mode not in self.MODES:
            raise ValueError(f"unknown mock mode: {mode!r} (expected one of {self.MODES})")
        self.mode = mode
        self.sleep_s = float(sleep_s)
        self.calls: list[dict] = []

    def __call__(
        self,
        prompt: str,
        output_path: str,
        seed: Optional[int] = None,
        width: int = 576,
        height: int = 1024,
        cancel_event: Optional[threading.Event] = None,
    ) -> dict:
        if cancel_event is not None and cancel_event.is_set():
            raise InterruptedError("Stopped by user")
        used_seed = int(seed) if seed is not None else 42
        self.calls.append(
            {"prompt": prompt, "seed": used_seed, "width": width, "height": height}
        )
        if self.mode == "error":
            raise RuntimeError("mock provider failure")
        if self.mode == "http_402":
            raise AiBgHttp402("mock provider refused with HTTP 402")
        if self.mode == "timeout":
            raise TimeoutError("mock provider timeout")
        if self.mode == "slow":
            time.sleep(self.sleep_s)
            if cancel_event is not None and cancel_event.is_set():
                raise InterruptedError("Stopped by user")
        if self.mode == "invalid":
            Path(output_path).parent.mkdir(parents=True, exist_ok=True)
            Path(output_path).write_bytes(b"this is not an image")
            return {
                "ok": True,
                "path": output_path,
                "seed": used_seed,
                "fallback_vector": False,
                "provider": "mock-invalid",
            }
        # "ok" / "slow"
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        deterministic_bg_image(used_seed, width, height).save(output_path, "JPEG", quality=94)
        return {
            "ok": True,
            "path": output_path,
            "seed": used_seed,
            "fallback_vector": False,
            "provider": "mock-deterministic",
        }


def make_mock_provider(mode: str = "ok", sleep_s: float = 5.0) -> MockBgProvider:
    """Factory used by tests: ``make_mock_provider("http_402")`` etc."""
    return MockBgProvider(mode=mode, sleep_s=sleep_s)
