"""
svg_vector_engine.py — v3 Pro Modular Human-Scale Vector Scene Engine
24 Worlds x 4 Sub-Layouts (A/B/C/D) x 6 Lighting Moods x Seeded Procedural Variation:
  - Calibrated to Human-Scale Metrics on 1080x1920:
      * Indoor (1m = 205px, actor 360px): desk y=1300 (160px), shelves/fridge/doors 390-430px
      * Outdoor (1m = 162px, actor 285px): buildings 1500px+, shopfronts 310px, lamps 490px
  - Clean Vector Layer: NO baked animated sprites (animated_assets are composited live)
  - Rasterizes via resvg-py (Rust SVG) with LRU caching
"""

from collections import OrderedDict
import hashlib
import io
import json
import logging
import math
from pathlib import Path
import random
import re
import threading
from typing import Callable, Optional
from xml.sax.saxutils import escape as xml_esc

import numpy as np
from PIL import Image
import resvg_py
from modules.context_gate import scene_has_lightning_evidence as _scene_has_lightning_evidence
from modules.palette_map import map_bg_description as _map_bg_description

_SVG_RASTER_CACHE: OrderedDict[str, Image.Image] = OrderedDict()
_SVG_CACHE_LOCK = threading.Lock()
_MAX_CACHE_ITEMS = 72

_logger = logging.getLogger(__name__)

INK = "#141724"

# Fidelity Round 4: themes with no open sky — the sky painter must not
# draw a sun disc or a moon in them (a crescent moon hanging over an
# underwater scene, or a sun inside a sealed room, reads as wrong).
# Mirrors cartoon_engine.INDOOR_THEMES plus the submerged / stage
# themes, which have no sky at all. Open-air themes (including
# outer_space, volcano_lava, swimming_pool) are NOT listed: night sky
# there legitimately shows a moon. Windows draw their own small moon
# via _svg_window and are unaffected by this gate.
_NO_OPEN_SKY_THEMES = frozenset({
    "bedroom_night", "living_room", "kitchen_fridge", "dining_room",
    "work_office", "science_lab", "hospital_room", "school_classroom",
    "bathroom_mirror", "bathroom_bathtub", "flooded_room",
    "elevator_cabin", "underground_bunker", "supermarket_pizza",
    "gym_fitness", "subway_train", "human_body_inside", "inside_brain",
    "bloodstream", "stomach_interior", "lungs_airway", "cellular_micro",
    "bank_vault", "courtroom_trial", "airplane_cabin",
    "server_datacenter", "haunted_mansion", "pitch_black_void",
    "underwater_ocean", "dramatic_void",
})

LIGHTING_MOODS = {
    "auto": "Tự động theo kịch bản",
    "day_sunny": "Ban ngày nắng đẹp",
    "morning_sun": "Nắng ban mai chiếu cửa sổ",
    "golden_sunset": "Hoàng hôn ấm áp",
    "starry_night": "Đêm ngàn sao",
    "3am_dark": "Đêm khuya 3h sáng (Tối mờ)",
    "backlit_nightmare": "Ngược sáng rùng rợn",
    "cyber_neon": "Đêm Neon rực rỡ",
    "storm_overcast": "Trời giông u ám",
    "red_emergency": "Báo động đỏ / Nóng gắt",
}

LAYOUT_VARIANTS = ("A", "B", "C", "D")


def _check_cancel(cancel_event: Optional[threading.Event]) -> None:
    if cancel_event is not None and cancel_event.is_set():
        raise InterruptedError("Stopped by user")


def render_svg_string_to_pil(svg_text: str, width: int, height: int) -> Image.Image:
    png_bytes = resvg_py.svg_to_bytes(svg_string=svg_text, width=int(width), height=int(height))
    with Image.open(io.BytesIO(png_bytes)) as im:
        rgba = im.convert("RGBA")
        if rgba.size != (width, height):
            rgba = rgba.resize((width, height), Image.Resampling.LANCZOS)
        return rgba


def _add_subtle_grain(img: Image.Image) -> Image.Image:
    arr = np.asarray(img, dtype=np.int16)
    H, W = arr.shape[:2]
    rng = np.random.default_rng(42)
    noise = rng.integers(-3, 4, size=(H, W, 1), dtype=np.int16)
    rgb = np.clip(arr[:, :, :3] + noise, 0, 255).astype(np.uint8)
    out = np.dstack([rgb, arr[:, :, 3].astype(np.uint8)])
    return Image.fromarray(out, mode="RGBA")


def _detect_lighting_mood(scene: Optional[dict], theme: str) -> str:
    if scene:
        explicit = str(scene.get("lighting_mood") or "auto").strip().lower()
        if explicit in LIGHTING_MOODS and explicit != "auto":
            return explicit
        from modules.foreground_rig import has_kw
        text = f"{scene.get('bg_description', '')} {scene.get('title', '')} {scene.get('narration', '')}".lower()
        if has_kw(text, ("ngược sáng", "backlit", "silhouette", "ảo thị", "bóng thù lù")):
            return "backlit_nightmare"
        if has_kw(text, ("3 giờ sáng", "3am", "3 am", "không ngủ", "tối mờ", "âm u", "tĩnh lặng", "màn đêm")):
            return "3am_dark"
        if has_kw(text, ("nắng ban mai", "ban mai", "morning sunlight", "morning sun", "chiếu qua cửa sổ")):
            return "morning_sun"
        if has_kw(text, ("neon", "cyber", "cyberpunk", "hologram", "club", "arcade", "rực rỡ")):
            return "cyber_neon"
        if has_kw(text, ("morning", "tomorrow morning", "woke up", "sunrise", "daylight", "buổi sáng", "sáng mai", "ban ngày", "thức dậy", "dawn", "bình minh")) and not has_kw(text, ("red dawn", "bình minh đỏ", "red sunrise", "crimson dawn")):
            # Fix-6 Stream B: a RED dawn ("red dawn sky", "bình minh
            # đỏ") is not a bright day — it must fall through to the
            # lava/emergency branch below, or a volcano shot gets a
            # blue daytime sky that kills its red light (F2 S10).
            return "day_sunny"
        # QA Round 1: an explicit bright-day cue in the background wins
        # over a "night" word in the narration's tense ("sau một đêm" =
        # after one night, not a night scene), which used to force
        # starry_night on a scorching midday desert shot.
        if has_kw(text, ("scorching", "blazing sun", "midday", "chói chang", "nắng gắt", "bright sunlight", "giữa trưa")):
            return "day_sunny"
        if has_kw(text, ("star", "stars", "milky way", "midnight", "moon", "night", "dark sky", "ngàn sao", "nửa đêm", "trăng", "đêm")):
            return "starry_night"
        if has_kw(text, ("sunset", "dusk", "evening", "hoàng hôn", "chiều tà")):
            return "golden_sunset"
        if has_kw(text, ("storm", "rain", "raining", "thunder", "overcast", "gloomy", "bão", "mưa", "u ám")):
            return "storm_overcast"
        if has_kw(text, ("emergency", "alarm", "lava", "volcano", "apocalypse", "báo động", "dung nham")):
            return "red_emergency"

    if theme in ("bedroom_night", "outer_space", "dramatic_void", "haunted_mansion", "pitch_black_void", "inside_brain", "bloodstream", "stomach_interior", "lungs_airway", "cellular_micro"):
        return "starry_night"
    if theme in ("cyberpunk_alley", "rooftop_skyline"):
        return "cyber_neon"
    if theme in ("volcano_lava", "underground_bunker"):
        return "red_emergency"
    if theme == "steampunk_city":
        return "storm_overcast"
    if theme == "desert_heat":
        return "golden_sunset"
    return "day_sunny"


def _resolve_perspective_mode(scene: Optional[dict], theme: str) -> str:
    if not scene:
        return "eye_level"
    # Phase 6: a structured shot intent's framing outranks the shot_type
    # heuristics below. Only the existing four return values are used, so
    # indoor floor_y / top_desk callers keep working unchanged.
    if isinstance(scene.get("shot_intent"), dict):
        framing = str(scene["shot_intent"].get("framing") or "").lower()
        if framing == "top_down":
            return "high_floor"
        if framing == "low_angle":
            return "low_dramatic"
        if framing in ("closeup", "macro", "ots", "silhouette", "thirds", "wide", "medium"):
            return "eye_level"
    shot = str(scene.get("shot_type") or "medium").lower()
    txt = f"{scene.get('narration') or ''} {scene.get('action_description') or ''} {scene.get('title') or ''}".lower()
    if shot == "over_the_shoulder" and theme in ("work_office", "bedroom_night", "living_room", "school_classroom") and any(k in txt for k in ("bàn", "desk", "table", "cà phê", "giấy")):
        return "top_desk"
    if shot in ("bird_eye_down", "high_angle"):
        return "high_floor"
    if shot in ("worm_eye_up", "low_angle", "silhouette_backlit"):
        return "low_dramatic"
    return "eye_level"


def _fog_bands(fill: str, opacity: str, ys: tuple[int, ...], height: int) -> str:
    """One fog-band builder for every fog wash in this module.

    The intent builder and the weather-hint overlay used to draw their
    own near-identical band rects; both now call this with their own
    colour/opacity/positions, so the geometry lives in exactly one place
    and the two looks stay byte-identical to before.
    """
    return "\n".join(
        f'<rect x="0" y="{fy}" width="1080" height="{height}" fill="{fill}" fill-opacity="{opacity}"/>'
        for fy in ys
    )


def _atmosphere_backdrop(mood: str, theme: str, floor_y: int = 1460) -> str:
    """Backdrop-stage room lighting: the mood wash painted with the room.

    This is the background-layer half of the single atmosphere mechanism:
    it lights the room itself (under every later layer), unlike
    :func:`_atmosphere_layer`, which is the pre-hero backlight. The
    body-interior exclusion and every colour/opacity below are unchanged.
    """
    if theme in ("inside_brain", "bloodstream", "stomach_interior", "lungs_airway", "cellular_micro", "human_body_inside"):
        return ""
    if mood == "3am_dark":
        return (
            '<rect x="0" y="0" width="1080" height="1920" fill="#020617" fill-opacity="0.54"/>'
            '<radialGradient id="dimNightCone" cx="50%" cy="62%" r="48%"><stop offset="0%" stop-color="#38bdf8" stop-opacity="0.10"/><stop offset="100%" stop-color="#020617" stop-opacity="0.22"/></radialGradient>'
            '<rect x="0" y="0" width="1080" height="1920" fill="url(#dimNightCone)"/>'
        )
    if mood == "backlit_nightmare":
        return (
            '<rect x="0" y="0" width="1080" height="1920" fill="#03040a" fill-opacity="0.72"/>'
            f'<radialGradient id="backlitRim" cx="50%" cy="{int((floor_y - 180) / 1920 * 100)}%" r="46%">'
            '<stop offset="0%" stop-color="#e2e8f0" stop-opacity="0.34"/>'
            '<stop offset="45%" stop-color="#475569" stop-opacity="0.16"/>'
            '<stop offset="100%" stop-color="#000000" stop-opacity="0"/></radialGradient>'
            '<rect x="0" y="0" width="1080" height="1920" fill="url(#backlitRim)"/>'
        )
    if mood == "morning_sun":
        return (
            '<polygon points="650,740 940,740 1080,1920 120,1920" fill="#fef08a" fill-opacity="0.24"/>'
            '<polygon points="680,760 910,760 960,1920 260,1920" fill="#fef9c3" fill-opacity="0.18"/>'
        )
    return ""


def _svg_room_lighting_overlay(mood: str, theme: str, floor_y: int = 1460) -> str:
    """Back-compat alias: room lighting is the backdrop stage of the
    single atmosphere mechanism (see :func:`_atmosphere_backdrop`)."""
    return _atmosphere_backdrop(mood, theme, floor_y)


def _is_strong_veil(intent_mood: str, hero_prop: str, subject: str) -> bool:
    """Strong (0.72) silhouette veil only for dark/backlit intents and
    monster/entity heroes — the rule the recipe overlay has always used.
    The shot-intent builder deliberately does NOT use it: its 0.42 veil
    is pinned by test_fidelity2 §4 / test_phase8."""
    return (intent_mood in ("dark", "backlit") or hero_prop == "monster_silhouettes"
            or subject in ("monsters", "entity"))


def _atmosphere_layer(*, framing: str, intent_mood: str, subject: str,
                      hero_prop: str, hero_cx: float, hero_cy: float,
                      fog: bool = False, flash: bool = False,
                      head_x: Optional[float] = None,
                      strong_veil: bool = False, dark_veil: bool = False,
                      green_glow: bool = False,
                      lightning: bool = False,
                      rng: random.Random) -> str:
    """THE single pre-hero atmosphere pass for shot-intent compositions.

    Both :func:`_build_recipe_hero_overlay` and
    :func:`_build_shot_intent_svg` call this exactly once, immediately
    before the hero fragment, and nowhere else draws a veil, fog band,
    closeup dim, flash halo or pre-hero green glow. Fixed internal
    order — fog, flash bolt, flash halo, closeup dim, veil (+ rim
    circle), green glow — matching the order the two builders used to
    emit the same fragments by hand, so output is byte-identical to
    before the merge. No topic names, no topic keywords: every input
    is a mood / framing / intent field.

    ``flash`` is a generic bright flash of light, NOT a lightning
    strike: it always draws the halo, and draws the bolt only when
    ``lightning`` (the shared ``context_gate.scene_has_lightning_evidence``
    verdict for the shot) is true. A "flash" fx token on a shot whose
    text never names lightning must not summon a sky bolt — that was
    the F1 S07 / F2 S07 leak (flash bolt under water / in a cavern).

    Why the veil stays BEFORE the hero: a veil drawn after the hero
    washes the hero pale (the Round 2 ``glowing_eyes`` ghost-oval
    regression, pinned by test_fidelity2 §4). This layer is the
    backlight behind the hero; the post-actor atmosphere stage lives
    in ``cartoon_engine._apply_25d_rim_and_fg`` (rim-U, separate
    overlay, after the actor). The fixed final-frame order is:
    background -> props -> backlight -> hero -> actor -> rim -> fx.
    """
    parts: list[str] = []
    if fog:
        parts.append(_fog_bands("#e2e8f0", "0.14", (620, 920, 1240), 110))
    if flash:
        # Fidelity Round 5: flash bolt clear of the actor's head.
        # Stream C: the bolt is lightning evidence only; the halo is
        # the generic flash and is always drawn.
        if lightning:
            lx = _bolt_x(rng, head_x)
            parts.append(_thick_lightning_bolt(lx, 120))
            parts.append(f'<circle cx="{lx}" cy="200" r="150" fill="#fef9c3" fill-opacity="0.18"/>')
        else:
            parts.append(f'<circle cx="{hero_cx}" cy="200" r="150" fill="#fef9c3" fill-opacity="0.18"/>')
    if framing in ("closeup", "macro"):
        parts.append('<rect x="0" y="0" width="1080" height="1920" fill="#05070e" fill-opacity="0.34"/>')
    if framing == "silhouette":
        veil_op = "0.72" if strong_veil else "0.42"
        parts.append(f'<rect x="0" y="0" width="1080" height="1920" fill="#03040a" fill-opacity="{veil_op}"/>')
        parts.append(f'<circle cx="{hero_cx}" cy="{hero_cy}" r="430" fill="#e2e8f0" fill-opacity="0.16"/>')
    elif dark_veil:
        parts.append('<rect x="0" y="0" width="1080" height="1920" fill="#03040a" fill-opacity="0.55"/>')
    if green_glow:
        parts.append(_fx_fragment("green_glow", rng))
    return "\n".join(parts)


# ── Stream C (algorithm round): ONE atmosphere order for both sides ──────
# Canonical paint order of the single atmosphere mechanism, shared by the
# SVG side (this module) and the PIL side (cartoon_engine, which reads
# this tuple through atmosphere_order() — one source, no copy). Every
# atmosphere effect appears at exactly ONE stage:
#   backdrop        room lighting under the body (_atmosphere_backdrop)
#   background_wash full-frame hint washes (palette / atmosphere / tk haze),
#                   inserted right after <defs>, BEFORE any body content.
#                   R8-C correction: the PALETTE/LIGHT wash itself is
#                   the exception — opaque preset backdrops cover an
#                   after-defs wash completely (measured 0px), so the
#                   palette/light fragments are inserted pre-vignette
#                   (foreground head) instead; see
#                   _palette_atmosphere_fragments. Stage name unchanged.
#   backlight       _atmosphere_layer, immediately before the hero:
#                   fog -> flash bolt -> halo -> closeup dim -> veil+rim
#                   -> green glow (fixed order, Stream B)
#   content         hero, props, animated assets, bio fx (not atmosphere)
#   vignette        _svg_wrap vignetteGrad, baked into the raster over
#                   the shot-intent content (recipe-overlay heroes sit
#                   above it by pre-existing construction, unchanged)
#   particles       PIL particles only — the PIL top/bottom vignette
#                   bands are disabled on the SVG-backed path because
#                   the vignette stage above already darkens the edges
#   scene_vfx       PIL weather/fx (_apply_scene_vfx); smoke_mist is
#                   skipped when the backlight already drew fog
#   physics         PIL world-physics overlays (time_freeze / spotlight)
#   actor           the stickman
#   rim             PIL rim-U + foreground framing, after the actor
#   camera          lens fx inside _apply_shot_camera, after the crop
# No stage is drawn twice: a wash, veil, fog band or rim that already
# ran at its stage is never re-applied by the other side. Anything not
# listed here (god rays, rain, bio cells, X-ray pulse) is content/fx,
# not atmosphere, and keeps its own single position.
ATMOSPHERE_ORDER: tuple[str, ...] = (
    "backdrop", "background_wash", "backlight", "content", "vignette",
    "particles", "scene_vfx", "physics", "actor", "rim", "camera",
)


def atmosphere_order() -> tuple[str, ...]:
    """The single atmosphere order (see ATMOSPHERE_ORDER)."""
    return ATMOSPHERE_ORDER


def _intent_fog_drawn(scene: Optional[dict]) -> bool:
    """True when the shot-intent/plan-view builder already drew fog.

    Mirrors the fog conditions of _build_shot_intent_svg (fog in fx, or
    mood fog/storm) and _build_plan_view_svg (fog in fx, or mood fog)
    for scenes that actually reach those builders: a structured intent
    with a hero, no explicit world_recipe and no custom scene_graph.
    Recipe/preset scenes do NOT draw intent fog, so a hints weather
    fog there is the only fog and must be kept. No topic names: the
    rule is purely the scene's own intent/recipe/graph fields.
    """
    if not isinstance(scene, dict):
        return False
    intent = scene.get("shot_intent")
    if not isinstance(intent, dict) or not str(intent.get("hero_prop") or ""):
        return False
    recipe = scene.get("world_recipe")
    if isinstance(recipe, dict) and (recipe.get("shell") or recipe.get("arch_modules")):
        return False
    graph = scene.get("scene_graph")
    if isinstance(graph, dict) and graph.get("mode") == "custom_scene_graph":
        return False
    fx = intent.get("fx") or []
    mood = str(intent.get("mood") or "")
    return ("fog" in fx) or mood in ("fog", "storm")




def _resolve_layout_and_seed(scene: Optional[dict]) -> tuple[str, int]:
    if not scene:
        return "A", 101
    seed = int(scene.get("bg_seed") or scene.get("image_seed") or (int(scene.get("scene_number") or 1) * 37))
    lv = str(scene.get("layout_variant") or "auto").strip().upper()
    if lv in LAYOUT_VARIANTS:
        return lv, seed
    snum = int(scene.get("scene_number") or 1)
    idx = (snum - 1 + (seed % 4)) % 4
    return LAYOUT_VARIANTS[idx], seed


def _sky_palette(mood: str) -> tuple[str, str, str, bool]:
    """Return (top_hex, mid_hex, bot_hex, is_night_or_dark)."""
    return {
        "day_sunny":      ("#1d6fe8", "#6ac2fc", "#dff1ff", False),
        "golden_sunset":  ("#3b1d5e", "#d95b52", "#ffbe6b", False),
        "starry_night":   ("#060919", "#101b3d", "#1c2e59", True),
        "cyber_neon":     ("#070618", "#1a1040", "#381259", True),
        "storm_overcast": ("#1e293b", "#475569", "#7d8da1", True),
        "red_emergency":  ("#24070c", "#5e111a", "#9e2324", True),
    }.get(mood, ("#1d6fe8", "#6ac2fc", "#dff1ff", False))


def _svg_cloud(cx: int, cy: int, scale: float, color: str, opacity: float) -> str:
    w, h = int(160 * scale), int(70 * scale)
    return (
        f'<ellipse cx="{cx}" cy="{cy}" rx="{w}" ry="{h}" fill="{color}" fill-opacity="{opacity}"/>'
        f'<ellipse cx="{cx - int(60 * scale)}" cy="{cy + int(20 * scale)}" rx="{int(100 * scale)}" ry="{int(50 * scale)}" fill="{color}" fill-opacity="{opacity}"/>'
        f'<ellipse cx="{cx + int(60 * scale)}" cy="{cy + int(15 * scale)}" rx="{int(90 * scale)}" ry="{int(45 * scale)}" fill="{color}" fill-opacity="{opacity}"/>'
    )


def _head_x_from_scene(scene) -> Optional[float]:
    """Stage x of the actor's head anchor (stickman_x * 1080), or None."""
    if not isinstance(scene, dict):
        return None
    try:
        return float(scene.get("stickman_x", 0.5)) * 1080.0
    except (TypeError, ValueError):
        return None


# Fidelity Round 5: bolt placement must stay clear of the actor's head.
# The thick bolt body spans ~124px either side of its centre line (plus
# branches to ~96px), and the head is ~59px radius, so a centre closer
# than ~220px to the head x can visually sit on the head once the camera
# crops/zooms (Round 4: F2 S05 bolt right on the actor's crown).
# _bolt_x therefore rejects centres inside the head zone; the 140..940
# band keeps the whole bolt inside the 1080px stage. No topic gating:
# the exclusion is purely geometric, from the scene anchor.
_BOLT_X_MIN, _BOLT_X_MAX = 140, 940
_BOLT_HEAD_CLEAR = 220


def _bolt_x(rng: random.Random, head_x: Optional[float] = None) -> int:
    """Bolt centre x: in-frame and clear of the head zone.

    head_x=None (bare sky calls with no scene) falls back to the stage
    centre, where the head usually sits in head-less compositions.
    """
    hx = 540.0
    if head_x is not None:
        try:
            hx = float(head_x)
        except (TypeError, ValueError):
            hx = 540.0
    for _ in range(8):
        lx = rng.randint(_BOLT_X_MIN, _BOLT_X_MAX)
        if abs(lx - hx) >= _BOLT_HEAD_CLEAR:
            return lx
    # Degenerate (head zone covers the band): farthest in-frame edge.
    return _BOLT_X_MIN if hx >= 540.0 else _BOLT_X_MAX


def _thick_lightning_bolt(lx: float, y_top: float, height: float = 640.0) -> str:
    """A thick, filled lightning bolt with glow + branches.

    Fidelity Round 4: the old storm/flash bolts were single polylines
    (stroke-width 4–6 in a 1080px-wide stage) that rendered as a
    hair-thin coloured thread, split into RGB fringes by the lens fx.
    This reuses the filled ``lightning_bolt`` asset polygon (the thick
    bolt that already reads clearly in storm frames), stretched to the
    requested height, wrapped in a soft glow and given two side
    branches. The bolt body is ~110px wide — an order of magnitude
    thicker than the old thread.
    """
    # Asset polygon in its 160x300 viewBox, centred on lx.
    _pts = [(94, 10), (38, 146), (78, 146), (46, 290), (132, 124), (88, 124)]
    _sc = height / 280.0

    def _poly(x_factor: float, y_pad: float) -> str:
        return " ".join(
            f"{lx + (px - 85.0) * _sc * x_factor:.0f},{y_top - y_pad + (py - 10.0) * _sc + y_pad:.0f}"
            for px, py in _pts
        )

    _mid_y = y_top + height * 0.45
    _br_y = y_top + height * 0.62
    return (
        f'<g data-bolt="thick">'
        f'<polygon points="{_poly(1.15, 26.0)}" fill="#fde047" fill-opacity="0.22"/>'
        f'<polyline points="{lx - 8:.0f},{_mid_y:.0f} {lx - 64:.0f},{_br_y:.0f} {lx - 96:.0f},{_br_y + 60:.0f}" fill="none" stroke="#fde047" stroke-width="13" stroke-linecap="round" stroke-linejoin="round" stroke-opacity="0.9"/>'
        f'<polyline points="{lx + 6:.0f},{y_top + height * 0.58:.0f} {lx + 58:.0f},{y_top + height * 0.72:.0f}" fill="none" stroke="#fde047" stroke-width="11" stroke-linecap="round" stroke-linejoin="round" stroke-opacity="0.9"/>'
        f'<polygon points="{_poly(0.55, 0.0)}" fill="#fde047" stroke="{INK}" stroke-width="5.5" stroke-linejoin="round"/>'
        f'</g>'
    )


def _svg_sky_v2(mood: str, rng: random.Random, floor_y: int = 1450, theme: Optional[str] = None,
                head_x: Optional[float] = None, lightning: Optional[bool] = None,
                skip_celestial: bool = False) -> str:
    # Fidelity Round 4: sun/moon discs only under an open sky. With
    # theme=None (bare calls / legacy callers) the discs are kept, so
    # existing pins are unchanged.
    # Until-round-2: skip_celestial suppresses the SUN disc/glow/rays
    # (day_sunny / golden_sunset) when the reconciled focal props
    # drawn for the scene already include a positioned sun — one
    # celestial body per sky. Clouds, stars and the starry-night
    # moon are unaffected (no diagram moon painter exists).
    # Stream C: the storm bolt is lightning evidence only. ``lightning``
    # is None for bare/legacy calls (bolt kept, pins unchanged); a
    # caller with a scene passes the shared
    # ``context_gate.scene_has_lightning_evidence`` verdict, and
    # lightning=False draws the storm cloud bank with NO bolt — a
    # storm_overcast mood from a theme default or a "fog"/"storm"
    # intent mood must not put a bolt in every shot of the episode.
    _celestial = str(theme or "").strip().lower() not in _NO_OPEN_SKY_THEMES
    # Until-round-2: the disc/glow block (sun moods only) is skipped
    # when the diagram draws its own sun; the moon block below still
    # keys off _celestial alone.
    _show_sun_disc = _celestial and not skip_celestial
    top, mid, bot, is_dark = _sky_palette(mood)
    # Fix-6 Stream B: a fully-submerged camera has no sky at all. The
    # old code suppressed only the discs, so clouds (day_sunny),
    # stars (starry_night) and lightning (storm_overcast) still
    # painted over the seabed. Underwater, every mood paints the
    # same water column — gradient + god rays + bubbles — tinted by
    # the mood palette, with no cloud/star/bolt of any other family.
    if str(theme or "").strip().lower() == "underwater_ocean":
        rays = "".join(
            f'<polygon points="{rx - 60},0 {rx + 60},0 {rx + 190},{floor_y} {rx - 130},{floor_y}" fill="#bae6fd" fill-opacity="0.10"/>'
            for rx in (240, 620, 900))
        bubbles = "".join(
            f'<circle cx="{rng.randint(60, 1020)}" cy="{rng.randint(80, floor_y - 60)}" r="{rng.randint(3, 10)}" fill="#e0f2fe" fill-opacity="0.30" stroke="#bae6fd" stroke-width="1.5"/>'
            for _ in range(16))
        motes = "".join(
            f'<circle cx="{rng.randint(30, 1050)}" cy="{rng.randint(40, floor_y - 40)}" r="2.5" fill="#e0f2fe" fill-opacity="0.35"/>'
            for _ in range(24))
        return (f'<g data-water-column="underwater_ocean">'
                f'<rect x="0" y="0" width="1080" height="{floor_y}" fill="url(#skyG)"/>'
                f"{rays}{bubbles}{motes}</g>")
    out = [
        f'<rect x="0" y="0" width="1080" height="{floor_y}" fill="url(#skyG)"/>',
    ]
    if mood == "day_sunny":
        sx = rng.randint(180, 900)
        if _show_sun_disc:
            out.append(f'<circle cx="{sx}" cy="220" r="130" fill="#fde047" fill-opacity="0.18"/>')
            out.append(f'<circle cx="{sx}" cy="220" r="88" fill="#fde047" fill-opacity="0.95" stroke="{INK}" stroke-width="4"/>')
            # Diagonal volumetric god rays
            out.append(f'<polygon points="{sx - 40},220 {sx + 40},220 {sx + 260},{floor_y} {sx - 180},{floor_y}" fill="#fef08a" fill-opacity="0.06"/>')
            out.append(f'<polygon points="{sx - 15},220 {sx + 75},220 {sx + 480},{floor_y} {sx + 120},{floor_y}" fill="#fef08a" fill-opacity="0.04"/>')
        for cx, cy, scale in [(200, 320, 1.0), (540, 180, 1.3), (820, 400, 0.8)]:
            out.append(_svg_cloud(cx, cy, scale, "#ffffff", 0.88))
    elif mood == "golden_sunset":
        sx = rng.randint(280, 780)
        sun_y = min(1380, floor_y - 70)
        if _show_sun_disc:
            out.append(f'<ellipse cx="{sx}" cy="{sun_y}" rx="220" ry="90" fill="#fb923c" fill-opacity="0.30"/>')
            out.append(f'<ellipse cx="{sx}" cy="{sun_y}" rx="140" ry="60" fill="#f97316" fill-opacity="0.90"/>')
            out.append(f'<polygon points="{sx - 90},{sun_y} {sx + 90},{sun_y} {sx + 380},0 {sx - 380},0" fill="#fdba74" fill-opacity="0.07"/>')
        for cx, cy in [(180, 900), (680, 780), (900, 1050)]:
            out.append(f'<ellipse cx="{cx}" cy="{cy}" rx="180" ry="28" fill="#fdba74" fill-opacity="0.55"/>')
    elif mood in ("starry_night", "cyber_neon"):
        out.append('<ellipse cx="540" cy="420" rx="680" ry="220" transform="rotate(-22 540 420)" fill="#6366f1" fill-opacity="0.10"/>')
        for _ in range(90):
            sx = rng.randint(14, 1066)
            sy = rng.randint(16, int(floor_y * 0.78))
            sr = rng.choice((1.8, 2.2, 3.0, 3.8, 4.6))
            op = rng.uniform(0.45, 0.98)
            col = rng.choice(("#ffffff", "#fef9c3", "#bae6fd", "#e9d5ff"))
            out.append(f'<circle cx="{sx}" cy="{sy}" r="{sr:.1f}" fill="{col}" fill-opacity="{op:.2f}"/>')
        if mood == "starry_night" and _celestial:
            mx = rng.randint(180, 880)
            my = rng.randint(160, 290)
            out.append(f'<circle cx="{mx}" cy="{my}" r="82" fill="#93c5fd" fill-opacity="0.16"/>')
            out.append(f'<circle cx="{mx}" cy="{my}" r="62" fill="#f1f5f9" fill-opacity="0.95"/>')
            out.append(f'<circle cx="{mx + 24}" cy="{my - 14}" r="54" fill="{top}"/>')
        else:
            for bx in (200, 540, 880):
                out.append(f'<polygon points="{bx - 20},{floor_y} {bx + 20},{floor_y} {bx + 8},0 {bx - 8},0" fill="white" fill-opacity="0.04"/>')
    elif mood == "storm_overcast":
        for cx, cy, rx, ry in [(200, 180, 340, 110), (500, 120, 420, 130), (800, 200, 360, 100), (350, 300, 500, 120)]:
            out.append(f'<ellipse cx="{cx}" cy="{cy}" rx="{rx}" ry="{ry}" fill="#334155" fill-opacity="0.82"/>')
        if lightning is not False:
            lx = _bolt_x(rng, head_x)
            out.append(_thick_lightning_bolt(lx, 180))
    elif mood == "red_emergency":
        out.append('<rect x="0" y="0" width="1080" height="1920" fill="#991b1b" fill-opacity="0.20"/>')
    return "\n".join(out)


def _svg_sky_backdrop(mood: str, rng: random.Random, floor_y: int = 1450, theme: Optional[str] = None,
                      head_x: Optional[float] = None, lightning: Optional[bool] = None,
                      skip_celestial: bool = False) -> str:
    return _svg_sky_v2(mood, rng, floor_y, theme=theme, head_x=head_x, lightning=lightning,
                       skip_celestial=skip_celestial)


def _svg_perspective_room(
    wall_top: str,
    wall_bot: str,
    side_col: str,
    floor_top: str,
    floor_bot: str,
    trim_col: str = "#1c2234",
    tile_lines: bool = False,
    floor_y: int = 1460,
) -> str:
    floor_lines = []
    floor_h = max(240, 1920 - floor_y)
    for fx in range(-360, 1480, 180):
        tx = 540 + (fx - 540) * 0.62
        floor_lines.append(
            f'<line x1="{tx:.1f}" y1="{floor_y}" x2="{fx:.1f}" y2="1920" stroke="#000000" stroke-opacity="0.20" stroke-width="3"/>'
        )
    if tile_lines:
        for frac in (0.20, 0.45, 0.72):
            fy = int(floor_y + floor_h * frac)
            floor_lines.append(
                f'<line x1="0" y1="{fy}" x2="1080" y2="{fy}" stroke="#000000" stroke-opacity="0.16" stroke-width="3"/>'
            )
    side_in_y = max(60, floor_y - 82)
    return f"""
    <rect x="0" y="0" width="1080" height="{floor_y}" fill="url(#backWallG)"/>
    <polygon points="0,0 1080,0 1080,26 0,26" fill="{trim_col}" fill-opacity="0.35"/>
    <polygon points="360,0 720,0 920,{floor_y} 160,{floor_y}" fill="#fef9c3" fill-opacity="0.06"/>
    <polygon points="0,0 108,82 108,{side_in_y} 0,{floor_y}" fill="{side_col}" fill-opacity="0.45"/>
    <polygon points="1080,0 972,82 972,{side_in_y} 1080,{floor_y}" fill="{side_col}" fill-opacity="0.45"/>
    <line x1="108" y1="82" x2="108" y2="{side_in_y}" stroke="{INK}" stroke-opacity="0.24" stroke-width="3"/>
    <line x1="972" y1="82" x2="972" y2="{side_in_y}" stroke="{INK}" stroke-opacity="0.24" stroke-width="3"/>
    <rect x="0" y="{floor_y-26}" width="1080" height="26" fill="{trim_col}" stroke="{INK}" stroke-width="5"/>
    <rect x="0" y="{floor_y}" width="1080" height="{floor_h}" fill="url(#floorG)"/>
    <line x1="0" y1="{floor_y}" x2="1080" y2="{floor_y}" stroke="{INK}" stroke-width="6"/>
    {''.join(floor_lines)}
    """


def _svg_window(x: int, y: int, w: int, h: int, mood: str, rng: random.Random, blinds: bool = False) -> str:
    top, _, bot, is_dark = _sky_palette(mood)
    pane = [
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="12" fill="{top}" stroke="{INK}" stroke-width="6"/>',
        f'<rect x="{x+10}" y="{y+10}" width="{w-20}" height="{h-20}" rx="6" fill="{bot}" fill-opacity="0.32"/>',
    ]
    if is_dark:
        for _ in range(18):
            sx = rng.randint(x + 18, x + w - 18)
            sy = rng.randint(y + 18, y + h - 40)
            pane.append(f'<circle cx="{sx}" cy="{sy}" r="2.5" fill="#fef9c3"/>')
        pane.append(f'<circle cx="{x + w - 58}" cy="{y + 62}" r="24" fill="#fef08a"/>')
    else:
        # Distant skyline / clouds inside window
        pane.append(f'<rect x="{x+18}" y="{y+h-95}" width="46" height="85" fill="#64748b" fill-opacity="0.55"/>')
        pane.append(f'<rect x="{x+74}" y="{y+h-135}" width="56" height="125" fill="#475569" fill-opacity="0.55"/>')
        pane.append(f'<rect x="{x+142}" y="{y+h-105}" width="52" height="95" fill="#64748b" fill-opacity="0.55"/>')
    if blinds:
        for by in range(y + 16, y + int(h * 0.48), 18):
            pane.append(f'<line x1="{x+8}" y1="{by}" x2="{x+w-8}" y2="{by}" stroke="#e2e8f0" stroke-width="5"/>')
    pane.append(f'<line x1="{x + w//2}" y1="{y}" x2="{x + w//2}" y2="{y + h}" stroke="{INK}" stroke-width="5"/>')
    pane.append(f'<line x1="{x}" y1="{y + h//2}" x2="{x + w}" y2="{y + h//2}" stroke="{INK}" stroke-width="5"/>')
    return "\n".join(pane)


def _svg_bookshelf(x: int, floor_y: int, w: int, h: int, rng: random.Random) -> str:
    """Human-scale bookshelf (390-430px tall = 1.9m-2.1m!)."""
    top_y = floor_y - h
    cols = ["#ef4444", "#3b82f6", "#eab308", "#22c55e", "#a855f7", "#ec4899"]
    out = [
        f'<rect x="{x}" y="{top_y}" width="{w}" height="{h}" rx="10" fill="#7c4a2d" stroke="{INK}" stroke-width="6"/>',
    ]
    rows = 4
    rh = (h - 24) / rows
    for r in range(rows):
        sy = top_y + 12 + r * rh
        out.append(f'<rect x="{x+12}" y="{sy+4:.1f}" width="{w-24}" height="{rh-10:.1f}" fill="#4a2b18"/>')
        bx = x + 20
        while bx < x + w - 34:
            bw = rng.randint(16, 26)
            bh = rng.randint(int(rh * 0.58), int(rh * 0.82))
            bc = rng.choice(cols)
            out.append(f'<rect x="{bx}" y="{sy + rh - 8 - bh:.1f}" width="{bw}" height="{bh}" rx="3" fill="{bc}" stroke="{INK}" stroke-width="2.5"/>')
            bx += bw + 4
    return "\n".join(out)


def _svg_desk_and_chair(desk_x: int, desk_w: int, floor_y: int, chair_x: int, rng: random.Random) -> str:
    """Human-scale waist-high desk + detailed ergonomic rolling chair, keyboard, mouse, paper stacks & pen cup."""
    desk_y = floor_y - 160  # 1300px = 0.78m waist height!
    out = [
        # Rolling Ergonomic Swivel Chair (headrest, mesh backrest, armrests, seat & 5-star caster wheels)
        f'<rect x="{chair_x - 30}" y="{floor_y - 252}" width="60" height="24" rx="10" fill="#1e293b" stroke="{INK}" stroke-width="4"/>',
        f'<rect x="{chair_x - 48}" y="{floor_y - 224}" width="96" height="114" rx="18" fill="#334155" stroke="{INK}" stroke-width="5"/>',
        f'<rect x="{chair_x - 36}" y="{floor_y - 210}" width="72" height="84" rx="12" fill="#475569"/>',
        f'<rect x="{chair_x - 58}" y="{floor_y - 134}" width="16" height="44" rx="6" fill="#1e293b" stroke="{INK}" stroke-width="4"/>',
        f'<rect x="{chair_x + 42}" y="{floor_y - 134}" width="16" height="44" rx="6" fill="#1e293b" stroke="{INK}" stroke-width="4"/>',
        f'<rect x="{chair_x - 52}" y="{floor_y - 108}" width="104" height="22" rx="8" fill="#1e293b" stroke="{INK}" stroke-width="4.5"/>',
        f'<rect x="{chair_x - 9}" y="{floor_y - 86}" width="18" height="62" fill="#64748b" stroke="{INK}" stroke-width="4"/>',
        f'<path d="M{chair_x},{floor_y - 28} L{chair_x - 52},{floor_y - 10} M{chair_x},{floor_y - 28} L{chair_x + 52},{floor_y - 10}" stroke="#1e293b" stroke-width="9" stroke-linecap="round"/>',
        f'<circle cx="{chair_x - 54}" cy="{floor_y - 7}" r="8" fill="#0f172a" stroke="{INK}" stroke-width="3"/>',
        f'<circle cx="{chair_x}" cy="{floor_y - 7}" r="8" fill="#0f172a" stroke="{INK}" stroke-width="3"/>',
        f'<circle cx="{chair_x + 54}" cy="{floor_y - 7}" r="8" fill="#0f172a" stroke="{INK}" stroke-width="3"/>',
        # Under-desk shadow & side drawer cabinet + wastebasket
        f'<rect x="{desk_x + 18}" y="{desk_y + 22}" width="{desk_w - 36}" height="138" fill="#05070e" fill-opacity="0.16"/>',
        f'<rect x="{desk_x + 18}" y="{desk_y + 22}" width="26" height="138" fill="#475569" stroke="{INK}" stroke-width="5"/>',
        f'<rect x="{desk_x + desk_w - 134}" y="{desk_y + 22}" width="116" height="138" rx="6" fill="#64748b" stroke="{INK}" stroke-width="5"/>',
        f'<line x1="{desk_x + desk_w - 122}" y1="{desk_y + 68}" x2="{desk_x + desk_w - 30}" y2="{desk_y + 68}" stroke="{INK}" stroke-width="4"/>',
        f'<line x1="{desk_x + desk_w - 122}" y1="{desk_y + 114}" x2="{desk_x + desk_w - 30}" y2="{desk_y + 114}" stroke="{INK}" stroke-width="4"/>',
        f'<rect x="{desk_x + desk_w - 86}" y="{desk_y + 40}" width="24" height="8" rx="3" fill="#cbd5e1"/>',
        f'<rect x="{desk_x + desk_w - 86}" y="{desk_y + 86}" width="24" height="8" rx="3" fill="#cbd5e1"/>',
        # Mesh trash bin under desk
        f'<polygon points="{desk_x + 62},{floor_y - 68} {desk_x + 114},{floor_y - 68} {desk_x + 106},{floor_y - 4} {desk_x + 70},{floor_y - 4}" fill="#475569" stroke="{INK}" stroke-width="4"/>',
        # Desk tabletop (y=1300)
        f'<rect x="{desk_x}" y="{desk_y}" width="{desk_w}" height="24" rx="6" fill="#c48a58" stroke="{INK}" stroke-width="5.5"/>',
        # Dual monitors ON desk + sticky notes
        f'<rect x="{desk_x + 70}" y="{desk_y - 108}" width="166" height="96" rx="8" fill="#1e293b" stroke="{INK}" stroke-width="5"/>',
        f'<rect x="{desk_x + 80}" y="{desk_y - 98}" width="146" height="76" rx="4" fill="#38bdf8"/>',
        f'<rect x="{desk_x + 144}" y="{desk_y - 12}" width="18" height="12" fill="#64748b" stroke="{INK}" stroke-width="3"/>',
        f'<rect x="{desk_x + 252}" y="{desk_y - 102}" width="150" height="90" rx="8" fill="#1e293b" stroke="{INK}" stroke-width="5"/>',
        f'<rect x="{desk_x + 262}" y="{desk_y - 92}" width="130" height="70" rx="4" fill="#818cf8"/>',
        f'<rect x="{desk_x + 318}" y="{desk_y - 12}" width="18" height="12" fill="#64748b" stroke="{INK}" stroke-width="3"/>',
        f'<rect x="{desk_x + 220}" y="{desk_y - 94}" width="22" height="22" rx="2" fill="#fde047" stroke="{INK}" stroke-width="2.5"/>',
        # Keyboard, mouse & paper stack + pen holder on desk
        f'<rect x="{desk_x + 135}" y="{desk_y - 8}" width="110" height="9" rx="3" fill="#334155" stroke="{INK}" stroke-width="3"/>',
        f'<ellipse cx="{desk_x + 268}" cy="{desk_y - 5}" rx="12" ry="6" fill="#475569" stroke="{INK}" stroke-width="3"/>',
        f'<rect x="{desk_x + 16}" y="{desk_y - 26}" width="44" height="26" rx="2" fill="#f8fafc" stroke="{INK}" stroke-width="3.5"/>',
        f'<line x1="{desk_x + 16}" y1="{desk_y - 17}" x2="{desk_x + 60}" y2="{desk_y - 17}" stroke="#94a3b8" stroke-width="2.5"/>',
        f'<line x1="{desk_x + 16}" y1="{desk_y - 9}" x2="{desk_x + 60}" y2="{desk_y - 9}" stroke="#94a3b8" stroke-width="2.5"/>',
        # Pen cup + pens + coffee mug
        f'<rect x="{desk_x + desk_w - 118}" y="{desk_y - 32}" width="22" height="32" rx="3" fill="#0ea5e9" stroke="{INK}" stroke-width="3.5"/>',
        f'<line x1="{desk_x + desk_w - 112}" y1="{desk_y - 32}" x2="{desk_x + desk_w - 116}" y2="{desk_y - 48}" stroke="#ef4444" stroke-width="4" stroke-linecap="round"/>',
        f'<line x1="{desk_x + desk_w - 104}" y1="{desk_y - 32}" x2="{desk_x + desk_w - 101}" y2="{desk_y - 46}" stroke="#facc15" stroke-width="4" stroke-linecap="round"/>',
        # Desk lamp
        f'<path d="M{desk_x + desk_w - 50},{desk_y} L{desk_x + desk_w - 34},{desk_y - 95} L{desk_x + desk_w - 78},{desk_y - 110}" fill="none" stroke="#475569" stroke-width="8" stroke-linecap="round"/>',
        f'<polygon points="{desk_x + desk_w - 96},{desk_y - 118} {desk_x + desk_w - 60},{desk_y - 104} {desk_x + desk_w - 84},{desk_y - 84}" fill="#facc15" stroke="{INK}" stroke-width="4"/>',
    ]
    return "\n".join(out)


def _svg_potted_plant(cx: int, floor_y: int, scale: float = 1.0) -> str:
    pw = int(68 * scale)
    ph = int(64 * scale)
    return f'''
      <polygon points="{cx-pw//2},{floor_y-ph} {cx+pw//2},{floor_y-ph} {cx+int(pw*0.38)},{floor_y} {cx-int(pw*0.38)},{floor_y}" fill="#c25e3e" stroke="{INK}" stroke-width="5"/>
      <ellipse cx="{cx-26*scale:.0f}" cy="{floor_y-ph-34*scale:.0f}" rx="{28*scale:.0f}" ry="{16*scale:.0f}" transform="rotate(-32 {cx-26*scale:.0f} {floor_y-ph-34*scale:.0f})" fill="#22c55e" stroke="{INK}" stroke-width="4.5"/>
      <ellipse cx="{cx+26*scale:.0f}" cy="{floor_y-ph-34*scale:.0f}" rx="{28*scale:.0f}" ry="{16*scale:.0f}" transform="rotate(32 {cx+26*scale:.0f} {floor_y-ph-34*scale:.0f})" fill="#16a34a" stroke="{INK}" stroke-width="4.5"/>
      <ellipse cx="{cx}" cy="{floor_y-ph-54*scale:.0f}" rx="{18*scale:.0f}" ry="{38*scale:.0f}" fill="#4ade80" stroke="{INK}" stroke-width="4.5"/>
    '''


def _svg_outdoor_tree(cx: int, ground_y: int, h: int, col: str, hi: str) -> str:
    """Human-scale tree (420-540px tall vs 285px outdoor stickman!)."""
    trunk_h = int(h * 0.42)
    r = int(h * 0.28)
    cy = ground_y - trunk_h - int(r * 0.55)
    return f'''
      <rect x="{cx - 18}" y="{ground_y - trunk_h}" width="36" height="{trunk_h}" rx="8" fill="#6d432a" stroke="{INK}" stroke-width="5"/>
      <circle cx="{cx - int(r*0.48)}" cy="{cy + int(r*0.25)}" r="{int(r*0.72)}" fill="{col}" stroke="{INK}" stroke-width="5"/>
      <circle cx="{cx + int(r*0.48)}" cy="{cy + int(r*0.25)}" r="{int(r*0.72)}" fill="{col}" stroke="{INK}" stroke-width="5"/>
      <circle cx="{cx}" cy="{cy - int(r*0.18)}" r="{r}" fill="{hi}" stroke="{INK}" stroke-width="5"/>
    '''


def _svg_city_building(
    x: int,
    w: int,
    ground_y: int,
    body_col: str,
    accent_col: str,
    mood: str,
    rng: random.Random,
    shop_label: str = "CAFE",
    awning_col: str = "#ef4444",
) -> str:
    """
    Human-scale multi-story building (extends off top of frame y=-60..1450)
    with 310px-tall ground-floor shopfront (taller than 285px actor!).
    """
    is_dark = mood in ("starry_night", "cyber_neon", "red_emergency")
    out = [
        f'<rect x="{x}" y="-40" width="{w}" height="{ground_y + 40}" fill="{body_col}" stroke="{INK}" stroke-width="6"/>',
        # Side architectural shadow
        f'<rect x="{x + w - 28}" y="-40" width="28" height="{ground_y + 40}" fill="#000000" fill-opacity="0.14"/>',
    ]
    # Rooftop water tower & AC unit cluster
    wt_x = x + w - 72
    out.append(f'<rect x="{wt_x}" y="8" width="48" height="58" rx="6" fill="#475569" stroke="{INK}" stroke-width="4"/>')
    out.append(f'<polygon points="{wt_x - 6},8 {wt_x + 54},8 {wt_x + 24},-32" fill="#334155" stroke="{INK}" stroke-width="4"/>')
    for ac_i in range(rng.randint(1, 3)):
        ac_x = x + 18 + ac_i * 54
        if ac_x + 40 < wt_x:
            out.append(f'<rect x="{ac_x}" y="18" width="40" height="28" rx="4" fill="#64748b" stroke="{INK}" stroke-width="3"/>')

    # Upper floor windows (290px per story) + plant variety
    cols = max(2, (w - 48) // 82)
    win_w = 46
    gap = (w - cols * win_w) / (cols + 1)
    win_rows = list(range(120, ground_y - 360, 220))
    for r_idx, wy in enumerate(win_rows):
        for c in range(cols):
            wx = x + gap + c * (win_w + gap)
            lit = rng.random() < (0.65 if is_dark else 0.25)
            wcol = "#fde047" if lit else ("#1e293b" if is_dark else "#93c5fd")
            out.append(f'<rect x="{wx:.0f}" y="{wy}" width="{win_w}" height="92" rx="6" fill="{wcol}" stroke="{INK}" stroke-width="4.5"/>')
            out.append(f'<line x1="{wx:.0f}" y1="{wy+46}" x2="{wx+win_w:.0f}" y2="{wy+46}" stroke="{INK}" stroke-width="3.5"/>')
            if rng.random() < 0.18:
                out.append(f'<circle cx="{wx + win_w / 2:.0f}" cy="{wy + 64}" r="14" fill="#16a34a" fill-opacity="0.78"/>')
                out.append(f'<rect x="{wx + win_w / 2 - 4:.0f}" y="{wy + 74}" width="8" height="16" fill="#854d0e"/>')
        # Floor ledge
        out.append(f'<rect x="{x - 6}" y="{wy + 135}" width="{w + 12}" height="16" rx="4" fill="{accent_col}" stroke="{INK}" stroke-width="4"/>')

    # Security camera bracket on street-level corner
    cam_x = x + w - 18
    cam_y = ground_y - 420
    out.append(f'<rect x="{cam_x - 14}" y="{cam_y}" width="22" height="12" rx="3" fill="#1e293b" stroke="{INK}" stroke-width="2.5"/>')
    out.append(f'<circle cx="{cam_x - 3}" cy="{cam_y + 6}" r="4" fill="#374151"/>')

    # Ground-floor shopfront: 310px tall (y = ground_y - 310 .. ground_y) -> taller than 285px human!
    shop_y = ground_y - 310
    out.append(f'<rect x="{x + 12}" y="{shop_y}" width="{w - 24}" height="310" fill="#1e293b" stroke="{INK}" stroke-width="5"/>')
    # Warm lit shop interior glass
    glass_col = "#fef08a" if is_dark else "#bae6fd"
    out.append(f'<rect x="{x + 26}" y="{shop_y + 68}" width="{w - 52}" height="216" rx="6" fill="{glass_col}" fill-opacity="0.88" stroke="{INK}" stroke-width="4.5"/>')
    # Glass door frame
    door_w = min(96, int((w - 60) * 0.42))
    out.append(f'<rect x="{x + 34}" y="{shop_y + 78}" width="{door_w}" height="232" fill="#38bdf8" fill-opacity="0.45" stroke="{INK}" stroke-width="4.5"/>')
    out.append(f'<circle cx="{x + 34 + door_w - 16}" cy="{shop_y + 204}" r="6" fill="{INK}"/>')
    # Striped awning + Neon sign
    out.append(f'<polygon points="{x-8},{shop_y+56} {x+w+8},{shop_y+56} {x+w-4},{shop_y+14} {x+4},{shop_y+14}" fill="{awning_col}" stroke="{INK}" stroke-width="5"/>')
    sign_col = "#22d3ee" if mood == "cyber_neon" else "#fde047"
    out.append(f'<rect x="{x + w//2 - 68}" y="{shop_y - 44}" width="136" height="44" rx="8" fill="#0f172a" stroke="{sign_col}" stroke-width="4"/>')
    out.append(f'<text x="{x + w//2}" y="{shop_y - 14}" text-anchor="middle" font-family="sans-serif" font-weight="800" font-size="22" fill="{sign_col}">{xml_esc(shop_label)}</text>')
    return "\n".join(out)


def _svg_weather_overlay(hints: dict, mood: str, rng: random.Random) -> str:
    """Render weather FX based on bg_detail_hints.weather."""
    weather = str(hints.get("weather") or "").strip().lower()
    parts: list[str] = []

    if weather in ("rain", "storm"):
        for _ in range(70):
            rx = rng.randint(0, 1080)
            ry = rng.randint(-200, 1800)
            parts.append(
                f'<line x1="{rx}" y1="{ry}" x2="{rx - 18}" y2="{ry + 90}" '
                f'stroke="#93c5fd" stroke-width="2.5" stroke-opacity="0.35"/>'
            )
        for px in (200, 480, 760, 950):
            parts.append(
                f'<ellipse cx="{px}" cy="1480" rx="{rng.randint(40, 90)}" ry="12" '
                f'fill="#bae6fd" fill-opacity="0.28"/>'
            )
    elif weather == "snow":
        for _ in range(50):
            sx = rng.randint(0, 1080)
            sy = rng.randint(0, 1800)
            sr = rng.randint(4, 14)
            parts.append(f'<circle cx="{sx}" cy="{sy}" r="{sr}" fill="white" fill-opacity="0.75"/>')
    elif weather == "fog":
        parts.append(_fog_bands("white", "0.12", (600, 900, 1200), 120))
    return "\n".join(parts)


SPECIAL_ELEMENT_RENDERERS = {
    "cracked_ceiling": lambda rng: '<polyline points="540,0 510,95 555,165 495,250" fill="none" stroke="#141724" stroke-width="5" stroke-opacity="0.65"/>',
    "broken_window": lambda rng: '<polygon points="780,360 880,390 835,470 760,440" fill="#bae6fd" fill-opacity="0.35" stroke="#141724" stroke-width="4"/>',
    "puddle": lambda rng: '<ellipse cx="420" cy="1485" rx="115" ry="18" fill="#60a5fa" fill-opacity="0.35" stroke="#141724" stroke-width="3"/>',
    "graffiti": lambda rng: '<path d="M70,1340 Q120,1280 175,1335 T270,1315" fill="none" stroke="#ec4899" stroke-width="8" stroke-linecap="round" stroke-opacity="0.7"/>',
    "smoke": lambda rng: '<ellipse cx="540" cy="340" rx="180" ry="65" fill="#64748b" fill-opacity="0.28"/><ellipse cx="620" cy="270" rx="130" ry="50" fill="#94a3b8" fill-opacity="0.24"/>',
    "fire": lambda rng: '<polygon points="360,1450 400,1310 440,1450" fill="#f97316" fill-opacity="0.85"/><polygon points="380,1450 400,1350 420,1450" fill="#fde047" fill-opacity="0.9"/>',
    # ── Phase 2 additions: shore / treasure / ship / cave / street props ──
    "palm_tree": lambda rng: '<path d="M150,1420 Q140,1200 155,1060" fill="none" stroke="#141724" stroke-width="14" stroke-linecap="round"/><path d="M155,1060 Q90,990 30,1010 Q90,1040 150,1080" fill="#22c55e" stroke="#141724" stroke-width="4"/><path d="M155,1060 Q230,990 290,1020 Q220,1045 160,1080" fill="#22c55e" stroke="#141724" stroke-width="4"/><path d="M155,1060 Q150,970 190,930 Q170,1010 160,1080" fill="#16a34a" stroke="#141724" stroke-width="4"/><circle cx="150" cy="1085" r="16" fill="#92400e" stroke="#141724" stroke-width="4"/><circle cx="172" cy="1092" r="13" fill="#92400e" stroke="#141724" stroke-width="4"/>',
    "treasure_chest": lambda rng: '<rect x="680" y="1420" width="160" height="80" rx="8" fill="#92400e" stroke="#141724" stroke-width="5"/><path d="M680,1432 Q760,1360 840,1432 L840,1420 L680,1420 Z" fill="#b45309" stroke="#141724" stroke-width="5"/><rect x="748" y="1440" width="24" height="30" rx="4" fill="#fbbf24" stroke="#141724" stroke-width="4"/><circle cx="712" cy="1412" r="9" fill="#fbbf24" stroke="#141724" stroke-width="3"/><circle cx="790" cy="1408" r="8" fill="#fbbf24" stroke="#141724" stroke-width="3"/>',
    "gold_coins": lambda rng: '<ellipse cx="620" cy="1560" rx="90" ry="20" fill="#f59e0b" stroke="#141724" stroke-width="4"/><ellipse cx="600" cy="1548" rx="55" ry="14" fill="#fbbf24" stroke="#141724" stroke-width="3"/><ellipse cx="650" cy="1542" rx="40" ry="12" fill="#fde047" stroke="#141724" stroke-width="3"/><circle cx="620" cy="1532" r="12" fill="#fde047" stroke="#141724" stroke-width="3"/>',
    "anchor": lambda rng: '<circle cx="880" cy="1360" r="22" fill="none" stroke="#141724" stroke-width="8"/><line x1="880" y1="1382" x2="880" y2="1500" stroke="#141724" stroke-width="9" stroke-linecap="round"/><line x1="830" y1="1420" x2="930" y2="1420" stroke="#141724" stroke-width="8" stroke-linecap="round"/><path d="M820,1440 Q880,1530 940,1440" fill="none" stroke="#141724" stroke-width="9" stroke-linecap="round"/>',
    "barrel": lambda rng: '<path d="M160,1440 L150,1580 Q200,1600 250,1580 L240,1440 Q200,1425 160,1440 Z" fill="#92400e" stroke="#141724" stroke-width="5"/><line x1="155" y1="1480" x2="245" y2="1480" stroke="#141724" stroke-width="4"/><line x1="152" y1="1540" x2="248" y2="1540" stroke="#141724" stroke-width="4"/>',
    "stalagmite": lambda rng: '<polygon points="130,1460 165,1280 200,1460" fill="#94a3b8" stroke="#141724" stroke-width="4"/><polygon points="205,1460 230,1340 258,1460" fill="#64748b" stroke="#141724" stroke-width="4"/>',
    "crystal_cluster": lambda rng: '<polygon points="820,1500 845,1380 870,1500" fill="#67e8f9" stroke="#141724" stroke-width="4"/><polygon points="860,1500 890,1410 918,1500" fill="#22d3ee" stroke="#141724" stroke-width="4"/><polygon points="800,1500 815,1440 832,1500" fill="#a5f3fc" stroke="#141724" stroke-width="4"/>',
    "torch_wall": lambda rng: '<line x1="900" y1="520" x2="900" y2="580" stroke="#78350f" stroke-width="10" stroke-linecap="round"/><polygon points="878,520 900,450 922,520" fill="#f97316" stroke="#141724" stroke-width="3"/><polygon points="890,520 900,480 910,520" fill="#fde047"/>',
    "ship_wheel": lambda rng: '<circle cx="880" cy="900" r="62" fill="none" stroke="#78350f" stroke-width="10"/><circle cx="880" cy="900" r="16" fill="#92400e" stroke="#141724" stroke-width="4"/><line x1="880" y1="820" x2="880" y2="980" stroke="#78350f" stroke-width="8"/><line x1="800" y1="900" x2="960" y2="900" stroke="#78350f" stroke-width="8"/><line x1="824" y1="844" x2="936" y2="956" stroke="#78350f" stroke-width="8"/><line x1="936" y1="844" x2="824" y2="956" stroke="#78350f" stroke-width="8"/>',
    "lifebuoy": lambda rng: '<circle cx="150" cy="620" r="52" fill="#f8fafc" stroke="#141724" stroke-width="5"/><circle cx="150" cy="620" r="26" fill="none" stroke="#141724" stroke-width="5"/><path d="M112,584 L136,608 M188,584 L164,608 M112,656 L136,632 M188,656 L164,632" stroke="#ef4444" stroke-width="12"/>',
    "seagull": lambda rng: '<path d="M250,300 Q275,282 300,300 Q325,282 350,300" fill="none" stroke="#141724" stroke-width="5" stroke-linecap="round"/><path d="M330,250 Q350,236 370,250 Q390,236 410,250" fill="none" stroke="#141724" stroke-width="4" stroke-linecap="round"/>',
    "sand_dune": lambda rng: '<path d="M240,1700 Q420,1620 540,1680 Q680,1740 840,1680 L840,1920 L240,1920 Z" fill="#fde68a" stroke="#141724" stroke-width="4"/>',
    "wooden_sign": lambda rng: '<line x1="140" y1="820" x2="140" y2="1000" stroke="#78350f" stroke-width="10"/><rect x="60" y="850" width="170" height="70" rx="8" fill="#b45309" stroke="#141724" stroke-width="5"/><line x1="80" y1="875" x2="210" y2="875" stroke="#fde68a" stroke-width="5" stroke-linecap="round"/><line x1="95" y1="895" x2="195" y2="895" stroke="#fde68a" stroke-width="5" stroke-linecap="round"/>',
    "hanging_lantern": lambda rng: '<line x1="540" y1="120" x2="540" y2="180" stroke="#141724" stroke-width="5"/><rect x="505" y="180" width="70" height="90" rx="14" fill="#f59e0b" stroke="#141724" stroke-width="5" fill-opacity="0.9"/><line x1="505" y1="210" x2="575" y2="210" stroke="#b45309" stroke-width="4"/><line x1="505" y1="240" x2="575" y2="240" stroke="#b45309" stroke-width="4"/><circle cx="540" cy="290" r="8" fill="#fde047"/>',
}

# Anchor point (absolute 1080x1920 coords) of each special element, used to
# reposition/rescale the dict form {"key", "x", "y", "scale"} (x/y normalized).
SPECIAL_ELEMENT_ANCHORS = {
    "cracked_ceiling": (525, 100),
    "broken_window": (820, 415),
    "puddle": (420, 1485),
    "graffiti": (170, 1310),
    "smoke": (580, 305),
    "fire": (400, 1450),
    "palm_tree": (150, 1420),
    "treasure_chest": (760, 1500),
    "gold_coins": (620, 1560),
    "anchor": (880, 1480),
    "barrel": (200, 1520),
    "stalagmite": (195, 1460),
    "crystal_cluster": (860, 1500),
    "torch_wall": (900, 520),
    "ship_wheel": (880, 900),
    "lifebuoy": (150, 620),
    "seagull": (300, 300),
    "sand_dune": (540, 1700),
    "wooden_sign": (140, 900),
    "hanging_lantern": (540, 240),
}

ATMOSPHERE_OVERLAYS = {
    "horror": {"color": "#120610", "opacity": 0.24},
    "comedy": {"color": "#fef9c3", "opacity": 0.08},
    "epic": {"color": "#1e1b4b", "opacity": 0.18},
    "calm": {"color": "#f0fdf4", "opacity": 0.06},
    "tense": {"color": "#090d1a", "opacity": 0.26},
}

COLOR_SCRIPT_PALETTES = {
    "midnight_indigo": ("#0f172a", "#38bdf8", 0.18),
    "crimson_noir":    ("#2a060d", "#dc2626", 0.22),
    "frost_cyan":      ("#082f49", "#7dd3fc", 0.20),
    "shadow_violet":   ("#1e1035", "#9333ea", 0.22),
    "amber_panic":     ("#291505", "#f59e0b", 0.18),
    "pitch_black_red": ("#050508", "#ef4444", 0.34),
    "emerald_toxic":   ("#052e16", "#22c55e", 0.18),
    "golden_cinema":   ("#271705", "#fbbf24", 0.15),
    "cyber_magenta":   ("#1f0836", "#ec4899", 0.20),
}


def _uses_texture_kit_hints(hints: dict) -> bool:
    """True when the scene uses the NEW Phase 2 hint forms (dict-placed special
    elements or one of the 14 new element keys). Legacy string-only hints with
    the original 6 keys return False so old projects keep the old render path.
    """
    elems = hints.get("special_elements") or []
    if isinstance(elems, (str, dict)):
        elems = [elems]
    for elem in elems:
        if isinstance(elem, dict):
            return True
        if isinstance(elem, str) and elem.strip().lower() in _NEW_SPECIAL_ELEMENT_KEYS:
            return True
    return False


_NEW_SPECIAL_ELEMENT_KEYS = frozenset({
    "palm_tree", "treasure_chest", "gold_coins", "anchor", "barrel",
    "stalagmite", "crystal_cluster", "torch_wall", "ship_wheel", "lifebuoy",
    "seagull", "sand_dune", "wooden_sign", "hanging_lantern",
})


def _texture_kit_defs_inner(scene: Optional[dict]) -> str:
    """Seeded texture_kit filter defs (inner XML) or "" when unavailable.

    Fail-safe: any import/render problem returns "" so the caller falls back
    to the legacy path instead of breaking the render.
    """
    try:
        from modules.texture_kit import svg_filter_defs
        _, seed = _resolve_layout_and_seed(scene)
        inner = svg_filter_defs(seed=seed)
        if inner.startswith("<defs>") and inner.endswith("</defs>"):
            return inner[len("<defs>"):-len("</defs>")]
        return inner
    except Exception:
        return ""


def _inject_svg_defs(svg_text: str, defs_inner: str) -> str:
    """Insert filter defs into the existing <defs> block (or create one)."""
    if "</defs>" in svg_text:
        return svg_text.replace("</defs>", defs_inner + "</defs>", 1)
    idx = svg_text.find(">")
    if idx == -1:
        return svg_text
    return svg_text[:idx + 1] + "<defs>" + defs_inner + "</defs>" + svg_text[idx + 1:]


def _insert_after_defs(svg_text: str, fragment: str) -> str:
    """Insert ``fragment`` at the background layer: right after ``</defs>``.

    SVGs built through _svg_wrap (every backdrop path except a custom
    scene_graph) carry their defs first, so the wash lands before all
    body content — including the hero — and can never wash the hero.
    A defs-less SVG (custom scene_graph) gets the fragment right after
    the opening <svg> tag, which is the same background position.
    """
    idx = svg_text.find("</defs>")
    if idx != -1:
        cut = idx + len("</defs>")
        return svg_text[:cut] + fragment + svg_text[cut:]
    idx = svg_text.find(">")
    if idx == -1:
        return svg_text + fragment
    return svg_text[:idx + 1] + fragment + svg_text[idx + 1:]


def _flag_unknown_bg_hint(scene: dict, reason: str) -> None:
    """Flag an unknown bg_detail_hints key/value — ONLY when the scene
    already carries a ``review_reasons`` list.

    The task's parenthetical ("khi scene có trường đó") is load-bearing:
    build_scene_svg must never mutate an input scene (Phase 8 pin), so
    a fresh scene gains no fields here; a scene already under review
    (apply_background_qa created its review_reasons) gets the reason
    appended (deduplicated) and needs_review set. Never raises.
    """
    try:
        existing = scene.get("review_reasons")
        if not isinstance(existing, list):
            return
        scene["needs_review"] = True
        if reason not in existing:
            existing.append(reason)
    except Exception:
        pass


def _mark_scene_needs_review(scene: dict, reason: str) -> None:
    """Flag a scene for review, in the shape apply_background_qa uses.

    Unconditional — used ONLY by the rasterize error path (Stream C
    item 4), where flagging the failed scene is explicitly required.
    Sets ``needs_review`` and appends ``reason`` to ``review_reasons``
    (deduplicated). Never raises for a malformed scene dict.
    """
    try:
        scene["needs_review"] = True
        existing = scene.get("review_reasons")
        if not isinstance(existing, list):
            existing = []
            scene["review_reasons"] = existing
        if reason not in existing:
            existing.append(reason)
    except Exception:
        pass


_BG_HINT_KNOWN_KEYS = frozenset(
    {"special_elements", "weather", "atmosphere", "color_palette", "depth_focus",
     # time_override is emitted by script_gen's own hint template; it
     # has no render effect here, but it is producer vocabulary, not
     # an unknown key.
     "time_override"})
_BG_HINT_WEATHERS = frozenset({"rain", "storm", "snow", "fog", "none", ""})
_BG_HINT_DEPTHS = frozenset({"near", "mid", "far", ""})


# ── R8-C: prose palette/light atmosphere ────────────────────────────────
# Round-7 diagnosis §7c: the render-time derived spec carries
# palette/light null by design (no enum token is guessed from prose),
# so the single atmosphere pass had nothing differentiating to work
# with and the flat/washed look persisted. The PALETTE:/LIGHT:
# segments of bg_description name colours explicitly — evidence, not
# guessing. modules/palette_map.py parses exactly those two segments
# through an explicit table; this section turns its result into the
# background_wash-stage fragments, in the SAME position and geometry
# the authored-enum wash has always used.
#
# Precedence (authored always wins, never re-decided here):
#   1. bg_detail_hints.color_palette enum (existing wash, unchanged)
#   2. shot_spec.theme.palette enum (same wash; previously unread by
#      this module, so an authored spec got NO wash at all)
#   3. prose PALETTE:/LIGHT: mapping (concrete colours, never an
#      invented enum token)
#   4. nothing (family default: mood backdrop + atmosphere overlay)
# The LIGHT prose tint only ever adds wash-stage colour/direction:
# it never changes the lighting mood or sky painter, which stay
# mood-driven. The scene is NEVER mutated and nothing is flagged:
# unmapped phrases are recorded in the SVG data-palette-map
# attribute (inspectable in the artifact) instead of the review
# channel, so an unmapped colour can never flood needs_review.
# Scenes with no bg_description / no segments return [] here, so
# their output is byte-identical to before this change.
def _prose_palette_opacity(wash_hex: str) -> float:
    """Wash opacity scaled by the wash colour's luminance.

    The authored enum washes use dark base colours at 0.15-0.34.
    Prose wash colours are mid-tones and whites: a near-white wash
    at 0.18 would white-out the frame, a near-black wash at 0.18
    would barely read. Luminance scaling keeps every family
    visible without washing the frame out.
    """
    try:
        r = int(wash_hex[1:3], 16)
        g = int(wash_hex[3:5], 16)
        b = int(wash_hex[5:7], 16)
    except (ValueError, IndexError, TypeError):
        return 0.18
    lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
    if lum > 200:
        return 0.10
    if lum < 40:
        return 0.20
    return 0.18


def _prose_light_fragments(light) -> list[str]:
    """SVG fragments for one mapped LIGHT tint (background_wash stage).

    Geometry follows the mapped kind/direction only: top gradient
    for sun/god-rays/moon (+ one beam polygon for god rays, the
    morning_sun shape), bottom gradient for light from below,
    centre radial for glow/lamp/eye-glow, uniform rect for
    frame-filling / flash / overcast light. Gradient defs are
    emitted inline with the rect, the pattern _atmosphere_backdrop
    already uses. No hero position is available at this stage, so
    centre glows are frame-centred, never hero-anchored.
    """
    if light is None or not light.mapped:
        return []
    color = light.color
    op = light.opacity
    kind = light.kind
    direction = light.direction
    if direction == "bottom":
        return [
            '<linearGradient id="prosePaletteLight" x1="0" y1="0" x2="0" y2="1">'
            f'<stop offset="45%" stop-color="{color}" stop-opacity="0"/>'
            f'<stop offset="100%" stop-color="{color}" stop-opacity="{op}"/></linearGradient>'
            '<rect x="0" y="0" width="1080" height="1920" fill="url(#prosePaletteLight)"/>',
        ]
    if direction == "fill" or kind in ("fill", "flash", "overcast"):
        return [f'<rect x="0" y="0" width="1080" height="1920" fill="{color}" fill-opacity="{op}"/>']
    if direction == "center" or kind in ("glow", "lamp", "eye_glow"):
        radius = "34%" if kind == "eye_glow" else "60%"
        return [
            f'<radialGradient id="prosePaletteLight" cx="50%" cy="46%" r="{radius}">'
            f'<stop offset="0%" stop-color="{color}" stop-opacity="{op}"/>'
            f'<stop offset="100%" stop-color="{color}" stop-opacity="0"/></radialGradient>'
            '<rect x="0" y="0" width="1080" height="1920" fill="url(#prosePaletteLight)"/>',
        ]
    frags = [
        '<linearGradient id="prosePaletteLight" x1="0" y1="0" x2="0" y2="1">'
        f'<stop offset="0%" stop-color="{color}" stop-opacity="{op}"/>'
        f'<stop offset="55%" stop-color="{color}" stop-opacity="0"/></linearGradient>'
        '<rect x="0" y="0" width="1080" height="1920" fill="url(#prosePaletteLight)"/>',
    ]
    if kind == "god_rays":
        frags.append(
            f'<polygon points="650,0 940,0 1080,1920 120,1920" fill="{color}" '
            f'fill-opacity="{op * 0.6:.3f}"/>'
        )
    return frags


def _palette_atmosphere_fragments(scene: Optional[dict], hints: dict) -> list[str]:
    """Palette/light wash fragments for one scene.

    Returns the wash fragments wrapped in a single <g
    data-palette-map="..."> record group (source, wash/accent/light
    colours, kind/direction, nearest enum label, unmapped phrases),
    or [] when no wash applies. The wrapper carries no paint
    attributes: it changes no pixel, it only makes the decision
    inspectable. Never mutates the scene, never flags, never
    raises for a malformed scene (a failed prose mapping degrades
    to the family default, logged, never silent-crashing the
    render — the texture_kit fail-safe pattern in this module).

    POSITION: the caller inserts these fragments FIRST in the
    foreground list (pre-vignette), NOT after <defs>. Measured on
    the 3803595 tree: an after-defs wash changes 0/129600 pixels
    on real preset-painter scenes because the opaque full-frame
    sky/water rect covers it — the authored-enum wash was
    invisible for the same reason. The pre-vignette position is
    the only one where the wash differentiates frames; the PIL
    actor (composited later) is never washed.
    """
    pal_key = str((hints or {}).get("color_palette") or "").strip().lower()
    source = None
    enum_key = None
    if pal_key in COLOR_SCRIPT_PALETTES:
        enum_key = pal_key
        source = "authored_hints"
    else:
        spec = scene.get("shot_spec") if isinstance(scene, dict) else None
        theme = spec.get("theme") if isinstance(spec, dict) else None
        spec_pal = ""
        if isinstance(theme, dict):
            spec_pal = str(theme.get("palette") or "").strip().lower()
        if spec_pal in COLOR_SCRIPT_PALETTES:
            enum_key = spec_pal
            source = "authored_spec"
    if enum_key is not None:
        base_c, rim_c, op = COLOR_SCRIPT_PALETTES[enum_key]
        frags = [
            f'<rect x="0" y="0" width="1080" height="1920" fill="{base_c}" fill-opacity="{op}"/>',
            f'<polygon points="0,0 1080,0 780,1920 0,1920" fill="{rim_c}" fill-opacity="0.06"/>',
        ]
        record = (f"source:{source};enum:{enum_key};wash:{base_c};accent:{rim_c};"
                  f"light:;kind:;direction:;nearest_enum:{enum_key};unmapped:")
        return [f'<g data-palette-map="{xml_esc(record)}">' + "\n".join(frags) + "</g>"]
    if not isinstance(scene, dict):
        return []
    bg = scene.get("bg_description")
    if not isinstance(bg, str) or not bg.strip():
        return []
    try:
        atm = _map_bg_description(bg)
    except Exception:
        _logger.warning("R8-C prose palette mapping failed safely", exc_info=True)
        return []
    segments = atm.segments or {}
    if "palette" not in segments and "light" not in segments:
        return []
    frags = []
    if atm.palette.colors:
        wash = atm.palette.wash
        accent = atm.palette.accent
        frags.append(
            f'<rect x="0" y="0" width="1080" height="1920" fill="{wash}" '
            f'fill-opacity="{_prose_palette_opacity(wash)}"/>'
        )
        if accent and accent != wash:
            frags.append(
                f'<polygon points="0,0 1080,0 780,1920 0,1920" fill="{accent}" fill-opacity="0.06"/>'
            )
    frags.extend(_prose_light_fragments(atm.light))
    unmapped = "|".join(list(atm.palette.unmapped) + list(atm.light.unmapped))
    record = (
        f"source:prose;wash:{atm.palette.wash or ''};accent:{atm.palette.accent or ''};"
        f"light:{atm.light.color or ''};kind:{atm.light.kind};direction:{atm.light.direction};"
        f"nearest_enum:{atm.palette.nearest_enum or 'none'};unmapped:{unmapped}"
    )
    if not frags and not unmapped:
        return []
    return [f'<g data-palette-map="{xml_esc(record)}">' + "\n".join(frags) + "</g>"]


def _apply_bg_detail_hints(svg_text: str, scene: Optional[dict], mood: str, rng: random.Random) -> str:
    if not scene:
        return svg_text
    hints = scene.get("bg_detail_hints")
    if not isinstance(hints, dict):
        # R8-C: a missing / non-dict hints value still flows through.
        # The prose palette/light atmosphere below needs only
        # bg_description; every validation below accepts the empty
        # values, the weather overlay emits nothing for "", there
        # are no elements and no texture kit, so an absent hints
        # dict behaves exactly like an empty one.
        hints = {}

    # Stream C: unknown hint keys/values are flagged on the scene
    # (review_reasons) instead of being silently skipped. The closed
    # vocabulary is the one script_gen promises (see _BG_HINT_KNOWN_KEYS
    # and the per-key tables); depth_focus is known but has no render
    # effect, so only an out-of-vocabulary value is flagged.
    for _key in hints:
        if str(_key) not in _BG_HINT_KNOWN_KEYS:
            _flag_unknown_bg_hint(
                scene, f"unknown_bg_hint:{_key}={str(hints.get(_key))[:40]}")
    _weather_val = str(hints.get("weather") or "").strip().lower()
    if _weather_val not in _BG_HINT_WEATHERS:
        _flag_unknown_bg_hint(scene, f"unknown_bg_hint:weather={_weather_val[:40]}")
    _atm_val = str(hints.get("atmosphere") or "").strip().lower()
    if _atm_val and _atm_val not in ATMOSPHERE_OVERLAYS:
        _flag_unknown_bg_hint(scene, f"unknown_bg_hint:atmosphere={_atm_val[:40]}")
    _pal_val = str(hints.get("color_palette") or "").strip().lower()
    if _pal_val and _pal_val not in COLOR_SCRIPT_PALETTES:
        _flag_unknown_bg_hint(scene, f"unknown_bg_hint:color_palette={_pal_val[:40]}")
    _depth_val = str(hints.get("depth_focus") or "").strip().lower()
    if _depth_val not in _BG_HINT_DEPTHS:
        _flag_unknown_bg_hint(scene, f"unknown_bg_hint:depth_focus={_depth_val[:40]}")

    # Phase 2 texture_kit wiring (additive + gated): only scenes using the new
    # hint forms get the seeded filter defs + tk-haze depth overlay. Legacy
    # scenes keep the byte-identical old path.
    texture_on = _uses_texture_kit_hints(hints)
    tk_defs_inner = _texture_kit_defs_inner(scene) if texture_on else ""
    tk_haze_rect = ""
    if tk_defs_inner:
        try:
            from modules.texture_kit import svg_filtered_rect
            tk_haze_rect = svg_filtered_rect(0, 0, 1080, 1920, "#dbe7f0", filter_id="tk-haze", opacity=0.35)
        except Exception:
            tk_defs_inner = ""
            tk_haze_rect = ""

    # Stream C: the hint fragments split by ATMOSPHERE_ORDER stage.
    # background_wash (full-frame washes) goes to the background layer,
    # right after <defs> and BEFORE the hero, so it can never wash the
    # hero. Foreground fragments (props + weather) keep the old
    # position before the vignette, over the backdrop but under the
    # vignette — weather falls in front of the scene, as before.
    background: list[str] = []
    foreground: list[str] = []
    raw_elems = hints.get("special_elements") or []
    if isinstance(raw_elems, (str, dict)):
        raw_elems = [raw_elems]
    for elem in raw_elems:
        # Two accepted forms (back-compat): "puddle" (fixed anchor) or
        # {"key": "puddle", "x": 0.39, "y": 0.77, "scale": 1.2} (x/y normalized
        # 0..1 on the 1080x1920 canvas, scale clamped to 0.25..3.0).
        key = ""
        tx = ty = None
        escale = 1.0
        if isinstance(elem, str):
            key = elem.strip().lower()
        elif isinstance(elem, dict):
            key = str(elem.get("key") or "").strip().lower()
            for attr in ("x", "y"):
                try:
                    val = float(elem.get(attr)) if elem.get(attr) is not None else None
                except (TypeError, ValueError):
                    val = None
                if attr == "x":
                    tx = val
                else:
                    ty = val
            try:
                escale = float(elem.get("scale") or 1.0)
            except (TypeError, ValueError):
                escale = 1.0
            escale = min(3.0, max(0.25, escale))
        else:
            _flag_unknown_bg_hint(
                scene, f"unknown_bg_hint:special_elements={str(elem)[:40]}")
            continue
        renderer = SPECIAL_ELEMENT_RENDERERS.get(key)
        if not renderer:
            _flag_unknown_bg_hint(
                scene, f"unknown_bg_hint:special_elements={key[:40]}")
            continue
        frag = renderer(rng)
        if tx is not None or ty is not None or escale != 1.0:
            ax, ay = SPECIAL_ELEMENT_ANCHORS.get(key, (540, 960))
            px = (min(1.0, max(0.0, tx)) * 1080.0) if tx is not None else float(ax)
            py = (min(1.0, max(0.0, ty)) * 1920.0) if ty is not None else float(ay)
            frag = (
                f'<g transform="translate({px:.1f},{py:.1f}) scale({escale:.2f}) '
                f'translate({-ax},{-ay})">{frag}</g>'
            )
        foreground.append(frag)

    if _weather_val == "fog" and _intent_fog_drawn(scene):
        # Fog dedupe (see ATMOSPHERE_ORDER): the intent builder already
        # drew backlight fog for this scene, so the hints weather fog
        # would be a second fog pass. Skip the weather overlay entirely
        # here — it emits nothing but fog bands for weather=="fog".
        weather_svg = ""
    else:
        weather_svg = _svg_weather_overlay(hints, mood, rng)
    if weather_svg:
        foreground.append(weather_svg)

    # R8-C: palette/light wash (authored enum > spec enum > prose
    # mapping > family default). The helper owns the whole wash
    # decision, including its record; it never mutates the scene.
    # Position (R8-INT correction of the R8-C foreground slot, see
    # below): the wash is anchored immediately BEFORE the hero
    # fragment — over the opaque backdrop, under the hero — never
    # in the background list and never over the hero. An after-defs
    # wash is covered by the opaque full-frame sky/water rect every
    # preset painter draws first (0 of 129600 pixels changed on 5
    # sampled real scenes), which is why the authored-enum wash
    # never differentiated anything either; the R8-C foreground
    # slot (before the vignette, after the hero) made the wash
    # visible by painting it OVER the hero, breaking the alg_C
    # section-3 pin (wash before hero, hero pixels identical with
    # and without wash). The PIL actor is composited after
    # rasterization, so it is never washed. Accepted consequence:
    # the translucent wash also tints focal props (it is
    # atmosphere, like the round-7 veil); weather and special
    # elements still paint over it via the foreground list.
    palette_frags = _palette_atmosphere_fragments(scene, hints)

    atm = ATMOSPHERE_OVERLAYS.get(str(hints.get("atmosphere") or "").strip().lower())
    if atm:
        background.append(
            f'<rect x="0" y="0" width="1080" height="1920" '
            f'fill="{atm["color"]}" fill-opacity="{atm["opacity"]}"/>'
        )

    if tk_haze_rect:
        background.append(tk_haze_rect)

    if tk_defs_inner:
        svg_text = _inject_svg_defs(svg_text, tk_defs_inner)
    if background:
        svg_text = _insert_after_defs(svg_text, "\n".join(background) + "\n")
    if palette_frags:
        # R8-INT: anchor the wash immediately before the hero
        # fragment's opening tag (fallback: first focal tag, then
        # the vignette slot). See the position note above.
        _wash_text = "\n".join(palette_frags) + "\n"
        _hero_idx = svg_text.find('data-hero="')
        _anchor = -1
        if _hero_idx != -1:
            _anchor = svg_text.rfind("<", 0, _hero_idx)
        if _anchor == -1:
            _focal_idx = svg_text.find('data-focal="')
            if _focal_idx != -1:
                _anchor = svg_text.rfind("<", 0, _focal_idx)
        if _anchor != -1:
            svg_text = svg_text[:_anchor] + _wash_text + svg_text[_anchor:]
        else:
            # No hero/focal: keep the foreground slot (before vignette).
            foreground = palette_frags + foreground
    if not foreground:
        return svg_text
    marker = '<rect x="0" y="0" width="1080" height="1920" fill="url(#vignetteGrad)"/>'
    if marker in svg_text:
        return svg_text.replace(marker, "\n".join(foreground) + "\n" + marker, 1)
    return svg_text.replace("</svg>", "\n".join(foreground) + "\n</svg>", 1)


def _svg_wrap(defs_inner: str, body: str) -> str:
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1080 1920" width="1080" height="1920">'
        f'<defs>'
        '<filter id="dofBlur"><feGaussianBlur stdDeviation="2.4"/></filter>'
        '<radialGradient id="vignetteGrad" cx="50%" cy="46%" r="74%">'
        '<stop offset="55%" stop-color="#05070e" stop-opacity="0"/>'
        '<stop offset="100%" stop-color="#05070e" stop-opacity="0.48"/>'
        '</radialGradient>'
        f'{defs_inner}</defs>'
        f'{body}'
        '<rect x="0" y="0" width="1080" height="1920" fill="url(#vignetteGrad)"/>'
        '</svg>'
    )


# ── Phase 8: render-time dedup by SUBJECT (not by id) ────────────────────
# Recipe focal_props bypass merge_render_assets, so a chest / coin / ship
# sprite drawn by the recipe compiler duplicates the shot-intent hero drawn
# on top of it (two ships in S02, a small chest in every shot). This filter
# runs ONLY at render time, on a COPY of the scene: the saved scene dict is
# never mutated, and scenes without a shot_intent are returned untouched
# (identical object), so legacy renders stay byte-identical.

_HERO_ALIAS_ASSETS = {
    "ghost_ship": {"ghost_ship_sea"},
    "torn_map": {"ancient_scroll"},
    "skull_island": {"skull_danger"},
    "bone_hand_lock": {"padlock_security"},
    "sand_dust": {"gold_coins"},
    "treasure_chest": {"treasure_chest"},
    # Fidelity Round 3: when the nest/egg hero carries the dinosaur
    # subject, the big T-Rex sprite is the same subject at a competing
    # scale and swallows the hero — suppress it (subject-level dedup,
    # same mechanism as the Phase 8 ship/chest rules).
    "dino_nest": {"trex_dinosaur"},
    "dino_egg": {"trex_dinosaur"},
}

_HERO_ALIAS_QUERY_WORDS = {
    "ghost_ship": ("ship", "sail", "ghost ship", "pirate ship"),
    "torn_map": ("map", "scroll", "parchment"),
    "skull_island": ("skull", "island"),
    "island_wide": ("skull", "island"),
    "bone_hand_lock": ("lock", "padlock", "hand", "skeleton hand", "bone hand"),
    "sand_dust": ("dust", "sand"),
    "curse_tablet": ("tablet", "curse"),
    "spike_trap": ("spike", "trap"),
    "fire_sword": ("sword", "blade", "flame", "fire"),
    "monster_silhouettes": ("monster", "skeleton", "jaws"),
    "glowing_eyes": ("eye", "eyes"),
    "captain_face": ("captain", "face"),
    "treasure_chest": ("chest", "treasure", "gold", "coin"),
    "fire_dragon": ("dragon", "rồng"),
    "time_crystal": ("crystal", "tinh thể"),
    # Fidelity Round 2: same-subject focal props/assets must not
    # duplicate the new heroes (e.g. a whale sprite next to the whale
    # hero, a balloon sprite next to the airship hero).
    "whale": ("whale", "cá voi"),
    "lava_golem": ("golem", "lava golem"),
    "airship": ("airship", "balloon", "khinh khí cầu", "blimp", "zeppelin"),
    "clockwork_robot": ("robot", "người máy"),
    "pearl": ("pearl", "ngọc trai"),
    "dino_egg": ("egg", "trứng", "dinosaur", "dino", "trex"),
    "dino_nest": ("nest", "tổ", "dinosaur", "dino", "trex"),
    "sunken_dome": ("dome", "vòm", "sunken city"),
    "floating_island": ("floating island", "đảo bay"),
    "wind_jewel": ("wind jewel", "ngọc gió", "jewel"),
    "fire_crystal": ("fire crystal", "tinh thể lửa", "crystal"),
    "clockwork_jewel": ("clockwork jewel", "ngọc đồng hồ", "jewel"),
}

# Subjects whose shot is carried by the actor / the fx overlay: any stray
# chest or coin prop would steal the subject, so it is suppressed.
_NO_HERO_CHEST_SUBJECTS = frozenset(
    {"walking", "entity", "smoke", "collapse", "pointing", "face"}
)


def _norm_query(q: object) -> str:
    return str(q or "").strip().lower().replace("_", " ").replace("-", " ")


def _is_chest_query(q: str) -> bool:
    toks = set(q.split())
    return bool(toks & {"chest", "treasure", "coins", "coin", "gem", "jewel", "crown", "gold"})


def _is_chest_asset(aid: str) -> bool:
    return bool(set(aid.split("_")) & {"chest", "treasure", "gold", "coin", "coins", "gem", "jewel", "crown"})


def _is_ship_query(q: str) -> bool:
    toks = set(q.split())
    return "ship" in toks or "sail" in toks or "boat" in toks or "ghost ship" in q or "pirate ship" in q


def _is_ship_asset(aid: str) -> bool:
    toks = set(aid.split("_"))
    return "ship" in toks or "sail" in toks or aid == "ghost_ship_sea"


def _dedup_decision(hero_prop: str, subject: str, fx_tokens: list) -> Optional[dict]:
    """Return the suppression decision, or None when nothing is filtered."""
    if hero_prop:
        return {
            "suppress_chest": True,
            "suppress_ship": hero_prop == "ghost_ship",
            "alias_assets": set(_HERO_ALIAS_ASSETS.get(hero_prop, ())),
            "alias_words": tuple(_HERO_ALIAS_QUERY_WORDS.get(hero_prop, ())),
        }
    if subject in _NO_HERO_CHEST_SUBJECTS or "black_smoke" in fx_tokens or "collapse" in fx_tokens:
        return {"suppress_chest": True, "suppress_ship": False, "alias_assets": set(), "alias_words": ()}
    return None


def _focal_suppressed(fp: object, decision: dict) -> bool:
    if not isinstance(fp, dict):
        return False
    q = _norm_query(fp.get("query"))
    if not q:
        return False
    if decision["suppress_chest"] and _is_chest_query(q):
        return True
    if decision["suppress_ship"] and _is_ship_query(q):
        return True
    return any(w in q for w in decision["alias_words"])


def _asset_suppressed(item: object, decision: dict) -> bool:
    if not isinstance(item, dict):
        return False
    aid = str(item.get("asset") or "")
    if not aid:
        return False
    if aid in decision["alias_assets"]:
        return True
    if decision["suppress_chest"] and _is_chest_asset(aid):
        return True
    if decision["suppress_ship"] and _is_ship_asset(aid):
        return True
    return any(w in aid for w in decision["alias_words"])


def render_time_deduped_scene(scene: Optional[dict]) -> Optional[dict]:
    """Render-time copy of ``scene`` with duplicate-subject props removed.

    Filters ``world_recipe.focal_props`` and ``animated_assets`` that
    duplicate the shot-intent hero (same subject) or leak a chest/coins
    into a shot carried by the actor / an fx overlay. Returns the original
    scene object unchanged when there is no shot intent or nothing to
    filter, so caching and legacy renders are unaffected.

    Stream B: on a top-down shot the same copy also runs the
    plan-view asset split (``split_plan_view_assets``): side-view
    sprites are removed from ``animated_assets`` (they would float
    over the map), flat-redrawable assets move to
    ``_plan_view_flat_assets`` for the plan-view SVG to draw, and
    every removal is recorded in ``_plan_view_asset_notes`` on the
    copy — the same render-time-copy pattern as the dedup above, so
    the saved scene dict is never mutated.
    """
    if not isinstance(scene, dict):
        return scene
    intent = scene.get("shot_intent") if isinstance(scene.get("shot_intent"), dict) else {}
    hero_prop = str(intent.get("hero_prop") or "")
    subject = str(intent.get("subject") or "")
    decision = _dedup_decision(hero_prop, subject, _resolve_overlay_fx(scene, intent))
    out = dict(scene)
    changed = False
    recipe = scene.get("world_recipe")
    if decision is not None and isinstance(recipe, dict) and isinstance(recipe.get("focal_props"), list):
        kept = [fp for fp in recipe["focal_props"] if not _focal_suppressed(fp, decision)]
        if len(kept) != len(recipe["focal_props"]):
            new_recipe = dict(recipe)
            new_recipe["focal_props"] = kept
            out["world_recipe"] = new_recipe
            changed = True
    assets = out.get("animated_assets")
    if decision is not None and isinstance(assets, list):
        kept_a = [a for a in assets if not _asset_suppressed(a, decision)]
        if len(kept_a) != len(assets):
            out["animated_assets"] = kept_a
            changed = True
    if _is_top_down_scene(scene):
        from modules.vector_assets import split_plan_view_assets
        assets2 = out.get("animated_assets")
        if isinstance(assets2, list) and assets2:
            kept_p, flat_p, notes_p = split_plan_view_assets(assets2, scene)
            if kept_p != assets2 or flat_p or notes_p:
                out["animated_assets"] = kept_p
                out["_plan_view_flat_assets"] = flat_p
                out["_plan_view_asset_notes"] = notes_p
                changed = True
    return out if changed else scene


# ── Phase 8: full-frame fx overlays ─────────────────────────────────────────
# Drawn from shot_intent.fx (or the subject-implied fx) on top of / behind
# the hero. Every fragment carries a data-fx marker so tests and QA can
# verify the effect exists. Pure SVG, no new dependency. Only scenes with
# a structured shot_intent reach this code.

_FX_OVERLAY_TOKENS = ("black_smoke", "collapse", "burn_ash", "green_glow")


def _resolve_overlay_fx(scene: dict, intent: dict) -> list[str]:
    """Fx tokens to draw: intent fx + subject-implied + narration fallback.

    Smoke / collapse subjects imply their own overlay even when an older
    stored intent has no fx tokens. The narration fallback only fires on
    narrow burn / green-light phrases ("burns away", "charred", "green
    lights") — "burning in his eyes" must NOT trigger a burn overlay.
    """
    tokens: list[str] = []
    for tok in (intent.get("fx") or []):
        if tok in _FX_OVERLAY_TOKENS and tok not in tokens:
            tokens.append(tok)
    subject = str(intent.get("subject") or "")
    if subject == "smoke" and "black_smoke" not in tokens:
        tokens.append("black_smoke")
    if subject == "collapse" and "collapse" not in tokens:
        tokens.append("collapse")
    narr = f"{scene.get('narration') or ''} {scene.get('title') or ''}".lower()
    if "burn_ash" not in tokens and any(
        k in narr for k in ("burns away", "burnt", "burning map", "charred", "cháy", "tro tàn", "ashes", " ash ")
    ):
        tokens.append("burn_ash")
    if "green_glow" not in tokens and any(
        k in narr for k in ("green light", "green lights", "emerald", "ánh sáng xanh")
    ):
        tokens.append("green_glow")
    return tokens


def _fx_fragment(token: str, rng: random.Random, theme: Optional[str] = None,
                 framing: Optional[str] = None) -> str:
    """Return a full-frame (1080x1920) fx fragment with a data-fx marker.

    ``theme`` only affects the collapse strip: the bottom band is
    theme-family ground, not water, unless the theme is a water/coastal
    one. With ``theme=None`` (bare calls, e.g. the test_phase8 pin) the
    legacy water strip is kept.
    """
    if token == "collapse":
        # Fidelity Round 3: the #0369a1 water band read as a sea at the
        # foot of collapsing cliffs/cities in dry themes (volcano, sky,
        # steampunk). Palette by theme family — water only for
        # water/coastal themes.
        _th = str(theme or "").strip().lower()
        if _th in ("underwater_ocean", "nature_park", "swimming_pool", "flooded_room", "bathroom_bathtub") or not _th:
            strip, wave1, wave2 = "#0369a1", "#e0f2fe", "#bae6fd"
        elif _th == "volcano_lava":
            strip, wave1, wave2 = "#7c2d12", "#fdba74", "#e7e5e4"
        elif _th == "sky_clouds":
            strip, wave1, wave2 = "#94a3b8", "#e2e8f0", "#cbd5e1"
        elif _th in ("desert_heat", "ancient_ruins"):
            strip, wave1, wave2 = "#a16207", "#fde68a", "#fcd34d"
        else:
            strip, wave1, wave2 = "#57534e", "#d6d3d1", "#a8a29e"
    if token == "black_smoke":
        embers = "".join(
            f'<circle cx="{rng.randint(180, 900)}" cy="{rng.randint(880, 1420)}" r="{rng.randint(6, 14)}" fill="#f97316" fill-opacity="0.85"/>'
            for _ in range(9)
        )
        inner = (
            '<rect x="0" y="0" width="1080" height="520" fill="#0f172a" fill-opacity="0.45"/>'
            '<rect x="0" y="420" width="1080" height="420" fill="#0f172a" fill-opacity="0.28"/>'
            '<ellipse cx="250" cy="430" rx="250" ry="130" fill="#1e293b" fill-opacity="0.72"/>'
            '<ellipse cx="540" cy="300" rx="290" ry="150" fill="#334155" fill-opacity="0.68"/>'
            '<ellipse cx="810" cy="450" rx="240" ry="125" fill="#1e293b" fill-opacity="0.72"/>'
            '<ellipse cx="400" cy="660" rx="270" ry="130" fill="#475569" fill-opacity="0.55"/>'
            '<ellipse cx="680" cy="700" rx="250" ry="120" fill="#334155" fill-opacity="0.55"/>'
            '<path d="M300,900 Q360,700 300,520 Q250,360 330,220" fill="none" stroke="#475569" stroke-width="26" stroke-linecap="round" stroke-opacity="0.5"/>'
            '<path d="M740,920 Q700,720 760,540 Q810,380 750,240" fill="none" stroke="#475569" stroke-width="26" stroke-linecap="round" stroke-opacity="0.5"/>'
            + embers
        )
        return f'<g data-fx="black_smoke">{inner}</g>'
    if token == "collapse":
        # Fidelity Round 4: low_angle shots look UP at the breaking
        # wall, so the same fragment reads faint there (cracks + rocks
        # + dust all shrink against the zoomed actor). Boost only for
        # low_angle: thicker cracks, larger rocks, denser dust. The
        # bottom strip palette (Round 3) is untouched — only the
        # break-up itself gets louder. Other framings keep the Round 2
        # positions/sizes (only the small rocks gain a round linejoin).
        _low = str(framing or "").lower() == "low_angle"
        _cw = 1.6 if _low else 1.0
        _rs = 1.35 if _low else 1.0
        _ds = 1.45 if _low else 1.0
        _dop1 = "0.62" if _low else "0.45"
        _dop2 = "0.58" if _low else "0.4"

        def _rock_poly(cx: int, cy: int, pts: tuple, fill: str, sw: int) -> str:
            _p = " ".join(
                f"{cx + int(dx * _rs)},{cy + int(dy * _rs)}" for dx, dy in pts)
            return (f'<polygon points="{_p}" fill="{fill}" stroke="{INK}" '
                    f'stroke-width="{sw}" stroke-linejoin="round"/>')

        rocks = "".join(
            _rock_poly(cx, cy, ((0, 0), (52, -34), (96, 18), (40, 62)), "#475569", 5)
            for cx, cy in ((180, 620), (760, 480), (480, 820), (880, 900), (300, 1080), (640, 1180))
        )
        # Fidelity Round 2: the old fragment read as a thin zigzag +
        # water. Bigger falling boulders, thicker cracks, dust puffs so
        # the break-up is unmistakable. Round 3: the bottom strip colour
        # is theme-family ground (water blue only for water/coastal
        # themes) — see the palette at the top of this branch.
        _big_at = [(120, 380), (700, 240), (380, 980)]
        if _low:
            _big_at.append((860, 640))
        big_rocks = "".join(
            _rock_poly(cx, cy, ((0, 0), (110, -70), (200, 40), (80, 130)), "#334155", 7)
            + _rock_poly(cx, cy, ((30, 20), (90, -10), (130, 40), (60, 80)), "#64748b", 4)
            for cx, cy in _big_at
        )
        _cracks = "".join(
            f'<polyline points="{pts}" fill="none" stroke="#0f172a" '
            f'stroke-width="{int(w * _cw)}" stroke-opacity="{op}"/>'
            for pts, w, op in (
                ("60,80 300,520 240,900 520,1320 460,1700", 16, "0.9"),
                ("1020,140 780,560 860,940 580,1340 640,1720", 12, "0.85"),
                ("540,0 500,420 580,820 520,1240", 9, "0.75"),
                ("200,240 420,700 360,1120 560,1500", 10, "0.8"),
            )
        )
        if _low:
            _cracks += (
                '<polyline points="300,520 400,660 340,800 460,940" fill="none" stroke="#0f172a" stroke-width="14" stroke-opacity="0.85"/>'
                '<polyline points="780,560 700,700 760,860" fill="none" stroke="#0f172a" stroke-width="13" stroke-opacity="0.85"/>'
            )
        _dust = "".join(
            f'<ellipse cx="{cx}" cy="{cy}" rx="{int(rx * _ds)}" ry="{int(ry * _ds)}" fill="#94a3b8" fill-opacity="{op}"/>'
            for cx, cy, rx, ry, op in (
                (300, 560, 120, 60, _dop1), (780, 520, 130, 62, _dop1),
                (520, 1060, 150, 70, _dop2),
            )
        )
        if _low:
            _dust += (
                f'<ellipse cx="440" cy="820" rx="{int(170 * _ds)}" ry="{int(80 * _ds)}" fill="#94a3b8" fill-opacity="0.6"/>'
                f'<ellipse cx="660" cy="330" rx="{int(140 * _ds)}" ry="{int(66 * _ds)}" fill="#94a3b8" fill-opacity="0.6"/>'
            )
        inner = (
            _cracks
            + _dust
            + big_rocks
            + rocks
            + '<rect x="0" y="1620" width="1080" height="300" fill="' + strip + '" fill-opacity="0.78"/>'
            '<path d="M0,1620 Q135,1580 270,1620 T540,1620 T810,1620 T1080,1620" fill="none" stroke="' + wave1 + '" stroke-width="8" stroke-linecap="round"/>'
            '<path d="M0,1740 Q180,1700 360,1740 T720,1740 T1080,1740" fill="none" stroke="' + wave2 + '" stroke-width="6" stroke-opacity="0.7"/>'
        )
        return f'<g data-fx="collapse">{inner}</g>'
    if token == "burn_ash":
        ash = "".join(
            f'<circle cx="{rng.randint(60, 1020)}" cy="{rng.randint(120, 1800)}" r="{rng.randint(4, 12)}" fill="#e2e8f0" fill-opacity="{rng.uniform(0.3, 0.6):.2f}"/>'
            for _ in range(24)
        )
        embers = "".join(
            f'<circle cx="{cx}" cy="{cy}" r="10" fill="#f97316" fill-opacity="0.9"/>'
            for cx, cy in ((90, 1800), (180, 1720), (920, 1780), (990, 1680), (540, 1840), (70, 240), (1010, 300))
        )
        inner = (
            '<rect x="10" y="10" width="1060" height="1900" fill="none" stroke="#05070e" stroke-width="46" stroke-opacity="0.8"/>'
            '<ellipse cx="80" cy="90" rx="190" ry="110" fill="#05070e" fill-opacity="0.7"/>'
            '<ellipse cx="1000" cy="80" rx="180" ry="105" fill="#05070e" fill-opacity="0.7"/>'
            '<ellipse cx="90" cy="1840" rx="200" ry="110" fill="#05070e" fill-opacity="0.7"/>'
            '<ellipse cx="990" cy="1850" rx="190" ry="105" fill="#05070e" fill-opacity="0.7"/>'
            + ash + embers
        )
        return f'<g data-fx="burn_ash">{inner}</g>'
    if token == "green_glow":
        inner = (
            '<ellipse cx="540" cy="900" rx="480" ry="560" fill="#34d399" fill-opacity="0.10"/>'
            '<ellipse cx="540" cy="900" rx="340" ry="400" fill="#34d399" fill-opacity="0.16"/>'
            '<ellipse cx="540" cy="900" rx="200" ry="240" fill="#6ee7b7" fill-opacity="0.22"/>'
            '<rect x="0" y="700" width="1080" height="120" fill="#a7f3d0" fill-opacity="0.10"/>'
            '<rect x="0" y="1060" width="1080" height="110" fill="#a7f3d0" fill-opacity="0.08"/>'
            + "".join(
                f'<polygon points="{cx},{cy - 26} {cx + 8},{cy - 8} {cx + 26},{cy} {cx + 8},{cy + 8} {cx},{cy + 26} {cx - 8},{cy + 8} {cx - 26},{cy} {cx - 8},{cy - 8}" fill="#6ee7b7" fill-opacity="0.85"/>'
                for cx, cy in ((300, 620), (760, 560), (540, 420), (380, 1150), (700, 1220), (240, 900), (840, 880))
            )
        )
        return f'<g data-fx="green_glow">{inner}</g>'
    return ""


# ── REBUILD-A2: composer draw plan + FX status (record only) ────────────
# Pure helpers for the scene-graph composer record
# (world_composer.build_composer_record). They change NO pixels: the
# draw plan below DESCRIBES the raster order the existing builders
# already use (background -> midground -> foreground, hero composite,
# ONE camera crop, FX last), and the FX status is DERIVED from
# _fx_fragment itself (a token is "implemented" exactly when the
# fragment emitter returns markup for it). The single exception to
# the order — streak-type FX composited AFTER the actor — is the
# probed Round 6-B decision (streak_overlay_svg, option (a)); it is
# recorded as such, never generalised to other foreground objects.
# The hero is ALWAYS the vector rig (stickman_rig /
# character_director / cartoon_engine); library art is never the
# hero — resolve_scene_object_fragment refuses hero characters
# (``hero_rig:never_library``) and this plan states the same rule.

# Golden FX vocabulary with no _fx_fragment implementation yet
# (SHOT_SPEC_DESIGN.md §1.5 / COMPOSER_PLAN §1.5). Keep in sync with
# shot_contract._SHOT_SPEC_FX_PENDING — the same keep-in-sync
# comment pattern that module uses for script_gen. A token in this
# set is "pending", never silently treated as implemented.
_PENDING_FX_TOKENS = frozenset({
    "speed_lines", "impact_shake", "motion_blur_background",
})

# Streak-type FX: the ONLY fx allowed a post-actor overlay layer
# (Round 6-B probe verdict, streak_overlay_svg).
_STREAK_FX_TOKENS = frozenset({"speed_lines"})


def fx_fragment_status(token: str) -> str:
    """Status of one fx token: ``implemented`` / ``pending`` / ``unknown``.

    Derived, not listed: the token is implemented exactly when
    :func:`_fx_fragment` returns markup for it (fixed seed, so the
    answer is deterministic). Pending tokens are the golden
    vocabulary above; anything else is unknown. Never raises.
    """
    try:
        tok = str(token or "").strip()
        if not tok:
            return "unknown"
        frag = _fx_fragment(tok, random.Random(0))
        if frag:
            return "implemented"
        if tok in _PENDING_FX_TOKENS:
            return "pending"
        return "unknown"
    except Exception:
        return "unknown"


def composer_draw_plan(scene: dict, fx_tokens=None) -> dict:
    """The raster plan for one shot, as data for the composer record.

    Pure: reads framing / movement / zoom / fx from the scene's
    shot_spec (validated upstream) and falls back to the scene's
    own shot_type / camera_motion fields when there is no spec —
    the same fallback the compositor uses. Narration is never read.
    The plan names ONE camera crop (``_apply_shot_camera``) and the
    single atmosphere order (``ATMOSPHERE_ORDER``); it does not
    re-implement either.
    """
    try:
        spec = scene.get("shot_spec") if isinstance(scene, dict) else None
        camera = spec.get("camera") if isinstance(spec, dict) else None
        if not isinstance(camera, dict):
            camera = {}
        framing = str(camera.get("framing") or scene.get("shot_type") or "medium")
        movement = str(camera.get("movement") or scene.get("camera_motion") or "zoom_in")
        try:
            zoom = float(camera.get("zoom") if camera.get("zoom") is not None else 1.0)
        except (TypeError, ValueError):
            zoom = 1.0
        tokens = list(fx_tokens) if isinstance(fx_tokens, (list, tuple)) else []
        if not tokens and isinstance(spec, dict) and isinstance(spec.get("fx"), list):
            tokens = [str(t) for t in spec.get("fx")]
        fx = []
        for tok in tokens:
            status = fx_fragment_status(tok)
            fx.append({
                "token": str(tok),
                "status": status,
                "layer": "post_actor_overlay" if tok in _STREAK_FX_TOKENS else "post_crop",
            })
        return {
            "layers": ["background", "midground", "foreground"],
            "hero": {"source": "rig", "note": "hero always from stickman_rig/character_director/cartoon_engine, never library art"},
            "camera": {"framing": framing, "movement": movement, "zoom": zoom,
                       "crop": "single", "crop_fn": "_apply_shot_camera"},
            "atmosphere": {"passes": 1, "order": list(ATMOSPHERE_ORDER)},
            "fx": fx,
        }
    except Exception:
        return {"layers": ["background", "midground", "foreground"],
                "hero": {"source": "rig", "note": "hero always from rig, never library art"},
                "camera": {"framing": "medium", "movement": "zoom_in", "zoom": 1.0,
                           "crop": "single", "crop_fn": "_apply_shot_camera"},
                "atmosphere": {"passes": 1, "order": list(ATMOSPHERE_ORDER)},
                "fx": []}


# ── Phase 6: shot-intent compositions ─────────────────────────────────────
# Hand-drawn hero props (pure SVG, no network, seeded only for dust).
# Every hero fragment carries data-hero / data-hero-w so QA and tests can
# verify the hero exists and spans >= ~0.45 of the 1080px frame width.
# These run ONLY for scenes with a structured shot_intent; legacy scenes
# never reach this code, so their SVG stays byte-identical.

# ── Round 6-B: FG speed streaks, golden S02 (option (a)) ─────────────────
# Probe verdict (r6B_pins.py, eye-checked on real render frames):
# full-width streaks composited AFTER the actor read as "streaks
# past the body" (3,960 streak px inside the actor footprint, face
# and hoodie still readable); the same streaks with a gap around
# the actor bbox (option (b)) read as "streaks stop at the body"
# and made the body look static. Option (a) is therefore the
# chosen mechanism; option (b) was probed and rejected, and the
# §3 order is NOT changed for other foreground objects.
#
# JUNCTION WITH STREAM C (cartoon_engine, not this file): this
# emitter returns a SEPARATE full-frame SVG that must be rasterized
# and composited after the actor (after draw_stickman_fn in
# render_unified_2d_frame). Appending its lines to the base SVG
# would put them UNDER the actor — that is option (b)'s layer and
# is explicitly not done here. Until stream C adds the post-actor
# composite step, build_scene_svg records the pending overlay
# (data-streak-overlay) so the gap is visible, not silent.


def _scene_wants_speed_lines(scene: Optional[dict]) -> bool:
    """True when the shot_spec fx list asks for speed_lines.

    Spec-driven only (SHOT_SPEC_DESIGN.md §2): narration/prose is
    never read here. ``shot_intent`` fx is not consulted — the
    golden fx vocabulary lives in shot_spec (R5-E).
    """
    try:
        if not isinstance(scene, dict):
            return False
        spec = scene.get("shot_spec")
        if not isinstance(spec, dict):
            return False
        fx = spec.get("fx")
        return isinstance(fx, list) and "speed_lines" in [str(t) for t in fx]
    except Exception:
        return False


def streak_overlay_svg(scene: Optional[dict],
                       rng: Optional[random.Random] = None) -> str:
    """Full-frame FG speed-streak overlay (post-actor composite).

    Streak-type ONLY: horizontal eastward lines (white/amber, thin,
    tapered heads), no objects, no washes. Design coordinates
    1080x1920, matching the base SVG; the compositing stage scales
    it to the stage size. Deterministic for a scene (seeded from
    the scene when ``rng`` is not given, like every other builder).
    The returned document carries
    ``data-post-actor-overlay="speed_lines"`` so the compositing
    stage (stream C) and QA can identify it. Returns "" when the
    scene does not ask for speed_lines.
    """
    if not _scene_wants_speed_lines(scene):
        return ""
    if rng is None:
        try:
            _, seed = _resolve_layout_and_seed(scene)
        except Exception:
            seed = 1
        rng = random.Random(seed)
    lines: list[str] = []
    for _k in range(26):
        y = rng.randint(80, 1840)
        if _k % 2 == 0:
            y = rng.randint(640, 1280)  # flight band
        x0 = rng.randint(-40, 360)
        ln = rng.randint(260, 700)
        wd = rng.randint(3, 7)
        col = "#ffffff" if rng.random() < 0.6 else "#ffbe50"
        op = "0.75" if col == "#ffffff" else "0.80"
        lines.append(
            f'<line x1="{x0}" y1="{y}" x2="{x0 + ln}" y2="{y}" '
            f'stroke="{col}" stroke-width="{wd}" stroke-opacity="{op}" stroke-linecap="round"/>')
        lines.append(
            f'<line x1="{x0 + ln}" y1="{y}" x2="{x0 + ln + 46}" y2="{y}" '
            f'stroke="#ffffff" stroke-width="{max(2, wd - 2)}" stroke-opacity="0.9" stroke-linecap="round"/>')
    inner = "\n".join(lines)
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1080 1920" width="1080" height="1920">'
        f'<g data-post-actor-overlay="speed_lines" data-streak-mode="post_actor">\n{inner}\n</g></svg>'
    )


def _hero_group(name: str, width: int, inner: str, bbox: Optional[tuple[float, float, float, float]] = None) -> str:
    # Stream C: data-hero-bbox carries the MEASURED stage bbox (see
    # _hero_bbox/_HERO_EXTENTS) so layout code can reason about the hero
    # that was actually drawn, not just its nominal width. The
    # data-hero / data-hero-w prefix is unchanged (QA regexes match it).
    _attr = ""
    if bbox is not None:
        _attr = (f' data-hero-bbox="{bbox[0]:.0f} {bbox[1]:.0f} '
                 f'{bbox[2]:.0f} {bbox[3]:.0f}"')
    return f'<g data-hero="{name}" data-hero-w="{width}"{_attr}>{inner}</g>'


# Heroes whose drawing sits on the ground at the actor's feet and is
# narrower than the actor's silhouette (a nest / a single egg). When such
# a hero shares the actor's centre it is painted over by the actor, so
# the hero must be separated from the actor at composition time. Large
# heroes (whale, golem, airship, ...) intentionally loom BEHIND the actor
# and are not separated. Closeup/macro/top_down/low_angle framings centre
# the hero by design (the actor is hidden or shrunk there) and are
# excluded. This is a composition rule over hero kind + framing + actor
# anchor — never over a topic name.
#
# Base widths at s=1.0, including rim/shadow extent (the value
# _hero_fragment reports as data-hero-w is the nominal body width;
# the nest's ground shadow reaches x±400, the egg's straw rim x±300,
# so the fit computation uses these extents, not the nominal widths).
_GROUND_PROP_HERO_BASE_W = {"dino_nest": 800.0, "dino_egg": 620.0}
_GROUND_PROP_HEROES = frozenset(_GROUND_PROP_HERO_BASE_W)

# ── Stream C: measured hero extents ─────────────────────────────────────
# (dx0, dy0, dx1, dy1) at s=1.0, relative to the hero centre (cx, cy),
# MEASURED by rasterising each hero fragment alone at (540, 960) and
# reading its alpha bbox, plus a 12px pad. The nominal data-hero-w is
# NOT the drawn extent (e.g. glowing_eyes draws 948px wide for a
# nominal 880; whale's tail reaches +473 for a nominal 900). Any art
# change that moves a fragment outside its table entry is caught by
# arch_probes/test_stream_C_layout.py §A, which re-measures.
_HERO_EXTENTS: dict[str, tuple[float, float, float, float]] = {
    "captain_face": (-376.0, -446.0, 376.0, 376.0),
    "glowing_eyes": (-486.0, -296.0, 486.0, 366.0),
    "torn_map": (-438.0, -503.0, 407.0, 505.0),
    "ghost_ship": (-476.0, -435.0, 476.0, 286.0),
    "treasure_chest": (-432.0, -270.0, 432.0, 432.0),
    "skull_island": (-446.0, -462.0, 457.0, 315.0),
    "island_wide": (-446.0, -462.0, 446.0, 315.0),
    "spike_trap": (-495.0, -653.0, 495.0, 435.0),
    "bone_hand_lock": (-388.0, -375.0, 305.0, 605.0),
    "curse_tablet": (-372.0, -452.0, 372.0, 452.0),
    "sand_dust": (-485.0, -410.0, 485.0, 375.0),
    "fire_sword": (-442.0, -346.0, 408.0, 448.0),
    "monster_silhouettes": (-465.0, -414.0, 462.0, 362.0),
    "fire_dragon": (-445.0, -435.0, 445.0, 416.0),
    "time_crystal": (-372.0, -436.0, 372.0, 360.0),
    "whale": (-432.0, -350.0, 485.0, 372.0),
    "lava_golem": (-372.0, -385.0, 372.0, 384.0),
    "airship": (-436.0, -316.0, 485.0, 387.0),
    "clockwork_robot": (-312.0, -401.0, 312.0, 368.0),
    "pearl": (-392.0, -362.0, 392.0, 358.0),
    "dino_egg": (-342.0, -316.0, 342.0, 356.0),
    "dino_nest": (-412.0, -300.0, 412.0, 356.0),
    "sunken_dome": (-412.0, -387.0, 412.0, 354.0),
    "floating_island": (-454.0, -415.0, 454.0, 386.0),
    "wind_jewel": (-342.0, -436.0, 342.0, 358.0),
    "fire_crystal": (-342.0, -436.0, 342.0, 358.0),
    "clockwork_jewel": (-342.0, -436.0, 342.0, 358.0),
    "scene_wide": (-356.0, -385.0, 357.0, 256.0),
}


# Nominal body widths reported as data-hero-w by _hero_fragment
# (int(nominal * s)); the drawn extents in _HERO_EXTENTS are wider
# (rim/shadow). The solver's drawn-width floor is computed from these.
_HERO_NOMINAL_W = {
    "captain_face": 720.0, "glowing_eyes": 880.0, "torn_map": 720.0,
    "ghost_ship": 780.0, "treasure_chest": 660.0, "skull_island": 720.0,
    "island_wide": 720.0, "spike_trap": 900.0, "bone_hand_lock": 700.0,
    "curse_tablet": 580.0, "sand_dust": 760.0, "fire_sword": 780.0,
    "monster_silhouettes": 880.0, "fire_dragon": 900.0,
    "time_crystal": 680.0, "whale": 900.0, "lava_golem": 760.0,
    "airship": 900.0, "clockwork_robot": 640.0, "pearl": 640.0,
    "dino_egg": 620.0, "dino_nest": 780.0, "sunken_dome": 860.0,
    "floating_island": 800.0, "wind_jewel": 620.0, "fire_crystal": 620.0,
    "clockwork_jewel": 620.0, "scene_wide": 680.0,
}


def _hero_bbox(hero_prop: str, cx: float, cy: float, s: float) -> tuple[float, float, float, float]:
    """Measured stage bbox of a hero fragment at (cx, cy, s).

    Pure geometry from _HERO_EXTENTS; unknown hero names fall back to
    the generic scene_wide extent (the same fallback _hero_fragment
    draws). Coordinates are 1080x1920 stage coordinates.
    """
    _dx0, _dy0, _dx1, _dy1 = _HERO_EXTENTS.get(str(hero_prop), _HERO_EXTENTS["scene_wide"])
    _s = max(float(s), 0.05)
    return (cx + _dx0 * _s, cy + _dy0 * _s, cx + _dx1 * _s, cy + _dy1 * _s)

# ── Stream C: layout solver (single mechanism) ────────────────────────────
# Heroes that are discrete physical objects at actor scale (a nest, an
# egg, a jewel, a chest): the actor points at / stands beside them, so
# they must be fully visible BESIDE the actor, not loomed over. Art
# metadata, like _HERO_EXTENTS — the solver rule itself stays geometric.
# All other heroes are backdrop creatures/structures: the actor may
# stand in front of them by depth.
_HERO_DISCRETE_OBJECTS = frozenset({
    "dino_nest", "dino_egg", "pearl", "wind_jewel", "fire_crystal",
    "clockwork_jewel", "time_crystal", "treasure_chest", "curse_tablet",
    "torn_map", "spike_trap", "bone_hand_lock", "clockwork_robot",
})
# Heroes whose fragment geometry is defined RELATIVE TO THE ACTOR
# ANCHOR: _hero_fragment seats the fire_sword slash's hilt by the
# actor's hand, and only when the hand is near the slash's start.
# Shifting such a hero for a focal would silently change the
# anchor contract (a hilt appears/disappears) — so the joint
# solver records its focal cover but never moves it, exactly
# like the centre-by-design framings. Registry fact, like
# _HERO_DISCRETE_OBJECTS; add a prop here if its fragment ever
# consumes the actor anchor.
_HERO_USES_ACTOR_ANCHOR = frozenset({"fire_sword"})
# The camera crops a focus-centred window of width 1080/zoom and resizes
# it to the frame, so a hero placed at a fixed stage x can be cut by the
# crop even when it fits the full stage (the Round 3 bug: a [300, 780]
# clamp assumed the whole stage was visible). This solver uses the REAL
# crop geometry (cartoon_engine.compute_crop_window) instead of a
# hand-maintained mirror of zoom/focus rules, and the MEASURED hero
# bbox (_hero_bbox) instead of the nominal data-hero-w. No topic names,
# no hero-name rules: placement is pure bbox + framing geometry.
# Dive/pull-out transitions are excluded from the design zoom, as
# before: they zoom INTO the actor's body, and the hero is not the
# subject of that beat.

_SUBJECT_FRAMINGS = frozenset({"closeup", "macro", "silhouette", "top_down", "low_angle"})
_DESIGN_DUR = 1.5


def design_crop_window(scene: Optional[dict] = None,
                       anchor_x: float = 540.0,
                       hero_cx: float = 540.0) -> tuple[float, float]:
    """Stage-x interval visible at the framing's design zoom (1080 coords).

    Design zoom = the maximum zoom compute_crop_window reports over a
    prog grid (this includes the real zoom_through spike, 1.55 in /
    1.65 out, and the real snap-motion peaks — §17b's 1.55 mirror is
    superseded here because the solver must use the true crop; the
    difference is ~6% at shot edges and is absorbed by the fit margin).
    Focus is taken from the mid-shot window. All coordinates are
    1080-wide stage coordinates.

    Stream C (algorithm round): compute_crop_window is the ONE crop
    implementation (cartoon_engine); this function only samples it at
    design size. To compare this window with a real PIL-stage window,
    convert it with design_to_stage_window (named conversion, factor
    1188/1080 = 1.1 for the default stage) — never rescale by hand.
    """
    from modules.cartoon_engine import compute_crop_window, design_actor_anchor
    _sc = scene if isinstance(scene, dict) else {}
    _shot = str(_sc.get("shot_type") or "medium")
    _motion = str(_sc.get("camera_motion") or "zoom_in")
    _tr_in = str(_sc.get("transition_in") or "")
    _tr_out = str(_sc.get("transition_out") or "")
    try:
        _sx0 = float(_sc.get("stickman_x", 0.5))
        _sy0 = float(_sc.get("stickman_y", 0.67))
        _sx1 = float(_sc.get("stickman_end_x", _sx0))
        _sy1 = float(_sc.get("stickman_end_y", _sy0))
    except (TypeError, ValueError):
        _sx0 = _sx1 = 0.5
        _sy0 = _sy1 = 0.67
    _wins = []
    _zoom_max = 1.0
    for _prog in (0.0, 0.25, 0.5, 0.75, 1.0):
        _p = 1.0 - (1.0 - _prog) ** 3  # ease_out_cubic, as in the renderer
        _ax, _ay, _ss = design_actor_anchor(
            _sc, _sx0 + (_sx1 - _sx0) * _p, _sy0 + (_sy1 - _sy0) * _p)
        _face = (_ax * 1080.0, _ay * 1920.0 - 187.0 * _ss)
        _w = compute_crop_window(1080, 1920, _shot, _motion, _prog * _DESIGN_DUR,
                                 _DESIGN_DUR, (_ax, _ay), _face, _ss, True,
                                 _tr_in, _tr_out)
        _wins.append(_w)
        _zoom_max = max(_zoom_max, _w[4])
    _cw = 1080.0 / _zoom_max
    _mid = _wins[2]
    _centre = _mid[0] + _mid[2] / 2.0
    _x1 = max(0.0, min(1080.0 - _cw, _centre - _cw / 2.0))
    # Head-safety clamp (nominal): keep the window from drifting off the
    # actor's head; a shift here moves the far window edge.
    _ax_mid, _ay_mid, _ss_mid = design_actor_anchor(_sc, (_sx0 + _sx1) / 2.0, (_sy0 + _sy1) / 2.0)
    _head_r = 59.0 * _ss_mid * 1.15 + 0.02 * 1080.0
    _fx = _ax_mid * 1080.0
    _lo = max(0.0, _fx + _head_r - _cw)
    _hi = min(1080.0 - _cw, _fx - _head_r)
    if _lo <= _hi:
        _x1 = min(max(_x1, _lo), _hi)
    return (_x1, _x1 + _cw)


def design_to_stage_window(window: tuple[float, float],
                           stage_size: tuple[int, int] = (1188, 2112)) -> tuple[float, float]:
    """Convert a design (1080-wide) x-window to PIL stage coordinates.

    Single conversion, delegated to cartoon_engine's stage_scale so
    the 1.1 factor (1188/1080) lives in exactly one place. The
    y-extent converts identically (2112/1920 = 1.1); this helper only
    carries the x-interval design_crop_window returns.
    """
    from modules.cartoon_engine import stage_scale
    _kx, _ky = stage_scale(stage_size)
    return (window[0] * _kx, window[1] * _kx)


def design_crop_window_stage(scene: Optional[dict] = None,
                             stage_size: tuple[int, int] = (1188, 2112),
                             anchor_x: float = 540.0,
                             hero_cx: float = 540.0) -> tuple[float, float]:
    """design_crop_window expressed in PIL stage coordinates."""
    return design_to_stage_window(
        design_crop_window(scene, anchor_x=anchor_x, hero_cx=hero_cx), stage_size)


def _mid_shot_design_window(scene: Optional[dict] = None,
                            hero_cx: float = 540.0) -> tuple[float, float]:
    """Stage-x interval visible at MID-shot (prog 0.5) design zoom.

    Same sampling as :func:`design_crop_window`, but the width comes
    from the mid-shot zoom instead of the maximum zoom over the prog
    grid. The max-zoom window is the right fit rule for the discrete
    solver (a hero must fit even during a transition spike), but it
    is the wrong visibility rule for the Round 4-A focal refinement:
    the renderer overwrites ``transition_out`` with the next shot's
    ``zoom_through``, whose 1.55x/1.65x edge spikes shrink the
    max-zoom window to ~554px — narrow enough that NO shifted hero
    passes the visibility gate, so the hero stays put and buries
    its focals for the whole shot (F5 S01 in the real video render,
    while the probe — no transition override — moved it). The
    spikes are brief edge transients; the hero's resting visibility
    is judged at mid-shot, where the zoom is the shot's own. Used
    ONLY by the focal refinement; every other caller keeps the
    max-zoom window, so the Stream C fit guarantees are untouched.
    """
    from modules.cartoon_engine import compute_crop_window, design_actor_anchor
    _sc = scene if isinstance(scene, dict) else {}
    _shot = str(_sc.get("shot_type") or "medium")
    _motion = str(_sc.get("camera_motion") or "zoom_in")
    _tr_in = str(_sc.get("transition_in") or "")
    _tr_out = str(_sc.get("transition_out") or "")
    try:
        _sx0 = float(_sc.get("stickman_x", 0.5))
        _sy0 = float(_sc.get("stickman_y", 0.67))
        _sx1 = float(_sc.get("stickman_end_x", _sx0))
        _sy1 = float(_sc.get("stickman_end_y", _sy0))
    except (TypeError, ValueError):
        _sx0 = _sx1 = 0.5
        _sy0 = _sy1 = 0.67
    _p = 0.5
    _pe = 1.0 - (1.0 - _p) ** 3
    _ax, _ay, _ss = design_actor_anchor(
        _sc, _sx0 + (_sx1 - _sx0) * _pe, _sy0 + (_sy1 - _sy0) * _pe)
    _face = (_ax * 1080.0, _ay * 1920.0 - 187.0 * _ss)
    _mid = compute_crop_window(1080, 1920, _shot, _motion, _p * _DESIGN_DUR,
                               _DESIGN_DUR, (_ax, _ay), _face, _ss, True,
                               _tr_in, _tr_out)
    _cw = 1080.0 / max(1.0, _mid[4])
    _centre = _mid[0] + _mid[2] / 2.0
    _x1 = max(0.0, min(1080.0 - _cw, _centre - _cw / 2.0))
    _ax_mid, _ay_mid, _ss_mid = design_actor_anchor(_sc, (_sx0 + _sx1) / 2.0, (_sy0 + _sy1) / 2.0)
    _head_r = 59.0 * _ss_mid * 1.15 + 0.02 * 1080.0
    _fx = _ax_mid * 1080.0
    _lo = max(0.0, _fx + _head_r - _cw)
    _hi = min(1080.0 - _cw, _fx - _head_r)
    if _lo <= _hi:
        _x1 = min(max(_x1, _lo), _hi)
    return (_x1, _x1 + _cw)


# ── Round 4-A: joint visibility solve ─────────────────────────────────────
# The hero/actor solvers used to know only two bboxes (hero + actor):
# a focal prop drawn under the hero could be buried 100% and nobody
# recorded it, and the crop window could cut every focal prop without
# a trace. The helpers below are the shared, topic-generic geometry
# for the joint solve: focal drawn bboxes (from the SAME reconcile
# helpers the painters use, so the bboxes can never disagree with
# what is drawn), occluder normalisation, and the cover fraction.
# No topic, hero or query names appear anywhere in this section.

def _bbox_area(b: tuple[float, float, float, float]) -> float:
    return max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])


def _bbox_cover_frac(inner: tuple[float, float, float, float],
                     outer: tuple[float, float, float, float]) -> float:
    """Fraction of ``inner``'s area covered by ``outer`` (bbox-vs-bbox)."""
    _ox = max(0.0, min(inner[2], outer[2]) - max(inner[0], outer[0]))
    _oy = max(0.0, min(inner[3], outer[3]) - max(inner[1], outer[1]))
    _area = _bbox_area(inner)
    return (_ox * _oy / _area) if _area > 0 else 0.0


def _normalise_joint_occluders(occluders) -> list[dict]:
    """Normalise an occluder list to {bbox, label, kind} dicts.

    Entries may be bare 4-tuples (a focal bbox, label ""), or dicts
    with ``bbox`` plus ``query``/``label``/``canonical`` and ``kind``
    ("focal", "preset", "debris", "hero", "actor"). Kind defaults to
    "focal" for bare tuples and for dicts without a kind. Malformed
    entries are dropped, never raised.
    """
    _out: list[dict] = []
    if not occluders:
        return _out
    for _e in occluders:
        try:
            if isinstance(_e, dict):
                _b = _e.get("bbox")
                if _b is None:
                    continue
                _box = (float(_b[0]), float(_b[1]), float(_b[2]), float(_b[3]))
                _label = str(_e.get("query") or _e.get("label") or _e.get("canonical") or "")
                _kind = str(_e.get("kind") or "focal").lower()
                _entry = {"bbox": _box, "label": _label, "kind": _kind,
                          "query": str(_e.get("query") or _label),
                          "canonical": str(_e.get("canonical") or "")}
                # Round 5-A: the drawn record survives normalisation.
                # ``drawn`` is False only when the focal has no drawn
                # fragment at all (never emitted); ``drawn_bbox`` is
                # the fragment's real ink box when measured, else the
                # slot box. Absent keys mean "unknown": fail open to
                # the old behaviour (drawn, slot box). ``support_of``
                # (Stream D metadata, when present) names the hero a
                # focal supports; it is read opportunistically and
                # never required.
                if "drawn" in _e:
                    _entry["drawn"] = bool(_e.get("drawn"))
                if _e.get("drawn_bbox"):
                    try:
                        _db = _e.get("drawn_bbox")
                        _entry["drawn_bbox"] = (float(_db[0]), float(_db[1]),
                                                float(_db[2]), float(_db[3]))
                    except (TypeError, ValueError, IndexError):
                        pass
                if _e.get("support_of") is not None:
                    _entry["support_of"] = _e.get("support_of")
                # Polygon geometry (preset masses) survives
                # normalisation: bbox cover would overstate a
                # triangle's empty corners.
                if _e.get("polys"):
                    _entry["polys"] = _e.get("polys")
                _out.append(_entry)
            else:
                _box = (float(_e[0]), float(_e[1]), float(_e[2]), float(_e[3]))
                _out.append({"bbox": _box, "label": "", "kind": "focal",
                             "query": "", "canonical": ""})
        except (TypeError, ValueError, IndexError):
            continue
    return _out


def _joint_focal_bboxes(scene: Optional[dict], floor_y: int = 1460,
                        apply_dedup: bool = False) -> list[dict]:
    """Drawn bboxes of the focal props a scene will actually emit.

    Reuses the exact reconcile helpers the painters use, so the list
    matches the drawn set: recipe scenes go through
    ``reconcile_recipe_with_description`` (which re-adds described
    objects, exactly as the compiler does), no-recipe scenes through
    ``focal_props_for_description``; queries with no registry
    canonical are skipped (unmapped queries draw nothing). Bboxes
    are the fragment slot boxes (centre +/- half the 210*scale box,
    or the explicit diagram w/h box) in 1080x1920 design coordinates.
    ``apply_dedup`` is True ONLY for the no-recipe overlay path,
    where the overlay itself applies the dedup decision when
    drawing; on the recipe path the scene handed in is already the
    render-time dedup copy, and reconcile is authoritative — a
    second suppression here would drop exactly the props the
    compiler re-adds (e.g. a same-subject focal), hiding them from
    the joint solve. Never raises: on any error the caller gets []
    and keeps the old behaviour. No narration/title is read as
    object evidence here — the reconcile helpers already enforce
    that.
    """
    if not isinstance(scene, dict):
        return []
    try:
        from modules.world_composer import (
            _resolve_prop_slot_xy as _slot_xy,
            focal_props_for_description as _fpd,
            reconcile_recipe_with_description as _reconcile,
            resolve_camera_horizon_y as _hy_fn,
        )
        from modules.focal_registry import canonical_query as _canon
    except Exception:
        return []
    try:
        _recipe = scene.get("world_recipe")
        _has_recipe = isinstance(_recipe, dict) and bool(
            _recipe.get("shell") or _recipe.get("arch_modules"))
        _shot = str(scene.get("shot_type") or "medium").lower()
        if _has_recipe:
            _rc, _reasons = _reconcile(_recipe, scene)
            _props = list(_rc.get("focal_props") or [])[:4]
            _shell = str(_rc.get("shell") or "outdoor_open").lower()
            _hy = _hy_fn(_shot, _shell)
            _hy_eff = _hy
        else:
            # R6-A/int6: NO [:4] slice here. focal_props_for_
            # description already enforces the per-layer caps
            # (FG/MG/BG/sky <= 4, total <= 10, diagram/support
            # exempt, each drop recorded) — a second flat cap
            # would silently cut kept props 5+ from the joint
            # solve (hero placement + overlay entries). The
            # recipe branch above keeps its pinned [:4] shape
            # (out of this align's scope).
            _props, _reasons = _fpd(scene)
            _props = list(_props or [])
            _hy_eff = int(floor_y)
            _shell = ""
        _intent = scene.get("shot_intent") if isinstance(scene.get("shot_intent"), dict) else {}
        _decision = _dedup_decision(str(_intent.get("hero_prop") or ""),
                                    str(_intent.get("subject") or ""),
                                    list(_intent.get("fx") or []))
        _out: list[dict] = []
        for _fp in _props:
            if not isinstance(_fp, dict):
                continue
            _q = str(_fp.get("query") or "").strip()
            if not _q:
                continue
            if apply_dedup and _decision and _focal_suppressed(_fp, _decision):
                continue
            _canon_q = _canon(_q)
            if not _canon_q:
                continue
            _slot = str(_fp.get("slot") or "right_floor")
            # Mirror the compiler's ceiling remap (world_composer):
            # a non-sky prop in a ceiling slot outdoors is grounded.
            if _has_recipe and _shell in ("outdoor_open", "elevated_deck") and _slot.strip().lower() in ("ceiling_center", "top_center"):
                if not any(_k in _q.lower() for _k in ("cloud", "bird", "seagull", "sun", "moon", "star", "kite", "airplane")):
                    _slot = "center_back"
            _px, _py = _slot_xy(_slot, _hy_eff)
            _cx, _cy = _px * 1080.0, _py * 1920.0
            try:
                _sc = max(0.5, min(2.6, float(_fp.get("scale") or 1.15)))
            except (TypeError, ValueError):
                _sc = 1.15
            _w = _fp.get("width_px")
            _h = _fp.get("height_px")
            if _w is not None and _h is not None:
                try:
                    _hw, _hh = float(_w) / 2.0, float(_h) / 2.0
                except (TypeError, ValueError):
                    _hw, _hh = 105.0 * _sc, 105.0 * _sc
            else:
                _hw = _hh = 105.0 * _sc
            _slot_box = (_cx - _hw, _cy - _hh, _cx + _hw, _cy + _hh)
            _entry = {"bbox": _slot_box,
                      "label": _q, "query": _q, "canonical": _canon_q,
                      "kind": "focal", "slot": _slot, "scale": _sc,
                      "drawn": True, "drawn_bbox": _slot_box}
            if _fp.get("support_of") is not None:
                _entry["support_of"] = _fp.get("support_of")
            # Round 5-A: the drawn record. Resolve the fragment with
            # the SAME slot/scale/flip/painter parameters the
            # painters use (Iconify stubbed out, mirroring the
            # crop-keep path: an Iconify-only query draws nothing
            # offline, so it must not be reported as covered or
            # cropped). No fragment -> the focal was never emitted:
            # ``drawn`` is False and there is no drawn bbox; the
            # solver records it as absent instead of covered, and
            # never moves the hero for it. On any resolution error
            # the entry fails open to the old slot-box behaviour.
            try:
                # Round 6-B: the single resolve order (registry ->
                # library -> painter) via scene_architect; the old
                # focal_registry call with a stubbed Iconify embed
                # is kept only as a fallback if that module cannot
                # be imported. The resolve source rides the entry
                # so the solver/contract can audit it.
                try:
                    from modules.scene_architect import resolve_scene_object_fragment as _r6b_res
                    _frag2, _src2 = _r6b_res(
                        _q, _cx / 1080.0, _cy / 1920.0,
                        size_px=210.0 * _sc,
                        flip_x=bool(_fp.get("flip_x", False)),
                        painter_params=_fp.get("painter_params") if isinstance(_fp.get("painter_params"), dict) else None,
                        width_px=_fp.get("width_px"), height_px=_fp.get("height_px"))
                except Exception:
                    from modules.focal_registry import resolve_focal_fragment as _rff2
                    _frag2, _src2 = _rff2(
                        _q, _cx / 1080.0, _cy / 1920.0,
                        size_px=210.0 * _sc,
                        flip_x=bool(_fp.get("flip_x", False)),
                        embed_fn=lambda *a, **k: "",
                        painter_params=_fp.get("painter_params") if isinstance(_fp.get("painter_params"), dict) else None,
                        width_px=_fp.get("width_px"), height_px=_fp.get("height_px"))
                    _src2 = "registry" if _src2 == "hand_drawn" else str(_src2)
                _entry["resolve_source"] = _src2
                if not _frag2:
                    _entry["drawn"] = False
                    _entry["drawn_bbox"] = None
                else:
                    _db2, _rec2 = _measured_fragment_bbox(
                        _frag2, asset=_q, source=_src2)
                    if _db2 is not None:
                        _entry["drawn_bbox"] = _db2
                    elif _rec2:
                        _entry["bbox_unmeasured"] = _rec2
            except Exception:
                pass
            _out.append(_entry)
        return _out
    except Exception:
        return []


def _preset_backdrop_occluders(theme: str, scene: Optional[dict] = None) -> list[dict]:
    """Bboxes of the large preset backdrop masses (generic mechanism).

    Only the preset-painter branches in _build_scene_svg_core that
    paint one dominant central mass register here, with the same
    constants the branch paints (max-extent union across its layout
    variants, so the layout seed cannot desync the registry). The
    list is the occluder registry for focal placement: a focal prop
    drawn by the outer _bg_object_overlay whose bbox sits inside one
    of these masses reads as a detail ON the mass, not as its own
    object. Other themes register nothing in this round — the
    mechanism (a bbox list, consumed generically) is the fix; each
    additional mass is a constants-only registration.
    """
    _th = str(theme or "").strip().lower()
    if _th == "volcano_lava":
        # Cone polygon; layout B widens the base to x=120, so the
        # registered polygon is the union of both variants.
        _poly = [(120.0, 1460.0), (430.0, 860.0), (650.0, 860.0), (960.0, 1460.0)]
        return [{"bbox": (120.0, 860.0, 960.0, 1460.0), "polys": [_poly],
                 "label": "preset:volcano_cone", "query": "", "canonical": "", "kind": "preset"}]
    if _th == "ancient_ruins":
        # Two pyramid polygons, exact branch constants.
        return [{"bbox": (120.0, 860.0, 1060.0, 1460.0),
                 "polys": [[(120.0, 1460.0), (440.0, 860.0), (760.0, 1460.0)],
                           [(560.0, 1460.0), (820.0, 980.0), (1060.0, 1460.0)]],
                 "label": "preset:pyramids", "query": "", "canonical": "", "kind": "preset"}]
    if _th in ("nature_park",):
        # Mountain polygons, exact branch constants.
        return [{"bbox": (-40.0, 880.0, 1120.0, 1460.0),
                 "polys": [[(-40.0, 1460.0), (240.0, 940.0), (540.0, 1460.0)],
                           [(420.0, 1460.0), (780.0, 880.0), (1120.0, 1460.0)]],
                 "label": "preset:mountains", "query": "", "canonical": "", "kind": "preset"}]
    return []


def _point_in_poly(x: float, y: float, poly: list) -> bool:
    """Ray-casting point-in-polygon (boundary counts as inside)."""
    _inside = False
    _n = len(poly)
    for _i in range(_n):
        _x1, _y1 = poly[_i]
        _x2, _y2 = poly[(_i + 1) % _n]
        if (_y1 > y) != (_y2 > y):
            _xi = _x1 + (y - _y1) * (_x2 - _x1) / (_y2 - _y1)
            if x <= _xi:
                _inside = not _inside
    return _inside


def _poly_cover_frac(bbox: tuple[float, float, float, float], polys: list) -> float:
    """Fraction of ``bbox`` covered by the union of ``polys``.

    20x20 centre sampling: a bbox cover badly overstates a
    triangle (its empty corners), which is exactly how a tower
    beside a volcano cone reads as "inside" it. Sampling the
    actual polygons is the honest measure, and the same helper
    serves probes. Deterministic; no geometry library needed.
    """
    if not polys or _bbox_area(bbox) <= 0:
        return 0.0
    _n = 20
    _hit = 0
    for _i in range(_n):
        _x = bbox[0] + (_i + 0.5) * (bbox[2] - bbox[0]) / _n
        for _j in range(_n):
            _y = bbox[1] + (_j + 0.5) * (bbox[3] - bbox[1]) / _n
            if any(_point_in_poly(_x, _y, _p) for _p in polys):
                _hit += 1
    return _hit / float(_n * _n)


def _occluder_cover_frac(bbox: tuple[float, float, float, float], occluder: dict) -> float:
    """Cover of ``bbox`` by one occluder: polygon sampling when the
    occluder registers polygons, bbox overlap otherwise."""
    _polys = occluder.get("polys")
    if _polys:
        return _poly_cover_frac(bbox, _polys)
    return _bbox_cover_frac(bbox, occluder["bbox"])


def _append_joint_review_reason(scene: dict, reason: str) -> None:
    """Append a reason to an EXISTING review_reasons list only.

    The shared-list pattern compile_world_recipe_to_svg already
    uses: a fresh scene gains no fields (the build_scene_svg
    no-mutation pin), but a scene already under review — whose list
    object the render copy shares with the caller's dict — gets the
    reason appended (deduplicated). Never raises.
    """
    try:
        if not isinstance(scene, dict):
            return
        _existing = scene.get("review_reasons")
        if not isinstance(_existing, list):
            return
        scene["needs_review"] = True
        if reason not in _existing:
            _existing.append(reason)
    except Exception:
        pass


def solve_hero_placement(hero_prop: str, hero_cx: float, hero_cy: float, hero_s: float,
                         framing: str, shot_type: str,
                         scene: Optional[dict] = None,
                         occluders=None, notes: Optional[list] = None) -> tuple[float, float, float]:
    """Place a hero inside the design crop window, clear of the actor.

    Returns (hero_cx, hero_cy, hero_s). Pure bbox geometry, using the
    hero's true (possibly asymmetric) extents (dx0 <= 0 <= dx1 relative
    to the anchor) measured by _hero_bbox. Applies ONLY to discrete
    objects (see _HERO_DISCRETE_OBJECTS) outside the centre-by-design
    framings (closeup/macro/top_down/low_angle); every other hero keeps
    the builder placement, as before Stream C:

    Round 4-A joint visibility: when ``occluders`` carries focal
    bboxes (see _joint_focal_bboxes), the hero must also avoid
    burying them. Centre-by-design framings keep the old placement
    (the macro/top_down composition IS the framing) and only record
    the cover; every other framing runs a focal-avoidance refinement
    after the existing actor separation (discrete heroes) or from
    the builder placement (backdrop heroes, previously untouched).
    A focal whose query is the hero's own subject (same canonical /
    alias word) is never a move target — it is the same object the
    dedup/reconcile conflict already owns — it is only recorded.
    Decisions are appended to ``notes`` (a caller-owned list) with
    the existing reason vocabulary (hero_covers_focal /
    hero_moved_for_focal); nothing is recorded when no occluders
    are passed, so all pre-existing callers are byte-identical.
    1. shrink (drawn-width floor, see below) until the measured hero
       bbox fits the design window, then clamp inside it;
    2. shrink (same floor) and/or push the hero so its edge clears the
       actor; when hero + actor cannot both fit side by side the hero
       stays fit-to-window and the residual overlap is the actor-side
       solver's job.
    """
    _fr = str(framing or "medium").lower()
    # Round 4-A: focal entries the hero must not bury. Same-subject
    # focals (the hero's own canonical / alias words) are recorded
    # but never move targets.
    _all_occs = _normalise_joint_occluders(occluders) if occluders else []
    _focal_occs = [o for o in _all_occs if o["kind"] == "focal"]
    _alias_words = tuple(_HERO_ALIAS_QUERY_WORDS.get(str(hero_prop), ()))
    def _is_same_subject(_o: dict) -> bool:
        if _o["canonical"] and _o["canonical"] == str(hero_prop):
            return True
        _q = str(_o["query"] or "").lower()
        if _q and any(_w in _q for _w in _alias_words):
            return True
        # Round 5-A: a focal that supports this hero (Stream D
        # ``support_of`` metadata, when present — a pedestal, a
        # nest, a stand) is the hero's own support, not a rival
        # object: recorded only, never a move target. Absent
        # metadata changes nothing. The mark's value is the
        # SUPPORTED focal's query as reconcile wrote it (a string
        # like "fire crystal", spaces, no underscores), while
        # ``hero_prop`` is the canonical id ("fire_crystal") — so
        # the comparison must normalise both sides exactly as
        # reconcile's ``_focal_norm`` does (lowercase, every
        # non-alphanumeric run -> one space), or the mark is
        # silently ignored for every hero with no alias-map entry
        # (fire_crystal, dino_egg, wind_jewel, ...). The mark is
        # only ever read from reconcile's fresh output (see
        # _joint_focal_bboxes, which re-runs reconcile at render
        # time and pops stale marks first in _mark_support_props):
        # never from a stored recipe.
        _sup = _o.get("support_of")
        if _sup is not None:
            _sups = _sup if isinstance(_sup, (list, tuple, set)) else (_sup,)
            _hero_norm = re.sub(r"[^a-z0-9]+", " ", str(hero_prop).lower()).strip()
            for _s in _sups:
                _sl = re.sub(r"[^a-z0-9]+", " ", str(_s or "").lower()).strip()
                if not _sl:
                    continue
                if _sl == _hero_norm:
                    return True
                if any(_w in _sl for _w in _alias_words):
                    return True
        return False
    # Round 5-A: only DRAWN focals are move targets. A focal with
    # no drawn fragment was never emitted, so it cannot be covered
    # and must never shrink or shift the hero; it is recorded as
    # absent (focal_absent) instead. Entries without a drawn record
    # (older callers) fail open to drawn.
    def _cover_bbox(_o: dict) -> tuple[float, float, float, float]:
        if _o.get("drawn", True) and _o.get("drawn_bbox"):
            return _o["drawn_bbox"]
        return _o["bbox"]
    _protect = [o for o in _focal_occs if not _is_same_subject(o) and o.get("drawn", True)]
    _absent = [o for o in _focal_occs if not _is_same_subject(o) and not o.get("drawn", True)]
    _absent_ids = {id(o) for o in _absent}
    _same_subj = [o for o in _focal_occs if _is_same_subject(o)]

    def _record_cover(_hb: tuple, _entries: list, _moved_from: Optional[dict] = None) -> None:
        if notes is None:
            return
        for _o in _entries:
            _label = _o["canonical"] or _o["label"] or _o["query"]
            if id(_o) in _absent_ids:
                _reason = f"focal_absent:{_label}"
                if _reason not in notes:
                    notes.append(_reason)
                continue
            if not _o.get("drawn", True):
                continue
            _frac = _bbox_cover_frac(_cover_bbox(_o), _hb)
            if _frac >= 0.50:
                _reason = f"hero_covers_focal:{_label}:{_frac:.2f}"
                if _reason not in notes:
                    notes.append(_reason)
            if _moved_from is not None:
                _before = _moved_from.get(id(_o))
                if _before is not None and _before - _frac >= 0.15:
                    _reason = f"hero_moved_for_focal:{_label}:{_before:.2f}->{_frac:.2f}"
                    if _reason not in notes:
                        notes.append(_reason)

    def _refine_for_focal(_cx0: float, _cy0: float, _s_tot: float):
        """Shift/shrink a placed hero so it stops burying focals.

        Round 5-A prominence-preserving refinement: cover is
        measured against each focal's DRAWN bbox (real fragment
        ink, see _joint_focal_bboxes), never the slot box. Scale
        is a primary cost, not a tie-break: scales are tried
        largest-first and the FIRST scale whose best shift keeps
        every protectable focal at most half covered (and improves
        cover by > 0.10) wins, so the hero is never shrunk further
        than the largest clearing scale. The old
        (max-cover, actor-cover, -scale) key let the actor-cover
        tie-break drive the hero to its floor even when a
        shift-only move at full scale cleared the focals (the OTS
        regressions: pearl/egg/crystal shrunk to 0.35x). Actor
        separation is the runtime solver's job and no longer
        influences this choice. For SUBJECT heroes (discrete
        objects, or OTS framing — the hero IS the shot's subject)
        shrinking is budget-capped at 0.70x the incoming scale:
        beyond that, only a shift-only move may win, and residual
        cover is recorded honestly instead of destroying the
        subject to save a supporting prop. Backdrop heroes keep
        the old floor (487px drawn width / 0.35x in OTS) but gain
        the same largest-clearing-scale rule. Candidates are
        deliberately not clamped into the window — the visibility
        gate below (at least 80% inside the MID-SHOT window, see
        _mid_shot_design_window) decides how far out a hero may
        hang. Cy never moves.
        """
        if not _protect:
            if _same_subj:
                _record_cover(_hero_bbox(hero_prop, _cx0, _cy0, _s_tot), _same_subj)
            if _absent:
                _record_cover(_hero_bbox(hero_prop, _cx0, _cy0, _s_tot), _absent)
            return _cx0, _cy0, _s_tot
        # Visibility is judged against the MID-SHOT window (see
        # _mid_shot_design_window): the max-zoom window includes
        # transient zoom_through edge spikes that would veto every
        # focal-avoiding move for the whole shot.
        try:
            _win_left, _win_right = _mid_shot_design_window(scene, hero_cx=_cx0)
        except Exception:
            try:
                _win_left, _win_right = design_crop_window(scene, hero_cx=_cx0)
            except Exception:
                _win_left, _win_right = 0.0, 1080.0
        _win_w = max(1.0, _win_right - _win_left)
        _hb0 = _hero_bbox(hero_prop, _cx0, _cy0, _s_tot)
        _covers0 = {id(_o): _bbox_cover_frac(_cover_bbox(_o), _hb0) for _o in _protect}
        _max0 = max(_covers0.values()) if _covers0 else 0.0
        if _max0 <= 0.50:
            _record_cover(_hb0, _protect + _same_subj + _absent)
            return _cx0, _cy0, _s_tot
        _nominal = float(_HERO_NOMINAL_W.get(hero_prop, 620))
        # Floor on the TOTAL scale, mirroring the discrete solver:
        # 487px drawn width (or 0.4x builder scale), 0.35x in OTS.
        _builder_floor = (0.35 * hero_s) if _fr == "ots" else max(
            0.4 * hero_s, 487.0 / max(1.0, _nominal))
        _floor_rel = max(0.35, min(1.0, _builder_floor / max(0.05, _s_tot)))
        # Subject heroes (discrete objects / OTS framing) may not
        # shrink below 70% of the incoming scale to uncover focals:
        # the subject's readability outranks a supporting prop's
        # full visibility. Backdrop heroes keep _floor_rel.
        _is_subject_hero = (hero_prop in _HERO_DISCRETE_OBJECTS
                            or _fr in ("ots", "over_the_shoulder"))
        _shrink_floor_rel = 0.70 if _is_subject_hero else _floor_rel
        # Scale grid NEVER goes below the drawn-width floor: the
        # fixed steps are kept only when they stay >= _floor_rel
        # (a 0.55x candidate on a hero whose floor is 0.70x would
        # shrink it under the 487px pin the phase7/8 tests guard).
        _mults = []
        for _m in (1.0, 0.85, 0.70, 0.55, _floor_rel):
            _m = max(0.35, min(1.0, float(_m)))
            if _m + 1e-9 < _floor_rel:
                continue
            if all(abs(_m - _x) > 1e-6 for _x in _mults):
                _mults.append(_m)

        def _best_shift(_m: float):
            """Best (key, cx, hb, maxc, vis) at one scale, or None.

            Within a scale the shift minimising the worst drawn
            cover wins, then the smallest shift; the actor box is
            deliberately not a factor (runtime solver's job).
            """
            _dx0 = _hero_bbox(hero_prop, _cx0, _cy0, _s_tot * _m)[0] - _cx0
            _dx1 = _hero_bbox(hero_prop, _cx0, _cy0, _s_tot * _m)[2] - _cx0
            _lo = _win_left - _dx0 + 8.0
            _hi = _win_right - _dx1 - 8.0
            # Candidate centres: the current position, the
            # window-clamped edges, the focal-clear positions, the
            # window thirds, and shifts off the current position.
            # Candidates are deliberately NOT clamped into the
            # window: a hero hanging slightly out of the window
            # (visibility gate below) is the trade that uncovers a
            # focal a fully-in-window hero cannot clear.
            _cxs = {_cx0}
            if _lo <= _hi:
                _cxs.add(min(max(_cx0, _lo), _hi))
                _cxs.add(_lo); _cxs.add(_hi)
            _cxs.add(_win_left + _win_w / 3.0)
            _cxs.add(_win_left + 2.0 * _win_w / 3.0)
            for _shift in (_win_w / 4.0, _win_w / 3.0, _win_w / 2.0):
                _cxs.add(_cx0 - _shift); _cxs.add(_cx0 + _shift)
            for _o in _protect:
                _fb = _cover_bbox(_o)
                _cxs.add(_fb[0] - 12.0 - _dx1)
                _cxs.add(_fb[2] + 12.0 - _dx0)
            _best = None
            for _cx in sorted(_cxs):
                _hb = _hero_bbox(hero_prop, _cx, _cy0, _s_tot * _m)
                _maxc = max((_bbox_cover_frac(_cover_bbox(_o), _hb) for _o in _protect), default=0.0)
                _vis_w = max(0.0, min(_hb[2], _win_right) - max(_hb[0], _win_left))
                _vis = _vis_w / max(1.0, _hb[2] - _hb[0])
                # Single visibility tier: a candidate counts only
                # when at least 80% of its width stays inside the
                # design window. A 70% tier let heroes hang far
                # enough out to break the 487px drawn-width pin
                # (phase7/8 hero markers), so it is gone: when no
                # 80% candidate uncovers the focals, the hero stays
                # and the cover is recorded instead.
                if _vis >= 0.80:
                    _key = (_maxc, abs(_cx - _cx0))
                    if _best is None or _key < _best[0]:
                        _best = (_key, _cx, _hb, _maxc, _vis)
            return _best

        # Largest-first: the first scale (at or above the shrink
        # floor) whose best shift clears the focals wins. For
        # subject heroes the shrink floor is the 0.70x prominence
        # budget, so a scale below it is never even tried.
        for _m in _mults:
            if _m + 1e-9 < _shrink_floor_rel:
                continue
            _cand = _best_shift(_m)
            if _cand is not None:
                (_key, _cx_b, _hb_b, _maxc_b, _vis_b) = _cand
                if _maxc_b <= 0.50 and _maxc_b < _max0 - 0.10:
                    _record_cover(_hb_b, _same_subj + _absent)
                    _record_cover(_hb_b, _protect, _covers0)
                    return _cx_b, _cy0, _s_tot * _m
        if _is_subject_hero:
            # No in-budget scale clears the focals: fall back to
            # the best shift-only move if it improves cover
            # meaningfully, and record the residual cover instead
            # of shrinking past the budget.
            _cand1 = _best_shift(1.0)
            if _cand1 is not None:
                (_key1, _cx1, _hb1, _maxc1, _vis1) = _cand1
                if _maxc1 < _max0 - 0.10:
                    _record_cover(_hb1, _same_subj + _absent)
                    _record_cover(_hb1, _protect, _covers0)
                    return _cx1, _cy0, _s_tot
        _record_cover(_hb0, _protect + _same_subj + _absent)
        return _cx0, _cy0, _s_tot

    # Old-behaviour scope (Round 3/4): closeup/macro/top_down/low_angle
    # centre the hero by design and are never separated; the framing
    # itself decides what is visible, so a focal buried there is
    # recorded, not moved (the crop recorder owns the exclusion).
    # Anchor-bound heroes (fire_sword) join them: their fragment is
    # seated relative to the actor's hand, so moving the hero would
    # rewrite the anchor contract — record, never move.
    if _fr in ("closeup", "macro", "top_down", "low_angle") or hero_prop in _HERO_USES_ACTOR_ANCHOR:
        if _focal_occs:
            _record_cover(_hero_bbox(hero_prop, hero_cx, hero_cy, hero_s),
                          _protect + _same_subj + _absent)
        return hero_cx, hero_cy, hero_s
    if hero_prop not in _HERO_DISCRETE_OBJECTS:
        # Backdrop heroes kept the builder placement before Stream C.
        # With focal occluders they now run the focal refinement from
        # that placement; without occluders this is unreachable
        # (identical return), so pre-existing callers are unchanged.
        if _focal_occs:
            return _refine_for_focal(hero_cx, hero_cy, hero_s)
        return hero_cx, hero_cy, hero_s
    _win_left, _win_right = design_crop_window(scene, hero_cx=hero_cx)
    _win_w = _win_right - _win_left
    _scale = 1.0
    # Drawn-width floor: data-hero-w (nominal body width x total scale)
    # must stay >= 487px (the 486px QA pin + 1px int() guard), unless
    # the design window itself is too narrow for 487px. OTS is exempt
    # (floor 0.35): the OTS composition rule — hero to the open side,
    # pinned by fidelity2 §12/13 — requires the shrink, and the hero is
    # background content seen past the shoulder there.
    _nominal_w = float(_HERO_NOMINAL_W.get(hero_prop, 620))
    _floor = max(0.4, 487.0 / max(1.0, _nominal_w * max(hero_s, 0.1)))
    _floor_eff = 0.35 if _fr == "ots" else _floor

    def _extents(_sc_mult: float) -> tuple[float, float, float]:
        _hb = _hero_bbox(hero_prop, hero_cx, hero_cy, hero_s * _sc_mult)
        return _hb[0] - hero_cx, _hb[2] - hero_cx, _hb[2] - _hb[0]

    _dx0, _dx1, _hero_w = _extents(_scale)
    if _hero_w > _win_w - 40.0 and _hero_w > 0:
        _need = (_win_w - 40.0) / _hero_w
        if _win_w - 40.0 >= 487.0:
            _scale = max(_floor, _need)
        else:
            _scale = max(0.4, _need)
        _dx0, _dx1, _hero_w = _extents(_scale)
    _lo = _win_left - _dx0 + 8.0
    _hi = _win_right - _dx1 - 8.0
    if _lo > _hi:
        _cx = (_win_left + _win_right) / 2.0
    else:
        _cx = min(max(hero_cx, _lo), _hi)
    # Actor separation: actor design box in 1080 coords (core box: the
    # pointing arm reaching into the hero is a gesture, not occlusion).
    # (Only discrete heroes reach here; see the early returns above.)
    try:
        from modules.cartoon_engine import actor_box_from_xy, design_actor_anchor
        _sc = scene if isinstance(scene, dict) else {}
        try:
            _sx0 = float(_sc.get("stickman_x", 0.5))
            _sy0 = float(_sc.get("stickman_y", 0.67))
        except (TypeError, ValueError):
            _sx0, _sy0 = 0.5, 0.67
        _ax, _ay, _ss = design_actor_anchor(_sc, _sx0, _sy0)
        _ab = actor_box_from_xy(_ax * 1080.0, _ay * 1920.0, _ss,
                                str(_sc.get("stickman_anim") or ""), core=True)
        _hb2 = _hero_bbox(hero_prop, _cx, hero_cy, hero_s * _scale)
        _ox = min(_hb2[2], _ab[2]) - max(_hb2[0], _ab[0])
        _oy = min(_hb2[3], _ab[3]) - max(_hb2[1], _ab[1])
        if _ox > 0 and _oy > 0:
            _actor_w = _ab[2] - _ab[0]
            # Shrink further (floor _floor_eff) so hero + actor fit
            # side by side inside the window, then re-clamp.
            _target = _win_w - _actor_w - 24.0
            if _target > 0 and _hero_w > _target and _scale * (_target / _hero_w) >= _floor_eff:
                _scale *= _target / _hero_w
                _dx0, _dx1, _hero_w = _extents(_scale)
                _lo = _win_left - _dx0 + 8.0
                _hi = _win_right - _dx1 - 8.0
                if _lo > _hi:
                    _cx = (_win_left + _win_right) / 2.0
                else:
                    _cx = min(max(_cx, _lo), _hi)
                _hb2 = _hero_bbox(hero_prop, _cx, hero_cy, hero_s * _scale)
                _ox = min(_hb2[2], _ab[2]) - max(_hb2[0], _ab[0])
                _oy = min(_hb2[3], _ab[3]) - max(_hb2[1], _ab[1])
            if _ox > 0 and _oy > 0:
                # Push so the hero's edge clears the actor (not merely to
                # the window edge — the actor stands inside the window).
                # If the actor-clear position would cut the hero, shrink
                # the hero (discrete objects only, floor 0.35x) until it
                # fits between the window edge and the actor.
                _gap = 12.0
                _go_left = _ax * 1080.0 >= (_win_left + _win_right) / 2.0
                _sides = ("left", "right") if _go_left else ("right", "left")
                _placed = False
                for _side in _sides:
                    if _side == "left":
                        _avail = (_ab[0] - _gap) - (_win_left + 8.0)
                    else:
                        _avail = (_win_right - 8.0) - (_ab[2] + _gap)
                    if _avail <= 0:
                        continue
                    _sc_try, _dx0_try, _dx1_try, _w_try = _scale, _dx0, _dx1, _hero_w
                    if _w_try > _avail:
                        _need = _avail / _w_try
                        # Push-shrink floor is _floor_eff (the 487px
                        # drawn-width floor, or 0.35x in OTS): the last
                        # resort before the actor-side solver.
                        if _sc_try * _need >= _floor_eff:
                            _sc_try *= _need
                            _dx0_try, _dx1_try, _w_try = _extents(_sc_try)
                    if _w_try > _avail + 1.0:
                        continue
                    if _side == "left":
                        _cand = _ab[0] - _gap - _dx1_try
                    else:
                        _cand = _ab[2] + _gap - _dx0_try
                    _lo2 = _win_left - _dx0_try + 8.0
                    _hi2 = _win_right - _dx1_try - 8.0
                    if _lo2 - 1.0 <= _cand <= _hi2 + 1.0:
                        _scale, _dx0, _dx1, _hero_w = _sc_try, _dx0_try, _dx1_try, _w_try
                        _cx = min(max(_cand, _lo2), _hi2)
                        _placed = True
                        break
                if not _placed and _fr in ("ots", "over_the_shoulder"):
                    # OTS fallback (Fix-6 Stream A): at giant scale
                    # the actor's design box can be wider than the crop
                    # window, so no push target clears it and the hero
                    # would stay centred behind the actor's head. Put
                    # the hero in the open side of the window — the
                    # third opposite the actor anchor — shrunk (floor
                    # _floor_eff, the OTS 0.35x) only enough to fit
                    # the window, so the runtime solver's edge-shifted
                    # actor leaves the hero's main mass uncovered.
                    # Only fires when the push above failed; the
                    # fidelity2 OTS ground-prop pin (push succeeds at
                    # default scale) is untouched.
                    _open_right = _ax * 1080.0 < (_win_left + _win_right) / 2.0
                    _third = (_win_left + (2.0 / 3.0) * _win_w if _open_right
                              else _win_left + (1.0 / 3.0) * _win_w)
                    _sc_fit, _dx0f, _dx1f, _wf = _scale, _dx0, _dx1, _hero_w
                    if _wf > _win_w - 16.0 and _wf > 0:
                        _need = (_win_w - 16.0) / _wf
                        if _sc_fit * _need >= _floor_eff:
                            _sc_fit *= _need
                            _dx0f, _dx1f, _wf = _extents(_sc_fit)
                    _lo_f = _win_left - _dx0f + 8.0
                    _hi_f = _win_right - _dx1f - 8.0
                    if _lo_f <= _hi_f:
                        _scale, _dx0, _dx1, _hero_w = _sc_fit, _dx0f, _dx1f, _wf
                        _cx = min(max(_third, _lo_f), _hi_f)
                        _placed = True
                if not _placed:
                    _cx = min(max(_cx, _lo), _hi) if _lo <= _hi else _cx
    except Exception:
        pass
    if _focal_occs:
        return _refine_for_focal(_cx, hero_cy, hero_s * _scale)
    return _cx, hero_cy, hero_s * _scale


def _hero_placement(scene: dict, framing: str, shot_type: str,
                    hero_prop: str,
                    occluders=None, notes: Optional[list] = None) -> tuple[float, float, float]:
    """Single hero-placement rule shared by both builders.

    Initial (cx, cy, s) follow the builders' long-standing placement
    (thirds offsets, closeup/macro/top_down/low_angle centres), then
    solve_hero_placement fits/separates by bbox. Returns (cx, cy, s).
    ``occluders``/``notes`` (Round 4-A) forward focal bboxes and the
    decision record to the solver; without them the placement is
    exactly the pre-Round-4-A one.
    """
    _st = str(shot_type or "medium").lower()
    _fr = str(framing or "medium").lower()
    _cx = 810.0 if _st == "rule_thirds_right" else (270.0 if _st == "rule_thirds_left" else 540.0)
    if _fr == "closeup":
        _cx, _cy, _s = 540.0, 880.0, 1.0
    elif _fr == "macro":
        _cx, _cy, _s = _cx, 960.0, 1.0
    elif _fr == "top_down":
        _cx, _cy, _s = 540.0, 960.0, 1.0
    elif _fr == "low_angle":
        _cx, _cy, _s = 540.0, 1080.0, 1.05
    else:
        _cx, _cy, _s = _cx, 1125.0, 1.0
    if not hero_prop:
        return _cx, _cy, _s
    _cx, _cy, _s = solve_hero_placement(hero_prop, _cx, _cy, _s, _fr, _st, scene,
                                        occluders=occluders, notes=notes)
    return _cx, _cy, _s


def _ground_hero_crop_window(framing: str, shot_type: str, anchor_x: float,
                             scene: Optional[dict] = None,
                             hero_cx: float = 540.0) -> tuple[float, float]:
    """Compatibility wrapper over the Stream C design window.

    Same signature/return as the Round 4 mirror; the window now comes
    from compute_crop_window via design_crop_window (single mechanism).
    When the caller passes no scene (the fidelity2 _fit pins do this),
    a minimal scene is built from the explicit (framing, shot_type,
    anchor_x) arguments, as the Round 4 mirror computed from them.
    """
    _sc = dict(scene) if isinstance(scene, dict) else {}
    if not _sc.get("shot_type"):
        _sc["shot_type"] = shot_type
    if "stickman_x" not in _sc:
        _sc["stickman_x"] = float(anchor_x) / 1080.0
    if not isinstance(_sc.get("shot_intent"), dict):
        _sc["shot_intent"] = {"framing": framing, "subject": "general"}
    return design_crop_window(_sc, anchor_x=anchor_x, hero_cx=hero_cx)


def _separate_ground_hero(hero_prop: str, hero_cx: float, hero_s: float,
                          framing: str, shot_type: str,
                          anchor: Optional[tuple[float, float]],
                          scene: Optional[dict] = None) -> tuple[float, float]:
    """Compatibility shim over solve_hero_placement (ground props only).

    Kept so the Round 3/4 pins in the shared harnesses keep calling the
    same function: for ground-prop heroes it returns the solver's
    (cx, scale_mult); for every other hero it returns the input
    unchanged (large heroes loom behind the actor by design), and for
    subject framings / a missing anchor it also returns the input
    unchanged, exactly as before.
    """
    if hero_prop not in _GROUND_PROP_HEROES:
        return hero_cx, 1.0
    if str(framing or "").lower() in ("closeup", "macro", "top_down", "low_angle"):
        return hero_cx, 1.0
    if anchor is None:
        return hero_cx, 1.0
    # Working scene: the explicit arguments win (the anchor IS the
    # actor position, as in the Round 4 mirror); other keys
    # (camera_motion, transitions) come from the scene when present.
    # The fidelity2 pins call with a partial scene or none at all.
    _sc = dict(scene) if isinstance(scene, dict) else {}
    _sc["stickman_x"] = float(anchor[0]) / 1080.0
    _sc["stickman_y"] = float(anchor[1]) / 1920.0
    if not _sc.get("shot_type"):
        _sc["shot_type"] = shot_type
    if not _sc.get("camera_motion"):
        _sc["camera_motion"] = "zoom_in"
    if not _sc.get("transition_in"):
        _sc["transition_in"] = "cut_clean"
    if not _sc.get("transition_out"):
        _sc["transition_out"] = "cut_clean"
    if not isinstance(_sc.get("shot_intent"), dict):
        _sc["shot_intent"] = {"framing": framing, "subject": "general"}
    _cx, _cy, _s = solve_hero_placement(
        hero_prop, hero_cx, 1125.0, hero_s, framing, shot_type, _sc)
    return _cx, _s / max(hero_s, 0.1)


def _hero_fragment(hero_prop: str, cx: float, cy: float, s: float, rng: random.Random, anchor: Optional[tuple[float, float]] = None) -> tuple[str, int]:
    """Return (svg_fragment, hero_width_px) for a hero prop key.

    ``anchor`` is the actor hand position in 1080x1920 pixels (from the
    scene's stickman_x/y); only the fire_sword slash uses it, to seat a
    small hilt near the actor's hand. Without an anchor the slash is
    drawn hilt-less.
    """
    if hero_prop == "captain_face":
        x, y = cx, cy
        inner = (
            f'<circle cx="{x}" cy="{y}" r="{360 * s:.0f}" fill="#0b1220" stroke="{INK}" stroke-width="8"/>'
            f'<path d="M{x - 360 * s:.0f},{y + 60 * s:.0f} Q{x},{y - 470 * s:.0f} {x + 360 * s:.0f},{y + 60 * s:.0f} L{x + 330 * s:.0f},{y + 190 * s:.0f} Q{x},{y + 60 * s:.0f} {x - 330 * s:.0f},{y + 190 * s:.0f} Z" fill="#1e293b" stroke="{INK}" stroke-width="6"/>'
            f'<polygon points="{x - 190 * s:.0f},{y - 330 * s:.0f} {x},{y - 430 * s:.0f} {x + 190 * s:.0f},{y - 330 * s:.0f} {x + 150 * s:.0f},{y - 290 * s:.0f} {x - 150 * s:.0f},{y - 290 * s:.0f}" fill="#7f1d1d" stroke="{INK}" stroke-width="6"/>'
            f'<ellipse cx="{x - 140 * s:.0f}" cy="{y - 30 * s:.0f}" rx="{82 * s:.0f}" ry="{38 * s:.0f}" fill="#ef4444" stroke="{INK}" stroke-width="5"/>'
            f'<ellipse cx="{x + 140 * s:.0f}" cy="{y - 30 * s:.0f}" rx="{82 * s:.0f}" ry="{38 * s:.0f}" fill="#ef4444" stroke="{INK}" stroke-width="5"/>'
            f'<ellipse cx="{x - 140 * s:.0f}" cy="{y - 30 * s:.0f}" rx="{30 * s:.0f}" ry="{30 * s:.0f}" fill="#450a0a"/>'
            f'<ellipse cx="{x + 140 * s:.0f}" cy="{y - 30 * s:.0f}" rx="{30 * s:.0f}" ry="{30 * s:.0f}" fill="#450a0a"/>'
            f'<polyline points="{x - 60 * s:.0f},{y + 90 * s:.0f} {x - 20 * s:.0f},{y + 150 * s:.0f} {x - 70 * s:.0f},{y + 210 * s:.0f}" fill="none" stroke="#64748b" stroke-width="6"/>'
            f'<path d="M{x - 240 * s:.0f},{y + 300 * s:.0f} Q{x},{y + 240 * s:.0f} {x + 240 * s:.0f},{y + 300 * s:.0f} L{x + 200 * s:.0f},{y + 360 * s:.0f} L{x},{y + 310 * s:.0f} L{x - 200 * s:.0f},{y + 360 * s:.0f} Z" fill="#334155" stroke="{INK}" stroke-width="5"/>'
        )
        return _hero_group("captain_face", int(720 * s), inner, _hero_bbox("captain_face", x, y, s)), int(720 * s)
    if hero_prop == "glowing_eyes":
        x, y = cx, cy
        def _eye(sign: int) -> str:
            ex = x + sign * 260 * s
            return (
                f'<path d="M{ex - 170 * s:.0f},{y} Q{ex},{y - 150 * s:.0f} {ex + 170 * s:.0f},{y} Q{ex},{y + 150 * s:.0f} {ex - 170 * s:.0f},{y} Z" fill="#f8fafc" stroke="{INK}" stroke-width="7"/>'
                f'<circle cx="{ex}" cy="{y}" r="{95 * s:.0f}" fill="#dc2626" stroke="{INK}" stroke-width="5"/>'
                f'<circle cx="{ex}" cy="{y}" r="{42 * s:.0f}" fill="#05070e"/>'
                f'<circle cx="{ex - 32 * s:.0f}" cy="{y - 32 * s:.0f}" r="{18 * s:.0f}" fill="#ffffff"/>'
                f'<polyline points="{ex - 190 * s:.0f},{y - 190 * s:.0f} {ex},{y - 230 * s:.0f} {ex + 190 * s:.0f},{y - 180 * s:.0f}" fill="none" stroke="{INK}" stroke-width="10" stroke-linecap="round"/>'
            )
        # Phase 8 grounding: the eyes sit INSIDE a dark face / rock-wall
        # mass instead of floating disembodied in the frame. The mass is
        # drawn first so the eyes and their glow sit on top of it.
        mass = (
            f'<ellipse cx="{x}" cy="{y + 50 * s:.0f}" rx="{470 * s:.0f}" ry="{300 * s:.0f}" fill="#05070e" stroke="{INK}" stroke-width="7"/>'
            f'<path d="M{x - 470 * s:.0f},{y - 120 * s:.0f} L{x - 380 * s:.0f},{y - 260 * s:.0f} L{x - 250 * s:.0f},{y - 190 * s:.0f} L{x - 120 * s:.0f},{y - 280 * s:.0f} L{x + 40 * s:.0f},{y - 200 * s:.0f} L{x + 190 * s:.0f},{y - 270 * s:.0f} L{x + 320 * s:.0f},{y - 180 * s:.0f} L{x + 470 * s:.0f},{y - 110 * s:.0f}" fill="none" stroke="{INK}" stroke-width="6" stroke-linecap="round"/>'
            f'<ellipse cx="{x}" cy="{y}" rx="{430 * s:.0f}" ry="{240 * s:.0f}" fill="none" stroke="#ef4444" stroke-width="5" stroke-opacity="0.35"/>'
            f'<polyline points="{x - 300 * s:.0f},{y + 260 * s:.0f} {x - 200 * s:.0f},{y + 150 * s:.0f} {x - 240 * s:.0f},{y + 60 * s:.0f}" fill="none" stroke="#1e293b" stroke-width="6"/>'
        )
        inner = mass + _eye(-1) + _eye(1) + f'<ellipse cx="{x}" cy="{y}" rx="{430 * s:.0f}" ry="{240 * s:.0f}" fill="#ef4444" fill-opacity="0.12"/>'
        return _hero_group("glowing_eyes", int(880 * s), inner, _hero_bbox("glowing_eyes", x, y, s)), int(880 * s)
    if hero_prop == "torn_map":
        x, y = cx, cy
        w, h = 720 * s, 940 * s
        inner = (
            f'<g transform="rotate(-8 {x} {y})">'
            f'<polygon points="{x - w / 2:.0f},{y - h / 2:.0f} {x + w / 2 - 30:.0f},{y - h / 2 + 24:.0f} {x + w / 2:.0f},{y - h / 2 + 180:.0f} {x + w / 2 - 18:.0f},{y + h / 2 - 90:.0f} {x + w / 2 - 60:.0f},{y + h / 2:.0f} {x - w / 2 + 44:.0f},{y + h / 2 - 20:.0f} {x - w / 2:.0f},{y + h / 2 - 240:.0f} {x - w / 2 + 26:.0f},{y - h / 2 + 150:.0f}" fill="#fde68a" stroke="#78350f" stroke-width="6"/>'
            f'<circle cx="{x}" cy="{y - 150 * s:.0f}" r="{120 * s:.0f}" fill="#1e293b"/>'
            f'<circle cx="{x - 44 * s:.0f}" cy="{y - 170 * s:.0f}" r="{30 * s:.0f}" fill="#fde68a"/>'
            f'<circle cx="{x + 44 * s:.0f}" cy="{y - 170 * s:.0f}" r="{30 * s:.0f}" fill="#fde68a"/>'
            f'<polygon points="{x},{y - 120 * s:.0f} {x - 18 * s:.0f},{y - 84 * s:.0f} {x + 18 * s:.0f},{y - 84 * s:.0f}" fill="#fde68a"/>'
            f'<path d="M{x - 150 * s:.0f},{y - 20 * s:.0f} L{x - 60 * s:.0f},{y + 60 * s:.0f} M{x + 60 * s:.0f},{y - 20 * s:.0f} L{x + 150 * s:.0f},{y + 60 * s:.0f} M{x - 150 * s:.0f},{y + 60 * s:.0f} L{x - 60 * s:.0f},{y - 20 * s:.0f} M{x + 150 * s:.0f},{y - 20 * s:.0f} L{x + 60 * s:.0f},{y + 60 * s:.0f}" stroke="#1e293b" stroke-width="10" stroke-linecap="round"/>'
            f'<polyline points="{x - 260 * s:.0f},{y + 260 * s:.0f} {x - 80 * s:.0f},{y + 180 * s:.0f} {x + 60 * s:.0f},{y + 300 * s:.0f} {x + 240 * s:.0f},{y + 200 * s:.0f}" fill="none" stroke="#b45309" stroke-width="6" stroke-dasharray="18 14"/>'
            f'<circle cx="{x + 200 * s:.0f}" cy="{y + 300 * s:.0f}" r="{58 * s:.0f}" fill="none" stroke="#b45309" stroke-width="6"/>'
            f'<polygon points="{x + 200 * s:.0f},{y + 258 * s:.0f} {x + 214 * s:.0f},{y + 300 * s:.0f} {x + 200 * s:.0f},{y + 342 * s:.0f} {x + 186 * s:.0f},{y + 300 * s:.0f}" fill="#dc2626"/>'
            f'<path d="M{x - 240 * s:.0f},{y + 330 * s:.0f} L{x - 180 * s:.0f},{y + 390 * s:.0f} M{x - 180 * s:.0f},{y + 330 * s:.0f} L{x - 240 * s:.0f},{y + 390 * s:.0f}" stroke="#dc2626" stroke-width="12" stroke-linecap="round"/>'
            "</g>"
        )
        return _hero_group("torn_map", int(720 * s), inner, _hero_bbox("torn_map", x, y, s)), int(720 * s)
    if hero_prop == "ghost_ship":
        x, y = cx, cy
        inner = (
            f'<path d="M{x - 390 * s:.0f},{y + 120 * s:.0f} L{x + 390 * s:.0f},{y + 120 * s:.0f} L{x + 300 * s:.0f},{y + 250 * s:.0f} L{x - 300 * s:.0f},{y + 250 * s:.0f} Z" fill="#3f2d1e" stroke="{INK}" stroke-width="7"/>'
            f'<rect x="{x - 360 * s:.0f}" y="{y + 150 * s:.0f}" width="{720 * s:.0f}" height="16" fill="#1e293b"/>'
            + "".join(
                f'<line x1="{x + dx * s:.0f}" y1="{y - 420 * s:.0f}" x2="{x + dx * s:.0f}" y2="{y + 120 * s:.0f}" stroke="#292524" stroke-width="10"/>'
                for dx in (-240, 0, 240)
            )
            + "".join(
                f'<polygon points="{x + dx * s - 130 * s:.0f},{y - 380 * s:.0f} {x + dx * s + 130 * s:.0f},{y - 380 * s:.0f} {x + dx * s + 110 * s:.0f},{y - 160 * s:.0f} {x + dx * s - 90 * s:.0f},{y - 200 * s:.0f}" fill="#e2e8f0" fill-opacity="0.92" stroke="{INK}" stroke-width="5"/>'
                for dx in (-240, 0, 240)
            )
            + f'<polygon points="{x + 240 * s:.0f},{y - 420 * s:.0f} {x + 330 * s:.0f},{y - 390 * s:.0f} {x + 240 * s:.0f},{y - 356 * s:.0f}" fill="#dc2626" stroke="{INK}" stroke-width="4"/>'
            + "".join(
                f'<circle cx="{x + dx * s:.0f}" cy="{y + 185 * s:.0f}" r="{22 * s:.0f}" fill="#fbbf24" stroke="{INK}" stroke-width="4"/>'
                for dx in (-220, -80, 80, 220)
            )
            + f'<path d="M{x - 460 * s:.0f},{y + 250 * s:.0f} Q{x - 300 * s:.0f},{y + 210 * s:.0f} {x - 140 * s:.0f},{y + 250 * s:.0f} T{x + 180 * s:.0f},{y + 250 * s:.0f} T{x + 460 * s:.0f},{y + 250 * s:.0f}" fill="none" stroke="#e0f2fe" stroke-width="8" stroke-linecap="round"/>'
        )
        return _hero_group("ghost_ship", int(780 * s), inner, _hero_bbox("ghost_ship", x, y, s)), int(780 * s)
    if hero_prop == "treasure_chest":
        x, y = cx, cy
        coins = "".join(
            f'<circle cx="{x + dx * s:.0f}" cy="{y + dy * s:.0f}" r="{26 * s:.0f}" fill="#fbbf24" stroke="{INK}" stroke-width="4"/>'
            for dx, dy in ((-240, 210), (-160, 240), (-60, 250), (60, 250), (170, 240), (250, 205), (-200, -120), (140, -170), (-40, -230))
        )
        inner = (
            f'<ellipse cx="{x}" cy="{y + 120 * s:.0f}" rx="{420 * s:.0f}" ry="{300 * s:.0f}" fill="#fbbf24" fill-opacity="0.28"/>'
            f'<rect x="{x - 330 * s:.0f}" y="{y - 60 * s:.0f}" width="{660 * s:.0f}" height="{300 * s:.0f}" rx="18" fill="#92400e" stroke="{INK}" stroke-width="7"/>'
            f'<path d="M{x - 330 * s:.0f},{y - 40 * s:.0f} Q{x},{y - 260 * s:.0f} {x + 330 * s:.0f},{y - 40 * s:.0f} L{x + 330 * s:.0f},{y - 60 * s:.0f} L{x - 330 * s:.0f},{y - 60 * s:.0f} Z" fill="#b45309" stroke="{INK}" stroke-width="7"/>'
            f'<rect x="{x - 30 * s:.0f}" y="{y - 100 * s:.0f}" width="{60 * s:.0f}" height="{130 * s:.0f}" rx="10" fill="#fbbf24" stroke="{INK}" stroke-width="5"/>'
            f'<circle cx="{x}" cy="{y - 40 * s:.0f}" r="{20 * s:.0f}" fill="#78350f"/>'
            + coins
            + f'<path d="M{x - 300 * s:.0f},{y + 260 * s:.0f} L{x + 300 * s:.0f},{y + 260 * s:.0f}" stroke="#fde047" stroke-width="6" stroke-linecap="round"/>'
        )
        return _hero_group("treasure_chest", int(660 * s), inner, _hero_bbox("treasure_chest", x, y, s)), int(660 * s)
    if hero_prop == "skull_island":
        x, y = cx, cy
        name = hero_prop
        inner = (
            f'<polygon points="{x - 360 * s:.0f},{y + 120 * s:.0f} {x - 300 * s:.0f},{y - 160 * s:.0f} {x - 120 * s:.0f},{y - 260 * s:.0f} {x + 140 * s:.0f},{y - 240 * s:.0f} {x + 320 * s:.0f},{y - 120 * s:.0f} {x + 360 * s:.0f},{y + 80 * s:.0f} {x + 180 * s:.0f},{y + 240 * s:.0f} {x - 180 * s:.0f},{y + 250 * s:.0f}" fill="#d9a066" stroke="{INK}" stroke-width="7"/>'
            f'<ellipse cx="{x}" cy="{y - 60 * s:.0f}" rx="{230 * s:.0f}" ry="{185 * s:.0f}" fill="#e8dcc8" stroke="{INK}" stroke-width="6"/>'
            f'<ellipse cx="{x - 88 * s:.0f}" cy="{y - 90 * s:.0f}" rx="{58 * s:.0f}" ry="{72 * s:.0f}" fill="#0f172a"/>'
            f'<ellipse cx="{x + 88 * s:.0f}" cy="{y - 90 * s:.0f}" rx="{58 * s:.0f}" ry="{72 * s:.0f}" fill="#0f172a"/>'
            f'<polygon points="{x},{y - 30 * s:.0f} {x - 26 * s:.0f},{y + 24 * s:.0f} {x + 26 * s:.0f},{y + 24 * s:.0f}" fill="#0f172a"/>'
            + "".join(
                f'<line x1="{x + dx * s:.0f}" y1="{y + 60 * s:.0f}" x2="{x + dx * s:.0f}" y2="{y + 120 * s:.0f}" stroke="{INK}" stroke-width="6"/>'
                for dx in (-90, -30, 30, 90)
            )
            + f'<path d="M{x + 260 * s:.0f},{y - 180 * s:.0f} Q{x + 250 * s:.0f},{y - 330 * s:.0f} {x + 270 * s:.0f},{y - 400 * s:.0f}" fill="none" stroke="#78350f" stroke-width="12" stroke-linecap="round"/>'
            + "".join(
                f'<path d="M{x + 270 * s:.0f},{y - 400 * s:.0f} Q{x + 270 + dx * s:.0f},{y - 470 * s:.0f} {x + 270 + dx2 * s:.0f},{y - 430 * s:.0f}" fill="none" stroke="#16a34a" stroke-width="10" stroke-linecap="round"/>'
                for dx, dx2 in ((-110, -170), (100, 170), (0, -20))
            )
            + f'<ellipse cx="{x}" cy="{y + 265 * s:.0f}" rx="{380 * s:.0f}" ry="{38 * s:.0f}" fill="#d9a066" fill-opacity="0.55"/>'
            + f'<path d="M{x - 430 * s:.0f},{y + 250 * s:.0f} Q{x - 200 * s:.0f},{y + 205 * s:.0f} {x},{y + 250 * s:.0f} T{x + 430 * s:.0f},{y + 250 * s:.0f}" fill="none" stroke="#e0f2fe" stroke-width="7" stroke-linecap="round"/>'
        )
        return _hero_group(name, int(720 * s), inner, _hero_bbox(name, x, y, s)), int(720 * s)
    if hero_prop == "island_wide":
        # Fidelity: a generic / deserted island is NOT a skull island. The
        # old shared branch drew the skull rock for both names. island_wide
        # now draws a plain sand island with a palm tree; skull_island
        # keeps the skull rock above. Same group width (720) as before.
        x, y = cx, cy
        inner = (
            f'<polygon points="{x - 360 * s:.0f},{y + 120 * s:.0f} {x - 300 * s:.0f},{y - 60 * s:.0f} {x - 120 * s:.0f},{y - 150 * s:.0f} {x + 140 * s:.0f},{y - 140 * s:.0f} {x + 320 * s:.0f},{y - 40 * s:.0f} {x + 360 * s:.0f},{y + 80 * s:.0f} {x + 180 * s:.0f},{y + 240 * s:.0f} {x - 180 * s:.0f},{y + 250 * s:.0f}" fill="#e7c07a" stroke="{INK}" stroke-width="7"/>'
            f'<ellipse cx="{x - 120 * s:.0f}" cy="{y - 60 * s:.0f}" rx="{150 * s:.0f}" ry="{70 * s:.0f}" fill="#f0d49a" stroke="{INK}" stroke-width="5"/>'
            f'<path d="M{x + 180 * s:.0f},{y - 120 * s:.0f} Q{x + 170 * s:.0f},{y - 300 * s:.0f} {x + 200 * s:.0f},{y - 400 * s:.0f}" fill="none" stroke="#78350f" stroke-width="13" stroke-linecap="round"/>'
            + "".join(
                f'<path d="M{x + 200 * s:.0f},{y - 400 * s:.0f} Q{x + 200 + dx * s:.0f},{y - 470 * s:.0f} {x + 200 + dx2 * s:.0f},{y - 430 * s:.0f}" fill="none" stroke="#16a34a" stroke-width="10" stroke-linecap="round"/>'
                for dx, dx2 in ((-110, -170), (100, 170), (0, -20))
            )
            + f'<ellipse cx="{x - 250 * s:.0f}" cy="{y + 150 * s:.0f}" rx="{90 * s:.0f}" ry="{70 * s:.0f}" fill="#9ca3af" stroke="{INK}" stroke-width="5"/>'
            + f'<ellipse cx="{x}" cy="{y + 265 * s:.0f}" rx="{380 * s:.0f}" ry="{38 * s:.0f}" fill="#e7c07a" fill-opacity="0.55"/>'
            + f'<path d="M{x - 430 * s:.0f},{y + 250 * s:.0f} Q{x - 200 * s:.0f},{y + 205 * s:.0f} {x},{y + 250 * s:.0f} T{x + 430 * s:.0f},{y + 250 * s:.0f}" fill="none" stroke="#e0f2fe" stroke-width="7" stroke-linecap="round"/>'
        )
        return _hero_group("island_wide", int(720 * s), inner, _hero_bbox("island_wide", x, y, s)), int(720 * s)
    if hero_prop == "spike_trap":
        x, y = cx, cy
        spikes = ""
        for i, dx in enumerate((-380, -260, -140, -20, 100, 220, 340)):
            apex = y - (420 + (i % 3) * 110) * s
            spikes += (
                f'<polygon points="{x + dx * s:.0f},{y + 220 * s:.0f} {x + (dx + 55) * s:.0f},{apex:.0f} {x + (dx + 110) * s:.0f},{y + 220 * s:.0f}" fill="#cbd5e1" stroke="{INK}" stroke-width="6"/>'
                f'<polygon points="{x + (dx + 38) * s:.0f},{apex + 46 * s:.0f} {x + (dx + 55) * s:.0f},{apex:.0f} {x + (dx + 72) * s:.0f},{apex + 46 * s:.0f}" fill="#dc2626"/>'
            )
        inner = (
            f'<rect x="{x - 480 * s:.0f}" y="{y + 200 * s:.0f}" width="{960 * s:.0f}" height="{220 * s:.0f}" fill="#475569" stroke="{INK}" stroke-width="6"/>'
            + spikes
            + f'<path d="M{x - 420 * s:.0f},{y - 480 * s:.0f} Q{x},{y - 620 * s:.0f} {x + 420 * s:.0f},{y - 480 * s:.0f}" fill="none" stroke="#f8fafc" stroke-width="7" stroke-opacity="0.7" stroke-dasharray="20 16"/>'
            + f'<path d="M{x - 340 * s:.0f},{y - 560 * s:.0f} Q{x},{y - 680 * s:.0f} {x + 340 * s:.0f},{y - 560 * s:.0f}" fill="none" stroke="#fde047" stroke-width="6" stroke-opacity="0.8"/>'
        )
        return _hero_group("spike_trap", int(900 * s), inner, _hero_bbox("spike_trap", x, y, s)), int(900 * s)
    if hero_prop == "bone_hand_lock":
        x, y = cx, cy
        fingers = ""
        for i, (dx, fh) in enumerate(((-150, 300), (-50, 360), (50, 340), (150, 260))):
            fingers += (
                f'<rect x="{x + (dx - 42) * s:.0f}" y="{y - fh * s:.0f}" width="{84 * s:.0f}" height="{fh * s:.0f}" rx="40" fill="#f8fafc" stroke="{INK}" stroke-width="6"/>'
                f'<line x1="{x + (dx - 42) * s:.0f}" y1="{y - fh * s * 0.55:.0f}" x2="{x + (dx + 42) * s:.0f}" y2="{y - fh * s * 0.55:.0f}" stroke="{INK}" stroke-width="4"/>'
            )
        # Phase 8 grounding: the hand grows out of a forearm + sleeve so it
        # reads as a reaching arm, not a floating hand. Drawn first so the
        # palm, fingers and lock sit on top of it.
        forearm = (
            f'<rect x="{x - 115 * s:.0f}" y="{y + 200 * s:.0f}" width="{230 * s:.0f}" height="{330 * s:.0f}" rx="50" fill="#f8fafc" stroke="{INK}" stroke-width="6"/>'
            f'<line x1="{x - 115 * s:.0f}" y1="{y + 340 * s:.0f}" x2="{x + 115 * s:.0f}" y2="{y + 340 * s:.0f}" stroke="{INK}" stroke-width="4"/>'
            f'<rect x="{x - 155 * s:.0f}" y="{y + 440 * s:.0f}" width="{310 * s:.0f}" height="{150 * s:.0f}" rx="40" fill="#1e293b" stroke="{INK}" stroke-width="6"/>'
            f'<line x1="{x - 155 * s:.0f}" y1="{y + 470 * s:.0f}" x2="{x + 155 * s:.0f}" y2="{y + 470 * s:.0f}" stroke="#64748b" stroke-width="5"/>'
        )
        inner = (
            forearm
            + f'<rect x="{x - 190 * s:.0f}" y="{y - 40 * s:.0f}" width="{380 * s:.0f}" height="{300 * s:.0f}" rx="60" fill="#f8fafc" stroke="{INK}" stroke-width="7"/>'
            + fingers
            + f'<g transform="rotate(38 {x - 230 * s:.0f} {y + 40 * s:.0f})"><rect x="{x - 280 * s:.0f}" y="{y - 20 * s:.0f}" width="{110 * s:.0f}" height="{260 * s:.0f}" rx="50" fill="#f8fafc" stroke="{INK}" stroke-width="6"/></g>'
            + f'<path d="M{x + 60 * s:.0f},{y + 40 * s:.0f} a{110 * s:.0f},{110 * s:.0f} 0 0 1 {220 * s:.0f},0" fill="none" stroke="#94a3b8" stroke-width="26"/>'
            + f'<rect x="{x + 60 * s:.0f}" y="{y + 30 * s:.0f}" width="{220 * s:.0f}" height="{210 * s:.0f}" rx="24" fill="#f59e0b" stroke="{INK}" stroke-width="7"/>'
            + f'<circle cx="{x + 170 * s:.0f}" cy="{y + 110 * s:.0f}" r="{30 * s:.0f}" fill="#1e293b"/>'
            + f'<polygon points="{x + 170 * s:.0f},{y + 120 * s:.0f} {x + 142 * s:.0f},{y + 200 * s:.0f} {x + 198 * s:.0f},{y + 200 * s:.0f}" fill="#1e293b"/>'
        )
        return _hero_group("bone_hand_lock", int(700 * s), inner, _hero_bbox("bone_hand_lock", x, y, s)), int(700 * s)
    if hero_prop == "curse_tablet":
        x, y = cx, cy
        inner = (
            f'<ellipse cx="{x}" cy="{y}" rx="{360 * s:.0f}" ry="{440 * s:.0f}" fill="#a78bfa" fill-opacity="0.25"/>'
            f'<rect x="{x - 290 * s:.0f}" y="{y - 380 * s:.0f}" width="{580 * s:.0f}" height="{760 * s:.0f}" rx="34" fill="#475569" stroke="{INK}" stroke-width="7"/>'
            f'<polyline points="{x - 60 * s:.0f},{y - 380 * s:.0f} {x - 20 * s:.0f},{y - 200 * s:.0f} {x - 70 * s:.0f},{y - 40 * s:.0f} {x + 10 * s:.0f},{y + 180 * s:.0f}" fill="none" stroke="{INK}" stroke-width="5" stroke-opacity="0.7"/>'
            f'<circle cx="{x}" cy="{y - 260 * s:.0f}" r="{52 * s:.0f}" fill="none" stroke="#e9d5ff" stroke-width="7"/>'
            f'<circle cx="{x}" cy="{y - 260 * s:.0f}" r="{20 * s:.0f}" fill="#ef4444"/>'
            + "".join(
                f'<polyline points="{x - 170 * s:.0f},{ry:.0f} {x - 60 * s:.0f},{ry - 34 * s:.0f} {x + 40 * s:.0f},{ry + 30 * s:.0f} {x + 170 * s:.0f},{ry - 20 * s:.0f}" fill="none" stroke="#e9d5ff" stroke-width="7" stroke-linecap="round"/>'
                for ry in (y - 120 * s, y + 10 * s, y + 140 * s)
            )
            + f'<polygon points="{x - 120 * s:.0f},{y + 250 * s:.0f} {x},{y + 180 * s:.0f} {x + 120 * s:.0f},{y + 250 * s:.0f} {x},{y + 320 * s:.0f}" fill="#ef4444" fill-opacity="0.85" stroke="{INK}" stroke-width="5"/>'
        )
        return _hero_group("curse_tablet", int(580 * s), inner, _hero_bbox("curse_tablet", x, y, s)), int(580 * s)
    if hero_prop == "sand_dust":
        x, y = cx, cy
        dots = "".join(
            f'<circle cx="{x + rng.randint(-420, 420) * s:.0f}" cy="{y + rng.randint(-420, 240) * s:.0f}" r="{rng.randint(6, 26) * s:.0f}" fill="#fde68a" fill-opacity="{rng.uniform(0.3, 0.75):.2f}"/>'
            for _ in range(26)
        )
        inner = (
            f'<path d="M{x - 470 * s:.0f},{y + 260 * s:.0f} Q{x - 200 * s:.0f},{y + 140 * s:.0f} {x + 120 * s:.0f},{y + 240 * s:.0f} T{x + 470 * s:.0f},{y + 200 * s:.0f} L{x + 470 * s:.0f},{y + 360 * s:.0f} L{x - 470 * s:.0f},{y + 360 * s:.0f} Z" fill="#e7c27a" stroke="{INK}" stroke-width="5"/>'
            + dots
            + f'<rect x="{x - 210 * s:.0f}" y="{y - 200 * s:.0f}" width="{420 * s:.0f}" height="{260 * s:.0f}" rx="16" fill="none" stroke="#fbbf24" stroke-width="6" stroke-dasharray="22 16" stroke-opacity="0.85"/>'
            + "".join(
                f'<circle cx="{x + dx * s:.0f}" cy="{y + 110 * s:.0f}" r="{24 * s:.0f}" fill="#fbbf24" fill-opacity="{op:.2f}" stroke="{INK}" stroke-width="3"/>'
                for dx, op in ((-140, 0.9), (-40, 0.6), (60, 0.4), (150, 0.25))
            )
        )
        return _hero_group("sand_dust", int(760 * s), inner, _hero_bbox("sand_dust", x, y, s)), int(760 * s)
    if hero_prop == "fire_sword":
        # Phase 8: a SLASH, not a static sword. One tapered arc sweeping
        # diagonally across the frame; flame runs ONLY along the trailing
        # (lower) edge of the arc — no symmetric flame slabs on both sides
        # of a blade, no tip flame, no wide guard, no loose red gem. Coins
        # and embers fly along the arc. A small hilt is drawn only when an
        # actor anchor is near the arc's start (the hilt seats by the
        # actor's hand); otherwise the slash stands alone. No nested <g>:
        # QA regexes read the whole hero group in one match.
        x, y = cx, cy
        start_x, start_y = x - 390 * s, y + 330 * s
        tip_x, tip_y = x + 390 * s, y - 330 * s
        slash = (
            f'<path d="M{start_x:.0f},{start_y:.0f} Q{x - 60 * s:.0f},{y - 260 * s:.0f} {tip_x:.0f},{tip_y:.0f} '
            f'L{x + 330 * s:.0f},{y - 210 * s:.0f} Q{x + 20 * s:.0f},{y - 40 * s:.0f} {x - 330 * s:.0f},{y + 430 * s:.0f} Z" '
            f'fill="#e2e8f0" stroke="{INK}" stroke-width="6"/>'
            f'<path d="M{x - 360 * s:.0f},{y + 300 * s:.0f} Q{x},{y - 160 * s:.0f} {x + 360 * s:.0f},{y - 300 * s:.0f}" fill="none" stroke="#ffffff" stroke-width="10" stroke-opacity="0.8" stroke-linecap="round"/>'
        )
        # Flame tongues along the TRAILING edge only (the lower edge of
        # the band), licking away from the cut direction.
        flames = ""
        for fx0, fy0, fl in (
            (-300, 250, 150), (-170, 130, 175), (-30, 20, 160), (110, -80, 140), (230, -170, 115),
        ):
            px, py = x + fx0 * s, y + fy0 * s
            flames += (
                f'<path d="M{px - 34 * s:.0f},{py:.0f} Q{px},{py + fl * s:.0f} {px + 34 * s:.0f},{py:.0f} Q{px},{py + 52 * s:.0f} {px - 34 * s:.0f},{py:.0f} Z" fill="#f97316" stroke="{INK}" stroke-width="4"/>'
                f'<path d="M{px - 14 * s:.0f},{py + 8 * s:.0f} Q{px},{py + (fl * 0.55) * s:.0f} {px + 14 * s:.0f},{py + 8 * s:.0f} Q{px},{py + 26 * s:.0f} {px - 14 * s:.0f},{py + 8 * s:.0f} Z" fill="#fbbf24"/>'
            )
        coins = "".join(
            f'<circle cx="{x + dx * s:.0f}" cy="{y + dy * s:.0f}" r="{26 * s:.0f}" fill="#fbbf24" stroke="{INK}" stroke-width="4"/>'
            for dx, dy in ((-330, -40), (-180, -190), (30, -260), (220, -300), (340, -160))
        ) + "".join(
            f'<circle cx="{x + dx * s:.0f}" cy="{y + dy * s:.0f}" r="{10 * s:.0f}" fill="#f97316" fill-opacity="0.9"/>'
            for dx, dy in ((-260, 120), (-60, -60), (150, -190), (300, -260))
        )
        hilt = ""
        if anchor is not None:
            ax, ay = float(anchor[0]), float(anchor[1])
            if (ax - start_x) ** 2 + (ay - start_y) ** 2 <= (420 * s) ** 2:
                hilt = (
                    f'<rect x="{start_x - 26 * s:.0f}" y="{start_y - 40 * s:.0f}" width="{52 * s:.0f}" height="{150 * s:.0f}" rx="22" '
                    f'fill="#451a03" stroke="{INK}" stroke-width="6" transform="rotate(-38 {start_x:.0f} {start_y:.0f})"/>'
                )
        inner = slash + flames + coins + hilt
        return _hero_group("fire_sword", int(780 * s), inner, _hero_bbox("fire_sword", x, y, s)), int(780 * s)
    if hero_prop == "monster_silhouettes":
        x, y = cx, cy
        upper_teeth = "".join(
            f'<polygon points="{x + dx * s:.0f},{y - 215 * s:.0f} {x + (dx + 28) * s:.0f},{y - 215 * s:.0f} {x + (dx + 14) * s:.0f},{y - 168 * s:.0f}" fill="#f8fafc" stroke="{INK}" stroke-width="3"/>'
            for dx in (-84, -42, 14, 56)
        )
        lower_teeth = "".join(
            f'<polygon points="{x + dx * s:.0f},{y - 130 * s:.0f} {x + (dx + 24) * s:.0f},{y - 130 * s:.0f} {x + (dx + 12) * s:.0f},{y - 172 * s:.0f}" fill="#f8fafc" stroke="{INK}" stroke-width="3"/>'
            for dx in (-60, -12, 36)
        )
        inner = (
            f'<ellipse cx="{x}" cy="{y + 290 * s:.0f}" rx="{450 * s:.0f}" ry="{60 * s:.0f}" fill="#05070e" fill-opacity="0.55"/>'
            f'<ellipse cx="{x - 300 * s:.0f}" cy="{y + 90 * s:.0f}" rx="{150 * s:.0f}" ry="{240 * s:.0f}" fill="#0b0f1a" stroke="{INK}" stroke-width="6"/>'
            f'<polygon points="{x - 360 * s:.0f},{y - 130 * s:.0f} {x - 330 * s:.0f},{y - 230 * s:.0f} {x - 285 * s:.0f},{y - 140 * s:.0f}" fill="#0b0f1a" stroke="{INK}" stroke-width="5"/>'
            f'<polygon points="{x - 260 * s:.0f},{y - 140 * s:.0f} {x - 225 * s:.0f},{y - 235 * s:.0f} {x - 185 * s:.0f},{y - 135 * s:.0f}" fill="#0b0f1a" stroke="{INK}" stroke-width="5"/>'
            f'<circle cx="{x - 300 * s:.0f}" cy="{y - 170 * s:.0f}" r="{92 * s:.0f}" fill="#0b0f1a" stroke="{INK}" stroke-width="6"/>'
            f'<circle cx="{x - 300 * s:.0f}" cy="{y - 180 * s:.0f}" r="{44 * s:.0f}" fill="#ef4444" fill-opacity="0.18"/>'
            f'<circle cx="{x - 300 * s:.0f}" cy="{y - 180 * s:.0f}" r="{20 * s:.0f}" fill="#ef4444"/>'
            f'<polygon points="{x - 170 * s:.0f},{y + 300 * s:.0f} {x - 195 * s:.0f},{y - 20 * s:.0f} {x - 110 * s:.0f},{y - 210 * s:.0f} {x + 110 * s:.0f},{y - 210 * s:.0f} {x + 195 * s:.0f},{y - 20 * s:.0f} {x + 170 * s:.0f},{y + 300 * s:.0f}" fill="#05070e" stroke="{INK}" stroke-width="7"/>'
            f'<polygon points="{x - 120 * s:.0f},{y - 250 * s:.0f} {x - 190 * s:.0f},{y - 400 * s:.0f} {x - 60 * s:.0f},{y - 300 * s:.0f}" fill="#0b0f1a" stroke="{INK}" stroke-width="5"/>'
            f'<polygon points="{x + 120 * s:.0f},{y - 250 * s:.0f} {x + 190 * s:.0f},{y - 400 * s:.0f} {x + 60 * s:.0f},{y - 300 * s:.0f}" fill="#0b0f1a" stroke="{INK}" stroke-width="5"/>'
            f'<ellipse cx="{x}" cy="{y - 250 * s:.0f}" rx="{135 * s:.0f}" ry="{110 * s:.0f}" fill="#0b0f1a" stroke="{INK}" stroke-width="6"/>'
            f'<ellipse cx="{x - 52 * s:.0f}" cy="{y - 280 * s:.0f}" rx="{30 * s:.0f}" ry="{20 * s:.0f}" fill="#dc2626" stroke="{INK}" stroke-width="4"/>'
            f'<ellipse cx="{x + 52 * s:.0f}" cy="{y - 280 * s:.0f}" rx="{30 * s:.0f}" ry="{20 * s:.0f}" fill="#dc2626" stroke="{INK}" stroke-width="4"/>'
            f'<polygon points="{x - 95 * s:.0f},{y - 215 * s:.0f} {x + 95 * s:.0f},{y - 215 * s:.0f} {x + 55 * s:.0f},{y - 130 * s:.0f} {x - 55 * s:.0f},{y - 130 * s:.0f}" fill="#7f1d1d" stroke="{INK}" stroke-width="5"/>'
            + upper_teeth + lower_teeth
            + f'<ellipse cx="{x + 300 * s:.0f}" cy="{y + 90 * s:.0f}" rx="{145 * s:.0f}" ry="{230 * s:.0f}" fill="#0b0f1a" stroke="{INK}" stroke-width="6"/>'
            + f'<polygon points="{x + 200 * s:.0f},{y - 90 * s:.0f} {x + 230 * s:.0f},{y - 190 * s:.0f} {x + 260 * s:.0f},{y - 90 * s:.0f}" fill="#0b0f1a" stroke="{INK}" stroke-width="5"/>'
            + f'<polygon points="{x + 330 * s:.0f},{y - 100 * s:.0f} {x + 370 * s:.0f},{y - 200 * s:.0f} {x + 400 * s:.0f},{y - 100 * s:.0f}" fill="#0b0f1a" stroke="{INK}" stroke-width="5"/>'
            + f'<circle cx="{x + 300 * s:.0f}" cy="{y - 160 * s:.0f}" r="{88 * s:.0f}" fill="#0b0f1a" stroke="{INK}" stroke-width="6"/>'
            + f'<circle cx="{x + 300 * s:.0f}" cy="{y - 170 * s:.0f}" r="{20 * s:.0f}" fill="#ef4444"/>'
            + f'<polygon points="{x + 265 * s:.0f},{y - 118 * s:.0f} {x + 285 * s:.0f},{y - 118 * s:.0f} {x + 275 * s:.0f},{y - 78 * s:.0f}" fill="#f8fafc" stroke="{INK}" stroke-width="3"/>'
            + f'<polygon points="{x + 315 * s:.0f},{y - 118 * s:.0f} {x + 335 * s:.0f},{y - 118 * s:.0f} {x + 325 * s:.0f},{y - 78 * s:.0f}" fill="#f8fafc" stroke="{INK}" stroke-width="3"/>'
            + f'<polygon points="{x - 430 * s:.0f},{y + 300 * s:.0f} {x - 400 * s:.0f},{y + 220 * s:.0f} {x - 370 * s:.0f},{y + 300 * s:.0f}" fill="#e2e8f0" stroke="{INK}" stroke-width="4"/>'
            + f'<polygon points="{x + 380 * s:.0f},{y + 300 * s:.0f} {x + 410 * s:.0f},{y + 230 * s:.0f} {x + 440 * s:.0f},{y + 300 * s:.0f}" fill="#e2e8f0" stroke="{INK}" stroke-width="4"/>'
        )
        return _hero_group("monster_silhouettes", int(880 * s), inner, _hero_bbox("monster_silhouettes", x, y, s)), int(880 * s)
    if hero_prop == "fire_dragon":
        # QA Round 3: a real dragon, not the generic black monster
        # silhouette. Green scaled body, red bat wings, horned head
        # with fangs, and orange fire breath — each part a different
        # colour so the dragon cannot be mistaken for a monster blob.
        x, y = cx, cy
        wings = (
            f'<polygon points="{x - 40 * s:.0f},{y - 120 * s:.0f} {x - 330 * s:.0f},{y - 420 * s:.0f} {x - 260 * s:.0f},{y - 180 * s:.0f} {x - 430 * s:.0f},{y - 300 * s:.0f} {x - 300 * s:.0f},{y - 60 * s:.0f}" fill="#dc2626" stroke="{INK}" stroke-width="6" stroke-linejoin="round"/>'
            f'<polygon points="{x + 40 * s:.0f},{y - 120 * s:.0f} {x + 330 * s:.0f},{y - 420 * s:.0f} {x + 260 * s:.0f},{y - 180 * s:.0f} {x + 430 * s:.0f},{y - 300 * s:.0f} {x + 300 * s:.0f},{y - 60 * s:.0f}" fill="#dc2626" stroke="{INK}" stroke-width="6" stroke-linejoin="round"/>'
            f'<polyline points="{x - 40 * s:.0f},{y - 120 * s:.0f} {x - 260 * s:.0f},{y - 180 * s:.0f}" fill="none" stroke="{INK}" stroke-width="5"/>'
            f'<polyline points="{x + 40 * s:.0f},{y - 120 * s:.0f} {x + 260 * s:.0f},{y - 180 * s:.0f}" fill="none" stroke="{INK}" stroke-width="5"/>'
        )
        tail = (
            f'<path d="M{x - 90 * s:.0f},{y + 240 * s:.0f} Q{x - 260 * s:.0f},{y + 300 * s:.0f} {x - 330 * s:.0f},{y + 180 * s:.0f}" fill="none" stroke="#166534" stroke-width="{34 * s:.0f}" stroke-linecap="round"/>'
            f'<polygon points="{x - 330 * s:.0f},{y + 180 * s:.0f} {x - 390 * s:.0f},{y + 140 * s:.0f} {x - 360 * s:.0f},{y + 210 * s:.0f}" fill="#dc2626" stroke="{INK}" stroke-width="5"/>'
        )
        fire = (
            f'<path d="M{x + 165 * s:.0f},{y - 190 * s:.0f} L{x + 430 * s:.0f},{y - 260 * s:.0f} L{x + 430 * s:.0f},{y - 120 * s:.0f} Z" fill="#f97316" stroke="{INK}" stroke-width="5" stroke-linejoin="round"/>'
            f'<path d="M{x + 165 * s:.0f},{y - 185 * s:.0f} L{x + 370 * s:.0f},{y - 225 * s:.0f} L{x + 370 * s:.0f},{y - 155 * s:.0f} Z" fill="#fbbf24"/>'
            f'<path d="M{x + 165 * s:.0f},{y - 180 * s:.0f} L{x + 290 * s:.0f},{y - 200 * s:.0f} L{x + 290 * s:.0f},{y - 160 * s:.0f} Z" fill="#fef08a"/>'
        )
        inner = (
            f'<ellipse cx="{x}" cy="{y + 320 * s:.0f}" rx="{430 * s:.0f}" ry="{52 * s:.0f}" fill="#05070e" fill-opacity="0.55"/>'
            + wings + tail
            + f'<path d="M{x - 110 * s:.0f},{y + 300 * s:.0f} L{x - 90 * s:.0f},{y - 40 * s:.0f} Q{x},{y - 140 * s:.0f} {x + 90 * s:.0f},{y - 40 * s:.0f} L{x + 110 * s:.0f},{y + 300 * s:.0f} Z" fill="#166534" stroke="{INK}" stroke-width="7" stroke-linejoin="round"/>'
            f'<path d="M{x - 55 * s:.0f},{y + 280 * s:.0f} L{x - 45 * s:.0f},{y - 20 * s:.0f} Q{x},{y - 80 * s:.0f} {x + 45 * s:.0f},{y - 20 * s:.0f} L{x + 55 * s:.0f},{y + 280 * s:.0f} Z" fill="#fde68a" stroke="{INK}" stroke-width="4"/>'
            + "".join(
                f'<path d="M{x - 70 * s:.0f},{yy:.0f} Q{x},{yy - 16 * s:.0f} {x + 70 * s:.0f},{yy:.0f}" fill="none" stroke="#14532d" stroke-width="5"/>'
                for yy in (y - 20 * s, y + 60 * s, y + 140 * s, y + 220 * s)
            )
            + f'<polygon points="{x - 30 * s:.0f},{y - 120 * s:.0f} {x - 110 * s:.0f},{y - 210 * s:.0f} {x - 20 * s:.0f},{y - 160 * s:.0f}" fill="#166534" stroke="{INK}" stroke-width="6" stroke-linejoin="round"/>'
            f'<polygon points="{x + 30 * s:.0f},{y - 120 * s:.0f} {x + 110 * s:.0f},{y - 210 * s:.0f} {x + 20 * s:.0f},{y - 160 * s:.0f}" fill="#166534" stroke="{INK}" stroke-width="6" stroke-linejoin="round"/>'
            f'<polygon points="{x - 55 * s:.0f},{y - 150 * s:.0f} {x + 55 * s:.0f},{y - 150 * s:.0f} {x + 75 * s:.0f},{y - 250 * s:.0f} {x - 45 * s:.0f},{y - 250 * s:.0f}" fill="#166534" stroke="{INK}" stroke-width="6" stroke-linejoin="round"/>'
            f'<path d="M{x - 60 * s:.0f},{y - 190 * s:.0f} Q{x},{y - 260 * s:.0f} {x + 165 * s:.0f},{y - 200 * s:.0f} L{x + 165 * s:.0f},{y - 130 * s:.0f} Q{x},{y - 170 * s:.0f} {x - 60 * s:.0f},{y - 130 * s:.0f} Z" fill="#166534" stroke="{INK}" stroke-width="6" stroke-linejoin="round"/>'
            f'<polygon points="{x + 60 * s:.0f},{y - 235 * s:.0f} {x + 90 * s:.0f},{y - 300 * s:.0f} {x + 105 * s:.0f},{y - 230 * s:.0f}" fill="#fde68a" stroke="{INK}" stroke-width="4"/>'
            f'<polygon points="{x - 60 * s:.0f},{y - 235 * s:.0f} {x - 90 * s:.0f},{y - 300 * s:.0f} {x - 105 * s:.0f},{y - 230 * s:.0f}" fill="#fde68a" stroke="{INK}" stroke-width="4"/>'
            f'<ellipse cx="{x + 45 * s:.0f}" cy="{y - 190 * s:.0f}" rx="{22 * s:.0f}" ry="{16 * s:.0f}" fill="#fbbf24" stroke="{INK}" stroke-width="4"/>'
            f'<circle cx="{x + 45 * s:.0f}" cy="{y - 190 * s:.0f}" r="{9 * s:.0f}" fill="#05070e"/>'
            f'<polygon points="{x + 140 * s:.0f},{y - 155 * s:.0f} {x + 168 * s:.0f},{y - 150 * s:.0f} {x + 145 * s:.0f},{y - 128 * s:.0f}" fill="#f8fafc" stroke="{INK}" stroke-width="3"/>'
            f'<polygon points="{x + 140 * s:.0f},{y - 138 * s:.0f} {x + 163 * s:.0f},{y - 132 * s:.0f} {x + 145 * s:.0f},{y - 112 * s:.0f}" fill="#f8fafc" stroke="{INK}" stroke-width="3"/>'
            + fire
            + f'<polygon points="{x - 110 * s:.0f},{y + 300 * s:.0f} {x - 140 * s:.0f},{y + 380 * s:.0f} {x - 90 * s:.0f},{y + 380 * s:.0f} {x - 60 * s:.0f},{y + 300 * s:.0f}" fill="#166534" stroke="{INK}" stroke-width="6"/>'
            f'<polygon points="{x + 110 * s:.0f},{y + 300 * s:.0f} {x + 140 * s:.0f},{y + 380 * s:.0f} {x + 90 * s:.0f},{y + 380 * s:.0f} {x + 60 * s:.0f},{y + 300 * s:.0f}" fill="#166534" stroke="{INK}" stroke-width="6"/>'
            f'<polyline points="{x - 130 * s:.0f},{y + 380 * s:.0f} {x - 110 * s:.0f},{y + 400 * s:.0f} {x - 90 * s:.0f},{y + 380 * s:.0f}" fill="none" stroke="#fde68a" stroke-width="6" stroke-linecap="round"/>'
            f'<polyline points="{x + 130 * s:.0f},{y + 380 * s:.0f} {x + 110 * s:.0f},{y + 400 * s:.0f} {x + 90 * s:.0f},{y + 380 * s:.0f}" fill="none" stroke="#fde68a" stroke-width="6" stroke-linecap="round"/>'
        )
        return _hero_group("fire_dragon", int(900 * s), inner, _hero_bbox("fire_dragon", x, y, s)), int(900 * s)
    if hero_prop == "time_crystal":
        # QA Round 3: a faceted glowing time crystal on a stone
        # pedestal, ringed by a clock-tick halo so it reads as TIME,
        # not a generic gem. Emerald facets + bright core + sparkles.
        x, y = cx, cy
        ticks = "".join(
            f'<line x1="{x + 300 * s * math.cos(a):.0f}" y1="{y - 40 * s + 300 * s * math.sin(a):.0f}" x2="{x + 340 * s * math.cos(a):.0f}" y2="{y - 40 * s + 340 * s * math.sin(a):.0f}" stroke="#a7f3d0" stroke-width="{7 * s:.0f}" stroke-linecap="round"/>'
            for a in (0, math.pi / 2, math.pi, 3 * math.pi / 2)
        )
        inner = (
            f'<ellipse cx="{x}" cy="{y + 300 * s:.0f}" rx="{360 * s:.0f}" ry="{48 * s:.0f}" fill="#05070e" fill-opacity="0.45"/>'
            f'<circle cx="{x}" cy="{y - 40 * s:.0f}" r="{300 * s:.0f}" fill="#34d399" fill-opacity="0.18"/>'
            + ticks
            + f'<polygon points="{x - 240 * s:.0f},{y + 300 * s:.0f} {x + 240 * s:.0f},{y + 300 * s:.0f} {x + 180 * s:.0f},{y + 180 * s:.0f} {x - 180 * s:.0f},{y + 180 * s:.0f}" fill="#475569" stroke="{INK}" stroke-width="7"/>'
            f'<polygon points="{x - 200 * s:.0f},{y + 180 * s:.0f} {x + 200 * s:.0f},{y + 180 * s:.0f} {x + 150 * s:.0f},{y + 90 * s:.0f} {x - 150 * s:.0f},{y + 90 * s:.0f}" fill="#64748b" stroke="{INK}" stroke-width="6"/>'
            f'<polygon points="{x},{y - 420 * s:.0f} {x + 150 * s:.0f},{y - 140 * s:.0f} {x + 90 * s:.0f},{y + 90 * s:.0f} {x - 90 * s:.0f},{y + 90 * s:.0f} {x - 150 * s:.0f},{y - 140 * s:.0f}" fill="#34d399" stroke="{INK}" stroke-width="7" stroke-linejoin="round"/>'
            f'<polygon points="{x},{y - 420 * s:.0f} {x + 60 * s:.0f},{y - 140 * s:.0f} {x},{y + 90 * s:.0f} {x - 60 * s:.0f},{y - 140 * s:.0f}" fill="#6ee7b7" stroke="{INK}" stroke-width="4" stroke-linejoin="round"/>'
            f'<polygon points="{x},{y - 420 * s:.0f} {x + 150 * s:.0f},{y - 140 * s:.0f} {x + 90 * s:.0f},{y + 90 * s:.0f} {x},{y - 140 * s:.0f}" fill="#059669" stroke="{INK}" stroke-width="4" stroke-linejoin="round"/>'
            f'<ellipse cx="{x}" cy="{y - 140 * s:.0f}" rx="{52 * s:.0f}" ry="{70 * s:.0f}" fill="#ecfdf5" fill-opacity="0.9"/>'
            f'<circle cx="{x}" cy="{y - 140 * s:.0f}" r="{30 * s:.0f}" fill="#ffffff"/>'
            + "".join(
                f'<polygon points="{px},{py - 26 * s:.0f} {px + 8 * s:.0f},{py - 8 * s:.0f} {px + 26 * s:.0f},{py:.0f} {px + 8 * s:.0f},{py + 8 * s:.0f} {px},{py + 26 * s:.0f} {px - 8 * s:.0f},{py + 8 * s:.0f} {px - 26 * s:.0f},{py:.0f} {px - 8 * s:.0f},{py - 8 * s:.0f}" fill="#a7f3d0"/>'
                for px, py in ((x - 210 * s, y - 220 * s), (x + 210 * s, y - 260 * s), (x + 180 * s, y + 20 * s))
            )
        )
        return _hero_group("time_crystal", int(680 * s), inner, _hero_bbox("time_crystal", x, y, s)), int(680 * s)
    if hero_prop == "whale":
        # Fidelity Round 2: giant whale — long body, tail fluke, fin,
        # eye, spout + bubbles. Reads as WHALE, not a fish or a ship.
        x, y = cx, cy
        inner = (
            f'<ellipse cx="{x}" cy="{y + 320 * s:.0f}" rx="{420 * s:.0f}" ry="{40 * s:.0f}" fill="#05070e" fill-opacity="0.30"/>'
            f'<path d="M{x - 400 * s:.0f},{y} Q{x - 380 * s:.0f},{y - 150 * s:.0f} {x - 120 * s:.0f},{y - 170 * s:.0f} L{x + 220 * s:.0f},{y - 120 * s:.0f} Q{x + 400 * s:.0f},{y - 80 * s:.0f} {x + 380 * s:.0f},{y + 40 * s:.0f} Q{x + 200 * s:.0f},{y + 170 * s:.0f} {x - 120 * s:.0f},{y + 150 * s:.0f} Q{x - 360 * s:.0f},{y + 120 * s:.0f} {x - 400 * s:.0f},{y} Z" fill="#1d4ed8" stroke="{INK}" stroke-width="7" stroke-linejoin="round"/>'
            f'<path d="M{x - 360 * s:.0f},{y + 60 * s:.0f} Q{x},{y + 180 * s:.0f} {x + 330 * s:.0f},{y + 30 * s:.0f} Q{x + 180 * s:.0f},{y + 130 * s:.0f} {x - 120 * s:.0f},{y + 120 * s:.0f} Z" fill="#93c5fd" fill-opacity="0.55"/>'
            f'<path d="M{x + 330 * s:.0f},{y - 60 * s:.0f} L{x + 470 * s:.0f},{y - 190 * s:.0f} Q{x + 430 * s:.0f},{y - 60 * s:.0f} {x + 470 * s:.0f},{y + 20 * s:.0f} Q{x + 380 * s:.0f},{y - 20 * s:.0f} {x + 330 * s:.0f},{y - 60 * s:.0f} Z" fill="#1e40af" stroke="{INK}" stroke-width="6" stroke-linejoin="round"/>'
            f'<path d="M{x - 60 * s:.0f},{y + 110 * s:.0f} Q{x + 40 * s:.0f},{y + 240 * s:.0f} {x + 140 * s:.0f},{y + 190 * s:.0f} Q{x + 80 * s:.0f},{y + 120 * s:.0f} {x - 60 * s:.0f},{y + 110 * s:.0f} Z" fill="#1e40af" stroke="{INK}" stroke-width="5" stroke-linejoin="round"/>'
            f'<ellipse cx="{x - 280 * s:.0f}" cy="{y - 30 * s:.0f}" rx="{34 * s:.0f}" ry="{40 * s:.0f}" fill="#05070e"/>'
            f'<circle cx="{x - 292 * s:.0f}" cy="{y - 44 * s:.0f}" r="{11 * s:.0f}" fill="#ffffff"/>'
            f'<path d="M{x - 380 * s:.0f},{y + 40 * s:.0f} Q{x - 300 * s:.0f},{y + 90 * s:.0f} {x - 210 * s:.0f},{y + 55 * s:.0f}" fill="none" stroke="{INK}" stroke-width="5" stroke-linecap="round"/>'
            f'<path d="M{x - 300 * s:.0f},{y - 150 * s:.0f} L{x - 330 * s:.0f},{y - 260 * s:.0f} M{x - 260 * s:.0f},{y - 155 * s:.0f} L{x - 250 * s:.0f},{y - 270 * s:.0f} M{x - 220 * s:.0f},{y - 150 * s:.0f} L{x - 180 * s:.0f},{y - 250 * s:.0f}" fill="none" stroke="#bae6fd" stroke-width="9" stroke-linecap="round"/>'
            + "".join(
                f'<circle cx="{x + dx * s:.0f}" cy="{y + dy * s:.0f}" r="{r * s:.0f}" fill="#e0f2fe" fill-opacity="0.8" stroke="#7dd3fc" stroke-width="3"/>'
                for dx, dy, r in ((-310, -300, 22), (-250, -320, 16), (-190, -290, 13), (330, -230, 16), (390, -270, 12))
            )
        )
        return _hero_group("whale", int(900 * s), inner, _hero_bbox("whale", x, y, s)), int(900 * s)
    if hero_prop == "lava_golem":
        # Fidelity Round 2: lava golem — stacked rock blocks, molten
        # cracks, glowing core and eyes. Reads as a GOLEM, not a rock.
        x, y = cx, cy
        inner = (
            f'<ellipse cx="{x}" cy="{y + 330 * s:.0f}" rx="{360 * s:.0f}" ry="{42 * s:.0f}" fill="#05070e" fill-opacity="0.35"/>'
            f'<polygon points="{x - 260 * s:.0f},{y + 300 * s:.0f} {x - 300 * s:.0f},{y - 40 * s:.0f} {x - 180 * s:.0f},{y - 120 * s:.0f} {x - 140 * s:.0f},{y + 300 * s:.0f}" fill="#44403c" stroke="{INK}" stroke-width="7" stroke-linejoin="round"/>'
            f'<polygon points="{x + 260 * s:.0f},{y + 300 * s:.0f} {x + 300 * s:.0f},{y - 40 * s:.0f} {x + 180 * s:.0f},{y - 120 * s:.0f} {x + 140 * s:.0f},{y + 300 * s:.0f}" fill="#44403c" stroke="{INK}" stroke-width="7" stroke-linejoin="round"/>'
            f'<polygon points="{x - 210 * s:.0f},{y + 120 * s:.0f} {x - 230 * s:.0f},{y - 160 * s:.0f} {x + 230 * s:.0f},{y - 160 * s:.0f} {x + 210 * s:.0f},{y + 120 * s:.0f} {x + 120 * s:.0f},{y + 300 * s:.0f} {x - 120 * s:.0f},{y + 300 * s:.0f} Z" fill="#57534e" stroke="{INK}" stroke-width="7" stroke-linejoin="round"/>'
            f'<polygon points="{x - 120 * s:.0f},{y - 40 * s:.0f} {x},{y + 60 * s:.0f} {x + 120 * s:.0f},{y - 40 * s:.0f} {x},{y - 140 * s:.0f}" fill="#f97316" stroke="#fde68a" stroke-width="5" stroke-linejoin="round"/>'
            f'<polygon points="{x - 60 * s:.0f},{y - 40 * s:.0f} {x},{y + 10 * s:.0f} {x + 60 * s:.0f},{y - 40 * s:.0f} {x},{y - 90 * s:.0f}" fill="#fde047"/>'
            f'<polyline points="{x - 200 * s:.0f},{y - 120 * s:.0f} {x - 150 * s:.0f},{y - 60 * s:.0f} {x - 190 * s:.0f},{y + 10 * s:.0f}" fill="none" stroke="#f97316" stroke-width="8" stroke-linecap="round"/>'
            f'<polyline points="{x + 200 * s:.0f},{y - 120 * s:.0f} {x + 150 * s:.0f},{y - 50 * s:.0f} {x + 195 * s:.0f},{y + 20 * s:.0f}" fill="none" stroke="#f97316" stroke-width="8" stroke-linecap="round"/>'
            f'<polyline points="{x - 90 * s:.0f},{y + 180 * s:.0f} {x - 40 * s:.0f},{y + 230 * s:.0f} {x - 80 * s:.0f},{y + 280 * s:.0f}" fill="none" stroke="#f97316" stroke-width="7" stroke-linecap="round"/>'
            f'<polygon points="{x - 130 * s:.0f},{y - 160 * s:.0f} {x + 130 * s:.0f},{y - 160 * s:.0f} {x + 110 * s:.0f},{y - 300 * s:.0f} {x - 110 * s:.0f},{y - 300 * s:.0f} Z" fill="#44403c" stroke="{INK}" stroke-width="7" stroke-linejoin="round"/>'
            f'<polygon points="{x - 110 * s:.0f},{y - 300 * s:.0f} {x + 110 * s:.0f},{y - 300 * s:.0f} {x + 60 * s:.0f},{y - 370 * s:.0f} {x - 60 * s:.0f},{y - 370 * s:.0f} Z" fill="#57534e" stroke="{INK}" stroke-width="6" stroke-linejoin="round"/>'
            f'<ellipse cx="{x - 55 * s:.0f}" cy="{y - 230 * s:.0f}" rx="{30 * s:.0f}" ry="{20 * s:.0f}" fill="#fde047" stroke="{INK}" stroke-width="4"/>'
            f'<ellipse cx="{x + 55 * s:.0f}" cy="{y - 230 * s:.0f}" rx="{30 * s:.0f}" ry="{20 * s:.0f}" fill="#fde047" stroke="{INK}" stroke-width="4"/>'
            f'<polyline points="{x - 40 * s:.0f},{y - 180 * s:.0f} {x},{y - 165 * s:.0f} {x + 40 * s:.0f},{y - 180 * s:.0f}" fill="none" stroke="#f97316" stroke-width="7" stroke-linecap="round"/>'
            f'<polygon points="{x - 300 * s:.0f},{y - 190 * s:.0f} {x - 210 * s:.0f},{y - 240 * s:.0f} {x - 250 * s:.0f},{y - 130 * s:.0f}" fill="#78716c" stroke="{INK}" stroke-width="5" stroke-linejoin="round"/>'
            f'<polygon points="{x + 300 * s:.0f},{y - 190 * s:.0f} {x + 210 * s:.0f},{y - 240 * s:.0f} {x + 250 * s:.0f},{y - 130 * s:.0f}" fill="#78716c" stroke="{INK}" stroke-width="5" stroke-linejoin="round"/>'
        )
        return _hero_group("lava_golem", int(760 * s), inner, _hero_bbox("lava_golem", x, y, s)), int(760 * s)
    if hero_prop == "airship":
        # Fidelity Round 2: steam airship — envelope, gondola, fins,
        # propellers, portholes. Balloon + gondola = AIRSHIP, not a plane.
        x, y = cx, cy
        inner = (
            f'<ellipse cx="{x}" cy="{y - 120 * s:.0f}" rx="{420 * s:.0f}" ry="{180 * s:.0f}" fill="#b45309" stroke="{INK}" stroke-width="7"/>'
            f'<ellipse cx="{x}" cy="{y - 150 * s:.0f}" rx="{400 * s:.0f}" ry="{150 * s:.0f}" fill="#d97706" fill-opacity="0.55"/>'
            f'<path d="M{x - 420 * s:.0f},{y - 120 * s:.0f} Q{x},{y - 320 * s:.0f} {x + 420 * s:.0f},{y - 120 * s:.0f}" fill="none" stroke="#92400e" stroke-width="6"/>'
            + "".join(
                f'<line x1="{x + dx * s:.0f}" y1="{y - 285 * s:.0f}" x2="{x + dx * s:.0f}" y2="{y + 45 * s:.0f}" stroke="#92400e" stroke-width="5"/>'
                for dx in (-210, 0, 210)
            )
            + "".join(
                f'<circle cx="{x + dx * s:.0f}" cy="{y - 120 * s:.0f}" r="{26 * s:.0f}" fill="#fef3c7" stroke="{INK}" stroke-width="4"/>'
                for dx in (-280, -140, 140, 280)
            )
            + f'<polygon points="{x + 380 * s:.0f},{y - 200 * s:.0f} {x + 470 * s:.0f},{y - 260 * s:.0f} {x + 460 * s:.0f},{y - 120 * s:.0f} {x + 380 * s:.0f},{y - 90 * s:.0f}" fill="#78350f" stroke="{INK}" stroke-width="5" stroke-linejoin="round"/>'
            f'<polygon points="{x + 380 * s:.0f},{y - 40 * s:.0f} {x + 470 * s:.0f},{y + 20 * s:.0f} {x + 460 * s:.0f},{y + 60 * s:.0f} {x + 380 * s:.0f},{y + 50 * s:.0f}" fill="#78350f" stroke="{INK}" stroke-width="5" stroke-linejoin="round"/>'
            f'<line x1="{x - 90 * s:.0f}" y1="{y + 55 * s:.0f}" x2="{x - 90 * s:.0f}" y2="{y + 170 * s:.0f}" stroke="{INK}" stroke-width="6"/>'
            f'<line x1="{x + 90 * s:.0f}" y1="{y + 55 * s:.0f}" x2="{x + 90 * s:.0f}" y2="{y + 170 * s:.0f}" stroke="{INK}" stroke-width="6"/>'
            f'<polygon points="{x - 170 * s:.0f},{y + 170 * s:.0f} {x + 170 * s:.0f},{y + 170 * s:.0f} {x + 130 * s:.0f},{y + 290 * s:.0f} {x - 130 * s:.0f},{y + 290 * s:.0f} Z" fill="#78350f" stroke="{INK}" stroke-width="6" stroke-linejoin="round"/>'
            f'<rect x="{x - 150 * s:.0f}" y="{y + 190 * s:.0f}" width="{300 * s:.0f}" height="{60 * s:.0f}" fill="#92400e" stroke="{INK}" stroke-width="4"/>'
            + "".join(
                f'<circle cx="{x + dx * s:.0f}" cy="{y + 220 * s:.0f}" r="{20 * s:.0f}" fill="#fef3c7" stroke="{INK}" stroke-width="4"/>'
                for dx in (-100, 0, 100)
            )
            + f'<circle cx="{x - 210 * s:.0f}" cy="{y + 230 * s:.0f}" r="{34 * s:.0f}" fill="none" stroke="{INK}" stroke-width="5"/>'
            f'<line x1="{x - 210 * s:.0f}" y1="{y + 190 * s:.0f}" x2="{x - 210 * s:.0f}" y2="{y + 270 * s:.0f}" stroke="{INK}" stroke-width="6" stroke-linecap="round"/>'
            f'<line x1="{x - 250 * s:.0f}" y1="{y + 230 * s:.0f}" x2="{x - 170 * s:.0f}" y2="{y + 230 * s:.0f}" stroke="{INK}" stroke-width="6" stroke-linecap="round"/>'
            f'<circle cx="{x + 210 * s:.0f}" cy="{y + 230 * s:.0f}" r="{34 * s:.0f}" fill="none" stroke="{INK}" stroke-width="5"/>'
            f'<line x1="{x + 210 * s:.0f}" y1="{y + 190 * s:.0f}" x2="{x + 210 * s:.0f}" y2="{y + 270 * s:.0f}" stroke="{INK}" stroke-width="6" stroke-linecap="round"/>'
            f'<line x1="{x + 170 * s:.0f}" y1="{y + 230 * s:.0f}" x2="{x + 250 * s:.0f}" y2="{y + 230 * s:.0f}" stroke="{INK}" stroke-width="6" stroke-linecap="round"/>'
            f'<circle cx="{x + 230 * s:.0f}" cy="{y + 330 * s:.0f}" r="{22 * s:.0f}" fill="#e7e5e4" fill-opacity="0.7"/>'
            f'<circle cx="{x + 270 * s:.0f}" cy="{y + 360 * s:.0f}" r="{15 * s:.0f}" fill="#e7e5e4" fill-opacity="0.6"/>'
        )
        return _hero_group("airship", int(900 * s), inner, _hero_bbox("airship", x, y, s)), int(900 * s)
    if hero_prop == "clockwork_robot":
        # Fidelity Round 2: clockwork robot — brass body, gear chest,
        # rivets, glowing eyes, antenna. Brass + gears = CLOCKWORK ROBOT.
        x, y = cx, cy
        gear = "".join(
            f'<rect x="{x + 95 * s * math.cos(a) - 14 * s:.0f}" y="{y - 20 * s + 95 * s * math.sin(a) - 14 * s:.0f}" width="{28 * s:.0f}" height="{28 * s:.0f}" fill="#d97706" stroke="{INK}" stroke-width="3" transform="rotate({math.degrees(a):.0f} {x + 95 * s * math.cos(a):.0f} {y - 20 * s + 95 * s * math.sin(a):.0f})"/>'
            for a in (0, math.pi / 4, math.pi / 2, 3 * math.pi / 4, math.pi, 5 * math.pi / 4, 3 * math.pi / 2, 7 * math.pi / 4)
        )
        inner = (
            f'<ellipse cx="{x}" cy="{y + 320 * s:.0f}" rx="{300 * s:.0f}" ry="{36 * s:.0f}" fill="#05070e" fill-opacity="0.30"/>'
            f'<line x1="{x}" y1="{y - 340 * s:.0f}" x2="{x}" y2="{y - 260 * s:.0f}" stroke="{INK}" stroke-width="6"/>'
            f'<circle cx="{x}" cy="{y - 360 * s:.0f}" r="{26 * s:.0f}" fill="#f59e0b" stroke="{INK}" stroke-width="5"/>'
            f'<rect x="{x - 130 * s:.0f}" y="{y - 260 * s:.0f}" width="{260 * s:.0f}" height="{180 * s:.0f}" rx="{28 * s:.0f}" fill="#b45309" stroke="{INK}" stroke-width="7"/>'
            f'<rect x="{x - 100 * s:.0f}" y="{y - 230 * s:.0f}" width="{200 * s:.0f}" height="{120 * s:.0f}" rx="{18 * s:.0f}" fill="#92400e" stroke="{INK}" stroke-width="4"/>'
            f'<ellipse cx="{x - 55 * s:.0f}" cy="{y - 170 * s:.0f}" rx="{28 * s:.0f}" ry="{20 * s:.0f}" fill="#fde047" stroke="{INK}" stroke-width="4"/>'
            f'<ellipse cx="{x + 55 * s:.0f}" cy="{y - 170 * s:.0f}" rx="{28 * s:.0f}" ry="{20 * s:.0f}" fill="#fde047" stroke="{INK}" stroke-width="4"/>'
            f'<polyline points="{x - 40 * s:.0f},{y - 120 * s:.0f} {x},{y - 105 * s:.0f} {x + 40 * s:.0f},{y - 120 * s:.0f}" fill="none" stroke="{INK}" stroke-width="5" stroke-linecap="round"/>'
            + gear
            + f'<circle cx="{x}" cy="{y - 20 * s:.0f}" r="{72 * s:.0f}" fill="#f59e0b" stroke="{INK}" stroke-width="6"/>'
            f'<circle cx="{x}" cy="{y - 20 * s:.0f}" r="{44 * s:.0f}" fill="#fde68a" stroke="{INK}" stroke-width="4"/>'
            f'<line x1="{x}" y1="{y - 20 * s:.0f}" x2="{x}" y2="{y - 52 * s:.0f}" stroke="{INK}" stroke-width="5" stroke-linecap="round"/>'
            f'<line x1="{x}" y1="{y - 20 * s:.0f}" x2="{x + 26 * s:.0f}" y2="{y - 6 * s:.0f}" stroke="{INK}" stroke-width="5" stroke-linecap="round"/>'
            f'<rect x="{x - 170 * s:.0f}" y="{y - 60 * s:.0f}" width="{340 * s:.0f}" height="{230 * s:.0f}" rx="{24 * s:.0f}" fill="#b45309" stroke="{INK}" stroke-width="7"/>'
            f'<rect x="{x - 140 * s:.0f}" y="{y - 30 * s:.0f}" width="{280 * s:.0f}" height="{90 * s:.0f}" rx="{14 * s:.0f}" fill="#78350f" stroke="{INK}" stroke-width="4"/>'
            + "".join(
                f'<circle cx="{x + dx * s:.0f}" cy="{y - 45 * s:.0f}" r="{9 * s:.0f}" fill="#fde68a" stroke="{INK}" stroke-width="3"/>'
                f'<circle cx="{x + dx * s:.0f}" cy="{y + 155 * s:.0f}" r="{9 * s:.0f}" fill="#fde68a" stroke="{INK}" stroke-width="3"/>'
                for dx in (-150, -50, 50, 150)
            )
            + f'<rect x="{x - 250 * s:.0f}" y="{y - 40 * s:.0f}" width="{70 * s:.0f}" height="{180 * s:.0f}" rx="{20 * s:.0f}" fill="#92400e" stroke="{INK}" stroke-width="6"/>'
            f'<rect x="{x + 180 * s:.0f}" y="{y - 40 * s:.0f}" width="{70 * s:.0f}" height="{180 * s:.0f}" rx="{20 * s:.0f}" fill="#92400e" stroke="{INK}" stroke-width="6"/>'
            f'<circle cx="{x - 215 * s:.0f}" cy="{y + 160 * s:.0f}" r="{34 * s:.0f}" fill="#d97706" stroke="{INK}" stroke-width="5"/>'
            f'<circle cx="{x + 215 * s:.0f}" cy="{y + 160 * s:.0f}" r="{34 * s:.0f}" fill="#d97706" stroke="{INK}" stroke-width="5"/>'
            f'<rect x="{x - 120 * s:.0f}" y="{y + 170 * s:.0f}" width="{90 * s:.0f}" height="{130 * s:.0f}" rx="{16 * s:.0f}" fill="#92400e" stroke="{INK}" stroke-width="6"/>'
            f'<rect x="{x + 30 * s:.0f}" y="{y + 170 * s:.0f}" width="{90 * s:.0f}" height="{130 * s:.0f}" rx="{16 * s:.0f}" fill="#92400e" stroke="{INK}" stroke-width="6"/>'
        )
        return _hero_group("clockwork_robot", int(640 * s), inner, _hero_bbox("clockwork_robot", x, y, s)), int(640 * s)
    if hero_prop == "pearl":
        # Fidelity Round 2: giant glowing pearl in an open clam shell.
        x, y = cx, cy
        inner = (
            f'<ellipse cx="{x}" cy="{y + 300 * s:.0f}" rx="{380 * s:.0f}" ry="{46 * s:.0f}" fill="#05070e" fill-opacity="0.35"/>'
            f'<circle cx="{x}" cy="{y - 60 * s:.0f}" r="{290 * s:.0f}" fill="#fef9c3" fill-opacity="0.20"/>'
            f'<path d="M{x - 340 * s:.0f},{y + 240 * s:.0f} Q{x},{y + 60 * s:.0f} {x + 340 * s:.0f},{y + 240 * s:.0f} Q{x + 300 * s:.0f},{y + 330 * s:.0f} {x},{y + 330 * s:.0f} Q{x - 300 * s:.0f},{y + 330 * s:.0f} {x - 340 * s:.0f},{y + 240 * s:.0f} Z" fill="#7c3aed" stroke="{INK}" stroke-width="7" stroke-linejoin="round"/>'
            f'<path d="M{x - 340 * s:.0f},{y + 240 * s:.0f} Q{x},{y + 120 * s:.0f} {x + 340 * s:.0f},{y + 240 * s:.0f}" fill="none" stroke="#c4b5fd" stroke-width="6"/>'
            f'<circle cx="{x}" cy="{y - 60 * s:.0f}" r="{210 * s:.0f}" fill="#f8fafc" stroke="{INK}" stroke-width="6"/>'
            f'<ellipse cx="{x - 70 * s:.0f}" cy="{y - 130 * s:.0f}" rx="{70 * s:.0f}" ry="{46 * s:.0f}" fill="#ffffff"/>'
            f'<path d="M{x - 170 * s:.0f},{y + 60 * s:.0f} Q{x - 60 * s:.0f},{y + 150 * s:.0f} {x + 120 * s:.0f},{y + 40 * s:.0f}" fill="none" stroke="#e0e7ff" stroke-width="14" stroke-linecap="round"/>'
            f'<path d="M{x + 120 * s:.0f},{y - 190 * s:.0f} Q{x + 170 * s:.0f},{y - 120 * s:.0f} {x + 90 * s:.0f},{y - 60 * s:.0f}" fill="none" stroke="#c4b5fd" stroke-width="10" stroke-linecap="round"/>'
            + "".join(
                f'<polygon points="{px},{py - 24 * s:.0f} {px + 7 * s:.0f},{py - 7 * s:.0f} {px + 24 * s:.0f},{py:.0f} {px + 7 * s:.0f},{py + 7 * s:.0f} {px},{py + 24 * s:.0f} {px - 7 * s:.0f},{py + 7 * s:.0f} {px - 24 * s:.0f},{py:.0f} {px - 7 * s:.0f},{py - 7 * s:.0f}" fill="#fef9c3"/>'
                for px, py in ((x - 260 * s, y - 220 * s), (x + 260 * s, y - 180 * s), (x + 210 * s, y + 120 * s))
            )
        )
        return _hero_group("pearl", int(640 * s), inner, _hero_bbox("pearl", x, y, s)), int(640 * s)
    if hero_prop == "dino_egg":
        # Fidelity Round 2: one giant speckled dinosaur egg on a straw nest.
        x, y = cx, cy
        inner = (
            f'<ellipse cx="{x}" cy="{y + 300 * s:.0f}" rx="{330 * s:.0f}" ry="{44 * s:.0f}" fill="#05070e" fill-opacity="0.35"/>'
            f'<path d="M{x - 300 * s:.0f},{y + 230 * s:.0f} Q{x},{y + 330 * s:.0f} {x + 300 * s:.0f},{y + 230 * s:.0f}" fill="none" stroke="#a16207" stroke-width="16" stroke-linecap="round"/>'
            f'<path d="M{x - 260 * s:.0f},{y + 250 * s:.0f} Q{x},{y + 340 * s:.0f} {x + 260 * s:.0f},{y + 250 * s:.0f}" fill="none" stroke="#ca8a04" stroke-width="12" stroke-linecap="round"/>'
            f'<ellipse cx="{x}" cy="{y - 40 * s:.0f}" rx="{180 * s:.0f}" ry="{260 * s:.0f}" fill="#fef3c7" stroke="{INK}" stroke-width="7"/>'
            f'<ellipse cx="{x - 50 * s:.0f}" cy="{y - 130 * s:.0f}" rx="{46 * s:.0f}" ry="{80 * s:.0f}" fill="#ffffff" fill-opacity="0.85"/>'
            f'<polyline points="{x - 90 * s:.0f},{y - 240 * s:.0f} {x - 50 * s:.0f},{y - 170 * s:.0f} {x - 110 * s:.0f},{y - 100 * s:.0f}" fill="none" stroke="{INK}" stroke-width="5" stroke-linecap="round"/>'
            f'<polyline points="{x + 80 * s:.0f},{y - 200 * s:.0f} {x + 40 * s:.0f},{y - 130 * s:.0f} {x + 100 * s:.0f},{y - 60 * s:.0f}" fill="none" stroke="{INK}" stroke-width="5" stroke-linecap="round"/>'
            + "".join(
                f'<ellipse cx="{x + dx * s:.0f}" cy="{y + dy * s:.0f}" rx="{26 * s:.0f}" ry="{18 * s:.0f}" fill="#a16207"/>'
                for dx, dy in ((-110, 40), (90, 90), (-30, 130), (120, -40), (-130, -80))
            )
            + f'<circle cx="{x}" cy="{y - 40 * s:.0f}" r="{250 * s:.0f}" fill="#fde047" fill-opacity="0.14"/>'
        )
        return _hero_group("dino_egg", int(620 * s), inner, _hero_bbox("dino_egg", x, y, s)), int(620 * s)
    if hero_prop == "dino_nest":
        # Fidelity Round 2: straw nest holding three dinosaur eggs.
        x, y = cx, cy
        eggs = ""
        for ex, ey, erx, ery in ((-170, -60, 105, 150), (0, -110, 125, 175), (175, -55, 100, 145)):
            eggs += (
                f'<ellipse cx="{x + ex * s:.0f}" cy="{y + ey * s:.0f}" rx="{erx * s:.0f}" ry="{ery * s:.0f}" fill="#fef3c7" stroke="{INK}" stroke-width="6"/>'
                f'<ellipse cx="{x + (ex - 30) * s:.0f}" cy="{y + (ey - 45) * s:.0f}" rx="{30 * s:.0f}" ry="{52 * s:.0f}" fill="#ffffff" fill-opacity="0.85"/>'
                f'<ellipse cx="{x + (ex + 40) * s:.0f}" cy="{y + (ey + 50) * s:.0f}" rx="{20 * s:.0f}" ry="{14 * s:.0f}" fill="#a16207"/>'
            )
        inner = (
            f'<ellipse cx="{x}" cy="{y + 300 * s:.0f}" rx="{400 * s:.0f}" ry="{44 * s:.0f}" fill="#05070e" fill-opacity="0.35"/>'
            + eggs
            + f'<path d="M{x - 360 * s:.0f},{y + 150 * s:.0f} Q{x},{y + 340 * s:.0f} {x + 360 * s:.0f},{y + 150 * s:.0f}" fill="none" stroke="#a16207" stroke-width="22" stroke-linecap="round"/>'
            f'<path d="M{x - 330 * s:.0f},{y + 180 * s:.0f} Q{x},{y + 320 * s:.0f} {x + 330 * s:.0f},{y + 180 * s:.0f}" fill="none" stroke="#ca8a04" stroke-width="14" stroke-linecap="round"/>'
            f'<path d="M{x - 300 * s:.0f},{y + 210 * s:.0f} Q{x},{y + 310 * s:.0f} {x + 300 * s:.0f},{y + 210 * s:.0f}" fill="none" stroke="#92400e" stroke-width="10" stroke-linecap="round"/>'
            + "".join(
                f'<line x1="{x + dx * s:.0f}" y1="{y + 150 * s:.0f}" x2="{x + (dx + 40) * s:.0f}" y2="{y + 270 * s:.0f}" stroke="#78350f" stroke-width="7" stroke-linecap="round"/>'
                for dx in (-320, -200, -80, 40, 160, 260)
            )
            + f'<path d="M{x - 380 * s:.0f},{y + 130 * s:.0f} Q{x - 330 * s:.0f},{y + 90 * s:.0f} {x - 300 * s:.0f},{y + 120 * s:.0f}" fill="none" stroke="#166534" stroke-width="9" stroke-linecap="round"/>'
            f'<path d="M{x + 380 * s:.0f},{y + 130 * s:.0f} Q{x + 330 * s:.0f},{y + 90 * s:.0f} {x + 300 * s:.0f},{y + 120 * s:.0f}" fill="none" stroke="#166534" stroke-width="9" stroke-linecap="round"/>'
        )
        return _hero_group("dino_nest", int(780 * s), inner, _hero_bbox("dino_nest", x, y, s)), int(780 * s)
    if hero_prop == "sunken_dome":
        # Fidelity Round 2: glass dome over a sunken crystal city.
        x, y = cx, cy
        inner = (
            f'<ellipse cx="{x}" cy="{y + 300 * s:.0f}" rx="{400 * s:.0f}" ry="{42 * s:.0f}" fill="#05070e" fill-opacity="0.35"/>'
            f'<path d="M{x - 360 * s:.0f},{y + 280 * s:.0f} L{x - 360 * s:.0f},{y + 40 * s:.0f} Q{x},{y - 380 * s:.0f} {x + 360 * s:.0f},{y + 40 * s:.0f} L{x + 360 * s:.0f},{y + 280 * s:.0f} Z" fill="#0c4a6e" stroke="{INK}" stroke-width="6"/>'
            + "".join(
                f'<rect x="{x + dx * s:.0f}" y="{y + dy * s:.0f}" width="{w * s:.0f}" height="{h * s:.0f}" fill="#e0f2fe" stroke="{INK}" stroke-width="4"/>'
                for dx, dy, w, h in ((-280, 60, 90, 220), (-170, -40, 80, 320), (-70, 110, 100, 170), (50, -90, 80, 370), (150, 40, 90, 240), (250, 120, 70, 160))
            )
            + "".join(
                f'<rect x="{x + dx * s:.0f}" y="{y + dy * s:.0f}" width="16" height="16" fill="#fde047"/>'
                for dx, dy in ((-260, 90), (-260, 140), (-150, -10), (-150, 40), (-50, 140), (70, -60), (70, -10), (170, 70), (170, 120), (265, 150))
            )
            + f'<polygon points="{x - 40 * s:.0f},{y - 140 * s:.0f} {x + 40 * s:.0f},{y - 140 * s:.0f} {x + 15 * s:.0f},{y - 240 * s:.0f} {x - 15 * s:.0f},{y - 240 * s:.0f}" fill="#67e8f9" stroke="{INK}" stroke-width="4" stroke-linejoin="round"/>'
            f'<path d="M{x - 360 * s:.0f},{y + 40 * s:.0f} Q{x},{y - 380 * s:.0f} {x + 360 * s:.0f},{y + 40 * s:.0f} L{x + 360 * s:.0f},{y + 280 * s:.0f} L{x - 360 * s:.0f},{y + 280 * s:.0f} Z" fill="#bae6fd" fill-opacity="0.22" stroke="#e0f2fe" stroke-width="5"/>'
            f'<path d="M{x - 260 * s:.0f},{y - 120 * s:.0f} Q{x - 160 * s:.0f},{y - 260 * s:.0f} {x - 60 * s:.0f},{y - 300 * s:.0f}" fill="none" stroke="#ffffff" stroke-width="16" stroke-linecap="round" stroke-opacity="0.75"/>'
            f'<path d="M{x - 340 * s:.0f},{y + 280 * s:.0f} L{x + 340 * s:.0f},{y + 280 * s:.0f}" stroke="{INK}" stroke-width="8"/>'
            + "".join(
                f'<circle cx="{x + dx * s:.0f}" cy="{y + dy * s:.0f}" r="{r * s:.0f}" fill="#e0f2fe" fill-opacity="0.75" stroke="#7dd3fc" stroke-width="3"/>'
                for dx, dy, r in ((-300, -320, 18), (-230, -360, 13), (240, -300, 16), (310, -350, 12), (60, -330, 14))
            )
        )
        return _hero_group("sunken_dome", int(860 * s), inner, _hero_bbox("sunken_dome", x, y, s)), int(860 * s)
    if hero_prop == "floating_island":
        # Fidelity Round 2: floating island — grass top, rock underside,
        # hanging roots, a falling water thread, cloud puffs.
        x, y = cx, cy
        inner = (
            f'<path d="M{x - 340 * s:.0f},{y - 120 * s:.0f} L{x + 340 * s:.0f},{y - 120 * s:.0f} L{x + 220 * s:.0f},{y + 60 * s:.0f} L{x + 90 * s:.0f},{y + 260 * s:.0f} L{x},{y + 360 * s:.0f} L{x - 90 * s:.0f},{y + 260 * s:.0f} L{x - 220 * s:.0f},{y + 60 * s:.0f} Z" fill="#78716c" stroke="{INK}" stroke-width="7" stroke-linejoin="round"/>'
            f'<path d="M{x - 340 * s:.0f},{y - 120 * s:.0f} L{x + 340 * s:.0f},{y - 120 * s:.0f} L{x + 260 * s:.0f},{y - 20 * s:.0f} L{x - 260 * s:.0f},{y - 20 * s:.0f} Z" fill="#65a30d" stroke="{INK}" stroke-width="6" stroke-linejoin="round"/>'
            f'<ellipse cx="{x}" cy="{y - 120 * s:.0f}" rx="{340 * s:.0f}" ry="{52 * s:.0f}" fill="#84cc16" stroke="{INK}" stroke-width="5"/>'
            f'<path d="M{x - 200 * s:.0f},{y + 10 * s:.0f} L{x + 200 * s:.0f},{y + 10 * s:.0f}" stroke="#57534e" stroke-width="6"/>'
            f'<path d="M{x - 120 * s:.0f},{y + 110 * s:.0f} L{x + 120 * s:.0f},{y + 110 * s:.0f}" stroke="#57534e" stroke-width="6"/>'
            f'<path d="M{x - 60 * s:.0f},{y + 220 * s:.0f} L{x + 60 * s:.0f},{y + 220 * s:.0f}" stroke="#57534e" stroke-width="6"/>'
            f'<path d="M{x - 140 * s:.0f},{y + 60 * s:.0f} L{x - 120 * s:.0f},{y + 150 * s:.0f} M{x - 60 * s:.0f},{y + 60 * s:.0f} L{x - 70 * s:.0f},{y + 140 * s:.0f} M{x + 100 * s:.0f},{y + 60 * s:.0f} L{x + 120 * s:.0f},{y + 150 * s:.0f}" fill="none" stroke="#166534" stroke-width="6" stroke-linecap="round"/>'
            f'<path d="M{x + 200 * s:.0f},{y - 100 * s:.0f} Q{x + 210 * s:.0f},{y + 80 * s:.0f} {x + 190 * s:.0f},{y + 220 * s:.0f}" fill="none" stroke="#7dd3fc" stroke-width="12" stroke-linecap="round" stroke-opacity="0.85"/>'
            f'<line x1="{x - 120 * s:.0f}" y1="{y - 170 * s:.0f}" x2="{x - 120 * s:.0f}" y2="{y - 290 * s:.0f}" stroke="#78350f" stroke-width="10"/>'
            f'<circle cx="{x - 120 * s:.0f}" cy="{y - 330 * s:.0f}" r="{70 * s:.0f}" fill="#166534" stroke="{INK}" stroke-width="5"/>'
            f'<circle cx="{x - 165 * s:.0f}" cy="{y - 300 * s:.0f}" r="{42 * s:.0f}" fill="#22c55e" stroke="{INK}" stroke-width="4"/>'
            f'<circle cx="{x - 80 * s:.0f}" cy="{y - 300 * s:.0f}" r="{42 * s:.0f}" fill="#22c55e" stroke="{INK}" stroke-width="4"/>'
            f'<ellipse cx="{x - 330 * s:.0f}" cy="{y + 300 * s:.0f}" rx="{110 * s:.0f}" ry="{42 * s:.0f}" fill="#f8fafc" stroke="{INK}" stroke-width="4"/>'
            f'<ellipse cx="{x + 330 * s:.0f}" cy="{y + 330 * s:.0f}" rx="{110 * s:.0f}" ry="{42 * s:.0f}" fill="#f8fafc" stroke="{INK}" stroke-width="4"/>'
        )
        return _hero_group("floating_island", int(800 * s), inner, _hero_bbox("floating_island", x, y, s)), int(800 * s)
    if hero_prop in ("wind_jewel", "fire_crystal", "clockwork_jewel"):
        # Fidelity Round 2: one gem geometry, three identities. The
        # time_crystal keeps its emerald + clock-tick look; these are
        # distinct heroes with their own colours and marks.
        x, y = cx, cy
        if hero_prop == "wind_jewel":
            main, light, dark, glow, mark = "#38bdf8", "#bae6fd", "#0369a1", "#e0f2fe", "swirl"
        elif hero_prop == "fire_crystal":
            main, light, dark, glow, mark = "#ef4444", "#fca5a5", "#7f1d1d", "#fee2e2", "flame"
        else:
            main, light, dark, glow, mark = "#f59e0b", "#fde68a", "#78350f", "#fef3c7", "gear"
        ticks = ""
        if mark == "gear":
            ticks = "".join(
                f'<rect x="{x + 250 * s * math.cos(a) - 13 * s:.0f}" y="{y - 40 * s + 250 * s * math.sin(a) - 13 * s:.0f}" width="{26 * s:.0f}" height="{26 * s:.0f}" fill="{main}" stroke="{INK}" stroke-width="3" transform="rotate({math.degrees(a):.0f} {x + 250 * s * math.cos(a):.0f} {y - 40 * s + 250 * s * math.sin(a):.0f})"/>'
                for a in (0, math.pi / 4, math.pi / 2, 3 * math.pi / 4, math.pi, 5 * math.pi / 4, 3 * math.pi / 2, 7 * math.pi / 4)
            )
            ticks += f'<circle cx="{x}" cy="{y - 40 * s:.0f}" r="{52 * s:.0f}" fill="{light}" stroke="{INK}" stroke-width="4"/><line x1="{x}" y1="{y - 40 * s:.0f}" x2="{x}" y2="{y - 76 * s:.0f}" stroke="{INK}" stroke-width="5" stroke-linecap="round"/><line x1="{x}" y1="{y - 40 * s:.0f}" x2="{x + 24 * s:.0f}" y2="{y - 28 * s:.0f}" stroke="{INK}" stroke-width="5" stroke-linecap="round"/>'
        elif mark == "swirl":
            ticks = (
                f'<path d="M{x - 110 * s:.0f},{y - 40 * s:.0f} Q{x - 40 * s:.0f},{y - 120 * s:.0f} {x + 60 * s:.0f},{y - 70 * s:.0f} Q{x + 130 * s:.0f},{y - 30 * s:.0f} {x + 60 * s:.0f},{y + 20 * s:.0f} Q{x},{y + 60 * s:.0f} {x - 40 * s:.0f},{y + 10 * s:.0f}" fill="none" stroke="#ffffff" stroke-width="12" stroke-linecap="round"/>'
                f'<path d="M{x - 190 * s:.0f},{y - 260 * s:.0f} Q{x - 90 * s:.0f},{y - 300 * s:.0f} {x - 20 * s:.0f},{y - 240 * s:.0f}" fill="none" stroke="{glow}" stroke-width="9" stroke-linecap="round"/>'
                f'<path d="M{x + 140 * s:.0f},{y - 280 * s:.0f} Q{x + 230 * s:.0f},{y - 300 * s:.0f} {x + 260 * s:.0f},{y - 220 * s:.0f}" fill="none" stroke="{glow}" stroke-width="9" stroke-linecap="round"/>'
            )
        else:
            ticks = (
                f'<path d="M{x},{y - 260 * s:.0f} Q{x + 90 * s:.0f},{y - 180 * s:.0f} {x + 50 * s:.0f},{y - 80 * s:.0f} Q{x + 110 * s:.0f},{y - 140 * s:.0f} {x + 40 * s:.0f},{y - 20 * s:.0f} Q{x},{y + 40 * s:.0f} {x - 50 * s:.0f},{y - 60 * s:.0f} Q{x - 100 * s:.0f},{y - 160 * s:.0f} {x},{y - 260 * s:.0f} Z" fill="#f97316" stroke="{INK}" stroke-width="5" stroke-linejoin="round"/>'
                f'<circle cx="{x - 190 * s:.0f}" cy="{y + 160 * s:.0f}" r="{16 * s:.0f}" fill="#f97316"/>'
                f'<circle cx="{x + 200 * s:.0f}" cy="{y + 120 * s:.0f}" r="{12 * s:.0f}" fill="#f97316"/>'
            )
        inner = (
            f'<ellipse cx="{x}" cy="{y + 300 * s:.0f}" rx="{330 * s:.0f}" ry="{46 * s:.0f}" fill="#05070e" fill-opacity="0.45"/>'
            f'<circle cx="{x}" cy="{y - 40 * s:.0f}" r="{270 * s:.0f}" fill="{main}" fill-opacity="0.18"/>'
            + ticks
            + f'<polygon points="{x - 220 * s:.0f},{y + 300 * s:.0f} {x + 220 * s:.0f},{y + 300 * s:.0f} {x + 165 * s:.0f},{y + 180 * s:.0f} {x - 165 * s:.0f},{y + 180 * s:.0f}" fill="#475569" stroke="{INK}" stroke-width="7"/>'
            f'<polygon points="{x - 185 * s:.0f},{y + 180 * s:.0f} {x + 185 * s:.0f},{y + 180 * s:.0f} {x + 135 * s:.0f},{y + 90 * s:.0f} {x - 135 * s:.0f},{y + 90 * s:.0f}" fill="#64748b" stroke="{INK}" stroke-width="6"/>'
            f'<polygon points="{x},{y - 420 * s:.0f} {x + 140 * s:.0f},{y - 140 * s:.0f} {x + 80 * s:.0f},{y + 90 * s:.0f} {x - 80 * s:.0f},{y + 90 * s:.0f} {x - 140 * s:.0f},{y - 140 * s:.0f}" fill="{main}" stroke="{INK}" stroke-width="7" stroke-linejoin="round"/>'
            f'<polygon points="{x},{y - 420 * s:.0f} {x + 55 * s:.0f},{y - 140 * s:.0f} {x},{y + 90 * s:.0f} {x - 55 * s:.0f},{y - 140 * s:.0f}" fill="{light}" stroke="{INK}" stroke-width="4" stroke-linejoin="round"/>'
            f'<polygon points="{x},{y - 420 * s:.0f} {x + 140 * s:.0f},{y - 140 * s:.0f} {x + 80 * s:.0f},{y + 90 * s:.0f} {x},{y - 140 * s:.0f}" fill="{dark}" stroke="{INK}" stroke-width="4" stroke-linejoin="round"/>'
            f'<ellipse cx="{x}" cy="{y - 140 * s:.0f}" rx="{48 * s:.0f}" ry="{64 * s:.0f}" fill="#ffffff" fill-opacity="0.9"/>'
            f'<circle cx="{x}" cy="{y - 140 * s:.0f}" r="{27 * s:.0f}" fill="#ffffff"/>'
        )
        return _hero_group(hero_prop, int(620 * s), inner, _hero_bbox(hero_prop, x, y, s)), int(620 * s)
    # Fallback: generic wide hero (cliff + sun) for unknown hero_prop values.
    x, y = cx, cy
    inner = (
        f'<circle cx="{x + 220 * s:.0f}" cy="{y - 260 * s:.0f}" r="{110 * s:.0f}" fill="#fde047" stroke="{INK}" stroke-width="5"/>'
        f'<polygon points="{x - 340 * s:.0f},{y + 240 * s:.0f} {x - 200 * s:.0f},{y - 220 * s:.0f} {x + 60 * s:.0f},{y - 320 * s:.0f} {x + 340 * s:.0f},{y + 240 * s:.0f}" fill="#475569" stroke="{INK}" stroke-width="6"/>'
        f'<path d="M{x - 340 * s:.0f},{y + 240 * s:.0f} L{x + 340 * s:.0f},{y + 240 * s:.0f}" stroke="#e0f2fe" stroke-width="8"/>'
    )
    return _hero_group("scene_wide", int(680 * s), inner, _hero_bbox("scene_wide", x, y, s)), int(680 * s)


# ── Stream A: top-down plan-view compiler ────────────────────────────────
# A shot whose intent framing is "top_down" is a view from directly
# above: the backdrop must be a PLAN (ground seen from above, roads /
# rivers / rings lying flat), not a side view with a sky gradient and
# a horizon. The key is the intent framing mechanism shared by every
# topic — never a topic name or narration keyword. Themes with no
# spatial ground (anatomical dives, voids) keep the old path: there is
# no ground to draw from above.
_NO_PLAN_VIEW_THEMES = frozenset({
    "inside_brain", "bloodstream", "stomach_interior", "lungs_airway",
    "cellular_micro", "human_body_inside", "dramatic_void",
    "pitch_black_void",
})

_PLAN_VIEW_INDOOR_THEMES = frozenset({
    "bedroom_night", "living_room", "kitchen_fridge", "dining_room",
    "work_office", "science_lab", "hospital_room", "school_classroom",
    "bathroom_mirror", "bathroom_bathtub", "flooded_room",
    "elevator_cabin", "underground_bunker", "supermarket_pizza",
    "gym_fitness", "subway_train", "bank_vault", "courtroom_trial",
    "airplane_cabin", "server_datacenter", "haunted_mansion",
})


def _is_top_down_scene(scene: Optional[dict]) -> bool:
    """True when the structured shot intent framing is top_down."""
    if not isinstance(scene, dict):
        return False
    intent = scene.get("shot_intent")
    if not isinstance(intent, dict):
        return False
    return str(intent.get("framing") or "").lower() == "top_down"


def _plan_view_family(theme: str) -> str:
    """Map a theme name to a plan-view ground family (mechanism, not topic)."""
    t = str(theme or "").lower()
    if t in ("underwater_ocean", "swimming_pool", "flooded_room"):
        return "water"
    if t == "volcano_lava":
        return "lava"
    if t == "sky_clouds":
        return "sky"
    if t in ("forest_jungle", "nature_park"):
        return "canopy"
    if t in ("city_street", "cyberpunk_alley", "rooftop_skyline", "steampunk_city"):
        return "city"
    if t == "desert_heat":
        return "desert"
    if t == "arctic_snow":
        return "ice"
    if t == "outer_space":
        return "space"
    if t == "ancient_ruins":
        return "ruins"
    if t in _PLAN_VIEW_INDOOR_THEMES:
        return "interior"
    return "generic"


def _plan_ground(family: str, theme: str, is_dark: bool, bot_s: str,
                 rng: random.Random) -> list[str]:
    """Full-bleed ground seen from above. Motifs bleed past the edges so
    the camera's -4.5 deg bird-eye tilt + zoom never exposes a corner."""
    parts: list[str] = []
    if family == "water":
        base = "#0c4a6e" if is_dark else "#0369a1"
        parts.append(f'<rect x="0" y="0" width="1080" height="1920" fill="{base}"/>')
        for (ex, ey, erx) in ((200, 300, 200), (880, 420, 240), (300, 1620, 230), (850, 1580, 200)):
            parts.append(f'<ellipse cx="{ex}" cy="{ey}" rx="{erx}" ry="{int(erx * 0.7)}" fill="#e7c27a" fill-opacity="0.35"/>')
        for rr, op in ((520, 0.30), (400, 0.42), (280, 0.55), (160, 0.65)):
            parts.append(f'<ellipse cx="540" cy="960" rx="{rr}" ry="{int(rr * 0.78)}" fill="none" stroke="#e0f2fe" stroke-width="9" stroke-opacity="{op}"/>')
        for _ in range(8):
            ccx, ccy = rng.randint(-40, 1120), rng.randint(-40, 1960)
            ccol = rng.choice(("#f472b6", "#fb923c", "#c084fc", "#facc15"))
            for k in range(3):
                parts.append(f'<circle cx="{ccx + rng.randint(-34, 34)}" cy="{ccy + rng.randint(-30, 30)}" r="{rng.randint(14, 30)}" fill="{ccol}" stroke="{INK}" stroke-width="3"/>')
        for _ in range(6):
            wx = rng.randint(40, 900)
            wy = rng.randint(80, 1840)
            parts.append(f'<path d="M{wx},{wy} q60,-34 120,0 t120,0" fill="none" stroke="#e0f2fe" stroke-width="6" stroke-opacity="0.55"/>')
    elif family == "lava":
        base = "#1c1917" if is_dark else "#292524"
        parts.append(f'<rect x="0" y="0" width="1080" height="1920" fill="{base}"/>')
        for _ in range(26):
            parts.append(f'<circle cx="{rng.randint(-40, 1120)}" cy="{rng.randint(-40, 1960)}" r="{rng.randint(8, 26)}" fill="#44403c"/>')
        for k in range(6):
            ang = math.radians(k * 60 + rng.randint(-12, 12))
            x1, y1 = 540 + 190 * math.cos(ang), 960 + 150 * math.sin(ang)
            x2, y2 = 540 + 520 * math.cos(ang + 0.18), 960 + 410 * math.sin(ang + 0.18)
            x3, y3 = 540 + 900 * math.cos(ang - 0.12), 960 + 720 * math.sin(ang - 0.12)
            parts.append(f'<polyline points="{x1:.0f},{y1:.0f} {x2:.0f},{y2:.0f} {x3:.0f},{y3:.0f}" fill="none" stroke="#f97316" stroke-width="24" stroke-linecap="round" stroke-linejoin="round"/>')
            parts.append(f'<polyline points="{x1:.0f},{y1:.0f} {x2:.0f},{y2:.0f} {x3:.0f},{y3:.0f}" fill="none" stroke="#fde047" stroke-width="8" stroke-linecap="round" stroke-linejoin="round"/>')
        parts.append('<ellipse cx="540" cy="960" rx="200" ry="155" fill="#7c2d12" stroke="#f97316" stroke-width="10"/>')
        parts.append('<ellipse cx="540" cy="960" rx="120" ry="92" fill="#f97316"/>')
    elif family == "sky":
        base = "#1e3a5f" if is_dark else bot_s
        parts.append(f'<rect x="0" y="0" width="1080" height="1920" fill="{base}"/>')
        for (ccx, ccy) in ((200, 320), (880, 420), (180, 1560), (880, 1620), (540, 180), (540, 1780)):
            for dx, dy, rr in ((-90, 10, 110), (0, -20, 140), (95, 15, 105)):
                parts.append(f'<ellipse cx="{ccx + dx}" cy="{ccy + dy}" rx="{rr}" ry="{int(rr * 0.55)}" fill="#ffffff" fill-opacity="0.85" stroke="#cbd5e1" stroke-width="3"/>')
        for (ix, iy) in ((170, 700), (910, 760), (300, 1180), (790, 1240)):
            parts.append(f'<ellipse cx="{ix}" cy="{iy}" rx="150" ry="105" fill="#4ade80" stroke="{INK}" stroke-width="5"/>')
            parts.append(f'<ellipse cx="{ix}" cy="{iy}" rx="110" ry="76" fill="#22c55e"/>')
            parts.append(f'<ellipse cx="{ix}" cy="{iy}" rx="150" ry="105" fill="none" stroke="#e0f2fe" stroke-width="5" stroke-opacity="0.6"/>')
    elif family == "canopy":
        base = "#14532d" if is_dark else "#166534"
        parts.append(f'<rect x="0" y="0" width="1080" height="1920" fill="{base}"/>')
        parts.append('<path d="M-40,200 Q300,700 180,1100 T420,1920" fill="none" stroke="#0ea5e9" stroke-width="48" stroke-linecap="round"/>')
        parts.append('<ellipse cx="820" cy="420" rx="240" ry="170" fill="#a16207" fill-opacity="0.45"/>')
        for _ in range(26):
            tcx, tcy = rng.randint(-40, 1120), rng.randint(-40, 1960)
            tr = rng.randint(55, 125)
            tcol = rng.choice(("#15803d", "#22c55e", "#16a34a", "#14532d"))
            parts.append(f'<circle cx="{tcx}" cy="{tcy}" r="{tr}" fill="{tcol}" stroke="{INK}" stroke-width="4"/>')
            parts.append(f'<circle cx="{tcx - tr // 3}" cy="{tcy - tr // 3}" r="{tr // 3}" fill="#4ade80" fill-opacity="0.6"/>')
    elif family == "city":
        base = "#1e293b" if is_dark else "#334155"
        parts.append(f'<rect x="0" y="0" width="1080" height="1920" fill="{base}"/>')
        if theme == "steampunk_city":
            roofs = ("#92400e", "#78350f", "#57534e", "#b45309")
            edge = "#f59e0b"
        elif theme == "cyberpunk_alley":
            roofs = ("#1e1b4b", "#172554", "#311042", "#0f172a")
            edge = "#22d3ee"
        else:
            roofs = ("#d97757", "#548c9e", "#6c75a8", "#a86454", "#78716c")
            edge = "#fde047"
        for (bx, by, bw, bh) in ((0, 0, 300, 380), (330, 0, 420, 380), (780, 0, 300, 380),
                                  (0, 470, 300, 430), (780, 470, 300, 430),
                                  (0, 1010, 300, 420), (780, 1010, 300, 420),
                                  (0, 1540, 300, 380), (330, 1540, 420, 380), (780, 1540, 300, 380),
                                  (330, 470, 420, 430), (330, 1010, 420, 420)):
            col = roofs[rng.randrange(len(roofs))]
            parts.append(f'<rect x="{bx + 14}" y="{by + 14}" width="{bw - 28}" height="{bh - 28}" fill="{col}" stroke="{INK}" stroke-width="5"/>')
            parts.append(f'<circle cx="{bx + bw // 2}" cy="{by + bh // 2}" r="34" fill="{edge}" fill-opacity="0.55" stroke="{INK}" stroke-width="3"/>')
        for rx in (300, 750):
            parts.append(f'<rect x="{rx}" y="0" width="86" height="1920" fill="#0f172a"/>')
            for dy in range(60, 1920, 150):
                parts.append(f'<rect x="{rx + 38}" y="{dy}" width="10" height="70" fill="#facc15" fill-opacity="0.85"/>')
        for ry in (380, 900, 1430):
            parts.append(f'<rect x="0" y="{ry}" width="1080" height="86" fill="#0f172a"/>')
            for dx in range(60, 1080, 150):
                parts.append(f'<rect x="{dx}" y="{ry + 38}" width="70" height="10" fill="#facc15" fill-opacity="0.85"/>')
        parts.append(f'<circle cx="540" cy="960" r="120" fill="#78716c" stroke="{INK}" stroke-width="5"/>')
        parts.append(f'<circle cx="540" cy="960" r="70" fill="{edge}" fill-opacity="0.5"/>')
    elif family == "desert":
        base = "#d97706" if is_dark else "#f59e0b"
        parts.append(f'<rect x="0" y="0" width="1080" height="1920" fill="{base}"/>')
        for yy in (320, 760, 1220, 1660):
            parts.append(f'<path d="M-40,{yy} Q300,{yy - 120} 600,{yy} T1120,{yy - 60}" fill="none" stroke="#b45309" stroke-width="12" stroke-opacity="0.55"/>')
        parts.append('<circle cx="820" cy="420" r="140" fill="#0ea5e9" stroke="#0369a1" stroke-width="6"/>')
        parts.append('<circle cx="820" cy="420" r="190" fill="none" stroke="#fef3c7" stroke-width="8" stroke-opacity="0.6"/>')
        for _ in range(6):
            rkx, rky = rng.randint(0, 1020), rng.randint(0, 1860)
            parts.append(f'<polygon points="{rkx},{rky} {rkx + 90},{rky + 40} {rkx + 40},{rky + 90}" fill="#78716c" stroke="{INK}" stroke-width="4" stroke-linejoin="round"/>')
    elif family == "ice":
        base = "#bae6fd" if is_dark else "#e0f2fe"
        parts.append(f'<rect x="0" y="0" width="1080" height="1920" fill="{base}"/>')
        for (ccx, ccy) in ((360, 620), (720, 1300)):
            for k in range(5):
                ang = math.radians(k * 72 + 20)
                parts.append(f'<polyline points="{ccx},{ccy} {ccx + 300 * math.cos(ang):.0f},{ccy + 240 * math.sin(ang):.0f} {ccx + 560 * math.cos(ang + 0.2):.0f},{ccy + 450 * math.sin(ang + 0.2):.0f}" fill="none" stroke="#0284c7" stroke-width="6" stroke-linecap="round"/>')
        for (fx, fy) in ((180, 300), (880, 500), (240, 1560), (840, 1660)):
            parts.append(f'<polygon points="{fx},{fy - 90} {fx + 130},{fy} {fx},{fy + 90} {fx - 130},{fy}" fill="#ffffff" stroke="#7dd3fc" stroke-width="5" stroke-linejoin="round"/>')
        for _ in range(40):
            parts.append(f'<circle cx="{rng.randint(0, 1080)}" cy="{rng.randint(0, 1920)}" r="{rng.randint(4, 10)}" fill="#ffffff"/>')
    elif family == "space":
        parts.append('<rect x="0" y="0" width="1080" height="1920" fill="#05070e"/>')
        for _ in range(70):
            parts.append(f'<circle cx="{rng.randint(0, 1080)}" cy="{rng.randint(0, 1920)}" r="{rng.randint(2, 6)}" fill="#ffffff" fill-opacity="{rng.choice((0.5, 0.8, 1.0))}"/>')
        parts.append('<circle cx="1180" cy="300" r="380" fill="#1d4ed8" stroke="#60a5fa" stroke-width="6"/>')
        parts.append('<ellipse cx="1180" cy="300" rx="520" ry="110" fill="none" stroke="#93c5fd" stroke-width="8" stroke-opacity="0.7"/>')
        parts.append('<circle cx="540" cy="960" r="300" fill="none" stroke="#94a3b8" stroke-width="10"/>')
        for k in range(6):
            ang = math.radians(k * 60 + 10)
            mx, my = 540 + 300 * math.cos(ang), 960 + 300 * math.sin(ang)
            parts.append(f'<rect x="{mx - 62:.0f}" y="{my - 44:.0f}" width="124" height="88" rx="14" fill="#cbd5e1" stroke="{INK}" stroke-width="4" transform="rotate({k * 60 + 10:.0f} {mx:.0f} {my:.0f})"/>')
        parts.append('<circle cx="540" cy="960" r="110" fill="#e2e8f0" stroke="#141724" stroke-width="5"/>')
    elif family == "ruins":
        base = "#78716c" if is_dark else "#a8a29e"
        parts.append(f'<rect x="0" y="0" width="1080" height="1920" fill="{base}"/>')
        parts.append('<ellipse cx="540" cy="960" rx="480" ry="365" fill="none" stroke="#0ea5e9" stroke-width="64" stroke-opacity="0.85"/>')
        parts.append('<ellipse cx="540" cy="960" rx="480" ry="365" fill="none" stroke="#0369a1" stroke-width="64" stroke-dasharray="40 30" stroke-opacity="0.5"/>')
        parts.append(f'<rect x="340" y="700" width="400" height="520" fill="#d6c29f" stroke="{INK}" stroke-width="6"/>')
        for (tx, ty) in ((340, 700), (740, 700), (340, 1220), (740, 1220)):
            parts.append(f'<circle cx="{tx}" cy="{ty}" r="74" fill="#c08e44" stroke="{INK}" stroke-width="5"/>')
        parts.append(f'<rect x="470" y="860" width="140" height="200" fill="#92400e" stroke="{INK}" stroke-width="4"/>')
        for (tx, ty) in ((430, 800), (650, 800), (430, 1120), (650, 1120)):
            parts.append(f'<circle cx="{tx}" cy="{ty}" r="16" fill="#f97316" stroke="{INK}" stroke-width="3"/>')
        for gy in (820, 980, 1140):
            parts.append(f'<line x1="360" y1="{gy}" x2="720" y2="{gy}" stroke="{INK}" stroke-width="3" stroke-opacity="0.35"/>')
    elif family == "interior":
        base = "#78350f" if is_dark else "#b45309"
        parts.append(f'<rect x="0" y="0" width="1080" height="1920" fill="{base}"/>')
        for yy in range(120, 1920, 120):
            parts.append(f'<line x1="0" y1="{yy}" x2="1080" y2="{yy}" stroke="{INK}" stroke-width="3" stroke-opacity="0.4"/>')
        parts.append('<ellipse cx="540" cy="960" rx="330" ry="250" fill="#dc2626" fill-opacity="0.35" stroke="#7f1d1d" stroke-width="5"/>')
        if theme == "hospital_room":
            for (bx, by) in ((140, 260), (620, 260), (140, 1420), (620, 1420)):
                parts.append(f'<rect x="{bx}" y="{by}" width="320" height="170" rx="24" fill="#f8fafc" stroke="{INK}" stroke-width="5"/>')
                parts.append(f'<rect x="{bx + 130}" y="{by + 55}" width="60" height="60" fill="#dc2626"/>')
                parts.append(f'<rect x="{bx + 145}" y="{by + 40}" width="30" height="90" fill="#dc2626"/>')
        elif theme == "school_classroom":
            for row in range(3):
                for col in range(3):
                    dx, dy = 120 + col * 300, 300 + row * 420
                    parts.append(f'<rect x="{dx}" y="{dy}" width="200" height="140" rx="16" fill="#92400e" stroke="{INK}" stroke-width="5"/>')
                    parts.append(f'<circle cx="{dx + 100}" cy="{dy + 200}" r="42" fill="#475569" stroke="{INK}" stroke-width="4"/>')
        else:
            parts.append(f'<rect x="140" y="300" width="360" height="220" rx="20" fill="#92400e" stroke="{INK}" stroke-width="5"/>')
            parts.append(f'<rect x="580" y="300" width="360" height="220" rx="20" fill="#57534e" stroke="{INK}" stroke-width="5"/>')
            parts.append(f'<rect x="140" y="1400" width="800" height="220" rx="20" fill="#1e293b" stroke="{INK}" stroke-width="5"/>')
            for (cx2, cy2) in ((240, 700), (840, 700), (240, 1220), (840, 1220)):
                parts.append(f'<circle cx="{cx2}" cy="{cy2}" r="46" fill="#475569" stroke="{INK}" stroke-width="4"/>')
        parts.append('<rect x="480" y="1880" width="120" height="40" fill="#fef3c7" stroke="#141724" stroke-width="4"/>')
    else:  # generic: any unmapped theme still reads from above.
        base = "#334155" if is_dark else "#64748b"
        parts.append(f'<rect x="0" y="0" width="1080" height="1920" fill="{base}"/>')
        parts.append('<path d="M-40,300 Q360,700 240,1100 T520,1920" fill="none" stroke="#38bdf8" stroke-width="46" stroke-linecap="round"/>')
        parts.append('<path d="M1120,500 Q700,900 820,1300 T480,1920" fill="none" stroke="#1e293b" stroke-width="56" stroke-linecap="round"/>')
        parts.append('<path d="M1120,500 Q700,900 820,1300 T480,1920" fill="none" stroke="#facc15" stroke-width="6" stroke-dasharray="46 34"/>')
        for _ in range(14):
            parts.append(f'<ellipse cx="{rng.randint(-40, 1120)}" cy="{rng.randint(-40, 1960)}" rx="{rng.randint(50, 130)}" ry="{rng.randint(36, 90)}" fill="{rng.choice(("#4ade80", "#e7c27a", "#94a3b8"))}" fill-opacity="0.6"/>')
    return parts


def _drawn_fragment_bbox(fragment: str) -> Optional[tuple[float, float, float, float]]:
    """Transform-aware drawn bbox of one focal fragment string.

    The fragment is a ``<g transform="translate rotate scale
    translate(-100,-100)">`` wrapper (see focal_registry._wrap)
    around 200x200 local shapes; the box is measured in the
    fragment's absolute coordinates by composing the transforms
    along the tree, using the same shape approximation as
    :func:`_svg_fragment_bbox` (path control points only). Returns
    None when the fragment cannot be parsed or carries no shapes,
    so callers fall back to the slot box. Never raises.
    """
    import xml.etree.ElementTree as _ET
    try:
        _root = _ET.fromstring(
            '<svg xmlns="http://www.w3.org/2000/svg">' + fragment + "</svg>")
    except Exception:
        return None
    try:
        def _mat_mul(_a, _b):
            return (_a[0] * _b[0] + _a[1] * _b[2],
                    _a[0] * _b[1] + _a[1] * _b[3],
                    _a[2] * _b[0] + _a[3] * _b[2],
                    _a[2] * _b[1] + _a[3] * _b[3],
                    _a[0] * _b[4] + _a[1] * _b[5] + _a[4],
                    _a[2] * _b[4] + _a[3] * _b[5] + _a[5])

        def _parse_transform(_s: str):
            _m = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
            for _name, _args in re.findall(
                    r"(translate|scale|rotate|matrix)\s*\(([^)]*)\)", _s or ""):
                _v = [float(_x) for _x in re.split(r"[,\s]+", _args.strip()) if _x]
                if _name == "translate":
                    _t = (1, 0, 0, 1, _v[0], _v[1] if len(_v) > 1 else 0.0)
                elif _name == "scale":
                    _t = (_v[0], 0, 0, _v[1] if len(_v) > 1 else _v[0], 0, 0)
                elif _name == "rotate":
                    _a = math.radians(_v[0])
                    _c, _sn = math.cos(_a), math.sin(_a)
                    if len(_v) >= 3:
                        _cx, _cy = _v[1], _v[2]
                        _t = _mat_mul((1, 0, 0, 1, _cx, _cy),
                                      _mat_mul((_c, -_sn, _sn, _c, 0, 0),
                                               (1, 0, 0, 1, -_cx, -_cy)))
                    else:
                        _t = (_c, -_sn, _sn, _c, 0, 0)
                else:
                    _t = tuple(_v[:6])
                _m = _mat_mul(_m, _t)
            return _m

        def _pts(_el):
            _tag = _el.tag.rsplit("}", 1)[-1]
            try:
                if _tag == "rect":
                    _x, _y = float(_el.get("x", 0)), float(_el.get("y", 0))
                    _w, _h = float(_el.get("width", 0)), float(_el.get("height", 0))
                    return [(_x, _y), (_x + _w, _y + _h)]
                if _tag == "circle":
                    _cx, _cy, _r = (float(_el.get("cx", 0)), float(_el.get("cy", 0)),
                                    float(_el.get("r", 0)))
                    return [(_cx - _r, _cy - _r), (_cx + _r, _cy + _r)]
                if _tag == "ellipse":
                    _cx, _cy = float(_el.get("cx", 0)), float(_el.get("cy", 0))
                    return [(_cx - float(_el.get("rx", 0)), _cy - float(_el.get("ry", 0))),
                            (_cx + float(_el.get("rx", 0)), _cy + float(_el.get("ry", 0)))]
                if _tag in ("polygon", "polyline"):
                    _nums = [float(_v) for _v in re.split(
                        r"[,\s]+", (_el.get("points") or "").strip()) if _v]
                    return [(_nums[i], _nums[i + 1]) for i in range(0, len(_nums) - 1, 2)]
                if _tag == "line":
                    return [(float(_el.get("x1", 0)), float(_el.get("y1", 0))),
                            (float(_el.get("x2", 0)), float(_el.get("y2", 0)))]
                if _tag == "path":
                    _nums = [float(_v) for _v in re.findall(
                        r"-?\d*\.?\d+(?:e-?\d+)?", _el.get("d") or "")]
                    return [(_nums[i], _nums[i + 1]) for i in range(0, len(_nums) - 1, 2)]
            except (TypeError, ValueError):
                return []
            return []

        _acc: list = [None]

        def _svg_viewbox_map(_el):
            """viewBox->viewport map for a nested <svg> element.

            Round 6-B (library fragments): a vendored library file
            is a whole <svg viewBox="0 0 W H"> document, possibly
            embedded raw with x/y/width/height. Its shapes live in
            viewBox coordinates; without this map the walker would
            measure them at viewBox scale near the origin. The
            default preserveAspectRatio (xMidYMid meet) is honoured;
            "none" maps non-uniformly. No viewBox -> identity.
            """
            try:
                if _el.tag.rsplit("}", 1)[-1] != "svg":
                    return (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
                _vb = _el.get("viewBox") or _el.get("viewbox")
                if not _vb:
                    return (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
                _nums = [float(_v) for _v in re.split(r"[,\s]+", _vb.strip()) if _v]
                if len(_nums) != 4 or _nums[2] <= 0 or _nums[3] <= 0:
                    return (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
                _minx, _miny, _vw, _vh = _nums
                _x = float(_el.get("x", 0) or 0)
                _y = float(_el.get("y", 0) or 0)
                _w = _el.get("width")
                _h = _el.get("height")
                if _w is None or _h is None:
                    return (1.0, 0.0, 0.0, 1.0, _x - _minx, _y - _miny) \
                        if (_x or _y) else (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
                _w, _h = float(_w), float(_h)
                _par = str(_el.get("preserveAspectRatio") or "xMidYMid meet").strip()
                if _par.split()[-1] == "none":
                    _sx, _sy = _w / _vw, _h / _vh
                    return (_sx, 0, 0, _sy, _x - _minx * _sx, _y - _miny * _sy)
                _s = min(_w / _vw, _h / _vh)
                _ox = _x + (_w - _vw * _s) / 2.0
                _oy = _y + (_h - _vh * _s) / 2.0
                return (_s, 0, 0, _s, _ox - _minx * _s, _oy - _miny * _s)
            except (TypeError, ValueError):
                return (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)

        def _walk(_el, _m):
            _m2 = _mat_mul(_m, _parse_transform(_el.get("transform") or ""))
            _m2 = _mat_mul(_m2, _svg_viewbox_map(_el))
            for _x, _y in _pts(_el):
                _px = _m2[0] * _x + _m2[1] * _y + _m2[4]
                _py = _m2[2] * _x + _m2[3] * _y + _m2[5]
                if _acc[0] is None:
                    _acc[0] = [_px, _py, _px, _py]
                else:
                    _acc[0][0] = min(_acc[0][0], _px)
                    _acc[0][1] = min(_acc[0][1], _py)
                    _acc[0][2] = max(_acc[0][2], _px)
                    _acc[0][3] = max(_acc[0][3], _py)
            for _ch in _el:
                _walk(_ch, _m2)

        _walk(_root, (1.0, 0.0, 0.0, 1.0, 0.0, 0.0))
        return tuple(_acc[0]) if _acc[0] else None
    except Exception:
        return None


def _library_fragment_bbox(fragment: str) -> Optional[tuple[float, float, float, float]]:
    """Dedicated bbox path for vendored-library fragments (Round 6-B).

    A library fragment is a whole ``<svg viewBox="...">`` document
    (possibly raw, possibly inside a placement ``<g transform>``),
    NOT the registry's 200x200 ``<g>`` wrapper. This path requires
    a real viewBox in the fragment: it parses the viewBox and the
    true placement transform via :func:`_drawn_fragment_bbox`
    (whose walker maps viewBox coordinates onto the stage) and
    returns None when no viewBox-bearing ``<svg>`` is present, so
    callers can record ``bbox_unmeasured:<asset>`` instead of
    silently falling back to the slot box. Never raises.
    """
    try:
        if not fragment or "<svg" not in str(fragment):
            return None
        if not re.search(r"viewBox\s*=", str(fragment)):
            return None
        return _drawn_fragment_bbox(fragment)
    except Exception:
        return None


def _measured_fragment_bbox(fragment: str, asset: Optional[str] = None,
                            source: Optional[str] = None
                            ) -> tuple[Optional[tuple[float, float, float, float]], Optional[str]]:
    """Measure a fragment; return ``(bbox, record)``.

    ``record`` is ``"bbox_unmeasured:<asset>"`` exactly when the
    fragment came from the library (``source`` starts with
    ``"library:"``) and no bbox could be measured — the caller
    must surface the record instead of silently using the slot
    box. Registry/painter fragments keep the old fail-open
    behaviour (record None). Never raises.
    """
    try:
        bbox = _drawn_fragment_bbox(fragment) if fragment else None
    except Exception:
        bbox = None
    if bbox is None and source and str(source).startswith("library:") and asset:
        return None, f"bbox_unmeasured:{asset}"
    return bbox, None


def _svg_fragment_bbox(fragment: str) -> Optional[tuple[float, float, float, float]]:
    """Approximate drawn bbox of one SVG fragment string (absolute coords).

    Regex over shape attributes only (circle/ellipse/rect/line/
    polygon/polyline/path control points); transforms are ignored,
    so the box is an upper bound — used only for the Round 4-A
    plan-view cover recording, never for placement. Returns None
    when no shape coordinates are found. Never raises.
    """
    try:
        _pts: list[tuple[float, float]] = []
        for _m in re.finditer(r'<circle[^>]*cx="([-\d.]+)"[^>]*cy="([-\d.]+)"[^>]*r="([-\d.]+)"', fragment):
            _cx, _cy, _r = (float(v) for v in _m.groups())
            _pts += [(_cx - _r, _cy - _r), (_cx + _r, _cy + _r)]
        for _m in re.finditer(r'<ellipse[^>]*cx="([-\d.]+)"[^>]*cy="([-\d.]+)"[^>]*rx="([-\d.]+)"[^>]*ry="([-\d.]+)"', fragment):
            _cx, _cy, _rx, _ry = (float(v) for v in _m.groups())
            _pts += [(_cx - _rx, _cy - _ry), (_cx + _rx, _cy + _ry)]
        for _m in re.finditer(r'<rect[^>]*x="([-\d.]+)"[^>]*y="([-\d.]+)"[^>]*width="([-\d.]+)"[^>]*height="([-\d.]+)"', fragment):
            _x, _y, _w, _h = (float(v) for v in _m.groups())
            _pts += [(_x, _y), (_x + _w, _y + _h)]
        for _m in re.finditer(r'<(?:polygon|polyline)[^>]*points="([^"]+)"', fragment):
            _nums = [float(v) for v in re.split(r"[,\s]+", _m.group(1).strip()) if v]
            _pts += [(_nums[i], _nums[i + 1]) for i in range(0, len(_nums) - 1, 2)]
        for _m in re.finditer(r'<line[^>]*x1="([-\d.]+)"[^>]*y1="([-\d.]+)"[^>]*x2="([-\d.]+)"[^>]*y2="([-\d.]+)"', fragment):
            _pts += [(float(_m.group(1)), float(_m.group(2))), (float(_m.group(3)), float(_m.group(4)))]
        for _m in re.finditer(r'<path[^>]*d="([^"]+)"', fragment):
            _nums = [float(v) for v in re.findall(r"-?\d*\.?\d+(?:e-?\d+)?", _m.group(1))]
            _pts += [(_nums[i], _nums[i + 1]) for i in range(0, len(_nums) - 1, 2)]
        if not _pts:
            return None
        return (min(p[0] for p in _pts), min(p[1] for p in _pts),
                max(p[0] for p in _pts), max(p[1] for p in _pts))
    except Exception:
        return None


def _build_plan_view_svg(scene: dict, theme: str, mood: str, rng: random.Random) -> str:
    """Compile a top-down plan-view backdrop: flat ground + flat hero.

    No sky, no horizon, no sun/moon discs, no side-view fx fragments —
    every element lies flat on the ground plane. Deterministic: ``rng``
    is seeded from the scene, like every other backdrop branch.
    """
    _top_s, _mid_s, bot_s, is_dark = _sky_palette(mood)
    parts = _plan_ground(_plan_view_family(theme), theme, is_dark, bot_s, rng)
    # Concentric plan rings: the signature "seen from above" cue, shared
    # by every family (space already has its station ring; the extra
    # faint rings still read as map markings, not sky).
    for rr, op in ((430, 0.26), (300, 0.32), (175, 0.38)):
        parts.append(f'<ellipse cx="540" cy="960" rx="{rr}" ry="{int(rr * 0.78)}" fill="none" stroke="#ffffff" stroke-width="6" stroke-opacity="{op}"/>')
    # ── Stream B: the world recipe is consumed as a PLAN, not dropped.
    # Focal props are drawn as flat registry glyphs at their slots
    # (reconciled + context-gated, the same helper the side-view
    # compiler uses); arch_modules are side-view wall geometry and are
    # skipped with a recorded note instead of being drawn standing up
    # on the map; animated assets redrawn flat come from the
    # render-time split, and dropped side-view sprites are recorded
    # in data-plan-view-notes rather than drawn silently.
    plan_notes: list[str] = list(scene.get("_plan_view_asset_notes") or [])
    # Round 6-B overlay records: flat items actually drawn from
    # animated_assets on this path (see the loop below).
    _pv_overlay_drawn: list[str] = []
    _plan_glyph_boxes: list = []  # (canonical, slot bbox) for the hero-cover record
    _recipe = scene.get("world_recipe") if isinstance(scene.get("world_recipe"), dict) else None
    if not _recipe:
        try:
            from modules.world_composer import infer_offline_world_recipe as _infer_rc
            _recipe = _infer_rc(scene, str(scene.get("_topic") or ""))
        except Exception:
            _recipe = None
    _arch_skipped: list[str] = []
    # Fix-6 (B+C merged): one emit rule for both branches below. A focal
    # prop with no flat glyph is DROPPED with a recorded note — the
    # registry returns source "dropped:unmapped:<label>" and no drawing,
    # since a dashed square on a map is an indeterminate placeholder.
    # A flat asset whose canonical was already emitted as a recipe
    # prop is the SAME object (both derive from bg_description), so
    # the flat copy is dropped instead of drawing the object twice.
    _emitted_canonicals: set[str] = set()

    def _emit_plan_prop(_fp: dict) -> None:
        _q = str(_fp.get("query") or "").strip()
        if not _q:
            return
        _slot = str(_fp.get("slot") or "right_floor")
        _px_n, _py_n = _slot_xy(_slot, 1460)
        try:
            _sc = max(0.5, min(2.6, float(_fp.get("scale") or 1.15)))
        except (TypeError, ValueError):
            _sc = 1.15
        _frag, _src = _plan_focal(_q, _px_n * 1080.0, _py_n * 1920.0, (210.0 * _sc) / 200.0)
        if _frag:
            parts.append(_frag)
            # Round 4-A: the glyph slot box (200-box scaled by
            # (210*scale)/200) for the hero-cover record below.
            # Round 5-A: prefer the glyph's real drawn bbox when
            # measurable, so the cover record measures ink, not
            # the slot (same helper as the side-view solver).
            _half = 100.0 * (210.0 * _sc) / 200.0
            _gcx, _gcy = _px_n * 1080.0, _py_n * 1920.0
            _gbox = (_gcx - _half, _gcy - _half,
                     _gcx + _half, _gcy + _half)
            try:
                _gdb = _drawn_fragment_bbox(_frag)
                if _gdb is not None:
                    _gbox = _gdb
            except Exception:
                pass
            try:
                from modules.focal_registry import canonical_query as _canon_q
                _emitted_canonicals.add(_canon_q(_q))
                _plan_glyph_boxes.append((_canon_q(_q), _gbox))
            except Exception:
                pass
        elif str(_src).startswith("dropped:"):
            # Unmapped query: nothing drawn (no placeholder glyph);
            # the drop is recorded, never silent (Stream C).
            plan_notes.append(f"plan_view_{_src}:{_q}")

    if isinstance(_recipe, dict) and _recipe:
        _arch_skipped = [str(m) for m in (_recipe.get("arch_modules") or [])]
        if _arch_skipped:
            plan_notes.append("plan_view_arch_skipped:" + ",".join(_arch_skipped))
        try:
            from modules.world_composer import _resolve_prop_slot_xy as _slot_xy, reconcile_recipe_with_description as _reconcile
            from modules.focal_registry import plan_view_fragment_for_query as _plan_focal
            _rc_eff, _rc_reasons = _reconcile(_recipe, scene)
            plan_notes.extend(f"recipe_bg:{r}" for r in _rc_reasons)
            for _fp in (_rc_eff.get("focal_props") or [])[:4]:
                if isinstance(_fp, dict):
                    _emit_plan_prop(_fp)
        except Exception:
            pass
    else:
        # No recipe at all (and offline inference returned nothing):
        # the SAME shared helper as the recipe branch, so
        # bg_description objects still become flat glyphs on the map
        # instead of the map staying empty (F1/F2 plan-view cities).
        try:
            from modules.world_composer import _resolve_prop_slot_xy as _slot_xy, focal_props_for_description as _fpd
            from modules.focal_registry import plan_view_fragment_for_query as _plan_focal
            _props, _fpd_reasons = _fpd(scene)
            plan_notes.extend(f"recipe_bg:{r}" for r in _fpd_reasons)
            for _fp in _props[:4]:
                if isinstance(_fp, dict):
                    _emit_plan_prop(_fp)
        except Exception:
            pass
    _flat_items = scene.get("_plan_view_flat_assets")
    if _flat_items is None:
        # Direct call without the render-time dedup copy: compute the
        # split here so flat assets are still redrawn (the caller
        # keeps its own animated_assets list untouched).
        try:
            from modules.vector_assets import split_plan_view_assets as _split_pv
            _kept_pv, _flat_items, _notes_pv = _split_pv(scene.get("animated_assets") or [], scene)
            plan_notes.extend(_notes_pv)
        except Exception:
            _flat_items = []
    if _flat_items:
        try:
            from modules.vector_assets import plan_view_fragment as _pv_frag
            from modules.focal_registry import plan_view_fragment_for_query as _plan_focal2
            for _it in _flat_items:
                if not isinstance(_it, dict):
                    continue
                try:
                    _cx = float(_it.get("x", 0.5)) * 1080.0
                    _cy = float(_it.get("y", 0.5)) * 1920.0
                    _sm = float(_it.get("size_mult", 1.0) or 1.0)
                except (TypeError, ValueError):
                    continue
                if _it.get("plan_kind") == "hero":
                    _frag2, _w2 = _pv_frag(str(_it.get("plan_key") or ""), _cx, _cy, 0.45 * _sm, rng)
                    if _frag2:
                        parts.append(_frag2)
                        _pv_overlay_drawn.append(
                            f"overlay_drawn:{_it.get('plan_key')}:plan_view:animated_assets")
                else:
                    try:
                        from modules.focal_registry import canonical_query as _canon_q2
                        _dup_canon = _canon_q2(str(_it.get("plan_key") or ""))
                    except Exception:
                        _dup_canon = ""
                    if _dup_canon and _dup_canon in _emitted_canonicals:
                        plan_notes.append(f"plan_view_dropped:{_it.get('plan_key')}:dup_of_recipe_prop")
                        continue
                    _frag2, _src2 = _plan_focal2(str(_it.get("plan_key") or ""), _cx, _cy, 1.05 * _sm)
                    if _src2 == "generic":
                        plan_notes.append(f"plan_view_dropped:{_it.get('plan_key')}:no_flat_fragment")
                    elif _frag2:
                        parts.append(_frag2)
                        _pv_overlay_drawn.append(
                            f"overlay_drawn:{_it.get('plan_key')}:plan_view:animated_assets")
                        _half2 = 105.0 * _sm
                        _gbox2 = (_cx - _half2, _cy - _half2,
                                  _cx + _half2, _cy + _half2)
                        try:
                            _gdb2 = _drawn_fragment_bbox(_frag2)
                            if _gdb2 is not None:
                                _gbox2 = _gdb2
                        except Exception:
                            pass
                        _plan_glyph_boxes.append((_dup_canon or str(_it.get("plan_key") or ""),
                                                  _gbox2))
                    elif str(_src2).startswith("dropped:"):
                        plan_notes.append(f"plan_view_{_src2}:{_it.get('plan_key')}")
        except Exception:
            pass
    # Round 4-A: the flat hero is drawn AFTER the glyphs, so a
    # glyph fully inside its fragment bbox is buried. The fragment
    # is built once here (same rng position as the old call below,
    # so downstream random draws are unchanged); a fully-covered
    # glyph is recorded in the existing plan-view notes channel.
    # The hero is centred by design on a plan view — it is recorded,
    # never moved.
    _plan_hero_frag: Optional[str] = None
    _pv_intent = scene.get("shot_intent") if isinstance(scene.get("shot_intent"), dict) else {}
    _pv_hero = str(_pv_intent.get("hero_prop") or "")
    if _pv_hero:
        from modules.vector_assets import plan_view_fragment as _pv_frag_fn
        _plan_hero_frag, _pv_hero_w = _pv_frag_fn(_pv_hero, 540.0, 740.0, 1.0, rng)
        _hb_pv = _svg_fragment_bbox(_plan_hero_frag) if _plan_hero_frag else None
        if _hb_pv:
            for _gcanon, _gbox in _plan_glyph_boxes:
                if not _gcanon:
                    continue
                _gfrac = _bbox_cover_frac(_gbox, _hb_pv)
                if _gfrac >= 0.999:
                    _reason = f"hero_covers_focal:{_gcanon}:{_gfrac:.2f}"
                    plan_notes.append(_reason)
                    _append_joint_review_reason(scene, _reason)
    if plan_notes:
        parts.append(f'<g data-plan-view-notes="{xml_esc(" | ".join(plan_notes))}"></g>')
    if _arch_skipped:
        parts.append(f'<g data-plan-arch-skipped="{xml_esc(",".join(_arch_skipped))}"></g>')
    intent = scene.get("shot_intent") if isinstance(scene.get("shot_intent"), dict) else {}
    hero_prop = str(intent.get("hero_prop") or "")
    if _plan_hero_frag:
        parts.append(_plan_hero_frag)
        _pv_overlay_drawn.append(f"overlay_drawn:hero:{hero_prop}")
    fx = intent.get("fx") or []
    if "fog" in fx or str(intent.get("mood") or "") == "fog":
        for (mx, my, mrx) in ((240, 420, 300), (820, 700, 340), (300, 1500, 320), (760, 1620, 300)):
            parts.append(f'<ellipse cx="{mx}" cy="{my}" rx="{mrx}" ry="90" fill="#e2e8f0" fill-opacity="0.14"/>')
    # Flat fx: overlay tokens are shot content (a collapsing cave, smoke,
    # ash, green light) and must not vanish just because the camera is
    # above. Each is redrawn LYING FLAT on the ground plane, with the
    # same data-fx marker the side-view builders emit. The collapse
    # closing ring reuses the Round 3 theme-family strip table.
    for tok in _resolve_overlay_fx(scene, intent):
        if tok == "collapse":
            strip = {"water": "#0369a1", "lava": "#7c2d12", "sky": "#94a3b8",
                     "desert": "#a16207", "ruins": "#a16207"}.get(
                         _plan_view_family(theme), "#57534e")
            cracks = ""
            for k in range(7):
                ang = math.radians(k * 51 + rng.randint(-10, 10))
                x1, y1 = 540 + 120 * math.cos(ang), 960 + 95 * math.sin(ang)
                x2, y2 = 540 + 480 * math.cos(ang + 0.15), 960 + 380 * math.sin(ang + 0.15)
                cracks += (f'<polyline points="{x1:.0f},{y1:.0f} {x2:.0f},{y2:.0f}" '
                           f'fill="none" stroke="#1e293b" stroke-width="16" stroke-linecap="round"/>')
            rocks = ""
            for _ in range(8):
                rkx, rky = rng.randint(80, 1000), rng.randint(80, 1840)
                rocks += (f'<polygon points="{rkx},{rky} {rkx + 70},{rky + 30} {rkx + 30},{rky + 70}" '
                          f'fill="#57534e" stroke="{INK}" stroke-width="4" stroke-linejoin="round"/>')
            parts.append(
                f'<g data-fx="collapse">'
                f'<ellipse cx="540" cy="960" rx="500" ry="390" fill="none" stroke="{strip}" stroke-width="34" stroke-opacity="0.85"/>'
                + cracks + rocks +
                f'<ellipse cx="300" cy="500" rx="200" ry="110" fill="#d6d3d1" fill-opacity="0.35"/>'
                f'<ellipse cx="780" cy="1440" rx="220" ry="120" fill="#d6d3d1" fill-opacity="0.35"/>'
                f'</g>')
        elif tok == "black_smoke":
            parts.append(
                '<g data-fx="black_smoke">'
                '<ellipse cx="340" cy="560" rx="260" ry="150" fill="#1e293b" fill-opacity="0.45"/>'
                '<ellipse cx="720" cy="1320" rx="300" ry="170" fill="#0f172a" fill-opacity="0.45"/>'
                '<ellipse cx="540" cy="960" rx="180" ry="110" fill="#334155" fill-opacity="0.4"/>'
                '</g>')
        elif tok == "burn_ash":
            ash = ""
            for _ in range(24):
                ash += (f'<circle cx="{rng.randint(0, 1080)}" cy="{rng.randint(0, 1920)}" '
                        f'r="{rng.randint(4, 10)}" fill="#d6d3d1" fill-opacity="0.6"/>')
            parts.append(f'<g data-fx="burn_ash">{ash}</g>')
        elif tok == "green_glow":
            parts.append(
                '<g data-fx="green_glow">'
                '<ellipse cx="540" cy="960" rx="330" ry="260" fill="#22c55e" fill-opacity="0.25"/>'
                '<ellipse cx="540" cy="960" rx="190" ry="150" fill="#4ade80" fill-opacity="0.3"/>'
                '</g>')
    # Round 6-B: overlay records for this path — flat animated
    # assets actually drawn (collected above) + flat fx actually
    # drawn (read back from the data-fx markers just emitted, so
    # the record can never claim an fx that was not drawn).
    for _fx_tok in sorted(set(re.findall(r'data-fx="([^"]+)"', "\n".join(parts)))):
        _pv_overlay_drawn.append(f"overlay_drawn:fx:{_fx_tok}")
    if _pv_overlay_drawn:
        parts.append(f'<g data-overlay-sources="{xml_esc(" | ".join(_pv_overlay_drawn))}"></g>')
    return _svg_wrap("", "\n".join(parts))


def _ots_disc_svg() -> str:
    """The fixed OTS shoulder-foreground elements, verbatim.

    Both overlay builders paint this identical pair (dark disc +
    shoulder path) after the focals and before the hero. It is a
    helper — not a new drawing — so the paint order change in
    round 9 (carrier re-paint) and the disc-cover measurement in
    world_composer read the SAME geometry from the constants
    below, never a second copy of the numbers.
    """
    return (
        '<circle cx="150" cy="1500" r="430" fill="#0b1220" stroke="#141724" stroke-width="7"/>'
        '<path d="M-80,1920 Q60,1620 420,1700 L540,1920 Z" fill="#0b1220" stroke="#141724" stroke-width="6"/>'
    )


# OTS shoulder-disc geometry (design coordinates, 1080x1920). The
# circle is convex and the shoulder path is a convex quad, so the
# union test below is exact for the gate's grid samples.
_OTS_DISC_CIRCLE = (150.0, 1500.0, 430.0)
_OTS_SHOULDER_POLY = ((-80.0, 1920.0), (60.0, 1620.0),
                      (420.0, 1700.0), (540.0, 1920.0))


def _ots_disc_covers_point(x: float, y: float) -> bool:
    """True when a design point lies under the OTS shoulder disc."""
    _cx, _cy, _r = _OTS_DISC_CIRCLE
    if (x - _cx) ** 2 + (y - _cy) ** 2 <= _r ** 2:
        return True
    # Point-in-convex-quad for the shoulder path (its Q control point
    # is approximated by the straight top edge, as the painter draws
    # it: the gate only needs the covered/visible decision, and the
    # straight edge is the conservative (larger-cover) reading).
    _poly = _OTS_SHOULDER_POLY
    _inside = False
    _j = len(_poly) - 1
    for _i in range(len(_poly)):
        _xi, _yi = _poly[_i]
        _xj, _yj = _poly[_j]
        if ((_yi > y) != (_yj > y)) and (
                x < (_xj - _xi) * (y - _yi) / (_yj - _yi) + _xi):
            _inside = not _inside
        _j = _i
    return _inside


def _ots_disc_cover_frac(bbox, samples: int = 13) -> float:
    """Fraction of a bbox (design coords) covered by the OTS disc.

    Deterministic grid sample; a bbox whose every sample is covered
    is fully hidden by the disc. Used as the re-paint gate (a
    partially covered focal must NOT be re-drawn: its visible part
    would double) and by the world_composer disc-cover record.
    Never raises: on a bad bbox the answer is 0.0 (no re-paint).
    """
    try:
        _x0, _y0, _x1, _y1 = (float(v) for v in bbox)
        if _x1 <= _x0 or _y1 <= _y0:
            return 0.0
        _hits = 0
        _tot = 0
        for _i in range(samples):
            for _j in range(samples):
                _x = _x0 + (_i + 0.5) / samples * (_x1 - _x0)
                _y = _y0 + (_j + 0.5) / samples * (_y1 - _y0)
                _tot += 1
                if _ots_disc_covers_point(_x, _y):
                    _hits += 1
        return _hits / _tot if _tot else 0.0
    except Exception:
        return 0.0


def _r9_carrier_query_from_reasons(reasons) -> tuple[str, str]:
    """(carrier query, primary asset) from a carrier-transfer reason.

    The R8-INT transfer records exactly one structured reason per
    shot (``primary_carrier_prominence_enforced:<carrier>:...:
    for_primary=<primary>`` or the ``..._unmet`` twin when the bar
    stays unmet). Parsing that record — not re-deriving the carrier
    by a second rule — keeps the re-paint target identical to the
    enforcement target. Returns ("", "") when no such reason exists.
    Never raises.
    """
    try:
        for _r in (reasons or []):
            if not isinstance(_r, str):
                continue
            for _prefix in ("primary_carrier_prominence_enforced:",
                            "primary_carrier_prominence_unmet:"):
                if _r.startswith(_prefix):
                    _rest = _r[len(_prefix):]
                    _query = _rest.split(":", 1)[0].strip()
                    _primary = ""
                    _m = _rest.rsplit("for_primary=", 1)
                    if len(_m) == 2:
                        _primary = _m[1].strip().split(":")[0].split()[0]
                    return _query, _primary
    except Exception:
        pass
    return "", ""


def _r9_carrier_repaint_group(entry: dict) -> str:
    """Wrap a carrier fragment for its re-paint above the OTS disc.

    The fragment string is the EXACT string the focal draw already
    resolved (same resolve call, same slot/scale) — re-emitted
    verbatim, never re-resolved at a new position — so the re-paint
    cannot ghost or drift from the hidden original. The group
    carries the repaint record in the data-carrier-repaint channel
    (query, slot@scale, primary served), visible to QA extraction
    without touching the scene's review channel.
    """
    _q = str(entry.get("query") or "")
    _slot = str(entry.get("slot") or "")
    try:
        _sc = float(entry.get("scale") or 1.15)
    except (TypeError, ValueError):
        _sc = 1.15
    _label = f"{_q}:{_slot}@{_sc:g}"
    if entry.get("for_primary"):
        _label += f":for_primary={entry['for_primary']}"
    return (f'<g data-carrier-repaint="{xml_esc(_label)}">'
            f"{entry.get('fragment') or ''}</g>")


def _bg_object_overlay(scene: dict, floor_y: int = 1460,
                       preset_occluders=None,
                       entries_out: Optional[list] = None,
                       carrier_out: Optional[list] = None) -> str:
    """Midground objects from bg_description for no-recipe backdrops.

    Fix-6 Stream B: shots with no world_recipe (preset painter /
    shot-intent hero) used to skip reconcile entirely, so the objects
    named in bg_description never took shape. This runs the SAME
    shared helper the recipe path uses
    (``focal_props_for_description``) and draws the props behind the
    hero at their reconcile slots. A prop that duplicates the hero
    is suppressed with a reason (the render-time dedup decision);
    a prop no fragment or Iconify icon can draw is dropped with a
    reason instead of an indeterminate placeholder square. Reasons
    ride in ``data-bg-object-notes`` so QA extraction can see them
    without mutating the scene.

    Round 4-A joint visibility: a prop whose slot box is buried
    (>=50% covered) by a preset backdrop mass, the design-time
    actor box, or an already-placed focal is retried at the other
    reconcile slots and kept at the least-covered one when that
    brings it under half covered (``focal_moved``); otherwise it
    stays at its slot with a ``focal_covered`` reason. The hero
    bbox is deliberately NOT a retry occluder here — the hero
    moves for the focal (solve_hero_placement), so counting it
    would move both sides at once. Final drawn bboxes are appended
    to ``entries_out`` when given, so the hero builder places
    against the focal positions actually drawn. ``carrier_out``
    (Round 9) collects the carrier fragment for OTS re-paint: the
    one fragment the loop resolved for the carrier named by the
    reconcile record, only when the OTS disc covers its drawn bbox
    almost entirely (see the capture site in the loop).
    """
    # Until-round-2: NO early return on an empty bg_description. The
    # shared reconcile consumes the scene diagram even with no prose
    # (focal_props_for_description's contract), so a diagram-only
    # scene still draws its objects on the preset path. With no
    # diagram and no prose, reconcile yields no props and the tail
    # guard below still returns "".
    try:
        from modules.world_composer import focal_props_for_description as _fpd, _resolve_prop_slot_xy as _slot_xy
        from modules.focal_registry import canonical_query as _cq, resolve_focal_fragment as _rff
        props, reasons = _fpd(scene)
    except Exception:
        return ""
    # DRAWPATH-INT (integration fix 7): paint in depth order, like
    # compile_world_recipe_to_svg (stable sort by layer rank, then
    # depth). The overlay previously painted kept order, in which
    # authored spec props are appended in spec order (foreground
    # first) — so background spec props painted AFTER (on top of)
    # foreground spec props: on the golden S02 frame, sorting
    # changes 8.4% of pixels (mean absdiff 4.22, fresh-process
    # probe), i.e. background ink was wrongly covering foreground
    # ink. Scope is deliberately narrow: only scenes carrying an
    # AUTHORED shot_spec (non-empty objects[], not the
    # render-derived copy) are reordered. No-spec and render-derived
    # scenes keep their exact old order (byte-identical guard).
    _spec7 = scene.get("shot_spec") if isinstance(scene, dict) else None
    if (isinstance(_spec7, dict) and isinstance(_spec7.get("objects"), list)
            and len(_spec7["objects"]) > 0
            and scene.get("_shot_spec_source") != "render_derived"):
        try:
            from modules.world_composer import (
                _LAYER_RANK as _rank7, _kept_prop_depth as _kpd7,
                _kept_prop_layer as _kpl7)
            props = sorted(
                props,
                key=lambda fp: (_rank7.get(_kpl7(fp, floor_y), 2),
                                _kpd7(fp, floor_y)))
        except Exception:
            pass
    # Round 9: the carrier whose prominence the R8-INT transfer
    # enforced (if any) is named by the reconcile record. Its
    # fragment is captured below, in the same draw loop that draws
    # it the first time, for re-paint above the OTS disc by the
    # OTS builders. No second derivation runs here.
    _carrier_query, _carrier_primary = _r9_carrier_query_from_reasons(reasons)
    intent = scene.get("shot_intent") if isinstance(scene.get("shot_intent"), dict) else {}
    hero_prop = str(intent.get("hero_prop") or "")
    decision = _dedup_decision(hero_prop, str(intent.get("subject") or ""), list(intent.get("fx") or []))
    # Round 4-A retry occluders: preset masses + design-time actor box.
    _retry_occs = _normalise_joint_occluders(preset_occluders)
    try:
        from modules.cartoon_engine import actor_box_from_xy as _ab_fn, design_actor_anchor as _anchor_fn
        _sx0 = float(scene.get("stickman_x", 0.5)); _sy0 = float(scene.get("stickman_y", 0.67))
        _ax, _ay, _ss = _anchor_fn(scene, _sx0, _sy0)
        _retry_occs.append({"bbox": _ab_fn(_ax * 1080.0, _ay * 1920.0, _ss,
                                           str(scene.get("stickman_anim") or ""), core=True),
                            "label": "actor", "query": "", "canonical": "", "kind": "actor"})
    except Exception:
        pass
    _entries_by_query: dict[str, list] = {}
    for _e in _joint_focal_bboxes(scene, floor_y, apply_dedup=True):
        _entries_by_query.setdefault(_e["query"], []).append(_e)
    _placed: list[tuple] = []
    # Round 6-B primary prominence (SHOT_SPEC_DESIGN.md §8): the
    # shot_spec primary is the single largest / eye-leading object.
    # Supports never scale larger than it (clamped below, only when
    # the primary is itself drawn by this overlay); a primary that
    # ends up covered or cropped is recorded + flagged for review,
    # never shrunk or hidden here. Matching is by normalized asset
    # key (scene_architect._norm_asset_key). R6-A/int6: the
    # pre-existing props[:4] slice is GONE — reconcile already
    # enforces the per-layer caps (FG/MG/BG/sky <= 4, total <= 10,
    # diagram/support exempt, drops recorded), so this overlay
    # draws ALL kept props; a primary among them is drawn here,
    # and the primary_capped record below can no longer fire from
    # slicing (it is kept for the record vocabulary only).
    _primary_key = ""
    _primary_scale: Optional[float] = None
    _keepout_band: Optional[tuple[float, float]] = None
    _primary_obj = None
    _nak_ov = None
    try:
        from modules.scene_architect import (
            shot_spec_primary as _ssp_ov, _norm_asset_key as _nak_ov,
            primary_keepout_band as _pkb_ov)
        _primary_obj = _ssp_ov(scene)
        if _primary_obj:
            _primary_key = _nak_ov(_primary_obj.get("asset"))
            _keepout_band = _pkb_ov(scene)
    except Exception:
        _primary_obj = None
        _nak_ov = None
    # The clamp reference is the primary's EFFECTIVE scale in this
    # overlay — the reconcile prop scale it is actually drawn at —
    # not the spec's declared scale, which reconcile may not use.
    # (A support clamped to the declared scale could still end up
    # drawn larger than the primary.) Falls back to the declared
    # scale only when the primary has no prop here (in which case
    # no clamping happens anyway — see _primary_drawn_here).
    if _primary_obj is not None and _nak_ov is not None:
        try:
            _primary_scale = float(_primary_obj.get("scale") or 1.0)
        except (TypeError, ValueError):
            _primary_scale = None
        for _fp0 in props:
            if isinstance(_fp0, dict) and _nak_ov(_fp0.get("query")) == _primary_key:
                try:
                    _primary_scale = max(0.5, min(2.6, float(_fp0.get("scale") or 1.15)))
                except (TypeError, ValueError):
                    pass
                break
    _primary_in_props = _primary_drawn_here = False
    if _nak_ov is not None and _primary_key:
        try:
            _primary_in_props = any(
                isinstance(_fp, dict) and _nak_ov(_fp.get("query")) == _primary_key
                for _fp in props)
            # R8-INT: "drawn here" must mean drawn BY THIS OVERLAY.
            # A primary prop the render-time dedup suppresses (the
            # hero draws the same subject, skipped two lines below
            # in the draw loop) is not drawn here, even though it
            # sits in ``props``: counting it as drawn clamped every
            # support/carrier to the primary prop's scale — the
            # carrier-transfer budget in reconcile (R8-INT) was
            # silently re-clamped to 1.15 here. The hero_prop
            # canonical skip in the draw loop is excluded the same
            # way. When the primary is not drawn here, neither the
            # support clamp nor the keep-out check applies, and the
            # pre-existing ``primary_capped`` record fires, naming
            # the hero-drawn primary.
            _primary_drawn_here = any(
                isinstance(_fp, dict) and _nak_ov(_fp.get("query")) == _primary_key
                and not (decision and _focal_suppressed(_fp, decision))
                and not (hero_prop and _cq(str(_fp.get("query") or ""))
                         and _cq(str(_fp.get("query") or "")) == _cq(hero_prop))
                for _fp in props)
        except Exception:
            _primary_in_props = _primary_drawn_here = False
    if _primary_in_props and not _primary_drawn_here:
        reasons.append(f"primary_capped:{_primary_obj.get('asset')}")

    def _cover_of(_b: tuple) -> tuple[float, float, str]:
        """(hard cover, actor cover, kinds).

        Hard cover is the worst cover by a preset mass or an
        already-placed focal — solid geometry the focal cannot be
        seen through. The actor box is reported separately: a
        stickman is thin inside its core box (and the runtime
        solver moves it), so its bbox cover must never veto a
        move out of a solid mass, but it still breaks ties and
        is named in the recorded reason.
        """
        _hard, _actor, _kinds = 0.0, 0.0, []
        for _o in list(_retry_occs) + [{"bbox": _p, "kind": "focal"} for _p in _placed]:
            _c = _occluder_cover_frac(_b, _o)
            if _o["kind"] == "actor":
                _actor = max(_actor, _c)
            elif _c > _hard:
                _hard = _c
            if _c >= 0.25 and _o["kind"] not in _kinds:
                _kinds.append(_o["kind"])
        return _hard, _actor, ",".join(_kinds)

    drawn: list[str] = []
    queries: list[str] = []
    # R6-A/int6: draw ALL kept props (caps already enforced +
    # recorded by reconcile); the old props[:4] silently cut
    # props 5+ with no record.
    for fp in props:
        if not isinstance(fp, dict):
            continue
        q = str(fp.get("query") or "").strip()
        if not q:
            continue
        if decision and _focal_suppressed(fp, decision):
            reasons.append(f"bg_object_hero_dup:{q}")
            continue
        if hero_prop and _cq(q) and _cq(q) == _cq(hero_prop):
            reasons.append(f"bg_object_hero_dup:{q}")
            continue
        slot_name = str(fp.get("slot") or "right_floor")
        px, py = _slot_xy(slot_name, floor_y)
        try:
            sc_f = max(0.5, min(2.6, float(fp.get("scale") or 1.15)))
        except (TypeError, ValueError):
            sc_f = 1.15
        _is_primary_fp = bool(_primary_key) and _nak_ov is not None and _nak_ov(q) == _primary_key
        if (not _is_primary_fp and _primary_scale is not None
                and _primary_drawn_here):
            # Support scale never exceeds the primary's scale.
            sc_f = min(sc_f, max(0.5, _primary_scale))
        _entry = None
        _cands = _entries_by_query.get(q) or []
        if _cands:
            _entry = dict(_cands.pop(0))
        if _entry is not None:
            _canon = _entry["canonical"]
            _orig_slot = str(_entry.get("slot") or slot_name)
            _orig_box = _entry["bbox"]
            _orig_hard, _orig_actor, _orig_kinds = _cover_of(_orig_box)
            if _orig_hard >= 0.50:
                _best_slot, _best_box, _best_hard, _best_actor = (
                    _orig_slot, _orig_box, _orig_hard, _orig_actor)
                for _alt in ("back_wall_left", "back_wall_right", "center_back",
                             "left_floor", "right_floor"):
                    if _alt == _orig_slot:
                        continue
                    _apx, _apy = _slot_xy(_alt, floor_y)
                    _hw = (_orig_box[2] - _orig_box[0]) / 2.0
                    _hh = (_orig_box[3] - _orig_box[1]) / 2.0
                    _abox = (_apx * 1080.0 - _hw, _apy * 1920.0 - _hh,
                             _apx * 1080.0 + _hw, _apy * 1920.0 + _hh)
                    _ah, _aa, _ak = _cover_of(_abox)
                    if (_ah <= 0.50 and _ah <= _orig_hard - 0.25
                            and (_ah, _aa) < (_best_hard, _best_actor)):
                        _best_slot, _best_box, _best_hard, _best_actor = _alt, _abox, _ah, _aa
                if _best_slot != _orig_slot:
                    _reason = (f"focal_moved:{_canon}:{_orig_slot}->{_best_slot}:"
                               f"{_orig_hard:.2f}->{_best_hard:.2f}")
                    reasons.append(_reason)
                    _append_joint_review_reason(scene, _reason)
                    slot_name = _best_slot
                    px, py = _slot_xy(slot_name, floor_y)
                    _entry = dict(_entry, bbox=_best_box, slot=_best_slot)
                else:
                    _reason = f"focal_covered:{_canon}:{_orig_hard:.2f}:{_orig_kinds or 'occluder'}"
                    reasons.append(_reason)
                    _append_joint_review_reason(scene, _reason)
        # Round 6-B: single resolve order (registry -> library ->
        # painter) with a recorded source per object; the old
        # focal_registry call (with its runtime Iconify fallback)
        # is kept only if scene_architect cannot be imported.
        try:
            from modules.scene_architect import resolve_scene_object_fragment as _r6b_res_ov
            g_xml, _src = _r6b_res_ov(q, px, py, size_px=210.0 * sc_f,
                                      flip_x=bool(fp.get("flip_x", False)))
        except Exception:
            g_xml, _src = _rff(q, px, py, size_px=210.0 * sc_f, flip_x=bool(fp.get("flip_x", False)))
            _src = "registry" if _src == "hand_drawn" else str(_src)
        if not g_xml and fp.get("from_shot_spec"):
            # DRAWPATh-A + stream E follow-up, spec props only:
            # exact-key painter fallback (clouds / smoke have no
            # canonical; the other painter_unreachable canonicals
            # never reach the resolver's painter step), then the
            # Iconify fallback for queries no painter owns (e.g.
            # a car). Order stays registry -> library -> painter
            # -> Iconify; non-spec props keep the exact old path,
            # so scenes without a spec render byte-identically.
            try:
                from modules.world_composer import (
                    _spec_painter_fallback_fragment as _spec_paint_fb)
                _pp_ov = fp.get("painter_params") if isinstance(fp.get("painter_params"), dict) else None
                g_xml, _src = _spec_paint_fb(
                    q, px, py, size_px=210.0 * sc_f, flip_x=bool(fp.get("flip_x", False)),
                    painter_params=_pp_ov, width_px=fp.get("width_px"), height_px=fp.get("height_px"))
            except Exception:
                g_xml, _src = "", "unresolved"
            if not g_xml:
                g_xml, _src = _rff(q, px, py, size_px=210.0 * sc_f, flip_x=bool(fp.get("flip_x", False)))
                _src = "registry" if _src == "hand_drawn" else str(_src)
        reasons.append(f"resolve_source:{q}:{_src}")
        if g_xml:
            drawn.append(g_xml)
            queries.append(q)
            # Drawn bbox for the primary / keep-out checks below
            # (slot box only when nothing measurable was drawn).
            _slot_box = (px * 1080.0 - 105.0 * sc_f, py * 1920.0 - 105.0 * sc_f,
                         px * 1080.0 + 105.0 * sc_f, py * 1920.0 + 105.0 * sc_f)
            _drawn_box = _slot_box
            try:
                _dbx, _recx = _measured_fragment_bbox(g_xml, asset=q, source=_src)
                if _recx:
                    reasons.append(_recx)
                if _dbx is not None:
                    _drawn_box = _dbx
            except Exception:
                pass
            # Round 9 carrier capture: the fragment just resolved is
            # the carrier's one true drawing. It is handed to the
            # OTS builder ONLY when the shoulder disc covers it
            # almost entirely (>=0.95 of its drawn bbox) — a
            # partially covered focal keeps its single drawing, so
            # no visible part can ever be drawn twice at an offset.
            if (carrier_out is not None and _carrier_query
                    and q == _carrier_query):
                try:
                    if _ots_disc_cover_frac(_drawn_box) >= 0.95:
                        carrier_out.append({
                            "query": q, "fragment": g_xml,
                            "bbox": _drawn_box, "slot": slot_name,
                            "scale": sc_f, "for_primary": _carrier_primary,
                        })
                except Exception:
                    pass
            if _is_primary_fp:
                _hard_p, _actor_p, _kinds_p = _cover_of(_drawn_box)
                if _hard_p >= 0.50:
                    _reason = f"primary_covered:{q}:{_hard_p:.2f}:{_kinds_p or 'occluder'}"
                    reasons.append(_reason)
                    _append_joint_review_reason(scene, _reason)
                _bx0 = max(0.0, _drawn_box[0]); _by0 = max(0.0, _drawn_box[1])
                _bx1 = min(1080.0, _drawn_box[2]); _by1 = min(1920.0, _drawn_box[3])
                _area_b = max(0.0, (_drawn_box[2] - _drawn_box[0])) * max(0.0, (_drawn_box[3] - _drawn_box[1]))
                _vis = (max(0.0, _bx1 - _bx0) * max(0.0, _by1 - _by0) / _area_b) if _area_b > 0 else 0.0
                if _vis <= 0.0:
                    _reason = f"primary_cropped:{q}"
                    reasons.append(_reason)
                    _append_joint_review_reason(scene, _reason)
                elif _vis < 1.0:
                    reasons.append(f"primary_crop_edge:{q}:{_vis:.2f}")
            elif _keepout_band is not None and _primary_drawn_here:
                _cx_box = (_drawn_box[0] + _drawn_box[2]) / 2.0
                if _keepout_band[0] <= _cx_box <= _keepout_band[1] and sc_f > 1.0:
                    reasons.append(f"primary_keepout:{q}")
            if _entry is not None:
                if entries_out is not None:
                    entries_out.append(_entry)
                _placed.append(_entry["bbox"])
            else:
                _placed.append(_slot_box)
        else:
            reasons.append(f"bg_object_undrawn:{q}:no_resolve_source")
            if _is_primary_fp:
                _reason = f"primary_undrawn:{q}"
                reasons.append(_reason)
                _append_joint_review_reason(scene, _reason)
    if not drawn and not reasons:
        return ""
    notes = f' data-bg-object-notes="{xml_esc(" | ".join(reasons))}"' if reasons else ""
    inner = "\n".join(drawn)
    return (f'<g data-bg-objects="{xml_esc(", ".join(queries))}"{notes}>\n{inner}\n</g>')


def _r9_recipe_carrier_repaint(scene: dict, base_svg: str) -> list:
    """Carrier re-paint entries for the recipe-overlay path (Round 9).

    The recipe compiler already drew the focals into ``base_svg``
    from the reconciled recipe. This helper re-runs that SAME
    reconcile (pure: neither recipe nor scene is mutated) to find
    the carrier the record names, re-resolves its fragment with
    the compiler's own call (focal_registry, same slot/scale/
    painter parameters, same horizon), and returns it ONLY when
    the resolved fragment occurs VERBATIM in ``base_svg`` — proof
    the geometry matches the drawing the compiler actually made
    — and the disc covers its drawn bbox almost entirely. Any
    mismatch fails closed with no re-paint: a re-paint at even
    slightly wrong geometry would double-draw a visible focal.
    Never raises.
    """
    try:
        _recipe = scene.get("world_recipe")
        if not isinstance(_recipe, dict):
            return []
        from modules.world_composer import (
            reconcile_recipe_with_description as _reconcile,
            resolve_camera_horizon_y as _hy_fn,
            _resolve_prop_slot_xy as _slot_xy,
        )
        from modules.focal_registry import resolve_focal_fragment as _rff
        from modules import scene_architect as _sa
        _rc, _reasons = _reconcile(_recipe, scene)
        _query, _primary = _r9_carrier_query_from_reasons(_reasons)
        if not _query:
            return []
        _fp = None
        for _cand in (_rc.get("focal_props") or []):
            if isinstance(_cand, dict) and str(_cand.get("query") or "").strip() == _query:
                _fp = _cand
                break
        if _fp is None:
            return []
        _shell = str(_rc.get("shell") or "outdoor_open").lower()
        _hy = _hy_fn(str(scene.get("shot_type") or "medium").lower(), _shell)
        _slot = str(_fp.get("slot") or "right_floor")
        # Compiler ceiling rule, verbatim (compile_world_recipe_to_
        # svg): a ceiling slot has no ceiling outdoors and is
        # remapped to center_back unless the prop is a sky asset.
        if _shell in ("outdoor_open", "elevated_deck") and _slot.strip().lower() in ("ceiling_center", "top_center"):
            if not any(_k in _query.lower() for _k in ("cloud", "bird", "seagull", "sun", "moon", "star", "kite", "airplane")):
                _slot = "center_back"
        _px, _py = _slot_xy(_slot, _hy)
        try:
            _sc = max(0.5, min(2.6, float(_fp.get("scale") or 1.15)))
        except (TypeError, ValueError):
            _sc = 1.15
        _kwargs = {"flip_x": bool(_fp.get("flip_x", False)),
                   "embed_fn": _sa.embed_iconify_into_svg}
        _pp = _fp.get("painter_params")
        if isinstance(_pp, dict):
            _kwargs["painter_params"] = _pp
        _w, _h = _fp.get("width_px"), _fp.get("height_px")
        if _w is not None and _h is not None:
            try:
                _kwargs["width_px"] = float(_w)
                _kwargs["height_px"] = float(_h)
            except (TypeError, ValueError):
                pass
        _frag, _src = _rff(_query, _px, _py, size_px=210.0 * _sc, **_kwargs)
        if not _frag or _frag not in base_svg:
            return []
        try:
            _dbx, _recx = _measured_fragment_bbox(_frag, asset=_query, source=_src)
        except Exception:
            _dbx = None
        if _dbx is None:
            _dbx = (_px * 1080.0 - 105.0 * _sc, _py * 1920.0 - 105.0 * _sc,
                    _px * 1080.0 + 105.0 * _sc, _py * 1920.0 + 105.0 * _sc)
        if _ots_disc_cover_frac(_dbx) < 0.95:
            return []
        return [{"query": _query, "fragment": _frag, "bbox": _dbx,
                 "slot": _slot, "scale": _sc, "for_primary": _primary}]
    except Exception:
        return []


def _build_recipe_hero_overlay(scene: dict, base_svg: str, mood: str, rng: random.Random) -> str:
    """Phase 7: overlay the shot-intent hero onto an explicit recipe backdrop.

    The recipe SVG is rendered unchanged first; the hero (via
    ``_hero_fragment``, so the ``data-hero`` QA marker is present) is
    inserted before the single closing ``</svg>`` — above the vignette —
    using the same placement/scale logic as :func:`_build_shot_intent_svg`
    (closeup/macro centred and large, top_down centred, low_angle large
    from below, thirds offset by ``shot_type``, silhouette dark veil +
    rim glow behind the hero, OTS foreground shoulder). Fog is left to
    the recipe; only the lightning ``flash`` effect is drawn here.

    Phase 8: full-frame fx overlays (black_smoke / collapse / burn_ash /
    green_glow) are drawn too, so an fx-only shot (no hero_prop) still
    gets its overlay instead of the untouched recipe. The dark veil is
    strengthened ONLY for dark/backlit moods and monster/entity heroes
    (0.72); golden/epic shots and the neutral-mood eyes silhouette keep
    the old 0.42 so their framing is not crushed. Deterministic: ``rng``
    is seeded from the scene.

    Architecture (Stream B): every pre-hero atmosphere fragment on this
    path — flash bolt + halo, closeup dim, veil + rim, green glow —
    comes from the single :func:`_atmosphere_layer` pass below. Fog is
    left to the recipe, as before.
    """
    intent = scene.get("shot_intent") if isinstance(scene.get("shot_intent"), dict) else {}
    hero_prop = str(intent.get("hero_prop") or "")
    # No structured intent at all (including an empty intent dict): the
    # recipe SVG is returned untouched, byte-identical. In particular the
    # narration fallback in _resolve_overlay_fx must NOT fire here —
    # "green lights" / "burns away" in a narration is not a shot intent.
    if not intent:
        return base_svg
    overlay_fx = _resolve_overlay_fx(scene, intent)
    if (not hero_prop and not overlay_fx) or "</svg>" not in base_svg:
        return base_svg
    framing = str(intent.get("framing") or "medium")
    intent_mood = str(intent.get("mood") or "neutral")
    subject = str(intent.get("subject") or "")
    fx = intent.get("fx") or []
    shot_type = str(scene.get("shot_type") or "medium").lower()

    # Stream C: single placement rule (initial position + bbox solver).
    # Round 4-A: the hero is placed against the focal bboxes the
    # recipe compiler already drew into the base SVG.
    _vis_notes: list[str] = []
    _focal_occs: list[dict] = []
    if hero_prop:
        _focal_occs = _joint_focal_bboxes(scene)
    hero_cx, hero_cy, hero_s = _hero_placement(scene, framing, shot_type, hero_prop,
                                               occluders=_focal_occs, notes=_vis_notes)

    anchor: Optional[tuple[float, float]] = None
    try:
        anchor = (float(scene.get("stickman_x", 0.5)) * 1080.0, float(scene.get("stickman_y", 0.67)) * 1920.0)
    except (TypeError, ValueError):
        anchor = None

    parts: list[str] = []
    # Single atmosphere pass (Stream B): flash bolt + halo, closeup dim,
    # veil + rim circle, dark veil, pre-hero green glow — in the fixed
    # order of _atmosphere_layer. Fog stays with the recipe (no fog flag).
    # Fidelity Round 5: flash bolt clear of the actor's head (anchor x
    # is the design head x in stage coordinates).
    _atm = _atmosphere_layer(
        framing=framing, intent_mood=intent_mood, subject=subject,
        hero_prop=hero_prop, hero_cx=hero_cx, hero_cy=hero_cy,
        flash="flash" in fx,
        head_x=anchor[0] if anchor else _head_x_from_scene(scene),
        strong_veil=_is_strong_veil(intent_mood, hero_prop, subject),
        dark_veil=(framing != "silhouette" and intent_mood in ("dark", "backlit")),
        green_glow="green_glow" in overlay_fx,
        lightning=_scene_has_lightning_evidence(scene), rng=rng)
    if _atm:
        parts.append(_atm)
    # Round 6-B atmosphere record: _atmosphere_layer above is the
    # ONE backlight pass for this shot (ATMOSPHERE_ORDER). The
    # empty marker lets the contract count passes; it draws
    # nothing. The PIL-side stages (rim / scene_vfx / physics in
    # cartoon_engine) are stream C's junction — they must read
    # atmosphere_order() / _intent_fog_drawn and never re-apply a
    # wash this pass already drew. _hero_fragment / _fx_fragment
    # below add no wash of their own (pinned).
    parts.append('<g data-atmosphere-pass="backlight:single"></g>')
    # OTS shoulder foreground BEFORE the hero: it must cover the
    # background/focal layers below, but never the hero above it.
    # (Fixed geometry/colour; only the paint order changed.)
    if framing == "ots":
        parts.append(_ots_disc_svg())
        # Round 9: a carrier the reconcile record enforced is
        # re-painted verbatim ABOVE the disc, BELOW the hero. The
        # disc would otherwise hide the carrier's whole slot at
        # every enforced scale (round-8 integration finding).
        for _cr in _r9_recipe_carrier_repaint(scene, base_svg):
            parts.append(_r9_carrier_repaint_group(_cr))
    if hero_prop:
        frag, _hero_w = _hero_fragment(hero_prop, hero_cx, hero_cy, hero_s, rng, anchor=anchor)
        parts.append(frag)
    for tok in ("black_smoke", "collapse", "burn_ash"):
        if tok in overlay_fx:
            parts.append(_fx_fragment(tok, rng, theme=str(scene.get("world_theme") or ""), framing=framing))
    # Round 6-B overlay records (golden #3): every overlay this
    # builder pastes — hero + fx — carries its source, in the
    # data-overlay-sources channel the contract reads. GFX /
    # animated_assets pasted by the PIL stage are recorded at the
    # build_scene_svg handoff (same channel); see that function.
    _ov_recs = []
    if hero_prop:
        _ov_recs.append(f"overlay_drawn:hero:{hero_prop}")
    for _tok in ("black_smoke", "collapse", "burn_ash"):
        if _tok in overlay_fx:
            _ov_recs.append(f"overlay_drawn:fx:{_tok}")
    if _ov_recs:
        parts.append(f'<g data-overlay-sources="{xml_esc(" | ".join(_ov_recs))}"></g>')
    # Round 4-A: visibility decisions ride the existing
    # data-bg-object-notes channel (and the scene's existing
    # review_reasons list, when one exists) — no new channel.
    if _vis_notes:
        parts.append(f'<g data-bg-object-notes="{xml_esc(" | ".join(_vis_notes))}"></g>')
        for _r in _vis_notes:
            _append_joint_review_reason(scene, _r)

    idx = base_svg.rfind("</svg>")
    return base_svg[:idx] + "\n".join(parts) + "\n</svg>" + base_svg[idx + len("</svg>"):]


def _build_shot_intent_svg(scene: dict, theme: str, mood: str, rng: random.Random) -> str:
    """Compose a 3-layer scene around the shot intent's hero prop.

    Branches: closeup_face / macro_prop / top_down / low_angle / wide_hero
    (+ OTS foreground shoulder). Reuses the existing sky painter, the
    texture_kit filter defs + haze overlay, and the standard _svg_wrap
    vignette — no new dependency.
    """
    intent = scene.get("shot_intent") or {}
    framing = str(intent.get("framing") or "medium")
    hero_prop = str(intent.get("hero_prop") or "")
    intent_mood = str(intent.get("mood") or "neutral")
    fx = intent.get("fx") or []
    shot_type = str(scene.get("shot_type") or "medium").lower()

    sky_mood = {"storm": "storm_overcast", "fog": "storm_overcast", "dark": "starry_night",
                "golden": "golden_sunset", "backlit": "starry_night"}.get(intent_mood)
    if not sky_mood:
        sky_mood = mood
    top_s, mid_s, bot_s, is_dark = _sky_palette(sky_mood)
    sky_defs = f'<linearGradient id="skyG" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="{top_s}"/><stop offset="56%" stop-color="{mid_s}"/><stop offset="100%" stop-color="{bot_s}"/></linearGradient>'

    if framing == "top_down":
        floor_y = 1920
    elif framing == "low_angle":
        floor_y = 1650
    elif framing in ("closeup", "macro"):
        floor_y = 1460
    else:
        floor_y = 1425

    # Fidelity Round 5: head x for bolt placement (sky storm bolt below
    # and the flash bolt must both stay clear of the actor's head).
    _head_x = _head_x_from_scene(scene)
    parts: list[str] = []
    _focal_entries: list[dict] = []
    if framing == "top_down":
        # Stream A: direct callers get the same plan-view compiler as
        # _build_scene_svg_core (which intercepts top-down first, so
        # this branch is normally unreachable through the core).
        return _build_plan_view_svg(scene, theme, mood, rng)
    else:
        # Until-round-2: one sun per sky — suppress the painter's
        # disc when the reconciled focal props drawn later in this
        # function (via _bg_object_overlay) include a sun, from the
        # diagram, the prose, or an explicit prop. Never raises: on
        # any error the disc stays, as before.
        try:
            from modules.world_composer import scene_has_drawn_celestial as _has_drawn_sun
            _skip_celestial = _has_drawn_sun(scene)
        except Exception:
            _skip_celestial = False
        parts.append(_svg_sky_v2(sky_mood, rng, floor_y, theme=theme, head_x=_head_x,
                                 lightning=_scene_has_lightning_evidence(scene),
                                 skip_celestial=_skip_celestial))
        # Midground horizon: sea band + distant silhouette for sea subjects.
        if intent.get("subject") in ("ship", "island", "chest", "dust", "general"):
            parts.append(f'<path d="M0,{floor_y - 170} Q270,{floor_y - 230} 540,{floor_y - 160} T1080,{floor_y - 180} L1080,{floor_y} L0,{floor_y} Z" fill="#155e75" stroke="{INK}" stroke-width="4"/>')
            parts.append(f'<path d="M0,{floor_y - 120} Q360,{floor_y - 170} 720,{floor_y - 110} T1080,{floor_y - 130}" fill="none" stroke="#e0f2fe" stroke-width="6" stroke-opacity="0.55"/>')
            if intent.get("subject") == "island":
                parts.append(f'<polygon points="120,{floor_y - 170} 220,{floor_y - 330} 330,{floor_y - 190} 430,{floor_y - 170}" fill="#334155" stroke="{INK}" stroke-width="4"/>')
                parts.append(f'<polygon points="700,{floor_y - 170} 810,{floor_y - 300} 930,{floor_y - 170}" fill="#1e293b" stroke="{INK}" stroke-width="4"/>')
        ground_col = "#e7c27a" if theme == "nature_park" else ("#78716c" if theme == "steampunk_city" else ("#1e293b" if is_dark else "#94a3b8"))
        parts.append(f'<rect x="0" y="{floor_y}" width="1080" height="{1920 - floor_y}" fill="{ground_col}" stroke="{INK}" stroke-width="6"/>')
        parts.append(f'<line x1="0" y1="{floor_y}" x2="1080" y2="{floor_y}" stroke="{INK}" stroke-width="6"/>')
        # Fix-6 Stream B: bg_description objects on the no-recipe
        # path, behind the hero, via the shared reconcile helper.
        # Round 4-A: the overlay reports the bboxes it actually drew
        # (after any slot retry) so the hero places against them.
        _focal_entries: list[dict] = []
        _carrier_frags: list[dict] = []
        _bg_ov = _bg_object_overlay(scene, floor_y, entries_out=_focal_entries,
                                    carrier_out=_carrier_frags)
        if _bg_ov:
            parts.append(_bg_ov)

    # Architecture (Stream B): fog, flash, closeup dim, veil + rim and
    # pre-hero green glow are emitted by the single _atmosphere_layer
    # pass below, after hero placement is known (the veil + rim circle
    # are centred on the hero). Nothing is drawn here.

    # Hero placement: single rule shared with the recipe overlay
    # (Stream C _hero_placement: thirds offsets + bbox solver).
    # Round 4-A: focal bboxes drawn above (the top_down branch
    # returns before this point, so _focal_entries is always set).
    _vis_notes: list[str] = []
    hero_cx, hero_cy, hero_s = _hero_placement(
        scene, framing, shot_type, hero_prop,
        occluders=_focal_entries, notes=_vis_notes)
    # Phase 8 fx overlays (same tokens/order as the recipe overlay).
    overlay_fx = _resolve_overlay_fx(scene, intent)
    anchor: Optional[tuple[float, float]] = None
    try:
        anchor = (float(scene.get("stickman_x", 0.5)) * 1080.0, float(scene.get("stickman_y", 0.67)) * 1920.0)
    except (TypeError, ValueError):
        anchor = None
    # Single atmosphere pass (Stream B): fog, flash bolt + halo,
    # closeup dim, veil + rim, green glow — fixed order, 0.42 veil
    # kept (strong-veil rule is recipe-path only, see
    # _is_strong_veil). No dark veil on this path, as before.
    _atm = _atmosphere_layer(
        framing=framing, intent_mood=intent_mood,
        subject=str(intent.get("subject") or ""), hero_prop=hero_prop,
        hero_cx=hero_cx, hero_cy=hero_cy,
        fog=("fog" in fx or intent_mood in ("fog", "storm")),
        flash="flash" in fx, head_x=_head_x,
        green_glow="green_glow" in overlay_fx,
        lightning=_scene_has_lightning_evidence(scene), rng=rng)
    if _atm:
        parts.append(_atm)
    # Round 6-B: same single-pass atmosphere record as the recipe
    # overlay (see _build_recipe_hero_overlay).
    parts.append('<g data-atmosphere-pass="backlight:single"></g>')
    # OTS shoulder foreground BEFORE the hero: it must cover the
    # sky/ground/focal layers below, but never the hero above it.
    # (Fixed geometry/colour; only the paint order changed.)
    if framing == "ots":
        parts.append(_ots_disc_svg())
        # Round 9: carrier re-paint above the disc, below the hero
        # (same mechanism as the recipe overlay; the fragments were
        # captured verbatim by _bg_object_overlay above).
        for _cr in _carrier_frags:
            parts.append(_r9_carrier_repaint_group(_cr))
    frag, _hero_w = _hero_fragment(hero_prop, hero_cx, hero_cy, hero_s, rng, anchor=anchor)
    parts.append(frag)
    # Round 4-A: visibility decisions on the existing
    # data-bg-object-notes channel (+ existing review_reasons list).
    if _vis_notes:
        parts.append(f'<g data-bg-object-notes="{xml_esc(" | ".join(_vis_notes))}"></g>')
        for _r in _vis_notes:
            _append_joint_review_reason(scene, _r)

    for tok in ("black_smoke", "collapse", "burn_ash"):
        if tok in overlay_fx:
            parts.append(_fx_fragment(tok, rng, theme=theme, framing=framing))

    # Round 6-B overlay records (same channel as the recipe
    # overlay): hero + fx drawn by this builder, with sources.
    _ov_recs_si = []
    if hero_prop:
        _ov_recs_si.append(f"overlay_drawn:hero:{hero_prop}")
    for _tok in ("black_smoke", "collapse", "burn_ash"):
        if _tok in overlay_fx:
            _ov_recs_si.append(f"overlay_drawn:fx:{_tok}")
    if _ov_recs_si:
        parts.append(f'<g data-overlay-sources="{xml_esc(" | ".join(_ov_recs_si))}"></g>')

    tk_defs_inner = _texture_kit_defs_inner(scene)
    defs_inner = sky_defs + tk_defs_inner
    svg_text = _svg_wrap(defs_inner, "\n".join(parts))
    if tk_defs_inner:
        try:
            from modules.texture_kit import svg_filtered_rect
            haze = svg_filtered_rect(0, 0, 1080, 1920, "#dbe7f0", filter_id="tk-haze", opacity=0.30)
            svg_text = svg_text.replace("</svg>", haze + "\n</svg>", 1)
        except Exception:
            pass
    return svg_text


def build_scene_svg(scene: Optional[dict], theme: str) -> str:
    """
    Build a high-detail Human-Scale 1080x1920 SVG background across 24 worlds,
    4 sub-layouts (A/B/C/D), 6 lighting moods, and bg_seed procedural variation.
    """
    mood = _detect_lighting_mood(scene, theme)
    _, seed = _resolve_layout_and_seed(scene)
    rng = random.Random(seed)
    svg_text = _build_scene_svg_core(scene, theme)
    # Fix-6 Stream B: when the core took the generic preset painter
    # (no recipe, no scene graph, no hero, and no auto-inferred
    # recipe), bg_description objects still have to take shape. The
    # overlay goes under any fx overlay below and under the actor
    # (drawn later by the raster stage). Recipe / graph / hero /
    # top-down paths are excluded: they already carry their objects
    # through reconcile, the graph compiler, the hero builder, or
    # the plan-view compiler, so nothing is drawn twice.
    if scene:
        _intent = scene.get("shot_intent") if isinstance(scene.get("shot_intent"), dict) else {}
        _recipe = scene.get("world_recipe")
        _has_recipe = isinstance(_recipe, dict) and bool(_recipe.get("shell") or _recipe.get("arch_modules"))
        _graph = scene.get("scene_graph")
        _has_graph = isinstance(_graph, dict) and _graph.get("mode") == "custom_scene_graph"
        if (not _has_recipe and not _has_graph and not _intent.get("hero_prop")
                and not _is_top_down_scene(scene)):
            from modules.world_composer import infer_offline_world_recipe as _infer_rc
            if not _infer_rc(scene, str(scene.get("_topic") or "")):
                # Round 4-A: the preset backdrop masses are registered
                # as occluders, so a focal buried inside the volcano
                # cone (or the other registered masses) is retried at
                # a clearer slot instead of drawn as a detail on it.
                _ov = _bg_object_overlay(scene, 1460,
                                         preset_occluders=_preset_backdrop_occluders(theme, scene))
                if _ov:
                    _vig = '<rect x="0" y="0" width="1080" height="1920" fill="url(#vignetteGrad)"/>'
                    if _vig in svg_text:
                        svg_text = svg_text.replace(_vig, _ov + "\n" + _vig, 1)
                    elif "</svg>" in svg_text:
                        svg_text = svg_text.replace("</svg>", _ov + "\n</svg>", 1)
    # Round 6-B overlay handoff records (golden #3): the animated
    # assets / GFX this SVG hands to the PIL stage (vector_assets.
    # composite_animated_assets, called from cartoon_engine — not
    # this file) are recorded here, in the data-overlay-sources
    # channel, with their source list. This is the HANDOFF set:
    # whether the PIL stage actually pastes each item is stream
    # C/D's check (the record must match the paste; an item in
    # this record that never appears, or a paste with no record,
    # is a contract violation). Recipe / shot-intent builders may
    # already have emitted a group in the same channel for the
    # overlays THEY drew; readers concatenate every group, so
    # this handoff group is appended in addition, never merged.
    if scene and isinstance(scene.get("animated_assets"), list) and scene["animated_assets"]:
        _handoff = []
        for _it in scene["animated_assets"]:
            if not isinstance(_it, dict):
                continue
            _aid = str(_it.get("asset") or _it.get("id") or "").strip()
            if not _aid:
                continue
            _layer = str(_it.get("layer") or "front")
            _handoff.append(f"overlay_source:{_aid}:animated_assets:{_layer}")
        if _handoff and "</svg>" in svg_text:
            svg_text = svg_text.replace(
                "</svg>",
                f'<g data-overlay-sources="{xml_esc(" | ".join(_handoff))}"></g>\n</svg>', 1)
    # Round 6-B streak record (option (a), golden S02): when the
    # shot_spec asks for speed_lines, the streak overlay is a
    # POST-ACTOR composite (streak_overlay_svg, stream C's stage),
    # not part of this base SVG. Record the pending overlay here
    # so a shot that needs streaks but never gets the composite
    # is visible in the artifact instead of silently streak-less.
    if _scene_wants_speed_lines(scene) and "</svg>" in svg_text:
        svg_text = svg_text.replace(
            "</svg>",
            '<g data-streak-overlay="speed_lines:post_actor_pending"></g>\n</svg>', 1)
    # QA Round 1: _build_scene_svg_core overlays the shot-intent hero/fx
    # in the explicit-recipe, auto-recipe, and hero branches — but when
    # NO recipe exists at all (infer_offline_world_recipe returns None
    # because a classic preset fits), an fx-only intent (hero_prop empty:
    # smoke / collapse / pointing / portal) falls through to the generic
    # preset painter, which never overlays. That was the actual mechanism
    # behind the missing fx in the QA episodes, not the auto-recipe branch
    # alone. Apply the same overlay here for exactly that uncovered case;
    # every other branch is excluded by the guards below, so nothing is
    # overlaid twice. No-intent scenes are untouched (overlay no-ops).
    if scene and isinstance(scene.get("shot_intent"), dict) and scene["shot_intent"]:
        _intent = scene["shot_intent"]
        _recipe = scene.get("world_recipe")
        _has_recipe = isinstance(_recipe, dict) and bool(_recipe.get("shell") or _recipe.get("arch_modules"))
        _graph = scene.get("scene_graph")
        _has_graph = isinstance(_graph, dict) and _graph.get("mode") == "custom_scene_graph"
        if not _has_recipe and not _has_graph and not _intent.get("hero_prop") and not _is_top_down_scene(scene):
            # Stream A guard: a plan-view backdrop must not gain a
            # side-view hero/fx overlay from this fallback path.
            from modules.world_composer import infer_offline_world_recipe
            if not infer_offline_world_recipe(scene, str(scene.get("_topic") or "")):
                svg_text = _build_recipe_hero_overlay(
                    render_time_deduped_scene(scene), svg_text, mood, random.Random(seed)
                )
    return _apply_bg_detail_hints(svg_text, scene, mood, rng)


def _build_scene_svg_core(scene: Optional[dict], theme: str) -> str:
    mood = _detect_lighting_mood(scene, theme)
    # Phase 8: render-time dedup by subject (copy only; the caller's scene
    # is never mutated, and no-intent scenes come back identical).
    scene = render_time_deduped_scene(scene)
    # Stream A: a top-down framing is a plan view, not a side view. The
    # plan compiler replaces EVERY side-view backdrop path below
    # (explicit recipe, auto-recipe, preset painter) — a recipe's sky /
    # horizon geometry cannot be re-projected from above. It must sit
    # BEFORE both compile_world_recipe_to_svg call sites. A custom
    # scene_graph keeps precedence (it may itself be a plan), so the
    # graph branch below still runs first for graph scenes.
    _has_custom_graph = bool(
        scene and isinstance(scene.get("scene_graph"), dict)
        and scene["scene_graph"].get("mode") == "custom_scene_graph")
    if (_is_top_down_scene(scene) and not _has_custom_graph
            and str(theme or "").lower() not in _NO_PLAN_VIEW_THEMES):
        _, seed = _resolve_layout_and_seed(scene)
        return _build_plan_view_svg(scene, theme, mood, random.Random(seed))
    if scene and isinstance(scene.get("world_recipe"), dict) and (scene["world_recipe"].get("shell") or scene["world_recipe"].get("arch_modules")):
        from modules.world_composer import compile_world_recipe_to_svg
        base_svg = compile_world_recipe_to_svg(scene["world_recipe"], scene=scene, mood=mood)
        # Phase 7: overlay the shot-intent hero on top of the recipe
        # backdrop (no reorder, no redraw). Without a hero_prop the
        # recipe SVG is returned untouched (byte-identical).
        _, seed = _resolve_layout_and_seed(scene)
        return _build_recipe_hero_overlay(scene, base_svg, mood, random.Random(seed))
    if scene and isinstance(scene.get("scene_graph"), dict) and scene["scene_graph"].get("mode") == "custom_scene_graph":
        from modules.scene_architect import compile_scene_graph_to_svg
        # Round 6-B: the graph compiler reads shot_spec for primary
        # prominence from the graph dict; pass the scene's spec
        # through on a shallow copy (never mutate the caller's
        # graph) when the graph does not carry its own.
        _sg = scene["scene_graph"]
        if isinstance(scene.get("shot_spec"), dict) and not isinstance(_sg.get("shot_spec"), dict):
            _sg = dict(_sg)
            _sg["shot_spec"] = scene["shot_spec"]
        return compile_scene_graph_to_svg(_sg, mood=mood)
    # Phase 6: explicit AI recipe / scene graph above keep precedence. A
    # structured shot intent outranks only the auto-inferred recipe and the
    # generic theme presets below, so legacy scenes (no shot_intent) and
    # explicit AI designs render exactly as before.
    if scene and isinstance(scene.get("shot_intent"), dict) and scene["shot_intent"].get("hero_prop"):
        _, seed = _resolve_layout_and_seed(scene)
        return _build_shot_intent_svg(scene, theme, mood, random.Random(seed))
    if scene:
        from modules.world_composer import compile_world_recipe_to_svg, infer_offline_world_recipe
        auto_rc = infer_offline_world_recipe(scene, str(scene.get("_topic") or ""))
        if auto_rc:
            # QA Round 1: the auto-inferred recipe used to be returned bare,
            # silently dropping the shot-intent hero and fx overlays (the
            # Phase 6 comment above says intent outranks the auto recipe).
            # Route it through the same dedup + hero-overlay path as an
            # explicit world_recipe. No-intent scenes are untouched:
            # render_time_deduped_scene returns them unchanged and
            # _build_recipe_hero_overlay returns the base SVG verbatim
            # when there is no intent.
            auto_scene = render_time_deduped_scene({**scene, "world_recipe": auto_rc})
            auto_rc_eff = auto_scene.get("world_recipe") or auto_rc
            base_svg = compile_world_recipe_to_svg(auto_rc_eff, scene=auto_scene, mood=mood)
            _, seed = _resolve_layout_and_seed(scene)
            return _build_recipe_hero_overlay(auto_scene, base_svg, mood, random.Random(seed))
    layout, seed = _resolve_layout_and_seed(scene)
    rng = random.Random(seed)
    top_s, mid_s, bot_s, is_dark = _sky_palette(mood)
    sky_defs = f'<linearGradient id="skyG" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="{top_s}"/><stop offset="56%" stop-color="{mid_s}"/><stop offset="100%" stop-color="{bot_s}"/></linearGradient>'

    # ── 1. CITY STREET & CYBERPUNK ALLEY (Human-Scale OR Miniature for Giant) ─
    if theme in ("city_street", "cyberpunk_alley"):
        scale_mode = str(scene.get("scale_mode") or "normal").lower() if scene else "normal"
        if theme == "cyberpunk_alley" and mood == "day_sunny":
            mood = "cyber_neon"
            top_s, mid_s, bot_s, is_dark = _sky_palette(mood)
            sky_defs = f'<linearGradient id="skyG" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="{top_s}"/><stop offset="56%" stop-color="{mid_s}"/><stop offset="100%" stop-color="{bot_s}"/></linearGradient>'
        ground_y = 1450
        parts = [_svg_sky_backdrop(mood, rng, ground_y, theme=theme, head_x=_head_x_from_scene(scene), lightning=_scene_has_lightning_evidence(scene))]
        if scale_mode == "giant":
            # Miniature City Skyline (buildings only 240-520px tall so giant Stickman towers over them!)
            b_cols = ("#d97757", "#548c9e", "#6c75a8", "#a86454", "#475569")
            for bx in range(0, 1080, 115):
                bh = rng.randint(240, 500)
                bw = rng.randint(95, 118)
                bc = b_cols[(bx // 115) % len(b_cols)] if not is_dark else "#1e293b"
                parts.append(f'<rect x="{bx}" y="{ground_y - bh}" width="{bw}" height="{bh}" fill="{bc}" stroke="{INK}" stroke-width="4.5"/>')
                for wy in range(ground_y - bh + 22, ground_y - 24, 34):
                    for wx in range(bx + 14, bx + bw - 18, 24):
                        w_col = "#fde047" if (is_dark and rng.random() < 0.65) else "#bae6fd"
                        parts.append(f'<rect x="{wx}" y="{wy}" width="14" height="20" rx="2" fill="{w_col}" stroke="{INK}" stroke-width="2"/>')
            for tx in (140, 420, 880):
                parts.append(_svg_outdoor_tree(tx, ground_y, 130, "#15803d", "#22c55e"))
            parts.append(f'<rect x="0" y="{ground_y}" width="1080" height="470" fill="#1e2433" stroke="{INK}" stroke-width="5"/>')
            for dx in range(40, 1080, 140):
                parts.append(f'<rect x="{dx}" y="{ground_y+160}" width="68" height="10" rx="4" fill="#facc15"/>')
            return _svg_wrap(sky_defs, "\n".join(parts))
        # Distant skyline 3-tier atmospheric depth layer + horizon mist
        far_col = "#0f172a" if is_dark else "#9ec3e6"
        sil_col = "#1e293b" if is_dark else "#8cb6e0"
        for bx in range(-20, 1080, 125):
            bh = rng.randint(820, 1280)
            bw = rng.randint(105, 145)
            parts.append(f'<rect x="{bx}" y="{ground_y - bh}" width="{bw}" height="{bh}" fill="{far_col}" fill-opacity="0.34"/>')
        for bx in range(10, 1080, 145):
            bh = rng.randint(680, 1180)
            bw = rng.randint(115, 165)
            parts.append(f'<rect x="{bx}" y="{ground_y - bh}" width="{bw}" height="{bh}" fill="{sil_col}" fill-opacity="0.68"/>')
        mist_col = "#1e293b" if is_dark else "#e0f2fe"
        parts.append(f'<rect x="0" y="{ground_y - 220}" width="1080" height="220" fill="{mist_col}" fill-opacity="0.16"/>')

        # Sub-layout B: Elevated Metro Viaduct + Giant Billboard
        if layout == "B":
            parts.append(f'<rect x="0" y="760" width="1080" height="74" fill="#334155" stroke="{INK}" stroke-width="5"/>')
            for px in (180, 540, 900):
                parts.append(f'<rect x="{px-28}" y="834" width="56" height="{ground_y - 834}" fill="#475569" stroke="{INK}" stroke-width="5"/>')
            parts.append(f'<rect x="280" y="470" width="520" height="240" rx="14" fill="#0f172a" stroke="{INK}" stroke-width="6"/>')
            parts.append('<rect x="302" y="492" width="476" height="196" rx="8" fill="#0ea5e9" fill-opacity="0.35"/>')

        # Tall foreground buildings (1500px+ tall!)
        pal = (
            [("#1e1b4b", "#4338ca", "#ec4899", "CYBER"), ("#172554", "#1d4ed8", "#22d3ee", "ARCADE"), ("#311042", "#7e22ce", "#f43f5e", "RAMEN")]
            if theme == "cyberpunk_alley" or mood == "cyber_neon"
            else [("#d97757", "#f2a68a", "#ef4444", "CAFE"), ("#548c9e", "#87c2d4", "#eab308", "BOOKS"), ("#6c75a8", "#9ea7db", "#3b82f6", "MART"), ("#a86454", "#d68c7a", "#22c55e", "BAKERY")]
        )
        rng.shuffle(pal)
        if layout == "C":
            # Park-side avenue: 2 buildings + lush trees + iron fence
            parts.append(_svg_city_building(0, 320, ground_y, pal[0][0], pal[0][1], mood, rng, pal[0][3], pal[0][2]))
            parts.append(_svg_city_building(760, 320, ground_y, pal[1][0], pal[1][1], mood, rng, pal[1][3], pal[1][2]))
            parts.append(_svg_outdoor_tree(420, ground_y, 460, "#22c55e", "#4ade80"))
            parts.append(_svg_outdoor_tree(660, ground_y, 490, "#16a34a", "#22c55e"))
        else:
            specs = [(0, 340), (350, 370), (730, 350)] if layout != "D" else [(0, 300), (310, 440), (760, 320)]
            for idx_b, (bx, bw) in enumerate(specs):
                b = pal[idx_b % len(pal)]
                parts.append(_svg_city_building(bx, bw, ground_y, b[0], b[1], mood, rng, b[3], b[2]))
            parts.append(_svg_outdoor_tree(160 if layout == "A" else 920, ground_y, 430, "#15803d", "#22c55e"))

        # Sidewalk streetlamps (490px tall!) & fire hydrant
        for lx in (290, 790):
            parts.append(f'<rect x="{lx-7}" y="{ground_y - 490}" width="14" height="490" fill="#334155" stroke="{INK}" stroke-width="4"/>')
            parts.append(f'<path d="M{lx},{ground_y-490} Q{lx+36},{ground_y-510} {lx+52},{ground_y-476}" fill="none" stroke="#334155" stroke-width="10"/>')
            glow = "#fde047" if is_dark else "#fef9c3"
            if is_dark:
                parts.append(f'<polygon points="{lx+36},{ground_y-472} {lx+68},{ground_y-472} {lx+145},{ground_y} {lx-40},{ground_y}" fill="#fde047" fill-opacity="0.14"/>')
            parts.append(f'<ellipse cx="{lx+52}" cy="{ground_y-472}" rx="20" ry="11" fill="{glow}" stroke="{INK}" stroke-width="3.5"/>')

        # Sidewalk curb + 2-lane road (y=1450..1920)
        parts.append(f'<rect x="0" y="{ground_y}" width="1080" height="58" fill="#cbd5e1" stroke="{INK}" stroke-width="5"/>')
        parts.append(f'<rect x="0" y="{ground_y+58}" width="1080" height="{1920-ground_y-58}" fill="#1e2433" stroke="{INK}" stroke-width="5"/>')
        # Perspective crosswalk + dashed lane divider
        if layout in ("A", "C"):
            for cw in range(110, 960, 145):
                parts.append(f'<polygon points="{cw+18},{ground_y+74} {cw+90},{ground_y+74} {cw+112},{ground_y+210} {cw-6},{ground_y+210}" fill="#f8fafc" fill-opacity="0.82"/>')
        for dx in range(40, 1080, 190):
            parts.append(f'<rect x="{dx}" y="1680" width="96" height="16" rx="6" fill="#facc15" fill-opacity="0.88"/>')
        return _svg_wrap(sky_defs, "\n".join(parts))

    # ── 1b. STEAMPUNK CITY (Fidelity Round 2): foggy brick city, clock
    # tower, gears, brass pipes, cobblestone street. Deliberately NO
    # modern glass skyline and NO cars — those read as a modern city.
    if theme == "steampunk_city":
        ground_y = 1460
        parts = [_svg_sky_backdrop("storm_overcast", rng, ground_y, theme=theme, head_x=_head_x_from_scene(scene), lightning=_scene_has_lightning_evidence(scene))]
        # Distant brick rooftops + chimneys with smoke
        parts.append(f'<path d="M0,1080 L0,700 L150,700 L150,620 L260,620 L260,780 L430,780 L430,600 L560,600 L560,740 L760,740 L760,640 L900,640 L900,780 L1080,780 L1080,1080 Z" fill="#57534e" stroke="{INK}" stroke-width="5"/>')
        for chx, chy in ((200, 560), (500, 540), (830, 580)):
            parts.append(f'<rect x="{chx}" y="{chy}" width="56" height="150" fill="#44403c" stroke="{INK}" stroke-width="4"/>')
            parts.append(f'<ellipse cx="{chx + 28}" cy="{chy - 40}" rx="46" ry="30" fill="#d6d3d1" fill-opacity="0.55"/>')
            parts.append(f'<ellipse cx="{chx + 48}" cy="{chy - 80}" rx="60" ry="36" fill="#d6d3d1" fill-opacity="0.45"/>')
        # Clock tower (right of centre) with lit clock face
        parts.append(f'<rect x="640" y="480" width="170" height="980" fill="#78350f" stroke="{INK}" stroke-width="6"/>')
        parts.append(f'<polygon points="620,480 725,380 830,480" fill="#44403c" stroke="{INK}" stroke-width="5" stroke-linejoin="round"/>')
        parts.append(f'<circle cx="725" cy="620" r="72" fill="#fef3c7" stroke="{INK}" stroke-width="6"/>')
        parts.append(f'<line x1="725" y1="620" x2="725" y2="572" stroke="{INK}" stroke-width="6" stroke-linecap="round"/>')
        parts.append(f'<line x1="725" y1="620" x2="758" y2="634" stroke="{INK}" stroke-width="6" stroke-linecap="round"/>')
        for wy in (760, 900, 1040, 1180, 1320):
            parts.append(f'<rect x="672" y="{wy}" width="52" height="70" fill="#fde68a" fill-opacity="0.85" stroke="{INK}" stroke-width="4"/>')
            parts.append(f'<rect x="726" y="{wy}" width="52" height="70" fill="#fde68a" fill-opacity="0.6" stroke="{INK}" stroke-width="4"/>')
        # Left brick building with gear + arched windows
        parts.append(f'<rect x="60" y="820" width="330" height="640" fill="#92400e" stroke="{INK}" stroke-width="6"/>')
        parts.append(f'<polygon points="40,820 225,700 410,820" fill="#44403c" stroke="{INK}" stroke-width="5" stroke-linejoin="round"/>')
        for wx in (110, 190, 270):
            parts.append(f'<path d="M{wx},920 L{wx + 52},920 L{wx + 52},1020 L{wx},1020 Z M{wx + 26},900 m-26,0 a26,26 0 1,0 52,0 a26,26 0 1,0 -52,0" fill="#fde68a" fill-opacity="0.8" stroke="{INK}" stroke-width="4"/>')
        parts.append(f'<circle cx="225" cy="1240" r="66" fill="#d97706" stroke="{INK}" stroke-width="6"/>')
        parts.append(f'<circle cx="225" cy="1240" r="36" fill="#f59e0b" stroke="{INK}" stroke-width="4"/>')
        for ga in (0, 60, 120, 180, 240, 300):
            gx = 225 + 66 * math.cos(math.radians(ga))
            gy = 1240 + 66 * math.sin(math.radians(ga))
            parts.append(f'<rect x="{gx - 12:.0f}" y="{gy - 12:.0f}" width="24" height="24" fill="#b45309" stroke="{INK}" stroke-width="3" transform="rotate({ga} {gx:.0f} {gy:.0f})"/>')
        # Brass pipes along the street + gas lamp
        parts.append(f'<rect x="0" y="1380" width="1080" height="34" fill="#b45309" stroke="{INK}" stroke-width="4"/>')
        parts.append(f'<rect x="0" y="1426" width="1080" height="20" fill="#92400e" stroke="{INK}" stroke-width="4"/>')
        parts.append(f'<rect x="950" y="1080" width="14" height="380" fill="#292524" stroke="{INK}" stroke-width="4"/>')
        parts.append(f'<polygon points="930,1080 977,1080 962,1010 945,1010" fill="#292524" stroke="{INK}" stroke-width="4"/>')
        parts.append(f'<circle cx="957" cy="1040" r="26" fill="#fde047" stroke="{INK}" stroke-width="4"/>')
        parts.append(f'<ellipse cx="957" cy="1040" rx="52" ry="70" fill="#fde047" fill-opacity="0.18"/>')
        # Cobblestone street
        parts.append(f'<rect x="0" y="{ground_y}" width="1080" height="460" fill="#78716c" stroke="{INK}" stroke-width="5"/>')
        for row, ry in enumerate((1520, 1620, 1740, 1860)):
            off = 60 if row % 2 == 0 else 0
            for sx in range(-60 + off, 1080, 150):
                parts.append(f'<ellipse cx="{sx + 75}" cy="{ry}" rx="66" ry="42" fill="#a8a29e" stroke="{INK}" stroke-width="3.5"/>')
        # Fog bands
        for fy in (900, 1200, 1420):
            parts.append(f'<rect x="0" y="{fy}" width="1080" height="90" fill="#e7e5e4" fill-opacity="0.16"/>')
        return _svg_wrap(sky_defs, "\n".join(parts))

    # ── 2. NATURE PARK & FOREST JUNGLE & SKY CLOUDS & ARCTIC SNOW & DESERT & RUINS
    if theme in ("nature_park", "forest_jungle", "sky_clouds", "arctic_snow", "desert_heat", "ancient_ruins", "volcano_lava"):
        ground_y = 1460
        parts = [_svg_sky_backdrop(mood, rng, ground_y, theme=theme, head_x=_head_x_from_scene(scene), lightning=_scene_has_lightning_evidence(scene))]
        if theme == "forest_jungle":
            # 4 Layouts: Dense canopy (A), Swamp/stream (B), Vine clearing (C), Misty twilight jungle (D)
            bg_c = "#064e3b" if is_dark or layout == "D" else "#14532d"
            fg_c = "#047857" if not is_dark else "#065f46"
            parts.append(f'<path d="M0,1240 Q280,1130 560,1260 T1080,1190 L1080,1920 L0,1920 Z" fill="{bg_c}" stroke="{INK}" stroke-width="5"/>')
            parts.append(f'<rect x="0" y="{ground_y}" width="1080" height="460" fill="{"#0f766e" if layout == "B" else fg_c}" stroke="{INK}" stroke-width="5"/>')
            # Giant jungle trunks & hanging vines
            trunk_xs = (110, 960) if layout in ("A", "C") else (210, 860)
            for tx in trunk_xs:
                parts.append(f'<rect x="{tx-42}" y="0" width="84" height="{ground_y+40}" fill="#5c3a21" stroke="{INK}" stroke-width="5"/>')
                parts.append(f'<ellipse cx="{tx}" cy="120" rx="220" ry="150" fill="{fg_c}" stroke="{INK}" stroke-width="5"/>')
            for vx in (280, 460, 740) if layout != "B" else (320, 780):
                parts.append(f'<path d="M{vx},0 Q{vx+35},260 {vx-20},540" fill="none" stroke="#22c55e" stroke-width="10" stroke-linecap="round"/>')
            parts.append(_svg_outdoor_tree(820 if layout in ("A", "D") else 240, ground_y, 520, "#15803d", "#22c55e"))
            # Atmospheric valley mist + mossy boulders for prehistoric/jungle depth
            parts.append('<ellipse cx="540" cy="1260" rx="680" ry="120" fill="#ecfdf5" fill-opacity="0.16"/>')
            parts.append(f'<ellipse cx="180" cy="{ground_y+22}" rx="95" ry="44" fill="#475569" stroke="{INK}" stroke-width="4.5"/>')
            parts.append(f'<ellipse cx="910" cy="{ground_y+28}" rx="115" ry="52" fill="#334155" stroke="{INK}" stroke-width="4.5"/>')
            if layout == "B":
                parts.append(f'<path d="M0,1620 Q360,1550 720,1630 T1080,1590 L1080,1920 L0,1920 Z" fill="#0e7490" stroke="{INK}" stroke-width="4.5"/>')
        elif theme == "sky_clouds":
            # Fidelity Round 2 coordinator fix (black-slab root cause):
            # the sky gradient rect ends at ground_y (1460) and the
            # day layouts below paint only floating cloud ellipses, so
            # the canvas below the horizon stayed TRANSPARENT — it
            # rasterizes to BLACK whenever the camera crop reaches the
            # bottom corners (F3 S06 walking shot). Paint the
            # below-horizon band with the gradient's bottom color FIRST;
            # the layout shapes draw over it unchanged. (Dark layouts
            # already paint ground paths to 1920 over this fill.)
            parts.append(f'<rect x="0" y="{ground_y}" width="1080" height="{1920 - ground_y}" fill="{bot_s}"/>')
            if is_dark:
                parts.append(f'<path d="M0,1460 Q270,1260 540,1370 T1080,1290 L1080,1920 L0,1920 Z" fill="#0f172a" stroke="{INK}" stroke-width="5"/>')
                parts.append(f'<path d="M0,1520 Q360,1360 720,1460 T1080,1410 L1080,1920 L0,1920 Z" fill="#1e293b" stroke="{INK}" stroke-width="5"/>')
            elif layout in ("B", "D"):
                # High altitude open cloud layers (character floats mid-sky)
                parts.append('<ellipse cx="260" cy="1260" rx="340" ry="120" fill="#ffffff" fill-opacity="0.72" stroke="#cbd5e1" stroke-width="4"/>')
                parts.append('<ellipse cx="820" cy="1580" rx="440" ry="150" fill="#f1f5f9" fill-opacity="0.88" stroke="#cbd5e1" stroke-width="4"/>')
            else:
                parts.append('<ellipse cx="220" cy="1460" rx="460" ry="180" fill="#ffffff" fill-opacity="0.85" stroke="#cbd5e1" stroke-width="4"/>')
                parts.append('<ellipse cx="820" cy="1510" rx="520" ry="190" fill="#f1f5f9" fill-opacity="0.90" stroke="#cbd5e1" stroke-width="4"/>')
        elif theme == "desert_heat":
            if layout == "B":
                # Red Canyon Cliffs
                parts.append(f'<polygon points="0,680 260,820 310,1460 0,1460" fill="#b45309" stroke="{INK}" stroke-width="5"/>')
                parts.append(f'<polygon points="1080,620 790,790 740,1460 1080,1460" fill="#9a3412" stroke="{INK}" stroke-width="5"/>')
                parts.append(f'<rect x="0" y="{ground_y}" width="1080" height="460" fill="#d97706" stroke="{INK}" stroke-width="5"/>')
            elif layout == "D":
                # Scorching sun high in sky + rolling desert dunes
                parts.append('<circle cx="760" cy="460" r="190" fill="#fb923c" fill-opacity="0.38"/>')
                parts.append('<circle cx="760" cy="460" r="128" fill="#fde047" stroke="#f97316" stroke-width="7"/>')
                parts.append('<path d="M0,1360 Q320,1240 680,1370 T1080,1310 L1080,1920 L0,1920 Z" fill="#d97706" stroke="#141724" stroke-width="5"/>')
                parts.append(f'<rect x="0" y="{ground_y}" width="1080" height="460" fill="#f59e0b" stroke="{INK}" stroke-width="5"/>')
            else:
                parts.append('<path d="M0,1320 Q320,1180 680,1330 T1080,1260 L1080,1920 L0,1920 Z" fill="#d97706" stroke="#141724" stroke-width="5"/>')
                parts.append('<path d="M0,1440 Q420,1340 820,1450 T1080,1410 L1080,1920 L0,1920 Z" fill="#f59e0b" stroke="#141724" stroke-width="5"/>')
                c_xs = (180, 880) if layout == "A" else (240,)
                for cx in c_xs:
                    parts.append(f'<rect x="{cx-22}" y="{ground_y-330}" width="44" height="330" rx="22" fill="#16a34a" stroke="{INK}" stroke-width="5"/>')
                    parts.append(f'<path d="M{cx-22},{ground_y-190} H{cx-64} V{ground_y-260}" fill="none" stroke="#16a34a" stroke-width="28" stroke-linecap="round"/>')
                    parts.append(f'<path d="M{cx+22},{ground_y-220} H{cx+64} V{ground_y-285}" fill="none" stroke="#16a34a" stroke-width="28" stroke-linecap="round"/>')
        elif theme == "arctic_snow":
            if layout == "B":
                # Blue Ice Cavern
                parts.append(f'<polygon points="0,0 1080,0 1080,460 720,640 340,620 0,480" fill="#0284c7" stroke="{INK}" stroke-width="5"/>')
                parts.append(f'<polygon points="120,480 180,720 240,480" fill="#bae6fd" stroke="{INK}" stroke-width="4"/>')
                parts.append(f'<polygon points="820,460 890,760 950,460" fill="#bae6fd" stroke="{INK}" stroke-width="4"/>')
                parts.append(f'<rect x="0" y="{ground_y}" width="1080" height="460" fill="#bae6fd" stroke="{INK}" stroke-width="5"/>')
            elif layout == "C":
                # Frozen cracked lake
                parts.append(f'<polygon points="40,1460 320,1040 600,1460" fill="#93c5fd" stroke="{INK}" stroke-width="5"/>')
                parts.append(f'<rect x="0" y="{ground_y}" width="1080" height="460" fill="#7dd3fc" stroke="{INK}" stroke-width="5"/>')
                parts.append(f'<polyline points="120,1520 340,1640 480,1580 760,1720 960,1610" fill="none" stroke="#0c4a6e" stroke-width="6"/>')
            else:
                parts.append(f'<polygon points="40,1460 280,980 540,1460" fill="#bae6fd" stroke="{INK}" stroke-width="5"/>')
                parts.append(f'<polygon points="460,1460 780,920 1060,1460" fill="#e0f2fe" stroke="{INK}" stroke-width="5"/>')
                parts.append(f'<rect x="0" y="{ground_y}" width="1080" height="460" fill="#f0f9ff" stroke="{INK}" stroke-width="5"/>')
        elif theme == "volcano_lava":
            parts.append(f'<polygon points="{120 if layout=="B" else 180},1460 430,860 650,860 {960 if layout=="B" else 900},1460" fill="#3f2723" stroke="{INK}" stroke-width="6"/>')
            parts.append('<path d="M460,860 Q540,1140 500,1460 L580,1460 Q610,1160 560,860 Z" fill="#f97316"/>')
            parts.append(f'<rect x="0" y="{ground_y}" width="1080" height="460" fill="#291a18" stroke="{INK}" stroke-width="5"/>')
            parts.append('<path d="M80,1640 Q320,1590 560,1660 T1020,1620" fill="none" stroke="#fb923c" stroke-width="26" stroke-linecap="round"/>')
        elif theme == "ancient_ruins":
            parts.append(f'<polygon points="120,1460 440,860 760,1460" fill="#d4a359" stroke="{INK}" stroke-width="6"/>')
            parts.append(f'<polygon points="560,1460 820,980 1060,1460" fill="#c08e44" stroke="{INK}" stroke-width="6"/>')
            parts.append(f'<rect x="0" y="{ground_y}" width="1080" height="460" fill="#e6be7a" stroke="{INK}" stroke-width="5"/>')
            for px in (160, 920) if layout in ("A", "C") else (220, 860):
                parts.append(f'<rect x="{px-28}" y="{ground_y-380}" width="56" height="380" fill="#d6c29f" stroke="{INK}" stroke-width="5"/>')
        else:
            # nature_park: 4 layouts
            m_col = "#1e293b" if is_dark else "#7ca6d8"
            h_col = "#14532d" if is_dark else "#4ab85b"
            g_col = "#166534" if is_dark else "#5cd160"
            parts.append(f'<polygon points="-40,1460 240,940 540,1460" fill="{m_col}" stroke="{INK}" stroke-width="5"/>')
            parts.append(f'<polygon points="420,1460 780,880 1120,1460" fill="{m_col}" stroke="{INK}" stroke-width="5"/>')
            parts.append(f'<path d="M0,1460 Q280,1240 580,1410 T1080,1320 L1080,1920 L0,1920 Z" fill="{h_col}" stroke="{INK}" stroke-width="5"/>')
            parts.append(f'<rect x="0" y="{ground_y}" width="1080" height="460" fill="{g_col}" stroke="{INK}" stroke-width="5"/>')
            if layout in ("A", "C"):
                parts.append(f'<polygon points="460,{ground_y} 620,{ground_y} 840,1920 240,1920" fill="#cbd5e1" fill-opacity="0.72" stroke="{INK}" stroke-width="4"/>')
            else:
                parts.append(f'<ellipse cx="540" cy="{ground_y+210}" rx="420" ry="120" fill="#0284c7" stroke="{INK}" stroke-width="5"/>')
            if scene and str(scene.get("scale_mode") or "").lower() == "tiny":
                # Giant Macro Blades of Grass & Towering Tree Trunks for Tiny Ant-Size Stickman!
                for gx in range(40, 1060, 120):
                    parts.append(f'<path d="M{gx},{ground_y+40} Q{gx+35},{ground_y-480} {gx+85},{ground_y-820} Q{gx+75},{ground_y-380} {gx+55},{ground_y+40} Z" fill="#16a34a" stroke="{INK}" stroke-width="5"/>')
            else:
                parts.append(_svg_outdoor_tree(160 if layout != "B" else 880, ground_y, 520, "#15803d" if not is_dark else "#064e3b", "#22c55e" if not is_dark else "#065f46"))
                parts.append(_svg_outdoor_tree(910 if layout != "B" else 180, ground_y, 490, "#15803d" if not is_dark else "#064e3b", "#22c55e" if not is_dark else "#065f46"))
            bx = 650 if layout in ("A", "D") else 180
            parts.append(f'<rect x="{bx}" y="{ground_y-125}" width="210" height="48" rx="6" fill="#92400e" stroke="{INK}" stroke-width="4.5"/>')
            parts.append(f'<rect x="{bx-10}" y="{ground_y-72}" width="230" height="18" rx="4" fill="#b45309" stroke="{INK}" stroke-width="4.5"/>')
            parts.append(f'<rect x="{bx+15}" y="{ground_y-54}" width="16" height="54" fill="#334155" stroke="{INK}" stroke-width="4"/>')
            parts.append(f'<rect x="{bx+185}" y="{ground_y-54}" width="16" height="54" fill="#334155" stroke="{INK}" stroke-width="4"/>')
        return _svg_wrap(sky_defs, "\n".join(parts))

    # ── 3. UNDERWATER OCEAN / LAKEBED & OUTER SPACE & ROOFTOP SKYLINE ─────────
    if theme == "underwater_ocean":
        if layout == "A":
            # Sunlit Clear Lakebed: pebbles, smooth boulders, swaying lake weeds, sunken log & caustic sunbeams
            defs = '<linearGradient id="ocG" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#38bdf8"/><stop offset="35%" stop-color="#0284c7"/><stop offset="100%" stop-color="#0c4a6e"/></linearGradient>'
            bubbles = "".join(
                f'<circle cx="{rng.randint(70,1010)}" cy="{rng.randint(140,1420)}" r="{rng.randint(5,16)}" fill="#e0f2fe" fill-opacity="0.28" stroke="#bae6fd" stroke-width="2"/>'
                for _ in range(18)
            )
            body = f'''
              <rect x="0" y="0" width="1080" height="1920" fill="url(#ocG)"/>
              <path d="M0,70 Q180,35 360,70 T720,70 T1080,70 L1080,0 L0,0 Z" fill="#e0f2fe" fill-opacity="0.28"/>
              <polygon points="140,0 360,0 560,1460 40,1460" fill="#bae6fd" fill-opacity="0.16"/>
              <polygon points="610,0 850,0 1010,1460 460,1460" fill="#bae6fd" fill-opacity="0.13"/>
              {bubbles}
              <!-- Distant submerged boulders & ridges -->
              <path d="M0,1440 Q260,1360 540,1440 T1080,1410 L1080,1920 L0,1920 Z" fill="#0e7490" fill-opacity="0.45"/>
              <!-- Sandy lakebed floor -->
              <path d="M0,1480 Q280,1415 560,1475 T1080,1455 L1080,1920 L0,1920 Z" fill="#ca8a04" stroke="{INK}" stroke-width="5"/>
              <!-- Smooth river rocks & pebbles -->
              <ellipse cx="180" cy="1490" rx="115" ry="52" fill="#475569" stroke="{INK}" stroke-width="5"/>
              <ellipse cx="265" cy="1510" rx="70" ry="34" fill="#64748b" stroke="{INK}" stroke-width="4.5"/>
              <ellipse cx="890" cy="1485" rx="125" ry="56" fill="#475569" stroke="{INK}" stroke-width="5"/>
              <ellipse cx="785" cy="1512" rx="64" ry="30" fill="#64748b" stroke="{INK}" stroke-width="4.5"/>
              <!-- Sunken mossy log -->
              <rect x="650" y="1430" width="230" height="44" rx="18" transform="rotate(-8 765 1452)" fill="#78350f" stroke="{INK}" stroke-width="5"/>
              <!-- Swaying freshwater aquatic plants -->
              <path d="M90,1485 C65,1310 135,1230 110,1080 C145,1210 120,1320 135,1485 Z" fill="#16a34a" stroke="{INK}" stroke-width="4.5"/>
              <path d="M150,1495 C140,1340 195,1270 180,1140 C205,1260 180,1350 195,1495 Z" fill="#22c55e" stroke="{INK}" stroke-width="4.5"/>
              <path d="M920,1480 C900,1280 965,1200 945,1040 C985,1190 955,1300 968,1480 Z" fill="#16a34a" stroke="{INK}" stroke-width="4.5"/>
              <path d="M980,1490 C970,1340 1025,1280 1010,1160 C1038,1270 1015,1360 1025,1490 Z" fill="#22c55e" stroke="{INK}" stroke-width="4.5"/>
              <!-- Fish silhouettes in mid-water -->
              <path d="M220,460 Q255,438 290,460 Q255,482 220,460 M290,460 L312,445 L312,475 Z" fill="#075985" fill-opacity="0.55"/>
              <path d="M770,620 Q805,598 840,620 Q805,642 770,620 M770,620 L748,605 L748,635 Z" fill="#075985" fill-opacity="0.55"/>
            '''
        elif layout == "B":
            # Coral Reef & Sandy Ocean Floor
            defs = '<linearGradient id="ocG" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#0284c7"/><stop offset="60%" stop-color="#0369a1"/><stop offset="100%" stop-color="#0c4a6e"/></linearGradient>'
            body = f'''
              <rect x="0" y="0" width="1080" height="1920" fill="url(#ocG)"/>
              <polygon points="180,0 380,0 520,1460 80,1460" fill="#bae6fd" fill-opacity="0.14"/>
              <polygon points="620,0 840,0 980,1460 480,1460" fill="#bae6fd" fill-opacity="0.12"/>
              <path d="M0,1460 Q280,1390 560,1460 T1080,1430 L1080,1920 L0,1920 Z" fill="#eab308" stroke="{INK}" stroke-width="5"/>
              <path d="M80,1460 C70,1260 120,1210 140,1320 C160,1200 210,1240 200,1460 Z" fill="#ec4899" stroke="{INK}" stroke-width="5"/>
              <path d="M220,1475 C210,1350 250,1310 265,1390 C285,1310 315,1345 305,1475 Z" fill="#f97316" stroke="{INK}" stroke-width="4.5"/>
              <path d="M860,1460 C840,1220 910,1170 930,1310 C950,1190 1000,1240 990,1460 Z" fill="#22c55e" stroke="{INK}" stroke-width="5"/>
              <!-- Sea urchin on the sand (was a bare purple ball) -->
              <g stroke="{INK}" stroke-width="3.5" stroke-linecap="round">
                <line x1="805" y1="1405" x2="805" y2="1432"/><line x1="760" y1="1420" x2="776" y2="1442"/><line x1="850" y1="1420" x2="834" y2="1442"/>
                <line x1="738" y1="1455" x2="762" y2="1462"/><line x1="872" y1="1455" x2="848" y2="1462"/>
                <line x1="742" y1="1495" x2="765" y2="1485"/><line x1="868" y1="1495" x2="845" y2="1485"/>
                <line x1="765" y1="1525" x2="780" y2="1505"/><line x1="845" y1="1525" x2="830" y2="1505"/>
              </g>
              <circle cx="805" cy="1475" r="42" fill="#7e22ce" stroke="{INK}" stroke-width="4.5"/>
              <circle cx="792" cy="1462" r="12" fill="#c084fc"/>
            '''
        elif layout == "C":
            # Deep Dark Abyssal Trench with Bioluminescent Flora
            defs = '<linearGradient id="ocG" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#082f49"/><stop offset="55%" stop-color="#0f172a"/><stop offset="100%" stop-color="#020617"/></linearGradient>'
            glows = "".join(
                f'<circle cx="{rng.randint(60,1020)}" cy="{rng.randint(180,1420)}" r="{rng.randint(3,8)}" fill="#22d3ee" fill-opacity="0.65"/>'
                for _ in range(28)
            )
            body = f'''
              <rect x="0" y="0" width="1080" height="1920" fill="url(#ocG)"/>
              <polygon points="320,0 760,0 640,1480 440,1480" fill="#38bdf8" fill-opacity="0.07"/>
              {glows}
              <!-- Jagged trench rock walls -->
              <polygon points="0,720 145,860 110,1140 220,1480 0,1480" fill="#1e293b" stroke="{INK}" stroke-width="5"/>
              <polygon points="1080,680 930,840 970,1130 860,1480 1080,1480" fill="#1e293b" stroke="{INK}" stroke-width="5"/>
              <path d="M0,1480 Q320,1430 620,1490 T1080,1470 L1080,1920 L0,1920 Z" fill="#334155" stroke="{INK}" stroke-width="5"/>
              <!-- Bioluminescent cyan stalks -->
              <path d="M160,1480 Q140,1320 175,1210" fill="none" stroke="#06b6d4" stroke-width="8" stroke-linecap="round"/>
              <circle cx="175" cy="1205" r="22" fill="#22d3ee" stroke="{INK}" stroke-width="4"/>
              <path d="M915,1475 Q935,1310 895,1195" fill="none" stroke="#06b6d4" stroke-width="8" stroke-linecap="round"/>
              <circle cx="895" cy="1190" r="22" fill="#22d3ee" stroke="{INK}" stroke-width="4"/>
            '''
        else:
            # Layout D: deep-water cross-section seen FROM BELOW the
            # surface. Fix-6 Stream B: the old layout painted a sky
            # gradient + mountain triangles at the top of the frame —
            # sky and mountains under the sea (F1 S08). A submerged
            # camera never sees sky: the top band is the water
            # surface seen from below (shimmer line) over a distant
            # submerged ridge, in the same water gradient.
            defs = '<linearGradient id="ocG" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#0ea5e9"/><stop offset="55%" stop-color="#0369a1"/><stop offset="100%" stop-color="#082f49"/></linearGradient>'
            body = f'''
              <rect x="0" y="0" width="1080" height="1920" fill="url(#ocG)"/>
              <path d="M0,60 Q180,30 360,60 T720,60 T1080,60" fill="none" stroke="#e0f2fe" stroke-width="7" stroke-opacity="0.7"/>
              <path d="M0,96 Q240,66 480,96 T1080,88" fill="none" stroke="#bae6fd" stroke-width="4" stroke-opacity="0.4"/>
              <path d="M0,440 Q260,360 540,430 T1080,410 L1080,460 L0,460 Z" fill="#0c4a6e" fill-opacity="0.6"/>
              <polygon points="220,425 460,425 600,1480 120,1480" fill="#bae6fd" fill-opacity="0.14"/>
              <path d="M0,1480 Q320,1425 620,1480 T1080,1460 L1080,1920 L0,1920 Z" fill="#b45309" stroke="{INK}" stroke-width="5"/>
              <ellipse cx="210" cy="1490" rx="95" ry="44" fill="#475569" stroke="{INK}" stroke-width="4.5"/>
              <ellipse cx="870" cy="1490" rx="105" ry="46" fill="#475569" stroke="{INK}" stroke-width="4.5"/>
              <path d="M120,1485 C100,1300 165,1230 140,1110 C180,1220 155,1320 165,1485 Z" fill="#15803d" stroke="{INK}" stroke-width="4.5"/>
              <path d="M930,1485 C910,1290 970,1220 945,1090 C988,1210 965,1320 975,1485 Z" fill="#16a34a" stroke="{INK}" stroke-width="4.5"/>
            '''
        return _svg_wrap(defs, body)

    if theme == "outer_space":
        stars = "".join(
            f'<circle cx="{rng.randint(15,1065)}" cy="{rng.randint(20,1780)}" r="{rng.choice((1.8,2.6,3.8))}" fill="#fef9c3" fill-opacity="{rng.uniform(0.45,1.0):.2f}"/>'
            for _ in range(135)
        )
        if layout == "A":
            # Low Earth Orbit (Earth curved far below so floating stickman isn't standing on it!)
            defs = '<linearGradient id="spG" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#040612"/><stop offset="60%" stop-color="#0f172a"/><stop offset="100%" stop-color="#1e3a8a"/></linearGradient>'
            body = f'''
              <rect x="0" y="0" width="1080" height="1920" fill="url(#spG)"/>
              {stars}
              <circle cx="540" cy="2120" r="590" fill="#38bdf8" fill-opacity="0.24"/>
              <circle cx="540" cy="2120" r="550" fill="#2563eb" stroke="{INK}" stroke-width="6"/>
              <ellipse cx="420" cy="1790" rx="145" ry="68" transform="rotate(14 420 1790)" fill="#22c55e" stroke="{INK}" stroke-width="5"/>
              <ellipse cx="690" cy="1840" rx="120" ry="54" transform="rotate(-12 690 1840)" fill="#4ade80" stroke="{INK}" stroke-width="5"/>
            '''
        elif layout == "B":
            # Deep Space Vacuum Void (nebula glow + zero ground)
            defs = '<linearGradient id="spG" x1="0" y1="0" x2="1" y2="1"><stop offset="0%" stop-color="#030510"/><stop offset="55%" stop-color="#111827"/><stop offset="100%" stop-color="#1e1b4b"/></linearGradient>'
            body = f'''
              <rect x="0" y="0" width="1080" height="1920" fill="url(#spG)"/>
              <ellipse cx="260" cy="640" rx="420" ry="260" fill="#7c3aed" fill-opacity="0.16"/>
              <ellipse cx="820" cy="1280" rx="380" ry="240" fill="#0284c7" fill-opacity="0.15"/>
              {stars}
            '''
        elif layout == "C":
            # Extreme Thermal Split: Blazing Sun left (+120C) vs Deep Freezing Shadow right (-100C)
            defs = '<linearGradient id="spG" x1="0" y1="0" x2="1" y2="0"><stop offset="0%" stop-color="#7c2d12"/><stop offset="48%" stop-color="#0f172a"/><stop offset="100%" stop-color="#020617"/></linearGradient>'
            body = f'''
              <rect x="0" y="0" width="1080" height="1920" fill="url(#spG)"/>
              {stars}
              <circle cx="-110" cy="740" r="410" fill="#fb923c" fill-opacity="0.28"/>
              <circle cx="-110" cy="740" r="300" fill="#facc15" stroke="#ea580c" stroke-width="8"/>
              <polygon points="150,420 1080,180 1080,1480 150,1040" fill="#38bdf8" fill-opacity="0.06"/>
            '''
        else:
            # Layout D: Solar Orbit (distant blazing Sun center-top + orbital rings + Milky Way)
            defs = '<linearGradient id="spG" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#050714"/><stop offset="50%" stop-color="#0c1428"/><stop offset="100%" stop-color="#172554"/></linearGradient>'
            body = f'''
              <rect x="0" y="0" width="1080" height="1920" fill="url(#spG)"/>
              <path d="M-80,1420 Q480,820 1160,320" fill="none" stroke="#818cf8" stroke-opacity="0.16" stroke-width="240"/>
              {stars}
              <circle cx="540" cy="480" r="175" fill="#fb923c" fill-opacity="0.26"/>
              <circle cx="540" cy="480" r="118" fill="#fde047" stroke="#ea580c" stroke-width="6"/>
              <ellipse cx="540" cy="480" rx="460" ry="185" fill="none" stroke="#38bdf8" stroke-opacity="0.35" stroke-width="3" stroke-dasharray="14 10"/>
              <ellipse cx="540" cy="480" rx="680" ry="270" fill="none" stroke="#94a3b8" stroke-opacity="0.25" stroke-width="2.5" stroke-dasharray="10 14"/>
            '''
        return _svg_wrap(defs, body)

    if theme == "rooftop_skyline":
        ground_y = 1460
        parts = [_svg_sky_backdrop(mood, rng, ground_y, theme=theme, head_x=_head_x_from_scene(scene), lightning=_scene_has_lightning_evidence(scene))]
        is_balcony = layout == "D" or (scene and "balcony" in str(scene.get("narration") or "").lower())
        for bx in range(0, 1080, 130):
            bh = rng.randint(460, 920)
            b_col = "#334155" if not is_dark else "#1e293b"
            parts.append(f'<rect x="{bx}" y="{ground_y - bh}" width="118" height="{bh}" fill="{b_col}" stroke="{INK}" stroke-width="4"/>')
            for wy in range(ground_y - bh + 30, ground_y - 40, 56):
                if rng.random() < 0.55:
                    w_fill = "#bae6fd" if not is_dark else "#fde047"
                    parts.append(f'<rect x="{bx+22}" y="{wy}" width="24" height="28" fill="{w_fill}" fill-opacity="0.82"/>')
                    parts.append(f'<rect x="{bx+68}" y="{wy}" width="24" height="28" fill="{w_fill}" fill-opacity="0.82"/>')
        if is_balcony:
            # Apartment Balcony glass railing + potted plant
            parts.append(f'<rect x="0" y="{ground_y-165}" width="1080" height="165" fill="#bae6fd" fill-opacity="0.32" stroke="{INK}" stroke-width="5"/>')
            parts.append(f'<rect x="0" y="{ground_y-175}" width="1080" height="20" fill="#cbd5e1" stroke="{INK}" stroke-width="4.5"/>')
            for rx in range(80, 1080, 220):
                parts.append(f'<rect x="{rx}" y="{ground_y-165}" width="16" height="165" fill="#64748b" stroke="{INK}" stroke-width="3.5"/>')
            parts.append(f'<rect x="0" y="{ground_y}" width="1080" height="460" fill="#94a3b8" stroke="{INK}" stroke-width="5"/>')
            parts.append(_svg_potted_plant(140, ground_y, 1.15))
        else:
            parts.append(f'<rect x="0" y="{ground_y-140}" width="1080" height="140" fill="#475569" stroke="{INK}" stroke-width="5"/>')
            parts.append(f'<rect x="0" y="{ground_y}" width="1080" height="460" fill="#334155" stroke="{INK}" stroke-width="5"/>')
            parts.append(f'<rect x="760" y="{ground_y-210}" width="220" height="210" rx="10" fill="#94a3b8" stroke="{INK}" stroke-width="5"/>')
            parts.append(f'<circle cx="870" cy="{ground_y-105}" r="62" fill="#1e293b" stroke="{INK}" stroke-width="5"/>')
        return _svg_wrap(sky_defs, "\n".join(parts))

    # ── 4. INDOOR ENVIRONMENTS (Perspective-Aware + Mood-Lit) ─────────────────
    persp = _resolve_perspective_mode(scene, theme)
    floor_y = 1040 if persp == "high_floor" else (1580 if persp == "low_dramatic" else 1460)
    is_dark_room = mood in ("3am_dark", "starry_night", "backlit_nightmare", "storm_overcast")
    room_fx = _svg_room_lighting_overlay(mood, theme, floor_y)

    if theme == "living_room":
        w_top, w_bot, w_side = ("#1a2238", "#273452", "#101728") if is_dark_room else ("#f3eadc", "#e4d5be", "#cdb899")
        f_top, f_bot = ("#4a3022", "#2b1a12") if is_dark_room else ("#a06f49", "#6e462b")
        defs = (
            f'<linearGradient id="backWallG" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="{w_top}"/><stop offset="100%" stop-color="{w_bot}"/></linearGradient>'
            f'<linearGradient id="floorG" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="{f_top}"/><stop offset="100%" stop-color="{f_bot}"/></linearGradient>'
        )
        shell = _svg_perspective_room(w_top, w_bot, w_side, f_top, f_bot, floor_y=floor_y)
        win = _svg_window(660, max(380, floor_y - 720), 300, 380, "starry_night" if is_dark_room else mood, rng, blinds=True)
        sofa = f'''
          <ellipse cx="540" cy="{floor_y+140}" rx="340" ry="62" fill="#334155" fill-opacity="0.55" stroke="{INK}" stroke-width="5"/>
          <rect x="130" y="{floor_y-210}" width="420" height="145" rx="18" fill="#475569" stroke="{INK}" stroke-width="6"/>
          <rect x="115" y="{floor_y-140}" width="450" height="105" rx="14" fill="#64748b" stroke="{INK}" stroke-width="6"/>
          <rect x="105" y="{floor_y-170}" width="44" height="150" rx="10" fill="#334155" stroke="{INK}" stroke-width="5"/>
          <rect x="530" y="{floor_y-170}" width="44" height="150" rx="10" fill="#334155" stroke="{INK}" stroke-width="5"/>
          <rect x="260" y="{floor_y+15}" width="260" height="24" rx="6" fill="#7c4a2d" stroke="{INK}" stroke-width="5"/>
          <rect x="285" y="{floor_y+39}" width="18" height="72" fill="#451a03" stroke="{INK}" stroke-width="4"/>
          <rect x="475" y="{floor_y+39}" width="18" height="72" fill="#451a03" stroke="{INK}" stroke-width="4"/>
          <line x1="870" y1="{floor_y}" x2="870" y2="{floor_y-360}" stroke="{INK}" stroke-width="7"/>
          <polygon points="820,{floor_y-420} 920,{floor_y-420} 945,{floor_y-355} 795,{floor_y-355}" fill="#fef08a" stroke="{INK}" stroke-width="4.5"/>
        '''
        return _svg_wrap(defs, shell + win + sofa + room_fx)

    if theme == "work_office":
        if persp == "top_desk":
            defs = (
                '<linearGradient id="deskTopG" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#3a2318"/><stop offset="100%" stop-color="#5c3825"/></linearGradient>'
                '<linearGradient id="darkRoomBg" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#060914"/><stop offset="100%" stop-color="#111827"/></linearGradient>'
            )
            desk_top = f'''
              <rect x="0" y="0" width="1080" height="1920" fill="url(#darkRoomBg)"/>
              <polygon points="0,980 1080,980 1080,1920 0,1920" fill="url(#deskTopG)" stroke="{INK}" stroke-width="8"/>
              <!-- Scattered messy documents + empty coffee mug + dim monitor glow -->
              <rect x="190" y="1140" width="190" height="240" rx="4" transform="rotate(-12 280 1260)" fill="#cbd5e1" stroke="{INK}" stroke-width="4"/>
              <rect x="260" y="1180" width="190" height="240" rx="4" transform="rotate(8 350 1300)" fill="#e2e8f0" stroke="{INK}" stroke-width="4"/>
              <line x1="285" y1="1220" x2="415" y2="1235" stroke="#64748b" stroke-width="5"/>
              <line x1="280" y1="1255" x2="405" y2="1270" stroke="#64748b" stroke-width="5"/>
              <ellipse cx="810" cy="1260" rx="54" ry="42" fill="#f8fafc" stroke="{INK}" stroke-width="5"/>
              <ellipse cx="810" cy="1252" rx="38" ry="26" fill="#1e1b18"/>
              <path d="M862,1245 C892,1245 892,1282 860,1280" fill="none" stroke="{INK}" stroke-width="6"/>
              <rect x="410" y="920" width="320" height="165" rx="10" fill="#0f172a" stroke="{INK}" stroke-width="6"/>
              <rect x="428" y="936" width="284" height="132" fill="#1e293b"/>
              <circle cx="570" cy="1002" r="220" fill="#38bdf8" fill-opacity="0.14"/>
            '''
            return _svg_wrap(defs, desk_top + room_fx)
        w_top, w_bot, w_side = ("#161f33", "#23304d", "#0e1524") if is_dark_room else ("#dbe7f5", "#c4d6eb", "#94a8c4")
        f_top, f_bot = ("#472d20", "#291810") if is_dark_room else ("#9e6d4b", "#6b442b")
        defs = (
            f'<linearGradient id="backWallG" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="{w_top}"/><stop offset="100%" stop-color="{w_bot}"/></linearGradient>'
            f'<linearGradient id="floorG" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="{f_top}"/><stop offset="100%" stop-color="{f_bot}"/></linearGradient>'
        )
        shell = _svg_perspective_room(w_top, w_bot, w_side, f_top, f_bot, floor_y=floor_y)
        win_y = max(360, floor_y - 720)
        whiteboard = (
            f'<rect x="465" y="{win_y + 30}" width="280" height="175" rx="8" fill="#f8fafc" stroke="{INK}" stroke-width="5"/>'
            f'<line x1="490" y1="{win_y + 72}" x2="670" y2="{win_y + 72}" stroke="#3b82f6" stroke-width="6" stroke-linecap="round"/>'
            f'<line x1="490" y1="{win_y + 106}" x2="620" y2="{win_y + 106}" stroke="#94a3b8" stroke-width="5" stroke-linecap="round"/>'
            f'<rect x="680" y="{win_y + 125}" width="38" height="38" rx="3" fill="#fde047" stroke="{INK}" stroke-width="3"/>'
            f'<rect x="630" y="{win_y + 132}" width="36" height="36" rx="3" fill="#fb7185" stroke="{INK}" stroke-width="3"/>'
        )
        water_cooler = (
            f'<rect x="920" y="{floor_y - 185}" width="72" height="185" rx="8" fill="#e2e8f0" stroke="{INK}" stroke-width="5"/>'
            f'<rect x="932" y="{floor_y - 255}" width="48" height="72" rx="14" fill="#38bdf8" fill-opacity="0.78" stroke="{INK}" stroke-width="4.5"/>'
            f'<rect x="942" y="{floor_y - 145}" width="28" height="22" rx="4" fill="#475569"/>'
        )
        if layout in ("A", "C"):
            win = _svg_window(110, win_y, 320, 440, mood, rng, blinds=True)
            shelf = _svg_bookshelf(775, floor_y, 210, 415, rng)
            desk = _svg_desk_and_chair(230, 500, floor_y, 500, rng)
            extra = _svg_potted_plant(130, floor_y, 1.25) + whiteboard
        elif layout == "B":
            win = _svg_window(660, win_y, 310, 420, mood, rng, blinds=False)
            shelf = _svg_bookshelf(80, floor_y, 240, 420, rng)
            desk = _svg_desk_and_chair(360, 500, floor_y, 540, rng)
            extra = whiteboard.replace('x="465"', 'x="355"') + water_cooler
        else:
            win = _svg_window(340, win_y - 20, 400, 430, mood, rng, blinds=True)
            shelf = _svg_bookshelf(80, floor_y, 220, 400, rng)
            desk = _svg_desk_and_chair(330, 460, floor_y, 540, rng)
            extra = _svg_potted_plant(940, floor_y, 1.35) + water_cooler.replace('x="920"', 'x="820"').replace('x="932"', 'x="832"').replace('x="942"', 'x="842"')
        return _svg_wrap(defs, shell + win + extra + shelf + desk + room_fx)

    if theme == "bedroom_night":
        is_morning = mood in ("day_sunny", "morning_sun", "golden_sunset")
        w_top, w_bot, w_side = ("#fef3c7", "#fde68a", "#fcd34d") if is_morning else ("#141b3d", "#232f63", "#0f1530")
        f_top, f_bot = ("#b45309", "#78350f") if is_morning else ("#5c382a", "#382017")
        defs = (
            f'<linearGradient id="backWallG" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="{w_top}"/><stop offset="100%" stop-color="{w_bot}"/></linearGradient>'
            f'<linearGradient id="floorG" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="{f_top}"/><stop offset="100%" stop-color="{f_bot}"/></linearGradient>'
        )
        shell = _svg_perspective_room(w_top, w_bot, w_side, f_top, f_bot, floor_y=floor_y)
        win_mood = mood if is_morning else "starry_night"
        win_y = max(360, floor_y - 720)
        win = _svg_window(650 if layout in ("A", "C") else 140, win_y, 290, 400, win_mood, rng)
        shelf = _svg_bookshelf(80 if layout in ("A", "C") else 780, floor_y, 210, 390, rng)
        bx = 160 if layout != "B" else 520
        bed = f'''
          <!-- Bedside rug & posters -->
          <ellipse cx="540" cy="{floor_y+145}" rx="280" ry="52" fill="#4338ca" fill-opacity="0.65" stroke="{INK}" stroke-width="5"/>
          <ellipse cx="540" cy="{floor_y+145}" rx="230" ry="38" fill="none" stroke="#a5b4fc" stroke-width="3"/>
          <rect x="330" y="{win_y+10}" width="140" height="185" rx="6" fill="#334155" stroke="{INK}" stroke-width="5"/>
          <rect x="346" y="{win_y+26}" width="108" height="153" fill="#38bdf8" stroke="{INK}" stroke-width="2"/>
          <circle cx="400" cy="{win_y+102}" r="32" fill="#facc15"/>
          <!-- Human-scale bed (headboard 235px, mattress 115px) -->
          <ellipse cx="{bx+185}" cy="{floor_y}" rx="195" ry="18" fill="#05070e" fill-opacity="0.35"/>
          <rect x="{bx}" y="{floor_y-235}" width="44" height="235" rx="8" fill="#7c4a2d" stroke="{INK}" stroke-width="6"/>
          <rect x="{bx+44}" y="{floor_y-115}" width="330" height="115" rx="10" fill="#f1f5f9" stroke="{INK}" stroke-width="6"/>
          <rect x="{bx+130}" y="{floor_y-115}" width="244" height="115" rx="10" fill="#e11d48" stroke="{INK}" stroke-width="6"/>
          <path d="M{bx+140},{floor_y-90} Q{bx+240},{floor_y-75} {bx+360},{floor_y-92}" fill="none" stroke="#9f1239" stroke-width="3"/>
          <rect x="{bx+54}" y="{floor_y-146}" width="84" height="36" rx="14" fill="#ffffff" stroke="{INK}" stroke-width="4.5"/>
          <!-- Nightstand & warm lamp -->
          <rect x="{bx+394}" y="{floor_y-135}" width="130" height="135" rx="8" fill="#6d4026" stroke="{INK}" stroke-width="5"/>
          <line x1="{bx+404}" y1="{floor_y-68}" x2="{bx+514}" y2="{floor_y-68}" stroke="{INK}" stroke-width="3"/>
          <circle cx="{bx+459}" cy="{floor_y-100}" r="6" fill="#fde047"/>
          <polygon points="{bx+424},{floor_y-185} {bx+494},{floor_y-185} {bx+510},{floor_y-155} {bx+408},{floor_y-155}" fill="#fef08a" stroke="{INK}" stroke-width="4"/>
          <rect x="{bx+452}" y="{floor_y-155}" width="14" height="20" fill="#94a3b8" stroke="{INK}" stroke-width="3"/>
          <circle cx="{bx+459}" cy="{floor_y-170}" r="95" fill="#fde047" fill-opacity="0.14"/>
        '''
        return _svg_wrap(defs, shell + win + shelf + bed + room_fx)

    if theme == "kitchen_fridge":
        defs = (
            '<linearGradient id="backWallG" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#e2ecf6"/><stop offset="100%" stop-color="#cbd8e8"/></linearGradient>'
            '<linearGradient id="floorG" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#94a3b8"/><stop offset="100%" stop-color="#64748b"/></linearGradient>'
        )
        shell = _svg_perspective_room("#e2ecf6", "#cbd8e8", "#a8bad1", "#94a3b8", "#64748b", tile_lines=True)
        tiles = "".join(f'<line x1="{x}" y1="1040" x2="{x}" y2="{floor_y-160}" stroke="#94a3b8" stroke-opacity="0.45" stroke-width="2"/>' for x in range(80, 720, 70))
        tiles += "".join(f'<line x1="80" y1="{y}" x2="720" y2="{y}" stroke="#94a3b8" stroke-opacity="0.45" stroke-width="2"/>' for y in range(1040, floor_y-160, 55))
        props = f'''
          {tiles}
          <!-- Upper cabinets + range hood -->
          <rect x="85" y="720" width="220" height="175" rx="8" fill="#a86b3e" stroke="{INK}" stroke-width="6"/>
          <line x1="195" y1="720" x2="195" y2="895" stroke="{INK}" stroke-width="3"/>
          <rect x="176" y="795" width="8" height="36" rx="3" fill="#e2e8f0"/><rect x="206" y="795" width="8" height="36" rx="3" fill="#e2e8f0"/>
          <polygon points="370,840 530,840 570,920 330,920" fill="#64748b" stroke="{INK}" stroke-width="5"/>
          <rect x="420" y="690" width="60" height="150" fill="#94a3b8" stroke="{INK}" stroke-width="4"/>
          <!-- Lower counter (160px waist-high) + stove + pot + microwave -->
          <rect x="65" y="{floor_y-160}" width="520" height="160" rx="8" fill="#b4784c" stroke="{INK}" stroke-width="6"/>
          <line x1="238" y1="{floor_y-150}" x2="238" y2="{floor_y}" stroke="{INK}" stroke-width="3"/>
          <line x1="412" y1="{floor_y-150}" x2="412" y2="{floor_y}" stroke="{INK}" stroke-width="3"/>
          <rect x="50" y="{floor_y-178}" width="550" height="24" rx="6" fill="#f8fafc" stroke="{INK}" stroke-width="5"/>
          <rect x="380" y="{floor_y-184}" width="140" height="12" rx="4" fill="#1e293b"/>
          <rect x="410" y="{floor_y-238}" width="80" height="54" rx="6" fill="#ef4444" stroke="{INK}" stroke-width="4"/>
          <rect x="120" y="{floor_y-248}" width="145" height="70" rx="8" fill="#334155" stroke="{INK}" stroke-width="4.5"/>
          <rect x="132" y="{floor_y-236}" width="84" height="46" rx="4" fill="#38bdf8"/>
          <!-- Tall 2-door Fridge (415px tall!) with glowing interior -->
          <rect x="740" y="{floor_y-415}" width="240" height="415" rx="16" fill="#f1f5f9" stroke="{INK}" stroke-width="6"/>
          <rect x="760" y="{floor_y-392}" width="200" height="225" rx="8" fill="#bae6fd" stroke="{INK}" stroke-width="3"/>
          <line x1="760" y1="{floor_y-315}" x2="960" y2="{floor_y-315}" stroke="{INK}" stroke-width="3"/>
          <line x1="760" y1="{floor_y-240}" x2="960" y2="{floor_y-240}" stroke="{INK}" stroke-width="3"/>
          <rect x="780" y="{floor_y-365}" width="32" height="48" rx="4" fill="#ef4444" stroke="{INK}" stroke-width="2.5"/>
          <rect x="824" y="{floor_y-372}" width="38" height="55" rx="4" fill="#facc15" stroke="{INK}" stroke-width="2.5"/>
          <rect x="874" y="{floor_y-355}" width="44" height="38" rx="4" fill="#22c55e" stroke="{INK}" stroke-width="2.5"/>
          <rect x="782" y="{floor_y-285}" width="52" height="42" rx="4" fill="#ffffff" stroke="{INK}" stroke-width="2.5"/>
          <rect x="850" y="{floor_y-292}" width="34" height="49" rx="4" fill="#3b82f6" stroke="{INK}" stroke-width="2.5"/>
          <line x1="740" y1="{floor_y-145}" x2="980" y2="{floor_y-145}" stroke="{INK}" stroke-width="5"/>
          <rect x="758" y="{floor_y-120}" width="14" height="68" rx="5" fill="#94a3b8" stroke="{INK}" stroke-width="2.5"/>
        '''
        return _svg_wrap(defs, shell + props)

    if theme in ("dining_room", "supermarket_pizza"):
        w1, w2 = ("#f5e3cc", "#e8ceb0") if theme == "dining_room" else ("#fff2dc", "#f3d5ae")
        f1, f2 = ("#945b3b", "#6e4026") if theme == "dining_room" else ("#e2e8f0", "#cbd5e1")
        defs = (
            f'<linearGradient id="backWallG" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="{w1}"/><stop offset="100%" stop-color="{w2}"/></linearGradient>'
            f'<linearGradient id="floorG" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="{f1}"/><stop offset="100%" stop-color="{f2}"/></linearGradient>'
        )
        shell = _svg_perspective_room(w1, w2, "#7c4a2d", f1, f2, tile_lines=(theme == "supermarket_pizza"))
        if theme == "dining_room":
            props = f'''
              {_svg_window(660, 740, 290, 380, mood, rng, blinds=False)}
              <rect x="130" y="770" width="210" height="160" rx="8" fill="#d97706" stroke="{INK}" stroke-width="5.5"/>
              <rect x="148" y="788" width="174" height="124" fill="#fef3c7" stroke="{INK}" stroke-width="2"/>
              <!-- Pendant lamp + dining table (y=1300) + chairs -->
              <line x1="540" y1="0" x2="540" y2="700" stroke="{INK}" stroke-width="5"/>
              <polygon points="460,700 620,700 650,765 430,765" fill="#dc2626" stroke="{INK}" stroke-width="5"/>
              <polygon points="430,765 650,765 820,{floor_y} 260,{floor_y}" fill="#fef08a" fill-opacity="0.14"/>
              <rect x="260" y="{floor_y-160}" width="560" height="26" rx="6" fill="#9a5b36" stroke="{INK}" stroke-width="6"/>
              <rect x="295" y="{floor_y-134}" width="28" height="134" fill="#6e3d21" stroke="{INK}" stroke-width="5"/>
              <rect x="757" y="{floor_y-134}" width="28" height="134" fill="#6e3d21" stroke="{INK}" stroke-width="5"/>
              <ellipse cx="540" cy="{floor_y-166}" rx="68" ry="14" fill="#ffffff" stroke="{INK}" stroke-width="4"/>
              <rect x="650" y="{floor_y-212}" width="32" height="52" rx="6" fill="#22c55e" stroke="{INK}" stroke-width="3.5"/>
            '''
        else:
            # supermarket_pizza: colorful shelves + PIZZA neon + checkered counter
            shelves = ""
            for sx_sh in (80, 750):
                shelves += f'<rect x="{sx_sh}" y="{floor_y-420}" width="250" height="420" rx="10" fill="#334155" stroke="{INK}" stroke-width="6"/>'
                for sy_sh in range(floor_y-380, floor_y-60, 95):
                    shelves += f'<line x1="{sx_sh+10}" y1="{sy_sh+58}" x2="{sx_sh+240}" y2="{sy_sh+58}" stroke="#94a3b8" stroke-width="6"/>'
                    for k, bc in enumerate(("#ef4444", "#facc15", "#22c55e", "#38bdf8")):
                        shelves += f'<rect x="{sx_sh+24+k*52}" y="{sy_sh+10}" width="38" height="46" rx="4" fill="{bc}" stroke="{INK}" stroke-width="2.5"/>'
            props = f'''
              {shelves}
              <rect x="330" y="650" width="420" height="110" rx="14" fill="#dc2626" stroke="{INK}" stroke-width="6"/>
              <text x="540" y="724" text-anchor="middle" font-family="sans-serif" font-weight="900" font-size="52" fill="#fef08a">PIZZA MART</text>
              <rect x="355" y="{floor_y-160}" width="370" height="160" rx="8" fill="#fbbf24" stroke="{INK}" stroke-width="6"/>
              <rect x="345" y="{floor_y-176}" width="390" height="22" rx="6" fill="#ffffff" stroke="{INK}" stroke-width="4.5"/>
            '''
        return _svg_wrap(defs, shell + props)

    if theme in ("hospital_room", "science_lab", "human_body_inside", "inside_brain", "bloodstream", "stomach_interior", "lungs_airway", "cellular_micro", "server_datacenter"):
        if theme == "inside_brain":
            defs = (
                '<linearGradient id="brBg" x1="0" y1="0" x2="0" y2="1">'
                '<stop offset="0%" stop-color="#1e1b4b"/><stop offset="52%" stop-color="#312e81"/><stop offset="100%" stop-color="#0f0a2a"/>'
                '</linearGradient>'
                '<radialGradient id="brCore" cx="50%" cy="48%" r="52%">'
                '<stop offset="0%" stop-color="#c084fc" stop-opacity="0.45"/><stop offset="100%" stop-color="#0f0a2a" stop-opacity="0"/>'
                '</radialGradient>'
                '<linearGradient id="brLobe" x1="0" y1="0" x2="1" y2="1">'
                '<stop offset="0%" stop-color="#a855f7" stop-opacity="0.34"/><stop offset="100%" stop-color="#6d28d9" stop-opacity="0.22"/>'
                '</linearGradient>'
            )
            # Unmistakable Brain Hemisphere Silhouette + Sulci/Gyri Folds framing the neural network
            brain_shell = (
                f'<path d="M540,260 C340,240 160,360 120,560 C70,760 110,980 190,1150 C250,1270 390,1340 535,1310 '
                f'C680,1340 830,1270 890,1150 C970,980 1010,760 960,560 C920,360 740,240 540,260 Z" '
                f'fill="url(#brLobe)" stroke="#c4b5fd" stroke-width="10" stroke-opacity="0.55"/>'
                f'<path d="M540,275 C532,560 548,960 540,1295" fill="none" stroke="#ddd6fe" stroke-width="6" stroke-opacity="0.42" stroke-dasharray="18 10"/>'
                f'<path d="M240,460 Q360,410 460,490 T320,640" fill="none" stroke="#c4b5fd" stroke-width="8" stroke-opacity="0.38" stroke-linecap="round"/>'
                f'<path d="M840,460 Q720,410 620,490 T760,640" fill="none" stroke="#c4b5fd" stroke-width="8" stroke-opacity="0.38" stroke-linecap="round"/>'
                f'<path d="M210,820 Q340,770 430,860 T270,1040" fill="none" stroke="#c4b5fd" stroke-width="8" stroke-opacity="0.35" stroke-linecap="round"/>'
                f'<path d="M870,820 Q740,770 650,860 T810,1040" fill="none" stroke="#c4b5fd" stroke-width="8" stroke-opacity="0.35" stroke-linecap="round"/>'
            )
            axons = []
            nodes_pts = [
                (230, 420), (850, 400), (540, 490),
                (310, 660), (550, 720), (770, 680),
                (240, 890), (430, 880), (650, 910), (840, 870),
                (350, 1080), (540, 1060), (730, 1100),
                (310, 1220), (770, 1210), (540, 1280),
            ]
            for idx_a, (x1, y1) in enumerate(nodes_pts):
                for x2, y2 in nodes_pts[idx_a + 1: idx_a + 5]:
                    bend = 42 if (idx_a % 2 == 0) else -42
                    axons.append(f'<path d="M{x1},{y1} Q{(x1+x2)//2 + bend},{(y1+y2)//2 - bend} {x2},{y2}" fill="none" stroke="#818cf8" stroke-width="7" stroke-opacity="0.58"/>')
                    axons.append(f'<path d="M{x1},{y1} Q{(x1+x2)//2 + bend},{(y1+y2)//2 - bend} {x2},{y2}" fill="none" stroke="#e0e7ff" stroke-width="2.4" stroke-opacity="0.82"/>')
            dendrites = "".join(
                f'<path d="M{nx},{ny} L{nx + rng.randint(-85,85)},{ny + rng.randint(-85,85)}" stroke="#a5b4fc" stroke-width="3.5" stroke-opacity="0.55" stroke-linecap="round"/>'
                for nx, ny in nodes_pts for _ in range(3)
            )
            somas = "".join(
                f'<circle cx="{nx}" cy="{ny}" r="{rng.randint(22, 36)}" fill="#7c3aed" stroke="{INK}" stroke-width="5"/>'
                f'<circle cx="{nx}" cy="{ny}" r="{rng.randint(10, 15)}" fill="#fde047" fill-opacity="0.92"/>'
                for nx, ny in nodes_pts
            )
            folds = f'<path d="M0,1470 Q240,1380 540,1455 T1080,1430 L1080,1920 L0,1920 Z" fill="#4c1d95" stroke="{INK}" stroke-width="6"/>'
            return _svg_wrap(defs, f'<rect x="0" y="0" width="1080" height="1920" fill="url(#brBg)"/><rect x="0" y="0" width="1080" height="1920" fill="url(#brCore)"/>' + brain_shell + dendrites + "".join(axons) + somas + folds)
        if theme == "stomach_interior":
            defs = (
                '<linearGradient id="stBg" x1="0" y1="0" x2="0" y2="1">'
                '<stop offset="0%" stop-color="#6b0f2b"/><stop offset="52%" stop-color="#9f1239"/><stop offset="100%" stop-color="#4c0519"/>'
                '</linearGradient>'
                '<linearGradient id="stAcid" x1="0" y1="0" x2="0" y2="1">'
                '<stop offset="0%" stop-color="#bef264"/><stop offset="45%" stop-color="#84cc16"/><stop offset="100%" stop-color="#3f6212"/>'
                '</linearGradient>'
            )
            # Clear J-Shaped Gastric Pouch, Esophagus Entry, Thick Fleshy Rugae Folds & Acid Pool
            rugae = (
                f'<path d="M0,0 H410 Q435,230 330,360 Q140,560 155,950 Q165,1230 300,1360 L0,1480 Z" fill="#be123c" stroke="{INK}" stroke-width="7"/>'
                f'<path d="M1080,0 H670 Q645,230 755,375 Q950,620 935,980 Q925,1235 810,1360 L1080,1480 Z" fill="#be123c" stroke="{INK}" stroke-width="7"/>'
                f'<ellipse cx="540" cy="145" rx="140" ry="62" fill="#4c0519" stroke="#fda4af" stroke-width="8"/>'
                f'<path d="M150,520 Q360,445 540,535 T920,505" fill="none" stroke="#fda4af" stroke-width="18" stroke-opacity="0.46" stroke-linecap="round"/>'
                f'<path d="M170,710 Q380,635 570,730 T915,695" fill="none" stroke="#fda4af" stroke-width="20" stroke-opacity="0.50" stroke-linecap="round"/>'
                f'<path d="M185,905 Q410,825 600,925 T905,885" fill="none" stroke="#fecdd3" stroke-width="18" stroke-opacity="0.45" stroke-linecap="round"/>'
                f'<path d="M220,1085 Q430,1020 605,1105 T875,1075" fill="none" stroke="#fecdd3" stroke-width="14" stroke-opacity="0.40" stroke-linecap="round"/>'
            )
            acid = (
                f'<path d="M0,1215 Q270,1140 540,1230 T1080,1195 L1080,1920 L0,1920 Z" fill="url(#stAcid)" stroke="{INK}" stroke-width="6"/>'
                f'<path d="M0,1285 Q270,1235 540,1305 T1080,1270" fill="none" stroke="#ecfccb" stroke-width="9" stroke-opacity="0.78"/>'
                + "".join(f'<ellipse cx="{cx}" cy="{cy}" rx="{rx}" ry="{int(rx*0.68)}" fill="#facc15" fill-opacity="0.88" stroke="{INK}" stroke-width="4"/>' for cx, cy, rx in [(320, 1235, 48), (690, 1255, 56), (490, 1345, 42)])
                + "".join(f'<circle cx="{rng.randint(180,900)}" cy="{rng.randint(860,1720)}" r="{rng.randint(14,34)}" fill="#bef264" fill-opacity="0.82" stroke="{INK}" stroke-width="3.5"/>' for _ in range(14))
            )
            return _svg_wrap(defs, f'<rect x="0" y="0" width="1080" height="1920" fill="url(#stBg)"/>{rugae}{acid}')
        if theme == "lungs_airway":
            defs = '<linearGradient id="luBg" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#4c0519"/><stop offset="55%" stop-color="#881337"/><stop offset="100%" stop-color="#3b0712"/></linearGradient>'
            trachea = (
                f'<path d="M475,0 V520 L230,860 M605,0 V520 L850,860" fill="none" stroke="#fda4af" stroke-width="46" stroke-linecap="round" stroke-linejoin="round" stroke-opacity="0.52"/>'
                f'<path d="M495,0 V520 L230,860 M585,0 V520 L850,860" fill="none" stroke="#fecdd3" stroke-width="18" stroke-linecap="round" stroke-opacity="0.68"/>'
            )
            rings = "".join(f'<ellipse cx="540" cy="{150 + k*92}" rx="95" ry="22" fill="none" stroke="#ffe4e6" stroke-width="10" stroke-opacity="0.55"/>' for k in range(5))
            alveoli = "".join(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="#fb7185" fill-opacity="0.72" stroke="{INK}" stroke-width="4.5"/><circle cx="{cx-r*0.25}" cy="{cy-r*0.25}" r="{r*0.32}" fill="#ffe4e6" fill-opacity="0.65"/>' for cx, cy, r in [(180, 740, 68), (290, 860, 74), (170, 960, 62), (890, 750, 72), (790, 870, 70), (900, 980, 64), (420, 980, 64), (660, 990, 66), (540, 1080, 76)])
            floor_p = f'<path d="M0,1460 Q280,1405 540,1455 T1080,1445 L1080,1920 L0,1920 Z" fill="#be123c" stroke="{INK}" stroke-width="6"/>'
            return _svg_wrap(defs, f'<rect x="0" y="0" width="1080" height="1920" fill="url(#luBg)"/>{trachea}{rings}{alveoli}{floor_p}')
        if theme == "cellular_micro":
            defs = (
                '<linearGradient id="ceBg" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#042f2e"/><stop offset="55%" stop-color="#115e59"/><stop offset="100%" stop-color="#021f1e"/></linearGradient>'
                '<radialGradient id="ceScope" cx="50%" cy="48%" r="48%"><stop offset="0%" stop-color="#2dd4bf" stop-opacity="0.34"/><stop offset="100%" stop-color="#042f2e" stop-opacity="0"/></radialGradient>'
            )
            main_cell = (
                f'<ellipse cx="540" cy="840" rx="410" ry="490" fill="#0f766e" fill-opacity="0.58" stroke="#5eead4" stroke-width="14"/>'
                f'<ellipse cx="540" cy="840" rx="382" ry="460" fill="none" stroke="#99f6e4" stroke-width="4" stroke-dasharray="16 12" stroke-opacity="0.6"/>'
                f'<circle cx="540" cy="810" r="135" fill="#14b8a6" fill-opacity="0.82" stroke="{INK}" stroke-width="6"/>'
                f'<circle cx="515" cy="785" r="52" fill="#99f6e4" fill-opacity="0.85"/>'
            )
            cent_pts = [(300, 600), (760, 630), (320, 1060), (750, 1050)]
            organelles = "".join(
                f'<ellipse cx="{cx}" cy="{cy}" rx="68" ry="34" transform="rotate({rng.randint(-35,35)} {cx} {cy})" fill="#f59e0b" fill-opacity="0.85" stroke="{INK}" stroke-width="4.5"/>'
                for cx, cy in cent_pts
            )
            membrane = f'<path d="M0,1470 Q280,1410 540,1475 T1080,1445 L1080,1920 L0,1920 Z" fill="#0f766e" stroke="{INK}" stroke-width="6"/>'
            return _svg_wrap(defs, f'<rect x="0" y="0" width="1080" height="1920" fill="url(#ceBg)"/><rect x="0" y="0" width="1080" height="1920" fill="url(#ceScope)"/>{main_cell}{organelles}{membrane}')
        if theme in ("human_body_inside", "bloodstream"):
            # Rich 3D Artery Tunnel + Branching Capillaries + Cholesterol Plaques + Biconcave RBCs
            c1, c2, c3 = ("#7f1d1d", "#450a0a", "#b91c1c") if (theme == "bloodstream" or layout in ("A", "C")) else (("#1e3a8a", "#0f172a", "#1d4ed8") if layout == "B" else ("#4c1d95", "#1e1b4b", "#6d28d9"))
            defs = f'<linearGradient id="ocG" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="{c1}"/><stop offset="55%" stop-color="{c2}"/><stop offset="100%" stop-color="#140404"/></linearGradient>'
            plaques = (
                f'<path d="M85,560 Q235,640 195,880 Q155,1070 90,1150 Z" fill="#facc15" fill-opacity="0.86" stroke="{INK}" stroke-width="5"/>'
                f'<path d="M995,620 Q855,700 885,930 Q915,1120 990,1190 Z" fill="#eab308" fill-opacity="0.84" stroke="{INK}" stroke-width="5"/>'
                f'<circle cx="235" cy="790" r="34" fill="#fde047" stroke="{INK}" stroke-width="4"/>'
                f'<circle cx="850" cy="860" r="30" fill="#fde047" stroke="{INK}" stroke-width="4"/>'
            )
            cells = "".join(
                f'<ellipse cx="{cx}" cy="{cy}" rx="{rx}" ry="{int(rx*0.62)}" transform="rotate({rot_a} {cx} {cy})" fill="#ef4444" fill-opacity="0.90" stroke="{INK}" stroke-width="4.5"/>'
                f'<ellipse cx="{cx}" cy="{cy}" rx="{int(rx*0.52)}" ry="{int(rx*0.30)}" transform="rotate({rot_a} {cx} {cy})" fill="#7f1d1d" fill-opacity="0.78"/>'
                for cx, cy, rx, rot_a in [
                    (310, 580, 56, -18), (540, 720, 66, 12), (760, 610, 52, -28),
                    (380, 910, 68, 22), (650, 970, 58, -14), (500, 1150, 64, 8),
                    (270, 1180, 48, 30), (790, 1210, 54, -22), (560, 490, 48, 15),
                ]
            )
            body = f'''
              <rect x="0" y="0" width="1080" height="1920" fill="url(#ocG)"/>
              <ellipse cx="540" cy="880" rx="465" ry="635" fill="{c2}" fill-opacity="0.58" stroke="{c3}" stroke-width="24"/>
              <ellipse cx="540" cy="880" rx="295" ry="405" fill="#090306" fill-opacity="0.50" stroke="#f87171" stroke-width="10" stroke-opacity="0.45"/>
              <path d="M0,1460 Q280,1410 540,1465 T1080,1440 L1080,1920 L0,1920 Z" fill="{c3}" stroke="{INK}" stroke-width="5"/>
              {plaques}{cells}
            '''
            return _svg_wrap(defs, body)
        if theme == "server_datacenter":
            defs = (
                '<linearGradient id="backWallG" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#090d1a"/><stop offset="100%" stop-color="#111827"/></linearGradient>'
                '<linearGradient id="floorG" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#1e293b"/><stop offset="100%" stop-color="#0f172a"/></linearGradient>'
            )
            shell = _svg_perspective_room("#090d1a", "#111827", "#05070e", "#1e293b", "#0f172a", tile_lines=True)
            racks = ""
            rack_xs = (85, 765) if layout in ("A", "C") else (65, 315, 785)
            for rx in rack_xs:
                racks += f'<rect x="{rx}" y="{floor_y-440}" width="220" height="440" rx="10" fill="#1e293b" stroke="{INK}" stroke-width="6"/>'
                for ly in range(floor_y-400, floor_y-40, 48):
                    led_c = "#22d3ee" if (ly // 48) % 2 == 0 else ("#ef4444" if layout == "D" else "#34d399")
                    racks += f'<rect x="{rx+22}" y="{ly}" width="176" height="24" rx="4" fill="#0f172a"/><circle cx="{rx+42}" cy="{ly+12}" r="6" fill="{led_c}"/><circle cx="{rx+66}" cy="{ly+12}" r="6" fill="#38bdf8"/>'
            term = f'<rect x="360" y="680" width="360" height="240" rx="12" fill="#020617" stroke="#22d3ee" stroke-width="5"/><text x="540" y="812" text-anchor="middle" font-family="monospace" font-weight="700" font-size="38" fill="#22d3ee">AI CORE // SYS</text>'
            return _svg_wrap(defs, shell + term + racks)

        w1, w2 = ("#d9f0f5", "#b7e1eb") if theme == "hospital_room" else ("#0f1f36", "#1a3556")
        f1, f2 = ("#9bc4d1", "#6ea0b0") if theme == "hospital_room" else ("#1e293b", "#0f172a")
        defs = (
            f'<linearGradient id="backWallG" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="{w1}"/><stop offset="100%" stop-color="{w2}"/></linearGradient>'
            f'<linearGradient id="floorG" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="{f1}"/><stop offset="100%" stop-color="{f2}"/></linearGradient>'
        )
        shell = _svg_perspective_room(w1, w2, "#0d1b2a", f1, f2, tile_lines=True)
        if theme == "hospital_room":
            bed_x = 96 if layout in ("A", "C") else 640
            ecg_x = 775 if layout in ("A", "C") else 100
            win_x = 380 if layout != "B" else 650
            xray = '<rect x="420" y="720" width="240" height="280" rx="10" fill="#0f172a" stroke="#e2e8f0" stroke-width="6"/><ellipse cx="540" cy="830" rx="68" ry="82" fill="none" stroke="#94a3b8" stroke-width="8"/>' if layout == "C" else ""
            props = f'''
              {_svg_window(win_x, 720, 290, 360, mood, rng, blinds=True)}
              <rect x="120" y="750" width="120" height="120" rx="12" fill="#ffffff" stroke="{INK}" stroke-width="5"/>
              <rect x="144" y="796" width="72" height="26" fill="#ef4444"/><rect x="167" y="773" width="26" height="72" fill="#ef4444"/>
              {xray}
              <rect x="{bed_x-26}" y="{floor_y-220}" width="26" height="190" rx="6" fill="#94a3b8" stroke="{INK}" stroke-width="5"/>
              <rect x="{bed_x}" y="{floor_y-145}" width="320" height="92" rx="10" fill="#f8fafc" stroke="{INK}" stroke-width="5.5"/>
              <rect x="{bed_x+94}" y="{floor_y-145}" width="226" height="92" rx="10" fill="#38bdf8" stroke="{INK}" stroke-width="5.5"/>
              <rect x="{bed_x+12}" y="{floor_y-172}" width="72" height="32" rx="12" fill="#ffffff" stroke="{INK}" stroke-width="4"/>
              <line x1="720" y1="{floor_y}" x2="720" y2="{floor_y-440}" stroke="{INK}" stroke-width="7"/>
              <rect x="692" y="{floor_y-410}" width="44" height="76" rx="8" fill="#bae6fd" stroke="{INK}" stroke-width="4"/>
              <rect x="{ecg_x}" y="{floor_y-280}" width="205" height="145" rx="14" fill="#1e293b" stroke="{INK}" stroke-width="6"/>
              <rect x="{ecg_x+20}" y="{floor_y-260}" width="165" height="105" rx="6" fill="#0f172a"/>
              <polyline points="{ecg_x+30},{floor_y-200} {ecg_x+70},{floor_y-200} {ecg_x+87},{floor_y-242} {ecg_x+103},{floor_y-172} {ecg_x+119},{floor_y-218} {ecg_x+175},{floor_y-200}" fill="none" stroke="#34d399" stroke-width="5"/>
              <rect x="{ecg_x+92}" y="{floor_y-135}" width="22" height="135" fill="#64748b" stroke="{INK}" stroke-width="4"/>
            '''
        else:
            bench_x = 90 if layout in ("A", "C") else 590
            tank_x = 770 if layout in ("A", "C") else 130
            props = f'''
              <rect x="240" y="680" width="600" height="320" rx="18" fill="#0891b2" fill-opacity="0.35" stroke="#22d3ee" stroke-width="5.5"/>
              <circle cx="400" cy="840" r="88" fill="none" stroke="#67e8f9" stroke-width="5" stroke-dasharray="20 10"/>
              <circle cx="400" cy="840" r="52" fill="#22d3ee" fill-opacity="0.3"/>
              <rect x="530" y="750" width="250" height="22" rx="6" fill="#38bdf8"/><rect x="530" y="795" width="190" height="18" rx="6" fill="#818cf8"/><rect x="530" y="838" width="220" height="18" rx="6" fill="#34d399"/>
              <rect x="{bench_x}" y="{floor_y-160}" width="370" height="160" rx="8" fill="#334155" stroke="{INK}" stroke-width="6"/>
              <rect x="{bench_x-12}" y="{floor_y-176}" width="394" height="22" rx="5" fill="#64748b" stroke="{INK}" stroke-width="4.5"/>
              <path d="M{bench_x+70},{floor_y-176} L{bench_x+70},{floor_y-260} L{bench_x+110},{floor_y-260}" fill="none" stroke="#cbd5e1" stroke-width="14" stroke-linecap="round"/>
              <rect x="{bench_x+165}" y="{floor_y-242}" width="32" height="66" rx="10" fill="#22c55e" fill-opacity="0.8" stroke="{INK}" stroke-width="3.5"/>
              <rect x="{bench_x+212}" y="{floor_y-256}" width="32" height="80" rx="10" fill="#a855f7" fill-opacity="0.8" stroke="{INK}" stroke-width="3.5"/>
              <rect x="{tank_x}" y="{floor_y-410}" width="150" height="410" rx="70" fill="#0f172a" stroke="{INK}" stroke-width="6"/>
              <rect x="{tank_x+20}" y="{floor_y-360}" width="110" height="310" rx="52" fill="#22c55e" fill-opacity="0.45" stroke="#4ade80" stroke-width="4"/>
            '''
        return _svg_wrap(defs, shell + props)

    if theme in ("school_classroom", "gym_fitness", "subway_train", "bathroom_mirror", "underground_bunker", "bathroom_bathtub", "swimming_pool", "flooded_room", "elevator_cabin", "bank_vault", "courtroom_trial", "airplane_cabin"):
        pal_map = {
            "school_classroom": ("#efe3ca", "#dcc8a4", "#9e7049", "#754f30"),
            "gym_fitness":      ("#1e293b", "#334155", "#0f172a", "#1e293b"),
            "subway_train":     ("#cbd5e1", "#94a3b8", "#334155", "#1e293b"),
            "bathroom_mirror":  ("#cce8f4", "#b4d9ec", "#d8e6f0", "#adc4d4"),
            "bathroom_bathtub": ("#bae6fd", "#93d5f5", "#e2f1f8", "#cbd5e1"),
            "swimming_pool":    ("#38bdf8", "#bae6fd", "#e2e8f0", "#cbd5e1"),
            "flooded_room":     ("#64748b", "#475569", "#0ea5e9", "#0369a1"),
            "elevator_cabin":   ("#475569", "#334155", "#1e293b", "#0f172a"),
            "underground_bunker": ("#242933", "#323947", "#181c24", "#0f1218"),
            "bank_vault":       ("#334155", "#1e293b", "#0f172a", "#020617"),
            "courtroom_trial":  ("#78350f", "#451a03", "#92400e", "#78350f"),
            "airplane_cabin":   ("#e2e8f0", "#cbd5e1", "#334155", "#1e293b"),
        }
        w1, w2, f1, f2 = pal_map[theme]
        defs = (
            f'<linearGradient id="backWallG" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="{w1}"/><stop offset="100%" stop-color="{w2}"/></linearGradient>'
            f'<linearGradient id="floorG" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="{f1}"/><stop offset="100%" stop-color="{f2}"/></linearGradient>'
        )
        shell = _svg_perspective_room(w1, w2, "#1e2433", f1, f2, tile_lines=(theme != "school_classroom"))
        if theme == "bathroom_bathtub":
            tiles = "".join(f'<line x1="{x}" y1="680" x2="{x}" y2="{floor_y}" stroke="#7dd3fc" stroke-opacity="0.45" stroke-width="2"/>' for x in range(80, 1020, 90))
            tiles += "".join(f'<line x1="80" y1="{y}" x2="1000" y2="{y}" stroke="#7dd3fc" stroke-opacity="0.45" stroke-width="2"/>' for y in range(680, floor_y, 75))
            props = f'''
              {tiles}
              <!-- Frosted window + Showerhead + Shampoo Shelf + Towel Rack -->
              {_svg_window(120, 720, 230, 310, mood, rng, blinds=True)}
              <line x1="780" y1="680" x2="780" y2="920" stroke="#94a3b8" stroke-width="12"/>
              <polygon points="735,920 825,920 845,952 715,952" fill="#cbd5e1" stroke="{INK}" stroke-width="4.5"/>
              <rect x="850" y="990" width="130" height="20" rx="5" fill="#f8fafc" stroke="{INK}" stroke-width="4"/>
              <rect x="865" y="930" width="32" height="60" rx="6" fill="#38bdf8" stroke="{INK}" stroke-width="3"/>
              <rect x="910" y="915" width="36" height="75" rx="6" fill="#f472b6" stroke="{INK}" stroke-width="3"/>
              <rect x="115" y="1140" width="130" height="190" rx="8" fill="#fb7185" stroke="{INK}" stroke-width="4.5"/>
            '''
        elif theme == "swimming_pool":
            props = f'''
              {_svg_sky_backdrop(mood, rng, 1060, theme=theme, head_x=_head_x_from_scene(scene), lightning=_scene_has_lightning_evidence(scene))}
              <rect x="0" y="1060" width="1080" height="400" fill="#e2e8f0" stroke="{INK}" stroke-width="5"/>
              <rect x="85" y="760" width="190" height="300" rx="10" fill="#334155" stroke="{INK}" stroke-width="5"/>
              <rect x="850" y="980" width="24" height="360" fill="#94a3b8" stroke="{INK}" stroke-width="4"/>
              <rect x="920" y="980" width="24" height="360" fill="#94a3b8" stroke="{INK}" stroke-width="4"/>
              <rect x="0" y="1360" width="1080" height="560" fill="#0284c7" stroke="{INK}" stroke-width="5"/>
            '''
        elif theme == "flooded_room":
            props = f'''
              {_svg_window(370, 720, 340, 380, "storm_overcast", rng)}
              <rect x="90" y="880" width="180" height="140" rx="8" fill="#64748b" stroke="{INK}" stroke-width="5"/>
              <rect x="810" y="920" width="170" height="160" rx="8" fill="#92400e" stroke="{INK}" stroke-width="5"/>
            '''
        elif theme == "elevator_cabin":
            props = f'''
              <rect x="280" y="700" width="520" height="760" fill="#94a3b8" stroke="{INK}" stroke-width="6"/>
              <line x1="540" y1="700" x2="540" y2="1460" stroke="{INK}" stroke-width="6"/>
              <rect x="470" y="610" width="140" height="64" rx="8" fill="#0f172a" stroke="{INK}" stroke-width="4"/>
              <rect x="845" y="960" width="85" height="220" rx="8" fill="#1e293b" stroke="{INK}" stroke-width="4.5"/>
              <circle cx="888" cy="1020" r="14" fill="#ef4444"/><circle cx="888" cy="1070" r="14" fill="#fde047"/>
            '''
        elif theme == "school_classroom":
            props = f'''
              <rect x="170" y="680" width="740" height="360" rx="10" fill="#1e5631" stroke="#7c4a2d" stroke-width="14"/>
              <line x1="230" y1="780" x2="480" y2="780" stroke="#fef9c3" stroke-opacity="0.7" stroke-width="6" stroke-linecap="round"/>
              <line x1="230" y1="835" x2="640" y2="835" stroke="#fef9c3" stroke-opacity="0.55" stroke-width="5" stroke-linecap="round"/>
              <circle cx="750" cy="840" r="64" fill="none" stroke="#38bdf8" stroke-width="5"/>
              <rect x="90" y="{floor_y-160}" width="250" height="160" rx="6" fill="#c48a58" stroke="{INK}" stroke-width="5.5"/>
              <rect x="740" y="{floor_y-160}" width="250" height="160" rx="6" fill="#c48a58" stroke="{INK}" stroke-width="5.5"/>
              <rect x="140" y="{floor_y-210}" width="90" height="50" rx="4" fill="#ef4444" stroke="{INK}" stroke-width="3.5"/>
              {_svg_bookshelf(780, floor_y-160, 170, 150, rng)}
            '''
        elif theme == "gym_fitness":
            props = f'''
              <rect x="130" y="720" width="820" height="460" rx="12" fill="#475569" fill-opacity="0.55" stroke="{INK}" stroke-width="6"/>
              <polygon points="150,740 420,740 240,1160 150,1160" fill="#ffffff" fill-opacity="0.10"/>
              <!-- Treadmill + Weight Rack -->
              <rect x="85" y="{floor_y-235}" width="24" height="235" rx="6" fill="#334155" stroke="{INK}" stroke-width="5"/>
              <rect x="70" y="{floor_y-260}" width="120" height="46" rx="8" fill="#0f172a" stroke="{INK}" stroke-width="4.5"/>
              <rect x="85" y="{floor_y-48}" width="290" height="48" rx="10" fill="#0f172a" stroke="{INK}" stroke-width="5"/>
              <rect x="735" y="{floor_y-190}" width="265" height="190" rx="8" fill="#1e293b" stroke="{INK}" stroke-width="5.5"/>
              <line x1="755" y1="{floor_y-125}" x2="980" y2="{floor_y-125}" stroke="#94a3b8" stroke-width="8"/>
              <line x1="755" y1="{floor_y-65}" x2="980" y2="{floor_y-65}" stroke="#94a3b8" stroke-width="8"/>
            '''
        elif theme == "subway_train":
            props = f'''
              {_svg_window(110, 730, 270, 290, "cyber_neon", rng)}
              {_svg_window(700, 730, 270, 290, "cyber_neon", rng)}
              <rect x="425" y="730" width="230" height="620" rx="8" fill="#94a3b8" stroke="{INK}" stroke-width="5"/>
              <line x1="540" y1="730" x2="540" y2="1350" stroke="{INK}" stroke-width="5"/>
              <line x1="40" y1="670" x2="1040" y2="670" stroke="#e2e8f0" stroke-width="12"/>
              <rect x="80" y="{floor_y-125}" width="320" height="125" rx="10" fill="#2563eb" stroke="{INK}" stroke-width="5.5"/>
              <rect x="680" y="{floor_y-125}" width="320" height="125" rx="10" fill="#2563eb" stroke="{INK}" stroke-width="5.5"/>
            '''
        elif theme == "bathroom_mirror":
            props = f'''
              <ellipse cx="540" cy="910" rx="185" ry="235" fill="#bae6fd" stroke="{INK}" stroke-width="6"/>
              <polygon points="410,770 500,720 620,1040 520,1090" fill="#ffffff" fill-opacity="0.32"/>
              <rect x="300" y="{floor_y-160}" width="480" height="160" rx="10" fill="#f8fafc" stroke="{INK}" stroke-width="6"/>
              <rect x="490" y="{floor_y-225}" width="100" height="65" rx="6" fill="#cbd5e1" stroke="{INK}" stroke-width="4"/>
              <rect x="340" y="{floor_y-215}" width="32" height="55" rx="6" fill="#38bdf8" stroke="{INK}" stroke-width="3"/>
              <rect x="705" y="{floor_y-225}" width="36" height="65" rx="6" fill="#f472b6" stroke="{INK}" stroke-width="3"/>
            '''
        elif theme == "bank_vault":
            props = f'''
              <!-- Giant Circular Steel Vault Door + Gold Bullion Shelf -->
              <circle cx="540" cy="{floor_y-250}" r="250" fill="#64748b" stroke="{INK}" stroke-width="8"/>
              <circle cx="540" cy="{floor_y-250}" r="185" fill="#475569" stroke="{INK}" stroke-width="5"/>
              <circle cx="540" cy="{floor_y-250}" r="62" fill="#94a3b8" stroke="{INK}" stroke-width="5"/>
              <line x1="540" y1="{floor_y-380}" x2="540" y2="{floor_y-120}" stroke="#cbd5e1" stroke-width="14"/>
              <line x1="410" y1="{floor_y-250}" x2="670" y2="{floor_y-250}" stroke="#cbd5e1" stroke-width="14"/>
              <rect x="85" y="{floor_y-210}" width="180" height="210" rx="8" fill="#1e293b" stroke="{INK}" stroke-width="5"/>
              <rect x="105" y="{floor_y-170}" width="140" height="32" rx="4" fill="#facc15" stroke="{INK}" stroke-width="3"/>
              <rect x="105" y="{floor_y-120}" width="140" height="32" rx="4" fill="#eab308" stroke="{INK}" stroke-width="3"/>
            '''
        elif theme == "courtroom_trial":
            props = f'''
              <!-- Judge Bench + Scales of Justice Emblem + Wooden Paneling -->
              <rect x="260" y="{floor_y-270}" width="560" height="270" rx="8" fill="#7c4a2d" stroke="{INK}" stroke-width="6"/>
              <rect x="245" y="{floor_y-290}" width="590" height="26" rx="6" fill="#9a5b36" stroke="{INK}" stroke-width="5"/>
              <circle cx="540" cy="790" r="95" fill="#fbbf24" fill-opacity="0.2" stroke="#fbbf24" stroke-width="5"/>
              <line x1="470" y1="790" x2="610" y2="790" stroke="#fbbf24" stroke-width="7"/>
              <line x1="540" y1="730" x2="540" y2="855" stroke="#fbbf24" stroke-width="7"/>
            '''
        elif theme == "airplane_cabin":
            props = f'''
              <!-- Airplane Cabin Windows + Overhead Bins + Passenger Seats -->
              <rect x="120" y="680" width="840" height="90" rx="18" fill="#f1f5f9" stroke="{INK}" stroke-width="5"/>
              <rect x="150" y="830" width="110" height="160" rx="45" fill="#38bdf8" stroke="{INK}" stroke-width="6"/>
              <rect x="485" y="830" width="110" height="160" rx="45" fill="#38bdf8" stroke="{INK}" stroke-width="6"/>
              <rect x="820" y="830" width="110" height="160" rx="45" fill="#38bdf8" stroke="{INK}" stroke-width="6"/>
              <rect x="100" y="{floor_y-180}" width="210" height="180" rx="16" fill="#1d4ed8" stroke="{INK}" stroke-width="5"/>
              <rect x="770" y="{floor_y-180}" width="210" height="180" rx="16" fill="#1d4ed8" stroke="{INK}" stroke-width="5"/>
            '''
        else:
            props = f'''
              <!-- Blast Door with gear rivets + pipes + hazard stripe -->
              <circle cx="540" cy="{floor_y-235}" r="235" fill="#475569" stroke="{INK}" stroke-width="8"/>
              <circle cx="540" cy="{floor_y-235}" r="165" fill="#334155" stroke="{INK}" stroke-width="5"/>
              <line x1="540" y1="{floor_y-370}" x2="540" y2="{floor_y-100}" stroke="#94a3b8" stroke-width="14"/>
              <line x1="405" y1="{floor_y-235}" x2="675" y2="{floor_y-235}" stroke="#94a3b8" stroke-width="14"/>
              <rect x="85" y="720" width="52" height="720" fill="#64748b" stroke="{INK}" stroke-width="5"/>
              <rect x="945" y="720" width="52" height="720" fill="#64748b" stroke="{INK}" stroke-width="5"/>
              <rect x="0" y="{floor_y-24}" width="1080" height="24" fill="#eab308" stroke="{INK}" stroke-width="4.5"/>
            '''
        return _svg_wrap(defs, shell + props)

    # ── 4B. HAUNTED MANSION & PITCH BLACK VOID (Gothic Cinema) ───────────────
    if theme == "pitch_black_void":
        defs = (
            '<linearGradient id="backWallG" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#020308"/><stop offset="100%" stop-color="#090c18"/></linearGradient>'
            '<linearGradient id="floorG" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#110e16"/><stop offset="100%" stop-color="#040407"/></linearGradient>'
            '<radialGradient id="spotGlow" cx="50%" cy="62%" r="44%"><stop offset="0%" stop-color="#38bdf8" stop-opacity="0.18"/><stop offset="100%" stop-color="#000000" stop-opacity="0"/></radialGradient>'
        )
        shell = _svg_perspective_room("#020308", "#090c18", "#020205", "#110e16", "#040407", trim_col="#0c0a12")
        cone = '<polygon points="480,0 600,0 840,1580 240,1580" fill="#bae6fd" fill-opacity="0.07"/><rect x="0" y="0" width="1080" height="1920" fill="url(#spotGlow)"/>'
        return _svg_wrap(defs, shell + cone)

    if theme == "haunted_mansion":
        narr_low = f"{scene.get('narration', '')} {scene.get('bg_description', '')}".lower() if scene else ""
        defs = (
            '<linearGradient id="backWallG" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#0c1022"/><stop offset="100%" stop-color="#1e162b"/></linearGradient>'
            '<linearGradient id="floorG" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#3b2316"/><stop offset="100%" stop-color="#180d08"/></linearGradient>'
        )
        shell = _svg_perspective_room("#0c1022", "#1e162b", "#090b18", "#3b2316", "#180d08", trim_col="#291711")
        # Wainscoting dark wood paneling + cobwebs
        wainscot = (
            f'<rect x="108" y="1120" width="864" height="314" fill="#24140e" stroke="{INK}" stroke-width="5"/>'
            + "".join(f'<rect x="{138 + k*140}" y="1150" width="110" height="250" rx="4" fill="#1b0f0a" stroke="{INK}" stroke-width="3.5"/>' for k in range(6))
            + '<path d="M108,82 Q210,140 280,82 M108,160 Q190,190 230,82" fill="none" stroke="#94a3b8" stroke-opacity="0.32" stroke-width="3"/>'
            + '<path d="M972,82 Q870,140 800,82 M972,160 Q890,190 850,82" fill="none" stroke="#94a3b8" stroke-opacity="0.32" stroke-width="3"/>'
        )
        if "mirror" in narr_low or "crimson" in narr_low or "gương" in narr_low:
            # Cracked Antique Ornate Vanity Mirror dripping crimson liquid
            focal = (
                f'<ellipse cx="640" cy="790" rx="205" ry="285" fill="#92400e" stroke="{INK}" stroke-width="7"/>'
                f'<ellipse cx="640" cy="790" rx="172" ry="250" fill="#1e293b" stroke="#b45309" stroke-width="6"/>'
                '<polygon points="530,610 620,560 735,950 645,1000" fill="#93c5fd" fill-opacity="0.16"/>'
                '<polyline points="560,620 645,765 745,720 635,890 690,1010" fill="none" stroke="#e2e8f0" stroke-width="4.5"/>'
                '<path d="M585,990 L585,1135 Q585,1155 597,1135 L597,1005 Z" fill="#dc2626" stroke="#450a0a" stroke-width="3"/>'
                '<path d="M642,1025 L642,1210 Q642,1235 658,1210 L658,1025 Z" fill="#b91c1c" stroke="#450a0a" stroke-width="3"/>'
                '<path d="M695,985 L695,1105 Q695,1122 708,1105 L708,992 Z" fill="#ef4444" stroke="#450a0a" stroke-width="3"/>'
                '<circle cx="650" cy="1265" r="9" fill="#dc2626"/>'
                f'<rect x="470" y="1190" width="340" height="245" rx="8" fill="#3f2014" stroke="{INK}" stroke-width="6"/>'
            )
        elif "brick" in narr_low or "door" in narr_low or "entrance" in narr_low or "cửa" in narr_low:
            # Heavy wooden front entrance completely bricked over!
            bricks = []
            for row_i, by in enumerate(range(620, 1430, 54)):
                off = 32 if row_i % 2 else 0
                for bx in range(365, 705, 72):
                    w_b = min(68, 715 - (bx + off))
                    if w_b > 18:
                        bricks.append(f'<rect x="{bx + off}" y="{by}" width="{w_b}" height="48" rx="3" fill="#7f1d1d" stroke="{INK}" stroke-width="3.5"/>')
            focal = (
                f'<rect x="335" y="585" width="410" height="850" rx="14" fill="#451a03" stroke="{INK}" stroke-width="8"/>'
                + "".join(bricks)
                + f'<rect x="315" y="565" width="450" height="34" rx="6" fill="#291509" stroke="{INK}" stroke-width="6"/>'
            )
        elif layout in ("B", "D") or "upstairs" in narr_low or "stair" in narr_low:
            # Grand creaking wooden staircase + flickering wall sconces
            steps = "".join(
                f'<rect x="{440 + s_i*48}" y="{1410 - s_i*52}" width="{490 - s_i*48}" height="52" fill="#4a2818" stroke="{INK}" stroke-width="5"/>'
                for s_i in range(8)
            )
            focal = (
                steps
                + f'<line x1="440" y1="1410" x2="824" y2="994" stroke="#78350f" stroke-width="18"/>'
                + f'<rect x="210" y="650" width="150" height="210" rx="6" fill="#1e1b4b" stroke="#92400e" stroke-width="8"/>'
                + '<circle cx="265" cy="735" r="7" fill="#ef4444"/><circle cx="305" cy="735" r="7" fill="#ef4444"/>'
            )
        else:
            # Gothic Grand Hallway: Moonlit tall arched window + brass chandelier + moonlight floor shaft
            focal = (
                f'<path d="M400,980 L400,520 Q540,340 680,520 L680,980 Z" fill="#0f172a" stroke="{INK}" stroke-width="8"/>'
                '<circle cx="585" cy="535" r="46" fill="#e2e8f0" fill-opacity="0.9"/>'
                f'<line x1="540" y1="415" x2="540" y2="980" stroke="{INK}" stroke-width="6"/>'
                f'<line x1="400" y1="710" x2="680" y2="710" stroke="{INK}" stroke-width="6"/>'
                '<polygon points="400,980 680,980 860,1680 220,1680" fill="#38bdf8" fill-opacity="0.11"/>'
                f'<line x1="540" y1="0" x2="540" y2="210" stroke="{INK}" stroke-width="7"/>'
                f'<path d="M410,210 Q540,280 670,210" fill="none" stroke="#b45309" stroke-width="10"/>'
                '<circle cx="410" cy="192" r="12" fill="#fde047" fill-opacity="0.8"/><circle cx="670" cy="192" r="12" fill="#fde047" fill-opacity="0.8"/>'
            )
        return _svg_wrap(defs, shell + wainscot + focal)

    # ── 5. DRAMATIC VOID ──────────────────────────────────────────────────────
    defs = '<linearGradient id="backWallG" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#090b14"/><stop offset="100%" stop-color="#171c30"/></linearGradient><linearGradient id="floorG" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#1a2038"/><stop offset="100%" stop-color="#0b0e1a"/></linearGradient>'
    shell = _svg_perspective_room("#090b14", "#171c30", "#080a12", "#1a2038", "#0b0e1a")
    beam = '<polygon points="440,0 640,0 880,1520 200,1520" fill="#fde047" fill-opacity="0.12"/>'
    return _svg_wrap(defs, shell + beam)


def rasterize_scene_vector_base(
    scene: dict,
    project_dir: Optional[Path] = None,
    canvas_size: tuple[int, int] = (1188, 2112),
) -> Image.Image:
    """
    Rasterize the Human-Scale Modular SVG background cleanly (NEVER baking animated sprites).
    """
    W, H = canvas_size
    theme = str(scene.get("world_theme") or "city_street").strip()
    mood = _detect_lighting_mood(scene, theme)
    layout, seed = _resolve_layout_and_seed(scene)

    sg_sig = ""
    if isinstance(scene.get("scene_graph"), dict) and scene["scene_graph"].get("mode") == "custom_scene_graph":
        from modules.scene_architect import scene_graph_signature
        sg_sig = scene_graph_signature(scene["scene_graph"])

    hints_sig = ""
    if isinstance(scene.get("bg_detail_hints"), dict) and scene["bg_detail_hints"]:
        hints_sig = json.dumps(scene["bg_detail_hints"], sort_keys=True)

    wr_sig = ""
    if isinstance(scene.get("world_recipe"), dict) and scene["world_recipe"]:
        from modules.world_composer import world_recipe_signature
        wr_sig = world_recipe_signature(scene["world_recipe"], str(scene.get("shot_type") or "medium"))

    # Until-round-2 integration fix (Stream B hole, confirmed): the SVG
    # compiler reads scene["scene_objects"] (via reconcile, inside
    # build_scene_svg) and scene["bg_description"] (via reconcile /
    # the null-recipe overlay) on EVERY build, but neither was in the
    # cache key — two scenes identical in seed/theme/intent/recipe
    # but with different diagrams (or edited prose) shared one raster
    # within a process. That is exactly the Studio edit-and-re-render
    # case. Both inputs are hashed into the key now; the stored recipe
    # signature alone cannot stand in for them because reconcile does
    # not write the diagram back into scene["world_recipe"].
    diagram_sig = ""
    if isinstance(scene.get("scene_objects"), list) and scene["scene_objects"]:
        try:
            from modules.world_composer import normalize_scene_objects as _norm_diag
            _objs, _ = _norm_diag(scene.get("scene_objects"), scene)
            diagram_sig = json.dumps(_objs, sort_keys=True, default=str)
        except Exception:
            diagram_sig = json.dumps(scene.get("scene_objects"), sort_keys=True, default=str)
    bg_sig = ""
    if isinstance(scene.get("bg_description"), str) and scene["bg_description"].strip():
        bg_sig = hashlib.sha1(scene["bg_description"].encode("utf-8")).hexdigest()

    sig_parts = [
        "v11_0",
        theme,
        str(scene.get("shot_type") or "medium"),
        layout,
        mood,
        str(scene.get("scale_mode") or "normal"),
        sg_sig,
        wr_sig,
        hints_sig,
        str(seed),
        f"{W}x{H}",
        diagram_sig,
        bg_sig,
        # Phase 6: the raster cache must vary with the shot intent, or two
        # scenes differing only by framing/hero would share one preview.
        json.dumps(scene.get("shot_intent") or {}, sort_keys=True, default=str),
        json.dumps(scene.get("animated_assets") or [], sort_keys=True, default=str),
        # Round 6-B: the SVG builders read shot_spec (primary
        # prominence, keep-out, graph pass-through), so the cache
        # must vary with it too, or editing only the spec would
        # return a stale raster from the same process.
        json.dumps(scene.get("shot_spec") or {}, sort_keys=True, default=str),
    ]
    key = hashlib.sha1("|".join(sig_parts).encode("utf-8")).hexdigest()

    with _SVG_CACHE_LOCK:
        cached = _SVG_RASTER_CACHE.get(key)
        if cached is not None:
            _SVG_RASTER_CACHE.move_to_end(key)
            return cached.copy()

    svg_text = build_scene_svg(scene, theme)
    try:
        img = render_svg_string_to_pil(svg_text, W, H)
    except Exception as exc:
        # Stream C: a rasterize failure must not slip through silently.
        # Flag the scene (same shape as apply_background_qa), log with
        # traceback, and re-raise so render_bg_layer still returns its
        # flat-stage fallback — now also flagged there.
        _mark_scene_needs_review(scene, f"rasterize_error:{type(exc).__name__}")
        _logger.warning("rasterize_scene_vector_base failed for theme=%s", theme, exc_info=True)
        raise
    img = _add_subtle_grain(img)

    with _SVG_CACHE_LOCK:
        _SVG_RASTER_CACHE[key] = img
        while len(_SVG_RASTER_CACHE) > _MAX_CACHE_ITEMS:
            _SVG_RASTER_CACHE.popitem(last=False)

    return img.copy()


def qa_scene_background(scene: dict, svg_text: Optional[str] = None) -> list[str]:
    """Non-blocking QA for one scene's background.

    Checks: the shot-intent hero prop actually rendered (data-hero marker
    spanning >= 45% of the frame width) and the animated-asset count stays
    within the framing cap. Only custom scene_graph designs skip the SVG
    hero check — their design is not intent-drawn and cannot be verified
    from the marker. Recipe scenes are checked: Phase 7 overlays the
    hero onto the recipe backdrop, so the marker is present there too.
    Returns review reasons (may be empty); never raises for malformed scenes.
    """
    reasons: list[str] = []
    try:
        intent = scene.get("shot_intent") if isinstance(scene.get("shot_intent"), dict) else {}
        hero_prop = str(intent.get("hero_prop") or "")
        theme = str(scene.get("world_theme") or "city_street")
        # Phase 7: skip only when no overlay can exist (custom scene
        # graph). An explicit world_recipe no longer skips the check.
        has_custom_graph = False
        graph = scene.get("scene_graph")
        if isinstance(graph, dict) and graph.get("mode") == "custom_scene_graph":
            has_custom_graph = True
        if hero_prop and not has_custom_graph:
            if svg_text is None:
                svg_text = build_scene_svg(scene, theme)
            m = re.search(r'data-hero="([^"]+)" data-hero-w="(\d+)"', svg_text or "")
            if not m:
                reasons.append(f"missing_hero:{hero_prop}")
            elif m.group(1) != hero_prop and hero_prop not in ("island_wide", "skull_island"):
                reasons.append(f"wrong_hero:{m.group(1)}")
            elif int(m.group(2)) < 486:
                reasons.append(f"hero_too_small:{hero_prop}")
        framing = str(intent.get("framing") or "")
        cap = 1 if framing in ("closeup", "macro") else 3
        assets = scene.get("animated_assets") or []
        if isinstance(assets, list) and len(assets) > cap and intent:
            reasons.append(f"asset_over_cap:{len(assets)}>{cap}")
    except Exception:
        return reasons
    return reasons


def apply_background_qa(scenes: list[dict]) -> list[dict]:
    """Episode-level QA gate: per-scene checks + repeated-theme detection.

    Sets ``needs_review`` + ``review_reasons[]`` on flagged scenes and
    returns the scenes unchanged otherwise. Never blocks generation.
    """
    themes = [str(s.get("world_theme") or "") for s in scenes]
    subjects: dict[str, set[str]] = {}
    for s in scenes:
        intent = s.get("shot_intent") if isinstance(s.get("shot_intent"), dict) else {}
        subjects.setdefault(str(s.get("world_theme") or ""), set()).add(str(intent.get("subject") or "general"))
    for sc in scenes:
        reasons = qa_scene_background(sc)
        th = str(sc.get("world_theme") or "")
        if themes and themes.count(th) >= max(5, int(len(themes) * 0.7)) and len(subjects.get(th, set())) >= 4:
            reasons.append(f"repeated_theme:{th}")
        if reasons:
            existing = sc.get("review_reasons")
            if not isinstance(existing, list):
                existing = []
                sc["review_reasons"] = existing
            for r in reasons:
                if r not in existing:
                    existing.append(r)
            sc["needs_review"] = True
    return scenes


def generate_scene_vector_bgs_batch(
    scenes: list[dict],
    project_dir: Path,
    only_scene_id: Optional[str] = None,
    use_ai_svg: bool = False,
    force_reroll: bool = False,
    progress_cb: Optional[Callable[[int, str], None]] = None,
    cancel_event: Optional[threading.Event] = None,
) -> list[dict]:
    """
    Assign modular layout_variant, lighting_mood, bg_seed, and anchor-safe animated_assets
    in 0.1s without overwriting with crude raw LLM-SVG boxes.
    """
    _check_cancel(cancel_event)
    targets = [
        (idx, sc)
        for idx, sc in enumerate(scenes)
        if (not only_scene_id or sc["id"] == only_scene_id)
        and not (sc.get("bg_mode") == "uploaded_video" and not only_scene_id)
    ]
    total = max(len(targets), 1)
    prev_layout = None

    for done_idx, (idx, sc) in enumerate(targets):
        _check_cancel(cancel_event)
        if progress_cb:
            pct = int(round(100 * done_idx / total))
            progress_cb(pct, f"Đang dựng Vector 2D chuẩn tỷ lệ {done_idx + 1}/{len(targets)}: {sc.get('title', sc['id'])}")

        if force_reroll or not sc.get("bg_seed"):
            sc["bg_seed"] = random.randint(100, 99999)
        if force_reroll or not sc.get("layout_variant") or sc.get("layout_variant") == "auto":
            choices = [v for v in LAYOUT_VARIANTS if v != prev_layout]
            sc["layout_variant"] = choices[(idx + int(sc["bg_seed"])) % len(choices)]
        prev_layout = sc["layout_variant"]

        if not sc.get("lighting_mood"):
            sc["lighting_mood"] = "auto"

        from modules.vector_assets import infer_animated_assets, merge_render_assets
        explicit = list(sc.get("animated_assets")) if isinstance(sc.get("animated_assets"), list) else []
        inferred = infer_animated_assets(sc)
        recipe = sc.get("world_recipe")
        focal = list(recipe.get("focal_props") or []) if isinstance(recipe, dict) else []
        sc["animated_assets"] = merge_render_assets(sc, explicit=explicit, inferred=inferred, focal_props=focal)
        sc["bg_mode"] = "vector_2d"
        sc["bg_file"] = None
        sc["vector_svg_file"] = None
        sc["bg_provider"] = "svg-modular-v3"
        sc["image_seed"] = int(sc.get("image_seed") or 1) + 1

    # Phase 6 QA gate (non-blocking): flag scenes whose hero did not render
    # or whose theme repeats across distinct subjects in this episode.
    apply_background_qa([sc for _, sc in targets])

    _check_cancel(cancel_event)
    if progress_cb:
        progress_cb(100, "Hoàn tất dựng Vector 2D chuẩn tỷ lệ & đa biến thể!")
    return scenes
