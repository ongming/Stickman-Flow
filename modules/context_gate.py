"""
context_gate.py — ONE shared context gate for every keyword -> image channel.

Every channel that turns words into pictures (world-recipe focal props,
animated-asset inference, cartoon context props, plan-view assets) must
ask this module whether an object belongs in the shot's *place* before
drawing it. The rule is mechanism-level, never topic-level:

* Location comes from the shot's ``world_theme`` + its recipe
  (shell / floor / horizon) + spatial phrases in ``bg_description``.
  ``bg_description`` is the one field that must describe the empty
  environment (see script_gen prompt rule 5), so its location phrases
  are evidence. ``narration`` / ``title`` / ``_topic`` are NOT location
  evidence: a narration may *talk about* Earth, gold or ghosts while the
  character stands on a city street — that must never summon a planet,
  a gold pile or a ghost into the street shot.
* Objects are classified by spatial kind (celestial / sea / shore /
  sky / table / wall / city vehicle / desert / ice / lava /
  anatomical / sky-object). A kind is banned per THEME FAMILY, never
  per topic name. Unknown kinds are allowed: the gate only blocks
  kinds it recognises as misplaced, so open vocabulary keeps working.

Pure stdlib, no repo imports: every module may import it at top level
without creating an import cycle.
"""

import re
from typing import Optional

# ── Theme families ────────────────────────────────────────────────────────
# A family is a kind of place (mechanism), not a topic. Two different
# episodes in the same family share the same bans.

_THEME_FAMILY = {
    "outer_space": "space",
    "underwater_ocean": "water",
    "swimming_pool": "water",
    "flooded_room": "water",
    "volcano_lava": "lava",
    "arctic_snow": "ice",
    "desert_heat": "desert",
    "sky_clouds": "sky",
    "forest_jungle": "forest",
    "nature_park": "forest",
    "city_street": "city",
    "cyberpunk_alley": "city",
    "rooftop_skyline": "city",
    "steampunk_city": "city",
    "ancient_ruins": "ruins",
    "underground_bunker": "underground",
    "dramatic_void": "void",
    "pitch_black_void": "void",
    "human_body_inside": "anatomical",
    "inside_brain": "anatomical",
    "bloodstream": "anatomical",
    "stomach_interior": "anatomical",
    "lungs_airway": "anatomical",
    "cellular_micro": "anatomical",
}

_INTERIOR_THEMES = frozenset({
    "bedroom_night", "living_room", "kitchen_fridge", "dining_room",
    "work_office", "science_lab", "hospital_room", "school_classroom",
    "bathroom_mirror", "bathroom_bathtub", "elevator_cabin",
    "supermarket_pizza", "gym_fitness", "subway_train", "bank_vault",
    "courtroom_trial", "airplane_cabin", "server_datacenter",
    "haunted_mansion",
})

_OPEN_SKY_FAMILIES = frozenset({
    "space", "water", "lava", "ice", "desert", "sky", "forest", "city",
    "ruins", "coastal", "generic",
})


def theme_family_for_theme(theme: str) -> str:
    """Map one theme name to its place family (``generic`` when unknown)."""
    t = str(theme or "").strip().lower()
    if t in _INTERIOR_THEMES:
        return "interior"
    return _THEME_FAMILY.get(t, "generic")


# ── Location evidence from bg_description / recipe ────────────────────────
# Only explicit *location* phrases count. A bare object word ("planet",
# "Earth", "sea") is not a location statement; the phrases below are.

_SPACE_PHRASES = (
    "outer space", "in space", "deep space", "in orbit", "in the void of space",
    "ngoài vũ trụ", "ngoài không gian", "trong vũ trụ", "trong không gian",
    "trạm vũ trụ", "space station",
)
_WATER_PHRASES = (
    "underwater", "under the sea", "under the water", "beneath the sea",
    "beneath the waves", "on the water", "in the water", "ocean floor",
    "seabed", "sea floor", "dưới nước", "dưới đáy biển", "đáy biển",
    "dưới mặt nước", "lòng đại dương", "dưới đại dương",
    "harbor", "harbour", "dock", "pier", "bến cảng", "cảng biển",
)
_SHORE_PHRASES = (
    "beach", "shore", "shoreline", "seaside", "coast", "coastline",
    "island", "hòn đảo", "đảo",
    "bờ biển", "bãi biển", "bãi cát", "bờ cát", "vịnh biển",
)
_DESERT_PHRASES = ("desert", "sa mạc", "dunes", "cồn cát", "oasis")
_ICE_PHRASES = ("snow", "ice", "frozen", "blizzard", "tuyết", "băng giá", "đóng băng")
_FOREST_PHRASES = ("forest", "jungle", "rừng", "cây cối")
_LAVA_PHRASES = ("lava", "magma", "volcano", "dung nham", "núi lửa")
_ROAD_PHRASES = ("road", "highway", "street", "avenue", "đường phố", "xa lộ", "đường cao tốc")


def _has_phrase(text: str, phrases) -> bool:
    if not text:
        return False
    low = str(text).lower()
    return any(p in low for p in phrases)


def _recipe_family(recipe) -> Optional[str]:
    if not isinstance(recipe, dict):
        return None
    shell = str(recipe.get("shell") or "").lower()
    floor_mat = str(recipe.get("floor_mat") or "").lower()
    horizon = str(recipe.get("horizon") or "").lower()
    if shell == "underwater":
        return "water"
    if shell in ("interior_room", "corridor"):
        return "interior"
    if shell == "organic_cavity":
        return "underground"
    if shell == "aerial_sky":
        return "sky"
    if horizon == "starfield_planet":
        return "space"
    if horizon == "ocean_waves":
        return "coastal"
    if floor_mat == "water_surface":
        return "water"
    if floor_mat == "sand_dune" and horizon == "ocean_waves":
        return "coastal"
    return None


def _bg_spatial_family(bg_description: str) -> Optional[str]:
    """Strongest explicit location family named by bg_description, if any."""
    bg = str(bg_description or "")
    if _has_phrase(bg, _SPACE_PHRASES):
        return "space"
    if _has_phrase(bg, _WATER_PHRASES):
        return "water"
    if _has_phrase(bg, _SHORE_PHRASES):
        return "coastal"
    if _has_phrase(bg, _LAVA_PHRASES):
        return "lava"
    if _has_phrase(bg, _ICE_PHRASES):
        return "ice"
    if _has_phrase(bg, _DESERT_PHRASES):
        return "desert"
    if _has_phrase(bg, _FOREST_PHRASES):
        return "forest"
    return None


def theme_family_for_scene(scene, theme: str = "") -> str:
    """Place family for a shot: theme first, explicit bg location second.

    An explicit outer-space / underwater location statement in
    ``bg_description`` promotes the family (the theme may lag behind a
    location the description actually depicts); every other bg family
    only fills in when the theme is unknown/generic. Recipe shell /
    floor / horizon fills in the same generic case. Narration is never
    consulted: it talks about concepts, not places.
    """
    if not isinstance(scene, dict):
        scene = {}
    th = str(theme or scene.get("world_theme") or "").strip().lower()
    family = theme_family_for_theme(th)
    bg = str(scene.get("bg_description") or "")
    bg_family = _bg_spatial_family(bg)
    if bg_family in ("space", "water") and bg_family != family:
        return bg_family
    if family == "generic":
        if bg_family:
            return bg_family
        recipe = scene.get("world_recipe")
        rf = _recipe_family(recipe)
        if rf:
            return rf
    return family


def location_evidence(scene, family: str = "") -> dict:
    """Spatial booleans for a shot, from family + recipe + bg_description.

    ``has_water`` / ``has_shore`` are the sea-object licence: a ship or
    an anchor needs water or a shore in the shot, not merely a theme
    whose name sounds wet. ``is_indoor`` is the table/wall-prop licence.
    """
    if not isinstance(scene, dict):
        scene = {}
    fam = family or theme_family_for_scene(scene)
    bg = str(scene.get("bg_description") or "")
    recipe = scene.get("world_recipe") if isinstance(scene.get("world_recipe"), dict) else {}
    floor_mat = str(recipe.get("floor_mat") or "").lower()
    horizon = str(recipe.get("horizon") or "").lower()
    has_water = (
        fam in ("water", "coastal")
        or floor_mat == "water_surface"
        or horizon == "ocean_waves"
        or _has_phrase(bg, _WATER_PHRASES)
        or _has_phrase(bg, ("ocean", "sea", "river", "lake", "đại dương", "biển", "sông", "hồ nước"))
    )
    has_shore = (
        fam == "coastal"
        or _has_phrase(bg, _SHORE_PHRASES)
        or (floor_mat == "sand_dune" and horizon == "ocean_waves")
    )
    return {
        "family": fam,
        "has_water": bool(has_water),
        "has_shore": bool(has_shore),
        "is_indoor": fam in ("interior", "underground"),
        "is_space": fam == "space",
        "is_underwater": fam == "water" or _has_phrase(bg, _WATER_PHRASES),
        "has_open_sky": fam in _OPEN_SKY_FAMILIES,
        "has_road": _has_phrase(bg, _ROAD_PHRASES) or fam == "city",
        "has_ice": fam == "ice" or _has_phrase(bg, _ICE_PHRASES),
        "has_lava": fam == "lava" or _has_phrase(bg, _LAVA_PHRASES),
        "has_desert": fam == "desert" or _has_phrase(bg, _DESERT_PHRASES),
    }


# ── Object classification ─────────────────────────────────────────────────
# (kind, phrases) — whole-word/phrase match on the normalised query.
# Order matters: flying/sky-modified ships are sky objects, not sea ones.

def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(text or "").lower()).strip()


# ── Lightning evidence (Stream C, fix-6) ──────────────────────────────────
# A lightning bolt is a *specific* object, not weather ambience: every
# channel that can draw one (storm sky painter, flash atmosphere pass,
# context-prop storm bolt, animated storm-cloud sprite) must ask this
# one question before drawing it. Evidence is the shot's own text —
# bg_description (all segments, palette included: a palette that names
# "lightning hints" is the shot describing its own light), title and
# narration — whole-word/phrase matched, mechanism-level, no topic
# names. "Storm", "rain", "fog", "electric sparks" and "ash" are NOT
# evidence: a stormy/foggy shot without a lightning word gets storm
# clouds and rain, never a bolt. A bare "sét"/"sấm" counts (thunder
# implies the strike); "giông bão" (thunderstorm) counts too.

_LIGHTNING_PHRASES = (
    "lightning", "thunderstorm", "thunder",
    "sét", "sấm sét", "sấm", "tia chớp", "tia sét", "giông bão",
)

_LIGHTNING_RE = re.compile(
    r"(?<!\w)(?:" + "|".join(re.escape(p) for p in _LIGHTNING_PHRASES) + r")(?!\w)",
    flags=re.IGNORECASE,
)


def scene_has_lightning_evidence(scene) -> bool:
    """True when the shot's own text names lightning/thunder."""
    if not isinstance(scene, dict):
        return False
    text = " ".join(
        str(scene.get(k) or "")
        for k in ("bg_description", "title", "narration")
    )
    return bool(text and _LIGHTNING_RE.search(text))


_KIND_PHRASES = (
    ("sky_object", ("flying ship", "sky ship", "sky whale", "flying whale",
                    "satellite", "ufo", "rocket", "drone", "airship", "blimp",
                    "zeppelin", "khinh khí cầu")),
    ("celestial", ("planet", "earth globe", "globe", "ringed planet",
                   "black hole", "asteroid", "starfield", "hố đen",
                   "trái đất", "hành tinh")),
    ("sea", ("ship", "boat", "sail", "mast", "anchor", "shark", "fish",
            "coral", "submarine", "whale", "tàu ma", "con tàu", "cá voi",
            "cá mập", "tàu ngầm", "san hô", "thuyền")),
    ("shore", ("palm", "seashell", "shell", "lifebuoy", "sandcastle",
               "cây cọ", "vỏ sò")),
    ("sky", ("cloud", "bird", "airplane", "rainbow", "aurora", "lightning",
             "rain", "sun", "moon", "star", "mây", "chim", "máy bay",
             "cầu vồng", "cực quang", "mặt trời", "mặt trăng", "sao băng",
             "thiên thạch", "meteor")),
    ("table", ("coffee", "pizza", "burger", "book", "candle", "chess",
               "hourglass", "mug", "plate", "steak", "soda", "salad",
               "bottle", "cà phê", "nến", "sách", "đồng hồ cát", "bánh")),
    ("wall", ("clock", "calendar", "mirror", "painting", "poster",
              "bookshelf", "shelf", "đồng hồ", "gương", "kệ sách", "lịch")),
    ("city_vehicle", ("car", "bus", "scooter", "train", "metro",
                      "ambulance", "truck", "taxi", "xe hơi", "xe buýt",
                      "tàu điện", "ô tô")),
    ("desert", ("cactus", "pyramid", "oasis", "xương rồng", "kim tự tháp")),
    ("ice", ("snowman", "iceberg", "igloo", "penguin", "snowflake",
             "snow", "người tuyết", "chim cánh cụt", "tuyết")),
    ("lava", ("lava", "magma", "volcano", "dung nham", "núi lửa")),
    ("anatomical", ("blood cells", "brain glow", "lungs organ",
                    "stomach organ", "heart organ", "germ", "virus",
                    "bacteria", "red blood", "vi khuẩn", "tế bào")),
)

# A flying ship / sky whale is a sky creature even though "ship"/"whale"
# also name sea objects; the sky_object phrases above are checked first.
# "earth" alone (the word in a narration about the planet) is celestial
# only as part of "earth globe"/"planet earth" — bare "earth" as a
# *query* is ground/soil, so it is deliberately NOT listed.


def classify_object(query_or_asset: str) -> frozenset:
    """Spatial kinds of a focal query / asset id (empty = generic)."""
    q = _norm(query_or_asset)
    if not q:
        return frozenset()
    padded = f" {q} "
    kinds = set()
    for kind, phrases in _KIND_PHRASES:
        for ph in phrases:
            if f" {ph} " in padded or padded.strip() == ph:
                kinds.add(kind)
                break
    # Fix-6 Stream B: a sky-modified object is a sky object only. The
    # bare word inside the phrase ("whale" in "sky whale", "ship" in
    # "flying ship") must not also add the "sea" kind, or the gate
    # would demand water for a creature that lives in the sky (F3
    # sky-whale shots were gated out of their own sky).
    if "sky_object" in kinds:
        kinds.discard("sea")
    # A tower is a structure, not a wall hanging: "clock tower"
    # must not inherit the wall kind from "clock" (a wall clock),
    # or every clock tower outside an interior would be gated out.
    if "tower" in q.split():
        kinds.discard("wall")
    # Bare "earth" as a focal query names the planet (a globe icon).
    # "cracked earth" is ground debris, not a planet: the whole-word
    # check below must not fire on it, so only the exact query counts.
    if q.strip() == "earth":
        kinds.add("celestial")
    return frozenset(kinds)


def _kind_allowed(kind: str, ev: dict, scene, theme: str) -> bool:
    fam = ev["family"]
    if kind == "celestial":
        # A planet/globe belongs in space, or in a shot whose
        # bg_description explicitly says it is in outer space. A desk
        # globe is the one small exception: bg_description names the
        # globe itself on a desk/table in an interior shot.
        if fam == "space":
            return True
        bg = str((scene or {}).get("bg_description") or "").lower()
        if fam == "interior" and "globe" in bg and ("desk" in bg or "table" in bg or "bàn" in bg):
            return True
        return False
    if kind == "sea":
        return bool(ev["has_water"] or ev["has_shore"])
    if kind == "shore":
        return bool(ev["has_water"] or ev["has_shore"] or fam in ("coastal", "forest"))
    if kind == "sky":
        return bool(ev["has_open_sky"])
    if kind == "sky_object":
        return bool(ev["has_open_sky"])
    if kind == "table":
        return fam in ("interior", "underground", "city", "ruins", "coastal", "generic")
    if kind == "wall":
        return fam in ("interior", "underground", "city", "ruins", "coastal", "generic")
    if kind == "city_vehicle":
        return fam in ("city", "generic") or bool(ev["has_road"])
    if kind == "desert":
        return fam in ("desert", "coastal", "generic") or bool(ev["has_desert"])
    if kind == "ice":
        return fam in ("ice", "sky", "generic") or bool(ev["has_ice"])
    if kind == "lava":
        return fam not in ("ice", "anatomical") or bool(ev["has_lava"])
    if kind == "anatomical":
        return fam == "anatomical" or str(theme or "").strip().lower() in (
            "science_lab", "hospital_room", "dramatic_void")
    return True


def object_allowed(scene, query_or_asset: str, theme: str = "") -> tuple[bool, str]:
    """(allowed, reason). ``reason`` is "" when allowed, else a stable tag.

    An object with several kinds must satisfy every kind (a "snow
    globe" is celestial AND ice: it needs space). Unknown objects are
    allowed — the gate blocks recognised misplacements only.
    """
    if not isinstance(scene, dict):
        scene = {}
    th = str(theme or scene.get("world_theme") or "")
    fam = theme_family_for_scene(scene, th)
    ev = location_evidence(scene, fam)
    kinds = classify_object(query_or_asset)
    for kind in sorted(kinds):
        if not _kind_allowed(kind, ev, scene, th):
            return False, f"context_gate:{kind}:family={fam}"
    return True, ""


def gate_objects(scene, queries, theme: str = "") -> tuple[list, list]:
    """Split ``queries`` into (allowed, [(query, reason), ...] dropped)."""
    kept, dropped = [], []
    for q in queries:
        ok, reason = object_allowed(scene, q, theme)
        if ok:
            kept.append(q)
        else:
            dropped.append((q, reason))
    return kept, dropped


# ── Context-prop tags (cartoon_engine) ────────────────────────────────────
# Spatial props are gated; atmosphere/concept tags (ice/fire/storm/
# energy/tech) are not objects and keep their existing behaviour.

def gate_context_tags(tags: dict, scene, theme: str = "") -> tuple[dict, list[str]]:
    """Filter _extract_context_tags output through the shared gate.

    Returns (filtered_tags, dropped_tag_names). A wall calendar needs
    a wall (interior/city/underground/ruins); floating food and an ECG
    panel need a place, not a bloodstream or a void.
    """
    if not isinstance(tags, dict):
        return {}, []
    fam = theme_family_for_scene(scene, theme)
    out = dict(tags)
    dropped: list[str] = []
    if tags.get("has_calendar") and fam not in ("interior", "underground", "city", "ruins", "coastal", "generic"):
        out["has_calendar"] = False
        dropped.append("has_calendar")
    if tags.get("has_food") and fam in ("space", "water", "lava", "ice", "sky", "anatomical", "void"):
        out["has_food"] = False
        dropped.append("has_food")
    if tags.get("has_money") and fam in ("anatomical", "void"):
        out["has_money"] = False
        dropped.append("has_money")
    if tags.get("has_heart") and fam in ("anatomical", "void"):
        out["has_heart"] = False
        dropped.append("has_heart")
    return out, dropped


# ── Described-object vocabulary (recipe <-> bg_description) ───────────────
# Canonical focal query -> phrases that name it in bg_description or in a
# focal query (EN + VI, generic mechanism words, no topic names).

OBJECT_VOCABULARY: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("treasure_chest", ("treasure chest", "treasure_chest", "chest", "rương kho báu", "rương", "treasure")),
    ("ghost_ship", ("ghost ship", "pirate ship", "ghost_ship", "tàu ma", "con tàu ma")),
    ("palm_tree", ("palm tree", "palm_tree", "palm", "cây cọ")),
    ("skull", ("skull", "đầu lâu", "hộp sọ", "skull island")),
    ("anchor", ("anchor", "mỏ neo", "neo")),
    ("barrel", ("barrel", "thùng gỗ", "thùng")),
    ("compass", ("compass", "la bàn")),
    ("treasure_map", ("treasure map", "torn map", "treasure_map", "map", "bản đồ kho báu", "bản đồ rách", "bản đồ")),
    ("crystal", ("crystal", "tinh thể", "pha lê")),
    ("sword", ("sword", "thanh kiếm", "kiếm lửa", "blade", "lưỡi kiếm")),
    ("crown", ("crown", "vương miện")),
    ("key", ("key", "chìa khóa", "chìa khoá")),
    ("torch", ("torch", "đuốc", "ngọn đuốc")),
    ("bookshelf", ("bookshelf", "bookshelves", "bookcase", "kệ sách", "giá sách")),
    ("window", ("window", "cửa sổ")),
    ("clock", ("clock", "alarm clock", "đồng hồ")),
    ("gear", ("gear", "gears", "bánh răng", "bánh xe răng")),
    ("shield", ("shield", "khiên")),
    ("lantern", ("lantern", "đèn lồng", "lồng đèn")),
    ("rock", ("rock", "rocks", "stone", "stones", "tảng đá", "hòn đá", "đá")),
    ("gold_coins", ("gold coins", "gold_coins", "coins", "coin", "đồng xu", "đồng vàng", "tiền vàng")),
    ("gold_bars", ("gold bars", "gold_bars", "gold bar", "bullion", "thỏi vàng")),
    ("cannon", ("cannon", "đại bác", "pháo")),
    ("ship", ("ship", "boat", "sailboat", "thuyền", "con tàu", "mast", "sail", "ship mast")),
    ("fish", ("fish", "cá")),
    ("coral", ("coral", "san hô")),
    ("submarine", ("submarine", "tàu ngầm", "tàu lặn")),
    ("volcano", ("volcano", "núi lửa")),
    ("cactus", ("cactus", "xương rồng")),
    ("dragon", ("dragon", "rồng")),
    ("egg", ("egg", "trứng")),
    ("nest", ("nest", "tổ chim", "tổ")),
    ("airship", ("airship", "khinh khí cầu", "blimp", "zeppelin")),
    ("robot", ("robot", "người máy")),
    ("pearl", ("pearl", "ngọc trai")),
    ("globe", ("globe", "earth globe", "quả địa cầu")),
    ("planet", ("planet", "hành tinh")),
    ("throne", ("throne", "ngai vàng")),
    ("table", ("table", "desk", "bàn")),
    ("chair", ("chair", "ghế")),
    ("bed", ("bed", "giường")),
    ("door", ("door", "cánh cửa", "cửa ra vào")),
    ("bridge", ("bridge", "cây cầu", "cầu")),
    ("tower", ("tower", "tháp")),
    ("castle", ("castle", "lâu đài")),
    ("cave", ("cave", "cavern", "hang động", "hang")),
    ("tree", ("tree", "cây")),
    ("mountain", ("mountain", "mountains", "núi")),
    ("river", ("river", "sông", "dòng sông")),
    ("star", ("star", "stars", "ngôi sao", "sao")),
    ("moon", ("moon", "mặt trăng")),
    ("sun", ("sun", "mặt trời")),
    ("cloud", ("cloud", "clouds", "mây", "đám mây")),
    ("book", ("book", "books", "sách", "quyển sách")),
    ("mirror", ("mirror", "gương")),
    ("candle", ("candle", "nến", "cây nến")),
    ("scroll", ("scroll", "ancient scroll", "cuộn giấy")),
    ("bones", ("bones", "skeleton", "xương", "bộ xương")),
    ("dome", ("dome", "mái vòm", "vòm")),
    ("tent", ("tent", "lều")),
    ("well", ("well", "giếng")),
    # Fix-6 Stream B: concrete objects the narration names but no
    # fragment/gate knew about, so they never took shape (tower,
    # bridge, city, herd, whale, golem, monster, wall, pillar,
    # chimney, temple, pedestal, jewel, dinosaur). Phrases are
    # generic English/Vietnamese object words — never topic names.
    # Single-token Vietnamese words that normalise to a bare letter
    # are deliberately NOT listed (they would match any chunk).
    ("whale", ("whale", "sky whale", "flying whale", "giant whale", "cá voi")),
    ("golem", ("golem", "lava golem", "stone golem", "rock golem", "người đá")),
    ("monster", ("monster", "lava monster", "sea monster", "machine monster", "quái vật", "quái thú")),
    ("dinosaur", ("dinosaur", "dinosaurs", "t-rex", "trex", "khủng long")),
    ("herd", ("herd", "pack", "bầy")),
    ("flock", ("flock", "swarm")),
    ("city", ("city", "town", "village", "thành phố", "thị trấn")),
    ("wall", ("wall", "stone wall", "coral wall", "brick wall", "tường", "bức tường", "tường đá")),
    ("pillar", ("pillar", "pillars", "column", "columns", "cột đá", "trụ đá")),
    ("chimney", ("chimney", "smokestack", "ống khói")),
    ("temple", ("temple", "shrine", "ngôi đền")),
    ("pedestal", ("pedestal", "bệ đá", "bệ")),
    ("jewel", ("jewel", "gem", "viên ngọc")),
)

# Described things that are places / surfaces / atmosphere, never focal
# props on their own: adding them as icons would duplicate the painter.
NON_FOCAL_WORDS = frozenset({
    "beach", "shore", "sea", "ocean", "waves", "wave", "water", "sky",
    "ground", "floor", "wall", "ceiling", "sand", "grass", "snow",
    "fog", "mist", "smoke", "light", "darkness", "shadow", "wind",
    "cliff", "cliffs", "hill", "hills", "valley", "island", "city",
    "street", "room", "hall", "corridor", "road", "path", "horizon",
    "atmosphere", "mood", "palette", "colour", "color", "background",
    "foreground", "midground", "knight", "knights", "soldier", "people",
    "person", "man", "woman", "child", "warrior", "pirate", "captain",
    "villager", "crowd", "army", "rain", "storm", "fire", "flame",
    "biển", "bờ biển", "bãi biển", "đại dương", "bầu trời", "mặt đất",
    "con đường", "căn phòng", "hành lang", "seabed", "seafloor",
    "bubble", "bubbles", "bong bóng",
})


def match_described_objects(chunk: str) -> list[str]:
    """All canonical queries named in one bg_description chunk.

    One chunk can name two objects ("a desk with a burning candle"),
    so every whole-word vocabulary phrase in the chunk counts, in
    order of first appearance. An exact whole-chunk alias wins alone.

    Two span rules keep one phrase from spawning two props (Fix-6
    Stream B): a hit strictly contained in another hit's phrase is
    dropped ("ghost ship" must not also yield "ship"), and a
    single-word MATERIAL hit immediately before another object is a
    modifier, not a second object ("stone bridge" is a bridge, not
    a bridge plus a rock; the bridge fragment is stone already).
    """
    c = _norm(chunk)
    if not c:
        return []
    for canonical, phrases in OBJECT_VOCABULARY:
        for ph in phrases:
            if _norm(ph) == c:
                return [canonical]
    tokens = c.split()
    padded = f" {c} "
    hits: list[tuple[int, int, int, str]] = []  # (start, end, -len, canonical)
    for canonical, phrases in OBJECT_VOCABULARY:
        best: Optional[tuple[int, int]] = None
        for ph in phrases:
            pos = padded.find(f" {_norm(ph)} ")
            if pos >= 0:
                start = len(padded[:pos].split())
                end = start + len(_norm(ph).split())
                if best is None or (start, -end) < (best[0], -best[1]):
                    best = (start, end)
        if best is not None:
            hits.append((best[0], best[1], -(best[1] - best[0]), canonical))
    hits.sort()
    kept: list[tuple[int, int, str]] = []
    for start, end, _neglen, canonical in hits:
        # Contained in a longer hit's span?
        if any(os_ <= start and end <= oe and (os_, oe) != (start, end) for os_, oe, _c in kept):
            continue
        kept.append((start, end, canonical))
    # Material modifier: single-token hit whose word is a material
    # and which sits directly before another object's phrase.
    _materials = {"stone", "stones", "rock", "rocks", "wood", "wooden",
                  "iron", "brass", "gold", "golden", "coral", "cloud",
                  "glass", "marble", "brick"}
    out: list[str] = []
    for i, (start, end, canonical) in enumerate(kept):
        if end - start == 1 and tokens[start] in _materials:
            if any(os_ == end for os_, _oe, _c in kept):
                continue
        if canonical not in out:
            out.append(canonical)
    # A group subsumes its member species in the same chunk: a herd
    # of dinosaurs is one group prop, not a group plus one dinosaur.
    if "herd" in out or "flock" in out:
        out = [c for c in out if c not in ("dinosaur", "fish")]
    return out


def match_described_object(chunk: str) -> Optional[str]:
    """First canonical query for one chunk, or None (see above)."""
    hits = match_described_objects(chunk)
    return hits[0] if hits else None
