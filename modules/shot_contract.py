"""
shot_contract.py — Stream A: one resolved per-shot contract.

Every shot carries several fields that describe the same reality from
different pipeline stages (the LLM storyboard, the camera plan, the
director-cue parser), and until now nothing cross-checked them, so the
renderer drew each field in isolation and a shot could silently
contradict its own script (sky theme over a street background, a
walking actor for a flying beat, a hidden actor for a "stands in the
center" beat).

This module is the single choke point for that cross-check. It is
stdlib-only and imports nothing from ``modules`` so the other streams
can reuse it without import cycles, and it never rewrites narration:
narration is READ-ONLY evidence here (the narration/TTS/subtitle legs
are out of scope for this stream).

Design (see the Stream A report for the full note):

* Sources of truth, highest first:
    P1  the script as written: ``narration`` + ``bg_description`` +
        ``action_description`` (read-only evidence).
    P2  ``shot_intent`` (structured camera plan: framing / subject /
        hero_prop) — wins over inferred ``shot_type``/framing.
    P3  explicit stored fields: ``world_theme``, ``world_physics``,
        ``stickman_anim``, ``shot_type``, ``actor_mode``.
    P4  inferred values (keyword inference, choreography resolution) —
        never used as evidence against P1–P3.
  When P1 contradicts P3, the shot is flagged; only a severe
  theme-vs-background contradiction also resolves the theme, and only
  inside a render-time COPY (never the caller's scene).

* Checks (all mechanism-general, no topic names, whole-word matching):
    (a) ``world_theme`` vs ``bg_description`` (place evidence is read
        from the FOREGROUND/MIDGROUND segments; the BACKGROUND sky /
        horizon line is weak evidence only).
    (b) ``stickman_anim`` vs ``world_physics`` — only when the script
        text itself states the physics condition (floating / frozen
        time); an anim name alone never convicts, because the physics
        field is an atmosphere overlay and e.g. ``fly_sky`` under
        ``normal`` physics is the established way to draw flying.
    (c) ``shot_intent.framing`` vs ``shot_type`` (P2 wins; flag only).
    (d) hidden actor (``actor_mode`` / ``stickman_anim == "none"`` /
        ``show_actor is False``) vs a script beat that requires the
        actor standing in the center of the frame — plus the
        hero-frame tension: framing/hero that would hide the actor
        (the shared solver predicate) against a script that
        choreographs the actor, flagged as a review warning.
    (e) ``hero_prop`` vs theme family — only for large environment-bound
        heroes, and only when the script never names the hero (an
        explicitly scripted juxtaposition is intentional).
    (f) ``stickman_anim`` vs the motion the script states (fly / float /
        fall / run / walk / sit / kneel / lie / stand still / tremble).
        Only specific-motion anims can conflict; neutral presentational
        anims (``idle_breathe``, ``present_explain``, ``idea_point``)
        never convict.
    (g) a stored ``world_recipe``'s enclosure (interior shell / indoor
        architecture) vs the openness of ``bg_description`` — warning
        only, never auto-corrected (the F3 S07 interior-room-over-a-
        storm-cloud case: the theme was right, the recipe was not);
        the message names the recipe components that produced the
        verdict, not just the shell.

* Severity: ``severe`` is ONLY check (a) with strong foreground /
  midground evidence for a different place that has one canonical
  theme, no supporting evidence for the stored theme, and (for the
  ``dramatic_void`` fallback) no ``world_recipe`` carrying the place
  geometry. Every other conflict is ``warning``: flagged, pixels
  unchanged. A severe conflict resolves ``world_theme`` in the
  render-time copy to the canonical theme of the evidenced place;
  indoor / body-interior evidence has no single canonical theme, so it
  is flagged but never auto-corrected.

* Mutation contract: :func:`build_shot_contract` and
  :func:`validate_shot_contract` are pure (no mutation).
  :func:`flag_scene_with_contract` mutates ONLY ``needs_review`` /
  ``review_reasons`` (appended, deduped, preserving pre-existing
  flags such as filler scenes). :func:`render_time_corrected_scene`
  returns the original object unchanged when nothing is severe, else a
  shallow copy with ``world_theme`` replaced — the same pattern as
  ``render_time_deduped_scene`` in ``svg_vector_engine``.
"""

import re
from typing import Optional

# ---------------------------------------------------------------------------
# Whole-word matching (same rule as foreground_rig.has_kw: "drain" must
# not match "rain", "office" must not match "ice").
# ---------------------------------------------------------------------------

_KW_REGEX_CACHE: dict[tuple[str, ...], "re.Pattern[str]"] = {}


def _has_kw(text: str, keywords) -> bool:
    if not text or not keywords:
        return False
    key = tuple(k.strip() for k in keywords if k and k.strip())
    if not key:
        return False
    pat = _KW_REGEX_CACHE.get(key)
    if pat is None:
        alts = "|".join(re.escape(k) for k in key)
        pat = re.compile(rf"(?<!\w)(?:{alts})(?!\w)", flags=re.IGNORECASE)
        _KW_REGEX_CACHE[key] = pat
    return bool(pat.search(text))


def _count_kw(text: str, keywords) -> int:
    """Number of distinct keywords present (whole-word)."""
    if not text:
        return 0
    return sum(1 for k in keywords if _has_kw(text, (k,)))


# ---------------------------------------------------------------------------
# (a) Place evidence from bg_description.
# ---------------------------------------------------------------------------
# A "place" is a generic kind of environment, not a topic. Strong phrases
# are distinctive compounds; weak words need corroboration (>= 2 distinct
# weak words in FOREGROUND/MIDGROUND, or 1 weak word + script support).

_PLACE_STRONG: dict[str, tuple[str, ...]] = {
    "coast": (
        "sandy beach", "sea shore", "island shore", "shoreline",
        "ocean waves", "sea cliff", "ocean cliff", "rocky cliff",
        "seaside", "bờ biển", "bãi biển", "bãi cát", "bờ cát",
        "vịnh biển", "đại dương", "mặt biển", "wet sand",
        "tide pools", "coral reef", "rạn san hô",
    ),
    "underwater": (
        "underwater", "submerged", "seabed", "ocean floor", "lakebed",
        "coral reef", "dưới nước", "đáy biển", "đáy hồ",
        "dưới đáy biển", "school of fish", "san hô", "bong bóng nước",
    ),
    "space": (
        "outer space", "black hole", "starfield", "lỗ đen",
        "ngoài không gian", "vũ trụ", "trạm vũ trụ", "space station",
        "in orbit", "deep space", "dải ngân hà", "phi hành gia",
        "astronaut", "spacecraft",
    ),
    "desert": (
        "sand dune", "sand dunes", "sa mạc", "đụn cát", "cát nóng",
        "desert", "cactus", "xương rồng", "oasis", "ốc đảo",
    ),
    "snow": (
        "glacier", "iceberg", "blizzard", "bão tuyết", "bắc cực",
        "nam cực", "thành phố băng", "ice city", "tuyết rơi",
        "snowstorm", "frozen lake", "hồ băng", "sông băng",
    ),
    "volcano": (
        "volcano", "lava", "magma", "eruption", "núi lửa", "dung nham",
        "volcanic", "miệng núi lửa", "lava lake", "hồ dung nham",
    ),
    "forest": (
        "rainforest", "jungle", "rừng rậm", "rừng nhiệt đới",
        "dense forest", "dây leo", "prehistoric forest", "rừng nguyên sinh",
    ),
    "city": (
        "city skyline", "skyscraper", "city street", "downtown",
        "đường phố", "thành phố", "sidewalk", "vỉa hè",
        "traffic light", "đèn giao thông", "crosswalk",
        "tòa nhà cao", "tòa nhà chọc trời",
    ),
    "indoor": (
        "living room", "bedroom", "phòng ngủ", "phòng khách", "kitchen",
        "nhà bếp", "office", "văn phòng", "laboratory",
        "phòng thí nghiệm", "hospital", "bệnh viện", "classroom",
        "lớp học", "bathroom", "phòng tắm", "elevator", "thang máy",
        "supermarket", "siêu thị", "sofa", "ghế sofa", "coffee table",
        "bàn ăn", "dining room", "phòng ăn", "bookshelf", "giá sách",
        "chandelier", "đèn chùm", "hospital bed", "giường bệnh",
        "courtroom", "tòa án", "bank vault", "két sắt",
        "server room", "phòng máy chủ", "subway station",
        "ga tàu điện", "train platform", "phòng làm việc",
        "phòng mổ", "phòng cấp cứu",
    ),
    "cave": (
        "cave", "cavern", "hang động", "grotto", "đường hầm",
        "underground tunnel", "hầm trú ẩn", "stalactite", "thạch nhũ",
        "hang tối", "động tối",
    ),
    "sky": (
        "floating island", "đảo bay", "tầng mây", "bầu trời",
        "cloud castle", "lâu đài mây", "in the clouds",
        "giữa tầng mây", "parachute", "hòn đảo bay",
        "quần đảo bay", "đảo lơ lửng",
    ),
    "body": (
        "bloodstream", "mạch máu", "blood vessel", "artery", "động mạch",
        "neuron", "nơ-ron", "brain tissue", "mô não", "stomach lining",
        "red blood cell", "hồng cầu", "tế bào", "cell membrane",
        "microscopic", "vi mô", "bên trong cơ thể", "inside the body",
        "digestive", "tiêu hóa", "nội tạng", "thần kinh",
    ),
    "land": (
        "meadow", "grassland", "đồng cỏ", "cánh đồng", "park",
        "công viên", "rolling hills", "đồi cỏ", "pasture",
        "đồng lúa", "ruộng lúa", "wheat field", "rice field",
    ),
}

_PLACE_WEAK: dict[str, tuple[str, ...]] = {
    "coast": ("sand", "beach", "shore", "ocean", "sea", "waves", "cliff", "island", "shells", "tide"),
    "underwater": ("water", "fish", "bubbles", "coral", "seaweed", "deep"),
    "space": ("planet", "stars", "moon", "orbit", "space", "galaxy", "cosmos"),
    "desert": ("sand", "dunes", "cactus", "heat", "dry", "oasis"),
    "snow": ("snow", "ice", "frozen", "cold", "frost", "winter"),
    "volcano": ("fire", "ash", "smoke", "crater", "molten"),
    "forest": ("trees", "forest", "leaves", "vines", "river", "fern"),
    "city": ("street", "buildings", "city", "traffic", "cars", "sidewalk"),
    "indoor": ("room", "wall", "door", "window", "desk", "table", "lamp", "floor", "ceiling"),
    "cave": ("tunnel", "rock", "underground"),
    "sky": ("clouds", "sky", "horizon", "birds", "wind"),
    "body": ("blood", "cells", "tissue", "organ", "veins"),
    "land": ("grass", "hills", "meadow", "field", "park", "lake"),
}

# Which places a stored theme can legitimately depict. A theme accepts
# every place in its set; anything else evidenced strongly is a
# contradiction. ``nature_park`` is the generic coastal/park preset
# (the coastal rule in _infer_best_theme maps shores onto it), so it
# accepts coast, forest and open land.
_THEME_PLACES: dict[str, frozenset] = {
    "bedroom_night": frozenset({"indoor"}),
    "living_room": frozenset({"indoor"}),
    "kitchen_fridge": frozenset({"indoor"}),
    "dining_room": frozenset({"indoor"}),
    "work_office": frozenset({"indoor"}),
    "science_lab": frozenset({"indoor"}),
    "hospital_room": frozenset({"indoor"}),
    "school_classroom": frozenset({"indoor"}),
    "bathroom_mirror": frozenset({"indoor"}),
    "bathroom_bathtub": frozenset({"indoor", "underwater"}),
    "supermarket_pizza": frozenset({"indoor"}),
    "gym_fitness": frozenset({"indoor"}),
    "bank_vault": frozenset({"indoor", "cave"}),
    "courtroom_trial": frozenset({"indoor"}),
    "server_datacenter": frozenset({"indoor"}),
    "elevator_cabin": frozenset({"indoor"}),
    "haunted_mansion": frozenset({"indoor", "cave"}),
    "underground_bunker": frozenset({"indoor", "cave"}),
    "airplane_cabin": frozenset({"indoor"}),
    "subway_train": frozenset({"indoor", "cave"}),
    "city_street": frozenset({"city"}),
    "steampunk_city": frozenset({"city"}),
    "cyberpunk_alley": frozenset({"city"}),
    "rooftop_skyline": frozenset({"city", "sky"}),
    "sky_clouds": frozenset({"sky"}),
    "outer_space": frozenset({"space"}),
    "underwater_ocean": frozenset({"underwater"}),
    "swimming_pool": frozenset({"underwater", "indoor"}),
    "flooded_room": frozenset({"underwater", "indoor"}),
    "volcano_lava": frozenset({"volcano", "land", "cave"}),
    "desert_heat": frozenset({"desert", "land"}),
    "arctic_snow": frozenset({"snow", "land"}),
    "ancient_ruins": frozenset({"land", "desert", "forest", "cave"}),
    "nature_park": frozenset({"coast", "forest", "land"}),
    "forest_jungle": frozenset({"forest", "land"}),
    "human_body_inside": frozenset({"body"}),
    "inside_brain": frozenset({"body"}),
    "bloodstream": frozenset({"body"}),
    "stomach_interior": frozenset({"body"}),
    "lungs_airway": frozenset({"body"}),
    "cellular_micro": frozenset({"body"}),
    # Void themes are handled specially (recipe / darkness exceptions).
    "dramatic_void": frozenset(),
    "pitch_black_void": frozenset(),
}

# Unique canonical theme per evidenced place. Indoor / body evidence has
# no single canonical theme (a room could be a bedroom or an office),
# so those places never auto-correct — they are flagged only.
_CANONICAL_THEME: dict[str, str] = {
    "coast": "nature_park",
    "underwater": "underwater_ocean",
    "space": "outer_space",
    "desert": "desert_heat",
    "snow": "arctic_snow",
    "volcano": "volcano_lava",
    "forest": "forest_jungle",
    "city": "city_street",
    "land": "nature_park",
    "cave": "underground_bunker",
    "sky": "sky_clouds",
}

_BG_SEGMENT_RE = re.compile(
    r"(foreground|midground|background|light|palette)\s*:",
    flags=re.IGNORECASE,
)


def _split_bg_segments(bg: str) -> dict[str, str]:
    """Split a structured bg_description into its labelled segments.

    Unlabelled text is treated as foreground/midground evidence (it is
    the whole description), so a terse one-line description is still
    judged on what it actually names.
    """
    text = str(bg or "")
    matches = list(_BG_SEGMENT_RE.finditer(text))
    if not matches:
        return {"fgmg": text, "background": "", "light": "", "palette": ""}
    segments: dict[str, str] = {"fgmg": "", "background": "", "light": "", "palette": ""}
    for i, m in enumerate(matches):
        label = m.group(1).lower()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        body = text[m.end():end]
        if label in ("foreground", "midground"):
            segments["fgmg"] += " " + body
        else:
            segments[label] += " " + body
    return segments


def _place_evidence(bg: str, narration: str = "") -> dict[str, str]:
    """Place -> "strong" | "weak" evidence, from bg + narration support.

    Strong phrases count from FOREGROUND/MIDGROUND and from BACKGROUND
    (a horizon that names the ocean / a planet is place-defining);
    weak words count only from FOREGROUND/MIDGROUND, and only when
    corroborated: >= 2 distinct weak words, or 1 weak word plus a
    same-place cue in the narration. LIGHT / PALETTE segments are
    never place evidence (they name light and colour, not location).
    """
    segments = _split_bg_segments(bg)
    fgmg = segments["fgmg"]
    bg_line = segments["background"]
    narr = str(narration or "")
    evidence: dict[str, str] = {}
    for place, phrases in _PLACE_STRONG.items():
        if _has_kw(fgmg, phrases) or _has_kw(bg_line, phrases):
            evidence[place] = "strong"
    for place, words in _PLACE_WEAK.items():
        if place in evidence:
            continue
        n_weak = _count_kw(fgmg, words)
        if n_weak >= 2:
            evidence[place] = "weak"
        elif n_weak == 1 and (
            _has_kw(narr, _PLACE_STRONG[place]) or _count_kw(narr, words) >= 1
        ):
            evidence[place] = "weak"
    return evidence


# ---------------------------------------------------------------------------
# (b) Physics vocabulary — script-text cues only.
# ---------------------------------------------------------------------------

_FLOAT_CUES = (
    "zero gravity", "no gravity", "weightless", "weightlessness",
    "floats in", "floating in", "trôi nổi", "không trọng lực",
    "mất trọng lực", "lơ lửng", "bay lơ lửng", "floats weightlessly",
    "drifts in zero", "trôi dạt trong không gian",
)
_FREEZE_CUES = (
    "time stops", "time freezes", "frozen in time", "everything freezes",
    "thời gian ngừng", "thời gian đóng băng", "đóng băng thời gian",
    "mọi thứ đứng yên", "time stands still",
)
_FROZEN_MIDACTION_EXEMPT = (
    "frozen mid-", "frozen in mid-", "đóng băng giữa", "mid-run",
    "mid-flight", "giữa cú", "đóng băng giữa chừng",
)
_CRASH_CUES = (
    "crashes into", "slams into", "va chạm mạnh", "rơi va đập",
    "đâm sầm", "crash landing", "hạ cánh khẩn cấp",
)

# Anims whose pose is defined by travel through space over time; under
# frozen time they cannot be travelling. One-shot reactions are excluded.
_TRAVEL_ANIMS = frozenset({
    "run_fast", "walk_casual", "walk_sneak", "walk_stagger",
    "crawl_ground", "climb_ladder", "swim_tread", "freefall",
    "fall_tumble", "fly_sky", "jump_leap", "backflip_spin",
})
# Anims whose pose is defined by being airborne.
_AIRBORNE_ANIMS = frozenset({
    "fly_sky", "float_panic", "freefall", "fall_tumble",
    "backflip_spin", "jump_leap", "trip_fall", "hero_landing",
    "climb_ladder",
})

# ---------------------------------------------------------------------------
# (c) Intent framing -> shot_types it can legitimately pair with.
# ---------------------------------------------------------------------------

_FRAMING_SHOT_TYPES: dict[str, frozenset] = {
    "top_down": frozenset({"bird_eye_down", "high_angle"}),
    "low_angle": frozenset({"low_angle", "worm_eye_up"}),
    "ots": frozenset({"over_the_shoulder"}),
    "silhouette": frozenset({"silhouette_backlit"}),
    "macro": frozenset({"extreme_closeup", "closeup"}),
    "closeup": frozenset({"closeup", "extreme_closeup"}),
    "thirds": frozenset({"rule_thirds_left", "rule_thirds_right"}),
    "wide": frozenset({"wide"}),
    "medium": frozenset({"medium", "tracking", "dutch_zoom"}),
}

_SHOT_TYPE_FRAMING: dict[str, str] = {
    "bird_eye_down": "top_down",
    "high_angle": "top_down",
    "low_angle": "low_angle",
    "worm_eye_up": "low_angle",
    "over_the_shoulder": "ots",
    "silhouette_backlit": "silhouette",
    "extreme_closeup": "macro",
    "closeup": "closeup",
    "rule_thirds_left": "thirds",
    "rule_thirds_right": "thirds",
    "wide": "wide",
    "medium": "medium",
    "tracking": "medium",
    "dutch_zoom": "medium",
}

# ---------------------------------------------------------------------------
# (d) Hidden-actor vocabulary.
# ---------------------------------------------------------------------------

_BODY_THEMES = frozenset({
    "human_body_inside", "inside_brain", "bloodstream",
    "stomach_interior", "lungs_airway", "cellular_micro",
})
_DIVE_TRANSITIONS = frozenset({
    "dive_head", "dive_chest", "dive_stomach", "dive_skin_micro",
})
# Subjects whose shot is carried by an object / atmosphere, not the actor.
_OBJECT_SUBJECTS = frozenset({
    "eyes", "hand", "map", "trap", "chest", "crystal", "dragon",
    "golem", "whale", "airship", "dome", "nest", "egg", "pearl",
    "jewel", "robot", "island", "ship", "stone", "dust", "smoke",
    "collapse", "face", "sword", "entity", "monsters",
})
_CENTER_CUES = (
    "stands in the center", "stand in the center", "in the center of the frame",
    "center of the frame", "center frame", "đứng giữa", "đứng ở giữa",
    "ở giữa khung hình", "giữa khung hình", "stands center",
    "standing in the middle", "đứng yên ở giữa", "in the middle of the frame",
    "stands in the middle", "đứng giữa khung hình",
)
_ACTOR_VERB_CUES = (
    "walk", "walks", "walking", "run", "runs", "running", "stand",
    "stands", "standing", "point", "points", "pointing", "kneel",
    "kneels", "kneeling", "sit", "sits", "sitting", "fly", "flies",
    "flying", "fall", "falls", "falling", "đi bộ", "chạy", "đứng",
    "chỉ tay", "quỳ", "ngồi", "bay", "rơi",
)
_HIDE_CUES = (
    "ẩn nhân vật", "no character", "không chèn người",
    "hide the character", "hidden character", "không có nhân vật",
)

# ---------------------------------------------------------------------------
# (e) Environment-bound heroes.
# ---------------------------------------------------------------------------

_INDOOR_THEMES = frozenset({
    "bedroom_night", "living_room", "kitchen_fridge", "dining_room",
    "work_office", "science_lab", "hospital_room", "school_classroom",
    "bathroom_mirror", "bathroom_bathtub", "supermarket_pizza",
    "gym_fitness", "bank_vault", "courtroom_trial", "server_datacenter",
    "elevator_cabin", "haunted_mansion", "underground_bunker",
    "airplane_cabin", "subway_train",
})
_WATER_THEMES = frozenset({"underwater_ocean", "swimming_pool", "flooded_room"})

# hero_prop -> themes it cannot physically belong to. Portable objects
# (chest, map, crystal, jewel, sword, tablet, face, eyes, ...) are
# deliberately absent: they can appear anywhere.
_HERO_FORBIDDEN_THEMES: dict[str, frozenset] = {
    "ghost_ship": _INDOOR_THEMES | _BODY_THEMES,
    "whale": _INDOOR_THEMES | _BODY_THEMES,
    "sunken_dome": _INDOOR_THEMES | _BODY_THEMES,
    "airship": _INDOOR_THEMES | _BODY_THEMES | _WATER_THEMES,
    "floating_island": _INDOOR_THEMES | _BODY_THEMES | _WATER_THEMES,
    "lava_golem": _WATER_THEMES | frozenset({"arctic_snow"}),
    "fire_dragon": _WATER_THEMES,
}
_HERO_KEYWORDS: dict[str, tuple[str, ...]] = {
    "ghost_ship": ("ghost ship", "tàu ma", "pirate ship", "con tàu ma"),
    "whale": ("whale", "cá voi"),
    "sunken_dome": ("glass dome", "crystal dome", "mái vòm", "vòm kính", "sunken dome"),
    "airship": ("airship", "khinh khí cầu", "zeppelin", "blimp"),
    "floating_island": ("floating island", "floating islands", "đảo bay", "hòn đảo bay", "đảo lơ lửng"),
    "lava_golem": ("lava golem", "golem dung nham", "golem lava", "molten golem"),
    "fire_dragon": ("fire dragon", "rồng lửa", "con rồng", "giant dragon"),
}

# ---------------------------------------------------------------------------
# (f) Script-stated motion vs anim family.
# ---------------------------------------------------------------------------

# script motion -> phrases that state it (actor verbs / states only;
# bare "falls"/"runs" are excluded: "night falls" is not the actor).
_MOTION_CUES: dict[str, tuple[str, ...]] = {
    "fly": ("flies up", "flies away", "flying", "soars", "soaring",
            "bay lên", "bay vút", "bay qua", "bay xuyên", "flies through"),
    "float": ("floats", "floating", "weightless", "trôi nổi", "lơ lửng",
              "bay lơ lửng", "drifts in the air", "trôi dạt"),
    "fall": ("falls down", "falling down", "falls from", "plummets",
             "plummeting", "rơi xuống", "rơi tự do", "lao xuống",
             "đang rơi", "freefall", "free-fall", "rơi thẳng"),
    "run": ("sprints", "sprinting", "runs away", "runs toward",
            "runs forward", "chạy nhanh", "chạy về", "lao đi",
            "chạy trốn", "chạy thục mạng"),
    "walk": ("walks", "walking", "strolls", "strolling", "đi bộ",
             "bước đi", "bước từng", "walks along", "walking along"),
    "sit": ("sits", "sitting", "sits down", "ngồi", "ngồi xuống",
            "sitting down"),
    "kneel": ("kneels", "kneeling", "quỳ", "quỳ gối", "kneels down"),
    "lie": ("lies", "lying flat", "nằm", "nằm bất động", "lies flat",
            "lying on the floor", "nằm dài"),
    "stand_still": ("stands still", "standing still", "stands motionless",
                    "stands frozen", "đứng yên", "đứng im",
                    "đứng bất động", "stands motionless"),
    "tremble": ("trembles", "trembling", "shivers", "shivering",
                "run rẩy", "rùng mình", "shaking with fear",
                "trembling with fear"),
}
# "flying <debris>" / "<debris> flying": the environment moves, not
# the character. Debris nouns are a closed, general class (matter
# thrown by a collapse/explosion/storm), not topic keywords.
_DEBRIS_FLYING_RE = re.compile(
    r"\bflying\s+(dust|debris|branches?|leaves?|sparks?|ash|embers?|smoke|"
    r"sand|stones?|rocks?|dirt|shards?|petals?|papers?|snow|rain|mud|"
    r"feathers?|fragments?|rubble)\b"
    r"|\b(dust|debris|branches?|leaves?|sparks?|ash|embers?|smoke|"
    r"sand|stones?|rocks?|dirt|shards?|petals?|papers?|snow|rain|mud|"
    r"feathers?|fragments?|rubble)\s+flying\b",
    flags=re.IGNORECASE,
)
# Specificity order: a falling beat must win over a walking mention.
_MOTION_ORDER = ("fall", "fly", "float", "run", "walk", "sit", "kneel", "lie", "stand_still", "tremble")

_ANIM_MOTION: dict[str, str] = {
    "fly_sky": "fly", "float_panic": "float",
    "freefall": "fall", "fall_tumble": "fall", "trip_fall": "fall",
    "run_fast": "run",
    "walk_casual": "walk", "walk_sneak": "walk", "walk_stagger": "walk",
    "sit_think": "sit", "slump_desk": "sit",
    "kneel_plead": "kneel", "exhausted_collapse": "kneel",
    "lie_flat_floor": "lie", "faint_flat": "lie",
    "crawl_ground": "crawl", "climb_ladder": "climb", "swim_tread": "swim",
    "jump_leap": "fly", "backflip_spin": "fly", "hero_landing": "fall",
}
# Neutral presentational anims: never convict in check (f).
_NEUTRAL_ANIMS = frozenset({"idle_breathe", "present_explain", "idea_point", "none", ""})
# script motion -> anim families that contradict it. Near-synonyms
# (run vs walk) and stationary-vs-stationary pairs are not conflicts.
_MOTION_CONFLICTS: dict[str, frozenset] = {
    "fly": frozenset({"walk", "run", "fall", "sit", "kneel", "lie", "crawl", "climb", "swim", "misc"}),
    "float": frozenset({"walk", "run", "fall", "sit", "kneel", "lie", "crawl", "climb", "swim", "misc"}),
    "fall": frozenset({"walk", "run", "fly", "float", "sit", "kneel", "lie", "crawl", "climb", "swim", "misc"}),
    "run": frozenset({"fly", "float", "fall", "sit", "kneel", "lie", "crawl", "climb", "swim"}),
    "walk": frozenset({"fly", "float", "fall", "sit", "kneel", "lie"}),
    "sit": frozenset({"walk", "run", "fly", "float", "fall", "kneel", "lie", "climb", "crawl", "swim"}),
    "kneel": frozenset({"walk", "run", "fly", "float", "fall", "sit", "lie", "climb", "crawl", "swim"}),
    "lie": frozenset({"walk", "run", "fly", "float", "fall", "sit", "kneel", "climb", "crawl", "swim"}),
    "stand_still": frozenset({"walk", "run", "fly", "float", "fall", "sit", "kneel", "lie", "climb", "crawl", "swim"}),
    "tremble": frozenset({"walk", "run", "fly", "float", "fall", "climb", "crawl", "swim"}),
}


def _anim_motion_family(anim: str) -> str:
    if anim in _NEUTRAL_ANIMS:
        return "neutral"
    return _ANIM_MOTION.get(str(anim or "").lower(), "misc")


def _script_motions(text: str) -> list[str]:
    """The single most specific motion stated in one text source.

    A beat can narrate a sequence ("walks to the cliff and falls"), so
    only the most specific motion counts: checking every mentioned verb
    would convict the correct anim for the beat's climax.

    Subject guard (same family as the "night falls" exclusion in the
    cue list): "flying" that modifies debris ("flying dust",
    "debris flying") describes the environment, not the character,
    and must not convict a shielding/standing anim. The guard strips
    only "flying" + debris-noun constructions; "flying through the
    air" / "flies up" still count.
    """
    scrubbed = _DEBRIS_FLYING_RE.sub(" ", str(text or ""))
    for m in _MOTION_ORDER:
        if _has_kw(scrubbed, _MOTION_CUES[m]):
            return [m]
    return []


# ---------------------------------------------------------------------------
# Field accessors (tolerant of missing / legacy field shapes).
# ---------------------------------------------------------------------------

def _intent(scene: dict) -> dict:
    intent = scene.get("shot_intent")
    return intent if isinstance(intent, dict) else {}


def _script_text(scene: dict) -> str:
    return " ".join(
        str(scene.get(k) or "")
        for k in ("narration", "action_description", "visual_action", "director_cue", "title")
    )


def _hero_prop(scene: dict) -> str:
    intent = _intent(scene)
    hero = str(intent.get("hero_prop") or scene.get("hero_prop") or "").strip().lower()
    return hero


def _is_hidden(scene: dict) -> bool:
    if str(scene.get("actor_mode") or "auto").lower() == "hidden":
        return True
    if str(scene.get("stickman_anim") or "").lower() == "none":
        return True
    directives = scene.get("asset_directives")
    if isinstance(directives, dict) and directives.get("show_actor") is False:
        return True
    return False


# ---------------------------------------------------------------------------
# Shared hero-frame hide predicate (R3-C).
#
# This module is stdlib-only and imports nothing from ``modules``, so
# it is the one place both the layout solver
# (``cartoon_engine.resolve_hero_actor_adjustment``) and the contract
# check (``_check_hidden_actor`` below) can import the predicate from
# without an import cycle. The solver MUST call
# :func:`hero_owns_frame_hides_actor` for its blanket-hide branch and
# the contract MUST judge solver hiding through the same function:
# two copies of the framing/hero rule drifted apart before (the
# contract could not see solver hiding at all).
#
# The predicate is the OLD blanket rule with ONE correction: the
# rule must read the script. ``action_description`` /
# ``visual_action`` exist to choreograph the stickman, so any
# non-empty text there is actor-presence evidence, whatever verb the
# storyboard chose — "Freeze in awe" choreographs the actor freezing
# even though no _ACTOR_VERB_CUES verb appears in it. Narration only
# counts through the existing _ACTOR_VERB_CUES whole-word cues
# (narration mostly describes the world/hero; a bare narration must
# not veto the hide). ``director_cue`` is camera-plan text, not actor
# choreography, and is deliberately not evidence here.
# ---------------------------------------------------------------------------

_HERO_OWNS_FRAME = frozenset({"captain_face", "glowing_eyes", "monster_silhouettes"})
_HERO_HIDE_FRAMINGS = frozenset({"macro", "closeup", "silhouette"})


def _has_actor_action_evidence(scene: dict) -> bool:
    """True when the script choreographs the actor's presence.

    Non-empty ``action_description`` / ``visual_action`` text is
    evidence by field semantics (those fields choreograph the
    stickman); narration counts only through the shared
    ``_ACTOR_VERB_CUES`` vocabulary — no new keyword list.
    """
    if not isinstance(scene, dict):
        return False
    for key in ("action_description", "visual_action"):
        if str(scene.get(key) or "").strip():
            return True
    return _has_kw(str(scene.get("narration") or ""), _ACTOR_VERB_CUES)


def _hero_frame_gate(scene: dict) -> bool:
    """True when framing/hero alone would hide the actor (no script read).

    Mirrors the solver's pinned order: the silhouette-entity shrink
    rule precedes the hide rule, so a silhouette entity shot never
    satisfies the gate. ``force_actor_visible`` and a missing hero
    also fail the gate, exactly as in the solver's early returns.
    """
    if not isinstance(scene, dict) or scene.get("force_actor_visible"):
        return False
    intent = _intent(scene)
    hero_prop = str(intent.get("hero_prop") or "").strip().lower()
    if not hero_prop:
        return False
    framing = str(intent.get("framing") or "medium").lower()
    subject = str(intent.get("subject") or "")
    if framing == "silhouette" and (hero_prop == "monster_silhouettes" or subject == "entity"):
        return False
    return framing in _HERO_HIDE_FRAMINGS or hero_prop in _HERO_OWNS_FRAME


def hero_owns_frame_hides_actor(scene: dict) -> bool:
    """The solver's blanket-hide decision for one scene.

    True only when the hero owns the frame AND the script carries no
    actor-action evidence. Pure: reads the scene, never mutates it.
    With no action text at all (the intent-only fixtures the Phase 8
    and JS-parity pins use) this is exactly the old rule; with a
    choreographed action it is False and the solver falls through to
    the geometry path, which never blanket-hides.
    """
    return _hero_frame_gate(scene) and not _has_actor_action_evidence(scene)


# ---------------------------------------------------------------------------
# Individual checks. Each returns a list of conflict dicts.
# ---------------------------------------------------------------------------

def _check_theme_bg(scene: dict, theme: str) -> list[dict]:
    bg = str(scene.get("bg_description") or scene.get("background") or "")
    narr = str(scene.get("narration") or "")
    evidence = _place_evidence(bg, narr)
    strong = {p for p, s in evidence.items() if s == "strong"}
    conflicts: list[dict] = []
    if theme in ("dramatic_void", "pitch_black_void"):
        recipe = scene.get("world_recipe")
        has_recipe = isinstance(recipe, dict) and bool(
            recipe.get("shell") or recipe.get("focal_props") or recipe.get("arch_modules")
        )
        if has_recipe:
            # The recipe carries the place geometry; a void theme is a
            # legitimate neutral stage here, not a contradiction.
            return conflicts
        if theme == "pitch_black_void":
            # Darkness is a mood choice; flag, never auto-correct.
            if strong:
                conflicts.append({
                    "code": "theme_bg",
                    "severity": "warning",
                    "message": (
                        f"theme_bg: world_theme=pitch_black_void but bg_description "
                        f"describes a concrete place ({', '.join(sorted(strong))}); "
                        f"darkness may be intentional"
                    ),
                })
            return conflicts
        # dramatic_void without a recipe: a concrete place in the bg
        # should have picked that place's theme.
        if strong:
            target_place = sorted(strong, key=lambda p: list(_PLACE_STRONG).index(p))[0]
            target = _CANONICAL_THEME.get(target_place)
            if target and target != theme:
                conflicts.append({
                    "code": "theme_bg",
                    "severity": "severe",
                    "message": (
                        f"theme_bg: world_theme=dramatic_void but bg_description "
                        f"describes {target_place}; render-time theme resolves to {target}"
                    ),
                    "corrected_theme": target,
                })
            else:
                conflicts.append({
                    "code": "theme_bg",
                    "severity": "warning",
                    "message": (
                        f"theme_bg: world_theme=dramatic_void but bg_description "
                        f"describes {', '.join(sorted(strong))}"
                    ),
                })
        return conflicts

    accepted = _THEME_PLACES.get(theme)
    if accepted is None:
        # Unknown theme value: not this check's job (schema validation
        # elsewhere falls back to a default theme).
        return conflicts
    contradicting = {p for p in strong if p not in accepted}
    # Only STRONG evidence for the theme's own place can save it: weak
    # sky words ("clouds", "sky") in a foreground that strongly names a
    # street must not rescue a sky theme over a street background.
    supported = bool(strong & accepted)
    if contradicting and not supported:
        # Deterministic target: the first contradicting place in the
        # fixed place order (strong evidence order, not dict order).
        target_place = sorted(contradicting, key=lambda p: list(_PLACE_STRONG).index(p))[0]
        target = _CANONICAL_THEME.get(target_place)
        if target and target != theme:
            conflicts.append({
                "code": "theme_bg",
                "severity": "severe",
                "message": (
                    f"theme_bg: world_theme={theme} contradicts bg_description "
                    f"which describes {target_place}; render-time theme resolves to {target}"
                ),
                "corrected_theme": target,
            })
        else:
            conflicts.append({
                "code": "theme_bg",
                "severity": "warning",
                "message": (
                    f"theme_bg: world_theme={theme} contradicts bg_description "
                    f"which describes {', '.join(sorted(contradicting))}; "
                    f"no single canonical theme to resolve to"
                ),
            })
        return conflicts
    if not evidence:
        # No usable bg evidence: narration alone can still contradict
        # the theme, but only as a warning (no render-time correction
        # without a concrete background description). Note: this scans
        # the narration text directly — _place_evidence("") cannot see
        # it, because its strong-phrase scan runs over bg segments.
        # Until-round-2: the fallback runs ONLY when the place-bearing
        # bg segments are actually near-empty. A substantive bg that
        # names no canonical place is place-neutral evidence, not an
        # empty/generic one — letting a narration sky-word override
        # it produced false positives whose own message claimed the
        # bg was empty (e.g. a full 3-segment steampunk bg flagged
        # because the narration mentioned the sky).
        _segs = _split_bg_segments(bg)
        _place_text = ((_segs.get("fgmg") or "") + " " + (_segs.get("background") or "")).strip()
        narr_strong = {p for p, phrases in _PLACE_STRONG.items() if _has_kw(narr, phrases)}
        narr_contra = {p for p in narr_strong if p not in accepted}
        if len(_place_text) < 20 and narr_contra and not (narr_strong & accepted):
            conflicts.append({
                "code": "theme_bg",
                "severity": "warning",
                "message": (
                    f"theme_bg: narration describes {', '.join(sorted(narr_contra))} "
                    f"but world_theme={theme} and bg_description is empty/generic"
                ),
            })
    return conflicts


# ---------------------------------------------------------------------------
# (g) Stored world_recipe enclosure vs bg_description.
# ---------------------------------------------------------------------------
# The recipe compiler paints the recipe's shell/architecture literally:
# an interior_room shell draws stone walls, columns and torches even
# when bg_description describes open sky. Check (a) cannot see that —
# it judges the theme, and the theme here is usually right (sky_clouds
# over a storm-cloud bg). This check judges the RECIPE's enclosure
# against the bg's openness, from the stored recipe only (an inferred
# recipe is the reconciler's job, not the contract's). Warning only:
# flagged, pixels unchanged, never auto-corrected.

_RECIPE_ENCLOSED_SHELLS = frozenset({"interior_room", "corridor", "underwater", "organic_cavity"})
_RECIPE_OPEN_SHELLS = frozenset({"outdoor_open", "aerial_sky", "elevated_deck"})
_RECIPE_INDOOR_ARCH = frozenset({
    "arched_window", "modern_window", "wooden_stairs", "bricked_door",
    "chandelier", "torches_sconces", "cobwebs", "columns_pillars",
    "bookshelves", "lab_screens", "vanity_mirror_crimson",
})
_OPEN_AIR_STRONG = (
    "storm cloud", "storm sky", "dark storm sky", "open sky",
    "in the clouds", "floating island", "night sky", "starry sky",
    "clear sky", "blue sky", "bầu trời", "đám mây", "tầng mây",
    "ngoài trời", "giữa không trung", "trên mây", "trên bầu trời",
)
_OPEN_AIR_WEAK = ("cloud", "clouds", "sky", "horizon", "storm", "rain", "wind", "birds", "mây")
_ENCLOSURE_STRONG = (
    "stone wall", "brick wall", "tường đá", "trong phòng",
    "inside the", "interior", "stone hall", "đại sảnh", "hành lang",
    "căn phòng", "phòng đá", "stone chamber", "underground hall",
)


def _check_recipe_bg(scene: dict) -> list[dict]:
    recipe = scene.get("world_recipe")
    if not isinstance(recipe, dict) or not recipe:
        return []
    shell = str(recipe.get("shell") or "").strip().lower()
    arch = [str(m).strip().lower() for m in (recipe.get("arch_modules") or [])]
    # enclosed_components: the recipe components that actually produced
    # the verdict, in the order they are counted below. The message
    # MUST name these (not just the shell): an open shell flipped to
    # "enclosed" by its floor/arch components is not a shell problem,
    # and telling the reader to fix the shell sends them to the one
    # field that was already right.
    enclosed_components: list[str] = []
    if shell in _RECIPE_ENCLOSED_SHELLS:
        recipe_side = "enclosed"
        enclosed_components.append(f"shell={shell}")
    elif shell in _RECIPE_OPEN_SHELLS:
        recipe_side = "open"
    elif sum(1 for m in arch if m in _RECIPE_INDOOR_ARCH) >= 2:
        recipe_side = "enclosed"
        enclosed_components = [f"arch={m}" for m in arch if m in _RECIPE_INDOOR_ARCH]
    else:
        return []
    if recipe_side == "open":
        # Stream C (until-done): a reconciled OPEN shell can still
        # carry enclosed debris. The real F3 S07 recipe has shell
        # outdoor_open but a stone-brick floor, a columns_pillars
        # module and wall-slot focal props (back_wall_left) — the
        # old rule saw only the shell and stayed silent while the
        # renderer drew columns, a stone floor and a shield on a
        # wall into a storm-cloud sky. Enclosure is a property of
        # the recipe's COMPONENTS, not of the shell alone: count
        # enclosed components, and two or more of them make the
        # recipe enclosed whatever the shell says. One enclosed
        # component alone (a lone column in a plaza) stays legal.
        _counted: list[str] = []
        _enclosed_floors = frozenset({
            "stone_brick", "stone", "marble", "wood_planks",
            "wood", "tile", "carpet",
        })
        _floor = str(recipe.get("floor_mat") or "").strip().lower()
        if _floor in _enclosed_floors:
            _counted.append(f"floor_mat={_floor}")
        _wall = str(recipe.get("wall_mat") or "").strip().lower()
        if _wall not in ("", "none"):
            _counted.append(f"wall_mat={_wall}")
        for m in arch:
            if m in _RECIPE_INDOOR_ARCH:
                _counted.append(f"arch={m}")
        focal = recipe.get("focal_props") or []
        if isinstance(focal, list):
            for fp in focal:
                if not isinstance(fp, dict):
                    continue
                slot = str(fp.get("slot") or "").lower()
                if "wall" in slot or "ceiling" in slot:
                    _counted.append(f"focal_slot={slot}")
                    break
        if len(_counted) >= 2:
            recipe_side = "enclosed"
            enclosed_components = _counted
    bg = str(scene.get("bg_description") or scene.get("background") or "")
    segments = _split_bg_segments(bg)
    place_text = segments["fgmg"] + " " + segments["background"]
    has_open = _has_kw(place_text, _OPEN_AIR_STRONG) or _count_kw(place_text, _OPEN_AIR_WEAK) >= 2
    has_enclosed = _has_kw(place_text, _ENCLOSURE_STRONG) or _has_kw(place_text, _PLACE_STRONG["indoor"])
    if has_open and not has_enclosed:
        bg_side = "open"
    elif has_enclosed and not has_open:
        bg_side = "enclosed"
    else:
        return []
    if recipe_side == bg_side:
        return []
    return [{
        "code": "recipe_bg",
        "severity": "warning",
        "message": (
            f"recipe_bg: world_recipe shell={shell or 'none'} draws an {recipe_side} "
            f"place but bg_description describes an {bg_side} place "
            f"(enclosed_components={','.join(enclosed_components) or 'none'}; "
            f"arch_modules={','.join(arch) or 'none'})"
        ),
    }]


def _check_anim_physics(scene: dict) -> list[dict]:
    anim = str(scene.get("stickman_anim") or "").lower()
    physics = str(scene.get("world_physics") or "normal").lower()
    text = _script_text(scene)
    conflicts: list[dict] = []
    if not anim or anim == "none":
        return conflicts
    exempt_frozen = _has_kw(text, _FROZEN_MIDACTION_EXEMPT)
    if physics == "time_freeze" and anim in _TRAVEL_ANIMS and not exempt_frozen:
        conflicts.append({
            "code": "anim_physics",
            "severity": "warning",
            "message": (
                f"anim_physics: world_physics=time_freeze but stickman_anim={anim} "
                f"is travelling while time is frozen"
            ),
        })
    if physics != "time_freeze" and _has_kw(text, _FREEZE_CUES) and anim in _TRAVEL_ANIMS and not exempt_frozen:
        conflicts.append({
            "code": "anim_physics",
            "severity": "warning",
            "message": (
                f"anim_physics: script says time stops but world_physics={physics} "
                f"and stickman_anim={anim} keeps travelling"
            ),
        })
    if _has_kw(text, _FLOAT_CUES):
        grounded = anim not in _AIRBORNE_ANIMS
        if grounded and physics in ("normal", "heavy_crash"):
            conflicts.append({
                "code": "anim_physics",
                "severity": "warning",
                "message": (
                    f"anim_physics: script says the scene floats weightlessly but "
                    f"world_physics={physics} and stickman_anim={anim} is grounded"
                ),
            })
        elif grounded and physics == "zero_gravity" and anim in _TRAVEL_ANIMS:
            conflicts.append({
                "code": "anim_physics",
                "severity": "warning",
                "message": (
                    f"anim_physics: script says the scene floats in zero gravity but "
                    f"stickman_anim={anim} walks/runs on the ground"
                ),
            })
    if _has_kw(text, _CRASH_CUES) and physics == "zero_gravity":
        conflicts.append({
            "code": "anim_physics",
            "severity": "warning",
            "message": (
                "anim_physics: script describes a crash impact but "
                "world_physics=zero_gravity"
            ),
        })
    return conflicts


def _check_framing(scene: dict) -> list[dict]:
    intent = _intent(scene)
    framing = str(intent.get("framing") or "").lower()
    shot_type = str(scene.get("shot_type") or "").lower()
    if not framing or not shot_type:
        return []
    allowed = _FRAMING_SHOT_TYPES.get(framing)
    if allowed is None or shot_type in allowed:
        return []
    return [{
        "code": "framing_shot_type",
        "severity": "warning",
        "message": (
            f"framing_shot_type: shot_intent.framing={framing} (camera plan) "
            f"but shot_type={shot_type}; shot_intent wins, shot_type is stale"
        ),
    }]


def _check_hidden_actor(scene: dict) -> list[dict]:
    conflicts: list[dict] = []
    theme = str(scene.get("world_theme") or "").lower()
    narr = str(scene.get("narration") or "")
    action = str(scene.get("action_description") or scene.get("visual_action") or "")
    cue = str(scene.get("director_cue") or "")
    script = f"{narr} {action} {cue}"
    intent = _intent(scene)
    subject = str(intent.get("subject") or "").lower()
    transition = str(scene.get("transition_in") or scene.get("transition_out") or "").lower()

    if _is_hidden(scene):
        # Legitimate hidden shots: inside the body, or a dive transition
        # into the body — unless the script explicitly puts the actor
        # standing in the center of the frame.
        exempt = theme in _BODY_THEMES or transition in _DIVE_TRANSITIONS
        if _has_kw(script, _CENTER_CUES):
            conflicts.append({
                "code": "hidden_actor",
                "severity": "warning",
                "message": (
                    "hidden_actor: actor is hidden but the script says the "
                    "character stands in the center of the frame"
                ),
            })
        elif not exempt:
            if _has_kw(action, _ACTOR_VERB_CUES) and subject not in _OBJECT_SUBJECTS:
                conflicts.append({
                    "code": "hidden_actor",
                    "severity": "warning",
                    "message": (
                        "hidden_actor: actor is hidden but action_description "
                        "choreographs the character moving/acting"
                    ),
                })
    else:
        if _has_kw(cue, _HIDE_CUES):
            conflicts.append({
                "code": "hidden_actor",
                "severity": "warning",
                "message": (
                    "hidden_actor: camera plan says hide the character but "
                    "the actor is visible in this shot"
                ),
            })
    # Solver hiding, through the SHARED predicate: the framing/hero
    # gate would hide the actor, but the script choreographs the
    # actor's presence. Post-fix the solver itself does NOT hide such
    # a scene (the shared predicate vetoes on action evidence and the
    # geometry path keeps the actor, possibly shrunk/displaced beside
    # a frame-owning hero) — so this is a tension warning for review,
    # not a claim that the actor is absent: hero and actor are both
    # choreographed into one frame and their balance needs a human
    # look. It fires only when the actor is not hidden by an explicit
    # mechanism above; that branch owns explicitly-hidden shots.
    if not _is_hidden(scene) and _hero_frame_gate(scene) and _has_actor_action_evidence(scene):
        intent_gate = _intent(scene)
        framing = str(intent_gate.get("framing") or "").lower()
        hero_prop = str(intent_gate.get("hero_prop") or "")
        if str(scene.get("action_description") or "").strip():
            evidence_field = "action_description"
        elif str(scene.get("visual_action") or "").strip():
            evidence_field = "visual_action"
        else:
            evidence_field = "narration"
        conflicts.append({
            "code": "hero_actor_tension",
            "severity": "warning",
            "message": (
                f"hero_actor_tension: hero owns the frame (framing={framing}, "
                f"hero_prop={hero_prop}) but the script choreographs the "
                f"actor ({evidence_field}); the solver keeps the actor "
                f"on the geometry path — review the hero/actor balance"
            ),
        })
    return conflicts


def _check_hero_theme(scene: dict, theme: str) -> list[dict]:
    hero = _hero_prop(scene)
    if not hero:
        return []
    forbidden = _HERO_FORBIDDEN_THEMES.get(hero)
    if forbidden is None or theme not in forbidden:
        return []
    # Intentional juxtaposition: the script itself names the hero, or the
    # world recipe explicitly places it — the episode meant it there.
    script = _script_text(scene)
    if _has_kw(script, _HERO_KEYWORDS.get(hero, ())):
        return []
    recipe = scene.get("world_recipe")
    if isinstance(recipe, dict):
        focal = recipe.get("focal_props") or []
        queries = " ".join(str(fp.get("query") or "") for fp in focal if isinstance(fp, dict))
        if _has_kw(queries, _HERO_KEYWORDS.get(hero, ())):
            return []
    return [{
        "code": "hero_theme",
        "severity": "warning",
        "message": (
            f"hero_theme: hero_prop={hero} cannot belong to world_theme={theme}; "
            f"the script never names the hero, so the camera plan likely leaked it in"
        ),
    }]


def _check_anim_script(scene: dict) -> list[dict]:
    anim = str(scene.get("stickman_anim") or "").lower()
    family = _anim_motion_family(anim)
    if family in ("neutral", ""):
        return []
    conflicts: list[dict] = []
    seen: set[str] = set()
    for source in (
        str(scene.get("action_description") or scene.get("visual_action") or ""),
        str(scene.get("narration") or ""),
    ):
        for motion in _script_motions(source):
            if motion in seen:
                continue
            seen.add(motion)
            if family in _MOTION_CONFLICTS.get(motion, frozenset()):
                conflicts.append({
                    "code": "anim_script",
                    "severity": "warning",
                    "message": (
                        f"anim_script: script says the character {motion.replace('_', ' ')} "
                        f"but stickman_anim={anim} is a {family} motion"
                    ),
                })
                break
    return conflicts


# ---------------------------------------------------------------------------
# Public API.
# ---------------------------------------------------------------------------

def build_shot_contract(scene: dict) -> dict:
    """Resolve one scene into a single checked contract.

    Pure: never mutates ``scene``. ``theme`` is the render-time
    effective theme (the stored theme, or the severe-correction target
    when check (a) resolved it); ``corrected_theme`` is ``None`` when
    no correction applies. ``conflicts`` entries carry ``code``,
    ``severity`` (``severe`` | ``warning``) and ``message``; severe
    theme conflicts also carry ``corrected_theme``.
    """
    if not isinstance(scene, dict):
        scene = {}
    theme = str(scene.get("world_theme") or "city_street").lower()
    intent = _intent(scene)
    shot_type = str(scene.get("shot_type") or "").lower()
    framing = str(intent.get("framing") or "").lower() or _SHOT_TYPE_FRAMING.get(shot_type, "medium")
    conflicts: list[dict] = []
    conflicts.extend(_check_theme_bg(scene, theme))
    conflicts.extend(_check_recipe_bg(scene))
    conflicts.extend(_check_anim_physics(scene))
    conflicts.extend(_check_framing(scene))
    conflicts.extend(_check_hidden_actor(scene))
    conflicts.extend(_check_hero_theme(scene, theme))
    conflicts.extend(_check_anim_script(scene))

    corrected: Optional[str] = None
    for c in conflicts:
        if c.get("severity") == "severe" and c.get("corrected_theme"):
            corrected = str(c["corrected_theme"])
            break
    return {
        "theme": corrected or theme,
        "action": str(scene.get("stickman_anim") or ""),
        "physics": str(scene.get("world_physics") or "normal"),
        "framing": framing,
        "subject": str(intent.get("subject") or "general"),
        "hero_prop": _hero_prop(scene) or None,
        "conflicts": conflicts,
        "needs_review": bool(conflicts),
        "corrected_theme": corrected,
    }


def validate_shot_contract(scene: dict) -> tuple[dict, bool, list[str]]:
    """Validate one scene: ``(contract, needs_review, reasons)``.

    Pure: never mutates ``scene``. ``reasons`` are stable,
    grep-able strings of the form
    ``shot_contract:<code>:<severity>:<detail>``.
    """
    contract = build_shot_contract(scene)
    reasons = [
        f"shot_contract:{c['code']}:{c['severity']}:{c['message']}"
        for c in contract["conflicts"]
    ]
    return contract, bool(reasons), reasons


def flag_scene_with_contract(scene: dict) -> dict:
    """Flag ``scene`` in place when its contract conflicts.

    Mutates ONLY ``needs_review`` / ``review_reasons`` (appended and
    deduped, preserving pre-existing flags). Returns ``scene``.
    """
    if not isinstance(scene, dict):
        return scene
    _contract, needs, reasons = validate_shot_contract(scene)
    if needs:
        existing = scene.get("review_reasons")
        if not isinstance(existing, list):
            existing = []
            scene["review_reasons"] = existing
        for r in reasons:
            if r not in existing:
                existing.append(r)
        scene["needs_review"] = True
    return scene


def flag_scenes_with_contract(scenes: list[dict]) -> list[dict]:
    """Flag every scene in ``scenes``; the single storyboard choke point
    calls this once, after all staging / camera / rig / asset steps."""
    for sc in scenes or []:
        flag_scene_with_contract(sc)
    return scenes


def render_time_corrected_scene(scene: dict) -> dict:
    """Render-time copy with a severe theme contradiction resolved.

    Returns the original object unchanged when there is no severe
    theme correction (the common case, including every clean scene),
    else a shallow copy whose ``world_theme`` is the contract's
    resolved theme. The caller's scene is never mutated here — flag
    it first with :func:`flag_scene_with_contract` (or use
    :func:`prepare_render_scene`, which does both in one validation).
    """
    if not isinstance(scene, dict):
        return scene
    contract = build_shot_contract(scene)
    corrected = contract.get("corrected_theme")
    if not corrected or corrected == str(scene.get("world_theme") or "").lower():
        return scene
    out = dict(scene)
    out["world_theme"] = corrected
    return out


def prepare_render_scene(scene: dict) -> dict:
    """Flag the caller's scene, then return its render-time copy.

    The single render choke point (head of
    ``render_unified_2d_frame``): flags the original scene dict with
    ``needs_review`` / ``review_reasons`` when the contract conflicts,
    and returns the render-time copy (theme-corrected only on a severe
    theme/bg contradiction, otherwise the original object itself).
    One validation pass serves both halves.
    """
    if not isinstance(scene, dict):
        return scene
    contract, needs, reasons = validate_shot_contract(scene)
    if needs:
        existing = scene.get("review_reasons")
        if not isinstance(existing, list):
            existing = []
            scene["review_reasons"] = existing
        for r in reasons:
            if r not in existing:
                existing.append(r)
        scene["needs_review"] = True
    corrected = contract.get("corrected_theme")
    if corrected and corrected != str(scene.get("world_theme") or "").lower():
        out = dict(scene)
        out["world_theme"] = corrected
        return out
    return scene


def context_check(scene: dict) -> dict:
    """Lightweight helper for the other streams (B/C gating, layout).

    Pure, no mutation: the resolved contract with conflicts reduced
    to codes, so a caller can gate a keyword channel on
    ``needs_review`` / a specific code without importing any renderer.
    """
    contract = build_shot_contract(scene)
    return {
        "theme": contract["theme"],
        "action": contract["action"],
        "physics": contract["physics"],
        "framing": contract["framing"],
        "subject": contract["subject"],
        "hero_prop": contract["hero_prop"],
        "conflict_codes": [c["code"] for c in contract["conflicts"]],
        "severities": [c["severity"] for c in contract["conflicts"]],
        "needs_review": contract["needs_review"],
        "corrected_theme": contract["corrected_theme"],
    }
