"""
vector_assets.py — 65-Asset Human-Scale Modular Vector SVG Library + Frame Motion Engine
Pre-rasterizes true-aspect SVG vector props once via resvg-py into cached RGBA sprites,
supports color_variant tinting, automatic directional flip_x, strict Anchor Slots,
and 2.5D parallax evaluation for smooth 30-60fps animated 2D backgrounds.
"""

from collections import OrderedDict
import hashlib
import io
import math
import random
import re
import threading
from typing import Optional

from PIL import Image
import resvg_py

from modules.context_gate import pool_decision

INK = "#141724"

INDOOR_THEMES = frozenset({
    "bedroom_night", "living_room", "kitchen_fridge", "dining_room", "work_office",
    "science_lab", "hospital_room", "school_classroom", "bathroom_mirror",
    "bathroom_bathtub", "flooded_room", "elevator_cabin",
    "underground_bunker", "supermarket_pizza", "gym_fitness", "subway_train",
    "human_body_inside", "inside_brain", "bloodstream", "stomach_interior",
    "lungs_airway", "cellular_micro", "bank_vault", "courtroom_trial",
    "airplane_cabin", "server_datacenter", "haunted_mansion", "pitch_black_void",
})

ANATOMICAL_THEMES = frozenset({
    "human_body_inside", "inside_brain", "bloodstream", "stomach_interior",
    "lungs_airway", "cellular_micro",
})

ANATOMICAL_ALLOWED_ASSETS = frozenset({
    "red_blood_cells", "germ_virus", "lab_bubbles", "sea_bubbles",
    "ecg_wave_pulse", "atom_orbit",
})

OUTDOOR_ONLY_ASSETS = frozenset({
    "car_yellow", "car_teal", "car_sport", "bus_city", "delivery_scooter",
    "cloud_fluffy", "cloud_storm", "rain_sheet", "snowflakes", "aurora_ribbon",
    "blazing_sun", "sun_rays", "meteor_shower", "meteor_fire", "ufo_saucer",
    "rocket_launch", "helicopter_far", "airplane_far", "bird_flock",
    "tornado_funnel", "cherry_blossom", "autumn_leaves", "planet_ringed",
    "asteroid_rock", "satellite_dish", "black_hole",
})

CLUTTER_ICON_ASSETS = frozenset({
    "calendar_flip", "chat_notif_pop", "smartphone_notif", "wifi_signal",
    "pressure_gauge", "bed_floating",
})

ORGAN_ONLY_ASSETS = frozenset({
    "red_blood_cells", "lungs_organ", "stomach_organ", "heart_organ", "brain_glow", "germ_virus",
})


def is_asset_allowed_for_theme(asset_id: str, theme: str, scene: Optional[dict] = None) -> bool:
    """Enforce strict physical & anatomical coherence: never leak cars/calendars/burgers into organs or dark rooms."""
    aid = str(asset_id or "").strip().lower()
    th = str(theme or "city_street").strip().lower()
    if not aid:
        return False
    if th in ANATOMICAL_THEMES:
        # Block all external vehicles, weather, furniture, and iconify emojis inside biological cavities
        if aid.startswith("ico__"):
            return False
        return aid in ANATOMICAL_ALLOWED_ASSETS
    if aid in ORGAN_ONLY_ASSETS and th not in ("science_lab", "hospital_room", "dramatic_void"):
        return False
    if th in INDOOR_THEMES and th != "swimming_pool":
        if aid in OUTDOOR_ONLY_ASSETS:
            return False
    if scene:
        mood = str(scene.get("lighting_mood") or "").lower()
        shot = str(scene.get("shot_type") or "").lower()
        if (mood in ("3am_dark", "backlit_nightmare", "starry_night") or shot == "silhouette_backlit") and aid in CLUTTER_ICON_ASSETS:
            return False
        if shot in ("extreme_closeup", "closeup", "over_the_shoulder") and aid in (
            "water_bottle", "pizza_slice", "steak_meat", "soda_sugar", "vegetable_salad",
            "stardust_cloud", "cloud_fluffy", "battery_low", "bed_floating",
            "car_yellow", "car_teal", "car_sport", "bus_city",
        ):
            return False
        ctx = f"{scene.get('narration', '')} {scene.get('bg_description', '')} {scene.get('title', '')} {scene.get('_topic', '')}".lower()
        if any(k in ctx for k in (
            "prehistoric", "dinosaur", "t-rex", "trex", "pterodactyl", "jurassic", "tiền sử", "khủng long", "bạo chúa",
            "pirate", "ghost ship", "parchment", "treasure", "captain", "medieval", "knight", "sword", "ancient",
            "hải tặc", "tàu ma", "thuyền trưởng", "kho báu", "cổ đại", "chiến binh",
            # Fidelity Round 3: general era/fantasy cues — a modern
            # airplane is anachronistic in a floating-island, fantasy,
            # mythic or ancient world even when no medieval/prehistoric
            # keyword is present (e.g. sky-islands episodes, whose theme
            # sky_clouds otherwise defaults to airplane_far). Deliberately
            # general EN+VI phrases, never a topic name/id. Modern-city
            # and farm/school/hospital scenes carry none of these cues,
            # so the airplane stays allowed there.
            "floating island", "floating islands", "sky island", "sky islands",
            "cloud castle", "sky whale", "airship", "blimp", "zeppelin",
            "khinh khí cầu", "đảo bay", "lâu đài mây", "cá voi trời",
            "dragon", "rồng", "wizard", "phù thủy", "fantasy", "mythical",
            "thần thoại", "stone age", "thời đồ đá", "viking", "samurai",
            "gladiator", "đấu sĩ", "pharaoh", "sorcerer", "pháp sư",
        )):
            if aid in ("airplane_far", "helicopter_far", "drone_hover", "metro_train", "car_yellow", "car_teal", "car_sport", "bus_city", "delivery_scooter", "ambulance_flash"):
                return False
    return True

OUTDOOR_THEMES = frozenset({
    "city_street", "nature_park", "sky_clouds", "desert_heat",
    "cyberpunk_alley", "underwater_ocean", "swimming_pool", "volcano_lava", "arctic_snow",
    "ancient_ruins", "rooftop_skyline", "forest_jungle", "steampunk_city",
})

ROAD_THEMES = frozenset({"city_street", "cyberpunk_alley"})

CAR_COLORS = [
    "#facc15",  # Taxi yellow
    "#2dd4bf",  # Teal
    "#ef4444",  # Crimson red
    "#3b82f6",  # Cobalt blue
    "#f8fafc",  # Pearl white
    "#94a3b8",  # Metallic silver
    "#fb923c",  # Tangerine
    "#334155",  # Slate charcoal
]

ANIMATED_MOTIONS = {
    "drift_ltr": "Trôi ngang Trái -> Phải",
    "drift_rtl": "Trôi ngang Phải -> Trái",
    "drive_ltr": "Chạy trên đường Trái -> Phải",
    "drive_rtl": "Chạy trên đường Phải -> Trái",
    "float_bob": "Lơ lửng nhấp nhô",
    "fall_diag": "Lao chéo từ trên xuống",
    "rain_fall": "Rơi liên tục xuống",
    "spin_loop": "Xoay tròn liên tục",
    "rise_fade": "Bay lên & tan dần",
    "rise_loop": "Phóng / trồi lên liên tục",
    "pulse_glow": "Nhấp nháy / Phập phồng",
    "flicker": "Lóe sáng / Bập bùng",
    "orbit": "Quay theo quỹ đạo",
    "sway": "Lắc lư tại chỗ",
    "floor_carpet": "Rải thảm khắp mặt sàn",
    "item_rain": "Mưa vật thể rơi liên tục",
}

ANCHOR_ZONES = {
    "auto": "Tự động theo vật thể",
    "sky": "Bầu trời / Trần cao",
    "wall": "Tường / Bảng treo",
    "table": "Mặt bàn / Quầy",
    "floor": "Mặt sàn / Đất",
    "road_inner": "Làn đường trong (Xa)",
    "road_outer": "Làn đường ngoài (Gần)",
    "free": "Tự do toàn khung",
}

# Human-Scale Reference on 1080x1920:
# Indoor actor = 360px (1m = 205px); Outdoor actor = 285px (1m = 162px)
VECTOR_ASSET_CATALOG = {
    # 1. Sky & Weather (9)
    "cloud_fluffy":       {"label": "Mây xốp trắng",           "cat": "weather", "motion": "drift_ltr",  "layer": "behind", "y_band": "sky",   "w_px": 360, "h_px": 165, "vw": 320, "vh": 150, "zone": "sky"},
    "cloud_storm":        {"label": "Mây giông sấm sét",       "cat": "weather", "motion": "drift_rtl",  "layer": "behind", "y_band": "sky",   "w_px": 380, "h_px": 210, "vw": 320, "vh": 180, "zone": "sky"},
    "sun_rays":           {"label": "Mặt trời tỏa tia",        "cat": "weather", "motion": "spin_loop",  "layer": "behind", "y_band": "sky",   "w_px": 210, "h_px": 210, "vw": 256, "vh": 256, "zone": "sky"},
    "rain_sheet":         {"label": "Hạt mưa rơi",             "cat": "weather", "motion": "rain_fall",  "layer": "front",  "y_band": "mid",   "w_px": 280, "h_px": 340, "vw": 256, "vh": 300, "zone": "free"},
    "lightning_bolt":     {"label": "Tia sét chớp",            "cat": "weather", "motion": "flicker",    "layer": "behind", "y_band": "sky",   "w_px": 140, "h_px": 280, "vw": 160, "vh": 300, "zone": "sky"},
    "snowflakes":         {"label": "Bông tuyết rơi",          "cat": "weather", "motion": "rain_fall",  "layer": "front",  "y_band": "mid",   "w_px": 220, "h_px": 220, "vw": 256, "vh": 256, "zone": "free"},
    "rainbow_arc":        {"label": "Cầu vồng",                "cat": "weather", "motion": "float_bob",  "layer": "behind", "y_band": "sky",   "w_px": 520, "h_px": 260, "vw": 360, "vh": 180, "zone": "sky"},
    "aurora_ribbon":      {"label": "Cực quang đêm",           "cat": "weather", "motion": "sway",       "layer": "behind", "y_band": "sky",   "w_px": 680, "h_px": 210, "vw": 420, "vh": 140, "zone": "sky"},
    "blizzard_gust":      {"label": "Gió bão tuyết ngang",     "cat": "weather", "motion": "drift_rtl",  "layer": "front",  "y_band": "mid",   "w_px": 460, "h_px": 170, "vw": 360, "vh": 140, "zone": "free"},

    # 2. Space, Sci-Fi & Disaster (11)
    "meteor_fire":        {"label": "Thiên thạch bốc cháy",    "cat": "disaster", "motion": "fall_diag", "layer": "behind", "y_band": "sky",   "w_px": 220, "h_px": 220, "vw": 256, "vh": 256, "zone": "sky"},
    "meteor_shower":      {"label": "Mưa sao băng",            "cat": "disaster", "motion": "fall_diag", "layer": "behind", "y_band": "sky",   "w_px": 320, "h_px": 240, "vw": 300, "vh": 220, "zone": "sky"},
    "ufo_saucer":         {"label": "Đĩa bay UFO",             "cat": "disaster", "motion": "float_bob", "layer": "behind", "y_band": "sky",   "w_px": 250, "h_px": 150, "vw": 280, "vh": 170, "zone": "sky"},
    "rocket_launch":      {"label": "Tên lửa phóng",           "cat": "disaster", "motion": "rise_loop", "layer": "behind", "y_band": "mid",   "w_px": 150, "h_px": 290, "vw": 180, "vh": 320, "zone": "sky"},
    "planet_ringed":      {"label": "Hành tinh có vành đai",   "cat": "disaster", "motion": "float_bob", "layer": "behind", "y_band": "sky",   "w_px": 260, "h_px": 170, "vw": 300, "vh": 200, "zone": "sky"},
    "asteroid_rock":      {"label": "Tiểu hành tinh xoay",     "cat": "disaster", "motion": "spin_loop", "layer": "behind", "y_band": "mid",   "w_px": 135, "h_px": 135, "vw": 256, "vh": 256, "zone": "free"},
    "fire_flame":         {"label": "Ngọn lửa bập bùng",       "cat": "disaster", "motion": "flicker",   "layer": "front",  "y_band": "floor", "w_px": 130, "h_px": 175, "vw": 200, "vh": 256, "zone": "floor"},
    "lava_sparks":        {"label": "Tia lửa dung nham",       "cat": "disaster", "motion": "rise_fade", "layer": "front",  "y_band": "floor", "w_px": 240, "h_px": 220, "vw": 256, "vh": 240, "zone": "floor"},
    "flood_waves":        {"label": "Sóng nước dâng",          "cat": "disaster", "motion": "sway",      "layer": "front",  "y_band": "floor", "w_px": 560, "h_px": 150, "vw": 420, "vh": 120, "zone": "floor"},
    "portal_vortex":      {"label": "Cổng không gian xoáy",    "cat": "disaster", "motion": "spin_loop", "layer": "behind", "y_band": "mid",   "w_px": 340, "h_px": 340, "vw": 256, "vh": 256, "zone": "free"},
    "cracked_earth":      {"label": "Mảnh đất nứt bay",        "cat": "disaster", "motion": "float_bob", "layer": "front",  "y_band": "floor", "w_px": 190, "h_px": 110, "vw": 260, "vh": 150, "zone": "floor"},

    # 3. Home, Food & Daily Life (10)
    "clock_hands":        {"label": "Đồng hồ treo tường",      "cat": "home", "motion": "spin_loop",  "layer": "behind", "y_band": "sky",   "w_px": 92,  "h_px": 92,  "vw": 256, "vh": 256, "zone": "wall"},
    "ceiling_fan":        {"label": "Quạt trần quay",          "cat": "home", "motion": "spin_loop",  "layer": "behind", "y_band": "sky",   "w_px": 230, "h_px": 110, "vw": 300, "vh": 140, "zone": "sky"},
    "coffee_steam":       {"label": "Hơi khói cà phê",         "cat": "home", "motion": "rise_fade",  "layer": "front",  "y_band": "mid",   "w_px": 64,  "h_px": 96,  "vw": 180, "vh": 256, "zone": "table"},
    "coffee_mug":         {"label": "Cốc cà phê nóng",         "cat": "home", "motion": "sway",       "layer": "behind", "y_band": "mid",   "w_px": 56,  "h_px": 64,  "vw": 200, "vh": 220, "zone": "table"},
    "pizza_slice":        {"label": "Miếng Pizza",             "cat": "home", "motion": "float_bob",  "layer": "front",  "y_band": "mid",   "w_px": 72,  "h_px": 60,  "vw": 240, "vh": 200, "zone": "table"},
    "burger_float":       {"label": "Hamburger",               "cat": "home", "motion": "float_bob",  "layer": "front",  "y_band": "mid",   "w_px": 80,  "h_px": 68,  "vw": 240, "vh": 200, "zone": "table"},
    "apple_fresh":        {"label": "Quả táo đỏ",              "cat": "home", "motion": "sway",       "layer": "front",  "y_band": "floor", "w_px": 38,  "h_px": 40,  "vw": 200, "vh": 210, "zone": "table"},
    "calendar_flip":      {"label": "Tờ lịch bay",             "cat": "home", "motion": "fall_diag",  "layer": "front",  "y_band": "mid",   "w_px": 76,  "h_px": 86,  "vw": 220, "vh": 250, "zone": "free"},
    "alarm_beacon":       {"label": "Đèn báo động đỏ",         "cat": "home", "motion": "pulse_glow", "layer": "behind", "y_band": "sky",   "w_px": 88,  "h_px": 88,  "vw": 256, "vh": 256, "zone": "wall"},
    "hourglass_sand":     {"label": "Đồng hồ cát thời gian",   "cat": "home", "motion": "sway",       "layer": "front",  "y_band": "mid",   "w_px": 68,  "h_px": 106, "vw": 180, "vh": 260, "zone": "table"},

    # 4. City & Vehicles — True Human Scale (11)
    "car_yellow":         {"label": "Ô tô Sedan (Vàng)",       "cat": "city", "motion": "drive_ltr",  "layer": "behind", "y_band": "floor", "w_px": 460, "h_px": 185, "vw": 420, "vh": 170, "zone": "road_inner"},
    "car_teal":           {"label": "Ô tô Sedan (Xanh/Đổi màu)","cat": "city", "motion": "drive_rtl", "layer": "behind", "y_band": "floor", "w_px": 460, "h_px": 185, "vw": 420, "vh": 170, "zone": "road_outer"},
    "car_sport":          {"label": "Xe thể thao (Đa màu)",    "cat": "city", "motion": "drive_ltr",  "layer": "behind", "y_band": "floor", "w_px": 470, "h_px": 170, "vw": 440, "vh": 160, "zone": "road_outer"},
    "ambulance_flash":    {"label": "Xe cứu thương",           "cat": "city", "motion": "drive_ltr",  "layer": "behind", "y_band": "floor", "w_px": 510, "h_px": 225, "vw": 440, "vh": 195, "zone": "road_outer"},
    "bus_city":           {"label": "Xe buýt thành phố",       "cat": "city", "motion": "drive_rtl",  "layer": "behind", "y_band": "floor", "w_px": 620, "h_px": 245, "vw": 500, "vh": 200, "zone": "road_inner"},
    "delivery_scooter":   {"label": "Xe máy giao hàng",        "cat": "city", "motion": "drive_ltr",  "layer": "behind", "y_band": "floor", "w_px": 210, "h_px": 145, "vw": 260, "vh": 180, "zone": "road_outer"},
    "metro_train":        {"label": "Tàu điện trên cao",       "cat": "city", "motion": "drift_ltr",  "layer": "behind", "y_band": "sky",   "w_px": 880, "h_px": 190, "vw": 600, "vh": 130, "zone": "sky"},
    "airplane_far":       {"label": "Máy bay trên trời",       "cat": "city", "motion": "drift_ltr",  "layer": "behind", "y_band": "sky",   "w_px": 200, "h_px": 95,  "vw": 280, "vh": 135, "zone": "sky"},
    "helicopter_far":     {"label": "Trực thăng tuần tra",     "cat": "city", "motion": "drift_rtl",  "layer": "behind", "y_band": "sky",   "w_px": 230, "h_px": 115, "vw": 280, "vh": 140, "zone": "sky"},
    "drone_hover":        {"label": "Drone giao hàng / quay",  "cat": "city", "motion": "float_bob",  "layer": "behind", "y_band": "sky",   "w_px": 135, "h_px": 75,  "vw": 240, "vh": 130, "zone": "sky"},
    "bird_flock":         {"label": "Đàn chim bay",            "cat": "city", "motion": "drift_rtl",  "layer": "behind", "y_band": "sky",   "w_px": 210, "h_px": 100, "vw": 280, "vh": 140, "zone": "sky"},

    # 5. Ocean & Nature Motion (6)
    "autumn_leaves":      {"label": "Lá thu bay",              "cat": "ocean_nature", "motion": "rain_fall", "layer": "front",  "y_band": "mid",   "w_px": 190, "h_px": 190, "vw": 256, "vh": 256, "zone": "free"},
    "cherry_blossom":     {"label": "Cánh hoa anh đào rơi",    "cat": "ocean_nature", "motion": "rain_fall", "layer": "front",  "y_band": "mid",   "w_px": 200, "h_px": 200, "vw": 256, "vh": 256, "zone": "free"},
    "campfire_smoke":     {"label": "Khói bay nhẹ",            "cat": "ocean_nature", "motion": "rise_fade", "layer": "behind", "y_band": "mid",   "w_px": 120, "h_px": 180, "vw": 180, "vh": 260, "zone": "floor"},
    "fish_school":        {"label": "Đàn cá bơi dưới biển",    "cat": "ocean_nature", "motion": "drift_ltr", "layer": "behind", "y_band": "mid",   "w_px": 260, "h_px": 130, "vw": 300, "vh": 150, "zone": "free"},
    "sea_bubbles":        {"label": "Bọt khí đại dương",       "cat": "ocean_nature", "motion": "rise_loop", "layer": "front",  "y_band": "mid",   "w_px": 120, "h_px": 240, "vw": 160, "vh": 280, "zone": "free"},
    "submarine_periscope":{"label": "Tàu ngầm mini",           "cat": "ocean_nature", "motion": "drift_rtl", "layer": "behind", "y_band": "mid",   "w_px": 320, "h_px": 155, "vw": 320, "vh": 160, "zone": "free"},
    "rubber_duck":        {"label": "Vịt vàng nổi trên nước",  "cat": "ocean_nature", "motion": "float_bob", "layer": "front",  "y_band": "floor", "w_px": 68,  "h_px": 64,  "vw": 200, "vh": 190, "zone": "floor"},
    "soap_bubbles":       {"label": "Bong bóng xà phòng bay",  "cat": "ocean_nature", "motion": "rise_loop", "layer": "front",  "y_band": "mid",   "w_px": 140, "h_px": 220, "vw": 180, "vh": 260, "zone": "free"},

    # 6. Science, Body, Finance & Cyber/Fitness (18)
    "ecg_wave_pulse":     {"label": "Bảng nhịp tim ECG",       "cat": "science", "motion": "pulse_glow", "layer": "behind", "y_band": "mid",   "w_px": 175, "h_px": 120, "vw": 280, "vh": 190, "zone": "wall"},
    "lab_bubbles":        {"label": "Bọt khí ống nghiệm",      "cat": "science", "motion": "rise_loop",  "layer": "behind", "y_band": "mid",   "w_px": 96,  "h_px": 180, "vw": 160, "vh": 280, "zone": "table"},
    "dna_helix":          {"label": "Chuỗi xoắn DNA",          "cat": "science", "motion": "float_bob",  "layer": "behind", "y_band": "mid",   "w_px": 110, "h_px": 210, "vw": 160, "vh": 280, "zone": "free"},
    "atom_orbit":         {"label": "Nguyên tử quay",          "cat": "science", "motion": "orbit",      "layer": "behind", "y_band": "sky",   "w_px": 130, "h_px": 130, "vw": 256, "vh": 256, "zone": "free"},
    "battery_low":        {"label": "Pin yếu báo đỏ",          "cat": "science", "motion": "pulse_glow", "layer": "front",  "y_band": "sky",   "w_px": 115, "h_px": 68,  "vw": 260, "vh": 155, "zone": "free"},
    "cash_bills":         {"label": "Tiền giấy bay",           "cat": "science", "motion": "rain_fall",  "layer": "front",  "y_band": "mid",   "w_px": 92,  "h_px": 54,  "vw": 240, "vh": 140, "zone": "free"},
    "gold_coins":         {"label": "Đồng xu vàng rơi",        "cat": "science", "motion": "rain_fall",  "layer": "front",  "y_band": "mid",   "w_px": 58,  "h_px": 58,  "vw": 220, "vh": 220, "zone": "free"},
    "lightbulb_idea":     {"label": "Bóng đèn ý tưởng",        "cat": "science", "motion": "pulse_glow", "layer": "front",  "y_band": "sky",   "w_px": 95,  "h_px": 120, "vw": 200, "vh": 250, "zone": "free"},
    "heart_organ":        {"label": "Trái tim đập",            "cat": "science", "motion": "pulse_glow", "layer": "front",  "y_band": "mid",   "w_px": 100, "h_px": 95,  "vw": 240, "vh": 230, "zone": "free"},
    "brain_glow":         {"label": "Bộ não phát sáng",        "cat": "science", "motion": "float_bob",  "layer": "front",  "y_band": "sky",   "w_px": 115, "h_px": 95,  "vw": 260, "vh": 215, "zone": "free"},
    "germ_virus":         {"label": "Vi khuẩn / Virus",        "cat": "science", "motion": "orbit",      "layer": "front",  "y_band": "mid",   "w_px": 88,  "h_px": 88,  "vw": 256, "vh": 256, "zone": "free"},
    "laptop_glow":        {"label": "Laptop màn hình sáng",    "cat": "science", "motion": "sway",       "layer": "behind", "y_band": "mid",   "w_px": 135, "h_px": 96,  "vw": 260, "vh": 185, "zone": "table"},
    "stock_chart_up":     {"label": "Biểu đồ tăng vọt",        "cat": "cyber_fitness", "motion": "pulse_glow", "layer": "behind", "y_band": "sky", "w_px": 185, "h_px": 125, "vw": 280, "vh": 190, "zone": "wall"},
    "stock_chart_down":   {"label": "Biểu đồ lao dốc",         "cat": "cyber_fitness", "motion": "pulse_glow", "layer": "behind", "y_band": "sky", "w_px": 185, "h_px": 125, "vw": 280, "vh": 190, "zone": "wall"},
    "chat_notif_pop":     {"label": "Thông báo tin nhắn",      "cat": "cyber_fitness", "motion": "float_bob",  "layer": "front",  "y_band": "sky", "w_px": 150, "h_px": 82,  "vw": 260, "vh": 145, "zone": "free"},
    "dumbbell_float":     {"label": "Tạ tay phòng Gym",        "cat": "cyber_fitness", "motion": "float_bob",  "layer": "front",  "y_band": "mid", "w_px": 125, "h_px": 58,  "vw": 280, "vh": 130, "zone": "free"},
    "trophy_gold":        {"label": "Cúp vàng chiến thắng",    "cat": "cyber_fitness", "motion": "pulse_glow", "layer": "front",  "y_band": "mid", "w_px": 95,  "h_px": 120, "vw": 200, "vh": 250, "zone": "table"},
    "hologram_panel":     {"label": "Màn hình Hologram Cyber", "cat": "cyber_fitness", "motion": "flicker",    "layer": "behind", "y_band": "mid", "w_px": 210, "h_px": 150, "vw": 280, "vh": 200, "zone": "wall"},

    # 7. Body & Medical (8)
    "lungs_organ":        {"label": "Lá phổi hô hấp",          "cat": "medical", "motion": "pulse_glow", "layer": "front",  "y_band": "mid", "w_px": 125, "h_px": 115, "vw": 260, "vh": 240, "zone": "free"},
    "stomach_organ":      {"label": "Dạ dày tiêu hóa",         "cat": "medical", "motion": "sway",       "layer": "front",  "y_band": "mid", "w_px": 110, "h_px": 110, "vw": 240, "vh": 240, "zone": "free"},
    "red_blood_cells":    {"label": "Dòng hồng cầu",           "cat": "medical", "motion": "drift_ltr",  "layer": "behind", "y_band": "mid", "w_px": 220, "h_px": 120, "vw": 280, "vh": 160, "zone": "free"},
    "thermometer_hot_cold":{"label":"Nhiệt kế nóng/lạnh",      "cat": "medical", "motion": "float_bob",  "layer": "front",  "y_band": "sky", "w_px": 72,  "h_px": 155, "vw": 140, "vh": 280, "zone": "free"},
    "pill_capsule":       {"label": "Viên thuốc con nhộng",    "cat": "medical", "motion": "float_bob",  "layer": "front",  "y_band": "mid", "w_px": 95,  "h_px": 56,  "vw": 240, "vh": 140, "zone": "free"},
    "syringe_med":        {"label": "Ống tiêm y tế",           "cat": "medical", "motion": "sway",       "layer": "front",  "y_band": "mid", "w_px": 145, "h_px": 65,  "vw": 280, "vh": 130, "zone": "free"},
    "sweat_droplets":     {"label": "Giọt mồ hôi mất nước",    "cat": "medical", "motion": "rain_fall",  "layer": "front",  "y_band": "sky", "w_px": 130, "h_px": 160, "vw": 200, "vh": 240, "zone": "free"},
    "skull_danger":       {"label": "Đầu lâu cảnh báo",        "cat": "medical", "motion": "pulse_glow", "layer": "front",  "y_band": "sky", "w_px": 105, "h_px": 110, "vw": 240, "vh": 250, "zone": "free"},

    # 8. Food & Survival (6)
    "water_bottle":       {"label": "Chai nước khoáng",        "cat": "food_survival", "motion": "float_bob", "layer": "front",  "y_band": "mid",   "w_px": 64,  "h_px": 130, "vw": 140, "vh": 280, "zone": "table"},
    "steak_meat":         {"label": "Miếng thịt bít tết",      "cat": "food_survival", "motion": "float_bob", "layer": "front",  "y_band": "mid",   "w_px": 115, "h_px": 82,  "vw": 260, "vh": 185, "zone": "table"},
    "soda_sugar":         {"label": "Lon nước ngọt có ga",     "cat": "food_survival", "motion": "sway",      "layer": "front",  "y_band": "mid",   "w_px": 64,  "h_px": 106, "vw": 160, "vh": 260, "zone": "table"},
    "vegetable_salad":    {"label": "Đĩa rau xanh lành mạnh",  "cat": "food_survival", "motion": "float_bob", "layer": "front",  "y_band": "mid",   "w_px": 120, "h_px": 82,  "vw": 260, "vh": 180, "zone": "table"},
    "campfire_pit":       {"label": "Đống lửa trại sinh tồn",  "cat": "food_survival", "motion": "flicker",   "layer": "behind", "y_band": "floor", "w_px": 150, "h_px": 160, "vw": 240, "vh": 256, "zone": "floor"},
    "first_aid_box":      {"label": "Hộp sơ cứu y tế",         "cat": "food_survival", "motion": "float_bob", "layer": "front",  "y_band": "floor", "w_px": 115, "h_px": 95,  "vw": 240, "vh": 200, "zone": "floor"},

    # 9. Nature & Hazards (6)
    "shark_fin":          {"label": "Vây cá mập săn mồi",      "cat": "nature_hazard", "motion": "drift_ltr",  "layer": "front",  "y_band": "floor", "w_px": 175, "h_px": 110, "vw": 260, "vh": 165, "zone": "floor"},
    "jellyfish_glow":     {"label": "Sứa biển phát sáng",      "cat": "nature_hazard", "motion": "float_bob",  "layer": "behind", "y_band": "mid",   "w_px": 110, "h_px": 165, "vw": 180, "vh": 260, "zone": "free"},
    "snake_venom":        {"label": "Rắn độc rừng rậm",        "cat": "nature_hazard", "motion": "sway",       "layer": "front",  "y_band": "floor", "w_px": 150, "h_px": 120, "vw": 260, "vh": 210, "zone": "floor"},
    "mosquito_bug":       {"label": "Muỗi truyền bệnh",        "cat": "nature_hazard", "motion": "orbit",      "layer": "front",  "y_band": "mid",   "w_px": 95,  "h_px": 85,  "vw": 240, "vh": 215, "zone": "free"},
    "tornado_funnel":     {"label": "Cơn lốc xoáy dữ dội",     "cat": "nature_hazard", "motion": "sway",       "layer": "behind", "y_band": "mid",   "w_px": 240, "h_px": 340, "vw": 220, "vh": 320, "zone": "floor"},
    "radiation_sign":     {"label": "Biển báo phóng xạ",       "cat": "nature_hazard", "motion": "pulse_glow", "layer": "front",  "y_band": "sky",   "w_px": 110, "h_px": 110, "vw": 256, "vh": 256, "zone": "free"},

    # 10. Finance & Society (6)
    "credit_card":        {"label": "Thẻ tín dụng / Nợ",       "cat": "finance_society", "motion": "float_bob",  "layer": "front", "y_band": "mid",   "w_px": 140, "h_px": 92,  "vw": 260, "vh": 170, "zone": "free"},
    "piggy_bank":         {"label": "Heo đất tiết kiệm",       "cat": "finance_society", "motion": "sway",       "layer": "front", "y_band": "floor", "w_px": 125, "h_px": 100, "vw": 260, "vh": 210, "zone": "table"},
    "gold_bars":          {"label": "Thỏi vàng ròng",          "cat": "finance_society", "motion": "pulse_glow", "layer": "front", "y_band": "floor", "w_px": 140, "h_px": 90,  "vw": 260, "vh": 170, "zone": "table"},
    "judge_gavel":        {"label": "Búa thẩm phán tòa án",    "cat": "finance_society", "motion": "sway",       "layer": "front", "y_band": "mid",   "w_px": 135, "h_px": 105, "vw": 260, "vh": 200, "zone": "free"},
    "handcuffs_metal":    {"label": "Còng số 8 pháp luật",     "cat": "finance_society", "motion": "float_bob",  "layer": "front", "y_band": "mid",   "w_px": 135, "h_px": 80,  "vw": 260, "vh": 155, "zone": "free"},
    "crown_power":        {"label": "Vương miện quyền lực",    "cat": "finance_society", "motion": "float_bob",  "layer": "front", "y_band": "sky",   "w_px": 115, "h_px": 85,  "vw": 240, "vh": 180, "zone": "free"},

    # 11. Tech & Modern Life (6)
    "smartphone_notif":   {"label": "Điện thoại sáng màn hình","cat": "tech_life", "motion": "float_bob",  "layer": "front",  "y_band": "mid", "w_px": 88,  "h_px": 148, "vw": 170, "vh": 280, "zone": "free"},
    "wifi_signal":        {"label": "Sóng Wi-Fi / Kết nối",    "cat": "tech_life", "motion": "pulse_glow", "layer": "behind", "y_band": "sky", "w_px": 120, "h_px": 100, "vw": 260, "vh": 220, "zone": "free"},
    "ai_processor":       {"label": "Chip xử lý AI",           "cat": "tech_life", "motion": "pulse_glow", "layer": "behind", "y_band": "mid", "w_px": 125, "h_px": 125, "vw": 256, "vh": 256, "zone": "free"},
    "cctv_cam":           {"label": "Camera giám sát CCTV",    "cat": "tech_life", "motion": "sway",       "layer": "behind", "y_band": "sky", "w_px": 120, "h_px": 85,  "vw": 260, "vh": 185, "zone": "wall"},
    "padlock_security":   {"label": "Ổ khóa bảo mật dữ liệu",  "cat": "tech_life", "motion": "float_bob",  "layer": "front",  "y_band": "mid", "w_px": 95,  "h_px": 120, "vw": 200, "vh": 250, "zone": "free"},
    "broken_clock":       {"label": "Đồng hồ nứt vỡ thời gian","cat": "tech_life", "motion": "sway",       "layer": "front",  "y_band": "sky", "w_px": 115, "h_px": 115, "vw": 256, "vh": 256, "zone": "free"},

    # 12. Physics, Space & Hook Transitions (8)
    "blazing_sun":        {"label": "Mặt trời rực lửa",        "cat": "physics_hook", "motion": "pulse_glow", "layer": "behind", "y_band": "sky",   "w_px": 240, "h_px": 240, "vw": 256, "vh": 256, "zone": "sky"},
    "black_hole":         {"label": "Hố đen vũ trụ xoáy",      "cat": "physics_hook", "motion": "spin_loop",  "layer": "behind", "y_band": "sky",   "w_px": 360, "h_px": 360, "vw": 256, "vh": 256, "zone": "sky"},
    "satellite_dish":     {"label": "Vệ tinh quỹ đạo",         "cat": "physics_hook", "motion": "drift_ltr",  "layer": "behind", "y_band": "sky",   "w_px": 165, "h_px": 110, "vw": 280, "vh": 190, "zone": "sky"},
    "stardust_cloud":     {"label": "Đám mây bụi sao tan biến","cat": "physics_hook", "motion": "rise_fade",  "layer": "front",  "y_band": "mid",   "w_px": 240, "h_px": 200, "vw": 280, "vh": 240, "zone": "free"},
    "pressure_gauge":     {"label": "Đồng hồ áp suất",         "cat": "physics_hook", "motion": "pulse_glow", "layer": "front",  "y_band": "sky",   "w_px": 115, "h_px": 115, "vw": 256, "vh": 256, "zone": "free"},
    "bed_floating":       {"label": "Chiếc giường bay lơ lửng","cat": "physics_hook", "motion": "float_bob",  "layer": "behind", "y_band": "floor", "w_px": 420, "h_px": 240, "vw": 300, "vh": 180, "zone": "floor"},
    "magnifying_scan":    {"label": "Vòng quét phân tích",     "cat": "physics_hook", "motion": "orbit",      "layer": "front",  "y_band": "mid",   "w_px": 130, "h_px": 130, "vw": 256, "vh": 256, "zone": "free"},
    "question_marks":     {"label": "Dấu chấm hỏi bật nảy",    "cat": "physics_hook", "motion": "float_bob",  "layer": "front",  "y_band": "sky",   "w_px": 120, "h_px": 120, "vw": 240, "vh": 240, "zone": "free"},

    # 13. Psychology, Mystery & Horror (5)
    "cracked_mirror":     {"label": "Gương nứt vỡ tâm lý",     "cat": "psych_mystery", "motion": "sway",       "layer": "behind", "y_band": "mid",   "w_px": 125, "h_px": 160, "vw": 220, "vh": 280, "zone": "wall"},
    "candle_flicker":     {"label": "Ngọn nến lập lòe",        "cat": "psych_mystery", "motion": "flicker",    "layer": "front",  "y_band": "mid",   "w_px": 72,  "h_px": 125, "vw": 160, "vh": 260, "zone": "table"},
    "ghost_wisp":         {"label": "Bóng ma mờ ảo",           "cat": "psych_mystery", "motion": "float_bob",  "layer": "behind", "y_band": "mid",   "w_px": 120, "h_px": 145, "vw": 220, "vh": 260, "zone": "free"},
    "chess_knight":       {"label": "Quân cờ đấu trí",         "cat": "psych_mystery", "motion": "float_bob",  "layer": "front",  "y_band": "mid",   "w_px": 92,  "h_px": 130, "vw": 180, "vh": 256, "zone": "table"},
    "mask_drama":         {"label": "Mặt nạ hai mặt",          "cat": "psych_mystery", "motion": "sway",       "layer": "front",  "y_band": "sky",   "w_px": 120, "h_px": 95,  "vw": 256, "vh": 200, "zone": "free"},

    # 14. History, Myth & Adventure (5)
    "ancient_scroll":     {"label": "Cuộn giấy cổ sử",         "cat": "history_action", "motion": "float_bob", "layer": "front",  "y_band": "mid",   "w_px": 135, "h_px": 100, "vw": 260, "vh": 200, "zone": "free"},
    "sword_crossed":      {"label": "Thanh kiếm chiến đấu",    "cat": "history_action", "motion": "sway",      "layer": "front",  "y_band": "mid",   "w_px": 135, "h_px": 135, "vw": 256, "vh": 256, "zone": "free"},
    "treasure_chest":     {"label": "Rương kho báu vàng",      "cat": "history_action", "motion": "float_bob", "layer": "behind", "y_band": "floor", "w_px": 150, "h_px": 120, "vw": 260, "vh": 210, "zone": "floor"},
    "shield_emblem":      {"label": "Khiên bảo vệ",            "cat": "history_action", "motion": "pulse_glow","layer": "front",  "y_band": "mid",   "w_px": 110, "h_px": 130, "vw": 220, "vh": 260, "zone": "free"},
    "compass_gold":       {"label": "La bàn sinh tồn",         "cat": "history_action", "motion": "spin_loop", "layer": "front",  "y_band": "sky",   "w_px": 110, "h_px": 110, "vw": 256, "vh": 256, "zone": "free"},

    # 15. Office, Education, Law & Media (6)
    "briefcase_work":     {"label": "Cặp táp công sở",         "cat": "office_edu", "motion": "sway",       "layer": "front",  "y_band": "floor", "w_px": 125, "h_px": 100, "vw": 256, "vh": 210, "zone": "floor"},
    "contract_stamp":     {"label": "Hợp đồng & Dấu mộc",      "cat": "office_edu", "motion": "float_bob",  "layer": "front",  "y_band": "mid",   "w_px": 120, "h_px": 140, "vw": 220, "vh": 256, "zone": "free"},
    "graduation_cap":     {"label": "Mũ tốt nghiệp",           "cat": "office_edu", "motion": "float_bob",  "layer": "front",  "y_band": "sky",   "w_px": 135, "h_px": 95,  "vw": 260, "vh": 185, "zone": "free"},
    "book_stack":         {"label": "Chồng sách kiến thức",    "cat": "office_edu", "motion": "sway",       "layer": "behind", "y_band": "floor", "w_px": 130, "h_px": 110, "vw": 260, "vh": 220, "zone": "table"},
    "megaphone_news":     {"label": "Loa phát thanh tin nóng", "cat": "office_edu", "motion": "pulse_glow", "layer": "front",  "y_band": "sky",   "w_px": 130, "h_px": 105, "vw": 260, "vh": 210, "zone": "free"},
    "clapperboard_film":  {"label": "Bảng quay phim",          "cat": "office_edu", "motion": "sway",       "layer": "front",  "y_band": "mid",   "w_px": 130, "h_px": 115, "vw": 260, "vh": 230, "zone": "free"},

    # 16. Industry, Engineering, Logistics & Energy (5)
    "stethoscope_med":    {"label": "Ống nghe bác sĩ",         "cat": "industry_pro", "motion": "sway",       "layer": "front",  "y_band": "mid",   "w_px": 115, "h_px": 135, "vw": 220, "vh": 260, "zone": "free"},
    "wrench_tool":        {"label": "Cờ lê sửa chữa",          "cat": "industry_pro", "motion": "sway",       "layer": "front",  "y_band": "mid",   "w_px": 130, "h_px": 95,  "vw": 260, "vh": 190, "zone": "free"},
    "shipping_box":       {"label": "Kiện hàng Logistics",     "cat": "industry_pro", "motion": "float_bob",  "layer": "behind", "y_band": "floor", "w_px": 130, "h_px": 120, "vw": 256, "vh": 235, "zone": "floor"},
    "solar_panel":        {"label": "Tấm pin năng lượng",      "cat": "industry_pro", "motion": "pulse_glow", "layer": "behind", "y_band": "floor", "w_px": 165, "h_px": 115, "vw": 280, "vh": 195, "zone": "floor"},
    "magnet_pull":        {"label": "Nam châm thu hút",        "cat": "industry_pro", "motion": "pulse_glow", "layer": "front",  "y_band": "mid",   "w_px": 110, "h_px": 125, "vw": 220, "vh": 250, "zone": "free"},

    # 17. Comedy & Social Reactions (3)
    "comic_bomb":         {"label": "Quả bom hài hước",        "cat": "comedy_social", "motion": "flicker",    "layer": "front",  "y_band": "floor", "w_px": 115, "h_px": 125, "vw": 220, "vh": 240, "zone": "floor"},
    "broken_heart":       {"label": "Trái tim tan vỡ",         "cat": "comedy_social", "motion": "float_bob",  "layer": "front",  "y_band": "sky",   "w_px": 115, "h_px": 105, "vw": 240, "vh": 220, "zone": "free"},
    "thumbs_up":          {"label": "Biểu tượng Like",         "cat": "comedy_social", "motion": "float_bob",  "layer": "front",  "y_band": "sky",   "w_px": 105, "h_px": 115, "vw": 220, "vh": 240, "zone": "free"},

    # 18. Prehistoric & Dinosaurs (7)
    "trex_dinosaur":      {"label": "Khủng long T-Rex",        "cat": "prehistoric", "motion": "stalk_march","layer": "behind", "y_band": "floor", "w_px": 720, "h_px": 580, "vw": 320, "vh": 260, "zone": "floor"},
    "sauropod_dino":      {"label": "Khủng long cổ dài",       "cat": "prehistoric", "motion": "stalk_march","layer": "behind", "y_band": "floor", "w_px": 740, "h_px": 600, "vw": 320, "vh": 260, "zone": "floor"},
    "pterodactyl_fly":    {"label": "Thằn lằn bay Pterodactyl","cat": "prehistoric", "motion": "swoop_dive", "layer": "behind", "y_band": "sky",   "w_px": 320, "h_px": 180, "vw": 280, "vh": 160, "zone": "sky"},
    "raptor_stalk":       {"label": "Khủng long săn mồi Raptor","cat": "prehistoric", "motion": "stalk_march","layer": "behind", "y_band": "floor", "w_px": 360, "h_px": 260, "vw": 280, "vh": 200, "zone": "floor"},
    "dino_foot_stomp":    {"label": "Bàn chân khủng long giẫm","cat": "prehistoric", "motion": "float_bob",  "layer": "front",  "y_band": "floor", "w_px": 220, "h_px": 230, "vw": 240, "vh": 256, "zone": "floor"},
    "dino_jaws_open":     {"label": "Hàm răng T-Rex gầm thét", "cat": "prehistoric", "motion": "pulse_glow", "layer": "behind", "y_band": "mid",   "w_px": 240, "h_px": 200, "vw": 260, "vh": 220, "zone": "free"},
    "prehistoric_fern":   {"label": "Dương xỉ cổ đại",         "cat": "prehistoric", "motion": "sway",       "layer": "behind", "y_band": "floor", "w_px": 150, "h_px": 180, "vw": 200, "vh": 240, "zone": "floor"},
    "ghost_ship_sea":     {"label": "Tàu ma / Tàu hải tặc trên biển", "cat": "ocean_nature", "motion": "float_bob", "layer": "behind", "y_band": "floor", "w_px": 540, "h_px": 450, "vw": 320, "vh": 270, "zone": "floor"},
}


def get_vector_assets_meta() -> dict:
    return {
        k: {
            "label": v["label"],
            "category": v["cat"],
            "default_motion": v["motion"],
            "default_layer": v["layer"],
            "w_px": v["w_px"],
            "h_px": v["h_px"],
            "vw": v["vw"],
            "vh": v["vh"],
            "zone": v["zone"],
            "preview_url": f"/api/vector-assets/{k}.png",
        }
        for k, v in VECTOR_ASSET_CATALOG.items()
    }


def _svg_wrap(inner: str, vw: int = 256, vh: int = 256, flip_x: bool = False) -> str:
    xf = f'<g transform="translate({vw},0) scale(-1,1)">{inner}</g>' if flip_x else inner
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {vw} {vh}" width="{vw}" height="{vh}">'
        '<defs>'
        '<radialGradient id="gGlow" cx="50%" cy="50%" r="50%">'
        '<stop offset="0%" stop-color="#ffffff" stop-opacity="0.72"/>'
        '<stop offset="100%" stop-color="#ffffff" stop-opacity="0"/>'
        '</radialGradient>'
        '<linearGradient id="gFlame" x1="0" y1="0" x2="0" y2="1">'
        '<stop offset="0%" stop-color="#ffec5c"/>'
        '<stop offset="55%" stop-color="#ff6b2b"/>'
        '<stop offset="100%" stop-color="#d62828"/>'
        '</linearGradient>'
        '<linearGradient id="gCarGlass" x1="0" y1="0" x2="1" y2="1">'
        '<stop offset="0%" stop-color="#e0f7ff"/>'
        '<stop offset="100%" stop-color="#7cd4f8"/>'
        '</linearGradient>'
        '</defs>'
        f'{xf}'
        '</svg>'
    )


def _car_sedan_svg(body_col: str) -> str:
    return f'''
      <ellipse cx="210" cy="156" rx="186" ry="12" fill="#05070e" fill-opacity="0.28"/>
      <path d="M98,74 C116,32 162,24 226,24 L276,24 C312,24 342,48 358,74 Z" fill="url(#gCarGlass)" stroke="{INK}" stroke-width="5.5" stroke-linejoin="round"/>
      <line x1="214" y1="24" x2="214" y2="74" stroke="{INK}" stroke-width="5"/>
      <path d="M22,126 L24,88 C26,74 42,70 68,70 L356,70 C384,70 400,82 402,102 L404,126 C404,136 394,142 380,142 L44,142 C30,142 22,136 22,126 Z" fill="{body_col}" stroke="{INK}" stroke-width="5.5" stroke-linejoin="round"/>
      <path d="M36,112 L390,112" stroke="#000000" stroke-opacity="0.16" stroke-width="6"/>
      <rect x="374" y="82" width="24" height="16" rx="6" fill="#fef08a" stroke="{INK}" stroke-width="3.5"/>
      <rect x="24" y="84" width="16" height="18" rx="4" fill="#ef4444" stroke="{INK}" stroke-width="3.5"/>
      <rect x="196" y="84" width="26" height="8" rx="4" fill="#1e293b"/>
      <rect x="278" y="84" width="24" height="8" rx="4" fill="#1e293b"/>
      <circle cx="106" cy="136" r="30" fill="#1e2433" stroke="{INK}" stroke-width="5"/>
      <circle cx="106" cy="136" r="14" fill="#e2e8f0" stroke="{INK}" stroke-width="3.5"/>
      <circle cx="318" cy="136" r="30" fill="#1e2433" stroke="{INK}" stroke-width="5"/>
      <circle cx="318" cy="136" r="14" fill="#e2e8f0" stroke="{INK}" stroke-width="3.5"/>
      <rect x="284" y="60" width="22" height="14" rx="5" fill="{body_col}" stroke="{INK}" stroke-width="3.5"/>
      <path d="M104,70 L162,28 L220,28 L214,70 Z" fill="#ffffff" fill-opacity="0.22"/>
    '''


def build_asset_svg(asset_id: str, color_variant: Optional[str] = None, flip_x: bool = False) -> str:
    """Return true-aspect cartoon vector SVG XML for any catalog asset."""
    aid = str(asset_id or "cloud_fluffy").strip()
    meta = VECTOR_ASSET_CATALOG.get(aid, VECTOR_ASSET_CATALOG["cloud_fluffy"])
    vw, vh = meta["vw"], meta["vh"]
    c = (color_variant or "").strip()

    shapes = {
        "cloud_fluffy": f'''
          <path d="M52,126 C22,126 14,94 40,78 C44,44 86,28 126,46 C148,14 216,20 230,58 C272,56 296,94 268,122 C260,126 248,126 236,126 Z"
                fill="#d4e6fa" stroke="{INK}" stroke-width="5.5" stroke-linejoin="round"/>
          <path d="M58,116 C34,116 28,90 52,76 C56,48 94,34 128,50 C148,22 208,28 220,62 C258,60 274,92 252,114 Z" fill="#ffffff"/>
        ''',
        "cloud_storm": f'''
          <path d="M52,118 C22,118 14,88 40,74 C44,40 86,26 126,44 C148,14 216,18 230,54 C272,52 296,88 268,114 Z"
                fill="#4b556e" stroke="{INK}" stroke-width="5.5" stroke-linejoin="round"/>
          <path d="M62,106 C42,106 34,84 54,74 C58,50 92,40 124,52 C144,28 198,34 212,60 C244,60 258,84 242,102 Z" fill="#6b7896"/>
          <polygon points="164,114 136,148 160,148 140,176 190,136 164,136" fill="#fde047" stroke="{INK}" stroke-width="4" stroke-linejoin="round"/>
        ''',
        "sun_rays": f'''
          <circle cx="128" cy="128" r="96" fill="url(#gGlow)"/>
          {"".join(f'<polygon points="128,16 140,48 116,48" transform="rotate({i*30} 128 128)" fill="#ffd84d" stroke="{INK}" stroke-width="4"/>' for i in range(12))}
          <circle cx="128" cy="128" r="56" fill="#ffcf33" stroke="{INK}" stroke-width="6"/>
          <circle cx="114" cy="114" r="18" fill="#fff6a8"/>
        ''',
        "rain_sheet": "".join(
            f'<line x1="{30 + (i % 5) * 48}" y1="{16 + (i // 5) * 86}" x2="{14 + (i % 5) * 48}" y2="{62 + (i // 5) * 86}" stroke="#7dd3fc" stroke-width="6" stroke-linecap="round"/>'
            for i in range(15)
        ),
        "lightning_bolt": f'<polygon points="94,10 38,146 78,146 46,290 132,124 88,124" fill="#fde047" stroke="{INK}" stroke-width="5.5" stroke-linejoin="round"/>',
        "snowflakes": "".join(
            f'<g transform="translate({46 + (i % 3) * 80},{44 + (i // 3) * 84})">'
            f'<line x1="-18" y1="0" x2="18" y2="0" stroke="#e0f2fe" stroke-width="5" stroke-linecap="round"/>'
            f'<line x1="0" y1="-18" x2="0" y2="18" stroke="#e0f2fe" stroke-width="5" stroke-linecap="round"/>'
            f'<line x1="-13" y1="-13" x2="13" y2="13" stroke="#bae6fd" stroke-width="4" stroke-linecap="round"/>'
            f'<line x1="13" y1="-13" x2="-13" y2="13" stroke="#bae6fd" stroke-width="4" stroke-linecap="round"/>'
            f'</g>'
            for i in range(9)
        ),
        "rainbow_arc": f'''
          <path d="M24,166 A156,142 0 0,1 336,166" fill="none" stroke="#ef4444" stroke-width="18" stroke-linecap="round"/>
          <path d="M42,166 A138,124 0 0,1 318,166" fill="none" stroke="#f59e0b" stroke-width="18" stroke-linecap="round"/>
          <path d="M60,166 A120,106 0 0,1 300,166" fill="none" stroke="#eab308" stroke-width="18" stroke-linecap="round"/>
          <path d="M78,166 A102,88 0 0,1 282,166" fill="none" stroke="#22c55e" stroke-width="18" stroke-linecap="round"/>
          <path d="M96,166 A84,70 0 0,1 264,166" fill="none" stroke="#38bdf8" stroke-width="18" stroke-linecap="round"/>
        ''',
        "aurora_ribbon": '''
          <path d="M12,96 C90,26 170,122 260,44 C330,10 380,84 410,48 L410,94 C350,132 290,56 220,104 C150,148 72,74 12,126 Z"
                fill="#34d399" fill-opacity="0.45"/>
          <path d="M12,78 C110,16 184,104 282,36 C348,14 390,66 410,34 L410,66 C355,96 298,42 224,84 C150,124 72,62 12,104 Z"
                fill="#a78bfa" fill-opacity="0.38"/>
        ''',
        "blizzard_gust": '''
          <path d="M16,44 Q130,16 240,48 T344,36" fill="none" stroke="#e0f2fe" stroke-width="8" stroke-linecap="round" stroke-opacity="0.82"/>
          <path d="M28,86 Q140,62 250,94 T332,80" fill="none" stroke="#bae6fd" stroke-width="6" stroke-linecap="round" stroke-opacity="0.72"/>
          <circle cx="84" cy="30" r="6" fill="#ffffff"/><circle cx="198" cy="108" r="5" fill="#ffffff"/><circle cx="294" cy="54" r="6" fill="#ffffff"/>
        ''',
        "meteor_fire": f'''
          <polygon points="94,166 234,20 202,94 242,76 154,192" fill="url(#gFlame)" stroke="{INK}" stroke-width="5" stroke-linejoin="round"/>
          <circle cx="102" cy="164" r="52" fill="#7c5a4a" stroke="{INK}" stroke-width="6"/>
          <circle cx="86" cy="148" r="14" fill="#543b30"/><circle cx="122" cy="176" r="10" fill="#543b30"/>
        ''',
        "meteor_shower": f'''
          <line x1="250" y1="24" x2="72" y2="152" stroke="#fde047" stroke-width="8" stroke-linecap="round"/>
          <circle cx="72" cy="152" r="12" fill="#ffffff" stroke="{INK}" stroke-width="3"/>
          <line x1="286" y1="74" x2="146" y2="188" stroke="#fb923c" stroke-width="7" stroke-linecap="round"/>
          <circle cx="146" cy="188" r="10" fill="#fef08a" stroke="{INK}" stroke-width="3"/>
          <line x1="184" y1="18" x2="36" y2="112" stroke="#7dd3fc" stroke-width="6" stroke-linecap="round"/>
          <circle cx="36" cy="112" r="9" fill="#e0f2fe"/>
        ''',
        "ufo_saucer": f'''
          <polygon points="92,110 188,110 226,168 54,168" fill="#5ef2c8" fill-opacity="0.34"/>
          <ellipse cx="140" cy="84" rx="108" ry="30" fill="#94a3b8" stroke="{INK}" stroke-width="5.5"/>
          <path d="M84,78 C84,34 196,34 196,78 Z" fill="#67e8f9" stroke="{INK}" stroke-width="5.5"/>
          <circle cx="72" cy="86" r="8" fill="#fde047"/><circle cx="140" cy="92" r="8" fill="#fde047"/><circle cx="208" cy="86" r="8" fill="#fde047"/>
        ''',
        "rocket_launch": f'''
          <polygon points="72,222 90,308 108,222" fill="url(#gFlame)" stroke="{INK}" stroke-width="4"/>
          <polygon points="56,174 28,224 62,216" fill="#ef4444" stroke="{INK}" stroke-width="5"/>
          <polygon points="124,174 152,224 118,216" fill="#ef4444" stroke="{INK}" stroke-width="5"/>
          <path d="M90,16 C126,64 128,154 116,222 L64,222 C52,154 54,64 90,16 Z" fill="#f1f5f9" stroke="{INK}" stroke-width="5.5"/>
          <circle cx="90" cy="118" r="22" fill="#38bdf8" stroke="{INK}" stroke-width="5"/>
        ''',
        "planet_ringed": f'''
          <ellipse cx="150" cy="100" rx="134" ry="34" transform="rotate(-16 150 100)" fill="none" stroke="#fbbf24" stroke-width="14"/>
          <circle cx="150" cy="100" r="64" fill="#a855f7" stroke="{INK}" stroke-width="5.5"/>
          <path d="M16,112 A134,34 -16 0,0 284,88" fill="none" stroke="#fde047" stroke-width="10"/>
        ''',
        "asteroid_rock": f'''
          <polygon points="128,36 202,68 220,148 164,216 74,202 38,126 68,54" fill="#64748b" stroke="{INK}" stroke-width="6" stroke-linejoin="round"/>
          <circle cx="102" cy="106" r="20" fill="#475569"/><circle cx="164" cy="152" r="14" fill="#475569"/>
        ''',
        "fire_flame": f'''
          <path d="M100,24 C138,76 174,116 164,174 C156,222 132,240 100,240 C68,240 44,222 36,174 C26,120 62,82 100,24 Z" fill="url(#gFlame)" stroke="{INK}" stroke-width="5.5"/>
          <path d="M100,98 C122,134 140,160 132,196 C126,222 114,230 100,230 C86,230 74,222 68,196 C60,162 78,136 100,98 Z" fill="#fef08a"/>
        ''',
        "lava_sparks": f'''
          <circle cx="64" cy="184" r="16" fill="#fb923c" stroke="{INK}" stroke-width="4"/>
          <circle cx="128" cy="106" r="12" fill="#fde047" stroke="{INK}" stroke-width="3.5"/>
          <circle cx="188" cy="156" r="18" fill="#ef4444" stroke="{INK}" stroke-width="4"/>
          <circle cx="96" cy="48" r="9" fill="#fef08a"/><circle cx="172" cy="64" r="8" fill="#fb923c"/>
        ''',
        "flood_waves": f'''
          <path d="M0,48 Q52,14 104,48 T208,48 T312,48 T420,48 L420,120 L0,120 Z" fill="#0ea5e9" stroke="{INK}" stroke-width="5"/>
          <path d="M0,74 Q52,44 104,74 T208,74 T312,74 T420,74 L420,120 L0,120 Z" fill="#38bdf8" fill-opacity="0.72"/>
        ''',
        "portal_vortex": f'''
          <circle cx="128" cy="128" r="118" fill="#7e22ce" fill-opacity="0.30"/>
          <circle cx="128" cy="128" r="104" fill="#581c87" fill-opacity="0.85" stroke="#e879f9" stroke-width="9" stroke-dasharray="30 12"/>
          <path d="M128,24 A104,104 0 0,1 232,128" fill="none" stroke="#38bdf8" stroke-width="12" stroke-linecap="round"/>
          <path d="M128,232 A104,104 0 0,1 24,128" fill="none" stroke="#34d399" stroke-width="12" stroke-linecap="round"/>
          <circle cx="128" cy="128" r="72" fill="#7e22ce" stroke="#c084fc" stroke-width="7" stroke-dasharray="18 10"/>
          <path d="M128,56 A72,72 0 0,1 200,128" fill="none" stroke="#e0f2fe" stroke-width="9" stroke-linecap="round"/>
          <path d="M128,200 A72,72 0 0,1 56,128" fill="none" stroke="#a7f3d0" stroke-width="9" stroke-linecap="round"/>
          <circle cx="128" cy="128" r="40" fill="#1e1b4b" stroke="#f0abfc" stroke-width="6"/>
          <circle cx="128" cy="128" r="20" fill="#e0f2fe"/>
        ''',
        "cracked_earth": f'''
          <polygon points="30,112 72,38 164,28 230,74 202,130 88,136" fill="#78513c" stroke="{INK}" stroke-width="5.5" stroke-linejoin="round"/>
          <polyline points="82,42 124,78 112,126" fill="none" stroke="{INK}" stroke-width="4.5"/>
        ''',
        "clock_hands": f'''
          <circle cx="128" cy="128" r="98" fill="#ffffff" stroke="{INK}" stroke-width="8"/>
          <circle cx="128" cy="128" r="82" fill="none" stroke="#cbd5e1" stroke-width="4"/>
          <line x1="128" y1="36" x2="128" y2="52" stroke="{INK}" stroke-width="6"/><line x1="128" y1="204" x2="128" y2="220" stroke="{INK}" stroke-width="6"/>
          <line x1="36" y1="128" x2="52" y2="128" stroke="{INK}" stroke-width="6"/><line x1="204" y1="128" x2="220" y2="128" stroke="{INK}" stroke-width="6"/>
          <line x1="128" y1="128" x2="128" y2="56" stroke="{INK}" stroke-width="9" stroke-linecap="round"/>
          <line x1="128" y1="128" x2="184" y2="128" stroke="#ef4444" stroke-width="7" stroke-linecap="round"/>
          <circle cx="128" cy="128" r="10" fill="{INK}"/>
        ''',
        "ceiling_fan": f'''
          <ellipse cx="70" cy="70" rx="60" ry="16" fill="#94a3b8" stroke="{INK}" stroke-width="5"/>
          <ellipse cx="230" cy="70" rx="60" ry="16" fill="#94a3b8" stroke="{INK}" stroke-width="5"/>
          <ellipse cx="150" cy="36" rx="16" ry="30" fill="#cbd5e1" stroke="{INK}" stroke-width="5"/>
          <ellipse cx="150" cy="104" rx="16" ry="30" fill="#cbd5e1" stroke="{INK}" stroke-width="5"/>
          <circle cx="150" cy="70" r="22" fill="#475569" stroke="{INK}" stroke-width="5"/>
        ''',
        "coffee_steam": '''
          <path d="M62,230 C32,190 96,154 64,110 C42,80 78,42 98,20" fill="none" stroke="#ffffff" stroke-width="12" stroke-linecap="round" stroke-opacity="0.82"/>
          <path d="M116,220 C88,180 144,148 114,104 C94,74 128,44 142,24" fill="none" stroke="#e2e8f0" stroke-width="9" stroke-linecap="round" stroke-opacity="0.65"/>
        ''',
        "coffee_mug": f'''
          <path d="M148,88 C184,88 184,156 148,156" fill="none" stroke="{INK}" stroke-width="10"/>
          <rect x="44" y="68" width="106" height="122" rx="14" fill="#f8fafc" stroke="{INK}" stroke-width="6"/>
          <rect x="44" y="106" width="106" height="44" fill="#d97706" stroke="{INK}" stroke-width="4"/>
          <ellipse cx="97" cy="68" rx="53" ry="14" fill="#78350f" stroke="{INK}" stroke-width="5"/>
        ''',
        "pizza_slice": f'''
          <polygon points="120,24 220,174 20,174" fill="#facc15" stroke="{INK}" stroke-width="6" stroke-linejoin="round"/>
          <path d="M16,174 Q120,196 224,174 L212,148 Q120,168 28,148 Z" fill="#d97706" stroke="{INK}" stroke-width="6"/>
          <circle cx="120" cy="96" r="18" fill="#ef4444" stroke="{INK}" stroke-width="4"/><circle cx="88" cy="134" r="15" fill="#ef4444" stroke="{INK}" stroke-width="4"/><circle cx="154" cy="136" r="14" fill="#ef4444" stroke="{INK}" stroke-width="4"/>
        ''',
        "burger_float": f'''
          <path d="M36,90 C36,36 204,36 204,90 Z" fill="#f59e0b" stroke="{INK}" stroke-width="6"/>
          <rect x="26" y="92" width="188" height="22" rx="10" fill="#22c55e" stroke="{INK}" stroke-width="5"/>
          <rect x="30" y="116" width="180" height="28" rx="10" fill="#78350f" stroke="{INK}" stroke-width="5"/>
          <rect x="38" y="146" width="164" height="32" rx="12" fill="#f59e0b" stroke="{INK}" stroke-width="6"/>
        ''',
        "apple_fresh": f'''
          <path d="M100,56 C100,28 124,20 132,20" fill="none" stroke="#78350f" stroke-width="8" stroke-linecap="round"/>
          <ellipse cx="128" cy="36" rx="22" ry="10" transform="rotate(-24 128 36)" fill="#22c55e" stroke="{INK}" stroke-width="4"/>
          <path d="M100,66 C138,52 174,78 168,130 C162,174 134,196 100,188 C66,196 38,174 32,130 C26,78 62,52 100,66 Z" fill="#ef4444" stroke="{INK}" stroke-width="6"/>
        ''',
        "calendar_flip": f'''
          <rect x="30" y="34" width="160" height="190" rx="16" fill="#ffffff" stroke="{INK}" stroke-width="6"/>
          <rect x="30" y="34" width="160" height="52" rx="14" fill="#ef4444" stroke="{INK}" stroke-width="6"/>
          <line x1="68" y1="126" x2="152" y2="196" stroke="#ef4444" stroke-width="10" stroke-linecap="round"/>
          <line x1="152" y1="126" x2="68" y2="196" stroke="#ef4444" stroke-width="10" stroke-linecap="round"/>
        ''',
        "alarm_beacon": f'''
          <circle cx="128" cy="112" r="88" fill="#ef4444" fill-opacity="0.28"/>
          <path d="M84,160 L84,96 A44,44 0 0,1 172,96 L172,160 Z" fill="#ef4444" stroke="{INK}" stroke-width="6"/>
          <rect x="64" y="160" width="128" height="28" rx="8" fill="#475569" stroke="{INK}" stroke-width="6"/>
        ''',
        "hourglass_sand": f'''
          <rect x="32" y="20" width="116" height="18" rx="6" fill="#92400e" stroke="{INK}" stroke-width="5"/>
          <rect x="32" y="222" width="116" height="18" rx="6" fill="#92400e" stroke="{INK}" stroke-width="5"/>
          <path d="M44,38 L136,38 L94,130 L136,222 L44,222 L86,130 Z" fill="#e0f2fe" stroke="{INK}" stroke-width="5.5" stroke-linejoin="round"/>
          <polygon points="56,216 124,216 90,170" fill="#fbbf24"/>
        ''',
        "car_yellow": _car_sedan_svg(c or "#facc15"),
        "car_teal": _car_sedan_svg(c or "#2dd4bf"),
        "car_sport": f'''
          <ellipse cx="220" cy="146" rx="196" ry="11" fill="#05070e" fill-opacity="0.30"/>
          <path d="M124,62 C152,24 226,22 292,58 Z" fill="url(#gCarGlass)" stroke="{INK}" stroke-width="5"/>
          <path d="M18,118 L28,74 C44,60 88,58 140,58 L350,58 C402,62 422,82 424,114 C424,126 414,132 396,132 L38,132 C22,132 18,126 18,118 Z" fill="{c or '#ef4444'}" stroke="{INK}" stroke-width="5.5"/>
          <polygon points="16,58 44,58 34,74 16,74" fill="#1e293b" stroke="{INK}" stroke-width="4"/>
          <circle cx="110" cy="126" r="28" fill="#1e2433" stroke="{INK}" stroke-width="5"/><circle cx="110" cy="126" r="13" fill="#e2e8f0"/>
          <circle cx="334" cy="126" r="28" fill="#1e2433" stroke="{INK}" stroke-width="5"/><circle cx="334" cy="126" r="13" fill="#e2e8f0"/>
        ''',
        "ambulance_flash": f'''
          <ellipse cx="220" cy="180" rx="196" ry="12" fill="#05070e" fill-opacity="0.28"/>
          <rect x="26" y="42" width="320" height="122" rx="18" fill="#ffffff" stroke="{INK}" stroke-width="5.5"/>
          <path d="M332,68 L394,68 C410,68 420,90 420,124 L420,164 L332,164 Z" fill="#f1f5f9" stroke="{INK}" stroke-width="5.5"/>
          <rect x="344" y="80" width="60" height="40" rx="6" fill="url(#gCarGlass)" stroke="{INK}" stroke-width="4"/>
          <rect x="26" y="124" width="394" height="18" fill="#ef4444"/>
          <rect x="130" y="64" width="52" height="16" fill="#ef4444"/><rect x="148" y="46" width="16" height="52" fill="#ef4444"/>
          <rect x="250" y="24" width="38" height="18" rx="6" fill="#ef4444" stroke="{INK}" stroke-width="4"/>
          <circle cx="110" cy="164" r="28" fill="#1e2433" stroke="{INK}" stroke-width="5"/><circle cx="110" cy="164" r="13" fill="#cbd5e1"/>
          <circle cx="348" cy="164" r="28" fill="#1e2433" stroke="{INK}" stroke-width="5"/><circle cx="348" cy="164" r="13" fill="#cbd5e1"/>
        ''',
        "bus_city": f'''
          <ellipse cx="250" cy="184" rx="228" ry="12" fill="#05070e" fill-opacity="0.28"/>
          <rect x="20" y="24" width="460" height="146" rx="22" fill="{c or '#fb923c'}" stroke="{INK}" stroke-width="6"/>
          <rect x="44" y="48" width="90" height="54" rx="8" fill="url(#gCarGlass)" stroke="{INK}" stroke-width="4"/>
          <rect x="148" y="48" width="90" height="54" rx="8" fill="url(#gCarGlass)" stroke="{INK}" stroke-width="4"/>
          <rect x="252" y="48" width="90" height="54" rx="8" fill="url(#gCarGlass)" stroke="{INK}" stroke-width="4"/>
          <rect x="356" y="48" width="102" height="54" rx="8" fill="url(#gCarGlass)" stroke="{INK}" stroke-width="4"/>
          <rect x="20" y="122" width="460" height="18" fill="#fef08a"/>
          <circle cx="112" cy="170" r="28" fill="#1e2433" stroke="{INK}" stroke-width="5"/><circle cx="112" cy="170" r="13" fill="#e2e8f0"/>
          <circle cx="388" cy="170" r="28" fill="#1e2433" stroke="{INK}" stroke-width="5"/><circle cx="388" cy="170" r="13" fill="#e2e8f0"/>
        ''',
        "delivery_scooter": f'''
          <rect x="34" y="64" width="68" height="54" rx="8" fill="#ef4444" stroke="{INK}" stroke-width="5"/>
          <path d="M56,120 L146,120 L182,56 L204,56" fill="none" stroke="{c or '#38bdf8'}" stroke-width="18" stroke-linecap="round" stroke-linejoin="round"/>
          <circle cx="68" cy="144" r="26" fill="#1e2433" stroke="{INK}" stroke-width="5"/><circle cx="68" cy="144" r="11" fill="#e2e8f0"/>
          <circle cx="196" cy="144" r="26" fill="#1e2433" stroke="{INK}" stroke-width="5"/><circle cx="196" cy="144" r="11" fill="#e2e8f0"/>
        ''',
        "metro_train": f'''
          <rect x="10" y="20" width="580" height="90" rx="22" fill="#e2e8f0" stroke="{INK}" stroke-width="5.5"/>
          <rect x="10" y="80" width="580" height="16" fill="#2563eb"/>
          {"".join(f'<rect x="{36 + k*88}" y="38" width="64" height="34" rx="6" fill="url(#gCarGlass)" stroke="{INK}" stroke-width="3.5"/>' for k in range(6))}
        ''',
        "airplane_far": f'''
          <path d="M22,76 L190,62 L254,78 L190,94 L22,88 Z" fill="#f8fafc" stroke="{INK}" stroke-width="5" stroke-linejoin="round"/>
          <polygon points="108,68 158,18 182,18 154,66" fill="#cbd5e1" stroke="{INK}" stroke-width="4.5"/>
          <polygon points="116,92 158,124 178,124 148,90" fill="#94a3b8" stroke="{INK}" stroke-width="4.5"/>
          <polygon points="24,74 44,32 68,32 58,72" fill="#3b82f6" stroke="{INK}" stroke-width="4.5"/>
        ''',
        "helicopter_far": f'''
          <line x1="60" y1="24" x2="240" y2="24" stroke="{INK}" stroke-width="7" stroke-linecap="round"/>
          <line x1="150" y1="24" x2="150" y2="48" stroke="{INK}" stroke-width="7"/>
          <path d="M18,74 L96,74 L118,48 L196,48 C224,48 238,70 232,96 L112,96 Z" fill="{c or '#3b82f6'}" stroke="{INK}" stroke-width="5"/>
          <path d="M168,54 L214,54 C228,54 232,76 226,84 L168,84 Z" fill="url(#gCarGlass)" stroke="{INK}" stroke-width="3.5"/>
          <line x1="118" y1="118" x2="218" y2="118" stroke="{INK}" stroke-width="6" stroke-linecap="round"/>
        ''',
        "drone_hover": f'''
          <line x1="40" y1="36" x2="104" y2="36" stroke="#38bdf8" stroke-width="6" stroke-linecap="round"/>
          <line x1="136" y1="36" x2="200" y2="36" stroke="#38bdf8" stroke-width="6" stroke-linecap="round"/>
          <rect x="84" y="48" width="72" height="32" rx="12" fill="#334155" stroke="{INK}" stroke-width="5"/>
          <circle cx="120" cy="78" r="12" fill="#ef4444" stroke="{INK}" stroke-width="4"/>
        ''',
        "bird_flock": f'''
          <path d="M36,68 Q62,38 88,68 Q114,38 140,68" fill="none" stroke="{INK}" stroke-width="6" stroke-linecap="round"/>
          <path d="M114,42 Q136,16 158,42 Q180,16 202,42" fill="none" stroke="{INK}" stroke-width="5.5" stroke-linecap="round"/>
          <path d="M158,96 Q180,72 202,96 Q224,72 246,96" fill="none" stroke="{INK}" stroke-width="5" stroke-linecap="round"/>
        ''',
        "autumn_leaves": '''
          <ellipse cx="70" cy="64" rx="22" ry="12" transform="rotate(28 70 64)" fill="#f97316" stroke="#141724" stroke-width="4"/>
          <ellipse cx="176" cy="110" rx="20" ry="11" transform="rotate(-35 176 110)" fill="#eab308" stroke="#141724" stroke-width="4"/>
          <ellipse cx="106" cy="184" rx="22" ry="12" transform="rotate(14 106 184)" fill="#dc2626" stroke="#141724" stroke-width="4"/>
        ''',
        "cherry_blossom": '''
          <ellipse cx="64" cy="54" rx="15" ry="9" transform="rotate(24 64 54)" fill="#fbcfe8"/>
          <ellipse cx="182" cy="96" rx="14" ry="8" transform="rotate(-40 182 96)" fill="#f9a8d4"/>
          <ellipse cx="108" cy="166" rx="16" ry="9" transform="rotate(12 108 166)" fill="#fbcfe8"/>
          <ellipse cx="194" cy="204" rx="13" ry="8" transform="rotate(52 194 204)" fill="#f472b6"/>
        ''',
        "campfire_smoke": '''
          <path d="M88,240 C58,196 120,152 86,104 C62,70 96,34 114,16" fill="none" stroke="#cbd5e1" stroke-width="14" stroke-linecap="round" stroke-opacity="0.58"/>
        ''',
        "fish_school": '''
          <ellipse cx="86" cy="64" rx="34" ry="18" fill="#fb923c" stroke="#141724" stroke-width="4"/>
          <polygon points="52,64 26,48 26,80" fill="#ea580c" stroke="#141724" stroke-width="4"/>
          <ellipse cx="196" cy="106" rx="28" ry="15" fill="#facc15" stroke="#141724" stroke-width="4"/>
          <polygon points="168,106 146,94 146,118" fill="#eab308" stroke="#141724" stroke-width="4"/>
        ''',
        "sea_bubbles": '''
          <circle cx="72" cy="224" r="18" fill="#bae6fd" fill-opacity="0.55" stroke="#e0f2fe" stroke-width="4"/>
          <circle cx="96" cy="144" r="14" fill="#bae6fd" fill-opacity="0.55" stroke="#e0f2fe" stroke-width="3.5"/>
          <circle cx="64" cy="68" r="10" fill="#e0f2fe" fill-opacity="0.65" stroke="#ffffff" stroke-width="3"/>
        ''',
        "submarine_periscope": f'''
          <path d="M180,58 L180,26 L204,26" fill="none" stroke="{INK}" stroke-width="10" stroke-linecap="round"/>
          <rect x="118" y="58" width="76" height="36" rx="10" fill="#eab308" stroke="{INK}" stroke-width="5"/>
          <ellipse cx="160" cy="112" rx="126" ry="38" fill="#facc15" stroke="{INK}" stroke-width="5.5"/>
          <circle cx="110" cy="112" r="13" fill="#38bdf8" stroke="{INK}" stroke-width="4"/>
          <circle cx="164" cy="112" r="13" fill="#38bdf8" stroke="{INK}" stroke-width="4"/>
          <circle cx="218" cy="112" r="13" fill="#38bdf8" stroke="{INK}" stroke-width="4"/>
        ''',
        "rubber_duck": f'''
          <ellipse cx="100" cy="132" rx="68" ry="42" fill="#facc15" stroke="{INK}" stroke-width="6"/>
          <circle cx="136" cy="74" r="34" fill="#facc15" stroke="{INK}" stroke-width="6"/>
          <polygon points="168,68 196,78 168,88" fill="#f97316" stroke="{INK}" stroke-width="4.5" stroke-linejoin="round"/>
          <circle cx="146" cy="66" r="6" fill="{INK}"/>
        ''',
        "soap_bubbles": '''
          <circle cx="56" cy="198" r="24" fill="#e0f2fe" fill-opacity="0.48" stroke="#ffffff" stroke-width="4"/>
          <circle cx="122" cy="130" r="30" fill="#bae6fd" fill-opacity="0.44" stroke="#ffffff" stroke-width="4"/>
          <circle cx="76" cy="54" r="18" fill="#f0f9ff" fill-opacity="0.52" stroke="#ffffff" stroke-width="3.5"/>
        ''',
        "ecg_wave_pulse": f'''
          <rect x="16" y="16" width="248" height="158" rx="18" fill="#0f172a" stroke="{INK}" stroke-width="6"/>
          <polyline points="34,104 86,104 108,50 132,144 156,74 178,104 246,104" fill="none" stroke="#34d399" stroke-width="8" stroke-linecap="round" stroke-linejoin="round"/>
        ''',
        "lab_bubbles": '''
          <circle cx="64" cy="236" r="18" fill="#34d399" stroke="#141724" stroke-width="4"/>
          <circle cx="100" cy="166" r="14" fill="#6ee7b7" stroke="#141724" stroke-width="4"/>
          <circle cx="68" cy="94" r="11" fill="#38bdf8" stroke="#141724" stroke-width="3.5"/>
        ''',
        "dna_helix": '''
          <path d="M44,24 C116,74 44,126 116,176 C44,226 116,256 116,256" fill="none" stroke="#38bdf8" stroke-width="9" stroke-linecap="round"/>
          <path d="M116,24 C44,74 116,126 44,176 C116,226 44,256 44,256" fill="none" stroke="#f472b6" stroke-width="9" stroke-linecap="round"/>
          <line x1="56" y1="54" x2="104" y2="54" stroke="#f8fafc" stroke-width="6"/>
          <line x1="56" y1="126" x2="104" y2="126" stroke="#f8fafc" stroke-width="6"/>
          <line x1="56" y1="198" x2="104" y2="198" stroke="#f8fafc" stroke-width="6"/>
        ''',
        "atom_orbit": f'''
          <ellipse cx="128" cy="128" rx="96" ry="34" transform="rotate(30 128 128)" fill="none" stroke="#38bdf8" stroke-width="6"/>
          <ellipse cx="128" cy="128" rx="96" ry="34" transform="rotate(-30 128 128)" fill="none" stroke="#38bdf8" stroke-width="6"/>
          <ellipse cx="128" cy="128" rx="96" ry="34" transform="rotate(90 128 128)" fill="none" stroke="#818cf8" stroke-width="6"/>
          <circle cx="128" cy="128" r="22" fill="#facc15" stroke="{INK}" stroke-width="5"/>
        ''',
        "battery_low": f'''
          <rect x="20" y="24" width="204" height="106" rx="18" fill="#1e293b" stroke="{INK}" stroke-width="7"/>
          <rect x="224" y="54" width="22" height="46" rx="6" fill="#94a3b8" stroke="{INK}" stroke-width="6"/>
          <rect x="38" y="42" width="48" height="70" rx="8" fill="#ef4444" stroke="{INK}" stroke-width="4"/>
        ''',
        "cash_bills": f'''
          <rect x="22" y="20" width="196" height="100" rx="12" fill="#22c55e" stroke="{INK}" stroke-width="6"/>
          <rect x="36" y="34" width="168" height="72" rx="6" fill="#86efac" stroke="{INK}" stroke-width="4"/>
          <circle cx="120" cy="70" r="22" fill="#16a34a" stroke="{INK}" stroke-width="4"/>
        ''',
        "gold_coins": f'''
          <circle cx="110" cy="110" r="78" fill="#facc15" stroke="{INK}" stroke-width="7"/>
          <circle cx="110" cy="110" r="54" fill="#fde047" stroke="{INK}" stroke-width="4"/>
        ''',
        "lightbulb_idea": f'''
          <circle cx="100" cy="96" r="68" fill="url(#gGlow)"/>
          <path d="M100,32 C140,32 162,62 158,96 C154,124 132,140 130,166 L70,166 C68,140 46,124 42,96 C38,62 60,32 100,32 Z" fill="#fef08a" stroke="{INK}" stroke-width="6"/>
          <rect x="74" y="166" width="52" height="36" rx="8" fill="#94a3b8" stroke="{INK}" stroke-width="6"/>
        ''',
        "heart_organ": f'''
          <path d="M120,204 C54,160 20,118 20,76 C20,42 46,20 78,20 C98,20 112,32 120,46 C128,32 142,20 162,20 C194,20 220,42 220,76 C220,118 186,160 120,204 Z" fill="#ef4444" stroke="{INK}" stroke-width="6"/>
          <ellipse cx="76" cy="64" rx="18" ry="10" transform="rotate(-30 76 64)" fill="#fca5a5"/>
        ''',
        "brain_glow": f'''
          <path d="M62,158 C34,154 22,126 34,100 C24,72 48,42 82,42 C96,24 134,22 152,40 C186,32 222,56 220,92 C236,118 220,154 190,158 Z" fill="#f472b6" stroke="{INK}" stroke-width="6"/>
          <path d="M78,74 Q112,92 132,68 M132,110 Q164,130 184,96" fill="none" stroke="{INK}" stroke-width="5" stroke-linecap="round"/>
        ''',
        "germ_virus": f'''
          <circle cx="128" cy="128" r="56" fill="#22c55e" stroke="{INK}" stroke-width="6"/>
          {"".join(f'<line x1="128" y1="128" x2="{128 + math.cos(i*math.pi/4)*88:.1f}" y2="{128 + math.sin(i*math.pi/4)*88:.1f}" stroke="{INK}" stroke-width="7"/>' for i in range(8))}
          <circle cx="128" cy="128" r="56" fill="#4ade80" stroke="{INK}" stroke-width="6"/>
          <circle cx="110" cy="116" r="12" fill="#15803d"/><circle cx="146" cy="142" r="9" fill="#15803d"/>
        ''',
        "laptop_glow": f'''
          <rect x="38" y="20" width="184" height="114" rx="12" fill="#1e293b" stroke="{INK}" stroke-width="6"/>
          <rect x="52" y="34" width="156" height="86" rx="4" fill="#38bdf8"/>
          <polygon points="18,136 242,136 254,164 6,164" fill="#cbd5e1" stroke="{INK}" stroke-width="6" stroke-linejoin="round"/>
        ''',
        "stock_chart_up": f'''
          <rect x="14" y="14" width="252" height="162" rx="16" fill="#0f172a" stroke="{INK}" stroke-width="5.5"/>
          <polyline points="38,144 96,116 140,128 228,44" fill="none" stroke="#22c55e" stroke-width="10" stroke-linecap="round" stroke-linejoin="round"/>
          <polygon points="236,36 202,44 226,68" fill="#22c55e"/>
        ''',
        "stock_chart_down": f'''
          <rect x="14" y="14" width="252" height="162" rx="16" fill="#0f172a" stroke="{INK}" stroke-width="5.5"/>
          <polyline points="38,48 98,74 142,62 228,146" fill="none" stroke="#ef4444" stroke-width="10" stroke-linecap="round" stroke-linejoin="round"/>
          <polygon points="236,154 202,146 226,122" fill="#ef4444"/>
        ''',
        "chat_notif_pop": f'''
          <rect x="16" y="16" width="228" height="96" rx="22" fill="#ef4444" stroke="{INK}" stroke-width="5.5"/>
          <polygon points="56,110 86,110 48,136" fill="#ef4444" stroke="{INK}" stroke-width="4.5" stroke-linejoin="round"/>
          <circle cx="62" cy="64" r="12" fill="#ffffff"/><rect x="92" y="50" width="122" height="12" rx="6" fill="#ffffff"/><rect x="92" y="72" width="84" height="10" rx="5" fill="#fecaca"/>
        ''',
        "dumbbell_float": f'''
          <rect x="52" y="54" width="176" height="22" rx="6" fill="#94a3b8" stroke="{INK}" stroke-width="5"/>
          <rect x="20" y="20" width="38" height="90" rx="10" fill="#334155" stroke="{INK}" stroke-width="5"/>
          <rect x="222" y="20" width="38" height="90" rx="10" fill="#334155" stroke="{INK}" stroke-width="5"/>
        ''',
        "trophy_gold": f'''
          <path d="M52,24 L148,24 L138,118 C134,148 118,162 100,162 C82,162 66,148 62,118 Z" fill="#facc15" stroke="{INK}" stroke-width="6"/>
          <rect x="88" y="162" width="24" height="44" fill="#eab308" stroke="{INK}" stroke-width="5"/>
          <rect x="58" y="206" width="84" height="24" rx="6" fill="#78350f" stroke="{INK}" stroke-width="5"/>
        ''',
        "hologram_panel": f'''
          <rect x="16" y="16" width="248" height="168" rx="16" fill="#0891b2" fill-opacity="0.32" stroke="#22d3ee" stroke-width="5"/>
          <circle cx="88" cy="96" r="42" fill="none" stroke="#67e8f9" stroke-width="5" stroke-dasharray="16 8"/>
          <rect x="150" y="56" width="86" height="14" rx="6" fill="#67e8f9"/><rect x="150" y="86" width="64" height="12" rx="6" fill="#22d3ee"/><rect x="150" y="114" width="76" height="12" rx="6" fill="#a5f3fc"/>
        ''',
        "lungs_organ": f'''
          <path d="M130,22 V82 M130,72 L90,104 M130,72 L170,104" stroke="#cbd5e1" stroke-width="14" stroke-linecap="round"/>
          <path d="M116,58 C64,58 34,112 38,184 C42,216 96,216 116,190 Z" fill="#fb7185" stroke="{INK}" stroke-width="6"/>
          <path d="M144,58 C196,58 226,112 222,184 C218,216 164,216 144,190 Z" fill="#f43f5e" stroke="{INK}" stroke-width="6"/>
        ''',
        "stomach_organ": f'<path d="M98,26 C98,66 154,68 176,108 C198,150 172,208 118,212 C74,214 48,186 58,148 C66,118 96,120 102,94 L94,26 Z" fill="#f97316" stroke="{INK}" stroke-width="6"/>',
        "red_blood_cells": f'''
          <ellipse cx="70" cy="64" rx="42" ry="26" transform="rotate(-14 70 64)" fill="#dc2626" stroke="{INK}" stroke-width="5"/>
          <ellipse cx="70" cy="64" rx="20" ry="10" transform="rotate(-14 70 64)" fill="#991b1b"/>
          <ellipse cx="186" cy="96" rx="44" ry="28" transform="rotate(18 186 96)" fill="#ef4444" stroke="{INK}" stroke-width="5"/>
          <ellipse cx="186" cy="96" rx="20" ry="11" transform="rotate(18 186 96)" fill="#991b1b"/>
        ''',
        "thermometer_hot_cold": f'''
          <rect x="46" y="18" width="48" height="186" rx="24" fill="#f8fafc" stroke="{INK}" stroke-width="6"/>
          <circle cx="70" cy="218" r="38" fill="#ef4444" stroke="{INK}" stroke-width="6"/>
          <rect x="58" y="88" width="24" height="120" rx="10" fill="#ef4444"/>
          <line x1="94" y1="60" x2="114" y2="60" stroke="#f8fafc" stroke-width="5"/><line x1="94" y1="104" x2="114" y2="104" stroke="#f8fafc" stroke-width="5"/><line x1="94" y1="148" x2="114" y2="148" stroke="#f8fafc" stroke-width="5"/>
        ''',
        "pill_capsule": f'''
          <g transform="rotate(-20 120 70)">
            <rect x="28" y="34" width="92" height="72" rx="36" fill="#ef4444" stroke="{INK}" stroke-width="6"/>
            <rect x="116" y="34" width="96" height="72" rx="36" fill="#f8fafc" stroke="{INK}" stroke-width="6"/>
          </g>
        ''',
        "syringe_med": f'''
          <rect x="78" y="42" width="128" height="46" rx="8" fill="#bae6fd" stroke="{INK}" stroke-width="5"/>
          <rect x="106" y="48" width="82" height="34" fill="#38bdf8"/>
          <line x1="20" y1="65" x2="78" y2="65" stroke="#cbd5e1" stroke-width="6"/>
          <line x1="206" y1="65" x2="256" y2="65" stroke="#94a3b8" stroke-width="10"/>
          <rect x="248" y="38" width="14" height="54" rx="4" fill="#64748b" stroke="{INK}" stroke-width="4"/>
        ''',
        "sweat_droplets": f'''
          <path d="M62,24 C86,74 96,104 62,118 C28,104 38,74 62,24 Z" fill="#38bdf8" stroke="{INK}" stroke-width="5"/>
          <path d="M138,68 C162,118 172,148 138,162 C104,148 114,118 138,68 Z" fill="#7dd3fc" stroke="{INK}" stroke-width="5"/>
          <path d="M78,136 C98,176 108,200 78,214 C48,200 58,176 78,136 Z" fill="#38bdf8" stroke="{INK}" stroke-width="5"/>
        ''',
        "skull_danger": f'''
          <circle cx="120" cy="100" r="76" fill="#f8fafc" stroke="{INK}" stroke-width="6"/>
          <rect x="78" y="150" width="84" height="54" rx="14" fill="#f8fafc" stroke="{INK}" stroke-width="6"/>
          <circle cx="92" cy="102" r="20" fill="{INK}"/><circle cx="148" cy="102" r="20" fill="{INK}"/>
          <polygon points="120,126 108,148 132,148" fill="{INK}"/>
          <line x1="100" y1="176" x2="100" y2="202" stroke="{INK}" stroke-width="5"/><line x1="120" y1="176" x2="120" y2="202" stroke="{INK}" stroke-width="5"/><line x1="140" y1="176" x2="140" y2="202" stroke="{INK}" stroke-width="5"/>
        ''',
        "water_bottle": f'''
          <rect x="52" y="18" width="36" height="28" rx="6" fill="#2563eb" stroke="{INK}" stroke-width="5"/>
          <rect x="28" y="54" width="84" height="202" rx="22" fill="#e0f2fe" stroke="{INK}" stroke-width="6"/>
          <rect x="34" y="114" width="72" height="132" rx="14" fill="#38bdf8"/>
          <rect x="30" y="128" width="80" height="44" fill="#0284c7" stroke="{INK}" stroke-width="4"/>
        ''',
        "steak_meat": f'''
          <path d="M36,92 C28,44 92,22 164,32 C226,40 242,88 214,126 C188,160 66,162 36,92 Z" fill="#b91c1c" stroke="{INK}" stroke-width="6"/>
          <path d="M58,86 C56,56 104,42 154,48 C196,54 206,86 186,112 C164,136 82,134 58,86 Z" fill="#ef4444"/>
          <circle cx="96" cy="84" r="14" fill="#fef3c7" stroke="{INK}" stroke-width="4"/>
        ''',
        "soda_sugar": f'''
          <rect x="34" y="28" width="92" height="202" rx="18" fill="#dc2626" stroke="{INK}" stroke-width="6"/>
          <rect x="40" y="24" width="80" height="18" rx="8" fill="#cbd5e1" stroke="{INK}" stroke-width="4"/>
          <path d="M34,116 Q80,90 126,116 L126,154 Q80,128 34,154 Z" fill="#f8fafc"/>
        ''',
        "vegetable_salad": f'''
          <path d="M24,104 H236 C224,158 182,172 130,172 C78,172 36,158 24,104 Z" fill="#f8fafc" stroke="{INK}" stroke-width="6"/>
          <circle cx="84" cy="86" r="36" fill="#22c55e" stroke="{INK}" stroke-width="5"/><circle cx="136" cy="74" r="40" fill="#16a34a" stroke="{INK}" stroke-width="5"/><circle cx="180" cy="90" r="32" fill="#4ade80" stroke="{INK}" stroke-width="5"/>
          <circle cx="116" cy="64" r="14" fill="#ef4444" stroke="{INK}" stroke-width="3.5"/>
        ''',
        "campfire_pit": f'''
          <rect x="44" y="196" width="152" height="28" rx="12" transform="rotate(-12 120 210)" fill="#78350f" stroke="{INK}" stroke-width="5"/>
          <rect x="44" y="196" width="152" height="28" rx="12" transform="rotate(14 120 210)" fill="#92400e" stroke="{INK}" stroke-width="5"/>
          <path d="M120,24 C178,86 196,156 154,198 H86 C44,156 62,86 120,24 Z" fill="url(#gFlame)" stroke="{INK}" stroke-width="5"/>
        ''',
        "first_aid_box": f'''
          <rect x="26" y="46" width="188" height="134" rx="18" fill="#f8fafc" stroke="{INK}" stroke-width="6"/>
          <rect x="86" y="22" width="68" height="26" rx="8" fill="#94a3b8" stroke="{INK}" stroke-width="5"/>
          <rect x="92" y="98" width="56" height="26" fill="#ef4444"/><rect x="107" y="83" width="26" height="56" fill="#ef4444"/>
        ''',
        "shark_fin": f'''
          <path d="M36,144 C78,86 112,34 156,18 C144,64 154,108 198,144 Z" fill="#475569" stroke="{INK}" stroke-width="6" stroke-linejoin="round"/>
          <path d="M14,146 Q68,128 128,146 T246,146" fill="none" stroke="#bae6fd" stroke-width="8" stroke-linecap="round"/>
        ''',
        "jellyfish_glow": f'''
          <path d="M32,110 C32,36 148,36 148,110 Z" fill="#e879f9" fill-opacity="0.82" stroke="{INK}" stroke-width="5.5"/>
          <path d="M56,110 Q44,175 62,238 M90,110 Q104,175 88,244 M124,110 Q136,175 118,238" fill="none" stroke="#f0abfc" stroke-width="8" stroke-linecap="round"/>
        ''',
        "snake_venom": f'''
          <path d="M36,178 C36,136 114,142 114,106 C114,72 56,74 62,42 C68,22 104,24 114,44" fill="none" stroke="#16a34a" stroke-width="26" stroke-linecap="round"/>
          <circle cx="114" cy="44" r="22" fill="#22c55e" stroke="{INK}" stroke-width="5"/>
          <path d="M134,46 L162,40 M134,46 L160,56" stroke="#ef4444" stroke-width="4"/>
        ''',
        "mosquito_bug": f'''
          <ellipse cx="120" cy="112" rx="46" ry="18" fill="#334155" stroke="{INK}" stroke-width="5"/>
          <ellipse cx="104" cy="68" rx="34" ry="16" transform="rotate(-24 104 68)" fill="#e2e8f0" fill-opacity="0.8" stroke="{INK}" stroke-width="4"/>
          <ellipse cx="138" cy="68" rx="34" ry="16" transform="rotate(24 138 68)" fill="#e2e8f0" fill-opacity="0.8" stroke="{INK}" stroke-width="4"/>
          <line x1="166" y1="112" x2="216" y2="128" stroke="{INK}" stroke-width="5"/>
        ''',
        "tornado_funnel": f'''
          <ellipse cx="110" cy="48" rx="92" ry="26" fill="#64748b" stroke="{INK}" stroke-width="5"/>
          <path d="M24,54 Q88,162 96,296 L124,296 Q136,162 196,54 Z" fill="#94a3b8" fill-opacity="0.88" stroke="{INK}" stroke-width="5"/>
          <ellipse cx="110" cy="118" rx="64" ry="16" fill="none" stroke="{INK}" stroke-width="4"/>
          <ellipse cx="110" cy="186" rx="40" ry="12" fill="none" stroke="{INK}" stroke-width="4"/>
        ''',
        "radiation_sign": f'''
          <circle cx="128" cy="128" r="102" fill="#facc15" stroke="{INK}" stroke-width="6"/>
          <path d="M128,128 L76,54 A90,90 0 0,1 180,54 Z" fill="{INK}"/><path d="M128,128 L208,168 A90,90 0 0,1 154,214 Z" fill="{INK}"/><path d="M128,128 L102,214 A90,90 0 0,1 48,168 Z" fill="{INK}"/>
          <circle cx="128" cy="128" r="24" fill="#facc15" stroke="{INK}" stroke-width="6"/>
        ''',
        "credit_card": f'''
          <rect x="20" y="24" width="220" height="128" rx="16" fill="#2563eb" stroke="{INK}" stroke-width="6"/>
          <rect x="20" y="54" width="220" height="26" fill="#0f172a"/>
          <rect x="42" y="96" width="44" height="32" rx="6" fill="#facc15" stroke="{INK}" stroke-width="3.5"/>
          <rect x="114" y="106" width="96" height="12" rx="5" fill="#93c5fd"/>
        ''',
        "piggy_bank": f'''
          <ellipse cx="132" cy="118" rx="82" ry="62" fill="#f472b6" stroke="{INK}" stroke-width="6"/>
          <ellipse cx="46" cy="116" rx="22" ry="28" fill="#fb7185" stroke="{INK}" stroke-width="5"/>
          <rect x="78" y="164" width="24" height="30" rx="6" fill="#ec4899" stroke="{INK}" stroke-width="4.5"/><rect x="158" y="164" width="24" height="30" rx="6" fill="#ec4899" stroke="{INK}" stroke-width="4.5"/>
          <rect x="108" y="64" width="46" height="10" rx="5" fill="{INK}"/>
        ''',
        "gold_bars": f'''
          <polygon points="48,146 78,100 182,100 212,146" fill="#facc15" stroke="{INK}" stroke-width="5"/>
          <polygon points="84,100 112,56 178,56 206,100" fill="#fde047" stroke="{INK}" stroke-width="5"/>
        ''',
        "judge_gavel": f'''
          <g transform="rotate(-24 130 100)">
            <rect x="64" y="42" width="112" height="52" rx="12" fill="#92400e" stroke="{INK}" stroke-width="6"/>
            <rect x="110" y="94" width="22" height="96" rx="8" fill="#78350f" stroke="{INK}" stroke-width="5"/>
          </g>
        ''',
        "handcuffs_metal": f'''
          <circle cx="68" cy="88" r="42" fill="none" stroke="#cbd5e1" stroke-width="14"/><circle cx="68" cy="88" r="42" fill="none" stroke="{INK}" stroke-width="3"/>
          <circle cx="192" cy="88" r="42" fill="none" stroke="#cbd5e1" stroke-width="14"/><circle cx="192" cy="88" r="42" fill="none" stroke="{INK}" stroke-width="3"/>
          <line x1="110" y1="88" x2="150" y2="88" stroke="#94a3b8" stroke-width="10" stroke-dasharray="10 6"/>
        ''',
        "crown_power": f'<polygon points="28,150 28,54 78,104 120,34 162,104 212,54 212,150" fill="#facc15" stroke="{INK}" stroke-width="6" stroke-linejoin="round"/>',
        "smartphone_notif": f'''
          <rect x="24" y="20" width="122" height="240" rx="20" fill="#0f172a" stroke="{INK}" stroke-width="6"/>
          <rect x="34" y="42" width="102" height="190" rx="10" fill="#38bdf8"/>
          <rect x="44" y="62" width="82" height="36" rx="8" fill="#ef4444" stroke="{INK}" stroke-width="3"/>
          <circle cx="85" cy="244" r="8" fill="#64748b"/>
        ''',
        "wifi_signal": f'''
          <path d="M40,94 Q130,18 220,94" fill="none" stroke="#38bdf8" stroke-width="18" stroke-linecap="round"/>
          <path d="M72,132 Q130,80 188,132" fill="none" stroke="#38bdf8" stroke-width="18" stroke-linecap="round"/>
          <circle cx="130" cy="176" r="18" fill="#38bdf8" stroke="{INK}" stroke-width="5"/>
        ''',
        "ai_processor": f'''
          <rect x="54" y="54" width="148" height="148" rx="18" fill="#1e293b" stroke="#22d3ee" stroke-width="6"/>
          <rect x="86" y="86" width="84" height="84" rx="10" fill="#0891b2"/>
          <text x="128" y="142" text-anchor="middle" font-family="monospace" font-weight="900" font-size="44" fill="#f8fafc">AI</text>
        ''',
        "cctv_cam": f'''
          <polygon points="36,64 178,44 196,112 52,126" fill="#f1f5f9" stroke="{INK}" stroke-width="6"/>
          <circle cx="206" cy="148" r="14" fill="#ef4444"/>
          <path d="M90,122 L70,168 H30" fill="none" stroke="#64748b" stroke-width="14" stroke-linecap="round"/>
        ''',
        "padlock_security": f'''
          <path d="M64,116 V74 C64,34 136,34 136,74 V116" fill="none" stroke="#cbd5e1" stroke-width="18"/>
          <rect x="40" y="110" width="120" height="114" rx="18" fill="#facc15" stroke="{INK}" stroke-width="6"/>
          <circle cx="100" cy="158" r="14" fill="{INK}"/><rect x="94" y="166" width="12" height="28" fill="{INK}"/>
        ''',
        "broken_clock": f'''
          <circle cx="128" cy="128" r="96" fill="#f8fafc" stroke="{INK}" stroke-width="6"/>
          <polyline points="128,32 104,96 146,138 118,220" fill="none" stroke="#ef4444" stroke-width="6"/>
          <line x1="128" y1="128" x2="128" y2="70" stroke="{INK}" stroke-width="8" stroke-linecap="round"/>
          <line x1="128" y1="128" x2="178" y2="150" stroke="{INK}" stroke-width="7" stroke-linecap="round"/>
        ''',
        "blazing_sun": f'''
          <circle cx="128" cy="128" r="108" fill="#fb923c" fill-opacity="0.32"/>
          <circle cx="128" cy="128" r="82" fill="#facc15" stroke="#ea580c" stroke-width="7"/>
          <circle cx="104" cy="104" r="26" fill="#fef9c3" fill-opacity="0.7"/>
        ''',
        "black_hole": f'''
          <circle cx="128" cy="128" r="122" fill="#7c3aed" fill-opacity="0.28"/>
          <ellipse cx="128" cy="128" rx="118" ry="46" transform="rotate(-18 128 128)" fill="none" stroke="#a78bfa" stroke-width="10" stroke-dasharray="26 14" stroke-opacity="0.85"/>
          <ellipse cx="128" cy="128" rx="106" ry="40" transform="rotate(-18 128 128)" fill="none" stroke="#fbbf24" stroke-width="15"/>
          <ellipse cx="128" cy="128" rx="106" ry="40" transform="rotate(-18 128 128)" fill="none" stroke="#f97316" stroke-width="7"/>
          <path d="M20,86 Q64,52 128,44" fill="none" stroke="#e0f2fe" stroke-width="7" stroke-linecap="round"/>
          <path d="M236,170 Q192,204 128,212" fill="none" stroke="#e0f2fe" stroke-width="7" stroke-linecap="round"/>
          <circle cx="128" cy="128" r="66" fill="#020617" stroke="#fef9c3" stroke-width="5"/>
          <circle cx="128" cy="128" r="58" fill="#000000"/>
        ''',
        "satellite_dish": f'''
          <rect x="108" y="64" width="64" height="62" rx="8" fill="#cbd5e1" stroke="{INK}" stroke-width="5"/>
          <rect x="24" y="72" width="76" height="46" rx="4" fill="#2563eb" stroke="{INK}" stroke-width="4"/>
          <rect x="180" y="72" width="76" height="46" rx="4" fill="#2563eb" stroke="{INK}" stroke-width="4"/>
        ''',
        "stardust_cloud": "".join(
            f'<circle cx="{38 + (i * 37) % 210}" cy="{32 + (i * 53) % 175}" r="{4 + (i % 4) * 3}" fill="{"#fde047" if i % 2 == 0 else "#38bdf8"}" fill-opacity="0.85"/>'
            for i in range(18)
        ),
        "pressure_gauge": f'''
          <circle cx="128" cy="128" r="96" fill="#f8fafc" stroke="{INK}" stroke-width="6"/>
          <path d="M62,164 A78,78 0 1,1 194,164" fill="none" stroke="#ef4444" stroke-width="14"/>
          <line x1="128" y1="128" x2="184" y2="82" stroke="#dc2626" stroke-width="9" stroke-linecap="round"/>
          <circle cx="128" cy="128" r="14" fill="{INK}"/>
        ''',
        "bed_floating": f'''
          <rect x="34" y="42" width="24" height="114" rx="6" fill="#7c4a2d" stroke="{INK}" stroke-width="5"/>
          <rect x="58" y="92" width="212" height="58" rx="8" fill="#f8fafc" stroke="{INK}" stroke-width="5"/>
          <rect x="128" y="92" width="142" height="58" rx="8" fill="#e11d48" stroke="{INK}" stroke-width="5"/>
          <rect x="66" y="72" width="54" height="24" rx="10" fill="#ffffff" stroke="{INK}" stroke-width="4"/>
        ''',
        "magnifying_scan": f'''
          <circle cx="112" cy="112" r="72" fill="#38bdf8" fill-opacity="0.20" stroke="#38bdf8" stroke-width="10"/>
          <line x1="164" y1="164" x2="226" y2="226" stroke="#94a3b8" stroke-width="20" stroke-linecap="round"/>
        ''',
        "question_marks": f'''
          <text x="72" y="148" font-family="sans-serif" font-weight="900" font-size="112" fill="#facc15" stroke="{INK}" stroke-width="4">?</text>
          <text x="152" y="112" font-family="sans-serif" font-weight="900" font-size="82" fill="#38bdf8" stroke="{INK}" stroke-width="3">?</text>
        ''',
        "cracked_mirror": f'''
          <rect x="34" y="20" width="152" height="240" rx="18" fill="#475569" stroke="{INK}" stroke-width="6"/>
          <rect x="48" y="34" width="124" height="212" rx="10" fill="#bae6fd" stroke="{INK}" stroke-width="4"/>
          <polyline points="110,48 92,108 134,142 86,210" fill="none" stroke="{INK}" stroke-width="5" stroke-linecap="round"/>
          <line x1="92" y1="108" x2="62" y2="128" stroke="{INK}" stroke-width="3"/>
        ''',
        "candle_flicker": f'''
          <rect x="52" y="106" width="56" height="130" rx="10" fill="#fef3c7" stroke="{INK}" stroke-width="5"/>
          <path d="M80,26 C98,54 102,78 80,96 C58,78 62,54 80,26 Z" fill="#f97316" stroke="{INK}" stroke-width="4"/>
          <ellipse cx="80" cy="72" rx="10" ry="18" fill="#fde047"/>
        ''',
        "ghost_wisp": f'''
          <path d="M44,210 L44,110 A66,66 0 0,1 176,110 L176,210 L148,188 L124,212 L96,188 L70,212 Z" fill="#e2e8f0" fill-opacity="0.88" stroke="{INK}" stroke-width="5"/>
          <circle cx="88" cy="108" r="11" fill="{INK}"/>
          <circle cx="132" cy="108" r="11" fill="{INK}"/>
          <ellipse cx="110" cy="138" rx="10" ry="13" fill="{INK}"/>
        ''',
        "chess_knight": f'''
          <rect x="34" y="208" width="112" height="28" rx="8" fill="#1e293b" stroke="{INK}" stroke-width="5"/>
          <path d="M52,208 L64,132 L44,108 L62,54 L106,36 L132,68 L114,106 L130,208 Z" fill="#f8fafc" stroke="{INK}" stroke-width="5"/>
          <circle cx="82" cy="74" r="7" fill="{INK}"/>
        ''',
        "mask_drama": f'''
          <path d="M24,42 L116,42 L116,120 A46,46 0 0,1 24,120 Z" fill="#fde047" stroke="{INK}" stroke-width="5"/>
          <path d="M138,52 L230,52 L230,130 A46,46 0 0,1 138,130 Z" fill="#94a3b8" stroke="{INK}" stroke-width="5"/>
          <path d="M50,116 Q70,134 90,116" fill="none" stroke="{INK}" stroke-width="5" stroke-linecap="round"/>
          <path d="M164,136 Q184,116 204,136" fill="none" stroke="{INK}" stroke-width="5" stroke-linecap="round"/>
        ''',
        "ancient_scroll": f'''
          <rect x="44" y="34" width="172" height="132" rx="12" fill="#fde68a" stroke="{INK}" stroke-width="5"/>
          <rect x="24" y="24" width="32" height="152" rx="14" fill="#d97706" stroke="{INK}" stroke-width="5"/>
          <rect x="204" y="24" width="32" height="152" rx="14" fill="#d97706" stroke="{INK}" stroke-width="5"/>
          <line x1="74" y1="74" x2="184" y2="74" stroke="#92400e" stroke-width="7" stroke-linecap="round"/>
          <line x1="74" y1="104" x2="176" y2="104" stroke="#92400e" stroke-width="7" stroke-linecap="round"/>
          <line x1="74" y1="134" x2="152" y2="134" stroke="#92400e" stroke-width="7" stroke-linecap="round"/>
        ''',
        "sword_crossed": f'''
          <polygon points="216,28 228,40 94,174 82,162" fill="#e2e8f0" stroke="{INK}" stroke-width="5"/>
          <line x1="62" y1="142" x2="114" y2="194" stroke="#f59e0b" stroke-width="14" stroke-linecap="round"/>
          <line x1="72" y1="184" x2="36" y2="220" stroke="#78350f" stroke-width="16" stroke-linecap="round"/>
        ''',
        "treasure_chest": f'''
          <rect x="28" y="88" width="204" height="102" rx="14" fill="#92400e" stroke="{INK}" stroke-width="6"/>
          <path d="M28,94 A102,52 0 0,1 232,94 Z" fill="#b45309" stroke="{INK}" stroke-width="6"/>
          <rect x="114" y="82" width="32" height="44" rx="6" fill="#facc15" stroke="{INK}" stroke-width="5"/>
          <circle cx="80" cy="84" r="14" fill="#fde047" stroke="{INK}" stroke-width="4"/>
          <circle cx="176" cy="84" r="14" fill="#fde047" stroke="{INK}" stroke-width="4"/>
        ''',
        "shield_emblem": f'''
          <path d="M36,30 L184,30 L184,132 C184,188 110,232 110,232 C110,232 36,188 36,132 Z" fill="#2563eb" stroke="{INK}" stroke-width="6"/>
          <path d="M58,52 L162,52 L162,126 C162,168 110,204 110,204 C110,204 58,168 58,126 Z" fill="#60a5fa" stroke="{INK}" stroke-width="4"/>
        ''',
        "compass_gold": f'''
          <circle cx="128" cy="128" r="96" fill="#facc15" stroke="{INK}" stroke-width="6"/>
          <circle cx="128" cy="128" r="76" fill="#f8fafc" stroke="{INK}" stroke-width="4"/>
          <polygon points="128,62 146,128 128,116 110,128" fill="#ef4444" stroke="{INK}" stroke-width="3"/>
          <polygon points="128,194 146,128 128,140 110,128" fill="#334155" stroke="{INK}" stroke-width="3"/>
        ''',
        "briefcase_work": f'''
          <path d="M92,62 L92,38 L164,38 L164,62" fill="none" stroke="{INK}" stroke-width="10"/>
          <rect x="26" y="62" width="204" height="126" rx="16" fill="#78350f" stroke="{INK}" stroke-width="6"/>
          <line x1="26" y1="112" x2="230" y2="112" stroke="{INK}" stroke-width="5"/>
          <rect x="114" y="100" width="28" height="24" rx="4" fill="#facc15" stroke="{INK}" stroke-width="4"/>
        ''',
        "contract_stamp": f'''
          <rect x="34" y="24" width="152" height="206" rx="10" fill="#f8fafc" stroke="{INK}" stroke-width="5"/>
          <line x1="58" y1="64" x2="160" y2="64" stroke="#64748b" stroke-width="8" stroke-linecap="round"/>
          <line x1="58" y1="96" x2="152" y2="96" stroke="#64748b" stroke-width="8" stroke-linecap="round"/>
          <circle cx="144" cy="176" r="30" fill="none" stroke="#dc2626" stroke-width="7"/>
          <text x="122" y="184" font-family="sans-serif" font-weight="900" font-size="22" fill="#dc2626">OK</text>
        ''',
        "graduation_cap": f'''
          <polygon points="130,36 238,84 130,132 22,84" fill="#1e293b" stroke="{INK}" stroke-width="5"/>
          <path d="M74,108 L74,152 Q130,174 186,152 L186,108" fill="#334155" stroke="{INK}" stroke-width="5"/>
          <line x1="216" y1="94" x2="216" y2="156" stroke="#facc15" stroke-width="7" stroke-linecap="round"/>
        ''',
        "book_stack": f'''
          <rect x="32" y="148" width="196" height="44" rx="8" fill="#2563eb" stroke="{INK}" stroke-width="5"/>
          <rect x="44" y="102" width="176" height="44" rx="8" fill="#dc2626" stroke="{INK}" stroke-width="5"/>
          <rect x="54" y="56" width="160" height="44" rx="8" fill="#16a34a" stroke="{INK}" stroke-width="5"/>
        ''',
        "megaphone_news": f'''
          <polygon points="54,96 204,36 204,174 54,116" fill="#ef4444" stroke="{INK}" stroke-width="6"/>
          <rect x="28" y="88" width="32" height="36" rx="6" fill="#f8fafc" stroke="{INK}" stroke-width="5"/>
          <rect x="74" y="124" width="22" height="54" rx="6" fill="#334155" stroke="{INK}" stroke-width="5"/>
        ''',
        "clapperboard_film": f'''
          <rect x="28" y="82" width="204" height="126" rx="10" fill="#1e293b" stroke="{INK}" stroke-width="6"/>
          <polygon points="28,82 228,44 220,20 20,58" fill="#f8fafc" stroke="{INK}" stroke-width="5"/>
          <line x1="68" y1="126" x2="192" y2="126" stroke="#94a3b8" stroke-width="7"/>
          <line x1="68" y1="160" x2="160" y2="160" stroke="#94a3b8" stroke-width="7"/>
        ''',
        "stethoscope_med": f'''
          <path d="M56,34 L56,112 A54,54 0 0,0 164,112 L164,34" fill="none" stroke="#334155" stroke-width="14" stroke-linecap="round"/>
          <path d="M110,166 L110,206 Q110,232 148,224" fill="none" stroke="#0284c7" stroke-width="12" stroke-linecap="round"/>
          <circle cx="164" cy="218" r="24" fill="#cbd5e1" stroke="{INK}" stroke-width="5"/>
        ''',
        "wrench_tool": f'''
          <line x1="48" y1="148" x2="188" y2="58" stroke="#94a3b8" stroke-width="26" stroke-linecap="round"/>
          <circle cx="196" cy="54" r="34" fill="#cbd5e1" stroke="{INK}" stroke-width="5"/>
          <rect x="192" y="24" width="38" height="28" transform="rotate(-32 196 54)" fill="#1e293b"/>
        ''',
        "shipping_box": f'''
          <rect x="34" y="54" width="188" height="156" rx="12" fill="#d97706" stroke="{INK}" stroke-width="6"/>
          <line x1="34" y1="96" x2="222" y2="96" stroke="{INK}" stroke-width="5"/>
          <rect x="106" y="54" width="44" height="58" fill="#fde68a" stroke="{INK}" stroke-width="4"/>
        ''',
        "solar_panel": f'''
          <polygon points="44,44 236,44 258,162 22,162" fill="#1d4ed8" stroke="{INK}" stroke-width="6"/>
          <line x1="140" y1="44" x2="140" y2="162" stroke="#93c5fd" stroke-width="4"/>
          <line x1="34" y1="102" x2="246" y2="102" stroke="#93c5fd" stroke-width="4"/>
        ''',
        "magnet_pull": f'''
          <path d="M52,38 L52,140 A58,58 0 0,0 168,140 L168,38" fill="none" stroke="#ef4444" stroke-width="34" stroke-linecap="butt"/>
          <rect x="35" y="34" width="34" height="34" fill="#cbd5e1" stroke="{INK}" stroke-width="4"/>
          <rect x="151" y="34" width="34" height="34" fill="#cbd5e1" stroke="{INK}" stroke-width="4"/>
        ''',
        "comic_bomb": f'''
          <circle cx="104" cy="146" r="68" fill="#1e293b" stroke="{INK}" stroke-width="6"/>
          <rect x="88" y="64" width="32" height="24" rx="4" fill="#475569" stroke="{INK}" stroke-width="4"/>
          <path d="M104,64 Q134,28 168,42" fill="none" stroke="#d97706" stroke-width="8" stroke-linecap="round"/>
          <circle cx="172" cy="42" r="14" fill="#facc15" stroke="#ef4444" stroke-width="4"/>
        ''',
        "broken_heart": f'''
          <path d="M120,194 C54,150 26,112 26,74 A46,46 0 0,1 114,54 L120,76 L126,54 A46,46 0 0,1 214,74 C214,112 186,150 120,194 Z" fill="#ef4444" stroke="{INK}" stroke-width="6"/>
          <polyline points="120,66 106,108 134,132 114,176" fill="none" stroke="#fef2f2" stroke-width="7" stroke-linecap="round"/>
        ''',
        "thumbs_up": f'''
          <rect x="34" y="108" width="44" height="96" rx="8" fill="#2563eb" stroke="{INK}" stroke-width="5"/>
          <path d="M78,116 L112,46 A16,16 0 0,1 142,56 L132,102 L180,102 A18,18 0 0,1 196,124 L182,190 A18,18 0 0,1 164,204 L78,204 Z" fill="#fde047" stroke="{INK}" stroke-width="5"/>
        ''',
        "trex_dinosaur": f'''
          <!-- Fierce muscular tail + jagged dorsal spikes + hind legs -->
          <path d="M312,158 C272,188 228,204 186,192 L198,242 L166,242 L154,196 L124,200 L132,242 L100,242 L96,190 C70,174 64,138 86,108 L108,82 L94,64 L106,46 L122,52 L134,34 L150,44 L164,28 L180,44 C198,66 226,118 264,142 C284,154 298,158 312,158 Z" fill="#2f4f16" stroke="{INK}" stroke-width="6" stroke-linejoin="round"/>
          <!-- Dorsal spikes along back & tail -->
          <polygon points="184,74 202,60 198,86 218,82 210,104 232,104 222,124 246,126 236,142 262,146 250,158" fill="#1a2e05" stroke="{INK}" stroke-width="3.5" stroke-linejoin="round"/>
          <!-- Belly shading & scars -->
          <path d="M98,136 Q128,176 168,180" fill="none" stroke="#4d7c0f" stroke-width="11" stroke-linecap="round"/>
          <path d="M126,138 L142,154 M134,132 L150,148" stroke="#1a2e05" stroke-width="3.5" stroke-linecap="round"/>
          <!-- Claws on feet -->
          <polygon points="100,242 86,252 106,248" fill="#fef3c7" stroke="{INK}" stroke-width="2.5"/>
          <polygon points="166,242 152,252 172,248" fill="#fef3c7" stroke="{INK}" stroke-width="2.5"/>
          <!-- Fierce clawed forelimbs -->
          <path d="M84,126 L54,138 L44,148 M54,138 L46,154" fill="none" stroke="#2f4f16" stroke-width="10" stroke-linecap="round"/>
          <path d="M84,126 L54,138 L44,148 M54,138 L46,154" fill="none" stroke="{INK}" stroke-width="4" stroke-linecap="round"/>
          <!-- Angular T-Rex head & wide-open roaring crimson jaws -->
          <path d="M114,82 L58,52 L24,62 L32,32 L78,18 L138,24 L162,48 L136,88 Z" fill="#365314" stroke="{INK}" stroke-width="6" stroke-linejoin="round"/>
          <path d="M112,86 L36,112 L22,94 L82,72 Z" fill="#2f4f16" stroke="{INK}" stroke-width="5" stroke-linejoin="round"/>
          <!-- Crimson inner mouth & tongue -->
          <polygon points="30,62 96,74 42,96" fill="#7f1d1d"/>
          <path d="M44,88 Q68,78 90,82" fill="none" stroke="#dc2626" stroke-width="6" stroke-linecap="round"/>
          <!-- Jagged razor-sharp upper & lower teeth -->
          <polygon points="32,60 40,76 48,62 56,78 64,64 72,78 80,66 88,78 96,68" fill="#ffffff" stroke="{INK}" stroke-width="2.2"/>
          <polygon points="36,96 44,82 52,94 60,80 68,92 76,80 84,90" fill="#ffffff" stroke="{INK}" stroke-width="2.2"/>
          <!-- Glowing angry predator eye + furrowed brow ridge -->
          <ellipse cx="98" cy="44" rx="11" ry="8" fill="#ef4444" stroke="{INK}" stroke-width="3"/>
          <ellipse cx="96" cy="44" rx="3" ry="7" fill="#090d16"/>
          <line x1="82" y1="34" x2="112" y2="40" stroke="{INK}" stroke-width="5.5" stroke-linecap="round"/>
        ''',
        "pterodactyl_fly": f'''
          <path d="M22,74 Q88,18 136,72 Q188,18 258,74 Q194,88 152,102 L140,136 L124,104 Q82,92 22,74 Z" fill="#b45309" stroke="{INK}" stroke-width="5" stroke-linejoin="round"/>
          <polygon points="136,70 104,48 144,58" fill="#d97706" stroke="{INK}" stroke-width="4"/>
          <polygon points="122,82 78,96 128,96" fill="#f59e0b" stroke="{INK}" stroke-width="4"/>
          <circle cx="122" cy="76" r="4" fill="#fde047"/>
        ''',
        "raptor_stalk": f'''
          <path d="M24,112 Q84,124 128,104 L164,74 L224,62 L248,76 L208,88 L236,96 L192,108 C178,128 156,138 134,136 L146,178 L122,178 L110,138 L92,178 L72,178 L88,132 Q52,130 24,112 Z" fill="#15803d" stroke="{INK}" stroke-width="5" stroke-linejoin="round"/>
          <circle cx="212" cy="72" r="5" fill="#facc15"/>
          <path d="M168,118 L186,126" stroke="{INK}" stroke-width="5" stroke-linecap="round"/>
        ''',
        "dino_foot_stomp": f'''
          <path d="M78,14 L162,14 L168,154 L198,196 L154,202 L144,180 L122,216 L96,216 L86,182 L44,196 L72,152 Z" fill="#4d7c0f" stroke="{INK}" stroke-width="6" stroke-linejoin="round"/>
          <polygon points="44,196 22,226 58,210" fill="#fef3c7" stroke="{INK}" stroke-width="4"/>
          <polygon points="96,216 108,244 122,216" fill="#fef3c7" stroke="{INK}" stroke-width="4"/>
          <polygon points="154,202 184,230 198,196" fill="#fef3c7" stroke="{INK}" stroke-width="4"/>
        ''',
        "dino_jaws_open": f'''
          <path d="M24,62 L212,24 L236,78 L88,108 L224,142 L202,196 L24,158 Z" fill="#3f7d20" stroke="{INK}" stroke-width="6" stroke-linejoin="round"/>
          <polygon points="94,106 112,136 128,100 148,132 166,92 186,124 204,84" fill="#ffffff" stroke="{INK}" stroke-width="3"/>
          <polygon points="104,114 120,86 138,120 156,92 174,128 192,102" fill="#ffffff" stroke="{INK}" stroke-width="3"/>
          <circle cx="156" cy="52" r="10" fill="#facc15" stroke="{INK}" stroke-width="3"/>
        ''',
        "prehistoric_fern": f'''
          <path d="M100,224 Q96,136 44,62 Q88,92 100,152 Q112,78 158,42 Q122,110 106,164 Q146,120 176,104 Q134,152 104,224 Z" fill="#16a34a" stroke="{INK}" stroke-width="5" stroke-linejoin="round"/>
        ''',
        "ghost_ship_sea": f'''
          <!-- Hull & Bowsprit -->
          <polygon points="44,186 268,186 242,238 72,238" fill="#451a03" stroke="{INK}" stroke-width="6" stroke-linejoin="round"/>
          <path d="M262,190 L312,164" stroke="#78350f" stroke-width="8" stroke-linecap="round"/>
          <rect x="64" y="170" width="54" height="18" rx="4" fill="#78350f" stroke="{INK}" stroke-width="4"/>
          <!-- Portholes -->
          <circle cx="110" cy="212" r="8" fill="#fde047" stroke="{INK}" stroke-width="3"/>
          <circle cx="152" cy="212" r="8" fill="#fde047" stroke="{INK}" stroke-width="3"/>
          <circle cx="194" cy="212" r="8" fill="#fde047" stroke="{INK}" stroke-width="3"/>
          <!-- Main & Rear Masts -->
          <rect x="152" y="28" width="12" height="160" fill="#78350f" stroke="{INK}" stroke-width="4"/>
          <rect x="86" y="64" width="10" height="122" fill="#78350f" stroke="{INK}" stroke-width="4"/>
          <!-- Tattered Main Sail + Skull Emblem -->
          <path d="M118,48 Q164,38 228,54 Q216,112 224,154 L194,142 L170,158 L146,144 L120,156 Q128,104 118,48 Z" fill="#cbd5e1" fill-opacity="0.92" stroke="{INK}" stroke-width="5" stroke-linejoin="round"/>
          <circle cx="172" cy="96" r="14" fill="{INK}"/>
          <rect x="165" y="106" width="14" height="8" rx="2" fill="{INK}"/>
          <!-- Rear Sail & Pirate Flag -->
          <path d="M56,78 Q92,72 114,82 Q108,118 112,146 L84,136 L58,146 Z" fill="#94a3b8" fill-opacity="0.90" stroke="{INK}" stroke-width="4.5" stroke-linejoin="round"/>
          <polygon points="158,24 198,32 158,42" fill="#1e293b" stroke="{INK}" stroke-width="3"/>
        ''',
    }

    inner = shapes.get(aid, shapes["cloud_fluffy"])
    return _svg_wrap(inner, vw=vw, vh=vh, flip_x=flip_x)


_SPRITE_CACHE: OrderedDict[tuple[str, int, int, str, bool], Image.Image] = OrderedDict()
_PNG_CACHE: OrderedDict[tuple[str, int, str, bool], bytes] = OrderedDict()
_ASSET_LOCK = threading.Lock()


def rasterize_asset_sprite(
    asset_id: str,
    w_px: int,
    h_px: int,
    color_variant: Optional[str] = None,
    flip_x: bool = False,
) -> Image.Image:
    w = max(8, int(round(w_px)))
    h = max(8, int(round(h_px)))
    cv = str(color_variant or "").strip()
    key = (asset_id, w, h, cv, bool(flip_x))
    with _ASSET_LOCK:
        hit = _SPRITE_CACHE.get(key)
        if hit is not None:
            _SPRITE_CACHE.move_to_end(key)
            return hit

    _NOTO_DINO_MAP = {"sauropod_dino": "ico__noto__sauropod"}
    if asset_id in _NOTO_DINO_MAP:
        from modules.iconify_engine import rasterize_iconify_sprite
        ico_img = rasterize_iconify_sprite(_NOTO_DINO_MAP[asset_id], w, h, flip_x=flip_x)
        if ico_img is not None:
            with _ASSET_LOCK:
                _SPRITE_CACHE[key] = ico_img
            return ico_img

    svg = build_asset_svg(asset_id, color_variant=cv or None, flip_x=flip_x)
    png_bytes = resvg_py.svg_to_bytes(svg_string=svg, width=w, height=h)
    with Image.open(io.BytesIO(png_bytes)) as im:
        rgba = im.convert("RGBA")
        if rgba.size != (w, h):
            rgba = rgba.resize((w, h), Image.Resampling.LANCZOS)

    with _ASSET_LOCK:
        _SPRITE_CACHE[key] = rgba
        while len(_SPRITE_CACHE) > 256:
            _SPRITE_CACHE.popitem(last=False)
    return rgba


def get_asset_png_bytes(
    asset_id: str,
    size_px: int = 240,
    color_variant: Optional[str] = None,
    flip_x: bool = False,
) -> bytes:
    w_req = max(32, int(size_px))
    cv = str(color_variant or "").strip()
    key = (asset_id, w_req, cv, bool(flip_x))
    with _ASSET_LOCK:
        hit = _PNG_CACHE.get(key)
        if hit is not None:
            _PNG_CACHE.move_to_end(key)
            return hit

    meta = VECTOR_ASSET_CATALOG.get(asset_id, VECTOR_ASSET_CATALOG["cloud_fluffy"])
    vw, vh = meta["vw"], meta["vh"]
    h_req = max(24, int(round(w_req * (vh / max(vw, 1)))))
    _NOTO_DINO_MAP = {"sauropod_dino": "ico__noto__sauropod"}
    if asset_id in _NOTO_DINO_MAP:
        from modules.iconify_engine import get_iconify_png_bytes
        ico_bytes = get_iconify_png_bytes(_NOTO_DINO_MAP[asset_id], w_req, flip_x=flip_x)
        if ico_bytes:
            with _ASSET_LOCK:
                _PNG_CACHE[key] = ico_bytes
            return ico_bytes

    svg = build_asset_svg(asset_id, color_variant=cv or None, flip_x=flip_x)
    data = resvg_py.svg_to_bytes(svg_string=svg, width=w_req, height=h_req)
    with _ASSET_LOCK:
        _PNG_CACHE[key] = data
        while len(_PNG_CACHE) > 160:
            _PNG_CACHE.popitem(last=False)
    return data


# ── Stream A: plan-view (top-down) hero fragments ─────────────────────────
# Flat, from-above drawings in 1080x1920 STAGE coordinates, for the
# plan-view compiler in svg_vector_engine._build_plan_view_svg. A hero
# with no sensible flat form (faces, floating eyes, silhouettes) maps
# to "" — drawing its side-view form on a map would be worse than
# omitting it. No topic names, no narration keywords: the key is the
# hero_prop mechanism shared by every topic.
def plan_view_fragment(hero_prop: str, cx: float, cy: float, s: float,
                       rng: random.Random) -> tuple[str, int]:
    """Return (svg_group, width_px) for a hero seen from directly above.

    The group carries BOTH markers: ``data-hero``/``data-hero-w`` (the
    established hero-presence contract — the hero IS present, drawn
    flat) and ``data-plan-hero``/``data-plan-hero-w`` (records that
    this drawing is the flat plan-view form, not the side-view form).
    """
    hp = str(hero_prop or "")
    x, y = float(cx), float(cy)

    def _group(name: str, width: int, inner: str) -> tuple[str, int]:
        return (f'<g data-plan-hero="{name}" data-plan-hero-w="{width}" '
                f'data-hero="{name}" data-hero-w="{width}">{inner}</g>', width)

    if hp in ("island_wide", "floating_island"):
        # Island top: sand disc, grass ring, palm seen from above
        # (frond star), rock blob, surrounding wave ring.
        fronds = ""
        for k in range(6):
            ang = math.radians(k * 60 + 15)
            fx = x + 95 * s * math.cos(ang)
            fy = y - 20 * s + 95 * s * math.sin(ang)
            fronds += (f'<ellipse cx="{fx:.0f}" cy="{fy:.0f}" rx="{88 * s:.0f}" ry="{26 * s:.0f}" '
                       f'fill="#22c55e" stroke="{INK}" stroke-width="4" '
                       f'transform="rotate({k * 60 + 15:.0f} {fx:.0f} {fy:.0f})"/>')
        inner = (
            f'<ellipse cx="{x}" cy="{y}" rx="{330 * s:.0f}" ry="{250 * s:.0f}" fill="#e7c27a" stroke="{INK}" stroke-width="6"/>'
            f'<ellipse cx="{x}" cy="{y}" rx="{285 * s:.0f}" ry="{210 * s:.0f}" fill="#4ade80" stroke="{INK}" stroke-width="4"/>'
            f'<ellipse cx="{x - 150 * s:.0f}" cy="{y + 90 * s:.0f}" rx="{70 * s:.0f}" ry="{48 * s:.0f}" fill="#94a3b8" stroke="{INK}" stroke-width="4"/>'
            f'<ellipse cx="{x}" cy="{y}" rx="{395 * s:.0f}" ry="{300 * s:.0f}" fill="none" stroke="#e0f2fe" stroke-width="7" stroke-opacity="0.7"/>'
            + fronds +
            f'<circle cx="{x}" cy="{y - 20 * s:.0f}" r="{26 * s:.0f}" fill="#78350f" stroke="{INK}" stroke-width="4"/>'
        )
        return _group(hp, int(790 * s), inner)
    if hp == "skull_island":
        inner = (
            f'<ellipse cx="{x}" cy="{y}" rx="{300 * s:.0f}" ry="{230 * s:.0f}" fill="#94a3b8" stroke="{INK}" stroke-width="6"/>'
            f'<ellipse cx="{x - 105 * s:.0f}" cy="{y - 40 * s:.0f}" rx="{62 * s:.0f}" ry="{52 * s:.0f}" fill="#1e293b"/>'
            f'<ellipse cx="{x + 105 * s:.0f}" cy="{y - 40 * s:.0f}" rx="{62 * s:.0f}" ry="{52 * s:.0f}" fill="#1e293b"/>'
            f'<rect x="{x - 70 * s:.0f}" y="{y + 90 * s:.0f}" width="{140 * s:.0f}" height="{70 * s:.0f}" rx="18" fill="#e2e8f0" stroke="{INK}" stroke-width="4"/>'
            f'<ellipse cx="{x}" cy="{y}" rx="{370 * s:.0f}" ry="{285 * s:.0f}" fill="none" stroke="#e0f2fe" stroke-width="7" stroke-opacity="0.7"/>'
        )
        return _group(hp, int(740 * s), inner)
    if hp == "whale":
        inner = (
            f'<ellipse cx="{x}" cy="{y}" rx="{310 * s:.0f}" ry="{95 * s:.0f}" fill="#334155" stroke="{INK}" stroke-width="6"/>'
            f'<ellipse cx="{x - 60 * s:.0f}" cy="{y - 18 * s:.0f}" rx="{180 * s:.0f}" ry="{58 * s:.0f}" fill="#64748b"/>'
            f'<polygon points="{x + 300 * s:.0f},{y} {x + 420 * s:.0f},{y - 70 * s:.0f} {x + 400 * s:.0f},{y} {x + 420 * s:.0f},{y + 70 * s:.0f}" fill="#475569" stroke="{INK}" stroke-width="5" stroke-linejoin="round"/>'
            f'<circle cx="{x - 230 * s:.0f}" cy="{y - 20 * s:.0f}" r="{14 * s:.0f}" fill="#0b1220"/>'
            f'<circle cx="{x - 260 * s:.0f}" cy="{y - 90 * s:.0f}" r="{10 * s:.0f}" fill="#e0f2fe" fill-opacity="0.8"/>'
            f'<circle cx="{x - 240 * s:.0f}" cy="{y - 130 * s:.0f}" r="{13 * s:.0f}" fill="#e0f2fe" fill-opacity="0.6"/>'
        )
        return _group(hp, int(840 * s), inner)
    if hp == "ghost_ship":
        inner = (
            f'<ellipse cx="{x}" cy="{y}" rx="{330 * s:.0f}" ry="{120 * s:.0f}" fill="#78350f" stroke="{INK}" stroke-width="6"/>'
            f'<rect x="{x - 260 * s:.0f}" y="{y - 70 * s:.0f}" width="{520 * s:.0f}" height="{140 * s:.0f}" rx="60" fill="#92400e" stroke="{INK}" stroke-width="5"/>'
            f'<line x1="{x - 260 * s:.0f}" y1="{y}" x2="{x + 260 * s:.0f}" y2="{y}" stroke="{INK}" stroke-width="4"/>'
            f'<circle cx="{x - 120 * s:.0f}" cy="{y}" r="{30 * s:.0f}" fill="#451a03" stroke="{INK}" stroke-width="4"/>'
            f'<circle cx="{x + 120 * s:.0f}" cy="{y}" r="{30 * s:.0f}" fill="#451a03" stroke="{INK}" stroke-width="4"/>'
            f'<polygon points="{x + 330 * s:.0f},{y} {x + 430 * s:.0f},{y - 34 * s:.0f} {x + 430 * s:.0f},{y + 34 * s:.0f}" fill="#57534e" stroke="{INK}" stroke-width="4" stroke-linejoin="round"/>'
        )
        return _group(hp, int(860 * s), inner)
    if hp == "treasure_chest":
        inner = (
            f'<rect x="{x - 190 * s:.0f}" y="{y - 130 * s:.0f}" width="{380 * s:.0f}" height="{260 * s:.0f}" rx="26" fill="#92400e" stroke="{INK}" stroke-width="6"/>'
            f'<rect x="{x - 190 * s:.0f}" y="{y - 34 * s:.0f}" width="{380 * s:.0f}" height="{68 * s:.0f}" fill="#78350f" stroke="{INK}" stroke-width="4"/>'
            f'<circle cx="{x}" cy="{y}" r="{42 * s:.0f}" fill="#facc15" stroke="{INK}" stroke-width="5"/>'
            f'<circle cx="{x - 130 * s:.0f}" cy="{y - 80 * s:.0f}" r="{16 * s:.0f}" fill="#fde047"/>'
            f'<circle cx="{x + 130 * s:.0f}" cy="{y + 80 * s:.0f}" r="{16 * s:.0f}" fill="#fde047"/>'
        )
        return _group(hp, int(380 * s), inner)
    if hp in ("time_crystal", "fire_crystal", "wind_jewel"):
        col = {"time_crystal": "#34d399", "fire_crystal": "#ef4444", "wind_jewel": "#22d3ee"}[hp]
        col2 = {"time_crystal": "#a7f3d0", "fire_crystal": "#fca5a5", "wind_jewel": "#a5f3fc"}[hp]
        inner = (
            f'<polygon points="{x},{y - 190 * s:.0f} {x + 150 * s:.0f},{y - 60 * s:.0f} {x + 110 * s:.0f},{y + 150 * s:.0f} {x - 110 * s:.0f},{y + 150 * s:.0f} {x - 150 * s:.0f},{y - 60 * s:.0f}" fill="{col}" stroke="{INK}" stroke-width="6" stroke-linejoin="round"/>'
            f'<polygon points="{x},{y - 190 * s:.0f} {x + 150 * s:.0f},{y - 60 * s:.0f} {x},{y + 20 * s:.0f} {x - 150 * s:.0f},{y - 60 * s:.0f}" fill="{col2}" stroke="{INK}" stroke-width="3"/>'
            f'<circle cx="{x}" cy="{y + 20 * s:.0f}" r="{30 * s:.0f}" fill="#ffffff" fill-opacity="0.85"/>'
        )
        return _group(hp, int(300 * s), inner)
    if hp == "clockwork_jewel":
        teeth = ""
        for k in range(8):
            ang = math.radians(k * 45)
            tx = x + 150 * s * math.cos(ang)
            ty = y + 150 * s * math.sin(ang)
            teeth += f'<rect x="{tx - 22 * s:.0f}" y="{ty - 22 * s:.0f}" width="{44 * s:.0f}" height="{44 * s:.0f}" fill="#b45309" stroke="{INK}" stroke-width="3" transform="rotate({k * 45:.0f} {tx:.0f} {ty:.0f})"/>'
        inner = (teeth +
            f'<circle cx="{x}" cy="{y}" r="{140 * s:.0f}" fill="#f59e0b" stroke="{INK}" stroke-width="6"/>'
            f'<circle cx="{x}" cy="{y}" r="{62 * s:.0f}" fill="#fef3c7" stroke="{INK}" stroke-width="4"/>'
            f'<circle cx="{x}" cy="{y}" r="{24 * s:.0f}" fill="#dc2626"/>')
        return _group(hp, int(390 * s), inner)
    if hp == "pearl":
        inner = (
            f'<path d="M{x - 220 * s:.0f},{y + 60 * s:.0f} Q{x},{y + 220 * s:.0f} {x + 220 * s:.0f},{y + 60 * s:.0f} Q{x + 110 * s:.0f},{y - 120 * s:.0f} {x},{y - 60 * s:.0f} Q{x - 110 * s:.0f},{y - 120 * s:.0f} {x - 220 * s:.0f},{y + 60 * s:.0f} Z" fill="#c084fc" stroke="{INK}" stroke-width="5"/>'
            f'<circle cx="{x}" cy="{y - 10 * s:.0f}" r="{95 * s:.0f}" fill="#fdf4ff" stroke="{INK}" stroke-width="5"/>'
            f'<circle cx="{x - 32 * s:.0f}" cy="{y - 42 * s:.0f}" r="{26 * s:.0f}" fill="#ffffff"/>'
        )
        return _group(hp, int(440 * s), inner)
    if hp == "dino_egg":
        inner = (
            f'<ellipse cx="{x}" cy="{y}" rx="{150 * s:.0f}" ry="{185 * s:.0f}" fill="#fef3c7" stroke="{INK}" stroke-width="6"/>'
            f'<circle cx="{x - 60 * s:.0f}" cy="{y - 60 * s:.0f}" r="{18 * s:.0f}" fill="#d6a35c"/>'
            f'<circle cx="{x + 55 * s:.0f}" cy="{y + 20 * s:.0f}" r="{22 * s:.0f}" fill="#d6a35c"/>'
            f'<circle cx="{x - 20 * s:.0f}" cy="{y + 90 * s:.0f}" r="{15 * s:.0f}" fill="#d6a35c"/>'
            f'<polyline points="{x - 90 * s:.0f},{y - 120 * s:.0f} {x - 30 * s:.0f},{y - 60 * s:.0f} {x - 70 * s:.0f},{y} {x},{y + 50 * s:.0f}" fill="none" stroke="{INK}" stroke-width="4"/>'
        )
        return _group(hp, int(300 * s), inner)
    if hp == "dino_nest":
        eggs = ""
        for dx, dy in ((-95, -30), (95, -20), (0, 80)):
            eggs += f'<ellipse cx="{x + dx * s:.0f}" cy="{y + dy * s:.0f}" rx="{62 * s:.0f}" ry="{78 * s:.0f}" fill="#fef3c7" stroke="{INK}" stroke-width="4"/>'
        inner = (
            f'<circle cx="{x}" cy="{y}" r="{250 * s:.0f}" fill="none" stroke="#a16207" stroke-width="{70 * s:.0f}"/>'
            f'<circle cx="{x}" cy="{y}" r="{250 * s:.0f}" fill="none" stroke="#d97706" stroke-width="{70 * s:.0f}" stroke-dasharray="{46 * s:.0f} {30 * s:.0f}"/>'
            + eggs
        )
        return _group(hp, int(570 * s), inner)
    if hp == "airship":
        inner = (
            f'<ellipse cx="{x}" cy="{y - 60 * s:.0f}" rx="{110 * s:.0f}" ry="{300 * s:.0f}" fill="#dc2626" stroke="{INK}" stroke-width="6"/>'
            f'<ellipse cx="{x}" cy="{y - 60 * s:.0f}" rx="{110 * s:.0f}" ry="{300 * s:.0f}" fill="none" stroke="#fca5a5" stroke-width="10" stroke-dasharray="{60 * s:.0f} {40 * s:.0f}"/>'
            f'<rect x="{x - 70 * s:.0f}" y="{y + 180 * s:.0f}" width="{140 * s:.0f}" height="{150 * s:.0f}" rx="24" fill="#78350f" stroke="{INK}" stroke-width="5"/>'
            f'<polygon points="{x},{y + 240 * s:.0f} {x - 90 * s:.0f},{y + 330 * s:.0f} {x + 90 * s:.0f},{y + 330 * s:.0f}" fill="#92400e" stroke="{INK}" stroke-width="4" stroke-linejoin="round"/>'
            f'<line x1="{x}" y1="{y + 240 * s:.0f}" x2="{x}" y2="{y + 180 * s:.0f}" stroke="{INK}" stroke-width="5"/>'
        )
        return _group(hp, int(220 * s), inner)
    if hp == "trex_dinosaur":
        inner = (
            f'<ellipse cx="{x}" cy="{y}" rx="{230 * s:.0f}" ry="{120 * s:.0f}" fill="#15803d" stroke="{INK}" stroke-width="6"/>'
            f'<circle cx="{x - 250 * s:.0f}" cy="{y - 20 * s:.0f}" r="{80 * s:.0f}" fill="#16a34a" stroke="{INK}" stroke-width="5"/>'
            f'<polygon points="{x + 220 * s:.0f},{y} {x + 420 * s:.0f},{y - 40 * s:.0f} {x + 420 * s:.0f},{y + 40 * s:.0f}" fill="#15803d" stroke="{INK}" stroke-width="5" stroke-linejoin="round"/>'
            f'<ellipse cx="{x - 110 * s:.0f}" cy="{y + 110 * s:.0f}" rx="{42 * s:.0f}" ry="{30 * s:.0f}" fill="#14532d" stroke="{INK}" stroke-width="4"/>'
            f'<ellipse cx="{x + 90 * s:.0f}" cy="{y + 110 * s:.0f}" rx="{42 * s:.0f}" ry="{30 * s:.0f}" fill="#14532d" stroke="{INK}" stroke-width="4"/>'
            f'<circle cx="{x - 270 * s:.0f}" cy="{y - 40 * s:.0f}" r="{12 * s:.0f}" fill="#0b1220"/>'
            f'<polyline points="{x - 320 * s:.0f},{y + 10 * s:.0f} {x - 280 * s:.0f},{y + 34 * s:.0f} {x - 230 * s:.0f},{y + 10 * s:.0f}" fill="none" stroke="#e2e8f0" stroke-width="5"/>'
        )
        return _group(hp, int(840 * s), inner)
    if hp == "fire_dragon":
        inner = (
            f'<path d="M{x - 320 * s:.0f},{y + 60 * s:.0f} Q{x - 120 * s:.0f},{y - 140 * s:.0f} {x + 80 * s:.0f},{y - 20 * s:.0f} Q{x + 220 * s:.0f},{y + 60 * s:.0f} {x + 330 * s:.0f},{y - 60 * s:.0f}" fill="none" stroke="#b91c1c" stroke-width="{64 * s:.0f}" stroke-linecap="round"/>'
            f'<polygon points="{x - 60 * s:.0f},{y - 90 * s:.0f} {x - 220 * s:.0f},{y - 260 * s:.0f} {x - 140 * s:.0f},{y - 40 * s:.0f}" fill="#dc2626" stroke="{INK}" stroke-width="5" stroke-linejoin="round"/>'
            f'<polygon points="{x + 40 * s:.0f},{y - 80 * s:.0f} {x + 200 * s:.0f},{y - 250 * s:.0f} {x + 130 * s:.0f},{y - 30 * s:.0f}" fill="#ef4444" stroke="{INK}" stroke-width="5" stroke-linejoin="round"/>'
            f'<circle cx="{x + 340 * s:.0f}" cy="{y - 70 * s:.0f}" r="{52 * s:.0f}" fill="#7f1d1d" stroke="{INK}" stroke-width="5"/>'
            f'<circle cx="{x + 356 * s:.0f}" cy="{y - 84 * s:.0f}" r="{10 * s:.0f}" fill="#facc15"/>'
        )
        return _group(hp, int(760 * s), inner)
    if hp == "lava_golem":
        inner = (
            f'<polygon points="{x - 200 * s:.0f},{y + 140 * s:.0f} {x - 230 * s:.0f},{y - 60 * s:.0f} {x - 90 * s:.0f},{y - 190 * s:.0f} {x + 110 * s:.0f},{y - 170 * s:.0f} {x + 220 * s:.0f},{y - 30 * s:.0f} {x + 180 * s:.0f},{y + 150 * s:.0f}" fill="#44403c" stroke="{INK}" stroke-width="6" stroke-linejoin="round"/>'
            f'<polyline points="{x - 120 * s:.0f},{y + 100 * s:.0f} {x - 40 * s:.0f},{y} {x - 90 * s:.0f},{y - 110 * s:.0f}" fill="none" stroke="#f97316" stroke-width="12" stroke-linecap="round"/>'
            f'<polyline points="{x + 60 * s:.0f},{y + 110 * s:.0f} {x + 40 * s:.0f},{y - 10 * s:.0f} {x + 130 * s:.0f},{y - 90 * s:.0f}" fill="none" stroke="#f97316" stroke-width="12" stroke-linecap="round"/>'
            f'<circle cx="{x}" cy="{y - 120 * s:.0f}" r="{58 * s:.0f}" fill="#57534e" stroke="{INK}" stroke-width="5"/>'
            f'<circle cx="{x - 22 * s:.0f}" cy="{y - 130 * s:.0f}" r="{10 * s:.0f}" fill="#fbbf24"/>'
            f'<circle cx="{x + 22 * s:.0f}" cy="{y - 130 * s:.0f}" r="{10 * s:.0f}" fill="#fbbf24"/>'
        )
        return _group(hp, int(460 * s), inner)
    if hp == "sunken_dome":
        dots = ""
        for dx, dy in ((-110, -40), (60, -90), (120, 60), (-40, 90), (0, 0)):
            dots += f'<rect x="{x + dx * s - 26 * s:.0f}" y="{y + dy * s - 26 * s:.0f}" width="{52 * s:.0f}" height="{52 * s:.0f}" fill="#94a3b8" stroke="{INK}" stroke-width="3"/>'
        inner = (
            f'<circle cx="{x}" cy="{y}" r="{270 * s:.0f}" fill="#bae6fd" fill-opacity="0.55" stroke="{INK}" stroke-width="6"/>'
            f'<circle cx="{x}" cy="{y}" r="{200 * s:.0f}" fill="none" stroke="#e0f2fe" stroke-width="6" stroke-opacity="0.8"/>'
            + dots +
            f'<circle cx="{x}" cy="{y}" r="{270 * s:.0f}" fill="none" stroke="#ffffff" stroke-width="4" stroke-opacity="0.5"/>'
        )
        return _group(hp, int(540 * s), inner)
    if hp == "clockwork_robot":
        inner = (
            f'<rect x="{x - 130 * s:.0f}" y="{y - 150 * s:.0f}" width="{260 * s:.0f}" height="{300 * s:.0f}" rx="40" fill="#94a3b8" stroke="{INK}" stroke-width="6"/>'
            f'<circle cx="{x}" cy="{y - 190 * s:.0f}" r="{80 * s:.0f}" fill="#cbd5e1" stroke="{INK}" stroke-width="5"/>'
            f'<circle cx="{x - 28 * s:.0f}" cy="{y - 200 * s:.0f}" r="{14 * s:.0f}" fill="#dc2626"/>'
            f'<circle cx="{x + 28 * s:.0f}" cy="{y - 200 * s:.0f}" r="{14 * s:.0f}" fill="#dc2626"/>'
            f'<circle cx="{x - 160 * s:.0f}" cy="{y}" r="{52 * s:.0f}" fill="#f59e0b" stroke="{INK}" stroke-width="4"/>'
            f'<circle cx="{x + 160 * s:.0f}" cy="{y}" r="{52 * s:.0f}" fill="#f59e0b" stroke="{INK}" stroke-width="4"/>'
            f'<circle cx="{x}" cy="{y + 20 * s:.0f}" r="{44 * s:.0f}" fill="#fef3c7" stroke="{INK}" stroke-width="4"/>'
        )
        return _group(hp, int(430 * s), inner)
    if hp == "torn_map":
        inner = (
            f'<polygon points="{x - 210 * s:.0f},{y - 140 * s:.0f} {x + 190 * s:.0f},{y - 160 * s:.0f} {x + 220 * s:.0f},{y + 130 * s:.0f} {x - 180 * s:.0f},{y + 150 * s:.0f}" fill="#fde68a" stroke="{INK}" stroke-width="5" stroke-linejoin="round"/>'
            f'<path d="M{x - 140 * s:.0f},{y - 60 * s:.0f} Q{x},{y - 120 * s:.0f} {x + 130 * s:.0f},{y - 40 * s:.0f} T{x + 120 * s:.0f},{y + 80 * s:.0f}" fill="none" stroke="#92400e" stroke-width="5" stroke-dasharray="{22 * s:.0f} {14 * s:.0f}"/>'
            f'<polyline points="{x - 60 * s:.0f},{y + 40 * s:.0f} {x + 60 * s:.0f},{y + 110 * s:.0f} {x - 60 * s:.0f},{y + 110 * s:.0f} {x + 60 * s:.0f},{y + 40 * s:.0f}" fill="none" stroke="#dc2626" stroke-width="8"/>'
        )
        return _group(hp, int(440 * s), inner)
    if hp == "spike_trap":
        spikes = ""
        for dx, dy in ((-90, -50), (90, -50), (0, 0), (-90, 70), (90, 70)):
            spikes += f'<polygon points="{x + dx * s:.0f},{y + dy * s - 44 * s:.0f} {x + dx * s - 26 * s:.0f},{y + dy * s + 30 * s:.0f} {x + dx * s + 26 * s:.0f},{y + dy * s + 30 * s:.0f}" fill="#e2e8f0" stroke="{INK}" stroke-width="4" stroke-linejoin="round"/>'
        inner = (
            f'<circle cx="{x}" cy="{y}" r="{220 * s:.0f}" fill="#78716c" stroke="{INK}" stroke-width="6"/>'
            + spikes
        )
        return _group(hp, int(440 * s), inner)
    if hp == "curse_tablet":
        inner = (
            f'<rect x="{x - 170 * s:.0f}" y="{y - 210 * s:.0f}" width="{340 * s:.0f}" height="{420 * s:.0f}" rx="30" fill="#a8a29e" stroke="{INK}" stroke-width="6"/>'
            f'<line x1="{x - 110 * s:.0f}" y1="{y - 120 * s:.0f}" x2="{x + 110 * s:.0f}" y2="{y - 120 * s:.0f}" stroke="{INK}" stroke-width="6"/>'
            f'<line x1="{x - 110 * s:.0f}" y1="{y - 40 * s:.0f}" x2="{x + 110 * s:.0f}" y2="{y - 40 * s:.0f}" stroke="{INK}" stroke-width="6"/>'
            f'<circle cx="{x}" cy="{y + 90 * s:.0f}" r="{52 * s:.0f}" fill="#7f1d1d" stroke="{INK}" stroke-width="4"/>'
        )
        return _group(hp, int(340 * s), inner)
    if hp == "fire_sword":
        # Stream B: the sword LYING FLAT on the ground — long thin
        # blade along the ground plane, crossguard + grip at one end,
        # small flame flickers along the trailing edge. The hero is
        # present in plan view instead of vanishing (the old code had
        # no flat form for it, so top-down fire-sword shots lost it).
        flames = ""
        for dx in (-160, -80, 0, 80):
            flames += (f'<polygon points="{x + dx * s:.0f},{y + 34 * s:.0f} '
                       f'{x + (dx + 26) * s:.0f},{y + 78 * s:.0f} {x + (dx + 52) * s:.0f},{y + 34 * s:.0f}" '
                       f'fill="#f97316" stroke="{INK}" stroke-width="3" stroke-linejoin="round"/>')
        inner = (
            f'<polygon points="{x - 280 * s:.0f},{y - 16 * s:.0f} {x + 190 * s:.0f},{y - 16 * s:.0f} '
            f'{x + 230 * s:.0f},{y} {x + 190 * s:.0f},{y + 16 * s:.0f} {x - 280 * s:.0f},{y + 16 * s:.0f}" '
            f'fill="#e2e8f0" stroke="{INK}" stroke-width="5" stroke-linejoin="round"/>'
            f'<line x1="{x - 250 * s:.0f}" y1="{y}" x2="{x + 180 * s:.0f}" y2="{y}" stroke="#ffffff" stroke-width="5"/>'
            f'<rect x="{x + 190 * s:.0f}" y="{y - 52 * s:.0f}" width="{22 * s:.0f}" height="{104 * s:.0f}" rx="8" fill="#f59e0b" stroke="{INK}" stroke-width="4"/>'
            f'<rect x="{x + 212 * s:.0f}" y="{y - 18 * s:.0f}" width="{76 * s:.0f}" height="{36 * s:.0f}" rx="14" fill="#451a03" stroke="{INK}" stroke-width="4"/>'
            f'<circle cx="{x + 300 * s:.0f}" cy="{y}" r="{18 * s:.0f}" fill="#f59e0b" stroke="{INK}" stroke-width="4"/>'
            + flames
        )
        return _group(hp, int(600 * s), inner)
    # No flat form: faces, floating eyes, silhouettes. Returning ""
    # keeps the side-view drawing off the map.
    return "", 0


# ── Stream B: plan-view animated assets ─────────────────────────────────
# Side-view sprites composited over a plan-view (top-down) backdrop read
# as floating cardboard cutouts. Only two fates are allowed there: a
# sprite whose shape already reads flat from above keeps compositing,
# or an asset with a flat plan-view form is redrawn flat inside the
# plan-view SVG itself. Everything else is dropped with a recorded
# reason (never drawn silently).

PLAN_VIEW_FLAT_ASSETS = frozenset({
    "sea_bubbles", "snowflakes", "lava_sparks", "cloud_fluffy",
    "stardust_cloud", "lab_bubbles",
})

# asset id -> (plan_kind, plan_key): "hero" keys go through
# plan_view_fragment, "focal" keys through the focal registry's flat
# glyphs. Anything else is a side-view sprite with no flat form.
PLAN_VIEW_ASSET_MAP = {
    "ghost_ship_sea": ("hero", "ghost_ship"),
    "treasure_chest": ("hero", "treasure_chest"),
    "ancient_scroll": ("focal", "treasure map"),
    "compass_gold": ("focal", "compass"),
    "gold_coins": ("focal", "gold coins"),
    "gold_bars": ("focal", "gold bars"),
    "sword_crossed": ("focal", "sword"),
    "shield_emblem": ("focal", "shield"),
    "clock_hands": ("focal", "clock"),
    "skull_danger": ("focal", "skull"),
}


def split_plan_view_assets(assets, scene: dict) -> tuple[list[dict], list[dict], list[str]]:
    """Split animated assets for a top-down shot.

    Returns (kept_sprites, flat_items, notes): ``kept_sprites`` are
    flat-reading sprites that still composite; ``flat_items`` carry
    ``plan_kind``/``plan_key``/``x``/``y`` for the plan-view SVG to
    redraw; ``notes`` records every dropped asset and why, including
    context-gate rejections (the shared gate runs here too, so a
    directly-authored asset list cannot smuggle a planet onto a map).
    """
    kept: list[dict] = []
    flat: list[dict] = []
    notes: list[str] = []
    theme = str((scene or {}).get("world_theme") or "")
    for item in (assets or []):
        if not isinstance(item, dict):
            continue
        aid = str(item.get("asset") or "")
        if not aid:
            continue
        ok, reason = pool_decision(scene or {}, aid, "animated")
        if not ok:
            notes.append(f"plan_view_dropped:{aid}:{reason}")
            continue
        if aid in PLAN_VIEW_ASSET_MAP:
            kind, key = PLAN_VIEW_ASSET_MAP[aid]
            try:
                fx = float(item.get("x", 0.5))
            except (TypeError, ValueError):
                fx = 0.5
            try:
                fy = float(item.get("y", 0.5))
            except (TypeError, ValueError):
                fy = 0.5
            flat.append({"asset": aid, "plan_kind": kind, "plan_key": key,
                         "x": fx, "y": fy,
                         "size_mult": item.get("size_mult", 1.0)})
        elif aid in PLAN_VIEW_FLAT_ASSETS:
            kept.append(item)
        else:
            notes.append(f"plan_view_dropped:{aid}:side_view_sprite")
    return kept, flat, notes


def _resolve_anchor_xy(spec: dict, meta: dict, seed_idx: int) -> tuple[float, float, float]:
    """Return (base_x, base_y, parallax_factor) honoring Anchor Slots."""
    zone = str(spec.get("zone") or meta.get("zone") or "auto")
    y_band = str(spec.get("y_band") or meta.get("y_band") or "mid")

    if zone == "road_inner":
        return (spec.get("x") if spec.get("x") is not None else 0.18,
                spec.get("y") if spec.get("y") is not None else 0.802,
                1.0)
    if zone == "road_outer":
        return (spec.get("x") if spec.get("x") is not None else 0.78,
                spec.get("y") if spec.get("y") is not None else 0.865,
                1.25)
    if zone == "sky":
        return (spec.get("x") if spec.get("x") is not None else 0.22 + (seed_idx % 4) * 0.19,
                spec.get("y") if spec.get("y") is not None else 0.14 + (seed_idx % 3) * 0.05,
                0.40)
    if zone == "wall":
        return (spec.get("x") if spec.get("x") is not None else (0.18 if seed_idx % 2 == 0 else 0.82),
                spec.get("y") if spec.get("y") is not None else 0.22,
                0.85)
    if zone == "table":
        return (spec.get("x") if spec.get("x") is not None else 0.76,
                spec.get("y") if spec.get("y") is not None else 0.655,
                1.0)
    if zone == "floor":
        return (spec.get("x") if spec.get("x") is not None else 0.82,
                spec.get("y") if spec.get("y") is not None else 0.76,
                1.10)

    def_y = 0.17 if y_band == "sky" else (0.76 if y_band == "floor" else 0.45)
    parallax = 0.40 if y_band == "sky" else (1.22 if spec.get("layer") == "front" else 1.0)
    return (
        float(spec["x"]) if spec.get("x") is not None else (0.20 + (seed_idx % 4) * 0.20),
        float(spec["y"]) if spec.get("y") is not None else def_y,
        parallax,
    )


def eval_asset_transform(
    spec: dict,
    t: float,
    dur: float,
    physics: str,
    W: int,
    H: int,
    seed_idx: int = 0,
    cam_dx_norm: float = 0.0,
) -> tuple[float, float, float, float, float, float, bool]:
    """
    Evaluate deterministic (cx, cy, w_px, h_px, angle_deg, alpha, flip_x) for an animated asset.
    Preserves true human-scale aspect ratio and applies 2.5D parallax.
    """
    eff_t = 0.35 if physics == "time_freeze" else max(0.0, float(t))
    speed = float(spec.get("speed") or 1.0) * (1.75 if physics == "chaos_storm" else 1.0)
    phase = seed_idx * 1.47

    aid = str(spec.get("asset") or "cloud_fluffy")
    from modules.iconify_engine import is_iconify_id
    if is_iconify_id(aid):
        meta = {"motion": "float_bob", "layer": "front", "y_band": "mid", "w_px": 135, "h_px": 135, "vw": 256, "vh": 256, "zone": "free"}
    else:
        meta = VECTOR_ASSET_CATALOG.get(aid, VECTOR_ASSET_CATALOG["cloud_fluffy"])

    motion = str(spec.get("motion") or meta["motion"])
    base_x, base_y, parallax = _resolve_anchor_xy(spec, meta, seed_idx)
    mult = float(spec.get("size_mult") or 1.0)
    if spec.get("scale") is not None and spec.get("size_mult") is None:
        # Backward compat: old default scale was ~0.18
        mult = max(0.45, min(2.2, float(spec["scale"]) / 0.18))

    s_w = W / 1080.0
    s_h = H / 1920.0
    w_px = max(10.0, meta["w_px"] * s_w * mult)
    h_px = max(10.0, meta["h_px"] * s_h * mult)

    cx = base_x * W + cam_dx_norm * W * (parallax - 1.0)
    cy = base_y * H
    angle_deg = 0.0
    alpha = 1.0

    # Auto-flip directional vehicles/planes/fish when traveling RTL
    default_flip = motion in ("drive_rtl", "drift_rtl") and aid in (
        "car_yellow", "car_teal", "car_sport", "ambulance_flash", "bus_city",
        "delivery_scooter", "metro_train", "airplane_far", "helicopter_far",
        "fish_school", "submarine_periscope",
    )
    flip_x = bool(spec.get("flip_x")) if spec.get("flip_x") is not None else default_flip

    if physics == "zero_gravity" and motion in ("drive_ltr", "drive_rtl", "sway", "pulse_glow", "flicker"):
        motion = "float_bob"
        cy -= H * 0.07

    if motion == "drift_ltr":
        span = W + w_px * 1.35
        cx = ((base_x * W + eff_t * 95 * speed * s_w) % span) - w_px * 0.67
        cy += math.sin(eff_t * 1.4 + phase) * 14 * s_h
    elif motion == "drift_rtl":
        span = W + w_px * 1.35
        cx = W + w_px * 0.67 - ((base_x * W + eff_t * 95 * speed * s_w) % span)
        cy += math.cos(eff_t * 1.4 + phase) * 14 * s_h
    elif motion == "drive_ltr":
        span = W + w_px * 1.45
        cx = ((base_x * W + eff_t * 240 * speed * s_w) % span) - w_px * 0.72
        cy += math.sin(eff_t * 18.0) * 2.2 * s_h
    elif motion == "drive_rtl":
        span = W + w_px * 1.45
        cx = W + w_px * 0.72 - ((base_x * W + eff_t * 225 * speed * s_w) % span)
        cy += math.sin(eff_t * 18.0) * 2.2 * s_h
    elif motion == "float_bob":
        cx += math.sin(eff_t * 1.5 * speed + phase) * 20 * s_w
        cy += math.sin(eff_t * 2.2 * speed + phase) * 22 * s_h
        angle_deg = math.sin(eff_t * 1.7 * speed + phase) * 8.0
    elif motion == "fall_diag":
        p = (eff_t * 0.42 * speed + seed_idx * 0.27) % 1.0
        cx = base_x * W + W * 0.35 - p * W * 0.70
        cy = -h_px * 0.5 + p * (H * 0.78)
        angle_deg = -10.0 + p * 18.0
    elif motion == "rain_fall":
        p = (eff_t * 0.65 * speed + seed_idx * 0.23) % 1.0
        cx = (base_x * W + math.sin(eff_t * 1.8 + phase) * 24 * s_w) % W
        cy = -h_px * 0.4 + p * (H + h_px * 0.8)
        angle_deg = math.sin(eff_t * 3.0 + phase) * 12.0
    elif motion == "spin_loop":
        angle_deg = (eff_t * 95.0 * speed) % 360.0
    elif motion == "rise_fade":
        p = (eff_t * 0.45 * speed + seed_idx * 0.31) % 1.0
        cy -= p * 130 * s_h
        cx += Math_sin(p * math.pi * 2 + phase) * 14 * s_w if False else math.sin(p * math.pi * 2 + phase) * 14 * s_w
        alpha = max(0.0, math.sin(p * math.pi))
    elif motion == "rise_loop":
        p = (eff_t * 0.38 * speed + seed_idx * 0.29) % 1.0
        cy = H * 0.88 - p * (H * 0.96)
        cx += math.sin(eff_t * 3.2 + phase) * 12 * s_w
    elif motion == "pulse_glow":
        pulse = 1.0 + 0.12 * math.sin(eff_t * 5.2 * speed + phase)
        w_px *= pulse
        h_px *= pulse
        alpha = 0.80 + 0.20 * math.sin(eff_t * 5.2 * speed + phase)
    elif motion == "flicker":
        flick = abs(math.sin(eff_t * 9.5 * speed + phase))
        w_px *= (0.93 + 0.14 * flick)
        h_px *= (0.93 + 0.14 * flick)
        alpha = 0.48 + 0.52 * flick
    elif motion == "orbit":
        ang = eff_t * 1.9 * speed + phase
        cx += math.cos(ang) * 56 * s_w
        cy += math.sin(ang) * 32 * s_h
        angle_deg = (eff_t * 60.0 * speed) % 360.0
    elif motion == "sway":
        angle_deg = Math_sin(eff_t * 2.6 * speed + phase) * 9.5 if False else math.sin(eff_t * 2.6 * speed + phase) * 9.5
    elif motion == "stalk_march":
        step = abs(math.sin(eff_t * 4.4 * speed + phase))
        cy -= step * 18.0 * s_h
        cx += math.sin(eff_t * 1.4 * speed + phase) * 26.0 * s_w
        angle_deg = math.sin(eff_t * 4.4 * speed + phase) * 6.5
    elif motion == "swoop_dive":
        span = W + w_px * 1.35
        cx = W + w_px * 0.67 - ((base_x * W + eff_t * 165 * speed * s_w) % span)
        cy += math.sin(eff_t * 2.8 * speed + phase) * 54.0 * s_h
        angle_deg = math.cos(eff_t * 2.8 * speed + phase) * 14.0

    if physics == "chaos_storm":
        cx += math.sin(eff_t * 26.0 + phase) * 10 * s_w

    return cx, cy, w_px, h_px, angle_deg, max(0.0, min(1.0, alpha)), flip_x


def _composite_single(base: Image.Image, sprite: Image.Image, cx: float, cy: float, angle_deg: float, alpha: float) -> None:
    W, H = base.size
    sp = sprite
    if abs(angle_deg) > 0.5:
        sp = sp.rotate(-angle_deg, resample=Image.Resampling.BILINEAR, expand=True)
    if alpha < 0.99:
        r, g, b, a = sp.split()
        a = a.point(lambda p: int(p * alpha))
        sp = Image.merge("RGBA", (r, g, b, a))
    px = int(round(cx - sp.width / 2))
    py = int(round(cy - sp.height / 2))
    if px >= W or py >= H or px + sp.width <= 0 or py + sp.height <= 0:
        return
    sx0, sy0 = max(0, -px), max(0, -py)
    sx1, sy1 = min(sp.width, W - px), min(sp.height, H - py)
    if sx1 > sx0 and sy1 > sy0:
        base.alpha_composite(sp.crop((sx0, sy0, sx1, sy1)), dest=(px + sx0, py + sy0))


def composite_animated_assets(
    stage: Image.Image,
    assets: list[dict],
    layer: str,
    t: float,
    dur: float,
    physics: str,
    cam_dx_norm: float = 0.0,
    scene: Optional[dict] = None,
) -> Image.Image:
    """Composite animated sprites. With ``scene`` given (the normal
    render path), the shared context gate runs as defence-in-depth and
    top-down shots keep only flat-reading sprites: plan-mapped assets
    are already redrawn flat inside the plan-view SVG, and side-view
    sprites are dropped rather than floated over the map. Without
    ``scene`` the legacy unfiltered behaviour is preserved."""
    if not assets:
        return stage
    base = stage.convert("RGBA") if stage.mode != "RGBA" else stage
    W, H = base.size
    from modules.iconify_engine import is_iconify_id, rasterize_iconify_sprite

    _top_down = False
    if isinstance(scene, dict):
        _intent = scene.get("shot_intent")
        _top_down = isinstance(_intent, dict) and str(_intent.get("framing") or "").lower() == "top_down"

    for idx, spec in enumerate(assets):
        if not isinstance(spec, dict) or not spec.get("asset"):
            continue
        if (spec.get("layer") or "behind") != layer:
            continue
        if isinstance(scene, dict):
            # Stream C (until-done): every sprite passes the ONE pool,
            # whatever list authored it (stored episode lists included).
            # The pool's "render" channel applies the spatial gate, the
            # bolt rule, the celestial rules and the discrete-ambient
            # evidence rule, so a mosquito / campfire stored by an
            # earlier stage cannot reach the frame through this call.
            # Bare calls without a scene keep the legacy behaviour.
            _ok, _reason = pool_decision(scene, str(spec["asset"]), "render")
            if not _ok:
                continue
            # Stream C (fix-6): the rig already draws the idea bulb
            # for the idea_point anim (stickman_rig fx "idea_bulb",
            # attached to the head). A second floating lightbulb
            # sprite for the same idea is a duplicate subject.
            if str(spec["asset"]) == "lightbulb_idea" and str(scene.get("stickman_anim") or "") == "idea_point":
                continue
            if _top_down and str(spec["asset"]) not in PLAN_VIEW_FLAT_ASSETS:
                continue
        aid = str(spec["asset"])
        is_ico = is_iconify_id(aid)
        if not is_ico and aid not in VECTOR_ASSET_CATALOG:
            continue

        motion = str(spec.get("motion") or "")
        cx, cy, w_px, h_px, angle_deg, alpha, flip_x = eval_asset_transform(
            spec, t, dur, physics, W, H, idx, cam_dx_norm=cam_dx_norm
        )
        if alpha <= 0.02:
            continue

        if is_ico:
            sprite = rasterize_iconify_sprite(aid, int(round(w_px)), int(round(h_px)), flip_x=flip_x)
            if sprite is None:
                continue
        else:
            sprite = rasterize_asset_sprite(
                aid, int(round(w_px)), int(round(h_px)),
                color_variant=spec.get("color_variant"),
                flip_x=flip_x,
            )

        if motion == "floor_carpet":
            for k in range(11):
                fx = (0.07 + ((k * 0.19 + idx * 0.11) % 0.86)) * W
                fy = (0.76 + ((k * 0.043) % 0.14)) * H
                fang = ((k * 47) % 70) - 35 + math.sin(t * 1.8 + k) * 4.0
                _composite_single(base, sprite, fx, fy, fang, alpha * 0.95)
        elif motion == "item_rain":
            eff_t = 0.35 if physics == "time_freeze" else max(0.0, float(t))
            spd = float(spec.get("speed") or 1.0)
            for k in range(8):
                p = (eff_t * 0.52 * spd + k * 0.137) % 1.0
                rx = ((0.10 + k * 0.115) * W + math.sin(eff_t * 2.2 + k) * 26 * (W / 1080.0)) % W
                ry = -h_px * 0.4 + p * (H + h_px * 0.8)
                rang = math.sin(eff_t * 3.0 + k * 1.3) * 22.0
                _composite_single(base, sprite, rx, ry, rang, alpha * 0.92)
        else:
            _composite_single(base, sprite, cx, cy, angle_deg, alpha)

    return base


def _make_item(asset: str, x: Optional[float] = None, y: Optional[float] = None, **overrides) -> dict:
    from modules.iconify_engine import is_iconify_id
    if is_iconify_id(asset):
        meta = {"motion": "float_bob", "layer": "front", "y_band": "mid", "zone": "free"}
    else:
        meta = VECTOR_ASSET_CATALOG[asset]
    item = {
        "id": f"ast_{asset}",
        "asset": asset,
        "motion": meta["motion"],
        "layer": meta["layer"],
        "y_band": meta["y_band"],
        "zone": meta["zone"],
        "size_mult": 1.0,
        "speed": 1.0,
    }
    if x is not None:
        item["x"] = x
    if y is not None:
        item["y"] = y
    item.update(overrides)
    return item


def infer_animated_assets(scene: dict) -> list[dict]:
    """
    Deterministically compose 2-5 contextual moving SVG assets from theme + scene narration/bg_description,
    strictly enforcing Anchor Rules (never floating clocks outdoors, never toy cars indoors).
    """
    theme = str(scene.get("world_theme") or "city_street").strip().lower()
    # R5-E: a camera plan that says prop:none / gfx:none suppresses
    # every inferred animated asset for this shot. The flag is set
    # by apply_camera_plan_to_scenes and honoured here, in
    # merge_render_assets, and in _normalize_scene_v2's fill path.
    if scene.get("_plan_no_props") or scene.get("_plan_no_gfx"):
        return []
    topic_ctx = str(scene.get("_topic") or "").lower()
    text = f"{scene.get('bg_description', '')} {scene.get('title', '')} {scene.get('narration', '')}".lower()
    seed = int(scene.get("bg_seed") or scene.get("scene_number") or 1)
    is_indoor = theme in INDOOR_THEMES
    is_outdoor = theme in OUTDOOR_THEMES
    is_road = theme in ROAD_THEMES

    selected: list[dict] = []
    seen_ids: set[str] = set()

    def add(asset: str, unique_slot: Optional[str] = None, channel: str = "animated", **kw):
        if asset not in VECTOR_ASSET_CATALOG or len(selected) >= 4:
            return
        if not is_asset_allowed_for_theme(asset, theme, scene):
            return
        # Stream C (until-done): keyword triggers and theme defaults
        # both pass the ONE pool, but under different channels. A
        # keyword trigger IS the shot naming the object, so the
        # "animated" channel applies the spatial/bolt/celestial
        # rules only. A theme default is the ambient pool inventing
        # a subject, so the "ambient" channel additionally requires
        # the shot's text to name the discrete object (a mosquito, a
        # campfire, a wall clock) — the ambient pool must never
        # invent subjects the shot never mentions.
        _ok, _reason = pool_decision(scene, asset, channel)
        if not _ok:
            return
        uid = unique_slot or asset
        if uid in seen_ids:
            return
        seen_ids.add(uid)
        item = _make_item(asset, **kw)
        item["id"] = f"ast_{uid}"
        selected.append(item)

    from modules.foreground_rig import has_kw

    is_prehistoric_ep = has_kw(f"{text} {topic_ctx}", (
        "prehistoric", "dinosaur", "dinosaurs", "t-rex", "t rex", "trex", "pterodactyl",
        "jurassic", "cretaceous", "primeval", "tiền sử", "khủng long", "đại cổ sinh", "bạo chúa",
    ))

    # 1. Context keyword matches gated by physical environment (whole-word matching!)
    if has_kw(text, ("meteor", "meteors", "asteroid", "comet", "thiên thạch", "sao băng")) and (is_outdoor or theme == "outer_space"):
        add("meteor_shower" if "shower" in text or "thousand" in text else "meteor_fire", x=0.76, y=0.16)
    if has_kw(text, ("ufo", "alien", "aliens", "đĩa bay")) and (is_outdoor or theme == "outer_space"):
        add("ufo_saucer", x=0.74, y=0.22)
    if has_kw(text, ("rocket", "rocket launch", "spacecraft", "tên lửa")) and (is_outdoor or theme == "outer_space"):
        add("rocket_launch", x=0.82, y=0.52)
    if has_kw(text, ("thunderstorm", "thunder", "lightning", "sấm", "sét", "giông bão")) and is_outdoor:
        add("cloud_storm", x=0.32, y=0.13)
    if has_kw(text, ("raining", "rainfall", "heavy rain", "downpour", "mưa rơi", "mưa rào")) and is_outdoor:
        add("rain_sheet", x=0.50, y=0.35)
    if has_kw(text, ("bathtub", "bồn tắm")) or theme == "bathroom_bathtub":
        add("soap_bubbles", x=0.22, y=0.52)
        add("rubber_duck", x=0.72, y=0.73, zone="floor")
    elif has_kw(text, ("underwater", "submerged", "soaking", "lakebed", "dưới nước", "đáy hồ", "ngâm nước")):
        add("sea_bubbles", x=0.24, y=0.56)
    if has_kw(text, ("snow", "snowing", "blizzard", "tuyết rơi", "bão tuyết")) and is_outdoor:
        add("snowflakes", x=0.32, y=0.26)
    if has_kw(text, ("flames", "campfire", "wildfire", "lava", "on fire", "ngọn lửa", "bốc cháy", "dung nham")):
        add("fire_flame", x=0.84, y=0.73)
    if has_kw(text, ("money", "cash", "dollars", "billionaire", "tiền giấy", "tỷ phú")):
        add("cash_bills", x=0.22, y=0.22)
    # QA Round 1: bare "vàng" is the adjective "golden/yellow" (cát vàng,
    # hạt vàng) and used to drop gold coins into every desert shot.
    if has_kw(text, ("coins", "gold coins", "đồng xu", "đống vàng", "kho vàng")):
        add("gold_coins", x=0.78, y=0.20)
    if has_kw(text, ("pizza",)):
        add("pizza_slice", x=0.76, y=0.64, zone="table")
    if has_kw(text, ("coffee", "espresso", "mug", "cà phê")) and is_indoor:
        add("coffee_steam", x=0.72, y=0.60, zone="table")
    if has_kw(text, ("battery", "zero energy", "exhausted", "pin yếu", "kiệt sức")):
        add("battery_low", x=0.86, y=0.19)
    if has_kw(text, ("heartbeat", "cardiac", "bpm", "nhịp tim")):
        add("heart_organ", x=0.84, y=0.32)
    if has_kw(text, ("brain", "neurons", "hallucination", "bộ não")):
        add("brain_glow", x=0.82, y=0.24)
    if has_kw(text, ("virus", "bacteria", "germs", "microscopic", "vi khuẩn", "virus")):
        add("germ_virus", x=0.20, y=0.34)
    if has_kw(text, ("genius", "eureka", "ý tưởng", "phát minh")):
        add("lightbulb_idea", x=0.78, y=0.20)
    if has_kw(text, ("clock", "midnight", "countdown", "đồng hồ", "nửa đêm")) and is_indoor:
        add("clock_hands", x=0.82, y=0.20, zone="wall")
    if has_kw(text, ("alarm", "siren", "red alert", "báo động", "khẩn cấp")) and is_indoor:
        add("alarm_beacon", x=0.20, y=0.15, zone="wall")
    if has_kw(text, ("stock market", "market crash", "chứng khoán")):
        add("stock_chart_down" if "crash" in text or "drop" in text else "stock_chart_up", x=0.80, y=0.26, zone="wall")
    if has_kw(text, ("stars", "milky way", "ngàn sao", "đêm sao")) and is_outdoor:
        add("meteor_shower", x=0.72, y=0.16)
    # Multi-topic universal triggers (v6)
    if has_kw(text, ("lungs", "lung", "oxygen", "breathe", "breath", "suffocate", "phổi", "oxy", "thở")):
        add("lungs_organ", x=0.20, y=0.28)
    if has_kw(text, ("stomach", "digestion", "gut", "dạ dày", "tiêu hóa")):
        add("stomach_organ", x=0.80, y=0.36)
    if has_kw(text, ("blood", "veins", "artery", "circulation", "máu", "mạch máu")):
        add("red_blood_cells", x=0.22, y=0.52)
    if has_kw(text, ("degrees", "temperature", "hypothermia", "fever", "nhiệt độ", "độ c", "sốt")):
        add("thermometer_hot_cold", x=0.16, y=0.30)
    if has_kw(text, ("water", "hydrate", "dehydrate", "drink", "nước uống", "khát")) and is_indoor and theme not in ("bathroom_mirror", "bathroom_bathtub"):
        add("water_bottle", x=0.78, y=0.62, zone="table")
    if has_kw(text, ("meat", "steak", "protein", "carnivore", "thịt", "bít tết")) and is_indoor:
        add("steak_meat", x=0.78, y=0.62, zone="table")
    if has_kw(text, ("sugar", "soda", "sweet", "đường", "nước ngọt")) and is_indoor:
        add("soda_sugar", x=0.24, y=0.62, zone="table")
    if has_kw(text, ("salad", "vegetable", "vegan", "fiber", "rau", "chất xơ")) and is_indoor:
        add("vegetable_salad", x=0.78, y=0.62, zone="table")
    # Fidelity Round 2: the preset sky painter already draws a sun for
    # these themes (day_sunny / golden_sunset) — a blazing_sun sprite
    # would be a SECOND sun. Gated out here; kept for volcano_lava
    # (red_emergency sky has no sun) and steampunk_city (storm_overcast
    # sky has no sun) — except a steampunk sunset cue, where the
    # shot-intent painter draws a golden sun from the intent mood.
    _sky_paints_sun = theme in ("city_street", "nature_park", "forest_jungle", "sky_clouds", "arctic_snow", "desert_heat", "ancient_ruins") or (
        theme == "steampunk_city" and has_kw(text, ("hoàng hôn", "sunset", "golden hour", "mặt trời lặn", "bình minh", "sunrise", "dawn"))
    )
    if has_kw(text, ("scorching sun", "blazing sun", "solar", "orbiting the sun", "mặt trời")) and is_outdoor and not _sky_paints_sun:
        add("blazing_sun", x=0.18, y=0.18, zone="sky")
    if has_kw(text, ("stardust", "vaporize", "atoms", "bụi sao", "tan biến")) and theme in ("outer_space", "science_lab", "dramatic_void"):
        add("stardust_cloud", x=0.50, y=0.44)
    if has_kw(text, ("pressure", "vacuum", "atm", "chân không")) and (is_indoor or theme in ("outer_space", "underwater_ocean", "dramatic_void")) and not has_kw(text, ("blood pressure", "huyết áp")):
        add("pressure_gauge", x=0.82, y=0.26)
    if has_kw(text, ("black hole", "singularity", "hố đen")):
        add("black_hole", x=0.76, y=0.22, zone="sky")
    if has_kw(text, ("satellite", "orbit", "vệ tinh", "quỹ đạo")):
        add("satellite_dish", x=0.24, y=0.20, zone="sky")
    if has_kw(text, ("radiation", "nuclear", "radioactive", "phóng xạ", "hạt nhân")):
        add("radiation_sign", x=0.82, y=0.22)
    if has_kw(text, ("shark", "cá mập")):
        add("shark_fin", x=0.76, y=0.74, zone="floor")
    if has_kw(text, ("snake", "venom", "rắn")):
        add("snake_venom", x=0.82, y=0.74, zone="floor")
    if has_kw(text, ("tornado", "cyclone", "lốc xoáy")):
        add("tornado_funnel", x=0.80, y=0.55, zone="floor")
    if has_kw(text, ("credit card", "debt", "loan", "thẻ tín dụng", "nợ")):
        add("credit_card", x=0.22, y=0.28)
    if has_kw(text, ("bank", "savings", "piggy", "tiết kiệm")):
        add("piggy_bank", x=0.78, y=0.65, zone="table")
    # Fidelity: bare "gold" is a colour adjective ("gold glow", "gold light")
    # and "vault" alone is a place — neither is a pile of gold bars. Only
    # explicit gold-object phrases summon the bars.
    if has_kw(text, ("gold bars", "gold bullion", "bullion", "gold coins", "thỏi vàng", "gold treasure", "pile of gold", "gold ingot")):
        add("gold_bars", x=0.78, y=0.65, zone="table")
    if has_kw(text, ("judge", "court", "law", "trial", "tòa án", "thẩm phán")):
        add("judge_gavel", x=0.78, y=0.30)
    if has_kw(text, ("prison", "arrest", "jail", "crime", "tù", "còng")):
        add("handcuffs_metal", x=0.22, y=0.30)
    if has_kw(text, ("phone", "screen", "social media", "tiktok", "điện thoại")):
        add("smartphone_notif", x=0.80, y=0.38)
    # QA Round 1: bare "mạng" matches "mạng nhện" (spiderweb) and put a
    # wifi icon in an arctic shot.
    if has_kw(text, ("wifi", "internet", "offline", "wi-fi", "mạng internet", "không dây")):
        add("wifi_signal", x=0.22, y=0.20)
    if has_kw(text, ("artificial intelligence", "ai ", "algorithm", "chip", "trí tuệ nhân tạo")):
        add("ai_processor", x=0.80, y=0.26)
    if has_kw(text, ("mirror", "reflection", "gương", "phản chiếu")) and is_indoor:
        add("cracked_mirror", x=0.82, y=0.34, zone="wall")
    if has_kw(text, ("candle", "ritual", "3am", "nến", "nửa đêm")) and is_indoor:
        add("candle_flicker", x=0.22, y=0.60, zone="table")
    # QA Round 1: bare "ma quái" (eerie) is an adjective for a light, not
    # a ghost entity; it put a ghost wisp in a desert pointing shot.
    if has_kw(text, ("ghost", "haunted", "spirit", "bóng ma")):
        add("ghost_wisp", x=0.78, y=0.34)
    if has_kw(text, ("chess", "strategy", "manipulat", "cờ vua", "chiến lược", "thao túng")):
        add("chess_knight", x=0.78, y=0.62, zone="table")
    if has_kw(text, ("mask", "fake", "hypocrite", "mặt nạ", "giả tạo")):
        add("mask_drama", x=0.22, y=0.24)
    # QA Round 1: "ancient"/"history" alone (an ancient ice city) used to
    # float a scroll into unrelated shots; require a scroll/map object.
    if has_kw(text, ("scroll", "cuộn giấy", "parchment", "bản đồ cổ", "ancient map", "ancient scroll")):
        add("ancient_scroll", x=0.22, y=0.28)
    # QA Round 1: bare "kiếm" false-matches "tìm kiếm" (to search); the
    # same trap parse_shot_intent already avoids.
    if has_kw(text, ("sword", "knight", "warrior", "battle", "thanh kiếm", "kiếm lửa", "chiến binh", "hiệp sĩ")):
        add("sword_crossed", x=0.80, y=0.36)
    if has_kw(text, ("treasure", "pirate", "loot", "kho báu", "châu báu")):
        add("treasure_chest", x=0.78, y=0.72, zone="floor")
    if has_kw(text, ("shield", "protect", "defense", "khiên", "bảo vệ")):
        add("shield_emblem", x=0.22, y=0.30)
    if has_kw(text, ("compass", "lost", "direction", "la bàn", "lạc đường")):
        add("compass_gold", x=0.82, y=0.24)
    if has_kw(text, ("office", "career", "boss", "salary", "công sở", "sếp", "lương")) and is_indoor:
        add("briefcase_work", x=0.20, y=0.74, zone="floor")
    if has_kw(text, ("contract", "sign", "agreement", "hợp đồng", "ký kết")):
        add("contract_stamp", x=0.78, y=0.36)
    if has_kw(text, ("school", "degree", "student", "university", "tốt nghiệp", "đại học", "học sinh")):
        add("graduation_cap", x=0.80, y=0.22)
    if has_kw(text, ("book", "study", "read", "knowledge", "sách", "kiến thức")) and is_indoor:
        add("book_stack", x=0.22, y=0.62, zone="table")
    if has_kw(text, ("news", "viral", "rumor", "broadcast", "tin nóng", "loa")):
        add("megaphone_news", x=0.22, y=0.24)
    if has_kw(text, ("movie", "film", "cinema", "director", "phim", "đạo diễn")):
        add("clapperboard_film", x=0.78, y=0.34)
    if has_kw(text, ("doctor", "clinic", "checkup", "bác sĩ", "khám bệnh")):
        add("stethoscope_med", x=0.22, y=0.34)
    if has_kw(text, ("repair", "mechanic", "engineer", "fix", "sửa chữa", "kỹ sư")):
        add("wrench_tool", x=0.80, y=0.36)
    if has_kw(text, ("delivery", "package", "shipping", "parcel", "giao hàng", "kiện hàng")):
        add("shipping_box", x=0.80, y=0.72, zone="floor")
    if has_kw(text, ("solar", "renewable", "clean energy", "năng lượng mặt trời")) and is_outdoor:
        add("solar_panel", x=0.78, y=0.72, zone="floor")
    # QA Round 3: bare "gravity" (incl. "mất trọng lực", "gravity glow"
    # in space bg descriptions) must NOT summon a magnet. Only real
    # magnet context fires: magnet / magnetic / attract / nam châm /
    # lực hút / hút sắt / hút kim loại.
    if has_kw(text, ("magnet", "magnetic", "attract", "nam châm", "lực hút", "hút sắt", "hút kim loại", "lodestone")):
        add("magnet_pull", x=0.22, y=0.30)
    # QA Round 3: an hourglass only when the scene actually names one.
    # (It used to ride the ancient_ruins theme defaults into every
    # castle shot.) Positive case kept: "đồng hồ cát" / hourglass.
    if has_kw(text, ("hourglass", "đồng hồ cát", "sand timer", "cát chảy", "hourglass sand")):
        add("hourglass_sand", x=0.82, y=0.66, zone="table", speed=0.7)
    if has_kw(text, ("bomb", "deadline", "disaster", "bom", "thảm họa")):
        add("comic_bomb", x=0.80, y=0.72, zone="floor")
    if has_kw(text, ("heartbreak", "breakup", "rejected", "tan vỡ", "chia tay")):
        add("broken_heart", x=0.80, y=0.24)
    # Fidelity: bare "like" is a simile ("falling like rain") — it must not
    # summon a Like icon. Only explicit like/subscribe calls do.
    if has_kw(text, ("subscribe", "lượt thích", "like and subscribe", "nhấn like", "like button")):
        add("thumbs_up", x=0.82, y=0.24)
    if has_kw(text, ("ghost ship", "pirate ship", "ship drifts", "ship sails", "battered ship", "ruined ship", "tàu ma", "con tàu")) and not has_kw(text, ("at the bow", "on deck", "on the deck", "boong tàu", "mũi tàu")):
        add("ghost_ship_sea", x=0.52, y=0.60, zone="floor")
    if has_kw(text, ("time vortex", "vòng xoáy thời gian", "xoáy thời gian", "portal", "wormhole", "whirlpool", "vortex", "vortexes", "cột nước xoáy")):
        add("portal_vortex", x=0.52, y=0.56)
    if has_kw(text, ("pterodactyl", "pteranodon", "thằn lằn bay")):
        add("pterodactyl_fly", x=0.62, y=0.34, zone="sky")
        add("pterodactyl_fly", unique_slot="pterodactyl_fly_2", x=0.30, y=0.42, zone="sky", flip_x=True, scale=0.75)
    if has_kw(text, ("herbivore", "sauropod", "brachiosaurus", "khủng long ăn cỏ", "giant beast", "colossal creature")):
        add("sauropod_dino", x=0.66, y=0.62, zone="floor")
    if has_kw(text, (
        "t-rex", "t rex", "trex", "tyrannosaur", "dinosaur", "dinosaurs", "khủng long", "bạo chúa",
        "clawed foot", "scaled foot", "giant foot", "colossal foot", "massive foot", "heavy foot",
        "thundering foot", "bàn chân móng nhọn", "bàn chân khổng lồ", "razor-sharp teeth", "razor sharp teeth",
        "apex predator", "hàm sắc nhọn", "raptor", "predator", "predators", "stalking", "stalk",
        "săn mồi", "rình rập", "mãnh thú",
    )) or (is_prehistoric_ep and has_kw(text, ("beast", "creature", "hunter", "chased", "truy đuổi"))):
        # Fidelity Round 2: on a RUN/tracking shot the full-size T-Rex
        # at x=0.66 stands THROUGH the actor. Pull it back and up as a
        # distant background animal instead of removing it.
        _running = (
            str(scene.get("stickman_anim") or "").lower() in ("run_fast", "run", "sprint", "run_away", "flee")
            or str(scene.get("shot_type") or "").lower() == "tracking"
            or has_kw(text, ("chạy trốn", "chạy", "running", "fleeing", "sprinting"))
        )
        if _running:
            add("trex_dinosaur", x=0.82, y=0.46, zone="floor", size_mult=0.5)
        else:
            add("trex_dinosaur", x=0.66, y=0.62, zone="floor")
    if has_kw(text, ("fern", "ferns", "dương xỉ", "prehistoric", "tiền sử", "foliage", "bụi rậm", "thung lũng", "nguyên thủy")) or is_prehistoric_ep:
        add("prehistoric_fern", x=0.16, y=0.74, zone="floor")
        if is_prehistoric_ep and len(selected) < 3:
            add("prehistoric_fern", unique_slot="prehistoric_fern_2", x=0.84, y=0.75, zone="floor", flip_x=True, scale=0.85)
    # QA Round 1: "dead" as an adjective for dead neon signs / dead
    # batteries used to float a skull into city shots.
    if has_kw(text, ("corpse", "fatal", "tử vong", "xác chết", "dead body", "đầu lâu", "chết chóc")):
        add("skull_danger", x=0.18, y=0.22)
    if has_kw(text, ("bed", "mattress", "sleep", "giường")) and theme != "bedroom_night":
        add("bed_floating", x=0.24, y=0.72, zone="floor")
    if has_kw(text, ("teleport", "teleported", "portal", "dịch chuyển")):
        add("portal_vortex", x=0.78, y=0.38, zone="free", speed=1.2)

    # 2. Rush hour / traffic density on road themes
    if is_road and any(k in text for k in ("traffic", "rush", "commuter", "honk", "five hundred", "cars", "jam", "kẹt xe", "giao thông")):
        c1 = CAR_COLORS[seed % len(CAR_COLORS)]
        c2 = CAR_COLORS[(seed + 3) % len(CAR_COLORS)]
        c3 = CAR_COLORS[(seed + 5) % len(CAR_COLORS)]
        add("car_yellow", unique_slot="car_inner_1", x=0.16, y=0.800, zone="road_inner", motion="drive_ltr", speed=1.15, color_variant=c1, size_mult=0.92)
        add("bus_city", unique_slot="bus_inner", x=0.68, y=0.794, zone="road_inner", motion="drive_ltr", speed=0.88, color_variant=c2, size_mult=0.90)
        add("car_teal", unique_slot="car_outer_1", x=0.84, y=0.868, zone="road_outer", motion="drive_rtl", speed=1.25, color_variant=c3, size_mult=1.08)
        add("delivery_scooter", unique_slot="scooter_outer", x=0.34, y=0.882, zone="road_outer", motion="drive_rtl", speed=1.40, size_mult=1.05)

    # 3. Ambient theme defaults (strictly obeying Anchor Slots)
    c_a = CAR_COLORS[seed % len(CAR_COLORS)]
    c_b = CAR_COLORS[(seed + 2) % len(CAR_COLORS)]
    theme_defaults = {
        "city_street": [
            ("cloud_fluffy", {"x": 0.22, "y": 0.12, "zone": "sky", "speed": 0.7}),
            ("car_yellow", {"x": 0.20, "y": 0.802, "zone": "road_inner", "motion": "drive_ltr", "speed": 1.0, "color_variant": c_a, "size_mult": 0.92}),
            ("car_teal", {"x": 0.82, "y": 0.866, "zone": "road_outer", "motion": "drive_rtl", "speed": 0.95, "color_variant": c_b, "size_mult": 1.08}),
        ],
        "cyberpunk_alley": [
            ("drone_hover", {"x": 0.76, "y": 0.22, "zone": "sky", "speed": 0.9}),
            ("hologram_panel", {"x": 0.20, "y": 0.34, "zone": "wall", "speed": 1.0}),
            ("car_sport", {"x": 0.24, "y": 0.865, "zone": "road_outer", "motion": "drive_ltr", "speed": 1.3, "color_variant": "#22d3ee", "size_mult": 1.05}),
        ],
        "rooftop_skyline": [
            ("cloud_fluffy", {"x": 0.24, "y": 0.14, "zone": "sky", "speed": 0.6}),
            ("helicopter_far", {"x": 0.78, "y": 0.22, "zone": "sky", "speed": 0.9}),
        ],
        "bedroom_night": [
            ("clock_hands", {"x": 0.22, "y": 0.20, "zone": "wall", "speed": 0.5}),
        ],
        "living_room": [
            ("clock_hands", {"x": 0.80, "y": 0.18, "zone": "wall", "speed": 0.6}),
        ],
        "inside_brain": [],
        "bloodstream": [
            ("red_blood_cells", {"x": 0.24, "y": 0.46, "zone": "free", "speed": 1.05}),
        ],
        "stomach_interior": [
            ("sea_bubbles", {"x": 0.36, "y": 0.72, "zone": "free", "speed": 0.8}),
        ],
        "lungs_airway": [
            ("lab_bubbles", {"x": 0.50, "y": 0.46, "zone": "free", "speed": 0.7}),
        ],
        "cellular_micro": [],
        "kitchen_fridge": [
            ("coffee_steam", {"x": 0.24, "y": 0.61, "zone": "table", "speed": 0.9}),
            ("clock_hands", {"x": 0.16, "y": 0.17, "zone": "wall", "speed": 0.4}),
        ],
        "dining_room": [
            ("ceiling_fan", {"x": 0.50, "y": 0.08, "zone": "sky", "speed": 0.75}),
            ("coffee_steam", {"x": 0.70, "y": 0.61, "zone": "table", "speed": 0.8}),
        ],
        "sky_clouds": [
            ("cloud_fluffy", {"x": 0.20, "y": 0.18, "zone": "sky", "speed": 1.0}),
            ("airplane_far", {"x": 0.78, "y": 0.28, "zone": "sky", "speed": 0.9}),
            ("bird_flock", {"x": 0.65, "y": 0.15, "zone": "sky", "speed": 0.8}),
        ],
        "outer_space": [
            ("planet_ringed", {"x": 0.80, "y": 0.20, "zone": "sky", "speed": 0.8}),
            ("asteroid_rock", {"x": 0.22, "y": 0.34, "zone": "free", "speed": 0.7}),
            ("satellite_dish", {"x": 0.76, "y": 0.44, "zone": "sky", "speed": 0.75}),
        ],
        "work_office": [
            ("clock_hands", {"x": 0.82, "y": 0.18, "zone": "wall", "speed": 0.9}),
            ("coffee_steam", {"x": 0.72, "y": 0.61, "zone": "table", "speed": 0.8}),
        ],
        "science_lab": [
            ("lab_bubbles", {"x": 0.16, "y": 0.62, "zone": "table", "speed": 1.1}),
            ("atom_orbit", {"x": 0.82, "y": 0.24, "zone": "free", "speed": 1.0}),
        ],
        "hospital_room": [
            ("ecg_wave_pulse", {"x": 0.82, "y": 0.52, "zone": "wall", "speed": 1.1}),
            ("clock_hands", {"x": 0.16, "y": 0.16, "zone": "wall", "speed": 0.5}),
        ],
        "school_classroom": [
            ("clock_hands", {"x": 0.85, "y": 0.13, "zone": "wall", "speed": 0.8}),
            ("apple_fresh", {"x": 0.78, "y": 0.65, "zone": "table", "speed": 0.7}),
        ],
        "bathroom_mirror": [],
        "bathroom_bathtub": [
            ("soap_bubbles", {"x": 0.24, "y": 0.50, "speed": 0.8}),
            ("rubber_duck", {"x": 0.70, "y": 0.73, "zone": "floor", "speed": 0.7}),
        ],
        "swimming_pool": [
            ("soap_bubbles", {"x": 0.78, "y": 0.45, "speed": 0.8}),
            ("cloud_fluffy", {"x": 0.22, "y": 0.14, "zone": "sky", "speed": 0.6}),
        ],
        "flooded_room": [
            ("sea_bubbles", {"x": 0.24, "y": 0.62, "speed": 0.8}),
        ],
        "elevator_cabin": [
            ("alarm_beacon", {"x": 0.20, "y": 0.14, "zone": "wall", "speed": 0.9}),
        ],
        "nature_park": [
            ("cloud_fluffy", {"x": 0.24, "y": 0.14, "zone": "sky", "speed": 0.75}),
            ("bird_flock", {"x": 0.74, "y": 0.20, "zone": "sky", "speed": 0.85}),
            ("cherry_blossom" if seed % 2 == 0 else "autumn_leaves", {"x": 0.48, "y": 0.36, "zone": "free", "speed": 0.6}),
        ],
        "supermarket_pizza": [
            ("pizza_slice", {"x": 0.76, "y": 0.62, "zone": "table", "speed": 0.8}),
            ("cash_bills", {"x": 0.20, "y": 0.24, "zone": "free", "speed": 0.7}),
        ],
        "desert_heat": [
            # Fidelity Round 2: no sun_rays — the golden_sunset sky
            # painter already draws a sun; the sprite was a second sun.
            ("cracked_earth", {"x": 0.82, "y": 0.75, "zone": "floor", "speed": 0.6}),
        ],
        "underground_bunker": [
            ("alarm_beacon", {"x": 0.20, "y": 0.14, "zone": "wall", "speed": 1.2}),
            ("ceiling_fan", {"x": 0.80, "y": 0.12, "zone": "sky", "speed": 0.9}),
        ],
        "underwater_ocean": [
            ("fish_school", {"x": 0.24, "y": 0.36, "zone": "free", "speed": 0.9}),
            ("sea_bubbles", {"x": 0.82, "y": 0.56, "zone": "free", "speed": 0.9}),
            ("submarine_periscope", {"x": 0.76, "y": 0.24, "zone": "free", "speed": 0.6}),
        ],
        "volcano_lava": [
            ("lava_sparks", {"x": 0.50, "y": 0.68, "zone": "floor", "speed": 1.1}),
            # Stream C (fix-6): NO cloud_storm default. The storm-cloud
            # sprite carries its own bolt, and as a theme default it
            # put a bolt in nearly every volcano shot (F2) whose text
            # never names lightning. The keyword trigger above still
            # adds it when the shot itself names a thunderstorm.
        ],
        "arctic_snow": [
            ("snowflakes", {"x": 0.45, "y": 0.30, "zone": "free", "speed": 0.8}),
            ("aurora_ribbon", {"x": 0.50, "y": 0.15, "zone": "sky", "speed": 0.6}),
        ],
        "ancient_ruins": [
            # Fidelity Round 2: no sun_rays — the day_sunny sky painter
            # already draws a sun; the sprite was a second sun.
        ],
        "steampunk_city": [
            # Fidelity Round 2: fog + steam only — NO modern cars, NO
            # glass-skyline ambience. The clock tower / gears / pipes
            # live in the steampunk preset painter itself.
            ("cloud_fluffy", {"x": 0.24, "y": 0.12, "zone": "sky", "speed": 0.5}),
            ("coffee_steam", {"x": 0.20, "y": 0.55, "zone": "free", "speed": 0.8}),
        ],
        "gym_fitness": [
            ("clock_hands", {"x": 0.84, "y": 0.16, "zone": "wall", "speed": 0.9}),
            ("dumbbell_float", {"x": 0.20, "y": 0.66, "zone": "floor", "speed": 0.8}),
        ],
        "subway_train": [
            ("alarm_beacon", {"x": 0.16, "y": 0.14, "zone": "wall", "speed": 0.8}),
            ("chat_notif_pop", {"x": 0.80, "y": 0.28, "zone": "free", "speed": 0.7}),
        ],
        "dramatic_void": [
            ("atom_orbit", {"x": 0.20, "y": 0.26, "zone": "free", "speed": 0.7}),
            ("lightbulb_idea", {"x": 0.82, "y": 0.24, "zone": "free", "speed": 0.9}),
        ],
        "human_body_inside": [
            ("red_blood_cells", {"x": 0.24, "y": 0.46, "zone": "free", "speed": 0.95}),
            ("germ_virus", {"x": 0.80, "y": 0.32, "zone": "free", "speed": 0.8}),
        ],
        "forest_jungle": [
            ("prehistoric_fern", {"x": 0.16, "y": 0.74, "zone": "floor", "speed": 0.8}),
            # Stream C (fix-6): NO pterodactyl default. As a theme
            # default it flew in nearly every prehistoric shot (F4)
            # whose text never mentions it. The keyword trigger below
            # still adds it when the shot itself names a pterodactyl.
        ] if is_prehistoric_ep else [
            ("mosquito_bug", {"x": 0.22, "y": 0.36, "zone": "free", "speed": 0.9}),
            ("campfire_pit", {"x": 0.82, "y": 0.74, "zone": "floor", "speed": 1.0}),
        ],
        "bank_vault": [
            ("gold_bars", {"x": 0.80, "y": 0.66, "zone": "table", "speed": 0.7}),
            ("cash_bills", {"x": 0.20, "y": 0.26, "zone": "free", "speed": 0.8}),
        ],
        "courtroom_trial": [
            ("judge_gavel", {"x": 0.80, "y": 0.28, "zone": "free", "speed": 0.7}),
            ("handcuffs_metal", {"x": 0.20, "y": 0.34, "zone": "free", "speed": 0.6}),
        ],
        "airplane_cabin": [
            ("cloud_fluffy", {"x": 0.22, "y": 0.22, "zone": "sky", "speed": 0.7}),
            ("pressure_gauge", {"x": 0.82, "y": 0.24, "zone": "free", "speed": 0.8}),
        ],
        "server_datacenter": [
            ("ai_processor", {"x": 0.80, "y": 0.26, "zone": "free", "speed": 0.9}),
            ("hologram_panel", {"x": 0.20, "y": 0.32, "zone": "wall", "speed": 0.9}),
        ],
    }

    # Stream C (fix-6): a submarine is an *object*, not ambience.
    # The old wide-shot exception put one in every wide underwater
    # establishing shot (F1 S01/S08/S10) whose text never mentions a
    # submarine. Keep it only when the shot itself names one.
    if theme == "underwater_ocean":
        _sub_wanted = has_kw(text, ("submarine", "tàu ngầm", "periscope", "kính tiềm vọng", "tàu lặn", "u-boat"))
        if not _sub_wanted:
            theme_defaults["underwater_ocean"] = [e for e in theme_defaults["underwater_ocean"] if e[0] != "submarine_periscope"]

    for asset_id, opts in theme_defaults.get(theme, []):
        add(asset_id, channel="ambient", **opts)

    return selected


# ── Phase 6: single asset merge head ─────────────────────────────────────
# One function owns how animated assets reach the render path. Every caller
# (assign_episode_assets, the vector-bg batch, the asset-match endpoint)
# must go through merge_render_assets so LLM-suggested, inferred, focal
# and theme-default assets are deduplicated once, by asset id AND by
# semantic slot, capped by framing, with the shot-intent hero first.

_HERO_PROP_TO_ASSET = {
    "ghost_ship": "ghost_ship_sea",
    "treasure_chest": "treasure_chest",
    "skull_island": "skull_danger",
    "torn_map": "ancient_scroll",
    "bone_hand_lock": "padlock_security",
    "sand_dust": "gold_coins",
}

_SUBJECT_AMBIENT_TOKENS = {
    "face": {"ghost", "captain", "ship", "storm", "cloud", "fog", "skull", "sea"},
    "eyes": {"skull", "stone", "curse", "ghost", "storm", "fog", "dark"},
    "map": {"map", "scroll", "compass", "parchment", "paper", "ink", "skull"},
    "ship": {"ghost", "storm", "cloud", "rain", "lightning", "ship", "sea", "wave", "fog", "sail"},
    "chest": {"gold", "coin", "treasure", "chest", "gem", "crown", "jewel"},
    "island": {"lightning", "storm", "cloud", "sea", "palm", "bird", "skull", "fog", "wave"},
    "trap": {"skull", "stone", "fire", "spike", "trap", "bone"},
    "hand": {"lock", "padlock", "skull", "bone", "gold", "key", "chain"},
    "dust": {"sand", "dust", "gold", "coin", "wind", "hourglass"},
    "stone": {"skull", "stone", "crystal", "fire", "ghost"},
    # Fidelity Round 2: relevance tokens for the new subjects, so
    # ambient assets on hero shots stay on-subject.
    "whale": {"whale", "sea", "fish", "bubble", "wave", "water"},
    "airship": {"airship", "balloon", "cloud", "sky", "steam", "gear", "clock"},
    "golem": {"lava", "fire", "rock", "flame", "ember", "smoke"},
    "dome": {"dome", "sea", "bubble", "fish", "city"},
    "floating_island": {"island", "cloud", "sky", "bird"},
    "nest": {"egg", "nest", "fern", "leaf", "dino"},
    "egg": {"egg", "nest", "fern", "leaf", "dino"},
    "pearl": {"pearl", "shell", "sea", "gem", "bubble"},
    "jewel": {"jewel", "gem", "crystal", "clock", "gear"},
    "robot": {"robot", "gear", "clock", "steam", "brass"},
    "crystal": {"crystal", "gem", "jewel", "fire", "flame", "ember"},
}

_THEME_AMBIENT_TOKENS = {
    "nature_park": {"cloud", "bird", "sky", "sea", "storm", "leaf", "blossom", "wave", "fog"},
    "underwater_ocean": {"fish", "bubble", "sea", "wave"},
    "dramatic_void": {"atom", "lightbulb", "star"},
    "city_street": {"cloud", "car", "bus"},
    "steampunk_city": {"steam", "gear", "clock", "pipe", "smoke", "fog", "cloud"},
    "forest_jungle": {"fern", "leaf", "bird", "cloud", "dino"},
    "sky_clouds": {"cloud", "bird", "sky"},
    "volcano_lava": {"lava", "fire", "flame", "ember", "smoke", "storm", "cloud"},
}


def _asset_tokens(item: dict) -> set[str]:
    """English keyword tokens for relevance matching.

    The asset *id* is the English vocabulary (cloud_fluffy, bird_flock);
    catalog labels are Vietnamese, so label words are only used when they
    yield whole ASCII words of length >= 3 — diacritic fragments must not
    become tokens.
    """
    meta = VECTOR_ASSET_CATALOG.get(str(item.get("asset") or ""), {})
    tokens = set(str(item.get("asset") or "").lower().split("_")) - {""}
    tokens.add(str(meta.get("cat") or "").lower())
    tokens |= set(re.findall(r"[a-z]{3,}", str(meta.get("label") or "").lower()))
    return tokens - {""}


def _semantic_slot_key(item: dict) -> Optional[tuple]:
    """(zone, x-band, y-band) when the item is explicitly placed, else None."""
    zone = str(item.get("zone") or "")
    if not zone or item.get("x") is None or item.get("y") is None:
        return None
    try:
        return (zone, int(float(item["x"]) // 0.25), int(float(item["y"]) // 0.25))
    except (TypeError, ValueError):
        return None


def merge_render_assets(
    scene: dict,
    explicit: Optional[list] = None,
    inferred: Optional[list] = None,
    focal_props: Optional[list] = None,
    theme_defaults: Optional[list] = None,
    prev_ambient: Optional[set] = None,
) -> list[dict]:
    """Merge every asset source for one scene into the single render list.

    Priority: shot-intent hero (never dropped) > explicit LLM list >
    inferred > theme defaults. Duplicates are removed by asset id and by
    semantic slot; focal props only participate as dedup tokens (they are
    drawn separately by the world-recipe compiler). With a shot intent,
    framing caps the list (closeup/macro: hero only, 0 ambient; otherwise
    3) and ambient items must share a keyword with the subject/theme.
    Dropped items are recorded in ``scene["_dropped_assets"]``.
    """
    theme = str(scene.get("world_theme") or "city_street").lower()
    intent = scene.get("shot_intent") if isinstance(scene.get("shot_intent"), dict) else {}
    framing = str(intent.get("framing") or "")
    subject = str(intent.get("subject") or "general")
    hero_prop = str(intent.get("hero_prop") or "")
    cap = 1 if framing in ("closeup", "macro") else 3

    dropped: list[dict] = []

    def _record(asset_id: str, reason: str) -> None:
        dropped.append({"keyword": asset_id, "mapped_to": None, "reason": reason})

    # R5-E: prop:none / gfx:none from a camera plan suppresses the
    # whole merged list (hero included — a hero asset is a GFX
    # overlay). Drops were already recorded at apply time by
    # apply_camera_plan_to_scenes; writing scene state here would
    # mutate the input during rendering (phase8 no-mutation pin).
    # Golden #3 (a GFX overlay pasted over the shot): no GFX/overlay
    # field exists to check (R5-C) — this suppression branch IS the
    # enforcement. The round-6 composer must record the source of
    # every overlay it pastes; insertion point (proposed name, does
    # not exist yet): record_overlay_source(...) in the composer.
    # Do not invent an overlay field here.
    if scene.get("_plan_no_props") or scene.get("_plan_no_gfx"):
        return []

    # Focal-prop dedup tokens: normalized query + the slot zone it occupies.
    focal_tokens: set[str] = set()
    focal_slots: set[str] = set()
    for fp in (focal_props or []):
        if not isinstance(fp, dict):
            continue
        q = str(fp.get("query") or "").strip().lower().replace(" ", "_")
        if q:
            focal_tokens.add(q)
        slot = str(fp.get("slot") or "")
        if "floor" in slot:
            focal_slots.add("floor")
        elif "wall" in slot:
            focal_slots.add("wall")
        elif "ceiling" in slot or "top_center" in slot:
            focal_slots.add("sky")

    merged: list[dict] = []
    seen_ids: set[str] = set()
    seen_slots: set[tuple] = set()

    def _try_add(item: dict, *, is_hero: bool = False, is_explicit: bool = False) -> bool:
        aid = str(item.get("asset") or "")
        if not aid or aid in seen_ids:
            if aid:
                _record(aid, "asset_merge_duplicate_id")
            return False
        skey = _semantic_slot_key(item)
        if skey is not None and skey in seen_slots:
            _record(aid, "asset_merge_duplicate_slot")
            return False
        merged.append(item)
        seen_ids.add(aid)
        if skey is not None:
            seen_slots.add(skey)
        return True

    # 1. Hero asset first — always kept, never capped away.
    hero_aid = _HERO_PROP_TO_ASSET.get(hero_prop)
    if hero_aid and hero_aid in VECTOR_ASSET_CATALOG and is_asset_allowed_for_theme(hero_aid, theme, scene):
        meta = VECTOR_ASSET_CATALOG[hero_aid]
        zone = str(meta.get("zone") or "free")
        shot = str(scene.get("shot_type") or "")
        hx = 0.24 if shot == "rule_thirds_left" else (0.76 if shot == "rule_thirds_right" else 0.5)
        hy = {"floor": 0.72, "sky": 0.25, "wall": 0.30, "table": 0.62}.get(zone, 0.5)
        hero_item = _make_item(hero_aid, x=hx, y=hy, zone=zone,
                               size_mult=2.0 if framing in ("closeup", "macro") else 1.6)
        hero_item["hero"] = True
        _try_add(hero_item, is_hero=True)

    # 2-4. Explicit, inferred, theme defaults — in priority order.
    allowed_tokens: Optional[set[str]] = None
    if subject in _SUBJECT_AMBIENT_TOKENS:
        allowed_tokens = set(_SUBJECT_AMBIENT_TOKENS[subject])
        allowed_tokens |= _THEME_AMBIENT_TOKENS.get(theme, set())
        if str(intent.get("mood") or "") in ("storm", "fog"):
            allowed_tokens |= {"storm", "cloud", "rain", "lightning", "fog", "wave", "sea"}

    prev_dropped: list[dict] = []
    for source, is_explicit in ((explicit, True), (inferred, False), (theme_defaults, False)):
        for raw in (source or []):
            if not isinstance(raw, dict) or not raw.get("asset"):
                continue
            item = dict(raw)
            aid = str(item["asset"])
            if aid in seen_ids:
                _record(aid, "asset_merge_duplicate_id")
                continue
            # Stream C (until-done): the single pool runs on EVERY
            # source, including the explicit LLM list — an earlier
            # stage storing a mosquito, a campfire or an unevidenced
            # bolt in the list is not a licence to draw it. The
            # "render" channel applies the spatial/bolt/celestial
            # rules plus the discrete-ambient evidence rule; theme
            # defaults additionally use the stricter "ambient"
            # channel. Drops are recorded, never silent.
            _channel = "ambient" if source is theme_defaults else "render"
            _ok, _reason = pool_decision(scene, aid, _channel)
            if not _ok:
                _record(aid, _reason)
                continue
            if not is_explicit:
                if aid in focal_tokens:
                    _record(aid, "asset_merge_duplicate_focal_prop")
                    continue
                if prev_ambient and aid in prev_ambient and merged:
                    prev_dropped.append(item)
                    _record(aid, "asset_merge_prev_shot_repeat")
                    continue
            if allowed_tokens is not None and aid not in seen_ids:
                # Ambient relevance: keep only items sharing a keyword with
                # the subject/theme. Explicit LLM items are exempt — the
                # author already matched them to the narration.
                if not is_explicit and not (_asset_tokens(item) & allowed_tokens):
                    _record(aid, "asset_merge_irrelevant")
                    continue
            if len(merged) >= cap:
                _record(aid, "asset_merge_cap")
                continue
            _try_add(item, is_explicit=is_explicit)

    # Anti-repeat fallback (mirrors the old assign_episode_assets): if the
    # previous shot's repeats emptied the list, keep the first inferred item.
    if not merged and prev_dropped:
        merged.append(prev_dropped[0])

    if dropped:
        existing = scene.get("_dropped_assets")
        if not isinstance(existing, list):
            existing = []
            scene["_dropped_assets"] = existing
        seen_reasons = {(str(d.get("keyword")), str(d.get("reason"))) for d in existing if isinstance(d, dict)}
        for d in dropped:
            if (d["keyword"], d["reason"]) not in seen_reasons:
                existing.append(d)
                seen_reasons.add((d["keyword"], d["reason"]))
    return merged


def assign_episode_assets(scenes: list[dict]) -> list[dict]:
    """
    Cross-Shot Anti-Repeat Asset Director:
    Ensures consecutive shots don't show the exact same ambient fallback props in the same spot,
    while preserving explicit narration-matched assets and strict theme whitelists.

    Phase 6: this function is now a thin wrapper over the single merge
    head :func:`merge_render_assets` — the union, anti-repeat, cap and
    hero-first rules live there, so every render path merges identically.
    """
    prev_ambient: set[str] = set()
    for sc in scenes:
        th = str(sc.get("world_theme") or "city_street").lower()
        items = [it for it in infer_animated_assets(sc) if is_asset_allowed_for_theme(it.get("asset", ""), th, sc)]
        existing = sc.get("animated_assets")
        explicit = list(existing) if isinstance(existing, list) else []
        recipe = sc.get("world_recipe")
        focal = list(recipe.get("focal_props") or []) if isinstance(recipe, dict) else []
        sc["animated_assets"] = merge_render_assets(
            sc, explicit=explicit, inferred=items, focal_props=focal, prev_ambient=prev_ambient,
        )
        prev_ambient = {it.get("asset") for it in sc["animated_assets"] if it.get("asset")}
    return scenes
