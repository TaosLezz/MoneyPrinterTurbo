"""Thin layers on a cut block, true to scale. Parameters: kits/thin_layers.py.

One Blender unit is 0.1 mm. The cut is the plane y = 0 and the block runs back
from it, bending down with the radius of the ball it belongs to.
"""

import math
from pathlib import Path

import bpy
import motionlib as ml
import numpy as np
import planet
from mathutils import Vector
from planet import rgb

MM = 10.0
FONT = Path(__file__).resolve().parents[3] / "resource/fonts/BeVietnamPro-Medium.ttf"
GAP = 0.34  # Bare rock between two layers, so that both edges are seen.


def spaced(near, far, count, power=3.0):
    """Positions that crowd together near the first value."""
    return near + (far - near) * np.linspace(0, 1, count) ** power


def bend(xyz, radius):
    """Lay flat positions on the ball."""
    xyz = np.asarray(xyz, float).copy()
    xyz[..., 2] -= (xyz[..., 0] ** 2 + xyz[..., 1] ** 2) / (2 * radius)
    return xyz


def sheet(name, x, y, height, radius, mat):
    """Top of a layer, with its cut edge and its sides folded down to the rock."""
    z = np.broadcast_to(height, (len(y), len(x))).copy()
    xyz = np.stack(np.broadcast_arrays(x[None, :], y[:, None], z), -1)
    # Rows and columns that drop to the ground close the edges.
    xyz = np.concatenate([xyz[:1] * (1, 1, 0), xyz], 0)
    xyz = np.concatenate([xyz[:, :1] * (1, 1, 0), xyz, xyz[:, -1:] * (1, 1, 0)], 1)
    uv = np.zeros((*xyz.shape[:2], 2), np.float32)
    obj = planet.grid_mesh(name, bend(xyz, radius), {"uv": uv})
    obj.data.materials.append(mat)
    edges = obj.modifiers.new("edges", "EDGE_SPLIT")
    edges.split_angle = math.radians(45)
    return obj


def water_material(thick):
    mat, n = planet.material("water")
    phase = n.value("phase")
    geometry = n.new("ShaderNodeNewGeometry")
    pos = geometry.outputs["Position"]
    split, normal = n.new("ShaderNodeSeparateXYZ"), n.new("ShaderNodeSeparateXYZ")
    n.link(pos, split.inputs[0])
    n.link(geometry.outputs["Normal"], normal.inputs[0])
    top = n.map(normal.outputs[2], 0.3, 0.8)

    def waves(scale, detail):
        node = n.new("ShaderNodeTexNoise", noise_dimensions="4D")
        n.link(pos, node.inputs["Vector"])
        n.link(phase, node.inputs["W"])
        n.link(scale, node.inputs["Scale"])
        n.link(detail, node.inputs["Detail"])
        return node.outputs[0]

    # Wide waves for the view from afar, ripples for the view at the cut.
    swell = n.math("ADD", n.math("MULTIPLY", waves(1.3, 3.0), 0.8), n.math("MULTIPLY", waves(6.0, 4.0), 0.3))
    swell = n.math("ADD", swell, n.math("MULTIPLY", n.math("SUBTRACT", waves(0.16, 5.0), 0.4), 1.0))
    bump = n.new("ShaderNodeBump")
    n.link(n.math("MULTIPLY", top, 0.5), bump.inputs["Strength"])
    n.link(0.12, bump.inputs["Distance"])
    n.link(swell, bump.inputs["Height"])
    depth = n.map(split.outputs[2], thick, 0.0, smooth=False)
    face = n.ramp(depth, [(0, "#b9f7f4"), (0.07, "#58d3e2"), (0.3, "#1f93c6"), (0.65, "#0f5a9c"), (1, "#07305f")])
    # Slow, soft light in the water; anything sharper reads as scratches on glass.
    glow = n.map(waves(0.9, 2.0), 0.4, 0.75)
    # Plankton: a few bright grains give the clear water its depth.
    cells = n.new("ShaderNodeTexVoronoi", feature="F1")
    n.link(pos, cells.inputs["Vector"])
    n.link(9.0, cells.inputs["Scale"])
    pick = n.new("ShaderNodeSeparateColor")
    n.link(cells.outputs["Color"], pick.inputs[0])
    grains = n.math("MULTIPLY", n.map(cells.outputs["Distance"], 0.13, 0.05), n.map(pick.outputs[0], 0.62, 0.9))
    face = n.mix(n.math("MULTIPLY", glow, n.math("SUBTRACT", 0.4, n.math("MULTIPLY", depth, 0.35))), face, rgb("#a5f2f4"))
    face = n.mix(n.math("MULTIPLY", grains, 0.75), face, rgb("#d9fbfb"))
    sea = n.mix(n.map(swell, 0.6, 0.95), rgb("#073f74"), rgb("#1f90b8"))
    color = n.mix(top, face, sea)
    shader = n.new("ShaderNodeBsdfPrincipled")
    n.link(color, shader.inputs["Base Color"])
    n.link(0.24, shader.inputs["Roughness"])
    n.link(0.3, shader.inputs["Specular IOR Level"])
    n.link(color, shader.inputs["Emission Color"])
    n.link(n.math("SUBTRACT", 0.62, n.math("MULTIPLY", top, 0.54)), shader.inputs["Emission Strength"])
    n.link(bump.outputs[0], shader.inputs["Normal"])
    n.link(shader.outputs[0], n.new("ShaderNodeOutputMaterial").inputs[0])
    return mat


def ground_material(dark_from, dark_to):
    """Sea-floor silt: close-packed grains, each with its own colour."""
    mat, n = planet.material("silt")
    pos = n.new("ShaderNodeNewGeometry").outputs["Position"]
    split = n.new("ShaderNodeSeparateXYZ")
    n.link(pos, split.inputs[0])
    where = n.new("ShaderNodeVectorMath", operation="ADD")
    wobble = n.new("ShaderNodeTexNoise")
    n.link(pos, wobble.inputs["Vector"])
    n.link(3.0, wobble.inputs["Scale"])
    small = n.new("ShaderNodeVectorMath", operation="SCALE")
    n.link(wobble.outputs[1], small.inputs[0])
    n.link(0.12, small.inputs["Scale"])
    n.link(pos, where.inputs[0])
    n.link(small.outputs[0], where.inputs[1])

    def grains(scale):
        cells = n.new("ShaderNodeTexVoronoi", feature="F1")
        n.link(where.outputs[0], cells.inputs["Vector"])
        n.link(scale, cells.inputs["Scale"])
        pick = n.new("ShaderNodeSeparateColor")
        n.link(cells.outputs["Color"], pick.inputs[0])
        return cells.outputs["Distance"], pick.outputs[0]

    (big, tone), (little, speck) = grains(3.4), grains(11.0)
    color = n.ramp(n.math("ADD", n.math("MULTIPLY", tone, 0.6), n.math("MULTIPLY", speck, 0.4)),
                   [(0.1, "#5b4636"), (0.4, "#7d6249"), (0.7, "#97795a"), (1.0, "#b99a73")])
    color = n.mix(n.map(big, 0.4, 0.75, 0, 0.75), color, rgb("#2a1f18"))
    color = n.mix(n.map(split.outputs[2], dark_from, dark_to), color, rgb("#050404"))
    height = n.math("SUBTRACT", 1.0, n.math("ADD", n.math("MULTIPLY", big, 0.8), n.math("MULTIPLY", little, 0.25)))
    bump = n.new("ShaderNodeBump")
    n.link(0.8, bump.inputs["Strength"])
    n.link(0.12, bump.inputs["Distance"])
    n.link(height, bump.inputs["Height"])
    shader = n.new("ShaderNodeBsdfPrincipled")
    n.link(color, shader.inputs["Base Color"])
    n.link(0.92, shader.inputs["Roughness"])
    n.link(n.map(split.outputs[2], dark_from, dark_to, 0.2, 0.0), shader.inputs["Specular IOR Level"])
    n.link(bump.outputs[0], shader.inputs["Normal"])
    n.link(shader.outputs[0], n.new("ShaderNodeOutputMaterial").inputs[0])
    return mat


def white(n, color, light, normal):
    """Paper: matt, and a little translucent, so its shadows never go black."""
    shader = n.new("ShaderNodeBsdfPrincipled")
    n.link(color, shader.inputs["Base Color"])
    n.link(0.95, shader.inputs["Roughness"])
    n.link(0.1, shader.inputs["Specular IOR Level"])
    n.link(color, shader.inputs["Emission Color"])
    n.link(light, shader.inputs["Emission Strength"])
    if normal is not None:
        n.link(normal, shader.inputs["Normal"])
    n.link(shader.outputs[0], n.new("ShaderNodeOutputMaterial").inputs[0])


def paper_material():
    """A white sheet. Its cut edge shows flattened fibres stacked like leaves."""
    mat, n = planet.material("paper")
    geometry = n.new("ShaderNodeNewGeometry")
    pos = geometry.outputs["Position"]
    normal = n.new("ShaderNodeSeparateXYZ")
    n.link(geometry.outputs["True Normal"], normal.inputs[0])
    top = n.map(normal.outputs[2], 0.3, 0.8)
    mottle = n.noise(pos, 0.9, 6, 0.6)
    face = n.ramp(mottle, [(0.35, "#e9e6df"), (0.6, "#f8f6f1")])
    flat = n.new("ShaderNodeMapping")
    flat.inputs["Scale"].default_value = (2.2, 2.2, 30)
    bent = n.new("ShaderNodeVectorMath", operation="ADD")
    lift = n.new("ShaderNodeCombineXYZ")
    n.link(n.math("MULTIPLY", n.math("SUBTRACT", n.noise(pos, 1.7, 3), 0.5), 0.34), lift.inputs[2])
    n.link(pos, bent.inputs[0])
    n.link(lift.outputs[0], bent.inputs[1])
    n.link(bent.outputs[0], flat.inputs[0])
    cells = n.new("ShaderNodeTexVoronoi", feature="DISTANCE_TO_EDGE")
    tone = n.new("ShaderNodeTexVoronoi", feature="F1")
    for node in (cells, tone):
        n.link(flat.outputs[0], node.inputs["Vector"])
        n.link(1.0, node.inputs["Scale"])
    pick = n.new("ShaderNodeSeparateColor")
    n.link(tone.outputs["Color"], pick.inputs[0])
    edge = n.ramp(pick.outputs[0], [(0, "#d6d0c4"), (0.5, "#ebe7de"), (1, "#faf8f3")])
    gap = n.map(cells.outputs["Distance"], 0.11, 0.0)
    edge = n.mix(n.math("MULTIPLY", gap, 0.8), edge, rgb("#8d8578"))
    color = n.mix(top, edge, face)
    body = n.map(cells.outputs["Distance"], 0.0, 0.25)
    height = n.math("ADD", n.math("MULTIPLY", mottle, n.math("MULTIPLY", top, 0.4)),
                    n.math("MULTIPLY", body, n.math("SUBTRACT", 1.0, top)))
    bump = n.new("ShaderNodeBump")
    n.link(0.6, bump.inputs["Strength"])
    n.link(0.025, bump.inputs["Distance"])
    n.link(height, bump.inputs["Height"])
    white(n, color, n.math("ADD", 0.12, n.math("MULTIPLY", top, 0.1)), bump.outputs[0])
    return mat


def fibres(left, right, thick, radius, seed):
    """Wood fibres pressed flat: ribbons 15-30 micrometres wide, woven at random.

    Returns the object, which is lowered into the sheet while the camera is far away.
    """
    rng = np.random.default_rng(seed + 31)
    mat, n = planet.material("fibres")
    shade = n.new("ShaderNodeSeparateXYZ")
    n.link(n.new("ShaderNodeUVMap", uv_map="uv").outputs[0], shade.inputs[0])
    white(n, n.ramp(shade.outputs[0], [(0, "#dcd7cc"), (0.5, "#f1eee7"), (1, "#ffffff")]), 0.16, None)
    steps, across = 40, np.array([-1, -0.72, 0, 0.72, 1])
    arch = np.array([-0.55, 0.55, 1, 0.55, -0.55])
    points, faces, tones = [], [], []
    base = 0
    span = min(right - left, 9.0)
    for _ in range(950):
        long = rng.uniform(5, 13)
        turn = rng.uniform(0, 2 * math.pi)
        s = np.linspace(-0.5, 0.5, steps) * long
        heading = turn + rng.normal(0, 0.03) * s + 0.18 * np.sin(s * rng.uniform(0.3, 0.9) + rng.uniform(0, 6))
        x = np.cumsum(np.cos(heading)) * long / steps
        y = np.cumsum(np.sin(heading)) * long / steps
        x += left + rng.uniform(-1, span) - x[steps // 2]
        y += 9 * rng.uniform(0, 1) ** 1.5 - 0.5 - y[steps // 2]
        half = rng.uniform(0.07, 0.15)
        # Each one dips under some neighbours and climbs over others.
        z = thick + rng.uniform(-0.05, 0.01) + 0.032 * np.sin(s * rng.uniform(0.9, 2.2) + rng.uniform(0, 6))
        # The patch sinks into the plain sheet towards its rim.
        z -= 0.09 * np.clip(np.maximum((y - 4.5) / 4, (x - left - span + 4) / 4), 0, 1)
        sheet = np.stack([x[:, None] - np.sin(heading)[:, None] * across * half,
                          y[:, None] + np.cos(heading)[:, None] * across * half,
                          z[:, None] + 0.02 * arch], -1)
        inside = (sheet[..., 1].min(1) > 0) & (sheet[..., 0].min(1) > left) & (sheet[..., 0].max(1) < right)
        index = base + np.arange(steps * 5).reshape(steps, 5)
        keep = (inside[:-1] & inside[1:]).nonzero()[0]
        quads = np.stack([index[:-1, :-1], index[1:, :-1], index[1:, 1:], index[:-1, 1:]], -1)[keep]
        points.append(sheet.reshape(-1, 3))
        faces.append(quads.reshape(-1, 4))
        tones.append(np.full(steps * 5, rng.uniform(0, 1)))
        base += steps * 5
    # Torn ends stand out of the cut, thin and curled.
    for _ in range(260):
        long, half = rng.uniform(0.05, 0.3), rng.uniform(0.006, 0.02)
        s, bow, dip = np.linspace(0, 1, steps), rng.normal(0, 0.16), rng.normal(-0.02, 0.09)
        x = left + rng.uniform(0.02, span) + bow * s**2 + rng.normal(0, 0.12) * s
        y = 0.03 - long * s
        z = thick * rng.uniform(0.04, 0.99) + dip * s**2
        taper = half * (1 - 0.75 * s**3)[:, None]
        sheet = np.stack([x[:, None] + across * taper, np.repeat(y[:, None], 5, 1), z[:, None] + 0.7 * half * arch], -1)
        index = base + np.arange(steps * 5).reshape(steps, 5)
        points.append(sheet.reshape(-1, 3))
        faces.append(np.stack([index[:-1, :-1], index[1:, :-1], index[1:, 1:], index[:-1, 1:]], -1).reshape(-1, 4))
        tones.append(np.full(steps * 5, rng.uniform(0.3, 1)))
        base += steps * 5
    mesh = bpy.data.meshes.new("fibres")
    faces = np.concatenate(faces)
    mesh.from_pydata(bend(np.concatenate(points), radius).tolist(), [], faces.tolist())
    mesh.polygons.foreach_set("use_smooth", np.ones(len(faces), bool))
    uv = np.zeros((faces.size, 2), np.float32)
    uv[:, 0] = np.concatenate(tones)[faces.ravel()]
    mesh.uv_layers.new(name="uv").uv.foreach_set("vector", uv.ravel())
    mesh.materials.append(mat)
    obj = bpy.data.objects.new("fibres", mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def printed(text, left, thick, radius, size):
    """Lines of print on the sheet, bent with it."""
    mat, n = planet.material("ink")
    ink = n.new("ShaderNodeBsdfDiffuse")
    n.link(rgb("#17181c"), ink.inputs[0])
    n.link(ink.outputs[0], n.new("ShaderNodeOutputMaterial").inputs[0])
    curve = bpy.data.curves.new("print", "FONT")
    curve.body, curve.size = text, size
    curve.font = bpy.data.fonts.load(str(FONT))
    curve.space_line, curve.resolution_u = 0.95, 5
    label = bpy.data.objects.new("print", curve)
    bpy.context.scene.collection.objects.link(label)
    bpy.context.view_layer.update()
    mesh = bpy.data.meshes.new_from_object(label.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    bpy.data.objects.remove(label)
    co = np.empty(len(mesh.vertices) * 3, np.float32)
    mesh.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    # The last line ends a margin above the cut.
    co += (left + 0.55 * size - co[:, 0].min(), 0.55 * size - co[:, 1].min(), thick + 0.1)
    mesh.vertices.foreach_set("co", bend(co, radius).astype(np.float32).ravel())
    mesh.materials.append(mat)
    obj = bpy.data.objects.new("print", mesh)
    obj.visible_shadow = False
    bpy.context.scene.collection.objects.link(obj)


def bracket():
    """A line with two end bars standing just in front of the cut."""
    mat, n = planet.material("bracket")
    glow = n.new("ShaderNodeEmission")
    n.link(rgb("#ffd45c"), glow.inputs[0])
    n.link(0.9, glow.inputs[1])
    n.link(glow.outputs[0], n.new("ShaderNodeOutputMaterial").inputs[0])
    parts = []
    for _ in range(3):
        bpy.ops.mesh.primitive_cube_add(size=1)
        parts.append(bpy.context.object)
        parts[-1].data.materials.append(mat)
        parts[-1].visible_shadow = False
    return parts


def build(ctx):
    params, scene, seed = ctx["params"], bpy.context.scene, ctx["seed"]
    radius = params["ball_mm"] * MM
    layers = params["layers"]
    rng = np.random.default_rng(seed)
    final = params["width_mm"][-1][1] * MM
    widest = max(w for _, w in params["width_mm"]) * MM
    side, depth = max(90.0, 1.3 * widest), max(130.0, 2.4 * widest)

    # Rock: its top, and the cut face below.
    x = np.concatenate([-spaced(0, side, 170)[::-1], spaced(0, side, 170)[1:]])
    y = spaced(0, depth, 220)
    grid = np.stack(np.meshgrid(x, y), -1)
    rough = sum(np.sin(grid @ rng.normal(0, f, 2) + rng.uniform(0, 6)) / f for f in (0.8, 1.7, 3.1, 6.0, 9.0))
    top = np.dstack([grid, 0.028 * rough - 0.05])
    ground = planet.grid_mesh("ground", bend(top, radius), {"uv": np.zeros((*rough.shape, 2))})
    rock = ground_material(-3.0, -45.0)
    ground.data.materials.append(rock)
    down = np.linspace(0, 1, 60)[:, None] ** 1.5
    face = np.stack(np.broadcast_arrays(x[None, :], 0.0, top[:1, :, 2] * (1 - down) - 60 * down), -1)
    cut = planet.grid_mesh("cut", bend(face[::-1], radius), {"uv": np.zeros((*face.shape[:2], 2))})
    cut.data.materials.append(rock)

    # The boundaries between layers sit evenly across the final picture.
    inner = [final * (k / len(layers) - 0.5) for k in range(1, len(layers))]
    lefts = [-side + 1] + [b + GAP / 2 for b in inner]
    rights = [b - GAP / 2 for b in inner] + [side - 1]
    waters, marks, woven = [], [], []
    for k, (layer, left, right) in enumerate(zip(layers, lefts, rights)):
        thick = layer["micrometres"] / 100
        near = inner[0] if k == 0 else left
        if k == 0:
            across = near - GAP / 2 - spaced(0, near - GAP / 2 - left, 200)[::-1]
        elif k == len(layers) - 1:
            across = spaced(left, right, 200)
        else:
            across = np.linspace(left, right, 120)
        if layer["kind"] == "water":
            mat = water_material(thick)
            waters.append(mat)
            # Surface tension rounds the free edges.
            edge = np.minimum(across - left if k else np.inf, right - across if k < len(layers) - 1 else np.inf)
            height = thick * np.sqrt(1 - np.clip(1 - np.asarray(edge) / 0.16, 0, 1) ** 2 * 0.75)
        else:
            mat = paper_material()
            height = np.full(len(across), thick - 0.03)
        sheet(layer["kind"], across, y, height, radius, mat)
        if layer["kind"] == "paper":
            woven.append(fibres(left, right, thick, radius, seed + k))
            if layer["text"]:
                printed(layer["text"], left, thick, radius, layer["text_mm"] * MM)
        if layer["measure"] is not None:
            spot = final * ((k + 0.5) / len(layers) - 0.5)
            marks.append((bracket(), spot, thick, layer["measure"]))

    def lamp(name, energy, color, tilt, turn, size=0.6, shadow=True):
        data = bpy.data.lights.new(name, "SUN")
        data.energy, data.color, data.angle, data.use_shadow = energy, color, math.radians(size), shadow
        obj = bpy.data.objects.new(name, data)
        obj.rotation_euler = (math.radians(tilt), 0, math.radians(turn))
        scene.collection.objects.link(obj)

    lamp("sun", 4.2, (1, 0.93, 0.84), 58, -38)
    lamp("back", 1.3, (0.75, 0.88, 1), -74, 24, 2)
    lamp("fill", 0.35, (0.5, 0.7, 1), 80, 20, 5, False)
    planet.stars(scene, 1.4)
    lower_horizon = planet.horizon_air(scene)
    planet.bloom(scene, 0.25, 1.1)

    cam = bpy.data.cameras.new("camera")
    cam.sensor_fit, cam.sensor_width, cam.lens = "HORIZONTAL", 36, params["lens_mm"]
    cam.clip_start, cam.clip_end = 0.05, 2000
    cam.dof.use_dof = True
    camera = bpy.data.objects.new("camera", cam)
    scene.collection.objects.link(camera)
    scene.camera = camera
    tall = max(layer["micrometres"] for layer in layers) / 100

    def update(frame, t):
        width = math.exp(float(ml.keyed(t, [(a, math.log(w * MM), params["dive"]) for a, w in params["width_mm"]])))
        distance = width * params["lens_mm"] / 36
        close = final / width
        pitch = math.radians(float(ml.keyed(t, params["pitch"])))
        inwards = width * float(ml.keyed(t, params["look_in"]))
        aside = width * float(ml.keyed(t, params["look_right"]))
        above = width * float(ml.keyed(t, params["look_up"]))
        target = Vector((aside, inwards, tall * 0.5 + above - (inwards**2 + aside**2) / (2 * radius)))
        sway = Vector(ml.noise3(t, seed, 0.3)) * distance * 0.012
        yaw = math.radians(5 * (float(ml.keyed(t, [(0, 1.0), (ctx["duration"], -1.0, "linear")]))))
        away = Vector((math.sin(yaw) * math.cos(pitch), -math.cos(yaw) * math.cos(pitch), math.sin(pitch)))
        planet.place_camera(camera, target + away * distance + sway, target, Vector((0, 0, 1)))
        eye = target + away * distance + Vector((0, 0, radius))
        lower_horizon(math.acos(min(1.0, radius / eye.length)))
        cam.dof.focus_distance = distance
        # Same softness on screen at every distance.
        cam.dof.aperture_fstop = 0.9 * distance * 0.001 * 36 / params["lens_mm"] * 40
        # From afar the patch of fibres would show as a square on the page.
        for obj in woven:
            obj.location.z = -0.16 * float(ml.keyed(close, [(0.06, 1.0), (0.35, 0.0)]))
        for mat in waters:
            mat.node_tree.nodes["phase"].outputs[0].default_value = t * 0.9
        for (line, low, high), spot, thick, start in marks:
            grown = float(ml.keyed(t, [(start, 0.0), (start + 0.35, 1.0, "out")]))
            wide, bar = 0.011 * final, 0.085 * final
            line.location, line.scale = (spot, -0.16, thick * grown / 2), (wide, wide, max(1e-4, thick * grown))
            low.location, high.location = (spot, -0.16, 0), (spot, -0.16, thick * grown)
            low.scale = high.scale = (bar * min(1.0, 3 * grown), wide, wide)
            for part in (line, low, high):
                part.hide_render = grown <= 0 or close < 0.3

    return update
