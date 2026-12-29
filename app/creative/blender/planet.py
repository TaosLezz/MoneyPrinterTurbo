"""Shared pieces for scenes built from measured elevation."""

import math

import bpy
import numpy as np
from mathutils import Matrix, Vector

RADIUS_M = 6_371_000


def direction(lat, lon):
    lat, lon = math.radians(lat), math.radians(lon)
    return Vector((math.cos(lat) * math.cos(lon), math.cos(lat) * math.sin(lon),
                   math.sin(lat)))


def frame_at(lat, lon):
    """East, north, up at a surface point."""
    up = direction(lat, lon)
    east = Vector((-math.sin(math.radians(lon)), math.cos(math.radians(lon)), 0))
    return east, up.cross(east), up


class Nodes:
    """Terse shader construction: every helper returns an output socket."""

    def __init__(self, tree):
        self.tree = tree
        tree.nodes.clear()

    def new(self, kind, **settings):
        node = self.tree.nodes.new(kind)
        for key, value in settings.items():
            setattr(node, key, value)
        return node

    def link(self, value, socket):
        if hasattr(value, "is_output"):
            self.tree.links.new(value, socket)
        elif value is not None:
            socket.default_value = value

    def math(self, op, a, b=None, c=None, clamp=False):
        node = self.new("ShaderNodeMath", operation=op, use_clamp=clamp)
        for value, socket in zip((a, b, c), node.inputs):
            self.link(value, socket)
        return node.outputs[0]

    def map(self, value, a, b, to0=0.0, to1=1.0, smooth=True):
        node = self.new("ShaderNodeMapRange", clamp=True,
                        interpolation_type="SMOOTHSTEP" if smooth else "LINEAR")
        for item, socket in zip((value, a, b, to0, to1), node.inputs):
            self.link(item, socket)
        return node.outputs[0]

    def mix(self, factor, a, b, blend="MIX"):
        node = self.new("ShaderNodeMix", data_type="RGBA", blend_type=blend)
        self.link(factor, node.inputs[0])
        self.link(a, node.inputs[6])
        self.link(b, node.inputs[7])
        return node.outputs[2]

    def ramp(self, value, stops, mode="EASE"):
        node = self.new("ShaderNodeValToRGB")
        ramp = node.color_ramp
        ramp.interpolation = mode
        while len(ramp.elements) < len(stops):
            ramp.elements.new(0.5)
        for element, (position, color) in zip(ramp.elements, stops):
            element.position = position
            element.color = rgb(color)
        self.link(value, node.inputs[0])
        return node.outputs[0]

    def noise(self, vector, scale, detail=6, rough=0.55, distortion=0.0):
        node = self.new("ShaderNodeTexNoise")
        self.link(vector, node.inputs["Vector"])
        for name, value in (("Scale", scale), ("Detail", detail),
                            ("Roughness", rough), ("Distortion", distortion)):
            self.link(value, node.inputs[name])
        return node.outputs[0]

    def value(self, name, initial=0.0):
        node = self.new("ShaderNodeValue", name=name)
        node.outputs[0].default_value = initial
        return node.outputs[0]


def rgb(color):
    """Hex sRGB to linear RGBA."""
    if not isinstance(color, str):
        return color
    parts = [int(color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    return (*(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
              for c in parts), 1)


def material(name):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    return mat, Nodes(mat.node_tree)


def elevation_image(z, name="elevation"):
    """Metres stored directly; full float precision, linear, not colour managed."""
    rows, cols = z.shape
    image = bpy.data.images.new(name, cols, rows, float_buffer=True, is_data=True)
    image.use_half_precision = False
    pixels = np.ones((rows, cols, 4), np.float32)
    pixels[..., :3] = z[..., None]
    image.pixels.foreach_set(pixels.ravel())
    image.pack()
    return image


def fractal(shape, seed, roughness=2.1, low=3):
    """Seeded 1/f noise in [-1, 1]; ridged by the caller where needed."""
    rng = np.random.default_rng(seed)
    fy = np.fft.fftfreq(shape[0])[:, None] * shape[0]
    fx = np.fft.rfftfreq(shape[1])[None, :] * shape[1]
    radius = np.hypot(fy, fx)
    weight = np.where(radius < low, 0, 1 / np.maximum(radius, 1) ** (roughness / 2 + 0.5))
    phase = rng.uniform(0, 2 * np.pi, radius.shape)
    field = np.fft.irfft2(weight * np.exp(1j * phase), shape)
    return field / np.abs(field).max()


def enlarge(z, rows, cols):
    """Smooth (Catmull-Rom) enlargement of coarse terrain."""

    def axis(a, count):
        x = np.linspace(0, a.shape[0] - 1, count)
        i = np.clip(np.floor(x).astype(int), 0, a.shape[0] - 2)
        f = (x - i)[:, None]
        p = [a[np.clip(i + k, 0, a.shape[0] - 1)] for k in (-1, 0, 1, 2)]
        return 0.5 * (2 * p[1] + (p[2] - p[0]) * f
                      + (2 * p[0] - 5 * p[1] + 4 * p[2] - p[3]) * f**2
                      + (3 * p[1] - p[0] - 3 * p[2] + p[3]) * f**3)

    return axis(axis(z, rows).T, cols).T


def grid_mesh(name, xyz, uvs, wrap=False, keep=None):
    """Smooth quad grid. xyz is rows x cols x 3; uvs maps layer names to rows x
    cols x 2. keep is an optional rows-1 x cols mask of faces to build."""
    rows, cols = xyz.shape[:2]
    index = np.arange(rows * cols).reshape(rows, cols)
    right = np.roll(index, -1, 1) if wrap else index[:, 1:]
    left = index if wrap else index[:, :-1]
    faces = np.stack([left[:-1], right[:-1], right[1:], left[1:]], -1)
    faces = faces.reshape(-1, 4) if keep is None else faces[keep]
    mesh = bpy.data.meshes.new(name)
    mesh.vertices.add(rows * cols)
    mesh.vertices.foreach_set("co", xyz.astype(np.float32).ravel())
    mesh.loops.add(faces.size)
    mesh.loops.foreach_set("vertex_index", faces.ravel())
    mesh.polygons.add(len(faces))
    mesh.polygons.foreach_set("loop_start", np.arange(0, faces.size, 4))
    mesh.polygons.foreach_set("use_smooth", np.ones(len(faces), bool))
    for label, uv in uvs.items():
        layer = mesh.uv_layers.new(name=label)
        corner = uv.reshape(-1, 2)[faces.ravel()].copy()
        if wrap:
            # Faces crossing the seam continue past 1 instead of running back.
            u = corner[:, 0].reshape(-1, 4)
            u[((u.max(1) - u.min(1)) > 0.5)[:, None] & (u < 0.5)] += 1
            corner[:, 0] = u.ravel()
        layer.uv.foreach_set("vector", corner.astype(np.float32).ravel())
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def bloom(scene, strength=0.35, threshold=1.0, size=0.6):
    """A restrained glow around highlights, applied after rendering."""
    scene.use_nodes = True
    tree = scene.node_tree
    tree.nodes.clear()
    layers = tree.nodes.new("CompositorNodeRLayers")
    glare = tree.nodes.new("CompositorNodeGlare")
    glare.glare_type = "BLOOM"
    glare.quality = "MEDIUM"
    for name, value in (("Threshold", threshold), ("Strength", strength),
                        ("Size", size), ("Smoothness", 0.3)):
        glare.inputs[name].default_value = value
    out = tree.nodes.new("CompositorNodeComposite")
    tree.links.new(layers.outputs["Image"], glare.inputs["Image"])
    tree.links.new(glare.outputs["Image"], out.inputs["Image"])


def stars(scene, strength=1.0):
    """Sparse stars of uneven brightness on a near-black sky."""
    n = Nodes(scene.world.node_tree)
    sky = n.new("ShaderNodeTexCoord").outputs["Generated"]
    cells = n.new("ShaderNodeTexVoronoi", feature="F1")
    n.link(sky, cells.inputs["Vector"])
    n.link(210.0, cells.inputs["Scale"])
    point = n.map(cells.outputs["Distance"], 0.085, 0.02)
    pick = n.new("ShaderNodeSeparateColor")
    n.link(cells.outputs["Color"], pick.inputs[0])
    bright = n.math("POWER", pick.outputs[0], 9.0)
    dust = n.math("MULTIPLY", n.map(n.noise(sky, 2.2, 5), 0.52, 0.8), 0.006)
    glow = n.math("ADD", n.math("MULTIPLY", n.math("MULTIPLY", point, bright),
                                2.2 * strength), dust)
    back = n.new("ShaderNodeBackground")
    n.link(n.mix(pick.outputs[1], rgb("#ffe2c4"), rgb("#c4d8ff")), back.inputs[0])
    n.link(glow, back.inputs[1])
    # Stars are visible to the camera but do not light the planet.
    ray = n.new("ShaderNodeLightPath")
    n.link(n.math("MULTIPLY", glow, ray.outputs["Is Camera Ray"]), back.inputs[1])
    n.link(back.outputs[0], n.new("ShaderNodeOutputWorld").inputs[0])


def horizon_air(scene, low=-0.16, high=0.09, strength=0.9):
    """Adds a thin blue line of air on the horizon to the ``stars`` sky.

    Returns a function that lowers the line by an angle, for a high camera."""
    n = Nodes.__new__(Nodes)  # Keeps the nodes that are there.
    n.tree = scene.world.node_tree
    out = next(node for node in n.tree.nodes if node.type == "OUTPUT_WORLD")
    sky = out.inputs[0].links[0].from_socket
    split = n.new("ShaderNodeSeparateXYZ")
    n.link(n.new("ShaderNodeTexCoord").outputs["Generated"], split.inputs[0])
    glow = n.new("ShaderNodeBackground")
    band = n.map(split.outputs[2], low, high, smooth=False)
    n.link(n.ramp(band, [(0, "#000000"), (0.3, "#2f6fd0"), (0.46, "#8fc8ff"), (0.54, "#3f86e6"),
                         (0.7, "#0e2a5c"), (1, "#000000")]), glow.inputs[0])
    n.link(strength, glow.inputs[1])
    both = n.new("ShaderNodeAddShader")
    n.link(sky, both.inputs[0])
    n.link(glow.outputs[0], both.inputs[1])
    n.link(both.outputs[0], out.inputs[0])

    def lower(angle):
        for socket, value in zip(band.node.inputs[1:3], (low, high)):
            socket.default_value = value - math.sin(angle)

    return lower


def cut_rock(name, dark_from, dark_to, scale=1.0):
    """A cut rock face: grain over faint folded beds, black between two heights."""
    mat, n = material(name)
    pos = n.new("ShaderNodeNewGeometry").outputs["Position"]
    split = n.new("ShaderNodeSeparateXYZ")
    n.link(pos, split.inputs[0])
    coarse, fine = n.noise(pos, 0.7 * scale, 8, 0.62), n.noise(pos, 4.5 * scale, 12, 0.72)
    bed = n.new("ShaderNodeCombineXYZ")
    n.link(n.math("ADD", n.math("MULTIPLY", split.outputs[2], 0.8 * scale),
                  n.math("MULTIPLY", coarse, 3.2)), bed.inputs[2])
    beds = n.noise(bed.outputs[0], 1.4, 5, 0.65)
    mixed = n.math("ADD", n.math("MULTIPLY", beds, 0.35), n.math("MULTIPLY", fine, 0.65))
    color = n.ramp(mixed, [(0.36, "#241b16"), (0.46, "#4c3a2d"), (0.54, "#7d6249"),
                           (0.66, "#a5875f")])
    color = n.mix(n.map(split.outputs[2], dark_from, dark_to), color, rgb("#050404"))
    bump = n.new("ShaderNodeBump")
    n.link(1.0, bump.inputs["Strength"])
    n.link(0.16 / scale, bump.inputs["Distance"])
    n.link(mixed, bump.inputs["Height"])
    shader = n.new("ShaderNodeBsdfPrincipled")
    n.link(color, shader.inputs["Base Color"])
    n.link(0.9, shader.inputs["Roughness"])
    n.link(n.map(split.outputs[2], dark_from, dark_to, 0.3, 0.0),
           shader.inputs["Specular IOR Level"])
    n.link(bump.outputs[0], shader.inputs["Normal"])
    n.link(shader.outputs[0], n.new("ShaderNodeOutputMaterial").inputs[0])
    return mat


def place_camera(obj, eye, target, up, roll=0.0):
    back = (eye - target).normalized()
    right = up.cross(back)
    if right.length < 1e-5:
        right = Vector((0, 1, 0)).cross(back)
    right.normalize()
    top = back.cross(right)
    if roll:
        turn = Matrix.Rotation(roll, 3, back)
        right, top = turn @ right, turn @ top
    obj.matrix_world = Matrix.Translation(eye) @ Matrix(
        (right, top, back)
    ).transposed().to_4x4()
