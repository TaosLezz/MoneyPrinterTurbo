"""Mud thrown up when something settles on the sea floor: a low ring that rolls outward,
billows and hangs in the water long after the landing."""

import math

import numpy as np
from oceanlib import Surface, grid_faces, linear, make_mesh, move_mesh, smooth

TAU = 2 * math.pi
PER = 150


def ball(rows=10, cols=14):
    a, b = np.linspace(0.02, math.pi - 0.02, rows), np.arange(cols) * TAU / cols
    ring = np.stack([np.sin(a)[:, None] * np.cos(b), np.sin(a)[:, None] * np.sin(b),
                     np.repeat(np.cos(a)[:, None], cols, 1)], -1)
    return ring.reshape(-1, 3), grid_faces(rows, cols, wrap=True)


class Silt:
    """``bursts`` have a time, a place on the floor and the reach of the cloud in metres."""

    def __init__(self, seabed, bursts, seed=0):
        self.seabed, self.bursts = seabed, bursts
        self.ball, faces = ball()
        count = PER * len(bursts)
        rng = np.random.default_rng(seed + 71)
        self.rnd = rng.random((count, 6))
        rest = np.tile(self.ball, (count, 1)) + np.repeat(rng.uniform(0, 30, (count, 3)), len(self.ball), 0)
        tiled = (faces[None] + np.arange(count)[:, None, None] * len(self.ball)).reshape(-1, 4)
        self.obj = make_mesh("silt", np.tile(self.ball, (count, 1)), [tiled], [self._skin()],
                             colors={"rest": rest, "life": np.zeros((len(rest), 3))})
        self.obj.visible_shadow = False

    def _skin(self):
        s = Surface("silt")
        n = s.n
        facing = n.vec("DOT_PRODUCT", s.geo.outputs["Incoming"], s.geo.outputs["Normal"])
        curd = n.noise(n.attr("rest", "Vector"), 1.1, 5.0, 0.62)
        alpha = n.math("MULTIPLY", n.math("POWER", n.range(facing, 0.0, 1.0), 1.7), n.range(curd, 0.30, 0.72))
        alpha = n.math("MULTIPLY", alpha, n.attr("life", "Fac"))
        mud = linear("#b9a988")
        return s.finish(n.add("ShaderNodeBsdfDiffuse", {0: (*mud, 1)}), alpha=alpha)

    def update(self, t):
        places, sizes, fades = [], [], []
        for k, burst in enumerate(self.bursts):
            r = self.rnd[k * PER:(k + 1) * PER]
            reach = burst["reach"]
            age = t - burst["t"] - 0.22 * r[:, 0]
            live = np.maximum(age, 0)
            # Fast at first, then the water stops it: most of the way in half a second.
            far = reach * (0.22 + (0.35 + 0.65 * r[:, 1]) * (1 - np.exp(-2.1 * live)))
            turn = TAU * r[:, 2] + 0.25 * (r[:, 3] - 0.5) * live
            x = burst["at"][0] + far * np.cos(turn)
            y = burst["at"][1] + far * np.sin(turn)
            size = reach * (0.07 + 0.26 * (1 - np.exp(-1.1 * live)) * (0.6 + 0.8 * r[:, 4]))
            lift = reach * (0.05 + 0.42 * r[:, 5] ** 2 * (1 - np.exp(-0.8 * live)))
            z = self.seabed.height(x, y) + self.seabed.root.location.z + lift
            places.append(np.stack([x, y, z], 1))
            sizes.append(size)
            fades.append(np.where(age > 0, smooth(0, 0.18, age) * np.exp(-0.95 * np.maximum(live - 0.5, 0)), 0) * 0.55)
        place, size, fade = np.concatenate(places), np.concatenate(sizes), np.concatenate(fades)
        size = np.where(fade > 0, size, 0)
        verts = place[:, None] + self.ball[None] * size[:, None, None] * [1, 1, 0.72]
        move_mesh(self.obj, verts.reshape(-1, 3))
        full = np.ones((len(self.ball) * len(fade), 4), np.float32)
        full[:, :3] = np.repeat(fade, len(self.ball))[:, None]
        self.obj.data.attributes["life"].data.foreach_set("color", full.ravel())


__all__ = ["Silt"]
