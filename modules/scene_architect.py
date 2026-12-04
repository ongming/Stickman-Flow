"""
scene_architect.py — v8 Local Scene Graph & AI SVG Architect
Gives the AI "thinking time" to design bespoke 4-layer 1080x1920 vector compositions
(Sky/Room -> Custom SVG Architecture -> Embedded Open-Vocabulary Iconify SVGs -> Ground & Motion)
and compiles them locally via resvg-py (0 GB local weights, 0 MB RTX VRAM, ~5ms rasterization).
"""

import hashlib
import json
import re
from typing import Optional
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape as xml_esc

INK = "#141724"

SKY_PRESETS = {
    "day_sunny":     ("#1d6fe8", "#6ac2fc", "#dff1ff", False),
    "golden_sunset": ("#3b1d5e", "#d95b52", "#ffbe6b", False),
    "starry_night":  ("#060919", "#101b3d", "#1c2e59", True),
    "warm_nursery":  ("#fef3c7", "#fde68a", "#fcd34d", False),
    "bio_organic":   ("#450a0a", "#7f1d1d", "#991b1b", True),
    "deep_ocean":    ("#0284c7", "#0369a1", "#0c4a6e", True),
    "storm_sky":     ("#1e293b", "#475569", "#7d8da1", True),
    "gothic_midnight": ("#050714", "#121026", "#231934", True),
}

GROUND_COLORS = {
    "none": None,
    "floor": ("#9e6d4b", "#6b442b"),
    "grass": ("#4ab85b", "#166534"),
    "road": ("#334155", "#1e2433"),
    "water": ("#0ea5e9", "#0369a1"),
    "clouds": ("#ffffff", "#e2e8f0"),
    "mattress": ("#fbcfe8", "#f472b6"),
    "stomach_acid": ("#84cc16", "#4d7c0f"),
}


def sanitize_svg_fragment(raw_markup: str) -> str:
    """Safely parse and sanitize AI-generated SVG markup fragment (<g>/<rect>/<path>/...)."""
    txt = str(raw_markup or "").strip()
    if not txt:
        return ""
    wrapped = f'<svg xmlns="http://www.w3.org/2000/svg">{txt}</svg>'
    try:
        root = ET.fromstring(wrapped)
    except Exception:
        # Fallback: drop broken tail attributes and strip script tags
        txt = re.sub(r"<(script|foreignObject|iframe)\b.*?</\1>", "", txt, flags=re.IGNORECASE | re.DOTALL)
        txt = re.sub(r"\son\w+\s*=\s*(['\"]).*?\1", "", txt, flags=re.IGNORECASE)
        return txt if "<" in txt and ">" in txt else ""

    allowed = {"g", "rect", "circle", "ellipse", "line", "polygon", "polyline", "path", "text"}
    for parent in list(root.iter()):
        for child in list(parent):
            tag = child.tag.split("}")[-1].lower()
            if tag not in allowed:
                parent.remove(child)
                continue
            for attr in list(child.attrib.keys()):
                if attr.lower().startswith("on") or "javascript:" in child.attrib[attr].lower():
                    del child.attrib[attr]
    inner_parts = [ET.tostring(ch, encoding="unicode") for ch in root]
    # Strip default ns0 prefixes if ElementTree added them
    joined = "".join(inner_parts).replace("ns0:", "").replace(":ns0", "")
    return joined


def _extract_svg_inner_and_viewbox(svg_text: str) -> tuple[float, float, str]:
    """Extract (vw, vh, inner_xml) from an Iconify SVG for clean embedding."""
    if not svg_text or "<svg" not in svg_text:
        return 256.0, 256.0, ""
    vw, vh = 256.0, 256.0
    m_vb = re.search(r'viewBox=["\']\s*[\d.\-]+\s+[\d.\-]+\s+([\d.]+)\s+([\d.]+)\s*["\']', svg_text)
    if m_vb:
        vw = max(1.0, float(m_vb.group(1)))
        vh = max(1.0, float(m_vb.group(2)))
    m_inner = re.search(r"<svg[^>]*>(.*)</svg>", svg_text, flags=re.DOTALL | re.IGNORECASE)
    inner = m_inner.group(1) if m_inner else ""
    inner = re.sub(r"<(script|title|desc)\b.*?</\1>", "", inner, flags=re.IGNORECASE | re.DOTALL)
    return vw, vh, inner


def embed_iconify_into_svg(query_or_id: str, x_norm: float, y_norm: float, size_px: float = 220.0, rot_deg: float = 0.0, flip_x: bool = False) -> str:
    """Resolve an icon from Open-Vocabulary Iconify and emit an SVG <g> transform block."""
    from modules.iconify_engine import get_iconify_svg, is_iconify_id, resolve_iconify_id

    ico_id = query_or_id if is_iconify_id(query_or_id) else resolve_iconify_id(query_or_id)
    if not ico_id:
        return ""
    svg_txt = get_iconify_svg(ico_id)
    if not svg_txt:
        return ""
    vw, vh, inner = _extract_svg_inner_and_viewbox(svg_txt)
    if not inner:
        return ""

    cx = max(0.0, min(1.0, float(x_norm))) * 1080.0
    cy = max(0.0, min(1.0, float(y_norm))) * 1920.0
    target = max(32.0, min(1100.0, float(size_px)))
    sc = target / max(vw, vh)
    sx = -sc if flip_x else sc
    tx = -vw / 2.0
    ty = -vh / 2.0
    return (
        f'<g transform="translate({cx:.1f},{cy:.1f}) rotate({float(rot_deg):.1f}) scale({sx:.4f},{sc:.4f}) translate({tx:.1f},{ty:.1f})">'
        f"{inner}</g>"
    )


def compile_scene_graph_to_svg(scene_graph: dict, mood: str = "day_sunny") -> str:
    """Compile a 4-layer Scene Graph JSON into a valid 1080x1920 SVG document."""
    sg = scene_graph if isinstance(scene_graph, dict) else {}
    raw_sky = sg.get("sky_colors")
    if isinstance(raw_sky, (list, tuple)) and len(raw_sky) >= 2:
        c_top = str(raw_sky[0])
        c_mid = str(raw_sky[1])
        c_bot = str(raw_sky[2] if len(raw_sky) > 2 else raw_sky[1])
    else:
        c_top, c_mid, c_bot, _ = SKY_PRESETS.get(str(sg.get("sky_preset") or mood), SKY_PRESETS["day_sunny"])

    g_type = str(sg.get("ground_type") or "grass").lower()
    ground_y = int(sg.get("ground_y") or 1460)
    arch_svg = sanitize_svg_fragment(sg.get("bg_svg") or sg.get("architecture_svg") or "")

    defs = (
        f'<linearGradient id="sgSky" x1="0" y1="0" x2="0" y2="1">'
        f'<stop offset="0%" stop-color="{c_top}"/>'
        f'<stop offset="55%" stop-color="{c_mid}"/>'
        f'<stop offset="100%" stop-color="{c_bot}"/>'
        f"</linearGradient>"
    )

    parts = ['<rect x="0" y="0" width="1080" height="1920" fill="url(#sgSky)"/>']

    # Optional clouds / ambient horizon details
    if g_type == "clouds":
        parts.append('<ellipse cx="220" cy="1420" rx="420" ry="150" fill="#ffffff" fill-opacity="0.82" stroke="#cbd5e1" stroke-width="4"/>')
        parts.append('<ellipse cx="820" cy="1540" rx="460" ry="165" fill="#f1f5f9" fill-opacity="0.90" stroke="#cbd5e1" stroke-width="4"/>')

    # Layer 2: Ground / Floor / Acid / Mattress
    g_cols = GROUND_COLORS.get(g_type)
    if g_cols:
        defs += f'<linearGradient id="sgGnd" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="{g_cols[0]}"/><stop offset="100%" stop-color="{g_cols[1]}"/></linearGradient>'
        parts.append(f'<rect x="0" y="{ground_y}" width="1080" height="{1920 - ground_y}" fill="url(#sgGnd)" stroke="{INK}" stroke-width="5"/>')

    # Layer 3: AI Custom SVG Architecture
    if arch_svg:
        parts.append(arch_svg)

    # Stream B (until-clean): the per-shot scene diagram travels
    # inside the scene graph (attached by think_and_architect_episode
    # from the scene's scene_objects) so a custom graph cannot
    # silently drop it. Diagram objects draw here, after the
    # architecture and before the static props, in layer order
    # (sky/background first, foreground last). Only hand-drawn
    # registry objects draw: anything else is recorded in
    # data-scene-object-notes and drawn as nothing — an Iconify
    # fallback on this path could smuggle in an ungated globe/planet
    # icon, and the diagram contract only covers drawable objects.
    _diagram_notes: list[str] = []
    _diagram = sg.get("scene_objects") if isinstance(sg.get("scene_objects"), list) else []
    if _diagram:
        from modules.focal_registry import HAND_DRAWN_QUERIES, canonical_query as _cq_sg, resolve_focal_fragment
        from modules.world_composer import normalize_scene_objects as _norm_sg
        _sg_scene = {"world_theme": str(sg.get("world_theme") or ""),
                     "bg_description": str(sg.get("bg_description") or "")}
        _objs_sg, _reasons_sg = _norm_sg(_diagram, _sg_scene)
        _diagram_notes.extend(_reasons_sg)
        from modules.context_gate import object_allowed as _allowed_sg
        for _obj in sorted(_objs_sg, key=lambda o: {"sky": 0, "background": 1, "midground": 2, "foreground": 3}[o["layer"]]):
            _canon = _obj["canonical"]
            if _canon not in HAND_DRAWN_QUERIES:
                _diagram_notes.append(f"scene_object_unmapped:{_obj['query']}")
                continue
            _ok, _why = _allowed_sg(_sg_scene, _obj["query"], _sg_scene["world_theme"])
            if not _ok:
                _diagram_notes.append(f"scene_object_gated:{_obj['query']}:{_why}")
                continue
            _g, _src = resolve_focal_fragment(
                _obj["query"], _obj["x"], _obj["y"],
                painter_params=_obj["painter_params"] or None,
                width_px=_obj["width_px"], height_px=_obj["height_px"])
            if _g:
                parts.append(_g)
            else:
                _diagram_notes.append(f"scene_object_undrawn:{_obj['query']}")
    if _diagram_notes:
        parts.append(f'<g data-scene-object-notes="{xml_esc(" | ".join(_diagram_notes))}"></g>')

    # Layer 4: Static Props embedded crisp from Open-Vocabulary Iconify
    for sp in sg.get("static_props") or []:
        if not isinstance(sp, dict):
            continue
        q = str(sp.get("query") or sp.get("asset") or "").strip()
        if not q:
            continue
        px = float(sp.get("x") or 0.5)
        py = float(sp.get("y") or 0.5)
        sz = float(sp.get("scale") or 1.0) * 180.0
        rot = float(sp.get("rot") or 0.0)
        flp = bool(sp.get("flip_x", False))
        # Stream B (until-clean): hand-drawn registry first — the
        # same painters the recipe path uses — Iconify only when the
        # registry has no fragment for the query. A static prop may
        # carry painter_params / w / h like a diagram object.
        from modules.focal_registry import HAND_DRAWN_QUERIES as _hdq, canonical_query as _cq_sp
        _canon_sp = _cq_sp(q)
        if _canon_sp and _canon_sp in _hdq:
            _pp = sp.get("painter_params") if isinstance(sp.get("painter_params"), dict) else None
            _wp = float(sp["w"]) * 1080.0 if sp.get("w") is not None else None
            _hp = float(sp["h"]) * 1920.0 if sp.get("h") is not None else None
            g_xml, _src_sp = resolve_focal_fragment(
                q, px, py, size_px=sz, rot_deg=rot, flip_x=flp,
                painter_params=_pp, width_px=_wp, height_px=_hp)
        else:
            g_xml = embed_iconify_into_svg(q, px, py, size_px=sz, rot_deg=rot, flip_x=flp)
        if g_xml:
            parts.append(g_xml)

    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1080 1920" width="1080" height="1920">'
        f"<defs>{defs}</defs>"
        + "\n".join(parts)
        + "</svg>"
    )


def scene_graph_signature(scene_graph: dict) -> str:
    raw = json.dumps(scene_graph, sort_keys=True, ensure_ascii=False)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:12]


def build_offline_custom_scene_graph(narration: str, topic: str = "") -> Optional[dict]:
    """
    Deterministic custom Scene Graph blueprints for famous out-of-distribution scenes
    when offline or when LLM skips architecture_svg.
    """
    from modules.foreground_rig import has_kw

    n_low = str(narration or "").lower()

    # 1. Giant twig nest atop the highest radio tower
    if has_kw(n_low, ("radio tower", "twig nest", "nest atop", "tháp radio", "tổ chim")):
        return {
            "mode": "custom_scene_graph",
            "sky_preset": "golden_sunset",
            "ground_type": "clouds",
            "ground_y": 1520,
            "architecture_svg": (
                '<g>'
                # Red & white lattice radio tower from y=1920 up to y=780
                '<polygon points="340,1920 475,790 605,790 740,1920" fill="none" stroke="#dc2626" stroke-width="18"/>'
                '<line x1="400" y1="1500" x2="680" y2="1500" stroke="#f8fafc" stroke-width="16"/>'
                '<line x1="425" y1="1260" x2="655" y2="1260" stroke="#dc2626" stroke-width="16"/>'
                '<line x1="450" y1="1020" x2="630" y2="1020" stroke="#f8fafc" stroke-width="14"/>'
                '<line x1="400" y1="1500" x2="655" y2="1260" stroke="#dc2626" stroke-width="10"/>'
                '<line x1="680" y1="1500" x2="425" y2="1260" stroke="#dc2626" stroke-width="10"/>'
                '<line x1="425" y1="1260" x2="630" y2="1020" stroke="#f8fafc" stroke-width="10"/>'
                '<line x1="655" y1="1260" x2="450" y2="1020" stroke="#f8fafc" stroke-width="10"/>'
                # Radio signal rings at top
                '<circle cx="540" cy="700" r="95" fill="none" stroke="#fde047" stroke-opacity="0.45" stroke-width="6" stroke-dasharray="18 14"/>'
                '<circle cx="540" cy="700" r="155" fill="none" stroke="#fde047" stroke-opacity="0.28" stroke-width="5" stroke-dasharray="14 16"/>'
                # Platform & giant hand-woven twig nest
                '<rect x="380" y="775" width="320" height="32" rx="8" fill="#475569" stroke="#141724" stroke-width="6"/>'
                '<ellipse cx="540" cy="755" rx="220" ry="62" fill="#78350f" stroke="#141724" stroke-width="6"/>'
                '<path d="M340,745 Q540,815 740,745" fill="none" stroke="#92400e" stroke-width="20" stroke-linecap="round"/>'
                '<path d="M370,775 Q540,835 710,775" fill="none" stroke="#451a03" stroke-width="14" stroke-linecap="round"/>'
                '</g>'
            ),
            "static_props": [
                {"query": "nest", "x": 0.5, "y": 0.39, "scale": 1.65},
            ],
            "recommended_stickman": {"x": 0.5, "y": 0.34, "scale": 0.72},
        }

    # 2. Shrunk inside a giant baby's crib
    if has_kw(n_low, ("baby's crib", "crib", "cũi em bé", "cũi")):
        bars = "".join(
            f'<rect x="{95 + k * 145}" y="120" width="46" height="1400" rx="16" fill="#d97706" stroke="#141724" stroke-width="6"/>'
            for k in range(7)
        )
        return {
            "mode": "custom_scene_graph",
            "sky_preset": "warm_nursery",
            "ground_type": "mattress",
            "ground_y": 1460,
            "architecture_svg": (
                f'<g>{bars}'
                '<rect x="0" y="90" width="1080" height="72" rx="14" fill="#b45309" stroke="#141724" stroke-width="6"/>'
                '<rect x="0" y="1430" width="1080" height="90" rx="18" fill="#92400e" stroke="#141724" stroke-width="6"/>'
                '</g>'
            ),
            "static_props": [
                {"query": "teddy bear", "x": 0.19, "y": 0.67, "scale": 2.9},
                {"query": "baby bottle", "x": 0.82, "y": 0.68, "scale": 2.6},
            ],
            "recommended_stickman": {"x": 0.50, "y": 0.69, "scale": 0.44},
        }

    # 3. Swallowed inside a whale's stomach
    if has_kw(n_low, ("whale", "belly", "stomach acid", "bụng cá voi", "dạ dày")):
        ribs = "".join(
            f'<path d="M{60 if k%2==0 else 1020},{220+k*165} Q{320 if k%2==0 else 760},{280+k*165} {240 if k%2==0 else 840},{420+k*165}" fill="none" stroke="#fca5a5" stroke-width="26" stroke-linecap="round"/>'
            for k in range(6)
        )
        return {
            "mode": "custom_scene_graph",
            "sky_preset": "bio_organic",
            "ground_type": "stomach_acid",
            "ground_y": 1480,
            "architecture_svg": (
                f'<g><ellipse cx="540" cy="840" rx="470" ry="680" fill="#7f1d1d" fill-opacity="0.55" stroke="#ef4444" stroke-width="14"/>{ribs}</g>'
            ),
            "static_props": [
                {"query": "fish", "x": 0.22, "y": 0.74, "scale": 1.1},
            ],
            "recommended_stickman": {"x": 0.50, "y": 0.66, "scale": 0.88},
        }

    return None


def _attach_scene_diagram(sc: dict, sg: dict) -> None:
    """Carry the scene's diagram into its scene graph.

    The graph compiler only sees the graph dict, so the diagram
    must travel inside it or the custom-graph path drops it. The
    diagram is normalised (same helper the render reconcile uses)
    and attached only when it has at least one drawable object;
    normalisation reasons are kept on the scene for QA visibility.
    """
    try:
        from modules.world_composer import normalize_scene_objects
        objs, reasons = normalize_scene_objects(sc.get("scene_objects"), sc)
    except Exception:
        return
    if reasons:
        sc.setdefault("scene_object_reasons", []).extend(
            r for r in reasons if r not in sc.get("scene_object_reasons", []))
    if objs:
        sg["scene_objects"] = objs


def _attach_focal_repetition_context(scenes: list[dict]) -> None:
    """Attach R4-D per-shot focal-repetition context to every scene.

    This is the ONE episode-level function that sees all scenes with
    their stored world_recipes before render (generate_storyboard /
    the QA driver / the server architect endpoint all call it after
    the recipes are set), so it is where the cross-shot repetition
    plan is computed and carried: each scene gets a
    ``_focal_repetition`` list of {query, slot, scale, occurrence,
    demoted_scale} entries, which the render reconcile reads when no
    explicit ``episode_scenes`` parameter reaches it. Scenes with no
    demote candidate carry no key (a stale key is removed on
    re-run). Never raises: a failure here must not block the
    architect leg — reconcile without context behaves as before.
    The custom scene-graph compile path is untouched: diagram /
    static props are per-shot explicit placements, not template
    repetition, so they are never demoted.
    """
    if not isinstance(scenes, list):
        return
    try:
        from modules.world_composer import (
            _FOCAL_REPETITION_KEY as _KEY,
            focal_repetition_entries,
        )
    except Exception:
        return
    for sc in scenes:
        if not isinstance(sc, dict):
            continue
        try:
            entries = focal_repetition_entries(sc, scenes)
        except Exception:
            continue
        if entries:
            sc[_KEY] = entries
        else:
            sc.pop(_KEY, None)


def think_and_architect_episode(
    topic: str,
    scenes: list[dict],
    api_key: Optional[str] = None,
    only_scene_id: Optional[str] = None,
    use_ai: bool = True,
) -> list[dict]:
    """
    Give AI thinking time to architect bespoke Scene Graphs for custom/unusual scenes
    while respecting preset_world + giant/tiny scale coherence.
    """
    from modules.script_gen import WORLD_THEMES, _call_llm, _extract_json
    from modules.vector_assets import _make_item

    # R4-D first, before any early return / AI leg: attach the
    # cross-shot focal-repetition context for the whole episode.
    _attach_focal_repetition_context(scenes)

    targets = [sc for sc in scenes if (not only_scene_id or sc.get("id") == only_scene_id)]
    if not targets:
        return scenes

    # First apply zero-latency offline custom blueprints (never overwrite anatomical/living_room worlds)
    from modules.vector_assets import ANATOMICAL_THEMES
    for sc in targets:
        cur_th = str(sc.get("world_theme") or "").lower()
        if cur_th in ANATOMICAL_THEMES or cur_th == "living_room":
            sc.pop("scene_graph", None)
            continue
        narr = str(sc.get("narration") or "")
        bp = build_offline_custom_scene_graph(narr, topic)
        if bp:
            sc["scene_graph"] = bp
            _attach_scene_diagram(sc, bp)
            rec = bp.get("recommended_stickman") or {}
            if rec.get("x") is not None:
                sc["stickman_x"] = float(rec["x"])
            if rec.get("y") is not None:
                sc["stickman_y"] = float(rec["y"])
            if rec.get("scale") is not None:
                sc["stickman_scale"] = float(rec["scale"])

    if not use_ai:
        return scenes

    shots_txt = "\n".join(
        f"[{sc.get('scene_number', i+1)} | id={sc.get('id')}] theme={sc.get('world_theme')} | {sc.get('narration', '')}"
        for i, sc in enumerate(targets)
    )
    sys_p = (
        "You are an expert 2D Cartoon Scene Architect. Output ONLY valid JSON. "
        "Decide for EACH shot whether an existing preset world fits accurately OR if it needs a custom_scene_graph "
        "(e.g. radio tower nest, giant baby crib, inside a whale belly, giant city under skyscraper feet, flying with wings). "
        "Keep vector geometry bold with ink stroke '#141724' on canvas 1080x1920, floor around y=1460 unless elevated."
    )
    usr_p = (
        f"EPISODE TOPIC: \"{topic}\"\n"
        f"SHOTS:\n{shots_txt}\n\n"
        f"Existing presets: {', '.join(WORLD_THEMES)}\n\n"
        "Return JSON:\n"
        "{\n"
        "  \"designs\": [\n"
        "    {\n"
        "      \"id\": \"scene_id\",\n"
        "      \"mode\": \"preset_world\" | \"custom_scene_graph\",\n"
        "      \"scale_mode\": \"normal\" | \"giant\" | \"tiny\",\n"
        "      \"stickman_scale\": 1.0,\n"
        "      \"stickman_x\": 0.5,\n"
        "      \"stickman_y\": 0.67,\n"
        "      \"scene_graph\": {\n"
        "        \"sky_preset\": \"day_sunny|golden_sunset|starry_night|warm_nursery|bio_organic|deep_ocean|storm_sky|gothic_midnight\",\n"
        "        \"ground_type\": \"none|floor|grass|road|water|clouds|mattress|stomach_acid\",\n"
        "        \"ground_y\": 1460,\n"
        "        \"architecture_svg\": \"<g>...valid crisp SVG background shapes behind actor inside 1080x1920...</g>\",\n"
        "        \"fg_svg\": \"<g>...optional foreground occlusion SVG shapes in front of actor...</g>\",\n"
        "        \"static_props\": [{\"query\": \"1-2 word English noun\", \"x\": 0.5, \"y\": 0.5, \"scale\": 1.2}]\n"
        "      },\n"
        "      \"moving_props\": [{\"query\": \"1-2 word English noun\", \"mode\": \"float_bob|drift_ltr|item_rain|floor_carpet\"}]\n"
        "    }\n"
        "  ]\n"
        "}"
    )

    try:
        raw, _ = _call_llm(sys_p, usr_p, api_key=api_key, temperature=0.35, max_tokens=6144)
        designs = _extract_json(raw).get("designs") or []
        by_id = {str(d.get("id")): d for d in designs if isinstance(d, dict) and d.get("id")}
        # Match designs to scenes by id ONLY. The old positional fallback
        # (designs[idx]) silently applied one scene's architecture to a
        # different scene whenever the AI returned designs out of order or
        # skipped a shot.
        for sc in targets:
            d = by_id.get(str(sc.get("id")))
            if not d:
                continue
            # Do not overwrite higher-detail deterministic blueprints unless AI explicitly gave architecture_svg
            if d.get("mode") == "custom_scene_graph" and isinstance(d.get("scene_graph"), dict):
                sg = dict(d["scene_graph"])
                sg["mode"] = "custom_scene_graph"
                if sanitize_svg_fragment(sg.get("architecture_svg") or "") or sg.get("static_props"):
                    if not build_offline_custom_scene_graph(str(sc.get("narration") or ""), topic):
                        sc["scene_graph"] = sg
                        _attach_scene_diagram(sc, sg)
            sm = str(d.get("scale_mode") or "").lower()
            if sm in ("normal", "giant", "tiny"):
                sc["scale_mode"] = sm
            if d.get("stickman_scale") is not None:
                sc["stickman_scale"] = max(0.30, min(2.80, float(d["stickman_scale"])))
            if d.get("stickman_x") is not None:
                sc["stickman_x"] = max(0.15, min(0.85, float(d["stickman_x"])))
            if d.get("stickman_y") is not None:
                sc["stickman_y"] = max(0.22, min(0.82, float(d["stickman_y"])))
            from modules.vector_assets import ANATOMICAL_THEMES, is_asset_allowed_for_theme
            cur_theme = str(sc.get("world_theme") or "city_street").lower()
            if cur_theme not in ANATOMICAL_THEMES:
                for mp in (d.get("moving_props") or [])[:2]:
                    if isinstance(mp, dict) and mp.get("query"):
                        from modules.iconify_engine import resolve_iconify_id
                        mid = resolve_iconify_id(str(mp["query"]))
                        if mid and is_asset_allowed_for_theme(mid, cur_theme, sc):
                            mot = str(mp.get("mode") or "float_bob")
                            if mot not in ("float_bob", "drift_ltr", "item_rain", "floor_carpet"):
                                mot = "float_bob"
                            sc.setdefault("animated_assets", []).insert(0, _make_item(mid, motion=mot, layer="front"))
            sc["image_seed"] = int(sc.get("image_seed") or 1) + 1
    except Exception as exc:
        # Never swallow architect failures silently: record them on the
        # scenes so the UI/user can see the episode kept its offline staging
        # because the AI architect call failed.
        for sc in targets:
            sc["_architect_error"] = f"{type(exc).__name__}: {exc}"[:300]

    return scenes
