"""Thin layers on a cut block, true to scale. Parameters: kits/thin_layers.py.

One Blender unit is 0.1 mm. The cut is the plane y = 0 and the block runs back
from it, bending down with the radius of the ball it belongs to.
"""

import math

import bpy
import motionlib as ml
import numpy as np
import planet
from mathutils import Vector
from planet import rgb

MM = 10.0
BACK, SIDE = 130.0, 90.0
GAP = 0.34  # Bare rock between two layers, so that both edges are seen.


def spaced(near, far, count, power=2.6):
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

    swell = n.math("ADD", waves(1.3, 3.0), n.math("MULTIPLY", waves(6.0, 4.0), 0.35))
    bump = n.new("ShaderNodeBump")
    n.link(n.math("MULTIPLY", top, 0.5), bump.inputs["Strength"])
    n.link(0.12, bump.inputs["Distance"])
    n.link(swell, bump.inputs["Height"])
    depth = n.map(split.outputs[2], thick, 0.0, smooth=False)
    # Slanting light moves through the cut face; the top is deep blue with crests.
    slant = n.new("ShaderNodeCombineXYZ")
    n.link(n.math("ADD", split.outputs[0], n.math("MULTIPLY", split.outputs[2], 0.6)), slant.inputs[0])
    n.link(n.math("MULTIPLY", phase, 0.35), slant.inputs[1])
    rays = n.noise(slant.outputs[0], 5.0, 3, 0.5)
    shine = n.math("MULTIPLY", n.map(rays, 0.52, 0.74), n.math("SUBTRACT", 1.0, n.math("MULTIPLY", depth, 0.75)))
    face = n.ramp(depth, [(0, "#7fe6ee"), (0.16, "#2fb2d6"), (0.55, "#1273b4"), (1, "#0a3f7e")])
    face = n.mix(n.math("MULTIPLY", shine, 0.6), face, rgb("#a5f2f4"))
    sea = n.mix(n.map(swell, 0.6, 0.95), rgb("#073f74"), rgb("#1f90b8"))
    color = n.mix(top, face, sea)
    shader = n.new("ShaderNodeBsdfPrincipled")
    n.link(color, shader.inputs["Base Color"])
    n.link(0.16, shader.inputs["Roughness"])
    n.link(color, shader.inputs["Emission Color"])
    n.link(n.math("SUBTRACT", 0.62, n.math("MULTIPLY", top, 0.54)), shader.inputs["Emission Strength"])
    n.link(bump.outputs[0], shader.inputs["Normal"])
    n.link(shader.outputs[0], n.new("ShaderNodeOutputMaterial").inputs[0])
    return mat


def paper_material():
    """Pressed fibres: long streaks in two directions over a soft mottle."""
    mat, n = planet.material("paper")
    pos = n.new("ShaderNodeNewGeometry").outputs["Position"]

    def streaks(angle, seed):
        turn = n.new("ShaderNodeMapping")
        turn.inputs["Rotation"].default_value = (0, 0, angle)
        turn.inputs["Location"].default_value = (seed, seed * 2, 0)
        turn.inputs["Scale"].default_value = (0.35, 3.2, 3.2)
        n.link(pos, turn.inputs[0])
        return n.noise(turn.outputs[0], 1.5, 6, 0.6, 0.6)

    weave = n.math("MAXIMUM", streaks(0.5, 3.0), n.math("MAXIMUM", streaks(-0.9, 11.0), streaks(1.7, 23.0)))
    color = n.ramp(weave, [(0.44, "#d8d3c8"), (0.56, "#f3f0e9"), (0.7, "#ffffff")])
    # The cut edge is a dense felt: darker and layered along the sheet.
    normal, split = n.new("ShaderNodeSeparateXYZ"), n.new("ShaderNodeSeparateXYZ")
    n.link(n.new("ShaderNodeNewGeometry").outputs["True Normal"], normal.inputs[0])
    n.link(pos, split.inputs[0])
    squeeze = n.new("ShaderNodeMapping")
    squeeze.inputs["Scale"].default_value = (0.8, 1, 9)
    n.link(pos, squeeze.inputs[0])
    felt = n.noise(squeeze.outputs[0], 1.6, 9, 0.7, 0.8)
    edge = n.ramp(felt, [(0.34, "#6f685c"), (0.48, "#b3ab9b"), (0.62, "#e2dccf")])
    top = n.map(normal.outputs[2], 0.3, 0.8)
    color = n.mix(top, edge, color)
    weave = n.math("ADD", n.math("MULTIPLY", weave, top),
                   n.math("MULTIPLY", felt, n.math("SUBTRACT", 1.0, top)))
    bump = n.new("ShaderNodeBump")
    n.link(0.9, bump.inputs["Strength"])
    n.link(0.10, bump.inputs["Distance"])
    n.link(weave, bump.inputs["Height"])
    shader = n.new("ShaderNodeBsdfPrincipled")
    n.link(color, shader.inputs["Base Color"])
    n.link(0.95, shader.inputs["Roughness"])
    n.link(0.1, shader.inputs["Specular IOR Level"])
    n.link(color, shader.inputs["Emission Color"])
    n.link(n.math("MULTIPLY", top, 0.22), shader.inputs["Emission Strength"])
    n.link(bump.outputs[0], shader.inputs["Normal"])
    n.link(shader.outputs[0], n.new("ShaderNodeOutputMaterial").inputs[0])
    return mat


def fibres(left, right, thick, radius, seed, mat):
    """Loose wood fibres, 15-25 micrometres across, on the sheet and at its cut."""
    rng = np.random.default_rng(seed + 31)
    curve = bpy.data.curves.new("fibres", "CURVE")
    curve.dimensions = "3D"
    curve.bevel_depth, curve.bevel_resolution = 1.0, 2
    curve.use_fill_caps = True
    for k in range(260):
        cut = k < 120  # These end at the cut and stick out a little.
        x = rng.uniform(left + 0.05, min(right, left + 12))
        y = rng.uniform(-0.05, 0.03) if cut else rng.uniform(0.1, 14)
        z = rng.uniform(0.08, 0.95) * thick if cut else thick + rng.uniform(-0.04, 0.035)
        turn = rng.choice((0.0, math.pi)) + rng.normal(0, 0.22) if cut else rng.uniform(0, math.pi)
        reach = rng.uniform(0.4, 1.8) if cut else rng.uniform(2, 7)
        curl = rng.normal(0, 0.10 if cut else 0.05)
        points = []
        for s in np.linspace(0, 1, 14):
            a = turn + curl * 14 * s
            points.append((x, y, z + (0.02 * math.sin(5 * s + k) if not cut else 0.0)))
            x, y = x + math.cos(a) * reach / 14, y + math.sin(a) * reach / 14
        points = bend(np.clip(points, (left + 0.02, -0.2, -1), (right, BACK, 9)), radius)
        line = curve.splines.new("POLY")
        line.points.add(len(points) - 1)
        size = rng.uniform(0.012, 0.04) if cut else rng.uniform(0.03, 0.07)
        for point, place in zip(line.points, points):
            point.co, point.radius = (*place, 1), size
    curve.materials.append(mat)
    obj = bpy.data.objects.new("fibres", curve)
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

    # Rock: its top, and the cut face below.
    x = np.concatenate([-spaced(0, SIDE, 170)[::-1], spaced(0, SIDE, 170)[1:]])
    y = spaced(0, BACK, 220)
    grid = np.stack(np.meshgrid(x, y), -1)
    rough = sum(np.sin(grid @ rng.normal(0, f, 2) + rng.uniform(0, 6)) / f for f in (0.8, 1.7, 3.1, 6.0, 9.0))
    top = np.dstack([grid, 0.028 * rough - 0.05])
    ground = planet.grid_mesh("ground", bend(top, radius), {"uv": np.zeros((*rough.shape, 2))})
    rock = planet.cut_rock("rock", -0.3, -4.2)
    ground.data.materials.append(rock)
    down = np.linspace(0, 1, 60)[:, None] ** 1.5
    face = np.stack(np.broadcast_arrays(x[None, :], 0.0, top[:1, :, 2] * (1 - down) - 60 * down), -1)
    cut = planet.grid_mesh("cut", bend(face[::-1], radius), {"uv": np.zeros((*face.shape[:2], 2))})
    cut.data.materials.append(rock)

    # The boundaries between layers sit evenly across the final picture.
    inner = [final * (k / len(layers) - 0.5) for k in range(1, len(layers))]
    lefts = [-SIDE + 1] + [b + GAP / 2 for b in inner]
    rights = [b - GAP / 2 for b in inner] + [SIDE - 1]
    waters, marks = [], []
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
            height = np.full(len(across), thick)
        sheet(layer["kind"], across, y, height, radius, mat)
        if layer["kind"] == "paper":
            fibres(left, right, thick, radius, seed + k, mat)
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
    planet.horizon_air(scene)
    planet.bloom(scene, 0.25, 1.1)

    cam = bpy.data.cameras.new("camera")
    cam.sensor_fit, cam.sensor_width, cam.lens = "HORIZONTAL", 36, params["lens_mm"]
    cam.clip_start, cam.clip_end = 0.05, 2000
    cam.dof.use_dof = True
    camera = bpy.data.objects.new("camera", cam)
    scene.collection.objects.link(camera)
    scene.camera = camera
    pitch = math.radians(params["pitch"])
    tall = max(layer["micrometres"] for layer in layers) / 100

    def update(frame, t):
        width = math.exp(float(ml.keyed(t, [(a, math.log(w * MM), "out") for a, w in params["width_mm"]])))
        distance = width * params["lens_mm"] / 36
        close = final / width
        target = Vector((0, 0, tall * 0.5))
        sway = Vector(ml.noise3(t, seed, 0.3)) * distance * 0.012
        yaw = math.radians(5 * (float(ml.keyed(t, [(0, 1.0), (ctx["duration"], -1.0, "linear")]))))
        away = Vector((math.sin(yaw) * math.cos(pitch), -math.cos(yaw) * math.cos(pitch), math.sin(pitch)))
        planet.place_camera(camera, target + away * distance + sway, target, Vector((0, 0, 1)))
        cam.dof.focus_distance = distance
        # Same softness on screen at every distance.
        cam.dof.aperture_fstop = 0.9 * distance * 0.001 * 36 / params["lens_mm"] * 40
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
