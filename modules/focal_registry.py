"""
focal_registry.py — hand-drawn SVG fragments for the most frequent
focal-prop queries, consulted BEFORE the Iconify fallback.

Why: Iconify is an external icon library reached over the network, and
its icons are generic pictograms. The queries below recur in every
episode (counted from the QA/fidelity episode JSONs + the offline
recipe rules in world_composer.py), so they get deterministic,
cartoon-style fragments drawn in the repo's own ink-and-flat-colour
style, in a 200x200 local box centred on (100, 100).

``resolve_focal_fragment`` returns (svg, source) with source in
("hand_drawn", "iconify"): probes can tell which path rendered a prop.
The Iconify fallback is called through the ``scene_architect`` module
attribute at call time (never a bound import), so existing monkeypatch
harnesses that stub ``embed_iconify_into_svg`` keep working for
fallback queries, and the registry never pretends an iconified query
was hand-drawn.

Pure drawing code + one lazy import: no repo import cycles.
"""

import re

INK = "#141724"

# ── Query canonicalisation ────────────────────────────────────────────────
# Focal queries arrive as "treasure chest", "treasure_chest", "chest",
# "Treasure Chest", ... — all name the same object.

_QUERY_ALIASES = {
    "treasure chest": "treasure_chest",
    "treasure_chest": "treasure_chest",
    "chest": "treasure_chest",
    "ghost ship": "ghost_ship",
    "ghost_ship": "ghost_ship",
    "pirate ship": "ghost_ship",
    "pirate_ship": "ghost_ship",
    "palm tree": "palm_tree",
    "palm_tree": "palm_tree",
    "palm": "palm_tree",
    "skull": "skull",
    "skull danger": "skull",
    "anchor": "anchor",
    "barrel": "barrel",
    "compass": "compass",
    "treasure map": "treasure_map",
    "treasure_map": "treasure_map",
    "torn map": "treasure_map",
    "torn_map": "treasure_map",
    "map": "treasure_map",
    "crystal": "crystal",
    "time crystal": "crystal",
    "fire crystal": "crystal",
    "sword": "sword",
    "fire sword": "sword",
    "blade": "sword",
    "crown": "crown",
    "key": "key",
    "torch": "torch",
    "bookshelf": "bookshelf",
    "bookshelves": "bookshelf",
    "bookcase": "bookshelf",
    "window": "window",
    "clock": "clock",
    "alarm clock": "clock",
    "gear": "gear",
    "gears": "gear",
    "shield": "shield",
    "rock": "rock",
    "stone": "rock",
    "stones": "rock",
    "gold coins": "gold_coins",
    "gold_coins": "gold_coins",
    "coins": "gold_coins",
    "coin": "gold_coins",
    "gold bars": "gold_bars",
    "gold_bars": "gold_bars",
    "gold bar": "gold_bars",
    "bullion": "gold_bars",
    "cannon": "cannon",
}


def _norm_query(query: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(query or "").lower()).strip()


def canonical_query(query: str) -> str:
    """Canonical registry key for a focal query ("" when unrecognised)."""
    q = _norm_query(query)
    if q in _QUERY_ALIASES:
        return _QUERY_ALIASES[q]
    # Single-word queries that are themselves a registry key.
    if " " not in q and q in _FRAGMENTS:
        return q
    return ""


# ── Hand-drawn fragments (200x200 local box, centre 100,100) ─────────────
# Every fragment is drawn in the same ink-outlined flat style as the
# existing _hero_fragment / _svg_arch_module drawings.

def _chest() -> str:
    return (
        f'<rect x="30" y="82" width="140" height="72" rx="10" fill="#92400e" stroke="{INK}" stroke-width="6"/>'
        f'<path d="M30,92 Q100,28 170,92 L170,108 L30,108 Z" fill="#b45309" stroke="{INK}" stroke-width="6"/>'
        f'<rect x="30" y="104" width="140" height="12" fill="#78350f" stroke="{INK}" stroke-width="3"/>'
        f'<rect x="88" y="100" width="24" height="30" rx="6" fill="#facc15" stroke="{INK}" stroke-width="4"/>'
        f'<circle cx="100" cy="112" r="5" fill="{INK}"/>'
        f'<circle cx="52" cy="132" r="7" fill="#fde047"/><circle cx="148" cy="132" r="7" fill="#fde047"/>'
    )


def _ship() -> str:
    return (
        f'<path d="M28,118 L172,118 L152,158 Q100,172 48,158 Z" fill="#78350f" stroke="{INK}" stroke-width="6" stroke-linejoin="round"/>'
        f'<rect x="96" y="30" width="8" height="92" fill="#451a03" stroke="{INK}" stroke-width="3"/>'
        f'<path d="M104,38 Q150,58 146,100 Q120,88 104,96 Z" fill="#f1f5f9" stroke="{INK}" stroke-width="5" stroke-linejoin="round"/>'
        f'<path d="M96,48 Q66,62 68,94 Q88,84 96,90 Z" fill="#e2e8f0" stroke="{INK}" stroke-width="5" stroke-linejoin="round"/>'
        f'<polygon points="104,30 128,36 104,44" fill="#dc2626" stroke="{INK}" stroke-width="3" stroke-linejoin="round"/>'
        f'<circle cx="66" cy="132" r="6" fill="#451a03"/><circle cx="100" cy="136" r="6" fill="#451a03"/><circle cx="134" cy="132" r="6" fill="#451a03"/>'
        f'<path d="M14,172 q18,-10 36,0 t36,0 t36,0 t36,0" fill="none" stroke="#38bdf8" stroke-width="5" stroke-linecap="round"/>'
    )


def _palm() -> str:
    fronds = ""
    for k, (dx, dy, rot) in enumerate(((-52, -34, -38), (-18, -52, -12), (20, -52, 12), (54, -32, 40), (0, -20, 0))):
        fronds += (f'<ellipse cx="{100 + dx}" cy="{86 + dy}" rx="42" ry="13" fill="#22c55e" stroke="{INK}" '
                   f'stroke-width="4" transform="rotate({rot} {100 + dx} {86 + dy})"/>')
    return (
        f'<path d="M96,170 Q92,120 102,66" fill="none" stroke="#78350f" stroke-width="14" stroke-linecap="round"/>'
        f'<path d="M96,170 Q92,120 102,66" fill="none" stroke="{INK}" stroke-width="18" stroke-linecap="round" stroke-opacity="0.25"/>'
        + fronds +
        f'<circle cx="92" cy="70" r="9" fill="#78350f" stroke="{INK}" stroke-width="3"/>'
        f'<circle cx="110" cy="72" r="9" fill="#78350f" stroke="{INK}" stroke-width="3"/>'
        f'<path d="M78,178 Q100,168 122,178" fill="none" stroke="#d97706" stroke-width="6" stroke-linecap="round"/>'
    )


def _skull() -> str:
    return (
        f'<ellipse cx="100" cy="82" rx="58" ry="54" fill="#f8fafc" stroke="{INK}" stroke-width="6"/>'
        f'<rect x="72" y="118" width="56" height="34" rx="10" fill="#f8fafc" stroke="{INK}" stroke-width="6"/>'
        f'<ellipse cx="78" cy="80" rx="15" ry="18" fill="{INK}"/>'
        f'<ellipse cx="122" cy="80" rx="15" ry="18" fill="{INK}"/>'
        f'<polygon points="100,96 92,112 108,112" fill="{INK}"/>'
        f'<line x1="86" y1="122" x2="86" y2="148" stroke="{INK}" stroke-width="4"/>'
        f'<line x1="100" y1="122" x2="100" y2="148" stroke="{INK}" stroke-width="4"/>'
        f'<line x1="114" y1="122" x2="114" y2="148" stroke="{INK}" stroke-width="4"/>'
        f'<path d="M52,52 Q58,30 74,34" fill="none" stroke="#94a3b8" stroke-width="5" stroke-linecap="round"/>'
    )


def _anchor() -> str:
    return (
        f'<circle cx="100" cy="34" r="14" fill="none" stroke="{INK}" stroke-width="7"/>'
        f'<rect x="95" y="46" width="10" height="96" fill="#475569" stroke="{INK}" stroke-width="4"/>'
        f'<rect x="58" y="66" width="84" height="12" rx="6" fill="#475569" stroke="{INK}" stroke-width="4"/>'
        f'<path d="M40,112 Q44,158 100,164 Q156,158 160,112 L142,108 Q138,140 100,144 Q62,140 58,108 Z" fill="#64748b" stroke="{INK}" stroke-width="5" stroke-linejoin="round"/>'
        f'<polygon points="40,112 28,96 52,100" fill="#64748b" stroke="{INK}" stroke-width="4" stroke-linejoin="round"/>'
        f'<polygon points="160,112 172,96 148,100" fill="#64748b" stroke="{INK}" stroke-width="4" stroke-linejoin="round"/>'
    )


def _barrel() -> str:
    return (
        f'<path d="M58,40 L142,40 Q156,100 142,160 L58,160 Q44,100 58,40 Z" fill="#92400e" stroke="{INK}" stroke-width="6" stroke-linejoin="round"/>'
        f'<ellipse cx="100" cy="40" rx="42" ry="12" fill="#b45309" stroke="{INK}" stroke-width="5"/>'
        f'<rect x="48" y="62" width="104" height="12" fill="#334155" stroke="{INK}" stroke-width="4"/>'
        f'<rect x="46" y="126" width="108" height="12" fill="#334155" stroke="{INK}" stroke-width="4"/>'
        f'<line x1="78" y1="46" x2="78" y2="156" stroke="{INK}" stroke-width="3" stroke-opacity="0.35"/>'
        f'<line x1="122" y1="46" x2="122" y2="156" stroke="{INK}" stroke-width="3" stroke-opacity="0.35"/>'
    )


def _compass() -> str:
    return (
        f'<circle cx="100" cy="100" r="66" fill="#f59e0b" stroke="{INK}" stroke-width="6"/>'
        f'<circle cx="100" cy="100" r="50" fill="#fef3c7" stroke="{INK}" stroke-width="4"/>'
        f'<polygon points="100,52 110,100 100,148 90,100" fill="#dc2626" stroke="{INK}" stroke-width="4" stroke-linejoin="round"/>'
        f'<polygon points="100,62 106,100 100,138 94,100" fill="#f8fafc"/>'
        f'<circle cx="100" cy="100" r="8" fill="{INK}"/>'
        f'<text x="100" y="42" text-anchor="middle" font-family="sans-serif" font-weight="800" font-size="20" fill="{INK}">N</text>'
    )


def _treasure_map() -> str:
    return (
        f'<polygon points="34,44 166,34 172,158 28,168" fill="#fde68a" stroke="{INK}" stroke-width="5" stroke-linejoin="round"/>'
        f'<path d="M48,64 Q80,84 76,110 T118,140" fill="none" stroke="#92400e" stroke-width="5" stroke-dasharray="12 8" stroke-linecap="round"/>'
        f'<polyline points="118,128 146,156 118,156 146,128" fill="none" stroke="#dc2626" stroke-width="7" stroke-linecap="round"/>'
        f'<circle cx="56" cy="60" r="10" fill="none" stroke="#92400e" stroke-width="4"/>'
        f'<path d="M150,150 l14,-8 -4,14 Z" fill="#92400e"/>'
    )


def _crystal() -> str:
    return (
        f'<polygon points="100,26 140,96 118,168 82,168 60,96" fill="#22d3ee" stroke="{INK}" stroke-width="6" stroke-linejoin="round"/>'
        f'<polygon points="100,26 140,96 100,110 60,96" fill="#a5f3fc" stroke="{INK}" stroke-width="3" stroke-linejoin="round"/>'
        f'<polygon points="52,80 74,118 58,166 40,140" fill="#0ea5e9" stroke="{INK}" stroke-width="5" stroke-linejoin="round"/>'
        f'<polygon points="148,80 162,140 142,166 126,118" fill="#0284c7" stroke="{INK}" stroke-width="5" stroke-linejoin="round"/>'
        f'<circle cx="100" cy="112" r="10" fill="#ffffff" fill-opacity="0.85"/>'
    )


def _sword() -> str:
    return (
        f'<polygon points="128,26 142,40 78,138 64,124" fill="#e2e8f0" stroke="{INK}" stroke-width="5" stroke-linejoin="round"/>'
        f'<line x1="126" y1="34" x2="72" y2="128" stroke="#ffffff" stroke-width="4"/>'
        f'<rect x="44" y="118" width="52" height="14" rx="7" fill="#f59e0b" stroke="{INK}" stroke-width="4" transform="rotate(-45 70 125)"/>'
        f'<rect x="52" y="132" width="12" height="34" rx="6" fill="#451a03" stroke="{INK}" stroke-width="4" transform="rotate(-45 58 149)"/>'
        f'<circle cx="46" cy="164" r="9" fill="#f59e0b" stroke="{INK}" stroke-width="4"/>'
    )


def _crown() -> str:
    return (
        f'<polygon points="44,148 40,64 72,104 100,52 128,104 160,64 156,148" fill="#facc15" stroke="{INK}" stroke-width="6" stroke-linejoin="round"/>'
        f'<rect x="44" y="148" width="112" height="16" rx="6" fill="#eab308" stroke="{INK}" stroke-width="4"/>'
        f'<circle cx="100" cy="126" r="11" fill="#dc2626" stroke="{INK}" stroke-width="4"/>'
        f'<circle cx="68" cy="128" r="7" fill="#22d3ee" stroke="{INK}" stroke-width="3"/>'
        f'<circle cx="132" cy="128" r="7" fill="#22d3ee" stroke="{INK}" stroke-width="3"/>'
        f'<circle cx="100" cy="52" r="7" fill="#f8fafc" stroke="{INK}" stroke-width="3"/>'
    )


def _key() -> str:
    return (
        f'<circle cx="62" cy="66" r="30" fill="none" stroke="#facc15" stroke-width="13"/>'
        f'<circle cx="62" cy="66" r="30" fill="none" stroke="{INK}" stroke-width="4"/>'
        f'<rect x="84" y="88" width="86" height="16" rx="8" fill="#facc15" stroke="{INK}" stroke-width="4" transform="rotate(45 127 96)"/>'
        f'<rect x="140" y="132" width="12" height="26" fill="#facc15" stroke="{INK}" stroke-width="4"/>'
        f'<rect x="158" y="126" width="12" height="20" fill="#facc15" stroke="{INK}" stroke-width="4"/>'
    )


def _torch() -> str:
    return (
        f'<circle cx="100" cy="62" r="34" fill="#fb923c" fill-opacity="0.20"/>'
        f'<path d="M100,22 Q128,58 100,84 Q72,58 100,22 Z" fill="#f97316" stroke="{INK}" stroke-width="5" stroke-linejoin="round"/>'
        f'<path d="M100,44 Q114,62 100,76 Q86,62 100,44 Z" fill="#fde047"/>'
        f'<rect x="90" y="84" width="20" height="52" rx="8" fill="#78350f" stroke="{INK}" stroke-width="4"/>'
        f'<rect x="78" y="132" width="44" height="14" rx="7" fill="#92400e" stroke="{INK}" stroke-width="4"/>'
        f'<rect x="84" y="146" width="32" height="22" rx="6" fill="#451a03" stroke="{INK}" stroke-width="4"/>'
    )


def _bookshelf() -> str:
    books = ""
    cols = ("#dc2626", "#2563eb", "#16a34a", "#eab308", "#7c3aed", "#ea580c")
    for row in range(3):
        y0 = 44 + row * 44
        for k in range(5):
            bx = 44 + k * 24
            books += (f'<rect x="{bx}" y="{y0}" width="18" height="34" fill="{cols[(row * 5 + k) % len(cols)]}" '
                      f'stroke="{INK}" stroke-width="3"/>')
    return (
        f'<rect x="32" y="30" width="136" height="140" rx="6" fill="#78350f" stroke="{INK}" stroke-width="6"/>'
        + books +
        f'<line x1="32" y1="82" x2="168" y2="82" stroke="{INK}" stroke-width="5"/>'
        f'<line x1="32" y1="126" x2="168" y2="126" stroke="{INK}" stroke-width="5"/>'
    )


def _window() -> str:
    return (
        f'<rect x="48" y="36" width="104" height="128" rx="8" fill="#7dd3fc" stroke="{INK}" stroke-width="6"/>'
        f'<line x1="100" y1="36" x2="100" y2="164" stroke="{INK}" stroke-width="5"/>'
        f'<line x1="48" y1="100" x2="152" y2="100" stroke="{INK}" stroke-width="5"/>'
        f'<circle cx="128" cy="58" r="12" fill="#fef9c3" stroke="{INK}" stroke-width="3"/>'
        f'<path d="M58,146 q14,-12 28,0 t28,0" fill="none" stroke="#e0f2fe" stroke-width="5" stroke-linecap="round"/>'
        f'<rect x="38" y="164" width="124" height="12" rx="6" fill="#92400e" stroke="{INK}" stroke-width="4"/>'
    )


def _clock() -> str:
    ticks = ""
    for k in range(12):
        import math
        ang = math.radians(k * 30)
        x1, y1 = 100 + 52 * math.sin(ang), 100 - 52 * math.cos(ang)
        x2, y2 = 100 + 44 * math.sin(ang), 100 - 44 * math.cos(ang)
        ticks += f'<line x1="{x1:.0f}" y1="{y1:.0f}" x2="{x2:.0f}" y2="{y2:.0f}" stroke="{INK}" stroke-width="4" stroke-linecap="round"/>'
    return (
        f'<circle cx="100" cy="100" r="64" fill="#fef3c7" stroke="{INK}" stroke-width="6"/>'
        f'<circle cx="100" cy="100" r="54" fill="#ffffff" stroke="{INK}" stroke-width="3"/>'
        + ticks +
        f'<line x1="100" y1="100" x2="100" y2="62" stroke="{INK}" stroke-width="6" stroke-linecap="round"/>'
        f'<line x1="100" y1="100" x2="130" y2="108" stroke="{INK}" stroke-width="6" stroke-linecap="round"/>'
        f'<circle cx="100" cy="100" r="7" fill="#dc2626" stroke="{INK}" stroke-width="3"/>'
        f'<circle cx="100" cy="34" r="6" fill="#f59e0b" stroke="{INK}" stroke-width="3"/>'
    )


def _gear() -> str:
    teeth = ""
    for k in range(8):
        import math
        ang = math.radians(k * 45)
        tx, ty = 100 + 58 * math.cos(ang), 100 + 58 * math.sin(ang)
        teeth += (f'<rect x="{tx - 13:.0f}" y="{ty - 13:.0f}" width="26" height="26" fill="#b45309" '
                  f'stroke="{INK}" stroke-width="3" transform="rotate({k * 45} {tx:.0f} {ty:.0f})"/>')
    return (
        teeth +
        f'<circle cx="100" cy="100" r="46" fill="#f59e0b" stroke="{INK}" stroke-width="6"/>'
        f'<circle cx="100" cy="100" r="18" fill="#fef3c7" stroke="{INK}" stroke-width="4"/>'
        f'<circle cx="100" cy="100" r="6" fill="{INK}"/>'
    )


def _shield() -> str:
    return (
        f'<path d="M100,30 L158,50 L158,104 Q158,148 100,174 Q42,148 42,104 L42,50 Z" fill="#2563eb" stroke="{INK}" stroke-width="6" stroke-linejoin="round"/>'
        f'<path d="M100,48 L140,62 L140,102 Q140,134 100,154 Q60,134 60,102 L60,62 Z" fill="#dbeafe" stroke="{INK}" stroke-width="3"/>'
        f'<rect x="92" y="58" width="16" height="80" fill="#dc2626"/>'
        f'<rect x="66" y="86" width="68" height="16" fill="#dc2626"/>'
        f'<circle cx="100" cy="94" r="9" fill="#facc15" stroke="{INK}" stroke-width="3"/>'
    )


def _rock() -> str:
    return (
        f'<polygon points="40,150 52,88 92,52 140,62 166,108 152,152" fill="#94a3b8" stroke="{INK}" stroke-width="6" stroke-linejoin="round"/>'
        f'<polyline points="52,88 96,104 140,62" fill="none" stroke="{INK}" stroke-width="4"/>'
        f'<polyline points="96,104 104,152" fill="none" stroke="{INK}" stroke-width="4"/>'
        f'<polygon points="52,88 92,52 96,104" fill="#cbd5e1"/>'
    )


def _gold_coins() -> str:
    coins = ""
    for row, (cy, n) in enumerate(((140, 3), (112, 3), (84, 2))):
        for k in range(n):
            cx = 100 + (k - (n - 1) / 2) * 44
            coins += (f'<ellipse cx="{cx:.0f}" cy="{cy}" rx="22" ry="13" fill="#facc15" stroke="{INK}" stroke-width="4"/>'
                      f'<ellipse cx="{cx:.0f}" cy="{cy}" rx="11" ry="6" fill="none" stroke="#a16207" stroke-width="3"/>')
    return coins + f'<ellipse cx="100" cy="58" rx="22" ry="13" fill="#fde047" stroke="{INK}" stroke-width="4"/>'


def _gold_bars() -> str:
    bars = ""
    for row, (cy, xs) in enumerate(((128, (58, 102)), (92, (80,)))):
        for bx in xs:
            bars += (f'<polygon points="{bx},{cy} {bx + 14},{cy - 26} {bx + 52},{cy - 26} {bx + 66},{cy}" '
                     f'fill="#f59e0b" stroke="{INK}" stroke-width="5" stroke-linejoin="round"/>'
                     f'<polygon points="{bx + 14},{cy - 26} {bx + 52},{cy - 26} {bx + 44},{cy - 16} {bx + 22},{cy - 16}" fill="#fde047"/>')
    return bars


def _cannon() -> str:
    return (
        f'<polygon points="52,84 150,58 156,84 58,108" fill="#334155" stroke="{INK}" stroke-width="6" stroke-linejoin="round"/>'
        f'<ellipse cx="152" cy="71" rx="12" ry="14" fill="#1e293b" stroke="{INK}" stroke-width="4"/>'
        f'<rect x="56" y="104" width="88" height="16" rx="8" fill="#78350f" stroke="{INK}" stroke-width="4"/>'
        f'<circle cx="76" cy="140" r="26" fill="#92400e" stroke="{INK}" stroke-width="5"/>'
        f'<circle cx="76" cy="140" r="9" fill="#451a03"/>'
        f'<circle cx="132" cy="140" r="26" fill="#92400e" stroke="{INK}" stroke-width="5"/>'
        f'<circle cx="132" cy="140" r="9" fill="#451a03"/>'
        f'<circle cx="168" cy="52" r="8" fill="#94a3b8" stroke="{INK}" stroke-width="3"/>'
    )


_FRAGMENTS = {
    "treasure_chest": _chest,
    "ghost_ship": _ship,
    "palm_tree": _palm,
    "skull": _skull,
    "anchor": _anchor,
    "barrel": _barrel,
    "compass": _compass,
    "treasure_map": _treasure_map,
    "crystal": _crystal,
    "sword": _sword,
    "crown": _crown,
    "key": _key,
    "torch": _torch,
    "bookshelf": _bookshelf,
    "window": _window,
    "clock": _clock,
    "gear": _gear,
    "shield": _shield,
    "rock": _rock,
    "gold_coins": _gold_coins,
    "gold_bars": _gold_bars,
    "cannon": _cannon,
}

HAND_DRAWN_QUERIES = frozenset(_FRAGMENTS)


def _wrap(canonical: str, inner: str, cx: float, cy: float, size_px: float,
          rot_deg: float = 0.0, flip_x: bool = False, plan: bool = False) -> str:
    k = max(8.0, float(size_px)) / 200.0
    sx = -k if flip_x else k
    marker = "data-plan-focal" if plan else "data-focal"
    return (
        f'<g {marker}="{canonical}" data-focal-source="hand_drawn" '
        f'transform="translate({cx:.1f},{cy:.1f}) rotate({float(rot_deg):.1f}) scale({sx:.4f},{k:.4f}) translate(-100,-100)">'
        f"{inner}</g>"
    )


def resolve_focal_fragment(query: str, x_norm: float, y_norm: float,
                           size_px: float = 220.0, rot_deg: float = 0.0,
                           flip_x: bool = False, embed_fn=None) -> tuple[str, str]:
    """Return (svg_group, source) for one focal prop.

    Registry first; Iconify only when the registry has no fragment for
    the query. ``embed_fn`` overrides the Iconify call (the compile
    path passes the call-time ``scene_architect`` attribute so
    monkeypatch harnesses keep intercepting fallback queries).
    """
    canonical = canonical_query(query)
    cx = max(0.0, min(1.0, float(x_norm))) * 1080.0
    cy = max(0.0, min(1.0, float(y_norm))) * 1920.0
    if canonical and canonical in _FRAGMENTS:
        return _wrap(canonical, _FRAGMENTS[canonical](), cx, cy, size_px, rot_deg, flip_x), "hand_drawn"
    if embed_fn is None:
        from modules import scene_architect as _sa
        embed_fn = _sa.embed_iconify_into_svg
    svg = embed_fn(str(query), x_norm, y_norm, size_px=size_px, rot_deg=rot_deg, flip_x=flip_x)
    return svg or "", "iconify"


# ── Flat (plan-view) glyphs ───────────────────────────────────────────────
# The same objects seen from directly above: footprints / symbols lying
# flat on the map, in the same 200x200 local box. A bookshelf from
# above is its rectangular footprint; a window is its frame outline.

def _plan_symbol(canonical: str) -> str:
    """Generic flat glyph per canonical object (200x200 box)."""
    if canonical == "treasure_chest":
        return (f'<rect x="40" y="60" width="120" height="80" rx="12" fill="#92400e" stroke="{INK}" stroke-width="6"/>'
                f'<rect x="40" y="92" width="120" height="16" fill="#78350f" stroke="{INK}" stroke-width="3"/>'
                f'<circle cx="100" cy="100" r="14" fill="#facc15" stroke="{INK}" stroke-width="4"/>')
    if canonical == "ghost_ship":
        return (f'<ellipse cx="100" cy="100" rx="78" ry="30" fill="#78350f" stroke="{INK}" stroke-width="6"/>'
                f'<rect x="48" y="84" width="104" height="32" rx="16" fill="#92400e" stroke="{INK}" stroke-width="4"/>'
                f'<circle cx="70" cy="100" r="8" fill="#451a03"/><circle cx="130" cy="100" r="8" fill="#451a03"/>')
    if canonical == "palm_tree":
        star = ""
        for k in range(6):
            import math
            ang = math.radians(k * 60 + 15)
            fx, fy = 100 + 52 * math.cos(ang), 100 + 52 * math.sin(ang)
            star += (f'<ellipse cx="{fx:.0f}" cy="{fy:.0f}" rx="46" ry="13" fill="#22c55e" stroke="{INK}" stroke-width="3" '
                     f'transform="rotate({k * 60 + 15} {fx:.0f} {fy:.0f})"/>')
        return star + f'<circle cx="100" cy="100" r="14" fill="#78350f" stroke="{INK}" stroke-width="4"/>'
    if canonical == "skull":
        return (f'<ellipse cx="100" cy="100" rx="56" ry="48" fill="#f8fafc" stroke="{INK}" stroke-width="6"/>'
                f'<ellipse cx="80" cy="92" rx="12" ry="14" fill="{INK}"/>'
                f'<ellipse cx="120" cy="92" rx="12" ry="14" fill="{INK}"/>'
                f'<rect x="86" y="126" width="28" height="14" rx="6" fill="#e2e8f0" stroke="{INK}" stroke-width="3"/>')
    if canonical == "anchor":
        return (f'<circle cx="100" cy="52" r="13" fill="none" stroke="{INK}" stroke-width="6"/>'
                f'<line x1="100" y1="64" x2="100" y2="150" stroke="#475569" stroke-width="10" stroke-linecap="round"/>'
                f'<line x1="62" y1="86" x2="138" y2="86" stroke="#475569" stroke-width="9" stroke-linecap="round"/>'
                f'<path d="M56,128 Q60,158 100,162 Q140,158 144,128" fill="none" stroke="#64748b" stroke-width="9" stroke-linecap="round"/>')
    if canonical == "barrel":
        return (f'<circle cx="100" cy="100" r="56" fill="#92400e" stroke="{INK}" stroke-width="6"/>'
                f'<circle cx="100" cy="100" r="40" fill="none" stroke="#334155" stroke-width="7"/>'
                f'<circle cx="100" cy="100" r="12" fill="#b45309" stroke="{INK}" stroke-width="3"/>')
    if canonical == "compass":
        return (f'<circle cx="100" cy="100" r="58" fill="#f59e0b" stroke="{INK}" stroke-width="6"/>'
                f'<circle cx="100" cy="100" r="42" fill="#fef3c7" stroke="{INK}" stroke-width="3"/>'
                f'<polygon points="100,62 108,100 100,138 92,100" fill="#dc2626" stroke="{INK}" stroke-width="3"/>')
    if canonical == "treasure_map":
        return (f'<rect x="42" y="56" width="116" height="88" rx="8" fill="#fde68a" stroke="{INK}" stroke-width="5"/>'
                f'<path d="M58,80 Q86,104 84,122 T128,128" fill="none" stroke="#92400e" stroke-width="4" stroke-dasharray="10 7"/>'
                f'<polyline points="118,118 140,140 118,140 140,118" fill="none" stroke="#dc2626" stroke-width="6" stroke-linecap="round"/>')
    if canonical == "crystal":
        return (f'<polygon points="100,40 146,84 128,158 72,158 54,84" fill="#22d3ee" stroke="{INK}" stroke-width="6" stroke-linejoin="round"/>'
                f'<polygon points="100,40 146,84 100,104 54,84" fill="#a5f3fc" stroke="{INK}" stroke-width="3"/>'
                f'<circle cx="100" cy="104" r="10" fill="#ffffff" fill-opacity="0.85"/>')
    if canonical == "sword":
        return (f'<polygon points="34,92 148,92 166,100 148,108 34,108" fill="#e2e8f0" stroke="{INK}" stroke-width="5" stroke-linejoin="round"/>'
                f'<rect x="148" y="80" width="10" height="40" fill="#f59e0b" stroke="{INK}" stroke-width="3"/>'
                f'<rect x="158" y="88" width="26" height="24" rx="8" fill="#451a03" stroke="{INK}" stroke-width="3"/>')
    if canonical == "crown":
        return (f'<circle cx="100" cy="100" r="54" fill="none" stroke="#facc15" stroke-width="16"/>'
                f'<circle cx="100" cy="100" r="54" fill="none" stroke="{INK}" stroke-width="4"/>'
                f'<circle cx="100" cy="46" r="9" fill="#dc2626" stroke="{INK}" stroke-width="3"/>'
                f'<circle cx="52" cy="128" r="9" fill="#22d3ee" stroke="{INK}" stroke-width="3"/>'
                f'<circle cx="148" cy="128" r="9" fill="#22d3ee" stroke="{INK}" stroke-width="3"/>')
    if canonical == "key":
        return (f'<circle cx="66" cy="100" r="28" fill="none" stroke="#facc15" stroke-width="12"/>'
                f'<circle cx="66" cy="100" r="28" fill="none" stroke="{INK}" stroke-width="4"/>'
                f'<rect x="92" y="92" width="66" height="16" fill="#facc15" stroke="{INK}" stroke-width="4"/>'
                f'<rect x="138" y="108" width="10" height="22" fill="#facc15" stroke="{INK}" stroke-width="3"/>')
    if canonical == "torch":
        return (f'<circle cx="100" cy="100" r="26" fill="#f97316" stroke="{INK}" stroke-width="5"/>'
                f'<circle cx="100" cy="100" r="12" fill="#fde047"/>'
                f'<circle cx="100" cy="100" r="44" fill="none" stroke="#fb923c" stroke-width="4" stroke-dasharray="10 10"/>')
    if canonical == "bookshelf":
        return (f'<rect x="48" y="60" width="104" height="80" rx="6" fill="#78350f" stroke="{INK}" stroke-width="6"/>'
                f'<line x1="48" y1="86" x2="152" y2="86" stroke="{INK}" stroke-width="4"/>'
                f'<line x1="48" y1="113" x2="152" y2="113" stroke="{INK}" stroke-width="4"/>')
    if canonical == "window":
        return (f'<rect x="56" y="56" width="88" height="88" rx="6" fill="#7dd3fc" stroke="{INK}" stroke-width="6"/>'
                f'<line x1="100" y1="56" x2="100" y2="144" stroke="{INK}" stroke-width="4"/>'
                f'<line x1="56" y1="100" x2="144" y2="100" stroke="{INK}" stroke-width="4"/>')
    if canonical == "clock":
        return (f'<circle cx="100" cy="100" r="54" fill="#fef3c7" stroke="{INK}" stroke-width="6"/>'
                f'<line x1="100" y1="100" x2="100" y2="66" stroke="{INK}" stroke-width="5" stroke-linecap="round"/>'
                f'<line x1="100" y1="100" x2="126" y2="108" stroke="{INK}" stroke-width="5" stroke-linecap="round"/>'
                f'<circle cx="100" cy="100" r="6" fill="#dc2626"/>')
    if canonical == "gear":
        return _gear()
    if canonical == "shield":
        return (f'<path d="M100,48 L146,64 L146,108 Q146,142 100,160 Q54,142 54,108 L54,64 Z" fill="#2563eb" stroke="{INK}" stroke-width="6" stroke-linejoin="round"/>'
                f'<circle cx="100" cy="104" r="12" fill="#facc15" stroke="{INK}" stroke-width="3"/>')
    if canonical == "rock":
        return (f'<polygon points="52,140 62,74 104,52 146,72 152,138" fill="#94a3b8" stroke="{INK}" stroke-width="6" stroke-linejoin="round"/>'
                f'<polyline points="62,74 100,100 146,72" fill="none" stroke="{INK}" stroke-width="4"/>')
    if canonical == "gold_coins":
        return ("".join(
            f'<circle cx="{cx}" cy="{cy}" r="24" fill="#facc15" stroke="{INK}" stroke-width="4"/>'
            f'<circle cx="{cx}" cy="{cy}" r="11" fill="none" stroke="#a16207" stroke-width="3"/>'
            for cx, cy in ((72, 82), (128, 82), (100, 124))))
    if canonical == "gold_bars":
        return (f'<rect x="48" y="70" width="104" height="26" rx="6" fill="#f59e0b" stroke="{INK}" stroke-width="5"/>'
                f'<rect x="66" y="104" width="68" height="26" rx="6" fill="#fde047" stroke="{INK}" stroke-width="5"/>')
    if canonical == "cannon":
        return (f'<rect x="46" y="84" width="108" height="32" rx="10" fill="#334155" stroke="{INK}" stroke-width="5"/>'
                f'<circle cx="74" cy="116" r="22" fill="#92400e" stroke="{INK}" stroke-width="4"/>'
                f'<circle cx="126" cy="116" r="22" fill="#92400e" stroke="{INK}" stroke-width="4"/>')
    return ""


def plan_view_fragment_for_query(query: str, cx: float, cy: float, s: float) -> tuple[str, str]:
    """Flat plan-view glyph for a focal query: (svg, source).

    Source is "hand_drawn" for registry objects, "generic" for the
    geometric footprint symbol used for unmapped queries (the query
    is carried in ``data-plan-focal`` so the drawing is never silent),
    "none" only when no drawing is possible (never, currently).
    """
    canonical = canonical_query(query)
    if canonical:
        inner = _plan_symbol(canonical)
        if inner:
            return _wrap(canonical, inner, cx, cy, 200.0 * float(s), plan=True), "hand_drawn"
    label = _norm_query(query) or "prop"
    inner = (f'<circle cx="100" cy="100" r="56" fill="none" stroke="{INK}" stroke-width="5" stroke-dasharray="14 10"/>'
             f'<rect x="76" y="76" width="48" height="48" rx="8" fill="#e2e8f0" stroke="{INK}" stroke-width="4"/>')
    return _wrap(label, inner, cx, cy, 200.0 * float(s), plan=True), "generic"
