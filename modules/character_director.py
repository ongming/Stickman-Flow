"""
character_director.py — Gemini Compositional 2D Vector Blueprint + Modular Part Rig Assembler.
Workflow:
  1. Gemini (_call_llm) analyzes any user prompt (e.g. "con bò", "con bọ cạp", "con voi", "rồng châu á")
     and produces:
       a) `vector_description`: detailed Vietnamese compositional breakdown (body shape, 4-corner legs,
          muzzle/face, horns/ears, tail, wings, and Front / Side / Back perspective rules).
       b) `rig_spec`: structured JSON blueprint of exact modular 2D vector geometry primitives.
  2. `_build_compositional_rig_svg(rig_spec, c1, c2, facing)` dynamically assembles those parts
     into crisp cel-shaded 512x512 2D Vector SVGs for all 5 angles:
       front, side_right, side_left, back_ots, silhouette.
  3. Bounded LRU PNG cache + disk SVG cache ensure 60fps Canvas & PIL/FFmpeg MP4 parity.
"""

from collections import OrderedDict
import hashlib
import io
import json
import math
import os
from pathlib import Path
import re
import threading
from typing import Optional

from PIL import Image
import resvg_py

INK = "#141724"
CHAR_SVG_CACHE_DIR = Path(__file__).resolve().parent.parent / "assets" / "char_svg_cache"

# Preset Rig Specs (used as defaults and offline semantic fallbacks)
PRESET_RIG_SPECS = {
    "cow": {
        "archetype": "animal", "label": "Bò Sữa / Bò Tót",
        "body_color": "#f8fafc", "accent_color": "#1e293b", "aura_fx": "none",
        "rig_spec": {"body_shape": "oval_horizontal", "body_pattern": "cow_spots", "limb_layout": "quadruped_4", "foot_style": "hoof", "front_pincers": False, "head_shape": "round", "head_mount": "neck", "eye_style": "cute", "surface_detail": "smooth_cel", "collar_accessory": "cow_bell", "muzzle": "cow_broad", "horns_ears": "cow_horns", "wings": "none", "tail": "cow_tuft"},
    },
    "elephant": {
        "archetype": "animal", "label": "Voi Khổng Lồ",
        "body_color": "#94a3b8", "accent_color": "#e2e8f0", "aura_fx": "none",
        "rig_spec": {"body_shape": "oval_horizontal", "body_pattern": "belly", "limb_layout": "quadruped_4", "foot_style": "pillar", "front_pincers": False, "head_shape": "round", "head_mount": "neck", "eye_style": "cute", "surface_detail": "smooth_cel", "collar_accessory": "none", "muzzle": "trunk", "horns_ears": "giant_ears", "wings": "none", "tail": "cow_tuft"},
    },
    "pig": {
        "archetype": "animal", "label": "Heo Tròn",
        "body_color": "#f9a8d4", "accent_color": "#f472b6", "aura_fx": "none",
        "rig_spec": {"body_shape": "round", "body_pattern": "none", "limb_layout": "quadruped_4", "foot_style": "hoof", "front_pincers": False, "head_shape": "round", "head_mount": "neck", "eye_style": "cute", "surface_detail": "smooth_cel", "collar_accessory": "none", "muzzle": "cow_broad", "horns_ears": "pointed_ears", "wings": "none", "tail": "stub"},
    },
    "horse": {
        "archetype": "animal", "label": "Ngựa Chiến",
        "body_color": "#92400e", "accent_color": "#fef3c7", "aura_fx": "none",
        "rig_spec": {"body_shape": "oval_horizontal", "body_pattern": "none", "limb_layout": "quadruped_4", "foot_style": "hoof", "front_pincers": False, "head_shape": "oval", "head_mount": "neck", "eye_style": "normal", "surface_detail": "smooth_cel", "collar_accessory": "none", "muzzle": "canine_snout", "horns_ears": "pointed_ears", "wings": "none", "tail": "bushy"},
    },
    "unicorn": {
        "archetype": "mythical", "label": "Kỳ Lân Thần Thoại",
        "body_color": "#f8fafc", "accent_color": "#ec4899", "aura_fx": "holy",
        "rig_spec": {"body_shape": "oval_horizontal", "body_pattern": "belly", "limb_layout": "quadruped_4", "foot_style": "hoof", "front_pincers": False, "head_shape": "oval", "head_mount": "neck", "eye_style": "cute", "surface_detail": "smooth_cel", "collar_accessory": "gold_torc", "muzzle": "canine_snout", "horns_ears": "unicorn_horn", "wings": "feathered", "tail": "bushy"},
    },
    "scorpion": {
        "archetype": "beast", "label": "Bọ Cạp Chiến",
        "body_color": "#b91c1c", "accent_color": "#facc15", "aura_fx": "fire",
        "rig_spec": {"body_shape": "segmented", "body_pattern": "scales", "limb_layout": "arthropod_8", "foot_style": "claw", "front_pincers": True, "head_shape": "angular", "head_mount": "integrated_shell", "eye_style": "fierce", "surface_detail": "carapace_plates", "collar_accessory": "none", "muzzle": "fangs", "horns_ears": "none", "wings": "none", "tail": "scorpion_stinger"},
    },
    "spider": {
        "archetype": "beast", "label": "Nhện Độc",
        "body_color": "#1e293b", "accent_color": "#ef4444", "aura_fx": "shadow",
        "rig_spec": {"body_shape": "round", "body_pattern": "spots", "limb_layout": "arthropod_8", "foot_style": "claw", "front_pincers": False, "head_shape": "round", "head_mount": "integrated_shell", "eye_style": "compound", "surface_detail": "carapace_plates", "collar_accessory": "none", "muzzle": "fangs", "horns_ears": "none", "wings": "none", "tail": "none"},
    },
    "crab": {
        "archetype": "animal", "label": "Cua Biển",
        "body_color": "#ef4444", "accent_color": "#fca5a5", "aura_fx": "none",
        "rig_spec": {"body_shape": "oval_horizontal", "body_pattern": "shell", "limb_layout": "arthropod_6", "foot_style": "claw", "front_pincers": True, "head_shape": "round", "head_mount": "integrated_shell", "eye_style": "eyestalks", "surface_detail": "carapace_plates", "collar_accessory": "none", "muzzle": "none", "horns_ears": "none", "wings": "none", "tail": "none"},
    },
    "turtle": {
        "archetype": "animal", "label": "Rùa Chiến",
        "body_color": "#15803d", "accent_color": "#eab308", "aura_fx": "none",
        "rig_spec": {"body_shape": "oval_horizontal", "body_pattern": "shell", "limb_layout": "quadruped_4", "foot_style": "paw", "front_pincers": False, "head_shape": "round", "head_mount": "neck", "eye_style": "cute", "surface_detail": "carapace_plates", "collar_accessory": "none", "muzzle": "beak", "horns_ears": "none", "wings": "none", "tail": "stub"},
    },
    "dinosaur": {
        "archetype": "beast", "label": "Khủng Long Bạo Chúa",
        "body_color": "#16a34a", "accent_color": "#fde047", "aura_fx": "none",
        "rig_spec": {"body_shape": "oval_vertical", "body_pattern": "belly", "limb_layout": "biped_2", "foot_style": "claw", "front_pincers": False, "head_shape": "angular", "head_mount": "neck", "eye_style": "fierce", "surface_detail": "dragon_scales", "collar_accessory": "none", "muzzle": "fangs", "horns_ears": "crest", "wings": "none", "tail": "dragon_tuft"},
    },
    "duck": {
        "archetype": "animal", "label": "Vịt Vàng",
        "body_color": "#facc15", "accent_color": "#f97316", "aura_fx": "none",
        "rig_spec": {"body_shape": "avian", "body_pattern": "belly", "limb_layout": "biped_2", "foot_style": "webbed", "front_pincers": False, "has_arms": False, "head_color": "#facc15", "tail_color": "#facc15", "limb_color": "#f97316", "head_shape": "round", "head_mount": "neck", "eye_style": "cute", "surface_detail": "feather_layers", "collar_accessory": "none", "muzzle": "beak", "horns_ears": "crest", "wings": "feathered", "tail": "plume"},
    },
    "frog": {
        "archetype": "animal", "label": "Ếch Xanh",
        "body_color": "#22c55e", "accent_color": "#bef264", "aura_fx": "none",
        "rig_spec": {"body_shape": "round", "body_pattern": "belly", "limb_layout": "quadruped_4", "foot_style": "webbed", "front_pincers": False, "head_shape": "round", "head_mount": "integrated_shell", "eye_style": "eyestalks", "surface_detail": "smooth_cel", "collar_accessory": "none", "muzzle": "none", "horns_ears": "none", "wings": "none", "tail": "none"},
    },
    "bee": {
        "archetype": "animal", "label": "Ong Mật",
        "body_color": "#facc15", "accent_color": "#18181b", "aura_fx": "none",
        "rig_spec": {"body_shape": "oval_horizontal", "body_pattern": "tiger_stripes", "limb_layout": "arthropod_6", "foot_style": "claw", "front_pincers": False, "head_shape": "round", "head_mount": "neck", "eye_style": "compound", "surface_detail": "smooth_cel", "collar_accessory": "none", "muzzle": "none", "horns_ears": "pointed_ears", "wings": "insect", "tail": "spade"},
    },
    "wolf": {
        "archetype": "animal", "label": "Sói Hoang",
        "body_color": "#64748b", "accent_color": "#e2e8f0", "aura_fx": "none",
        "rig_spec": {"body_shape": "oval_horizontal", "body_pattern": "belly", "limb_layout": "quadruped_4", "foot_style": "paw", "front_pincers": False, "head_shape": "round", "head_mount": "neck", "eye_style": "fierce", "surface_detail": "fur_tufts", "collar_accessory": "none", "muzzle": "canine_snout", "horns_ears": "pointed_ears", "wings": "none", "tail": "bushy"},
    },
    "werewolf": {
        "archetype": "beast", "label": "Người Sói",
        "body_color": "#334155", "accent_color": "#ef4444", "aura_fx": "shadow",
        "rig_spec": {"body_shape": "oval_vertical", "body_pattern": "belly", "limb_layout": "biped_2", "foot_style": "claw", "front_pincers": False, "head_shape": "angular", "head_mount": "neck", "eye_style": "fierce", "surface_detail": "fur_tufts", "collar_accessory": "spiked_collar", "muzzle": "canine_snout", "horns_ears": "pointed_ears", "wings": "none", "tail": "bushy"},
    },
    "cat": {
        "archetype": "animal", "label": "Mèo Tròn",
        "body_color": "#f97316", "accent_color": "#fef3c7", "aura_fx": "none",
        "rig_spec": {"body_shape": "round", "body_pattern": "tiger_stripes", "limb_layout": "quadruped_4", "foot_style": "paw", "front_pincers": False, "head_shape": "round", "head_mount": "neck", "eye_style": "cute", "surface_detail": "fur_tufts", "collar_accessory": "cow_bell", "muzzle": "whiskers", "horns_ears": "pointed_ears", "wings": "none", "tail": "cow_tuft"},
    },
    "lion": {
        "archetype": "animal", "label": "Sư Tử",
        "body_color": "#eab308", "accent_color": "#9a3412", "aura_fx": "none",
        "rig_spec": {"body_shape": "oval_horizontal", "body_pattern": "belly", "limb_layout": "quadruped_4", "foot_style": "paw", "front_pincers": False, "head_shape": "round", "head_mount": "neck", "eye_style": "fierce", "surface_detail": "fur_tufts", "collar_accessory": "none", "muzzle": "canine_snout", "horns_ears": "lion_mane", "wings": "none", "tail": "cow_tuft"},
    },
    "bear": {
        "archetype": "animal", "label": "Gấu Khổng Lồ",
        "body_color": "#78350f", "accent_color": "#d97706", "aura_fx": "none",
        "rig_spec": {"body_shape": "round", "body_pattern": "belly", "limb_layout": "biped_2", "foot_style": "paw", "front_pincers": False, "head_shape": "round", "head_mount": "neck", "eye_style": "cute", "surface_detail": "fur_tufts", "collar_accessory": "none", "muzzle": "cow_broad", "horns_ears": "round_ears", "wings": "none", "tail": "stub"},
    },
    "eagle": {
        "archetype": "animal", "label": "Đại Bàng Đầu Trắng",
        "body_color": "#704214", "accent_color": "#facc15", "aura_fx": "none",
        "rig_spec": {"body_shape": "avian", "body_pattern": "belly", "limb_layout": "biped_2", "foot_style": "claw", "front_pincers": False, "has_arms": False, "head_color": "#ffffff", "tail_color": "#ffffff", "limb_color": "#facc15", "head_shape": "round", "head_mount": "neck", "eye_style": "fierce", "surface_detail": "feather_layers", "collar_accessory": "none", "muzzle": "hooked_beak", "horns_ears": "none", "wings": "feathered", "tail": "plume"},
    },
    "phoenix": {
        "archetype": "mythical", "label": "Phượng Hoàng Lửa",
        "body_color": "#ea580c", "accent_color": "#fde047", "aura_fx": "fire",
        "rig_spec": {"body_shape": "avian", "body_pattern": "belly", "limb_layout": "biped_2", "foot_style": "claw", "front_pincers": False, "has_arms": False, "head_color": "#ea580c", "tail_color": "#fde047", "limb_color": "#facc15", "head_shape": "round", "head_mount": "neck", "eye_style": "fierce", "surface_detail": "feather_layers", "collar_accessory": "gold_torc", "muzzle": "hooked_beak", "horns_ears": "crest", "wings": "feathered", "tail": "plume"},
    },
    "dragon": {
        "archetype": "mythical", "label": "Rồng Phương Tây",
        "body_color": "#dc2626", "accent_color": "#facc15", "aura_fx": "fire",
        "rig_spec": {"body_shape": "oval_vertical", "body_pattern": "scales", "limb_layout": "biped_2", "foot_style": "claw", "front_pincers": False, "head_shape": "angular", "head_mount": "neck", "eye_style": "fierce", "surface_detail": "dragon_scales", "collar_accessory": "none", "muzzle": "fangs", "horns_ears": "curved_horns", "wings": "bat", "tail": "spade"},
    },
    "asian_dragon": {
        "archetype": "mythical", "label": "Rồng Châu Á (Lung)",
        "body_color": "#dc2626", "accent_color": "#facc15", "aura_fx": "fire",
        "rig_spec": {"body_shape": "serpentine", "body_pattern": "scales", "limb_layout": "quadruped_4", "foot_style": "claw", "front_pincers": False, "head_shape": "angular", "head_mount": "neck", "eye_style": "fierce", "surface_detail": "dragon_scales", "collar_accessory": "gold_torc", "muzzle": "dragon_whiskers", "horns_ears": "deer_antlers", "wings": "none", "tail": "dragon_tuft"},
    },
    "snake": {
        "archetype": "animal", "label": "Rắn Hổ Mang",
        "body_color": "#16a34a", "accent_color": "#bef264", "aura_fx": "none",
        "rig_spec": {"body_shape": "serpentine", "body_pattern": "scales", "limb_layout": "none", "foot_style": "none", "front_pincers": False, "head_shape": "angular", "head_mount": "neck", "eye_style": "fierce", "surface_detail": "dragon_scales", "collar_accessory": "none", "muzzle": "forked_tongue", "horns_ears": "none", "wings": "none", "tail": "stub"},
    },
    "shark": {
        "archetype": "animal", "label": "Cá Mập",
        "body_color": "#0284c7", "accent_color": "#e0f2fe", "aura_fx": "none",
        "rig_spec": {"body_shape": "oval_horizontal", "body_pattern": "belly", "limb_layout": "fins", "foot_style": "none", "front_pincers": False, "head_shape": "angular", "head_mount": "integrated_shell", "eye_style": "fierce", "surface_detail": "smooth_cel", "collar_accessory": "none", "muzzle": "fangs", "horns_ears": "dorsal_fin", "wings": "none", "tail": "spade"},
    },
    "demon": {
        "archetype": "mythical", "label": "Ác Quỷ Oni",
        "body_color": "#991b1b", "accent_color": "#f97316", "aura_fx": "fire",
        "rig_spec": {"body_shape": "oval_vertical", "body_pattern": "belly", "limb_layout": "biped_2", "foot_style": "claw", "front_pincers": False, "head_shape": "angular", "head_mount": "neck", "eye_style": "fierce", "surface_detail": "smooth_cel", "collar_accessory": "spiked_collar", "muzzle": "fangs", "horns_ears": "curved_horns", "wings": "bat", "tail": "spade"},
    },
    "kitsune": {
        "archetype": "mythical", "label": "Hồ Ly 9 Đuôi",
        "body_color": "#f8fafc", "accent_color": "#ec4899", "aura_fx": "holy",
        "rig_spec": {"body_shape": "oval_vertical", "body_pattern": "belly", "limb_layout": "biped_2", "foot_style": "paw", "front_pincers": False, "head_shape": "round", "head_mount": "neck", "eye_style": "cute", "surface_detail": "fur_tufts", "collar_accessory": "gold_torc", "muzzle": "canine_snout", "horns_ears": "pointed_ears", "wings": "none", "tail": "nine_tails"},
    },
    "angel": {
        "archetype": "mythical", "label": "Thiên Thần",
        "body_color": "#e2e8f0", "accent_color": "#facc15", "aura_fx": "holy",
        "rig_spec": {"body_shape": "oval_vertical", "body_pattern": "belly", "limb_layout": "biped_2", "foot_style": "paw", "front_pincers": False, "head_shape": "round", "head_mount": "neck", "eye_style": "cute", "surface_detail": "feather_layers", "collar_accessory": "gold_torc", "muzzle": "none", "horns_ears": "halo", "wings": "feathered", "tail": "none"},
    },
    "reaper": {
        "archetype": "mythical", "label": "Tử Thần",
        "body_color": "#1e293b", "accent_color": "#38bdf8", "aura_fx": "shadow",
        "rig_spec": {"body_shape": "oval_vertical", "body_pattern": "none", "limb_layout": "biped_2", "foot_style": "claw", "front_pincers": False, "head_shape": "round", "head_mount": "neck", "eye_style": "fierce", "surface_detail": "smooth_cel", "collar_accessory": "none", "muzzle": "none", "horns_ears": "none", "wings": "none", "tail": "none"},
    },
    "golem": {
        "archetype": "beast", "label": "Golem Đá / Cyber",
        "body_color": "#475569", "accent_color": "#38bdf8", "aura_fx": "lightning",
        "rig_spec": {"body_shape": "block", "body_pattern": "belly", "limb_layout": "biped_2", "foot_style": "pillar", "front_pincers": False, "head_shape": "block", "head_mount": "neck", "eye_style": "fierce", "surface_detail": "armor_rivets", "collar_accessory": "none", "muzzle": "none", "horns_ears": "crest", "wings": "none", "tail": "none"},
    },
    "shadow_beast": {
        "archetype": "beast", "label": "Quái Thú Bóng Đêm",
        "body_color": "#1e1b4b", "accent_color": "#a855f7", "aura_fx": "shadow",
        "rig_spec": {"body_shape": "oval_vertical", "body_pattern": "scales", "limb_layout": "biped_2", "foot_style": "claw", "front_pincers": False, "head_shape": "angular", "head_mount": "neck", "eye_style": "fierce", "surface_detail": "dragon_scales", "collar_accessory": "spiked_collar", "muzzle": "fangs", "horns_ears": "curved_horns", "wings": "none", "tail": "spade"},
    },
    "monster": {
        "archetype": "beast", "label": "Quái Vật Gai",
        "body_color": "#16a34a", "accent_color": "#facc15", "aura_fx": "none",
        "rig_spec": {"body_shape": "round", "body_pattern": "spots", "limb_layout": "biped_2", "foot_style": "claw", "front_pincers": False, "head_shape": "round", "head_mount": "neck", "eye_style": "fierce", "surface_detail": "carapace_plates", "collar_accessory": "none", "muzzle": "fangs", "horns_ears": "curved_horns", "wings": "none", "tail": "spade"},
    },
    "octopus": {
        "archetype": "animal", "label": "Bạch Tuộc",
        "body_color": "#7c3aed", "accent_color": "#f472b6", "aura_fx": "none",
        "rig_spec": {"body_shape": "round", "body_pattern": "spots", "limb_layout": "tentacles", "foot_style": "none", "front_pincers": False, "head_shape": "round", "head_mount": "integrated_shell", "eye_style": "cute", "surface_detail": "smooth_cel", "collar_accessory": "none", "muzzle": "none", "horns_ears": "none", "wings": "none", "tail": "none"},
    },
    "centipede": {
        "archetype": "beast", "label": "Rết Đỏ Khổng Lồ",
        "body_color": "#c0392b", "accent_color": "#f1c40f", "aura_fx": "none",
        "rig_spec": {"body_shape": "myriapod", "body_pattern": "shell", "limb_layout": "arthropod_14", "foot_style": "claw", "front_pincers": True, "head_shape": "oval", "head_mount": "integrated_shell", "eye_style": "compound", "surface_detail": "carapace_plates", "collar_accessory": "none", "muzzle": "fangs", "horns_ears": "antennae", "wings": "none", "tail": "cerci_fork"},
    },
    "millipede": {
        "archetype": "animal", "label": "Cuốn Chiếu Giáp",
        "body_color": "#334155", "accent_color": "#f59e0b", "aura_fx": "none",
        "rig_spec": {"body_shape": "myriapod", "body_pattern": "shell", "limb_layout": "arthropod_14", "foot_style": "claw", "front_pincers": False, "head_shape": "round", "head_mount": "integrated_shell", "eye_style": "compound", "surface_detail": "carapace_plates", "collar_accessory": "none", "muzzle": "none", "horns_ears": "antennae", "wings": "none", "tail": "stub"},
    },
    "caterpillar": {
        "archetype": "animal", "label": "Sâu Bướm Xanh",
        "body_color": "#22c55e", "accent_color": "#fde047", "aura_fx": "none",
        "rig_spec": {"body_shape": "myriapod", "body_pattern": "spots", "limb_layout": "arthropod_14", "foot_style": "paw", "front_pincers": False, "head_shape": "round", "head_mount": "integrated_shell", "eye_style": "cute", "surface_detail": "smooth_cel", "collar_accessory": "none", "muzzle": "none", "horns_ears": "antennae", "wings": "none", "tail": "stub"},
    },
    "giraffe": {
        "archetype": "animal", "label": "Hươu Cao Cổ",
        "body_color": "#f59e0b", "accent_color": "#78350f", "aura_fx": "none",
        "rig_spec": {"body_shape": "long_neck", "body_pattern": "giraffe_spots", "limb_layout": "quadruped_4", "foot_style": "hoof", "front_pincers": False, "head_shape": "oval", "head_mount": "neck", "eye_style": "cute", "surface_detail": "smooth_cel", "collar_accessory": "none", "muzzle": "canine_snout", "horns_ears": "ossicones", "wings": "none", "tail": "cow_tuft"},
    },
    "brachiosaurus": {
        "archetype": "beast", "label": "Khủng Long Cổ Dài",
        "body_color": "#16a34a", "accent_color": "#bef264", "aura_fx": "none",
        "rig_spec": {"body_shape": "long_neck", "body_pattern": "spots", "limb_layout": "quadruped_4", "foot_style": "pillar", "front_pincers": False, "head_shape": "oval", "head_mount": "neck", "eye_style": "cute", "surface_detail": "dragon_scales", "collar_accessory": "none", "muzzle": "none", "horns_ears": "crest", "wings": "none", "tail": "dragon_tuft"},
    },
    "crocodile": {
        "archetype": "beast", "label": "Cá Sấu Đầm Lầy",
        "body_color": "#15803d", "accent_color": "#fde047", "aura_fx": "none",
        "rig_spec": {"body_shape": "reptile_long", "body_pattern": "dorsal_scutes", "limb_layout": "quadruped_4", "foot_style": "claw", "front_pincers": False, "head_shape": "angular", "head_mount": "integrated_shell", "eye_style": "fierce", "surface_detail": "dragon_scales", "collar_accessory": "none", "muzzle": "croc_jaws", "horns_ears": "none", "wings": "none", "tail": "croc_tail"},
    },
    "lizard": {
        "archetype": "animal", "label": "Thằn Lằn / Tắc Kè",
        "body_color": "#22c55e", "accent_color": "#f97316", "aura_fx": "none",
        "rig_spec": {"body_shape": "reptile_long", "body_pattern": "spots", "limb_layout": "quadruped_4", "foot_style": "claw", "front_pincers": False, "head_shape": "angular", "head_mount": "integrated_shell", "eye_style": "cute", "surface_detail": "dragon_scales", "collar_accessory": "none", "muzzle": "canine_snout", "horns_ears": "crest", "wings": "none", "tail": "croc_tail"},
    },
    "lobster": {
        "archetype": "animal", "label": "Tôm Hùm Đỏ",
        "body_color": "#dc2626", "accent_color": "#f97316", "aura_fx": "none",
        "rig_spec": {"body_shape": "crustacean_long", "body_pattern": "shell", "limb_layout": "arthropod_8", "foot_style": "claw", "front_pincers": True, "head_shape": "angular", "head_mount": "integrated_shell", "eye_style": "eyestalks", "surface_detail": "carapace_plates", "collar_accessory": "none", "muzzle": "none", "horns_ears": "antennae", "wings": "none", "tail": "fish_fluke"},
    },
    "butterfly": {
        "archetype": "animal", "label": "Bướm Thần Rực Rỡ",
        "body_color": "#0ea5e9", "accent_color": "#f472b6", "aura_fx": "holy",
        "rig_spec": {"body_shape": "winged_insect", "body_pattern": "butterfly_wings", "limb_layout": "arthropod_6", "foot_style": "claw", "front_pincers": False, "head_shape": "round", "head_mount": "neck", "eye_style": "cute", "surface_detail": "smooth_cel", "collar_accessory": "none", "muzzle": "none", "horns_ears": "antennae", "wings": "butterfly", "tail": "none"},
    },
    "mantis": {
        "archetype": "beast", "label": "Bọ Ngựa Chiến",
        "body_color": "#16a34a", "accent_color": "#bef264", "aura_fx": "none",
        "rig_spec": {"body_shape": "winged_insect", "body_pattern": "belly", "limb_layout": "arthropod_6", "foot_style": "claw", "front_pincers": True, "head_shape": "angular", "head_mount": "neck", "eye_style": "compound", "surface_detail": "carapace_plates", "collar_accessory": "none", "muzzle": "fangs", "horns_ears": "antennae", "wings": "insect", "tail": "none"},
    },
    "beetle": {
        "archetype": "beast", "label": "Bọ Cánh Cứng",
        "body_color": "#4338ca", "accent_color": "#facc15", "aura_fx": "none",
        "rig_spec": {"body_shape": "oval_horizontal", "body_pattern": "shell", "limb_layout": "arthropod_6", "foot_style": "claw", "front_pincers": False, "head_shape": "round", "head_mount": "integrated_shell", "eye_style": "compound", "surface_detail": "carapace_plates", "collar_accessory": "none", "muzzle": "none", "horns_ears": "unicorn_horn", "wings": "none", "tail": "none"},
    },
    "whale": {
        "archetype": "animal", "label": "Cá Voi Xanh",
        "body_color": "#0284c7", "accent_color": "#e0f2fe", "aura_fx": "none",
        "rig_spec": {"body_shape": "aquatic_streamline", "body_pattern": "belly", "limb_layout": "fins", "foot_style": "none", "front_pincers": False, "head_shape": "round", "head_mount": "integrated_shell", "eye_style": "cute", "surface_detail": "smooth_cel", "collar_accessory": "none", "muzzle": "none", "horns_ears": "dorsal_fin", "wings": "none", "tail": "fish_fluke"},
    },
    "dolphin": {
        "archetype": "animal", "label": "Cá Heo Thân Thiện",
        "body_color": "#38bdf8", "accent_color": "#f8fafc", "aura_fx": "none",
        "rig_spec": {"body_shape": "aquatic_streamline", "body_pattern": "belly", "limb_layout": "fins", "foot_style": "none", "front_pincers": False, "head_shape": "oval", "head_mount": "integrated_shell", "eye_style": "cute", "surface_detail": "smooth_cel", "collar_accessory": "none", "muzzle": "canine_snout", "horns_ears": "dorsal_fin", "wings": "none", "tail": "fish_fluke"},
    },
    "jellyfish": {
        "archetype": "animal", "label": "Sứa Biển Phát Sáng",
        "body_color": "#a855f7", "accent_color": "#f472b6", "aura_fx": "holy",
        "rig_spec": {"body_shape": "jellyfish", "body_pattern": "spots", "limb_layout": "tentacles", "foot_style": "none", "front_pincers": False, "head_shape": "round", "head_mount": "integrated_shell", "eye_style": "cute", "surface_detail": "smooth_cel", "collar_accessory": "none", "muzzle": "none", "horns_ears": "none", "wings": "none", "tail": "none"},
    },
    "penguin": {
        "archetype": "animal", "label": "Chim Cánh Cụt",
        "body_color": "#1e293b", "accent_color": "#f8fafc", "aura_fx": "none",
        "rig_spec": {"body_shape": "avian", "body_pattern": "belly", "limb_layout": "biped_2", "foot_style": "webbed", "front_pincers": False, "has_arms": False, "head_color": "#1e293b", "tail_color": "#1e293b", "limb_color": "#f97316", "head_shape": "round", "head_mount": "neck", "eye_style": "cute", "surface_detail": "feather_layers", "collar_accessory": "none", "muzzle": "beak", "horns_ears": "none", "wings": "flippers", "tail": "stub"},
    },
    "owl": {
        "archetype": "animal", "label": "Cú Mèo Đêm",
        "body_color": "#92400e", "accent_color": "#fef3c7", "aura_fx": "none",
        "rig_spec": {"body_shape": "avian", "body_pattern": "belly", "limb_layout": "biped_2", "foot_style": "claw", "front_pincers": False, "has_arms": False, "head_color": "#92400e", "tail_color": "#78350f", "limb_color": "#f59e0b", "head_shape": "round", "head_mount": "neck", "eye_style": "cute", "surface_detail": "feather_layers", "collar_accessory": "none", "muzzle": "hooked_beak", "horns_ears": "owl_tufts", "wings": "feathered", "tail": "plume"},
    },
    "bat": {
        "archetype": "beast", "label": "Dơi Bóng Đêm",
        "body_color": "#312e81", "accent_color": "#a855f7", "aura_fx": "shadow",
        "rig_spec": {"body_shape": "oval_vertical", "body_pattern": "belly", "limb_layout": "biped_2", "foot_style": "claw", "front_pincers": False, "head_shape": "round", "head_mount": "neck", "eye_style": "fierce", "surface_detail": "fur_tufts", "collar_accessory": "none", "muzzle": "fangs", "horns_ears": "pointed_ears", "wings": "bat", "tail": "none"},
    },
    "rhino": {
        "archetype": "beast", "label": "Tê Giác Giáp",
        "body_color": "#64748b", "accent_color": "#cbd5e1", "aura_fx": "none",
        "rig_spec": {"body_shape": "oval_horizontal", "body_pattern": "none", "limb_layout": "quadruped_4", "foot_style": "pillar", "front_pincers": False, "head_shape": "block", "head_mount": "neck", "eye_style": "fierce", "surface_detail": "armor_rivets", "collar_accessory": "none", "muzzle": "none", "horns_ears": "rhino_horn", "wings": "none", "tail": "stub"},
    },
    "hippo": {
        "archetype": "animal", "label": "Hà Mã Tròn",
        "body_color": "#8b5cf6", "accent_color": "#fbcfe8", "aura_fx": "none",
        "rig_spec": {"body_shape": "oval_horizontal", "body_pattern": "belly", "limb_layout": "quadruped_4", "foot_style": "pillar", "front_pincers": False, "head_shape": "round", "head_mount": "neck", "eye_style": "cute", "surface_detail": "smooth_cel", "collar_accessory": "none", "muzzle": "cow_broad", "horns_ears": "round_ears", "wings": "none", "tail": "stub"},
    },
    "deer": {
        "archetype": "animal", "label": "Hươu Sao / Tuần Lộc",
        "body_color": "#b45309", "accent_color": "#fef3c7", "aura_fx": "none",
        "rig_spec": {"body_shape": "oval_horizontal", "body_pattern": "spots", "limb_layout": "quadruped_4", "foot_style": "hoof", "front_pincers": False, "head_shape": "oval", "head_mount": "neck", "eye_style": "cute", "surface_detail": "smooth_cel", "collar_accessory": "none", "muzzle": "canine_snout", "horns_ears": "deer_antlers", "wings": "none", "tail": "stub"},
    },
    "rabbit": {
        "archetype": "animal", "label": "Thỏ Trắng Dễ Thương",
        "body_color": "#f8fafc", "accent_color": "#f472b6", "aura_fx": "none",
        "rig_spec": {"body_shape": "round", "body_pattern": "belly", "limb_layout": "quadruped_4", "foot_style": "paw", "front_pincers": False, "head_shape": "round", "head_mount": "neck", "eye_style": "cute", "surface_detail": "fur_tufts", "collar_accessory": "none", "muzzle": "whiskers", "horns_ears": "rabbit_ears", "wings": "none", "tail": "stub"},
    },
    "panda": {
        "archetype": "animal", "label": "Gấu Trúc",
        "body_color": "#f8fafc", "accent_color": "#18181b", "aura_fx": "none",
        "rig_spec": {"body_shape": "round", "body_pattern": "panda_patches", "limb_layout": "biped_2", "foot_style": "paw", "front_pincers": False, "head_shape": "round", "head_mount": "neck", "eye_style": "cute", "surface_detail": "fur_tufts", "collar_accessory": "none", "muzzle": "cow_broad", "horns_ears": "round_ears", "wings": "none", "tail": "stub"},
    },
    "tiger": {
        "archetype": "beast", "label": "Hổ Vằn Chúa Sơn Lâm",
        "body_color": "#f97316", "accent_color": "#18181b", "aura_fx": "none",
        "rig_spec": {"body_shape": "oval_horizontal", "body_pattern": "tiger_stripes", "limb_layout": "quadruped_4", "foot_style": "paw", "front_pincers": False, "head_shape": "round", "head_mount": "neck", "eye_style": "fierce", "surface_detail": "fur_tufts", "collar_accessory": "none", "muzzle": "canine_snout", "horns_ears": "round_ears", "wings": "none", "tail": "cow_tuft"},
    },
    "fox": {
        "archetype": "animal", "label": "Cáo Đỏ Tinh Ranh",
        "body_color": "#ea580c", "accent_color": "#fef3c7", "aura_fx": "none",
        "rig_spec": {"body_shape": "oval_horizontal", "body_pattern": "belly", "limb_layout": "quadruped_4", "foot_style": "paw", "front_pincers": False, "head_shape": "round", "head_mount": "neck", "eye_style": "cute", "surface_detail": "fur_tufts", "collar_accessory": "none", "muzzle": "canine_snout", "horns_ears": "pointed_ears", "wings": "none", "tail": "bushy"},
    },
    "monkey": {
        "archetype": "animal", "label": "Khỉ Đột Nhanh Nhẹn",
        "body_color": "#92400e", "accent_color": "#fde68a", "aura_fx": "none",
        "rig_spec": {"body_shape": "oval_vertical", "body_pattern": "belly", "limb_layout": "biped_2", "foot_style": "paw", "front_pincers": False, "head_shape": "round", "head_mount": "neck", "eye_style": "cute", "surface_detail": "fur_tufts", "collar_accessory": "none", "muzzle": "cow_broad", "horns_ears": "round_ears", "wings": "none", "tail": "cow_tuft"},
    },
    "rooster": {
        "archetype": "animal", "label": "Gà Trống Chiến",
        "body_color": "#f8fafc", "accent_color": "#dc2626", "aura_fx": "none",
        "rig_spec": {"body_shape": "avian", "body_pattern": "belly", "limb_layout": "biped_2", "foot_style": "claw", "front_pincers": False, "has_arms": False, "head_color": "#f8fafc", "tail_color": "#dc2626", "limb_color": "#facc15", "head_shape": "round", "head_mount": "neck", "eye_style": "fierce", "surface_detail": "feather_layers", "collar_accessory": "none", "muzzle": "beak", "horns_ears": "crest", "wings": "feathered", "tail": "plume"},
    },
}

SPECIES_DEFAULTS = {
    k: {
        "label": v["label"],
        "cat": v["archetype"],
        "body_color": v["body_color"],
        "accent_color": v["accent_color"],
        "aura_fx": v["aura_fx"],
        "eye_style": "oval",
        "parts": v["rig_spec"],
    }
    for k, v in PRESET_RIG_SPECS.items()
}

CHARACTER_ASSET_CATALOG = {
    f"char_{k}": {
        "label": v["label"],
        "cat": v["archetype"],
        "species": k,
        "body_color": v["body_color"],
        "accent_color": v["accent_color"],
        "aura_fx": v["aura_fx"],
        "eye_style": "oval",
    }
    for k, v in PRESET_RIG_SPECS.items()
}

_CHAR_LOCK = threading.Lock()
_CHAR_SPRITE_CACHE: OrderedDict[tuple, Image.Image] = OrderedDict()
_CHAR_PNG_CACHE: OrderedDict[tuple, bytes] = OrderedDict()


MODULAR_PART_OPTIONS = {
    "body_shape": {
        "oval_horizontal": "Thân Bầu Dục Ngang (Thú 4 chân)",
        "oval_vertical": "Thân Đứng (Quái thú / Rồng)",
        "round": "Thân Tròn Mập",
        "avian": "Thân Chim / Đại Bàng",
        "myriapod": "Thân Nhiều Đốt (Rết / Sâu)",
        "long_neck": "Thân Cổ Dài (Hươu cao cổ)",
        "reptile_long": "Thân Bò Sát (Cá sấu / Thằn lằn)",
        "aquatic_streamline": "Thân Cá / Cá Voi",
        "winged_insect": "Thân Côn Trùng Có Cánh",
        "jellyfish": "Thân Sứa Biển",
        "block": "Khối Vuông (Golem)",
    },
    "body_pattern": {
        "none": "Trơn Cel-Shading",
        "belly": "Yếm Bụng Sáng",
        "cow_spots": "Đốm Bò Sữa",
        "giraffe_spots": "Đốm Hươu Cao Cổ",
        "spots": "Chấm Đốm Tròn",
        "panda_patches": "Mảng Đen Trắng (Gấu trúc)",
        "shell": "Mai Cứng (Cua / Rùa)",
        "tiger_stripes": "Vằn Hổ / Ong",
        "scales": "Vảy Giáp / Rồng",
    },
    "eye_style": {
        "cute": "Mắt To Long Lanh",
        "fierce": "Mắt Sắc Lạnh / Dữ Tợn",
        "normal": "Mắt Tròn Chuẩn",
        "eyestalks": "Mắt Có Cuống (Cua / Ếch)",
        "compound": "Mắt Kép Nhiều Chấm (Rết / Nhện)",
    },
    "muzzle": {
        "none": "Không có (Tối giản)",
        "hooked_beak": "Mỏ Quặp Đại Bàng",
        "beak": "Mỏ Dẹt (Vịt / Gà)",
        "cow_broad": "Mõm Rộng Hồng (Bò / Heo / Gấu)",
        "canine_snout": "Mõm Nhọn (Sói / Cáo / Chó)",
        "trunk": "Vòi Voi Dài",
        "croc_jaws": "Hàm Cá Sấu Đầy Răng",
        "fangs": "Răng Nanh Sắc Nhọn",
        "whiskers": "Râu Mèo / Mũi Hồng",
    },
    "horns_ears": {
        "none": "Không có",
        "cow_horns": "Sừng Bò Cong + Tai",
        "curved_horns": "Sừng Quỷ / Rồng Cong",
        "unicorn_horn": "Sừng Kỳ Lân Xoắn",
        "rhino_horn": "Sừng Tê Giác",
        "deer_antlers": "Gạc Hươu / Rồng",
        "pointed_ears": "Tai Nhọn (Sói / Cáo / Mèo)",
        "round_ears": "Tai Tròn (Gấu / Chuột)",
        "rabbit_ears": "Tai Thỏ Dài",
        "giant_ears": "Tai Voi Khổng Lồ",
        "owl_tufts": "Chỏm Tai Cú Mèo",
        "lion_mane": "Bờm Sư Tử",
        "crest": "Mào Lửa / Mào Khủng Long",
        "antennae": "Râu Côn Trùng / Rết",
        "ossicones": "Sừng Ngắn Hươu Cao Cổ",
        "halo": "Vòng Hào Quang",
        "dorsal_fin": "Vây Lưng Cá Mập",
    },
    "wings": {
        "none": "Không Cánh",
        "feathered": "Cánh Lông Vũ Nhiều Tầng",
        "bat": "Cánh Dơi / Rồng",
        "butterfly": "Cánh Bướm Hoa Văn",
        "insect": "Cánh Mỏng Côn Trùng",
        "flippers": "Cánh Bơi (Cánh Cụt)",
    },
    "tail": {
        "none": "Không Đuôi",
        "plume": "Đuôi Quạt Lông Vũ",
        "cow_tuft": "Đuôi Dài Chùm Lông",
        "bushy": "Đuôi Xù (Cáo / Sói)",
        "scorpion_stinger": "Đuôi Ngòi Độc Bọ Cạp",
        "cerci_fork": "Đuôi Chẻ Đôi (Rết)",
        "croc_tail": "Đuôi Giáp Gai (Cá Sấu)",
        "fish_fluke": "Đuôi Cá / Cá Voi",
        "spade": "Đuôi Mũi Tên Quỷ / Rồng",
        "dragon_tuft": "Đuôi Rồng / Khủng Long",
        "nine_tails": "Hồ Ly Nhiều Đuôi",
        "stub": "Đuôi Cụt Tròn",
    },
    "collar_accessory": {
        "none": "Không Phụ Kiện",
        "cow_bell": "Vòng Cổ Chuông Vàng",
        "spiked_collar": "Vòng Cổ Gai Đinh",
        "gold_torc": "Vòng Cổ Hoàng Kim",
    },
}


def get_character_catalog_meta() -> dict:
    return {
        "archetypes": {
            "stickman": "Người que Hoodie (Stickman)",
            "animal": "Động vật (Animal)",
            "beast": "Quái thú (Beast)",
            "mythical": "Sinh vật thần thoại (Mythical)",
        },
        "facings": {
            "front": "Chính diện",
            "side_left": "Nghiêng Trái",
            "side_right": "Nghiêng Phải",
            "back_ots": "Sau lưng",
            "silhouette": "Bóng đen",
        },
        "modular_parts": MODULAR_PART_OPTIONS,
        "assets": {
            f"char_{k}": {
                "id": f"char_{k}",
                "label": v["label"],
                "category": v["archetype"],
                "species": k,
                "body_color": v["body_color"],
                "accent_color": v["accent_color"],
                "aura_fx": v["aura_fx"],
                "parts": v["rig_spec"],
                "preview_url": f"/api/characters/sprite.png?species={k}&facing=front",
            }
            for k, v in PRESET_RIG_SPECS.items()
        },
    }


def _hex_shade(hx: str, factor: float) -> str:
    m = re.match(r"^#?([0-9a-fA-F]{6})$", str(hx or "").strip())
    if not m:
        return "#334155"
    val = m.group(1)
    r, g, b = int(val[0:2], 16), int(val[2:4], 16), int(val[4:6], 16)
    return f"#{max(0,min(255,int(r*factor))):02x}{max(0,min(255,int(g*factor))):02x}{max(0,min(255,int(b*factor))):02x}"


def _hex_blend(hx1: str, hx2: str, t: float) -> str:
    m1 = re.match(r"^#?([0-9a-fA-F]{6})$", str(hx1 or "").strip())
    m2 = re.match(r"^#?([0-9a-fA-F]{6})$", str(hx2 or "").strip())
    if not m1 or not m2:
        return hx1 if m1 else "#f8fafc"
    v1, v2 = m1.group(1), m2.group(1)
    r1, g1, b1 = int(v1[0:2], 16), int(v1[2:4], 16), int(v1[4:6], 16)
    r2, g2, b2 = int(v2[0:2], 16), int(v2[2:4], 16), int(v2[4:6], 16)
    r = max(0, min(255, int(r1 + (r2 - r1) * t)))
    g = max(0, min(255, int(g1 + (g2 - g1) * t)))
    b = max(0, min(255, int(b1 + (b2 - b1) * t)))
    return f"#{r:02x}{g:02x}{b:02x}"


def _wrap_svg(inner: str, clip_defs: str = "", flip_x: bool = False) -> str:
    fw = ' transform="translate(512,0) scale(-1,1)"' if flip_x else ""
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" width="512" height="512">{clip_defs}<g{fw}>{inner}</g></svg>'


# ── Action → pose-family choreography (until-done round 4, stream B) ───────
# The stickman rig (modules/stickman_rig.py) interpolates real pose
# keyframes per shot, but it only ever sees the resolved ``stickman_anim``
# plus an optional explicit action line. This classifier turns an
# ACTION_DESCRIPTION / visual_action line — never the narration, which
# is spoken dialogue, not staging direction — into one generic
# movement family. The families mirror the bilingual verb cues of
# script_gen's choreography rules (specific multi-word cues first, so
# "wave goodbye" wins over a bare "wave"), but they deliberately cover
# only the actions the anim presets do NOT already encode for a generic
# idle shot (reach / wave / point / freeze / look / shield / walk…):
# when the upstream resolver already picked a specific anim, the rig
# ignores the family entirely and the anim's own motion rules.
#
# Pure string logic, no pose imports (stickman_rig imports this module
# lazily for rigs, so importing it back would be a cycle).

_GENERIC_POSE_ANIMS = ("idle_breathe", "none", "")

# (family, cues): order is precedence — first matching family wins.
# Round 7-B: generic-verb coverage for the spec-action fallback
# path (render_unified_2d_frame passes a spec character action as
# staging text when no action_description exists). Added cues are
# generic action VERBS only — no topic nouns, no asset names — each
# mapping to an existing family, so no new pose vocabulary is
# invented: grab/grasp/touch/pick/stretch/extend -> the hand
# extension family (reach); flinch/cower -> the duck/shield family;
# petrified/paralyzed -> the frozen family; gesture-at -> point.
# Word-boundary matching in _cue_hit keeps "outreach"/"runway"/
# "pickup" from firing these cues (pinned).
_ACTION_POSE_FAMILIES = (
    ("reach", ("reach toward", "reach out", "reach for", "reaching",
               "vươn tay", "vươn tới", "chạm tới", "với tay", "đưa tay",
               "chạm vào", "nắm lấy",
               "grab", "grasp", "touch",
               "stretch", "extend",
               "reach",)),
    ("wave", ("wave goodbye", "wave as", "waves goodbye", "waving",
              "vẫy tay chào", "vẫy tay", "chào tạm biệt", "wave",)),
    ("point", ("point at", "pointing", "point to", "chỉ tay", "chỉ vào",
               "gesture at",
               "point",)),
    ("shield", ("shield", "che đầu", "che mặt", "giơ tay che",
                "duck", "dodge", "né", "flinch", "cower",)),
    ("freeze", ("freeze in", "frozen in fear", "stand frozen",
                "đứng sững", "đứng chết trân", "sững người", "đứng hình",
                "tremble", "run rẩy", "shiver", "rùng mình", "freeze",
                "petrified", "paralyzed",)),
    ("look_up", ("look up", "gaze up", "stare up", "ngước lên",
                 "nhìn lên",)),
    ("look_down", ("look down", "gaze down", "stare down", "cúi xuống",
                   "nhìn xuống",)),
    ("swim", ("swim", "tread water", "bơi", "đạp nước",)),
    ("locomotion_fast", ("sprint", "dash", "chạy nhanh", "lao đi",
                         "run", "chạy",)),
    ("locomotion", ("walk", "stroll", "đi bộ", "bước đi",)),
)


def _inflected_first_word(word: str) -> str:
    '''Regex alternation matching word plus common English inflections.

    Covers: reaches/points (s, es), reaching/pointing (ing), gazed
    (d), freezing/trembling (e-dropped + ing), running/swimming
    (doubled consonant + ing). Word boundaries are kept, so the
    Vietnamese phrase for tremor still cannot fire the "run" cue and
    "runway"/"outreach" still cannot fire "run"/"reach".
    '''
    base = re.escape(word)
    alts = [base, base + r'(?:es|s|ed|d|ing)']
    if word.endswith('e'):
        alts.append(re.escape(word[:-1]) + r'ing')
    if len(word) >= 2 and word[-1] not in 'aeiouwxy' and word[-2] in 'aeiou':
        alts.append(re.escape(word) + re.escape(word[-1]) + r'ing')
    return '(?:' + '|'.join(alts) + ')'


def _cue_hit(text_low: str, cue: str) -> bool:
    '''True when cue occurs in text_low.

    Bare ASCII words match on word boundaries only, so Vietnamese
    "rung chan" cannot fire the English "run" cue and "reaching" in a
    longer word cannot fire "reach". Multi-word and Vietnamese cues
    match as substrings (diacritics make word-boundary matching
    unreliable there), except ASCII multi-word cues, whose FIRST word
    also accepts the English inflections above ("reaches toward"
    fires "reach toward").
    '''
    if ' ' in cue:
        first, rest = cue.split(' ', 1)
        if first.isascii() and first.isalpha():
            pat = r'\b' + _inflected_first_word(first) + r'\s+' + re.escape(rest) + r'\b'
            return re.search(pat, text_low) is not None
        return cue in text_low
    if cue.isascii() and cue.isalpha():
        return re.search(r'\b' + _inflected_first_word(cue) + r'\b', text_low) is not None
    return cue in text_low


def classify_action_family(action_text) -> Optional[str]:
    """Movement family of an action_description / visual_action line.

    Returns one of the family names in :data:`_ACTION_POSE_FAMILIES`
    or ``None`` when no generic movement cue is present. Takes ONLY
    the action line: callers must never pass narration here.
    """
    if not action_text:
        return None
    text_low = re.sub(r"\s+", " ", str(action_text).strip().lower())
    if not text_low:
        return None
    for family, cues in _ACTION_POSE_FAMILIES:
        for cue in cues:
            if _cue_hit(text_low, cue):
                return family
    return None


def director_action_pose_family(action_text, current_anim=None) -> Optional[str]:
    """Family the rig should overlay, or ``None``.

    The overlay only ever applies to a GENERIC anim (the idle default):
    a specific anim already encodes its own action, and overriding it
    from an action line would fight the upstream choreography. With
    ``current_anim`` unknown (``None``) the family is still returned —
    the rig re-checks genericness itself before applying it.
    """
    if current_anim is not None and str(current_anim) not in _GENERIC_POSE_ANIMS:
        return None
    return classify_action_family(action_text)


# ── Gesture keyframe sequences (until-done round 8, stream B) ────────────
# Pure choreography data: per family, (shot-progress u, absolute joint
# targets) keyframes. The rig samples them at each frame's own u (see
# ``stickman_rig._sample_gesture_keyframes``), so the verb IS a pose
# sequence that exists for the whole shot — not a static overlay on
# idle_breathe. Only the listed keys are driven; every other key keeps
# the filtered base pose, so the legs keep breathing and the feet
# stay planted. Values are facing-invariant joint angles, grounded in
# the rig's existing vocabulary: ``idea_point`` holds the arm level
# at r_sh 0.02, ``present_explain`` raises it to r_sh -0.35, and
# ``shield_duck`` / ``swim_tread`` raise both arms past -1.2. In this
# rig negative shoulder/elbow angles raise the arm (angle 0 is
# horizontal, +pi/2 is straight down, -pi/2 is straight up).
#
# The reach targets are set from the REAL OTS draw geometry, measured
# with a draw-call spy on the render path (probe_draw_params, R8-B):
# the solver hands the rig sx=0.171, s_scale=1.462 (not the nominal
# 0.28 / 3.25 the round-7 repro assumed), shoulders at output
# y≈1740. The round-7 reach targets (sh +0.30/+0.10, elbow +0.85)
# aimed the forearm DOWN, so both hands stayed below the shoulders
# for the whole shot, ~960 px from the egg, sweeping sideways across
# the torso — the two forearms converging low is what read as a
# duplicate forearm. The end pose below puts each hand one full arm
# length (124 local units) up-forward of its shoulder, the most any
# 2D angle pose can do in this framing: the hand ends just below the
# focal object, clearly aimed at it, and the two hands stay ~155 px
# apart instead of converging. The first keyframe already lifts the
# hands to shoulder height, so the gesture is inside the crop and
# moving from the first 2fps sample on — it cannot pop in late.
# ``point`` has no entry here: it blends to the ``idea_point``
# preset, whose angles are pinned (see test_fidelity2 point5), and
# the rig builds its keyframes from that preset at frame time.
#
# Rebuild-C (2026-12-05): every remaining family gets an explicit
# keyframe sequence, so no verb falls back to a silent idle. Values
# are copied from the rig's OWN existing vocabulary, never invented:
# ``wave`` reuses the legacy parametric wave targets in
# ``stickman_rig._apply_action_family_pose`` (raised arm r_sh -1.00 /
# r_el -1.40, rock excursion +-0.42 / +-0.34) as discrete beats
# instead of a 6 rad/s oscillation — at 2fps inspector sampling the
# oscillation aliased into frame jumps (measured: 1.26 rad between
# 2fps samples, vs 0.14 rad at 30fps). ``shield`` copies the
# ``shield_duck`` preset constants verbatim. ``freeze`` drives NO
# joint (a freeze IS a held stance); the visible tremble is the
# rig's existing band-limited term, and the knots only carry the
# small head/dy drift so the sequence is not joint-identical to
# idle. Legs are never listed in any table here: the feet stay
# planted by construction, and the rig foot-clamps these sequences.
_GESTURE_KEYFRAMES = {
    "reach": (
        (0.00, {}),
        (0.42, {"l_sh": 0.35, "l_el": 0.55, "r_sh": 0.15, "r_el": 0.55,
                "head_tilt": -0.03, "rot": 0.03, "dy": 2.0}),
        (0.70, {"l_sh": -0.55, "l_el": -0.45, "r_sh": -0.55, "r_el": -0.45,
                "head_tilt": -0.07, "rot": 0.06, "dy": 3.0}),
        (1.00, {"l_sh": -1.05, "l_el": -1.14, "r_sh": -1.05, "r_el": -1.14,
                "head_tilt": -0.10, "rot": 0.08, "dy": 2.0}),
    ),
    "look_down": (
        (0.00, {}),
        (0.45, {"head_tilt": 0.22, "rot": 0.10, "dy": 8.0,
                "l_sh": 2.30, "l_el": 2.45, "r_sh": 1.15, "r_el": 0.65}),
        (1.00, {"head_tilt": 0.34, "rot": 0.16, "dy": 12.0,
                "l_sh": 2.35, "l_el": 2.50, "r_sh": 1.20, "r_el": 0.70}),
    ),
    "look_up": (
        (0.00, {}),
        (0.45, {"head_tilt": -0.22, "rot": -0.08, "dy": -5.0,
                "l_sh": 1.95, "l_el": 2.20, "r_sh": 0.80, "r_el": 0.45}),
        (1.00, {"head_tilt": -0.34, "rot": -0.13, "dy": -8.0,
                "l_sh": 1.90, "l_el": 2.15, "r_sh": 0.75, "r_el": 0.40}),
    ),
    "wave": (
        (0.00, {}),
        (0.35, {"r_sh": -1.00, "r_el": -1.40, "l_sh": 2.08, "l_el": 2.35,
                "head_tilt": -0.05, "dy": 0.0}),
        (0.55, {"r_sh": -1.42, "r_el": -1.74, "l_sh": 2.08, "l_el": 2.35,
                "head_tilt": -0.08, "dy": -3.0}),
        (0.75, {"r_sh": -0.58, "r_el": -1.06, "l_sh": 2.08, "l_el": 2.35,
                "head_tilt": -0.02, "dy": 2.0}),
        (1.00, {"r_sh": -1.10, "r_el": -1.50, "l_sh": 2.08, "l_el": 2.35,
                "head_tilt": -0.06, "dy": 0.0}),
    ),
    "shield": (
        (0.00, {}),
        (0.45, {"l_sh": -1.85, "l_el": -0.55, "r_sh": -1.25, "r_el": -2.55,
                "dy": 48.0, "rot": -0.18, "sx_mod": 1.12, "sy_mod": 0.88,
                "l_hip": 2.15, "l_kn": 1.02, "r_hip": 1.00, "r_kn": 2.12,
                "eye_mode": "wide", "brow_mode": "worried",
                "mouth_mode": "wavy_scared", "fx": "sweat_drop"}),
        (1.00, {"l_sh": -1.85, "l_el": -0.55, "r_sh": -1.25, "r_el": -2.55,
                "dy": 54.0, "rot": -0.22, "sx_mod": 1.12, "sy_mod": 0.88,
                "l_hip": 2.15, "l_kn": 1.02, "r_hip": 1.00, "r_kn": 2.12,
                "head_tilt": 0.05,
                "eye_mode": "wide", "brow_mode": "worried",
                "mouth_mode": "wavy_scared", "fx": "sweat_drop"}),
    ),
    "freeze": (
        (0.00, {}),
        (0.50, {"head_tilt": 0.04, "dy": 3.0}),
        (1.00, {"head_tilt": 0.06, "dy": 4.0}),
    ),
}

# Blend-weight keyframe sequences for the families whose motion IS a
# preset's own oscillation (walk/run/swim cycles): the sequence is a
# (u, blend-weight) envelope over the preset sampled at the same t,
# not absolute joints — absolute knots would freeze the cycle.
# Weights reuse the legacy enter spans (0.65 for locomotion/swim,
# 0.80 in the old hold-style branch is NOT reused: point is built
# from its preset in the rig, see director_verb_keyframes).
_BLEND_KEYFRAMES = {
    "locomotion": ((0.00, 0.0), (0.65, 1.0), (1.00, 1.0)),
    "locomotion_fast": ((0.00, 0.0), (0.65, 1.0), (1.00, 1.0)),
    "swim": ((0.00, 0.0), (0.65, 1.0), (1.00, 1.0)),
}

_BLEND_PRESET = {
    "point": "idea_point",
    "locomotion": "walk_casual",
    "locomotion_fast": "run_fast",
    "swim": "swim_tread",
}


def director_gesture_keyframes(action_text, current_anim=None):
    """Keyframe sequence for an action line, or ``None``.

    Returns ``(family, keyframes)`` for every family with an absolute
    keyframe table in :data:`_GESTURE_KEYFRAMES` (reach, look_up,
    look_down, wave, shield, freeze). Blend families (point, swim,
    locomotion, locomotion_fast) return ``None`` here and are served
    by :func:`director_verb_keyframes`, which also carries their
    blend-weight sequences. Pure data: the tuple is module-level and
    must never be mutated by callers. Same generic-anim guard as
    :func:`director_action_pose_family`.
    """
    if current_anim is not None and str(current_anim) not in _GENERIC_POSE_ANIMS:
        return None
    family = classify_action_family(action_text)
    keyframes = _GESTURE_KEYFRAMES.get(family) if family else None
    if keyframes is None:
        return None
    return family, keyframes


# ── Verb → preset / family resolution (Rebuild-C) ─────────────────────────
# The closed verb enum, enumerated FROM the code that already defines
# it — no verb is invented here. Sources (all verified by probe at
# 19a5117; the probe re-derives them live and asserts this table):
#   * ``stickman_rig.ANIM_PRESETS`` — 50 keys (49 verbs + "none").
#   * ``script_gen._ACTION_CHOREOGRAPHY_RULES`` — 45 verbs, every one
#     of which is an ANIM_PRESETS key (no choreography verb lacks a
#     preset).
#   * ``_ACTION_POSE_FAMILIES`` above — 10 families. Four of them
#     (reach, wave, look_up, look_down) have NO dedicated preset:
#     a shot whose verb is one of those used to fall through to
#     ``idle_breathe`` with no pose of its own. They are recorded
#     here as ``family-only`` with ``preset: None`` — the pose comes
#     from the family keyframe sequence in ``_GESTURE_KEYFRAMES``,
#     never from a silently invented preset. The other six families
#     name their nearest preset for reference (``nearest_preset``);
#     the rig still drives them through the family path, it does not
#     silently substitute the preset.
#   * ``cartoon_engine._SPEC_ACTION_TO_ANIM`` bare-verb aliases
#     (walk/run/fly/fall/float/sit/kneel/lie/swim/climb/crawl).
#   * The golden verb ``fly_forward_east`` (script_gen
#     ``GOLDEN_VALUE_MAP``: repair maps it to ``fly_sky``; it is NOT
#     an ANIM_PRESETS key). Its pose is the golden 4-beat sequence
#     in ``_GOLDEN_FLIGHT_KEYFRAMES`` — see below.
# ``status`` values: "preset" (verb is a preset key), "family-only"
# (family keyframes, no preset), "alias" (bare verb -> preset),
# "golden" (golden-only verb with an explicit beat sequence),
# "needs_review" (not an action verb at all — see VERB_GAPS).
#
# Airborne / locomotion-axis sets are mirrors of the single sources
# in shot_contract / script_gen, kept here so the rig (which must not
# import the contract) and the probe can assert all three agree.
# If they ever disagree, the probe fails — never silently diverge.
AIRBORNE_VERBS = frozenset({
    "fly_sky", "float_panic", "freefall", "fall_tumble",
    "backflip_spin", "jump_leap", "trip_fall", "hero_landing",
    "climb_ladder",
})
LOCOMOTION_H_VERBS = frozenset({
    "walk_casual", "walk_stagger", "walk_sneak", "run_fast",
    "crawl_ground", "swim_tread",
})
LOCOMOTION_UP_VERBS = frozenset({"fly_sky", "climb_ladder"})
LOCOMOTION_DOWN_VERBS = frozenset({"freefall", "fall_tumble", "hero_landing"})

# verb -> (preset or None, family or None, kind, nearest_preset or None)
# ``kind``: "preset" | "family-absolute" | "family-blend" | "alias" |
# "golden". Family verbs list the family as their driver; preset verbs
# list family None. The table is data, not classification logic: the
# classifier (_ACTION_POSE_FAMILIES cue order) still decides which
# family a free-text action line belongs to.
VERB_RESOLUTION = {}
for _preset in (
    "backflip_spin", "celebrate_jump", "climb_ladder", "crawl_ground",
    "cry_fountain", "dizzy_stars", "dodge_lean", "drink_coffee",
    "exhausted_collapse", "facepalm", "faint_flat", "fall_tumble",
    "float_panic", "fly_sky", "freefall", "hero_landing", "holding_eat",
    "hungry_clutch", "idea_point", "idle_breathe", "jump_leap",
    "kick_attack", "kneel_plead", "laugh_belly", "lie_flat_floor",
    "lift_heavy", "make_it_rain", "mind_blown", "panic_wave",
    "pose_arms_crossed", "pose_victory_v", "present_explain",
    "punch_combo", "rage_stomp", "read_shock", "run_fast",
    "scroll_phone", "shield_duck", "shiver_freeze", "shock_jump",
    "sit_think", "sleep_snore", "slump_desk", "swim_tread", "trip_fall",
    "typing_furious", "walk_casual", "walk_sneak", "walk_stagger",
):
    VERB_RESOLUTION[_preset] = (_preset, None, "preset", None)
del _preset
# Family-only verbs: no preset exists. Recorded explicitly so a
# probe (and a reader) can see the gap instead of an idle fallback.
VERB_RESOLUTION["reach"] = (None, "reach", "family-absolute", None)
VERB_RESOLUTION["wave"] = (None, "wave", "family-absolute", None)
VERB_RESOLUTION["look_up"] = (None, "look_up", "family-absolute", None)
VERB_RESOLUTION["look_down"] = (None, "look_down", "family-absolute", None)
# Families with a nearest preset (reference only — rig uses family path).
VERB_RESOLUTION["point"] = (None, "point", "family-blend", "idea_point")
VERB_RESOLUTION["shield"] = (None, "shield", "family-absolute", "shield_duck")
VERB_RESOLUTION["freeze"] = (None, "freeze", "family-absolute", "shiver_freeze")
VERB_RESOLUTION["swim"] = (None, "swim", "family-blend", "swim_tread")
VERB_RESOLUTION["locomotion"] = (None, "locomotion", "family-blend", "walk_casual")
VERB_RESOLUTION["locomotion_fast"] = (None, "locomotion_fast", "family-blend", "run_fast")
# Bare-verb aliases (cartoon_engine._SPEC_ACTION_TO_ANIM).
VERB_RESOLUTION["walk"] = ("walk_casual", None, "alias", None)
VERB_RESOLUTION["run"] = ("run_fast", None, "alias", None)
VERB_RESOLUTION["fly"] = ("fly_sky", None, "alias", None)
VERB_RESOLUTION["fall"] = ("freefall", None, "alias", None)
VERB_RESOLUTION["float"] = ("float_panic", None, "alias", None)
VERB_RESOLUTION["sit"] = ("sit_think", None, "alias", None)
VERB_RESOLUTION["kneel"] = ("kneel_plead", None, "alias", None)
VERB_RESOLUTION["lie"] = ("lie_flat_floor", None, "alias", None)
VERB_RESOLUTION["climb"] = ("climb_ladder", None, "alias", None)
VERB_RESOLUTION["crawl"] = ("crawl_ground", None, "alias", None)
# Golden-only verb: NOT a preset key; beat sequence below.
VERB_RESOLUTION["fly_forward_east"] = ("fly_sky", "locomotion_fast", "golden", None)

# Tokens that appear in golden shot vocabulary but are NOT action
# verbs (physics / camera / palette / fx — COMPOSER_PLAN §1.5). A
# shot_spec character.action carrying one of these is needs_review:
# there is no pose to drive, and silently mapping one to a preset
# (e.g. amber_panic -> red_emergency, violent_impact -> heavy_crash
# as a POSE) would be a guess. Repair/validation lives in
# script_gen (GOLDEN_VALUE_MAP); this table only records the gap.
VERB_GAPS = (
    "violent_impact",      # physics, not a verb
    "whip_pan_right",      # camera movement, not a verb
    "crash_zoom_in",       # camera movement (label of zoom_in_fast)
    "amber_panic",         # palette/light, not a verb
    "speed_lines",         # fx, not a verb
    "impact_shake",        # fx, not a verb
    "motion_blur_background",  # fx, not a verb
)


def resolve_verb(verb):
    """Resolve one canonical verb string to its pose driver.

    Returns ``{"verb", "preset", "family", "kind", "nearest_preset",
    "needs_review", "reason"}``. Unknown strings yield
    ``needs_review=True`` with preset/family None — never a guessed
    pose. Matching is exact on the normalised token (lowercase,
    spaces/hyphens -> underscore); free-text lines must go through
    :func:`classify_action_family` / choreography first.
    """
    if verb is None:
        return {"verb": None, "preset": None, "family": None, "kind": None,
                "nearest_preset": None, "needs_review": True,
                "reason": "empty verb"}
    key = str(verb).strip().lower().replace(" ", "_").replace("-", "_")
    if not key:
        return {"verb": verb, "preset": None, "family": None, "kind": None,
                "nearest_preset": None, "needs_review": True,
                "reason": "empty verb"}
    if key in VERB_GAPS:
        return {"verb": key, "preset": None, "family": None, "kind": None,
                "nearest_preset": None, "needs_review": True,
                "reason": "not an action verb (physics/camera/palette/fx vocabulary)"}
    entry = VERB_RESOLUTION.get(key)
    if entry is None:
        return {"verb": key, "preset": None, "family": None, "kind": None,
                "nearest_preset": None, "needs_review": True,
                "reason": "verb not in the closed verb enum (no preset, no family)"}
    preset, family, kind, nearest = entry
    return {"verb": key, "preset": preset, "family": family, "kind": kind,
            "nearest_preset": nearest, "needs_review": False, "reason": ""}


def director_verb_keyframes(action_text, current_anim=None):
    """Keyframe driver for an action line or canonical verb.

    Returns ``(kind, family_or_preset, knots)`` where ``kind`` is
    "absolute" (joint keyframes in ``_GESTURE_KEYFRAMES`` / golden
    beats), "blend" (blend-weight knots in ``_BLEND_KEYFRAMES`` over
    the named preset), or ``None`` when no verb driver applies (the
    rig then keeps its existing preset / held-rescue path). The
    generic-anim guard applies to family drivers only: a specific
    preset anim is never overridden by a family line, but a
    canonical golden verb (``fly_forward_east``) DOES drive its
    beat sequence on ``fly_sky`` — that is the verb's own sequence,
    not a family overlay. Pure data + classification; the sampler
    lives in the rig.
    """
    if not action_text:
        return None
    text = str(action_text)
    # Canonical golden verb: exact token (or the spaced phrase) in
    # the staging line. Checked before the family classifier so the
    # "fly" cue inside it cannot downgrade it to locomotion_fast.
    # DRAWPATH-INT (integration fix 5): the golden fixture's real
    # @action staging line never carries the canonical token — it
    # says "flying eastward" (earth_fixture.json / golden_s02
    # fixture camera_plan_block) — so the beat sequence never
    # fired on the real golden path. Accept exactly two same-meaning
    # staging paraphrases of the golden verb, nothing broader:
    # "flying eastward" and "flung forward". Generic "fly" lines
    # still do not match (no bare "fly"/"flying" alternative here).
    low = re.sub(r"\s+", " ", text.strip().lower())
    if (re.search(r"\bfly_forward_east\b", low) or "fly forward east" in low
            or re.search(r"\bflying eastward\b", low)
            or re.search(r"\bflung forward\b", low)):
        if current_anim is None or str(current_anim) in _GENERIC_POSE_ANIMS + ("fly_sky",):
            return ("absolute", "fly_forward_east", _GOLDEN_FLIGHT_KEYFRAMES)
        return None
    if current_anim is not None and str(current_anim) not in _GENERIC_POSE_ANIMS:
        return None
    family = classify_action_family(text)
    if family is None:
        return None
    if family in _GESTURE_KEYFRAMES:
        return ("absolute", family, _GESTURE_KEYFRAMES[family])
    if family in _BLEND_KEYFRAMES:
        return ("blend", _BLEND_PRESET[family], _BLEND_KEYFRAMES[family])
    if family == "point":
        return ("blend", _BLEND_PRESET["point"], None)
    return None


# ── Golden S02 flight beats (earth-s02-golden-shot.md) ───────────────────
# The 4 beats, as (shot-progress u, absolute joint targets). Grounded
# in the rig's existing poses — every number below is copied from a
# compute_pose branch, not invented:
#   beat 1 (u 0.00): walk_casual mid-stride (swing 0 -> hips 1.57,
#     knees via _knee_bend at swing 0, arms 1.62/1.52, dy 0, rot 0.09).
#   beat 2 (u 0.20): sudden-stop plant — feet pinned (walk hips with
#     swing 0), body pitches forward (rot 0.35, from trip_fall's
#     0.20 opening lean), arms FLAIL (shock_jump mid-arc arms
#     -2.35/-1.12 and -0.79/-2.02), crouch dy +26 (shock_jump
#     opening), shocked face (shock_jump modes).
#   beat 3 (u 0.30-0.80): airborne horizontal flight, body leaning
#     east (rot 1.30 — near-horizontal; the draw code treats
#     fly_sky as a full-rotation anim, so leg_rot follows rot and
#     the whole figure lies along the flight path), limbs trailing
#     (arms/legs extended along the body: shoulder/elbow and hip/
#     knee values from freefall's spread limbs, mirrored so both
#     arms sweep BACK), shocked face, horizontal speed-lines fx
#     (the rig's existing "speed_lines" overlay, horizontal).
#     dy -70 lifts the hips clear of the ground plane for the
#     flight; the stage path (cartoon_engine beat path) owns the
#     x 0.30 -> 0.85 traverse — the rig owns only the pose.
#   beat 4 (u 0.90-1.00): impact shake on landing approach — body
#     still near-horizontal with a decaying shudder (rot/dy knots
#     at 0.90 and 1.00 differ by the shake amplitude; the rig's
#     filter turns the knot difference into continuous shake, and
#     the stage dust burst at the feet is drawn by foreground_rig
#     on the beat path, not here).
# The sampler interpolates cosine-eased between knots, so joints are
# continuous across every beat boundary: the stop beat reads as a
# pose change + the stage velocity step, never as a joint pop.
# Feet: beats 1-2 are foot-clamped by the rig (lower foot on the
# planted line); beats 3-4 are airborne (fly_sky is in
# AIRBORNE_VERBS) and exempt.
_GOLDEN_FLIGHT_KEYFRAMES = (
    (0.00, {"l_sh": 1.62, "l_el": 1.34, "r_sh": 1.52, "r_el": 1.24,
            "l_hip": 1.57, "l_kn": 1.89, "r_hip": 1.57, "r_kn": 1.89,
            "dy": 0.0, "rot": 0.09, "head_tilt": 0.0,
            "eye_mode": "normal", "brow_mode": "happy",
            "mouth_mode": "talk_pulse", "fx": None}),
    (0.20, {"l_sh": -2.35, "l_el": -1.12, "r_sh": -0.79, "r_el": -2.02,
            "l_hip": 2.12, "l_kn": 1.08, "r_hip": 1.02, "r_kn": 2.06,
            "dy": 26.0, "rot": 0.35, "head_tilt": 0.11,
            "eye_mode": "wide", "brow_mode": "shocked",
            "mouth_mode": "open_shock", "fx": "shock_lines"}),
    # Mid-fling knot: the arm sweep from the flail (stop beat) to the
    # trailing flight pose is ~4.6 rad — crossing it in the single
    # 0.20->0.30 segment stepped 1.62 rad/frame (measured), a visible
    # teleport. The sweep is therefore split over two cosine
    # segments (0.20->0.30->0.40, peak step ~0.85 rad/frame): the
    # flight pose is fully formed by u=0.40 and the body is already
    # rotating at u=0.30, so the golden timing (flight 0.3-0.8)
    # still reads. Both arms trail in the flight knots (values from
    # fly_sky's own trailing arm, 2.20/2.70, mirrored to the right
    # arm), so in world space both hands sit behind the body once
    # rot pitches the torso horizontal.
    (0.30, {"l_sh": 0.05, "l_el": 0.15, "r_sh": -0.12, "r_el": -0.35,
            "l_hip": 2.00, "l_kn": 1.75, "r_hip": 1.10, "r_kn": 1.90,
            "dy": -22.0, "rot": 0.85, "head_tilt": 0.0,
            "eye_mode": "wide", "brow_mode": "shocked",
            "mouth_mode": "open_shock", "fx": "speed_lines"}),
    (0.40, {"l_sh": 2.20, "l_el": 2.70, "r_sh": 1.95, "r_el": 2.45,
            "l_hip": 1.90, "l_kn": 2.45, "r_hip": 1.20, "r_kn": 1.75,
            "dy": -70.0, "rot": 1.30, "head_tilt": -0.10,
            "eye_mode": "wide", "brow_mode": "shocked",
            "mouth_mode": "open_shock", "fx": "speed_lines"}),
    (0.80, {"l_sh": 2.20, "l_el": 2.70, "r_sh": 1.95, "r_el": 2.45,
            "l_hip": 1.90, "l_kn": 2.45, "r_hip": 1.20, "r_kn": 1.75,
            "dy": -70.0, "rot": 1.30, "head_tilt": -0.10,
            "eye_mode": "wide", "brow_mode": "shocked",
            "mouth_mode": "open_shock", "fx": "speed_lines"}),
    (0.90, {"l_sh": 2.10, "l_el": 2.60, "r_sh": 2.05, "r_el": 2.55,
            "l_hip": 1.85, "l_kn": 2.40, "r_hip": 1.25, "r_kn": 1.80,
            "dy": -58.0, "rot": 1.24, "head_tilt": -0.06,
            "eye_mode": "wide", "brow_mode": "shocked",
            "mouth_mode": "open_shock", "fx": "speed_lines"}),
    (1.00, {"l_sh": 2.30, "l_el": 2.80, "r_sh": 1.85, "r_el": 2.35,
            "l_hip": 1.95, "l_kn": 2.50, "r_hip": 1.15, "r_kn": 1.70,
            "dy": -64.0, "rot": 1.34, "head_tilt": -0.12,
            "eye_mode": "wide", "brow_mode": "shocked",
            "mouth_mode": "open_shock", "fx": "speed_lines"}),
)


def director_golden_flight_keyframes(action_text, current_anim=None):
    """Golden beat sequence for a staging line, or ``None``.

    Thin wrapper over :func:`director_verb_keyframes` for callers
    (and probes) that only care about the golden verb. Returns
    ``(verb, keyframes)`` or ``None``.
    """
    resolved = director_verb_keyframes(action_text, current_anim=current_anim)
    if resolved is None or resolved[0] != "absolute" or resolved[1] != "fly_forward_east":
        return None
    return resolved[1], resolved[2]


def list_verb_coverage():
    """Full verb -> driver table for probes/reports.

    Returns a list of ``(verb, preset, family, kind, nearest_preset,
    needs_review)`` covering every ANIM_PRESETS verb, every family
    verb, every bare-verb alias, the golden verb, and every
    needs_review gap token. Sorted by verb for stable reports.
    """
    rows = []
    for verb in sorted(VERB_RESOLUTION):
        preset, family, kind, nearest = VERB_RESOLUTION[verb]
        rows.append((verb, preset, family, kind, nearest, False))
    for gap in VERB_GAPS:
        rows.append((gap, None, None, None, None, True))
    return rows


def _assemble_rig_bundle(
    full_inner: str,
    raw_layers: dict,
    pivots: dict,
    eyes: list,
    head_col: str,
    is_back: bool = False,
    flip_x: bool = False,
    clip_defs: str = "",
    has_wings: bool = False,
) -> dict:
    """Wrap both composite SVG and articulated skeletal layers (tail, wing_l, wing_r, legs, torso, head) with mirrored pivots if flip_x."""
    layers_svg = {}
    layer_order = []
    # Exact z-depth order for back vs front/side!
    draw_seq = ["wing_l", "wing_r", "legs", "torso", "tail", "head"] if is_back else ["tail", "wing_l", "wing_r", "legs", "torso", "head"]
    for lname in draw_seq:
        xml = str(raw_layers.get(lname) or "").strip()
        if xml:
            layers_svg[lname] = _wrap_svg(xml, clip_defs=clip_defs, flip_x=flip_x)
            layer_order.append(lname)

    out_pivots = {}
    for k, pt in pivots.items():
        if isinstance(pt, (list, tuple)) and len(pt) == 2:
            out_pivots[k] = [round(512.0 - float(pt[0]), 1) if flip_x else round(float(pt[0]), 1), round(float(pt[1]), 1)]

    out_eyes = []
    for e in eyes:
        if isinstance(e, (list, tuple)) and len(e) >= 3:
            out_eyes.append([round(512.0 - float(e[0]), 1) if flip_x else round(float(e[0]), 1), round(float(e[1]), 1), float(e[2])])

    return {
        "full": _wrap_svg(full_inner, clip_defs=clip_defs, flip_x=flip_x),
        "layers": layers_svg,
        "meta": {
            "has_layers": len(layers_svg) > 1,
            "layer_order": layer_order,
            "pivots": out_pivots,
            "eyes": out_eyes,
            "head_col": head_col,
            "is_back": is_back,
            "has_wings": has_wings,
        },
    }


def _build_asian_dragon_svg(c1: str, c2: str, dark: str, facing: str, is_sil: bool) -> str:
    fill1 = "#0b0e1a" if is_sil else c1
    fill2 = "#151c2e" if is_sil else c2
    fill_d = "#070912" if is_sil else dark
    ol = "#7dd3fc" if is_sil else INK
    eye_glow = '<circle cx="232" cy="144" r="10" fill="#fff"/><circle cx="280" cy="144" r="10" fill="#fff"/>' if is_sil else ""

    if facing == "back_ots":
        return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" width="512" height="512">
          <path d="M292 385 Q395 405 426 322 Q445 268 412 225 Q390 280 356 328 Q325 362 280 352 Z" fill="{fill_d}" stroke="{ol}" stroke-width="11" stroke-linejoin="round"/>
          <path d="M412 225 Q456 196 446 154 Q414 176 394 202 Z" fill="{fill2}" stroke="{ol}" stroke-width="9" stroke-linejoin="round"/>
          <path d="M206 198 C164 268, 200 340, 232 418 L294 418 C326 336, 336 266, 304 198 Z" fill="{fill1}" stroke="{ol}" stroke-width="12" stroke-linejoin="round"/>
          <path d="M188 260 L132 288 L152 316 L198 292 Z" fill="{fill_d}" stroke="{ol}" stroke-width="10" stroke-linejoin="round"/>
          <path d="M324 260 L380 288 L360 316 L314 292 Z" fill="{fill_d}" stroke="{ol}" stroke-width="10" stroke-linejoin="round"/>
          <path d="M212 405 L196 456 L226 456 L242 412 Z" fill="{fill_d}" stroke="{ol}" stroke-width="10"/>
          <path d="M300 405 L316 456 L286 456 L270 412 Z" fill="{fill_d}" stroke="{ol}" stroke-width="10"/>
          <polygon points="256,192 238,226 274,226" fill="{fill2}" stroke="{ol}" stroke-width="8"/>
          <polygon points="256,232 236,268 276,268" fill="{fill2}" stroke="{ol}" stroke-width="8"/>
          <polygon points="256,274 236,312 276,312" fill="{fill2}" stroke="{ol}" stroke-width="8"/>
          <polygon points="258,318 240,356 278,356" fill="{fill2}" stroke="{ol}" stroke-width="8"/>
          <path d="M212 108 L168 38 M188 72 L152 72 M176 52 L198 30" fill="none" stroke="{fill2}" stroke-width="14" stroke-linecap="round"/>
          <path d="M212 108 L168 38 M188 72 L152 72 M176 52 L198 30" fill="none" stroke="{ol}" stroke-width="5" stroke-linecap="round"/>
          <path d="M300 108 L344 38 M324 72 L360 72 M336 52 L314 30" fill="none" stroke="{fill2}" stroke-width="14" stroke-linecap="round"/>
          <path d="M300 108 L344 38 M324 72 L360 72 M336 52 L314 30" fill="none" stroke="{ol}" stroke-width="5" stroke-linecap="round"/>
          <path d="M188 158 Q256 218 324 158 Q336 106 256 96 Q176 106 188 158 Z" fill="{fill_d}" stroke="{ol}" stroke-width="11"/>
          <path d="M214 148 Q256 226 298 148 Q276 196 256 206 Q236 196 214 148 Z" fill="{fill2}" stroke="{ol}" stroke-width="8"/>
        </svg>"""
    if facing in ("side_right", "side_left"):
        tf = ' transform="translate(512,0) scale(-1,1)"' if facing == "side_left" else ""
        return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" width="512" height="512"><g{tf}>
          <path d="M188 378 Q86 382 68 294 Q58 242 96 214 Q108 268 136 312 Q162 344 198 340 Z" fill="{fill_d}" stroke="{ol}" stroke-width="11" stroke-linejoin="round"/>
          <path d="M96 214 Q62 184 82 146 Q116 170 120 202 Z" fill="{fill2}" stroke="{ol}" stroke-width="9"/>
          <path d="M216 186 C164 246, 152 346, 206 414 L290 414 C264 334, 276 268, 294 202 Z" fill="{fill1}" stroke="{ol}" stroke-width="12" stroke-linejoin="round"/>
          <path d="M266 212 C242 276, 244 344, 272 406 L290 406 C268 340, 276 270, 294 212 Z" fill="{fill2}" opacity="0.92"/>
          <polygon points="184,218 152,230 176,252" fill="{fill2}" stroke="{ol}" stroke-width="7"/>
          <polygon points="168,266 136,278 162,300" fill="{fill2}" stroke="{ol}" stroke-width="7"/>
          <polygon points="168,318 138,334 168,354" fill="{fill2}" stroke="{ol}" stroke-width="7"/>
          <path d="M276 248 L354 256 L366 286 L338 274 L334 294 L274 276 Z" fill="{fill1}" stroke="{ol}" stroke-width="10" stroke-linejoin="round"/>
          <path d="M242 402 L262 456 L298 456 L282 404 Z" fill="{fill_d}" stroke="{ol}" stroke-width="10"/>
          <path d="M196 402 L182 456 L220 456 L228 406 Z" fill="{fill_d}" stroke="{ol}" stroke-width="10"/>
          <path d="M222 108 Q166 128 156 186 Q194 176 226 196 Z" fill="{fill2}" stroke="{ol}" stroke-width="9"/>
          <path d="M252 106 L206 30 M228 66 L192 64 M218 48 L244 26" fill="none" stroke="{fill2}" stroke-width="14" stroke-linecap="round"/>
          <path d="M252 106 L206 30 M228 66 L192 64 M218 48 L244 26" fill="none" stroke="{ol}" stroke-width="5" stroke-linecap="round"/>
          <path d="M214 134 Q240 94 304 106 L394 128 Q404 150 380 158 L314 158 L368 176 Q344 198 286 188 L228 184 Z" fill="{fill1}" stroke="{ol}" stroke-width="11" stroke-linejoin="round"/>
          <polygon points="326,156 340,174 352,156" fill="#fff" stroke="{ol}" stroke-width="5"/>
          <polygon points="356,156 368,172 378,156" fill="#fff" stroke="{ol}" stroke-width="5"/>
          <ellipse cx="298" cy="128" rx="15" ry="11" fill="#fff" stroke="{ol}" stroke-width="5"/>
          <circle cx="303" cy="128" r="6" fill="{ol}"/>
          <path d="M368 134 Q426 106 446 146 Q456 172 424 186" fill="none" stroke="{fill2}" stroke-width="9" stroke-linecap="round"/>
        </g></svg>"""
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" width="512" height="512">
      <path d="M294 378 Q404 396 426 308 Q442 252 404 214 Q388 268 358 312 Q328 344 292 340 Z" fill="{fill_d}" stroke="{ol}" stroke-width="11" stroke-linejoin="round"/>
      <path d="M404 214 Q448 186 436 142 Q404 166 390 198 Z" fill="{fill2}" stroke="{ol}" stroke-width="9"/>
      <path d="M164 176 L138 142 L176 140 L166 104 L212 118 L256 84 L300 118 L346 104 L336 140 L374 142 L348 176 Z" fill="{fill2}" stroke="{ol}" stroke-width="10" stroke-linejoin="round"/>
      <path d="M214 106 L168 34 M192 68 L154 66 M180 50 L204 26" fill="none" stroke="{fill2}" stroke-width="14" stroke-linecap="round"/>
      <path d="M214 106 L168 34 M192 68 L154 66 M180 50 L204 26" fill="none" stroke="{ol}" stroke-width="5" stroke-linecap="round"/>
      <path d="M298 106 L344 34 M320 68 L358 66 M332 50 L308 26" fill="none" stroke="{fill2}" stroke-width="14" stroke-linecap="round"/>
      <path d="M298 106 L344 34 M320 68 L358 66 M332 50 L308 26" fill="none" stroke="{ol}" stroke-width="5" stroke-linecap="round"/>
      <path d="M204 202 C176 276, 186 350, 212 414 L300 414 C326 350, 336 276, 308 202 Z" fill="{fill1}" stroke="{ol}" stroke-width="12" stroke-linejoin="round"/>
      <path d="M224 214 L288 214 L292 406 L220 406 Z" fill="{fill2}" stroke="{ol}" stroke-width="8"/>
      <path d="M196 238 L128 272 L120 308 L148 294 L154 316 L170 296 L204 274 Z" fill="{fill1}" stroke="{ol}" stroke-width="10" stroke-linejoin="round"/>
      <path d="M316 238 L384 272 L392 308 L364 294 L358 316 L342 296 L308 274 Z" fill="{fill1}" stroke="{ol}" stroke-width="10" stroke-linejoin="round"/>
      <path d="M214 404 L188 462 L212 454 L222 470 L236 452 L248 408 Z" fill="{fill_d}" stroke="{ol}" stroke-width="10" stroke-linejoin="round"/>
      <path d="M298 404 L324 462 L300 454 L290 470 L276 452 L264 408 Z" fill="{fill_d}" stroke="{ol}" stroke-width="10" stroke-linejoin="round"/>
      <path d="M188 148 Q196 96 256 92 Q316 96 324 148 Q334 198 256 210 Q178 198 188 148 Z" fill="{fill1}" stroke="{ol}" stroke-width="12" stroke-linejoin="round"/>
      <ellipse cx="256" cy="182" rx="48" ry="28" fill="{fill_d}" stroke="{ol}" stroke-width="9"/>
      <polygon points="222,190 232,212 242,192" fill="#fff" stroke="{ol}" stroke-width="5"/>
      <polygon points="270,192 280,212 290,190" fill="#fff" stroke="{ol}" stroke-width="5"/>
      {eye_glow or f'<ellipse cx="222" cy="144" rx="16" ry="12" fill="#fff" stroke="{ol}" stroke-width="6"/><ellipse cx="290" cy="144" rx="16" ry="12" fill="#fff" stroke="{ol}" stroke-width="6"/><circle cx="225" cy="144" r="7" fill="{ol}"/><circle cx="287" cy="144" r="7" fill="{ol}"/><path d="M200 124 L240 138" stroke="{ol}" stroke-width="9" stroke-linecap="round"/><path d="M312 124 L272 138" stroke="{ol}" stroke-width="9" stroke-linecap="round"/>'}
      <path d="M208 176 Q142 156 106 196 Q86 220 112 240" fill="none" stroke="{fill2}" stroke-width="9" stroke-linecap="round"/>
      <path d="M304 176 Q370 156 406 196 Q426 220 400 240" fill="none" stroke="{fill2}" stroke-width="9" stroke-linecap="round"/>
    </svg>"""


def _build_snake_svg(c1: str, c2: str, dark: str, facing: str, is_sil: bool) -> str:
    fill1 = "#0b0e1a" if is_sil else c1
    fill2 = "#151c2e" if is_sil else c2
    fill_d = "#070912" if is_sil else dark
    ol = "#7dd3fc" if is_sil else INK

    if facing == "back_ots":
        return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" width="512" height="512">
          <ellipse cx="256" cy="404" rx="134" ry="44" fill="{fill_d}" stroke="{ol}" stroke-width="11"/>
          <ellipse cx="256" cy="368" rx="108" ry="38" fill="{fill1}" stroke="{ol}" stroke-width="11"/>
          <path d="M360 398 Q432 374 440 314 Q414 342 364 358 Z" fill="{fill2}" stroke="{ol}" stroke-width="9" stroke-linejoin="round"/>
          <path d="M168 186 Q152 276 206 364 L306 364 Q360 276 344 186 Q256 124 168 186 Z" fill="{fill1}" stroke="{ol}" stroke-width="12" stroke-linejoin="round"/>
          <path d="M210 198 Q256 236 302 198" fill="none" stroke="{fill2}" stroke-width="14" stroke-linecap="round"/>
          <circle cx="212" cy="196" r="14" fill="none" stroke="{fill2}" stroke-width="9"/><circle cx="300" cy="196" r="14" fill="none" stroke="{fill2}" stroke-width="9"/>
          <path d="M204 148 Q256 76 308 148 Q284 182 256 184 Q228 182 204 148 Z" fill="{fill_d}" stroke="{ol}" stroke-width="11" stroke-linejoin="round"/>
        </svg>"""
    if facing in ("side_right", "side_left"):
        tf = ' transform="translate(512,0) scale(-1,1)"' if facing == "side_left" else ""
        return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" width="512" height="512"><g{tf}>
          <path d="M98 418 Q58 378 86 330 Q108 368 152 382 Z" fill="{fill2}" stroke="{ol}" stroke-width="9" stroke-linejoin="round"/>
          <ellipse cx="236" cy="404" rx="134" ry="42" fill="{fill_d}" stroke="{ol}" stroke-width="11"/>
          <ellipse cx="228" cy="368" rx="102" ry="34" fill="{fill1}" stroke="{ol}" stroke-width="11"/>
          <path d="M188 364 C162 278, 174 190, 232 146 L296 154 C264 218, 256 292, 274 364 Z" fill="{fill1}" stroke="{ol}" stroke-width="12" stroke-linejoin="round"/>
          <path d="M244 176 C224 232, 224 298, 244 358 L272 358 C256 294, 260 228, 284 176 Z" fill="{fill2}" opacity="0.9"/>
          <path d="M214 142 Q238 96 312 108 L392 126 Q400 148 376 156 L306 156 L362 176 Q336 198 278 186 L222 178 Z" fill="{fill1}" stroke="{ol}" stroke-width="11" stroke-linejoin="round"/>
          <polygon points="354,154 362,180 374,154" fill="#fff" stroke="{ol}" stroke-width="5"/>
          <path d="M368 164 L424 176 M424 176 L446 164 M424 176 L444 192" fill="none" stroke="#ef4444" stroke-width="7" stroke-linecap="round"/>
          <ellipse cx="298" cy="128" rx="14" ry="11" fill="#facc15" stroke="{ol}" stroke-width="5"/><ellipse cx="301" cy="128" rx="4" ry="8" fill="{ol}"/>
        </g></svg>"""
    eye_el = '<ellipse cx="230" cy="134" rx="12" ry="8" fill="#fff"/><ellipse cx="282" cy="134" rx="12" ry="8" fill="#fff"/>' if is_sil else f'<ellipse cx="228" cy="134" rx="14" ry="11" fill="#facc15" stroke="{ol}" stroke-width="5"/><ellipse cx="284" cy="134" rx="14" ry="11" fill="#facc15" stroke="{ol}" stroke-width="5"/><ellipse cx="228" cy="134" rx="4" ry="8" fill="{ol}"/><ellipse cx="284" cy="134" rx="4" ry="8" fill="{ol}"/>'
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" width="512" height="512">
      <path d="M376 410 Q442 384 434 322 Q408 358 364 374 Z" fill="{fill2}" stroke="{ol}" stroke-width="9" stroke-linejoin="round"/>
      <ellipse cx="256" cy="408" rx="136" ry="44" fill="{fill_d}" stroke="{ol}" stroke-width="11"/>
      <ellipse cx="256" cy="370" rx="108" ry="38" fill="{fill1}" stroke="{ol}" stroke-width="11"/>
      <path d="M168 188 Q154 278 212 366 L300 366 Q358 278 344 188 Q256 122 168 188 Z" fill="{fill1}" stroke="{ol}" stroke-width="12" stroke-linejoin="round"/>
      <path d="M220 202 L292 202 L294 362 L218 362 Z" fill="{fill2}" stroke="{ol}" stroke-width="7"/>
      <path d="M196 138 Q214 92 256 92 Q298 92 316 138 L296 178 Q256 196 216 178 Z" fill="{fill1}" stroke="{ol}" stroke-width="11" stroke-linejoin="round"/>
      <polygon points="228,176 236,198 244,178" fill="#fff" stroke="{ol}" stroke-width="5"/><polygon points="268,178 276,198 284,176" fill="#fff" stroke="{ol}" stroke-width="5"/>
      <path d="M256 184 L256 226 M256 226 L242 246 M256 226 L270 246" fill="none" stroke="#ef4444" stroke-width="7" stroke-linecap="round"/>
      {eye_el}
    </svg>"""


def _build_myriapod_svg(c1: str, c2: str, dark: str, deep: str, light: str, spec: dict, facing: str, is_sil: bool) -> str:
    """Centipede / Millipede / Caterpillar: multi-segment roof-tile armor plates, 3-joint legs, antennae & venom fangs."""
    fill1 = "#0b0e1a" if is_sil else c1
    fill2 = "#151c2e" if is_sil else c2
    fill_d = "#070912" if is_sil else dark
    fill_dp = "#05070e" if is_sil else deep
    fill_l = "#1e293b" if is_sil else light
    ol = "#7dd3fc" if is_sil else INK
    has_fangs = bool(spec.get("front_pincers")) or str(spec.get("muzzle") or "") == "fangs"

    def _m_leg(x0, y0, x1, y1, x2, y2, col, rivet_col):
        res = (
            f'<line x1="{x0:.1f}" y1="{y0:.1f}" x2="{x1:.1f}" y2="{y1:.1f}" stroke="{ol}" stroke-width="15" stroke-linecap="round"/>'
            f'<line x1="{x0:.1f}" y1="{y0:.1f}" x2="{x1:.1f}" y2="{y1:.1f}" stroke="{col}" stroke-width="6" stroke-linecap="round"/>'
            f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{ol}" stroke-width="13" stroke-linecap="round"/>'
            f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{col}" stroke-width="5" stroke-linecap="round"/>'
            f'<circle cx="{x1:.1f}" cy="{y1:.1f}" r="6.5" fill="{rivet_col}" stroke="{ol}" stroke-width="4"/>'
        )
        if not is_sil:
            res += f'<polygon points="{x2-3:.1f},{y2-3:.1f} {x2+4:.1f},{y2-3:.1f} {x2:.1f},{y2+10:.1f}" fill="{rivet_col}" stroke="{ol}" stroke-width="3"/>'
        return res

    if facing == "back_ots":
        # Rear view: tail cerci in foreground + receding shingle-layered dorsal segments
        segs = ""
        legs = ""
        for idx in range(7):
            frac = idx / 6.0
            cy = 342 - frac * 195
            rx = 74 - frac * 28
            ry = 28 - frac * 8
            for sd in (-1, 1):
                legs += _m_leg(256 + sd * rx * 0.85, cy, 256 + sd * (rx + 46), cy - 12, 256 + sd * (rx + 74), cy + 28, fill_d if idx > 3 else fill1, fill2)
            col_s = fill_d if idx % 2 else fill1
            segs = (
                f'<ellipse cx="256" cy="{cy:.1f}" rx="{rx:.1f}" ry="{ry:.1f}" fill="{col_s}" stroke="{ol}" stroke-width="9"/>'
                + ("" if is_sil else f'<path d="M{256-rx*0.84:.1f},{cy+ry*0.35:.1f} Q256,{cy+ry*0.92:.1f} {256+rx*0.84:.1f},{cy+ry*0.35:.1f}" fill="none" stroke="{fill2}" stroke-width="5" stroke-linecap="round"/>')
                + segs
            )
        tail_fork = (
            f'<path d="M228,354 Q202,418 174,458" fill="none" stroke="{ol}" stroke-width="18" stroke-linecap="round"/>'
            f'<path d="M228,354 Q202,418 174,458" fill="none" stroke="{fill1}" stroke-width="8" stroke-linecap="round"/>'
            f'<path d="M284,354 Q310,418 338,458" fill="none" stroke="{ol}" stroke-width="18" stroke-linecap="round"/>'
            f'<path d="M284,354 Q310,418 338,458" fill="none" stroke="{fill1}" stroke-width="8" stroke-linecap="round"/>'
        )
        return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" width="512" height="512">{legs}{segs}{tail_fork}</svg>'

    if facing in ("side_right", "side_left"):
        tf = ' transform="translate(512,0) scale(-1,1)"' if facing == "side_left" else ""
        # Horizontal undulating 8-segment armor chain walking cleanly right
        back_legs = ""
        front_legs = ""
        segs = ""
        for idx in range(7):
            cx = 92 + idx * 44
            cy = 274 + math.sin(idx * 0.9) * 18
            back_legs += _m_leg(cx - 10, cy + 20, cx - 22, cy + 56, cx - 14, 386, fill_d, fill_d)
            front_legs += _m_leg(cx + 6, cy + 24, cx + 22, cy + 62, cx + 8, 396, fill1, fill2)
            segs += (
                f'<ellipse cx="{cx:.1f}" cy="{cy:.1f}" rx="34" ry="42" fill="{fill1 if idx%2==0 else fill_d}" stroke="{ol}" stroke-width="9"/>'
                + ("" if is_sil else (
                    f'<path d="M{cx-20},{cy-24} Q{cx},{cy-36} {cx+20},{cy-22}" fill="none" stroke="{fill_l}" stroke-width="5" stroke-linecap="round" opacity="0.72"/>'
                    f'<path d="M{cx+24},{cy-22} Q{cx+33},{cy} {cx+24},{cy+24}" fill="none" stroke="{fill2}" stroke-width="5" stroke-linecap="round"/>'
                ))
            )
        tail_fork = (
            f'<path d="M68,284 Q34,256 26,222" fill="none" stroke="{ol}" stroke-width="15" stroke-linecap="round"/>'
            f'<path d="M68,284 Q34,256 26,222" fill="none" stroke="{fill1}" stroke-width="7" stroke-linecap="round"/>'
            f'<path d="M68,296 Q32,324 28,360" fill="none" stroke="{ol}" stroke-width="15" stroke-linecap="round"/>'
            f'<path d="M68,296 Q32,324 28,360" fill="none" stroke="{fill2}" stroke-width="7" stroke-linecap="round"/>'
        )
        # Integrated flat-oval head on right with compound eyes, antennae & curved venom pincers
        hx, hy = 408, 266
        head = (
            f'<path d="M{hx+18},{hy-24} Q{hx+56},{hy-86} {hx+88},{hy-112}" fill="none" stroke="{ol}" stroke-width="14" stroke-linecap="round"/>'
            f'<path d="M{hx+18},{hy-24} Q{hx+56},{hy-86} {hx+88},{hy-112}" fill="none" stroke="{fill2}" stroke-width="6" stroke-linecap="round"/>'
            f'<ellipse cx="{hx}" cy="{hy}" rx="44" ry="34" fill="{fill1}" stroke="{ol}" stroke-width="10"/>'
        )
        if has_fangs:
            head += f'<path d="M{hx+32},{hy+8} Q{hx+74},{hy+6} {hx+82},{hy-16} Q{hx+60},{hy-2} {hx+34},{hy-4} Z" fill="{fill_dp}" stroke="{ol}" stroke-width="6"/>'
        if not is_sil:
            for dx_e, dy_e in ((-8, -8), (4, -14), (16, -6), (6, 2)):
                head += f'<circle cx="{hx+12+dx_e}" cy="{hy+dy_e}" r="4.5" fill="{ol}"/><circle cx="{hx+11+dx_e}" cy="{hy+dy_e-1}" r="1.5" fill="#fff"/>'
        else:
            head += f'<circle cx="{hx+20}" cy="{hy-8}" r="7" fill="#fff"/>'
        shadow = "" if is_sil else '<ellipse cx="256" cy="404" rx="188" ry="16" fill="#000" opacity="0.22"/>'
        return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" width="512" height="512"><g{tf}>{shadow}{back_legs}{tail_fork}{segs}{front_legs}{head}</g></svg>'

    # FRONT VIEW: Towering S-wave crawler head facing camera + fangs + compound eyes + 7 leg pairs
    shadow = "" if is_sil else '<ellipse cx="256" cy="446" rx="134" ry="17" fill="#000" opacity="0.24"/>'
    legs_svg = ""
    segs_svg = ""
    n_seg = 7
    for idx in range(n_seg - 1, -1, -1):
        frac = idx / (n_seg - 1)
        cx = 256 + math.sin(idx * 0.75) * 18
        cy = 188 + frac * 222
        rx = 66 - frac * 24
        ry = 28 - frac * 7
        for sd in (-1, 1):
            is_rear = idx >= 4
            legs_svg += _m_leg(
                cx + sd * (rx * 0.84), cy,
                cx + sd * (rx + 56 - frac * 14), cy - 16,
                cx + sd * (rx + 84 - frac * 16), cy + 32,
                fill_d if is_rear else fill1,
                fill_d if is_rear else fill2,
            )
        segs_svg += (
            f'<ellipse cx="{cx:.1f}" cy="{cy:.1f}" rx="{rx:.1f}" ry="{ry:.1f}" fill="{fill_d if idx%2 else fill1}" stroke="{ol}" stroke-width="10"/>'
            + ("" if is_sil else (
                f'<path d="M{cx-rx*0.84:.1f},{cy+ry*0.30:.1f} Q{cx:.1f},{cy+ry*0.92:.1f} {cx+rx*0.84:.1f},{cy+ry*0.30:.1f}" fill="none" stroke="{fill2}" stroke-width="5" stroke-linecap="round"/>'
                f'<ellipse cx="{cx-rx*0.24:.1f}" cy="{cy-ry*0.42:.1f}" rx="{rx*0.36:.1f}" ry="{ry*0.18:.1f}" fill="{fill_l}" opacity="0.58"/>'
            ))
        )
    # Prominent integrated flat-oval head facing front
    hx, hy = 256, 136
    head_svg = ""
    for sd in (-1, 1):
        head_svg += (
            f'<path d="M{hx+sd*24},{hy-22} Q{hx+sd*84},{hy-78} {hx+sd*136},{hy-88}" fill="none" stroke="{ol}" stroke-width="15" stroke-linecap="round"/>'
            f'<path d="M{hx+sd*24},{hy-22} Q{hx+sd*84},{hy-78} {hx+sd*136},{hy-88}" fill="none" stroke="{fill2}" stroke-width="6" stroke-linecap="round"/>'
        )
        if has_fangs:
            head_svg += f'<path d="M{hx+sd*36},{hy+14} Q{hx+sd*58},{hy+56} {hx+sd*12},{hy+64} Q{hx+sd*28},{hy+42} {hx+sd*16},{hy+18} Z" fill="{fill_dp}" stroke="{ol}" stroke-width="7" stroke-linejoin="round"/>'
    head_svg += f'<ellipse cx="{hx}" cy="{hy}" rx="64" ry="44" fill="{fill1}" stroke="{ol}" stroke-width="11"/>'
    if not is_sil:
        head_svg += f'<ellipse cx="{hx-16}" cy="{hy-18}" rx="28" ry="10" fill="{fill_l}" opacity="0.68"/>'
        for sd in (-1, 1):
            for dx_e, dy_e in ((0, 0), (-9, -7), (7, -8)):
                ex, ey = hx + sd * 36 + dx_e, hy - 6 + dy_e
                head_svg += f'<circle cx="{ex}" cy="{ey}" r="5" fill="{ol}"/><circle cx="{ex-1.5}" cy="{ey-1.5}" r="1.6" fill="#fff"/>'
    else:
        head_svg += f'<circle cx="{hx-28}" cy="{hy-6}" r="10" fill="#fff"/><circle cx="{hx+28}" cy="{hy-6}" r="10" fill="#fff"/>'
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" width="512" height="512">{shadow}{legs_svg}{segs_svg}{head_svg}</svg>'


def _build_long_neck_svg(c1: str, c2: str, dark: str, light: str, spec: dict, facing: str, is_sil: bool) -> str:
    """Giraffe / Brachiosaurus / Llama: tall curved spotted neck, compact body, 4 long legs & ossicones/crest."""
    fill1 = "#0b0e1a" if is_sil else c1
    fill2 = "#151c2e" if is_sil else c2
    fill_d = "#070912" if is_sil else dark
    fill_l = "#1e293b" if is_sil else light
    ol = "#7dd3fc" if is_sil else INK
    is_back = (facing == "back_ots")
    side_dir = 1 if facing == "side_right" else (-1 if facing == "side_left" else 0)
    hoof = "#1e293b" if not is_sil else fill_d
    pat = str(spec.get("body_pattern") or "giraffe_spots")

    def _tall_leg(x0, y0, x1, y1, col):
        return (
            f'<line x1="{x0:.1f}" y1="{y0:.1f}" x2="{x1:.1f}" y2="{y1:.1f}" stroke="{ol}" stroke-width="26" stroke-linecap="round"/>'
            f'<line x1="{x0:.1f}" y1="{y0:.1f}" x2="{x1:.1f}" y2="{y1:.1f}" stroke="{col}" stroke-width="14" stroke-linecap="round"/>'
            f'<rect x="{x1-11:.1f}" y="{y1-10:.1f}" width="22" height="18" rx="6" fill="{hoof}" stroke="{ol}" stroke-width="6"/>'
        )

    bx, by, rx, ry = (218, 318, 86, 56) if side_dir != 0 else (256, 336, 78, 60)
    hx, hy = (324, 108) if side_dir != 0 else (256, 104)
    legs_b = _tall_leg(bx - rx * 0.65, by + 26, bx - rx * 0.70, 444, fill_d) + _tall_leg(bx + rx * 0.65, by + 26, bx + rx * 0.70, 444, fill_d)
    legs_f = _tall_leg(bx - rx * 0.36, by + 32, bx - rx * 0.38, 452, fill1) + _tall_leg(bx + rx * 0.38, by + 32, bx + rx * 0.40, 452, fill1)
    neck = (
        f'<path d="M{bx+(rx*0.42 if side_dir else -22):.1f},{by-12} Q{(bx+hx)*0.5+14:.1f},212 {hx-18:.1f},{hy+18} '
        f'L{hx+20:.1f},{hy+18} Q{(bx+hx)*0.5+38:.1f},216 {bx+(rx*0.78 if side_dir else 22):.1f},{by+10} Z" '
        f'fill="{fill1}" stroke="{ol}" stroke-width="11" stroke-linejoin="round"/>'
    )
    tail = f'<path d="M{bx-rx*0.86:.1f},{by-6} Q{bx-rx*1.22:.1f},{by+34} {bx-rx*1.1:.1f},{by+78}" fill="none" stroke="{ol}" stroke-width="10" stroke-linecap="round"/><ellipse cx="{bx-rx*1.1:.1f}" cy="{by+84}" rx="10" ry="14" fill="{fill2}" stroke="{ol}" stroke-width="6"/>'
    body = f'<ellipse cx="{bx}" cy="{by}" rx="{rx}" ry="{ry}" fill="{fill1}" stroke="{ol}" stroke-width="11"/>'
    spots = ""
    if not is_sil and pat in ("giraffe_spots", "spots", "cow_spots"):
        for sx, sy, sr in ((bx - 28, by - 12, 14), (bx + 18, by + 8, 16), (bx - 4, by - 26, 11), ((bx + hx) * 0.5 + 14, 210, 12), ((bx + hx) * 0.5 + 24, 162, 10)):
            spots += f'<circle cx="{sx:.1f}" cy="{sy:.1f}" r="{sr}" fill="{fill2}" opacity="0.88"/>'
    horns = "".join(
        f'<line x1="{hx+sd*16}" y1="{hy-26}" x2="{hx+sd*22}" y2="{hy-58}" stroke="{ol}" stroke-width="12" stroke-linecap="round"/><circle cx="{hx+sd*22}" cy="{hy-60}" r="9" fill="{fill2}" stroke="{ol}" stroke-width="5"/>'
        for sd in ((-1,) if side_dir else (-1, 1))
    )
    head_el = f'<ellipse cx="{hx + (16 if side_dir else 0)}" cy="{hy}" rx="{42 if side_dir else 38}" ry="30" fill="{fill_d if is_back else fill1}" stroke="{ol}" stroke-width="10"/>'
    if not is_back:
        ex_s = hx + 28 if side_dir else hx - 16
        head_el += (f'<circle cx="{ex_s}" cy="{hy-6}" r="7" fill="#fff"/>' if is_sil else (
            f'<circle cx="{ex_s}" cy="{hy-8}" r="9" fill="#fff" stroke="{ol}" stroke-width="4"/><circle cx="{ex_s+2}" cy="{hy-8}" r="4.5" fill="{ol}"/>'
            + ("" if side_dir else f'<circle cx="{hx+16}" cy="{hy-8}" r="9" fill="#fff" stroke="{ol}" stroke-width="4"/><circle cx="{hx+14}" cy="{hy-8}" r="4.5" fill="{ol}"/>')
        ))
    shadow = "" if is_sil else f'<ellipse cx="{bx}" cy="456" rx="{rx*1.1:.1f}" ry="16" fill="#000" opacity="0.22"/>'
    tf = ' transform="translate(512,0) scale(-1,1)"' if facing == "side_left" else ""
    stack = f"{shadow}{tail}{legs_b}{neck}{body}{spots}{legs_f}{horns}{head_el}"
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" width="512" height="512"><g{tf}>{stack}</g></svg>'


def _build_reptile_long_svg(c1: str, c2: str, dark: str, light: str, spec: dict, facing: str, is_sil: bool) -> str:
    """Crocodile / Lizard / Chameleon: armored horizontal body, dorsal scutes, splayed clawed legs & toothy snout."""
    fill1 = "#0b0e1a" if is_sil else c1
    fill2 = "#151c2e" if is_sil else c2
    fill_d = "#070912" if is_sil else dark
    fill_l = "#1e293b" if is_sil else light
    ol = "#7dd3fc" if is_sil else INK
    is_back = (facing == "back_ots")
    side_dir = 1 if facing == "side_right" else (-1 if facing == "side_left" else 0)
    shadow = "" if is_sil else '<ellipse cx="256" cy="404" rx="164" ry="17" fill="#000" opacity="0.22"/>'

    if side_dir != 0:
        tf = ' transform="translate(512,0) scale(-1,1)"' if facing == "side_left" else ""
        tail = f'<path d="M124,316 Q46,322 22,284 Q66,274 128,284 Z" fill="{fill_d}" stroke="{ol}" stroke-width="10" stroke-linejoin="round"/>'
        scutes = "".join(f'<polygon points="{tx},{258} {tx+14},{232} {tx+28},{258}" fill="{fill2}" stroke="{ol}" stroke-width="6"/>' for tx in (94, 134, 174, 214, 254))
        legs_b = f'<path d="M168,324 L152,388 L178,392" fill="none" stroke="{ol}" stroke-width="24" stroke-linecap="round"/><path d="M168,324 L152,388 L178,392" fill="none" stroke="{fill_d}" stroke-width="12" stroke-linecap="round"/>'
        legs_f = f'<path d="M294,324 L288,394 L318,396" fill="none" stroke="{ol}" stroke-width="26" stroke-linecap="round"/><path d="M294,324 L288,394 L318,396" fill="none" stroke="{fill1}" stroke-width="14" stroke-linecap="round"/>'
        body = f'<ellipse cx="222" cy="306" rx="116" ry="50" fill="{fill1}" stroke="{ol}" stroke-width="11"/>'
        snout = (
            f'<path d="M294,274 Q332,250 364,274 L466,282 Q478,298 462,312 L338,314 L448,324 Q436,342 356,338 L296,332 Z" '
            f'fill="{fill1}" stroke="{ol}" stroke-width="10" stroke-linejoin="round"/>'
        )
        teeth = "" if is_sil else "".join(f'<polygon points="{tx},312 {tx+6},325 {tx+12},312" fill="#fff" stroke="{ol}" stroke-width="3"/>' for tx in (368, 392, 416, 440))
        eye = f'<circle cx="348" cy="268" r="12" fill="#fff" stroke="{ol}" stroke-width="5"/><circle cx="352" cy="268" r="5" fill="{ol}"/>' if not is_sil else '<circle cx="348" cy="268" r="9" fill="#fff"/>'
        return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" width="512" height="512"><g{tf}>{shadow}{tail}{scutes}{legs_b}{body}{legs_f}{snout}{teeth}{eye}</g></svg>'

    # Front / Back splayed crocodile view
    legs = ""
    for sd in (-1, 1):
        legs += f'<path d="M{256+sd*74},{316} L{256+sd*124},{334} L{256+sd*118},{394}" fill="none" stroke="{ol}" stroke-width="28" stroke-linecap="round" stroke-linejoin="round"/>'
        legs += f'<path d="M{256+sd*74},{316} L{256+sd*124},{334} L{256+sd*118},{394}" fill="none" stroke="{fill1}" stroke-width="14" stroke-linecap="round" stroke-linejoin="round"/>'
    body = f'<ellipse cx="256" cy="306" rx="98" ry="74" fill="{fill_d if is_back else fill1}" stroke="{ol}" stroke-width="11"/>'
    if is_back:
        tail = f'<path d="M236,340 Q256,436 276,340 Z" fill="{fill_d}" stroke="{ol}" stroke-width="10"/>'
        scutes = "".join(f'<polygon points="240,{238+i*32} 256,{214+i*32} 272,{238+i*32}" fill="{fill2}" stroke="{ol}" stroke-width="6"/>' for i in range(4))
        return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" width="512" height="512">{shadow}{legs}{body}{tail}{scutes}</svg>'
    belly = "" if is_sil else f'<ellipse cx="256" cy="322" rx="64" ry="52" fill="{fill2}" opacity="0.9"/>'
    snout = f'<path d="M188,248 Q256,192 324,248 L312,304 Q256,332 200,304 Z" fill="{fill1}" stroke="{ol}" stroke-width="11" stroke-linejoin="round"/>'
    teeth = "" if is_sil else "".join(f'<polygon points="{tx},306 {tx+8},324 {tx+16},306" fill="#fff" stroke="{ol}" stroke-width="3.5"/>' for tx in (212, 240, 268, 294))
    eyes = (
        '<circle cx="222" cy="224" r="11" fill="#fff"/><circle cx="290" cy="224" r="11" fill="#fff"/>' if is_sil else
        f'<circle cx="222" cy="224" r="15" fill="#fff" stroke="{ol}" stroke-width="5"/><circle cx="224" cy="224" r="6" fill="{ol}"/>'
        f'<circle cx="290" cy="224" r="15" fill="#fff" stroke="{ol}" stroke-width="5"/><circle cx="288" cy="224" r="6" fill="{ol}"/>'
    )
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" width="512" height="512">{shadow}{legs}{body}{belly}{snout}{teeth}{eyes}</svg>'


def _build_aquatic_streamline_svg(c1: str, c2: str, dark: str, light: str, facing: str, is_sil: bool) -> str:
    """Whale / Dolphin / Stingray streamlined marine body + dorsal fin + pectoral flippers + tail fluke."""
    fill1 = "#0b0e1a" if is_sil else c1
    fill2 = "#151c2e" if is_sil else c2
    fill_d = "#070912" if is_sil else dark
    fill_l = "#1e293b" if is_sil else light
    ol = "#7dd3fc" if is_sil else INK
    is_back = (facing == "back_ots")
    side_dir = 1 if facing == "side_right" else (-1 if facing == "side_left" else 0)
    if side_dir != 0:
        tf = ' transform="translate(512,0) scale(-1,1)"' if facing == "side_left" else ""
        fluke = f'<path d="M112,286 L46,232 Q74,274 68,288 Q74,302 46,344 Z" fill="{fill_d}" stroke="{ol}" stroke-width="10" stroke-linejoin="round"/>'
        dorsal = f'<path d="M236,214 Q248,144 282,138 Q272,188 286,214 Z" fill="{fill1}" stroke="{ol}" stroke-width="10" stroke-linejoin="round"/>'
        body = f'<path d="M96,288 C134,196 368,184 428,274 C446,306 406,356 268,358 C172,358 122,324 96,288 Z" fill="{fill1}" stroke="{ol}" stroke-width="11"/>'
        belly = "" if is_sil else f'<path d="M148,318 Q286,358 416,306 Q364,352 256,354 Q182,352 148,318 Z" fill="{fill2}" opacity="0.92"/>'
        pec = f'<path d="M268,324 Q242,392 204,388 Q226,348 242,322 Z" fill="{fill1}" stroke="{ol}" stroke-width="9" stroke-linejoin="round"/>'
        eye = f'<circle cx="376" cy="272" r="9" fill="#fff"/>' if is_sil else f'<circle cx="376" cy="272" r="12" fill="#fff" stroke="{ol}" stroke-width="4.5"/><circle cx="379" cy="272" r="5" fill="{ol}"/>'
        return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" width="512" height="512"><g{tf}>{fluke}{dorsal}{body}{belly}{pec}{eye}</g></svg>'
    dorsal = f'<path d="M242,206 L256,126 L270,206 Z" fill="{fill1}" stroke="{ol}" stroke-width="10" stroke-linejoin="round"/>'
    flips = "".join(f'<path d="M{256+sd*86},304 Q{256+sd*164},356 {256+sd*156},396 Q{256+sd*104},368 {256+sd*74},328 Z" fill="{fill1}" stroke="{ol}" stroke-width="10" stroke-linejoin="round"/>' for sd in (-1, 1))
    body = f'<ellipse cx="256" cy="290" rx="108" ry="86" fill="{fill_d if is_back else fill1}" stroke="{ol}" stroke-width="11"/>'
    if is_back:
        fluke = f'<path d="M256,352 L194,424 L256,396 L318,424 Z" fill="{fill_d}" stroke="{ol}" stroke-width="10" stroke-linejoin="round"/>'
        return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" width="512" height="512">{dorsal}{flips}{body}{fluke}</svg>'
    belly = "" if is_sil else f'<ellipse cx="256" cy="316" rx="76" ry="52" fill="{fill2}" opacity="0.92"/>'
    eyes = '<circle cx="204" cy="274" r="10" fill="#fff"/><circle cx="308" cy="274" r="10" fill="#fff"/>' if is_sil else f'<circle cx="204" cy="274" r="13" fill="#fff" stroke="{ol}" stroke-width="5"/><circle cx="206" cy="274" r="6" fill="{ol}"/><circle cx="308" cy="274" r="13" fill="#fff" stroke="{ol}" stroke-width="5"/><circle cx="306" cy="274" r="6" fill="{ol}"/>'
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" width="512" height="512">{dorsal}{flips}{body}{belly}{eyes}</svg>'


def _build_winged_insect_svg(c1: str, c2: str, dark: str, light: str, spec: dict, facing: str, is_sil: bool) -> str:
    """Butterfly / Mantis / Dragonfly: multi-lobed patterned wings, antennae, thorax+abdomen, jointed insect legs."""
    fill1 = "#0b0e1a" if is_sil else c1
    fill2 = "#151c2e" if is_sil else c2
    fill_d = "#070912" if is_sil else dark
    ol = "#7dd3fc" if is_sil else INK
    is_back = (facing == "back_ots")
    side_dir = 1 if facing == "side_right" else (-1 if facing == "side_left" else 0)
    wings = ""
    if side_dir != 0:
        tf = ' transform="translate(512,0) scale(-1,1)"' if facing == "side_left" else ""
        wings = f'<path d="M238,246 Q142,84 82,146 Q68,236 226,274 Z" fill="{fill1}" stroke="{ol}" stroke-width="10"/><path d="M226,284 Q124,296 112,356 Q168,386 232,304 Z" fill="{fill2}" stroke="{ol}" stroke-width="9"/>'
        body = f'<ellipse cx="256" cy="296" rx="68" ry="26" fill="{fill_d}" stroke="{ol}" stroke-width="10"/><circle cx="328" cy="252" r="34" fill="{fill1}" stroke="{ol}" stroke-width="10"/>'
        ant = f'<path d="M342,222 Q368,162 404,148" fill="none" stroke="{ol}" stroke-width="9" stroke-linecap="round"/>'
        eye = '<circle cx="342" cy="244" r="9" fill="#fff"/>' if is_sil else f'<circle cx="342" cy="244" r="12" fill="#fff" stroke="{ol}" stroke-width="4.5"/><circle cx="345" cy="244" r="5" fill="{ol}"/>'
        return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" width="512" height="512"><g{tf}>{wings}{body}{ant}{eye}</g></svg>'
    for sd in (-1, 1):
        wings += (
            f'<path d="M{256+sd*18},248 C{256+sd*112},92 {256+sd*228},106 {256+sd*208},224 C{256+sd*188},286 {256+sd*86},284 {256+sd*18},272 Z" fill="{fill1}" stroke="{ol}" stroke-width="10"/>'
            f'<path d="M{256+sd*16},282 C{256+sd*148},296 {256+sd*176},412 {256+sd*96},422 C{256+sd*48},414 {256+sd*24},356 {256+sd*14},306 Z" fill="{fill2}" stroke="{ol}" stroke-width="10"/>'
            + ("" if is_sil else f'<circle cx="{256+sd*136}" cy="196" r="26" fill="{fill2}" stroke="{ol}" stroke-width="5" opacity="0.88"/>')
        )
    thorax = f'<ellipse cx="256" cy="306" rx="28" ry="74" fill="{fill_d}" stroke="{ol}" stroke-width="10"/><circle cx="256" cy="206" r="36" fill="{fill_d if is_back else fill1}" stroke="{ol}" stroke-width="10"/>'
    ant = "".join(f'<path d="M{256+sd*14},174 Q{256+sd*48},104 {256+sd*78},92" fill="none" stroke="{ol}" stroke-width="9" stroke-linecap="round"/><circle cx="{256+sd*78}" cy="92" r="8" fill="{fill2}" stroke="{ol}" stroke-width="4"/>' for sd in (-1, 1))
    eyes = "" if is_back else ('<circle cx="238" cy="200" r="8" fill="#fff"/><circle cx="274" cy="200" r="8" fill="#fff"/>' if is_sil else f'<circle cx="238" cy="200" r="10" fill="#fff" stroke="{ol}" stroke-width="4"/><circle cx="239" cy="200" r="4.5" fill="{ol}"/><circle cx="274" cy="200" r="10" fill="#fff" stroke="{ol}" stroke-width="4"/><circle cx="273" cy="200" r="4.5" fill="{ol}"/>')
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" width="512" height="512">{wings}{thorax}{ant}{eyes}</svg>'


def _build_jellyfish_svg(c1: str, c2: str, dark: str, light: str, facing: str, is_sil: bool) -> str:
    """Glowing dome jellyfish with scalloped rim & trailing ribbon tentacles."""
    fill1 = "#0b0e1a" if is_sil else c1
    fill2 = "#151c2e" if is_sil else c2
    fill_l = "#1e293b" if is_sil else light
    ol = "#7dd3fc" if is_sil else INK
    is_back = (facing == "back_ots")
    tents = ""
    for i in range(6):
        ox = 156 + i * 40
        tents += f'<path d="M{ox},264 Q{ox-24},332 {ox+16},388 Q{ox-18},426 {ox+10},462" fill="none" stroke="{ol}" stroke-width="20" stroke-linecap="round"/><path d="M{ox},264 Q{ox-24},332 {ox+16},388 Q{ox-18},426 {ox+10},462" fill="none" stroke="{fill2 if i%2 else fill1}" stroke-width="10" stroke-linecap="round"/>'
    bell = f'<path d="M126,256 C126,112 386,112 386,256 Q344,284 300,260 Q256,286 212,260 Q168,284 126,256 Z" fill="{fill1}" stroke="{ol}" stroke-width="11" stroke-linejoin="round"/>'
    glow = "" if is_sil else f'<ellipse cx="218" cy="172" rx="44" ry="18" fill="{fill_l}" opacity="0.65"/><circle cx="308" cy="186" r="16" fill="{fill2}" opacity="0.72"/><circle cx="282" cy="148" r="10" fill="{fill2}" opacity="0.72"/>'
    eyes = "" if is_back else ('<circle cx="226" cy="218" r="10" fill="#fff"/><circle cx="286" cy="218" r="10" fill="#fff"/>' if is_sil else f'<circle cx="226" cy="218" r="12" fill="#fff" stroke="{ol}" stroke-width="4"/><circle cx="228" cy="218" r="5" fill="{ol}"/><circle cx="286" cy="218" r="12" fill="#fff" stroke="{ol}" stroke-width="4"/><circle cx="284" cy="218" r="5" fill="{ol}"/>')
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" width="512" height="512">{tents}{bell}{glow}{eyes}</svg>'


def _build_avian_bundle(c1: str, c2: str, dark: str, deep: str, light: str, spec: dict, facing: str, is_sil: bool) -> dict:
    """High-craft Eagle / Owl / Phoenix / Duck / Penguin / Rooster: separate head/tail/limb colors, feathered neck collar, layered flight feathers, hooked raptor beak & gripping talons."""
    def _pick_hex(val, default):
        v = str(val or "").strip()
        return v if re.match(r"^#[0-9a-fA-F]{6}$", v) else default

    hc_raw = _pick_hex(spec.get("head_color"), c1)
    tc_raw = _pick_hex(spec.get("tail_color"), c2)
    lc_raw = _pick_hex(spec.get("limb_color"), "#facc15")
    fill1 = "#0b0e1a" if is_sil else c1
    fill2 = "#151c2e" if is_sil else c2
    fill_d = "#070912" if is_sil else dark
    fill_l = "#1e293b" if is_sil else light
    h_fill = "#0b0e1a" if is_sil else hc_raw
    h_dark = "#070912" if is_sil else _hex_shade(hc_raw, 0.78)
    h_light = "#1e293b" if is_sil else _hex_blend(hc_raw, "#ffffff", 0.4)
    t_fill = "#0b0e1a" if is_sil else tc_raw
    t_dark = "#070912" if is_sil else _hex_shade(tc_raw, 0.78)
    l_fill = "#070912" if is_sil else lc_raw
    ol = "#7dd3fc" if is_sil else INK

    is_back = (facing == "back_ots")
    side_dir = 1 if facing == "side_right" else (-1 if facing == "side_left" else 0)
    muzzle = str(spec.get("muzzle") or "hooked_beak").lower()
    horns = str(spec.get("horns_ears") or "none").lower()
    eye_st = str(spec.get("eye_style") or "fierce").lower()
    w_kind = str(spec.get("wings") or "feathered").lower()
    beak_col = "#facc15" if muzzle == "hooked_beak" else "#f97316"
    beak_d = "#eab308" if muzzle == "hooked_beak" else "#ea580c"

    bx, by, rx, ry = (244, 300, 74, 86) if side_dir != 0 else (256, 304, 82, 84)
    hx, hy, hr = (bx + 26 if side_dir != 0 else 256), 174, 58
    shadow = "" if is_sil else f'<ellipse cx="{bx}" cy="456" rx="{rx*1.12:.1f}" ry="16" fill="#000" opacity="0.24"/>'

    def _draw_bird_leg(x0, y0, x1, y1, col_shin, is_far=False):
        thigh_c = fill_d if is_far else fill1
        shin_c = "#070912" if is_sil else (_hex_shade(lc_raw, 0.72) if is_far else col_shin)
        res = (
            f'<path d="M{x0-18:.1f},{y0:.1f} L{x0+18:.1f},{y0:.1f} L{x1+10:.1f},{y0+32:.1f} L{x1-10:.1f},{y0+32:.1f} Z" fill="{thigh_c}" stroke="{ol}" stroke-width="8" stroke-linejoin="round"/>'
            f'<line x1="{x1:.1f}" y1="{y0+28:.1f}" x2="{x1:.1f}" y2="{y1:.1f}" stroke="{ol}" stroke-width="18" stroke-linecap="round"/>'
            f'<line x1="{x1:.1f}" y1="{y0+28:.1f}" x2="{x1:.1f}" y2="{y1:.1f}" stroke="{shin_c}" stroke-width="8" stroke-linecap="round"/>'
        )
        # 3 gripping sharp talons
        for td in (-18, 0, 18):
            res += (
                f'<path d="M{x1:.1f},{y1:.1f} Q{x1+td*0.7:.1f},{y1+4:.1f} {x1+td:.1f},{y1+14:.1f}" fill="none" stroke="{ol}" stroke-width="11" stroke-linecap="round"/>'
                f'<path d="M{x1:.1f},{y1:.1f} Q{x1+td*0.7:.1f},{y1+4:.1f} {x1+td:.1f},{y1+14:.1f}" fill="none" stroke="{shin_c}" stroke-width="5" stroke-linecap="round"/>'
            )
            if not is_sil:
                res += f'<polygon points="{x1+td-3:.1f},{y1+10:.1f} {x1+td+3:.1f},{y1+10:.1f} {x1+td*1.15:.1f},{y1+20:.1f}" fill="#18181b"/>'
        return res

    if side_dir != 0:
        legs_back = _draw_bird_leg(bx - 16, by + 66, bx - 10, 436, l_fill, is_far=True)
        legs_front = _draw_bird_leg(bx + 18, by + 68, bx + 26, 444, l_fill, is_far=False)
    else:
        # Both legs symmetrical in Front/Back views so left & right thighs match cleanly!
        legs_back = ""
        legs_front = _draw_bird_leg(bx - 32, by + 60, bx - 36, 444, l_fill, is_far=False) + _draw_bird_leg(bx + 32, by + 60, bx + 36, 444, l_fill, is_far=False)

    # Multi-feather layered wings (or flippers for penguin)
    def _draw_feathered_wing(sd=1, profile=False):
        if w_kind == "flippers":
            if profile:
                return f'<path d="M{bx-6},{by-28} Q{bx-34},{by+28} {bx-14},{by+74} Q{bx+12},{by+38} {bx+12},{by-20} Z" fill="{fill_d}" stroke="{ol}" stroke-width="9" stroke-linejoin="round"/>'
            return f'<path d="M{bx+sd*rx*0.86:.1f},{by-34} Q{bx+sd*(rx+42):.1f},{by+24} {bx+sd*(rx+16):.1f},{by+66} Q{bx+sd*(rx-6):.1f},{by+22} {bx+sd*rx*0.76:.1f},{by+14} Z" fill="{fill_d}" stroke="{ol}" stroke-width="9" stroke-linejoin="round"/>'
        if profile:
            # Powerful swept-back folded/soaring raptor wing with scalloped primary feathers
            w = (
                f'<path d="M{bx-8},{by-44} C{bx-98},{by-68} {bx-176},{by-18} {bx-168},{by+36} '
                f'Q{bx-138},{by+48} {bx-128},{by+26} Q{bx-104},{by+52} {bx-92},{by+28} '
                f'Q{bx-66},{by+54} {bx-54},{by+30} Q{bx-24},{by+42} {bx+4},{by+16} Z" '
                f'fill="{fill1}" stroke="{ol}" stroke-width="10" stroke-linejoin="round"/>'
            )
            if not is_sil:
                w += (
                    f'<path d="M{bx-20},{by-32} Q{bx-94},{by-42} {bx-138},{by-8}" fill="none" stroke="{fill_l}" stroke-width="6" stroke-linecap="round" opacity="0.7"/>'
                    f'<line x1="{bx-68}" y1="{by-12}" x2="{bx-126}" y2="{by+22}" stroke="{ol}" stroke-width="4.5" stroke-linecap="round" opacity="0.55"/>'
                    f'<line x1="{bx-52}" y1="{by+2}" x2="{bx-90}" y2="{by+28}" stroke="{ol}" stroke-width="4.5" stroke-linecap="round" opacity="0.55"/>'
                )
            return w
        # Front/Back spread multi-tier eagle wings (4 scalloped primary flight tips per side!)
        sx0 = bx + sd * rx * 0.72
        sy0 = by - 36
        w = (
            f'<path d="M{sx0:.1f},{sy0:.1f} Q{bx+sd*172},{by-124} {bx+sd*228},{by-68} '
            f'Q{bx+sd*214},{by-32} {bx+sd*186},{by-36} Q{bx+sd*204},{by-6} {bx+sd*172},{by-8} '
            f'Q{bx+sd*182},{by+20} {bx+sd*150},{by+14} Q{bx+sd*148},{by+42} {bx+sd*rx*0.66:.1f},{by+24} Z" '
            f'fill="{fill_d if is_back else fill1}" stroke="{ol}" stroke-width="10" stroke-linejoin="round"/>'
        )
        if not is_sil:
            w += (
                f'<path d="M{sx0+sd*14:.1f},{sy0+10:.1f} Q{bx+sd*152},{by-90} {bx+sd*198},{by-58}" fill="none" stroke="{fill_l}" stroke-width="6" stroke-linecap="round" opacity="0.72"/>'
                f'<line x1="{bx+sd*118}" y1="{by-34}" x2="{bx+sd*182}" y2="{by-36}" stroke="{ol}" stroke-width="4.5" stroke-linecap="round" opacity="0.55"/>'
                f'<line x1="{bx+sd*112}" y1="{by-14}" x2="{bx+sd*168}" y2="{by-8}" stroke="{ol}" stroke-width="4.5" stroke-linecap="round" opacity="0.55"/>'
                f'<line x1="{bx+sd*102}" y1="{by+4}" x2="{bx+sd*148}" y2="{by+14}" stroke="{ol}" stroke-width="4.5" stroke-linecap="round" opacity="0.55"/>'
            )
        return w

    wings_l_svg = ""
    wings_r_svg = ""
    if side_dir != 0:
        wings_r_svg = _draw_feathered_wing(1, profile=True)
    else:
        wings_l_svg = _draw_feathered_wing(-1)
        wings_r_svg = _draw_feathered_wing(1)

    # Fanned Tail Feathers (White fan for Bald Eagle!)
    tail_svg = ""
    if side_dir != 0:
        tail_svg = (
            f'<path d="M{bx-rx*0.72:.1f},{by+22} L{bx-156},{by+8} Q{bx-172},{by+38} {bx-146},{by+60} L{bx-138},{by+86} Q{bx-104},{by+82} {bx-rx*0.58:.1f},{by+58} Z" '
            f'fill="{t_fill}" stroke="{ol}" stroke-width="9" stroke-linejoin="round"/>'
            + ("" if is_sil else f'<line x1="{bx-rx*0.7:.1f}" y1="{by+38}" x2="{bx-144}" y2="{by+38}" stroke="{ol}" stroke-width="4.5" stroke-linecap="round" opacity="0.5"/><line x1="{bx-rx*0.66:.1f}" y1="{by+50}" x2="{bx-134}" y2="{by+68}" stroke="{ol}" stroke-width="4.5" stroke-linecap="round" opacity="0.5"/>')
        )
    else:
        for td in (-34, 0, 34):
            tc_use = t_dark if (td != 0 and not is_sil) else t_fill
            tail_svg += f'<ellipse cx="{bx+td}" cy="{by+ry+14}" rx="20" ry="38" transform="rotate({-td*0.55:.1f} {bx+td} {by+ry+14})" fill="{tc_use}" stroke="{ol}" stroke-width="8"/>'

    # Cel-Shaded Proud Avian Breast + Scalloped Chest Feathers inside clipPath
    clip_defs = f'<defs><clipPath id="abclip"><ellipse cx="{bx}" cy="{by}" rx="{rx}" ry="{ry}"/></clipPath><clipPath id="ahclip"><circle cx="{hx}" cy="{hy}" r="{hr}"/></clipPath></defs>'
    inner_body = ""
    if not is_sil:
        inner_body = (
            f'<ellipse cx="{bx}" cy="{by+ry*0.74:.1f}" rx="{rx*1.08:.1f}" ry="{ry*0.55:.1f}" fill="{fill_d}" opacity="0.72"/>'
            f'<ellipse cx="{bx-rx*0.20:.1f}" cy="{by-ry*0.48:.1f}" rx="{rx*0.56:.1f}" ry="{ry*0.24:.1f}" fill="{fill_l}" opacity="0.58"/>'
        )
        if w_kind == "flippers" and not is_back:
            bcx = bx + (18 if side_dir else 0)
            inner_body += f'<ellipse cx="{bcx}" cy="{by+10}" rx="{rx*0.62:.1f}" ry="{ry*0.74:.1f}" fill="#f8fafc" stroke="{ol}" stroke-width="5"/>'
        elif not is_back:
            # Scalloped breast feather plumage lines!
            for row_i, fy in enumerate((by - 18, by + 12, by + 40)):
                off = 16 if (row_i % 2) else 0
                for fx in range(int(bx - rx * 0.56), int(bx + rx * 0.56), 30):
                    inner_body += f'<path d="M{fx+off-12},{fy} Q{fx+off},{fy+14} {fx+off+12},{fy}" fill="none" stroke="{ol}" stroke-width="4.5" stroke-linecap="round" opacity="0.46"/>'
    body_svg = (
        f'<ellipse cx="{bx}" cy="{by}" rx="{rx}" ry="{ry}" fill="{fill_d if is_back else fill1}" stroke="{ol}" stroke-width="11"/>'
        + (f'<g clip-path="url(#abclip)">{inner_body}</g>' if inner_body else "")
        + f'<ellipse cx="{bx}" cy="{by}" rx="{rx}" ry="{ry}" fill="none" stroke="{ol}" stroke-width="11"/>'
    )

    # Head with Feathered Collar Ruff (smooth seamless overlap into chest!)
    collar_pts = []
    for k in range(7):
        px = hx - 39 + k * 13
        py = hy + hr - (2 if k % 2 == 0 else -17)
        collar_pts.append(f"{px:.1f},{py:.1f}")
    neck_ruff = f'<path d="M{hx-42},{hy+18} L' + " L".join(collar_pts) + f' L{hx+42},{hy+18} Z" fill="{h_dark if is_back else h_fill}" stroke="{ol}" stroke-width="9" stroke-linejoin="round"/>'

    crest_svg = ""
    if horns == "crest":
        crest_svg = f'<polygon points="{hx-18},{hy-hr+12} {hx-6},{hy-hr-34} {hx+6},{hy-hr+4} {hx+22},{hy-hr-28} {hx+26},{hy-hr+12}" fill="{h_fill}" stroke="{ol}" stroke-width="8" stroke-linejoin="round"/>'
    elif horns == "owl_tufts":
        for sd in (-1, 1):
            crest_svg += f'<polygon points="{hx+sd*22},{hy-hr+16} {hx+sd*58},{hy-hr-28} {hx+sd*46},{hy-hr+22}" fill="{h_fill}" stroke="{ol}" stroke-width="8" stroke-linejoin="round"/>'

    head_inner = "" if is_sil else f'<ellipse cx="{hx}" cy="{hy+hr*0.72:.1f}" rx="{hr*1.04:.1f}" ry="{hr*0.44:.1f}" fill="{h_dark}" opacity="0.58"/><ellipse cx="{hx-16}" cy="{hy-hr*0.52:.1f}" rx="28" ry="12" fill="{h_light}" opacity="0.72"/>'
    head_svg = (
        neck_ruff + crest_svg
        + f'<circle cx="{hx}" cy="{hy}" r="{hr}" fill="{h_dark if is_back else h_fill}" stroke="{ol}" stroke-width="11"/>'
        + ("" if is_back or is_sil else f'<g clip-path="url(#ahclip)">{head_inner}</g><circle cx="{hx}" cy="{hy}" r="{hr}" fill="none" stroke="{ol}" stroke-width="11"/>')
    )

    eye_coords = []
    if not is_back:
        def _bird_eye(ex, ey):
            if not is_sil:
                eye_coords.append([ex, ey, 13.0])
            if is_sil:
                return f'<ellipse cx="{ex}" cy="{ey}" rx="12" ry="8" fill="#fff"/>'
            e = f'<circle cx="{ex}" cy="{ey}" r="13" fill="#fff" stroke="{ol}" stroke-width="5"/><circle cx="{ex+(2 if side_dir else 0)}" cy="{ey}" r="6.5" fill="{ol}"/><circle cx="{ex-3}" cy="{ey-3.5}" r="2.8" fill="#fff"/>'
            if eye_st == "fierce":
                if side_dir != 0:
                    e += f'<line x1="{ex-13}" y1="{ey-14}" x2="{ex+13}" y2="{ey-6}" stroke="{ol}" stroke-width="7" stroke-linecap="round"/>'
                else:
                    inner_dx = 12 if ex < hx else -12
                    e += f'<line x1="{ex-inner_dx}" y1="{ey-14}" x2="{ex+inner_dx}" y2="{ey-6}" stroke="{ol}" stroke-width="7" stroke-linecap="round"/>'
            return e

        if side_dir != 0:
            head_svg += _bird_eye(hx + 22, hy - 12)
            if muzzle == "hooked_beak":
                head_svg += (
                    f'<path d="M{hx+42},{hy-4} Q{hx+92},{hy-2} {hx+86},{hy+32} Q{hx+70},{hy+18} {hx+42},{hy+18} Z" fill="{beak_col}" stroke="{ol}" stroke-width="7" stroke-linejoin="round"/>'
                    f'<path d="M{hx+44},{hy+16} Q{hx+66},{hy+24} {hx+74},{hy+16}" fill="none" stroke="{ol}" stroke-width="4.5" stroke-linecap="round"/>'
                )
            else:
                head_svg += f'<polygon points="{hx+42},{hy-4} {hx+92},{hy+10} {hx+42},{hy+24}" fill="{beak_col}" stroke="{ol}" stroke-width="7" stroke-linejoin="round"/>'
        else:
            head_svg += _bird_eye(hx - 24, hy - 12) + _bird_eye(hx + 24, hy - 12)
            if muzzle == "hooked_beak":
                head_svg += (
                    f'<path d="M{hx-20},{hy+6} Q{hx},{hy-10} {hx+20},{hy+6} L{hx+14},{hy+24} Q{hx},{hy+46} {hx-14},{hy+24} Z" fill="{beak_col}" stroke="{ol}" stroke-width="7" stroke-linejoin="round"/>'
                    + ("" if is_sil else f'<path d="M{hx-8},{hy+4} Q{hx},{hy} {hx+8},{hy+4}" fill="none" stroke="#fff" stroke-width="3.5" stroke-linecap="round" opacity="0.8"/><path d="M{hx-12},{hy+22} Q{hx},{hy+34} {hx+12},{hy+22}" fill="none" stroke="{beak_d}" stroke-width="4.5"/>')
                )
            else:
                head_svg += f'<ellipse cx="{hx}" cy="{hy+16}" rx="26" ry="14" fill="{beak_col}" stroke="{ol}" stroke-width="7"/><line x1="{hx-18}" y1="{hy+16}" x2="{hx+18}" y2="{hy+16}" stroke="{ol}" stroke-width="4" stroke-linecap="round"/>'

    wings_all = wings_l_svg + wings_r_svg
    if is_back:
        stack = f"{shadow}{legs_back}{wings_all}{body_svg}{tail_svg}{legs_front}{head_svg}"
    else:
        stack = f"{shadow}{tail_svg}{wings_all}{legs_back}{body_svg}{legs_front}{head_svg}"

    pivots = {
        "tail": [bx - rx * 0.65 if side_dir != 0 else bx, by + 38 if side_dir != 0 else by + ry * 0.72],
        "wing_l": [bx - rx * 0.72, by - 28],
        "wing_r": [bx - 8 if side_dir != 0 else bx + rx * 0.72, by - 36 if side_dir != 0 else by - 28],
        "legs": [bx, by + 64],
        "torso": [bx, by],
        "head": [hx, hy + hr * 0.55],
    }
    return _assemble_rig_bundle(
        full_inner=stack,
        raw_layers={
            "tail": tail_svg,
            "wing_l": wings_l_svg,
            "wing_r": wings_r_svg,
            "legs": legs_back + legs_front,
            "torso": shadow + body_svg,
            "head": head_svg,
        },
        pivots=pivots,
        eyes=eye_coords,
        head_col=h_dark if is_back else h_fill,
        is_back=is_back,
        flip_x=(facing == "side_left"),
        clip_defs=clip_defs,
        has_wings=(w_kind != "none"),
    )


def _build_avian_svg(c1: str, c2: str, dark: str, deep: str, light: str, spec: dict, facing: str, is_sil: bool) -> str:
    return _build_avian_bundle(c1, c2, dark, deep, light, spec, facing, is_sil)["full"]


def _build_compositional_rig_svg(char_cfg: dict, facing: str = "front") -> str:
    return _compile_rig_bundle(char_cfg, facing=facing)["full"]


def _compile_rig_bundle(char_cfg: dict, facing: str = "front") -> dict:
    """
    High-Craft Universal Compositional 2D Vector Rig Compiler (v5).
    Returns BOTH complete composite SVG (`full`) AND multi-layer skeletal PNG/SVG parts (`layers` + `meta` pivots/eyes)
    so 60fps Canvas & PIL/FFmpeg MP4 render wings flapping, tails wagging, legs stepping, heads nodding & eye blinking!
    """
    species = str((char_cfg or {}).get("species") or "").lower()
    preset = PRESET_RIG_SPECS.get(species)
    spec = dict(preset["rig_spec"]) if preset else dict(PRESET_RIG_SPECS["cow"]["rig_spec"])
    if isinstance((char_cfg or {}).get("rig_spec"), dict):
        for k, v in char_cfg["rig_spec"].items():
            if v is not None and v != "":
                spec[k] = v

    c1 = str((char_cfg or {}).get("body_color") or (char_cfg or {}).get("hoodie_color") or (preset["body_color"] if preset else "#f8fafc"))
    c2 = str((char_cfg or {}).get("accent_color") or (preset["accent_color"] if preset else "#1e293b"))
    if not re.match(r"^#[0-9a-fA-F]{6}$", c1):
        c1 = "#f8fafc"
    if not re.match(r"^#[0-9a-fA-F]{6}$", c2):
        c2 = "#1e293b"
    dark = _hex_shade(c1, 0.72)
    deep = _hex_shade(c1, 0.50)
    light = _hex_blend(c1, "#ffffff", 0.36)
    c2_dark = _hex_shade(c2, 0.74)
    c2_light = _hex_blend(c2, "#ffffff", 0.35)

    f = str(facing or "front").lower()
    is_sil = (f == "silhouette")
    is_back = (f == "back_ots")
    side_dir = 1 if f == "side_right" else (-1 if f == "side_left" else 0)

    def _wrap_single_svg(full_svg_str: str, is_b: bool = False) -> dict:
        return {
            "full": full_svg_str,
            "layers": {"torso": full_svg_str},
            "meta": {
                "has_layers": False,
                "layer_order": ["torso"],
                "pivots": {"torso": [256.0, 320.0]},
                "eyes": [],
                "head_col": c1,
                "is_back": is_b,
                "has_wings": False,
            },
        }

    b_shape = str(spec.get("body_shape") or "oval_horizontal").lower()
    if species == "asian_dragon":
        return _wrap_single_svg(_build_asian_dragon_svg(c1, c2, dark, f, is_sil), is_back)
    if species == "snake":
        return _wrap_single_svg(_build_snake_svg(c1, c2, dark, f, is_sil), is_back)
    if b_shape == "myriapod" or species in ("centipede", "millipede", "caterpillar"):
        return _wrap_single_svg(_build_myriapod_svg(c1, c2, dark, deep, light, spec, f, is_sil), is_back)
    if b_shape == "long_neck" or species in ("giraffe", "brachiosaurus"):
        return _wrap_single_svg(_build_long_neck_svg(c1, c2, dark, light, spec, f, is_sil), is_back)
    if (b_shape == "reptile_long" or species in ("crocodile", "lizard")) and species != "dragon" and str(spec.get("wings") or "none").lower() == "none":
        return _wrap_single_svg(_build_reptile_long_svg(c1, c2, dark, light, spec, f, is_sil), is_back)
    if b_shape == "reptile_long":
        b_shape = "oval_horizontal"
    if b_shape == "aquatic_streamline" or species in ("whale", "dolphin", "stingray"):
        return _wrap_single_svg(_build_aquatic_streamline_svg(c1, c2, dark, light, f, is_sil), is_back)
    if b_shape == "winged_insect" or species in ("butterfly", "dragonfly"):
        return _wrap_single_svg(_build_winged_insect_svg(c1, c2, dark, light, spec, f, is_sil), is_back)
    if b_shape == "jellyfish" or species == "jellyfish":
        return _wrap_single_svg(_build_jellyfish_svg(c1, c2, dark, light, f, is_sil), is_back)
    if b_shape == "avian" or species in ("eagle", "phoenix", "owl", "duck", "penguin", "rooster"):
        return _build_avian_bundle(c1, c2, dark, deep, light, spec, f, is_sil)

    def _pick_hex(val, default):
        v = str(val or "").strip()
        return v if re.match(r"^#[0-9a-fA-F]{6}$", v) else default

    hc_raw = _pick_hex(spec.get("head_color"), c1)
    tc_raw = _pick_hex(spec.get("tail_color"), c2)
    lc_raw = _pick_hex(spec.get("limb_color"), c1)

    fill1 = "#0b0e1a" if is_sil else c1
    fill2 = "#151c2e" if is_sil else c2
    fill_d = "#070912" if is_sil else dark
    fill_dp = "#05070e" if is_sil else deep
    fill_l = "#1e293b" if is_sil else light
    h_fill = "#0b0e1a" if is_sil else hc_raw
    h_dark = "#070912" if is_sil else _hex_shade(hc_raw, 0.72)
    h_light = "#1e293b" if is_sil else _hex_blend(hc_raw, "#ffffff", 0.36)
    l_fill = "#0b0e1a" if is_sil else lc_raw
    l_dark = "#070912" if is_sil else _hex_shade(lc_raw, 0.72)
    t_fill = "#0b0e1a" if is_sil else tc_raw
    ol = "#7dd3fc" if is_sil else INK

    b_pat = str(spec.get("body_pattern") or "none").lower()
    limb_l = str(spec.get("limb_layout") or "quadruped_4").lower()
    foot_st = str(spec.get("foot_style") or "hoof").lower()
    pincers = bool(spec.get("front_pincers"))
    h_shape = str(spec.get("head_shape") or "round").lower()
    h_mount = str(spec.get("head_mount") or "neck").lower()
    eye_st = str(spec.get("eye_style") or "normal").lower()
    surf = str(spec.get("surface_detail") or "smooth_cel").lower()
    collar = str(spec.get("collar_accessory") or "none").lower()
    muzzle = str(spec.get("muzzle") or "none").lower()
    horns = str(spec.get("horns_ears") or "none").lower()
    wings = str(spec.get("wings") or "none").lower()
    tail = str(spec.get("tail") or "none").lower()

    # Smart crustacean/shell guard: crabs and shelled pincer arthropods never grow floating neck heads or random devil horns
    if b_pat == "shell" and pincers:
        h_mount = "integrated_shell"
        if eye_st == "normal":
            eye_st = "eyestalks"
        if horns == "crest":
            horns = "none"

    is_crab_shell = (h_mount == "integrated_shell" and b_pat == "shell" and pincers)

    # ── Geometry anchors per body layout & camera angle ────────────────────────
    if is_crab_shell:
        bx, by = (248, 304) if side_dir != 0 else (256, 296)
        rx = 114 if side_dir != 0 else 122
        ry = 74 if side_dir != 0 else 82
        hx, hy, hr = (bx + 26 if side_dir != 0 else bx), (by - ry + 14), 48
    elif side_dir != 0 and b_shape in ("oval_horizontal", "round", "segmented"):
        bx, by = 236, 296
        rx = 128 if b_shape == "oval_horizontal" else (112 if b_shape == "segmented" else 102)
        ry = 76 if b_shape != "segmented" else 60
        hx = bx + 86 if h_mount == "integrated_shell" else 344
        hy = by - 16 if h_mount == "integrated_shell" else 184
        hr = 56 if h_mount == "integrated_shell" else 60
    elif side_dir != 0:
        bx, by, rx, ry = 248, 298, 62, 86
        hx, hy, hr = 268, 152, 60
    else:
        bx, by = 256, 296
        if b_shape == "oval_horizontal":
            rx, ry = 108, 78
        elif b_shape == "round":
            rx, ry = 98, 92
        elif b_shape == "segmented":
            rx, ry = 82, 94
        else:
            rx, ry = 76, 90
        if h_mount == "integrated_shell":
            hx, hy, hr = 256, by - ry * 0.45, 52
        else:
            hx, hy, hr = 256, (182 if limb_l in ("quadruped_4", "arthropod_6", "arthropod_8") else 150), 60
    if h_mount != "integrated_shell":
        hy = max(116, min(int(hy), int(by - ry + hr * 0.48)))

    ground_shadow = "" if is_sil else f'<ellipse cx="{bx}" cy="456" rx="{rx*1.08:.1f}" ry="17" fill="#000000" opacity="0.24"/>'

    # ── 1. ARTICULATED LIMBS LAYER ─────────────────────────────────────────────
    limbs_back_svg = ""
    limbs_front_svg = ""
    hoof_fill = "#1e293b" if not is_sil else fill_d
    hoof_hi = "#64748b" if not is_sil else fill_l

    def _draw_jointed_limb(x0, y0, x1, y1, w_top, w_bot, col, hi_col, foot, is_far=False):
        # Tapered organic leg polygon from hip (w_top) to ankle (w_bot)
        mx, my = (x0 + x1) * 0.5 + (-4 if is_far else 3), (y0 + y1) * 0.5
        d_leg = (
            f"M{x0-w_top*0.5:.1f},{y0:.1f} Q{mx-w_top*0.42:.1f},{my:.1f} {x1-w_bot*0.5:.1f},{y1:.1f} "
            f"L{x1+w_bot*0.5:.1f},{y1:.1f} Q{mx+w_top*0.42:.1f},{my:.1f} {x0+w_top*0.5:.1f},{y0:.1f} Z"
        )
        leg_el = f'<path d="{d_leg}" fill="{col}" stroke="{ol}" stroke-width="10" stroke-linejoin="round"/>'
        if not is_sil:
            # Subtle knee crease + near-side thigh highlight
            if not is_far:
                leg_el += f'<line x1="{x0-w_top*0.2:.1f}" y1="{y0+16:.1f}" x2="{mx-w_bot*0.18:.1f}" y2="{my-4:.1f}" stroke="{hi_col}" stroke-width="{max(4, w_bot*0.24):.1f}" stroke-linecap="round" opacity="0.65"/>'
            leg_el += f'<path d="M{mx-w_bot*0.35:.1f},{my+2:.1f} Q{mx:.1f},{my+7:.1f} {mx+w_bot*0.3:.1f},{my+2:.1f}" fill="none" stroke="{ol}" stroke-width="4" stroke-linecap="round" opacity="0.45"/>'
        ft = ""
        fw = w_bot * 1.24
        if foot == "hoof":
            ft = (
                f'<path d="M{x1-fw*0.56:.1f},{y1-8:.1f} L{x1+fw*0.56:.1f},{y1-8:.1f} L{x1+fw*0.64:.1f},{y1+14:.1f} Q{x1:.1f},{y1+18:.1f} {x1-fw*0.64:.1f},{y1+14:.1f} Z" fill="{hoof_fill}" stroke="{ol}" stroke-width="7" stroke-linejoin="round"/>'
                + ("" if is_sil else f'<line x1="{x1:.1f}" y1="{y1+1:.1f}" x2="{x1:.1f}" y2="{y1+15:.1f}" stroke="{ol}" stroke-width="4" stroke-linecap="round"/><line x1="{x1-fw*0.32:.1f}" y1="{y1-2:.1f}" x2="{x1-fw*0.18:.1f}" y2="{y1-2:.1f}" stroke="{hoof_hi}" stroke-width="4" stroke-linecap="round"/>')
            )
        elif foot == "pillar":
            ft = (
                f'<rect x="{x1-fw*0.62:.1f}" y="{y1-12:.1f}" width="{fw*1.24:.1f}" height="24" rx="8" fill="{col}" stroke="{ol}" stroke-width="7"/>'
                + ("" if is_sil else "".join(
                    f'<ellipse cx="{x1 + td*(fw*0.34):.1f}" cy="{y1+8:.1f}" rx="{fw*0.16:.1f}" ry="6" fill="#f8fafc" stroke="{ol}" stroke-width="3.5"/>'
                    for td in (-1, 0, 1)
                ))
            )
        elif foot == "webbed":
            ft = (
                f'<path d="M{x1-fw*0.7:.1f},{y1+4:.1f} Q{x1-fw*0.35:.1f},{y1-8:.1f} {x1+fw*0.1:.1f},{y1-4:.1f} Q{x1+fw*0.85:.1f},{y1-4:.1f} {x1+fw*0.95:.1f},{y1+10:.1f} Q{x1+fw*0.4:.1f},{y1+16:.1f} {x1-fw*0.65:.1f},{y1+12:.1f} Z" fill="{fill2}" stroke="{ol}" stroke-width="7" stroke-linejoin="round"/>'
                + ("" if is_sil else f'<line x1="{x1:.1f}" y1="{y1+2:.1f}" x2="{x1+fw*0.6:.1f}" y2="{y1+2:.1f}" stroke="{ol}" stroke-width="3.5" stroke-linecap="round"/><line x1="{x1:.1f}" y1="{y1+6:.1f}" x2="{x1+fw*0.5:.1f}" y2="{y1+10:.1f}" stroke="{ol}" stroke-width="3.5" stroke-linecap="round"/>')
            )
        elif foot == "claw":
            ft = (
                f'<ellipse cx="{x1+3:.1f}" cy="{y1+2:.1f}" rx="{fw*0.62:.1f}" ry="12" fill="{col}" stroke="{ol}" stroke-width="7"/>'
                + ("" if is_sil else "".join(
                    f'<polygon points="{x1-7+ci*8:.1f},{y1+7:.1f} {x1-3+ci*8:.1f},{y1+19:.1f} {x1+2+ci*8:.1f},{y1+7:.1f}" fill="#fef3c7" stroke="{ol}" stroke-width="3"/>'
                    for ci in range(3)
                ))
            )
        elif foot == "paw":
            ft = (
                f'<ellipse cx="{x1+2:.1f}" cy="{y1+3:.1f}" rx="{fw*0.62:.1f}" ry="13" fill="{col}" stroke="{ol}" stroke-width="7"/>'
                + ("" if is_sil else f'<line x1="{x1-5:.1f}" y1="{y1+5:.1f}" x2="{x1-5:.1f}" y2="{y1+14:.1f}" stroke="{ol}" stroke-width="3.5" stroke-linecap="round"/><line x1="{x1+5:.1f}" y1="{y1+5:.1f}" x2="{x1+5:.1f}" y2="{y1+14:.1f}" stroke="{ol}" stroke-width="3.5" stroke-linecap="round"/>')
            )
        return leg_el + ft

    def _draw_arthropod_leg(x_hip, y_hip, x_kn, y_kn, x_ft, y_ft, col, hi_col, is_far=False):
        # 3-segment armored crustacean/arachnid leg: Coxa -> thick tapered Femur -> Knee rivet -> curved sharp Tibia claw
        dx1, dy1 = x_kn - x_hip, y_kn - y_hip
        ln1 = max(1.0, math.hypot(dx1, dy1))
        nx1, ny1 = -dy1 / ln1, dx1 / ln1
        d_fem = (
            f"M{x_hip+nx1*11:.1f},{y_hip+ny1*11:.1f} L{x_kn+nx1*9:.1f},{y_kn+ny1*9:.1f} "
            f"L{x_kn-nx1*9:.1f},{y_kn-ny1*9:.1f} L{x_hip-nx1*11:.1f},{y_hip-ny1*11:.1f} Z"
        )
        # Bowed sharp claw tarsus
        ctrl_x = (x_kn + x_ft) * 0.5 + (14 if x_ft >= x_hip else -14)
        ctrl_y = (y_kn + y_ft) * 0.5 - 4
        dx2, dy2 = x_ft - x_kn, y_ft - y_kn
        ln2 = max(1.0, math.hypot(dx2, dy2))
        nx2, ny2 = -dy2 / ln2, dx2 / ln2
        d_tib = (
            f"M{x_kn+nx2*8:.1f},{y_kn+ny2*8:.1f} Q{ctrl_x+nx2*5:.1f},{ctrl_y+ny2*5:.1f} {x_ft:.1f},{y_ft:.1f} "
            f"Q{ctrl_x-nx2*5:.1f},{ctrl_y-ny2*5:.1f} {x_kn-nx2*8:.1f},{y_kn-ny2*8:.1f} Z"
        )
        knee_col = fill_d if is_far else (fill2 if not is_sil else fill_d)
        res = (
            f'<path d="{d_fem}" fill="{col}" stroke="{ol}" stroke-width="8" stroke-linejoin="round"/>'
            f'<path d="{d_tib}" fill="{fill_dp if is_far else col}" stroke="{ol}" stroke-width="8" stroke-linejoin="round"/>'
            f'<circle cx="{x_kn:.1f}" cy="{y_kn:.1f}" r="9" fill="{knee_col}" stroke="{ol}" stroke-width="6"/>'
            f'<circle cx="{x_hip:.1f}" cy="{y_hip:.1f}" r="10" fill="{fill_dp if is_far else fill_d}" stroke="{ol}" stroke-width="6"/>'
        )
        if not is_sil and not is_far:
            res += f'<line x1="{(x_hip+x_kn)*0.5 - (x_kn-x_hip)*0.22:.1f}" y1="{(y_hip+y_kn)*0.5 - (y_kn-y_hip)*0.22 - 3:.1f}" x2="{(x_hip+x_kn)*0.5 + (x_kn-x_hip)*0.22:.1f}" y2="{(y_hip+y_kn)*0.5 + (y_kn-y_hip)*0.22 - 3:.1f}" stroke="{hi_col}" stroke-width="4" stroke-linecap="round" opacity="0.75"/>'
        return res

    if limb_l == "quadruped_4":
        wt, wb = (42, 32) if foot_st == "pillar" else (30, 20)
        if side_dir != 0:
            limbs_back_svg += _draw_jointed_limb(bx - rx * 0.62, by + ry * 0.42, bx - rx * 0.72, 434, wt, wb, fill_d, fill_l, foot_st, is_far=True)
            limbs_back_svg += _draw_jointed_limb(bx + rx * 0.62, by + ry * 0.42, bx + rx * 0.72, 434, wt, wb, fill_d, fill_l, foot_st, is_far=True)
            limbs_front_svg += _draw_jointed_limb(bx - rx * 0.42, by + ry * 0.50, bx - rx * 0.46, 448, wt, wb, fill1, fill_l, foot_st, is_far=False)
            limbs_front_svg += _draw_jointed_limb(bx + rx * 0.44, by + ry * 0.50, bx + rx * 0.50, 448, wt, wb, fill1, fill_l, foot_st, is_far=False)
        elif is_back:
            limbs_back_svg += _draw_jointed_limb(bx - rx * 0.72, by + ry * 0.42, bx - rx * 0.80, 436, wt, wb, fill_d, fill_l, foot_st, is_far=True)
            limbs_back_svg += _draw_jointed_limb(bx + rx * 0.72, by + ry * 0.42, bx + rx * 0.80, 436, wt, wb, fill_d, fill_l, foot_st, is_far=True)
            limbs_front_svg += _draw_jointed_limb(bx - rx * 0.45, by + ry * 0.54, bx - rx * 0.48, 450, wt, wb, fill1, fill_l, foot_st, is_far=False)
            limbs_front_svg += _draw_jointed_limb(bx + rx * 0.45, by + ry * 0.54, bx + rx * 0.48, 450, wt, wb, fill1, fill_l, foot_st, is_far=False)
        else:
            limbs_back_svg += _draw_jointed_limb(bx - rx * 0.72, by + ry * 0.40, bx - rx * 0.82, 436, wt, wb, fill_d, fill_l, foot_st, is_far=True)
            limbs_back_svg += _draw_jointed_limb(bx + rx * 0.72, by + ry * 0.40, bx + rx * 0.82, 436, wt, wb, fill_d, fill_l, foot_st, is_far=True)
            limbs_front_svg += _draw_jointed_limb(bx - rx * 0.44, by + ry * 0.54, bx - rx * 0.46, 450, wt, wb, fill1, fill_l, foot_st, is_far=False)
            limbs_front_svg += _draw_jointed_limb(bx + rx * 0.44, by + ry * 0.54, bx + rx * 0.46, 450, wt, wb, fill1, fill_l, foot_st, is_far=False)
    elif limb_l in ("arthropod_6", "arthropod_8"):
        n_pairs = 4 if limb_l == "arthropod_8" else 3
        for idx in range(n_pairs):
            if side_dir != 0:
                ax = bx - rx * 0.58 + idx * (rx * 1.16 / max(1, n_pairs - 1))
                # Far background leg peeking slightly behind
                limbs_back_svg += _draw_arthropod_leg(ax - 12, by + 18, ax - 36, by + 68, ax - 24, 428, fill_d, fill_l, is_far=True)
                # Foreground jointed armored leg
                limbs_front_svg += _draw_arthropod_leg(ax, by + 28, ax + 18, by + 76, ax - 6, 444, fill1, fill_l, is_far=False)
            else:
                frac = idx / max(1, n_pairs - 1)
                yy = by - ry * 0.08 + frac * (ry * 0.72)
                for sd in (-1, 1):
                    x_st = bx + sd * (rx * (0.86 - frac * 0.08))
                    x_kn = bx + sd * (rx + 56 + (1 - frac) * 14)
                    y_kn = yy - 24 + frac * 12
                    x_ft = bx + sd * (rx + 78 + frac * 12)
                    y_ft = yy + 68 + frac * 18
                    is_far_leg = (idx == 0 and not is_back) or (idx == n_pairs - 1 and is_back)
                    target_l = _draw_arthropod_leg(x_st, yy, x_kn, y_kn, x_ft, y_ft, fill_d if is_far_leg else fill1, fill_l, is_far=is_far_leg)
                    if is_far_leg:
                        limbs_back_svg += target_l
                    else:
                        limbs_front_svg += target_l
    elif limb_l == "tentacles":
        for i in range(6):
            ox = bx - 88 + i * 35
            col_t = fill_d if i in (0, 5) else fill1
            d_t = f"M{ox} {by+40} Q{ox + (-34 if i<3 else 34)} {by+110} {ox + (-12 if i%2==0 else 18)} 452"
            t_el = (
                f'<path d="{d_t}" fill="none" stroke="{ol}" stroke-width="30" stroke-linecap="round"/>'
                f'<path d="{d_t}" fill="none" stroke="{col_t}" stroke-width="18" stroke-linecap="round"/>'
            )
            if not is_sil:
                t_el += f'<circle cx="{ox + (-10 if i<3 else 10)}" cy="{by+96}" r="5" fill="{fill2}" stroke="{ol}" stroke-width="2.5"/>'
                t_el += f'<circle cx="{ox + (-12 if i%2==0 else 18)}" cy="434" r="4.5" fill="{fill2}" stroke="{ol}" stroke-width="2.5"/>'
            if i in (0, 5):
                limbs_back_svg += t_el
            else:
                limbs_front_svg += t_el
    elif limb_l == "biped_2":
        limbs_back_svg += _draw_jointed_limb(bx - rx * 0.40, by + ry * 0.72, bx - rx * 0.46, 448, 34, 24, l_dark, fill_l, foot_st, is_far=True)
        limbs_front_svg += _draw_jointed_limb(bx + rx * 0.40, by + ry * 0.72, bx + rx * 0.46, 448, 34, 24, l_fill, fill_l, foot_st, is_far=False)
        has_arms = spec.get("has_arms", wings == "none")
        if has_arms:
            limbs_back_svg += _draw_jointed_limb(bx - rx * 0.86, by - ry * 0.40, bx - rx * 1.24, by + 22, 24, 16, fill_d, fill_l, foot_st, is_far=True)
            limbs_front_svg += _draw_jointed_limb(bx + rx * 0.86, by - ry * 0.40, bx + rx * 1.24, by + 22, 24, 16, fill1, fill_l, foot_st, is_far=False)

    # ── 2. ARTICULATED FRONT PINCERS (Crab / Scorpion Chelae!) ────────────────
    pincers_svg = ""
    if pincers:
        def _draw_pincer_arm(sh_x, sh_y, el_x, el_y, cl_x, cl_y, sd=1, is_far=False):
            p_col = fill_d if is_far else fill1
            hi_c = fill_l
            # Arm segments + elbow sphere
            arm = (
                f'<line x1="{sh_x:.1f}" y1="{sh_y:.1f}" x2="{el_x:.1f}" y2="{el_y:.1f}" stroke="{ol}" stroke-width="28" stroke-linecap="round"/>'
                f'<line x1="{sh_x:.1f}" y1="{sh_y:.1f}" x2="{el_x:.1f}" y2="{el_y:.1f}" stroke="{p_col}" stroke-width="14" stroke-linecap="round"/>'
                f'<line x1="{el_x:.1f}" y1="{el_y:.1f}" x2="{cl_x:.1f}" y2="{cl_y+28:.1f}" stroke="{ol}" stroke-width="30" stroke-linecap="round"/>'
                f'<line x1="{el_x:.1f}" y1="{el_y:.1f}" x2="{cl_x:.1f}" y2="{cl_y+28:.1f}" stroke="{p_col}" stroke-width="16" stroke-linecap="round"/>'
                f'<circle cx="{el_x:.1f}" cy="{el_y:.1f}" r="13" fill="{fill2 if not is_sil else fill_d}" stroke="{ol}" stroke-width="7"/>'
            )
            # Thick curved bulbous chela claw with serrated pincer jaw & top highlight
            s_dir = sd
            claw_path = (
                f"M{cl_x-s_dir*10:.1f},{cl_y+36:.1f} "
                f"C{cl_x+s_dir*42:.1f},{cl_y+38:.1f} {cl_x+s_dir*64:.1f},{cl_y-22:.1f} {cl_x+s_dir*24:.1f},{cl_y-68:.1f} "
                f"C{cl_x+s_dir*6:.1f},{cl_y-48:.1f} {cl_x+s_dir*12:.1f},{cl_y-26:.1f} {cl_x-s_dir*4:.1f},{cl_y-14:.1f} "
                f"L{cl_x-s_dir*22:.1f},{cl_y-26:.1f} L{cl_x-s_dir*16:.1f},{cl_y-42:.1f} L{cl_x-s_dir*28:.1f},{cl_y-52:.1f} L{cl_x-s_dir*14:.1f},{cl_y-68:.1f} "
                f"C{cl_x-s_dir*52:.1f},{cl_y-38:.1f} {cl_x-s_dir*44:.1f},{cl_y+22:.1f} {cl_x-s_dir*10:.1f},{cl_y+36:.1f} Z"
            )
            claw = f'<path d="{claw_path}" fill="{p_col}" stroke="{ol}" stroke-width="10" stroke-linejoin="round"/>'
            if not is_sil and not is_far:
                claw += (
                    f'<path d="M{cl_x+s_dir*28:.1f},{cl_y-6:.1f} Q{cl_x+s_dir*34:.1f},{cl_y-34:.1f} {cl_x+s_dir*20:.1f},{cl_y-50:.1f}" '
                    f'fill="none" stroke="{hi_c}" stroke-width="6" stroke-linecap="round" opacity="0.82"/>'
                )
            return arm + claw

        if side_dir != 0:
            pincers_svg = (
                _draw_pincer_arm(bx + rx * 0.56, by - 12, bx + rx * 1.04, by - 48, bx + rx * 1.26, by - 96, sd=1, is_far=True)
                + _draw_pincer_arm(bx + rx * 0.45, by + 6, bx + rx * 0.96, by - 14, bx + rx * 1.18, by - 64, sd=1, is_far=False)
            )
        else:
            for sd in (-1, 1):
                pincers_svg += _draw_pincer_arm(
                    bx + sd * rx * 0.72, by - ry * 0.16,
                    bx + sd * (rx + 48), by - ry * 0.52,
                    bx + sd * (rx + 36), by - ry * 1.16,
                    sd=sd, is_far=is_back
                )

    # ── 3. WINGS LAYER (Split Left/Right for Symmetric Flapping!) ──────────────
    wings_l_svg = ""
    wings_r_svg = ""
    if wings in ("bat", "feathered", "insect", "butterfly", "flippers"):
        wcol = "#f8fafc" if (species == "angel" and not is_sil) else (fill2 if wings in ("insect", "butterfly") else fill_d)
        w_hi = "#ffffff" if (species == "angel" and not is_sil) else fill_l
        if wings == "bat":
            # Dramatic cel-shaded Dragon / Bat wings with bone frame, spur claw & scalloped membrane arches!
            if side_dir != 0:
                wx0, wy0 = bx - 16, by - 36
                wings_r_svg = (
                    f'<path d="M{wx0},{wy0} Q{wx0-68},{wy0-112} {wx0-182},{wy0-104} '
                    f'Q{wx0-144},{wy0-46} {wx0-168},{wy0-14} '
                    f'Q{wx0-112},{wy0+12} {wx0-118},{wy0+46} '
                    f'Q{wx0-64},{wy0+26} {wx0-20},{wy0+54} Z" '
                    f'fill="{wcol}" stroke="{ol}" stroke-width="10" stroke-linejoin="round"/>'
                    + ("" if is_sil else (
                        f'<path d="M{wx0},{wy0} Q{wx0-68},{wy0-112} {wx0-182},{wy0-104}" fill="none" stroke="{fill1}" stroke-width="10" stroke-linecap="round"/>'
                        f'<line x1="{wx0-74}" y1="{wy0-64}" x2="{wx0-168}" y2="{wy0-14}" stroke="{ol}" stroke-width="5" stroke-linecap="round" opacity="0.6"/>'
                        f'<line x1="{wx0-74}" y1="{wy0-64}" x2="{wx0-118}" y2="{wy0+46}" stroke="{ol}" stroke-width="5" stroke-linecap="round" opacity="0.6"/>'
                        f'<polygon points="{wx0-78},{wy0-68} {wx0-86},{wy0-92} {wx0-60},{wy0-72}" fill="{fill2}" stroke="{ol}" stroke-width="4" stroke-linejoin="round"/>'
                    ))
                )
            else:
                for sd in (-1, 1):
                    wx0 = bx + sd * rx * 0.52
                    wy0 = by - 30
                    part = (
                        f'<path d="M{wx0:.1f},{wy0} Q{bx+sd*126},{wy0-116} {bx+sd*226},{wy0-98} '
                        f'Q{bx+sd*188},{wy0-36} {bx+sd*210},{wy0+6} '
                        f'Q{bx+sd*148},{wy0+22} {bx+sd*156},{wy0+64} '
                        f'Q{bx+sd*104},{wy0+34} {wx0:.1f},{wy0+56} Z" '
                        f'fill="{wcol}" stroke="{ol}" stroke-width="10" stroke-linejoin="round"/>'
                        + ("" if is_sil else (
                            f'<path d="M{wx0:.1f},{wy0} Q{bx+sd*126},{wy0-116} {bx+sd*226},{wy0-98}" fill="none" stroke="{fill1}" stroke-width="10" stroke-linecap="round"/>'
                            f'<line x1="{bx+sd*134}" y1="{wy0-68}" x2="{bx+sd*210}" y2="{wy0+6}" stroke="{ol}" stroke-width="5" stroke-linecap="round" opacity="0.6"/>'
                            f'<line x1="{bx+sd*134}" y1="{wy0-68}" x2="{bx+sd*156}" y2="{wy0+64}" stroke="{ol}" stroke-width="5" stroke-linecap="round" opacity="0.6"/>'
                            f'<polygon points="{bx+sd*136},{wy0-72} {bx+sd*144},{wy0-96} {bx+sd*118},{wy0-74}" fill="{fill2}" stroke="{ol}" stroke-width="4" stroke-linejoin="round"/>'
                        ))
                    )
                    if sd == -1:
                        wings_l_svg = part
                    else:
                        wings_r_svg = part
        elif side_dir != 0:
            wings_r_svg = (
                f'<path d="M{bx-20} {by-28} Q{bx-135} {by-142} {bx-182} {by-42} Q{bx-132} {by+32} {bx-22} {by+16} Z" fill="{wcol}" stroke="{ol}" stroke-width="10" stroke-linejoin="round"/>'
                + ("" if is_sil else f'<path d="M{bx-38} {by-18} Q{bx-114} {by-88} {bx-146} {by-32}" fill="none" stroke="{w_hi}" stroke-width="5" stroke-linecap="round" opacity="0.65"/>')
            )
        else:
            wings_l_svg = (
                f'<path d="M{bx-rx*0.6:.1f} {by-28} Q{bx-178} {by-148} {bx-218} {by-48} Q{bx-162} {by+34} {bx-rx*0.5:.1f} {by+20} Z" fill="{wcol}" stroke="{ol}" stroke-width="10" stroke-linejoin="round"/>'
                + ("" if is_sil else f'<path d="M{bx-rx*0.72:.1f} {by-14} Q{bx-146} {by-92} {bx-184} {by-40}" fill="none" stroke="{w_hi}" stroke-width="5" stroke-linecap="round" opacity="0.6"/>')
            )
            wings_r_svg = (
                f'<path d="M{bx+rx*0.6:.1f} {by-28} Q{bx+178} {by-148} {bx+218} {by-48} Q{bx+162} {by+34} {bx+rx*0.5:.1f} {by+20} Z" fill="{wcol}" stroke="{ol}" stroke-width="10" stroke-linejoin="round"/>'
                + ("" if is_sil else f'<path d="M{bx+rx*0.72:.1f} {by-14} Q{bx+146} {by-92} {bx+184} {by-40}" fill="none" stroke="{w_hi}" stroke-width="5" stroke-linecap="round" opacity="0.6"/>')
            )
    wings_svg = wings_l_svg + wings_r_svg

    # ── 4. TAIL LAYER (Articulated Scorpion Tail, Tuft Tail, Spades, Plumes) ──
    tail_svg = ""
    if tail == "scorpion_stinger":
        if side_dir != 0:
            # 5 armored articulated tail plates curving over the back!
            segs = [
                (bx - rx * 0.92, by - 12, 22),
                (bx - rx * 1.18, by - 66, 20),
                (bx - rx * 1.12, by - 126, 18),
                (bx - rx * 0.72, 114, 17),
                (bx - rx * 0.22, 86, 15),
            ]
            for i in range(len(segs) - 1):
                x_a, y_a, _ = segs[i]
                x_b, y_b, r_b = segs[i + 1]
                tail_svg += f'<line x1="{x_a:.1f}" y1="{y_a:.1f}" x2="{x_b:.1f}" y2="{y_b:.1f}" stroke="{ol}" stroke-width="30" stroke-linecap="round"/>'
                tail_svg += f'<line x1="{x_a:.1f}" y1="{y_a:.1f}" x2="{x_b:.1f}" y2="{y_b:.1f}" stroke="{fill_d if i%2 else fill1}" stroke-width="16" stroke-linecap="round"/>'
                tail_svg += f'<circle cx="{x_b:.1f}" cy="{y_b:.1f}" r="{r_b*0.75:.1f}" fill="{fill2 if i==len(segs)-2 else fill1}" stroke="{ol}" stroke-width="6"/>'
            vx, vy, _ = segs[-1]
            tail_svg += f'<path d="M{vx+8:.1f},{vy-12:.1f} Q{vx+48:.1f},{vy-4:.1f} {vx+42:.1f},{vy+26:.1f} Q{vx+18:.1f},{vy+8:.1f} {vx+6:.1f},{vy+10:.1f} Z" fill="{fill2}" stroke="{ol}" stroke-width="7" stroke-linejoin="round"/>'
        else:
            for ty, tr, tc in ((by - ry * 0.72, 20, fill_d), (by - ry * 1.12, 18, fill1), (138, 17, fill_d), (92, 18, fill2)):
                tail_svg += f'<ellipse cx="{bx}" cy="{ty:.1f}" rx="{tr*1.25:.1f}" ry="{tr:.1f}" fill="{tc}" stroke="{ol}" stroke-width="8"/>'
            tail_svg += f'<polygon points="{bx-14},78 {bx+14},78 {bx},34" fill="{fill2}" stroke="{ol}" stroke-width="7"/>'
    elif tail == "cow_tuft":
        tx0 = bx - rx * 0.90 if side_dir != 0 else (bx if is_back else bx + rx * 0.84)
        ty0 = by - 14
        tx1 = tx0 - 52 if side_dir != 0 else (tx0 + (0 if is_back else 42))
        ty1 = ty0 + 96
        ctrl_x = (tx0 + tx1) * 0.5 + (20 if is_back else -16)
        tail_svg = (
            f'<path d="M{tx0:.1f} {ty0} Q{ctrl_x:.1f} {ty0+48} {tx1:.1f} {ty1}" fill="none" stroke="{ol}" stroke-width="13" stroke-linecap="round"/>'
            f'<path d="M{tx0:.1f} {ty0} Q{ctrl_x:.1f} {ty0+48} {tx1:.1f} {ty1}" fill="none" stroke="{fill1}" stroke-width="6" stroke-linecap="round"/>'
            f'<path d="M{tx1:.1f},{ty1-4} C{tx1-18:.1f},{ty1+8} {tx1-14:.1f},{ty1+30} {tx1:.1f},{ty1+34} C{tx1+14:.1f},{ty1+30} {tx1+18:.1f},{ty1+8} {tx1:.1f},{ty1-4} Z" fill="{fill2}" stroke="{ol}" stroke-width="7" stroke-linejoin="round"/>'
        )
    elif tail in ("bushy", "dragon_tuft", "plume"):
        tx0 = bx - rx * 0.84 if side_dir != 0 else bx + rx * 0.66
        tc = fill2 if tail == "plume" else fill1
        tail_svg = (
            f'<path d="M{tx0:.1f} {by+18} Q{tx0-84:.1f} {by-66} {tx0-104:.1f} {by-12} Q{tx0-68:.1f} {by+54} {tx0:.1f} {by+34} Z" fill="{tc}" stroke="{ol}" stroke-width="10" stroke-linejoin="round"/>'
            + ("" if is_sil else f'<path d="M{tx0-78:.1f} {by-28} Q{tx0-96:.1f} {by-6} {tx0-74:.1f} {by+20}" fill="none" stroke="{fill2}" stroke-width="8" stroke-linecap="round"/>')
        )
    elif tail == "spade":
        tx0 = bx - rx * 0.85 if side_dir != 0 else bx + rx * 0.68
        tail_svg = f'<path d="M{tx0:.1f} {by+18} Q{tx0-84:.1f} {by-18} {tx0-96:.1f} {by-74}" fill="none" stroke="{ol}" stroke-width="15" stroke-linecap="round"/><path d="M{tx0:.1f} {by+18} Q{tx0-84:.1f} {by-18} {tx0-96:.1f} {by-74}" fill="none" stroke="{fill1}" stroke-width="7" stroke-linecap="round"/><polygon points="{tx0-96:.1f},{by-98} {tx0-120:.1f},{by-60} {tx0-72:.1f},{by-60}" fill="{fill2}" stroke="{ol}" stroke-width="7"/>'
    elif tail == "nine_tails":
        for ang, dx in ((-28, -96), (0, -114), (28, -96)):
            tail_svg += f'<path d="M{bx} {by+20} Q{bx+dx} {by+ang} {bx+dx-14} {by-62+ang} Q{bx+dx*0.5:.1f} {by-18+ang} {bx} {by+32} Z" fill="{fill1}" stroke="{ol}" stroke-width="9"/>'
    elif tail == "fish_fluke":
        tx0 = bx - rx * 0.85 if side_dir != 0 else bx
        tail_svg = f'<path d="M{tx0:.1f},{by} L{tx0-74:.1f},{by-44} Q{tx0-46:.1f},{by} {tx0-74:.1f},{by+44} Z" fill="{fill2}" stroke="{ol}" stroke-width="9" stroke-linejoin="round"/>'
    elif tail == "stub":
        tx0 = bx - rx * 0.88 if side_dir != 0 else (bx if is_back else bx + rx * 0.72)
        tail_svg = f'<circle cx="{tx0:.1f}" cy="{by+20}" r="18" fill="{fill2}" stroke="{ol}" stroke-width="8"/>'

    # ── 5. CEL-SHADED TORSO / SERRATED CARAPACE + SURFACE PATTERNS ───────────
    if is_crab_shell:
        # Scalloped serrated hexagonal crab carapace!
        body_shape_def = (
            f'<path d="M{bx-rx*0.64:.1f},{by-ry*0.74:.1f} '
            f'Q{bx:.1f},{by-ry*1.08:.1f} {bx+rx*0.64:.1f},{by-ry*0.74:.1f} '
            f'L{bx+rx*0.92:.1f},{by-ry*0.54:.1f} L{bx+rx*0.86:.1f},{by-ry*0.24:.1f} L{bx+rx*1.06:.1f},{by-ry*0.04:.1f} '
            f'L{bx+rx*0.92:.1f},{by+ry*0.30:.1f} '
            f'Q{bx:.1f},{by+ry*1.06:.1f} {bx-rx*0.92:.1f},{by+ry*0.30:.1f} '
            f'L{bx-rx*1.06:.1f},{by-ry*0.04:.1f} L{bx-rx*0.86:.1f},{by-ry*0.24:.1f} L{bx-rx*0.92:.1f},{by-ry*0.54:.1f} Z"'
        )
    elif b_shape == "block":
        body_shape_def = f'<rect x="{bx-rx}" y="{by-ry}" width="{rx*2}" height="{ry*2}" rx="24"'
    else:
        body_shape_def = f'<ellipse cx="{bx}" cy="{by}" rx="{rx}" ry="{ry}"'

    clip_defs = f'<defs><clipPath id="bclip">{body_shape_def}/></clipPath>'
    body_fill = f'{body_shape_def} fill="{fill1}" stroke="{ol}" stroke-width="12" stroke-linejoin="round"/>'

    # Clipped shading + textures + patterns inside #bclip
    inner_body = ""
    if not is_sil:
        # Bottom cel shadow + top specular highlight band
        inner_body += (
            f'<ellipse cx="{bx+8}" cy="{by+ry*0.76:.1f}" rx="{rx*1.12:.1f}" ry="{ry*0.56:.1f}" fill="{fill_d}" opacity="0.72"/>'
            f'<ellipse cx="{bx-rx*0.18:.1f}" cy="{by-ry*0.56:.1f}" rx="{rx*0.62:.1f}" ry="{ry*0.24:.1f}" fill="{fill_l}" opacity="0.68"/>'
        )
        if b_pat == "cow_spots":
            inner_body += (
                f'<path d="M{bx-rx*0.78:.1f},{by-ry*0.58:.1f} Q{bx-rx*0.18:.1f},{by-ry*0.52:.1f} {bx-rx*0.22:.1f},{by-ry*0.06:.1f} Q{bx-rx*0.56:.1f},{by+ry*0.10:.1f} {bx-rx*0.84:.1f},{by-ry*0.14:.1f} Z" fill="{fill2}"/>'
                f'<path d="M{bx+rx*0.18:.1f},{by-ry*0.12:.1f} Q{bx+rx*0.74:.1f},{by-ry*0.32:.1f} {bx+rx*0.84:.1f},{by+ry*0.22:.1f} Q{bx+rx*0.44:.1f},{by+ry*0.44:.1f} {bx+rx*0.12:.1f},{by+ry*0.14:.1f} Z" fill="{fill2}"/>'
                f'<ellipse cx="{bx-rx*0.10:.1f}" cy="{by+ry*0.56:.1f}" rx="{rx*0.22:.1f}" ry="{ry*0.18:.1f}" fill="{fill2}"/>'
            )
        elif b_pat == "shell":
            inner_body += (
                f'<ellipse cx="{bx}" cy="{by-10}" rx="{rx*0.82:.1f}" ry="{ry*0.62:.1f}" fill="{fill_l if is_crab_shell else fill2}" opacity="{0.36 if is_crab_shell else 0.92}" stroke="{ol}" stroke-width="5"/>'
            )
            if is_crab_shell:
                # Carapace armor groove sutures + segmented abdominal apron
                inner_body += (
                    f'<path d="M{bx-rx*0.55:.1f},{by-ry*0.38:.1f} Q{bx:.1f},{by-ry*0.12:.1f} {bx+rx*0.55:.1f},{by-ry*0.38:.1f}" fill="none" stroke="{ol}" stroke-width="5" stroke-linecap="round" opacity="0.45"/>'
                    f'<path d="M{bx-rx*0.36:.1f},{by+ry*0.08:.1f} Q{bx:.1f},{by+ry*0.28:.1f} {bx+rx*0.36:.1f},{by+ry*0.08:.1f}" fill="none" stroke="{ol}" stroke-width="5" stroke-linecap="round" opacity="0.45"/>'
                )
                if side_dir == 0:
                    apron_col = c2_light if is_back else fill2
                    inner_body += (
                        f'<path d="M{bx-rx*0.52:.1f},{by+ry*0.38:.1f} L{bx+rx*0.52:.1f},{by+ry*0.38:.1f} L{bx+rx*0.34:.1f},{by+ry*0.95:.1f} L{bx-rx*0.34:.1f},{by+ry*0.95:.1f} Z" fill="{apron_col}" stroke="{ol}" stroke-width="6" stroke-linejoin="round"/>'
                        f'<line x1="{bx-rx*0.44:.1f}" y1="{by+ry*0.58:.1f}" x2="{bx+rx*0.44:.1f}" y2="{by+ry*0.58:.1f}" stroke="{ol}" stroke-width="4.5"/>'
                        f'<line x1="{bx-rx*0.38:.1f}" y1="{by+ry*0.76:.1f}" x2="{bx+rx*0.38:.1f}" y2="{by+ry*0.76:.1f}" stroke="{ol}" stroke-width="4.5"/>'
                    )
        elif b_pat == "tiger_stripes":
            for sy_off in (-ry * 0.42, -ry * 0.14, ry * 0.14, ry * 0.42):
                inner_body += f'<path d="M{bx-rx*0.86:.1f} {by+sy_off:.1f} Q{bx} {by+sy_off+14:.1f} {bx+rx*0.86:.1f} {by+sy_off:.1f}" fill="none" stroke="{fill2}" stroke-width="13" stroke-linecap="round"/>'
        elif b_pat == "scales" or surf == "dragon_scales":
            for r_i, sy_off in enumerate((-ry * 0.48, -ry * 0.18, ry * 0.12, ry * 0.42)):
                dx_o = (r_i % 2) * 18
                for sx in range(int(-rx * 0.65), int(rx * 0.65), 34):
                    inner_body += f'<path d="M{bx+sx+dx_o-14},{by+sy_off:.1f} Q{bx+sx+dx_o},{by+sy_off+18:.1f} {bx+sx+dx_o+14},{by+sy_off:.1f}" fill="none" stroke="{ol}" stroke-width="5" stroke-linecap="round" opacity="0.55"/>'
        elif b_pat == "belly" and not is_back:
            bcx = bx + (22 if side_dir else 0)
            inner_body += f'<ellipse cx="{bcx}" cy="{by+12}" rx="{rx*0.56:.1f}" ry="{ry*0.70:.1f}" fill="{fill2}" opacity="0.92" stroke="{ol}" stroke-width="5"/>'
        elif b_pat == "spots":
            for sx_o, sy_o, sr_o in ((-rx*0.35, -ry*0.25, 16), (rx*0.30, ry*0.18, 18), (0, -ry*0.42, 12)):
                inner_body += f'<circle cx="{bx+sx_o:.1f}" cy="{by+sy_o:.1f}" r="{sr_o}" fill="{fill2}" opacity="0.86"/>'
        elif b_pat == "panda_patches":
            inner_body += f'<path d="M{bx-rx},{by-ry*0.5:.1f} L{bx+rx},{by-ry*0.5:.1f} L{bx+rx},{by-ry*0.1:.1f} L{bx-rx},{by-ry*0.1:.1f} Z" fill="{fill2}"/>'

        if surf == "armor_rivets":
            inner_body += (
                f'<line x1="{bx}" y1="{by-ry}" x2="{bx}" y2="{by+ry}" stroke="{ol}" stroke-width="5" opacity="0.45"/>'
                f'<circle cx="{bx-rx*0.5:.1f}" cy="{by-ry*0.4:.1f}" r="6" fill="{fill2}" stroke="{ol}" stroke-width="3"/>'
                f'<circle cx="{bx+rx*0.5:.1f}" cy="{by-ry*0.4:.1f}" r="6" fill="{fill2}" stroke="{ol}" stroke-width="3"/>'
            )

    body_outline = f'{body_shape_def} fill="none" stroke="{ol}" stroke-width="12" stroke-linejoin="round"/>'
    udder_svg = ""
    if not is_sil and species == "cow" and (side_dir != 0 or is_back):
        ux = bx - rx * 0.34 if side_dir != 0 else bx
        uy = by + ry * 0.88
        udder_svg = (
            f'<ellipse cx="{ux:.1f}" cy="{uy:.1f}" rx="22" ry="15" fill="#fbcfe8" stroke="{ol}" stroke-width="6"/>'
            f'<line x1="{ux-8:.1f}" y1="{uy+12:.1f}" x2="{ux-9:.1f}" y2="{uy+22:.1f}" stroke="{ol}" stroke-width="6" stroke-linecap="round"/>'
            f'<line x1="{ux+6:.1f}" y1="{uy+12:.1f}" x2="{ux+7:.1f}" y2="{uy+22:.1f}" stroke="{ol}" stroke-width="6" stroke-linecap="round"/>'
        )
    dorsal_spikes_svg = ""
    if (species == "dragon" or b_pat == "dorsal_scutes") and not is_sil:
        if is_back:
            for sp_y in (by - ry * 0.55, by - ry * 0.22, by + ry * 0.12, by + ry * 0.45):
                dorsal_spikes_svg += f'<polygon points="{bx-12:.1f},{sp_y+12:.1f} {bx:.1f},{sp_y-16:.1f} {bx+12:.1f},{sp_y+12:.1f}" fill="{fill2}" stroke="{ol}" stroke-width="5" stroke-linejoin="round"/>'
        elif side_dir != 0:
            for sp_x in (bx - rx * 0.58, bx - rx * 0.25, bx + rx * 0.08, bx + rx * 0.40):
                sp_y = by - ry + 6
                dorsal_spikes_svg += f'<polygon points="{sp_x-13:.1f},{sp_y+8:.1f} {sp_x-2:.1f},{sp_y-22:.1f} {sp_x+13:.1f},{sp_y+8:.1f}" fill="{fill2}" stroke="{ol}" stroke-width="5" stroke-linejoin="round"/>'
    body_svg = dorsal_spikes_svg + udder_svg + body_fill + (f'<g clip-path="url(#bclip)">{inner_body}</g>' if inner_body else "") + body_outline

    # Neck bridge + Collar accessory (Cow bell, Gold torc, Spiked collar)
    neck_svg = ""
    if h_mount != "integrated_shell":
        nx0, ny0 = (bx + rx * 0.62, by - ry * 0.34) if side_dir != 0 else (bx, by - ry * 0.72)
        neck_svg = f'<path d="M{nx0-26:.1f},{ny0+26:.1f} Q{(nx0+hx)*0.5:.1f},{(ny0+hy)*0.5:.1f} {hx-24:.1f},{hy+24:.1f} L{hx+26:.1f},{hy+24:.1f} Q{(nx0+hx)*0.5+22:.1f},{(ny0+hy)*0.5:.1f} {nx0+24:.1f},{ny0+26:.1f} Z" fill="{fill_d}" stroke="{ol}" stroke-width="10" stroke-linejoin="round"/>'
        if not is_sil and not is_back:
            if collar == "cow_bell":
                cx_b, cy_b = (hx - 14, hy + hr - 2) if side_dir != 0 else (hx, hy + hr + 8)
                neck_svg += (
                    f'<path d="M{hx-34},{hy+hr-10} Q{cx_b},{cy_b+4} {hx+34},{hy+hr-10}" fill="none" stroke="#dc2626" stroke-width="12" stroke-linecap="round"/>'
                    f'<path d="M{cx_b-11},{cy_b-2} L{cx_b+11},{cy_b-2} L{cx_b+15},{cy_b+18} L{cx_b-15},{cy_b+18} Z" fill="#facc15" stroke="{ol}" stroke-width="5" stroke-linejoin="round"/>'
                    f'<circle cx="{cx_b}" cy="{cy_b+21}" r="5" fill="{ol}"/>'
                )
            elif collar == "spiked_collar":
                neck_svg += f'<path d="M{hx-38},{hy+hr-8} Q{hx},{hy+hr+8} {hx+38},{hy+hr-8}" fill="none" stroke="#1e293b" stroke-width="14" stroke-linecap="round"/><polygon points="{hx-18},{hy+hr} {hx-22},{hy+hr+18} {hx-10},{hy+hr+2}" fill="#e2e8f0" stroke="{ol}" stroke-width="3"/><polygon points="{hx+10},{hy+hr+2} {hx+22},{hy+hr+18} {hx+18},{hy+hr}" fill="#e2e8f0" stroke="{ol}" stroke-width="3"/>'
            elif collar == "gold_torc":
                neck_svg += f'<path d="M{hx-42},{hy+hr-8} Q{hx},{hy+hr+12} {hx+42},{hy+hr-8}" fill="none" stroke="#facc15" stroke-width="12" stroke-linecap="round"/>'

    # ── 6. HORNS / EARS / MANE / HALO ──────────────────────────────────────────
    horns_svg = ""
    if horns == "cow_horns":
        if side_dir != 0:
            horns_svg = (
                f'<path d="M{hx-4} {hy-hr+10} Q{hx-26} {hy-hr-40} {hx+16} {hy-hr-48} Q{hx+4} {hy-hr-14} {hx+18} {hy-hr+6} Z" fill="#fef08a" stroke="{ol}" stroke-width="8" stroke-linejoin="round"/>'
                f'<ellipse cx="{hx-28}" cy="{hy-14}" rx="25" ry="13" transform="rotate(-18 {hx-28} {hy-14})" fill="{fill2}" stroke="{ol}" stroke-width="8"/>'
                + ("" if is_sil else f'<ellipse cx="{hx-28}" cy="{hy-13}" rx="14" ry="6" transform="rotate(-18 {hx-28} {hy-13})" fill="#fbcfe8"/>')
            )
        else:
            for sd in (-1, 1):
                horns_svg += (
                    f'<path d="M{hx+sd*28} {hy-hr+12} Q{hx+sd*68} {hy-hr-38} {hx+sd*32} {hy-hr-52} Q{hx+sd*42} {hy-hr-16} {hx+sd*12} {hy-hr+8} Z" fill="#fef08a" stroke="{ol}" stroke-width="8" stroke-linejoin="round"/>'
                    f'<ellipse cx="{hx+sd*68}" cy="{hy-12}" rx="26" ry="13" transform="rotate({sd*16} {hx+sd*68} {hy-12})" fill="{fill2}" stroke="{ol}" stroke-width="8"/>'
                    + ("" if is_sil else f'<ellipse cx="{hx+sd*68}" cy="{hy-11}" rx="15" ry="6" transform="rotate({sd*16} {hx+sd*68} {hy-11})" fill="#fbcfe8"/>')
                )
    elif horns == "giant_ears":
        for sd in ((-1,) if side_dir != 0 else (-1, 1)):
            ex = hx - 32 if side_dir != 0 else hx + sd * 64
            horns_svg += (
                f'<ellipse cx="{ex}" cy="{hy+4}" rx="40" ry="56" fill="{fill1}" stroke="{ol}" stroke-width="10"/>'
                + ("" if is_sil else f'<ellipse cx="{ex}" cy="{hy+6}" rx="24" ry="38" fill="#fbcfe8" opacity="0.82"/>')
            )
    elif horns in ("pointed_ears", "curved_horns", "unicorn_horn", "crest", "round_ears", "lion_mane", "halo", "dorsal_fin", "rabbit_ears", "rhino_horn", "deer_antlers", "owl_tufts", "antennae", "ossicones"):
        if horns == "lion_mane":
            pts = " ".join(f"{hx + (hr*1.48 if k%2==0 else hr*1.12)*math.cos(k*math.pi/8):.1f},{hy + (hr*1.48 if k%2==0 else hr*1.12)*math.sin(k*math.pi/8):.1f}" for k in range(16))
            horns_svg = f'<polygon points="{pts}" fill="{fill2}" stroke="{ol}" stroke-width="10" stroke-linejoin="round"/>'
        elif horns == "unicorn_horn":
            horns_svg = (
                f'<polygon points="{hx-12},{hy-hr+6} {hx+12},{hy-hr+6} {hx},{hy-hr-66}" fill="#fde047" stroke="{ol}" stroke-width="8" stroke-linejoin="round"/>'
                + ("" if is_sil else f'<line x1="{hx-6}" y1="{hy-hr-12}" x2="{hx+6}" y2="{hy-hr-18}" stroke="{ol}" stroke-width="4"/><line x1="{hx-4}" y1="{hy-hr-32}" x2="{hx+4}" y2="{hy-hr-38}" stroke="{ol}" stroke-width="4"/>')
            )
        elif horns == "rhino_horn":
            hx_r = hx + (42 if side_dir != 0 else 0)
            horns_svg = f'<path d="M{hx_r-14},{hy-16} Q{hx_r+18},{hy-78} {hx_r+26},{hy-88} Q{hx_r+22},{hy-32} {hx_r+16},{hy-10} Z" fill="{fill2}" stroke="{ol}" stroke-width="8" stroke-linejoin="round"/>'
        elif horns == "rabbit_ears":
            for sd in ((-1,) if side_dir != 0 else (-1, 1)):
                ex = hx - 8 if side_dir != 0 else hx + sd * 28
                horns_svg += (
                    f'<ellipse cx="{ex}" cy="{hy-hr-34}" rx="17" ry="48" transform="rotate({sd*10} {ex} {hy-hr-34})" fill="{fill1}" stroke="{ol}" stroke-width="9"/>'
                    + ("" if is_sil else f'<ellipse cx="{ex}" cy="{hy-hr-32}" rx="8" ry="32" transform="rotate({sd*10} {ex} {hy-hr-32})" fill="#fbcfe8"/>')
                )
        elif horns == "deer_antlers":
            for sd in ((-1,) if side_dir != 0 else (-1, 1)):
                ax = hx + (0 if side_dir != 0 else sd * 24)
                horns_svg += f'<path d="M{ax},{hy-hr+8} L{ax+sd*36},{hy-hr-52} M{ax+sd*18},{hy-hr-22} L{ax+sd*46},{hy-hr-24} M{ax+sd*28},{hy-hr-38} L{ax+sd*12},{hy-hr-56}" fill="none" stroke="{ol}" stroke-width="13" stroke-linecap="round"/><path d="M{ax},{hy-hr+8} L{ax+sd*36},{hy-hr-52} M{ax+sd*18},{hy-hr-22} L{ax+sd*46},{hy-hr-24}" fill="none" stroke="{fill2}" stroke-width="6" stroke-linecap="round"/>'
        elif horns in ("antennae", "ossicones"):
            for sd in ((-1,) if side_dir != 0 else (-1, 1)):
                ax = hx + (10 if side_dir != 0 else sd * 22)
                horns_svg += f'<path d="M{ax},{hy-hr+10} Q{ax+sd*36},{hy-hr-48} {ax+sd*58},{hy-hr-56}" fill="none" stroke="{ol}" stroke-width="10" stroke-linecap="round"/><circle cx="{ax+sd*58}" cy="{hy-hr-56}" r="8" fill="{fill2}" stroke="{ol}" stroke-width="4"/>'
        elif horns == "owl_tufts":
            for sd in (-1, 1):
                horns_svg += f'<polygon points="{hx+sd*24},{hy-hr+16} {hx+sd*56},{hy-hr-26} {hx+sd*44},{hy-hr+22}" fill="{fill2}" stroke="{ol}" stroke-width="8" stroke-linejoin="round"/>'
        elif horns == "halo":
            horns_svg = f'<ellipse cx="{hx}" cy="{hy-hr-22}" rx="48" ry="12" fill="none" stroke="#facc15" stroke-width="11"/>'
        elif horns == "dorsal_fin":
            horns_svg = f'<path d="M{bx-18} {by-ry+8} Q{bx-2} {by-ry-52} {bx+14} {by-ry-68} Q{bx+30} {by-ry-28} {bx+34} {by-ry+8} Z" fill="{fill1}" stroke="{ol}" stroke-width="10" stroke-linejoin="round"/>'
        else:
            for sd in ((-1,) if side_dir != 0 else (-1, 1)):
                ex = hx - 12 if side_dir != 0 else hx + sd * 38
                if horns == "round_ears":
                    horns_svg += (
                        f'<circle cx="{ex}" cy="{hy-hr+10}" r="22" fill="{fill1}" stroke="{ol}" stroke-width="9"/>'
                        + ("" if is_sil else f'<circle cx="{ex}" cy="{hy-hr+10}" r="11" fill="#fbcfe8"/>')
                    )
                else:
                    horns_svg += (
                        f'<polygon points="{ex-16},{hy-hr+14} {ex+sd*12},{hy-hr-46} {ex+18},{hy-hr+12}" fill="{fill2 if horns=="curved_horns" else fill1}" stroke="{ol}" stroke-width="9" stroke-linejoin="round"/>'
                        + ("" if is_sil or horns == "curved_horns" else f'<polygon points="{ex-8},{hy-hr+10} {ex+sd*6},{hy-hr-24} {ex+10},{hy-hr+10}" fill="#fbcfe8" opacity="0.85"/>')
                    )

    # ── 7. EYES / EYESTALKS / MUZZLE / MOUNTED OR INTEGRATED FACE ──────────────
    eye_coords = []

    def _draw_glossy_eye(cx, cy, r_eye=13, angry=False):
        if is_sil:
            return f'<ellipse cx="{cx}" cy="{cy}" rx="{r_eye}" ry="{r_eye*0.72:.1f}" fill="#ffffff"/>'
        if not is_back:
            eye_coords.append([cx, cy, r_eye])
        e = (
            f'<circle cx="{cx}" cy="{cy}" r="{r_eye}" fill="#ffffff" stroke="{ol}" stroke-width="5"/>'
            f'<circle cx="{cx + (3 if side_dir>0 else 0)}" cy="{cy}" r="{r_eye*0.52:.1f}" fill="{ol}"/>'
            f'<circle cx="{cx - r_eye*0.26:.1f}" cy="{cy - r_eye*0.28:.1f}" r="{max(2.5, r_eye*0.22):.1f}" fill="#ffffff"/>'
        )
        if angry:
            e += f'<line x1="{cx-r_eye:.1f}" y1="{cy-r_eye*0.9:.1f}" x2="{cx+r_eye:.1f}" y2="{cy-r_eye*0.5:.1f}" stroke="{ol}" stroke-width="6" stroke-linecap="round"/>'
        elif eye_st == "cute":
            e += f'<circle cx="{cx + r_eye*0.22:.1f}" cy="{cy + r_eye*0.22:.1f}" r="{max(1.5, r_eye*0.12):.1f}" fill="#ffffff"/>'
        return e

    face_svg = ""
    if h_mount == "integrated_shell":
        # Eyes & mouth sit directly on/above the carapace rim — no awkward sphere neck!
        if eye_st == "eyestalks":
            stalk_xs = (bx + rx * 0.42, bx + rx * 0.68) if side_dir != 0 else (bx - 42, bx + 42)
            ey_top = by - ry - 30
            ey_base = by - ry * 0.72
            for sx_i, sx in enumerate(stalk_xs):
                col_s = fill_d if (side_dir != 0 and sx_i == 0) else fill1
                face_svg += (
                    f'<path d="M{sx-8:.1f},{ey_base:.1f} Q{sx+(4 if sx_i else -4):.1f},{(ey_base+ey_top)*0.5:.1f} {sx:.1f},{ey_top:.1f}" fill="none" stroke="{ol}" stroke-width="20" stroke-linecap="round"/>'
                    f'<path d="M{sx-8:.1f},{ey_base:.1f} Q{sx+(4 if sx_i else -4):.1f},{(ey_base+ey_top)*0.5:.1f} {sx:.1f},{ey_top:.1f}" fill="none" stroke="{col_s}" stroke-width="10" stroke-linecap="round"/>'
                    + (f'<circle cx="{sx}" cy="{ey_top}" r="17" fill="{fill_d}" stroke="{ol}" stroke-width="6"/>' if is_back else _draw_glossy_eye(sx, ey_top, r_eye=17, angry=False))
                )
            if not is_back and not is_sil:
                mx = bx + (rx * 0.52 if side_dir != 0 else 0)
                my = by - ry * 0.16
                face_svg += (
                    f'<path d="M{mx-26:.1f},{my:.1f} Q{mx:.1f},{my+18:.1f} {mx+26:.1f},{my:.1f}" fill="none" stroke="{ol}" stroke-width="6" stroke-linecap="round"/>'
                    f'<polygon points="{mx-14:.1f},{my+4:.1f} {mx-8:.1f},{my+14:.1f} {mx-2:.1f},{my+5:.1f}" fill="#ffffff" stroke="{ol}" stroke-width="3"/>'
                    f'<polygon points="{mx+2:.1f},{my+5:.1f} {mx+8:.1f},{my+14:.1f} {mx+14:.1f},{my+4:.1f}" fill="#ffffff" stroke="{ol}" stroke-width="3"/>'
                )
        elif eye_st == "compound" and not is_back:
            ex_c = bx + (rx * 0.56 if side_dir != 0 else 0)
            ey_c = by - ry * 0.32
            for dx_e, dy_e, rr in ((-22, 0, 12), (22, 0, 12), (-36, -12, 7), (36, -12, 7), (-10, -14, 6), (10, -14, 6)):
                face_svg += _draw_glossy_eye(ex_c + dx_e, ey_c + dy_e, r_eye=rr, angry=True)
        elif not is_back:
            ex_c = bx + (rx * 0.52 if side_dir != 0 else 0)
            ey_c = by - ry * 0.34
            if side_dir != 0:
                face_svg += _draw_glossy_eye(ex_c, ey_c, r_eye=14, angry=(eye_st == "fierce"))
            else:
                face_svg += _draw_glossy_eye(ex_c - 26, ey_c, r_eye=14, angry=(eye_st == "fierce")) + _draw_glossy_eye(ex_c + 26, ey_c, r_eye=14, angry=(eye_st == "fierce"))
            if muzzle == "fangs" and not is_sil:
                face_svg += f'<path d="M{ex_c-20},{ey_c+22} L{ex_c-10},{ey_c+38} L{ex_c},{ey_c+22} L{ex_c+10},{ey_c+38} L{ex_c+20},{ey_c+22}" fill="#ffffff" stroke="{ol}" stroke-width="5" stroke-linejoin="round"/>'
    else:
        head_shape_def = (
            f'<rect x="{hx-hr}" y="{hy-hr}" width="{hr*2}" height="{hr*2}" rx="24"'
            if h_shape == "block" else
            f'<circle cx="{hx}" cy="{hy}" r="{hr}"'
        )
        clip_defs += f'<clipPath id="hclip">{head_shape_def}/></clipPath>'
        if is_back:
            face_svg = f'{head_shape_def} fill="{h_dark}" stroke="{ol}" stroke-width="11"/><line x1="{hx}" y1="{hy-hr*0.6:.1f}" x2="{hx}" y2="{hy+hr*0.75:.1f}" stroke="{ol}" stroke-width="7" stroke-linecap="round"/>'
        elif is_sil:
            ex_sh = 20 if side_dir != 0 else 0
            face_svg = f'{head_shape_def} fill="{h_fill}" stroke="{ol}" stroke-width="11"/>' + _draw_glossy_eye(hx - 20 + ex_sh, hy - 8, 12) + _draw_glossy_eye(hx + 20 + ex_sh, hy - 8, 12)
        else:
            inner_head = (
                f'<ellipse cx="{hx}" cy="{hy+hr*0.78:.1f}" rx="{hr*1.05:.1f}" ry="{hr*0.48:.1f}" fill="{h_dark}" opacity="0.65"/>'
                f'<ellipse cx="{hx-hr*0.24:.1f}" cy="{hy-hr*0.56:.1f}" rx="{hr*0.48:.1f}" ry="{hr*0.20:.1f}" fill="{h_light}" opacity="0.72"/>'
            )
            if eye_st == "cute":
                inner_head += f'<ellipse cx="{hx-32}" cy="{hy+10}" rx="11" ry="6" fill="#fda4af" opacity="0.65"/><ellipse cx="{hx+32}" cy="{hy+10}" rx="11" ry="6" fill="#fda4af" opacity="0.65"/>'
            head_geom = f'{head_shape_def} fill="{h_fill}" stroke="{ol}" stroke-width="11"/><g clip-path="url(#hclip)">{inner_head}</g>{head_shape_def} fill="none" stroke="{ol}" stroke-width="11"/>'

            face_sh = 22 if side_dir != 0 else 0
            is_f = (eye_st == "fierce")
            eyes_svg = (
                _draw_glossy_eye(hx + 28, hy - 12, 13, angry=is_f)
                if side_dir != 0 else
                _draw_glossy_eye(hx - 22, hy - 12, 13, angry=is_f) + _draw_glossy_eye(hx + 22, hy - 12, 13, angry=is_f)
            )
            muzzle_svg = ""
            if muzzle == "cow_broad":
                mx = hx + face_sh * 1.4
                muzzle_svg = (
                    f'<ellipse cx="{mx:.1f}" cy="{hy+24}" rx="{38 if side_dir==0 else 30}" ry="24" fill="#fbcfe8" stroke="{ol}" stroke-width="8"/>'
                    f'<ellipse cx="{mx-8:.1f}" cy="{hy+12}" rx="18" ry="6" fill="#fdf2f8" opacity="0.75"/>'
                    f'<ellipse cx="{mx-13:.1f}" cy="{hy+20}" rx="5" ry="7" transform="rotate(-18 {mx-13:.1f} {hy+20})" fill="{ol}"/>'
                    f'<ellipse cx="{mx+13:.1f}" cy="{hy+20}" rx="5" ry="7" transform="rotate(18 {mx+13:.1f} {hy+20})" fill="{ol}"/>'
                    f'<path d="M{mx-12:.1f} {hy+34} Q{mx:.1f} {hy+43} {mx+12:.1f} {hy+34}" fill="none" stroke="{ol}" stroke-width="5" stroke-linecap="round"/>'
                )
            elif muzzle == "trunk":
                mx = hx + (38 if side_dir != 0 else 0)
                muzzle_svg = (
                    f'<path d="M{mx-10} {hy+14} Q{mx+26} {hy+68} {mx-4} {hy+102} Q{mx-22} {hy+94} {mx-12} {hy+78}" fill="none" stroke="{ol}" stroke-width="28" stroke-linecap="round"/>'
                    f'<path d="M{mx-10} {hy+14} Q{mx+26} {hy+68} {mx-4} {hy+102} Q{mx-22} {hy+94} {mx-12} {hy+78}" fill="none" stroke="{fill1}" stroke-width="16" stroke-linecap="round"/>'
                    f'<line x1="{mx-2}" y1="{hy+48}" x2="{mx+10}" y2="{hy+48}" stroke="{ol}" stroke-width="4" stroke-linecap="round" opacity="0.5"/>'
                    f'<line x1="{mx+2}" y1="{hy+68}" x2="{mx+12}" y2="{hy+68}" stroke="{ol}" stroke-width="4" stroke-linecap="round" opacity="0.5"/>'
                )
            elif muzzle == "canine_snout":
                mx = hx + (44 if side_dir != 0 else 0)
                muzzle_svg = f'<ellipse cx="{mx}" cy="{hy+18}" rx="28" ry="19" fill="{fill2}" stroke="{ol}" stroke-width="7"/><polygon points="{mx-10},{hy+9} {mx+10},{hy+9} {mx},{hy+21}" fill="{ol}"/><path d="M{mx-10} {hy+27} Q{mx} {hy+34} {mx+10} {hy+27}" fill="none" stroke="{ol}" stroke-width="4.5" stroke-linecap="round"/>'
            elif muzzle == "hooked_beak":
                if side_dir != 0:
                    muzzle_svg = f'<path d="M{hx+42},{hy-4} Q{hx+92},{hy-2} {hx+86},{hy+32} Q{hx+70},{hy+18} {hx+42},{hy+18} Z" fill="#facc15" stroke="{ol}" stroke-width="7" stroke-linejoin="round"/>'
                else:
                    muzzle_svg = f'<path d="M{hx-20},{hy+6} Q{hx},{hy-10} {hx+20},{hy+6} L{hx+14},{hy+24} Q{hx},{hy+46} {hx-14},{hy+24} Z" fill="#facc15" stroke="{ol}" stroke-width="7" stroke-linejoin="round"/>'
            elif muzzle == "beak":
                mx = hx + (46 if side_dir != 0 else 0)
                muzzle_svg = f'<polygon points="{mx-18},{hy+4} {mx+30},{hy+18} {mx-14},{hy+32}" fill="#f97316" stroke="{ol}" stroke-width="7" stroke-linejoin="round"/><line x1="{mx-12}" y1="{hy+18}" x2="{mx+22}" y2="{hy+18}" stroke="{ol}" stroke-width="4" stroke-linecap="round"/>'
            elif muzzle == "croc_jaws":
                if side_dir != 0:
                    muzzle_svg = (
                        f'<path d="M{hx+22},{hy-6} L{hx+88},{hy+4} Q{hx+96},{hy+18} {hx+86},{hy+28} L{hx+22},{hy+30} Z" fill="{h_fill}" stroke="{ol}" stroke-width="8" stroke-linejoin="round"/>'
                        + ("" if is_sil else (
                            f'<polygon points="{hx+40},{hy+22} {hx+47},{hy+34} {hx+54},{hy+22}" fill="#ffffff" stroke="{ol}" stroke-width="3.5"/>'
                            f'<polygon points="{hx+58},{hy+22} {hx+65},{hy+34} {hx+72},{hy+22}" fill="#ffffff" stroke="{ol}" stroke-width="3.5"/>'
                            f'<circle cx="{hx+74}" cy="{hy+10}" r="4" fill="{ol}"/>'
                        ))
                    )
                else:
                    muzzle_svg = (
                        f'<path d="M{hx-32},{hy+8} Q{hx},{hy-4} {hx+32},{hy+8} L{hx+26},{hy+34} Q{hx},{hy+44} {hx-26},{hy+34} Z" fill="{h_fill}" stroke="{ol}" stroke-width="7" stroke-linejoin="round"/>'
                        + ("" if is_sil else f'<path d="M{hx-22},{hy+26} L{hx-14},{hy+42} L{hx-6},{hy+28} L{hx+6},{hy+28} L{hx+14},{hy+42} L{hx+22},{hy+26}" fill="#ffffff" stroke="{ol}" stroke-width="4" stroke-linejoin="round"/>')
                    )
            elif muzzle == "fangs":
                mx = hx + face_sh
                muzzle_svg = f'<path d="M{mx-20} {hy+22} L{mx-10} {hy+38} L{mx} {hy+22} L{mx+10} {hy+38} L{mx+20} {hy+22}" fill="#fff" stroke="{ol}" stroke-width="5" stroke-linejoin="round"/>'
            elif muzzle == "whiskers":
                muzzle_svg = f'<polygon points="{hx-8},{hy+10} {hx+8},{hy+10} {hx},{hy+18}" fill="#fb7185"/><line x1="{hx-58}" y1="{hy+12}" x2="{hx-22}" y2="{hy+17}" stroke="{ol}" stroke-width="5" stroke-linecap="round"/><line x1="{hx-56}" y1="{hy+26}" x2="{hx-22}" y2="{hy+23}" stroke="{ol}" stroke-width="5" stroke-linecap="round"/><line x1="{hx+22}" y1="{hy+17}" x2="{hx+58}" y2="{hy+12}" stroke="{ol}" stroke-width="5" stroke-linecap="round"/><line x1="{hx+22}" y1="{hy+23}" x2="{hx+56}" y2="{hy+26}" stroke="{ol}" stroke-width="5" stroke-linecap="round"/>'

            face_svg = head_geom + eyes_svg + muzzle_svg

    clip_defs += "</defs>"

    # ── 8. COMPOSITE DEPTH ORDER BY CAMERA ANGLE & BUNDLE LAYERS ───────────────
    if is_back:
        stack = f"{ground_shadow}{wings_svg}{limbs_back_svg}{pincers_svg}{body_svg}{tail_svg}{limbs_front_svg}{neck_svg}{horns_svg}{face_svg}"
    else:
        stack = f"{ground_shadow}{tail_svg}{wings_svg}{limbs_back_svg}{neck_svg}{body_svg}{limbs_front_svg}{pincers_svg}{horns_svg}{face_svg}"

    pivots = {
        "tail": [bx - rx * 0.85 if side_dir != 0 else bx, by + 10],
        "wing_l": [bx - rx * 0.62, by - 22],
        "wing_r": [bx - 20 if side_dir != 0 else bx + rx * 0.62, by - 22],
        "legs": [bx, by + ry * 0.55],
        "torso": [bx, by],
        "head": [hx, hy + hr * 0.45] if h_mount != "integrated_shell" else [bx, by],
    }
    return _assemble_rig_bundle(
        full_inner=stack,
        raw_layers={
            "tail": tail_svg,
            "wing_l": wings_l_svg,
            "wing_r": wings_r_svg,
            "legs": limbs_back_svg + limbs_front_svg,
            "torso": ground_shadow + neck_svg + body_svg + pincers_svg,
            "head": horns_svg + face_svg,
        },
        pivots=pivots,
        eyes=eye_coords,
        head_col=h_dark if is_back else h_fill,
        is_back=is_back,
        flip_x=(f == "side_left"),
        clip_defs=clip_defs,
        has_wings=(wings != "none"),
    )


def _save_rig_svgs_for_char(char_cfg: dict) -> str:
    """Render and cache front/side/back/sil SVGs AND multi-layer bundles on disk."""
    payload = {
        "_v": 5,
        "species": char_cfg.get("species"),
        "body_color": char_cfg.get("body_color"),
        "accent_color": char_cfg.get("accent_color"),
        "rig_spec": char_cfg.get("rig_spec"),
    }
    key = "crig_" + hashlib.sha1(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()[:12]
    CHAR_SVG_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    for view, facing in (("front", "front"), ("side", "side_right"), ("back", "back_ots"), ("sil", "silhouette")):
        bundle = _compile_rig_bundle(char_cfg, facing=facing)
        (CHAR_SVG_CACHE_DIR / f"{key}_{view}.svg").write_text(bundle["full"], encoding="utf-8")
        (CHAR_SVG_CACHE_DIR / f"{key}_{view}_bundle.json").write_text(
            json.dumps({"layers": bundle["layers"], "meta": bundle["meta"]}),
            encoding="utf-8",
        )
    return key


def _flip_svg_doc_x(svg_txt: str) -> str:
    return re.sub(r"<svg([^>]*)>", r'<svg\1><g transform="translate(512,0) scale(-1,1)">', svg_txt, count=1).replace("</svg>", "</g></svg>")


def _mirror_meta_x(meta: dict) -> dict:
    piv = {k: [round(512.0 - float(v[0]), 1), v[1]] for k, v in (meta.get("pivots") or {}).items() if len(v) == 2}
    eyes = [[round(512.0 - float(e[0]), 1), e[1], e[2]] for e in (meta.get("eyes") or []) if len(e) >= 3]
    out = dict(meta)
    out["pivots"] = piv
    out["eyes"] = eyes
    return out


def _load_cached_bundle(svg_key: str, facing: str) -> Optional[dict]:
    if not svg_key or not re.match(r"^[a-zA-Z0-9_\-]+$", svg_key):
        return None
    f = str(facing or "front").lower()
    view = "back" if f == "back_ots" else ("sil" if f == "silhouette" else ("side" if f in ("side_left", "side_right") else "front"))
    bp = CHAR_SVG_CACHE_DIR / f"{svg_key}_{view}_bundle.json"
    if not bp.exists():
        return None
    try:
        data = json.loads(bp.read_text(encoding="utf-8"))
        if f == "side_left" and view == "side":
            data["layers"] = {k: _flip_svg_doc_x(v) for k, v in (data.get("layers") or {}).items()}
            data["meta"] = _mirror_meta_x(data.get("meta") or {})
        return data
    except Exception:
        return None


def get_rig_manifest(char_cfg: dict, facing: str = "front") -> dict:
    svg_key = str((char_cfg or {}).get("svg_key") or "")
    f = str(facing or "front").lower()
    cached = _load_cached_bundle(svg_key, f) if svg_key else None
    if cached and cached.get("meta"):
        return cached["meta"]
    return _compile_rig_bundle(char_cfg or {}, facing=f)["meta"]


def rasterize_rig_layer(char_cfg: dict, layer_name: str, w_px: int = 384, h_px: int = 384, facing: str = "front") -> Image.Image:
    species = str((char_cfg or {}).get("species") or "dragon").lower()
    svg_key = str((char_cfg or {}).get("svg_key") or "")
    c1 = str((char_cfg or {}).get("body_color") or (char_cfg or {}).get("hoodie_color") or "")
    c2 = str((char_cfg or {}).get("accent_color") or "")
    f = str(facing or "front").lower()
    lname = str(layer_name or "torso").lower()
    w, h = max(32, int(round(w_px))), max(32, int(round(h_px)))
    key = ("layer_im", species, svg_key, c1, c2, f, lname, w, h)
    with _CHAR_LOCK:
        hit = _CHAR_SPRITE_CACHE.get(key)
        if hit is not None:
            _CHAR_SPRITE_CACHE.move_to_end(key)
            return hit

    cached = _load_cached_bundle(svg_key, f) if svg_key else None
    layers = (cached.get("layers") if cached else None) or _compile_rig_bundle(char_cfg or {}, facing=f)["layers"]
    svg = layers.get(lname) or _build_compositional_rig_svg(char_cfg or {}, facing=f)
    png_bytes = resvg_py.svg_to_bytes(svg_string=svg, width=w, height=h)
    with Image.open(io.BytesIO(png_bytes)) as im:
        rgba = im.convert("RGBA")
        if rgba.size != (w, h):
            rgba = rgba.resize((w, h), Image.Resampling.LANCZOS)
    with _CHAR_LOCK:
        _CHAR_SPRITE_CACHE[key] = rgba
        while len(_CHAR_SPRITE_CACHE) > 256:
            _CHAR_SPRITE_CACHE.popitem(last=False)
    return rgba


def get_rig_layer_png_bytes(char_cfg: dict, layer_name: str, size_px: int = 384, facing: str = "front") -> bytes:
    species = str((char_cfg or {}).get("species") or "dragon").lower()
    svg_key = str((char_cfg or {}).get("svg_key") or "")
    c1 = str((char_cfg or {}).get("body_color") or (char_cfg or {}).get("hoodie_color") or "")
    c2 = str((char_cfg or {}).get("accent_color") or "")
    f = str(facing or "front").lower()
    lname = str(layer_name or "torso").lower()
    sz = max(48, int(round(size_px)))
    key = ("layer_png", species, svg_key, c1, c2, f, lname, sz)
    with _CHAR_LOCK:
        hit = _CHAR_PNG_CACHE.get(key)
        if hit is not None:
            _CHAR_PNG_CACHE.move_to_end(key)
            return hit
    cached = _load_cached_bundle(svg_key, f) if svg_key else None
    layers = (cached.get("layers") if cached else None) or _compile_rig_bundle(char_cfg or {}, facing=f)["layers"]
    svg = layers.get(lname) or '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" width="512" height="512"></svg>'
    data = resvg_py.svg_to_bytes(svg_string=svg, width=sz, height=sz)
    with _CHAR_LOCK:
        _CHAR_PNG_CACHE[key] = data
        while len(_CHAR_PNG_CACHE) > 256:
            _CHAR_PNG_CACHE.popitem(last=False)
    return data


def _load_cached_svg(svg_key: str, facing: str) -> Optional[str]:
    if not svg_key or not re.match(r"^[a-zA-Z0-9_\-]+$", svg_key):
        return None
    f = str(facing or "front").lower()
    view = "back" if f == "back_ots" else ("sil" if f == "silhouette" else ("side" if f in ("side_left", "side_right") else "front"))
    p = CHAR_SVG_CACHE_DIR / f"{svg_key}_{view}.svg"
    if not p.exists():
        return None
    txt = p.read_text(encoding="utf-8")
    if f == "side_left" and view == "side":
        txt = re.sub(r"<svg([^>]*)>", r'<svg\1><g transform="translate(512,0) scale(-1,1)">', txt, count=1).replace("</svg>", "</g></svg>")
    return txt


def build_character_asset_svg(asset_id: str, color_variant: Optional[str] = None, flip_x: bool = False, facing: str = "front") -> str:
    sp = str(asset_id or "char_dragon").replace("char_", "")
    eff_facing = "side_left" if flip_x and facing == "front" else facing
    return _build_compositional_rig_svg({"species": sp, "body_color": color_variant}, facing=eff_facing)


def rasterize_assembled_character(char_cfg: dict, w_px: int = 384, h_px: int = 384, facing: str = "front") -> Image.Image:
    species = str((char_cfg or {}).get("species") or "dragon").lower()
    svg_key = str((char_cfg or {}).get("svg_key") or "")
    c1 = str((char_cfg or {}).get("body_color") or (char_cfg or {}).get("hoodie_color") or "")
    c2 = str((char_cfg or {}).get("accent_color") or "")
    f = str(facing or "front").lower()
    w = max(32, int(round(w_px)))
    h = max(32, int(round(h_px)))
    key = (species, svg_key, c1, c2, f, w, h)
    with _CHAR_LOCK:
        hit = _CHAR_SPRITE_CACHE.get(key)
        if hit is not None:
            _CHAR_SPRITE_CACHE.move_to_end(key)
            return hit

    svg = _load_cached_svg(svg_key, f) if svg_key else None
    if not svg:
        svg = _build_compositional_rig_svg(char_cfg or {}, facing=f)
    png_bytes = resvg_py.svg_to_bytes(svg_string=svg, width=w, height=h)
    with Image.open(io.BytesIO(png_bytes)) as im:
        rgba = im.convert("RGBA")
        if rgba.size != (w, h):
            rgba = rgba.resize((w, h), Image.Resampling.LANCZOS)
    with _CHAR_LOCK:
        _CHAR_SPRITE_CACHE[key] = rgba
        while len(_CHAR_SPRITE_CACHE) > 128:
            _CHAR_SPRITE_CACHE.popitem(last=False)
    return rgba


def get_assembled_character_png_bytes(char_cfg: dict, size_px: int = 384, facing: str = "front") -> bytes:
    species = str((char_cfg or {}).get("species") or "dragon").lower()
    svg_key = str((char_cfg or {}).get("svg_key") or "")
    c1 = str((char_cfg or {}).get("body_color") or (char_cfg or {}).get("hoodie_color") or "")
    c2 = str((char_cfg or {}).get("accent_color") or "")
    f = str(facing or "front").lower()
    sz = max(48, int(round(size_px)))
    key = ("png", species, svg_key, c1, c2, f, sz)
    with _CHAR_LOCK:
        hit = _CHAR_PNG_CACHE.get(key)
        if hit is not None:
            _CHAR_PNG_CACHE.move_to_end(key)
            return hit
    svg = _load_cached_svg(svg_key, f) if svg_key else None
    if not svg:
        svg = _build_compositional_rig_svg(char_cfg or {}, facing=f)
    data = resvg_py.svg_to_bytes(svg_string=svg, width=sz, height=sz)
    with _CHAR_LOCK:
        _CHAR_PNG_CACHE[key] = data
        while len(_CHAR_PNG_CACHE) > 128:
            _CHAR_PNG_CACHE.popitem(last=False)
    return data


def rasterize_character_sprite(asset_id: str, w_px: int, h_px: int, color_variant: Optional[str] = None, flip_x: bool = False) -> Image.Image:
    sp = str(asset_id or "char_dragon").replace("char_", "")
    return rasterize_assembled_character({"species": sp, "body_color": color_variant}, w_px=w_px, h_px=h_px, facing="side_left" if flip_x else "front")


def get_character_asset_png_bytes(asset_id: str, size_px: int = 240, color_variant: Optional[str] = None, flip_x: bool = False) -> bytes:
    sp = str(asset_id or "char_dragon").replace("char_", "")
    return get_assembled_character_png_bytes({"species": sp, "body_color": color_variant}, size_px=size_px, facing="side_left" if flip_x else "front")


_KEYWORD_TO_PRESET = [
    (("rồng châu á", "rồng á", "rồng phương đông", "asian dragon", "chinese dragon", "lung"), "asian_dragon"),
    (("rồng", "dragon", "wyvern"), "dragon"),
    (("con rết", "rết", "centipede"), "centipede"),
    (("cuốn chiếu", "millipede"), "millipede"),
    (("sâu bướm", "con sâu", "caterpillar"), "caterpillar"),
    (("hươu cao cổ", "giraffe"), "giraffe"),
    (("khủng long cổ dài", "brachiosaurus", "diplodocus", "sauropod"), "brachiosaurus"),
    (("cá sấu", "crocodile", "alligator", "croc"), "crocodile"),
    (("thằn lằn", "kỳ đà", "tắc kè", "lizard", "chameleon", "iguana", "gecko"), "lizard"),
    (("tôm hùm", "con tôm", "lobster", "crayfish", "shrimp"), "lobster"),
    (("con bướm", "bướm", "butterfly", "moth"), "butterfly"),
    (("bọ ngựa", "mantis", "praying mantis"), "mantis"),
    (("bọ cánh cứng", "bọ hung", "bọ rùa", "beetle", "ladybug", "scarab"), "beetle"),
    (("cá voi", "whale", "orca"), "whale"),
    (("cá heo", "dolphin"), "dolphin"),
    (("cá đuối", "stingray", "manta ray"), "stingray"),
    (("con sứa", "sứa", "jellyfish"), "jellyfish"),
    (("chim cánh cụt", "cánh cụt", "penguin"), "penguin"),
    (("cú mèo", "con cú", "owl"), "owl"),
    (("con dơi", "dơi", "bat"), "bat"),
    (("tê giác", "rhino", "rhinoceros"), "rhino"),
    (("hà mã", "hippo", "hippopotamus"), "hippo"),
    (("tuần lộc", "hươu sao", "con hươu", "con nai", "deer", "stag", "reindeer"), "deer"),
    (("con thỏ", "thỏ", "rabbit", "bunny", "hare"), "rabbit"),
    (("gấu trúc", "panda"), "panda"),
    (("con hổ", "con cọp", "hổ", "cọp", "tiger"), "tiger"),
    (("con cáo", "cáo đỏ", "fox"), "fox"),
    (("hồ ly", "kitsune"), "kitsune"),
    (("con khỉ", "khỉ", "tinh tinh", "monkey", "gorilla", "ape"), "monkey"),
    (("gà trống", "con gà", "rooster", "chicken"), "rooster"),
    (("lạc đà", "camel", "llama"), "camel"),
    (("con rắn", "rắn", "hổ mang", "snake", "cobra", "viper", "python"), "snake"),
    (("con bò", "bò sữa", "bò tót", "trâu", "cow", "bull", "ox", "buffalo"), "cow"),
    (("con voi", "voi", "elephant", "mammoth"), "elephant"),
    (("con heo", "con lợn", "heo", "lợn", "pig", "boar"), "pig"),
    (("kỳ lân", "unicorn", "pegasus"), "unicorn"),
    (("con ngựa", "ngựa", "horse"), "horse"),
    (("bọ cạp", "scorpion"), "scorpion"),
    (("nhện", "spider", "tarantula"), "spider"),
    (("con cua", "cua", "crab"), "crab"),
    (("con rùa", "rùa", "turtle", "tortoise"), "turtle"),
    (("khủng long", "dinosaur", "t-rex", "trex", "raptor"), "dinosaur"),
    (("con vịt", "vịt", "duck"), "duck"),
    (("con ếch", "ếch", "nhái", "frog", "toad"), "frog"),
    (("con ong", "ong", "bee", "wasp", "hornet"), "bee"),
    (("bạch tuộc", "mực", "octopus", "squid", "kraken"), "octopus"),
    (("phượng hoàng", "phoenix"), "phoenix"),
    (("ác quỷ", "quỷ", "demon", "oni"), "demon"),
    (("thiên thần", "angel"), "angel"),
    (("tử thần", "reaper", "ghost"), "reaper"),
    (("người sói", "werewolf"), "werewolf"),
    (("bóng đêm", "shadow beast"), "shadow_beast"),
    (("golem", "robot", "người máy", "cyber", "mecha"), "golem"),
    (("sói", "wolf"), "wolf"),
    (("mèo", "cat", "kitty"), "cat"),
    (("sư tử", "lion"), "lion"),
    (("gấu", "bear"), "bear"),
    (("đại bàng mỹ", "đại bàng đầu trắng", "bald eagle", "đại bàng", "chim ưng", "chim", "eagle", "hawk", "falcon", "bird"), "eagle"),
    (("cá mập", "shark"), "shark"),
    (("quái vật", "monster", "alien"), "monster"),
]

_COLOR_HINTS = [
    (("đỏ", "red", "lửa", "huyết", "crimson", "fire"), "#dc2626"),
    (("xanh dương", "blue", "biển", "băng", "tuyết", "ice", "cyan"), "#0284c7"),
    (("xanh lá", "green", "độc", "rừng", "emerald", "lục"), "#16a34a"),
    (("tím", "purple", "violet", "bóng đêm", "shadow"), "#7c3aed"),
    (("vàng", "gold", "yellow", "hoàng kim", "sét"), "#eab308"),
    (("cam", "orange", "dung nham"), "#ea580c"),
    (("hồng", "pink", "rose"), "#f472b6"),
    (("trắng", "white", "bạc", "silver"), "#f8fafc"),
    (("đen", "black", "dark", "tối"), "#1e293b"),
    (("nâu", "brown"), "#92400e"),
]


def _default_vector_description(species: str, rig_spec: dict, c1: str, c2: str) -> str:
    if species == "human":
        return f"Nhân vật Stickman 2D Vector nét viền đậm #141724, hoodie màu {c1}, phối chi tiết {c2}."
    return (
        f"[Bản thiết kế 2D Vector Chi Tiết — {species.upper()}]\n"
        f"- 1. Hình khối & Tỷ lệ: Thân dạng {rig_spec.get('body_shape')}, màu chủ đạo {c1}, phối {c2}, viền đậm #141724.\n"
        f"- 2. Bề mặt & Cel-Shading: Họa tiết {rig_spec.get('body_pattern')}, chất liệu {rig_spec.get('surface_detail', 'smooth_cel')} kèm bóng gầm và mảng sáng phản quang.\n"
        f"- 3. Đầu, Mắt & Chi tiết mặt: Đầu gắn {rig_spec.get('head_mount', 'neck')} ({rig_spec.get('head_shape')}), mắt {rig_spec.get('eye_style', 'normal')}, mõm/miệng {rig_spec.get('muzzle')}, sừng/tai/râu {rig_spec.get('horns_ears')}.\n"
        f"- 4. Khớp Chân & Càng: {rig_spec.get('limb_layout')} (bàn chân {rig_spec.get('foot_style')}, kìm: {'có' if rig_spec.get('front_pincers') else 'không'}), chân lớp sau tối màu tạo chiều sâu.\n"
        f"- 5. 3 Góc quay: Chính diện thấy mặt/mắt/kìm đối xứng; Góc nghiêng profile lộ rõ đốt thân, khớp chân & đuôi {rig_spec.get('tail')}; Sau lưng thấy lưng giáp/vân, gáy & đuôi."
    )


def _strip_svg_bg_and_validate(raw_svg: str) -> str:
    m = re.search(r"<svg[\s\S]*?</svg>", str(raw_svg or ""), re.I)
    if not m:
        return ""
    svg = m.group(0)
    svg = re.sub(r'<rect\b[^>]*width=["\'](?:512|100%)["\'][^>]*height=["\'](?:512|100%)["\'][^>]*/?>', "", svg, flags=re.I)
    if "<script" in svg.lower() or "<foreignobject" in svg.lower():
        return ""
    try:
        png = resvg_py.svg_to_bytes(svg_string=svg, width=128, height=128)
        if len(png) < 200:
            return ""
    except Exception:
        return ""
    return svg


def _synthesize_custom_svg_angles(prompt: str, vector_desc: str, api_key: str) -> Optional[dict]:
    """For rare creatures outside our 55+ built-in anatomies, synthesize transparent multi-angle 2D SVGs cleanly."""
    from concurrent.futures import ThreadPoolExecutor
    from modules.script_gen import _call_llm

    def _gen(angle: str, rule: str):
        sp = (
            "Bạn là Họa sĩ Vector 2D SVG (viewBox='0 0 512 512', width='512', height='512'). "
            "Xuất DUY NHẤT 1 thẻ <svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 512 512' width='512' height='512'>...</svg>. "
            "Phong cách Kurzgesagt / Brawl Stars: viền đậm stroke='#141724' stroke-width='9' stroke-linejoin='round', nền TRONG SUỐT tuyệt đối (KHÔNG vẽ rect nền toàn khung), Cel-Shading nhiều lớp, KHÔNG dùng <image>/<foreignObject>/markdown. "
            + rule
        )
        raw, _ = _call_llm(sp, f"Sinh vật: {prompt}\nĐặc tả: {vector_desc}", api_key=api_key, temperature=0.25, max_tokens=6144)
        return angle, _strip_svg_bg_and_validate(raw)

    tasks = [
        ("front", "GÓC CHÍNH DIỆN (Front View): Quay mặt thẳng về phía người xem, bố cục cân đối gọn giữa khung 512x512."),
        ("side", "GÓC NGHIÊNG PHẢI (Side Profile): Sinh vật quay mặt sang PHẢI, lộ rõ chiều dài thân, khớp chân và đuôi."),
    ]
    out = {}
    with ThreadPoolExecutor(max_workers=2) as ex:
        for angle, valid_svg in ex.map(lambda t: _gen(*t), tasks):
            if valid_svg:
                out[angle] = valid_svg
    return out if out.get("front") else None


def _save_custom_angle_svgs(payload_key_seed: dict, svgs_by_view: dict) -> str:
    key = "crig_" + hashlib.sha1(json.dumps(payload_key_seed, sort_keys=True).encode("utf-8")).hexdigest()[:12]
    CHAR_SVG_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    front_svg = svgs_by_view.get("front") or ""
    side_svg = svgs_by_view.get("side") or front_svg
    back_svg = svgs_by_view.get("back") or (
        re.sub(r"</svg>\s*$", "</g></svg>", re.sub(r"<svg([^>]*)>", r'<svg\1><g opacity="0.88">', re.sub(r'fill="(?!none)[^"]*"', 'fill="#1e293b"', front_svg), count=1))
        if front_svg else ""
    )
    sil_svg = svgs_by_view.get("sil") or (
        re.sub(r"</svg>\s*$", "</g></svg>", re.sub(r"<svg([^>]*)>", r'<svg\1><g opacity="0.92">', re.sub(r'fill="(?!none)[^"]*"', 'fill="#0b0e1a"', front_svg), count=1))
        if front_svg else ""
    )
    for view, content in (("front", front_svg), ("side", side_svg), ("back", back_svg), ("sil", sil_svg)):
        if content:
            (CHAR_SVG_CACHE_DIR / f"{key}_{view}.svg").write_text(content, encoding="utf-8")
    return key


def search_online_vector_library(query: str, limit: int = 16) -> list[dict]:
    """
    Search BOTH our 55+ High-Craft 5-Angle Procedural Rigs AND 20,000+ Open-Source Online SVGs
    via Iconify (fluent-emoji-flat, noto, openmoji, twemoji, game-icons).
    """
    q = str(query or "").strip()
    low = q.lower()
    results: list[dict] = []

    for keys, sp_id in _KEYWORD_TO_PRESET:
        if sp_id in PRESET_RIG_SPECS and (not low or any(k in low or low in k for k in keys)):
            pm = PRESET_RIG_SPECS[sp_id]
            if not any(r.get("species") == sp_id for r in results):
                results.append({
                    "id": f"char_{sp_id}",
                    "source": "preset",
                    "badge": "5-GÓC RIG",
                    "species": sp_id,
                    "label": pm["label"],
                    "preview_url": f"/api/characters/sprite.png?species={sp_id}&facing=front&size=128",
                })

    if q:
        try:
            from modules.iconify_engine import search_iconify
            ico_hits = search_iconify(q, limit=max(6, min(20, int(limit))))
            for item in ico_hits:
                results.append({
                    "id": item["id"],
                    "source": "iconify",
                    "badge": item.get("prefix", "SVG").upper().replace("FLUENT-EMOJI-FLAT", "FLUENT"),
                    "species": re.sub(r"[^a-z0-9_]+", "_", item.get("name", "creature")).strip("_"),
                    "label": item.get("label", item["id"]),
                    "preview_url": item.get("preview_url") or f"/api/vector-assets/{item['id']}.png",
                })
        except Exception as exc:
            print(f"[char_director] online iconify search err: {exc}")
    return results[:limit]


def apply_online_vector_asset(
    ico_id: str,
    label: str = "",
    body_color: str = "#e8263e",
    accent_color: str = "#facc15",
    existing_facing: str = "front",
) -> dict:
    """Download an open-source SVG from Iconify (Fluent/Noto/OpenMoji/Game-Icons) & wrap it into 5 angle views."""
    from modules.iconify_engine import get_iconify_svg, parse_iconify_id
    parsed = parse_iconify_id(ico_id)
    if not parsed:
        raise ValueError(f"Invalid online vector id: {ico_id}")
    prefix, name = parsed
    raw_svg = get_iconify_svg(ico_id)
    if not raw_svg:
        raise RuntimeError(f"Could not fetch online SVG for {ico_id}")

    vb_m = re.search(r'viewBox=["\']([^"\']+)["\']', raw_svg, re.I)
    vb = vb_m.group(1) if vb_m else "0 0 256 256"
    parts_vb = [float(x) for x in re.findall(r"[-+]?\d*\.?\d+", vb)[:4]]
    vx, vy, vw, vh = (parts_vb if len(parts_vb) == 4 else [0.0, 0.0, 256.0, 256.0])
    inner = re.sub(r"^[\s\S]*?<svg[^>]*>", "", raw_svg, count=1, flags=re.I)
    inner = re.sub(r"</svg>\s*$", "", inner, flags=re.I)
    scale = 360.0 / max(1.0, max(vw, vh))
    tx = 256.0 - (vx + vw * 0.5) * scale
    ty = 248.0 - (vy + vh * 0.5) * scale
    base_group = f'<g transform="translate({tx:.2f},{ty:.2f}) scale({scale:.4f})">{inner}</g>'

    shadow = '<ellipse cx="256" cy="446" rx="126" ry="18" fill="#000000" opacity="0.24"/>'
    front_svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" width="512" height="512">{shadow}{base_group}</svg>'
    side_svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" width="512" height="512">{shadow}<g transform="translate(24,0) scale(0.92 1)">{base_group}</g></svg>'
    dark_inner = re.sub(r'fill="(?!none)[^"]*"', f'fill="{_hex_shade(body_color, 0.45)}"', inner)
    back_group = f'<g transform="translate({tx:.2f},{ty:.2f}) scale({scale:.4f})">{dark_inner}</g>'
    back_svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" width="512" height="512">{shadow}{back_group}</svg>'
    sil_inner = re.sub(r'fill="(?!none)[^"]*"', 'fill="#0b0e1a"', inner)
    sil_svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" width="512" height="512"><g transform="translate({tx:.2f},{ty:.2f}) scale({scale:.4f})">{sil_inner}</g></svg>'

    species = re.sub(r"[^a-z0-9_]+", "_", name).strip("_") or "creature"
    svg_key = _save_custom_angle_svgs({"_online": ico_id, "body_color": body_color}, {
        "front": front_svg, "side": side_svg, "back": back_svg, "sil": sil_svg,
    })
    clean_lbl = label or name.replace("-", " ").title()
    return {
        "prompt": clean_lbl,
        "vector_description": (
            f"[Kho Vector Online — {prefix.upper()}: {clean_lbl}]\n"
            f"- Nhập trực tiếp từ thư viện Vector 2D mã nguồn mở quốc tế ({ico_id}), chuẩn hóa khung 512x512 kèm bóng đổ & 5 góc hiển thị (Thẳng, Nghiêng Trái/Phải, Sau lưng, Bóng)."
        ),
        "parts": {"nguồn": prefix, "asset": name, "chế độ": "vector_svg_512"},
        "rig_spec": {"online_id": ico_id},
        "archetype": "animal",
        "species": species,
        "svg_key": svg_key,
        "asset_id": "",
        "hoodie_color": body_color,
        "body_color": body_color,
        "accent_color": accent_color,
        "aura_fx": "none",
        "eye_style": "oval",
        "accessory": "none",
        "facing": existing_facing if existing_facing in ("front", "side_left", "side_right", "back_ots", "silhouette") else "front",
        "scale": 1.05,
    }


def _format_vector_description(val) -> str:
    if isinstance(val, dict):
        lines = []
        for k, v in val.items():
            ks = str(k or "").strip()
            vs = str(v or "").strip()
            if ks and vs:
                lines.append(f"- {ks}: {vs}")
            elif vs:
                lines.append(vs)
        return "\n".join(lines).strip()
    if isinstance(val, list):
        return "\n".join(str(x).strip() for x in val if str(x or "").strip()).strip()
    return str(val or "").strip()


def generate_character_from_prompt(
    prompt: str,
    category: str = "auto",
    render_mode: str = "rig",
    api_key: Optional[str] = None,
    existing_facing: str = "front",
) -> dict:
    """
    Ask Gemini (_call_llm) to analyze ANY creature geometrically as a 5-part 2D Vector blueprint
    (`vector_description` + `rig_spec`). Uses our 55+ high-craft biological body plans (`myriapod`,
    `long_neck`, `reptile_long`, `aquatic_streamline`, `winged_insect`, `jellyfish`, `crab`, `cow`, etc.)
    AND synthesizes bespoke multi-angle SVGs cleanly if a brand-new exotic creature falls outside presets!
    """
    raw_prompt = str(prompt or "").strip()
    low = raw_prompt.lower()
    cat = str(category or "auto").strip().lower()

    archetype = "stickman"
    species = "human"
    body_color = "#e8263e"
    accent_color = "#facc15"
    aura_fx = "none"
    rig_spec = dict(PRESET_RIG_SPECS["cow"]["rig_spec"])

    matched_preset = None
    for keys, sp_id in _KEYWORD_TO_PRESET:
        if any(k in low for k in keys):
            matched_preset = sp_id
            break

    if matched_preset and matched_preset in PRESET_RIG_SPECS:
        pm = PRESET_RIG_SPECS[matched_preset]
        species = matched_preset
        archetype = pm["archetype"]
        body_color = pm["body_color"]
        accent_color = pm["accent_color"]
        aura_fx = pm["aura_fx"]
        rig_spec = dict(pm["rig_spec"])
    elif cat in ("animal", "beast", "mythical"):
        default_sp = {"animal": "cow", "beast": "scorpion", "mythical": "asian_dragon"}[cat]
        pm = PRESET_RIG_SPECS[default_sp]
        species = default_sp
        archetype = cat
        body_color, accent_color, aura_fx = pm["body_color"], pm["accent_color"], pm["aura_fx"]
        rig_spec = dict(pm["rig_spec"])

    for ckeys, chex in _COLOR_HINTS:
        if any(ck in low for ck in ckeys):
            body_color = chex
            break

    if any(k in low for k in ("lửa", "fire", "flame", "cháy")):
        aura_fx = "fire"
    elif any(k in low for k in ("sét", "điện", "lightning", "thunder", "cyber")):
        aura_fx = "lightning"
    elif any(k in low for k in ("bóng tối", "shadow", "hắc")):
        aura_fx = "shadow"
    elif any(k in low for k in ("thánh", "ánh sáng", "holy", "tiên")):
        aura_fx = "holy"

    body_state = "normal"
    if any(k in low for k in ("béo phì", "béo", "mập", "mũm mĩm", "nặng cân", "to lớn", "bloated", "fat", "obese", "chubby")):
        body_state = "bloated_2x"
    elif any(k in low for k in ("gầy", "ốm", "xương xẩu", "suy dinh dưỡng", "withered", "skinny", "thin")):
        body_state = "withered_thin"
    elif any(k in low for k in ("đóng băng", "băng giá", "frozen", "ice")):
        body_state = "frozen_solid"

    vector_description = _default_vector_description(species, rig_spec, body_color, accent_color)
    needs_custom_svg = False

    key = (api_key or os.getenv("GEMINI_API_KEY", "")).strip()
    if raw_prompt and len(raw_prompt) >= 3:
        try:
            from modules.script_gen import _call_llm, _extract_json
            sys_p = (
                "Bạn là Giám đốc Mỹ thuật & Kiến trúc sư Lắp ghép Nhân vật 2D Vector (phong cách Kurzgesagt / Brawl Stars sắc nét, Cel-Shading nhiều lớp, viền đậm #141724).\n"
                "Nhiệm vụ: phân tích sinh vật/nhân vật từ mô tả của người dùng thành `rig_spec` chuẩn xác và bản đặc tả 5 phần bằng tiếng Việt tự nhiên.\n"
                "Trả về JSON duy nhất với các trường:\n"
                "1) `species`: tên tiếng Anh viết liền không dấu (VD: eagle, owl, penguin, duck, centipede, crab, cow, giraffe, crocodile, lobster, butterfly, mantis, whale, jellyfish, rhino, panda, scorpion, asian_dragon, snake, dragon, elephant, wolf, cat, spider, turtle, dinosaur, frog, bee, shark, octopus, human).\n"
                "2) `archetype`: stickman | animal | beast | mythical.\n"
                "3) `body_color` (#hex màu thân chính), `accent_color` (#hex màu phụ/mắt/khớp), `aura_fx`: none|fire|lightning|shadow|holy, `body_state`: normal|bloated_2x (béo phì/mập)|withered_thin (gầy)|frozen_solid (đóng băng).\n"
                "4) `needs_custom_svg`: true CHỈ KHI sinh vật này quá kỳ lạ/lai ghép không thuộc các dáng sinh học có sẵn (VD: hydra 3 đầu, quái vật pha lê nhiều tay), ngược lại để false.\n"
                "5) `rig_spec`: object ghép hình học bắt buộc dùng đúng các giá trị:\n"
                "   - `body_shape`: round | oval_horizontal | oval_vertical | avian (chim/đại bàng/cú/vịt/cánh cụt/phượng hoàng) | segmented | serpentine | block | myriapod | long_neck | reptile_long (CHỈ dùng cho cá sấu/thằn lằn KHÔNG cánh; với rồng có cánh bắt buộc dùng oval_vertical hoặc oval_horizontal + wings:\"bat\") | crustacean_long | aquatic_streamline | winged_insect | jellyfish\n"
                "   - `body_pattern`: none | cow_spots | giraffe_spots | spots | panda_patches | shell | tiger_stripes | scales | dorsal_scutes | butterfly_wings | belly\n"
                "   - `limb_layout`: quadruped_4 | biped_2 | arthropod_6 | arthropod_8 | arthropod_14 | tentacles | fins | none\n"
                "   - `foot_style`: hoof | paw | claw | pillar | webbed | none\n"
                "   - `front_pincers`: true | false\n"
                "   - `has_arms`: true | false (chim/bò/chó/thú 4 chân phải để false; người/rồng/golem để true)\n"
                "   - `head_color`: #hex màu đầu riêng (VD đại bàng đầu trắng dùng \"#ffffff\"), `tail_color`: #hex màu đuôi riêng, `limb_color`: #hex màu chân riêng (VD chân chim vàng \"#facc15\")\n"
                "   - `head_mount`: neck | integrated_shell\n"
                "   - `head_shape`: round | oval | angular | block\n"
                "   - `eye_style`: normal | eyestalks | compound | fierce | cute\n"
                "   - `surface_detail`: smooth_cel | carapace_plates | fur_tufts | dragon_scales | armor_rivets | feather_layers\n"
                "   - `collar_accessory`: none | cow_bell | spiked_collar | gold_torc\n"
                "   - `muzzle`: cow_broad | trunk | canine_snout | croc_jaws | hooked_beak (mỏ quặp đại bàng/cú/phượng hoàng) | beak (mỏ dẹt vịt) | fangs | forked_tongue | dragon_whiskers | whiskers | none\n"
                "   - `horns_ears`: cow_horns | giant_ears | pointed_ears | round_ears | rabbit_ears | curved_horns | deer_antlers | unicorn_horn | rhino_horn | ossicones | antennae | owl_tufts | lion_mane | crest | halo | dorsal_fin | none\n"
                "   - `wings`: none | bat | feathered | flippers | insect | butterfly\n"
                "   - `tail`: none | cow_tuft | scorpion_stinger | cerci_fork | croc_tail | fish_fluke | bushy | dragon_tuft | spade | plume | nine_tails | stub\n"
                "6) `vector_description`: MỘT chuỗi văn bản thuần túy (KHÔNG trả về object/dict JSON lồng bên trong) bằng tiếng Việt tự nhiên (TUYỆT ĐỐI KHÔNG viết mã tiếng Anh kỹ thuật như 'biped_2', 'oval_horizontal', 'integrated_shell', 'feather_layers'), trình bày xuống dòng theo đúng 5 mục:\n"
                "   - 1. Hình khối & Tỷ lệ (dạng thân, đầu nối cổ hay gắn mai, tỷ lệ cánh/chân).\n"
                "   - 2. Bảng màu & Tạo khối Cel-Shading (màu thân/đầu/đuôi/chân, lớp vảy/lông vũ/vỏ giáp, highlight sáng, bóng đổ gầm).\n"
                "   - 3. Đầu, Mắt & Chi tiết khuôn mặt (màu đầu, mắt/mí mắt, mỏ quặp/mõm/sừng/râu).\n"
                "   - 4. Khớp Chân / Cánh / Càng (cách gắn chân/móng vuốt/cánh nhiều lớp lông, KHÔNG mọc thừa bộ phận).\n"
                "   - 5. Quy tắc 3 góc quay thực tế (Chính diện thấy gì, Nghiêng Trái/Phải thấy gì, Sau lưng thấy gáy/lưng/đuôi ra sao).\n"
                "Output ONLY valid JSON."
            )
            raw_llm, _ = _call_llm(sys_p, f'Yêu cầu nhân vật: "{raw_prompt}"', api_key=key, temperature=0.36, max_tokens=2048)
            data = _extract_json(raw_llm)

            cand_sp = re.sub(r"[^a-z0-9_]+", "_", str(data.get("species") or "").lower()).strip("_")
            if cand_sp and not matched_preset:
                species = cand_sp
            elif matched_preset:
                species = matched_preset
            if data.get("archetype") in ("stickman", "animal", "beast", "mythical"):
                archetype = data["archetype"]
            if re.match(r"^#[0-9a-fA-F]{6}$", str(data.get("body_color") or "")):
                body_color = data["body_color"]
            if re.match(r"^#[0-9a-fA-F]{6}$", str(data.get("accent_color") or "")):
                accent_color = data["accent_color"]
            if data.get("aura_fx") in ("none", "fire", "lightning", "shadow", "holy"):
                aura_fx = data["aura_fx"]
            if data.get("body_state") in ("normal", "bloated_2x", "withered_thin", "frozen_solid"):
                body_state = data["body_state"]
            needs_custom_svg = bool(data.get("needs_custom_svg")) and (species not in PRESET_RIG_SPECS)

            if isinstance(data.get("rig_spec"), dict):
                valid_maps = {
                    "body_shape": ("round", "oval_horizontal", "oval_vertical", "avian", "segmented", "serpentine", "block", "myriapod", "long_neck", "reptile_long", "crustacean_long", "aquatic_streamline", "winged_insect", "jellyfish"),
                    "body_pattern": ("none", "cow_spots", "giraffe_spots", "spots", "panda_patches", "shell", "tiger_stripes", "scales", "dorsal_scutes", "butterfly_wings", "belly"),
                    "limb_layout": ("quadruped_4", "biped_2", "arthropod_6", "arthropod_8", "arthropod_14", "tentacles", "fins", "none"),
                    "foot_style": ("hoof", "paw", "claw", "pillar", "webbed", "none"),
                    "head_mount": ("neck", "integrated_shell"),
                    "head_shape": ("round", "oval", "angular", "block"),
                    "eye_style": ("normal", "eyestalks", "compound", "fierce", "cute"),
                    "surface_detail": ("smooth_cel", "carapace_plates", "fur_tufts", "dragon_scales", "armor_rivets", "feather_layers"),
                    "collar_accessory": ("none", "cow_bell", "spiked_collar", "gold_torc"),
                    "muzzle": ("cow_broad", "trunk", "canine_snout", "croc_jaws", "hooked_beak", "beak", "fangs", "forked_tongue", "dragon_whiskers", "whiskers", "none"),
                    "horns_ears": ("cow_horns", "giant_ears", "pointed_ears", "round_ears", "rabbit_ears", "curved_horns", "deer_antlers", "unicorn_horn", "rhino_horn", "ossicones", "antennae", "owl_tufts", "lion_mane", "crest", "halo", "dorsal_fin", "none"),
                    "wings": ("none", "bat", "feathered", "flippers", "insect", "butterfly"),
                    "tail": ("none", "cow_tuft", "scorpion_stinger", "cerci_fork", "croc_tail", "fish_fluke", "bushy", "dragon_tuft", "spade", "plume", "nine_tails", "stub"),
                }
                for rk, allowed in valid_maps.items():
                    rv = str(data["rig_spec"].get(rk) or "").strip().lower()
                    if rv in allowed:
                        rig_spec[rk] = rv
                for ck in ("head_color", "tail_color", "limb_color"):
                    cv = str(data["rig_spec"].get(ck) or "").strip()
                    if re.match(r"^#[0-9a-fA-F]{6}$", cv):
                        rig_spec[ck] = cv
                if "front_pincers" in data["rig_spec"]:
                    rig_spec["front_pincers"] = bool(data["rig_spec"]["front_pincers"])
                if "has_arms" in data["rig_spec"]:
                    rig_spec["has_arms"] = bool(data["rig_spec"]["has_arms"])

            formatted_desc = _format_vector_description(data.get("vector_description"))
            if formatted_desc:
                vector_description = formatted_desc
        except Exception as exc:
            print(f"[char_director] LLM fallback used ({exc})")

    if species == "human" and any(w in low for w in ("con ", "quái", "thú", "bò", "cua", "rết", "rồng", "rắn", "bọ", "voi", "nhện", "cá", "chim", "đại bàng", "sói", "rùa", "hươu", "tôm", "bướm", "sứa")):
        species = matched_preset or "cow"
        archetype = "animal"

    if species == "dragon":
        if rig_spec.get("body_shape") in ("reptile_long", "serpentine", ""):
            rig_spec["body_shape"] = "oval_horizontal" if rig_spec.get("limb_layout") == "quadruped_4" else "oval_vertical"
        if "không cánh" not in low:
            rig_spec["wings"] = "bat"
        if rig_spec.get("horns_ears") in ("none", ""):
            rig_spec["horns_ears"] = "curved_horns"
        if rig_spec.get("tail") in ("none", "stub", ""):
            rig_spec["tail"] = "spade"
        rig_spec["surface_detail"] = "dragon_scales"
        rig_spec["head_mount"] = "neck"
        if rig_spec.get("eye_style") == "normal":
            rig_spec["eye_style"] = "fierce"
    elif species == "crab":
        rig_spec["head_mount"] = "integrated_shell"
        rig_spec["body_pattern"] = "shell"
        rig_spec["front_pincers"] = True
        if rig_spec.get("eye_style") == "normal":
            rig_spec["eye_style"] = "eyestalks"
        if rig_spec.get("horns_ears") == "crest":
            rig_spec["horns_ears"] = "none"
    elif species == "centipede":
        rig_spec["body_shape"] = "myriapod"
        rig_spec["limb_layout"] = "arthropod_14"
        rig_spec["head_mount"] = "integrated_shell"
        rig_spec["eye_style"] = "compound"
        rig_spec["front_pincers"] = True
    elif species in ("eagle", "owl", "duck", "penguin", "phoenix", "rooster"):
        rig_spec["body_shape"] = "avian"
        rig_spec["has_arms"] = False
        if species == "eagle":
            rig_spec["horns_ears"] = "none"
            rig_spec["muzzle"] = "hooked_beak"
            rig_spec.setdefault("head_color", "#ffffff")
            rig_spec.setdefault("tail_color", "#ffffff")
            rig_spec.setdefault("limb_color", "#facc15")

    svg_key = ""
    if archetype != "stickman" and species != "human":
        if (needs_custom_svg or species not in PRESET_RIG_SPECS) and key:
            try:
                custom_svgs = _synthesize_custom_svg_angles(raw_prompt, vector_description, key)
                if custom_svgs:
                    svg_key = _save_custom_angle_svgs(
                        {"_ai": raw_prompt, "c1": body_color, "c2": accent_color, "sp": species},
                        custom_svgs,
                    )
            except Exception as exc:
                print(f"[char_director] custom svg synthesis fallback: {exc}")
        if not svg_key:
            svg_key = _save_rig_svgs_for_char({
                "species": species,
                "body_color": body_color,
                "accent_color": accent_color,
                "rig_spec": rig_spec,
            })

    parts = {
        "thân": f"{rig_spec.get('body_shape', 'oval')} ({rig_spec.get('surface_detail', 'cel')})",
        "cánh": rig_spec.get("wings", "none"),
        "chân": f"{rig_spec.get('limb_layout', 'quadruped_4')} / {rig_spec.get('foot_style', 'claw')}",
        "đầu/mắt": f"{rig_spec.get('head_mount', 'neck')} · {rig_spec.get('eye_style', 'normal')}",
        "mặt/mõm": rig_spec.get("muzzle", "none"),
        "sừng/đuôi": f"{rig_spec.get('horns_ears', 'none')} · {rig_spec.get('tail', 'none')}",
    }

    return {
        "prompt": raw_prompt,
        "vector_description": vector_description,
        "parts": parts,
        "rig_spec": rig_spec,
        "archetype": archetype,
        "species": species,
        "svg_key": svg_key,
        "asset_id": "",
        "hoodie_color": body_color,
        "body_color": body_color,
        "accent_color": accent_color,
        "aura_fx": aura_fx,
        "body_state": body_state,
        "eye_style": rig_spec.get("eye_style", "oval"),
        "accessory": rig_spec.get("collar_accessory", "none"),
        "facing": existing_facing if existing_facing in ("front", "side_left", "side_right", "back_ots", "silhouette") else "front",
        "scale": 1.05,
    }
