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
    "ship": "ghost_ship",
    "boat": "ghost_ship",
    "sailboat": "ghost_ship",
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
    # Fix-6 Stream B: parameterised fragment families (tower / bridge /
    # creature / group / settlement). Variants name the SAME fragment
    # family with a different top/material/palette — never a per-topic
    # drawing, and no topic name appears here.
    "tower": "tower",
    "clock tower": "clock_tower",
    "clock_tower": "clock_tower",
    "stone tower": "stone_tower",
    "stone_tower": "stone_tower",
    "cloud tower": "cloud_tower",
    "cloud_tower": "cloud_tower",
    "bell tower": "clock_tower",
    "pillar": "pillar",
    "pillars": "pillar",
    "column": "pillar",
    "columns": "pillar",
    "chimney": "chimney",
    "smokestack": "chimney",
    "wall": "wall",
    "stone wall": "wall",
    "stone_wall": "wall",
    "brick wall": "wall",
    "coral wall": "coral_wall",
    "coral_wall": "coral_wall",
    "bridge": "bridge",
    "stone bridge": "stone_bridge",
    "stone_bridge": "stone_bridge",
    "wooden bridge": "wooden_bridge",
    "wooden_bridge": "wooden_bridge",
    "cloud bridge": "cloud_bridge",
    "cloud_bridge": "cloud_bridge",
    "whale": "whale",
    "giant whale": "whale",
    "sky whale": "sky_whale",
    "sky_whale": "sky_whale",
    "flying whale": "sky_whale",
    "golem": "golem",
    "lava golem": "golem",
    "stone golem": "golem",
    "rock golem": "golem",
    "robot": "robot",
    "clockwork robot": "robot",
    "monster": "monster",
    "lava monster": "monster",
    "sea monster": "monster",
    "machine monster": "monster",
    "dragon": "dragon",
    "cloud dragon": "dragon",
    "fire dragon": "dragon",
    "dinosaur": "dinosaur",
    "dinosaurs": "dinosaur",
    "t-rex": "dinosaur",
    "t rex": "dinosaur",
    "trex": "dinosaur",
    "herd": "herd",
    "flock": "flock",
    "swarm": "flock",
    "pack": "herd",
    "city": "city",
    "town": "city",
    "village": "city",
    "castle": "castle",
    "cloud castle": "cloud_castle",
    "cloud_castle": "cloud_castle",
    "palace": "castle",
    "coral": "coral",
    "volcano": "volcano",
    "dome": "dome",
    "temple": "temple",
    "shrine": "temple",
    "egg": "egg",
    "nest": "nest",
    "pearl": "pearl",
    "airship": "airship",
    "blimp": "airship",
    "zeppelin": "airship",
    "pedestal": "pedestal",
    # R6-E: support-vocabulary stems (world_composer._SUPPORT_QUERY_STEMS)
    # as canonical aliases, so canonical_query() recognises a support
    # stem the same way the token fallback in _is_support_query() does.
    # Adding them here changes no rendering: none of these canonicals
    # is a registry fragment, so resolve_focal_fragment() still falls
    # through to the Iconify path exactly as before.
    "plinth": "plinth",
    "plinths": "plinth",
    "stone plinth": "plinth",
    "podium": "podium",
    "podiums": "podium",
    "dais": "dais",
    "socle": "socle",
    "socles": "socle",
    "riser": "riser",
    "risers": "riser",
    "stand": "stand",
    "stands": "stand",
    "base": "base",
    "bases": "base",
    "platform": "platform",
    "platforms": "platform",
    "mount": "mount",
    "mounts": "mount",
    "bracket": "bracket",
    "brackets": "bracket",
    "stone pedestal": "pedestal",
    # R6-E: painter-family phrases (modules/object_painters.py). These
    # canonicals are painter families, not registry fragments; the
    # alias only gives canonical_query() a stable name for them.
    # DRAWPATH-B: "clouds", "smoke" and "hydrant spray" are aliased
    # too — without a name, canonical_query() returned "" and the
    # painter branch in resolve_focal_fragment() could never fire
    # for them. The atmosphere gate (_EFFECT_WORDS in
    # world_composer) is a separate word list and is unaffected;
    # "cloud" (singular) stays unaliased: it collides with the
    # vendored library cloud assets.
    "clouds": "clouds",
    "smoke": "smoke",
    "hydrant spray": "hydrant_spray",
    "rubble": "rubble",
    "debris": "rubble",
    "cracked ground": "cracked_ground",
    "cracked sidewalk": "cracked_sidewalk",
    "speed streaks": "speed_streaks",
    "speed lines": "speed_streaks",
    "dust burst": "dust_burst",
    "fire hydrant": "fire_hydrant",
    "hydrant": "fire_hydrant",
    "layered clouds": "layered_clouds",
    "tire smoke": "tire_smoke",
    "smoke plume": "smoke_plume",
    "jewel": "jewel",
    "gem": "jewel",
    "wind jewel": "jewel",
    "fire jewel": "jewel",
    # Stream B (until-clean): objects the verification renders proved
    # absent — sun / sunset, lake, cliff. They are real drawable
    # objects now (modules/object_painters.py), so they get registry
    # keys instead of vanishing as "sky painter's job" / non-focal
    # words. "sunset" names the low sun disc; a bare "sun" is the
    # day disc. Neither names a planet/globe.
    "sun": "sun",
    "the sun": "sun",
    "sun disc": "sun",
    "setting sun": "sunset_sun",
    "sunset": "sunset_sun",
    "sunset sun": "sunset_sun",
    "red sun": "sunset_sun",
    "golden sun": "sunset_sun",
    "lake": "lake",
    "mountain lake": "lake",
    "glowing lake": "lake",
    "cliff": "cliff",
    "rock cliff": "cliff",
    "stone cliff": "cliff",
    "cliff face": "cliff",
    "sea cliff": "cliff",
    "watchtower": "tower",
    "fortress": "castle",
    "dinosaur herd": "herd",
    "herd of dinosaurs": "herd",
    "flock of birds": "flock",
    # REBUILD-B (2026-12-05): phrases naming a distinct vendored
    # library stem (no registry/painter canonical of the same name).
    # Deliberately NOT aliased: "coral"/"bubbles"/"spiral shell"/
    # "jellyfish"/"cloud"/"egg"/"volcano"/"clock tower" — those names
    # collide with a registry/painter canonical or are ambiguous
    # across vendored sets, so they resolve only via the qualified
    # "set:name" id or via the registry/painter that already owns
    # the name (see UNMAPPED_FILENAME_STEMS).
    # DRAWPATH-B GAP objects (modules/object_painters.py): a car and
    # a brick storefront. Painter canonicals, not registry fragments.
    "car": "car",
    "cars": "car",
    "yellow car": "car",
    "car yellow": "car",
    "brick storefront": "brick_storefront",
    "brick storefronts": "brick_storefront",
    "fern": "fern",
    "waterfall": "waterfall",
    "island": "island",
    "cog": "cog",
    "brick pile": "brick_pile",
    "falling rocks": "falling_rocks",
    "high grass": "high_grass",
    "burning embers": "burning_embers",
    "traffic cone": "traffic_cone",
    "pocket watch": "pocket_watch",
    "steam locomotive": "steam_locomotive",
    "rope bridge": "rope_bridge",
    "broken wall": "broken_wall",
    "ancient ruins": "ancient_ruins",
    "crystal cluster": "crystal_cluster",
    "floating crystal": "floating_crystal",
    "fire gem": "fire_gem",
    "pine tree": "pine_tree",
    "dinosaur egg": "dinosaur_egg",
    "fluffy cloud": "fluffy_cloud",
}


def _norm_query(query: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(query or "").lower()).strip()


def canonical_query(query: str) -> str:
    """Canonical registry key for a focal query ("" when unrecognised)."""
    q = _norm_query(query)
    if q in _QUERY_ALIASES:
        return _QUERY_ALIASES[q]
    padded = f" {q} "
    # A group word ("herd of dinosaurs") names the group, not one
    # member: it outranks the longer member alias inside the phrase.
    for group_word, group_canon in (("herd", "herd"), ("flock", "flock"),
                                    ("swarm", "flock"), ("pack", "herd")):
        if f" {group_word} " in padded:
            return group_canon
    # Any alias phrase contained as whole words names the object
    # ("sunken city" -> city, "stone pillar" -> pillar); longest
    # phrase first so "clock tower" beats bare "clock".
    for alias in sorted(_QUERY_ALIASES, key=len, reverse=True):
        if f" {alias} " in padded or padded.strip() == alias:
            return _QUERY_ALIASES[alias]
    # Single-word queries that are themselves a registry key.
    if " " not in q and q in _FRAGMENTS:
        return q
    return ""


# ── Library filename normalisation (R6-E) ─────────────────────────────────
# Library asset filenames ("plinth_02.svg", "game-icons__office-chair.svg",
# "noto/whale.svg") must be normalised to a canonical BEFORE any
# vendoring / matching step: numeric suffixes and separators are
# stripped, then the stem is mapped through an explicit table. A stem
# with no table entry maps to "" — never a guess.
#
# Phrase tables for the GATE live in OTHER files and are NOT touched
# here (this file's scope is the registry + this normaliser):
#   * modules/context_gate.py  — OBJECT_VOCABULARY phrase table
#     (pedestal entry with "bệ đá"/"bệ" at ~line 565)
#   * modules/shot_contract.py — phrase table (pedestal at ~line 1394)
#   * modules/world_composer.py — _SUPPORT_QUERY_STEMS (~line 1317) and
#     _is_support_query()
# Coordinator: if gate phrase matching must recognise plinth / podium /
# dais / socle / riser, add those stems to THOSE tables; do not add
# substring matching here. A bare "bệ" is ambiguous on its own —
# matching must reuse the existing phrase tables with phrase
# boundaries, never a raw substring check — so "bệ" alone is in
# UNMAPPED_FILENAME_STEMS and normalises to "".

# The vendored subset (source of truth: assets/library/manifest.json).
# Qualified filenames (prefix + name) resolve only when the pair is
# in this set — e.g. "noto__castle.svg" is NOT here (noto:castle was
# excluded at vendoring for >8 fills), so it normalises to "".
_VENDORED_LIBRARY_IDS = frozenset({
    "fluent-emoji-flat:castle", "fluent-emoji-flat:newspaper",
    "fluent-emoji-flat:whale",
    "noto:mountain", "noto:office-building", "noto:palm-tree",
    "noto:whale", "noto:vertical-traffic-light",
    "game-icons:bridge", "game-icons:stone-bridge", "game-icons:chest",
    "game-icons:nest-eggs", "game-icons:oyster-pearl",
    "game-icons:park-bench", "game-icons:temple-gate",
    "game-icons:habitat-dome", "game-icons:rock-golem",
    "game-icons:castle-ruins", "game-icons:wooden-fence",
    "game-icons:desk", "game-icons:desk-lamp", "game-icons:lava",
    "game-icons:tv-tower", "game-icons:office-chair",
    "game-icons:trash-can", "game-icons:street-light",
    "game-icons:dust-cloud", "game-icons:shattered-glass",
    # REBUILD-B (2026-12-05): 45 new vendored files; see manifest.json.
    # Qualified ids only for stems that collide with a registry/painter
    # canonical or that are ambiguous across sets (coral, bubbles,
    # spiral-shell, cloud, gem-stone, egg, deciduous-tree, jellyfish,
    # volcano, clock-tower): those stems are in UNMAPPED_FILENAME_STEMS
    # below and resolve ONLY via the qualified "set:name" form.
    "game-icons:zeppelin", "game-icons:coral", "game-icons:bubbles",
    "game-icons:spiral-shell", "game-icons:fern",
    "game-icons:dinosaur-egg", "game-icons:crystal-cluster",
    "game-icons:floating-crystal", "game-icons:fluffy-cloud",
    "game-icons:clock-tower", "game-icons:gears", "game-icons:cog",
    "game-icons:lantern", "game-icons:fire-gem",
    "game-icons:pine-tree", "game-icons:steam-locomotive",
    "game-icons:rope-bridge", "game-icons:broken-wall",
    "game-icons:brick-pile", "game-icons:falling-rocks",
    "game-icons:high-grass", "game-icons:jellyfish",
    "game-icons:waterfall", "game-icons:island",
    "game-icons:burning-embers", "game-icons:traffic-cone",
    "game-icons:pocket-watch", "game-icons:ancient-ruins",
    "fluent-emoji-flat:coral", "fluent-emoji-flat:spiral-shell",
    "fluent-emoji-flat:cloud", "fluent-emoji-flat:gem-stone",
    "fluent-emoji-flat:egg", "fluent-emoji-flat:nest-with-eggs",
    "fluent-emoji-flat:deciduous-tree", "fluent-emoji-flat:jellyfish",
    "fluent-emoji-flat:volcano", "fluent-emoji-flat:sunset",
    "fluent-emoji-flat:crystal-ball",
    "noto:bubbles", "noto:spiral-shell", "noto:cloud",
    "noto:gem-stone", "noto:egg", "noto:deciduous-tree",
})

# Unqualified stems with exactly ONE canonical. Ambiguous stems
# ("castle", "whale" — present in two vendored sets) are deliberately
# ABSENT: an unqualified filename cannot choose between sets.
_LIBRARY_FILENAME_STEMS = {
    # Vendored game-icons stems (unique in the subset).
    "bridge": "game-icons:bridge",
    "stone-bridge": "game-icons:stone-bridge",
    "chest": "game-icons:chest",
    "nest-eggs": "game-icons:nest-eggs",
    "oyster-pearl": "game-icons:oyster-pearl",
    "park-bench": "game-icons:park-bench",
    "temple-gate": "game-icons:temple-gate",
    "habitat-dome": "game-icons:habitat-dome",
    "rock-golem": "game-icons:rock-golem",
    "castle-ruins": "game-icons:castle-ruins",
    "wooden-fence": "game-icons:wooden-fence",
    "desk": "game-icons:desk",
    "desk-lamp": "game-icons:desk-lamp",
    "lava": "game-icons:lava",
    "tv-tower": "game-icons:tv-tower",
    "office-chair": "game-icons:office-chair",
    "trash-can": "game-icons:trash-can",
    "street-light": "game-icons:street-light",
    "dust-cloud": "game-icons:dust-cloud",
    "shattered-glass": "game-icons:shattered-glass",
    # Vendored noto / fluent stems unique in the subset.
    "mountain": "noto:mountain",
    "office-building": "noto:office-building",
    "palm-tree": "noto:palm-tree",
    "vertical-traffic-light": "noto:vertical-traffic-light",
    "newspaper": "fluent-emoji-flat:newspaper",
    # Support-vocabulary stems (canonical is the stem itself).
    "pedestal": "pedestal",
    "plinth": "plinth",
    "podium": "podium",
    "dais": "dais",
    "socle": "socle",
    "riser": "riser",
    "stand": "stand",
    "base": "base",
    "platform": "platform",
    "mount": "mount",
    "bracket": "bracket",
    # Painter-family stems (modules/object_painters.py, R6-E).
    "rubble": "rubble",
    "debris": "rubble",
    "cracked-ground": "cracked_ground",
    "cracked-sidewalk": "cracked_sidewalk",
    "speed-streaks": "speed_streaks",
    "speed-lines": "speed_streaks",
    "dust-burst": "dust_burst",
    "fire-hydrant": "fire_hydrant",
    "hydrant": "fire_hydrant",
    "layered-clouds": "layered_clouds",
    "tire-smoke": "tire_smoke",
    "smoke-plume": "smoke_plume",
    # REBUILD-B (2026-12-05): unqualified stems unique in the subset
    # and not equal to any registry/painter canonical.
    "zeppelin": "game-icons:zeppelin",
    "fern": "game-icons:fern",
    "dinosaur-egg": "game-icons:dinosaur-egg",
    "crystal-cluster": "game-icons:crystal-cluster",
    "floating-crystal": "game-icons:floating-crystal",
    "fluffy-cloud": "game-icons:fluffy-cloud",
    "gears": "game-icons:gears",
    "cog": "game-icons:cog",
    "lantern": "game-icons:lantern",
    "fire-gem": "game-icons:fire-gem",
    "pine-tree": "game-icons:pine-tree",
    "steam-locomotive": "game-icons:steam-locomotive",
    "rope-bridge": "game-icons:rope-bridge",
    "broken-wall": "game-icons:broken-wall",
    "brick-pile": "game-icons:brick-pile",
    "falling-rocks": "game-icons:falling-rocks",
    "high-grass": "game-icons:high-grass",
    "waterfall": "game-icons:waterfall",
    "island": "game-icons:island",
    "burning-embers": "game-icons:burning-embers",
    "traffic-cone": "game-icons:traffic-cone",
    "pocket-watch": "game-icons:pocket-watch",
    "ancient-ruins": "game-icons:ancient-ruins",
    "sunset": "fluent-emoji-flat:sunset",
    "crystal-ball": "fluent-emoji-flat:crystal-ball",
    "nest-with-eggs": "fluent-emoji-flat:nest-with-eggs",
}

# Stems investigated in R6-LIB / R6-E with NO canonical. Recorded so a
# later round does not guess one: "f1-car" is the wrong vehicle type,
# "brick"/"sidewalk"/"skyscraper" name a part / surface / horizon
# mechanism rather than a drawable object, "speed-boat" /
# "high-speed-train" are not streaks, and a bare "bệ" is ambiguous.
# REBUILD-B stems with NO unqualified canonical (recorded, never
# guessed): "coral"/"bubbles"/"spiral-shell"/"cloud"/"gem-stone"/
# "egg"/"deciduous-tree"/"jellyfish" exist in 2-3 vendored sets, so a
# bare stem cannot choose a set; "volcano" is a registry/painter
# canonical (registry volcano leads; fluent volcano is qualified-only)
# and "clock-tower" is the painter canonical clock_tower (painter
# leads; game-icons clock-tower is qualified-only). "chimney" was not
# vendored (registry _structure chimney leads).
UNMAPPED_FILENAME_STEMS = frozenset({
    "f1-car", "brick", "sidewalk", "skyscraper",
    "speed-boat", "high-speed-train", "bệ",
    "coral", "bubbles", "spiral-shell", "cloud", "gem-stone", "egg",
    "deciduous-tree", "jellyfish", "volcano", "clock-tower", "chimney",
})

_NUM_SUFFIX_RE = re.compile(r"^(?P<stem>.*?)(?:[_\-.]v?\d+|[_-]\d+[a-z]?)$")
_KNOWN_SET_PREFIXES = frozenset({
    "fluent-emoji-flat", "noto", "game-icons", "openmoji", "twemoji",
})


def _strip_filename_suffix(stem: str) -> str:
    """Strip ONE trailing numeric/version suffix (_02, -2, _v3, ...)."""
    prev = None
    cur = stem
    while prev != cur:
        prev = cur
        m = _NUM_SUFFIX_RE.match(cur)
        if m and m.group("stem"):
            cur = m.group("stem")
    return cur


def normalize_library_filename(filename: str) -> str:
    """Canonical id for a library asset filename, or "" when unmapped.

    Accepts "plinth_02.svg", "game-icons__office-chair.svg",
    "noto/whale.svg", "office_chair-2.png". Separators ("_", "-", " ")
    are equivalent; a trailing numeric/version suffix is stripped;
    an unqualified stem shared by two vendored sets (e.g. "whale")
    is ambiguous and returns "". Never raises, never guesses.
    """
    raw = str(filename or "").strip().lower()
    if not raw:
        return ""
    base = raw.replace("\\", "/").rsplit("/", 1)[-1]
    # Directory-qualified form: "noto/whale.svg" keeps its set prefix.
    parts = [p for p in raw.replace("\\", "/").split("/") if p]
    prefix = None
    if len(parts) >= 2 and parts[-2] in _KNOWN_SET_PREFIXES:
        prefix = parts[-2]
    if "." in base:
        base = base.rsplit(".", 1)[0]
    if "__" in base:
        maybe_prefix, _, name = base.partition("__")
        if maybe_prefix in _KNOWN_SET_PREFIXES:
            prefix = maybe_prefix
            base = name
    stem = _strip_filename_suffix(base).strip("-_ ")
    stem = re.sub(r"[_\s]+", "-", stem)
    if prefix:
        canon = f"{prefix}:{stem}"
        return canon if canon in _VENDORED_LIBRARY_IDS else ""
    if stem in UNMAPPED_FILENAME_STEMS:
        return ""
    return _LIBRARY_FILENAME_STEMS.get(stem, "")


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


def _structure(body: str, trim: str, top: str, accent: str) -> str:
    """One vertical-structure builder for tower/pillar/chimney.

    ``top`` selects the crown (spire / clock / flat / capital / smoke /
    dome) and the shaft proportions; every tower-like object in every
    theme is the same shaft + crown + window + door, recoloured.
    """
    if top == "capital":
        shaft = (f'<rect x="78" y="88" width="44" height="88" fill="{body}" stroke="{INK}" stroke-width="5"/>'
                 f'<rect x="58" y="74" width="84" height="18" fill="{trim}" stroke="{INK}" stroke-width="5"/>'
                 f'<rect x="66" y="172" width="68" height="14" fill="{trim}" stroke="{INK}" stroke-width="5"/>'
                 f'<line x1="78" y1="118" x2="122" y2="118" stroke="{INK}" stroke-width="3"/>')
        return shaft
    if top == "smoke":
        return (
            f'<rect x="72" y="52" width="56" height="128" fill="{body}" stroke="{INK}" stroke-width="5"/>'
            f'<rect x="64" y="38" width="72" height="18" fill="{trim}" stroke="{INK}" stroke-width="5"/>'
            f'<line x1="72" y1="92" x2="128" y2="92" stroke="{INK}" stroke-width="3"/>'
            f'<line x1="72" y1="128" x2="128" y2="128" stroke="{INK}" stroke-width="3"/>'
            f'<circle cx="100" cy="24" r="14" fill="#e2e8f0" fill-opacity="0.85" stroke="{INK}" stroke-width="3"/>'
            f'<circle cx="118" cy="12" r="9" fill="#e2e8f0" fill-opacity="0.7" stroke="{INK}" stroke-width="3"/>'
        )
    shaft = (f'<polygon points="68,62 132,62 140,180 60,180" fill="{body}" stroke="{INK}" stroke-width="5" stroke-linejoin="round"/>'
             f'<line x1="64" y1="98" x2="136" y2="98" stroke="{INK}" stroke-width="3"/>'
             f'<line x1="62" y1="134" x2="138" y2="134" stroke="{INK}" stroke-width="3"/>'
             f'<rect x="88" y="106" width="24" height="26" rx="10" fill="{INK}"/>'
             f'<path d="M86,180 L86,156 Q100,146 114,156 L114,180 Z" fill="{accent}" stroke="{INK}" stroke-width="4"/>')
    if top == "spire":
        crown = (f'<polygon points="54,64 146,64 100,12" fill="{trim}" stroke="{INK}" stroke-width="5" stroke-linejoin="round"/>'
                 f'<line x1="100" y1="12" x2="100" y2="2" stroke="{INK}" stroke-width="3"/>')
    elif top == "clock":
        crown = (f'<rect x="56" y="26" width="88" height="40" fill="{trim}" stroke="{INK}" stroke-width="5"/>'
                 f'<polygon points="50,28 150,28 100,6" fill="{trim}" stroke="{INK}" stroke-width="5" stroke-linejoin="round"/>'
                 f'<circle cx="100" cy="46" r="17" fill="#fef3c7" stroke="{INK}" stroke-width="3"/>'
                 f'<line x1="100" y1="46" x2="100" y2="34" stroke="{INK}" stroke-width="3" stroke-linecap="round"/>'
                 f'<line x1="100" y1="46" x2="109" y2="49" stroke="{INK}" stroke-width="3" stroke-linecap="round"/>')
    elif top == "dome":
        crown = (f'<path d="M56,62 Q100,6 144,62 Z" fill="{accent}" stroke="{INK}" stroke-width="5" stroke-linejoin="round"/>'
                 f'<circle cx="100" cy="8" r="5" fill="{accent}" stroke="{INK}" stroke-width="3"/>')
    else:  # flat: crenellated parapet
        crown = (f'<rect x="56" y="48" width="88" height="16" fill="{trim}" stroke="{INK}" stroke-width="5"/>'
                 f'<rect x="56" y="34" width="16" height="16" fill="{trim}" stroke="{INK}" stroke-width="4"/>'
                 f'<rect x="92" y="34" width="16" height="16" fill="{trim}" stroke="{INK}" stroke-width="4"/>'
                 f'<rect x="128" y="34" width="16" height="16" fill="{trim}" stroke="{INK}" stroke-width="4"/>')
    return shaft + crown


def _wall_fragment(body: str, trim: str, coral: bool) -> str:
    """One broad-wall builder: stone courses + crenellation + cracks.

    The coral variant keeps the same wall geometry and adds coral
    branches growing from its base, so a "coral wall" reads as a wall
    first and coral second.
    """
    out = (f'<rect x="14" y="96" width="172" height="76" fill="{body}" stroke="{INK}" stroke-width="5"/>'
           f'<rect x="14" y="80" width="24" height="18" fill="{body}" stroke="{INK}" stroke-width="4"/>'
           f'<rect x="62" y="80" width="24" height="18" fill="{body}" stroke="{INK}" stroke-width="4"/>'
           f'<rect x="110" y="80" width="24" height="18" fill="{body}" stroke="{INK}" stroke-width="4"/>'
           f'<rect x="158" y="80" width="24" height="18" fill="{body}" stroke="{INK}" stroke-width="4"/>'
           f'<line x1="14" y1="124" x2="186" y2="124" stroke="{INK}" stroke-width="3"/>'
           f'<polyline points="60,98 70,118 64,134 74,150" fill="none" stroke="{INK}" stroke-width="3"/>'
           f'<polyline points="140,98 132,116 140,132" fill="none" stroke="{INK}" stroke-width="3"/>')
    if coral:
        out += (f'<path d="M36,172 C30,150 44,142 40,128 C48,138 44,152 52,172 Z" fill="#ec4899" stroke="{INK}" stroke-width="3.5"/>'
                f'<path d="M164,172 C158,148 172,140 168,124 C176,136 172,152 180,172 Z" fill="#f97316" stroke="{INK}" stroke-width="3.5"/>'
                f'<circle cx="40" cy="124" r="6" fill="#f472b6" stroke="{INK}" stroke-width="2.5"/>'
                f'<circle cx="168" cy="120" r="6" fill="#fb923c" stroke="{INK}" stroke-width="2.5"/>')
    return out


def _bridge_fragment(deck: str, rail: str, cloud: bool) -> str:
    """One bridge builder: arched deck + piers + rails.

    The cloud variant floats (mist puffs instead of piers); stone and
    wood share the same deck/pier geometry with different colours.
    """
    out = (f'<path d="M18,138 Q100,100 182,138 L182,154 Q100,118 18,154 Z" fill="{deck}" stroke="{INK}" stroke-width="5" stroke-linejoin="round"/>'
           f'<line x1="28" y1="128" x2="28" y2="104" stroke="{INK}" stroke-width="4"/>'
           f'<line x1="100" y1="118" x2="100" y2="94" stroke="{INK}" stroke-width="4"/>'
           f'<line x1="172" y1="128" x2="172" y2="104" stroke="{INK}" stroke-width="4"/>'
           f'<path d="M28,104 Q100,82 172,104" fill="none" stroke="{rail}" stroke-width="5" stroke-linecap="round"/>'
           f'<line x1="52" y1="142" x2="52" y2="128" stroke="{INK}" stroke-width="2.5"/>'
           f'<line x1="76" y1="136" x2="76" y2="122" stroke="{INK}" stroke-width="2.5"/>'
           f'<line x1="124" y1="136" x2="124" y2="122" stroke="{INK}" stroke-width="2.5"/>'
           f'<line x1="148" y1="142" x2="148" y2="128" stroke="{INK}" stroke-width="2.5"/>')
    if cloud:
        out += (f'<ellipse cx="60" cy="168" rx="34" ry="14" fill="#ffffff" fill-opacity="0.9" stroke="#cbd5e1" stroke-width="3"/>'
                f'<ellipse cx="140" cy="168" rx="34" ry="14" fill="#f1f5f9" fill-opacity="0.9" stroke="#cbd5e1" stroke-width="3"/>')
    else:
        out += (f'<polygon points="46,154 62,154 58,186 50,186" fill="{deck}" stroke="{INK}" stroke-width="4"/>'
                f'<polygon points="138,154 154,154 150,186 142,186" fill="{deck}" stroke="{INK}" stroke-width="4"/>'
                f'<path d="M62,186 Q100,168 138,186" fill="none" stroke="{INK}" stroke-width="3"/>')
    return out


def _creature(kind: str) -> str:
    """One creature builder: shared body/head/eye/limb primitives.

    ``kind`` selects silhouette + palette + features (horns, spikes,
    wings, gear chest, cracks, tail) — a golem, robot, monster,
    dragon or dinosaur is the same set of blocks, re-posed.
    """
    eye = (f'<circle cx="86" cy="76" r="7" fill="#ffffff" stroke="{INK}" stroke-width="3"/>'
           f'<circle cx="86" cy="76" r="3" fill="{INK}"/>'
           f'<circle cx="116" cy="76" r="7" fill="#ffffff" stroke="{INK}" stroke-width="3"/>'
           f'<circle cx="116" cy="76" r="3" fill="{INK}"/>')
    if kind == "golem":
        return (
            f'<rect x="52" y="88" width="96" height="66" rx="10" fill="#78716c" stroke="{INK}" stroke-width="6"/>'
            f'<rect x="74" y="48" width="52" height="44" rx="8" fill="#57534e" stroke="{INK}" stroke-width="5"/>'
            f'<rect x="28" y="96" width="22" height="52" rx="8" fill="#57534e" stroke="{INK}" stroke-width="5"/>'
            f'<rect x="150" y="96" width="22" height="52" rx="8" fill="#57534e" stroke="{INK}" stroke-width="5"/>'
            f'<rect x="62" y="152" width="26" height="30" fill="#44403c" stroke="{INK}" stroke-width="5"/>'
            f'<rect x="112" y="152" width="26" height="30" fill="#44403c" stroke="{INK}" stroke-width="5"/>'
            f'<polyline points="78,100 92,118 84,136" fill="none" stroke="#f97316" stroke-width="4"/>'
            f'<polyline points="122,100 112,120 124,138" fill="none" stroke="#f97316" stroke-width="4"/>'
            + eye.replace("76", "66")
        )
    if kind == "robot":
        return (
            f'<rect x="58" y="86" width="84" height="64" rx="10" fill="#b45309" stroke="{INK}" stroke-width="6"/>'
            f'<rect x="72" y="42" width="56" height="44" rx="10" fill="#d97706" stroke="{INK}" stroke-width="5"/>'
            f'<line x1="100" y1="42" x2="100" y2="26" stroke="{INK}" stroke-width="4"/>'
            f'<circle cx="100" cy="22" r="7" fill="#dc2626" stroke="{INK}" stroke-width="3"/>'
            f'<rect x="80" y="54" width="40" height="14" rx="7" fill="#fef3c7" stroke="{INK}" stroke-width="3"/>'
            f'<circle cx="100" cy="118" r="16" fill="#facc15" stroke="{INK}" stroke-width="4"/>'
            f'<circle cx="100" cy="118" r="7" fill="#92400e" stroke="{INK}" stroke-width="3"/>'
            f'<rect x="36" y="94" width="20" height="44" rx="8" fill="#92400e" stroke="{INK}" stroke-width="5"/>'
            f'<rect x="144" y="94" width="20" height="44" rx="8" fill="#92400e" stroke="{INK}" stroke-width="5"/>'
            f'<rect x="66" y="148" width="24" height="32" fill="#78350f" stroke="{INK}" stroke-width="5"/>'
            f'<rect x="110" y="148" width="24" height="32" fill="#78350f" stroke="{INK}" stroke-width="5"/>'
            f'<circle cx="66" cy="96" r="3" fill="{INK}"/><circle cx="134" cy="96" r="3" fill="{INK}"/>'
        )
    if kind == "monster":
        return (
            f'<path d="M48,150 Q36,84 100,64 Q164,84 152,150 Q126,168 100,168 Q74,168 48,150 Z" fill="#312e81" stroke="{INK}" stroke-width="6" stroke-linejoin="round"/>'
            f'<polygon points="66,70 58,40 82,58" fill="#e2e8f0" stroke="{INK}" stroke-width="4" stroke-linejoin="round"/>'
            f'<polygon points="134,70 142,40 118,58" fill="#e2e8f0" stroke="{INK}" stroke-width="4" stroke-linejoin="round"/>'
            f'<polygon points="86,64 100,44 114,64" fill="#e2e8f0" stroke="{INK}" stroke-width="4" stroke-linejoin="round"/>'
            f'<circle cx="78" cy="100" r="13" fill="#fef9c3" stroke="{INK}" stroke-width="4"/>'
            f'<circle cx="78" cy="100" r="5" fill="#dc2626"/>'
            f'<circle cx="122" cy="100" r="13" fill="#fef9c3" stroke="{INK}" stroke-width="4"/>'
            f'<circle cx="122" cy="100" r="5" fill="#dc2626"/>'
            f'<path d="M74,132 Q100,146 126,132" fill="none" stroke="{INK}" stroke-width="4"/>'
            f'<polygon points="82,134 88,146 94,135" fill="#ffffff" stroke="{INK}" stroke-width="2.5"/>'
            f'<polygon points="106,135 112,146 118,134" fill="#ffffff" stroke="{INK}" stroke-width="2.5"/>'
            f'<path d="M152,140 Q178,150 176,176" fill="none" stroke="{INK}" stroke-width="6" stroke-linecap="round"/>'
            f'<rect x="66" y="164" width="24" height="18" rx="6" fill="#312e81" stroke="{INK}" stroke-width="4"/>'
            f'<rect x="110" y="164" width="24" height="18" rx="6" fill="#312e81" stroke="{INK}" stroke-width="4"/>'
        )
    if kind == "dragon":
        return (
            f'<polygon points="52,86 96,52 108,74 70,104" fill="#15803d" stroke="{INK}" stroke-width="5" stroke-linejoin="round"/>'
            f'<polygon points="108,78 150,48 142,92" fill="#16a34a" stroke="{INK}" stroke-width="5" stroke-linejoin="round"/>'
            f'<ellipse cx="104" cy="118" rx="52" ry="40" fill="#22c55e" stroke="{INK}" stroke-width="6"/>'
            f'<path d="M148,118 Q178,108 182,84" fill="none" stroke="#15803d" stroke-width="10" stroke-linecap="round"/>'
            f'<polygon points="182,84 194,72 190,92" fill="#15803d" stroke="{INK}" stroke-width="4" stroke-linejoin="round"/>'
            f'<path d="M62,118 Q40,128 30,148 Q52,146 62,138 Z" fill="#16a34a" stroke="{INK}" stroke-width="4" stroke-linejoin="round"/>'
            f'<path d="M96,156 Q104,118 100,92 L118,92 Q116,120 112,156 Z" fill="#86efac" stroke="{INK}" stroke-width="4"/>'
            f'<polygon points="88,100 108,88 118,104 96,114" fill="#16a34a" stroke="{INK}" stroke-width="4" stroke-linejoin="round"/>'
            f'<polygon points="104,88 112,70 120,88" fill="#fef9c3" stroke="{INK}" stroke-width="3.5" stroke-linejoin="round"/>'
            f'<circle cx="112" cy="98" r="4" fill="{INK}"/>'
            f'<polygon points="96,110 100,118 106,111" fill="#ffffff" stroke="{INK}" stroke-width="2"/>'
            f'<rect x="86" y="154" width="16" height="26" fill="#15803d" stroke="{INK}" stroke-width="4"/>'
            f'<rect x="118" y="154" width="16" height="26" fill="#15803d" stroke="{INK}" stroke-width="4"/>'
        )
    # dinosaur: biped with a big toothed head, small arms, long tail.
    return (
        f'<ellipse cx="98" cy="120" rx="48" ry="38" fill="#16a34a" stroke="{INK}" stroke-width="6"/>'
        f'<polygon points="58,116 22,100 30,128 58,132" fill="#15803d" stroke="{INK}" stroke-width="4" stroke-linejoin="round"/>'
        f'<polygon points="128,96 168,76 164,104 132,110" fill="#22c55e" stroke="{INK}" stroke-width="5" stroke-linejoin="round"/>'
        f'<polygon points="164,104 172,112 158,112" fill="#ffffff" stroke="{INK}" stroke-width="2"/>'
        f'<polygon points="150,108 154,116 144,112" fill="#ffffff" stroke="{INK}" stroke-width="2"/>'
        f'<circle cx="142" cy="90" r="5" fill="{INK}"/>'
        f'<polygon points="132,84 138,68 146,82" fill="#fef9c3" stroke="{INK}" stroke-width="3" stroke-linejoin="round"/>'
        f'<polygon points="96,82 104,68 112,82" fill="#fef9c3" stroke="{INK}" stroke-width="3" stroke-linejoin="round"/>'
        f'<polygon points="76,86 84,72 92,86" fill="#fef9c3" stroke="{INK}" stroke-width="3" stroke-linejoin="round"/>'
        f'<rect x="96" y="132" width="12" height="18" rx="5" fill="#15803d" stroke="{INK}" stroke-width="4"/>'
        f'<rect x="78" y="152" width="20" height="30" fill="#15803d" stroke="{INK}" stroke-width="5"/>'
        f'<rect x="112" y="152" width="20" height="30" fill="#15803d" stroke="{INK}" stroke-width="5"/>'
    )


def _whale_fragment(sky: bool) -> str:
    """Whale body from shared primitives; the sky variant adds clouds."""
    out = (
        f'<ellipse cx="100" cy="104" rx="72" ry="34" fill="#38bdf8" stroke="{INK}" stroke-width="6"/>'
        f'<ellipse cx="100" cy="116" rx="58" ry="20" fill="#bae6fd" stroke="{INK}" stroke-width="3"/>'
        f'<polygon points="164,96 188,74 186,104 188,124 164,112" fill="#0284c7" stroke="{INK}" stroke-width="5" stroke-linejoin="round"/>'
        f'<path d="M96,134 Q112,152 128,136" fill="#0284c7" stroke="{INK}" stroke-width="4" stroke-linejoin="round"/>'
        f'<circle cx="58" cy="96" r="6" fill="{INK}"/>'
        f'<path d="M44,104 Q52,112 62,108" fill="none" stroke="{INK}" stroke-width="3" stroke-linecap="round"/>'
        f'<circle cx="96" cy="56" r="7" fill="#e0f2fe" stroke="{INK}" stroke-width="3"/>'
        f'<circle cx="108" cy="44" r="5" fill="#e0f2fe" stroke="{INK}" stroke-width="3"/>'
        f'<circle cx="86" cy="42" r="4" fill="#e0f2fe" stroke="{INK}" stroke-width="3"/>'
    )
    if sky:
        out += (f'<ellipse cx="52" cy="168" rx="36" ry="13" fill="#ffffff" fill-opacity="0.9" stroke="#cbd5e1" stroke-width="3"/>'
                f'<ellipse cx="152" cy="168" rx="36" ry="13" fill="#f1f5f9" fill-opacity="0.9" stroke="#cbd5e1" stroke-width="3"/>')
    return out


def _group_fragment(member: str) -> str:
    """A herd/flock is a repeated miniature member, not one big animal."""
    if member == "flock":
        birds = ""
        for i, (bx, by, s) in enumerate(((100, 60, 1.0), (56, 88, 0.8), (144, 88, 0.8), (30, 116, 0.6), (170, 116, 0.6))):
            w = 26 * s
            birds += (f'<path d="M{bx - w:.0f},{by} Q{bx},{by - 14 * s:.0f} {bx},{by} Q{bx},{by - 14 * s:.0f} {bx + w:.0f},{by}" '
                      f'fill="none" stroke="{INK}" stroke-width="4" stroke-linecap="round"/>')
        return birds + f'<circle cx="100" cy="150" r="5" fill="{INK}"/><circle cx="70" cy="162" r="4" fill="{INK}"/><circle cx="130" cy="162" r="4" fill="{INK}"/>'
    dinos = ""
    for bx, by, s in ((100, 118, 1.0), (48, 138, 0.72), (152, 138, 0.72), (74, 160, 0.55), (126, 160, 0.55)):
        dinos += (f'<g transform="translate({bx},{by}) scale({s}) translate(-100,-100)">'
                  f'<ellipse cx="100" cy="112" rx="34" ry="24" fill="#16a34a" stroke="{INK}" stroke-width="5"/>'
                  f'<polygon points="126,96 150,84 148,104 128,108" fill="#22c55e" stroke="{INK}" stroke-width="4" stroke-linejoin="round"/>'
                  f'<polygon points="72,108 48,98 54,118 74,118" fill="#15803d" stroke="{INK}" stroke-width="4" stroke-linejoin="round"/>'
                  f'<circle cx="138" cy="94" r="3.5" fill="{INK}"/></g>')
    return (f'<ellipse cx="100" cy="176" rx="80" ry="10" fill="#d6c29f" fill-opacity="0.7"/>'
            + dinos)


def _city_fragment() -> str:
    """A miniature settlement: house row + one tower, shared geometry."""
    houses = ""
    for hx, hw, hh, col in ((24, 30, 44, "#b45309"), (58, 34, 58, "#92400e"), (96, 30, 40, "#78716c"), (130, 34, 52, "#a16207")):
        houses += (f'<rect x="{hx}" y="{150 - hh}" width="{hw}" height="{hh}" fill="{col}" stroke="{INK}" stroke-width="4"/>'
                   f'<polygon points="{hx - 4},{150 - hh} {hx + hw / 2:.0f},{150 - hh - 22} {hx + hw + 4},{150 - hh}" fill="#7c2d12" stroke="{INK}" stroke-width="4" stroke-linejoin="round"/>'
                   f'<rect x="{hx + hw // 2 - 5}" y="{150 - hh + 16}" width="10" height="12" fill="#fef9c3" stroke="{INK}" stroke-width="2.5"/>')
    return (houses
            + f'<rect x="168" y="66" width="20" height="84" fill="#57534e" stroke="{INK}" stroke-width="4"/>'
            f'<polygon points="164,68 178,44 192,68" fill="#7c2d12" stroke="{INK}" stroke-width="4" stroke-linejoin="round"/>'
            f'<line x1="178" y1="44" x2="178" y2="32" stroke="{INK}" stroke-width="3"/>'
            f'<circle cx="100" cy="30" r="8" fill="#e2e8f0" fill-opacity="0.85" stroke="{INK}" stroke-width="2.5"/>'
            f'<line x1="0" y1="150" x2="200" y2="150" stroke="{INK}" stroke-width="4"/>')


def _castle_fragment(cloud: bool) -> str:
    """Keep + two side towers + gate; the cloud variant is pale + misty."""
    body, trim, accent = ("#f8fafc", "#dbeafe", "#93c5fd") if cloud else ("#94a3b8", "#64748b", "#facc15")
    mist = (f'<ellipse cx="46" cy="172" rx="34" ry="12" fill="#ffffff" fill-opacity="0.9" stroke="#cbd5e1" stroke-width="3"/>'
            f'<ellipse cx="156" cy="172" rx="34" ry="12" fill="#f1f5f9" fill-opacity="0.9" stroke="#cbd5e1" stroke-width="3"/>') if cloud else ""
    return (
        f'<rect x="64" y="86" width="72" height="86" fill="{body}" stroke="{INK}" stroke-width="5"/>'
        f'<rect x="64" y="72" width="16" height="16" fill="{body}" stroke="{INK}" stroke-width="4"/>'
        f'<rect x="92" y="72" width="16" height="16" fill="{body}" stroke="{INK}" stroke-width="4"/>'
        f'<rect x="120" y="72" width="16" height="16" fill="{body}" stroke="{INK}" stroke-width="4"/>'
        f'<rect x="24" y="56" width="28" height="116" fill="{trim}" stroke="{INK}" stroke-width="5"/>'
        f'<polygon points="20,58 38,28 56,58" fill="{trim}" stroke="{INK}" stroke-width="4" stroke-linejoin="round"/>'
        f'<rect x="148" y="56" width="28" height="116" fill="{trim}" stroke="{INK}" stroke-width="5"/>'
        f'<polygon points="144,58 162,28 180,58" fill="{trim}" stroke="{INK}" stroke-width="4" stroke-linejoin="round"/>'
        f'<line x1="38" y1="28" x2="38" y2="16" stroke="{INK}" stroke-width="3"/>'
        f'<polygon points="38,16 54,20 38,25" fill="{accent}" stroke="{INK}" stroke-width="3"/>'
        f'<line x1="162" y1="28" x2="162" y2="16" stroke="{INK}" stroke-width="3"/>'
        f'<polygon points="162,16 178,20 162,25" fill="{accent}" stroke="{INK}" stroke-width="3"/>'
        f'<rect x="86" y="104" width="16" height="18" rx="8" fill="{INK}"/>'
        f'<path d="M88,172 L88,146 Q100,136 112,146 L112,172 Z" fill="{INK}"/>'
        + mist)


def _coral_fragment() -> str:
    return (
        f'<path d="M100,178 C96,150 104,138 100,118 C108,132 104,150 112,178 Z" fill="#ec4899" stroke="{INK}" stroke-width="4"/>'
        f'<path d="M100,150 C80,140 66,128 62,106 C80,116 92,128 100,142 Z" fill="#f97316" stroke="{INK}" stroke-width="4"/>'
        f'<path d="M100,150 C120,140 134,128 138,106 C120,116 108,128 100,142 Z" fill="#22c55e" stroke="{INK}" stroke-width="4"/>'
        f'<path d="M100,120 C92,106 88,92 90,76 C98,88 102,102 104,116 Z" fill="#f472b6" stroke="{INK}" stroke-width="4"/>'
        f'<circle cx="62" cy="102" r="8" fill="#fb923c" stroke="{INK}" stroke-width="3"/>'
        f'<circle cx="138" cy="102" r="8" fill="#4ade80" stroke="{INK}" stroke-width="3"/>'
        f'<circle cx="90" cy="72" r="7" fill="#f9a8d4" stroke="{INK}" stroke-width="3"/>'
        f'<ellipse cx="100" cy="182" rx="52" ry="8" fill="#eab308" stroke="{INK}" stroke-width="3"/>'
    )


def _volcano_fragment() -> str:
    return (
        f'<polygon points="38,178 84,64 116,64 162,178" fill="#57534e" stroke="{INK}" stroke-width="6" stroke-linejoin="round"/>'
        f'<ellipse cx="100" cy="64" rx="18" ry="8" fill="#f97316" stroke="{INK}" stroke-width="4"/>'
        f'<path d="M92,70 Q88,110 78,150 Q96,130 92,178 L108,178 Q104,130 108,100 Q104,80 108,70 Z" fill="#f97316" stroke="{INK}" stroke-width="3"/>'
        f'<circle cx="100" cy="42" r="13" fill="#e2e8f0" fill-opacity="0.85" stroke="{INK}" stroke-width="3"/>'
        f'<circle cx="116" cy="28" r="9" fill="#e2e8f0" fill-opacity="0.7" stroke="{INK}" stroke-width="3"/>'
        f'<polyline points="52,120 66,112 74,122" fill="none" stroke="{INK}" stroke-width="3"/>'
        f'<polyline points="130,140 142,132 150,142" fill="none" stroke="{INK}" stroke-width="3"/>'
    )


def _dome_fragment() -> str:
    return (
        f'<path d="M30,150 Q100,58 170,150 Z" fill="#bae6fd" fill-opacity="0.55" stroke="{INK}" stroke-width="5" stroke-linejoin="round"/>'
        f'<path d="M100,58 L100,150 M58,86 L142,86 M44,118 L156,118" fill="none" stroke="{INK}" stroke-width="3"/>'
        f'<rect x="72" y="120" width="18" height="30" fill="#78716c" stroke="{INK}" stroke-width="3.5"/>'
        f'<rect x="110" y="120" width="18" height="30" fill="#78716c" stroke="{INK}" stroke-width="3.5"/>'
        f'<rect x="20" y="150" width="160" height="14" fill="#64748b" stroke="{INK}" stroke-width="4"/>'
        f'<path d="M52,92 Q70,70 92,64" fill="none" stroke="#ffffff" stroke-width="5" stroke-linecap="round"/>'
    )


def _temple_fragment() -> str:
    return (
        f'<polygon points="30,74 100,30 170,74" fill="#d6c29f" stroke="{INK}" stroke-width="5" stroke-linejoin="round"/>'
        f'<circle cx="100" cy="58" r="8" fill="#facc15" stroke="{INK}" stroke-width="3"/>'
        f'<rect x="30" y="74" width="140" height="10" fill="#c08e44" stroke="{INK}" stroke-width="4"/>'
        + "".join(f'<rect x="{cx}" y="84" width="14" height="66" fill="#e6be7a" stroke="{INK}" stroke-width="4"/>' for cx in (40, 72, 114, 146))
        + f'<rect x="88" y="110" width="24" height="40" fill="{INK}"/>'
        f'<rect x="30" y="150" width="140" height="10" fill="#c08e44" stroke="{INK}" stroke-width="4"/>'
        f'<rect x="22" y="160" width="156" height="10" fill="#a16207" stroke="{INK}" stroke-width="4"/>'
    )


def _egg_fragment() -> str:
    return (
        f'<path d="M100,42 Q142,96 138,140 Q134,176 100,176 Q66,176 62,140 Q58,96 100,42 Z" fill="#fef3c7" stroke="{INK}" stroke-width="6"/>'
        f'<circle cx="84" cy="104" r="5" fill="#d97706"/><circle cx="116" cy="118" r="5" fill="#d97706"/>'
        f'<circle cx="98" cy="142" r="5" fill="#d97706"/><circle cx="110" cy="84" r="4" fill="#d97706"/>'
        f'<polyline points="72,128 86,118 96,130 110,120" fill="none" stroke="{INK}" stroke-width="3"/>'
    )


def _nest_fragment() -> str:
    eggs = "".join(
        f'<ellipse cx="{cx}" cy="{cy}" rx="13" ry="17" fill="#fef3c7" stroke="{INK}" stroke-width="3.5"/>'
        for cx, cy in ((78, 118), (100, 106), (122, 118)))
    return (
        f'<path d="M44,132 Q100,108 156,132 L148,166 Q100,182 52,166 Z" fill="#92400e" stroke="{INK}" stroke-width="5"/>'
        f'<path d="M52,140 Q100,124 148,140 M58,152 Q100,138 142,152" fill="none" stroke="#78350f" stroke-width="3"/>'
        + eggs
        + f'<path d="M60,108 Q70,92 84,90 M140,108 Q130,92 116,90" fill="none" stroke="#16a34a" stroke-width="4" stroke-linecap="round"/>'
    )


def _pearl_fragment() -> str:
    return (
        f'<path d="M52,128 Q100,96 148,128 L140,166 Q100,182 60,166 Z" fill="#f472b6" stroke="{INK}" stroke-width="5" stroke-linejoin="round"/>'
        f'<path d="M60,136 Q100,112 140,136" fill="none" stroke="#be185d" stroke-width="3"/>'
        f'<circle cx="100" cy="84" r="38" fill="#fdf4ff" stroke="{INK}" stroke-width="5"/>'
        f'<ellipse cx="86" cy="70" rx="12" ry="8" fill="#ffffff" transform="rotate(-24 86 70)"/>'
        f'<circle cx="114" cy="96" r="5" fill="#f0abfc"/>'
    )


def _airship_fragment() -> str:
    return (
        f'<ellipse cx="100" cy="76" rx="72" ry="30" fill="#e2e8f0" stroke="{INK}" stroke-width="6"/>'
        f'<path d="M36,70 Q100,52 164,70" fill="none" stroke="#dc2626" stroke-width="6"/>'
        f'<path d="M36,84 Q100,66 164,84" fill="none" stroke="#dc2626" stroke-width="6"/>'
        f'<polygon points="164,66 182,76 164,86" fill="#dc2626" stroke="{INK}" stroke-width="4" stroke-linejoin="round"/>'
        f'<rect x="76" y="112" width="48" height="30" rx="8" fill="#92400e" stroke="{INK}" stroke-width="5"/>'
        f'<line x1="86" y1="106" x2="86" y2="112" stroke="{INK}" stroke-width="3"/>'
        f'<line x1="114" y1="106" x2="114" y2="112" stroke="{INK}" stroke-width="3"/>'
        f'<circle cx="136" cy="128" r="10" fill="none" stroke="{INK}" stroke-width="3"/>'
        f'<line x1="136" y1="116" x2="136" y2="140" stroke="{INK}" stroke-width="3" stroke-linecap="round"/>'
        f'<line x1="128" y1="128" x2="144" y2="128" stroke="{INK}" stroke-width="3" stroke-linecap="round"/>'
        f'<rect x="84" y="120" width="10" height="12" fill="#fef9c3" stroke="{INK}" stroke-width="2.5"/>'
        f'<rect x="106" y="120" width="10" height="12" fill="#fef9c3" stroke="{INK}" stroke-width="2.5"/>'
    )


def _pedestal_fragment() -> str:
    return (
        f'<rect x="56" y="166" width="88" height="14" fill="#475569" stroke="{INK}" stroke-width="5"/>'
        f'<polygon points="72,166 128,166 118,84 82,84" fill="#64748b" stroke="{INK}" stroke-width="5" stroke-linejoin="round"/>'
        f'<rect x="66" y="68" width="68" height="18" rx="4" fill="#94a3b8" stroke="{INK}" stroke-width="5"/>'
        f'<line x1="80" y1="110" x2="120" y2="110" stroke="{INK}" stroke-width="3"/>'
        f'<line x1="78" y1="138" x2="122" y2="138" stroke="{INK}" stroke-width="3"/>'
    )


def _jewel_fragment() -> str:
    return (
        f'<polygon points="100,44 140,84 118,158 82,158 60,84" fill="#38bdf8" stroke="{INK}" stroke-width="6" stroke-linejoin="round"/>'
        f'<polygon points="100,44 140,84 100,104 60,84" fill="#7dd3fc" stroke="{INK}" stroke-width="3"/>'
        f'<line x1="100" y1="104" x2="100" y2="158" stroke="{INK}" stroke-width="3"/>'
        f'<line x1="82" y1="158" x2="100" y2="104" stroke="{INK}" stroke-width="3"/>'
        f'<line x1="118" y1="158" x2="100" y2="104" stroke="{INK}" stroke-width="3"/>'
        f'<polygon points="152,52 156,62 166,66 156,70 152,80 148,70 138,66 148,62" fill="#fef9c3" stroke="{INK}" stroke-width="2"/>'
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
    # Stream B (until-clean): the tower / creature / bridge / castle /
    # herd families are drawn by the parameterised painters in
    # modules/object_painters.py (pose / palette / variant / count),
    # consulted here with default parameters. The old single-drawing
    # builders below are kept for compatibility but no longer feed
    # the registry: at frame scale their fragments read as small
    # icons, which is exactly how tower / robot / monster / bridge /
    # castle stayed invisible in the verification renders.
    "tower": lambda: _paint("tower"),
    "clock_tower": lambda: _paint("clock_tower"),
    "stone_tower": lambda: _paint("stone_tower"),
    "cloud_tower": lambda: _paint("cloud_tower"),
    "pillar": lambda: _structure("#d6c29f", "#c08e44", "capital", "#a16207"),
    "chimney": lambda: _structure("#b45309", "#78350f", "smoke", "#451a03"),
    "wall": lambda: _wall_fragment("#94a3b8", "#64748b", False),
    "coral_wall": lambda: _wall_fragment("#78716c", "#57534e", True),
    "bridge": lambda: _paint("bridge"),
    "stone_bridge": lambda: _paint("stone_bridge"),
    "wooden_bridge": lambda: _paint("wooden_bridge"),
    "cloud_bridge": lambda: _paint("cloud_bridge"),
    "whale": lambda: _whale_fragment(False),
    "sky_whale": lambda: _whale_fragment(True),
    "golem": lambda: _creature("golem"),
    "robot": lambda: _paint("robot"),
    "monster": lambda: _paint("monster"),
    "dragon": lambda: _creature("dragon"),
    "dinosaur": lambda: _creature("dinosaur"),
    "herd": lambda: _paint("herd"),
    "flock": lambda: _paint("flock"),
    "city": _city_fragment,
    "castle": lambda: _paint("castle"),
    "cloud_castle": lambda: _paint("cloud_castle"),
    "coral": _coral_fragment,
    "volcano": _volcano_fragment,
    "dome": _dome_fragment,
    "temple": _temple_fragment,
    "egg": _egg_fragment,
    "nest": _nest_fragment,
    "pearl": _pearl_fragment,
    "airship": _airship_fragment,
    "pedestal": _pedestal_fragment,
    "jewel": _jewel_fragment,
    # Stream B (until-clean): sun / sunset / lake / cliff painters.
    "sun": lambda: _paint("sun"),
    "sunset_sun": lambda: _paint("sunset_sun"),
    "lake": lambda: _paint("lake"),
    "cliff": lambda: _paint("cliff"),
}


def _paint(canonical: str, params=None) -> str:
    """Parameterised painter fragment (default parameters).

    Lazy import: object_painters.py imports nothing from the repo,
    but keeping the import here mirrors the registry's existing
    lazy-import style and keeps module import order irrelevant.
    """
    from modules.object_painters import paint_object
    return paint_object(canonical, params)

HAND_DRAWN_QUERIES = frozenset(_FRAGMENTS)


def _wrap(canonical: str, inner: str, cx: float, cy: float, size_px: float,
          rot_deg: float = 0.0, flip_x: bool = False, plan: bool = False,
          width_px: float = None, height_px: float = None) -> str:
    """Wrap a 200x200 fragment at a canvas position.

    Square by default (``size_px`` scales both axes, as before). When
    a caller supplies an explicit rectangle (a scene-diagram object
    with w/h), the fragment scales non-uniformly to that box: a tall
    tower stays tall, a wide bridge stays wide, instead of both
    being squeezed into the same square.
    """
    if width_px is not None and height_px is not None:
        sx = (-1 if flip_x else 1) * max(8.0, float(width_px)) / 200.0
        sy = max(8.0, float(height_px)) / 200.0
        k = sy
    else:
        k = max(8.0, float(size_px)) / 200.0
        sx = -k if flip_x else k
        sy = k
    marker = "data-plan-focal" if plan else "data-focal"
    return (
        f'<g {marker}="{canonical}" data-focal-source="hand_drawn" '
        f'transform="translate({cx:.1f},{cy:.1f}) rotate({float(rot_deg):.1f}) scale({sx:.4f},{sy:.4f}) translate(-100,-100)">'
        f"{inner}</g>"
    )


def resolve_focal_fragment(query: str, x_norm: float, y_norm: float,
                           size_px: float = 220.0, rot_deg: float = 0.0,
                           flip_x: bool = False, embed_fn=None,
                           painter_params=None, width_px: float = None,
                           height_px: float = None) -> tuple[str, str]:
    """Return (svg_group, source) for one focal prop.

    Registry first, then a parameterised painter for painter
    canonicals outside the registry; Iconify only when neither has
    the query. ``embed_fn`` overrides the Iconify call (the compile
    path passes the call-time ``scene_architect`` attribute so
    monkeypatch harnesses keep intercepting fallback queries).
    ``painter_params`` / ``width_px`` / ``height_px`` are honoured
    only on the parameterised-painter path; every other caller keeps
    the exact old behaviour (square, default parameters).
    """
    canonical = canonical_query(query)
    cx = max(0.0, min(1.0, float(x_norm))) * 1080.0
    cy = max(0.0, min(1.0, float(y_norm))) * 1920.0
    from modules.object_painters import PAINTER_CANONICALS
    if canonical and canonical in _FRAGMENTS:
        if canonical in PAINTER_CANONICALS:
            inner = _paint(canonical, painter_params)
        else:
            inner = _FRAGMENTS[canonical]()
        return _wrap(canonical, inner, cx, cy, size_px, rot_deg, flip_x,
                     width_px=width_px, height_px=height_px), "hand_drawn"
    # DRAWPATH-B: painter canonicals that are NOT registry fragments
    # (clouds / rubble / smoke / speed streaks / ...) reach their
    # parameterised painter here, with the same _paint /
    # painter_params / width_px / height_px handling and the same
    # "hand_drawn" source as the fragments above. _FRAGMENTS is
    # deliberately NOT extended: HAND_DRAWN_QUERIES keeps its
    # separate registry-only meaning, and the library-first order
    # in scene_architect.resolve_scene_object_fragment is untouched
    # (this function is only its step-3 fallback). An empty painter
    # result falls through to Iconify, as before.
    if canonical and canonical in PAINTER_CANONICALS:
        inner = _paint(canonical, painter_params)
        if inner:
            return _wrap(canonical, inner, cx, cy, size_px, rot_deg, flip_x,
                         width_px=width_px, height_px=height_px), "hand_drawn"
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
    # Fix-6 Stream B: flat glyphs for the new families, in the same
    # footprint style (outline + one identifying mark). Sky objects
    # deliberately have NO glyph here: a sun/moon/cloud has no
    # footprint on a map, and the plan builder drops it with a note
    # instead of drawing a placeholder square.
    if canonical in ("tower", "stone_tower", "cloud_tower"):
        return (f'<rect x="48" y="48" width="104" height="104" fill="#94a3b8" stroke="{INK}" stroke-width="6"/>'
                f'<polygon points="100,48 72,26 128,26" fill="#64748b" stroke="{INK}" stroke-width="4" stroke-linejoin="round"/>'
                f'<circle cx="100" cy="100" r="18" fill="#f1f5f9" stroke="{INK}" stroke-width="3"/>')
    if canonical == "clock_tower":
        return (f'<rect x="48" y="48" width="104" height="104" fill="#94a3b8" stroke="{INK}" stroke-width="6"/>'
                f'<circle cx="100" cy="100" r="42" fill="#fef3c7" stroke="{INK}" stroke-width="5"/>'
                f'<line x1="100" y1="100" x2="100" y2="72" stroke="{INK}" stroke-width="4" stroke-linecap="round"/>'
                f'<line x1="100" y1="100" x2="122" y2="108" stroke="{INK}" stroke-width="4" stroke-linecap="round"/>')
    if canonical == "pillar":
        return (f'<rect x="72" y="72" width="56" height="56" fill="#d6c29f" stroke="{INK}" stroke-width="6"/>'
                f'<circle cx="100" cy="100" r="14" fill="#c08e44" stroke="{INK}" stroke-width="3"/>')
    if canonical == "chimney":
        return (f'<rect x="70" y="70" width="60" height="60" fill="#b45309" stroke="{INK}" stroke-width="6"/>'
                f'<circle cx="100" cy="46" r="10" fill="#e2e8f0" stroke="{INK}" stroke-width="3"/>')
    if canonical in ("wall", "coral_wall"):
        dots = (f'<circle cx="60" cy="100" r="8" fill="#ec4899" stroke="{INK}" stroke-width="3"/>'
                f'<circle cx="140" cy="100" r="8" fill="#f97316" stroke="{INK}" stroke-width="3"/>') if canonical == "coral_wall" else ""
        return (f'<rect x="30" y="82" width="140" height="36" fill="#94a3b8" stroke="{INK}" stroke-width="6"/>'
                f'<rect x="30" y="66" width="20" height="18" fill="#94a3b8" stroke="{INK}" stroke-width="4"/>'
                f'<rect x="90" y="66" width="20" height="18" fill="#94a3b8" stroke="{INK}" stroke-width="4"/>'
                f'<rect x="150" y="66" width="20" height="18" fill="#94a3b8" stroke="{INK}" stroke-width="4"/>' + dots)
    if canonical in ("bridge", "stone_bridge", "wooden_bridge", "cloud_bridge"):
        return (f'<rect x="24" y="84" width="152" height="32" fill="#94a3b8" stroke="{INK}" stroke-width="6"/>'
                f'<line x1="24" y1="84" x2="176" y2="84" stroke="{INK}" stroke-width="4"/>'
                f'<path d="M70,116 Q100,96 130,116" fill="none" stroke="{INK}" stroke-width="4"/>')
    if canonical in ("golem", "robot", "monster", "dragon", "dinosaur"):
        col = {"golem": "#78716c", "robot": "#b45309", "monster": "#312e81", "dragon": "#22c55e", "dinosaur": "#16a34a"}[canonical]
        return (f'<ellipse cx="100" cy="104" rx="62" ry="40" fill="{col}" stroke="{INK}" stroke-width="6"/>'
                f'<circle cx="148" cy="84" r="22" fill="{col}" stroke="{INK}" stroke-width="5"/>'
                f'<circle cx="154" cy="80" r="5" fill="{INK}"/>')
    if canonical in ("whale", "sky_whale"):
        return (f'<ellipse cx="100" cy="100" rx="70" ry="28" fill="#38bdf8" stroke="{INK}" stroke-width="6"/>'
                f'<polygon points="162,92 186,74 186,126 162,108" fill="#0284c7" stroke="{INK}" stroke-width="4" stroke-linejoin="round"/>'
                f'<circle cx="58" cy="94" r="5" fill="{INK}"/>')
    if canonical == "herd":
        return "".join(
            f'<ellipse cx="{cx}" cy="{cy}" rx="29" ry="18" fill="#16a34a" stroke="{INK}" stroke-width="4"/>'
            for cx, cy in ((100, 66), (50, 102), (150, 102), (66, 142), (134, 142)))
    if canonical == "flock":
        return "".join(
            f'<path d="M{cx - 14},{cy} Q{cx},{cy - 10} {cx},{cy} Q{cx},{cy - 10} {cx + 14},{cy}" fill="none" stroke="{INK}" stroke-width="4" stroke-linecap="round"/>'
            for cx, cy in ((100, 70), (62, 100), (138, 100), (76, 130), (124, 130)))
    if canonical == "city":
        grid = "".join(
            f'<rect x="{46 + (i % 3) * 38}" y="{52 + (i // 3) * 38}" width="26" height="26" fill="#b45309" stroke="{INK}" stroke-width="3"/>'
            for i in range(9))
        return grid + f'<circle cx="100" cy="100" r="12" fill="#facc15" stroke="{INK}" stroke-width="3"/>'
    if canonical in ("castle", "cloud_castle"):
        return (f'<rect x="56" y="56" width="88" height="88" fill="#94a3b8" stroke="{INK}" stroke-width="6"/>'
                f'<circle cx="56" cy="56" r="16" fill="#64748b" stroke="{INK}" stroke-width="4"/>'
                f'<circle cx="144" cy="56" r="16" fill="#64748b" stroke="{INK}" stroke-width="4"/>'
                f'<circle cx="56" cy="144" r="16" fill="#64748b" stroke="{INK}" stroke-width="4"/>'
                f'<circle cx="144" cy="144" r="16" fill="#64748b" stroke="{INK}" stroke-width="4"/>'
                f'<circle cx="100" cy="100" r="12" fill="#facc15" stroke="{INK}" stroke-width="3"/>')
    if canonical == "coral":
        return "".join(
            f'<circle cx="{cx}" cy="{cy}" r="16" fill="{col}" stroke="{INK}" stroke-width="4"/>'
            for (cx, cy), col in (((72, 84), "#ec4899"), ((128, 84), "#f97316"), ((100, 124), "#22c55e")))
    if canonical == "volcano":
        return (f'<circle cx="100" cy="100" r="56" fill="#57534e" stroke="{INK}" stroke-width="6"/>'
                f'<circle cx="100" cy="100" r="20" fill="#f97316" stroke="{INK}" stroke-width="4"/>')
    if canonical == "dome":
        return (f'<circle cx="100" cy="100" r="56" fill="#bae6fd" stroke="{INK}" stroke-width="6"/>'
                f'<rect x="80" y="84" width="40" height="32" fill="#78716c" stroke="{INK}" stroke-width="3"/>')
    if canonical == "temple":
        return (f'<rect x="48" y="60" width="104" height="80" fill="#e6be7a" stroke="{INK}" stroke-width="6"/>'
                f'<line x1="72" y1="60" x2="72" y2="140" stroke="{INK}" stroke-width="4"/>'
                f'<line x1="100" y1="60" x2="100" y2="140" stroke="{INK}" stroke-width="4"/>'
                f'<line x1="128" y1="60" x2="128" y2="140" stroke="{INK}" stroke-width="4"/>')
    if canonical == "egg":
        return f'<ellipse cx="100" cy="100" rx="36" ry="48" fill="#fef3c7" stroke="{INK}" stroke-width="6"/>'
    if canonical == "nest":
        return (f'<circle cx="100" cy="100" r="48" fill="none" stroke="#92400e" stroke-width="14"/>'
                f'<circle cx="84" cy="96" r="10" fill="#fef3c7" stroke="{INK}" stroke-width="3"/>'
                f'<circle cx="112" cy="96" r="10" fill="#fef3c7" stroke="{INK}" stroke-width="3"/>'
                f'<circle cx="98" cy="110" r="10" fill="#fef3c7" stroke="{INK}" stroke-width="3"/>')
    if canonical == "pearl":
        return (f'<circle cx="100" cy="100" r="34" fill="#fdf4ff" stroke="{INK}" stroke-width="6"/>'
                f'<circle cx="88" cy="88" r="8" fill="#ffffff"/>')
    if canonical == "airship":
        return (f'<ellipse cx="100" cy="84" rx="58" ry="26" fill="#e2e8f0" stroke="{INK}" stroke-width="6"/>'
                f'<rect x="80" y="118" width="40" height="22" rx="6" fill="#92400e" stroke="{INK}" stroke-width="4"/>')
    if canonical == "pedestal":
        return (f'<rect x="58" y="58" width="84" height="84" fill="#64748b" stroke="{INK}" stroke-width="6"/>'
                f'<rect x="76" y="76" width="48" height="48" fill="#94a3b8" stroke="{INK}" stroke-width="4"/>')
    if canonical == "jewel":
        return (f'<polygon points="100,46 140,84 118,154 82,154 60,84" fill="#38bdf8" stroke="{INK}" stroke-width="6" stroke-linejoin="round"/>'
                f'<polygon points="100,46 140,84 100,102 60,84" fill="#7dd3fc" stroke="{INK}" stroke-width="3"/>')
    if canonical == "lake":
        return (f'<ellipse cx="100" cy="100" rx="86" ry="54" fill="#d6c29f" stroke="{INK}" stroke-width="6"/>'
                f'<ellipse cx="100" cy="100" rx="72" ry="44" fill="#38bdf8" stroke="{INK}" stroke-width="5"/>'
                f'<path d="M48,96 Q100,84 152,96" fill="none" stroke="#e0f2fe" stroke-width="4" stroke-linecap="round"/>'
                f'<path d="M60,114 Q100,104 140,114" fill="none" stroke="#e0f2fe" stroke-width="4" stroke-linecap="round"/>')
    if canonical == "cliff":
        return (f'<polygon points="36,24 164,24 172,176 28,176" fill="#78716c" stroke="{INK}" stroke-width="6" stroke-linejoin="round"/>'
                f'<path d="M32,64 Q100,52 168,64" fill="none" stroke="{INK}" stroke-width="3"/>'
                f'<path d="M30,112 Q100,100 170,112" fill="none" stroke="{INK}" stroke-width="3"/>'
                f'<polyline points="100,32 92,76 104,100 94,140" fill="none" stroke="{INK}" stroke-width="3"/>')
    # Sky objects (sun / sunset) deliberately have NO footprint glyph:
    # a sun has no footprint on a map, and the plan builder drops it
    # with a note instead of drawing a placeholder square.
    return ""


def plan_view_fragment_for_query(query: str, cx: float, cy: float, s: float) -> tuple[str, str]:
    """Flat plan-view glyph for a focal query: (svg, source).

    Source is "hand_drawn" for registry objects, or
    "dropped:unmapped:<label>" when no registry glyph exists for the
    query — in that case NO drawing is returned at all. A generic
    dashed-circle + grey-square footprint used to be drawn for
    unmapped queries; it read on screen as an unexplained placeholder
    square (F1 S02 in the algverify render) and is deliberately gone:
    drawing nothing, with the drop recorded by the caller in
    ``data-plan-view-notes``, is the honest behaviour. "none" is never
    returned: the drop reason is the record.
    """
    canonical = canonical_query(query)
    if canonical:
        inner = _plan_symbol(canonical)
        if inner:
            return _wrap(canonical, inner, cx, cy, 200.0 * float(s), plan=True), "hand_drawn"
    label = _norm_query(query) or "prop"
    return "", f"dropped:unmapped:{label}"
