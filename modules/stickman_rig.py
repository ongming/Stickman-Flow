"""
stickman_rig.py (v6.0 — Studio Pro Cel-Shaded Stickman Animator)
Upgraded character craftsmanship & customization:
  - 14 expressive 30fps animations (+ "none")
  - Character customization: hoodie_color (hex or preset), eye_style, accessory, scale
  - Secondary-motion white hoodie drawstrings with aglets that swing & bounce
  - Sculpted 2-tone hoodie with rim-light, side shadow & kangaroo pocket
  - Sporty layered sneakers + Squash & Stretch + cel-shaded 3D sphere head
  - Clean RGBA compositing pipeline
"""

import math
from typing import Optional
import numpy as np
from PIL import Image, ImageDraw

ANIM_PRESETS = {
    "shock_jump": "Giật mình bật nhảy (Hook)",
    "jump_leap": "Nhảy vọt vượt chướng ngại",
    "backflip_spin": "Nhảy lộn nhào 360°",
    "walk_casual": "Đi bộ sải bước tự nhiên",
    "walk_stagger": "Đi bộ lảo đảo kiệt sức",
    "walk_sneak": "Đi rón rén lom khom",
    "run_fast": "Chạy nước rút tốc độ cao",
    "freefall": "Rơi tự do kinh hoàng (Lao xuống)",
    "fall_tumble": "Rơi lộn vòng mất kiểm soát",
    "trip_fall": "Trượt chân té đập mặt",
    "float_panic": "Bay lơ lửng không trọng lực",
    "fly_sky": "Bay vút xuyên tầng mây",
    "climb_ladder": "Leo trèo bám vách đi lên",
    "crawl_ground": "Bò trườn sát mặt đất",
    "sit_think": "Ngồi suy tư chống cằm",
    "slump_desk": "Gục mặt lên bàn làm việc",
    "kneel_plead": "Quỳ gối van xin / suy sụp",
    "lie_flat_floor": "Nằm bất động dưới sàn",
    "hero_landing": "Tiếp đất siêu anh hùng (3 điểm)",
    "pose_arms_crossed": "Pose khoanh tay tự tin",
    "pose_victory_v": "Pose giơ tay ăn mừng V",
    "kick_attack": "Tung cú đá võ thuật",
    "punch_combo": "Tung đấm liên hoàn",
    "dodge_lean": "Né đòn ngả người Matrix",
    "panic_wave": "Hoảng loạn vẫy tay",
    "idea_point": "Phát hiện cú Twist",
    "idle_breathe": "Đứng dẫn chuyện tự nhiên",
    "hungry_clutch": "Ôm bụng đói cồn cào",
    "exhausted_collapse": "Kiệt sức khuỵu gối gục ngã",
    "shiver_freeze": "Run rẩy rét buốt đóng băng",
    "mind_blown": "Ôm đầu choáng váng nổ não",
    "holding_eat": "Cầm đồ ăn ngấu nghiến",
    "celebrate_jump": "Bật nhảy giơ tay ăn mừng",
    "typing_furious": "Gõ máy tính điên cuồng",
    "scroll_phone": "Cầm điện thoại lướt",
    "drink_coffee": "Uống cà phê tỉnh táo",
    "lift_heavy": "Gồng mình nâng tạ nặng",
    "sleep_snore": "Ngủ gật ngáy Zzz",
    "read_shock": "Đọc tài liệu sững sờ",
    "facepalm": "Vỗ trán bất lực (Facepalm)",
    "cry_fountain": "Khóc phun nước mắt hài hước",
    "laugh_belly": "Ôm bụng cười ngặt nghẽo",
    "rage_stomp": "Tức giận dậm chân bốc khói",
    "dizzy_stars": "Choáng váng sao quay đầu",
    "faint_flat": "Ngất xỉu ngã thẳng đơ",
    "present_explain": "Chỉ tay thuyết trình (Storyteller)",
    "swim_tread": "Đạp nước bơi giữa biển/lũ",
    "shield_duck": "Giơ tay che đầu né vật rơi",
    "make_it_rain": "Tung tiền ăn mừng rực rỡ",
    "none": "Ẩn nhân vật",
}

# Active-window length (seconds) of the one-shot anims whose pose code has a
# decay tail: measured from the `t <` / `age = t - T` thresholds inside
# compute_pose (the JS mirror in static/stickman_preview.js uses the same
# thresholds: 0.96 / 1.28 / 0.28). All other presets are continuous functions
# of t (sin/cos based) and need no entry — they never "die" mid-shot.
ANIM_DURATIONS = {
    "shock_jump": 0.96,
    "trip_fall": 1.28,
    "hero_landing": 0.28,
}

# One-shot REACTION anims that settle back into idle_breathe after their
# active window instead of freezing on the decay tail. Terminal-state anims
# (trip_fall, hero_landing) are intentionally NOT here: the character stays
# down / stays landed — standing back up would contradict the story beat.
ANIM_BLEND_TO_IDLE = frozenset({"shock_jump"})

# Blend window (seconds) from the frozen end pose into idle_breathe.
ANIM_BLEND_SECONDS = 0.3

_NUMERIC_POSE_KEYS = (
    "dx", "dy", "rot", "sx_mod", "sy_mod", "head_tilt", "string_swing",
    "l_sh", "l_el", "r_sh", "r_el", "l_hip", "l_kn", "r_hip", "r_kn",
)

# ── Shot-phase pose keyframes (until-done round 4, stream B) ──────────────
# The 9-tap filter above makes each anim's OWN motion smooth, but several
# presets are joint-constant by design (a held point, a shield crouch, a
# frozen stare): the actor then reads as a still photo under a drifting
# camera. The stage below adds shot-phase keyframe interpolation AFTER
# the filter — never inside compute_pose (pinned + JS-mirrored) and
# never a second smoothing pass over the same signal:
#
# * HELD anims (raw joint travel over the shot < 0.35 rad, standing-like
#   pose) get a slow monotonic lean: pose(start) -> pose(end), eased
#   with a smootherstep whose slope is zero at both ends, so no pop
#   at shot boundaries and no new motion under time_freeze (t frozen
#   => u frozen => the overlay is constant too).
# * TREMBLE anims (raw pose carries high-frequency energy the filter
#   must attenuate, e.g. shiver_freeze at 44 rad/s) get the tremble
#   back as a BAND-LIMITED 10 rad/s oscillation added post-filter:
#   0.33 rad/frame samples cleanly at 30 fps, so it reads as trembling
#   instead of aliasing into judder or being flattened to stillness.
# * ACTION families (explicit action_description / visual_action line
#   via ``action_text``) overlay a gesture trajectory onto a GENERIC
#   anim only (idle_breathe): vocabulary targets are sampled from the
#   existing compute_pose presets, parametric targets are bounded
#   constants. A specific anim is never overridden.
#   Round 8 (R8-B): reach/look/point are sampled from explicit
#   keyframe sequences at the frame's own shot progress (director
#   table ``_GESTURE_KEYFRAMES`` + ``_sample_gesture_keyframes``),
#   so the verb exists as a pose sequence through the whole shot
#   and through the OTS crop — the round-7 single-envelope reach
#   aimed the forearm down and never left the bottom of the frame.
# Detection is adaptive (measured from the raw pose), never a list of
# anim names, so it generalises to every topic and every preset.
# Round 6 (R6-F): the held rescue now sweeps BOTH frozen arms (travel
# budget split 0.70 + 0.25 rad, inside the R5-B 0.70-1.00 pin), the
# reach creep is stronger so the hand rises into the OTS crop instead
# of pushing past its edge, and the point family keeps extending the
# pointing arm after arrival. See _held_arm_pair and the R6-F notes
# inside _apply_shot_pose_keyframes / _apply_action_family_pose.

_HELD_TRAVEL_THRESHOLD = 0.35  # rad, summed over the 8 limb joints
_TREMBLE_ENERGY_THRESHOLD = 0.30  # mean |2nd diff| of raw dx @120 Hz
_SHOT_TRAVEL_CACHE: dict = {}
_SHOT_TREMBLE_CACHE: dict = {}
_ACTION_FAMILY_CACHE: dict = {}

_JOINT_KEYS = ("l_sh", "l_el", "r_sh", "r_el", "l_hip", "l_kn", "r_hip", "r_kn")

_HELD_LEAD_ARM_CACHE: dict = {}
_HELD_ARM_PAIR_CACHE: dict = {}


def _held_lead_arm(anim: str, dur: float) -> tuple:
    """The arm a held pose holds furthest from idle, and the direction
    to extend it, picked once per (anim, dur) at mid-shot. Cached:
    re-picking either every frame would flip the extension between
    arms / directions as the idle baseline oscillates."""
    key = (anim, round(float(dur), 2))
    cached = _HELD_LEAD_ARM_CACHE.get(key)
    if cached is not None:
        return cached
    mid = dur * 0.5
    pose_mid = compute_pose(anim, mid)
    idle_mid = compute_pose("idle_breathe", mid)
    dl = pose_mid["l_sh"] - idle_mid["l_sh"]
    dr = pose_mid["r_sh"] - idle_mid["r_sh"]
    if abs(dr) >= abs(dl):
        choice = ("r_sh", 1.0 if dr >= 0.0 else -1.0)
    else:
        choice = ("l_sh", 1.0 if dl >= 0.0 else -1.0)
    if len(_HELD_LEAD_ARM_CACHE) > 256:
        _HELD_LEAD_ARM_CACHE.clear()
    _HELD_LEAD_ARM_CACHE[key] = choice
    return choice


def _held_arm_pair(anim: str, dur: float) -> tuple:
    """(lead_key, lead_sign, second_key, second_sign) for a held pose.

    Round 6-F: the R5-B rescue extended ONLY the lead arm, so the
    other arm stayed joint-frozen in compute_pose and pixel-frozen on
    screen (R6-C contradiction: one hand sweeps 42.7 px, the other
    12.9 px, and the mid-shot output mask barely moves). Both arms
    of a held pose are frozen, so both must carry the shot-phase
    sweep. The lead arm keeps extending AWAY from idle (R5-B); the
    second arm relaxes TOWARD the mid-shot idle baseline, shoulder
    first, elbow as fallback — a coherent "held pose opens" motion
    that reads in every facing, because in every facing at least one
    of the two arcs projects horizontally: front (both arms visible),
    side (arms separate to opposite sides of the torso), back/OTS
    (arms at opposite torso sides, the back arm no longer the only
    carrier), silhouette (outline moves on both sides). The pose
    itself is preserved: the second arm moves toward neutral, never
    across the body, and the lead arm's gesture direction is kept.

    ``second_sign`` is 0.0 when the second arm already sits at idle
    (shoulder and elbow both within 0.05 rad): inventing motion
    there would break a neutral arm. Cached per (anim, dur) like
    :func:`_held_lead_arm`: re-picking every frame would flip
    directions as the idle baseline breathes.
    """
    key = (anim, round(float(dur), 2))
    cached = _HELD_ARM_PAIR_CACHE.get(key)
    if cached is not None:
        return cached
    lead_key, lead_sign = _held_lead_arm(anim, dur)
    second_key = "l_sh" if lead_key == "r_sh" else "r_sh"
    second_elbow = {"l_sh": "l_el", "r_sh": "r_el"}[second_key]
    mid = dur * 0.5
    pose_mid = compute_pose(anim, mid)
    idle_mid = compute_pose("idle_breathe", mid)
    d_sh = idle_mid[second_key] - pose_mid[second_key]
    d_el = idle_mid[second_elbow] - pose_mid[second_elbow]
    if abs(d_sh) >= 0.05:
        second_sign = 1.0 if d_sh >= 0.0 else -1.0
    elif abs(d_el) >= 0.05:
        second_sign = 1.0 if d_el >= 0.0 else -1.0
    else:
        second_sign = 0.0
    pair = (lead_key, lead_sign, second_key, second_sign)
    if len(_HELD_ARM_PAIR_CACHE) > 256:
        _HELD_ARM_PAIR_CACHE.clear()
    _HELD_ARM_PAIR_CACHE[key] = pair
    return pair


def _smootherstep(u: float) -> float:
    """C2 smootherstep, clamped: 0 at/below 0, 1 at/above 1, zero slope at both ends."""
    if u <= 0.0:
        return 0.0
    if u >= 1.0:
        return 1.0
    return u * u * u * (u * (u * 6.0 - 15.0) + 10.0)


def _clamp_pose(pose: dict) -> dict:
    """Safety clamp: overlay deltas are bounded by construction, but a
    pose leaving these ranges could only ever come from a bug."""
    pose["dx"] = max(-200.0, min(200.0, pose["dx"]))
    pose["dy"] = max(-200.0, min(200.0, pose["dy"]))
    pose["rot"] = max(-1.6, min(1.6, pose["rot"]))
    pose["head_tilt"] = max(-0.6, min(0.6, pose["head_tilt"]))
    for key in _JOINT_KEYS:
        pose[key] = max(-3.5, min(3.5, pose[key]))
    return pose


def _shot_joint_travel(anim: str, dur: float) -> float:
    """Summed limb-joint travel of the RAW pose across the whole shot.

    Cached per (anim, dur): it depends only on those two, never on t.
    """
    key = (anim, round(float(dur), 2))
    cached = _SHOT_TRAVEL_CACHE.get(key)
    if cached is not None:
        return cached
    samples = [compute_pose(anim, dur * i / 8.0) for i in range(9)]
    total = 0.0
    for joint in _JOINT_KEYS:
        vals = [s[joint] for s in samples]
        total += max(vals) - min(vals)
    if len(_SHOT_TRAVEL_CACHE) > 512:
        _SHOT_TRAVEL_CACHE.clear()
    _SHOT_TRAVEL_CACHE[key] = total
    return total


def _shot_has_aliased_tremble(anim: str) -> bool:
    """True when the raw pose carries high-frequency energy the 9-tap
    filter attenuates (tremble terms at 28-44 rad/s). Measured as the
    mean second difference of raw ``dx`` sampled at 120 Hz over 0.6 s:
    shiver_freeze scores ~0.55, mind_blown ~0.15, idle_breathe 0.0."""
    cached = _SHOT_TREMBLE_CACHE.get(anim)
    if cached is not None:
        return cached
    raw = [compute_pose(anim, i / 120.0)["dx"] for i in range(73)]
    energy = sum(abs(raw[i + 1] - 2.0 * raw[i] + raw[i - 1]) for i in range(1, 72)) / 71.0
    hit = energy >= _TREMBLE_ENERGY_THRESHOLD
    if len(_SHOT_TREMBLE_CACHE) > 256:
        _SHOT_TREMBLE_CACHE.clear()
    _SHOT_TREMBLE_CACHE[anim] = hit
    return hit


def _resolve_action_family(action_text, anim: str):
    """Movement family for ``action_text`` on a generic anim, else None.

    The classifier lives in character_director (choreography); the
    genericness guard lives here, next to ANIM_PRESETS. Imported
    lazily: stickman_rig is imported by character_director's callers,
    and the director is imported lazily inside draw_stickman_on_image
    below, so a top-level import here would be a cycle.
    """
    if not action_text or str(anim) not in ("idle_breathe", "none", ""):
        return None
    cache_key = (str(action_text), str(anim))
    if cache_key in _ACTION_FAMILY_CACHE:
        return _ACTION_FAMILY_CACHE[cache_key]
    from modules.character_director import director_action_pose_family
    family = director_action_pose_family(action_text, current_anim=anim)
    if len(_ACTION_FAMILY_CACHE) > 512:
        _ACTION_FAMILY_CACHE.clear()
    _ACTION_FAMILY_CACHE[cache_key] = family
    return family


_GESTURE_KEYFRAME_CACHE: dict = {}


def _resolve_gesture_keyframes(action_text, anim: str):
    """``(family, keyframes)`` for the keyframe-sequence families, else None.

    Same lazy-import / genericness pattern as
    :func:`_resolve_action_family`: the keyframe table lives in
    character_director (choreography data); sampling lives here.
    Cached per (action_text, anim): classification runs its cue
    regexes, and this is evaluated once per rendered frame.
    """
    if not action_text or str(anim) not in ("idle_breathe", "none", ""):
        return None
    cache_key = (str(action_text), str(anim))
    if cache_key in _GESTURE_KEYFRAME_CACHE:
        return _GESTURE_KEYFRAME_CACHE[cache_key]
    from modules.character_director import director_gesture_keyframes
    resolved = director_gesture_keyframes(action_text, current_anim=anim)
    if len(_GESTURE_KEYFRAME_CACHE) > 512:
        _GESTURE_KEYFRAME_CACHE.clear()
    _GESTURE_KEYFRAME_CACHE[cache_key] = resolved
    return resolved


_VERB_DRIVER_CACHE: dict = {}


def _resolve_verb_driver(action_text, anim: str):
    """``(kind, driver, knots)`` for a staging line, else None.

    One resolver for every verb driver in character_director
    (absolute keyframes, blend-weight sequences, golden beats):
    the rig never re-derives a family from cue text a second time.
    Cached per (action_text, anim); the director data is immutable.
    """
    if not action_text or str(anim) not in ("idle_breathe", "none", "", "fly_sky"):
        return None
    cache_key = (str(action_text), str(anim))
    if cache_key in _VERB_DRIVER_CACHE:
        return _VERB_DRIVER_CACHE[cache_key]
    from modules.character_director import director_verb_keyframes
    resolved = director_verb_keyframes(action_text, current_anim=anim)
    if len(_VERB_DRIVER_CACHE) > 512:
        _VERB_DRIVER_CACHE.clear()
    _VERB_DRIVER_CACHE[cache_key] = resolved
    return resolved


def _resolve_golden_flight(action_text, anim: str):
    """Golden beat sequence for a staging line, else None.

    Only fires for the canonical golden verb on ``fly_sky`` (see
    ``director_golden_flight_keyframes``): a generic "fly" line
    keeps the plain fly_sky pose, so ordinary soaring shots do not
    inherit the inertia beats.
    """
    if str(anim) != "fly_sky" or not action_text:
        return None
    from modules.character_director import director_golden_flight_keyframes
    return director_golden_flight_keyframes(action_text, current_anim=anim)


def _cosine_ease(frac: float) -> float:
    """0->0, 1->1 with zero slope at both ends and peak slope 1.57x
    the segment average (gentler than smootherstep's 1.875x, so a
    3-rad arm sweep spread over a whole shot never steps a joint
    by a visible jump at 30 fps)."""
    if frac <= 0.0:
        return 0.0
    if frac >= 1.0:
        return 1.0
    return 0.5 - 0.5 * math.cos(math.pi * frac)


_MODE_KEYS = ("eye_mode", "brow_mode", "mouth_mode", "fx")


def _sample_gesture_keyframes(keyframes, u: float, base: dict) -> dict:
    """Sample a ``(u, {joint: absolute value})`` keyframe table at shot
    progress ``u`` over the filtered ``base`` pose.

    The first knot is ``(0.0, {})``: at u=0 the result IS the base
    pose, and the first segment interpolates from the per-frame base
    values (so idle breathing survives into the gesture's opening).
    Later knots are absolute targets; a key missing from a knot holds
    its previous value. Keys never listed in any knot keep the base
    pose exactly (legs, breathing). Interpolation is cosine-eased per
    segment: continuous in value and slope at every knot, so no
    frame-to-frame angle jump and no pop-in at segment joins — the
    hand travels on one continuous path for the whole shot.

    Categorical mode keys (``eye_mode`` / ``brow_mode`` /
    ``mouth_mode`` / ``fx``) are carried from the latest knot at or
    before ``u`` that defines them (a knot at u=0.0 defines them from
    the first frame, as the golden walk beat does); knots without a
    mode key keep the base mode. Modes change only at knot
    boundaries, never mid-segment, so a face never half-flips.
    """
    out = dict(base)
    if not keyframes or u < keyframes[0][0]:
        return out
    for i in range(len(keyframes) - 1):
        u0, d0 = keyframes[i]
        u1, d1 = keyframes[i + 1]
        if u <= u1 or i == len(keyframes) - 2:
            frac = 1.0 if u1 <= u0 else min(1.0, max(0.0, (u - u0) / (u1 - u0)))
            e = _cosine_ease(frac)
            for key in set(d0) | set(d1):
                if key in _MODE_KEYS:
                    continue
                if i == 0:
                    v0 = d0.get(key, base.get(key))
                else:
                    v0 = d0.get(key, d1.get(key))
                v1 = d1.get(key, v0)
                if v0 is None or v1 is None:
                    continue
                out[key] = v0 + (v1 - v0) * e
            for key in _MODE_KEYS:
                for _u, _d in keyframes:
                    if _u <= u + 1e-9 and key in _d:
                        out[key] = _d[key]
            return out
    return out


def _sample_weight_knots(knots, u: float) -> float:
    """Cosine-eased blend weight at shot progress ``u``.

    Same segment easing as :func:`_sample_gesture_keyframes`, for the
    blend families (locomotion / swim): the weight travels
    monotonically 0 -> 1 and then holds, so the preset cycle fades
    in once and never snaps back.
    """
    if not knots:
        return 1.0
    if u <= knots[0][0]:
        return float(knots[0][1])
    for i in range(len(knots) - 1):
        u0, w0 = knots[i]
        u1, w1 = knots[i + 1]
        if u <= u1 or i == len(knots) - 2:
            frac = 1.0 if u1 <= u0 else min(1.0, max(0.0, (u - u0) / (u1 - u0)))
            return w0 + (w1 - w0) * _cosine_ease(frac)
    return float(knots[-1][1])


# ── Feet-on-ground for keyframe sequences (Rebuild-C) ─────────────────────
# The stage foot-lock in cartoon_engine owns the FINAL anchor, but a
# keyframe sequence that lifts both feet mid-gesture would fight it:
# the lock can only shift the whole actor, it cannot re-plant a foot
# the pose itself raised. These helpers measure the LOWER foot from
# the pose's own leg chain — the same geometry
# draw_stickman_on_image uses (upper leg 82, lower leg 80, hip
# offsets, leg_rot = rot * 0.16 except full-rotation anims) — and
# clamp ``dy`` so the lower foot stays on the planted line the shot
# started from. Only the keyframe sequences owned by this module are
# clamped (family gestures, the held rescue, golden beats 1-2):
# analytic presets keep their own stride bob, and airborne verbs
# (AIRBORNE_VERBS in character_director, asserted equal to
# shot_contract._AIRBORNE_ANIMS by probe) are exempt by design.
_FOOT_REF_CACHE: dict = {}
_FULL_ROT_ANIMS = frozenset({
    "freefall", "fall_tumble", "backflip_spin", "lie_flat_floor",
    "faint_flat", "crawl_ground", "fly_sky",
})


def _foot_local_ys(pose: dict, anim: str) -> tuple:
    """(left, right) foot Y in hip-local units (s=1, hip at origin).

    Front-facing geometry (hip_off 21): pose values are
    facing-invariant joint angles, so the planted line measured
    here is the same in every facing the draw code renders.
    """
    leg_rot = pose["rot"] if str(anim) in _FULL_ROT_ANIMS else pose["rot"] * 0.16
    sx_m, sy_m = pose["sx_mod"], pose["sy_mod"]
    ca, sa = math.cos(leg_rot), math.sin(leg_rot)
    hip_off = 21.0

    def _foot(ox: float, a1: float, a2: float) -> float:
        mx = ox + math.cos(a1) * 82.0
        my = 4.0 + math.sin(a1) * 82.0
        ex = mx + math.cos(a2) * 80.0
        ey = my + math.sin(a2) * 80.0
        lx, ly = ex * sx_m, ey * sy_m
        return lx * sa + ly * ca

    return (_foot(-hip_off, pose["l_hip"], pose["l_kn"]),
            _foot(hip_off, pose["r_hip"], pose["r_kn"]))


def _planted_line(anim: str, dur: float) -> float:
    """Screen-local Y of the planted foot for ``anim`` at shot start.

    Measured from the filtered pose at t=0 (no action overlay), so
    the reference is the pose the shot actually opens with. Cached
    per (anim, dur): it depends only on those two.
    """
    key = (str(anim), round(float(dur), 2))
    cached = _FOOT_REF_CACHE.get(key)
    if cached is not None:
        return cached
    pose0 = compute_pose(anim, 0.0)
    ref = pose0["dy"] + max(_foot_local_ys(pose0, anim))
    if len(_FOOT_REF_CACHE) > 256:
        _FOOT_REF_CACHE.clear()
    _FOOT_REF_CACHE[key] = ref
    return ref


def _clamp_feet_to_ground(pose: dict, anim: str, ref: float,
                          tol: float = 6.0) -> dict:
    """Shift ``dy`` only, so the lower foot rests on ``ref``.

    Legs are never re-angled: the clamp only removes the vertical
    float/sink the overlay introduced. Within ``tol`` local units
    the pose is untouched (breathing bob survives).
    """
    out = dict(pose)
    lower = pose["dy"] + max(_foot_local_ys(pose, anim))
    if lower < ref - tol:
        out["dy"] = pose["dy"] + (ref - lower)
    elif lower > ref + tol:
        out["dy"] = pose["dy"] - (lower - ref)
    return out


def _apply_shot_pose_keyframes(filtered: dict, anim: str, t: float,
                                dur: float, action_text=None) -> dict:
    """Shot-phase keyframe interpolation over a filtered pose.

    Returns ``filtered`` unchanged for cyclic / one-shot / extreme
    poses (their own motion already reads), for "none", and whenever
    no overlay applies — so shots without an action keep exactly the
    old behaviour.
    """
    if not anim or anim == "none" or dur is None or dur <= 0.0:
        return filtered
    u = min(1.0, max(0.0, t / dur))

    # Rebuild-C golden beats: the canonical verb fly_forward_east on
    # fly_sky drives the 4-beat inertia sequence (walk -> sudden
    # stop -> horizontal flight -> impact shake) as the pose itself,
    # sampled at this frame's own shot progress. Beats 1-2 are
    # foot-clamped to the walk planted line (the flight beats are
    # airborne and exempt). A plain fly_sky shot never reaches
    # here: _resolve_golden_flight only fires on the golden verb.
    golden = _resolve_golden_flight(action_text, anim)
    if golden is not None:
        _verb, _knots = golden
        sampled = _sample_gesture_keyframes(_knots, u, filtered)
        if u < 0.40:
            # Feet stay planted through the stop beat, then the
            # clamp fades out over the fling (u 0.30-0.40) so the
            # release into flight cannot step dy: the correction
            # is a continuous function of u, fading to zero.
            _walk_pose0 = compute_pose("walk_casual", 0.0)
            _ref = _walk_pose0["dy"] + max(_foot_local_ys(_walk_pose0, "walk_casual"))
            _clamped = _clamp_feet_to_ground(sampled, anim, _ref, tol=4.0)
            _w = 1.0 if u < 0.30 else 1.0 - _smootherstep((u - 0.30) / 0.10)
            sampled["dy"] = sampled["dy"] + (_clamped["dy"] - sampled["dy"]) * _w
        return _clamp_pose(sampled)

    family = _resolve_action_family(action_text, anim)
    if family is not None:
        return _clamp_pose(_apply_action_family_pose(
            filtered, anim, t, u, dur, family, action_text=action_text))

    # No explicit action: rescue only anims whose own pose is
    # joint-frozen across the shot. Anything that already moves keeps
    # the exact filtered pose (no double-smoothing, no drift).
    if _shot_joint_travel(anim, dur) >= _HELD_TRAVEL_THRESHOLD:
        return filtered
    # Extreme poses (lying flat, crawling, flying, tumbling) must never
    # blend toward a standing idle: judge standing-likeness on the
    # MID-SHOT pose, not the current frame — a falling anim starts
    # upright (faint_flat) and a flying anim starts near the ground
    # (fly_sky), so a per-frame check would wrongly lean their
    # opening frames.
    mid_pose = compute_pose(anim, dur * 0.5)
    if abs(mid_pose["rot"]) > 0.6 or abs(mid_pose["dy"]) > 60.0:
        return filtered

    # Held pose: slow progressive extension, pose(start) -> pose(end).
    # Round 4 moved ONE shoulder joint by 0.24 rad on a single
    # smootherstep over 80% of the shot: by limb geometry that is
    # ~37 px of hand travel over the whole shot at scale 2.45 (less
    # than the ~61 px limb width), and the first/last 0.5 s intervals
    # moved 0.037 rad in total, so the eye read the pose as frozen
    # (F4 S04: pointing arm static from frame one). Round 5 (R5-B)
    # keeps the same mechanism and the same safety shape — one
    # smootherstep envelope, zero slope at both ends, no second
    # smoothing pass — but extends the LEAD ARM as a chain (shoulder
    # + elbow, same rotational direction, so the hand sweeps an arc
    # instead of pivoting on a fixed elbow) and splits the envelope
    # into a main rise plus a late-shot creep, so every 0.5 s
    # interval of the shot carries visible travel. Amplitudes are
    # capped so the steepest frame-to-frame joint step stays under
    # the round-4 pin of 0.05 rad (measured, see probes/r5B_pins.py);
    # total joint travel (0.85 rad) exceeds the round-4 travel pin
    # (0.60) by design — that pin encoded the too-subtle amplitude.
    # The dy sink is kept small (8 units): a larger sink would cancel
    # the hand's upward arc and the finger would stay glued to the
    # same spot on the target.
    # The envelope stays 0 for the first 10% of the shot, so the
    # opening frame is the exact old pose (render-level pins sample
    # t=0) and t=0 == t=0.05 joint-for-joint. The lead arm (the arm
    # held furthest from idle) is chosen ONCE per shot at mid-shot
    # and cached: re-picking it every frame would flip the extension
    # between arms as the idle baseline oscillates.
    # Round 6 (R6-F): the lead-only extension left the OTHER arm
    # joint-frozen, so its hand swept only 12.9 px while the lead
    # hand swept 42.7 px, and the mid-shot output mask barely moved
    # (R6-C contradiction). The travel budget is therefore SPLIT
    # between both arms on the same envelope — lead chain 0.70 rad,
    # second-arm chain 0.25 rad, total 0.95 rad, still inside the
    # R5-B held-travel pin of 0.70-1.00 rad — instead of adding
    # travel on top. The lead arm keeps its gesture direction; the
    # second arm relaxes toward idle (see _held_arm_pair), so the
    # pose opens instead of one arm flailing. Head/rot/dy terms are
    # unchanged: the legs are never touched, so feet-on-ground is
    # preserved exactly as R5-B left it.
    s_main = _smootherstep((u - 0.10) / 0.55)
    s_creep = _smootherstep((u - 0.60) / 0.40)
    out = dict(filtered)
    if s_main > 0.0 or s_creep > 0.0:
        arm_key, arm_sign, second_key, second_sign = _held_arm_pair(anim, dur)
        elbow_key = {"l_sh": "l_el", "r_sh": "r_el"}[arm_key]
        out[arm_key] = (filtered[arm_key]
                        + arm_sign * (0.32 * s_main + 0.10 * s_creep))
        out[elbow_key] = (filtered[elbow_key]
                          + arm_sign * (0.21 * s_main + 0.07 * s_creep))
        if second_sign != 0.0:
            second_elbow = {"l_sh": "l_el", "r_sh": "r_el"}[second_key]
            out[second_key] = (filtered[second_key]
                               + second_sign * (0.11 * s_main + 0.04 * s_creep))
            out[second_elbow] = (filtered[second_elbow]
                                 + second_sign * (0.08 * s_main + 0.02 * s_creep))
        out["head_tilt"] = filtered["head_tilt"] + 0.18 * s_main + 0.06 * s_creep
        out["rot"] = filtered["rot"] + 0.11 * s_main + 0.04 * s_creep
        out["dy"] = filtered["dy"] + 6.0 * s_main + 2.0 * s_creep
    if _shot_has_aliased_tremble(anim):
        # Band-limited tremble, post-filter, ramped in/out over the
        # shot edges so a cut never starts mid-tremble.
        env = _smootherstep((u - 0.05) / 0.20) * (1.0 - _smootherstep((u - 0.80) / 0.20))
        wob = math.sin(t * 10.0)
        out["dx"] = out["dx"] + 2.2 * wob * env
        out["head_tilt"] = out["head_tilt"] + 0.025 * math.sin(t * 10.0 + 0.7) * env
        out["r_sh"] = out["r_sh"] + 0.03 * wob * env
        out["l_sh"] = out["l_sh"] - 0.03 * wob * env
    # Rebuild-C: the held sweep's dy sink must not push the feet
    # below the ground plane (the sweep never touches the legs, so
    # the clamp only removes the sink/float it introduced).
    out = _clamp_feet_to_ground(out, anim, _planted_line(anim, dur))
    return _clamp_pose(out)


def _apply_action_family_pose(base: dict, anim: str, t: float, u: float,
                              dur: float, family: str, action_text=None) -> dict:
    """Gesture trajectory for one action family over an idle base pose.

    Vocabulary targets (point/shield/walk/run/swim) are sampled from
    the existing compute_pose presets at the same t, so at full blend
    the pose IS that preset, continuous in t. Parametric targets
    (reach/wave/look) are bounded constants. The enter envelope is a
    smootherstep: over the first 65% of the shot for locomotion/swim
    (their preset targets already move continuously), over the first
    80% for the hold-style gestures (reach/wave/point/shield/look).
    Round 4 completed every gesture by 65% of the shot, so the last
    third was nearly static (F3 S10 "wave" = one raised arm held
    still; F4/F3 S09 reach complete by the second 2fps sample). With
    the target itself filtered (the same 9-tap stage, via
    resolve_anim_pose), the blend slope can never step a joint by a
    visible pop; the late-shot creep below keeps the gesture
    travelling after the enter completes instead of freezing.

    Round 8 (stream B): the reach/look families and the point family
    are sampled from explicit keyframe sequences at the frame's own
    shot progress (see ``_sample_gesture_keyframes`` and the
    director's ``_GESTURE_KEYFRAMES`` table) instead of a single
    enter envelope plus creep. The legacy parametric branches below
    remain as fallbacks for when no keyframe table resolves; the
    keyframe path is authoritative whenever it does.

    Rebuild-C: ALL families now resolve through the single verb
    driver (``director_verb_keyframes``): absolute keyframe tables
    for reach/wave/look/shield/freeze, blend-weight sequences for
    locomotion/swim. Absolute sequences are foot-clamped (legs are
    never driven by the knots, so the clamp only removes overlay
    float/sink); freeze keeps its band-limited tremble on top of
    its knots. Point has no weight knots (its sequence is built
    from the idea_point preset at frame time) and falls through
    to the existing point path below.
    """
    _driver = _resolve_verb_driver(action_text, anim)
    if _driver is not None:
        _kind, _drv, _knots = _driver
        if _kind == "absolute":
            _sampled = _sample_gesture_keyframes(_knots, u, base)
            if family == "freeze":
                _env = _smootherstep((u - 0.05) / 0.20) * (1.0 - _smootherstep((u - 0.80) / 0.20))
                _wob = math.sin(t * 10.0)
                _sampled["dx"] = _sampled["dx"] + 2.2 * _wob * _env
                _sampled["head_tilt"] = _sampled["head_tilt"] + 0.025 * math.sin(t * 10.0 + 0.7) * _env
            _ref = _planted_line(anim, dur)
            return _clamp_pose(_clamp_feet_to_ground(_sampled, anim, _ref))
        if _kind == "blend" and _knots is not None:
            _w = _sample_weight_knots(_knots, u)
            _tgt = resolve_anim_pose(_drv, t, dur, action_text=None)
            _out = dict(base)
            for key in _NUMERIC_POSE_KEYS:
                _out[key] = base[key] + (_tgt[key] - base[key]) * _w
            if _w >= 0.5:
                for key in ("eye_mode", "brow_mode", "mouth_mode", "fx"):
                    _out[key] = _tgt[key]
            return _out
    # Hold-style gestures arrive progressively across most of the
    # shot; locomotion presets carry their own continuous motion.
    _enter_span = 0.80 if family in ("reach", "wave", "point", "shield",
                                     "look_up", "look_down") else 0.65
    enter = _smootherstep(u / _enter_span)
    # Late-shot creep: the pose keeps travelling a little after the
    # enter completes, so the last sampled frames still differ.
    creep = _smootherstep((u - 0.60) / 0.40)
    out = dict(base)
    if family == "freeze":
        # Hold the idle stance, but visibly tremble (band-limited,
        # post-filter, ramped at both shot edges).
        env = _smootherstep((u - 0.05) / 0.20) * (1.0 - _smootherstep((u - 0.80) / 0.20))
        wob = math.sin(t * 10.0)
        out["dx"] = base["dx"] + 2.2 * wob * env
        out["head_tilt"] = base["head_tilt"] + 0.025 * math.sin(t * 10.0 + 0.7) * env
        return out
    # Round 8 keyframe sequences (reach / look): sample the director's
    # keyframe table at this frame's u. The sequence exists for the
    # whole shot — lift, extend, arrive — and survives the video path
    # because it is the pose itself at every frame time, not a static
    # overlay whose footprint the OTS crop can eat. Falls through to
    # the legacy parametric branches below only when no table
    # resolves for this action line.
    if family in ("reach", "look_up", "look_down"):
        resolved = _resolve_gesture_keyframes(action_text, anim)
        if resolved is not None:
            _fam, keyframes = resolved
            return _sample_gesture_keyframes(keyframes, u, base)
    # Round 8 keyframe sequence (point): arrive at the idea_point
    # preset by mid-shot, then re-extend in two beats to the end of
    # the shot, so the pointing hand keeps travelling in the last
    # third instead of freezing on arrival (the R6-F defect). The
    # keyframes are built from the filtered preset pose at this
    # frame's t, so the point geometry itself is unchanged from the
    # legacy blend (r_sh 0.02 / r_el 0.10 at arrival); only the
    # time shape is a keyframe sequence. Falls through to the legacy
    # blend if the preset pose cannot be resolved.
    if family == "point":
        tgt = resolve_anim_pose("idea_point", t, dur, action_text=None)
        if tgt is not None:
            # The pointing arm is already near-full extension at
            # arrival (the preset's straight level arm), so further
            # joint rotation alone barely moves the hand in screen
            # space (15 px over the last third, measured). The
            # re-extension beats therefore arc the straight arm up
            # AND lean/shift the body toward the target (rot/dx) —
            # the same lean a person makes when insisting on a
            # point — so the hand keeps travelling to the end of
            # the shot instead of freezing on arrival (R6-F).
            _ext1 = {"r_sh": -0.20, "r_el": -0.14, "l_sh": 0.14,
                     "l_el": 0.10, "head_tilt": -0.06, "dy": 3.0,
                     "rot": 0.06, "dx": 8.0}
            _ext2 = {"r_sh": -0.34, "r_el": -0.22, "l_sh": 0.20,
                     "l_el": 0.14, "head_tilt": -0.08, "dy": 4.0,
                     "rot": 0.12, "dx": 16.0}
            _tgt_keys = {key: tgt[key] for key in _NUMERIC_POSE_KEYS}
            _knots = (
                (0.00, {}),
                (0.45, dict(_tgt_keys)),
                (0.75, {key: _tgt_keys[key] + _ext1.get(key, 0.0)
                        for key in _NUMERIC_POSE_KEYS}),
                (1.00, {key: _tgt_keys[key] + _ext2.get(key, 0.0)
                        for key in _NUMERIC_POSE_KEYS}),
            )
            out = _sample_gesture_keyframes(_knots, u, base)
            if u >= 0.40:
                for key in ("eye_mode", "brow_mode", "mouth_mode", "fx"):
                    out[key] = tgt[key]
            # Rebuild-C: the point sequence drives arms/head only, so
            # its feet stay planted like every other absolute
            # sequence (the legacy path returned unclamped).
            return _clamp_pose(_clamp_feet_to_ground(
                out, anim, _planted_line(anim, dur)))
    if family in ("point", "shield", "locomotion", "locomotion_fast", "swim"):
        preset = {"point": "idea_point", "shield": "shield_duck",
                  "locomotion": "walk_casual", "locomotion_fast": "run_fast",
                  "swim": "swim_tread"}[family]
        # Filtered target (action_text=None: no re-entry into a family
        # overlay — the preset's own travel test decides). Blending
        # two filtered poses keeps every frame-to-frame step bounded.
        tgt = resolve_anim_pose(preset, t, dur, action_text=None)
        for key in _NUMERIC_POSE_KEYS:
            out[key] = base[key] + (tgt[key] - base[key]) * enter
        if enter >= 0.5:
            for key in ("eye_mode", "brow_mode", "mouth_mode", "fx"):
                out[key] = tgt[key]
        if family in ("point", "shield"):
            out["head_tilt"] = out["head_tilt"] + 0.12 * creep
            out["dy"] = out["dy"] + 6.0 * creep
        if family == "point":
            # Round 6 (R6-F): a point on a generic idle anim arrived
            # via the enter blend and then froze — only head/dy
            # crept, so the pointing hand itself was static for the
            # last third of the shot. The pointing arm is the FRONT
            # (right) arm: it carries the index finger in
            # draw_stickman_on_image and the hand prop. It keeps
            # extending away from idle after arrival (same
            # direction the held-pose lead arm uses), while the
            # other arm relaxes a little toward idle — the same
            # two-arm opening as the held branch, at smaller
            # amplitude so the arrived point pose is not destroyed.
            # Creep is 0 until 60% of the shot, so arrival is
            # untouched and the motion stays one smooth arc.
            out["r_sh"] = out["r_sh"] - 0.18 * creep
            out["r_el"] = out["r_el"] - 0.12 * creep
            out["l_sh"] = out["l_sh"] + 0.12 * creep
            out["l_el"] = out["l_el"] + 0.08 * creep
        return out
    if family == "reach":
        # Legacy fallback (round 8: the keyframe path above is
        # authoritative when it resolves). Kept so a reach line
        # without a director keyframe table still gestures.
        tgt_joints = {"l_sh": 0.30, "l_el": 0.85, "r_sh": 0.10, "r_el": 0.85,
                      "l_hip": 1.70, "l_kn": 1.64, "r_hip": 1.44, "r_kn": 1.50}
        for key, val in tgt_joints.items():
            out[key] = base[key] + (val - base[key]) * enter
        out["head_tilt"] = base["head_tilt"] + (-0.06 - base["head_tilt"]) * enter
        out["rot"] = base["rot"] + (0.08 - base["rot"]) * enter
        out["dy"] = base["dy"] + (6.0 - base["dy"]) * enter
        # Sustain: keep reaching a little further as the shot runs.
        # The visible (front) arm carries the late travel: in
        # over-the-shoulder views the back arm is occluded by the
        # torso, so a creep confined to the back arm would be
        # invisible.
        # Round 7 (R7-B): pixel repro of F4 S09 (probe_repro /
        # probe_region, until-r7/B) proved the R6-F creep could not
        # save the gesture: at the 2fps inspector samples BOTH
        # hands sit outside the OTS camera window (L hand off the
        # left edge at u=0.10 and below the bottom edge at u=0.50,
        # R hand past the right edge at u=0.50 and u=0.90), so the
        # gesture's pixel footprint is 0.00% of the frame's centre
        # box — the readable actor mass is pixel-identical with
        # and without the action line, although joint travel is
        # 4.3 rad. The eater is the OTS framing geometry (actor
        # scale 3.25 on a 771 px crop window), not the overlay
        # gate or its timing. Two facing-invariant corrections,
        # measured against that repro:
        # * The enter targets are RAISED and slightly FLEXED
        #   (was 0.45/0.55 and 0.25/0.35: arms out low and wide,
        #   hands at maximum horizontal extension, past the crop
        #   edges). Hands now arrive near shoulder height with
        #   the elbow bent, so the hand path crosses the crop
        #   window instead of skirting its edges; in front/side
        #   views the same pose reads as reaching at chest/face
        #   height, which is the gesture's meaning.
        # * The creep starts at 30% of the shot (was 60%) and the
        #   front elbow FLEXES as the shoulder rises (was
        #   straightening, which pushed the hand further out
        #   past the right edge as cos grew). Rising + flexing
        #   pulls the visible hand up and IN toward the frame
        #   centre as the shot runs, instead of out of frame.
        #   The back arm keeps straightening (the two-arm opening
        #   shape is preserved). The peak 30 fps joint step is
        #   ~0.11 rad, unchanged from f73a64a (0.108 measured):
        #   it is the mid-slope of the enter smootherstep, a
        #   continuous sweep, not a frame jump — the 0.05 pin
        #   from round 4 scoped the held-pose branch only and
        #   never applied to this family blend.
        reach_creep = _smootherstep((u - 0.30) / 0.70)
        out["r_sh"] = out["r_sh"] - 0.40 * reach_creep
        out["l_sh"] = out["l_sh"] - 0.40 * reach_creep
        out["r_el"] = out["r_el"] + 0.35 * reach_creep
        out["l_el"] = out["l_el"] - 0.22 * reach_creep
        out["head_tilt"] = out["head_tilt"] + 0.10 * reach_creep
        out["rot"] = out["rot"] + 0.03 * reach_creep
        return out
    if family == "wave":
        for key, val in (("r_sh", -1.00), ("r_el", -1.40),
                         ("l_sh", 2.08), ("l_el", 2.35)):
            out[key] = base[key] + (val - base[key]) * enter
        # Band-limited wave rock once the arm is up (6 rad/s samples
        # cleanly at 30 fps; the rock rides the enter envelope, so it
        # persists to the end of the shot instead of settling into a
        # held arm). Round 4 rocked 0.30 rad on the shoulder: at 2fps
        # sampling the arm read as raised-and-still. 0.42 rad swings
        # the hand ~1.4x further per rock while the steepest
        # frame-to-frame step stays far below the family pin (0.45).
        rock = 0.42 * math.sin(t * 6.0) * enter
        out["r_sh"] = out["r_sh"] + rock
        out["r_el"] = out["r_el"] + 0.34 * math.sin(t * 6.0) * enter
        return out
    if family in ("look_up", "look_down"):
        # Legacy fallback (round 8: the keyframe path above is
        # authoritative when it resolves).
        head = -0.15 if family == "look_up" else 0.15
        dy = -4.0 if family == "look_up" else 6.0
        out["head_tilt"] = base["head_tilt"] + (head - base["head_tilt"]) * enter
        out["dy"] = base["dy"] + (dy - base["dy"]) * enter
        # The gaze keeps drifting a little after arrival, so the
        # last third of the shot is not a held stare.
        drift = 0.06 if family == "look_up" else -0.06
        out["head_tilt"] = out["head_tilt"] - drift * creep
        out["dy"] = out["dy"] + (-3.0 if family == "look_up" else 3.0) * creep
        return out
    return out


def resolve_anim_pose(anim: str, t: float, dur: Optional[float] = None, action_text=None) -> dict:
    """Pose for rendering at time ``t`` within a shot of length ``dur``.

    ``compute_pose`` itself stays a pure pose-at-time function (the JS mirror
    cross-test targets it directly). This wrapper only adds the end-of-shot
    behavior: for a one-shot reaction anim, once ``t`` passes its active
    window the main pose freezes at the end pose and blends into
    ``idle_breathe`` over :data:`ANIM_BLEND_SECONDS`, so the actor keeps
    breathing instead of freezing on the decay tail for the rest of the shot.
    With ``dur`` unknown (previews, thumbnails) the raw pose is returned.

    Stream C (until-done): when ``dur`` is known this is the render path,
    so the pose also passes through ONE temporal mechanism shared by
    every anim, instead of per-anim patches:

    * a 9-tap binomial filter over ±4 frames (1/30 s): a pose is a
      function of time, and consecutive frames must show continuous
      motion. High-frequency tremble terms (sin(t*44), sin(t*36),
      ...) step ~1 rad per frame at 30 fps and alias into judder;
      the filter attenuates exactly the frequencies that cannot be
      sampled smoothly, spreads one-shot anims' segment joins
      (trip_fall's fall->lying join jumps ~49 px raw) over 8 frames
      instead of one, while leaving walk/run cycles (~5-12 rad/s)
      at ~86% amplitude, and categorical modes (eye/brow/mouth)
      are taken from the centre sample, never averaged.
    * frozen-pose breathing: a pose whose numeric joints are
      time-invariant over two probe offsets (lie_flat_floor,
      shield_duck, facepalm-style held poses) gets a small
      continuous breathing offset, so no rendered actor is ever
      pixel-frozen while the camera moves. Under time_freeze the
      caller passes a constant ``t``, so the breathing term is
      constant too and the freeze is preserved.

    Round 4 (stream B): after the filter + breathing above, the pose
    passes through shot-phase keyframe interpolation (see
    :func:`_apply_shot_pose_keyframes`): held poses gain a slow
    monotonic lean, aliased tremble returns band-limited, and an
    explicit ``action_text`` (action_description / visual_action —
    never narration) overlays a gesture trajectory onto a generic
    idle anim. ``compute_pose`` itself is untouched, so the JS mirror
    and every compute_pose pin keep passing.
    """
    if dur is None:
        return compute_pose(anim, t)

    def _at(tt: float) -> dict:
        if anim not in ANIM_BLEND_TO_IDLE:
            return compute_pose(anim, tt)
        active = ANIM_DURATIONS.get(anim)
        if active is None or tt <= active:
            return compute_pose(anim, tt)
        over = tt - active
        w = min(1.0, over / ANIM_BLEND_SECONDS)
        main = compute_pose(anim, active)
        idle = compute_pose("idle_breathe", over)
        blended = dict(main)
        for key in _NUMERIC_POSE_KEYS:
            blended[key] = main[key] * (1.0 - w) + idle[key] * w
        if w >= 0.5:
            for key in ("eye_mode", "brow_mode", "mouth_mode", "fx"):
                blended[key] = idle[key]
        blended["t"] = tt
        return blended

    centre = _at(t)
    # 9-tap binomial filter, ±4 frames at 30 fps. A pose is a
    # function of time, and consecutive frames must show continuous
    # motion: the filter attenuates exactly the frequencies that
    # cannot be sampled smoothly (tremble terms at 28-44 rad/s step
    # ~1 rad per frame and alias into judder) and spreads the
    # segment joins of one-shot anims (trip_fall's fall->lying join
    # jumps ~49 px in the raw pose) over 8 frames instead of one,
    # while leaving walk/run cycles (~5-12 rad/s) at ~86% amplitude.
    # Categorical modes (eye/brow/mouth) are taken from the centre
    # sample, never averaged.
    _h = 1.0 / 30.0
    _taps = (1.0, 8.0, 28.0, 56.0, 70.0, 56.0, 28.0, 8.0, 1.0)
    _tap_sum = sum(_taps)
    _samples = [_at(max(0.0, t + k * _h)) for k in (-4, -3, -2, -1, 0, 1, 2, 3, 4)]
    filtered = dict(centre)
    for key in _NUMERIC_POSE_KEYS:
        filtered[key] = sum(w * s[key] for w, s in zip(_taps, _samples)) / _tap_sum
    filtered["t"] = t
    # Frozen-pose breathing (see docstring).
    _p0 = _at(max(0.0, t))
    _p1 = _at(t + 0.12)
    _p2 = _at(t + 0.31)
    if all(
        max(abs(_p1[k] - _p0[k]), abs(_p2[k] - _p0[k])) < 1e-9
        for k in _NUMERIC_POSE_KEYS
    ):
        filtered["dy"] = filtered["dy"] + 3.0 * math.sin(t * 2.8)
        filtered["head_tilt"] = filtered["head_tilt"] + 0.03 * math.sin(t * 1.9)
        filtered["string_swing"] = filtered["string_swing"] + 0.08 * math.sin(t * 2.8)
    # Shot-phase pose keyframes (round 4, stream B): interpolation over
    # the filtered pose only — the filter above is the single smoothing
    # stage, overlays are slow envelopes / band-limited terms, so the
    # two mechanisms cooperate instead of double-smoothing the pose.
    return _apply_shot_pose_keyframes(filtered, anim, t, dur, action_text)


HAND_PROPS = {
    "auto": "Tự động theo hành động",
    "none": "Tay không",
    "smartphone": "Điện thoại (Smartphone)",
    "coffee_mug": "Cốc cà phê nóng",
    "laptop": "Laptop làm việc",
    "pizza_slice": "Miếng Pizza / Bánh",
    "cash_wad": "Xấp tiền đô la",
    "dumbbell": "Tạ tay phòng Gym",
    "book_doc": "Sách / Hồ sơ",
    "magnifying_glass": "Kính lúp soi chi tiết",
    "umbrella": "Ô dù che mưa",
    "flashlight": "Đèn pin chiếu sáng",
    "pointer_stick": "Gậy chỉ bảng thuyết trình",
}

CHARACTER_OPTIONS = {
    "hoodie_colors": [
        {"id": "crimson", "hex": "#e8263e", "label": "Đỏ Crimson"},
        {"id": "cobalt", "hex": "#2563eb", "label": "Xanh dương"},
        {"id": "amber", "hex": "#eab308", "label": "Vàng rực"},
        {"id": "obsidian", "hex": "#18181b", "label": "Đen than"},
        {"id": "tangerine", "hex": "#f97316", "label": "Cam năng lượng"},
    ],
    "eye_styles": {
        "oval": "Mắt Oval 2D",
        "wide_cartoon": "Tròng trắng to",
        "dot": "Chấm tối giản",
    },
    "accessories": {
        "none": "Không phụ kiện",
        "glasses": "Kính râm / Kính cận",
        "headband": "Băng đô thể thao",
        "crown": "Vương miện vàng",
        "cap": "Mũ lưỡi trai",
    },
    "scale_range": {"min": 0.80, "max": 1.30, "step": 0.05, "default": 1.05},
    "default": {
        "hoodie_color": "#e8263e",
        "eye_style": "oval",
        "accessory": "none",
        "scale": 1.05,
    },
}

_PRESET_HEX_MAP = {
    "crimson": "#e8263e",
    "red": "#e8263e",
    "cobalt": "#2563eb",
    "blue": "#2563eb",
    "amber": "#eab308",
    "yellow": "#eab308",
    "obsidian": "#18181b",
    "black": "#18181b",
    "tangerine": "#f97316",
    "orange": "#f97316",
}


def _resolve_hoodie_palette(color_val: Optional[str]) -> tuple[tuple, tuple, tuple]:
    """Resolve hex or preset name into (main_rgba, dark_rgba, highlight_rgba)."""
    raw = (color_val or "#e8263e").strip().lower()
    hex_str = _PRESET_HEX_MAP.get(raw, raw)
    if not hex_str.startswith("#"):
        hex_str = "#e8263e"
    h = hex_str.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    try:
        if len(h) != 6:
            raise ValueError
        r = int(h[0:2], 16)
        g = int(h[2:4], 16)
        b = int(h[4:6], 16)
    except ValueError:
        r, g, b = 232, 38, 62

    main = (r, g, b, 255)
    luma = 0.299 * r + 0.587 * g + 0.114 * b
    if luma < 45:
        # Dark obsidian hoodie needs lighter shade/hi for readable cel folds
        dark = (max(8, int(r * 0.55)), max(10, int(g * 0.55)), max(14, int(b * 0.60)), 255)
        hi = (min(255, r + 42), min(255, g + 46), min(255, b + 56), 255)
    else:
        dark = (max(0, int(r * 0.68)), max(0, int(g * 0.62)), max(0, int(b * 0.66)), 255)
        hi = (
            min(255, int(r + (255 - r) * 0.34)),
            min(255, int(g + (255 - g) * 0.34)),
            min(255, int(b + (255 - b) * 0.34)),
            255,
        )
    return main, dark, hi


def _knee_bend(swing: float, bent: float, straight: float) -> float:
    """Knee bend that follows the leg swing CONTINUOUSLY.

    The old ``bent if swing < 0 else straight`` ternary jumped by
    (bent - straight) radians the instant the swing crossed zero —
    the knee snapped every half stride at any frame rate. This
    smoothsteps the blend over a 0.7-wide swing window centred on
    zero, so the knee eases between bent and straight with bounded
    velocity. ``swing`` is the signed leg swing; the caller passes
    ``-swing`` for the opposite leg, exactly as before.
    """
    u = (swing + 0.35) / 0.7
    u = 0.0 if u < 0.0 else (1.0 if u > 1.0 else u)
    s = u * u * (3.0 - 2.0 * u)
    return bent + (straight - bent) * s


def compute_pose(anim: str, t: float) -> dict:
    dx = 0.0
    dy = 0.0
    rot = 0.0
    sx_mod = 1.0  # Squash & stretch X
    sy_mod = 1.0  # Squash & stretch Y
    eye_mode = "normal"
    brow_mode = "neutral"  # neutral | shocked | worried | angry | happy
    mouth_mode = "none"    # none | smile | open_shock | scream_wide | wavy_scared | grit_angry | chew | talk_pulse | snore_o | sad_arc
    fx = None

    if (t % 2.8) > 2.66:
        eye_mode = "blink"

    l_sh, l_el = 2.15, 2.35
    r_sh, r_el = 0.99, 0.79
    l_hip, l_kn = 1.72, 1.65
    r_hip, r_kn = 1.42, 1.49
    head_tilt = 0.0
    string_swing = 0.0

    if anim == "shock_jump":
        eye_mode = "wide"
        brow_mode = "shocked"
        fx = "shock_lines"
        if t < 0.24:
            p = t / 0.24
            dy = 26 * p
            sx_mod = 1.0 + 0.14 * p
            sy_mod = 1.0 - 0.12 * p
            l_hip, l_kn = 2.12, 1.08
            r_hip, r_kn = 1.02, 2.06
            l_sh, l_el = 2.32, 2.62
            r_sh, r_el = 0.82, 0.52
        elif t < 0.96:
            p = (t - 0.24) / 0.72
            arc = math.sin(p * math.pi)
            dy = -142 * arc
            sx_mod = 1.0 - 0.08 * arc
            sy_mod = 1.0 + 0.10 * arc
            l_sh, l_el = -2.35, -1.12
            r_sh, r_el = -0.79, -2.02
            l_hip, l_kn = 1.95 + 0.25 * arc, 1.35
            r_hip, r_kn = 1.19 - 0.25 * arc, 1.79
            head_tilt = 0.11 * math.sin(t * 22)
            string_swing = -0.65 * math.cos(p * math.pi)
        else:
            age = t - 0.96
            squash = math.exp(-age * 7.0) * math.cos(age * 18.0)
            sx_mod = 1.0 + 0.11 * squash
            sy_mod = 1.0 - 0.10 * squash
            dx = math.sin(t * 28) * 3.5 * math.exp(-age * 0.7)
            dy = abs(math.sin(age * 5.0)) * -12
            l_sh, l_el = -2.25 + 0.14 * math.sin(t * 10), -1.05
            r_sh, r_el = -0.89 - 0.14 * math.sin(t * 10), -2.09
            string_swing = 0.25 * math.sin(t * 14)

    elif anim == "float_panic":
        eye_mode = "wide"
        brow_mode = "worried"
        fx = "float_sparkles"
        rise = min(1.0, t / 1.8)
        dy = -42 - 98 * rise + 24 * math.sin(t * 2.6)
        dx = 34 * math.sin(t * 1.7)
        rot = 0.32 * math.sin(t * 2.1)
        l_sh = -2.2 + 0.75 * math.sin(t * 9.5)
        l_el = l_sh - 0.55 * math.cos(t * 9.5)
        r_sh = -0.94 - 0.75 * math.cos(t * 9.5)
        r_el = r_sh + 0.55 * math.sin(t * 9.5)
        l_hip = 1.85 + 0.45 * math.sin(t * 8.0)
        l_kn = l_hip + 0.35
        r_hip = 1.29 - 0.45 * math.sin(t * 8.0)
        r_kn = r_hip - 0.35
        string_swing = 0.7 * math.sin(t * 5.5)

    elif anim == "run_fast":
        brow_mode = "angry"
        fx = "speed_lines"
        w = t * 11.8 + 0.78
        dy = -16 * abs(math.sin(w))
        dx = 14 * math.sin(t * 2.5)
        rot = 0.24
        swing = math.sin(w)
        l_hip = 1.54 + 0.78 * swing
        l_kn = l_hip + _knee_bend(swing, 0.85, 0.20)
        r_hip = 1.54 - 0.78 * swing
        r_kn = r_hip + _knee_bend(-swing, 0.85, 0.20)
        l_sh = 1.57 - 0.86 * swing
        l_el = l_sh - 0.82
        r_sh = 1.57 + 0.86 * swing
        r_el = r_sh - 0.82
        string_swing = -0.55 + 0.3 * math.sin(w)

    elif anim == "trip_fall":
        if t < 0.75:
            brow_mode = "angry"
            w = t * 13.0
            dx = -70 + 95 * (t / 0.75)
            dy = -16 * abs(math.sin(w))
            rot = 0.2
            swing = math.sin(w)
            l_hip, l_kn = 1.57 + 0.75 * swing, 1.9
            r_hip, r_kn = 1.57 - 0.75 * swing, 1.9
            l_sh, l_el = 1.57 - 0.8 * swing, 1.0
            r_sh, r_el = 1.57 + 0.8 * swing, 1.0
            string_swing = -0.45
        elif t < 1.28:
            p = (t - 0.75) / 0.53
            eye_mode = "wide"
            brow_mode = "shocked"
            dx = 25 + 30 * p
            dy = -98 * math.sin(p * math.pi) + 88 * (p ** 2)
            rot = 0.2 + p * 1.32
            l_sh, l_el = -2.4, -2.7
            r_sh, r_el = -0.7, -0.4
            l_hip, l_kn = 0.6, 0.9
            r_hip, r_kn = 1.1, 1.4
            string_swing = -0.9
        else:
            age = t - 1.28
            eye_mode = "dizzy"
            brow_mode = "worried"
            fx = "impact_dust"
            bounce = math.exp(-age * 6.0) * abs(math.sin(age * 14)) * -24
            imp_sq = math.exp(-age * 8.0)
            sx_mod = 1.0 + 0.16 * imp_sq
            sy_mod = 1.0 - 0.14 * imp_sq
            dx = 55
            dy = 128 + bounce
            rot = 1.48
            l_sh, l_el = -2.1, -1.6
            r_sh, r_el = 0.6, 1.1
            l_hip, l_kn = 1.7 + 0.1 * math.sin(t * 6), 2.1
            r_hip, r_kn = 1.4, 1.8

    elif anim == "panic_wave":
        eye_mode = "wide"
        brow_mode = "worried"
        fx = "shock_lines"
        dx = 52 * math.sin(t * 4.2)
        dy = -15 * abs(math.sin(t * 8.4))
        rot = 0.12 * math.cos(t * 4.2)
        l_sh = -2.35 + 0.55 * math.sin(t * 15.0)
        l_el = l_sh + 0.35 * math.cos(t * 15.0)
        r_sh = -0.79 - 0.55 * math.sin(t * 15.0)
        r_el = r_sh - 0.35 * math.cos(t * 15.0)
        swing = math.sin(t * 8.4)
        l_hip, l_kn = 1.57 + 0.45 * swing, 1.75
        r_hip, r_kn = 1.57 - 0.45 * swing, 1.75
        string_swing = 0.5 * math.sin(t * 12.0)

    elif anim == "fly_sky":
        eye_mode = "happy"
        brow_mode = "happy"
        fx = "speed_lines_up"
        dy = -32 - 60 * math.sin(min(t, 2.5) * 0.9) + 14 * math.sin(t * 5.0)
        dx = 18 * math.sin(t * 2.4)
        rot = 0.08 * math.sin(t * 2.4)
        l_sh, l_el = 2.2, 2.7
        r_sh, r_el = -1.52, -1.55
        l_hip, l_kn = 1.68, 2.25
        r_hip, r_kn = 1.48, 1.55
        string_swing = 0.45 + 0.2 * math.sin(t * 16.0)

    elif anim == "freefall":
        eye_mode = "wide"
        brow_mode = "shocked"
        mouth_mode = "open_shock"
        fx = "speed_lines_fall"
        dx = 22 * math.sin(t * 3.8)
        dy = 16 * math.cos(t * 4.5)
        rot = 1.85 + 0.32 * math.sin(t * 5.8)
        l_sh = -2.2 + 0.65 * math.sin(t * 17.0)
        l_el = l_sh + 0.4 * math.cos(t * 17.0)
        r_sh = -0.9 - 0.65 * math.cos(t * 17.0)
        r_el = r_sh - 0.4 * math.sin(t * 17.0)
        l_hip = 1.2 + 0.55 * math.sin(t * 15.0)
        l_kn = l_hip + 0.45
        r_hip = 1.9 - 0.55 * math.cos(t * 15.0)
        r_kn = r_hip + 0.45
        string_swing = -0.85 + 0.35 * math.sin(t * 22.0)

    elif anim == "idea_point":
        brow_mode = "happy"
        fx = "idea_bulb"
        dy = -6 * abs(math.sin(t * 3.0))
        head_tilt = -0.08 + 0.05 * math.sin(t * 3.0)
        # Fidelity Round 5: hold the point, don't wave. The Round 3 pose
        # still read as a wave in some shots: the arm sloped UP to chin
        # height (r_sh -0.35), rocked at 5 rad/s, and the other arm hung
        # angled outward. The pointing arm is now level/slightly down
        # (hand at shoulder height, finger aiming at the target below
        # eye level), FROZEN (no oscillation — a held point, unlike
        # panic_wave's 15 rad/s rock), and the other arm hangs straight
        # down close to the body. Mirrored in static/stickman_preview.js.
        l_sh, l_el = 1.75, 1.85
        r_sh, r_el = 0.02, 0.10
        string_swing = 0.12 * math.sin(t * 4.0)

    elif anim == "hungry_clutch":
        eye_mode = "tired"
        brow_mode = "worried"
        fx = "hunger_waves"
        rumble = math.sin(t * 22.0)
        dx = 2.8 * rumble
        dy = 14 + 4 * math.sin(t * 4.5)
        rot = 0.18 + 0.04 * math.sin(t * 6.5)
        head_tilt = 0.10 + 0.05 * math.sin(t * 5.0)
        l_hip, l_kn = 1.78, 1.50
        r_hip, r_kn = 1.40, 1.18
        l_sh, l_el = 1.32, 0.22 + 0.12 * math.sin(t * 10.0)
        r_sh, r_el = 1.82, 2.92 - 0.12 * math.sin(t * 10.0)
        string_swing = 0.18 * math.sin(t * 10.0)

    elif anim == "exhausted_collapse":
        eye_mode = "tired"
        brow_mode = "worried"
        fx = "sweat_drop"
        drop = min(1.0, t / 0.45)
        ease = 1.0 - (1.0 - drop) ** 2
        dy = 98 * ease + (3.5 * math.sin(t * 2.4) if drop >= 1.0 else 0.0)
        rot = 0.44 * ease + 0.03 * math.sin(t * 2.4)
        sx_mod = 1.0 + 0.07 * ease
        sy_mod = 1.0 - 0.07 * ease
        head_tilt = 0.22 * ease
        l_hip, l_kn = 1.72 + 0.65 * ease, 1.65 - 0.92 * ease
        r_hip, r_kn = 1.42 + 0.72 * ease, 1.49 - 0.88 * ease
        l_sh, l_el = 1.85 - 0.22 * ease, 1.62
        r_sh, r_el = 1.25 + 0.22 * ease, 1.52
        string_swing = 0.22 * ease

    elif anim == "shiver_freeze":
        eye_mode = "wide"
        brow_mode = "worried"
        fx = "freeze_chill"
        dx = 6.5 * math.sin(t * 44.0)
        dy = 10 + 2.0 * abs(math.sin(t * 22.0))
        sx_mod = 0.94
        sy_mod = 1.03
        head_tilt = 0.07 * math.sin(t * 36.0)
        l_hip, l_kn = 1.65, 1.72
        r_hip, r_kn = 1.49, 1.42
        l_sh, l_el = 1.20, -0.35 + 0.08 * math.sin(t * 34.0)
        r_sh, r_el = 1.94, 3.49 - 0.08 * math.sin(t * 34.0)
        string_swing = 0.35 * math.sin(t * 30.0)

    elif anim == "mind_blown":
        eye_mode = "wide"
        brow_mode = "shocked"
        fx = "mind_burst"
        dx = 4.5 * math.sin(t * 28.0)
        dy = -8 + 5 * math.sin(t * 14.0)
        head_tilt = 0.13 * math.sin(t * 18.0)
        sx_mod = 1.0 + 0.04 * math.sin(t * 20.0)
        sy_mod = 1.0 - 0.04 * math.sin(t * 20.0)
        l_sh, l_el = -2.35, -0.72 + 0.12 * math.sin(t * 16.0)
        r_sh, r_el = -0.79, -2.42 - 0.12 * math.sin(t * 16.0)
        l_hip, l_kn = 1.78, 1.62
        r_hip, r_kn = 1.36, 1.52
        string_swing = 0.4 * math.sin(t * 18.0)

    elif anim == "holding_eat":
        bite = 0.5 + 0.5 * math.sin(t * 7.5)
        eye_mode = "happy" if bite > 0.6 else "normal"
        brow_mode = "happy"
        fx = "eat_prop"
        dy = -5 * bite
        head_tilt = -0.10 * bite
        l_sh, l_el = 2.05, 2.45
        r_sh = 0.72 - 0.52 * bite
        r_el = -1.62 - 0.62 * bite
        l_hip, l_kn = 1.70, 1.64
        r_hip, r_kn = 1.44, 1.50
        string_swing = 0.14 * math.sin(t * 7.5)

    elif anim == "celebrate_jump":
        eye_mode = "happy"
        brow_mode = "happy"
        fx = "confetti_burst"
        jump_phase = abs(math.sin(t * 4.8))
        dy = -118 * jump_phase
        sx_mod = 1.0 - 0.08 * jump_phase
        sy_mod = 1.0 + 0.10 * jump_phase
        head_tilt = 0.09 * math.sin(t * 9.6)
        l_sh = -2.26 + 0.24 * math.sin(t * 9.6)
        l_el = -2.14
        r_sh = -0.88 - 0.24 * math.sin(t * 9.6)
        r_el = -1.00
        l_hip, l_kn = 1.92 + 0.26 * jump_phase, 1.65
        r_hip, r_kn = 1.22 - 0.26 * jump_phase, 1.49
        string_swing = -0.45 * math.sin(t * 9.6)

    elif anim == "typing_furious":
        brow_mode = "angry"
        mouth_mode = "grit_angry"
        fx = "sweat_drop"
        dy = 10 + 3.5 * math.sin(t * 20.0)
        rot = 0.18
        head_tilt = 0.14
        l_hip, l_kn = 1.72, 1.60
        r_hip, r_kn = 1.42, 1.50
        l_sh, l_el = 1.24, -0.18 + 0.22 * math.sin(t * 24.0)
        r_sh, r_el = 1.08, -0.18 - 0.22 * math.sin(t * 24.0)
        string_swing = 0.25 * math.sin(t * 14.0)

    elif anim == "scroll_phone":
        mouth_mode = "smile"
        head_tilt = 0.14 + 0.04 * math.sin(t * 2.5)
        l_sh, l_el = 2.08, 2.35
        r_sh, r_el = 0.92, -0.55 + 0.12 * math.sin(t * 7.5)
        string_swing = 0.06 * math.sin(t * 3.0)

    elif anim == "drink_coffee":
        sip = 0.5 + 0.5 * math.sin(t * 3.6)
        eye_mode = "happy" if sip > 0.65 else "normal"
        brow_mode = "happy"
        mouth_mode = "smile"
        head_tilt = -0.14 * sip
        l_sh, l_el = 2.05, 2.40
        r_sh = 0.85 - 0.45 * sip
        r_el = -1.45 - 0.55 * sip
        string_swing = 0.1 * math.sin(t * 3.6)

    elif anim == "lift_heavy":
        strain = 0.5 + 0.5 * math.sin(t * 5.2)
        eye_mode = "wide"
        brow_mode = "angry"
        mouth_mode = "grit_angry"
        fx = "sweat_drop"
        dy = 16 - 24 * strain
        sx_mod = 1.0 + 0.10 * (1 - strain)
        sy_mod = 1.0 - 0.08 * (1 - strain)
        dx = 3.5 * math.sin(t * 34.0)
        l_sh, l_el = -1.85 - 0.45 * strain, -1.55
        r_sh, r_el = -1.29 + 0.45 * strain, -1.59
        l_hip, l_kn = 2.02, 1.18
        r_hip, r_kn = 1.12, 1.96
        string_swing = 0.35 * math.sin(t * 10.0)

    elif anim == "sleep_snore":
        eye_mode = "blink"
        mouth_mode = "snore_o"
        fx = "zzz_sleep"
        dy = 18 + 6 * math.sin(t * 2.2)
        rot = 0.16 * math.sin(t * 1.1)
        head_tilt = 0.24 + 0.08 * math.sin(t * 2.2)
        l_sh, l_el = 2.15, 2.45
        r_sh, r_el = 0.99, 0.72

    elif anim == "read_shock":
        eye_mode = "wide"
        brow_mode = "shocked"
        mouth_mode = "open_shock"
        fx = "shock_lines"
        dy = -8 * math.exp(-t * 2.0)
        head_tilt = -0.10
        l_sh, l_el = 1.45, 0.35
        r_sh, r_el = 1.10, -0.55

    elif anim == "facepalm":
        eye_mode = "tired"
        brow_mode = "worried"
        mouth_mode = "sad_arc"
        head_tilt = 0.22 + 0.04 * math.sin(t * 4.0)
        dy = 10
        l_sh, l_el = 2.15, 2.35
        r_sh, r_el = -0.85, -2.35

    elif anim == "cry_fountain":
        eye_mode = "tired"
        brow_mode = "worried"
        mouth_mode = "scream_wide"
        fx = "tear_streams"
        dy = 12 + 5 * abs(math.sin(t * 11.0))
        dx = 3 * math.sin(t * 24.0)
        l_sh, l_el = -1.65, -0.45
        r_sh, r_el = -1.49, -2.69

    elif anim == "laugh_belly":
        eye_mode = "happy"
        brow_mode = "happy"
        mouth_mode = "scream_wide"
        bounce = abs(math.sin(t * 10.0))
        dy = -16 * bounce
        rot = -0.12 + 0.08 * math.sin(t * 10.0)
        head_tilt = -0.22
        l_sh, l_el = 1.65, 0.55
        r_sh, r_el = 1.25, 2.55

    elif anim == "rage_stomp":
        eye_mode = "wide"
        brow_mode = "angry"
        mouth_mode = "scream_wide"
        fx = "rage_steam"
        stomp = abs(math.sin(t * 9.0))
        dy = -26 * stomp
        dx = 6 * math.sin(t * 32.0)
        l_sh, l_el = 2.45, 2.85
        r_sh, r_el = 0.69, 0.29
        l_hip, l_kn = 1.85 + 0.35 * stomp, 1.35
        r_hip, r_kn = 1.29 - 0.35 * stomp, 1.79

    elif anim == "dizzy_stars":
        eye_mode = "dizzy"
        brow_mode = "worried"
        mouth_mode = "wavy_scared"
        fx = "dizzy_orbit"
        dx = 16 * math.sin(t * 2.8)
        rot = 0.18 * math.sin(t * 2.8)
        head_tilt = 0.22 * math.cos(t * 3.4)
        l_sh, l_el = 2.25 + 0.25 * math.sin(t * 3.5), 2.55
        r_sh, r_el = 0.89 - 0.25 * math.cos(t * 3.5), 0.59

    elif anim == "faint_flat":
        p = min(1.0, t / 0.55)
        eye_mode = "dizzy"
        brow_mode = "worried"
        mouth_mode = "wavy_scared"
        fx = "impact_dust"
        rot = 1.48 * p
        dy = 128 * p
        dx = 44 * p
        l_sh, l_el = 2.5, 2.7
        r_sh, r_el = 0.6, 0.4

    elif anim == "present_explain":
        mouth_mode = "talk_pulse"
        brow_mode = "happy"
        dy = 4 * math.sin(t * 3.0)
        head_tilt = 0.06 * math.sin(t * 2.2)
        l_sh, l_el = 2.08, 2.38
        r_sh, r_el = -0.35 + 0.18 * math.sin(t * 5.0), -0.45 + 0.20 * math.cos(t * 5.0)
        string_swing = 0.1 * math.sin(t * 3.0)

    elif anim == "swim_tread":
        eye_mode = "wide"
        brow_mode = "worried"
        mouth_mode = "open_shock"
        dy = 16 * math.sin(t * 4.5)
        rot = 0.12 * math.sin(t * 3.2)
        l_sh = -1.9 + 0.7 * math.sin(t * 7.5)
        l_el = l_sh - 0.6
        r_sh = -1.2 - 0.7 * math.cos(t * 7.5)
        r_el = r_sh + 0.6
        l_hip, l_kn = 1.7 + 0.4 * math.sin(t * 9.0), 1.9
        r_hip, r_kn = 1.4 - 0.4 * math.sin(t * 9.0), 1.9

    elif anim == "shield_duck":
        eye_mode = "wide"
        brow_mode = "worried"
        mouth_mode = "wavy_scared"
        fx = "sweat_drop"
        dy = 48
        sx_mod, sy_mod = 1.12, 0.88
        rot = -0.18
        l_sh, l_el = -1.85, -0.55
        r_sh, r_el = -1.25, -2.55
        l_hip, l_kn = 2.15, 1.02
        r_hip, r_kn = 1.00, 2.12

    elif anim == "make_it_rain":
        eye_mode = "happy"
        brow_mode = "happy"
        mouth_mode = "smile"
        fx = "confetti_burst"
        dy = -28 * abs(math.sin(t * 5.5))
        l_sh, l_el = -2.1 + 0.3 * math.sin(t * 8.0), -1.8
        r_sh, r_el = -0.7 - 0.5 * math.sin(t * 10.0), -1.2

    elif anim == "walk_casual":
        brow_mode = "happy" if (t % 4.0) < 2.0 else "neutral"
        mouth_mode = "talk_pulse"
        w = t * 5.4 + 0.85
        swing = math.sin(w)
        dy = -7 * abs(swing)
        rot = 0.09
        head_tilt = 0.04 * swing
        l_hip = 1.57 + 0.46 * swing
        l_kn = l_hip + _knee_bend(swing, 0.52, 0.12)
        r_hip = 1.57 - 0.46 * swing
        r_kn = r_hip + _knee_bend(-swing, 0.52, 0.12)
        l_sh = 1.62 - 0.38 * swing
        l_el = l_sh - 0.28
        r_sh = 1.52 + 0.38 * swing
        r_el = r_sh - 0.28
        string_swing = 0.12 * swing

    elif anim == "walk_sneak":
        eye_mode = "wide"
        brow_mode = "worried"
        mouth_mode = "none"
        w = t * 4.0 + 0.90
        swing = math.sin(w)
        dy = 26 - 8 * abs(swing)
        rot = 0.24
        head_tilt = -0.16 + 0.05 * math.sin(t * 2.5)
        sx_mod, sy_mod = 1.04, 0.95
        l_hip = 1.32 + 0.54 * swing
        l_kn = l_hip + _knee_bend(swing, 0.72, 0.44)
        r_hip = 1.32 - 0.54 * swing
        r_kn = r_hip + _knee_bend(-swing, 0.72, 0.44)
        l_sh, l_el = 1.25 - 0.24 * swing, 0.38
        r_sh, r_el = 1.12 + 0.24 * swing, 0.28

    elif anim == "jump_leap":
        eye_mode = "wide"
        brow_mode = "happy"
        mouth_mode = "smile"
        fx = "speed_lines"
        cyc = t % 1.45
        if cyc < 0.24:
            p = cyc / 0.24
            dy = 34 * p
            sx_mod, sy_mod = 1.0 + 0.18 * p, 1.0 - 0.16 * p
            rot = 0.12 * p
            l_hip, l_kn = 2.15, 0.95
            r_hip, r_kn = 1.00, 2.18
            l_sh, l_el = 2.45, 2.85
            r_sh, r_el = 0.70, 0.35
        elif cyc < 1.02:
            p = (cyc - 0.24) / 0.78
            arc = math.sin(p * math.pi)
            dy = -168 * arc
            rot = -0.14 * math.cos(p * math.pi)
            sx_mod, sy_mod = 1.0 - 0.10 * arc, 1.0 + 0.12 * arc
            l_sh, l_el = -2.25, -1.75
            r_sh, r_el = -0.85, -1.35
            l_hip, l_kn = 1.05, 2.35
            r_hip, r_kn = 0.75, 2.15
            string_swing = -0.65
        else:
            p = (cyc - 1.02) / 0.43
            squash = math.exp(-p * 6.5) * math.cos(p * 15.0)
            dy = 22 * max(0.0, 1.0 - p * 1.4)
            sx_mod, sy_mod = 1.0 + 0.16 * squash, 1.0 - 0.14 * squash
            l_hip, l_kn = 1.92, 1.32
            r_hip, r_kn = 1.22, 1.82
            l_sh, l_el = 2.25, 2.55
            r_sh, r_el = 0.89, 0.59

    elif anim == "backflip_spin":
        eye_mode = "wide"
        brow_mode = "happy"
        mouth_mode = "open_shock"
        fx = "speed_lines"
        cyc = t % 1.55
        if cyc < 0.22:
            p = cyc / 0.22
            dy = 36 * p
            sx_mod, sy_mod = 1.0 + 0.18 * p, 1.0 - 0.16 * p
            l_hip, l_kn = 2.20, 0.90
            r_hip, r_kn = 0.95, 2.22
            l_sh, l_el = 2.45, 2.75
            r_sh, r_el = 0.70, 0.40
        elif cyc < 1.18:
            p = (cyc - 0.22) / 0.96
            arc = math.sin(p * math.pi)
            dy = -175 * arc
            rot = -2.0 * math.pi * p
            l_sh, l_el = -1.9, -0.5
            r_sh, r_el = -1.2, -2.6
            l_hip, l_kn = 0.45, 2.45
            r_hip, r_kn = 0.25, 2.35
        else:
            p = (cyc - 1.18) / 0.37
            squash = math.exp(-p * 7.0)
            dy = 18 * squash
            sx_mod, sy_mod = 1.0 + 0.15 * squash, 1.0 - 0.13 * squash
            l_sh, l_el = -2.25, -1.85
            r_sh, r_el = -0.89, -1.29

    elif anim == "fall_tumble":
        eye_mode = "dizzy"
        brow_mode = "shocked"
        mouth_mode = "scream_wide"
        fx = "speed_lines"
        dx = 26 * math.sin(t * 4.2)
        dy = 14 * math.sin(t * 7.5)
        rot = t * 5.6
        l_sh = -2.3 + 0.9 * math.sin(t * 14.0)
        l_el = l_sh - 0.7
        r_sh = -0.8 + 0.9 * math.cos(t * 14.0)
        r_el = r_sh + 0.7
        l_hip = 1.9 + 0.65 * math.sin(t * 13.0)
        l_kn = l_hip + 0.55
        r_hip = 1.2 - 0.65 * math.cos(t * 13.0)
        r_kn = r_hip - 0.55
        string_swing = 0.8 * math.sin(t * 16.0)

    elif anim == "crawl_ground":
        eye_mode = "tired"
        brow_mode = "worried"
        mouth_mode = "grit_angry"
        fx = "sweat_drop"
        w = t * 5.2
        dy = 96 + 4 * abs(math.sin(w))
        dx = 10 * math.sin(w * 0.5)
        rot = 1.18
        head_tilt = -0.65
        sw = math.sin(w)
        l_sh, l_el = 0.35 + 0.45 * sw, 1.45
        r_sh, r_el = 0.35 - 0.45 * sw, 1.45
        l_hip, l_kn = 2.05 - 0.35 * sw, 2.85
        r_hip, r_kn = 2.05 + 0.35 * sw, 2.85

    elif anim == "sit_think":
        eye_mode = "normal"
        brow_mode = "worried"
        mouth_mode = "none"
        dy = 54 + 2.5 * math.sin(t * 2.2)
        rot = 0.08
        head_tilt = 0.14 + 0.04 * math.sin(t * 1.6)
        l_hip, l_kn = 0.15, 1.62
        r_hip, r_kn = 0.32, 1.52
        l_sh, l_el = 1.95, 2.35
        r_sh, r_el = 0.52, -1.78

    elif anim == "kneel_plead":
        eye_mode = "tired"
        brow_mode = "worried"
        mouth_mode = "sad_arc"
        fx = "sweat_drop"
        dy = 64 + 3 * math.sin(t * 7.0)
        rot = 0.12 + 0.05 * math.sin(t * 5.0)
        head_tilt = -0.18
        l_hip, l_kn = 1.58, 3.02
        r_hip, r_kn = 1.42, 2.95
        l_sh, l_el = -0.65 + 0.18 * math.sin(t * 7.0), -1.15
        r_sh, r_el = -0.45 + 0.18 * math.sin(t * 7.0), -1.35

    elif anim == "hero_landing":
        eye_mode = "narrow"
        brow_mode = "angry"
        mouth_mode = "grit_angry"
        fx = "shock_lines"
        if t < 0.28:
            p = t / 0.28
            dy = -140 * (1.0 - p) + 58 * (p ** 2)
            rot = 0.15
            l_sh, l_el = -2.2, -1.4
            r_sh, r_el = -0.8, -0.3
            l_hip, l_kn = 1.1, 2.2
            r_hip, r_kn = 1.6, 1.8
        else:
            age = t - 0.28
            impact = math.exp(-age * 7.0) * 14
            dy = 58 + impact
            rot = 0.36
            head_tilt = -0.24
            sx_mod, sy_mod = 1.12, 0.90
            l_hip, l_kn = 0.25, 1.68
            r_hip, r_kn = 1.85, 2.92
            l_sh, l_el = 2.45, 2.75
            r_sh, r_el = 1.25, 1.48

    elif anim == "pose_arms_crossed":
        eye_mode = "narrow"
        brow_mode = "happy"
        mouth_mode = "smile"
        dy = 3 * math.sin(t * 2.6)
        head_tilt = 0.06 * math.sin(t * 2.0)
        l_hip, l_kn = 1.76, 1.66
        r_hip, r_kn = 1.38, 1.48
        l_sh, l_el = 1.78, 0.15
        r_sh, r_el = 1.36, 2.98

    elif anim == "pose_victory_v":
        eye_mode = "happy"
        brow_mode = "happy"
        mouth_mode = "smile"
        fx = "confetti_burst"
        bounce = abs(math.sin(t * 3.8))
        dy = -10 * bounce
        rot = -0.07
        head_tilt = -0.14
        l_hip, l_kn = 1.80, 1.66
        r_hip, r_kn = 1.36, 1.48
        l_sh, l_el = 2.35, 0.65
        r_sh, r_el = -1.05 + 0.12 * math.sin(t * 6.0), -1.38

    elif anim == "kick_attack":
        eye_mode = "narrow"
        brow_mode = "angry"
        mouth_mode = "grit_angry"
        fx = "speed_lines"
        cyc = t % 1.15
        if cyc < 0.25:
            p = cyc / 0.25
            rot = -0.12 * p
            l_hip, l_kn = 1.74, 1.68
            r_hip, r_kn = 0.55, 2.35
            l_sh, l_el = 1.9, -0.55
            r_sh, r_el = 1.1, -0.85
        elif cyc < 0.68:
            p = min(1.0, (cyc - 0.25) / 0.14)
            rot = -0.34 * p
            dy = -12 * p
            l_hip, l_kn = 1.72, 1.66
            r_hip, r_kn = -0.28 * p + 0.55 * (1.0 - p), -0.22 * p + 2.35 * (1.0 - p)
            l_sh, l_el = 2.05, -0.65
            r_sh, r_el = 1.15, -0.75
        else:
            p = (cyc - 0.68) / 0.47
            rot = -0.34 * (1.0 - p)
            l_hip, l_kn = 1.74, 1.68
            r_hip, r_kn = 1.42, 1.52
            l_sh, l_el = 1.9, -0.55
            r_sh, r_el = 1.1, -0.85

    elif anim == "punch_combo":
        eye_mode = "narrow"
        brow_mode = "angry"
        mouth_mode = "grit_angry"
        fx = "speed_lines"
        w = t * 11.5
        alt = math.sin(w)
        dy = 6 + 6 * abs(alt)
        rot = 0.18 + 0.10 * alt
        l_hip, l_kn = 1.88, 1.62
        r_hip, r_kn = 1.24, 1.64
        if alt >= 0:
            r_sh, r_el = -0.08, -0.05
            l_sh, l_el = 2.05, -0.45
        else:
            l_sh, l_el = 3.22, 3.18
            r_sh, r_el = 1.05, -0.65

    elif anim == "climb_ladder":
        brow_mode = "angry"
        mouth_mode = "grit_angry"
        w = t * 7.2
        s_a = math.sin(w)
        dy = -14 * abs(s_a)
        dx = 6 * s_a
        rot = 0.06 * s_a
        l_sh = -1.65 - 0.45 * s_a
        l_el = l_sh - 0.55
        r_sh = -1.48 + 0.45 * s_a
        r_el = r_sh + 0.55
        l_hip = 1.45 - 0.55 * s_a
        l_kn = l_hip + 0.95
        r_hip = 1.68 + 0.55 * s_a
        r_kn = r_hip + 0.95

    elif anim == "dodge_lean":
        eye_mode = "wide"
        brow_mode = "shocked"
        mouth_mode = "grit_angry"
        fx = "speed_lines"
        lean = 0.5 + 0.5 * math.sin(t * 4.5)
        dy = 24 * lean
        rot = -0.56 * lean
        head_tilt = 0.24 * lean
        l_hip, l_kn = 1.98, 1.38
        r_hip, r_kn = 1.15, 1.72
        l_sh, l_el = 2.45, 2.75
        r_sh, r_el = -0.35, -0.15

    elif anim == "walk_stagger":
        eye_mode = "tired"
        brow_mode = "worried"
        mouth_mode = "wavy_scared"
        fx = "sweat_drop"
        w = t * 3.2 + 0.90
        sw = math.sin(w)
        sway = math.sin(t * 1.9)
        dy = 16 + 7 * abs(sw)
        dx = 8 * sway
        rot = 0.24 + 0.08 * sway
        head_tilt = 0.28 + 0.10 * math.cos(t * 2.2)
        l_hip = 1.56 + 0.50 * sw
        l_kn = l_hip + _knee_bend(sw, 0.62, 0.22)
        r_hip = 1.56 - 0.50 * sw
        r_kn = r_hip + _knee_bend(-sw, 0.62, 0.22)
        l_sh, l_el = 1.48 - 0.30 * sw, 1.80 - 0.30 * sw
        r_sh, r_el = 1.32 + 0.25 * sw, 1.04 + 0.25 * sw

    elif anim == "slump_desk":
        eye_mode = "closed_tight"
        brow_mode = "worried"
        mouth_mode = "sad_arc"
        dy = 48 + 3 * math.sin(t * 1.8)
        rot = 0.58
        head_tilt = 0.42
        l_hip, l_kn = 0.22, 1.58
        r_hip, r_kn = 0.36, 1.48
        l_sh, l_el = 0.65, -0.15
        r_sh, r_el = 0.48, -0.25

    elif anim == "lie_flat_floor":
        eye_mode = "closed_tight"
        brow_mode = "worried"
        mouth_mode = "none"
        rot = 1.52
        dy = 140
        dx = 12
        l_hip, l_kn = 1.42, 2.02
        r_hip, r_kn = 1.62, 1.72
        l_sh, l_el = 2.55, 2.75
        r_sh, r_el = 0.42, 0.25

    else:
        mouth_mode = "talk_pulse"
        dy = 4 * math.sin(t * 2.8)
        head_tilt = 0.07 * math.sin(t * 1.9)
        gesture = math.sin(t * 3.4)
        l_sh, l_el = 2.08 + 0.14 * gesture, 2.35 + 0.2 * gesture
        r_sh, r_el = 1.06 - 0.22 * gesture, 0.55 - 0.25 * gesture
        string_swing = 0.08 * math.sin(t * 2.8)

    if mouth_mode == "none":
        if brow_mode == "shocked":
            mouth_mode = "open_shock"
        elif brow_mode == "angry":
            mouth_mode = "grit_angry"
        elif brow_mode == "worried":
            mouth_mode = "wavy_scared"
        elif brow_mode == "happy":
            mouth_mode = "smile"
        elif anim == "holding_eat":
            mouth_mode = "chew"

    return {
        "dx": dx,
        "dy": dy,
        "rot": rot,
        "sx_mod": sx_mod,
        "sy_mod": sy_mod,
        "head_tilt": head_tilt,
        "string_swing": string_swing,
        "l_sh": l_sh,
        "l_el": l_el,
        "r_sh": r_sh,
        "r_el": r_el,
        "l_hip": l_hip,
        "l_kn": l_kn,
        "r_hip": r_hip,
        "r_kn": r_kn,
        "eye_mode": eye_mode,
        "brow_mode": brow_mode,
        "mouth_mode": mouth_mode,
        "fx": fx,
        "t": t,
    }


def _rot_pt(x: float, y: float, cx: float, cy: float, ang: float) -> tuple[float, float]:
    ca, sa = math.cos(ang), math.sin(ang)
    rx, ry = x - cx, y - cy
    return cx + rx * ca - ry * sa, cy + rx * sa + ry * ca


def _draw_capsule(draw: ImageDraw.ImageDraw, p1: tuple, p2: tuple, width: int, fill: tuple, outline: tuple = None, outline_extra: int = 6):
    if outline:
        ow = width + outline_extra
        draw.line([p1, p2], fill=outline, width=ow)
        r_o = ow / 2.0
        for px, py in (p1, p2):
            draw.ellipse([px - r_o, py - r_o, px + r_o, py + r_o], fill=outline)
    draw.line([p1, p2], fill=fill, width=width)
    r = width / 2.0
    for px, py in (p1, p2):
        draw.ellipse([px - r, py - r, px + r, py + r], fill=fill)


def _draw_limb_chain(
    draw: ImageDraw.ImageDraw,
    pts: list[tuple[float, float]],
    width: int,
    fill: tuple,
    outline: tuple = None,
    outline_extra: int = 6,
    end_radius: float = 0.0,
):
    """Two-pass seamless limb stroke + joint caps so elbows/knees/wrists never show internal black ring seams."""
    if len(pts) < 2:
        return
    if outline and outline_extra > 0:
        ow = width + outline_extra
        r_o = ow / 2.0
        draw.line(pts, fill=outline, width=ow, joint="curve")
        for px, py in pts:
            draw.ellipse([px - r_o, py - r_o, px + r_o, py + r_o], fill=outline)
        if end_radius > 0:
            ex, ey = pts[-1]
            re = end_radius + outline_extra * 0.5
            draw.ellipse([ex - re, ey - re, ex + re, ey + re], fill=outline)
    r = width / 2.0
    draw.line(pts, fill=fill, width=width, joint="curve")
    for px, py in pts:
        draw.ellipse([px - r, py - r, px + r, py + r], fill=fill)
    if end_radius > 0:
        ex, ey = pts[-1]
        draw.ellipse([ex - end_radius, ey - end_radius, ex + end_radius, ey + end_radius], fill=fill)


def _draw_accessory(
    d: ImageDraw.ImageDraw,
    accessory: str,
    hx: float,
    hy: float,
    head_r: float,
    eye_ang: float,
    s: float,
    outline: tuple,
    hoodie_main: tuple,
    hoodie_dark: tuple,
):
    if not accessory or accessory == "none":
        return

    lw = max(2, int(round(4 * s)))

    if accessory == "glasses":
        # Thick-rim dark cartoon sunglasses across eyes
        bridge_l = _rot_pt(hx - 6 * s, hy - 2 * s, hx, hy, eye_ang)
        bridge_r = _rot_pt(hx + 6 * s, hy - 2 * s, hx, hy, eye_ang)
        d.line([bridge_l, bridge_r], fill=outline, width=max(2, int(4.5 * s)))
        arm_l1 = _rot_pt(hx - 35 * s, hy - 4 * s, hx, hy, eye_ang)
        arm_l2 = _rot_pt(hx - 54 * s, hy - 10 * s, hx, hy, eye_ang)
        arm_r1 = _rot_pt(hx + 35 * s, hy - 4 * s, hx, hy, eye_ang)
        arm_r2 = _rot_pt(hx + 54 * s, hy - 10 * s, hx, hy, eye_ang)
        d.line([arm_l1, arm_l2], fill=outline, width=max(2, int(4 * s)))
        d.line([arm_r1, arm_r2], fill=outline, width=max(2, int(4 * s)))
        for side in (-1, 1):
            pts = [
                _rot_pt(hx + side * 6 * s, hy - 15 * s, hx, hy, eye_ang),
                _rot_pt(hx + side * 36 * s, hy - 15 * s, hx, hy, eye_ang),
                _rot_pt(hx + side * 34 * s, hy + 11 * s, hx, hy, eye_ang),
                _rot_pt(hx + side * 8 * s, hy + 11 * s, hx, hy, eye_ang),
            ]
            d.polygon(pts, fill=(24, 30, 48, 240))
            d.line(pts + [pts[0]], fill=outline, width=lw, joint="curve")
            gl_a = _rot_pt(hx + side * 12 * s, hy - 10 * s, hx, hy, eye_ang)
            gl_b = _rot_pt(hx + side * 20 * s, hy + 4 * s, hx, hy, eye_ang)
            d.line([gl_a, gl_b], fill=(165, 225, 255, 210), width=max(1, int(3 * s)))

    elif accessory == "headband":
        band_pts = [
            _rot_pt(hx - head_r * 0.96, hy - 22 * s, hx, hy, eye_ang),
            _rot_pt(hx + head_r * 0.96, hy - 22 * s, hx, hy, eye_ang),
            _rot_pt(hx + head_r * 0.99, hy - 38 * s, hx, hy, eye_ang),
            _rot_pt(hx - head_r * 0.99, hy - 38 * s, hx, hy, eye_ang),
        ]
        d.polygon(band_pts, fill=hoodie_main)
        stripe_pts = [
            _rot_pt(hx - head_r * 0.97, hy - 28 * s, hx, hy, eye_ang),
            _rot_pt(hx + head_r * 0.97, hy - 28 * s, hx, hy, eye_ang),
            _rot_pt(hx + head_r * 0.98, hy - 32 * s, hx, hy, eye_ang),
            _rot_pt(hx - head_r * 0.98, hy - 32 * s, hx, hy, eye_ang),
        ]
        d.polygon(stripe_pts, fill=(250, 252, 255, 240))
        d.line(band_pts + [band_pts[0]], fill=outline, width=lw, joint="curve")
        # Trailing ribbon tails on left
        tail1 = [
            _rot_pt(hx - head_r * 0.96, hy - 30 * s, hx, hy, eye_ang),
            _rot_pt(hx - head_r * 1.32, hy - 18 * s, hx, hy, eye_ang),
            _rot_pt(hx - head_r * 1.24, hy - 6 * s, hx, hy, eye_ang),
        ]
        d.polygon(tail1, fill=hoodie_dark)
        d.line(tail1 + [tail1[0]], fill=outline, width=max(2, int(3 * s)), joint="curve")

    elif accessory == "crown":
        base_y = -head_r * 0.88
        pts = [
            _rot_pt(hx - 34 * s, hy + base_y, hx, hy, eye_ang),
            _rot_pt(hx - 40 * s, hy + base_y - 34 * s, hx, hy, eye_ang),
            _rot_pt(hx - 16 * s, hy + base_y - 16 * s, hx, hy, eye_ang),
            _rot_pt(hx, hy + base_y - 44 * s, hx, hy, eye_ang),
            _rot_pt(hx + 16 * s, hy + base_y - 16 * s, hx, hy, eye_ang),
            _rot_pt(hx + 40 * s, hy + base_y - 34 * s, hx, hy, eye_ang),
            _rot_pt(hx + 34 * s, hy + base_y, hx, hy, eye_ang),
        ]
        d.polygon(pts, fill=(255, 212, 48, 255))
        d.line(pts + [pts[0]], fill=outline, width=lw, joint="curve")
        for gx, gcol in ((-20, (238, 48, 72, 255)), (0, (56, 206, 255, 255)), (20, (238, 48, 72, 255))):
            jx, jy = _rot_pt(hx + gx * s, hy + base_y - 9 * s, hx, hy, eye_ang)
            jr = 4.5 * s
            d.ellipse([jx - jr, jy - jr, jx + jr, jy + jr], fill=gcol, outline=outline, width=max(1, int(2 * s)))

    elif accessory == "cap":
        # Crown of cap + curved visor pointing right
        dome_pts = [
            _rot_pt(hx - 54 * s, hy - 28 * s, hx, hy, eye_ang),
            _rot_pt(hx - 48 * s, hy - 66 * s, hx, hy, eye_ang),
            _rot_pt(hx - 16 * s, hy - 84 * s, hx, hy, eye_ang),
            _rot_pt(hx + 24 * s, hy - 82 * s, hx, hy, eye_ang),
            _rot_pt(hx + 52 * s, hy - 56 * s, hx, hy, eye_ang),
            _rot_pt(hx + 56 * s, hy - 28 * s, hx, hy, eye_ang),
        ]
        d.polygon(dome_pts, fill=hoodie_main)
        panel_pts = [
            _rot_pt(hx - 10 * s, hy - 28 * s, hx, hy, eye_ang),
            _rot_pt(hx - 8 * s, hy - 78 * s, hx, hy, eye_ang),
            _rot_pt(hx + 24 * s, hy - 82 * s, hx, hy, eye_ang),
            _rot_pt(hx + 50 * s, hy - 54 * s, hx, hy, eye_ang),
            _rot_pt(hx + 54 * s, hy - 28 * s, hx, hy, eye_ang),
        ]
        d.polygon(panel_pts, fill=(246, 249, 255, 255))
        d.line(dome_pts + [dome_pts[0]], fill=outline, width=lw, joint="curve")
        # Visor brim extending right
        visor_pts = [
            _rot_pt(hx + 12 * s, hy - 34 * s, hx, hy, eye_ang),
            _rot_pt(hx + 88 * s, hy - 24 * s, hx, hy, eye_ang),
            _rot_pt(hx + 82 * s, hy - 14 * s, hx, hy, eye_ang),
            _rot_pt(hx + 12 * s, hy - 22 * s, hx, hy, eye_ang),
        ]
        d.polygon(visor_pts, fill=hoodie_dark)
        d.line(visor_pts + [visor_pts[0]], fill=outline, width=lw, joint="curve")


def resolve_hand_prop(anim: str, explicit_prop: Optional[str] = None, text: str = "") -> str:
    ep = str(explicit_prop or "auto").strip().lower()
    if ep in HAND_PROPS and ep != "auto":
        return ep
    anim_map = {
        "scroll_phone": "smartphone",
        "drink_coffee": "coffee_mug",
        "typing_furious": "laptop",
        "holding_eat": "pizza_slice",
        "make_it_rain": "cash_wad",
        "lift_heavy": "dumbbell",
        "read_shock": "book_doc",
        "present_explain": "pointer_stick",
    }
    if anim in anim_map:
        return anim_map[anim]
    from modules.foreground_rig import has_kw
    low = (text or "").lower()
    if has_kw(low, ("phone", "smartphone", "scroll", "điện thoại", "màn hình điện thoại", "nhắn tin")):
        return "smartphone"
    if has_kw(low, ("coffee", "caffeine", "coffee mug", "cà phê", "cốc cà phê")) and anim not in ("slump_desk", "lie_flat_floor", "kneel_plead", "faint_flat"):
        return "coffee_mug"
    if has_kw(low, ("money", "cash", "rich", "dollar", "tiền mặt", "tiền giấy")) and anim not in ("lie_flat_floor", "faint_flat"):
        return "cash_wad"
    if has_kw(low, ("rain", "raining", "storm", "umbrella", "mưa rơi", "trời mưa", "cây dù", "che ô", "cầm ô", "cái ô")):
        return "umbrella"
    if has_kw(low, ("flashlight", "đèn pin")):
        return "flashlight"
    return "none"


def _draw_mouth(d: ImageDraw.ImageDraw, mouth_mode: str, hx: float, hy: float, eye_ang: float, s: float, t: float, outline: tuple):
    mx, my = _rot_pt(hx, hy + 25 * s, hx, hy, eye_ang)
    lw = max(2, int(4 * s))
    if mouth_mode == "smile":
        d.arc([mx - 15 * s, my - 10 * s, mx + 15 * s, my + 10 * s], start=15, end=165, fill=outline, width=lw)
    elif mouth_mode == "sad_arc":
        d.arc([mx - 14 * s, my - 2 * s, mx + 14 * s, my + 16 * s], start=195, end=345, fill=outline, width=lw)
    elif mouth_mode == "open_shock":
        d.ellipse([mx - 10 * s, my - 12 * s, mx + 10 * s, my + 12 * s], fill=(42, 18, 28, 255), outline=outline, width=lw)
    elif mouth_mode == "scream_wide":
        d.rounded_rectangle([mx - 16 * s, my - 12 * s, mx + 16 * s, my + 14 * s], radius=max(3, int(8 * s)), fill=(160, 32, 48, 255), outline=outline, width=lw)
        d.line([mx - 12 * s, my - 7 * s, mx + 12 * s, my - 7 * s], fill=(255, 255, 255, 255), width=max(2, int(4 * s)))
    elif mouth_mode == "wavy_scared":
        pts = [(mx + (k - 2) * 7 * s, my + (3 * s if k % 2 == 0 else -3 * s)) for k in range(5)]
        d.line(pts, fill=outline, width=lw, joint="curve")
    elif mouth_mode == "grit_angry":
        d.rounded_rectangle([mx - 15 * s, my - 6 * s, mx + 15 * s, my + 7 * s], radius=max(2, int(4 * s)), fill=(255, 255, 255, 255), outline=outline, width=lw)
        d.line([mx - 14 * s, my, mx + 14 * s, my], fill=outline, width=max(1, int(2.5 * s)))
    elif mouth_mode == "chew":
        open_h = 3 + 6 * abs(math.sin(t * 9.0))
        d.ellipse([mx - 11 * s, my - open_h * s, mx + 11 * s, my + open_h * s], fill=(160, 42, 54, 255), outline=outline, width=lw)
    elif mouth_mode == "talk_pulse":
        open_h = 2 + 6 * abs(math.sin(t * 11.0))
        d.ellipse([mx - 11 * s, my - open_h * s, mx + 11 * s, my + open_h * s], fill=(42, 18, 28, 255), outline=outline, width=lw)
    elif mouth_mode == "snore_o":
        rr = (7 + 4 * math.sin(t * 3.0)) * s
        d.ellipse([mx - rr, my - rr, mx + rr, my + rr], fill=(42, 18, 28, 255), outline=outline, width=lw)


def _draw_hand_prop(d: ImageDraw.ImageDraw, prop_id: str, r_hand_p: tuple[float, float], s: float, outline: tuple):
    if not prop_id or prop_id == "none":
        return
    px, py = r_hand_p
    lw = max(2, int(3.5 * s))
    if prop_id == "smartphone":
        d.rounded_rectangle([px - 11 * s, py - 24 * s, px + 11 * s, py + 8 * s], radius=max(2, int(4 * s)), fill=(30, 41, 59, 255), outline=outline, width=lw)
        d.rectangle([px - 8 * s, py - 20 * s, px + 8 * s, py + 3 * s], fill=(56, 189, 248, 255))
    elif prop_id == "coffee_mug":
        d.rounded_rectangle([px - 12 * s, py - 22 * s, px + 12 * s, py + 6 * s], radius=max(2, int(4 * s)), fill=(248, 250, 252, 255), outline=outline, width=lw)
        d.rectangle([px - 10 * s, py - 12 * s, px + 10 * s, py - 2 * s], fill=(217, 119, 6, 255))
    elif prop_id == "laptop":
        d.rounded_rectangle([px - 22 * s, py - 30 * s, px + 32 * s, py + 2 * s], radius=max(2, int(4 * s)), fill=(30, 41, 59, 255), outline=outline, width=lw)
        d.rectangle([px - 17 * s, py - 24 * s, px + 27 * s, py - 3 * s], fill=(56, 189, 248, 255))
        d.rounded_rectangle([px - 28 * s, py, px + 38 * s, py + 9 * s], radius=max(2, int(3 * s)), fill=(100, 116, 139, 255), outline=outline, width=max(1, lw - 1))
    elif prop_id == "pizza_slice":
        tri = [(px - 22 * s, py + 4 * s), (px + 22 * s, py - 8 * s), (px - 6 * s, py - 28 * s)]
        d.polygon(tri, fill=(250, 204, 21, 255))
        d.line(tri + [tri[0]], fill=outline, width=lw)
        d.ellipse([px - 8 * s, py - 14 * s, px + 2 * s, py - 4 * s], fill=(239, 68, 68, 255))
    elif prop_id == "cash_wad":
        d.rectangle([px - 18 * s, py - 18 * s, px + 20 * s, py + 4 * s], fill=(34, 197, 94, 255), outline=outline, width=lw)
        d.rectangle([px - 6 * s, py - 18 * s, px + 6 * s, py + 4 * s], fill=(250, 204, 21, 255), outline=outline, width=max(1, int(2 * s)))
    elif prop_id == "dumbbell":
        d.line([px - 28 * s, py - 6 * s, px + 28 * s, py - 6 * s], fill=(148, 163, 184, 255), width=max(3, int(7 * s)))
        d.rounded_rectangle([px - 36 * s, py - 20 * s, px - 22 * s, py + 8 * s], radius=3, fill=(30, 41, 59, 255), outline=outline, width=lw)
        d.rounded_rectangle([px + 22 * s, py - 20 * s, px + 36 * s, py + 8 * s], radius=3, fill=(30, 41, 59, 255), outline=outline, width=lw)
    elif prop_id == "book_doc":
        d.rectangle([px - 18 * s, py - 26 * s, px + 18 * s, py + 6 * s], fill=(248, 250, 252, 255), outline=outline, width=lw)
        d.line([px - 10 * s, py - 16 * s, px + 10 * s, py - 16 * s], fill=outline, width=max(1, int(2.5 * s)))
        d.line([px - 10 * s, py - 8 * s, px + 10 * s, py - 8 * s], fill=outline, width=max(1, int(2.5 * s)))
    elif prop_id == "magnifying_glass":
        d.line([px, py, px + 16 * s, py - 18 * s], fill=(120, 53, 15, 255), width=max(2, int(6 * s)))
        d.ellipse([px + 6 * s, py - 42 * s, px + 38 * s, py - 10 * s], fill=(186, 230, 253, 160), outline=outline, width=lw)
    elif prop_id == "umbrella":
        d.line([px, py + 12 * s, px, py - 64 * s], fill=outline, width=max(2, int(5 * s)))
        d.pieslice([px - 56 * s, py - 86 * s, px + 56 * s, py - 34 * s], start=180, end=360, fill=(239, 68, 68, 255), outline=outline, width=lw)
    elif prop_id == "flashlight":
        d.polygon([(px + 14 * s, py - 14 * s), (px + 140 * s, py - 58 * s), (px + 140 * s, py + 32 * s)], fill=(254, 240, 138, 78))
        d.rounded_rectangle([px - 12 * s, py - 14 * s, px + 18 * s, py + 2 * s], radius=3, fill=(71, 85, 105, 255), outline=outline, width=lw)
    elif prop_id == "pointer_stick":
        d.line([px, py, px + 76 * s, py - 56 * s], fill=(146, 64, 14, 255), width=max(2, int(5 * s)))
        d.ellipse([px + 72 * s, py - 60 * s, px + 82 * s, py - 50 * s], fill=(239, 68, 68, 255))


def draw_stickman_on_image(
    bg_img: Image.Image,
    anim: str,
    t: float,
    norm_x: float = 0.5,
    norm_y: float = 0.66,
    scale: float = 1.0,
    character: Optional[dict] = None,
    hand_prop: Optional[str] = None,
    scene_text: str = "",
    dur: Optional[float] = None,
    action_text: Optional[str] = None,
) -> Image.Image:
    """
    Composite the cel-shaded Stickman actor onto bg_img and return an RGBA Image.
    Supports character config dict: {hoodie_color, eye_style, accessory, scale}.

    ``action_text`` (round 4, stream B) is the shot's
    action_description / visual_action line, passed explicitly by the
    caller: it drives real pose interpolation on a generic idle anim
    (see resolve_anim_pose). It must NEVER be narration — narration
    is spoken dialogue, not staging direction — so this function
    never derives the action family from ``scene_text`` (which mixes
    title + action + narration). Until a caller wires it, ``None``
    keeps the anim-only behaviour exactly as before.
    """
    bg_rgba = bg_img.convert("RGBA") if bg_img.mode != "RGBA" else bg_img
    if not anim or anim == "none":
        return bg_rgba

    char = character if isinstance(character, dict) else {}
    eff_scale = float(scale)
    if "scale" in char and char["scale"] is not None and abs(eff_scale - 1.0) < 1e-4:
        eff_scale = float(char["scale"])

    body_state = str(char.get("body_state") or "normal").lower()
    archetype = str(char.get("archetype") or "stickman").lower()
    species = str(char.get("species") or "human").lower()
    outfit = str(char.get("outfit") or "hoodie").lower()
    aura_fx = str(char.get("aura_fx") or "none").lower()
    facing = str(char.get("facing") or "front").lower()
    is_sil = (facing == "silhouette")
    is_back = (facing == "back_ots")
    side_dir = 1 if facing == "side_right" else (-1 if facing == "side_left" else 0)

    primary_hex = char.get("body_color") or char.get("hoodie_color")
    hoodie_main, hoodie_dark, hoodie_hi = _resolve_hoodie_palette(primary_hex)
    accent_main, _, _ = _resolve_hoodie_palette(char.get("accent_color") or "#facc15")
    if body_state == "frozen_solid":
        hoodie_main = (125, 211, 252, 255)
        hoodie_dark = (56, 189, 248, 255)
        hoodie_hi = (224, 242, 254, 255)
    eye_style = char.get("eye_style") or "oval"
    accessory = char.get("accessory") or "none"
    if is_sil:
        hoodie_main = (11, 14, 26, 255)
        hoodie_dark = (7, 9, 18, 255)
        hoodie_hi = (26, 36, 62, 255)
        accent_main = (125, 211, 252, 255)

    W, H = bg_rgba.size
    s = (W / 1080.0) * eff_scale
    pose = resolve_anim_pose(anim, t, dur, action_text=action_text)
    pose_flip = -1.0 if (side_dir < 0 and not is_back) else 1.0
    is_full_rot = anim in ("freefall", "fall_tumble", "backflip_spin", "lie_flat_floor", "faint_flat", "crawl_ground", "fly_sky") or (anim == "trip_fall" and t >= 0.75)

    base_x = W * float(norm_x)
    base_y = H * float(norm_y)
    hip_x = base_x + pose["dx"] * pose_flip * s
    hip_y = base_y + pose["dy"] * s
    rot = pose["rot"] * (1.0 if anim in ("backflip_spin", "fall_tumble") else pose_flip)
    leg_rot = rot if is_full_rot else (rot * 0.16)
    eff_head_tilt = pose["head_tilt"] * pose_flip
    sx_m, sy_m = pose["sx_mod"], pose["sy_mod"]
    if body_state == "bloated_2x":
        sx_m *= 1.15
    elif body_state == "withered_thin":
        sx_m *= 0.78

    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)

    # Stream A: top-down plan view. From directly above only the top of
    # the head, the shoulders/back and the arms read — no face, no legs,
    # no standing pose. Gated by character["top_down_view"], set by
    # render_unified_2d_frame from the shot intent framing (the rig
    # receives no scene dict). The near-circular figure also survives
    # the camera's -4.5 deg bird-eye tilt unchanged. A gentle bob keeps
    # consecutive frames continuous instead of frozen.
    if char.get("top_down_view"):
        # Miniature scale: a top-down shot is a map seen from above, so
        # the figure must read small against the ground (0.62x) instead
        # of filling the crop like a closeup. The centre stays on the
        # camera's face anchor; only the drawn size shrinks.
        ts = 0.62 * s
        bob = math.sin(float(t) * 2.0) * 3.0 * ts
        fcx = base_x
        fcy = base_y - 70.0 * s + bob
        d.ellipse([fcx - 122 * ts, fcy + 6 * ts, fcx + 122 * ts, fcy + 178 * ts],
                  fill=(10, 12, 22, 90))
        # Rebuild-C black-disc fix: with a silhouette facing every
        # fill above is near-black (hoodie_main 11,14,26; arms
        # hoodie_dark 7,9,18), so the figure read as one black disc
        # on bird-eye shots (baseline F1). A silhouette keeps its
        # dark body but gets the same cyan rim the silhouette face
        # uses, and the arms swing gently with t so consecutive
        # frames are not identical.
        _rim = (125, 211, 252, 255) if is_sil else (10, 12, 22, 255)
        _arm_fill = hoodie_hi if is_sil else hoodie_dark
        _swing = math.sin(float(t) * 2.2) * 14.0 * ts
        # Arms: short capsules angled out from the shoulders.
        for _side in (-1, 1):
            ax0, ay0 = fcx + _side * 92 * ts, fcy + 8 * ts
            ax1, ay1 = fcx + _side * 128 * ts, fcy + 82 * ts + _side * _swing
            d.line([(ax0, ay0), (ax1, ay1)], fill=_arm_fill, width=max(8, int(26 * ts)))
            d.ellipse([ax1 - 17 * ts, ay1 - 17 * ts, ax1 + 17 * ts, ay1 + 17 * ts],
                      fill=(232, 196, 160, 255), outline=_rim,
                      width=max(2, int(3 * ts)))
        # Shoulders / back in the hoodie colour.
        d.ellipse([fcx - 108 * ts, fcy - 52 * ts, fcx + 108 * ts, fcy + 96 * ts],
                  fill=hoodie_main, outline=_rim, width=max(3, int(5 * ts)))
        d.ellipse([fcx - 68 * ts, fcy - 40 * ts, fcx + 68 * ts, fcy + 34 * ts],
                  fill=hoodie_hi)
        # Head: hair disc seen from above + crown swirl, no face.
        d.ellipse([fcx - 54 * ts, fcy - 62 * ts, fcx + 54 * ts, fcy + 46 * ts],
                  fill=(18, 18, 26, 255), outline=_rim,
                  width=max(3, int(5 * ts)))
        d.ellipse([fcx - 26 * ts, fcy - 38 * ts, fcx + 26 * ts, fcy + 14 * ts],
                  fill=(58, 58, 76, 255))
        d.ellipse([fcx - 8 * ts, fcy - 20 * ts, fcx + 8 * ts, fcy - 4 * ts],
                  fill=(96, 96, 120, 255))
        return Image.alpha_composite(bg_rgba, overlay)

    # 1. Soft Dual-Ring Ground Shadow + Backlit Elongated Shadow (skip when mid-air)
    lighting_mood = str(char.get("lighting_mood") or "auto").lower()
    if anim not in ("freefall", "fall_tumble", "fly_sky", "float_panic"):
        ground_y = base_y + 174 * s
        height_above = max(0.0, -pose["dy"])
        sh_scale = max(0.20, 1.0 - height_above / 250.0)
        is_horiz = anim in ("lie_flat_floor", "crawl_ground") or (anim == "faint_flat" and t >= 0.45)
        sh_rx = (165 if is_horiz else 94) * s * sh_scale
        sh_ry = (24 if is_horiz else 19) * s * sh_scale
        d.ellipse([hip_x - sh_rx * 1.18, ground_y - sh_ry * 1.18, hip_x + sh_rx * 1.18, ground_y + sh_ry * 1.18], fill=(10, 12, 22, int(48 * sh_scale)))
        d.ellipse([hip_x - sh_rx, ground_y - sh_ry, hip_x + sh_rx, ground_y + sh_ry], fill=(10, 12, 22, int(115 * sh_scale)))

    # 1a. Optional Aura FX + Asset Sprite Character Mode
    if aura_fx == "fire":
        for k in range(6):
            ang = (k / 6.0) * math.pi * 2 + t * 2.4
            fx_p = hip_x + math.cos(ang) * (72 + math.sin(t * 5 + k) * 14) * s
            fy_p = hip_y - ((t * 90 + k * 34) % 160) * s
            fcol = (249, 115, 22, 145) if k % 2 == 0 else (250, 204, 21, 145)
            d.ellipse([fx_p - 11 * s, fy_p - 18 * s, fx_p + 11 * s, fy_p + 18 * s], fill=fcol)
    elif aura_fx == "lightning":
        for k in range(4):
            a = k * 1.57 + t * 5.2
            r1, r2 = 76 * s, 112 * s
            d.line(
                [
                    (hip_x + math.cos(a) * r1, hip_y - 70 * s + math.sin(a) * r1),
                    (hip_x + math.cos(a + 0.25) * (r1 + r2) * 0.5, hip_y - 70 * s + math.sin(a + 0.25) * (r1 + r2) * 0.5),
                    (hip_x + math.cos(a + 0.05) * r2, hip_y - 70 * s + math.sin(a + 0.05) * r2),
                ],
                fill=(56, 189, 248, 220),
                width=max(2, int(4 * s)),
            )
    elif aura_fx == "shadow":
        for k in range(5):
            a = t * 1.8 + k * 1.25
            px_s = hip_x + math.cos(a) * 86 * s
            py_s = hip_y - 65 * s + math.sin(a * 1.4) * 75 * s
            pr_s = (14 + math.sin(t * 4 + k) * 4) * s
            d.ellipse([px_s - pr_s, py_s - pr_s, px_s + pr_s, py_s + pr_s], fill=(139, 92, 246, 90))
    elif aura_fx == "holy":
        pr_h = 95 * s * (1 + 0.06 * math.sin(t * 3.5))
        d.ellipse([hip_x - pr_h, hip_y - 82 * s - pr_h, hip_x + pr_h, hip_y - 82 * s + pr_h], outline=(250, 204, 21, 145), width=max(2, int(4 * s)))

    is_creature = (archetype != "stickman" and species != "human") or archetype == "asset_sprite"
    if is_creature:
        sp_size = max(48, int(round(365 * s)))
        scale_sp = sp_size / 512.0
        aid = str(char.get("asset_id") or "")
        manifest = None
        try:
            from modules.character_director import get_rig_manifest, rasterize_rig_layer, rasterize_assembled_character
            manifest = get_rig_manifest(char, facing=facing)
        except Exception:
            manifest = None

        base_lean_deg = math.degrees(rot + side_dir * 0.08)
        cx_tgt = hip_x
        cy_tgt = hip_y - 68 * s

        if manifest and manifest.get("has_layers"):
            # Articulated Multi-Layer Skeletal Puppet Animation (1:1 parity with 60fps JS Canvas!)
            has_wings = bool(manifest.get("has_wings"))
            flap_spd = 13.0 if anim in ("fly_sky", "shock_jump", "jump_leap", "backflip_spin", "celebrate_jump", "panic_wave", "fall_tumble") else (7.0 if anim in ("laugh_happy", "laugh_belly", "punch_strike", "punch_combo", "kick_heavy", "kick_attack", "pose_victory_v") else 3.2)
            flap_amp = 24.0 if anim in ("fly_sky", "shock_jump", "jump_leap", "backflip_spin", "celebrate_jump", "panic_wave", "fall_tumble") else (14.0 if anim in ("laugh_happy", "laugh_belly", "punch_strike", "punch_combo", "kick_attack") else 5.0)
            wing_deg = math.sin(t * flap_spd) * flap_amp if has_wings else 0.0

            walk_spd = 10.5 if anim in ("run_fast", "walk_loop", "walk_casual", "walk_sneak", "sneak_tiptoe", "crawl_ground", "climb_ladder") else 3.2
            step_amp = 10.0 if anim in ("run_fast", "walk_loop", "walk_casual", "walk_sneak", "sneak_tiptoe", "crawl_ground", "climb_ladder") else 2.5
            tail_deg = math.sin(t * (12.0 if anim in ("punch_strike", "punch_combo", "kick_heavy", "kick_attack", "run_fast") else 4.2)) * (18.0 if anim in ("punch_strike", "punch_combo", "run_fast", "laugh_happy", "laugh_belly", "kick_attack") else 8.0)
            head_deg = (math.sin(t * 7.5) * 14.0 if anim == "nod_agree" else (math.sin(t * 22.0) * 6.0 if anim == "scared_shake" else math.sin(t * 2.4) * 4.0))
            head_dy = (-abs(math.sin(t * 7.5)) * 8.0 if anim == "nod_agree" else math.sin(t * 3.2) * 3.5) * s
            leg_deg = (12.0 if anim in ("fly_sky", "freefall") else math.sin(t * walk_spd) * step_amp)
            leg_dy = (-abs(math.sin(t * walk_spd)) * 8.0 * s if anim in ("walk_loop", "walk_casual", "walk_sneak", "run_fast", "celebrate_jump", "jump_leap") else 0.0)
            breathe_dy = math.sin(t * 3.2) * 3.0 * s

            pivots = manifest.get("pivots") or {}
            dx_sp = int(round(cx_tgt - sp_size / 2))
            dy_sp = int(round(cy_tgt - sp_size / 2))

            for lname in manifest.get("layer_order") or []:
                try:
                    lim = rasterize_rig_layer(char, lname, w_px=sp_size, h_px=sp_size, facing=facing)
                except Exception:
                    continue
                piv = pivots.get(lname) or [256.0, 256.0]
                pcx, pcy = piv[0] * scale_sp, piv[1] * scale_sp
                ldeg, ldy = base_lean_deg, breathe_dy
                if lname == "wing_l":
                    ldeg -= wing_deg
                elif lname == "wing_r":
                    ldeg += wing_deg
                elif lname == "tail":
                    ldeg += tail_deg
                elif lname == "head":
                    ldeg += head_deg
                    ldy += head_dy
                elif lname == "legs":
                    ldeg += leg_deg
                    ldy += leg_dy
                part_im = lim.rotate(-ldeg, resample=Image.Resampling.BILINEAR, center=(pcx, pcy)) if abs(ldeg) > 0.35 else lim
                dy_i = int(round(dy_sp + ldy))
                sx0, sy0 = max(0, -dx_sp), max(0, -dy_i)
                sx1, sy1 = min(part_im.width, W - dx_sp), min(part_im.height, H - dy_i)
                if sx1 > sx0 and sy1 > sy0:
                    overlay.alpha_composite(part_im.crop((sx0, sy0, sx1, sy1)), dest=(dx_sp + sx0, dy_i + sy0))

            # Automatic natural eye-blink matching JS preview!
            blink_cycle = t % 3.4
            if blink_cycle > 3.24 and not manifest.get("is_back") and manifest.get("eyes"):
                hc = str(manifest.get("head_col") or "#ffffff")
                ov_d = ImageDraw.Draw(overlay)
                hpiv = pivots.get("head") or [256.0, 180.0]
                h_rad = math.radians(base_lean_deg + head_deg)
                ch, sh = math.cos(h_rad), math.sin(h_rad)
                for ex, ey, er in manifest.get("eyes"):
                    rx_e = (ex - hpiv[0]) * scale_sp
                    ry_e = (ey - hpiv[1]) * scale_sp
                    wx = cx_tgt + (hpiv[0] - 256.0) * scale_sp + rx_e * ch - ry_e * sh
                    wy = cy_tgt + (hpiv[1] - 256.0) * scale_sp + breathe_dy + head_dy + rx_e * sh + ry_e * ch
                    rr = max(3, int(round(er * scale_sp * 1.08)))
                    ov_d.ellipse([wx - rr, wy - rr, wx + rr, wy + rr], fill=hc)
                    ov_d.line([wx - rr, wy + 1, wx + rr, wy + 1], fill=(20, 23, 36, 255), width=max(2, int(round(4 * s))))
            return Image.alpha_composite(bg_rgba, overlay)

        sp_img = None
        try:
            sp_img = rasterize_assembled_character(char, w_px=sp_size, h_px=sp_size, facing=facing)
        except Exception:
            sp_img = None
        if sp_img is not None:
            if abs(base_lean_deg) > 0.5:
                sp_img = sp_img.rotate(-base_lean_deg, resample=Image.Resampling.BILINEAR, expand=True)
            dx_sp = int(round(cx_tgt - sp_img.width / 2))
            dy_sp = int(round(cy_tgt - sp_img.height / 2))
            sx0, sy0 = max(0, -dx_sp), max(0, -dy_sp)
            sx1, sy1 = min(sp_img.width, W - dx_sp), min(sp_img.height, H - dy_sp)
            if sx1 > sx0 and sy1 > sy0:
                overlay.alpha_composite(sp_img.crop((sx0, sy0, sx1, sy1)), dest=(dx_sp + sx0, dy_sp + sy0))
            return Image.alpha_composite(bg_rgba, overlay)

    rig_att = char.get("rig_attachments") if isinstance(char.get("rig_attachments"), dict) else {}

    def _paste_socket(asset_id: str, px: float, py: float, sz: float, ang_deg: float = 0.0, flip_x: bool = False):
        if not asset_id or asset_id == "none":
            return
        from modules.iconify_engine import is_iconify_id, rasterize_iconify_sprite
        from modules.vector_assets import VECTOR_ASSET_CATALOG, rasterize_asset_sprite
        w_i = max(12, int(round(sz)))
        if is_iconify_id(asset_id):
            sp = rasterize_iconify_sprite(asset_id, w_i, w_i, flip_x=flip_x)
        elif asset_id in VECTOR_ASSET_CATALOG:
            sp = rasterize_asset_sprite(asset_id, w_i, w_i, flip_x=flip_x)
        else:
            return
        if sp is None:
            return
        if abs(ang_deg) > 0.5:
            sp = sp.rotate(-ang_deg, resample=Image.Resampling.BILINEAR, expand=True)
        dx_p, dy_p = int(round(px - sp.width / 2)), int(round(py - sp.height / 2))
        sx0, sy0 = max(0, -dx_p), max(0, -dy_p)
        sx1, sy1 = min(sp.width, W - dx_p), min(sp.height, H - dy_p)
        if sx1 > sx0 and sy1 > sy0:
            overlay.alpha_composite(sp.crop((sx0, sy0, sx1, sy1)), dest=(dx_p + sx0, dy_p + sy0))

    def tr(lx: float, ly: float) -> tuple[float, float]:
        return _rot_pt(hip_x + lx * sx_m * s, hip_y + ly * sy_m * s, hip_x, hip_y, rot)

    def tr_hip(lx: float, ly: float) -> tuple[float, float]:
        return _rot_pt(hip_x + lx * sx_m * s, hip_y + ly * sy_m * s, hip_x, hip_y, leg_rot)

    torso_len = 124.0

    # 1b. Back Bone Sockets (drawn behind torso/arms)
    if rig_att.get("back_wings"):
        w_id = str(rig_att["back_wings"])
        flap_spd = 12.0 if anim in ("fly_sky", "shock_jump", "panic_wave", "celebrate_jump") else 4.5
        if w_id.endswith(("-wings", "_wings")):
            # Pair of multi-feathered spread wings centered behind shoulders
            wc_p = tr(0, -torso_len + 26)
            flap_sc = 1.0 + math.sin(t * flap_spd) * (0.14 if flap_spd > 6 else 0.05)
            _paste_socket(w_id, wc_p[0], wc_p[1], 360 * s * flap_sc, ang_deg=math.degrees(rot))
        else:
            flap_deg = math.sin(t * flap_spd) * (26.0 if flap_spd > 6 else 10.0)
            wl_p = tr(-118, -torso_len + 12)
            wr_p = tr(118, -torso_len + 12)
            _paste_socket(w_id, wl_p[0], wl_p[1], 275 * s, ang_deg=-12.0 + flap_deg, flip_x=True)
            _paste_socket(w_id, wr_p[0], wr_p[1], 275 * s, ang_deg=12.0 - flap_deg, flip_x=False)
    if rig_att.get("back_pack"):
        bp_p = tr(-20, -torso_len * 0.56)
        _paste_socket(str(rig_att["back_pack"]), bp_p[0], bp_p[1], 115 * s, ang_deg=math.degrees(rot))
    if rig_att.get("hip_tail"):
        ht_p = tr(-48, 8)
        _paste_socket(str(rig_att["hip_tail"]), ht_p[0], ht_p[1], 105 * s, ang_deg=math.sin(t * 4.2) * 18.0)
    u_arm, l_arm = 64.0, 60.0
    u_leg, l_leg = 82.0, 80.0
    ol_extra = max(4, int(round(8 * s)))
    fat_limb_k = 1.44 if body_state == "bloated_2x" else (0.70 if body_state == "withered_thin" else 1.0)
    limb_w = max(4, int(round(25 * s * fat_limb_k)))
    sleeve_w = max(5, int(round(32 * s * fat_limb_k)))

    WHITE = (248, 250, 255, 255)
    WHITE_SHADE = (212, 220, 236, 255)
    OUTLINE = (20, 23, 36, 255)
    SHOE_BLACK = (26, 30, 42, 255)

    is_creature = (archetype != "stickman" and species != "human")
    limb_col_front = (18, 24, 42, 255) if is_sil else (hoodie_main if is_creature else WHITE)
    limb_col_back = (11, 14, 26, 255) if is_sil else (hoodie_dark if is_creature else ((200, 210, 230, 255) if side_dir != 0 else WHITE_SHADE))

    def _draw_creature_wings_tail(is_back_layer: bool):
        if archetype == "stickman":
            return
        has_wings = species in ("dragon", "phoenix", "eagle", "demon", "angel")
        has_tail = species in ("wolf", "werewolf", "cat", "lion", "shadow_beast", "monster", "dragon", "demon", "kitsune")
        if not has_wings and not has_tail:
            return
        flap_spd = 11.0 if anim in ("fly_sky", "shock_jump", "panic_wave", "celebrate_jump") else 3.8
        flap = math.sin(t * flap_spd) * (26.0 if flap_spd > 6 else 9.0)
        wag = math.sin(t * 5.2) * 16.0
        if has_wings and ((is_back and not is_back_layer) or (not is_back and is_back_layer)):
            w_fill = (248, 250, 255, 255) if species == "angel" else (accent_main if species == "phoenix" else hoodie_dark)
            sides = (-side_dir,) if side_dir != 0 else (-1, 1)
            for sd in sides:
                ang = math.radians(sd * 6 + flap * sd * 0.4)
                wx, wy = tr(sd * 24, -102)
                raw_pts = [(0, 0), (sd * 68, -68), (sd * 124, -30), (sd * 86, 34), (sd * 20, 32)]
                pts = [_rot_pt(wx + px * s, wy + py * s, wx, wy, ang) for px, py in raw_pts]
                d.polygon(pts, fill=w_fill)
                d.line(pts + [pts[0]], fill=OUTLINE, width=max(2, int(4.5 * s)), joint="curve")
        if has_tail and ((is_back and not is_back_layer) or (not is_back and is_back_layer)):
            tail_side = -side_dir if side_dir != 0 else -1
            tx, ty = tr(0 if is_back else tail_side * 30, -2)
            cnt = 3 if species == "kitsune" else 1
            for i in range(cnt):
                spread = (i - 1) * 26.0 if cnt > 1 else 0.0
                ang = math.radians((-90 if is_back else tail_side * 18) + wag + spread)
                t_col = accent_main if (species == "kitsune" and i == 1) else hoodie_main
                raw_pts = [(0, -6), (tail_side * 54, -40), (tail_side * 86, -24), (tail_side * 58, 10), (0, 8)]
                pts = [_rot_pt(tx + px * s, ty + py * s, tx, ty, ang) for px, py in raw_pts]
                d.polygon(pts, fill=t_col)
                d.line(pts + [pts[0]], fill=OUTLINE, width=max(2, int(4.5 * s)), joint="curve")

    _draw_creature_wings_tail(True)

    head_c = tr(side_dir * 6, -torso_len - 62)

    def limb_joints(origin_local: tuple, a1: float, len1: float, a2: float, len2: float, pt_fn=tr):
        ox, oy = origin_local
        mx = ox + math.cos(a1) * len1 * pose_flip
        my = oy + math.sin(a1) * len1
        ex = mx + math.cos(a2) * len2 * pose_flip
        ey = my + math.sin(a2) * len2
        return pt_fn(ox, oy), pt_fn(mx, my), pt_fn(ex, ey)

    hip_off = (11 if side_dir != 0 else 21) * (1.45 if body_state == "bloated_2x" else 1.0)
    sh_off = (17 if side_dir != 0 else 35) * (1.38 if body_state == "bloated_2x" else 1.0)
    l_hip_p, l_knee_p, l_foot_p = limb_joints((-hip_off * pose_flip, 4), pose["l_hip"], u_leg, pose["l_kn"], l_leg, tr_hip)
    r_hip_p, r_knee_p, r_foot_p = limb_joints((hip_off * pose_flip, 4), pose["r_hip"], u_leg, pose["r_kn"], l_leg, tr_hip)
    l_sh_p, l_elb_p, l_hand_p = limb_joints((-sh_off * pose_flip, -torso_len + 18), pose["l_sh"], u_arm, pose["l_el"], l_arm, tr)
    r_sh_p, r_elb_p, r_hand_p = limb_joints((sh_off * pose_flip, -torso_len + 18), pose["r_sh"], u_arm, pose["r_el"], l_arm, tr)

    # 2. Back arm (seamless forearm + hand union behind overlapping sleeve)
    hr = 14.5 * s * (1.24 if body_state == "bloated_2x" else 1.0)
    _draw_limb_chain(d, [l_elb_p, l_hand_p], limb_w, limb_col_back, OUTLINE, ol_extra, end_radius=hr)
    _draw_capsule(d, l_sh_p, l_elb_p, sleeve_w, hoodie_dark, OUTLINE, ol_extra)

    # 3. Legs & Direction-Aware Sport Sneakers (seamless knee union)
    for idx_leg, (hp, kp, fp) in enumerate(((l_hip_p, l_knee_p, l_foot_p), (r_hip_p, r_knee_p, r_foot_p))):
        leg_col = limb_col_back if idx_leg == 0 else limb_col_front
        _draw_limb_chain(d, [hp, kp, fp], limb_w, leg_col, OUTLINE, ol_extra)

        sx_f, sy_f = fp
        sw, sh = 28 * s, 15 * s
        if is_back:
            d.rounded_rectangle([sx_f - sw * 0.72, sy_f - sh * 0.65, sx_f + sw * 0.72, sy_f + sh * 0.90], radius=max(3, int(9 * s)), fill=SHOE_BLACK, outline=OUTLINE, width=max(2, int(4 * s)))
            d.rounded_rectangle([sx_f - sw * 0.48, sy_f - sh * 0.45, sx_f + sw * 0.48, sy_f + sh * 0.10], radius=max(2, int(4 * s)), fill=hoodie_main)
        elif side_dir < 0:
            d.rounded_rectangle([sx_f - sw * 1.22, sy_f - sh * 0.65, sx_f + sw * 0.62, sy_f + sh * 0.95], radius=max(3, int(9 * s)), fill=SHOE_BLACK, outline=OUTLINE, width=max(2, int(4 * s)))
            d.rounded_rectangle([sx_f + sw * 0.15, sy_f - sh * 0.42, sx_f + sw * 0.56, sy_f + sh * 0.45], radius=max(2, int(4 * s)), fill=hoodie_main)
            d.line([sx_f - sw * 1.12, sy_f + sh * 0.68, sx_f + sw * 0.54, sy_f + sh * 0.68], fill=WHITE, width=max(2, int(5 * s)))
        else:
            d.rounded_rectangle([sx_f - sw * 0.62, sy_f - sh * 0.65, sx_f + sw * 1.22, sy_f + sh * 0.95], radius=max(3, int(9 * s)), fill=SHOE_BLACK, outline=OUTLINE, width=max(2, int(4 * s)))
            d.rounded_rectangle([sx_f - sw * 0.56, sy_f - sh * 0.42, sx_f - sw * 0.15, sy_f + sh * 0.45], radius=max(2, int(4 * s)), fill=hoodie_main)
            d.line([sx_f - sw * 0.54, sy_f + sh * 0.68, sx_f + sw * 1.12, sy_f + sh * 0.68], fill=WHITE, width=max(2, int(5 * s)))

    # 4. Sculpted Torso (5-Facing & Obese/Thin Body State Proportions)
    is_fat = body_state == "bloated_2x"
    is_thin = body_state == "withered_thin"
    raw_sh_w = 58 if body_state in ("chest_buff", "bloated_2x") else (29 if is_thin else (46 if is_creature else 40))
    sh_w = int(round(raw_sh_w * 0.80)) if side_dir != 0 else raw_sh_w
    if is_fat:
        if side_dir != 0:
            def fx(lx): return lx if side_dir > 0 else -lx
            torso_pts = [
                tr(-sh_w, -torso_len + 6), tr(sh_w, -torso_len + 6),
                tr(fx(62), -torso_len * 0.62), tr(fx(80), -torso_len * 0.22),
                tr(fx(68), 10), tr(fx(46), 22),
                tr(-fx(42), 22), tr(-fx(48), -8), tr(-side_dir * 44, -torso_len * 0.55),
            ]
            shade_pts = [tr(-sh_w, -torso_len + 6), tr(-sh_w * 0.25, -torso_len + 6), tr(-fx(18), 22), tr(-fx(42), 22), tr(-fx(48), -8), tr(-side_dir * 44, -torso_len * 0.55)]
            hi_pts = [tr(fx(30), -torso_len * 0.65), tr(fx(62), -torso_len * 0.55), tr(fx(74), -torso_len * 0.20), tr(fx(48), -torso_len * 0.15)]
        else:
            torso_pts = [
                tr(-sh_w, -torso_len + 6), tr(sh_w, -torso_len + 6),
                tr(82, -torso_len * 0.56), tr(92, -torso_len * 0.18), tr(78, 12), tr(56, 24),
                tr(-56, 24), tr(-78, 12), tr(-92, -torso_len * 0.18), tr(-82, -torso_len * 0.56),
            ]
            shade_pts = [tr(-sh_w, -torso_len + 6), tr(-24, -torso_len + 6), tr(-28, 24), tr(-56, 24), tr(-78, 12), tr(-92, -torso_len * 0.18), tr(-82, -torso_len * 0.56)]
            hi_pts = [tr(34, -torso_len + 10), tr(72, -torso_len * 0.52), tr(84, -torso_len * 0.18), tr(50, -torso_len * 0.14)]
    else:
        waist_w = (25 if side_dir != 0 else 33) if is_thin else (39 if side_dir != 0 else 50)
        hem_w = (23 if side_dir != 0 else 29) if is_thin else (35 if side_dir != 0 else 44)
        mid_w = round((sh_w + waist_w) * 0.50)
        mid_curve_x = math.sin(rot) * 9.0
        torso_pts = [
            tr(-sh_w, -torso_len + 8), tr(0, -torso_len + 4), tr(sh_w, -torso_len + 8),
            tr(mid_w + mid_curve_x, -torso_len * 0.45), tr(waist_w, 6), tr(hem_w, 17),
            tr(0, 20), tr(-hem_w, 17), tr(-waist_w, 6), tr(-mid_w + mid_curve_x, -torso_len * 0.45),
        ]
        shade_pts = [tr(-sh_w, -torso_len + 8), tr(-sh_w * 0.3, -torso_len + 6), tr(-hem_w * 0.32, 20), tr(-hem_w, 17), tr(-waist_w, 6), tr(-mid_w + mid_curve_x, -torso_len * 0.45)]
        hi_pts = [tr(sh_w * 0.52, -torso_len + 8), tr(sh_w * 0.9, -torso_len + 8), tr(mid_w * 0.88 + mid_curve_x, -torso_len * 0.45), tr(waist_w * 0.9, 6), tr(waist_w * 0.6, 6)]
    d.polygon(torso_pts, fill=hoodie_main)
    d.polygon(shade_pts, fill=hoodie_dark)
    d.polygon(hi_pts, fill=hoodie_hi)
    if is_creature and not is_back and not is_sil:
        b_shift = side_dir * 10
        chest_pts = [tr(b_shift - 20, -torso_len + 20), tr(b_shift + 20, -torso_len + 20), tr(b_shift + 24, 6), tr(b_shift - 24, 6)]
        d.polygon(chest_pts, fill=accent_main)
        if species == "golem":
            gx, gy = tr(b_shift, -torso_len * 0.56)
            d.ellipse([gx - 15 * s, gy - 15 * s, gx + 15 * s, gy + 15 * s], fill=accent_main, outline=OUTLINE, width=max(2, int(3 * s)))
    elif not is_back and not is_creature:
        pk_shift = side_dir * 8
        if outfit == "suit_tie":
            shirt_pts = [tr(pk_shift - 14, -torso_len + 8), tr(pk_shift + 14, -torso_len + 8), tr(pk_shift + 2, -torso_len + 56)]
            d.polygon(shirt_pts, fill=WHITE)
            d.line(shirt_pts + [shirt_pts[0]], fill=OUTLINE, width=max(1, int(2.5 * s)))
            tie_pts = [tr(pk_shift - 4, -torso_len + 18), tr(pk_shift + 4, -torso_len + 18), tr(pk_shift + 6, -36), tr(pk_shift, -24), tr(pk_shift - 6, -36)]
            d.polygon(tie_pts, fill=(220, 38, 38, 255))
            d.line(tie_pts + [tie_pts[0]], fill=OUTLINE, width=max(1, int(2 * s)))
        elif outfit == "apron":
            ap_pts = [tr(pk_shift - 22, -torso_len + 26), tr(pk_shift + 22, -torso_len + 26), tr(pk_shift + 28, 14), tr(pk_shift - 28, 14)]
            d.polygon(ap_pts, fill=WHITE)
            d.line(ap_pts + [ap_pts[0]], fill=OUTLINE, width=max(1, int(3 * s)))
        elif outfit == "lab_coat":
            shirt_pts = [tr(pk_shift - 13, -torso_len + 8), tr(pk_shift + 13, -torso_len + 8), tr(pk_shift + 10, 14), tr(pk_shift - 10, 14)]
            d.polygon(shirt_pts, fill=(56, 189, 248, 255))
            d.line([tr(pk_shift, -torso_len + 8), tr(pk_shift, 14)], fill=OUTLINE, width=max(1, int(2.5 * s)))
        elif outfit == "casual_tee":
            pass
        else:
            pocket_pts = [tr(pk_shift - 20, -30), tr(pk_shift + 20, -30), tr(pk_shift + 26, 4), tr(pk_shift - 26, 4)]
            d.line([pocket_pts[0], pocket_pts[1], pocket_pts[2], pocket_pts[3], pocket_pts[0]], fill=OUTLINE, width=max(2, int(3.5 * s)))
    elif is_back:
        d.line([tr(0, -torso_len + 14), tr(0, 14)], fill=hoodie_dark, width=max(2, int(4.5 * s)))
        if species in ("dragon", "shark", "monster"):
            for k in range(3):
                sx_p, sy_p = tr(0, -torso_len + 28 + k * 34)
                sp_pts = [(sx_p - 8 * s, sy_p + 10 * s), (sx_p, sy_p - 12 * s), (sx_p + 8 * s, sy_p + 10 * s)]
                d.polygon(sp_pts, fill=accent_main)
                d.line(sp_pts + [sp_pts[0]], fill=OUTLINE, width=max(1, int(3 * s)))

    d.line(torso_pts + [torso_pts[0]], fill=(125, 211, 252, 220) if is_sil else OUTLINE, width=max(3, int(5 * s)), joint="curve")

    if outfit == "hoodie" or is_creature:
        hood_l, hood_r = tr(-sh_w * 0.85, -torso_len + 4), tr(sh_w * 0.85, -torso_len + 4)
        _draw_capsule(d, hood_l, hood_r, max(4, int(20 * s)), hoodie_main, OUTLINE, max(3, int(6 * s)))

    if not is_back and not is_creature and outfit == "hoodie":
        sw_ang = pose["string_swing"]
        for sx_d in (-10 + side_dir * 8, 10 + side_dir * 8):
            p_top = tr(sx_d, -torso_len + 12)
            p_bot = tr(sx_d + math.sin(sw_ang) * 22, -torso_len + 48 - abs(math.sin(sw_ang)) * 10)
            d.line([p_top, p_bot], fill=OUTLINE, width=max(2, int(6 * s)))
            d.line([p_top, p_bot], fill=WHITE, width=max(1, int(3.5 * s)))

    # 5. Front arm (right, seamless forearm + hand) + optional food/hand prop
    _draw_limb_chain(d, [r_elb_p, r_hand_p], limb_w, limb_col_front, OUTLINE, ol_extra, end_radius=hr)
    _draw_capsule(d, r_sh_p, r_elb_p, sleeve_w, hoodie_main, OUTLINE, ol_extra)
    if anim == "idea_point" and not is_sil and not is_back:
        # QA Round 3: an extended index finger along the forearm axis,
        # so the pointing gesture reads as pointing, not a waving fist.
        # Screen-space direction (elbow -> hand) already carries every
        # facing/rotation transform, so the finger always aims where
        # the arm aims. Not mirrored in the JS preview (see note).
        _fx0, _fy0 = r_elb_p
        _fx1, _fy1 = r_hand_p
        _flen = math.hypot(_fx1 - _fx0, _fy1 - _fy0)
        if _flen > 1.0:
            _ux, _uy = (_fx1 - _fx0) / _flen, (_fy1 - _fy0) / _flen
            # Fidelity Round 5: longer finger (26 -> 36px) so the point
            # reads at video scale; still along the forearm axis.
            _tip = (_fx1 + _ux * 36 * s, _fy1 + _uy * 36 * s)
            _draw_capsule(d, r_hand_p, _tip, max(3, int(round(9 * s))), limb_col_front, OUTLINE, max(2, int(round(4 * s))))

    if pose["fx"] == "eat_prop":
        px, py = r_hand_p[0] - 8 * s, r_hand_p[1] - 18 * s
        pr = 22 * s
        d.ellipse([px - pr, py - pr * 0.72, px + pr, py + pr * 0.72], fill=(242, 178, 72, 255), outline=OUTLINE, width=max(2, int(3.5 * s)))
        d.rectangle([px - pr * 0.95, py - pr * 0.14, px + pr * 0.95, py + pr * 0.18], fill=(122, 62, 34, 255), outline=OUTLINE, width=max(1, int(2.5 * s)))
        d.line([px - pr * 0.85, py - pr * 0.18, px + pr * 0.85, py - pr * 0.18], fill=(82, 206, 86, 255), width=max(2, int(4.5 * s)))
    elif not is_sil and not is_back:
        resolved_prop = resolve_hand_prop(anim, hand_prop, scene_text)
        _draw_hand_prop(d, resolved_prop, r_hand_p, s, OUTLINE)

    _draw_creature_wings_tail(False)

    # 6. Cel-Shaded Head + Creature Features + 5 Facings
    head_r = 59 * s
    hx, hy = head_c
    head_lw = max(3, int(6 * s))
    eye_ang = rot + eff_head_tilt

    if is_creature:
        ol_c = (125, 211, 252, 220) if is_sil else OUTLINE
        if species == "lion":
            mane_pts = []
            for k in range(16):
                a = (k / 16.0) * math.pi * 2.0
                r_m = head_r * (1.42 if k % 2 == 0 else 1.12)
                mane_pts.append(_rot_pt(hx + math.cos(a) * r_m - side_dir * 8 * s, hy + math.sin(a) * r_m, hx, hy, eye_ang))
            d.polygon(mane_pts, fill=(12, 16, 28, 255) if is_sil else accent_main)
            d.line(mane_pts + [mane_pts[0]], fill=ol_c, width=max(2, int(5 * s)))
        elif species in ("wolf", "werewolf", "cat", "kitsune"):
            for sd in (-1, 1):
                ex_o = sd * 38 * s - side_dir * 10 * s
                ear_pts = [_rot_pt(hx + ex_o + px, hy + py, hx, hy, eye_ang) for px, py in [(-20 * s, -28 * s), (sd * 8 * s, -92 * s), (20 * s, -40 * s)]]
                d.polygon(ear_pts, fill=(12, 16, 28, 255) if is_sil else hoodie_main)
                d.line(ear_pts + [ear_pts[0]], fill=ol_c, width=max(2, int(5 * s)))
                if not is_back and not is_sil:
                    in_pts = [_rot_pt(hx + ex_o + px, hy + py, hx, hy, eye_ang) for px, py in [(-10 * s, -36 * s), (sd * 6 * s, -76 * s), (10 * s, -42 * s)]]
                    d.polygon(in_pts, fill=accent_main)
        elif species == "bear":
            for sd in (-1, 1):
                ecx, ecy = _rot_pt(hx + sd * 44 * s - side_dir * 8 * s, hy - 44 * s, hx, hy, eye_ang)
                d.ellipse([ecx - 21 * s, ecy - 21 * s, ecx + 21 * s, ecy + 21 * s], fill=(12, 16, 28, 255) if is_sil else hoodie_main, outline=ol_c, width=max(2, int(5 * s)))
        elif species in ("dragon", "demon", "monster"):
            for sd in (-1, 1):
                h_pts = [_rot_pt(hx + px, hy + py, hx, hy, eye_ang) for px, py in [(sd * 22 * s, -44 * s), (sd * 54 * s, -74 * s), (sd * 44 * s, -104 * s), (sd * 8 * s, -50 * s)]]
                d.polygon(h_pts, fill=(12, 16, 28, 255) if is_sil else accent_main)
                d.line(h_pts + [h_pts[0]], fill=ol_c, width=max(2, int(5 * s)))
        elif species == "shark":
            f_pts = [_rot_pt(hx + px, hy + py, hx, hy, eye_ang) for px, py in [(-16 * s, -52 * s), (14 * s, -102 * s), (26 * s, -94 * s), (18 * s, -48 * s)]]
            d.polygon(f_pts, fill=(12, 16, 28, 255) if is_sil else hoodie_main)
            d.line(f_pts + [f_pts[0]], fill=ol_c, width=max(2, int(5 * s)))
        elif species in ("eagle", "phoenix"):
            c_pts = [_rot_pt(hx + px, hy + py, hx, hy, eye_ang) for px, py in [(-20 * s, -48 * s), (-4 * s, -96 * s), (12 * s, -54 * s), (28 * s, -86 * s), (30 * s, -44 * s)]]
            d.polygon(c_pts, fill=(12, 16, 28, 255) if is_sil else accent_main)
            d.line(c_pts + [c_pts[0]], fill=ol_c, width=max(2, int(5 * s)))
        elif species == "angel":
            hcx, hcy = _rot_pt(hx, hy - 76 * s, hx, hy, eye_ang)
            d.ellipse([hcx - 38 * s, hcy - 11 * s, hcx + 38 * s, hcy + 11 * s], outline=(250, 204, 21, 255), width=max(3, int(6 * s)))

    head_fill = (12, 16, 28, 255) if is_sil else (hoodie_dark if is_creature else WHITE_SHADE)
    head_lit = (18, 24, 42, 255) if is_sil else (hoodie_main if is_creature else WHITE)
    if species == "golem":
        d.rounded_rectangle([hx - head_r * 0.92, hy - head_r * 0.92, hx + head_r * 0.92, hy + head_r * 0.92], radius=max(4, int(18 * s)), fill=head_fill, outline=(125, 211, 252, 220) if is_sil else OUTLINE, width=head_lw)
    else:
        d.ellipse([hx - head_r, hy - head_r, hx + head_r, hy + head_r], fill=head_fill, outline=OUTLINE, width=head_lw)
        lit_r = head_r * 0.89
        d.ellipse([hx - lit_r + 5 * s, hy - lit_r - 5 * s, hx + lit_r + 5 * s, hy + lit_r - 5 * s], fill=head_lit)
        if not is_sil:
            # QA Round 3: the head shine must be composited, not drawn
            # directly. ImageDraw replaces pixels, so the old direct draw
            # of this semi-transparent (alpha 195) ellipse punched a
            # see-through hole in the opaque head — background text
            # (e.g. the server room "AI CORE // SYS" panel) showed
            # through the forehead as ghost letters. Same pattern as
            # the Round 2 phone_glow fix: separate overlay, then
            # alpha_composite, so the shine washes over the head and
            # the head stays opaque.
            _hl_ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            _hl_d = ImageDraw.Draw(_hl_ov)
            _hl_d.ellipse([hx + 16 * s, hy - 42 * s, hx + 36 * s, hy - 26 * s], fill=(255, 255, 255, 195))
            overlay.alpha_composite(_hl_ov)
        d.ellipse([hx - head_r, hy - head_r, hx + head_r, hy + head_r], outline=(125, 211, 252, 220) if is_sil else OUTLINE, width=head_lw)

    em = pose["eye_mode"]
    bm = pose["brow_mode"]
    txt_low = (scene_text or "").lower()
    char_eye_state = str(char.get("eye_state") or "").lower()
    has_eye_bags = char_eye_state in ("eye_bags", "bloodshot") or any(k in txt_low for k in ("thâm quầng", "đỏ ngầu", "mất ngủ", "không ngủ", "bloodshot", "eye bag", "sleepless", "insomnia", "exhausted eyes"))
    has_bloodshot = char_eye_state == "bloodshot" or any(k in txt_low for k in ("đỏ ngầu", "bloodshot"))
    if any(k in txt_low for k in ("nhắm nghiền", "eyes closed", "nằm bất động", "gục mặt")) and em != "blink":
        em = "closed_tight"
    elif has_bloodshot and em in ("normal", "tired"):
        em = "wide"
    has_phone_glow = bool(char.get("phone_glow")) or (resolve_hand_prop(anim, hand_prop, scene_text) == "smartphone" and str(char.get("lighting_mood") or "").lower() in ("3am_dark", "starry_night", "backlit_nightmare", "auto"))

    if facing == "back_ots":
        hood_back_r = head_r * 0.94
        # Stream C (fix-6): the back of the head is ONE hood, not two
        # tones. The old pieslice (345°→195°) covered only the lower
        # ~210° of the head, leaving a white crescent on top and a
        # diagonal seam — on screen the head read as split white/red
        # with a stripe down the middle (F2/F4 S09). A full hood
        # ellipse in the hoodie colour + the centre seam reads as the
        # back of a hooded head. Mirrored in
        # static/stickman_preview.js. (Creatures already used a full
        # ellipse; only the fill differs.)
        if not is_creature or species == "reaper":
            d.ellipse([hx - hood_back_r, hy - hood_back_r, hx + hood_back_r, hy + hood_back_r], fill=hoodie_main, outline=OUTLINE, width=max(2, int(5 * s)))
        else:
            d.ellipse([hx - hood_back_r, hy - hood_back_r, hx + hood_back_r, hy + hood_back_r], fill=hoodie_dark, outline=OUTLINE, width=max(2, int(5 * s)))
        d.line([(hx, hy - hood_back_r * 0.35), (hx, hy + hood_back_r * 0.98)], fill=hoodie_dark if not is_creature else OUTLINE, width=max(2, int(6 * s)))
    elif is_sil:
        f_sh = side_dir * 18 * s
        for side in (-1, 1):
            is_far_eye = (side_dir > 0 and side < 0) or (side_dir < 0 and side > 0)
            sc_eye = 0.65 if is_far_eye else 1.0
            ex, ey = _rot_pt(hx + f_sh + side * 19 * s * sc_eye, hy - 2 * s, hx, hy, eye_ang)
            d.ellipse([ex - 16 * s * sc_eye, ey - 12 * s, ex + 16 * s * sc_eye, ey + 12 * s], fill=(186, 230, 253, 88))
            d.ellipse([ex - 10 * s * sc_eye, ey - 7 * s, ex + 10 * s * sc_eye, ey + 7 * s], fill=(255, 255, 255, 255))
    else:
        face_shift = side_dir * 14 * s
        if side_dir != 0:
            n_col = (250, 204, 21, 255) if species in ("eagle", "phoenix") else (accent_main if is_creature else WHITE)
            nose_base_x = (head_r + 6 * s) if (species in ("eagle", "phoenix") or is_creature) else (head_r - 8 * s)
            if species in ("eagle", "phoenix") or is_creature:
                n_pts = [_rot_pt(hx + side_dir * nose_base_x + px, hy + 6 * s + py, hx, hy, eye_ang) for px, py in [(-side_dir * 14 * s, -9 * s), (side_dir * 20 * s, 1 * s), (-side_dir * 12 * s, 12 * s)]]
            else:
                # Stream C (fix-6): the human nose is a short stroke,
                # not a closed triangle. The Round 2 triangle sat
                # inside the silhouette but still read on screen as a
                # stray dark triangle floating on the cheek (F1 S03),
                # because a closed, outlined polygon at eye level,
                # detached from the eyes/mouth, does not read as a
                # nose. A single short vertical tick at a fixed inset
                # from the head edge reads as a nose profile and can
                # never protrude or float. Mirrored in
                # static/stickman_preview.js.
                _n1 = _rot_pt(hx + side_dir * (head_r - 12 * s), hy - 2 * s, hx, hy, eye_ang)
                _n2 = _rot_pt(hx + side_dir * (head_r - 12 * s), hy + 9 * s, hx, hy, eye_ang)
                d.line([_n1, _n2], fill=OUTLINE, width=max(2, int(4 * s)))
                n_pts = []
            if n_pts:
                d.polygon(n_pts, fill=n_col)
                d.line(n_pts + [n_pts[0]], fill=OUTLINE, width=max(2, int(4 * s)), joint="curve")
        elif species in ("eagle", "phoenix"):
            b_pts = [_rot_pt(hx + px, hy + 14 * s + py, hx, hy, eye_ang) for px, py in [(-14 * s, -6 * s), (14 * s, -6 * s), (0, 22 * s)]]
            d.polygon(b_pts, fill=(250, 204, 21, 255))
            d.line(b_pts + [b_pts[0]], fill=OUTLINE, width=max(2, int(4 * s)))
        elif species in ("wolf", "werewolf", "bear", "kitsune", "cat"):
            mx_c, my_c = _rot_pt(hx, hy + 20 * s, hx, hy, eye_ang)
            d.ellipse([mx_c - 24 * s, my_c - 16 * s, mx_c + 24 * s, my_c + 16 * s], fill=accent_main, outline=OUTLINE, width=max(2, int(3.5 * s)))
            d.ellipse([mx_c - 9 * s, my_c - 12 * s, mx_c + 9 * s, my_c], fill=OUTLINE)

        for side in (-1, 1):
            is_far_eye = (side_dir > 0 and side < 0) or (side_dir < 0 and side > 0)
            sc_eye = 0.72 if is_far_eye else 1.0
            eye_off_x = (-side_dir * 15 * s if is_far_eye else side_dir * 14 * s) if side_dir != 0 else (side * 17 * s)
            ex, ey = _rot_pt(hx + face_shift + eye_off_x, hy - 2 * s, hx, hy, eye_ang)
            if has_eye_bags:
                d.arc([ex - 14 * s * sc_eye, ey + 4 * s, ex + 14 * s * sc_eye, ey + 20 * s], start=12, end=168, fill=(88, 72, 128, 210), width=max(2, int(4.5 * s)))
            if em == "blink":
                d.line([ex - 11 * s * sc_eye, ey, ex + 11 * s * sc_eye, ey], fill=OUTLINE, width=max(2, int(4.5 * s)))
            elif em == "closed_tight":
                sz = 9 * s * sc_eye
                if side < 0:
                    d.line([ex - sz, ey - 5 * s, ex + sz * 0.7, ey, ex - sz, ey + 5 * s], fill=OUTLINE, width=max(2, int(4.2 * s)))
                else:
                    d.line([ex + sz, ey - 5 * s, ex - sz * 0.7, ey, ex + sz, ey + 5 * s], fill=OUTLINE, width=max(2, int(4.2 * s)))
            elif em == "tired":
                er = 10.5 * s * sc_eye
                d.arc([ex - er, ey - er * 0.4, ex + er, ey + er * 0.9], start=10, end=170, fill=OUTLINE, width=max(2, int(4.2 * s)))
                d.line([ex - er, ey - 2 * s, ex + er, ey - 2 * s], fill=OUTLINE, width=max(2, int(3.5 * s)))
            elif em == "wide" or (em == "normal" and eye_style == "wide_cartoon"):
                er = 13.5 * s * sc_eye
                d.ellipse([ex - er, ey - er * 1.16, ex + er, ey + er * 1.16], fill=(255, 255, 255, 255), outline=OUTLINE, width=max(2, int(3.8 * s)))
                if has_bloodshot:
                    d.line([ex - er * 0.85, ey - 3 * s, ex - 4 * s, ey], fill=(220, 38, 38, 220), width=max(1, int(2.2 * s)))
                    d.line([ex + er * 0.85, ey + 3 * s, ex + 4 * s, ey + 1 * s], fill=(220, 38, 38, 220), width=max(1, int(2.2 * s)))
                pr = 6.5 * s * sc_eye
                d.ellipse([ex - pr, ey - pr, ex + pr, ey + pr], fill=OUTLINE)
                d.ellipse([ex - 3 * s, ey - 4 * s, ex + 1.5 * s, ey], fill=(255, 255, 255, 255))
            elif em == "dizzy":
                sz = 9.5 * s * sc_eye
                d.line([ex - sz, ey - sz, ex + sz, ey + sz], fill=OUTLINE, width=max(2, int(4.5 * s)))
                d.line([ex - sz, ey + sz, ex + sz, ey - sz], fill=OUTLINE, width=max(2, int(4.5 * s)))
            elif em == "happy":
                er = 11.5 * s * sc_eye
                d.arc([ex - er, ey - er, ex + er, ey + er], start=190, end=350, fill=OUTLINE, width=max(2, int(4.5 * s)))
            elif eye_style == "dot":
                er = 6.5 * s * sc_eye
                d.ellipse([ex - er, ey - er, ex + er, ey + er], fill=OUTLINE)
                d.ellipse([ex - 2 * s, ey - 3.5 * s, ex + 1.2 * s, ey - 0.5 * s], fill=(255, 255, 255, 255))
            else:
                er = 9 * s * sc_eye
                d.ellipse([ex - er, ey - er * 1.22, ex + er, ey + er * 1.22], fill=OUTLINE)
                d.ellipse([ex - 3.5 * s, ey - 5.5 * s, ex + 2 * s, ey], fill=(255, 255, 255, 255))

            brow_y = -22 * s if bm != "shocked" else -29 * s
            in_dy = 0.0
            out_dy = 0.0
            if bm == "angry":
                in_dy, out_dy = 5 * s, -4 * s
            elif bm == "worried":
                in_dy, out_dy = -5 * s, 5 * s
            elif bm == "shocked" or bm == "happy":
                in_dy, out_dy = -4 * s, -2 * s

            brow_in_x = (eye_off_x - side * 9 * s * sc_eye) if side_dir != 0 else (side * 8 * s * sc_eye)
            brow_out_x = (eye_off_x + side * 11 * s * sc_eye) if side_dir != 0 else (side * 28 * s * sc_eye)
            b_in = _rot_pt(hx + face_shift + brow_in_x, hy + brow_y + in_dy, hx, hy, eye_ang)
            b_out = _rot_pt(hx + face_shift + brow_out_x, hy + brow_y + out_dy, hx, hy, eye_ang)
            _draw_capsule(d, b_in, b_out, max(2, int(5.5 * s)), OUTLINE)

        mouth_off_x = (face_shift + side_dir * 3 * s) if side_dir != 0 else face_shift
        _draw_mouth(d, pose.get("mouth_mode", "none"), hx + mouth_off_x, hy, eye_ang, s, t, OUTLINE)
        _draw_accessory(d, accessory, hx, hy, head_r, eye_ang, s, OUTLINE, hoodie_main, hoodie_dark)
        if has_phone_glow:
            # Cold cyan light cast from smartphone screen onto front of face & hoodie.
            # Drawn on a separate overlay and alpha-composited: drawing it
            # directly on the actor overlay with ImageDraw would REPLACE
            # the head/face pixels with translucent cyan, so the final
            # composite showed the background through the face as a
            # saturated disc, erasing eyes/mouth (QA R2). Compositing
            # washes over the face instead, matching the JS canvas
            # preview (rgba wash).
            _glow_ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            _gd = ImageDraw.Draw(_glow_ov)
            _gd.ellipse([hx - head_r * 0.65, hy - head_r * 0.55, hx + head_r * 1.05, hy + head_r * 0.95], fill=(56, 189, 248, 52))
            overlay.alpha_composite(_glow_ov)

    # 7. Stylized Action FX
    fx = pose["fx"]
    if fx == "idea_bulb":
        # Stream C (until-done): the idea bulb is a CONCEPT prop, and
        # the rig is its last channel into the frame. The pool's
        # rig_fx rule draws it only when the shot itself is about an
        # idea; an idea_point pose on a whale / golem / nest shot
        # whose text never names an idea gets the pose without the
        # floating bulb. The rig receives no scene dict, only
        # scene_text + the theme in the character config, so the pool
        # decision is built from exactly those two inputs. No text at
        # all (bare preview / unit calls with no scene context) means
        # there is no evidence to judge: the gate cannot distinguish
        # "shot is not about an idea" from "caller passed no scene",
        # so the old behaviour is kept and the bulb draws. The real
        # render path always passes title + action + narration.
        try:
            from modules.context_gate import pool_decision as _pool_decision
            _txt = str(scene_text or "").strip()
            _theme = str(char.get("world_theme") or "").strip()
            # Gate only on actual scene text: the theme alone is not
            # a scene description and cannot evidence an idea.
            if _txt:
                _pseudo = {
                    "world_theme": _theme,
                    "bg_description": _txt,
                    "title": "",
                    "narration": _txt,
                }
                _ok, _reason = _pool_decision(_pseudo, "idea_bulb", "rig_fx", anim=anim)
                if not _ok:
                    fx = None
        except Exception:
            pass
    if fx == "shock_lines":
        pulse = 1.0 + 0.18 * math.sin(t * 18.0)
        for k in range(5):
            a = -2.4 + k * 0.45
            r1 = head_r * 1.24 * pulse
            r2 = head_r * 1.60 * pulse
            p1 = (hx + math.cos(a) * r1, hy + math.sin(a) * r1)
            p2 = (hx + math.cos(a) * r2, hy + math.sin(a) * r2)
            _draw_capsule(d, p1, p2, max(2, int(5 * s)), (255, 224, 50, 245), OUTLINE, max(2, int(3 * s)))
    elif fx == "idea_bulb":
        # Fidelity Round 2: the old plain disc + wide halo read as a
        # SECOND SUN at giant/pointing scale. A real lightbulb: smaller,
        # closer to the head, teardrop glass + screw base + filament +
        # short rays, so it can never be mistaken for the sky sun.
        bx, by = hx + 52 * s, hy - 78 * s + 6 * math.sin(t * 6.0)
        br = 17 * s
        d.ellipse([bx - br * 1.35, by - br * 1.35, bx + br * 1.35, by + br * 1.35], fill=(255, 232, 65, 60))
        d.ellipse([bx - br, by - br, bx + br, by + br], fill=(255, 232, 55, 255), outline=OUTLINE, width=max(2, int(4 * s)))
        d.polygon([(bx - br * 0.45, by + br * 0.75), (bx + br * 0.45, by + br * 0.75), (bx + br * 0.30, by + br * 1.55), (bx - br * 0.30, by + br * 1.55)], fill=(148, 163, 184, 255), outline=OUTLINE, width=max(2, int(3 * s)))
        d.line([(bx - br * 0.42, by + br * 1.05), (bx + br * 0.42, by + br * 1.05)], fill=OUTLINE, width=max(2, int(3 * s)))
        d.line([(bx - br * 0.5, by + br * 0.55), (bx - br * 0.18, by - br * 0.15), (bx + br * 0.18, by - br * 0.15), (bx + br * 0.5, by + br * 0.55)], fill=(249, 115, 22, 255), width=max(2, int(3 * s)), joint="curve")
        for _rx, _ry in ((-1.35, -0.9), (0, -1.5), (1.35, -0.9)):
            d.line([(bx + _rx * br, by + _ry * br), (bx + _rx * br * 1.35, by + _ry * br * 1.35)], fill=(255, 232, 55, 230), width=max(2, int(3 * s)))
    elif fx == "impact_dust":
        age = max(0.0, t - 1.28)
        if age < 1.2:
            alpha = int(205 * (1.0 - age / 1.2))
            for k in (-1, 1):
                for sub in range(2):
                    px = hip_x + k * (42 + sub * 28 + age * 105) * s
                    py = hip_y + (22 - sub * 14 - age * 28) * s
                    pr = (26 - sub * 6 + age * 22) * s
                    d.ellipse([px - pr, py - pr, px + pr, py + pr], fill=(240, 242, 248, alpha), outline=(20, 23, 36, int(alpha * 0.7)), width=max(1, int(3 * s)))
    elif fx == "speed_lines":
        for k in range(4):
            ly = hip_y - 110 * s + k * 65 * s
            lx = hip_x - 110 * s - ((t * 420 + k * 55) % 90) * s
            _draw_capsule(d, (lx - 60 * s, ly), (lx, ly), max(2, int(4 * s)), (255, 255, 255, 190))
    elif fx == "speed_lines_up":
        for k in range(5):
            lx = hip_x - 95 * s + k * 48 * s
            ly = hip_y + 80 * s + ((t * 360 + k * 45) % 95) * s
            _draw_capsule(d, (lx, ly - 55 * s), (lx, ly), max(2, int(4 * s)), (255, 255, 255, 190))
    elif fx == "speed_lines_fall":
        for k in range(7):
            lx = hip_x - 135 * s + k * 45 * s
            ly = hip_y + 140 * s - ((t * 720 + k * 65) % 260) * s
            _draw_capsule(d, (lx, ly), (lx, ly - 95 * s), max(2, int(4 * s)), (255, 255, 255, 200))
    elif fx == "float_sparkles":
        for k in range(5):
            ang = t * 2.2 + k * 1.25
            fx_p = hip_x + math.cos(ang) * 95 * s
            fy_p = hip_y - 75 * s + math.sin(ang * 1.3) * 85 * s
            rr = 6 * s
            d.polygon([(fx_p, fy_p - rr), (fx_p + rr * 0.7, fy_p), (fx_p, fy_p + rr), (fx_p - rr * 0.7, fy_p)], fill=(140, 230, 255, 210))
    elif fx == "hunger_waves":
        belly_x, belly_y = tr(0, -32)
        for side in (-1, 1):
            wiggle = 6 * math.sin(t * 16.0 + side) * s
            wx = belly_x + side * (62 + abs(wiggle) * 0.5) * s
            wy = belly_y + wiggle
            d.arc([wx - 14 * s, wy - 22 * s, wx + 14 * s, wy + 22 * s], start=100 if side < 0 else 280, end=260 if side < 0 else 80, fill=(255, 178, 60, 220), width=max(2, int(4 * s)))
    elif fx == "sweat_drop":
        drop_y = hy - 34 * s + ((t * 48) % 34) * s
        drop_x = hx + 46 * s
        pts = [(drop_x, drop_y - 12 * s), (drop_x + 8 * s, drop_y + 4 * s), (drop_x, drop_y + 11 * s), (drop_x - 8 * s, drop_y + 4 * s)]
        d.polygon(pts, fill=(108, 206, 255, 235))
        d.line(pts + [pts[0]], fill=OUTLINE, width=max(1, int(2.5 * s)), joint="curve")
    elif fx == "freeze_chill":
        for k in range(6):
            ang = k * (math.pi / 3.0) + 0.3
            cx_i = hip_x + math.cos(ang) * 105 * s
            cy_i = hip_y - 80 * s + math.sin(ang) * 115 * s
            rr = 8 * s
            d.line([cx_i - rr, cy_i, cx_i + rr, cy_i], fill=(175, 240, 255, 220), width=max(2, int(3 * s)))
            d.line([cx_i, cy_i - rr, cx_i, cy_i + rr], fill=(175, 240, 255, 220), width=max(2, int(3 * s)))
    elif fx == "mind_burst":
        pulse = 1.0 + 0.22 * math.sin(t * 20.0)
        for k in range(6):
            a = -2.75 + k * 0.48
            r1 = head_r * 1.15 * pulse
            r2 = head_r * 1.65 * pulse
            mx = hx + math.cos(a + 0.08) * ((r1 + r2) * 0.5)
            my = hy + math.sin(a + 0.08) * ((r1 + r2) * 0.5)
            p1 = (hx + math.cos(a) * r1, hy + math.sin(a) * r1)
            p2 = (hx + math.cos(a) * r2, hy + math.sin(a) * r2)
            d.line([p1, (mx, my), p2], fill=(255, 118, 56, 245), width=max(2, int(4.5 * s)))
    elif fx == "confetti_burst":
        colors = [(255, 224, 58, 240), (72, 224, 255, 240), (255, 86, 128, 240), (96, 238, 128, 240)]
        for k in range(8):
            ang = k * 0.78 + t * 2.5
            rad = (88 + 26 * math.sin(t * 6.0 + k)) * s
            cx_c = hx + math.cos(ang) * rad
            cy_c = hy - 25 * s + math.sin(ang) * rad * 0.75
            d.rectangle([cx_c - 6 * s, cy_c - 4 * s, cx_c + 6 * s, cy_c + 4 * s], fill=colors[k % len(colors)], outline=OUTLINE, width=max(1, int(2 * s)))
    elif fx == "tear_streams":
        for side in (-1, 1):
            tx0 = hx + side * 22 * s
            ty0 = hy + 6 * s
            pts = [(tx0, ty0), (tx0 + side * 26 * s, ty0 + 26 * s), (tx0 + side * 38 * s, ty0 + 78 * s)]
            d.line(pts, fill=(96, 196, 255, 225), width=max(3, int(9 * s)), joint="curve")
    elif fx == "rage_steam":
        for side in (-1, 1):
            ry = hy - 58 * s - ((t * 42 + (15 if side > 0 else 0)) % 36) * s
            rx = hx + side * 38 * s
            d.ellipse([rx - 14 * s, ry - 11 * s, rx + 14 * s, ry + 11 * s], fill=(248, 113, 113, 210), outline=OUTLINE, width=max(1, int(2.5 * s)))
    elif fx == "zzz_sleep":
        for k in range(3):
            prog_z = ((t * 0.7 + k * 0.33) % 1.0)
            zx = hx + (38 + prog_z * 48) * s
            zy = hy - (46 + prog_z * 72) * s
            zw = (10 + k * 3) * s
            al = int(235 * (1.0 - prog_z))
            d.line([(zx - zw, zy - zw), (zx + zw, zy - zw), (zx - zw, zy + zw), (zx + zw, zy + zw)], fill=(186, 230, 253, al), width=max(2, int(3.5 * s)))

    # 8. Universal Body State Overlays (v6)
    if body_state == "frozen_solid":
        d.ellipse([hip_x - 75 * s, hip_y - 210 * s, hip_x + 75 * s, hip_y + 165 * s], fill=(186, 230, 253, 62), outline=(224, 242, 254, 185), width=max(2, int(3 * s)))
    elif body_state == "thermal_split":
        d.pieslice([hip_x - 85 * s, hip_y - 210 * s, hip_x + 85 * s, hip_y + 160 * s], start=90, end=270, fill=(249, 115, 22, 48))
        d.pieslice([hip_x - 85 * s, hip_y - 210 * s, hip_x + 85 * s, hip_y + 160 * s], start=270, end=90, fill=(56, 189, 248, 48))
    elif body_state == "vaporize_dust":
        for k in range(12):
            px = hip_x + math.sin(k * 2.1 + t * 2.5) * 68 * s
            py = hip_y - 160 * s + k * 24 * s - ((t * 55) % 40) * s
            d.ellipse([px - 4 * s, py - 4 * s, px + 4 * s, py + 4 * s], fill=(253, 224, 71, 210))

    # 9. Front Bone Sockets (Head Top, Face Front, Dynamic Hand)
    if rig_att.get("head_top"):
        ht_x, ht_y = _rot_pt(hx, hy - head_r * 0.95, hx, hy, eye_ang)
        _paste_socket(str(rig_att["head_top"]), ht_x, ht_y, 78 * s, ang_deg=math.degrees(eye_ang))
    if rig_att.get("face_front"):
        _paste_socket(str(rig_att["face_front"]), hx, hy + 4 * s, 68 * s, ang_deg=math.degrees(eye_ang))
    if rig_att.get("hand_dynamic"):
        _paste_socket(str(rig_att["hand_dynamic"]), r_hand_p[0], r_hand_p[1] - 10 * s, 68 * s, ang_deg=-15.0)
    elif fx == "dizzy_orbit":
        for k in range(4):
            ang = t * 4.5 + k * (math.pi / 2.0)
            sx_d = hx + math.cos(ang) * 58 * s
            sy_d = hy - 66 * s + math.sin(ang) * 18 * s
            rr = 8 * s
            d.polygon([(sx_d, sy_d - rr), (sx_d + rr, sy_d), (sx_d, sy_d + rr), (sx_d - rr, sy_d)], fill=(250, 204, 21, 240), outline=OUTLINE, width=max(1, int(2 * s)))

    story_fx = char.get("story_fx") if isinstance(char.get("story_fx"), list) else []
    scene_mood = str(char.get("lighting_mood") or "auto").lower()
    scene_theme = str(char.get("world_theme") or "").lower()

    # Behind-Actor Story FX: Looming Clawed Shadow stretching up the wall behind the Stickman
    if "looming_claw_shadow" in story_fx:
        sh_ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        sd = ImageDraw.Draw(sh_ov)
        sway = 18 * math.sin(t * 2.2) * s
        sh_cx = hip_x + 56 * s + sway
        sh_top = max(30 * s, hy - 330 * s - 18 * math.sin(t * 3.1) * s)
        sh_bot = base_y + 172 * s
        sd.polygon([
            (sh_cx - 135 * s, sh_bot),
            (sh_cx - 165 * s, sh_top + 190 * s),
            (sh_cx - 75 * s, sh_top + 55 * s),
            (sh_cx + 75 * s, sh_top + 55 * s),
            (sh_cx + 175 * s, sh_top + 190 * s),
            (sh_cx + 135 * s, sh_bot),
        ], fill=(10, 7, 20, 192))
        sd.ellipse([sh_cx - 72 * s, sh_top - 25 * s, sh_cx + 72 * s, sh_top + 105 * s], fill=(10, 7, 20, 208))
        # Glowing crimson shadow eyes + jagged claws
        sd.ellipse([sh_cx - 32 * s, sh_top + 22 * s, sh_cx - 12 * s, sh_top + 36 * s], fill=(239, 68, 68, 235))
        sd.ellipse([sh_cx + 12 * s, sh_top + 22 * s, sh_cx + 32 * s, sh_top + 36 * s], fill=(239, 68, 68, 235))
        for side in (-1, 1):
            cx_claw = sh_cx + side * (185 * s + 12 * math.sin(t * 4.5) * s)
            cy_claw = sh_top + 165 * s
            for f_i in range(3):
                sd.polygon([
                    (cx_claw, cy_claw + f_i * 22 * s),
                    (cx_claw + side * 62 * s, cy_claw + (f_i * 26 - 18) * s),
                    (cx_claw + side * 24 * s, cy_claw + (f_i * 22 + 12) * s),
                ], fill=(10, 7, 20, 205))
        bg_rgba = Image.alpha_composite(bg_rgba, sh_ov)

    # Auto Actor Relighting (Multiply Color Grade matching scene lighting & theme)
    relight_mult = None
    if scene_theme == "pitch_black_void" or "spotlight_darkness" in story_fx:
        relight_mult = (0.62, 0.68, 0.84)
    elif scene_theme == "haunted_mansion" or scene_mood == "starry_night":
        relight_mult = (0.78, 0.84, 0.97)
    elif scene_mood == "cyber_neon":
        relight_mult = (0.88, 0.80, 1.00)
    elif scene_mood == "golden_sunset":
        relight_mult = (1.00, 0.89, 0.77)
    elif scene_mood == "red_emergency":
        relight_mult = (1.00, 0.76, 0.76)
    elif scene_mood == "storm_overcast":
        relight_mult = (0.84, 0.88, 0.94)

    if relight_mult is not None:
        arr = np.asarray(overlay, dtype=np.float32).copy()
        alpha_mask = arr[:, :, 3] > 0
        arr[alpha_mask, 0] = np.clip(arr[alpha_mask, 0] * relight_mult[0], 0, 255)
        arr[alpha_mask, 1] = np.clip(arr[alpha_mask, 1] * relight_mult[1], 0, 255)
        arr[alpha_mask, 2] = np.clip(arr[alpha_mask, 2] * relight_mult[2], 0, 255)
        overlay = Image.fromarray(arr.astype(np.uint8), mode="RGBA")

    out_img = Image.alpha_composite(bg_rgba, overlay)

    # Front Bone-Anchored Story FX (Frost Breath, Whisper Ripples, Spectral Ankle-Grab Hands)
    if story_fx:
        fx_ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        fd = ImageDraw.Draw(fx_ov)
        if "frost_breath" in story_fx:
            for k in range(4):
                prog_b = (t * 0.95 + k * 0.25) % 1.0
                bx = hx + (26 + prog_b * 92) * s
                by = hy + (14 - prog_b * 34 + math.sin(t * 5 + k) * 6) * s
                br = (12 + prog_b * 28) * s
                al = int(185 * (1.0 - prog_b))
                fd.ellipse([bx - br, by - br * 0.72, bx + br, by + br * 0.72], fill=(224, 242, 254, al))
        if "whisper_waves" in story_fx:
            for side in (-1, 1):
                for r_i in range(3):
                    pulse_r = (58 + r_i * 34 - ((t * 48) % 34)) * s
                    ex_w = hx + side * 42 * s
                    ang_s, ang_e = (135, 225) if side < 0 else (-45, 45)
                    fd.arc([ex_w - pulse_r, hy - pulse_r, ex_w + pulse_r, hy + pulse_r], start=ang_s, end=ang_e, fill=(192, 132, 252, 195), width=max(2, int(4 * s)))
        if "ankle_grab_hands" in story_fx:
            ank_y = base_y + 158 * s
            fd.ellipse([hip_x - 95 * s, ank_y + 2 * s, hip_x + 95 * s, ank_y + 28 * s], fill=(8, 10, 18, 235))
            for side in (-1, 1):
                gx = hip_x + side * 28 * s
                reach = 8 * math.sin(t * 9.0 + side) * s
                fd.rounded_rectangle([gx - 14 * s, ank_y - 46 * s + reach, gx + 14 * s, ank_y + 16 * s], radius=int(8 * s), fill=(165, 243, 252, 215), outline=OUTLINE, width=max(2, int(3.5 * s)))
                for f_k in range(-1, 2):
                    fd.line([(gx + f_k * 7 * s, ank_y - 44 * s + reach), (gx - side * 12 * s + f_k * 5 * s, ank_y - 62 * s + reach)], fill=(165, 243, 252, 230), width=max(2, int(5 * s)))
        out_img = Image.alpha_composite(out_img, fx_ov)

    return out_img
