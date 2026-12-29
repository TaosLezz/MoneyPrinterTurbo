"""Draws the abyss kit. Parameters are documented in kits/abyss.py."""

import math

import numpy as np
from creatures import SPECIES, make
from landmarks import Landmark
from motionlib import handheld, keyed, look_at
from oceanlib import TAU, Clock, Ocean, Seabed, smooth
from silt import Silt

# lid, smile, mouth, slant of the lids: positive lifts the inner corners, as in worry
MOODS = {
    "neutral": (0.10, 0.10, 0.00, 0.00),
    "happy": (0.12, 1.00, 0.35, 0.00),
    "curious": (0.00, 0.25, 0.15, 0.00),
    "afraid": (0.16, -0.70, 0.45, 0.50),
    "sad": (0.42, -0.80, 0.00, 0.55),
    "sleepy": (0.62, 0.05, 0.00, 0.30),
    "asleep": (1.00, 0.10, 0.00, 0.12),
    "awe": (0.00, 0.35, 0.85, 0.00),
}


def closed(keys, duration, loop):
    """[(t, value)] with neighbours added so interpolation has no seam in a loop."""
    keys = [(float(t), v) for t, v in keys]
    if not loop or len(keys) == 1:
        return keys
    keys = [k for k in keys if k[0] < duration - 1e-6]
    before = [(t - duration, v) for t, v in keys]
    after = [(t + duration, v) for t, v in keys]
    return before[-3:] + keys + after[:3]


def course(t, keys):
    """Smooth path through [(time, point)] at an array of times; the ends hold.

    motionlib.spline overshoots when a key holds still or the pace changes a lot,
    which turns an animal around. Limiting the slopes prevents that.
    """
    x = np.array([k[0] for k in keys], float)
    y = np.array([k[1] for k in keys], float)
    if len(x) == 1:
        return np.broadcast_to(y[0], (*np.shape(t), y.shape[1])).copy()
    h = np.diff(x)[:, None]
    d = np.diff(y, axis=0) / h
    m = np.concatenate([d[:1], (h[:-1] * d[1:] + h[1:] * d[:-1]) / (h[:-1] + h[1:]), d[-1:]])
    pace = np.linalg.norm(d, axis=1)
    size = np.linalg.norm(m[1:-1], axis=1)
    limit = 2.2 * np.minimum(pace[:-1], pace[1:])
    m[1:-1] *= (np.minimum(size, limit) / (size + 1e-12))[:, None]
    q = np.clip(np.asarray(t, float), x[0], x[-1])
    i = np.clip(np.searchsorted(x, q, "right") - 1, 0, len(h) - 1)
    u, w = ((q - x[i]) / h[i, 0])[..., None], h[i]
    return (y[i] * (1 + 2 * u) * (1 - u) ** 2 + y[i + 1] * u * u * (3 - 2 * u)
            + w * u * (1 - u) * (m[i] * (1 - u) - m[i + 1] * u))


def blur(values, sigma, loop):
    """Gaussian smoothing along the first axis; the ends hold unless looping."""
    reach = int(3 * sigma) + 1
    k = np.exp(-0.5 * (np.arange(-reach, reach + 1) / max(sigma, 1e-3)) ** 2)
    k /= k.sum()
    n = len(values)
    if loop:  # the last sample repeats the first
        i = np.arange(-reach, n + reach) % (n - 1)
    else:
        i = np.clip(np.arange(-reach, n + reach), 0, n - 1)
    padded = values[i]
    return np.stack([np.convolve(padded[:, c], k, "valid") for c in range(values.shape[1])], 1)


class Track:
    """Where an animal is and how it holds itself, tabulated over the whole shot.

    The table depends on the parameters alone, so any frame can be read from it.
    """

    def __init__(self, waypoints, length, clock, *, tempo=1.0, cruise=1.0, usual=None, heading=0.0,
                 rate=60, seed=0, facing=()):
        self.clock, self.length = clock, length
        n = max(8, int(round(clock.duration * rate)))
        self.t = np.linspace(0, clock.duration, n + 1)
        dt = self.t[1]
        keys = closed([(w["t"], w["at"]) for w in waypoints], clock.duration, clock.loop)
        self.p = course(self.t, keys)
        self.still = len(waypoints) == 1
        rest = np.array([math.cos(math.radians(heading)), math.sin(math.radians(heading)), 0.0])
        velocity = np.gradient(self.p, dt, axis=0)
        if clock.loop:
            velocity[0] = velocity[-1] = (self.p[1] - self.p[-2]) / (2 * dt)
        speed = np.linalg.norm(velocity, axis=1)
        moving = speed > 0.04 * cruise * length
        if moving.any():
            # While it stands still it keeps facing the way it last swam.
            good = np.flatnonzero(moving)
            near = good[np.clip(np.searchsorted(good, np.arange(n + 1), "right") - 1, 0, len(good) - 1)]
            ahead = velocity[near] / speed[near][:, None]
        else:
            ahead = np.repeat(rest[None], n + 1, 0)
        turn_time = min(1.2, 0.16 + 0.035 * length)
        ahead = blur(ahead, turn_time / dt, clock.loop)
        ahead /= np.linalg.norm(ahead, axis=1, keepdims=True) + 1e-9
        self.yaw = np.unwrap(np.arctan2(ahead[:, 1], ahead[:, 0]))
        self.pitch = np.clip(np.arcsin(np.clip(ahead[:, 2], -1, 1)), -0.95, 0.95)
        if facing:
            self._face(facing, dt)
        self.speed = blur(speed[:, None], 0.25 / dt, clock.loop)[:, 0]
        turn, climb = np.gradient(self.yaw, dt), np.gradient(self.pitch, dt)
        if clock.loop:
            for rate_, angle in ((turn, self.yaw), (climb, self.pitch)):
                step = (angle[1] - angle[0] + angle[-1] - angle[-2]) / (2 * dt)
                rate_[0] = rate_[-1] = step
        pace = np.maximum(self.speed, 0.35 * cruise * length)
        self.bend = 0.95 * np.tanh(turn * length / pace / 0.95)
        self.climb = 0.5 * np.tanh(climb * length / pace / 0.5)
        self.roll = -0.6 * np.tanh(turn * (0.35 + 0.9 * min(1, length / 8)) / 0.6)
        effort = self.speed / (cruise * length)
        self.amp = np.clip(0.42 + 0.58 * effort, 0.42, 1.35)
        hz = tempo * ((usual or length) / length) ** 0.6 * np.clip(0.55 + 0.45 * effort, 0.5, 1.9)
        cycles = np.concatenate([[0], np.cumsum((hz[1:] + hz[:-1]) / 2 * dt)])
        if clock.loop:  # paddling fins take two beats per stroke, so the total is even
            cycles *= max(2, 2 * round(cycles[-1] / 2)) / cycles[-1]
        self.cycles = cycles + (seed * 0.37) % 1
        self.mean_speed = float(self.speed.mean())

    def _face(self, facing, dt):
        """Hand the direction over from the path to the given one, the short way round."""
        keys = [(f["t"], (math.radians(f["heading"]), math.radians(f["pitch"]))) for f in facing]
        aim = course(self.t, keys)
        start = keys[0][0]
        share = smooth(start - 0.05, start + 0.55, self.t) if start > 0 else np.ones(len(self.t))
        offset = np.round((aim[0, 0] - np.interp(start, self.t, self.yaw)) / TAU) * TAU
        yaw = self.yaw + (aim[:, 0] - offset - self.yaw) * share
        pitch = self.pitch + (aim[:, 1] - self.pitch) * share
        self.yaw, self.pitch = blur(np.stack([yaw, pitch], 1), 0.06 / dt, False).T

    def at(self, t, table):
        t = np.asarray(t, float)
        if self.clock.loop:
            t = np.mod(t, self.clock.duration)
        if table.ndim == 1:
            return np.interp(t, self.t, table)
        return np.stack([np.interp(t, self.t, table[:, i]) for i in range(table.shape[1])], -1)

    def position(self, t):
        """Position at a time or array of times, carried on straight past both ends."""
        p = self.at(t, self.p)
        if not self.clock.loop and not self.still:
            t = np.asarray(t, float)
            dt = self.t[1]
            for edge, a, b in ((0.0, 0, 1), (self.clock.duration, -2, -1)):
                over = np.minimum(t - edge, 0) if edge == 0 else np.maximum(t - edge, 0)
                p = p + np.asarray(over)[..., None] * (self.p[b] - self.p[a]) / dt
        return p

    def ahead(self, t):
        yaw, pitch = self.at(t, self.yaw), self.at(t, self.pitch)
        return np.stack([np.cos(pitch) * np.cos(yaw), np.cos(pitch) * np.sin(yaw), np.sin(pitch)], -1)


class Actor:
    """Joins a model, its track and its acting."""

    def __init__(self, spec, index, clock, build=True):
        kind = SPECIES[spec["species"]]
        self.spec, self.clock, self.index = spec, clock, index
        self.track = Track(spec["path"], spec["length"], clock, tempo=kind.TEMPO * spec["tempo"],
                           cruise=kind.CRUISE, usual=kind.LENGTH, heading=spec["heading"], seed=index,
                           facing=spec["facing"])
        self.school = spec["species"] == "school"
        options = {}
        if self.school:
            options = {"count": spec["count"], "spread": spec["spread"]}
        if spec["species"] in ("school", "jellyfish", "sea_cucumber"):
            options |= {"color": spec["color"], "accent": spec["accent"]}
        if not self.school:
            options["silhouette"] = spec["silhouette"]
        self.reach = kind.BOX
        self.ground = None  # set once there is a floor to walk on
        self.model = make(spec["species"], spec["id"], spec["length"], index, **options) if build else None
        rng = np.random.default_rng(index + 51)
        # Loose company of the first animal: its own place, timing and way of wandering.
        self.flock = []
        if not self.school and spec["count"] > 1:
            for k in range(1, spec["count"]):
                place = (rng.random(3) - 0.5) * spec["spread"]
                mate = self.model.clone(f"{spec['id']}_{k}") if build else None
                self.flock.append((mate, place, float(rng.uniform(-0.8, 0.8)), int(rng.integers(1000)),
                                   float(rng.uniform(-math.pi, math.pi))))
        gaps = np.cumsum(rng.uniform(1.8, 4.4, 60)) - 0.8
        self.blinks = gaps[(gaps > 0.2) & (gaps < clock.duration - 0.4)]
        self.lean = None
        if spec["species"] == "jellyfish" and not self.track.still:
            # A bell has no front: it keeps its heading and tips slowly the way it drifts,
            # so a bend in the path never swings it round like a pendulum.
            c, s = math.cos(self.track.yaw[0]), math.sin(self.track.yaw[0])
            to = self.track.ahead(self.track.t)[:, :2] @ np.array([[c, -s], [s, c]])
            self.lean = 0.26 * blur(to, 0.9 / self.track.t[1], clock.loop)

    def where(self, t):
        """Position including the idle drift of a hovering animal."""
        p = self.track.position(t)
        sway = self.spec["length"] * (0.05 if self.track.still else 0.012)
        if self.spec["species"] == "bus":
            return p
        t = np.asarray(t, float)
        return p + sway * np.stack([self.clock.wander(t, self.index * 5 + k, 0.17) for k in range(3)], -1)

    def shown(self, t):
        ramp = 0.7
        up = float(smooth(0, ramp, t - self.spec["appear"])) if self.spec["appear"] else 1.0
        if self.spec["vanish"] is not None:
            up *= float(smooth(0, ramp, self.spec["vanish"] - t))
        return up

    def acting(self, t, actors):
        moods = self.spec["moods"]
        lid, smile, mouth, slant = MOODS["neutral"]
        if moods:
            keys = [(m["t"], MOODS[m["mood"]]) for m in moods]
            # A face changes quickly and then holds.
            held = [(keys[0][0], keys[0][1])]
            for (_, old), (at, new) in zip(keys, keys[1:]):
                held += [(max(at, held[-1][0] + 1e-3), old), (at + 0.45, new)]
            lid, smile, mouth, slant = keyed(t, held)
        blink = max((float(1 - abs(t - b - 0.09) / 0.09) for b in self.blinks), default=0)
        across = 0.16 * self.clock.wander(t, self.index + 0.3, 0.23)
        up = 0.12 * self.clock.wander(t, self.index + 0.7, 0.19)
        look = (across, -across, up)
        head = (1.2 * across, up)
        if self.spec["gaze"]:
            to = actors[self.spec["gaze"]].where(t) - self.where(t)
            to = to / (np.linalg.norm(to) + 1e-9)
            f = self.track.ahead(t)
            left = np.array([-f[1], f[0], 0]) / (math.hypot(f[0], f[1]) + 1e-9)
            x, y, z = to @ f, to @ left, to @ np.cross(f, left)
            rest = 0.62  # how far forward the eyes sit
            # An eye that cannot see the target glances straight ahead instead.
            look = tuple(math.atan2(x, max(s, 0.05)) - rest if s > -0.3 else 0.2 for s in (y, -y))
            look = (*look, math.asin(np.clip(z, -1, 1)))
            seen = float(smooth(0, 0.45, t - self.spec["gaze_from"])) if self.spec["gaze_from"] else 1.0
            head = tuple(a + (b - a) * seen for a, b in zip(head, (math.atan2(y, max(x, 0.2)), look[2])))
        startle = 0.0
        if (at := self.spec["startle"]) is not None:
            startle = float(smooth(0, 0.22, t - at) * (1 - 0.75 * smooth(0.9, 2.2, t - at)))
        mouth = max(mouth, self.spec["mouth"])
        if self.spec["mouth_keys"]:
            mouth = keyed(t, [(k["t"], k["value"]) for k in self.spec["mouth_keys"]])
        return {"lid": lid, "smile": smile, "mouth": mouth, "slant": slant, "head": head, "startle": startle,
                "blink": float(smooth(0, 1, blink)), "look": look}

    def glow(self, t):
        level = self.spec["glow"]
        if self.spec["glow_keys"]:
            keys = [(k["t"], k["value"]) for k in self.spec["glow_keys"]]
            level *= keyed(t, closed(keys, self.clock.duration, self.clock.loop))
        return level

    def update(self, t, actors):
        k = self.track
        if self.school:
            avoid = [(actors[a].where, 0.42 * actors[a].spec["length"]) for a in self.spec["avoid"]]

            def path(times):
                return self.where(times), k.ahead(times)

            speed = 0.0 if k.still else max(k.mean_speed, 1e-3)
            self.model.pose(path, t, self.clock, speed, float(k.at(t, k.cycles)), avoid, self.glow(t), self.shown(t))
            return
        keys = [(k["t"], k["value"]) for k in self.spec["lamps_keys"]]
        self.model.lamps = self.spec["lamps"] * (keyed(t, closed(keys, self.clock.duration, self.clock.loop)) if keys else 1.0)
        act = self.acting(t, actors)
        if keys := [(k["t"], k["value"]) for k in self.spec["hide_keys"]]:
            act["hidden"] = float(keyed(t, closed(keys, self.clock.duration, self.clock.loop)))
        if self.spec["species"] == "submersible":
            act |= {"blockers": [a.skin() for a in actors.values() if a.blocks(self)], "ground": self.ground}
        self._pose(self.model, t, t, self.where(t), 0.0, self.index, act)
        for mate, place, late, seed, turn in self.flock:
            at = self.where(t + late) + place
            roam = np.array([self.clock.wander(t, seed + k, 0.13) for k in range(3)])
            at = at + roam * np.array(self.spec["spread"]) * 0.18
            # They all face roughly along the path, or anywhere when hovering.
            self._pose(mate, t, t + late, at, turn * (1.0 if self.track.still else 0.22) + 0.5 * roam[1], seed, act)

    def blocks(self, craft):
        """Big enough to stop the lamps of the craft."""
        return not self.school and self.spec["length"] > 1.5 * craft.spec["length"] and not self.model.object.hide_render

    def skin(self):
        """Some points of the body where it is now, in the world."""
        mesh = self.model.object.data
        p = np.empty(3 * len(mesh.vertices), np.float32)
        mesh.vertices.foreach_get("co", p)
        m = np.array(self.model.object.matrix_world)
        return p.reshape(-1, 3)[::7] @ m[:3, :3].T + m[:3, 3]

    def _pose(self, model, t, when, at, turn, seed, act):
        k = self.track
        yaw = float(k.at(when, k.yaw)) + turn
        pitch, roll = float(k.at(when, k.pitch)), float(k.at(when, k.roll))
        idle = 0.05 * self.clock.wander(t, seed + 0.9, 0.2)
        if self.spec["crawl"] and self.ground:
            at, pitch, roll = self.walk(at, yaw, model)
            idle = 0.0
        if self.lean is not None:
            yaw, act = float(k.yaw[0]) + turn, {**act, "lean": k.at(when, self.lean)}
        model.pose(
            at, yaw + idle * k.still, pitch, roll + idle * 0.6, glow=self.glow(t), shown=self.shown(t),
            cycles=float(k.at(t, k.cycles)) + seed * 0.37 * (seed != self.index), amp=float(k.at(when, k.amp)),
            bend=float(k.at(when, k.bend)), climb=float(k.at(when, k.climb)) * (not self.spec["crawl"]), t=t, **act)

    def walk(self, at, yaw, model):
        """Feet on the ground: height and lean from four points under the body."""
        half = 0.32 * self.spec["length"]
        c, s = math.cos(yaw), math.sin(yaw)
        x = at[0] + half * np.array([c, -c, -s * 0.6, s * 0.6])
        y = at[1] + half * np.array([s, -s, c * 0.6, -c * 0.6])
        h = self.ground(x, y)
        pitch, lean = math.atan2(h[0] - h[1], 2 * half), math.atan2(h[2] - h[3], 1.2 * half)
        return np.array([at[0], at[1], h.mean() + model.FOOT * self.spec["length"]]), pitch, lean


class Descent:
    """Depth over time, and how far the scene appears to sink.

    Real descents of kilometres would blur past, so the visible speed is limited.
    """

    def __init__(self, keys, clock, limit):
        self.clock = clock
        self.keys = closed([(k["t"], math.log1p(k["metres"])) for k in keys], clock.duration, clock.loop)
        self.t = np.linspace(0, clock.duration, 601)
        depth = np.array([self.depth(t) for t in self.t])
        rate = np.diff(depth) / self.t[1]
        self.table = np.concatenate([[0], np.cumsum(limit * np.tanh(rate / limit) * self.t[1])])
        if clock.loop:
            self.table -= self.table[-1] * self.t / clock.duration

    def depth(self, t):
        return math.expm1(keyed(t, self.keys))

    def scroll(self, t):
        return float(np.interp(t, self.t, self.table))

    def speed(self, t):
        return (self.scroll(t + 0.02) - self.scroll(t - 0.02)) / 0.04

    def scroll_at(self, metres):
        """Scroll when the depth is first reached, or beyond the end if it never is."""
        depth = np.array([self.depth(t) for t in self.t])
        hit = np.flatnonzero(depth >= metres - 1e-6 * metres)
        return float(self.table[hit[0]]) if len(hit) else float(self.table[-1]) + metres - depth[-1]


class Rig:
    """Camera from keys, optionally carried by an animal."""

    def __init__(self, p, clock, actors, width, height):
        self.p, self.clock, self.actors = p, clock, actors
        self.eye = closed([(k["t"], k["at"]) for k in p["camera"]], clock.duration, clock.loop)
        self.look = closed([(k["t"], k["look"]) for k in p["camera"]], clock.duration, clock.loop)
        self.width, self.height = width, height

    def base(self, t):
        if not self.p["follow"]:
            return np.zeros(3)
        track = self.actors[self.p["follow"]].track
        # A window around now: the camera has weight and ignores each tail beat.
        lag = np.linspace(-0.35, 0.35, 9)
        weight = 1 + np.cos(np.pi * lag / 0.4)
        return (track.position(t + lag) * weight[:, None]).sum(0) / weight.sum()

    def at(self, t):
        base = self.base(t)
        eye, look = base + course(t, self.eye), base + course(t, self.look)
        if amount := self.p["handheld"]:
            if self.clock.loop:
                eye = eye + amount * 0.8 * np.array([self.clock.wander(t, 61 + k, 0.4) for k in range(3)])
            else:
                eye = eye + handheld(t, 5, amount)
        return eye, look


def clearings(actors, rig, clock, params):
    """Places the camera or an animal passes near the floor, to keep free of props."""
    spots, keep = [], []
    room = 0.55 * params["scale"]
    if params["clearings"]:
        return [(*c["at"][:2], c["radius"], c["at"][2]) for c in params["clearings"]], keep
    for t in np.linspace(0, clock.duration, 28):
        eye, look = rig.at(t)
        spots.append((eye[0], eye[1], room, eye[2] - 0.5 * room))
        for u in (0.25, 0.5):  # the line of sight, so nothing tall blocks the subject
            q = eye + (look - eye) * u
            spots.append((q[0], q[1], room * 0.8, q[2] - 0.6 * room))
        for a in actors.values():
            if a.school:
                continue
            if a.spec["crawl"]:
                q, pad = a.where(t), a.spec["length"] * 0.8 + 0.5 * max(a.spec["spread"][:2]) * bool(a.flock)
                keep.append((q[0], q[1], pad))
                continue
            q, reach = a.where(t), a.reach[0] * a.spec["length"]
            spots.append((q[0], q[1], 0.5 * a.spec["length"] + 0.1 * room, q[2] - 0.6 * reach))
    return spots, keep


def build(ctx):
    import bpy
    from mathutils import Matrix

    p = ctx["params"]
    clock = Clock(ctx["duration"], p["loop"])
    ocean = Ocean(ctx, clock, visibility=p["visibility"], scale=p["scale"], rays=p["rays"], snow=p["snow"],
                  sparks=p["sparks"], fill=p["fill"], key=p["key"], headlight=p["headlight"],
                  caustics=p["caustics"], bloom=p["bloom"])
    actors = {c["id"]: Actor(c, i, clock) for i, c in enumerate(p["creatures"])}
    rig = Rig(p, clock, actors, ctx["width"], ctx["height"])
    descent = Descent(p["depth"], clock, p["rush"] * p["scale"])

    data = bpy.data.cameras.new("camera")
    camera = bpy.data.objects.new("camera", data)
    scene = bpy.context.scene
    scene.collection.objects.link(camera)
    scene.camera = camera
    data.lens = p["lens_mm"]
    nearest = min((np.linalg.norm(np.subtract(k["at"], k["look"])) for k in p["camera"]), default=1)
    data.clip_start, data.clip_end = max(0.002, nearest * 0.02), p["visibility"] * 12 + nearest * 4
    if p["fstop"]:
        data.dof.use_dof, data.dof.aperture_fstop = True, p["fstop"]

    floor = None
    if p["environment"] != "open_water":
        spots, keep = clearings(actors, rig, clock, p)
        spots = [(x, y, r, top - p["floor"]) for x, y, r, top in spots]
        middle = np.mean([rig.at(t)[1][:2] for t in np.linspace(0, clock.duration, 9)], 0)
        if p["clearings"]:
            middle = np.mean([c["at"][:2] for c in p["clearings"]], 0)
        floor = Seabed(p["environment"], ctx, clock, scale=p["scale"], visibility=p["visibility"],
                       centre=middle, clear=spots, keep=keep, glow=p["glow"], density=p["density"])
        for actor in actors.values():
            actor.ground = lambda x, y: floor.height(x, y) + floor.root.location.z
    landmarks = [Landmark(spec, course, ctx["seed"]) for spec in p["landmarks"]]
    silt = Silt(floor, p["dust"], ctx["seed"]) if p["dust"] else None
    landed = descent.scroll_at(p["floor_depth"]) if p["floor_depth"] else None
    glow_keys = closed([(k["t"], k["value"]) for k in p["glow_keys"]], clock.duration, clock.loop)

    spark_keys = closed([(k["t"], k["value"]) for k in p["sparks_keys"]], clock.duration, clock.loop)

    shade_keys = closed([(k["t"], k["value"]) for k in p["shade_keys"]], clock.duration, clock.loop)
    sun_keys = closed([(k["t"], k["value"]) for k in p["daylight"]], clock.duration, clock.loop)

    def update(frame, t):
        depth, scroll = descent.depth(t), descent.scroll(t)
        if floor:  # before the animals, which may be walking on it
            z = p["floor"] - (landed - scroll if landed is not None else 0.0)
            floor.update(t, z, keyed(t, glow_keys) if glow_keys else 1.0)
        if spark_keys and ocean.sparks:
            ocean.sparks_light.default_value = keyed(t, spark_keys)
        for landmark in landmarks:
            landmark.update(t)
        if silt:
            silt.update(t)
        # The craft last: its beams end at the animals in front of it.
        for actor in sorted(actors.values(), key=lambda a: a.spec["species"] == "submersible"):
            actor.update(t, actors)
        eye, look = rig.at(t)
        matrix = np.eye(4)
        matrix[:3, :3], matrix[:3, 3] = look_at(eye, look), eye
        camera.matrix_world = Matrix(matrix)
        if p["fstop"]:
            focus = actors[p["follow"]].where(t) if p["follow"] else look
            data.dof.focus_distance = float(np.linalg.norm(focus - eye))
        sun = keyed(t, sun_keys) if sun_keys else 1.0
        dawn = bool(sun_keys) and keyed(t + 0.05, sun_keys) > keyed(t - 0.05, sun_keys)
        ocean.update(t, max(0.5, depth - eye[2]), eye, scroll, depth, look, sun, descent.speed(t), dawn, keyed(t, shade_keys) if shade_keys else 0.0)

    return update


__all__ = ["Actor", "Descent", "Rig", "Track", "TAU", "build", "closed"]
