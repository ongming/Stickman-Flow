"""
script_gen.py (v5.0 — Layered 8-Node 2D Cartoon Director)
Directs complete 2D Cartoon Shorts episodes with separated Character + Clean Background +
Cinematography + Relative SFX Cues:
  - 12 world_themes, 6 world_physics, 5 shot_types, 14 stickman_anims, 10 SFX
  - Strictly character-free bg_description & bg_prompt
  - Defaults to 0s vector_2d background mode
  - Fast-fails invalid Gemini API keys (HTTP 400/401/403) directly to Pollinations Free
"""

import copy
import json
import os
import re
import socket
import time
import uuid
from typing import Optional

import requests
from dotenv import load_dotenv
from requests.adapters import HTTPAdapter
import urllib3.util.connection as urllib3_cn

from modules.image_gen import generate_bg_prompt
from modules.shot_contract import flag_scenes_with_contract
from modules.vector_assets import VECTOR_ASSET_CATALOG, infer_animated_assets

load_dotenv()

GEMINI_FALLBACK_MODELS = [
    "gemini-3.6-flash",
    "gemini-3.5-flash",
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemini-flash-lite-latest",
    "gemini-3.8-flash",
]

WORLD_THEMES = (
    "bedroom_night",
    "living_room",
    "kitchen_fridge",
    "dining_room",
    "city_street",
    "sky_clouds",
    "outer_space",
    "work_office",
    "science_lab",
    "hospital_room",
    "school_classroom",
    "bathroom_mirror",
    "nature_park",
    "dramatic_void",
    "supermarket_pizza",
    "desert_heat",
    "underground_bunker",
    "cyberpunk_alley",
    "underwater_ocean",
    "volcano_lava",
    "arctic_snow",
    "ancient_ruins",
    "steampunk_city",
    "gym_fitness",
    "subway_train",
    "rooftop_skyline",
    "bathroom_bathtub",
    "swimming_pool",
    "flooded_room",
    "elevator_cabin",
    "human_body_inside",
    "inside_brain",
    "bloodstream",
    "stomach_interior",
    "lungs_airway",
    "cellular_micro",
    "forest_jungle",
    "bank_vault",
    "courtroom_trial",
    "airplane_cabin",
    "server_datacenter",
    "haunted_mansion",
    "pitch_black_void",
)

WORLD_PHYSICS = (
    "normal",
    "zero_gravity",
    "heavy_crash",
    "time_freeze",
    "chaos_storm",
    "spotlight_twist",
    # R6-D (golden enum, validated here only): "violent_impact" is a
    # first-class physics enum value for shot_spec.physics. It has NO
    # overlay branch in cartoon_engine._apply_world_physics_overlay
    # (which branches on time_freeze / spotlight_twist / chaos_storm
    # / zero_gravity / heavy_crash only) — it is NOT silently
    # equivalent to heavy_crash, and its on-screen behaviour is
    # owned by the composer/camera stream (B/C). The plan-text path
    # keeps its own mapping (violent impact wording -> heavy_crash
    # world_physics); the two fields must not be conflated.
    "violent_impact",
)

SHOT_TYPES = (
    "closeup",
    "extreme_closeup",
    "medium",
    "wide",
    "low_angle",
    "high_angle",
    "tracking",
    "dutch_zoom",
    "rule_thirds_left",
    "rule_thirds_right",
    "worm_eye_up",
    "bird_eye_down",
    "over_the_shoulder",
    "silhouette_backlit",
)

from modules.stickman_rig import ANIM_PRESETS

STICKMAN_ANIMS = tuple(k for k in ANIM_PRESETS.keys() if k != "none")

CAMERA_MOTIONS = (
    "zoom_in",
    "zoom_in_fast",
    "zoom_out",
    "zoom_out_fast",
    "zoom_pulse",
    "pan_left",
    "pan_right",
    "shake",
    "face_snap_zoom",
    "double_punch",
    "freeze_punch",
    "handheld_cinematic",
    # R6-D (golden enum, validated here only): "whip_pan_right" is a
    # first-class camera movement for shot_spec.camera.movement. It
    # has NO branch in cartoon_engine.compute_crop_window /
    # _apply_shot_camera (which branch on the 12 motions above
    # only) — its on-screen behaviour is the compose recorded in
    # CAMERA_MOTION_COMPOSITES below, owned by the composer/camera
    # stream (B/C). It is NOT equivalent to plain "pan_right".
    "whip_pan_right",
)

CAMERA_MOTION_LABELS = {
    "zoom_in": "Zoom Vô Mượt (Slow Push-In)",
    "zoom_in_fast": "Crash Zoom Vô (Giật Nhanh)",
    "zoom_out": "Zoom Ra Mở Rộng (Pull-Back)",
    "zoom_out_fast": "Whip Zoom Ra (Giật Lộ Twist)",
    "zoom_pulse": "Zoom Nhịp Đập (Pulse In/Out)",
    "pan_left": "Lia Trái + Zoom (Pan Left)",
    "pan_right": "Lia Phải + Zoom (Pan Right)",
    "shake": "Rung Chấn + Zoom (Impact Shake)",
    "face_snap_zoom": "Giật Cận Mặt 2 Nhịp (Face Snap)",
    "double_punch": "Zoom Bậc Thang 3 Nhịp (Beat Punch)",
    "freeze_punch": "Đóng Băng + Cận Mặt (Freeze Punch)",
    "handheld_cinematic": "Cầm Tay Điện Ảnh (Handheld)",
    "whip_pan_right": "Lia Vút Phải + Rung (Whip Pan Right)",
}

# R6-D: composite camera movements — a single movement enum whose
# on-screen behaviour is defined as a composition of implemented
# motions. The composer/camera stream (B/C) owns the implementation
# in cartoon_engine; this table is the recorded decision only
# (COMPOSER_PLAN §1.5: add as a new validated movement OR compose
# pan_right + shake with a recorded decision — R6-D does BOTH: the
# enum exists for validation, and its behaviour is the compose).
# A movement NOT listed here has no composite definition.
CAMERA_MOTION_COMPOSITES = {
    "whip_pan_right": ("pan_right", "shake"),
}


_PROP_HINT_RULES = [
    (("brain", "neuron", "não", "trí nhớ", "thần kinh"), "ico__twemoji__brain", "mid", 0.50, 0.36, 1.35, "pulse"),
    (("heart", "pulse", "bpm", "tim", "nhịp tim"), "ico__twemoji__anatomical-heart", "mid", 0.72, 0.38, 1.20, "pulse"),
    (("virus", "bacteria", "germ", "vi khuẩn", "vi rút"), "ico__twemoji__microbe", "fg", 0.25, 0.32, 1.15, "float"),
    (("pill", "medicine", "drug", "thuốc", "viên thuốc"), "ico__twemoji__pill", "mid", 0.76, 0.42, 1.10, "float"),
    (("fire", "burn", "flame", "cháy", "lửa"), "ico__twemoji__fire", "fg", 0.18, 0.72, 1.10, "pulse"),
    (("clock", "time", "hour", "minute", "đồng hồ", "thời gian"), "ico__twemoji__alarm-clock", "bg", 0.78, 0.26, 1.15, "shake"),
    (("lightning", "electric", "volt", "sét", "điện"), "ico__twemoji__high-voltage", "mid", 0.24, 0.28, 1.15, "pulse"),
    (("pizza", "burger", "food", "eat", "đồ ăn", "ăn"), "ico__twemoji__pizza", "mid", 0.74, 0.56, 1.10, "float"),
    (("rocket", "space", "orbit", "tên lửa", "vũ trụ"), "ico__twemoji__rocket", "bg", 0.74, 0.24, 1.25, "orbit"),
]


def _infer_dynamic_scene_props(scene: dict) -> list[dict]:
    """Synthesize contextual floating/depth props only when physically coherent (never in organs/barren closeups)."""
    if scene.get("_plan_no_props") or scene.get("_plan_no_gfx"):
        return []
    if isinstance(scene.get("scene_props"), list) and len(scene["scene_props"]) > 0:
        return scene["scene_props"]
    theme = str(scene.get("world_theme") or "").lower()
    if theme in ("human_body_inside", "inside_brain", "bloodstream", "stomach_interior", "lungs_airway", "cellular_micro"):
        return []
    if str(scene.get("shot_type") or "") in ("extreme_closeup", "closeup", "over_the_shoulder", "silhouette_backlit"):
        return []
    from modules.foreground_rig import has_kw
    txt = f"{scene.get('narration', '')} {scene.get('bg_description', '')} {scene.get('title', '')}".lower()
    out: list[dict] = []
    for kws, query, layer, x, y, sc, motion in _PROP_HINT_RULES:
        if has_kw(txt, kws):
            out.append({"query": query, "layer": layer, "x": x, "y": y, "scale": sc, "motion": motion})
            if len(out) >= 1:
                break
    return out


_ANATOMY_WORLD_TRIGGERS = (
    ("inside_brain", "dive_head", ("brain", "neuron", "mind", "memory", "hallucinat", "dream", "dopamine", "bộ não", "nơ-ron", "não bộ", "ký ức", "ảo giác", "suy nghĩ")),
    ("bloodstream", "dive_chest", ("blood", "vein", "artery", "heart", "pulse", "circulation", "mạch máu", "dòng máu", "hồng cầu", "tim đập", "trái tim")),
    ("lungs_airway", "dive_chest", ("lung", "oxygen", "airway", "alveoli", "breathe", "phổi", "phế quản", "hít thở", "oxy")),
    ("stomach_interior", "dive_stomach", ("stomach", "digest", "gastric", "acid", "gut", "intestine", "dạ dày", "tiêu hóa", "bao tử", "axit")),
    ("cellular_micro", "dive_skin_micro", ("bacteria", "virus", "microscop", "cell", "pore", "germ", "dna", "vi khuẩn", "tế bào", "vi mô", "lỗ chân lông")),
)

# Fidelity: hovering islands / floating objects ("hòn đảo bay lơ lửng",
# "floating islands") are not the actor panicking in zero gravity.
_OBJECT_HOVER_RE = re.compile(
    r"floating (islands?|rocks?|debris|stones?)"
    r"|(đảo|island|hòn đảo|tảng đá|mảnh đá|vật thể|khinh khí cầu|balloon).{0,30}(lơ lửng|floating)"
)
_DEBRIS_FLIGHT_RE = re.compile(
    r"flying (rocks?|dust|debris|sparks?|branches|leaves|stones?|embers?|islands?)"
    r"|(mảnh|đất đá|tảng đá|cành lá|hòn đá|viên đá).{0,25}bay"
    r"|bay (tứ tung|ngược|lả tả)"
    r"|(đảo|island|hòn đảo|tảng đá|mảnh đá|khối đá).{0,30}bay (lên|vút|qua|lượn|cao)"
    # DRAWPATH-C: hurled/flung objects are debris too, so the new
    # forward-flight triggers ("hurled", "flung") in the fly rule
    # must not turn "hurled rocks" into actor flight.
    r"|(hurled|flung|thrown) (rocks?|debris|stones?|dust|embers?|branches|leaves|islands?)"
)


def _is_actor_flight(text_low: str) -> bool:
    """True when the text says the actor/character flies (not debris/islands)."""
    from modules.foreground_rig import has_kw

    low = str(text_low or "").lower()
    if _DEBRIS_FLIGHT_RE.search(low):
        return False
    return has_kw(low, ("fly up", "soar", "levitate", "superman fly", "bay vút",
                        "bay lên trời", "đang bay", "bay lên", "bay qua",
                        "bay lượn", "cất cánh", "flying", "take off",
                        "take flight", "gliding",
                        # DRAWPATH-C: directional forward flight.
                        "fly forward", "flying forward", "fly eastward",
                        "flying eastward", "fly across", "flying across"))


# Plan-apply (R5-E): phrases that explicitly hide the actor in a camera-plan
# block or a director cue. Shared by parse_director_cues_from_script and
# apply_camera_plan_to_scenes so both paths agree. Deliberately NOT
# including bare "không người" (it also appears in "xe không người lái",
# driverless vehicles, where the actor must stay visible).
_ACTOR_HIDE_PHRASES = (
    "ẩn nhân vật", "hide character", "no character", "trống rỗng không có người",
    "no actor", "không nhân vật", "không có nhân vật", "without character",
    "without any character", "hide actor", "actor absent", "no stickman",
    "không chèn nhân vật", "ẩn người", "character hidden",
    "no person in frame", "empty of people", "không chèn người",
)

# Plan-apply (R5-E): environment vocabulary for camera-plan blocks only
# (VI + EN, most specific first). A plan block is the newest explicit
# intent, so a match here beats any narration-derived theme lock.
# Ordered so a more specific location wins over a generic backdrop:
# dive/space/water/forest/desert/rooms first, street/sky last.
_PLAN_ENV_RULES = (
    ("outer_space", ("outer space", "in space", "ngoài không gian", "in orbit", "vũ trụ bao la")),
    ("underwater_ocean", ("underwater", "dưới nước", "đáy biển", "under the water",
                          "beneath the water", "dưới mặt nước", "đáy hồ", "under the sea",
                          "beneath the sea", "ocean depths", "deep ocean", "seabed",
                          "dưới đáy biển", "dưới đáy hồ")),
    ("forest_jungle", ("forest", "jungle", "rừng rậm", "rừng", "rainforest")),
    ("desert_heat", ("desert", "sa mạc", "sand dunes", "đụn cát", "cactus desert")),
    ("nature_park", ("nature park", "công viên", "green park", "public park",
                     "nature reserve", "meadow", "đồng cỏ")),
    ("work_office", ("work office", "office", "văn phòng", "workplace", "bàn làm việc",
                     "computer desk", "boardroom")),
    ("science_lab", ("science lab", "laboratory", "phòng thí nghiệm", "microscope lab")),
    ("hospital_room", ("hospital", "bệnh viện", "emergency room", "clinic")),
    ("school_classroom", ("classroom", "lớp học", "school", "trường học", "chalkboard")),
    ("bedroom_night", ("bedroom", "phòng ngủ", "bedroom night")),
    ("living_room", ("living room", "phòng khách")),
    ("kitchen_fridge", ("kitchen", "nhà bếp", "fridge")),
    ("dining_room", ("dining room", "phòng ăn", "dinner table")),
    ("gym_fitness", ("gym", "phòng tập", "workout room")),
    ("subway_train", ("subway", "tàu điện ngầm", "metro station", "train station")),
    ("rooftop_skyline", ("rooftop", "sân thượng", "skyscraper roof")),
    ("volcano_lava", ("volcano", "núi lửa", "lava", "dung nham", "magma")),
    ("arctic_snow", ("arctic", "bắc cực", "glacier", "blizzard", "bão tuyết", "ice field")),
    ("ancient_ruins", ("ancient ruins", "pyramid", "kim tự tháp", "ancient temple",
                       "castle", "lâu đài", "medieval")),
    ("steampunk_city", ("steampunk", "thành phố hơi nước", "steam city")),
    ("cyberpunk_alley", ("cyberpunk", "neon alley", "hẻm neon")),
    ("underground_bunker", ("underground bunker", "bunker", "hầm trú ẩn", "underground tunnel",
                            "tunnel", "đường hầm", "cave", "hang động")),
    ("bank_vault", ("bank vault", "két sắt", "bank")),
    ("courtroom_trial", ("courtroom", "tòa án", "court trial")),
    ("airplane_cabin", ("airplane cabin", "khoang máy bay", "passenger cabin")),
    ("server_datacenter", ("data center", "server room", "trung tâm dữ liệu")),
    ("haunted_mansion", ("haunted mansion", "mansion", "biệt thự ma", "haunted house")),
    ("bathroom_mirror", ("bathroom", "phòng tắm", "nhà vệ sinh")),
    ("bathroom_bathtub", ("bathtub", "bồn tắm")),
    ("swimming_pool", ("swimming pool", "hồ bơi", "bể bơi")),
    ("flooded_room", ("flooded room", "phòng ngập", "flooded house")),
    ("elevator_cabin", ("elevator", "thang máy")),
    ("supermarket_pizza", ("supermarket", "siêu thị", "grocery store")),
    ("city_street", ("city street", "street", "downtown", "đường phố", "thành phố",
                     "sidewalk", "urban street", "con phố", "ngoài phố", "trên phố",
                     "city road", "rubble street")),
    ("sky_clouds", ("sky clouds", "in the sky", "among the clouds", "trên bầu trời",
                    "giữa mây", "bầu trời", "clouds", "cloudy sky", "open sky")),
)

_PLAN_DIVE_CUES = (
    "zoom xuyên", "dive_head", "dive_chest", "dive_stomach", "dive_skin_micro",
    "dive into", "into the brain", "into the chest", "into the stomach",
    "microscopic", "vi mô", "pull_out_body", "lùi ra ngoài cơ thể",
)

# Framing / motion cue words used only to detect that a plan block
# explicitly stated a shot or a camera motion (so the plan value can be
# locked even when it happens to equal the stale value).
_PLAN_FRAMING_CUES = (
    "siêu cận", "extreme close", "macro eye", "đôi mắt", "qua vai", "sau lưng",
    "over-the-shoulder", "over the shoulder", "ots", "ngược sáng", "bóng đen",
    "silhouette", "backlit", "lệch trái", "bên trái 1/3", "left 1/3",
    "rule_thirds_left", "thirds left", "lệch phải", "bên phải 1/3", "right 1/3",
    "rule_thirds_right", "thirds right", "sát đất", "worm", "dưới đất ngước",
    "góc thấp", "ngước lên", "low angle", "low-angle", "tít trên cao", "bird",
    "overhead", "top-down", "từ trên cao", "góc cao", "nhìn xuống", "high angle",
    "high-angle", "bám theo", "bám ngang", "tracking", "di chuyển a->b", "follows",
    "nghiêng kịch tính", "dutch", "cận mặt", "cận cảnh", "close-up", "closeup",
    "toàn cảnh", "wide", "mở rộng bối cảnh", "establishing", "trung cảnh",
    "medium", "waist-up", "aerial", "bird-eye", "bird's-eye", "birdseye",
)
_PLAN_MOTION_CUES = (
    "giật cận mặt", "snap zoom", "face_snap", "crash zoom", "phóng nhanh",
    "zoom_in_fast", "whip zoom", "lùi gấp", "zoom_out_fast", "kéo lùi",
    "pull-out", "zoom out", "mở rộng", "2 nhịp", "double punch", "stepped",
    "đứng hình", "freeze", "rung chấn", "shake", "rung mạnh", "lia máy",
    "lia trái", "pan left", "lia phải", "pan right", "cầm tay", "handheld",
    "zoom mượt", "push-in", "zoom in", "slow zoom", "zoom chậm",
)

# Plan-apply (R5-E): explicit no-prop / no-graphics spellings in a plan
# block, plus `prop:` / `gfx:` value forms. "none"/"no"/"off" values
# suppress; any other value is recorded as a request for downstream
# stages (it is NOT silently invented into an asset here).
_PLAN_NO_PROP_PHRASES = (
    "prop:none", "props:none", "prop: none", "props: none", "prop:no", "gfx:none",
    "gfx: none", "graphics:none", "graphics: none", "no props", "no gfx",
    "no graphics", "without props", "without gfx", "không đạo cụ",
    "không có đạo cụ", "không hiệu ứng", "no prop", "prop: off", "gfx: off",
    "props: no", "gfx: no",
)


def _extract_plan_action(raw_block: str) -> Optional[str]:
    """Extract the @action line of one camera-plan block, if any.

    The @action line is the shot's explicit staging direction; it must
    never stay mixed into the director cue / narration. Returns the
    action text in the block's original casing, or None.
    """
    if not raw_block:
        return None
    m = re.search(r"@action\s*:\s*([^\n]+)", str(raw_block), flags=re.IGNORECASE)
    if not m:
        m = re.search(r"(?:^|\n)\s*action\s*:\s*([^\n]+)", str(raw_block), flags=re.IGNORECASE)
    if not m:
        m = re.search(r"(?:^|\n)\s*hành động\s*:\s*([^\n]+)", str(raw_block), flags=re.IGNORECASE)
    if not m:
        return None
    txt = m.group(1).strip()
    return txt or None


def _parse_plan_env(block_low: str) -> Optional[str]:
    """Map one lowercased plan block to a world_theme, or None when the
    block names no environment (the existing theme is then kept)."""
    from modules.foreground_rig import has_kw

    if not block_low:
        return None
    if any(k in block_low for k in _PLAN_DIVE_CUES):
        return None
    for theme, kws in _PLAN_ENV_RULES:
        if has_kw(block_low, kws):
            return theme
    return None


def _parse_plan_prop_gfx(block_low: str) -> tuple[bool, bool, list[str]]:
    """Parse prop:/gfx: directives in one lowercased plan block.

    Returns (no_props, no_gfx, requests). A `prop:`/`gfx:` value of
    none/no/off (or a "no props"/"no gfx" phrase) suppresses scene
    props/GFX; any other value is returned as a request string.
    """
    if not block_low:
        return False, False, []
    _gfx_phrases = ("gfx", "graphics", "hiệu ứng")
    no_props = any(p in block_low for p in _PLAN_NO_PROP_PHRASES if not any(g in p for g in _gfx_phrases))
    no_gfx = any(p in block_low for p in _PLAN_NO_PROP_PHRASES if any(g in p for g in _gfx_phrases))
    requests: list[str] = []
    for m in re.finditer(r"\b(?:prop|props|gfx|graphics)\s*:\s*([a-z0-9_][a-z0-9_ \-/]{0,30})", block_low):
        val = m.group(1).strip().strip(",;")
        if val in ("none", "no", "off", "empty", "nil"):
            if m.group(0).startswith(("gfx", "graphics")):
                no_gfx = True
            else:
                no_props = True
        elif val:
            requests.append(val)
    return no_props, no_gfx, requests




# DRAWPATH-C: pure-expression vocabulary, kept SEPARATE from the
# motion rules below. A word here records the character's facial
# expression only — it never selects a motion preset on its own.
# Values are the SHOT_SPEC_EXPRESSIONS enum (validate_shot_spec
# strips anything else); near-synonyms map to the closest enum
# value (frightened/horrified/terrified -> "shocked").
_EXPRESSION_WORDS = (
    ("shocked", ("shocked", "startled", "frightened", "horrified", "terrified",
                 "petrified", "scared", "fright", "in shock", "wide-eyed",
                 "eyes wide", "wide eyes", "sững sờ", "hốt hoảng",
                 "hoảng sợ", "kinh hãi", "kinh hoàng", "hoảng hốt",
                 "sợ hãi", "mắt mở to", "mắt trợn tròn", "giật mình")),
    ("worried", ("worried", "anxious", "lo lắng", "lo âu", "bồn chồn")),
    ("angry", ("angry", "furious", "enraged", "tức giận", "giận dữ", "nổi giận")),
    ("happy", ("happy", "joyful", "delighted", "vui vẻ", "vui mừng", "hạnh phúc")),
)


def _extract_expression(text_low: str) -> Optional[str]:
    """Facial expression named in one lowercased action line, or None.

    Only the given action/@action text is read — never narration.
    Returns a SHOT_SPEC_EXPRESSIONS value, or None when the text
    names no expression.
    """
    from modules.foreground_rig import has_kw

    low = str(text_low or "").lower()
    if not low:
        return None
    for value, kws in _EXPRESSION_WORDS:
        if has_kw(low, kws):
            return value
    return None


_ACTION_CHOREOGRAPHY_RULES = (
    # Specific multi-word poses & choreography BEFORE generic single-word triggers
    ("hero_landing", ("superhero landing", "hero landing", "3-point landing", "tiếp đất siêu anh hùng", "đáp đất ngầu")),
    ("backflip_spin", ("backflip", "somersault", "flip spin", "lộn nhào", "nhào lộn", "lộn vòng trên không")),
    ("fall_tumble", ("tumble fall", "spinning fall", "rơi lộn vòng", "rơi xoay tròn", "lộn cổ xuống", "ngã lộn nhào")),
    ("trip_fall", ("trip and fall", "slip and fall", "faceplant", "trượt chân", "vấp ngã", "té đập mặt")),
    ("freefall", ("freefall", "free fall", "plummet", "hurtling down", "terminal velocity", "rơi tự do", "rơi từ trên cao", "lao xuống vực", "đang rơi")),
    ("walk_stagger", ("stagger", "stumble", "lảo đảo", "loạng choạng", "chao đảo", "bước đi lảo đảo")),
    ("walk_sneak", ("tiptoe", "sneak", "sneaking", "creep", "stealth", "rón rén", "lén lút", "lom khom", "bước khẽ")),
    ("walk_casual", ("walk", "walking", "stroll", "stride", "footstep", "step forward", "đi bộ", "dạo bước", "bước đi", "tản bộ")),
    ("run_fast", ("sprint", "running", "run", "runs", "ran", "run fast", "running fast", "dash", "chase", "chasing", "flee", "chạy nước rút", "chạy thục mạng", "chạy trốn", "đang chạy", "phi như bay")),
    ("pose_arms_crossed", ("arms crossed", "cross arms", "cool pose", "khoanh tay", "tạo dáng ngầu", "tư thế tự tin")),
    ("pose_victory_v", ("victory pose", "peace sign", "strike a pose", "tạo dáng chữ v", "giơ tay chữ v", "pose ăn mừng", "chữ v")),
    # DRAWPATH-C: the fly motion rule sits BEFORE every startle rule
    # (a flying verb beats a shocked expression), but AFTER the
    # specific multi-word poses above. Forward-flight triggers are
    # general ("flung/hurled + direction"), not golden-specific.
    # The startle-motion rule sits before jump_leap so that
    # "leap back in shock" (a startle jump) is not claimed by the
    # generic "leap" trigger of jump_leap.
    ("fly_sky", ("fly up", "soar", "levitate", "superman fly", "bay vút", "bay lên trời", "đang bay", "bay lên", "bay qua", "bay lượn", "cất cánh", "flying", "take off", "take flight", "gliding",
                 "fly forward", "flying forward", "fly eastward", "flying eastward", "fly westward", "flying westward", "fly northward", "fly southward", "fly across", "flying across",
                 "flung forward", "flung eastward", "hurled eastward", "hurled forward", "hurled", "hurl", "flung", "thrown forward",
                 "lao về phía trước", "lao về phía đông", "lao về phía", "bay về phía đông", "bay về phía trước", "bay về phía", "bị hất văng", "văng về phía")),
    # DRAWPATH-C: MOTION ONLY. Pure-expression words (shocked,
    # startled, fright, giật mình, ...) were removed: they are
    # recorded as expression by _extract_expression and must never
    # select this preset alone. shock_jump needs a real startle
    # jump ("shock jump", "nhảy dựng", "giật nảy", ...).
    # COORDINATOR RULING 2026-12-05 (blocker adjudication): bare
    # verb "startle" is a reflex MOTION, not an expression word, so
    # it stays a trigger; has_kw matches whole words only, so the
    # adjectives "startled"/"startling" still do NOT match it.
    ("shock_jump", ("shock jump", "startle", "startle jump", "startle-jump", "startled jump", "frightened jump", "jump in shock", "jump back in shock", "jump up in shock", "leap back in shock", "nhảy dựng", "giật nảy", "hốt hoảng nhảy dựng")),
    ("jump_leap", ("leap", "jump over", "vault", "high jump", "nhảy vọt", "nhảy qua", "bật nhảy cao", "nhảy lên")),
    ("celebrate_jump", ("celebrate", "victory jump", "ăn mừng", "nhảy cẫng", "sung sướng")),
    ("climb_ladder", ("climb", "climbing", "scale the wall", "leo trèo", "leo lên", "bám vách", "leo cầu thang")),
    ("crawl_ground", ("crawl", "crawling", "bò trườn", "bò sát đất", "bò lết", "lết trên sàn", "lết trên nền", "đang bò")),
    ("slump_desk", ("slump", "slumped", "slumped over", "slump over", "face down on desk", "gục mặt xuống bàn", "gục lên bàn", "gục đầu trên bàn", "gục đầu", "gục xuống", "gục mặt", "ngồi gục", "ngồi gục đầu", "ngồi gục xuống", "sit slumped", "slumped sitting")),
    ("lie_flat_floor", ("lie motionless", "lying on the floor", "nằm bất động", "nằm dưới sàn", "nằm gục dưới sàn", "nằm bệt", "hơi thở cuối")),
    ("kneel_plead", ("kneel", "on knees", "plead", "begging", "quỳ gối", "quỳ sụp", "quỳ xuống", "van xin", "khuỵu xuống van")),
    ("sit_think", ("sit down", "sitting", "think", "ponder", "chin rest", "ngồi xuống", "đang ngồi", "ngồi suy tư", "ngồi chống cằm", "suy nghĩ", "ngồi", "seated")),
    ("dodge_lean", ("dodge", "matrix", "lean back", "evade", "né đòn", "ngả người né", "né tránh")),
    ("kick_attack", ("kick", "high kick", "karate", "martial", "tung cú đá", "đá vung chân", "đá bay")),
    ("punch_combo", ("punch", "boxing", "fight", "combo", "tung cú đấm", "đấm liên hoàn", "ra đòn đấm")),
    ("float_panic", ("zero gravity", "weightless", "floating panic", "lơ lửng", "không trọng lực")),
    ("swim_tread", ("swim", "drowning", "treading water", "đang bơi", "đạp nước", "vùng vẫy dưới nước", "bơi", "swimming")),
    ("faint_flat", ("faint", "pass out", "collapse flat", "ngất xỉu", "xỉu ngang", "bất tỉnh", "ngã quỵ")),
    ("exhausted_collapse", ("exhausted", "collapsed", "fatigue", "kiệt sức", "kiệt quệ", "gục ngã", "mệt lả", "thều thào", "thiếu sức sống", "yếu ớt", "tắt dần")),
    ("dizzy_stars", ("dizzy", "spinning head", "vertigo", "choáng váng", "chóng mặt", "quay cuồng")),
    ("mind_blown", ("mind blown", "headache", "explode", "nổ não", "ôm đầu", "đau đầu dữ dội")),
    ("facepalm", ("facepalm", "hopeless", "bất lực", "vỗ trán")),
    ("cry_fountain", ("cry", "sobbing", "tears", "khóc lóc", "nước mắt", "òa khóc")),
    ("laugh_belly", ("laugh", "hilarious", "belly laugh", "cười ngặt nghẽo", "cười lăn")),
    ("rage_stomp", ("furious", "rage", "angry stomp", "tức giận", "dậm chân", "nổi điên")),
    ("shiver_freeze", ("shiver", "freezing", "cold", "run rẩy", "rét run", "lạnh cóng")),
    ("shield_duck", ("duck", "cover head", "shield", "che đầu", "cúi né", "né vật rơi")),
    ("present_explain", ("explain", "point board", "present", "thuyết trình", "giảng giải", "chỉ tay giải thích")),
    ("idea_point", ("aha", "eureka", "twist", "phát hiện ra", "bóng đèn lóe sáng", "chỉ tay", "pointing at", "point at")),
    ("scroll_phone", ("scroll phone", "check phone", "smartphone", "lướt điện thoại", "cầm điện thoại")),
    ("typing_furious", ("typing", "keyboard", "laptop", "gõ máy tính", "làm việc máy tính", "gõ máy", "gõ bàn phím", "gõ phím", "typing away")),
    ("drink_coffee", ("coffee", "sipping", "uống cà phê", "nhâm nhi", "uống", "uống nước", "drinking", "sip")),
    ("lift_heavy", ("lift weight", "dumbbell", "heavy", "nâng tạ", "gồng tạ", "nâng lên", "nâng vật nặng", "lifting")),
    ("sleep_snore", ("sleep", "sleeping", "snore", "ngủ gật", "đang ngủ")),
    ("make_it_rain", ("cash", "money rain", "rich", "tung tiền", "rải tiền")),
    ("panic_wave", ("panic", "wave hands", "help me", "vẫy tay hoảng loạn", "kêu cứu")),
)

_LOCOMOTION_H_ANIMS = {"walk_casual", "walk_stagger", "walk_sneak", "run_fast", "crawl_ground", "swim_tread"}
_LOCOMOTION_UP_ANIMS = {"fly_sky", "climb_ladder"}
_LOCOMOTION_DOWN_ANIMS = {"freefall", "fall_tumble", "hero_landing"}


def resolve_action_from_description(
    desc_text: str,
    current_anim: Optional[str] = None,
    index: int = 0,
    action_text: str = "",
) -> dict:
    """
    Parse Vietnamese or English natural action/pose descriptions into concrete
    stickman_anim, start->end coordinates (0.15-0.85), and facing angle.

    The AI's action_description (``action_text``) is matched FIRST: when the
    action line and the narration disagree, the action line wins because it
    is the shot's explicit staging direction. With no ``action_text`` the
    behavior is unchanged (full-text keyword match, then current_anim).
    """
    from modules.foreground_rig import has_kw

    def _first_match(text_low: str, actor_centric: bool = False) -> Optional[str]:
        for anim_key, kws in _ACTION_CHOREOGRAPHY_RULES:
            # Fidelity: debris/object flight ("flying rocks", "đất đá bay
            # tứ tung", "hòn đảo bay lên trời") must not become fly_sky for
            # the actor; later rules (e.g. shield_duck) then win the shot.
            # Likewise, hovering objects must not become float_panic.
            if anim_key == "fly_sky":
                # An @action line IS an actor direction, so bare actor
                # verbs ("fly", "glide", bare "bay") count there — the
                # debris / machine exclusions still apply. In free
                # prose the strict _is_actor_flight gate stays.
                if actor_centric:
                    if _DEBRIS_FLIGHT_RE.search(text_low) or _OBJECT_HOVER_RE.search(text_low):
                        continue
                    if has_kw(text_low, ("máy bay", "airplane", "tàu bay", "butterfly", "firefly")):
                        continue
                    # DRAWPATH-C: "phi như bay" is a RUN idiom (run_fast
                    # owns it); bare "bay" inside it is not flight
                    # unless a real fly trigger is also present.
                    if has_kw(text_low, ("phi như bay",)) and not has_kw(text_low, kws):
                        continue
                    if has_kw(text_low, kws + ("fly", "glide", "bay", "soar")):
                        return anim_key
                    continue
                if not _is_actor_flight(text_low):
                    continue
            if anim_key == "float_panic" and _OBJECT_HOVER_RE.search(text_low):
                continue
            if has_kw(text_low, kws):
                return anim_key
        return None

    txt = str(desc_text or "").strip()
    low = txt.lower()

    matched_anim = None
    act_low = str(action_text or "").strip().lower()
    if act_low:
        matched_anim = _first_match(act_low, actor_centric=True)
    if matched_anim is None:
        matched_anim = _first_match(low)
    if matched_anim is None:
        matched_anim = current_anim if (current_anim in STICKMAN_ANIMS or current_anim == "none") else None

    if not matched_anim:
        matched_anim = "idle_breathe"

    out: dict = {"stickman_anim": matched_anim}

    # DRAWPATH-C: expression is recorded separately from the verb
    # resolve and never influences it. Source is the explicit action
    # line when one was given; otherwise the description text
    # itself. Narration is never read here for expression: callers
    # that pass combined text must gate on action_text (see
    # parse_director_cues_from_script / apply_camera_plan_to_scenes).
    _expr = _extract_expression(act_low if act_low else low)
    if _expr:
        out["expression"] = _expr

    # Facing direction hints
    if has_kw(low, ("từ sau lưng", "quay lưng", "from behind", "over the shoulder", "ots")):
        out["facing"] = "back_ots"
    elif has_kw(low, ("trái sang phải", "từ trái qua phải", "left to right", "heading right", "sang phải")):
        out["facing"] = "side_right"
    elif has_kw(low, ("phải sang trái", "từ phải qua trái", "right to left", "heading left", "sang trái")):
        out["facing"] = "side_left"
    elif has_kw(low, ("bóng đen", "silhouette", "ngược sáng")):
        out["facing"] = "silhouette"

    # Explicit A -> B travel path synthesis
    if has_kw(low, ("trái sang phải", "từ trái qua phải", "left to right")):
        out["stickman_x"] = 0.22
        out["stickman_end_x"] = 0.78
    elif has_kw(low, ("phải sang trái", "từ phải qua trái", "right to left")):
        out["stickman_x"] = 0.78
        out["stickman_end_x"] = 0.22
    elif matched_anim in _LOCOMOTION_H_ANIMS:
        out["stickman_x"] = 0.24 if index % 2 == 0 else 0.76
        out["stickman_end_x"] = 0.76 if index % 2 == 0 else 0.24
        out.setdefault("facing", "side_right" if index % 2 == 0 else "side_left")

    if matched_anim in _LOCOMOTION_DOWN_ANIMS or has_kw(low, ("từ trên rơi xuống", "rơi xuống", "lao xuống", "dropping down", "falling down")):
        out["stickman_y"] = 0.26
        out["stickman_end_y"] = 0.74
        out.setdefault("stickman_x", 0.48 if index % 2 == 0 else 0.52)
        out.setdefault("stickman_end_x", 0.52 if index % 2 == 0 else 0.48)
    elif matched_anim in _LOCOMOTION_UP_ANIMS or _is_actor_flight(low) or has_kw(low, ("leo lên", "rising up", "ascending")):
        out["stickman_y"] = 0.74
        out["stickman_end_y"] = 0.32
    elif matched_anim in ("jump_leap", "backflip_spin") and "stickman_x" not in out:
        out["stickman_x"] = 0.32 if index % 2 == 0 else 0.68
        out["stickman_end_x"] = 0.68 if index % 2 == 0 else 0.32
        out["stickman_y"] = 0.67
        out["stickman_end_y"] = 0.67
    elif matched_anim in ("sit_think", "slump_desk", "kneel_plead", "crawl_ground", "lie_flat_floor"):
        out["stickman_y"] = 0.69
        out["stickman_end_y"] = 0.69

    return out


def parse_director_cues_from_script(scene: dict, index: int = 0) -> dict:
    """
    Single-Source-of-Truth compiler: extract explicit location, camera angle, lighting mood,
    actor visibility, transition dive, and physical choreography cues directly from a shot's script.
    Explicit cues mark _locked_* flags so downstream heuristics never overwrite user/script intent.
    """
    from modules.foreground_rig import has_kw

    narr = str(scene.get("narration") or "")
    act_desc = str(scene.get("action_description") or "")
    dir_cue = str(scene.get("director_cue") or "")
    title = str(scene.get("title") or "")
    txt = f"{title} {dir_cue} {act_desc} {narr}".strip()
    low = txt.lower()

    # 1. Explicit actor hide / silhouette / facing
    if has_kw(low, _ACTOR_HIDE_PHRASES):
        scene["actor_mode"] = "hidden"
        scene["stickman_anim"] = "none"
        scene["_locked_actor"] = True
    elif has_kw(low, ("ngược sáng", "bóng đen", "backlit", "silhouette")):
        scene["facing"] = "silhouette"
        scene["shot_type"] = "silhouette_backlit"
        scene["_locked_shot"] = True
        scene["_locked_mood"] = True
        scene["lighting_mood"] = "backlit_nightmare"

    # 2. Explicit world_theme cues (indoor rooms vs organs).
    # Plan-apply (R5-E): a theme locked by an explicit camera plan
    # (_plan_locked_theme) is the newest intent — narration-derived
    # cues must never re-derive it on a later pass.
    if scene.get("_plan_locked_theme"):
        pass
    elif has_kw(low, ("zoom xuyên đầu", "vào não", "bộ não", "tế bào thần kinh", "nơ-ron", "dopamine", "inside brain")):
        scene["world_theme"] = "inside_brain"
        scene["_locked_theme"] = True
        scene.setdefault("actor_mode", "hidden")
        if scene.get("actor_mode") in ("auto", "hidden"):
            scene["actor_mode"] = "hidden"
            scene["stickman_anim"] = "none"
            scene["_locked_actor"] = True
    elif has_kw(low, ("zoom xuyên ngực", "vào mạch máu", "mạch máu", "hệ tuần hoàn", "nhịp tim")):
        scene["world_theme"] = "bloodstream"
        scene["_locked_theme"] = True
        if scene.get("actor_mode", "auto") in ("auto", "hidden"):
            scene["actor_mode"] = "hidden"
            scene["stickman_anim"] = "none"
            scene["_locked_actor"] = True
    elif has_kw(low, ("zoom xuyên bụng", "vào dạ dày", "dạ dày", "tiêu hóa", "axit dâng")):
        scene["world_theme"] = "stomach_interior"
        scene["_locked_theme"] = True
        if scene.get("actor_mode", "auto") in ("auto", "hidden"):
            scene["actor_mode"] = "hidden"
            scene["stickman_anim"] = "none"
            scene["_locked_actor"] = True
    elif has_kw(low, ("phòng khách", "living room")):
        scene["world_theme"] = "living_room"
        scene["_locked_theme"] = True
    elif has_kw(low, ("phòng ngủ", "bedroom")):
        scene["world_theme"] = "bedroom_night"
        scene["_locked_theme"] = True
    elif has_kw(low, ("bàn làm việc", "văn phòng", "office", "desk")):
        scene["world_theme"] = "work_office"
        scene["_locked_theme"] = True
    elif has_kw(low, ("sa mạc", "nứt nẻ", "desert", "cái nắng gắt")):
        scene["world_theme"] = "desert_heat"
        scene["_locked_theme"] = True
    # Plan-apply (R5-E): explicit environment cues the fixed set above
    # missed — underwater, a park, and open sky. Compound phrases only,
    # so a passing mention ("cloudy" weather over a street) does not
    # lock the theme on its own; the camera-plan path re-asserts its
    # own parse after this function anyway.
    elif has_kw(low, ("underwater", "dưới nước", "đáy biển", "under the water", "beneath the water", "dưới mặt nước", "đáy hồ", "dưới đáy biển")):
        # No lock here, deliberately (P5 guard): a dive scene must
        # stay underwater even when the narration mentions the shore,
        # and the coastal branch below must not lock it either. The
        # camera-plan path locks its own parse separately.
        scene["world_theme"] = "underwater_ocean"
    elif has_kw(low, ("nature park", "công viên", "green park", "public park", "nature reserve")):
        scene["world_theme"] = "nature_park"
        scene["_locked_theme"] = True
    elif has_kw(low, ("sky clouds", "in the sky", "among the clouds", "trên bầu trời", "giữa mây", "bầu trời")):
        scene["world_theme"] = "sky_clouds"
        scene["_locked_theme"] = True
    # Coastal: lock ONLY on explicit shore/island/cliff phrases (a vague "sea"
    # or "sand" mention must not lock), and never for underwater scenes —
    # diving stays underwater even when the narration mentions the shore.
    # Fidelity: bare "vách đá" (cliff) / "hòn đảo" (island) must not lock a
    # beach — volcanic cliffs and floating islands are not shores.
    elif has_kw(low, ("bờ biển", "bãi biển", "bãi cát", "vịnh biển", "bờ cát", "island shore", "sandy beach", "tropical beach", "sea cliff", "rocky cliff", "ocean cliff", "on the beach", "by the shore", "seaside cliff")) and not has_kw(low, ("dưới nước", "underwater", "đáy biển", "lặn", "submerged", "under the water", "beneath the water", "below the surface", "dive under", "diving under", "lặn xuống", "dưới mặt nước", "chìm dưới nước")):
        scene["world_theme"] = "nature_park"
        scene["_locked_theme"] = True

    # 3. Explicit camera angle cues (never override with round-robin)
    if not scene.get("_locked_shot"):
        if has_kw(low, ("lệch phải 1/3", "rule of thirds right")):
            scene["shot_type"] = "rule_thirds_right"
            scene["_locked_shot"] = True
        elif has_kw(low, ("lệch trái 1/3", "rule of thirds left")):
            scene["shot_type"] = "rule_thirds_left"
            scene["_locked_shot"] = True
        elif has_kw(low, ("qua vai", "ots", "over the shoulder")):
            scene["shot_type"] = "over_the_shoulder"
            scene["_locked_shot"] = True
        elif has_kw(low, ("siêu cận", "extreme closeup", "zoom sát mắt")):
            scene["shot_type"] = "extreme_closeup"
            scene["_locked_shot"] = True
        elif has_kw(low, ("sát đất ngước lên", "worm eye", "góc thấp ngước lên")):
            scene["shot_type"] = "worm_eye_up"
            scene["_locked_shot"] = True
        elif has_kw(low, ("từ trên cao nhìn xuống", "trên cao nhìn xuống", "bird eye", "quay vòng")):
            scene["shot_type"] = "bird_eye_down"
            scene["_locked_shot"] = True
        elif has_kw(low, ("cận mặt", "closeup")):
            scene["shot_type"] = "closeup"
            scene["_locked_shot"] = True
        elif has_kw(low, ("toàn cảnh", "wide shot")):
            scene["shot_type"] = "wide"
            scene["_locked_shot"] = True

    # 4. Explicit lighting mood & facial / glow cues
    if not scene.get("_locked_mood"):
        if has_kw(low, ("nắng ban mai", "chiếu qua cửa sổ", "morning sunlight", "ban mai")):
            scene["lighting_mood"] = "morning_sun"
            scene["_locked_mood"] = True
        elif has_kw(low, ("3 giờ sáng", "3am", "tối mờ", "âm u", "tĩnh mịch", "màn đêm", "không ngủ", "ảo giác", "ám ảnh", "tuyệt vọng", "lạnh ngắt")):
            scene["lighting_mood"] = "3am_dark"
            scene["_locked_mood"] = True

    if has_kw(low, ("đỏ ngầu", "bloodshot")):
        scene["eye_state"] = "bloodshot"
    elif has_kw(low, ("thâm quầng", "trũng sâu", "thiếu sức sống", "tuyệt vọng", "mất ngủ", "vô vọng", "thẫn thờ", "exhausted eyes")):
        scene["eye_state"] = "eye_bags"
    elif has_kw(low, ("nhắm nghiền", "bất động", "gục mặt", "hơi thở cuối", "tắt dần")):
        scene["eye_state"] = "closed_tight"

    if scene.get("world_theme") in ("inside_brain", "bloodstream", "stomach_interior", "lungs_airway", "cellular_micro") or scene.get("shot_type") in ("over_the_shoulder", "silhouette_backlit", "bird_eye_down", "closeup", "extreme_closeup"):
        scene["visual_callout"] = "none"

    # Phone-screen glow only: bare "ánh sáng xanh" (blue/green ambient
    # light — portal, tower, crystal glow) must NOT trigger it. That
    # false trigger painted a cyan disc over the actor's face (QA R2:
    # T1 S04, T2 S04, T4 S01/S09 all carry "ánh sáng xanh" in the
    # director cue and no phone anywhere).
    if has_kw(low, ("màn hình điện thoại", "ánh sáng điện thoại",
                    "ánh sáng từ điện thoại", "phone screen",
                    "smartphone screen", "phone glow")):
        scene["phone_glow"] = True

    # 5. Explicit dive transitions + camera motion cues
    if has_kw(low, ("zoom xuyên đầu", "xuyên đầu vào não")):
        scene["transition_in"] = "dive_head" if scene.get("world_theme") == "inside_brain" else scene.get("transition_in")
        if scene.get("world_theme") != "inside_brain":
            scene["transition_out"] = "dive_head"
    elif has_kw(low, ("zoom xuyên ngực", "xuyên ngực vào mạch máu")):
        scene["transition_in"] = "dive_chest" if scene.get("world_theme") == "bloodstream" else scene.get("transition_in")
        if scene.get("world_theme") != "bloodstream":
            scene["transition_out"] = "dive_chest"
    elif has_kw(low, ("zoom xuyên bụng", "xuyên bụng vào dạ dày")):
        scene["transition_in"] = "dive_stomach" if scene.get("world_theme") == "stomach_interior" else scene.get("transition_in")
        if scene.get("world_theme") != "stomach_interior":
            scene["transition_out"] = "dive_stomach"
    elif has_kw(low, ("lùi ra ngoài cơ thể", "lùi ra ngoài")):
        scene["transition_in"] = "pull_out_body"
        scene["camera_motion"] = "zoom_out_fast"

    # Plan-apply (R5-E): a camera motion locked by an explicit plan is
    # not re-derived from narration cues.
    if not scene.get("_plan_locked_motion"):
        if has_kw(low, ("quay vòng chóng mặt", "quay vòng")):
            scene["camera_motion"] = "handheld_cinematic"
        elif has_kw(low, ("zoom chậm", "slow zoom")):
            scene["camera_motion"] = "zoom_in"
        elif has_kw(low, ("rung nhẹ", "nhịp thở nặng nề", "nhịp thở yếu", "hơi thở cuối")):
            scene["camera_motion"] = "shake"

    # 6. Action / Pose matching (when actor is visible)
    # Plan-apply (R5-E): a choreography locked by an explicit @action
    # is not re-derived from the narration on a later pass.
    if not scene.get("_plan_locked_anim") and not scene.get("_locked_actor") and scene.get("stickman_anim") != "none":
        choreo = resolve_action_from_description(txt, current_anim=scene.get("stickman_anim"), index=index, action_text=act_desc)
        # DRAWPATH-C: record the action line's expression on the scene
        # (it becomes shot_spec.character.expression in the plan path).
        # Gated on a real action line: with no act_desc the resolve
        # expression source is the combined text (incl. narration),
        # which must not write the scene's expression.
        if act_desc and choreo.get("expression"):
            scene["expression"] = choreo["expression"]
        if choreo.get("stickman_anim") and choreo["stickman_anim"] != "idle_breathe":
            scene["stickman_anim"] = choreo["stickman_anim"]
        elif not scene.get("stickman_anim"):
            scene["stickman_anim"] = "idle_breathe"
        for k in ("stickman_x", "stickman_y", "stickman_end_x", "stickman_end_y"):
            if k in choreo:
                scene[k] = choreo[k]
        if "facing" in choreo and scene.get("facing") not in ("silhouette", "back_ots"):
            scene["facing"] = choreo["facing"]
        if has_kw(low, ("lùi dần", "giật mình hoảng hốt né")):
            scene["stickman_anim"] = "dodge_lean" if "né" in low else "shock_jump"
            scene["stickman_x"] = 0.66
            scene["stickman_end_x"] = 0.34
            scene["facing"] = "side_left"
        if scene.get("shot_type") == "over_the_shoulder" and scene.get("stickman_anim") == "kneel_plead" and not has_kw(low, ("van xin", "begging", "plead", "quỳ gối")):
            scene["stickman_anim"] = "exhausted_collapse"
        if scene.get("shot_type") in ("closeup", "extreme_closeup") and scene.get("stickman_anim") in ("idle_breathe", "present_explain") and has_kw(low, ("trũng sâu", "tuyệt vọng", "thều thào", "hơi thở cuối", "tắt dần", "nhắm nghiền", "nứt nẻ")):
            scene["stickman_anim"] = "lie_flat_floor" if has_kw(low, ("hơi thở cuối", "bất động", "tắt dần")) else "exhausted_collapse"
        if scene.get("stickman_anim") == "typing_furious" and not has_kw(low, ("typing", "keyboard", "laptop", "computer", "work", "code", "gõ", "máy tính", "bàn phím", "làm việc")):
            scene["stickman_anim"] = "walk_stagger" if has_kw(low, ("awake", "sleepless", "insomnia", "exhausted", "mất ngủ", "không ngủ", "mệt mỏi")) else "idle_breathe"

    return scene


def auto_direct_cameras(scenes: list[dict]) -> list[dict]:
    """Assign diverse non-repeating camera angles, anatomical dive transitions (head/chest/stomach), and dynamic scene props."""
    from modules.foreground_rig import has_kw
    shot_rot = [
        "wide", "over_the_shoulder", "extreme_closeup", "rule_thirds_left",
        "worm_eye_up", "tracking", "rule_thirds_right", "bird_eye_down",
        "closeup", "silhouette_backlit",
    ]
    mot_rot = ["face_snap_zoom", "pan_right", "double_punch", "zoom_in_fast", "handheld_cinematic", "pan_left", "freeze_punch", "zoom_out_fast"]
    fx_rot = ["impact_flash", "auto", "radial_burst", "vignette_focus", "rgb_glitch", "cinema_bars"]
    tr_rot = ["cut_clean", "zoom_through", "whip_pan_left", "flash_cut", "whip_pan_right", "glitch_cut", "iris_wipe"]
    n = len(scenes)
    prev_is_anatomy = False

    for i, sc in enumerate(scenes):
        parse_director_cues_from_script(sc, index=i)
        narr = str(sc.get("narration") or "")
        bg_desc = str(sc.get("bg_description") or "")
        full_txt = f"{narr} {bg_desc}"
        anim = str(sc.get("stickman_anim") or "")
        if i > 0 and anim and anim != "none" and anim == scenes[i - 1].get("stickman_anim") and not sc.get("_plan_locked_anim"):
            _ANIM_ALTS = {
                "shock_jump": ("shiver_freeze", "dodge_lean", "panic_wave", "shield_duck", "mind_blown"),
                "panic_wave": ("shock_jump", "dodge_lean", "shiver_freeze", "shield_duck"),
                "shiver_freeze": ("exhausted_collapse", "kneel_plead", "shield_duck", "shock_jump"),
                "run_fast": ("jump_leap", "walk_sneak", "crawl_ground", "dodge_lean"),
                "walk_casual": ("walk_sneak", "walk_stagger", "present_explain", "sit_think"),
                "sit_think": ("slump_desk", "facepalm", "kneel_plead", "idle_breathe"),
                "exhausted_collapse": ("kneel_plead", "lie_flat_floor", "walk_stagger", "slump_desk"),
            }
            alts = _ANIM_ALTS.get(anim, ("dodge_lean", "shiver_freeze", "shield_duck", "panic_wave", "kneel_plead", "walk_stagger"))
            sc["stickman_anim"] = alts[i % len(alts)]

        if not sc.get("_locked_shot"):
            cand_shot = shot_rot[i % len(shot_rot)] if i > 0 else "dutch_zoom"
            if i > 0 and cand_shot == scenes[i - 1].get("shot_type"):
                cand_shot = shot_rot[(i + 1) % len(shot_rot)]
            sc["shot_type"] = cand_shot
        if not sc.get("_plan_locked_motion") and (not sc.get("camera_motion") or sc.get("camera_motion") == "auto" or (i > 0 and sc.get("camera_motion") == scenes[i - 1].get("camera_motion"))):
            cand_mot = mot_rot[i % len(mot_rot)] if i > 0 else "face_snap_zoom"
            if i > 0 and cand_mot == scenes[i - 1].get("camera_motion"):
                cand_mot = mot_rot[(i + 1) % len(mot_rot)]
            sc["camera_motion"] = cand_mot
        sc["camera_fx"] = "cinema_bars" if i == n - 1 else ("vignette_focus" if (sc.get("shot_type") == "bird_eye_down" or sc.get("lighting_mood") in ("3am_dark", "backlit_nightmare")) else fx_rot[i % len(fx_rot)])
        sc["transition_in"] = "cut_clean" if i == 0 else (sc.get("transition_in") or tr_rot[i % len(tr_rot)])
        sc["transition_out"] = sc.get("transition_out") or "cut_clean"

        # Wire Dive-In / Pull-Out transitions between real world & anatomical themes cleanly
        matched_organ, matched_dive = None, None
        cur_th = str(sc.get("world_theme") or "")
        theme_dive_map = {
            "inside_brain": "dive_head",
            "bloodstream": "dive_chest",
            "lungs_airway": "dive_chest",
            "stomach_interior": "dive_stomach",
            "cellular_micro": "dive_skin_micro",
        }
        if cur_th in theme_dive_map:
            matched_organ, matched_dive = cur_th, theme_dive_map[cur_th]
        elif not sc.get("_locked_theme") and sc.get("shot_type") not in ("over_the_shoulder", "silhouette_backlit"):
            for org_theme, dive_tr, kws in _ANATOMY_WORLD_TRIGGERS:
                # Fidelity: "lava veins" are geology, not blood vessels —
                # never dive into the bloodstream on a lava-vein cue alone.
                if org_theme == "bloodstream" and has_kw(full_txt, ("lava vein", "lava veins", "glowing veins")) and not has_kw(full_txt, ("blood", "mạch máu", "hồng cầu")):
                    continue
                if has_kw(full_txt, kws):
                    matched_organ, matched_dive = org_theme, dive_tr
                    break

        if matched_organ and not sc.get("_plan_locked_theme"):
            sc["world_theme"] = matched_organ
            sc["actor_mode"] = "hidden" if str(sc.get("actor_mode") or "auto") == "auto" else sc.get("actor_mode")
            sc["transition_in"] = matched_dive
            if not sc.get("_locked_shot"):
                sc["camera_motion"] = "zoom_out" if i % 2 else "handheld_cinematic"
            if i > 0 and not prev_is_anatomy:
                scenes[i - 1]["transition_out"] = matched_dive
                if (
                    scenes[i - 1].get("actor_mode", "auto") == "auto"
                    and not scenes[i - 1].get("_locked_actor")
                    and not scenes[i - 1].get("eye_state")
                ):
                    scenes[i - 1]["actor_mode"] = "xray_silhouette"
            prev_is_anatomy = True
        else:
            if prev_is_anatomy and i > 0:
                scenes[i - 1]["transition_out"] = "pull_out_body"
                sc["transition_in"] = "pull_out_body"
                sc["camera_motion"] = "zoom_out_fast"
            prev_is_anatomy = False

        # Respect anatomical transition cues explicitly declared on a preceding shot
        if sc.get("transition_out") in ("dive_head", "dive_chest", "dive_stomach", "dive_skin_micro") and i + 1 < n:
            if not scenes[i + 1].get("transition_in") or scenes[i + 1].get("transition_in") == "cut_clean":
                scenes[i + 1]["transition_in"] = sc["transition_out"]

        # Dynamic contextual props matched to prompt (suppress clutter on backlit silhouettes)
        sc["scene_props"] = [] if sc.get("shot_type") == "silhouette_backlit" else _infer_dynamic_scene_props(sc)

        # In-scene A->B movement when action or narration describes locomotion
        act_desc = str(sc.get("action_description") or sc.get("visual_action") or "")
        loco_anims = ("run_fast", "walk_casual", "walk_stagger", "walk_sneak", "jump_leap", "backflip_spin", "fly_sky", "swim_tread", "crawl_ground", "climb_ladder", "fall_tumble")
        if anim in loco_anims or has_kw(f"{act_desc} {narr}", ("walk", "footstep", "step out", "running", "sprint", "chase", "cross", "leap", "sneak", "crawl", "climb", "stagger", "đi bộ", "bước", "lảo đảo", "chạy", "lao", "nhảy", "rón rén", "leo", "bò")) or _is_actor_flight(f"{act_desc} {narr}"):
            if not sc.get("_locked_shot"):
                sc["shot_type"] = "tracking"
            if sc.get("stickman_end_x") is None or abs(float(sc.get("stickman_end_x", 0.5)) - float(sc.get("stickman_x", 0.5))) < 0.02:
                if i % 2 == 0:
                    sc["stickman_x"] = 0.24
                    sc["stickman_end_x"] = 0.76
                else:
                    sc["stickman_x"] = 0.76
                    sc["stickman_end_x"] = 0.24
            if sc.get("facing") not in ("silhouette", "back_ots"):
                sx0, sx1 = float(sc.get("stickman_x", 0.5)), float(sc.get("stickman_end_x", 0.5))
                if sx1 > sx0 + 0.04:
                    sc["facing"] = "side_right"
                elif sx1 < sx0 - 0.04:
                    sc["facing"] = "side_left"
            if anim in ("fly_sky", "climb_ladder") or _is_actor_flight(f"{act_desc} {narr}") or has_kw(f"{act_desc} {narr}", ("altitude", "leo lên")):
                sc["stickman_y"] = 0.70
                sc["stickman_end_y"] = 0.34
            elif anim in ("freefall", "fall_tumble"):
                sc["stickman_y"] = 0.26
                sc["stickman_end_y"] = 0.76
            else:
                sc["stickman_end_y"] = sc.get("stickman_y", 0.67)
        elif sc["shot_type"] == "rule_thirds_left":
            sc["stickman_x"] = 0.33
            sc["stickman_end_x"] = 0.33
        elif sc["shot_type"] == "rule_thirds_right":
            sc["stickman_x"] = 0.67
            sc["stickman_end_x"] = 0.67
        elif has_kw(narr, ("face", "eye", "sneeze", "gasp", "scream", "tongue", "cận mặt", "hắt xì")) and not matched_organ and not sc.get("_locked_shot"):
            sc["shot_type"] = "extreme_closeup"
    return scenes


_SHOT_DESC_VI = {
    "wide": "Toàn cảnh rộng mở bối cảnh",
    "medium": "Trung cảnh ngang thắt lưng",
    "closeup": "Cận mặt & vai biểu cảm",
    "extreme_closeup": "Siêu cận đôi mắt phóng lớn",
    "over_the_shoulder": "Qua vai từ sau lưng (OTS) nhìn tới trước",
    "rule_thirds_left": "Nhân vật lệch trái 1/3 nhìn sang phải",
    "rule_thirds_right": "Nhân vật lệch phải 1/3 nhìn sang trái",
    "low_angle": "Góc thấp ngước lên",
    "worm_eye_up": "Sát đất ngước thẳng lên khổng lồ",
    "high_angle": "Góc cao nhìn xuống",
    "bird_eye_down": "Từ tít trên cao nhìn xuống nhỏ bé",
    "tracking": "Camera bám theo nhân vật di chuyển A->B",
    "dutch_zoom": "Góc nghiêng kịch tính tốc độ",
    "silhouette_backlit": "Ngược sáng bóng đen mắt phát sáng",
}

_SHOT_DESC_EN = {
    "wide": "Wide establishing shot of the whole environment",
    "medium": "Medium waist-up storytelling shot",
    "closeup": "Close-up on head and shoulders reaction",
    "extreme_closeup": "Extreme macro close-up locked onto eyes",
    "over_the_shoulder": "Over-the-shoulder (OTS back view) looking ahead",
    "rule_thirds_left": "Character on left 1/3 looking right into scene",
    "rule_thirds_right": "Character on right 1/3 looking left into scene",
    "low_angle": "Low-angle heroic tilt upward",
    "worm_eye_up": "Worm's-eye ground-level angle towering up",
    "high_angle": "High-angle downward view",
    "bird_eye_down": "Bird's-eye overhead shot looking down",
    "tracking": "Tracking camera following A->B movement",
    "dutch_zoom": "Dramatic Dutch-tilt impact zoom",
    "silhouette_backlit": "Backlit dark silhouette with glowing white eyes",
}

_CAM_DESC_VI = {
    "zoom_in": "zoom mượt vào",
    "zoom_in_fast": "crash zoom phóng nhanh",
    "zoom_out": "zoom kéo lùi mở rộng",
    "zoom_out_fast": "whip zoom lùi gấp",
    "face_snap_zoom": "giật cận mặt 2 nhịp",
    "double_punch": "nhấn zoom 2 nhịp liên tiếp",
    "freeze_punch": "đứng hình nhấn điểm cao trào",
    "pan_left": "lia máy sang trái",
    "pan_right": "lia máy sang phải",
    "shake": "rung chấn va chạm mạnh",
    "zoom_pulse": "nhịp thở dồn dập",
    "handheld_cinematic": "máy cầm tay điện ảnh",
}

_CAM_DESC_EN = {
    "zoom_in": "smooth push-in zoom",
    "zoom_in_fast": "fast crash zoom in",
    "zoom_out": "smooth pull-out reveal",
    "zoom_out_fast": "fast whip zoom out",
    "face_snap_zoom": "2-beat snap zoom onto face",
    "double_punch": "double stepped punch-in",
    "freeze_punch": "freeze-frame impact punch",
    "pan_left": "cinematic pan left",
    "pan_right": "cinematic pan right",
    "shake": "heavy impact camera shake",
    "zoom_pulse": "rhythmic pulse zoom",
    "handheld_cinematic": "handheld cinematic drift",
}


def detect_topic_language(text: str, fallback: str = "English") -> str:
    """Detect whether the user's Topic input is Vietnamese or English."""
    t = str(text or "").strip().lower()
    if not t:
        return fallback
    if re.search(r"[àáạảãâầấậẩẫăằắặẳẵèéẹẻẽêềếệểễìíịỉĩòóọỏõôồốộổỗơờớợởỡùúụủũưừứựửữỳýỵỷỹđ]", t):
        return "Vietnamese"
    if re.search(r"\b(neu|chuyen gi|tai sao|nhu the nao|khong|se xay ra|neu chung ta)\b", t):
        return "Vietnamese"
    return "English"


_SHOT_STORY_VI = {
    "wide": "Mở khung hình bằng góc toàn cảnh rộng lớn, thu trọn không gian xung quanh khiến nhân vật trông nhỏ bé giữa bối cảnh",
    "medium": "Giữ khung hình trung cảnh cân đối ngang thắt lưng, bắt trọn biểu cảm và động tác của nhân vật",
    "closeup": "Đẩy máy sát vào góc cận mặt và bờ vai, ghi rõ từng nét hoảng hốt trên gương mặt nhân vật",
    "extreme_closeup": "Đột ngột cắt vào góc siêu cận đôi mắt phóng lớn, đôi mắt mở to đầy kịch tính chiếm trọn khung hình",
    "over_the_shoulder": "Đặt máy ở góc qua vai từ sau lưng (OTS) nhân vật ở tiền cảnh, hướng tầm nhìn thẳng về phía mối nguy trước mặt",
    "rule_thirds_left": "Đặt nhân vật đứng lệch trái 1/3 khung hình và quay mặt nhìn sang phải, mở rộng khoảng trống kể chuyện bên phải",
    "rule_thirds_right": "Đặt nhân vật đứng lệch phải 1/3 khung hình và quay mặt nhìn sang trái, nhường không gian cho bối cảnh bên trái",
    "low_angle": "Hạ thấp góc máy ngước từ dưới lên, tạo cảm giác áp lực và uy thế sừng sững",
    "worm_eye_up": "Đặt máy sát đất ngước thẳng lên, biến nhân vật và kiến trúc phía sau trở nên khổng lồ áp đảo",
    "high_angle": "Đưa góc máy lên cao nhìn xuống, nhấn mạnh sự chênh vênh và bất lực của nhân vật",
    "bird_eye_down": "Chuyển sang góc nhìn từ tít trên cao nhìn xuống (Bird's Eye), nhân vật thu nhỏ lọt thỏm giữa không gian rộng",
    "tracking": "Camera bám theo chuyển động tốc độ cao của nhân vật xuyên suốt khung hình",
    "dutch_zoom": "Nghiêng khung hình ở góc nghiêng kịch tính đầy chao đảo và hỗn loạn",
    "silhouette_backlit": "Chuyển sang góc ngược sáng bóng đen đầy bí ẩn, chỉ còn đôi mắt trắng phát sáng rực giữa bóng tối",
}

_SHOT_STORY_EN = {
    "wide": "Open on a sweeping wide establishing shot that captures the entire environment with the character dwarfed inside the frame",
    "medium": "Frame a balanced waist-up medium shot capturing the character's posture and immediate reaction",
    "closeup": "Push into a tight close-up on head and shoulders, highlighting every flicker of shock on the character's face",
    "extreme_closeup": "Snap into an intense extreme close-up locked onto the eyes, filling the screen with raw emotion",
    "over_the_shoulder": "Position the camera in an over-the-shoulder (OTS back view) behind the character, looking deep into what lies ahead",
    "rule_thirds_left": "Compose the character on the left 1/3 looking right, leaving two-thirds of the frame open for the unfolding scene",
    "rule_thirds_right": "Compose the character on the right 1/3 looking left, opening the left side of the frame to reveal the environment",
    "low_angle": "Drop to a dramatic low-angle tilt looking upward to amplify height and tension",
    "worm_eye_up": "Place the lens at ground level in a worm's-eye angle towering up, making the figure feel monumental",
    "high_angle": "Elevate to a high-angle downward view that emphasizes vulnerability and scale",
    "bird_eye_down": "Soar to a bird's-eye overhead shot looking down, shrinking the character against the vast floor below",
    "tracking": "Lock onto a dynamic tracking camera following the character's rapid motion across the scene",
    "dutch_zoom": "Tilt into a disorienting Dutch-angle zoom to heighten chaos and impact",
    "silhouette_backlit": "Cut to a haunting backlit dark silhouette where only two glowing white eyes pierce the darkness",
}

_CAM_STORY_VI = {
    "zoom_in": "máy quay từ từ zoom mượt vào tâm điểm câu chuyện",
    "zoom_in_fast": "ống kính crash zoom phóng nhanh dồn dập vào nhân vật",
    "zoom_out": "máy quay kéo lùi mở rộng dần để lộ toàn bộ bối cảnh",
    "zoom_out_fast": "máy giật whip zoom lùi gấp đầy bất ngờ",
    "face_snap_zoom": "sau đó giật cận mặt 2 nhịp cực gắt thẳng vào biểu cảm",
    "double_punch": "kèm nhịp nhấn zoom 2 nhịp liên tiếp theo từng tiết tấu",
    "freeze_punch": "khung hình đứng hình nhấn điểm cao trào rồi bung ra",
    "pan_left": "đồng thời lia máy sang trái theo mạch diễn biến",
    "pan_right": "đồng thời lia máy sang phải quét ngang không gian",
    "shake": "khung hình rung chấn va chạm mạnh theo từng cú sốc",
    "zoom_pulse": "ống kính phập phồng theo nhịp thở dồn dập căng thẳng",
    "handheld_cinematic": "chuyển động máy cầm tay điện ảnh hơi rung nhẹ đầy chân thực",
}

_CAM_STORY_EN = {
    "zoom_in": "while the lens performs a smooth push-in zoom toward the focal action",
    "zoom_in_fast": "as a fast crash zoom slams forward onto the subject",
    "zoom_out": "before pulling back in a smooth pull-out reveal of the surroundings",
    "zoom_out_fast": "with a sudden whip zoom out that shocks the viewer",
    "face_snap_zoom": "followed by a sharp 2-beat snap zoom straight onto the face",
    "double_punch": "punctuated by a double stepped punch-in synced to the beat",
    "freeze_punch": "freezing briefly on a freeze-frame impact punch at the climax",
    "pan_left": "sweeping smoothly with a cinematic pan left across the scene",
    "pan_right": "gliding across with a cinematic pan right",
    "shake": "rocked by heavy impact camera shake on every beat",
    "zoom_pulse": "breathing with a tense rhythmic pulse zoom",
    "handheld_cinematic": "drifting with raw handheld cinematic energy",
}


def build_camera_motion_plan_text(scenes: list[dict], language: str = "English", topic: str = "") -> str:
    """Format a vivid, storytelling shot-by-shot Camera & Motion arc in the language of `topic`."""
    eff_lang = detect_topic_language(topic, language) if topic and topic.strip() else language
    is_vi = "viet" in str(eff_lang or "").lower() or str(eff_lang or "").lower() == "vi"
    s_map = _SHOT_STORY_VI if is_vi else _SHOT_STORY_EN
    c_map = _CAM_STORY_VI if is_vi else _CAM_STORY_EN
    lines: list[str] = []
    for i, sc in enumerate(scenes):
        tag = f"[S{i + 1:02d}]"
        st = str(sc.get("shot_type") or "medium").lower()
        cm = str(sc.get("camera_motion") or "zoom_in").lower()
        sx0 = float(sc.get("stickman_x", 0.5))
        ex = sc.get("stickman_end_x")
        sy0 = float(sc.get("stickman_y", 0.67))
        ey = sc.get("stickman_end_y")
        move_note = ""
        if sc.get("stickman_anim") == "none":
            move_note = "; lúc này ẩn nhân vật để tập trung toàn bộ ánh nhìn vào cận cảnh bên trong" if is_vi else "; hide the character here to focus purely on the internal/macro visual"
        elif ex is not None and abs(float(ex) - sx0) > 0.12:
            dir_s = ("trái qua phải" if float(ex) > sx0 else "phải qua trái") if is_vi else ("left-to-right" if float(ex) > sx0 else "right-to-left")
            move_note = f", trong khi nhân vật lao vút từ {dir_s} ngang qua khung hình" if is_vi else f", while the character streaks {dir_s} across the frame"
        elif ey is not None and abs(float(ey) - sy0) > 0.12:
            dir_y = ("trên lao xuống" if float(ey) > sy0 else "dưới bay vút lên") if is_vi else ("plunging top-to-bottom" if float(ey) > sy0 else "launching upward")
            move_note = f", còn nhân vật di chuyển từ {dir_y}" if is_vi else f", with the character {dir_y}"
        lines.append(f"{tag} {s_map.get(st, st)}; {c_map.get(cm, cm)}{move_note}.")
    return "\n\n".join(lines)


def parse_shot_intent(block_text: str, shot_type: Optional[str] = None) -> dict:
    """Parse one [Sxx] camera-plan block (VI or EN) into a structured shot intent.

    Deterministic keyword extraction only — no LLM call. The returned dict is
    stored as ``scene["shot_intent"]`` by :func:`apply_camera_plan_to_scenes`;
    the raw ``director_cue`` string and every legacy field are left untouched.
    ``subject`` is drawn from a fixed keyword set, ``framing`` reuses the
    already-parsed ``shot_type`` plus macro/top-down/low-angle keywords,
    ``mood`` is a single primary mood token, ``hero_prop`` is the renderer
    prop key for the dominant object, and ``fx`` only records camera/weather
    effects mentioned in the block (shake/flash/zoom/pan/fog/parallax).
    """
    text = str(block_text or "").lower()
    shot = str(shot_type or "").lower()

    # Subject detection, most specific first. Order matters: e.g. S08
    # "bàn tay xương + khóa rương" must be a hand shot, not a chest shot,
    # and S09 "kho báu hóa cát bụi" must be dust, not a chest shot.
    #
    # Phase 8, subject-first: ACTION / SUBJECT rules run BEFORE object-noun
    # rules. A walking shot must not become a chest shot because a rotten
    # chest happens to sit nearby; a formless entity must not lose to the
    # treasure it rises from; watchful eyes (the actor looking, alert) must
    # not become a floating pair of horror eyes; smoke / collapse are
    # atmosphere subjects whose fx overlay carries the shot, not an object.
    _horror = ("kinh dị", "kinh hoàng", "bàng hoàng", "ma quái", "chớp lóe", "lóe lên",
               "rùng rợn", "ngược sáng", "hoảng sợ", "sợ hãi", "mở lớn", "trợn mắt", "kinh hãi",
               "horror", "terrified", "dread")
    _watchful = ("nheo", "cảnh giác", "nhìn chằm chằm", "nhìn chằm", "dõi theo",
                 "quan sát", "nhìn về", "nhìn thẳng", "chăm chú", "watchful", "wary",
                 "narrowed eyes", "staring")
    # QA Round 1 guards: a human's own eyes / face / reaching hand must not
    # become a demon-eye hero, a pirate-captain face, or a skeleton hand.
    # Frost breath ("hơi thở lạnh ... khói trắng") is breath vapour, not
    # the black-smoke atmosphere subject.
    _human_owner = any(k in text for k in ("nhà thám hiểm", "phi hành gia", "hiệp sĩ", "kỹ sư",
                                          "explorer", "astronaut", "knight", "engineer",
                                          "nhà khoa học", "scientist", "của người"))
    _creature_eyes = any(k in text for k in ("quái", "monster", "sinh vật", "robot", "rồng",
                                            "dragon", "bóng đen", "dưới lớp băng", "under the ice",
                                            "thực thể", "hologram", "ghost", "demon", "ác quỷ"))
    # QA Round 3: a looming fire dragon / glowing time crystal is the
    # subject even when the cue also names a generic monster/entity.
    # Bare "rồng" in "ánh lửa rồng" (dragon fire reflected in a human's
    # eyes) must NOT win: the dragon keywords require the dragon itself
    # to loom/fly/breathe. "dragonfly" is excluded from bare "dragon".
    _dragon = any(k in text for k in ("rồng lửa", "con rồng", "fire dragon",
                                     "fire-breathing dragon", "giant dragon",
                                     "rồng bay", "dragon soaring")) or (
        "dragon" in text and "dragonfly" not in text and any(
            k in text for k in ("khổng lồ", "giant", "looming", "towering",
                                "phun lửa", "breathes fire", "breathing fire", "sừng sững")))
    _crystal = any(k in text for k in ("tinh thể thời gian", "time crystal",
                                       "tinh thể", "glowing crystal"))
    # Fidelity Round 2: a FIRE crystal is its own red hero, not the
    # emerald time crystal. Fire phrasing wins over bare "tinh thể".
    _fire_crystal = any(k in text for k in ("tinh thể lửa", "fire crystal",
                                           "flame crystal", "tinh thể đỏ",
                                           "crystal of fire", "red crystal"))
    # Fidelity Round 2: a lava golem is the subject even when the cue
    # also mentions smoke (F2 S10) — but a mere "lava monster" with
    # eyes (F2 S07) stays the glowing-eyes shot, and an extreme
    # close-up OF THE EXPLORER'S EYES that merely mentions the golem
    # (F2 S03) stays an eyes shot: the eyes branch below must win.
    _eyes_closeup = any(k in text for k in ("đôi mắt", "siêu cận", "macro eye", "extreme close-up of the eyes", "extreme closeup of the eyes", "close-up of the eyes")) and any(k in text for k in ("mắt", "eye", "eyes"))
    _golem = any(k in text for k in ("golem dung nham", "lava golem",
                                     "golem lava", "molten golem",
                                     "golem bằng dung nham", "golem khổng lồ",
                                     "khổng lồ dung nham")) and not _eyes_closeup
    # Fidelity: bare "pha lê" (a crystal dome / crystal architecture) is not
    # a time-crystal object and must not summon the time_crystal hero.
    _breath_only = (
        any(k in text for k in ("hơi thở", "breath", "phả ra", "thở ra", "frosty breath"))
        and not any(k in text for k in ("lửa", "cháy", "núi lửa", "bốc khói", "ống khói",
                                       "đen", "volcano", "fire", "burning"))
    )
    # A hand REACHING for something (the actor's own hand in motion) is
    # not the skeleton-hand hero; a hand CLOSE-UP is, by the Phase 8
    # convention (its S08 bare-hand close-up must stay bone_hand_lock).
    _reaching = any(k in text for k in ("với tới", "với lấy", "vươn tới", "vươn tay",
                                        "chạm tới", "reaching", "reaches out", "reaching out"))
    _hand_closeup = any(k in text for k in ("cận cảnh", "macro", "close-up", "closeup", "extreme close"))
    subject = "general"
    hero_prop = None
    if any(k in text for k in ("mắt", "eye", "eyes")) and any(k in text for k in _watchful) and not any(k in text for k in _horror):
        # Watchful eyes: the actor's own alert look. No floating-eye hero;
        # the actor carries the shot, framing stays closeup/thirds.
        subject, hero_prop = "face", None
    elif any(k in text for k in ("bước đi", "bước chân", "đi bộ", "bước từng", "walking", "strolls", "strolling")):
        # Walking / travelling on foot: the actor's movement is the subject.
        # No hero prop — a nearby chest must not win the shot.
        subject, hero_prop = "walking", None
    elif any(k in text for k in ("thực thể", "formless", "entity", "vươn lên từ kho", "vươn lên từ đống", "looming entity", "shadow entity", "thực thể ma")) and not _dragon and not _crystal:
        # A formless / looming entity rising from the treasure: the entity
        # is the subject; "kho báu" in the same cue must not win as chest.
        subject, hero_prop = "entity", "monster_silhouettes"
    elif _golem:
        # Lava golem BEFORE smoke: F2 S10 names both the golem and the
        # smoke, and the golem is the subject of the shot.
        subject, hero_prop = "golem", "lava_golem"
    elif any(k in text for k in ("khói", "smoke", "bốc khói", "luồng khói")) and not _breath_only:
        # Smoke: an atmosphere subject. No object hero; the black_smoke
        # fx overlay (emitted below) carries the shot.
        subject, hero_prop = "smoke", None
    elif any(k in text for k in ("sụp đổ", "collapse", "collapsing", "crumbling", "đổ sập", "sập đổ", "vỡ ra", "vỡ vụn", "breaking apart", "breaks apart", "nứt ra", "vỡ thành")):
        # Collapse: an atmosphere subject. No object hero; the collapse
        # fx overlay (emitted below) carries the shot. Fidelity: "vỡ ra"
        # (breaking apart, F3 S05 cliff) is a collapse cue too.
        subject, hero_prop = "collapse", None
    elif any(k in text for k in ("đôi mắt", "siêu cận", "macro eye", "extreme close-up of the eyes", "extreme closeup of the eyes", "close-up of the eyes")) and any(k in text for k in ("mắt", "eye", "eyes")):
        # A human explorer/astronaut/knight's own shocked eyes are carried
        # by the actor's close-up, not by the demon glowing-eyes hero.
        if _creature_eyes or not _human_owner:
            subject, hero_prop = "eyes", "glowing_eyes"
        else:
            subject, hero_prop = "eyes", None
    elif any(k in text for k in ("bản đồ", "treasure map", "torn map", "parchment map", "map ")):
        subject, hero_prop = "map", "torn_map"
    elif any(k in text for k in ("cạm bẫy", "chông gai", "spike trap", "spikes", "bẫy chông", "booby trap")):
        subject, hero_prop = "trap", "spike_trap"
    elif any(k in text for k in ("tay xương", "skeleton hand", "bone hand", "bony hand", "skeletal hand", "bàn tay xương", "xương khô")) or (
        "bàn tay" in text and any(k in text for k in ("ổ khóa", "chìa khóa", "khóa", "lock", "padlock", "key"))
    ) or (
        "bàn tay" in text and _hand_closeup and not _reaching
    ):
        subject, hero_prop = "hand", "bone_hand_lock"
    elif "bàn tay" in text:
        # A plain reaching / gripping hand (no bone, no lock, no hand
        # close-up): the actor carries it; no skeleton-hand hero.
        subject, hero_prop = "hand", None
    elif any(k in text for k in ("cát bụi", "hóa cát", "tan thành bụi", "turns to dust", "turning to dust", "sand dust", "crumbles to dust", "dust and sand")):
        subject, hero_prop = "dust", "sand_dust"
    elif any(k in text for k in ("đảo hình sọ", "đảo đầu lâu", "skull island", "island shaped like a skull", "skull-shaped island")):
        subject, hero_prop = "island", "skull_island"
    elif any(k in text for k in ("thanh kiếm", "kiếm lửa", "kiếm bốc lửa", "lưỡi kiếm", "chém kiếm", "cú chém", "fire sword", "flaming sword", "sword slash", "blade")):
        # Phase 7: sword BEFORE chest — S09 also mentions gold coins.
        # NOTE: bare "kiếm" is deliberately NOT a keyword — "tìm kiếm"
        # (search) would false-match it.
        subject, hero_prop = "sword", "fire_sword"
    elif _dragon:
        # QA Round 3: the fire dragon is its own hero (fire_dragon),
        # never the generic black monster silhouette.
        subject, hero_prop = "dragon", "fire_dragon"
    elif _fire_crystal:
        # Fidelity Round 2: fire crystal BEFORE the time crystal —
        # "tinh thể lửa" must not summon the emerald time_crystal.
        subject, hero_prop = "crystal", "fire_crystal"
    elif _crystal:
        # QA Round 3: a glowing time crystal is its own hero.
        subject, hero_prop = "crystal", "time_crystal"
    elif any(k in text for k in ("quái vật", "bầy quái", "quái thú", "monster", "monsters", "hàm răng nanh", "răng nanh", "fangs", "glowing crimson jaws")):
        # Phase 7: monsters BEFORE chest/stone, AFTER eyes — S08 also
        # mentions a mound of gold ("đống vàng" would win as chest).
        subject, hero_prop = "monsters", "monster_silhouettes"
    elif any(k in text for k in ("rương", "treasure chest", "chest of gold", "kho báu", "gold coins", "đống vàng", "pile of gold")):
        subject, hero_prop = "chest", "treasure_chest"
    elif any(k in text for k in ("cá voi", "whale", "giant whale", "sky whale", "cá voi bay", "cá voi khổng lồ")):
        # Fidelity Round 2: the whale BEFORE island/ship — F3 S10 names
        # both the sky whale and the floating islands; the whale is the
        # subject. Placed after chest so a treasure cue still wins first.
        subject, hero_prop = "whale", "whale"
    elif any(k in text for k in ("khinh khí cầu", "airship", "steam balloon", "zeppelin", "blimp", "balloon ship", "khinh khí cầu hơi nước")):
        # Fidelity Round 2: the airship BEFORE pointing — F3/F5 S04 are
        # pointing shots AT an airship; the airship is what is pointed at.
        subject, hero_prop = "airship", "airship"
    elif any(k in text for k in ("mái vòm", "glass dome", "crystal dome", "vòm pha lê", "vòm kính", "vòm thủy tinh", "sunken dome")):
        # Fidelity Round 2: a dome requires "vòm"/"dome" — bare "pha lê"
        # alone (crystal architecture) must NOT summon a hero.
        subject, hero_prop = "dome", "sunken_dome"
    elif any(k in text for k in ("đảo bay", "hòn đảo bay", "quần đảo bay", "floating island", "floating islands", "island in the sky", "đảo lơ lửng", "đảo nổi trên mây")):
        # Fidelity Round 2: a FLYING island is its own hero, not the
        # beach island_wide. Walking (earlier branch) still wins for
        # F3 S06 "đi bộ trên đảo bay".
        subject, hero_prop = "floating_island", "floating_island"
    elif any(k in text for k in ("tổ khủng long", "dinosaur nest", "khủng long nest")):
        # Fidelity Round 2: nest BEFORE egg — F4 S04 names both the nest
        # and its three eggs; the nest is the subject. Strict keywords so
        # F4 S09 ("tổ rơm" only) still falls through to the egg rule.
        subject, hero_prop = "nest", "dino_nest"
    elif any(k in text for k in ("trứng khủng long", "dinosaur egg", "quả trứng", "giant egg", "trứng phát sáng")):
        subject, hero_prop = "egg", "dino_egg"
    elif any(k in text for k in ("ngọc trai", "pearl", "giant pearl", "viên ngọc trai")):
        subject, hero_prop = "pearl", "pearl"
    elif any(k in text for k in ("ngọc gió", "wind jewel", "jewel of wind", "viên ngọc gió")):
        subject, hero_prop = "jewel", "wind_jewel"
    elif any(k in text for k in ("ngọc đồng hồ", "clockwork jewel", "brass jewel", "ngọc bánh răng")):
        subject, hero_prop = "jewel", "clockwork_jewel"
    elif any(k in text for k in ("người máy đồng hồ", "clockwork robot", "robot đồng hồ", "robot hơi nước", "steam robot", "brass robot")):
        # Fidelity Round 2: the clockwork robot BEFORE face — F5 S03 is
        # a robot-face macro; the robot itself is the subject.
        subject, hero_prop = "robot", "clockwork_robot"
    elif any(k in text for k in ("hòn đảo", "đảo hoang", "đảo nhỏ", "trên đảo", "ra đảo", "island", "on the island")):
        # NOTE: bare "đảo" is deliberately NOT a keyword — "chao đảo"
        # (rocking) would false-match it and steal ghost-ship shots.
        subject, hero_prop = "island", "skull_island" if any(k in text for k in ("sọ", "skull", "đầu lâu")) else "island_wide"
    elif any(k in text for k in ("tàu ma", "ghost ship", "pirate ship", "con tàu", "battered ship", "ruined ship", "ship ")):
        subject, hero_prop = "ship", "ghost_ship"
    elif any(k in text for k in ("bia đá", "stone tablet", "curse tablet", "lời nguyền", "curse stone", "cursed tablet")):
        subject, hero_prop = "stone", "curse_tablet"
    elif any(k in text for k in ("chỉ về", "chỉ tay", "points toward", "pointing")) or ("tay" in text and "chỉ" in text):
        # Phase 7: pointing BEFORE face — S04 names the captain ("thuyền
        # trưởng" would win as face). No hero prop: the pointing gesture
        # itself is the subject, do not force a face hero.
        subject, hero_prop = "pointing", None
    elif any(k in text for k in ("thuyền trưởng", "captain", "cướp biển", "pirate")):
        # The captain_face hero is a pirate captain. A generic close-up of
        # an explorer / astronaut / knight face is NOT a captain.
        subject, hero_prop = "face", "captain_face"
    elif any(k in text for k in ("cận mặt", "khuôn mặt", "gương mặt", "close-up face", "face close-up")):
        subject, hero_prop = "face", None
    elif any(k in text for k in ("mắt", "eye", "eyes")):
        if _creature_eyes or not _human_owner:
            subject, hero_prop = "eyes", "glowing_eyes"
        else:
            subject, hero_prop = "eyes", None

    # Framing: parsed shot_type wins; keywords only refine macro/top-down/low.
    small_prop = hero_prop in ("torn_map", "bone_hand_lock", "spike_trap", "curse_tablet", "glowing_eyes", "time_crystal", "fire_crystal", "wind_jewel", "clockwork_jewel", "pearl", "dino_egg")
    if shot in ("bird_eye_down", "high_angle") or any(k in text for k in ("từ trên cao", "nhìn xuống", "bird", "overhead", "top-down", "top down", "aerial", "tít trên cao")):
        framing = "top_down"
    elif shot in ("worm_eye_up", "low_angle") or any(k in text for k in ("sát đất", "ngước lên", "low angle", "low-angle", "worm")):
        framing = "low_angle"
    elif shot == "over_the_shoulder":
        framing = "ots"
    elif shot == "silhouette_backlit":
        framing = "silhouette"
    elif shot in ("rule_thirds_left", "rule_thirds_right"):
        framing = "thirds"
    elif shot == "extreme_closeup" or any(k in text for k in ("macro", "zoom vết", "zoom sát")):
        framing = "macro"
    elif shot == "closeup":
        framing = "macro" if small_prop else "closeup"
    elif any(k in text for k in ("cận", "close-up", "closeup", "zoom")):
        framing = "macro" if small_prop else "closeup"
    elif shot == "wide":
        framing = "wide"
    else:
        framing = "medium"

    if any(k in text for k in ("bão", "giông", "storm", "sấm sét", "thunderstorm")):
        mood = "storm"
    elif any(k in text for k in ("sương", "fog", "mist", "mù dày", "haze")):
        mood = "fog"
    elif any(k in text for k in ("ngược sáng", "backlit", "silhouette")):
        mood = "backlit"
    elif any(k in text for k in ("tối", "đáy biển", "dark", "đêm", "night")):
        mood = "dark"
    elif any(k in text for k in ("hoàng hôn", "sunset", "golden")):
        mood = "golden"
    else:
        mood = "neutral"

    fx: list[str] = []
    if any(k in text for k in ("rung", "shake", "rung chấn", "rung mạnh")):
        fx.append("shake")
    if any(k in text for k in ("chớp", "flash", "sét", "lightning")):
        fx.append("flash")
    if any(k in text for k in ("zoom", "phóng", "lùi xa", "kéo lùi", "double punch")):
        fx.append("zoom")
    if any(k in text for k in ("whip-pan", "whip pan", "lia máy", "pan ")):
        fx.append("pan")
    if any(k in text for k in ("sương", "fog", "mist", "mù dày")):
        fx.append("fog")
    if any(k in text for k in ("parallax", "chao đảo", "rocking")):
        fx.append("parallax")
    # Phase 8 full-frame fx overlays: emitted here from the cue text so the
    # renderer can draw them even when the shot has no object hero (smoke /
    # collapse subjects), and alongside a hero (burning map, green glow).
    if any(k in text for k in ("khói", "smoke", "bốc khói", "luồng khói")) and not _breath_only:
        fx.append("black_smoke")
    if any(k in text for k in ("sụp đổ", "collapse", "collapsing", "crumbling", "đổ sập", "sập đổ", "vỡ ra", "vỡ vụn", "breaking apart", "breaks apart", "nứt ra", "vỡ thành")):
        fx.append("collapse")
    # NOTE: bare "ash" is NOT a keyword — "flash" would false-match it.
    if any(k in text for k in ("cháy", "burn", "tro tàn", "đốt cháy", " ash", "ashes")):
        fx.append("burn_ash")
    if any(k in text for k in ("ánh sáng xanh", "green light", "emerald", "ánh sáng ngọc", "green glow", "ánh sáng lục")):
        fx.append("green_glow")

    return {"subject": subject, "framing": framing, "mood": mood, "hero_prop": hero_prop, "fx": fx}


# ── Golden-shot vocabulary map (R6 §9) ──────────────────────────────
# The Earth S02 golden example uses TARGET vocabulary. R6-D added
# the movement / physics / light / fx golden values as validated
# enums (statuses EXISTS_AS_NEW_* below); the two MAPS_TO values
# (fly_forward_east, crash_zoom_in) are STILL not enums and are
# still rejected by validate_shot_spec — they are repaired only
# through GOLDEN_SHOT_SPEC_REPAIRS (explicit plan/@action repair),
# never by guessing from narration/prose. A golden string that is
# now an enum is validated, NOT yet rendered: its implementation
# status lives in SHOT_SPEC_FX_IMPLEMENTATION / the evidence text
# of its entry. Format: golden value -> (code value or None,
# status, evidence).
GOLDEN_VALUE_MAP = {
    "fly_forward_east": (
        "fly_sky",
        "MAPS_TO",
        "ANIM_PRESETS preset; pose family locomotion_fast in "
        "character_director._ACTION_POSE_FAMILIES; eastward = facing "
        "side_right + x 0.30->0.85; horizontal body is rig keyframe "
        "data, no spec field.",
    ),
    "violent_impact": (
        "violent_impact",
        "EXISTS_AS_NEW_ENUM",
        "R6-D: added to WORLD_PHYSICS (script_gen.py) as a validated "
        "shot_spec.physics value. NOT silently equivalent to "
        "heavy_crash: cartoon_engine._apply_world_physics_overlay "
        "has no violent_impact branch, so its on-screen behaviour "
        "is owned by stream B/C. The plan-text path (violent impact "
        "wording -> heavy_crash world_physics) is a separate, "
        "pre-existing mapping and is unchanged.",
    ),
    "whip_pan_right": (
        "whip_pan_right",
        "EXISTS_AS_NEW_MOVEMENT",
        "R6-D: added to CAMERA_MOTIONS (script_gen.py) as a validated "
        "shot_spec.camera.movement value; it also exists as a "
        "transition value (tr_rot). Behaviour is the recorded "
        "compose pan_right + shake (CAMERA_MOTION_COMPOSITES), "
        "implemented by stream B/C in cartoon_engine — NOT "
        "equivalent to plain pan_right. The R5-E decision to drop "
        "whip pan and keep crash_zoom_in for a single camera_motion "
        "is superseded for shot_spec (which can carry the movement "
        "enum); the scene-level camera_motion/transition fields "
        "keep their existing behaviour.",
    ),
    "crash_zoom_in": (
        "zoom_in_fast",
        "MAPS_TO",
        "CAMERA_MOTIONS value, labelled 'Crash Zoom' "
        "(CAMERA_MOTION_LABELS).",
    ),
    "amber_panic": (
        "amber_panic",
        "EXISTS_AS_PALETTE + NEW_SPEC_LIGHT",
        "Palette enum value (SHOT_SPEC_PALETTES). R6-D: also added "
        "to SHOT_SPEC_LIGHTS as a validated shot_spec.theme.light "
        "value. It is NOT in LIGHTING_MOODS (svg_vector_engine.py, "
        "owned by another stream): the render light lookup falls "
        "back until stream B/C adds it there. NEVER silently "
        "substituted by red_emergency (red, not amber).",
    ),
    "amber_warning_strobe": (
        "amber_warning_strobe",
        "EXISTS_AS_SPEC_LIGHT",
        "R6-D: added to SHOT_SPEC_LIGHTS as a validated "
        "shot_spec.theme.light value ('harsh amber warning strobe "
        "from the right'). It is NOT in LIGHTING_MOODS "
        "(svg_vector_engine.py, owned by another stream): the "
        "pipeline's default day_sunny fill is recorded as a "
        "default, never as the golden light, until stream B/C "
        "implements the strobe. Do NOT silently substitute "
        "red_emergency or golden_sunset.",
    ),
    "speed_lines": (
        "speed_lines",
        "EXISTS_AS_SPEC_FX",
        "R6-D: added to SHOT_SPEC_FX as a validated shot_spec fx[] "
        "value. The stickman_rig fx vocabulary already has "
        "speed_lines / speed_lines_up / speed_lines_fall (rig fx, "
        "separate vocabulary); the spec-fx fragment implementation "
        "in svg_vector_engine._fx_fragment is owned by stream B/C "
        "(see SHOT_SPEC_FX_IMPLEMENTATION). Enum validated, "
        "fragment pending — never treated as already drawn.",
    ),
    "impact_shake": (
        "impact_shake",
        "EXISTS_AS_SPEC_FX",
        "R6-D: added to SHOT_SPEC_FX as a validated shot_spec fx[] "
        "value. Closest in code: camera_motion 'shake' + camera_fx "
        "'impact_flash' — neither IS impact_shake. The spec-fx "
        "fragment implementation is owned by stream B/C (see "
        "SHOT_SPEC_FX_IMPLEMENTATION). Enum validated, fragment "
        "pending — never treated as already drawn.",
    ),
    "motion_blur_background": (
        "motion_blur_background",
        "EXISTS_AS_SPEC_FX",
        "R6-D: added to SHOT_SPEC_FX as a validated shot_spec fx[] "
        "value. Only a GaussianBlur implementation detail exists "
        "in cartoon_engine; no motion-blur enum value existed. "
        "The spec-fx implementation is owned by stream B/C (see "
        "SHOT_SPEC_FX_IMPLEMENTATION). Enum validated, fragment "
        "pending — never treated as already drawn.",
    ),
    "shocked": (
        "shocked (brow_mode)",
        "EXISTS_AS_BROW_MODE",
        "stickman_rig brow_mode set: neutral|shocked|worried|angry|"
        "happy. Spec expression enum candidate; R6 to confirm.",
    ),
    "rule_thirds_left": ("rule_thirds_left", "EXISTS", "SHOT_TYPES value."),
    "prop_none_golden": (
        "no rig attachment / hand_dynamic",
        "MAPS_TO (different sense)",
        "Golden 'prop: none' means NO HELD PROP (debris stays as "
        "scene objects). It is NOT the R5-E bare 'prop:none' "
        "directive (S01), which suppresses overlays/GFX.",
    ),
}


def golden_value_status(value: str) -> tuple[Optional[str], str, str]:
    """(code value, status, evidence) for one golden vocabulary value."""
    return GOLDEN_VALUE_MAP.get(str(value), (None, "UNKNOWN_GOLDEN_VALUE", "not in the golden map"))


# ── Golden -> code repairs for shot_spec (R6-D) ─────────────────────
# Explicit, table-driven repairs for the golden values that are NOT
# enums (MAPS_TO in GOLDEN_VALUE_MAP). A repair is applied ONLY by
# an explicit caller in the plan/@action repair path
# (repair_golden_shot_spec_values) — validate_shot_spec NEVER
# rewrites a value; it flags the raw golden string and names the
# repair in the issue text, so a silent equivalence is impossible.
# No repair here reads narration, title or prose: the caller must
# already hold a spec whose values came from the camera plan /
# @action / LLM JSON. Values that R6-D added as enums
# (violent_impact, whip_pan_right, amber lights, golden fx) need
# NO repair and are deliberately absent from this table.
# Field keys use the dotted shot_spec field names from
# validate_shot_spec's issue strings.
GOLDEN_SHOT_SPEC_REPAIRS: dict[str, dict[str, str]] = {
    "character.action": {"fly_forward_east": "fly_sky"},
    # crash_zoom_in is a LABEL-level equivalence only
    # (zoom_in_fast carries the "Crash Zoom" label in
    # CAMERA_MOTION_LABELS); speed/behaviour parity is a probe
    # question for stream B/C, not a claim made here.
    "camera.movement": {"crash_zoom_in": "zoom_in_fast"},
}


def repair_golden_shot_spec_values(spec: dict) -> tuple[dict, list[str]]:
    """Return (repaired_spec_copy, repair_notes) for one shot_spec.

    Pure: the input dict is never mutated. Only the exact golden
    strings in GOLDEN_SHOT_SPEC_REPAIRS are replaced, in the exact
    fields listed there; every other value is copied unchanged.
    A repair note names field, golden value and code value. An
    empty note list means nothing was repaired (the spec may
    still be invalid for other reasons — this function does not
    validate). Callers in the plan/@action repair path own the
    decision to use the repaired spec; narration/prose must never
    be the reason a repair is applied.
    """
    if not isinstance(spec, dict):
        return spec, []
    out = copy.deepcopy(spec)
    notes: list[str] = []
    action_repairs = GOLDEN_SHOT_SPEC_REPAIRS.get("character.action", {})
    ch = out.get("character")
    if isinstance(ch, dict) and str(ch.get("action") or "") in action_repairs:
        golden = str(ch["action"])
        ch["action"] = action_repairs[golden]
        notes.append(f"character.action: {golden} -> {ch['action']} (golden repair)")
    movement_repairs = GOLDEN_SHOT_SPEC_REPAIRS.get("camera.movement", {})
    cam = out.get("camera")
    if isinstance(cam, dict) and str(cam.get("movement") or "") in movement_repairs:
        golden = str(cam["movement"])
        cam["movement"] = movement_repairs[golden]
        notes.append(f"camera.movement: {golden} -> {cam['movement']} (golden repair, label-level equivalence)")
    return out, notes


def _extract_action_coords(action_text: str) -> dict:
    """Explicit x/y numbers written in an @action line.

    The storyboard prompt's choreography rule already writes
    positions as 'from x 0.22 to x 0.78' / 'y 0.26->0.76' style.
    First x -> stickman_x, second x -> stickman_end_x; same for y.
    Clamped to the 0.15-0.85 field contract. Explicit numbers win
    over choreography defaults (they are the plan's own numbers).
    """
    out: dict = {}
    xs = [float(m.group(1)) for m in re.finditer(r"\bx\s*[=: ]\s*(0\.\d+|1\.0)\b", str(action_text or ""), flags=re.IGNORECASE)]
    ys = [float(m.group(1)) for m in re.finditer(r"\by\s*[=: ]\s*(0\.\d+|1\.0)\b", str(action_text or ""), flags=re.IGNORECASE)]
    if xs:
        out["stickman_x"] = max(0.15, min(0.85, xs[0]))
    if len(xs) > 1:
        out["stickman_end_x"] = max(0.15, min(0.85, xs[1]))
    if ys:
        out["stickman_y"] = max(0.15, min(0.85, ys[0]))
    if len(ys) > 1:
        out["stickman_end_y"] = max(0.15, min(0.85, ys[1]))
    return out


# Machine-readable per-shot spec: the ONLY source of truth for drawing.
# `narration` is spoken-only and is NEVER read here. Every enum below
# is copied from existing code — nothing invented. Values with no
# counterpart in code are recorded as "chưa có" (see validate notes):
#  - character.action verb enum: ANIM_PRESETS keys in
#    modules/stickman_rig.py (via STICKMAN_ANIMS + "none"), 50 values.
#  - camera.framing: SHOT_TYPES; camera.movement: CAMERA_MOTIONS;
#    theme.family: WORLD_THEMES; physics: WORLD_PHYSICS (all above).
#  - theme.light keys: LIGHTING_MOODS in modules/svg_vector_engine.py.
#  - theme.palette: color_palette values in the storyboard prompt /
#    cinema_arc in _apply_continuity_rules (cyber_magenta: arc only).
#  - fx: camera_fx values in auto_direct_cameras / generate_storyboard
#    plus "none" (the code-wide no-value token).
#  - character.facing: facing values validated in generate_storyboard
#    ("auto" = unset, as in code).
#  - objects.layer: scene_objects layer values in the storyboard
#    prompt (foreground/midground/background/sky).
#  - objects.slot: focal-prop slots in generate_storyboard, or an
#    {"x","y"} normalised-coordinate dict (solver system in code).
#  - character.expression: CHƯA CÓ enum riêng trong code — only
#    eye_state values ("bloodshot", "eye_bags", "closed_tight") set in
#    parse_director_cues_from_script. Any other expression value is
#    flagged and stripped, never guessed.
#  - camera.zoom (number): CHƯA CÓ field số riêng trong code (zoom
#    only lives inside solver metrics). None is always accepted and
#    never flagged; a supplied number is accepted as-is.
SHOT_SPEC_LAYERS = ("foreground", "midground", "background", "sky")
SHOT_SPEC_SLOTS = (
    "left_floor", "right_floor", "center_back",
    "back_wall_left", "back_wall_right", "ceiling_center",
)
SHOT_SPEC_PALETTES = (
    "midnight_indigo", "crimson_noir", "frost_cyan", "shadow_violet",
    "amber_panic", "pitch_black_red", "emerald_toxic", "golden_cinema",
    "cyber_magenta",
)
SHOT_SPEC_EXPRESSIONS = (
    # eye_state values set in parse_director_cues_from_script, plus
    # the brow_mode vocabulary in modules/stickman_rig.py
    # ("neutral | shocked | worried | angry | happy"). No dedicated
    # expression enum exists in code (R5-B §4); R6 must confirm
    # which vocabulary the spec field means.
    "bloodshot", "eye_bags", "closed_tight",
    "neutral", "shocked", "worried", "angry", "happy",
)
SHOT_SPEC_FX = (
    "impact_flash", "radial_burst", "vignette_focus", "rgb_glitch",
    "cinema_bars", "auto", "none",
    # R6-D golden fx enums (validated here only). Their fragment
    # implementations live in svg_vector_engine._fx_fragment
    # (owned by stream B/C) — see SHOT_SPEC_FX_IMPLEMENTATION.
    # speed_lines ALSO exists as a separate rig-fx vocabulary in
    # stickman_rig; spec fx[] means the scene-level fx enum here.
    "speed_lines", "impact_shake", "motion_blur_background",
)

# R6-D: implementation status of every SHOT_SPEC_FX value that is
# not yet drawn by svg_vector_engine._fx_fragment. Status values:
# "implemented" (fragment token exists), "rig_only" (only the
# stickman_rig fx vocabulary has it), "compose_exists" (its
# pieces exist as camera_motion/camera_fx, the combined spec fx
# does not), "pending" (no implementation anywhere). This table
# is the anti-silent-equivalence record: a validated fx enum is
# never evidence that the effect appears on screen. The contract
# (shot_contract._check_shot_spec_fx_pending) flags pending fx
# until the composer records them as applied; stream B/C owns
# the fragments and must update this table when they land.
SHOT_SPEC_FX_IMPLEMENTATION = {
    "impact_flash": ("implemented", "svg_vector_engine._fx_fragment via camera_fx"),
    "radial_burst": ("implemented", "cartoon_engine lens fx"),
    "vignette_focus": ("implemented", "cartoon_engine lens fx"),
    "rgb_glitch": ("implemented", "cartoon_engine lens fx"),
    "cinema_bars": ("implemented", "cartoon_engine lens fx"),
    # DRAWPATH-INT (integration fix 1): stream B implemented all
    # three on the draw path — speed_lines via
    # cartoon_engine._apply_speed_lines_overlay +
    # svg_vector_engine.streak_overlay_svg/_scene_wants_speed_lines;
    # impact_shake via cartoon_engine._shot_spec_impact_shake wired
    # into the crop/lens pipeline + flash half; motion_blur_background
    # via cartoon_engine._apply_motion_blur_background (directional
    # background smear, wired in render_bg_layer paths). Statuses
    # updated from B's evidence only; GOLDEN_VALUE_MAP untouched.
    # NOTE: shot_contract._SHOT_SPEC_FX_PENDING still lists the
    # three (stdlib-only duplicate, "keep in sync" comment) and its
    # flag clears only when a composer record claims applied_fx,
    # which no writer emits — left as a recorded gap, not silently
    # redefined here.
    "speed_lines": ("implemented", "cartoon_engine._apply_speed_lines_overlay + svg_vector_engine.streak_overlay_svg/_scene_wants_speed_lines (DRAWPATH-B)"),
    "impact_shake": ("implemented", "cartoon_engine._shot_spec_impact_shake + crop/lens impact_shake/impact_flash_on_shake wiring (DRAWPATH-B)"),
    "motion_blur_background": ("implemented", "cartoon_engine._apply_motion_blur_background directional smear in render_bg_layer paths (DRAWPATH-B)"),
}
SHOT_SPEC_FACINGS = ("front", "side_right", "side_left", "back_ots", "silhouette", "auto")
SHOT_SPEC_LIGHTS = (
    "auto", "day_sunny", "morning_sun", "golden_sunset", "starry_night",
    "3am_dark", "backlit_nightmare", "cyber_neon", "storm_overcast",
    "red_emergency",
    # R6-D golden light enums (validated here only). Neither value
    # exists in LIGHTING_MOODS (modules/svg_vector_engine.py, owned
    # by stream B/C): until B/C adds them there, the render light
    # lookup falls back to its keyword/theme default and the spec
    # light is NOT what the frame shows. NEVER substitute
    # red_emergency for amber_panic (red, not amber).
    "amber_panic", "amber_warning_strobe",
)
# Draw-order weights by layer (ordering only; the depth solver in
# vòng 6 owns real depth scaling).
SHOT_SPEC_LAYER_DEPTH = {"sky": 0.1, "background": 0.3, "midground": 0.6, "foreground": 0.9}

# §1b richness floor (chốt, theo cấu trúc 5 lớp đã quan sát live):
# foreground ≥3, midground ≥3 vật cụ thể có slot + scale; background
# ≥1 vật có depth; LIGHT + PALETTE phải đủ. Không hạ sàn nếu chưa có
# bằng chứng. The floor locks the CURRENT rich format: it only runs
# on structured descriptions carrying FOREGROUND:/MIDGROUND:/
# BACKGROUND: markers. Unstructured legacy prose is not judged here
# (R6 composer scope) — and no default object is ever invented to
# pad a thin description.
RICHNESS_FLOOR = {"foreground": 3, "midground": 3, "background": 1}


def _norm_bg_name(text: str) -> str:
    """Normalise a bg chunk / asset name for segment-text matching."""
    t = str(text or "").lower().replace("_", " ").replace("-", " ")
    t = re.sub(r"[^a-z0-9à-ỹ ]", " ", t)
    t = re.sub(r"^(a|an|the)\s+", "", t.strip())
    return re.sub(r"\s+", " ", t).strip()


def _parse_bg_segments(bg_description: str) -> dict[str, str]:
    """Split a structured bg_description into its 5 segment texts.

    Same markers the storyboard prompt mandates
    (FOREGROUND:/MIDGROUND:/BACKGROUND:/LIGHT:/PALETTE:). Returns
    {} when no marker is present (unstructured prose).
    """
    text = str(bg_description or "")
    markers = [(m.group(1).lower(), m.start(), m.end())
               for m in re.finditer(r"(FOREGROUND|MIDGROUND|BACKGROUND|LIGHT|PALETTE)\s*:", text, flags=re.IGNORECASE)]
    if not markers:
        return {}
    segs: dict[str, str] = {}
    for i, (name, _s, e) in enumerate(markers):
        end = markers[i + 1][1] if i + 1 < len(markers) else len(text)
        segs[name] = text[e:end].strip(" .,\n")
    return segs


def _bg_segment_chunks(segment_text: str) -> list[str]:
    """Comma/and-separated object chunks of one segment."""
    out: list[str] = []
    for chunk in re.split(r"[,;]", str(segment_text or "")):
        for sub in re.split(r"\s+and\s+", chunk, flags=re.IGNORECASE):
            cleaned = _norm_bg_name(sub)
            if len(cleaned) >= 3:
                out.append(cleaned)
    return out


def richness_issues(spec: dict, bg_description: str, *, skip_object_checks: bool = False) -> list[str]:
    """§1b richness floor, as corrected by the R5-C note (§1b addendum).

    The floor lives ONLY on the declared ``objects[]`` of the spec
    (contract check (k) semantics): per-layer counts of concrete
    objects (slot + scale present) vs RICHNESS_FLOOR. Prose is
    NEVER counted: measuring the floor on bg_description chunks
    (extract_bg_objects) scored 0/50, including 8/8 MATCH shots
    (R5-C) — chunk counting and the "asset not named in prose"
    check are REJECTED and must not be implemented here (theme
    ambient assets are legitimately unnamed in prose). The only
    prose-side check is (l): LIGHT/PALETTE segments present and
    non-generic, plus the spec theme's palette/light filled — and
    (l) runs ONLY when the description states all three spatial
    layers. Returns issue strings; [] when the description is
    unstructured (no segment markers) or the floor is met. Repair
    is NOT done here: a camera plan cannot supply missing
    background objects, so thin specs are flagged for needs_review
    by the caller — never padded with default objects.
    """
    issues: list[str] = []
    if not isinstance(spec, dict):
        return ["shot_spec: not an object (richness unchecked)"]
    segs = _parse_bg_segments(bg_description)
    if not segs:
        return []
    # (l) LIGHT/PALETTE — only when all three spatial layers stated.
    if all(layer in segs for layer in ("foreground", "midground", "background")):
        light_txt = _norm_bg_name(segs.get("light", ""))
        if "light" not in segs or not light_txt or light_txt in ("none", "auto", "default", "generic"):
            issues.append("bg_description.light: missing or generic")
        pal_txt = _norm_bg_name(segs.get("palette", ""))
        pal_items = [p.strip() for p in str(segs.get("palette", "")).split(",") if p.strip()]
        if "palette" not in segs or (len(pal_items) < 2 and len(pal_txt.split()) < 3) or pal_txt in ("none", "auto", "default", "generic"):
            issues.append("bg_description.palette: missing or generic")
        theme = spec.get("theme") if isinstance(spec.get("theme"), dict) else {}
        if theme.get("palette") is None:
            issues.append("shot_spec.theme.palette: missing (LIGHT/PALETTE must be filled)")
        if theme.get("light") is None:
            issues.append("shot_spec.theme.light: missing (LIGHT/PALETTE must be filled)")
    if skip_object_checks:
        return issues
    # (k) floor on declared objects[] only. No prose chunk counts,
    # no asset-naming checks (R5-C rejected).
    objs = spec.get("objects") if isinstance(spec.get("objects"), list) else []
    by_layer: dict[str, list[dict]] = {}
    for o in objs:
        if isinstance(o, dict):
            by_layer.setdefault(str(o.get("layer") or "midground"), []).append(o)
    for layer, floor in RICHNESS_FLOOR.items():
        placed = [o for o in by_layer.get(layer, [])
                  if o.get("slot") is not None and isinstance(o.get("scale"), (int, float))]
        if len(placed) < floor:
            issues.append(f"shot_spec.objects[{layer}]: only {len(placed)} concrete object(s) with slot+scale, floor is {floor}")
    return issues


# ── Cinematic scale (§10, user chốt 21:18) ──────────────────────────
# "Đủ vật" (§1b) is the floor, not the goal. A shot carries the four
# cinematic qualities of the golden S02 — depth, motion, light,
# scale — only when the SPEC FIELDS say so. This checker is
# field-only (no prose, no narration): it flags, never repairs,
# except that the plan-path builder assigns depth-graded scales
# (see _shot_spec_objects_from_scene_objects). Proof of the
# qualities on screen is render + eye scoring only (§8b/§10);
# this gate only guarantees the spec carries them.
def cinematic_issues(spec: dict, *, skip_object_checks: bool = False) -> list[str]:
    """Field-level cinematic-quality gate (§10). Returns issue strings.

    Depth: foreground/midground/background all present, depths
    ordered by layer. Motion: character displacement, a camera
    movement, or fx — at least one, from fields only. Light: an
    explicit LIGHTING_MOODS value (never auto/missing). Scale: the
    primary object is the largest, and non-primary scales grow
    with depth. Object checks are skipped when a plan cleared the
    objects (prop:none/gfx:none) — depth/scale cannot be carried
    by objects that must not exist.
    """
    issues: list[str] = []
    if not isinstance(spec, dict):
        return ["cinematic: shot_spec missing"]
    objs = [o for o in (spec.get("objects") or []) if isinstance(o, dict)]
    if objs and not skip_object_checks:
        tiers = {}
        for o in objs:
            tiers.setdefault(str(o.get("layer")), []).append(o)
        present = [t for t in ("foreground", "midground", "background") if t in tiers]
        if len(present) < 3:
            issues.append(f"cinematic: depth: only {len(present)} of foreground/midground/background layers present ({','.join(present) or 'none'})")
        else:
            depths = {t: [float(o.get("depth")) for o in tiers[t] if isinstance(o.get("depth"), (int, float))] for t in present}
            if depths.get("background") and depths.get("midground") and max(depths["background"]) >= min(depths["midground"]):
                issues.append("cinematic: depth: background depth not behind midground depth")
            if depths.get("midground") and depths.get("foreground") and max(depths["midground"]) >= min(depths["foreground"]):
                issues.append("cinematic: depth: midground depth not behind foreground depth")
        primaries = [o for o in objs if o.get("primary") is True]
        if len(primaries) == 1:
            scales = [(float(o.get("scale")), o) for o in objs if isinstance(o.get("scale"), (int, float))]
            if scales and float(primaries[0].get("scale") or 0) < max(s for s, _ in scales):
                issues.append("cinematic: scale: primary object is not the largest object")
            rest = sorted(
                ((float(o.get("depth")), float(o.get("scale"))) for o in objs
                 if o.get("primary") is not True and isinstance(o.get("depth"), (int, float)) and isinstance(o.get("scale"), (int, float))),
            )
            for (d0, s0), (d1, s1) in zip(rest, rest[1:]):
                if d1 > d0 + 1e-9 and s1 + 1e-9 < s0:
                    issues.append("cinematic: scale: scale does not grow with depth")
                    break
    ch = spec.get("character") if isinstance(spec.get("character"), dict) else {}
    cam = spec.get("camera") if isinstance(spec.get("camera"), dict) else {}
    displaced = all(isinstance(ch.get(k), (int, float)) for k in ("start_x", "start_y", "end_x", "end_y")) and (
        (ch.get("start_x"), ch.get("start_y")) != (ch.get("end_x"), ch.get("end_y")))
    has_movement = str(cam.get("movement") or "") in CAMERA_MOTIONS
    has_fx = bool(spec.get("fx"))
    if not (displaced or has_movement or has_fx):
        issues.append("cinematic: motion: no motion evidence (character displacement, camera movement, or fx)")
    theme = spec.get("theme") if isinstance(spec.get("theme"), dict) else {}
    light = theme.get("light")
    if light is None or str(light) == "auto":
        issues.append("cinematic: light: no explicit LIGHT value (auto/missing)")
    return issues


def _match_primary_from_plan_hero(objs: list[dict], hero_prop: str) -> None:
    """§8 repair (preserve, never invent): if no object carries
    `primary` yet, the plan block's parsed hero prop (shot_intent,
    itself parsed from the plan block — never narration) may name
    exactly one of the objects; that object becomes primary.
    With no hero match, primary stays unset and validation flags
    the shot for needs_review."""
    if not objs or any(o.get("primary") is True for o in objs if isinstance(o, dict)):
        return
    hero = _norm_bg_name(hero_prop)
    if not hero:
        return
    matches = [o for o in objs if isinstance(o, dict) and _norm_bg_name(o.get("asset") or "") == hero]
    if len(matches) == 1:
        matches[0]["primary"] = True


def _shot_spec_flag(scene: dict, issues: list[str]) -> None:
    """Record unrepairable shot_spec issues without rewriting scene fields.

    Issues live in ``scene["_shot_spec_issues"]`` (deduped, ordered) and
    set ``needs_review``. They are NEVER written to ``review_reasons``
    here: build_scene_svg appends gate/drop reasons to an EXISTING
    review_reasons list during rendering, so creating that list
    mid-pipeline would make rendering mutate its input scene (phase8
    no-mutation pin). _materialize_shot_spec_flags — called once, at
    the flagging choke point at the end of generate_storyboard —
    is the sole writer of these issues into review_reasons.
    """
    if not issues:
        return
    scene["needs_review"] = True
    existing = scene.get("_shot_spec_issues")
    if not isinstance(existing, list):
        existing = []
        scene["_shot_spec_issues"] = existing
    for iss in issues:
        if iss not in existing:
            existing.append(iss)


def _materialize_shot_spec_flags(scenes: list[dict]) -> None:
    """Copy collected _shot_spec_issues into review_reasons (once).

    Called at the end of generate_storyboard, right before the shot
    contract pass. Idempotent: re-running appends nothing twice.
    _shot_spec_issues stays in place as the audit trail.
    """
    for scene in scenes:
        issues = scene.get("_shot_spec_issues")
        if not issues:
            continue
        scene["needs_review"] = True
        reasons = scene.get("review_reasons")
        if not isinstance(reasons, list):
            reasons = []
            scene["review_reasons"] = reasons
        for iss in issues:
            if iss not in reasons:
                reasons.append(iss)


def validate_shot_spec(spec) -> tuple[Optional[dict], list[str]]:
    """Validate one shot_spec dict against enums copied from code.

    Returns (spec, issues). Invalid enum values are KEPT (never
    silently guessed) and named in `issues`; the only sanitisation
    is an unknown `character.expression`, which is stripped because
    no expression enum exists in code. A non-dict spec returns
    (None, [issue]). Prose fields (narration/title/bg_description)
    are never read here.
    """
    issues: list[str] = []
    if not isinstance(spec, dict):
        return None, ["shot_spec: not an object"]
    out = dict(spec)

    # objects[]
    objs = spec.get("objects")
    if objs is None:
        out["objects"] = []
        issues.append("shot_spec.objects: missing")
    elif not isinstance(objs, list):
        out["objects"] = []
        issues.append("shot_spec.objects: not a list")
    else:
        kept = []
        for i, o in enumerate(objs):
            if not isinstance(o, dict) or not str(o.get("asset") or "").strip():
                issues.append(f"shot_spec.objects[{i}].asset: missing")
                continue
            layer = str(o.get("layer") or "")
            if layer not in SHOT_SPEC_LAYERS:
                issues.append(f"shot_spec.objects[{i}].layer: {layer!r} not in {SHOT_SPEC_LAYERS}")
            slot = o.get("slot")
            if isinstance(slot, dict):
                if not all(isinstance(slot.get(k), (int, float)) for k in ("x", "y")):
                    issues.append(f"shot_spec.objects[{i}].slot: coordinate slot needs numeric x/y")
            elif slot is not None and str(slot) not in SHOT_SPEC_SLOTS:
                issues.append(f"shot_spec.objects[{i}].slot: {str(slot)!r} not a known slot")
            sc_val = o.get("scale")
            if sc_val is not None and (not isinstance(sc_val, (int, float)) or isinstance(sc_val, bool) or sc_val <= 0):
                issues.append(f"shot_spec.objects[{i}].scale: not a positive number")
            dep = o.get("depth")
            if dep is not None and (not isinstance(dep, (int, float)) or isinstance(dep, bool)):
                issues.append(f"shot_spec.objects[{i}].depth: not a number")
            # §8: the primary flag encodes the shot's main idea. It is
            # returned by the AI in JSON and validated here — it is
            # NEVER inferred from narration at draw time.
            if "primary" in o and not isinstance(o.get("primary"), bool):
                issues.append(f"shot_spec.objects[{i}].primary: not a boolean")
                o = dict(o)
                o["primary"] = False
            kept.append(dict(o))
        out["objects"] = kept
        if kept:
            n_primary = sum(1 for o in kept if o.get("primary") is True)
            if n_primary != 1:
                issues.append(f"shot_spec.objects: expected exactly 1 primary object, got {n_primary}")

    # character
    ch = spec.get("character")
    if not isinstance(ch, dict):
        out["character"] = {}
        issues.append("shot_spec.character: missing")
        ch = {}
    else:
        ch = dict(ch)
        out["character"] = ch
    act = str(ch.get("action") or "")
    valid_verbs = set(STICKMAN_ANIMS) | {"none"}
    if act and act not in valid_verbs:
        # R6-D: a golden action that is not a verb enum is flagged,
        # never rewritten here; the explicit repair (if any) is
        # named so the plan/@action repair path can apply it
        # audibly via repair_golden_shot_spec_values.
        _repair = GOLDEN_SHOT_SPEC_REPAIRS.get("character.action", {}).get(act)
        issues.append(
            f"shot_spec.character.action: {act!r} not a closed verb enum value"
            + (f"; golden repair: {act} -> {_repair}" if _repair else "")
        )
    if not act:
        issues.append("shot_spec.character.action: missing")
    for k in ("start_x", "start_y", "end_x", "end_y"):
        v = ch.get(k)
        if v is not None and (not isinstance(v, (int, float)) or isinstance(v, bool) or not 0.0 <= v <= 1.0):
            issues.append(f"shot_spec.character.{k}: not in 0..1")
    facing = ch.get("facing")
    if facing is not None and str(facing) not in SHOT_SPEC_FACINGS:
        issues.append(f"shot_spec.character.facing: {str(facing)!r} not in {SHOT_SPEC_FACINGS}")
    expr = ch.get("expression")
    if expr is not None and str(expr) not in SHOT_SPEC_EXPRESSIONS:
        issues.append(f"shot_spec.character.expression: {str(expr)!r} has no enum in code (chưa có) — stripped")
        ch.pop("expression", None)

    # camera
    cam = spec.get("camera")
    if not isinstance(cam, dict):
        out["camera"] = {}
        issues.append("shot_spec.camera: missing")
        cam = {}
    else:
        cam = dict(cam)
        out["camera"] = cam
    framing = str(cam.get("framing") or "")
    if framing and framing not in SHOT_TYPES:
        issues.append(f"shot_spec.camera.framing: {framing!r} not in SHOT_TYPES")
    if not framing:
        issues.append("shot_spec.camera.framing: missing")
    movement = str(cam.get("movement") or "")
    if movement and movement not in CAMERA_MOTIONS:
        # R6-D: same pattern as the action branch — flag, never
        # rewrite; name the explicit golden repair (if any).
        _repair = GOLDEN_SHOT_SPEC_REPAIRS.get("camera.movement", {}).get(movement)
        issues.append(
            f"shot_spec.camera.movement: {movement!r} not in CAMERA_MOTIONS"
            + (f"; golden repair: {movement} -> {_repair} (label-level equivalence)" if _repair else "")
        )
    if not movement:
        issues.append("shot_spec.camera.movement: missing")
    zoom = cam.get("zoom")
    if zoom is not None and (not isinstance(zoom, (int, float)) or isinstance(zoom, bool)):
        issues.append("shot_spec.camera.zoom: not a number (zoom numeric: chưa có trong code)")

    # theme
    th = spec.get("theme")
    if not isinstance(th, dict):
        out["theme"] = {}
        issues.append("shot_spec.theme: missing")
        th = {}
    else:
        th = dict(th)
        out["theme"] = th
    fam = str(th.get("family") or "")
    if fam and fam not in WORLD_THEMES:
        issues.append(f"shot_spec.theme.family: {fam!r} not in WORLD_THEMES")
    if not fam:
        issues.append("shot_spec.theme.family: missing")
    pal = th.get("palette")
    if pal is not None and str(pal) not in SHOT_SPEC_PALETTES:
        issues.append(f"shot_spec.theme.palette: {str(pal)!r} not in palette enum")
    light = th.get("light")
    if light is not None and str(light) not in SHOT_SPEC_LIGHTS:
        issues.append(f"shot_spec.theme.light: {str(light)!r} not in LIGHTING_MOODS keys")

    # physics / fx
    phys = str(spec.get("physics") or "")
    if phys and phys not in WORLD_PHYSICS:
        issues.append(f"shot_spec.physics: {phys!r} not in WORLD_PHYSICS")
    if not phys:
        issues.append("shot_spec.physics: missing")
    fx = spec.get("fx")
    if fx is None:
        out["fx"] = []
        issues.append("shot_spec.fx: missing")
    elif not isinstance(fx, list):
        out["fx"] = []
        issues.append("shot_spec.fx: not a list")
    else:
        for i, f in enumerate(fx):
            if str(f) not in SHOT_SPEC_FX:
                issues.append(f"shot_spec.fx[{i}]: {str(f)!r} not in fx enum")
        out["fx"] = list(fx)
    return out, issues


def _shot_spec_objects_from_scene_objects(sc: dict) -> list[dict]:
    """Map the scene's existing scene_objects diagram to spec objects.

    Slot is the object's own normalised coordinates (solver system);
    depth is the layer draw-order weight; scale is GRADED BY DEPTH
    (§10: nearer layers read larger — foreground 1.24, midground
    1.06, background 0.88, sky 0.76), never a flat 1.0, so depth
    survives in the spec fields even before any composer runs.
    scene_objects carry w/h fractions, not a scale factor, so the
    grade is derived from the layer weight alone.
    """
    out: list[dict] = []
    for o in (sc.get("scene_objects") or []):
        if not isinstance(o, dict):
            continue
        q = str(o.get("query") or "").strip()
        if not q:
            continue
        layer = str(o.get("layer") or "midground")
        if layer not in SHOT_SPEC_LAYERS:
            layer = "midground"
        slot: object = {"x": o.get("x"), "y": o.get("y")} if isinstance(o.get("x"), (int, float)) and isinstance(o.get("y"), (int, float)) else "center_back"
        depth = SHOT_SPEC_LAYER_DEPTH[layer]
        out.append({
            "asset": q,
            "layer": layer,
            "slot": slot,
            "scale": round(0.7 + 0.6 * depth, 2),
            "depth": depth,
        })
    return out


def _apply_plan_to_shot_spec(sc: dict, block_low: str, plan_theme, plan_shot, plan_motion, plan_action, plan_hidden) -> None:
    """Build/repair sc["shot_spec"] from this plan block (R6 §2, step 1).

    Repair sources, in order: the plan block (@action + env/shot/
    motion parse) and the scene's own structured fields. Narration,
    title and bg_description are NEVER read. Plan values win over an
    LLM-supplied spec EXCEPT shot_spec.character.action, where an
    authored value wins (DRAWPATH-C; the plan only repairs a
    missing/invalid authored action). Fields with no plan source
    and no valid existing value are left missing and flagged via
    needs_review — never guessed. prop:/gfx: none clears objects/fx.
    """
    existing = sc.get("shot_spec") if isinstance(sc.get("shot_spec"), dict) else {}
    no_gfx = bool(sc.get("_plan_no_props") or sc.get("_plan_no_gfx"))

    # objects: keep a valid LLM list, else map the scene diagram,
    # else empty. A no-prop/no-gfx plan clears them outright.
    # Copies are used so the caller's spec dicts are never mutated.
    objs = existing.get("objects") if isinstance(existing.get("objects"), list) else None
    if no_gfx:
        objs = []
    elif objs is None:
        objs = _shot_spec_objects_from_scene_objects(sc)
    else:
        objs = [dict(o) if isinstance(o, dict) else o for o in objs]
    # §8: preserve the AI-supplied primary; only a plan hero match
    # may supply one when none is present (never narration).
    if objs:
        intent = sc.get("shot_intent") if isinstance(sc.get("shot_intent"), dict) else {}
        _match_primary_from_plan_hero(objs, str(intent.get("hero_prop") or ""))
        # §8/§10 prominence repair (plan path only): the primary
        # object is the largest and most eye-leading element, so its
        # scale is boosted above every other object (capped at 2.0).
        # The boost applies to a preserved LLM list too — prominence
        # is a property of the shot, not of who supplied the list.
        primaries = [o for o in objs if isinstance(o, dict) and o.get("primary") is True]
        if len(primaries) == 1 and isinstance(primaries[0].get("scale"), (int, float)):
            others = [float(o["scale"]) for o in objs if isinstance(o, dict) and o is not primaries[0] and isinstance(o.get("scale"), (int, float))]
            top = max(others) if others else 0.0
            primaries[0]["scale"] = round(min(2.0, max(float(primaries[0]["scale"]) * 1.25, top + 0.01)), 2)

    # character: DRAWPATH-C — an AUTHORED shot_spec.character.action
    # wins over the plan-derived stickman_anim: the plan only
    # repairs a missing/invalid authored value (via
    # GOLDEN_SHOT_SPEC_REPAIRS) or supplies the action when no
    # authored spec exists. The scene's stickman_anim is then
    # synced to the spec action so the two can never disagree
    # (e.g. spec fly_sky vs anim shock_jump on golden S02). A
    # hidden actor (plan_hidden) always stays "none". Positions
    # still come from the scene's own fields.
    ch_existing = existing.get("character") if isinstance(existing.get("character"), dict) else {}
    _authored_act = ch_existing.get("action")
    _authored_act = str(_authored_act) if _authored_act is not None else ""
    _repairs = GOLDEN_SHOT_SPEC_REPAIRS.get("character.action", {})
    if plan_hidden:
        anim = "none"
    elif _authored_act in _repairs:
        anim = _repairs[_authored_act]
        sc["stickman_anim"] = anim
    elif _authored_act in (set(STICKMAN_ANIMS) | {"none"}):
        anim = _authored_act
        sc["stickman_anim"] = anim
    else:
        anim = str(sc.get("stickman_anim") or "none")
        if anim not in (set(STICKMAN_ANIMS) | {"none"}):
            anim = "none"
    facing = str(sc.get("facing") or "auto")
    if facing not in SHOT_SPEC_FACINGS:
        facing = "auto"
    character: dict = {
        "action": anim,
        "start_x": sc.get("stickman_x"),
        "start_y": sc.get("stickman_y"),
        "end_x": sc.get("stickman_end_x", sc.get("stickman_x")),
        "end_y": sc.get("stickman_end_y", sc.get("stickman_y")),
        "facing": facing,
    }
    # DRAWPATH-C: authored spec expression wins; else the
    # expression recorded from the @action line on the scene;
    # else the legacy eye_state fallback.
    expr = ch_existing.get("expression") or sc.get("expression") or sc.get("eye_state")
    if expr is not None and str(expr) in SHOT_SPEC_EXPRESSIONS:
        character["expression"] = str(expr)
    # Drop unset coordinates rather than inventing positions.
    character = {k: v for k, v in character.items() if v is not None or k in ("action", "facing")}

    cam_existing = existing.get("camera") if isinstance(existing.get("camera"), dict) else {}
    framing = str(plan_shot or sc.get("shot_type") or "")
    movement = str(plan_motion or sc.get("camera_motion") or "")
    camera: dict = {
        "framing": framing if framing in SHOT_TYPES else (str(sc.get("shot_type") or "") or None),
        "movement": movement if movement in CAMERA_MOTIONS else (str(sc.get("camera_motion") or "") or None),
        "zoom": cam_existing.get("zoom"),
    }
    camera = {k: v for k, v in camera.items() if v is not None}

    hints = sc.get("bg_detail_hints") if isinstance(sc.get("bg_detail_hints"), dict) else {}
    palette = hints.get("color_palette")
    if palette is not None and str(palette) not in SHOT_SPEC_PALETTES:
        palette = None
    light = sc.get("lighting_mood")
    if light is not None and str(light) not in SHOT_SPEC_LIGHTS:
        light = None
    theme: dict = {
        "family": str(plan_theme or sc.get("world_theme") or ""),
        "palette": palette,
        "light": light,
    }

    phys = str(sc.get("world_physics") or "normal")
    if phys not in WORLD_PHYSICS:
        phys = "normal"
    fx_list: list[str] = []
    if not no_gfx:
        cfx = str(sc.get("camera_fx") or "")
        if cfx in SHOT_SPEC_FX and cfx not in ("auto", "none"):
            fx_list = [cfx]
        elif isinstance(existing.get("fx"), list):
            fx_list = [str(f) for f in existing["fx"] if str(f) in SHOT_SPEC_FX and str(f) not in ("auto", "none")]

    spec = {
        "objects": objs,
        "character": character,
        "camera": camera,
        "theme": theme,
        "physics": phys,
        "fx": fx_list,
    }
    validated, issues = validate_shot_spec(spec)
    sc["shot_spec"] = validated
    sc["_shot_spec_source"] = "camera_plan"
    # §1b richness floor (objects[]-only per the R5-C correction) +
    # (l) LIGHT/PALETTE. No prose chunk counting, no asset-naming
    # checks (both rejected by R5-C).
    # A no-prop/no-gfx plan intentionally empties objects, so only
    # LIGHT/PALETTE are checked there.
    issues.extend(richness_issues(validated, str(sc.get("bg_description") or ""), skip_object_checks=no_gfx))
    # §10 cinematic gate (field-only; flags, never pads). A
    # no-prop/no-gfx plan intentionally empties objects, so only
    # motion/light are checked there.
    issues.extend(cinematic_issues(validated, skip_object_checks=no_gfx))
    # The plan rebuild re-validates the FINAL spec from scratch, so
    # it supersedes the earlier LLM-spec validation pass in
    # generate_storyboard: stale issues from the superseded spec
    # must not survive (e.g. a light the pipeline default-fills
    # only after the first pass).
    sc["_shot_spec_issues"] = []
    _shot_spec_flag(sc, issues)


def apply_camera_plan_to_scenes(plan_text: str, scenes: list[dict]) -> list[dict]:
    """Parse natural-language [S01]..[S10] Camera & Motion descriptions (VI or EN) onto scene dicts."""
    if not plan_text or not scenes:
        return scenes
    blocks: dict[int, str] = {}
    raw_blocks: dict[int, str] = {}
    for m in re.finditer(r"\[S(\d+)\]\s*([\s\S]*?)(?=\n+\s*\[S\d+\]|$)", str(plan_text), flags=re.IGNORECASE):
        idx = int(m.group(1)) - 1
        if idx >= 0:
            raw_blocks[idx] = m.group(2).strip()
            blocks[idx] = m.group(2).strip().lower()
    if not blocks:
        raw_lines = [ln.strip() for ln in str(plan_text).splitlines() if ln.strip()]
        for i, ln in enumerate(raw_lines[:len(scenes)]):
            raw_blocks[i] = ln
            blocks[i] = ln.lower()

    from modules.foreground_rig import has_kw

    for idx, sc in enumerate(scenes):
        b = blocks.get(idx)
        if not b:
            continue
        sc["director_cue"] = b
        shot_before = sc.get("shot_type")
        motion_before = sc.get("camera_motion")
        # R5-E: split the @action line out of the plan block FIRST. It is
        # the shot's explicit staging direction: it becomes
        # action_description (never narration — narration is never
        # written here) and the choreography source below. The raw
        # block keeps the @action line for shot_intent parsing, exactly
        # as before.
        plan_action = _extract_plan_action(raw_blocks.get(idx, b))
        plan_action_is_none = bool(plan_action) and plan_action.strip().lower() in ("none", "no action", "không có", "không hành động")
        if plan_action and not plan_action_is_none:
            sc["action_description"] = plan_action
            if "visual_action" in sc:
                sc["visual_action"] = plan_action
        # R5-E: prop:/gfx: directives. Suppression flags are recorded
        # on the scene so every later stage (asset inference, merge,
        # dynamic props) must respect them; already-inferred assets
        # are cleared now because infer_story_staging ran before apply.
        no_props, no_gfx, prop_requests = _parse_plan_prop_gfx(b)
        if prop_requests:
            sc["_plan_prop_requests"] = prop_requests
        if no_props:
            sc["_plan_no_props"] = True
        if no_gfx:
            sc["_plan_no_gfx"] = True
        if no_props or no_gfx:
            # Drops are recorded HERE (apply time, where mutation is
            # expected), never in merge_render_assets at render time:
            # build_scene_svg must not mutate its input scene (phase8
            # no-mutation pin). Reason matches the merge-time reason.
            _drop_reason = "plan_no_gfx" if no_gfx else "plan_no_props"
            _dropped = []
            for _src in (sc.get("animated_assets"), sc.get("scene_props")):
                for _raw in (_src or []):
                    if isinstance(_raw, dict) and _raw.get("asset"):
                        _dropped.append({"keyword": str(_raw["asset"]), "mapped_to": None, "reason": _drop_reason})
            if sc.get("dynamic_prop"):
                _dropped.append({"keyword": str(sc["dynamic_prop"]), "mapped_to": None, "reason": _drop_reason})
            if _dropped:
                _existing = sc.get("_dropped_assets")
                if not isinstance(_existing, list):
                    _existing = []
                    sc["_dropped_assets"] = _existing
                _seen = {(str(d.get("keyword")), str(d.get("reason"))) for d in _existing if isinstance(d, dict)}
                for _d in _dropped:
                    if (_d["keyword"], _d["reason"]) not in _seen:
                        _existing.append(_d)
                        _seen.add((_d["keyword"], _d["reason"]))
            sc["animated_assets"] = []
            sc["scene_props"] = []
            sc.pop("dynamic_prop", None)
        # R5-E: explicit actor-hide phrases in the plan block win over
        # any narration-derived visibility.
        plan_hidden = has_kw(b, _ACTOR_HIDE_PHRASES)
        if plan_hidden:
            sc["actor_mode"] = "hidden"
            sc["stickman_anim"] = "none"
            sc["_locked_actor"] = True
            sc["_plan_locked_actor"] = True
        # 1. Parse shot_type. Silhouette/backlit is checked FIRST:
        # parse_director_cues_from_script §1 resolves a "bóng đen /
        # silhouette" cue to silhouette_backlit (and locks the shot)
        # before its §3 framing pass, so a block carrying BOTH a
        # macro cue ("siêu cận đôi mắt") and a shadow cue (phase7
        # S07) must resolve the same way here — otherwise the
        # plan re-assertion below clobbers the shared parser.
        if any(k in b for k in ("ngược sáng", "bóng đen", "silhouette", "backlit")):
            sc["shot_type"] = "silhouette_backlit"
        elif any(k in b for k in ("siêu cận", "extreme close", "macro eye", "đôi mắt")):
            sc["shot_type"] = "extreme_closeup"
        elif any(k in b for k in ("qua vai", "sau lưng", "over-the-shoulder", "over the shoulder", "ots")):
            sc["shot_type"] = "over_the_shoulder"
        elif any(k in b for k in ("lệch trái", "bên trái 1/3", "left 1/3", "rule_thirds_left", "thirds left")):
            sc["shot_type"] = "rule_thirds_left"
            sc["stickman_x"] = 0.24
            sc["stickman_end_x"] = 0.24
        elif any(k in b for k in ("lệch phải", "bên phải 1/3", "right 1/3", "rule_thirds_right", "thirds right")):
            sc["shot_type"] = "rule_thirds_right"
            sc["stickman_x"] = 0.76
            sc["stickman_end_x"] = 0.76
        elif any(k in b for k in ("sát đất", "worm", "dưới đất ngước")):
            sc["shot_type"] = "worm_eye_up"
        elif any(k in b for k in ("góc thấp", "ngước lên", "low angle", "low-angle")):
            sc["shot_type"] = "low_angle"
        elif any(k in b for k in ("tít trên cao", "bird", "overhead", "top-down", "từ trên cao nhìn", "từ trên cao")):
            sc["shot_type"] = "bird_eye_down"
        elif any(k in b for k in ("góc cao", "nhìn xuống", "high angle", "high-angle")):
            sc["shot_type"] = "high_angle"
        elif any(k in b for k in ("bám theo", "bám ngang", "tracking", "di chuyển a->b", "follows")):
            sc["shot_type"] = "tracking"
        elif any(k in b for k in ("nghiêng kịch tính", "dutch")):
            sc["shot_type"] = "dutch_zoom"
        elif any(k in b for k in ("cận mặt", "cận cảnh", "cận ", "close-up", "closeup")):
            sc["shot_type"] = "closeup"
        elif any(k in b for k in ("toàn cảnh", "wide", "mở rộng bối cảnh", "establishing")):
            sc["shot_type"] = "wide"
        elif any(k in b for k in ("trung cảnh", "medium", "waist-up")):
            sc["shot_type"] = "medium"

        # 2. Parse camera_motion
        if any(k in b for k in ("giật cận mặt", "snap zoom", "face_snap")):
            sc["camera_motion"] = "face_snap_zoom"
        elif any(k in b for k in ("crash zoom", "phóng nhanh", "zoom_in_fast")):
            sc["camera_motion"] = "zoom_in_fast"
        elif any(k in b for k in ("whip zoom", "lùi gấp", "zoom_out_fast")):
            sc["camera_motion"] = "zoom_out_fast"
        elif any(k in b for k in ("kéo lùi", "pull-out", "zoom out", "mở rộng")):
            sc["camera_motion"] = "zoom_out"
        elif any(k in b for k in ("2 nhịp", "double punch", "stepped")):
            sc["camera_motion"] = "double_punch"
        elif any(k in b for k in ("đứng hình", "freeze")):
            sc["camera_motion"] = "freeze_punch"
        elif any(k in b for k in ("rung chấn", "shake", "rung mạnh")):
            sc["camera_motion"] = "shake"
        elif any(k in b for k in ("lia máy sang trái", "lia trái", "pan left")):
            sc["camera_motion"] = "pan_left"
        elif any(k in b for k in ("lia máy sang phải", "lia phải", "pan right")):
            sc["camera_motion"] = "pan_right"
        elif any(k in b for k in ("cầm tay", "handheld")):
            sc["camera_motion"] = "handheld_cinematic"
        elif any(k in b for k in ("zoom mượt", "push-in", "zoom in")):
            sc["camera_motion"] = "zoom_in"

        # 3. Parse character movement paths, visibility & anatomical dive cues
        if any(k in b for k in ("ẩn nhân vật", "không chèn người", "no character")) or plan_hidden:
            sc["actor_mode"] = "hidden"
        elif any(k in b for k in ("x-quang", "xquang", "xray", "x-ray")):
            sc["actor_mode"] = "xray_silhouette"
        if any(k in b for k in ("zoom xuyên đầu", "vào não", "dive_head", "dive into head", "into the brain")):
            sc["world_theme"] = "inside_brain"
            sc["transition_in"] = "dive_head"
            sc["actor_mode"] = "hidden"
            if idx > 0:
                scenes[idx - 1]["transition_out"] = "dive_head"
        elif any(k in b for k in ("zoom xuyên ngực", "vào tim", "vào mạch máu", "dive_chest", "into the chest", "bloodstream")):
            sc["world_theme"] = "bloodstream"
            sc["transition_in"] = "dive_chest"
            sc["actor_mode"] = "hidden"
            if idx > 0:
                scenes[idx - 1]["transition_out"] = "dive_chest"
        elif any(k in b for k in ("zoom xuyên bụng", "vào dạ dày", "dive_stomach", "into the stomach")):
            sc["world_theme"] = "stomach_interior"
            sc["transition_in"] = "dive_stomach"
            sc["actor_mode"] = "hidden"
            if idx > 0:
                scenes[idx - 1]["transition_out"] = "dive_stomach"
        elif any(k in b for k in ("zoom xuyên da", "vi mô", "dive_skin_micro", "microscopic")):
            sc["world_theme"] = "cellular_micro"
            sc["transition_in"] = "dive_skin_micro"
            sc["actor_mode"] = "hidden"
            if idx > 0:
                scenes[idx - 1]["transition_out"] = "dive_skin_micro"
        elif any(k in b for k in ("lùi ra ngoài cơ thể", "pull_out_body", "pull out of the body")):
            sc["transition_in"] = "pull_out_body"
            if idx > 0:
                scenes[idx - 1]["transition_out"] = "pull_out_body"

        if any(k in b for k in ("trái qua phải", "trái sang phải", "left-to-right", "left to right")):
            sc["shot_type"] = "tracking"
            sc["stickman_x"] = 0.20
            sc["stickman_end_x"] = 0.80
        elif any(k in b for k in ("phải qua trái", "phải sang trái", "right-to-left", "right to left")):
            sc["shot_type"] = "tracking"
            sc["stickman_x"] = 0.80
            sc["stickman_end_x"] = 0.20
        if any(k in b for k in ("trên lao xuống", "rơi từ trên", "top-to-bottom", "plunging")):
            sc["stickman_y"] = 0.26
            sc["stickman_end_y"] = 0.78
        if any(k in b for k in ("dưới bay vút lên", "bay lên", "launching upward", "bottom-to-top")):
            sc["stickman_y"] = 0.74
            sc["stickman_end_y"] = 0.30
        # R5-E: environment from the plan block ONLY (never the
        # narration). A dive block owns its own theme (set above) and
        # is skipped by _parse_plan_env. The plan theme is the newest
        # intent: it beats the _locked_theme a narration cue may have
        # set in an earlier stage.
        plan_theme = _parse_plan_env(b)
        if plan_theme:
            sc["world_theme"] = plan_theme
            sc["_locked_theme"] = True
            sc["_plan_locked_theme"] = True
        # Capture the plan's own framing / motion / staging values
        # BEFORE parse_director_cues_from_script re-derives them from
        # the combined text (which includes the narration).
        plan_shot = sc.get("shot_type")
        plan_motion = sc.get("camera_motion")
        plan_shot_specified = plan_shot != shot_before or any(k in b for k in _PLAN_FRAMING_CUES)
        plan_motion_specified = plan_motion != motion_before or any(k in b for k in _PLAN_MOTION_CUES)
        plan_xy = {k: sc[k] for k in ("stickman_x", "stickman_y", "stickman_end_x", "stickman_end_y") if k in sc}
        parse_director_cues_from_script(sc, index=idx)
        # R5-E re-assertion: the plan wins over anything the combined
        # text re-derived. Narration is read, never written, above.
        if plan_theme:
            sc["world_theme"] = plan_theme
            sc["_locked_theme"] = True
        if plan_shot_specified and plan_shot:
            sc["shot_type"] = plan_shot
            sc["_locked_shot"] = True
            sc["_plan_locked_shot"] = True
        if plan_motion_specified and plan_motion:
            sc["camera_motion"] = plan_motion
            sc["_plan_locked_motion"] = True
        if plan_hidden:
            sc["actor_mode"] = "hidden"
            sc["stickman_anim"] = "none"
            sc["_locked_actor"] = True
        if no_props or no_gfx:
            sc["animated_assets"] = []
            sc["scene_props"] = []
        if plan_action and not plan_action_is_none and not plan_hidden:
            # The @action line is choreographed on its own text first:
            # narration verbs (walk/swim/present) must not beat it.
            # current_anim=None so an unmatched @action settles on
            # idle_breathe instead of inheriting a stale anim.
            choreo = resolve_action_from_description(
                plan_action, current_anim=None, index=idx, action_text=plan_action,
            )
            sc["stickman_anim"] = choreo.get("stickman_anim") or "idle_breathe"
            # DRAWPATH-C: the @action line's expression (e.g. "shocked"
            # in the golden S02 line) rides on the scene; the verb
            # resolve above must not let it steal the motion preset.
            if choreo.get("expression"):
                sc["expression"] = choreo["expression"]
            for k in ("stickman_x", "stickman_y", "stickman_end_x", "stickman_end_y"):
                if k in choreo:
                    sc[k] = choreo[k]
            if "facing" in choreo:
                sc["facing"] = choreo["facing"]
            # Explicit x/y numbers in the @action line win over
            # choreography defaults (golden S02: x 0.30 -> 0.85).
            for k, v in _extract_action_coords(plan_action).items():
                sc[k] = v
            sc["_plan_locked_anim"] = True
        elif plan_xy and (plan_shot_specified or plan_motion_specified):
            # No @action: keep the plan block's own staging positions
            # (thirds / travel paths) instead of narration choreography.
            sc.update(plan_xy)
        # Structured shot intent (Phase 6): parsed AFTER director cues so it
        # sees the final shot_type. director_cue and all legacy fields above
        # are kept verbatim for backward compatibility.
        sc["shot_intent"] = parse_shot_intent(b, shot_type=sc.get("shot_type"))
        # R5-E/R6 shot_spec: validate + repair the machine-readable
        # spec from this plan block (see validate_shot_spec). Plan
        # values win; unrepairable fields are flagged, never guessed.
        _apply_plan_to_shot_spec(sc, b, plan_theme, plan_shot, plan_motion, plan_action, plan_hidden)
    return scenes


def generate_camera_motion_plan(topic: str, num_scenes: int = 8, language: str = "English", scenes: Optional[list[dict]] = None, api_key: Optional[str] = None) -> str:
    """Use AI (with instant storytelling fallback) to author a vivid narrative camera & movement plan in the language of `topic`."""
    eff_lang = detect_topic_language(topic, language)
    is_vi = eff_lang == "Vietnamese"
    lang_label = "Tiếng Việt" if is_vi else "English"
    narr_ctx = ""
    if scenes:
        narr_ctx = "\nExisting scene narrations:\n" + "\n".join(f"[S{i+1:02d}] {s.get('narration', '')}" for i, s in enumerate(scenes[:num_scenes]))

    topic_blob = f"{topic}\n{narr_ctx}".lower()
    is_body_topic = any(
        kw in topic_blob
        for kw in (
            "brain", "heart", "blood", "stomach", "organ", "body", "muscle", "lung", "sleep", "starv", "dehydrat",
            "fast food", "eat", "drink", "water", "sugar", "caffeine", "alcohol", "virus", "disease",
            "não", "tim", "mạch máu", "dạ dày", "cơ thể", "nội tạng", "nhịn ăn", "uống nước", "mất nước",
            "đồ ăn nhanh", "mỡ", "ngủ", "bệnh", "thuốc", "độc tố", "hô hấp", "tiêu hóa",
        )
    )
    organ_cues_vi = (
        "Nếu kịch bản có cảnh bên trong cơ thể, có thể dùng 'zoom xuyên đầu' / 'vào não', 'zoom xuyên ngực' / 'vào mạch máu', "
        "'zoom xuyên bụng' / 'vào dạ dày', 'lùi ra ngoài cơ thể', và 'ẩn nhân vật' khi ở trong nội tạng."
        if is_body_topic else
        "KHÔNG tự ý chèn cảnh nội tạng/mạch máu/não bộ nếu đề tài không nói về sinh học cơ thể; thay vào đó hãy dùng chuyển cảnh không gian, đảo góc, cận đồ vật/màn hình, và tương phản tỷ lệ."
    )
    organ_cues_en = (
        "When internal anatomy fits the script, you may use 'dive into head / brain', 'dive into chest / bloodstream', "
        "'dive into stomach', 'pull out of the body', and 'no character' inside organs."
        if is_body_topic else
        "Do NOT force internal organ/bloodstream/brain dives unless the topic is biological; instead use location cuts, dramatic object close-ups, scale contrasts, and environmental reveals."
    )

    sys_p = (
        f"You are an elite 2D vector animation director (in the style of Kurzgesagt, OverSimplified, and dynamic 2D Shorts). "
        f"Write a vivid, punchy 2D CINEMATOGRAPHY & MOTION plan in {lang_label} "
        f"from [S01] to [S{num_scenes:02d}] describing how the video flows visually using TRUE 2D LAYERED CAMERA & TRANSITIONS (NOT 3D orbital/drone cameras!). "
        "Output ONLY valid JSON: {\"camera_plan\": \"[S01] ...\\n\\n[S02] ...\"}.\n"
        "Rules:\n"
        "1. Write 1-2 crisp, engaging sentences per shot tailored to 2D animation: specify layer framing, 2D zoom (push-in / pull-out / crash zoom / double punch), 2D horizontal parallax pan/tracking, screen shake, or whip-pan/flash transitions so every cut feels fast, professional, and captivating.\n"
        "2. STRICTLY 2D-NATIVE ANGLES ONLY — NEVER write impossible 3D moves like 'camera orbits 360 degrees around the character' or '3D drone spiral'. Instead, vary consecutive shots using these exact 2D cues:\n"
        + (
            "'toàn cảnh' (wide 2D establishing), 'qua vai OTS' (nhân vật quay lưng tiền cảnh nhìn ra nền), 'siêu cận đôi mắt' (2D zoom sát mắt), 'cận mặt' (closeup), "
            "'lệch trái 1/3' / 'lệch phải 1/3', 'sát đất ngước lên' (tiền cảnh lớn tạo cảm giác uy quyền), 'từ trên cao nhìn xuống' (bố cục thu nhỏ toàn cảnh 2D), "
            "'bám theo ... trái qua phải / phải qua trái' (lia ngang parallax 2D), 'ngược sáng bóng đen' (silhouette), 'chuyển cảnh lia nhanh / chớp sáng'. "
            + organ_cues_vi
            if is_vi else
            "'wide establishing', 'over-the-shoulder (OTS)', 'extreme close-up on eyes', 'close-up', 'left 1/3' / 'right 1/3', "
            "'worm's-eye angle' (foreground scale), 'bird's-eye overhead' (2D high-horizon framing), 'tracking left-to-right / right-to-left' (2D parallax pan), 'backlit silhouette', 'whip-pan / flash cut'. "
            + organ_cues_en
        )
    )
    usr_p = f"USER TOPIC (write camera plan in {lang_label}): \"{topic}\"\nTOTAL SHOTS: {num_scenes}{narr_ctx}\nReturn JSON with \"camera_plan\"."
    try:
        raw, _ = _call_llm(sys_p, usr_p, api_key=api_key, temperature=0.62, max_tokens=2800)
        plan = str(_extract_json(raw).get("camera_plan") or "").strip()
        if "[S01]" in plan or "[s01]" in plan:
            found_nums = [int(m.group(1)) for m in re.finditer(r"\[S(\d+)\]", plan, flags=re.IGNORECASE)]
            if len(found_nums) < num_scenes:
                extra_dummy = [
                    {
                        "shot_type": ("wide", "tracking", "over_the_shoulder", "extreme_closeup", "rule_thirds_left", "worm_eye_up", "bird_eye_down", "silhouette_backlit")[k % 8],
                        "camera_motion": ("zoom_in", "pan_right", "face_snap_zoom", "shake", "zoom_out", "double_punch")[k % 6],
                    }
                    for k in range(num_scenes)
                ]
                fallback_all = build_camera_motion_plan_text(extra_dummy, language=eff_lang, topic=topic)
                fallback_blocks = {
                    int(m.group(1)): m.group(0).strip()
                    for m in re.finditer(r"\[S(\d+)\]\s*[\s\S]*?(?=\n+\s*\[S\d+\]|$)", fallback_all, flags=re.IGNORECASE)
                }
                existing_set = set(found_nums)
                missing_lines = [fallback_blocks[k] for k in range(1, num_scenes + 1) if k not in existing_set and k in fallback_blocks]
                if missing_lines:
                    plan = plan + "\n\n" + "\n\n".join(missing_lines)
            return plan
    except Exception:
        pass
    if scenes:
        auto_direct_cameras(scenes)
        return build_camera_motion_plan_text(scenes, language=eff_lang, topic=topic)
    dummy = [{"shot_type": ("wide", "tracking", "over_the_shoulder", "extreme_closeup", "rule_thirds_left", "worm_eye_up", "bird_eye_down", "silhouette_backlit")[i % 8], "camera_motion": ("zoom_in", "pan_right", "face_snap_zoom", "shake", "zoom_out", "double_punch")[i % 6]} for i in range(num_scenes)]
    return build_camera_motion_plan_text(dummy, language=eff_lang, topic=topic)

SFX_CHOICES = (
    "whoosh",
    "whoosh_heavy",
    "riser_tension",
    "braam_drop",
    "record_scratch",
    "flash_snap",
    "pop",
    "boing_spring",
    "boom",
    "ding",
    "success_chime",
    "glitch",
    "stomach_growl",
    "cartoon_slip",
    "clock_tick",
    "ice_freeze",
    "heartbeat",
    "gasp_shock",
    "cash_ching",
    "coin_drop",
    "keyboard_type",
    "phone_ping",
    "creepy_whisper",
    "door_creak",
    "suspense_sting",
    "sonar_ping",
    "gavel_bang",
    "camera_shutter",
    "error_buzzer",
    "printer_paper",
    "sword_slash",
    "laser_pew",
    "shield_clang",
    "car_horn",
    "crowd_gasp",
    "sad_trombone",
    "applause_cheer",
    "school_bell",
    "cough_throat",
    "dino_roar",
    "stomp_quake",
    "portal_warp",
    "wings_flap",
    "none",
)

STYLE_PRESETS = {
    "cartoon2d": {
        "label": "2D Vector Layered Engine (0s Render, Mặc định)",
        "char_desc": "2D cel-shaded white stickman in a bright red hoodie and black sneakers",
        "env_suffix": "2D cel-shaded cartoon world rendered with real-time physics",
    },
    "kurzgesagt": {
        "label": "Kurzgesagt Vector World",
        "char_desc": "2D flat vector white stickman in a bright red hoodie, two black eyes",
        "env_suffix": "Kurzgesagt flat vector illustration, vibrant colors, vertical 9:16",
    },
    "graphic_novel": {
        "label": "Cinematic Graphic Novel",
        "char_desc": "stylized white stickman in a bright red hoodie, bold ink outlines",
        "env_suffix": "Spider-Verse comic illustration, bold outlines, vertical 9:16",
    },
    "3d_clay": {
        "label": "3D Matte Clay Stickman",
        "char_desc": "3D white cartoon stickman in a bright red hoodie and black sneakers, two black oval eyes",
        "env_suffix": "3D Pixar clay animation style, no realistic humans, vertical 9:16",
    },
}

DEFAULT_CHARACTER = STYLE_PRESETS["cartoon2d"]["char_desc"]

STORYBOARD_SYSTEM_PROMPT = """You are an elite viral YouTube Shorts animation director (in the style of OverSimplified, Kurzgesagt, and Stickman What-If).
You ALWAYS respond with valid JSON only (no markdown fences, no extra text).
Directing rules for deep context comprehension, maximum viewer retention, and visual accuracy:
1. READ THE USER'S TOPIC CAREFULLY & LITERALLY: Never distort or narrow the setting! For example, if the topic says "soaking in water / staying in water / underwater / ngâm mình trong nước / dưới đáy hồ" WITHOUT mentioning a bathtub, set the story in natural open water, a deep lake, pool, or underwater ('underwater_ocean' or 'swimming_pool' with fg_container='none' and water_level='chest' or 'full_submerged') — NEVER invent a 'bathtub' unless the user explicitly wrote 'bathtub / bồn tắm'!
2. Scene 1 MUST open with an irresistible hook faithful to the topic's genre and setting (e.g., a 'What if...' premise for hypotheticals, a shocking paradox/myth-buster for psychology or finance, an eerie cold-open for mystery/horror, an urgent crisis beat for survival, or a relatable punchline setup for comedy) — NEVER force 'What if...' when the topic is a story, fact, mystery, or comedy skit.
3.PREMISE CONTINUITY vs VISUAL CALLOUTS: When consecutive sentences explain internal biology, physics, or side effects (e.g. wrinkled skin, bacteria in pores, dropping body temperature, DNA, heart rate, kinetic energy, fragile bones, gravity), KEEP world_theme in the character's actual physical location (e.g. 'arctic_snow' or 'sky_clouds') and set visual_callout (e.g. 'skin_wrinkle', 'bacteria_pores', 'temp_drop_cold', 'dna_evolution', 'heart_bpm_spike') to illustrate the concept! NEVER teleport to 'science_lab' or 'outer_space' just because a sentence mentions physics, kinetic energy, gravity, bones, or 'Earth' — only use 'science_lab' if physically in a lab, and 'outer_space' if physically in space! Change world_theme ONLY when the character genuinely relocates (e.g. waking up in 'bedroom_night' or rushed to 'hospital_room').
4. DYNAMIC CAMERA CHOREOGRAPHY: NEVER repeat the same shot_type OR camera_motion in consecutive scenes!
5. CRITICAL LAYER SEPARATION + OBJECT LIST: bg_description MUST describe ONLY the concrete empty 2D environment with ZERO characters/people/stickmen. It MUST list 4-6 concrete objects in 3 depth layers, in this exact order: "FOREGROUND: <1-2 close objects>. MIDGROUND: <2-3 main objects>. BACKGROUND: <horizon/sky/wall>. LIGHT: <light source + mood>. PALETTE: <3 dominant colors>." NEVER use vague adjectives alone ("beautiful", "mysterious", "epic") without a concrete object. Every object named here MUST also appear in world_recipe.focal_props or bg_detail_hints.special_elements. AND in "scene_objects" (rule 13) with its position, size and layer.
6. FAST-PACED SHORTS STORYTELLING (5-8s PER SHOT): Each scene narration MUST be 12 to 18 words (1-2 crisp spoken sentences) packed with concrete sensory/scientific details.
7. Narrative arc: Match the pacing to the topic genre (Hypothetical Escalation -> Twist; Mystery -> Clues -> Reveal; Trap -> Consequence -> Smart Flip; Survival Crisis -> Wrong Move -> Clutch Save; Comedy Setup -> Escalating Chaos -> Punchline) — keep every video fresh instead of repeating one formula.
8. SCENE ASSETS — TWO PATHS, DO NOT MIX: (a) animated_assets: ONLY keywords from the ATTACHED catalog list (the engine drops any other keyword silently). (b) For ANY other concrete object (treasure chest, ship mast, crystal, cannon...), put it in world_recipe.focal_props as {"query": "<1-2 word English noun>", "slot": "...", "scale": 1.2} — focal props resolve through live open-vocabulary icon search and are never dropped. NEVER put a non-catalog keyword in animated_assets. For character transformations/wearables/items, output "rig_attachments": {"back_wings"|"back_pack"|"hip_tail"|"head_top"|"face_front"|"hand_dynamic": "<1-word English noun>"}.
9. WORLD RECIPE IS MANDATORY UNLESS THE PRESET FITS 100%: Set world_recipe to null ONLY if one of the allowed world_theme presets already depicts this exact location. Otherwise you MUST return a full world_recipe: {"shell": "...", "wall_mat": "...", "floor_mat": "...", "horizon": "...", "sky": "...", "arch_modules": ["1-3 items"], "focal_props": [{"query": "...", "slot": "...", "scale": 1.2}]}. Every focal_props query MUST be an object named in bg_description. world_recipe.focal_props MUST mirror scene_objects (same objects, same positions) when a recipe is returned.
10. LOCATION CONTINUITY: Shots in the SAME location MUST share the SAME world_theme AND the SAME world_recipe (copy it verbatim, only lighting_mood/bg_detail_hints may change). Change world_theme ONLY when the character genuinely relocates. NEVER let two consecutive shots in the same location use different themes.
11. bg_detail_hints — CLOSED VOCABULARY, ALWAYS FILL: "special_elements": ONLY from [cracked_ceiling, broken_window, puddle, graffiti, smoke, fire, palm_tree, treasure_chest, gold_coins, anchor, barrel, stalagmite, crystal_cluster, torch_wall, ship_wheel, lifebuoy, seagull, sand_dune, wooden_sign, hanging_lantern] (empty [] if none truly fits — NEVER invent other keys). Each item may be the bare key OR {"key": "<key>", "x": 0..1, "y": 0..1, "scale": 0.25..3.0} to place it precisely (x/y normalized on the 1080x1920 canvas). Prefer placed objects for shore/treasure/ship scenes: e.g. {"key": "palm_tree", "x": 0.14, "y": 0.74}, {"key": "treasure_chest", "x": 0.70, "y": 0.78}, {"key": "seagull", "x": 0.28, "y": 0.16}. "weather": ONLY rain|storm|snow|fog|none. "atmosphere": ONLY calm|tense|horror|epic|comedy. "color_palette": ONLY midnight_indigo|crimson_noir|frost_cyan|shadow_violet|amber_panic|pitch_black_red|emerald_toxic|golden_cinema. "depth_focus": near|mid|far.
12. ACTION CHOREOGRAPHY: action_description MUST start with a verb from this list: walk, run, sprint, jump, leap, backflip, fall, freefall, tumble, crawl, climb, swim, sit, kneel, punch, kick, dodge, point, wave, dance, shiver, float, fly, type, read, drink, lift, sleep, faint, celebrate, hide. Then state the travel direction (left-to-right / right-to-left / upward / downward / in place) and the start and end body position. stickman_anim MUST be the preset whose name matches that verb (e.g. run -> run_fast, freefall -> freefall, sit+think -> sit_think). NEVER describe two different actions in one scene.
13. SCENE DIAGRAM (scene_objects) — MANDATORY, REAL, PER SHOT: every scene MUST include "scene_objects": a list of EVERY concrete object named in bg_description (and NO object not named there — never copy an object from narration/title, which describe concepts, not places). Each entry: {"query": "<1-2 word English noun, e.g. clock tower>", "x": 0..1, "y": 0..1, "w": 0..1, "h": 0..1, "layer": "foreground|midground|background|sky", "pose": "<optional: standing|wave|charge|lurk|lean|point>", "palette": "<optional: stone|brass|steel|lava|ice|cloud|wood|green|blue|teal|red|sunset|day|violet|deep|sand|brown|grey|brick|dusk>", "variant": "<optional: clock|spire|flat|stone|wood|cloud>"}. x/y are the object CENTRE on the 1080x1920 canvas (0,0 top-left); w/h are fractions of canvas width/height; layer MUST match the bg_description segment the object came from (FOREGROUND -> foreground, MIDGROUND -> midground, BACKGROUND -> background); "sky" ONLY for sun / sunset / flying objects. A tower/cliff is TALL (h >> w, e.g. w 0.28 h 0.62); a bridge/lake is WIDE (w >> h, e.g. w 0.62 h 0.20); a herd lists ONE entry with the group query ("herd"), never one entry per animal. The renderer keeps each object's TRUE proportions in pixels, so w/h are a relative size hint, not an exact stretch. At most 6 entries. scene_objects is REQUIRED even when world_recipe is null (the renderer derives the objects from the diagram). If an object cannot be placed, OMIT it from scene_objects rather than inventing coordinates — never place an object at 0,0 or at the canvas centre by default.
14. NO GENERIC BACKGROUNDS: NEVER write bg_description as just the theme name ("a haunted mansion", "a beach"). A beach scene MUST name sand, water edge, cliff/rocks, sky state; a cave MUST name stalactites, floor material, light source; a tavern MUST name tables, bar, lamps, wall material."""


class _IPv4Adapter(HTTPAdapter):
    def send(self, request, *args, **kwargs):
        orig_gai = urllib3_cn.allowed_gai_family
        try:
            urllib3_cn.allowed_gai_family = lambda: socket.AF_INET
            return super().send(request, *args, **kwargs)
        finally:
            urllib3_cn.allowed_gai_family = orig_gai


def make_ipv4_session() -> requests.Session:
    session = requests.Session()
    adapter = _IPv4Adapter()
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


def _call_llm(
    system_prompt: str,
    user_prompt: str,
    api_key: Optional[str] = None,
    temperature: float = 0.55,
    max_tokens: int = 8192,
) -> tuple[str, str]:
    key = (api_key or os.getenv("GEMINI_API_KEY", "")).strip()
    session = make_ipv4_session()
    errors = []

    if key.startswith("gsk_"):
        try:
            resp = session.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {key}"},
                json={
                    "model": "llama-3.3-70b-versatile",
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    "temperature": temperature,
                    "max_tokens": min(8192, int(max_tokens)),
                },
                timeout=(5, 25),
            )
            if resp.status_code == 200:
                return resp.json()["choices"][0]["message"]["content"].strip(), "groq/llama-3.3-70b"
            errors.append(f"Groq HTTP {resp.status_code}")
        except Exception as e:
            errors.append(f"Groq: {e}")

    elif key:
        for model in GEMINI_FALLBACK_MODELS:
            try:
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
                payload = {
                    "systemInstruction": {"parts": [{"text": system_prompt}]},
                    "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
                    "generationConfig": {"temperature": temperature, "maxOutputTokens": int(max_tokens)},
                }
                resp = session.post(url, json=payload, timeout=(5, 22))
                if resp.status_code == 200:
                    candidates = resp.json().get("candidates", [])
                    if candidates:
                        parts = candidates[0].get("content", {}).get("parts", [])
                        text = "".join(p.get("text", "") for p in parts if "text" in p).strip()
                        if text:
                            return text, model
                if resp.status_code in (400, 401, 403):
                    errors.append(f"{model}: HTTP {resp.status_code} (fast-fail)")
                    break
                errors.append(f"{model}: HTTP {resp.status_code}")
            except Exception as e:
                errors.append(f"{model}: {type(e).__name__}")
                continue

    try:
        resp = session.post(
            "https://text.pollinations.ai/openai",
            json={
                "model": "openai",
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "temperature": temperature,
            },
            timeout=(5, 35),
        )
        if resp.status_code == 200:
            text = resp.json()["choices"][0]["message"]["content"].strip()
            if text:
                return text, "pollinations-free"
        errors.append(f"Pollinations HTTP {resp.status_code}")
    except Exception as e:
        errors.append(f"Pollinations: {e}")

    raise RuntimeError("Không thể kết nối AI miễn phí:\n" + "\n".join(errors[-3:]))


def _extract_json(raw: str) -> dict:
    cleaned = raw.strip()
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.IGNORECASE).strip()
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1 and end > start:
        cleaned = cleaned[start : end + 1]
    return json.loads(cleaned)


def detect_episode_premise(topic: str, scenes: Optional[list[dict]] = None) -> str:
    """Detect overarching physical premise strictly from the user's topic (whole-word matching)."""
    from modules.foreground_rig import has_kw

    t_low = (topic or "").lower()
    if has_kw(t_low, ("bathtub", "bồn tắm")):
        return "bathtub_soak"
    if has_kw(t_low, ("swimming pool", "pool", "hồ bơi", "bể bơi")):
        return "pool_soak"
    if has_kw(t_low, ("ngâm mình", "ngâm nước", "trong nước", "dưới nước", "đáy hồ", "đáy biển", "đáy sông", "mặt nước", "hồ nước", "underwater", "in water", "soak in water", "submerged", "bottom of the lake", "ocean floor")):
        return "water_open"
    if has_kw(t_low, ("không ngủ", "mất ngủ", "thức trắng", "giường", "no sleep", "stay awake", "without sleep", "in bed")):
        return "bedroom_lock"
    if has_kw(t_low, ("sa mạc", "desert")):
        return "desert_lock"
    if has_kw(t_low, ("thang máy", "elevator", "hầm trú ẩn", "bunker")):
        return "confined_lock"
    return "general"


def _infer_best_theme(raw_theme: str, bg_desc: str, narration: str, title: str = "", topic: str = "", premise: str = "general", prev_theme: Optional[str] = None) -> str:
    """Keep valid LLM world_theme while using strict whole-word matching and honoring episode premise.

    Fallback order when no keyword rule matches: previous shot's theme (keeps the
    episode visually continuous) else "dramatic_void". The previous-shot fallback
    only applies when the caller supplies prev_theme; other callers keep the old
    direct "dramatic_void" fallback.
    """
    from modules.foreground_rig import has_kw

    valid_themes = set(WORLD_THEMES)
    primary_text = f"{bg_desc} {title} {narration}".lower()
    fallback_text = f"{primary_text} {topic}".lower()

    # Phase 8 narrow cave rule (BEFORE every keyword rule below): a dark
    # cave / cavern holding treasure is an underground dark space, never a
    # bright beach/desert preset. Requires BOTH a cave cue AND a treasure
    # or darkness cue, and no shore/deck cue, so a beach scene that merely
    # mentions a cave in passing keeps its coastal theme. Maps to the
    # existing underground_bunker preset (dark, renderable, no new theme).
    if (
        has_kw(primary_text, ("hang động", "cave", "cavern", "hang tối", "động tối", "grotto"))
        and has_kw(primary_text, ("kho báu", "treasure", "gold", "vàng", "tối tăm", "dark", "rương", "ngọc"))
        and not has_kw(primary_text, ("beach", "shore", "bãi biển", "bờ biển", "on deck", "boong tàu", "island shore", "bãi cát"))
    ):
        return "underground_bunker"

    # Fidelity Round 2 pre-rule (like the cave rule above): a cloud
    # castle is sky, not a stone ruin — unless medieval context
    # (throne/knight/dungeon) makes it a real castle after all.
    if (
        has_kw(primary_text, ("cloud castle", "lâu đài mây", "castle in the sky", "castle in the clouds", "floating castle", "castle on a cloud"))
        and not has_kw(primary_text, ("throne", "knight", "medieval", "hiệp sĩ", "ngai vàng", "dungeon", "hầm ngục", "tavern"))
    ):
        return "sky_clouds"

    if premise in ("water_open", "bathtub_soak", "pool_soak"):
        if has_kw(primary_text, ("hospital", "ambulance", "emergency room", "icu", "paramedics", "bệnh viện", "cấp cứu")):
            return "hospital_room"
        if premise == "bathtub_soak":
            return "bathroom_bathtub"
        if premise == "pool_soak" or has_kw(primary_text, ("swimming pool", "pool", "hồ bơi", "bể bơi")):
            return "swimming_pool"
        if has_kw(primary_text, ("flooded room", "flooded house", "ngập nhà", "phòng ngập")):
            return "flooded_room"
        # Open water / lake / underwater default — NEVER force bathtub or flooded bedroom!
        return "underwater_ocean"

    keyword_rules = [
        # Fidelity Round 2, FIRST: steampunk city evidence (compound
        # phrases only — bare "steam"/"đồng hồ" must not hijack other
        # episodes). Before city_street/sky_clouds so F5 reads as
        # steampunk, and before the castle rule so a steam clock tower
        # is not a medieval castle. The airship-only phrase
        # "khinh khí cầu hơi nước" is deliberately NOT here, so
        # F3 S04 (airship over sky islands) stays sky_clouds.
        ("steampunk_city", ("steampunk", "steam london", "london", "steam clock tower", "clock tower", "tháp đồng hồ hơi nước", "tháp đồng hồ", "phố đá cuội", "cobblestone street", "cobblestone", "người máy đồng hồ", "cỗ xe hơi nước", "ống khói hơi nước", "steam pipes", "đường ống hơi nước", "thành phố hơi nước", "steam city", "clockwork city")),
        # (Cloud-castle handling lives in the pre-rule above, with a
        # medieval-context exception the flat list cannot express.)
        # Phase 6 narrow sea rules, BEFORE haunted_mansion: "ghost" alone
        # must not hijack a ghost-ship / storm-sea / skull-island shot into
        # a haunted interior. All three map to the existing nature_park
        # preset; the split into distinct drawings lives in the offline
        # world recipe + shot-intent renderer, not in a new theme name.
        ("nature_park", ("ghost ship", "storm sea", "sea storm", "biển bão", "bão biển", "tàu ma", "skull island", "đảo hình sọ", "đảo đầu lâu", "island shaped like a skull", "skull-shaped island")),
        ("nature_park", ("treasure map", "torn map", "bản đồ rách", "map on the table", "bản đồ trên bàn", "map table")),
        ("pitch_black_void", ("pitch black", "blackness", "extinguishes", "suffocating blackness", "total darkness", "tối đen", "tắt phụt")),
        # Narrow haunted rule: only explicit haunting/mansion cues. Generic words
        # like "abandoned", "castle", "corridor", "antique" used to hijack pirate
        # / adventure scenes into haunted_mansion.
        ("haunted_mansion", ("mansion", "haunted", "floorboards", "creaking", "vanity mirror", "spectral", "ghost", "whispers", "bricked over", "attic", "rotting floorboards", "biệt thự", "nhà hoang", "ma ám", "ván sàn", "hành lang tối")),
        ("human_body_inside", ("bloodstream", "red blood", "artery", "blood veins", "inside your body", "digestive", "organs", "mạch máu", "bên trong cơ thể")),
        ("forest_jungle", ("jungle", "rainforest", "wilderness", "vines", "swamp", "prehistoric", "dinosaur", "t-rex", "pterodactyl", "fern", "rock crevice", "rừng rậm", "hoang dã", "tiền sử", "khủng long", "dương xỉ", "hốc đá", "hốc cây")),
        ("bank_vault", ("bank vault", "gold bullion", "federal reserve", "inflation", "money printer", "két sắt", "ngân hàng", "lạm phát")),
        ("courtroom_trial", ("courtroom", "judge", "verdict", "lawsuit", "jury", "trial", "tòa án", "thẩm phán", "xét xử")),
        ("airplane_cabin", ("airplane cabin", "passenger seat", "cabin pressure", "oxygen mask", "cockpit", "khoang máy bay", "trên máy bay")),
        ("server_datacenter", ("data center", "server rack", "mainframe", "algorithm", "cybersecurity", "máy chủ", "trung tâm dữ liệu")),
        ("bathroom_bathtub", ("bathtub", "bồn tắm")),
        ("swimming_pool", ("swimming pool", "hồ bơi", "bể bơi")),
        ("flooded_room", ("flooded room", "flooded house", "rising flood", "ngập lụt", "nhà ngập")),
        ("elevator_cabin", ("elevator", "thang máy")),
        ("kitchen_fridge", ("fridge", "refrigerator", "kitchen", "stove", "oven", "tủ lạnh", "nhà bếp")),
        ("hospital_room", ("hospital", "clinic", "doctor", "nurse", "iv drip", "icu", "ambulance", "bệnh viện", "bác sĩ", "phòng cấp cứu")),
        ("bathroom_mirror", ("bathroom", "mirror", "shower", "sink", "toilet", "toothbrush", "phòng tắm", "nhà vệ sinh", "gương")),
        ("school_classroom", ("classroom", "chalkboard", "blackboard", "school", "teacher", "exam", "lớp học", "bảng đen", "trường học")),
        ("bedroom_night", ("bedroom", "pillow", "blanket", "mattress", "midnight", "asleep", "phòng ngủ", "giường ngủ", "nửa đêm")),
        ("living_room", ("living room", "sofa", "couch", "coffee table", "phòng khách", "ghế sofa")),
        ("dining_room", ("dining room", "dinner table", "empty plate", "bàn ăn", "phòng ăn", "bữa tối")),
        ("supermarket_pizza", ("pizza", "supermarket", "grocery", "aisle", "cashier", "restaurant", "burger", "siêu thị", "tiệm pizza", "quán ăn")),
        ("outer_space", ("outer space", "orbit", "planet", "astronaut", "mars", "galaxy", "rocket", "vũ trụ", "ngoài không gian", "black hole", "starfield", "lỗ đen", "space station", "trạm vũ trụ")),
        # QA Round 1: sky_clouds was matched before every specific theme
        # below it, so any background mentioning "clouds" (storm clouds
        # over a cyberpunk city, a castle, a glacier) became a sky preset.
        # The generic sky_clouds / city_street rules now live at the end
        # of this list (specific themes win).
        ("science_lab", ("laboratory", "science lab", "microscope", "beaker", "test tube", "scientist", "phòng thí nghiệm")),
        ("work_office", ("office", "laptop", "computer desk", "workplace", "boardroom", "văn phòng", "bàn làm việc")),
        ("underground_bunker", ("bunker", "bomb shelter", "vault", "underground tunnel", "hầm trú ẩn", "dưới lòng đất")),
        ("cyberpunk_alley", ("cyberpunk", "neon alley", "hologram", "futuristic city", "hẻm neon")),
        ("underwater_ocean", ("underwater", "seabed", "lakebed", "bottom of the lake", "submarine", "shark", "coral", "dưới nước", "đáy hồ", "đáy biển")),
        # Coastal priority: island shore / beach / sea cliff scenes. Placed right
        # AFTER underwater_ocean so diving/submerged cues still win, but BEFORE
        # nature_park/city_street so a shore scene is not swallowed by a generic
        # "forest"/"street" keyword. Maps to nature_park (closest preset); the
        # offline world recipe draws the actual sand/sea/cliff geometry.
        # Fidelity: bare "vách đá" (cliff) / "hòn đảo" (island) alone must NOT
        # force a beach — a volcanic cliff or a floating island is not a
        # shore. Only explicit shore phrases lock the coast here.
        ("nature_park", ("shoreline", "island shore", "sea shore", "sandy beach", "tropical beach", "beach", "seaside cliff", "rocky cliff", "sea cliff", "ocean cliff", "cove", "bờ biển", "bãi biển", "bãi cát", "vịnh biển")),
        ("volcano_lava", ("volcano", "lava", "magma", "eruption", "núi lửa", "dung nham")),
        ("arctic_snow", ("arctic", "glacier", "iceberg", "blizzard", "antarctica", "bắc cực", "nam cực", "bão tuyết", "frozen", "ice tower", "ice city", "aurora", "thành phố băng", "băng giá")),
        ("ancient_ruins", ("pyramid", "pharaoh", "egypt", "sphinx", "ancient temple", "kim tự tháp", "ai cập", "đền cổ")),
        # QA Round 1: no castle/medieval rule existed, so castle + dragon
        # episodes fell through to sky_clouds / dramatic_void. There is
        # no castle theme preset; ancient_ruins (stone temple) is the
        # closest existing preset, and the offline castle recipe still
        # draws the actual castle when it matches.
        # Fidelity: bare "dragon"/"rồng" (a cloud dragon, a sky dragon)
        # is NOT medieval — it only counts with castle context, which the
        # castle/medieval/throne/knight keywords below already provide.
        ("ancient_ruins", ("castle", "medieval", "throne", "knight", "lâu đài", "hiệp sĩ", "cung điện", "pháo đài", "drawbridge", "cầu kéo")),
        ("gym_fitness", ("gym", "workout", "treadmill", "dumbbell", "barbell", "phòng tập", "tập gym", "nâng tạ")),
        ("subway_train", ("subway", "metro train", "train station", "tàu điện", "nhà ga")),
        ("rooftop_skyline", ("rooftop", "skyscraper roof", "sân thượng")),
        ("desert_heat", ("desert", "cactus", "sand dune", "sand dunes", "dunes", "đụn cát", "sa mạc", "cát nóng")),
        ("nature_park", ("park", "forest", "meadow", "mountain", "lake", "river", "công viên", "khu rừng", "bờ hồ",
                       # Generalize-to-all-topics (coordinator, fidelity round 2):
                       # farm/pastoral vocabulary fell through to dramatic_void
                       # for every farm topic. Closest existing preset is
                       # nature_park. Compounds only for "field" (bare
                       # "field" would swallow magnetic/football fields);
                       # bare "đồng" is deliberately NOT here ("đồng hồ"
                       # = clock would hijack clock topics).
                       "farm", "barn", "pasture", "hay bale", "hay bales",
                       "wheat field", "cornfield", "corn field", "rice field",
                       "paddy field", "paddy", "countryside", "nông trại",
                       "trang trại", "chuồng trại", "đồng lúa", "cánh đồng",
                       "ruộng lúa", "ruộng")),
        # Generalize-to-all-topics (coordinator): a plain underground /
        # cave / tunnel scene with no treasure/darkness cue fell through
        # to dramatic_void. Placed AFTER the coastal rules above (a
        # shore scene mentioning a cave keeps its coastal theme) and
        # before the generic fallbacks; the Phase-8 cave+treasure
        # pre-rule still runs first.
        ("underground_bunker", ("underground", "tunnel", "tunnels", "cave", "caves",
                               "cavern", "subterranean", "dưới lòng đất",
                               "đường hầm", "hang động", "lòng đất")),
        # Generic fallbacks, evaluated last (see sky_clouds note above).
        ("city_street", ("street", "city", "traffic", "sidewalk", "crosswalk", "downtown", "đường phố", "thành phố")),
        ("sky_clouds", ("clouds", "freefall", "falling from sky", "airplane", "parachute", "tầng mây", "rơi tự do",
                       # Fidelity Round 2 (coordinator verification): a sky
                       # scene described without the word "clouds" — an
                       # airship over floating islands under a blue sky —
                       # fell through to dramatic_void. Floating islands /
                       # blue sky are sky evidence. "airship" / "khinh khí
                       # cầu" are deliberately NOT here: the same steam
                       # airship phrase appears in F5 S04, where episode
                       # continuity (prev_theme) must keep steampunk_city.
                       # Evaluated last, so specific themes still win.
                       "floating island", "floating islands",
                       "đảo bay", "hòn đảo bay", "blue sky", "bầu trời")),
    ]

    def _match_rule(txt: str) -> Optional[str]:
        for candidate, kws in keyword_rules:
            if has_kw(txt, kws):
                return candidate
        return None

    strong_match = _match_rule(primary_text)
    if raw_theme in valid_themes:
        if raw_theme == "underwater_ocean" and not has_kw(fallback_text, ("underwater", "submerged", "seabed", "ocean floor", "lakebed", "submarine", "coral", "dưới nước", "đáy biển", "đáy hồ", "lặn")):
            return "sky_clouds"
        if strong_match and strong_match != raw_theme and raw_theme in ("dramatic_void", "city_street", "work_office", "bedroom_night", "ancient_ruins", "bathroom_mirror"):
            if not has_kw(primary_text, dict(keyword_rules).get(raw_theme, ())):
                return strong_match
        if raw_theme == "ancient_ruins" and not has_kw(fallback_text, ("pyramid", "pharaoh", "egypt", "sphinx", "ancient temple", "kim tự tháp", "ai cập", "đền cổ")):
            return strong_match or _match_rule(fallback_text) or (prev_theme if prev_theme in valid_themes else None) or "dramatic_void"
        return raw_theme

    # No valid LLM theme: keyword match, else previous shot's theme (continuity),
    # else the neutral void. Never silently fall back to haunted_mansion.
    return strong_match or _match_rule(fallback_text) or (prev_theme if prev_theme in valid_themes else None) or "dramatic_void"


def infer_story_staging(scene: dict, topic: str = "", premise: Optional[str] = None) -> dict:
    """Semantically align world_theme, fg_container, water_level, liquid_style, visual_callout & assets to narration."""
    from modules.foreground_rig import (
        FG_CONTAINERS, LIQUID_STYLES, VISUAL_CALLOUTS, WATER_LEVELS,
        has_kw, resolve_fg_container, resolve_liquid_style, resolve_visual_callout, resolve_water_level,
    )
    from modules.sfx_gen import resolve_scene_ambience

    prem = premise or detect_episode_premise(topic, [scene])
    scene["_topic"] = topic
    raw_theme = str(scene.get("world_theme") or "")
    bg_desc = str(scene.get("bg_description") or "")
    narr = str(scene.get("narration") or "")
    title = str(scene.get("title") or "")

    # If user's topic is generic water_open (NOT bathtub), strip accidental LLM-invented 'bathtub' from bg_desc
    if prem == "water_open" and not has_kw(topic, ("bathtub", "bồn tắm")):
        bg_desc = re.sub(r"\bbathtub\b", "deep clear lake water", bg_desc, flags=re.IGNORECASE)
        scene["bg_description"] = bg_desc

    # Origin -> Destination Hook for Scene 1 (e.g. "teleported out of your comfy bed into space")
    is_s1 = int(scene.get("scene_number") or 1) == 1
    # First compile explicit directing cues from script text so themes/angles/moods lock cleanly
    parse_director_cues_from_script(scene, index=max(0, int(scene.get("scene_number") or 1) - 1))
    if not scene.get("_locked_theme"):
        if is_s1 and has_kw(narr, ("out of your comfy bed", "out of bed", "from your bed", "rời khỏi giường")) and has_kw(narr, ("teleport", "sucked", "straight into", "dịch chuyển")):
            scene["world_theme"] = "bedroom_night"
            scene["fg_container"] = "bed_blanket"
            scene["stickman_anim"] = "shock_jump"
        else:
            scene["world_theme"] = _infer_best_theme(raw_theme, bg_desc, narr, title, topic, premise=prem)

    # Guard against goofy sleep_snore ('Zzz') on frozen/dead narration
    if scene.get("stickman_anim") == "sleep_snore" and has_kw(narr, ("frozen", "corpse", "dead", "die", "unconscious", "chết", "đóng băng", "bất tỉnh")):
        scene["stickman_anim"] = "shiver_freeze" if has_kw(narr, ("frozen", "cold", "ice", "đóng băng", "lạnh")) else "faint_flat"

    # Guard against accidental teleportation to science_lab or outer_space on physics/Earth metaphors
    cur_th = scene.get("world_theme")
    if cur_th == "science_lab" and not has_kw(f"{narr} {bg_desc}", ("laboratory", "lab", "microscope", "beaker", "test tube", "scientist", "phòng thí nghiệm")):
        scene["world_theme"] = "arctic_snow" if has_kw(topic, ("everest", "mountain", "snow", "ice", "núi")) else "dramatic_void"
    elif cur_th == "outer_space" and not has_kw(f"{narr} {bg_desc}", ("outer space", "orbit", "astronaut", "mars", "galaxy", "rocket", "spacecraft", "vũ trụ", "ngoài không gian", "black hole", "starfield", "lỗ đen", "space station", "trạm vũ trụ", "phi hành gia", "helmet", "mũ bảo hiểm", "earth", "trái đất")):
        scene["world_theme"] = "arctic_snow" if has_kw(topic, ("everest", "mountain", "snow", "ice", "núi")) else "sky_clouds"

    # Keep balcony / chest-muscle growth coherent with everyday rooms instead of sci-fi labs
    if has_kw(narr, ("balcony", "ban công")):
        scene["world_theme"] = "rooftop_skyline"
        scene["lighting_mood"] = "day_sunny"
        scene["layout_variant"] = "D"
    elif has_kw(narr, ("rooftop", "sân thượng")) and not has_kw(narr, ("night", "midnight", "đêm")):
        scene["lighting_mood"] = "day_sunny"
    elif has_kw(narr, ("chest muscles", "pectoral", "breastbone", "muscles expand", "cơ ngực", "cơ bắp")) and scene["world_theme"] == "science_lab":
        scene["world_theme"] = "bathroom_mirror"

    # Resolve automatic Body State for physical morphing/overlays
    body_state = "normal"
    if has_kw(narr, ("frozen corpse", "frozen solid", "preserved by the cold", "đóng băng cứng")):
        body_state = "frozen_solid"
    elif has_kw(narr, ("chest muscles", "pectoral", "breastbone", "muscles would need to expand", "muscular", "cơ ngực", "nở cơ")):
        body_state = "chest_buff"
    elif has_kw(narr, ("scorching sun", "shadow side", "cháy nắng một nửa")):
        body_state = "thermal_split"
    elif has_kw(narr, ("twice its normal size", "stretch", "swell", "phình to", "gấp đôi")):
        body_state = "bloated_2x"
    elif has_kw(narr, ("starvation", "atrophy", "wither", "teo cơ", "gầy rộc")):
        body_state = "withered_thin"
    elif has_kw(narr, ("vaporize", "stardust", "bụi sao", "tan biến")):
        body_state = "vaporize_dust"
    scene["body_state"] = body_state

    raw_fg = str(scene.get("fg_container") or "auto").lower()
    if prem == "water_open" and raw_fg == "bathtub":
        raw_fg = "none"
    scene["fg_container"] = raw_fg if (raw_fg in FG_CONTAINERS and raw_fg != "auto") else resolve_fg_container({**scene, "fg_container": "auto"})

    raw_wl = str(scene.get("water_level") or "auto").lower()
    scene["water_level"] = raw_wl if (raw_wl in WATER_LEVELS and raw_wl != "auto") else resolve_water_level({**scene, "water_level": "auto"}, scene["fg_container"])

    raw_lq = str(scene.get("liquid_style") or "auto").lower()
    scene["liquid_style"] = raw_lq if (raw_lq in LIQUID_STYLES and raw_lq != "auto") else resolve_liquid_style({**scene, "liquid_style": "auto"})

    raw_vc = str(scene.get("visual_callout") or "auto").lower()
    scene["visual_callout"] = raw_vc if (raw_vc in VISUAL_CALLOUTS and raw_vc != "auto") else resolve_visual_callout({**scene, "visual_callout": "auto"})

    scene["ambience"] = resolve_scene_ambience({**scene, "ambience": "auto"})
    if not scene.get("lighting_mood") or scene.get("lighting_mood") == "auto":
        from modules.svg_vector_engine import _detect_lighting_mood
        scene["lighting_mood"] = _detect_lighting_mood(scene, scene["world_theme"])

    if scene["fg_container"] in ("bathtub", "glass_tank", "bed_blanket", "hospital_sheet"):
        scene["stickman_x"] = 0.5
        scene["stickman_y"] = 0.67
    elif scene["world_theme"] == "bathroom_mirror":
        # Stand on the bathroom floor beside the vanity sink, NEVER on top of the sink!
        scene["stickman_x"] = 0.23
        scene["stickman_y"] = 0.75
    elif scene["world_theme"] == "haunted_mansion" and has_kw(narr, ("mirror", "vanity", "crimson", "gương")):
        scene["stickman_x"] = 0.26
        scene["stickman_y"] = 0.72
    elif scene.get("world_physics") == "zero_gravity" or scene["world_theme"] in ("outer_space", "sky_clouds"):
        # Float in mid-frame instead of standing on Earth's horizon!
        scene["stickman_y"] = 0.52

    # Auto-resolve Bone-Anchored Interactive Story FX & Spotlight Darkness
    story_fx: list[str] = list(scene.get("story_fx") or []) if isinstance(scene.get("story_fx"), list) else []
    def _add_fx(fx_name: str):
        if fx_name not in story_fx:
            story_fx.append(fx_name)

    if has_kw(narr, ("frosty white breath", "frosty breath", "breath forms", "freezing air", "plummet", "hơi thở lạnh", "khói lạnh")):
        _add_fx("frost_breath")
        scene["stickman_anim"] = "shiver_freeze"
    if has_kw(narr, ("whispers", "whisper", "echo directly inside your ears", "calling your exact name", "thì thầm", "bên tai")):
        _add_fx("whisper_waves")
        if scene.get("stickman_anim") in ("idle_breathe", "idea_point"):
            scene["stickman_anim"] = "mind_blown"
    if has_kw(narr, ("wall shadows", "shadows detach", "clawed humanoid", "silhouettes", "bóng đen", "móng vuốt")):
        _add_fx("looming_claw_shadow")
        if scene.get("stickman_anim") in ("idle_breathe", "idea_point"):
            scene["stickman_anim"] = "panic_wave"
    if has_kw(narr, ("spectral hands", "hands burst", "gripping your ankles", "grab your ankles", "bàn tay ma", "túm cổ chân")):
        _add_fx("ankle_grab_hands")
        scene["stickman_anim"] = "panic_wave"
    if scene["world_theme"] == "pitch_black_void" or has_kw(narr, ("pitch black", "suffocating blackness", "extinguishes", "total darkness", "tối đen", "tắt phụt")):
        _add_fx("spotlight_darkness")
    scene["story_fx"] = story_fx
    # Auto-detect explicit physical pose/action choreography from action_description + narration
    action_txt = f"{scene.get('action_description') or ''} {scene.get('visual_action') or ''} {narr}".strip()
    is_fall_ep = has_kw(topic, ("fall", "fell", "plunge", "freefall", "drop", "rơi"))
    choreo = resolve_action_from_description(
        action_txt,
        current_anim=scene.get("stickman_anim"),
        index=max(0, int(scene.get("scene_number") or 1) - 1),
        action_text=f"{scene.get('action_description') or ''} {scene.get('visual_action') or ''}",
    )
    # R5-E: a choreography locked by an explicit plan @action is not
    # re-derived from narration on a later staging pass (e.g. sync).
    if not scene.get("_plan_locked_anim") and (scene.get("action_description") or scene.get("stickman_anim") in (None, "", "idle_breathe")):
        if choreo.get("stickman_anim") and choreo["stickman_anim"] != "idle_breathe":
            scene["stickman_anim"] = choreo["stickman_anim"]
    elif not scene.get("_plan_locked_anim") and choreo.get("stickman_anim") in ("freefall", "fall_tumble", "backflip_spin", "jump_leap", "walk_casual", "walk_sneak", "crawl_ground", "climb_ladder", "hero_landing", "kneel_plead", "sit_think", "kick_attack", "punch_combo", "dodge_lean", "pose_arms_crossed", "pose_victory_v"):
        scene["stickman_anim"] = choreo["stickman_anim"]

    # Fidelity: bare "rơi" must not force freefall — rocks/debris falling
    # (or falling UPWARD, "rơi ngược lên trời") are not the actor falling.
    # Only downward/actor falling cues count here.
    _debris_fall = bool(re.search(
        r"(tảng đá|đá|mảnh|cành lá|đất đá|rocks?|stones?|debris).{0,20}(rơi|fall)"
        r"|rơi (ngược|lên|tứ tung)|falling (up|upward|upwards)",
        narr.lower()))
    _fall_down = has_kw(narr, ("fall", "fell", "falling", "winds", "atmosphere",
                               "rơi tự do", "rơi xuống", "lao xuống", "đang rơi"))
    if has_kw(narr, ("plunge", "freefall", "terminal velocity", "plummet", "hurtling", "downward", "downwards", "rushing wind", "air resistance", "rơi tự do", "lao xuống")) and not has_kw(narr, ("stand up", "landed", "đứng dậy")) and not scene.get("_plan_locked_anim"):
        if scene.get("stickman_anim") != "fall_tumble":
            scene["stickman_anim"] = "freefall"
        scene["stickman_y"] = 0.28
        scene["stickman_end_y"] = 0.76
    elif scene.get("world_theme") == "sky_clouds" and (is_fall_ep or _fall_down) and not _debris_fall and scene.get("stickman_anim") not in ("none", "fly_sky", "trip_fall", "fall_tumble") and not scene.get("_plan_locked_anim"):
        scene["stickman_anim"] = "freefall"
        scene["stickman_y"] = 0.28
        scene["stickman_end_y"] = 0.76
    elif not scene.get("_plan_locked_anim") and scene.get("fg_container") in ("none", "auto", None):
        for k in ("stickman_x", "stickman_y", "stickman_end_x", "stickman_end_y", "facing"):
            if k in choreo and k not in ("stickman_anim",):
                scene.setdefault(k, choreo[k]) if k != "facing" else scene.update({k: choreo[k]})

    # Wake up in cozy bed -> ensure bed_blanket container and grounded pose
    if scene.get("world_theme") == "bedroom_night" and has_kw(narr, ("wake up", "woke up", "cozy bed", "nightmare", "giường", "tỉnh dậy")):
        scene["fg_container"] = "bed_blanket"
        scene["stickman_x"] = 0.5
        scene["stickman_y"] = 0.67
        if scene.get("stickman_anim") == "celebrate_jump":
            scene["stickman_anim"] = "shock_jump"

    # Auto-hide stickman in internal-organ / pure macro scenes where a full-body person doesn't belong
    if scene.get("world_theme") == "human_body_inside" and not has_kw(narr, ("shrunk", "tiny", "microscopic", "tí hon", "thu nhỏ")):
        scene["stickman_anim"] = "none"
    elif isinstance(scene.get("asset_directives"), dict) and scene["asset_directives"].get("show_actor") is False:
        scene["stickman_anim"] = "none"

    # Auto-resolve Modular World Recipe for novel settings when AI didn't supply one
    if not isinstance(scene.get("world_recipe"), dict):
        from modules.world_composer import infer_offline_world_recipe
        auto_wr = infer_offline_world_recipe(scene, topic)
        if auto_wr:
            scene["world_recipe"] = auto_wr

    scene["animated_assets"] = infer_animated_assets(scene)
    # Fidelity Round 3: _topic must stay present WHILE inferring assets —
    # the era gate in is_asset_allowed_for_theme reads it (a floating-
    # island episode's S08/S09 narrations never mention islands
    # themselves, so without the topic the modern airplane leaked back
    # in). Pop it only after inference, so nothing is stored.
    scene.pop("_topic", None)
    if is_s1 and scene["world_theme"] == "bedroom_night" and has_kw(narr, ("teleport", "space", "dịch chuyển")):
        from modules.vector_assets import _make_item
        scene["animated_assets"] = [_make_item("portal_vortex", x=0.78, y=0.38, zone="free", speed=1.2)]
    return scene


_STOPWORDS = frozenset({
    "a", "an", "the", "your", "my", "his", "her", "its", "our", "their",
    "giant", "massive", "huge", "tiny", "small", "big", "heavy", "single",
    "every", "all", "some", "many", "millions", "of", "in", "on", "from",
    "venomous", "feathered", "crisp", "open", "freezing", "warm", "cold", "hot",
    "new", "old", "entire", "whole", "body", "overnight", "suddenly", "straight",
})


def _extract_clean_noun(phrase: str) -> str:
    words = [w for w in re.findall(r"[a-z]+", phrase.lower()) if w not in _STOPWORDS]
    if not words:
        return ""
    w = words[-1]
    if len(w) > 4 and w.endswith("s") and not w.endswith(("ss", "us")):
        w = w[:-1]
    return w


def _resolve_rig_value(val: str) -> str:
    v = str(val or "").strip()
    if not v or v.lower() == "none":
        return ""
    from modules.iconify_engine import is_iconify_id, resolve_iconify_id
    from modules.vector_assets import VECTOR_ASSET_CATALOG
    if is_iconify_id(v) or v in VECTOR_ASSET_CATALOG:
        return v
    return resolve_iconify_id(v) or ""


def _apply_directives_from_ai(sc: dict, directives: dict, allow_network: bool = True) -> None:
    """Apply AI-supplied asset_directives directly without regex guessing."""
    from modules.iconify_engine import resolve_iconify_id
    from modules.vector_assets import _make_item

    if directives.get("show_actor") is False:
        sc["stickman_anim"] = "none"

    valid_sockets = ("back_wings", "back_pack", "hip_tail", "head_top", "face_front", "hand_dynamic")
    _FACE_WEARABLES = {"glasses", "sunglasses", "mask", "visor", "goggles", "beard", "mustache", "bandage", "eyepatch", "monocle", "vr", "helmet"}
    _HEAD_WEARABLES = {"helmet", "horns", "crown", "halo", "hat", "cap", "antenna", "antennas", "ears", "headphones"}
    rig = directives.get("rig_attachments") or {}
    if isinstance(rig, dict):
        resolved_rig: dict[str, str] = {}
        for socket, keyword in rig.items():
            if socket in valid_sockets and keyword:
                kw_low = str(keyword).strip().lower()
                if socket == "face_front" and not any(w in kw_low for w in _FACE_WEARABLES):
                    continue
                if socket == "head_top" and not any(w in kw_low for w in _HEAD_WEARABLES):
                    continue
                icon_id = _resolve_rig_value(str(keyword)) or resolve_iconify_id(str(keyword), allow_network=allow_network)
                if icon_id:
                    resolved_rig[socket] = icon_id
        if resolved_rig:
            cur = dict(sc.get("rig_attachments") or {})
            cur.update(resolved_rig)
            sc["rig_attachments"] = cur

    assets = directives.get("animated_assets") or []
    cur_theme = str(sc.get("world_theme") or "").lower()
    # R5-E: a plan-level prop:/gfx: none suppresses directive assets too.
    if sc.get("_plan_no_props") or sc.get("_plan_no_gfx"):
        assets = []
    _BLOCKED_AI_KWS = {
        "human", "people", "person", "group", "life", "body", "system", "ultimate",
        "failure", "dehydration", "water", "moisture", "health", "organ", "sparkle",
    }
    if isinstance(assets, list) and assets and cur_theme not in (
        "human_body_inside", "inside_brain", "bloodstream", "stomach_interior", "lungs_airway", "cellular_micro"
    ):
        built = []
        seen_ids = {a.get("asset") for a in (sc.get("animated_assets") or []) if isinstance(a, dict)}
        for a in assets:
            if not isinstance(a, dict):
                continue
            kw = str(a.get("keyword") or "").strip()
            if not kw or any(w in _BLOCKED_AI_KWS for w in kw.lower().split()):
                continue
            icon_id = _resolve_rig_value(kw) or resolve_iconify_id(kw, allow_network=allow_network)
            if not icon_id:
                continue
            if icon_id not in seen_ids:
                seen_ids.add(icon_id)
                _LARGE_KW = (
                    "dragon", "whale", "elephant", "shark", "dinosaur", "rex", "mammoth", "kraken",
                    "monster", "giant", "rocket", "submarine", "spaceship", "castle", "pyramid",
                    "train", "ship", "tank", "truck", "volcano", "phoenix", "robot", "mech",
                )
                kw_l = kw.lower()
                s_mult = 2.2 if (icon_id.startswith("ico__") and any(w in kw_l for w in _LARGE_KW)) else 1.0
                built.append(_make_item(
                    icon_id,
                    motion=str(a.get("motion") or "float_bob"),
                    layer=str(a.get("layer") or "front"),
                    size_mult=s_mult,
                ))
        if built:
            sc["animated_assets"] = built + list(sc.get("animated_assets") or [])


def _apply_continuity_rules(topic: str, scenes: list[dict], all_txt: str) -> None:
    """Propagate location bg_seed, weather, lighting_mood, persistent rig_attachments, and giant/tiny scale."""
    from modules.foreground_rig import has_kw

    # 1. Propagate persistent character rigs forward across scenes
    persistent_sockets = ("back_wings", "back_pack", "hip_tail", "head_top", "face_front")
    ep_rig: dict[str, str] = {}
    for sc in scenes:
        cur = sc.get("rig_attachments")
        if isinstance(cur, dict):
            for sk in persistent_sockets:
                if cur.get(sk) and sk not in ep_rig:
                    ep_rig[sk] = cur[sk]
        if ep_rig:
            merged = dict(cur) if isinstance(cur, dict) else {}
            for sk, sv in ep_rig.items():
                merged.setdefault(sk, sv)
            sc["rig_attachments"] = merged

    # 2. Location bg_seed, weather, and lighting_mood continuity across consecutive scenes
    prev_theme = None
    prev_seed = None
    prev_mood = None
    prev_weather = None
    for sc in scenes:
        cur_theme = sc.get("world_theme")
        if cur_theme and cur_theme == prev_theme and prev_seed is not None:
            # Placeholder filler scenes (needs_review) keep their own distinct
            # seed so they do not render pixel-identical to the previous shot;
            # mood/weather continuity below still applies to them.
            if not sc.get("needs_review"):
                sc["bg_seed"] = prev_seed
            if (not sc.get("lighting_mood") or sc.get("lighting_mood") == "auto") and prev_mood:
                sc["lighting_mood"] = prev_mood

        if cur_theme == "bedroom_night" and prev_mood == "day_sunny" and not has_kw(str(sc.get("narration") or ""), ("night", "midnight", "sleep", "đêm")):
            sc["lighting_mood"] = "day_sunny"

        hints = sc.get("bg_detail_hints")
        if isinstance(hints, dict):
            w = hints.get("weather")
            if w:
                prev_weather = w
            elif prev_weather and cur_theme == prev_theme and not has_kw(str(sc.get("narration") or ""), ("sunny", "clear sky", "nắng đẹp", "tạnh mưa")):
                hints["weather"] = prev_weather
        elif prev_weather and cur_theme == prev_theme:
            sc["bg_detail_hints"] = {"weather": prev_weather}

        prev_theme = cur_theme
        prev_seed = sc.get("bg_seed")
        prev_mood = sc.get("lighting_mood")

    # 3. Episode Color Script Progression (prevent monotonous '1 màu' across shots!)
    horror_arc = ("midnight_indigo", "midnight_indigo", "crimson_noir", "frost_cyan", "shadow_violet", "shadow_violet", "amber_panic", "crimson_noir", "pitch_black_red", "pitch_black_red")
    cinema_arc = ("midnight_indigo", "golden_cinema", "frost_cyan", "emerald_toxic", "cyber_magenta", "amber_panic")
    is_horror_ep = has_kw(all_txt, ("haunted", "mansion", "ghost", "spectral", "horror", "nightmare", "pitch black", "ma ám", "kinh dị", "ác mộng"))
    for idx_s, sc in enumerate(scenes):
        hints = dict(sc.get("bg_detail_hints") or {})
        if not hints.get("color_palette"):
            if is_horror_ep or sc.get("world_theme") in ("haunted_mansion", "pitch_black_void"):
                hints["color_palette"] = horror_arc[idx_s % len(horror_arc)]
                # Vary sub-layouts A/B/C/D across consecutive haunted_mansion shots so rooms look distinct!
                if sc.get("world_theme") == "haunted_mansion":
                    sc["layout_variant"] = ("A", "B", "C", "D")[idx_s % 4]
            elif hints.get("atmosphere") in ("horror", "tense", "epic"):
                hints["color_palette"] = cinema_arc[idx_s % len(cinema_arc)]
        sc["bg_detail_hints"] = hints

    is_giant_ep = has_kw(all_txt, ("size of a skyscraper", "giant", "grew to the size", "khổng lồ", "cao bằng tòa nhà")) and not has_kw(topic, ("wing", "wings", "eagle", "mọc cánh"))
    for sc in scenes:
        n_low = str(sc.get("narration") or "").lower()
        if has_kw(n_low, ("normal size right inside", "giant baby", "baby's crib", "shrunk", "microscopic", "ant size", "tí hon")):
            sc["scale_mode"] = "tiny"
            sc["stickman_scale"] = 0.45
            if has_kw(n_low, ("crib", "cũi")) and not sc.get("_plan_locked_theme"):
                sc["world_theme"] = "bedroom_night"
                sc["fg_container"] = "bed_blanket"
        elif is_giant_ep or has_kw(n_low, ("skyscraper", "giant ankles", "grab an entire", "tiny rolling toys", "tiny helicopters")):
            sc["scale_mode"] = "giant"
            sc["stickman_scale"] = 2.45
            sc["stickman_y"] = 0.62
            for ast in sc.get("animated_assets") or []:
                if ast.get("asset") in ("car_yellow", "car_teal", "car_sport", "bus_city", "helicopter_far", "airplane_far", "delivery_scooter"):
                    ast["size_mult"] = 0.38


def apply_episode_rig_and_props(topic: str, scenes: list[dict], allow_network: bool = True) -> None:
    """Attach persistent bone-socket transformations & Open-Vocabulary Iconify props across all scenes."""
    from modules.foreground_rig import has_kw
    from modules.iconify_engine import resolve_iconify_id
    from modules.vector_assets import _make_item

    all_txt = f"{topic} " + " ".join(str(s.get("narration") or "") for s in scenes)
    all_low = all_txt.lower()
    ep_rig: dict[str, str] = {}

    def _r_ico(kw: str) -> Optional[str]:
        return resolve_iconify_id(kw, allow_network=allow_network)

    # First apply AI-generated asset_directives for scenes that have them
    scenes_needing_fallback = []
    for sc in scenes:
        directives = sc.get("asset_directives")
        if isinstance(directives, dict) and (directives.get("rig_attachments") or directives.get("animated_assets")):
            _apply_directives_from_ai(sc, directives, allow_network=allow_network)
        else:
            scenes_needing_fallback.append(sc)

    if not scenes_needing_fallback:
        _apply_continuity_rules(topic, scenes, all_txt)
        return

    # 1. Resolve any LLM-supplied rig_attachments nouns/IDs first
    valid_sockets = ("back_wings", "back_pack", "hip_tail", "head_top", "face_front", "hand_dynamic")
    for sc in scenes:
        raw_rig = sc.get("rig_attachments")
        if isinstance(raw_rig, dict):
            resolved_sc: dict[str, str] = {}
            for sk, sv in raw_rig.items():
                if sk in valid_sockets and sv:
                    rid = _resolve_rig_value(str(sv))
                    if rid:
                        resolved_sc[sk] = rid
                        ep_rig.setdefault(sk, rid)
            sc["rig_attachments"] = resolved_sc

    # 2. Universal Pattern Extraction (fallback for legacy/offline scripts)
    if "back_wings" not in ep_rig and has_kw(all_txt, ("wing", "wings", "feathered wings", "winged", "mọc cánh", "đôi cánh")):
        if has_kw(all_txt, ("bat", "demon", "devil", "evil", "dơi", "ác quỷ")):
            ep_rig["back_wings"] = "ico__game-icons__evil-wings"
        elif has_kw(all_txt, ("fairy", "butterfly", "tiên", "bướm")):
            ep_rig["back_wings"] = "ico__game-icons__fairy-wings"
        else:
            ep_rig["back_wings"] = "ico__game-icons__angel-wings"
    if "hip_tail" not in ep_rig:
        m_tail = re.search(r"\b(?:with\s+a|had\s+a|grow\s+a|grew\s+a)?\s*([a-z\s]{2,24}?)\s+tail\b", all_low)
        if m_tail or has_kw(all_txt, ("đuôi bọ cạp", "mọc đuôi")):
            q_t = _extract_clean_noun(m_tail.group(1)) if m_tail else "scorpion"
            ep_rig["hip_tail"] = _r_ico(q_t or "scorpion") or ""
    if "back_pack" not in ep_rig:
        m_bp = re.search(r"\b(?:wearing\s+a|with\s+a|strapped\s+to\s+a)\s+(jetpack|backpack|parachute|cape|turtle shell|shell)\b", all_low)
        if m_bp:
            ep_rig["back_pack"] = _r_ico(m_bp.group(1)) or ""
    if "head_top" not in ep_rig:
        m_ht = re.search(r"\b(?:wearing\s+a|grow|grew|with)\s+(?:a\s+)?(?:[a-z]+\s+){0,1}(helmet|horns|antennas|crown|halo|hat)\b", all_low)
        if m_ht:
            ep_rig["head_top"] = _r_ico(m_ht.group(1)) or ""
        elif has_kw(all_txt, ("horns", "demon horns", "mọc sừng")):
            ep_rig["head_top"] = _r_ico("horns") or ""
    if "face_front" not in ep_rig:
        m_face = re.search(r"\bhead\s+(?:turns?|turned|becomes?|became)\s+into\s+(?:a|an)\s+([a-z\s]{2,20})\b", all_low)
        if m_face:
            q_f = _extract_clean_noun(m_face.group(1))
            if q_f:
                ep_rig["face_front"] = _r_ico(q_f) or ""

    ep_rig = {k: v for k, v in ep_rig.items() if v}

    for sc in scenes_needing_fallback:
        if ep_rig:
            cur = dict(sc.get("rig_attachments") or {})
            for k, v in ep_rig.items():
                cur.setdefault(k, v)
            sc["rig_attachments"] = cur

        # R5-E: a plan-level prop:/gfx: none suppresses every
        # narration-driven asset insertion below (rig attachments
        # above are character-worn and stay).
        if sc.get("_plan_no_props") or sc.get("_plan_no_gfx"):
            continue

        n_txt = str(sc.get("narration") or "").lower()
        # LLM dynamic_prop support
        dyn = sc.get("dynamic_prop")
        if isinstance(dyn, dict) and dyn.get("keyword"):
            d_id = _resolve_rig_value(str(dyn["keyword"]))
            d_mode = str(dyn.get("mode") or "float_bob")
            if d_mode not in ("float_bob", "floor_carpet", "item_rain"):
                d_mode = "float_bob"
            if d_id:
                sc["animated_assets"].insert(0, _make_item(d_id, motion=d_mode, layer="front"))

        # Universal "raining <X> / <X> rained from the sky"
        m_rain = re.search(r"\b([a-z]+)\s+rained\s+from\s+the\s+sky\b|\braining\s+([a-z]+)\b", n_txt)
        if m_rain:
            noun = _extract_clean_noun(m_rain.group(1) or m_rain.group(2))
            if noun and noun not in ("water", "rain"):
                r_id = _r_ico(noun)
                if r_id:
                    sc["animated_assets"] = [_make_item(r_id, motion="item_rain", layer="front"), _make_item(r_id, motion="floor_carpet", layer="front")]
                    continue

        # Universal "carpets ... in <X>" or feather shedding
        if has_kw(n_txt, ("feather", "feathers", "molting", "shed", "lông vũ", "thay lông", "rụng lông")):
            f_id = _r_ico("feather")
            if f_id:
                if has_kw(n_txt, ("carpet", "carpets", "entire house", "floor", "shed every", "phủ kín", "sàn nhà", "rụng")):
                    sc["animated_assets"] = [_make_item(f_id, motion="floor_carpet", layer="front"), _make_item(f_id, motion="item_rain", layer="front")]
                else:
                    sc["animated_assets"].insert(0, _make_item(f_id, motion="item_rain", layer="front"))
        else:
            m_carp = re.search(r"\b(?:carpets?|covered|filled)\s+(?:your|the)\s+(?:entire\s+)?(?:house|floor|room|street)\s+(?:in|with)\s+([a-z\s]{2,22})\b", n_txt)
            if m_carp:
                c_noun = _extract_clean_noun(m_carp.group(1))
                c_id = _r_ico(c_noun) if c_noun else None
                if c_id:
                    sc["animated_assets"] = [_make_item(c_id, motion="floor_carpet", layer="front")]

        if has_kw(n_txt, ("shower", "vòi sen")):
            sh_id = _r_ico("shower")
            if sh_id:
                sc["animated_assets"].insert(0, _make_item(sh_id, x=0.22, y=0.28, motion="sway", layer="front"))
        m_hold = re.search(r"\bholding\s+(?:a|an)\s+([a-z]+)\b", n_txt)
        if m_hold:
            h_id = _r_ico(_extract_clean_noun(m_hold.group(1)))
            if h_id:
                cur = dict(sc.get("rig_attachments") or {})
                cur.setdefault("hand_dynamic", h_id)
                sc["rig_attachments"] = cur

    _apply_continuity_rules(topic, scenes, all_txt)


def sync_project_context(project: dict, use_ai: bool = True) -> dict:
    """
    Use AI Holistic Story Reading (+ strict word-boundary validation) to align all scenes'
    world_theme, lighting_mood, fg_container, water_level, liquid_style, visual_callout & stickman_anim
    directly to the user's Topic and each shot's exact spoken narration.
    """
    from modules.foreground_rig import FG_CONTAINERS, LIQUID_STYLES, VISUAL_CALLOUTS, WATER_LEVELS, has_kw
    from modules.svg_vector_engine import LIGHTING_MOODS

    topic = str(project.get("topic") or project.get("title") or "")
    scenes = project.get("scenes") or []
    if not scenes:
        return project
    premise = detect_episode_premise(topic, scenes)

    # Reset stale overrides before syncing
    for sc in scenes:
        for k in ("fg_container", "water_level", "liquid_style", "visual_callout"):
            sc[k] = "auto"

    if use_ai:
        try:
            shots_summary = "\n".join(
                f"[{i+1}] theme={s.get('world_theme', '')} | bg={s.get('bg_description', '')} | {s.get('narration', '')}"
                for i, s in enumerate(scenes)
            )
            sys_p = (
                "You are a precise 2D visual storyboard context analyzer. Output ONLY valid JSON. "
                "Read the user's original TOPIC and all shot narrations carefully as ONE connected story.\n"
                "Rules:\n"
                "1. Stay faithful to the user's TOPIC! If TOPIC says 'ngâm mình trong nước / in water / underwater / đáy hồ' WITHOUT saying 'bồn tắm / bathtub', "
                "use world_theme='underwater_ocean' or 'swimming_pool' with fg_container='none' and water_level='full_submerged' or 'chest' — NEVER use 'bathtub' or 'flooded_room'!\n"
                "2. Keep location continuity across biological/scientific explanation lines; use visual_callout to show internal effects (wrinkled skin, bacteria, temperature, DNA, heart, brain) instead of teleporting to unrelated rooms!\n"
                "3. THEME vs DESCRIPTION CROSS-CHECK: for each shot, compare bg_description with world_theme. If bg_description names sea/shore/island/cliff/sand but world_theme is haunted_mansion, underground_bunker or dramatic_void, FIX world_theme to the matching coastal/outdoor theme (nature_park, underwater_ocean or sky_clouds) — never keep a theme the description contradicts.\n"
                "4. LOCATION CONTINUITY: shots whose bg_description describes the same place MUST share one world_theme. If shot N and shot N+1 share location words (same beach, same cave, same room), force the same world_theme on both.\n"
                "5. Do NOT change a world_theme that already matches its bg_description. Only fix contradictions."
            )
            usr_p = (
                f"ORIGINAL USER TOPIC: \"{topic}\"\n"
                f"Detected premise: {premise}\n"
                f"Shots:\n{shots_summary}\n\n"
                f"Allowed world_theme: {', '.join(WORLD_THEMES)}\n"
                f"Allowed lighting_mood: {', '.join(k for k in LIGHTING_MOODS if k != 'auto')}\n"
                f"Allowed fg_container: {', '.join(k for k in FG_CONTAINERS if k != 'auto')}\n"
                f"Allowed water_level: {', '.join(k for k in WATER_LEVELS if k != 'auto')}\n"
                f"Allowed liquid_style: {', '.join(k for k in LIQUID_STYLES if k != 'auto')}\n"
                f"Allowed visual_callout: {', '.join(k for k in VISUAL_CALLOUTS if k != 'auto')}\n"
                f"Allowed stickman_anim: {', '.join(STICKMAN_ANIMS)}\n\n"
                "Return JSON: {\"shots\": [{\"world_theme\": \"...\", \"lighting_mood\": \"...\", \"fg_container\": \"...\", "
                "\"water_level\": \"...\", \"liquid_style\": \"...\", \"visual_callout\": \"...\", \"stickman_anim\": \"...\", "
                "\"action_description\": \"Cụ thể tư thế và chuyển động của nhân vật (VD: Nhảy vọt từ trái sang phải / Rơi lộn vòng / Ngồi chống cằm suy tư)\", "
                "\"facing\": \"front|side_right|side_left|back_ots|silhouette\", "
                "\"rig_attachments\": {\"back_wings|back_pack|hip_tail|head_top|face_front|hand_dynamic\": \"<1-word english noun>\"}, "
                "\"dynamic_prop\": {\"keyword\": \"<1-word english noun>\", \"mode\": \"float_bob|floor_carpet|item_rain\"}}]}"
            )
            raw, _ = _call_llm(sys_p, usr_p, temperature=0.25)
            ai_shots = _extract_json(raw).get("shots", [])
            for idx, sc in enumerate(scenes):
                if idx < len(ai_shots) and isinstance(ai_shots[idx], dict):
                    ad = ai_shots[idx]
                    if ad.get("world_theme") in WORLD_THEMES:
                        sc["world_theme"] = ad["world_theme"]
                    if ad.get("lighting_mood") in LIGHTING_MOODS:
                        sc["lighting_mood"] = ad["lighting_mood"]
                    if ad.get("fg_container") in FG_CONTAINERS:
                        sc["fg_container"] = ad["fg_container"]
                    if ad.get("water_level") in WATER_LEVELS:
                        sc["water_level"] = ad["water_level"]
                    if ad.get("liquid_style") in LIQUID_STYLES:
                        sc["liquid_style"] = ad["liquid_style"]
                    if ad.get("visual_callout") in VISUAL_CALLOUTS:
                        sc["visual_callout"] = ad["visual_callout"]
                    if ad.get("stickman_anim") in STICKMAN_ANIMS or ad.get("stickman_anim") == "none":
                        sc["stickman_anim"] = ad["stickman_anim"]
                    if isinstance(ad.get("action_description"), str) and ad["action_description"].strip():
                        sc["action_description"] = ad["action_description"].strip()
                    if ad.get("facing") in ("front", "side_right", "side_left", "back_ots", "silhouette"):
                        sc["facing"] = ad["facing"]
                    if isinstance(ad.get("rig_attachments"), dict):
                        sc["rig_attachments"] = ad["rig_attachments"]
                    if isinstance(ad.get("dynamic_prop"), dict):
                        sc["dynamic_prop"] = ad["dynamic_prop"]
        except Exception:
            pass

    from modules.vector_assets import assign_episode_assets
    from modules.scene_architect import think_and_architect_episode
    for sc in scenes:
        infer_story_staging(sc, topic, premise=premise)
        sc["image_seed"] = int(sc.get("image_seed") or 1) + 1
    assign_episode_assets(scenes)
    apply_episode_rig_and_props(topic, scenes, allow_network=use_ai)
    think_and_architect_episode(topic, scenes, use_ai=use_ai)
    auto_direct_cameras(scenes)
    return project


def _sanitize_bg_description(raw_desc: str, fallback_theme: str) -> str:
    """Ensure bg_description contains no character/stickman/person nouns."""
    text = (raw_desc or "").strip()
    if not text:
        return fallback_theme.replace("_", " ")
    # Strip stray character references if an LLM forgets layer separation
    text = re.sub(
        r"\b(a|the)?\s*(white\s+)?(stickman|stick\s*figure|character|person|man|woman|boy|girl|he|she)\b",
        "",
        text,
        flags=re.IGNORECASE,
    )
    text = re.sub(r"\s{2,}", " ", text).strip(" ,.-")
    return text or fallback_theme.replace("_", " ")


def _ensure_scene_objects(sc_obj: dict, raw_sc: dict) -> list[dict]:
    """Deterministic scene-diagram fallback for one storyboard scene.

    The storyboard's per-shot diagram (``scene_objects``) is
    mandatory: the LLM's own entries are normalised by the shared
    helper, and entries missing from the LLM return are completed
    from bg_description ONLY (``scene_objects_from_bg``) — never
    from narration or title, which describe concepts, not places.
    Drops are recorded on ``scene_object_reasons`` for QA
    visibility. Narration / voice / subtitle fields are never read
    or written here.
    """
    try:
        from modules.world_composer import normalize_scene_objects, scene_objects_from_bg
    except Exception:
        return []
    raw_list = raw_sc.get("scene_objects") if isinstance(raw_sc, dict) else None
    raw_list = raw_list if isinstance(raw_list, list) else []
    named = {str(e.get("query") or "").strip().lower()
             for e in raw_list if isinstance(e, dict)}
    combined = list(raw_list)
    for entry in scene_objects_from_bg(str(sc_obj.get("bg_description") or "")):
        if str(entry.get("query") or "").lower() not in named:
            combined.append(entry)
    objs, reasons = normalize_scene_objects(combined, sc_obj)
    if reasons:
        sc_obj["scene_object_reasons"] = reasons
    return objs


def build_scene_prompts(
    visual_action: str,
    background: str,
    camera_motion: str,
    character_desc: str = DEFAULT_CHARACTER,
    style_preset: str = "cartoon2d",
) -> tuple[str, str]:
    """Build character-free background image prompt + legacy video prompt."""
    preset = STYLE_PRESETS.get(style_preset, STYLE_PRESETS["cartoon2d"])
    char = (character_desc or preset["char_desc"]).strip().rstrip(".")
    action = visual_action.strip().rstrip(".")
    bg = _sanitize_bg_description(background, "cartoon room").rstrip(".")
    cam_label = camera_motion.replace("_", " ")

    image_prompt = generate_bg_prompt(bg)
    video_prompt = (
        f"A {char} {action} inside stylized {bg}. Camera: {cam_label}. "
        "Smooth expressive body animation, consistent character design, no lip sync, no realistic humans, vertical 9:16."
    )
    return image_prompt, video_prompt


TOPIC_GENRE_PROMPTS = {
    "mixed": (
        "Generate 6 wildly different high-CTR viral YouTube Shorts topics — ONE from each distinct genre:\n"
        "1) Dark Psychology / Mind Glitch (why people/brains do something weird)\n"
        "2) Survival / Extreme Disaster (split-second survival rule or terrifying scenario)\n"
        "3) Finance / Modern Trap (money, career, or tech paradox)\n"
        "4) Mystery / Creepy Unexplained (eerie true phenomenon or unsettling question)\n"
        "5) Absurd Comedy / Relatable Daily Chaos (funny escalating everyday situation)\n"
        "6) Weird History / Nature / Sci-Fi (bizarre historical fact, animal superpower, or cosmic twist)\n"
        "STRICTLY FORBIDDEN: Do NOT repeat 'What if you didn't eat/drink/sleep for X days' or repetitive medical fasting clichés."
    ),
    "what_if": (
        "Generate 6 fresh, mind-bending 'What If' sci-fi, physics, superpower, or global-scale hypothetical YouTube Shorts topics "
        "(avoid repetitive fasting/dehydration topics)."
    ),
    "psychology": (
        "Generate 6 gripping Dark Psychology, cognitive bias, social manipulation, or brain-trick YouTube Shorts topics "
        "(hooks like 'Why your brain...', 'The psychological trick that...', '3 signs someone is...')."
    ),
    "mystery_horror": (
        "Generate 6 chilling Mystery, creepy true-phenomenon, liminal space, or eerie survival-rule YouTube Shorts topics "
        "(hooks that trigger instant curiosity without gore)."
    ),
    "survival": (
        "Generate 6 high-stakes Survival & Disaster YouTube Shorts topics "
        "(plane emergency, rip current, elevator drop, avalanche, lightning, lost in desert/jungle — focus on what actually saves your life)."
    ),
    "history_myth": (
        "Generate 6 bizarre True History, ancient trap/invention, or famous myth-busting YouTube Shorts topics "
        "that sound fake but are 100% real."
    ),
    "finance_life": (
        "Generate 6 sharp Money, Career, Productivity Paradox, or Modern Consumer Trap YouTube Shorts topics "
        "(why prices/subscriptions/habits trick us, relatable office/work truths)."
    ),
    "comedy_daily": (
        "Generate 6 hilarious, relatable everyday-life stickman comedy Shorts topics "
        "(awkward social moments, overthinking at 2AM, terrible luck, office/school/dating chaos)."
    ),
    "nature_science": (
        "Generate 6 astonishing Wild Nature, deep-ocean creature, extreme weather, or weird science YouTube Shorts topics."
    ),
}


def suggest_topics(
    language: str = "English",
    genre: str = "mixed",
    recent_topics: Optional[list[str]] = None,
    api_key: Optional[str] = None,
) -> dict:
    lang_note = "English" if language.lower().startswith("en") else "Vietnamese"
    genre_key = str(genre or "mixed").strip().lower()
    genre_inst = TOPIC_GENRE_PROMPTS.get(genre_key, TOPIC_GENRE_PROMPTS["mixed"])
    avoid_block = ""
    if recent_topics:
        cleaned = [str(t).strip() for t in recent_topics if str(t).strip()][:12]
        if cleaned:
            avoid_block = "\nDo NOT repeat or closely paraphrase these recent topics:\n- " + "\n- ".join(cleaned)

    user_prompt = f"""{genre_inst}
Language: {lang_note} (write ALL 6 topics naturally in {lang_note}, punchy under 16 words each, varied hook styles — NOT all starting with the same phrase).{avoid_block}
Return ONLY valid JSON:
{{"topics": ["...", "...", "...", "...", "...", "..."]}}"""
    raw, model_used = _call_llm(
        "You are a viral YouTube Shorts creative strategist across many genres. Output valid JSON only.",
        user_prompt,
        api_key=api_key,
        temperature=0.95,
    )
    data = _extract_json(raw)
    return {"topics": data.get("topics", [])[:6], "genre": genre_key, "model_used": model_used}


def generate_shorts_metadata(
    topic: str,
    scenes: list[dict],
    language: str = "English",
    api_key: Optional[str] = None,
) -> dict:
    """Generate 3 viral YouTube Shorts titles + concise description & hashtags for the finished clip."""
    clean_topic = str(topic or "").strip() or "What happens next?"
    lang_clean = str(language or "").strip()
    lang_low = lang_clean.lower()
    if lang_low:
        is_vi = lang_low.startswith("vi") or "tiếng việt" in lang_low
        lang_note = "Vietnamese" if is_vi else ("English" if lang_low.startswith("en") else lang_clean)
    else:
        is_vi = bool(
            re.search(r"[àáạảãâầấậẩẫăằắặẳẵèéẹẻẽêềếệểễìíịỉĩòóọỏõôồốộổỗơờớợởỡùúụủũưừứựửữỳýỵỷỹđ]", clean_topic, re.I)
        )
        lang_note = "Vietnamese" if is_vi else "English"
    script_excerpt = " | ".join(
        str(sc.get("narration") or "").strip()
        for sc in (scenes or [])[:8]
        if str(sc.get("narration") or "").strip()
    )[:750]

    prompt = (
        f"Topic: \"{clean_topic}\"\n"
        f"Story summary: {script_excerpt or clean_topic}\n"
        f"REQUIRED Output language: {lang_note}\n\n"
        f"STRICT RULE: Write ALL 3 titles and the caption STRICTLY in {lang_note}. "
        f"Even if the Topic/Summary uses another language, translate and craft natural {lang_note} Shorts titles!\n"
        "Create 3 high-CTR, scroll-stopping YouTube Shorts titles (<= 62 chars each, punchy curiosity/shock hook) "
        "and 1 short viral caption + 5 relevant hashtags (must include #shorts).\n"
        "Return ONLY valid JSON:\n"
        "{\"titles\": [\"Title 1\", \"Title 2\", \"Title 3\"], "
        "\"description\": \"Short hook caption... #shorts #science #whatif #animation #viral\"}"
    )
    try:
        raw, model_used = _call_llm(
            "You are a viral YouTube Shorts packaging strategist. Output valid JSON only.",
            prompt,
            api_key=api_key,
            temperature=0.82,
        )
        data = _extract_json(raw)
        titles = [str(x).strip() for x in (data.get("titles") or []) if str(x).strip()][:3]
        desc = str(data.get("description") or "").strip()
        if titles:
            return {"titles": titles, "description": desc, "model_used": model_used}
    except Exception:
        pass

    # Deterministic offline viral fallback when no API key / network fails
    base = clean_topic.rstrip("?.! ")
    if is_vi:
        titles = [
            f"{base[:48]} — Cái Kết Bất Ngờ!",
            f"Điều Gì Xảy Ra Khi {base[:42]}?",
            f"Đừng Thử: {base[:46]}!",
        ]
        desc = f"{clean_topic} 😱 Xem đến giây cuối để thấy cơ thể phản ứng thế nào! #shorts #kienthuc #hoathinh2d #giaitri #trending"
    else:
        titles = [
            f"{base[:48]} (Shocking Ending!)",
            f"What Actually Happens: {base[:36]}",
            f"Never Do This: {base[:42]}!",
        ]
        desc = f"{clean_topic} 😱 Wait until the final second! #shorts #whatif #science #animation #viral"
    return {"titles": titles, "description": desc, "model_used": "offline-pack"}


def generate_storyboard(
    topic: str,
    num_scenes: int = 6,
    language: str = "English",
    character_desc: str = DEFAULT_CHARACTER,
    api_key: Optional[str] = None,
    style_preset: str = "cartoon2d",
    system_rules: Optional[str] = None,
    camera_plan: Optional[str] = None,
) -> dict:
    t0 = time.time()
    num_scenes = max(3, min(20, int(num_scenes)))
    extra_rules = f"\nAdditional user directing rules:\n{system_rules.strip()}" if system_rules and system_rules.strip() else ""
    if camera_plan and camera_plan.strip():
        extra_rules += f"\nMANDATORY SHOT-BY-SHOT CAMERA, SETTING & MOVEMENT PLAN (strictly follow each shot's exact location/setting, camera angle, and movement from S01 to S{num_scenes:02d} — never move S01 onto a ship/room if S01 describes open sea/valley/etc.):\n{camera_plan.strip()}"

    themes_str = ", ".join(f'"{x}"' for x in WORLD_THEMES)
    phys_str = ", ".join(f'"{x}"' for x in WORLD_PHYSICS)
    shots_str = ", ".join(f'"{x}"' for x in SHOT_TYPES)
    anims_str = ", ".join(f'"{x}"' for x in STICKMAN_ANIMS)
    cams_str = ", ".join(f'"{x}"' for x in CAMERA_MOTIONS)
    sfx_str = ", ".join(f'"{x}"' for x in SFX_CHOICES)
    catalog_str = ", ".join(f'"{k}"' for k in sorted(VECTOR_ASSET_CATALOG))

    user_prompt = f"""Direct a {num_scenes}-scene layered 2D Cartoon YouTube Shorts episode about: "{topic}"
Narration language: {language}

Allowed world_theme values: {themes_str}
Allowed world_physics values: {phys_str}
Allowed shot_type values: {shots_str}
Allowed stickman_anim values: {anims_str}, "none" (use "none" when the shot is inside the body/organs like human_body_inside, or a pure object/macro/diagram shot where a full-body stickman does NOT belong!)
Allowed camera_motion values: {cams_str}
Allowed sfx values: {sfx_str}
Allowed animated_assets keywords (catalog ONLY — any other keyword is rerouted to world_recipe.focal_props, never kept as an animated asset): {catalog_str}
Allowed bg_detail_hints values: "special_elements" ONLY from ["cracked_ceiling", "broken_window", "puddle", "graffiti", "smoke", "fire", "palm_tree", "treasure_chest", "gold_coins", "anchor", "barrel", "stalagmite", "crystal_cluster", "torch_wall", "ship_wheel", "lifebuoy", "seagull", "sand_dune", "wooden_sign", "hanging_lantern"] — each item is either the bare key string OR an object {{"key": "<key>", "x": 0..1, "y": 0..1, "scale": 0.25..3.0}} to place/resize it on the 1080x1920 canvas (x/y normalized; omit x/y to use the default anchor); "weather" ONLY "rain"|"storm"|"snow"|"fog"|"none"; "atmosphere" ONLY "calm"|"tense"|"horror"|"epic"|"comedy"; "color_palette" ONLY "midnight_indigo"|"crimson_noir"|"frost_cyan"|"shadow_violet"|"amber_panic"|"pitch_black_red"|"emerald_toxic"|"golden_cinema"; "depth_focus" ONLY "near"|"mid"|"far".

Return ONLY valid JSON matching this schema:
{{
  "title": "Short catchy video title",
  "scenes": [
    {{
      "scene_number": 1,
      "title": "Cursed shore",
      "narration": "What if a cursed pirate treasure waited on this foggy shore for three hundred years?",
      "world_theme": "nature_park",
      "world_physics": "normal",
      "shot_type": "wide",
      "stickman_anim": "walk_casual",
      "action_description": "Walk left-to-right along the wet sand, from x 0.22 to x 0.78, scanning the cliffs",
      "facing": "side_right",
      "camera_motion": "pan_right",
      "sfx": "suspense_sting",
      "bg_description": "FOREGROUND: wet sand with scattered shells and a half-buried treasure chest. MIDGROUND: jagged grey cliffs and ancient stone monoliths wrapped in fog. BACKGROUND: misty island shore, dark ominous clouds, faint moon. LIGHT: cold moonlight from upper left. PALETTE: slate grey, deep teal, bone white.",
      "asset_directives": {{
        "rig_attachments": {{"back_wings": null, "back_pack": null, "hip_tail": null, "head_top": null, "face_front": null, "hand_dynamic": null}},
        "animated_assets": [{{"keyword": "cloud_storm", "motion": "drift_rtl", "layer": "behind", "density": "medium"}}],
        "semantic_tags": ["island_shore"]
      }},
      "bg_detail_hints": {{
        "weather": "fog",
        "special_elements": [],
        "atmosphere": "tense",
        "depth_focus": "mid",
        "time_override": null,
        "color_palette": "frost_cyan"
      }},
      "world_recipe": {{"shell": "outdoor_open", "wall_mat": "none", "floor_mat": "sand_dune", "horizon": "ocean_waves", "sky": "storm_overcast", "arch_modules": [], "focal_props": [{{"query": "treasure chest", "slot": "left_floor", "scale": 1.2}}, {{"query": "palm tree", "slot": "right_floor", "scale": 1.1}}]}},
      "scene_objects": [{{"query": "treasure chest", "x": 0.22, "y": 0.78, "w": 0.20, "h": 0.13, "layer": "foreground"}}, {{"query": "cliff", "x": 0.55, "y": 0.55, "w": 0.55, "h": 0.42, "layer": "midground"}}],
      "shot_spec": {{"objects": [{{"asset": "treasure chest", "layer": "foreground", "slot": {{"x": 0.22, "y": 0.78}}, "scale": 1.0, "depth": 0.9, "primary": true}}], "character": {{"action": "walk_casual", "start_x": 0.22, "start_y": 0.67, "end_x": 0.78, "end_y": 0.67, "facing": "side_right"}}, "camera": {{"framing": "wide", "movement": "pan_right", "zoom": null}}, "theme": {{"family": "nature_park", "palette": "frost_cyan", "light": "day_sunny"}}, "physics": "normal", "fx": []}}
    }}
  ]
}}
For each scene, ALWAYS fill:
1. "shot_type" & "camera_motion": Match cinematography to action ("wide" to establish vast location, "over_the_shoulder" to look past the character's back at a focal object/monster/horizon, "closeup"/"extreme_closeup" for big facial shock, "low_angle"/"worm_eye_up" for giant/towering scale, "high_angle"/"bird_eye_down" for falling/tiny/vulnerable, "rule_thirds_left"/"rule_thirds_right" for off-center 1/3 cinematic framing, "tracking" for running/flying/falling, "silhouette_backlit" for eerie mystery/twist, "dutch_zoom" for chaos).
2. "action_description", "stickman_anim", "facing" ("front"|"side_right"|"side_left"|"back_ots"|"silhouette") & optional "stickman_x"/"stickman_y"/"stickman_end_x"/"stickman_end_y" (0.15-0.85): ALWAYS write concrete physical pose/movement choreography in "action_description" in {language} (e.g., running left->right, backflipping over gap, sneaking crouched, sitting resting chin in thought, superhero 3-point landing, tumbling spin freefall). Match stickman_anim: "walk_casual", "walk_sneak", "run_fast", "jump_leap", "backflip_spin", "freefall", "fall_tumble", "crawl_ground", "climb_ladder", "sit_think", "kneel_plead", "hero_landing", "pose_arms_crossed", "pose_victory_v", "kick_attack", "punch_combo", "dodge_lean", "fly_sky", etc.; use "freefall"/"fall_tumble" with y 0.26->0.76 for falling, "run_fast"/"walk_casual" with x 0.22->0.78 for horizontal travel, "fly_sky"/"climb_ladder" with y 0.72->0.32 for ascending, and "none" ONLY for internal body/organ shots!
3. "asset_directives" and "bg_detail_hints". Keep world_theme and bg_detail_hints consistent across consecutive shots in the same location.
4. "world_recipe": Set to null ONLY if one of the standard world_theme presets already depicts this exact location (100% fit); OTHERWISE you MUST return a full world_recipe by returning {{"shell": "interior_room|corridor|outdoor_open|elevated_deck|aerial_sky|underwater|organic_cavity", "wall_mat": "wood_planks|stone_brick|concrete|marble_tile|metal_rivets|flesh_tissue|none", "floor_mat": "wood_planks|stone_brick|concrete|marble_tile|metal_rivets|snow_ice|sand_dune|grass_earth|asphalt_road|water_surface|clouds_floor|none", "horizon": "city_skyline|mountain_peaks|ocean_waves|dense_forest|starfield_planet|volcano_crater|desert_dunes|storm_clouds|sunset_hills|none", "sky": "day_sunny|golden_sunset|starry_night|cyber_neon|storm_overcast|red_emergency", "arch_modules": ["0-3 from: arched_window,wooden_stairs,bricked_door,chandelier,torches_sconces,cobwebs,columns_pillars,shopfronts,neon_signs,modern_window,bookshelves,railings,lab_screens,ship_mast_sail,pipes_machinery,stalactites,vanity_mirror_crimson,cracks_debris"], "focal_props": [{{"query": "1-2 word English noun", "slot": "left_floor|right_floor|center_back|back_wall_left|back_wall_right|ceiling_center", "scale": 1.2}}]}}. Every focal_props query MUST be an object named in bg_description. world_recipe.focal_props MUST mirror scene_objects (same objects, same positions) when a recipe is returned.
5. "scene_objects": MANDATORY in every scene (see system rule 13): list EVERY concrete object named in bg_description with {{"query": "1-2 word English noun", "x": 0..1, "y": 0..1, "w": 0..1, "h": 0..1, "layer": "foreground|midground|background|sky"}} — x/y are the object centre, w/h fractions of the 1080x1920 canvas, layer matching the bg_description segment; tall objects (tower/cliff) get h >> w, wide objects (bridge/lake) get w >> h; at most 6 entries; never copy objects from narration/title. scene_objects is required even when world_recipe is null.
6. "shot_spec": MANDATORY in every scene — the machine-readable drawing spec, using ONLY the closed enum values listed in this prompt (world_theme / shot_type / stickman_anim / camera_motion / world_physics values above; palette ONLY "midnight_indigo"|"crimson_noir"|"frost_cyan"|"shadow_violet"|"amber_panic"|"pitch_black_red"|"emerald_toxic"|"golden_cinema"; light ONLY "day_sunny"|"morning_sun"|"golden_sunset"|"starry_night"|"3am_dark"|"backlit_nightmare"|"cyber_neon"|"storm_overcast"|"red_emergency"; fx ONLY "impact_flash"|"radial_burst"|"vignette_focus"|"rgb_glitch"|"cinema_bars"): {{"objects": [{{"asset": "1-2 word English noun", "layer": "foreground|midground|background|sky", "slot": {{"x": 0..1, "y": 0..1}}, "scale": 1.0, "depth": 0.1..0.9, "primary": true}}], "character": {{"action": "<stickman_anim value>", "start_x": 0..1, "start_y": 0..1, "end_x": 0..1, "end_y": 0..1, "facing": "front|side_right|side_left|back_ots|silhouette"}}, "camera": {{"framing": "<shot_type value>", "movement": "<camera_motion value>", "zoom": null}}, "theme": {{"family": "<world_theme value>", "palette": "<palette value>", "light": "<light value>"}}, "physics": "<world_physics value>", "fx": []}}. "objects" MUST mirror scene_objects AND bg_description (same objects, same layers, same positions — at least 3 objects in FOREGROUND and at least 3 in MIDGROUND, every object named in bg_description covered, LIGHT and PALETTE always filled from the bg_description segments, never empty); exactly ONE object per shot MUST carry "primary": true — the single main idea/object of the shot, the largest and most eye-leading element; supporting objects never carry it. "character.action" MUST match stickman_anim; "camera.framing" MUST match shot_type; "theme.family" MUST match world_theme. NEVER invent an enum value outside the lists above; use "zoom": null and "fx": [] when there is no zoom/effect.
Ensure there are EXACTLY {num_scenes} scenes with diverse narrative beats, NEVER repeating consecutive shot_type or camera_motion, while keeping world_theme faithful to the scene, and bg_description 100% rich & character-free.
LOCATION RULE: if two consecutive scenes share the same location, copy world_theme AND world_recipe verbatim from the previous scene. If the location changes, world_theme MUST change too — never reuse the previous scene's theme for a new location."""

    raw, model_used = _call_llm(STORYBOARD_SYSTEM_PROMPT + extra_rules, user_prompt, api_key=api_key, temperature=0.74)
    data = _extract_json(raw)
    raw_scenes = list(data.get("scenes", []) or [])
    if not raw_scenes:
        raise ValueError("AI returned an empty scenes list.")
    if len(raw_scenes) < num_scenes:
        # Guarantee exact num_scenes count when lite models truncate at 6 shots (follow-up continuation)
        cont_prompt = (
            f'Topic: "{topic}" ({language}). We already have scenes 1..{len(raw_scenes)}. '
            f'Generate ONLY the remaining {num_scenes - len(raw_scenes)} scenes (scene_number {len(raw_scenes) + 1}..{num_scenes}) '
            f'continuing the story smoothly to a dramatic finale, using the EXACT same JSON schema: {{"scenes": [...]}}.'
            + (f"\nFollow camera_plan:\n{camera_plan.strip()}" if camera_plan and camera_plan.strip() else "")
        )
        try:
            cont_raw, _ = _call_llm(STORYBOARD_SYSTEM_PROMPT + extra_rules, cont_prompt, api_key=api_key, temperature=0.72)
            cont_scenes = _extract_json(cont_raw).get("scenes", [])
            if isinstance(cont_scenes, list):
                raw_scenes.extend(cont_scenes)
        except Exception:
            pass
        # No clone top-up: if the continuation call still leaves the episode
        # short, synthesize DISTINCT filler scenes (never a copy of the previous
        # scene — clones rendered pixel-identical shots). Each filler gets its
        # own narration, a rotated anim, and needs_review=True so the UI/user
        # can spot and rewrite it; layout/seed/shot already rotate per index
        # in the main loop below.
        plan_blocks = []
        if camera_plan and camera_plan.strip():
            plan_blocks = [
                m.group(2).strip()
                for m in re.finditer(r"\[S(\d+)\]\s*([\s\S]*?)(?=\n+\s*\[S\d+\]|$)", camera_plan, flags=re.IGNORECASE)
            ]
        _filler_anims = ("walk_casual", "present_explain", "idea_point", "panic_wave")
        # Rotating placeholder narrations so fillers never repeat the same
        # spoken line twice (they are needs_review placeholders for the user
        # to rewrite, but must not ship as duplicate voiceovers).
        _filler_beats = (
            "the story moves to its next beat",
            "and then, the twist deepens",
            "the consequences catch up fast",
        )
        while len(raw_scenes) < num_scenes:
            k = len(raw_scenes)
            cue_txt = plan_blocks[k] if k < len(plan_blocks) else ""
            prev_anim = str((raw_scenes[-1] or {}).get("stickman_anim") or "").strip().lower()
            filler_anim = next((a for a in _filler_anims if a != prev_anim), _filler_anims[0])
            raw_scenes.append({
                "scene_number": k + 1,
                "title": f"Scene {k + 1}",
                "action_description": cue_txt or f"Continue the story: {topic}",
                "narration": cue_txt[:140] if cue_txt else f"What if {topic} — {_filler_beats[k % len(_filler_beats)]}.",
                "bg_description": "",
                "world_theme": "",
                "stickman_anim": filler_anim,
                "needs_review": True,
            })

    valid_themes = set(WORLD_THEMES)
    valid_phys = set(WORLD_PHYSICS)
    valid_shots = set(SHOT_TYPES)
    valid_anims = set(STICKMAN_ANIMS)
    valid_cams = set(CAMERA_MOTIONS)
    valid_sfx = set(SFX_CHOICES)

    fallback_shots = [
        "wide", "over_the_shoulder", "extreme_closeup", "rule_thirds_left",
        "worm_eye_up", "tracking", "rule_thirds_right", "bird_eye_down",
        "closeup", "silhouette_backlit",
    ]
    fallback_cams = ["zoom_in_fast", "zoom_out", "zoom_in", "pan_right", "zoom_out_fast", "zoom_pulse", "pan_left", "shake"]
    fallback_themes = [
        "bedroom_night",
        "kitchen_fridge",
        "city_street",
        "dining_room",
        "work_office",
        "science_lab",
        "hospital_room",
        "dramatic_void",
    ]

    scenes = []
    stamp = int(time.time() * 1000) % 100000
    premise = detect_episode_premise(topic, raw_scenes)
    prev_shot, prev2_shot = None, None
    prev_cam, prev2_cam = None, None
    for idx, sc in enumerate(raw_scenes[:num_scenes], start=1):
        raw_theme = str(sc.get("world_theme", "")).strip().lower()
        raw_bg = str(sc.get("bg_description") or sc.get("background") or "").strip()
        raw_narr = str(sc.get("narration", "")).strip()
        raw_title = str(sc.get("title", f"Scene {idx}")).strip()
        theme = _infer_best_theme(
            raw_theme, raw_bg, raw_narr, raw_title, topic, premise=premise,
            prev_theme=(scenes[-1].get("world_theme") if scenes else None),
        )
        if theme not in valid_themes:
            theme = fallback_themes[(idx - 1) % len(fallback_themes)]

        phys = str(sc.get("world_physics", "")).strip().lower()
        if phys not in valid_phys:
            phys = "spotlight_twist" if idx == num_scenes else "normal"

        shot = str(sc.get("shot_type", "")).strip().lower()
        if shot not in valid_shots or shot in (prev_shot, prev2_shot):
            rotated_shots = fallback_shots[(idx - 1) % len(fallback_shots):] + fallback_shots[:(idx - 1) % len(fallback_shots)]
            shot = next((s for s in rotated_shots if s not in (prev_shot, prev2_shot)), rotated_shots[0])

        act_desc_raw = str(sc.get("action_description") or sc.get("visual_action") or "").strip()
        anim = str(sc.get("stickman_anim", "")).strip().lower()
        choreo_hint = resolve_action_from_description(f"{act_desc_raw} {raw_narr}", current_anim=(anim if anim in valid_anims or anim == "none" else None), index=idx - 1, action_text=act_desc_raw)
        if anim != "none" and anim not in valid_anims:
            anim = choreo_hint.get("stickman_anim") or ("shock_jump" if idx == 1 else ("idea_point" if idx == num_scenes else "panic_wave"))
        elif anim in ("idle_breathe", "") and choreo_hint.get("stickman_anim") not in (None, "idle_breathe"):
            anim = choreo_hint["stickman_anim"]

        cam = str(sc.get("camera_motion", "")).strip().lower()
        if cam not in valid_cams or cam in (prev_cam, prev2_cam):
            rotated_cams = fallback_cams[(idx - 1) % len(fallback_cams):] + fallback_cams[:(idx - 1) % len(fallback_cams)]
            cam = next((c for c in rotated_cams if c not in (prev_cam, prev2_cam)), rotated_cams[0])

        prev2_shot, prev_shot = prev_shot, shot
        prev2_cam, prev_cam = prev_cam, cam

        sfx = str(sc.get("sfx", "whoosh")).strip().lower()
        if sfx not in valid_sfx:
            sfx = "whoosh"

        bg_desc = _sanitize_bg_description(raw_bg, theme)
        bg_prompt = generate_bg_prompt(bg_desc)
        act_desc = str(sc.get("action_description") or sc.get("visual_action") or "").strip()
        choreo_hint = resolve_action_from_description(f"{act_desc} {raw_narr}", current_anim=anim, index=idx - 1, action_text=act_desc)
        if not act_desc:
            act_desc = f"{ANIM_PRESETS.get(anim, anim.replace('_', ' '))}"
        v_action = act_desc
        _, vid_prompt = build_scene_prompts(v_action, bg_desc, cam, character_desc, style_preset)

        sfx_cues = (
            [{"id": f"cue_{idx}_1", "type": sfx, "offset_s": 0.0, "anchor": "start", "volume": 0.45}]
            if sfx != "none"
            else []
        )

        layouts = ("A", "B", "C", "D")
        layout_var = layouts[(idx - 1 + (stamp % 4)) % 4]
        x_slots = (0.38, 0.50, 0.62, 0.50)
        sx_pos = x_slots[(idx - 1) % len(x_slots)] if shot in ("wide", "high_angle", "medium") else 0.50
        def _clamp_pos(val, default):
            try:
                return max(0.15, min(0.85, float(val))) if val is not None else default
            except (TypeError, ValueError):
                return default
        sx_start = _clamp_pos(sc.get("stickman_x"), choreo_hint.get("stickman_x", sx_pos))
        sy_start = _clamp_pos(sc.get("stickman_y"), choreo_hint.get("stickman_y", 0.67))
        sx_end = _clamp_pos(sc.get("stickman_end_x"), choreo_hint.get("stickman_end_x"))
        sy_end = _clamp_pos(sc.get("stickman_end_y"), choreo_hint.get("stickman_end_y"))
        facing_val = str(sc.get("facing") or choreo_hint.get("facing") or "auto").strip().lower()
        if facing_val not in ("auto", "front", "side_right", "side_left", "back_ots", "silhouette"):
            facing_val = "auto"
        tr_choices = ("cut_clean", "zoom_through", "whip_pan_left", "flash_cut", "whip_pan_right", "glitch_cut")
        fx_choices = ("auto", "vignette_focus", "auto", "cinema_bars", "auto")

        sc_obj = {
            "id": f"scene_{idx}_{uuid.uuid4().hex[:8]}",
            "scene_number": idx,
            "title": raw_title,
            "narration": raw_narr,
            "action_description": act_desc,
            "facing": facing_val,
            "bg_mode": "vector_2d",
            "bg_file": None,
            "bg_description": bg_desc,
            "bg_prompt": bg_prompt,
            "bg_provider": "svg-modular-v3",
            "visual_type": "cartoon2d",
            "world_theme": theme,
            "world_physics": phys,
            "layout_variant": layout_var,
            "lighting_mood": str(sc.get("lighting_mood") or "auto"),
            "fg_container": str(sc.get("fg_container") or "auto"),
            "water_level": str(sc.get("water_level") or "auto"),
            "liquid_style": str(sc.get("liquid_style") or "auto"),
            "visual_callout": str(sc.get("visual_callout") or "auto"),
            "rig_attachments": sc.get("rig_attachments") if isinstance(sc.get("rig_attachments"), dict) else {},
            "dynamic_prop": sc.get("dynamic_prop") if isinstance(sc.get("dynamic_prop"), dict) else None,
            "asset_directives": sc.get("asset_directives") if isinstance(sc.get("asset_directives"), dict) else None,
            "bg_detail_hints": sc.get("bg_detail_hints") if isinstance(sc.get("bg_detail_hints"), dict) else None,
            "world_recipe": sc.get("world_recipe") if isinstance(sc.get("world_recipe"), dict) else None,
            "bg_seed": (stamp + idx * 131) % 99999,
            "shot_type": shot,
            "stickman_anim": anim,
            "stickman_x": sx_start,
            "stickman_y": sy_start,
            **({"stickman_end_x": sx_end} if sx_end is not None else {}),
            **({"stickman_end_y": sy_end} if sy_end is not None else {}),
            "stickman_scale": 1.05,
            "camera_motion": cam,
            "camera_fx": "cinema_bars" if idx == num_scenes else fx_choices[(idx - 1) % len(fx_choices)],
            "transition_in": "cut_clean" if idx == 1 else tr_choices[(idx - 1) % len(tr_choices)],
            "sfx": sfx,
            "sfx_cues": sfx_cues,
            "visual_action": v_action,
            "background": bg_desc,
            "image_prompt": bg_prompt,
            "video_prompt": vid_prompt,
        }
        # Scene diagram (Stream B until-clean): the mandatory
        # per-shot object diagram; deterministic bg-only completion
        # when the LLM returns too few objects. Narration is never
        # consulted for the diagram.
        sc_obj["scene_objects"] = _ensure_scene_objects(sc_obj, sc)
        # R6 §2 (validate only, additive): if the LLM returned a
        # shot_spec, validate its enums now; invalid fields are
        # flagged, never rewritten from prose. A missing spec is NOT
        # flagged here — the camera-plan path builds one, and legacy
        # scenes without a spec stay unflagged until R6 makes the
        # spec mandatory. Narration is never read by the validator.
        if isinstance(sc.get("shot_spec"), dict):
            _validated_spec, _spec_issues = validate_shot_spec(sc.get("shot_spec"))
            _spec_issues.extend(richness_issues(_validated_spec, str(sc_obj.get("bg_description") or "")))
            sc_obj["shot_spec"] = _validated_spec
            _shot_spec_flag(sc_obj, _spec_issues)
        # Propagate the filler-scene flag (only present on synthesized scenes).
        if sc.get("needs_review"):
            sc_obj["needs_review"] = True
        # Merge any AI-suggested asset IDs with deterministic context assets.
        # Non-catalog keywords are NOT dropped silently: they are rerouted to
        # world_recipe.focal_props (open-vocabulary Iconify path) and recorded
        # in sc_obj["_dropped_assets"] so the UI can warn instead of hiding it.
        llm_assets = sc.get("animated_assets")
        inferred = infer_animated_assets(sc_obj)
        dropped_assets: list[dict] = []
        if isinstance(llm_assets, list) and llm_assets:
            valid_list = []
            seen_ids = set()
            mapped_props: list[dict] = []
            mapped_queries: set[str] = set()
            _FOCAL_SLOTS_BEHIND = ("back_wall_left", "back_wall_right", "center_back")
            _FOCAL_SLOTS_FRONT = ("left_floor", "right_floor", "center_back")
            for a in llm_assets:
                if isinstance(a, str):
                    raw_kw, a_motion, a_layer = a, None, None
                elif isinstance(a, dict):
                    raw_kw = a.get("asset") or a.get("keyword") or ""
                    a_motion = a.get("motion")
                    a_layer = a.get("layer")
                else:
                    continue
                kw = str(raw_kw).strip().lower()
                if not kw:
                    continue
                slug = re.sub(r"[^a-z0-9]+", "_", kw).strip("_")
                aid = slug if slug in VECTOR_ASSET_CATALOG else (kw if kw in VECTOR_ASSET_CATALOG else None)
                if aid is not None:
                    if aid in seen_ids:
                        continue
                    meta = VECTOR_ASSET_CATALOG[aid]
                    seen_ids.add(aid)
                    valid_list.append({
                        "id": f"ast_{aid}",
                        "asset": aid,
                        "motion": (a_motion if a_motion else meta["motion"]),
                        "layer": (a_layer if a_layer in ("behind", "front") else meta["layer"]),
                        "y_band": meta["y_band"],
                        "zone": meta["zone"],
                        "size_mult": 1.0,
                        "speed": 1.0,
                    })
                    continue
                # Non-catalog keyword: reroute to a focal prop (open vocabulary).
                query = " ".join(slug.split("_")) or kw
                if query in mapped_queries:
                    dropped_assets.append({"keyword": kw, "mapped_to": None, "reason": "duplicate query"})
                    continue
                slots = _FOCAL_SLOTS_BEHIND if str(a_layer).lower() == "behind" else _FOCAL_SLOTS_FRONT
                slot = slots[len(mapped_props) % len(slots)]
                mapped_queries.add(query)
                mapped_props.append({"query": query, "slot": slot, "scale": 1.2})
                dropped_assets.append({"keyword": kw, "mapped_to": "focal_props", "reason": "keyword not in VECTOR_ASSET_CATALOG"})
            for inf in inferred:
                if inf["asset"] not in seen_ids and len(valid_list) < 4:
                    seen_ids.add(inf["asset"])
                    valid_list.append(inf)
            sc_obj["animated_assets"] = valid_list[:4]
            if mapped_props:
                recipe = sc_obj.get("world_recipe")
                if not isinstance(recipe, dict):
                    recipe = {}
                    sc_obj["world_recipe"] = recipe
                # The recipe path in _build_scene_svg_core only runs when the
                # recipe has a shell/arch_modules; ensure one so the mapped
                # focal props actually reach the canvas.
                recipe.setdefault("shell", "outdoor_open")
                existing = [fp for fp in (recipe.get("focal_props") or []) if isinstance(fp, dict)]
                existing_queries = {str(fp.get("query") or "").strip().lower() for fp in existing}
                for mp in mapped_props:
                    if mp["query"] in existing_queries:
                        continue
                    if len(existing) >= 4:
                        dropped_assets.append({"keyword": mp["query"], "mapped_to": None, "reason": "focal_props cap (4) reached"})
                        continue
                    existing.append(mp)
                    existing_queries.add(mp["query"])
                recipe["focal_props"] = existing
            if dropped_assets:
                sc_obj["_dropped_assets"] = dropped_assets
        else:
            sc_obj["animated_assets"] = inferred

        infer_story_staging(sc_obj, topic, premise=premise)
        scenes.append(sc_obj)

    from modules.vector_assets import assign_episode_assets
    from modules.scene_architect import think_and_architect_episode

    if camera_plan and camera_plan.strip():
        apply_camera_plan_to_scenes(camera_plan, scenes)
        final_cam_plan = camera_plan.strip()
    else:
        final_cam_plan = build_camera_motion_plan_text(scenes, language=language, topic=topic)

    apply_episode_rig_and_props(topic, scenes, allow_network=True)
    think_and_architect_episode(topic, scenes, api_key=api_key, use_ai=True)
    assign_episode_assets(scenes)

    # Shot contract (Stream A): the single storyboard choke point. After
    # every staging / camera / rig / asset step has finalised the scenes,
    # cross-check theme/bg, anim/physics, framing, hidden actor, hero
    # and anim/script consistency and flag contradictions with
    # needs_review / review_reasons. Flag-only: no field is rewritten.
    # Materialize collected shot_spec issues first (sole writer into
    # review_reasons for spec issues; mid-pipeline flagging must not
    # create the list, or rendering would mutate its input scene).
    _materialize_shot_spec_flags(scenes)
    flag_scenes_with_contract(scenes)

    return {
        "title": str(data.get("title", topic)).strip(),
        "scenes": scenes,
        "camera_plan": final_cam_plan,
        "model_used": model_used,
        "elapsed_s": round(time.time() - t0, 2),
    }
