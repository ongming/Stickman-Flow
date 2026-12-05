"""
world_composer.py — Compositional 6-Layer 2D Vector World Engine
Replaces rigid hardcoded world templates with combinatorial assembly:
  7 Space Shells x 12 Surface Materials x 10 DOF Horizons x 18 Architecture Modules
  x 6 Safe Open-Vocabulary Focal Prop Slots x Camera-Driven Dynamic Horizon (horizon_y).
Compiles in ~2ms to crisp 1080x1920 SVG (0 MB VRAM, 100% Local + AI Recipe compatible).
"""

import hashlib
import json
import math
import random
import re
from typing import Optional
from xml.sax.saxutils import escape as xml_esc

from modules.context_gate import (
    NON_FOCAL_WORDS,
    OBJECT_VOCABULARY,
    classify_object,
    match_described_objects,
    object_allowed,
    scene_has_lightning_evidence,
)

INK = "#141724"

SPACE_SHELLS = (
    "interior_room",
    "corridor",
    "outdoor_open",
    "elevated_deck",
    "aerial_sky",
    "underwater",
    "organic_cavity",
)

SURFACE_MATERIALS = {
    "wood_planks":   ("#5c3a21", "#3b2212", "#26150a"),
    "stone_brick":   ("#475569", "#334155", "#1e293b"),
    "concrete":      ("#64748b", "#475569", "#334155"),
    "marble_tile":   ("#e2e8f0", "#cbd5e1", "#94a3b8"),
    "metal_rivets":  ("#334155", "#1e293b", "#0f172a"),
    "snow_ice":      ("#e0f2fe", "#bae6fd", "#7dd3fc"),
    "sand_dune":     ("#f59e0b", "#d97706", "#b45309"),
    "grass_earth":   ("#22c55e", "#15803d", "#14532d"),
    "asphalt_road":  ("#27303f", "#1a202c", "#111827"),
    "water_surface": ("#0284c7", "#0369a1", "#0c4a6e"),
    "clouds_floor":  ("#f8fafc", "#e2e8f0", "#cbd5e1"),
    "flesh_tissue":  ("#991b1b", "#7f1d1d", "#450a0a"),
}

HORIZON_MODULES = (
    "city_skyline",
    "mountain_peaks",
    "ocean_waves",
    "dense_forest",
    "starfield_planet",
    "volcano_crater",
    "desert_dunes",
    "storm_clouds",
    "sunset_hills",
    "none",
)

ARCH_MODULES = (
    "arched_window",
    "wooden_stairs",
    "bricked_door",
    "chandelier",
    "torches_sconces",
    "cobwebs",
    "columns_pillars",
    "shopfronts",
    "neon_signs",
    "modern_window",
    "bookshelves",
    "railings",
    "lab_screens",
    "ship_mast_sail",
    "pipes_machinery",
    "stalactites",
    "vanity_mirror_crimson",
    "cracks_debris",
)


def resolve_camera_horizon_y(shot_type: str, shell: str = "outdoor_open") -> int:
    """Shift background horizon/floor plane dynamically to match camera perspective!"""
    st = str(shot_type or "medium").lower()
    if shell == "aerial_sky":
        return 1620
    if st == "worm_eye_up":
        return 1665
    if st == "low_angle":
        return 1575
    if st == "bird_eye_down":
        return 1045
    if st == "high_angle":
        return 1185
    if st == "over_the_shoulder":
        return 1410
    if st == "wide":
        return 1425
    return 1460


def world_recipe_signature(recipe: dict, shot_type: str = "medium") -> str:
    payload = {"r": recipe, "hy": resolve_camera_horizon_y(shot_type, str(recipe.get("shell") or ""))}
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:12]


def _svg_material_texture(mat: str, x: int, y: int, w: int, h: int, is_floor: bool, rng: random.Random) -> str:
    """Procedural crisp surface detail lines/bricks/planks/tiles for floor or wall."""
    out: list[str] = []
    if mat == "wood_planks":
        if is_floor:
            for fx in range(-340, 1460, 165):
                tx = 540 + (fx - 540) * 0.58
                out.append(f'<line x1="{tx:.0f}" y1="{y}" x2="{fx}" y2="{y + h}" stroke="#000000" stroke-opacity="0.28" stroke-width="3.5"/>')
            for fy in range(y + 95, y + h, 135):
                out.append(f'<line x1="{x}" y1="{fy}" x2="{x + w}" y2="{fy}" stroke="#000000" stroke-opacity="0.18" stroke-width="2.5"/>')
        else:
            for wx in range(x + 90, x + w, 120):
                out.append(f'<line x1="{wx}" y1="{y}" x2="{wx}" y2="{y + h}" stroke="#000000" stroke-opacity="0.22" stroke-width="3"/>')
    elif mat == "stone_brick":
        step_y = 68 if not is_floor else 82
        for r_i, by in enumerate(range(y + 20, y + h - 20, step_y)):
            out.append(f'<line x1="{x}" y1="{by}" x2="{x + w}" y2="{by}" stroke="#000000" stroke-opacity="0.24" stroke-width="3"/>')
            off = 55 if (r_i % 2) else 0
            for bx in range(x + off, x + w, 110):
                out.append(f'<line x1="{bx}" y1="{by}" x2="{bx}" y2="{min(y + h, by + step_y)}" stroke="#000000" stroke-opacity="0.20" stroke-width="3"/>')
    elif mat == "marble_tile":
        if is_floor:
            for fx in range(-320, 1440, 180):
                tx = 540 + (fx - 540) * 0.62
                out.append(f'<line x1="{tx:.0f}" y1="{y}" x2="{fx}" y2="{y + h}" stroke="#475569" stroke-opacity="0.25" stroke-width="3"/>')
            for fy in range(y + 80, y + h, 115):
                out.append(f'<line x1="{x}" y1="{fy}" x2="{x + w}" y2="{fy}" stroke="#475569" stroke-opacity="0.22" stroke-width="3"/>')
    elif mat == "metal_rivets":
        for rx in range(x + 60, x + w - 40, 180):
            out.append(f'<line x1="{rx}" y1="{y}" x2="{rx}" y2="{y + h}" stroke="#000000" stroke-opacity="0.32" stroke-width="4"/>')
            for ry in range(y + 50, y + h - 30, 140):
                out.append(f'<circle cx="{rx + 18}" cy="{ry}" r="5" fill="#94a3b8" fill-opacity="0.55"/>')
    elif mat == "asphalt_road" and is_floor:
        out.append(f'<rect x="0" y="{y}" width="1080" height="46" fill="#cbd5e1" stroke="{INK}" stroke-width="5"/>')
        mid_y = y + min(195, max(85, h // 2))
        for dx in range(40, 1080, 180):
            out.append(f'<rect x="{dx}" y="{mid_y}" width="92" height="14" rx="4" fill="#facc15" fill-opacity="0.9"/>')
    elif mat == "water_surface" and is_floor:
        for wy in range(y + 45, y + h - 25, 75):
            wx = rng.randint(60, 760)
            out.append(f'<path d="M{wx},{wy} Q{wx + 70},{wy - 14} {wx + 140},{wy} T{wx + 280},{wy}" fill="none" stroke="#bae6fd" stroke-opacity="0.45" stroke-width="4"/>')
    elif mat == "snow_ice" and is_floor:
        out.append(f'<polygon points="120,{y + 40} 380,{y + 40} 290,{y + h} 40,{y + h}" fill="#ffffff" fill-opacity="0.25"/>')
    elif mat == "grass_earth" and is_floor:
        for gx in range(70, 1020, 155):
            gy = y + rng.randint(25, max(35, min(180, h - 40)))
            out.append(f'<path d="M{gx},{gy} l-10,-22 M{gx},{gy} l2,-26 M{gx},{gy} l12,-20" stroke="#14532d" stroke-opacity="0.45" stroke-width="4" stroke-linecap="round"/>')
    return "\n".join(out)


def _svg_horizon(horizon: str, hy: int, is_dark: bool, rng: random.Random) -> str:
    """Depth-of-Field blurred distant horizon silhouettes behind midground."""
    h = str(horizon or "none").lower()
    if h == "none":
        return ""
    out = ['<g filter="url(#dofBlur)">']
    if h == "city_skyline":
        c_far = "#0f172a" if is_dark else "#7da9d8"
        c_mid = "#1e293b" if is_dark else "#5b8cc0"
        for bx in range(-10, 1080, 130):
            bh = rng.randint(520, 980)
            out.append(f'<rect x="{bx}" y="{hy - bh}" width="118" height="{bh}" fill="{c_far}" fill-opacity="0.45"/>')
        for bx in range(35, 1080, 165):
            bh = rng.randint(380, 740)
            out.append(f'<rect x="{bx}" y="{hy - bh}" width="132" height="{bh}" fill="{c_mid}" fill-opacity="0.72"/>')
    elif h == "mountain_peaks":
        c1 = "#1e293b" if is_dark else "#64748b"
        c2 = "#334155" if is_dark else "#94a3b8"
        out.append(f'<polygon points="-60,{hy} 240,{hy - 680} 560,{hy} " fill="{c1}" fill-opacity="0.72"/>')
        out.append(f'<polygon points="340,{hy} 720,{hy - 820} 1140,{hy}" fill="{c2}" fill-opacity="0.78"/>')
        out.append(f'<polygon points="632,{hy - 630} 720,{hy - 820} 812,{hy - 620} 755,{hy - 575} 685,{hy - 590}" fill="#f8fafc" fill-opacity="0.85"/>')
    elif h == "ocean_waves":
        sea_y = max(680, hy - 260)
        out.append(f'<rect x="0" y="{sea_y}" width="1080" height="{hy - sea_y + 40}" fill="#0369a1" fill-opacity="0.82"/>')
        for wy in range(sea_y + 28, hy, 58):
            out.append(f'<path d="M0,{wy} Q135,{wy - 24} 270,{wy} T540,{wy} T810,{wy} T1080,{wy}" fill="none" stroke="#7dd3fc" stroke-opacity="0.48" stroke-width="6"/>')
    elif h == "dense_forest":
        col = "#064e3b" if is_dark else "#15803d"
        for tx in range(20, 1080, 115):
            th = rng.randint(340, 580)
            out.append(f'<polygon points="{tx - 70},{hy} {tx},{hy - th} {tx + 70},{hy}" fill="{col}" fill-opacity="0.76"/>')
    elif h == "volcano_crater":
        out.append(f'<polygon points="80,{hy} 410,{hy - 720} 670,{hy - 720} 1000,{hy}" fill="#29150e"/>')
        out.append(f'<path d="M430,{hy - 720} Q540,{hy - 520} 510,{hy} L585,{hy} Q575,{hy - 540} 650,{hy - 720} Z" fill="#f97316"/>')
    elif h == "desert_dunes":
        out.append(f'<path d="M0,{hy} Q280,{hy - 260} 590,{hy - 90} T1080,{hy - 210} L1080,{hy} Z" fill="#d97706" fill-opacity="0.75"/>')
    elif h == "starfield_planet":
        out.append('<circle cx="790" cy="420" r="195" fill="#4f46e5" fill-opacity="0.82"/>')
        out.append('<ellipse cx="790" cy="420" rx="310" ry="62" transform="rotate(-18 790 420)" fill="none" stroke="#bae6fd" stroke-opacity="0.65" stroke-width="16"/>')
    elif h in ("sunset_hills", "storm_clouds"):
        col = "#334155" if h == "storm_clouds" else "#7c2d12"
        out.append(f'<ellipse cx="280" cy="{hy - 80}" rx="420" ry="180" fill="{col}" fill-opacity="0.55"/>')
        out.append(f'<ellipse cx="820" cy="{hy - 60}" rx="440" ry="210" fill="{col}" fill-opacity="0.62"/>')
    out.append("</g>")
    return "\n".join(out)


def _svg_arch_module(mod: str, hy: int, is_dark: bool, rng: random.Random) -> str:
    """18 Composable Crisp Human-Scale Architecture Modules calibrated to dynamic horizon hy."""
    m = str(mod or "").strip().lower()
    if m == "arched_window":
        wy = max(240, hy - 960)
        return (
            f'<path d="M390,{wy + 520} L390,{wy + 160} Q540,{wy - 20} 690,{wy + 160} L690,{wy + 520} Z" fill="#0f172a" stroke="{INK}" stroke-width="8"/>'
            f'<circle cx="590" cy="{wy + 165}" r="42" fill="#f1f5f9" fill-opacity="0.9"/>'
            f'<line x1="540" y1="{wy + 65}" x2="540" y2="{wy + 520}" stroke="{INK}" stroke-width="6"/>'
            f'<line x1="390" y1="{wy + 310}" x2="690" y2="{wy + 310}" stroke="{INK}" stroke-width="6"/>'
            f'<polygon points="390,{wy + 520} 690,{wy + 520} 870,{min(1920, hy + 220)} 210,{min(1920, hy + 220)}" fill="#38bdf8" fill-opacity="0.11"/>'
        )
    if m == "modern_window":
        wy = max(260, hy - 880)
        sky_c = "#0f172a" if is_dark else "#7dd3fc"
        return (
            f'<rect x="640" y="{wy}" width="280" height="380" rx="10" fill="{sky_c}" stroke="{INK}" stroke-width="7"/>'
            f'<line x1="780" y1="{wy}" x2="780" y2="{wy + 380}" stroke="{INK}" stroke-width="5"/>'
            f'<line x1="640" y1="{wy + 190}" x2="920" y2="{wy + 190}" stroke="{INK}" stroke-width="5"/>'
        )
    if m == "wooden_stairs":
        steps = "".join(
            f'<rect x="{480 + i * 48}" y="{hy - (i + 1) * 52}" width="{490 - i * 48}" height="52" fill="#4a2818" stroke="{INK}" stroke-width="5"/>'
            for i in range(8)
        )
        return steps + f'<line x1="480" y1="{hy - 52}" x2="864" y2="{hy - 468}" stroke="#78350f" stroke-width="16"/>'
    if m == "bricked_door":
        top_y = hy - 830
        bricks = []
        for r_i, by in enumerate(range(top_y + 35, hy - 10, 54)):
            off = 32 if (r_i % 2) else 0
            for bx in range(370, 700, 72):
                wb = min(66, 710 - (bx + off))
                if wb > 18:
                    bricks.append(f'<rect x="{bx + off}" y="{by}" width="{wb}" height="48" rx="3" fill="#7f1d1d" stroke="{INK}" stroke-width="3.5"/>')
        return f'<rect x="340" y="{top_y}" width="400" height="830" rx="12" fill="#451a03" stroke="{INK}" stroke-width="8"/>' + "".join(bricks)
    if m == "chandelier":
        return (
            f'<line x1="540" y1="0" x2="540" y2="215" stroke="{INK}" stroke-width="7"/>'
            f'<path d="M390,215 Q540,290 690,215" fill="none" stroke="#b45309" stroke-width="11"/>'
            '<circle cx="390" cy="195" r="13" fill="#fde047"/><circle cx="540" cy="235" r="13" fill="#fde047"/><circle cx="690" cy="195" r="13" fill="#fde047"/>'
        )
    if m == "torches_sconces":
        ty = max(380, hy - 680)
        return "".join(
            f'<rect x="{tx - 10}" y="{ty}" width="20" height="68" rx="4" fill="#451a03" stroke="{INK}" stroke-width="4"/>'
            f'<polygon points="{tx - 22},{ty} {tx},{ty - 58} {tx + 22},{ty}" fill="#f97316"/>'
            f'<circle cx="{tx}" cy="{ty - 20}" r="58" fill="#fb923c" fill-opacity="0.16"/>'
            for tx in (210, 870)
        )
    if m == "cobwebs":
        return (
            '<path d="M108,82 Q220,145 295,82 M108,170 Q195,195 240,82" fill="none" stroke="#cbd5e1" stroke-opacity="0.36" stroke-width="3"/>'
            '<path d="M972,82 Q860,145 785,82 M972,170 Q885,195 840,82" fill="none" stroke="#cbd5e1" stroke-opacity="0.36" stroke-width="3"/>'
        )
    if m == "columns_pillars":
        return "".join(
            f'<rect x="{px}" y="80" width="68" height="{hy - 80}" fill="#64748b" stroke="{INK}" stroke-width="5.5"/>'
            f'<rect x="{px - 12}" y="{hy - 36}" width="92" height="36" rx="4" fill="#475569" stroke="{INK}" stroke-width="5"/>'
            for px in (128, 884)
        )
    if m == "ship_mast_sail":
        return (
            f'<rect x="516" y="60" width="48" height="{hy - 60}" fill="#78350f" stroke="{INK}" stroke-width="6"/>'
            f'<line x1="180" y1="260" x2="900" y2="260" stroke="#451a03" stroke-width="18" stroke-linecap="round"/>'
            f'<path d="M210,268 Q540,340 870,268 Q920,620 830,890 Q540,810 250,890 Q160,620 210,268 Z" fill="#f1f5f9" stroke="{INK}" stroke-width="6"/>'
            f'<line x1="540" y1="260" x2="140" y2="{hy}" stroke="{INK}" stroke-opacity="0.45" stroke-width="4"/>'
            f'<line x1="540" y1="260" x2="940" y2="{hy}" stroke="{INK}" stroke-opacity="0.45" stroke-width="4"/>'
        )
    if m == "railings":
        ry = hy - 145
        posts = "".join(f'<rect x="{rx}" y="{ry}" width="16" height="145" fill="#475569" stroke="{INK}" stroke-width="3.5"/>' for rx in range(45, 1060, 110))
        return posts + f'<rect x="0" y="{ry - 18}" width="1080" height="24" fill="#64748b" stroke="{INK}" stroke-width="5"/>'
    if m == "bookshelves":
        sy = hy - 540
        shelves = "".join(f'<line x1="145" y1="{sy + k * 110}" x2="385" y2="{sy + k * 110}" stroke="{INK}" stroke-width="5"/>' for k in range(1, 5))
        return f'<rect x="140" y="{sy}" width="250" height="540" rx="6" fill="#78350f" stroke="{INK}" stroke-width="6"/>' + shelves
    if m == "shopfronts":
        sy = hy - 320
        return (
            f'<rect x="40" y="{sy}" width="440" height="320" fill="#1e293b" stroke="{INK}" stroke-width="6"/>'
            f'<rect x="65" y="{sy + 72}" width="390" height="215" rx="6" fill="#fef08a" fill-opacity="0.82" stroke="{INK}" stroke-width="4.5"/>'
            f'<polygon points="28,{sy + 58} 492,{sy + 58} 476,{sy + 14} 44,{sy + 14}" fill="#ef4444" stroke="{INK}" stroke-width="5"/>'
            f'<rect x="600" y="{sy}" width="440" height="320" fill="#1e293b" stroke="{INK}" stroke-width="6"/>'
            f'<rect x="625" y="{sy + 72}" width="390" height="215" rx="6" fill="#bae6fd" fill-opacity="0.82" stroke="{INK}" stroke-width="4.5"/>'
            f'<polygon points="588,{sy + 58} 1052,{sy + 58} 1036,{sy + 14} 604,{sy + 14}" fill="#0ea5e9" stroke="{INK}" stroke-width="5"/>'
        )
    if m == "neon_signs":
        ny = max(320, hy - 660)
        return (
            f'<rect x="110" y="{ny}" width="230" height="74" rx="10" fill="#0f172a" stroke="#ec4899" stroke-width="5"/>'
            f'<text x="225" y="{ny + 48}" text-anchor="middle" font-family="sans-serif" font-weight="800" font-size="30" fill="#ec4899">RAMEN</text>'
            f'<rect x="740" y="{ny - 55}" width="220" height="74" rx="10" fill="#0f172a" stroke="#22d3ee" stroke-width="5"/>'
            f'<text x="850" y="{ny - 7}" text-anchor="middle" font-family="sans-serif" font-weight="800" font-size="28" fill="#22d3ee">CYBER</text>'
        )
    if m == "lab_screens":
        ly = max(340, hy - 780)
        return (
            f'<rect x="250" y="{ly}" width="580" height="310" rx="16" fill="#0f172a" stroke="#38bdf8" stroke-width="6"/>'
            f'<circle cx="385" cy="{ly + 155}" r="82" fill="none" stroke="#22d3ee" stroke-width="8" stroke-dasharray="28 14"/>'
            f'<rect x="515" y="{ly + 75}" width="260" height="24" rx="6" fill="#38bdf8"/>'
            f'<rect x="515" y="{ly + 125}" width="195" height="24" rx="6" fill="#4ade80"/>'
            f'<rect x="515" y="{ly + 175}" width="235" height="24" rx="6" fill="#a855f7"/>'
        )
    if m == "pipes_machinery":
        return (
            f'<rect x="70" y="0" width="54" height="{hy}" fill="#475569" stroke="{INK}" stroke-width="5"/>'
            f'<rect x="956" y="0" width="54" height="{hy}" fill="#475569" stroke="{INK}" stroke-width="5"/>'
            '<rect x="0" y="260" width="1080" height="44" fill="#64748b" stroke="#141724" stroke-width="5"/>'
        )
    if m == "stalactites":
        return "".join(
            f'<polygon points="{sx},0 {sx + 48},{rng.randint(180, 380)} {sx + 96},0" fill="#334155" stroke="{INK}" stroke-width="4.5"/>'
            for sx in range(40, 1020, 145)
        )
    if m == "vanity_mirror_crimson":
        my = hy - 660
        return (
            f'<ellipse cx="680" cy="{my}" rx="195" ry="265" fill="#92400e" stroke="{INK}" stroke-width="7"/>'
            f'<ellipse cx="680" cy="{my}" rx="162" ry="230" fill="#1e293b" stroke="#b45309" stroke-width="6"/>'
            f'<polyline points="605,{my - 150} 685,{my - 20} 775,{my - 65} 675,{my + 95} 725,{my + 205}" fill="none" stroke="#e2e8f0" stroke-width="4.5"/>'
            f'<path d="M645,{my + 195} L645,{my + 365} Q655,{my + 390} 664,{my + 365} L664,{my + 195} Z" fill="#dc2626" stroke="#450a0a" stroke-width="3"/>'
            f'<rect x="510" y="{hy - 245}" width="340" height="245" rx="8" fill="#3f2014" stroke="{INK}" stroke-width="6"/>'
        )
    if m == "cracks_debris":
        return (
            '<polyline points="540,0 505,115 555,195 485,310" fill="none" stroke="#141724" stroke-width="5.5" stroke-opacity="0.72"/>'
            '<polyline points="210,480 265,545 235,630" fill="none" stroke="#141724" stroke-width="4.5" stroke-opacity="0.58"/>'
        )
    return ""


def _resolve_prop_slot_xy(slot: str, hy: int) -> tuple[float, float]:
    """Map semantic safe slot names to normalized (x_norm, y_norm) relative to horizon_y.

    A scene-diagram object carries an explicit centre instead of a
    slot name: ``xy:<x>:<y>`` (both 0..1, clamped). Every consumer
    of slots (recipe compile, plan view, null-recipe overlay) calls
    this one helper, so an explicit diagram position flows through
    all three paths with no per-path code.
    """
    sl_raw = str(slot or "right_floor").strip()
    if sl_raw.lower().startswith("xy:"):
        _parts = sl_raw[3:].split(":")
        try:
            _x = min(0.97, max(0.03, float(_parts[0])))
            _y = min(0.97, max(0.03, float(_parts[1])))
            return _x, _y
        except (TypeError, ValueError, IndexError):
            pass
    fy = min(0.88, max(0.42, (hy - 78) / 1920.0))
    sl = sl_raw.lower()
    if sl == "left_floor":
        return 0.19, fy
    if sl == "right_floor":
        return 0.81, fy
    if sl == "center_back":
        return 0.50, max(0.32, fy - 0.06)
    if sl == "back_wall_left":
        return 0.24, max(0.28, (hy - 520) / 1920.0)
    if sl == "back_wall_right":
        return 0.76, max(0.28, (hy - 520) / 1920.0)
    if sl in ("ceiling_center", "top_center"):
        return 0.50, 0.17
    return 0.80, fy


# ── Stream B: bg_description -> focal objects ─────────────────────────────
# The storyboard prompt requires bg_description to list 4-6 concrete
# objects in FOREGROUND / MIDGROUND / BACKGROUND layers, and every
# object named there to appear in world_recipe.focal_props. Offline
# recipes and LLM recipes both drift from that contract, so the
# compiler reconciles them at render time through ONE helper shared by
# the explicit-recipe path (compile) and the auto-recipe path (infer):
# a described object with no matching focal prop is ADDED (gated by
# context_gate), and a described object that cannot be drawn is
# reported in the returned reasons instead of silently vanishing.

_LEADING_ADJECTIVES = (
    "a", "an", "the", "some", "several", "two", "three", "four", "five",
    "many", "scattered", "old", "broken", "giant", "huge", "massive",
    "dark", "iron", "golden", "glowing", "fiery", "ancient",
    "weathered", "towering", "shimmering", "rough", "jagged", "tall",
    "small", "big", "empty", "abandoned", "rusty", "dusty", "mossy",
    "porous", "flickering", "burning", "churning", "swirling",
    "overflowing", "rotting", "cracked", "torn", "charred",
)

_CHUNK_VERBS = frozenset({
    "stands", "lies", "hangs", "floats", "covers", "fills", "rises",
    "falls", "glows", "burns", "sways", "drifts", "shines", "sits",
    "rests", "leans", "blocks", "flows", "flow", "pours", "erupts",
})

# Described things the painters already draw (horizon / sky / shell),
# so they must never become focal props of their own. NOTE (Fix-6
# Stream B): "castle" was removed — no painter draws a castle, so a
# described castle vanished entirely; it now has a hand-drawn
# fragment and is a focal prop like any other concrete object.
_NON_FOCAL_CANONICALS = frozenset({
    "cave", "tree", "mountain", "river", "star", "moon",
    "sun", "cloud",
})

# Words that name an effect / atmosphere, not a drawable object.
# The raw-noun fallback in extract_bg_objects must never turn them
# into props: "rings spreading" is a water effect, not a thing, and
# it used to reach the plan view as a dashed placeholder square.
_EFFECT_WORDS = frozenset({
    "spreading", "rising", "falling", "swirling", "pulsing",
    "shimmering", "rippling", "waves", "wave", "ring", "rings",
    "glow", "glowing", "light", "lights", "shadow", "shadows",
    "mist", "fog", "dust", "smoke", "flare", "flares", "spark",
    "sparks", "ripple", "ripples", "beam", "beams", "ray", "rays",
    "haze", "steam", "bubbles", "bubble", "embers", "ash",
    "sunlight", "sunbeam", "sunbeams", "moonlight", "starlight",
})

# Arch modules / horizons that already draw a described object.
_ARCH_COVERAGE = {
    "ship_mast_sail": {"ship", "ghost_ship"},
    "bookshelves": {"bookshelf", "book"},
    "columns_pillars": {"pillar"},
}
_HORIZON_COVERAGE = {
    "starfield_planet": {"planet", "star"},
    "volcano_crater": {"volcano"},
    "mountain_peaks": {"mountain"},
    "dense_forest": {"tree"},
    "storm_clouds": {"cloud"},
    "city_skyline": {"city"},
}


def _clean_bg_chunk(chunk: str) -> str:
    c = str(chunk or "").strip().strip(".").lower()
    c = re.sub(r"\(.*?\)", "", c).strip()
    changed = True
    while changed:
        changed = False
        for adj in _LEADING_ADJECTIVES:
            if c.startswith(adj + " "):
                c = c[len(adj) + 1:].strip()
                changed = True
                break
    # Location tails ("a chest on the floor") are cut at the first
    # preposition. "of" is special: cut only when the head before it
    # already names an object ("tower of stone" -> tower; "herd of
    # dinosaurs" -> herd). When it does not ("silhouette of a cloud
    # dragon", "school of fish"), the object lives AFTER "of" and
    # cutting would lose it — keep scanning for a later preposition
    # instead. A "full of" head keeps both sides (a chest full of
    # coins is two objects).
    for m in re.finditer(r"\s+(on|in|under|behind|near|beside|above|below|against|around|across|through|within|of)\s+", c):
        if m.group(1) == "of":
            head = c[:m.start()].strip()
            if "full" in head.split():
                continue
            if not match_described_objects(head):
                continue
        c = c[:m.start()].strip()
        break
    return c


def extract_bg_objects(bg_description: str) -> list[dict]:
    """Concrete objects named in bg_description, with their depth layer.

    Parses the FOREGROUND: / MIDGROUND: / BACKGROUND: layer format the
    storyboard prompt mandates; LIGHT: / PALETTE: tails are not objects
    and are dropped. Each entry is {query, canonical, layer, mapped}:
    ``canonical`` is the shared vocabulary key (or None for an
    unmapped concrete noun, which keeps its raw words as the query).
    """
    text = str(bg_description or "")
    for marker in ("LIGHT:", "PALETTE:"):
        idx = text.upper().find(marker)
        if idx >= 0:
            text = text[:idx]
    layer_re = re.compile(r"(FOREGROUND|MIDGROUND|BACKGROUND)\s*:", re.IGNORECASE)
    parts = layer_re.split(text)
    segments: list[tuple[str, str]] = []
    if len(parts) > 1:
        pre = parts[0].strip()
        if pre:
            segments.append(("midground", pre))
        for i in range(1, len(parts) - 1, 2):
            segments.append((parts[i].lower(), parts[i + 1]))
    else:
        segments.append(("midground", text))
    objects: list[dict] = []
    seen: set[tuple] = set()
    for layer, body in segments:
        for chunk in re.split(r"[,;]", body):
            for sub in re.split(r"\s+and\s+", chunk, flags=re.IGNORECASE):
                cleaned = _clean_bg_chunk(sub)
                if not cleaned:
                    continue
                canonicals = match_described_objects(cleaned)
                # Stream B (until-clean): lake / cliff / sunset are
                # drawable objects with registry painters, but the
                # shared vocabulary (context_gate, not editable here)
                # files "cliff" under non-focal words and has no
                # sunset object at all — so bg prose naming them
                # could never become a focal prop. A whole-word hit
                # (singular or plural) names the object directly,
                # IN ADDITION to whatever the vocabulary found in
                # the same chunk ("a herd circling a lake" is a herd
                # AND a lake, not one or the other). The raw chunk
                # is scanned too: _clean_bg_chunk cuts a chunk at
                # its first preposition ("herd of dinosaurs circling
                # a lake" cleans to just "herd"), which would
                # otherwise drop a drawable object named after it.
                _drawable_words = {"lake": "lake", "cliff": "cliff", "sunset": "sunset_sun"}
                _all_words = cleaned.split() + re.findall(r"[a-z]+", sub.lower())
                for _w in _all_words:
                    _dc = _drawable_words.get(_w) or _drawable_words.get(_w.rstrip("s"))
                    if _dc and _dc not in canonicals:
                        canonicals.append(_dc)
                if canonicals:
                    # Fix-6 Stream B: a two-word phrase that names ONE
                    # registry fragment ("clock tower", "stone bridge",
                    # "cloud castle") is one object, not two props.
                    # A pair counts only when it canonicalises to
                    # something neither word names alone.
                    from modules.focal_registry import canonical_query as _cq2
                    _words = cleaned.split()
                    _pairs: list[tuple[int, str]] = []
                    _covered: set[str] = set()
                    for _i in range(len(_words) - 1):
                        _pair = f"{_words[_i]} {_words[_i + 1]}"
                        _pc = _cq2(_pair)
                        if _pc and _pc != _cq2(_words[_i]) and _pc != _cq2(_words[_i + 1]):
                            _pairs.append((_i, _pc))
                            _covered.update(_words[_i:_i + 2])
                    _merged: list[str] = [pc for _i, pc in _pairs]
                    for canonical in canonicals:
                        _qw = canonical.replace("_", " ").split()
                        if _qw and all(w in _covered for w in _qw):
                            continue
                        _merged.append(canonical)
                    canonicals = []
                    for _c in _merged:
                        if _c not in canonicals:
                            canonicals.append(_c)
                    for canonical in canonicals:
                        key: tuple = ("c", canonical)
                        if key in seen:
                            continue
                        seen.add(key)
                        objects.append({"query": canonical.replace("_", " "), "canonical": canonical,
                                        "layer": layer, "mapped": True})
                    continue
                words = cleaned.split()
                if len(words) > 3 or any(w in _CHUNK_VERBS for w in words):
                    continue
                if any(w in _EFFECT_WORDS or w.rstrip("s") in _EFFECT_WORDS for w in words):
                    continue
                if any(w in NON_FOCAL_WORDS or w.rstrip("s") in NON_FOCAL_WORDS for w in words):
                    continue
                raw = " ".join(words[-2:]) if len(words) >= 2 else words[0]
                if not raw or any(w in NON_FOCAL_WORDS or w.rstrip("s") in NON_FOCAL_WORDS for w in raw.split()):
                    continue
                key = ("r", raw)
                if key in seen:
                    continue
                seen.add(key)
                objects.append({"query": raw, "canonical": None, "layer": layer, "mapped": False})
    return objects


def _bg_names_interior(bg: str) -> bool:
    return bool(re.search(
        r"\b(interior|inside|indoors|indoor|room|hall|chamber|vault|corridor|phòng|bên trong|trong nhà|sảnh)\b",
        str(bg or ""), flags=re.IGNORECASE))


def _bg_names_outdoor(bg: str) -> bool:
    return bool(re.search(
        r"\b(storm|cloud|clouds|sky|sun|moon|star|stars|outdoor|outside|thunder|lightning|bầu trời|mây|ngoài trời|ánh nắng|giông|bão)\b",
        str(bg or ""), flags=re.IGNORECASE))


# ── Fix-6 Stream B: recipe geometry repair ────────────────────────────────
# A ready-made recipe (LLM / offline blueprint) can carry a shell, sky,
# horizon or floor that contradicts the shot's own theme family +
# bg_description (an interior stone room for an outdoor storm-cloud
# shot, an underwater wash over a sunset sky). The gate below repairs
# the geometry to the family's evidence and records every repair in
# ``reasons``. Rules are evidence-gated, never topic-gated: a repair
# fires only when the theme family and the bg_description agree
# against the recipe, so a deliberate interior shot keeps its room.

_INTERIOR_SHELLS = ("interior_room", "corridor")
_OUTDOOR_FAMILIES = frozenset({"sky", "water", "lava", "forest", "city", "desert", "ruins", "coastal", "space"})
_WALL_BOUND_ARCH = frozenset({
    "arched_window", "torches_sconces", "chandelier", "bookshelves",
    "lab_screens", "vanity_mirror_crimson", "cobwebs", "bricked_door",
    "modern_window", "wooden_stairs",
})
_SKY_GROUP = {
    "day_sunny": "day", "morning_sun": "day",
    "starry_night": "night", "backlit_nightmare": "night", "3am_dark": "night",
    "storm_overcast": "storm", "golden_sunset": "sunset",
    "red_emergency": "red", "cyber_neon": "neon",
}
_MOOD_TO_SKY = {
    "day_sunny": "day_sunny", "morning_sun": "day_sunny",
    "starry_night": "starry_night", "backlit_nightmare": "starry_night",
    "3am_dark": "starry_night", "storm_overcast": "storm_overcast",
    "golden_sunset": "golden_sunset", "red_emergency": "red_emergency",
    "cyber_neon": "cyber_neon",
}
_BG_SKY_PHRASES = (
    ("storm", ("storm", "thunder", "overcast", "bão", "giông", "mưa bão")),
    ("night", ("starry", "stars", "milky way", "midnight", "moonlit", "ngàn sao", "nửa đêm", "trăng")),
    ("sunset", ("sunset", "setting sun", "golden hour", "dusk", "hoàng hôn", "chiều tà", "mặt trời lặn")),
    ("day", ("bright sunlight", "sunlight", "scorching sun", "midday", "daylight", "blue sky", "nắng gắt", "giữa trưa", "ban ngày")),
    ("red", ("red dawn", "red glow", "lava glow", "ember sky", "bình minh đỏ", "ánh đỏ", "lava", "magma", "dung nham", "núi lửa")),
    ("neon", ("neon", "cyber", "hologram")),
)
_HORIZON_FAMILIES = {
    "starfield_planet": {"space"},
    "ocean_waves": {"water", "coastal", "sky", "generic"},
    "mountain_peaks": {"forest", "city", "ruins", "desert", "ice", "lava", "sky", "generic", "coastal"},
    "dense_forest": {"forest", "generic", "ruins"},
    "desert_dunes": {"desert", "generic"},
    "city_skyline": {"city", "ruins", "generic", "coastal"},
    "volcano_crater": {"lava", "generic"},
    "storm_clouds": {"sky", "water", "coastal", "lava", "ice", "desert", "forest", "city", "ruins", "generic"},
    "sunset_hills": {"sky", "forest", "city", "ruins", "desert", "generic", "coastal"},
}
_HORIZON_BG_PHRASES = {
    "starfield_planet": ("planet", "starfield", "outer space", "vũ trụ"),
    "ocean_waves": ("ocean", "sea", "waves", "biển", "sóng", "island", "isle", "đảo", "shore", "beach", "coast", "bờ biển"),
    "mountain_peaks": ("mountain", "peak", "núi"),
    "dense_forest": ("forest", "jungle", "rừng"),
    "desert_dunes": ("desert", "dune", "sa mạc"),
    "city_skyline": ("city", "skyline", "thành phố"),
    "volcano_crater": ("volcano", "crater", "núi lửa"),
    "storm_clouds": ("storm", "cloud", "bão", "mây"),
    "sunset_hills": ("sunset", "hill", "hoàng hôn"),
}
_FLOOR_DEFAULTS = {
    "city": "asphalt_road", "ruins": "stone_brick", "forest": "grass_earth",
    "desert": "sand_dune", "ice": "snow_ice", "sky": "clouds_floor",
    "interior": "wood_planks", "generic": "asphalt_road", "space": "concrete",
    "lava": "stone_brick", "underground": "stone_brick",
    "water": "water_surface", "coastal": "sand_dune", "void": "concrete",
    "anatomical": "flesh_tissue",
}


def _repair_recipe_geometry(rc: dict, scene: dict, theme: str, reasons: list[str]) -> None:
    """Repair shell/sky/horizon/floor contradicting family + bg.

    Mutates the reconcile-owned copy ``rc`` in place and appends
    ``recipe_repaired:<field>:<old>-><new>:<why>`` reasons. Pure with
    respect to the caller: ``rc`` is reconcile's own copy. Idempotent:
    re-reconciling a repaired recipe repairs nothing further.
    """
    from modules.context_gate import location_evidence, theme_family_for_scene
    bg = str(scene.get("bg_description") or "")
    if not (theme or bg):
        return
    fam = theme_family_for_scene(scene, theme)
    # 1. An interior shell for an outdoor family (and no interior
    #    wording in the bg) is a stray recipe: open it up and drop
    #    the wall-bound architecture that only made sense indoors.
    #    The flip needs POSITIVE outdoor evidence in the bg, not
    #    merely the absence of interior wording — with no bg at all
    #    there is no evidence to contradict the recipe, and the
    #    recipe stands (this keeps stripped/evidence-free renders
    #    stable, as the QA harnesses require).
    shell = str(rc.get("shell") or "outdoor_open").lower()
    if (shell in _INTERIOR_SHELLS and fam in _OUTDOOR_FAMILIES
            and _bg_names_outdoor(bg) and not _bg_names_interior(bg)):
        rc["shell"] = "outdoor_open"
        reasons.append(f"recipe_repaired:shell:{shell}->outdoor_open:family={fam}")
        wall_mat = str(rc.get("wall_mat") or "").lower()
        if wall_mat and wall_mat != "none":
            rc["wall_mat"] = "none"
            reasons.append(f"recipe_repaired:wall_mat:{wall_mat}->none:interior_shell_dropped")
        arch = [str(m) for m in (rc.get("arch_modules") or [])]
        kept_arch = [m for m in arch if m not in _WALL_BOUND_ARCH]
        for m in arch:
            if m in _WALL_BOUND_ARCH:
                reasons.append(f"recipe_repaired:arch_dropped:{m}:interior_shell_dropped")
        rc["arch_modules"] = kept_arch
    # 2. Sky: repair only when the lighting mood and the bg agree
    #    with each other and both disagree with the recipe sky.
    sky = str(rc.get("sky") or "").lower()
    if sky:
        mood = str(scene.get("lighting_mood") or "auto").lower()
        mood_group = _SKY_GROUP.get(mood)
        bg_low = bg.lower()
        bg_groups = {g for g, phrases in _BG_SKY_PHRASES if any(p in bg_low for p in phrases)}
        if mood_group and len(bg_groups) == 1 and mood_group in bg_groups and _SKY_GROUP.get(sky) != mood_group:
            new_sky = _MOOD_TO_SKY[mood]
            rc["sky"] = new_sky
            reasons.append(f"recipe_repaired:sky:{sky}->{new_sky}:mood+bg_agree:{mood_group}")
    # 3. Horizon: a horizon module from another family is dropped
    #    unless the bg itself names that horizon's subject. With no
    #    bg there is no evidence to contradict the recipe.
    horizon = str(rc.get("horizon") or "").lower()
    allowed = _HORIZON_FAMILIES.get(horizon)
    if bg.strip() and allowed is not None and fam not in allowed:
        phrases = _HORIZON_BG_PHRASES.get(horizon, ())
        if not any(p in bg.lower() for p in phrases):
            rc["horizon"] = "none"
            reasons.append(f"recipe_repaired:horizon:{horizon}->none:family={fam}")
    # 4. Floor: a water floor with no water evidence, a flesh floor
    #    outside an anatomical shot, or snow in lava/desert, is
    #    replaced by the family's ground material. With no bg the
    #    recipe stands (see the shell rule above).
    floor_mat = str(rc.get("floor_mat") or "").lower()
    if bg.strip() and floor_mat:
        # Evidence must not come from the recipe's own floor/horizon:
        # a water floor cannot license itself, or the repair below
        # would never fire on a dry-family recipe carrying one.
        _ev_rc = dict(rc)
        _ev_rc["floor_mat"] = "none"
        _ev_rc["horizon"] = "none"
        ev = location_evidence({**scene, "world_recipe": _ev_rc}, fam)
        new_floor = None
        if floor_mat == "water_surface" and not ev["has_water"]:
            new_floor = _FLOOR_DEFAULTS.get(fam, "asphalt_road")
        elif floor_mat == "flesh_tissue" and fam != "anatomical":
            new_floor = "concrete"
        elif floor_mat == "snow_ice" and fam in ("lava", "desert"):
            new_floor = "stone_brick" if fam == "lava" else "sand_dune"
        if new_floor and new_floor != floor_mat:
            rc["floor_mat"] = new_floor
            reasons.append(f"recipe_repaired:floor_mat:{floor_mat}->{new_floor}:family={fam}")


# ── Stream B (until-clean): the per-shot scene diagram ───────────────────
# ``scene["scene_objects"]`` is the storyboard's mandatory per-shot
# diagram: every concrete object in bg_description, with an explicit
# centre (x, y), size (w, h) and depth layer. It is the ONE diagram
# every render path consumes (recipe compile, plan view, null-recipe
# overlay all reconcile through the same helper below), so a shot
# can no longer lose its objects to keyword guessing when the prose
# is terse — and a deviation from the diagram is recorded in
# ``reasons`` instead of happening silently. The diagram is evidence
# about the SHOT's own place (like bg_description); it is never
# derived from narration or title, and it never names a topic.

_SCENE_OBJECT_LAYERS = ("sky", "background", "midground", "foreground")
_LAYER_RANK = {"sky": 0, "background": 1, "midground": 2, "foreground": 3}
_LAYER_DEFAULT_XY = {
    "sky": (0.50, 0.20), "background": (0.50, 0.42),
    "midground": (0.50, 0.60), "foreground": (0.50, 0.76),
}
# Depth weight per layer (SHOT_SPEC_LAYER_DEPTH in script_gen.py, the
# same table the shot_spec builder grades scale from). Draw order is
# far -> near: ascending rank, ascending depth within a layer.
_LAYER_DEPTH = {"sky": 0.1, "background": 0.3, "midground": 0.6, "foreground": 0.9}
# R6-A depth scale — the ONE depth->scale grade for a whole shot
# (COMPOSER_PLAN §3 step 2; SHOT_SPEC_DESIGN §3 step 2). Coefficients
# pinned: scale = 0.7 + 0.6 * depth, i.e. sky 0.76 / background 0.88 /
# midground 1.06 / foreground 1.24 — identical to the grade
# script_gen._shot_spec_objects_from_scene_objects derives, so spec
# scale and composer scale agree. Grades NEW placements only; a
# stored prop's scale is never rewritten by this table.
_DEPTH_SCALE_BY_LAYER = {"sky": 0.76, "background": 0.88, "midground": 1.06, "foreground": 1.24}


def depth_scale_for_layer(layer, depth=None) -> float:
    """Single depth->scale grade for the shot (R6-A, pinned coefficients).

    An explicit numeric ``depth`` wins (scale = 0.7 + 0.6 * depth);
    otherwise the layer grade above. An unknown layer falls back to
    midground. Never raises.
    """
    if isinstance(depth, (int, float)) and not isinstance(depth, bool):
        try:
            return round(0.7 + 0.6 * float(depth), 2)
        except (TypeError, ValueError):
            pass
    return _DEPTH_SCALE_BY_LAYER.get(str(layer or "").strip().lower(), 1.06)


def _prop_layer_for_slot(slot, hy: int = 1460) -> str:
    """Depth layer of a slot, from its resolved centre height.

    Thresholds are the midpoints between the layer-default heights
    (sky 0.20 / background 0.42 / midground 0.60 / foreground 0.76),
    so every slot the shared helper resolves lands in exactly one
    layer. Floor slots resolve to foreground, back-wall slots to
    background, ceiling slots to sky.
    """
    try:
        _x, y = _resolve_prop_slot_xy(slot, hy)
    except Exception:
        y = 0.60
    if y < 0.31:
        return "sky"
    if y < 0.51:
        return "background"
    if y < 0.68:
        return "midground"
    return "foreground"


def _kept_prop_layer(fp: dict, hy: int = 1460) -> str:
    """Depth layer of a kept focal prop: its stored layer, else its slot."""
    layer = str((fp or {}).get("layer") or "").strip().lower()
    if layer in _SCENE_OBJECT_LAYERS:
        return layer
    return _prop_layer_for_slot(str((fp or {}).get("slot") or ""), hy)


def _kept_prop_depth(fp: dict, hy: int = 1460) -> float:
    """Depth weight of a kept focal prop: stored depth, else its layer's."""
    try:
        d = float((fp or {}).get("depth"))
        if not isinstance((fp or {}).get("depth"), bool):
            return d
    except (TypeError, ValueError, AttributeError):
        pass
    return _LAYER_DEPTH[_kept_prop_layer(fp, hy)]
_SKY_LAYER_CANONICALS = frozenset({"sun", "sunset_sun", "airship", "sky_whale"})
_SCENE_OBJECT_PARAM_KEYS = ("pose", "variant", "palette", "member", "formation", "count", "glow")
# ── R6-A cap semantics (coordinator decision, COMPOSER_PLAN §2.3) ───────
# The old total caps are GONE: the kept-list cap 4 (``len(kept) >= 4``,
# three sites in reconcile) and the diagram ceiling 6
# (``_SCENE_OBJECT_CAP``) could not satisfy the §1b richness floor
# (FG >= 3 + MG >= 3 + BG >= 1). The new caps are PER LAYER, counted
# over cap-counted props only:
#   foreground <= 4, midground <= 4, background <= 4, sky <= 4, total <= 10
# Exempt from counting (never dropped by a cap):
#   * diagram-explicit props (carry width_px/height_px — the diagram
#     ceiling in normalize_scene_objects already bounded them);
#   * support props marked ``support_of`` by _mark_support_props whose
#     supported focal is still kept (provisionally, support-vocabulary
#     props do not count during construction; the post-marking pass
#     _enforce_layer_caps_post_marking drops unmarked orphans).
# When still over cap, only unevidenced template props are dropped,
# each with a ``scene_object_cap:<query>`` / ``bg_object_cap:<query>``
# record. Pins that asserted the old cap-4 drops (r5D F1-S01 dome,
# harness F celestial [:4]) change by design — see r6A_pins.py.
_SCENE_OBJECT_LAYER_CAPS = {"sky": 4, "background": 4, "midground": 4, "foreground": 4}
_SCENE_OBJECT_TOTAL_CAP = 10


def _cap_counts(kept, hy: int = 1460) -> tuple[dict, int]:
    """Per-layer + total counts of cap-counted kept props.

    Diagram-explicit props and support-vocabulary props (provisional
    exemption, validated after marking) never count. Pure.
    """
    per_layer = {layer: 0 for layer in _SCENE_OBJECT_LAYERS}
    total = 0
    for fp in (kept or []):
        if not isinstance(fp, dict):
            continue
        if fp.get("width_px") is not None or fp.get("height_px") is not None:
            continue
        if fp.get("from_shot_spec"):
            # DRAWPATh-A: an authored shot_spec placement is an
            # explicit per-shot placement, like a diagram prop: it
            # never counts against the per-layer/total caps.
            continue
        if _is_support_query(str(fp.get("query") or "")):
            continue
        per_layer[_kept_prop_layer(fp, hy)] += 1
        total += 1
    return per_layer, total


def _cap_would_exceed(kept, layer: str, hy: int = 1460) -> bool:
    """True when adding one more counted prop to ``layer`` breaks a cap."""
    per_layer, total = _cap_counts(kept, hy)
    return (per_layer.get(layer, 0) >= _SCENE_OBJECT_LAYER_CAPS.get(layer, 4)
            or total >= _SCENE_OBJECT_TOTAL_CAP)


def _enforce_layer_caps_post_marking(kept: list, scene: dict, reasons: list[str]) -> None:
    """Drop cap-orphan support props after final marking (R6-A).

    Support-vocabulary props were provisionally cap-exempt during
    construction; only a prop actually MARKED ``support_of`` (by the
    marking that just ran, naming a focal still in ``kept``) keeps
    the exemption. An unmarked support-vocabulary prop counts like
    any template prop: if counting it pushes a layer/total over cap,
    drop it (last kept first) with ``scene_object_cap:<query>``.
    Primary / continuity / intent-named props are never dropped
    here, and a marked support's target is never a victim (targets
    are non-support focals, and only orphans are dropped), so no
    mark is voided by this pass. Mutates ``kept`` in place.
    """
    if not kept:
        return
    while True:
        kept_queries = {_focal_norm(str(fp.get("query") or ""))
                        for fp in kept if isinstance(fp, dict)}

        def _counted(fp) -> bool:
            if not isinstance(fp, dict):
                return False
            if fp.get("width_px") is not None or fp.get("height_px") is not None:
                return False
            if fp.get("from_shot_spec"):
                # DRAWPATh-A: authored spec placements are never
                # cap-orphans (see _cap_counts).
                return False
            mark = fp.get("support_of")
            if mark is not None:
                tgts = mark if isinstance(mark, (list, tuple)) else [mark]
                if any(_focal_norm(str(t)) in kept_queries for t in tgts):
                    return False
            return True

        per_layer = {layer: 0 for layer in _SCENE_OBJECT_LAYERS}
        total = 0
        for fp in kept:
            if _counted(fp):
                per_layer[_kept_prop_layer(fp)] += 1
                total += 1
        if total <= _SCENE_OBJECT_TOTAL_CAP and all(
                per_layer[layer] <= _SCENE_OBJECT_LAYER_CAPS[layer]
                for layer in _SCENE_OBJECT_LAYERS):
            return
        victim = None
        for idx in range(len(kept) - 1, -1, -1):
            fp = kept[idx]
            if not isinstance(fp, dict):
                continue
            q = str(fp.get("query") or "").strip()
            if not q or not _is_support_query(q):
                continue
            if fp.get("from_shot_spec"):
                continue
            if not _counted(fp):
                continue
            if _shot_spec_flags_for_query(scene, q) != (False, False):
                continue
            if _intent_names_query(scene, q):
                continue
            victim = idx
            break
        if victim is None:
            # Nothing droppable: protected props win over the budget.
            return
        reasons.append(f"scene_object_cap:{kept[victim].get('query')}")
        del kept[victim]


def normalize_scene_objects(raw, scene: Optional[dict] = None) -> tuple[list[dict], list[str]]:
    """Validate + complete a scene diagram into render-ready objects.

    Returns (objects, reasons). Each object is
    {query, canonical, x, y, w, h, layer, painter_params, slot,
    scale, width_px, height_px}. ``slot`` is the explicit ``xy:``
    slot every slot consumer already resolves; ``scale`` /
    ``width_px`` / ``height_px`` are the same geometry in the units
    the focal consumers use. Pure: inputs are never mutated.
    Unmapped / duplicate / over-cap entries are dropped WITH a
    ``scene_object_*`` reason — never drawn as a placeholder, never
    silently lost. The cap is per layer (R6-A: foreground / midground
    / background / sky <= 4 each, total <= 10); entries carrying
    explicit w/h geometry are decided first, so an explicit
    placement is the last to fall to the cap.
    """
    from modules.focal_registry import HAND_DRAWN_QUERIES, canonical_query

    reasons: list[str] = []
    objects: list[dict] = []
    candidates: list[tuple[dict, bool]] = []
    if raw is None:
        return objects, reasons
    if not isinstance(raw, list):
        return objects, [f"scene_object_invalid:not_a_list:{type(raw).__name__}"]
    seen: set[str] = set()
    for idx, item in enumerate(raw):
        if not isinstance(item, dict):
            reasons.append(f"scene_object_invalid:entry_{idx}:not_a_dict")
            continue
        query = str(item.get("query") or item.get("name") or "").strip()
        if not query:
            reasons.append(f"scene_object_invalid:entry_{idx}:no_query")
            continue
        canonical = canonical_query(query)
        if not canonical:
            _declared = str(item.get("canonical") or "").strip()
            if _declared:
                canonical = canonical_query(_declared) or (
                    _declared if _declared in HAND_DRAWN_QUERIES else "")
        if not canonical:
            reasons.append(f"scene_object_unmapped:{query}")
            continue
        if canonical in seen:
            reasons.append(f"scene_object_dup:{canonical}")
            continue
        seen.add(canonical)
        # R6-A: the layer is fixed BEFORE the cap decision (the old
        # total cap ran before the layer was known). Explicit w/h
        # geometry is recorded for the cap phase below.
        _explicit_geom = (item.get("w", item.get("width")) is not None
                          or item.get("h", item.get("height")) is not None)
        layer = str(item.get("layer") or item.get("depth") or "midground").strip().lower()
        if layer not in _SCENE_OBJECT_LAYERS:
            reasons.append(f"scene_object_layer_fixed:{query}:{layer}->midground")
            layer = "midground"
        if layer == "sky" and canonical not in _SKY_LAYER_CANONICALS:
            reasons.append(f"scene_object_layer_fixed:{query}:sky->background")
            layer = "background"
        # Position: explicit x/y win; a slot name resolves through
        # the shared slot helper; otherwise the layer default.
        x = item.get("x", item.get("cx"))
        y = item.get("y", item.get("cy"))
        if x is None or y is None:
            _slot = str(item.get("slot") or "").strip()
            if _slot:
                # _resolve_prop_slot_xy handles both named slots
                # and explicit "xy:<x>:<y>" slots.
                _sx, _sy = _resolve_prop_slot_xy(_slot, 1460)
                x = _sx if x is None else x
                y = _sy if y is None else y
        _dx, _dy = _LAYER_DEFAULT_XY[layer]
        try:
            x = min(0.97, max(0.03, float(x))) if x is not None else _dx
        except (TypeError, ValueError):
            x = _dx
        try:
            y = min(0.97, max(0.03, float(y))) if y is not None else _dy
        except (TypeError, ValueError):
            y = _dy
        # Size: explicit w wins; h derives so the PIXEL box is
        # SQUARE (h = w * 1080 / 1920). The focal wrapper scales
        # the painter's whole 200x200 box by (width_px, height_px),
        # so any non-square pixel box stretches EVERYTHING inside
        # it — a square-boxed sun becomes a tall ellipse, a tower's
        # clock face an oval. Tall/wide shape lives INSIDE each
        # painter (a tower drawing is tall within its square box,
        # a bridge drawing wide), never in the box ratio. An
        # explicit h that would distort the box by more than 25%
        # is re-derived from w and recorded.
        w = item.get("w", item.get("width"))
        h = item.get("h", item.get("height"))
        try:
            w = min(0.95, max(0.06, float(w))) if w is not None else None
        except (TypeError, ValueError):
            w = None
        try:
            h = min(0.92, max(0.06, float(h))) if h is not None else None
        except (TypeError, ValueError):
            h = None
        if w is None and h is None:
            w, h = 0.36, min(0.85, 0.36 * 1080.0 / 1920.0)
        elif w is None:
            w = min(0.95, max(0.06, h * 1920.0 / 1080.0))
        elif h is None:
            h = min(0.92, max(0.06, w * 1080.0 / 1920.0))
        else:
            _h_px = w * 1080.0 / 1920.0
            if abs(h - _h_px) > 0.25 * max(h, _h_px):
                reasons.append(f"scene_object_aspect_fixed:{query}:h={h:.2f}->{_h_px:.2f}")
                h = min(0.92, max(0.06, _h_px))
        params: dict = {}
        for key in _SCENE_OBJECT_PARAM_KEYS:
            if key in item and item[key] is not None:
                val = item[key]
                if isinstance(val, (str, int, float)) and not isinstance(val, bool):
                    params[key] = val
        candidates.append(({
            "query": query, "canonical": canonical, "x": x, "y": y,
            "w": w, "h": h, "layer": layer, "painter_params": params,
            "slot": f"xy:{x:.3f}:{y:.3f}",
            "scale": min(2.6, max(0.5, max(w * 1080.0, h * 1920.0) / 210.0)),
            "width_px": w * 1080.0, "height_px": h * 1920.0,
        }, _explicit_geom))
    # R6-A cap phase: per-layer caps (FG/MG/BG/sky <= 4, total <= 10),
    # decided explicit-geometry entries first (input order within
    # each priority class), emitted in the original input order.
    _cap_per_layer: dict[str, int] = {layer: 0 for layer in _SCENE_OBJECT_LAYERS}
    _cap_total = 0
    _keep = [False] * len(candidates)
    for _ci in sorted(range(len(candidates)),
                      key=lambda i: (0 if candidates[i][1] else 1, i)):
        _obj, _exp = candidates[_ci]
        _layer = _obj["layer"]
        if (_cap_per_layer[_layer] >= _SCENE_OBJECT_LAYER_CAPS[_layer]
                or _cap_total >= _SCENE_OBJECT_TOTAL_CAP):
            reasons.append(f"scene_object_cap_diagram:{_obj['query']}")
            continue
        _cap_per_layer[_layer] += 1
        _cap_total += 1
        _keep[_ci] = True
    objects = [candidates[i][0] for i in range(len(candidates)) if _keep[i]]
    return objects, reasons


_CELESTIAL_DIAGRAM_CANONS = frozenset({"sun", "sunset_sun"})


def focal_props_have_celestial(props) -> bool:
    """True when the drawn focal props include a sun/sunset.

    R6-A: every kept prop draws (the compile path draws all kept
    props in depth order; the old [:4] draw cap is gone with the
    cap-4 semantics), so the check reads ALL props, not the first
    4. Canon via the shared focal registry, so "setting sun" /
    "red sun" count.
    """
    if not isinstance(props, list):
        return False
    try:
        from modules.focal_registry import canonical_query as _cq
    except Exception:
        return False
    return any(
        _cq(str(fp.get("query") or "")) in _CELESTIAL_DIAGRAM_CANONS
        for fp in props if isinstance(fp, dict)
    )


def scene_has_drawn_celestial(scene: Optional[dict]) -> bool:
    """True when the reconciled focal props drawn for this scene
    include a gate-passing sun/sunset — from the diagram, the prose,
    or an explicit recipe prop, whichever source reconcile kept.

    Until-round-2 integration fix (Stream B hole, generalised): the
    sky painter draws its own sun disc/glow for day_sunny /
    golden_sunset moods, and the parametric sun painter draws a
    second, positioned one — two suns in one sky. The sky disc is
    the default; a drawn celestial wins, so both sky call sites
    suppress the disc when this is true. Keyed on the RECONCILED
    props (the same helper the drawing paths use), not the raw
    diagram: a gated sun does not suppress the disc, and a prose
    sun counts exactly like a diagram one. A custom scene_graph
    owns the whole sky itself and never draws these props — never
    suppress there. Never raises: on any error the disc stays.
    """
    if not isinstance(scene, dict):
        return False
    _graph = scene.get("scene_graph")
    if isinstance(_graph, dict) and _graph.get("mode") == "custom_scene_graph":
        return False
    try:
        props, _reasons = focal_props_for_description(scene)
        return focal_props_have_celestial(props)
    except Exception:
        return False


def scene_objects_from_bg(bg_description: str) -> list[dict]:
    """Deterministic diagram entries derived from bg_description ONLY.

    The fallback the storyboard uses when the LLM returns too few
    scene objects: every object ``extract_bg_objects`` finds gets a
    diagram entry on a per-layer position grid (left / centre /
    right within its layer, cycling). No narration, no title, no
    keyword guessing beyond the shared bg-object extraction — the
    same extraction the recipe reconcile already trusts.
    """
    entries: list[dict] = []
    _x_by_layer: dict[str, int] = {}
    _xs = (0.24, 0.50, 0.76)
    for obj in extract_bg_objects(bg_description):
        layer = str(obj.get("layer") or "midground").lower()
        if layer not in _SCENE_OBJECT_LAYERS:
            layer = "midground"
        _n = _x_by_layer.get(layer, 0)
        _x_by_layer[layer] = _n + 1
        entries.append({
            "query": str(obj.get("query") or ""),
            "layer": layer,
            "x": _xs[_n % len(_xs)],
        })
    return entries


# ── R7-A: render-time shot_spec derivation ───────────────────────────────
# Until-done round 7 diagnosis (measured, VERIFICATION_REPORT §6):
# the depth composer, library resolver and rig consume
# ``shot_spec`` — but the render path populated none of it from the
# data it already receives, so every new mechanism starved
# (``objects: []``, ``palette: null``, no primary, ``idle_breathe``
# despite "Reach toward..."). This section derives a spec at render
# time from evidence the scene already carries, so the existing
# consumers execute on real scenes. It is the ONLY new derivation
# path: storyboard-time spec building stays in script_gen.py, which
# this module never imports (no new top-level import, no cycle).
#
# NARRATION BOUNDARY (read the whole block before touching this code):
# ``narration`` is spoken-only evidence. It is NEVER a source of
# objects, places, actions or themes here: no object is ever created
# from narration, no location is ever inferred from it, and the
# character verb is never classified from it. Its ONE use is a
# tie-break vote in primary selection: among objects ALREADY
# evidenced by the diagram / bg_description, the one whose name the
# narration also carries may be chosen as primary. A narration
# naming nothing evidenced changes nothing. Title is never read.
# ``action_description`` / ``visual_action`` are the choreography
# fields: they alone feed the character-verb classifiers, exactly
# as the rig already consumes them (never narration).
#
# Sources, in order, all pre-existing scene fields (no new input):
#   objects:  the scene_objects diagram, mapped with the depth
#             grade of script_gen._shot_spec_objects_from_scene_objects
#             (foreground 1.24 / midground 1.06 / background 0.88 /
#             sky 0.76); else scene_objects_from_bg + normalize
#             (the shared diagram completion: dedup, layer fix, cap).
#   primary:  exactly one. shot_intent hero_prop/subject matching
#             exactly one derived object, else a narration key-noun
#             matching a derived object (boundary above), else the
#             largest object in midground/foreground (grade scale;
#             all-background/sky shots fall back to largest overall).
#             The primary's scale is boosted like the plan path in
#             script_gen (x1.25, capped 2.0, strictly above the rest)
#             so the contract's primary-visibility check (n) holds.
#   character: verb from action_description/visual_action via
#             classify_action_family + _script_motions (both lazy
#             imports inside the function — no top-level import, no
#             cycle); positions from stickman_x/y + end; facing /
#             expression only when already an enum value in code.
#   camera:   framing = first SHOT_TYPES value among shot_spec >
#             shot_intent.framing > shot_type (the plan vocabulary
#             "ots"/"top_down"/... is NOT silently mapped to a shot
#             type: an unlisted intent framing falls through to
#             shot_type instead of being guessed); movement from
#             camera_motion; zoom only when the existing spec
#             already carries a number (never invented).
#   theme:    family = world_theme verbatim; palette/light = enum
#             tokens parsed from the PALETTE:/LIGHT: segments of
#             bg_description only (absent -> None, never guessed;
#             lighting_mood is deliberately NOT consulted here).
#   physics:  world_physics when an enum value, else "normal"
#             (the plan path's default).
#   fx:       shot_intent.fx filtered to the fx enum, minus the
#             no-value tokens "auto"/"none" (plan-path rule).
#
# Enum tables below are COPIES of the enums in script_gen.py (same
# values, same spelling), because this module must not import
# script_gen. Drift is caught by the R7-A probe, which validates
# every derived spec with the real validate_shot_spec.
# Two measured gaps are recorded, not papered over:
#   * Families reach / wave / look_up / look_down have NO preset
#     verb in ANIM_PRESETS (stickman_rig._apply_action_family_pose
#     draws them parametrically over a generic idle base). The spec
#     therefore cannot name them as character.action without
#     inventing an enum value; the staged stickman_anim (usually
#     the generic idle_breathe base the family overlay already
#     applies to) is kept, and a later round must read the family
#     from action_description/visual_action via
#     classify_action_family — the same classifier the rig uses.
#   * When normalize_scene_objects drops EVERY fallback entry
#     (F3 S02: the prose names only "cloud", which has no
#     canonical), derivation falls back to the raw fallback
#     entries mapped with grade scale, so the shot still declares
#     its evidenced object instead of deriving nothing at all.
#     The fallback reuses normalize's layer-default positions and
#     only skips its canonical filter; it fires solely when the
#     normalized list is empty.

_RENDER_SPEC_LAYERS = ("foreground", "midground", "background", "sky")
_RENDER_SPEC_LAYER_DEPTH = {"sky": 0.1, "background": 0.3, "midground": 0.6, "foreground": 0.9}
# SHOT_TYPES (script_gen.py) — the framing enum validate_shot_spec checks.
_RENDER_SPEC_SHOT_TYPES = (
    "closeup", "extreme_closeup", "medium", "wide", "low_angle",
    "high_angle", "tracking", "dutch_zoom", "rule_thirds_left",
    "rule_thirds_right", "worm_eye_up", "bird_eye_down",
    "over_the_shoulder", "silhouette_backlit",
)
# CAMERA_MOTIONS (script_gen.py) — the movement enum.
_RENDER_SPEC_CAMERA_MOTIONS = (
    "zoom_in", "zoom_in_fast", "zoom_out", "zoom_out_fast",
    "zoom_pulse", "pan_left", "pan_right", "shake", "face_snap_zoom",
    "double_punch", "freeze_punch", "handheld_cinematic",
    "whip_pan_right",
)
_RENDER_SPEC_FACINGS = ("front", "side_right", "side_left", "back_ots", "silhouette", "auto")
# SHOT_SPEC_EXPRESSIONS (script_gen.py): eye_state + brow_mode vocab.
_RENDER_SPEC_EXPRESSIONS = (
    "bloodshot", "eye_bags", "closed_tight",
    "neutral", "shocked", "worried", "angry", "happy",
)
_RENDER_SPEC_PALETTES = (
    "midnight_indigo", "crimson_noir", "frost_cyan", "shadow_violet",
    "amber_panic", "pitch_black_red", "emerald_toxic", "golden_cinema",
    "cyber_magenta",
)
# SHOT_SPEC_LIGHTS (script_gen.py) — LIGHTING_MOODS keys + golden lights.
_RENDER_SPEC_LIGHTS = (
    "auto", "day_sunny", "morning_sun", "golden_sunset", "starry_night",
    "3am_dark", "backlit_nightmare", "cyber_neon", "storm_overcast",
    "red_emergency", "amber_panic", "amber_warning_strobe",
)
_RENDER_SPEC_FX = (
    "impact_flash", "radial_burst", "vignette_focus", "rgb_glitch",
    "cinema_bars", "auto", "none",
    "speed_lines", "impact_shake", "motion_blur_background",
)
_RENDER_SPEC_PHYSICS = (
    "normal", "zero_gravity", "heavy_crash", "time_freeze",
    "chaos_storm", "spotlight_twist", "violent_impact",
)
# Motion (shot_contract._script_motions) -> preset verb. The table is
# the rig/contract mapping itself (shot_contract._ANIM_MOTION +
# stickman_rig._apply_action_family_pose preset map): every value is
# an ANIM_PRESETS key, nothing invented.
_RENDER_SPEC_MOTION_VERBS = {
    "fly": "fly_sky", "float": "float_panic", "fall": "freefall",
    "run": "run_fast", "walk": "walk_casual", "sit": "sit_think",
    "kneel": "kneel_plead", "lie": "lie_flat_floor",
    "stand_still": "idle_breathe", "tremble": "shiver_freeze",
}
# Family (character_director._ACTION_POSE_FAMILIES) -> preset verb,
# only where the rig itself samples a preset for the family.
# reach / wave / look_up / look_down are DELIBERATELY absent: no
# preset verb exists for them in code (see the section header).
_RENDER_SPEC_FAMILY_VERBS = {
    "point": "idea_point", "shield": "shield_duck",
    "locomotion": "walk_casual", "locomotion_fast": "run_fast",
    "swim": "swim_tread", "freeze": "shiver_freeze",
}
# Generic grammar words, never key nouns (narration vote only).
_RENDER_SPEC_STOPWORDS = frozenset({
    "a", "an", "the", "of", "in", "on", "at", "to", "from", "with",
    "and", "or", "is", "are", "was", "were", "be", "by", "for",
})


def _render_spec_norm(text) -> str:
    """Normalise a name for comparison: lowercase, words separated."""
    return re.sub(r"[^a-z0-9]+", " ", str(text or "").lower()).strip()


def _render_spec_key_words(text) -> list[str]:
    """Content words of a name: normalised, stopwords and 1-2 letter
    fragments dropped (they match everywhere and prove nothing)."""
    return [w for w in _render_spec_norm(text).split()
            if w not in _RENDER_SPEC_STOPWORDS and len(w) >= 3]


def _render_spec_segment(bg: str, marker: str) -> str:
    """Text after ``MARKER:`` up to the next labelled segment, or "".

    Markers are the five labelled segments of a structured
    bg_description. Unlabelled prose has no segment to parse.
    """
    text = str(bg or "")
    markers = ("FOREGROUND:", "MIDGROUND:", "BACKGROUND:", "LIGHT:", "PALETTE:")
    start = text.upper().find(marker)
    if start < 0:
        return ""
    body_start = start + len(marker)
    end = len(text)
    for other in markers:
        if other == marker:
            continue
        idx = text.upper().find(other, body_start)
        if 0 <= idx < end:
            end = idx
    return text[body_start:end]


def _render_spec_enum_token(segment: str, tokens) -> Optional[str]:
    """First enum token named (whole-token) in ``segment``, else None.

    The segment's prose ("amber panic", "day sunny") is normalised
    the same way the enum is spelled ("amber_panic"), so a colour /
    light description names an enum only when it actually spells
    one. Nothing is guessed from colour words: "red" never becomes
    red_emergency, "amber" alone never becomes amber_panic.
    """
    norm = re.sub(r"[^a-z0-9]+", "_", str(segment or "").lower()).strip("_")
    if not norm:
        return None
    padded = f"_{norm}_"
    for token in tokens:
        if f"_{token}_" in padded:
            return token
    return None


def _render_spec_grade(layer: str) -> tuple[float, float]:
    """(depth, scale) grade for a layer (builder formula, pinned)."""
    depth = _RENDER_SPEC_LAYER_DEPTH.get(str(layer or "").strip().lower(), 0.6)
    return depth, round(0.7 + 0.6 * depth, 2)


def _render_spec_objects_from_diagram(raw) -> tuple[list[dict], dict]:
    """Map a scene_objects diagram exactly as
    script_gen._shot_spec_objects_from_scene_objects does: asset =
    query verbatim, layer (midground fallback), slot = normalised
    {x, y} coordinates when both are numeric else "center_back",
    depth + grade scale. No canonical filter, no dedup, no
    mutation — the builder's own semantics, copied, not improved.

    R8-D: returns ``(objects, coverage)``. The coverage record
    (``modules.derive_coverage``) gives every diagram entry exactly
    one outcome: kept, or dropped with a named reason
    (``invalid-entry:...``). The mapping itself is unchanged.
    """
    from modules.derive_coverage import build_coverage_record
    out: list[dict] = []
    cov_entries: list[dict] = []
    if not isinstance(raw, list):
        return out, build_coverage_record("diagram", cov_entries)
    for item in raw:
        if not isinstance(item, dict):
            cov_entries.append({
                "candidate": "", "layer": "", "source": "diagram",
                "outcome": "dropped", "reason": "invalid-entry:not-a-dict",
                "asset": None, "primary": False,
                "detail": f"entry type {type(item).__name__}",
            })
            continue
        query = str(item.get("query") or "").strip()
        if not query:
            cov_entries.append({
                "candidate": "", "layer": "", "source": "diagram",
                "outcome": "dropped", "reason": "invalid-entry:no-query",
                "asset": None, "primary": False, "detail": None,
            })
            continue
        raw_layer = str(item.get("layer") or "midground").strip().lower()
        layer = raw_layer
        detail = None
        if layer not in _RENDER_SPEC_LAYERS:
            layer = "midground"
            detail = f"layer-fixed:{raw_layer}->midground"
        if isinstance(item.get("x"), (int, float)) and isinstance(item.get("y"), (int, float)) \
                and not isinstance(item.get("x"), bool) and not isinstance(item.get("y"), bool):
            slot: object = {"x": float(item["x"]), "y": float(item["y"])}
        else:
            slot = "center_back"
        depth, scale = _render_spec_grade(layer)
        out.append({"asset": query, "layer": layer, "slot": slot,
                    "scale": scale, "depth": depth})
        cov_entries.append({
            "candidate": query, "layer": layer, "source": "diagram",
            "outcome": "kept", "reason": "kept",
            "asset": query, "primary": False, "detail": detail,
        })
    return out, build_coverage_record("diagram", cov_entries)


def _render_spec_objects_from_bg(bg: str, scene: Optional[dict]) -> tuple[list[dict], dict]:
    """Map the bg_description fallback diagram through normalize.

    scene_objects_from_bg gives per-layer entries; normalize
    completes them (dedup, layer fix, cap) and drops unmapped
    entries with a reason. Only when normalize drops EVERYTHING
    does the empty-normalize fallback keep the raw entries (grade
    scale, layer-default position) — see the section header.

    R8-D: returns ``(objects, coverage)``. Two changes, both inside
    this function only: (1) normalize's reasons are CAPTURED instead
    of discarded, so every dropped entry gets one named reason in
    the coverage record (``modules.derive_coverage`` classifies
    them); no drop is ever silent. (2) Before normalize, an entry
    whose query has no resolving form is rescued ONLY by a general
    grammatical rule (plural / head-noun) whose result already
    resolves through the focal registry — never a per-topic word,
    never an invented canonical. The normalize semantics, the cap,
    and the empty-normalize fallback are otherwise unchanged.
    """
    from modules.derive_coverage import (
        build_coverage_record, classify_drop, looks_like_action_or_effect,
        rescue_query,
    )
    from modules.focal_registry import canonical_query as _cq
    entries = scene_objects_from_bg(bg)
    if not entries:
        return [], build_coverage_record("bg", [])
    # Rescue pass (R8-D): rewrite an entry's query only to a form
    # the registry already resolves. The ORIGINAL query stays the
    # record's candidate; the rescued form is the spec asset.
    work: list[dict] = []
    rescued_by_index: dict[int, tuple[str, str]] = {}
    for _idx, _entry in enumerate(entries):
        _query = str(_entry.get("query") or "").strip()
        _rescued = rescue_query(_query, _cq) if _query else None
        if _rescued is not None:
            _new = dict(_entry)
            _new["query"] = _rescued[0]
            work.append(_new)
            rescued_by_index[_idx] = _rescued
        else:
            work.append(_entry)
    try:
        normalized, _reasons = normalize_scene_objects(work, scene)
    except Exception:
        normalized, _reasons = [], []
    # Match normalized objects back to work entries, in order, by
    # query string (normalize dedups by canonical, so a later entry
    # sharing a canonical with an earlier one finds no match here
    # and is classified as a duplicate drop below).
    _remaining = list(normalized)
    kept_obj: dict[int, dict] = {}
    for _idx, _entry in enumerate(work):
        _q = str(_entry.get("query") or "")
        for _j, _obj in enumerate(_remaining):
            if str(_obj.get("query") or "") == _q:
                kept_obj[_idx] = _obj
                del _remaining[_j]
                break
    fallback = bool(entries) and not normalized
    out: list[dict] = []
    cov_entries: list[dict] = []
    for _idx, _entry in enumerate(work):
        _orig = entries[_idx]
        _cand = str(_orig.get("query") or "")
        _layer = str(_orig.get("layer") or "midground").strip().lower()
        if _layer not in _RENDER_SPEC_LAYERS:
            _layer = "midground"
        _rescued = rescued_by_index.get(_idx)
        if _idx in kept_obj:
            obj = kept_obj[_idx]
            layer = str(obj.get("layer") or "midground").strip().lower()
            if layer not in _RENDER_SPEC_LAYERS:
                layer = "midground"
            depth, scale = _render_spec_grade(layer)
            asset = str(obj.get("query") or "")
            out.append({
                "asset": asset,
                "layer": layer,
                "slot": {"x": float(obj.get("x")), "y": float(obj.get("y"))},
                "scale": scale, "depth": depth,
            })
            if _rescued is not None:
                reason = f"kept:rescued:{_rescued[1]}"
                detail = f"{_cand}->{asset}"
            else:
                reason, detail = "kept", None
            cov_entries.append({
                "candidate": _cand, "layer": _layer, "source": "bg",
                "outcome": "kept", "reason": reason,
                "asset": asset, "primary": False, "detail": detail,
            })
            continue
        if fallback:
            # Empty-normalize fallback: every entry was unmapped, but
            # the prose still evidences them; declare them rather
            # than deriving no spec at all. Positions reuse
            # normalize's layer defaults. (Rescued forms are used
            # here too; a rescue that resolved would have kept the
            # entry above, so in practice these are the raw forms.)
            layer = _layer
            dx, dy = _LAYER_DEFAULT_XY[layer]
            try:
                x = float(_entry.get("x")) if _entry.get("x") is not None else dx
            except (TypeError, ValueError):
                x = dx
            try:
                y = float(_entry.get("y")) if _entry.get("y") is not None else dy
            except (TypeError, ValueError):
                y = dy
            depth, scale = _render_spec_grade(layer)
            query = str(_entry.get("query") or "").strip()
            if not query:
                continue
            out.append({"asset": query, "layer": layer,
                        "slot": {"x": min(0.97, max(0.03, x)),
                                 "y": min(0.97, max(0.03, y))},
                        "scale": scale, "depth": depth})
            cov_entries.append({
                "candidate": _cand, "layer": _layer, "source": "bg",
                "outcome": "kept", "reason": "kept:fallback-raw",
                "asset": query, "primary": False, "detail": None,
            })
            continue
        # Dropped by normalize: exactly one named reason. The entry
        # canonical (for the duplicate check) is the registry
        # canonical of the candidate, or of its rescued form.
        try:
            _canon = _cq(_cand) or (_cq(_rescued[0]) if _rescued else "") or ""
        except Exception:
            _canon = ""
        try:
            _gate_canons = match_described_objects(_cand)
        except Exception:
            _gate_canons = []
        _covered = _cand in _NON_FOCAL_CANONICALS or any(
            str(g) in _NON_FOCAL_CANONICALS for g in (_gate_canons or []))
        _is_action = looks_like_action_or_effect(
            _cand, _CHUNK_VERBS, _EFFECT_WORDS)
        reason = classify_drop(_cand, _layer, _canon, _reasons,
                               covered=_covered, is_action=_is_action)
        cov_entries.append({
            "candidate": _cand, "layer": _layer, "source": "bg",
            "outcome": "dropped", "reason": reason,
            "asset": None, "primary": False, "detail": None,
        })
    return out, build_coverage_record("bg", cov_entries, fallback=fallback)


def _render_spec_name_matches(asset: str, candidate: str, canonical_query) -> bool:
    """True when ``candidate`` names ``asset``: normalised equality,
    or the same shared canonical (focal_registry). Candidate is a
    plan value (hero_prop / subject), never narration."""
    if not asset or not candidate:
        return False
    if _render_spec_norm(asset) == _render_spec_norm(candidate):
        return True
    if canonical_query is None:
        return False
    try:
        ca, cc = canonical_query(asset), canonical_query(candidate)
    except Exception:
        return False
    return bool(ca) and ca == cc


def _render_spec_pick_primary(objects: list[dict], scene: dict, intent: dict) -> int:
    """Index of the primary object (exactly one), by the priority in
    the section header. Never raises; -1 is impossible here (the
    caller guarantees a non-empty list) but kept as a guard.
    """
    if not objects:
        return -1
    try:
        from modules.focal_registry import canonical_query as _cq
    except Exception:
        _cq = None
    # 1. shot_intent hero_prop, then subject: exactly one match wins.
    hero = str(intent.get("hero_prop") or scene.get("hero_prop") or "").strip()
    subject = str(intent.get("subject") or "").strip()
    for candidate in (hero, subject):
        if not candidate:
            continue
        matches = [i for i, o in enumerate(objects)
                   if _render_spec_name_matches(str(o.get("asset") or ""), candidate, _cq)]
        if len(matches) == 1:
            return matches[0]
    # 2. Narration key-noun vote (boundary in the section header):
    #    only among objects already derived. A full-phrase match
    #    outranks a single shared word; scale breaks the rest.
    narration = str(scene.get("narration") or "")
    narr_padded = f" {_render_spec_norm(narration)} "
    narr_words = set(_render_spec_key_words(narration))
    best_idx, best_key = -1, None
    for i, o in enumerate(objects):
        asset = str(o.get("asset") or "")
        words = _render_spec_key_words(asset)
        if not words:
            continue
        phrase = 1 if f" {_render_spec_norm(asset)} " in narr_padded else 0
        shared = 1 if narr_words & set(words) else 0
        if not (phrase or shared):
            continue
        key = (phrase, shared, float(o.get("scale") or 0.0), -i)
        if best_key is None or key > best_key:
            best_key, best_idx = key, i
    if best_idx >= 0:
        return best_idx
    # 3. Largest in midground/foreground, else largest overall.
    #    Grade scale already encodes depth, so "largest" is the
    #    grade maximum; ties keep the earliest object.
    pool = [i for i, o in enumerate(objects)
            if str(o.get("layer") or "") in ("midground", "foreground")] or list(range(len(objects)))
    best = pool[0]
    for i in pool[1:]:
        if float(objects[i].get("scale") or 0.0) > float(objects[best].get("scale") or 0.0):
            best = i
    return best


def _render_spec_character(scene: dict, existing_spec: dict) -> dict:
    """Character block: verb from the choreography fields only.

    Classifier imports are lazy, inside this function: shot_contract
    is stdlib-only and character_director / stickman_rig import no
    sibling at top level, so no cycle can form; a failed import
    degrades to "no mapping" instead of raising. Priority: the
    most specific scripted motion, then the action family, then the
    staged stickman_anim when it is itself a valid verb, then the
    generic idle_breathe base (the base the family overlay applies
    to in the rig). Narration is never classified.
    """
    action_text = str(scene.get("action_description") or scene.get("visual_action") or "")
    motions: list = []
    try:
        from modules.shot_contract import _script_motions as _motions_fn
        motions = _motions_fn(action_text) or []
    except Exception:
        motions = []
    family = None
    try:
        from modules.character_director import classify_action_family as _classify_fn
        family = _classify_fn(action_text)
    except Exception:
        family = None
    try:
        from modules.stickman_rig import ANIM_PRESETS as _presets
        valid_verbs = set(_presets) | {"none"}
    except Exception:
        valid_verbs = {"none"}
    action = None
    for motion in motions:
        verb = _RENDER_SPEC_MOTION_VERBS.get(str(motion))
        if verb and verb in valid_verbs:
            action = verb
            break
    if action is None and family:
        verb = _RENDER_SPEC_FAMILY_VERBS.get(str(family))
        if verb and verb in valid_verbs:
            action = verb
    if action is None:
        staged = str(scene.get("stickman_anim") or "").strip()
        if staged in valid_verbs:
            action = staged
    if action is None:
        action = "idle_breathe" if "idle_breathe" in valid_verbs else "none"

    def _coord(value, fallback=None):
        if isinstance(value, (int, float)) and not isinstance(value, bool) \
                and 0.0 <= float(value) <= 1.0:
            return float(value)
        if fallback is not None:
            return _coord(fallback)
        return None

    start_x = _coord(scene.get("stickman_x"))
    start_y = _coord(scene.get("stickman_y"))
    end_x = _coord(scene.get("stickman_end_x"), start_x)
    end_y = _coord(scene.get("stickman_end_y"), start_y)
    character: dict = {"action": action}
    if start_x is not None:
        character["start_x"] = start_x
    if start_y is not None:
        character["start_y"] = start_y
    if end_x is not None:
        character["end_x"] = end_x
    if end_y is not None:
        character["end_y"] = end_y
    facing = str(scene.get("facing") or "auto").strip()
    character["facing"] = facing if facing in _RENDER_SPEC_FACINGS else "auto"
    # Expression: the existing spec's, else the scene's eye_state —
    # only when already an enum value (plan-path rule). No enum
    # exists beyond these values; anything else is dropped, never
    # guessed.
    expr = None
    existing_ch = existing_spec.get("character") if isinstance(existing_spec, dict) else None
    if isinstance(existing_ch, dict):
        expr = existing_ch.get("expression")
    if expr is None:
        expr = scene.get("eye_state")
    if expr is not None and str(expr) in _RENDER_SPEC_EXPRESSIONS:
        character["expression"] = str(expr)
    return character


def _render_spec_camera(scene: dict, intent: dict, existing_spec: dict) -> dict:
    """Camera block. Framing/movement are taken only when already
    enum values; an unlisted value falls through to the next
    source instead of being mapped or guessed."""
    camera: dict = {}
    framing = None
    existing_cam = existing_spec.get("camera") if isinstance(existing_spec, dict) else None
    candidates = []
    if isinstance(existing_cam, dict):
        candidates.append(existing_cam.get("framing"))
    candidates.append(intent.get("framing"))
    candidates.append(scene.get("shot_type"))
    for cand in candidates:
        value = str(cand or "").strip()
        if value in _RENDER_SPEC_SHOT_TYPES:
            framing = value
            break
    if framing:
        camera["framing"] = framing
    movement = None
    move_candidates = [scene.get("camera_motion"), scene.get("camera_fx")]
    if isinstance(existing_cam, dict):
        move_candidates.append(existing_cam.get("movement"))
    for cand in move_candidates:
        value = str(cand or "").strip()
        if value in _RENDER_SPEC_CAMERA_MOTIONS:
            movement = value
            break
    if movement:
        camera["movement"] = movement
    if isinstance(existing_cam, dict):
        zoom = existing_cam.get("zoom")
        if isinstance(zoom, (int, float)) and not isinstance(zoom, bool):
            camera["zoom"] = zoom
    return camera


def _derive_render_shot_spec(scene: dict):
    """Build the render-time shot_spec for one scene, or (None, None).

    Returns ``(spec, coverage)``: ``spec`` is the derived shot_spec
    (or None), and ``coverage`` is the derivation-coverage record
    (``modules.derive_coverage``) giving every consulted candidate
    exactly one outcome — kept in the spec, or dropped with a named
    reason. Returns ``(None, None)`` when the scene already carries
    a spec with a non-empty objects[] (leave it absolutely alone),
    when no objects can be evidenced at all, or when the scene is
    not a dict. Never mutates its input: every object in the
    returned spec is freshly built, and the record is fresh data.

    R8-D: the coverage record is built by the two object functions;
    this function only marks the primary in it and records which
    source was consulted (a stored diagram shadows the bg
    candidates; a diagram that yields nothing falls through to bg
    and its invalid entries are counted, not silently passed over).
    Primary precedence, the prominence boost, character, camera,
    theme, physics and fx are UNCHANGED from R7-A.
    """
    if not isinstance(scene, dict):
        return None, None
    existing = scene.get("shot_spec")
    if isinstance(existing, dict):
        objs = existing.get("objects")
        if isinstance(objs, list) and len(objs) > 0:
            return None, None
    existing_spec = existing if isinstance(existing, dict) else {}
    intent = scene.get("shot_intent")
    intent = intent if isinstance(intent, dict) else {}
    # Objects: stored diagram first (builder mapping), else the
    # bg_description fallback through normalize.
    objects, coverage = _render_spec_objects_from_diagram(scene.get("scene_objects"))
    if not objects:
        _diagram_dropped = coverage.get("dropped", 0)
        objects, coverage = _render_spec_objects_from_bg(str(scene.get("bg_description") or ""), scene)
        if _diagram_dropped:
            coverage["diagram_invalid_dropped"] = _diagram_dropped
    else:
        # The diagram won: bg candidates were never consulted.
        try:
            coverage["shadowed_bg_candidates"] = len(
                scene_objects_from_bg(str(scene.get("bg_description") or "")))
        except Exception:
            coverage["shadowed_bg_candidates"] = 0
    if not objects:
        return None, None
    primary_idx = _render_spec_pick_primary(objects, scene, intent)
    for i, obj in enumerate(objects):
        obj["primary"] = (i == primary_idx)
    # Mark the primary in the coverage record (kept entries are in
    # spec order, so the primary_idx-th kept entry is the primary).
    _kept_seen = -1
    for _entry in coverage.get("entries", []):
        if _entry.get("outcome") == "kept":
            _kept_seen += 1
            if _kept_seen == primary_idx:
                _entry["primary"] = True
    if 0 <= primary_idx < len(objects):
        coverage["primary"] = objects[primary_idx].get("asset")
    # Prominence boost (plan-path rule): the primary is strictly
    # the largest object, capped at 2.0.
    if 0 <= primary_idx < len(objects):
        primary = objects[primary_idx]
        others = [float(o.get("scale") or 0.0) for j, o in enumerate(objects) if j != primary_idx]
        top = max(others) if others else 0.0
        primary["scale"] = round(min(2.0, max(float(primary.get("scale") or 0.0) * 1.25, top + 0.01)), 2)
    bg = str(scene.get("bg_description") or "")
    family = str(scene.get("world_theme") or "").strip() or None
    theme = {
        "family": family,
        "palette": _render_spec_enum_token(_render_spec_segment(bg, "PALETTE:"), _RENDER_SPEC_PALETTES),
        "light": _render_spec_enum_token(_render_spec_segment(bg, "LIGHT:"), _RENDER_SPEC_LIGHTS),
    }
    physics = str(scene.get("world_physics") or "normal").strip()
    if physics not in _RENDER_SPEC_PHYSICS:
        physics = "normal"
    # R8-D: a missing / non-list intent fx is no fx (previously the
    # comprehension iterated a None and the whole derivation
    # degraded to None — a scene with no shot_intent lost its spec
    # entirely, silently).
    fx_raw = intent.get("fx")
    fx_list = fx_raw if isinstance(fx_raw, list) else []
    fx = [str(f) for f in fx_list
          if str(f) in _RENDER_SPEC_FX and str(f) not in ("auto", "none")]
    return {
        "objects": objects,
        "character": _render_spec_character(scene, existing_spec),
        "camera": _render_spec_camera(scene, intent, existing_spec),
        "theme": theme,
        "physics": physics,
        "fx": fx,
    }, coverage


def _derive_with_coverage(scene):
    """``(spec, coverage)`` with derive's swallow-exceptions safety.

    The one place the ``(None, None)`` degradation lives, shared by
    :func:`derive_render_shot_spec` (spec only, public API
    unchanged) and :func:`populate_render_spec` (spec + record).
    """
    try:
        return _derive_render_shot_spec(scene)
    except Exception:
        return None, None


def derive_render_shot_spec(scene) -> Optional[dict]:
    """Derive a render-time shot_spec from a scene's own evidence.

    Pure and total: never mutates ``scene``, never raises (any
    error degrades to None, i.e. "no derived spec — render exactly
    as before"). Returns None when the scene already carries a
    dict shot_spec with a non-empty objects[]: an existing spec is
    left absolutely alone, whatever its other fields say. See the
    R7-A section header for the source order and the narration
    boundary. Narration is spoken-only: it is read here solely as
    a primary-selection vote among objects already evidenced by
    the diagram / bg_description, never as a source of objects,
    places or actions. R8-D: the derivation-coverage record is NOT
    returned here (public API unchanged); it travels on the
    render-time copy built by :func:`populate_render_spec`.
    """
    derived, _coverage = _derive_with_coverage(scene)
    return derived


def populate_render_spec(scene):
    """Return the scene carrying a shot_spec, without mutating it.

    COPY-ONLY, by contract: a scene that already carries a valid
    spec (dict shot_spec with non-empty objects[]) or that already
    carries ``_shot_spec_source == "render_derived"`` is returned
    as the ORIGINAL object, untouched. Otherwise, when derivation
    succeeds, a SHALLOW copy is returned carrying ``shot_spec`` +
    ``_shot_spec_source = "render_derived"`` — shallow, so the
    caller's ``review_reasons`` list object is shared with the
    copy (the render choke point appends flags through it). When
    derivation yields nothing, the original object is returned.
    Idempotent: populate(populate(x)) returns the same spec (the
    second call hits the already-derived short-circuit).

    R8-D: the copy ALSO carries ``_derive_coverage``, the
    derivation-coverage record (every consulted candidate: kept or
    dropped with a named reason). The record lives ONLY on the
    copy — the caller's dict gains no ``shot_spec`` /
    ``_shot_spec_source`` / ``_derive_coverage`` key, exactly as
    the derived spec itself never reaches the episode dump. One
    compact pointer IS written to the shared review channel: when
    the record has drops and the caller already carries a
    ``review_reasons`` list, a single deduped
    ``derive_coverage:<kept>/<candidates>:dropped=<n>`` reason is
    appended to that shared list, so the coverage is checkable in
    the post-render dump without flooding it. No list is created
    here, and ``needs_review`` is never set here.
    """
    if not isinstance(scene, dict):
        return scene
    spec = scene.get("shot_spec")
    if isinstance(spec, dict) and isinstance(spec.get("objects"), list) and len(spec["objects"]) > 0:
        return scene
    if scene.get("_shot_spec_source") == "render_derived":
        return scene
    derived, coverage = _derive_with_coverage(scene)
    if derived is None:
        return scene
    out = dict(scene)
    out["shot_spec"] = derived
    out["_shot_spec_source"] = "render_derived"
    if isinstance(coverage, dict):
        out["_derive_coverage"] = coverage
        try:
            from modules.derive_coverage import coverage_summary_reason
            _summary = coverage_summary_reason(coverage)
        except Exception:
            _summary = None
        if _summary:
            _reasons = out.get("review_reasons")
            if isinstance(_reasons, list) and _summary not in _reasons:
                _reasons.append(_summary)
    return out


# ── REBUILD-A2: scene-graph composer record ─────────────────────────────
# The composer record is the ONE place that states, per shot, what the
# existing draw pipeline placed where — in the mandatory §3 order
# (COMPOSER_PLAN §3 / SHOT_SPEC_DESIGN.md §3):
#   (1) resolve registry -> library -> painter (the existing single
#       resolver, scene_architect.resolve_scene_object_fragment,
#       called once per query — never a detour, never a second
#       fetch, never a re-derived lookup);
#   (2) depth-layered solver: foreground / midground / background
#       (+ sky) + ground plane + ONE depth->scale grade
#       (depth_scale_for_layer, pinned coefficients) + occlusion
#       budget + primary protection measured ON THE DRAWN BBOX
#       (the Round 8 _r8a_* machinery, reused, not re-implemented);
#   (3) ONE atmosphere pass (palette_map.map_bg_description — the
#       Round 8 mapping, reused; no SVG/PIL split, no duplicate
#       colour logic);
#   (4) raster order record (background -> midground -> foreground,
#       hero composite from the rig, ONE camera crop, validated FX
#       — described by svg_vector_engine.composer_draw_plan);
#   (5) placed / dropped / covered / cropped / absent, kept
#       DISTINCT (the Round 3-4 lesson), every dropped object named
#       with its reason.
#
# RECORD ONLY. This function never moves, scales, gates or drops a
# prop: geometry enforcement already ran inside reconcile
# (_enforce_primary_frame_prominence, Round 8, on the final kept
# list). Re-solving here would double-enforce and change pixels.
# What it adds — the GAP at 19a5117 — is the placed/bbox record
# itself, so the contract (shot_contract checks (m)/(n)) and the
# rebuild harness can measure primary prominence ON THE FRAME
# instead of on spec fields, and so every described object is
# accounted for instead of silently missing. The hero is ALWAYS
# the vector rig; library art is never the hero (the resolver
# refuses hero characters; the record states the same rule).
# (The uncalled R6-A predecessor ``solve_depth_layers`` below
# records placements WITHOUT bboxes or resolve sources; this
# record supersedes it for measurement and leaves it untouched.)
#
# Kept props come from the SAME single reconcile the SVG builders
# consume (reconcile_recipe_with_description for recipe scenes,
# focal_props_for_description for no-recipe scenes — the two paths
# _bg_object_overlay / the recipe compiler already use), so the
# record measures the geometry actually drawn. A scene whose
# authored shot_spec names objects the kept list never built
# (the no-recipe path builds props from prose/diagram, not from
# the spec) is reported honestly: those objects are DROPPED with
# a named reason (``not_in_kept_list`` / ``unresolved_no_source`` /
# ``painter_unreachable``), never invented into placed. Making
# authored specs DRIVE kept construction is a draw-path change
# for the integration step, not something this record fakes.

_COMPOSER_DESIGN_W = 1080.0
_COMPOSER_DESIGN_H = 1920.0


def _composer_tokens(text: str) -> list[str]:
    """Word tokens for stem matching: lowercased, singular-ish."""
    toks = []
    for tok in re.split(r"[^a-z0-9]+", str(text or "").lower()):
        if not tok:
            continue
        if len(tok) > 3 and tok.endswith("es"):
            tok = tok[:-2]
        elif len(tok) > 3 and tok.endswith("s"):
            tok = tok[:-1]
        toks.append(tok)
    return toks


def _composer_resolve_source(query: str) -> str:
    """Resolve source for one query, from the single resolver itself.

    Calls ``scene_architect.resolve_scene_object_fragment`` once
    (registry -> vendored library -> parameterised painter, local
    only, no network — the same call the measurement path makes)
    and labels its answer. A lookup-only mirror drifted three
    times during development (verbatim vs mangled library keys;
    an over-permissive filename-stem map that names assets with
    no producible fragment), so the source is read off the real
    resolve, never re-derived. The one derived label is
    ``painter_unreachable:<canon>``: the resolver returns nothing
    although a painter family of that canonical exists — the
    painter is unreachable through resolve_focal_fragment because
    the canonical has no registry fragment (a pre-existing
    resolver gap in forbidden files, recorded here, not fixed
    here). Anything else empty is ``unresolved``. Never raises.
    """
    try:
        from modules.scene_architect import (
            resolve_scene_object_fragment as _resolve)
        from modules.focal_registry import _FRAGMENTS, canonical_query
        from modules.object_painters import PAINTER_CANONICALS
    except Exception:
        return "unresolved"
    try:
        q = str(query or "").strip()
        if not q:
            return "unresolved"
        frag, src = _resolve(q, 0.5, 0.5, size_px=220.0)
        if frag and src:
            if src == "registry":
                return "registry"
            if str(src).startswith("library:"):
                return str(src)
            if str(src).startswith("painter:"):
                return str(src)
            return str(src)
        canon = canonical_query(q)
        if canon and canon in PAINTER_CANONICALS and canon not in _FRAGMENTS:
            return f"painter_unreachable:{canon}"
        return "unresolved"
    except Exception:
        return "unresolved"


def _composer_match_score(asset: str, fp: dict) -> tuple[int, str]:
    """Match strength of one kept prop for one spec asset (0 = none).

    Exact normalised name (100) > shared registry canonical (90) >
    spec query/name field (70) > library-stem token containment
    (50). An empty canonical NEVER matches (the R5-A reader
    lesson: two empty keys are not the same asset). Never raises.
    """
    try:
        query = str((fp or {}).get("query") or "")
        if not asset or not query:
            return 0, ""
        a_norm = _focal_norm(asset)
        q_norm = _focal_norm(query)
        if a_norm and a_norm == q_norm:
            return 100, "exact"
        try:
            from modules.focal_registry import canonical_query as _cq
        except Exception:
            _cq = None
        if _cq is not None:
            a_canon, q_canon = _cq(asset), _cq(query)
            if a_canon and q_canon and a_canon == q_canon:
                return 90, "canonical"
        fp_canon = str((fp or {}).get("canonical") or "")
        if fp_canon and _focal_norm(fp_canon) == a_norm:
            return 90, "canonical"
        a_stem = str(asset).split(":", 1)[-1]
        a_toks = set(_composer_tokens(a_stem))
        q_toks = set(_composer_tokens(query))
        if a_toks and q_toks and (a_toks <= q_toks or q_toks <= a_toks):
            return 50, "stem"
        return 0, ""
    except Exception:
        return 0, ""


def build_composer_record(scene: dict, episode_scenes=None) -> Optional[dict]:
    """Build the scene-graph composer record for one shot.

    Pure: never mutates ``scene`` (or the reconcile inputs). When
    the scene carries no authored spec, the render-derived spec
    (populate_render_spec, copy-only) is used for accounting, so
    derived-spec shots are measured exactly as they render. When
    there is neither a spec nor any kept prop, the record still
    returns with empty lists — the contract reader treats that as
    "no record" and stays silent, as before. Never raises: any
    unexpected failure returns None (the pre-rebuild behaviour).
    """
    try:
        if not isinstance(scene, dict):
            return None
        # (0) The spec the render draws from: authored wins, else
        # the render-time derivation (Round 7, copy-only).
        working = scene
        spec = scene.get("shot_spec")
        if not (isinstance(spec, dict) and isinstance(spec.get("objects"), list)
                and len(spec["objects"]) > 0):
            try:
                working = populate_render_spec(scene)
            except Exception:
                working = scene
            if not isinstance(working, dict):
                working = scene
        spec_entries = _shot_spec_entries(working)

        # (1+2) Kept props from the SAME reconcile the builders use,
        # then depth-layered ordering + ground plane + occlusion.
        recipe = working.get("world_recipe")
        reasons: list[str] = []
        shell = "outdoor_open"
        if isinstance(recipe, dict) and recipe:
            try:
                rc, reasons = reconcile_recipe_with_description(
                    recipe, working, episode_scenes=episode_scenes)
            except Exception:
                return None
            kept = [fp for fp in (rc.get("focal_props") or []) if isinstance(fp, dict)]
            shell = str(rc.get("shell") or shell).lower()
        else:
            try:
                kept, reasons = focal_props_for_description(
                    working, episode_scenes=episode_scenes)
            except Exception:
                return None
            kept = [fp for fp in (kept or []) if isinstance(fp, dict)]
        shot_type = str(working.get("shot_type") or "medium").lower()
        try:
            hy = resolve_camera_horizon_y(shot_type, shell)
        except Exception:
            hy = 1460
        floor_y_norm = round(min(0.88, max(0.42, (hy - 78) / 1920.0)), 4)
        ground_plane = {"horizon_y_px": int(hy), "floor_y_norm": floor_y_norm,
                        "design_frame": [1080, 1920],
                        "note": "horizon from resolve_camera_horizon_y(shot_type, shell); "
                                "floor_y_norm mirrors _resolve_prop_slot_xy's fy formula"}

        # Suppression (render-time dedup) + primary carrier (Rounds
        # 8/9): a suppressed prop draws no prop ink; its subject is
        # the hero. The carrier inherits the prominence budget.
        try:
            suppressed = _r8a_suppressed_indices(working, kept)
        except Exception:
            suppressed = set()
        prim_spec = None
        prim_idx = None
        for obj in spec_entries:
            if isinstance(obj, dict) and obj.get("primary") is True:
                prim_spec = obj
                break
        carrier_idx = None
        carrier_for_primary = None
        if prim_spec is not None:
            for i, fp in enumerate(kept):
                if _shot_spec_flags_for_query(
                        working, str(fp.get("query") or ""))[0]:
                    prim_idx = i
                    break
            if prim_idx is not None and prim_idx in suppressed:
                try:
                    carrier_idx = _r8a_find_carrier(
                        kept, prim_idx, prim_spec, working, hy, suppressed)
                except Exception:
                    carrier_idx = None
                if carrier_idx is not None:
                    carrier_for_primary = str(
                        prim_spec.get("asset") or prim_spec.get("query") or "")

        # Measure every kept prop on its drawn bbox (Round 8
        # machinery), front-to-back for the occlusion budget.
        try:
            actor_box = _r8a_actor_core_box(working)
        except Exception:
            actor_box = None
        try:
            is_ots = _r9_scene_is_ots(working)
        except Exception:
            is_ots = False
        measured = []
        for idx, fp in enumerate(kept):
            try:
                query = str(fp.get("query") or "")
                slot = str(fp.get("slot") or "right_floor")
                try:
                    scale = float(fp.get("scale") or 1.15)
                except (TypeError, ValueError):
                    scale = 1.15
                scale = max(0.5, min(_PRIMARY_MAX_SCALE, scale))
                layer = _kept_prop_layer(fp, hy)
                depth = _kept_prop_depth(fp, hy)
                bbox = _r8a_measure_prop(query, slot, scale, fp, hy)
                bbox_source = "fragment"
                if bbox is None:
                    bbox = _r8a_slot_box(slot, scale, hy)
                    bbox_source = "slot_box"
                try:
                    _sx, _sy = _resolve_prop_slot_xy(slot, hy)
                    slot_xy = [round(float(_sx), 4), round(float(_sy), 4)]
                except Exception:
                    slot_xy = None
                full = (float(bbox[0]), float(bbox[1]), float(bbox[2]), float(bbox[3]))
                clipped = (max(0.0, full[0]), max(0.0, full[1]),
                           min(_COMPOSER_DESIGN_W, full[2]), min(_COMPOSER_DESIGN_H, full[3]))
                clipped = clipped if clipped[2] > clipped[0] and clipped[3] > clipped[1] else None
                source = _composer_resolve_source(query)
                measured.append({
                    "kept_index": idx, "query": query, "slot": slot,
                    "slot_xy": slot_xy,
                    "scale": round(scale, 2), "layer": layer,
                    "depth": round(float(depth), 3),
                    "depth_scale": depth_scale_for_layer(layer, depth),
                    "source": source, "bbox_source": bbox_source,
                    "full_bbox": [round(v, 1) for v in full],
                    "bbox": ([round(v, 1) for v in clipped] if clipped is not None else None),
                    "drawn": idx not in suppressed,
                    "suppressed_by_dedup": idx in suppressed,
                    "is_carrier": idx == carrier_idx,
                    "support_of": fp.get("support_of"),
                    "fp": fp,
                })
            except Exception:
                continue
        # Occlusion: a prop is covered only by props strictly in
        # front of it in depth order (layer rank, then depth) —
        # the same front-box rule _enforce_primary uses.
        for m in measured:
            hard = 0.0
            covered_by = None
            if m["bbox"] is not None:
                box = tuple(m["bbox"])
                for other in measured:
                    if other is m or other["bbox"] is None:
                        continue
                    if (_LAYER_RANK.get(other["layer"], 2), other["depth"]) <= \
                       (_LAYER_RANK.get(m["layer"], 2), m["depth"]):
                        continue
                    try:
                        frac = _r8a_cover_frac(box, tuple(other["bbox"]))
                    except Exception:
                        frac = 0.0
                    if frac > hard:
                        hard = frac
                        covered_by = other["query"]
            m["covered_fraction"] = round(float(hard), 4)
            m["covered_by"] = covered_by
            try:
                actor_cover = _r8a_cover_frac(tuple(m["bbox"]), actor_box) \
                    if (m["bbox"] is not None and actor_box) else 0.0
            except Exception:
                actor_cover = 0.0
            m["actor_cover"] = round(float(actor_cover), 4)
            try:
                disc = _r9_ots_disc_cover_frac(tuple(m["bbox"])) \
                    if (is_ots and m["bbox"] is not None) else 0.0
            except Exception:
                disc = 0.0
            m["ots_disc_cover"] = round(float(disc), 4)
            if m["bbox"] is not None:
                area = _r8a_area(tuple(m["bbox"]))
                m["area_px"] = round(float(area), 1)
                m["share"] = round(float(area) / _PRIMARY_DESIGN_AREA, 5)
            else:
                m["area_px"] = 0.0
                m["share"] = 0.0
            if not m["drawn"]:
                m["visible_share"] = 0.0
            else:
                m["visible_share"] = round(m["share"] * (1.0 - m["actor_cover"]), 5)

        # (5) Consume-all: match spec objects to kept props, then
        # account for every described object as placed or dropped.
        unmatched = set(range(len(measured)))
        spec_match = {}  # id(entry) -> (measured index, kind, score)
        for obj in spec_entries:
            asset = str(obj.get("asset") or obj.get("query") or obj.get("name") or "")
            if not asset:
                continue
            best_idx, best_score, best_kind = None, 0, ""
            for idx in sorted(unmatched):
                score, kind = _composer_match_score(asset, measured[idx]["fp"])
                if score > best_score:
                    best_idx, best_score, best_kind = idx, score, kind
            if best_idx is not None and best_score >= 50:
                unmatched.discard(best_idx)
                spec_match[id(obj)] = (best_idx, best_kind, best_score)
        placed = []
        placed_by_spec_id = {}
        for obj in spec_entries:
            asset = str(obj.get("asset") or obj.get("query") or obj.get("name") or "")
            if not asset:
                continue
            hit = spec_match.get(id(obj))
            if hit is None:
                continue
            m = measured[hit[0]]
            entry = _composer_placed_entry(m, working, asset=asset,
                                           spec_obj=obj, match_kind=hit[1])
            placed.append(entry)
            placed_by_spec_id[id(obj)] = entry
        for idx in sorted(unmatched):
            m = measured[idx]
            placed.append(_composer_placed_entry(m, working, asset=None,
                                                 spec_obj=None, match_kind=""))
        # Depth-layered draw order (far -> near), stable within a
        # layer by depth, then by kept order.
        order = sorted(range(len(placed)),
                       key=lambda i: (_LAYER_RANK.get(placed[i]["layer"], 2),
                                      placed[i]["depth"], placed[i]["kept_index"]))
        for draw_pos, i in enumerate(order):
            placed[i]["draw_order"] = draw_pos
        placed.sort(key=lambda e: e["draw_order"])

        dropped = []
        for obj in spec_entries:
            if id(obj) in placed_by_spec_id:
                continue
            asset = str(obj.get("asset") or obj.get("query") or obj.get("name") or "")
            if not asset:
                continue
            layer = str(obj.get("layer") or "").strip().lower()
            try:
                dscale = float(obj.get("scale") or 0.0)
            except (TypeError, ValueError):
                dscale = 0.0
            source = _composer_resolve_source(asset)
            reason = _composer_drop_reason(asset, source, reasons)
            dropped.append({
                "asset": asset, "layer": layer or None,
                "slot": obj.get("slot"), "scale": dscale,
                "depth": obj.get("depth"),
                "primary": bool(obj.get("primary") is True),
                "source": source, "reason": reason,
            })
        covered = []
        for m in measured:
            if not m["drawn"] or m["bbox"] is None:
                continue
            if m["covered_fraction"] > 0.0:
                covered.append({
                    "asset": _composer_display_asset(m, placed),
                    "query": m["query"], "fraction": m["covered_fraction"],
                    "covered_by": m["covered_by"], "bbox": m["bbox"],
                })
        cropped = []
        for m in measured:
            if not m["drawn"] or m["bbox"] is None:
                continue
            full_area = _r8a_area(tuple(m["full_bbox"]))
            clip_area = _r8a_area(tuple(m["bbox"]))
            if full_area > 0 and clip_area < full_area:
                cropped.append({
                    "asset": _composer_display_asset(m, placed),
                    "query": m["query"],
                    "remaining": round(float(clip_area) / float(full_area), 4),
                    "bbox": m["bbox"], "full_bbox": m["full_bbox"],
                })
        absent = []
        for m in measured:
            if m["drawn"] and m["bbox_source"] == "slot_box" \
                    and (m["source"] == "unresolved"
                         or str(m["source"]).startswith("painter_unreachable")):
                absent.append({
                    "asset": _composer_display_asset(m, placed),
                    "query": m["query"], "reason": f"no_measurable_fragment:{m['query']}",
                    "source": m["source"],
                })

        # Primary protection, measured on the frame (Round 8 bar).
        primary = None
        if prim_spec is not None:
            p_asset = str(prim_spec.get("asset") or prim_spec.get("query") or "")
            eff_entry = placed_by_spec_id.get(id(prim_spec))
            eff_visible = None
            eff_share = None
            eff_hard = None
            if eff_entry is not None and not eff_entry["drawn"]:
                # Budget transferred to the carrier (Round 8/9).
                for e in placed:
                    if e.get("is_carrier"):
                        eff_entry = e
                        break
            if eff_entry is not None:
                eff_visible = eff_entry["visible_share"]
                eff_share = eff_entry["share"]
                eff_hard = eff_entry["covered_fraction"]
            drawn_entries = [e for e in placed if e["drawn"] and e["bbox"] is not None]
            ranked = sorted(drawn_entries, key=lambda e: e["visible_share"], reverse=True)
            rank = None
            for pos, e in enumerate(ranked, start=1):
                if eff_entry is not None and e is eff_entry:
                    rank = pos
                    break
            passes = bool(
                eff_entry is not None and eff_entry["drawn"]
                and eff_share is not None and eff_share >= _PRIMARY_SHARE_FLOOR
                and eff_hard is not None and eff_hard <= _PRIMARY_OCCLUSION_BUDGET)
            primary = {
                "asset": p_asset,
                "placed": id(prim_spec) in placed_by_spec_id,
                "effective_asset": (eff_entry or {}).get("asset"),
                "carrier_for_primary": carrier_for_primary,
                "visible_share": eff_visible, "share": eff_share,
                "covered_fraction": eff_hard,
                "rank_by_visible_share": rank,
                "largest_on_frame": rank == 1,
                "share_floor": _PRIMARY_SHARE_FLOOR,
                "occlusion_budget": _PRIMARY_OCCLUSION_BUDGET,
                "passes": passes,
                "ots_disc_cover": (eff_entry or {}).get("ots_disc_cover"),
                "enforcement": _composer_primary_enforcement_note(p_asset, reasons),
            }

        # (3) ONE atmosphere pass, reused — never re-implemented.
        atmosphere = _composer_atmosphere(working, spec_entries)
        # (4) Raster plan from the raster module itself.
        try:
            from modules.svg_vector_engine import composer_draw_plan as _plan
            fx_tokens = []
            _spec = working.get("shot_spec")
            if isinstance(_spec, dict) and isinstance(_spec.get("fx"), list):
                fx_tokens = [str(t) for t in _spec.get("fx")]
            raster = _plan(working, fx_tokens=fx_tokens)
        except Exception:
            raster = {"layers": ["background", "midground", "foreground"],
                      "hero": {"source": "rig"},
                      "camera": {"crop": "single", "crop_fn": "_apply_shot_camera"},
                      "atmosphere": {"passes": 1}, "fx": []}
        per_layer = {layer: 0 for layer in _SCENE_OBJECT_LAYERS}
        for e in placed:
            if e["layer"] in per_layer:
                per_layer[e["layer"]] += 1
        record = {
            "composer": "rebuild-A2",
            "scene_number": working.get("scene_number"),
            "built_with_recipe": bool(isinstance(recipe, dict) and recipe),
            "design_frame": [1080, 1920],
            "resolve_order": ["registry", "library", "painter"],
            "hero_source": "rig",
            "ground_plane": ground_plane,
            "depth_scale": {"fn": "depth_scale_for_layer: scale = 0.7 + 0.6 * depth "
                                  "(explicit depth wins, else layer grade)",
                            "grades": dict(_DEPTH_SCALE_BY_LAYER)},
            "caps": {"per_layer": per_layer, "total": len(placed),
                     "layer_caps": dict(_SCENE_OBJECT_LAYER_CAPS),
                     "total_cap": _SCENE_OBJECT_TOTAL_CAP,
                     "over_cap": any(per_layer[l] > _SCENE_OBJECT_LAYER_CAPS[l]
                                     for l in per_layer)
                     or len(placed) > _SCENE_OBJECT_TOTAL_CAP},
            "atmosphere": atmosphere,
            "raster": raster,
            "primary": primary,
            "ots_disc": {
                "present": bool(is_ots),
                "cover_of_primary": (primary or {}).get("ots_disc_cover"),
                "carrier_repaint": "svg_vector_engine._r9_recipe_carrier_repaint / "
                                   "_bg_object_overlay carrier_out (Round 9, unchanged): "
                                   "carrier painted ABOVE the disc, BELOW the hero",
            },
            "reconcile_reasons": list(reasons),
            "placed": placed, "dropped": dropped,
            "covered": covered, "cropped": cropped, "absent": absent,
        }
        return record
    except Exception:
        return None


def _composer_placed_entry(m: dict, scene: dict, asset=None, spec_obj=None,
                           match_kind: str = "") -> dict:
    """One placed entry: the contract reader's ``asset`` name first."""
    try:
        is_primary = False
        if spec_obj is not None:
            is_primary = bool(spec_obj.get("primary") is True)
        elif asset is not None:
            is_primary = _shot_spec_flags_for_query(scene, asset)[0]
        slot_xy = None
        try:
            slot_xy = m.get("slot_xy")
        except Exception:
            slot_xy = None
        return {
            "asset": asset if asset else m["query"],
            "query": m["query"],
            "label": m["query"],
            "layer": m["layer"], "depth": m["depth"],
            "slot": m["slot"], "slot_xy": slot_xy,
            "scale": m["scale"], "depth_scale": m["depth_scale"],
            "scale_vs_depth_grade": (round(m["scale"] / m["depth_scale"], 3)
                                     if m["depth_scale"] else None),
            "source": m["source"], "bbox": m["bbox"],
            "bbox_source": m["bbox_source"],
            "area_px": m["area_px"], "share": m["share"],
            "visible_share": m["visible_share"],
            "covered_fraction": m["covered_fraction"],
            "covered_by": m["covered_by"],
            "actor_cover": m["actor_cover"],
            "ots_disc_cover": m["ots_disc_cover"],
            "primary": is_primary,
            "drawn": m["drawn"],
            "suppressed_by_dedup": m["suppressed_by_dedup"],
            "is_carrier": m["is_carrier"],
            "support_of": m.get("support_of"),
            "spec_match": match_kind or None,
            "spec_asset": asset,
            "kept_index": m["kept_index"],
            "draw_order": -1,
            "feet_y_px": (round(float(m["bbox"][3]), 1) if m["bbox"] is not None else None),
        }
    except Exception:
        return {"asset": asset or m.get("query", ""), "query": m.get("query", ""),
                "layer": m.get("layer", "midground"), "depth": m.get("depth", 0.6),
                "slot": m.get("slot", "right_floor"), "scale": m.get("scale", 1.15),
                "bbox": m.get("bbox"), "drawn": bool(m.get("drawn")),
                "primary": False, "kept_index": m.get("kept_index", 0),
                "draw_order": -1}


def _composer_display_asset(m: dict, placed: list) -> str:
    """The placed-entry asset name for one measured prop, or its query."""
    for e in placed:
        if e.get("kept_index") == m["kept_index"]:
            return str(e.get("asset") or m["query"])
    return str(m["query"])


def _composer_drop_reason(asset: str, source: str, reasons: list) -> str:
    """Named drop reason for one described object (never silent)."""
    try:
        a_norm = _focal_norm(asset)
        for r in reasons or []:
            rn = _focal_norm(str(r))
            if a_norm and a_norm in rn:
                rl = str(r).lower()
                if "cap" in rl:
                    return f"cap_exceeded:{asset}"
                if "gat" in rl:
                    return f"context_gated:{asset}"
                if "primary_not_drawn" in rl:
                    return f"primary_not_drawn:{asset}"
                if "unmapped" in rl or "undrawn" in rl:
                    return f"unmapped_category:{asset}"
                return f"reconcile_dropped:{asset}:{r}"
        if source.startswith("painter_unreachable"):
            return f"painter_unreachable:{asset}"
        if source == "unresolved":
            return f"unresolved_no_source:{asset}"
        return f"not_in_kept_list:{asset}"
    except Exception:
        return f"not_in_kept_list:{asset}"


def _composer_primary_enforcement_note(p_asset: str, reasons: list) -> str:
    """What reconcile's Round 8 enforcement already decided, if anything."""
    try:
        for r in reasons or []:
            s = str(r)
            if s.startswith(("primary_prominence_enforced:",
                             "primary_prominence_unmet:",
                             "primary_carrier_prominence_enforced:",
                             "primary_carrier_prominence_unmet:")):
                return s
            if s.startswith("primary_not_drawn:"):
                return s
            if s.startswith("primary_bbox_unmeasured:"):
                return s
    except Exception:
        pass
    return "no_enforcement_note"


def _composer_atmosphere(scene: dict, spec_entries: list) -> dict:
    """Single atmosphere pass, reused from palette_map (Round 8)."""
    try:
        from modules.palette_map import map_bg_description as _map_bg
        atm = _map_bg(str(scene.get("bg_description") or ""))
        palette = getattr(atm, "palette", None)
        light = getattr(atm, "light", None)
        colors = list(getattr(palette, "colors", []) or [])
        out = {
            "passes": 1, "source": "palette_map.map_bg_description (single pass; "
                                   "no separate SVG/PIL atmosphere passes)",
            "palette_mapped": bool(getattr(atm, "has_palette", False)),
            "palette_colors": colors,
            "light_mapped": bool(getattr(atm, "has_light", False)),
            "light": {
                "color": getattr(light, "color", None),
                "kind": getattr(light, "kind", None),
                "direction": getattr(light, "direction", None),
                "opacity": getattr(light, "opacity", None),
                "source": getattr(light, "source", None),
            },
        }
    except Exception:
        out = {"passes": 1, "source": "palette_map.map_bg_description",
               "palette_mapped": False, "palette_colors": [],
               "light_mapped": False, "light": {}}
    try:
        spec = scene.get("shot_spec")
        theme = spec.get("theme") if isinstance(spec, dict) else None
        if isinstance(theme, dict):
            out["spec_theme"] = {"family": theme.get("family"),
                                 "palette": theme.get("palette"),
                                 "light": theme.get("light")}
    except Exception:
        pass
    return out


# ── R4-D: per-shot focal repetition demotion ─────────────────────────────
# A storyboard recipe is often copied verbatim across every shot of an
# episode (rule 10 in the script prompt: same location = same recipe),
# so the SAME focal prop — same query, same slot, same scale — is
# drawn at full prominence in shots whose own text never names it
# (the F5 gear/clock template). Rule 3c rightly keeps a focal the
# recipe names, but the recipe alone cannot tell "this shot's object"
# from "background pattern repeated everywhere". The mechanism below
# is general (no topic names, no per-query patches): a repeated
# focal prop's prominence depends on THIS shot's own evidence.
#
# ONE mechanism, applied at the single reconcile point, after the
# kept list is built (so gating, the diagram, the per-layer cap and
# rule 3c are untouched): a kept focal prop is DEMOTED — its scale
# is multiplied by 0.6 (floored at 0.5), slot unchanged, prop kept
# and drawn — when ALL of these hold:
#   * it is the 2nd-or-later occurrence of the same (query, slot,
#     scale) signature in episode order (a combined prop also
#     registers its components, e.g. a "clock tower" at a slot
#     counts as a prior "clock" at that slot/scale);
#   * THIS shot does not name it in bg_description /
#     action_description / visual_action (or as the shot_intent
#     subject/hero, or as an explicit scene diagram object).
#     Narration / title are NEVER evidence: narration is dialogue
#     about concepts, not a description of the shot's place;
#   * it is not a celestial prop (sun / sunset sun / moon / stars /
#     planet): a repeated sky disc is the sky itself, and demoting
#     it would break the single-celestial role the sky painters key
#     on (focal_props_have_celestial).
# A first occurrence is always kept at full scale; an evidenced
# repeat is kept; a demotion is recorded in ``reasons`` (surfaced
# to review_reasons by the compile caller) — never silent, never a
# drop. Diagram-derived props (they carry width_px/height_px from
# the per-shot diagram) are per-shot explicit placements and are
# never demoted.
#
# Episode context reaches reconcile two ways, both explicit, never
# global state: (1) the ``episode_scenes`` parameter (a list of the
# episode's scene dicts, in order); (2) a scene-carried
# ``_focal_repetition`` list attached by scene_architect's
# episode-level ``think_and_architect_episode`` (the one function
# that sees every scene with its stored recipe before render).
# With neither, reconcile behaves exactly as before.

_FOCAL_REPETITION_KEY = "_focal_repetition"
_FOCAL_REPETITION_DEMOTE_FACTOR = 0.6
_FOCAL_REPETITION_MIN_SCALE = 0.5
# Celestial kinds (context_gate.classify_object) exempt from demotion.
_CELESTIAL_KINDS = frozenset({"celestial", "sun_disc", "night_sky"})
# Compound phrases that name a TOWER / mechanism, not a bare clock
# face: they must not evidence a bare "clock" focal (same guard the
# pool's clock-sprite evidence already uses for clock_hands).
_CLOCK_COMPOUND_PHRASES = (
    "clock tower", "clock towers", "clocktower", "clockwork", "tháp đồng hồ",
)


def _focal_norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(text or "").lower()).strip()


def _vocab_canonical_for_query(query: str) -> Optional[str]:
    """Canonical vocabulary key for a query, or None (open vocabulary)."""
    q = _focal_norm(query)
    if not q:
        return None
    for canonical, phrases in OBJECT_VOCABULARY:
        if q == _focal_norm(canonical):
            return canonical
        for ph in phrases:
            if q == _focal_norm(ph):
                return canonical
    return None


def _shot_spec_entries(scene: dict) -> list[dict]:
    """The scene's shot_spec objects[], or [] (never raises).

    shot_spec is the single machine-readable drawing truth (§1);
    this reader is tolerant: a missing / malformed spec simply
    yields no entries, so scenes without a spec behave exactly as
    before. Narration is never read here.
    """
    if not isinstance(scene, dict):
        return []
    spec = scene.get("shot_spec")
    if not isinstance(spec, dict):
        return []
    objs = spec.get("objects")
    if not isinstance(objs, list):
        return []
    return [o for o in objs if isinstance(o, dict)]


def _shot_spec_flags_for_query(scene: dict, query: str) -> tuple[bool, bool]:
    """(is_primary, is_continuity) for ``query`` from shot_spec objects[].

    Matches on the object's ``asset`` (or ``query``) by normalized
    name or shared canonical. ``continuity: true`` is read only when
    present — no producer writes it yet (COMPOSER_PLAN §3 step 2);
    absence is simply False, never inferred from prose.
    """
    q = _focal_norm(query)
    if not q:
        return False, False
    try:
        from modules.focal_registry import canonical_query as _cq
    except Exception:
        _cq = None
    qc = _cq(query) if _cq is not None else None
    for obj in _shot_spec_entries(scene):
        asset = str(obj.get("asset") or obj.get("query") or obj.get("name") or "")
        if not asset:
            continue
        if _focal_norm(asset) != q and not (qc and _cq is not None and _cq(asset) == qc):
            continue
        return bool(obj.get("primary") is True), bool(obj.get("continuity") is True)
    return False, False


def _shot_names_focal(scene: dict, query: str) -> bool:
    """True when THIS shot's own describing text names ``query``.

    Evidence fields only: bg_description, action_description,
    visual_action, plus the shot_intent subject/hero, an explicit
    scene diagram object, and the shot_spec objects[] (R6-A: a spec
    object naming the asset IS the shot naming it). Narration and
    title are never consulted.
    """
    if not isinstance(scene, dict):
        return False
    q = _focal_norm(query)
    if not q:
        return False
    intent = scene.get("shot_intent")
    if isinstance(intent, dict):
        for key in ("subject", "hero_prop"):
            if _focal_norm(intent.get(key) or "") == q:
                return True
    # An explicit per-shot diagram object naming the query is the
    # shot itself placing it.
    try:
        from modules.focal_registry import canonical_query as _cq
    except Exception:
        _cq = None
    qc = _cq(query) if _cq is not None else None
    for obj in (scene.get("scene_objects") or []):
        if not isinstance(obj, dict):
            continue
        oq = str(obj.get("query") or obj.get("name") or "")
        if _focal_norm(oq) == q:
            return True
        if qc and _cq is not None and _cq(oq) == qc:
            return True
    # R6-A: a shot_spec object naming the asset is the shot itself
    # placing it — without this, every §1b object would read as
    # unevidenced and be demoted on a repeated shot.
    for obj in _shot_spec_entries(scene):
        oq = str(obj.get("asset") or obj.get("query") or obj.get("name") or "")
        if _focal_norm(oq) == q:
            return True
        if qc and _cq is not None and _cq(oq) == qc:
            return True
    vocab_canon = _vocab_canonical_for_query(query)
    for field in ("bg_description", "action_description", "visual_action"):
        raw = str(scene.get(field) or "")
        if not raw:
            continue
        text = raw.lower()
        # A clock-tower / clockwork phrase names the tower or the
        # mechanism, not a bare clock face.
        if q == "clock":
            for phrase in _CLOCK_COMPOUND_PHRASES:
                text = text.replace(phrase, " ")
        if vocab_canon is not None and vocab_canon in match_described_objects(text):
            return True
        padded = f" {_focal_norm(text)} "
        if f" {q} " in padded or f" {q}s " in padded or f" {q}es " in padded:
            return True
    return False


def _is_celestial_focal(query: str) -> bool:
    """True for sun / sunset / moon / star / planet focal props."""
    try:
        from modules.focal_registry import canonical_query as _cq
    except Exception:
        _cq = None
    if _cq is not None and _cq(str(query or "")) in _CELESTIAL_DIAGRAM_CANONS:
        return True
    try:
        kinds = classify_object(str(query or ""))
    except Exception:
        return False
    return bool(kinds & _CELESTIAL_KINDS)


def _focal_signature(query: str, slot, scale) -> tuple:
    """Identity of one focal placement: canonical query + slot + scale."""
    try:
        from modules.focal_registry import canonical_query as _cq
        canon = _cq(str(query or "")) or ""
    except Exception:
        canon = ""
    if not canon:
        canon = _focal_norm(query).replace(" ", "_")
    try:
        sc = round(float(scale), 2)
    except (TypeError, ValueError):
        sc = 1.15
    return (canon, str(slot or "").strip(), sc)


def _repetition_keys_for_prop(query: str, slot, scale) -> set:
    """Signatures one stored prop registers: its own, plus its
    combined-prop components (a clock tower IS a clock at its slot)."""
    own = _focal_signature(query, slot, scale)
    keys = {own}
    try:
        from modules.focal_registry import canonical_query as _cq
        canon = _cq(str(query or "")) or ""
    except Exception:
        canon = ""
    for part in _COMBINED_PARTS.get(canon, ()):  # defined below; runtime lookup
        keys.add((part, own[1], own[2]))
    return keys


def _episode_repetition_plan(episode_scenes, current_scene, recipe) -> dict:
    """Demote entries for one scene, keyed by focal signature.

    Counts stored world_recipe focal props of EARLIER shots in
    episode order (gated-out props do not register: they never
    drew, so they are no visible repetition). Returns
    {signature: {"query","slot","scale","occurrence","demoted_scale"}}
    for 2nd-or-later, unevidenced, non-celestial occurrences.
    Primary / continuity candidates are included: reconcile is the
    enforcement point and refuses them there with a
    focal_repetition_exempt reason (R6-A).
    """
    if not isinstance(episode_scenes, (list, tuple)) or not episode_scenes:
        return {}
    if not isinstance(current_scene, dict):
        current_scene = {}
    cur_idx = None
    for i, s in enumerate(episode_scenes):
        if s is current_scene:
            cur_idx = i
            break
    if cur_idx is None:
        cur_id = current_scene.get("id")
        cur_num = current_scene.get("scene_number")
        for i, s in enumerate(episode_scenes):
            if not isinstance(s, dict):
                continue
            if cur_id is not None and s.get("id") == cur_id:
                cur_idx = i
                break
            if cur_num is not None and s.get("scene_number") == cur_num:
                cur_idx = i
                break
    if cur_idx is None:
        cur_idx = len(episode_scenes)
    prior_counts: dict = {}
    for s in episode_scenes[:cur_idx]:
        if not isinstance(s, dict):
            continue
        stored = s.get("world_recipe")
        if not isinstance(stored, dict):
            continue
        theme = str(s.get("world_theme") or "")
        for fp in (stored.get("focal_props") or []):
            if not isinstance(fp, dict):
                continue
            fq = str(fp.get("query") or "").strip()
            if not fq:
                continue
            try:
                ok, _why = object_allowed(s, fq, theme)
            except Exception:
                ok = True
            if not ok:
                continue
            for key in _repetition_keys_for_prop(fq, fp.get("slot"), fp.get("scale")):
                prior_counts[key] = prior_counts.get(key, 0) + 1
    plan: dict = {}
    cur_props = []
    if isinstance(recipe, dict):
        cur_props = recipe.get("focal_props") or []
    for fp in cur_props:
        if not isinstance(fp, dict):
            continue
        fq = str(fp.get("query") or "").strip()
        if not fq:
            continue
        sig = _focal_signature(fq, fp.get("slot"), fp.get("scale"))
        occurrence = prior_counts.get(sig, 0) + 1
        if occurrence < 2:
            continue
        if _is_celestial_focal(fq):
            continue
        if _shot_names_focal(current_scene, fq):
            continue
        # R6-A: primary / continuity candidates STAY in the plan:
        # reconcile (the enforcement point) refuses them with a
        # focal_repetition_exempt reason. Excluding them here
        # would make the exemption invisible in the reasons.
        try:
            old_scale = float(fp.get("scale") or 1.15)
        except (TypeError, ValueError):
            old_scale = 1.15
        demoted = max(_FOCAL_REPETITION_MIN_SCALE,
                      round(old_scale * _FOCAL_REPETITION_DEMOTE_FACTOR, 2))
        if demoted >= old_scale:
            continue
        plan[sig] = {"query": fq, "slot": str(fp.get("slot") or ""),
                     "scale": old_scale, "occurrence": occurrence,
                     "demoted_scale": demoted}
    return plan


def focal_repetition_entries(scene: dict, episode_scenes) -> list[dict]:
    """Demote entries for one scene (the scene-carried context form).

    Pure: reads the scene's stored world_recipe + the episode list,
    returns a JSON-serialisable list of
    {query, slot, scale, occurrence, demoted_scale}. Used by
    scene_architect to attach context at episode-build time, and by
    the pins. Empty when the scene has no demote candidate.
    """
    if not isinstance(scene, dict):
        return []
    recipe = scene.get("world_recipe")
    if not isinstance(recipe, dict):
        return []
    plan = _episode_repetition_plan(episode_scenes, scene, recipe)
    return [dict(entry) for entry in plan.values()]


def _resolve_repetition_plan(recipe, scene, episode_scenes) -> dict:
    """Plan for this reconcile call: explicit param wins, then the
    scene-carried ``_focal_repetition`` list, else no demotion."""
    if episode_scenes is not None:
        return _episode_repetition_plan(episode_scenes, scene, recipe)
    carried = scene.get(_FOCAL_REPETITION_KEY) if isinstance(scene, dict) else None
    if isinstance(carried, list) and carried:
        plan: dict = {}
        for entry in carried:
            if not isinstance(entry, dict):
                continue
            q = str(entry.get("query") or "").strip()
            if not q:
                continue
            try:
                old_scale = float(entry.get("scale") or 1.15)
                demoted = float(entry.get("demoted_scale") or old_scale)
                occurrence = int(entry.get("occurrence") or 2)
            except (TypeError, ValueError):
                continue
            if demoted >= old_scale or occurrence < 2:
                continue
            sig = _focal_signature(q, entry.get("slot"), old_scale)
            plan[sig] = {"query": q, "slot": str(entry.get("slot") or ""),
                         "scale": old_scale, "occurrence": occurrence,
                         "demoted_scale": demoted}
        return plan
    return {}


# ── R5-D: support-prop marking ────────────────────────────────────────────
# A focal prop that IS the stand for another focal — the pedestal under
# a crystal, the plinth under a statue — is not a competing focal: it
# is part of the other object's presentation. The round-4 solver
# treated every kept focal as a competitor, so the F2 pedestal
# (left_floor) counted against the crystal (right_floor) and the hero
# shrank. The fix is NOT to move, resize or drop the pedestal here:
# reconcile only MARKS it, additively, with ``support_of`` naming the
# supported focal prop's query as stored in the kept list. A
# downstream solver may read the mark (and ignore the mark when it
# is absent — old behaviour is unchanged); nothing in this module
# depends on any other stream's code.
#
# The relation is inferred from scene/recipe data only — never from
# narration, never from a topic or a hardcoded query:
#   * the candidate's query belongs to the generic support
#     vocabulary (pedestal / plinth / podium / dais / stand / base /
#     platform / mount / bracket / riser / socle, as a whole word or
#     as the canonical registry key of the phrase);
#   * a supported focal exists in the SAME kept list: not itself a
#     support prop, not celestial, in an adjacent slot (same slot
#     family — the two floor slots, the back slots — or within
#     0.35 of the candidate's slot centre) and at a scale the
#     candidate does not dwarf (candidate scale <= supported scale
#     x 1.15);
#   * the candidate is not itself the shot's subject/hero (a pedestal
#     the shot is ABOUT is the subject, not a support).
# Among several supported candidates the choice is INTENT-FREE:
# same slot family first, then the largest scale, then the nearest
# slot. Intent must not decide the choice: the offline recipe
# inference that stores the recipe (infer_story_staging ->
# infer_offline_world_recipe -> reconcile) runs BEFORE shot_intent
# exists on the scene (traced: intent None at marking time), while
# render-time reconciles run WITH intent — an intent-ranked choice
# would store one grouping (the nearer back-wall prop) and draw
# another (the floor hero). The subject/hero exclusion above still
# reads intent when present; it only ever unmarks, never chooses.
# Marking runs last, on the kept list only, so gating, the diagram,
# the per-layer cap, rule 3c, the demote and the celestial exemption are
# all untouched; a stale ``support_of`` from an earlier reconcile is
# recomputed, so re-reconciling stays a no-op.

_SUPPORT_QUERY_STEMS = frozenset({
    "pedestal", "plinth", "podium", "dais", "stand", "base",
    "platform", "mount", "bracket", "riser", "socle",
})
_SUPPORT_SCALE_TOLERANCE = 1.15
_SUPPORT_SLOT_MAX_DIST = 0.35
_SLOT_FAMILIES = {
    "left_floor": "floor", "right_floor": "floor",
    "center_back": "back", "back_wall_left": "back",
    "back_wall_right": "back",
    "ceiling_center": "top", "top_center": "top",
}


def _slot_family(slot) -> str:
    sl = str(slot or "").strip().lower()
    if sl.startswith("xy:"):
        return "xy"
    return _SLOT_FAMILIES.get(sl, sl)


def _is_support_query(query: str) -> bool:
    """True when a focal query names a support object (generic stems)."""
    raw = str(query or "")
    if "bệ" in raw.lower():
        return True
    q = _focal_norm(raw)
    if not q:
        return False
    try:
        from modules.focal_registry import canonical_query as _cq
        if _cq(raw) in _SUPPORT_QUERY_STEMS:
            return True
    except Exception:
        pass
    return any(tok in _SUPPORT_QUERY_STEMS for tok in q.split(" "))


def _intent_names_query(scene: dict, query: str) -> bool:
    """True when the shot_intent subject/hero IS ``query``.

    Intent only (subject / hero_prop, exact or canonical match).
    Narration and bg/action prose are never consulted here.
    """
    if not isinstance(scene, dict):
        return False
    intent = scene.get("shot_intent")
    if not isinstance(intent, dict):
        return False
    q = _focal_norm(query)
    if not q:
        return False
    try:
        from modules.focal_registry import canonical_query as _cq
        qc = _cq(str(query or "")) or ""
    except Exception:
        qc = ""
    for key in ("subject", "hero_prop"):
        raw = str(intent.get(key) or "")
        if _focal_norm(raw) == q:
            return True
        if qc:
            try:
                from modules.focal_registry import canonical_query as _cq2
                if _cq2(raw) == qc:
                    return True
            except Exception:
                pass
    return False


def _support_infos(kept: list) -> list[dict]:
    """Geometry summaries of kept props for support matching (pure).

    Shared by marking and by the demote-time preview so both read
    the SAME adjacency / dwarf conditions; only the marking step
    mutates props.
    """
    infos = []
    for idx, fp in enumerate(kept):
        if not isinstance(fp, dict):
            continue
        q = str(fp.get("query") or "").strip()
        try:
            sc = float(fp.get("scale") or 1.15)
        except (TypeError, ValueError):
            sc = 1.15
        slot = str(fp.get("slot") or "")
        try:
            x, y = _resolve_prop_slot_xy(slot, 1460)
        except Exception:
            x, y = 0.80, 0.72
        infos.append({"idx": idx, "query": q, "scale": sc, "slot": slot,
                      "x": x, "y": y, "family": _slot_family(slot)})
    return infos


def _best_support_target(info: dict, infos: list[dict]) -> Optional[dict]:
    """The kept focal ``info`` supports, or None (R5-D conditions).

    Same-slot-family first, then largest scale, then nearest slot;
    intent-free ranking (see the R5-D block above). The candidate
    must not dwarf the supported focal (scale <= supported x 1.15).
    """
    best = None
    best_key = None
    for other in infos:
        if other is info or not other["query"]:
            continue
        if _is_support_query(other["query"]):
            continue
        if _is_celestial_focal(other["query"]):
            continue
        if _focal_norm(other["query"]) == _focal_norm(info["query"]):
            continue
        if info["scale"] > other["scale"] * _SUPPORT_SCALE_TOLERANCE:
            continue
        dist = ((info["x"] - other["x"]) ** 2
                + (info["y"] - other["y"]) ** 2) ** 0.5
        adjacent = ((info["family"] == other["family"]
                     and info["family"] != "xy")
                    or dist <= _SUPPORT_SLOT_MAX_DIST)
        if not adjacent:
            continue
        # Intent-free ranking (see the R5-D block): same slot
        # family, then largest scale, then nearest slot. Intent
        # is absent when the stored recipe is inferred, so it
        # must not be able to flip the stored grouping.
        key = (0 if info["family"] == other["family"] else 1,
               -other["scale"], dist, other["idx"])
        if best_key is None or key < best_key:
            best_key = key
            best = other
    return best


def _preview_support_targets(kept: list, scene: dict) -> dict:
    """Support relations as marking WOULD compute them, without mutating.

    Returns {kept index: supported focal query}. Used by the demote
    step (which runs before marking) so a support prop can inherit
    its supported focal's evidence / primary / continuity status.
    A stale ``support_of`` stored on a prop is never read: the
    relation is recomputed from the current kept list every time.
    """
    infos = _support_infos(kept)
    targets = {}
    for info in infos:
        if not info["query"] or not _is_support_query(info["query"]):
            continue
        if _intent_names_query(scene, info["query"]):
            continue
        if _is_celestial_focal(info["query"]):
            continue
        best = _best_support_target(info, infos)
        if best is not None:
            targets[info["idx"]] = best["query"]
    return targets


def _mark_support_props(kept: list, scene: dict) -> None:
    """Add ``support_of`` to kept support props, in place, additively.

    ``kept`` holds reconcile-owned prop dicts; only the ``support_of``
    key is added (or recomputed away). No scale, slot, position or
    membership change; no reason is recorded.
    """
    if not kept:
        return
    for fp in kept:
        if isinstance(fp, dict):
            fp.pop("support_of", None)
    infos = _support_infos(kept)
    for info in infos:
        if not info["query"] or not _is_support_query(info["query"]):
            continue
        if _intent_names_query(scene, info["query"]):
            continue
        if _is_celestial_focal(info["query"]):
            continue
        best = _best_support_target(info, infos)
        if best is not None:
            kept[info["idx"]]["support_of"] = best["query"]


# ── R8-A: frame-measured primary prominence ─────────────────────────────
# Round 7 proved the derived shot_spec reaches the draw path, but the
# DRAWN primary still fails: the spec's scale/slot never reach the
# focal props reconcile builds (bg prose defaults to scale 1.15 at a
# slot-preference position), so a primary can be a 1%-of-frame ink
# fragment sitting directly behind the hero's body column (F2 S08
# stone tower: 1.1% share, actor-core cover 1.0) while its spec
# claims scale 1.33. Spec fields are not prominence. This pass
# therefore measures the primary's DRAWN ink bbox — the fragment
# resolved exactly as the painters resolve it, at the candidate
# slot/scale — and iterates re-scale / re-position until the drawn
# share clears the floor and solid-occluder cover clears the budget.
# It runs inside reconcile (the single choke point shared by the
# recipe compile path and the no-recipe overlay path), changes only
# the primary prop's slot/scale (never membership, so the R6-A caps
# are untouched), and records every outcome in the returned reasons
# instead of failing silently. Deterministic and idempotent: the
# current geometry is always the first candidate, so a geometry that
# already passes is kept untouched on re-reconcile.
#
# Thresholds (no numeric prominence pin existed in the repo; both
# numbers are borrowed from mechanisms already in the codebase):
#   * SHARE_FLOOR 0.03: ~250x250px of ink at 1080x1920 (~1/6 of
#     frame width). Below ~1-2% an object reads as detail, never
#     as the shot's main idea (F2 S08 tower 1.1%, F4 S09 nest
#     0.7% at baseline).
#   * OCCLUSION_BUDGET 0.50 (SOLID occluders only): the overlay
#     retry solver's own budget — a focal is moved only when hard
#     cover >= 0.50, so >0.50 covered is "covered" by the
#     codebase's own definition. The hero is a thin line figure
#     inside a wide core box (687x989px, 33% of the frame, in the
#     F2 S08 wide shot): treating its bbox as solid would make
#     the bar unsatisfiable for ANY centred primary, including
#     the golden exceptions. Actor-core cover is therefore
#     reported and MINIMISED (it discounts the ranking score),
#     never a hard veto — exactly how the existing solver treats
#     it (actor cover breaks ties, solid cover vetoes).
#   * MAX_SCALE 2.6: the draw clamp both painters already apply
#     (compile + overlay clamp scale to [0.5, 2.6]); growing past
#     it would be silently clamped anyway, so it is the ceiling.
_PRIMARY_SHARE_FLOOR = 0.03
_PRIMARY_OCCLUSION_BUDGET = 0.50
_PRIMARY_MAX_SCALE = 2.6
_PRIMARY_DESIGN_AREA = 1080.0 * 1920.0
_SKYISH_QUERY_WORDS = ("cloud", "bird", "seagull", "sun", "moon",
                       "star", "kite", "airplane")
_SLOT_PREFS_BY_LAYER = {
    "foreground": ("left_floor", "right_floor", "center_back",
                   "back_wall_left", "back_wall_right"),
    "midground": ("center_back", "left_floor", "right_floor",
                  "back_wall_left", "back_wall_right"),
    "background": ("back_wall_left", "back_wall_right", "center_back",
                   "left_floor", "right_floor"),
    "sky": ("ceiling_center", "top_center", "center_back"),
}


def _r8a_area(b) -> float:
    return max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])


def _r8a_cover_frac(inner, outer) -> float:
    """Fraction of ``inner``'s area covered by ``outer`` (bbox cover)."""
    ox = max(0.0, min(inner[2], outer[2]) - max(inner[0], outer[0]))
    oy = max(0.0, min(inner[3], outer[3]) - max(inner[1], outer[1]))
    area = _r8a_area(inner)
    return (ox * oy / area) if area > 0 else 0.0


def _r9_ots_disc_cover_frac(bbox) -> float:
    """Fraction of a design bbox covered by the OTS shoulder disc.

    Round 9 measurement (c): the ``hard_occlusion`` term in
    ``_enforce_primary_frame_prominence`` models only solid focal
    occluders drawn IN FRONT of the primary, so a carrier sitting
    under the fixed OTS shoulder disc (circle 150,1500 r=430 +
    shoulder path, painted after focals, before the hero) could
    "pass" the bar while being fully hidden on the rendered
    frame — the Round 8 clamp fix was byte-identical on video
    for exactly this reason. The single source of the disc
    geometry is ``modules.svg_vector_engine._ots_disc_cover_frac``
    (Round 9 Stream A, which owns the disc's paint order); this
    helper lazy-imports it so no import cycle forms. The fallback
    below is the same geometry (same constants, same 13x13 grid)
    for trees that predate Stream A; it must stay identical to
    the svg_vector_engine implementation. Never raises: on a bad
    bbox the answer is 0.0 (no disc). The value is a RECORD
    only — it never changes the pass/fail bar; the remedy for a
    disc-covered carrier is Stream A's re-paint, recorded
    separately in the SVG.
    """
    try:
        from modules.svg_vector_engine import (
            _ots_disc_cover_frac as _cover)
        return float(_cover(bbox))
    except Exception:
        pass
    try:
        _x0, _y0, _x1, _y1 = (float(v) for v in bbox)
        if _x1 <= _x0 or _y1 <= _y0:
            return 0.0
        _poly = ((-80.0, 1920.0), (60.0, 1620.0),
                 (420.0, 1700.0), (540.0, 1920.0))

        def _in_disc(_x, _y):
            if (_x - 150.0) ** 2 + (_y - 1500.0) ** 2 <= 430.0 ** 2:
                return True
            _inside = False
            _j = len(_poly) - 1
            for _i in range(len(_poly)):
                _xi, _yi = _poly[_i]
                _xj, _yj = _poly[_j]
                if ((_yi > _y) != (_yj > _y)) and (
                        _x < (_xj - _xi) * (_y - _yi) / (_yj - _yi) + _xi):
                    _inside = not _inside
                _j = _i
            return _inside

        _hits = _tot = 0
        for _i in range(13):
            for _j in range(13):
                _x = _x0 + (_i + 0.5) / 13 * (_x1 - _x0)
                _y = _y0 + (_j + 0.5) / 13 * (_y1 - _y0)
                _tot += 1
                if _in_disc(_x, _y):
                    _hits += 1
        return _hits / _tot if _tot else 0.0
    except Exception:
        return 0.0


def _r9_scene_is_ots(scene: dict) -> bool:
    """True exactly when the SVG builders draw the OTS disc.

    The disc is painted iff ``shot_intent.framing == "ots"`` in
    both overlay builders (``_build_shot_intent_svg`` and
    ``_build_recipe_hero_overlay``); this test mirrors that
    condition verbatim, so the disc-cover record appears exactly
    on the shots whose rendered frame actually contains the disc
    — no false positives on other framings, no misses on OTS.
    """
    if not isinstance(scene, dict):
        return False
    _intent = scene.get("shot_intent")
    if not isinstance(_intent, dict):
        return False
    return str(_intent.get("framing") or "").strip().lower() == "ots"


def _r8a_fragment_bbox(fragment: str):
    """Transform-aware drawn bbox of one focal fragment string.

    Self-contained (stdlib ET + affine composition): the fragment
    is a <g transform="translate rotate scale translate(...)">
    wrapper around 200x200 local shapes, possibly with a nested
    <svg viewBox> (vendored library assets). Shapes are measured
    by control points only (paths), the same approximation the
    joint solver uses. Returns None when the fragment cannot be
    parsed or carries no shapes. Never raises.
    """
    import xml.etree.ElementTree as _ET

    try:
        root = _ET.fromstring(
            '<svg xmlns="http://www.w3.org/2000/svg">' + str(fragment or "") + "</svg>")
    except Exception:
        return None
    try:
        def _mul(a, b):
            return (a[0] * b[0] + a[1] * b[2],
                    a[0] * b[1] + a[1] * b[3],
                    a[2] * b[0] + a[3] * b[2],
                    a[2] * b[1] + a[3] * b[3],
                    a[0] * b[4] + a[1] * b[5] + a[4],
                    a[2] * b[4] + a[3] * b[5] + a[5])

        def _parse_transform(s):
            m = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
            for name, args in re.findall(
                    r"(translate|scale|rotate|matrix)\s*\(([^)]*)\)", s or ""):
                v = [float(x) for x in re.split(r"[,\s]+", args.strip()) if x]
                if not v:
                    continue
                if name == "translate":
                    t = (1, 0, 0, 1, v[0], v[1] if len(v) > 1 else 0.0)
                elif name == "scale":
                    t = (v[0], 0, 0, v[1] if len(v) > 1 else v[0], 0, 0)
                elif name == "rotate":
                    a = math.radians(v[0])
                    c, sn = math.cos(a), math.sin(a)
                    if len(v) >= 3:
                        cx, cy = v[1], v[2]
                        t = _mul((1, 0, 0, 1, cx, cy),
                                 _mul((c, -sn, sn, c, 0, 0), (1, 0, 0, 1, -cx, -cy)))
                    else:
                        t = (c, -sn, sn, c, 0, 0)
                else:
                    if len(v) < 6:
                        continue
                    t = tuple(v[:6])
                m = _mul(m, t)
            return m

        def _viewbox_map(el):
            if el.tag.rsplit("}", 1)[-1] != "svg":
                return (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
            vb = el.get("viewBox") or el.get("viewbox")
            if not vb:
                return (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
            nums = [float(v) for v in re.split(r"[,\s]+", vb.strip()) if v]
            if len(nums) != 4 or nums[2] <= 0 or nums[3] <= 0:
                return (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
            minx, miny, vw, vh = nums
            try:
                x = float(el.get("x", 0) or 0)
                y = float(el.get("y", 0) or 0)
            except (TypeError, ValueError):
                x, y = 0.0, 0.0
            w, h = el.get("width"), el.get("height")
            if w is None or h is None:
                return (1.0, 0.0, 0.0, 1.0, x - minx, y - miny)
            try:
                w, h = float(w), float(h)
            except (TypeError, ValueError):
                return (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
            par = str(el.get("preserveAspectRatio") or "xMidYMid meet").strip()
            if par.split()[-1] == "none":
                sx, sy = w / vw, h / vh
                return (sx, 0, 0, sy, x - minx * sx, y - miny * sy)
            s = min(w / vw, h / vh)
            return (s, 0, 0, s, x + (w - vw * s) / 2.0 - minx * s,
                    y + (h - vh * s) / 2.0 - miny * s)

        def _shape_points(el):
            tag = el.tag.rsplit("}", 1)[-1]
            try:
                if tag == "rect":
                    x, y = float(el.get("x", 0)), float(el.get("y", 0))
                    w, h = float(el.get("width", 0)), float(el.get("height", 0))
                    return [(x, y), (x + w, y + h)]
                if tag == "circle":
                    cx, cy, r = (float(el.get("cx", 0)), float(el.get("cy", 0)),
                                 float(el.get("r", 0)))
                    return [(cx - r, cy - r), (cx + r, cy + r)]
                if tag == "ellipse":
                    cx, cy = float(el.get("cx", 0)), float(el.get("cy", 0))
                    rx, ry = float(el.get("rx", 0)), float(el.get("ry", 0))
                    return [(cx - rx, cy - ry), (cx + rx, cy + ry)]
                if tag in ("polygon", "polyline"):
                    nums = [float(v) for v in re.split(
                        r"[,\s]+", (el.get("points") or "").strip()) if v]
                    return [(nums[i], nums[i + 1]) for i in range(0, len(nums) - 1, 2)]
                if tag == "line":
                    return [(float(el.get("x1", 0)), float(el.get("y1", 0))),
                            (float(el.get("x2", 0)), float(el.get("y2", 0)))]
                if tag == "path":
                    nums = [float(v) for v in re.findall(
                        r"-?\d*\.?\d+(?:e-?\d+)?", el.get("d") or "")]
                    return [(nums[i], nums[i + 1]) for i in range(0, len(nums) - 1, 2)]
            except (TypeError, ValueError):
                return []
            return []

        pts = []

        def _walk(el, mat):
            m2 = _mul(mat, _parse_transform(el.get("transform") or ""))
            m2 = _mul(m2, _viewbox_map(el))
            for p in _shape_points(el):
                pts.append((m2[0] * p[0] + m2[1] * p[1] + m2[4],
                            m2[2] * p[0] + m2[3] * p[1] + m2[5]))
            for child in el:
                _walk(child, m2)

        _walk(root, (1.0, 0.0, 0.0, 1.0, 0.0, 0.0))
        if not pts:
            return None
        return (min(p[0] for p in pts), min(p[1] for p in pts),
                max(p[0] for p in pts), max(p[1] for p in pts))
    except Exception:
        return None


def _r8a_measure_prop(query: str, slot: str, scale: float, fp: dict,
                      hy: int):
    """Drawn bbox of one prop at (slot, scale), or None if unmeasured.

    Resolves the fragment through the same single resolve order the
    painters use (scene_architect.resolve_scene_object_fragment),
    with the prop's own flip / painter parameters / explicit box.
    Lazy import: scene_architect imports no sibling at top level,
    so no cycle can form. Never raises.
    """
    try:
        from modules.scene_architect import resolve_scene_object_fragment as _resolve
        px, py = _resolve_prop_slot_xy(slot, hy)
        sc = max(0.5, min(_PRIMARY_MAX_SCALE, float(scale or 1.15)))
        kwargs = {"flip_x": bool((fp or {}).get("flip_x", False))}
        pp = (fp or {}).get("painter_params")
        if isinstance(pp, dict):
            kwargs["painter_params"] = pp
        w, h = (fp or {}).get("width_px"), (fp or {}).get("height_px")
        if w is not None and h is not None:
            try:
                kwargs["width_px"] = float(w)
                kwargs["height_px"] = float(h)
            except (TypeError, ValueError):
                pass
        frag, _src = _resolve(str(query), px, py, size_px=210.0 * sc, **kwargs)
        if not frag:
            return None
        return _r8a_fragment_bbox(frag)
    except Exception:
        return None


def _r8a_slot_box(slot: str, scale: float, hy: int):
    """Fallback box: the 210*scale slot box the joint solver uses
    when no fragment bbox could be measured."""
    px, py = _resolve_prop_slot_xy(slot, hy)
    half = 105.0 * max(0.5, min(_PRIMARY_MAX_SCALE, float(scale or 1.15)))
    return (px * 1080.0 - half, py * 1920.0 - half,
            px * 1080.0 + half, py * 1920.0 + half)


def _r8a_actor_core_box(scene: dict):
    """Hero actor CORE box in design coords, or None.

    The same design_actor_anchor + actor_box_from_xy(core=True)
    pair the SVG-side retry solver uses. Lazy import: cartoon_engine
    imports no sibling at top level (shot_contract only), and by
    call time both modules are loaded. Never raises.
    """
    try:
        from modules.cartoon_engine import actor_box_from_xy as _ab, \
            design_actor_anchor as _anchor
        ax, ay, ss = _anchor(scene, float(scene.get("stickman_x", 0.5)),
                             float(scene.get("stickman_y", 0.67)))
        return _ab(ax * 1080.0, ay * 1920.0, ss,
                   str(scene.get("stickman_anim") or ""), core=True)
    except Exception:
        return None


# ── R8-INT: carrier transfer for a hero-drawn primary ───────────────────
# A primary whose focal prop the render-time dedup suppresses (the
# shot-intent hero draws the same subject on top of it — e.g. a
# hero-drawn egg) receives prominence enforcement that changes no
# pixel: the enforced prop is never drawn. The prominence budget
# must then go to the primary's support carrier — the kept prop
# that holds / carries the hero-drawn object (a nest under an egg,
# a pedestal under a jewel) — while the spec primary itself is
# left untouched (the shot IS about the hero-drawn object; only
# the DRAWN budget moves). The carrier is recognised by KIND and
# RELATION, never by asset name:
#   * an R5-D support mark (``support_of`` naming the primary), or
#   * a support-kind query (the existing _SUPPORT_QUERY_STEMS), or
#   * a container/carrier-kind query (below: generic nouns for
#     things that hold another object — a nest, a basket, a bowl,
#     a cradle, a crate, a tray, a holder).
# Structural guards (in-front layer, slot adjacency, scale guard)
# and the dedup-suppression test are shared with the existing
# support geometry, so decorative foreground props (coral, rock)
# are never promoted: they are neither supports nor containers.
_CARRIER_QUERY_STEMS = frozenset({
    "nest", "basket", "bowl", "cradle", "crate", "tray", "holder",
})
_CARRIER_SLOT_MAX_DIST = 0.35


def _is_carrier_query(query: str) -> bool:
    """True when a focal query names a container/carrier object."""
    raw = str(query or "")
    q = _focal_norm(raw)
    if not q:
        return False
    try:
        from modules.focal_registry import canonical_query as _cq
        if _cq(raw) in _CARRIER_QUERY_STEMS:
            return True
    except Exception:
        pass
    return any(tok in _CARRIER_QUERY_STEMS for tok in q.split(" "))


def _r8a_suppressed_indices(scene: dict, kept: list) -> set:
    """Indices of kept props the render-time dedup suppresses.

    The same dedup decision the draw path applies
    (svg_vector_engine._dedup_decision / _focal_suppressed, from
    the scene's shot_intent alone). Lazy import: svg_vector_engine
    only lazy-imports this module, so no cycle can form at call
    time. Any failure degrades to "nothing suppressed" — the
    pre-R8-INT behaviour — never to a crash.
    """
    try:
        from modules.svg_vector_engine import (
            _dedup_decision as _decision_fn,
            _focal_suppressed as _suppressed_fn,
            _resolve_overlay_fx as _fx_fn,
        )
        intent = scene.get("shot_intent") if isinstance(scene.get("shot_intent"), dict) else {}
        try:
            fx_tokens = _fx_fn(scene, intent)
        except Exception:
            fx_tokens = list(intent.get("fx") or [])
        decision = _decision_fn(str(intent.get("hero_prop") or ""),
                                str(intent.get("subject") or ""), fx_tokens)
        if not decision:
            return set()
        return {i for i, fp in enumerate(kept)
                if isinstance(fp, dict) and _suppressed_fn(fp, decision)}
    except Exception:
        return set()


def _r8a_spec_entry_for_query(scene: dict, query: str):
    """The shot_spec object naming ``query``, or None."""
    q = _focal_norm(query)
    if not q:
        return None
    try:
        from modules.focal_registry import canonical_query as _cq
        qc = _cq(query)
    except Exception:
        _cq = None
        qc = None
    for obj in _shot_spec_entries(scene):
        if not isinstance(obj, dict):
            continue
        asset = str(obj.get("asset") or obj.get("query") or obj.get("name") or "")
        if _focal_norm(asset) == q:
            return obj
        if qc and _cq is not None:
            try:
                if _cq(asset) == qc:
                    return obj
            except Exception:
                pass
    return None


def _r8a_spec_slot_xy(entry, fallback_slot: str, hy: int):
    """Normalised centre of a spec object's slot, or its kept slot."""
    if isinstance(entry, dict):
        raw = entry.get("slot")
        if isinstance(raw, dict):
            try:
                return float(raw["x"]), float(raw["y"])
            except (TypeError, ValueError, KeyError):
                pass
        elif isinstance(raw, str) and raw.strip():
            try:
                return _resolve_prop_slot_xy(raw.strip(), hy)
            except Exception:
                pass
    return _resolve_prop_slot_xy(fallback_slot, hy)


def _r8a_find_carrier(kept: list, prim_idx: int, prim_obj: dict,
                      scene: dict, hy: int, suppressed: set):
    """Index of the hero-drawn primary's support carrier, or None.

    Candidates must be unsuppressed, in a layer IN FRONT of the
    primary, slot-adjacent to it (same slot family, or spec-slot
    centres within _CARRIER_SLOT_MAX_DIST), no larger than the
    primary's spec scale x1.15, and recognised as a support /
    container by kind or by an R5-D ``support_of`` mark naming the
    primary. Ranking mirrors _best_support_target: same slot
    family first, then largest scale, then nearest spec slot.
    """
    try:
        prim_fp = kept[prim_idx]
        prim_query = str(prim_fp.get("query") or "").strip()
        prim_layer = _kept_prop_layer(prim_fp, hy)
        prim_rank = _LAYER_RANK.get(prim_layer, 2)
        prim_fam = _slot_family(str(prim_fp.get("slot") or ""))
        prim_xy = _r8a_spec_slot_xy(prim_obj, str(prim_fp.get("slot") or "right_floor"), hy)
        try:
            prim_spec_scale = float(prim_obj.get("scale") or 0.0)
        except (TypeError, ValueError):
            prim_spec_scale = 0.0
        best = None
        best_key = None
        for j, fp in enumerate(kept):
            if j == prim_idx or not isinstance(fp, dict):
                continue
            if j in suppressed:
                continue
            q = str(fp.get("query") or "").strip()
            if not q:
                continue
            if _LAYER_RANK.get(_kept_prop_layer(fp, hy), 2) <= prim_rank:
                continue
            entry = _r8a_spec_entry_for_query(scene, q)
            try:
                cand_scale = float((entry or {}).get("scale") or fp.get("scale") or 1.15)
            except (TypeError, ValueError):
                cand_scale = 1.15
            if prim_spec_scale and cand_scale > prim_spec_scale * _SUPPORT_SCALE_TOLERANCE:
                continue
            fam = _slot_family(str(fp.get("slot") or ""))
            xy = _r8a_spec_slot_xy(entry, str(fp.get("slot") or "right_floor"), hy)
            dist = ((xy[0] - prim_xy[0]) ** 2 + (xy[1] - prim_xy[1]) ** 2) ** 0.5
            if not (fam == prim_fam or dist <= _CARRIER_SLOT_MAX_DIST):
                continue
            is_marked = _focal_norm(str(fp.get("support_of") or "")) == _focal_norm(prim_query) \
                and bool(prim_query)
            if not (is_marked or _is_support_query(q) or _is_carrier_query(q)):
                continue
            try:
                k_scale = float(fp.get("scale") or 1.15)
            except (TypeError, ValueError):
                k_scale = 1.15
            key = (0 if fam == prim_fam else 1, -k_scale, dist, j)
            if best_key is None or key < best_key:
                best_key = key
                best = j
        return best
    except Exception:
        return None


def _enforce_primary_frame_prominence(kept: list, scene: dict,
                                      reasons: list, shell: str, hy: int) -> None:
    """Re-scale / re-position the drawn primary until its DRAWN bbox
    clears the R8-A bar (see the section header). Mutates only the
    primary prop's slot/scale in ``kept``; appends one audit reason
    when geometry changed, when the bar stays unmet, when the
    primary is not a kept prop at all, or when its bbox could not
    be measured. Never raises; on any measurement failure the
    props are left exactly as they were.

    R8-INT carrier transfer: when the spec primary is dedup-
    suppressed (the hero fragment draws the same subject, so
    enforcing the primary prop changes zero pixels), the
    prominence budget transfers to the primary's support carrier
    (``_r8a_find_carrier``: unsuppressed, strictly in front of the
    primary, slot-family/distance + support/carrier-kind guards),
    slot-locked to the carrier's own spec/current slot — only its
    scale may grow. The spec primary is untouched; the reason
    string names the carrier and the primary it serves.
    """
    try:
        if not kept or not isinstance(scene, dict):
            return
        prim_obj = None
        for obj in _shot_spec_entries(scene):
            if isinstance(obj, dict) and obj.get("primary") is True:
                prim_obj = obj
                break
        if prim_obj is None:
            return
        prim_asset = str(prim_obj.get("asset") or prim_obj.get("query")
                         or prim_obj.get("name") or "").strip()
        if not prim_asset:
            return
        prim_idx = None
        for i, fp in enumerate(kept):
            if not isinstance(fp, dict):
                continue
            if _shot_spec_flags_for_query(scene, str(fp.get("query") or ""))[0]:
                prim_idx = i
                break
        if prim_idx is None:
            reasons.append(f"primary_not_drawn:{prim_asset}")
            return
        # R8-INT carrier transfer: when the primary's focal prop is
        # dedup-suppressed (the hero draws the same subject), the
        # prominence budget moves to the primary's support carrier
        # instead of enforcing a prop that is never drawn. The spec
        # primary is untouched; only the enforced target changes,
        # and the reason records both names. Without a carrier the
        # original primary enforcement runs unchanged.
        target_idx = prim_idx
        target_obj = prim_obj
        target_asset = prim_asset
        for_primary = None
        try:
            _suppressed = _r8a_suppressed_indices(scene, kept)
            if prim_idx in _suppressed:
                _carrier = _r8a_find_carrier(kept, prim_idx, prim_obj, scene, hy, _suppressed)
                if _carrier is not None:
                    _entry = _r8a_spec_entry_for_query(
                        scene, str(kept[_carrier].get("query") or ""))
                    if _entry is not None:
                        target_idx = _carrier
                        target_obj = _entry
                        target_asset = str(_entry.get("asset") or _entry.get("query")
                                           or kept[_carrier].get("query") or "").strip()
                        for_primary = prim_asset
        except Exception:
            target_idx = prim_idx
            target_obj = prim_obj
            target_asset = prim_asset
            for_primary = None
        fp = kept[target_idx]
        query = str(fp.get("query") or "").strip()
        cur_slot = str(fp.get("slot") or "right_floor")
        try:
            cur_scale = float(fp.get("scale") or 1.15)
        except (TypeError, ValueError):
            cur_scale = 1.15
        cur_scale = max(0.5, min(_PRIMARY_MAX_SCALE, cur_scale))
        has_box = fp.get("width_px") is not None and fp.get("height_px") is not None

        # Candidate slots: the spec's own placement first (the
        # derived geometry R7-A produced — adopting it IS the
        # consumption fix), then the current slot, then the
        # layer's free-slot preference order. An explicit diagram
        # position (xy:) is never moved to a named slot: only
        # its scale varies.
        spec_slot = None
        raw_slot = target_obj.get("slot")
        if isinstance(raw_slot, dict):
            try:
                spec_slot = "xy:%s:%s" % (float(raw_slot["x"]), float(raw_slot["y"]))
            except (TypeError, ValueError, KeyError):
                spec_slot = None
        elif isinstance(raw_slot, str) and raw_slot.strip():
            spec_slot = raw_slot.strip()
        prim_layer = str(target_obj.get("layer") or "").strip().lower()
        if prim_layer not in _SLOT_PREFS_BY_LAYER:
            prim_layer = _kept_prop_layer(fp, hy)
        slots: list[str] = []
        for cand in [spec_slot, cur_slot] + list(_SLOT_PREFS_BY_LAYER[prim_layer]):
            if not cand or cand in slots:
                continue
            if cur_slot.strip().lower().startswith("xy:") and cand != cur_slot \
                    and cand != spec_slot:
                continue
            if cand.strip().lower() in ("ceiling_center", "top_center") \
                    and shell in ("outdoor_open", "elevated_deck") \
                    and not any(w in query.lower() for w in _SKYISH_QUERY_WORDS):
                continue
            slots.append(cand)
            if len(slots) >= 5:
                break
        if not slots:
            slots = [cur_slot]
        # R8-INT: a carrier's position is relational — it must stay
        # where the scene placed it relative to its primary (the
        # spec slot, or reconcile's current slot). Only its scale
        # may grow to readability; the R8-A wandering search over
        # free slots would move the carrier away from the
        # hero-drawn object it holds (e.g. a nest to the opposite
        # floor corner), which reads as a separate object, not a
        # carrier. The primary path keeps the full search.
        if for_primary:
            _anchored = []
            for _cand in [spec_slot, cur_slot]:
                if _cand and _cand not in _anchored:
                    _anchored.append(_cand)
            if _anchored:
                slots = _anchored

        # Candidate scales: current, the spec scale (adoption,
        # never a shrink), 1.25x steps (the R7-A boost step) to
        # the 2.6 draw clamp.
        scales: list[float] = []
        try:
            spec_scale = float(target_obj.get("scale") or 0.0)
        except (TypeError, ValueError):
            spec_scale = 0.0
        s = cur_scale
        while True:
            scales.append(round(s, 2))
            if s >= _PRIMARY_MAX_SCALE:
                break
            s = min(_PRIMARY_MAX_SCALE, s * 1.25)
        if spec_scale > cur_scale:
            scales.append(round(max(0.5, min(_PRIMARY_MAX_SCALE, spec_scale)), 2))
        scales = sorted(set(scales))

        # Solid-occluder boxes (other kept props drawn IN FRONT of
        # the primary in depth order), measured once at their
        # current geometry; slot-box fallback when unmeasured.
        prim_rank = _LAYER_RANK.get(_kept_prop_layer(fp, hy), 2)
        try:
            prim_depth = _kept_prop_depth(fp, hy)
        except Exception:
            prim_depth = 0.6
        front_boxes: list = []
        for j, other in enumerate(kept):
            if j == target_idx or not isinstance(other, dict):
                continue
            o_layer = _kept_prop_layer(other, hy)
            try:
                o_depth = _kept_prop_depth(other, hy)
            except Exception:
                o_depth = 0.6
            if (_LAYER_RANK.get(o_layer, 2), o_depth) <= (prim_rank, prim_depth):
                continue
            try:
                o_scale = float(other.get("scale") or 1.15)
            except (TypeError, ValueError):
                o_scale = 1.15
            ob = _r8a_measure_prop(str(other.get("query") or ""),
                                   str(other.get("slot") or "right_floor"),
                                   o_scale, other, hy)
            front_boxes.append(ob if ob is not None
                               else _r8a_slot_box(str(other.get("slot") or "right_floor"),
                                                  o_scale, hy))
        actor_box = _r8a_actor_core_box(scene)
        # Round 9 (c): whether this shot's rendered frame contains
        # the OTS shoulder disc — computed once, from the same
        # condition the SVG builders paint the disc under.
        _is_ots = _r9_scene_is_ots(scene)

        def _measure(slot: str, scale: float):
            trial = dict(fp)
            if has_box:
                try:
                    factor = scale / cur_scale if cur_scale else 1.0
                    trial["width_px"] = float(fp["width_px"]) * factor
                    trial["height_px"] = float(fp["height_px"]) * factor
                except (TypeError, ValueError, KeyError):
                    pass
            bbox = _r8a_measure_prop(query, slot, scale, trial, hy)
            if bbox is None:
                return None
            # Only ink inside the 1080x1920 design frame is ever
            # visible: clip before measuring share/cover, or a
            # fragment hanging off the frame would "pass" on
            # invisible area.
            bbox = (max(0.0, bbox[0]), max(0.0, bbox[1]),
                    min(1080.0, bbox[2]), min(1920.0, bbox[3]))
            if bbox[2] <= bbox[0] or bbox[3] <= bbox[1]:
                return None
            share = _r8a_area(bbox) / _PRIMARY_DESIGN_AREA
            hard = max((_r8a_cover_frac(bbox, ob) for ob in front_boxes),
                       default=0.0)
            actor = _r8a_cover_frac(bbox, actor_box) if actor_box else 0.0
            # Round 9 (c): disc cover is measured on the trial bbox
            # but never feeds the bar — the bar (share/hard) is
            # unchanged; the record below models the disc honestly
            # so a "passing" carrier that the disc hides is visible
            # in the audit trail instead of silently passing.
            ots_disc = _r9_ots_disc_cover_frac(bbox) if _is_ots else 0.0
            return {"slot": slot, "scale": scale, "bbox": bbox, "share": share,
                    "hard": hard, "actor": actor, "ots_disc": ots_disc,
                    "visible": share * (1.0 - actor),
                    "passes": bool(share >= _PRIMARY_SHARE_FLOOR
                                   and hard <= _PRIMARY_OCCLUSION_BUDGET)}

        evaluated = []
        for slot in slots:
            for scale in scales:
                m = _measure(slot, scale)
                if m is not None:
                    m["changed"] = (slot != cur_slot
                                    or abs(scale - cur_scale) > 0.005)
                    evaluated.append(m)
        if not evaluated:
            reasons.append(f"primary_bbox_unmeasured:{target_asset}"
                           + (f":for_primary={for_primary}" if for_primary else ""))
            return
        first = next((m for m in evaluated
                      if m["slot"] == slots[0] and abs(m["scale"] - cur_scale) <= 0.005),
                     evaluated[0])
        passing = [m for m in evaluated if m["passes"]]
        if passing:
            best = max(passing, key=lambda m: (m["visible"], -abs(m["scale"] - cur_scale)))
            # A move must beat the spec/current placement by a
            # real margin (0.5pp of visible share), not noise.
            if best is not first and best["visible"] - first["visible"] < 0.005 \
                    and first["passes"]:
                best = first
        else:
            best = max(evaluated, key=lambda m: (m["visible"], -abs(m["scale"] - cur_scale)))
        if best["changed"]:
            fp["slot"] = best["slot"]
            fp["scale"] = round(best["scale"], 2)
            if has_box:
                try:
                    factor = best["scale"] / cur_scale if cur_scale else 1.0
                    fp["width_px"] = round(float(fp["width_px"]) * factor, 1)
                    fp["height_px"] = round(float(fp["height_px"]) * factor, 1)
                except (TypeError, ValueError, KeyError):
                    pass
            _reason_kind = ("primary_carrier_prominence_enforced"
                            if for_primary else "primary_prominence_enforced")
            _suffix = f":for_primary={for_primary}" if for_primary else ""
            _disc = (f":ots_disc_cover={best['ots_disc']:.2f}"
                     if _is_ots else "")
            reasons.append(
                f"{_reason_kind}:{query}:"
                f"{cur_slot}@{cur_scale:g}->{best['slot']}@{best['scale']:g}:"
                f"share={best['share']:.3f}:hard_occlusion={best['hard']:.2f}:"
                f"actor_cover={best['actor']:.2f}{_disc}{_suffix}")
        elif not best["passes"]:
            _reason_kind = ("primary_carrier_prominence_unmet"
                            if for_primary else "primary_prominence_unmet")
            _suffix = f":for_primary={for_primary}" if for_primary else ""
            _disc = (f":ots_disc_cover={best['ots_disc']:.2f}"
                     if _is_ots else "")
            reasons.append(
                f"{_reason_kind}:{query}:"
                f"share={best['share']:.3f}:hard_occlusion={best['hard']:.2f}:"
                f"actor_cover={best['actor']:.2f}{_disc}{_suffix}")
    except Exception:
        return


# ── DRAWPATh-A: shot_spec objects drive kept construction ─────────────────
# Before this change the composer record and both draw paths consumed
# the SAME reconcile kept list, but that list was built only from the
# scene diagram + bg_description prose: a shot_spec object was merely
# MATCHED against it for the record, never built into it, so an
# authored object the prose never named (or named differently) drew
# nothing. This helper is the ONE merge point: it runs inside
# reconcile_recipe_with_description, after the diagram + prose
# loops and before repetition demotion / support marking / cap
# enforcement / primary prominence, so every consumer of reconcile
# (the recipe compiler, the no-recipe overlay via
# focal_props_for_description, the composer record, the plan-view
# compiler, the depth solver) sees the SAME kept list — never a
# second, re-derived one. It reads ONLY shot_spec objects[] (the
# render-time copy's spec: authored wins, else the render derivation
# populate_render_spec already placed upstream — no derivation is
# run here, and narration / title / prose are never read to infer
# objects). Spec objects are NOT context-gated and NOT cap-counted:
# they are explicit per-shot placements, like diagram props; the
# context gate vets inferred props only. Render-time dedup is
# untouched: a merged prop that duplicates the hero is still
# suppressed at draw time (_focal_suppressed /
# _r8a_suppressed_indices) and still recorded as suppressed. The
# _plan_no_props / _plan_no_gfx flags clear animated_assets /
# scene_props / dynamic_prop only; they never touch shot_spec or
# this merge. Never raises: on any unexpected failure `kept` and
# `reasons` are restored to their pre-merge state (the pre-merge
# behaviour) instead of crashing the render.


def _spec_painter_fallback_fragment(query: str, x_norm: float, y_norm: float,
                                  size_px: float = 220.0, flip_x: bool = False,
                                  painter_params=None, width_px=None,
                                  height_px=None) -> tuple[str, str]:
    """Last-resort painter fragment for a spec-driven prop, or ("", "").

    Follow-up (stream E probe): the single resolver cannot reach 14
    painter canonicals whose fragment lives in object_painters but
    not in _FRAGMENTS (``painter_unreachable``), and two of them —
    ``clouds`` and ``smoke`` — have no canonical at all
    (``canonical_query`` returns ""), so no canonical-keyed resolve
    branch can ever reach them. This fallback is the in-scope
    alternative to an alias in focal_registry._QUERY_ALIASES (a
    forbidden file): when the normalised query is EXACTLY a painter
    key (``_focal_norm`` with spaces as underscores — no substring,
    no fuzzy match, no other query can be claimed), the painter
    itself draws it, wrapped with focal_registry._wrap exactly as
    resolve_focal_fragment wraps a registry painter entry.

    Callers MUST invoke it only for spec-driven props (``from_shot_spec``)
    and only AFTER the single resolver (registry -> library ->
    painter) and, in the compile path, before the Iconify fallback —
    so the order registry -> library -> painter is preserved and
    no-spec scenes are untouched. Never raises.
    """
    try:
        key = _focal_norm(query).replace(" ", "_")
        if not key:
            return "", ""
        from modules.object_painters import PAINTER_CANONICALS, paint_object
        if key not in PAINTER_CANONICALS:
            return "", ""
        inner = paint_object(key, painter_params)
        if not inner:
            return "", ""
        from modules.focal_registry import _wrap as _focal_wrap
        cx = max(0.0, min(1.0, float(x_norm))) * 1080.0
        cy = max(0.0, min(1.0, float(y_norm))) * 1920.0
        frag = _focal_wrap(key, inner, cx, cy, float(size_px), 0.0,
                           flip_x, width_px=width_px, height_px=height_px)
        return (frag, f"painter:{key}") if frag else ("", "")
    except Exception:
        return "", ""


def _spec_slot_text(obj: dict, layer: str, used_slots: set) -> str:
    """Slot text for one spec object: dict {x,y} -> xy:, else named.

    A missing / malformed slot takes the first free slot in the
    layer's preference order (the same free-slot rule the prose
    loop uses), so two spec objects never stack on one slot by
    default. Never raises.
    """
    raw = obj.get("slot") if isinstance(obj, dict) else None
    if isinstance(raw, dict):
        try:
            return "xy:%.3f:%.3f" % (float(raw["x"]), float(raw["y"]))
        except (TypeError, ValueError, KeyError):
            pass
    if isinstance(raw, str) and raw.strip():
        return raw.strip()
    for cand in _SLOT_PREFS_BY_LAYER.get(layer, _SLOT_PREFS_BY_LAYER["midground"]):
        if cand not in used_slots:
            return cand
    return _SLOT_PREFS_BY_LAYER.get(layer, _SLOT_PREFS_BY_LAYER["midground"])[0]


def _merge_shot_spec_objects(kept: list, scene: dict, reasons: list) -> None:
    """Merge shot_spec objects[] into `kept`, in place (never raises).

    See _merge_shot_spec_objects_impl for the merge itself. On any
    unexpected failure the kept list and reasons are restored to
    their pre-merge state, so a malformed spec can never crash a
    render or leave a half-merged list behind.
    """
    try:
        _snapshot = [dict(fp) if isinstance(fp, dict) else fp for fp in kept]
        _reasons_len = len(reasons)
    except Exception:
        return
    try:
        _merge_shot_spec_objects_impl(kept, scene, reasons)
    except Exception:
        try:
            kept[:] = _snapshot
            del reasons[_reasons_len:]
        except Exception:
            pass


def _merge_shot_spec_objects_impl(kept: list, scene: dict, reasons: list) -> None:
    """Merge shot_spec objects[] into `kept`, in place.

    Dedup against props already kept (a kept prop naming the same
    object is UPGRADED to the spec's slot / scale / layer / depth
    and marked, never drawn twice); a spec object nothing kept
    names is appended with the spec's slot (dict {x,y} -> xy:
    centre, named slot as-is), scale clamped to
    0.5.._PRIMARY_MAX_SCALE, layer/depth from the spec (depth grade
    when the spec gives no scale/depth). Identity is the
    normalised asset name, or the shared canonical when the
    names differ — EXCEPT that two different painter keys are
    always two distinct objects (``debris``/``rubble``,
    ``speed_lines``/``speed_streaks`` share a painter family but
    are distinct spec placements, never one dedup victim). A spec
    component covered by a kept combined whole is skipped with a
    reason; a spec whole replaces kept components with a reason.
    Only an effect-phrase asset with no canonical AND no painter
    key is dropped as undrawable (``smoke`` is a painter object,
    not an effect phrase, and is kept).
    """
    try:
        entries = _shot_spec_entries(scene)
    except Exception:
        return
    if not entries:
        return
    try:
        from modules.focal_registry import canonical_query as _cq
    except Exception:
        _cq = None  # type: ignore
    try:
        from modules.object_painters import PAINTER_CANONICALS as _pc
    except Exception:
        _pc = frozenset()

    def _canon(query: str) -> str:
        if _cq is None:
            return ""
        try:
            return str(_cq(str(query or "")) or "")
        except Exception:
            return ""

    def _painter_key(query: str):
        _nk = _focal_norm(query).replace(" ", "_")
        return _nk if _nk and _nk in _pc else None

    def _kept_match_index(norm_key: str, canon: str, painter_key):
        for _i, _fp in enumerate(kept):
            if not isinstance(_fp, dict):
                continue
            _fq = str(_fp.get("query") or "").strip()
            if not _fq:
                continue
            if _focal_norm(_fq).replace(" ", "_") == norm_key:
                return _i
            if canon and _canon(_fq) == canon:
                _fpk = _painter_key(_fq)
                if painter_key is not None and _fpk is not None \
                        and _fpk != painter_key:
                    continue
                return _i
        return None

    used_slots = {str(_fp.get("slot") or "") for _fp in kept
                  if isinstance(_fp, dict)}
    seen_spec: set[tuple] = set()
    for obj in entries:
        if not isinstance(obj, dict):
            continue
        asset = str(obj.get("asset") or obj.get("query")
                    or obj.get("name") or "").strip()
        if not asset:
            continue
        norm_key = _focal_norm(asset).replace(" ", "_")
        if not norm_key:
            continue
        canon = _canon(asset)
        if not canon and _painter_key(asset) is None \
                and any(w in _EFFECT_WORDS for w in asset.lower().split()):
            reasons.append(f"spec_object_undrawable:{asset}:effect_not_object")
            continue
        raw_layer = str(obj.get("layer") or "").strip().lower()
        # Slot first when the layer is missing/invalid: the layer
        # is then derived from the slot, as for kept props.
        _slot_probe = obj.get("slot")
        if raw_layer in _SCENE_OBJECT_LAYERS:
            layer = raw_layer
        elif isinstance(_slot_probe, (str, dict)):
            _probe_text = _spec_slot_text(obj, "midground", set())
            layer = _prop_layer_for_slot(_probe_text)
        else:
            layer = "midground"
        slot = _spec_slot_text(obj, layer, used_slots)
        used_slots.add(slot)
        if (norm_key, slot) in seen_spec:
            continue
        seen_spec.add((norm_key, slot))
        try:
            scale = float(obj.get("scale"))
        except (TypeError, ValueError):
            scale = 0.0
        if scale <= 0:
            try:
                scale = depth_scale_for_layer(
                    layer, obj.get("depth"))
            except Exception:
                scale = 1.15
        scale = max(0.5, min(_PRIMARY_MAX_SCALE, scale))
        try:
            depth = float(obj.get("depth"))
        except (TypeError, ValueError):
            depth = _LAYER_DEPTH[layer]
        # A spec component covered by a kept combined whole adds
        # nothing (the whole already draws it).
        if canon:
            _covered = False
            for _fp in kept:
                if not isinstance(_fp, dict):
                    continue
                _whole = _canon(str(_fp.get("query") or ""))
                if _whole and _whole in _COMBINED_PARTS \
                        and canon in _COMBINED_PARTS[_whole]:
                    _covered = True
                    break
            if _covered:
                reasons.append(f"spec_object_covered:{asset}")
                continue
        # A spec whole replaces kept components (their slot is
        # superseded by the spec's own slot).
        if canon and canon in _COMBINED_PARTS:
            _victims = [fp for fp in kept
                        if isinstance(fp, dict)
                        and _canon(str(fp.get("query") or "")) in _COMBINED_PARTS[canon]]
            if _victims:
                reasons.append(
                    "spec_object_merged:" + ",".join(
                        str(v.get("query")) for v in _victims) + f"->{asset}")
                kept[:] = [fp for fp in kept if fp not in _victims]
        _match_idx = _kept_match_index(norm_key, canon, _painter_key(asset))
        existing_fp = kept[_match_idx] if _match_idx is not None else None
        if existing_fp is not None:
            try:
                _changed = (
                    str(existing_fp.get("slot") or "") != slot
                    or float(existing_fp.get("scale") or 0) != scale
                    or str(existing_fp.get("layer") or "").strip().lower() != layer
                    or float(existing_fp.get("depth") or 0) != depth)
            except (TypeError, ValueError):
                _changed = True
            if _changed:
                reasons.append(f"spec_object_positioned:{asset}")
            existing_fp["slot"] = slot
            existing_fp["scale"] = scale
            existing_fp["layer"] = layer
            existing_fp["depth"] = depth
            existing_fp["from_shot_spec"] = True
            continue
        new_fp = {"query": asset, "slot": slot, "scale": scale,
                  "layer": layer, "depth": depth,
                  "from_shot_spec": True}
        kept.append(new_fp)


def reconcile_recipe_with_description(recipe, scene: Optional[dict] = None, episode_scenes=None) -> tuple[dict, list[str]]:
    """Add bg_description objects missing from a recipe; gate the rest.

    Returns (recipe_copy, reasons). ``reasons`` names every described
    object that was NOT drawn and why (context-gated, or the per-layer
    cap) — the caller surfaces them instead of drawing silently.
    Existing focal props that the context gate rejects are dropped
    with a reason too. Pure: neither the recipe nor the scene is
    mutated, and reconciling an already-reconciled recipe is a no-op.

    ``episode_scenes`` (optional, default None) is the episode's scene
    dicts in order: when given, a focal prop that repeats the same
    (query, slot, scale) as an earlier shot and is not named by THIS
    shot's bg/action text is demoted (scale x0.6, kept and recorded
    as ``focal_repetition_demoted:<query>:...:occurrence=<n>``) — see
    the R4-D block above. With no episode context, behaviour is
    exactly as before. Support props are additionally marked
    additively (``support_of`` naming the supported kept focal's
    query; see the R5-D block) without any scale/slot change.
    R6-A: the kept cap is per layer (FG/MG/BG/sky <= 4, total <= 10
    counted props); diagram-explicit and marked-support props are
    exempt; primary / continuity shot_spec objects are never
    demoted, and a support prop inherits its focal's exemption.
    """
    if not isinstance(recipe, dict):
        return {}, []
    scene = scene if isinstance(scene, dict) else {}
    rc = dict(recipe)
    # The recipe being compiled IS this shot's place when the caller
    # did not attach it to the scene (bare compile calls): its shell /
    # floor / horizon are location evidence for the gate.
    gate_scene = scene
    if not isinstance(scene.get("world_recipe"), dict):
        gate_scene = dict(scene)
        gate_scene["world_recipe"] = rc
    theme = str(scene.get("world_theme") or "")
    reasons: list[str] = []

    # Fix-6 Stream B: repair stray geometry (shell/sky/horizon/floor
    # contradicting the theme family + bg_description) BEFORE gating
    # focal props, so the gate sees the repaired place, not the leak.
    _repair_recipe_geometry(rc, scene, theme, reasons)

    # Stream B (until-clean): the scene diagram OUTRANKS the
    # recipe's existing focal props. Inferred recipes carry preset
    # filler props (e.g. shield/chest) that bg_description never
    # names; filling the per-layer cap with those first let explicit,
    # per-shot diagram objects be dropped as scene_object_cap. So
    # the gated existing props are collected first, the diagram
    # loop below builds `kept` from the diagram, and the remaining
    # existing props only fill slots the diagram left free.
    existing: list[dict] = []
    for fp in (rc.get("focal_props") or []):
        if not isinstance(fp, dict):
            continue
        q = str(fp.get("query") or "").strip()
        if not q:
            continue
        from modules.focal_registry import canonical_query as _cq
        if fp.get("from_shot_spec"):
            # DRAWPATh-A: a spec placement merged by an earlier
            # reconcile (re-reconcile path, e.g. infer -> compile)
            # keeps its authored geometry: it is not an inferred
            # prop, so the context gate must not re-vet it.
            existing.append(dict(fp))
            continue
        if not _cq(q) and any(w in _EFFECT_WORDS for w in q.lower().split()):
            # An effect phrase ("rings spreading") is not a drawable
            # object: drop it with a reason instead of letting it
            # become an indeterminate placeholder downstream.
            reasons.append(f"focal_undrawable:{q}:effect_not_object")
            continue
        ok, reason = object_allowed(gate_scene, q, theme)
        if ok:
            existing.append(dict(fp))
        else:
            reasons.append(f"focal_gated:{q}:{reason}")

    kept: list[dict] = []

    # Stream B (until-clean): the scene diagram is consumed FIRST,
    # before bg-prose extraction, on every path (explicit recipe,
    # offline inference, null-recipe synthetic). An explicit
    # diagram position/scale beats a recipe prop's guessed slot: a
    # prop naming the same object is UPGRADED to the diagram
    # geometry (recorded, and only when the geometry actually
    # changes, so re-reconciling stays a no-op). Diagram objects
    # are exempt from the prose non-focal exclusion (a diagram sun
    # / cliff is explicit evidence, not a painter's sky/ground
    # word), but they still pass the shared context gate, the
    # combined-part rule and the per-layer cap, each with a
    # scene_object_* reason. Runs even with no bg_description: the
    # diagram is the fallback when the prose is thin or absent.
    from modules.focal_registry import canonical_query as _cq_diag
    _diagram, _diagram_reasons = normalize_scene_objects(scene.get("scene_objects"), scene)
    reasons.extend(_diagram_reasons)
    _covered_diag: set[str] = set()
    for _mod in (rc.get("arch_modules") or []):
        _covered_diag |= _ARCH_COVERAGE.get(str(_mod), set())
    _covered_diag |= _HORIZON_COVERAGE.get(str(rc.get("horizon") or ""), set())
    _kept_by_canon: dict[str, dict] = {}
    _existing_by_canon: dict[str, dict] = {}
    for _fp in existing:
        _c = _cq_diag(str(_fp.get("query") or ""))
        if _c and _c not in _existing_by_canon:
            _existing_by_canon[_c] = _fp
    # _replaced_canons: one existing prop per canon was replaced
    # by a diagram entry (only its FIRST placement is skipped —
    # repeated same-canon props are distinct placements and stay).
    # _victim_canons: canons of parts subsumed by a diagram whole
    # (ALL their placements are skipped).
    _replaced_canons: set[str] = set()
    _victim_canons: set[str] = set()
    _merged_recorded: set[str] = set()
    for _obj in sorted(_diagram, key=lambda o: _LAYER_RANK[o["layer"]]):
        _canon = _obj["canonical"]
        if _canon in _kept_by_canon:
            continue
        # An existing prop naming the same object: the diagram
        # entry below IS its geometry (recorded only when the
        # geometry actually changes, so re-reconciling stays a
        # no-op). This short-circuits the covered/gate/cap checks
        # exactly as the old kept-first order did: the existing
        # prop already passed the gate, and it occupies no new
        # slot.
        _existing_fp = _existing_by_canon.get(_canon)
        if _existing_fp is not None:
            _changed = (
                str(_existing_fp.get("slot") or "") != _obj["slot"]
                or float(_existing_fp.get("scale") or 0) != _obj["scale"]
                or _existing_fp.get("painter_params") != _obj["painter_params"])
            if _changed:
                reasons.append(f"scene_object_positioned:{_obj['query']}")
            _replaced_canons.add(_canon)
            _new_fp = {"query": _obj["query"], "slot": _obj["slot"], "scale": _obj["scale"],
                       "painter_params": _obj["painter_params"],
                       "width_px": _obj["width_px"], "height_px": _obj["height_px"],
                       "layer": _obj["layer"], "depth": _LAYER_DEPTH[_obj["layer"]]}
            kept.append(_new_fp)
            _kept_by_canon[_canon] = _new_fp
            continue
        if _canon in _covered_diag:
            reasons.append(f"scene_object_covered:{_obj['query']}")
            continue
        # A diagram part covered by an existing WHOLE prop
        # ("clock" when the recipe already stands a "clock tower")
        # adds nothing — same as the old kept-first order.
        if any(_canon in _COMBINED_PARTS.get(_ec, ()) for _ec in _existing_by_canon
               if _ec not in _replaced_canons and _ec not in _victim_canons):
            reasons.append(f"scene_object_covered:{_obj['query']}")
            continue
        if any(_cb in _COMBINED_PARTS and _canon in _COMBINED_PARTS[_cb]
               for _cb in _kept_by_canon):
            reasons.append(f"scene_object_covered:{_obj['query']}")
            continue
        ok, reason = object_allowed(gate_scene, _obj["query"], theme)
        if not ok:
            reasons.append(f"scene_object_gated:{_obj['query']}:{reason}")
            continue
        _merge_victims = []
        if _canon in _COMBINED_PARTS:
            _merge_victims = [fp for fp in existing
                              if _cq_diag(str(fp.get("query") or "")) in _COMBINED_PARTS[_canon]]
        # R6-A: NO kept-cap check here. Diagram objects are explicit
        # per-shot placements: normalize_scene_objects already
        # bounded them with the per-layer ceiling, and diagram
        # props (width_px/height_px) are exempt from the kept-cap
        # count, so a rich diagram is never eaten by the cap that
        # bounds template/prose additions below.
        _slot = _obj["slot"]
        if _merge_victims:
            _first = _merge_victims[0]
            _slot = str(_first.get("slot") or _slot)
            for _v in _merge_victims:
                _victim_canons.add(_cq_diag(str(_v.get("query") or "")))
            _merged_recorded.add(_canon)
            reasons.append(
                "scene_object_merged:" + ",".join(str(v.get("query")) for v in _merge_victims)
                + f"->{_obj['query']}")
        _new_fp = {"query": _obj["query"], "slot": _slot, "scale": _obj["scale"],
                   "painter_params": _obj["painter_params"],
                   "width_px": _obj["width_px"], "height_px": _obj["height_px"],
                   "layer": _obj["layer"], "depth": _LAYER_DEPTH[_obj["layer"]]}
        kept.append(_new_fp)
        _kept_by_canon[_canon] = _new_fp

    # Remaining existing props fill only the slots the diagram left
    # free, in their original order. A part subsumed by a diagram
    # whole is skipped (merge already recorded); the FIRST placement
    # of a diagram-replaced object is skipped silently (its geometry
    # is the diagram's, recorded above when it changed) — further
    # same-canon placements stay, as before.
    _skipped_one: set[str] = set()
    for _fp in existing:
        _c = _cq_diag(str(_fp.get("query") or ""))
        if _c in _victim_canons:
            continue
        if _c in _replaced_canons and _c not in _skipped_one:
            _skipped_one.add(_c)
            continue
        if _c and any(_cb in _COMBINED_PARTS and _c in _COMBINED_PARTS[_cb]
                      for _cb in _kept_by_canon):
            if _c not in _merged_recorded:
                _whole = next(_cb for _cb in _kept_by_canon
                              if _cb in _COMBINED_PARTS and _c in _COMBINED_PARTS[_cb])
                reasons.append(f"scene_object_merged:{_fp.get('query')}->{_whole}")
                _merged_recorded.add(_c)
            continue
        # R6-A: per-layer cap (was a silent total-4 skip). A drop
        # is now recorded like every other cap drop; support-
        # vocabulary props are provisionally exempt (the post-
        # marking pass drops them only if they end up unmarked).
        _fq = str(_fp.get("query") or "").strip()
        if (not _is_support_query(_fq)
                and _cap_would_exceed(kept, _kept_prop_layer(_fp))):
            reasons.append(f"scene_object_cap:{_fq}")
            continue
        kept.append(_fp)
        if _c:
            _kept_by_canon[_c] = _fp

    bg = str(scene.get("bg_description") or "")
    if bg:
        covered: set[str] = set()
        for mod in (rc.get("arch_modules") or []):
            covered |= _ARCH_COVERAGE.get(str(mod), set())
        covered |= _HORIZON_COVERAGE.get(str(rc.get("horizon") or ""), set())
        from modules.focal_registry import canonical_query
        existing: set[str] = set()
        for fp in kept:
            cq = canonical_query(str(fp.get("query") or ""))
            existing.add(cq or str(fp.get("query") or "").strip().lower().replace(" ", "_"))
        # Fix-6 Stream B: slots are a shared resource — a new prop
        # must take the first FREE slot in its layer's preference
        # order, or two background objects stack exactly on top of
        # each other (a city drawn through a clock tower). The first
        # preference equals the old assignment, so free-slot cases
        # render exactly as before.
        _slot_prefs = {
            "foreground": ("left_floor", "right_floor", "center_back", "back_wall_left", "back_wall_right"),
            "background": ("center_back", "back_wall_left", "back_wall_right", "left_floor", "right_floor"),
            "midground": ("center_back", "left_floor", "right_floor", "back_wall_left", "back_wall_right"),
        }
        _used_slots = {str(fp.get("slot") or "") for fp in kept}
        for obj in extract_bg_objects(bg):
            canon = obj["canonical"]
            if canon is not None:
                if canon in _NON_FOCAL_CANONICALS or canon in covered:
                    continue
                # The duplicate check must compare FRAGMENT keys, not
                # vocabulary canonicals: extract's canonical for a
                # ship is "ship", but the recipe prop's fragment key
                # is "ghost_ship" — comparing the raw words let the
                # same object be added twice (two ships on the map).
                ident = canonical_query(obj["query"]) or canon
            else:
                ident = obj["query"].strip().lower().replace(" ", "_")
            if ident in existing:
                continue
            if canon is None and obj["query"] in _NON_FOCAL_CANONICALS:
                continue
            # A standalone wall prop duplicates the wall the shell
            # painter already draws in an interior room (a
            # crenellated wall section floating over the wall
            # texture). Outdoors the shell paints no wall, so the
            # prop stays.
            if canon == "wall" and str(rc.get("shell") or "").lower() in _INTERIOR_SHELLS:
                reasons.append(f"bg_object_covered:{obj['query']}:interior_wall_painted")
                continue
            # A component already covered by a combined prop present
            # in the recipe ("clock" when a "clock tower" stands)
            # adds nothing: skip it with a reason.
            if canon is not None:
                from modules.focal_registry import canonical_query as _cq2
                _covered_by = [ _cq2(str(fp.get("query") or ""))
                                for fp in kept ]
                if any(_cb in _COMBINED_PARTS and canon in _COMBINED_PARTS[_cb]
                       for _cb in _covered_by):
                    reasons.append(f"bg_object_covered:{obj['query']}")
                    continue
            ok, reason = object_allowed(gate_scene, obj["query"], theme)
            if not ok:
                reasons.append(f"bg_object_gated:{obj['query']}:{reason}")
                continue
            # A combined object replaces its components instead of
            # growing the list, so it is exempt from the per-layer
            # cap when its components are already present.
            _merge_victims: list[dict] = []
            if canon in _COMBINED_PARTS:
                from modules.focal_registry import canonical_query as _cq3
                _merge_victims = [fp for fp in kept
                                  if _cq3(str(fp.get("query") or "")) in _COMBINED_PARTS[canon]]
            layer = obj["layer"]
            if (not _merge_victims and not _is_support_query(obj["query"])
                    and _cap_would_exceed(kept, layer)):
                reasons.append(f"bg_object_cap:{obj['query']}")
                continue
            slot = next((s for s in _slot_prefs.get(layer, _slot_prefs["midground"])
                         if s not in _used_slots), _slot_prefs.get(layer, _slot_prefs["midground"])[0])
            _used_slots.add(slot)
            if _merge_victims:
                _first = _merge_victims[0]
                slot = str(_first.get("slot") or slot)
                _scale = _first.get("scale") or 1.15
                kept = [fp for fp in kept if fp not in _merge_victims]
                reasons.append(
                    "bg_object_merged:" + ",".join(str(v.get("query")) for v in _merge_victims)
                    + f"->{obj['query']}")
                kept.append({"query": obj["query"], "slot": slot, "scale": _scale,
                             "layer": layer, "depth": _LAYER_DEPTH[layer]})
                existing.add(ident)
                continue
            kept.append({"query": obj["query"], "slot": slot, "scale": 1.15,
                         "layer": layer, "depth": _LAYER_DEPTH[layer]})
            existing.add(ident)
    # DRAWPATh-A: authored shot_spec objects drive kept construction.
    # Runs after the diagram + prose loops and before repetition
    # demotion / support marking / cap enforcement / primary
    # prominence, so the merged props get the same exemptions,
    # marking and prominence enforcement as every other kept prop,
    # and so the record (which re-runs this reconcile) measures
    # the exact list the draw paths draw.
    _merge_shot_spec_objects(kept, scene, reasons)
    # R4-D: demote template focal props that repeat identically across
    # the episode without this shot naming them. Applied last, on the
    # kept list only: gating / diagram / cap / rule 3c above are
    # untouched, the prop is kept (only smaller), and every demotion
    # is recorded. Diagram geometry (width_px/height_px) is a
    # per-shot explicit placement and is never demoted; celestial
    # props and evidenced repeats are exempt (the plan already
    # excludes them — re-checked here so a stale carried context
    # cannot demote them either). R6-A adds primary / continuity
    # exemptions (shot_spec flags) and support inheritance: a support
    # prop inherits the exemption status of the focal it supports.
    # Every R6-A refusal is recorded as
    # ``focal_repetition_exempt:<query>:primary|continuity|
    # support_of_evidenced`` — the third suffix is the inheritance
    # of plain evidence (the supported focal is named by the shot).
    _plan = _resolve_repetition_plan(recipe, scene, episode_scenes)
    if _plan:
        _support_targets = _preview_support_targets(kept, scene)
        for _idx, _fp in enumerate(kept):
            if not isinstance(_fp, dict):
                continue
            _q = str(_fp.get("query") or "").strip()
            if not _q:
                continue
            if _fp.get("width_px") is not None or _fp.get("height_px") is not None:
                continue
            _entry = _plan.get(_focal_signature(_q, _fp.get("slot"), _fp.get("scale")))
            if _entry is None:
                continue
            if _is_celestial_focal(_q) or _shot_names_focal(scene, _q):
                continue
            _is_prim, _is_cont = _shot_spec_flags_for_query(scene, _q)
            _grounds = None
            if _is_prim:
                _grounds = "primary"
            elif _is_cont:
                _grounds = "continuity"
            else:
                _tgt = _support_targets.get(_idx)
                if _tgt:
                    _tp, _tc = _shot_spec_flags_for_query(scene, _tgt)
                    if _tp:
                        _grounds = "primary"
                    elif _tc:
                        _grounds = "continuity"
                    elif _shot_names_focal(scene, _tgt):
                        _grounds = "support_of_evidenced"
            if _grounds is not None:
                reasons.append(f"focal_repetition_exempt:{_q}:{_grounds}")
                continue
            try:
                _old = float(_fp.get("scale") or 1.15)
            except (TypeError, ValueError):
                continue
            _new = float(_entry.get("demoted_scale") or _old)
            if _new >= _old:
                continue
            _fp["scale"] = _new
            reasons.append(
                f"focal_repetition_demoted:{_q}:slot={_entry.get('slot')}:"
                f"scale={_old:g}->{_new:g}:occurrence={_entry.get('occurrence')}")
    # R5-D: mark support props additively (support_of metadata only;
    # no scale/slot/membership change). Runs last, on the kept list.
    _mark_support_props(kept, scene)
    # R6-A: post-marking cap enforcement — unmarked support-vocabulary
    # props lose their provisional cap exemption (see
    # _enforce_layer_caps_post_marking). Marks are never voided here:
    # only orphans are dropped, and orphans are never mark targets.
    _enforce_layer_caps_post_marking(kept, scene, reasons)
    # R8-A: frame-measured primary prominence (last, on the final
    # kept list, so caps / marking / demotion above are already
    # settled). See _enforce_primary_frame_prominence.
    _hy = resolve_camera_horizon_y(
        str(scene.get("shot_type") or "medium").lower(),
        str(rc.get("shell") or "outdoor_open").lower())
    _enforce_primary_frame_prominence(
        kept, scene, reasons, str(rc.get("shell") or "outdoor_open").lower(), _hy)
    rc["focal_props"] = kept
    return rc, reasons


# A combined fragment (a clock TOWER, a stone BRIDGE, a coral
# WALL) already contains its component objects: when the bg names
# the combined object and the recipe already holds a component, the
# component is REPLACED by the combined drawing at its slot instead
# of stacking both at the same slot (a clock face with a tower
# drawn inside it). The reverse also holds: a component named later
# is covered by a combined prop already present.
_COMBINED_PARTS = {
    "clock_tower": {"clock", "tower"},
    "stone_tower": {"tower"},
    "cloud_tower": {"tower"},
    "stone_bridge": {"bridge"},
    "wooden_bridge": {"bridge"},
    "cloud_bridge": {"bridge"},
    "coral_wall": {"wall", "coral"},
    "cloud_castle": {"castle"},
    "sky_whale": {"whale"},
}


def focal_props_for_description(scene: dict, existing_props=None, episode_scenes=None) -> tuple[list[dict], list[str]]:
    """Focal props for a shot with NO world_recipe, via the SAME helper.

    The null-recipe branch used to skip reconcile entirely, so
    ``bg_description`` objects never took shape on preset / shot-intent
    backdrops. This runs the shared reconcile over a neutral synthetic
    recipe (no shell/floor/horizon of its own), so the null branch and
    the recipe branch agree on gating, the per-layer cap, slots and
    reasons. ``existing_props`` (already-deduped props, if any) are
    kept and not duplicated. A scene diagram (``scene_objects``) is
    consumed by the same reconcile first, so the null-recipe branch
    translates an explicit diagram — not just bg prose — into
    objects, including when bg_description is thin or absent.
    """
    synthetic = {
        "shell": "outdoor_open",
        "floor_mat": "none",
        "horizon": "none",
        "arch_modules": [],
        "focal_props": [dict(fp) for fp in (existing_props or []) if isinstance(fp, dict)],
    }
    rc, reasons = reconcile_recipe_with_description(synthetic, scene, episode_scenes=episode_scenes)
    return list(rc.get("focal_props") or []), reasons


# ── R6-A: depth-layered solver records (consume-all) ─────────────────────
# The solver's per-object accounting (COMPOSER_PLAN §2.3 / §3 step 5,
# SHOT_SPEC_DESIGN §1b/§5). ``solve_depth_layers`` runs the single
# reconcile point — it NEVER reads a stored ``support_of`` from a
# saved recipe (reconcile recomputes marking from the current kept
# list) — and returns structured records in which placed / dropped /
# covered / cropped are DISTINCT buckets (never merged, the round
# 3–4 lesson):
#   placed[]  — one entry per kept prop: asset, layer, slot, scale,
#               depth, primary/continuity flags, demoted?, support_of?
#   dropped[] — {asset, layer, slot, reason}; reason ∈
#               {unmapped_category, gated_by_context_gate, cap_exceeded,
#                spec_diagram_mismatch, ...}. Reserved values this
#               solver never emits (no such path exists here):
#               out_of_frame (slot resolution clamps into the frame),
#               demoted_by_occlusion_budget (the occlusion budget
#               lives downstream in cartoon_engine/svg_vector_engine;
#               a repetition-demoted prop is PLACED, smaller),
#               primary_protection (primary is protected by
#               exemption, never by dropping another object).
#   covered[] — described objects another drawing already covers
#               (painter / arch / horizon / combined prop); they are
#               not drops and never counted as placed.
#   cropped[] — always [] HERE: crop classification happens
#               downstream (R5-A crop_excludes_focal records in the
#               render path); this solver must not claim crop
#               knowledge it does not have.
# "Described" = the deduped union of shot_spec objects[], the scene
# diagram, and bg_description objects (the §1b consistency set). A
# shot_spec object no other source names is a mirror mismatch:
# recorded as dropped with reason spec_diagram_mismatch and
# needs_review=True (repair belongs to the spec builder, not to
# this solver inventing a placement). A dropped PRIMARY object
# also sets needs_review. This function is pure: it never mutates
# the scene or the recipe, and it never appends to review_reasons
# (compile_world_recipe_to_svg owns that channel).
_COVERED_BY_COMBINED_REASON = "covered_by_painter_or_combined"


def _described_lookup(scene: dict) -> dict:
    """Canonical key -> {asset, layer, slot} for every described object.

    Sources in precedence order: shot_spec objects[], scene diagram,
    bg_description objects. Keys are the shared canonical query, or
    the normalized name when no canonical exists.
    """
    from modules.focal_registry import canonical_query as _cq

    def _key(query: str) -> str:
        return _cq(query) or _focal_norm(query).replace(" ", "_")

    out: dict[str, dict] = {}

    def _slot_text(slot) -> Optional[str]:
        if isinstance(slot, dict):
            try:
                return f"xy:{float(slot['x']):.3f}:{float(slot['y']):.3f}"
            except (KeyError, TypeError, ValueError):
                return None
        if isinstance(slot, str) and slot.strip():
            return slot.strip()
        return None

    for obj in _shot_spec_entries(scene):
        asset = str(obj.get("asset") or obj.get("query") or "").strip()
        if not asset:
            continue
        layer = str(obj.get("layer") or "midground").strip().lower()
        if layer not in _SCENE_OBJECT_LAYERS:
            layer = "midground"
        out.setdefault(_key(asset), {"asset": asset, "layer": layer,
                                     "slot": _slot_text(obj.get("slot"))})
    for obj in (scene.get("scene_objects") or []):
        if not isinstance(obj, dict):
            continue
        query = str(obj.get("query") or obj.get("name") or "").strip()
        if not query:
            continue
        layer = str(obj.get("layer") or obj.get("depth") or "midground").strip().lower()
        if layer not in _SCENE_OBJECT_LAYERS:
            layer = "midground"
        slot = _slot_text(obj.get("slot"))
        if slot is None and obj.get("x") is not None and obj.get("y") is not None:
            try:
                slot = f"xy:{float(obj['x']):.3f}:{float(obj['y']):.3f}"
            except (TypeError, ValueError):
                slot = None
        out.setdefault(_key(query), {"asset": query, "layer": layer, "slot": slot})
    for obj in extract_bg_objects(str(scene.get("bg_description") or "")):
        query = str(obj.get("query") or "").strip()
        if not query:
            continue
        layer = str(obj.get("layer") or "midground").strip().lower()
        if layer not in _SCENE_OBJECT_LAYERS:
            layer = "midground"
        out.setdefault(_key(query), {"asset": query, "layer": layer, "slot": None})
    return out


def _reason_query(reason: str) -> str:
    """The object named by a reconcile reason string (segment 2)."""
    parts = str(reason or "").split(":")
    return parts[1] if len(parts) > 1 else ""


def solve_depth_layers(scene: dict, recipe=None, episode_scenes=None) -> dict:
    """Depth-layered placement records for one shot (R6-A).

    Draw order is background -> midground -> foreground by ``depth``
    (see ``placed`` order); the ground plane is ``ground_y`` from
    ``resolve_camera_horizon_y`` on the shot's shot_type/shell — the
    same plane compile_world_recipe_to_svg draws the floor on. No
    hide decision is made here: there is no hide predicate in this
    module (the shared predicate lives in shot_contract and is
    owned by the cartoon/svg solvers); every kept prop is placed.
    """
    from modules.focal_registry import canonical_query as _cq

    def _key(query: str) -> str:
        return _cq(query) or _focal_norm(query).replace(" ", "_")

    if not isinstance(scene, dict):
        scene = {}
    if recipe is None:
        stored = scene.get("world_recipe")
        recipe = stored if isinstance(stored, dict) else {
            "shell": "outdoor_open", "floor_mat": "none", "horizon": "none",
            "arch_modules": [], "focal_props": [],
        }
    rc, reasons = reconcile_recipe_with_description(recipe, scene,
                                                    episode_scenes=episode_scenes)
    shell = str(rc.get("shell") or "outdoor_open").lower()
    shot_type = str(scene.get("shot_type") or "medium").lower()
    ground_y = resolve_camera_horizon_y(shot_type, shell)
    lookup = _described_lookup(scene)
    spec_keys = {_key(str(o.get("asset") or o.get("query") or ""))
                 for o in _shot_spec_entries(scene)
                 if str(o.get("asset") or o.get("query") or "").strip()}
    # Keys named by the diagram / bg prose (as opposed to spec-only
    # keys, which the mirror check below handles as mismatches).
    _diagram_bg_keys: set[str] = set()
    for _obj in (scene.get("scene_objects") or []):
        if isinstance(_obj, dict):
            _q = str(_obj.get("query") or _obj.get("name") or "").strip()
            if _q:
                _diagram_bg_keys.add(_key(_q))
    for _obj in extract_bg_objects(str(scene.get("bg_description") or "")):
        _q = str(_obj.get("query") or "").strip()
        if _q:
            _diagram_bg_keys.add(_key(_q))
    primary_asset = None
    for obj in _shot_spec_entries(scene):
        if obj.get("primary") is True:
            primary_asset = str(obj.get("asset") or obj.get("query") or "").strip()
            break

    demoted_queries = set()
    for reason in reasons:
        if reason.startswith("focal_repetition_demoted:"):
            demoted_queries.add(_reason_query(reason))

    placed: list[dict] = []
    placed_keys: set[str] = set()
    for fp in (rc.get("focal_props") or []):
        if not isinstance(fp, dict):
            continue
        query = str(fp.get("query") or "").strip()
        if not query:
            continue
        is_prim, is_cont = _shot_spec_flags_for_query(scene, query)
        entry = {
            "asset": query,
            "layer": _kept_prop_layer(fp, ground_y),
            "slot": str(fp.get("slot") or ""),
            "scale": fp.get("scale"),
            "depth": _kept_prop_depth(fp, ground_y),
            "primary": is_prim,
            "continuity": is_cont,
            "demoted": query in demoted_queries,
            "explicit": fp.get("width_px") is not None or fp.get("height_px") is not None,
        }
        if fp.get("support_of") is not None:
            entry["support_of"] = fp.get("support_of")
        placed.append(entry)
        placed_keys.add(_key(query))
    placed.sort(key=lambda e: (_LAYER_RANK[e["layer"]], e["depth"]))

    dropped: dict[tuple, dict] = {}
    covered: dict[tuple, dict] = {}

    def _record(bucket: dict, query: str, reason_enum: str, raw: str) -> None:
        key = _key(query)
        info = lookup.get(key) or {"asset": query, "layer": "midground", "slot": None}
        bucket.setdefault((key, reason_enum), {
            "asset": info["asset"], "layer": info["layer"],
            "slot": info["slot"], "reason": reason_enum, "detail": raw,
        })

    for reason in reasons:
        if reason.startswith("scene_object_unmapped:") or reason.startswith("focal_undrawable:"):
            _record(dropped, _reason_query(reason), "unmapped_category", reason)
        elif reason.startswith(("focal_gated:", "bg_object_gated:", "scene_object_gated:")):
            _record(dropped, _reason_query(reason), "gated_by_context_gate", reason)
        elif reason.startswith(("scene_object_cap:", "bg_object_cap:",
                                "scene_object_cap_diagram:")):
            _record(dropped, _reason_query(reason), "cap_exceeded", reason)
        elif reason.startswith(("scene_object_covered:", "bg_object_covered:")):
            _record(covered, _reason_query(reason), _COVERED_BY_COMBINED_REASON, reason)

    # Synthesis for described objects reconcile never mentioned:
    # painter/arch/horizon/combined coverage is a COVERED record,
    # never a silent absence.
    _covered_canons: set[str] = set()
    for mod in (rc.get("arch_modules") or []):
        _covered_canons |= _ARCH_COVERAGE.get(str(mod), set())
    _covered_canons |= _HORIZON_COVERAGE.get(str(rc.get("horizon") or ""), set())
    _accounted = placed_keys | {k for (k, _r) in dropped} | {k for (k, _r) in covered}
    for key, info in lookup.items():
        if key in _accounted:
            continue
        if key in spec_keys and key not in _diagram_bg_keys:
            # Spec-only: the mirror check below records it as
            # spec_diagram_mismatch; synthesis must not claim it
            # as covered or unaccounted first.
            continue
        canon = _cq(info["asset"])
        _combined_cover = False
        for fp in (rc.get("focal_props") or []):
            if not isinstance(fp, dict):
                continue
            _whole = _cq(str(fp.get("query") or ""))
            if _whole and canon in _COMBINED_PARTS.get(_whole, ()):
                _combined_cover = True
                break
        if (canon in _NON_FOCAL_CANONICALS or canon in _covered_canons
                or _combined_cover
                or (canon == "wall" and shell in _INTERIOR_SHELLS)
                or info["asset"] in _NON_FOCAL_CANONICALS):
            covered.setdefault((key, _COVERED_BY_COMBINED_REASON), {
                "asset": info["asset"], "layer": info["layer"],
                "slot": info["slot"], "reason": _COVERED_BY_COMBINED_REASON,
                "detail": "covered_by_painter_or_combined",
            })
        else:
            dropped.setdefault((key, "unaccounted"), {
                "asset": info["asset"], "layer": info["layer"],
                "slot": info["slot"], "reason": "unaccounted",
                "detail": "described_but_never_mentioned_by_reconcile",
            })
    dropped_list = list(dropped.values())
    covered_list = list(covered.values())

    # Spec/diagram mirror check (§1b): a spec object no other source
    # names is dropped as a mismatch, never silently placed or lost.
    needs_review = False
    _seen_keys = placed_keys | {k for (k, _r) in dropped} | {k for (k, _r) in covered}
    for key in spec_keys:
        if key in _seen_keys:
            continue
        info = lookup.get(key) or {"asset": key, "layer": "midground", "slot": None}
        dropped_list.append({"asset": info["asset"], "layer": info["layer"],
                             "slot": info["slot"], "reason": "spec_diagram_mismatch",
                             "detail": "shot_spec object named by no diagram/bg source"})
        needs_review = True
    if primary_asset and _key(primary_asset) not in placed_keys:
        needs_review = True
    if any(d["reason"] == "unaccounted" for d in dropped_list):
        needs_review = True
    return {
        "placed": placed,
        "dropped": dropped_list,
        "covered": covered_list,
        "cropped": [],
        "primary": primary_asset,
        "needs_review": needs_review,
        "ground_y": ground_y,
        "depth_scale": dict(_DEPTH_SCALE_BY_LAYER),
        "records": list(reasons),
    }


def compile_world_recipe_to_svg(
    recipe: dict,
    scene: Optional[dict] = None,
    mood: str = "day_sunny",
    episode_scenes=None,
) -> str:
    """Compile a 6-Layer Modular World Recipe into a rich 1080x1920 SVG document."""
    from modules import scene_architect as _sa
    from modules.focal_registry import resolve_focal_fragment
    from modules.svg_vector_engine import _sky_palette, _svg_sky_v2, _svg_wrap

    # Stream B: reconcile against bg_description (adds missing objects,
    # gates misplaced ones) before any layer is painted.
    rc, _reconcile_reasons = reconcile_recipe_with_description(recipe, scene, episode_scenes=episode_scenes)
    # Surface reconcile reasons on scenes that already carry a review
    # channel (the same pattern as _flag_unknown_bg_hint): a stray
    # recipe that was repaired must not be silent. Fresh scenes with
    # no review_reasons list are left untouched (no mutation).
    if isinstance(scene, dict) and isinstance(scene.get("review_reasons"), list):
        for _r in _reconcile_reasons:
            if _r not in scene["review_reasons"]:
                scene["review_reasons"].append(_r)
    shell = str(rc.get("shell") or "outdoor_open").lower()
    if shell not in SPACE_SHELLS:
        shell = "outdoor_open"

    shot_type = str((scene or {}).get("shot_type") or "medium").lower()
    hy = resolve_camera_horizon_y(shot_type, shell)
    seed = int((scene or {}).get("bg_seed") or 1337)
    rng = random.Random(seed)

    eff_mood = str(rc.get("sky") or mood or "day_sunny").lower()
    top_s, mid_s, bot_s, is_dark = _sky_palette(eff_mood)

    wall_mat = str(rc.get("wall_mat") or ("stone_brick" if shell in ("interior_room", "corridor") else "none")).lower()
    floor_mat = str(rc.get("floor_mat") or ("wood_planks" if shell == "interior_room" else "asphalt_road")).lower()
    w_cols = SURFACE_MATERIALS.get(wall_mat, ("#1e293b", "#0f172a", "#090d16"))
    f_cols = SURFACE_MATERIALS.get(floor_mat, ("#334155", "#1e293b", "#0f172a"))

    defs = (
        f'<linearGradient id="skyG" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="{top_s}"/><stop offset="56%" stop-color="{mid_s}"/><stop offset="100%" stop-color="{bot_s}"/></linearGradient>'
        f'<linearGradient id="wcWallG" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="{w_cols[0]}"/><stop offset="100%" stop-color="{w_cols[1]}"/></linearGradient>'
        f'<linearGradient id="wcFloorG" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="{f_cols[0]}"/><stop offset="100%" stop-color="{f_cols[1]}"/></linearGradient>'
    )

    parts: list[str] = []

    # 1. Sky / Cavity / Underwater Base + Far Horizon (with DOF Blur)
    if shell in ("interior_room", "corridor"):
        parts.append(f'<rect x="0" y="0" width="1080" height="{hy}" fill="url(#wcWallG)"/>')
        parts.append(_svg_material_texture(wall_mat, 108, 0, 864, hy, False, rng))
        if shell == "corridor":
            vp_y = max(420, hy - 540)
            parts.append(f'<polygon points="0,0 320,{vp_y - 260} 320,{hy - 180} 0,{hy}" fill="{w_cols[2]}" fill-opacity="0.55" stroke="{INK}" stroke-width="4"/>')
            parts.append(f'<polygon points="1080,0 760,{vp_y - 260} 760,{hy - 180} 1080,{hy}" fill="{w_cols[2]}" fill-opacity="0.55" stroke="{INK}" stroke-width="4"/>')
            parts.append(f'<rect x="320" y="{vp_y - 260}" width="440" height="{hy - vp_y + 80}" fill="#05070e" fill-opacity="0.65" stroke="{INK}" stroke-width="5"/>')
        else:
            parts.append(f'<polygon points="0,0 108,82 108,{hy - 40} 0,{hy}" fill="{w_cols[2]}" fill-opacity="0.48"/>')
            parts.append(f'<polygon points="1080,0 972,82 972,{hy - 40} 1080,{hy}" fill="{w_cols[2]}" fill-opacity="0.48"/>')
            parts.append(f'<rect x="0" y="{hy - 26}" width="1080" height="26" fill="{w_cols[2]}" stroke="{INK}" stroke-width="5"/>')
            parts.append(f'<polygon points="360,0 720,0 920,{hy} 160,{hy}" fill="#fef9c3" fill-opacity="0.05"/>')
    elif shell == "underwater":
        parts.append('<rect x="0" y="0" width="1080" height="1920" fill="#0369a1"/>')
        for rx in (180, 520, 840):
            parts.append(f'<polygon points="{rx - 70},0 {rx + 70},0 {rx + 210},{hy} {rx - 190},{hy}" fill="#bae6fd" fill-opacity="0.11"/>')
    elif shell == "organic_cavity":
        parts.append('<rect x="0" y="0" width="1080" height="1920" fill="url(#wcWallG)"/>')
        for k in range(6):
            ry = 180 + k * 210
            parts.append(f'<ellipse cx="540" cy="{ry}" rx="520" ry="135" fill="none" stroke="{w_cols[2]}" stroke-width="28" stroke-opacity="0.55"/>')
    else:
        # Fidelity Round 4: pass the scene theme so the sky painter
        # gates sun/moon discs for no-open-sky themes (underwater /
        # enclosed) on the recipe path too.
        # Fidelity Round 5: pass the head x so a storm bolt stays clear
        # of the actor's head on the recipe path too.
        _head_x = None
        try:
            _head_x = float((scene or {}).get("stickman_x", 0.5)) * 1080.0
        except (TypeError, ValueError):
            _head_x = None
        parts.append(_svg_sky_v2(eff_mood, rng, hy if shell != "aerial_sky" else 1920,
                                 theme=str((scene or {}).get("world_theme") or ""), head_x=_head_x,
                                 lightning=scene_has_lightning_evidence(scene),
                                 skip_celestial=focal_props_have_celestial(rc.get("focal_props") or [])))
        parts.append(_svg_horizon(str(rc.get("horizon") or "none"), hy, is_dark, rng))

    # 2. Floor / Deck / Ground Plane (calibrated to dynamic camera horizon hy!)
    if shell != "aerial_sky" and floor_mat != "none":
        fh = max(120, 1920 - hy)
        parts.append(f'<rect x="0" y="{hy}" width="1080" height="{fh}" fill="url(#wcFloorG)" stroke="{INK}" stroke-width="6"/>')
        parts.append(_svg_material_texture(floor_mat, 0, hy, 1080, fh, True, rng))
        if shell == "elevated_deck":
            parts.append(f'<rect x="0" y="{hy - 22}" width="1080" height="32" fill="{f_cols[2]}" stroke="{INK}" stroke-width="5"/>')

    # 3. Composable Architecture Modules (1-4 modules)
    for mod in (rc.get("arch_modules") or [])[:4]:
        svg_m = _svg_arch_module(str(mod), hy, is_dark, rng)
        if svg_m:
            parts.append(svg_m)

    # 4. Safe-Slot Open-Vocabulary Focal Props (Iconify cached/live)
    # A prop that survives reconcile but resolves to nothing (an
    # unmapped query whose Iconify fallback comes back empty offline)
    # is recorded with the SAME reason + channel the no-recipe
    # overlay path (_bg_object_overlay) already uses — an empty
    # <g data-bg-object-notes> in the SVG itself, plus the scene's
    # review_reasons list when one exists (the pattern this function
    # already uses for reconcile reasons above). Never silent, and
    # no new reason vocabulary or channel is invented here.
    _undrawn: list[str] = []
    # R6-A depth-layered solver: draw ALL kept props (the old [:4]
    # slice was the cap-4 draw twin — keeping it would re-drop
    # props 5+ that the per-layer cap just admitted), in depth
    # order background -> midground -> foreground by (layer rank,
    # depth). Stable sort: props sharing a layer/depth keep their
    # reconcile order. The ground plane is hy (the floor rect in
    # step 2) and every slot resolves against the same hy, so
    # feet and floor share one plane. No hide decision is made
    # here: the shared hide predicate (shot_contract) is owned by
    # the cartoon/svg solvers, not by this composer.
    _draw_props = sorted(
        [fp for fp in (rc.get("focal_props") or []) if isinstance(fp, dict)],
        key=lambda fp: (_LAYER_RANK.get(_kept_prop_layer(fp, hy), 2),
                        _kept_prop_depth(fp, hy)))
    for fp in _draw_props:
        if not isinstance(fp, dict):
            continue
        q = str(fp.get("query") or "").strip()
        if not q:
            continue
        # Phase 6 ground anchoring: a ceiling slot has no ceiling outdoors.
        # Remap it to a grounded slot unless the prop is genuinely a sky
        # asset (cloud / bird / sun / moon / star — zone sky by nature).
        slot_name = str(fp.get("slot") or "right_floor")
        if shell in ("outdoor_open", "elevated_deck") and slot_name.strip().lower() in ("ceiling_center", "top_center"):
            if not any(k in q.lower() for k in ("cloud", "bird", "seagull", "sun", "moon", "star", "kite", "airplane")):
                _from_slot = slot_name.strip().lower()
                slot_name = "center_back"
                # R6-A primary protection: a forced relocation of
                # the primary object is recorded + flagged, never
                # silent (COMPOSER_PLAN §5.1).
                _is_prim, _ = _shot_spec_flags_for_query(scene or {}, q)
                if _is_prim and isinstance(scene, dict) and isinstance(scene.get("review_reasons"), list):
                    _rel = f"primary_relocated:{q}:{_from_slot}->center_back"
                    if _rel not in scene["review_reasons"]:
                        scene["review_reasons"].append(_rel)
        px, py = _resolve_prop_slot_xy(slot_name, hy)
        sc_f = max(0.5, min(2.6, float(fp.get("scale") or 1.15)))
        # Stream B: hand-drawn registry first, Iconify only as fallback.
        # The embed function is read off the module at call time so
        # monkeypatch harnesses keep intercepting fallback queries.
        # Stream B (until-clean): a diagram-derived prop carries its
        # painter parameters + explicit box; both reach the painter.
        # DRAWPATh-A: a spec-driven prop resolves through the single
        # scene_architect resolver (registry -> vendored library ->
        # painter) — the same resolver the no-recipe overlay uses —
        # with the registry/Iconify call below as fallback when it
        # returns no fragment (e.g. a painter canonical the resolver
        # cannot reach yet, or an Iconify-only query). Non-spec
        # props keep the exact old call, so scenes without a spec
        # render byte-identically.
        _pp = fp.get("painter_params") if isinstance(fp.get("painter_params"), dict) else None
        if fp.get("from_shot_spec"):
            try:
                g_xml, _src = _sa.resolve_scene_object_fragment(
                    q, px, py, size_px=210.0 * sc_f, flip_x=bool(fp.get("flip_x", False)),
                    painter_params=_pp, width_px=fp.get("width_px"), height_px=fp.get("height_px"))
            except Exception:
                g_xml, _src = "", "unresolved"
            if not g_xml:
                # Stream E follow-up: exact-key painter fallback
                # (clouds / smoke have no canonical; the other
                # painter_unreachable canonicals never reach the
                # resolver's painter step). Registry -> library ->
                # painter order is preserved: this runs only after
                # the single resolver returned nothing, and before
                # the Iconify fallback below.
                g_xml, _src = _spec_painter_fallback_fragment(
                    q, px, py, size_px=210.0 * sc_f, flip_x=bool(fp.get("flip_x", False)),
                    painter_params=_pp, width_px=fp.get("width_px"), height_px=fp.get("height_px"))
            if not g_xml:
                g_xml, _src = resolve_focal_fragment(
                    q, px, py, size_px=210.0 * sc_f, flip_x=bool(fp.get("flip_x", False)),
                    embed_fn=_sa.embed_iconify_into_svg,
                    painter_params=_pp,
                    width_px=fp.get("width_px"), height_px=fp.get("height_px"))
        else:
            g_xml, _src = resolve_focal_fragment(
                q, px, py, size_px=210.0 * sc_f, flip_x=bool(fp.get("flip_x", False)),
                embed_fn=_sa.embed_iconify_into_svg,
                painter_params=_pp,
                width_px=fp.get("width_px"), height_px=fp.get("height_px"))
        if g_xml:
            parts.append(g_xml)
        else:
            _undrawn.append(f"bg_object_undrawn:{q}:no_fragment_or_iconify")
    if _undrawn:
        parts.append(f'<g data-bg-object-notes="{xml_esc(" | ".join(_undrawn))}"></g>')
        if isinstance(scene, dict) and isinstance(scene.get("review_reasons"), list):
            for _r in _undrawn:
                if _r not in scene["review_reasons"]:
                    scene["review_reasons"].append(_r)

    return _svg_wrap(defs, "\n".join(parts))


def infer_offline_world_recipe(scene: dict, topic: str = "") -> Optional[dict]:
    """Offline recipe + Stream B reconcile: same assembly as before,
    then bg_description objects are added / misplaced focal props are
    gated through reconcile_recipe_with_description (the helper shared
    with the explicit-recipe compile path). Returns None unchanged.

    Water-backdrop guard (same mechanism as the context gate): a
    keyword-matched ocean recipe is only kept when the shot's place
    has water/shore evidence (theme family, recipe-independent
    bg_description phrases). When the place is positively dry (desert,
    ice, city, forest, ruins, interior, underground) and nothing
    names water, a water-only recipe is dropped so the theme preset
    paints the actual ground — a narration that merely mentions a
    ship must not turn a desert into an ocean — while a recipe that
    carries described objects keeps them with the water backdrop
    stripped. Unknown/generic/sky/space places keep the recipe: a
    ship there implies its own water.
    """
    rc = _infer_offline_world_recipe_impl(scene, topic)
    if rc is None:
        return None
    _implies_water = (
        str(rc.get("floor_mat") or "").lower() == "water_surface"
        or str(rc.get("horizon") or "").lower() == "ocean_waves"
        or str(rc.get("shell") or "").lower() == "underwater"
    )
    if _implies_water:
        from modules.context_gate import location_evidence, theme_family_for_scene
        _ev = location_evidence(scene, theme_family_for_scene(scene))
        if not (_ev["has_water"] or _ev["has_shore"]) and _ev["family"] in (
            "desert", "ice", "city", "forest", "ruins", "interior", "underground",
        ):
            # The recipe's whole content is the water itself (no focal
            # props, no arch modules: e.g. the open-sea ship view) — drop
            # it so the theme preset paints the real ground.
            if not rc.get("focal_props") and not rc.get("arch_modules"):
                return None
            # Otherwise the recipe carries described objects (a map, a
            # compass, a skull) whose ocean backdrop is incidental: strip
            # only the water implication and keep the objects.
            rc = dict(rc)
            if str(rc.get("floor_mat") or "").lower() == "water_surface":
                rc["floor_mat"] = "concrete"
            if str(rc.get("horizon") or "").lower() == "ocean_waves":
                rc["horizon"] = "none"
            if str(rc.get("shell") or "").lower() == "underwater":
                rc["shell"] = "outdoor_open"
    rc2, _reasons = reconcile_recipe_with_description(rc, scene)
    return rc2


def _infer_offline_world_recipe_impl(scene: dict, topic: str = "") -> Optional[dict]:
    """
    Offline 6-Axis Component Assembler:
    Synthesizes novel custom worlds (pirate ships, medieval dungeons, ramen stalls, alien caves,
    cliff edges, submarines, giant soup bowls...) WITHOUT needing a hardcoded preset!
    Returns None when one of the core classic presets already fits cleanly and needs no override.
    """
    from modules.foreground_rig import has_kw

    if str(scene.get("world_theme") or "").lower() in (
        "inside_brain", "bloodstream", "stomach_interior", "lungs_airway", "cellular_micro", "human_body_inside", "living_room"
    ):
        return None
    scene_txt = f"{scene.get('narration', '')} {scene.get('bg_description', '')} {scene.get('title', '')}".lower()
    txt = scene_txt if scene_txt.strip() else str(topic or "").lower()

    # 1a. Phase 6 narrow rules (BEFORE the generic ghost-ship / shore rules):
    # a storm-tossed ghost ship, a torn treasure map, and a skull-shaped
    # island each get their own recipe. All map onto existing shells /
    # materials / arch modules — no new theme is invented. A matching
    # shot_intent hero_prop forces the rule even when the prose is terse.
    _intent_hero = ""
    if isinstance(scene.get("shot_intent"), dict):
        _intent_hero = str(scene["shot_intent"].get("hero_prop") or "").lower()
    if _intent_hero == "ghost_ship" or (has_kw(txt, ("ghost ship", "tàu ma", "pirate ship")) and has_kw(txt, ("storm", "bão", "giông", "fog", "sương", "mist"))):
        return {
            "shell": "outdoor_open",
            "wall_mat": "none",
            "floor_mat": "water_surface",
            "horizon": "ocean_waves",
            "sky": "storm_overcast",
            "arch_modules": ["ship_mast_sail"],
            "focal_props": [
                {"query": "ghost ship", "slot": "center_back", "scale": 1.6},
            ],
        }
    if _intent_hero == "torn_map" or has_kw(txt, ("treasure map", "torn map", "bản đồ rách", "map on the table", "bản đồ trên bàn")):
        return {
            "shell": "outdoor_open",
            "wall_mat": "none",
            "floor_mat": "sand_dune",
            "horizon": "ocean_waves",
            "sky": "storm_overcast" if has_kw(txt, ("storm", "bão", "giông")) else "day_sunny",
            "arch_modules": [],
            "focal_props": [
                {"query": "treasure map", "slot": "center_back", "scale": 1.8},
                {"query": "compass", "slot": "right_floor", "scale": 1.1},
            ],
        }
    if _intent_hero == "skull_island" or has_kw(txt, ("skull island", "đảo hình sọ", "đảo đầu lâu", "island shaped like a skull", "skull-shaped island")):
        return {
            "shell": "outdoor_open",
            "wall_mat": "none",
            "floor_mat": "sand_dune",
            "horizon": "ocean_waves",
            "sky": "storm_overcast",
            "arch_modules": [],
            "focal_props": [
                {"query": "skull", "slot": "center_back", "scale": 1.5},
                {"query": "palm tree", "slot": "left_floor", "scale": 1.1},
            ],
        }

    # 1. Open-sea exterior ship view (looking AT the ghost/pirate ship sailing on waves)
    if has_kw(txt, ("ghost ship", "pirate ship", "ship drifts", "ship sails", "ruined ship", "battered ship", "tàu ma", "con tàu")) and not has_kw(scene_txt, ("at the bow", "on deck", "on the deck", "boong tàu", "mũi tàu", "standing", "đứng sừng sững")):
        return {
            "shell": "outdoor_open",
            "wall_mat": "none",
            "floor_mat": "water_surface",
            "horizon": "ocean_waves",
            "sky": "storm_overcast",
            "arch_modules": [],
            "focal_props": [],
        }

    # 1b. Pirate ship / boat / deck on ocean (ONLY when THIS shot is actually ON the deck!)
    if has_kw(txt, ("ship", "boat", "deck", "sail", "captain", "titanic", "boong tàu", "mũi tàu", "thuyền trưởng")) and not has_kw(scene_txt, ("beach", "shore", "cave", "island", "whirlpool", "trench", "bờ cát", "hang động", "hòn đảo", "cột nước xoáy")):
        is_storm = has_kw(txt, ("storm", "hurricane", "wave", "thunder", "bão", "sóng dữ"))
        return {
            "shell": "elevated_deck",
            "wall_mat": "none",
            "floor_mat": "wood_planks",
            "horizon": "ocean_waves",
            "sky": "storm_overcast" if is_storm else "golden_sunset",
            "arch_modules": ["ship_mast_sail", "railings"],
            "focal_props": [
                {"query": "anchor", "slot": "left_floor", "scale": 1.15},
                {"query": "barrel", "slot": "right_floor", "scale": 1.2},
            ],
        }

    # 1c. Night ocean / whirlpool surface (NOT underwater)
    if has_kw(scene_txt, ("whirlpool", "vortex", "vortexes", "midnight ocean", "biển đêm", "cột nước xoáy")) and not has_kw(scene_txt, ("underwater", "submerged", "dưới nước", "đáy biển")):
        return {
            "shell": "outdoor_open",
            "wall_mat": "none",
            "floor_mat": "water_surface",
            "horizon": "ocean_waves",
            "sky": "starry_night",
            "arch_modules": [],
            "focal_props": [],
        }

    # 1d. Island shore / beach / sea cliff (BEFORE castle/cave rules: a shore scene
    # mentioning "cave" in passing must not become a cave interior, and a beach
    # treasure scene must keep its sand + sea). Deck scenes already matched 1b
    # above; underwater scenes are excluded so diving stays underwater.
    # Fidelity: bare "vách đá" (cliff) must NOT force a beach recipe — a
    # volcanic cliff or a valley cliff is not a shore. Only explicit shore
    # phrases (or island + shore evidence) may trigger the sand/sea recipe.
    # Fidelity Round 2: a FLOATING island is not a shore either — with
    # floating-island evidence and no shore evidence, skip the beach
    # recipe so the sky preset + floating-island hero can carry the shot.
    if has_kw(txt, ("beach", "shore", "shoreline", "island", "seaside", "sea cliff", "rocky cliff", "ocean cliff", "cove", "bờ biển", "bãi biển", "bãi cát", "hòn đảo", "vịnh biển")) and not has_kw(scene_txt, ("underwater", "submerged", "dưới nước", "đáy biển", "on deck", "boong tàu")) and not (
        has_kw(txt, ("đảo bay", "hòn đảo bay", "quần đảo bay", "floating island", "floating islands", "đảo lơ lửng", "island in the sky"))
        and not has_kw(txt, ("beach", "shore", "bãi biển", "bờ biển", "bãi cát", "seaside"))
    ):
        if has_kw(txt, ("sunset", "dusk", "golden hour", "hoàng hôn")):
            shore_sky = "golden_sunset"
        elif has_kw(txt, ("night", "midnight", "moonlit", "ban đêm", "nửa đêm")):
            shore_sky = "starry_night"
        else:
            shore_sky = "day_sunny"
        shore_props = [
            {"query": "palm_tree", "slot": "left_floor", "scale": 1.25},
            {"query": "rock", "slot": "right_floor", "scale": 1.1},
        ]
        if has_kw(txt, ("treasure", "gold", "kho báu", "rương")):
            shore_props.append({"query": "treasure_chest", "slot": "center_back", "scale": 1.2})
        return {
            "shell": "outdoor_open",
            "wall_mat": "none",
            "floor_mat": "sand_dune",
            "horizon": "ocean_waves",
            "sky": shore_sky,
            "arch_modules": [],
            "focal_props": shore_props,
        }

    # 1d2. Phase 8 dark cave + treasure (BEFORE the treasure-room rule: a
    # chest inside a dark cave is a cave first, not a lit vault; the
    # treasure-room recipe would paint a generic interior). Requires a
    # cave cue AND a treasure/darkness cue. Reuses the existing
    # organic_cavity shell + starry_night sky — no new theme. A
    # shot-intent chest hero with cave words in the cue also qualifies,
    # so terse cues still land in the cave.
    _intent_subject = ""
    if isinstance(scene.get("shot_intent"), dict):
        _intent_subject = str(scene["shot_intent"].get("subject") or "").lower()
    if (
        has_kw(txt, ("cave", "cavern", "hang động", "hang tối", "động tối", "grotto"))
        and (has_kw(txt, ("treasure", "kho báu", "gold", "vàng", "dark", "tối tăm", "rương")) or _intent_subject == "chest")
    ):
        return {
            "shell": "organic_cavity",
            "wall_mat": "stone_brick",
            "floor_mat": "concrete",
            "horizon": "none",
            "sky": "starry_night",
            "arch_modules": ["stalactites", "torches_sconces"],
            "focal_props": [
                {"query": "skull", "slot": "left_floor", "scale": 1.1},
                {"query": "crystal", "slot": "right_floor", "scale": 1.25},
            ],
        }

    # 1e. Treasure room / vault (BEFORE castle/cave: gold is the subject, not the stone).
    if has_kw(txt, ("treasure room", "treasure vault", "treasure chest", "gold coins", "pile of gold", "phòng kho báu", "kho báu", "rương kho báu", "đống vàng")):
        return {
            "shell": "interior_room",
            "wall_mat": "stone_brick",
            "floor_mat": "stone_brick",
            "horizon": "none",
            "sky": "starry_night",
            "arch_modules": ["columns_pillars", "torches_sconces"],
            "focal_props": [
                {"query": "treasure_chest", "slot": "right_floor", "scale": 1.25},
                {"query": "gold_coins", "slot": "left_floor", "scale": 1.1},
            ],
        }

    # 1f. Fidelity Round 2: steampunk city (BEFORE castle: a steam clock
    # tower is not a medieval castle). Foggy brick street, storm sky,
    # brass pipes. Airship-only / floating-island evidence without any
    # city evidence must NOT trigger it (F3 S04 stays sky).
    if has_kw(txt, ("steampunk", "steam london", "london", "tháp đồng hồ hơi nước", "tháp đồng hồ", "phố đá cuội", "cobblestone", "người máy đồng hồ", "cỗ xe hơi nước", "ống khói hơi nước", "steam pipes", "đường ống hơi nước", "thành phố hơi nước", "steam city")) and not (
        has_kw(txt, ("đảo bay", "quần đảo bay", "floating island", "floating islands"))
        and not has_kw(txt, ("london", "steampunk", "phố đá cuội", "cobblestone"))
    ):
        return {
            "shell": "outdoor_open",
            "wall_mat": "none",
            "floor_mat": "stone_brick",
            "horizon": "storm_clouds",
            "sky": "storm_overcast",
            "arch_modules": ["pipes_machinery"],
            "focal_props": [
                {"query": "clock", "slot": "center_back", "scale": 1.6},
                {"query": "gear", "slot": "left_floor", "scale": 1.1},
            ],
        }

    # 2. Medieval castle / dungeon / throne / tavern
    # Fidelity Round 2: a cloud castle ("lâu đài mây") with no medieval
    # context (throne/knight/dungeon) is sky, not a stone interior.
    if has_kw(txt, ("castle", "dungeon", "medieval", "throne", "knight", "tavern", "dragon", "lâu đài", "hầm ngục", "hiệp sĩ")) and not (
        has_kw(txt, ("cloud castle", "lâu đài mây", "castle in the sky", "castle in the clouds", "floating castle"))
        and not has_kw(txt, ("throne", "knight", "medieval", "hiệp sĩ", "ngai vàng", "dungeon", "hầm ngục", "tavern"))
    ):
        return {
            "shell": "interior_room",
            "wall_mat": "stone_brick",
            "floor_mat": "stone_brick",
            "horizon": "none",
            "sky": "starry_night",
            "arch_modules": ["columns_pillars", "torches_sconces", "arched_window"],
            "focal_props": [
                {"query": "shield", "slot": "back_wall_left", "scale": 1.1},
                {"query": "chest", "slot": "right_floor", "scale": 1.2},
            ],
        }

    # 3. Cave / cavern / mine / underground crystal
    if has_kw(txt, ("cave", "cavern", "mine", "stalactite", "underground", "hang động", "hầm mỏ")):
        return {
            "shell": "organic_cavity",
            "wall_mat": "stone_brick",
            "floor_mat": "concrete",
            "horizon": "none",
            "sky": "starry_night",
            "arch_modules": ["stalactites", "torches_sconces"],
            "focal_props": [{"query": "crystal", "slot": "right_floor", "scale": 1.25}],
        }

    # 4. Japanese street / Ramen stall / Night market
    if has_kw(txt, ("ramen", "tokyo", "night market", "noodle", "lantern", "sushi", "quán mì", "chợ đêm")):
        return {
            "shell": "outdoor_open",
            "wall_mat": "wood_planks",
            "floor_mat": "asphalt_road",
            "horizon": "city_skyline",
            "sky": "cyber_neon",
            "arch_modules": ["shopfronts", "neon_signs"],
            "focal_props": [{"query": "lantern", "slot": "ceiling_center", "scale": 1.2}],
        }

    return None
