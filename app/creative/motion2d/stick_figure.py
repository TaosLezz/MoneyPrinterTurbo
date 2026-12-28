"""Draws the stick figure stage: scenery, props, water, effects and actors."""

from __future__ import annotations

import math
from bisect import bisect_right
from math import cos, pi, sin

import numpy as np
import skia

from app.creative.kits.stick_figure import Params, base_y, ground_y
from app.creative.motion2d.canvas import (
    bend, blend, clamp, curve, fill, finish, ink, line, linear, mix, noise, out_cubic,
    polygon, radial, ribbon, smooth, surface,
)
from app.creative.motion2d.rig import (
    DUTY, FORE, NECK, SHIN, THIGH, UPPER, build_rigs, two_bone,
)


def _hash(k, seed):
    return noise(k + 0.0, seed) * 0.5 + 0.5


# Actor


class Figure:
    """One inked character. Looks come from Actor, motion from its Rig."""

    def __init__(self, rig, frames, fps, haze):
        self.rig, self.n = rig, rig.size
        a = rig.actor
        self.near = a.body
        self.far = blend(a.body, haze, 0.20)
        self.gap = blend(a.body, haze, 0.62)
        self.accent = a.accent
        self.accent_far = blend(a.accent, a.body, 0.35)
        light = sum(blend(a.body, "#000000", 0)) / 3 > 120
        self.white = "#FFFDF5" if not light else "#14161C"
        self.pupil = a.body if not light else "#FFFFFF"
        # Sampled path of the neck and crown for everything that trails.
        self.rate = fps * 2
        times = np.arange(0, frames * 2 + 2) / self.rate
        track = []
        for t in times:
            p = rig.pose(float(t))
            track.append((*self.neck(p), *self.crown(p)))
        self.track = np.array(track)

    def neck(self, p):
        sx, sy = self.rig.shoulder(p)
        a = p["lean"] + p["curve"] + 0.3 * p["head"]
        return sx + 4.5 * self.n * sin(a) * p["dir"], sy + 4.5 * self.n * cos(a)

    def crown(self, p):
        sx, sy = self.rig.shoulder(p)
        a = p["lean"] + p["curve"] + p["head"]
        r = (NECK + 12) * self.n
        return sx + r * sin(a) * p["dir"], sy + r * cos(a)

    def past(self, t, column):
        i = clamp(t * self.rate, 0, len(self.track) - 1.001)
        k = int(i)
        return mix(self.track[k, column:column + 2], self.track[k + 1, column:column + 2], i - k)

    def trail(self, t, column, count, step, lag, rest, flutter):
        """A chain of fixed length that follows where its root has been."""
        root = self.past(t, column)
        points = [root]
        speed = np.hypot(*(self.past(t, column) - self.past(t - 0.08, column))) / 0.08 / self.n
        for k in range(1, count + 1):
            old = self.past(t - k * lag, column)
            wave = flutter * (0.25 + min(speed / 160, 1.4)) * k / count
            wobble = np.array([
                0.35 * noise(t * 5 - k * 0.5, self.rig.seed + column),
                sin(t * 13 - k * 0.95 + self.rig.seed),
            ]) * wave * step
            aim = root + (old - root) * 1.25 + np.array(rest) * k * step + wobble * 1.6
            away = aim - points[-1]
            points.append(points[-1] + away / max(1e-6, np.hypot(*away)) * step)
        return np.array(points)

    def limb(self, canvas, points, widths, color, halo=True):
        path = ribbon([(x, -y) for x, y in bend(points, 3)], widths)
        if halo:
            canvas.drawPath(path, line(self.gap, 1.7 * self.n, 0.55))
        canvas.drawPath(path, fill(color))

    def leg(self, canvas, p, i, color):
        n, d = self.n, p["dir"]
        hx, hy = p["x"] + (1.6 if i else -1.6) * n, p["y"]
        fx, fy = p[f"fx{i}"], p[f"fy{i}"]
        knee, foot = two_bone(hx, hy, fx, fy, THIGH * n, SHIN * n, d)
        stretch = math.hypot(foot[0] - hx, foot[1] - hy) / ((THIGH + SHIN) * n)
        w = n * (1.08 - 0.12 * stretch)
        self.limb(canvas, [(hx, hy), knee, foot], [8.6 * w, 7.0 * w, 6.2 * w, 5.4 * w, 5.0 * w], color, False)
        # Shoe: a wedge that rolls with the foot.
        a = p[f"pitch{i}"]
        canvas.save()
        canvas.translate(foot[0], -foot[1])
        canvas.scale(d if abs(d) > 0.25 else math.copysign(0.25, d or 1), 1)
        canvas.rotate(math.degrees(a))
        shoe = skia.Path()
        shoe.moveTo(-4.4 * n, 3.6 * n)
        shoe.cubicTo(-5.4 * n, -1.5 * n, -3 * n, -3.4 * n, 0.4 * n, -3.0 * n)
        shoe.cubicTo(4.0 * n, -2.6 * n, 11 * n, -1.6 * n, 11.4 * n, 1.8 * n)
        shoe.cubicTo(11.5 * n, 3.2 * n, 11 * n, 3.6 * n, 10 * n, 3.6 * n)
        shoe.close()
        canvas.drawPath(shoe, fill(color))
        canvas.restore()

    def arm(self, canvas, p, i, color):
        n, d = self.n, p["dir"]
        sx, sy = self.rig.shoulder(p)
        sx += (1.2 if i else -1.2) * n
        sy -= 1.5 * n
        elbow, hand = two_bone(sx, sy, p[f"hx{i}"], p[f"hy{i}"], UPPER * n, FORE * n, -d)
        self.limb(canvas, [(sx, sy), elbow, hand], [6.4 * n, 5.4 * n, 4.4 * n], color)
        ang = math.atan2(hand[1] - elbow[1], hand[0] - elbow[0])
        canvas.save()
        canvas.translate(hand[0], -hand[1])
        canvas.rotate(-math.degrees(ang))
        canvas.drawOval(skia.Rect(-3.2 * n, -3.6 * n, 5.4 * n, 3.6 * n), fill(color))
        canvas.save()
        canvas.rotate(-48 * (1 if d >= 0 else -1))
        canvas.drawOval(skia.Rect(0, -1.5 * n, 6.4 * n, 1.5 * n), fill(color))
        canvas.restore()
        canvas.restore()

    def torso(self, canvas, p):
        n, d = self.n, p["dir"]
        sx, sy = self.rig.shoulder(p)
        nx, ny = self.neck(p)
        a = p["lean"]
        half = 13 * n * p["stretch"]
        middle = (p["x"] + half * sin(a) * d, p["y"] + half * cos(a))
        fat = n / math.sqrt(max(0.5, p["stretch"]))
        self.limb(canvas, [(p["x"], p["y"] - 1.5 * n), middle, (sx, sy), (nx, ny)],
                  [9.0 * fat, 9.6 * fat, 11.4 * fat, 12 * fat, 6.0 * fat], self.near, False)

    def head(self, canvas, p, t):
        n, d = self.n, p["dir"]
        sx, sy = self.rig.shoulder(p)
        a = p["lean"] + p["curve"] + p["head"]
        # The skull hangs behind sudden moves a little.
        lag = self.past(t, 0) - self.past(t - 0.05, 0)
        cx = sx + NECK * n * sin(a) * d - 0.10 * clamp(lag[0], -20, 20)
        cy = sy + NECK * n * cos(a) * p["stretch"] - 0.10 * clamp(lag[1], -20, 20)
        canvas.save()
        canvas.translate(cx, -cy)
        canvas.rotate(math.degrees(a) * d * 0.9)
        s = mix(1, p["stretch"], 0.8)
        canvas.scale(1 / math.sqrt(s), s)
        r = 13.4 * n
        # A river pebble: flat brow, heavier jaw towards the face.
        skull = curve(
            [(-0.98 * r, 0.05 * r), (-0.72 * r, -0.78 * r), (0.05 * r * d, -1.02 * r),
             (0.76 * r, -0.74 * r), (1.0 * r, 0.08 * r), (0.72 * r, 0.76 * r),
             (0.12 * r * d, 0.98 * r), (-0.68 * r, 0.74 * r)], True)
        canvas.drawPath(skull, line(self.gap, 1.7 * n, 0.55))
        canvas.drawPath(skull, fill(self.near))
        # Eyes slide round the head as it turns.
        blink = self.rig.blink(t)
        look = p["gx"]
        for k in (-1, 1):
            turn = 0.40 * d + 0.36 * k + 0.05 * look * d
            ex = r * sin(turn * 1.25)
            wide = max(0.25, cos(turn * 1.05))
            ey = -0.08 * r - 0.10 * r * p["gy"] - 0.05 * r * p["lift"]
            open_ = max(0.05, p["open"] * blink)
            rx, ry = 0.215 * r * wide, 0.33 * r * open_
            eye = skia.Path()
            eye.addOval(skia.Rect(ex - rx, ey - ry, ex + rx, ey + ry))
            canvas.save()
            # The lid cuts the top of the eye along the brow angle.
            inner = -k
            tilt = p["tilt"] * 0.30 * r * inner
            lid = -ry * 1.6 if p["tilt"] >= 0 and p["open"] > 0.7 else -ry * 0.62
            cut = [(ex - 2 * rx, ey + lid + tilt), (ex + 2 * rx, ey + lid - tilt),
                   (ex + 2 * rx, ey + r), (ex - 2 * rx, ey + r)]
            if abs(p["tilt"]) > 0.3:
                canvas.clipPath(polygon(cut), doAntiAlias=True)
            canvas.drawPath(eye, fill(self.white))
            canvas.clipPath(eye, doAntiAlias=True)
            pr = 0.125 * r
            px = ex + clamp(0.35 * d + 0.55 * look * d, -0.9, 0.9) * rx * 0.55
            py = ey - p["gy"] * ry * 0.45 + 0.04 * r
            canvas.drawOval(
                skia.Rect(px - pr * wide, py - pr * 1.25, px + pr * wide, py + pr * 1.25),
                fill(self.pupil))
            canvas.restore()
            if abs(p["tilt"]) > 0.3 or p["lift"] > 0.35:
                by = ey - 0.33 * r * max(open_, 0.55) - (0.12 + 0.10 * p["lift"]) * r
                bw = 0.24 * r * wide
                canvas.drawLine(ex - bw, by + tilt * 0.55, ex + bw, by - tilt * 0.55,
                                line(self.white, 0.075 * r, 0.9))
        mx, my = 0.42 * r * d, 0.50 * r
        if p["mouth"] > 0.05:
            w, h = 0.20 * r, 0.24 * r * p["mouth"]
            mouth = skia.Path()
            if p["smile"] > 0.3:
                mouth.moveTo(mx - w * 1.2, my - h * 0.5)
                mouth.quadTo(mx, my - h * 0.2, mx + w * 1.2, my - h * 0.5)
                mouth.cubicTo(mx + w, my + h * 1.5, mx - w, my + h * 1.5, mx - w * 1.2, my - h * 0.5)
            else:
                mouth.addOval(skia.Rect(mx - w * 0.75, my - h, mx + w * 0.75, my + h))
            canvas.drawPath(mouth, fill(self.white))
        else:
            w, h = 0.17 * r, 0.13 * r * p["smile"]
            path = skia.Path()
            path.moveTo(mx - w, my - h * 0.5)
            path.quadTo(mx, my + h, mx + w, my - h * 0.5)
            canvas.drawPath(path, line(self.white, 0.07 * r, 0.85))
        canvas.restore()

    def crest(self, canvas, p, t):
        n, d = self.n, p["dir"]
        kind = self.rig.actor.crest
        if kind == "none":
            return
        a = p["lean"] + p["curve"] + p["head"]
        up, back = (sin(a) * d, cos(a)), (-cos(a) * d, sin(a))
        shapes = {
            "sprout": [(1.0, 0.15, 16, 5.6), (0.7, 0.95, 11, 4.8)],
            "swept": [(0.35, 1.0, 17, 6.6), (0.0, 1.05, 14, 6.0), (0.7, 0.6, 13, 5.6)],
            "spikes": [(1.1, -0.35, 8, 4.6), (1.1, 0.2, 9.5, 5.0), (0.9, 0.8, 8.5, 4.8)],
        }[kind]
        root = self.past(t, 2)
        for u, b, length, wide in shapes:
            rest = (u * up[0] + b * back[0], u * up[1] + b * back[1])
            chain = self.trail(t, 2, 4, length * n / 4, 0.007, rest, 0.10)
            shift = np.array([back[0], back[1]]) * (b - 0.25) * 4.5 * n - np.array(up) * 2.4 * n
            chain = chain - chain[0] + root + shift
            canvas.drawPath(
                ribbon([(x, -y) for x, y in bend(chain, 2)], [wide * n, wide * 0.95 * n, 0.8 * n]),
                fill(self.near))

    def scarf(self, canvas, p, t):
        n, d = self.n, p["dir"]
        nx, ny = self.neck(p)
        a = p["lean"] + p["curve"] + 0.4 * p["head"]
        for k, (length, color, lag) in enumerate(((25, self.accent_far, 0.022), (31, self.accent, 0.028))):
            chain = self.trail(t, 0, 7, length * n / 7, lag, (-0.62 * d, -0.85 + 0.18 * k), 0.42)
            chain = chain - chain[0] + np.array([nx - 3.5 * n * d, ny - 0.5 * n])
            cloth = bend(chain, 2) * (1, -1)
            along = np.gradient(cloth, axis=0)
            along /= np.maximum(np.hypot(along[:, 0], along[:, 1]), 1e-6)[:, None]
            across = np.stack([-along[:, 1], along[:, 0]], 1)
            half = np.linspace(2.2, 4.6, len(cloth))[:, None] * n
            notch = cloth[-1] - along[-1] * 5 * n
            outline = np.concatenate([cloth + across * half, [notch], (cloth - across * half)[::-1]])
            canvas.drawPath(polygon(outline), fill(color))
            canvas.drawPath(polygon(outline), line(color, 0.9 * n))
        canvas.save()
        canvas.translate(nx, -ny)
        canvas.rotate(math.degrees(a) * d)
        canvas.drawRoundRect(skia.Rect(-7.2 * n, -3.4 * n, 7.2 * n, 3.6 * n), 3.4 * n, 3.4 * n, fill(self.accent))
        canvas.drawLine(-5 * n, 1.4 * n, 5 * n, 1.0 * n, line(self.accent_far, 0.9 * n, 0.7))
        canvas.restore()

    def draw(self, canvas, t):
        p = self.rig.pose(t)
        canvas.save()
        # The limb on the far side goes first, in a hazier ink.
        far, near = (0, 1) if p["dir"] >= 0 else (1, 0)
        self.arm(canvas, p, far, self.far)
        self.leg(canvas, p, far, self.far)
        self.torso(canvas, p)
        self.leg(canvas, p, near, self.near)
        self.crest(canvas, p, t)
        self.head(canvas, p, t)
        if self.rig.actor.scarf:
            self.scarf(canvas, p, t)
        self.arm(canvas, p, near, self.near)
        canvas.restore()


# Events: contacts found once, drawn by age


def find_events(rigs, params):
    """[(time, kind, x, y, power, direction)] for effects, shake and sound."""
    out = []
    for rig in rigs.values():
        done = set()
        for i, s in enumerate(rig.segments):
            n = rig.size
            if s.do in DUTY and id(rig.gaits[i]) not in done:
                gait = rig.gaits[i]
                done.add(id(gait))
                for contacts in gait.contacts:
                    for land, _, x in contacts[1:]:
                        t = gait.time(land)
                        if land <= gait.end + 1e-6:
                            kind = gait.kind(t - 1e-6)
                            power = {"run": 0.5, "walk": 0.14}.get(kind, 0.25)
                            out.append((t, "step", x, gait.surface(x), power * n, gait.way))
            if s.do in ("push", "pull"):
                t = s.t0 + 0.15
                while t < s.t1 - 0.1:
                    p = rig.props[s.prop]
                    x = rig.prop_at(s.prop, t) + p.width * 0.45 * (1 if s.x1 > s.x0 else -1)
                    out.append((t, "scrape", x, ground_y(params.environment.ground, x), 0.3, 1 if s.x1 > s.x0 else -1))
                    t += 0.21
            if s.do in ("jump", "fall"):
                rest = 0.0
                after = rig.segments[i + 1]
                far = abs(s.x1 - s.x0)
                if s.do == "jump":
                    flows = after.do in ("walk", "run") and after.facing == s.facing and far > 40
                    if not (flows or s.on == "water" or after.do == "land"):
                        rest = min(0.4, 0.3 * (s.t1 - s.t0))
                    out.append((s.t0 + min(0.36, 0.34 * (s.t1 - s.t0)), "leap", s.x0, s.y0, 0.45 * n, s.facing))
                drop = max(0.0, s.y0 - s.y1)
                power = clamp(0.45 + drop / 350, 0, 1.4) * n
                kind = "splash" if s.on == "water" else "impact"
                hit = s.t1 - rest
                if s.on == "water":
                    # The feet break the surface before the body arrives.
                    power = max(power, 0.9 * n)
                    while hit > s.t0 and min(rig.pose(hit)[f"fy{q}"] for q in (0, 1)) < s.y1:
                        hit -= 1 / 60
                out.append((hit, kind, s.x1, s.y1, power, s.facing))
            if s.do == "hit":
                out.append((s.t0, "blow", s.x0 + 9 * s.facing * n, s.y0 + 68 * n, 0.4 + 0.6 * s.strength, -s.facing))
            if s.do == "cheer":
                hops = max(1, round((s.t1 - s.t0) / 0.56))
                period = (s.t1 - s.t0) / hops
                for k in range(hops):
                    out.append((s.t0 + (k + 0.78) * period, "step", s.x1, s.y1, 0.4 * n, 0))
            if s.do == "swim":
                t = s.t0 + 0.3
                while t < s.t1 - 0.3:
                    f = (t - s.t0) / (s.t1 - s.t0)
                    out.append((t, "stroke", mix(s.x0, s.x1, f) + 26 * n * s.facing, s.y0, 0.25, -s.facing))
                    t += 1 / 2.3
    return sorted(out)


def events(ctx) -> list[tuple[float, str, float]]:
    """(seconds, kind, power) of every contact, for placing sounds."""
    params = Params.model_validate(ctx["params"])
    return [
        (t, kind, power)
        for t, kind, _, _, power, _ in find_events(build_rigs(params, ctx["seed"]), params)
        if t < ctx["duration"]
    ]


# Stage


class Scene:
    def __init__(self, ctx):
        self.ctx = ctx
        self.params = Params.model_validate(ctx["params"])
        self.env, self.pal = self.params.environment, self.params.palette
        self.seed, self.fps, self.frames = ctx["seed"], ctx["fps"], ctx["frames"]
        self.w = ctx["width"] * ctx["scale"] // 100
        self.h = ctx["height"] * ctx["scale"] // 100
        # span is measured across the shorter side, so landscape is not a close-up.
        self.wide = self.w / min(self.w, self.h)
        self.rigs = build_rigs(self.params, self.seed)
        haze = blend(self.pal.sky_bottom, self.pal.far, 0.35)
        self.figures = {
            k: Figure(r, self.frames, self.fps, haze) for k, r in self.rigs.items()
        }
        self.events = find_events(self.rigs, self.params)
        self.times = [e[0] for e in self.events]
        self.path = self._camera_path()
        self.sky = self._sky()

    # Camera

    def _camera_path(self):
        """x, y, span for each frame. Following is a wide symmetric average, so
        the camera starts before the actor does and never jerks."""
        camera = self.params.camera
        pad = self.fps
        times = np.arange(-pad, self.frames + pad) / self.fps
        base = np.zeros((len(times), 2))
        if camera.follow:
            who = list(self.rigs) if camera.follow == "all" else [camera.follow]
            for name in who:
                rig = self.rigs[name]
                raw = []
                for t in times:
                    p = rig.pose(float(clamp(t, 0, self.frames / self.fps)))
                    feet = min(p["fy0"], p["fy1"])
                    raw.append((p["x"] + 26 * p["dir"] * rig.size, min(p["y"] - 8, feet + 45 * rig.size)))
                base += np.array(raw) / len(who)
            for axis, spread in ((0, 0.30), (1, 0.26)):
                k = np.arange(-pad, pad + 1) / self.fps
                kernel = np.exp(-0.5 * (k / spread) ** 2)
                kernel /= kernel.sum()
                padded = np.pad(base[:, axis], pad, mode="edge")
                base[:, axis] = np.convolve(padded, kernel, "valid")
        elif not camera.keys:
            xs = [a.x for a in self.params.actors]
            base[:] = (sum(xs) / len(xs), 45)
        base = base[pad:pad + self.frames]
        out = []
        keys = camera.keys
        for f in range(self.frames):
            t = f / self.fps
            if keys:
                i = bisect_right([k.at for k in keys], t) - 1
                a = keys[max(i, 0)]
                b = keys[min(max(i, 0) + 1, len(keys) - 1)] if i >= 0 else a
                u = smooth(t, a.at, b.at) if b.at > a.at else 0
                x, y = mix(a.x, b.x, u), mix(a.y, b.y, u)
                span = a.span * (b.span / a.span) ** u
            else:
                x, y, span = 0.0, 0.0, 300.0
            out.append((base[f, 0] + x, base[f, 1] + y, span * self.wide))
        return out

    def camera(self, frame, t):
        x, y, span = self.path[min(max(frame, 0), self.frames - 1)]
        amount = self.params.camera.shake
        # Barely visible hand-held drift, plus a decaying kick on contacts.
        x += 0.006 * span * noise(t * 0.5, self.seed + 1)
        y += 0.006 * span * noise(t * 0.5, self.seed + 2)
        if amount:
            for at, kind, _, _, power, way in self.recent(t, 0.5):
                if kind in ("impact", "blow", "splash") and power > 0.4:
                    age = t - at
                    kick = amount * power * math.exp(-8 * age) * 0.022 * span
                    y -= kick * cos(age * 52)
                    x += kick * 0.7 * sin(age * 44) * (way or 1)
        return x, y, span

    def recent(self, t, age):
        a, b = bisect_right(self.times, t - age), bisect_right(self.times, t)
        return self.events[a:b]

    # Scenery

    def _sky(self):
        w, h, pal = self.w, self.h, self.pal
        pixels, target = surface(w, h)
        with target as c:
            c.drawPaint(fill("#000000", shader=linear(
                (0, 0), (0, h * 0.66),
                [ink(pal.sky_top), ink(blend(blend(pal.sky_top, pal.sky_bottom, 0.45), "#FFFFFF", 0.14)), ink(pal.sky_bottom)],
                [0, 0.5, 1])))
            if self.env.sun:
                x, y = self.env.sun[0] * w, self.env.sun[1] * h
                m = min(w, h)
                for r, a in ((1.1, 0.42), (0.45, 0.40)):
                    c.drawPaint(fill("#000000", shader=radial(
                        (x, y), r * m, [ink(pal.sun, a), ink(pal.sun, 0)])))
                c.drawCircle(x, y, 0.085 * m, fill(pal.sun))
        target.flushAndSubmit()
        return skia.Image.fromarray(pixels.copy(), colorType=skia.kRGBA_8888_ColorType)

    def layer(self, c, layer, k, cam, t):
        """One strip of scenery, generated for the visible range only."""
        x, y, span = cam
        depth = layer.depth
        seed = self.seed + 40 + k * 13
        # Far layers change size less when the camera moves in.
        usual = 300 * self.wide
        zoom = self.w / (usual * (span / usual) ** mix(0.25, 1, depth))
        half = self.w / zoom / 2
        cx = x * depth
        base = self.h * 0.54 + 0.18 * min(self.w, self.h) + (y - 45) * depth * zoom
        color = layer.color or blend(self.pal.far, self.pal.grass, depth * 0.9)
        color = blend(color, self.pal.sky_bottom, 0.62 * (1 - depth) ** 1.6)
        mist = blend(color, self.pal.sky_bottom, 0.55)
        H = layer.height
        c.save()
        c.translate(self.w / 2, base)
        c.scale(zoom, zoom)
        c.translate(-cx, 0)
        x0, x1 = cx - half - 10, cx + half + 10
        shade = linear((0, -H), (0, H * 0.25), [ink(color), ink(mist)])
        paint = fill("#000000", shader=shade)
        if layer.kind == "clouds":
            cell = 210
            for j in range(math.floor((x0 - t * 3) / cell) - 1, math.ceil((x1 - t * 3) / cell) + 1):
                r = [_hash(j * 7 + q, seed) for q in range(5)]
                if r[0] < 0.25:
                    continue
                px, py = (j + r[1]) * cell + t * 3, -H * (0.42 + 0.62 * r[2])
                size = 26 + 34 * r[3]
                cloud = skia.Path()
                for q in range(6):
                    v = (q - 2.5) / 2.5
                    rad = size * (0.55 - 0.34 * abs(v) + 0.16 * _hash(j * 31 + q, seed))
                    cloud.addCircle(px + v * size * 1.5, py - rad * 0.55, rad)
                c.save()
                c.clipRect(skia.Rect(x0, -4000, x1, py))
                white = blend(self.pal.sun, self.pal.sky_bottom, 0.4)
                c.drawPath(cloud, fill("#000000", shader=linear(
                    (0, py - size), (0, py), [ink(white, 0.85), ink(white, 0.12)])))
                c.restore()
        elif layer.kind in ("mountains", "hills"):
            sharp = layer.kind == "mountains"
            step = 6
            xs = np.arange(math.floor(x0 / step), math.ceil(x1 / step) + 1) * step

            def height(px):
                if not sharp:
                    return H * (0.55 + 0.35 * noise(px / 170, seed) + 0.12 * noise(px / 60, seed + 1))
                big = 1 - abs(noise(px / 150, seed))
                return H * (0.12 + 0.72 * big**1.7 + 0.14 * (1 - abs(noise(px / 47, seed + 1)))
                            + 0.035 * noise(px / 13, seed + 2))
            hs = [height(px) for px in xs]
            top = [(px, -v) for px, v in zip(xs, hs)]
            c.drawPath(polygon(top + [(xs[-1], 4000), (xs[0], 4000)]), paint)
            if sharp:
                # Light catches the slopes that face the sun.
                lit = 1 if not self.env.sun or self.env.sun[0] > 0.5 else -1
                glow = fill(blend(color, self.pal.sun, 0.55), 0.55)
                for q in range(1, len(xs) - 1):
                    if hs[q] >= hs[q - 1] and hs[q] > hs[q + 1] and hs[q] > 0.6 * H:
                        face = [(xs[q], -hs[q])]
                        for m in range(1, 9):
                            p = q + lit * m
                            if not 0 <= p < len(xs) or hs[p] > hs[p - lit]:
                                break
                            face.append((xs[p], -hs[p]))
                        if len(face) > 2:
                            fx, fy = face[-1]
                            face += [(fx - lit * 7, fy + H * 0.05), (mix(fx, xs[q], 0.72), mix(fy, -hs[q], 0.35)),
                                     (mix(fx, xs[q], 0.6), mix(fy, -hs[q], 0.62))]
                            c.drawPath(polygon(face), glow)
        elif layer.kind == "forest":
            trees = skia.Path()
            step = 17
            for j in range(math.floor(x0 / step) - 2, math.ceil(x1 / step) + 2):
                r = [_hash(j * 5 + q, seed) for q in range(4)]
                px = (j + 0.8 * r[0]) * step
                tall = H * (0.35 + 0.65 * r[1]) * (0.75 + 0.25 * noise(j / 9, seed + 3))
                wide = tall * (0.17 + 0.07 * r[2])
                lean = noise(t * 0.6 + j, seed + 4) * 0.012 * tall
                points = [(px + lean, -tall)]
                for side in (1, -1):
                    rows = [(px + lean * (1 - q / 4) + side * wide * (q / 4) ** 0.85 * m, -tall * (1 - q / 4 * 0.93) + e)
                            for q in range(1, 5) for m, e in ((1.0, 0), (0.62, -tall * 0.03))]
                    points += rows if side == 1 else rows[::-1]
                trees.addPath(polygon(points))
            c.drawPath(trees, paint)
            c.drawRect(skia.Rect(x0, -H * 0.06, x1, 4000), fill(mist))
        else:
            step = 30
            for j in range(math.floor(x0 / step) - 2, math.ceil(x1 / step) + 1):
                r = [_hash(j * 5 + q, seed) for q in range(4)]
                px, wide = (j + 0.25 * r[0]) * step, step * (0.75 + 0.45 * r[1])
                tall = H * (0.25 + 0.75 * r[2] ** 1.5)
                c.drawRect(skia.Rect(px, -tall, px + wide, 4000), paint)
                if r[3] > 0.6:
                    c.drawLine(px + wide / 2, -tall, px + wide / 2, -tall - H * 0.12, line(color, 1.2))
                for a in range(int(wide // 6)):
                    for b in range(int(tall // 9)):
                        if _hash(j * 977 + a * 31 + b, seed + 9) > 0.62:
                            c.drawRect(skia.Rect.MakeXYWH(px + 3 + a * 6, -tall + 5 + b * 9, 2.6, 4),
                                       fill(self.pal.sun, 0.5))
        c.restore()

    def ground(self, c, x0, x1, t, bottom):
        points = self.env.ground
        xs = sorted({*np.arange(math.floor(x0 / 4), math.ceil(x1 / 4) + 1) * 4.0,
                     *(q for q, _ in points if x0 < q < x1)})
        top = [(px, -ground_y(points, px)) for px in xs]
        path = polygon(top + [(xs[-1], bottom), (xs[0], bottom)])
        # Shade from the local average height, so it never jumps while panning.
        near = np.linspace(x0, x1, 25)
        high = -float(np.average([ground_y(points, q) for q in near], weights=np.hanning(27)[1:-1]))
        c.drawPath(path, fill("#000000", shader=linear(
            (0, high), (0, high + 260),
            [ink(blend(self.pal.ground, self.pal.grass, 0.30)), ink(self.pal.ground),
             ink(blend(self.pal.ground, "#05070B", 0.55))], [0, 0.22, 1])))
        c.save()
        c.clipPath(path, doAntiAlias=True)
        # Buried stones and strata give the cut face a drawn look.
        for j in range(math.floor(x0 / 23), math.ceil(x1 / 23) + 1):
            for row in range(5):
                r = [_hash(j * 13 + row * 101 + q, self.seed + 70) for q in range(5)]
                if r[0] < 0.42:
                    continue
                px = (j + r[1]) * 23
                py = -ground_y(points, px) + 16 + row * 27 + 16 * r[2]
                if r[3] > 0.55:
                    s = 2 + 5 * r[4]
                    stone = curve([(px - s, py), (px - s * 0.3, py - s * 0.62), (px + s * 0.8, py - s * 0.4),
                                   (px + s, py + s * 0.25), (px, py + s * 0.5)], True)
                    c.drawPath(stone, fill(blend(self.pal.ground, self.pal.sky_bottom, 0.20), 0.65))
                else:
                    c.drawLine(px, py, px + 8 + 18 * r[4], py + 1.5, line(
                        blend(self.pal.ground, self.pal.sky_bottom, 0.22), 1.1, 0.5))
        c.restore()
        water = self.env.water if self.env.water is not None else -1e9
        dry = [(px, py) for px, py in top]
        edge = polygon([(px, py + 1.6) for px, py in dry], False)
        c.drawPath(edge, line(self.pal.grass, 5.4))
        c.drawPath(polygon([(px, py - 0.4) for px, py in dry], False),
                   line(blend(self.pal.grass, self.pal.sun, 0.45), 1.3, 0.8))
        blades, bright = skia.Path(), skia.Path()
        for j in range(math.floor(x0 / 4.5), math.ceil(x1 / 4.5) + 1):
            r = [_hash(j * 3 + q, self.seed + 80) for q in range(3)]
            clump = noise(j / 9, self.seed + 81)
            if r[0] > 0.42 + 0.4 * clump:
                continue
            px = (j + r[1]) * 4.5
            py = ground_y(points, px)
            if py < water + 2 or abs(ground_y(points, px + 3) - py) > 5:
                continue
            tall = 3 + 7 * r[2] * (0.6 + 0.4 * clump)
            sway = tall * (0.25 * noise(t * 0.9 + px * 0.012, self.seed + 82) + 0.5 * (r[1] - 0.5))
            q = blades if r[2] < 0.7 else bright
            q.moveTo(px - 1.1, -py + 1)
            q.quadTo(px, -py - tall * 0.5, px + sway, -py - tall)
            q.quadTo(px + 0.9, -py - tall * 0.4, px + 1.1, -py + 1)
        c.drawPath(blades, fill(self.pal.grass))
        c.drawPath(bright, fill(blend(self.pal.grass, self.pal.sun, 0.35)))
        return path

    def prop(self, c, p, t):
        rig = next(iter(self.rigs.values()))
        x = rig.prop_at(p.id, t)
        y = base_y(self.env, p, x)
        w, h = p.width, p.height
        color = p.color or (blend(self.pal.ground, self.pal.far, 0.45) if p.kind in ("block", "rock") else self.pal.prop)
        dark, light = blend(color, "#0A0D14", 0.45), blend(color, self.pal.sun, 0.45)
        shift = rig.prop_shift(p.id, t)
        if p.kind != "flag":
            c.drawOval(skia.Rect(x - w * 0.56, -y - 2.5, x + w * 0.56, -y + 5), fill("#000000", 0.28, 2.5))
        c.save()
        c.translate(x, -y)
        wide = 2.2
        if p.kind == "crate":
            # Rocks a little while it is dragged.
            moving = abs(rig.prop_shift(p.id, t + 0.03) - rig.prop_shift(p.id, t - 0.03)) / 0.06
            c.translate(0, -0.6 * clamp(moving / 40) * abs(noise(t * 13, self.seed)))
            c.rotate(0.7 * clamp(moving / 40) * noise(t * 11, self.seed + 1))
            box = skia.Rect(-w / 2, -h, w / 2, 0)
            c.drawRect(box, fill("#000000", shader=linear((0, -h), (0, 0), [ink(light), ink(color), ink(dark)], [0, 0.25, 1])))
            planks = max(3, round(h / 18))
            for q in range(1, planks):
                c.drawLine(-w / 2, -h * q / planks, w / 2, -h * q / planks + 0.6, line(dark, 1.3, 0.8))
            f = min(9.0, w * 0.14)
            c.save()
            c.clipRect(box)
            c.drawLine(-w / 2 + f, -f, w / 2 - f, -h + f, line(dark, f + 2.4))
            c.drawLine(-w / 2 + f, -f, w / 2 - f, -h + f, line(blend(color, light, 0.35), f))
            for rect in (skia.Rect(-w / 2, -h, w / 2, -h + f), skia.Rect(-w / 2, -f, w / 2, 0),
                         skia.Rect(-w / 2, -h, -w / 2 + f, 0), skia.Rect(w / 2 - f, -h, w / 2, 0)):
                c.drawRect(rect, fill(blend(color, light, 0.5)))
                c.drawRect(rect, line(dark, 1.2, 0.8))
            c.restore()
            for sx in (-1, 1):
                for sy in (f / 2, h - f / 2):
                    c.drawCircle(sx * (w / 2 - f / 2), -sy, 1.3, fill(dark))
            c.drawRect(box, line(dark, wide))
        elif p.kind == "block":
            r = [_hash(q, self.seed + len(p.id) * 7) for q in range(24)]
            left = [(-w / 2 + 3 * r[q], -h * q / 6) for q in range(7)]
            right = [(w / 2 - 3 * r[q + 8], -h * q / 6) for q in range(7)]
            left[-1], right[-1] = (-w / 2, -h), (w / 2, -h)
            body = polygon(left + right[::-1])
            c.drawPath(body, fill("#000000", shader=linear((0, -h), (0, 0), [ink(color), ink(dark)])))
            c.save()
            c.clipPath(body, doAntiAlias=True)
            for q in range(int(h // 24) + 1):
                yy = -h + 20 + q * 24
                c.drawLine(-w / 2, yy, w / 2, yy + 3 * (r[q % 24] - 0.5), line(dark, 1.4, 0.7))
                for m in range(int(w // 34) + 2):
                    xx = -w / 2 + (m + 0.5 * (q % 2) + 0.15 * r[(m + q) % 24]) * 34
                    c.drawLine(xx, yy, xx + 1, yy - 24, line(dark, 1.4, 0.7))
            c.restore()
            c.drawRoundRect(skia.Rect(-w / 2 - 2, -h, w / 2 + 2, -h + 6), 2, 2, fill(self.pal.grass))
            c.drawLine(-w / 2, -h + 0.6, w / 2, -h + 0.6, line(blend(self.pal.grass, self.pal.sun, 0.45), 1.3))
        elif p.kind == "ladder":
            for side in (-1, 1):
                c.drawLine(side * w / 2, 0, side * w / 2, -h - 14, line(dark, 6))
                c.drawLine(side * w / 2, 0, side * w / 2, -h - 14, line(color, 3.6))
            for q in range(1, int(h // 13) + 1):
                c.drawLine(-w / 2, -q * 13, w / 2, -q * 13, line(dark, 4.6))
                c.drawLine(-w / 2, -q * 13 - 0.5, w / 2, -q * 13 - 0.5, line(light, 2))
        elif p.kind == "ball":
            c.translate(0, -h / 2)
            c.drawCircle(0, 0, h / 2, fill("#000000", shader=radial((h * 0.12, -h * 0.16), h * 0.75, [ink(light), ink(color), ink(dark)], [0, 0.45, 1])))
            c.rotate(math.degrees(shift / (h / 2)))
            c.save()
            ball = skia.Path()
            ball.addCircle(0, 0, h / 2)
            c.clipPath(ball, doAntiAlias=True)
            for side in (-1, 1):
                c.drawCircle(side * h * 0.62, 0, h * 0.42, line(self.pal.sun, h * 0.055, 0.85))
            c.restore()
            c.drawCircle(0, 0, h / 2, line(dark, wide))
        elif p.kind == "rock":
            r = [_hash(q, self.seed + 5 * len(p.id)) for q in range(9)]
            points = [(-w * 0.5, 0), (-w * (0.46 - 0.05 * r[0]), -h * 0.45), (-w * 0.30, -h * (0.88 + 0.06 * r[1])),
                      (-w * 0.05, -h), (w * 0.28, -h * 0.96), (w * 0.45, -h * (0.5 + 0.1 * r[2])), (w * 0.5, 0)]
            c.drawPath(polygon(points), fill("#000000", shader=linear((0, -h), (0, 0), [ink(color), ink(dark)])))
            c.drawPath(polygon([points[3], points[4], points[5], (w * 0.16, -h * 0.55)]), fill(light, 0.45))
            c.drawPath(polygon([points[2], points[3], (w * 0.16, -h * 0.55), (-w * 0.18, -h * 0.5)]), fill(light, 0.2))
            c.drawPath(polygon(points), line(dark, wide))
        else:
            c.drawLine(0, 0, 0, -h, line(dark, 4.4))
            c.drawLine(-0.5, 0, -0.5, -h, line(light, 1.8))
            wave = [(k * w / 8, 2.6 * sin(t * 7 - k * 0.8) * k / 8 * (1 + 0.4 * noise(t, self.seed))) for k in range(9)]
            top = [(a + 1, -h + 2 + b) for a, b in wave]
            low = [(a + 1, -h + 2 + h * 0.30 + b * 1.15) for a, b in wave]
            c.drawPath(polygon(top + low[::-1]), fill(p.color or "#E4572E"))
            c.drawCircle(0, -h, 3, fill(light))
        c.restore()

    def waves(self, x, t):
        y = 1.6 * sin(x * 0.045 + t * 1.8) + 0.9 * sin(x * 0.11 - t * 2.6)
        for at, kind, ex, _, power, _ in self.recent(t, 2.2):
            if kind == "splash":
                age = t - at
                d = abs(x - ex)
                y += 9 * power * math.exp(-1.7 * age) * math.exp(-((d - 95 * age) / 26) ** 2) * cos((d - 95 * age) * 0.12)
        return y

    def water(self, c, x0, x1, t, bottom, front, ground=None):
        level = self.env.water
        xs = np.arange(math.floor(x0 / 5), math.ceil(x1 / 5) + 1) * 5.0
        shift = 0 if front else 3
        top = [(px, -(level + shift + self.waves(px + (0 if front else 37), t))) for px in xs]
        path = polygon(top + [(xs[-1], bottom), (xs[0], bottom)])
        c.save()
        if ground is not None:
            c.clipPath(ground, skia.ClipOp.kDifference, True)
        deep = blend(self.pal.water, "#04101C", 0.6)
        a, b = (0.38, 0.62) if front else (1.0, 1.0)
        c.drawPath(path, fill("#000000", shader=linear(
            (0, -level), (0, -level + 230),
            [ink(blend(self.pal.water, self.pal.sky_bottom, 0.22 if front else 0.45), a), ink(deep, b)])))
        if front:
            c.drawPath(polygon(top, False), line(blend(self.pal.water, "#FFFFFF", 0.75), 2.0, 0.9))
            for j in range(math.floor(x0 / 31), math.ceil(x1 / 31) + 1):
                r = _hash(j, self.seed + 90)
                px = (j + r) * 31 + 6 * sin(t * 0.7 + j)
                py = -level + 8 + 20 * _hash(j, self.seed + 91)
                length = (5 + 11 * r) * (0.7 + 0.3 * sin(t * 2 + j * 2))
                c.drawLine(px - length, py, px + length, py, line("#FFFFFF", 1.1, 0.20))
        else:
            # Shafts of light through the surface.
            for j in range(math.floor(x0 / 70), math.ceil(x1 / 70) + 1):
                px = j * 70 + 24 * noise(t * 0.3 + j, self.seed + 92)
                c.drawPath(polygon([(px, -level), (px + 17, -level), (px - 26, -level + 170), (px - 62, -level + 170)]),
                           fill("#000000", shader=linear((0, -level), (0, -level + 170), [ink("#FFFFFF", 0.16), ink("#FFFFFF", 0)])))
        c.restore()

    # Effects

    def effects(self, c, t, front):
        for k, (at, kind, x, y, power, way) in enumerate(self.events):
            age = t - at
            if not 0 <= age < 1.3:
                continue
            seed = self.seed + 200 + k * 17
            if front and kind in ("step", "scrape", "impact", "leap") and self.env.dust and power > 0.12:
                count = int((3 if kind in ("step", "scrape") else 14) * (0.5 + power) * self.env.dust + 1)
                life = 0.45 + 0.35 * power
                for j in range(count):
                    r = [_hash(j * 4 + q, seed) for q in range(4)]
                    u = age / (life * (0.6 + 0.6 * r[0]))
                    if u >= 1:
                        continue
                    if kind == "impact":
                        side = 1 if j % 2 else -1
                        dx = side * (8 + 46 * r[1] * power) * out_cubic(u) + side * 12
                    else:
                        dx = -way * (4 + 26 * r[1] * power) * out_cubic(u) + (r[3] - 0.5) * 8
                    dy = (3 + 15 * r[2] * power) * out_cubic(u) + 1.5
                    size = (1.6 + 5.4 * r[3] * power**0.5) * (0.5 + 0.9 * out_cubic(u))
                    a = 0.62 * smooth(u, 0, 0.12) * (1 - u) ** 1.2 * self.env.dust
                    c.drawCircle(x + dx, -(y + dy), size, fill(self.pal.dust, a, 0.7))
            elif kind in ("splash", "stroke"):
                count = 0 if not front else 54 if kind == "splash" else 6
                for j in range(count):
                    r = [_hash(j * 4 + q, seed) for q in range(4)]
                    big = 0.55 + 0.45 * power
                    vx = (r[0] * 2 - 1) * (95 if kind == "splash" else 45) * big
                    vy = (80 + 210 * r[1]) * big * (1 if kind == "splash" else 0.42)
                    s = age - 0.05 * r[2]
                    dy = vy * s - 240 * s * s
                    if s < 0 or dy < -2:
                        continue
                    size = (1.2 + 2.8 * r[3]) * (1 - 0.4 * clamp(s))
                    c.save()
                    c.translate(x + vx * s, -(y + dy))
                    c.rotate(math.degrees(math.atan2(-(vy - 480 * s), vx)))
                    c.drawOval(skia.Rect(-size * 1.7, -size * 0.8, size * 1.2, size * 0.8),
                               fill(blend(self.pal.water, "#FFFFFF", 0.72), 0.95))
                    c.restore()
                if not front and kind == "splash" and age < 0.55:
                    u = age / 0.55
                    for side in (-1, 1):
                        sheet = curve([(x + side * 4, -y + 2), (x + side * (12 + 16 * u), -(y + 78 * power * sin(pi * u))),
                                       (x + side * (21 + 34 * u), -(y + 48 * power * sin(pi * u))), (x + side * (30 + 36 * u), -y + 2)], True)
                        c.drawPath(sheet, fill(blend(self.pal.water, "#FFFFFF", 0.6), 0.75 * (1 - u)))
            elif front and kind == "blow" and age < 0.26:
                u = age / 0.26
                star = []
                for j in range(18):
                    r = (30 if j % 2 == 0 else 13) * power * (0.55 + 0.6 * out_cubic(u)) * (0.8 + 0.4 * _hash(j, seed))
                    star.append((x + r * cos(j * pi / 9), -y + r * sin(j * pi / 9)))
                c.drawPath(polygon(star), fill(self.pal.sun, (1 - u) ** 0.6))
                for j in range(7):
                    a = (pi if way > 0 else 0) + (j - 3) * 0.33
                    r0, r1 = (22 + 34 * out_cubic(u)) * power, (36 + 46 * out_cubic(u)) * power
                    c.drawLine(x + r0 * cos(a), -y + r0 * sin(a), x + r1 * cos(a), -y + r1 * sin(a),
                               line(self.pal.sun, 2.4 * (1 - u) + 0.3, 0.9 * (1 - u)))

    def shadow(self, c, rig, t):
        p = rig.pose(t)
        i = bisect_right(rig.starts, t + 1e-9) - 1
        s = rig.segments[max(i, 0)]
        if self.env.water is not None and ground_y(self.env.ground, p["x"]) < self.env.water - 40:
            if s.on is None or s.on == "water":
                return
        u = clamp((t - s.t0) / (s.t1 - s.t0)) if s.t1 < 1e5 else 1
        if s.do == "climb" and 0.06 < u < 0.75:
            return
        floor = s.y1 if u > 0.5 or s.do == "fall" else s.y0
        if s.do in DUTY:
            floor = rig.gaits[i].surface(p["x"])
        n = rig.size
        lift = max(0.0, min(p["fy0"], p["fy1"]) - floor - 4 * n)
        f = 1 / (1 + lift / (40 * n))
        x = (p["fx0"] + p["fx1"]) / 2 + 3 * n * p["dir"]
        half = (17 + 0.32 * abs(p["fx1"] - p["fx0"]) / n) * n * mix(0.7, 1, f)
        c.drawOval(skia.Rect(x - half, -floor - 2.6 * n, x + half, -floor + 3.4 * n), fill("#05070B", 0.42 * f, 2.2 * n))

    def streaks(self, c, rig, t):
        """Dry brush lines behind fast bodies."""
        now, old = rig.pose(t), rig.pose(max(0.0, t - 0.05))
        vx, vy = (now["x"] - old["x"]) / 0.05, (now["y"] - old["y"]) / 0.05
        speed = math.hypot(vx, vy) / rig.size
        power = smooth(speed, 330, 620)
        if power <= 0:
            return
        n = rig.size
        ux, uy = vx / (speed * n), vy / (speed * n)
        for j in range(5):
            slot = math.floor(t * 12) + j * 3
            side = (j - 2) * 15 * n + 6 * n * noise(slot + 0.5, self.seed + 60)
            a = 26 * n + 16 * n * _hash(slot, self.seed + 61)
            length = (22 + 40 * _hash(slot, self.seed + 62)) * n * power
            x, y = now["x"] - ux * a - uy * side, now["y"] + 18 * n - uy * a + ux * side
            c.drawPath(ribbon([(x, -y), (x - ux * length / 2, -y + uy * length / 2), (x - ux * length, -y + uy * length)],
                              [0.5 * n, 1.9 * n, 0.3 * n]), fill("#FFFFFF", 0.5 * power))

    def air(self, c, cam, t):
        kind = self.env.air
        if kind == "clear":
            return
        x, y, _ = cam
        w, h = self.w, self.h
        m = min(w, h)
        count = {"motes": 34, "snow": 130, "rain": 120, "leaves": 16}[kind]
        fall, drift = {"motes": (-0.012, 0.01), "snow": (0.10, 0.03), "rain": (1.9, -0.28), "leaves": (0.10, 0.16)}[kind]
        for j in range(count):
            r = [_hash(j * 6 + q, self.seed + 300) for q in range(6)]
            near = 0.35 + 0.9 * r[2]
            px = (r[0] + (drift * near * t) - x * 0.0011 * near + 0.02 * noise(t * 0.5 + j, self.seed + 301)) % 1.1 - 0.05
            py = (r[1] + fall * near * t + (y - 45) * 0.0007 * near) % 1.1 - 0.05
            px, py = px * w, py * h
            if kind == "motes":
                a = 0.5 * (0.4 + 0.6 * (0.5 + 0.5 * sin(t * (0.8 + r[4]) + 6 * r[3])))
                c.drawCircle(px, py, 0.0032 * m * near, fill(self.pal.sun, a, 0.0014 * m))
            elif kind == "snow":
                c.drawCircle(px, py, 0.0042 * m * near, fill("#FFFFFF", 0.35 + 0.45 * r[3], 0.0007 * m))
            elif kind == "rain":
                s = 0.05 * m * near
                c.drawLine(px, py, px - 0.15 * s, py + s, line("#DCEBF5", 0.0018 * m * near, 0.30))
            else:
                c.save()
                c.translate(px, py)
                c.rotate(360 * r[3] + 70 * sin(t * 2 + 6 * r[4]))
                c.scale(1, 0.35 + 0.65 * abs(cos(t * 2.4 + 6 * r[5])))
                s = 0.013 * m * near
                leaf = skia.Path()
                leaf.moveTo(-s, 0)
                leaf.quadTo(0, -s * 0.8, s, 0)
                leaf.quadTo(0, s * 0.8, -s, 0)
                c.drawPath(leaf, fill(blend("#D98A36", "#B5482C", r[2]), 0.85))
                c.restore()

    def foreground(self, c, cam, t):
        """Out of focus grass that slides past faster than the ground."""
        x, y, span = cam
        zoom = self.w / span * 1.7
        c.save()
        c.translate(self.w / 2, self.h * 1.01 + max(0.0, y - 45) * zoom * 0.35)
        c.scale(zoom, zoom)
        c.translate(-x * 1.35, 0)
        half = self.w / zoom / 2 + 30
        dark = fill(blend(self.pal.ground, "#05070B", 0.62), 1, 1.6)
        path = skia.Path()
        for j in range(math.floor((x * 1.35 - half) / 9), math.ceil((x * 1.35 + half) / 9) + 1):
            r = [_hash(j * 3 + q, self.seed + 110) for q in range(3)]
            clump = 0.5 + 0.5 * noise(j / 7, self.seed + 111)
            if clump < 0.5:
                continue
            tall = (18 + 34 * r[0]) * clump
            px = (j + r[1]) * 9
            sway = 8 * (r[2] - 0.5) + 3.5 * noise(t * 0.8 + j * 0.1, self.seed + 112)
            path.moveTo(px - 2.2, 4)
            path.quadTo(px - 0.4, -tall * 0.5, px + sway, -tall)
            path.quadTo(px + 1.6, -tall * 0.4, px + 2.6, 4)
        c.drawPath(path, dark)
        c.restore()

    def draw(self, frame, t):
        w, h = self.w, self.h
        pixels, target = surface(w, h)
        cam = self.camera(frame, t)
        x, y, span = cam
        zoom = w / span
        with target as c:
            c.drawImage(self.sky, 0, 0)
            for k, layer in sorted(enumerate(self.env.layers), key=lambda q: q[1].depth):
                self.layer(c, layer, k, cam, t)
            c.save()
            # The camera's y sits a little above the middle, clear of captions.
            c.translate(w / 2, h * 0.54)
            c.scale(zoom, zoom)
            c.translate(-x, y)
            x0, x1 = x - span / 2 - 12, x + span / 2 + 12
            bottom = -y + h / zoom * 0.46 + 40
            wet = self.env.water is not None
            if wet:
                self.water(c, x0, x1, t, bottom, False)
            ground = self.ground(c, x0, x1, t, bottom)
            for p in self.env.props:
                self.prop(c, p, t)
            for rig in self.rigs.values():
                self.shadow(c, rig, t)
            self.effects(c, t, False)
            for name, figure in self.figures.items():
                self.streaks(c, self.rigs[name], t)
                figure.draw(c, t)
            self.effects(c, t, True)
            if wet:
                self.water(c, x0, x1, t, bottom, True, ground)
            c.restore()
            self.air(c, cam, t)
            if self.env.foreground:
                self.foreground(c, cam, t)
            c.drawPaint(fill("#000000", shader=radial(
                (w / 2, h * 0.46), 0.72 * math.hypot(w, h), [ink("#000000", 0), ink("#000000", 0), ink("#05070B", 0.42)], [0, 0.55, 1])))
        target.flushAndSubmit()
        return finish(pixels, self.seed, frame)


def build(ctx):
    return Scene(ctx).draw
