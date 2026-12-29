"""Draws the cross-section: layers, light, rock, life, callouts and a probe."""

from __future__ import annotations

import math
from bisect import bisect_right
from math import sin

import numpy as np
import skia

from app.creative.kits.infographic import Params, view
from app.creative.motion2d import creatures
from app.creative.motion2d.canvas import (
    blend, clamp, curve, fill, finish, ink, line, linear, mix, noise, number, out_back,
    out_cubic, polygon, radial, smooth, surface, text, width, wrap,
)

HORIZON = 0.40  # where the camera's value sits, clear of the captions
NIGHT = "#020A1C"
# Half height of each vehicle as a fraction of the frame, for keeping text clear.
TALL = {"submarine": 0.028, "diver": 0.028, "drill": 0.06, "balloon": 0.08, "rocket": 0.085}


def _hash(k, seed):
    return noise(k + 0.5, seed) * 0.5 + 0.5


class Scene:
    def __init__(self, ctx):
        self.p = Params.model_validate(ctx["params"])
        self.seed, self.fps, self.frames = ctx["seed"], ctx["fps"], ctx["frames"]
        self.w = ctx["width"] * ctx["scale"] // 100
        self.h = ctx["height"] * ctx["scale"] // 100
        self.u = min(self.w, self.h) / 1080
        self.sign = 1 if self.p.direction == "down" else -1
        self.path = [view(self.p, f / self.fps) for f in range(self.frames)]
        self.items = [i for i in self.p.items if i.kind != "line"]
        self.marks = [i for i in self.p.items if i.kind == "line"]
        # The span at which each item is met; wider views count as an overview.
        self.met = {
            id(i): min(self.path, key=lambda q: abs(q[0] - i.value - (i.extent or 0) / 2) / q[1])[1] for i in self.p.items
        }
        self.usual = sorted(s for _, s in self.path)[len(self.path) // 2]
        self.enter = {id(i): self._first_seen(i) for i in self.p.items}

    # Axis

    def y(self, value, cam):
        """Screen height of a value."""
        return self.h * HORIZON + (value - cam[0]) * self.sign * self.h / cam[1]

    def value(self, y, cam):
        return cam[0] + (y / self.h - HORIZON) * self.sign * cam[1]

    def _first_seen(self, item):
        """When the item comes far enough into the frame to be introduced."""
        for f, cam in enumerate(self.path):
            spot = self.y(self._anchor(item), cam) / self.h
            if 0.06 < spot < 0.70 and self._size(item, cam) > 0.03 * self.w:
                return f / self.fps
        return 1e9

    def _anchor(self, item):
        """The value that decides when an item is introduced."""
        return item.value + 0.8 * item.extent if item.extent and self.sign < 0 else item.value

    def _size(self, item, cam):
        if item.extent and item.kind in creatures.STANDS:
            return item.extent * self.h / cam[1]
        # Shrink gently when the camera pulls back, so the overview stays legible.
        return item.size * self.w * clamp((self.met[id(item)] * 1.3 / cam[1]) ** 0.36, 0.30, 1.0)

    def overview(self, cam):
        """1 when the camera has pulled far back from its usual distance."""
        return smooth(cam[1] / self.usual, 2.5, 6)

    # Light

    def darkness(self, value):
        """0 in daylight, 1 where none is left. Light falls off exponentially."""
        if self.p.dark_at is None:
            return 0.0
        depth = clamp(value / self.p.dark_at if self.p.dark_at else 1.0, 0, 1.3)
        return clamp((1 - math.exp(-3.2 * depth)) / (1 - math.exp(-3.2)))

    def color(self, value, cam):
        """Layer colour with soft joins and the light that reaches the depth."""
        layers = self.p.layers
        k = 0
        for k, layer in enumerate(layers):
            if value < layer.end:
                break
        layer = layers[k]
        out = blend(layer.color, layer.color, 0)
        soft = 0.10 * cam[1]
        if layer.kind in ("water", "air", "space"):
            # Fluids shade into each other, solids meet at an edge.
            for other, edge in ((k - 1, layer.start), (k + 1, layer.end)):
                if 0 <= other < len(layers) and layers[other].kind == layer.kind or (
                    0 <= other < len(layers) and {layers[other].kind, layer.kind} == {"air", "space"}
                ):
                    near = min(soft, (layer.end - layer.start) / 2)
                    f = 0.5 * (1 - smooth(abs(value - edge), 0, near))
                    out = blend(out, layers[other].color, f)
        return blend(out, NIGHT, 0.76 * self.darkness(value))

    def lamp(self, cam, t):
        """x, y, strength of the light the probe carries."""
        if self.p.probe == "none":
            return None
        x = (self.p.probe_x + 0.012 * noise(t * 0.4, self.seed + 5)) * self.w
        y = self.h * (HORIZON - 0.02) + 0.006 * self.h * sin(t * 1.4)
        return x, y, smooth(self.darkness(cam[0]), 0.25, 0.8) * (1 - self.overview(cam))

    def lit(self, x, y, value, cam, t):
        """Share of its own colour an object shows at a place."""
        day = 1 - self.darkness(value)
        lamp = self.lamp(cam, t)
        if not lamp:
            return clamp(max(day, 0.42))
        d = math.hypot(x - lamp[0], (y - lamp[1]) * 0.9) / (0.62 * self.w)
        return clamp(max(day, 0.5 * self.overview(cam), 0.16 + 0.9 * lamp[2] * math.exp(-1.1 * d * d)))

    # Scenery

    def backdrop(self, c, cam):
        edges = [e for _, a, b in self.bands(cam) for e in (a, b) if 1 < e < self.h - 1]
        # Two stops at every edge keep solid layers crisp.
        ys = sorted([*np.linspace(0, self.h, 41), *(e + d for e in edges for d in (-0.6, 0.6))])
        c.drawPaint(fill("#000000", shader=linear(
            (0, 0), (0, self.h), [ink(self.color(self.value(y, cam), cam)) for y in ys],
            [float(y / self.h) for y in ys])))

    def bands(self, cam):
        """Visible layers as (layer, top, bottom) on screen."""
        for layer in self.p.layers:
            a, b = sorted((self.y(layer.start, cam), self.y(layer.end, cam)))
            if b > 0 and a < self.h:
                yield layer, a, b

    def textures(self, c, cam, t):
        for index, (layer, top, bottom) in enumerate(self.bands(cam)):
            c.save()
            c.clipRect(skia.Rect(0, top, self.w, bottom))
            if layer.kind in ("soil", "rock", "ice", "magma"):
                self.solid(c, layer, top, bottom, cam, t, index)
            elif layer.kind == "space":
                self.stars(c, cam, t, top, bottom)
            elif layer.kind == "air":
                self.clouds(c, layer, cam, t)
            c.restore()

    def scatter(self, cam, cell_px, seed, columns, top, bottom):
        """Points fixed to the axis at any zoom. Yields x, y, alpha, randoms.

        Two grids an octave apart crossfade, so details neither swell nor pop.
        """
        px = self.h / cam[1]
        level = math.log2(cell_px / px)
        low = math.floor(level)
        for lev, alpha in ((low, 1 - smooth(level - low)), (low + 1, smooth(level - low))):
            if alpha < 0.02:
                continue
            cell = 2.0**lev
            a, b = sorted((self.value(top, cam), self.value(bottom, cam)))
            for row in range(math.floor(a / cell) - 1, math.ceil(b / cell) + 1):
                for col in range(columns):
                    k = (row * 92821 + col * 389 + lev * 7919) % 1000003
                    r = [_hash(k * 5 + q, seed) for q in range(5)]
                    yield ((col + r[0]) / columns * self.w,
                           self.y((row + r[1]) * cell, cam), alpha, r)

    def solid(self, c, layer, top, bottom, cam, t, index):
        top, bottom = max(top, -60), min(bottom, self.h + 60)
        u, seed = self.u, self.seed + 31 * index
        middle = blend(layer.color, NIGHT, 0.88 * self.darkness(cam[0]))
        light, dark = blend(middle, "#FFFFFF", 0.20), blend(middle, "#000000", 0.32)
        if layer.kind == "magma":
            hot = blend(middle, "#FFD36B", 0.65)
            for x, y, alpha, r in self.scatter(cam, 230 * u, seed, 3, top, bottom):
                sway = 60 * u * noise(t * 0.4 + r[2] * 9, seed)
                c.drawPath(curve([(x - 260 * u * r[3], y + 20 * u), (x + sway, y - 40 * u * r[2]), (x + 260 * u * r[4], y + 26 * u)]),
                           line(hot, (12 + 46 * r[2]) * u, 0.42 * alpha, 17 * u))
            return
        # Bedding planes, then stones caught between them.
        for x, y, alpha, r in self.scatter(cam, 120 * u, seed, 1, top, bottom):
            shape = [(q * self.w / 8, y + 16 * u * noise(q * 0.55 + r[2] * 40, seed + 2)) for q in range(-1, 10)]
            c.drawPath(curve(shape), line(dark if r[3] > 0.4 else light, (2 + 7 * r[4]) * u, 0.42 * alpha))
        for x, y, alpha, r in self.scatter(cam, 88 * u, seed + 9, 9, top, bottom):
            if r[2] < 0.45:
                continue
            s = (5 + 22 * r[3] ** 2) * u
            if layer.kind == "ice":
                c.drawCircle(x, y, s * 0.4, line("#FFFFFF", 2 * u, 0.4 * alpha))
                continue
            stone = curve([(x - s, y + 0.1 * s), (x - 0.4 * s, y - 0.6 * s), (x + 0.6 * s, y - 0.5 * s), (x + s, y + 0.15 * s), (x + 0.2 * s, y + 0.55 * s)], True)
            c.drawPath(stone, fill(light if r[4] > 0.5 else dark, (0.55 if layer.kind == "soil" else 0.4) * alpha))

    def stars(self, c, cam, t, top, bottom):
        # Practically at infinity: they drift with the altitude, not the scale.
        shift = 0.02 * math.log1p(abs(cam[0])) * self.h
        for k in range(150):
            r = [_hash(k * 4 + q, self.seed + 60) for q in range(4)]
            y = (r[1] * 1.1 * self.h + shift) % (1.1 * self.h)
            fade = smooth(y, bottom, bottom - 0.4 * self.h) if bottom < 1.4 * self.h else 1
            glint = 0.65 + 0.35 * sin(t * (1 + 2 * r[3]) + 7 * r[2])
            c.drawCircle(r[0] * self.w, y, (0.9 + 2.1 * r[2] ** 3) * self.u, fill("#FFFFFF", 0.9 * fade * glint))

    def clouds(self, c, layer, cam, t):
        u = self.u
        for x, y, alpha, r in self.scatter(cam, 460 * u, self.seed + 70, 2, -200 * u, self.h + 200 * u):
            value = self.value(y, cam)
            thin = 1 - clamp((value - layer.start) / (layer.end - layer.start))
            if r[2] < 0.25 or value < 0:
                continue
            x = (x + 26 * u * t * (0.4 + r[3])) % (1.4 * self.w) - 0.2 * self.w
            s = (90 + 130 * r[4]) * u
            cloud = skia.Path()
            for q in range(6):
                v = (q - 2.5) / 2.5
                rad = s * (0.42 - 0.24 * abs(v) + 0.14 * r[(q + 2) % 5])
                cloud.addCircle(x + v * s * 1.1, y - rad * 0.6, rad)
            c.save()
            c.clipRect(skia.Rect(-self.w, -self.h, 2 * self.w, y))
            c.drawPath(cloud, fill("#000000", shader=linear(
                (0, y - 0.8 * s), (0, y), [ink("#FFFFFF", 0.8 * alpha * thin), ink("#FFFFFF", 0.10 * alpha * thin)])))
            c.restore()

    def rays(self, c, cam, t):
        """Shafts of sunlight below a water surface."""
        water = next((b for b in self.p.layers if b.kind == "water"), None)
        if not water or self.sign < 0:
            return
        day = 1 - self.darkness(cam[0])
        if day < 0.03:
            return
        top = max(self.y(water.start, cam), -20.0)
        if top > self.h:
            return
        c.save()
        c.clipRect(skia.Rect(0, top, self.w, self.h))
        for k in range(9):
            r = [_hash(k * 3 + q, self.seed + 80) for q in range(3)]
            x = ((k + r[0]) / 7 - 0.05) * self.w + 45 * self.u * noise(t * 0.22 + k, self.seed + 81)
            wide = (40 + 120 * r[1]) * self.u
            strength = 0.20 * day * (0.45 + 0.55 * (noise(t * 0.5 + 3 * k, self.seed + 82) * 0.5 + 0.5))
            reach = self.h * (0.75 + 0.4 * r[2])
            shaft = polygon([(x, top - 9), (x + wide * 0.5, top - 9), (x - 0.24 * reach + wide * 1.4, top + reach), (x - 0.24 * reach - wide * 0.4, top + reach)])
            c.drawPath(shaft, fill("#E6FFFB", 1, 14 * self.u, linear((0, top), (0, top + reach), [ink("#E6FFFB", strength), ink("#E6FFFB", 0)])))
        c.restore()

    def edge(self, value, wall, cam, side):
        """Rock outline in pixels from its side of the frame."""
        points = wall
        i = bisect_right([v for v, _ in points], value)
        if i == 0:
            base = points[0][1]
        elif i == len(points):
            base = points[-1][1]
        else:
            (a, p), (b, q) = points[i - 1], points[i]
            base = mix(p, q, smooth(value, a, b))
        rough, span = 0.0, cam[1]
        level = math.log2(span)
        for lev in range(math.floor(level) - 6, math.floor(level) + 1):
            size = 2.0**lev
            # Each octave fades in and out with the zoom.
            share = smooth(level - lev, 0, 1.5) * smooth(level - lev, 6, 4.5)
            n = noise(value / size, self.seed + 90 + side + lev % 97)
            rough += share * n * size / span * 0.55
        rough = 0.13 * math.tanh(rough / 0.13)
        if self.p.probe not in ("none", "drill"):
            # The vehicle never drives through rock: the shaft stays open as far
            # as it travels, and may close below that.
            deepest, span_there = max(self.path, key=lambda q: q[0])
            room = (self.p.probe_x if side == 0 else 1 - self.p.probe_x) - 0.175
            room += 6 * max(0.0, (value - deepest) / span_there - 0.04)
            base = room - 0.03 * math.log1p(math.exp(clamp((room - base) / 0.03, -30, 30)))
            rough = min(rough, 0.35 * rough)
        return (base + rough * smooth(base, 0, 0.08)) * self.w - 80 * self.u * (1 - smooth(base, 0, 0.03))

    def walls(self, c, cam, t):
        for side, wall in ((0, self.p.left_wall), (1, self.p.right_wall)):
            if not wall:
                continue
            ys = np.linspace(-20, self.h + 20, 170)
            # A second, hazier ridge behind gives the gap depth.
            for deep in (1, 0):
                cam2 = (cam[0] * (0.86 if deep else 1), cam[1])
                out = []
                for y in ys:
                    value = self.value(float(y), cam)
                    if deep:
                        near = self.edge(value, wall, cam, side)
                        reach = near * 0.55 + smooth(near / self.w, -0.06, 0.08) * (
                            0.17 + 0.07 * noise((value - cam[0] + cam2[0]) / cam[1] * 5.0, self.seed + 95 + side)) * self.w
                    else:
                        reach = self.edge(value, wall, cam, side)
                    out.append((reach if side == 0 else self.w - reach, float(y)))
                far = -60 if side == 0 else self.w + 60
                shape = polygon([(far, -20), *out, (far, self.h + 20)])
                stops = []
                for y in np.linspace(0, self.h, 9):
                    value = self.value(float(y), cam)
                    water = self.color(value, cam)
                    rock = blend(self.p.palette.wall, "#01050F", 0.72 * self.darkness(value))
                    stops.append(ink(blend(rock, water, 0.62 if deep else 0.12)))
                c.drawPath(shape, fill("#000000", shader=linear((0, 0), (0, self.h), stops)))
                if deep:
                    continue
                c.save()
                c.clipPath(shape, doAntiAlias=True)
                lamp = self.lamp(cam, t)
                if lamp and lamp[2] > 0.02:
                    near = blend(self.p.palette.wall, self.p.palette.lamp, 0.30)
                    c.drawPaint(fill("#000000", shader=radial(
                        (lamp[0], lamp[1] + 0.05 * self.h), 0.75 * self.w,
                        [ink(near, 0.85 * lamp[2]), ink(near, 0.35 * lamp[2]), ink(near, 0)], [0, 0.5, 1])))
                glow = blend(self.p.palette.wall, self.color(cam[0], cam), 0.35)
                for x, y, alpha, r in self.scatter(cam, 74 * self.u, self.seed + 97 + side, 7, -40, self.h + 40):
                    s = (16 + 46 * r[2]) * self.u
                    slope = (0.1 + 0.5 * r[0]) * (1 if side else -1)
                    c.drawLine(x, y, x + s, y + slope * s, line(blend(glow, "#FFFFFF" if r[3] > 0.5 else NIGHT, 0.22), (1.5 + 3 * r[4]) * self.u, 0.40 * alpha))
                c.restore()
                # No edge below the point where the two sides meet.
                other = self.p.left_wall if side else self.p.right_wall
                rim = [
                    q for q in out
                    if -20 < q[0] < self.w + 20 and not (
                        other and self._closed(self.value(q[1], cam), wall, other, cam, side)
                    )
                ]
                if len(rim) > 3:
                    if lamp and lamp[2] > 0.02:
                        tone = [ink(self.p.palette.lamp, 0.75 * lamp[2] + 0.1), ink(self.p.palette.lamp, 0.0)]
                        self._stroke(c, rim, radial((lamp[0], lamp[1] + 0.05 * self.h), 0.72 * self.w, tone), 5 * self.u)
                    day = 1 - self.darkness(cam[0])
                    if day > 0.05:
                        c.drawPath(polygon(rim, False), line(blend(self.color(cam[0], cam), "#FFFFFF", 0.45), 4 * self.u, 0.6 * day))

    def _closed(self, value, wall, other, cam, side):
        return self.edge(value, wall, cam, side) + self.edge(value, other, cam, 1 - side) >= self.w

    @staticmethod
    def _stroke(c, points, shader, thickness):
        paint = line("#FFFFFF", thickness)
        paint.setShader(shader)
        c.drawPath(polygon(points, False), paint)

    def water_surface(self, c, cam, t, front):
        for a, b in zip(self.p.layers, self.p.layers[1:]):
            if a.kind == "air" and b.kind == "water" or a.kind == "water" and b.kind == "air":
                y = self.y(b.start, cam)
                if not -80 < y < self.h + 80:
                    continue
                size = clamp(60 / max(cam[1], 1e-6) * self.h / 200, 0.25, 1)
                shift = 0 if front else 22 * self.u
                top = [(x, y + (9 * sin(x / self.w * 17 + 1.9 * t + (0 if front else 2)) + 5 * sin(x / self.w * 41 - 2.6 * t)) * self.u * (0.4 + size) - shift)
                       for x in np.linspace(-10, self.w + 10, 70)]
                water = b if b.kind == "water" else a
                if front:
                    depth = 0.10 * self.h
                    shape = polygon(top + [(self.w + 10, y + depth), (-10, y + depth)])
                    c.drawPath(shape, fill("#000000", shader=linear((0, y - 12), (0, y + depth), [ink(blend(water.color, "#FFFFFF", 0.42), 0.85), ink(water.color, 0)])))
                    c.drawPath(polygon(top, False), line("#FFFFFF", 5 * self.u, 0.85))
                else:
                    c.drawPath(polygon(top + [(self.w + 10, y + 2 * self.u), (-10, y + 2 * self.u)]), fill(blend(water.color, "#FFFFFF", 0.25)))

    def boundaries(self, c, cam, boxes):
        """Layer names on their upper edge, with a line that finds its way across."""
        u = self.u
        taken = []
        for layer in self.p.layers:
            y = self.y(layer.start, cam)
            tall = (layer.end - layer.start) * self.h / cam[1]
            if not layer.name or tall < 90 * u:
                continue
            show = smooth(tall, 90 * u, 170 * u)
            # The name waits near the top while its layer fills the frame.
            low, high = (y, y + tall) if self.sign > 0 else (y - tall, y)
            if high < 0 or low > self.h:
                continue
            solid = layer.kind in ("soil", "rock", "ice", "magma")
            if 0 < y < self.h and layer is not self.p.layers[0]:
                pts = [(x, y + 7 * u * noise(x / self.w * 5, self.seed + 33) * (2.2 if solid else 1)) for x in np.linspace(-10, self.w + 10, 40)]
                c.drawPath(polygon(pts, False), line("#FFFFFF", (4 if solid else 2) * u, 0.45 * show))
            size = 30 * u
            place = y + 48 * u if self.sign > 0 else y - 26 * u
            if not 0.03 * self.h < place < 0.96 * self.h or any(abs(place - q) < 60 * u for q in taken):
                continue
            taken.append(place)
            name = layer.name.upper()
            x = self.w * (0.15 if self.p.ruler else 0.06)
            spread = 2.6 * u
            # Give way to callouts and to the vehicle.
            for a, b, column, alpha in boxes:
                if column < 0.5 * self.w:
                    show *= 1 - alpha * (1 - smooth(max(a - place, place - size - b), 0, 24 * u))
            if self.p.probe != "none":
                reach = TALL[self.p.probe] * self.h
                hub = self.y(cam[0], cam)
                show *= smooth(max(hub - reach - place, place - size - hub - reach), 0, 24 * u)
            if show < 0.02:
                continue
            for ch in name:
                text(c, ch, x, place, size, line(blend(layer.color, NIGHT, 0.7), 5 * u, 0.55 * show), "Medium")
                text(c, ch, x, place, size, fill(self.p.palette.text, 0.88 * show), "Medium")
                x += width(ch, size, "Medium") + spread

    def ruler(self, c, cam):
        if not self.p.ruler:
            return
        u, x = self.u, 0.045 * self.w
        px = self.h / cam[1]
        c.drawLine(x, 0, x, self.h, line("#FFFFFF", 2 * u, 0.28))
        start = math.floor(math.log10(90 * u / px))
        a, b = sorted((self.value(0, cam), self.value(self.h, cam)))
        seen = {}
        for power in range(start + 2, start - 1, -1):
            for lead in (5, 2, 1):
                step = lead * 10.0**power
                gap = step * px
                alpha = smooth(gap, 120 * u, 230 * u)
                minor = smooth(gap, 26 * u, 60 * u)
                if minor <= 0 or gap > 4 * self.h:
                    continue
                if (b - a) / step > 160:
                    continue
                for k in range(math.ceil(a / step), math.floor(b / step) + 1):
                    key = round(k * step, 6)
                    old = seen.get(key, (0, 0))
                    seen[key] = (max(old[0], alpha), max(old[1], minor))
        low, high = self.p.layers[0].start, self.p.layers[-1].end
        for value, (alpha, minor) in seen.items():
            y = self.y(value, cam)
            edge = smooth(y, 0, 60 * u) * smooth(self.h - y, 0, 60 * u)
            if value < low or value > high:
                continue
            c.drawLine(x, y, x + (12 + 14 * alpha) * u, y, line("#FFFFFF", 2.4 * u, (0.35 * minor + 0.4 * alpha) * edge))
            if alpha > 0.03 and value >= 0:
                decimals = 0 if abs(value - round(value)) < 1e-6 else 1
                text(c, number(value, decimals, self.p.language), x + 34 * u, y + 9 * u, 26 * u, fill("#FFFFFF", 0.66 * alpha * edge), "Medium")
        y = self.h * HORIZON
        c.drawPath(polygon([(x - 2 * u, y), (x - 22 * u, y - 13 * u), (x - 22 * u, y + 13 * u)]), fill(self.p.palette.accent))

    def particles(self, c, cam, frame, t, near):
        """Drifting snow in water, dust in air. Fast travel turns it to streaks."""
        amount = self.p.particles
        kind = next((layer.kind for layer in self.p.layers if cam[0] < layer.end), "water")
        if not amount or kind not in ("water", "air"):
            return
        i = min(frame, self.frames - 1)
        j = max(i - 1, 0)
        # Bounded, or a dive of kilometres would strobe.
        speed = (self.path[i][0] - self.path[j][0]) / self.path[i][1] * self.h * self.sign if i else 0.0
        fast = 90 * self.u * math.tanh(speed / (90 * self.u))
        run = sum(
            90 * self.u * math.tanh((q[0] - p[0]) / q[1] * self.h * self.sign / (90 * self.u))
            for p, q in zip(self.path[:i], self.path[1:i + 1])
        )
        dark = self.darkness(cam[0])
        count = int((26 if near else 110) * amount)
        lamp = self.lamp(cam, t)
        for k in range(count):
            r = [_hash(k * 5 + q, self.seed + (120 if near else 121)) for q in range(5)]
            depth = (1.3 + 0.8 * r[2]) if near else (0.25 + 0.75 * r[2])
            x = (r[0] + 0.016 * noise(t * 0.35 + k, self.seed + 122)) * self.w
            y = (r[1] * 1.2 * self.h - run * depth + 9 * self.u * t * depth) % (1.2 * self.h) - 0.1 * self.h
            size = (0.9 + 2.0 * r[3]) * depth * self.u * (2.0 if near else 1)
            a = (0.16 if near else 0.5) * (0.35 + 0.65 * r[4])
            if lamp:
                d = math.hypot(x - lamp[0], y - lamp[1] - 0.08 * self.h) / (0.5 * self.w)
                a *= mix(1, 0.35 + 1.6 * math.exp(-1.6 * d * d), dark)
            blur = 2.6 * self.u if near else 0
            streak = abs(fast) * depth * 0.6
            if streak > size * 2:
                c.drawLine(x, y - streak / 2, x, y + streak / 2, line("#E8FBFF", size * 1.3, a * 0.55, blur))
            else:
                c.drawCircle(x, y, size, fill("#E8FBFF", a, blur))

    # Subjects

    def light(self, c, cam, t):
        lamp = self.lamp(cam, t)
        if not lamp or lamp[2] < 0.02:
            return
        x, y, power = lamp
        tone = self.p.palette.lamp
        c.drawPaint(fill("#000000", shader=radial((x, y + 0.03 * self.h), 0.70 * self.w, [ink(tone, 0.30 * power), ink(tone, 0.10 * power), ink(tone, 0)], [0, 0.45, 1])))
        size = 0.2 * self.w
        ax, ay = x + 0.40 * size, y + 0.22 * size
        if self.p.probe not in ("submarine", "diver"):
            return
        sway = 0.06 * sin(t * 0.7)
        for spread, a in ((0.42, 0.13), (0.26, 0.17)):
            reach = 0.95 * self.w
            aim = 0.62 + sway
            cone = polygon([(ax, ay), (ax + reach * math.cos(aim - spread), ay + reach * math.sin(aim - spread)),
                            (ax + reach * math.cos(aim), ay + reach * 1.04 * math.sin(aim)),
                            (ax + reach * math.cos(aim + spread), ay + reach * math.sin(aim + spread))])
            c.drawPath(cone, fill(tone, 1, 20 * self.u, radial((ax, ay), reach, [ink(tone, a * 2.2 * power), ink(tone, a * power), ink(tone, 0)], [0, 0.35, 1])))

    def probe(self, c, cam, t):
        lamp = self.lamp(cam, t)
        if not lamp:
            return
        x, y, _ = lamp
        kind = self.p.probe
        i = min(int(t * self.fps), self.frames - 1)
        now, old = self.path[i][0], self.path[max(i - 3, 0)][0]
        speed = (now - old) / cam[1] * self.h / self.u * self.sign
        size = {"drill": 0.23, "balloon": 0.24, "rocket": 0.26}.get(kind, 0.21) * self.w
        size *= 1 - 0.55 * self.overview(cam)
        if kind == "drill":
            top = max(-10, self.y(0, cam))
            if top < y:
                c.drawRect(skia.Rect(x - 0.24 * size, top, x + 0.24 * size, y), fill("#0A0C12", 0.86))
        c.save()
        c.translate(x, y)
        if kind in ("submarine", "diver"):
            # Nose down on the way, level when it stops.
            c.rotate(clamp(speed * 0.10, -9, 24 if kind == "submarine" else 50) + 1.5 * sin(t * 1.1))
        creatures.draw(c, kind, size, t, creatures.Look(
            creatures.COLORS[kind], self.color(cam[0], cam), 0.95, dark=self.darkness(cam[0]), seed=self.seed))
        c.restore()

    def place(self, item, cam, t):
        """Screen position and size, with an entrance that has a cause."""
        size = self._size(item, cam)
        y = self.y(item.value, cam)
        x = item.x * self.w
        since = t - self.enter[id(item)]
        if item.kind in creatures.SWIMS or item.kind in creatures.FLIES:
            ease = 1 - out_cubic((since + 0.25) / 1.5)
            facing = self.facing(item)
            x -= facing * ease * 0.42 * self.w
            x += facing * 5 * self.u * clamp(since, 0, 8) + 9 * self.u * noise(t * 0.3, self.seed + int(item.x * 999))
            y += 7 * self.u * sin(t * 0.9 + item.x * 20)
        return x, y, size

    @staticmethod
    def facing(item):
        """Look towards the middle, where the callout and probe are."""
        return -1 if item.x > 0.5 else 1

    def subject(self, c, item, cam, t):
        x, y, size = self.place(item, cam, t)
        if item.kind == "point" or not -size * 1.6 < y < self.h + size * 1.6:
            return
        if item.kind == "ship":
            y -= 0.03 * size
        elif item.kind in creatures.STANDS or item.extent:
            y -= size / 2 * (1 if self.sign < 0 else -1) if item.extent else size / 2
        light = self.lit(x, y, item.value, cam, t)
        # A landmark far larger than the frame would only be a grey wall.
        seen = 1 - smooth(size, 1.6 * self.h, 3.2 * self.h) if item.extent else 1.0
        if seen <= 0:
            return
        c.saveLayerAlpha(None, round(255 * seen)) if seen < 1 else c.save()
        c.translate(x, y)
        if item.kind not in creatures.STANDS and item.kind not in ("rocket", "balloon", "drill"):
            c.scale(self.facing(item), 1)
        creatures.draw(c, item.kind, size, t + item.x * 7, creatures.Look(
            item.color or creatures.COLORS[item.kind], self.color(item.value, cam), light,
            dark=self.darkness(item.value), seed=self.seed + int(item.value) % 997))
        c.restore()

    def mark(self, c, item, cam, t):
        y = self.y(item.value, cam)
        since = t - self.enter[id(item)]
        if since < 0 or not -40 < y < self.h + 40:
            return
        u = self.u
        reach = out_cubic(since / 0.7) * self.w
        paint = line(self.p.palette.accent, 4 * u, 0.95)
        paint.setPathEffect(skia.DashPathEffect.Make([16 * u, 13 * u], 0))
        c.drawPath(polygon([(0.045 * self.w, y), (reach, y)], False), paint)
        a = smooth(since, 0.25, 0.6)
        size = 38 * u
        title = item.label
        if item.show_value:
            title = f"{number(item.value, 0, self.p.language)} {self.p.unit}  {title}".strip()
        for k, row in enumerate(wrap(title, size, 0.38 * self.w)[::-1]):
            self._label(c, row, 0.86 * self.w, y - (18 + 48 * k) * u, size, self.p.palette.accent, a, "Bold", 1.0)

    def _label(self, c, content, x, y, size, color, alpha, weight="Bold", align=0.0):
        if alpha <= 0.01:
            return
        if alpha < 1:
            c.saveLayerAlpha(None, round(255 * alpha))
        text(c, content, x, y, size, line(NIGHT, 0.22 * size, 0.40, 0.14 * size), weight, align)
        text(c, content, x, y, size, line(NIGHT, 0.09 * size, 0.70), weight, align)
        text(c, content, x, y, size, fill(color), weight, align)
        if alpha < 1:
            c.restore()

    def callouts(self, c, cam, t):
        """Number, name and note. Crowded ones yield to the item in focus."""
        u = self.u
        spots = []
        for item in self.items:
            if not (item.label or item.note):
                continue
            since = t - self.enter[id(item)]
            x, y, size = self.place(item, cam, t)
            if item.extent and item.kind in creatures.STANDS:
                y = self.y(item.value + item.extent * 0.72, cam)
            if since <= 0.2 or not 0 < y < self.h:
                continue
            spots.append((abs(y / self.h - HORIZON), item, since - 0.2, x, y, size))
        used = []
        boxes = []
        for _, item, since, x, y, size in sorted(spots, key=lambda q: q[0]):
            left = item.x > 0.5
            overview = smooth(cam[1] / self.met[id(item)], 2.5, 5)
            big, mid, small = (mix(s, s2, overview) * u for s, s2 in ((58, 36), (44, 32), (31, 26)))
            room = 0.40 * self.w
            names = wrap(item.label, mid, room) if item.label else []
            notes = wrap(item.note, small, room, "Medium") if item.note and overview < 0.5 else []
            lines = ([("value", f"{number(item.value + (item.extent or 0), 0, self.p.language)} {self.p.unit}")] if item.show_value else [])
            lines += [("name", n) for n in names] + [("note", n) for n in notes]
            if not lines:
                continue
            tall = sum({"value": big, "name": mid, "note": small}[k] * 1.28 for k, _ in lines)
            half = creatures.HALF.get(item.kind, 0.16) * size
            # Text on the emptier side, a little above the body.
            column = 0.17 * self.w if left else 0.86 * self.w - max(
                width(s, {"value": big, "name": mid, "note": small}[k], "Medium" if k == "note" else "Bold") for k, s in lines)
            # Text trails the item, so it never crosses the vehicle on the way in.
            offset = max(half, 0.032 * self.h) + 0.018 * self.h
            offset = max(offset, (TALL.get(self.p.probe, 0) + 0.022) * self.h)
            top = y + offset if self.sign > 0 else y - offset - tall
            if overview > 0.5:
                top = y - tall / 2
            crowd = 1.0
            for a, b in used:
                crowd *= smooth(max(a - (top + tall), top - b), -30 * u, 6 * u)
            low = mix(0.655, 0.97, overview) * self.h
            edge = smooth(top, 0.015 * self.h, 0.06 * self.h) * smooth(low - top - tall, 0, 0.03 * self.h)
            if self.p.probe != "none":
                hub, reach = self.y(cam[0], cam), TALL[self.p.probe] * self.h
                clear = max(top - hub - reach, hub - reach - 0.012 * self.h - top - tall)
                edge *= max(smooth(clear, -0.012 * self.h, 0.008 * self.h), overview)
            alpha = crowd * edge
            if item.extent:
                alpha *= smooth(size, 0.03 * self.w, 0.09 * self.w) * (1 - smooth(size, 1.6 * self.h, 2.4 * self.h))
            if alpha < 0.02:
                continue
            if crowd > 0.5:
                used.append((top, top + tall))
            boxes.append((top, top + tall, column, alpha))
            pen = out_cubic(since / 0.4)
            below = top + tall / 2 > y
            rail = top - 14 * u if below else top + tall + 4 * u
            tip = (x + (-1 if left else 1) * 0.10 * size, y + (0.5 * half if below else -0.5 * half))
            inner = column + 0.30 * self.w if left else column
            outer = column if left else 0.86 * self.w
            if overview > 0.5:
                # Pulled back: one level line from the body to its text.
                rail = y
                wide = max(width(s, {"value": big, "name": mid}[k]) for k, s in lines)
                side = -1 if left else 1
                tip = (x + side * (0.5 * size * (item.kind != "point") + 0.02 * self.w), y)
                inner = outer = column + wide + 0.02 * self.w if left else column - 0.02 * self.w
                if (inner - tip[0]) * side < 0:
                    inner = outer = tip[0]
            path = [tip, (inner, rail), (outer, rail)]
            first = math.dist(path[0], path[1])
            total = first + abs(outer - inner)
            left_over = pen * total
            f = clamp(left_over / max(first, 1))
            points = [tip, (mix(tip[0], inner, f), mix(tip[1], rail, f))]
            if left_over > first:
                g = (left_over - first) / max(1, total - first)
                points.append((mix(inner, outer, g), rail))
            if overview < 0.5 or item.kind != "point":
                leader = polygon(points, False)
                c.drawPath(leader, line(NIGHT, 8 * u, 0.30 * alpha, 3 * u))
                c.drawPath(leader, line("#FFFFFF", 3 * u, 0.9 * alpha))
            c.drawCircle(*tip, 8 * u * out_back(since / 0.25), fill(self.p.palette.accent, alpha))
            cursor = top
            for k, (kind, content) in enumerate(lines):
                s = {"value": big, "name": mid, "note": small}[kind]
                enter = since - 0.16 - 0.07 * k
                slide = (1 - out_cubic(enter / 0.4)) * 24 * u * (1 if left else -1)
                cursor += s * 1.28
                self._label(c, content, column + slide, cursor - 0.28 * s, s,
                            self.p.palette.accent if kind == "value" else self.p.palette.text,
                            alpha * smooth(enter, 0, 0.22), "Medium" if kind == "note" else "Bold")
        return boxes

    def draw(self, frame, t):
        cam = self.path[min(max(frame, 0), self.frames - 1)]
        pixels, target = surface(self.w, self.h)
        with target as c:
            c.save()
            # The hull of the vehicle is never perfectly still.
            c.translate(3 * self.u * noise(t * 0.6, self.seed), 0)
            self.backdrop(c, cam)
            self.textures(c, cam, t)
            self.water_surface(c, cam, t, False)
            for item in self.items:
                if item.kind == "ship":
                    self.subject(c, item, cam, t)
            self.rays(c, cam, t)
            self.particles(c, cam, frame, t, False)
            self.walls(c, cam, t)
            self.light(c, cam, t)
            for item in sorted(self.items, key=lambda q: -(q.extent or 0)):
                if item.kind != "ship":
                    self.subject(c, item, cam, t)
            self.probe(c, cam, t)
            self.water_surface(c, cam, t, True)
            self.particles(c, cam, frame, t, True)
            c.drawPaint(fill("#000000", shader=radial(
                (self.w / 2, self.h * 0.46), 0.72 * math.hypot(self.w, self.h), [ink("#000000", 0), ink("#000000", 0), ink("#00040A", 0.5)], [0, 0.5, 1])))
            for item in self.marks:
                self.mark(c, item, cam, t)
            self.ruler(c, cam)
            self.boundaries(c, cam, self.callouts(c, cam, t))
            c.restore()
        target.flushAndSubmit()
        return finish(pixels, self.seed, frame)


def build(ctx):
    return Scene(ctx).draw
