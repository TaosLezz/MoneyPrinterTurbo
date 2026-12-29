"""Low-polygon trees, grass and rocks as plain arrays. Needs numpy only.

Every builder returns (vertices, triangles, colours) with the foot at the origin and
heights in metres, so one style fits models from different makers.
"""

import math

import numpy as np

try:
    from app.creative.blender.oceanlib import fbm, linear
except ImportError:  # inside Blender only the scene folder is on sys.path
    from oceanlib import fbm, linear

TAU = 2 * math.pi


class Build:
    def __init__(self):
        self.verts, self.faces, self.colors, self.count = [], [], [], 0

    def add(self, verts, faces, colors):
        verts = np.asarray(verts, float)
        self.verts.append(verts)
        self.faces.append(np.asarray(faces, int) + self.count)
        self.colors.append(np.broadcast_to(np.asarray(colors, float), (len(verts), 3)))
        self.count += len(verts)

    def done(self):
        return np.concatenate(self.verts), np.concatenate(self.faces), np.concatenate(self.colors)


def ball(level):
    """Unit icosphere: (vertices, triangles)."""
    t = (1 + 5**0.5) / 2
    verts = [(-1, t, 0), (1, t, 0), (-1, -t, 0), (1, -t, 0), (0, -1, t), (0, 1, t),
             (0, -1, -t), (0, 1, -t), (t, 0, -1), (t, 0, 1), (-t, 0, -1), (-t, 0, 1)]
    faces = [(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4),
             (11, 10, 2), (10, 7, 6), (7, 1, 8), (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8),
             (3, 8, 9), (4, 9, 5), (2, 4, 11), (6, 2, 10), (8, 6, 7), (9, 8, 1)]
    verts = [np.array(v) / math.hypot(1, t) for v in verts]
    for _ in range(level):
        middle, split = {}, []
        for f in faces:
            mids = []
            for a, b in ((f[0], f[1]), (f[1], f[2]), (f[2], f[0])):
                key = (min(a, b), max(a, b))
                if key not in middle:
                    m = verts[a] + verts[b]
                    middle[key] = len(verts)
                    verts.append(m / np.linalg.norm(m))
                mids.append(middle[key])
            x, y, z = mids
            split += [(f[0], x, z), (f[1], y, x), (f[2], z, y), (x, y, z)]
        faces = split
    return np.array(verts), np.array(faces)


BALLS = {level: ball(level) for level in (1, 2, 3)}


def tube(out, path, radii, color, sides=7, tip=None):
    """A bent, tapering trunk or branch along a list of points."""
    path = np.asarray(path, float)
    along = np.gradient(path, axis=0)
    along /= np.linalg.norm(along, axis=1, keepdims=True)
    a = np.cross(along, (0.13, 1.0, 0.07))
    a /= np.linalg.norm(a, axis=1, keepdims=True)
    b = np.cross(along, a)
    ring = np.arange(sides) / sides * TAU
    verts = (path[:, None] + np.asarray(radii)[:, None, None]
             * (np.cos(ring)[None, :, None] * a[:, None] + np.sin(ring)[None, :, None] * b[:, None]))
    n = len(path)
    i, j = np.meshgrid(np.arange(n - 1), np.arange(sides), indexing="ij")
    k = (j + 1) % sides
    q = np.stack([i * sides + j, i * sides + k, (i + 1) * sides + k, (i + 1) * sides + j], -1).reshape(-1, 4)
    faces = np.concatenate([q[:, (0, 1, 2)], q[:, (0, 2, 3)]])
    shade = np.asarray(color) * np.linspace(0.8, 1.1, n)[:, None]
    if tip is not None:
        shade[-1] = tip
    out.add(verts.reshape(-1, 3), faces, np.repeat(shade, sides, 0))


def blob(out, centre, size, dark, light, rng, level=2, rough=0.35):
    """A lump of leaves or a rock, lit from above through its colours."""
    verts, faces = BALLS[level]
    bump = fbm(verts + rng.random(3) * 50, 1.7, 2) - 0.5
    shape = verts * (1 + rough * 2 * bump[:, None]) * np.asarray(size)
    up = np.clip(verts[:, 2] * 0.5 + 0.5 + bump * 0.5, 0, 1)[:, None]
    out.add(shape + centre, faces, dark * (1 - up) + light * up)


def frond(out, base, angle, length, rise, droop, width, dark, light, leaves=11):
    """An arching stalk with a comb of leaflets on both sides."""
    s = np.linspace(0, 1, leaves + 1)
    reach = length * (s - 0.12 * droop * s**3)
    z = rise * length * s - droop * length * 0.62 * s**2.2
    d = np.array([math.cos(angle), math.sin(angle), 0])
    side = np.array([-d[1], d[0], 0])
    spine = np.asarray(base) + reach[:, None] * d + z[:, None] * [0, 0, 1]
    verts, faces, colors = [], [], []
    for k in range(leaves):
        u = (k + 0.5) / leaves
        w = width * length * math.sin(math.pi * min(1, 0.16 + 0.84 * u)) ** 0.75 + 0.02 * length
        a, b = spine[k], spine[k + 1]
        for sign in (1, -1):
            tip = (a + b) / 2 + sign * side * w + d * w * 0.55 - np.array([0, 0, w * 0.32])
            n = len(verts)
            verts += [a, b, tip]
            faces.append((n, n + 1, n + 2) if sign > 0 else (n + 1, n, n + 2))
            tone = dark + (light - dark) * (0.35 + 0.65 * u)
            colors += [tone * 0.8, tone * 0.85, tone * 1.15]
    out.add(verts, faces, np.array(colors))


# ---------------------------------------------------------------- plants


def broadleaf(rng, dark, light, bark, height=9.0, flat=0.75, crowns=7, wide=1.0):
    out = Build()
    lean = rng.normal(0, 0.05, 2) * height
    trunk = [(lean[0] * s**2, lean[1] * s**2, height * 0.62 * s) for s in np.linspace(0, 1, 6)]
    r = 0.035 * height
    tube(out, trunk, r * np.array([1.5, 1.0, 0.85, 0.75, 0.6, 0.45]), bark)
    top = np.array(trunk[-1])
    for k in range(crowns):
        a = TAU * (k * 0.618 + rng.random() * 0.1)
        far = height * wide * (0.0 if k == 0 else rng.uniform(0.14, 0.24))
        at = top + [math.cos(a) * far, math.sin(a) * far, height * (0.2 if k == 0 else rng.uniform(-0.02, 0.15))]
        if k:
            tube(out, [top - (0, 0, height * 0.12), (top + at) / 2, at], [r * 0.45, r * 0.3, r * 0.15], bark, 5)
        size = height * rng.uniform(0.16, 0.22) * wide
        blob(out, at, (size, size, size * flat), dark, light, rng)
    return out.done()


def acacia(rng, dark, light, bark, height=7.0):
    out = Build()
    fork = np.array([rng.normal(0, 0.3), rng.normal(0, 0.3), height * 0.42])
    r = 0.03 * height
    tube(out, [(0, 0, 0), fork * [0.3, 0.3, 0.5], fork], [r * 1.4, r, r * 0.8], bark)
    for k in range(5):
        a = TAU * k / 5 + rng.uniform(-0.3, 0.3)
        far = height * rng.uniform(0.28, 0.5)
        at = np.array([math.cos(a) * far, math.sin(a) * far, height * rng.uniform(0.86, 0.98)])
        tube(out, [fork, (fork + at) / 2 + (0, 0, -0.04 * height), at], [r * 0.6, r * 0.4, r * 0.18], bark, 5)
        size = height * rng.uniform(0.26, 0.36)
        blob(out, at, (size, size, size * 0.24), dark, light, rng)
    return out.done()


def conifer(rng, dark, light, bark, height=11.0, snow=0.0):
    out = Build()
    tube(out, [(0, 0, 0), (0, 0, height * 0.5), (0, 0, height * 0.95)],
         height * np.array([0.026, 0.018, 0.004]), bark, 6)
    tiers, white = 12, linear("#eef4fb")
    for k in range(tiers):
        u = k / (tiers - 1)
        low, high = height * (0.12 + 0.78 * u), height * (0.30 + 0.71 * u)
        wide = height * 0.21 * (1 - u) ** 0.85 + 0.028 * height
        spikes = 11
        ring = (np.arange(spikes * 2) / (spikes * 2) + rng.random() / spikes) * TAU
        far = np.where(np.arange(spikes * 2) % 2, 0.72, 1.0) * wide * rng.uniform(0.86, 1.12, spikes * 2)
        drop = np.where(np.arange(spikes * 2) % 2, 0.05, -0.035) * height * (1.1 - u)
        rim = np.stack([np.cos(ring) * far, np.sin(ring) * far, low + drop], 1)
        verts = np.concatenate([[(0, 0, high)], rim, [(0, 0, low + 0.07 * height * (1 - u))]])
        i = np.arange(spikes * 2)
        j = (i + 1) % (spikes * 2)
        faces = np.concatenate([np.stack([i * 0, i + 1, j + 1], 1),
                                np.stack([i * 0 + len(verts) - 1, j + 1, i + 1], 1)])
        tone = np.repeat(light[None], len(verts), 0) * rng.uniform(0.85, 1.1)
        tone[0], tone[-1] = dark * 1.1, dark * 0.5
        cover = snow * np.concatenate([[1.0], np.where(i % 2, 1.0, 0.55), [0.0]])[:, None]
        out.add(verts, faces, tone * (1 - cover) + white * cover)
    return out.done()


def palm(rng, dark, light, bark, height=8.0):
    """A tree fern or palm: a slim curved trunk under a crown of fronds."""
    out = Build()
    bend, a = rng.uniform(0.03, 0.16) * height, rng.random() * TAU
    s = np.linspace(0, 1, 9)
    path = np.stack([math.cos(a) * bend * s**2, math.sin(a) * bend * s**2, height * s], 1)
    radii = height * 0.024 * (1.5 - 0.75 * s) * (1 + 0.12 * (np.arange(9) % 2))
    tube(out, path, radii, bark, 8)
    count = 15
    for k in range(count):
        ring = k % 3
        frond(out, path[-1], TAU * k * 0.382, height * rng.uniform(0.36, 0.46), (0.75, 0.42, 0.12)[ring],
              (0.75, 0.95, 1.0)[ring], 0.15, dark, light)
    blob(out, path[-1], np.full(3, height * 0.03), bark, bark * 1.2, rng, 1)
    return out.done()


def fern(rng, dark, light, _bark=None, height=0.9):
    out = Build()
    count = int(rng.integers(8, 12))
    for k in range(count):
        frond(out, (0, 0, 0), TAU * (k / count + rng.uniform(-0.03, 0.03)), height * rng.uniform(1.0, 1.5),
              rng.uniform(0.7, 1.1), rng.uniform(0.9, 1.3), 0.17, dark, light, 9)
    return out.done()


def bush(rng, dark, light, _bark=None, height=1.1):
    out = Build()
    for k in range(5):
        a, far = TAU * k / 5 + rng.random(), height * (0.0 if k == 0 else 0.5)
        size = height * rng.uniform(0.38, 0.55)
        blob(out, (math.cos(a) * far, math.sin(a) * far, size * 0.6), (size, size, size * 0.85), dark, light, rng, 1)
    return out.done()


def cactus(rng, dark, light, _bark=None, height=3.6):
    out = Build()

    def limb(path, r):
        n = len(path)
        fall = np.concatenate([np.full(n - 2, 1.0), [0.8, 0.12]])
        tube(out, path, r * fall, (dark + light) / 2, 10, light)

    limb([(0, 0, height * s) for s in (0, 0.25, 0.5, 0.75, 0.94, 1.0)], 0.062 * height)
    for k in range(int(rng.integers(1, 4))):
        a, z = TAU * (k / 3 + rng.random() * 0.15), height * rng.uniform(0.32, 0.55)
        c, s, far, top = math.cos(a), math.sin(a), height * 0.2, height * rng.uniform(0.22, 0.36)
        limb([(0, 0, z), (c * far * 0.6, s * far * 0.6, z), (c * far, s * far, z + far * 0.35),
              (c * far, s * far, z + top * 0.8), (c * far, s * far, z + top)], 0.04 * height)
    return out.done()


def rock(rng, dark, light, _bark=None, height=1.0):
    out = Build()
    size = height * np.array([rng.uniform(0.7, 1.3), rng.uniform(0.6, 1.0), rng.uniform(0.45, 0.8)])
    blob(out, (0, 0, size[2] * 0.35), size, dark, light, rng, 2, 0.5)
    return out.done()


KINDS = {"broadleaf": broadleaf, "acacia": acacia, "conifer": conifer, "palm": palm, "fern": fern,
         "bush": bush, "cactus": cactus, "rock": rock}


def blades(spots, sizes, tones, rng, per=9):
    """Grass: ``per`` curved blades at each spot. Returns (vertices, triangles, colours,
    bend) where bend is how far each vertex follows the wind."""
    n = len(spots) * per
    at = np.repeat(spots, per, 0) + np.pad(rng.normal(0, 0.12, (n, 2)), ((0, 0), (0, 1))) * np.repeat(sizes, per)[:, None] * 3
    tall = np.repeat(sizes, per) * rng.uniform(0.6, 1.15, n)
    angle = rng.random(n) * TAU
    side = np.stack([np.cos(angle), np.sin(angle), np.zeros(n)], 1)
    lean = np.stack([-np.sin(angle), np.cos(angle), np.zeros(n)], 1) * rng.uniform(0.15, 0.75, n)[:, None]
    w = (tall * 0.012 + 0.0035)[:, None]
    h = tall[:, None]
    up = np.array([0, 0, 1.0])
    verts = np.stack([
        at - side * w, at + side * w,
        at - side * w * 0.8 + lean * h * 0.3 + up * h * 0.55, at + side * w * 0.8 + lean * h * 0.3 + up * h * 0.55,
        at + lean * h + up * h * 0.95], 1).reshape(-1, 3)
    i = np.arange(n)[:, None] * 5
    faces = np.concatenate([i + [0, 1, 3], i + [0, 3, 2], i + [2, 3, 4]])
    tone = np.repeat(tones, per, 0) * rng.uniform(0.82, 1.18, n)[:, None]
    colors = np.stack([tone * 0.62, tone * 0.62, tone, tone, tone * 1.35], 1).reshape(-1, 3)
    bend = np.stack([0 * tall, 0 * tall, tall * 0.35, tall * 0.35, tall], 1).reshape(-1)
    return verts, faces, colors, bend
