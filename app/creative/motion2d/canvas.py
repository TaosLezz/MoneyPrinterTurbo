"""Small helpers over skia shared by the overlay and the 2D kits.

Everything here is a pure function of its arguments: frames are drawn out of
order, so nothing may depend on an earlier frame.
"""

from __future__ import annotations

import math
from functools import lru_cache
from pathlib import Path

import numpy as np
import skia

FONTS = Path(__file__).resolve().parents[3] / "resource" / "fonts"


def clamp(x, low=0.0, high=1.0):
    return low if x < low else high if x > high else x


def smooth(x, a=0.0, b=1.0):
    """0 before a, 1 after b, with zero velocity at both ends."""
    x = clamp((x - a) / (b - a)) if b != a else float(x >= a)
    return x * x * (3 - 2 * x)


def out_cubic(x):
    return 1 - (1 - clamp(x)) ** 3


def out_back(x, over=1.4):
    x = clamp(x) - 1
    return 1 + (over + 1) * x**3 + over * x**2


def mix(a, b, f):
    return a + (b - a) * f


def _hash(n: int, seed: int) -> float:
    n = (n * 374761393 + seed * 668265263) & 0xFFFFFFFF
    n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
    return ((n ^ (n >> 16)) & 0xFFFFFF) / 0xFFFFFF


def noise(x: float, seed: int = 0) -> float:
    """Smooth value noise in [-1, 1]."""
    i = math.floor(x)
    f = x - i
    f = f * f * f * (f * (f * 6 - 15) + 10)
    return 2 * mix(_hash(i, seed), _hash(i + 1, seed), f) - 1


def rgb(color: str) -> tuple[int, int, int]:
    return int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16)


def ink(color, alpha: float = 1.0) -> int:
    """A skia colour from ``#rrggbb`` or an RGB triple."""
    r, g, b = rgb(color) if isinstance(color, str) else color
    return skia.ColorSetARGB(
        round(255 * clamp(alpha)), *(round(clamp(c, 0, 255)) for c in (r, g, b))
    )


def blend(a, b, f: float) -> tuple[float, float, float]:
    a = rgb(a) if isinstance(a, str) else a
    b = rgb(b) if isinstance(b, str) else b
    return tuple(mix(p, q, clamp(f)) for p, q in zip(a, b))


def fill(color, alpha=1.0, blur=0.0, shader=None) -> skia.Paint:
    paint = skia.Paint(AntiAlias=True, Color=ink(color, alpha))
    if blur:
        paint.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, blur))
    if shader:
        paint.setShader(shader)
        paint.setDither(True)
    return paint


def line(color, width, alpha=1.0, blur=0.0) -> skia.Paint:
    paint = fill(color, alpha, blur)
    paint.setStyle(skia.Paint.kStroke_Style)
    paint.setStrokeWidth(width)
    paint.setStrokeCap(skia.Paint.kRound_Cap)
    paint.setStrokeJoin(skia.Paint.kRound_Join)
    return paint


def linear(p0, p1, colors, stops=None) -> skia.Shader:
    return skia.GradientShader.MakeLinear(
        points=[skia.Point(*p0), skia.Point(*p1)], colors=colors, positions=stops
    )


def radial(center, radius, colors, stops=None) -> skia.Shader:
    return skia.GradientShader.MakeRadial(
        center=skia.Point(*center), radius=radius, colors=colors, positions=stops
    )


def polygon(points, closed=True) -> skia.Path:
    path = skia.Path()
    path.addPoly([skia.Point(float(x), float(y)) for x, y in points], closed)
    return path


def curve(points, closed=False) -> skia.Path:
    """A Catmull-Rom curve through the points."""
    p = [tuple(map(float, q)) for q in points]
    n = len(p)
    path = skia.Path()
    path.moveTo(*p[0])
    for i in range(n if closed else n - 1):
        if closed:
            a, b, c, d = p[i - 1], p[i], p[(i + 1) % n], p[(i + 2) % n]
        else:
            a, b, c, d = p[max(i - 1, 0)], p[i], p[i + 1], p[min(i + 2, n - 1)]
        path.cubicTo(
            b[0] + (c[0] - a[0]) / 6, b[1] + (c[1] - a[1]) / 6,
            c[0] - (d[0] - b[0]) / 6, c[1] - (d[1] - b[1]) / 6,
            c[0], c[1],
        )
    if closed:
        path.close()
    return path


def ribbon(points, widths) -> skia.Path:
    """A stroke whose width changes along it, with round ends."""
    p = np.asarray(points, float)
    w = np.interp(np.linspace(0, 1, len(p)), np.linspace(0, 1, len(widths)), widths) / 2
    d = np.gradient(p, axis=0)
    d /= np.maximum(np.hypot(d[:, 0], d[:, 1]), 1e-6)[:, None]
    normal = np.stack([-d[:, 1], d[:, 0]], 1) * w[:, None]

    def cap(at, start, radius):
        angles = start - np.linspace(0, math.pi, 7)[1:-1]
        return at + radius * np.stack([np.cos(angles), np.sin(angles)], 1)

    first = math.atan2(-normal[0, 1], -normal[0, 0])
    last = math.atan2(normal[-1, 1], normal[-1, 0])
    outline = np.concatenate(
        [p + normal, cap(p[-1], last, w[-1]), (p - normal)[::-1], cap(p[0], first, w[0])]
    )
    path = polygon(outline)
    path.setFillType(skia.PathFillType.kWinding)
    return path


def bend(points, rounds=2):
    """Chaikin corner cutting that keeps the end points."""
    p = np.asarray(points, float)
    for _ in range(rounds):
        a, b = p[:-1], p[1:]
        cut = np.stack([a * 0.75 + b * 0.25, a * 0.25 + b * 0.75], 1).reshape(-1, 2)
        p = np.concatenate([p[:1], cut[1:-1], p[-1:]])
    return p


@lru_cache(maxsize=8)
def _typeface(weight: str) -> skia.Typeface:
    path = FONTS / f"BeVietnamPro-{weight}.ttf"
    # Bytes, not a path: skia cannot open non-ASCII Windows paths.
    face = skia.FontMgr().makeFromData(skia.Data.MakeWithCopy(path.read_bytes()))
    if face is None:
        raise RuntimeError(f"Cannot load the font {path}")
    return face


@lru_cache(maxsize=256)
def font(size: float, weight: str = "Bold") -> skia.Font:
    f = skia.Font(_typeface(weight), size)
    f.setEdging(skia.Font.Edging.kAntiAlias)
    f.setSubpixel(True)
    f.setHinting(skia.FontHinting.kNone)
    return f


@lru_cache(maxsize=4096)
def width(text: str, size: float, weight: str = "Bold") -> float:
    return font(size, weight).measureText(text)


def text(canvas, content, x, y, size, paint, weight="Bold", align=0.0):
    """Draw on the baseline y. align 0 is left, 0.5 centre, 1 right."""
    canvas.drawString(
        content, x - align * width(content, size, weight), y, font(size, weight), paint
    )


def wrap(content: str, size: float, room: float, weight: str = "Bold") -> list[str]:
    """Greedy lines that never leave one short word alone at the end.

    A newline always breaks, so a title can keep its phrases together.
    """
    if "\n" in content:
        return [r for part in content.split("\n") for r in wrap(part, size, room, weight) if r]
    rows = [""]
    for word in content.split():
        candidate = f"{rows[-1]} {word}".strip()
        if rows[-1] and width(candidate, size, weight) > room:
            rows.append(word)
        else:
            rows[-1] = candidate
    if len(rows) > 1 and " " not in rows[-1] and rows[-2].count(" ") > 1:
        head, tail = rows[-2].rsplit(" ", 1)
        if width(f"{tail} {rows[-1]}", size, weight) <= room:
            rows[-2:] = [head, f"{tail} {rows[-1]}"]
    return rows


def number(value: float, decimals: int = 0, language: str = "vi") -> str:
    """10935.5 is 10.935,5 in Vietnamese and 10,935.5 in English."""
    out = f"{value:,.{decimals}f}"
    if out.lstrip("-0.,") == "":
        out = out.lstrip("-")
    return out.translate(str.maketrans(",.", ".,")) if language == "vi" else out


def surface(w: int, h: int):
    """A premultiplied RGBA array and the skia surface that draws into it."""
    pixels = np.zeros((h, w, 4), np.uint8)
    target = skia.Surface(
        pixels, colorType=skia.kRGBA_8888_ColorType, alphaType=skia.kPremul_AlphaType
    )
    return pixels, target


@lru_cache(maxsize=4)
def grain(w: int, h: int, seed: int, strength: float = 1.3) -> np.ndarray:
    """Fine noise that hides banding in gradients. Added to int16 pixels."""
    rng = np.random.default_rng(seed)
    return np.round(rng.normal(0, strength, (h, w, 1))).astype(np.int16)


def finish(pixels: np.ndarray, seed: int, frame: int) -> np.ndarray:
    """RGB with moving grain."""
    h, w = pixels.shape[:2]
    noise_map = np.roll(grain(w, h, seed), (frame * 131 % h, frame * 197 % w), (0, 1))
    out = pixels[:, :, :3].astype(np.int16)
    out += noise_map
    return np.clip(out, 0, 255, out=out).astype(np.uint8)
