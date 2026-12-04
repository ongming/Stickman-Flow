"""
foreground_rig.py — v5 Story-Sync 4-Plane Sandwich Compositor Helpers
Provides:
  1. 10 Foreground Occlusion Containers (bathtub, glass_tank, pool_edge, desk_front,
     dining_front, bed_blanket, hospital_sheet, podium_stage, prison_bars, buried_mound)
  2. Dynamic Translucent Water / Liquid Level & Tint (ankle, waist, chest, neck, full_submerged)
  3. 16 Kurzgesagt Magnifier Callout Bubbles + Live Day/Hour/Temp/BPM Badges
"""

import math
import re
from typing import Optional
from PIL import Image, ImageDraw

INK = (20, 23, 36, 255)

FG_CONTAINERS = {
    "auto": "Tự động theo ngữ cảnh",
    "none": "Không có vật che tiền cảnh",
    "bathtub": "Bồn tắm sứ (Ngâm nửa người)",
    "glass_tank": "Bể kính thí nghiệm chứa nước",
    "pool_edge": "Thành hồ bơi & Phao nổi",
    "desk_front": "Ngồi sau bàn làm việc",
    "dining_front": "Ngồi sau bàn ăn",
    "bed_blanket": "Nằm đắp chăn giường ngủ",
    "hospital_sheet": "Giường bệnh & Thanh chắn",
    "podium_stage": "Bục thuyết trình / Micro",
    "prison_bars": "Song sắt phòng giam",
    "buried_mound": "Chôn nửa người (Cát / Tuyết)",
}

WATER_LEVELS = {
    "auto": "Tự động theo kịch bản",
    "none": "Khô ráo (Không ngập nước)",
    "ankle": "Ngập mắt cá chân (15%)",
    "waist": "Ngập ngang bụng (32%)",
    "chest": "Ngập ngang ngực (44%)",
    "neck": "Ngập tới cổ (54%)",
    "full_submerged": "Chìm hoàn toàn dưới nước (100%)",
}

LIQUID_STYLES = {
    "auto": "Tự động theo trạng thái",
    "clean_bath": "Nước tắm xanh ngọc + Bọt xà phòng",
    "murky_bacteria": "Nước đục xanh rêu + Vi khuẩn",
    "freezing_ice": "Nước băng giá + Mảng đá nổi",
    "boiling_steam": "Nước nóng sôi + Hơi đỏ",
    "ocean_deep": "Nước biển xanh thẫm",
    "lava_acid": "Dung nham / Axit dạ quang",
}

VISUAL_CALLOUTS = {
    "auto": "Tự động theo câu thoại",
    "none": "Không hiện kính lúp",
    "skin_wrinkle": "Kính lúp: Da tay nhăn nheo",
    "bacteria_pores": "Kính lúp: Vi khuẩn chui lỗ chân lông",
    "skin_barrier_strip": "Kính lúp: Trôi lớp dầu bảo vệ da",
    "temp_drop_cold": "Kính lúp: Nhiệt kế tụt lạnh giá",
    "temp_high_fever": "Kính lúp: Nhiệt kế sốt cao đỏ",
    "heart_bpm_spike": "Kính lúp: Nhịp tim & Điện tim tăng",
    "brain_overload": "Kính lúp: Não quá tải / Choáng",
    "stomach_empty": "Kính lúp: Dạ dày đói co thắt",
    "lungs_breath": "Kính lúp: Phổi & Bọt khí Oxy",
    "muscle_weaken": "Kính lúp: Cơ bắp suy giảm",
    "blood_vessels": "Kính lúp: Mạch máu & Huyết áp",
    "dna_evolution": "Kính lúp: Chuỗi DNA / Tiến hóa",
    "clock_countdown": "Kính lúp: Đồng hồ đếm thời gian",
    "battery_critical": "Kính lúp: Pin năng lượng yếu 5%",
    "money_growth": "Kính lúp: Tiền bạc & Tài chính",
    "skull_hazard": "Kính lúp: Cảnh báo nguy hiểm",
    "boiling_blood": "Kính lúp: Máu & dịch sôi bọt khí",
    "temp_split_extreme": "Kính lúp: Sốc nhiệt +120°C / -100°C",
    "body_swell_2x": "Kính lúp: Giãn nở cơ thể gấp 2x",
    "oxygen_zero": "Kính lúp: Cạn kiệt Oxy 0% O2",
    "radiation_atoms": "Kính lúp: Bức xạ phá hủy nguyên tử",
    "dehydration_dry": "Kính lúp: Cơ thể mất nước khô kiệt",
    "sugar_spike": "Kính lúp: Đường huyết tăng vọt",
    "sleep_deprived": "Kính lúp: Thiếu ngủ & Mệt mỏi não",
    "dopamine_phone": "Kính lúp: Nghiện Dopamine màn hình",
    "debt_interest": "Kính lúp: Nợ & Lãi kép tăng",
    "inflation_cart": "Kính lúp: Lạm phát & Mất giá tiền",
    "pressure_crush": "Kính lúp: Áp suất đè ép cực đại",
    "bone_fracture": "Kính lúp: Xương giòn / Chấn thương",
    "immune_shield": "Kính lúp: Hệ miễn dịch bảo vệ",
}

_LIQUID_COLORS = {
    "clean_bath":     ((56, 189, 248, 138), (186, 230, 253, 210)),
    "murky_bacteria": ((101, 163, 13, 152), (190, 242, 100, 195)),
    "freezing_ice":   ((125, 211, 252, 148), (240, 249, 255, 225)),
    "boiling_steam":  ((249, 115, 22, 142), (254, 215, 170, 215)),
    "ocean_deep":     ((14, 116, 144, 162), (103, 232, 249, 210)),
    "lava_acid":      ((234, 88, 12, 175), (253, 224, 71, 225)),
}


_KW_REGEX_CACHE: dict[tuple[str, ...], re.Pattern] = {}


def has_kw(text: str, keywords: tuple[str, ...] | list[str]) -> bool:
    """Match whole words/phrases only (prevents 'drain'->'rain', 'office'->'ice', 'bathroom'->'room')."""
    if not text or not keywords:
        return False
    key = tuple(keywords)
    pat = _KW_REGEX_CACHE.get(key)
    if pat is None:
        alts = "|".join(re.escape(k.strip()) for k in key if k.strip())
        pat = re.compile(rf"(?<!\w)(?:{alts})(?!\w)", flags=re.IGNORECASE)
        _KW_REGEX_CACHE[key] = pat
    return bool(pat.search(text))


def resolve_fg_container(scene: dict) -> str:
    explicit = str(scene.get("fg_container") or "auto").strip().lower()
    if explicit in FG_CONTAINERS and explicit != "auto":
        return explicit
    theme = str(scene.get("world_theme") or "").lower()
    topic_txt = str(scene.get("_topic") or "").lower()
    text = f"{scene.get('bg_description', '')} {scene.get('narration', '')}".lower()

    # Only use porcelain bathtub when theme is literally bathroom_bathtub OR topic explicitly asked for a bathtub
    if theme == "bathroom_bathtub":
        return "bathtub"
    if has_kw(topic_txt, ("bathtub", "bồn tắm")) and has_kw(text, ("bathtub", "bath", "bồn tắm")):
        return "bathtub"
    if theme == "work_office" and scene.get("stickman_anim") in ("typing_furious", "drink_coffee", "idle_breathe", "read_shock"):
        return "desk_front"
    if theme == "dining_room":
        return "dining_front"
    if theme == "bedroom_night" and scene.get("stickman_anim") in ("sleep_snore", "exhausted_collapse", "shiver_freeze"):
        return "bed_blanket"
    if theme == "hospital_room" and scene.get("stickman_anim") in ("exhausted_collapse", "faint_flat", "sleep_snore"):
        return "hospital_sheet"
    if scene.get("stickman_anim") == "present_explain" and theme in ("school_classroom", "dramatic_void"):
        return "podium_stage"
    return "none"


def resolve_water_level(scene: dict, fg_container: str) -> str:
    explicit = str(scene.get("water_level") or "auto").strip().lower()
    if explicit in WATER_LEVELS and explicit != "auto":
        level = explicit
    else:
        theme = str(scene.get("world_theme") or "").lower()
        text = f"{scene.get('bg_description', '')} {scene.get('narration', '')}".lower()
        recipe = scene.get("world_recipe") if isinstance(scene.get("world_recipe"), dict) else {}
        is_ship_deck = (recipe.get("shell") == "elevated_deck") or has_kw(text, ("ship", "pirate", "deck", "ghost ship", "sail", "tàu ma", "thuyền trưởng", "mũi tàu"))
        if is_ship_deck and not has_kw(text, ("underwater", "submerged", "sinking", "dưới nước", "đáy biển", "chìm")):
            return "none"
        # Fix-6 Stream B: "lặn" alone is NOT submersion evidence —
        # "mặt trời lặn" (the setting sun) used to flood every sunset
        # shot with a full_submerged wash (F3/F4/F5 S10). It counts
        # only outside a sunset context.
        _is_sunset = has_kw(text, ("mặt trời lặn", "hoàng hôn", "sunset", "setting sun", "chiều tà"))
        _submerged = has_kw(text, ("underwater", "submerged", "bottom of", "lakebed", "seabed",
                                   "dưới nước", "đáy hồ", "đáy biển")) or (
            has_kw(text, ("lặn",)) and not _is_sunset)
        if theme == "underwater_ocean" or _submerged:
            level = "full_submerged"
        elif theme == "swimming_pool":
            level = "chest"
        elif theme == "flooded_room":
            level = "waist"
        elif fg_container in ("bathtub", "pool_edge", "glass_tank"):
            level = "chest"
        elif has_kw(text, ("soak", "soaking", "waist-deep", "chest-deep", "flood", "flooded", "ngâm mình", "ngâm nước", "ngập nước")):
            level = "chest"
        else:
            return "none"
    # Fix-6 Stream B: theme-family gate on EVERY level, explicit ones
    # included. A scene whose family + bg carry no water evidence must
    # never wear another family's water overlay — one scene cannot
    # have the sky of one family and the water wash of another.
    if level != "none" and not _water_level_allowed(scene, fg_container, level):
        if isinstance(scene, dict) and not scene.get("_water_level_gated"):
            scene["_water_level_gated"] = f"water_level:{level}->none:family_gate"
        return "none"
    return level


def _water_level_allowed(scene: dict, fg_container: str, level: str) -> bool:
    """Water overlay licence: water/coastal family, a water container,
    water place evidence, or immersion wording in bg/narration."""
    try:
        from modules.context_gate import location_evidence, theme_family_for_scene
    except Exception:
        return True
    theme = str(scene.get("world_theme") or "").lower()
    fam = theme_family_for_scene(scene, theme)
    if fam in ("water", "coastal"):
        return True
    if theme in ("swimming_pool", "flooded_room", "bathroom_bathtub"):
        return True
    if str(fg_container or "").lower() in ("bathtub", "glass_tank", "pool_edge"):
        return True
    try:
        if location_evidence(scene, fam)["has_water"]:
            return True
    except Exception:
        pass
    text = f"{scene.get('bg_description', '')} {scene.get('narration', '')}".lower()
    return has_kw(text, ("soak", "soaking", "swim", "swimming", "flood", "flooded",
                         "bath", "bơi", "tắm", "ngâm", "ngập", "pool", "hồ bơi"))


def resolve_liquid_style(scene: dict) -> str:
    explicit = str(scene.get("liquid_style") or "auto").strip().lower()
    if explicit in LIQUID_STYLES and explicit != "auto":
        return explicit
    theme = str(scene.get("world_theme") or "").lower()
    text = f"{scene.get('bg_description', '')} {scene.get('narration', '')}".lower()
    if theme == "volcano_lava" or has_kw(text, ("lava", "magma", "acid", "dung nham", "axit")):
        return "lava_acid"
    if has_kw(text, ("bacteria", "bacterial", "infection", "infected", "germs", "murky", "fungi", "vi khuẩn", "nhiễm trùng", "nước bẩn")):
        return "murky_bacteria"
    if has_kw(text, ("hypothermia", "freezing", "frozen", "cold water", "icy", "shiver", "shivering", "hạ thân nhiệt", "nước lạnh", "đóng băng")):
        return "freezing_ice"
    if has_kw(text, ("boiling", "scalding", "hot water", "nước sôi", "bỏng")):
        return "boiling_steam"
    if theme in ("underwater_ocean", "nature_park", "flooded_room"):
        return "ocean_deep"
    return "clean_bath"


def resolve_visual_callout(scene: dict) -> str:
    explicit = str(scene.get("visual_callout") or "auto").strip().lower()
    if explicit in VISUAL_CALLOUTS and explicit != "auto":
        return explicit
    text = f"{scene.get('title', '')} {scene.get('narration', '')}".lower()
    rules = [
        (("boil", "boiling", "saliva", "bubbles", "sôi", "nước bọt sôi"), "boiling_blood"),
        (("scorching sun", "shadow side", "minus one hundred", "120", "-100", "sốc nhiệt hai mặt"), "temp_split_extreme"),
        (("twice its normal size", "stretch", "swell", "swelling", "expand", "phình to", "gấp đôi"), "body_swell_2x"),
        (("oxygen starvation", "no oxygen", "zero oxygen", "0% oxygen", "run out of air", "hết oxy", "thiếu oxy"), "oxygen_zero"),
        (("radiation", "vaporize", "atom", "atoms", "stardust", "phóng xạ", "bức xạ", "nguyên tử"), "radiation_atoms"),
        (("dehydrat", "thirst", "no water", "dry out", "mất nước", "khô kiệt"), "dehydration_dry"),
        (("sugar", "insulin", "glucose", "diabetes", "đường huyết", "tiểu đường"), "sugar_spike"),
        (("sleep deprivation", "insomnia", "no sleep", "awake", "mất ngủ", "thức trắng"), "sleep_deprived"),
        (("dopamine", "social media", "addict", "scrolling", "nghiện điện thoại", "mạng xã hội"), "dopamine_phone"),
        (("debt", "compound interest", "loan", "bankrupt", "nợ nần", "lãi suất"), "debt_interest"),
        (("inflation", "hyperinflation", "worthless", "prices soar", "lạm phát", "mất giá"), "inflation_cart"),
        (("crushing pressure", "water pressure", "deep sea", "áp suất cao", "nghiền nát"), "pressure_crush"),
        (("bone", "fracture", "calcium", "xương", "gãy xương"), "bone_fracture"),
        (("immune", "white blood", "antibodies", "miễn dịch", "kháng thể"), "immune_shield"),
        (("bacteria", "bacterial", "infection", "microscopic", "pores", "germs", "fungi", "vi khuẩn", "nhiễm trùng", "lỗ chân lông"), "bacteria_pores"),
        (("hypothermia", "cold water", "freezing", "body heat", "temperature drops", "hạ thân nhiệt", "thân nhiệt", "lạnh buốt"), "temp_drop_cold"),
        (("fever", "overheat", "heatstroke", "scalding", "sốt cao", "sốc nhiệt"), "temp_high_fever"),
        (("evolution", "evolutionary", "dna", "genetic", "genes", "tiến hóa", "di truyền"), "dna_evolution"),
        (("wrinkle", "wrinkled", "wrinkling", "prunes", "pruney", "nhăn nheo", "nhăn"), "skin_wrinkle"),
        (("natural oils", "skin oils", "sebum", "protective barrier", "outer skin", "lớp dầu", "màng bảo vệ", "biểu bì"), "skin_barrier_strip"),
        (("heart", "heartbeat", "bpm", "pulse", "cardiac", "tim đập", "nhịp tim"), "heart_bpm_spike"),
        (("brain", "hallucination", "hallucinate", "dizzy", "neurons", "bộ não", "ảo giác"), "brain_overload"),
        (("stomach", "hungry", "starving", "starvation", "digestion", "dạ dày", "đói"), "stomach_empty"),
        (("lungs", "lung", "breathing", "oxygen", "hold your breath", "lá phổi", "oxy", "nín thở"), "lungs_breath"),
        (("muscles", "muscle", "atrophy", "weaken", "cơ bắp", "teo cơ"), "muscle_weaken"),
        (("blood", "bloodstream", "blood vessels", "blood pressure", "circulation", "mạch máu", "huyết áp"), "blood_vessels"),
        (("battery", "exhausted", "fatigue", "zero energy", "kiệt sức", "cạn năng lượng"), "battery_critical"),
        (("money", "dollars", "billion", "wealth", "bank", "tiền", "tỷ phú"), "money_growth"),
        (("fatal", "organ failure", "deadly", "death", "die", "tử vong", "nguy hiểm tính mạng", "suy tạng"), "skull_hazard"),
        (("countdown", "hours pass", "days pass", "đếm ngược"), "clock_countdown"),
    ]
    for kws, cid in rules:
        if has_kw(text, kws):
            return cid
    return "none"


def draw_back_container(
    stage: Image.Image,
    scene: dict,
    actor_xy: tuple[float, float],
    s_scale: float,
) -> Image.Image:
    """Plane 2 (Behind Stickman): Draw back rim of bathtub, glass tank, or rolling office chair when sitting."""
    fg = resolve_fg_container(scene)
    anim = str(scene.get("stickman_anim") or "").lower()
    theme = str(scene.get("world_theme") or "").lower()
    is_sitting_chair = anim in ("sit_think", "slump_desk", "typing_furious") and theme in ("work_office", "bedroom_night", "school_classroom", "dining_room", "server_datacenter")
    if fg not in ("bathtub", "glass_tank", "bed_blanket", "hospital_sheet") and not is_sitting_chair:
        return stage

    base = stage.convert("RGBA") if stage.mode != "RGBA" else stage
    W, H = base.size
    s = W / 1080.0
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    cx = actor_xy[0] * W
    ground_y = actor_xy[1] * H + 174 * s * s_scale
    lw = max(3, int(6 * s))

    if is_sitting_chair and fg not in ("bathtub", "glass_tank", "bed_blanket", "hospital_sheet"):
        sc_c = s * s_scale
        seat_y = actor_xy[1] * H + 52 * sc_c
        facing = str(scene.get("facing") or "front").lower()
        back_off = -24 * sc_c if facing == "side_right" else (24 * sc_c if facing == "side_left" else 0.0)
        # Tall Ergonomic Swivel Chair (headrest + curved backrest offset behind back + wide seat + 5-star wheels)
        d.rounded_rectangle([cx + back_off - 32 * sc_c, seat_y - 218 * sc_c, cx + back_off + 32 * sc_c, seat_y - 184 * sc_c], radius=int(10 * sc_c), fill=(30, 41, 59, 255), outline=INK, width=max(2, int(4 * sc_c)))
        d.rounded_rectangle([cx + back_off - 54 * sc_c, seat_y - 182 * sc_c, cx + back_off + 54 * sc_c, seat_y - 10 * sc_c], radius=int(20 * sc_c), fill=(51, 65, 85, 255), outline=INK, width=max(2, int(5 * sc_c)))
        d.rounded_rectangle([cx - 72 * sc_c, seat_y - 18 * sc_c, cx + 72 * sc_c, seat_y + 14 * sc_c], radius=int(10 * sc_c), fill=(30, 41, 59, 255), outline=INK, width=max(2, int(4.5 * sc_c)))
        d.rectangle([cx - 10 * sc_c, seat_y + 14 * sc_c, cx + 10 * sc_c, ground_y - 18 * sc_c], fill=(100, 116, 139, 255), outline=INK, width=max(2, int(4 * sc_c)))
        d.line([(cx, ground_y - 22 * sc_c), (cx - 60 * sc_c, ground_y - 6 * sc_c)], fill=(30, 41, 59, 255), width=max(3, int(9 * sc_c)))
        d.line([(cx, ground_y - 22 * sc_c), (cx + 60 * sc_c, ground_y - 6 * sc_c)], fill=(30, 41, 59, 255), width=max(3, int(9 * sc_c)))
        for wx in (-60, 0, 60):
            d.ellipse([cx + (wx - 9) * sc_c, ground_y - 14 * sc_c, cx + (wx + 9) * sc_c, ground_y + 4 * sc_c], fill=(15, 23, 42, 255), outline=INK, width=max(1, int(3 * sc_c)))

    if fg == "bathtub":
        tw = 520 * s
        th = 240 * s
        # Back wall of porcelain bathtub + chrome faucet
        d.rounded_rectangle([cx - tw / 2, ground_y - th, cx + tw / 2, ground_y], radius=int(48 * s), fill=(215, 228, 240, 255), outline=INK, width=lw)
        d.rounded_rectangle([cx - tw / 2 + 22 * s, ground_y - th + 20 * s, cx + tw / 2 - 22 * s, ground_y - 16 * s], radius=int(34 * s), fill=(176, 198, 222, 255))
        # Chrome faucet on right
        fx = cx + tw / 2 - 42 * s
        d.rectangle([fx - 10 * s, ground_y - th - 58 * s, fx + 10 * s, ground_y - th + 6 * s], fill=(148, 163, 184, 255), outline=INK, width=max(2, lw - 2))
        d.rounded_rectangle([fx - 44 * s, ground_y - th - 64 * s, fx + 12 * s, ground_y - th - 46 * s], radius=int(6 * s), fill=(203, 213, 225, 255), outline=INK, width=max(2, lw - 2))
    elif fg == "glass_tank":
        tw = 440 * s
        th = 520 * s
        d.rectangle([cx - tw / 2, ground_y - th, cx + tw / 2, ground_y], fill=(14, 116, 144, 55), outline=(71, 85, 105, 255), width=lw)

    return Image.alpha_composite(base, ov)


def draw_foreground_occlusion(
    stage: Image.Image,
    scene: dict,
    t: float,
    actor_xy: tuple[float, float],
    s_scale: float,
) -> Image.Image:
    """
    Plane 4 (In FRONT of Stickman's lower body):
    Renders dynamic translucent wavy water + front wall of bathtub/tank/desk/bed/bars.
    """
    fg = resolve_fg_container(scene)
    wl = resolve_water_level(scene, fg)
    liq = resolve_liquid_style(scene)
    story_fx = scene.get("story_fx") if isinstance(scene.get("story_fx"), list) else []
    has_fg_svg = isinstance(scene.get("scene_graph"), dict) and bool(scene["scene_graph"].get("fg_svg"))
    has_spotlight = ("spotlight_darkness" in story_fx) or (scene.get("world_theme") == "pitch_black_void")
    if fg == "none" and wl == "none" and not has_fg_svg and not has_spotlight:
        return stage

    base = stage.convert("RGBA") if stage.mode != "RGBA" else stage
    W, H = base.size
    s = W / 1080.0
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)

    cx = actor_xy[0] * W
    ground_y = actor_xy[1] * H + 174 * s * s_scale
    actor_h = 420.0 * s * s_scale
    lw = max(3, int(6 * s))

    # 1. Translucent Wavy Water / Liquid Layer covering Stickman's submerged lower half
    if wl != "none":
        frac = {"ankle": 0.16, "waist": 0.34, "chest": 0.48, "neck": 0.58, "full_submerged": 1.0}.get(wl, 0.45)
        fill_col, crest_col = _LIQUID_COLORS.get(liq, _LIQUID_COLORS["clean_bath"])
        if wl == "full_submerged":
            d.rectangle([0, 0, W, H], fill=(fill_col[0], fill_col[1], fill_col[2], 95))
        else:
            surf_y = ground_y - actor_h * frac
            x_left = (cx - 245 * s) if fg == "bathtub" else ((cx - 210 * s) if fg == "glass_tank" else 0.0)
            x_right = (cx + 245 * s) if fg == "bathtub" else ((cx + 210 * s) if fg == "glass_tank" else float(W))
            bot_y = (ground_y - 16 * s) if fg in ("bathtub", "glass_tank") else float(H)

            pts = []
            steps = 22
            for k in range(steps + 1):
                px = x_left + (x_right - x_left) * (k / steps)
                wy = surf_y + math.sin(t * 3.8 + k * 0.65) * 7.5 * s
                pts.append((px, wy))
            poly = pts + [(x_right, bot_y), (x_left, bot_y)]
            d.polygon(poly, fill=fill_col)
            d.line(pts, fill=crest_col, width=max(2, int(6 * s)), joint="curve")

            # Floating liquid details (soap foam / ice chunks / bacteria specks)
            if liq == "clean_bath":
                for b in range(7):
                    bx = x_left + (x_right - x_left) * ((b + 0.5) / 7.0)
                    by = surf_y + math.sin(t * 3.2 + b) * 6 * s
                    br = (12 + (b % 3) * 5) * s
                    d.ellipse([bx - br, by - br * 0.65, bx + br, by + br * 0.65], fill=(255, 255, 255, 215), outline=INK, width=max(1, int(2 * s)))
            elif liq == "freezing_ice":
                for b in range(4):
                    ix = x_left + (x_right - x_left) * ((b + 0.5) / 4.0)
                    iy = surf_y + math.sin(t * 2.1 + b) * 4 * s
                    d.polygon([(ix - 26 * s, iy), (ix, iy - 10 * s), (ix + 28 * s, iy + 2 * s), (ix + 6 * s, iy + 12 * s)], fill=(224, 242, 254, 235), outline=INK, width=max(1, int(2 * s)))
            elif liq == "murky_bacteria":
                for b in range(9):
                    gx = x_left + (x_right - x_left) * ((b * 0.13 + 0.08) % 0.9 + 0.05)
                    gy = surf_y + 28 * s + (b % 3) * 32 * s
                    gr = (6 + (b % 3) * 3) * s
                    d.ellipse([gx - gr, gy - gr, gx + gr, gy + gr], fill=(163, 230, 53, 210), outline=INK, width=max(1, int(2 * s)))

    # 2. Front Occlusion Container Walls
    if fg == "bathtub":
        tw = 520 * s
        th = 195 * s
        # White porcelain bathtub front apron + top rolled lip
        d.rounded_rectangle([cx - tw / 2, ground_y - th, cx + tw / 2, ground_y], radius=int(38 * s), fill=(241, 245, 249, 255), outline=INK, width=lw)
        d.rounded_rectangle([cx - tw / 2 - 14 * s, ground_y - th - 14 * s, cx + tw / 2 + 14 * s, ground_y - th + 18 * s], radius=int(14 * s), fill=(255, 255, 255, 255), outline=INK, width=lw)
        # Porcelain shading & claw feet
        d.rounded_rectangle([cx - tw / 2 + 12 * s, ground_y - 46 * s, cx + tw / 2 - 12 * s, ground_y - 8 * s], radius=int(16 * s), fill=(203, 213, 225, 255))
        d.ellipse([cx - tw / 2 + 34 * s, ground_y - 10 * s, cx - tw / 2 + 78 * s, ground_y + 18 * s], fill=(148, 163, 184, 255), outline=INK, width=max(2, lw - 2))
        d.ellipse([cx + tw / 2 - 78 * s, ground_y - 10 * s, cx + tw / 2 - 34 * s, ground_y + 18 * s], fill=(148, 163, 184, 255), outline=INK, width=max(2, lw - 2))

    elif fg == "glass_tank":
        tw = 440 * s
        th = 520 * s
        d.rectangle([cx - tw / 2, ground_y - th, cx + tw / 2, ground_y], outline=(51, 65, 85, 255), width=lw + 2)
        d.polygon([(cx - tw / 2 + 24 * s, ground_y - th + 24 * s), (cx - tw / 2 + 95 * s, ground_y - th + 24 * s), (cx - tw / 2 + 42 * s, ground_y - 30 * s)], fill=(255, 255, 255, 65))
        d.rectangle([cx - tw / 2 - 16 * s, ground_y - 26 * s, cx + tw / 2 + 16 * s, ground_y + 12 * s], fill=(71, 85, 105, 255), outline=INK, width=lw)

    elif fg == "pool_edge":
        # Pool deck foreground edge + lane buoys
        d.rectangle([0, ground_y - 28 * s, W, ground_y + 20 * s], fill=(226, 232, 240, 255), outline=INK, width=lw)

    elif fg in ("desk_front", "dining_front"):
        desk_y = ground_y - 160 * s
        tw = 520 * s
        col = (196, 138, 88, 255) if fg == "desk_front" else (154, 91, 54, 255)
        d.rectangle([cx - tw / 2 + 24 * s, desk_y + 22 * s, cx - tw / 2 + 48 * s, ground_y], fill=(71, 85, 105, 255), outline=INK, width=lw)
        d.rectangle([cx + tw / 2 - 48 * s, desk_y + 22 * s, cx + tw / 2 - 24 * s, ground_y], fill=(71, 85, 105, 255), outline=INK, width=lw)
        d.rounded_rectangle([cx - tw / 2, desk_y, cx + tw / 2, desk_y + 26 * s], radius=int(6 * s), fill=col, outline=INK, width=lw)
        if fg == "desk_front":
            # Back of monitor facing Stickman
            d.rounded_rectangle([cx - 85 * s, desk_y - 102 * s, cx + 85 * s, desk_y - 12 * s], radius=int(8 * s), fill=(30, 41, 59, 255), outline=INK, width=lw)
            d.rectangle([cx - 12 * s, desk_y - 12 * s, cx + 12 * s, desk_y], fill=(100, 116, 139, 255), outline=INK, width=max(2, lw - 2))

    elif fg in ("bed_blanket", "hospital_sheet"):
        b_col = (225, 29, 72, 255) if fg == "bed_blanket" else (56, 189, 248, 255)
        d.rounded_rectangle([cx - 175 * s, ground_y - 145 * s, cx + 175 * s, ground_y], radius=int(24 * s), fill=b_col, outline=INK, width=lw)
        d.rounded_rectangle([cx - 175 * s, ground_y - 145 * s, cx + 175 * s, ground_y - 116 * s], radius=int(12 * s), fill=(248, 250, 252, 255), outline=INK, width=max(2, lw - 1))

    elif fg == "podium_stage":
        d.polygon([(cx - 110 * s, ground_y - 190 * s), (cx + 110 * s, ground_y - 190 * s), (cx + 90 * s, ground_y), (cx - 90 * s, ground_y)], fill=(124, 74, 45, 255), outline=INK, width=lw)
        d.rounded_rectangle([cx - 126 * s, ground_y - 208 * s, cx + 126 * s, ground_y - 184 * s], radius=int(6 * s), fill=(168, 107, 62, 255), outline=INK, width=lw)

    elif fg == "prison_bars":
        for bx in range(int(120 * s), W, int(180 * s)):
            d.rectangle([bx - 10 * s, 0, bx + 10 * s, H], fill=(71, 85, 105, 235), outline=INK, width=max(2, int(4 * s)))

    elif fg == "buried_mound":
        m_col = (245, 158, 11, 255) if "desert" in str(scene.get("world_theme", "")) else (224, 242, 254, 255)
        d.pieslice([cx - 210 * s, ground_y - 170 * s, cx + 210 * s, ground_y + 150 * s], start=180, end=360, fill=m_col, outline=INK, width=lw)

    base = Image.alpha_composite(base, ov)

    # 3. Optional AI 2-Layer Foreground SVG Occlusion (fg_svg)
    if has_fg_svg:
        try:
            from modules.scene_architect import sanitize_svg_fragment
            from modules.svg_vector_engine import render_svg_string_to_pil
            fg_frag = sanitize_svg_fragment(scene["scene_graph"].get("fg_svg") or "")
            if fg_frag:
                fg_doc = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1080 1920" width="1080" height="1920">{fg_frag}</svg>'
                fg_pil = render_svg_string_to_pil(fg_doc, W, H)
                base = Image.alpha_composite(base, fg_pil)
                # Round 6-C: fg_svg is the one post-actor layer drawn
                # from an AI-authored fragment. If its ink covers
                # most of the actor core box, record ``covered``
                # (distinct from cropped/absent) on the existing
                # review channel only — never move or erase it here.
                # Water / spotlight / container layers are exempt:
                # covering the actor is their job.
                try:
                    _reasons = scene.get("review_reasons") if isinstance(scene, dict) else None
                    if isinstance(_reasons, list):
                        _cs = W / 1080.0 * s_scale
                        _ccx, _ccy = cx, actor_xy[1] * H
                        _x0 = max(0, int(_ccx - 160 * _cs))
                        _y0 = max(0, int(_ccy - 260 * _cs))
                        _x1 = min(W, int(_ccx + 170 * _cs))
                        _y1 = min(H, int(_ccy + 215 * _cs))
                        if _x1 > _x0 and _y1 > _y0:
                            _alpha = fg_pil.getchannel("A").crop((_x0, _y0, _x1, _y1))
                            _area = (_x1 - _x0) * (_y1 - _y0)
                            _ink = sum(1 for _a in _alpha.getdata() if _a > 128)
                            if _area and _ink / _area > 0.50 and "fg_covers_actor" not in _reasons:
                                scene["needs_review"] = True
                                _reasons.append("fg_covers_actor")
                except Exception:
                    pass
        except Exception:
            pass

    # 4. Dramatic Darkness / Flashlight Spotlight Mask for pitch-black horror scenes
    if has_spotlight:
        sp_ov = Image.new("RGBA", (W, H), (4, 6, 14, 212))
        spd = ImageDraw.Draw(sp_ov)
        fx_x = cx + math.sin(t * 5.2) * 14 * s
        fx_y = actor_xy[1] * H - 85 * s * s_scale
        r_outer = int(285 * s * max(0.85, s_scale))
        r_inner = int(175 * s * max(0.85, s_scale))
        spd.ellipse([fx_x - r_outer, fx_y - r_outer, fx_x + r_outer, fx_y + r_outer], fill=(10, 16, 32, 105))
        spd.ellipse([fx_x - r_inner, fx_y - r_inner, fx_x + r_inner, fx_y + r_inner], fill=(0, 0, 0, 0))
        base = Image.alpha_composite(base, sp_ov)

    return base


def draw_dust_burst(
    stage: Image.Image,
    actor_xy: tuple[float, float],
    s_scale: float,
    strength: float,
    direction: float = 1.0,
) -> Image.Image:
    """Dust burst at the actor's feet (Round 6-C golden stop beat).

    Pure drawing: a row of soft dust puffs spreading from the feet
    in ``direction`` (the flight direction), sized by actor scale.
    ``strength`` in [0, 1] is the beat envelope; 0 draws nothing.
    Offsets are fixed per puff (no RNG state), so the burst is
    deterministic frame to frame. Called by
    ``cartoon_engine.render_unified_2d_frame`` only, after the
    actor and before the camera crop, on shot_spec impact flights.
    """
    if strength <= 0.0:
        return stage
    base = stage.convert("RGBA") if stage.mode != "RGBA" else stage
    W, H = base.size
    s = W / 1080.0
    cx = actor_xy[0] * W
    ground_y = actor_xy[1] * H + 174 * s * s_scale
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    strength = max(0.0, min(1.0, float(strength)))
    for k in range(7):
        px = cx + direction * (k - 2) * 30.0 * s * s_scale
        py = ground_y - (8.0 + (k % 3) * 12.0) * s * s_scale
        pr = (16.0 + (k % 4) * 7.0) * s * s_scale
        alpha = int(150 * strength * (1.0 - 0.07 * k))
        d.ellipse([px - pr, py - pr * 0.62, px + pr, py + pr * 0.62],
                  fill=(196, 180, 152, alpha))
        d.ellipse([px - pr * 0.45, py - pr * 0.30, px + pr * 0.45, py + pr * 0.30],
                  fill=(226, 214, 186, max(0, alpha - 30)))
    return Image.alpha_composite(base, ov)


def extract_smart_metric_hud(text: str) -> Optional[str]:
    """Extract the most punchy scientific/story metric badge from narration (VI & EN)."""
    t = str(text or "")
    m_day = re.search(r"\b(?:day|ngày)\s*#?\s*(\d+)\b", t, flags=re.IGNORECASE)
    if m_day:
        return f"DAY {int(m_day.group(1)):02d}"
    m_hr = re.search(r"\b(\d+)\s*(?:hours?|hrs?|giờ)\b", t, flags=re.IGNORECASE)
    if m_hr:
        return f"{m_hr.group(1)} HRS"
    m_sec = re.search(r"\b(\d+|fifteen|ten|thirty|five)\s*(?:seconds?|secs?|giây)\b", t, flags=re.IGNORECASE)
    if m_sec:
        wmap = {"fifteen": "15", "ten": "10", "thirty": "30", "five": "5"}
        val = wmap.get(m_sec.group(1).lower(), m_sec.group(1))
        return f"{val} SEC"
    if re.search(r"\b(?:millions?\s+of\s+years|triệu\s+năm)\b", t, flags=re.IGNORECASE):
        return "1M+ YRS"
    if re.search(r"\b(?:minus\s+one\s+hundred|-100\s*°?c)\b", t, flags=re.IGNORECASE):
        return "-100°C"
    m_deg = re.search(r"(-?\d{1,4})\s*°\s*[CF]\b", t, flags=re.IGNORECASE)
    if m_deg:
        return f"{m_deg.group(1)}°C"
    if re.search(r"\b(?:twice\s+its\s+normal\s+size|2x|gấp\s+đôi)\b", t, flags=re.IGNORECASE):
        return "2X SIZE"
    if re.search(r"\b(?:zero\s+atmospheric\s+pressure|0\s*atm)\b", t, flags=re.IGNORECASE):
        return "0 ATM"
    if re.search(r"\b(?:oxygen\s+starvation|0%\s*o2|hết\s+oxy)\b", t, flags=re.IGNORECASE):
        return "0% O2"
    return None


def draw_visual_callout(
    stage: Image.Image,
    scene: dict,
    t: float,
    actor_xy: tuple[float, float],
    s_scale: float,
) -> Image.Image:
    """Plane 5: Kurzgesagt Magnifier Callout Bubble + Smart Metric HUD Pill synced to narration."""
    cid = resolve_visual_callout(scene)
    text = f"{scene.get('title', '')} {scene.get('narration', '')}"
    hud_label = extract_smart_metric_hud(text)

    if cid == "none" and not hud_label:
        return stage

    base = stage.convert("RGBA") if stage.mode != "RGBA" else stage
    W, H = base.size
    s = W / 1080.0
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    lw = max(2, int(5 * s))

    # 1. Compact Smart Metric HUD Pill at top-left
    if hud_label:
        d.rounded_rectangle([64 * s, 118 * s, 268 * s, 184 * s], radius=int(12 * s), fill=(15, 23, 42, 232), outline=(56, 189, 248, 255), width=max(2, int(4 * s)))
        d.text((166 * s, 151 * s), hud_label, fill=(248, 250, 252, 255), anchor="mm")

    explicit_vc = str(scene.get("visual_callout") or "auto").lower()
    action_locks = {"walk_stagger", "walk_sneak", "walk_casual", "run_fast", "dodge_lean", "jump_leap", "backflip_spin", "slump_desk", "lie_flat_floor", "kneel_plead", "faint_flat", "exhausted_collapse", "crawl_ground"}
    # Stream C (until-done): the magnifier bubble illustrates the
    # actor's body/state, so it has no subject on a top-down map shot
    # (it would read as a stray disc over the map) or when the actor
    # is hidden. The HUD pill above is a caption badge, not an
    # object, and is kept in both cases.
    _intent = scene.get("shot_intent") if isinstance(scene.get("shot_intent"), dict) else {}
    _is_top_down = str(_intent.get("framing") or "").lower() == "top_down"
    _actor_hidden = str(scene.get("stickman_anim") or "").lower() in ("none", "") or str(scene.get("actor_mode") or "").lower() == "hidden"
    if cid == "none" or scene.get("shot_type") in ("closeup", "extreme_closeup", "over_the_shoulder", "silhouette_backlit") or scene.get("stickman_anim") in action_locks or _is_top_down or _actor_hidden:
        return Image.alpha_composite(base, ov)

    # 2. Clean Corner Callout Badge (no white diagonal laser line cutting across actor!)
    ax = actor_xy[0] * W
    bx = (W * 0.78) if ax <= W * 0.55 else (W * 0.22)
    by = H * 0.30 + math.sin(t * 2.4) * 8 * s
    br = 96 * s
    if False and explicit_vc == "leader_line":
        ay = actor_xy[1] * H - 120 * s * s_scale
        d.line([(bx, by + br * 0.7), (ax, ay)], fill=(255, 255, 255, 195), width=max(2, int(4 * s)))

    # Magnifier rim & dark backdrop
    d.ellipse([bx - br - 8 * s, by - br - 8 * s, bx + br + 8 * s, by + br + 8 * s], fill=(15, 23, 42, 242), outline=(56, 189, 248, 255), width=lw + 1)
    d.ellipse([bx - br, by - br, bx + br, by + br], fill=(24, 34, 56, 255), outline=INK, width=max(2, int(3 * s)))

    # Crisp Vector Icon inside Magnifier matching exact spoken beat
    if cid == "skin_wrinkle":
        # Wavy wrinkled skin ridges
        for row in (-32, 0, 32):
            pts = [(bx - 62 * s + k * 21 * s, by + row * s + (12 if k % 2 == 0 else -12) * s) for k in range(7)]
            d.line(pts, fill=(253, 186, 116, 255), width=max(3, int(9 * s)), joint="curve")
    elif cid == "bacteria_pores":
        # Skin surface + green spiky bacteria rushing in
        d.rectangle([bx - br * 0.78, by + 22 * s, bx + br * 0.78, by + 65 * s], fill=(251, 191, 146, 255))
        for k, (ox, oy) in enumerate(((-38, -28), (12, -42), (42, -8), (-8, 6))):
            gx, gy = bx + ox * s, by + oy * s + math.sin(t * 6 + k) * 5 * s
            gr = 16 * s
            d.ellipse([gx - gr, gy - gr, gx + gr, gy + gr], fill=(132, 204, 22, 255), outline=INK, width=max(1, int(2.5 * s)))
    elif cid == "skin_barrier_strip":
        d.rectangle([bx - 64 * s, by + 18 * s, bx + 64 * s, by + 54 * s], fill=(251, 191, 146, 255))
        d.line([(bx - 60 * s, by - 10 * s), (bx + 60 * s, by - 28 * s)], fill=(250, 204, 21, 255), width=max(3, int(10 * s)))
        d.line([(bx - 40 * s, by - 45 * s), (bx + 55 * s, by - 45 * s)], fill=(56, 189, 248, 255), width=max(2, int(6 * s)))
    elif cid in ("temp_drop_cold", "temp_high_fever"):
        t_col = (56, 189, 248, 255) if cid == "temp_drop_cold" else (239, 68, 68, 255)
        fill_h = 26 * s if cid == "temp_drop_cold" else 76 * s
        d.rounded_rectangle([bx - 14 * s, by - 64 * s, bx + 14 * s, by + 40 * s], radius=int(12 * s), fill=(241, 245, 249, 255), outline=INK, width=max(2, int(3.5 * s)))
        d.ellipse([bx - 24 * s, by + 26 * s, bx + 24 * s, by + 68 * s], fill=t_col, outline=INK, width=max(2, int(3.5 * s)))
        d.rectangle([bx - 7 * s, by + 32 * s - fill_h, bx + 7 * s, by + 34 * s], fill=t_col)
    elif cid == "heart_bpm_spike":
        d.ellipse([bx - 42 * s, by - 36 * s, bx + 4 * s, by + 10 * s], fill=(239, 68, 68, 255))
        d.ellipse([bx - 4 * s, by - 36 * s, bx + 42 * s, by + 10 * s], fill=(239, 68, 68, 255))
        d.polygon([(bx - 42 * s, by - 6 * s), (bx + 42 * s, by - 6 * s), (bx, by + 48 * s)], fill=(239, 68, 68, 255))
        d.line([(bx - 64 * s, by + 12 * s), (bx - 24 * s, by + 12 * s), (bx - 8 * s, by - 26 * s), (bx + 8 * s, by + 28 * s), (bx + 24 * s, by + 12 * s), (bx + 64 * s, by + 12 * s)], fill=(52, 211, 153, 255), width=max(2, int(5 * s)))
    elif cid == "dna_evolution":
        for k in range(5):
            yy = by - 52 * s + k * 26 * s
            ox = math.sin(t * 4 + k * 0.9) * 34 * s
            d.line([(bx - ox, yy), (bx + ox, yy)], fill=(248, 250, 252, 230), width=max(2, int(4 * s)))
            d.ellipse([bx - ox - 8 * s, yy - 8 * s, bx - ox + 8 * s, yy + 8 * s], fill=(56, 189, 248, 255))
            d.ellipse([bx + ox - 8 * s, yy - 8 * s, bx + ox + 8 * s, yy + 8 * s], fill=(244, 114, 182, 255))
    elif cid == "skull_hazard":
        d.polygon([(bx, by - 58 * s), (bx + 58 * s, by + 44 * s), (bx - 58 * s, by + 44 * s)], fill=(250, 204, 21, 255), outline=INK, width=max(2, int(4 * s)))
        d.rectangle([bx - 6 * s, by - 24 * s, bx + 6 * s, by + 14 * s], fill=INK)
        d.ellipse([bx - 7 * s, by + 22 * s, bx + 7 * s, by + 36 * s], fill=INK)
    elif cid == "battery_critical":
        d.rounded_rectangle([bx - 52 * s, by - 28 * s, bx + 44 * s, by + 28 * s], radius=int(8 * s), fill=(15, 23, 42, 255), outline=(248, 250, 252, 255), width=max(2, int(4 * s)))
        d.rectangle([bx - 42 * s, by - 18 * s, bx - 18 * s, by + 18 * s], fill=(239, 68, 68, 255))
    elif cid == "boiling_blood":
        d.ellipse([bx - 48 * s, by - 48 * s, bx + 48 * s, by + 48 * s], fill=(185, 28, 28, 255), outline=INK, width=max(2, int(4 * s)))
        for k, (ox, oy) in enumerate(((-22, 12), (8, -14), (24, 18), (-6, 26))):
            by_off = ((oy - t * 35) % 52) - 26
            d.ellipse([bx + ox * s - 9 * s, by + by_off * s - 9 * s, bx + ox * s + 9 * s, by + by_off * s + 9 * s], fill=(254, 202, 202, 240))
    elif cid == "temp_split_extreme":
        d.pieslice([bx - 56 * s, by - 56 * s, bx + 56 * s, by + 56 * s], start=90, end=270, fill=(249, 115, 22, 255))
        d.pieslice([bx - 56 * s, by - 56 * s, bx + 56 * s, by + 56 * s], start=270, end=90, fill=(56, 189, 248, 255))
        d.line([(bx, by - 56 * s), (bx, by + 56 * s)], fill=(255, 255, 255, 255), width=max(2, int(4 * s)))
    elif cid == "body_swell_2x":
        pulse = 1.0 + 0.16 * math.sin(t * 5.0)
        r_sw = 42 * s * pulse
        d.ellipse([bx - r_sw, by - r_sw, bx + r_sw, by + r_sw], fill=(251, 146, 60, 235), outline=(254, 240, 138, 255), width=max(2, int(4 * s)))
        d.text((bx, by), "2X", fill=INK, anchor="mm")
    elif cid == "oxygen_zero":
        d.ellipse([bx - 48 * s, by - 48 * s, bx + 48 * s, by + 48 * s], fill=(15, 23, 42, 255), outline=(239, 68, 68, 255), width=max(2, int(5 * s)))
        d.text((bx, by), "0% O2", fill=(239, 68, 68, 255), anchor="mm")
    elif cid == "radiation_atoms":
        d.ellipse([bx - 48 * s, by - 48 * s, bx + 48 * s, by + 48 * s], fill=(250, 204, 21, 255), outline=INK, width=max(2, int(4 * s)))
        d.ellipse([bx - 12 * s, by - 12 * s, bx + 12 * s, by + 12 * s], fill=INK)
    else:
        # Generic clock / brain / lungs / blood / money icon
        d.ellipse([bx - 52 * s, by - 52 * s, bx + 52 * s, by + 52 * s], fill=(248, 250, 252, 255), outline=INK, width=max(2, int(4 * s)))
        ang = t * 3.0
        d.line([(bx, by), (bx + math.cos(ang) * 34 * s, by + math.sin(ang) * 34 * s)], fill=(239, 68, 68, 255), width=max(2, int(5 * s)))
        d.line([(bx, by), (bx, by - 26 * s)], fill=INK, width=max(2, int(6 * s)))

    return Image.alpha_composite(base, ov)
