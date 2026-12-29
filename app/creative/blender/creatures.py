"""Procedural sea animals. All geometry and skins are original.

A body is lofted from anatomical profiles measured along the animal: half width,
height above and below the widest line, and how boxy the section is. Profiles are
in body lengths; ``length`` gives the real size in metres. +X is forward, +Z up.

Motion bends a spine. Every vertex hangs from a point ``s`` (0 snout, 1 tail) and
moves with the frame there, so sections rotate and keep their shape instead of
shearing. Everything is a function of the state passed to ``pose``.
"""

import copy
import math

import numpy as np
from motionlib import swim, swim_angle
from oceanlib import (
    TAU, Surface, fbm, grid_faces, linear, make_mesh, move_mesh, pchip, rgba, smooth,
)

try:
    import bpy
    from mathutils import Matrix, Vector
except ModuleNotFoundError:  # the app and its tests use the numbers only
    bpy = None

# ---------------------------------------------------------------- lofting


class Loft:
    """Body surface from rows of (s, half width, top, bottom, widest z, n top, n bottom)."""

    def __init__(self, rows, rings=120, around=72, warp=None):
        self.rows = np.array(rows, float)
        self.rings, self.around, self.warp = rings, around, warp
        even = np.linspace(0, 1, rings)
        self.s = self.rows[-1, 0] * (0.55 * even**2 + 0.45 * even)
        self.s[1:4] = self.s[4] * np.array([0.06, 0.25, 0.56])

    def at(self, s, v):
        """Point for v from 0 (belly) through 0.5 (back) to 1 (belly)."""
        q, knots = np.sqrt(np.clip(s, 0, None)), np.sqrt(self.rows[:, 0])
        w, top, bottom, mid, nt, nb = (pchip(knots, self.rows[:, i], q) for i in range(1, 7))
        a = TAU * np.asarray(v)
        c, d = -np.cos(a), np.sin(a)
        n = np.where(c > 0, nt, nb)
        y = w * np.sign(d) * np.abs(d) ** (2 / n)
        z = mid + np.where(c > 0, top, bottom) * np.sign(c) * np.abs(c) ** (2 / n)
        p = np.stack(np.broadcast_arrays(s, y, z), -1)
        return p if self.warp is None else self.warp(s, v, p)

    def surface_y(self, s, z):
        """Left-side skin point at a height, used to seat eyes and fins."""
        v = np.linspace(0.02, 0.5, 400)
        p = self.at(np.full_like(v, s), v)
        return p[np.argmin(np.abs(p[:, 2] - z))]


class Part:
    """Vertices hanging from the spine. ``local(state)`` gives (forward, left, up)."""

    def __init__(self, s, local, faces, mat, uv=None):
        self.s, self.faces, self.mat = np.asarray(s, float), faces, mat
        self.local = local if callable(local) else (lambda state, p=np.asarray(local, float): p)
        self.uv = np.zeros((len(self.s), 2)) if uv is None else np.asarray(uv, float)


def loft_part(loft, mat):
    v = np.linspace(0, 1, loft.around + 1)
    s, v = np.meshgrid(loft.s, v, indexing="ij")
    p = loft.at(s, v).reshape(-1, 3)
    rest = p.copy()
    rest[:, 0] = 0
    return Part(p[:, 0], rest, [grid_faces(loft.rings, loft.around + 1)], mat,
                np.stack([s.ravel() / loft.s[-1], v.ravel()], 1))


def tube(points, radius, sides=8, flat=1.0):
    """Ring vertices around polylines (..., n, 3); radius broadcasts to (..., n)."""
    points = np.asarray(points, float)
    along = np.gradient(points, axis=-2)
    along /= np.linalg.norm(along, axis=-1, keepdims=True) + 1e-12
    # One reference per line, the axis it stays farthest from, so rings never twist.
    worst = np.abs(along).max(-2, keepdims=True)
    ref = np.eye(3)[worst.argmin(-1)]
    side = np.cross(along, ref)
    side /= np.linalg.norm(side, axis=-1, keepdims=True) + 1e-12
    up = np.cross(side, along)
    a = np.linspace(0, TAU, sides, endpoint=False)
    ring = np.cos(a)[:, None] * side[..., None, :] + flat * np.sin(a)[:, None] * up[..., None, :]
    return points[..., None, :] + ring * np.asarray(radius)[..., None, None]


def fin_part(s, root, span_dir, normal, span, lead, trail, thick, mat, flap=None, rows=18,
             cols=13):
    """A flexible foil. ``lead`` and ``trail`` give the chord edges over the span 0-1.

    ``flap(state)`` returns (base, amplitude, lag, twist, phase): the fin beats about
    its root and the tip follows ``lag`` radians later, so it curls through the water.
    """
    u, n = np.array(span_dir, float), np.array(normal, float)
    u /= np.linalg.norm(u)
    n -= u * (n @ u)
    n /= np.linalg.norm(n)
    r = 1 - (1 - np.linspace(0, 1, rows)) ** 1.5
    # Closed section: leading edge, upper side, trailing edge, lower side.
    a = np.linspace(0, TAU, 2 * cols - 2, endpoint=False)
    c = 0.5 - 0.5 * np.cos(a)
    foil = np.sign(np.sin(a)) * 2.6 * np.sqrt(c) * (1 - c)
    rr, cc = np.meshgrid(r, c, indexing="ij")
    close = np.sqrt(np.clip(1 - rr**6, 0, 1))
    le, te = lead(rr) * close, trail(rr) * close
    chord = le + (te - le) * cc
    body = foil[None] * thick * np.sqrt(np.clip(1 - rr**2, 0, 1)) * 0.5
    root = np.array(root, float)

    def local(state):
        base, amp, lag, twist, phase = flap(state) if flap else (0, 0, 0, 0, 0)
        turn = base * (0.35 + 0.65 * r) + amp * np.sin(phase - lag * r) * (0.45 + 0.55 * r)
        axis = np.cos(turn)[:, None] * u + np.sin(turn)[:, None] * n
        face = np.cos(turn)[:, None] * n - np.sin(turn)[:, None] * u
        mid = (axis[1:] + axis[:-1]) / 2 * (np.diff(r) * span)[:, None]
        line = np.concatenate([[[0, 0, 0]], np.cumsum(mid, 0)])
        pitch = (twist * r)[:, None]
        lift = body + chord * np.sin(pitch)
        out = root + line[:, None] + face[:, None] * lift[..., None]
        out[..., 0] += chord * np.cos(pitch)
        return out.reshape(-1, 3)

    return Part(np.full(rr.size, s), local, [grid_faces(rows, len(a), wrap=True)], mat,
                np.stack([rr.ravel(), cc.ravel()], 1))


def wave_phase(state, s):
    """Phase of the body wave at s: offset is its sine, water drag its cosine."""
    return TAU * (s / state["wave"] - state["cycles"])


def median_fin(base, tip, mat, thick=0.004, rows=16, cols=22, flex=0.0, lag=0.6, ragged=0.0):
    """A fin in the midline plane whose rays follow the body wave with a delay.

    ``base`` and ``tip`` map 0-1 along the fin to (s, z). ``flex`` is the sideways
    whip of the tip in body lengths.
    """
    c, r = np.meshgrid(np.linspace(0, 1, cols), np.linspace(0, 1, rows), indexing="ij")
    b, e = (np.stack(np.broadcast_arrays(*f(c)), -1) for f in (base, tip))
    p = b + (e - b) * r[..., None]
    if ragged:
        p = p + (e - b) * (ragged * r**3 * np.abs(np.sin(c * 21)))[..., None]
    s, z, r, c = (a.ravel() for a in (p[..., 0], p[..., 1], r, c))
    half, count = thick * (1 - 0.85 * r), len(s)

    def local(state):
        y = flex * state["amp"] * r**1.6 * np.cos(wave_phase(state, s) + lag * r)
        y = y - state["bend"] * 0.06 * r**2
        zero = np.zeros(count)
        return np.concatenate([np.stack([zero, y + half, z], 1), np.stack([zero, y - half, z], 1)])

    faces = [grid_faces(cols, rows), grid_faces(cols, rows, count, flip=True)]
    return Part(np.tile(s, 2), local, faces, mat, np.tile(np.stack([r, c], 1), (2, 1)))


def dome(radius, cap=math.pi, rows=14, cols=28, start=0.0):
    """Sphere cap around +Y, as (points, faces)."""
    a, b = np.meshgrid(np.linspace(start, cap, rows), np.linspace(0, TAU, cols, endpoint=False),
                       indexing="ij")
    p = np.stack([np.sin(a) * np.cos(b), np.cos(a), np.sin(a) * np.sin(b)], -1) * radius
    return p.reshape(-1, 3), grid_faces(rows, cols, wrap=True, flip=True)


# ---------------------------------------------------------------- skins


def paint(name, loft, brush, size=(2048, 1024)):
    """Skin image from ``brush(s, v, xyz)`` returning sRGB colour and a 0-1 height."""
    w, h = size
    s = np.repeat(np.linspace(0, loft.s[-1], w)[None], h, 0)
    v = np.repeat(np.linspace(0, 1, h)[:, None], w, 1)
    color, height = brush(s, v, loft.at(s, v))
    data = np.empty((h, w, 4), np.float32)
    data[..., :3] = np.clip(color, 0, 1)
    data[..., 3] = np.clip(height, 0, 1)
    image = bpy.data.images.new(name, w, h, alpha=True)
    image.alpha_mode = "CHANNEL_PACKED"
    image.pixels.foreach_set(data.ravel())
    image.pack()
    return image


def srgb(hexa):
    return np.array([int(hexa[i : i + 2], 16) / 255 for i in (1, 3, 5)], np.float32)


def blend(a, b, k):
    k = np.asarray(k)[..., None]
    return a * (1 - k) + b * k


def half_turn(v):
    """0 at the belly, 0.5 at the back, for both sides."""
    return np.where(v > 0.5, 1 - v, v)


def skin(name, image=None, color=(0.5, 0.5, 0.5), *, rough=0.42, coat=0.3, bump=0.02,
         detail=0.0, detail_scale=60.0, sss=0.0, sss_color=(1, 0.3, 0.2), glow=0.0,
         glow_from=0.0, spots=None):
    """Wet skin. The painted height and a fine noise both drive the bump."""
    m = Surface(name)
    n = m.n
    height = None
    if image:
        tex = m.mat.node_tree.nodes.new("ShaderNodeTexImage")
        tex.image, tex.interpolation, tex.extension = image, "Cubic", "EXTEND"
        n.put(tex.inputs[0], n.add("ShaderNodeUVMap", uv_map="uv"))
        color, height = tex.outputs["Color"], tex.outputs["Alpha"]
    else:
        color = rgba(color)
    if detail:
        fine = n.noise(n.attr("rest", "Vector"), detail_scale, 5.0, 0.6)
        shade = n.mix(n.range(fine, 0.3, 0.7), (0.5, 0.5, 0.5, 1), (1.25, 1.25, 1.25, 1))
        color = n.mix(detail, color, shade, "MULTIPLY")
        fine = n.math("MULTIPLY", fine, 0.25)
        height = fine if height is None else n.math("ADD", height, fine)
    if spots:  # (cells per body length, colour)
        cell = n.add("ShaderNodeTexVoronoi", {
            "Vector": n.attr("rest", "Vector"), "Scale": spots[0], "Randomness": 0.7}, "Distance")
        color = n.mix(n.range(cell, 0.30, 0.20), color, rgba(spots[1]))
    inputs = {"Base Color": color, "Roughness": rough, "Coat Weight": coat, "Coat Roughness": 0.18,
              "Subsurface Weight": sss, "Subsurface Radius": sss_color, "Subsurface Scale": 0.04}
    if glow:
        level = n.math("MAXIMUM", n.math("SUBTRACT", m.glow, glow_from), 0.0)
        # Squared, so that bands and shading survive on a body that shines.
        inputs |= {"Emission Color": n.vec("MULTIPLY", color, color), "Emission Strength": n.math("MULTIPLY", level, glow)}
    if height is not None:
        inputs["Normal"] = n.add("ShaderNodeBump", {"Strength": 0.7, "Distance": bump,
                                                    "Height": height})
    return m.finish(n.add("ShaderNodeBsdfPrincipled", inputs), color)


def fin_skin(name, inner, outer, *, rays=26.0, alpha=0.86, glow=0.0, rough=0.4, streak=0.35, burst=0.0):
    """Thin fin: rays, a coloured edge and light passing through it. ``burst`` is the extra
    light for every step of glow above 1.5."""
    m = Surface(name)
    n = m.n
    split = n.add("ShaderNodeSeparateXYZ", {0: n.add("ShaderNodeUVMap", uv_map="uv")}).node.outputs
    ray = n.range(n.math("SINE", n.math("MULTIPLY", split[1], rays * TAU)), -0.4, 0.9)
    color = n.mix(n.range(split[0], 0.15, 1.0), rgba(inner), rgba(outer))
    color = n.mix(ray, n.vec("SCALE", color, scale=1 - streak), color)
    front = n.add("ShaderNodeBsdfPrincipled", {
        "Base Color": color, "Roughness": rough, "Coat Weight": 0.2, "Emission Color": rgba(outer),
        "Emission Strength": n.math("ADD", n.math("MULTIPLY", m.glow, glow), n.math(
            "MULTIPLY", n.math("MAXIMUM", n.math("SUBTRACT", m.glow, 1.5), 0.0), burst))})
    shader = n.add("ShaderNodeMixShader", {
        0: 0.45, 1: front, 2: n.add("ShaderNodeBsdfTranslucent", {0: color})})
    see = None
    if alpha < 1:
        see = n.math("MULTIPLY", n.range(split[0], 0.45, 1.02, 1.0, alpha * 0.72),
                     n.math("ADD", n.math("MULTIPLY", ray, 0.25), 0.75))
    return m.finish(shader, color, alpha=see)


def plain(name, color, *, rough=0.3, emit=0.0, coat=0.0, metal=0.0, lamp=False):
    """``lamp``: keeps showing while the rest of the animal hides in the dark."""
    m = Surface(name)
    m.shown = m.present if lamp else m.shown
    return m.finish(m.n.add("ShaderNodeBsdfPrincipled", {
        "Base Color": rgba(color), "Roughness": rough, "Coat Weight": coat, "Metallic": metal,
        "Coat Roughness": 0.03, "Emission Color": rgba(color),
        "Emission Strength": m.n.math("MULTIPLY", m.glow, emit)}))


def iris_skin(name, inner, outer, rim):
    """Radial fibres; uv.x runs from the pupil to the edge."""
    m = Surface(name)
    n = m.n
    split = n.add("ShaderNodeSeparateXYZ", {0: n.add("ShaderNodeUVMap", uv_map="uv")}).node.outputs
    turn = n.math("MULTIPLY", split[1], TAU)
    ring = n.add("ShaderNodeCombineXYZ", {0: n.math("SINE", turn), 1: n.math("COSINE", turn),
                                          2: n.math("MULTIPLY", split[0], 0.4)})
    fibre = n.range(n.noise(ring, 7.0, 2.0), 0.35, 0.65)
    color = n.mix(n.range(split[0], 0.45, 0.95), rgba(inner), rgba(outer))
    color = n.mix(n.math("MULTIPLY", fibre, 0.45), color, n.vec("SCALE", color, scale=0.45))
    color = n.mix(n.range(split[0], 0.86, 1.0), color, rgba(rim))
    return m.finish(n.add("ShaderNodeBsdfPrincipled", {
        "Base Color": color, "Roughness": 0.08, "Coat Weight": 1.0, "Coat Roughness": 0.02,
        "Emission Color": color, "Emission Strength": 0.35}))


def glint(soft=False):
    """The light mirrored in an eye: a crisp window, or a ``soft`` glow for a wet dark eye."""
    m = Surface("glint")
    n = m.n
    away = n.add("ShaderNodeSeparateXYZ", {0: n.add("ShaderNodeUVMap", uv_map="uv")}, 0)
    clear = n.range(away, 1.0, 0.05, 0.0, 0.62) if soft else n.range(away, 1.0, 0.55, 0.0, 0.95)
    return m.finish(n.add("ShaderNodeEmission", {0: (0.92, 0.98, 1, 1), 1: 1.1 if soft else 1.6}), alpha=clear)


# ---------------------------------------------------------------- the animal


def _turn(forward, up):
    """Rotation taking +Y toward +X by ``forward`` and toward +Z by ``up``."""
    c, s = math.cos(forward), math.sin(forward)
    a = np.array([[c, s, 0], [-s, c, 0], [0, 0, 1]])
    c, s = math.cos(up), math.sin(up)
    return a @ np.array([[1, 0, 0], [0, c, -s], [0, s, c]])


class Animal:
    """One deforming object. Subclasses fill ``parts`` and the swimming style."""

    LENGTH = 1.0
    AXIS = "lateral"  # how the spine beats: lateral for fish, vertical for whales
    WAVE, HEAD, TAIL, POWER = 1.0, 0.02, 0.10, 2.0
    TEMPO = 1.0  # beats per second when cruising at the default length
    CRUISE = 1.0  # body lengths per second
    CENTRE = 0.4  # the part of the spine that stays on the path
    BOX = (0.3, 0.2)  # height and width in body lengths, for framing and spacing
    REACH = 1.0  # drawn length over nominal length
    FOOT = 0.0  # how far the feet hang below the path point, for crawlers

    @classmethod
    def behind(cls):
        """Distance from the path point back to the middle of the body."""
        return 0.5 - cls.CENTRE

    def __init__(self, name="animal", length=None, seed=0, **options):
        self.length = float(length or self.LENGTH)
        self.seed, self.options = seed, options
        self.mats, self.parts, self.lights = [], [], []
        self.lamps = 1.0  # how much of its light reaches other things
        self.model()
        if options.get("silhouette"):
            self.mats = [plain("silhouette", (0.006, 0.012, 0.018), rough=1.0)] * len(self.mats)
        self.object = self._assemble(name)

    def clone(self, name):
        """Another individual with its own mesh, sharing shape code and materials."""
        other = copy.copy(self)
        other.object = bpy.data.objects.new(name, self.object.data.copy())
        bpy.context.scene.collection.objects.link(other.object)
        return other

    def mat(self, material):
        self.mats.append(material)
        return len(self.mats) - 1

    def model(self):
        raise NotImplementedError

    def _assemble(self, name):
        state = self.state()
        self.anchor = np.concatenate([p.s for p in self.parts])
        faces, index, start = [], [], 0
        for part in self.parts:
            for f in part.faces:
                faces.append(np.asarray(f) + start)
                index.append(np.full(len(f), part.mat))
            start += len(part.s)
        rest = np.concatenate([p.local(state) for p in self.parts])
        rest[:, 0] += self.anchor
        return make_mesh(name, self.shape(state), faces, self.mats, np.concatenate(index),
                         np.concatenate([p.uv for p in self.parts]), {"rest": rest})

    def state(self, **given):
        """cycles: tail beats so far; amp: effort; bend: left turn over one body length;
        climb: the same in pitch; t: seconds; look: gaze (left eye forward, right eye
        forward, up) from rest; head: turn to the left and up; the rest is acting: blink,
        lid, smile, slant of the lids, startle from 0 to 1, and mouth from -1, shut, to 1; up: the world's up in
        body axes."""
        base = {"cycles": 0.0, "amp": 1.0, "bend": 0.0, "climb": 0.0, "t": 0.0, "look": (0.0, 0.0, 0.0),
                "blink": 0.0, "lid": 0.0, "smile": 0.0, "mouth": 0.0, "slant": 0.0,
                "head": (0.0, 0.0), "startle": 0.0, "wave": self.WAVE, "up": (0.0, 0.0, 1.0),
                "reach": (1.0, 1.0)}
        base.update(given)
        return base

    def spine(self, state):
        """Table of points and frames along s."""
        s = np.linspace(-0.05, 1.35, 281)
        beat = {"wavelength": self.WAVE, "frequency": 1.0, "amp_head": self.HEAD * state["amp"],
                "amp_tail": self.TAIL * state["amp"], "power": self.POWER}
        wave = -np.asarray(swim_angle(np.clip(s, 0, None), state["cycles"], **beat))
        yaw = -state["bend"] * (s - self.CENTRE)
        pitch = -state["climb"] * (s - self.CENTRE)
        if self.AXIS == "lateral":
            yaw = yaw + wave
        else:
            pitch = pitch + wave
        cp, sp, cy, sy = np.cos(pitch), np.sin(pitch), np.cos(yaw), np.sin(yaw)
        ahead = np.stack([cp * cy, cp * sy, sp], 1)
        left = np.stack([-sy, cy, 0 * sy], 1)
        above = np.cross(ahead, left)
        step = (ahead[1:] + ahead[:-1]) / 2 * (s[1] - s[0])
        p = np.concatenate([[[0, 0, 0]], np.cumsum(-step, 0)])
        p -= [np.interp(self.CENTRE, s, p[:, i]) for i in range(3)]
        p[:, 1 if self.AXIS == "lateral" else 2] += swim(self.CENTRE, state["cycles"], **beat)
        return s, p, ahead, left, above

    def shape(self, state):
        s, p, *frames = self.spine(state)
        x = (self.anchor - s[0]) / (s[1] - s[0])
        i = np.clip(x.astype(int), 0, len(s) - 2)
        f = (x - i)[:, None]
        local = np.concatenate([part.local(state) for part in self.parts])
        out = p[i] * (1 - f) + p[i + 1] * f
        for axis, table in enumerate(frames):
            out = out + (table[i] * (1 - f) + table[i + 1] * f) * local[:, axis : axis + 1]
        return out * self.length

    def pose(self, position, heading=0.0, pitch=0.0, roll=0.0, glow=1.0, shown=1.0, hidden=0.0, **state):
        """Radians: heading turns left about Z, pitch lifts the nose, roll dips the right side.
        ``hidden`` fades the body into the water but not the lamp it carries."""
        self.object.hide_render = shown <= 0.001
        if self.object.hide_render:
            return
        turn = Matrix.Rotation(heading, 4, "Z") @ Matrix.Rotation(-pitch, 4, "Y")
        turn = turn @ Matrix.Rotation(roll, 4, "X")
        state["up"] = tuple(turn.transposed().to_3x3() @ Vector((0, 0, 1)))
        move_mesh(self.object, self.shape(self.state(**state)))
        self.object.matrix_world = Matrix.Translation([float(c) for c in position]) @ turn
        self.object.color = (glow, shown, 0, shown * (1 - hidden))
        for lamp, power, where, start, aim in self.lights:
            lamp.data.energy = power * self.lamps * max(0.0, glow - start) * shown * self.length**2
            if aim is not None:
                ahead = turn.to_3x3() @ Vector([float(c) for c in aim])
                lamp.rotation_euler = ahead.to_track_quat("-Z", "Y").to_euler()
            point = where(self.state(**state)) * self.length
            lamp.location = self.object.matrix_world @ Vector([float(c) for c in point])

    def light(self, color, power, where, size=0.05, start=0.0, aim=None, wide=0.7):
        """A lamp the animal carries, lit from the glow ``start`` up. ``where(state)`` is in
        body lengths, body axes; ``aim`` makes it a spot ``wide`` radians across."""
        data = bpy.data.lights.new("glow", "SPOT" if aim is not None else "POINT")
        if aim is not None:
            data.spot_size, data.spot_blend = wide, 1.0
        data.color, data.shadow_soft_size = [float(c) for c in color], size * self.length
        lamp = bpy.data.objects.new("glow", data)
        bpy.context.scene.collection.objects.link(lamp)
        self.lights.append((lamp, power, where, start, aim))

    def eye(self, s, z, radius, mats, *, bulge=0.45, tilt=0.12, forward=0.15, iris=0.74, pupil=0.44,
            lids=None, lash=None, drowse=0.0, glints=((0.16, 0.22, 0.34), (0.075, -0.20, -0.26))):
        """Both eyes: ball, iris and pupil that turn with ``look``, glints and lids.
        ``drowse`` is how far the upper lid hangs at rest; a glint is (size, forward, up)."""
        ball, iris_mat, pupil_mat, shine = mats
        y = self.loft.surface_y(s, z)[1]
        pieces = [
            (dome(radius, 2.4), ball, None),
            (dome(radius * 1.012, iris, start=pupil * 0.8), iris_mat, "look"),
            (dome(radius * 1.022, pupil), pupil_mat, "look"),
            *((dome(radius * 1.05, size), shine, at) for size, *at in glints),
        ]
        if lids is not None:
            pieces.append((dome(radius * 1.075, math.pi / 2), lids, "upper"))
            pieces.append((dome(radius * 1.07, math.pi / 2), lids, "lower"))
        if lash is not None:  # a dark line along the edge of the upper lid
            a = np.linspace(math.pi, TAU, 26)
            edge = radius * 1.085 * np.stack([np.cos(a), 0 * a, np.sin(a)], 1)
            thick = radius * 0.052 * np.sqrt(np.clip(1 - np.linspace(-1, 1, 26) ** 4, 0.02, 1))
            pieces.append(((tube(edge, thick, 7).reshape(-1, 3), grid_faces(26, 7, wrap=True)), lash, "upper"))
        for side in (1, -1):
            root = np.array([0, side * (y - radius * (1 - bulge)), z])
            flip = np.array([1, side, 1])
            rest = _turn(forward, tilt)
            # A closed lid lies flatter: the whole eye draws back into the head.
            sink = -0.34 * radius * (rest @ [0, 1, 0]) * flip if lids is not None else np.zeros(3)
            for (p, f), mat, role in pieces:
                a = np.arccos(np.clip(p[:, 1] / np.linalg.norm(p, axis=1), -1, 1))
                turn = np.arctan2(p[:, 2], p[:, 0]) / TAU % 1

                def local(state, p=p, role=role, root=root, flip=flip, rest=rest, side=side, sink=sink):
                    m = rest
                    root = root + sink * float(smooth(0.55, 1.0, max(state["blink"], state["lid"])))
                    if role == "look":
                        across, up = state["look"][0 if side == 1 else 1], state["look"][2]
                        m = rest @ _turn(np.clip(across, -0.45, 0.45), np.clip(up, -0.4, 0.4))
                    elif role == "upper":  # 0 rests above the iris, 1 covers the eye
                        c, d = math.cos(state["slant"]), math.sin(state["slant"])
                        lean = np.array([[c, 0, -d], [0, 1, 0], [d, 0, c]])
                        m = rest @ lean @ _turn(0, 2.45 - 1.36 * max(state["blink"], state["lid"], drowse))
                    elif role == "lower":
                        shut = max(state["blink"], float(smooth(0.7, 1.0, state["lid"])))
                        m = rest @ _turn(0, -2.55 + 0.85 * shut + 0.40 * state["smile"] * (1 - shut))
                    elif role:
                        m = rest @ _turn(*role)
                    return root + (p @ m.T) * flip

                self.parts.append(Part(np.full(len(p), s), local, [f if side == 1 else f[:, ::-1]],
                                       mat, np.stack([a / (a.max() if isinstance(role, tuple) else iris), turn], 1)))


    def eyelids(self, s, z, radius, mat, *, bulge=0.45, wide=0.80, upper=0.50, lower=0.42, reach=4.6):
        """Body skin draped over both eyeballs around an almond opening that ``lid`` closes.
        It shares the body's paint, so the seam does not show. Sizes are in eye radii."""
        seat = self.loft.surface_y(s, z)[1]
        centre = np.array([0, seat - radius * (1 - bulge), z])
        # The skin around the eye as a small table: distance to the side and v.
        side_v = np.linspace(0.02, 0.5, 600)
        k = np.linspace(-reach, reach, 33)
        table = np.empty((33, 33, 2))
        for i, x in enumerate(k):
            skin_line = self.loft.at(np.full(600, s - x * radius), side_v)
            order = np.argsort(skin_line[:, 2])
            for j, data in enumerate((skin_line[:, 1], side_v)):
                table[i, :, j] = np.interp(z + k * radius, skin_line[order, 2], data[order])
        slope = np.gradient(table[..., 0], k[1] - k[0])
        normal = np.array([-slope[0][16, 16] / radius, 1, -slope[1][16, 16] / radius])
        normal /= np.linalg.norm(normal)
        a = np.linspace(0, TAU, 96, endpoint=False)
        u = np.concatenate([[0], np.linspace(0, 1, 40) ** 1.6])[:, None]  # the first row turns inward

        def drape(shut):
            shut = shut * 0.985
            up, down = upper * (1 - shut) - lower * shut, -lower
            arch = np.abs(np.sin(a)) ** 1.25
            edge = np.stack([wide * np.cos(a), np.where(np.sin(a) > 0, up, down) * arch], 1)
            # Shorter toward the corner of the mouth, whose fold the table cannot follow.
            far = reach * (1 - 0.58 * np.exp(-(((a + 0.6) % TAU - 1.0) / 0.55) ** 2))
            rim = far[:, None] * np.stack([np.cos(a), 0.86 * np.sin(a)], 1)
            x, y = np.moveaxis(edge * (1 - u[..., None]) + rim * u[..., None], -1, 0)
            i, j = ((np.clip(c, -reach, reach) + reach) / (k[1] - k[0]) for c in (x, y))
            i0, j0 = (np.clip(c.astype(int), 0, 31) for c in (i, j))
            fi, fj = (i - i0)[..., None], (j - j0)[..., None]
            near = ((table[i0, j0] * (1 - fi) + table[i0 + 1, j0] * fi) * (1 - fj)
                    + (table[i0, j0 + 1] * (1 - fi) + table[i0 + 1, j0 + 1] * fi) * fj)
            base = np.stack([x * radius, near[..., 0], z + y * radius], -1)
            # How far out along the normal the skin must go to lie on the ball.
            d = base - centre
            along = d @ normal
            inside = along**2 - (d**2).sum(-1) + (1.10 * radius) ** 2
            lift = np.where(inside > 0, -along + np.sqrt(np.clip(inside, 0, None)), -radius) / radius
            lift = 0.5 * (lift + np.sqrt(lift**2 + 0.04)) + 0.10 * np.exp(-((x / 1.9) ** 2) - (y / 1.5) ** 2)
            for (rx, ry), deep, thin in (((1.30, 1.05), 0.10, 0.10), ((1.85, 1.62), 0.05, 0.13)):
                ring = np.hypot(x / rx, (y - 0.05) / ry)
                lift -= deep * np.exp(-(((ring - 1) / thin) ** 2)) * smooth(-0.5, 0.5, y + 0.25 * x)
            lift = lift * smooth(0.75, 0.22, u) + 0.010 - 0.030 * smooth(0.55, 1.0, u)
            lift[0] -= 0.30
            return base + lift[..., None] * radius * normal, near[..., 1]

        rest, v = drape(0.0)
        anchor = (s - rest[..., 0]).ravel()
        faces = grid_faces(len(u), len(a), wrap=True)
        quad = rest.reshape(-1, 3)[faces[len(faces) // 2]]
        if np.cross(quad[1] - quad[0], quad[2] - quad[0]) @ normal < 0:
            faces = faces[:, ::-1]
        for side in (1, -1):

            def local(state, side=side):
                p = drape(max(state["blink"], state["lid"]))[0].reshape(-1, 3) * [1, side, 1]
                p[:, 0] += anchor - s
                return p

            uv = np.stack([anchor / self.loft.s[-1], v.ravel() if side == 1 else 1 - v.ravel()], 1)
            self.parts.append(Part(anchor, local, [faces if side == 1 else faces[:, ::-1]], mat, uv))

    def lips(self, lip, z, width, gap, thick, curve, opens, inside="#4a1220", back=0.002):
        """A lip ring around a dark opening at the snout; ``mouth`` opens it."""
        lip, dark = self.mat(lip), self.mat(plain("mouth_inside", linear(inside), rough=0.6))
        a = np.linspace(0, TAU, 40, endpoint=False)
        b = np.linspace(0, TAU, 10, endpoint=False)
        bb = np.repeat(b[None], 40, 0)[..., None]

        def ring(state):
            wide = max(0.0, state["mouth"])
            tall = gap + opens * wide
            glad = max(0.0, state["smile"])
            y = np.cos(a) * width * (1 - 0.3 * wide * (opens > 0.01)) * (1 + 0.35 * glad)
            up = np.sin(a) * tall + z + (0.4 + 0.25 * glad) * width * state["smile"] * (np.cos(a) ** 2 - 0.4)
            return np.stack([-back - curve * y**2 + 0.10 * np.sin(a) * tall, y, up], 1)

        def rim(state):
            out = np.stack([a * 0, np.cos(a), np.sin(a)], 1)[:, None]
            p = ring(state)[:, None] + thick * (np.cos(bb) * out + np.sin(bb) * [1.0, 0, 0])
            return p.reshape(-1, 3)

        def hole(state):
            p = ring(state) + [thick * 0.25, 0, 0]
            return np.concatenate([p, [[thick * 0.05 - back, 0, p[:, 2].mean()]]])

        k = np.arange(10)
        close = np.stack([390 + k, 390 + (k + 1) % 10, (k + 1) % 10, k], 1)
        self.parts.append(Part(np.zeros(400), rim, [grid_faces(40, 10, wrap=True), close], lip))
        k = np.arange(40)
        self.parts.append(Part(np.zeros(41), hole,
                               [np.stack([k, (k + 1) % 40, np.full(40, 40)], 1)], dark))


class HeroFish(Animal):
    """Lumo, an invented reef fish: round, amber, big-eyed, veil fins, cool bands."""

    LENGTH = 0.12
    WAVE, HEAD, TAIL, POWER = 1.15, 0.012, 0.105, 2.2
    TEMPO, CRUISE = 2.2, 1.4
    BOX = (0.62, 0.36)

    PROFILE = [
        # s, half width, top, bottom, widest z, n top, n bottom
        (0.000, 0.000, 0.000, 0.000, -0.018, 2.0, 2.0),
        (0.006, 0.044, 0.045, 0.032, -0.022, 2.0, 2.1),
        (0.030, 0.078, 0.094, 0.066, -0.018, 2.0, 2.1),
        (0.080, 0.106, 0.142, 0.100, -0.010, 2.0, 2.1),
        (0.170, 0.126, 0.180, 0.135, 0.000, 1.95, 2.1),
        (0.270, 0.131, 0.196, 0.160, 0.002, 1.9, 2.1),
        (0.360, 0.124, 0.200, 0.172, 0.002, 1.85, 2.05),
        (0.460, 0.104, 0.178, 0.158, 0.002, 1.8, 2.0),
        (0.560, 0.075, 0.134, 0.120, 0.002, 1.8, 1.9),
        (0.650, 0.046, 0.086, 0.078, 0.002, 1.8, 1.8),
        (0.720, 0.028, 0.058, 0.054, 0.002, 1.8, 1.8),
        (0.780, 0.016, 0.052, 0.050, 0.002, 1.8, 1.8),
        (0.820, 0.004, 0.054, 0.052, 0.002, 1.8, 1.8),
    ]

    def model(self):
        self.loft = Loft(self.PROFILE, 90, 64)
        body = self.mat(skin("lumo_skin", paint("lumo", self.loft, self.brush), rough=0.36,
                             coat=0.55, bump=0.0009, sss=0.12, sss_color=(1.0, 0.4, 0.15),
                             glow=0.55, glow_from=1.5))
        fins = self.mat(fin_skin("lumo_fin", linear("#ff9a2e"), linear("#ff4f7a"), glow=0.10, burst=0.9))
        lids = self.mat(plain("lumo_lid", linear("#f08a24"), rough=0.38, coat=0.4))
        self.parts.append(loft_part(self.loft, body))
        self.mouth()
        eyes = tuple(self.mat(m) for m in (
            plain("eye_white", linear("#f4f1e6"), rough=0.12, coat=1.0),
            iris_skin("iris", linear("#3fe0d0"), linear("#0b6f9c"), linear("#052338")),
            plain("pupil", (0.002, 0.003, 0.006), rough=0.05, coat=1.0),
            glint(),
        ))
        lash = self.mat(plain("lumo_lash", linear("#5a2412"), rough=0.5))
        self.eye(0.165, 0.040, 0.066, eyes, bulge=0.64, tilt=0.12, forward=0.62, iris=0.86,
                 pupil=0.56, lids=lids, lash=lash)
        self.fins(fins)
        self.light(linear("#ffb45a"), 7.0, lambda state: np.array([0.05, 0, -0.30]), 0.25, start=1.5)

    def mouth(self):
        self.lips(plain("lumo_lip", linear("#f2743a"), rough=0.35, coat=0.5),
                  z=-0.034, width=0.044, gap=0.004, thick=0.0075, curve=4.2, opens=0.022)

    def fins(self, mat):
        loft = self.loft

        def back(c):
            s = 0.20 + 0.50 * c
            return s, loft.at(s, np.full_like(s, 0.5))[..., 2] - 0.008

        def crest(c):
            high = pchip([0, 0.12, 0.35, 0.6, 0.82, 1], [0.215, 0.33, 0.352, 0.28, 0.235, 0.155], c)
            return 0.235 + 0.60 * c, high

        def keel(c):
            s = 0.47 + 0.23 * c
            return s, loft.at(s, np.zeros_like(s))[..., 2] + 0.008

        def under(c):
            return 0.53 + 0.32 * c, -pchip([0, 0.3, 0.7, 1], [0.20, 0.275, 0.235, 0.13], c)

        def stem(c):
            return 0.785 + 0 * c, -0.046 + 0.096 * c

        def sail(c):
            knots = [0, 0.12, 0.5, 0.88, 1]
            return (pchip(knots, [1.10, 1.17, 1.02, 1.17, 1.10], c),
                    pchip(knots, [-0.205, -0.165, 0.002, 0.175, 0.215], c))

        self.parts.append(median_fin(back, crest, mat, 0.004, 18, 40, 0.020, 0.6, 0.05))
        self.parts.append(median_fin(keel, under, mat, 0.004, 14, 26, 0.020, 0.6, 0.05))
        self.parts.append(median_fin(stem, sail, mat, 0.005, 24, 40, 0.060, 0.7, 0.04))
        seat = loft.surface_y(0.335, -0.055)[1]
        for side in (1, -1):

            def scull(state, side=side):
                # Pectorals row slowly, harder when the body hangs still.
                still = 1 - min(1.0, state["amp"])
                p = TAU * state["cycles"] * 0.5 + (0.6 if side < 0 else 0)
                return 0.42 + 0.1 * still, 0.34 + 0.26 * still, 1.25, 0.45 * math.sin(p + 1.3), p

            def trail(state):
                return 0.15, 0.16, 1.1, 0.0, TAU * state["cycles"] - 2.2

            self.parts.append(fin_part(
                0.335, [0, side * (seat - 0.006), -0.055], [-0.62, side * 0.62, -0.42],
                [0.45, side * 0.75, 0.42], 0.185,
                lambda r: 0.030 + 0.045 * np.sin(np.pi * r * 0.8),
                lambda r: -0.028 - 0.062 * np.sin(np.pi * r**0.8 * 0.93),
                0.007, mat, scull, 18, 14))
            self.parts.append(fin_part(
                0.36, [0, side * 0.040, -0.150], [-0.55, side * 0.28, -0.80], [0, side, 0.3], 0.135,
                lambda r: 0.018 + 0.012 * r, lambda r: -0.020 - 0.040 * np.sin(np.pi * r * 0.85),
                0.006, mat, trail, 14, 10))

    def brush(self, s, v, p):
        z = p[..., 2]
        mottled = fbm(p, 9, 3, 1) - 0.5
        up = z + mottled * 0.05
        color = blend(srgb("#fff0c9"), srgb("#ffab35"), smooth(-0.135, -0.03, up))
        color = blend(color, srgb("#e8641c"), smooth(0.04, 0.17, up))
        color = blend(color, srgb("#ff7f5c"), 0.75 * smooth(0.15, 0.0, s) * smooth(-0.1, 0.02, z))
        # Three cool bands with soft pale borders, strongest on the back.
        for at, width, lean in ((0.335, 0.020, 0.25), (0.505, 0.017, 0.22), (0.655, 0.013, 0.15)):
            d = np.abs(s - at - lean * (z - 0.02) ** 2 * 6 - mottled * 0.02)
            here = smooth(-0.14, -0.02, z)
            color = blend(color, srgb("#fff3d6"), 0.85 * here * smooth(width + 0.013, width + 0.005, d))
            color = blend(color, srgb("#2c4fb8"), here * smooth(width, width - 0.007, d))
        blush = np.hypot((s - 0.225) / 0.045, (z + 0.065) / 0.032)
        color = blend(color, srgb("#ff6f6a"), 0.55 * smooth(1.0, 0.2, blush))
        # Scales: offset rows, faint, absent on the face.
        row = v * 58
        col = s * 62 + 0.5 * (np.floor(row) % 2)
        f = np.hypot((col % 1) - 0.1, (row % 1 - 0.5) * 0.9)
        scale = smooth(0.62, 0.40, f)
        body = smooth(0.26, 0.36, s) * smooth(0.80, 0.70, s)
        color = color * (1 - 0.16 * body * (1 - scale))[..., None]
        color = blend(color, srgb("#fff2b2"), 0.10 * body * smooth(0.3, 0.1, f))
        gill = np.abs(s - 0.292 + 1.9 * (z + 0.01) ** 2)
        here = smooth(0.115, 0.08, np.abs(z + 0.015))
        color = blend(color, srgb("#b8431a"), 0.6 * here * smooth(0.007, 0.002, gill))
        return color, 0.5 + 0.25 * body * scale - 0.45 * here * smooth(0.010, 0.0, gill)


class BlueWhale(Animal):
    """Balaenoptera musculus, typically about 25 m."""

    LENGTH = 25.0
    AXIS = "vertical"
    WAVE, HEAD, TAIL, POWER = 1.35, 0.008, 0.085, 2.4
    TEMPO, CRUISE = 0.22, 0.16
    BOX = (0.16, 0.26)

    PROFILE = [
        (0.000, 0.0000, 0.0000, 0.0000, -0.006, 2.0, 2.0),
        (0.006, 0.0150, 0.0050, 0.0080, -0.006, 2.2, 2.1),
        (0.020, 0.0270, 0.0100, 0.0160, -0.006, 2.3, 2.1),
        (0.060, 0.0415, 0.0180, 0.0310, -0.005, 2.3, 2.1),
        (0.110, 0.0510, 0.0245, 0.0440, -0.004, 2.2, 2.1),
        (0.165, 0.0570, 0.0330, 0.0530, -0.003, 2.1, 2.1),
        (0.200, 0.0595, 0.0385, 0.0570, -0.002, 2.0, 2.1),
        (0.260, 0.0630, 0.0470, 0.0610, 0.000, 2.0, 2.1),
        (0.340, 0.0650, 0.0545, 0.0620, 0.000, 2.0, 2.05),
        (0.430, 0.0630, 0.0570, 0.0570, 0.000, 2.0, 2.0),
        (0.520, 0.0570, 0.0560, 0.0480, 0.000, 1.95, 2.0),
        (0.610, 0.0470, 0.0510, 0.0390, 0.001, 1.9, 1.95),
        (0.700, 0.0350, 0.0430, 0.0310, 0.002, 1.8, 1.8),
        (0.780, 0.0235, 0.0340, 0.0245, 0.002, 1.7, 1.7),
        (0.860, 0.0140, 0.0250, 0.0185, 0.001, 1.6, 1.6),
        (0.920, 0.0085, 0.0160, 0.0125, 0.000, 1.6, 1.6),
        (0.965, 0.0050, 0.0060, 0.0055, 0.000, 2.0, 2.0),
        (0.985, 0.0010, 0.0010, 0.0010, 0.000, 2.0, 2.0),
    ]
    # The mouth line as v (0.5 is the midline of the back) along s.
    GAPE = ([0, 0.03, 0.08, 0.13, 0.17, 0.195, 0.212], [0.27, 0.315, 0.335, 0.33, 0.305, 0.27, 0.225])
    DORSAL = (0.765, 0.05, 0.013)  # start, chord, height
    DARK, LIGHT, SPOT = "#46617a", "#8fa9b8", "#b9ccd2"

    def model(self):
        self.loft = Loft(self.PROFILE, 170, 112, self.sculpt)
        body = self.mat(skin("whale_skin", paint("whale", self.loft, self.brush, (4096, 2048)),
                             rough=0.40, coat=0.25, bump=0.0022 * self.length, detail=0.35,
                             detail_scale=95))
        limb = self.mat(skin("whale_limb", None, linear(self.DARK), rough=0.42, coat=0.25,
                             bump=0.0004 * self.length, detail=0.6, detail_scale=40))
        self.parts.append(loft_part(self.loft, body))
        self.limbs(limb)
        eyes = tuple(self.mat(m) for m in (
            plain("whale_eye", linear("#1b1512"), rough=0.22, coat=0.35),
            iris_skin("whale_iris", linear("#4a3322"), linear("#2a1b12"), linear("#0b0806")),
            plain("whale_pupil", (0.002, 0.002, 0.003), rough=0.16, coat=0.4), glint(soft=True)))
        # Two thirds of the ball lie inside the head, so the lids are folds and not a bulb.
        self.eye(0.218, -0.0175, 0.0044, eyes, bulge=0.13, forward=0.1, iris=0.9, pupil=0.45,
                 glints=((0.30, 0.10, 0.34),))
        self.eyelids(0.218, -0.0175, 0.0044, body, bulge=0.13, wide=0.86, upper=0.46, lower=0.36)

    def gape(self, s):
        return pchip(*self.GAPE, s)

    def sculpt(self, s, v, p):
        """Lower jaw wider than the rostrum, splash guard, median ridge, dorsal fin."""
        half = half_turn(v)
        head = smooth(0.215, 0.17, s) * smooth(0.0, 0.02, s)
        below = smooth(0.012, -0.012, half - self.gape(s))
        p = p.copy()
        p[..., 1] *= 1 + head * (0.075 * below * smooth(0.02, 0.10, half) - 0.05 * (1 - below))
        mid = np.abs(p[..., 1])
        ridge = np.exp(-((mid / 0.005) ** 2)) * smooth(0.03, 0.09, s) * smooth(0.18, 0.15, s) * 0.0035
        guard = np.exp(-(((s - 0.172) / 0.014) ** 2) - (mid / 0.013) ** 2) * 0.0085
        p[..., 2] += np.where(half > 0.35, ridge + guard, 0)
        at, long, high = self.DORSAL
        x = np.clip((s - at) / long, 0, 1.4)
        shape = high * np.where(x < 1, x**1.3, np.clip(1 - (x - 1) * 6, 0, 1))
        p[..., 2] += np.where(half > 0.40, np.exp(-((mid / 0.0032) ** 2)) * shape, 0)
        return p

    def limbs(self, mat):
        seat = self.loft.surface_y(0.285, -0.030)[1]
        for side in (1, -1):

            def steer(state, side=side):
                slow = TAU * state["cycles"] * 0.5
                return -0.10 + side * 0.5 * state["bend"], 0.09, 0.9, 0.10 * math.sin(slow), slow - 0.8

            def fluke(state):
                # Water drags the blade against the stroke and the tip more so.
                return 0.0, 0.30 * state["amp"], -0.6, 0.0, wave_phase(state, 0.96) + 1.35

            self.parts.append(fin_part(
                0.285, [0, side * (seat - 0.006), -0.030], [-0.62, side * 0.70, -0.34],
                [0.1, side * 0.4, 0.9], 0.125,
                lambda r: 0.017 * (1 - r) ** 0.6 + 0.008 * np.sin(np.pi * r),
                lambda r: -0.017 * np.sqrt(np.clip(1 - r**2.6, 0, 1)) - 0.010 * np.sin(np.pi * r) * (1 - r),
                0.0100, mat, steer, 26, 13))
            self.parts.append(fin_part(
                0.945, [0, -side * 0.002, 0], [-0.36, side, 0], [0, 0, 1], 0.128,
                lambda r: 0.052 * (1 - r) ** 2.2 + 0.030 * np.sin(np.pi * r**0.7) * (1 - 0.35 * r) - 0.004 * r,
                lambda r: (-0.038 * (1 - r) ** 0.55 - 0.006 * np.sin(np.pi * r)
                           + 0.012 * np.exp(-((r / 0.05) ** 2))),
                0.0085, mat, fluke, 30, 13))

    def grooves(self, s, half):
        """Throat pleats from the chin to the navel, only below the mouth line."""
        # They dip under the eye, which sits on smooth skin.
        edge = np.minimum(self.gape(np.clip(s, 0, 0.2)) - 0.075,
                          pchip([0, 0.12, 0.19, 0.24, 0.30, 0.45, 0.56],
                                [0.225, 0.215, 0.160, 0.145, 0.15, 0.12, 0.05], s))
        here = smooth(0.0, 0.015, edge - half) * smooth(0.012, 0.04, s) * smooth(0.575, 0.50, s)
        return here, 0.5 + 0.5 * np.cos(TAU * half * 132)

    def brush(self, s, v, p):
        half, z = half_turn(v), p[..., 2]
        cloud, blotch = fbm(p, 11, 5, 2), fbm(p, 75, 5, 3)
        dark, light = srgb(self.DARK), srgb(self.LIGHT)
        color = blend(dark, light, 0.55 * smooth(0.40, 0.66, cloud))
        color = blend(color, srgb(self.SPOT), 0.55 * smooth(0.50, 0.72, blotch * 0.7 + cloud * 0.3) * smooth(0.12, 0.30, s))
        color = blend(color, dark * 0.72, 0.45 * smooth(0.45, 0.32, blotch))
        color = blend(color, light * 1.08, 0.50 * smooth(0.02, -0.055, z))
        color = blend(color, dark * 0.70, 0.45 * smooth(0.20, 0.10, s) * smooth(-0.03, 0.02, z))
        here, wave = self.grooves(s, half)
        color = color * (1 - 0.42 * here * smooth(0.45, 0.05, wave))[..., None]
        height = 0.55 + 0.35 * here * (wave**0.6 - 0.5) + 0.10 * (blotch - 0.5)
        gape = np.abs(half - self.gape(s)) * 0.30
        head = smooth(0.214, 0.205, s)
        color = blend(color, srgb("#16202b"), 0.9 * head * smooth(0.0020, 0.0008, gape))
        height -= 0.45 * head * smooth(0.0032, 0.0, gape)
        for side in (-1, 1):  # paired blowholes
            across = p[..., 1] - side * (0.0035 + 0.12 * (s - 0.178))
            hole = np.where(half > 0.35, np.hypot((s - 0.186) / 0.010, across / 0.0013), 9)
            color = blend(color, srgb("#10171f"), smooth(1.2, 0.6, hole))
            height -= 0.3 * smooth(1.6, 0.6, hole)
        # A shaded hollow around the eye; the lids are geometry.
        socket = np.hypot((s - 0.218) / 0.0095, (z + 0.0175) / 0.0070)
        color = color * (1 - 0.40 * smooth(1.5, 0.3, socket))[..., None]
        # Creases that ring the eye and thin out over the cheek.
        warp = fbm(p, 40, 4, 6)
        crease = (0.5 + 0.5 * np.cos(TAU * (1.3 * socket + 2.6 * warp))) ** 4
        crease = crease * smooth(0.55, 0.40, warp) * smooth(1.0, 1.5, socket) * smooth(3.2, 1.6, socket)
        color = color * (1 - 0.16 * crease)[..., None]
        height = height - 0.09 * crease
        return color, height


class WhaleShark(Animal):
    """Rhincodon typus, commonly 9-12 m: broad flat head, terminal mouth, spotted columns."""

    LENGTH = 11.0
    WAVE, HEAD, TAIL, POWER = 1.25, 0.010, 0.105, 2.3
    TEMPO, CRUISE = 0.32, 0.22
    BOX = (0.32, 0.36)

    PROFILE = [
        (0.000, 0.000, 0.000, 0.000, 0.000, 2.6, 2.4),
        (0.003, 0.046, 0.013, 0.014, 0.000, 2.6, 2.4),
        (0.015, 0.064, 0.022, 0.024, 0.000, 2.5, 2.4),
        (0.050, 0.075, 0.034, 0.035, 0.000, 2.3, 2.3),
        (0.110, 0.080, 0.047, 0.045, 0.000, 2.1, 2.2),
        (0.190, 0.080, 0.060, 0.054, 0.000, 1.9, 2.2),
        (0.280, 0.077, 0.069, 0.059, 0.000, 1.8, 2.2),
        (0.380, 0.070, 0.068, 0.056, 0.000, 1.75, 2.1),
        (0.480, 0.058, 0.058, 0.047, 0.000, 1.75, 2.0),
        (0.580, 0.045, 0.046, 0.036, 0.000, 1.75, 1.9),
        (0.680, 0.031, 0.033, 0.026, 0.001, 1.75, 1.8),
        (0.760, 0.020, 0.022, 0.018, 0.002, 1.7, 1.7),
        (0.820, 0.012, 0.016, 0.014, 0.004, 1.7, 1.7),
        (0.865, 0.004, 0.012, 0.010, 0.008, 1.7, 1.7),
    ]
    RIDGES = (0.445, 0.375, 0.305)

    def model(self):
        self.loft = Loft(self.PROFILE, 150, 128, self.sculpt)
        body = self.mat(skin("shark_skin", paint("shark", self.loft, self.brush, (4096, 2048)),
                             rough=0.45, coat=0.2, bump=0.0015 * self.length, detail=0.25,
                             detail_scale=120))
        limb = self.mat(skin("shark_fin", None, linear("#4b6475"), rough=0.45, coat=0.2,
                             bump=0.0003 * self.length, detail=0.4, detail_scale=60,
                             spots=(62, linear("#d5e2e2"))))
        self.parts.append(loft_part(self.loft, body))
        self.lips(plain("shark_lip", linear("#8ea2ab"), rough=0.5), z=-0.003, width=0.056,
                  gap=0.0075, thick=0.0030, curve=3.2, opens=0.0095, inside="#0c1218", back=0.0005)
        black = self.mat(plain("shark_eye", (0.004, 0.005, 0.007), rough=0.08, coat=1.0))
        self.eye(0.040, -0.004, 0.0048, (black, black, black, self.mat(glint())), bulge=0.5)
        self.fins(limb)

    def sculpt(self, s, v, p):
        half = half_turn(v)
        long = smooth(0.16, 0.26, s) * smooth(0.86, 0.76, s)
        lift = sum(np.exp(-(((half - r) / 0.0075) ** 2)) for r in self.RIDGES) * long
        out = np.stack([0 * s, p[..., 1], p[..., 2]], -1)
        out /= np.linalg.norm(out, axis=-1, keepdims=True) + 1e-9
        return p + out * (0.0030 * lift)[..., None]

    def fins(self, mat):
        def swept(root_lead, root_trail, hook):
            """Leading and trailing edges of a falcate fin."""
            return (lambda r: root_lead * (1 - r) ** 0.8 + hook * 0.4 * np.sin(np.pi * r),
                    lambda r: root_trail * (1 - r) ** 0.7 + hook * np.sin(np.pi * r**0.8))

        seat = self.loft.surface_y(0.235, -0.022)[1]
        for side in (1, -1):

            def glide(state, side=side):
                slow = TAU * state["cycles"]
                return -0.12 + side * 0.5 * state["bend"], 0.05, 0.8, 0.05 * math.sin(slow), slow

            self.parts.append(fin_part(
                0.235, [0, side * (seat - 0.010), -0.022], [-0.62, side * 0.78, -0.30],
                [0.05, side * 0.3, 0.95], 0.165, *swept(0.040, -0.040, 0.020), 0.013, mat, glide, 26, 13))
            self.parts.append(fin_part(
                0.555, [0, side * 0.022, -0.026], [-0.7, side * 0.6, -0.5], [0, side * 0.5, 0.8],
                0.042, *swept(0.016, -0.018, 0.004), 0.005, mat, None, 12, 9))

        def sway(s, amount):
            return lambda state: (0, amount * state["amp"], -0.5, 0, wave_phase(state, s) + 1.4)

        for s, z, up, span, lead, trail, amount in (
            (0.460, 0.052, 1, 0.088, 0.046, -0.040, 0.05),
            (0.655, 0.030, 1, 0.036, 0.020, -0.020, 0.06),
            (0.680, -0.020, -1, 0.034, 0.018, -0.020, 0.06),
        ):
            self.parts.append(fin_part(s, [0, 0, z], [-0.62, 0, up], [0, 1, 0], span,
                                       *swept(lead, trail, 0.012), 0.009, mat, sway(s, amount), 18, 11))
        for up, span, lead, trail, lean in ((1, 0.205, 0.056, -0.052, -0.80), (-1, 0.115, 0.042, -0.040, -0.62)):
            self.parts.append(fin_part(0.842, [0, 0, 0.006], [lean, 0, up], [0, 1, 0], span,
                                       *swept(lead, trail, 0.018), 0.010, mat, sway(0.88, 0.26), 26, 11))

    def brush(self, s, v, p):
        half, z = half_turn(v), p[..., 2]
        cloud = fbm(p, 14, 4, 5)
        color = blend(srgb("#3d5566"), srgb("#5a7688"), smooth(0.35, 0.7, cloud))
        color = color * (0.88 + 0.12 * smooth(0.05, 0.0, z))[..., None]

        def dots(step, row, radius, seed, jitter):
            i, j = np.floor(s / step), np.floor(half / row)
            rnd = np.modf(np.sin(i * 127.1 + j * 311.7 + seed) * 43758.5)[0]
            other = np.modf(rnd * 91.7)[0]
            d = np.hypot((s / step - i - 0.5 - jitter * rnd) * step,
                         (half / row - j - 0.5 - jitter * other) * row * 0.44)
            size = radius * (0.85 + 0.35 * other)
            return smooth(size * 1.15, size * 0.75, d)

        body = smooth(0.17, 0.21, s)
        flank = smooth(0.15, 0.20, half)
        bars = smooth(0.0030, 0.0012, np.abs(np.mod(s, 0.030) - 0.0150 + 0.002 * (cloud - 0.5)))
        mark = np.maximum(body * np.maximum(0.55 * bars * smooth(0.9, 0.7, s), dots(0.030, 0.034, 0.0052, 1, 0.22)),
                          (1 - body) * dots(0.0115, 0.022, 0.0026, 5, 0.35))
        color = blend(color, srgb("#dce8e8"), 0.88 * flank * mark)
        belly = smooth(0.185, 0.135, half + 0.02 * (cloud - 0.5))
        color = blend(color, srgb("#e6ebe6"), belly * smooth(0.85, 0.6, s))
        height = 0.5 + 0.08 * (cloud - 0.5)
        for k in range(5):  # gill slits over the pectoral root
            d = np.abs(s - (0.172 + 0.0155 * k) - 0.35 * (z - 0.005) ** 2 * 6)
            here = smooth(0.034, 0.026, np.abs(z - 0.006))
            color = blend(color, srgb("#1a2630"), 0.85 * here * smooth(0.0022, 0.0008, d))
            height -= 0.4 * here * smooth(0.0050, 0.0, d)
        return color, height


class SpermWhale(BlueWhale):
    """Physeter macrocephalus, bulls about 16 m: a square head a third of the body."""

    LENGTH = 16.0
    WAVE, HEAD, TAIL, POWER = 1.4, 0.008, 0.095, 2.3
    TEMPO, CRUISE = 0.28, 0.16
    BOX = (0.20, 0.27)
    DARK, LIGHT = "#4b5157", "#767d80"

    PROFILE = [
        (0.000, 0.000, 0.000, 0.000, 0.004, 2.8, 2.2),
        (0.003, 0.026, 0.040, 0.026, 0.004, 2.8, 2.2),
        (0.014, 0.040, 0.060, 0.042, 0.004, 2.7, 2.0),
        (0.060, 0.050, 0.068, 0.050, 0.003, 2.6, 1.9),
        (0.140, 0.058, 0.070, 0.055, 0.002, 2.5, 1.9),
        (0.230, 0.066, 0.071, 0.064, 0.000, 2.3, 2.0),
        (0.320, 0.074, 0.075, 0.077, 0.000, 2.1, 2.0),
        (0.420, 0.076, 0.077, 0.083, 0.000, 2.0, 2.0),
        (0.520, 0.069, 0.071, 0.077, 0.000, 1.9, 2.0),
        (0.620, 0.055, 0.060, 0.062, 0.000, 1.8, 1.9),
        (0.720, 0.038, 0.047, 0.045, 0.000, 1.7, 1.8),
        (0.810, 0.022, 0.035, 0.031, 0.000, 1.6, 1.7),
        (0.890, 0.011, 0.023, 0.019, 0.000, 1.6, 1.6),
        (0.945, 0.006, 0.010, 0.009, 0.000, 1.8, 1.8),
        (0.975, 0.001, 0.001, 0.001, 0.000, 2.0, 2.0),
    ]

    def model(self):
        self.loft = Loft(self.PROFILE, 170, 112, self.sculpt)
        body = self.mat(skin("sperm_skin", paint("sperm", self.loft, self.brush, (4096, 2048)),
                             rough=0.62, coat=0.06, bump=0.0045 * self.length, detail=0.45,
                             detail_scale=90))
        limb = self.mat(skin("sperm_limb", None, linear(self.DARK), rough=0.45, coat=0.15,
                             bump=0.0004 * self.length, detail=0.6, detail_scale=40))
        self.parts.append(loft_part(self.loft, body))
        self.jaw()
        self.limbs(limb)
        black = self.mat(plain("sperm_eye", (0.004, 0.005, 0.007), rough=0.08, coat=1.0))
        self.eye(0.262, -0.036, 0.0036, (black, black, black, self.mat(glint())), bulge=0.4)

    def jaw(self):
        """The narrow rod-like lower jaw, hinged below the eye, with its teeth."""
        pale = self.mat(skin("sperm_jaw", None, linear("#686b6c"), rough=0.4, coat=0.4,
                             bump=0.002, detail=0.6, detail_scale=60))
        ivory = self.mat(plain("sperm_tooth", linear("#efe6cd"), rough=0.3, coat=0.4))
        x = np.linspace(0, 1, 40)
        ring = tube(np.stack([x * 0, x * 0, x * 0], 1) + np.stack([x, 0 * x, 0 * x], 1), 1.0, 14)
        wide = pchip([0, 0.04, 0.5, 0.8, 1], [0.0, 0.0105, 0.0125, 0.027, 0.044], x)
        tall = pchip([0, 0.04, 0.5, 0.8, 1], [0.0, 0.0085, 0.0125, 0.022, 0.034], x)
        across, up = ring[..., 1] * wide[:, None], ring[..., 2] * tall[:, None]
        s = np.repeat(0.050 + 0.225 * x, 14)
        hinge = 0.275

        def drop(x_s, y, z, state):
            turn = 0.40 * max(0.0, state["mouth"])
            arm = hinge - x_s
            top = pchip([0.05, 0.16, 0.275], [-0.047, -0.051, -0.050], x_s)
            return np.stack([-arm * (1 - math.cos(turn)), y, top + z - arm * math.sin(turn)], 1)

        self.parts.append(Part(s, lambda state: drop(s, across.ravel(), up.ravel(), state),
                               [grid_faces(40, 14, wrap=True)], pale))
        spots = np.linspace(0.062, 0.165, 14)
        p, f = dome(1.0, math.pi / 2, 5, 8)
        for side in (1, -1):
            ts = np.repeat(spots, len(p))
            ty = np.tile(p[:, 0], 14) * 0.0014 + side * 0.0055
            tz = np.tile(p[:, 1], 14) * 0.0062 + 0.0045
            ts = ts + np.tile(p[:, 2], 14) * 0.0014
            faces = (f[None] + np.arange(14)[:, None, None] * len(p)).reshape(-1, 4)
            self.parts.append(Part(ts, lambda state, a=(ts, ty, tz): drop(*a, state), [faces], ivory))
        # The corner of the mouth: a cheek stretched between the head and the jaw, so the
        # open jaw hangs from the head instead of floating under it.
        flesh = self.mat(skin("sperm_cheek", None, linear("#8d7f7a"), rough=0.4, coat=0.4,
                              bump=0.002, detail=0.5, detail_scale=50))
        a, b = np.meshgrid(np.linspace(0, 1, 18), np.linspace(0, 1, 9), indexing="ij")
        for side in (1, -1):
            # The free edge in front is hollow: it reaches further along the gums than between.
            cs = (0.262 - 0.115 * a * (1 - 0.55 * np.sin(np.pi * b))).ravel()
            half = np.interp(cs, s[::14], wide) * 0.92
            roof = np.stack([0 * cs, side * (half + 0.006), np.full(len(cs), -0.046)], 1)

            def cheek(state, cs=cs, half=half, roof=roof, side=side, b=b.ravel()[:, None]):
                return roof * (1 - b) + drop(cs, side * half, 0.002, state) * b

            faces = grid_faces(18, 9)
            self.parts.append(Part(cs, cheek, [faces, faces[:, ::-1]], flesh))

    def sculpt(self, s, v, p):
        half, mid = half_turn(v), np.abs(p[..., 1])
        p = p.copy()
        x = np.clip((s - 0.620) / 0.065, 0, 1.5)
        hump = 0.020 * np.where(x < 1, x**1.2, np.clip(1 - (x - 1) * 2.2, 0, 1))
        knobs = 0.0045 * np.abs(np.sin((s - 0.71) * 110)) * smooth(0.70, 0.73, s) * smooth(0.90, 0.85, s)
        p[..., 2] += np.where(half > 0.38, np.exp(-((mid / 0.0065) ** 2)) * (hump + knobs), 0)
        neck = np.exp(-(((s - 0.285) / 0.03) ** 2)) * 0.045
        p[..., 1] *= 1 - neck
        return p

    def limbs(self, mat):
        seat = self.loft.surface_y(0.325, -0.045)[1]
        for side in (1, -1):

            def steer(state, side=side):
                slow = TAU * state["cycles"] * 0.5
                return -0.05 + side * 0.5 * state["bend"], 0.08, 0.8, 0.08 * math.sin(slow), slow - 0.8

            def fluke(state):
                return 0.0, 0.30 * state["amp"], -0.6, 0.0, wave_phase(state, 0.96) + 1.35

            self.parts.append(fin_part(
                0.325, [0, side * (seat - 0.008), -0.045], [-0.66, side * 0.62, -0.42],
                [0.1, side * 0.4, 0.9], 0.088,
                lambda r: 0.022 + 0.006 * np.sin(np.pi * r), lambda r: -0.022 - 0.008 * np.sin(np.pi * r),
                0.012, mat, steer, 20, 12))
            self.parts.append(fin_part(
                0.935, [0, -side * 0.002, 0], [-0.34, side, 0], [0, 0, 1], 0.135,
                lambda r: 0.050 * (1 - r) ** 1.6 + 0.026 * np.sin(np.pi * r**0.75) * (1 - 0.3 * r),
                lambda r: -0.050 * (1 - r) ** 0.85 + 0.010 * np.exp(-((r / 0.04) ** 2)) - 0.002,
                0.010, mat, fluke, 30, 13))

    def brush(self, s, v, p):
        half, z = half_turn(v), p[..., 2]
        cloud, blotch = fbm(p, 10, 5, 12), fbm(p, 60, 5, 13)
        dark, light = srgb(self.DARK), srgb(self.LIGHT)
        color = blend(dark, light, 0.55 * smooth(0.4, 0.7, cloud))
        color = blend(color, dark * 0.75, 0.4 * smooth(0.5, 0.3, blotch))
        color = blend(color, light, 0.45 * smooth(-0.03, -0.075, z))
        # Prune-like folds behind the head: ridged noise stretched along the body.
        fold = 1 - np.abs(2 * fbm(p * [1, 3.4, 3.4], 22, 3, 14) - 1)
        # The head is smoother, creased mostly low on the sides and around the eye.
        crease = 0.45 * smooth(0.02, 0.06, s) * smooth(0.36, 0.27, s) * smooth(0.055, -0.02, z)
        behind = np.maximum(smooth(0.27, 0.36, s) * smooth(0.92, 0.80, s), crease)
        color = color * (1 - 0.36 * behind * smooth(0.66, 0.95, fold))[..., None]
        height = 0.5 - 0.35 * behind * smooth(0.55, 1.0, fold) + 0.08 * (blotch - 0.5)
        mouth = smooth(0.275, 0.25, s) * smooth(0.035, 0.05, s) * smooth(0.075, 0.04, half)
        color = blend(color, srgb("#c9c7be"), 0.75 * mouth)
        # Sucker rings and scratches on the head.
        rng = np.random.default_rng(4)
        for _ in range(46):
            cs, cv, r = rng.uniform(0.02, 0.26), rng.uniform(0.08, 0.92), rng.uniform(0.0018, 0.0046)
            box = (np.abs(s - cs) < 0.008) & (np.abs(v - cv) < 0.02)
            d = np.hypot(s[box] - cs, (v[box] - cv) * 0.40)
            mark = 0.45 * smooth(0.0007, 0.0002, np.abs(d - r))
            color[box] = blend(color[box], srgb("#b9bdbb"), mark)
        # Long pale rakes from squid beaks and other bulls, in pairs, bent and broken.
        for _ in range(22):
            cs, cv, long = rng.uniform(0.03, 0.30), rng.uniform(0.12, 0.88), rng.uniform(0.015, 0.060)
            tilt, bow = rng.uniform(-1.2, 1.2), rng.uniform(-6, 6)
            box = (np.abs(s - cs) < 0.07) & (np.abs(v - cv) < 0.17)
            x, y = s[box] - cs, (v[box] - cv) * 0.40
            along, off = x * math.cos(tilt) + y * math.sin(tilt), y * math.cos(tilt) - x * math.sin(tilt)
            off = off - bow * along**2
            here = smooth(long, long * 0.7, np.abs(along)) * smooth(0.30, 0.45, blotch[box])
            for gap in (0.0, rng.uniform(0.0022, 0.0040)):
                line = smooth(0.0007, 0.0002, np.abs(off - gap))
                color[box] = blend(color[box], srgb("#c3c6c2"), 0.55 * here * line)
                height[box] = height[box] - 0.25 * here * line
        blow = np.hypot((s - 0.022) / 0.012, (p[..., 1] - 0.016) / 0.0022)
        blow = np.where(half > 0.3, blow, 9)
        color = blend(color, srgb("#121416"), smooth(1.2, 0.6, blow))
        height -= 0.3 * smooth(1.7, 0.6, blow)
        socket = np.hypot((s - 0.262) / 0.010, (z + 0.036) / 0.007)
        return color * (1 - 0.4 * smooth(1.6, 0.8, socket))[..., None], height


class Anglerfish(Animal):
    """A female deep-sea humpback anglerfish (Melanocetus), up to about 0.15 m."""

    LENGTH = 0.15
    WAVE, HEAD, TAIL, POWER = 1.3, 0.004, 0.075, 2.6
    TEMPO, CRUISE = 0.9, 0.35
    BOX = (0.75, 0.45)
    LURE = np.array([0.36, 0.30])  # forward and up from the snout

    PROFILE = [
        (0.000, 0.150, 0.110, 0.150, -0.010, 2.0, 2.0),
        (0.030, 0.178, 0.160, 0.185, -0.008, 2.0, 2.0),
        (0.090, 0.202, 0.215, 0.220, -0.005, 2.0, 2.0),
        (0.180, 0.212, 0.250, 0.238, 0.000, 2.0, 2.0),
        (0.300, 0.200, 0.250, 0.230, 0.000, 1.95, 2.0),
        (0.420, 0.160, 0.205, 0.190, 0.000, 1.9, 1.9),
        (0.540, 0.105, 0.140, 0.130, 0.000, 1.9, 1.9),
        (0.640, 0.062, 0.088, 0.082, 0.000, 1.9, 1.9),
        (0.720, 0.036, 0.062, 0.058, 0.000, 1.9, 1.9),
        (0.790, 0.008, 0.058, 0.054, 0.000, 1.9, 1.9),
    ]

    def model(self):
        self.loft = Loft(self.PROFILE, 80, 72, self.sculpt)
        body = self.mat(skin("angler_skin", paint("angler", self.loft, self.brush), rough=0.5,
                             coat=0.5, bump=0.010 * self.length, detail=0.5, detail_scale=30))
        fins = self.mat(fin_skin("angler_fin", linear("#4a372b"), linear("#8a6a52"), rays=9,
                                 alpha=0.8, streak=0.65))
        maw = self.mat(plain("angler_maw", linear("#2a0c10"), rough=0.75, coat=0.1))
        tooth = self.mat(plain("angler_tooth", linear("#cfe3da"), rough=0.12, coat=1.0, emit=0.04))
        shell = loft_part(self.loft, body)
        rest = shell.local(None)
        self.parts.append(Part(shell.s, lambda state: self.gape(shell.s, rest, state), shell.faces,
                               body, shell.uv))
        self.maw(maw)
        self.teeth(tooth)
        eyes = tuple(self.mat(m) for m in (
            plain("angler_eye", linear("#93a8a4"), rough=0.1, coat=1.0),
            iris_skin("angler_iris", linear("#7fc4b8"), linear("#24453f"), linear("#0a1413")),
            plain("angler_pupil", (0.002, 0.003, 0.004), rough=0.05, coat=1.0), glint()))
        self.eye(0.115, 0.150, 0.025, eyes, bulge=0.36, forward=0.45, iris=0.9, pupil=0.5)
        self.fins(fins)
        self.lure()

    def sculpt(self, s, v, p):
        """The mouth plane faces up: the lower jaw runs forward of the upper."""
        p = p.copy()
        near = np.exp(-((s / 0.10) ** 2))
        p[..., 0] = s - near * (0.090 * np.clip(-p[..., 2] / 0.15, -0.9, 1.2) + 0.02)
        return p

    @staticmethod
    def gape(s, p, state):
        """Swing the lower jaw about its corner."""
        out = np.array(p, float)
        turn = state["mouth"] * (0.42 if state["mouth"] > 0 else 0.86)
        turn = turn * smooth(0.20, 0.02, s) * smooth(0.02, -0.08, out[:, 2])
        x, z = out[:, 0] + (0.16 - s), out[:, 2] + 0.0
        c, d = np.cos(turn), np.sin(turn)
        out[:, 0] += x * c + z * d - x
        out[:, 2] = z * c - x * d
        return out

    def rim(self, v):
        return self.loft.at(np.zeros_like(v), v)

    def maw(self, mat):
        v = np.linspace(0, 1, 73)
        rim = self.rim(v)
        depth = np.linspace(0, 1, 12)[:, None]
        size = np.sqrt(np.clip(1 - depth**2.4, 0, 1)) * 0.985
        mid = rim[:, 2].mean()
        s = rim[:, 0] + 0.20 * depth
        y, z = rim[:, 1] * size, mid + (rim[:, 2] - mid) * size
        # A rounded lip joins the lining to the skin.
        lip = 0.012 * np.exp(-depth * 14) + 0 * y
        p = np.stack([lip, y, z], -1).reshape(-1, 3)
        s = s.ravel()
        self.parts.append(Part(s, lambda state: self.gape(s, p, state), [grid_faces(12, 73, flip=True)], mat))

    def teeth(self, mat):
        rng = np.random.default_rng(8)
        x = np.linspace(0, 1, 9)
        points, radii, anchors = [], [], []
        for v in np.concatenate([np.linspace(-0.20, 0.20, 13), np.linspace(0.33, 0.67, 12)]):
            v = (v + rng.uniform(-0.010, 0.010)) % 1
            root = self.rim(np.array([v]))[0]
            long = 0.035 + 0.11 * rng.random() ** 1.7
            # Short at the corners, or a closing jaw would push them across the eyes.
            low = min(v, 1 - v)
            long *= 1.0 - 0.62 * smooth(0.05, 0.16, low) if low < 0.25 else 0.85
            long = min(long, 0.062 if low < 0.25 else 0.100)  # longer ones cross the lip when the mouth shuts
            to = np.array([0.35, -root[1] * 1.6, -np.sign(root[2] + 0.01)]) + rng.normal(0, 0.05, 3)
            to /= np.linalg.norm(to)
            bow = np.array([-0.30, 0, 0])
            line = np.array([0, root[1] * 0.95, root[2] * 0.96]) + long * (
                x[:, None] * to + (x**2)[:, None] * bow)
            points.append(line)
            radii.append(0.0070 * (1 - x) ** 0.75 * (0.7 + long * 5))
            anchors.append(np.full(9 * 7, root[0]))
        ring = tube(np.array(points), np.array(radii), 7).reshape(-1, 3)
        s = np.concatenate(anchors)
        # Teeth ride on the jaw they belong to.
        hold = np.repeat(np.array(points)[:, :1], 9 * 7, 1).reshape(-1, 3)

        def local(state):
            moved = self.gape(s, hold, state)
            return ring + moved - hold

        faces = np.concatenate([grid_faces(9, 7, k * 63, wrap=True) for k in range(len(points))])
        self.parts.append(Part(s, local, [faces], mat))

    def fins(self, mat):
        def edge(s0, s1, z0, z1):
            return lambda c: (s0 + (s1 - s0) * c, z0 + (z1 - z0) * c)

        def tail(c):
            return 0.99 + 0.05 * np.sin(np.pi * c), -0.17 + 0.34 * c

        self.parts.append(median_fin(edge(0.775, 0.775, -0.052, 0.056), tail, mat, 0.008, 16, 28, 0.05, 0.8, 0.10))
        self.parts.append(median_fin(edge(0.56, 0.70, 0.115, 0.055), edge(0.66, 0.84, 0.225, 0.135), mat,
                                     0.007, 12, 22, 0.03, 0.6, 0.12))
        self.parts.append(median_fin(edge(0.60, 0.70, -0.095, -0.055), edge(0.70, 0.83, -0.19, -0.13), mat,
                                     0.007, 12, 18, 0.03, 0.6, 0.12))
        seat = self.loft.surface_y(0.40, -0.03)[1]
        for side in (1, -1):

            def paddle(state, side=side):
                p = TAU * state["cycles"] + (1.4 if side < 0 else 0)
                return 0.5, 0.35, 1.1, 0.4 * math.sin(p + 1.2), p

            self.parts.append(fin_part(
                0.40, [0, side * (seat - 0.01), -0.03], [-0.65, side * 0.6, 0.1], [0.5, side * 0.8, 0.2],
                0.13, lambda r: 0.028 + 0.035 * r, lambda r: -0.028 - 0.040 * r, 0.010, mat, paddle, 14, 12))

    def stalk(self, state):
        """Rod points in body axes, forward from the snout; the tip trails and bobs."""
        x = np.linspace(0, 1, 26)
        p = TAU * state["cycles"]
        swing = 0.05 * np.sin(p - 1.8 * x) * x**1.5
        nod = 0.035 * np.sin(2 * p - 1.2 - 1.5 * x) * x**1.5
        ahead = -0.085 + (self.LURE[0] + 0.085) * x**1.55
        up = 0.200 + self.LURE[1] * np.sin(x * 2.05) / math.sin(2.05) * np.where(x < 1, 1, 1) * 0.62
        return np.stack([ahead, swing, up + nod], 1)

    def lure(self):
        rod = self.mat(plain("angler_rod", linear("#4a372b"), rough=0.4, coat=0.4))
        bulb = self.mat(plain("angler_bulb", linear("#57f5df"), rough=0.2, emit=4.5, lamp=True))
        r = 0.0100 * (1 - 0.55 * np.linspace(0, 1, 26))
        self.parts.append(Part(np.zeros(26 * 8), lambda state: tube(self.stalk(state), r, 8).reshape(-1, 3),
                               [grid_faces(26, 8, wrap=True)], rod))
        p, f = dome(0.034)
        p = p * [1, 1, 1.15]
        self.parts.append(Part(np.zeros(len(p)), lambda state: p + self.stalk(state)[-1], [f], bulb))
        x = np.linspace(0, 1, 8)

        def threads(state):
            tip = self.stalk(state)[-1]
            lines = []
            for k in range(5):
                a = k * TAU / 5
                wave = 0.02 * np.sin(TAU * state["cycles"] - 2.5 * x + k) * x
                lines.append(tip + np.stack([0.030 * np.cos(a) + 0.02 * x, 0.030 * np.sin(a) + wave,
                                             -0.02 - 0.075 * x], 1))
            return tube(np.array(lines), 0.0035 * (1 - 0.8 * x), 5).reshape(-1, 3)

        self.parts.append(Part(np.zeros(5 * 8 * 5), threads,
                               [np.concatenate([grid_faces(8, 5, k * 40, wrap=True) for k in range(5)])], bulb))
        # The spine moves the snout by the centre offset; +CENTRE converts to body axes.
        self.light(linear("#7ffbe8"), 34.0, lambda state: self.stalk(state)[-1] + [self.CENTRE - 0.035, 0, -0.055], 0.03)

    def brush(self, s, v, p):
        cloud, wart = fbm(p, 6, 4, 21), fbm(p, 34, 3, 22)
        color = blend(srgb("#2b211c"), srgb("#5a4636"), smooth(0.35, 0.7, cloud))
        color = blend(color, srgb("#7a5f4a"), 0.5 * smooth(0.58, 0.72, wart))
        color = blend(color, srgb("#6b3b34"), 0.6 * smooth(0.035, 0.0, s))
        pores = np.abs(np.mod(s * 26 + 0.5 * np.sin(v * 40), 1) - 0.5)
        color = blend(color, srgb("#9fb8a8"), 0.25 * smooth(0.08, 0.02, pores) * smooth(0.62, 0.7, wart))
        return color, 0.35 + 0.5 * smooth(0.45, 0.75, wart) + 0.15 * cloud


class GiantSquid(Animal):
    """Architeuthis dux, about 12 m with tentacles, 2 m of it mantle. Swims mantle first."""

    LENGTH = 12.0
    WAVE, HEAD, TAIL, POWER = 0.9, 0.003, 0.045, 1.4
    TEMPO, CRUISE = 0.4, 0.12
    CENTRE = 0.2
    BOX = (0.14, 0.14)

    PROFILE = [
        (0.000, 0.000, 0.000, 0.000, 0.000, 2.0, 2.0),
        (0.006, 0.004, 0.004, 0.004, 0.000, 2.0, 2.0),
        (0.030, 0.011, 0.011, 0.011, 0.000, 2.0, 2.0),
        (0.070, 0.018, 0.018, 0.018, 0.000, 2.0, 2.0),
        (0.120, 0.0215, 0.0215, 0.0215, 0.000, 2.0, 2.0),
        (0.158, 0.0205, 0.0205, 0.0205, 0.000, 2.0, 2.0),
        (0.166, 0.0190, 0.0190, 0.0190, 0.000, 2.0, 2.0),
        (0.168, 0.0130, 0.0130, 0.0130, 0.000, 2.0, 2.0),
        (0.180, 0.0140, 0.0125, 0.0125, 0.000, 2.0, 2.0),
        (0.195, 0.0150, 0.0130, 0.0130, 0.000, 2.0, 2.0),
        (0.212, 0.0120, 0.0110, 0.0110, 0.000, 2.0, 2.0),
        (0.222, 0.0050, 0.0050, 0.0050, 0.000, 2.0, 2.0),
    ]

    def model(self):
        self.loft = Loft(self.PROFILE, 110, 56)
        red = self.mat(skin("squid_skin", paint("squid", self.loft, self.brush), rough=0.3, coat=0.7,
                            bump=0.0006 * self.length, sss=0.10, detail=0.35, detail_scale=160))
        arm = self.mat(self.arm_skin())
        shell = loft_part(self.loft, red)
        rest = shell.local(None)
        jet = smooth(0.02, 0.09, shell.s) * smooth(0.168, 0.150, shell.s)

        def breathe(state):
            squeeze = 0.5 - 0.5 * math.cos(TAU * state["cycles"])
            return rest * (1 + jet * (0.05 - 0.17 * squeeze**1.5))[:, None]

        self.parts.append(Part(shell.s, breathe, shell.faces, red, shell.uv))
        eyes = tuple(self.mat(m) for m in (
            plain("squid_eye", linear("#d8c9a4"), rough=0.1, coat=1.0),
            iris_skin("squid_iris", linear("#c9a24e"), linear("#7a5320"), linear("#1c0f08")),
            plain("squid_pupil", (0.002, 0.003, 0.004), rough=0.05, coat=1.0), glint()))
        self.eye(0.190, 0.0, 0.0105, eyes, bulge=0.42, tilt=0.0, forward=0.0, iris=0.95, pupil=0.6)
        for side in (1, -1):

            def ripple(state):
                p = TAU * state["cycles"]
                return 0.0, 0.45, 1.6, 0.25 * math.sin(p + 1), p

            self.parts.append(fin_part(
                0.036, [0, side * 0.007, 0.004], [-0.25, side, 0], [0, 0, 1], 0.026,
                lambda r: 0.028 * np.sqrt(1 - r * 0.9), lambda r: -0.026 * np.sqrt(1 - r * 0.9),
                0.003, red, ripple, 16, 14))
        self.arms(arm)

    @staticmethod
    def arm_skin():
        """Red outside, pale with sucker rows inside; uv.y is 0 on the inner side."""
        m = Surface("squid_arm")
        n = m.n
        split = n.add("ShaderNodeSeparateXYZ", {0: n.add("ShaderNodeUVMap", uv_map="uv")}).node.outputs
        inner = n.range(split[1], 0.23, 0.14)
        beads = n.math("SINE", n.math("MULTIPLY", split[0], 420.0))
        pale = n.mix(n.range(beads, -0.2, 0.7), rgba(linear("#b46a55")), rgba(linear("#f3dccb")))
        color = n.mix(inner, rgba(linear("#9c3526")), pale)
        return m.finish(n.add("ShaderNodeBsdfPrincipled", {
            "Base Color": color, "Roughness": 0.3, "Coat Weight": 0.6, "Coat Roughness": 0.15}), color)

    def arms(self, mat):
        count, sides = 48, 10
        x = np.linspace(0, 1, count)
        angles = [(k + 0.5) * TAU / 8 for k in range(8)] + [0.12, math.pi - 0.12]
        rng = np.random.default_rng(self.seed + 3)
        lead = rng.uniform(0, TAU, 10)
        for k, a in enumerate(angles):
            long = 0.225 if k < 8 else 0.775
            s = 0.212 + long * x
            if k < 8:
                radius = 0.0056 * (1 - x) ** 0.8 + 0.0002
            else:  # thin stalk, then the broad club
                club = np.exp(-(((x - 0.93) / 0.05) ** 2))
                radius = (0.0021 + 0.0042 * club) * np.sqrt(np.clip(1 - x**40, 0, 1))
            out = np.array([math.cos(a), math.sin(a)])
            turn = np.array([-out[1], out[0]])

            def local(state, s=s, x=x, out=out, turn=turn, radius=radius, k=k, long=long):
                p = TAU * state["cycles"]
                squeeze = 0.5 - 0.5 * np.cos(p - 1.6 * x)
                spread = 0.0085 + (0.034 if k < 8 else 0.014) * np.sin(np.pi * x**0.8) * (1 - 0.70 * squeeze)
                curl = (0.022 if k < 8 else 0.030) * x**1.2 * np.sin(p + lead[k] - 5.5 * x * (long / 0.3) ** 0.4)
                yz = np.outer(spread, out) + np.outer(curl, turn)
                line = np.stack([-s, yz[:, 0], yz[:, 1]], 1)
                ring = tube(line, radius, sides)
                ring[..., 0] += s[:, None]
                return ring.reshape(-1, 3)

            inner = np.abs((np.arange(sides) / sides - a / TAU) % 1 - 0.5)
            uv = np.stack([np.repeat(x * long / 0.225, sides), np.tile(inner, count)], 1)
            self.parts.append(Part(np.repeat(s, sides), local, [grid_faces(count, sides, wrap=True)], mat, uv))

    def brush(self, s, v, p):
        cloud, fine = fbm(p, 30, 4, 31), fbm(p, 190, 3, 32)
        color = blend(srgb("#a83a28"), srgb("#d07a5a"), smooth(0.4, 0.7, cloud))
        color = blend(color, srgb("#6d1f1a"), 0.7 * smooth(0.58, 0.70, fine))
        color = blend(color, srgb("#e6c3b0"), 0.55 * smooth(0.18, 0.05, half_turn(v)))
        color = blend(color, srgb("#5a1713"), 0.8 * smooth(0.0035, 0.0010, np.abs(s - 0.1675)))
        return color, 0.5 + 0.3 * (fine - 0.5)


class Jellyfish(Animal):
    """A moon-jelly-like medusa. ``length`` is the relaxed bell diameter; +Z is up."""

    LENGTH = 0.35
    TEMPO, CRUISE = 0.55, 0.30
    WAVE = 1.0
    CENTRE = 0.0
    BOX = (2.6, 1.1)
    ROWS, COLS, TENTACLES = 40, 96, 30

    def model(self):
        warm = self.options.get("color") or "#7fd6ff"
        accent = self.options.get("accent") or "#ff7ad1"
        self.bell_mat = self.mat(self.jelly("jelly_bell", warm, 0.10, 0.80, 0.9, canals=16))
        inner = self.mat(self.jelly("jelly_inner", accent, 0.06, 0.35, 0.8, canals=0))
        organ = self.mat(self.jelly("jelly_organ", accent, 0.75, 0.95, 2.6, canals=0))
        frill = self.mat(self.jelly("jelly_frill", accent, 0.30, 0.75, 1.0, canals=0))
        thread = self.mat(self.jelly("jelly_thread", warm, 0.45, 0.85, 1.3, canals=0))
        u = np.linspace(0.0, 1, self.ROWS)
        a = np.linspace(0, TAU, self.COLS, endpoint=False)
        uu, aa = np.meshgrid(u, a, indexing="ij")
        uv = np.stack([uu.ravel(), aa.ravel() / TAU], 1)
        for thick, mat in ((0.0, self.bell_mat), (0.055, inner)):
            self.parts.append(Part(uu.ravel() * 0, lambda state, k=thick: self.bell(state, uu, aa, k).reshape(-1, 3),
                                   [grid_faces(self.ROWS, self.COLS, wrap=True)], mat, uv))
        self.organs(organ)
        self.frills(frill)
        self.threads(thread)
        self.light(linear(warm), 1.6, lambda state: np.array([0, 0, 0.05]), 0.2)

    @staticmethod
    def jelly(name, color, clear, edge, glow, canals):
        m = Surface(name)
        n = m.n
        facing = n.add("ShaderNodeLayerWeight", {0: 0.5}, "Facing")
        rim = n.math("POWER", facing, 2.2)
        split = n.add("ShaderNodeSeparateXYZ", {0: n.add("ShaderNodeUVMap", uv_map="uv")}).node.outputs
        alpha = n.range(rim, 0.0, 1.0, clear, edge)
        bright = n.range(rim, 0.0, 1.0, 0.35, 1.25)
        if canals:
            wave = n.math("ABSOLUTE", n.math("SINE", n.math("MULTIPLY", split[1], canals * math.pi)))
            line = n.math("MULTIPLY", n.range(wave, 0.12, 0.02), n.range(split[0], 0.25, 0.7))
            hem = n.range(split[0], 0.90, 1.0)
            alpha = n.math("MAXIMUM", alpha, n.math("MULTIPLY", n.math("MAXIMUM", line, hem), 0.6))
            bright = n.math("ADD", bright, n.math("MAXIMUM", line, hem))
        tint = rgba(linear(color))
        body = n.add("ShaderNodeBsdfPrincipled", {
            "Base Color": tint, "Roughness": 0.18, "Coat Weight": 0.6, "Emission Color": tint,
            "Emission Strength": n.math("MULTIPLY", n.math("MULTIPLY", m.glow, bright), glow * 0.8)})
        mat = m.finish(body, alpha=alpha)
        mat.use_backface_culling = False
        return mat

    @staticmethod
    def squeeze(cycles):
        """Quick contraction, slow recovery; 0 relaxed, 1 closed."""
        x = np.mod(cycles, 1.0)
        return np.where(x < 0.32, smooth(0, 0.32, x), smooth(1.0, 0.32, x))

    def bell(self, state, u, a, thick=0.0):
        c = self.squeeze(state["cycles"] - 0.13 * u)
        hem = smooth(0.72, 1.0, u)
        angle = u * (1.62 + 0.30 * c * u)
        r = 0.5 * np.sin(angle) * (1 - 0.30 * c * u**0.8) * (1 - thick * 1.2)
        z = 0.36 * np.cos(angle) * (1 + 0.24 * c) - thick * np.cos(angle)
        scallop = np.abs(np.sin(a * 8)) ** 0.7
        z = z - hem * 0.030 * scallop + 0.010 * hem * np.sin(3 * a + TAU * state["cycles"])
        r = r * (1 - 0.03 * hem * (1 - scallop))
        return np.stack([r * np.cos(a), r * np.sin(a), z + 0.05 * self.squeeze(state["cycles"] - 0.18)], -1)

    def organs(self, mat):
        """Four horseshoe gonads under the crown."""
        w = np.linspace(-2.2, 2.2, 26)
        lines = []
        for k in range(4):
            a = k * TAU / 4 + 0.4
            c, d = math.cos(a), math.sin(a)
            x, y = 0.135 - 0.075 * np.cos(w), 0.085 * np.sin(w)
            lines.append(np.stack([x * c - y * d, x * d + y * c, 0 * w], 1))
        lines = np.array(lines)
        r = 0.020 * np.sqrt(np.clip(1 - (w / 2.25) ** 4, 0, 1)) * (1 + 0.25 * np.sin(w * 9))

        def local(state):
            p = lines.copy()
            c = self.squeeze(state["cycles"] - 0.03)
            p[..., :2] *= 1 - 0.12 * c
            p[..., 2] = 0.225 + 0.09 * c - 1.1 * (p[..., 0] ** 2 + p[..., 1] ** 2)
            return tube(p, r, 9).reshape(-1, 3)

        self.parts.append(Part(np.zeros(4 * 26 * 9), local,
                               [np.concatenate([grid_faces(26, 9, k * 234, wrap=True) for k in range(4)])], mat))

    def trail(self, state, x, k, reach):
        """Sideways drift of something long: a wave running down it, plus the recoil."""
        p = TAU * state["cycles"]
        grow = x**1.3
        a = 0.10 * reach * grow * np.sin(p - 4.2 * x * reach + k * 1.9)
        b = 0.08 * reach * grow * np.sin(p - 3.4 * x * reach + k * 2.7 + 1.1)
        return a - state["bend"] * 0.3 * x**2 * reach, b

    def frills(self, mat):
        x = np.linspace(0, 1, 70)
        w = np.linspace(-1, 1, 9)
        xx, ww = np.meshgrid(x, w, indexing="ij")

        def local(state):
            out = []
            for k in range(4):
                a = k * TAU / 4 + 0.2
                dx, dy = self.trail(state, xx, k, 1.0)
                wide = 0.075 * np.sin(np.pi * np.clip(xx * 0.93 + 0.07, 0, 1)) ** 0.6 * (1 - 0.55 * xx)
                ruffle = 0.040 * np.abs(ww) ** 1.5 * np.sin(46 * xx + 2.1 * k + 2 * ww - TAU * state["cycles"])
                rad = 0.045 + 0.05 * xx
                across, off = ww * wide, ruffle * (1 - 0.4 * xx)
                px = (rad + off) * math.cos(a) - across * math.sin(a) + dx
                py = (rad + off) * math.sin(a) + across * math.cos(a) + dy
                pz = 0.20 - 1.35 * xx + 0.05 * self.squeeze(state["cycles"] - 0.18 - 0.5 * xx)
                out.append(np.stack([px, py, pz], -1).reshape(-1, 3))
            return np.concatenate(out)

        n = xx.size
        self.parts.append(Part(np.zeros(4 * n), local, [np.concatenate([grid_faces(70, 9, k * n) for k in range(4)])],
                               mat, np.tile(np.stack([xx.ravel(), ww.ravel()], 1), (4, 1))))

    def threads(self, mat):
        count, n, sides = self.TENTACLES, 44, 5
        rng = np.random.default_rng(self.seed + 11)
        x = np.linspace(0, 1, n)
        long = rng.uniform(1.1, 2.1, count)
        a = (np.arange(count) + rng.uniform(-0.25, 0.25, count)) * TAU / count
        r = 0.0062 * (1 - 0.75 * x) * np.clip((1 - x) * 30, 0, 1)

        def local(state):
            lines = []
            for k in range(count):
                hem = self.bell(state, np.ones(n), np.full(n, a[k]))
                late = self.bell({**state, "cycles": state["cycles"] - 0.35 * x * long[k]}, np.ones(n), np.full(n, a[k]))
                dx, dy = self.trail(state, x, k * 0.21, long[k] * 0.7)
                keep = 1 - 0.45 * x
                lines.append(np.stack([late[:, 0] * keep + dx, late[:, 1] * keep + dy,
                                       hem[:, 2] * (1 - x) + late[:, 2] * x - long[k] * x], 1))
            return tube(np.array(lines), r, sides).reshape(-1, 3)

        faces = np.concatenate([grid_faces(n, sides, k * n * sides, wrap=True) for k in range(count)])
        self.parts.append(Part(np.zeros(count * n * sides), local, [faces], mat))

    def shape(self, state):
        return np.concatenate([p.local(state) for p in self.parts]) * self.length

    def pose(self, position, heading=0.0, pitch=0.0, roll=0.0, lean=None, **state):
        """``lean`` tips the crown (forward, left) in radians, whatever the path does."""
        if lean is not None:
            pitch, roll, state["bend"] = -lean[0], -lean[1], 0.0
        else:  # medusae lean toward where they go but never lie flat
            pitch = -0.35 * math.cos(pitch) if state.get("amp", 1) > 0.5 else -0.1
        super().pose(position, heading, pitch, roll, **state)


class Diver(Animal):
    """A 1.8 m scuba diver, neutral dark suit, for scale. Turns the head to look."""

    LENGTH = 1.8
    TEMPO, CRUISE = 0.7, 0.35
    HEAD = TAIL = 0.0
    CENTRE = 0.0
    BOX = (0.35, 0.36)
    REACH = 1.3  # the fins

    @classmethod
    def behind(cls):
        return 0.23

    def model(self):
        suit = self.mat(skin("diver_suit", None, linear("#20262e"), rough=0.55, coat=0.1, bump=0.002,
                             detail=0.3, detail_scale=30))
        trim = self.mat(plain("diver_trim", linear("#ff7a1a"), rough=0.4, coat=0.3))
        web = self.mat(skin("diver_web", None, linear("#3b4650"), rough=0.75, bump=0.002, detail=0.6, detail_scale=90))
        glove = self.mat(skin("diver_glove", None, linear("#11161b"), rough=0.7, bump=0.002, detail=0.5, detail_scale=70))
        steel = self.mat(plain("diver_tank", linear("#d9c23a"), rough=0.3, coat=0.6))
        glass = self.mat(plain("diver_mask", linear("#0b1a22"), rough=0.05, coat=1.0))
        face = self.mat(plain("diver_skin", linear("#a9745a"), rough=0.5))

        def solid(line, radius, mat, sides=16, flat=1.0, moves=None):
            line, radius = np.asarray(line, float), np.asarray(radius, float)
            n = len(line)

            def local(state):
                p = line if moves is None else moves(line, state)
                return tube(p, radius, sides, flat).reshape(-1, 3)

            self.parts.append(Part(np.zeros(n * sides), local, [grid_faces(n, sides, wrap=True)], mat))

        def capsule(a, b, r0, r1, n=14):
            x = np.linspace(0, 1, n)
            ends = np.sqrt(np.clip(1 - np.abs(2 * x - 1) ** 8, 0, 1))
            return (np.asarray(a) + (np.asarray(b) - a) * x[:, None], (r0 + (r1 - r0) * x) * ends)

        x = np.linspace(0, 1, 30)
        torso = np.stack([0.255 - 0.36 * x, 0 * x, 0.012 * np.sin(x * 3)], 1)
        wide = pchip([0, 0.08, 0.25, 0.55, 0.8, 0.95, 1], [0.0, 0.075, 0.112, 0.090, 0.095, 0.075, 0.0], x)
        solid(torso, wide, suit, 24, 0.66)
        solid(*capsule([0.235, 0, 0.0], [0.30, 0, 0.012], 0.038, 0.036), suit)
        neck = np.array([0.285, 0, 0.012])
        # Buoyancy vest over the chest, waist belt with a buckle, straps over the shoulders.
        q = np.linspace(0.06, 0.66, 20)
        vest = np.stack([0.255 - 0.36 * q, 0 * q, 0.012 * np.sin(q * 3) - 0.004], 1)
        solid(vest, (pchip([0, 0.08, 0.25, 0.55, 0.8, 0.95, 1], [0.0, 0.075, 0.112, 0.090, 0.095, 0.075, 0.0], q) + 0.008)
              * np.sqrt(np.clip(1 - np.linspace(-1, 1, 20) ** 10, 0, 1)), web, 24, 0.68)
        ring = np.linspace(0, TAU, 41)
        solid(np.stack([-0.02 + 0 * ring, 0.101 * np.cos(ring), 0.010 + 0.071 * np.sin(ring)], 1), np.full(41, 0.011), glove, 8)
        solid(*capsule([-0.020, -0.018, -0.064], [-0.020, 0.018, -0.064], 0.014, 0.014), steel, 8)
        for side in (1, -1):
            arc = np.linspace(0.12 * math.pi, 1.02 * math.pi, 24)
            solid(np.stack([0.125 + 0.085 * np.cos(arc - 0.5), side * (0.066 + 0.006 * np.sin(arc)), 0.084 * np.sin(arc - 0.42)], 1),
                  np.full(24, 0.0095), trim, 8)

        def nod(line, state):
            side, up = np.clip(state["head"][0], -0.9, 0.9), np.clip(state["head"][1], -0.4, 0.85)
            c, d, e, g = math.cos(side), math.sin(side), math.cos(up), math.sin(up)
            turn = np.array([[c, -d, 0], [d, c, 0], [0, 0, 1]]) @ np.array([[e, 0, -g], [0, 1, 0], [g, 0, e]])
            return neck + (line - neck) @ turn.T

        p, f = dome(0.062)
        for shape, mat in ((p * [1.18, 0.92, 1.05] + [0.345, 0, 0.022], suit),
                           (p * [0.75, 0.72, 0.80] + [0.374, 0, 0.012], face)):
            self.parts.append(Part(np.zeros(len(p)), lambda state, q=shape: nod(q, state), [f], mat))
        solid(*capsule([0.402, -0.040, 0.030], [0.402, 0.040, 0.030], 0.026, 0.026), glass, moves=nod)
        solid(*capsule([0.415, 0, -0.004], [0.395, 0, -0.008], 0.018, 0.018), trim, moves=nod)
        solid(*capsule([0.215, 0, 0.112], [-0.115, 0, 0.096], 0.052, 0.052, 30), steel, 20)
        solid(*capsule([0.250, 0, 0.112], [0.205, 0, 0.112], 0.020, 0.020), glass)
        h = np.linspace(0, 1, 24)
        hose = np.stack([0.235 + 0.18 * h, 0.085 * np.sin(np.pi * h), 0.112 - 0.115 * h], 1)

        def supply(line, state):  # one end on the tank, the other at the mouth
            return line + (nod(line, state) - line) * smooth(0.2, 1.0, h)[:, None]

        solid(hose, np.full(24, 0.0075), glass, 8, moves=supply)
        k = np.linspace(0, 1, 28)
        for side in (1, -1):

            def scull(state, side=side):
                """Elbow and hand trace slow, uneven circles to keep the trim."""
                p = TAU * state["cycles"] * 0.5 + (0.9 if side < 0 else 0)
                hand = np.array([0.022 * math.cos(p), side * 0.024 * math.sin(p), 0.030 * math.sin(p + 0.7)])
                fear = state["startle"]  # both hands thrown up in front
                return (0.45 * hand * (1 - fear) + fear * np.array([0.100, side * 0.085, 0.045]),
                        hand * (1 - fear) + fear * np.array([0.110, side * 0.120, 0.245]))

            def reach(line, state, side=side, scull=scull):  # bound now: the name moves on to the other side
                elbow, hand = scull(state)
                return self.bent([0.200, side * 0.080, 0.0], [0.070, side * 0.155, -0.080] + elbow,
                                 [0.215, side * 0.105, -0.122] + hand, k)

            solid(np.zeros((28, 3)), pchip([0, 0.06, 0.2, 0.5, 0.9, 1],
                                           [0, 0.034, 0.037, 0.028, 0.020, 0], k), suit, moves=reach)
            def held(line, state, side=side, scull=scull):
                """The hand carries on in the direction of the forearm."""
                elbow, hand = scull(state)
                wrist = np.array([0.205, side * 0.106, -0.1205])
                to = Vector(wrist + hand - np.array([0.070, side * 0.155, -0.080]) - elbow)
                turn = np.array(Vector((0.95, -side * 0.24, -0.20)).rotation_difference(to).to_matrix())
                return 1.22 * (line - wrist) @ turn.T + wrist + hand

            # Gloved hand: cuff, palm, four fingers a little curled, thumb.
            solid(*capsule([0.186, side * 0.110, -0.119], [0.200, side * 0.108, -0.120], 0.0225, 0.0215), web, moves=held)
            solid(*capsule([0.200, side * 0.108, -0.120], [0.240, side * 0.098, -0.123], 0.0205, 0.0185), glove, 14, 0.62, moves=held)
            for f_ in range(4):
                off, long = (f_ - 1.5) * 0.0088, (0.034, 0.040, 0.039, 0.030)[f_]
                root = np.array([0.234, side * 0.0995 + off, -0.122])
                curl = np.stack([long * h, -side * 0.10 * long * h, -0.22 * long * h**2], 1)
                solid(root + curl, 0.0056 * np.sqrt(np.clip(1.0 - h**8, 0, 1)), glove, 8, moves=held)
            solid(*capsule([0.212, side * 0.088, -0.124], [0.236, side * 0.072, -0.134], 0.0072, 0.0058), glove, 8, moves=held)

            def elbow(line, state, side=side, scull=scull):
                return line + np.array([0.070, side * 0.155, -0.080]) + scull(state)[0]

            solid(*capsule([-0.022, 0, 0.004], [0.022, 0, -0.004], 0.0315, 0.0315), web, 14, moves=elbow)
            self.leg(side, suit, trim, glass)

    @staticmethod
    def bent(a, b, c, x):
        """Two straight limb segments with a rounded joint, evenly along x."""
        a, b, c = (np.asarray(p, float) for p in (a, b, c))
        soft = np.sqrt((x - 0.5) ** 2 + 0.05**2)
        first, second = 0.5 * (x + 0.5 - soft), 0.5 * (x - 0.5 + soft)
        return a + np.outer(first * 2, b - a) + np.outer(second * 2, c - b)

    def leg(self, side, suit, trim, boot):
        """Hip, knee and ankle chain; the fin blade bends late."""

        def chain(state):
            p = TAU * state["cycles"] + (math.pi if side < 0 else 0)
            fear = state["startle"]  # the kick stops and the knees come up
            kick = 1 - 0.85 * fear
            hip = 0.10 + 0.26 * kick * math.sin(p) - fear * (0.75 + 0.15 * side)
            knee = hip + 0.22 + 0.20 * kick * math.sin(p - 1.0) + fear * 1.15
            foot = knee + 0.05 + 0.25 * math.sin(p - 1.6)
            a = np.array([-0.085, side * 0.050, -0.006])

            def step(angle, long):
                return np.array([-math.cos(angle) * long, 0, math.sin(angle) * long])

            b = a + step(hip, 0.235)
            c = b + step(knee, 0.235)
            return a, b, c, foot, p

        x = np.linspace(0, 1, 34)
        girth = pchip([0, 0.05, 0.2, 0.45, 0.62, 0.95, 1], [0, 0.056, 0.058, 0.040, 0.041, 0.026, 0], x)

        def limb(state):
            a, b, c, _, _ = chain(state)
            return tube(self.bent(a, b, c, x), girth, 16).reshape(-1, 3)

        self.parts.append(Part(np.zeros(34 * 16), limb, [grid_faces(34, 16, wrap=True)], suit))
        r = np.linspace(0, 1, 18)
        w = np.linspace(-1, 1, 9)

        def blade(state):
            _, _, c, foot, p = chain(state)
            turn = foot + 0.55 * r**1.3 * math.sin(p - 2.4)
            step = np.stack([-np.cos(turn), 0 * r, np.sin(turn)], 1) * 0.30 / 17
            line = c + np.cumsum(step, 0) - step[0]
            wide = 0.030 + 0.035 * smooth(0.15, 0.8, r)
            top = line[:, None] + np.stack([0 * w, w, 0 * w], 1)[None] * wide[:, None, None]
            thick = np.array([0, 0, 0.006]) * (1 - 0.7 * r)[:, None, None]
            return np.concatenate([(top + thick).reshape(-1, 3), (top - thick).reshape(-1, 3)])

        self.parts.append(Part(np.zeros(2 * 18 * 9), blade,
                               [grid_faces(18, 9), grid_faces(18, 9, 162, flip=True)], trim))
        self.parts.append(Part(np.zeros(12 * 12), lambda state: tube(
            chain(state)[2] + np.linspace(-0.02, 0.09, 12)[:, None] * np.array(
                [-math.cos(chain(state)[3]), 0, math.sin(chain(state)[3])]),
            0.030 * np.sqrt(np.clip(1 - np.linspace(-1, 1, 12) ** 6, 0, 1)), 12).reshape(-1, 3),
            [grid_faces(12, 12, wrap=True)], boot))


class Bus(Animal):
    """A 12 m city bus, 2.55 m wide and 3.1 m high, for scale."""

    LENGTH = 12.0
    HEAD = TAIL = 0.0
    TEMPO, CRUISE = 0.2, 0.1
    CENTRE = 0.5
    BOX = (0.27, 0.22)
    PROFILE = [
        (0.000, 0.000, 0.000, 0.000, 0.0, 9, 9),
        (0.0005, 0.098, 0.112, 0.108, 0.0, 9, 9),
        (0.010, 0.106, 0.121, 0.116, 0.0, 10, 10),
        (0.985, 0.106, 0.121, 0.116, 0.0, 10, 10),
        (0.9995, 0.098, 0.112, 0.108, 0.0, 9, 9),
        (1.000, 0.000, 0.000, 0.000, 0.0, 9, 9),
    ]

    def model(self):
        self.loft = Loft(self.PROFILE, 90, 120)
        self.loft.s = np.concatenate([np.linspace(0, 1, 5) ** 2 * 0.0005, np.linspace(0.001, 0.999, 80),
                                      1 - np.linspace(1, 0, 5) ** 2 * 0.0005])
        body = self.mat(skin("bus_paint", paint("bus", self.loft, self.brush), rough=0.25, coat=0.6,
                             bump=0.01))
        self.parts.append(loft_part(self.loft, body))
        glass = self.mat(plain("bus_glass", linear("#14212b"), rough=0.08, coat=1.0))
        lamp = self.mat(plain("bus_lamp", linear("#fff1c4"), rough=0.2, emit=1.2))
        for s, out, low in ((0.0, 0.0012, -0.020), (1.0, -0.0012, 0.010)):  # both windscreens
            a = np.linspace(0, TAU, 48, endpoint=False)
            y = 0.092 * np.sign(np.cos(a)) * np.abs(np.cos(a)) ** 0.25
            z = (low + 0.088) / 2 + (0.088 - low) / 2 * np.sign(np.sin(a)) * np.abs(np.sin(a)) ** 0.25
            ring = np.stack([np.full(48, out), y, z], 1)
            k = np.arange(48)
            fan = np.stack([k, (k + 1) % 48, np.full(48, 48)], 1)
            self.parts.append(Part(np.full(49, s), np.concatenate([ring, [ring.mean(0)]]),
                                   [fan if out > 0 else fan[:, ::-1]], glass))
        p, f = dome(0.011, math.pi / 2, 6, 16)
        for side in (1, -1):
            self.parts.append(Part(np.zeros(len(p)), p[:, [1, 0, 2]] * [0.4, 1.3, 1] + [0, side * 0.078, -0.070],
                                   [f[:, ::-1]], lamp))
        tyre = self.mat(plain("bus_tyre", linear("#15171a"), rough=0.8))
        hub = self.mat(plain("bus_hub", linear("#b9c2c7"), rough=0.3, metal=0.8))
        for s in (0.22, 0.76):
            for side in (1, -1):
                for radius, inner, mat in ((0.042, 0.078, tyre), (0.022, 0.080, hub)):
                    y = np.array([inner, inner, inner + 0.030, inner + 0.030]) * side
                    ring = tube(np.stack([0 * y, np.linspace(0, 1, 4), 0 * y], 1),
                                np.array([0.001, radius, radius, 0.001]), 28)
                    ring[..., 1] = y[:, None]
                    ring[..., 2] -= 0.112
                    self.parts.append(Part(np.full(112, s), ring.reshape(-1, 3), [grid_faces(4, 28, wrap=True)], mat))

    def brush(self, s, v, p):
        y, z = p[..., 1], p[..., 2]
        color = np.broadcast_to(srgb("#e0432f"), (*s.shape, 3)).copy()
        color = blend(color, srgb("#f4efe4"), smooth(0.082, 0.085, z))
        color = blend(color, srgb("#f4efe4"), smooth(0.004, 0.002, np.abs(z + 0.045)))
        window = smooth(0.0, 0.004, z) * smooth(0.074, 0.070, z)
        side = window * smooth(0.075, 0.080, np.abs(y)) * smooth(0.03, 0.033, s) * smooth(0.97, 0.967, s)
        side = side * smooth(0.035, 0.055, np.abs(np.mod(s * 9.5, 1) - 0.5) * -1 + 0.5)
        color = blend(color, srgb("#14212b"), side)
        end = np.maximum(smooth(0.004, 0.003, s), smooth(0.996, 0.997, s))
        return blend(color, srgb("#e0432f"), end), 0.6 - 0.3 * side


class Submersible(Animal):
    """An original deep submersible: round yellow hull, lit cockpit with a pilot, ducted
    thrusters and lamps with a visible beam. ``glow`` drives lamps and beam, ``mouth`` is
    how hard it vents bubbles."""

    LENGTH = 4.0
    HEAD = TAIL = 0.0
    TEMPO, CRUISE = 1.8, 0.3
    CENTRE = 0.5
    BOX = (0.55, 0.5)
    AIM = np.array([0.76, 0.0, -0.65])
    PROFILE = [
        (0.200, 0.000, 0.000, 0.000, 0.010, 2.0, 2.0),
        (0.201, 0.150, 0.150, 0.150, 0.010, 2.0, 2.0),
        (0.215, 0.168, 0.168, 0.168, 0.010, 2.0, 2.0),
        (0.300, 0.187, 0.192, 0.190, 0.005, 2.2, 2.3),
        (0.450, 0.197, 0.205, 0.200, 0.000, 2.4, 2.6),
        (0.620, 0.187, 0.195, 0.185, 0.000, 2.4, 2.6),
        (0.780, 0.147, 0.155, 0.135, 0.010, 2.2, 2.3),
        (0.900, 0.085, 0.095, 0.080, 0.025, 2.0, 2.0),
        (0.970, 0.035, 0.040, 0.035, 0.035, 2.0, 2.0),
        (1.000, 0.000, 0.000, 0.000, 0.035, 2.0, 2.0),
    ]

    def spine(self, state):
        return super().spine({**state, "bend": 0.0, "climb": 0.0})

    def model(self):
        self.loft = Loft(self.PROFILE, 90, 96)
        self.loft.s = np.concatenate([[0.2, 0.2003, 0.2008], np.linspace(0.203, 1, 87)])
        hull = self.mat(skin("sub_paint", paint("sub", self.loft, self.brush), rough=0.28, coat=0.7, bump=0.012))
        dark = self.mat(plain("sub_dark", linear("#1c2126"), rough=0.5, metal=0.3))
        steel = self.mat(plain("sub_steel", linear("#c9d0d3"), rough=0.28, metal=0.7))
        fin = self.mat(plain("sub_fin", linear("#e4572e"), rough=0.35, coat=0.5))
        lamp = self.mat(plain("sub_lamp", linear("#f4fbff"), rough=0.2, emit=7.0))
        beacon = self.mat(plain("sub_beacon", linear("#ff4a2b"), rough=0.3, emit=4.0))
        self.parts.append(loft_part(self.loft, hull))
        self.cockpit(dark, steel)
        a = np.linspace(0, TAU, 45)
        for side in (1, -1):
            # Ducted thruster with four blades on a strut.
            y, z = side * 0.262, 0.015
            duct = np.stack([0 * a, y + 0.064 * np.cos(a), z + 0.064 * np.sin(a)], 1)
            self.rigid(0.80, tube(duct, 0.010, 10, 2.6), fin)
            self.rigid(0.78, tube([[0.02, side * 0.12, z], [0, y - side * 0.06, z]], 0.017, 10, 0.5), steel)
            self.rigid(0.80, tube([[0.06, y, z], [0.045, y, z], [-0.03, y, z], [-0.055, y, z]],
                                  np.array([0.002, 0.017, 0.016, 0.002]), 14), dark)
            for k in range(4):
                self.blade(0.80, y, z, k * TAU / 4, side, steel)
            # Skid on two legs.
            rail = [[0.33, side * 0.135, -0.235], [0.27, side * 0.135, -0.268], [0.0, side * 0.135, -0.272],
                    [-0.26, side * 0.135, -0.272], [-0.30, side * 0.135, -0.262]]
            self.rigid(0.5, tube(rail, 0.012, 10), dark)
            for x in (0.17, -0.17):
                self.rigid(0.5, tube([[x, side * 0.10, -0.15], [x, side * 0.135, -0.27]], 0.010, 8), dark)
            # Lamp in its housing, and its beam.
            mount = np.array([0.0, side * 0.105, -0.175])
            self.rigid(0.17, tube([mount - 0.045 * self.AIM, mount - 0.04 * self.AIM, mount + 0.012 * self.AIM,
                                   mount + 0.012 * self.AIM], np.array([0.002, 0.024, 0.030, 0.026]), 18), dark)
            self.rigid(0.17, tube([mount + 0.009 * self.AIM, mount + 0.0095 * self.AIM],
                                  np.array([0.0255, 0.0005]), 18), lamp)
            self.beam(0.17, mount + 0.012 * self.AIM, 0 if side > 0 else 1)
            self.light((0.80, 0.94, 1.0), 110, lambda state, m=mount: m + [0.33, 0, 0] + 0.04 * self.AIM,
                       0.012, aim=self.AIM, wide=1.1)
        self.rigid(0.17, tube([[0, -0.13, -0.165], [0, 0.13, -0.165]], 0.009, 8), dark)
        for up in (1, -1):  # tail fins above and below, then to both sides
            self.parts.append(fin_part(0.86, [0, 0, 0.035 + up * 0.075], [-0.45, 0, up], [0, 1, 0], 0.13,
                                       lambda r: 0.075 - 0.02 * r, lambda r: -0.045 - 0.0 * r, 0.018, fin))
            self.parts.append(fin_part(0.88, [0, up * 0.07, 0.03], [-0.45, up, 0], [0, 0, 1], 0.11,
                                       lambda r: 0.06 - 0.02 * r, lambda r: -0.04 - 0.0 * r, 0.016, fin))
        self.rigid(0.47, tube([[0, 0, 0.19], [0, 0, 0.228], [0, 0, 0.232], [0, 0, 0.240]],
                              np.array([0.070, 0.066, 0.052, 0.002]), 28), steel)
        self.rigid(0.62, tube([[0, 0, 0.18], [-0.01, 0, 0.285]], 0.005, 8), dark)
        p, f = dome(0.013, math.pi, 8, 12)
        self.parts.append(Part(np.full(len(p), 0.63), p + [0, 0, 0.292], [f], beacon))
        self.bubbles()

    def rigid(self, s, rings, mat):
        rings = np.asarray(rings, float)
        rows, sides = rings.shape[:2]
        faces = grid_faces(rows, sides, wrap=True)
        self.parts.append(Part(np.full(rows * sides, s), rings.reshape(-1, 3), [faces], mat))

    def cockpit(self, dark, steel):
        """A glass sphere with a warm cabin and the pilot's outline inside."""
        a = np.linspace(0, TAU, 65)
        self.rigid(0.207, tube(np.stack([0 * a, 0.164 * np.cos(a), 0.01 + 0.164 * np.sin(a)], 1), 0.013, 10), steel)
        cabin = Surface("sub_cabin")
        n = cabin.n
        away = n.add("ShaderNodeSeparateXYZ", {0: n.add("ShaderNodeUVMap", uv_map="uv")}, 0)
        color = n.mix(n.range(away, 0.15, 0.95), rgba(linear("#ffcf8a")), rgba(linear("#7a2f0c")))
        lit = n.math("MULTIPLY", n.range(away, 0.1, 1.0, 1.15, 0.30), n.range(cabin.glow, 0.0, 0.5, 0.16, 1.0))
        warm = self.mat(cabin.finish(n.add("ShaderNodeEmission", {0: color, 1: lit})))
        ring = np.stack([0 * a[:-1], 0.150 * np.cos(a[:-1]), 0.01 + 0.150 * np.sin(a[:-1])], 1)
        k = np.arange(64)
        fan = np.stack([k, (k + 1) % 64, np.full(64, 64)], 1)
        self.parts.append(Part(np.full(65, 0.199), np.concatenate([ring, [[0, 0, 0.01]]]), [fan], warm,
                               np.stack([np.append(np.ones(64), 0), np.zeros(65)], 1)))
        self.pilot()
        for k, tint in enumerate(("#63ffd0", "#ffe27a", "#63ffd0", "#ff5a3c", "#7fd6ff", "#63ffd0", "#ffe27a")):
            p, f = dome(0.0042, math.pi, 6, 10)
            turn = 0.62 + 0.72 * k
            at = [0.004, 0.122 * math.cos(turn), 0.01 + 0.122 * math.sin(turn)]
            self.parts.append(Part(np.full(len(p), 0.196), p + at, [f], self.mat(
                plain(f"sub_dial{k}", linear(tint), rough=0.4, emit=2.2))))
        glass = Surface("sub_glass")
        n = glass.n
        rim = n.math("POWER", n.add("ShaderNodeLayerWeight", {0: 0.5}, "Facing"), 2.6)
        body = n.add("ShaderNodeBsdfPrincipled", {
            "Base Color": (0.10, 0.22, 0.28, 1), "Roughness": 0.04, "Coat Weight": 1.0, "Coat Roughness": 0.02})
        glass = self.mat(glass.finish(body, alpha=n.range(rim, 0.0, 1.0, 0.10, 0.92)))
        p, f = dome(0.158, 1.75, 26, 48)
        self.parts.append(Part(np.full(len(p), 0.200), p[:, [1, 0, 2]] + [0, 0, 0.01], [f[:, ::-1]], glass))

    def pilot(self):
        """Someone at the controls, who breathes, sways and looks where ``head`` points."""
        skin_, cap, jacket, dark = (self.mat(plain(f"sub_{name}", linear(tint), rough=0.6, emit=glow)) for name, tint, glow in (
            ("face", "#c98a63", 0.16), ("cap", "#1d3f57", 0.10), ("jacket", "#2c6277", 0.10), ("headset", "#11161b", 0.05)))
        neck = np.array([0.0, 0.0, -0.004])

        def add(p, f, mat, head=False):
            def local(state):
                t = state["t"]
                breath, sway = 0.0011 * math.sin(TAU * 0.27 * t), 0.0030 * math.sin(TAU * 0.13 * t + self.seed)
                q = p + 0.0
                if head:
                    turn, up = (float(np.clip(v, -0.9, 0.9)) * 0.85 for v in state["head"])
                    c, d = math.cos(up), math.sin(up)
                    q = (q - neck) @ np.array([[c, 0, d], [0, 1, 0], [-d, 0, c]])
                    c, d = math.cos(turn), math.sin(turn)
                    q = q @ np.array([[c, d, 0], [-d, c, 0], [0, 0, 1]]) + neck
                # The upper body leans from the seat, so the head moves most.
                return q + np.outer(np.clip(q[:, 2] + 0.12, 0, 0.2) / 0.14, [0.6 * sway, sway, breath])

            self.parts.append(Part(np.full(len(p), 0.165), local, [f], mat))

        def ball(size, at, stretch, mat, head=False, angle=math.pi):
            p, f = dome(size, angle, 14, 24)
            add(p[:, [0, 2, 1]] * stretch + at, f[:, ::-1], mat, head)

        def rod(points, radius, mat, head=False):
            ring = np.asarray(tube(points, radius, 10), float)
            add(ring.reshape(-1, 3), grid_faces(ring.shape[0], ring.shape[1], wrap=True), mat, head)

        ball(0.031, (0, 0, 0.024), (1.0, 0.86, 1.16), skin_, True)
        ball(0.0325, (-0.001, 0, 0.031), (1.02, 0.92, 1.02), cap, True, 1.62)
        ball(0.021, (0.027, 0, 0.034), (1.15, 1.05, 0.14), cap, True)
        ball(0.0062, (0.030, 0, 0.018), (1, 0.8, 1.1), skin_, True)
        for side in (1, -1):
            ball(0.0034, (0.0272, side * 0.0105, 0.0255), (0.7, 1, 1.15), dark, True)
            ball(0.0115, (0, side * 0.0275, 0.021), (1, 0.6, 1.2), dark, True)
            shoulder, elbow, hand = (0.0, side * 0.066, -0.058), (0.030, side * 0.086, -0.104), (0.066, side * 0.040, -0.092)
            rod([shoulder, elbow, hand], np.array([0.021, 0.016, 0.0115]), jacket)
            ball(0.0115, hand, (1.2, 0.9, 0.8), skin_)
        a = np.linspace(-0.15, math.pi + 0.15, 20)
        rod(np.stack([0 * a, 0.0305 * np.cos(a), 0.027 + 0.0385 * np.sin(a)], 1), 0.0028, dark, True)
        rod([[0.004, 0.028, 0.016], [0.024, 0.022, 0.004], [0.031, 0.008, 0.003]], 0.0018, dark, True)
        ball(0.015, (0, 0, -0.012), (1, 1, 1.6), skin_)
        ball(0.050, (0, 0, -0.066), (0.72, 1.50, 1.00), jacket)
        ball(0.056, (0.050, 0, -0.134), (0.7, 1.7, 0.30), dark)

    def blade(self, s, y, z, turn, side, mat):
        r = np.linspace(0.012, 0.054, 6)
        chord = 0.016 * np.sin(np.linspace(0.5, 2.6, 6))
        flat = np.stack([np.stack([0.35 * k * chord, k * chord, r], 1) for k in (-1, 1)], 1).reshape(-1, 3)

        def spin(state):
            c, d = math.cos(a := turn + side * TAU * state["cycles"]), math.sin(a)
            return np.stack([flat[:, 0], y + c * flat[:, 1] - d * flat[:, 2], z + d * flat[:, 1] + c * flat[:, 2]], 1)

        faces = grid_faces(6, 2)
        self.parts.append(Part(np.full(12, s), spin, [faces, faces[:, ::-1]], mat))

    def pose(self, position, heading=0.0, pitch=0.0, roll=0.0, blockers=(), ground=None, **state):
        """The beams end where the light does: at the animals in ``blockers`` (points in the
        world) or the ``ground`` (height at x, y). A cone that ran on through a body would
        draw its outline on the skin."""
        turn = Matrix.Rotation(heading, 4, "Z") @ Matrix.Rotation(-pitch, 4, "Y") @ Matrix.Rotation(roll, 4, "X")
        turn = np.array(turn.to_3x3())
        aim, long = turn @ self.AIM / np.linalg.norm(self.AIM), self.BEAM * self.length
        reach = []
        for side in (1, -1):
            lamp = np.array(position, float) + turn @ [0.33 * self.length, side * 0.105 * self.length, -0.175 * self.length]
            free = long
            for points in blockers:
                to = points - lamp
                far = to @ aim
                off = np.linalg.norm(to - far[:, None] * aim, axis=1)
                off = off / (self.length * 0.022 + self.SPREAD * np.maximum(far, 1e-3))
                # It draws in while a body comes near the cone, and is short before they touch.
                hit = np.where(far > 0, far + (long - far) * smooth(1.05, 2.4, off), long)
                free = min(free, float(hit.min(initial=long)))
            if ground:
                along = np.linspace(0, long, 90)
                x, y, z = (lamp + along[:, None] * aim).T
                under = np.flatnonzero(z < ground(x, y))
                free = min(free, float(along[under[0]])) if len(under) else free
            reach.append(min(1.0, max(0.12, 1.25 * free / long)))
        super().pose(position, heading, pitch, roll, reach=tuple(reach), **state)

    BEAM, SPREAD = 2.8, 0.24  # length in body lengths, and how much wider per length

    def beam(self, s, root, which):
        """Light caught by the water: a cone that adds to what is behind it."""
        m = Surface("sub_beam")
        n = m.n
        split = n.add("ShaderNodeSeparateXYZ", {0: n.add("ShaderNodeUVMap", uv_map="uv")}).node.outputs
        facing = n.math("ABSOLUTE", n.vec("DOT_PRODUCT", m.geo.outputs["Incoming"], m.geo.outputs["Normal"]))
        fade = n.math("MULTIPLY", n.math("POWER", split[0], 3.2), n.math("POWER", facing, 2.6))
        light = n.add("ShaderNodeEmission", {0: (0.62, 0.86, 1.0, 1), 1: n.math(
            "MULTIPLY", n.math("MULTIPLY", m.glow, fade), 0.20)})
        mat = self.mat(m.finish(light, additive=True))
        u = np.linspace(0, 1, 26) ** 1.4
        long = self.BEAM * u
        rings = tube(root + long[:, None] * self.AIM, 0.022 + self.SPREAD * long, 40).reshape(-1, 3)
        faces = grid_faces(26, 40, wrap=True)

        def lit(state):
            """The far end moves in; the width at any distance stays the same."""
            short = root + state["reach"][which] * long[:, None] * self.AIM
            return tube(short, 0.022 + self.SPREAD * state["reach"][which] * long, 40).reshape(-1, 3)

        self.parts.append(Part(np.full(len(rings), s), lit, [faces], mat,
                               np.stack([np.repeat(1 - u, 40), np.zeros(26 * 40)], 1)))

    def bubbles(self, count=90):
        m = Surface("sub_bubble")
        n = m.n
        rim = n.math("POWER", n.add("ShaderNodeLayerWeight", {0: 0.5}, "Facing"), 1.6)
        body = n.add("ShaderNodeBsdfPrincipled", {
            "Base Color": (0.75, 0.92, 1, 1), "Roughness": 0.05, "Coat Weight": 1.0,
            "Emission Color": (0.6, 0.9, 1, 1), "Emission Strength": 0.25})
        mat = self.mat(m.finish(body, alpha=n.range(rim, 0.0, 1.0, 0.12, 0.95)))
        rng = np.random.default_rng(self.seed + 5)
        ball, faces = dome(1.0, math.pi, 7, 10)
        start = np.stack([rng.uniform(-0.25, 0.25, count), rng.choice([-1, 1], count) * rng.uniform(0.05, 0.2, count),
                          rng.uniform(0.02, 0.16, count)], 1)
        size = 0.006 + 0.020 * rng.random(count) ** 2.5
        phase, rate = rng.random(count), rng.uniform(0.7, 1.15, count)
        sway = rng.uniform(-1, 1, (count, 3)) * 0.10

        def rise(state):
            age = (phase + rate * state["t"]) % 1
            strength = max(0.0, state["mouth"])
            up = np.array(state["up"])
            big = size * strength**0.5 * np.sqrt(np.clip(np.sin(np.pi * np.clip(age * 1.1, 0, 1)), 0, 1))
            big = big * (phase * 7.3 % 1 < strength)
            wave = np.sin(TAU * (age * 1.6 + phase))[:, None]
            at = start + age[:, None] * 1.7 * up + sway * (0.4 + wave) * age[:, None] * 2
            return (at[:, None] + ball[None] * big[:, None, None] * [1, 1, 0.8]).reshape(-1, 3)

        quads = (faces[None] + np.arange(count)[:, None, None] * len(ball)).reshape(-1, 4)
        self.parts.append(Part(np.full(count * len(ball), 0.5), rise, [quads], mat))

    def brush(self, s, v, p):
        y, z, half = p[..., 1], p[..., 2], half_turn(v)
        color = np.broadcast_to(srgb("#f4b41a"), (*s.shape, 3)).copy()
        color = blend(color, srgb("#f3efe6"), smooth(0.150, 0.146, half))  # pale belly
        color = blend(color, srgb("#1f2a33"), smooth(0.003, 0.001, np.abs(half - 0.150)))
        band = smooth(0.012, 0.010, np.abs(s - 0.69))
        color = blend(color, srgb("#e4572e"), band * smooth(0.150, 0.156, half))
        height = np.full(s.shape, 0.6)
        for at in (0.36, 0.47, 0.58):  # portholes
            port = np.hypot(s - at, z - 0.045)
            port = np.where(np.abs(y) > 0.1, port, 9)
            color = blend(color, srgb("#c9d0d3"), smooth(0.031, 0.029, port))
            color = blend(color, srgb("#0f1a22"), smooth(0.023, 0.021, port))
            height = height + 0.25 * smooth(0.033, 0.029, port) - 0.45 * smooth(0.024, 0.021, port)
        for at in (0.27, 0.42, 0.64, 0.80):  # plate seams with rivets
            seam = np.abs(s - at)
            color = color * (1 - 0.35 * smooth(0.0020, 0.0008, seam))[..., None]
            height = height - 0.30 * smooth(0.0030, 0.0008, seam)
            rivet = np.hypot(s - at - 0.010, (np.mod(half * 60, 1) - 0.5) / 60 * 1.1)
            height = height + 0.25 * smooth(0.0032, 0.0018, rivet)
        grime = fbm(p, 9, 5, 4)
        color = color * (1 - 0.22 * smooth(0.5, 0.8, grime) * smooth(0.35, 0.15, half))[..., None]
        return color, height


class SeaTurtle(Animal):
    """Chelonia mydas: domed shell of streaked plates, winglike fore flippers that fly it
    through the water, and small rear flippers that steer."""

    LENGTH = 1.1
    HEAD = TAIL = 0.0
    TEMPO, CRUISE = 0.42, 0.45
    CENTRE = 0.45
    BOX = (0.35, 0.95)
    PROFILE = [
        (0.170, 0.000, 0.000, 0.000, 0.020, 2.0, 2.0),
        (0.178, 0.085, 0.030, 0.030, 0.020, 2.0, 2.0),
        (0.210, 0.175, 0.062, 0.055, 0.016, 2.0, 2.2),
        (0.290, 0.262, 0.105, 0.080, 0.008, 2.0, 2.6),
        (0.400, 0.305, 0.136, 0.092, 0.000, 2.0, 2.8),
        (0.520, 0.305, 0.142, 0.092, 0.000, 2.0, 2.8),
        (0.650, 0.262, 0.122, 0.082, 0.000, 2.0, 2.7),
        (0.780, 0.180, 0.084, 0.062, 0.002, 2.0, 2.4),
        (0.880, 0.092, 0.044, 0.038, 0.004, 2.0, 2.1),
        (0.930, 0.028, 0.018, 0.016, 0.004, 2.0, 2.0),
        (0.945, 0.000, 0.000, 0.000, 0.004, 2.0, 2.0),
    ]
    FACE = [
        (0.000, 0.000, 0.000, 0.000, 0.012, 2.0, 2.0),
        (0.006, 0.020, 0.016, 0.022, 0.012, 2.0, 2.0),
        (0.030, 0.040, 0.036, 0.034, 0.018, 2.1, 2.0),
        (0.070, 0.054, 0.052, 0.042, 0.022, 2.1, 2.0),
        (0.110, 0.056, 0.052, 0.044, 0.022, 2.1, 2.0),
        (0.150, 0.048, 0.042, 0.042, 0.018, 2.0, 2.0),
        (0.200, 0.052, 0.040, 0.046, 0.012, 2.0, 2.0),
        (0.260, 0.050, 0.036, 0.040, 0.008, 2.0, 2.0),
        (0.270, 0.000, 0.000, 0.000, 0.008, 2.0, 2.0),
    ]

    def spine(self, state):
        return super().spine({**state, "bend": 0.0, "climb": 0.0})

    def model(self):
        shell = Loft(self.PROFILE, 110, 128)
        shell.s = 0.17 + 0.775 * (0.5 - 0.5 * np.cos(np.linspace(0, np.pi, 110)))
        self.loft = shell
        hard = self.mat(skin("turtle_shell", paint("turtle_shell", shell, self.plates), rough=0.34, coat=0.45,
                             bump=0.010, detail=0.25, detail_scale=70))
        self.parts.append(loft_part(shell, hard))
        self.loft = face = Loft(self.FACE, 60, 64)
        soft = self.mat(skin("turtle_head", paint("turtle_head", face, self.scales, (1024, 1024)), rough=0.45,
                             coat=0.3, bump=0.006))
        self.parts.append(loft_part(face, soft))
        eyes = tuple(self.mat(m) for m in (
            plain("turtle_eye", linear("#17120d"), rough=0.06, coat=1.0),
            iris_skin("turtle_iris", linear("#5a3f1c"), linear("#2c1c0c"), linear("#0c0805")),
            plain("turtle_pupil", (0.002, 0.002, 0.003), rough=0.05, coat=1.0), glint()))
        self.eye(0.062, 0.034, 0.0135, eyes, bulge=0.42, forward=0.35, iris=0.95, pupil=0.62, drowse=0.55,
                 lids=self.mat(plain("turtle_lid", linear("#8a7a55"), rough=0.5)))
        limb = self.mat(skin("turtle_limb", None, linear("#c9b786"), rough=0.45, coat=0.3, bump=0.004,
                             detail=0.3, detail_scale=60, spots=(20, linear("#54452a"))))
        for side in (1, -1):

            def fly(state, side=side):
                beat = TAU * state["cycles"] + side * 0.10
                return 0.10, 0.72 * min(1.2, state["amp"]), 0.75, 0.55 * math.cos(beat), beat

            def steer(state, side=side):
                beat = TAU * state["cycles"] - 1.2
                return -0.12, 0.16, 0.5, 0.15 * math.cos(beat), beat + side * 1.4

            self.parts.append(fin_part(
                0.285, [0, side * 0.215, -0.008], [-0.42, side, 0], [0, 0, 1], 0.52,
                lambda r: 0.058 + 0.030 * np.sin(np.pi * r**0.8) - 0.075 * r**2,
                lambda r: -0.052 - 0.036 * np.sin(np.pi * np.clip(r * 1.25, 0, 1)) - 0.050 * r**2,
                0.034, limb, fly, 30, 14))
            self.parts.append(fin_part(
                0.800, [0, side * 0.130, -0.012], [-0.95, side * 0.62, 0], [0, 0, 1], 0.205,
                lambda r: 0.034 + 0.026 * np.sin(np.pi * r), lambda r: -0.030 - 0.046 * np.sin(np.pi * r**1.2),
                0.024, limb, steer, 18, 12))

    @staticmethod
    def nearest(points, x, y):
        """Distance to the closest and the second closest centre, and which it is."""
        first = np.full(x.shape, 9.0)
        second, index = first.copy(), np.zeros(x.shape, int)
        for k, (px, py) in enumerate(points):
            d = np.hypot(x - px, y - py)
            closer = d < first
            second = np.where(closer, first, np.minimum(second, d))
            index = np.where(closer, k, index)
            first = np.where(closer, d, first)
        return first, second, index

    def plates(self, s, v, p):
        half, y = half_turn(v), p[..., 1]
        middle = [(x, 0.0) for x in (0.215, 0.345, 0.490, 0.635, 0.770, 0.890)]
        sides = [(x, sign * w) for sign in (1, -1) for x, w in ((0.285, 0.165), (0.425, 0.200), (0.565, 0.196), (0.700, 0.150))]
        points = np.array(middle + sides)
        near, second, index = self.nearest(points, s, y)
        seam = smooth(0.012, 0.002, second - near)
        # Rays that fan out from the rear edge of every plate.
        px, py = points[index, 0] + 0.05, points[index, 1]
        angle = np.arctan2(y - py, s - px)
        rays = fbm(np.stack([np.cos(angle) * 3 + index * 1.7, np.sin(angle) * 3, near * 4], -1), 2.6, 4, 9)
        cloud = fbm(p, 14, 4, 3)
        color = blend(srgb("#4a3a22"), srgb("#c08a3e"), smooth(0.44, 0.62, rays))
        color = blend(color, srgb("#2d2416"), 0.5 * smooth(0.5, 0.7, cloud))
        color = blend(color, srgb("#7d8a4e"), 0.30 * smooth(0.45, 0.3, cloud))
        color = blend(color, srgb("#d9c48c"), 0.55 * seam)
        # A border of small plates around the edge, and the pale plastron below.
        edge = smooth(0.292, 0.282, half) * smooth(0.225, 0.235, half)
        ticks = np.abs(np.mod(s * 17, 1) - 0.5) * 2
        rim = blend(srgb("#5a4527"), srgb("#d8b46a"), smooth(0.70, 0.95, ticks))
        color = blend(color, rim, edge)
        belly = smooth(0.232, 0.222, half)
        color = blend(color, blend(srgb("#efe0b4"), srgb("#c9b27a"), 0.6 * smooth(0.45, 0.65, cloud)), belly)
        height = 0.62 - 0.30 * seam * (1 - belly) * (1 - edge) - 0.18 * edge * smooth(0.85, 1.0, ticks) + 0.06 * (rays - 0.5)
        return color, height

    def scales(self, s, v, p):
        rng = np.random.default_rng(4)
        centres = np.stack([rng.uniform(0, 0.27, 210), rng.uniform(-0.02, 0.52, 210)], 1)
        near, second, index = self.nearest(centres * [1, 0.34], s, half_turn(v) * 0.34)
        gap = smooth(0.0045, 0.0012, second - near)
        tone = np.random.default_rng(6).random(210)[index]
        color = blend(srgb("#4b3d24"), srgb("#7a6033"), tone)
        color = blend(color, srgb("#e9dcb0"), np.maximum(gap, smooth(0.20, 0.12, half_turn(v))))
        beak = smooth(0.020, 0.014, s)
        return blend(color, srgb("#8d7748"), beak), 0.6 - 0.3 * gap


class Amphipod(Animal):
    """A pale hadal amphipod: arched, plated, flat-sided, with seven pairs of legs."""

    LENGTH = 0.06
    AXIS = "vertical"
    WAVE, HEAD, TAIL, POWER = 1.6, 0.004, 0.030, 2.0
    TEMPO, CRUISE = 1.6, 1.6
    CENTRE = 0.45
    BOX = (0.55, 0.45)
    FOOT = 0.27

    PROFILE = [
        (0.000, 0.000, 0.000, 0.000, 0.000, 2.2, 2.2),
        (0.008, 0.024, 0.030, 0.034, 0.000, 2.2, 2.2),
        (0.050, 0.042, 0.052, 0.060, 0.000, 2.1, 2.2),
        (0.110, 0.055, 0.074, 0.095, 0.000, 2.0, 2.6),
        (0.220, 0.066, 0.093, 0.128, 0.000, 1.9, 2.9),
        (0.360, 0.071, 0.102, 0.138, 0.000, 1.9, 2.9),
        (0.500, 0.068, 0.098, 0.122, 0.000, 1.9, 2.8),
        (0.620, 0.060, 0.086, 0.100, 0.000, 1.9, 2.5),
        (0.740, 0.050, 0.070, 0.080, 0.000, 1.9, 2.3),
        (0.840, 0.036, 0.048, 0.050, 0.000, 1.9, 2.1),
        (0.930, 0.022, 0.028, 0.028, 0.000, 2.0, 2.0),
        (0.985, 0.004, 0.005, 0.005, 0.000, 2.0, 2.0),
    ]
    PLATES = np.array([0.095, 0.165, 0.235, 0.305, 0.380, 0.455, 0.530, 0.605, 0.690, 0.775, 0.850, 0.905])

    def model(self):
        self.loft = Loft(self.PROFILE, 190, 56, self.sculpt)
        shell = self.mat(skin("amphipod_shell", paint("amphipod", self.loft, self.brush, (2048, 512)),
                              rough=0.28, coat=0.6, bump=0.004 * self.length, sss=0.35,
                              sss_color=(1.0, 0.55, 0.35)))
        limb = self.mat(skin("amphipod_limb", None, linear("#dcc8aa"), rough=0.35, coat=0.4,
                             sss=0.35, sss_color=(1.0, 0.55, 0.35)))
        brush = self.mat(fin_skin("amphipod_swimmeret", linear("#f1dfc4"), linear("#fff6e6"), rays=14,
                                  alpha=0.75))
        eye = self.mat(plain("amphipod_eye", linear("#7a2c1c"), rough=0.15, coat=1.0))
        self.parts.append(loft_part(self.loft, shell))
        p, f = dome(0.0105, math.pi / 2, 7, 16)
        for side in (1, -1):
            seat = self.loft.surface_y(0.048, 0.012 + self.arch(0.048))
            q = p * [1.0, 0.35, 1.5] * [1, side, 1] + [0, side * (abs(seat[1]) - 0.001), seat[2]]
            self.parts.append(Part(np.full(len(p), 0.048), q, [f if side == 1 else f[:, ::-1]], eye))
        self.legs(limb)
        self.feelers(limb)
        self.swimmerets(brush)

    @staticmethod
    def arch(s):
        """The back is bowed and the tail curls under."""
        s = np.asarray(s, float)
        return 0.085 - 0.42 * (s - 0.40) ** 2 - 0.55 * np.clip(s - 0.62, 0, None) ** 2

    def sculpt(self, s, v, p):
        p = p.copy()
        i = np.clip(np.searchsorted(self.PLATES, s, "right"), 1, len(self.PLATES) - 1)
        a, b = self.PLATES[i - 1], self.PLATES[i]
        u = np.clip((s - a) / (b - a), 0, 1)
        on = smooth(0.088, 0.098, s) * smooth(0.94, 0.90, s)
        flare = 1 + on * (0.055 * u**1.6 - 0.030)
        half = half_turn(v)
        # Side plates hang as separate rounded lobes.
        lobe = on * smooth(0.22, 0.05, half) * smooth(0.0, 0.03, half)
        p[..., 1] *= flare
        p[..., 2] = p[..., 2] * flare + 0.026 * lobe * (2 * u - 1) ** 2 + self.arch(s)
        return p

    def limbs_at(self, joints, radius, mat, s, sides=7, n=22):
        """A jointed tube through ``joints(state)``, an array (4, 3) in local axes."""
        x = np.linspace(0, 3, n)
        r = np.asarray(radius) * np.sqrt(np.clip(1 - (x / 3.02) ** 14, 0, 1))
        blend_ = np.exp(-0.5 * ((x[:, None] - x[None]) / 0.16) ** 2)
        blend_ /= blend_.sum(1, keepdims=True)

        def local(state):
            q = joints(state)
            line = np.stack([np.interp(x, np.arange(4), q[:, i]) for i in range(3)], 1)
            soft = blend_ @ line
            soft[0], soft[-1] = line[0], line[-1]
            return tube(soft, r, sides).reshape(-1, 3)

        self.parts.append(Part(np.full(n * sides, s), local, [grid_faces(n, sides, wrap=True)], mat))

    def legs(self, mat):
        x = np.linspace(0, 1, 22)
        # Root s, segment lengths, segment angles from straight down (+ is forward).
        rows = [(0.145, (0.07, 0.05, 0.045), (0.5, 0.9, -0.2)), (0.205, (0.08, 0.055, 0.05), (0.4, 0.8, -0.2)),
                (0.275, (0.09, 0.08, 0.08), (0.35, 0.15, -0.35)), (0.345, (0.09, 0.08, 0.08), (0.2, 0.1, -0.4)),
                (0.420, (0.10, 0.10, 0.09), (-0.5, -1.15, -0.35)), (0.495, (0.11, 0.12, 0.11), (-0.7, -1.35, -0.50)),
                (0.570, (0.11, 0.12, 0.12), (-0.9, -1.50, -0.65))]
        for i, (s, longs, bends) in enumerate(rows):
            top = float(self.arch(s)) - 0.105
            for side in (1, -1):

                def joints(state, i=i, side=side, longs=longs, bends=bends, top=top):
                    # Steps run from the back leg forward, left and right out of step.
                    p = TAU * state["cycles"] - i * 0.8 + (math.pi if side < 0 else 0)
                    swing, fold = 0.30 * math.sin(p), 0.22 * math.cos(p)
                    q = [np.array([0, side * 0.040, top])]
                    for k, (long, a) in enumerate(zip(longs, bends)):
                        a = a + swing * (1 - 0.2 * k) + fold * k
                        out = side * (0.36, 0.22, 0.10)[k]
                        step = np.array([math.sin(a), out, -math.cos(a)])
                        q.append(q[-1] + step / np.linalg.norm(step) * long)
                    return np.array(q)

                wide = 0.021 if i >= 4 else 0.014
                r = pchip([0, 0.12, 0.30, 0.42, 0.75, 1], [0.012, wide, 0.009, 0.0085, 0.006, 0.002], x)
                self.limbs_at(joints, r, mat, s)
        for k, (s, long) in enumerate(((0.875, 0.10), (0.915, 0.085), (0.950, 0.06))):
            for side in (1, -1):

                def tail(state, k=k, side=side, long=long, z=float(self.arch(s)) - 0.015):
                    a = 0.10 * math.sin(TAU * state["cycles"] - 2 - k * 0.5)
                    t = np.array([0, 0.4, 0.7, 1.0])[:, None] * long
                    return np.array([0, side * 0.012, z]) + t * [-1.0, side * 0.22, -0.30 - 0.12 * k + a]

                self.limbs_at(tail, 0.0075 * (1 - 0.7 * x), mat, s, 6)

    def feelers(self, mat):
        x = np.linspace(0, 1, 22)
        for low, long, drop in ((0.020, 0.30, 0.25), (-0.010, 0.38, 0.75)):
            for side in (1, -1):

                def feel(state, low=low, long=long, drop=drop, side=side):
                    p = TAU * state["cycles"] + low * 60 + side
                    a = 0.12 * math.sin(p)
                    t = np.array([0, 0.25, 0.6, 1.0])
                    fall = -drop * t**2 * 0.9 + 0.30 * t + a * t**1.5
                    return np.stack([0.030 + long * t, side * (0.012 + 0.34 * long * t**1.2),
                                     float(self.arch(0.02)) + low + long * fall], 1)

                self.limbs_at(feel, 0.0075 * (1 - 0.82 * x), mat, 0.02, 6)

    def swimmerets(self, mat):
        for i, s in enumerate((0.655, 0.735, 0.810)):
            z = float(self.arch(s)) - 0.075 + 0.012 * i
            for side in (1, -1):

                def beat(state, i=i):
                    p = TAU * state["cycles"] * 2 - i * 0.9
                    return 0.0, 0.85 * min(1.0, 0.35 + state["amp"]), 0.8, 0.0, p

                self.parts.append(fin_part(
                    s, [0, side * 0.026, z], [-0.35, side * 0.16, -1], [1, 0, -0.35], 0.105,
                    lambda r: 0.004 + 0 * r, lambda r: -0.004 + 0 * r, 0.004, mat, beat, 12, 6))
                self.parts.append(fin_part(
                    s, [0, side * 0.030, z], [-0.30, side * 0.50, -1], [1, 0, -0.30], 0.095,
                    lambda r: 0.012 * np.sin(np.pi * (0.1 + 0.9 * r)), lambda r: -0.012 * np.sin(np.pi * (0.1 + 0.9 * r)),
                    0.004, mat, beat, 12, 6))

    def brush(self, s, v, p):
        half = half_turn(v)
        cloud, speck = fbm(p, 14, 4, 41), fbm(p, 80, 3, 42)
        color = blend(srgb("#f3e6cf"), srgb("#e2c7a2"), smooth(0.35, 0.7, cloud))
        color = blend(color, srgb("#fff8ea"), 0.5 * smooth(0.25, 0.05, half))
        # The gut shows through the back as a faint warm shadow.
        gut = smooth(0.38, 0.46, half) * smooth(0.10, 0.18, s) * smooth(0.80, 0.60, s)
        color = blend(color, srgb("#c79a72"), 0.40 * gut)
        color = blend(color, srgb("#d9a878"), 0.35 * smooth(0.62, 0.72, speck))
        seam = np.abs(s[..., None] - self.PLATES).min(-1)
        color = blend(color, srgb("#8d6a4c"), 0.75 * smooth(0.0050, 0.0012, seam))
        color = blend(color, srgb("#d7a07c"), 0.5 * smooth(0.05, 0.0, s))
        return color * 0.9, 0.5 - 0.4 * smooth(0.006, 0.0, seam) + 0.15 * (speck - 0.5)


class SeaCucumber(Animal):
    """A hadal holothurian: a clear violet sac walking on tube feet, feeding tentacles down."""

    LENGTH = 0.12
    AXIS = "vertical"
    WAVE, HEAD, TAIL, POWER = 0.8, 0.010, 0.012, 1.0
    TEMPO, CRUISE = 0.28, 0.06
    CENTRE = 0.5
    BOX = (0.42, 0.42)
    FOOT = 0.185
    FEET = 8

    PROFILE = [
        (0.000, 0.000, 0.000, 0.000, -0.030, 2.0, 2.0),
        (0.010, 0.050, 0.044, 0.036, -0.030, 2.0, 2.2),
        (0.060, 0.096, 0.088, 0.066, -0.018, 2.0, 2.4),
        (0.160, 0.130, 0.124, 0.086, -0.004, 2.0, 2.6),
        (0.350, 0.150, 0.146, 0.098, 0.000, 2.0, 2.7),
        (0.550, 0.152, 0.150, 0.100, 0.000, 2.0, 2.7),
        (0.750, 0.132, 0.130, 0.092, 0.000, 2.0, 2.6),
        (0.900, 0.092, 0.090, 0.070, -0.004, 2.0, 2.3),
        (0.970, 0.052, 0.050, 0.042, -0.008, 2.0, 2.1),
        (1.000, 0.000, 0.000, 0.000, -0.010, 2.0, 2.0),
    ]

    def model(self):
        self.loft = Loft(self.PROFILE, 100, 72)
        tint = self.options.get("color") or "#c3aee6"
        body = self.mat(self.sac("cucumber_body", linear(tint), 0.34, 0.92))
        flesh = self.mat(self.sac("cucumber_foot", linear(tint) * 0.8 + 0.2 * linear("#f2c6e2"), 0.72, 0.98))
        gut = self.mat(skin("cucumber_gut", None, linear("#7d5a48"), rough=0.6, coat=0.0,
                            bump=0.004 * self.length, detail=0.6, detail_scale=26))
        self.gut(gut)
        shell = loft_part(self.loft, body)
        rest = shell.local(None)
        # Keep the ends tidy: only the middle swells as the wave passes.
        mid = smooth(0.0, 0.2, shell.s) * smooth(1.0, 0.8, shell.s)

        def swell(state):
            wave = np.sin(TAU * (2 * shell.s + state["cycles"]))
            out = rest * (1 + 0.055 * mid * wave)[:, None]
            out[:, 0] = 0.012 * mid * np.cos(TAU * (2 * shell.s + state["cycles"]))
            return out

        self.parts.append(Part(shell.s, swell, shell.faces, body, shell.uv))
        self.walk(flesh)
        self.horns(flesh)
        self.crown(flesh)

    @staticmethod
    def sac(name, color, clear, rim):
        """Watery skin: seen through in the middle, denser and paler at the outline."""
        m = Surface(name)
        n = m.n
        rest = n.attr("rest", "Vector")
        facing = n.math("POWER", n.add("ShaderNodeLayerWeight", {0: 0.5}, "Facing"), 1.5)
        fine = n.noise(rest, 26.0, 4.0, 0.6)
        tone = n.mix(n.range(fine, 0.35, 0.68), rgba(color * 0.62), rgba(color))
        tone = n.mix(facing, tone, rgba(np.minimum(color * 1.15 + 0.10, 1)))
        shader = n.add("ShaderNodeBsdfPrincipled", {
            "Base Color": tone, "Roughness": 0.16, "Coat Weight": 1.0, "Coat Roughness": 0.05,
            "Subsurface Weight": 0.3, "Subsurface Radius": (0.8, 0.5, 1.0), "Subsurface Scale": 0.03,
            "Normal": n.add("ShaderNodeBump", {"Strength": 0.35, "Distance": 0.0004, "Height": fine})})
        glow = n.add("ShaderNodeBsdfTranslucent", {0: tone})
        shader = n.add("ShaderNodeMixShader", {0: 0.35, 1: shader, 2: glow})
        mat = m.finish(shader, alpha=n.range(facing, 0.0, 0.8, clear, rim))
        mat.use_transparency_overlap = False
        return mat

    def gut(self, mat):
        x = np.linspace(0, 1, 90)
        s = 0.07 + 0.86 * x

        def local(state):
            y = 0.034 * np.sin(x * 9.5) * np.sin(np.pi * x)
            z = -0.030 + 0.030 * np.sin(x * 7 + 1) * np.sin(np.pi * x)
            r = 0.026 * np.sin(np.pi * np.clip(0.06 + 0.88 * x, 0, 1)) ** 0.4
            r = r * (1 + 0.16 * np.sin(TAU * (2 * s + state["cycles"])) + 0.10 * np.sin(x * 60))
            ring = tube(np.stack([-s, y, z], 1), r, 12)
            ring[..., 0] += s[:, None]
            return ring.reshape(-1, 3)

        self.parts.append(Part(np.repeat(s, 12), local, [grid_faces(90, 12, wrap=True)], mat))

    def horn(self, s, points, radius, mat, sides=10):
        """A soft cone hanging from the body at s along ``points(state)``."""
        n = len(radius)
        self.parts.append(Part(np.full(n * sides, s), lambda state: tube(points(state), radius, sides).reshape(-1, 3),
                               [grid_faces(n, sides, wrap=True)], mat))

    def walk(self, mat):
        x = 1 - (1 - np.linspace(0, 1, 20)) ** 2.2
        r = 0.027 * pchip([0, 0.3, 0.75, 1], [1.2, 0.85, 0.80, 1.0], x) * np.sqrt(1 - np.clip(x * 8 - 7, 0, 1) ** 2)
        for i in range(self.FEET):
            s = 0.15 + 0.72 * i / (self.FEET - 1)
            wide = float(np.interp(s, self.loft.rows[:, 0], self.loft.rows[:, 1])) * 0.72
            for side in (1, -1):

                def foot(state, i=i, side=side, wide=wide):
                    # Planted for two thirds of a cycle, then lifted and set forward.
                    u = (state["cycles"] + i * 0.25 + (0.5 if side < 0 else 0)) % 1
                    if u < 0.67:
                        ahead, lift = 0.030 - 0.060 * u / 0.67, 0.0
                    else:
                        q = (u - 0.67) / 0.33
                        ahead, lift = -0.030 + 0.060 * float(smooth(0, 1, q)), 0.030 * math.sin(math.pi * q)
                    y = side * (wide + 0.045 * np.sin(x * math.pi / 2))
                    return np.stack([ahead * x**1.3, y, -0.055 - (0.130 - lift) * x], 1)

                self.horn(s, foot, r, mat)

    def horns(self, mat):
        x = np.linspace(0, 1, 18)
        for i, (s, long) in enumerate(((0.20, 0.13), (0.34, 0.16), (0.55, 0.08), (0.78, 0.11))):
            z = float(np.interp(s, self.loft.rows[:, 0], self.loft.rows[:, 2])) * 0.86
            for side in (1, -1):

                def papilla(state, i=i, side=side, long=long, z=z):
                    p = TAU * state["cycles"] + i * 1.3 + side * 0.4
                    lean = 0.25 * math.sin(p) + 0.2 - 0.5 * (i > 1)
                    return np.stack([long * lean * x**1.5, side * (0.052 + 0.35 * long * x),
                                     z - 0.02 + long * x * (1 - 0.18 * x)], 1)

                self.horn(s, papilla, 0.020 * (1 - 0.72 * x) * np.sqrt(np.clip(1 - x**10, 0, 1)), mat)

    def crown(self, mat):
        """Ten feeding tentacles that take turns pressing on the mud."""
        x = 1 - (1 - np.linspace(0, 1, 22)) ** 2.0
        r = 0.0120 * pchip([0, 0.55, 0.9, 1], [1.0, 0.8, 1.5, 1.4], x) * np.sqrt(1 - np.clip(x * 7 - 6, 0, 1) ** 2)
        for k in range(10):
            a = (k + 0.5) * TAU / 10

            def feed(state, a=a, k=k):
                dab = 0.5 + 0.5 * math.sin(TAU * (state["cycles"] * 2 + k * 0.3))
                out = 0.030 + 0.052 * np.sin(x * 1.9)
                return np.stack([0.010 + 0.085 * x - 0.030 * x**2 + 0.5 * out * max(0, math.cos(a)) * x,
                                 out * math.sin(a), -0.045 + 0.4 * out * math.cos(a) - (0.075 + 0.035 * dab) * x**1.6], 1)

            self.horn(0.035, feed, r, mat, 9)


class School:
    """Many small fish in one mesh. Spacing is fixed by seed, never simulated.

    Each fish follows the path of the group late or early by its place in it, keeps
    clear of its neighbours, beats at its own phase and leans into its own turn.
    """

    LENGTH = 0.18
    TEMPO, CRUISE = 2.4, 2.2
    BOX = (0.3, 0.15)
    PROFILE = [
        (0.000, 0.000, 0.000, 0.000, 0.000, 2, 2),
        (0.010, 0.018, 0.018, 0.020, -0.004, 2, 2),
        (0.060, 0.038, 0.048, 0.052, -0.004, 2, 2),
        (0.180, 0.054, 0.082, 0.092, 0.000, 2, 1.8),
        (0.350, 0.056, 0.098, 0.115, 0.000, 2, 1.7),
        (0.520, 0.042, 0.078, 0.092, 0.000, 2, 1.7),
        (0.680, 0.022, 0.044, 0.050, 0.000, 2, 1.8),
        (0.790, 0.010, 0.024, 0.024, 0.000, 2, 2),
        (0.830, 0.003, 0.022, 0.022, 0.000, 2, 2),
    ]

    def __init__(self, name="school", length=None, seed=0, count=120, spread=(4, 2, 2), color=None,
                 accent=None):
        self.length = float(length or self.LENGTH)
        self.count, self.spread = count, np.array(spread, float) / 2
        rng = np.random.default_rng(seed + 77)
        self.slots = self.places(rng)
        self.phase = rng.random(count)
        self.size = rng.uniform(0.85, 1.12, count)
        self.seeds = rng.uniform(0, 1000, count)
        self.mat = self.scales(color or "#8fb4c4", accent or "#1f4a63", rng)
        self.object = self.assemble(name, rng)

    def places(self, rng):
        """Best-candidate points in an ellipsoid: even spacing without a grid."""
        chosen = np.empty((self.count, 3))
        for i in range(self.count):
            tries = rng.normal(size=(24, 3))
            tries *= rng.random((24, 1)) ** (1 / 3) / np.linalg.norm(tries, axis=1, keepdims=True)
            tries = tries * self.spread
            if i:
                near = np.linalg.norm((tries[:, None] - chosen[None, :i]) / [1.6, 1, 1], axis=2).min(1)
                chosen[i] = tries[near.argmax()]
            else:
                chosen[0] = tries[0]
        return chosen

    @staticmethod
    def scales(color, back, rng):
        m = Surface("school_skin")
        n = m.n
        rest = n.add("ShaderNodeSeparateXYZ", {0: n.attr("rest", "Vector")}).node.outputs
        tone = n.attr("tone", "Fac")
        flank = n.mix(tone, rgba(linear(color)), rgba(linear(color) * 1.5 + 0.05))
        c = n.mix(n.range(rest[2], 0.005, 0.045), flank, rgba(linear(back)))
        c = n.mix(n.range(rest[2], -0.02, -0.08), c, (0.85, 0.9, 0.9, 1))
        stripe = n.range(n.math("ABSOLUTE", n.math("SUBTRACT", rest[2], 0.012)), 0.012, 0.004)
        c = n.mix(n.math("MULTIPLY", stripe, 0.7), c, rgba(linear(color) * 1.2 + [0.15, 0.13, 0.0]))
        eye = n.vec("LENGTH", n.vec("MULTIPLY", n.vec("SUBTRACT", n.attr("rest", "Vector"), (0.085, 0, 0.012)), (1, 0, 1)))
        c = n.mix(n.range(eye, 0.026, 0.022), c, (0.9, 0.92, 0.85, 1))
        c = n.mix(n.range(eye, 0.017, 0.013), c, (0.005, 0.006, 0.01, 1))
        fin = n.range(rest[0], 0.82, 0.90)
        shine = n.math("MULTIPLY", n.math("SUBTRACT", 1.0, fin), 0.55)
        return m.finish(n.add("ShaderNodeBsdfPrincipled", {
            "Base Color": c, "Metallic": shine, "Roughness": 0.28, "Emission Color": rgba(linear(color)),
            "Emission Strength": n.math("MULTIPLY", n.math("SUBTRACT", m.glow, 1.0, clamp=True), 1.5)}), c)

    def assemble(self, name, rng):
        loft = Loft(self.PROFILE, 16, 12)
        v = np.linspace(0, 1, 12, endpoint=False)
        s, vv = np.meshgrid(loft.s, v, indexing="ij")
        body = loft.at(s, vv).reshape(-1, 3)
        faces = [grid_faces(16, 12, wrap=True)]
        verts, start = [body], len(body)

        def sheet(points, quads):
            nonlocal start
            for flip in (False, True):
                q = np.array(quads) + start
                faces.append(q[:, ::-1] if flip else q)
                verts.append(np.array(points, float))
                start += len(points)

        sheet([(0.80, 0, -0.022), (0.80, 0, 0.022), (0.90, 0, 0.075), (1.0, 0, 0.13), (0.92, 0, 0.0),
               (1.0, 0, -0.13), (0.90, 0, -0.075)], [(0, 1, 2, 4), (2, 3, 4, 4), (0, 4, 6, 6), (4, 5, 6, 6)])
        sheet([(0.36, 0, 0.09), (0.55, 0, 0.068), (0.56, 0, 0.10), (0.43, 0, 0.165)], [(0, 1, 2, 3)])
        sheet([(0.55, 0, -0.08), (0.70, 0, -0.045), (0.71, 0, -0.08), (0.62, 0, -0.13)], [(0, 1, 2, 3)])
        for side in (1, -1):
            sheet([(0.25, side * 0.05, -0.03), (0.29, side * 0.052, -0.05), (0.40, side * 0.10, -0.075),
                   (0.37, side * 0.09, -0.04)], [(0, 1, 2, 3)])
        self.rest = np.concatenate(verts)
        n = len(self.rest)
        tris, quads = [], []
        for f in faces:
            f = np.asarray(f)
            for row in f:
                (tris if len(set(row)) == 3 else quads).append(list(dict.fromkeys(row)))
        shift = np.arange(self.count)[:, None, None] * n
        every = [(np.array(k)[None] + shift).reshape(-1, len(k[0])) for k in (tris, quads) if k]
        rest = np.tile(self.rest, (self.count, 1))
        tone = np.repeat(rng.random(self.count), n)[:, None]
        return make_mesh(name, rest, every, [self.mat], None, None, {"rest": rest, "tone": np.repeat(tone, 3, 1)})

    def pose(self, path, t, clock, speed, cycles, avoid=(), glow=1.0, shown=1.0):
        """``path(t)`` gives (position, forward unit) for an array of times."""
        self.object.hide_render = shown <= 0.001
        if self.object.hide_render:
            return
        self.object.color = (glow, 0, 0, shown)
        dt = 0.08

        def where(time):
            p, ahead = path(time - self.slots[:, 0] / max(speed, 1e-6)) if speed > 1e-3 else self.mill(path, time, clock)
            left = np.stack([-ahead[:, 1], ahead[:, 0], 0 * ahead[:, 0]], 1)
            left /= np.linalg.norm(left, axis=1, keepdims=True) + 1e-9
            up = np.cross(ahead, left)
            swell = 1 + 0.14 * clock.wander(time, 5, 0.22)
            if speed > 1e-3:
                p = p + left * self.slots[:, 1:2] * swell + up * self.slots[:, 2:3] / swell
            gap = self.length * (0.55 if speed > 1e-3 else 0.30)
            p = p + gap * np.stack([clock.wander(time, self.seeds + k, 0.35) for k in range(3)], 1)
            for centre, radius in avoid:
                away = p - centre(time)
                d = np.linalg.norm(away, axis=1, keepdims=True) + 1e-6
                p = p + away / d * ((d**3 + radius**3) ** (1 / 3) - d)
            return p

        a, p, b = where(t - dt), where(t), where(t + dt)
        ahead = (b - a) * [1, 1, 0.45]
        rate = np.linalg.norm(ahead, axis=1, keepdims=True)
        ahead = ahead / (rate + 1e-9)
        turn = np.cross(p - a, b - p)[:, 2] / (rate[:, 0] ** 2 + 1e-9) * 4 / dt
        roll = np.clip(turn * 0.35, -0.7, 0.7)
        left = np.stack([-ahead[:, 1], ahead[:, 0], 0 * roll], 1)
        left /= np.linalg.norm(left, axis=1, keepdims=True) + 1e-9
        up = np.cross(ahead, left)
        c, d = np.cos(roll)[:, None], np.sin(roll)[:, None]
        left, up = c * left + d * up, c * up - d * left
        s, y, z = self.rest.T
        phase = TAU * (s[None] / 1.0 - cycles - self.phase[:, None])
        size = 0.012 + 0.10 * s**2
        wave = size * np.sin(phase)
        slope = 0.20 * s * np.sin(phase) + size * TAU * np.cos(phase)
        cos = 1 / np.sqrt(1 + slope**2)
        x = -(s - 0.4) + y * slope * cos
        y = wave + y * cos
        scale = (self.length * self.size)[:, None, None]
        out = x[..., None] * ahead[:, None] + y[..., None] * left[:, None] + z[None, :, None] * up[:, None]
        move_mesh(self.object, (p[:, None] + out * scale).reshape(-1, 3))

    def mill(self, path, time, clock):
        """A school with nowhere to go circles its centre."""
        p, _ = path(np.full(self.count, time))
        r = np.hypot(self.slots[:, 0], self.slots[:, 1]) * 0.75 + 0.35 * self.spread[:2].min()
        a = np.arctan2(self.slots[:, 1], self.slots[:, 0]) + clock.phase(
            time, self.length * 1.4 / (TAU * self.spread[:2].mean() * 0.8))
        ring = np.stack([r * np.cos(a), r * np.sin(a), self.slots[:, 2]], 1)
        ahead = np.stack([-np.sin(a), np.cos(a), 0 * a], 1)
        return p + ring, ahead


SPECIES = {
    "hero_fish": HeroFish,
    "blue_whale": BlueWhale,
    "whale_shark": WhaleShark,
    "anglerfish": Anglerfish,
    "jellyfish": Jellyfish,
    "school": School,
    "giant_squid": GiantSquid,
    "sperm_whale": SpermWhale,
    "amphipod": Amphipod,
    "sea_cucumber": SeaCucumber,
    "diver": Diver,
    "bus": Bus,
    "submersible": Submersible,
    "sea_turtle": SeaTurtle,
}


def make(species, name=None, length=None, seed=0, **options):
    return SPECIES[species](name or species, length, seed, **options)
