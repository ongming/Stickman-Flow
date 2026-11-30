"""Seeded procedural texture kit for 2D vector backgrounds.

Direction-2 foundation (see ``stickman-flow-fix-plan.md``): upgrade the
in-house drawing resource kit so backgrounds can be rendered richly and in
detail from code, instead of relying only on AI image generation.

This module is intentionally NOT wired into the render engines yet: every
function here is pure and side-effect free, so it can be reviewed and demoed
in isolation before any engine calls it. Nothing in this file changes the
behaviour of existing renders.

Determinism contract: every public generator takes a ``seed`` and derives
ALL randomness from it (``numpy.random.default_rng(seed)`` / a seeded
permutation table). The same ``(function, size, seed, parameters)`` always
produces byte-identical output; a different seed produces a different
texture.

Dependencies: only ``numpy`` and ``Pillow`` (both already required). The
``noise`` PyPI package is deliberately NOT used: its latest release
(1.2.2) ships no ``cp312``/``win_amd64`` wheel (only cp27/cp33/cp34
wheels + an sdist that needs a C compiler), so ``pip install noise`` would
fail on the user's Windows Python 3.12 machine. Perlin/value noise is
therefore implemented natively in numpy below.
"""

from __future__ import annotations

import math
from typing import Optional, Sequence, Tuple

import numpy as np
from PIL import Image, ImageFilter

__all__ = [
    "value_noise_2d",
    "perlin_noise_2d",
    "fbm_2d",
    "cloud_texture",
    "fog_texture",
    "water_texture",
    "terrain_texture",
    "apply_vignette",
    "apply_glow",
    "apply_haze",
    "svg_filter_defs",
    "svg_filtered_rect",
    "FILTER_IDS",
]

FILTER_IDS = ("tk-grain", "tk-soft", "tk-haze")


# ---------------------------------------------------------------------------
# Noise fields (pure numpy, seeded)
# ---------------------------------------------------------------------------

def _fade(t: np.ndarray) -> np.ndarray:
    """Perlin fade curve 6t^5 - 15t^4 + 10t^3."""
    return t * t * t * (t * (t * 6.0 - 15.0) + 10.0)


def _bilinear_interpolate(
    grid: np.ndarray, xs: np.ndarray, ys: np.ndarray
) -> np.ndarray:
    """Sample ``grid`` at fractional coordinates with smooth interpolation."""
    h, w = grid.shape
    x0 = np.floor(xs).astype(np.int64)
    y0 = np.floor(ys).astype(np.int64)
    x0 = np.clip(x0, 0, w - 2)
    y0 = np.clip(y0, 0, h - 2)
    fx = np.clip(xs - np.floor(xs), 0.0, 1.0)
    fy = np.clip(ys - np.floor(ys), 0.0, 1.0)
    u = _fade(fx)
    v = _fade(fy)
    g00 = grid[y0[:, None], x0[None, :]]
    g10 = grid[y0[:, None], x0[None, :] + 1]
    g01 = grid[y0[:, None] + 1, x0[None, :]]
    g11 = grid[y0[:, None] + 1, x0[None, :] + 1]
    top = g00 * (1.0 - u)[None, :] + g10 * u[None, :]
    bot = g01 * (1.0 - u)[None, :] + g11 * u[None, :]
    return top * (1.0 - v)[:, None] + bot * v[:, None]


def value_noise_2d(
    width: int, height: int, cell_size: int = 128, seed: int = 0
) -> np.ndarray:
    """Single-octave value noise in [0, 1], shape ``(height, width)``.

    A random grid (seeded) is bilinearly interpolated with a smooth fade,
    so neighbouring pixels vary continuously instead of blockily.
    """
    if width <= 0 or height <= 0:
        raise ValueError("width/height must be positive")
    cell_size = max(1, int(cell_size))
    rng = np.random.default_rng(int(seed))
    gw = width // cell_size + 2
    gh = height // cell_size + 2
    grid = rng.random((gh, gw), dtype=np.float64)
    xs = np.arange(width, dtype=np.float64) / cell_size
    ys = np.arange(height, dtype=np.float64) / cell_size
    return _bilinear_interpolate(grid, xs, ys)


def _permutation_table(seed: int) -> np.ndarray:
    """Seeded 0..255 permutation table (doubled for overflow-free lookup)."""
    rng = np.random.default_rng(int(seed))
    perm = np.arange(256, dtype=np.int64)
    rng.shuffle(perm)
    return np.concatenate([perm, perm])


_GRADIENTS = np.array(
    [
        (1, 1), (-1, 1), (1, -1), (-1, -1),
        (1, 0), (-1, 0), (0, 1), (0, -1),
    ],
    dtype=np.float64,
)


def perlin_noise_2d(
    width: int, height: int, cell_size: int = 128, seed: int = 0
) -> np.ndarray:
    """Classic gradient (Perlin) noise in [0, 1], shape ``(height, width)``.

    Vectorised numpy implementation: a seeded permutation table picks one
    of 8 unit gradients per lattice corner, dot products are interpolated
    with the Perlin fade curve. No third-party noise package is needed.
    """
    if width <= 0 or height <= 0:
        raise ValueError("width/height must be positive")
    cell_size = max(1, int(cell_size))
    perm = _permutation_table(seed)
    gw = width // cell_size + 2
    gh = height // cell_size + 2
    # Gradient index per lattice point, from hashed (x, y) coordinates.
    xs_idx = np.arange(gw, dtype=np.int64)
    ys_idx = np.arange(gh, dtype=np.int64)
    hashed = perm[(perm[xs_idx[None, :] & 255] + ys_idx[:, None]) & 255] & 7
    grads = _GRADIENTS[hashed]  # (gh, gw, 2)

    xs = np.arange(width, dtype=np.float64) / cell_size
    ys = np.arange(height, dtype=np.float64) / cell_size
    x0 = np.floor(xs).astype(np.int64)
    y0 = np.floor(ys).astype(np.int64)
    x0 = np.clip(x0, 0, gw - 2)
    y0 = np.clip(y0, 0, gh - 2)
    fx = np.clip(xs - np.floor(xs), 0.0, 1.0)
    fy = np.clip(ys - np.floor(ys), 0.0, 1.0)
    u = _fade(fx)
    v = _fade(fy)

    def _dot(corner_y, corner_x, dx, dy):
        g = grads[corner_y[:, None], corner_x[None, :]]  # (H, W, 2)
        return g[:, :, 0] * dx + g[:, :, 1] * dy

    d00 = _dot(y0, x0, fx[None, :], fy[:, None])
    d10 = _dot(y0, x0 + 1, fx[None, :] - 1.0, fy[:, None])
    d01 = _dot(y0 + 1, x0, fx[None, :], fy[:, None] - 1.0)
    d11 = _dot(y0 + 1, x0 + 1, fx[None, :] - 1.0, fy[:, None] - 1.0)
    top = d00 * (1.0 - u)[None, :] + d10 * u[None, :]
    bot = d01 * (1.0 - u)[None, :] + d11 * u[None, :]
    field = top * (1.0 - v)[:, None] + bot * v[:, None]
    # Gradient dot products land in ~[-1, 1]; rescale to [0, 1].
    return np.clip(field * 0.5 + 0.5, 0.0, 1.0)


def fbm_2d(
    width: int,
    height: int,
    cell_size: int = 128,
    octaves: int = 4,
    lacunarity: float = 2.0,
    gain: float = 0.5,
    seed: int = 0,
    basis: str = "perlin",
) -> np.ndarray:
    """Fractal Brownian motion: summed octaves of value/Perlin noise.

    ``basis`` is ``"perlin"`` (default, crisper detail) or ``"value"``
    (softer blobs). The result is normalised to [0, 1].
    """
    if octaves < 1:
        raise ValueError("octaves must be >= 1")
    noise_fn = perlin_noise_2d if basis == "perlin" else value_noise_2d
    total = np.zeros((height, width), dtype=np.float64)
    amplitude = 1.0
    amplitude_sum = 0.0
    size = float(cell_size)
    for octave in range(int(octaves)):
        total += amplitude * noise_fn(width, height, max(1, int(round(size))), seed + octave * 7919)
        amplitude_sum += amplitude
        amplitude *= gain
        size /= lacunarity
    return np.clip(total / amplitude_sum, 0.0, 1.0)


# ---------------------------------------------------------------------------
# RGBA texture layers (PIL Images, ready to composite over a background)
# ---------------------------------------------------------------------------

def _float_to_rgba(
    field: np.ndarray,
    rgb: Tuple[int, int, int],
    alpha: np.ndarray,
) -> Image.Image:
    """Paint ``field``-modulated ``rgb`` with a per-pixel alpha array."""
    h, w = field.shape
    out = np.zeros((h, w, 4), dtype=np.uint8)
    out[:, :, 0] = rgb[0]
    out[:, :, 1] = rgb[1]
    out[:, :, 2] = rgb[2]
    out[:, :, 3] = np.clip(alpha, 0, 255).astype(np.uint8)
    return Image.fromarray(out, mode="RGBA")


def _smoothstep(edge0: float, edge1: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - edge0) / max(edge1 - edge0, 1e-9), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def cloud_texture(
    width: int,
    height: int,
    seed: int = 0,
    coverage: float = 0.55,
    softness: float = 0.12,
    rgb: Tuple[int, int, int] = (255, 255, 255),
) -> Image.Image:
    """Soft billowy cloud layer (white, alpha-masked by fBm density)."""
    field = fbm_2d(width, height, cell_size=max(32, width // 4), octaves=4, seed=seed)
    # Fade clouds out towards the bottom so the ground stays readable.
    vertical = np.linspace(1.0, 0.55, height, dtype=np.float64)[:, None]
    density = _smoothstep(coverage - softness, coverage + softness, field) * vertical
    return _float_to_rgba(field, rgb, density * 235.0)


def fog_texture(
    width: int,
    height: int,
    seed: int = 0,
    density: float = 0.6,
    rgb: Tuple[int, int, int] = (226, 232, 240),
) -> Image.Image:
    """Horizontal drifting fog banks, denser near the ground."""
    # Anisotropic cells: long horizontal streaks, thin vertical bands.
    field = fbm_2d(width, height, cell_size=max(48, width // 3), octaves=3, seed=seed)
    streaks = value_noise_2d(width, height, cell_size=max(24, height // 6), seed=seed + 13)
    mixed = 0.65 * field + 0.35 * streaks
    ground_bias = np.linspace(0.35, 1.0, height, dtype=np.float64)[:, None]
    alpha = _smoothstep(1.0 - density - 0.15, 1.0 - density + 0.25, mixed) * ground_bias
    return _float_to_rgba(mixed, rgb, alpha * 200.0)


def water_texture(
    width: int,
    height: int,
    seed: int = 0,
    deep_rgb: Tuple[int, int, int] = (8, 60, 105),
    shallow_rgb: Tuple[int, int, int] = (56, 150, 190),
    crest_rgb: Tuple[int, int, int] = (186, 230, 253),
) -> Image.Image:
    """Rippling water surface: horizontal fBm + sine ripple crests."""
    field = fbm_2d(width, height, cell_size=max(32, width // 5), octaves=4, seed=seed)
    yy = np.arange(height, dtype=np.float64)[:, None]
    xx = np.arange(width, dtype=np.float64)[None, :]
    ripple = np.sin(yy / 9.0 + field * 6.0 + xx / 180.0) * 0.5 + 0.5
    crest = _smoothstep(0.72, 0.95, ripple * 0.6 + field * 0.4)
    base = np.zeros((height, width, 3), dtype=np.float64)
    for ch in range(3):
        base[:, :, ch] = deep_rgb[ch] + (shallow_rgb[ch] - deep_rgb[ch]) * field
    crest_mask = crest[:, :, None]
    base = base * (1.0 - crest_mask) + np.array(crest_rgb, dtype=np.float64) * crest_mask
    out = np.clip(base, 0, 255).astype(np.uint8)
    alpha = np.full((height, width), 255, dtype=np.uint8)
    rgba = np.dstack([out, alpha])
    return Image.fromarray(rgba, mode="RGBA")


def terrain_texture(
    width: int,
    height: int,
    seed: int = 0,
    palette: Sequence[Tuple[int, int, int]] = ((94, 68, 48), (140, 110, 78), (180, 158, 112)),
    strata: int = 5,
) -> Image.Image:
    """Stratified ground/rock texture: fBm elevation bands over a palette."""
    if len(palette) < 2:
        raise ValueError("palette needs at least 2 colours")
    field = fbm_2d(width, height, cell_size=max(40, width // 4), octaves=4, seed=seed)
    yy = np.linspace(0.0, 1.0, height, dtype=np.float64)[:, None]
    bands = np.floor((yy * strata + field * 0.9) % len(palette)).astype(np.int64)
    lut = np.array(palette, dtype=np.float64)
    base = lut[bands]  # (H, W, 3)
    shade = 0.82 + 0.30 * field[:, :, None]
    out = np.clip(base * shade, 0, 255).astype(np.uint8)
    alpha = np.full((height, width), 255, dtype=np.uint8)
    return Image.fromarray(np.dstack([out, alpha]), mode="RGBA")


# ---------------------------------------------------------------------------
# Photographic overlays (PIL)
# ---------------------------------------------------------------------------

def apply_vignette(
    image: Image.Image, strength: float = 0.35, seed: int = 0
) -> Image.Image:
    """Darken the frame edges with a radial falloff.

    Pure geometry: ``seed`` is accepted for API uniformity but does not
    affect the output.
    """
    _ = seed
    img = image.convert("RGBA")
    w, h = img.size
    yy, xx = np.mgrid[0:h, 0:w]
    cx, cy = w / 2.0, h / 2.0
    dist = np.sqrt(((xx - cx) / (w / 2.0)) ** 2 + ((yy - cy) / (h / 2.0)) ** 2)
    falloff = np.clip(1.0 - strength * np.clip(dist - 0.55, 0.0, 1.0) ** 2 * 2.2, 0.0, 1.0)
    arr = np.asarray(img).astype(np.float64)
    arr[:, :, :3] *= falloff[:, :, None]
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGBA")


def apply_glow(
    image: Image.Image,
    center: Tuple[float, float] = (0.5, 0.28),
    radius: float = 0.32,
    color: Tuple[int, int, int] = (255, 236, 180),
    strength: float = 0.5,
    seed: int = 0,
) -> Image.Image:
    """Screen-blend a soft radial glow (e.g. moon, lamp, magic) onto the image.

    Pure geometry: ``seed`` is accepted for API uniformity but does not
    affect the output.
    """
    _ = seed
    img = image.convert("RGBA")
    w, h = img.size
    glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    glow_arr = np.zeros((h, w, 4), dtype=np.uint8)
    yy, xx = np.mgrid[0:h, 0:w]
    cx, cy = center[0] * w, center[1] * h
    dist = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2) / (radius * max(w, h))
    falloff = np.clip(1.0 - dist, 0.0, 1.0) ** 2
    glow_arr[:, :, 0] = color[0]
    glow_arr[:, :, 1] = color[1]
    glow_arr[:, :, 2] = color[2]
    glow_arr[:, :, 3] = (falloff * 255 * strength).astype(np.uint8)
    glow = Image.fromarray(glow_arr, mode="RGBA").filter(ImageFilter.GaussianBlur(radius=max(2, int(radius * w / 6))))
    base = np.asarray(img).astype(np.float64)
    over = np.asarray(glow).astype(np.float64)
    alpha = over[:, :, 3:4] / 255.0
    # Screen blend for the glow colour, then alpha-composite.
    screened = 255.0 - (255.0 - base[:, :, :3]) * (255.0 - over[:, :, :3]) / 255.0
    base[:, :, :3] = base[:, :, :3] * (1.0 - alpha) + screened * alpha
    return Image.fromarray(np.clip(base, 0, 255).astype(np.uint8), mode="RGBA")


def apply_haze(
    image: Image.Image,
    color: Tuple[int, int, int] = (200, 215, 230),
    strength: float = 0.4,
    seed: int = 0,
    direction: str = "top",
) -> Image.Image:
    """Wash a seeded fBm haze gradient over the frame (mist / distance air)."""
    img = image.convert("RGBA")
    w, h = img.size
    field = fbm_2d(w, h, cell_size=max(48, w // 3), octaves=3, seed=seed)
    ramp = np.linspace(0.0, 1.0, h, dtype=np.float64)[:, None]
    if direction == "bottom":
        ramp = 1.0 - ramp
    weight = np.clip(ramp * 0.7 + field * 0.3, 0.0, 1.0) * strength
    arr = np.asarray(img).astype(np.float64)
    arr[:, :, :3] = arr[:, :, :3] * (1.0 - weight[:, :, None]) + np.array(color, dtype=np.float64) * weight[:, :, None]
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGBA")


# ---------------------------------------------------------------------------
# SVG filter definitions (rendered by resvg-py)
# ---------------------------------------------------------------------------

def svg_filter_defs(seed: int = 7) -> str:
    """Return a ``<defs>`` block with seeded SVG filters.

    - ``tk-grain``: feTurbulence film grain merged over the source graphic.
    - ``tk-soft``: plain feGaussianBlur soft-focus.
    - ``tk-haze``: blurred feTurbulence haze merged over the source graphic.

    The ``seed`` parameter feeds the ``feTurbulence`` ``seed`` attributes,
    so the same seed always renders the same grain/haze pattern. These
    definitions were verified against resvg-py's filter support.
    """
    s = int(seed) % 100
    return (
        "<defs>"
        f'<filter id="tk-grain" x="0" y="0" width="100%" height="100%">'
        f'<feTurbulence type="fractalNoise" baseFrequency="0.9" numOctaves="2" seed="{s}" result="n"/>'
        '<feColorMatrix in="n" type="matrix" values="0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0.06 0" result="grain"/>'
        '<feMerge><feMergeNode in="SourceGraphic"/><feMergeNode in="grain"/></feMerge>'
        "</filter>"
        '<filter id="tk-soft" x="-20%" y="-20%" width="140%" height="140%">'
        '<feGaussianBlur stdDeviation="8"/>'
        "</filter>"
        f'<filter id="tk-haze" x="0" y="0" width="100%" height="100%">'
        f'<feTurbulence type="fractalNoise" baseFrequency="0.012 0.09" numOctaves="2" seed="{s + 1}" result="n"/>'
        '<feGaussianBlur in="n" stdDeviation="18" result="b"/>'
        '<feColorMatrix in="b" type="matrix" values="0 0 0 0 0.85 0 0 0 0 0.9 0 0 0 0 0.95 0 0 0 0.35 0" result="h"/>'
        '<feMerge><feMergeNode in="SourceGraphic"/><feMergeNode in="h"/></feMerge>'
        "</filter>"
        "</defs>"
    )


def svg_filtered_rect(
    x: float,
    y: float,
    width: float,
    height: float,
    fill: str,
    filter_id: str = "tk-grain",
    opacity: float = 1.0,
) -> str:
    """Return an SVG ``<rect>`` snippet applying one of this kit's filters.

    ``filter_id`` must be one of :data:`FILTER_IDS`; the matching
    :func:`svg_filter_defs` block must be present in the same document.
    """
    if filter_id not in FILTER_IDS:
        raise ValueError(f"unknown texture_kit filter: {filter_id!r}")
    return (
        f'<rect x="{x}" y="{y}" width="{width}" height="{height}" '
        f'fill="{fill}" fill-opacity="{opacity}" filter="url(#{filter_id})"/>'
    )


# ---------------------------------------------------------------------------
# Demo / self-check (python -m modules.texture_kit <out_dir>)
# ---------------------------------------------------------------------------

def _render_demo(out_dir: str) -> dict:
    import hashlib
    import os

    from pathlib import Path

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    results: dict[str, str] = {}

    samples = {
        "cloud_seed42": cloud_texture(540, 960, seed=42),
        "fog_seed42": fog_texture(540, 960, seed=42),
        "water_seed42": water_texture(540, 960, seed=42),
        "terrain_seed42": terrain_texture(540, 960, seed=42),
    }
    for name, img in samples.items():
        path = out / f"{name}.png"
        img.save(path)
        results[name] = hashlib.sha256(path.read_bytes()).hexdigest()[:12]

    # Determinism: same seed -> identical bytes; different seed -> different.
    again = cloud_texture(540, 960, seed=42)
    tmp = out / "_again.png"
    again.save(tmp)
    same = hashlib.sha256(tmp.read_bytes()).hexdigest()[:12] == results["cloud_seed42"]
    tmp.unlink()
    other = cloud_texture(540, 960, seed=43)
    tmp2 = out / "_other.png"
    other.save(tmp2)
    different = hashlib.sha256(tmp2.read_bytes()).hexdigest()[:12] != results["cloud_seed42"]
    tmp2.unlink()
    results["deterministic_same_seed"] = str(same)
    results["different_seed_differs"] = str(different)

    # SVG filter defs must render through resvg-py (if installed) without
    # producing a blank frame.
    svg_doc = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="200" height="200" viewBox="0 0 200 200">'
        + svg_filter_defs(seed=7)
        + '<rect x="0" y="0" width="200" height="200" fill="#1e3a5f"/>'
        + svg_filtered_rect(20, 20, 160, 160, "#e8c87a", filter_id="tk-haze", opacity=0.9)
        + svg_filtered_rect(40, 40, 120, 120, "#7dd3fc", filter_id="tk-grain", opacity=0.8)
        + "</svg>"
    )
    try:
        import resvg_py

        png_bytes = resvg_py.svg_to_bytes(svg_string=svg_doc, width=200, height=200)
        svg_path = out / "svg_filters_seed7.png"
        svg_path.write_bytes(png_bytes)
        # Prove the filters actually do something: the same document without
        # filter attributes must render visibly differently.
        import numpy as _np

        plain_doc = svg_doc.replace(' filter="url(#tk-haze)"', "").replace(
            ' filter="url(#tk-grain)"', ""
        )
        plain_png = resvg_py.svg_to_bytes(svg_string=plain_doc, width=200, height=200)
        plain_path = out / "svg_plain.png"
        plain_path.write_bytes(plain_png)
        a = _np.asarray(Image.open(svg_path).convert("RGB")).astype(int)
        b = _np.asarray(Image.open(plain_path).convert("RGB")).astype(int)
        diff = int((_np.abs(a - b).sum(axis=2) > 0).sum())
        results["svg_filter_diff_pixels"] = str(diff)
        results["svg_filter_rendered"] = str(bool(png_bytes) and diff > 1000)
    except ImportError:
        results["svg_filter_rendered"] = "skipped (resvg_py not installed)"
    return results


if __name__ == "__main__":
    import sys

    _out = sys.argv[1] if len(sys.argv) > 1 else "/tmp/texture_kit_demo"
    for _k, _v in _render_demo(_out).items():
        print(f"{_k}: {_v}")
    print(f"demo PNGs in {_out}")
