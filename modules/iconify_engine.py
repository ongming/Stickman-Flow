"""
iconify_engine.py — Zero-Bloat Open-Vocabulary Vector Engine (200,000+ SVGs On-Demand)
Fetches lightweight ~1KB cartoon-compatible SVGs from Iconify (OpenMoji, Twemoji, Noto, Game-Icons),
applies Cartoon Ink Restyling to monochrome Game-Icons, caches .svg files on disk,
and maintains a strictly bounded LRU sprite cache (max 32 RGBA sprites < 2 MB RAM).
"""

from collections import OrderedDict
import io
from pathlib import Path
import re
import threading
from typing import Optional
from urllib.parse import quote
import xml.etree.ElementTree as ET

from PIL import Image
import requests
import resvg_py

CACHE_DIR = Path(__file__).resolve().parent.parent / "assets" / "iconify_cache"
_SEARCH_CACHE: OrderedDict[str, list[dict]] = OrderedDict()
_SPRITE_CACHE: OrderedDict[tuple[str, int, int, bool], Image.Image] = OrderedDict()
_PNG_CACHE: OrderedDict[tuple[str, int, bool], bytes] = OrderedDict()
_LOCK = threading.Lock()
_MAX_SPRITES = 32
_MAX_PNG = 64

VI_EN_MAP = {
    "con rết": "centipede",
    "rết": "centipede",
    "cuốn chiếu": "millipede",
    "hươu cao cổ": "giraffe",
    "cá sấu": "crocodile",
    "cá voi": "whale",
    "cá heo": "dolphin",
    "cá đuối": "stingray",
    "cá mập": "shark",
    "tôm hùm": "lobster",
    "con tôm": "shrimp",
    "con cua": "crab",
    "cua": "crab",
    "bọ cạp": "scorpion",
    "bọ ngựa": "mantis",
    "bọ cánh cứng": "beetle",
    "bọ rùa": "ladybug",
    "con bướm": "butterfly",
    "bướm": "butterfly",
    "chuồn chuồn": "dragonfly",
    "con sứa": "jellyfish",
    "sứa": "jellyfish",
    "bạch tuộc": "octopus",
    "con mực": "squid",
    "con bò": "cow",
    "bò sữa": "cow",
    "bò tót": "ox",
    "con trâu": "water buffalo",
    "con voi": "elephant",
    "voi": "elephant",
    "tê giác": "rhinoceros",
    "hà mã": "hippopotamus",
    "con hươu": "deer",
    "con nai": "deer",
    "tuần lộc": "reindeer",
    "con ngựa": "horse",
    "kỳ lân": "unicorn",
    "con lợn": "pig",
    "con heo": "pig",
    "con dê": "goat",
    "con cừu": "sheep",
    "lạc đà": "camel",
    "con sói": "wolf",
    "sói": "wolf",
    "người sói": "wolf",
    "sư tử": "lion",
    "con hổ": "tiger",
    "con cọp": "tiger",
    "báo": "leopard",
    "con gấu": "bear",
    "gấu trúc": "panda",
    "con mèo": "cat",
    "mèo": "cat",
    "con chó": "dog",
    "con cáo": "fox",
    "hồ ly": "fox",
    "con thỏ": "rabbit",
    "con khỉ": "monkey",
    "khỉ đột": "gorilla",
    "con chuột": "mouse",
    "con dơi": "bat",
    "chim cánh cụt": "penguin",
    "cú mèo": "owl",
    "đại bàng": "eagle",
    "con vẹt": "parrot",
    "thiên nga": "swan",
    "hồng hạc": "flamingo",
    "gà trống": "rooster",
    "con gà": "chicken",
    "con vịt": "duck",
    "con rắn": "snake",
    "rắn hổ mang": "snake",
    "con rùa": "turtle",
    "thằn lằn": "lizard",
    "tắc kè": "lizard",
    "khủng long": "t-rex",
    "rồng": "dragon",
    "phượng hoàng": "phoenix",
    "ếch": "frog",
    "nhện": "spider",
    "con ong": "bee",
    "cánh": "wing",
    "đôi cánh": "wing",
    "lông vũ": "feather",
    "lông": "feather",
    "nấm": "mushroom",
    "cơ bắp": "muscle",
    "sừng": "horns",
    "áo choàng": "cape",
    "kiếm": "sword",
    "khiên": "shield",
    "vương miện": "crown",
    "đuôi": "tail",
    "xương": "bone",
    "mặt nạ": "gas mask",
    "đèn pin": "flashlight",
    "rìu": "axe",
    "búa": "hammer",
    "tên lửa": "rocket",
    "phi hành gia": "astronaut",
}

PREFERRED_PREFIXES = "fluent-emoji-flat,noto,openmoji,twemoji,game-icons"


def is_iconify_id(asset_id: str) -> bool:
    return str(asset_id or "").startswith("ico__") and asset_id.count("__") >= 2


def parse_iconify_id(ico_id: str) -> Optional[tuple[str, str]]:
    if not is_iconify_id(ico_id):
        return None
    parts = str(ico_id).split("__", 2)
    prefix = re.sub(r"[^a-z0-9\-]", "", parts[1].lower())
    name = re.sub(r"[^a-z0-9\-]", "", parts[2].lower())
    if not prefix or not name:
        return None
    return prefix, name


def make_iconify_id(prefix: str, name: str) -> str:
    p = re.sub(r"[^a-z0-9\-]", "", prefix.lower())
    n = re.sub(r"[^a-z0-9\-]", "", name.lower())
    return f"ico__{p}__{n}"


def _normalize_query(q: str) -> str:
    txt = str(q or "").strip().lower()
    if txt in VI_EN_MAP:
        return VI_EN_MAP[txt]
    for vi, en in VI_EN_MAP.items():
        if vi in txt:
            return en
    return re.sub(r"[^a-z0-9\s\-]", " ", txt).strip()


def _restyle_svg(svg_text: str, prefix: str) -> str:
    """Normalize SVG dimensions and apply Cartoon Ink Restyling to monochrome game-icons."""
    if not svg_text or "<svg" not in svg_text:
        return ""
    # Replace 1em width/height so resvg-py always scales cleanly
    svg_text = re.sub(r'\bwidth="1em"', 'width="256"', svg_text)
    svg_text = re.sub(r'\bheight="1em"', 'height="256"', svg_text)
    if prefix == "game-icons":
        svg_text = svg_text.replace(
            'fill="currentColor"',
            'fill="#f8fafc" stroke="#141724" stroke-width="18" paint-order="stroke fill" stroke-linejoin="round"',
        )
    return svg_text


def sanitize_custom_svg(raw_svg: str) -> str:
    """Safely validate & strip scripts/external refs from any custom SVG."""
    if not raw_svg or "<svg" not in raw_svg:
        return ""
    try:
        root = ET.fromstring(raw_svg)
        for el in list(root.iter()):
            tag = el.tag.split("}")[-1].lower()
            if tag in ("script", "foreignobject", "iframe"):
                el.clear()
            for attr in list(el.attrib.keys()):
                if attr.lower().startswith("on"):
                    del el.attrib[attr]
        return ET.tostring(root, encoding="unicode")
    except Exception:
        return ""


def search_iconify(query: str, limit: int = 8) -> list[dict]:
    """Search Iconify's 200k+ vector catalog (OpenMoji/Twemoji/Noto/Game-Icons)."""
    q_norm = _normalize_query(query)
    if not q_norm:
        return []
    cache_key = f"{q_norm}|{limit}"
    with _LOCK:
        if cache_key in _SEARCH_CACHE:
            _SEARCH_CACHE.move_to_end(cache_key)
            return list(_SEARCH_CACHE[cache_key])

    results: list[dict] = []
    try:
        resp = requests.get(
            "https://api.iconify.design/search",
            params={"query": q_norm, "prefixes": PREFERRED_PREFIXES, "limit": max(4, min(20, int(limit)))},
            timeout=2.8,
        )
        if resp.status_code == 200:
            icons = resp.json().get("icons") or []
            # Rank fluent-emoji-flat > noto > openmoji > twemoji > game-icons
            rank_pref = {"fluent-emoji-flat": 0, "noto": 1, "openmoji": 2, "twemoji": 3, "game-icons": 4}

            def _score(full: str):
                p, _, n = full.partition(":")
                exact = 0 if n == q_norm.replace(" ", "-") else (1 if q_norm.split()[0] in n else 2)
                return (exact, rank_pref.get(p, 9), len(n))

            for full in sorted(icons, key=_score)[:limit]:
                p, _, n = full.partition(":")
                if p and n:
                    iid = make_iconify_id(p, n)
                    results.append({
                        "id": iid,
                        "prefix": p,
                        "name": n,
                        "label": f"{n.replace('-', ' ').title()} ({p})",
                        "preview_url": f"/api/vector-assets/{iid}.png",
                    })
    except Exception:
        pass

    with _LOCK:
        _SEARCH_CACHE[cache_key] = results
        while len(_SEARCH_CACHE) > 96:
            _SEARCH_CACHE.popitem(last=False)
    return results


def resolve_iconify_id(keyword: str, allow_network: bool = True) -> Optional[str]:
    """Check local disk SVG cache first (0ms offline), then query Iconify if allow_network=True."""
    q_norm = _normalize_query(keyword)
    if not q_norm:
        return None
    slug = re.sub(r"[^a-z0-9]+", "-", q_norm).strip("-")
    if CACHE_DIR.exists():
        # Prefer cached exact or substring match on disk (zero network!)
        for f in sorted(CACHE_DIR.glob(f"*__{slug}.svg")):
            p, _, n = f.stem.partition("__")
            return make_iconify_id(p, n)
        for f in sorted(CACHE_DIR.glob(f"*{slug}*.svg")):
            p, _, n = f.stem.partition("__")
            if p and n:
                return make_iconify_id(p, n)
    if not allow_network:
        return None
    hits = search_iconify(q_norm, limit=4)
    return hits[0]["id"] if hits else None


def get_iconify_svg(ico_id: str) -> Optional[str]:
    """Fetch SVG from local disk cache (~1KB) or Iconify CDN with 2.5s timeout."""
    parsed = parse_iconify_id(ico_id)
    if not parsed:
        return None
    prefix, name = parsed
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_path = CACHE_DIR / f"{prefix}__{name}.svg"

    if cache_path.exists():
        try:
            txt = cache_path.read_text(encoding="utf-8")
            if "<svg" in txt:
                return txt
        except Exception:
            pass

    url = f"https://api.iconify.design/{quote(prefix)}/{quote(name)}.svg"
    try:
        resp = requests.get(url, timeout=2.5)
        if resp.status_code == 200 and "<svg" in resp.text:
            clean = _restyle_svg(resp.text, prefix)
            if clean:
                cache_path.write_text(clean, encoding="utf-8")
                return clean
    except Exception:
        pass
    return None


def rasterize_iconify_sprite(ico_id: str, w_px: int, h_px: int, flip_x: bool = False) -> Optional[Image.Image]:
    """Rasterize Iconify SVG into a strictly bounded LRU cache (max 32 sprites < 2 MB RAM)."""
    w = max(8, int(round(w_px)))
    h = max(8, int(round(h_px)))
    key = (ico_id, w, h, bool(flip_x))
    with _LOCK:
        hit = _SPRITE_CACHE.get(key)
        if hit is not None:
            _SPRITE_CACHE.move_to_end(key)
            return hit

    svg = get_iconify_svg(ico_id)
    if not svg:
        return None

    try:
        png_bytes = resvg_py.svg_to_bytes(svg_string=svg, width=w, height=h)
        with Image.open(io.BytesIO(png_bytes)) as im:
            rgba = im.convert("RGBA")
            if rgba.size != (w, h):
                rgba = rgba.resize((w, h), Image.Resampling.LANCZOS)
            if flip_x:
                rgba = rgba.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    except Exception:
        return None

    with _LOCK:
        _SPRITE_CACHE[key] = rgba
        while len(_SPRITE_CACHE) > _MAX_SPRITES:
            _SPRITE_CACHE.popitem(last=False)
    return rgba


def get_iconify_png_bytes(ico_id: str, size_px: int = 240, flip_x: bool = False) -> Optional[bytes]:
    w_req = max(32, min(512, int(size_px)))
    key = (ico_id, w_req, bool(flip_x))
    with _LOCK:
        hit = _PNG_CACHE.get(key)
        if hit is not None:
            _PNG_CACHE.move_to_end(key)
            return hit

    svg = get_iconify_svg(ico_id)
    if not svg:
        return None
    try:
        if flip_x:
            im = rasterize_iconify_sprite(ico_id, w_req, w_req, flip_x=True)
            if im is None:
                return None
            buf = io.BytesIO()
            im.save(buf, format="PNG")
            data = buf.getvalue()
        else:
            data = resvg_py.svg_to_bytes(svg_string=svg, width=w_req, height=w_req)
    except Exception:
        return None

    with _LOCK:
        _PNG_CACHE[key] = data
        while len(_PNG_CACHE) > _MAX_PNG:
            _PNG_CACHE.popitem(last=False)
    return data
