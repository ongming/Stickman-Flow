"""Prose -> atmosphere colour mapping for bg_description (R8-C).

Why this module exists (round-7 diagnosis §7c): the render-time
derived spec refuses, by design, to guess closed-enum palette/light
tokens from prose colour words, so every derived spec carries
``palette: null`` / ``light: null`` and the single atmosphere pass
in ``svg_vector_engine`` has nothing differentiating to work with.
The PALETTE:/LIGHT: segments of ``bg_description`` name colours
EXPLICITLY ("deep blue, teal glow, coral pink") — that is evidence,
not guessing. This module parses exactly those two segments and
maps their colour prose to concrete atmosphere colours through an
EXPLICIT table. Nothing here invents an enum token: the result
carries concrete hex colours for the wash; the nearest closed enum
is recorded as a label only and never drives the wash.

Rules (general, no topic names, no topic keywords):
  * Only the PALETTE: and LIGHT: segments are read. FOREGROUND /
    MIDGROUND / BACKGROUND prose never feeds the atmosphere: an
    object colour is not a lighting colour.
  * A phrase maps only through (1) the EXACT_PHRASE table, or (2) a
    closed colour-word vocabulary with documented shade modifiers
    (deep/dark -> dark shade, pale/light/bright -> light shade).
    A phrase with no known colour word is UNMAPPED and recorded in
    ``unmapped`` — never guessed from an unknown word, never
    defaulted to a colour. Unmapped means "family default
    atmosphere", decided by the caller.
  * LIGHT without a colour word still maps through a closed
    source/quality vocabulary (sunlight -> warm white, lightning ->
    cold white-blue, gas-lamp -> amber, storm -> grey). LIGHT with
    neither a colour word nor a known source is unmapped.
  * Authored enums always win: the caller (svg_vector_engine) must
    check ``bg_detail_hints.color_palette`` / ``shot_spec.theme``
    enums FIRST and only call here when no authored enum applies.
    This module never sees or overrides an authored enum.

Stdlib-only, no repo imports (no import cycle: svg_vector_engine
imports this lazily-or-directly, never the reverse), total functions
(never raise on malformed input: bad input -> empty result).
"""

import re
from dataclasses import dataclass, field

__all__ = [
    "parse_bg_segments",
    "split_palette_phrases",
    "map_color_phrase",
    "map_palette_segment",
    "map_light_segment",
    "map_bg_description",
    "COLOR_WORD_SHADES",
    "EXACT_PHRASE_COLORS",
    "ENUM_ANCHORS",
    "ColorMatch",
    "PaletteResult",
    "LightResult",
]

_SEGMENT_RE = re.compile(
    r"(FOREGROUND|MIDGROUND|BACKGROUND|LIGHT|PALETTE)\s*:",
    flags=re.IGNORECASE,
)
_GENERIC = frozenset({"", "none", "auto", "default", "generic"})

_HEX_RE = re.compile(r"^#[0-9a-f]{6}$")


def _is_hex(value: str) -> bool:
    return bool(_HEX_RE.match(str(value or "")))


# ── Colour vocabulary ─────────────────────────────────────────────────
# word -> (base, dark, light) hex. "base" is the ordinary shade;
# modifiers pick dark/light. White/black/grey keep a single usable
# ramp (a "bright black" is still dark; a "deep white" is still
# near-white) — the ramp documents that instead of pretending
# otherwise.
COLOR_WORD_SHADES: dict[str, tuple[str, str, str]] = {
    "black":   ("#111827", "#050508", "#374151"),
    "white":   ("#f8fafc", "#e2e8f0", "#ffffff"),
    "red":     ("#dc2626", "#7f1d1d", "#f87171"),
    "orange":  ("#ea580c", "#9a3412", "#fb923c"),
    "yellow":  ("#eab308", "#854d0e", "#facc15"),
    "gold":    ("#d97706", "#92400e", "#fbbf24"),
    "golden":  ("#d97706", "#92400e", "#fbbf24"),
    "amber":   ("#f59e0b", "#92400e", "#fcd34d"),
    "green":   ("#16a34a", "#14532d", "#4ade80"),
    "teal":    ("#14b8a6", "#0f766e", "#5eead4"),
    "cyan":    ("#06b6d4", "#155e75", "#67e8f9"),
    "blue":    ("#2563eb", "#1e3a8a", "#60a5fa"),
    "indigo":  ("#4f46e5", "#312e81", "#818cf8"),
    "violet":  ("#8b5cf6", "#4c1d95", "#c4b5fd"),
    "purple":  ("#9333ea", "#581c87", "#c084fc"),
    "pink":    ("#ec4899", "#9d174d", "#f9a8d4"),
    "coral":   ("#fb7185", "#be123c", "#fda4af"),
    "brown":   ("#78350f", "#451a03", "#a16207"),
    "grey":    ("#9ca3af", "#4b5563", "#d1d5db"),
    "gray":    ("#9ca3af", "#4b5563", "#d1d5db"),
    "silver":  ("#cbd5e1", "#64748b", "#f1f5f9"),
    "bronze":  ("#b45309", "#78350f", "#d97706"),
    "brass":   ("#b45309", "#78350f", "#d4a017"),
    "crimson": ("#be123c", "#4c0519", "#fb7185"),
    "emerald": ("#059669", "#064e3b", "#34d399"),
    "magenta": ("#d946ef", "#701a75", "#f0abfc"),
    "lavender": ("#a78bfa", "#6d28d9", "#ddd6fe"),
    "peach":   ("#fdba74", "#c2410c", "#fed7aa"),
    "turquoise": ("#14b8a6", "#0f766e", "#5eead4"),
    "maroon":  ("#7f1d1d", "#450a0a", "#b91c1c"),
    "olive":   ("#65a30d", "#365314", "#a3e635"),
    "rust":    ("#c2410c", "#7c2d12", "#fb923c"),
    "ivory":   ("#fffbeb", "#fef3c7", "#ffffff"),
    "beige":   ("#d6c7a8", "#8a7a5c", "#ede6d3"),
    "cream":   ("#fef3c7", "#fde68a", "#fffbeb"),
    "jade":    ("#059669", "#064e3b", "#34d399"),
    "ruby":    ("#be123c", "#4c0519", "#fb7185"),
    "sapphire": ("#1d4ed8", "#172554", "#60a5fa"),
    "khaki":   ("#a8a06a", "#6b6440", "#d6cf9e"),
    "salmon":  ("#fb923c", "#c2410c", "#fdba74"),
    "plum":    ("#7e22ce", "#581c87", "#c084fc"),
}

_DARK_MODIFIERS = frozenset({"deep", "dark", "near", "pitch", "midnight"})
_LIGHT_MODIFIERS = frozenset({"pale", "light", "bright", "soft", "pearl", "mist"})

# Exact compounds. A compound is listed when the head word alone
# would mislead ("near black" is not pure black; "pale skin" is a
# skin tone, not a colour word; "red dawn" is a dawn red, darker
# than plain red) or when the compound is the idiomatic dominant
# colour of its phrase ("sky blue", "fog grey"). Normalised key:
# lowercase, non-alphanumerics collapsed to one space.
EXACT_PHRASE_COLORS: dict[str, str] = {
    "near black": "#0b0b12",
    "pitch black": "#050508",
    "pale skin": "#f5d0b8",
    "white foam": "#f1f5f9",
    "white bubbles": "#e0f2fe",
    "white clouds": "#f8fafc",
    "white cloud": "#f8fafc",
    "white mist": "#e2e8f0",
    "white lightning": "#f8fafc",
    "white sparks": "#fefce8",
    "white lightning hints": "#f8fafc",
    "pearl white": "#faf7f0",
    "egg white": "#faf7f0",
    "mist white": "#f1f5f9",
    "sky blue": "#38bdf8",
    "ocean blue": "#0369a1",
    "deep blue": "#1e3a8a",
    "lake blue": "#0284c7",
    "blue jewel": "#2563eb",
    "blue glow": "#60a5fa",
    "stone grey": "#78716c",
    "ash grey": "#9ca3af",
    "fog grey": "#94a3b8",
    "storm grey": "#64748b",
    "jungle green": "#15803d",
    "green glow": "#4ade80",
    "earth brown": "#78350f",
    "brick brown": "#7c2d12",
    "brass gold": "#b45309",
    "warm gold": "#d97706",
    "sun gold": "#f59e0b",
    "dust gold": "#a16207",
    "straw gold": "#ca8a04",
    "sunset gold": "#ea580c",
    "sunset orange": "#f97316",
    "red dawn": "#b91c1c",
    "teal glow": "#2dd4bf",
    "teal hints": "#5eead4",
    "red glow": "#ef4444",
    "orange glow": "#fb923c",
    "gold glow": "#fbbf24",
    "yellow glow": "#facc15",
    "coral pink": "#fb7185",
    "red lava": "#dc2626",
    "red crystal": "#e11d48",
    "red lightning": "#f87171",
    "orange fire": "#f97316",
    "orange embers": "#ea580c",
    "glowing red": "#ef4444",
    "bright teal": "#5eead4",
    "jungle green hints": "#4ade80",
    "brass hints": "#d4a017",
    "black rock": "#171717",
    "black stone": "#1c1917",
    "black obsidian": "#0c0a09",
    "jewel amber": "#f59e0b",
    "warm golden": "#d97706",
    "golden glow": "#fbbf24",
}

# Mirror of COLOR_SCRIPT_PALETTES in svg_vector_engine.py
# (base, rim, opacity) per enum. Used ONLY to label the nearest
# enum for a prose mapping; the wash itself uses the concrete
# mapped colours. A probe asserts this table stays identical to
# the live table — drift fails loudly instead of silently.
ENUM_ANCHORS: dict[str, tuple[str, str]] = {
    "midnight_indigo": ("#0f172a", "#38bdf8"),
    "crimson_noir": ("#2a060d", "#dc2626"),
    "frost_cyan": ("#082f49", "#7dd3fc"),
    "shadow_violet": ("#1e1035", "#9333ea"),
    "amber_panic": ("#291505", "#f59e0b"),
    "pitch_black_red": ("#050508", "#ef4444"),
    "emerald_toxic": ("#052e16", "#22c55e"),
    "golden_cinema": ("#271705", "#fbbf24"),
    "cyber_magenta": ("#1f0836", "#ec4899"),
}

# LIGHT: closed source/quality vocabulary for segments with no
# colour word. Each entry: (tint hex, kind, reason).
_LIGHT_SOURCE_TINTS: dict[str, tuple[str, str, str]] = {
    "sunlight": ("#fef9c3", "sun", "sunlight source vocabulary"),
    "sun": ("#fef9c3", "sun", "sun source vocabulary"),
    "midday": ("#fef9c3", "sun", "midday source vocabulary"),
    "daylight": ("#fef9c3", "sun", "daylight source vocabulary"),
    "lightning": ("#e0f2fe", "flash", "lightning source vocabulary"),
    "flashes": ("#e0f2fe", "flash", "flash source vocabulary"),
    "flash": ("#e0f2fe", "flash", "flash source vocabulary"),
    "sparks": ("#fefce8", "flash", "spark source vocabulary"),
    "gas-lamp": ("#fbbf24", "lamp", "gas-lamp source vocabulary"),
    "gas lamp": ("#fbbf24", "lamp", "gas-lamp source vocabulary"),
    "lamp": ("#fbbf24", "lamp", "lamp source vocabulary"),
    "storm": ("#94a3b8", "overcast", "storm source vocabulary"),
    "overcast": ("#94a3b8", "overcast", "overcast source vocabulary"),
    "sunset": ("#fdba74", "sun", "sunset source vocabulary"),
    "dawn": ("#fdba74", "sun", "dawn source vocabulary"),
    "moon": ("#dbeafe", "moon", "moon source vocabulary"),
    "moonlight": ("#dbeafe", "moon", "moonlight source vocabulary"),
    "god rays": ("#fef9c3", "god_rays", "god-rays source vocabulary"),
    "god ray": ("#fef9c3", "god_rays", "god-rays source vocabulary"),
    "shafts": ("#fef9c3", "god_rays", "light-shaft source vocabulary"),
    "rays": ("#fef9c3", "god_rays", "rays source vocabulary"),
    "sky": ("#e0f2fe", "sun", "sky-light source vocabulary"),
    "dappled": ("#fef9c3", "sun", "dappled-light source vocabulary"),
    # Aurora light is green by definition (the 557.7 nm oxygen
    # emission dominates naked-eye aurorae); naming the phenomenon
    # is naming its colour, like lightning naming cold white-blue.
    "aurora": ("#34d399", "glow", "aurora source vocabulary"),
}


def _norm_phrase(phrase: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(phrase or "").lower()).strip()


def parse_bg_segments(bg_description) -> dict[str, str]:
    """Split a structured bg_description into its segment texts.

    Keys are lowercase segment names. Returns {} for unstructured
    prose (no markers) or non-string input. A segment runs to the
    next marker or the end of the text, whatever the marker order.
    """
    text = bg_description if isinstance(bg_description, str) else ""
    markers = [(m.group(1).lower(), m.start(), m.end())
               for m in _SEGMENT_RE.finditer(text)]
    if not markers:
        return {}
    segs: dict[str, str] = {}
    for i, (name, _s, e) in enumerate(markers):
        end = markers[i + 1][1] if i + 1 < len(markers) else len(text)
        segs[name] = text[e:end].strip(" .,\n")
    return segs


def split_palette_phrases(segment) -> list[str]:
    """Comma/and-separated colour phrases of a PALETTE segment."""
    out: list[str] = []
    for chunk in re.split(r"[,;]", str(segment or "")):
        for sub in re.split(r"\s+and\s+", chunk, flags=re.IGNORECASE):
            cleaned = _norm_phrase(sub)
            if len(cleaned) >= 3 and cleaned not in _GENERIC:
                out.append(cleaned)
    return out


@dataclass(frozen=True)
class ColorMatch:
    """One phrase -> one hex, with the reason it was allowed."""

    phrase: str
    hex: str | None
    reason: str

    @property
    def mapped(self) -> bool:
        return self.hex is not None and _is_hex(self.hex)


def map_color_phrase(phrase) -> ColorMatch:
    """Map one colour phrase to a hex, or None (unmapped, recorded).

    Order: (1) exact-compound table; (2) closed colour-word
    vocabulary with shade modifiers — the LAST colour word in the
    phrase wins ("red lava glow" -> red; "golden underwater sunset"
    is handled by the caller splitting phrases, not here). A
    phrase with no known colour word returns hex=None: the caller
    records it in ``unmapped`` and never guesses.
    """
    norm = _norm_phrase(phrase)
    if not norm or norm in _GENERIC:
        return ColorMatch(phrase=str(phrase or ""), hex=None,
                          reason="empty or generic phrase")
    if norm in EXACT_PHRASE_COLORS:
        return ColorMatch(phrase=norm, hex=EXACT_PHRASE_COLORS[norm],
                          reason="exact compound table")
    words = norm.split()
    colour_idx = [i for i, w in enumerate(words) if w in COLOR_WORD_SHADES]
    if not colour_idx:
        return ColorMatch(phrase=norm, hex=None,
                          reason="no closed-vocabulary colour word")
    word = words[colour_idx[-1]]
    base, dark, light = COLOR_WORD_SHADES[word]
    before = set(words[:colour_idx[-1]])
    if before & _DARK_MODIFIERS:
        return ColorMatch(phrase=norm, hex=dark,
                          reason=f"colour word '{word}' + dark modifier")
    if before & _LIGHT_MODIFIERS:
        return ColorMatch(phrase=norm, hex=light,
                          reason=f"colour word '{word}' + light modifier")
    return ColorMatch(phrase=norm, hex=base,
                      reason=f"colour word '{word}' base shade")


def _rgb(hex_value: str) -> tuple[int, int, int]:
    h = hex_value.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _nearest_enum(colors: list[str]) -> str | None:
    """Enum whose (base, rim) anchors best cover ``colors``.

    Label only, deliberately conservative: an enum counts a mapped
    colour as covered when it sits within RGB distance 96 of either
    anchor, and a label is returned ONLY when at least TWO mapped
    colours are covered (a single near-anchor colour is not
    evidence that the prose "is" that enum). Ties break on total
    distance (closer wins). Fewer than two covered -> None: the
    prose colours are their own palette, not an enum in disguise.
    """
    if len(colors) < 2:
        return None
    best: str | None = None
    best_key: tuple[int, float] | None = None
    for name, (base, rim) in ENUM_ANCHORS.items():
        anchors = (_rgb(base), _rgb(rim))
        score = 0
        total = 0.0
        for c in colors:
            rgb = _rgb(c)
            dist = min(sum((a - b) ** 2 for a, b in zip(rgb, anch)) ** 0.5
                       for anch in anchors)
            total += dist
            if dist <= 96:
                score += 1
        if score >= 2:
            key = (score, -total)
            if best_key is None or key > best_key:
                best_key = key
                best = name
    return best


@dataclass(frozen=True)
class PaletteResult:
    """Mapping of one PALETTE segment."""

    colors: tuple[str, ...] = ()
    matches: tuple[ColorMatch, ...] = ()
    unmapped: tuple[str, ...] = ()
    nearest_enum: str | None = None

    @property
    def wash(self) -> str | None:
        """Dominant (first-listed) colour, or None when unmapped."""
        return self.colors[0] if self.colors else None

    @property
    def accent(self) -> str | None:
        """Second distinct colour, or the wash colour when only one."""
        if not self.colors:
            return None
        for c in self.colors[1:]:
            if c != self.colors[0]:
                return c
        return self.colors[0]


def map_palette_segment(segment) -> PaletteResult:
    """Map a PALETTE segment to its colours (order preserved)."""
    phrases = split_palette_phrases(segment)
    matches = tuple(map_color_phrase(p) for p in phrases)
    colors: list[str] = []
    unmapped: list[str] = []
    for m in matches:
        if m.mapped:
            if m.hex not in colors:
                colors.append(m.hex)
        else:
            unmapped.append(m.phrase)
    return PaletteResult(colors=tuple(colors), matches=matches,
                         unmapped=tuple(unmapped),
                         nearest_enum=_nearest_enum(colors))


@dataclass(frozen=True)
class LightResult:
    """Mapping of one LIGHT segment."""

    color: str | None = None
    kind: str = "none"
    direction: str = "top"
    opacity: float = 0.12
    source: str | None = None
    reason: str = "no light segment"
    unmapped: tuple[str, ...] = ()

    @property
    def mapped(self) -> bool:
        return self.color is not None and _is_hex(self.color)


def map_light_segment(segment) -> LightResult:
    """Map a LIGHT segment to a tint colour + kind/direction/opacity.

    Colour first: the longest exact compound anywhere in the
    segment, else the last colour word. Without a colour word, the
    closed source vocabulary supplies the tint. Kind/direction/
    opacity come from closed quality/source words only; unknown
    wording keeps the defaults and is recorded via ``source=None``
    only when no tint could be found at all.
    """
    text = str(segment or "").strip()
    if not text or _norm_phrase(text) in _GENERIC:
        return LightResult(reason="light segment missing or generic")
    norm = _norm_phrase(text)
    words = norm.split()

    # Kind / direction / opacity from closed vocabularies.
    if "filling the frame" in norm or "fills the frame" in norm or "fill" in words:
        kind, direction = "fill", "fill"
    elif any(w in words for w in ("lightning", "flashes", "flash", "sparks")):
        kind, direction = "flash", "top"
    elif "god rays" in norm or "god ray" in norm or "shafts" in norm or "rays" in norm:
        kind, direction = "god_rays", "top"
    elif "eye glow" in norm or "eye" in words:
        kind, direction = "eye_glow", "center"
    elif any(w in words for w in ("lamp",)):
        kind, direction = "lamp", "center"
    elif "glow" in words:
        kind, direction = "glow", "center"
    elif any(w in words for w in ("sunlight", "sun", "sunset", "dawn", "midday")):
        kind, direction = "sun", "top"
    else:
        kind, direction = "glow", "center"
    if "from below" in norm or "from the lava below" in norm or "below" in words:
        direction = "bottom"
    elif "from above" in norm:
        direction = "top"

    if any(w in words for w in ("bright", "harsh")):
        opacity = 0.20
    elif "faint" in words:
        opacity = 0.08
    elif "dappled" in words:
        opacity = 0.10
    elif any(w in words for w in ("soft", "warm", "cold", "eerie")):
        opacity = 0.14
    else:
        opacity = 0.12

    # Colour: longest exact compound present, else last colour word.
    best: ColorMatch | None = None
    for phrase, hex_value in EXACT_PHRASE_COLORS.items():
        if re.search(rf"\b{re.escape(phrase)}\b", norm):
            if best is None or len(phrase) > len(best.phrase):
                best = ColorMatch(phrase=phrase, hex=hex_value,
                                  reason="exact compound in light segment")
    if best is not None:
        return LightResult(color=best.hex, kind=kind, direction=direction,
                           opacity=opacity, source="colour_word",
                           reason=f"light colour from {best.reason}: '{best.phrase}'")
    colour_words = [w for w in words if w in COLOR_WORD_SHADES]
    if colour_words:
        match = map_color_phrase(colour_words[-1])
        return LightResult(color=match.hex, kind=kind, direction=direction,
                           opacity=opacity, source="colour_word",
                           reason=f"light colour from {match.reason}")
    # Source vocabulary fallback (no colour word at all).
    for key, (tint, skind, sreason) in _LIGHT_SOURCE_TINTS.items():
        if re.search(rf"\b{re.escape(key)}\b", norm):
            return LightResult(color=tint, kind=skind if kind in ("glow", "none") else kind,
                               direction=direction, opacity=opacity,
                               source="source_vocab", reason=sreason)
    return LightResult(kind=kind, direction=direction, opacity=opacity,
                       reason="no colour word and no known light source",
                       unmapped=(norm,))


@dataclass(frozen=True)
class BgAtmosphere:
    """Everything the atmosphere pass needs from bg_description."""

    segments: dict = field(default_factory=dict)
    palette: PaletteResult = PaletteResult()
    light: LightResult = LightResult()

    @property
    def has_palette(self) -> bool:
        return bool(self.palette.colors)

    @property
    def has_light(self) -> bool:
        return self.light.mapped


def map_bg_description(bg_description) -> BgAtmosphere:
    """Map a whole bg_description: PALETTE + LIGHT segments only."""
    try:
        segs = parse_bg_segments(bg_description)
    except Exception:
        segs = {}
    try:
        palette = map_palette_segment(segs.get("palette", ""))
    except Exception:
        palette = PaletteResult()
    try:
        light = map_light_segment(segs.get("light", ""))
    except Exception:
        light = LightResult(reason="light mapping failed safely")
    return BgAtmosphere(segments=segs, palette=palette, light=light)
