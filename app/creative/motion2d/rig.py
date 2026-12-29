"""Stick figure motion: pose as a pure function of time.

A pose is a flat dict of numbers in stage units (y up). Actions write feet and
hands as targets and two-bone IK finds knees and elbows. Feet are planted by
construction: a gait lays its contacts out in advance and a foot in contact
rolls about one fixed point on the ground.

Each action starts from the pose the previous one ended in: the difference is
added back and fades (``Rig.pose``), so any two actions can follow each other.
"""

from __future__ import annotations

import math
from bisect import bisect_right
from math import cos, pi, sin

from app.creative.kits.stick_figure import Params, Segment, Stage, base_y, ground_y, stage
from app.creative.motion2d.canvas import clamp, mix, noise, out_cubic, smooth

# Lengths for a figure 100 units tall.
THIGH, SHIN, UPPER, FORE = 22.5, 21.5, 16.5, 16.5
TORSO, NECK = 26.0, 17.5
ANKLE, TOE, HEEL = 3.6, 10.5, 4.0
HIP = THIGH + SHIN + ANKLE - 1.6
STANCE = 8.5

# open, brow tilt (inner end up), brow lift, smile, mouth open
MOODS = {
    "neutral": (1.0, 0.0, 0.0, 0.15, 0.0),
    "happy": (0.9, 0.15, 0.5, 1.0, 0.55),
    "scared": (1.3, 0.9, 0.7, -0.6, 0.6),
    "angry": (0.8, -1.0, -0.4, -0.6, 0.0),
    "surprised": (1.35, 0.1, 1.0, 0.0, 0.85),
    "sad": (0.75, 0.9, 0.0, -0.8, 0.0),
    "strain": (0.5, -0.7, -0.3, -0.5, 0.35),
    "determined": (0.82, -0.6, -0.1, 0.05, 0.0),
}
FACE = ("open", "tilt", "lift", "smile", "mouth")


def two_bone(ax, ay, bx, by, first, second, side):
    """Middle joint and reachable end. side is -1..1: 0 seen from the front."""
    dx, dy = bx - ax, by - ay
    d = math.hypot(dx, dy) or 1e-6
    reach = min(d, (first + second) * 0.999)
    reach = max(reach, abs(first - second) * 1.02 + 1e-3)
    ux, uy = dx / d, dy / d
    along = (first**2 - second**2 + reach**2) / (2 * reach)
    out = math.sqrt(max(0.0, first**2 - along**2)) * side
    return (
        (ax + ux * along - uy * out, ay + uy * along + ux * out),
        (ax + ux * reach, ay + uy * reach),
    )


def sole(pitch: float) -> tuple[float, float]:
    """Ankle offset from the contact point while the foot rolls.

    Positive pitch lifts the heel about the toe, negative lifts the toe.
    """
    c, s = cos(pitch), sin(pitch)
    if pitch >= 0:
        return TOE - TOE * c + ANKLE * s, TOE * s + ANKLE * c
    return -HEEL + HEEL * c + ANKLE * s, -HEEL * s + ANKLE * c


def soft_min(a, b, k=2.5):
    h = clamp(0.5 + 0.5 * (b - a) / k)
    return mix(b, a, h) - k * h * (1 - h)


class Travel:
    """Position over consecutive stretches with eased starts and stops."""

    def __init__(self, segments, enter=0.0, leave=0.0):
        self.parts = []
        speeds = [(s.x1 - s.x0) / (s.t1 - s.t0) for s in segments]
        joints = [enter] + [(a + b) / 2 for a, b in zip(speeds, speeds[1:])] + [leave]
        for s, v0, v1 in zip(segments, joints, joints[1:]):
            length = s.t1 - s.t0
            ramp = min(0.42, length * 0.36)
            cruise = (s.x1 - s.x0 - ramp * (v0 + v1) / 2) / (length - ramp)
            self.parts.append((s.t0, s.t1, s.x0, s.x1, ramp, v0, cruise, v1))

    def at(self, t):
        for t0, t1, x0, x1, ramp, v0, v, v1 in self.parts:
            if t <= t1 or t1 == self.parts[-1][1]:
                break
        u = t - t0
        if u <= 0:
            return x0 + u * v0
        if t >= t1:
            return x1 + (t - t1) * v1
        # Speed ramps with smoothstep, whose integral is u^3 - u^4 / 2.
        if u < ramp:
            f = u / ramp
            return x0 + v0 * u + (v - v0) * ramp * (f**3 - f**4 / 2)
        rest = t1 - t
        if rest < ramp:
            f = rest / ramp
            return x1 - v1 * rest - (v - v1) * ramp * (f**3 - f**4 / 2)
        return x0 + ramp * (v0 + v) / 2 + v * (u - ramp)

    def speed(self, t, h=0.02):
        return (self.at(t + h) - self.at(t - h)) / (2 * h)

    def push(self, t, h=0.1):
        """Acceleration, smoothed."""
        return (self.at(t + h) - 2 * self.at(t) + self.at(t - h)) / h**2


DUTY = {"walk": 0.62, "run": 0.36, "push": 0.72, "pull": 0.72}
CADENCE = {"walk": 1.9, "run": 3.1, "push": 1.7, "pull": 1.8}
# Foot pitch when leaving and when touching the ground, and swing clearance.
ROLL = {"walk": (0.62, -0.32), "run": (0.95, -0.12), "push": (0.7, -0.05),
        "pull": (0.15, -0.1)}
LIFT = {"walk": 5, "run": 17, "push": 4, "pull": 4}
LONGEST = {"walk": 40, "run": 125, "push": 26, "pull": 24}


class Gait:
    """Footsteps for walk, run, push and pull, planned before drawing."""

    def __init__(self, rig, segments, feet, enter, leave):
        self.rig, self.segments = rig, segments
        self.travel = Travel(segments, enter, leave)
        self.t0, self.t1 = segments[0].t0, segments[-1].t1
        self.size = rig.size
        self.way = 1 if segments[-1].x1 >= segments[0].x0 else -1
        # Step count per stretch; c advances 0.5 for each step.
        self.clock = [(self.t0, 0.0)]
        for s in segments:
            length, distance = s.t1 - s.t0, abs(s.x1 - s.x0) / self.size
            steps = max(round(length * CADENCE[s.do]), math.ceil(distance / LONGEST[s.do]) + 1)
            steps = max(1, min(steps, math.ceil(distance / 9) or 1))
            self.clock.append((s.t1, self.clock[-1][1] + steps / 2))
        self.end = self.clock[-1][1]
        self.leaves = abs(leave) > 1
        # The foot behind steps first.
        first = 0 if (feet[0] - feet[1]) * self.way < 0 else 1
        self.offset = [0.5, 0.0] if first == 0 else [0.0, 0.5]
        self.contacts = [self._contacts(i, feet[i]) for i in (0, 1)]

    def phase(self, t):
        clock = self.clock
        i = min(max(bisect_right([a for a, _ in clock], t) - 1, 0), len(clock) - 2)
        (ta, ca), (tb, cb) = clock[i], clock[i + 1]
        return ca + (cb - ca) * (t - ta) / (tb - ta)

    def time(self, c):
        clock = self.clock
        i = min(max(bisect_right([b for _, b in clock], c) - 1, 0), len(clock) - 2)
        (ta, ca), (tb, cb) = clock[i], clock[i + 1]
        return ta + (tb - ta) * (c - ca) / (cb - ca)

    def running(self, t):
        """0 walking, 1 running, crossfaded where one becomes the other."""
        w = float(self.segments[0].do == "run")
        for a, b in zip(self.segments, self.segments[1:]):
            w = mix(w, float(b.do == "run"), smooth(t, a.t1 - 0.16, a.t1 + 0.16))
        return w

    def kind(self, t):
        return next((s.do for s in self.segments if t < s.t1), self.segments[-1].do)

    def _contacts(self, foot, start):
        """[(land, lift, x)] in phase units; start and end match the stance."""
        out = []
        side = STANCE * self.size * (1 if foot else -1)
        for k in range(0, int(self.end) + 3):
            land = k - self.offset[foot]
            duty = DUTY[self.kind(self.time(land + 0.2))]
            lift, middle = land + duty, land + duty / 2
            if k == 0:
                out.append((-9.0, max(lift, 0.0), start))
                continue
            if land > self.end and not self.leaves:
                break
            x = self.travel.at(self.time(middle)) + 2 * self.way * self.size
            # Never step past the edge a jump starts from.
            last = self.segments[-1].x1 + 12 * self.way * self.size
            x = min(x, last) if self.way > 0 else max(x, last)
            if not self.leaves and middle >= self.end - 0.45:
                out.append((min(land, self.end), 1e9, self.segments[-1].x1 + side))
                break
            out.append((land, lift, x))
        if not self.leaves and out[-1][1] < 1e9:
            land = clamp(out[-1][1] + 0.4, 0, self.end)
            if land - out[-1][1] < 0.1:
                out[-1] = (out[-1][0], max(out[-1][0], self.end - 0.2), out[-1][2])
                land = self.end
            out.append((land, 1e9, self.segments[-1].x1 + side))
        return out

    def surface(self, x):
        if self.leaves:
            last = self.segments[-1].x1
            x = min(x, last) if self.way > 0 else max(x, last)
        return self.rig.support(x, self.segments[-1])

    def foot(self, i, c):
        """x, y, pitch and how much weight it takes: 1 while planted."""
        n = self.size
        contacts = self.contacts[i]
        k = max(0, bisect_right([a for a, _, _ in contacts], c) - 1)
        land, lift, x = contacts[k]
        # The style of a step is fixed by when it lands, not by the clock.
        kind = self.kind(self.time(max(land, 0) + 0.2))
        roll = ROLL[kind]
        facing = self.segments[-1].facing
        if c <= lift or k == len(contacts) - 1:
            heel = 0.0
            if lift < 1e8:
                width = min(0.62 * DUTY[kind], lift - max(land, 0) + 0.05)
                heel = roll[0] * smooth(c, lift - width, lift + 1e-6)
            strike = roll[1] * (1 - smooth(c, land, land + 0.09)) if k else 0.0
            pitch = heel + strike
            dx, dy = sole(pitch)
            return x + dx * n * facing, self.surface(x) + dy * n, pitch, 1.0
        land2, lift2, x2 = contacts[k + 1]
        u = (c - lift) / max(1e-6, land2 - lift)
        after = self.kind(self.time(land2 + 0.2))
        roll = roll[0], ROLL[after][1]
        a, b = sole(roll[0]), sole(roll[1])
        # Starts and lands moving, so there is no hitch at either end.
        s = mix(u, u * u * (3 - 2 * u), 0.7)
        px = mix(x + a[0] * n * facing, x2 + b[0] * n * facing, s)
        far = clamp(abs(x2 - x) / (60 * n), 0.25, 1)
        high = (LIFT[kind] + LIFT[after]) / 2 * far
        arc = sin(pi * u**0.8) ** 1.2 if u < 1 else 0
        y0, y1 = self.surface(x) + a[1] * n, self.surface(x2) + b[1] * n
        step = max(self.surface(x), self.surface(x2)) - mix(y0, y1, s)
        py = mix(y0, y1, s) + (high * n + max(0, step + 6 * n if step > -2 else 0)) * arc
        pitch = mix(roll[0], 0.1, smooth(u, 0, 0.6)) if u < 0.6 else mix(
            0.1, roll[1], smooth(u, 0.6, 1)
        )
        if kind == after == "run":
            pitch += 0.5 * sin(pi * clamp(u / 0.7))
        return px, py, pitch, max(1 - smooth(u, 0, 0.4), smooth(u, 0.45, 1)) * 0.999

    def pose(self, t):
        rig, n = self.rig, self.size
        c = self.phase(t)
        s = next((s for s in self.segments if t < s.t1), self.segments[-1])
        kind = s.do
        x = self.travel.at(t)
        speed = abs(self.travel.speed(t)) / n
        run = self.running(t)
        effort = clamp(speed / mix(80, 230, run))
        duty = mix(DUTY["walk"], DUTY["run"], run) if kind in ("walk", "run") else DUTY[kind]
        # Highest over the standing leg in a walk, lowest there in a run.
        beat = cos(4 * pi * (c + self.offset[0] - duty / 2))
        lean = self.travel.push(t) / n * self.way * 0.00035
        p = rig.stand(x, self.surface(x), s.facing, t, s.mood)
        ground = (self.surface(x - 9 * n) + self.surface(x) + self.surface(x + 9 * n)) / 3
        ground = min(ground, self.surface(x) + 6 * n)
        if kind in ("walk", "run"):
            height = HIP - mix(1.2, 5.5, run) * effort + mix(1.5, -4.2, run) * effort * beat
            lean += mix(0.07, 0.27, run) * effort + 0.03 * run * beat
        elif kind == "push":
            height = HIP * 0.80 + 1.2 * beat
            lean = 0.66 + 0.05 * beat
        else:
            height = HIP * 0.80 + 1.0 * beat
            lean = -0.42 - 0.05 * beat
        lean = clamp(lean, -0.55, 0.75)
        feet = [self.foot(i, c) for i in (0, 1)]
        py = ground + height * n
        hx = x + (0 if kind in ("walk", "run") else -4 * s.facing * n)
        for fx, fy, _, weight in feet:
            # The leg about to land already pulls the hips down, so they dip
            # smoothly into each step.
            span = (THIGH + SHIN) * 0.985 * n
            gap = min(abs(fx - hx), span * 0.8)
            limit = fy + math.sqrt(span**2 - gap**2) + 30 * n * (1 - weight)
            py = soft_min(py, limit, 3 * n)
        p.update(x=hx, y=py, lean=lean, curve=0.10 * effort if kind != "pull" else -0.1)
        for i, (fx, fy, pitch, _) in enumerate(feet):
            p[f"fx{i}"], p[f"fy{i}"], p[f"pitch{i}"] = fx, fy, pitch
        if kind in ("push", "pull"):
            face = rig.prop_face(s, t)
            shake = noise(t * 17, rig.seed) * 0.5 * n
            for i in (0, 1):
                high = (50 if kind == "push" else 42) + (6 if i else -5)
                limit = rig.prop_height(s.prop) - 5 * n
                p[f"hx{i}"] = face
                p[f"hy{i}"] = self.surface(x) + min(high * n, limit) + shake
            p["head"] = 0.12 if kind == "push" else 0.25
            p["stretch"] = 0.97 + 0.02 * beat
            return p
        # Arms counter the legs and arrive slightly late.
        late = c - 0.03
        for i in (0, 1):
            swing = sin(2 * pi * (late + self.offset[i] - duty / 2 - 0.25)) * self.way * s.facing
            rig.arm(
                p, i,
                mix(0.06, -0.12, run * effort) + mix(0.52, 1.05, run) * effort * swing,
                mix(0.28 + 0.22 * effort * (1 + swing) / 2,
                    mix(0.4, 1.5, effort) + 0.35 * effort * swing, run),
            )
        p["head"] = -0.45 * lean + 0.03 * beat * effort
        p["stretch"] = 1 + mix(0.008, 0.03, run) * -beat * effort
        return p


class Rig:
    def __init__(self, params: Params, staged: Stage, actor, seed: int, rigs: dict):
        self.params, self.actor, self.seed = params, actor, seed
        self.size = actor.size
        self.env = params.environment
        self.props = {p.id: p for p in self.env.props}
        self.staged, self.rigs = staged, rigs
        self.segments: list[Segment] = staged.segments[actor.id]
        self.starts = [s.t0 for s in self.segments]
        self.gaits: dict[int, Gait] = {}
        self.entry: list[dict | None] = [None] * len(self.segments)
        self.carry: list[dict] = [{} for _ in self.segments]
        self._memo: dict = {}

    def memo(self, key, make):
        """Values that follow from the parameters alone."""
        if key not in self._memo:
            self._memo[key] = make()
        return self._memo[key]

    def prepare(self):
        """Lay out footsteps and joins from first to last."""
        seg = self.segments
        for i, s in enumerate(seg):
            if i:
                before = seg[i - 1]
                self.entry[i] = self.pose(before.t1, i - 1)
                older = self.pose(before.t1 - 1 / 60, i - 1)
                self.carry[i] = {
                    k: (self.entry[i][k] - older[k]) * 60 for k in ("lean", "head", "curve")
                }
            if s.do in DUTY and i not in self.gaits:
                j = i
                while (
                    s.do in ("walk", "run") and j + 1 < len(seg)
                    and seg[j + 1].do in ("walk", "run")
                    and seg[j + 1].on == s.on and seg[j + 1].facing == s.facing
                ):
                    j += 1
                block = seg[i:j + 1]
                enter = self.entry[i].get("flow", 0.0) if i and s.do in ("walk", "run") else 0.0
                after = seg[j + 1] if j + 1 < len(seg) else None
                leave = 0.0
                if after and after.do in ("jump", "fall") and s.do in ("walk", "run") and (
                    (after.x1 - after.x0) * s.facing > 20
                ):
                    leave = (block[-1].x1 - block[-1].x0) / (block[-1].t1 - block[-1].t0)
                feet = self._feet(self.entry[i], s) if i else self._home(s.x0)
                gait = Gait(self, block, feet, enter, leave)
                for k in range(i, j + 1):
                    self.gaits[k] = gait
            if i:
                self.entry[i]["base"] = self._raw(i, s.t0)

    def _home(self, x):
        return [x - STANCE * self.size, x + STANCE * self.size]

    def _feet(self, pose, s):
        """Contact points of the current feet."""
        out = []
        for i in (0, 1):
            dx, _ = sole(pose[f"pitch{i}"])
            out.append(pose[f"fx{i}"] - dx * self.size * pose["dir"])
        return out

    # Stage lookups

    def support(self, x, s: Segment):
        if s.on in self.props and s.was_on == s.on:
            return s.y1
        return ground_y(self.env.ground, x)

    def prop_height(self, name):
        return self.props[name].height

    def prop_shift(self, name, t):
        """How far a prop has been moved by time t."""
        total = 0.0
        for t0, t1, who in self.staged.moves.get(name, []):
            if t <= t0:
                break
            rig = self.rigs[who]
            i = bisect_right(rig.starts, t0 + 1e-6) - 1
            travel = rig.memo(("move", i), lambda: Travel([rig.segments[i]]))
            total += travel.at(min(t, t1)) - travel.at(t0)
        return total

    def prop_at(self, name, t):
        return self.props[name].x + self.prop_shift(name, t)

    def prop_face(self, s, t):
        return self.prop_at(s.prop, t) - s.facing * self.props[s.prop].width / 2

    def where(self, target, t):
        """Position of an actor, prop or point."""
        if isinstance(target, str):
            if target in self.props:
                p = self.props[target]
                x = self.prop_at(target, t)
                return x, base_y(self.env, p, x) + p.height * 0.6
            other = self.rigs[target]
            i = max(0, bisect_right(other.starts, t + 1e-9) - 1)
            s = other.segments[i]
            f = clamp((t - s.t0) / max(1e-6, min(s.t1, 1e5) - s.t0)) if s.t1 < 1e5 else 0
            return mix(s.x0, s.x1, f), mix(s.y0, s.y1, f) + 80 * other.size
        return target

    # Pose building blocks

    def shoulder(self, p):
        n = self.size * p["stretch"]
        a = p["lean"] + p["curve"]
        return (
            p["x"] + TORSO * n * sin(a) * p["dir"], p["y"] + TORSO * n * cos(a)
        )

    def arm(self, p, i, angle, elbow):
        """Place a hand by joint angles, forward positive, 0 hanging down."""
        sx, sy = self.shoulder(p)
        n = self.size
        x = UPPER * sin(angle) + FORE * sin(angle + elbow)
        y = -UPPER * cos(angle) - FORE * cos(angle + elbow)
        p[f"hx{i}"], p[f"hy{i}"] = sx + x * n * p["dir"], sy + y * n

    def stand(self, x, y, facing, t, mood):
        """Quiet standing with breathing, weight shifts, glances and blinks."""
        n, seed = self.size, self.seed
        breath = sin(t * 2.3 + seed)
        sway = noise(t * 0.45, seed + 3)
        p = {
            "x": x + 1.6 * sway * n, "y": y + (HIP - 0.7 + 0.5 * breath) * n,
            "lean": 0.03 - 0.012 * sway + 0.012 * breath, "curve": 0.05,
            "head": 0.05 * noise(t * 0.6, seed + 5), "dir": float(facing),
            "stretch": 1 + 0.008 * breath, "spin": 0.0,
            "gx": 0.35 * noise(math.floor(t * 0.9 + 0.3) * 1.7, seed + 7), "gy": 0.0,
            "fx0": x - STANCE * n, "fy0": y + ANKLE * n, "pitch0": 0.0,
            "fx1": x + STANCE * n, "fy1": y + ANKLE * n, "pitch1": 0.0,
        }
        p.update(zip(FACE, MOODS[mood]))
        self.arm(p, 0, -0.08 + 0.03 * breath, 0.25)
        self.arm(p, 1, 0.12 + 0.03 * breath, 0.32)
        return p

    def float_(self, s, t, since):
        """Treading water. Sinks first when entered from a fall."""
        n = self.size
        level = self.env.water
        p = self.stand(s.x1, level, s.facing, t, s.mood)
        sink = -46 * n * math.exp(-2.6 * since) * sin(min(pi, 3.4 * since)) if since >= 0 else 0
        bob = 2.2 * sin(t * 2.6)
        p.update(y=level - 23 * n + bob * n + sink, lean=0.16, curve=0.05)
        for i in (0, 1):
            a = t * 5.2 + i * pi
            p[f"fx{i}"] = p["x"] + (11 * sin(a) - 5) * n * s.facing
            p[f"fy{i}"] = p["y"] - (34 + 5 * cos(a)) * n
            p[f"pitch{i}"] = 0.8 + 0.3 * sin(a)
            self.arm(p, i, 1.1 + 0.35 * sin(a * 0.8), 0.5 + 0.3 * cos(a * 0.8))
        return p

    def absorb(self, p, u, depth, s, hand=False, flung=0.0):
        """Landing: quick compression, slower rise with a small overshoot."""
        n = self.size
        squash = out_cubic(u / 0.22) * (1 - smooth(u, 0.26, 0.92))
        over = 0.05 * sin(pi * clamp((u - 0.75) / 0.25))
        p["y"] -= (depth * squash - 30 * over * 0.4) * n
        p["lean"] += squash * clamp(depth / 40, 0.2, 0.9)
        p["curve"] += 0.25 * squash
        p["head"] -= 0.25 * squash
        p["stretch"] *= 1 - 0.13 * squash + over
        p["x"] -= 3 * squash * n * s.facing
        # flung: arms still where the flight left them.
        self.arm(p, 0, mix(mix(-0.08, -1.0, squash), -0.6, flung), mix(0.25, 0.35, squash))
        self.arm(p, 1, mix(mix(0.12, 0.75, squash), 1.2, flung), mix(0.32, 0.5, squash))
        if hand and squash > 0:
            f = smooth(squash, 0.45, 1)
            p["hx1"] = mix(p["hx1"], p["x"] + 21 * n * s.facing, f)
            p["hy1"] = mix(p["hy1"], s.y1 + 3 * n, f)

    # Actions: each returns the pose at time t of segment i

    def _raw(self, i, t):
        s = self.segments[i]
        if s.do in DUTY:
            return self.gaits[i].pose(t)
        wet = s.on == "water" and s.do in ("idle", "look", "point", "cheer")
        if wet:
            j = i
            while j and self.segments[j - 1].on == "water" and (
                self.segments[j - 1].do in ("idle", "look", "point", "cheer")
            ):
                j -= 1
            fell = j and self.segments[j - 1].do in ("jump", "fall")
            return self.float_(s, t, t - s.t0 if fell else -1)
        return getattr(self, f"_{s.do}")(i, s, t, clamp((t - s.t0) / (s.t1 - s.t0)))

    def _idle(self, i, s, t, u):
        p = self.stand(s.x1, s.y1, s.facing, t, s.mood)
        if i and self.segments[i - 1].do == "fall":
            self.absorb(p, clamp((t - s.t0) / 0.7), 24, s)
        return p

    def _land(self, i, s, t, u):
        p = self.stand(s.x1, s.y1, s.facing, t, s.mood)
        self.absorb(p, u, 14 + 20 * s.strength, s, s.strength > 0.5)
        if u > 0.75:
            f = smooth(u, 0.75, 1)
            for k, v in zip(FACE, MOODS["neutral"]):
                p[k] = mix(p[k], v, f)
        return p

    def _look(self, i, s, t, u):
        p = self.stand(s.x1, s.y1, s.facing, t, s.mood)
        tx, ty = self.where(s.target, t) if s.target is not None else (
            s.x1 + 200 * s.facing, s.y1 + 90)
        up = math.atan2(ty - (p["y"] + 45 * self.size), max(20.0, abs(tx - s.x1)))
        f = smooth(t - s.t0, 0.05, 0.4) * smooth(s.t1 - t, 0, 0.25)
        p["head"] -= f * clamp(up * 0.6, -0.5, 0.5)
        p["gx"], p["gy"] = mix(p["gx"], 1.0, f), f * clamp(up * 1.6, -1, 1)
        p["lean"] += f * (0.10 if up < 0.3 else -0.08)
        if abs(tx - s.x1) > 150 or up > 0.5:
            g = smooth(t - s.t0, 0.15, 0.5) * smooth(s.t1 - t, 0, 0.3)
            sx, sy = self.shoulder(p)
            n = self.size
            p["hx1"] = mix(p["hx1"], sx + 16 * n * s.facing, g)
            p["hy1"] = mix(p["hy1"], sy + 29 * n, g)
        return p

    def _point(self, i, s, t, u):
        p = self.stand(s.x1, s.y1, s.facing, t, s.mood)
        n = self.size
        tx, ty = self.where(s.target, t) if s.target is not None else (
            s.x1 + 200 * s.facing, s.y1 + 75)
        tau = t - s.t0
        back = smooth(tau, 0, 0.16) * (1 - smooth(tau, 0.16, 0.28))
        reach = smooth(tau, 0.16, 0.32) * smooth(s.t1 - t, 0, 0.25)
        p["lean"] += 0.16 * reach - 0.12 * back
        p["x"] += (4 * reach - 3 * back) * n * s.facing
        sx, sy = self.shoulder(p)
        angle = math.atan2(ty - sy, abs(tx - sx) + 1e-6)
        settle = 1 + 0.10 * math.exp(-9 * max(0, tau - 0.3)) * cos(26 * max(0, tau - 0.3))
        length = (UPPER + FORE) * 0.96 * min(1.0, settle * 0.98) * n
        hx, hy = sx + cos(angle) * length * s.facing, sy + sin(angle) * length
        p["hx1"] = mix(p["hx1"], hx, reach) - 9 * back * n * s.facing
        p["hy1"] = mix(p["hy1"], hy, reach) + 10 * back * n
        p["gx"], p["gy"] = 1.0, clamp(angle * 1.5, -1, 1) * reach
        p["head"] -= clamp(angle, -0.5, 0.5) * 0.5 * reach
        return p

    def _cheer(self, i, s, t, u):
        n = self.size
        p = self.stand(s.x1, s.y1, s.facing, t, s.mood)
        length = s.t1 - s.t0
        hops = max(1, round(length / 0.56))
        period = length / hops
        k = min(hops - 1, int((t - s.t0) / period))
        v = clamp((t - s.t0) / period - k)
        # crouch, flight, absorb
        crouch = smooth(v, 0, 0.2) * (1 - smooth(v, 0.2, 0.36)) + smooth(v, 0.78, 0.86) * (
            1 - smooth(v, 0.86, 1))
        w = clamp((v - 0.32) / 0.46)
        rise = (17 + 10 * s.strength) * 4 * w * (1 - w)
        p["y"] += (rise - 13 * crouch) * n
        p["lean"] += 0.16 * crouch - 0.08 * (w > 0) * sin(pi * w)
        p["stretch"] *= 1 - 0.09 * crouch + 0.05 * sin(pi * w)
        for j in (0, 1):
            tip = 0.7 * smooth(v, 0.24, 0.36) * (1 - smooth(v, 0.66, 0.78))
            p[f"fy{j}"] = s.y1 + sole(tip)[1] * n + rise * n + 6 * sin(pi * w) * n * j
            p[f"fx{j}"] += sole(tip)[0] * n * s.facing - 5 * sin(pi * w) * n * j * s.facing
            p[f"pitch{j}"] = tip
            up = smooth(t - s.t0, 0, 0.3) * smooth(s.t1 - t, 0, 0.3)
            wave = 0.22 * sin(t * 15 + j * 1.3) - 0.5 * crouch
            sign = 1 if j else -1
            angle = mix(0.1, sign * (2.62 + wave * 0.8), up)
            self.arm(p, j, angle, mix(0.3, sign * 0.35, up))
        p["head"] -= 0.16 * smooth(u, 0, 0.1)
        return p

    def _hit(self, i, s, t, u):
        n, power = self.size, 0.4 + 0.6 * s.strength
        tau = t - s.t0
        snap = out_cubic(tau / 0.09) * (1 - smooth(u, 0.35, 0.95))
        f = out_cubic(tau / (0.45 * (s.t1 - s.t0)))
        x = mix(s.x0, s.x1, f)
        p = self.stand(x, s.y1, s.facing, t, s.mood)
        p["lean"] -= 0.5 * power * snap
        p["curve"] -= 0.18 * power * snap
        p["head"] -= 0.35 * power * (snap - 0.6 * smooth(tau, 0.08, 0.3) * snap)
        p["y"] -= 9 * power * snap * n
        p["x"] -= 4 * power * snap * n * s.facing
        p["stretch"] *= 1 - 0.08 * snap
        # The rear foot catches the weight, then the front one follows.
        order = (0, 1) if s.facing > 0 else (1, 0)
        for foot, (a, b) in zip(order, ((0.02, 0.28), (0.2, 0.56))):
            home = STANCE * n * (1 if foot else -1)
            v = clamp((u - a) / (b - a))
            wide = -7 * n * s.facing * (1 - smooth(u, 0.75, 0.98)) if foot == order[0] else 0
            p[f"fx{foot}"] = mix(s.x0, s.x1, smooth(v)) + home + wide * smooth(v)
            p[f"fy{foot}"] += 6 * sin(pi * v) * n
            p[f"pitch{foot}"] = 0.4 * sin(pi * v)
        self.arm(p, 0, mix(-0.08, 1.3, snap), mix(0.25, 0.7, snap))
        self.arm(p, 1, mix(0.12, 1.75, snap), mix(0.32, 0.4, snap))
        p["open"] = mix(p["open"], 0.12, smooth(tau, 0, 0.04) * (1 - smooth(tau, 0.16, 0.3)))
        return p

    def _jump(self, i, s, t, u):
        n = self.size
        length = s.t1 - s.t0
        after = self.segments[i + 1]
        way = 1 if s.x1 > s.x0 else -1
        distance = abs(s.x1 - s.x0)
        flows = after.do in ("walk", "run") and after.facing == s.facing and distance > 40
        wet = s.on == "water"
        entry = self.entry[i]
        speed = 0.0
        if i and i - 1 in self.gaits and self.gaits[i - 1].leaves:
            speed = self.gaits[i - 1].travel.speed(s.t0 - 0.001, 0.001)
        windup = min(0.15, 0.2 * length) if speed else min(0.36, 0.34 * length)
        rest = 0.0 if flows or wet or after.do == "land" else min(0.4, 0.3 * length)
        flight = length - windup - rest
        t1, t2 = s.t0 + windup, s.t0 + windup + flight
        reach = min(12 * n, 0.1 * distance) * way
        x_off, x_on = (s.x0 + speed * windup if speed else s.x0 + reach), s.x1 - reach * 0.6
        p = self.stand(s.x1 if t > t2 else s.x0, s.y0, s.facing, t, s.mood)
        feet = self._feet(entry, s) if entry else self._home(s.x0)
        if wet:
            y_on = s.y1 + 10 * n
        else:
            y_on = s.y1 + HIP * 0.90 * n
        y_off = s.y0 + (HIP + 5.5) * n
        depth = 7 if speed else 20
        if t <= t1:
            v = clamp((t - s.t0) / windup)
            down = smooth(v, 0, 0.6) * (1 - smooth(v, 0.6, 1.0))
            up = smooth(v, 0.58, 1.0)
            p["x"] = mix(s.x0 + speed * (t - s.t0), x_off, up) - 5 * down * n * s.facing
            p["y"] = s.y0 + mix(HIP - 0.7, HIP + 5.5, up) * n - depth * down * n
            p["lean"] = 0.05 + 0.5 * down + 0.12 * up
            p["curve"] = 0.05 + 0.2 * down
            p["head"] = -0.4 * down
            p["stretch"] = 1 - 0.09 * down + 0.09 * up
            for j in (0, 1):
                pitch = 0.95 * up
                if speed and (feet[j] - feet[1 - j]) * way < 0:
                    # Running take-off: the rear leg is already swinging.
                    p[f"fx{j}"] = entry[f"fx{j}"] + (p["x"] - s.x0)
                    p[f"fy{j}"], p[f"pitch{j}"] = entry[f"fy{j}"], entry[f"pitch{j}"]
                    continue
                dx, dy = sole(pitch)
                p[f"fx{j}"], p[f"fy{j}"] = feet[j] + dx * n * s.facing, s.y0 + dy * n
                p[f"pitch{j}"] = pitch
            swing = 1.3 * v if speed else mix(-1.15 * smooth(v, 0, 0.55), 2.3, up)
            self.arm(p, 0, swing - 0.15, 0.3)
            self.arm(p, 1, swing + 0.1, 0.3)
            return p
        if t < t2 or not rest:
            v = clamp((t - t1) / flight)
            lowest = max(y_off, y_on)
            peak = s.height or max(28.0, 0.2 * distance)
            # A parabola through both ends whose top is `peak` above the higher.
            drop = y_on - y_off
            rise = lowest + peak * n - y_off
            a = 2 * rise - drop + 2 * math.sqrt(max(0.0, rise * (rise - drop)))
            p["x"] = mix(x_off, x_on, v)
            p["y"] = y_off + a * v - (a - drop) * v * v
            stride = clamp((distance / n - 60) / 130) if speed else 0.25 * clamp(distance / 100)
            fall = smooth(v, 0.5, 1)
            tuck = sin(pi * clamp(v * 1.05)) ** 0.8
            p["lean"] = 0.17 + 0.16 * tuck - 0.12 * fall
            p["head"] = -0.12
            p["stretch"] = 1 + 0.09 * (1 - smooth(v, 0, 0.3)) + 0.05 * smooth(v, 0.7, 1)
            lead = 1 if s.facing > 0 else 0
            if speed:
                lead = 0 if (feet[0] - feet[1]) * way < 0 else 1
            start = self.memo(("takeoff", i), lambda: self.pose(t1, i))
            for j in (0, 1):
                front = j == lead
                home = (s.x1 + STANCE * n * (1 if j else -1)) - x_on
                foot_drop = s.y1 + ANKLE * n - y_on
                if flows:
                    home = (7 if front else -20) * n * way
                    foot_drop += 0 if front else 13 * n
                if wet:
                    home, foot_drop = (3 if front else -6) * n * way, -41 * n
                mid = (
                    mix(9 if front else -3, 30 if front else -31, stride) * way * n,
                    -mix(25 if front else 33, 27 if front else 22, stride) * n,
                )
                a0, b0 = smooth(v, 0, 0.42), smooth(v, 0.5, 0.97)
                fx = mix(mix(start[f"fx{j}"] - start["x"], mid[0], a0), home, b0)
                fy = mix(mix(start[f"fy{j}"] - start["y"], mid[1], a0), foot_drop, b0)
                p[f"fx{j}"], p[f"fy{j}"] = p["x"] + fx, p["y"] + fy
                p[f"pitch{j}"] = mix(mix(start[f"pitch{j}"], 0.55, a0), -0.1 if not wet else 1.1, b0)
                sign = 1 if j else -1
                high = mix(1.3 if speed else 2.3, sign * mix(1.35, 1.75, stride) + 0.1, smooth(v, 0.05, 0.5))
                self.arm(p, j, mix(high, sign * 0.9 + 0.3, smooth(v, 0.72, 1)), 0.3)
            return p
        p = self.stand(s.x1, s.y1, s.facing, t, s.mood)
        self.absorb(p, (t - t2) / rest, 15 if s.y1 >= s.y0 - 40 else 24, s,
                    flung=1 - smooth(t - t2, 0, 0.22))
        # Continue from the touchdown height and place.
        settle = 1 - smooth(t - t2, 0, 0.12)
        p["y"] += (y_on - (s.y1 + (HIP - 0.7) * n)) * settle
        p["x"] += (x_on - s.x1) * settle
        return p

    def _fall(self, i, s, t, u):
        n = self.size
        tau = t - s.t0
        p = self.stand(s.x1, s.y1, s.facing, t, s.mood)
        top = (self.entry[i]["y"] if self.entry[i] else s.y0 + HIP * n)
        end = s.y1 + (10 * n if s.on == "water" else HIP * 0.88 * n)
        p["x"] = mix(s.x0, s.x1, mix(u, out_cubic(u), 0.6))
        p["y"] = top - (top - end) * u * u
        panic = smooth(u, 0, 0.3)
        p["lean"] = -0.25 * panic + 0.18 * sin(tau * 9) * panic + 0.3 * smooth(u, 0.8, 1)
        p["head"] = 0.25 * panic
        p["stretch"] = 1 + 0.1 * u
        reach = smooth(u, 0.72, 1)
        for j in (0, 1):
            a = tau * 12 + j * pi
            home = s.x1 + STANCE * n * (1 if j else -1)
            p[f"fx{j}"] = mix(p["x"] + (13 * sin(a) + 3) * n * s.facing, home, reach)
            loose = p["y"] - (31 + 6 * cos(a)) * n
            ground = s.y1 + ANKLE * n if s.on != "water" else p["y"] - 42 * n
            p[f"fy{j}"] = mix(loose, max(ground, p["y"] - 43 * n), reach)
            p[f"pitch{j}"] = 0.6 * (1 - reach)
            sign = 1 if j else -1
            self.arm(p, j, sign * (2.1 + 0.6 * sin(tau * 15 + j)), 0.45 * sign)
        return p

    def _swim(self, i, s, t, u):
        n = self.size
        level = self.env.water
        travel = self.memo(("swim", i), lambda: Travel([s]))
        x = travel.at(t)
        c = (t - s.t0) * 1.15
        flat = smooth(t - s.t0, 0, 0.5) * smooth(s.t1 - t, 0, 0.45)
        p = self.float_(s, t, -1)
        base = dict(p)
        surge = 2.2 * sin(4 * pi * c)
        p["x"] = x + surge * n * s.facing * flat
        p["y"] = mix(base["y"], level - (7 - 1.2 * sin(4 * pi * c)) * n, flat)
        p["lean"] = mix(0.16, 1.36 + 0.05 * sin(2 * pi * c), flat)
        p["curve"] = mix(0.05, -0.12, flat)
        p["head"] = -0.85 * flat
        for j in (0, 1):
            kick = sin(t * 17 + j * pi)
            fx = mix(base[f"fx{j}"] - s.x1, -(41 + kick) * s.facing * n + (p["x"] - x), flat)
            fy = mix(base[f"fy{j}"], p["y"] - (4 - 6 * kick) * n, flat)
            p[f"fx{j}"], p[f"fy{j}"] = x + fx, fy
            p[f"pitch{j}"] = mix(base[f"pitch{j}"], 1.45, flat)
            # Crawl: forward over the water, back under it.
            a = 2 * pi * c + j * pi
            sx, sy = self.shoulder(p)
            r = (29 + 3 * cos(a)) * n
            hx, hy = sx + r * cos(a) * s.facing, sy + (r * 0.85 * sin(a)) + 3 * n
            hx, hy = sx + r * cos(a) * s.facing, hy
            p[f"hx{j}"] = mix(base[f"hx{j}"] - s.x1 + x, hx, flat)
            p[f"hy{j}"] = mix(base[f"hy{j}"], hy, flat)
        return p

    def _climb(self, i, s, t, u):
        n = self.size
        prop = self.props[s.prop]
        edge = self.prop_face(s, t)
        ladder = prop.kind == "ladder"
        if ladder:
            edge = self.prop_at(s.prop, t)
        top = s.y1
        hang = edge - 21 * n * s.facing
        low, high = s.y0 + (HIP - 5) * n, top - 14 * n
        climb = max(0.0, high - low)
        # Share of the time spent going up before stepping over the edge.
        share = clamp(climb / (climb + 75 * n), 0, 0.85) if climb > 8 * n else 0.0
        v = clamp(u / share) if share else 1.0
        w = clamp((u - share) / (1 - share))
        moves = max(1, round(climb / (15 * n)))
        c = v * moves
        k = math.floor(c)
        # Each pull is a burst followed by a rest.
        eased = (k + smooth(c - k, 0.08, 0.85)) / moves if share else 1.0
        body = mix(low, high, clamp(eased)) if share else low
        p = self.stand(hang, s.y0, s.facing, t, s.mood)
        p["x"], p["y"] = hang + 2 * sin(c * pi) * n, body
        p["lean"], p["curve"] = 0.14 + 0.06 * cos(c * pi), 0.05
        p["head"] = -0.3
        p["gy"], p["gx"] = 0.8, 0.8

        def hold(first, offset, limb):
            """Grip height: limbs take turns, half a move apart."""
            q = c - offset * limb
            j = math.floor(q / 2)
            f = smooth(q / 2 - j, 0.55, 0.98)
            step = 2 * climb / moves
            return first + step * (j + f) + (step / 2 if limb else 0), sin(pi * f)

        for j in (0, 1):
            y, out = hold(low + 55 * n, 1, j)
            y = min(y, top + 1 * n)
            p[f"hx{j}"] = edge - (2 + 6 * out) * n * s.facing
            p[f"hy{j}"] = y
            y, out = hold(low - 15 * n, 1, 1 - j)
            y = clamp(y, s.y0 + ANKLE * n, top - 16 * n)
            on_wall = smooth(v, 0, 0.12) if share else 0.0
            p[f"fx{j}"] = mix(p[f"fx{j}"], edge - (6 + 5 * out) * n * s.facing, on_wall)
            p[f"fy{j}"] = mix(p[f"fy{j}"], y, on_wall)
            p[f"pitch{j}"] = mix(0.0, -0.75, on_wall)
        if w > 0:
            # Over the edge: press up on the hands, one knee, then stand.
            start = dict(p)
            stand = self.stand(s.x1, s.y1, s.facing, t, s.mood)
            press, over, rise = smooth(w, 0, 0.4), smooth(w, 0.3, 0.72), smooth(w, 0.6, 1)
            p["x"] = mix(mix(start["x"], edge - 9 * n * s.facing, press), s.x1, over)
            p["y"] = mix(mix(start["y"], top + 17 * n, press), stand["y"], rise)
            p["lean"] = mix(mix(start["lean"], 0.75, press), stand["lean"], rise)
            p["curve"] = mix(0.05, 0.25, press) * (1 - rise) + 0.05 * rise
            p["head"] = mix(-0.3, 0, rise)
            grip = 1 - smooth(w, 0.55, 0.85)
            for j in (0, 1):
                p[f"hx{j}"] = mix(stand[f"hx{j}"] - s.x1 + p["x"],
                                  edge + (4 + 5 * j) * n * s.facing, max(grip, 0))
                p[f"hy{j}"] = mix(stand[f"hy{j}"], top + 2 * n, grip)
                a = smooth(w, 0, 0.12)
                p[f"hx{j}"] = mix(start[f"hx{j}"], p[f"hx{j}"], a)
                p[f"hy{j}"] = mix(start[f"hy{j}"], p[f"hy{j}"], a)
                lead = (j == 1) == (s.facing > 0)
                f = smooth(w, 0.22, 0.6) if lead else smooth(w, 0.42, 0.85)
                arc = sin(pi * f)
                fx0, fy0 = start[f"fx{j}"], start[f"fy{j}"]
                # The trailing foot is dragged up with the body first.
                if not lead:
                    fy0 = mix(fy0, max(fy0, top - 26 * n), smooth(w, 0.1, 0.42))
                p[f"fx{j}"] = mix(fx0, stand[f"fx{j}"], smooth(f, 0.35, 1)) - 9 * arc * n * s.facing
                p[f"fy{j}"] = mix(fy0, stand[f"fy{j}"], smooth(f, 0, 0.62)) + 7 * arc * n
                p[f"pitch{j}"] = mix(start[f"pitch{j}"], 0, f) + 0.6 * arc
        return p

    # Joins

    def pose(self, t, index=None):
        i = index if index is not None else max(0, bisect_right(self.starts, t + 1e-9) - 1)
        p = self._raw(i, t)
        entry = self.entry[i]
        if entry and "base" in entry:
            base = entry["base"]
            tau = max(0.0, t - self.segments[i].t0)
            join = 0.45 if self.segments[i].do == "climb" else 0.3
            slow, fast = 1 - smooth(tau, 0, join), 1 - smooth(tau, 0, 0.18)
            if slow > 0:
                # Hands relative to the body, so arms do not lag behind it.
                for key in p:
                    if key in ("flow",):
                        continue
                    delta = entry[key] - base[key]
                    if key[0] == "h" and key[1] in "xy":
                        delta -= entry[key[1]] - base[key[1]]
                        p[key] += delta * slow
                        p[key] += (entry[key[1]] - base[key[1]]) * fast
                    elif key in ("x", "y") or key[0] == "f":
                        p[key] += delta * fast
                    else:
                        p[key] += (delta + self.carry[i].get(key, 0) * tau) * slow
        s = self.segments[i]
        if s.do == "jump" and s.x1 != s.x0:
            length = s.t1 - s.t0
            p["flow"] = (s.x1 - s.x0) / length * 1.1
        return p

    def blink(self, t):
        """1 open, 0 closed. About one blink every three seconds."""
        slot = math.floor(t / 2.7)
        at = slot * 2.7 + 0.5 + 1.7 * (noise(slot + 0.5, self.seed + 11) * 0.5 + 0.5)
        return 1 - (1 - smooth(abs(t - at), 0.02, 0.09))


def build_rigs(params: Params, seed: int) -> dict[str, Rig]:
    staged = stage(params)
    rigs: dict[str, Rig] = {}
    for k, actor in enumerate(params.actors):
        rigs[actor.id] = Rig(params, staged, actor, seed * 31 + k * 101, rigs)
    for rig in rigs.values():
        rig.prepare()
    return rigs
