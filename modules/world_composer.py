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
    """Map semantic safe slot names to normalized (x_norm, y_norm) relative to horizon_y."""
    fy = min(0.88, max(0.42, (hy - 78) / 1920.0))
    sl = str(slot or "right_floor").strip().lower()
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


def reconcile_recipe_with_description(recipe, scene: Optional[dict] = None) -> tuple[dict, list[str]]:
    """Add bg_description objects missing from a recipe; gate the rest.

    Returns (recipe_copy, reasons). ``reasons`` names every described
    object that was NOT drawn and why (context-gated, or the 4-prop
    cap) — the caller surfaces them instead of drawing silently.
    Existing focal props that the context gate rejects are dropped
    with a reason too. Pure: neither the recipe nor the scene is
    mutated, and reconciling an already-reconciled recipe is a no-op.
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

    kept: list[dict] = []
    for fp in (rc.get("focal_props") or []):
        if not isinstance(fp, dict):
            continue
        q = str(fp.get("query") or "").strip()
        if not q:
            continue
        from modules.focal_registry import canonical_query as _cq
        if not _cq(q) and any(w in _EFFECT_WORDS for w in q.lower().split()):
            # An effect phrase ("rings spreading") is not a drawable
            # object: drop it with a reason instead of letting it
            # become an indeterminate placeholder downstream.
            reasons.append(f"focal_undrawable:{q}:effect_not_object")
            continue
        ok, reason = object_allowed(gate_scene, q, theme)
        if ok:
            kept.append(dict(fp))
        else:
            reasons.append(f"focal_gated:{q}:{reason}")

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
            # growing the list, so it is exempt from the 4-prop cap
            # when its components are already present.
            _merge_victims: list[dict] = []
            if canon in _COMBINED_PARTS:
                from modules.focal_registry import canonical_query as _cq3
                _merge_victims = [fp for fp in kept
                                  if _cq3(str(fp.get("query") or "")) in _COMBINED_PARTS[canon]]
            if len(kept) >= 4 and not _merge_victims:
                reasons.append(f"bg_object_cap:{obj['query']}")
                continue
            layer = obj["layer"]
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
                kept.append({"query": obj["query"], "slot": slot, "scale": _scale})
                existing.add(ident)
                continue
            kept.append({"query": obj["query"], "slot": slot, "scale": 1.15})
            existing.add(ident)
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


def focal_props_for_description(scene: dict, existing_props=None) -> tuple[list[dict], list[str]]:
    """Focal props for a shot with NO world_recipe, via the SAME helper.

    The null-recipe branch used to skip reconcile entirely, so
    ``bg_description`` objects never took shape on preset / shot-intent
    backdrops. This runs the shared reconcile over a neutral synthetic
    recipe (no shell/floor/horizon of its own), so the null branch and
    the recipe branch agree on gating, the 4-prop cap, slots and
    reasons. ``existing_props`` (already-deduped props, if any) are
    kept and not duplicated.
    """
    synthetic = {
        "shell": "outdoor_open",
        "floor_mat": "none",
        "horizon": "none",
        "arch_modules": [],
        "focal_props": [dict(fp) for fp in (existing_props or []) if isinstance(fp, dict)],
    }
    rc, reasons = reconcile_recipe_with_description(synthetic, scene)
    return list(rc.get("focal_props") or []), reasons


def compile_world_recipe_to_svg(
    recipe: dict,
    scene: Optional[dict] = None,
    mood: str = "day_sunny",
) -> str:
    """Compile a 6-Layer Modular World Recipe into a rich 1080x1920 SVG document."""
    from modules import scene_architect as _sa
    from modules.focal_registry import resolve_focal_fragment
    from modules.svg_vector_engine import _sky_palette, _svg_sky_v2, _svg_wrap

    # Stream B: reconcile against bg_description (adds missing objects,
    # gates misplaced ones) before any layer is painted.
    rc, _reconcile_reasons = reconcile_recipe_with_description(recipe, scene)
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
                                 lightning=scene_has_lightning_evidence(scene)))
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
    for fp in (rc.get("focal_props") or [])[:4]:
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
                slot_name = "center_back"
        px, py = _resolve_prop_slot_xy(slot_name, hy)
        sc_f = max(0.5, min(2.6, float(fp.get("scale") or 1.15)))
        # Stream B: hand-drawn registry first, Iconify only as fallback.
        # The embed function is read off the module at call time so
        # monkeypatch harnesses keep intercepting fallback queries.
        g_xml, _src = resolve_focal_fragment(
            q, px, py, size_px=210.0 * sc_f, flip_x=bool(fp.get("flip_x", False)),
            embed_fn=_sa.embed_iconify_into_svg)
        if g_xml:
            parts.append(g_xml)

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
