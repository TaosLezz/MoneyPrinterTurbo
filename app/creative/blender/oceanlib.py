"""Underwater look shared by the sea kits: water colour, fog, light, particles, sea floor.

One node group, ``Water``, holds everything that depends on depth. Every material
and the world read it, so a frame changes the whole look by setting a few values.
One Blender unit is one metre.
"""

import math

import numpy as np

try:
    import bpy
except ModuleNotFoundError:  # the app and its tests use the numbers only
    bpy = None

TAU = 2 * math.pi
SUN = np.array([0.22, 0.42, 0.88])
SUN = SUN / np.linalg.norm(SUN)

GLOWS = [np.array(c) for c in ((0.02, 0.75, 1.0), (0.04, 1.0, 0.52), (1.0, 0.10, 0.55), (0.42, 0.16, 1.0))]

# Depth in metres, then linear RGB looking up, level and down.
WATER = np.array(
    [
        [0, 0.14, 0.55, 0.68, 0.020, 0.29, 0.44, 0.002, 0.085, 0.19],
        [20, 0.05, 0.38, 0.55, 0.010, 0.21, 0.37, 0.001, 0.055, 0.14],
        [80, 0.016, 0.24, 0.44, 0.004, 0.115, 0.25, 0.0008, 0.030, 0.092],
        [200, 0.008, 0.125, 0.31, 0.0015, 0.043, 0.13, 0.0004, 0.011, 0.044],
        [600, 0.002, 0.026, 0.092, 0.0008, 0.0105, 0.041, 0.0003, 0.003, 0.0135],
        [1000, 0.0010, 0.0085, 0.031, 0.0006, 0.0045, 0.0170, 0.0002, 0.0014, 0.0060],
        [4000, 0.0007, 0.0045, 0.0165, 0.0005, 0.0028, 0.0105, 0.0002, 0.0010, 0.0042],
        [11000, 0.0006, 0.0034, 0.0125, 0.0004, 0.0022, 0.0080, 0.0002, 0.0008, 0.0032],
    ]
)
# Water above, ahead and below when the sun is low.
DUSK = np.array([[0.95, 0.30, 0.045], [0.33, 0.052, 0.085], [0.035, 0.012, 0.055]])
DAWN = np.array([[0.95, 0.40, 0.30], [0.30, 0.10, 0.20], [0.025, 0.022, 0.075]])


# ---------------------------------------------------------------- numbers


def pchip(x, y, q):
    """Monotone cubic interpolation, so profiles never overshoot their knots."""
    x, y, q = (np.asarray(a, float) for a in (x, y, q))
    h, d = np.diff(x), np.diff(y) / np.diff(x)
    m = np.empty_like(y)
    if len(x) == 2:
        m[:] = d[0]
    else:
        w1, w2 = 2 * h[1:] + h[:-1], h[1:] + 2 * h[:-1]
        same = d[:-1] * d[1:] > 0
        with np.errstate(divide="ignore", invalid="ignore"):
            m[1:-1] = np.where(same, (w1 + w2) / (w1 / d[:-1] + w2 / d[1:]), 0)
        m[0], m[-1] = d[0], d[-1]
    q = np.clip(q, x[0], x[-1])
    i = np.clip(np.searchsorted(x, q, "right") - 1, 0, len(h) - 1)
    u = (q - x[i]) / h[i]
    a, b = y[i], y[i + 1]
    return (
        a * (1 + 2 * u) * (1 - u) ** 2 + m[i] * h[i] * u * (1 - u) ** 2
        + b * u * u * (3 - 2 * u) - m[i + 1] * h[i] * u * u * (1 - u)
    )


def smooth(a, b, x):
    u = np.clip((np.asarray(x, float) - a) / (b - a), 0, 1)
    return u * u * (3 - 2 * u)


_LATTICE = np.random.default_rng(90210).random((64, 64, 64)).astype(np.float32)


def fbm(p, scale=1.0, octaves=4, seed=0):
    """Fractal value noise in about 0-1 at an array of points."""
    p = np.asarray(p, np.float32) * scale + np.float32(seed * 7.13)
    total, gain, norm = 0.0, 1.0, 0.0
    for _ in range(octaves):
        cell = np.floor(p)
        f = p - cell
        f = f * f * (3 - 2 * f)
        i = cell.astype(np.int32) & 63
        j = (i + 1) & 63
        x0, y0, z0 = i[..., 0], i[..., 1], i[..., 2]
        x1, y1, z1 = j[..., 0], j[..., 1], j[..., 2]
        fx, fy, fz = f[..., 0], f[..., 1], f[..., 2]
        near = (_LATTICE[x0, y0, z0] * (1 - fx) + _LATTICE[x1, y0, z0] * fx) * (1 - fy) + (
            _LATTICE[x0, y1, z0] * (1 - fx) + _LATTICE[x1, y1, z0] * fx
        ) * fy
        far = (_LATTICE[x0, y0, z1] * (1 - fx) + _LATTICE[x1, y0, z1] * fx) * (1 - fy) + (
            _LATTICE[x0, y1, z1] * (1 - fx) + _LATTICE[x1, y1, z1] * fx
        ) * fy
        total = total + gain * (near * (1 - fz) + far * fz)
        norm += gain
        gain *= 0.5
        p = p * 2.03 + 11.7
    return total / norm


class Clock:
    """Oscillations that close exactly when the shot has to loop."""

    def __init__(self, duration, loop=False):
        self.duration, self.loop = float(duration), bool(loop)

    def freq(self, hz):
        if not self.loop:
            return hz
        return max(1, round(hz * self.duration)) / self.duration

    def phase(self, t, hz, offset=0.0):
        return TAU * (self.freq(hz) * t + offset)

    def wander(self, t, seed, hz=0.2):
        """Smooth, non-repeating looking value in about -1..1 per seed."""
        seed = np.asarray(seed, float)
        a, b, c = (np.modf(np.sin(seed * k + 1.7) * 4375.5)[0] for k in (12.99, 78.23, 37.72))
        return (
            np.sin(self.phase(t, hz, a)) * 0.55
            + np.sin(self.phase(t, hz * 1.83, b)) * 0.3
            + np.sin(self.phase(t, hz * 3.1, c)) * 0.15
        )


# ---------------------------------------------------------------- nodes


class Nodes:
    """Terse node building: every method returns an output socket."""

    def __init__(self, tree):
        self.tree = tree

    def add(self, kind, inputs=(), out=0, **attrs):
        node = self.tree.nodes.new(kind)
        for key, value in attrs.items():
            setattr(node, key, value)
        for key, value in dict(inputs).items():
            self.put(node.inputs[key], value)
        return node.outputs[out]

    def put(self, socket, value):
        if isinstance(value, bpy.types.NodeSocket):
            self.tree.links.new(value, socket)
        elif value is not None:
            socket.default_value = value

    def math(self, op, a, b=None, c=None, clamp=False):
        return self.add(
            "ShaderNodeMath", {0: a, 1: b, 2: c}, operation=op, use_clamp=clamp
        )

    def vec(self, op, a, b=None, scale=None):
        node = self.tree.nodes.new("ShaderNodeVectorMath")
        node.operation = op
        self.put(node.inputs[0], a)
        self.put(node.inputs[1], b)
        if scale is not None:
            self.put(node.inputs["Scale"], scale)
        return node.outputs["Value" if op in ("DOT_PRODUCT", "LENGTH") else "Vector"]

    def mix(self, fac, a, b, blend="MIX"):
        node = self.tree.nodes.new("ShaderNodeMix")
        node.data_type, node.blend_type = "RGBA", blend
        self.put(node.inputs[0], fac)
        self.put(node.inputs[6], a)
        self.put(node.inputs[7], b)
        return node.outputs[2]

    def range(self, x, a, b, c=0.0, d=1.0):
        node = self.tree.nodes.new("ShaderNodeMapRange")
        node.interpolation_type = "SMOOTHSTEP"
        for i, v in enumerate((x, a, b, c, d)):
            self.put(node.inputs[i], v)
        return node.outputs[0]

    def noise(self, vector, scale, detail=2.0, rough=0.5):
        return self.add(
            "ShaderNodeTexNoise",
            {"Vector": vector, "Scale": scale, "Detail": detail, "Roughness": rough},
        )

    def attr(self, name, out="Color", kind="GEOMETRY"):
        node = self.tree.nodes.new("ShaderNodeAttribute")
        node.attribute_name, node.attribute_type = name, kind
        return node.outputs[out]

    def value(self, name, v=0.0):
        socket = self.add("ShaderNodeValue")
        socket.node.name = name
        socket.default_value = v
        return socket

    def rgb(self, name):
        socket = self.add("ShaderNodeRGB")
        socket.node.name = name
        return socket


def rgba(color):
    return (*[float(c) for c in color][:3], 1.0)


def linear(hexa):
    """Linear RGB of an sRGB hex colour."""
    c = np.array([int(hexa[i : i + 2], 16) / 255 for i in (1, 3, 5)])
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def _water_group():
    """Dir, Position, Normal, Distance -> Color, Fog, Caustic. Made once per file."""
    if tree := bpy.data.node_groups.get("Water"):
        return tree
    tree = bpy.data.node_groups.new("Water", "ShaderNodeTree")
    for name, kind in (("Dir", "Vector"), ("Position", "Vector"), ("Normal", "Vector"),
                       ("Distance", "Float")):
        tree.interface.new_socket(name, in_out="INPUT", socket_type=f"NodeSocket{kind}")
    for name, kind in (("Color", "Color"), ("Fog", "Float"), ("Caustic", "Float")):
        tree.interface.new_socket(name, in_out="OUTPUT", socket_type=f"NodeSocket{kind}")
    n = Nodes(tree)
    inp = tree.nodes.new("NodeGroupInput")
    out = tree.nodes.new("NodeGroupOutput")
    direction = n.vec("NORMALIZE", inp.outputs["Dir"])
    z = n.add("ShaderNodeSeparateXYZ", {0: direction}, 2)
    color = n.mix(n.range(z, -0.75, 0.08), n.rgb("down"), n.rgb("level"))
    color = n.mix(n.range(z, 0.0, 1.0), color, n.rgb("up"))
    # Glow around the sun and shafts converging on it, as real shafts do in perspective.
    u = np.cross(SUN, [0, 1, 0])
    u /= np.linalg.norm(u)
    v = np.cross(SUN, u)
    toward = n.vec("DOT_PRODUCT", direction, tuple(SUN))
    a = n.vec("DOT_PRODUCT", direction, tuple(u))
    b = n.vec("DOT_PRODUCT", direction, tuple(v))
    ring = n.vec("NORMALIZE", n.add("ShaderNodeCombineXYZ", {0: a, 1: b}))
    drift = n.add(
        "ShaderNodeCombineXYZ", {0: n.value("ray_x"), 1: n.value("ray_y"), 2: n.value("ray_z")}
    )
    fine = n.noise(n.vec("ADD", ring, drift), 9.0, 2.0, 0.55)
    broad = n.noise(n.vec("SUBTRACT", ring, drift), 3.1, 1.0)
    shafts = n.math("MULTIPLY", n.range(fine, 0.46, 0.74), n.range(broad, 0.36, 0.66))
    reach = n.math("MULTIPLY", n.range(toward, -0.25, 0.95), n.range(toward, 1.0, 0.985))
    shafts = n.math("MULTIPLY", n.math("MULTIPLY", shafts, reach), n.value("rays"))
    halo = n.math("POWER", n.range(toward, 0.2, 1.0), 5.0)
    halo = n.math("MULTIPLY", halo, n.value("halo"))
    lit = n.math("ADD", shafts, halo)
    color = n.vec("ADD", color, n.vec("SCALE", n.rgb("ray_color"), scale=lit))
    n.put(out.inputs["Color"], color)
    dist = n.math("DIVIDE", inp.outputs["Distance"], n.value("visibility", 20.0))
    clear = n.math("EXPONENT", n.math("MULTIPLY", n.math("POWER", dist, 1.7), -2.6))
    n.put(out.inputs["Fog"], n.math("SUBTRACT", 1.0, clear))
    # Two drifting nets of cell edges, brightest where they cross.
    nets = []
    for sign, scale in ((1, 1.0), (-1, 1.27)):
        p = n.vec("ADD", n.vec("SCALE", inp.outputs["Position"], scale=n.value(f"net{sign}", 1.0)),
                  n.vec("SCALE", drift, scale=1.6 * sign))
        warp = n.add("ShaderNodeTexNoise", {"Vector": p, "Scale": 1.1, "Detail": 1.0}, 1)
        p = n.vec("ADD", p, n.vec("SCALE", warp, scale=0.7))
        edge = n.add("ShaderNodeTexVoronoi", {"Vector": p, "Scale": scale}, "Distance",
                     feature="DISTANCE_TO_EDGE", voronoi_dimensions="2D")
        nets.append(n.math("POWER", n.range(edge, 0.30, 0.0), 2.2))
    net = n.math("ADD", n.math("MULTIPLY", nets[0], nets[1]), n.math(
        "MULTIPLY", n.math("ADD", nets[0], nets[1]), 0.28))
    up = n.range(n.add("ShaderNodeSeparateXYZ", {0: inp.outputs["Normal"]}, 2), -0.1, 0.8)
    net = n.math("MULTIPLY", n.math("MULTIPLY", net, up), n.value("caustics"))
    n.put(out.inputs["Caustic"], net)
    return tree


class Surface:
    """Start a material; ``finish`` adds caustics, water between and visibility."""

    def __init__(self, name):
        self.mat = bpy.data.materials.new(name)
        self.mat.use_nodes = True
        self.mat.node_tree.nodes.clear()
        self.n = Nodes(self.mat.node_tree)
        info = self.mat.node_tree.nodes.new("ShaderNodeObjectInfo")
        self.glow = self.n.add("ShaderNodeSeparateColor", {0: info.outputs["Color"]}, 0)
        self.present = self.glow.node.outputs[1]  # like shown, but also while the body hides
        self.shown = info.outputs["Alpha"]
        self.random = info.outputs["Random"]
        self.geo = self.mat.node_tree.nodes.new("ShaderNodeNewGeometry")

    def water(self):
        n = self.n
        node = self.mat.node_tree.nodes.new("ShaderNodeGroup")
        node.node_tree = _water_group()
        n.put(node.inputs["Dir"], n.vec("SCALE", self.geo.outputs["Incoming"], scale=-1.0))
        n.put(node.inputs["Position"], self.geo.outputs["Position"])
        n.put(node.inputs["Normal"], self.geo.outputs["Normal"])
        n.put(node.inputs["Distance"], n.add("ShaderNodeCameraData", out="View Distance"))
        return node

    def finish(self, shader, albedo=None, alpha=None, additive=False):
        n = self.n
        water = self.water()
        out = self.mat.node_tree.nodes.new("ShaderNodeOutputMaterial")
        fog = n.math("SUBTRACT", 1.0, n.math(
            "MULTIPLY", n.math("SUBTRACT", 1.0, water.outputs["Fog"]), self.shown))
        if albedo is not None:
            net = n.add("ShaderNodeEmission", {0: albedo, 1: water.outputs["Caustic"]})
            shader = n.add("ShaderNodeAddShader", {0: shader, 1: net})
        clear = n.add("ShaderNodeBsdfTransparent")
        if additive:  # fades to nothing instead of to the water colour
            faded = n.add("ShaderNodeMixShader", {0: fog, 1: shader, 2: self.black()})
            n.put(out.inputs[0], n.add("ShaderNodeAddShader", {0: faded, 1: clear}))
            self.mat.surface_render_method = "BLENDED"
            return self.mat
        haze = n.add("ShaderNodeEmission", {0: water.outputs["Color"], 1: 1.0})
        shader = n.add("ShaderNodeMixShader", {0: fog, 1: shader, 2: haze})
        if alpha is not None:
            shader = n.add("ShaderNodeMixShader", {0: alpha, 1: clear, 2: shader})
            self.mat.surface_render_method = "BLENDED"
        n.put(out.inputs[0], shader)
        return self.mat

    def black(self):
        return self.n.add("ShaderNodeEmission", {0: (0, 0, 0, 1), 1: 0.0})


def make_mesh(name, verts, faces, mats=(), mat_index=None, uv=None, colors=None, smooth=True):
    """Mesh object from arrays. ``faces`` is a list of (k, 3) or (k, 4) index arrays."""
    faces = [np.asarray(f, np.int32) for f in faces if len(f)]
    loops = np.concatenate([f.ravel() for f in faces])
    sizes = np.concatenate([np.full(len(f), f.shape[1], np.int32) for f in faces])
    mesh = bpy.data.meshes.new(name)
    mesh.vertices.add(len(verts))
    mesh.vertices.foreach_set("co", np.asarray(verts, np.float32).ravel())
    mesh.loops.add(len(loops))
    mesh.loops.foreach_set("vertex_index", loops)
    mesh.polygons.add(len(sizes))
    mesh.polygons.foreach_set("loop_start", np.concatenate([[0], np.cumsum(sizes)[:-1]]).astype(np.int32))
    mesh.polygons.foreach_set("use_smooth", np.full(len(sizes), smooth))
    if mat_index is not None:
        mesh.polygons.foreach_set("material_index", np.asarray(mat_index, np.int32))
    mesh.update(calc_edges=True)
    if uv is not None:  # one pair per vertex
        layer = mesh.uv_layers.new(name="uv")
        layer.data.foreach_set("uv", np.asarray(uv, np.float32)[loops].ravel())
    for key, data in (colors or {}).items():
        data = np.asarray(data, np.float32)
        layer = mesh.attributes.new(key, "FLOAT_COLOR", "POINT")
        full = np.ones((len(verts), 4), np.float32)
        full[:, : data.shape[1]] = data
        layer.data.foreach_set("color", full.ravel())
    for mat in mats:
        mesh.materials.append(mat)
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def move_mesh(obj, verts):
    obj.data.vertices.foreach_set("co", np.asarray(verts, np.float32).ravel())
    obj.data.update()


def grid_faces(rows, cols, start=0, wrap=False, flip=False):
    i, j = np.meshgrid(np.arange(rows - 1), np.arange(cols if wrap else cols - 1), indexing="ij")
    k = (j + 1) % cols
    q = np.stack([i * cols + j, i * cols + k, (i + 1) * cols + k, (i + 1) * cols + j], -1)
    q = q.reshape(-1, 4) + start
    return q[:, ::-1] if flip else q


# ---------------------------------------------------------------- the water


class Ocean:
    """World, light, compositor and everything that drifts with the water."""

    def __init__(self, ctx, clock, *, visibility=25.0, scale=1.0, rays=1.0, snow=1.0, sparks=0.0,
                 fill=1.0, key=1.0, headlight=0.0, caustics=1.0, bloom=0.6, surface=True):
        self.scene, self.clock = bpy.context.scene, clock
        self.visibility, self.scale = visibility, scale
        self.gain = {"rays": rays, "fill": fill, "key": key, "headlight": headlight, "caustics": caustics}
        self.rng = np.random.default_rng(ctx["seed"])
        self.group = _water_group()
        nodes = self.group.nodes
        nodes["visibility"].outputs[0].default_value = visibility
        for key in ("net1", "net-1"):
            nodes[key].outputs[0].default_value = 1.9 / scale
        n = Nodes(self.scene.world.node_tree)
        n.tree.nodes.clear()
        water = n.tree.nodes.new("ShaderNodeGroup")
        water.node_tree = self.group
        n.put(water.inputs["Dir"], n.add("ShaderNodeTexCoord", out="Generated"))
        back = n.add("ShaderNodeBackground", {0: water.outputs["Color"], 1: 1.0})
        n.put(n.tree.nodes.new("ShaderNodeOutputWorld").inputs[0], back)
        self.sun = self._light("sun", "SUN", angle=0.05)
        self.sun.rotation_euler = _aim(-SUN)
        self.fill = self._light("fill", "SUN", angle=0.8)
        self.fill.data.use_shadow = False
        # Neutral light on the subject: without it every warm colour turns to mud.
        self.key = self._light("key", "SUN", angle=0.6)
        self.key.data.use_shadow = False
        self.rim = self._light("rim", "SUN", angle=0.4)
        self.lamp = self._light("lamp", "SPOT", spot_size=1.75, spot_blend=1.0)
        self.lamp.data.shadow_soft_size = 0.02 * scale
        self.box = min(visibility * 0.6, 15 * scale)
        self.snow = self._snow(int(2600 * snow)) if snow else None
        self.sparks = self._sparks(int(420 * sparks)) if sparks else None
        self.surface = self._surface() if surface else None
        self._compositor(bloom, ctx)

    def _light(self, name, kind, **attrs):
        data = bpy.data.lights.new(name, kind)
        for key, value in attrs.items():
            setattr(data, key, value)
        obj = bpy.data.objects.new(name, data)
        self.scene.collection.objects.link(obj)
        return obj

    def _specks(self, name, count, size, build):
        """Particles in a box that travels with the camera, so parallax is free."""
        rng = self.rng
        t = (1 + 5**0.5) / 2
        shape = np.array([[-1, t, 0], [1, t, 0], [-1, -t, 0], [1, -t, 0], [0, -1, t], [0, 1, t],
                          [0, -1, -t], [0, 1, -t], [t, 0, -1], [t, 0, 1], [-t, 0, -1], [-t, 0, 1]])
        tri = np.array([[0, 11, 5], [0, 5, 1], [0, 1, 7], [0, 7, 10], [0, 10, 11], [1, 5, 9],
                        [5, 11, 4], [11, 10, 2], [10, 7, 6], [7, 1, 8], [3, 9, 4], [3, 4, 2],
                        [3, 2, 6], [3, 6, 8], [3, 8, 9], [4, 9, 5], [2, 4, 11], [6, 2, 10],
                        [8, 6, 7], [9, 8, 1]])
        base = rng.random((count, 3))
        flake = shape[None] * np.asarray(size)[:, None, None] * rng.uniform(0.75, 1.2, (count, 12, 1))
        faces = (tri[None] + np.arange(count)[:, None, None] * 12).reshape(-1, 3)
        tint = np.repeat(rng.random((count, 3)), 12, 0)
        obj = make_mesh(name, flake.reshape(-1, 3), [faces], [build()], colors={"tint": tint})
        obj.visible_shadow = False
        return obj, base, flake

    @staticmethod
    def _soft(s, box):
        """Dense in the middle, clear at the rim and close to the lens."""
        n = s.n
        near = n.range(n.add("ShaderNodeCameraData", out="View Distance"), box * 0.08, box * 0.26)
        facing = n.vec("DOT_PRODUCT", s.geo.outputs["Incoming"], s.geo.outputs["Normal"])
        return n.math("MULTIPLY", near, n.range(facing, 0.42, 1.0))

    def _snow(self, count):
        def build():
            s = Surface("snow")
            n = s.n
            color = n.vec("ADD", n.vec("SCALE", s.water().outputs["Color"], scale=2.2), n.rgb("light"))
            shader = n.add("ShaderNodeAddShader", {
                0: n.add("ShaderNodeEmission", {0: color, 1: 0.5}),
                1: n.add("ShaderNodeBsdfDiffuse", {0: (0.10, 0.12, 0.13, 1)})})
            return s.finish(shader, alpha=n.math("MULTIPLY", self._soft(s, self.box), 0.75))

        size = self.box * 0.00036 * (0.5 + self.rng.pareto(3.2, count).clip(0, 2.5))
        snow = self._specks("snow", count, size, build)
        self.snow_light = snow[0].data.materials[0].node_tree.nodes["light"].outputs[0]
        return snow

    def _sparks(self, count):
        """Floating bioluminescent specks in the palette of the glowing plants."""
        def build():
            s = Surface("sparks")
            n = s.n
            split = n.add("ShaderNodeSeparateColor", {0: n.attr("tint")}).node.outputs
            color = n.mix(split[0], rgba(GLOWS[0]), rgba(GLOWS[1]))
            color = n.mix(n.range(split[1], 0.6, 0.7), color, rgba(GLOWS[2]))
            bright = n.math("MULTIPLY", n.value("bright", 1.0), 5.0)
            return s.finish(n.add("ShaderNodeEmission", {0: color, 1: bright}), alpha=n.math("POWER", self._soft(s, self.box), 2.4))

        size = self.box * 0.0007 * (0.5 + self.rng.pareto(3.0, count).clip(0, 2.0))
        sparks = self._specks("sparks", count, size, build)
        self.sparks_light = sparks[0].data.materials[0].node_tree.nodes["bright"].outputs[0]
        return sparks

    def _surface(self):
        """The underside of the sea surface with a rippling Snell window."""
        s = Surface("sea_surface")
        n = s.n
        drift = n.add("ShaderNodeCombineXYZ", {0: n.value("wave_x"), 1: n.value("wave_y"),
                                               2: n.value("wave_z")})
        pos = n.vec("SCALE", s.geo.outputs["Position"], scale=1 / min(self.scale, 1.6))
        slope = None
        for freq, amount, sign in ((0.22, 1.3, 1), (0.8, 0.75, -1), (2.7, 0.34, 1)):
            p = n.vec("ADD", pos, n.vec("SCALE", drift, scale=sign * 0.8 / freq**0.5))
            c = n.add("ShaderNodeTexNoise", {"Vector": p, "Scale": freq, "Detail": 2.0}, 1)
            c = n.vec("SCALE", n.vec("SUBTRACT", c, (0.5, 0.5, 0.5)), scale=amount)
            slope = c if slope is None else n.vec("ADD", slope, c)
        flat = n.vec("MULTIPLY", slope, (1, 1, 0))
        normal = n.vec("NORMALIZE", n.vec("ADD", flat, (0, 0, 1)))
        look = n.vec("SCALE", s.geo.outputs["Incoming"], scale=-1.0)
        cos = n.vec("DOT_PRODUCT", look, normal)
        window = n.range(cos, 0.60, 0.74)
        water = s.water()
        sky = n.mix(n.range(cos, 0.66, 1.0), n.rgb("sky_low"), n.rgb("sky_high"))
        sparkle = n.math("POWER", n.range(n.vec("DOT_PRODUCT", n.vec(
            "ADD", look, n.vec("SCALE", flat, scale=0.55)), tuple(SUN)), 0.80, 1.05), 7.0)
        sky = n.vec("ADD", sky, n.vec("SCALE", n.rgb("sky_sun"), scale=sparkle))
        under = n.vec("SCALE", water.outputs["Color"], scale=n.range(cos, 0.1, 0.6, 0.75, 1.25))
        mat = s.finish(n.add("ShaderNodeEmission", {0: n.mix(window, under, sky), 1: 1.0}))
        r = self.visibility * 6
        obj = make_mesh("sea_surface", [(-r, -r, 0), (-r, r, 0), (r, r, 0), (r, -r, 0)],
                        [np.array([[0, 1, 2, 3]])], [mat])
        obj.visible_shadow = False
        return obj

    def _compositor(self, bloom, ctx):
        scene = self.scene
        scene.view_settings.look = "AgX - Medium High Contrast"
        scene.use_nodes = True
        tree = scene.node_tree
        tree.nodes.clear()
        layers = tree.nodes.new("CompositorNodeRLayers")
        glare = tree.nodes.new("CompositorNodeGlare")
        glare.glare_type, glare.quality = "BLOOM", "HIGH"
        for key, value in (("Threshold", 0.55), ("Strength", bloom), ("Size", 0.62),
                           ("Smoothness", 0.5)):
            if key in glare.inputs:
                glare.inputs[key].default_value = value
        out = tree.nodes.new("CompositorNodeComposite")
        tree.links.new(layers.outputs[0], glare.inputs[0])
        tree.links.new(glare.outputs[0], out.inputs[0])

    def update(self, t, depth, camera, scroll=0.0, surface_z=None, target=None, daylight=1.0,
               speed=0.0, dawn=False, shade=0.0):
        """``camera`` and ``target`` are points; ``scroll`` is metres descended;
        ``daylight`` runs from 0 (night) to 1 (noon); ``speed`` is the rate of descent.
        A half-set sun colours shallow water orange, or pink at ``dawn``. ``shade`` is the
        share of the light that something overhead takes away, which keeps the colour."""
        nodes, clock = self.group.nodes, self.clock
        row = [np.interp(math.log1p(max(depth, 0)), np.log1p(WATER[:, 0]), WATER[:, i])
               for i in range(1, 10)]
        # Night keeps a trace of blue so silhouettes still separate from the water.
        sunlit, daylight = daylight, daylight * (1 - shade)
        dim = daylight**1.4 * np.ones(3) + (1 - daylight) * np.array([0.02, 0.035, 0.065]) * math.exp(-depth / 330)
        dim = np.ones(3) if daylight >= 1 else dim
        # A low sun replaces the blue: glowing above, violet ahead, indigo below.
        low = float(smooth(0.04, 0.40, sunlit) * smooth(1.0, 0.62, sunlit)) * math.exp(-depth / 90)
        sky = DAWN if dawn else DUSK
        for (key, k), tint in zip((("up", 0), ("level", 3), ("down", 6)), sky):
            blue = np.array(row[k : k + 3]) * dim
            nodes[key].outputs[0].default_value = rgba(blue * (1 - 0.9 * low) + tint * low)
        day = math.exp(-depth / 75)
        dusk = math.exp(-depth / 330)
        ray = np.array([0.55, 1.0, 1.0]) * day + np.array([0.05, 0.42, 1.0]) * (1 - day)
        ray = ray * (1 - 0.9 * low) + 1.6 * sky[0] * low
        day, dusk = day * daylight, dusk * daylight
        nodes["ray_color"].outputs[0].default_value = rgba(ray)
        nodes["rays"].outputs[0].default_value = self.gain["rays"] * (0.42 * day + 0.10 * dusk)
        nodes["halo"].outputs[0].default_value = self.gain["rays"] * (0.75 * day + 0.16 * dusk)
        nodes["caustics"].outputs[0].default_value = self.gain["caustics"] * 1.5 * daylight * math.exp(-depth / 28)
        for i, key in enumerate(("ray_x", "ray_y", "ray_z")):
            nodes[key].outputs[0].default_value = float(0.32 * clock.wander(t, 3 + i, 0.09))
        self.sun.data.energy = 4.2 * day + 1.1 * dusk
        self.sun.data.color = rgba(ray)[:3]
        fill = self.gain["fill"]
        self.fill.data.energy = fill * (0.75 * dusk + 0.10)
        self.fill.data.color = (0.12, 0.5, 0.9)
        self.rim.data.energy = fill * (0.5 * dusk + 0.42)
        self.rim.data.color = (0.10, 0.45, 1.0)
        camera = np.asarray(camera, float)
        look = np.asarray(target if target is not None else camera + [0, 1, 0], float) - camera
        reach = min(max(np.linalg.norm(look), 1e-3), self.visibility * 0.5)
        look /= np.linalg.norm(look) + 1e-9
        side = np.cross(look, [0, 0, 1])
        # The fill comes from beside the camera, the rim from behind the subject.
        self.fill.rotation_euler = _aim(look + side * 0.5 + [0, 0, -0.15])
        self.key.rotation_euler = _aim(look - side * 0.45 + [0, 0, -0.55])
        self.key.data.energy = self.gain["key"] * (1.5 * dusk + 0.25)
        self.key.data.color = (1.0, 0.86, 0.74)
        self.rim.rotation_euler = _aim(-look * 0.75 - side * 0.35 + [0, 0, -0.9])
        self.lamp.location = camera + (side * 0.10 + [0, 0, 0.14]) * reach
        self.lamp.rotation_euler = _aim(look + [0, 0, 0.10])
        # Exposed for the subject: a close animal gets the same light as a far cliff.
        self.lamp.data.energy = self.gain["headlight"] * 75 * reach**2
        self.lamp.data.color = (0.86, 0.96, 1.0)
        if self.snow:
            self.snow_light.default_value = rgba(np.array([0.05, 0.12, 0.17]) * (0.25 + dusk))
            self._drift(self.snow, t, camera, scroll, speed=speed)
        if self.sparks:
            self._drift(self.sparks, t, camera, scroll, 0.6, speed)
        if self.surface:
            seen = surface_z is not None and surface_z - camera[2] < self.visibility * 4
            self.surface.hide_render = not seen
            if seen:
                self.surface.location = (camera[0], camera[1], surface_z)
                wave = self.surface.data.materials[0].node_tree.nodes
                for i, key in enumerate(("wave_x", "wave_y", "wave_z")):
                    wave[key].outputs[0].default_value = float(1.1 * clock.wander(t, 21 + i, 0.16))
                wave["sky_low"].outputs[0].default_value = rgba(np.array([0.10, 0.62, 0.80]) * dim)
                wave["sky_high"].outputs[0].default_value = rgba(np.array([0.55, 1.05, 1.15]) * dim)
                wave["sky_sun"].outputs[0].default_value = rgba(np.array([5.0, 5.2, 4.6]) * daylight**2)

    def _drift(self, specks, t, camera, scroll, twinkle=0.0, speed=0.0):
        clock, box = self.clock, self.box
        obj, base, flake = specks
        seeds = np.arange(len(base)) + 0.37
        sway = np.stack([clock.wander(t, seeds + k * 0.31, 0.12) for k in range(3)], 1)
        fall, grow = -0.012 * box * t, 1.0
        if clock.loop:
            # Each speck falls a short way and is hidden while it returns.
            life = (clock.freq(0.12) * t + base[:, 0] * 7.7) % 1
            fall, grow = -0.10 * box * (life - 0.5), np.sin(np.pi * life) ** 0.5
        if twinkle:
            grow = grow * (1 + twinkle * clock.wander(t, seeds + 9, 0.5))
        pos = base * box + sway * box * 0.012
        pos[:, 2] += fall + scroll
        pos = (pos - camera + box / 2) % box - box / 2
        grow = grow * smooth(1.0, 0.8, np.abs(pos / box).max(1) * 2)
        flake = flake * np.reshape(grow, (-1, 1, 1))
        # What a shutter open for 1/50 s would see: specks drawn out along the fall.
        flake[..., 2] += np.sign(flake[..., 2]) * abs(speed) / 100 * np.reshape(grow, (-1, 1))
        verts = pos[:, None] + camera + flake
        move_mesh(obj, verts.reshape(-1, 3))


def _aim(direction):
    from mathutils import Vector

    return Vector([float(c) for c in direction]).to_track_quat("-Z", "Y").to_euler()


# ---------------------------------------------------------------- the sea floor


class Growth:
    """Collects many props into one mesh with colour, glow and sway per vertex."""

    def __init__(self):
        self.verts, self.quads, self.col, self.lum, self.soft, self.seed = [], [], [], [], [], []
        self.count = 0

    def add(self, verts, quads, col, lum=0.0, soft=0.0, seed=0.0):
        verts = np.asarray(verts, float).reshape(-1, 3)
        n = len(verts)
        self.verts.append(verts)
        self.quads.append(np.asarray(quads) + self.count)
        self.col.append(np.broadcast_to(np.asarray(col, float), (n, 3)))
        lum = np.asarray(lum, float)
        self.lum.append(np.broadcast_to(lum if lum.ndim else lum[None], (n, 3)))
        self.soft.append(np.broadcast_to(np.asarray(soft, float), (n,)))
        self.seed.append(np.full(n, float(seed)))
        self.count += n

    def tubes(self, lines, radius, col, lum=0.0, soft=0.0, sides=7, seed=0.0):
        """``lines`` (k, n, 3); colours may vary along n, given as (n, 3)."""
        from creatures import tube

        lines = np.asarray(lines, float)
        k, n = lines.shape[:2]
        ring = tube(lines, radius, sides)
        quads = np.concatenate([grid_faces(n, sides, i * n * sides, wrap=True) for i in range(k)])

        def spread(value, width):
            value = np.asarray(value, float)
            if value.ndim == 0 or (value.ndim == 1 and width == 3 and value.shape == (3,)):
                return value
            return np.tile(np.repeat(value, sides, 0), (k, 1) if width == 3 else k)

        self.add(ring, quads, spread(col, 3), spread(lum, 3), spread(soft, 1), seed)


class Seabed:
    """Ground and what grows on it.

    ``clear`` lists (x, y, radius, highest z) where nothing may rise above that height,
    ``keep`` lists (x, y, radius) where nothing may grow at all.
    """

    # Height of a prop of size 1 at scale 1.
    TALL = {"rock": 0.7, "stag": 1.0, "brain": 0.6, "fan": 1.4, "sponge": 1.1, "grass": 0.9, "bulbs": 1.3,
            "fern": 1.5, "cap": 1.2, "anemone": 0.6, "chimney": 4.6, "worms": 1.3}

    # How many of each prop, rocks first: the rest gathers around them.
    KINDS = {
        "seabed": {"rock": 60, "fan": 5, "sponge": 6},
        "reef": {"rock": 60, "stag": 90, "brain": 60, "fan": 55, "sponge": 55, "anemone": 40, "grass": 60},
        "glow_garden": {"rock": 40, "fern": 70, "bulbs": 90, "cap": 60, "anemone": 80, "fan": 40},
        "vents": {"rock": 70, "chimney": 9, "worms": 30},
    }

    def __init__(self, kind, ctx, clock, *, scale=1.0, visibility=25.0, centre=(0, 0), clear=(),
                 keep=(), glow=1.0, density=1.0):
        self.kind, self.clock, self.scale, self.glow = kind, clock, scale, glow
        self.rng = np.random.default_rng(ctx["seed"] + 404)
        self.clear, self.keep, self.centre = list(clear), list(keep), np.asarray(centre, float)
        self.radius = min(visibility * 1.3, 17 * scale)
        self.extent = max(self.radius, visibility * 1.5)
        self.lamps, self.plumes, self.rocks = [], [], []
        self.root = bpy.data.objects.new("seabed", None)
        bpy.context.scene.collection.objects.link(self.root)
        self._ground()
        grown = Growth()
        for name, count in self.KINDS[kind].items():
            for x, y, size in self._places(int(count * density), name):
                getattr(self, f"_{name}")(grown, np.array([x, y, self.height(x, y)]), size * scale)
        self.props = self.smoke = None
        if not grown.count:  # density 0, or everything had to stay clear
            return
        self.verts = np.concatenate(grown.verts)
        self.soft, self.seed = np.concatenate(grown.soft), np.concatenate(grown.seed)
        self.props = make_mesh("growth", self.verts, [np.concatenate(grown.quads)], [self._skin()], colors={
            "col": np.concatenate(grown.col), "lum": np.concatenate(grown.lum),
            "rest": self.verts / scale})
        self.props.parent = self.root
        self.smoke = self._smoke() if self.plumes else None

    # -- ground

    def height(self, x, y):
        x, y = np.asarray(x, float), np.asarray(y, float)
        p = np.stack([x, y, 0 * x], -1) / self.scale
        rough = {"seabed": 0.7, "reef": 1.3, "glow_garden": 1.2, "vents": 1.5}[self.kind]
        h = (fbm(p, 0.13, 3, 3) - 0.45) * 2.4 * rough + (fbm(p, 0.7, 3, 4) - 0.5) * 0.35 * rough
        far = np.hypot(x - self.centre[0], y - self.centre[1]) / self.extent
        h = (h + 1.6 * rough * smooth(0.35, 1.0, far) * fbm(p, 0.09, 2, 5)) * self.scale
        for cx, cy, r, top in self.clear:
            near = smooth(2.2 * r, 0.6 * r, np.hypot(x - cx, y - cy))
            h = h * (1 - near) + np.minimum(h, top) * near
        return h

    def _ground(self):
        n = 260
        u = np.linspace(-1, 1, n)
        u = np.sign(u) * np.abs(u) ** 1.8 * self.extent
        x, y = np.meshgrid(u + self.centre[0], u + self.centre[1], indexing="ij")
        z = self.height(x, y)
        p = np.stack([x, y, z], -1).reshape(-1, 3)
        tone = fbm(p / self.scale, 0.8, 4, 8)[:, None]
        pale, dark = {
            "seabed": ("#b7a98a", "#7d7462"), "reef": ("#a3956f", "#56694f"),
            "glow_garden": ("#5a6688", "#28324e"), "vents": ("#4a423c", "#1f1b1a"),
        }[self.kind]
        col = linear(dark) + (linear(pale) - linear(dark)) * smooth(0.3, 0.7, tone)
        s = Surface("ground")
        n_ = s.n
        rest = n_.attr("rest", "Vector")
        grain = n_.noise(rest, 26.0, 5.0, 0.65)
        bent = n_.vec("ADD", rest, n_.vec("SCALE", n_.add(
            "ShaderNodeTexNoise", {"Vector": rest, "Scale": 0.7, "Detail": 2.0}, 1), scale=1.6))
        ripple = n_.add("ShaderNodeTexWave", {"Vector": bent, "Scale": 1.7, "Distortion": 1.5}, 1)
        height = n_.math("ADD", n_.math("MULTIPLY", grain, 0.5),
                         n_.math("MULTIPLY", ripple, 0.5 if self.kind in ("seabed", "reef") else 0.1))
        color = n_.mix(n_.range(grain, 0.3, 0.7, 0.35, 0.0), n_.attr("col"), (0.02, 0.025, 0.03, 1))
        film = n_.math("MULTIPLY", n_.range(n_.noise(rest, 1.3, 3.0), 0.50, 0.72), n_.range(grain, 0.45, 0.70))
        film = n_.math("MULTIPLY", film, 0.35 * self.glow if self.kind == "glow_garden" else 0.0)
        mat = s.finish(n_.add("ShaderNodeBsdfPrincipled", {
            "Emission Color": rgba(GLOWS[0] * 0.6 + GLOWS[3] * 0.4), "Emission Strength": film,
            "Base Color": color, "Roughness": 0.85,
            "Normal": n_.add("ShaderNodeBump", {"Strength": 0.8, "Distance": 0.05 * self.scale,
                                                "Height": height})}), color)
        self.ground = make_mesh("ground", p, [grid_faces(n, n, flip=True)], [mat],
                                colors={"col": col, "rest": p / self.scale})
        self.ground.parent = self.root

    def _places(self, count, name):
        """Spread-out spots, denser near the middle, never where the action is."""
        rng, found = self.rng, []
        bulk = {"chimney": 1.5, "rock": 0.9, "stag": 0.7, "fan": 0.7, "fern": 0.6}.get(name, 0.4)
        for _ in range(count * 8):
            if len(found) == count:
                break
            size, a = rng.uniform(0.55, 1.4), rng.uniform(0, TAU)
            room = bulk * size * self.scale
            if self.rocks and rng.random() < 0.72:
                x, y, rock = self.rocks[rng.integers(len(self.rocks))]
                # Grass roots in the sand beside a rock, everything else on it.
                r = ((1.3 if name == "grass" else 0.45) + 0.8 * rng.random()) * rock * self.scale
            else:
                (x, y), r = self.centre, self.radius * rng.random() ** 0.62
            x, y = x + r * math.cos(a), y + r * math.sin(a)
            if any(np.hypot(x - cx, y - cy) < cr + room for cx, cy, cr in self.keep):
                continue
            near = [top for cx, cy, cr, top in self.clear if np.hypot(x - cx, y - cy) < cr + room]
            if near:  # only small ones grow under a line of sight
                size = min(size, (min(near) - float(self.height(x, y))) / (self.TALL[name] * self.scale))
                if size < 0.3:
                    continue
            if any(np.hypot(x - fx, y - fy) < room * 0.8 for fx, fy, _ in found):
                continue
            found.append((x, y, size))
        if name == "rock":
            self.rocks = found
        return found

    def _skin(self):
        s = Surface("growth")
        n = s.n
        rest = n.attr("rest", "Vector")
        fine = n.noise(rest, 14.0, 5.0, 0.6)
        color = n.mix(0.55, n.attr("col"), n.mix(n.range(fine, 0.3, 0.7), (0.35, 0.35, 0.35, 1),
                                                 (1.3, 1.3, 1.3, 1)), "MULTIPLY")
        beat = n.math("SINE", n.math("ADD", n.value("pulse"), n.math(
            "MULTIPLY", n.noise(rest, 0.35, 1.0), 14.0)))
        strength = n.math("MULTIPLY", n.value("glow", 1.0), n.math(
            "ADD", 0.8, n.math("MULTIPLY", beat, 0.3)))
        return s.finish(n.add("ShaderNodeBsdfPrincipled", {
            "Base Color": color, "Roughness": 0.75, "Specular IOR Level": 0.25,
            "Emission Color": n.attr("lum"), "Emission Strength": strength,
            "Normal": n.add("ShaderNodeBump", {"Strength": 0.6, "Distance": 0.03 * self.scale,
                                               "Height": fine})}), color)

    # -- props. ``at`` is the root, ``k`` the size in metres.

    def _shine(self, at):
        """Fluorescent hue of a reef animal, from its place so the layout never changes."""
        return GLOWS[int(abs(at[0]) * 977 / self.scale) % 4] if self.glow and self.kind == "reef" else np.zeros(3)

    def _pick(self, *colors):
        return linear(colors[self.rng.integers(len(colors))])

    def _lamp(self, at, color, power, size):
        if not self.glow or len(self.lamps) >= 14 or np.hypot(*(at[:2] - self.centre)) > 0.6 * self.radius:
            return
        data = bpy.data.lights.new("growth_lamp", "POINT")
        data.color, data.shadow_soft_size, data.use_shadow = [float(c) for c in color], size, False
        obj = bpy.data.objects.new("growth_lamp", data)
        bpy.context.scene.collection.objects.link(obj)
        obj.parent, obj.location = self.root, [float(c) for c in at]
        self.lamps.append((obj, power))

    def _ball(self, rows=18, cols=26):
        a, b = np.meshgrid(np.linspace(0, math.pi, rows), np.linspace(0, TAU, cols, endpoint=False),
                           indexing="ij")
        p = np.stack([np.sin(a) * np.cos(b), np.sin(a) * np.sin(b), np.cos(a)], -1).reshape(-1, 3)
        return p, grid_faces(rows, cols, wrap=True)

    def _rock(self, g, at, k):
        p, f = self._ball(30, 42)
        p = p[:, [2, 0, 1]]
        seed = self.rng.uniform(0, 50)
        lump = fbm(p + seed, 1.1, 4, 1)
        facet = np.abs(fbm(p + seed, 2.3, 2, 2) - 0.5)
        p = p * (0.55 + 0.75 * lump - 0.5 * facet)[:, None]
        p *= self.rng.uniform([0.6, 0.6, 0.35], [1.3, 1.1, 0.95]) * k
        dark, light = {"glow_garden": ("#1b2136", "#3a4668"), "vents": ("#1c1817", "#5a4a3c")}.get(
            self.kind, ("#4d5148", "#8f9180"))
        tone = smooth(0.35, 0.65, fbm(p + seed, 2.0 / k, 4, 6))[:, None]
        self_col = linear(dark) + (linear(light) - linear(dark)) * tone
        if self.kind == "reef":
            crust = smooth(0.52, 0.62, fbm(p - seed, 1.6 / k, 3, 9))[:, None]
            self_col = self_col * (1 - crust) + self._pick("#a8527a", "#c07a4a", "#7a8f4a") * crust
        g.add(p + at - [0, 0, 0.12 * k], f, self_col)

    def _branches(self, at, k, depth, spread, flat, rise):
        """Forking branches as (lines, radii, height 0-1)."""
        rng, lines, radii, tone = self.rng, [], [], []
        x = np.linspace(0, 1, 6)[:, None]

        def grow(p, d, long, r, level):
            bow = rng.normal(0, 0.16, 3) * long
            end = p + d * long
            line = p + d * long * x + bow * np.sin(np.pi * x)
            last = level == depth
            lines.append(line)
            thin = r * (1 - 0.32 * x[:, 0])
            if last:
                thin = thin * np.sqrt(np.clip(1 - x[:, 0] ** 5, 0, 1))
            radii.append(thin)
            tone.append((level + x[:, 0]) / (depth + 1))
            if last:
                return
            for _ in range(2 + (rng.random() < 0.55)):
                turn = rng.normal(0, spread, 3)
                if flat is not None:
                    turn -= flat * (turn @ flat)
                nd = d + turn + [0, 0, rise]
                grow(end, nd / np.linalg.norm(nd), long * rng.uniform(0.62, 0.86), r * 0.70, level + 1)

        for _ in range(1 if flat is not None else 4):
            d = np.array([*rng.normal(0, 0.10 if flat is not None else 0.5, 2), 1.0])
            grow(at - [0, 0, 0.05 * k], d / np.linalg.norm(d), 0.30 * k, 0.050 * k, 0)
        return np.array(lines), np.array(radii), np.array(tone)

    def _stag(self, g, at, k):
        lines, radii, tone = self._branches(at, k, 3, 0.55, None, 0.25)
        base = self._pick("#d98a4a", "#c9577a", "#7b6bd0", "#d9c25a", "#5aa6a0")
        for line, r, u in zip(lines, radii, tone):
            col = base * (0.55 + 0.6 * u[:, None]) + 0.35 * smooth(0.85, 1.0, u)[:, None]
            g.tubes(line[None], r, col, self._shine(at) * (0.03 + 1.8 * smooth(0.78, 1.0, u)[:, None]), 0.0, 7)

    def _fan(self, g, at, k):
        a = self.rng.uniform(-0.5, 0.5)
        normal = np.array([math.sin(a), math.cos(a), 0.0])
        lines, radii, tone = self._branches(at, 1.25 * k, 5, 0.52, normal, 0.10)
        glow = self.kind == "glow_garden"
        base = self._pick("#b23a6a", "#d2662f", "#8a3fb0", "#c9a23a")
        shine = GLOWS[self.rng.integers(4)]
        for line, r, u in zip(lines, radii, tone):
            tint = shine if glow else self._shine(at)
            lum = tint * 1.6 * smooth(0.5 if glow else 0.72, 1.0, u)[:, None]
            soft = 0.10 * ((line[:, 2] - at[2]) / k).clip(0) ** 2
            g.tubes(line[None], r * 0.42, base * (0.7 + 0.5 * u[:, None]), lum, soft, 5, at[0])

    def _brain(self, g, at, k):
        p, f = self._ball(48, 72)
        p = p[:, [2, 0, 1]]  # poles at the sides, out of sight
        seed = self.rng.uniform(0, 50)
        fold = np.abs(np.sin(fbm(p + seed, 2.6, 2, 1) * 46))
        r = 0.55 + 0.13 * (fbm(p + seed, 1.2, 2, 3) - 0.5) + 0.028 * fold
        base = self._pick("#b9a24c", "#8fae5a", "#c77f5a", "#9a7ac0")
        q = p * r[:, None] * [1.1, 1.1, 0.8] * k
        g.add(q + at, f, base * (0.35 + 0.85 * fold[:, None]), self._shine(at) * 0.55 * fold[:, None] ** 3)

    def _sponge(self, g, at, k):
        rng = self.rng
        base = self._pick("#e0a030", "#b04a9a", "#d8643c", "#5a7fd0")
        x = np.array([0, 0.04, 0.3, 0.6, 0.9, 0.98, 1.0, 0.985, 0.9, 0.5])
        r = np.array([0.7, 0.75, 0.85, 1.0, 1.08, 1.05, 0.92, 0.78, 0.72, 0.6])
        for _ in range(rng.integers(3, 7)):
            long, lean = k * rng.uniform(0.35, 0.95), rng.normal(0, 0.16, 2)
            foot = at + [*rng.normal(0, 0.12 * k, 2), -0.05 * k]
            line = foot + np.stack([lean[0] * x**1.4, lean[1] * x**1.4, x], 1) * long
            inside = np.arange(10) > 6
            g.tubes(line[None], r * 0.085 * k, base * np.where(inside, 0.12, 0.6 + 0.5 * x)[:, None], sides=14)

    def _blades(self, g, at, k, count, tall, col, lum):
        rng = self.rng
        x = np.linspace(0, 1, 12)
        for _ in range(count):
            foot = at + [*rng.normal(0, 0.16 * k, 2), -0.03 * k]
            a, long = rng.uniform(0, TAU), tall * k * rng.uniform(0.5, 1.1)
            lean = rng.normal(0, 0.30, 2)
            line = foot + np.stack([lean[0] * x**2.4, lean[1] * x**2.4, x - 0.12 * x**3], 1) * long
            wide = 0.018 * k * np.sin(np.pi * (0.12 + 0.88 * x)) ** 0.7
            across = np.array([math.cos(a), math.sin(a), 0]) * wide[:, None]
            v = np.stack([line - across, line + across], 1)
            g.add(v, grid_faces(12, 2), np.repeat(col * (0.45 + 0.7 * x[:, None]), 2, 0),
                  np.repeat(lum * x[:, None] ** 3, 2, 0), np.repeat(0.32 * x**1.8 * long / self.scale, 2), a)

    def _grass(self, g, at, k):
        self._blades(g, at, k, 14, 0.8, self._pick("#4f9a4a", "#7aa83a", "#3f8a6a"), np.zeros(3))

    def _bulbs(self, g, at, k):
        """Slim stalks that end in a glowing bead."""
        rng, shine = self.rng, GLOWS[self.rng.integers(4)]
        x = np.linspace(0, 1, 22)
        for _ in range(rng.integers(5, 11)):
            foot = at + [*rng.normal(0, 0.20 * k, 2), -0.03 * k]
            long, lean = k * rng.uniform(0.35, 1.15), rng.normal(0, 0.22, 2)
            line = foot + np.stack([lean[0] * x**2, lean[1] * x**2, x], 1) * long
            bead = 0.045 * k * np.sqrt(np.clip(1 - ((x - 0.90) / 0.10) ** 2, 0, 1))
            r = np.maximum(0.009 * k * (1 - 0.4 * x) * (x < 0.98), bead)
            lum = shine * (3.4 * smooth(0.78, 0.86, x) + 0.25 * x**2)[:, None]
            g.tubes(line[None], r, linear("#23405a"), lum, 0.16 * x**1.8 * long / self.scale, 9, foot[0])
        if rng.random() < 0.6:
            self._lamp(at + [0, 0, 0.9 * k], shine, 34.0 * k**2, 0.1 * k)

    def _fern(self, g, at, k):
        """Fiddleheads: a stem that rises and coils, lit along its outer edge."""
        rng, shine = self.rng, GLOWS[self.rng.integers(4)]
        x = np.linspace(0, 1, 60)
        for _ in range(rng.integers(2, 5)):
            a, long = rng.uniform(0, TAU), k * rng.uniform(0.9, 1.9)
            turn = 0.10 + 7.5 * smooth(0.45, 1.0, x) ** 1.3 * x
            step = np.stack([np.sin(turn), np.cos(turn)], 1) * long / 60 * (1 - 0.55 * x[:, None])
            flat = np.cumsum(step, 0)
            foot = at + [*rng.normal(0, 0.15 * k, 2), -0.04 * k]
            line = foot + np.stack([flat[:, 0] * math.cos(a), flat[:, 0] * math.sin(a), flat[:, 1]], 1)
            r = 0.030 * k * (1 - 0.80 * x) * np.clip((1 - x) * 20, 0, 1)
            lum = shine * (2.0 * smooth(0.45, 1.0, x))[:, None]
            soft = 0.10 * (flat[:, 1].clip(0) / long) ** 1.5 * long / self.scale
            g.tubes(line[None], r, linear("#2a3f66") * (0.6 + 0.8 * x[:, None]), lum, soft, 9, foot[0])

    def _cap(self, g, at, k):
        """Umbrella growths with a luminous rim and gills."""
        rng, shine = self.rng, GLOWS[self.rng.integers(4)]
        for _ in range(rng.integers(2, 5)):
            foot = at + [*rng.normal(0, 0.28 * k, 2), -0.03 * k]
            tall, wide = k * rng.uniform(0.3, 1.0), k * rng.uniform(0.14, 0.36)
            x = np.linspace(0, 1, 12)
            lean = rng.normal(0, 0.12, 2)
            top = foot + [*(lean * tall), tall]
            g.tubes((foot + (top - foot) * x[:, None])[None], 0.030 * k * (1.3 - 0.6 * x),
                    linear("#3a4a78"), shine * 0.25 * x[:, None], 0.0, 9)
            u = np.concatenate([np.linspace(0, 1, 14), np.linspace(0.97, 0.05, 10)])
            under = np.arange(24) >= 14
            b = np.linspace(0, TAU, 40, endpoint=False)
            uu, bb = np.meshgrid(u, b, indexing="ij")
            low = under[:, None] * 1.0
            z = 0.42 * wide * np.cos(uu * 1.45) * (1 - 0.45 * low) - 0.05 * wide * low
            z += 0.012 * wide * low * np.sin(bb * 20)
            r = wide * np.sin(uu * 1.45)
            p = np.stack([r * np.cos(bb), r * np.sin(bb), z], -1) + top
            spots = smooth(0.62, 0.70, fbm(p / k, 9, 2, 3)) * (1 - low)
            lum = np.where(under[:, None], 0.9, 2.6 * smooth(0.88, 1.0, uu) + 1.8 * spots)
            g.add(p, grid_faces(24, 40, wrap=True), linear("#3d3f8a") * 0.8, shine * lum.reshape(-1, 1))
        if rng.random() < 0.6:
            self._lamp(at + [0, 0, 0.35 * k], shine, 26.0 * k**2, 0.1 * k)

    def _anemone(self, g, at, k):
        rng = self.rng
        shine = GLOWS[rng.integers(4)] if self.kind == "glow_garden" else self._shine(at)
        x = np.linspace(0, 1, 12)
        lines = []
        for i in range(46):
            a, tip = i * 2.39996, (i / 46) ** 0.5
            out = np.array([math.cos(a), math.sin(a), 0])
            reach = 0.10 + 0.30 * tip
            line = out * (0.10 * tip + reach * x[:, None] ** 1.4) + np.outer(
                np.sin(x * (2.2 - 0.6 * tip)) * (0.42 - 0.16 * tip), [0, 0, 1])
            lines.append(at + line * k)
        soft = 0.10 * x**1.6 * k / self.scale
        g.tubes(np.array(lines), 0.017 * k * (1 - 0.35 * x) * np.clip((1 - x) * 12, 0, 1),
                self._pick("#6a4fa0", "#a04f7a", "#3f7a8a") * (0.5 + 0.8 * x[:, None]),
                shine * 2.4 * smooth(0.72, 1.0, x)[:, None], soft, 6, at[0])
        if self.kind == "reef":
            self._lamp(at + [0, 0, 0.6 * k], shine, 30.0 * k**2, 0.1 * k)

    def _worms(self, g, at, k):
        """Giant tube worms: pale tubes with red plumes."""
        rng = self.rng
        x = np.linspace(0, 1, 16)
        for _ in range(rng.integers(8, 18)):
            foot = at + [*rng.normal(0, 0.24 * k, 2), -0.05 * k]
            long, lean = k * rng.uniform(0.4, 1.2), rng.normal(0, 0.22, 2)
            line = foot + np.stack([lean[0] * x**1.5, lean[1] * x**1.5, x], 1) * long
            plume = x > 0.82
            r = np.where(plume, 0.036 * np.sin(np.pi * np.clip((x - 0.80) / 0.2, 0, 1)) ** 0.7, 0.020) * k
            col = np.where(plume[:, None], linear("#c4161c"), linear("#d9d3c4") * (0.55 + 0.4 * x[:, None]))
            g.tubes(line[None], r, col, col * 0.05 * plume[:, None], 0.05 * x**2 * long / self.scale, 9, foot[0])

    def _chimney(self, g, at, k):
        rng = self.rng
        tall, wide = k * rng.uniform(2.2, 4.2), k * rng.uniform(0.35, 0.6)
        u, b = np.meshgrid(np.linspace(0, 1, 70), np.linspace(0, TAU, 48, endpoint=False), indexing="ij")
        lean = rng.normal(0, 0.10, 2) * tall
        p = np.stack([np.cos(b), np.sin(b), u * tall / wide], -1)
        lump = fbm(p + rng.uniform(0, 50), 0.9, 5, 2)
        r = wide * (1.0 - 0.62 * u**0.7 + 0.9 * np.exp(-u * 14)) * (0.45 + 1.1 * lump)
        r = r * (1 - 0.55 * smooth(0.97, 1.0, u))
        z = u * tall + 0.25 * wide * (lump - 0.5)
        q = np.stack([r * np.cos(b) + lean[0] * u**2, r * np.sin(b) + lean[1] * u**2, z - 0.1 * k], -1) + at
        rust = smooth(0.50, 0.68, fbm(p, 1.7, 4, 7))[..., None]
        col = linear("#26211f") * (1 - rust) + linear("#a8672f") * rust
        ash = (smooth(0.60, 0.72, fbm(p, 2.6, 3, 11)) * smooth(0.4, 1.0, u))[..., None]
        col = col * (1 - ash) + linear("#cfc6a8") * ash
        heat = np.array([1.0, 0.24, 0.03]) * (3.0 * smooth(0.955, 1.0, u))[..., None]
        g.add(q, grid_faces(70, 48, wrap=True), col.reshape(-1, 3), heat.reshape(-1, 3))
        top = at + [*lean, tall]
        self._lamp(top + [0, 0, 0.25 * k], (1.0, 0.42, 0.12), 26.0 * k**2, 0.2 * k)
        self.plumes.append((top, wide * 0.42, tall))

    def _smoke(self):
        """Black-smoker plumes: soft puffs that widen and thin out as they rise."""
        per = 46
        p, f = self._ball(9, 12)
        s = Surface("smoke")
        n = s.n
        facing = n.vec("DOT_PRODUCT", s.geo.outputs["Incoming"], s.geo.outputs["Normal"])
        fade = n.attr("life", "Fac")
        curd = n.noise(n.attr("rest", "Vector"), 1.6, 4.0, 0.6)
        alpha = n.math("MULTIPLY", n.range(facing, 0.05, 0.95), n.range(curd, 0.25, 0.65))
        alpha = n.math("MULTIPLY", alpha, fade)
        mat = s.finish(n.add("ShaderNodeBsdfDiffuse", {0: (0.055, 0.050, 0.048, 1)}), alpha=alpha)
        count = per * len(self.plumes)
        faces = (f[None] + np.arange(count)[:, None, None] * len(p)).reshape(-1, 4)
        rest = np.tile(p, (count, 1)) + np.repeat(self.rng.uniform(0, 30, (count, 3)), len(p), 0)
        obj = make_mesh("smoke", np.tile(p, (count, 1)), [faces], [mat],
                        colors={"rest": rest, "life": np.zeros((len(rest), 3))})
        obj.parent, obj.visible_shadow = self.root, False
        return obj, p, self.rng.random((count, 4)), per

    def _rise(self, t):
        obj, ball, rnd, per = self.smoke
        life = (self.clock.freq(0.16) * t + np.tile(np.arange(per) / per, len(self.plumes))
                + rnd[:, 0] * 0.6 / per) % 1
        top = np.repeat(np.array([q[0] for q in self.plumes]), per, 0)
        wide = np.repeat([q[1] for q in self.plumes], per)
        tall = np.repeat([q[2] for q in self.plumes], per)
        up = life**0.8 * tall * 1.5
        size = wide * (0.65 + 3.4 * life**0.9) * (0.7 + 0.6 * rnd[:, 1])
        turn = TAU * (rnd[:, 2] + 0.8 * life)
        off = wide * (0.25 + 2.2 * life)
        centre = top + np.stack([off * np.cos(turn) + 0.5 * tall * life**2, off * np.sin(turn), up], 1)
        verts = centre[:, None] + ball[None] * size[:, None, None]
        move_mesh(obj, verts.reshape(-1, 3))
        fade = 0.80 * smooth(0, 0.04, life) * (1 - life) ** 1.4
        full = np.ones((len(ball) * len(life), 4), np.float32)
        full[:, :3] = np.repeat(fade, len(ball))[:, None]
        obj.data.attributes["life"].data.foreach_set("color", full.ravel())

    # -- per frame

    def update(self, t, z, glow=1.0):
        self.root.location = (0, 0, z)
        if not self.props:
            return
        clock = self.clock
        x, y = self.verts[:, 0] / self.scale, self.verts[:, 1] / self.scale
        p = clock.phase(t, 0.24)
        push = 0.7 * np.sin(p + 0.35 * x + 0.21 * y) + 0.3 * np.sin(2 * p + 0.5 * y + self.seed)
        side = 0.5 * np.sin(p + 1.3 + 0.27 * y + 0.4 * self.seed)
        soft = self.soft * self.scale
        out = self.verts.copy()
        out[:, 0] += soft * (0.55 + push)
        out[:, 1] += soft * side
        out[:, 2] -= soft * 0.25 * (0.55 + push) ** 2
        move_mesh(self.props, out)
        nodes = self.props.data.materials[0].node_tree.nodes
        nodes["pulse"].outputs[0].default_value = clock.phase(t, 0.35)
        nodes["glow"].outputs[0].default_value = glow * self.glow
        for lamp, power in self.lamps:
            lamp.data.energy = power * glow * self.glow
        if self.smoke:
            self._rise(t)
