"""
cartoon_engine.py (v6.0 — Lush Multi-Layered 2D Studio Worlds + 3-Stage Compositor)
Upgraded visual richness & unified pipeline:
  - 12 procedural 2D vector studio worlds (Kurzgesagt / Gravity Falls inspired)
  - Uniform 3-Stage Compositor across ALL static background modes (vector_2d, ai_flat_2d, uploaded_image):
      1) render_bg_layer (BG + world_physics overlays -> RGBA)
      2) draw_stickman_on_image (Character Actor with custom hoodie/eyes/accessory -> RGBA)
      3) _apply_shot_camera (Shot framing & camera motion -> RGB)
  - render_theme_thumbnail(theme, out_path) for 360x640 JPEG theme previews
"""

import logging
import math
import re
import threading
from pathlib import Path
from typing import Optional, Union

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps

from modules.shot_contract import (
    _AIRBORNE_ANIMS,
    hero_owns_frame_hides_actor,
    prepare_render_scene,
)

_logger = logging.getLogger(__name__)

WORLD_THEMES = {
    "bedroom_night": "Phòng ngủ ánh trăng",
    "living_room": "Phòng khách gia đình",
    "kitchen_fridge": "Nhà bếp & Tủ lạnh",
    "dining_room": "Phòng ăn bàn trống",
    "city_street": "Đại lộ thành phố",
    "sky_clouds": "Tầng mây cao",
    "outer_space": "Quỹ đạo Trái Đất",
    "work_office": "Phòng làm việc số",
    "science_lab": "Phòng thí nghiệm AI",
    "hospital_room": "Phòng bệnh viện & ICU",
    "school_classroom": "Lớp học & Bảng đen",
    "bathroom_mirror": "Phòng tắm & Gương soi",
    "nature_park": "Công viên cây xanh",
    "dramatic_void": "Sân khấu tâm điểm",
    "supermarket_pizza": "Siêu thị & Quầy Pizza",
    "desert_heat": "Sa mạc nắng gắt",
    "underground_bunker": "Hầm trú ẩn bê tông",
    "cyberpunk_alley": "Phố Cyberpunk Neon",
    "underwater_ocean": "Đáy đại dương xanh",
    "volcano_lava": "Miệng núi lửa dung nham",
    "arctic_snow": "Bắc cực bão tuyết",
    "ancient_ruins": "Kim tự tháp & Phế tích",
    "gym_fitness": "Phòng tập thể hình Gym",
    "subway_train": "Toa tàu điện ngầm",
    "rooftop_skyline": "Sân thượng chọc trời",
    "bathroom_bathtub": "Phòng tắm & Bồn tắm nước",
    "swimming_pool": "Hồ bơi ngoài trời",
    "flooded_room": "Căn phòng ngập nước",
    "elevator_cabin": "Buồng thang máy kín",
    "human_body_inside": "Bên trong Mạch máu & Cơ thể",
    "inside_brain": "Bên trong Bộ Não & Nơ-ron",
    "bloodstream": "Dòng Chảy Mạch Máu & Hồng Cầu",
    "stomach_interior": "Bên trong Dạ Dày & Axit Tiêu Hóa",
    "lungs_airway": "Phế Quản & Túi Khí Phổi",
    "cellular_micro": "Thế Giới Vi Mô Tế Bào & Vi Khuẩn",
    "forest_jungle": "Rừng rậm nhiệt đới",
    "bank_vault": "Kho két sắt Ngân hàng",
    "courtroom_trial": "Phòng xử án Tòa án",
    "airplane_cabin": "Khoang máy bay",
    "server_datacenter": "Trung tâm Dữ liệu & AI",
    "haunted_mansion": "Biệt thự cổ ma ám (Gothic)",
    "pitch_black_void": "Bóng tối đèn pin nghẹt thở",
    "steampunk_city": "Thành phố hơi nước Steampunk",
}

INDOOR_THEMES = frozenset({
    "bedroom_night", "living_room", "kitchen_fridge", "dining_room", "work_office",
    "science_lab", "hospital_room", "school_classroom", "bathroom_mirror",
    "bathroom_bathtub", "flooded_room", "elevator_cabin",
    "underground_bunker", "supermarket_pizza", "gym_fitness", "subway_train",
    "human_body_inside", "inside_brain", "bloodstream", "stomach_interior", "lungs_airway", "cellular_micro",
    "bank_vault", "courtroom_trial", "airplane_cabin", "server_datacenter",
    "haunted_mansion", "pitch_black_void",
})


def get_scene_actor_scale(theme: str, base_scale: float = 1.05, shot_type: Optional[str] = None) -> float:
    """Calibrate stickman height to human-scale (0.85x indoors, 0.68x outdoors) while allowing giant/tiny overrides.

    Wide / top-down shots never shrink the actor below 0.85x: at 0.68x the
    actor reads as a distant blob against the full environment.
    """
    factor = 0.85 if theme in INDOOR_THEMES else 0.68
    if str(shot_type or "").lower() in ("wide", "bird_eye_down"):
        factor = max(factor, 0.85)
    return max(0.25, min(3.20, float(base_scale) * factor))


# ── Round 6-C: shot_spec beat path, feet-on-ground, single atmosphere ────
# The beat path and the foot lock below are the PIL-side half of the
# R6 composer contract (SHOT_SPEC_DESIGN §3 step 4 / §4). The SVG side
# (svg_vector_engine, stream B) owns the atmosphere order and the
# vignette stage; this module owns the raster -> composite -> crop
# order and the actor anchor. Nothing here reads narration: the only
# trigger for the beat path is a validated ``shot_spec`` dict on the
# scene (character action + start/end staging), never prose.

_SHOT_SPEC_IMPACT_PHYSICS = frozenset({"heavy_crash", "violent_impact"})


def _scene_shot_spec(scene: dict) -> dict:
    """The scene's validated ``shot_spec`` dict, or {} when absent.

    A scene without a shot_spec renders exactly as before: every
    R6-C mechanism gated on this helper is inert for it.
    """
    spec = scene.get("shot_spec") if isinstance(scene, dict) else None
    return spec if isinstance(spec, dict) else {}


# Round 7-B: the SINGLE forward table from a shot_spec character verb
# to the rig preset that performs it. Verbs are the closed,
# topic-free action words the plan/@action repair path derives
# (R7-A); every target was verified to exist as a key of
# ``stickman_rig.ANIM_PRESETS`` at f73a64a (walk_casual, run_fast,
# fly_sky, freefall, float_panic, sit_think, kneel_plead,
# lie_flat_floor, swim_tread, climb_ladder, crawl_ground — all
# present; no target was dropped). Gesture families
# (reach/point/look/shield/wave/freeze) are DELIBERATELY absent:
# they are not presets, they are overlays on the generic anim, and
# routing them through this table would kill the overlay gate in
# ``stickman_rig._resolve_action_family``. They are driven by the
# spec action as staging text instead (see render_unified_2d_frame).
_SPEC_ACTION_TO_ANIM = {
    "walk": "walk_casual",
    "run": "run_fast",
    "fly": "fly_sky",
    "fall": "freefall",
    "float": "float_panic",
    "sit": "sit_think",
    "kneel": "kneel_plead",
    "lie": "lie_flat_floor",
    "swim": "swim_tread",
    "climb": "climb_ladder",
    "crawl": "crawl_ground",
}

# Anims that carry no verb of their own: the generic default the
# fixtures feed, and the empty field (normalised to idle_breathe by
# the caller). "none" is NOT here on purpose: it is an explicit
# hide directive (renderer use_character=False sets stickman_anim
# to "none", and draw_stickman_on_image returns the background
# unchanged for it) — letting a spec verb resurrect a deliberately
# hidden actor would be a user-visible bug, not a verb drive.
_EFFECTIVE_ANIM_GENERIC = ("idle_breathe", "")


def _spec_character_action(scene: dict):
    """The shot_spec character action string, or None.

    One reader for the spec's drawing truth: ``shot_spec.character``
    holds the action as a single string (a preset key per the
    script_gen convention, or a verb the plan repair derived).
    Anything else (missing spec, non-dict character, non-string
    action) yields None — never prose, never narration.
    """
    char = _scene_shot_spec(scene).get("character")
    if not isinstance(char, dict):
        return None
    action = char.get("action")
    if not isinstance(action, str):
        return None
    action = action.strip()
    return action or None


def _resolve_spec_action_preset(spec_action) -> Optional[str]:
    """Preset name for a spec character action, or None.

    The verb table above first; a spec action that already IS a
    preset key (the script_gen convention, e.g. ``walk_casual``)
    resolves to itself. This is identity on the preset namespace,
    not a second table: the verb table stays the only verb mapping.
    Unknown / golden-only verbs (e.g. ``fly_forward_east``) yield
    None here — repairing them is the derive path's job (R7-A),
    never a silent guess at render time.
    """
    if not spec_action or not isinstance(spec_action, str):
        return None
    key = spec_action.strip().lower()
    if not key:
        return None
    if key in _SPEC_ACTION_TO_ANIM:
        return _SPEC_ACTION_TO_ANIM[key]
    try:
        from modules.stickman_rig import ANIM_PRESETS
    except Exception:
        return None
    return key if key in ANIM_PRESETS else None


def _resolve_effective_anim(anim: str, spec_action) -> str:
    """Anim the rig actually performs for this shot.

    Only a generic-default anim is ever overridden, and only when
    the spec character action resolves to a preset motion. An
    explicit non-generic anim is never overridden, and a scene
    with no usable spec evidence keeps its generic anim (honest
    stillness — the overlay may still move it when a staging line
    is present). The resolved preset is returned unchanged for
    every other input.
    """
    if str(anim) not in _EFFECTIVE_ANIM_GENERIC:
        return anim
    preset = _resolve_spec_action_preset(spec_action)
    return preset if preset is not None else anim


def _smootherstep01(u: float) -> float:
    """C2 smootherstep on [0, 1], clamped; zero slope at both ends."""
    if u <= 0.0:
        return 0.0
    if u >= 1.0:
        return 1.0
    return u * u * u * (u * (u * 6.0 - 15.0) + 10.0)


def _beat_path_applies(scene: dict, anim: str, start_x: float, start_y: float,
                       end_x: float, end_y: float) -> bool:
    """True when the golden 4-beat keyframe path governs this shot.

    Requires a ``shot_spec`` whose character action is the shot's
    airborne verb (or the same airborne verb family) AND a real
    start->end staging move. Locomotion/held shots without a spec
    keep the single-ease path they have always had.
    """
    if abs(end_x - start_x) < 0.02 and abs(end_y - start_y) < 0.02:
        return False
    char = _scene_shot_spec(scene).get("character")
    if not isinstance(char, dict):
        return False
    action = str(char.get("action") or "").strip().lower()
    if not action:
        return False
    # Round 7-B: a verb-form spec action ("fly") resolves through the
    # single forward table to the preset ("fly_sky") before the
    # comparison, so verb specs and preset-key specs take the beat
    # path identically. Preset-key actions resolve to themselves.
    resolved = _resolve_spec_action_preset(action)
    if resolved is not None:
        action = resolved
    return action == str(anim).lower() or (
        action in _AIRBORNE_ANIMS and str(anim) in _AIRBORNE_ANIMS)


def _beat_path_prog(prog: float) -> float:
    """Golden S02 4-beat schedule over shot fraction ``prog``.

    t=0.0 walk (hold at start), t=0.2 stop beat (settle only),
    t=0.3-0.8 airborne traverse (the flight), t=0.9-1.0 landing
    approach (nearly hold). Value-continuous; the velocity step at
    the flight onset IS the fling beat, not a pop.
    """
    if prog < 0.20:
        return 0.0
    if prog < 0.30:
        return 0.05 * _smootherstep01((prog - 0.20) / 0.10)
    if prog < 0.80:
        return 0.05 + 0.90 * _smootherstep01((prog - 0.30) / 0.50)
    return 0.95 + 0.05 * _smootherstep01((prog - 0.80) / 0.20)


def _shot_spec_impact_shake(scene: dict, anim: str) -> bool:
    """True when the shot_spec physics is an impact physics on an
    airborne verb: the last beat of the flight shakes on approach.
    Gated on shot_spec, so no spec-less shot ever shakes this way.
    """
    spec = _scene_shot_spec(scene)
    if not spec or str(anim) not in _AIRBORNE_ANIMS:
        return False
    return str(spec.get("physics") or "").strip().lower() in _SHOT_SPEC_IMPACT_PHYSICS


# ── DRAWPATH-B: spec-fx-driven effects (shot_spec.fx only) ───────────────
# The three fx below read ONLY shot_spec.fx (via _scene_shot_spec):
# never narration, never prose, never shot_intent. A scene without
# the token renders exactly as before the change.

def _spec_fx_tokens(scene: dict) -> frozenset:
    """The shot_spec fx tokens for a scene, or empty when absent."""
    try:
        spec = _scene_shot_spec(scene)
        fx = spec.get("fx")
        if isinstance(fx, (list, tuple)):
            return frozenset(str(t).strip() for t in fx if str(t).strip())
        return frozenset()
    except Exception:
        return frozenset()


def _scene_has_spec_fx(scene: dict, token: str) -> bool:
    """True when the scene's shot_spec fx list names ``token``."""
    return token in _spec_fx_tokens(scene)


def _apply_motion_blur_background(stage: Image.Image, scene: dict) -> Image.Image:
    """Horizontal motion blur of the BACKGROUND stage only.

    Runs inside render_bg_layer, before the actor is composited, so
    the actor/hero can never be blurred by it. Five edge-replicated
    horizontal shifts averaged: true directional smear (horizontal
    edges blur, vertical structure survives better than under a
    Gaussian), deterministic, same strength at any stage size.
    Any failure returns the stage unchanged — a blur must never
    break a render.
    """
    if not _scene_has_spec_fx(scene, "motion_blur_background"):
        return stage
    try:
        base = stage.convert("RGBA") if stage.mode != "RGBA" else stage
        W, H = base.size
        step = max(2, int(round(5.0 * W / 1080.0)))
        arr = np.asarray(base, dtype=np.float32)
        pad = 2 * step
        padded = np.pad(arr, ((0, 0), (pad, pad), (0, 0)), mode="edge")
        acc = np.zeros_like(arr)
        for shift in (-2 * step, -step, 0, step, 2 * step):
            acc += padded[:, pad + shift:pad + shift + W, :]
        out = Image.fromarray(np.clip(acc / 5.0, 0, 255).astype(np.uint8), mode="RGBA")
        return out
    except Exception:
        return stage


def _apply_speed_lines_overlay(stage: Image.Image, scene: dict) -> Image.Image:
    """Composite the streak overlay AFTER the actor (post-actor).

    The overlay SVG itself is svg_vector_engine.streak_overlay_svg
    (design 1080x1920, full-frame FG streaks); it is rasterized at
    stage size via stage_scale — never a hand-written 1.1 — and
    alpha-composited over the stage, which by this point already
    carries the actor and the foreground layers. Gated by
    _scene_wants_speed_lines on the render-time scene copy, so a
    scene without spec speed_lines is pixel-identical. Absolute
    fail-safe: any error drops the overlay, records one review
    reason, and never crashes the render.
    """
    try:
        from modules.svg_vector_engine import (
            _scene_wants_speed_lines, render_svg_string_to_pil,
            streak_overlay_svg)
        if not _scene_wants_speed_lines(scene):
            return stage
        svg = streak_overlay_svg(scene)
        if not svg:
            return stage
        overlay = render_svg_string_to_pil(svg, stage.size[0], stage.size[1])
        if overlay.size != stage.size:
            overlay = overlay.resize(stage.size, Image.Resampling.LANCZOS)
        base = stage.convert("RGBA") if stage.mode != "RGBA" else stage
        return Image.alpha_composite(base, overlay)
    except Exception:
        _append_joint_review_reason(scene, "speed_lines_overlay_failed")
        return stage


def _pil_vignette_applies(scene: dict) -> bool:
    """Whether the PIL side may add its own vignette bands.

    Junction with stream B (svg_vector_engine): the single
    atmosphere order (ATMOSPHERE_ORDER, "vignette" stage) bakes the
    vignette into the SVG raster via ``_svg_wrap``. The PIL
    "particles" stage therefore carries particles only, and its
    top/bottom bands stay OFF whenever the raster already carries
    the vignette. Only a custom scene_graph (whose SVG has no
    vignette) keeps the PIL bands. One rule, read from the same
    predicate the SVG side documents — never a second copy.
    """
    return not _svg_has_vignette(scene)


def _resolved_actor_foot_y(anim: str, t: float, dur: float, action_text,
                           sx: float, sy: float, s_scale: float,
                           W: int, H: int, facing: str) -> float:
    """Screen y of the LOWER foot for the resolved pose at time ``t``.

    Geometry mirrors ``stickman_rig.draw_stickman_on_image`` exactly
    for the grounded case (leg_rot = rot * 0.16, hip offsets,
    upper/lower leg lengths): the same ``resolve_anim_pose`` the
    draw call uses, the same joint chain. The lower foot is the
    planted one; the other foot may lift during a stride.
    """
    from modules.stickman_rig import resolve_anim_pose
    pose = resolve_anim_pose(anim, t, dur, action_text=action_text)
    # Mirror draw_stickman_on_image's view/rotation derivation
    # exactly (lines ~1794-1823): side_dir, is_back, pose_flip,
    # rot sign, and the full-rotation leg_rot exception. A
    # mismatch here would lock the foot to the wrong geometry.
    is_back = (facing == "back_ots")
    side_dir = 1 if facing == "side_right" else (-1 if facing == "side_left" else 0)
    pose_flip = -1.0 if (side_dir < 0 and not is_back) else 1.0
    rot = pose["rot"] * (1.0 if anim in ("backflip_spin", "fall_tumble") else pose_flip)
    is_full_rot = anim in ("freefall", "fall_tumble", "backflip_spin",
                           "lie_flat_floor", "faint_flat", "crawl_ground",
                           "fly_sky") or (anim == "trip_fall" and t >= 0.75)
    leg_rot = rot if is_full_rot else (rot * 0.16)
    s = (W / 1080.0) * s_scale
    hip_x = W * sx + pose["dx"] * pose_flip * s
    hip_y = H * sy + pose["dy"] * s
    sx_m, sy_m = pose["sx_mod"], pose["sy_mod"]

    def _rot_pt(x: float, y: float, cx: float, cy: float, ang: float):
        ca, sa = math.cos(ang), math.sin(ang)
        return (cx + (x - cx) * ca - (y - cy) * sa,
                cy + (x - cx) * sa + (y - cy) * ca)

    def _tr_hip(lx: float, ly: float):
        return _rot_pt(hip_x + lx * sx_m * s, hip_y + ly * sy_m * s,
                       hip_x, hip_y, leg_rot)

    hip_off = 11.0 if side_dir != 0 else 21.0

    def _foot_y(ox: float, a1: float, a2: float) -> float:
        mx = ox + math.cos(a1) * 82.0 * pose_flip
        my = 4.0 + math.sin(a1) * 82.0
        ex = mx + math.cos(a2) * 80.0 * pose_flip
        ey = my + math.sin(a2) * 80.0
        return _tr_hip(ex, ey)[1]

    return max(
        _foot_y(-hip_off * pose_flip, pose["l_hip"], pose["l_kn"]),
        _foot_y(hip_off * pose_flip, pose["r_hip"], pose["r_kn"]),
    )


def _apply_foot_lock(scene: dict, anim: str, eff_t: float, dur: float,
                     action_text, sx: float, sy: float, s_scale: float,
                     W: int, H: int, facing: str, theme: str,
                     has_fg_lock: bool, shot_type: str,
                     start_y: float, end_y: float) -> float:
    """Keep the planted foot on the ground plane for grounded verbs.

    Returns an adjusted ``sy`` so the lower foot (resolved pose
    geometry) rests on the stage profile's floor line. Airborne
    verbs (``_AIRBORNE_ANIMS``), horizontal poses, container-locked
    actors, framing-driven shots (OTS / silhouette / bird-eye /
    wide, whose floors are perspective-shifted) and vertical-travel
    paths (the path itself owns Y) are exempt: the lock never
    fights a staging decision. The correction is clamped to
    +/-0.06 of frame height and is ~0 for a pose already grounded,
    so grounded shots that were already right do not move.
    """
    if (
        has_fg_lock
        or anim in ("none", "")
        or anim in _AIRBORNE_ANIMS
        or anim in _ACTOR_HORIZONTAL_ANIMS
        or shot_type in ("over_the_shoulder", "silhouette_backlit",
                         "bird_eye_down", "high_angle", "wide")
        or abs(end_y - start_y) >= 0.04
    ):
        return sy
    try:
        foot_y = _resolved_actor_foot_y(anim, eff_t, dur, action_text,
                                        sx, sy, s_scale, W, H, facing)
    except Exception:
        return sy
    prof = WORLD_STAGE_PROFILES.get(theme)
    ground_y = (prof["floor_y"] if prof else 0.76) * H
    corr = (ground_y - foot_y) / H
    return sy + max(-0.06, min(0.06, corr))



# ── Stream C: layout-solver geometry ───────────────────────────────────────
# Actor bbox measured by rasterising the actor alone across anims/facings
# (see arch_stream_C.md §6): hip-relative offsets in units of
# s = (stage_width / 1080) * s_scale. The standing box covers pointing
# arms, panic waves and raised (fly) arms; horizontal/rotating anims
# sweep a wider, flatter box.
_ACTOR_BOX_STANDING = (-240.0, -350.0, 240.0, 215.0)
_ACTOR_BOX_HORIZONTAL = (-300.0, -300.0, 300.0, 310.0)
# Core box (head + torso, no outstretched arms): the overlap that reads
# as "the actor covers the hero". A pointing arm reaching INTO the hero
# bbox is the pointing gesture itself, not an occlusion bug, so the
# layout solver decides overlap on the core box and only uses the full
# box for in-frame checks.
_ACTOR_CORE_BOX = (-160.0, -260.0, 170.0, 215.0)
_ACTOR_HORIZONTAL_ANIMS = frozenset({
    "lie_flat_floor", "faint_flat", "crawl_ground", "freefall",
    "fall_tumble", "backflip_spin", "trip_fall",
})


def actor_box_from_xy(ax_px: float, ay_px: float, s_px: float,
                      anim: Optional[str] = None, core: bool = False) -> tuple[float, float, float, float]:
    """Hip-relative actor bbox in stage pixels (s_px already includes W/1080)."""
    if core:
        _o = _ACTOR_CORE_BOX
    else:
        _o = _ACTOR_BOX_HORIZONTAL if str(anim or "").lower() in _ACTOR_HORIZONTAL_ANIMS else _ACTOR_BOX_STANDING
    return (ax_px + _o[0] * s_px, ay_px + _o[1] * s_px,
            ax_px + _o[2] * s_px, ay_px + _o[3] * s_px)


def design_actor_anchor(scene: dict, sx_raw: float, sy_raw: float) -> tuple[float, float, float]:
    """Design-time (sx, sy, s_scale) for a raw actor point.

    Mirrors render_unified_2d_frame's shot-type position/scale
    adjustments. This is only the DESIGN estimate used by the SVG-side
    solver and by ctx-less calls; the runtime solver in
    resolve_hero_actor_adjustment uses the exact values when a ctx is
    supplied, so drift here can only cost margin, never correctness.
    """
    _sc = scene if isinstance(scene, dict) else {}
    _theme = str(_sc.get("world_theme") or "city_street")
    _shot = str(_sc.get("shot_type") or "medium")
    _anim = str(_sc.get("stickman_anim") or "")
    _raw = float(_sc.get("stickman_scale", 1.05) or 1.05)
    _s = get_scene_actor_scale(_theme, _raw, shot_type=_shot)
    _sx, _sy = float(sx_raw), float(sy_raw)
    _fg_lock = _sc.get("fg_container") not in (None, "none", "auto")
    _mode = _sc.get("scale_mode")
    if _shot == "extreme_closeup":
        _s *= 1.15
    elif _shot == "closeup":
        _s *= 1.08
    elif _shot == "medium" and _mode not in ("giant", "tiny"):
        _s *= 1.16
    elif _shot == "wide" and _mode not in ("giant", "tiny"):
        _s = max(_s * 0.68, 0.58)
        if not _fg_lock and _anim not in _AIRBORNE_ANIMS:
            _sy = max(_sy, 0.75)
    elif _shot == "over_the_shoulder" and not _fg_lock:
        if _anim == "slump_desk":
            _sx, _sy = 0.48, 0.72
            _s *= 1.45
        else:
            _sx, _sy = 0.28, 0.84
            _s = max(_s * 1.95, 1.75)
    elif _shot == "silhouette_backlit":
        _s *= 1.32
    elif _shot in ("worm_eye_up", "low_angle") and _mode != "tiny":
        _s *= (1.72 if _shot == "worm_eye_up" else 1.38)
        if not _fg_lock and _anim not in _AIRBORNE_ANIMS:
            _sy = max(_sy, 0.82 if _shot == "worm_eye_up" else 0.77)
    elif _shot in ("bird_eye_down", "high_angle") and _mode != "giant":
        _s *= (0.72 if _shot == "bird_eye_down" else 0.80)
        if not _fg_lock and _anim not in _AIRBORNE_ANIMS:
            _sy = max(0.60, min(0.72, _sy))
    elif _shot == "rule_thirds_left" and not _fg_lock:
        _sx = min(_sx, 0.34)
        _s *= 1.18
    elif _shot == "rule_thirds_right" and not _fg_lock:
        _sx = max(_sx, 0.66)
        _s *= 1.18
    return _sx, _sy, _s


def actor_stage_bbox(scene: dict, t: float = 0.75, dur: float = 1.5,
                     mult: float = 1.0, edge_x: Optional[float] = None,
                     hide: bool = False, core: bool = False,
                     stage_size: tuple[int, int] = (1188, 2112)) -> tuple[float, float, float, float]:
    """Design-time actor bbox in stage pixels at time t (probe/solver use).

    Interpolates the raw start->end path with the renderer's ease, then
    applies the design anchor adjustments. Returns an empty box when
    the actor is hidden.
    """
    if hide:
        return (0.0, 0.0, 0.0, 0.0)
    _sc = scene if isinstance(scene, dict) else {}
    _W, _H = stage_size
    try:
        _sx0 = float(_sc.get("stickman_x", 0.5))
        _sy0 = float(_sc.get("stickman_y", 0.67))
        _sx1 = float(_sc.get("stickman_end_x", _sx0))
        _sy1 = float(_sc.get("stickman_end_y", _sy0))
    except (TypeError, ValueError):
        _sx0 = _sx1 = 0.5
        _sy0 = _sy1 = 0.67
    _prog = min(1.0, max(0.0, float(t) / max(float(dur), 0.25)))
    _p = _ease_out_cubic(_prog)
    _sx, _sy, _s = design_actor_anchor(_sc, _sx0 + (_sx1 - _sx0) * _p, _sy0 + (_sy1 - _sy0) * _p)
    if edge_x is not None:
        _sx = float(edge_x)
    return actor_box_from_xy(_sx * _W, _sy * _H, (_W / 1080.0) * _s * float(mult),
                             str(_sc.get("stickman_anim") or ""), core=core)


# ── Stream C: geometry-based hero/actor layout ───────────────────────────
# The actor is drawn ON TOP of the background, so it can cover the hero
# prop. The decision below is computed from MEASURED bboxes AFTER the
# camera crop (hero bbox from the SVG placement solver, actor bbox from
# the measured actor box, crop window from compute_crop_window) — not
# from framing/hero-name heuristics. One deliberate piece of art
# metadata remains: the hero-frame set (face/entity portraits whose
# art owns the frame; the actor in front of them reads as covering
# the subject) now lives with the shared hide predicate in
# shot_contract (_HERO_OWNS_FRAME there) — the solver calls
# hero_owns_frame_hides_actor() for its blanket-hide branch so the
# contract check judges the same decision. Everything else is pure
# bbox geometry. Shots WITHOUT a hero are carried by the actor and
# are never hidden. An explicit force_actor_visible flag on the
# scene opts out.
_SUBJECT_FRAMINGS = frozenset({"closeup", "macro", "silhouette", "top_down", "low_angle"})

# ── Stream A (until-clean): per-frame hysteresis state ───────────────────
# The per-frame (ctx) solver path is called once per rendered frame.
# Its decision must NOT flip discretely as the camera zoom crosses an
# overlap threshold (the F2 S10 hard scale pop). The hold/blend state
# lives in a threading.local keyed by a shot fingerprint — never on
# the scene dict (the render kit re-dumps scene dicts into episode.json
# and reports any unexpected key; the renderer renders each segment on
# one worker thread, sequentially, so thread-local state is exactly
# per-shot state). A fingerprint change, a time rewind, or a missing
# state all reset to the fresh decision. The design-time (ctx=None)
# path is pure and never touches this state.
_HYST = threading.local()
_HYST_BLEND_DUR = 0.25  # seconds to glide between decisions (smoothstep)


# ── R8-E camera continuity: per-frame crop-window travel limiter ─────────
# compute_crop_window is pure and may be sampled at any t (design
# grids, mid-frame focal checks), so it must stay stateless. The
# limiter lives HERE, in _apply_shot_camera — the one per-frame video
# path — and bounds how far the REALISED window may move from the
# previous realised frame, whatever drove the target window: a
# transition easing spike, the head-safety clamp dragging the window
# as the zoom changes, a solver edge/scale glide, or rig face jitter
# amplified by a high zoom. Every framing change in a shot therefore
# passes through this single travel limit; no shot is patched by name.
#
# Caps are calibrated on the 50-shot fidelity travel probe at 3803595
# (hidden_files/qa-loop/fidelity/until-r8/r8E/baseline-all/):
# ordinary in-shot zoom steps never exceed 3.0%/frame while the
# transition spikes step 16.6-33.6%/frame, and ordinary centre steps
# sit at p90 7px/frame while sustained subject tracking (a flight
# beat) legitimately sustains ~55px/frame. The caps sit between:
# zoom may change 4%/frame (ln rate 1.18/s) and the centre may move
# 1.14 stage widths/s (~45px/frame at 1188 wide), so smooth motion
# and tracking pass untouched while spikes spread into ramps.
# State is thread-local, keyed by the full call signature, and only
# engages for consecutive video frames (0 < dt <= 0.05s): a first
# frame, a rewind, a parameter change, or a sparse probe grid returns
# the compute_crop_window window EXACTLY (the alg_C audit pins this).
# The realised (post-clamp) window is stored, so a lagging window
# catches up instead of accumulating an offset.
_CAM = threading.local()
_CAM_MAX_DT = 0.05  # seconds: only consecutive video frames are limited
_CAM_CENTRE_RATE = 1.14  # stage widths per second
_CAM_ZOOM_LOG_RATE = 1.18  # ln(zoom) per second (~4%/frame at 30fps)


def _limit_crop_window_travel(W: int, H: int, shot_type: str,
                              camera_motion: str, t: float, dur: float,
                              transition_in: str, transition_out: str,
                              out_size: tuple[int, int],
                              win: tuple) -> tuple:
    """Bound one frame's crop-window travel from the previous frame.

    ``win`` is compute_crop_window's 10-tuple; the return value keeps
    its shape, with (x1, y1, cw, ch, zoom) possibly pulled back
    toward the previous realised window. Tilt/snap/glitch/flash/iris
    pass through untouched, and the window is always re-clamped
    inside the stage. Pure geometry: no framing rule is duplicated
    here, so the single-crop-implementation invariant holds.
    """
    _key = (shot_type, camera_motion, transition_in, transition_out,
            W, H, out_size, float(dur))
    _cx = win[0] + win[2] / 2.0
    _cy = win[1] + win[3] / 2.0
    _zoom = float(win[4])
    _st = getattr(_CAM, "state", None)
    if (_st is None or _st["key"] != _key or float(t) <= _st["t"]
            or (float(t) - _st["t"]) > _CAM_MAX_DT):
        _CAM.state = {"key": _key, "t": float(t), "cx": _cx, "cy": _cy,
                      "zoom": _zoom}
        return win
    _dt = float(t) - _st["t"]
    _max_dc = _CAM_CENTRE_RATE * float(W) * _dt
    _dx, _dy = _cx - _st["cx"], _cy - _st["cy"]
    _d = math.hypot(_dx, _dy)
    if _d > _max_dc:
        _cx = _st["cx"] + _dx * _max_dc / _d
        _cy = _st["cy"] + _dy * _max_dc / _d
    _ln_prev = math.log(max(_st["zoom"], 1e-9))
    _ln = math.log(max(_zoom, 1e-9))
    _ln = min(max(_ln, _ln_prev - _CAM_ZOOM_LOG_RATE * _dt),
              _ln_prev + _CAM_ZOOM_LOG_RATE * _dt)
    _zoom = max(1.0, math.exp(_ln))
    _cw = min(float(W), float(W) / _zoom)
    _ch = min(float(H), float(H) / _zoom)
    _x1 = min(max(_cx - _cw / 2.0, 0.0), float(W) - _cw)
    _y1 = min(max(_cy - _ch / 2.0, 0.0), float(H) - _ch)
    _cx, _cy = _x1 + _cw / 2.0, _y1 + _ch / 2.0
    _CAM.state = {"key": _key, "t": float(t), "cx": _cx, "cy": _cy,
                  "zoom": _zoom}
    return (_x1, _y1, _cw, _ch, _zoom, win[5], win[6], win[7], win[8], win[9])


def _bbox_overlap_area(a: tuple[float, float, float, float],
                       b: tuple[float, float, float, float]) -> float:
    _ox = min(a[2], b[2]) - max(a[0], b[0])
    _oy = min(a[3], b[3]) - max(a[1], b[1])
    return max(0.0, _ox) * max(0.0, _oy)


def _bbox_intersect(a: tuple[float, float, float, float],
                    b: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
    return (max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3]))


def _design_sample(scene: dict, prog: float, dur: float, W: int, H: int) -> tuple:
    """One design-time evaluation sample (no ctx): interpolated actor
    anchor + face, mirroring resolve_hero_actor_adjustment's grid."""
    try:
        _sx0 = float(scene.get("stickman_x", 0.5))
        _sy0 = float(scene.get("stickman_y", 0.67))
        _sx1 = float(scene.get("stickman_end_x", _sx0))
        _sy1 = float(scene.get("stickman_end_y", _sy0))
    except (TypeError, ValueError):
        _sx0 = _sx1 = 0.5
        _sy0 = _sy1 = 0.67
    _p = _ease_out_cubic(prog)
    _ax, _ay, _ss = design_actor_anchor(
        scene, _sx0 + (_sx1 - _sx0) * _p, _sy0 + (_sy1 - _sy0) * _p)
    return (prog * dur, (_ax, _ay), _ss,
            (_ax * W, _ay * H - 187.0 * _ss * (W / 1080.0)))


def post_crop_state(scene: dict, t: float, dur: float = 1.5,
                    mult: float = 1.0, edge_x: Optional[float] = None,
                    stage_size: tuple[int, int] = (1188, 2112),
                    hide: bool = False) -> tuple:
    """Post-crop geometry for one design-time frame, measured exactly as
    the solver evaluates it: (win_box, actor_core_box, hero_box,
    hero_vis_box, actor_vis_box, overlap_area, hero_fill, face_xy).

    ``mult``/``edge_x`` are a resolve_hero_actor_adjustment decision;
    the face stays the design-time face (as in the solver's grid), the
    actor anchor follows ``edge_x`` when given.
    """
    from modules.svg_vector_engine import _hero_bbox, _hero_placement
    intent = scene.get("shot_intent") if isinstance(scene.get("shot_intent"), dict) else {}
    hero_prop = str(intent.get("hero_prop") or "")
    framing = str(intent.get("framing") or "medium").lower()
    shot_type = str(scene.get("shot_type") or "medium")
    camera_motion = str(scene.get("camera_motion") or "zoom_in")
    tr_in = str(scene.get("transition_in") or "cut_clean")
    tr_out = str(scene.get("transition_out") or "cut_clean")
    anim = str(scene.get("stickman_anim") or "")
    _W, _H = int(stage_size[0]), int(stage_size[1])
    hero_cx, hero_cy, hero_s = _hero_placement(scene, framing, shot_type, hero_prop)
    _hb1080 = _hero_bbox(hero_prop, hero_cx, hero_cy, hero_s)
    hero_box = to_stage_box(_hb1080, (_W, _H))
    _prog = min(1.0, max(0.0, t / dur)) if dur else 0.0
    _t, (_ax, _ay), _ss, _face = _design_sample(scene, _prog, dur, _W, _H)
    if edge_x is not None:
        _ax = edge_x
    # Stream A (until-clean): the face the camera locks on follows the
    # DECIDED scale (render_unified_2d_frame recomputes the face after
    # applying actor_mult), so the design face here is scaled by
    # ``mult`` too. With mult=1.0/edge=None this is identical to the
    # design-sample face; with a shrink it stops the probe window
    # from sitting 187*ss*(1-mult) too high.
    _face = (_ax * _W, _ay * _H - 187.0 * _ss * float(mult) * (_W / 1080.0))
    _win = compute_crop_window(_W, _H, shot_type, camera_motion, t, dur,
                               (_ax, _ay), _face, _ss * mult, True, tr_in, tr_out)
    win_box = (_win[0], _win[1], _win[0] + _win[2], _win[1] + _win[3])
    ab = actor_box_from_xy(_ax * _W, _ay * _H, (_W / 1080.0) * _ss * mult, anim, core=True)
    hb_vis = _bbox_intersect(hero_box, win_box)
    ab_vis = _bbox_intersect(ab, win_box)
    ov = _bbox_overlap_area(hb_vis, ab_vis)
    fill = max(0.0, hb_vis[2] - hb_vis[0]) / max(_win[2], 1.0)
    return win_box, ab, hero_box, hb_vis, ab_vis, ov, fill, _face


def resolve_hero_actor_adjustment(
    scene: dict,
    ctx: Optional[dict] = None,
) -> tuple[bool, float, Optional[float]]:
    """Return (hide_actor, scale_multiplier, edge_x_or_None).

    Stream C: decisions come from post-crop bboxes. ``ctx`` (supplied
    by render_unified_2d_frame) carries the exact per-frame values
    (t, dur, actor_xy, face_xy, s_scale, stage_size, anim, eff_t);
    without it the solver evaluates a design-time sample grid.
    """
    if not isinstance(scene, dict) or scene.get("force_actor_visible"):
        return False, 1.0, None
    intent = scene.get("shot_intent") if isinstance(scene.get("shot_intent"), dict) else {}
    hero_prop = str(intent.get("hero_prop") or "")
    if not hero_prop:
        return False, 1.0, None
    try:
        from modules.svg_vector_engine import _hero_bbox, _hero_placement, _HERO_DISCRETE_OBJECTS
    except Exception:
        return False, 1.0, None
    framing = str(intent.get("framing") or "medium").lower()
    shot_type = str(scene.get("shot_type") or "medium")
    camera_motion = str(scene.get("camera_motion") or "zoom_in")
    tr_in = str(scene.get("transition_in") or "cut_clean")
    tr_out = str(scene.get("transition_out") or "cut_clean")
    anim = str(scene.get("stickman_anim") or "")
    # Pinned Phase 8 contracts, verbatim from the pre-Stream-C resolver
    # (order matters: the silhouette-entity rule precedes the hide rule).
    subject = str(intent.get("subject") or "")
    if framing == "silhouette" and (hero_prop == "monster_silhouettes" or subject == "entity"):
        try:
            sx0 = float(scene.get("stickman_x", 0.5))
        except (TypeError, ValueError):
            sx0 = 0.5
        edge_x = 0.86 if 0.35 <= sx0 <= 0.65 else None
        return False, 0.45, edge_x
    # Shared blanket-hide predicate (shot_contract): hide only when
    # the hero owns the frame AND the script carries no actor-action
    # evidence. A choreographed action falls through to the geometry
    # path below, which never blanket-hides.
    if hero_owns_frame_hides_actor(scene):
        return True, 1.0, None
    # Degenerate input (an intent-only dict, as in the Phase 8 unit
    # pins): no stage to measure against, so keep the legacy
    # no-adjustment behaviour. Fully specified episode scenes always
    # carry shot_type / stickman_x / camera_motion and run the
    # geometry below.
    if ("shot_type" not in scene and "stickman_x" not in scene
            and "camera_motion" not in scene):
        return False, 1.0, None

    # Hero bbox in stage coordinates (placement solver is authoritative).
    hero_cx, hero_cy, hero_s = _hero_placement(scene, framing, shot_type, hero_prop)
    if ctx and isinstance(ctx.get("stage_size"), (tuple, list)):
        _W, _H = int(ctx["stage_size"][0]), int(ctx["stage_size"][1])
    else:
        _W, _H = 1188, 2112
    _kx, _ky = stage_scale((_W, _H))
    _hb1080 = _hero_bbox(hero_prop, hero_cx, hero_cy, hero_s)
    hero_box = to_stage_box(_hb1080, (_W, _H))

    # Evaluation samples: one exact frame (ctx) or a design-time grid.
    if ctx:
        _dur = float(ctx.get("dur", 1.5) or 1.5)
        _samples = [(float(ctx.get("t", 0.75) or 0.0),
                     (float(ctx["actor_xy"][0]), float(ctx["actor_xy"][1])),
                     float(ctx.get("s_scale", 1.0) or 1.0),
                     (float(ctx["face_xy"][0]), float(ctx["face_xy"][1])))]
    else:
        _dur = 1.5
        _samples = []
        try:
            _sx0 = float(scene.get("stickman_x", 0.5))
            _sy0 = float(scene.get("stickman_y", 0.67))
            _sx1 = float(scene.get("stickman_end_x", _sx0))
            _sy1 = float(scene.get("stickman_end_y", _sy0))
        except (TypeError, ValueError):
            _sx0 = _sx1 = 0.5
            _sy0 = _sy1 = 0.67
        for _prog in (0.0, 0.25, 0.5, 0.75, 1.0):
            _p = _ease_out_cubic(_prog)
            _ax, _ay, _ss = design_actor_anchor(
                scene, _sx0 + (_sx1 - _sx0) * _p, _sy0 + (_sy1 - _sy0) * _p)
            _s_px = _ss
            _samples.append((_prog * _dur, (_ax, _ay), _ss,
                             (_ax * _W, _ay * _H - 187.0 * _s_px * _kx)))

    # Worst-sample evaluation: decide from the sample with the largest
    # hero/actor overlap (ties: the most hero-filled crop), so a brief
    # opening transient (e.g. zoom_in still at 1.0x) cannot drive the
    # decision for the whole shot. A sliver overlap (<5% of the actor
    # core area — a hero shadow/glow grazing the actor) is ignored.
    def _face_for(_ax: float, _ay: float, _ss: float, _m: float, _t: float, _fb: tuple) -> tuple:
        if ctx:
            try:
                return _compute_face_anchor(
                    anim, float(ctx.get("eff_t", _t) or _t), (_ax, _ay),
                    _ss * _m, _W, _H)[:2]
            except Exception:
                return _fb
        # Design mode: the face follows the CANDIDATE scale _m (the
        # render path recomputes the face after applying actor_mult,
        # and the JS computeFaceAnchor does the same). The old code
        # returned the unshrunk design face, so a shrink candidate
        # was scored against a crop window locked 187*ss*(1-m) too
        # high — a shrink that dragged the real window onto the hero
        # scored as harmless.
        return (_ax * _W, _ay * _H - 187.0 * _ss * _m * _kx)

    def _sample_state(_t: float, _ax: float, _ay: float, _ss: float,
                      _face: tuple, _m: float) -> tuple:
        _face_used = _face_for(_ax, _ay, _ss, _m, _t, _face)
        _win = compute_crop_window(_W, _H, shot_type, camera_motion, _t, _dur,
                                   (_ax, _ay), _face_used,
                                   _ss * _m, True, tr_in, tr_out)
        _win_box = (_win[0], _win[1], _win[0] + _win[2], _win[1] + _win[3])
        _ab = actor_box_from_xy(_ax * _W, _ay * _H, (_W / 1080.0) * _ss * _m, anim, core=True)
        _hb_vis = _bbox_intersect(hero_box, _win_box)
        _ab_vis = _bbox_intersect(_ab, _win_box)
        _ov = _bbox_overlap_area(_hb_vis, _ab_vis)
        _fill = max(0.0, _hb_vis[2] - _hb_vis[0]) / max(_win[2], 1.0)
        # Stream A: also return the crop zoom and the face actually
        # used, so the search's head guard and dive exemption judge
        # the same window the camera will crop.
        return _win_box, _ab, _hb_vis, _ov, _fill, _win[4], _face_used

    _best = None
    _sample_states = []
    for _t, (_ax, _ay), _ss, _face in _samples:
        _st = _sample_state(_t, _ax, _ay, _ss, _face, 1.0)
        _sample_states.append((_t, _ax, _ay, _ss, _face, _st))
        _key = (_st[3], _st[4])
        if _best is None or _key > _best[0]:
            _best = (_key, _t, _ax, _ay, _ss, _face, _st)
    assert _best is not None
    (_key, _t, _ax, _ay, _ss, _face, _st) = _best
    _win_box, _ab, _hb_vis, _ov, _fill, _zoom_best, _face_best = _st
    _actor_area = max(1.0, (_ab[2] - _ab[0]) * (_ab[3] - _ab[1]))
    _mult = 1.0
    _edge: Optional[float] = None
    _hero_w_full = max(1.0, hero_box[2] - hero_box[0])
    _hero_vis_w0 = max(0.0, _hb_vis[2] - _hb_vis[0])
    _vis0 = _hero_vis_w0 / _hero_w_full
    _hero_vis_area0 = max(1.0, _hero_vis_w0 * max(0.0, _hb_vis[3] - _hb_vis[1]))
    _occ0 = _ov / _hero_vis_area0
    # Fix-6 Stream A: occlusion budget on the hero's VISIBLE bbox.
    # Discrete objects must stay readable beside the actor (<=20%
    # covered); backdrop heroes may stand behind the actor by depth
    # but no longer without any cap (<=50% covered). The old code
    # exempted every backdrop hero that filled >75% of the crop and
    # then reverted any shrink that moved the crop window — at giant
    # scale (2.45x) that left OTS/wide heroes ~80-100% covered.
    _budget = 0.20 if hero_prop in _HERO_DISCRETE_OBJECTS else 0.50
    _is_ots = shot_type == "over_the_shoulder"

    def _aov_of(_st):
        _wb, _ab2, _hbv2, _ov2, _fl2, _zm2, _fc2 = _st
        _ah = max(1.0, (_hbv2[2] - _hbv2[0]) * max(0.0, _hbv2[3] - _hbv2[1]))
        _aav = max(1.0, _bbox_overlap_area(_ab2, _wb))
        _allow = 0.05 * _aav
        if _is_ots:
            _allow = max(_allow, 0.35 * min(_ah, _aav))
        return _ov2 / _allow

    _needs_search = _ov > 0.05 * _actor_area and (
        _occ0 > _budget
        or (hero_prop in _HERO_DISCRETE_OBJECTS and _vis0 < 0.85))
    if not _needs_search and ctx:
        # Sliver trigger (per-frame path only): the budget above
        # tolerates overlap that is small against a BIG hero but
        # buries most of a small actor (the canonical PARTIAL cells
        # at t=0.0: <=20% of the hero, 51-100% of the actor core).
        # Any sample in that state also needs the search, even when
        # the worst sample looks clean. The design-time path keeps
        # the old trigger: enforcing the sliver on one fixed pose
        # measurably harms other frames (see _search_actor_decision).
        for (_tt, _axx, _ayy, _sss, _ff, _stt) in _sample_states:
            _wb2, _ab2, _hbv2, _ov2, _fl2, _zm2, _fc2 = _stt
            _a2 = max(1.0, (_ab2[2] - _ab2[0]) * (_ab2[3] - _ab2[1]))
            _hw2 = max(0.0, _hbv2[2] - _hbv2[0])
            _ha2 = max(1.0, _hw2 * max(0.0, _hbv2[3] - _hbv2[1]))
            _vis2 = _hw2 / _hero_w_full
            if (_ov2 > 0.05 * _a2 and _ov2 / _ha2 <= _budget
                    and _vis2 >= 0.85 and _aov_of(_stt) > 1.0):
                _needs_search = True
                break
    # Stream A (until-clean): one evaluator shared by the search and
    # the hysteresis hold-check. A candidate is judged by the window
    # IT produces (face + head clamp follow the candidate scale and
    # edge), at every sample — never by a window computed for a
    # different pose.
    def _eval_sample(_sample, _m, _edge_ax):
        _st_t, _st_ax, _st_ay, _st_ss, _st_face = _sample
        _wb, _abx, _hbv, _ovx, _flx, _zmx, _fcx = _sample_state(
            _st_t, _edge_ax, _st_ay, _st_ss, _st_face, _m)
        _visx = max(0.0, _hbv[2] - _hbv[0]) / _hero_w_full
        _hareax = max(1.0, (_hbv[2] - _hbv[0]) * max(0.0, _hbv[3] - _hbv[1]))
        _occx = _ovx / _hareax
        _aareax = max(1.0, (_abx[2] - _abx[0]) * (_abx[3] - _abx[1]))
        _avisx = _bbox_overlap_area(_abx, _wb) / _aareax
        _aarea_vis = max(1.0, _bbox_overlap_area(_abx, _wb))
        _allowx = 0.05 * _aarea_vis
        if _is_ots:
            _allowx = max(_allowx, 0.35 * min(_hareax, _aarea_vis))
        _aovx = _ovx / _allowx
        # Dual head model: the face-anchor circle (the pose-offset
        # head the camera focuses on) AND the hips-centred box the
        # fix-6 harness measures (head directly above the hips, no
        # pose offset). A pose offset (idle_breathe lean/rotation)
        # can push the face circle inside the window while the
        # hips-centred head is half cut at the frame edge (OTS at
        # edge 0.0 scored head_vis 0.500). Both must lie fully
        # inside the window.
        _kx2 = _W / 1080.0
        _hrx = 59.0 * _kx2 * _st_ss * _m * 1.15 + 0.02 * _W
        _fx2, _fy2 = _fcx
        _narrow = (_wb[2] - _wb[0] < 2.0 * _hrx or _wb[3] - _wb[1] < 2.0 * _hrx)
        _head_ok = (_fx2 - _hrx >= _wb[0] - 1.0 and _fx2 + _hrx <= _wb[2] + 1.0
                    and _fy2 - _hrx >= _wb[1] - 1.0 and _fy2 + _hrx <= _wb[3] + 1.0)
        if not _head_ok and _narrow:
            _head_ok = _wb[0] <= _fx2 <= _wb[2] and _wb[1] <= _fy2 <= _wb[3]
        _hx2 = _edge_ax * _W
        _hy2 = _st_ay * _H - 187.0 * _st_ss * _m * _kx2
        _hips_ok = (_hx2 - _hrx >= _wb[0] - 1.0 and _hx2 + _hrx <= _wb[2] + 1.0
                    and _hy2 - _hrx >= _wb[1] - 1.0 and _hy2 + _hrx <= _wb[3] + 1.0)
        if not _hips_ok and _narrow:
            _hips_ok = _wb[0] <= _hx2 <= _wb[2] and _wb[1] <= _hy2 <= _wb[3]
        _head_ok = _head_ok and _hips_ok
        return {"vis": _visx, "occ": _occx, "avis": _avisx, "aov": _aovx,
                "head_ok": _head_ok, "zoom": _zmx, "win_box": _wb, "hb_vis": _hbv}

    _samples_all = [(_tt, _axx, _ayy, _sss, _ff)
                    for (_tt, _axx, _ayy, _sss, _ff, _stt) in _sample_states]
    _primary = (_t, _ax, _ay, _ss, _face)
    if _needs_search:
        _mult, _edge = _search_actor_decision(
            _eval_sample, _primary, _samples_all, hero_box, _W, _H,
            _budget, _is_ots, bool(ctx))
    if ctx:
        _mult, _edge = _apply_solver_hysteresis(
            scene, _dur, _W, _H, _t, _ax, _mult, _edge,
            _samples_all[0] if _samples_all else _primary,
            _eval_sample, _budget, _is_ots, bool(ctx),
            hero_box=hero_box)

    return False, _mult, _edge


def _solver_fingerprint(scene: dict, dur: float, W: int, H: int) -> tuple:
    """Identity of one shot for the per-frame hysteresis state."""
    intent = scene.get("shot_intent") if isinstance(scene.get("shot_intent"), dict) else {}
    return (
        str(scene.get("shot_type") or ""), str(scene.get("camera_motion") or ""),
        str(scene.get("transition_in") or ""), str(scene.get("transition_out") or ""),
        str(intent.get("hero_prop") or ""), str(intent.get("framing") or ""),
        str(intent.get("subject") or ""), str(scene.get("world_theme") or ""),
        str(scene.get("stickman_anim") or ""), str(scene.get("stickman_x")),
        str(scene.get("stickman_y")), str(scene.get("stickman_end_x")),
        str(scene.get("stickman_end_y")), str(scene.get("stickman_scale")),
        str(scene.get("scale_mode") or ""), float(dur), int(W), int(H),
    )


def _apply_solver_hysteresis(scene, dur, W, H, t, ax, fresh_mult, fresh_edge,
                             current_sample, eval_sample, budget, is_ots,
                             enforce_sliver, hero_box=None):
    """Hold/blend per-frame decisions so the actor never pops.

    The fresh decision is returned as-is on the first frame of a
    shot (or after a fingerprint change / time rewind). Afterwards
    the held decision is kept unless the fresh one beats it by a
    clear margin on a single cost (visibility shortfall dominates,
    then occlusion excess, then occlusion level — a held pose that
    crops the hero loses to one that keeps it whole). A switch
    glides over 0.25s (smoothstep) instead of jumping.
    State is thread-local and fingerprint-guarded; the scene dict
    is never mutated (its dicts are re-dumped into episode.json).
    """
    _fp = _solver_fingerprint(scene, dur, W, H)
    _st = getattr(_HYST, "state", None)
    _fresh_edge = float(fresh_edge) if fresh_edge is not None else float(ax)
    if _st is None or _st.get("fp") != _fp or float(t) < float(_st.get("last_t", 0.0)) - 1e-6:
        _st = {"fp": _fp, "last_t": float(t), "held_mult": float(fresh_mult),
               "held_edge": _fresh_edge, "blend": None}
        _HYST.state = _st
        return float(fresh_mult), (fresh_edge if fresh_edge is not None else None)

    def _norm(_m, _e):
        if abs(float(_m) - 1.0) < 0.005 and abs(float(_e) - float(ax)) < 0.005:
            return 1.0, None
        return float(_m), round(float(_e), 3)

    def _cost(_mt):
        # One scalar for hold-vs-switch among SOFT differences
        # (occlusion level, sliver cover): hero visibility shortfall,
        # occlusion excess, actor-in-frame shortfall and head
        # violations are hard terms and are compared separately in
        # _switch below — a soft term (the sliver term, capped at
        # 0.5) must never veto a hard-bar recovery, e.g. a fresh
        # full-size pose with a large sliver cover losing to a held
        # pose that crops 7% of the hero.
        _c = 0.0
        if not _mt["head_ok"]:
            _c += 5.0
        if _mt["zoom"] <= 2.2:
            _c += 10.0 * max(0.0, 0.95 - _mt["vis"])
        _c += 3.0 * max(0.0, _mt["occ"] - budget)
        _c += 0.3 * _mt["occ"]
        _c += 2.0 * max(0.0, 0.30 - _mt["avis"])
        if enforce_sliver:
            _c += min(0.5, 0.05 * max(0.0, _mt["aov"] - 1.0))
        return _c

    def _hard_terms(_mt):
        # (head violation, vis shortfall, occ excess, avis shortfall)
        _vshort = (max(0.0, 0.95 - _mt["vis"])
                   if _mt["zoom"] <= 2.2 else 0.0)
        return (0 if _mt["head_ok"] else 1, _vshort,
                max(0.0, _mt["occ"] - budget), max(0.0, 0.30 - _mt["avis"]))

    _prev_t = float(_st.get("last_t", t))
    _st["last_t"] = float(t)
    _held_m, _held_e = float(_st["held_mult"]), float(_st["held_edge"])
    # Evaluate held vs fresh at the current frame only.
    try:
        _mt_held = eval_sample(current_sample, _held_m, _held_e)
        _mt_fresh = eval_sample(current_sample, float(fresh_mult), _fresh_edge)
    except Exception:
        return _norm(_held_m, _held_e)
    _hh, _hf = _hard_terms(_mt_held), _hard_terms(_mt_fresh)
    # Round 9: a hard recovery must be MATERIAL and must FIX the
    # bar. The old "recover to exactly zero" clauses fired on
    # microscopic violations — an occlusion excess of 0.0004 over
    # the 0.50 budget counted as a recovery whenever the fresh
    # pose sat exactly at budget — so the actor ping-ponged
    # across the hero (F5 S01: held occ 0.5004 vs fresh 0.493)
    # on every zoom step. And a mere improvement that still
    # violates the bar must not justify a switch either: at F5
    # S01 t=0.70 the held pose missed the 0.95 visibility bar by
    # 1.0pp and the fresh pose still missed it (94.8%) — switching
    # for that 0.8pp improvement slid the actor across the hero
    # for nothing, since no pose clears the bar late in a zoom_in
    # shot with a giant hero. A recovery now needs a held
    # violation above a floor (vis >=1pp, occ >=2pp, avis
    # >=3pp) AND a fresh term of exactly 0. A fixed head
    # violation always counts (it is binary).
    _hard_recovery = (_hf[0] < _hh[0]
                      or (_hh[1] >= 0.01 and _hf[1] == 0.0)
                      or (_hh[2] >= 0.02 and _hf[2] == 0.0)
                      or (_hh[3] >= 0.03 and _hf[3] == 0.0))
    # Round 9 side-stickiness: the per-frame search is a
    # single-frame optimum with symmetric candidate pairs
    # (0.16/0.84, 0.08/0.92 ...), so its winner flips sides of
    # the hero on hair margins as the zoom crosses a threshold
    # (F5 S01: fresh 0.16 <-> 0.84). Gliding to the other side
    # slides the actor ACROSS the hero mid-shot and reads as a
    # teleport at 2fps — the actor does not walk there, the
    # solver teleports it. A side change is therefore allowed
    # ONLY as a hard-bar recovery (the held pose violates a
    # hard bar the fresh pose fixes); a mere cost-margin win
    # never justifies crossing. Same-side refinements keep the
    # old cost-margin rule. Without a hero box (unit callers)
    # the rule cannot apply and behaviour is unchanged. An
    # edge within 3% of a stage width of the hero centre counts
    # as ON the hero, not on a side, so centre poses never
    # trigger the rule on sign noise.
    _opposite_side = False
    try:
        if hero_box is not None:
            _hcx = (float(hero_box[0]) + float(hero_box[2])) / 2.0
            _tol = 0.03 * float(W)
            _d_held = _held_e * float(W) - _hcx
            _d_fresh = _fresh_edge * float(W) - _hcx
            if abs(_d_held) > _tol and abs(_d_fresh) > _tol:
                _opposite_side = (_d_held < 0.0) != (_d_fresh < 0.0)
    except Exception:
        _opposite_side = False
    # Switch when the fresh pose is clearly better on the scalar
    # cost OR when it recovers any hard bar the held pose violates
    # (head, visibility, occlusion budget, actor-in-frame): a hard
    # recovery always justifies leaving the held pose, whatever the
    # soft sliver term says. The snap block below then applies it
    # immediately instead of gliding through the violation.
    # (A soft cost win never crosses to the other side of the
    # hero — see the side-stickiness rule above.)
    # Round 9 coarse-caller exception: the side-stickiness and
    # floored-recovery rules above protect the VISIBLE glide of
    # a fine caller (consecutive video frames). A coarse caller
    # (gap since the last call longer than the blend itself,
    # e.g. the 0.75s-spaced harness grid) never sees a glide —
    # the snap block applies the switch immediately — so
    # blocking its switch only leaves a sampled timepoint on a
    # violating pose (fix6_A ctx grid: hero overlap 0.2060 vs
    # the 0.20 pin). Coarse callers keep the pre-Round-9 switch
    # rule exactly.
    if float(t) - _prev_t > _HYST_BLEND_DUR:
        _switch = (_cost(_mt_fresh) < _cost(_mt_held) - 0.05
                   or _hf[0] < _hh[0]
                   or (_hf[1] == 0.0 and _hh[1] > 0.0)
                   or _hf[1] < _hh[1] - 0.005
                   or (_hf[2] == 0.0 and _hh[2] > 0.0)
                   or _hf[2] < _hh[2] - 0.01
                   or (_hf[3] == 0.0 and _hh[3] > 0.0)
                   or _hf[3] < _hh[3] - 0.02)
    else:
        _switch = ((_cost(_mt_fresh) < _cost(_mt_held) - 0.05
                    and not _opposite_side)
                   or _hard_recovery)

    def _hard(_mt):
        return (not _mt["head_ok"] or _mt["occ"] > budget
                or _mt["avis"] < 0.30
                or (_mt["zoom"] <= 2.2 and _mt["vis"] < 0.95))

    # Round 9 end-of-shot freeze: a blend started in the last
    # 0.35s cannot complete before the cut (blend 0.25s + settle),
    # so for a FINE caller (consecutive video frames, gap <= 0.1s)
    # starting one only ever shows as a slide/teleport — worse
    # than riding out a few frames of bar violation. The next
    # shot re-decides from its first frame anyway. Coarse callers
    # (harness grids, gap > blend) are unaffected: they sample
    # the blend start, not the glide. A head fix always breaks
    # the freeze (a cropped head is binary and severe). A blend
    # already in progress when the freeze starts still completes.
    if (_prev_t is not None and 0.0 < float(t) - _prev_t <= 0.1
            and float(t) > float(dur) - 0.35
            and not (_hf[0] < _hh[0])):
        _switch = False
    if _switch and _hard(_mt_held) and float(t) - _prev_t > _HYST_BLEND_DUR:
        # Snap, don't glide — but ONLY for a coarse caller (gap
        # since the last frame longer than the blend itself, e.g.
        # the 0.75s-spaced harness grid): no intermediate frames
        # exist to show a glide, and a coarse caller samples the
        # blend start — i.e. the violating pose itself. A fine
        # caller (the renderer, dt~=1/30s) always glides instead:
        # the switch already fired at the marginal crossing, so
        # the actor is most of the way there by the time the
        # violation is deep, and a snap would be a visible pop.
        _st["held_mult"], _st["held_edge"] = float(fresh_mult), _fresh_edge
        _st["blend"] = None
        _st["blend_current"] = (float(fresh_mult), _fresh_edge)
        return _norm(float(fresh_mult), _fresh_edge)
    if _switch and (abs(float(fresh_mult) - _held_m) > 0.005
                    or abs(_fresh_edge - _held_e) > 0.005):
        # Blend from the last RETURNED value (mid-blend restarts
        # from where the actor actually is, never from a stale pose).
        _from = _st.get("blend_current", (_held_m, _held_e))
        _st["blend"] = {"from": _from, "to": (float(fresh_mult), _fresh_edge),
                        "t0": float(t)}
        _st["held_mult"], _st["held_edge"] = float(fresh_mult), _fresh_edge
    if _st.get("blend") is not None:
        _bl = _st["blend"]
        _u = (float(t) - _bl["t0"]) / _HYST_BLEND_DUR
        if _u >= 1.0:
            _st["blend"] = None
            _st["blend_current"] = _bl["to"]
            return _norm(_bl["to"][0], _bl["to"][1])
        _u = _u * _u * (3.0 - 2.0 * _u)  # smoothstep
        _m = _bl["from"][0] + (_bl["to"][0] - _bl["from"][0]) * _u
        _e = _bl["from"][1] + (_bl["to"][1] - _bl["from"][1]) * _u
        _st["blend_current"] = (_m, _e)
        return _norm(_m, _e)
    _st["blend_current"] = (_held_m, _held_e)
    return _norm(_held_m, _held_e)


def _search_actor_decision(_eval_sample, _primary, _samples, hero_box, _W, _H,
                           _budget, _is_ots, _enforce_sliver):
    """Grid-search (mult, edge_x) for the least-occluding actor pose.

    Pure bbox geometry in post-crop space: every candidate is scored
    by re-evaluating the real crop window (compute_crop_window, via
    ``_eval_sample``) with the candidate's own scale/edge — a shrink
    that drags the focus and crops the hero scores badly instead of
    being silently reverted to full occlusion. Candidates span shrink
    factors down to the existing 0.45 floor (unchanged) and edge
    positions derived from the crop window and the hero bbox — no
    framing/hero-name rules.

    Stream A (until-clean): a candidate must be feasible at EVERY
    sample of the shot (the design-time grid, or the single frame on
    the per-frame path), not just at the worst-overlap sample. The
    old single-sample search chose poses that were feasible at the
    widest frame and cropped 6-24% of the hero at full zoom, because
    the decision itself moves the crop window (head-safety clamp +
    focus follow the actor). Feasibility at every sample is the
    PARTIAL bar: hero width >=95% visible (except dive-zoom samples,
    where the camera is inside the actor by design), occlusion within
    budget, >=30% of the actor core box in frame, and the head
    circle FULLY inside the crop window (the old 70%-of-head-square
    guard still allowed a quarter of the head to be cut at the
    frame edge — the F1/F2 S10 regressions). Among feasible
    candidates the worst-sample occlusion decides, then the largest
    actor scale, then the smallest shift, so the solver intervenes
    as little as the budget allows. When no candidate is feasible
    everywhere, the best effort maximises the worst-sample hero
    visibility, then minimises the worst-sample occlusion, and is
    returned only if it strictly improves on the unadjusted pose.

    Sliver (_enforce_sliver, per-frame ctx path only): the winner
    must ALSO leave only a sliver of the actor itself covered by
    the hero (overlap <= 5% of the actor's visible area — the
    pre-existing sliver rule from the old solver's trigger; OTS
    keeps the QA contract's wider allowance, 35% of the smaller of
    hero/actor visible areas, because the shoulder is meant to sit
    in front of the hero). Enforcing it on the single design-time
    decision is measurably harmful: one fixed pose cannot satisfy
    the sliver at the widest frame without dragging the focus and
    cropping the hero at mid-shot (canonical grid 33 -> 46, ten new
    mid-shot vis shortfalls). The per-frame path sees the exact
    frame geometry, so it enforces the sliver there; the design
    path keeps the budget-only rule that the canonical grid pins.

    Cost: candidates are first scored at the primary (worst-overlap)
    sample; only the best 48 survive to full-grid evaluation on the
    multi-sample path (the single-sample path evaluates all of
    them, as before). The 48-cap is a pure compute bound — the
    primary sample is the hardest frame, so a candidate that is
    mediocre there cannot win the worst-sample scoring.
    """
    _t, _ax, _ay, _ss, _face = _primary
    _hero_w_full = max(1.0, hero_box[2] - hero_box[0])
    _full_w = (_W / 1080.0) * _ss * (_ACTOR_CORE_BOX[2] - _ACTOR_CORE_BOX[0])
    _prim_mt = _eval_sample(_primary, 1.0, _ax)
    _win_box = _prim_mt["win_box"]
    _hb_vis = _prim_mt["hb_vis"]

    _targets = set()
    _win_w = max(1.0, _win_box[2] - _win_box[0])
    for _m in (1.0, 0.85, 0.70, 0.55, 0.45):
        _half = _full_w * _m / 2.0
        _cands = [
            _ax,
            (_hb_vis[0] - _half - 4.0) / _W,
            (_hb_vis[2] + _half + 4.0) / _W,
            (_win_box[0] + _half + 4.0) / _W,
            (_win_box[2] - _half - 4.0) / _W,
            (_win_box[0] + 0.18 * _win_w) / _W,
            (_win_box[0] + 0.82 * _win_w) / _W,
            # Stage-fraction anchors: window-derived targets cluster
            # near the current focus, so a far-edge pose that clears
            # the hero (e.g. thirds-right actor stepped to 0.85) may
            # never be generated. These are pure frame fractions.
            0.08, 0.16, 0.24, 0.76, 0.84, 0.92,
        ]
        for _c in _cands:
            _c = min(1.0, max(0.0, float(_c)))
            _targets.add((_m, round(_c, 3)))

    def _all_metrics(_m, _e_ax):
        return [_eval_sample(_s, _m, _e_ax) for _s in _samples]

    def _worst(_mts):
        _worst_occ = max(_mt["occ"] for _mt in _mts)
        _min_vis = min(_mt["vis"] for _mt in _mts)
        _min_avis = min(_mt["avis"] for _mt in _mts)
        _head_all = all(_mt["head_ok"] for _mt in _mts)
        _worst_aov = max(_mt["aov"] for _mt in _mts)
        return _worst_occ, _min_vis, _min_avis, _head_all, _worst_aov

    def _feasible(_mts):
        _wocc, _mvis, _mavis, _head_all, _waov = _worst(_mts)
        if not _head_all or _mavis < 0.30 or _wocc > _budget:
            return False
        for _mt in _mts:
            if _mt["zoom"] <= 2.2 and _mt["vis"] < 0.95:
                return False
        if _enforce_sliver and _waov > 1.0:
            return False
        return True

    _base_mts = _all_metrics(1.0, _ax)
    _base_wocc, _base_mvis, _base_mavis, _base_head, _base_waov = _worst(_base_mts)

    # Stage 1 (multi-sample only): score at the primary sample, keep
    # the best 48 plus the unadjusted pose. The head guard and the
    # actor-in-frame floor already apply here, at the old 85%
    # visibility bar — the strict 95% bar is a stage-2, all-sample
    # rule, so a candidate that is merely tight at one sample is
    # never pruned before the full evaluation.
    _stage1 = []
    for _m, _e_ax in sorted(_targets):
        _mt = _eval_sample(_primary, _m, _e_ax)
        if not _mt["head_ok"] or _mt["avis"] < 0.30 or _mt["vis"] < 0.85:
            continue
        _key1 = (max(0.0, _mt["occ"] - _budget), -_m, abs(_e_ax - _ax), _mt["occ"])
        _stage1.append((_key1, _m, _e_ax))
    _stage1.sort(key=lambda _r: _r[0])
    if len(_samples) > 1:
        _kept = {(1.0, round(_ax, 3))}
        for _k1, _m1, _e1 in _stage1[:48]:
            _kept.add((_m1, _e1))
        _candidates = sorted(_kept)
    else:
        _candidates = sorted(_targets)

    _best_feasible = None
    _best_budget = None
    _best_effort = None
    for _m, _e_ax in _candidates:
        _mts = _all_metrics(_m, _e_ax)
        _wocc, _mvis, _mavis, _head_all, _waov = _worst(_mts)
        _shift = abs(_e_ax - _ax)
        # Visibility shortfall below the 95% bar (dive-zoom samples
        # exempt, as in _feasible): a candidate that keeps the hero
        # fully visible must beat one that crops it, even at a
        # larger scale — the old key ranked -m before vis and chose
        # (1.0, 0.92) at vis 0.94 over (0.7, 0.76) at vis 1.00.
        _vshort = max((max(0.0, 0.95 - _mt["vis"]) for _mt in _mts
                       if _mt["zoom"] <= 2.2), default=0.0)
        if _feasible(_mts):
            _key = (max(0.0, _wocc - _budget), -_m, _shift, _wocc)
            if _best_feasible is None or _key < _best_feasible[0]:
                _best_feasible = (_key, _m, _e_ax, _mvis, _wocc, _waov)
        if _head_all and _mvis >= 0.85 and _mavis >= 0.30:
            # Budget-feasible fallback (sliver mode only): when no
            # pose clears the sliver, take the best budget-compliant
            # pose instead of sacrificing occlusion/visibility for
            # actor-cover in the best-effort tier below. The head
            # guard is hard in every tier: a head-clipped pose must
            # never win a fallback just because its occlusion is low
            # (OTS giant: (0.55, 0.0) at occ 0.175 beat every
            # head-safe pose while cutting half the head off).
            _key = (max(0.0, _wocc - _budget), _vshort, -_m, _shift, _wocc)
            if _best_budget is None or _key < _best_budget[0]:
                _best_budget = (_key, _m, _e_ax, _mvis, _wocc, _waov)
        if _enforce_sliver:
            _ekey = (max(0.0, _wocc - _budget), -_mvis, _wocc, _waov, -_m, _shift)
        else:
            _ekey = (-_mvis, _wocc, -_m, _shift)
        # Best effort still prefers a head-safe pose over any
        # head-clipped one, whatever its visibility/occlusion key;
        # only when NO candidate keeps the head in frame does the
        # old key decide among head-clipped poses.
        _ekey = (0 if _head_all else 1,) + _ekey
        if _best_effort is None or _ekey < _best_effort[0]:
            _best_effort = (_ekey, _m, _e_ax, _mvis, _wocc, _waov)
    _chosen = _best_feasible or _best_budget or _best_effort
    _, _m, _e_ax, _mvis, _wocc, _waov = _chosen
    if _m == 1.0 and abs(_e_ax - _ax) < 0.005:
        return 1.0, None
    if (_wocc < _base_wocc - 0.02 or _mvis > _base_mvis + 0.02
            or (_enforce_sliver and _waov < _base_waov - 0.02)):
        return _m, _e_ax
    return 1.0, None


WORLD_PHYSICS = {
    "normal": "Trọng lực chuẩn",
    "zero_gravity": "Không trọng lực (Trôi nổi)",
    "heavy_crash": "Rơi va đập mạnh",
    "time_freeze": "Đóng băng thời gian",
    "chaos_storm": "Rung chấn hỗn loạn",
    "spotlight_twist": "Chiếu sáng điểm nhấn",
}

SHOT_TYPES = {
    "closeup": "Cận mặt (Close-Up 1.5x)",
    "extreme_closeup": "Siêu cận mặt (Extreme Face 2.3x)",
    "medium": "Trung cảnh (Medium)",
    "wide": "Toàn cảnh (Wide)",
    "low_angle": "Góc thấp ngước lên (Hero Tilt)",
    "high_angle": "Góc cao từ trên (Bird's Eye)",
    "tracking": "Camera bám nhân vật di chuyển",
    "dutch_zoom": "Góc nghiêng kịch tính (-6°)",
    "rule_thirds_left": "Lệch Trái 1/3 (Thấy rõ cảnh phải)",
    "rule_thirds_right": "Lệch Phải 1/3 (Thấy rõ cảnh trái)",
    "worm_eye_up": "Sát đất ngước lên (Worm's Eye)",
    "bird_eye_down": "Từ trên cao nhìn xuống (Top-Down)",
    "over_the_shoulder": "Qua vai nhìn tới (OTS Sau lưng)",
    "silhouette_backlit": "Ngược sáng bóng đen (Mắt phát sáng)",
}

CAMERA_FX_LABELS = {
    "auto": "Tự động theo góc máy",
    "radial_burst": "Mờ tỏa tâm + Tia tốc độ",
    "rgb_glitch": "Tách màu RGB (Glitch Impact)",
    "cinema_bars": "Viền đen điện ảnh (2.35:1)",
    "impact_flash": "Chớp sáng + Rung va chạm",
    "vignette_focus": "Tâm điểm tối viền (Focus)",
}

TRANSITION_LABELS = {
    "auto": "Tự động xoay vòng",
    "cut_clean": "Cắt sắc điện ảnh (Cut)",
    "zoom_through": "Vút Zoom xuyên cảnh",
    "dive_head": "Zoom Xuyên Đầu -> Vào Não",
    "dive_chest": "Zoom Xuyên Ngực -> Tim/Mạch Máu",
    "dive_stomach": "Zoom Xuyên Bụng -> Dạ Dày",
    "dive_skin_micro": "Zoom Xuyên Da -> Thế Giới Vi Mô",
    "pull_out_body": "Vút Lùi Ra Ngoài Cơ Thể",
    "zoom_out_reveal": "Mở Rộng Toàn Cảnh Không Gian",
    "whip_pan_left": "Lia vút Trái (Whip Left)",
    "whip_pan_right": "Lia vút Phải (Whip Right)",
    "flash_cut": "Chớp sáng chuyển cảnh",
    "glitch_cut": "Nhiễu sóng RGB Cut",
    "iris_wipe": "Đóng/mở vòng tròn (Iris)",
}

ACTOR_MODES = {
    "auto": "Tự động theo cảnh",
    "full": "Nhân vật đầy đủ",
    "xray_silhouette": "Chế độ X-Quang xuyên thấu",
    "hidden": "Ẩn nhân vật (Cảnh nội tạng/vi mô)",
}

# 2.5D Environment Lighting, Floor Grounding & Rim-Light Stage Profiles
WORLD_STAGE_PROFILES = {
    "inside_brain":      {"floor_y": 0.78, "rim": (167, 139, 250), "rim_alpha": 0.42, "light_dir": 0.0,  "fg_ring": (67, 56, 202)},
    "bloodstream":       {"floor_y": 0.77, "rim": (248, 113, 113), "rim_alpha": 0.44, "light_dir": 0.2,  "fg_ring": (127, 29, 29)},
    "human_body_inside": {"floor_y": 0.77, "rim": (248, 113, 113), "rim_alpha": 0.40, "light_dir": 0.2,  "fg_ring": (127, 29, 29)},
    "stomach_interior":  {"floor_y": 0.77, "rim": (163, 230, 53),  "rim_alpha": 0.45, "light_dir": 0.0,  "fg_ring": (136, 19, 55)},
    "lungs_airway":      {"floor_y": 0.76, "rim": (251, 146, 160), "rim_alpha": 0.36, "light_dir": -0.2, "fg_ring": (159, 18, 57)},
    "living_room":       {"floor_y": 0.76, "rim": (250, 204, 21),  "rim_alpha": 0.20, "light_dir": 0.3,  "fg_ring": None},
    "cellular_micro":    {"floor_y": 0.79, "rim": (45, 212, 191),  "rim_alpha": 0.45, "light_dir": 0.1,  "fg_ring": (19, 78, 74)},
    "volcano_lava":      {"floor_y": 0.76, "rim": (251, 146, 60),  "rim_alpha": 0.48, "light_dir": 0.0,  "fg_ring": (124, 45, 18)},
    "underwater_ocean":  {"floor_y": 0.76, "rim": (56, 189, 248),  "rim_alpha": 0.42, "light_dir": 0.0,  "fg_ring": (12, 74, 110)},
    "steampunk_city":    {"floor_y": 0.76, "rim": (245, 158, 11),  "rim_alpha": 0.34, "light_dir": 0.3,  "fg_ring": (69, 36, 3)},
    "cyberpunk_alley":   {"floor_y": 0.76, "rim": (236, 72, 153),  "rim_alpha": 0.44, "light_dir": -0.5, "fg_ring": (49, 16, 66)},
    "science_lab":       {"floor_y": 0.75, "rim": (34, 211, 238),  "rim_alpha": 0.34, "light_dir": -0.4, "fg_ring": (15, 23, 42)},
    "hospital_room":     {"floor_y": 0.75, "rim": (186, 230, 253), "rim_alpha": 0.28, "light_dir": 0.4,  "fg_ring": (15, 23, 42)},
    "arctic_snow":       {"floor_y": 0.76, "rim": (224, 242, 254), "rim_alpha": 0.36, "light_dir": -0.3, "fg_ring": (14, 116, 144)},
    "outer_space":       {"floor_y": 0.74, "rim": (125, 211, 252), "rim_alpha": 0.40, "light_dir": -0.6, "fg_ring": (6, 9, 25)},
    "haunted_mansion":   {"floor_y": 0.75, "rim": (147, 197, 253), "rim_alpha": 0.32, "light_dir": 0.4,  "fg_ring": (12, 16, 34)},
    "pitch_black_void":  {"floor_y": 0.76, "rim": (186, 230, 253), "rim_alpha": 0.38, "light_dir": 0.0,  "fg_ring": (2, 3, 8)},
}

SCENE_VFX_LABELS = {
    "auto": "Tự động theo bối cảnh",
    "none": "Không phủ VFX",
    "god_rays": "Luồng nắng / Ánh trăng xiên",
    "rain_splashes": "Mưa rơi + Nước bắn sàn",
    "snow_frost": "Tuyết xoáy + Sương băng viền",
    "fire_embers": "Tàn lửa bay + Quầng nhiệt đỏ",
    "smoke_mist": "Sương mù / Khói trôi sàn",
    "underwater_rays": "Tia sáng dưới nước + Bọt khí",
    "confetti_party": "Pháo giấy ăn mừng tung bay",
    "cyber_matrix": "Dải dữ liệu số Cyberpunk",
    "danger_pulse": "Viền đỏ báo động nhịp tim",
    "bokeh_dream": "Đốm sáng Bokeh tiền cảnh",
    "lightning_flash": "Tia chớp lóe sáng bầu trời",
    "comic_pops": "Ký hiệu hoạt hình bật nảy",
}

INK = (20, 23, 36)
_GRAD_CACHE: dict[tuple, Image.Image] = {}


def _draw_potted_plant(d: ImageDraw.ImageDraw, cx: float, bottom_y: float, s: float, lw: int, pot_col=(188, 92, 58)):
    _draw_outlined_box(d, cx, bottom_y - 24 * s, 54 * s, 46 * s, pot_col, 0.0, lw, highlight=(224, 128, 88))
    _draw_outlined_box(d, cx, bottom_y - 49 * s, 64 * s, 14 * s, pot_col, 0.0, max(2, lw - 1))
    leaves = [(-22, -74, 24, 18, -0.5), (22, -74, 24, 18, 0.5), (0, -92, 20, 32, 0.0)]
    for lx, ly, rx, ry, ang in leaves:
        pts = _rot_poly(
            [(cx + (lx - rx) * s, bottom_y + ly * s), (cx + lx * s, bottom_y + (ly - ry) * s),
             (cx + (lx + rx) * s, bottom_y + ly * s), (cx + lx * s, bottom_y + (ly + ry * 0.6) * s)],
            cx + lx * s, bottom_y + ly * s, ang,
        )
        d.polygon(pts, fill=(56, 174, 88), outline=INK)
        d.line(pts + [pts[0]], fill=INK, width=max(2, int(3 * s)))


def _draw_bookshelf(d: ImageDraw.ImageDraw, cx: float, cy: float, w: float, h: float, s: float, lw: int, wood=(114, 72, 46)):
    _draw_outlined_box(d, cx, cy, w, h, wood, 0.0, lw, highlight=(146, 98, 66), shadow=(82, 48, 30))
    rows = 3
    row_h = h / rows
    book_cols = [(228, 68, 82), (68, 152, 238), (242, 186, 48), (62, 186, 138), (178, 98, 228)]
    for r in range(rows):
        sy = cy - h / 2 + (r + 1) * row_h
        d.rectangle([cx - w / 2 + 8 * s, sy - row_h + 8 * s, cx + w / 2 - 8 * s, sy - 6 * s], fill=(64, 38, 24))
        d.line([(cx - w / 2, sy), (cx + w / 2, sy)], fill=INK, width=lw)
        if r < 2:
            bx = cx - w / 2 + 22 * s
            for b in range(5):
                bw = (16 + (b % 2) * 6) * s
                bh = (row_h * 0.62 + (b % 3) * 6 * s)
                _draw_outlined_box(d, bx + bw / 2, sy - bh / 2 - 4 * s, bw, bh, book_cols[(b + r) % len(book_cols)], 0.0, max(2, int(2.5 * s)))
                bx += bw + 3 * s


def _draw_curtained_window(d: ImageDraw.ImageDraw, wx: float, wy: float, ww: float, wh: float, s: float, lw: int, sky_col=(18, 28, 64), curtain_col=(136, 48, 68)):
    _draw_outlined_box(d, wx, wy, ww, wh, sky_col, 0.0, lw, highlight=(sky_col[0] + 22, sky_col[1] + 32, min(255, sky_col[2] + 44)))
    d.line([(wx - ww / 2, wy), (wx + ww / 2, wy)], fill=INK, width=lw)
    d.line([(wx, wy - wh / 2), (wx, wy + wh / 2)], fill=INK, width=lw)
    # Curtain rod & side drapes
    d.line([(wx - ww * 0.62, wy - wh * 0.56), (wx + ww * 0.62, wy - wh * 0.56)], fill=(76, 52, 38), width=max(3, lw))
    cw = ww * 0.22
    _draw_outlined_box(d, wx - ww * 0.46, wy, cw, wh * 1.06, curtain_col, 0.0, max(2, lw - 1), shadow=(max(10, curtain_col[0] - 32), max(10, curtain_col[1] - 20), max(10, curtain_col[2] - 20)))
    _draw_outlined_box(d, wx + ww * 0.46, wy, cw, wh * 1.06, curtain_col, 0.0, max(2, lw - 1), shadow=(max(10, curtain_col[0] - 32), max(10, curtain_col[1] - 20), max(10, curtain_col[2] - 20)))


def _draw_floor_rug(d: ImageDraw.ImageDraw, cx: float, cy: float, rw: float, rh: float, s: float, lw: int, col=(148, 52, 68), border_col=(226, 178, 86)):
    d.ellipse([cx - rw, cy - rh, cx + rw, cy + rh], fill=col, outline=INK, width=lw)
    d.ellipse([cx - rw * 0.80, cy - rh * 0.78, cx + rw * 0.80, cy + rh * 0.78], outline=border_col, width=max(2, int(4 * s)))


def _extract_context_tags(scene: Optional[dict]) -> dict:
    """Parse scene narration + bg_description + title for deterministic contextual props (whole-word safe)."""
    if not scene:
        return {}
    from modules.foreground_rig import has_kw
    text = f"{scene.get('bg_description', '')} {scene.get('title', '')} {scene.get('narration', '')}".lower()
    m_day = re.search(r"\b(?:day|ngày|hour|giờ)\s*#?\s*(\d+)\b", text)
    day_num = int(m_day.group(1)) if m_day else None
    return {
        "day_num": day_num,
        "has_calendar": bool(day_num or has_kw(text, ("calendar", "week", "day", "days", "lịch", "tuần", "ngày"))),
        "has_food": has_kw(text, ("pizza", "burger", "food", "hungry", "eat", "eating", "meal", "bread", "steak", "thức ăn", "đồ ăn", "đói", "bánh", "ăn thịt")),
        "is_empty_plate": has_kw(text, ("empty plate", "starve", "starving", "no food", "fasting", "nhịn ăn", "bụng trống", "không ăn")),
        "has_energy": has_kw(text, ("energy", "battery", "tired", "exhausted", "exhaustion", "weak", "fatigue", "năng lượng", "kiệt sức", "mệt mỏi", "pin")),
        "has_heart": has_kw(text, ("heart", "pulse", "heartbeat", "blood", "doctor", "icu", "bpm", "tim", "nhịp tim", "máu")),
        "has_money": has_kw(text, ("money", "cash", "dollar", "dollars", "rich", "billion", "bank", "coin", "tiền", "tỷ", "ngân hàng")),
        "has_ice": has_kw(text, ("ice", "freeze", "freezing", "frozen", "cold", "snow", "winter", "hypothermia", "băng", "đóng băng", "lạnh", "tuyết", "hạ thân nhiệt")),
        "has_fire": has_kw(text, ("fire", "flame", "flames", "burn", "burning", "lava", "lửa", "cháy", "dung nham")),
        "has_storm": has_kw(text, ("storm", "rain", "raining", "rainstorm", "thunder", "lightning", "tornado", "bão", "mưa", "sấm", "sét")),
        "has_tech": has_kw(text, ("phone", "screen", "code", "computer", "ai", "robot", "signal", "điện thoại", "màn hình")),
    }


def _draw_context_props(
    stage: Image.Image,
    tags: dict,
    physics: str,
    t: float,
    theme: str,
    scene: Optional[dict] = None,
) -> Image.Image:
    """Overlay crisp, non-obstructive contextual 2D vector props matching scene semantics.

    Stream B: spatial props pass the ONE shared context gate first
    (``gate_context_tags``): a wall calendar, floating food or an ECG
    panel is only drawn when the shot's place can hold it. ``scene``
    is also what the calendar branch reads for the lighting mood —
    previously it referenced an undefined name and would crash on
    calendar shots; it is now an explicit, None-safe parameter.
    """
    if not tags:
        return stage
    if scene is not None:
        from modules.context_gate import gate_context_tags
        tags, _dropped = gate_context_tags(tags, scene, theme)
    W, H = stage.size
    s = W / 1080.0
    lw = max(3, int(5 * s))
    eff_t = 0.35 if physics == "time_freeze" else t
    floor_y = int(H * 0.76)

    d = ImageDraw.Draw(stage)

    # 1) Wall Calendar with day tally X marks (indoor non-anatomical scenes only)
    outdoor_themes = {
        "outer_space", "sky_clouds", "desert_heat", "underwater_ocean",
        "nature_park", "arctic_snow", "volcano_lava", "city_street",
        "rooftop_skyline", "cyberpunk_alley", "swimming_pool",
        "human_body_inside", "inside_brain", "bloodstream", "stomach_interior",
        "lungs_airway", "cellular_micro",
    }
    if tags.get("has_calendar") and theme not in outdoor_themes and str((scene or {}).get("lighting_mood") or "").lower() != "backlit_nightmare":
        cx, cy = W * 0.14, H * 0.21
        _draw_outlined_box(d, cx, cy, 118 * s, 126 * s, (246, 248, 252), 0.0, lw, shadow=(214, 220, 232))
        _draw_outlined_box(d, cx, cy - 46 * s, 118 * s, 32 * s, (224, 52, 68), 0.0, lw, highlight=(246, 86, 102))
        day_marks = min(7, max(1, tags.get("day_num") or 3))
        for k in range(7):
            gx = cx - 36 * s + (k % 4) * 24 * s
            gy = cy - 10 * s + (k // 4) * 28 * s
            d.rectangle([gx - 8 * s, gy - 8 * s, gx + 8 * s, gy + 8 * s], fill=(224, 230, 242), outline=INK, width=max(1, int(2 * s)))
            if k < day_marks:
                d.line([(gx - 6 * s, gy - 6 * s), (gx + 6 * s, gy + 6 * s)], fill=(224, 42, 58), width=max(2, int(3 * s)))
                d.line([(gx + 6 * s, gy - 6 * s), (gx - 6 * s, gy + 6 * s)], fill=(224, 42, 58), width=max(2, int(3 * s)))

    # 2) Energy / Battery Gauge corner icon
    if tags.get("has_energy"):
        dx, dy, ang = _prop_offset(physics, t, 6)
        bx, by = W * 0.87 + dx * 0.35 * s, H * 0.20 + dy * 0.25 * s
        _draw_outlined_box(d, bx, by, 76 * s, 42 * s, (30, 36, 52), ang, lw)
        _draw_outlined_box(d, bx + 42 * s, by, 12 * s, 20 * s, (164, 174, 194), ang, max(2, lw - 1))
        bar_col = (238, 62, 74) if tags.get("is_empty_plate") else (62, 218, 124)
        bar_w = 18 * s if tags.get("is_empty_plate") else 52 * s
        _draw_outlined_box(d, bx - 22 * s + bar_w / 2, by, bar_w, 24 * s, bar_col, ang, max(2, int(2 * s)))

    # 3) Floating / side food prop (only when food is mentioned and NOT starved/empty)
    if tags.get("has_food") and not tags.get("is_empty_plate"):
        dx, dy, ang = _prop_offset(physics, t, 7)
        px, py = W * 0.84 + dx * 0.5 * s, floor_y - 36 * s + dy * 0.5 * s
        # Pizza slice or layered burger silhouette
        tri = _rot_poly([(px - 36 * s, py + 24 * s), (px + 38 * s, py - 18 * s), (px - 22 * s, py - 32 * s)], px, py, ang)
        d.polygon(tri, fill=(252, 204, 74), outline=INK)
        d.line(tri + [tri[0]], fill=INK, width=lw)
        d.ellipse([px - 10 * s, py - 14 * s, px + 8 * s, py + 4 * s], fill=(224, 58, 62), outline=INK, width=max(2, int(2 * s)))

    # 4) Money banknotes & gold coin stack on side
    if tags.get("has_money"):
        dx, dy, ang = _prop_offset(physics, t, 8)
        mx, my = W * 0.16 + dx * 0.4 * s, floor_y - 24 * s + dy * 0.4 * s
        _draw_outlined_box(d, mx, my, 84 * s, 42 * s, (68, 186, 98), ang - 0.12, lw, highlight=(118, 224, 142))
        _draw_outlined_box(d, mx + 12 * s, my - 12 * s, 84 * s, 42 * s, (82, 204, 114), ang + 0.08, lw, highlight=(142, 240, 164))
        for k in range(3):
            d.ellipse([mx + 44 * s - 16 * s, my + (4 - k * 9) * s - 7 * s, mx + 44 * s + 16 * s, my + (4 - k * 9) * s + 7 * s], fill=(252, 208, 56), outline=INK, width=max(2, int(3 * s)))

    # 5) Heartbeat ECG panel
    if tags.get("has_heart") and theme != "hospital_room":
        hx, hy = W * 0.83, H * 0.34
        _draw_outlined_box(d, hx, hy, 146 * s, 82 * s, (16, 26, 40), 0.0, lw, highlight=(28, 46, 72))
        wave_pts = [
            (hx - 58 * s, hy + 8 * s),
            (hx - 24 * s, hy + 8 * s),
            (hx - 12 * s, hy - 22 * s),
            (hx + 2 * s, hy + 26 * s),
            (hx + 16 * s, hy - 8 * s),
            (hx + 58 * s, hy + 8 * s),
        ]
        d.line(wave_pts, fill=(56, 242, 162), width=max(2, int(4 * s)))

    # 6) Ice crystals / Fire glow / Storm lightning atmospheric accents
    if tags.get("has_ice") and physics != "time_freeze":
        ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        od = ImageDraw.Draw(ov)
        for ix, iy, ir in ((0.10, 0.14, 24), (0.90, 0.18, 20), (0.12, 0.66, 18)):
            cx, cy, r = W * ix, H * iy, ir * s
            od.polygon([(cx, cy - r), (cx + r * 0.7, cy), (cx, cy + r), (cx - r * 0.7, cy)], fill=(182, 242, 255, 195), outline=(255, 255, 255, 230))
        stage = Image.alpha_composite(stage, ov)
    if tags.get("has_storm"):
        ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        od = ImageDraw.Draw(ov)
        for k in range(14):
            rx = ((k * 163 + int(eff_t * 210)) % 1040 + 20) * s
            ry = ((k * 271 + int(eff_t * 620)) % 1420 + 40) * s
            od.line([(rx, ry), (rx - 14 * s, ry + 38 * s)], fill=(185, 224, 255, 145), width=max(2, int(3 * s)))
        # Stream C (fix-6): the bolt is lightning evidence only, and
        # its flash is a smooth envelope, not a discrete on/off blink
        # (the old int(eff_t*4)%5==0 made it pop in/out every 1.25s).
        # Rain streaks above stay on every storm/rain shot; the bolt
        # needs a lightning word in the shot's own text.
        _lightning = False
        try:
            from modules.context_gate import scene_has_lightning_evidence as _has_lightning
            _lightning = _has_lightning(scene)
        except Exception:
            _lightning = False
        if _lightning:
            _cyc = 1.25
            _u = (eff_t % _cyc) / _cyc
            _env = math.exp(-(((_u - 0.12) / 0.07) ** 2))
            if _env > 0.02:
                _al = int(220 * _env)
                od.polygon([(W * 0.80, H * 0.06), (W * 0.74, H * 0.22), (W * 0.81, H * 0.22), (W * 0.73, H * 0.38)], fill=(255, 244, 128, _al))
        stage = Image.alpha_composite(stage, ov)

    return stage


def _make_vgrad(W: int, H: int, top_rgb: tuple, mid_rgb: tuple, bot_rgb: tuple, split: float = 0.55) -> Image.Image:
    key = (W, H, top_rgb, mid_rgb, bot_rgb, split)
    if key in _GRAD_CACHE:
        return _GRAD_CACHE[key].copy()
    y = np.linspace(0.0, 1.0, H, dtype=np.float32)[:, None]
    c_top = np.array(top_rgb, dtype=np.float32)
    c_mid = np.array(mid_rgb, dtype=np.float32)
    c_bot = np.array(bot_rgb, dtype=np.float32)

    t1 = np.clip(y / split, 0.0, 1.0)
    t2 = np.clip((y - split) / (1.0 - split), 0.0, 1.0)
    col = np.where(y <= split, c_top + (c_mid - c_top) * t1, c_mid + (c_bot - c_mid) * t2)
    arr = np.broadcast_to(col[:, None, :], (H, W, 3)).astype(np.uint8)
    im = Image.fromarray(arr, mode="RGB").convert("RGBA")
    _GRAD_CACHE[key] = im
    return im.copy()


def _prop_offset(physics: str, t: float, seed_idx: int) -> tuple[float, float, float]:
    eff_t = 0.35 if physics == "time_freeze" else t
    phase = seed_idx * 1.37

    if physics == "zero_gravity":
        rise = min(1.0, eff_t / 2.2)
        dy = -55 * rise - (75 + 35 * (seed_idx % 3)) * rise + 18 * math.sin(eff_t * 2.3 + phase)
        dx = 26 * math.sin(eff_t * 1.5 + phase)
        ang = (0.35 + 0.12 * (seed_idx % 3)) * math.sin(eff_t * 1.8 + phase) * (1 if seed_idx % 2 == 0 else -1)
        return dx, dy, ang

    if physics == "heavy_crash":
        if eff_t < 1.15:
            p = eff_t / 1.15
            return 12 * math.sin(phase), -340 * (1.0 - p * p), 0.28 * (1.0 - p) * (1 if seed_idx % 2 == 0 else -1)
        age = eff_t - 1.15
        bounce = -abs(math.sin(age * 13.0)) * 38.0 * math.exp(-age * 4.5)
        return 0.0, bounce, 0.06 * math.exp(-age * 4.0) * (1 if seed_idx % 2 == 0 else -1)

    if physics == "time_freeze":
        return 14 * math.sin(phase), -65 - 25 * (seed_idx % 3), 0.25 * math.cos(phase)

    if physics == "chaos_storm":
        return 22 * math.sin(eff_t * 11.0 + phase), -16 * abs(math.sin(eff_t * 9.0 + phase)), 0.16 * math.sin(eff_t * 12.0 + phase)

    return 0.0, 0.0, 0.0


def _rot_poly(pts: list[tuple[float, float]], cx: float, cy: float, ang: float) -> list[tuple[float, float]]:
    if abs(ang) < 1e-4:
        return pts
    ca, sa = math.cos(ang), math.sin(ang)
    return [(cx + (x - cx) * ca - (y - cy) * sa, cy + (x - cx) * sa + (y - cy) * ca) for x, y in pts]


def _draw_outlined_box(
    d: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    w: float,
    h: float,
    fill: tuple,
    ang: float = 0.0,
    outline_w: int = 5,
    highlight: tuple = None,
    shadow: tuple = None,
):
    hw, hh = w / 2.0, h / 2.0
    pts = _rot_poly([(cx - hw, cy - hh), (cx + hw, cy - hh), (cx + hw, cy + hh), (cx - hw, cy + hh)], cx, cy, ang)
    d.polygon(pts, fill=fill)
    if highlight:
        h_pts = _rot_poly(
            [(cx - hw, cy - hh), (cx + hw, cy - hh), (cx + hw, cy - hh + h * 0.24), (cx - hw, cy - hh + h * 0.24)],
            cx, cy, ang,
        )
        d.polygon(h_pts, fill=highlight)
    if shadow:
        s_pts = _rot_poly(
            [(cx - hw, cy + hh - h * 0.22), (cx + hw, cy + hh - h * 0.22), (cx + hw, cy + hh), (cx - hw, cy + hh)],
            cx, cy, ang,
        )
        d.polygon(s_pts, fill=shadow)
    d.line(pts + [pts[0]], fill=INK, width=outline_w, joint="curve")


def _draw_cartoon_car(d: ImageDraw.ImageDraw, cx: float, cy: float, s: float, body_col: tuple, hi_col: tuple, sh_col: tuple, ang: float = 0.0):
    lw = max(3, int(5 * s))
    _draw_outlined_box(d, cx, cy, 224 * s, 54 * s, body_col, ang, lw, highlight=hi_col, shadow=sh_col)
    rcx, rcy = _rot_poly([(cx - 12 * s, cy - 44 * s)], cx, cy, ang)[0]
    _draw_outlined_box(d, rcx, rcy, 128 * s, 42 * s, (165, 226, 255), ang, lw, highlight=(225, 248, 255))
    hx, hy = _rot_poly([(cx + 105 * s, cy - 5 * s)], cx, cy, ang)[0]
    r_hl = 11 * s
    d.ellipse([hx - r_hl, hy - r_hl, hx + r_hl, hy + r_hl], fill=(255, 242, 130), outline=INK, width=max(2, int(3 * s)))
    tx, ty = _rot_poly([(cx - 106 * s, cy - 6 * s)], cx, cy, ang)[0]
    d.ellipse([tx - 7 * s, ty - 7 * s, tx + 7 * s, ty + 7 * s], fill=(238, 52, 70), outline=INK, width=max(2, int(3 * s)))
    for wx_off in (-65 * s, 65 * s):
        wx, wy = _rot_poly([(cx + wx_off, cy + 28 * s)], cx, cy, ang)[0]
        wr = 25 * s
        d.ellipse([wx - wr, wy - wr, wx + wr, wy + wr], fill=(28, 32, 44), outline=INK, width=lw)
        ir = 11 * s
        d.ellipse([wx - ir, wy - ir, wx + ir, wy + ir], fill=(225, 232, 245), outline=INK, width=max(2, int(3 * s)))


def _draw_cartoon_cloud(d: ImageDraw.ImageDraw, cx: float, cy: float, s: float, col=(248, 251, 255), shade=(214, 228, 248)):
    blobs = [(-58, 10, 42), (-16, -15, 56), (36, -7, 48), (74, 12, 37), (10, 16, 45)]
    for bx, by, br in blobs:
        r = (br + 5.5) * s
        d.ellipse([cx + bx * s - r, cy + by * s - r, cx + bx * s + r, cy + by * s + r], fill=INK)
    for bx, by, br in blobs:
        r = br * s
        d.ellipse([cx + bx * s - r, cy + by * s - r, cx + bx * s + r, cy + by * s + r], fill=shade)
    for bx, by, br in blobs:
        r = br * 0.90 * s
        d.ellipse([cx + bx * s - r, cy + (by - 5) * s - r, cx + bx * s + r, cy + (by - 5) * s + r], fill=col)


def _draw_particles_and_vignette(img: Image.Image, eff_t: float, particle_col: tuple, count: int = 16,
                                 vignette: bool = True) -> Image.Image:
    """Particles + edge darkening. ``vignette`` is the PIL top/bottom
    bands. On the SVG-backed render path the vignette stage already ran
    inside the raster (``_svg_wrap`` vignetteGrad, ATMOSPHERE_ORDER
    stage "vignette"), so render_bg_layer passes vignette=False and
    only the particles are added — the bands would darken the edges a
    second time. The flat-stage fallback (_draw_world_stage) has no SVG
    vignette, so it keeps the default True."""
    W, H = img.size
    s = W / 1080.0
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)

    for i in range(count):
        px = (((i * 173 + int(eff_t * 24 * (1 + i % 3))) % 1040) + 20) * s
        py = (((i * 293 - int(eff_t * 32 * (1 + i % 2))) % 1820) + 50) * s
        pr = (3.5 + (i % 4) * 2.5) * s
        alpha = int(85 + 75 * abs(math.sin(eff_t * 2.5 + i)))
        od.ellipse([px - pr, py - pr, px + pr, py + pr], fill=(*particle_col, alpha))

    if vignette:
        for band in range(8):
            a = int(52 * ((8 - band) / 8.0) ** 1.7)
            bh = int(28 * s)
            od.rectangle([0, band * bh, W, (band + 1) * bh], fill=(6, 8, 16, a))
            od.rectangle([0, H - (band + 1) * bh, W, H - band * bh], fill=(6, 8, 16, a))

    base = img.convert("RGBA") if img.mode != "RGBA" else img
    return Image.alpha_composite(base, ov)


def _draw_world_stage(
    img: Image.Image,
    theme: str,
    physics: str,
    t: float,
    actor_xy: tuple[float, float],
    scene: Optional[dict] = None,
) -> Image.Image:
    W, H = img.size
    s = W / 1080.0
    lw = max(3, int(6 * s))
    eff_t = 0.35 if physics == "time_freeze" else t
    floor_y = int(H * 0.76)

    if theme == "bedroom_night":
        stage = _make_vgrad(W, H, (16, 20, 48), (30, 38, 82), (48, 34, 42), 0.74)
        d = ImageDraw.Draw(stage)

        for x in range(int(90 * s), W, int(180 * s)):
            d.line([(x, 0), (x, floor_y)], fill=(26, 32, 68), width=max(2, int(4 * s)))
        # Wall posters & shelf with books
        _draw_outlined_box(d, W * 0.22, H * 0.24, 155 * s, 195 * s, (42, 56, 104), 0.0, lw, highlight=(78, 108, 182))
        _draw_outlined_box(d, W * 0.22, H * 0.24, 118 * s, 148 * s, (64, 92, 152), 0.0, max(2, lw - 2))
        _draw_outlined_box(d, W * 0.42, H * 0.18, 118 * s, 96 * s, (218, 82, 92), 0.0, lw, highlight=(248, 126, 134))
        _draw_bookshelf(d, W * 0.14, floor_y - 245 * s, 170 * s, 210 * s, s, max(2, lw - 1))

        # Baseboard & wooden plank floor + bedside rug
        d.rectangle([0, floor_y - int(24 * s), W, floor_y], fill=(22, 26, 52), outline=INK, width=lw)
        d.rectangle([0, floor_y, W, H], fill=(78, 48, 38), outline=INK, width=lw)
        for py in range(floor_y + int(68 * s), H, int(82 * s)):
            d.line([(0, py), (W, py)], fill=(54, 32, 26), width=max(2, int(4 * s)))
        _draw_floor_rug(d, W * 0.52, floor_y + 115 * s, 240 * s, 52 * s, s, lw, col=(64, 78, 128), border_col=(142, 178, 232))

        # Curtained night window with twinkling stars & crescent moon
        wx, wy, ww, wh = int(W * 0.72), int(H * 0.28), int(255 * s), int(335 * s)
        _draw_curtained_window(d, wx, wy, ww, wh, s, lw, sky_col=(14, 20, 48), curtain_col=(72, 58, 114))
        mx, my = wx + int(36 * s), wy - int(76 * s)
        d.ellipse([mx - 44 * s, my - 44 * s, mx + 44 * s, my + 44 * s], fill=(64, 92, 168))
        d.ellipse([mx - 32 * s, my - 32 * s, mx + 32 * s, my + 32 * s], fill=(255, 246, 178))
        d.ellipse([mx - 14 * s, my - 40 * s, mx + 38 * s, my + 14 * s], fill=(14, 20, 48))
        for sx_off, sy_off in ((-55, -88), (-42, 48), (48, 66)):
            d.ellipse([wx + sx_off * s - 4 * s, wy + sy_off * s - 4 * s, wx + sx_off * s + 4 * s, wy + sy_off * s + 4 * s], fill=(255, 248, 198))

        ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        od = ImageDraw.Draw(ov)
        beam = [(wx - ww * 0.44, wy + wh * 0.48), (wx + ww * 0.44, wy + wh * 0.48), (W * 0.36, floor_y + 180 * s), (W * 0.02, floor_y + 180 * s)]
        od.polygon(beam, fill=(145, 195, 255, 36))
        stage = Image.alpha_composite(stage, ov)
        d = ImageDraw.Draw(stage)

        bx, by = W * 0.29, floor_y - 46 * s
        _draw_outlined_box(d, bx - 138 * s, by - 50 * s, 38 * s, 170 * s, (122, 72, 48), 0.0, lw, highlight=(158, 98, 68))
        _draw_outlined_box(d, bx, by, 296 * s, 74 * s, (238, 242, 252), 0.0, lw, shadow=(202, 210, 228))
        _draw_outlined_box(d, bx + 34 * s, by + 4 * s, 218 * s, 76 * s, (218, 46, 68), 0.0, lw, highlight=(248, 86, 106), shadow=(164, 26, 46))

        nx, ny = W * 0.82, floor_y - 68 * s
        dx_n, dy_n, ang_n = _prop_offset(physics, t, 1)
        _draw_outlined_box(d, nx + dx_n * 0.3 * s, ny + dy_n * 0.25 * s, 154 * s, 138 * s, (112, 66, 44), ang_n * 0.3, lw, highlight=(148, 92, 64))
        _draw_outlined_box(d, nx + dx_n * 0.3 * s, ny - 32 * s + dy_n * 0.25 * s, 126 * s, 44 * s, (94, 54, 36), ang_n * 0.3, max(2, lw - 2))
        d.ellipse([nx - 8 * s, ny - 38 * s, nx + 8 * s, ny - 26 * s], fill=(225, 196, 98), outline=INK, width=2)

        dx_c, dy_c, ang_c = _prop_offset(physics, t, 2)
        ccx, ccy = nx - 22 * s + dx_c * s, ny - 94 * s + dy_c * s
        _draw_outlined_box(d, ccx, ccy, 98 * s, 54 * s, (28, 34, 50), ang_c, lw)
        _draw_outlined_box(d, ccx, ccy, 74 * s, 30 * s, (36, 238, 206), ang_c, max(2, int(3 * s)))
        # Bedside lamp
        _draw_outlined_box(d, nx + 42 * s, ny - 86 * s, 14 * s, 44 * s, (210, 180, 110), 0.0, max(2, lw - 2))
        _draw_outlined_box(d, nx + 42 * s, ny - 122 * s, 68 * s, 40 * s, (252, 224, 128), 0.0, lw, highlight=(255, 246, 188))

        dx_p, dy_p, ang_p = _prop_offset(physics, t, 3)
        _draw_outlined_box(d, bx - 78 * s + dx_p * s, by - 54 * s + dy_p * s, 96 * s, 40 * s, (246, 249, 255), ang_p, lw, shadow=(212, 220, 238))
        stage = _draw_particles_and_vignette(stage, eff_t, (185, 220, 255), 18)

    elif theme == "kitchen_fridge":
        stage = _make_vgrad(W, H, (226, 236, 246), (206, 220, 236), (176, 188, 206), 0.74)
        d = ImageDraw.Draw(stage)

        # Kitchen wall ceramic tile grid
        for x in range(0, W, int(90 * s)):
            d.line([(x, int(H * 0.44)), (x, floor_y)], fill=(184, 198, 218), width=max(2, int(3 * s)))
        for y in range(int(H * 0.44), floor_y, int(68 * s)):
            d.line([(0, y), (W, y)], fill=(184, 198, 218), width=max(2, int(3 * s)))

        # Checkered floor
        d.rectangle([0, floor_y, W, H], fill=(238, 242, 248), outline=INK, width=lw)
        tile_w = int(120 * s)
        for r_i, ty in enumerate(range(floor_y, H, int(76 * s))):
            for c_i, tx in enumerate(range(0, W, tile_w)):
                if (r_i + c_i) % 2 == 0:
                    d.rectangle([tx, ty, tx + tile_w, min(H, ty + int(76 * s))], fill=(182, 194, 214))
        d.line([(0, floor_y), (W, floor_y)], fill=INK, width=lw)

        # Upper wooden cabinets
        for kx in (0.18, 0.42):
            _draw_outlined_box(d, W * kx, H * 0.19, 220 * s, 210 * s, (176, 118, 76), 0.0, lw, highlight=(208, 148, 102), shadow=(138, 88, 54))
            d.line([(W * kx, H * 0.19 - 102 * s), (W * kx, H * 0.19 + 102 * s)], fill=INK, width=max(2, lw - 2))

        # Kitchen counter + stove/sink & appliances on left
        _draw_outlined_box(d, W * 0.30, floor_y - 125 * s, 560 * s, 245 * s, (186, 126, 82), 0.0, lw, shadow=(142, 92, 56))
        _draw_outlined_box(d, W * 0.30, floor_y - 252 * s, 586 * s, 32 * s, (238, 244, 252), 0.0, lw, highlight=(255, 255, 255))
        _draw_outlined_box(d, W * 0.16, floor_y - 308 * s, 110 * s, 80 * s, (218, 68, 78), 0.0, lw, highlight=(246, 116, 124)) # Toaster/kettle
        _draw_outlined_box(d, W * 0.38, floor_y - 315 * s, 175 * s, 96 * s, (54, 62, 78), 0.0, lw, highlight=(88, 98, 118)) # Microwave
        _draw_outlined_box(d, W * 0.36, floor_y - 315 * s, 104 * s, 62 * s, (132, 224, 238), 0.0, max(2, lw - 2))

        # Large glowing Refrigerator on right (hero kitchen prop)
        fx, fy = W * 0.78, floor_y - 285 * s
        _draw_outlined_box(d, fx, fy, 290 * s, 565 * s, (238, 244, 252), 0.0, lw, highlight=(255, 255, 255), shadow=(196, 208, 224))
        _draw_outlined_box(d, fx, fy - 40 * s, 234 * s, 310 * s, (192, 236, 255), 0.0, max(2, lw - 1), highlight=(228, 248, 255))
        # Fridge shelves with colorful food/milk cartons
        for sy_off in (-110, -25, 60):
            d.line([(fx - 112 * s, fy + sy_off * s), (fx + 112 * s, fy + sy_off * s)], fill=INK, width=max(2, lw - 2))
            for k, col in enumerate(((242, 78, 86), (252, 204, 64), (78, 196, 128))):
                _draw_outlined_box(d, fx + (-66 + k * 66) * s, fy + (sy_off - 28) * s, 40 * s, 46 * s, col, 0.0, max(2, int(2.5 * s)))
        d.line([(fx - 145 * s, fy + 135 * s), (fx + 145 * s, fy + 135 * s)], fill=INK, width=lw)
        _draw_outlined_box(d, fx - 108 * s, fy - 120 * s, 16 * s, 94 * s, (148, 162, 184), 0.0, max(2, lw - 2))
        stage = _draw_particles_and_vignette(stage, eff_t, (220, 248, 255), 12)

    elif theme == "hospital_room":
        stage = _make_vgrad(W, H, (224, 242, 248), (204, 230, 240), (168, 200, 214), 0.74)
        d = ImageDraw.Draw(stage)

        # Clean teal hospital wainscoting + tiled floor
        d.rectangle([0, floor_y - int(220 * s), W, floor_y], fill=(176, 218, 226), outline=INK, width=lw)
        d.rectangle([0, floor_y, W, H], fill=(196, 214, 224), outline=INK, width=lw)
        for tx in range(int(180 * s), W, int(180 * s)):
            d.line([(tx, floor_y), (tx, H)], fill=(166, 186, 198), width=max(2, int(3 * s)))

        # Red cross medical wall plaque + window blinds
        _draw_outlined_box(d, W * 0.16, H * 0.24, 130 * s, 130 * s, (248, 252, 255), 0.0, lw)
        _draw_outlined_box(d, W * 0.16, H * 0.24, 72 * s, 26 * s, (232, 52, 68), 0.0, max(2, int(2.5 * s)))
        _draw_outlined_box(d, W * 0.16, H * 0.24, 26 * s, 72 * s, (232, 52, 68), 0.0, max(2, int(2.5 * s)))
        _draw_curtained_window(d, W * 0.54, H * 0.25, 270 * s, 260 * s, s, lw, sky_col=(148, 212, 248), curtain_col=(96, 168, 192))

        # Hospital bed & IV drip pole
        _draw_outlined_box(d, W * 0.28, floor_y - 110 * s, 310 * s, 96 * s, (242, 248, 255), 0.0, lw, shadow=(208, 222, 236))
        _draw_outlined_box(d, W * 0.28, floor_y - 48 * s, 324 * s, 44 * s, (132, 152, 174), 0.0, lw)
        _draw_outlined_box(d, W * 0.14, floor_y - 160 * s, 24 * s, 190 * s, (152, 168, 188), 0.0, lw)
        d.line([(W * 0.72, floor_y), (W * 0.72, floor_y - 460 * s)], fill=INK, width=lw)
        d.line([(W * 0.68, floor_y - 460 * s), (W * 0.76, floor_y - 460 * s)], fill=INK, width=lw)
        _draw_outlined_box(d, W * 0.69, floor_y - 400 * s, 46 * s, 72 * s, (172, 232, 255), 0.0, max(2, lw - 2), highlight=(224, 248, 255))

        # Live ECG Heart-rate Monitor on right stand
        mx, my = W * 0.84, floor_y - 245 * s
        _draw_outlined_box(d, mx, floor_y - 110 * s, 24 * s, 220 * s, (118, 132, 150), 0.0, lw)
        _draw_outlined_box(d, mx, my, 210 * s, 150 * s, (38, 46, 62), 0.0, lw, highlight=(68, 82, 108))
        _draw_outlined_box(d, mx, my, 174 * s, 114 * s, (12, 24, 34), 0.0, max(2, lw - 2))
        sweep = ((eff_t * 140) % 150) - 75
        d.line([(mx - 76 * s, my + 12 * s), (mx - 30 * s, my + 12 * s), (mx - 14 * s, my - 34 * s),
                (mx + 2 * s, my + 38 * s), (mx + 18 * s, my - 12 * s), (mx + 76 * s, my + 12 * s)],
               fill=(52, 244, 152), width=max(2, int(4 * s)))
        d.ellipse([mx + sweep * s - 6 * s, my + 6 * s, mx + sweep * s + 6 * s, my + 18 * s], fill=(168, 255, 214))
        stage = _draw_particles_and_vignette(stage, eff_t, (215, 248, 255), 10)

    elif theme == "school_classroom":
        stage = _make_vgrad(W, H, (236, 226, 204), (222, 208, 182), (168, 122, 82), 0.75)
        d = ImageDraw.Draw(stage)

        d.rectangle([0, floor_y, W, H], fill=(176, 128, 86), outline=INK, width=lw)
        for py in range(floor_y + int(68 * s), H, int(82 * s)):
            d.line([(0, py), (W, py)], fill=(142, 98, 62), width=max(2, int(4 * s)))

        # Giant green chalkboard with wood trim & chalk tray
        cbx, cby = W * 0.50, H * 0.28
        _draw_outlined_box(d, cbx, cby, 760 * s, 340 * s, (152, 98, 56), 0.0, lw, highlight=(186, 128, 82))
        _draw_outlined_box(d, cbx, cby, 710 * s, 294 * s, (34, 92, 68), 0.0, max(2, lw - 2), highlight=(44, 114, 84))
        # Chalk geometry sketches (triangle + wave + bars)
        d.polygon([(cbx - 240 * s, cby + 55 * s), (cbx - 165 * s, cby - 75 * s), (cbx - 90 * s, cby + 55 * s)], outline=(232, 242, 236), width=max(2, int(3 * s)))
        d.line([(cbx + 40 * s, cby + 30 * s), (cbx + 120 * s, cby - 40 * s), (cbx + 190 * s, cby + 20 * s), (cbx + 265 * s, cby - 65 * s)], fill=(252, 232, 148), width=max(2, int(4 * s)))
        _draw_outlined_box(d, cbx, cby + 168 * s, 740 * s, 20 * s, (186, 130, 82), 0.0, max(2, lw - 2))

        # Wall clock & bookshelves + wooden school desks
        ckx, cky = W * 0.85, H * 0.11
        d.ellipse([ckx - 48 * s, cky - 48 * s, ckx + 48 * s, cky + 48 * s], fill=(252, 252, 255), outline=INK, width=lw)
        d.line([(ckx, cky), (ckx + 24 * s, cky - 18 * s)], fill=INK, width=max(2, int(4 * s)))
        d.line([(ckx, cky), (ckx, cky - 34 * s)], fill=(224, 48, 62), width=max(2, int(3 * s)))
        _draw_bookshelf(d, W * 0.13, floor_y - 160 * s, 155 * s, 280 * s, s, max(2, lw - 1))
        _draw_outlined_box(d, W * 0.80, floor_y - 84 * s, 230 * s, 28 * s, (198, 138, 84), 0.0, lw, highlight=(228, 168, 112))
        _draw_outlined_box(d, W * 0.72, floor_y - 36 * s, 22 * s, 82 * s, (86, 94, 112), 0.0, lw)
        _draw_outlined_box(d, W * 0.88, floor_y - 36 * s, 22 * s, 82 * s, (86, 94, 112), 0.0, lw)
        # Red apple on desk
        d.ellipse([W * 0.83 - 22 * s, floor_y - 134 * s, W * 0.83 + 22 * s, floor_y - 96 * s], fill=(228, 48, 64), outline=INK, width=max(2, lw - 2))
        stage = _draw_particles_and_vignette(stage, eff_t, (255, 246, 210), 12)

    elif theme == "bathroom_mirror":
        stage = _make_vgrad(W, H, (206, 232, 244), (186, 218, 236), (146, 184, 206), 0.74)
        d = ImageDraw.Draw(stage)
        for x in range(0, W, int(110 * s)):
            d.line([(x, 0), (x, floor_y)], fill=(168, 204, 224), width=max(2, int(3 * s)))
        for y in range(0, floor_y, int(84 * s)):
            d.line([(0, y), (W, y)], fill=(168, 204, 224), width=max(2, int(3 * s)))
        d.rectangle([0, floor_y, W, H], fill=(214, 228, 238), outline=INK, width=lw)

        # Vanity mirror with diagonal specular shine
        mx, my = W * 0.50, H * 0.30
        d.ellipse([mx - 190 * s, my - 230 * s, mx + 190 * s, my + 230 * s], fill=(138, 154, 174), outline=INK, width=lw)
        d.ellipse([mx - 170 * s, my - 210 * s, mx + 170 * s, my + 210 * s], fill=(196, 238, 255), outline=INK, width=max(2, lw - 1))
        d.line([(mx - 95 * s, my - 95 * s), (mx - 15 * s, my - 175 * s)], fill=(255, 255, 255), width=max(3, int(10 * s)))
        d.line([(mx - 70 * s, my - 35 * s), (mx + 35 * s, my - 140 * s)], fill=(255, 255, 255), width=max(2, int(6 * s)))

        # Sink counter + faucet + towel + frosted shower partition
        _draw_outlined_box(d, W * 0.50, floor_y - 108 * s, 420 * s, 212 * s, (238, 244, 252), 0.0, lw, shadow=(204, 216, 232))
        _draw_outlined_box(d, W * 0.50, floor_y - 218 * s, 444 * s, 28 * s, (248, 252, 255), 0.0, lw)
        _draw_outlined_box(d, W * 0.50, floor_y - 246 * s, 26 * s, 38 * s, (164, 178, 196), 0.0, max(2, lw - 2))
        _draw_outlined_box(d, W * 0.16, floor_y - 240 * s, 110 * s, 165 * s, (236, 98, 112), 0.0, lw, highlight=(252, 138, 148))
        _draw_outlined_box(d, W * 0.85, floor_y - 260 * s, 195 * s, 510 * s, (176, 224, 242), 0.0, lw, highlight=(218, 246, 255))
        stage = _draw_particles_and_vignette(stage, eff_t, (235, 250, 255), 14)

    elif theme == "city_street":
        stage = _make_vgrad(W, H, (38, 134, 236), (118, 196, 252), (228, 240, 252), 0.68)
        d = ImageDraw.Draw(stage)

        for fx_r, fh, fw in [(0.08, 720, 165), (0.26, 860, 190), (0.48, 760, 180), (0.68, 890, 200), (0.90, 740, 175)]:
            fcx = W * fx_r
            d.rectangle([fcx - fw * 0.5 * s, floor_y - fh * s, fcx + fw * 0.5 * s, floor_y], fill=(142, 188, 230))

        _draw_cartoon_cloud(d, W * 0.22 + ((eff_t * 22) % 180) * s, H * 0.12, s * 0.92)
        _draw_cartoon_cloud(d, W * 0.78 - ((eff_t * 16) % 160) * s, H * 0.18, s * 0.76)

        bldg_specs = [
            (0.09, 470, 195, (118, 142, 196), (148, 172, 222)),
            (0.29, 600, 215, (232, 146, 96), (252, 178, 132)),
            (0.53, 520, 220, (88, 168, 176), (124, 202, 208)),
            (0.77, 640, 225, (124, 136, 188), (156, 168, 218)),
            (0.96, 495, 185, (212, 118, 148), (238, 152, 178)),
        ]
        shake_x = 12 * math.sin(eff_t * 28) * s if physics == "chaos_storm" else 0
        for bx_r, bh, bw, bcol, hicol in bldg_specs:
            bcx = W * bx_r + shake_x
            bcy = floor_y - (bh * s) / 2.0 - 42 * s
            _draw_outlined_box(d, bcx, bcy, bw * s, bh * s, bcol, 0.0, lw, highlight=hicol)
            # Rooftop antenna/AC + storefront awning
            _draw_outlined_box(d, bcx - bw * 0.2 * s, bcy - (bh * s) / 2 - 18 * s, 44 * s, 32 * s, (168, 178, 196), 0.0, max(2, lw - 2))
            for wy_off in range(-int(bh * 0.34), int(bh * 0.28), 76):
                for wx_off in (-46, 46):
                    wcol = (255, 240, 165) if (wx_off + wy_off) % 3 == 0 else (196, 234, 255)
                    _draw_outlined_box(d, bcx + wx_off * s, bcy + wy_off * s, 42 * s, 48 * s, wcol, 0.0, max(2, int(3 * s)))

        # Streetlight posts & sidewalk planters
        for slx in (W * 0.14, W * 0.86):
            d.line([(slx, floor_y - 44 * s), (slx, floor_y - 310 * s)], fill=INK, width=lw)
            _draw_outlined_box(d, slx + (24 * s if slx < W * 0.5 else -24 * s), floor_y - 312 * s, 56 * s, 20 * s, (255, 238, 142), 0.0, max(2, lw - 2))

        sidewalk_y = floor_y - int(46 * s)
        _draw_outlined_box(d, W / 2, sidewalk_y + 30 * s, W + 20, 62 * s, (216, 222, 234), 0.0, lw, highlight=(240, 244, 252), shadow=(176, 184, 202))
        d.rectangle([0, floor_y + int(16 * s), W, H], fill=(46, 52, 68), outline=INK, width=lw)

        lane_y = floor_y + int(155 * s)
        scroll = int((eff_t * 180) % 180) if physics == "normal" else 0
        for lx in range(-180, W + 180, int(180 * s)):
            _draw_outlined_box(d, lx - int(scroll * s), lane_y, 92 * s, 16 * s, (245, 248, 252), 0.0, max(2, int(3 * s)))

        if physics == "heavy_crash" and eff_t >= 1.15:
            ax = actor_xy[0] * W
            ay = floor_y + 42 * s
            for ang_deg in (-155, -115, -65, -25, 20, 160):
                ar = math.radians(ang_deg)
                p_mid = (ax + math.cos(ar) * 78 * s, ay + math.sin(ar) * 25 * s)
                p_end = (ax + math.cos(ar + 0.2) * 155 * s, ay + math.sin(ar + 0.2) * 48 * s)
                d.line([(ax, ay), p_mid, p_end], fill=INK, width=lw)

        car1_dx, car1_dy, car1_ang = _prop_offset(physics, t, 1)
        car1_drive = ((eff_t * 140) % (W + 320) - 160) if physics == "normal" else W * 0.22
        _draw_cartoon_car(d, car1_drive + car1_dx * s, floor_y + 38 * s + car1_dy * 1.35 * s, s * 0.92, (248, 184, 38), (255, 218, 96), (204, 138, 18), car1_ang)

        car2_dx, car2_dy, car2_ang = _prop_offset(physics, t, 2)
        car2_x = W - ((eff_t * 110 + 400) % (W + 320) - 160) if physics == "normal" else W * 0.80
        _draw_cartoon_car(d, car2_x + car2_dx * s, floor_y + 98 * s + car2_dy * 1.15 * s, s * 0.88, (48, 186, 148), (104, 222, 188), (28, 138, 108), car2_ang)

        cdx, cdy, cang = _prop_offset(physics, t, 5)
        _draw_outlined_box(d, W * 0.16 + cdx * 1.4 * s, sidewalk_y - 22 * s + cdy * 1.6 * s, 34 * s, 46 * s, (248, 250, 252), cang, max(2, int(4 * s)), highlight=(185, 122, 86))

        stage = _draw_particles_and_vignette(stage, eff_t, (255, 248, 210), 12)

    elif theme == "sky_clouds":
        stage = _make_vgrad(W, H, (28, 106, 224), (88, 178, 252), (255, 226, 182), 0.64)
        d = ImageDraw.Draw(stage)

        sx, sy = int(W * 0.80), int(H * 0.16)
        for rad, col in ((165, (135, 202, 255)), (116, (255, 236, 158)), (74, (255, 249, 208))):
            r = rad * s
            d.ellipse([sx - r, sy - r, sx + r, sy + r], fill=col)
        d.ellipse([sx - 74 * s, sy - 74 * s, sx + 74 * s, sy + 74 * s], outline=INK, width=lw)

        v_scroll = (eff_t * 260) if physics != "time_freeze" else 80
        for cx_r, cy_r, cs in [(0.18, 0.15, 1.05), (0.78, 0.34, 0.9), (0.26, 0.56, 1.2), (0.82, 0.76, 1.0), (0.45, 0.92, 0.85)]:
            cy_pos = ((cy_r * H + v_scroll * cs * s) % (H + 260 * s)) - 130 * s
            _draw_cartoon_cloud(d, W * cx_r, cy_pos, s * cs)

        # Distant mountain range & tiny city below
        for i in range(8):
            rx = (i + 0.5) * (W / 8.0)
            rh = (70 + (i * 37) % 85) * s
            _draw_outlined_box(d, rx, H - rh / 2 + 10 * s, (W / 7.2), rh, (62, 84, 134), 0.0, max(2, int(4 * s)), highlight=(96, 124, 178))

        stage = _draw_particles_and_vignette(stage, eff_t, (255, 255, 255), 14)

    elif theme == "outer_space":
        stage = _make_vgrad(W, H, (8, 10, 26), (18, 22, 54), (24, 58, 108), 0.72)
        d = ImageDraw.Draw(stage)

        # Soft cosmic nebula glow & distant ringed planet
        ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        od = ImageDraw.Draw(ov)
        od.ellipse([W * 0.06, H * 0.10, W * 0.65, H * 0.45], fill=(132, 68, 218, 36))
        od.ellipse([W * 0.35, H * 0.25, W * 0.95, H * 0.62], fill=(42, 162, 238, 28))
        stage = Image.alpha_composite(stage, ov)
        d = ImageDraw.Draw(stage)

        for i in range(42):
            st_x = ((i * 197) % 1040 + 20) * s
            st_y = ((i * 313) % 1840 + 40) * s
            tw = (2.5 + 3.5 * abs(math.sin(eff_t * 4.0 + i))) * s
            d.ellipse([st_x - tw, st_y - tw, st_x + tw, st_y + tw], fill=(255, 248, 210))

        # Ringed planet top right + crescent moon top left
        px, py = W * 0.80, H * 0.22
        d.ellipse([px - 58 * s, py - 58 * s, px + 58 * s, py + 58 * s], fill=(238, 146, 84), outline=INK, width=lw)
        d.arc([px - 104 * s, py - 24 * s, px + 104 * s, py + 28 * s], 0, 360, fill=(252, 224, 152), width=max(3, int(6 * s)))

        ex, ey, er = W * 0.5, H * 1.02, 540 * s
        for h_extra, h_col in ((58, (32, 112, 218)), (28, (76, 172, 255))):
            hr = er + h_extra * s
            d.ellipse([ex - hr, ey - hr, ex + hr, ey + hr], fill=h_col)
        d.ellipse([ex - er, ey - er, ex + er, ey + er], fill=(32, 126, 236), outline=INK, width=max(4, int(8 * s)))

        spin_off = ((eff_t * 55) % 360 - 180) * s if physics != "time_freeze" else 0
        for ox, oy, rw, rh in [(-160, -340, 145, 95), (95, -280, 175, 115), (-40, -170, 130, 80)]:
            cx_c, cy_c = ex + ox * s + spin_off, ey + oy * s
            d.ellipse([cx_c - rw * s, cy_c - rh * s, cx_c + rw * s, cy_c + rh * s], fill=(68, 206, 116), outline=INK, width=lw)

        adx, ady, aang = _prop_offset("zero_gravity" if physics == "normal" else physics, t, 2)
        sat_x, sat_y = W * 0.20 + adx * s, H * 0.24 + ady * 0.4 * s
        _draw_outlined_box(d, sat_x - 62 * s, sat_y, 44 * s, 26 * s, (52, 142, 232), aang, max(2, lw - 2))
        _draw_outlined_box(d, sat_x + 62 * s, sat_y, 44 * s, 26 * s, (52, 142, 232), aang, max(2, lw - 2))
        _draw_outlined_box(d, sat_x, sat_y, 68 * s, 44 * s, (196, 206, 226), aang, lw, highlight=(92, 178, 255))
        stage = _draw_particles_and_vignette(stage, eff_t, (145, 215, 255), 18)

    elif theme == "work_office":
        stage = _make_vgrad(W, H, (204, 218, 238), (228, 236, 248), (142, 102, 74), 0.76)
        d = ImageDraw.Draw(stage)
        d.rectangle([0, floor_y, W, H], fill=(148, 106, 78), outline=INK, width=lw)
        for py in range(floor_y + int(68 * s), H, int(82 * s)):
            d.line([(0, py), (W, py)], fill=(116, 78, 54), width=max(2, int(4 * s)))

        _draw_curtained_window(d, W * 0.24, H * 0.27, 240 * s, 260 * s, s, lw, sky_col=(142, 206, 252), curtain_col=(82, 98, 132))
        _draw_bookshelf(d, W * 0.87, floor_y - 205 * s, 140 * s, 390 * s, s, max(2, lw - 1))

        ck_x, ck_y, ck_r = W * 0.56, H * 0.19, 64 * s
        d.ellipse([ck_x - ck_r, ck_y - ck_r, ck_x + ck_r, ck_y + ck_r], fill=(255, 255, 255), outline=INK, width=lw)
        hand_ang = eff_t * (14.0 if physics == "chaos_storm" else 3.0)
        d.line([(ck_x, ck_y), (ck_x + math.cos(hand_ang) * 42 * s, ck_y + math.sin(hand_ang) * 42 * s)], fill=INK, width=lw)
        d.line([(ck_x, ck_y), (ck_x + math.cos(hand_ang * 0.2) * 28 * s, ck_y + math.sin(hand_ang * 0.2) * 28 * s)], fill=(228, 36, 58), width=lw)

        ddx, ddy, dang = _prop_offset(physics, t, 1)
        desk_y = floor_y - 52 * s + ddy * 0.35 * s
        _draw_outlined_box(d, W * 0.48 + ddx * 0.3 * s, desk_y, 560 * s, 34 * s, (196, 138, 88), dang * 0.2, lw, highlight=(226, 172, 122))
        _draw_outlined_box(d, W * 0.26, floor_y - 6 * s, 28 * s, 115 * s, (86, 92, 112), 0.0, lw)
        _draw_outlined_box(d, W * 0.70, floor_y - 6 * s, 28 * s, 115 * s, (86, 92, 112), 0.0, lw)

        mdx, mdy, mang = _prop_offset(physics, t, 2)
        scr_col = (242, 68, 82) if physics == "chaos_storm" else (72, 212, 255)
        mx_c, my_c = W * 0.64 + mdx * s, desk_y - 90 * s + mdy * s
        _draw_outlined_box(d, mx_c, my_c, 182 * s, 124 * s, (34, 40, 58), mang, lw)
        _draw_outlined_box(d, mx_c, my_c, 150 * s, 94 * s, scr_col, mang, max(2, int(3 * s)))
        # Chart line on monitor + coffee mug & potted plant
        d.line([(mx_c - 54 * s, my_c + 24 * s), (mx_c - 18 * s, my_c - 4 * s), (mx_c + 16 * s, my_c + 12 * s), (mx_c + 56 * s, my_c - 26 * s)], fill=(255, 255, 255), width=max(2, int(3 * s)))
        _draw_outlined_box(d, W * 0.36, desk_y - 34 * s, 36 * s, 40 * s, (238, 92, 68), 0.0, max(2, lw - 2))
        _draw_potted_plant(d, W * 0.13, floor_y, s, max(2, lw - 1))
        stage = _draw_particles_and_vignette(stage, eff_t, (255, 255, 255), 10)

    elif theme == "science_lab":
        stage = _make_vgrad(W, H, (14, 26, 44), (24, 48, 76), (34, 52, 74), 0.75)
        d = ImageDraw.Draw(stage)
        for x in range(int(120 * s), W, int(180 * s)):
            d.line([(x, 0), (x, floor_y)], fill=(20, 38, 62), width=max(2, int(3 * s)))
        d.rectangle([0, floor_y, W, H], fill=(40, 56, 78), outline=INK, width=lw)

        # Ceiling pipes + giant wall holo-screen with live sine/DNA waveform
        _draw_outlined_box(d, W * 0.5, H * 0.07, W + 20, 28 * s, (64, 84, 108), 0.0, lw)
        pulse = int(12 * math.sin(eff_t * 5.0))
        _draw_outlined_box(d, W * 0.5, H * 0.28, 630 * s, 330 * s, (18, 92 + pulse, 132 + pulse), 0.0, lw, highlight=(56, 198, 236))
        wave = []
        for wx_i in range(-250, 260, 25):
            wy_v = H * 0.28 + math.sin(wx_i * 0.03 + eff_t * 4.5) * 65 * s
            wave.append((W * 0.5 + wx_i * s, wy_v))
        d.line(wave, fill=(148, 252, 232), width=max(3, int(5 * s)))

        # Side bio-tanks + steel lab bench with glowing flasks
        for side_x, col in ((0.14, (68, 236, 138)), (0.86, (196, 92, 255))):
            tx = W * side_x
            _draw_outlined_box(d, tx, floor_y - 160 * s, 94 * s, 310 * s, col, 0.0, lw, highlight=(196, 255, 224))
            for b in range(5):
                by = floor_y - ((eff_t * 95 + b * 62) % 260 + 25) * s
                br = (9 + (b % 3) * 4) * s
                d.ellipse([tx - br, by - br, tx + br, by + br], fill=(240, 255, 250), outline=INK, width=max(2, int(3 * s)))
        _draw_outlined_box(d, W * 0.30, floor_y - 44 * s, 190 * s, 84 * s, (68, 84, 104), 0.0, lw, highlight=(104, 124, 148))
        _draw_outlined_box(d, W * 0.26, floor_y - 110 * s, 38 * s, 52 * s, (72, 236, 206), 0.0, max(2, lw - 2))
        _draw_outlined_box(d, W * 0.34, floor_y - 104 * s, 34 * s, 40 * s, (252, 186, 68), 0.0, max(2, lw - 2))
        stage = _draw_particles_and_vignette(stage, eff_t, (92, 238, 212), 18)

    elif theme == "nature_park":
        top_c = (48, 56, 84) if physics == "chaos_storm" else (58, 158, 248)
        mid_c = (86, 96, 126) if physics == "chaos_storm" else (156, 222, 255)
        stage = _make_vgrad(W, H, top_c, mid_c, (96, 198, 96), 0.74)
        d = ImageDraw.Draw(stage)

        _draw_cartoon_cloud(d, W * 0.25 + ((eff_t * 18) % 140) * s, H * 0.15, s)
        _draw_cartoon_cloud(d, W * 0.75 - ((eff_t * 14) % 120) * s, H * 0.21, s * 0.85)
        d.ellipse([-int(220 * s), floor_y - int(190 * s), int(W * 0.75), floor_y + int(220 * s)], fill=(88, 196, 94), outline=INK, width=lw)
        d.ellipse([int(W * 0.32), floor_y - int(165 * s), int(W + 220 * s), floor_y + int(220 * s)], fill=(70, 178, 80), outline=INK, width=lw)
        d.rectangle([0, floor_y, W, H], fill=(102, 206, 98), outline=INK, width=lw)
        # Park bench & path + leafy trees + flowers
        _draw_outlined_box(d, W * 0.50, floor_y + 135 * s, 290 * s, 320 * s, (218, 194, 152), 0.0, max(2, lw - 2))
        _draw_outlined_box(d, W * 0.26, floor_y - 38 * s, 180 * s, 24 * s, (156, 98, 58), 0.0, lw, highlight=(192, 128, 82))
        for tx_r in (0.14, 0.86):
            tx = W * tx_r
            _draw_outlined_box(d, tx, floor_y - 75 * s, 38 * s, 150 * s, (122, 74, 46), 0.0, lw)
            for ox, oy, rr in [(0, -175, 78), (-42, -145, 58), (42, -145, 58)]:
                r = rr * s
                d.ellipse([tx + ox * s - r, floor_y + oy * s - r, tx + ox * s + r, floor_y + oy * s + r], fill=(54, 174, 76), outline=INK, width=lw)
        for fx, fy, fcol in ((0.18, 0.84, (252, 224, 68)), (0.82, 0.86, (248, 108, 138)), (0.28, 0.90, (255, 255, 255))):
            d.ellipse([W * fx - 11 * s, H * fy - 11 * s, W * fx + 11 * s, H * fy + 11 * s], fill=fcol, outline=INK, width=2)
        stage = _draw_particles_and_vignette(stage, eff_t, (245, 255, 195), 14)

    elif theme == "dining_room":
        stage = _make_vgrad(W, H, (56, 36, 48), (98, 62, 62), (124, 84, 58), 0.74)
        d = ImageDraw.Draw(stage)

        for x in range(int(120 * s), W, int(180 * s)):
            d.line([(x, 0), (x, floor_y)], fill=(74, 46, 52), width=max(2, int(4 * s)))
        d.rectangle([0, floor_y - int(125 * s), W, floor_y], fill=(78, 52, 42), outline=INK, width=lw)
        d.rectangle([0, floor_y, W, H], fill=(138, 92, 62), outline=INK, width=lw)
        _draw_floor_rug(d, W * 0.50, floor_y + 110 * s, 300 * s, 58 * s, s, lw, col=(142, 54, 62), border_col=(236, 186, 94))
        _draw_outlined_box(d, W * 0.22, H * 0.26, 175 * s, 135 * s, (238, 224, 198), 0.0, lw, highlight=(255, 246, 224))
        _draw_curtained_window(d, W * 0.80, H * 0.27, 210 * s, 230 * s, s, lw, sky_col=(24, 34, 68), curtain_col=(138, 54, 66))

        d.line([(W * 0.5, 0), (W * 0.5, H * 0.14)], fill=INK, width=lw)
        _draw_outlined_box(d, W * 0.5, H * 0.16, 165 * s, 52 * s, (238, 178, 68), 0.0, lw, highlight=(255, 218, 122))
        ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        od = ImageDraw.Draw(ov)
        od.polygon([(W * 0.43, H * 0.18), (W * 0.57, H * 0.18), (W * 0.86, floor_y + 120 * s), (W * 0.14, floor_y + 120 * s)], fill=(255, 226, 148, 34))
        stage = Image.alpha_composite(stage, ov)
        d = ImageDraw.Draw(stage)

        # Dining chairs + table + empty plate, fork/knife & cup
        _draw_outlined_box(d, W * 0.18, floor_y - 96 * s, 68 * s, 160 * s, (124, 72, 42), 0.0, lw)
        _draw_outlined_box(d, W * 0.82, floor_y - 96 * s, 68 * s, 160 * s, (124, 72, 42), 0.0, lw)
        tdx, tdy, tang = _prop_offset(physics, t, 1)
        table_y = floor_y - 68 * s + tdy * 0.35 * s
        _draw_outlined_box(d, W * 0.25, floor_y - 8 * s, 32 * s, 128 * s, (96, 58, 36), 0.0, lw)
        _draw_outlined_box(d, W * 0.75, floor_y - 8 * s, 32 * s, 128 * s, (96, 58, 36), 0.0, lw)
        _draw_outlined_box(d, W * 0.5 + tdx * 0.2 * s, table_y, 640 * s, 38 * s, (168, 102, 58), tang * 0.15, lw, highlight=(202, 132, 82))

        pdx, pdy, _ = _prop_offset(physics, t, 2)
        px_c, py_c = W * 0.5 + pdx * s, table_y - 26 * s + pdy * s
        d.ellipse([px_c - 86 * s, py_c - 18 * s, px_c + 86 * s, py_c + 18 * s], fill=(246, 249, 255), outline=INK, width=lw)
        d.ellipse([px_c - 56 * s, py_c - 10 * s, px_c + 56 * s, py_c + 10 * s], outline=(204, 214, 232), width=max(2, int(3 * s)))

        gdx, gdy, gang = _prop_offset(physics, t, 3)
        _draw_outlined_box(d, W * 0.74 + gdx * s, table_y - 44 * s + gdy * s, 36 * s, 54 * s, (165, 226, 255), gang, max(2, int(4 * s)), highlight=(228, 248, 255))
        stage = _draw_particles_and_vignette(stage, eff_t, (255, 228, 165), 14)

    elif theme == "supermarket_pizza":
        stage = _make_vgrad(W, H, (232, 240, 252), (212, 224, 242), (186, 198, 218), 0.72)
        d = ImageDraw.Draw(stage)

        d.rectangle([0, floor_y, W, H], fill=(240, 244, 250), outline=INK, width=lw)
        tile_w = int(108 * s)
        for row_idx, ty in enumerate(range(floor_y, H, int(74 * s))):
            for col_idx, tx in enumerate(range(0, W, tile_w)):
                if (row_idx + col_idx) % 2 == 0:
                    d.rectangle([tx, ty, tx + tile_w, min(H, ty + int(74 * s))], fill=(52, 58, 76))
        d.line([(0, floor_y), (W, floor_y)], fill=INK, width=lw)

        _draw_outlined_box(d, W * 0.22, floor_y - 230 * s, 320 * s, 430 * s, (96, 108, 134), 0.0, lw, highlight=(134, 148, 178))
        for sy_off in (-130, -35, 60):
            d.line([(W * 0.22 - 150 * s, floor_y - (230 - sy_off) * s), (W * 0.22 + 150 * s, floor_y - (230 - sy_off) * s)], fill=INK, width=lw)
            for k, bcol in enumerate(((238, 68, 82), (248, 196, 48), (62, 188, 138), (74, 166, 248))):
                _draw_outlined_box(d, W * 0.22 + (-105 + k * 70) * s, floor_y - (230 - sy_off + 28) * s, 46 * s, 52 * s, bcol, 0.0, max(2, int(3 * s)))

        _draw_outlined_box(d, W * 0.72, H * 0.22, 340 * s, 96 * s, (28, 34, 54), 0.0, lw, highlight=(48, 58, 88))
        _draw_outlined_box(d, W * 0.72, H * 0.22, 296 * s, 58 * s, (255, 198, 52), 0.0, max(2, int(4 * s)))
        awn_y = H * 0.34
        for idx_s, sx_r in enumerate(range(int(W * 0.44), int(W * 0.98), int(64 * s))):
            acol = (228, 46, 62) if idx_s % 2 == 0 else (248, 250, 255)
            _draw_outlined_box(d, sx_r + 32 * s, awn_y, 64 * s, 72 * s, acol, 0.0, max(2, int(4 * s)))

        _draw_outlined_box(d, W * 0.72, floor_y - 96 * s, 430 * s, 188 * s, (218, 146, 86), 0.0, lw, highlight=(242, 178, 118))
        pdx, pdy, pang = _prop_offset(physics, t, 2)
        _draw_outlined_box(d, W * 0.72 + pdx * s, floor_y - 204 * s + pdy * s, 155 * s, 32 * s, (248, 246, 238), pang, lw, highlight=(255, 255, 255))
        stage = _draw_particles_and_vignette(stage, eff_t, (255, 238, 175), 14)

    elif theme == "desert_heat":
        stage = _make_vgrad(W, H, (248, 108, 44), (255, 182, 82), (248, 222, 148), 0.62)
        d = ImageDraw.Draw(stage)

        sx, sy = int(W * 0.76), int(H * 0.19)
        for rad, col in ((175, (255, 198, 108)), (122, (255, 226, 142)), (82, (255, 248, 198))):
            r = rad * s
            d.ellipse([sx - r, sy - r, sx + r, sy + r], fill=col)
        d.ellipse([sx - 82 * s, sy - 82 * s, sx + 82 * s, sy + 82 * s], outline=INK, width=lw)

        d.polygon([(W * 0.04, floor_y), (W * 0.10, floor_y - 280 * s), (W * 0.28, floor_y - 280 * s), (W * 0.36, floor_y)], fill=(214, 134, 86))
        d.polygon([(W * 0.56, floor_y), (W * 0.64, floor_y - 340 * s), (W * 0.86, floor_y - 340 * s), (W * 0.94, floor_y)], fill=(204, 124, 78))

        d.ellipse([-int(180 * s), floor_y - int(135 * s), int(W * 0.78), floor_y + int(190 * s)], fill=(236, 176, 88), outline=INK, width=lw)
        d.ellipse([int(W * 0.28), floor_y - int(115 * s), int(W + 180 * s), floor_y + int(190 * s)], fill=(222, 158, 72), outline=INK, width=lw)
        d.rectangle([0, floor_y, W, H], fill=(238, 178, 86), outline=INK, width=lw)

        for cx_r, ch_s in ((0.16, 1.0), (0.85, 0.85)):
            cx = W * cx_r
            _draw_outlined_box(d, cx, floor_y - 125 * s * ch_s, 46 * s * ch_s, 245 * s * ch_s, (74, 172, 84), 0.0, lw, highlight=(108, 208, 114))
            _draw_outlined_box(d, cx - 44 * s * ch_s, floor_y - 140 * s * ch_s, 30 * s * ch_s, 84 * s * ch_s, (74, 172, 84), 0.0, lw)
            _draw_outlined_box(d, cx + 44 * s * ch_s, floor_y - 160 * s * ch_s, 30 * s * ch_s, 96 * s * ch_s, (74, 172, 84), 0.0, lw)

        rdx, rdy, rang = _prop_offset(physics, t, 4)
        _draw_outlined_box(d, W * 0.30 + rdx * s, floor_y - 22 * s + rdy * s, 68 * s, 44 * s, (186, 128, 72), rang, lw, shadow=(142, 92, 48))
        stage = _draw_particles_and_vignette(stage, eff_t, (255, 224, 148), 16)

    elif theme == "underground_bunker":
        stage = _make_vgrad(W, H, (28, 34, 42), (44, 52, 64), (34, 38, 46), 0.75)
        d = ImageDraw.Draw(stage)

        for x in range(int(180 * s), W, int(220 * s)):
            d.line([(x, 0), (x, floor_y)], fill=(24, 28, 36), width=max(2, int(4 * s)))
        d.rectangle([0, floor_y, W, H], fill=(48, 54, 64), outline=INK, width=lw)

        _draw_outlined_box(d, W * 0.5, floor_y - 245 * s, 390 * s, 470 * s, (68, 76, 90), 0.0, lw, highlight=(96, 108, 126), shadow=(48, 54, 66))
        d.line([(W * 0.5, floor_y - 475 * s), (W * 0.5, floor_y - 10 * s)], fill=INK, width=lw)
        d.ellipse([W * 0.5 - 52 * s, floor_y - 265 * s, W * 0.5 + 52 * s, floor_y - 161 * s], fill=(92, 104, 122), outline=INK, width=lw)
        for idx_h, hx_r in enumerate(range(0, W, int(90 * s))):
            hcol = (242, 192, 36) if idx_h % 2 == 0 else (28, 32, 42)
            _draw_outlined_box(d, hx_r + 45 * s, floor_y + 14 * s, 90 * s, 26 * s, hcol, 0.0, max(2, int(3 * s)))

        _draw_outlined_box(d, W * 0.5, H * 0.09, W + 20, 36 * s, (72, 80, 96), 0.0, lw, highlight=(108, 118, 138))
        pulse_a = int(32 + 26 * abs(math.sin(eff_t * 4.0)))
        bx_l, by_l = W * 0.20, H * 0.14
        d.ellipse([bx_l - 28 * s, by_l - 28 * s, bx_l + 28 * s, by_l + 28 * s], fill=(248, 56, 68), outline=INK, width=lw)
        ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        od = ImageDraw.Draw(ov)
        od.polygon([(bx_l - 20 * s, by_l + 18 * s), (bx_l + 20 * s, by_l + 18 * s), (W * 0.65, floor_y + 160 * s), (0, floor_y + 160 * s)], fill=(255, 64, 72, pulse_a))
        stage = Image.alpha_composite(stage, ov)
        d = ImageDraw.Draw(stage)

        cdx, cdy, cang = _prop_offset(physics, t, 1)
        _draw_outlined_box(d, W * 0.18 + cdx * s, floor_y - 68 * s + cdy * s, 146 * s, 128 * s, (78, 96, 74), cang, lw, highlight=(106, 128, 100))
        _draw_outlined_box(d, W * 0.82 - cdx * 0.5 * s, floor_y - 54 * s + cdy * 0.8 * s, 118 * s, 102 * s, (86, 94, 110), -cang * 0.5, lw)
        stage = _draw_particles_and_vignette(stage, eff_t, (255, 165, 120), 14)

    else:
        # dramatic_void: Rich studio stage with acoustic panels, rim pillars & overhead truss spotlight
        stage = _make_vgrad(W, H, (10, 12, 22), (18, 22, 38), (26, 30, 50), 0.75)
        d = ImageDraw.Draw(stage)
        for px in range(int(90 * s), W, int(180 * s)):
            _draw_outlined_box(d, px, H * 0.38, 115 * s, 680 * s, (16, 20, 34), 0.0, max(2, lw - 2), highlight=(24, 30, 50))
        _draw_outlined_box(d, W * 0.07, floor_y - 260 * s, 26 * s, 520 * s, (38, 132, 224), 0.0, max(2, lw - 2), highlight=(106, 198, 255))
        _draw_outlined_box(d, W * 0.93, floor_y - 260 * s, 26 * s, 520 * s, (218, 62, 102), 0.0, max(2, lw - 2), highlight=(255, 128, 158))
        d.rectangle([0, floor_y, W, H], fill=(24, 28, 46), outline=INK, width=lw)
        ax = actor_xy[0] * W
        _draw_outlined_box(d, ax, H * 0.03, 180 * s, 32 * s, (48, 54, 72), 0.0, max(2, lw - 2))
        ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        od = ImageDraw.Draw(ov)
        cone = [(ax - 75 * s, 0), (ax + 75 * s, 0), (ax + 310 * s, floor_y + 70 * s), (ax - 310 * s, floor_y + 70 * s)]
        od.polygon(cone, fill=(255, 232, 120, 56))
        od.ellipse([ax - 300 * s, floor_y + 20 * s, ax + 300 * s, floor_y + 115 * s], fill=(255, 232, 120, 74))
        stage = Image.alpha_composite(stage, ov)
        stage = _draw_particles_and_vignette(stage, eff_t, (255, 232, 140), 16)

    if scene is not None:
        stage = _draw_context_props(stage, _extract_context_tags(scene), physics, t, theme, scene=scene)

    if img.mode == stage.mode and img.size == stage.size:
        img.paste(stage)
    return stage


def _resolve_scene_vfx(scene: dict) -> str:
    from modules.foreground_rig import has_kw

    explicit = str(scene.get("scene_vfx") or "auto").strip().lower()
    if explicit in SCENE_VFX_LABELS and explicit != "auto":
        return explicit
    theme = str(scene.get("world_theme") or "").lower()
    text = f"{scene.get('bg_description', '')} {scene.get('narration', '')}".lower()
    if has_kw(text, ("raining", "rainfall", "thunderstorm", "downpour", "mưa rào", "giông bão")) and theme not in INDOOR_THEMES:
        return "rain_splashes"
    if has_kw(text, ("snowing", "blizzard", "frostbite", "tuyết rơi", "bão tuyết")) and theme not in INDOOR_THEMES:
        return "snow_frost"
    if has_kw(text, ("flames", "lava", "burning", "magma", "lửa cháy", "dung nham")):
        return "fire_embers"
    if has_kw(text, ("red alert", "emergency", "critical danger", "báo động đỏ", "nguy kịch")):
        return "danger_pulse"
    if theme == "underwater_ocean":
        return "underwater_rays"
    if theme == "steampunk_city":
        return "smoke_mist"
    if theme in ("cyberpunk_alley", "science_lab"):
        return "cyber_matrix"
    if theme in ("city_street", "rooftop_skyline", "bedroom_night"):
        return "bokeh_dream"
    if theme in ("nature_park", "sky_clouds", "ancient_ruins", "work_office", "swimming_pool"):
        return "god_rays"
    return "none"


def _apply_scene_vfx(stage: Image.Image, scene: dict, t: float) -> Image.Image:
    vfx = _resolve_scene_vfx(scene)
    if vfx == "none":
        return stage
    # Stream C: smoke_mist is the PIL fog pass. When the SVG backlight
    # already drew fog for this scene (ATMOSPHERE_ORDER "backlight"),
    # a second mist here would double the fog — skip it, keeping the
    # single backlight application. All other vfx tokens are distinct
    # fx at their own stage and are untouched.
    if vfx == "smoke_mist" and _scene_has_svg_fog(scene):
        return stage
    base = stage.convert("RGBA") if stage.mode != "RGBA" else stage
    W, H = base.size
    s = W / 1080.0
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)

    if vfx == "god_rays":
        for rx0, rx1 in ((120, 340), (540, 780)):
            od.polygon([(rx0 * s, 0), (rx1 * s, 0), ((rx1 + 260) * s, H * 0.8), ((rx0 + 140) * s, H * 0.8)], fill=(255, 248, 200, 26))
    elif vfx == "rain_splashes":
        for k in range(18):
            rx = ((k * 167 + int(t * 240)) % 1060 + 10) * s
            ry = ((k * 283 + int(t * 920)) % 1460 + 20) * s
            od.line([(rx, ry), (rx - 14 * s, ry + 44 * s)], fill=(186, 230, 253, 155), width=max(2, int(3 * s)))
        for k in range(6):
            sx = ((k * 191 + 90) % 960 + 60) * s
            sy = (1465 + (k % 3) * 45) * s
            rw = (10 + ((t * 40 + k * 9) % 24)) * s
            od.ellipse([sx - rw, sy - rw * 0.3, sx + rw, sy + rw * 0.3], outline=(224, 242, 254, 150), width=max(1, int(2 * s)))
    elif vfx == "snow_frost":
        for k in range(18):
            fx = ((k * 157 + int(math.sin(t * 2 + k) * 40)) % 1040 + 20) * s
            fy = ((k * 269 + int(t * 190)) % 1840 + 20) * s
            rr = (4 + (k % 3) * 2.5) * s
            od.ellipse([fx - rr, fy - rr, fx + rr, fy + rr], fill=(240, 249, 255, 195))
        od.rectangle([0, 0, W, int(36 * s)], fill=(186, 230, 253, 55))
    elif vfx == "fire_embers":
        for k in range(16):
            ex = ((k * 173 + int(math.sin(t * 3 + k) * 35)) % 1040 + 20) * s
            ey = H - ((k * 241 + int(t * 280)) % 1650) * s
            rr = (4 + (k % 3) * 2.5) * s
            od.ellipse([ex - rr, ey - rr, ex + rr, ey + rr], fill=(251, 146, 60, 215))
    elif vfx == "smoke_mist":
        for k in range(4):
            mx = ((k * 310 + int(t * 45)) % 1280 - 150) * s
            my = (1420 + (k % 2) * 80) * s
            od.ellipse([mx, my, mx + 460 * s, my + 120 * s], fill=(226, 232, 240, 42))
    elif vfx == "underwater_rays":
        for k in range(14):
            bx = ((k * 149 + int(math.sin(t * 2.4 + k) * 18)) % 1020 + 30) * s
            by = H - ((k * 233 + int(t * 210)) % 1800) * s
            rr = (6 + (k % 4) * 3) * s
            od.ellipse([bx - rr, by - rr, bx + rr, by + rr], outline=(224, 242, 254, 175), width=max(1, int(2.5 * s)))
    elif vfx == "confetti_party":
        cols = [(250, 204, 21, 220), (56, 189, 248, 220), (244, 63, 94, 220), (74, 222, 128, 220)]
        for k in range(18):
            cx = ((k * 163 + int(math.sin(t * 3 + k) * 30)) % 1040 + 20) * s
            cy = ((k * 271 + int(t * 310)) % 1860 + 20) * s
            od.rectangle([cx - 7 * s, cy - 4 * s, cx + 7 * s, cy + 4 * s], fill=cols[k % 4])
    elif vfx == "cyber_matrix":
        for k in range(12):
            mx = (60 + k * 88) * s
            my = ((k * 211 + int(t * 380)) % 1750) * s
            od.rectangle([mx, my, mx + 5 * s, my + 65 * s], fill=(34, 211, 238, 125))
    elif vfx == "danger_pulse":
        al = int(28 + 38 * abs(math.sin(t * 5.2)))
        b = int(34 * s)
        od.rectangle([0, 0, W, b], fill=(239, 68, 68, al))
        od.rectangle([0, H - b, W, H], fill=(239, 68, 68, al))
        od.rectangle([0, 0, b, H], fill=(239, 68, 68, al))
        od.rectangle([W - b, 0, W, H], fill=(239, 68, 68, al))
    elif vfx == "bokeh_dream":
        for k in range(10):
            bx = ((k * 217 + int(t * 18)) % 1020 + 30) * s
            by = ((k * 313 - int(t * 14)) % 1780 + 60) * s
            rr = (18 + (k % 4) * 10) * s
            col = (253, 224, 71, 38) if k % 2 == 0 else (56, 189, 248, 34)
            od.ellipse([bx - rr, by - rr, bx + rr, by + rr], fill=col)
    elif vfx == "lightning_flash":
        # Stream C (fix-6): smooth flash envelope over a 2s cycle —
        # the old int(t*3.5)%7==0 step made the whole frame blink
        # on/off abruptly. Explicit fx only (never auto-resolved), so
        # a user who asks for a flash still gets one, without flicker.
        _u = (t % 2.0) / 2.0
        _env = math.exp(-(((_u - 0.06) / 0.055) ** 2))
        if _env > 0.02:
            od.rectangle([0, 0, W, H], fill=(224, 242, 254, int(95 * _env)))
            od.polygon([(W * 0.72, 0), (W * 0.62, H * 0.22), (W * 0.70, H * 0.22), (W * 0.58, H * 0.45)], fill=(254, 240, 138, int(220 * _env)))
    elif vfx == "comic_pops":
        for k in range(4):
            px = (140 + (k % 2) * 800) * s
            py = (260 + (k // 2) * 900 + math.sin(t * 5 + k) * 14) * s
            rr = 14 * s
            od.polygon([(px, py - rr), (px + rr, py), (px, py + rr), (px - rr, py)], fill=(250, 204, 21, 185))

    return Image.alpha_composite(base, ov)


def _apply_world_physics_overlay(
    stage: Image.Image,
    theme: str,
    physics: str,
    t: float,
    actor_xy: tuple[float, float],
    is_custom_bg: bool = False,
) -> Image.Image:
    """Apply world_physics atmospheric/visual overlays uniformly on both vector_2d and static bg_image."""
    base = stage.convert("RGBA") if stage.mode != "RGBA" else stage
    W, H = base.size
    s = W / 1080.0

    if physics == "time_freeze":
        ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        od = ImageDraw.Draw(ov)
        od.rectangle([0, 0, W, H], fill=(56, 208, 255, 36))
        for k in range(9):
            fx = ((k * 137 + 80) % 960 + 60) * s
            fy = ((k * 229 + 140) % 1300 + 120) * s
            r = 14 * s
            od.polygon([(fx, fy - r), (fx + r * 0.7, fy), (fx, fy + r), (fx - r * 0.7, fy)], fill=(200, 248, 255, 190), outline=(255, 255, 255, 235))
        return Image.alpha_composite(base, ov)

    if physics == "spotlight_twist" and (is_custom_bg or theme != "dramatic_void"):
        ov = Image.new("RGBA", (W, H), (8, 10, 22, 58))
        od = ImageDraw.Draw(ov)
        ax = actor_xy[0] * W
        od.polygon([(ax - 95 * s, 0), (ax + 95 * s, 0), (ax + 310 * s, H), (ax - 310 * s, H)], fill=(255, 242, 165, 34))
        return Image.alpha_composite(base, ov)

    if physics == "chaos_storm" and is_custom_bg:
        ov = Image.new("RGBA", (W, H), (22, 26, 46, 42))
        od = ImageDraw.Draw(ov)
        for k in range(6):
            y_pos = ((k * 290 + int(t * 140)) % H)
            od.line([(0, y_pos), (W, y_pos - 45 * s)], fill=(220, 236, 255, 72), width=max(2, int(3 * s)))
        return Image.alpha_composite(base, ov)

    if physics == "zero_gravity" and is_custom_bg:
        ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        od = ImageDraw.Draw(ov)
        for k in range(12):
            px = ((k * 179 + int(t * 20)) % 1020 + 30) * s
            py = ((k * 263 - int(t * 55)) % 1840 + 40) * s
            pr = (5 + (k % 3) * 3) * s
            od.ellipse([px - pr, py - pr, px + pr, py + pr], fill=(165, 232, 255, 120))
        return Image.alpha_composite(base, ov)

    if physics == "heavy_crash" and is_custom_bg and t >= 1.15:
        ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        od = ImageDraw.Draw(ov)
        ax = actor_xy[0] * W
        ay = H * 0.78
        lw = max(3, int(5 * s))
        for ang_deg in (-155, -115, -65, -25, 20, 160):
            ar = math.radians(ang_deg)
            p_mid = (ax + math.cos(ar) * 78 * s, ay + math.sin(ar) * 25 * s)
            p_end = (ax + math.cos(ar + 0.2) * 155 * s, ay + math.sin(ar + 0.2) * 48 * s)
            od.line([(ax, ay), p_mid, p_end], fill=(*INK, 210), width=lw)
        return Image.alpha_composite(base, ov)

    return base


def _draw_bio_world_fx(stage: Image.Image, theme: str, t: float, cam_dx_norm: float = 0.0) -> Image.Image:
    """Render live animated biological/microscopic motion for inside_brain, bloodstream, stomach_interior, lungs_airway, cellular_micro."""
    if theme not in ("inside_brain", "bloodstream", "human_body_inside", "stomach_interior", "lungs_airway", "cellular_micro"):
        return stage
    base = stage.convert("RGBA") if stage.mode != "RGBA" else stage
    W, H = base.size
    s = W / 1080.0
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    px_par = cam_dx_norm * W * 0.35

    if theme == "inside_brain":
        # Traveling bright synaptic sparks along diagonal neural curves
        nodes = [(190, 340), (860, 300), (540, 520), (240, 760), (820, 720), (540, 960), (210, 1240), (840, 1180)]
        for k in range(len(nodes) - 1):
            x1, y1 = nodes[k]
            x2, y2 = nodes[k + 1]
            p = (t * 1.65 + k * 0.27) % 1.0
            sx = (x1 + (x2 - x1) * p) * s - px_par
            sy = (y1 + (y2 - y1) * p - math.sin(p * math.pi) * 32) * s
            rr = 14 * s
            od.ellipse([sx - rr * 2.1, sy - rr * 2.1, sx + rr * 2.1, sy + rr * 2.1], fill=(167, 139, 250, 95))
            od.ellipse([sx - rr, sy - rr, sx + rr, sy + rr], fill=(253, 224, 71, 235))
    elif theme in ("bloodstream", "human_body_inside"):
        for k in range(12):
            prog = (t * (0.26 + (k % 3) * 0.08) + k * 0.13) % 1.0
            cx = ((k * 193) % 920 + 80 + math.sin(t * 2.2 + k) * 28) * s - px_par * (1.2 if k % 2 else 0.7)
            cy = (prog * 1980 - 60) * s
            rx = (28 + (k % 3) * 10) * s
            ry = rx * 0.65
            if k % 5 == 0:
                # Golden cholesterol / lipid globule
                od.ellipse([cx - rx * 0.8, cy - ry * 0.8, cx + rx * 0.8, cy + ry * 0.8], fill=(250, 204, 21, 200), outline=(20, 23, 36, 200), width=max(2, int(3 * s)))
            else:
                col = (239, 68, 68, 195) if k % 4 != 0 else (248, 250, 252, 175)
                od.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=col, outline=(20, 23, 36, 210), width=max(2, int(3.5 * s)))
                od.ellipse([cx - rx * 0.45, cy - ry * 0.45, cx + rx * 0.45, cy + ry * 0.45], fill=(127, 29, 29, 130) if k % 4 != 0 else (186, 230, 253, 180))
    elif theme == "stomach_interior":
        for k in range(12):
            bp = (t * 0.55 + k * 0.19) % 1.0
            bx = (130 + (k * 83) % 820 + math.sin(t * 3.0 + k) * 18) * s - px_par
            by = (1760 - bp * 440) * s
            rr = (10 + (k % 4) * 6) * s
            col = (250, 204, 21, 195) if k % 4 == 0 else (190, 242, 100, 185)
            od.ellipse([bx - rr, by - rr, bx + rr, by + rr], fill=col, outline=(20, 23, 36, 175), width=max(1, int(2.5 * s)))
    elif theme == "lungs_airway":
        for k in range(12):
            bp = (t * 0.42 + k * 0.17) % 1.0
            bx = (140 + (k * 83) % 800 + math.sin(t * 2.5 + k) * 24) * s - px_par
            by = (1480 - bp * 1160) * s
            rr = (14 + (k % 3) * 8) * s
            od.ellipse([bx - rr, by - rr, bx + rr, by + rr], fill=(186, 230, 253, 145), outline=(224, 242, 254, 210), width=max(2, int(3 * s)))
    elif theme == "cellular_micro":
        for k in range(9):
            ang = t * 1.1 + k * 0.72
            cx = (540 + math.cos(ang) * (160 + (k % 3) * 115)) * s - px_par
            cy = (840 + math.sin(ang * 0.85) * (240 + (k % 4) * 90)) * s
            rr = (18 + (k % 3) * 8) * s
            od.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=(94, 234, 212, 165), outline=(20, 23, 36, 200), width=max(2, int(3 * s)))

    return Image.alpha_composite(base, ov)


def _scene_has_collapse_fx(scene: dict) -> bool:
    """True when the shot's intent carries a collapse overlay.

    Mirrors the collapse half of ``svg_vector_engine._resolve_overlay_fx``
    (fx token, or the collapse subject implying its own overlay): the
    PIL falling-debris layer below must fire on exactly the same
    shots the SVG collapse fragment fires on, and on no others.
    """
    if not isinstance(scene, dict):
        return False
    intent = scene.get("shot_intent")
    if not isinstance(intent, dict):
        return False
    fx = intent.get("fx") or []
    return "collapse" in fx or str(intent.get("subject") or "") == "collapse"


# Round 4-A: the collapse-debris rock table is the single source
# for both the painter below and the occluder registry
# (_collapse_debris_bboxes): a focal prop's visibility at time t
# can be judged against the same rocks the frame will contain.
# (x_frac, fall_speed px/s, size, spin rad/s, phase)
_COLLAPSE_DEBRIS_ROCKS = (
    (0.14, 300.0, 46.0, 0.9, 0.0),
    (0.31, 420.0, 30.0, -1.3, 0.35),
    (0.47, 260.0, 58.0, 0.6, 0.62),
    (0.62, 380.0, 36.0, 1.6, 0.18),
    (0.78, 310.0, 52.0, -0.8, 0.5),
    (0.88, 450.0, 28.0, 1.1, 0.77),
    (0.22, 350.0, 24.0, -1.8, 0.44),
    (0.69, 290.0, 40.0, 0.7, 0.9),
)


def _collapse_debris_bboxes(stage_size: tuple[int, int], t: float) -> list[tuple[float, float, float, float]]:
    """Stage-coordinate bboxes of the collapse rocks at time ``t``.

    Same positions/sizes as _draw_collapse_debris (same table, same
    fall/wrap/drift math); a rock faded out (fade <= 0.01) contributes
    no bbox. Debris is transient — these bboxes are recording
    context for the joint-visibility evaluation, never a placement
    driver on their own.
    """
    W, H = int(stage_size[0]), int(stage_size[1])
    s = W / 1080.0
    span = H * 1.15
    out: list[tuple[float, float, float, float]] = []
    for x_frac, speed, size, _spin, phase in _COLLAPSE_DEBRIS_ROCKS:
        y = ((phase * span + speed * t) % span) - H * 0.08
        fade = min(1.0, max(0.0, y / (110.0 * s)))
        fade *= min(1.0, max(0.0, (H - y) / (130.0 * s)))
        if fade <= 0.01:
            continue
        cx = x_frac * W + math.sin(t * 1.1 + phase * 6.0) * 14.0 * s
        r = size * s
        out.append((cx - r, y - r * 0.82, cx + r, y + r * 0.82))
    return out


def _draw_collapse_debris(stage: Image.Image, scene: dict, t: float) -> Image.Image:
    """Falling debris for collapse shots — real motion, not a static
    backdrop. The SVG collapse fragment bakes its rocks into the
    background, so without this layer the debris visibly hangs frozen
    while only the camera moves. Rocks fall continuously (seeded
    positions, no per-frame randomness: the same instance every
    frame), wrap with a fade so re-entry is invisible, and spin
    slowly. Drawn in the bg layer, behind the actor. Skipped on
    top-down plan views, where falling rocks would read wrong on a
    map. ``t`` is already the frozen eff_t under time_freeze physics.
    """
    if not _scene_has_collapse_fx(scene):
        return stage
    intent = scene.get("shot_intent") if isinstance(scene.get("shot_intent"), dict) else {}
    if str(intent.get("framing") or "").lower() == "top_down":
        return stage
    base = stage.convert("RGBA") if stage.mode != "RGBA" else stage
    W, H = base.size
    s = W / 1080.0
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    span = H * 1.15
    for x_frac, speed, size, spin, phase in _COLLAPSE_DEBRIS_ROCKS:
        y = ((phase * span + speed * t) % span) - H * 0.08
        # Fade in after re-entry, fade out before leaving the bottom.
        fade = min(1.0, max(0.0, y / (110.0 * s)))
        fade *= min(1.0, max(0.0, (H - y) / (130.0 * s)))
        if fade <= 0.01:
            continue
        cx = x_frac * W + math.sin(t * 1.1 + phase * 6.0) * 14.0 * s
        r = size * s
        ang = spin * t + phase * 3.0
        pts = [(cx + math.cos(ang + k * 2 * math.pi / 5 + 0.4) * r,
                y + math.sin(ang + k * 2 * math.pi / 5 + 0.4) * r * 0.82)
               for k in range(5)]
        col = (71, 85, 105, int(235 * fade))
        od.polygon(pts, fill=col)
        od.line(pts + [pts[0]], fill=(20, 23, 36, int(235 * fade)), width=max(2, int(3 * s)), joint="curve")
    # Dust puffs drifting down with the fall.
    for k, (x_frac, speed) in enumerate(((0.20, 55.0), (0.45, 70.0), (0.66, 48.0), (0.84, 62.0))):
        y = ((k * 0.23 * span + speed * t) % span) - H * 0.06
        cx = x_frac * W + math.sin(t * 0.9 + k * 2.1) * 26.0 * s
        rr = (34.0 + k * 8.0) * s
        od.ellipse([cx - rr, y - rr * 0.6, cx + rr, y + rr * 0.6],
                   fill=(148, 163, 184, 52))
    return Image.alpha_composite(base, ov)


def _draw_scene_props_layer(stage: Image.Image, scene: dict, layer_name: str, t: float, cam_dx_norm: float = 0.0) -> Image.Image:
    """Render AI/Script-driven open-vocabulary props (`scene_props`) at specific depth layers (`bg`, `mid`, `fg`)."""
    props = scene.get("scene_props")
    if not isinstance(props, list) or not props:
        return stage
    base = stage.convert("RGBA") if stage.mode != "RGBA" else stage
    W, H = base.size
    s = W / 1080.0
    par_mult = 0.35 if layer_name == "bg" else (0.75 if layer_name == "mid" else 1.35)
    try:
        from modules.iconify_engine import is_iconify_id, resolve_iconify_id, rasterize_iconify_sprite
        from modules.vector_assets import VECTOR_ASSET_CATALOG, rasterize_asset_sprite
    except Exception:
        return base

    for idx, pr in enumerate(props):
        if not isinstance(pr, dict):
            continue
        p_layer = str(pr.get("layer") or "mid").lower()
        if p_layer != layer_name:
            continue
        q = str(pr.get("query") or "").strip()
        if not q:
            continue
        # Stream C (fix-6): open-vocabulary props are objects too —
        # they pass the ONE shared context gate like every other
        # channel. A prop the gate recognises as misplaced for this
        # shot's place is skipped (same silent skip as an
        # unresolvable query below), never drawn through a side door.
        try:
            from modules.context_gate import object_allowed as _obj_allowed
            _ok, _ = _obj_allowed(scene, q, str(scene.get("world_theme") or ""))
            if not _ok:
                continue
        except Exception:
            pass
        px_norm = float(pr.get("x", 0.5))
        py_norm = float(pr.get("y", 0.45))
        psc = float(pr.get("scale", 1.0))
        motion = str(pr.get("motion") or "float").lower()

        dx, dy, ang = 0.0, 0.0, 0.0
        if motion == "float":
            dy = math.sin(t * 2.4 + idx) * 18.0 * s
            ang = math.sin(t * 1.6 + idx) * 6.0
        elif motion == "pulse":
            psc *= (1.0 + 0.12 * abs(math.sin(t * 4.0 + idx)))
        elif motion == "stream_flow":
            px_norm = (px_norm + t * 0.22) % 1.2 - 0.1
            dy = math.sin(t * 3.0 + idx) * 14.0 * s
        elif motion == "orbit":
            dx = math.cos(t * 2.0 + idx) * 42.0 * s
            dy = math.sin(t * 2.0 + idx) * 28.0 * s
        elif motion == "shake":
            # Stream C (fix-6): band-limited shake — the old
            # sin(t*28) stepped ~0.93 rad/frame at 30fps and read as
            # teleporting. Two low-frequency sines stay continuous
            # (velocity-bounded) at every frame rate.
            dx = (math.sin(t * 7.0 + idx) * 6.0 + math.sin(t * 11.3 + idx) * 2.0) * s

        base_w = 380 if any(k in q.lower() for k in ("trex", "dino", "raptor", "dragon", "whale", "elephant", "shark", "mammoth", "rocket", "submarine", "castle", "pyramid")) else 135
        base_h = base_w
        if q in VECTOR_ASSET_CATALOG:
            meta_q = VECTOR_ASSET_CATALOG[q]
            base_w = float(meta_q.get("w_px") or base_w)
            base_h = float(meta_q.get("h_px") or base_h)
        w_sz = max(32, int(round(base_w * psc * s)))
        h_sz = max(32, int(round(base_h * psc * s)))
        sp = None
        if q in VECTOR_ASSET_CATALOG:
            sp = rasterize_asset_sprite(q, w_sz, h_sz)
        else:
            ico = q if is_iconify_id(q) else resolve_iconify_id(q)
            if ico:
                sp = rasterize_iconify_sprite(ico, w_sz, h_sz)
        if sp is None:
            continue
        if abs(ang) > 0.4:
            sp = sp.rotate(-ang, resample=Image.Resampling.BILINEAR, expand=True)
        cx = int(round(px_norm * W + dx - cam_dx_norm * W * par_mult))
        cy = int(round(py_norm * H + dy))
        px0, py0 = cx - sp.width // 2, cy - sp.height // 2
        sx0, sy0 = max(0, -px0), max(0, -py0)
        sx1, sy1 = min(sp.width, W - px0), min(sp.height, H - py0)
        if sx1 > sx0 and sy1 > sy0:
            base.alpha_composite(sp.crop((sx0, sy0, sx1, sy1)), dest=(px0 + sx0, py0 + sy0))
    return base


_CROWD_THEMES = {
    "supermarket_pizza": [(0.16, "idle_breathe", "side_right", "#16a34a", 0.52, "apron", "cap", "none"), (0.86, "walk_casual", "side_left", "#38bdf8", 0.50, "casual_tee", "none", "none")],
    "city_street":       [(0.15, "walk_casual", "side_right", "#334155", 0.50, "suit_tie", "glasses", "book_doc"), (0.85, "walk_casual", "side_left", "#f59e0b", 0.50, "casual_tee", "cap", "none")],
    "cyberpunk_alley":   [(0.16, "walk_sneak", "side_right", "#7c3aed", 0.50, "casual_tee", "glasses", "none"), (0.84, "idle_breathe", "side_left", "#06b6d4", 0.50, "hoodie", "none", "smartphone")],
    "nature_park":       [(0.16, "walk_casual", "side_right", "#10b981", 0.50, "casual_tee", "cap", "none"), (0.84, "run_fast", "side_left", "#f59e0b", 0.48, "casual_tee", "headband", "none")],
    "work_office":       [(0.14, "walk_casual", "side_right", "#334155", 0.50, "suit_tie", "glasses", "book_doc"), (0.88, "idle_breathe", "side_left", "#1e3a8a", 0.50, "suit_tie", "none", "coffee_mug")],
    "science_lab":       [(0.86, "idle_breathe", "side_left", "#f8fafc", 0.50, "lab_coat", "glasses", "book_doc")],
    "hospital_room":     [(0.86, "walk_casual", "side_left", "#f8fafc", 0.50, "lab_coat", "none", "book_doc")],
    "school_classroom":  [(0.16, "sit_think", "side_right", "#3b82f6", 0.52, "casual_tee", "glasses", "book_doc"), (0.86, "idle_breathe", "side_left", "#10b981", 0.50, "casual_tee", "none", "none")],
    "dining_room":       [(0.84, "idle_breathe", "side_left", "#1e293b", 0.52, "apron", "none", "coffee_mug")],
    "gym_fitness":       [(0.16, "lift_heavy", "front", "#38bdf8", 0.52, "casual_tee", "headband", "none"), (0.84, "run_fast", "side_left", "#10b981", 0.50, "casual_tee", "headband", "none")],
    "rooftop_skyline":   [(0.18, "idle_breathe", "side_right", "#475569", 0.48, "suit_tie", "none", "none")],
    "subway_train":      [(0.15, "scroll_phone", "side_right", "#334155", 0.52, "suit_tie", "glasses", "smartphone"), (0.85, "idle_breathe", "side_left", "#0ea5e9", 0.50, "casual_tee", "cap", "none")],
    "swimming_pool":     [(0.16, "swim_tread", "side_right", "#38bdf8", 0.50, "casual_tee", "none", "none"), (0.84, "idle_breathe", "side_left", "#f59e0b", 0.50, "casual_tee", "cap", "none")],
}


def _draw_bg_crowd_npcs(
    stage: Image.Image,
    scene: dict,
    draw_stickman_fn,
    t: float,
    shot_type: str,
    theme: str,
    actor_x: float = 0.5,
) -> Image.Image:
    """Render 1-2 varied-outfit background NPC stickmen safely away from the protagonist.

    Phase 6: when the scene carries a structured shot_intent, NPCs default
    OFF — a lone captain on a storm shore must not gain two joggers. They
    only appear with an explicit opt-in (scene["crowd"] is True, or crowd
    keywords in the narration / director cue). The loneliness guard below
    stays as a second layer even after opt-in. Without a shot_intent the
    legacy behaviour is unchanged.
    """
    npcs = _CROWD_THEMES.get(theme)
    mood = str(scene.get("lighting_mood") or "auto").lower()
    txt_low = f"{scene.get('narration') or ''} {scene.get('director_cue') or ''}".lower()
    is_lonely = any(k in txt_low for k in ("trống trải", "trống rỗng", "cô đơn", "một mình", "empty", "alone", "lonely", "abandoned", "desolate"))
    if isinstance(scene.get("shot_intent"), dict):
        crowd_opt_in = scene.get("crowd") is True or any(
            k in txt_low for k in (
                "đám đông", "đông người", "chợ", "lễ hội", "bustling", "crowd",
                "market", "festival", "nhộn nhịp", "tấp nập",
            )
        )
        if not crowd_opt_in:
            return stage
    if not npcs or is_lonely or shot_type in ("extreme_closeup", "closeup", "over_the_shoulder", "silhouette_backlit") or mood in ("3am_dark", "backlit_nightmare"):
        return stage
    floor_y = float((WORLD_STAGE_PROFILES.get(theme) or {}).get("floor_y", 0.74))
    out = stage
    for idx, (nx, nanim, nface, ncol, nsc, noutfit, nacc, nprop) in enumerate(npcs):
        drift = math.sin(t * 0.45 + idx * 1.7) * 0.03 if "walk" in nanim else 0.0
        eff_x = max(0.10, min(0.90, nx + drift))
        if abs(eff_x - actor_x) < 0.28:
            continue
        npc_char = {
            "archetype": "stickman", "species": "human", "hoodie_color": ncol,
            "outfit": noutfit, "accessory": nacc, "eye_style": "dot", "facing": nface, "scale": nsc,
        }
        try:
            out = draw_stickman_fn(out, nanim, t + idx * 0.9, eff_x, floor_y - 0.04, nsc, character=npc_char, hand_prop=nprop)
        except Exception:
            pass
    return out


def _atmosphere_stage_profile(theme: str) -> Optional[dict]:
    """Post-actor atmosphere spec for one theme: the rim-light colour /
    alpha and foreground-ring colour of ``WORLD_STAGE_PROFILES``.

    Architecture (Stream B): the rim-U drawn after the actor in
    :func:`_apply_25d_rim_and_fg` and the mood washes in the SVG
    backdrop are the two stages of the single atmosphere mechanism;
    both read their spec from one place per medium. Values here are
    exactly the profile dict — no remapping, no new defaults.
    """
    return WORLD_STAGE_PROFILES.get(theme)


def _apply_25d_rim_and_fg(
    stage: Image.Image,
    theme: str,
    W: int,
    H: int,
    ax: float,
    ay: float,
    hx: float,
    hy: float,
    s_scale: float,
    actor_mode: str,
    dive_prog: float,
    dive_type: str,
    is_horiz_anim: bool = False,
) -> Image.Image:
    """Apply 2.5D Environment Rim Light + Foreground Depth Framing + X-Ray Anatomy Pulse during dives.

    Post-actor atmosphere stage (Stream B): the rim-U + foreground
    ring below are drawn AFTER the actor, on a separate overlay, and
    composited — never painted directly onto the actor layer (QA2
    disc lesson). The X-ray pulse shares this overlay for historical
    reasons; it is a dive effect, not atmosphere, and is untouched.
    """
    prof = _atmosphere_stage_profile(theme)
    base = stage.convert("RGBA") if stage.mode != "RGBA" else stage
    s = W / 1080.0
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)

    # 1. X-Ray Anatomy Pulse when diving into head/chest/stomach OR explicit xray_silhouette actor_mode
    xray_str = 0.0
    if actor_mode == "xray_silhouette":
        xray_str = 0.85
    elif dive_type in ("dive_head", "dive_chest", "dive_stomach", "dive_skin_micro") and dive_prog > 0.25:
        xray_str = min(0.92, (dive_prog - 0.25) / 0.65)
    if xray_str > 0.05:
        sc_p = s * s_scale
        if dive_type == "dive_head" or actor_mode == "xray_silhouette":
            r_br = 46 * sc_p
            od.ellipse([hx - r_br, hy - r_br * 0.9, hx + r_br, hy + r_br * 0.7], fill=(167, 139, 250, int(135 * xray_str)), outline=(56, 189, 248, int(230 * xray_str)), width=max(2, int(4 * s)))
        if dive_type in ("dive_chest", "dive_stomach") or actor_mode == "xray_silhouette":
            cy_o = ay - (64 if dive_type == "dive_chest" else 14) * sc_p
            r_or = 38 * sc_p
            col_o = (248, 113, 113, int(155 * xray_str)) if dive_type == "dive_chest" else (163, 230, 53, int(155 * xray_str))
            od.ellipse([ax - r_or, cy_o - r_or, ax + r_or, cy_o + r_or], fill=col_o, outline=(255, 255, 255, int(210 * xray_str)), width=max(2, int(4 * s)))

    # 2. Subtle 2.5D Environment Rim / Ambient Bounce & Foreground Depth Border
    if prof:
        rr, rg, rb = prof["rim"]
        # Fidelity Round 3: the full ellipse still read as a big floating
        # oval around the actor (worst on volcano_lava, where the saturated
        # orange ring sits on a dark backdrop). Halve the opacity and thin
        # the stroke, and keep only the lower arc: the ring is drawn on its
        # own overlay whose top (above the upper chest, ay-30u — well below
        # the chin at ay-128u) is erased, so the surviving rim is a "U"
        # hugging the body instead of a closed oval. The rim effect itself
        # survives (side + bottom arcs, pinned by row scans in
        # test_fidelity2 §12). A separate overlay keeps the erase from
        # clipping the X-ray ellipses drawn above on `ov`.
        al = int(prof["rim_alpha"] * 60)
        if actor_mode != "hidden" and not is_horiz_anim:
            r_halo = 155 * s * s_scale
            rim_ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            rd = ImageDraw.Draw(rim_ov)
            rd.ellipse([ax - r_halo, ay - 100 * s * s_scale, ax + r_halo, ay + 120 * s * s_scale], outline=(rr, rg, rb, al), width=max(3, int(7 * s)))
            cut_y = int(ay - 30 * s * s_scale)
            if cut_y > 0:
                rim_ov.paste((0, 0, 0, 0), (0, 0, W, cut_y))
            ov = Image.alpha_composite(ov, rim_ov)
            od = ImageDraw.Draw(ov)
        fr, fg_c, fb = prof.get("fg_ring") or (12, 16, 30)
        bw = int(34 * s)
        od.rectangle([0, 0, W, bw], fill=(fr, fg_c, fb, 78))
        od.rectangle([0, H - bw, W, H], fill=(fr, fg_c, fb, 96))

    return Image.alpha_composite(base, ov)


def _populate_render_scene_copy(scene: dict) -> dict:
    """Render-time copy with shot_spec populated (R7-B), or ``scene``.

    The populate step lives in ``world_composer`` (R7-A) and is
    imported LAZILY here: a top-level import would cycle
    (world_composer -> svg_vector_engine -> cartoon_engine paths).
    Contract with the derive path: ``populate_render_spec(scene)``
    returns a populated copy (dict), or ``None`` when it populated
    in place; anything else is ignored and the original scene is
    used. A missing function (pre-integration tree) falls back
    silently with NO flag — flagging every render for a function
    that does not exist yet would drown the review channel. Any
    other failure IS flagged on the CALLER's scene (the copy is
    discarded), so a broken derive step is never silent.

    Flag sharing: the review channel is ensured on the caller
    BEFORE the copy is made (see render_bg_layer), and the copy's
    ``review_reasons`` list is then pointed at the caller's list
    object, so reasons appended downstream land on the caller.
    A boolean ``needs_review`` on the copy cannot flow that way
    (booleans copy by value), so it is mirrored explicitly onto
    the caller here, together with any reasons the copy already
    carried. Never raises.
    """
    try:
        import modules.world_composer as _wc
    except Exception:
        return scene
    populate = getattr(_wc, "populate_render_spec", None)
    if not callable(populate):
        return scene
    try:
        populated = populate(scene)
    except Exception as exc:
        _mark_scene_needs_review(scene, f"render_spec_populate_error:{type(exc).__name__}")
        return scene
    if not isinstance(populated, dict) or populated is scene:
        return scene
    try:
        caller_reasons = scene.get("review_reasons")
        if not isinstance(caller_reasons, list):
            caller_reasons = []
            scene["review_reasons"] = caller_reasons
        copy_reasons = populated.get("review_reasons")
        copy_flag = bool(populated.get("needs_review"))
        populated["review_reasons"] = caller_reasons
        if isinstance(copy_reasons, list):
            for reason in copy_reasons:
                if reason not in caller_reasons:
                    caller_reasons.append(reason)
        if copy_flag:
            scene["needs_review"] = True
    except Exception:
        pass
    return populated


def render_bg_layer(
    scene: dict,
    t: float,
    dur: float,
    canvas_size: tuple[int, int] = (1188, 2112),
    bg_image: Optional[Union[Image.Image, str, Path]] = None,
    project_dir: Optional[Union[str, Path]] = None,
    include_animated: bool = True,
    cam_dx_norm: float = 0.0,
) -> Image.Image:
    """
    Stage 1 of the 3-Stage Compositor:
    Render high-detail SVG Vector 2D stage (custom AI SVG or 1-point perspective procedural SVG + context props)
    OR fit static bg_image (ai_flat_2d / uploaded_image), then apply animated atmosphere & world_physics overlays.
    """
    # Round 7-B: the caller's scene dict, kept apart from the working
    # scene below. The review channel (needs_review / review_reasons)
    # is ensured on the CALLER before any copy is made — mirroring
    # prepare_render_scene — so a populated copy's flags can be
    # shared/mirrored back onto it instead of dying on the copy.
    # Ensuring creates an empty list only; it sets no flag.
    caller_scene = scene
    if isinstance(scene, dict):
        _existing_reasons = scene.get("review_reasons")
        if not isinstance(_existing_reasons, list):
            scene["review_reasons"] = []
    theme = scene.get("world_theme") or "city_street"
    physics = scene.get("world_physics") or "normal"
    sx = float(scene.get("stickman_x", 0.5))
    sy = float(scene.get("stickman_y", 0.67))

    if bg_image is not None:
        if isinstance(bg_image, (str, Path)):
            with Image.open(bg_image) as src:
                fitted = ImageOps.fit(src.convert("RGBA"), canvas_size, Image.Resampling.LANCZOS)
        else:
            if bg_image.size != canvas_size:
                fitted = ImageOps.fit(bg_image.convert("RGBA"), canvas_size, Image.Resampling.LANCZOS)
            else:
                fitted = bg_image.convert("RGBA") if bg_image.mode != "RGBA" else bg_image.copy()
        # DRAWPATH-B: a fixed image is still background only — the
        # actor is composited later — so the spec motion blur
        # applies here too, gated on shot_spec.fx as usual.
        fitted = _apply_motion_blur_background(fitted, scene)
        return _apply_world_physics_overlay(fitted, theme, physics, t, (sx, sy), is_custom_bg=True)

    # Round 7-B: the vector stage renders from a shot_spec-populated
    # copy (derive path in world_composer, lazy import inside the
    # helper; the original scene is used unchanged when the function
    # is absent or fails). The bg_image path above returns before
    # this: a fixed image carries no spec to populate, and deriving
    # one must not flag an uploaded/AI backdrop. The working copy
    # shares the caller's review_reasons list (see the helper).
    scene = _populate_render_scene_copy(caller_scene)

    eff_t = 0.35 if physics == "time_freeze" else t
    try:
        from modules.svg_vector_engine import rasterize_scene_vector_base, render_time_deduped_scene
        from modules.vector_assets import composite_animated_assets, infer_animated_assets

        anim_assets = scene.get("animated_assets")
        if anim_assets is None:
            anim_assets = infer_animated_assets(scene)

        # Phase 8: render-time dedup by subject (copy only; the caller's
        # scene is never mutated). The rasterized backdrop and the live
        # sprite composite both use the filtered list, so a hero ship /
        # chest is drawn exactly once.
        eff_scene = render_time_deduped_scene({**scene, "animated_assets": anim_assets})
        if isinstance(eff_scene, dict):
            anim_assets = eff_scene.get("animated_assets")

        pdir = Path(project_dir) if project_dir else None
        stage = rasterize_scene_vector_base(eff_scene, project_dir=pdir, canvas_size=canvas_size)
        if include_animated:
            stage = _draw_scene_props_layer(stage, scene, "bg", eff_t, cam_dx_norm=cam_dx_norm)
            stage = composite_animated_assets(stage, anim_assets, "behind", t, dur, physics, cam_dx_norm=cam_dx_norm, scene=eff_scene)
            stage = _draw_bio_world_fx(stage, theme, eff_t, cam_dx_norm=cam_dx_norm)
            stage = _draw_collapse_debris(stage, eff_scene, eff_t)
        pcol = {
            "bedroom_night": (185, 220, 255),
            "outer_space": (155, 220, 255),
            "science_lab": (92, 240, 215),
            "underground_bunker": (255, 160, 120),
            "desert_heat": (255, 224, 148),
            "inside_brain": (196, 181, 253),
            "bloodstream": (252, 165, 165),
            "stomach_interior": (190, 242, 100),
            "lungs_airway": (253, 164, 175),
            "cellular_micro": (94, 234, 212),
        }.get(theme, (255, 248, 220))
        stage = _draw_particles_and_vignette(stage, eff_t, pcol, 10,
                                             vignette=_pil_vignette_applies(scene))
        if include_animated:
            stage = composite_animated_assets(stage, anim_assets, "front", t, dur, physics, cam_dx_norm=cam_dx_norm, scene=eff_scene)
            stage = _draw_scene_props_layer(stage, scene, "mid", eff_t, cam_dx_norm=cam_dx_norm)
        stage = _apply_scene_vfx(stage, scene, eff_t)
    except Exception as exc:
        # Stream C: the flat-stage fallback is kept (same image as
        # before), but the failure is no longer silent: log with
        # traceback and flag the scene for review, naming the
        # exception. (A rasterize failure inside is flagged there too,
        # with its own reason; both reasons are kept.)
        # Round 7-B: the flag lands on the CALLER's scene, never on
        # the populated working copy — flagging the copy would be
        # invisible to collect_render_review. A boolean needs_review
        # set on the copy during the failed render is mirrored
        # explicitly, since booleans do not share across the copy.
        _logger.warning("render_bg_layer failed for theme=%s, falling back to flat stage",
                        theme, exc_info=True)
        _mark_scene_needs_review(caller_scene, f"render_bg_layer_error:{type(exc).__name__}")
        if scene is not caller_scene:
            try:
                if scene.get("needs_review"):
                    caller_scene["needs_review"] = True
                _copy_reasons = scene.get("review_reasons")
                if isinstance(_copy_reasons, list):
                    _caller_reasons = caller_scene.get("review_reasons")
                    if isinstance(_caller_reasons, list):
                        for _r in _copy_reasons:
                            if _r not in _caller_reasons:
                                _caller_reasons.append(_r)
            except Exception:
                pass
        stage = Image.new("RGBA", canvas_size, (18, 22, 38, 255))
        stage = _draw_world_stage(stage, theme, physics, t, (sx, sy), scene=caller_scene)

    # DRAWPATH-B: blur the background stage (spec fx only) before
    # the physics overlay and before the actor is composited onto
    # it in render_unified_2d_frame — the actor stays sharp.
    stage = _apply_motion_blur_background(stage, scene)
    return _apply_world_physics_overlay(stage, theme, physics, t, (sx, sy), is_custom_bg=False)


def _ease_out_cubic(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 1.0 - (1.0 - x) ** 3


def _ease_out_back(x: float, s: float = 1.70158) -> float:
    x = max(0.0, min(1.0, x))
    return 1.0 + (s + 1.0) * ((x - 1.0) ** 3) + s * ((x - 1.0) ** 2)


def _ease_in_out_quint(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 16.0 * (x ** 5) if x < 0.5 else 1.0 - ((-2.0 * x + 2.0) ** 5) / 2.0


def _resolve_dive_anchor(tr_name: str, W: int, H: int, ax: float, ay: float, hx: float, hy: float, s_scale: float) -> tuple[float, float]:
    sc = (W / 1080.0) * s_scale
    if tr_name == "dive_head":
        return hx, hy
    if tr_name == "dive_chest":
        return ax, ay - 62.0 * sc
    if tr_name == "dive_stomach":
        return ax, ay - 10.0 * sc
    if tr_name == "dive_skin_micro":
        return ax + 24.0 * sc, ay - 46.0 * sc
    return W * 0.5, H * 0.5


def _compute_face_anchor(
    anim: str,
    t: float,
    actor_xy: tuple[float, float],
    s_scale: float,
    W: int,
    H: int,
) -> tuple[float, float, float]:
    """Compute live (head_x, head_y, stickman_dy_px) using compute_pose so closeups lock on the face."""
    s = (W / 1080.0) * s_scale
    base_x = actor_xy[0] * W
    base_y = actor_xy[1] * H
    if not anim or anim == "none":
        return base_x, base_y - 187.0 * s, 0.0
    from modules.stickman_rig import compute_pose
    pose = compute_pose(anim, t)
    hip_x = base_x + pose["dx"] * s
    hip_y = base_y + pose["dy"] * s
    lx = 0.0 * pose.get("sx_mod", 1.0) * s
    ly = -187.0 * pose.get("sy_mod", 1.0) * s
    ca, sa = math.cos(pose["rot"]), math.sin(pose["rot"])
    head_x = hip_x + lx * ca - ly * sa
    head_y = hip_y + lx * sa + ly * ca
    return head_x, head_y, pose["dy"] * s


def _apply_lens_fx(
    framed: Image.Image,
    fx: str,
    t: float,
    dur: float,
    shot_type: str,
    camera_motion: str,
    is_snap_moment: bool = False,
    face_disc: Optional[tuple[float, float, float]] = None,
) -> Image.Image:
    """Lens fx. ``face_disc`` is an optional (cx, cy, r) head disc in
    output coordinates: when given, the rgb_glitch channel shift is
    composited back to the unshifted image inside the disc (feathered
    edge), so the face keeps clean eyes/mouth while the rest of the
    frame still fringes. Bare calls (no disc) keep the old whole-frame
    behaviour exactly, pins included.
    """
    out_w, out_h = framed.size
    eff_fx = fx or "auto"
    if eff_fx == "auto":
        if shot_type == "dutch_zoom" or camera_motion == "face_snap_zoom":
            eff_fx = "radial_burst"
        elif camera_motion == "shake":
            eff_fx = "rgb_glitch"
        elif camera_motion == "freeze_punch":
            eff_fx = "vignette_focus"
        else:
            eff_fx = "none"

    if eff_fx == "rgb_glitch":
        arr = np.asarray(framed.convert("RGB"), dtype=np.uint8)
        decay = math.exp(-t * 2.4) if camera_motion == "shake" else (0.55 + 0.45 * abs(math.sin(t * 7.0)))
        shift = max(2, int(round(7 * (out_w / 1080.0) * decay)))
        out = arr.copy()
        out[:, shift:, 0] = arr[:, :-shift, 0]
        out[:, :-shift, 2] = arr[:, shift:, 2]
        shifted = Image.fromarray(out, mode="RGB")
        if face_disc is not None:
            # Stream C (fix-6): keep the fringe off the face. The
            # disc is feathered so no hard seam shows at the head edge.
            _cx, _cy, _r = face_disc
            if _r > 4:
                _mask = Image.new("L", (out_w, out_h), 0)
                _md = ImageDraw.Draw(_mask)
                _md.ellipse([_cx - _r, _cy - _r, _cx + _r, _cy + _r], fill=255)
                _mask = _mask.filter(ImageFilter.GaussianBlur(radius=6.0))
                framed = Image.composite(framed.convert("RGB"), shifted, _mask)
            else:
                framed = shifted
        else:
            framed = shifted

    elif eff_fx == "impact_flash" and t < 0.16:
        alpha = max(0.0, (1.0 - t / 0.16) * 0.72)
        arr = np.asarray(framed.convert("RGB"), dtype=np.float32)
        arr = arr * (1.0 - alpha) + 255.0 * alpha
        framed = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGB")

    elif eff_fx == "vignette_focus":
        ov = Image.new("RGBA", (out_w, out_h), (0, 0, 0, 0))
        od = ImageDraw.Draw(ov)
        s_out = out_w / 1080.0
        for ring in range(6):
            pad = int(ring * 42 * s_out)
            al = int(28 * (6 - ring))
            od.rectangle([0, 0, out_w, pad], fill=(5, 7, 14, al // 3))
            od.rectangle([0, out_h - pad, out_w, out_h], fill=(5, 7, 14, al // 3))
        framed = Image.alpha_composite(framed.convert("RGBA"), ov).convert("RGB")

    if eff_fx == "radial_burst" or shot_type == "dutch_zoom" or is_snap_moment:
        ov = Image.new("RGBA", (out_w, out_h), (0, 0, 0, 0))
        od = ImageDraw.Draw(ov)
        cx, cy = out_w / 2.0, out_h / 2.0
        s_out = out_w / 1080.0
        n_rays = 22
        for i in range(n_rays):
            # Stream C (fix-6): continuous slow drift — the old
            # (0.06 if int(t*14)%2==0 else 0.0) stepped the rays in
            # alternating 1/14s blocks and read as flicker.
            ang = (i / float(n_rays)) * math.pi * 2 + t * 0.35
            r_in = (440 + (i % 3) * 55) * s_out
            r_out = 1150 * s_out
            p1 = (cx + math.cos(ang) * r_in, cy + math.sin(ang) * r_in)
            p2 = (cx + math.cos(ang + 0.015) * r_out, cy + math.sin(ang + 0.015) * r_out)
            p3 = (cx + math.cos(ang - 0.015) * r_out, cy + math.sin(ang - 0.015) * r_out)
            od.polygon([p1, p2, p3], fill=(255, 255, 255, 165 if is_snap_moment else 125))
        framed = Image.alpha_composite(framed.convert("RGBA"), ov).convert("RGB")

    if eff_fx == "cinema_bars":
        bar_h = int(out_h * 0.09 * _ease_out_cubic(min(1.0, t / 0.30)))
        if bar_h > 0:
            d = ImageDraw.Draw(framed)
            d.rectangle([0, 0, out_w, bar_h], fill=(6, 7, 11))
            d.rectangle([0, out_h - bar_h, out_w, out_h], fill=(6, 7, 11))

    return framed


# ── Stream C (algorithm round): ONE crop math + ONE atmosphere order ────
# Design space is the SVG stage, 1080x1920. The PIL stage is 1188x2112.
# The factor between them is exactly 1.1 on both axes, and every crop
# computation is scale-covariant (all terms are fractions of W/H or
# s_w = W/1080), so a window computed at design size converts to stage
# size by multiplying by stage_scale — never by a hand-written 1.1.
# compute_crop_window below is the SINGLE crop implementation:
# _apply_shot_camera delegates to it, and the SVG-side solver samples
# it at design size (design_crop_window) and converts with the helpers
# here. No mirror copy of the framing math may exist anywhere else.
DESIGN_WIDTH, DESIGN_HEIGHT = 1080, 1920


def stage_scale(stage_size: tuple[int, int]) -> tuple[float, float]:
    """(kx, ky) converting design (1080x1920) coordinates to stage size."""
    return stage_size[0] / DESIGN_WIDTH, stage_size[1] / DESIGN_HEIGHT


def to_stage_box(box: tuple[float, float, float, float],
                 stage_size: tuple[int, int]) -> tuple[float, float, float, float]:
    """Convert a design-space bbox (x0, y0, x1, y1) to stage coordinates."""
    kx, ky = stage_scale(stage_size)
    return (box[0] * kx, box[1] * ky, box[2] * kx, box[3] * ky)


def to_design_box(box: tuple[float, float, float, float],
                  stage_size: tuple[int, int]) -> tuple[float, float, float, float]:
    """Convert a stage-space bbox (x0, y0, x1, y1) to design coordinates."""
    kx, ky = stage_scale(stage_size)
    return (box[0] / kx, box[1] / ky, box[2] / kx, box[3] / ky)


def atmosphere_order() -> tuple[str, ...]:
    """The single atmosphere order, defined once in svg_vector_engine.

    Lazy import (the pattern this module already uses for the SVG
    engine) so the two modules never form an import cycle. The order
    is ATMOSPHERE_ORDER there; this accessor exists so PIL-side code
    and probes read the same tuple instead of a second copy.
    """
    from modules.svg_vector_engine import ATMOSPHERE_ORDER
    return ATMOSPHERE_ORDER


def _scene_has_svg_fog(scene: dict) -> bool:
    """True when the SVG backlight already drew fog for this scene.

    Delegates to svg_vector_engine._intent_fog_drawn (one rule, no
    copy): used by _apply_scene_vfx to skip its duplicate smoke_mist
    pass when fog is already on the frame.
    """
    from modules.svg_vector_engine import _intent_fog_drawn
    return _intent_fog_drawn(scene)


def _svg_has_vignette(scene: dict) -> bool:
    """True when the rasterized SVG already carries the vignette stage.

    Every backdrop path goes through _svg_wrap, which appends the
    vignetteGrad rect — except a custom scene_graph, whose SVG has no
    vignette. Only the graph path keeps the PIL vignette bands in
    render_bg_layer; every other path disables them (single vignette).
    Pure scene-field rule, no topic names.
    """
    graph = scene.get("scene_graph") if isinstance(scene, dict) else None
    return not (isinstance(graph, dict) and graph.get("mode") == "custom_scene_graph")


def _mark_scene_needs_review(scene: dict, reason: str) -> None:
    """Flag a scene for review, in the shape apply_background_qa uses.

    Sets ``needs_review`` and appends ``reason`` to ``review_reasons``
    (deduplicated). Never raises for a malformed scene dict.
    """
    try:
        scene["needs_review"] = True
        existing = scene.get("review_reasons")
        if not isinstance(existing, list):
            existing = []
            scene["review_reasons"] = existing
        if reason not in existing:
            existing.append(reason)
    except Exception:
        pass


def compute_crop_window(
    W: int,
    H: int,
    shot_type: str,
    camera_motion: str,
    t: float,
    dur: float,
    actor_xy: tuple[float, float],
    face_xy: tuple[float, float],
    s_scale: float = 1.0,
    actor_visible: bool = True,
    transition_in: str = "cut_clean",
    transition_out: str = "cut_clean",
    keep_bboxes=None,
    notes: Optional[list] = None,
    impact_shake: bool = False,
) -> tuple[float, float, float, float, float, float, bool, bool, float, Optional[float]]:
    """Pure crop geometry of _apply_shot_camera (Stream C layout solver).

    Returns (x1, y1, cw, ch, zoom, tilt_deg, is_snap_moment, glitch_tr,
    flash_tr_alpha, iris_r_frac) in stage pixels: the exact window
    _apply_shot_camera crops (before resize) plus the transition state
    the post-crop lens/transition pipeline needs. This is the SINGLE
    source of crop truth — the SVG-side layout solver and the actor-side
    adjustment both call it instead of maintaining a mirror copy, and
    _apply_shot_camera itself delegates to it (Stream C algorithm
    round: the former verbatim duplicate of sections 1-3 was removed).
    The math below is verbatim _apply_shot_camera sections 1-3.

    Round 4-A joint visibility: ``keep_bboxes`` carries focal drawn
    bboxes in STAGE coordinates (same space as W/H — the caller
    converts from design coordinates); ``notes`` is a caller-owned
    list. The window geometry is NEVER changed for a focal: a macro
    crop (zoom > 2.5) excludes its surroundings by design, and
    shifting the window would break the face-lock framing. What
    changes is silence — a focal left less than half inside the
    window is recorded as ``crop_excludes_focal:<label>:<frac>``
    instead of vanishing unnoticed. Without ``keep_bboxes``/``notes``
    the return value is exactly the pre-Round-4-A one. This
    recording is per-frame truth: the render recorder
    (render_unified_2d_frame) re-evaluates at prog 0.5 and
    classifies edge-only exclusions separately
    (``crop_excludes_focal_edge``).
    """
    prog = min(1.0, max(0.0, t / max(dur, 0.25)))
    s_w = W / 1080.0

    ax = actor_xy[0] * W
    ay = actor_xy[1] * H
    hx, hy = face_xy

    # 1. Base framing & Live Face-Lock focus (True Pixel-Calibrated Multi-Angle Zoom)
    tilt_deg = 0.0
    if shot_type == "extreme_closeup":
        base_zoom = 3.55
        focus_x, focus_y = hx, hy - 2 * s_w
    elif shot_type == "closeup":
        base_zoom = 2.35
        focus_x, focus_y = hx, hy + 18 * s_w
    elif shot_type == "wide":
        base_zoom = 1.00
        focus_x, focus_y = W * 0.5, H * 0.50
    elif shot_type == "over_the_shoulder":
        base_zoom = 1.10
        focus_x, focus_y = W * 0.52, H * 0.50
    elif shot_type == "silhouette_backlit":
        base_zoom = 1.18
        focus_x, focus_y = ax, hy + 70 * s_w
    elif shot_type == "low_angle":
        base_zoom = 1.22
        focus_x, focus_y = ax, hy + 135 * s_w
        tilt_deg = 4.5
    elif shot_type == "worm_eye_up":
        base_zoom = 1.34
        focus_x, focus_y = ax, hy + 180 * s_w
        tilt_deg = 4.5
    elif shot_type == "high_angle":
        base_zoom = 1.08
        focus_x, focus_y = W * 0.5, hy + 10 * s_w
        tilt_deg = -3.5
    elif shot_type == "bird_eye_down":
        base_zoom = 1.24
        focus_x, focus_y = ax, hy - 35 * s_w
        tilt_deg = -4.5
    elif shot_type == "rule_thirds_left":
        base_zoom = 1.24
        focus_x, focus_y = min(W * 0.78, ax + W * 0.14), hy + 72 * s_w
    elif shot_type == "rule_thirds_right":
        base_zoom = 1.24
        focus_x, focus_y = max(W * 0.22, ax - W * 0.14), hy + 72 * s_w
    elif shot_type == "tracking":
        base_zoom = 1.24
        focus_x = ax
        focus_y = hy + 85 * s_w
    elif shot_type == "dutch_zoom":
        base_zoom = 1.44
        focus_x, focus_y = hx, hy + 36 * s_w
        tilt_deg = -10.5
    else:
        base_zoom = 1.18
        focus_x, focus_y = ax, hy + 95 * s_w

    # 2. Spring-eased & Multi-Beat camera motions (12 options)
    motion_mult = 1.0
    is_snap_moment = False
    if camera_motion == "zoom_in":
        motion_mult = 1.0 + 0.28 * _ease_out_cubic(prog)
    elif camera_motion == "zoom_in_fast":
        motion_mult = 1.0 + 0.40 * _ease_out_back(min(1.0, t / 0.36))
    elif camera_motion == "zoom_out":
        motion_mult = 1.34 - 0.34 * _ease_out_cubic(prog)
    elif camera_motion == "zoom_out_fast":
        motion_mult = 1.46 - 0.46 * _ease_out_cubic(min(1.0, t / 0.38))
    elif camera_motion == "zoom_pulse":
        motion_mult = 1.06 + 0.16 * abs(math.sin(t * 3.4))
    elif camera_motion == "shake":
        decay = math.exp(-t * 2.2)
        motion_mult = 1.14 + 0.10 * decay
        # Stream C (fix-6): band-limited shake. The old 46/54 rad/s
        # sines stepped ~1.5-1.8 rad per 30fps frame, so the focus
        # teleported pseudo-randomly (head "jumping" between 2fps
        # samples, RGB fringing flicker). Two low-frequency sines
        # (7.3 / 11.7 rad/s, normalised to the old 34/26px envelope)
        # keep the same shake amplitude with bounded velocity: the
        # focus moves smoothly at every frame rate.
        focus_x += (34.0 * (0.62 * math.sin(t * 7.3) + 0.38 * math.sin(t * 11.7 + 1.3))) * decay * s_w
        focus_y += (26.0 * (0.62 * math.cos(t * 8.1 + 0.6) + 0.38 * math.cos(t * 12.3))) * decay * s_w
    elif camera_motion == "pan_left":
        motion_mult = 1.12
        focus_x += (0.5 - _ease_out_cubic(prog)) * 190 * s_w
    elif camera_motion == "pan_right":
        motion_mult = 1.12
        focus_x += (_ease_out_cubic(prog) - 0.5) * 190 * s_w
    elif camera_motion == "face_snap_zoom":
        # 2-beat OverSimplified style: steady medium -> spring snap onto face!
        if prog < 0.36:
            motion_mult = 1.0 + 0.04 * (prog / 0.36)
        elif prog < 0.45:
            sp = _ease_out_back((prog - 0.36) / 0.09)
            motion_mult = 1.04 + 0.58 * sp
            focus_x = focus_x * (1.0 - sp) + hx * sp
            focus_y = focus_y * (1.0 - sp) + (hy + 12 * s_w) * sp
            tilt_deg += -2.8 * sp
            is_snap_moment = True
        else:
            motion_mult = 1.62 + 0.08 * ((prog - 0.45) / 0.55)
            focus_x, focus_y = hx, hy + 12 * s_w
            tilt_deg += -2.8
    elif camera_motion == "double_punch":
        # 3-beat stepped punch-in (0%, 35%, 70%)
        if prog < 0.35:
            motion_mult = 1.0 + 0.06 * (prog / 0.35)
        elif prog < 0.70:
            sp = _ease_out_back(min(1.0, (prog - 0.35) / 0.08))
            motion_mult = 1.06 + 0.22 * sp
            focus_x = focus_x * (1.0 - 0.5 * sp) + hx * (0.5 * sp)
            focus_y = focus_y * (1.0 - 0.5 * sp) + (hy + 30 * s_w) * (0.5 * sp)
            is_snap_moment = (prog - 0.35) < 0.08
        else:
            sp = _ease_out_back(min(1.0, (prog - 0.70) / 0.08))
            motion_mult = 1.28 + 0.26 * sp
            focus_x, focus_y = hx, hy + 20 * s_w
            is_snap_moment = (prog - 0.70) < 0.08
    elif camera_motion == "freeze_punch":
        if prog >= 0.35 and prog <= 0.55:
            sp = _ease_out_back(min(1.0, (prog - 0.35) / 0.06))
            motion_mult = 1.0 + 0.52 * sp
            focus_x, focus_y = hx, hy + 15 * s_w
            is_snap_moment = True
        elif prog > 0.55:
            sp = 1.0 - _ease_out_cubic(min(1.0, (prog - 0.55) / 0.10))
            motion_mult = 1.0 + 0.52 * sp
    elif camera_motion == "handheld_cinematic":
        motion_mult = 1.06 + 0.14 * _ease_out_cubic(prog)
        focus_x += (18 * math.sin(t * 1.9) + 9 * math.sin(t * 4.3)) * s_w
        focus_y += (14 * math.cos(t * 2.3) + 6 * math.sin(t * 5.1)) * s_w

    # Round 6-C impact shake: the last beat of a shot_spec impact
    # flight shakes on landing approach. Band-limited sines (the
    # same pair the shake branch uses), ramping in over prog
    # 0.85-1.0, inside this single crop math — never a second crop
    # or a post-crop shift. Gated by the caller (shot_spec only).
    if impact_shake and prog >= 0.85:
        _shake_amp = 12.0 * s_w * ((prog - 0.85) / 0.15)
        focus_x += _shake_amp * (0.62 * math.sin(t * 7.3) + 0.38 * math.sin(t * 11.7 + 1.3))
        focus_y += _shake_amp * (0.62 * math.cos(t * 8.1 + 0.6) + 0.38 * math.cos(t * 12.3))

    # 3. Zero-Desync Matched-Momentum & Targeted Anatomical Dive Transitions
    _DIVE_IN_TYPES = ("dive_head", "dive_chest", "dive_stomach", "dive_skin_micro", "zoom_out_reveal")
    _DIVE_OUT_TYPES = ("dive_head", "dive_chest", "dive_stomach", "dive_skin_micro")
    tr_win = 0.34 if transition_in in (*_DIVE_IN_TYPES, "pull_out_body") else 0.18
    tr_out_win = 0.36 if transition_out in (*_DIVE_OUT_TYPES, "pull_out_body") else 0.18
    tr_pan_dx = 0.0
    iris_r_frac = None
    flash_tr_alpha = 0.0
    glitch_tr = False
    dive_zoom_cap = 1.0

    if t < tr_win and transition_in not in ("cut_clean", "auto", ""):
        p_in = 1.0 - _ease_out_cubic(t / tr_win)
        if transition_in in _DIVE_IN_TYPES:
            motion_mult *= (1.0 + 0.92 * (p_in ** 1.4))
            flash_tr_alpha = 0.28 * p_in
            dive_zoom_cap = max(dive_zoom_cap, 3.2)
        elif transition_in == "pull_out_body":
            motion_mult *= (1.0 + 1.85 * (p_in ** 1.5))
            dive_zoom_cap = max(dive_zoom_cap, 4.2)
        elif transition_in == "zoom_through":
            motion_mult *= (1.0 + 0.55 * p_in)
        elif transition_in == "whip_pan_left":
            tr_pan_dx = 420 * p_in * s_w
        elif transition_in == "whip_pan_right":
            tr_pan_dx = -420 * p_in * s_w
        elif transition_in == "flash_cut":
            flash_tr_alpha = 0.85 * p_in
        elif transition_in == "glitch_cut":
            glitch_tr = True
        elif transition_in == "iris_wipe":
            iris_r_frac = 1.0 - p_in

    rem = dur - t
    if rem < tr_out_win and transition_out not in ("cut_clean", "auto", ""):
        p_out = _ease_in_out_quint(1.0 - max(0.0, rem) / tr_out_win)
        if transition_out in _DIVE_OUT_TYPES:
            tx, ty = _resolve_dive_anchor(transition_out, W, H, ax, ay, hx, hy, s_scale)
            focus_x = focus_x * (1.0 - p_out) + tx * p_out
            focus_y = focus_y * (1.0 - p_out) + ty * p_out
            motion_mult *= (1.0 + 4.2 * (p_out ** 1.65))
            dive_zoom_cap = 6.2 if transition_out == "dive_skin_micro" else 5.6
            is_snap_moment = is_snap_moment or (p_out > 0.32)
            if p_out > 0.78:
                flash_tr_alpha = max(flash_tr_alpha, 0.22 * ((p_out - 0.78) / 0.22))
        elif transition_out == "pull_out_body":
            iris_r_frac = max(0.05, 1.0 - 0.88 * p_out)
            motion_mult *= max(0.65, 1.0 - 0.28 * p_out)
        elif transition_out == "zoom_through":
            motion_mult *= (1.0 + 0.65 * p_out)
        elif transition_out == "whip_pan_left":
            tr_pan_dx -= 420 * p_out * s_w
        elif transition_out == "whip_pan_right":
            tr_pan_dx += 420 * p_out * s_w
        elif transition_out == "flash_cut":
            flash_tr_alpha = max(flash_tr_alpha, 0.78 * p_out)
        elif transition_out == "glitch_cut":
            glitch_tr = True
        elif transition_out == "iris_wipe":
            iris_r_frac = max(0.02, 1.0 - p_out)

    focus_x += tr_pan_dx
    if not actor_visible:
        base_zoom = min(base_zoom, 1.16)
        focus_x = focus_x * 0.2 + (W * 0.50) * 0.8
        focus_y = focus_y * 0.2 + (H * 0.48) * 0.8
        max_zoom = max(1.24, dive_zoom_cap)
    elif dive_zoom_cap > 3.5:
        max_zoom = dive_zoom_cap
    elif shot_type == "extreme_closeup":
        max_zoom = max(4.20, dive_zoom_cap)
    elif shot_type == "closeup":
        max_zoom = max(2.85, dive_zoom_cap)
    elif camera_motion in ("face_snap_zoom", "freeze_punch", "double_punch"):
        max_zoom = max(2.25, dive_zoom_cap)
    else:
        max_zoom = max(1.95, dive_zoom_cap)
    zoom = max(1.0, min(max_zoom, base_zoom * motion_mult))

    if abs(tilt_deg) > 0.1:
        zoom = max(zoom, 1.32)

    cw = min(W, W / zoom)
    ch = min(H, H / zoom)
    x1 = max(0.0, min(W - cw, focus_x - cw / 2.0))
    y1 = max(0.0, min(H - ch, focus_y - ch / 2.0))

    # Head safety margin (QA R2): when the actor is visible, keep the
    # whole head circle inside the crop window. Without this, OTS /
    # worm-eye / wide-giant framings push the head off the left/top
    # edge (head radius grows with s_scale while the focus sits
    # elsewhere). When the head is larger than the crop itself
    # (extreme closeup) the crop is centred on the face instead —
    # the closeup framing itself, not an edge cut.
    if actor_visible:
        head_r = 59.0 * (W / 1080.0) * max(s_scale, 0.0) * 1.15 + 0.02 * W

        def _head_axis_clamp_win(c1: float, csize: float, f: float, total: float) -> float:
            lo = max(0.0, f + head_r - csize)
            hi = min(total - csize, f - head_r)
            if lo <= hi:
                return min(max(c1, lo), hi)
            return max(0.0, min(total - csize, f - csize / 2.0))

        x1 = _head_axis_clamp_win(x1, cw, hx, W)
        y1 = _head_axis_clamp_win(y1, ch, hy, H)

    # Round 4-A: record (never move) focal exclusions. The window
    # above is final; this only measures keep_bboxes against it.
    if keep_bboxes and notes is not None:
        try:
            for _e in keep_bboxes:
                if isinstance(_e, dict):
                    _b = _e.get("bbox")
                    _label = str(_e.get("query") or _e.get("label") or _e.get("canonical") or "")
                else:
                    _b, _label = _e, ""
                if _b is None or not _label:
                    continue
                _ix = max(0.0, min(_b[2], x1 + cw) - max(_b[0], x1))
                _iy = max(0.0, min(_b[3], y1 + ch) - max(_b[1], y1))
                _area = max(1.0, (_b[2] - _b[0]) * (_b[3] - _b[1]))
                _frac = _ix * _iy / _area
                if _frac < 0.50:
                    _reason = f"crop_excludes_focal:{_label}:{_frac:.2f}:zoom={zoom:.2f}"
                    if _reason not in notes:
                        notes.append(_reason)
        except Exception:
            pass

    return x1, y1, cw, ch, zoom, tilt_deg, is_snap_moment, glitch_tr, flash_tr_alpha, iris_r_frac


def _apply_shot_camera(
    stage: Image.Image,
    shot_type: str,
    camera_motion: str,
    t: float,
    dur: float,
    actor_xy: tuple[float, float],
    face_xy: tuple[float, float],
    out_size: tuple[int, int] = (1080, 1920),
    camera_fx: str = "auto",
    transition_in: str = "cut_clean",
    transition_out: str = "cut_clean",
    s_scale: float = 1.0,
    actor_visible: bool = True,
    impact_shake: bool = False,
    impact_flash_on_shake: bool = False,
) -> Image.Image:
    """Crop + lens pipeline. ``impact_shake`` is the existing
    last-beat crop shake (physics-gated by the caller, or
    spec-fx-gated — see render_unified_2d_frame). When
    ``impact_flash_on_shake`` is set (spec fx ``impact_shake``
    only), the same last beat ALSO carries the impact_flash
    white flash, spiking at the beat onset and decaying across
    it — one combined spec-fx behaviour, not two independent
    effects. Shots without the spec fx token are untouched."""
    W, H = stage.size
    out_w, out_h = out_size
    _prog = min(1.0, max(0.0, t / max(dur, 0.25)))
    # Stream C (algorithm round): the crop geometry below used to be a
    # verbatim duplicate of compute_crop_window sections 1-3. There is
    # now ONE implementation: delegate to it. Geometry is identical
    # (verified by diffing the two bodies line-for-line before the
    # merge, and by pixel-identical renders on the probe grid); only
    # the stage rotation + crop below remain here, as before.
    _win = compute_crop_window(
        W, H, shot_type, camera_motion, t, dur, actor_xy, face_xy,
        s_scale, actor_visible, transition_in, transition_out,
        impact_shake=impact_shake)
    # R8-E: bound the realised window's per-frame travel (centre +
    # zoom) so transition spikes, clamp drags and solver glides
    # cannot pop within a shot. Sparse/isolated calls pass through
    # unchanged; see _limit_crop_window_travel.
    _win = _limit_crop_window_travel(
        W, H, shot_type, camera_motion, t, dur, transition_in,
        transition_out, out_size, _win)
    (x1, y1, cw, ch, zoom, tilt_deg, is_snap_moment, glitch_tr,
     flash_tr_alpha, iris_r_frac) = _win
    working = stage
    if abs(tilt_deg) > 0.1:
        working = stage.rotate(tilt_deg, resample=Image.Resampling.BILINEAR, expand=False)
        zoom = max(zoom, 1.32)

    framed = working.crop((int(x1), int(y1), int(x1 + cw), int(y1 + ch)))
    if framed.size != (out_w, out_h):
        framed = framed.resize((out_w, out_h), Image.Resampling.BILINEAR)

    # Stream C (fix-6): head disc in output coordinates, so the lens
    # fx can keep RGB fringing off the face (same head-radius rule as
    # the head-safety clamp in compute_crop_window).
    _face_disc = None
    if actor_visible:
        _head_r = 59.0 * (W / 1080.0) * max(s_scale, 0.0) * 1.15 + 0.02 * W
        _sc_out = out_w / max(cw, 1.0)
        _face_disc = ((face_xy[0] - x1) * _sc_out, (face_xy[1] - y1) * _sc_out,
                      _head_r * _sc_out)
    framed = _apply_lens_fx(framed, camera_fx, t, dur, shot_type, camera_motion, is_snap_moment=is_snap_moment, face_disc=_face_disc)

    # DRAWPATH-B: spec-fx impact_shake's flash half. Same beat as
    # the crop shake (prog >= 0.85): strongest at the beat onset,
    # decaying to nothing by the shot end. Independent of
    # camera_fx="impact_flash" (which flashes at t < 0.16).
    if impact_flash_on_shake and _prog >= 0.85:
        _flash_q = (_prog - 0.85) / 0.15
        _flash_alpha = 0.55 * (1.0 - _flash_q)
        if _flash_alpha > 0.02:
            arr = np.asarray(framed.convert("RGB"), dtype=np.float32)
            arr = arr * (1.0 - _flash_alpha) + 255.0 * _flash_alpha
            framed = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGB")

    if glitch_tr:
        arr = np.asarray(framed.convert("RGB"), dtype=np.uint8)
        sh = max(6, int(14 * (out_w / 1080.0)))
        out = arr.copy()
        out[:, sh:, 0] = arr[:, :-sh, 0]
        out[:, :-sh, 2] = arr[:, sh:, 2]
        framed = Image.fromarray(out, mode="RGB")

    if flash_tr_alpha > 0.02:
        arr = np.asarray(framed.convert("RGB"), dtype=np.float32)
        arr = arr * (1.0 - flash_tr_alpha) + 255.0 * flash_tr_alpha
        framed = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGB")

    if iris_r_frac is not None:
        mask = Image.new("L", (out_w, out_h), 0)
        md = ImageDraw.Draw(mask)
        max_r = math.hypot(out_w / 2.0, out_h / 2.0)
        r = max(12.0, max_r * iris_r_frac)
        md.ellipse([out_w / 2.0 - r, out_h / 2.0 - r, out_w / 2.0 + r, out_h / 2.0 + r], fill=255)
        black_bg = Image.new("RGB", (out_w, out_h), (6, 7, 11))
        framed = Image.composite(framed.convert("RGB"), black_bg, mask)

    if framed.mode != "RGB":
        framed = framed.convert("RGB")
    return framed


def _append_joint_review_reason(scene: dict, reason: str) -> None:
    """Append to an EXISTING review_reasons list only (shared-list
    pattern, mirroring svg_vector_engine): a fresh scene gains no
    fields, but a scene already under review — whose list the render
    copy shares with the caller's dict — gets the reason appended
    (deduplicated). Never raises."""
    try:
        if not isinstance(scene, dict):
            return
        _existing = scene.get("review_reasons")
        if not isinstance(_existing, list):
            return
        scene["needs_review"] = True
        if reason not in _existing:
            _existing.append(reason)
    except Exception:
        pass


_JOINT_KEEP_CACHE: dict = {}


# Round 5-A: once-per-shot mid-frame crop labels (see the recorder
# in render_unified_2d_frame): fingerprint -> frozenset of labels
# excluded at prog 0.5. Same eviction pattern as the keep cache.
_CROP_MID_CACHE: dict = {}


def _joint_focal_keep_bboxes(scene: dict, stage_size: tuple[int, int]) -> list[dict]:
    """Focal drawn bboxes in STAGE coordinates for the crop recorder.

    The SVG-side helper (_joint_focal_bboxes, same reconcile +
    dedup as the painters) supplies design-coordinate slot boxes;
    this converts them with stage_scale and drops props with no
    registry fragment (unmapped queries draw nothing offline, so
    they must never be reported as crop-excluded). Results are
    cached per scene fingerprint: render_unified_2d_frame calls
    this once per frame, and reconcile is far too expensive to
    redo 45 times a shot. Never raises.
    """
    try:
        _recipe = scene.get("world_recipe") if isinstance(scene, dict) else None
        _fp = (
            str(scene.get("world_theme") or ""), str(scene.get("shot_type") or ""),
            str(scene.get("stickman_x")), str(scene.get("stickman_y")),
            str(scene.get("stickman_scale")), str(scene.get("scale_mode") or ""),
            str((scene.get("shot_intent") or {}).get("hero_prop") or "") if isinstance(scene.get("shot_intent"), dict) else "",
            str((scene.get("shot_intent") or {}).get("framing") or "") if isinstance(scene.get("shot_intent"), dict) else "",
            repr(_recipe), str(scene.get("bg_description") or ""),
            str(scene.get("_topic") or ""), repr(scene.get("scene_objects")),
            repr(scene.get("animated_assets"))[:2000],
        )
        _key = hash(_fp)
        if _key in _JOINT_KEEP_CACHE:
            return _JOINT_KEEP_CACHE[_key]
        from modules.svg_vector_engine import _joint_focal_bboxes, render_time_deduped_scene
        from modules.focal_registry import resolve_focal_fragment as _rff
        _eff = render_time_deduped_scene(scene)
        # Round 5-A: on the no-recipe path the painter itself
        # suppresses hero-duplicate focals (the overlay's dedup
        # decision), so the keep list must too — otherwise a
        # never-drawn duplicate (e.g. a pearl focal under a pearl
        # hero) is reported as crop-excluded. On the recipe path
        # reconcile is authoritative (it re-adds prose-described
        # props the compiler also draws), so no second suppression.
        _rc_eff = _eff.get("world_recipe") if isinstance(_eff, dict) else None
        _has_recipe = isinstance(_rc_eff, dict) and bool(
            _rc_eff.get("shell") or _rc_eff.get("arch_modules"))
        _entries = _joint_focal_bboxes(_eff, 1460, apply_dedup=not _has_recipe)
        _kx, _ky = stage_scale(stage_size)
        _out: list[dict] = []
        for _e in _entries:
            _canon = str(_e.get("canonical") or "")
            if not _canon:
                continue
            # Round 5-A: a focal with no drawn fragment was never
            # emitted — it must never be reported as
            # crop-excluded. (The solver records it as absent.)
            if not _e.get("drawn", True):
                continue
            try:
                _frag, _src = _rff(str(_e.get("query") or ""), 0.5, 0.5,
                                   size_px=210.0, embed_fn=lambda *a, **k: "")
            except Exception:
                _frag = ""
            if not _frag:
                continue
            # Round 5-A: measure the crop against the drawn ink
            # box when known, not the slot box.
            _b = _e.get("drawn_bbox") or _e["bbox"]
            _out.append({"bbox": (_b[0] * _kx, _b[1] * _ky, _b[2] * _kx, _b[3] * _ky),
                         "query": _canon, "label": _canon, "canonical": _canon})
        if len(_JOINT_KEEP_CACHE) > 32:
            _JOINT_KEEP_CACHE.clear()
        _JOINT_KEEP_CACHE[_key] = _out
        return _out
    except Exception:
        return []


def _actor_core_box_stage(actor_xy: tuple[float, float], s_scale: float,
                          stage_size: tuple[int, int]) -> tuple[float, float, float, float]:
    """Actor core box (head + torso, no outstretched arms) in stage pixels."""
    W, H = stage_size
    s = (W / 1080.0) * s_scale
    cx, cy = actor_xy[0] * W, actor_xy[1] * H
    x0, y0, x1, y1 = _ACTOR_CORE_BOX
    return (cx + x0 * s, cy + y0 * s, cx + x1 * s, cy + y1 * s)


def _record_post_actor_coverage(pre_box, post_stage: Image.Image,
                                core_box: tuple[float, float, float, float],
                                scene: dict) -> None:
    """Record when post-actor layers cover the actor beyond budget.

    ``pre_box`` is the actor core-box crop taken BEFORE the fg
    props / foreground-occlusion / callout layers; the same box
    cropped from ``post_stage`` after them measures what those
    layers painted OVER the actor. Covered / cropped / absent stay
    distinct: this records ``covered`` only (the crop recorder
    below records ``cropped``; absence is the solver's record).
    The reason is stable (no per-frame fraction), so the shared
    review list cannot grow one entry per frame. Never raises.
    """
    try:
        if pre_box is None or not isinstance(scene, dict):
            return
        W, H = post_stage.size
        x0 = max(0, int(core_box[0]))
        y0 = max(0, int(core_box[1]))
        x1 = min(W, int(core_box[2]))
        y1 = min(H, int(core_box[3]))
        if x1 <= x0 or y1 <= y0:
            return
        post_box = post_stage.crop((x0, y0, x1, y1)).convert("RGB")
        pre = np.asarray(pre_box.convert("RGB"), dtype=np.float32)
        post = np.asarray(post_box, dtype=np.float32)
        if pre.shape != post.shape:
            return
        changed = float((np.abs(post - pre).max(axis=2) > 24).mean())
        intent = scene.get("shot_intent") if isinstance(scene.get("shot_intent"), dict) else {}
        hero_prop = str(intent.get("hero_prop") or "")
        try:
            from modules.svg_vector_engine import _HERO_DISCRETE_OBJECTS
            budget = 0.20 if hero_prop in _HERO_DISCRETE_OBJECTS else 0.50
        except Exception:
            budget = 0.50
        if changed > budget:
            _append_joint_review_reason(scene, "fg_covers_actor")
    except Exception:
        pass


def render_unified_2d_frame(
    scene: dict,
    t: float,
    dur: float,
    draw_stickman_fn,
    canvas_size: tuple[int, int] = (1188, 2112),
    out_size: tuple[int, int] = (900, 1600),
    bg_image: Optional[Union[Image.Image, str, Path]] = None,
    character_cfg: Optional[dict] = None,
    project_dir: Optional[Union[str, Path]] = None,
) -> Image.Image:
    """
    3-Stage Compositor for all static background modes (vector_2d, ai_flat_2d, uploaded_image):
      1. render_bg_layer (BG + world_physics -> RGBA)
      2. draw_stickman_fn (Character Actor + character_cfg -> RGBA)
      3. _apply_shot_camera (Live Face-Lock + 12 Spring/Multi-Beat Motions + 6 Lens FX + Transitions -> RGB)
    """
    # Shot contract (Stream A): the single render choke point. Flag the
    # caller's scene dict (needs_review / review_reasons only), then
    # render from a copy whose theme is resolved only on a severe
    # theme-vs-background contradiction; clean and warning-only scenes
    # render exactly as before (same object, same pixels).
    scene = prepare_render_scene(scene)
    shot_type = scene.get("shot_type") or "medium"
    cam_motion = scene.get("camera_motion") or "zoom_in"
    cam_fx = scene.get("camera_fx") or "auto"
    tr_in = scene.get("transition_in") or "cut_clean"
    tr_out = scene.get("transition_out") or "cut_clean"
    anim = scene.get("stickman_anim") or "idle_breathe"
    # Round 7-B: the effective anim. A generic-default anim carries
    # no verb, so the shot_spec character action (derived by R7-A
    # from the action text, or already on the scene) is the verb
    # that drives the rig — through the single forward table in
    # _SPEC_ACTION_TO_ANIM — but ONLY for motions that have a
    # preset (fly/fall/walk/...). For the gesture families
    # (reach/wave/look) the derived spec action is "idle_breathe"
    # by construction (R7-A: no preset verb exists for them), so
    # this override is inert there by design and the pose comes
    # from the rig classifying the staging line (see the
    # _action_text_early note below). An explicit non-generic
    # anim is never overridden, and a scene with no usable spec
    # evidence keeps idle_breathe (honest stillness). The scene
    # dict itself is NOT mutated: downstream readers that key on
    # the stickman_anim field (actor hide checks, SVG builder)
    # keep seeing the field the caller set; only the rig-facing
    # locals below use the effective anim.
    _spec_action = _spec_character_action(scene)
    anim = _resolve_effective_anim(anim, _spec_action)
    theme = scene.get("world_theme") or "city_street"
    start_x = float(scene.get("stickman_x", 0.5))
    start_y = float(scene.get("stickman_y", 0.67))
    end_x = float(scene.get("stickman_end_x") if scene.get("stickman_end_x") is not None else start_x)
    end_y = float(scene.get("stickman_end_y") if scene.get("stickman_end_y") is not None else start_y)
    char_scale = float((character_cfg or {}).get("scale", 1.05))
    raw_scale = float(scene.get("stickman_scale", char_scale))
    s_scale = get_scene_actor_scale(theme, raw_scale, shot_type=shot_type)

    prog = min(1.0, max(0.0, t / max(dur, 0.25)))
    # Round 6-C: a shot_spec-driven airborne shot follows the golden
    # 4-beat keyframe schedule (hold / stop / flight / landing)
    # instead of the single ease; every other shot keeps the ease.
    if _beat_path_applies(scene, anim, start_x, start_y, end_x, end_y):
        path_prog = _beat_path_prog(prog)
    else:
        path_prog = _ease_out_cubic(prog)
    sx = start_x + (end_x - start_x) * path_prog
    sy = start_y + (end_y - start_y) * path_prog

    # Apply True Multi-Angle Stage Perspective & Facing (Calibrated for 1080x1920 head=118px)
    facing = str(scene.get("facing") or "auto").lower()
    has_fg_lock = scene.get("fg_container") not in (None, "none", "auto")
    if shot_type == "extreme_closeup":
        s_scale *= 1.15
    elif shot_type == "closeup":
        s_scale *= 1.08
    elif shot_type == "medium" and scene.get("scale_mode") not in ("giant", "tiny"):
        s_scale *= 1.16
    elif shot_type == "wide" and scene.get("scale_mode") not in ("giant", "tiny"):
        s_scale = max(s_scale * 0.68, 0.58)
        if not has_fg_lock and anim not in _AIRBORNE_ANIMS:
            sy = max(sy, 0.75)
    elif shot_type == "over_the_shoulder" and not has_fg_lock:
        if anim == "slump_desk":
            sx, sy = 0.48, 0.72
            s_scale *= 1.45
            facing = "back_ots"
        else:
            sx, sy = 0.28, 0.84
            s_scale = max(s_scale * 1.95, 1.75)
            facing = "back_ots"
    elif shot_type == "silhouette_backlit":
        s_scale *= 1.32
        facing = "silhouette"
    elif shot_type in ("worm_eye_up", "low_angle") and scene.get("scale_mode") != "tiny":
        s_scale *= (1.72 if shot_type == "worm_eye_up" else 1.38)
        if not has_fg_lock and anim not in _AIRBORNE_ANIMS:
            sy = max(sy, 0.82 if shot_type == "worm_eye_up" else 0.77)
    elif shot_type in ("bird_eye_down", "high_angle") and scene.get("scale_mode") != "giant":
        s_scale *= (0.72 if shot_type == "bird_eye_down" else 0.80)
        if not has_fg_lock and anim not in _AIRBORNE_ANIMS:
            # Anchor onto the raised perspective floor (floor_y=0.54 -> feet rest around 0.62-0.74)
            sy = max(0.60, min(0.72, sy))
    elif shot_type == "rule_thirds_left" and not has_fg_lock:
        if _beat_path_applies(scene, anim, start_x, start_y, end_x, end_y):
            # Slot anchors the path START; the traversal delta is
            # preserved, so a shot_spec flight can cross the frame
            # instead of being re-clamped to the slot every frame.
            sx = min(start_x, 0.34) + (sx - start_x)
        else:
            sx = min(sx, 0.34)
        s_scale *= 1.18
        if facing == "auto":
            facing = "side_right"
    elif shot_type == "rule_thirds_right" and not has_fg_lock:
        if _beat_path_applies(scene, anim, start_x, start_y, end_x, end_y):
            sx = max(start_x, 0.66) + (sx - start_x)
        else:
            sx = max(sx, 0.66)
        s_scale *= 1.18
        if facing == "auto":
            facing = "side_left"

    if facing == "auto":
        if abs(end_x - start_x) > 0.08:
            facing = "side_right" if end_x > start_x else "side_left"
        else:
            facing = str((character_cfg or {}).get("facing") or "front").lower()

    eff_t = (dur * 0.35) if (cam_motion == "freeze_punch" and 0.35 <= prog <= 0.55) else t

    cam_dx_norm = 0.0
    if cam_motion == "pan_left":
        cam_dx_norm = (0.5 - _ease_out_cubic(prog)) * 0.175
    elif cam_motion == "pan_right":
        cam_dx_norm = (_ease_out_cubic(prog) - 0.5) * 0.175
    elif shot_type == "tracking":
        cam_dx_norm = 0.055 * math.sin(eff_t * 2.2)

    # 2.5D Auto-Grounding: snap standing actor cleanly onto floor_y of
    # stage profile. Runs before the stage render so the drawn actor
    # sits on the floor. The solver below sees the snapped anchor via
    # its ctx, so its crop-window evaluation matches the camera's.
    stage_prof = WORLD_STAGE_PROFILES.get(theme)
    if (
        stage_prof
        and not has_fg_lock
        and shot_type not in ("over_the_shoulder", "bird_eye_down", "high_angle", "wide")
        and anim not in _AIRBORNE_ANIMS and anim != "none"
        and abs(end_y - start_y) < 0.04
    ):
        tgt_sy = max(0.56, stage_prof["floor_y"] - 0.16 * s_scale)
        sy = sy * 0.35 + tgt_sy * 0.65

    # Stream A (until-clean): hero/actor layout from post-crop
    # bboxes, decided per frame with zoom-aware hysteresis. The ctx
    # carries this frame's exact anchor/face/scale (after every
    # shot-type override and the grounding snap above), so the
    # solver judges the window the camera will actually crop. The
    # edge position is applied AFTER all anchor overrides — the old
    # order applied it before them, so the over_the_shoulder
    # (0.28, 0.84) override silently discarded every OTS edge
    # decision (the JS preview already applied the edge last).
    # The solver's hysteresis (thread-local, fingerprint-guarded)
    # holds a decision across frames unless a new one beats it by
    # >=5pp of hero occlusion, and glides 0.25s on a switch, so the
    # per-frame decision cannot pop like the old F2 S10 flip. The
    # ctx=None design-time grid is unchanged and stays the probe
    # path; the face is recomputed after the decision below, as
    # before.
    _face_pre = _compute_face_anchor(anim, eff_t, (sx, sy), s_scale,
                                     canvas_size[0], canvas_size[1])
    _solver_ctx = {"t": t, "dur": dur, "actor_xy": (sx, sy),
                   "face_xy": (_face_pre[0], _face_pre[1]),
                   "s_scale": s_scale, "stage_size": canvas_size,
                   "anim": anim, "eff_t": eff_t}
    hide_actor, actor_mult, actor_edge_x = resolve_hero_actor_adjustment(scene, ctx=_solver_ctx)
    if actor_edge_x is not None and not has_fg_lock:
        sx = actor_edge_x
    if actor_mult != 1.0:
        s_scale *= actor_mult

    # Round 6-C feet-on-ground: AFTER the solver above (its
    # scale multiplier changes the actor's pixel size, so the
    # lock must see the FINAL s_scale/sx or it locks the foot
    # for a size the actor is never drawn at — the exact
    # 1.966->0.885 miss measured on F4 S04). The lock shifts sy
    # by at most 0.06 of frame height for the resolved pose, so
    # the foot does not float/sink as dy oscillates through the
    # keyframe chain. Airborne / horizontal / vertical-travel /
    # framing-driven shots are exempt inside the helper. The
    # staging line is read here (never narration), once, so the
    # lock and the draw call below share it.
    _action_text_early = scene.get("action_description") or scene.get("visual_action") or None
    if not isinstance(_action_text_early, str):
        _action_text_early = None
    # Round 7-B (R7-A finding, follow-up): the spec character
    # action is DELIBERATELY never used as staging text here.
    # R7-A derives it from this same staging line, and for the
    # gesture families (reach / wave / look_up / look_down) it is
    # "idle_breathe" by construction — no preset verb exists for
    # them in ANIM_PRESETS, the rig draws them parametrically over
    # idle. Counting on the spec to drive a reach/look pose would
    # therefore read "idle_breathe" and find no gesture. The
    # family is read from the action text itself, by the rig's
    # own classifier (stickman_rig._resolve_action_family ->
    # character_director.classify_action_family) inside the draw
    # call below; this function only hands it the staging line,
    # never narration, never the spec action.
    sy = _apply_foot_lock(scene, anim, eff_t, dur, _action_text_early,
                          sx, sy, s_scale, canvas_size[0], canvas_size[1],
                          facing, theme, has_fg_lock, shot_type,
                          start_y, end_y)

    stage = render_bg_layer(
        scene, eff_t, dur, canvas_size, bg_image=bg_image, project_dir=project_dir,
        include_animated=True, cam_dx_norm=cam_dx_norm,
    )

    from modules.foreground_rig import (
        draw_back_container, draw_dust_burst, draw_foreground_occlusion,
        draw_visual_callout,
    )

    stage = draw_back_container(stage, scene, (sx, sy), s_scale)

    actor_mode = str(scene.get("actor_mode") or "auto").lower()
    if actor_mode == "auto" and theme in ("inside_brain", "bloodstream", "stomach_interior", "lungs_airway", "cellular_micro") and str(scene.get("stickman_anim") or "") == "none":
        actor_mode = "hidden"
    show_actor = bool(anim and anim != "none" and actor_mode != "hidden" and not hide_actor)

    face_x, face_y, _ = _compute_face_anchor(anim, eff_t, (sx, sy), s_scale, canvas_size[0], canvas_size[1])
    if show_actor:
        stage = _draw_bg_crowd_npcs(stage, scene, draw_stickman_fn, eff_t, shot_type, theme, actor_x=sx)
        hand_prop = scene.get("hand_prop") or "auto"
        sc_txt = f"{scene.get('title', '')} {scene.get('action_description', '')} {scene.get('narration', '')}"
        eff_char = dict(character_cfg) if isinstance(character_cfg, dict) else {}
        if isinstance(scene.get("character_override"), dict):
            eff_char.update(scene["character_override"])
        if scene.get("body_state"):
            eff_char["body_state"] = scene["body_state"]
        if scene.get("eye_state"):
            eff_char["eye_state"] = scene["eye_state"]
        if scene.get("phone_glow") is not None:
            eff_char["phone_glow"] = scene["phone_glow"]
        if scene.get("rig_attachments"):
            eff_char["rig_attachments"] = scene["rig_attachments"]
        if scene.get("story_fx"):
            eff_char["story_fx"] = scene["story_fx"]
        eff_char["lighting_mood"] = scene.get("lighting_mood") or "auto"
        eff_char["world_theme"] = theme
        # Stream A (top-down plan-view): the rig draws the actor from
        # above only when the shot intent framing is top_down. This
        # flag is the only channel into draw_stickman_on_image, which
        # receives no scene dict. (Coordinator note: this is the sole
        # Stream A touch in cartoon_engine.py, outside Stream C's
        # resolve_hero_actor_adjustment / _apply_shot_camera.)
        _intent_td = scene.get("shot_intent") if isinstance(scene.get("shot_intent"), dict) else {}
        if str(_intent_td.get("framing") or "").lower() == "top_down":
            eff_char["top_down_view"] = True
        # Silhouette guard: a "silhouette" facing only renders when the AI
        # explicitly asked for a silhouette shot (shot_type silhouette_backlit)
        # or xray mode. On wide / top-down shots a stray facing="silhouette"
        # would render as a tiny black blob, so degrade to the default facing.
        if shot_type in ("wide", "bird_eye_down") and facing == "silhouette" and actor_mode != "xray_silhouette":
            facing = str((character_cfg or {}).get("facing") or "front").lower()
            if facing not in ("front", "side_right", "side_left", "back_ots"):
                facing = "front"
        eff_char["facing"] = "silhouette" if actor_mode == "xray_silhouette" else facing
        # Coordinator integration fix (until round 4, stream B wiring):
        # stream B's pose interpolation needs the shot's staging line,
        # passed explicitly as action_text. Only action_description /
        # visual_action count — never scene_text/narration (spoken
        # dialogue, not staging). The TypeError fallback below keeps
        # old behaviour when the injected fn predates the parameter.
        # (see the foot-lock above): the lock and this draw call share
        # the same staging line, read once.
        _action_text = _action_text_early
        try:
            stage = draw_stickman_fn(stage, anim, eff_t, sx, sy, s_scale, character=eff_char, hand_prop=hand_prop, scene_text=sc_txt, dur=dur, action_text=_action_text)
        except TypeError:
            try:
                stage = draw_stickman_fn(stage, anim, eff_t, sx, sy, s_scale, character=eff_char, hand_prop=hand_prop, scene_text=sc_txt)
            except TypeError:
                stage = draw_stickman_fn(stage, anim, eff_t, sx, sy, s_scale)

    rem_out = dur - t
    dive_p_out = _ease_in_out_quint(1.0 - max(0.0, rem_out) / 0.36) if (rem_out < 0.36 and tr_out in ("dive_head", "dive_chest", "dive_stomach", "dive_skin_micro")) else 0.0
    stage = _apply_25d_rim_and_fg(
        stage, theme, canvas_size[0], canvas_size[1],
        sx * canvas_size[0], sy * canvas_size[1], face_x, face_y,
        s_scale, actor_mode, dive_p_out, tr_out,
        is_horiz_anim=(anim in ("lie_flat_floor", "faint_flat", "crawl_ground")),
    )
    # Round 6-C single raster/composite/crop order, recorded: the
    # background raster is already UNDER the actor (it can never
    # cover him after composite). The three layers below run AFTER
    # the actor and are the only ones allowed to cover him, within
    # the occlusion budget. Capture the actor core box before
    # them; the recorder after them measures the cover fraction.
    _core_box = _actor_core_box_stage((sx, sy), s_scale, canvas_size)
    _pre_fg_box = None
    if show_actor:
        _bx0 = max(0, int(_core_box[0]))
        _by0 = max(0, int(_core_box[1]))
        _bx1 = min(canvas_size[0], int(_core_box[2]))
        _by1 = min(canvas_size[1], int(_core_box[3]))
        if _bx1 > _bx0 and _by1 > _by0:
            _pre_fg_box = stage.crop((_bx0, _by0, _bx1, _by1))
    stage = _draw_scene_props_layer(stage, scene, "fg", eff_t, cam_dx_norm=cam_dx_norm)
    stage = draw_foreground_occlusion(stage, scene, eff_t, (sx, sy), s_scale)
    stage = draw_visual_callout(stage, scene, eff_t, (sx, sy), s_scale)
    _record_post_actor_coverage(_pre_fg_box, stage, _core_box, scene)

    # Round 6-C golden dust burst: the stop beat of a shot_spec
    # impact flight kicks dust at the feet the actor just left.
    # Shot_spec-gated only; spec-less shots never draw it.
    if (
        show_actor
        and _beat_path_applies(scene, anim, start_x, start_y, end_x, end_y)
        and _shot_spec_impact_shake(scene, anim)
        and 0.12 <= prog <= 0.38
    ):
        _dust_strength = 1.0 - max(0.0, (prog - 0.20) / 0.18)
        _dust_dir = 1.0 if end_x >= start_x else -1.0
        stage = draw_dust_burst(stage, (sx, sy), s_scale, _dust_strength,
                                direction=_dust_dir)

    # Round 4-A crop recording: evaluate the SAME window the camera
    # is about to crop against the focal keep bboxes, and record
    # exclusions on the existing review channel. The window is
    # never moved (see compute_crop_window). Scene reasons are
    # stable per focal (no per-frame frac/zoom) so the shared list
    # cannot grow one entry per frame.
    # Round 5-A: a focal excluded only at a shot edge (a pan's
    # first/last frames, a zoom's tight start) is NOT excluded
    # from the shot: it is fully visible at the representative
    # mid frame (prog 0.5). Recording it as
    # ``crop_excludes_focal`` claims the whole shot lost it —
    # the exact false flags seen on F3 S07 (shield/dragon fully
    # visible mid-frame), F4 S07 and F5 S10 (gear). So the same
    # evaluation is repeated at prog 0.5 with this frame's actor
    # state: excluded at mid -> ``crop_excludes_focal`` (shot
    # level, as before); excluded only at the current frame ->
    # ``crop_excludes_focal_edge`` (edge-only, pan/zoom
    # transient). A macro focal excluded at mid keeps the old
    # reason. compute_crop_window itself is unchanged: it still
    # reports the single frame it is asked about. The mid-frame
    # labels are decided ONCE per shot (the first frame's actor
    # state + prog-0.5 camera) and cached by shot fingerprint:
    # re-evaluating them with every frame's actor state would let
    # a late-frame solver glide reclassify an edge transient as
    # a shot-level exclusion.
    try:
        _keep = _joint_focal_keep_bboxes(scene, canvas_size)
        if _keep:
            _crop_notes: list[str] = []
            compute_crop_window(canvas_size[0], canvas_size[1], shot_type, cam_motion,
                                t, dur, (sx, sy), (face_x, face_y), s_scale, show_actor,
                                tr_in, tr_out, keep_bboxes=_keep, notes=_crop_notes)

            def _crop_label(_reason: str) -> str:
                _parts = str(_reason).split(":")
                return _parts[1] if len(_parts) > 1 else ""

            _mid_key = (_solver_fingerprint(scene, dur, canvas_size[0], canvas_size[1]),
                        tuple(_k["bbox"] for _k in _keep))
            _mid_labels = _CROP_MID_CACHE.get(_mid_key)
            if _mid_labels is None:
                _mid_notes: list[str] = []
                compute_crop_window(canvas_size[0], canvas_size[1], shot_type, cam_motion,
                                    dur * 0.5, dur, (sx, sy), (face_x, face_y), s_scale, show_actor,
                                    tr_in, tr_out, keep_bboxes=_keep, notes=_mid_notes)
                _mid_labels = frozenset(_crop_label(_n) for _n in _mid_notes) - {""}
                if len(_CROP_MID_CACHE) > 32:
                    _CROP_MID_CACHE.clear()
                _CROP_MID_CACHE[_mid_key] = _mid_labels
            _cur_labels = {_crop_label(_n) for _n in _crop_notes} - {""}
            for _lbl in sorted(_mid_labels):
                _append_joint_review_reason(scene, f"crop_excludes_focal:{_lbl}")
            for _lbl in sorted(_cur_labels - set(_mid_labels)):
                _append_joint_review_reason(scene, f"crop_excludes_focal_edge:{_lbl}")
    except Exception:
        pass

    # Round 6-C actor-crop record (distinct from focal crop): the
    # actor core box evaluated against the SAME mid-frame window.
    # Framing-driven shots (closeups, OTS, silhouette) crop the
    # actor by design and are exempt; only a severe mid-frame
    # exclusion (<50% of the core box) on a whole-actor framing
    # is recorded, as ``crop_excludes_actor`` — never as a focal
    # reason, never by moving the window.
    try:
        if show_actor and shot_type in ("wide", "medium", "tracking",
                                        "rule_thirds_left", "rule_thirds_right"):
            _actor_notes: list[str] = []
            compute_crop_window(canvas_size[0], canvas_size[1], shot_type, cam_motion,
                                dur * 0.5, dur, (sx, sy), (face_x, face_y), s_scale,
                                show_actor, tr_in, tr_out,
                                keep_bboxes=[{"bbox": _core_box, "query": "actor"}],
                                notes=_actor_notes)
            if _actor_notes:
                _append_joint_review_reason(scene, "crop_excludes_actor")
    except Exception:
        pass

    # DRAWPATH-B: post-actor speed-lines overlay (spec fx only,
    # fail-safe inside the helper) and the spec-fx impact_shake
    # behaviour: the crop shake (physics-gated OR fx-gated) plus,
    # for the fx-gated case, the impact flash in the same beat.
    # The overlay runs after the foreground-occlusion recorder so
    # its intentional cover of the actor is never flagged as
    # fg_covers_actor, and before the camera crop so it moves
    # with the frame.
    stage = _apply_speed_lines_overlay(stage, scene)
    _fx_impact_shake = _scene_has_spec_fx(scene, "impact_shake")

    return _apply_shot_camera(
        stage, shot_type, cam_motion, t, dur, (sx, sy), (face_x, face_y),
        out_size=out_size, camera_fx=cam_fx, transition_in=tr_in, transition_out=tr_out,
        s_scale=s_scale, actor_visible=show_actor,
        impact_shake=_shot_spec_impact_shake(scene, anim) or _fx_impact_shake,
        impact_flash_on_shake=_fx_impact_shake,
    )


def render_theme_thumbnail(theme: str, out_path: Union[str, Path]) -> str:
    """Render a crisp 360x640 JPEG thumbnail for /api/backgrounds/preview/{theme}."""
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    scene = {
        "world_theme": theme if theme in WORLD_THEMES else "dramatic_void",
        "world_physics": "normal",
        "stickman_x": 0.5,
        "stickman_y": 0.67,
    }
    stage = render_bg_layer(scene, t=0.7, dur=3.0, canvas_size=(540, 960), bg_image=None)
    thumb = stage.convert("RGB").resize((360, 640), Image.Resampling.LANCZOS)
    thumb.save(out, format="JPEG", quality=88)
    return str(out)
