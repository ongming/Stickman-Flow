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
stdlib-only and imports nothing from the sibling package so the other streams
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
    (c) the effective framing (``shot_spec.camera.framing`` when a
        shot_spec is present, else ``shot_intent.framing``) vs
        ``shot_type`` (the plan/spec wins; flag only).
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
        never convict — EXCEPT the gesturing presentational anims
        (``present_explain`` / ``idea_point``) against a stated
        locomotion/posture motion: standing presenting while the
        script says "fly" is the golden S02 must-not and IS flagged.
        ``idle_breathe`` / ``none`` stay fully neutral.
    (g) a stored ``world_recipe``'s enclosure (interior shell / indoor
        architecture) vs the openness of ``bg_description`` — warning
        only, never auto-corrected (the F3 S07 interior-room-over-a-
        storm-cloud case: the theme was right, the recipe was not);
        the message names the recipe components that produced the
        verdict, not just the shell.
    (h) a key object named in ``bg_description`` (foreground /
        midground) or ``action_description`` / ``visual_action``
        that no drawn record evidences: no matching stored focal
        prop, hero / subject, animated asset or recipe component,
        and no slot left in the render-time inference that fills at
        most four focal props from ``bg_description`` — warning
        only, naming the object. The inference mirror is
        deliberately generous (a bg-named object inside the cap
        counts as drawn): the check convicts only action-only
        objects and objects crowded out of the cap. Narration /
        title never name a key object and never evidence one.
    (i) a stored ``world_recipe``'s sky / horizon / floor family vs
        ``bg_description`` where check (g) stayed silent (no
        enclosure contradiction) — warning only, naming the field.
        Only direct time-of-day / place-family contradictions count.
    (j) a focal prop repeated identically (same query, slot and
        scale) in three or more shots of one episode, where a given
        shot's own ``bg_description`` / ``action_description`` never
        names it — warning only, naming the focal and its occurrence
        count. This check needs episode context, which reaches it
        two ways, explicit list first: an ``episode_scenes`` /
        ``scene_index`` argument, or the scene-carried
        ``_excess_repeat`` entries attached by the episode-level
        :func:`attach_excess_repeat_context` (the same carried-
        context pattern as ``_focal_repetition``) and read by a
        single-scene caller; with neither, single-scene callers
        get no (j) flags, by design. K = 3, episode-wide.
    (k) ``shot_spec`` consumption (R6 design §1/§1b/§2/§8), only
        when a scene carries a dict-valued ``shot_spec`` — silent
        otherwise, so legacy scenes are unaffected: recognised
        theme-family mismatch, structural problems in present
        ``objects[]`` entries, the richness floor on ``objects[]``
        counting ONLY concrete objects (slot + positive scale;
        R6-D, R5-C correction — prose is never counted), spec-layer
        vs prose-layer consistency, and exactly one ``primary``
        object with placement. No other enum is validated
        (vocabularies unlisted).
    (m) consume-all audit (R6-D, §1b/§2.3): when the scene carries
        the composer's draw record (``_composer_draw_record``),
        every declared ``objects[]`` asset must be placed or
        dropped, with dropped entries naming asset + reason.
        Silent with no record; placed extras are never flagged.
    (n) primary visibility (R6-D, §5/§8): the primary object must
        be the largest declared object by scale, and (with a draw
        record) must be placed, not dropped, not >= 0.50 covered,
        not < 0.50 remaining in the crop.
    (o) focal_absent carried (R6-D): draw-record absent entries
        surface as ``focal_absent`` conflicts through the normal
        flagging channel, so they reach episode.json even when
        the solver's shared-list append dropped them.
    (p) pending spec-fx (R6-D): a validated golden fx enum with no
        fragment implementation yet is flagged until the composer
        records it as applied. Validated is not drawn.
    (l) LIGHT / PALETTE presence in a labelled 5-layer description
        (§1b floor, §10 light leg) — warning only, naming the empty
        side. Only descriptions naming all three spatial layers are
        judged; unlabelled and single-label terse descriptions are
        silent (those formats predate / never claimed the floor).
        Consistency of the applied light needs
        the composer's atmosphere record (insertion point in (l)).

* No check here certifies a shot: ``needs_review is False`` means
  only "no conflict found", never "cinematic" (§10). Depth,
  motion, light and scale are proven only by render + eye check
  (one-sentence §8 + the 4-point bar). "Enough objects" is the
  floor (§1b), never the goal.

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
  R7-A: :func:`prepare_render_scene` / :func:`flag_scene_with_contract`
  judge the render-populated copy (``world_composer.populate_render_spec``,
  copy-only, lazy import to keep this module stdlib-only); the
  caller never gains ``shot_spec`` / ``_shot_spec_source`` keys.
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
# Neutral presentational anims: never convict in check (f) as a
# MOTION family — except the gesturing subset below, which is a
# standing presentation and contradicts a stated locomotion /
# posture motion (golden must-not #1: present_explain while the
# script says "fly"). idle_breathe / none stay fully neutral: they
# assert no gesture at all.
_NEUTRAL_ANIMS = frozenset({"idle_breathe", "present_explain", "idea_point", "none", ""})
# Standing-presentation gestures: contradict any specific
# locomotion/posture motion the script states. stand_still and
# tremble are NOT in this set: presenting while standing still is
# compatible, and trembling is a state, not a posture.
_PRESENTATIONAL_ANIMS = frozenset({"present_explain", "idea_point"})
_PRESENTATION_CONFLICTS = frozenset({"fly", "float", "fall", "run", "walk",
                                     "sit", "kneel", "lie", "crawl", "climb", "swim"})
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


def _shot_spec(scene: dict) -> dict | None:
    """The machine-readable shot_spec, when the scene carries one.

    Field names follow SHOT_SPEC_DESIGN.md §1 (until-r6): ``objects[]``
    (``asset`` / ``layer`` / ``slot`` / ``scale`` / ``depth``),
    ``character``, ``camera``, ``theme``, ``physics``, ``fx[]``.
    Anything else (missing key, non-dict value) is "no shot_spec":
    the spec does not exist in the code at e5bbd7e yet, so every
    consumer below must behave exactly as before when it is absent,
    and must never invent enum values the spec has not listed.
    """
    spec = scene.get("shot_spec") if isinstance(scene, dict) else None
    return spec if isinstance(spec, dict) else None


def _effective_framing(scene: dict) -> str:
    """The shot's framing from the single source of truth, when present.

    ``shot_spec.camera.framing`` wins over ``shot_intent.framing``
    (the design makes shot_spec the sole truth for drawing); with
    no shot_spec the camera-plan framing is used exactly as before.
    Only checks (c) and the (h) macro exemption read this — the
    shared hide predicate keeps reading shot_intent, as specified.
    """
    spec = _shot_spec(scene)
    if spec is not None:
        camera = spec.get("camera")
        if isinstance(camera, dict):
            framing = str(camera.get("framing") or "").strip().lower()
            if framing:
                return framing
    return str(_intent(scene).get("framing") or "").lower()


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
# This module is stdlib-only and imports nothing from the sibling package, so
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
        # R6-D: violent_impact is a grounding impact physics like
        # heavy_crash (both added as WORLD_PHYSICS values); a
        # weightless script with a grounded actor under either is
        # the same contradiction. No behaviour equivalence is
        # claimed for rendering — only this contradiction rule.
        if grounded and physics in ("normal", "heavy_crash", "violent_impact"):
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
    framing = _effective_framing(scene)
    shot_type = str(scene.get("shot_type") or "").lower()
    if not framing or not shot_type:
        return []
    allowed = _FRAMING_SHOT_TYPES.get(framing)
    if allowed is None or shot_type in allowed:
        return []
    source = "shot_spec.camera.framing" if _shot_spec(scene) is not None else "shot_intent.framing"
    return [{
        "code": "framing_shot_type",
        "severity": "warning",
        "message": (
            f"framing_shot_type: {source}={framing} "
            f"but shot_type={shot_type}; the plan framing wins, shot_type is stale"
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
    # Golden must-not #1 (earth-s02-golden-shot.md §9): a standing
    # presentation while the script states a locomotion/posture
    # motion. Presentational anims are "neutral" as a motion
    # family, so this branch runs instead of the family-conflict
    # branch below — never both for one scene.
    # INSERTION POINT for the spec form: shot_spec.character's
    # action verb (e.g. fly_forward_east) is target vocabulary,
    # not a code enum, and must NOT be substring-mapped to a
    # motion family here (a verb like butterfly_dance contains
    # "fly" without flying). When R6 defines the closed verb
    # enum + verb->motion table, read the verb through that
    # table HERE and run the same conflict logic; until then the
    # verb reaches this check only via action_description /
    # narration, as it does for the live S02 flag.
    if anim in _PRESENTATIONAL_ANIMS:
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
                if motion in _PRESENTATION_CONFLICTS:
                    conflicts.append({
                        "code": "anim_script",
                        "severity": "warning",
                        "message": (
                            f"anim_script: script says the character {motion.replace('_', ' ')} "
                            f"but stickman_anim={anim} is a standing presentation "
                            f"(presenting at a board while flying is the golden S02 must-not)"
                        ),
                    })
                    break
            if conflicts:
                break
        return conflicts
    if family in ("neutral", ""):
        return []
    conflicts = []
    seen = set()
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
# (h) Key objects named in bg/action with no drawn record (R4-C).
#
# Local mirror of the repo's own object vocabulary (context_gate
# OBJECT_VOCABULARY + focal_registry aliases + object painters) —
# this module stays stdlib-only and imports nothing from the sibling package,
# so the table is duplicated here in miniature, generic object words
# only, no topic names. Narration / title are NEVER read here: the
# context-gate rule is that they never evidence a place or an
# object, so a key object must be named in bg_description (the
# foreground/midground segments, which state what is in frame) or
# in the choreography fields (action_description / visual_action).
#
# Drawn evidence for an object is any record the renderer actually
# places: a stored focal prop, the hero_prop / subject, an animated
# asset, a recipe arch module, or a dedup-suppression record (the
# object was intentionally suppressed as a duplicate of the hero —
# accounted for, not missing). On top of that, the render-time
# reconciler fills at most _FOCAL_TOTAL_CAP focal props from
# bg_description itself, so a bg-named object inside the cap counts
# as drawn even when the stored recipe is null: flagging it would
# claim the renderer never attempts it, which the reconciler's own
# output disproves. The cap is counted in the reconciler's chunk
# order, and an open-vocabulary chunk ("fern leaves") occupies a
# slot exactly like a named object, so it can crowd a later key
# object out of the cap. Only objects outside the cap, and objects
# named only in the action fields (the reconciler scans bg prose,
# not choreography), can be missing.
#
# Macro / closeup exemption (the pinned F3 S03 rule, generalised):
# in a macro/closeup shot the face fills the frame by design, and an
# entity named only in the action ("stare at the whale") is
# out-of-frame context, not a missing drawing. The exemption needs
# BOTH the framing and the action-only naming; a macro shot whose bg
# itself names the object is judged normally.
# ---------------------------------------------------------------------------

# Cap semantics (R6-A, decided in round 6 — COMPOSER_PLAN §2.3):
# the reconciler's caps are now PER LAYER (foreground / midground /
# background / sky <= 4 each, total counted <= 10, diagram-explicit
# and marked-support props exempt; world_composer
# _SCENE_OBJECT_LAYER_CAPS / _SCENE_OBJECT_TOTAL_CAP). The old
# total cap-4 and diagram ceiling 6 are gone, and with them the
# cap_tension_hard unreachable floor: the §1b richness floor
# (>= 7 objects: FG >= 3 + MG >= 3 + BG >= 1) fits inside the
# per-layer/total budget. This mirror counts ONLY the total cap:
# the flat slot walk carries no layer (the reconciler's layer is
# geometric — slot/y — not the prose segment), so a per-layer
# drop cannot be mirrored here; such drops surface through the
# reconciler's own scene_object_cap:/bg_object_cap: records.
# Counting the total only can under-flag (a 5th-in-layer object
# counts as drawn here), never invent a missing object — the
# mirror's stated safe direction. A beyond-cap flag from this
# check is a RECORD of a drop under today's total cap (object +
# slot position + reason, in the message), NEVER a final verdict
# that the object must stay dropped, and never a reason to lower
# the floor.
_FOCAL_TOTAL_CAP = 10

_KEY_OBJECT_PHRASES: dict[str, tuple[str, ...]] = {
    "tower": ("tower", "towers", "clock tower", "stone tower", "cloud tower",
              "watchtower", "bell tower", "tháp", "tháp đồng hồ"),
    "castle": ("castle", "castles", "cloud castle", "palace", "fortress", "lâu đài"),
    "bridge": ("bridge", "bridges", "stone bridge", "cloud bridge", "wooden bridge",
               "cây cầu", "cầu"),
    "wall": ("wall", "walls", "stone wall", "coral wall", "brick wall",
             "tường", "bức tường", "tường đá"),
    "pillar": ("pillar", "pillars", "column", "columns", "cột đá", "trụ đá"),
    "cliff": ("cliff", "cliffs", "cliff face", "rock cliff", "stone cliff", "sea cliff"),
    "robot": ("robot", "robots", "clockwork robot", "người máy"),
    "golem": ("golem", "lava golem", "stone golem", "rock golem", "người đá"),
    "dragon": ("dragon", "dragons", "cloud dragon", "fire dragon", "rồng", "rồng lửa"),
    "monster": ("monster", "monsters", "lava monster", "sea monster",
                "machine monster", "quái vật", "quái thú"),
    "whale": ("whale", "whales", "sky whale", "flying whale", "giant whale", "cá voi"),
    "dinosaur": ("dinosaur", "dinosaurs", "t-rex", "trex", "khủng long"),
    "herd": ("herd", "herd of dinosaurs", "dinosaur herd", "pack", "bầy"),
    "flock": ("flock", "flock of birds", "swarm"),
    "city": ("city", "town", "village", "thành phố", "thị trấn"),
    "lake": ("lake", "lakes", "mountain lake", "glowing lake", "hồ"),
    "sun": ("sun", "sun disc", "mặt trời"),
    "sunset": ("sunset", "sunset sun", "setting sun", "red sun", "golden sun",
               "hoàng hôn", "mặt trời lặn"),
    "volcano": ("volcano", "volcanoes", "núi lửa"),
    "dome": ("dome", "glass dome", "crystal dome", "sunken dome", "mái vòm", "vòm"),
    "temple": ("temple", "shrine", "ngôi đền"),
    "nest": ("nest", "dinosaur nest", "tổ chim", "tổ"),
    "egg": ("egg", "eggs", "dinosaur egg", "trứng"),
    "pearl": ("pearl", "pearls", "ngọc trai"),
    "jewel": ("jewel", "jewels", "gem", "gems", "wind jewel", "fire jewel", "viên ngọc"),
    "crystal": ("crystal", "crystals", "fire crystal", "time crystal", "tinh thể", "pha lê"),
    "airship": ("airship", "airships", "blimp", "zeppelin", "khinh khí cầu"),
    "ship": ("ship", "ships", "boat", "boats", "sailboat", "ghost ship",
             "pirate ship", "thuyền", "con tàu", "tàu ma"),
    "chimney": ("chimney", "chimneys", "smokestack", "ống khói"),
    "pedestal": ("pedestal", "pedestals", "plinth", "podium", "dais", "socle", "riser", "bệ đá", "bệ"),
    "coral": ("coral", "coral reef", "san hô"),
    "rock": ("rock", "rocks", "stone", "stones", "tảng đá", "hòn đá"),
    "tree": ("tree", "trees", "palm tree", "ancient tree", "cây", "cây cọ"),
    "mountain": ("mountain", "mountains", "núi"),
    "river": ("river", "rivers", "sông", "dòng sông"),
    "cave": ("cave", "caves", "cavern", "hang động", "hang"),
    "chest": ("chest", "treasure chest", "rương kho báu", "rương"),
    "shield": ("a shield", "the shield", "round shield", "wooden shield", "khiên"),
    "gear": ("gear", "gears", "bánh răng", "bánh xe răng"),
    "clock": ("clock", "clocks", "alarm clock", "đồng hồ"),
    "sword": ("sword", "swords", "fire sword", "blade", "thanh kiếm", "kiếm lửa"),
    "whirlpool": ("whirlpool", "whirlpools", "vortex"),
    "carriage": ("carriage", "carriages", "steam carriage", "steam carriages",
                 "xe ngựa", "xe hơi nước"),
    "house": ("house", "houses", "brick house", "brick houses", "hut", "huts"),
    "lamp": ("lamp", "lamps", "gas lamp", "gas lamps", "lantern", "đèn lồng"),
    "statue": ("statue", "statues", "tượng"),
    "palace": ("palace", "palaces"),
    "fountain": ("fountain", "fountains"),
    "well": ("water well", "a well", "the well", "giếng"),
    "throne": ("throne", "thrones", "ngai vàng"),
    "crown": ("crown", "crowns", "vương miện"),
    "anchor": ("anchor", "anchors", "mỏ neo", "neo"),
    "barrel": ("barrel", "barrels", "thùng gỗ", "thùng"),
    "compass": ("compass", "la bàn"),
    "map": ("map", "maps", "treasure map", "torn map", "bản đồ kho báu", "bản đồ"),
    "torch": ("torch", "torches", "đuốc", "ngọn đuốc"),
    "bookshelf": ("bookshelf", "bookshelves", "bookcase", "kệ sách", "giá sách"),
    "window": ("window", "windows", "cửa sổ"),
    "candle": ("candle", "candles", "nến", "cây nến"),
    "scroll": ("scroll", "scrolls", "ancient scroll", "cuộn giấy"),
    "tent": ("tent", "tents", "lều"),
    "skull": ("skull", "skulls", "đầu lâu", "hộp sọ"),
    "key": ("key", "keys", "chìa khóa", "chìa khoá"),
    "cannon": ("cannon", "cannons", "đại bác", "pháo"),
    "submarine": ("submarine", "submarines", "tàu ngầm", "tàu lặn"),
    "cactus": ("cactus", "xương rồng"),
    "globe": ("globe", "earth globe", "quả địa cầu"),
    "planet": ("planet", "planets", "hành tinh"),
    "book": ("book", "books", "sách", "quyển sách"),
    "mirror": ("mirror", "mirrors", "gương"),
    "bones": ("bones", "skeleton", "xương", "bộ xương"),
    "coins": ("gold coins", "coins", "coin", "đồng xu", "đồng vàng", "tiền vàng"),
}


def _norm_words(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(text or "").lower()).strip()


def _padded_norm(text: str) -> str:
    norm = _norm_words(text)
    return f" {norm} " if norm else " "


def _phrase_pos(norm_text: str, phrase: str):
    """Start index of a whole-word phrase in normalised text, or None.

    Phrases that normalise to fewer than two alphanumeric characters
    (a bare letter, e.g. Vietnamese "tổ" -> "t") are skipped: they
    would match any standalone letter in English text ("T-Rex").
    """
    ph = _norm_words(phrase)
    if len(ph.replace(" ", "")) < 2:
        return None
    padded = f" {norm_text} "
    idx = padded.find(f" {ph} ")
    return idx if idx >= 0 else None


def _text_names_canon(norm_text: str, canon: str) -> bool:
    """True when normalised text names the canon (whole-word, plural-tolerant)."""
    padded = f" {norm_text} "
    for ph in _KEY_OBJECT_PHRASES.get(canon, ()):
        if _phrase_pos(norm_text, ph) is not None:
            return True
    # Plural tolerance for single-word canons ("gears" names "gear").
    if " " not in canon:
        for suffix in ("s", "es"):
            if f" {canon}{suffix} " in padded:
                return True
    return False


def _canon_in_drawn_text(norm_text: str, canon: str) -> bool:
    """True when a drawn record's text names the canon (containment both ways).

    A focal query "stone tower" names canon "tower"; a focal query
    "clock" names the "clock tower" object the prose describes, because
    the clock is the tower's defining part — the same generous
    containment the pool's alias matching uses. A "city" focal draws
    the houses of the city, so it evidences canon "house" as well.
    """
    padded = f" {norm_text} "
    for ph in _KEY_OBJECT_PHRASES.get(canon, ()):
        phn = _norm_words(ph)
        if len(phn.replace(" ", "")) < 2:
            continue
        if f" {phn} " in padded:
            return True
        # The record text itself is a sub-phrase of the object phrase
        # ("clock" inside "clock tower", "sun" inside "sunset sun").
        if f" {norm_text} " in f" {phn} " and norm_text:
            return True
    if canon == "house" and " city " in padded:
        return True
    if " " not in canon:
        for suffix in ("s", "es"):
            if f" {canon}{suffix} " in padded:
                return True
    return False


def _bg_place_text(scene: dict) -> str:
    """bg_description place segments (foreground/midground/background),
    LIGHT / PALETTE excluded — they name light and colour, not objects."""
    segments = _split_bg_segments(str(scene.get("bg_description") or scene.get("background") or ""))
    return segments["fgmg"] + " " + segments["background"]


def _action_text(scene: dict) -> str:
    return " ".join(
        str(scene.get(k) or "") for k in ("action_description", "visual_action")
    )


# ---------------------------------------------------------------------------
# Inference-mirror slot walk (check (h) only).
#
# The mirror must count focal slots the way the real reconciler
# (world_composer.reconcile_recipe_with_description, over
# extract_bg_objects) fills them: stored focal props first, then
# bg_description objects in WRITTEN chunk order, at most
# _FOCAL_TOTAL_CAP props in total (R6-A per-layer caps are NOT
# mirrored — see the cap-semantics note at _FOCAL_TOTAL_CAP).
# A chunk that names a key object AND a
# chunk that names no vocabulary object at all ("fern leaves",
# "footprints") each occupy exactly one slot — the reconciler's
# open-vocabulary raw fallback turns a short concrete chunk into a
# prop, so it crowds later key objects out of the cap just as a
# named object does. The previous mirror scanned only key-object
# phrases over the whole description, so it never saw those raw
# occupants and wrongly counted a 5th/6th object (F4 S10 "city")
# as inside the cap.
#
# What is mirrored, and what deliberately is not: chunk segmentation
# and order, the raw-fallback shape (<= 3 cleaned words, no chunk
# verb / effect / non-focal word, last two words), and first-
# appearance dedup follow extract_bg_objects. Canon detection
# itself still scans the whole place text (the old mirror's
# generous rule): the reconciler's preposition-cut loss and its
# context-gate / arch-horizon coverage are NOT replicated here —
# a gated or cut object still counts as a slot occupant in the
# mirror, which can only under-flag, never invent a missing
# object on gating grounds. The word lists below are copies of
# the reconciler's own tables (world_composer._LEADING_ADJECTIVES /
# _CHUNK_VERBS / _EFFECT_WORDS, context_gate.NON_FOCAL_WORDS); if
# those tables change, this mirror must be re-checked — the R5-C
# pins cross-check F4 S10 against the real extract output.
# ---------------------------------------------------------------------------

_MIRROR_LEADING_ADJECTIVES = (
    "a", "an", "the", "some", "several", "two", "three", "four", "five",
    "many", "scattered", "old", "broken", "giant", "huge", "massive",
    "dark", "iron", "golden", "glowing", "fiery", "ancient",
    "weathered", "towering", "shimmering", "rough", "jagged", "tall",
    "small", "big", "empty", "abandoned", "rusty", "dusty", "mossy",
    "porous", "flickering", "burning", "churning", "swirling",
    "overflowing", "rotting", "cracked", "torn", "charred",
)
_MIRROR_CHUNK_VERBS = frozenset({
    "stands", "lies", "hangs", "floats", "covers", "fills", "rises",
    "falls", "glows", "burns", "sways", "drifts", "shines", "sits",
    "rests", "leans", "blocks", "flows", "flow", "pours", "erupts",
})
_MIRROR_EFFECT_WORDS = frozenset({
    "spreading", "rising", "falling", "swirling", "pulsing",
    "shimmering", "rippling", "waves", "wave", "ring", "rings",
    "glow", "glowing", "light", "lights", "shadow", "shadows",
    "mist", "fog", "dust", "smoke", "flare", "flares", "spark",
    "sparks", "ripple", "ripples", "beam", "beams", "ray", "rays",
    "haze", "steam", "bubbles", "bubble", "embers", "ash",
    "sunlight", "sunbeam", "sunbeams", "moonlight", "starlight",
})
_MIRROR_NON_FOCAL_WORDS = frozenset({
    "beach", "shore", "sea", "ocean", "waves", "wave", "water", "sky",
    "ground", "floor", "wall", "ceiling", "sand", "grass", "snow",
    "fog", "mist", "smoke", "light", "darkness", "shadow", "wind",
    "cliff", "cliffs", "hill", "hills", "valley", "island", "city",
    "street", "room", "hall", "corridor", "road", "path", "horizon",
    "atmosphere", "mood", "palette", "colour", "color", "background",
    "foreground", "midground", "knight", "knights", "soldier", "people",
    "person", "man", "woman", "child", "warrior", "pirate", "captain",
    "villager", "crowd", "army", "rain", "storm", "fire", "flame",
    "seabed", "seafloor", "bubble", "bubbles",
})
def _bg_chunk_segments(bg: str) -> list[tuple[str, str]]:
    """Layer segments in written order, as extract_bg_objects splits them.

    LIGHT: / PALETTE: tails are cut (they name no objects); text
    before the first layer marker is midground; without markers the
    whole description is one midground segment.
    """
    text = str(bg or "")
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
    return segments


def _clean_bg_chunk_mirror(chunk: str) -> str:
    """Mirror of world_composer._clean_bg_chunk for the raw fallback.

    Strips parentheticals and leading adjectives, then cuts at the
    first preposition — except "of", which cuts only when the head
    before it already names a key object (the reconciler's rule,
    with this module's phrase table standing in for its vocabulary),
    and "full of", which never cuts.
    """
    c = str(chunk or "").strip().strip(".").lower()
    c = re.sub(r"\(.*?\)", "", c).strip()
    changed = True
    while changed:
        changed = False
        for adj in _MIRROR_LEADING_ADJECTIVES:
            if c.startswith(adj + " "):
                c = c[len(adj) + 1:].strip()
                changed = True
                break
    for m in re.finditer(r"\s+(on|in|under|behind|near|beside|above|below|against|around|across|through|within|of)\s+", c):
        if m.group(1) == "of":
            head = c[:m.start()].strip()
            if "full" in head.split():
                continue
            head_norm = _norm_words(head)
            if not any(
                _phrase_pos(head_norm, ph) is not None
                for phrases in _KEY_OBJECT_PHRASES.values()
                for ph in phrases
            ):
                continue
        c = c[:m.start()].strip()
        break
    return c


def _chunk_names_key_canon(raw_sub: str, cleaned: str) -> bool:
    """True when a bg chunk names any key-object phrase (raw or cleaned text)."""
    for phrases in _KEY_OBJECT_PHRASES.values():
        for ph in phrases:
            if _has_kw(raw_sub, (ph,)) or _has_kw(cleaned, (ph,)):
                return True
    tokens = re.findall(r"[a-z]+", str(raw_sub or "").lower())
    for phrases in _KEY_OBJECT_PHRASES.values():
        for ph in phrases:
            phn = _norm_words(ph)
            if " " not in phn and any(
                tok == phn or tok == phn + "s" or tok == phn + "es" for tok in tokens
            ):
                return True
    return False


def _ordered_bg_canons(place_norm: str) -> list[str]:
    """Key-object canons in first-appearance order over the place text.

    The pre-existing span rule: overlapping spans name one object
    (the earliest, longest phrase wins) and a herd/flock subsumes
    its member species in the same shot.
    """
    spans: list[tuple[int, int, str]] = []
    for canon in _KEY_OBJECT_PHRASES:
        best = None
        for ph in _KEY_OBJECT_PHRASES[canon]:
            pos = _phrase_pos(place_norm, ph)
            if pos is not None:
                end = pos + len(_norm_words(ph)) + 1
                if best is None or (pos, -end) < (best[0], -best[1]):
                    best = (pos, end)
        if best is not None:
            spans.append((best[0], best[1], canon))
    spans.sort(key=lambda s: (s[0], -(s[1] - s[0])))
    kept: list[tuple[int, int, str]] = []
    for start, end, canon in spans:
        if any(start < kept_end and kept_start < end for kept_start, kept_end, _c in kept):
            continue
        kept.append((start, end, canon))
    ordered_canons = [canon for _s, _e, canon in kept]
    if "herd" in ordered_canons:
        ordered_canons = [c for c in ordered_canons if c != "dinosaur"]
    return ordered_canons


def _bg_slot_items(scene: dict) -> list[tuple[str, str]]:
    """Slot occupants of the render-time inference, in chunk order.

    Each item is ("canon", canon) or ("raw", query). Canon items
    follow the global first-appearance order, keyed to the chunk
    that first names them; raw items are the reconciler's
    open-vocabulary fallback chunks, in chunk order. Both kinds
    are deduped by first appearance, exactly as extract_bg_objects
    dedups by canonical / raw key across the whole description.
    """
    bg = str(scene.get("bg_description") or scene.get("background") or "")
    chunks: list[tuple[str, str]] = []
    for _layer, body in _bg_chunk_segments(bg):
        for chunk in re.split(r"[,;]", body):
            for sub in re.split(r"\s+and\s+", chunk, flags=re.IGNORECASE):
                cleaned = _clean_bg_chunk_mirror(sub)
                if cleaned:
                    chunks.append((sub, cleaned))
    ordered = _ordered_bg_canons(_norm_words(_bg_place_text(scene)))

    def _canon_chunk_index(canon: str) -> int:
        for idx, (raw_sub, cleaned) in enumerate(chunks):
            if _chunk_names_key_canon_for(raw_sub, cleaned, canon):
                return idx
        return len(chunks) + 1

    merged: list[tuple[int, str, str]] = []
    for canon in ordered:
        merged.append((_canon_chunk_index(canon), "canon", canon))
    seen_raw: set[str] = set()
    for idx, (raw_sub, cleaned) in enumerate(chunks):
        if _chunk_names_key_canon(raw_sub, cleaned):
            continue
        words = cleaned.split()
        if len(words) > 3:
            continue
        if any(w in _MIRROR_CHUNK_VERBS for w in words):
            continue
        if any(w in _MIRROR_EFFECT_WORDS or w.rstrip("s") in _MIRROR_EFFECT_WORDS for w in words):
            continue
        if any(w in _MIRROR_NON_FOCAL_WORDS or w.rstrip("s") in _MIRROR_NON_FOCAL_WORDS for w in words):
            continue
        raw = " ".join(words[-2:]) if len(words) >= 2 else words[0]
        if not raw:
            continue
        if any(w in _MIRROR_NON_FOCAL_WORDS or w.rstrip("s") in _MIRROR_NON_FOCAL_WORDS for w in raw.split()):
            continue
        if raw in seen_raw:
            continue
        seen_raw.add(raw)
        merged.append((idx, "raw", raw))
    # Stable sort by chunk index only: canon items keep their global
    # first-appearance order, raw items their chunk order; a chunk
    # never yields both kinds, so no tie needs breaking.
    merged.sort(key=lambda item: item[0])
    return [(kind, value) for _idx, kind, value in merged]


def _chunk_names_key_canon_for(raw_sub: str, cleaned: str, canon: str) -> bool:
    """True when a bg chunk names one specific key-object canon."""
    for ph in _KEY_OBJECT_PHRASES.get(canon, ()):
        if _has_kw(raw_sub, (ph,)) or _has_kw(cleaned, (ph,)):
            return True
    tokens = re.findall(r"[a-z]+", str(raw_sub or "").lower())
    for ph in _KEY_OBJECT_PHRASES.get(canon, ()):
        phn = _norm_words(ph)
        if " " not in phn and any(
            tok == phn or tok == phn + "s" or tok == phn + "es" for tok in tokens
        ):
            return True
    return False


def _check_key_object_missing(scene: dict) -> list[dict]:
    segments = _split_bg_segments(str(scene.get("bg_description") or scene.get("background") or ""))
    fgmg_raw = segments["fgmg"]
    action_raw = _action_text(scene)

    # Candidates: canons named in foreground/midground or in the
    # choreography fields. Each candidate remembers the phrase as
    # written, so the message names the object the script named.
    candidates: dict[str, str] = {}
    for canon, phrases in _KEY_OBJECT_PHRASES.items():
        matched = None
        for ph in sorted(phrases, key=len, reverse=True):
            if _has_kw(fgmg_raw, (ph,)) or _has_kw(action_raw, (ph,)):
                matched = ph
                break
        if matched:
            candidates[canon] = matched
    if not candidates:
        return []
    # One name for one object: "clock" inside "clock tower" is the
    # same object as "tower" — keep the longer phrase's canon only.
    for canon in list(candidates):
        for other in list(candidates):
            if other == canon:
                continue
            if f" {candidates[canon]} " in f" {candidates[other]} " and len(candidates[other]) > len(candidates[canon]):
                candidates.pop(canon, None)
                break

    # Drawn records: hero/subject, stored focal props, animated
    # assets, recipe arch modules, dedup-suppression records, and
    # shot_spec objects (the composer's resolve order draws them;
    # an object the shot_spec lists is drawn evidence even when
    # the prose/recipe never name it).
    intent = _intent(scene)
    drawn_texts: list[str] = []
    for value in (intent.get("hero_prop"), intent.get("subject")):
        if value:
            drawn_texts.append(_norm_words(str(value)))
    recipe = scene.get("world_recipe")
    focal_props: list[dict] = []
    if isinstance(recipe, dict):
        focal_props = [fp for fp in (recipe.get("focal_props") or []) if isinstance(fp, dict)]
        for fp in focal_props:
            if fp.get("query"):
                drawn_texts.append(_norm_words(str(fp["query"])))
        for mod in (recipe.get("arch_modules") or []):
            drawn_texts.append(_norm_words(str(mod)))
    for asset in (scene.get("animated_assets") or []):
        if isinstance(asset, dict):
            for key in ("asset", "id"):
                if asset.get(key):
                    drawn_texts.append(_norm_words(str(asset[key])))
    spec = _shot_spec(scene)
    if spec is not None:
        for entry in (spec.get("objects") or []):
            if isinstance(entry, dict) and entry.get("asset"):
                drawn_texts.append(_norm_words(str(entry["asset"])))
    for drop in (scene.get("_dropped_assets") or []):
        if isinstance(drop, dict):
            reason = str(drop.get("reason") or "")
            keyword = str(drop.get("keyword") or "")
            # Only an intentional dedup suppression accounts for an
            # object: merge/cap records describe pool bookkeeping,
            # not a decision that the object is present.
            if reason.startswith("dedup:") and keyword:
                drawn_texts.append(_norm_words(keyword))

    # Render-time inference mirror: the reconciler fills at most
    # _FOCAL_TOTAL_CAP focal props from bg_description, in written chunk
    # order; stored focal props occupy those slots first. A chunk
    # naming no vocabulary object still occupies a slot when the
    # reconciler's raw fallback turns it into a prop, so the walk
    # in _bg_slot_items counts canon and raw occupants alike and
    # only the canons among the first ``budget`` occupants count
    # as drawn here.
    budget = _FOCAL_TOTAL_CAP - len(focal_props)
    slot_items = _bg_slot_items(scene)
    inferred = {
        value for kind, value in slot_items[:budget] if kind == "canon"
    } if budget > 0 else set()
    walk_pos: dict[str, int] = {}
    for pos, (kind, value) in enumerate(slot_items, 1):
        if kind == "canon" and value not in walk_pos:
            walk_pos[value] = pos

    framing = _effective_framing(scene) or _SHOT_TYPE_FRAMING.get(
        str(scene.get("shot_type") or "").lower(), "medium"
    )
    macro = framing in ("macro", "closeup")
    # Absent / covered / cropped (SHOT_SPEC_DESIGN §3 step 5): this
    # check can only separate "absent" (no drawn record) from
    # "beyond the cap" and "action-only" from the records it sees.
    # A truly covered object (drawn, then occluded) or a cropped
    # object (drawn, then cut by the camera crop) needs the
    # composer's per-step draw records, which do not exist yet at
    # e5bbd7e. INSERTION POINT for round 6: when the composer
    # writes per-object records onto the scene (drawn / covered /
    # cropped, with the covering/cropping cause), read them HERE
    # first and emit key_object_covered / key_object_cropped
    # instead of key_object_missing for recorded objects — never
    # infer coverage or cropping from prose or from the slot walk.
    bg_place_norm = _norm_words(_bg_place_text(scene))
    missing: list[str] = []
    for canon, phrase in candidates.items():
        evidenced = any(_canon_in_drawn_text(t, canon) for t in drawn_texts)
        if not evidenced and canon in inferred:
            evidenced = True
        if evidenced:
            continue
        # Macro/closeup exemption: action-only entity in a face-filling
        # frame is out-of-frame context, not a missing drawing.
        if macro and not _has_kw(fgmg_raw, _KEY_OBJECT_PHRASES[canon]):
            continue
        if canon in walk_pos:
            mechanism = (
                f"beyond the focal cap (slot-walk position {walk_pos[canon]} "
                f"of {len(slot_items)}, {budget} free slot(s) after stored props; "
                f"total-cap drop recorded under the R6-A per-layer/total caps, not a final verdict)"
            )
        elif not _text_names_canon(bg_place_norm, canon):
            mechanism = "named only in action_description/visual_action (the bg inference never scans choreography)"
        else:
            mechanism = "named in bg_description but placed by no slot-walk occupant"
        missing.append(f"{phrase} ({mechanism})")
    if not missing:
        return []
    return [{
        "code": "key_object_missing",
        "severity": "warning",
        "message": (
            f"key_object_missing: bg_description/action_description names "
            f"{', '.join(missing)} but no drawn record evidences "
            f"{'it' if len(missing) == 1 else 'them'} (no matching focal prop, "
            f"hero, animated asset, recipe component or shot_spec object, "
            f"and no focal slot left in the render-time inference from bg_description)"
        ),
    }]


# ---------------------------------------------------------------------------
# (i) Stored recipe sky/horizon/floor family vs bg_description (R4-C).
#
# Complement to check (g): (g) judges enclosure vs openness. This
# check judges the recipe's remaining place fields only when (g)
# stayed silent, so the two never contradict each other on the same
# scene. Only direct contradictions count: a night sky over explicit
# daylight, a water horizon/floor over a bg with no water evidence,
# a space horizon over a bg with no space evidence. Storm/overcast
# and emergency skies carry no time-of-day claim and never convict.
# ---------------------------------------------------------------------------

_SKY_NIGHT = ("night", "starry")
_SKY_SUNSET = ("sunset", "dawn", "golden")
_SKY_DAY = ("sunny", "day", "clear", "bright")
_DAY_LIGHT = ("bright sunlight", "midday sun", "bright midday",
              "clear daylight", "daylight", "bright sky")
_NIGHT_LIGHT = ("pitch dark", "near black", "dark night", "pitch-dark",
                "black night", "pitch dark deep water")
_SUNSET_LIGHT = ("warm sunset", "sunset gold", "setting sun",
                 "sunset glow", "golden sunset")
_WATER_WORDS = ("ocean", "sea", "river", "lake", "water", "waves",
                "shore", "beach", "coast", "underwater")
_SPACE_WORDS = ("outer space", "planet", "orbit", "starfield", "deep space")


def _sky_family(sky: str):
    s = str(sky or "").strip().lower()
    if not s:
        return None
    if any(w in s for w in _SKY_NIGHT):
        return "night"
    if any(w in s for w in _SKY_SUNSET):
        return "sunset"
    if any(w in s for w in _SKY_DAY):
        return "day"
    return None


def _check_recipe_family(scene: dict) -> list[dict]:
    recipe = scene.get("world_recipe")
    if not isinstance(recipe, dict) or not recipe:
        return []
    segments = _split_bg_segments(str(scene.get("bg_description") or scene.get("background") or ""))
    light_text = segments["light"] + " " + segments["palette"]
    place_text = segments["fgmg"] + " " + segments["background"]
    conflicts: list[dict] = []

    sky = str(recipe.get("sky") or "").strip().lower()
    family = _sky_family(sky)
    if family == "night" and (_has_kw(light_text, _DAY_LIGHT) or _has_kw(light_text, _SUNSET_LIGHT)):
        conflicts.append({
            "code": "recipe_family_mismatch",
            "severity": "warning",
            "message": (
                f"recipe_family_mismatch: world_recipe sky={sky} draws a night sky "
                f"but bg_description LIGHT/PALETTE describes daylight/sunset"
            ),
        })
    elif family in ("day", "sunset") and _has_kw(light_text, _NIGHT_LIGHT):
        conflicts.append({
            "code": "recipe_family_mismatch",
            "severity": "warning",
            "message": (
                f"recipe_family_mismatch: world_recipe sky={sky} draws a {family} sky "
                f"but bg_description LIGHT/PALETTE describes pitch-dark night"
            ),
        })

    evidence = _place_evidence(str(scene.get("bg_description") or ""), "")
    strong = {p for p, s in evidence.items() if s == "strong"}
    horizon = str(recipe.get("horizon") or "").strip().lower()
    if horizon == "ocean_waves" and strong and not (strong & {"underwater", "coast"}) \
            and not _has_kw(place_text, _WATER_WORDS):
        conflicts.append({
            "code": "recipe_family_mismatch",
            "severity": "warning",
            "message": (
                f"recipe_family_mismatch: world_recipe horizon=ocean_waves draws water "
                f"but bg_description describes {', '.join(sorted(strong))} with no water evidence"
            ),
        })
    if horizon == "starfield_planet" and strong and "space" not in strong \
            and not _has_kw(place_text, _SPACE_WORDS):
        conflicts.append({
            "code": "recipe_family_mismatch",
            "severity": "warning",
            "message": (
                f"recipe_family_mismatch: world_recipe horizon=starfield_planet draws space "
                f"but bg_description describes {', '.join(sorted(strong))} with no space evidence"
            ),
        })
    floor_mat = str(recipe.get("floor_mat") or "").strip().lower()
    if floor_mat == "water_surface" and strong and not (strong & {"underwater", "coast"}) \
            and not _has_kw(place_text, _WATER_WORDS):
        conflicts.append({
            "code": "recipe_family_mismatch",
            "severity": "warning",
            "message": (
                f"recipe_family_mismatch: world_recipe floor_mat=water_surface draws water "
                f"but bg_description describes {', '.join(sorted(strong))} with no water evidence"
            ),
        })
    shell = str(recipe.get("shell") or "").strip().lower()
    if shell == "underwater" and _has_kw(place_text, _OPEN_AIR_STRONG) \
            and not _has_kw(place_text, _WATER_WORDS):
        conflicts.append({
            "code": "recipe_family_mismatch",
            "severity": "warning",
            "message": (
                f"recipe_family_mismatch: world_recipe shell=underwater draws a submerged place "
                f"but bg_description describes open sky with no water evidence"
            ),
        })
    return conflicts


# ---------------------------------------------------------------------------
# (j) Excess / repeat focal props across one episode (R4-C).
#
# A focal prop placed identically (same query, slot, scale) in shot
# after shot is template-recipe repetition, not per-shot staging —
# unless the shot's own prose names it. The threshold is three
# occurrences: a second identical placement is still a legitimate
# establishing/payoff reuse; from the third identical placement on,
# an unnamed focal is excess. Counting is episode-wide, not
# consecutive-only: the fixtures' template recipes return across
# intervening shots, and a consecutive-only rule with K=3 flags
# nothing on any of the five fixture episodes. The message says
# "across the episode", never "consecutive", because that is what
# was actually counted. Hero/subject focals are exempt (the hero
# legitimately recurs), as are atmosphere queries.
# ---------------------------------------------------------------------------

_EXCESS_MIN_OCCURRENCES = 3
_EXCESS_ATMOSPHERE = frozenset({"cloud", "fog", "mist", "smoke", "sky", "water",
                                "rain", "storm", "wind", "fire", "flame", "light"})
# Scene-carried episode context for check (j), mirroring the
# ``_focal_repetition`` pattern (world_composer / scene_architect):
# the episode-level attach runs once, each scene carries only its
# own entries, and a single-scene caller reads them without ever
# seeing the episode list or any global state. Entry shape:
# {query, slot, scale, occurrence, total}, JSON-serialisable.
_EXCESS_REPEAT_KEY = "_excess_repeat"


def _focal_repeat_key(focal: dict):
    query = _norm_words(str(focal.get("query") or ""))
    if not query:
        return None
    # Collapse spelling variants of the same object: any tower query
    # is a tower; any sunset-sun query is a sunset sun.
    words = query.split()
    if "tower" in words:
        canon = "tower"
    elif "sunset" in words or "setting" in words:
        canon = "sunset sun"
    else:
        canon = query
    slot = str(focal.get("slot") or "").strip().lower()
    try:
        scale = float(focal.get("scale"))
    except (TypeError, ValueError):
        scale = str(focal.get("scale") or "")
    return (canon, slot, scale)


def _focal_named_in_shot(scene: dict, canon: str) -> bool:
    text = _bg_place_text(scene) + " " + _action_text(scene)
    if canon in _KEY_OBJECT_PHRASES:
        return _text_names_canon(_norm_words(text), canon)
    return _has_kw(text, (canon, canon + "s", canon + "es"))


def _excess_repeat_occurrences(scenes) -> dict[tuple, list[int]]:
    """Identical focal placements across the episode, in order.

    ``{repeat key: [scene indices...]}`` over every scene's stored
    world_recipe focal props. Pure and read-only: callers that only
    hold one scene cannot build this, which is exactly why the
    scene-carried form exists.
    """
    occurrences: dict[tuple, list[int]] = {}
    if not isinstance(scenes, (list, tuple)):
        return occurrences
    for i, sc in enumerate(scenes):
        if not isinstance(sc, dict):
            continue
        recipe = sc.get("world_recipe")
        if not isinstance(recipe, dict):
            continue
        for fp in (recipe.get("focal_props") or []):
            if not isinstance(fp, dict):
                continue
            key = _focal_repeat_key(fp)
            if key is None:
                continue
            occurrences.setdefault(key, []).append(i)
    return occurrences


def _excess_repeat_kept_items(scene: dict, items: list[tuple]) -> list[tuple]:
    """The (key, total, position) items check (j) actually flags.

    The shared guard for both context routes: atmosphere queries,
    sub-threshold totals/positions, hero/subject focals and focals
    this shot's own prose names are never flagged. ``items`` must
    already be deduped by key for this scene.
    """
    intent = _intent(scene)
    hero_norm = _norm_words(
        str(intent.get("hero_prop") or "") + " " + str(intent.get("subject") or "")
    )
    kept: list[tuple] = []
    for key, total, position in items:
        canon = key[0]
        if canon in _EXCESS_ATMOSPHERE:
            continue
        if total < _EXCESS_MIN_OCCURRENCES or position < _EXCESS_MIN_OCCURRENCES:
            continue
        if canon in _KEY_OBJECT_PHRASES:
            if _canon_in_drawn_text(hero_norm, canon):
                continue
        elif _has_kw(hero_norm, (canon,)):
            continue
        if _focal_named_in_shot(scene, canon):
            continue
        kept.append((key, total, position))
    return kept


def _excess_repeat_conflict(items: list[tuple]) -> list[dict]:
    if not items:
        return []
    flagged = [
        f"'{key[0]}' (slot={key[1]}, scale={key[2]}) in {total} shots "
        f"across the episode (occurrence {position} of {total})"
        for key, total, position in items
    ]
    return [{
        "code": "excess_repeat",
        "severity": "warning",
        "message": (
            f"excess_repeat: focal props repeat identically with no shot naming them: "
            f"{'; '.join(flagged)}; this shot's bg_description/action_description "
            f"never names them"
        ),
    }]


def _check_excess_repeat(scenes: list, index: int) -> list[dict]:
    if not isinstance(scenes, list) or index < 0 or index >= len(scenes):
        return []
    scene = scenes[index]
    if not isinstance(scene, dict):
        return []
    recipe = scene.get("world_recipe")
    if not isinstance(recipe, dict):
        return []
    occurrences = _excess_repeat_occurrences(scenes)
    items: list[tuple] = []
    seen_keys: set[tuple] = set()
    for fp in (recipe.get("focal_props") or []):
        if not isinstance(fp, dict):
            continue
        key = _focal_repeat_key(fp)
        if key is None or key in seen_keys:
            continue
        seen_keys.add(key)
        occ = occurrences.get(key, [])
        position = occ.index(index) + 1 if index in occ else 0
        items.append((key, len(occ), position))
    return _excess_repeat_conflict(_excess_repeat_kept_items(scene, items))


def _resolve_scene_index(scene: dict, episode_scenes) -> Optional[int]:
    """Index of ``scene`` in ``episode_scenes``: identity, then id, then number."""
    if not isinstance(episode_scenes, (list, tuple)):
        return None
    for i, candidate in enumerate(episode_scenes):
        if candidate is scene:
            return i
    cur_id = scene.get("id") if isinstance(scene, dict) else None
    cur_num = scene.get("scene_number") if isinstance(scene, dict) else None
    for i, candidate in enumerate(episode_scenes):
        if not isinstance(candidate, dict):
            continue
        if cur_id is not None and candidate.get("id") == cur_id:
            return i
        if cur_num is not None and candidate.get("scene_number") == cur_num:
            return i
    return None


def excess_repeat_entries(scene: dict, episode_scenes) -> list[dict]:
    """Scene-carried (j) entries for one scene (the ``_excess_repeat`` form).

    Pure: reads the scene's stored recipe + the episode list, returns
    a JSON-serialisable list of {query, slot, scale, occurrence,
    total} for the focals of THIS scene that check (j) would flag
    at this scene's position. Empty when the scene has no flag
    candidate. Used by :func:`attach_excess_repeat_context` and by
    the pins; the render path never needs it directly, because
    the renderer passes the episode list explicitly and the
    carried form is the fallback for single-scene callers.
    """
    if not isinstance(scene, dict):
        return []
    recipe = scene.get("world_recipe")
    if not isinstance(recipe, dict):
        return []
    index = _resolve_scene_index(scene, episode_scenes)
    if index is None:
        return []
    occurrences = _excess_repeat_occurrences(episode_scenes)
    items: list[tuple] = []
    seen_keys: set[tuple] = set()
    by_key: dict[tuple, dict] = {}
    for fp in (recipe.get("focal_props") or []):
        if not isinstance(fp, dict):
            continue
        key = _focal_repeat_key(fp)
        if key is None or key in seen_keys:
            continue
        seen_keys.add(key)
        occ = occurrences.get(key, [])
        position = occ.index(index) + 1 if index in occ else 0
        items.append((key, len(occ), position))
        by_key[key] = fp
    kept = _excess_repeat_kept_items(scene, items)
    entries: list[dict] = []
    for key, total, position in kept:
        fp = by_key[key]
        try:
            scale = float(fp.get("scale"))
        except (TypeError, ValueError):
            scale = str(fp.get("scale") or "")
        entries.append({
            "query": str(fp.get("query") or ""),
            "slot": str(fp.get("slot") or ""),
            "scale": scale,
            "occurrence": position,
            "total": total,
        })
    return entries


def attach_excess_repeat_context(scenes: list[dict]) -> list[dict]:
    """Attach per-shot ``_excess_repeat`` context to every scene.

    The episode-level attach for check (j), mirroring
    scene_architect._attach_focal_repetition_context: each scene
    gets its own entries (or has a stale key removed when it has
    none), so a later single-scene flagging call can fire (j)
    without the episode list. Never raises: a failure here must
    not block the flagging that already ran.
    """
    if not isinstance(scenes, list):
        return scenes
    for sc in scenes:
        if not isinstance(sc, dict):
            continue
        try:
            entries = excess_repeat_entries(sc, scenes)
        except Exception:
            continue
        if entries:
            sc[_EXCESS_REPEAT_KEY] = entries
        else:
            sc.pop(_EXCESS_REPEAT_KEY, None)
    return scenes


def _carried_excess_repeat_entries(scene: dict) -> list[dict]:
    """Validated ``_excess_repeat`` entries carried on one scene."""
    carried = scene.get(_EXCESS_REPEAT_KEY) if isinstance(scene, dict) else None
    if not isinstance(carried, list) or not carried:
        return []
    entries: list[dict] = []
    for entry in carried:
        if not isinstance(entry, dict):
            continue
        query = str(entry.get("query") or "").strip()
        if not query:
            continue
        try:
            scale = float(entry.get("scale"))
        except (TypeError, ValueError):
            scale = str(entry.get("scale") or "")
        try:
            occurrence = int(entry.get("occurrence") or 0)
            total = int(entry.get("total") or 0)
        except (TypeError, ValueError):
            continue
        if occurrence < _EXCESS_MIN_OCCURRENCES or total < _EXCESS_MIN_OCCURRENCES:
            continue
        if occurrence > total:
            continue
        entries.append({
            "query": query,
            "slot": str(entry.get("slot") or ""),
            "scale": scale,
            "occurrence": occurrence,
            "total": total,
        })
    return entries


def _check_excess_repeat_carried(scene: dict, entries: list[dict]) -> list[dict]:
    """Check (j) from scene-carried entries alone (no episode list).

    An entry only fires when the focal it names is still present in
    this scene's stored recipe (same repeat key): a stale entry
    left over from an earlier recipe edit stays silent. The hero /
    named / atmosphere guards run again here, so a stale entry
    cannot flag a focal this shot now names or owns.
    """
    if not isinstance(scene, dict) or not entries:
        return []
    recipe = scene.get("world_recipe")
    if not isinstance(recipe, dict):
        return []
    present: set[tuple] = set()
    for fp in (recipe.get("focal_props") or []):
        if isinstance(fp, dict):
            key = _focal_repeat_key(fp)
            if key is not None:
                present.add(key)
    items: list[tuple] = []
    seen_keys: set[tuple] = set()
    for entry in entries:
        key = _focal_repeat_key(entry)
        if key is None or key in seen_keys or key not in present:
            continue
        seen_keys.add(key)
        items.append((key, entry["total"], entry["occurrence"]))
    return _excess_repeat_conflict(_excess_repeat_kept_items(scene, items))


# ---------------------------------------------------------------------------
# Public API.
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# (k) shot_spec consumption (R6 design, SHOT_SPEC_DESIGN.md §1/§1b/§2/§8).
#
# Purely defensive: ``shot_spec`` exists nowhere in the code at
# e5bbd7e, so every sub-check below returns [] when the scene carries
# no dict-valued ``shot_spec`` — all current fixtures and pins are
# unaffected by construction. When a spec IS present it is the sole
# drawing truth, so the contract consumes it directly instead of
# inferring the same facts from prose (narration/title are never
# evidence for anything here, as everywhere in this module).
#
# What is checked, and what deliberately is not:
#   * theme family — only when ``theme.family`` is a recognised
#     ``_THEME_PLACES`` theme differing from ``world_theme``.
#     Unknown families are never flagged (the vocabulary is the
#     design's, not this module's to extend).
#   * structural — only for present ``objects[]`` entries: empty
#     ``asset``, or ``layer`` outside the §1 three-value enum.
#     Other enums (camera/physics/fx/character verbs) are NOT
#     validated: their vocabularies are not listed in the design,
#     so inventing them here would FP on legal R6 values. A missing
#     ``objects`` key is tolerated (partial specs; completeness is
#     the server validator's job per §2).
#   * richness floor (§1b) — on ``objects[]`` ONLY: foreground and
#     midground >= 3 objects each, background >= 1 object with a
#     depth, ``theme.light`` and ``theme.palette`` non-empty. The
#     floor counts DECLARED objects in the spec, not placed ones:
#     placement under today's caps may still drop them
#     (R6-A per-layer caps: FG/MG/BG/sky <= 4, total <= 10;
#     per-layer drops are not mirrored by check (h)'s flat
#     total-cap walk — see _FOCAL_TOTAL_CAP).
#     Those drops surface in the (h) / reconciler records, never
#     by silently lowering this floor or by counting recipe
#     objects as floor objects. The floor is deliberately NOT applied to prose: measured on the
#     50 round-3 fixture shots, a FG>=3/MG>=3 prose-chunk floor
#     passes 0/50 shots including all 8 MATCH shots (e.g. F1 S1
#     FG=2, F3 S2 FG=0/MG=0 — macro/establishing shots are
#     legitimately thin in prose), so it would manufacture FPs.
#     The prose layer-counting primitive for any future revisit is
#     ``_bg_chunk_segments``. Richness validation at ingest (server,
#     R5-E/R6) owns the LLM-output floor; this check guards only
#     the machine-readable form.
#   * layer consistency (§1b) — a spec object whose asset IS named
#     in ``bg_description`` prose, but in no segment of the layer
#     the spec assigns it to. Assets absent from prose are silent
#     (thin prose is the richness/repair path, not a contradiction),
#     and library-prefixed asset ids that match no prose phrase
#     simply do not cross-check (their canonical mapping is the
#     registry's job). Matching is phrase containment on normalised
#     text, never keyword inference.
#   * primary (§8) — exactly one object must carry ``primary: true``,
#     and it must carry a ``slot`` and a positive numeric ``scale``
#     (without placement it cannot be placed most prominent). Scale
#     COMPARISONS across objects are deliberately not made: the
#     design lists ``scale``/``depth`` without defining their
#     semantics, so a supporting object with a larger raw scale
#     (e.g. foreground perspective) is not evidence of lopsidedness.
#
# NOT checkable from this module's records (insertion points for R6):
#   * consumption audit (§1b-b) — whether every described object
#     was placed, and a named reason for every dropped one. Needs
#     the composer's per-object placement records (placed / dropped
#     + reason), which do not exist yet. Today the closest audit is
#     check (h)'s mechanism text (beyond-cap / action-only /
#     no-occupant) plus the reconciler's own string reasons
#     (``bg_object_cap:`` / ``bg_object_gated:`` / ``bg_object_covered:``)
#     that compile already appends to review_reasons. R6 should
#     formalise those strings into structured per-object records
#     and read them HERE first, in a new check, before (h).
#   * primary prominence IN THE FRAME (§8a, §10 scale) — whether
#     the primary is the largest/most visible object as rendered,
#     and whether a supporting object covers/overwhelms it (golden
#     must-not #4: the eastward streak smaller than decoration).
#     Needs per-object visible-area records from the composer
#     (bbox + occlusion fraction after layout and crop).
#     INSERTION POINT: in this section, compare the primary's
#     visible fraction against each supporting object's; flag
#     ``primary_overwhelmed`` when a supporter is more visible,
#     ``primary_occluded`` when the primary's visible fraction is
#     ~0. Never infer coverage or cropping from prose or from
#     the slot walk. Depth separation (§10: scale-by-depth,
#     occlusion, detail falloff) is verified from the SAME
#     records — depth VALUE semantics are undefined in the
#     design, so no depth check is made from spec numbers here.
#   * motion readable from the frame (§10, golden must-not #2: a
#     calm street while the shot needs sideways streaks). Needs
#     the composer's applied-motion record (camera movement
#     applied, motion-blur/streak FX applied, streak objects
#     placed). The spec's camera/fx enums are unlisted target
#     vocabulary (§9 warning), so their presence cannot be
#     validated here. INSERTION POINT: when the composer writes
#     the applied-motion record, read it HERE and flag
#     ``shot_motion_missing`` when a fly/whip-pan beat has no
#     motion evidence in the frame.
#   * unrelated overlay pasted over the main idea (golden
#     must-not #3: the globe GFX over the flight path). NOT
#     checkable here at all today: no scene field carries GFX /
#     overlay records at e5bbd7e (no gfx-ish key exists in the
#     code or the fixtures), and a general "stored asset unnamed
#     in prose" check was measured and REJECTED — it flags 8/8
#     MATCH fixture shots, because theme ambient assets (sea
#     bubbles, lava sparks, coffee steam, bird flocks) are
#     legitimately unnamed in prose. INSERTION POINT: the R6
#     composer must record every pasted overlay with its source
#     (spec object / prose chunk / template default); a new
#     check HERE then flags overlays whose source is neither the
#     spec nor the prose and which occlude the primary's flight
#     path. The context gate at compile time remains the live
#     defence for the stray globe until then.
#   * the one-sentence check (§8b) is a human inspector's job and
#     needs no new record field from this module: the primary is
#     already recorded on the scene itself as
#     ``shot_spec.objects[].primary`` in episode.json, and the
#     covered-object records above are the composer's to write.
#     The inspector writes the sentence from the frame FIRST, then
#     grades it against episode.json — the contract must never
#     leak the intended sentence into the frame path.
# ---------------------------------------------------------------------------

_SPEC_LAYERS = frozenset({"foreground", "midground", "background"})
_SPEC_RICHNESS_FLOOR = {"foreground": 3, "midground": 3}


def _spec_entries(spec: dict) -> list[dict] | None:
    """The ``objects[]`` entries of a shot_spec, or None if absent.

    A non-list ``objects`` value is a structural problem, reported by
    the caller as ``shot_spec_invalid``; an absent key means a
    partial spec and is tolerated (returns None).
    """
    objects = spec.get("objects")
    if objects is None:
        return None
    if not isinstance(objects, list):
        return objects  # sentinel: caller reports it, never iterates
    return [e for e in objects if isinstance(e, dict)]


def _spec_layer_prose(scene: dict) -> dict[str, str]:
    """Normalised ``bg_description`` text per layer, for §1b cross-counts."""
    per_layer: dict[str, list[str]] = {}
    bg = str(scene.get("bg_description") or scene.get("background") or "")
    for layer, body in _bg_chunk_segments(bg):
        per_layer.setdefault(layer, []).append(body)
    return {layer: _norm_words(" ".join(bodies)) for layer, bodies in per_layer.items()}


def _spec_asset_named(asset_norm: str, layer_norm: str) -> bool:
    """Whether normalised prose text names a normalised spec asset.

    Phrase containment, with plural tolerance for single-token
    assets. Multi-token assets match only as a phrase: a library
    id such as ``kenney_clock_tower`` matches nothing in prose and
    is simply not cross-checked.
    """
    if not asset_norm or not layer_norm:
        return False
    if _phrase_pos(layer_norm, asset_norm) is not None:
        return True
    if " " not in asset_norm:
        tokens = layer_norm.split()
        return any(tok == asset_norm or tok == asset_norm + "s" or tok == asset_norm + "es" for tok in tokens)
    return False


def _check_shot_spec(scene: dict) -> list[dict]:
    spec = _shot_spec(scene)
    if spec is None:
        return []
    conflicts: list[dict] = []

    # Theme family (§2): only recognised families can contradict.
    theme = spec.get("theme")
    family = ""
    if isinstance(theme, dict):
        family = str(theme.get("family") or "").strip().lower()
    if family and family in _THEME_PLACES:
        world_theme = str(scene.get("world_theme") or "").strip().lower()
        if world_theme and family != world_theme:
            conflicts.append({
                "code": "shot_spec_theme",
                "severity": "warning",
                "message": (
                    f"shot_spec_theme: shot_spec.theme.family={family} "
                    f"but world_theme={world_theme}; the spec family wins, "
                    f"world_theme is stale"
                ),
            })

    entries = _spec_entries(spec)
    if entries is None:
        return conflicts
    if not isinstance(entries, list):
        conflicts.append({
            "code": "shot_spec_invalid",
            "severity": "warning",
            "message": "shot_spec_invalid: shot_spec.objects is not a list",
        })
        return conflicts

    # Structural (§2): asset present, layer in the §1 enum.
    placed: list[dict] = []
    for entry in entries:
        asset = str(entry.get("asset") or "").strip()
        layer = str(entry.get("layer") or "").strip().lower()
        problems = []
        if not asset:
            problems.append("asset is empty")
        if layer and layer not in _SPEC_LAYERS:
            problems.append(f"layer={layer} is outside foreground/midground/background")
        elif not layer:
            problems.append("layer is empty")
        if problems:
            conflicts.append({
                "code": "shot_spec_invalid",
                "severity": "warning",
                "message": (
                    f"shot_spec_invalid: shot_spec object {asset or entry!r} "
                    f"has {'; '.join(problems)}"
                ),
            })
        elif asset:
            placed.append({"asset": asset, "layer": layer, "entry": entry})

    # Richness floor (§1b) on objects[] + theme light/palette.
    # R6-D (R5-C correction, locked): the floor counts ONLY
    # concrete objects — an entry with a usable slot AND a
    # positive numeric scale. A bare asset name with no slot/scale
    # is not a placed object and never counts toward the floor.
    # Prose is NEVER counted (chunk counting scored 0/50 including
    # 8/8 MATCH shots) and the "asset not named in prose" check is
    # REJECTED (theme ambient assets are legitimately unnamed).
    # Silent when there is no shot_spec: _check_shot_spec returns
    # [] before this point when spec is None.
    counts = {layer: 0 for layer in _SPEC_LAYERS}
    bg_has_depth = False
    for item in placed:
        entry = item["entry"]
        slot = entry.get("slot")
        slot_ok = False
        if isinstance(slot, dict):
            slot_ok = all(isinstance(slot.get(k), (int, float)) and not isinstance(slot.get(k), bool) for k in ("x", "y"))
        elif isinstance(slot, str):
            slot_ok = bool(slot.strip())
        scale = entry.get("scale")
        scale_ok = isinstance(scale, (int, float)) and not isinstance(scale, bool) and scale > 0
        if slot_ok and scale_ok:
            counts[item["layer"]] += 1
        if item["layer"] == "background":
            depth = entry.get("depth")
            if isinstance(depth, (int, float)) and not isinstance(depth, bool):
                bg_has_depth = True
    richness_problems: list[str] = []
    for layer, floor in _SPEC_RICHNESS_FLOOR.items():
        if counts[layer] < floor:
            richness_problems.append(
                f"{layer} has {counts[layer]} object(s), floor is {floor}"
            )
    if counts["background"] < 1:
        richness_problems.append("background has no object")
    elif not bg_has_depth:
        richness_problems.append("background object(s) have no depth")
    if not isinstance(theme, dict):
        richness_problems.append("theme is missing (light/palette/family unknown)")
    else:
        for field in ("light", "palette"):
            value = theme.get(field)
            empty = value is None or (isinstance(value, (str, list, dict)) and not value)
            if empty:
                richness_problems.append(f"theme.{field} is empty")
    # Round-7 exemption: the floor grades the machine-readable form at
    # ingest (authored specs). A render-derived spec is prose-chunk-derived
    # by construction — the same measurement that barred a prose floor
    # (0/50 round-3 fixtures pass, incl. MATCH shots) applies to it, so
    # grading it manufactures a needs_review flag on every legacy scene
    # (alg_A consistent-scene doctrine: a hero named in the script is
    # intentional). Derived-spec thinness is a derivation-coverage
    # question, not a contract conflict; structural/primary/consistency
    # checks above still apply to derived specs.
    if richness_problems and scene.get("_shot_spec_source") != "render_derived":
        conflicts.append({
            "code": "shot_spec_richness",
            "severity": "warning",
            "message": (
                "shot_spec_richness: shot_spec is below the richness floor "
                f"({'; '.join(richness_problems)})"
            ),
        })

    # Layer consistency (§1b): spec layer vs the layer prose names it in.
    layer_prose = _spec_layer_prose(scene)
    if any(layer_prose.values()):
        for item in placed:
            asset_norm = _norm_words(item["asset"])
            named_layers = [
                layer for layer, text in layer_prose.items()
                if _spec_asset_named(asset_norm, text)
            ]
            if named_layers and item["layer"] not in named_layers:
                conflicts.append({
                    "code": "shot_spec_consistency",
                    "severity": "warning",
                    "message": (
                        f"shot_spec_consistency: shot_spec places {item['asset']} "
                        f"in {item['layer']} but bg_description names it in "
                        f"{'/'.join(named_layers)}"
                    ),
                })

    # Primary (§8): exactly one, with placement.
    primaries = [item for item in placed if item["entry"].get("primary") is True]
    if not primaries:
        conflicts.append({
            "code": "shot_spec_primary",
            "severity": "warning",
            "message": (
                "shot_spec_primary: no shot_spec object carries primary=true; "
                "the shot's main idea is not encoded"
            ),
        })
    elif len(primaries) > 1:
        names = ", ".join(item["asset"] for item in primaries)
        conflicts.append({
            "code": "shot_spec_primary",
            "severity": "warning",
            "message": (
                f"shot_spec_primary: {len(primaries)} objects carry primary=true "
                f"({names}); the main idea must be exactly one object"
            ),
        })
    else:
        entry = primaries[0]["entry"]
        missing = []
        if not str(entry.get("slot") or "").strip():
            missing.append("slot")
        scale = entry.get("scale")
        if not (isinstance(scale, (int, float)) and not isinstance(scale, bool) and scale > 0):
            missing.append("scale")
        if missing:
            conflicts.append({
                "code": "shot_spec_primary",
                "severity": "warning",
                "message": (
                    f"shot_spec_primary: primary object {primaries[0]['asset']} "
                    f"has no usable {'/'.join(missing)}; it cannot be placed "
                    f"largest/most prominent"
                ),
            })
    return conflicts


# ---------------------------------------------------------------------------
# (l) LIGHT / PALETTE presence in a labelled description (§1b floor,
# §10 cinematic scale: light).
#
# A description written in the 5-layer labelled format that leaves
# LIGHT or PALETTE empty has no readable light: no source, no
# shadow direction, nothing to lead the eye to the main idea. Only
# the presence of the segments is checked here — whether the light
# described is CONSISTENT (source + shadow direction + bright/dark
# zones matching LIGHT, and the light actually applied in the
# frame) needs the composer's applied-atmosphere record, which
# does not exist yet. INSERTION POINT (R6): read the composer's
# per-shot atmosphere record (light source, shadow direction,
# applied palette) HERE and flag light_applied_mismatch when it
# contradicts the LIGHT segment or the spec theme; never infer
# applied light from prose. Only descriptions naming all three
# spatial layers are judged: a terse one-label description never
# claimed the 5-layer format, and unlabelled prose predates the
# floor — flagging either would punish brevity/old scenes for a
# new-pipeline requirement. Measured:
# all 50 round-3 fixture descriptions carry both segments, so
# this check fires on 0 fixture shots.
#
# This check never certifies anything: like every check in this
# module it can only flag a missing piece. A shot with all
# segments present is NOT "cinematic" — §10 is proven only by
# render + eye check (one-sentence §8 + 4-point bar), never by
# a count of objects or checks. No check here emits a pass.
# ---------------------------------------------------------------------------

def _check_light_palette_present(scene: dict) -> list[dict]:
    bg = str(scene.get("bg_description") or scene.get("background") or "")
    if not bg.strip():
        return []
    # Only a description that names all three spatial layers is
    # judged: a terse one-label description (e.g. a single
    # FOREGROUND line in a mechanism test) never claimed the
    # 5-layer format, and flagging it would punish brevity, not
    # missing light. Unlabelled prose is silent for the same
    # reason (that format predates the floor).
    labels = {m.group(1).lower() for m in _BG_SEGMENT_RE.finditer(bg)}
    if not {"foreground", "midground", "background"} <= labels:
        return []
    segments = _split_bg_segments(bg)
    missing = [name for name in ("light", "palette") if not segments[name].strip()]
    if not missing:
        return []
    return [{
        "code": "bg_light_palette",
        "severity": "warning",
        "message": (
            f"bg_light_palette: bg_description names all three spatial layers "
            f"but the {' and '.join(missing).upper()} segment(s) "
            f"{'is' if len(missing) == 1 else 'are'} empty; the shot has no "
            f"readable light/palette to lead the eye to the main idea"
        ),
    }]


# ---------------------------------------------------------------------------
# (m) Consume-all, (n) primary visibility, (o) carried focal_absent,
# (p) pending spec-fx — R6-D (SHOT_SPEC_DESIGN §1b/§5/§8, COMPOSER_PLAN §2.3/§5).
#
# All four checks read the composer's per-shot draw record, when the
# scene carries one. The record is the ONLY source that can separate
# placed / dropped / covered / cropped / absent (the §3 step-5
# distinction rounds 3-4 asked for); without it these checks are
# SILENT — an absent record is never itself a conflict, because
# every pre-composer scene legitimately has none. The record is
# written by the composer (stream B/C), never invented here.
#
# Record schema (scene["_composer_draw_record"], JSON-serialisable):
#   {"placed":   [{"asset": str, "layer": str, "slot": ..., "scale": float,
#                  "depth": float, "primary": bool, ...}],
#    "dropped":  [{"asset": str, "reason": str, ...}],
#    "covered":  [{"asset": str, "fraction": float, "covered_by": str, ...}],
#    "cropped":  [{"asset": str, "remaining": float, ...}],
#    "applied_fx": [str, ...],          # spec fx the composer applied
#    "absent":   [{"asset": str, ...}]}  # alternative absent shape; an
#                                       # entry with drawn=False in any
#                                       # list also counts as absent
# Asset identity is normalised with _norm_words (underscores/spaces
# equivalent), the same normalisation _check_key_object_missing uses.
#
# (m) consume-all: every object declared in shot_spec objects[] must
# appear in placed or dropped, exactly accounted (described =
# placed + dropped, counted per distinct asset). A dropped entry
# without a named asset or a reason is a conflict. Objects the
# composer placed that the spec never declared are NOT flagged:
# theme-ambient assets are legitimate (the R5-C rejected check).
# (n) primary visibility: the single primary object (spec flag,
# never inferred from narration) must be the largest declared
# object by scale (field-level, no record needed) and, when a
# record exists, must be placed and neither dropped, mostly
# covered (>= 0.50) nor mostly cropped (remaining < 0.50). A
# primary missing from every record list is flagged unrecorded.
# (o) focal_absent carried: record entries marked absent
# (drawn=False / status "absent" / listed under "absent") surface
# here as focal_absent conflicts, so the flag reaches episode.json
# through flag_scene_with_contract even when the solver's
# shared-list append (which needs a pre-existing review_reasons
# list) dropped it on a clean scene. This check reads records
# only; it never invents absence from prose.
# (p) pending spec-fx: a shot_spec fx[] value whose fragment does
# not exist yet (SHOT_SPEC_FX_IMPLEMENTATION statuses in
# script_gen: rig_only / compose_exists / pending) is flagged
# until the record's applied_fx claims it. The pending set is
# duplicated here in miniature because this module is stdlib-only
# and imports nothing from the sibling package — keep it in sync with
# script_gen.SHOT_SPEC_FX_IMPLEMENTATION.
# ---------------------------------------------------------------------------

_DRAW_RECORD_KEY = "_composer_draw_record"

# fx enums validated in script_gen.SHOT_SPEC_FX whose _fx_fragment
# implementation does not exist yet (R6-D golden fx). Keep in sync
# with script_gen.SHOT_SPEC_FX_IMPLEMENTATION.
_SHOT_SPEC_FX_PENDING = frozenset({
    "speed_lines", "impact_shake", "motion_blur_background",
})


def composer_draw_record(scene: dict):
    """The composer's per-shot draw record, or None when absent.

    Returns the record dict only when it is a dict carrying at
    least one of the known lists; anything else (missing key,
    non-dict, empty dict) is "no record" and every consumer below
    stays silent. Pure, no mutation.
    """
    if not isinstance(scene, dict):
        return None
    record = scene.get(_DRAW_RECORD_KEY)
    if not isinstance(record, dict):
        return None
    if not any(isinstance(record.get(k), list) for k in ("placed", "dropped", "covered", "cropped", "absent")):
        return None
    return record


def _record_entries(record: dict, key: str) -> list[dict]:
    entries = record.get(key)
    if not isinstance(entries, list):
        return []
    return [e for e in entries if isinstance(e, dict)]


def _record_asset_names(entries: list[dict]) -> set[str]:
    names: set[str] = set()
    for e in entries:
        asset = str(e.get("asset") or e.get("label") or e.get("query") or "").strip()
        if asset:
            names.add(_norm_words(asset))
    return names


def _check_shot_spec_consume_all(scene: dict) -> list[dict]:
    """(m) consume-all: described objects are placed or dropped, named."""
    spec = _shot_spec(scene)
    record = composer_draw_record(scene)
    if spec is None or record is None:
        return []
    entries = _spec_entries(spec)
    if not isinstance(entries, list) or not entries:
        # Non-list objects is check (k)'s shot_spec_invalid; the
        # sentinel must never be iterated here (int6: crash guard).
        return []
    described: dict[str, str] = {}
    for entry in entries:
        asset = str(entry.get("asset") or "").strip()
        if asset:
            described[_norm_words(asset)] = asset
    if not described:
        return []
    placed = _record_asset_names(_record_entries(record, "placed"))
    dropped_entries = _record_entries(record, "dropped")
    dropped: set[str] = set()
    conflicts: list[dict] = []
    for e in dropped_entries:
        asset = str(e.get("asset") or e.get("label") or e.get("query") or "").strip()
        reason = str(e.get("reason") or "").strip()
        if not asset:
            conflicts.append({
                "code": "consume_all",
                "severity": "warning",
                "message": "consume_all: composer dropped an object without naming it (dropped entry has no asset)",
            })
            continue
        dropped.add(_norm_words(asset))
        if not reason:
            conflicts.append({
                "code": "consume_all",
                "severity": "warning",
                "message": f"consume_all: dropped object {asset} has no recorded reason",
            })
    for norm_name, asset in described.items():
        if norm_name not in placed and norm_name not in dropped:
            conflicts.append({
                "code": "consume_all",
                "severity": "warning",
                "message": (
                    f"consume_all: described object {asset} is neither placed "
                    f"nor dropped in the composer draw record "
                    f"({len(placed)} placed, {len(dropped)} dropped, "
                    f"{len(described)} described)"
                ),
            })
    return conflicts


def _check_shot_spec_primary_visibility(scene: dict) -> list[dict]:
    """(n) primary: largest by scale, and visible in the record."""
    spec = _shot_spec(scene)
    if spec is None:
        return []
    entries = _spec_entries(spec)
    if not isinstance(entries, list) or not entries:
        # Non-list objects is check (k)'s shot_spec_invalid; the
        # sentinel must never be iterated here (int6: crash guard).
        return []
    primaries = [e for e in entries if e.get("primary") is True]
    if len(primaries) != 1:
        # Exactly-one-primary is check (k)'s job; visibility of a
        # non-unique primary is undefined here.
        return []
    primary = primaries[0]
    conflicts: list[dict] = []
    p_asset = str(primary.get("asset") or "").strip()
    p_norm = _norm_words(p_asset)
    p_scale = primary.get("scale")
    if isinstance(p_scale, (int, float)) and not isinstance(p_scale, bool):
        for e in entries:
            if e is primary:
                continue
            s = e.get("scale")
            if isinstance(s, (int, float)) and not isinstance(s, bool) and s > p_scale:
                conflicts.append({
                    "code": "primary_not_largest",
                    "severity": "warning",
                    "message": (
                        f"primary_not_largest: primary object {p_asset} "
                        f"(scale {p_scale}) is smaller than "
                        f"{str(e.get('asset') or '')} (scale {s}); the main "
                        f"idea must be the largest object in the shot"
                    ),
                })
                break
    record = composer_draw_record(scene)
    if record is None or not p_norm:
        return conflicts
    placed = _record_entries(record, "placed")
    dropped = _record_entries(record, "dropped")
    covered = _record_entries(record, "covered")
    cropped = _record_entries(record, "cropped")

    def _names(es: list[dict]) -> set[str]:
        return _record_asset_names(es)

    if p_norm in _names(dropped):
        conflicts.append({
            "code": "primary_dropped",
            "severity": "warning",
            "message": f"primary_dropped: primary object {p_asset} was dropped by the composer",
        })
        return conflicts
    if p_norm not in _names(placed):
        conflicts.append({
            "code": "primary_unrecorded",
            "severity": "warning",
            "message": (
                f"primary_unrecorded: primary object {p_asset} appears in "
                f"neither the placed nor the dropped record; its "
                f"visibility cannot be verified"
            ),
        })
        return conflicts
    for e in covered:
        if _norm_words(str(e.get("asset") or e.get("label") or "")) == p_norm:
            frac = e.get("fraction")
            if isinstance(frac, (int, float)) and not isinstance(frac, bool) and frac >= 0.50:
                conflicts.append({
                    "code": "primary_covered",
                    "severity": "warning",
                    "message": (
                        f"primary_covered: primary object {p_asset} is "
                        f"{frac:.2f} covered by {str(e.get('covered_by') or 'another object')}; "
                        f"the main idea must stay visible"
                    ),
                })
            break
    for e in cropped:
        if _norm_words(str(e.get("asset") or e.get("label") or "")) == p_norm:
            rem = e.get("remaining")
            if isinstance(rem, (int, float)) and not isinstance(rem, bool) and rem < 0.50:
                conflicts.append({
                    "code": "primary_cropped",
                    "severity": "warning",
                    "message": (
                        f"primary_cropped: primary object {p_asset} has only "
                        f"{rem:.2f} remaining inside the camera crop; the "
                        f"main idea must stay in frame"
                    ),
                })
            break
    # REBUILD-A2: primary prominence measured ON THE FRAME. The
    # composer's placed entries carry drawn bboxes (design frame
    # 1080x1920) and a visible_share already net of actor cover;
    # the primary must have the LARGEST visible share of any drawn
    # placed object — scale-largest (above) is not enough, since a
    # large spec scale can still lose to occlusion/crop on the
    # frame. Silent when the record carries no measurable bboxes
    # (no record, or placed entries without bbox/visible_share):
    # this check never invents a measurement. A dedup-suppressed
    # primary (drawn=False, subject drawn by the hero) is skipped
    # here — its carrier, not the suppressed prop, carries the
    # frame prominence, and the carrier is itself a placed entry.
    _vis = []
    for e in placed:
        if e.get("drawn") is False:
            continue
        vs = e.get("visible_share")
        if not (isinstance(vs, (int, float)) and not isinstance(vs, bool)):
            bbox = e.get("bbox")
            if (isinstance(bbox, (list, tuple)) and len(bbox) == 4
                    and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in bbox)):
                try:
                    _area = max(0.0, bbox[2] - bbox[0]) * max(0.0, bbox[3] - bbox[1])
                    vs = _area / (1080.0 * 1920.0)
                except Exception:
                    vs = None
        if isinstance(vs, (int, float)) and not isinstance(vs, bool):
            _vis.append((str(e.get("asset") or e.get("label") or e.get("query") or ""), float(vs)))
    _p_vis = None
    for _name, _vs in _vis:
        if _norm_words(_name) == p_norm:
            _p_vis = _vs
            break
    if _p_vis is not None and _vis:
        _best_name, _best_vs = max(_vis, key=lambda t: t[1])
        if _norm_words(_best_name) != p_norm and _best_vs - _p_vis > 0.001:
            conflicts.append({
                "code": "primary_not_largest_on_frame",
                "severity": "warning",
                "message": (
                    f"primary_not_largest_on_frame: primary object {p_asset} "
                    f"has visible_share {_p_vis:.4f} on the rendered frame, "
                    f"smaller than {_best_name} ({_best_vs:.4f}); the main "
                    f"idea must be the most prominent object on the frame"
                ),
            })
    return conflicts


def _check_drawn_records_focal_absent(scene: dict) -> list[dict]:
    """(o) focal_absent carried on the composer's draw record."""
    record = composer_draw_record(scene)
    if record is None:
        return []
    conflicts: list[dict] = []
    seen: set[str] = set()
    candidates: list[dict] = []
    candidates.extend(_record_entries(record, "absent"))
    for key in ("placed", "dropped", "covered", "cropped"):
        for e in _record_entries(record, key):
            if e.get("drawn") is False or str(e.get("status") or "").strip().lower() == "absent":
                candidates.append(e)
    for e in candidates:
        asset = str(e.get("asset") or e.get("label") or e.get("query") or "").strip()
        if not asset:
            continue
        norm_name = _norm_words(asset)
        if norm_name in seen:
            continue
        seen.add(norm_name)
        conflicts.append({
            "code": "focal_absent",
            "severity": "warning",
            "message": f"focal_absent:{asset}",
        })
    return conflicts


def _check_shot_spec_fx_pending(scene: dict) -> list[dict]:
    """(p) spec fx whose fragment implementation does not exist yet."""
    spec = _shot_spec(scene)
    if spec is None:
        return []
    fx = spec.get("fx")
    if not isinstance(fx, list):
        return []
    pending = [str(f) for f in fx if str(f) in _SHOT_SPEC_FX_PENDING]
    if not pending:
        return []
    record = composer_draw_record(scene)
    applied: set[str] = set()
    if record is not None:
        applied_fx = record.get("applied_fx")
        if isinstance(applied_fx, list):
            applied = {str(f) for f in applied_fx}
    conflicts: list[dict] = []
    for token in pending:
        if token in applied:
            continue
        conflicts.append({
            "code": "shot_spec_fx_pending",
            "severity": "warning",
            "message": (
                f"shot_spec_fx_pending: spec fx {token} is a validated "
                f"enum but has no _fx_fragment implementation yet "
                f"(stream B/C); the effect is not drawn until the "
                f"composer records it as applied"
            ),
        })
    return conflicts


def crop_reason_for_drawn(label: str, visible_fraction, drawn: bool = True) -> Optional[str]:
    """The ONE drawn-record-gated crop reason for a focal (R6-D).

    Returns None when no crop claim may be made: the focal was
    never drawn (``drawn`` is False — the honest reason is
    ``focal_absent``, owned by check (o), never a crop claim) or
    at least half of it is visible (``visible_fraction >= 0.50`` —
    fully visible by the crop recorder's own threshold). Only a
    drawn focal with less than half visible may be reported as
    ``crop_excludes_focal:<label>``; the edge-only variant is the
    render recorder's job (mid-frame vs current-frame), not this
    helper's. Render emitters that bypass this helper are listed
    in the R6-D flag-emitter audit in the coordinator report
    (cartoon_engine.compute_crop_window keep section +
    render_unified_2d_frame recorder, svg_vector_engine solver
    notes): they must call this helper, or an equivalent
    drawn-record gate, before emitting a crop reason. Pure.
    """
    if not drawn:
        return None
    if label is None or not str(label).strip():
        return None
    try:
        frac = float(visible_fraction)
    except (TypeError, ValueError):
        return None
    if frac >= 0.50:
        return None
    return f"crop_excludes_focal:{label}"


def sanitize_crop_reasons(reasons, drawn_records) -> list[str]:
    """Drop overstated crop reasons using drawn records (R6-D).

    ``reasons`` is a list of review-reason strings;
    ``drawn_records`` maps normalised focal label -> (drawn, visible
    fraction), as the composer's draw record reports them. A
    ``crop_excludes_focal`` / ``crop_excludes_focal_edge`` reason
    for a focal that was never drawn is replaced by
    ``focal_absent:<label>``; one for a focal at least half visible
    is dropped outright (fully visible is not edge-cropped).
    Reasons for focals with no record, and every non-crop reason,
    pass through unchanged (fail-open: an unknown focal keeps its
    existing claim). Pure: returns a new list, never mutates.
    The render path must call this (or gate at emission) before
    persisting reasons — see crop_reason_for_drawn.
    """
    if not isinstance(reasons, list):
        return []
    records = drawn_records if isinstance(drawn_records, dict) else {}
    out: list[str] = []
    for reason in reasons:
        if not isinstance(reason, str):
            out.append(reason)
            continue
        label = None
        for prefix in ("crop_excludes_focal_edge:", "crop_excludes_focal:"):
            if reason.startswith(prefix):
                label = reason[len(prefix):].split(":")[0]
                break
        if label is None:
            out.append(reason)
            continue
        key = _norm_words(label)
        if key not in records:
            out.append(reason)
            continue
        drawn, frac = records[key][0], records[key][1]
        if not drawn:
            replacement = f"focal_absent:{label}"
            if replacement not in out:
                out.append(replacement)
            continue
        try:
            frac_f = float(frac)
        except (TypeError, ValueError):
            out.append(reason)
            continue
        if frac_f >= 0.50:
            continue
        out.append(reason)
    return out


def build_shot_contract(scene: dict, episode_scenes=None, scene_index=None) -> dict:
    """Resolve one scene into a single checked contract.

    Pure: never mutates ``scene``. ``theme`` is the render-time
    effective theme (the stored theme, or the severe-correction target
    when check (a) resolved it); ``corrected_theme`` is ``None`` when
    no correction applies. ``conflicts`` entries carry ``code``,
    ``severity`` (``severe`` | ``warning``) and ``message``; severe
    theme conflicts also carry ``corrected_theme``.

    ``episode_scenes`` / ``scene_index`` are optional episode context
    for the repeat check (j) only; without them the check runs from
    the scene-carried ``_excess_repeat`` context when the scene
    carries one (attached by :func:`attach_excess_repeat_context`),
    and is skipped entirely when neither is present — every other
    check runs exactly as before either way. An explicit episode
    list always wins over a carried (possibly stale) context.
    """
    if not isinstance(scene, dict):
        scene = {}
    theme = str(scene.get("world_theme") or "city_street").lower()
    intent = _intent(scene)
    shot_type = str(scene.get("shot_type") or "").lower()
    framing = _effective_framing(scene) or _SHOT_TYPE_FRAMING.get(shot_type, "medium")
    conflicts: list[dict] = []
    conflicts.extend(_check_theme_bg(scene, theme))
    recipe_bg_conflicts = _check_recipe_bg(scene)
    conflicts.extend(recipe_bg_conflicts)
    if not recipe_bg_conflicts:
        # Check (i) is the complement of (g): it only speaks when (g)
        # stayed silent, so the two never contradict each other.
        conflicts.extend(_check_recipe_family(scene))
    conflicts.extend(_check_anim_physics(scene))
    conflicts.extend(_check_framing(scene))
    conflicts.extend(_check_hidden_actor(scene))
    conflicts.extend(_check_hero_theme(scene, theme))
    conflicts.extend(_check_anim_script(scene))
    conflicts.extend(_check_key_object_missing(scene))
    conflicts.extend(_check_shot_spec(scene))
    conflicts.extend(_check_light_palette_present(scene))
    conflicts.extend(_check_shot_spec_consume_all(scene))
    conflicts.extend(_check_shot_spec_primary_visibility(scene))
    conflicts.extend(_check_drawn_records_focal_absent(scene))
    conflicts.extend(_check_shot_spec_fx_pending(scene))
    if episode_scenes is not None:
        idx = scene_index
        if idx is None:
            idx = _resolve_scene_index(scene, episode_scenes)
        if isinstance(idx, int):
            conflicts.extend(_check_excess_repeat(episode_scenes, idx))
    else:
        # Scene-carried fallback: the episode-level attach ran
        # earlier (storyboard choke point / attach helper) and this
        # scene carries its own repeat entries. Explicit context
        # above always wins over a stale carried list.
        carried = _carried_excess_repeat_entries(scene)
        if carried:
            conflicts.extend(_check_excess_repeat_carried(scene, carried))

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


def validate_shot_contract(scene: dict, episode_scenes=None, scene_index=None) -> tuple[dict, bool, list[str]]:
    """Validate one scene: ``(contract, needs_review, reasons)``.

    Pure: never mutates ``scene``. ``reasons`` are stable,
    grep-able strings of the form
    ``shot_contract:<code>:<severity>:<detail>``.
    ``episode_scenes`` / ``scene_index`` enable the repeat check (j).
    ``needs_review`` False here means ONLY "no conflict seen" —
    never "cinematic" (§10): depth, motion, light and scale are
    proven only by render + eye check, never by this function.
    """
    contract = build_shot_contract(scene, episode_scenes, scene_index)
    reasons = [
        f"shot_contract:{c['code']}:{c['severity']}:{c['message']}"
        for c in contract["conflicts"]
    ]
    return contract, bool(reasons), reasons


def _render_populated_scene(scene: dict) -> dict:
    """The scene with a render-derived shot_spec, copy-only.

    R7-A: the render path populates shot_spec from the data the
    scene already carries (world_composer.populate_render_spec),
    so contract checks (k)/(m)/(n)/(p) judge the spec the render
    actually draws from. The import is lazy, inside this function:
    this module is stdlib-only by design (no sibling imports, no
    cycles), and world_composer is already loaded by the time any
    render call reaches here. Any import/derivation failure falls
    back to the original scene — flagging must never crash a
    render. The returned copy is shallow (populate's contract), so
    a ``review_reasons`` list is shared with the caller; the
    caller itself is never given shot_spec keys by this helper.
    """
    try:
        from modules.world_composer import populate_render_spec
    except Exception:
        return scene
    try:
        populated = populate_render_spec(scene)
    except Exception:
        return scene
    return populated if isinstance(populated, dict) else scene


def _attach_composer_record(caller: dict, populated: dict, episode_scenes=None, built_at: str = "") -> None:
    """Attach the composer record to ``caller`` (both record keys).

    The record is built from the populated copy (the spec the render
    draws from) and written back onto the caller-owned scene dict —
    the ONLY way it survives ``renderer._pool_sanitized_scene``'s
    per-segment copy (which discards every new key on the pooled
    copy) into the post-render episode re-dump. Silent on any
    failure; an existing record is never replaced. ``built_at``
    names the choke point that built it (pre-pool vs per-frame),
    because the record is built BEFORE pooling here and pool drops
    are recorded separately (``_dropped_assets``).
    """
    try:
        if not isinstance(caller, dict):
            return
        if "_composer_draw_record" in caller or "_composer_record" in caller:
            return
        from modules.world_composer import build_composer_record
        record = build_composer_record(populated, episode_scenes)
        if isinstance(record, dict):
            if built_at:
                record["built_at"] = built_at
            caller["_composer_draw_record"] = record
            caller["_composer_record"] = record
    except Exception:
        return


def _flag_scene_with_contract_impl(scene: dict, episode_scenes=None, scene_index=None,
                                   attach_composer_record: bool = False) -> dict:
    """Shared flagging core; ``attach_composer_record`` is render-only.

    The storyboard choke point (:func:`flag_scenes_with_contract`)
    calls this with ``attach_composer_record=False`` and stays
    flag-only, exactly as before. The render path
    (:func:`flag_scene_with_contract`, called by the renderer on
    the caller-owned scene dict) calls it with ``True``, so the
    composer record survives pooling into episode.json.
    """
    if not isinstance(scene, dict):
        return scene
    populated = _render_populated_scene(scene)
    # ORDER MATTERS: validate FIRST, attach the record AFTER.
    # At 19a5117 checks (m)/(n)/(o) read the composer record, but
    # no producer emitted one, so they were silent in this flagger;
    # attaching the record before validation would newly flag
    # scenes the 19a5117 flagger leaves clean (alg_A "consistent"
    # pins). The record is evidence for the episode dump, not a
    # new flag input here — it becomes flag input only in
    # prepare_render_scene (per-frame), where it already was.
    _contract, needs, reasons = validate_shot_contract(populated, episode_scenes, scene_index)
    if attach_composer_record:
        _attach_composer_record(scene, populated, episode_scenes,
                                built_at="flag_scene_with_contract")
        try:
            if "_composer_draw_record" not in populated:
                _rec = scene.get("_composer_draw_record")
                if isinstance(_rec, dict):
                    populated["_composer_draw_record"] = _rec
                    populated["_composer_record"] = _rec
        except Exception:
            pass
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


def flag_scene_with_contract(scene: dict, episode_scenes=None, scene_index=None) -> dict:
    """Flag ``scene`` in place when its contract conflicts (render path).

    Mutates ``needs_review`` / ``review_reasons`` (appended and
    deduped, preserving pre-existing flags) AND attaches the
    composer record (``_composer_draw_record`` /
    ``_composer_record``, same object) built from the
    render-populated copy — the renderer calls this on the
    caller-owned scene dict, so the record is what reaches the
    post-render episode dump (the per-frame compositor's pooled
    copy discards new keys). Returns ``scene``.
    R7-A: conflicts are computed on the render-populated copy
    (shot_spec derived at render time), but ONLY the two flag keys
    (plus the record keys) are ever written back to the caller —
    the caller gains no shot_spec / _shot_spec_source key from
    flagging.
    ``episode_scenes`` / ``scene_index`` enable the repeat check (j)
    with an explicit episode list; without them (j) still fires
    when the scene carries ``_excess_repeat`` context attached by
    :func:`attach_excess_repeat_context` / :func:`flag_scenes_with_contract`,
    and stays silent when it carries neither.
    """
    return _flag_scene_with_contract_impl(scene, episode_scenes, scene_index,
                                          attach_composer_record=True)


def flag_scenes_with_contract(scenes: list[dict]) -> list[dict]:
    """Flag every scene in ``scenes``; the single storyboard choke point
    calls this once, after all staging / camera / rig / asset steps.

    FLAG-ONLY, unchanged: only ``needs_review`` / ``review_reasons``
    are ever written (the composer record is a render-path
    attachment and is NOT added here). The whole list is passed
    as episode context, so the repeat check (j) runs here as well
    as the single-scene checks. The per-shot ``_excess_repeat``
    context is also attached to every scene, so a later
    single-scene flagging call (for example the render path, which
    sees one scene at a time) can still fire (j) from the carried
    entries without the episode list.
    """
    for i, sc in enumerate(scenes or []):
        _flag_scene_with_contract_impl(sc, scenes, i, attach_composer_record=False)
    try:
        attach_excess_repeat_context(scenes)
    except Exception:
        pass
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


def prepare_render_scene(scene: dict, episode_scenes=None, scene_index=None) -> dict:
    """Flag the caller's scene, then return its render-time copy.

    The single render choke point (head of
    ``render_unified_2d_frame``): flags the original scene dict with
    ``needs_review`` / ``review_reasons`` when the contract conflicts,
    and returns the render-time copy (theme-corrected only on a severe
    theme/bg contradiction, otherwise the populated copy itself).
    R7-A: the copy is populated with a render-derived shot_spec
    BEFORE flagging/validation, so the render draws from the spec
    the contract judged. The review channel is ensured on the
    CALLER first, so the populated shallow copy shares the same
    ``review_reasons`` list object and flag appends are visible on
    both; the caller itself never gains ``shot_spec`` /
    ``_shot_spec_source`` keys. One validation pass serves both halves. The repeat check (j)
    runs here from ``episode_scenes`` / ``scene_index`` when given,
    else from the scene-carried ``_excess_repeat`` context.

    R6-D: the review channel is ALWAYS ensured here (an empty
    ``review_reasons`` list is created on a clean scene, WITHOUT
    setting ``needs_review``). The solver/solver-adjacent code
    appends focal_absent / crop notes only to an EXISTING list
    (the shared-list pattern in cartoon_engine /
    svg_vector_engine ``_append_joint_review_reason``): on a
    clean scene with no list, those notes were silently dropped
    and never reached episode.json (the F1/F4 grep-0 in round 5).
    Ensuring the list at this choke point — before any frame is
    rendered — is what lets those notes survive. No flag is
    invented: a clean scene keeps ``needs_review`` unset/False
    and an empty reasons list, exactly as
    ``collect_render_review`` already renders it.
    """
    if not isinstance(scene, dict):
        return scene
    # Ensure the review channel on the CALLER first: populate
    # returns a shallow copy, so it shares this exact list object
    # with the caller only when the list already exists here.
    existing = scene.get("review_reasons")
    if not isinstance(existing, list):
        existing = []
        scene["review_reasons"] = existing
    populated = _render_populated_scene(scene)
    # REBUILD-A2: build the composer record from the populated copy
    # (the spec the render draws from) BEFORE validation, so checks
    # (m)/(n)/(o) judge the record on the first frame too — then
    # mirror it onto the CALLER scene (once per scene dict; this
    # choke point runs per frame, and the record is per-shot
    # geometry). A present record is reused ONLY when it was built
    # with the same recipe presence the scene has now
    # (``built_with_recipe``): a record built before the recipe
    # was attached must not freeze no-recipe geometry. ONLY the
    # record keys are written back — the caller gains no shot_spec
    # / _shot_spec_source key from this step, exactly as with the
    # flag mirroring below. Two keys carry the SAME record object:
    # ``_composer_draw_record`` (this module's composer_draw_record
    # reader, checks (m)/(n)/(o)) and ``_composer_record`` (the
    # rebuild harness's record key). Note the pooled-copy caveat:
    # the render path renders from ``renderer._pool_sanitized_scene``
    # copies, so a record built HERE dies with the copy — the
    # record that reaches episode.json is the one
    # :func:`flag_scene_with_contract` attaches to the caller-owned
    # scene. Any failure here is silent: flagging and rendering
    # must never depend on the record. This function is NOT
    # flag_scenes_with_contract — that function stays flag-only
    # and is untouched.
    _has_recipe = isinstance(scene.get("world_recipe"), dict) and bool(scene.get("world_recipe"))
    _existing = scene.get("_composer_draw_record") or scene.get("_composer_record")
    _reuse = isinstance(_existing, dict) and _existing.get("built_with_recipe") == _has_recipe
    if not _reuse:
        try:
            from modules.world_composer import build_composer_record
            _record = build_composer_record(populated, episode_scenes)
        except Exception:
            _record = None
        if isinstance(_record, dict):
            _record["built_at"] = "prepare_render_scene"
            try:
                populated["_composer_draw_record"] = _record
                populated["_composer_record"] = _record
            except Exception:
                pass
            try:
                scene["_composer_draw_record"] = _record
                scene["_composer_record"] = _record
            except Exception:
                pass
    elif isinstance(populated, dict):
        # Later frame: the caller already carries a fresh record;
        # make sure this frame's populated copy sees it too (a fresh
        # derived copy does not share the caller's keys).
        try:
            if "_composer_draw_record" not in populated:
                populated["_composer_draw_record"] = _existing
                populated["_composer_record"] = _existing
        except Exception:
            pass
    contract, needs, reasons = validate_shot_contract(populated, episode_scenes, scene_index)
    if needs:
        for r in reasons:
            if r not in existing:
                existing.append(r)
        scene["needs_review"] = True
    corrected = contract.get("corrected_theme")
    if corrected and corrected != str(populated.get("world_theme") or "").lower():
        out = dict(populated)
        out["world_theme"] = corrected
        return out
    return populated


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
