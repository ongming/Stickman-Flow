"""
library_assets.py — resolver for the VENDORED SVG library (R6-E).

The vendored subset lives in ``assets/library/`` (73 files after
REBUILD-B, 2026-12-05: 28 from R6-E + 45 new; see
``assets/library/manifest.json`` + ``NOTICE.md`` + ``SOURCES.md``).
This module is the ONLY code path that reads those files: stream B
(the composer) resolves a library asset through here, never by
reading the directory itself and never through the runtime Iconify
fetch in ``iconify_engine.py``.

Style contract (COMPOSER_PLAN §6, LIBRARY_EVALUATION §5):

* A library fragment is vocabulary extension (small props / dressing),
  never the scene foundation and never the hero character (the hero is
  always the vector rig).
* Recolour maps original fills onto the shot palette by ROLE
  (``body`` / ``trim`` / ``accent``), keeping the INK outline
  (``#141724``) and ``paint-order="stroke fill"``. Assets whose fills
  carry meaning (the traffic light), that contain baked gradients,
  or whose scene/sky meaning role-recolour destroys (REBUILD-B: the
  two ``cloud`` pictograms, ``fluent-emoji-flat:volcano`` and
  ``fluent-emoji-flat:sunset`` — eye-checked on probe renders) are
  returned in their ORIGINAL colours with a recorded note
  ("không recolor được") — never silently re-mapped; palette
  unification for them comes from the single atmosphere pass.
* Every returned document is sanitized (no ``script`` /
  ``foreignObject`` / ``iframe`` / raster / text / font, no ``on*``
  attributes) and its ``id`` attributes are namespaced per canonical,
  so several fragments can share one SVG document without ``defs``
  collisions.
* Results are cached by ``(canonical, palette, target_size)`` with the
  same bounded-LRU shape as ``iconify_engine`` (max 64 entries).

Reuse, no duplication, no edits to the reused files: the game-icons
INK restyle comes from ``iconify_engine._restyle_svg``; the
document-level sanitize comes from ``iconify_engine.sanitize_custom_svg``;
fragment extraction / embedding helpers come from
``scene_architect._extract_svg_inner_and_viewbox`` /
``scene_architect.sanitize_svg_fragment``. All three are imported
lazily inside the functions that use them, mirroring the repo's
existing lazy-import style.

Public interface (for stream B):

    LIBRARY_DIR -> Path
    list_library_assets() -> list[str]
        Sorted canonical ids, e.g. "game-icons:office-chair".
    library_asset_info(canonical) -> dict | None
        Copy of the manifest entry (file, set, license, author,
        recolor_mode, viewBox, fills, evidence).
    recolorable(canonical) -> bool
    recolor_note(canonical) -> str
        "" when recolorable, else the "không recolor được" reason.
    resolve_library_fragment(canonical, palette=None, target_size=256) -> str
        Sanitized, namespaced, restyled/recoloured SVG DOCUMENT string
        (with viewBox + width/height = target_size), or "" when the
        canonical is unknown or the file cannot be read.
        ``palette`` is a dict {"body": "#…", "trim": "#…",
        "accent": "#…"} (or a (body, trim, accent) tuple); None means
        "original colours" (game-icons glyphs still get the repo's
        default INK restyle via _restyle_svg).
    library_fragment_inner(canonical, palette=None, target_size=256)
        -> tuple[float, float, str]
        (viewBox width, viewBox height, sanitized inner markup) for
        embedding into a scene SVG; (0.0, 0.0, "") when unresolvable.
    asset_viewbox(canonical) -> tuple[float, float] | None
    resolve_record(canonical) -> str
        "library:<file>" record source (COMPOSER_PLAN §3 step 1), or "".
    clear_library_cache() -> None
"""

import json
import re
import xml.etree.ElementTree as ET
from collections import OrderedDict
from pathlib import Path
from typing import Optional

INK = "#141724"

LIBRARY_DIR = Path(__file__).resolve().parent.parent / "assets" / "library"
_MANIFEST_NAME = "manifest.json"

_FRAGMENT_CACHE: OrderedDict = OrderedDict()
_MAX_CACHE = 64

_MANIFEST: Optional[dict] = None

_PLATE_RE = re.compile(r"^M0\s+0h(\d+(?:\.\d+)?)v(\d+(?:\.\d+)?)H0z$", re.IGNORECASE)
_DANGEROUS_TAGS = {"script", "foreignobject", "iframe", "image", "text",
                   "tspan", "audio", "video", "object", "embed", "link", "style"}
_HEX_RE = re.compile(r"^#[0-9a-fA-F]{3}([0-9a-fA-F]{3})?$")

# NOTE (not recolorable): the one vendored asset whose colours carry
# meaning. Kept in code as well as in manifest.json so the note survives
# a manifest rebuild.
_ORIGINAL_ONLY_NOTE = (
    "không recolor được: màu đèn tín hiệu mang nghĩa "
    "(đỏ/vàng/xanh), giữ nguyên màu gốc; thống nhất palette bằng "
    "atmosphere pass, không recolor."
)


def _slug(canonical: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]", "_", str(canonical).replace(":", "__").replace("-", "_"))


def _load_manifest() -> dict:
    """Manifest dict (vendored entries); falls back to a directory scan."""
    global _MANIFEST
    if _MANIFEST is not None:
        return _MANIFEST
    path = LIBRARY_DIR / _MANIFEST_NAME
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("vendored"), list):
            _MANIFEST = data
            return _MANIFEST
    except Exception:
        pass
    # Fallback: scan the directory tree (no license data — entries are
    # marked unknown rather than guessed).
    entries = []
    if LIBRARY_DIR.exists():
        for svg_path in sorted(LIBRARY_DIR.rglob("*.svg")):
            rel = svg_path.relative_to(LIBRARY_DIR)
            prefix = rel.parts[0] if len(rel.parts) > 1 else ""
            name = svg_path.stem
            entries.append({
                "canonical": f"{prefix}:{name}" if prefix else name,
                "file": f"assets/library/{rel.as_posix()}",
                "set": prefix, "license": "unknown", "author": "",
                "recolor_mode": "roles",
            })
    _MANIFEST = {"vendored": entries}
    return _MANIFEST


def _index() -> dict:
    return {e.get("canonical"): e for e in _load_manifest().get("vendored", [])
            if isinstance(e, dict) and e.get("canonical")}


def list_library_assets() -> list:
    """Sorted canonical ids of the vendored subset."""
    return sorted(_index())


def library_asset_info(canonical: str) -> Optional[dict]:
    """Copy of the manifest entry for one canonical, or None."""
    entry = _index().get(str(canonical or "").strip())
    return dict(entry) if entry else None


def recolorable(canonical: str) -> bool:
    """True when resolve-time role recolour may change this asset."""
    entry = _index().get(str(canonical or "").strip())
    if entry is None:
        return False
    return entry.get("recolor_mode") == "roles"


def recolor_note(canonical: str) -> str:
    """Why an asset keeps its original colours ("" when recolorable)."""
    canon = str(canonical or "").strip()
    entry = _index().get(canon)
    if entry is None:
        return "không recolor được: asset không có trong thư viện vendor."
    if entry.get("recolor_mode") == "roles":
        return ""
    if canon == "noto:vertical-traffic-light":
        return _ORIGINAL_ONLY_NOTE
    return ("không recolor được: giữ nguyên màu gốc "
            f"(recolor_mode={entry.get('recolor_mode')}).")


def resolve_record(canonical: str) -> str:
    """Record source for the composer: "library:<file>", or ""."""
    entry = _index().get(str(canonical or "").strip())
    if not entry:
        return ""
    return f"library:{entry.get('file', '')}"


def asset_viewbox(canonical: str) -> Optional[tuple]:
    """(width, height) of the asset viewBox, or None when unknown."""
    entry = _index().get(str(canonical or "").strip())
    if not entry:
        return None
    vb = str(entry.get("viewBox") or "").split()
    if len(vb) == 4:
        try:
            return (float(vb[2]), float(vb[3]))
        except ValueError:
            return None
    # Manifest without a viewBox: read the file header.
    text = _read_vendored_file(entry)
    if not text:
        return None
    m = re.search(r'viewBox=["\']\s*[\d.\-]+\s+[\d.\-]+\s+([\d.]+)\s+([\d.]+)\s*["\']', text)
    if m:
        return (float(m.group(1)), float(m.group(2)))
    return None


def _read_vendored_file(entry: dict) -> str:
    rel = str(entry.get("file") or "")
    if not rel:
        return ""
    path = Path(__file__).resolve().parent.parent / rel
    try:
        text = path.read_text(encoding="utf-8")
    except Exception:
        return ""
    return text if "<svg" in text else ""


def _coerce_palette(palette) -> Optional[dict]:
    """Normalise a palette argument to {body, trim, accent} hex, or None."""
    if palette is None:
        return None
    roles = ("body", "trim", "accent")
    out = {}
    if isinstance(palette, dict):
        for role in roles:
            val = palette.get(role)
            if isinstance(val, str) and _HEX_RE.match(val.strip()):
                out[role] = val.strip()
    elif isinstance(palette, (list, tuple)) and len(palette) == 3:
        for role, val in zip(roles, palette):
            if isinstance(val, str) and _HEX_RE.match(val.strip()):
                out[role] = val.strip()
    return out or None


def _local(tag: str) -> str:
    return tag.split("}")[-1].lower()


def _sanitize_tree(root: ET.Element, canonical: str) -> None:
    """In-place sanitize + id-namespacing (idempotent for vendored files).

    Vendored files were sanitized at vendoring time; this pass is
    defence in depth for anything read from disk. Ids already carrying
    this asset's namespace prefix are left untouched, so the pass can
    run twice without double-prefixing.
    """
    prefix = f"lib-{_slug(canonical)}-"
    idmap = {}
    for el in root.iter():
        old = el.attrib.get("id")
        if old and not old.startswith(prefix):
            idmap[old] = prefix + re.sub(r"[^A-Za-z0-9_.-]", "_", old)

    def _clean(el: ET.Element) -> None:
        for child in list(el):
            tag = _local(child.tag)
            if tag in _DANGEROUS_TAGS:
                el.remove(child)
                continue
            if tag == "path":
                d = re.sub(r"\s+", " ", (child.attrib.get("d") or "").strip())
                if _PLATE_RE.match(d):
                    el.remove(child)
                    continue
            for attr in list(child.attrib.keys()):
                low = attr.lower()
                val = str(child.attrib[attr])
                if low.startswith("on") or "javascript:" in val.lower():
                    del child.attrib[attr]
                elif low in ("href", "xlink:href"):
                    del child.attrib[attr]
                elif "font" in low:
                    del child.attrib[attr]
                elif low == "id" and val in idmap:
                    child.attrib[attr] = idmap[val]
                elif "url(#" in val:
                    child.attrib[attr] = re.sub(
                        r"url\(#([^)]+)\)",
                        lambda m: f"url(#{idmap.get(m.group(1), m.group(1))})", val)
            if "style" in child.attrib:
                del child.attrib["style"]
            _clean(child)

    _clean(root)


def _role_map(root: ET.Element) -> dict:
    """Map original fill -> role colour for flat-fill assets.

    Fills are ranked by occurrence count (first-seen breaks ties):
    most frequent -> body, least frequent -> accent (the small standout),
    the rest -> trim. "none", "currentColor" and gradient fills are
    excluded from ranking; "currentColor" is handled by the caller as
    the single body fill of a monochrome glyph.
    """
    counts = OrderedDict()
    for el in root.iter():
        fill = el.attrib.get("fill")
        if not fill or fill == "none" or fill.startswith("url("):
            continue
        if fill not in counts:
            counts[fill] = 0
        counts[fill] += 1
    fills = list(counts)
    if not fills:
        return {}
    if len(fills) == 1:
        return {fills[0]: "body"}
    ranked = sorted(fills, key=lambda f: (-counts[f], fills.index(f)))
    mapping = {ranked[0]: "body", ranked[-1]: "accent"}
    for fill in ranked[1:-1]:
        mapping[fill] = "trim"
    return mapping


def _has_gradient_fill(root: ET.Element) -> bool:
    return any(
        (el.attrib.get("fill") or "").startswith("url(")
        for el in root.iter()
    )


def _apply_recolor(root: ET.Element, palette: dict, prefix: str) -> None:
    """Recolour a flat-fill fragment in place; INK strokes are untouched."""
    if prefix == "game-icons":
        # Monochrome glyph: the single fill becomes the palette body
        # colour. _restyle_svg (applied before this call) already
        # rewrote "currentColor" to its default "#f8fafc", so both
        # spellings name the same glyph fill; the INK stroke +
        # paint-order it added are kept verbatim.
        for el in root.iter():
            if el.attrib.get("fill") in ("currentColor", "#f8fafc"):
                el.attrib["fill"] = palette["body"]
        return
    if _has_gradient_fill(root):
        return
    mapping = _role_map(root)
    for el in root.iter():
        fill = el.attrib.get("fill")
        role = mapping.get(fill)
        if role and role in palette:
            el.attrib["fill"] = palette[role]
        # Strokes: a pure-black stroke is the emoji outline — bring it
        # onto the repo INK; every other stroke is left as drawn.
        stroke = el.attrib.get("stroke")
        if stroke and stroke.lower() in ("#000", "#000000", "black"):
            el.attrib["stroke"] = INK


def _restyle(svg_text: str, prefix: str) -> str:
    """Repo restyle, reused verbatim (iconify_engine._restyle_svg)."""
    try:
        from modules.iconify_engine import _restyle_svg
    except Exception:
        from iconify_engine import _restyle_svg  # type: ignore
    return _restyle_svg(svg_text, prefix)


def _sanitize_document(svg_text: str) -> str:
    """Repo document sanitize, reused verbatim (sanitize_custom_svg)."""
    try:
        from modules.iconify_engine import sanitize_custom_svg
    except Exception:
        from iconify_engine import sanitize_custom_svg  # type: ignore
    return sanitize_custom_svg(svg_text)


def resolve_library_fragment(canonical: str, palette=None, target_size: int = 256) -> str:
    """Sanitized, restyled/recoloured SVG document for one canonical.

    Returns "" for an unknown canonical or an unreadable file. A
    palette is only honoured for ``recolor_mode == "roles"`` assets;
    for "original" assets the palette is ignored and the original
    colours are returned (see :func:`recolor_note`).
    """
    canon = str(canonical or "").strip()
    entry = _index().get(canon)
    if entry is None:
        return ""
    size = max(16, min(2048, int(target_size or 256)))
    pal = _coerce_palette(palette)
    pal_id = tuple(sorted(pal.items())) if pal else None
    key = (canon, pal_id, size)
    hit = _FRAGMENT_CACHE.get(key)
    if hit is not None:
        _FRAGMENT_CACHE.move_to_end(key)
        return hit

    raw = _read_vendored_file(entry)
    if not raw:
        return ""
    prefix = str(entry.get("set") or "")
    # 1. Repo restyle (1em -> 256; game-icons INK stroke + paint-order).
    # 2. Repo document sanitize (scripts / on* stripped).
    # 3. Local sanitize + id-namespacing (raster/text/font/plate guard).
    text = _restyle(raw, prefix)
    text = _sanitize_document(text) or text
    try:
        root = ET.fromstring(text)
    except Exception:
        return ""
    _sanitize_tree(root, canon)
    if pal and entry.get("recolor_mode") == "roles":
        _apply_recolor(root, pal, prefix)
    # Size: keep the viewBox, set width/height to the target size.
    root.attrib["width"] = str(size)
    root.attrib["height"] = str(size)
    ET.register_namespace("", "http://www.w3.org/2000/svg")
    out = ET.tostring(root, encoding="unicode")
    _FRAGMENT_CACHE[key] = out
    while len(_FRAGMENT_CACHE) > _MAX_CACHE:
        _FRAGMENT_CACHE.popitem(last=False)
    return out


def library_fragment_inner(canonical: str, palette=None, target_size: int = 256):
    """(viewBox width, viewBox height, sanitized inner markup).

    For embedding into a scene SVG. The inner markup goes through the
    repo fragment sanitizer (``scene_architect.sanitize_svg_fragment``)
    after extraction, so it is safe to splice into a larger document.
    Returns ``(0.0, 0.0, "")`` when the canonical cannot be resolved.
    """
    doc = resolve_library_fragment(canonical, palette=palette, target_size=target_size)
    if not doc:
        return (0.0, 0.0, "")
    try:
        from modules.scene_architect import (
            _extract_svg_inner_and_viewbox, sanitize_svg_fragment,
        )
    except Exception:
        from scene_architect import (  # type: ignore
            _extract_svg_inner_and_viewbox, sanitize_svg_fragment,
        )
    vw, vh, inner = _extract_svg_inner_and_viewbox(doc)
    if not inner:
        return (0.0, 0.0, "")
    return (vw, vh, sanitize_svg_fragment(inner))


def clear_library_cache() -> None:
    """Drop all cached resolved fragments (tests / palette changes)."""
    _FRAGMENT_CACHE.clear()
