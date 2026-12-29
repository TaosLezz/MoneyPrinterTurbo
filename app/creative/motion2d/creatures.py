"""Animated vector silhouettes for the cross-section kit.

``draw(canvas, kind, size, t, look)`` draws facing right around the origin,
``size`` pixels long. Bodies bend along a travelling wave, so tails lag heads.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from math import cos, pi, sin

import skia

from app.creative.motion2d.canvas import (
    blend, curve, fill, ink, line, linear, noise, polygon, radial, ribbon,
)

COLORS = {
    "whale": "#5E7F9C", "shark": "#7E95A8", "school": "#F4B860", "turtle": "#6FA287",
    "jellyfish": "#F29CC3", "squid": "#D9705F", "anglerfish": "#7A5C74",
    "snailfish": "#F3C9C6", "diver": "#F08A3C", "submarine": "#F2B632",
    "ship": "#D9534A", "plane": "#F4F6FA", "balloon": "#E4572E", "rocket": "#F4F6FA",
    "satellite": "#C9D3E0", "tower": "#8795A8", "mountain": "#6E7FA0",
    "fossil": "#EADBC0", "drill": "#F2B632", "point": "#FFFFFF",
}


@dataclass
class Look:
    color: object
    shade: object  # what the body fades to where no light falls
    light: float  # 0 only a silhouette, 1 fully lit
    glow: str = "#9FF3E6"
    dark: float = 0.0  # darkness of the surroundings, for living lights
    seed: int = 0


def _tones(look):
    base = blend(look.shade, look.color, 0.16 + 0.84 * look.light)
    top = blend(base, "#000814", 0.35)
    belly = blend(base, "#FFFFFF", 0.38 * look.light + 0.04)
    return base, top, belly


def _wave(t, rate, size, power, phase=0.0):
    """Sideways bend that grows from head to tail. x is -0.5 tail to 0.5 nose."""
    def at(x, y):
        k = max(0.0, 0.32 - x) ** 1.4
        return x * size, (y + power * k * sin(3.6 * x + rate * t + phase)) * size
    return at


def _body(c, at, top, bottom, look, size):
    """A closed body from upper and lower outlines, both nose to tail."""
    base, dark, belly = _tones(look)
    path = curve([at(x, y) for x, y in top + bottom[::-1]], True)
    high, low = min(y for _, y in top) * size, max(y for _, y in bottom) * size
    c.drawPath(path, fill("#000000", shader=linear(
        (0, high), (0, low), [ink(dark), ink(base), ink(belly)], [0, 0.5, 1])))
    c.drawPath(curve([at(x, y) for x, y in top], False),
               line(blend(base, "#FFFFFF", 0.55), 0.008 * size, 0.5 * look.light))
    return path


def _eye(c, x, y, r, look, white=True):
    if white:
        c.drawCircle(x, y, r, fill(blend("#FFFFFF", look.shade, 0.5 * (1 - look.light))))
        c.drawCircle(x + 0.25 * r, y, 0.58 * r, fill("#0A0F18"))
    else:
        c.drawCircle(x, y, r, fill("#0A0F18"))
        c.drawCircle(x + 0.3 * r, y - 0.35 * r, 0.32 * r, fill("#FFFFFF", 0.9))


def whale(c, s, t, look):
    at = _wave(t, -2.1, s, 0.10)
    base, dark, belly = _tones(look)
    # Sperm whale: a third of it is head.
    fluke = [(-0.43, 0.0), (-0.50, -0.075), (-0.575, -0.10), (-0.53, -0.01), (-0.56, 0.07), (-0.49, 0.05)]
    c.drawPath(curve([at(*p) for p in fluke], True), fill(dark))
    body = _body(
        c, at,
        [(0.50, -0.01), (0.485, -0.095), (0.40, -0.125), (0.22, -0.122), (0.02, -0.115),
         (-0.14, -0.105), (-0.20, -0.088), (-0.30, -0.05), (-0.44, -0.018)],
        [(0.485, 0.045), (0.40, 0.066), (0.22, 0.098), (0.02, 0.105), (-0.16, 0.074), (-0.32, 0.03), (-0.44, 0.012)],
        look, s)
    c.save()
    c.clipPath(body, doAntiAlias=True)
    for k in range(7):
        y = -0.05 + 0.026 * k
        c.drawPath(curve([at(-0.05 - 0.035 * k, y), at(-0.17, y + 0.008), at(-0.32, y * 0.5)]),
                   line(dark, 0.0045 * s, 0.4))
    c.restore()
    c.drawPath(curve([at(0.47, 0.052), at(0.36, 0.045), at(0.24, 0.062)]), line(dark, 0.007 * s, 0.9))
    flap = 0.05 * sin(1.6 * t)
    c.drawPath(curve([at(0.14, 0.055), at(0.06, 0.13 + flap), at(0.0, 0.16 + flap), at(0.05, 0.065)], True), fill(dark))
    x, y = at(0.215, 0.018)
    _eye(c, x, y, 0.009 * s, look, False)


def shark(c, s, t, look):
    at = _wave(t, -4.2, s, 0.16)
    base, dark, _ = _tones(look)
    for fin in ([(-0.42, 0.0), (-0.50, -0.09), (-0.58, -0.16), (-0.52, -0.02), (-0.55, 0.08), (-0.47, 0.03)],
                [(0.08, -0.07), (0.0, -0.17), (-0.04, -0.18), (-0.05, -0.07)],
                [(-0.25, 0.03), (-0.31, 0.08), (-0.32, 0.02)]):
        c.drawPath(curve([at(*p) for p in fin], True), fill(dark))
    _body(c, at, [(0.5, -0.012), (0.38, -0.05), (0.2, -0.08), (0.02, -0.085), (-0.2, -0.05), (-0.45, -0.012)],
          [(0.46, 0.012), (0.36, 0.036), (0.18, 0.062), (0.0, 0.062), (-0.2, 0.036), (-0.45, 0.01)], look, s)
    c.drawPath(curve([at(0.16, 0.035), at(0.05, 0.13), at(0.01, 0.15), at(0.05, 0.045)], True), fill(dark))
    for k in range(4):
        c.drawPath(curve([at(0.235 - 0.02 * k, -0.03), at(0.225 - 0.02 * k, 0.0), at(0.235 - 0.02 * k, 0.028)]),
                   line(dark, 0.005 * s, 0.9))
    c.drawPath(curve([at(0.44, 0.012), at(0.39, 0.016), at(0.34, 0.03)]), line(dark, 0.006 * s))
    x, y = at(0.39, -0.018)
    _eye(c, x, y, 0.009 * s, look, False)


def school(c, s, t, look):
    base, dark, belly = _tones(look)
    for k in range(17):
        a = noise(k + 0.5, look.seed) * 0.5
        b = noise(k + 0.5, look.seed + 1) * 0.22
        x = (a + 0.05 * noise(t * 0.5 + k, look.seed + 2)) * s
        y = (b + 0.035 * sin(t * 1.3 + 5 * a) + 0.02 * noise(t * 0.8 + k, look.seed + 3)) * s
        n = s * (0.10 + 0.035 * noise(k + 0.5, look.seed + 4))
        at = _wave(t, -11, n, 0.35, k)
        tail = polygon([(x + p, y + q) for p, q in (at(-0.34, 0), at(-0.56, -0.17), at(-0.48, 0), at(-0.56, 0.17))])
        c.drawPath(tail, fill(dark))
        shape = curve([(x + p, y + q) for p, q in (
            at(0.5, 0), at(0.2, -0.17), at(-0.12, -0.13), at(-0.38, 0), at(-0.12, 0.13), at(0.2, 0.17))], True)
        c.drawPath(shape, fill("#000000", shader=linear(
            (0, y - 0.17 * n), (0, y + 0.17 * n), [ink(base), ink(belly)])))
        c.drawCircle(x + 0.3 * n, y - 0.03 * n, 0.045 * n, fill("#0A0F18"))


def turtle(c, s, t, look):
    base, dark, belly = _tones(look)
    beat = sin(2.0 * t)
    for x, reach, lag in ((0.17, 0.33, 0), (-0.24, 0.17, 0.8)):
        a = 0.75 + 0.55 * sin(2.0 * t - lag)
        tip = (x - 0.5 * reach, 0.04 + reach * sin(a))
        c.drawPath(ribbon([(x * s, 0.03 * s), ((x + tip[0]) / 2 * s + 0.03 * s, (tip[1] * 0.55 + 0.02) * s), (tip[0] * s, tip[1] * s)],
                          [0.08 * s, 0.075 * s, 0.015 * s]), fill(dark))
    c.drawPath(ribbon([(0.25 * s, 0), (0.36 * s, (-0.03 + 0.01 * beat) * s), (0.44 * s, (-0.03 + 0.012 * beat) * s)],
                      [0.075 * s, 0.085 * s, 0.07 * s]), fill(belly))
    _eye(c, 0.44 * s, (-0.04 + 0.012 * beat) * s, 0.011 * s, look, False)
    shell = curve([(0.30 * s, 0.03 * s), (0.18 * s, -0.10 * s), (-0.05 * s, -0.145 * s), (-0.26 * s, -0.05 * s), (-0.36 * s, 0.04 * s), (-0.05 * s, 0.07 * s)], True)
    c.drawPath(shell, fill("#000000", shader=linear((0, -0.15 * s), (0, 0.07 * s), [ink(blend(base, "#3A2A18", 0.35)), ink(base)])))
    c.save()
    c.clipPath(shell, doAntiAlias=True)
    for k in range(-2, 3):
        c.drawLine((0.12 * k - 0.03) * s, -0.16 * s, (0.09 * k - 0.05) * s, 0.02 * s, line(belly, 0.007 * s, 0.6))
    c.drawPath(curve([(-0.36 * s, 0.01 * s), (0, -0.045 * s), (0.3 * s, 0.0)]), line(belly, 0.007 * s, 0.6))
    c.restore()


def jellyfish(c, s, t, look):
    base, _, belly = _tones(look)
    beat = 0.5 + 0.5 * sin(2.6 * t)
    w, h = (0.40 - 0.07 * beat) * s, (0.34 + 0.06 * beat) * s
    if look.dark > 0.1:
        c.drawCircle(0, 0, 0.9 * s, fill("#000000", shader=radial((0, 0), 0.9 * s, [ink(look.color, 0.34 * look.dark), ink(look.color, 0)])))
    for k in range(9):
        x = (k - 4) / 4 * w * 0.82
        length = (0.75 + 0.35 * noise(k + 0.5, look.seed)) * s
        points = [(x * (1 - 0.25 * v) + 0.06 * s * v * sin(2.6 * t - 4 * v + k * 0.4), 0.02 * s + v * length) for v in (0, 0.2, 0.4, 0.6, 0.8, 1)]
        c.drawPath(ribbon(points, [0.013 * s, 0.009 * s, 0.003 * s]), fill(belly, 0.65))
    for k in (-1, 0, 1):
        points = [(k * 0.10 * s + 0.05 * s * v * sin(2.6 * t - 3 * v + k), v * 0.62 * s) for v in (0, 0.25, 0.5, 0.75, 1)]
        c.drawPath(ribbon(points, [0.10 * s, 0.075 * s, 0.05 * s, 0.01 * s]), fill(base, 0.6))
    rim = [(w * cos(a) * 1.0, 0.03 * s * math.copysign(1, 1) * (0.5 + 0.5 * cos(7 * a))) for a in [pi * k / 14 for k in range(15)]]
    bell = [(-w, 0), (-w * 0.86, -h * 0.62), (0, -h), (w * 0.86, -h * 0.62), (w, 0)]
    c.drawPath(curve(bell + rim[1:-1], True), fill("#000000", shader=radial(
        (0, -0.25 * h), 1.15 * w, [ink(belly, 0.95), ink(base, 0.82), ink(blend(base, "#FFFFFF", 0.35), 0.9)], [0, 0.7, 1])))
    for k in (-1, 0, 1):
        c.drawPath(curve([(k * 0.36 * w, -0.72 * h), (k * 0.52 * w, -0.4 * h), (k * 0.56 * w, -0.1 * h)]), line(belly, 0.012 * s, 0.6))
    c.drawPath(curve([(-w * 0.62, -h * 0.66), (-w * 0.3, -h * 0.88), (0, -h * 0.93)]), line("#FFFFFF", 0.014 * s, 0.7))


def squid(c, s, t, look):
    base, dark, belly = _tones(look)
    pulse = 0.5 + 0.5 * sin(2.2 * t)
    for k in range(8):
        y = (k - 3.5) / 3.5
        long = 0.62 if k in (2, 5) else 0.40
        points = [((0.14 + v * long) * s, (0.035 * y + 0.13 * y * v * (0.55 + 0.45 * pulse) + 0.045 * v * sin(3 * t - 5 * v + k)) * s)
                  for v in (0, 0.2, 0.4, 0.6, 0.8, 1)]
        widths = [0.034 * s, 0.022 * s, 0.012 * s, 0.03 * s] if long > 0.5 else [0.036 * s, 0.022 * s, 0.006 * s]
        c.drawPath(ribbon(points, widths), fill(dark if k % 2 else base))
    flap = 0.02 * sin(4 * t)
    c.drawPath(curve([(-0.5 * s, 0), (-0.36 * s, (-0.17 - flap) * s), (-0.22 * s, -0.05 * s), (-0.22 * s, 0.05 * s), (-0.36 * s, (0.17 + flap) * s)], True), fill(dark))
    c.drawPath(curve([(-0.5 * s, 0), (-0.3 * s, -0.075 * s), (0.0, -0.095 * s), (0.10 * s, -0.06 * s), (0.18 * s, -0.055 * s), (0.2 * s, 0.0),
                      (0.18 * s, 0.055 * s), (0.10 * s, 0.06 * s), (0.0, 0.095 * s), (-0.3 * s, 0.075 * s)], True),
               fill("#000000", shader=linear((0, -0.1 * s), (0, 0.1 * s), [ink(dark), ink(base), ink(belly)])))
    for k in range(12):
        c.drawCircle((-0.38 + 0.42 * (noise(k + 0.5, 3) * 0.5 + 0.5)) * s, 0.05 * noise(k + 0.5, 4) * s, 0.006 * s, fill(dark, 0.7))
    _eye(c, 0.13 * s, -0.005 * s, 0.034 * s, look)


def anglerfish(c, s, t, look):
    at = _wave(t, -5, s, 0.14)
    base, dark, _ = _tones(look)
    bob = 0.02 * sin(2.1 * t)
    lure = (0.52 * s, (-0.235 + bob) * s)
    c.drawPath(curve([at(0.10, -0.24), at(0.26, -0.40), (0.44 * s, (-0.38 + bob) * s), lure]), line(dark, 0.012 * s))
    for fin in ([(-0.36, 0), (-0.50, -0.13), (-0.58, -0.10), (-0.54, 0.02), (-0.57, 0.13), (-0.48, 0.12)],
                [(-0.05, -0.22), (-0.14, -0.33), (-0.24, -0.30), (-0.25, -0.13)],
                [(-0.08, 0.2), (-0.16, 0.30), (-0.25, 0.26), (-0.24, 0.12)]):
        c.drawPath(curve([at(*p) for p in fin], True), fill(dark))
    _body(c, at, [(0.36, -0.08), (0.27, -0.19), (0.10, -0.265), (-0.08, -0.235), (-0.26, -0.11), (-0.40, -0.035)],
          [(0.40, 0.17), (0.26, 0.26), (0.06, 0.275), (-0.12, 0.215), (-0.28, 0.09), (-0.40, 0.035)], look, s)
    gape = 0.02 + 0.015 * sin(1.3 * t)
    mouth = [at(0.40, -0.06), at(0.27, 0.0), at(0.12, 0.045), at(0.22, 0.13 + gape), at(0.42, 0.15 + gape)]
    c.drawPath(polygon(mouth), fill("#0B0710"))
    for k in range(6):
        v = k / 5
        x, y = 0.39 - 0.21 * v, -0.055 + 0.085 * v
        c.drawPath(polygon([at(x + 0.013, y), at(x - 0.017, y + 0.006), at(x - 0.004, y + 0.075 * (1 - 0.45 * v))]), fill("#F4F1E4"))
        x, y = 0.405 - 0.17 * v, 0.15 + gape - 0.012 * v
        c.drawPath(polygon([at(x + 0.012, y), at(x - 0.015, y), at(x + 0.003, y - 0.075 * (1 - 0.4 * v))]), fill("#F4F1E4"))
    c.drawPath(curve([at(0.0, 0.06), at(-0.08, 0.13), at(-0.15, 0.12), at(-0.1, 0.04)], True), fill(dark))
    x, y = at(0.20, -0.115)
    _eye(c, x, y, 0.028 * s, look)
    flicker = 0.85 + 0.15 * noise(t * 3, look.seed)
    c.drawCircle(*lure, 0.42 * s, fill("#000000", shader=radial(lure, 0.42 * s, [ink(look.glow, 0.55 * flicker), ink(look.glow, 0)])))
    c.drawCircle(*lure, 0.032 * s, fill("#F4FFFB"))


def snailfish(c, s, t, look):
    at = _wave(t, -5.5, s, 0.34)
    base, dark, belly = _tones(look)
    c.drawPath(curve([at(0.20, -0.10), at(0.0, -0.135), at(-0.25, -0.09), at(-0.52, -0.012), at(-0.52, 0.012), at(-0.25, 0.09), at(0.0, 0.11)], True), fill(belly, 0.45))
    _body(c, at, [(0.47, -0.015), (0.40, -0.10), (0.24, -0.135), (0.06, -0.105), (-0.18, -0.045), (-0.48, -0.006)],
          [(0.45, 0.05), (0.36, 0.105), (0.18, 0.125), (0.02, 0.085), (-0.18, 0.035), (-0.48, 0.006)], look, s)
    for k in range(3):
        c.drawPath(curve([at(0.17, 0.045), at(0.06 - 0.02 * k, 0.12 + 0.03 * k + 0.02 * sin(4 * t + k)), at(-0.02 + 0.02 * k, 0.17 + 0.02 * k)]), line(belly, 0.014 * s, 0.8))
    x, y = at(0.36, -0.03)
    _eye(c, x, y, 0.017 * s, look, False)
    c.drawPath(curve([at(0.46, 0.035), at(0.41, 0.045), at(0.36, 0.036)]), line(dark, 0.008 * s))


def diver(c, s, t, look):
    base, dark, belly = _tones(look)
    suit = blend(look.shade, "#26364B", 0.35 + 0.65 * look.light)
    for k in (0, 1):
        a = 0.28 * sin(3.6 * t + k * pi)
        hip, knee = (-0.10 * s, 0.03 * s), ((-0.27) * s, (0.05 + 0.20 * a) * s)
        foot = (-0.43 * s, (0.06 + 0.55 * a) * s)
        c.drawPath(ribbon([hip, knee, foot], [0.075 * s, 0.055 * s, 0.035 * s]), fill(suit if k else blend(suit, "#000000", 0.3)))
        c.drawPath(polygon([(foot[0] + 0.02 * s, foot[1] - 0.02 * s), (foot[0] - 0.17 * s, foot[1] - 0.05 * s + a * 0.2 * s), (foot[0] - 0.16 * s, foot[1] + 0.05 * s + a * 0.2 * s), (foot[0] + 0.02 * s, foot[1] + 0.025 * s)]), fill(base))
    c.drawRoundRect(skia.Rect(-0.12 * s, -0.12 * s, 0.16 * s, -0.035 * s), 0.04 * s, 0.04 * s, fill(base))
    c.drawPath(ribbon([(-0.12 * s, 0.03 * s), (0.05 * s, 0.0), (0.19 * s, -0.01 * s)], [0.09 * s, 0.125 * s, 0.10 * s]), fill(suit))
    sway = 0.02 * sin(1.7 * t)
    c.drawPath(ribbon([(0.15 * s, 0.02 * s), (0.22 * s, 0.11 * s), (0.36 * s, (0.13 + sway) * s)], [0.05 * s, 0.042 * s, 0.035 * s]), fill(suit))
    c.drawCircle(0.27 * s, -0.035 * s, 0.075 * s, fill(suit))
    c.drawRoundRect(skia.Rect(0.27 * s, -0.075 * s, 0.355 * s, 0.0), 0.02 * s, 0.02 * s, fill(blend("#BFEFFF", look.shade, 0.4 * (1 - look.light))))
    c.drawPath(curve([(0.32 * s, 0.03 * s), (0.22 * s, 0.075 * s), (0.10 * s, -0.05 * s)]), line(dark, 0.014 * s))
    for k in range(6):
        v = (t * 0.55 + k / 6) % 1
        c.drawCircle((0.33 + 0.03 * sin(9 * v + k) - 0.05 * v) * s, (-0.10 - 0.9 * v) * s, (0.010 + 0.022 * v) * s, line("#FFFFFF", 0.006 * s, 0.7 * (1 - v)))


def submarine(c, s, t, look):
    base, dark, belly = _tones(look)
    steel = blend(look.shade, "#3A4658", 0.35 + 0.65 * look.light)
    c.save()
    c.translate(-0.43 * s, 0)
    spin = abs(cos(14 * t))
    c.drawOval(skia.Rect(-0.035 * s, -0.15 * s * spin, 0.0, 0.15 * s * spin), fill(steel))
    c.restore()
    c.drawPath(curve([(-0.45 * s, -0.05 * s), (-0.36 * s, -0.07 * s), (-0.36 * s, 0.07 * s), (-0.45 * s, 0.05 * s)], True), fill(steel))
    c.drawPath(polygon([(-0.30 * s, -0.10 * s), (-0.40 * s, -0.24 * s), (-0.33 * s, -0.24 * s), (-0.17 * s, -0.14 * s)]), fill(dark))
    c.drawRoundRect(skia.Rect(-0.08 * s, -0.30 * s, 0.12 * s, -0.12 * s), 0.04 * s, 0.04 * s, fill(dark))
    c.drawLine(0.02 * s, -0.29 * s, 0.02 * s, -0.36 * s, line(steel, 0.018 * s))
    hull = curve([(-0.40 * s, 0), (-0.28 * s, -0.15 * s), (0.0, -0.20 * s), (0.28 * s, -0.17 * s), (0.42 * s, 0), (0.28 * s, 0.17 * s), (0.0, 0.20 * s), (-0.28 * s, 0.15 * s)], True)
    c.drawPath(hull, fill("#000000", shader=linear((0, -0.2 * s), (0, 0.2 * s), [ink(belly), ink(base), ink(dark)], [0, 0.4, 1])))
    c.save()
    c.clipPath(hull, doAntiAlias=True)
    c.drawRect(skia.Rect(-0.5 * s, 0.045 * s, 0.5 * s, 0.075 * s), fill(steel, 0.8))
    c.drawPath(curve([(-0.24 * s, -0.13 * s), (0.0, -0.165 * s), (0.2 * s, -0.15 * s)]), line("#FFFFFF", 0.014 * s, 0.6))
    c.restore()
    for x, r in ((0.23, 0.095), (0.02, 0.05), (-0.13, 0.05)):
        c.drawCircle(x * s, -0.03 * s, r * s, fill(steel))
        c.drawCircle(x * s, -0.03 * s, 0.76 * r * s, fill("#000000", shader=radial((x * s, -0.05 * s), r * s, [ink("#FFF3C4"), ink("#F7C65B")])))
        c.drawPath(curve([((x - 0.45 * r) * s, -0.05 * s), ((x - 0.3 * r) * s, (-0.03 - 0.5 * r) * s), (x * s, (-0.03 - 0.58 * r) * s)]), line("#FFFFFF", 0.012 * s, 0.9))
    c.drawPath(ribbon([(0.18 * s, 0.17 * s), (0.28 * s, 0.24 * s), (0.36 * s, 0.22 * s)], [0.03 * s, 0.025 * s, 0.03 * s]), fill(steel))
    c.drawCircle(0.37 * s, 0.215 * s, 0.028 * s, fill("#FFFFFF"))


def ship(c, s, t, look):
    base, dark, belly = _tones(look)
    c.save()
    c.rotate(1.6 * sin(1.3 * t))
    white = blend(look.shade, "#F4F1E8", 0.3 + 0.7 * look.light)
    c.drawRect(skia.Rect(-0.24 * s, -0.20 * s, 0.10 * s, -0.09 * s), fill(white))
    c.drawRect(skia.Rect(-0.18 * s, -0.27 * s, 0.03 * s, -0.20 * s), fill(blend(white, dark, 0.12)))
    for k in range(5):
        c.drawCircle((-0.19 + 0.06 * k) * s, -0.145 * s, 0.013 * s, fill(dark))
    c.drawPath(polygon([(-0.15 * s, -0.27 * s), (-0.13 * s, -0.38 * s), (-0.05 * s, -0.38 * s), (-0.05 * s, -0.27 * s)]), fill(base))
    c.drawLine(0.22 * s, -0.10 * s, 0.22 * s, -0.36 * s, line(dark, 0.012 * s))
    c.drawLine(0.22 * s, -0.34 * s, 0.42 * s, -0.12 * s, line(dark, 0.006 * s))
    c.drawPath(polygon([(-0.44 * s, -0.10 * s), (0.50 * s, -0.12 * s), (0.36 * s, 0.10 * s), (-0.38 * s, 0.10 * s)]),
               fill("#000000", shader=linear((0, -0.12 * s), (0, 0.1 * s), [ink(belly), ink(base), ink(dark)], [0, 0.3, 1])))
    c.drawLine(-0.43 * s, -0.055 * s, 0.46 * s, -0.07 * s, line(white, 0.014 * s))
    c.restore()


def plane(c, s, t, look):
    base, dark, belly = _tones(look)
    red = blend(look.shade, "#E4572E", 0.3 + 0.7 * look.light)
    c.drawPath(polygon([(-0.40 * s, -0.04 * s), (-0.52 * s, -0.20 * s), (-0.43 * s, -0.20 * s), (-0.26 * s, -0.05 * s)]), fill(red))
    c.drawPath(polygon([(0.02 * s, -0.03 * s), (-0.10 * s, -0.14 * s), (-0.05 * s, -0.14 * s), (0.14 * s, -0.03 * s)]), fill(dark))
    c.drawPath(curve([(0.5 * s, 0.012 * s), (0.42 * s, -0.045 * s), (0.2 * s, -0.062 * s), (-0.25 * s, -0.055 * s), (-0.48 * s, -0.045 * s), (-0.25 * s, 0.045 * s), (0.25 * s, 0.055 * s), (0.44 * s, 0.045 * s)], True),
               fill("#000000", shader=linear((0, -0.06 * s), (0, 0.055 * s), [ink(belly), ink(base), ink(dark)], [0, 0.55, 1])))
    for k in range(11):
        c.drawCircle((-0.26 + 0.052 * k) * s, -0.017 * s, 0.0095 * s, fill("#28405E"))
    c.drawPath(polygon([(0.41 * s, -0.04 * s), (0.46 * s, -0.012 * s), (0.36 * s, -0.012 * s), (0.36 * s, -0.045 * s)]), fill("#28405E"))
    c.drawPath(polygon([(0.12 * s, 0.02 * s), (-0.20 * s, 0.19 * s), (-0.11 * s, 0.19 * s), (0.26 * s, 0.025 * s)]), fill(blend(base, dark, 0.35)))
    c.drawRoundRect(skia.Rect(-0.02 * s, 0.075 * s, 0.13 * s, 0.125 * s), 0.025 * s, 0.025 * s, fill(red))


def balloon(c, s, t, look):
    base, dark, belly = _tones(look)
    cream = blend(look.shade, "#FBE7C2", 0.3 + 0.7 * look.light)
    c.save()
    c.rotate(2.5 * sin(0.9 * t))
    shape = curve([(0, -0.62 * s), (0.36 * s, -0.48 * s), (0.44 * s, -0.16 * s), (0.24 * s, 0.16 * s), (0.08 * s, 0.32 * s), (-0.08 * s, 0.32 * s), (-0.24 * s, 0.16 * s), (-0.44 * s, -0.16 * s), (-0.36 * s, -0.48 * s)], True)
    c.drawPath(shape, fill(base))
    c.save()
    c.clipPath(shape, doAntiAlias=True)
    for a, b in ((-0.31, -0.12), (0.12, 0.31)):
        c.drawPath(curve([(0, -0.66 * s), (a * 1.1 * s, -0.25 * s), (a * 0.25 * s, 0.36 * s), (b * 0.25 * s, 0.36 * s), (b * 1.1 * s, -0.25 * s)], True), fill(cream))
    c.drawPaint(fill("#000000", shader=linear((-0.44 * s, 0), (0.44 * s, 0), [ink("#FFFFFF", 0.22), ink("#FFFFFF", 0), ink("#0A1020", 0.38)], [0, 0.4, 1])))
    c.restore()
    for x in (-0.07, 0.07):
        c.drawLine(x * s, 0.31 * s, x * 0.8 * s, 0.46 * s, line(dark, 0.008 * s))
    c.drawRoundRect(skia.Rect(-0.075 * s, 0.45 * s, 0.075 * s, 0.57 * s), 0.02 * s, 0.02 * s, fill(blend(look.shade, "#8A5A33", 0.3 + 0.7 * look.light)))
    c.restore()


def rocket(c, s, t, look):
    base, dark, belly = _tones(look)
    red = blend(look.shade, "#E4572E", 0.35 + 0.65 * look.light)
    flame = 0.30 + 0.05 * noise(t * 16, look.seed)
    for wide, long, color, a in ((0.11, 1.0, "#FF7A2E", 0.85), (0.065, 0.66, "#FFE28A", 1.0)):
        c.drawPath(curve([(-wide * s, 0.36 * s), (0, (0.36 + flame * long) * s), (wide * s, 0.36 * s)], True), fill(color, a, 0.01 * s))
    for k in (-1, 1):
        c.drawPath(polygon([(k * 0.10 * s, 0.14 * s), (k * 0.24 * s, 0.38 * s), (k * 0.10 * s, 0.33 * s)]), fill(red))
    c.drawPath(curve([(0, -0.55 * s), (0.105 * s, -0.33 * s), (0.125 * s, 0.0), (0.10 * s, 0.35 * s), (-0.10 * s, 0.35 * s), (-0.125 * s, 0.0), (-0.105 * s, -0.33 * s)], True),
               fill("#000000", shader=linear((-0.12 * s, 0), (0.12 * s, 0), [ink(belly), ink(base), ink(dark)], [0, 0.45, 1])))
    c.drawPath(curve([(0, -0.56 * s), (0.10 * s, -0.35 * s), (0, -0.33 * s), (-0.10 * s, -0.35 * s)], True), fill(red))
    c.drawCircle(0, -0.16 * s, 0.055 * s, fill(dark))
    c.drawCircle(0, -0.16 * s, 0.040 * s, fill("#8FD8FF"))


def satellite(c, s, t, look):
    base, dark, belly = _tones(look)
    c.save()
    c.rotate(-14 + 4 * sin(0.5 * t))
    for k in (-1, 1):
        panel = skia.Rect(min(k * 0.13, k * 0.5) * s, -0.10 * s, max(k * 0.13, k * 0.5) * s, 0.10 * s)
        c.drawLine(0, 0, k * 0.14 * s, 0, line(dark, 0.025 * s))
        c.drawRect(panel, fill("#000000", shader=linear((0, -0.1 * s), (0, 0.1 * s), [ink("#4F7FD0"), ink("#1E3F7E")])))
        for q in range(1, 4):
            c.drawLine(panel.left() + q * panel.width() / 4, panel.top(), panel.left() + q * panel.width() / 4, panel.bottom(), line(belly, 0.006 * s, 0.7))
        c.drawLine(panel.left(), 0, panel.right(), 0, line(belly, 0.006 * s, 0.7))
        c.drawRect(panel, line(belly, 0.008 * s))
    c.drawRoundRect(skia.Rect(-0.10 * s, -0.12 * s, 0.10 * s, 0.13 * s), 0.02 * s, 0.02 * s, fill("#000000", shader=linear((-0.1 * s, 0), (0.1 * s, 0), [ink("#F6D27A"), ink("#B9852F")])))
    c.drawPath(curve([(-0.09 * s, 0.20 * s), (0, 0.13 * s), (0.09 * s, 0.20 * s), (0, 0.235 * s)], True), fill(belly))
    c.restore()


def tower(c, s, t, look):
    """A steel lattice tower, foot at y = 0.5 and s tall."""
    base, dark, belly = _tones(look)

    def half(v):
        return (0.018 + 0.185 * (1 - v) ** 2.6) * s

    def y(v):
        return (0.5 - v) * s
    steps = [k / 14 for k in range(15)]
    for k in (-1, 1):
        c.drawPath(ribbon([(k * half(v), y(v)) for v in steps], [0.035 * s, 0.018 * s, 0.010 * s]), fill(base if k > 0 else belly))
    for a, b in zip(steps[2:], steps[3:]):
        for k in (-1, 1):
            c.drawLine(k * half(a), y(a), -k * half(b), y(b), line(base, 0.006 * s))
        c.drawLine(-half(b), y(b), half(b), y(b), line(dark, 0.005 * s))
    c.drawPath(curve([(-half(0.03) * 0.8, y(0.0)), (0, y(0.13)), (half(0.03) * 0.8, y(0.0))]), line(dark, 0.012 * s))
    for v, w in ((0.16, 1.18), (0.38, 1.4)):
        c.drawRect(skia.Rect(-half(v) * w, y(v) - 0.012 * s, half(v) * w, y(v) + 0.012 * s), fill(dark))
    c.drawLine(0, y(0.98), 0, y(1.08), line(belly, 0.007 * s))


def mountain(c, s, t, look):
    """Foot at y = 0.5 and s tall."""
    base, dark, belly = _tones(look)
    outline = [(-0.95, 0.5), (-0.70, 0.28), (-0.56, 0.20), (-0.40, -0.05), (-0.27, -0.12), (-0.10, -0.42), (0, -0.5),
               (0.10, -0.36), (0.21, -0.28), (0.34, -0.02), (0.52, 0.10), (0.70, 0.33), (1.0, 0.5)]
    c.drawPath(polygon([(x * s, y * s) for x, y in outline]), fill("#000000", shader=linear((0, -0.5 * s), (0, 0.5 * s), [ink(base), ink(dark)])))
    c.drawPath(polygon([(x * s, y * s) for x, y in outline[6:] + [(0.30, 0.5), (0.16, 0.12), (0.07, 0.02), (0.09, -0.2)]]), fill("#0A1428", 0.28))
    snow = [(-0.27, -0.12), (-0.10, -0.42), (0, -0.5), (0.10, -0.36), (0.21, -0.28), (0.15, -0.20), (0.09, -0.25), (0.03, -0.12), (-0.05, -0.22), (-0.13, -0.06), (-0.18, -0.13)]
    c.drawPath(polygon([(x * s, y * s) for x, y in snow]), fill(blend(look.shade, "#FFFFFF", 0.35 + 0.6 * look.light)))


def fossil(c, s, t, look):
    base, dark, _ = _tones(look)
    points = [((0.055 + 0.026 * a) * cos(a) * s * 0.9, (0.055 + 0.026 * a) * sin(a) * s * 0.9) for a in [k * 0.22 for k in range(74)]]
    c.drawPath(ribbon(points, [0.035 * s, 0.09 * s, 0.17 * s]), fill(base))
    c.drawPath(curve(points[::3]), line(dark, 0.012 * s, 0.55))
    for k in range(8, 74, 3):
        x, y = points[k]
        r = math.hypot(x, y) or 1
        w = (0.02 + 0.055 * k / 74) * s
        c.drawLine(x - x / r * w, y - y / r * w, x + x / r * w, y + y / r * w, line(dark, 0.010 * s, 0.6))


def drill(c, s, t, look):
    """Points down."""
    base, dark, belly = _tones(look)
    steel = blend(look.shade, "#AEBBC9", 0.35 + 0.65 * look.light)
    c.save()
    c.translate(0.006 * s * noise(t * 23, 1), 0)
    c.drawRoundRect(skia.Rect(-0.19 * s, -0.42 * s, 0.19 * s, 0.05 * s), 0.07 * s, 0.07 * s, fill("#000000", shader=linear((-0.19 * s, 0), (0.19 * s, 0), [ink(belly), ink(base), ink(dark)], [0, 0.4, 1])))
    c.drawCircle(0, -0.20 * s, 0.085 * s, fill(dark))
    c.drawCircle(0, -0.20 * s, 0.062 * s, fill("#FFF0B8"))
    c.drawRect(skia.Rect(-0.22 * s, 0.03 * s, 0.22 * s, 0.09 * s), fill(dark))
    cone = polygon([(-0.21 * s, 0.09 * s), (0.21 * s, 0.09 * s), (0.02 * s, 0.52 * s), (-0.02 * s, 0.52 * s)])
    c.drawPath(cone, fill("#000000", shader=linear((-0.2 * s, 0), (0.2 * s, 0), [ink("#FFFFFF"), ink(steel), ink("#46515F")], [0, 0.4, 1])))
    c.save()
    c.clipPath(cone, doAntiAlias=True)
    for k in range(-2, 9):
        y = (0.05 + ((k + 3 * t) % 9) * 0.065) * s
        c.drawPath(ribbon([(-0.24 * s, y), (0, y + 0.05 * s), (0.24 * s, y + 0.045 * s)], [0.022 * s, 0.03 * s, 0.022 * s]), fill("#3B4552", 0.75))
    c.restore()
    c.restore()


DRAW = {
    "whale": whale, "shark": shark, "school": school, "turtle": turtle,
    "jellyfish": jellyfish, "squid": squid, "anglerfish": anglerfish,
    "snailfish": snailfish, "diver": diver, "submarine": submarine, "ship": ship,
    "plane": plane, "balloon": balloon, "rocket": rocket, "satellite": satellite,
    "tower": tower, "mountain": mountain, "fossil": fossil, "drill": drill,
}
# Half height as a fraction of size, for placing a leader line on the body.
HALF = {"whale": 0.10, "shark": 0.08, "school": 0.15, "anglerfish": 0.2, "submarine": 0.2}
SWIMS = {"whale", "shark", "school", "turtle", "jellyfish", "squid", "anglerfish", "snailfish", "diver"}
FLIES = {"plane", "balloon", "satellite", "rocket"}
STANDS = {"tower", "mountain"}


def draw(canvas, kind, size, t, look):
    canvas.save()
    DRAW[kind](canvas, size, t, look)
    canvas.restore()
