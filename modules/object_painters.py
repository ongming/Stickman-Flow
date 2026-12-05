"""
object_painters.py — parameterised hand-drawn object painters.

One painter per object FAMILY (tower, robot, monster, bridge, castle,
sun/sunset, herd, lake, cliff, plus the R6-E GAP families: rubble,
cracked_ground, layered_clouds, speed_streaks, dust_burst,
fire_hydrant, smoke, airship). Every painter draws in the same
200x200 local box the focal registry uses (centre 100,100, ink
``#141724`` outlines, flat colours), and takes ONLY geometry /
pose / palette parameters — never a topic name, never a per-topic
branch. A painter fills its box in its dominant dimension (a tower
fills the height, a bridge fills the width) so that, at the same
``size_px``, every family reads at frame scale instead of shrinking
into an icon in a corner.

Parameters (all optional, all validated/clamped here):
  pose:    a pose name the painter understands (unknown -> default).
  variant: a structural variant (e.g. tower crown, bridge material).
  palette: a named palette, or ``colors``: an explicit
           {body, trim, accent} colour override.
  count / formation: herd size / arrangement (herd only).
  glow:    0..1 halo strength (sun only).

``paint_object(canonical, params)`` is the single dispatcher;
``aspect_for(canonical)`` is the width/height ratio the family is
drawn at when a caller gives it a rectangular box.
"""

import math

INK = "#141724"

_PALETTES = {
    "tower": {
        "stone": {"body": "#94a3b8", "trim": "#64748b", "accent": "#facc15"},
        "brass": {"body": "#b45309", "trim": "#78350f", "accent": "#fde047"},
        "ice": {"body": "#e0f2fe", "trim": "#7dd3fc", "accent": "#ffffff"},
        "brick": {"body": "#b45309", "trim": "#7c2d12", "accent": "#fef3c7"},
        "cloud": {"body": "#f8fafc", "trim": "#dbeafe", "accent": "#93c5fd"},
    },
    "robot": {
        "brass": {"body": "#b45309", "trim": "#78350f", "accent": "#facc15"},
        "steel": {"body": "#94a3b8", "trim": "#475569", "accent": "#38bdf8"},
        "lava": {"body": "#57534e", "trim": "#292524", "accent": "#f97316"},
    },
    "monster": {
        "violet": {"body": "#312e81", "trim": "#1e1b4b", "accent": "#dc2626"},
        "lava": {"body": "#7c2d12", "trim": "#431407", "accent": "#f97316"},
        "deep": {"body": "#0f172a", "trim": "#020617", "accent": "#ef4444"},
    },
    "bridge": {
        "stone": {"body": "#78716c", "trim": "#57534e", "accent": "#e7e5e4"},
        "wood": {"body": "#92400e", "trim": "#78350f", "accent": "#fde68a"},
        "cloud": {"body": "#f8fafc", "trim": "#cbd5e1", "accent": "#ffffff"},
    },
    "castle": {
        "stone": {"body": "#94a3b8", "trim": "#64748b", "accent": "#facc15"},
        "cloud": {"body": "#f8fafc", "trim": "#dbeafe", "accent": "#93c5fd"},
        "sand": {"body": "#d6c29f", "trim": "#a16207", "accent": "#dc2626"},
    },
    "sun": {
        "day": {"body": "#fde047", "trim": "#f59e0b", "accent": "#fef9c3"},
        "sunset": {"body": "#fb923c", "trim": "#ea580c", "accent": "#fdba74"},
        "red": {"body": "#f87171", "trim": "#dc2626", "accent": "#fca5a5"},
    },
    "herd": {
        "green": {"body": "#16a34a", "trim": "#15803d", "accent": "#fef9c3"},
        "brown": {"body": "#92400e", "trim": "#78350f", "accent": "#fde68a"},
        "grey": {"body": "#78716c", "trim": "#57534e", "accent": "#e7e5e4"},
    },
    "lake": {
        "blue": {"body": "#38bdf8", "trim": "#0369a1", "accent": "#e0f2fe"},
        "teal": {"body": "#2dd4bf", "trim": "#0f766e", "accent": "#ccfbf1"},
        "dusk": {"body": "#818cf8", "trim": "#3730a3", "accent": "#e0e7ff"},
    },
    "cliff": {
        "stone": {"body": "#78716c", "trim": "#57534e", "accent": "#22c55e"},
        "red": {"body": "#b45309", "trim": "#7c2d12", "accent": "#f59e0b"},
        "ice": {"body": "#cbd5e1", "trim": "#94a3b8", "accent": "#ffffff"},
    },
    # R6-E GAP painters (rubbe/debris, cracked ground, layered clouds,
    # speed streaks, dust burst, hydrant spray, smoke, airship). Same
    # {body, trim, accent} shape; spray/smoke water and vapour colours
    # stay fixed inside the painter so a palette never turns water
    # brown or smoke orange.
    "rubble": {
        "stone": {"body": "#78716c", "trim": "#57534e", "accent": "#a8a29e"},
        "brick": {"body": "#b45309", "trim": "#7c2d12", "accent": "#fca5a5"},
        "grey": {"body": "#94a3b8", "trim": "#64748b", "accent": "#e2e8f0"},
    },
    "cracked_ground": {
        "stone": {"body": "#94a3b8", "trim": "#64748b", "accent": "#475569"},
        "dirt": {"body": "#92400e", "trim": "#78350f", "accent": "#57534e"},
        "asphalt": {"body": "#475569", "trim": "#334155", "accent": "#94a3b8"},
    },
    "layered_clouds": {
        "day": {"body": "#ffffff", "trim": "#dbeafe", "accent": "#93c5fd"},
        "sunset": {"body": "#fdba74", "trim": "#fb923c", "accent": "#fef3c7"},
        "storm": {"body": "#94a3b8", "trim": "#64748b", "accent": "#e2e8f0"},
    },
    "speed_streaks": {
        "white": {"body": "#ffffff", "trim": "#e2e8f0", "accent": "#ffffff"},
        "amber": {"body": "#fbbf24", "trim": "#f59e0b", "accent": "#fef3c7"},
        "grey": {"body": "#cbd5e1", "trim": "#94a3b8", "accent": "#f1f5f9"},
    },
    "dust_burst": {
        "dust": {"body": "#d6c29f", "trim": "#a16207", "accent": "#fef3c7"},
        "sand": {"body": "#e7c98a", "trim": "#b45309", "accent": "#fffbeb"},
        "grey": {"body": "#a8a29e", "trim": "#78716c", "accent": "#e7e5e4"},
    },
    "fire_hydrant": {
        "red": {"body": "#dc2626", "trim": "#7f1d1d", "accent": "#fca5a5"},
        "yellow": {"body": "#facc15", "trim": "#a16207", "accent": "#fef9c3"},
        "brass": {"body": "#b45309", "trim": "#78350f", "accent": "#fde68a"},
    },
    "smoke": {
        "grey": {"body": "#cbd5e1", "trim": "#94a3b8", "accent": "#f1f5f9"},
        "dark": {"body": "#57534e", "trim": "#292524", "accent": "#a8a29e"},
        "white": {"body": "#ffffff", "trim": "#e2e8f0", "accent": "#ffffff"},
    },
    # DRAWPATH-B: golden S02 GAP objects (car / brick storefront).
    # Same {body, trim, accent} shape; glass/water colours stay fixed
    # inside the painters so a palette never turns glass orange.
    "car": {
        "yellow": {"body": "#facc15", "trim": "#a16207", "accent": "#fef9c3"},
        "red": {"body": "#dc2626", "trim": "#7f1d1d", "accent": "#fef2f2"},
        "teal": {"body": "#0d9488", "trim": "#134e4a", "accent": "#ccfbf1"},
    },
    "brick_storefront": {
        "brick": {"body": "#b45309", "trim": "#7c2d12", "accent": "#fef3c7"},
        "red": {"body": "#991b1b", "trim": "#450a0a", "accent": "#fef2f2"},
        "grey": {"body": "#78716c", "trim": "#44403c", "accent": "#e7e5e4"},
    },
    "airship": {
        "brass": {"body": "#b45309", "trim": "#78350f", "accent": "#fde047"},
        "red": {"body": "#dc2626", "trim": "#7f1d1d", "accent": "#fef3c7"},
        "teal": {"body": "#0d9488", "trim": "#134e4a", "accent": "#ccfbf1"},
    },
}

_DEFAULT_PALETTE = {
    "tower": "stone", "robot": "brass", "monster": "violet",
    "bridge": "stone", "castle": "stone", "sun": "day",
    "herd": "green", "lake": "blue", "cliff": "stone",
    "rubble": "stone", "cracked_ground": "stone",
    "layered_clouds": "day", "speed_streaks": "white",
    "dust_burst": "dust", "fire_hydrant": "red", "smoke": "grey",
    "airship": "brass",
    "car": "yellow", "brick_storefront": "brick",
}

# Width / height ratio (in PIXELS) of the drawing inside its
# 200x200 box, measured from each painter's drawn bounding box.
# Informational only: the diagram normaliser keeps the pixel box
# SQUARE (the focal wrapper scales the whole box, so a non-square
# box would stretch circles into ellipses); tall/wide shape lives
# inside each painter's drawing, and this table documents it.
_ASPECTS = {
    "tower": 0.57, "clock_tower": 0.57, "stone_tower": 0.58,
    "cloud_tower": 0.52, "cliff": 0.74, "robot": 0.80,
    "monster": 0.93, "castle": 1.01, "cloud_castle": 1.01,
    "bridge": 1.56, "stone_bridge": 1.56, "wooden_bridge": 1.56,
    "cloud_bridge": 1.56, "lake": 1.64, "herd": 1.65, "flock": 2.18,
    "sun": 1.0, "sunset_sun": 1.62,
    # R6-E GAP families (measured from each painter's drawn box).
    "rubble": 1.64, "debris": 1.64,
    "cracked_ground": 1.64, "cracked_sidewalk": 1.64,
    "layered_clouds": 1.86, "clouds": 1.86,
    "speed_streaks": 2.40, "speed_lines": 2.40,
    "dust_burst": 1.30,
    "fire_hydrant": 1.72, "hydrant_spray": 1.72,
    "smoke": 0.85, "smoke_plume": 0.85, "tire_smoke": 1.80,
    "airship": 1.90,
    # DRAWPATH-B GAP families (measured from each painter's drawn box).
    "car": 1.90, "brick_storefront": 1.06,
}


def aspect_for(canonical: str) -> float:
    """Width/height ratio for a canonical object (1.0 = square)."""
    return _ASPECTS.get(str(canonical or "").strip().lower(), 1.0)


def _clamp(value, lo, hi, default):
    try:
        v = float(value)
    except (TypeError, ValueError):
        return default
    if math.isnan(v) or math.isinf(v):
        return default
    return min(hi, max(lo, v))


def _colours(family: str, params: dict) -> dict:
    """Resolve {body, trim, accent} for a painter family.

    A named ``palette`` picks a preset; an explicit ``colors`` dict
    overrides individual keys (unknown keys ignored). Anything
    unrecognised falls back to the family default — a painter never
    fails on a bad parameter.
    """
    palettes = _PALETTES.get(family, {})
    name = str((params or {}).get("palette") or "").strip().lower()
    base = dict(palettes.get(name) or palettes.get(_DEFAULT_PALETTE.get(family, ""), {}) or
                {"body": "#94a3b8", "trim": "#64748b", "accent": "#facc15"})
    colors = (params or {}).get("colors")
    if isinstance(colors, dict):
        for key in ("body", "trim", "accent"):
            val = colors.get(key)
            if isinstance(val, str) and val.startswith("#") and len(val) in (4, 7):
                base[key] = val
    return base


def _choice(params: dict, key: str, allowed, default: str) -> str:
    val = str((params or {}).get(key) or "").strip().lower()
    return val if val in allowed else default


def _hex_to_rgb(hexcol: str) -> tuple[int, int, int]:
    h = hexcol.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    try:
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    except ValueError:
        return 148, 163, 184


def _rgba(hexcol: str, alpha: float) -> str:
    r, g, b = _hex_to_rgb(hexcol)
    return f"rgba({r},{g},{b},{alpha:.2f})"


# ── Tower ─────────────────────────────────────────────────────────────────
# Tall shaft filling the box height, crown variant on top, a clock
# face large enough to read at frame scale, arched windows + door.

def paint_tower(params=None) -> str:
    params = params or {}
    c = _colours("tower", params)
    variant = _choice(params, "variant", ("clock", "spire", "flat"), "clock")
    # The clock variant is the default: the "clock tower" shots that
    # stayed invisible were a clock face too small to read.
    shaft = (
        f'<polygon points="66,58 134,58 144,192 56,192" fill="{c["body"]}" stroke="{INK}" stroke-width="5" stroke-linejoin="round"/>'
        f'<line x1="62" y1="96" x2="138" y2="96" stroke="{INK}" stroke-width="3"/>'
        f'<line x1="60" y1="134" x2="140" y2="134" stroke="{INK}" stroke-width="3"/>'
        f'<line x1="58" y1="168" x2="142" y2="168" stroke="{INK}" stroke-width="3"/>'
        f'<rect x="86" y="104" width="28" height="28" rx="12" fill="{INK}"/>'
        f'<rect x="86" y="142" width="28" height="28" rx="12" fill="{INK}"/>'
        f'<path d="M84,192 L84,164 Q100,150 116,164 L116,192 Z" fill="{c["accent"]}" stroke="{INK}" stroke-width="4"/>'
    )
    if variant == "clock":
        crown = (
            f'<rect x="52" y="18" width="96" height="44" fill="{c["trim"]}" stroke="{INK}" stroke-width="5"/>'
            f'<polygon points="46,20 154,20 100,2" fill="{c["trim"]}" stroke="{INK}" stroke-width="5" stroke-linejoin="round"/>'
            f'<circle cx="100" cy="40" r="20" fill="#fef3c7" stroke="{INK}" stroke-width="3.5"/>'
            f'<line x1="100" y1="40" x2="100" y2="27" stroke="{INK}" stroke-width="3.5" stroke-linecap="round"/>'
            f'<line x1="100" y1="40" x2="111" y2="44" stroke="{INK}" stroke-width="3.5" stroke-linecap="round"/>'
            f'<circle cx="100" cy="40" r="2.5" fill="{INK}"/>'
        )
    elif variant == "spire":
        crown = (
            f'<polygon points="50,60 150,60 100,6" fill="{c["trim"]}" stroke="{INK}" stroke-width="5" stroke-linejoin="round"/>'
            f'<line x1="100" y1="6" x2="100" y2="-2" stroke="{INK}" stroke-width="3"/>'
            f'<circle cx="100" cy="40" r="11" fill="{c["accent"]}" stroke="{INK}" stroke-width="3"/>'
        )
    else:  # flat crenellated parapet
        crown = (
            f'<rect x="52" y="42" width="96" height="18" fill="{c["trim"]}" stroke="{INK}" stroke-width="5"/>'
            f'<rect x="52" y="26" width="18" height="18" fill="{c["trim"]}" stroke="{INK}" stroke-width="4"/>'
            f'<rect x="91" y="26" width="18" height="18" fill="{c["trim"]}" stroke="{INK}" stroke-width="4"/>'
            f'<rect x="130" y="26" width="18" height="18" fill="{c["trim"]}" stroke="{INK}" stroke-width="4"/>'
            f'<rect x="86" y="66" width="28" height="26" rx="12" fill="{INK}"/>'
        )
    return shaft + crown


# ── Robot ─────────────────────────────────────────────────────────────────
# Boxy body/head, antenna + visor, gear chest, posed arms. Poses only
# move the arms (and a slight lean for "lean"): the silhouette stays
# the same object in every pose.

def paint_robot(params=None) -> str:
    params = params or {}
    c = _colours("robot", params)
    pose = _choice(params, "pose", ("standing", "wave", "lean", "point"), "standing")
    if pose == "wave":
        arms = (
            f'<rect x="30" y="60" width="22" height="52" rx="9" fill="{c["trim"]}" stroke="{INK}" stroke-width="5" transform="rotate(38 41 86)"/>'
            f'<rect x="148" y="92" width="22" height="52" rx="9" fill="{c["trim"]}" stroke="{INK}" stroke-width="5"/>'
        )
    elif pose == "point":
        arms = (
            f'<rect x="30" y="94" width="22" height="50" rx="9" fill="{c["trim"]}" stroke="{INK}" stroke-width="5" transform="rotate(78 41 119)"/>'
            f'<rect x="148" y="92" width="22" height="52" rx="9" fill="{c["trim"]}" stroke="{INK}" stroke-width="5"/>'
        )
    else:
        arms = (
            f'<rect x="32" y="92" width="22" height="54" rx="9" fill="{c["trim"]}" stroke="{INK}" stroke-width="5"/>'
            f'<rect x="146" y="92" width="22" height="54" rx="9" fill="{c["trim"]}" stroke="{INK}" stroke-width="5"/>'
        )
    body = (
        f'<g transform="rotate({"-6" if pose == "lean" else "0"} 100 120)">'
        f'<rect x="58" y="88" width="84" height="62" rx="10" fill="{c["body"]}" stroke="{INK}" stroke-width="6"/>'
        f'<rect x="70" y="44" width="60" height="42" rx="10" fill="{c["body"]}" stroke="{INK}" stroke-width="5"/>'
        f'<line x1="100" y1="44" x2="100" y2="28" stroke="{INK}" stroke-width="4"/>'
        f'<circle cx="100" cy="23" r="8" fill="#dc2626" stroke="{INK}" stroke-width="3"/>'
        f'<rect x="78" y="56" width="44" height="16" rx="8" fill="#fef3c7" stroke="{INK}" stroke-width="3"/>'
        f'<circle cx="89" cy="64" r="3.5" fill="{INK}"/><circle cx="111" cy="64" r="3.5" fill="{INK}"/>'
        f'<circle cx="100" cy="118" r="17" fill="{c["accent"]}" stroke="{INK}" stroke-width="4"/>'
        f'<circle cx="100" cy="118" r="8" fill="{c["trim"]}" stroke="{INK}" stroke-width="3"/>'
        f'<circle cx="100" cy="118" r="3" fill="{INK}"/>'
        f'<circle cx="68" cy="98" r="3" fill="{INK}"/><circle cx="132" cy="98" r="3" fill="{INK}"/>'
        f'<circle cx="68" cy="140" r="3" fill="{INK}"/><circle cx="132" cy="140" r="3" fill="{INK}"/>'
        f'</g>'
    )
    legs = (
        f'<rect x="66" y="148" width="26" height="34" fill="{c["trim"]}" stroke="{INK}" stroke-width="5"/>'
        f'<rect x="108" y="148" width="26" height="34" fill="{c["trim"]}" stroke="{INK}" stroke-width="5"/>'
        f'<rect x="60" y="178" width="38" height="12" rx="6" fill="{INK}"/>'
        f'<rect x="102" y="178" width="38" height="12" rx="6" fill="{INK}"/>'
    )
    return arms + body + legs


# ── Monster ───────────────────────────────────────────────────────────────
# Hulking blob body, horns, glowing eyes, fanged mouth, back spikes.
# "charge" leans the whole body forward; "lurk" lowers it into shadow.

def paint_monster(params=None) -> str:
    params = params or {}
    c = _colours("monster", params)
    pose = _choice(params, "pose", ("charge", "lurk", "roar"), "charge")
    tilt = "-7" if pose == "charge" else ("4" if pose == "lurk" else "0")
    body = (
        f'<g transform="rotate({tilt} 100 120)">'
        f'<polygon points="70,58 60,26 88,48" fill="#e2e8f0" stroke="{INK}" stroke-width="4" stroke-linejoin="round"/>'
        f'<polygon points="130,58 140,26 112,48" fill="#e2e8f0" stroke="{INK}" stroke-width="4" stroke-linejoin="round"/>'
        f'<path d="M46,152 Q32,80 100,60 Q168,80 154,152 Q128,172 100,172 Q72,172 46,152 Z" fill="{c["body"]}" stroke="{INK}" stroke-width="6" stroke-linejoin="round"/>'
        f'<polygon points="52,84 66,58 78,82" fill="{c["trim"]}" stroke="{INK}" stroke-width="3" stroke-linejoin="round"/>'
        f'<polygon points="122,82 134,58 148,84" fill="{c["trim"]}" stroke="{INK}" stroke-width="3" stroke-linejoin="round"/>'
        f'<circle cx="76" cy="102" r="14" fill="#fef9c3" stroke="{INK}" stroke-width="4"/>'
        f'<circle cx="76" cy="102" r="6" fill="{c["accent"]}"/>'
        f'<circle cx="124" cy="102" r="14" fill="#fef9c3" stroke="{INK}" stroke-width="4"/>'
        f'<circle cx="124" cy="102" r="6" fill="{c["accent"]}"/>'
        f'<path d="M70,136 Q100,152 130,136" fill="none" stroke="{INK}" stroke-width="4"/>'
        f'<polygon points="80,138 86,152 92,139" fill="#ffffff" stroke="{INK}" stroke-width="2.5"/>'
        f'<polygon points="108,139 114,152 120,138" fill="#ffffff" stroke="{INK}" stroke-width="2.5"/>'
        f'<path d="M154,142 Q182,152 180,180" fill="none" stroke="{INK}" stroke-width="6" stroke-linecap="round"/>'
        f'<rect x="64" y="168" width="26" height="20" rx="6" fill="{c["body"]}" stroke="{INK}" stroke-width="4"/>'
        f'<rect x="110" y="168" width="26" height="20" rx="6" fill="{c["body"]}" stroke="{INK}" stroke-width="4"/>'
        f'</g>'
    )
    if pose == "lurk":
        body = (
            f'<ellipse cx="100" cy="188" rx="86" ry="10" fill="{INK}" fill-opacity="0.25"/>' + body
        )
    return body


# ── Bridge ────────────────────────────────────────────────────────────────
# A span that fills the box width: arched deck, piers, rail + posts.
# The cloud variant floats on mist instead of standing on piers.

def paint_bridge(params=None) -> str:
    params = params or {}
    c = _colours("bridge", params)
    variant = _choice(params, "variant", ("stone", "wood", "cloud"), "stone")
    out = (
        f'<path d="M8,132 Q100,92 192,132 L192,150 Q100,112 8,150 Z" fill="{c["body"]}" stroke="{INK}" stroke-width="5" stroke-linejoin="round"/>'
        f'<path d="M18,122 Q100,88 182,122" fill="none" stroke="{c["trim"]}" stroke-width="6" stroke-linecap="round"/>'
        f'<line x1="28" y1="120" x2="28" y2="98" stroke="{INK}" stroke-width="4"/>'
        f'<line x1="100" y1="110" x2="100" y2="88" stroke="{INK}" stroke-width="4"/>'
        f'<line x1="172" y1="120" x2="172" y2="98" stroke="{INK}" stroke-width="4"/>'
        f'<path d="M28,98 Q100,74 172,98" fill="none" stroke="{c["trim"]}" stroke-width="5" stroke-linecap="round"/>'
        f'<line x1="52" y1="138" x2="52" y2="124" stroke="{INK}" stroke-width="2.5"/>'
        f'<line x1="76" y1="132" x2="76" y2="118" stroke="{INK}" stroke-width="2.5"/>'
        f'<line x1="124" y1="132" x2="124" y2="118" stroke="{INK}" stroke-width="2.5"/>'
        f'<line x1="148" y1="138" x2="148" y2="124" stroke="{INK}" stroke-width="2.5"/>'
    )
    if variant == "cloud":
        out += (
            f'<ellipse cx="58" cy="168" rx="36" ry="14" fill="#ffffff" fill-opacity="0.9" stroke="#cbd5e1" stroke-width="3"/>'
            f'<ellipse cx="142" cy="168" rx="36" ry="14" fill="#f1f5f9" fill-opacity="0.9" stroke="#cbd5e1" stroke-width="3"/>'
        )
    else:
        out += (
            f'<polygon points="42,150 60,150 56,188 46,188" fill="{c["body"]}" stroke="{INK}" stroke-width="4"/>'
            f'<polygon points="140,150 158,150 154,188 144,188" fill="{c["body"]}" stroke="{INK}" stroke-width="4"/>'
            f'<path d="M56,188 Q100,168 144,188" fill="none" stroke="{INK}" stroke-width="3"/>'
            f'<path d="M8,182 Q30,172 52,182 T96,182 T140,182 T184,182" fill="none" stroke="#38bdf8" stroke-width="4" stroke-linecap="round"/>'
        )
    if variant == "wood":
        out += (
            f'<line x1="20" y1="138" x2="180" y2="138" stroke="{INK}" stroke-width="2.5" stroke-dasharray="10 8"/>'
        )
    return out


# ── Castle ────────────────────────────────────────────────────────────────
# Central keep + two side towers + gate + flags, filling the box width.

def paint_castle(params=None) -> str:
    params = params or {}
    c = _colours("castle", params)
    variant = _choice(params, "variant", ("stone", "cloud"), "stone")
    mist = ""
    if variant == "cloud":
        mist = (
            f'<ellipse cx="42" cy="176" rx="34" ry="12" fill="#ffffff" fill-opacity="0.9" stroke="#cbd5e1" stroke-width="3"/>'
            f'<ellipse cx="158" cy="176" rx="34" ry="12" fill="#f1f5f9" fill-opacity="0.9" stroke="#cbd5e1" stroke-width="3"/>'
        )
    return (
        f'<rect x="62" y="84" width="76" height="92" fill="{c["body"]}" stroke="{INK}" stroke-width="5"/>'
        f'<rect x="62" y="68" width="17" height="18" fill="{c["body"]}" stroke="{INK}" stroke-width="4"/>'
        f'<rect x="91" y="68" width="18" height="18" fill="{c["body"]}" stroke="{INK}" stroke-width="4"/>'
        f'<rect x="121" y="68" width="17" height="18" fill="{c["body"]}" stroke="{INK}" stroke-width="4"/>'
        f'<rect x="20" y="52" width="30" height="124" fill="{c["trim"]}" stroke="{INK}" stroke-width="5"/>'
        f'<polygon points="16,54 35,22 54,54" fill="{c["trim"]}" stroke="{INK}" stroke-width="4" stroke-linejoin="round"/>'
        f'<rect x="150" y="52" width="30" height="124" fill="{c["trim"]}" stroke="{INK}" stroke-width="5"/>'
        f'<polygon points="146,54 165,22 184,54" fill="{c["trim"]}" stroke="{INK}" stroke-width="4" stroke-linejoin="round"/>'
        f'<line x1="35" y1="22" x2="35" y2="10" stroke="{INK}" stroke-width="3"/>'
        f'<polygon points="35,10 53,14 35,19" fill="{c["accent"]}" stroke="{INK}" stroke-width="3"/>'
        f'<line x1="165" y1="22" x2="165" y2="10" stroke="{INK}" stroke-width="3"/>'
        f'<polygon points="165,10 183,14 165,19" fill="{c["accent"]}" stroke="{INK}" stroke-width="3"/>'
        f'<rect x="84" y="102" width="16" height="18" rx="8" fill="{INK}"/>'
        f'<rect x="100" y="102" width="16" height="18" rx="8" fill="{INK}"/>'
        f'<rect x="84" y="70" width="10" height="12" fill="{INK}"/>'
        f'<rect x="106" y="70" width="10" height="12" fill="{INK}"/>'
        f'<path d="M86,176 L86,146 Q100,134 114,146 L114,176 Z" fill="{INK}"/>'
        f'<rect x="32" y="86" width="8" height="14" fill="{INK}"/>'
        f'<rect x="160" y="86" width="8" height="14" fill="{INK}"/>'
        + mist
    )


# ── Sun / sunset ──────────────────────────────────────────────────────────
# Disc + rays + halo. The sunset variant sits low with horizontal
# glow bands and a horizon line, so a "sunset" shot finally has a
# sun instead of only a tinted sky gradient.

def paint_sun(params=None) -> str:
    params = params or {}
    c = _colours("sun", params)
    variant = _choice(params, "variant", ("day", "sunset", "red"), "day")
    glow = _clamp(params.get("glow", 0.55), 0.0, 1.0, 0.55)
    rays = ""
    for k in range(12):
        ang = math.radians(k * 30)
        x1, y1 = 100 + 58 * math.cos(ang), 100 + 58 * math.sin(ang)
        x2, y2 = 100 + 78 * math.cos(ang), 100 + 78 * math.sin(ang)
        rays += (f'<line x1="{x1:.0f}" y1="{y1:.0f}" x2="{x2:.0f}" y2="{y2:.0f}" '
                 f'stroke="{c["trim"]}" stroke-width="7" stroke-linecap="round"/>')
    if variant == "sunset":
        return (
            f'<ellipse cx="100" cy="128" rx="86" ry="16" fill="{_rgba(c["body"], 0.35)}"/>'
            f'<ellipse cx="100" cy="140" rx="64" ry="11" fill="{_rgba(c["trim"], 0.55)}"/>'
            f'<circle cx="100" cy="118" r="46" fill="{c["body"]}" stroke="{INK}" stroke-width="5"/>'
            f'<ellipse cx="86" cy="106" rx="16" ry="10" fill="{c["accent"]}" fill-opacity="0.85"/>'
            f'<line x1="20" y1="166" x2="180" y2="166" stroke="{INK}" stroke-width="4"/>'
            f'<line x1="34" y1="178" x2="166" y2="178" stroke="{c["trim"]}" stroke-width="4" stroke-linecap="round"/>'
            f'<line x1="20" y1="118" x2="44" y2="118" stroke="{c["trim"]}" stroke-width="6" stroke-linecap="round"/>'
            f'<line x1="156" y1="118" x2="180" y2="118" stroke="{c["trim"]}" stroke-width="6" stroke-linecap="round"/>'
        )
    return (
        f'<circle cx="100" cy="100" r="82" fill="{_rgba(c["body"], glow * 0.35)}"/>'
        f'<circle cx="100" cy="100" r="66" fill="{_rgba(c["body"], glow * 0.5)}"/>'
        + rays +
        f'<circle cx="100" cy="100" r="48" fill="{c["body"]}" stroke="{INK}" stroke-width="5"/>'
        f'<ellipse cx="84" cy="86" rx="16" ry="10" fill="{c["accent"]}" fill-opacity="0.9"/>'
        f'<circle cx="112" cy="112" r="5" fill="{c["accent"]}" fill-opacity="0.8"/>'
    )


# ── Herd ──────────────────────────────────────────────────────────────────
# Repeated miniature members in a formation. "count" and "formation"
# are the only parameters; the member shape is shared, so a herd is
# one mechanism, not one drawing per species.

def _mini_member(cx: float, cy: float, s: float, c: dict, member: str) -> str:
    if member == "bird":
        return (
            f'<path d="M{cx - 28 * s:.0f},{cy} Q{cx},{cy - 20 * s:.0f} {cx},{cy} '
            f'Q{cx},{cy - 20 * s:.0f} {cx + 28 * s:.0f},{cy}" fill="none" stroke="{INK}" stroke-width="4" stroke-linecap="round"/>'
            f'<circle cx="{cx:.0f}" cy="{cy + 6 * s:.0f}" r="{5 * s:.0f}" fill="{INK}"/>'
        )
    # Dino in profile, facing right: head + eye + crest ride ABOVE
    # the body line, tail to the left, legs below — so each member
    # reads on its own even when the herd overlaps slightly.
    return (
        f'<g transform="translate({cx:.0f},{cy:.0f}) scale({s:.2f}) translate(-100,-100)">'
        f'<ellipse cx="94" cy="118" rx="32" ry="22" fill="{c["body"]}" stroke="{INK}" stroke-width="5"/>'
        f'<polygon points="66,112 40,100 48,124 68,122" fill="{c["body"]}" stroke="{INK}" stroke-width="4" stroke-linejoin="round"/>'
        f'<polygon points="118,104 142,86 148,104 122,110" fill="{c["body"]}" stroke="{INK}" stroke-width="4" stroke-linejoin="round"/>'
        f'<circle cx="136" cy="94" r="3.5" fill="{INK}"/>'
        f'<polygon points="98,96 106,78 114,96" fill="{c["accent"]}" stroke="{INK}" stroke-width="3" stroke-linejoin="round"/>'
        f'<rect x="82" y="136" width="9" height="14" rx="3" fill="{c["trim"]}" stroke="{INK}" stroke-width="3"/>'
        f'<rect x="102" y="136" width="9" height="14" rx="3" fill="{c["trim"]}" stroke="{INK}" stroke-width="3"/>'
        f'</g>'
    )


def paint_herd(params=None) -> str:
    params = params or {}
    c = _colours("herd", params)
    member = _choice(params, "member", ("dino", "bird"), "dino")
    formation = _choice(params, "formation", ("line", "arc", "circle"), "arc")
    count = int(_clamp(params.get("count", 5), 3, 7, 5))
    if formation == "line":
        spots = [(34 + i * (132.0 / max(1, count - 1)), 116.0, 0.62) for i in range(count)]
    elif formation == "circle":
        spots = []
        for i in range(count):
            ang = math.radians(i * 360.0 / count - 90)
            spots.append((100 + 62 * math.cos(ang), 108 + 46 * math.sin(ang), 0.55))
    else:
        # Two staggered rows: back row smaller and higher, front row
        # larger and lower, horizontally offset so no member hides
        # the next one's head. No single giant leader in front.
        back = (count + 1) // 2
        front = count - back
        # Rows stay inside the 200x200 box: the outermost members'
        # tails/heads used to spill past the box edges (x < 0).
        spots = [(34 + i * (132.0 / max(1, back - 1)), 84.0, 0.56) for i in range(back)]
        spots += [(46 + i * (108.0 / max(1, front - 1)), 140.0, 0.72) for i in range(front)]
    ground = (
        f'<ellipse cx="100" cy="178" rx="88" ry="10" fill="#d6c29f" fill-opacity="0.7"/>'
        if member == "dino" else ""
    )
    members = "".join(_mini_member(x, y, s, c, member) for x, y, s in spots)
    return ground + members


# ── Lake ──────────────────────────────────────────────────────────────────
# Wide water ellipse with a shore rim, reflection streaks and ripples.

def paint_lake(params=None) -> str:
    params = params or {}
    c = _colours("lake", params)
    return (
        f'<ellipse cx="100" cy="112" rx="92" ry="52" fill="#d6c29f" stroke="{INK}" stroke-width="5"/>'
        f'<ellipse cx="100" cy="110" rx="82" ry="44" fill="{c["body"]}" stroke="{INK}" stroke-width="5"/>'
        f'<ellipse cx="100" cy="118" rx="62" ry="30" fill="{c["trim"]}" fill-opacity="0.35"/>'
        f'<path d="M52,100 Q100,88 148,100" fill="none" stroke="{c["accent"]}" stroke-width="4" stroke-linecap="round"/>'
        f'<path d="M66,122 Q100,112 134,122" fill="none" stroke="{c["accent"]}" stroke-width="4" stroke-linecap="round"/>'
        f'<ellipse cx="70" cy="92" rx="18" ry="6" fill="{c["accent"]}" fill-opacity="0.8"/>'
        f'<ellipse cx="128" cy="130" rx="14" ry="5" fill="{c["accent"]}" fill-opacity="0.7"/>'
        f'<path d="M28,84 l-6,-14 M28,84 l2,-16 M28,84 l8,-13" stroke="#15803d" stroke-width="4" stroke-linecap="round"/>'
        f'<path d="M172,84 l-6,-14 M172,84 l2,-16 M172,84 l8,-13" stroke="#15803d" stroke-width="4" stroke-linecap="round"/>'
        f'<ellipse cx="142" cy="130" rx="12" ry="5" fill="#15803d" stroke="{INK}" stroke-width="2.5"/>'
        f'<circle cx="142" cy="126" r="3" fill="#f472b6" stroke="{INK}" stroke-width="2"/>'
    )


# ── Cliff ─────────────────────────────────────────────────────────────────
# Tall stratified rock mass: strata bands, ledges, cracks, a grassy
# top and a scree base — a mass, not a single triangle.

def paint_cliff(params=None) -> str:
    params = params or {}
    c = _colours("cliff", params)
    return (
        f'<polygon points="58,8 150,8 168,60 156,120 172,192 44,192 30,110 44,52" fill="{c["body"]}" stroke="{INK}" stroke-width="5" stroke-linejoin="round"/>'
        f'<polygon points="56,16 148,6 154,44 52,44" fill="{c["accent"]}" fill-opacity="0.55" stroke="{INK}" stroke-width="3"/>'
        f'<path d="M52,44 Q100,34 154,44" fill="none" stroke="{INK}" stroke-width="3"/>'
        f'<path d="M40,96 Q100,82 158,96" fill="none" stroke="{INK}" stroke-width="3"/>'
        f'<path d="M38,142 Q100,128 164,142" fill="none" stroke="{INK}" stroke-width="3"/>'
        f'<polygon points="52,44 96,58 52,72" fill="{c["trim"]}" fill-opacity="0.5"/>'
        f'<polygon points="148,96 104,110 148,124" fill="{c["trim"]}" fill-opacity="0.5"/>'
        f'<polyline points="104,52 96,84 108,104 96,132" fill="none" stroke="{INK}" stroke-width="3.5"/>'
        f'<polyline points="66,110 76,128 70,148" fill="none" stroke="{INK}" stroke-width="3"/>'
        f'<rect x="44" y="96" width="30" height="8" rx="4" fill="{c["trim"]}" stroke="{INK}" stroke-width="3"/>'
        f'<rect x="128" y="140" width="30" height="8" rx="4" fill="{c["trim"]}" stroke="{INK}" stroke-width="3"/>'
        f'<path d="M66,12 l-4,-8 M84,10 l2,-10 M118,9 l-2,-10 M136,10 l4,-8" stroke="{c["accent"]}" stroke-width="5" stroke-linecap="round"/>'
        f'<polygon points="52,192 66,168 80,192" fill="{c["trim"]}" stroke="{INK}" stroke-width="3" stroke-linejoin="round"/>'
        f'<polygon points="122,192 136,170 150,192" fill="{c["trim"]}" stroke="{INK}" stroke-width="3" stroke-linejoin="round"/>'
    )


# ── Rubble / debris (R6-E GAP) ────────────────────────────────────────────
# A pile of broken chunks: angular polygons with crack lines and
# pebbles, wide and low so it reads as ground debris, not a rock.
# Params: count 3..8 (chunks), variant "pile"/"scattered",
# palette (stone/brick/grey).

_RUBBLE_CHUNKS = [
    # (points, fill-role) in the 200x200 box; drawn back-to-front.
    ("28,168 62,138 96,150 88,178 44,184", "trim"),
    ("78,160 108,128 142,140 136,172 96,178", "body"),
    ("126,166 152,140 182,152 176,180 140,184", "trim"),
    ("52,142 74,120 96,128 88,148 60,150", "body"),
    ("104,132 124,112 146,120 138,140 112,140", "accent"),
    ("16,176 34,158 52,166 44,184 22,184", "body"),
    ("158,140 174,124 190,132 184,150 164,148", "body"),
]


def paint_rubble(params=None) -> str:
    params = params or {}
    c = _colours("rubble", params)
    count = int(_clamp(params.get("count", 5), 3, 8, 5))
    variant = _choice(params, "variant", ("pile", "scattered"), "pile")
    parts = [
        f'<ellipse cx="100" cy="184" rx="90" ry="9" fill="{INK}" fill-opacity="0.18"/>'
    ]
    chunks = _RUBBLE_CHUNKS[:count]
    if variant == "scattered":
        # Same chunks, spread: shift the outer chunks outward/down so
        # the pile reads as debris thrown across the ground.
        shifted = []
        for i, (pts, role) in enumerate(chunks):
            dx = (-14 if i % 3 == 0 else (14 if i % 3 == 2 else 0))
            dy = 6 if i % 2 == 0 else 0
            moved = " ".join(
                f"{float(x) + dx:.0f},{float(y) + dy:.0f}"
                for x, y in (p.split(",") for p in pts.split(" "))
            )
            shifted.append((moved, role))
        chunks = shifted
    for pts, role in chunks:
        parts.append(
            f'<polygon points="{pts}" fill="{c[role]}" stroke="{INK}" '
            f'stroke-width="4" stroke-linejoin="round"/>'
        )
    # Crack lines across the two largest chunks + pebbles.
    parts.append(
        f'<polyline points="88,146 100,158 94,170" fill="none" stroke="{INK}" stroke-width="3"/>'
        f'<polyline points="140,148 150,158 146,168" fill="none" stroke="{INK}" stroke-width="3"/>'
        f'<circle cx="66" cy="186" r="5" fill="{c["trim"]}" stroke="{INK}" stroke-width="2.5"/>'
        f'<circle cx="118" cy="188" r="4" fill="{c["trim"]}" stroke="{INK}" stroke-width="2.5"/>'
        f'<circle cx="162" cy="186" r="5" fill="{c["body"]}" stroke="{INK}" stroke-width="2.5"/>'
    )
    return "".join(parts)


# ── Cracked ground (R6-E GAP) ─────────────────────────────────────────────
# A large cracked ground slab: the ground itself, not a small cracked
# object. Cracks radiate from one impact point; the "lifted" variant
# tilts one slab up (golden S02 sidewalk slab) with a shadow gap.
# Params: variant "flat"/"lifted", cracks 2..6, crack_x 0..1 (impact
# point across the slab), palette (stone/dirt/asphalt).

def paint_cracked_ground(params=None) -> str:
    params = params or {}
    c = _colours("cracked_ground", params)
    variant = _choice(params, "variant", ("flat", "lifted"), "flat")
    n_cracks = int(_clamp(params.get("cracks", 4), 2, 6, 4))
    cx = 20 + 160 * _clamp(params.get("crack_x", 0.5), 0.0, 1.0, 0.5)
    slab = (
        f'<polygon points="8,118 192,118 188,192 12,192" fill="{c["body"]}" '
        f'stroke="{INK}" stroke-width="5" stroke-linejoin="round"/>'
        f'<line x1="10" y1="142" x2="190" y2="142" stroke="{INK}" stroke-width="3"/>'
        f'<line x1="11" y1="168" x2="189" y2="168" stroke="{INK}" stroke-width="3"/>'
        f'<line x1="70" y1="118" x2="70" y2="192" stroke="{INK}" stroke-width="3"/>'
        f'<line x1="132" y1="118" x2="132" y2="192" stroke="{INK}" stroke-width="3"/>'
    )
    # Short jagged cracks around the impact point (fixed fan, first
    # N): two segments each, staying near the impact so they read as
    # cracks in the slab instead of sticks laid across it.
    fan = [
        (cx - 34, 138), (cx - 20, 160), (cx + 6, 132), (cx + 30, 142),
        (cx + 38, 162), (cx - 38, 126),
    ]
    cracks = ""
    for ex, ey in fan[:n_cracks]:
        mx, my = (cx + ex) / 2 + 4, (124 + ey) / 2 - 3
        cracks += (
            f'<polyline points="{cx:.0f},124 {mx:.0f},{my:.0f} {ex:.0f},{ey:.0f}" '
            f'fill="none" stroke="{INK}" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round"/>'
        )
    lifted = ""
    if variant == "lifted":
        # One slab section tilts up around its left edge: a clear
        # raised parallelogram overlapping the slab's top edge, with
        # its thickness face and a dark gap underneath.
        x0 = max(16.0, min(96.0, cx - 36))
        lifted = (
            f'<polygon points="{x0:.0f},122 {x0 + 72:.0f},122 {x0 + 72:.0f},132 {x0:.0f},132" '
            f'fill="{INK}" fill-opacity="0.35"/>'
            f'<polygon points="{x0:.0f},122 {x0 + 72:.0f},100 {x0 + 78:.0f},116 {x0 + 6:.0f},132" '
            f'fill="{c["trim"]}" stroke="{INK}" stroke-width="4" stroke-linejoin="round"/>'
            f'<line x1="{x0 + 6:.0f}" y1="124" x2="{x0 + 74:.0f}" y2="104" stroke="{INK}" stroke-width="2.5"/>'
            f'<line x1="{x0 + 22:.0f}" y1="120" x2="{x0 + 26:.0f}" y2="106" stroke="{INK}" stroke-width="2.5"/>'
            f'<line x1="{x0 + 48:.0f}" y1="113" x2="{x0 + 52:.0f}" y2="101" stroke="{INK}" stroke-width="2.5"/>'
        )
    return slab + cracks + lifted


# ── Layered clouds (R6-E GAP) ─────────────────────────────────────────────
# Big multi-layer clouds: a small pale back row and a large front row,
# so a sky reads as layered depth instead of one pictogram puff.
# Params: layers 1..2, count 2..5 (front puffs), palette
# (day/sunset/storm). The front row always fills the box width.

def _cloud_puff(cx: float, cy: float, s: float, fill: str, stroke_w: float, opacity: float = 1.0) -> str:
    return (
        f'<g fill="{fill}" fill-opacity="{opacity:.2f}" stroke="{INK}" stroke-width="{stroke_w}">'
        f'<circle cx="{cx - 34 * s:.0f}" cy="{cy:.0f}" r="{20 * s:.0f}"/>'
        f'<circle cx="{cx:.0f}" cy="{cy - 14 * s:.0f}" r="{26 * s:.0f}"/>'
        f'<circle cx="{cx + 34 * s:.0f}" cy="{cy:.0f}" r="{20 * s:.0f}"/>'
        f'<rect x="{cx - 52 * s:.0f}" y="{cy - 2 * s:.0f}" width="{104 * s:.0f}" height="{22 * s:.0f}" rx="{11 * s:.0f}"/>'
        f'</g>'
    )


def paint_layered_clouds(params=None) -> str:
    params = params or {}
    c = _colours("layered_clouds", params)
    layers = int(_clamp(params.get("layers", 2), 1, 2, 2))
    count = int(_clamp(params.get("count", 3), 2, 5, 3))
    parts = []
    if layers == 2:
        for bx, by, bs in ((48, 52, 0.5), (100, 42, 0.56), (152, 52, 0.5)):
            parts.append(_cloud_puff(bx, by, bs, c["trim"], 3, 0.85))
    # Front puffs stay inside the box: centres inset by the puff half
    # width (a puff spans ~104*s wide), so nothing clips at the edges.
    front = [(48, 126, 0.68), (100, 116, 0.8), (152, 126, 0.68),
             (76, 138, 0.6), (124, 138, 0.6)]
    for fx, fy, fs in front[:count]:
        parts.append(_cloud_puff(fx, fy, fs, c["body"], 4))
    return "".join(parts)


# ── Speed streaks (R6-E GAP) ──────────────────────────────────────────────
# Horizontal motion streaks, all pointing ONE way: the taper points
# backwards (the trail), the thick end leads. Golden S02 needs them
# eastward; "west" mirrors the whole set. Params: direction
# "east"/"west", count 3..8, speed 0..1 (streak length), palette.

def paint_speed_streaks(params=None) -> str:
    params = params or {}
    c = _colours("speed_streaks", params)
    direction = _choice(params, "direction", ("east", "west"), "east")
    count = int(_clamp(params.get("count", 5), 3, 8, 5))
    speed = _clamp(params.get("speed", 0.7), 0.0, 1.0, 0.7)
    rows = [
        (46, 0.90), (78, 1.00), (110, 0.80), (140, 0.95), (168, 0.70),
        (62, 0.60), (126, 0.65), (154, 0.55),
    ]
    parts = []
    for y, weight in rows[:count]:
        length = 60 + 110 * speed * weight
        thick = 3 + 5 * weight
        x0 = 100 - length / 2
        x1 = 100 + length / 2
        if direction == "west":
            x0, x1 = 200 - x1, 200 - x0
        lead, tail = (x1, x0) if direction == "east" else (x0, x1)
        # Tapered streak: thin at the trailing tail, thick at the lead.
        parts.append(
            f'<polygon points="{tail:.0f},{y - 1:.0f} {lead:.0f},{y - thick / 2:.0f} '
            f'{lead:.0f},{y + thick / 2:.0f} {tail:.0f},{y + 1:.0f}" '
            f'fill="{c["body"]}" fill-opacity="{0.55 + 0.35 * weight:.2f}"/>'
        )
        parts.append(
            f'<line x1="{tail:.0f}" y1="{y + thick + 4:.0f}" x2="{tail + (length * 0.35 if direction == "east" else -length * 0.35):.0f}" '
            f'y2="{y + thick + 4:.0f}" stroke="{c["trim"]}" stroke-width="2.5" stroke-linecap="round" '
            f'fill-opacity="0.6"/>'
        )
    return "".join(parts)


# ── Dust burst (R6-E GAP) ─────────────────────────────────────────────────
# A radial dust burst at the exact spot feet leave the ground: puffs
# thrown up and out from one ground origin, plus a ground haze.
# Params: radius 0..1 (spread), density 0..1 (puff count), palette.

def paint_dust_burst(params=None) -> str:
    params = params or {}
    c = _colours("dust_burst", params)
    radius = _clamp(params.get("radius", 0.7), 0.0, 1.0, 0.7)
    density = _clamp(params.get("density", 0.7), 0.0, 1.0, 0.7)
    ox, oy = 100.0, 172.0
    parts = [
        f'<ellipse cx="{ox:.0f}" cy="{oy + 8:.0f}" rx="{62 + 20 * radius:.0f}" ry="10" '
        f'fill="{c["body"]}" fill-opacity="0.55"/>'
    ]
    rays = [(-72, 0.95), (-46, 1.0), (-18, 0.85), (14, 0.9), (42, 1.0), (68, 0.9)]
    n_rays = max(3, int(round(len(rays) * density)))
    for ang_deg, strength in rays[:n_rays]:
        ang = math.radians(ang_deg)
        # A thin throw streak along the ray first, so the burst reads
        # as thrown outward, not as a cluster of bubbles.
        reach = (34 + 62 * radius) * strength
        tx, ty = ox + reach * math.sin(ang), oy - reach * math.cos(ang) * 0.82
        parts.append(
            f'<line x1="{ox:.0f}" y1="{oy - 4:.0f}" x2="{tx:.0f}" y2="{ty:.0f}" '
            f'stroke="{c["trim"]}" stroke-width="3" stroke-linecap="round" fill-opacity="0.7"/>'
        )
        for step, frac in ((0.5, 0.6), (0.8, 0.4), (1.0, 0.26)):
            dist = reach * step
            px = ox + dist * math.sin(ang)
            py = oy - dist * math.cos(ang) * 0.82
            r = 15 * frac + 8 * radius * frac + 3
            parts.append(
                f'<circle cx="{px:.0f}" cy="{py:.0f}" r="{r:.0f}" fill="{c["body"]}" '
                f'fill-opacity="{0.9 - 0.3 * step:.2f}" stroke="{INK}" stroke-width="2.5"/>'
            )
    parts.append(
        f'<circle cx="{ox - 26:.0f}" cy="{oy - 6:.0f}" r="7" fill="{c["accent"]}" stroke="{INK}" stroke-width="2.5"/>'
        f'<circle cx="{ox + 30:.0f}" cy="{oy - 4:.0f}" r="5" fill="{c["accent"]}" stroke="{INK}" stroke-width="2.5"/>'
        f'<circle cx="{ox - 52:.0f}" cy="{oy + 2:.0f}" r="4" fill="{c["trim"]}" stroke="{INK}" stroke-width="2"/>'
        f'<circle cx="{ox + 56:.0f}" cy="{oy + 4:.0f}" r="4" fill="{c["trim"]}" stroke="{INK}" stroke-width="2"/>'
    )
    return "".join(parts)


# ── Fire hydrant + spray (R6-E GAP) ───────────────────────────────────────
# A hydrant with a sideways water jet: body, dome, caps, flange and a
# tapered jet + droplets + mist, all in ONE horizontal direction.
# Params: direction "east"/"west", spray 0..1 (jet length),
# palette (red/yellow/brass). Water colours stay fixed blue.

_WATER = "#38bdf8"
_WATER_LIGHT = "#bae6fd"


def paint_fire_hydrant(params=None) -> str:
    params = params or {}
    c = _colours("fire_hydrant", params)
    direction = _choice(params, "direction", ("east", "west"), "east")
    spray = _clamp(params.get("spray", 0.8), 0.0, 1.0, 0.8)
    # Hydrant sits left-of-centre when spraying east, mirrored west.
    hx = 62.0 if direction == "east" else 138.0
    sgn = 1.0 if direction == "east" else -1.0
    jet_x0 = hx + sgn * 26
    jet_len = 34 + 96 * spray
    jet_x1 = jet_x0 + sgn * jet_len
    body = (
        f'<ellipse cx="{hx:.0f}" cy="188" rx="34" ry="7" fill="{INK}" fill-opacity="0.18"/>'
        f'<rect x="{hx - 26:.0f}" y="178" width="52" height="12" rx="5" fill="{c["trim"]}" stroke="{INK}" stroke-width="4"/>'
        f'<rect x="{hx - 18:.0f}" y="104" width="36" height="78" rx="8" fill="{c["body"]}" stroke="{INK}" stroke-width="5"/>'
        f'<path d="M{hx - 18:.0f},112 Q{hx:.0f},84 {hx + 18:.0f},112 Z" fill="{c["body"]}" stroke="{INK}" stroke-width="5" stroke-linejoin="round"/>'
        f'<rect x="{hx - 5:.0f}" y="86" width="10" height="12" rx="4" fill="{c["trim"]}" stroke="{INK}" stroke-width="3"/>'
        f'<rect x="{hx - 30:.0f}" y="126" width="14" height="18" rx="6" fill="{c["trim"]}" stroke="{INK}" stroke-width="4"/>'
        f'<rect x="{hx + 16:.0f}" y="126" width="14" height="18" rx="6" fill="{c["trim"]}" stroke="{INK}" stroke-width="4"/>'
        f'<circle cx="{hx:.0f}" cy="146" r="9" fill="{c["accent"]}" stroke="{INK}" stroke-width="3.5"/>'
        f'<line x1="{hx - 18:.0f}" y1="160" x2="{hx + 18:.0f}" y2="160" stroke="{INK}" stroke-width="3"/>'
    )
    # Jet: tapered polygon from the nozzle, droplets thinning out,
    # mist puff at the far end. All x-coordinates follow sgn.
    y_top, y_bot = 128.0, 142.0
    jet = (
        f'<polygon points="{jet_x0:.0f},{y_top:.0f} {jet_x1:.0f},{y_top + 4:.0f} '
        f'{jet_x1:.0f},{y_bot - 4:.0f} {jet_x0:.0f},{y_bot:.0f}" '
        f'fill="{_WATER}" fill-opacity="0.9"/>'
        f'<line x1="{jet_x0:.0f}" y1="{(y_top + y_bot) / 2 - 3:.0f}" x2="{jet_x1:.0f}" '
        f'y2="{(y_top + y_bot) / 2 - 3:.0f}" stroke="{_WATER_LIGHT}" stroke-width="4" stroke-linecap="round"/>'
    )
    drops = ""
    for frac, r in ((0.45, 5), (0.65, 4), (0.85, 3)):
        dx = jet_x0 + sgn * jet_len * frac
        drops += (
            f'<circle cx="{dx:.0f}" cy="{y_top - 8:.0f}" r="{r}" fill="{_WATER}" stroke="{INK}" stroke-width="2"/>'
            f'<circle cx="{dx + sgn * 8:.0f}" cy="{y_bot + 8:.0f}" r="{max(2, r - 1)}" fill="{_WATER}" stroke="{INK}" stroke-width="2"/>'
        )
    mist = (
        f'<ellipse cx="{jet_x1 + sgn * 10:.0f}" cy="{(y_top + y_bot) / 2:.0f}" rx="16" ry="12" '
        f'fill="{_WATER_LIGHT}" fill-opacity="0.75" stroke="{INK}" stroke-width="2.5"/>'
    )
    return body + jet + drops + mist


# ── Smoke (R6-E GAP) ──────────────────────────────────────────────────────
# Two honest shapes, one mechanism: "plume" rises in an S-curve of
# growing puffs; "tire" rolls low along the ground with a skid line
# (golden S02 tire smoke). Params: variant "plume"/"tire",
# density 0..1, drift 0..1 (top lean), palette.

def paint_smoke(params=None) -> str:
    params = params or {}
    c = _colours("smoke", params)
    variant = _choice(params, "variant", ("plume", "tire"), "plume")
    density = _clamp(params.get("density", 0.7), 0.0, 1.0, 0.7)
    drift = _clamp(params.get("drift", 0.4), 0.0, 1.0, 0.4)
    if variant == "tire":
        parts = [
            f'<line x1="18" y1="182" x2="182" y2="182" stroke="{INK}" stroke-width="4" stroke-linecap="round"/>'
            f'<line x1="30" y1="188" x2="120" y2="188" stroke="{INK}" stroke-width="3" stroke-dasharray="12 8" stroke-linecap="round"/>'
        ]
        puffs = [(44, 166, 14), (76, 158, 18), (110, 164, 15), (142, 170, 11), (162, 174, 8)]
        n = max(2, int(round(len(puffs) * density)))
        for px, py, pr in puffs[:n]:
            parts.append(
                f'<circle cx="{px}" cy="{py}" r="{pr}" fill="{c["body"]}" fill-opacity="0.85" '
                f'stroke="{INK}" stroke-width="3"/>'
                f'<circle cx="{px - 5}" cy="{py - 5}" r="{max(3, pr // 3)}" fill="{c["accent"]}" fill-opacity="0.8"/>'
            )
        return "".join(parts)
    parts = []
    stack = [(100, 168, 16), (92, 132, 20), (104, 96, 24), (96, 58, 27)]
    lean = 26 * drift
    for i, (px, py, pr) in enumerate(stack):
        x = px + lean * (i / 3.0)
        parts.append(
            f'<circle cx="{x:.0f}" cy="{py}" r="{pr}" fill="{c["body"]}" '
            f'fill-opacity="{0.9 - 0.13 * i:.2f}" stroke="{INK}" stroke-width="3.5"/>'
            f'<circle cx="{x - pr // 3:.0f}" cy="{py - pr // 3}" r="{max(4, pr // 3)}" '
            f'fill="{c["accent"]}" fill-opacity="0.7"/>'
        )
    parts.append(
        f'<ellipse cx="100" cy="186" rx="40" ry="7" fill="{INK}" fill-opacity="0.15"/>'
    )
    return "".join(parts)


# ── Airship (R6-E GAP, parametric) ────────────────────────────────────────
# The registry already has a fixed airship fragment; this painter adds
# the parameterised form (variant + palette) stream B can vary. The
# envelope fills the box width; gondola, fins, struts and propeller
# stay attached at every variant. Params: variant
# "dirigible"/"balloon", palette (brass/red/teal).

def paint_airship(params=None) -> str:
    params = params or {}
    c = _colours("airship", params)
    variant = _choice(params, "variant", ("dirigible", "balloon"), "dirigible")
    if variant == "balloon":
        envelope = (
            f'<ellipse cx="100" cy="76" rx="66" ry="44" fill="{c["body"]}" stroke="{INK}" stroke-width="6"/>'
            f'<path d="M40,66 Q100,44 160,66" fill="none" stroke="{c["trim"]}" stroke-width="5"/>'
            f'<path d="M38,88 Q100,66 162,88" fill="none" stroke="{c["trim"]}" stroke-width="5"/>'
            f'<ellipse cx="78" cy="58" rx="20" ry="10" fill="{c["accent"]}" fill-opacity="0.8"/>'
        )
        gondola_y = 138
    else:
        envelope = (
            f'<ellipse cx="100" cy="70" rx="82" ry="30" fill="{c["body"]}" stroke="{INK}" stroke-width="6"/>'
            f'<path d="M24,64 Q100,44 176,64" fill="none" stroke="{c["trim"]}" stroke-width="5"/>'
            f'<path d="M24,78 Q100,58 176,78" fill="none" stroke="{c["trim"]}" stroke-width="5"/>'
            f'<polygon points="176,60 194,70 176,80" fill="{c["accent"]}" stroke="{INK}" stroke-width="4" stroke-linejoin="round"/>'
            f'<polygon points="168,92 182,112 158,100" fill="{c["trim"]}" stroke="{INK}" stroke-width="4" stroke-linejoin="round"/>'
            f'<ellipse cx="70" cy="58" rx="18" ry="9" fill="{c["accent"]}" fill-opacity="0.85"/>'
        )
        gondola_y = 118
    return (
        envelope +
        f'<line x1="84" y1="{gondola_y - 14}" x2="84" y2="{gondola_y}" stroke="{INK}" stroke-width="3"/>'
        f'<line x1="116" y1="{gondola_y - 14}" x2="116" y2="{gondola_y}" stroke="{INK}" stroke-width="3"/>'
        f'<rect x="72" y="{gondola_y}" width="56" height="30" rx="8" fill="{c["trim"]}" stroke="{INK}" stroke-width="5"/>'
        f'<rect x="80" y="{gondola_y + 7}" width="12" height="12" fill="{c["accent"]}" stroke="{INK}" stroke-width="2.5"/>'
        f'<rect x="108" y="{gondola_y + 7}" width="12" height="12" fill="{c["accent"]}" stroke="{INK}" stroke-width="2.5"/>'
        f'<circle cx="142" cy="{gondola_y + 14}" r="10" fill="none" stroke="{INK}" stroke-width="3"/>'
        f'<line x1="142" y1="{gondola_y + 2}" x2="142" y2="{gondola_y + 26}" stroke="{INK}" stroke-width="3" stroke-linecap="round"/>'
        f'<line x1="130" y1="{gondola_y + 14}" x2="154" y2="{gondola_y + 14}" stroke="{INK}" stroke-width="3" stroke-linecap="round"/>'
    )


# ── Car / brick storefront (DRAWPATH-B GAP) ─────────────────────────────────
# Side-view car filling the box width, wheels + windows large enough
# to read at frame scale; brick storefront filling the box, brick
# courses above a large shop window with shattered glass. Params:
# variant ("sedan"/"hatchback" for the car, "awning"/"plain" for
# the storefront), palette, direction ("east"/"west" for the car).
# Glass / tyre / crack colours stay fixed inside the painters.

def paint_car(params=None) -> str:
    params = params or {}
    c = _colours("car", params)
    variant = _choice(params, "variant", ("sedan", "hatchback"), "sedan")
    direction = _choice(params, "direction", ("east", "west"), "east")
    if variant == "hatchback":
        cabin = (
            f'<polygon points="48,122 62,90 142,90 156,122" fill="{c["body"]}" stroke="{INK}" stroke-width="5" stroke-linejoin="round"/>'
            f'<polygon points="66,118 74,96 108,96 108,118" fill="#bfdbfe" stroke="{INK}" stroke-width="3.5" stroke-linejoin="round"/>'
            f'<polygon points="114,96 138,96 148,118 114,118" fill="#bfdbfe" stroke="{INK}" stroke-width="3.5" stroke-linejoin="round"/>'
        )
    else:
        cabin = (
            f'<polygon points="60,122 72,90 128,90 140,122" fill="{c["body"]}" stroke="{INK}" stroke-width="5" stroke-linejoin="round"/>'
            f'<polygon points="76,118 83,96 100,96 100,118" fill="#bfdbfe" stroke="{INK}" stroke-width="3.5" stroke-linejoin="round"/>'
            f'<polygon points="106,96 122,96 130,118 106,118" fill="#bfdbfe" stroke="{INK}" stroke-width="3.5" stroke-linejoin="round"/>'
        )
    body = (
        f'<ellipse cx="100" cy="188" rx="88" ry="7" fill="{INK}" fill-opacity="0.18"/>'
        f'<path d="M14,158 Q14,122 34,120 L166,120 Q186,122 186,142 L186,154 Q186,164 174,164 L26,164 Q14,164 14,154 Z" '
        f'fill="{c["body"]}" stroke="{INK}" stroke-width="5" stroke-linejoin="round"/>'
        + cabin +
        f'<line x1="104" y1="122" x2="104" y2="162" stroke="{INK}" stroke-width="3"/>'
        f'<rect x="112" y="132" width="12" height="5" rx="2.5" fill="{INK}"/>'
        f'<circle cx="182" cy="138" r="7" fill="#fde047" stroke="{INK}" stroke-width="3"/>'
        f'<rect x="16" y="132" width="8" height="12" rx="3" fill="#dc2626" stroke="{INK}" stroke-width="3"/>'
        f'<line x1="20" y1="122" x2="180" y2="122" stroke="{c["trim"]}" stroke-width="3"/>'
    )
    wheels = ""
    for wx in (52, 148):
        wheels += (
            f'<circle cx="{wx}" cy="166" r="19" fill="#1f2937" stroke="{INK}" stroke-width="5"/>'
            f'<circle cx="{wx}" cy="166" r="8" fill="{c["accent"]}" stroke="{INK}" stroke-width="3"/>'
            f'<circle cx="{wx}" cy="166" r="2.5" fill="{INK}"/>'
        )
    inner = body + wheels
    if direction == "west":
        return f'<g transform="translate(200,0) scale(-1,1)">{inner}</g>'
    return inner


def paint_brick_storefront(params=None) -> str:
    params = params or {}
    c = _colours("brick_storefront", params)
    variant = _choice(params, "variant", ("awning", "plain"), "awning")
    # Brick courses above the shopfront: staggered joints, fixed rows.
    courses = ""
    for row, y in enumerate((58, 74, 90)):
        courses += f'<line x1="10" y1="{y}" x2="190" y2="{y}" stroke="{INK}" stroke-width="2.5"/>'
        off = 24 if row % 2 else 0
        for jx in range(34 + off, 190, 48):
            courses += f'<line x1="{jx}" y1="{y - 16}" x2="{jx}" y2="{y}" stroke="{INK}" stroke-width="2.5"/>'
    top = (
        f'<rect x="10" y="16" width="180" height="176" fill="{c["body"]}" stroke="{INK}" stroke-width="5"/>'
        f'<rect x="10" y="16" width="180" height="30" fill="{c["trim"]}" stroke="{INK}" stroke-width="4"/>'
        f'<rect x="34" y="24" width="132" height="14" rx="7" fill="{c["accent"]}" stroke="{INK}" stroke-width="3"/>'
        f'<line x1="10" y1="46" x2="190" y2="46" stroke="{INK}" stroke-width="3"/>'
        + courses +
        f'<line x1="10" y1="102" x2="190" y2="102" stroke="{INK}" stroke-width="3.5"/>'
    )
    if variant == "awning":
        stripes = ""
        for i, x0 in enumerate(range(22, 130, 18)):
            fill = c["accent"] if i % 2 == 0 else c["trim"]
            stripes += (f'<polygon points="{x0},104 {x0 + 18},104 {x0 + 15},122 {x0 + 3},122" '
                        f'fill="{fill}" stroke="{INK}" stroke-width="2.5" stroke-linejoin="round"/>')
        top += stripes
        win_y0 = 124
    else:
        win_y0 = 110
    # Large shop window with shattered glass: mullion cross + a
    # crack star with radiating jagged lines and loose shards.
    window = (
        f'<rect x="22" y="{win_y0}" width="106" height="52" fill="#bfdbfe" stroke="{INK}" stroke-width="5"/>'
        f'<line x1="75" y1="{win_y0}" x2="75" y2="{win_y0 + 52}" stroke="{INK}" stroke-width="3"/>'
        f'<line x1="22" y1="{win_y0 + 26}" x2="128" y2="{win_y0 + 26}" stroke="{INK}" stroke-width="3"/>'
        f'<polyline points="75,{win_y0 + 26} 58,{win_y0 + 12} 48,{win_y0 + 4}" fill="none" stroke="#ffffff" stroke-width="3" stroke-linecap="round"/>'
        f'<polyline points="75,{win_y0 + 26} 94,{win_y0 + 10} 106,{win_y0 + 2}" fill="none" stroke="#ffffff" stroke-width="3" stroke-linecap="round"/>'
        f'<polyline points="75,{win_y0 + 26} 60,{win_y0 + 42} 52,{win_y0 + 50}" fill="none" stroke="#ffffff" stroke-width="3" stroke-linecap="round"/>'
        f'<polyline points="75,{win_y0 + 26} 96,{win_y0 + 40} 108,{win_y0 + 48}" fill="none" stroke="#ffffff" stroke-width="3" stroke-linecap="round"/>'
        f'<circle cx="75" cy="{win_y0 + 26}" r="5" fill="#ffffff" stroke="{INK}" stroke-width="2"/>'
        f'<polygon points="100,{win_y0 + 34} 112,{win_y0 + 30} 108,{win_y0 + 44}" fill="#dbeafe" stroke="{INK}" stroke-width="2" stroke-linejoin="round"/>'
    )
    door = (
        f'<rect x="138" y="104" width="40" height="86" fill="{c["trim"]}" stroke="{INK}" stroke-width="5"/>'
        f'<rect x="144" y="112" width="28" height="34" fill="#bfdbfe" stroke="{INK}" stroke-width="3"/>'
        f'<polyline points="144,129 158,120 172,129" fill="none" stroke="#ffffff" stroke-width="2.5" stroke-linecap="round"/>'
        f'<circle cx="142" cy="156" r="3.5" fill="{c["accent"]}" stroke="{INK}" stroke-width="2"/>'
        f'<rect x="10" y="176" width="180" height="14" fill="{c["trim"]}" stroke="{INK}" stroke-width="3.5"/>'
    )
    return top + window + door


# ── Dispatcher ────────────────────────────────────────────────────────────

_PAINTERS = {
    "tower": paint_tower,
    "clock_tower": lambda p=None: paint_tower({**(p or {}), "variant": "clock",
                                               "palette": (p or {}).get("palette") or "stone"}),
    "stone_tower": lambda p=None: paint_tower({**(p or {}), "variant": "flat",
                                               "palette": (p or {}).get("palette") or "stone"}),
    "cloud_tower": lambda p=None: paint_tower({**(p or {}), "variant": "spire",
                                               "palette": (p or {}).get("palette") or "cloud"}),
    "robot": paint_robot,
    "monster": paint_monster,
    "bridge": paint_bridge,
    "stone_bridge": lambda p=None: paint_bridge({**(p or {}), "variant": "stone"}),
    "wooden_bridge": lambda p=None: paint_bridge({**(p or {}), "variant": "wood"}),
    "cloud_bridge": lambda p=None: paint_bridge({**(p or {}), "variant": "cloud"}),
    "castle": paint_castle,
    "cloud_castle": lambda p=None: paint_castle({**(p or {}), "variant": "cloud"}),
    "sun": lambda p=None: paint_sun({**(p or {}), "variant": "day"}),
    "sunset_sun": lambda p=None: paint_sun({**(p or {}), "variant": "sunset",
                                           "palette": (p or {}).get("palette") or "sunset"}),
    "herd": paint_herd,
    "flock": lambda p=None: paint_herd({**(p or {}), "member": "bird",
                                        "formation": (p or {}).get("formation") or "arc"}),
    "lake": paint_lake,
    "cliff": paint_cliff,
    # R6-E GAP families (record source: painter:<family>).
    "rubble": paint_rubble,
    "debris": paint_rubble,
    "cracked_ground": paint_cracked_ground,
    "cracked_sidewalk": lambda p=None: paint_cracked_ground(
        {**(p or {}), "variant": (p or {}).get("variant") or "lifted"}),
    "layered_clouds": paint_layered_clouds,
    "clouds": paint_layered_clouds,
    "speed_streaks": paint_speed_streaks,
    "speed_lines": paint_speed_streaks,
    "dust_burst": paint_dust_burst,
    "fire_hydrant": paint_fire_hydrant,
    "hydrant_spray": paint_fire_hydrant,
    "smoke": paint_smoke,
    "smoke_plume": lambda p=None: paint_smoke({**(p or {}), "variant": "plume"}),
    "tire_smoke": lambda p=None: paint_smoke({**(p or {}), "variant": "tire"}),
    "airship": paint_airship,
    # DRAWPATH-B GAP families (golden S02): car / brick storefront.
    "car": paint_car,
    "brick_storefront": paint_brick_storefront,
}

PAINTER_CANONICALS = frozenset(_PAINTERS)


def paint_object(canonical: str, params=None) -> str:
    """SVG fragment for one canonical object, or "" when unknown.

    Parameters are validated inside each painter; an unknown
    canonical or a bad parameter never raises — it draws the
    family default, or nothing when the family does not exist.
    """
    fn = _PAINTERS.get(str(canonical or "").strip().lower())
    if fn is None:
        return ""
    try:
        return fn(params if isinstance(params, dict) else None)
    except Exception:
        return ""
