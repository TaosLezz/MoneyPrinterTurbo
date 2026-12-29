"""Big things to fall past: the bow of a sunken liner and a ghostly mountain for scale."""

import math

import numpy as np
from creatures import tube
from motionlib import look_at
from oceanlib import Surface, bpy, fbm, grid_faces, linear, make_mesh, smooth

FORE = 0.44  # where the raised deck at the bow ends


def beam(s):
    return 0.205 * (1 - (1 - np.clip(s / 0.8, 0, 1)) ** 2.1)


def deck(s):
    return 0.300 + 0.030 * (1 - s) ** 2 + 0.040 * (np.asarray(s) < FORE)


class Build:
    def __init__(self):
        self.v, self.f, self.c, self.n = [], [], [], 0

    def add(self, verts, faces, color):
        verts = np.asarray(verts, float).reshape(-1, 3)
        self.v.append(verts)
        self.c.append(np.broadcast_to(color, (len(verts), 3)))
        self.f.append(np.asarray(faces) + self.n)
        self.n += len(verts)

    def rod(self, points, radius, color, sides=8):
        ring = np.asarray(tube(points, radius, sides), float)
        self.add(ring, grid_faces(ring.shape[0], ring.shape[1], wrap=True), color)

    def box(self, low, high, color):
        x, y, z = np.meshgrid(*zip(low, high), indexing="ij")
        self.add(np.stack([x, y, z], -1), [[0, 1, 3, 2], [4, 6, 7, 5], [0, 4, 5, 1], [2, 3, 7, 6],
                                           [0, 2, 6, 4], [1, 5, 7, 3]], color)


def wreck_bow(seed):
    """The first 60 m or so of an old liner, x forward from the break, upright and rusted."""
    rust, dark, pale = linear("#6e3a1c"), linear("#241610"), linear("#a89a78")
    orange, mud = linear("#a4561f"), linear("#6d6350")
    rng, g = np.random.default_rng(seed + 9), Build()

    def weathered(p):
        # Iron runs down the plates, so every colour is stretched along the fall.
        streak, run = fbm(p * [60, 60, 5], 1.0, 4, 3), fbm(p * [130, 130, 9], 1.0, 4, 6)
        col = dark + (rust - dark) * smooth(0.32, 0.62, streak)[..., None]
        return col + (orange - col) * (0.75 * smooth(0.55, 0.78, run))[..., None]

    s, v = np.meshgrid(np.linspace(0, 1, 420) ** 1.15, np.linspace(0, 1, 130), indexing="ij")
    for side in (1, -1):
        top = deck(s)
        wide = beam(s) * v ** (0.95 - 0.70 * smooth(0.0, 0.7, s))
        p = np.stack([1 - s - 0.05 * (1 - v) ** 3 * (1 - s), side * wide, v * top], -1)
        col = weathered(p)
        # Rust hanging down in drips, and rows of portholes.
        drip = smooth(0.50, 0.75, fbm(p * [90, 90, 7], 1.0, 3, 21))
        p[..., 1] += side * 0.0035 * drip * smooth(0.02, 0.10, s)
        for row, first in ((0.80, 0.10), (0.62, 0.16)):
            port = np.hypot((np.mod(s / 0.030, 1) - 0.5) * 0.030, (v - row) * 0.33)
            shut = smooth(0.0034, 0.0050, port) * (s > first) + (s <= first)
            rim = np.exp(-(((port - 0.0052) / 0.0012) ** 2)) * (s > first)
            col = col * (0.08 + 0.92 * shut)[..., None] + pale * (0.35 * rim)[..., None]
        col = col * (1 - 0.6 * smooth(0.010, 0.004, np.abs(v - 0.90) * 0.33))[..., None]
        # Plates the current has eaten through, ragged and black behind.
        gone = smooth(0.655, 0.69, fbm(p * [1, 1, 1.6], 17, 5, 44)) * smooth(0.10, 0.2, s) * smooth(0.95, 0.80, v)
        lip = smooth(0.625, 0.655, fbm(p * [1, 1, 1.6], 17, 5, 44)) * (1 - gone)
        col = col * (1 - 0.97 * gone)[..., None] + orange * (0.35 * lip * smooth(0.10, 0.2, s))[..., None]
        faces = grid_faces(420, 130)
        g.add(p, faces if side < 0 else faces[:, ::-1], col.reshape(-1, 3))
    # Decks in two levels with the step between them.
    for a, b in ((0.0, FORE - 1e-4), (FORE, 1.0)):
        s, w = np.meshgrid(np.linspace(a, b, 520), np.linspace(-1, 1, 260), indexing="ij")
        p = np.stack([1 - s, w * beam(s) * 0.995, deck(s) - 0.004], -1)
        across = w * beam(s) / 0.0065
        # Bare iron under rotten planks: the seams run fore and aft, and each plank has its own tone.
        tone = 0.72 + 0.5 * np.modf(np.abs(np.sin(np.floor(across) * 12.9898 + 3.1) * 43758.5453))[0]
        seam = smooth(0.0, 0.22, np.abs(np.mod(across, 1) - 0.5) * 2)
        grain = fbm(p * [30, 260, 1], 1.0, 4, 8)
        col = dark + (rust * 0.75 - dark) * (0.35 + 0.65 * smooth(0.30, 0.66, grain))[..., None]
        col = col * (tone * (0.45 + 0.55 * seam))[..., None]
        # A century of silt: a thin film everywhere, thicker amidships and in the lee of the rail.
        film = 0.55 * fbm(p, 9, 6, 31) + 0.45 * fbm(p * [1, 2, 1], 40, 5, 32)
        silt = smooth(0.34, 0.70, film + 0.10 * (1 - np.abs(w)) + 0.10 * smooth(0.90, 0.99, np.abs(w)))
        col = col + (mud * 0.62 - col) * (0.72 * silt)[..., None]
        run = smooth(0.56, 0.74, fbm(p * [40, 9, 1], 1.0, 5, 33)) * (1 - 0.6 * silt)
        col = col + (orange * 0.6 - col) * (0.45 * run)[..., None]
        field = fbm(p, 12, 6, 47)
        rim = smooth(0.61, 0.655, field) * smooth(0.70, 0.665, field)
        col = col + (orange * 0.8 - col) * (0.5 * rim)[..., None]
        col = col * (1 - 0.96 * smooth(0.655, 0.675, field))[..., None]
        g.add(p, grid_faces(520, 260), col.reshape(-1, 3))
    w, z = np.meshgrid(np.linspace(-1, 1, 30), np.linspace(0, 1, 6), indexing="ij")
    p = np.stack([0 * w + 1 - FORE, w * beam(FORE), deck(1.0) + z * (deck(FORE - 1e-3) - deck(1.0))], -1)
    g.add(p, grid_faces(30, 6), weathered(p).reshape(-1, 3))
    # The rail round the bow, broken in places.
    iron = rust * 0.8 + pale * 0.35
    run = np.linspace(FORE, 0.004, 60)
    edge = [(1 - q, k * beam(q) * 0.985, deck(q)) for k, qs in ((1, run), (-1, run[::-1])) for q in qs]
    edge = np.array(edge)
    for high in (0.009, 0.017, 0.025):
        g.rod(edge + [0, 0, high], 0.0019, iron, 6)
    for k in range(0, len(edge), 2):
        if rng.random() > 0.12:
            g.rod([edge[k], edge[k] + [rng.normal(0, 0.001), rng.normal(0, 0.001), 0.026]], 0.0019, iron, 6)
    # Winches, bollards, hatch, anchor crane, fallen mast and the front of the bridge.
    top = deck(0.2)
    for x, y in ((0.86, 0.022), (0.86, -0.022), (0.76, 0.045), (0.76, -0.045), (0.68, 0.075), (0.68, -0.075)):
        g.rod([[x, y, top - 0.004], [x, y, top + 0.006], [x, y, top + 0.009], [x, y, top + 0.014]],
              np.array([0.006, 0.0045, 0.0075, 0.0070]), iron, 14)
    g.box((0.60, -0.030, top - 0.01), (0.66, 0.030, top + 0.010), rust * 0.6)
    g.rod([[0.90, 0, top], [0.90, 0, top + 0.040], [0.955, 0, top + 0.062]], 0.0032, iron, 10)
    low = deck(0.8)
    g.box((0.36, -0.045, low - 0.01), (0.46, 0.045, low + 0.012), rust * 0.6)
    g.rod([[0.50, 0.01, low], [0.30, 0.0, low + 0.055], [0.10, -0.02, low + 0.115]], np.array([0.010, 0.008, 0.006]),
          iron, 14)
    for level, (x, wide) in enumerate(((0.16, 0.19), (0.13, 0.17), (0.10, 0.13))):
        base = low + 0.036 * level
        g.box((-0.02, -wide, base - 0.004), (x, wide, base + 0.034), pale * 0.5 + rust * 0.3)
        for y in np.linspace(-wide + 0.02, wide - 0.02, 13 - 2 * level):
            g.box((x, y - 0.0048, base + 0.012), (x + 0.0012, y + 0.0048, base + 0.024), dark * 0.3)
    m = Surface("wreck")
    grain = m.n.noise(m.n.attr("rest", "Vector"), 260.0, 5.0, 0.65)
    mat = m.finish(m.n.add("ShaderNodeBsdfPrincipled", {
        "Base Color": m.n.attr("col"), "Roughness": 0.85,
        "Normal": m.n.add("ShaderNodeBump", {"Strength": 0.6, "Distance": 0.25, "Height": grain})}))
    v = np.concatenate(g.v)
    return make_mesh("wreck", v - [0.5, 0, 0.2], g.f, [mat], colors={"col": np.concatenate(g.c), "rest": v})


def mountain(seed):
    """A steep three-sided peak, drawn as a pale ghost: a measure, not a real thing down there."""
    n = 420
    u = np.linspace(-1, 1, n)
    x, y = np.meshgrid(u, u, indexing="ij")
    r, a = np.hypot(x, y), np.arctan2(y, x)
    ridge = np.max([np.cos(a - k) for k in (0.35, 2.35, 4.35)], 0)
    p = np.stack([x, y, 0 * x], -1)
    folds = 1 - np.abs(2 * fbm(p, 3.2, 6, 14) - 1)
    crags = 1 - np.abs(2 * fbm(p, 9.0, 5, 15) - 1)
    # Ribs that run down from the summit, bent a little so they do not look ruled.
    bend = a + 0.5 * (fbm(p, 2.0, 3, 16) - 0.5)
    round_ = np.stack([np.cos(bend) * 2.6, np.sin(bend) * 2.6, r * 0.9], -1)
    ribs = 1 - np.abs(2 * fbm(round_, 1.9, 4, 17) - 1)
    h = np.clip(1 - r * (1.42 - 0.38 * ridge), 0, 1) ** 1.12
    away = smooth(0.0, 0.22, r)
    h = h + away * smooth(0, 0.12, h) * (0.13 * (folds - 0.6) + 0.17 * (ribs - 0.7) + 0.035 * (crags - 0.6))
    verts = np.stack([x, y, h], -1).reshape(-1, 3)
    gx, gy = np.gradient(h, u, u)
    steep = np.hypot(gx, gy)
    snow = smooth(3.4, 1.9, steep) * smooth(0.10, 0.45, h + 0.25 * (folds - 0.6))
    sun = np.clip((0.75 * gy - 0.60 * gx + 0.30) / np.sqrt(1 + steep**2), 0, 1.0) ** 0.9
    col = (linear("#31485f") + (linear("#f2f8ff") - linear("#31485f")) * snow[..., None]) * (0.07 + 1.15 * sun)[..., None]
    # It fades into the colour of the water behind it: see-through pixels would show as grain.
    fade = smooth(0.0, 0.22, h).reshape(-1, 1)
    ghost = Surface("ghost_mountain")
    mat, nodes = ghost.mat, ghost.n
    out = mat.node_tree.nodes.new("ShaderNodeOutputMaterial")
    nodes.put(out.inputs[0], nodes.add("ShaderNodeMixShader", {
        0: nodes.math("MULTIPLY", nodes.attr("solid", "Fac"), nodes.value("shown", 1.0)),
        1: nodes.add("ShaderNodeEmission", {0: ghost.water().outputs["Color"], 1: 1.0}),
        2: nodes.add("ShaderNodeEmission", {0: nodes.attr("col"), 1: nodes.value("bright", 1.0)})}))
    obj = make_mesh("mountain", verts, [grid_faces(n, n, flip=True)], [mat],
                    colors={"col": col.reshape(-1, 3), "solid": np.repeat(fade, 3, 1)})
    obj.visible_shadow = False
    return obj


class Landmark:
    def __init__(self, spec, course, seed):
        self.spec, self.course = spec, course
        self.obj = {"wreck_bow": wreck_bow, "mountain": mountain}[spec["kind"]](seed)
        self.keys = [(k["t"], k["at"]) for k in spec["path"]]
        size = spec["size"]
        self.obj.scale = (size, size, size)
        self.obj.rotation_euler = [math.radians(d) for d in (spec["roll"], -spec["pitch"], spec["heading"])]
        self.ghost = spec["kind"] == "mountain"
        self.lamps = []
        hull = np.empty(3 * len(self.obj.data.vertices), np.float32)
        self.obj.data.vertices.foreach_get("co", hull)
        hull = hull.reshape(-1, 3)[:: max(1, len(hull) // 9000)]
        self.hull = size * hull @ np.array(self.obj.rotation_euler.to_matrix()).T
        if self.ghost:
            self.obj.data.materials[0].node_tree.nodes["bright"].outputs[0].default_value = 0.55 * spec["light"]
        elif spec["light"]:  # its own light: the lamps of a small craft would not reach
            # A searchlight from beside the camera sweeps the plates; a weak cold one keeps the outline.
            for at, power, color in ((None, 1.0, (1.0, 0.95, 0.86)), ((0.2, 0.9, 0.5), 0.12, (0.35, 0.62, 0.85))):
                data = bpy.data.lights.new("landmark", "AREA" if at else "SPOT")
                if at:
                    data.size = 0.35 * size
                else:
                    data.spot_size, data.spot_blend, data.shadow_soft_size = 1.9, 1.0, 0.3
                data.energy, data.color = 120 * power * spec["light"] * size**2, color
                lamp = bpy.data.objects.new("landmark", data)
                bpy.context.scene.collection.objects.link(lamp)
                only = bpy.data.collections.new("landmark")  # lights nothing else
                only.objects.link(self.obj)
                lamp.light_linking.receiver_collection = only
                # The searchlight sits by the tail of the craft: its propellers would chop the beam.
                lamp.light_linking.blocker_collection = only
                self.lamps.append((lamp, np.array(at) * size if at else None))

    def update(self, t):
        from mathutils import Matrix

        at = self.course(t, self.keys)
        self.obj.location = at
        inside = self.spec["path"][0]["t"] - 1e-6 <= t <= self.spec["path"][-1]["t"] + 1e-6
        self.obj.hide_render = not inside
        turn = self.obj.rotation_euler.to_matrix()
        for lamp, off in self.lamps:
            # The searchlight sits where the craft falls, at the origin, and looks a bit down.
            eye = np.array([0.0, -1.0, 1.0]) if off is None else np.array(at) + np.array(turn) @ off
            to = np.array(at) + [0, 0, 0.12 * self.spec["size"]] if off is None else np.array(at)
            m = np.eye(4)
            m[:3, :3], m[:3, 3] = look_at(eye, to), eye
            if off is None:  # dimmed as it comes near, as an exposure would
                near = float(np.linalg.norm(self.hull + at - eye, axis=1).min())
                lamp.data.energy = 170 * self.spec["light"] * (1.5 + near) ** 2
            lamp.matrix_world, lamp.hide_render = Matrix(m), not inside
        if self.ghost:
            ends = self.spec["path"][0]["t"], self.spec["path"][-1]["t"]
            shown = smooth(ends[0], ends[0] + 0.4, t) * smooth(ends[1], ends[1] - 0.4, t)
            self.obj.data.materials[0].node_tree.nodes["shown"].outputs[0].default_value = 0.85 * float(shown)


__all__ = ["Landmark"]
