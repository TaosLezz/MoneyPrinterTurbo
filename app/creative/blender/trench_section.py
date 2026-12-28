"""Mariana Trench cutaway with Everest. Parameters: kits/trench_section.py.

One Blender unit is 10 km. Heights use the same exaggeration for the trench and
the mountain, so the two kilometres of water over the summit are to scale.
"""

import math

import bpy
import motionlib as ml
import numpy as np
import planet
from mathutils import Vector
from planet import rgb

FLOOR_M = -10_935
EVEREST_M = 8_849
EVEREST_REACH_KM = 24
KM = 0.1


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


def resample(z, rows, cols):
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


def trench(data, seed):
    """Metres on a grid across the trench: rows run back from the cut, x across."""
    z, lat = data["z"], data["lat"]
    i, j = np.unravel_index(z.argmin(), z.shape)
    # The trench axis runs roughly east-west here, so a north-south line cuts it.
    half, back = 90, 70
    block = z[i - half : i + half + 1, j : j + back].T.astype(float)
    block = resample(block, 420, 1000)
    detail = fractal(block.shape, seed, 1.9, 8)
    slope = np.hypot(*np.gradient(block))
    block += detail * (180 + 14 * slope)
    block += FLOOR_M - block[0].min()
    km_x = np.linspace(-half, half, block.shape[1]) * 1.852
    km_y = np.linspace(0, back, block.shape[0]) * 1.852 * math.cos(math.radians(lat[i]))
    return block, km_x, km_y


def everest(data, seed):
    """Real relief around the summit, lowered to sea level towards its rim.

    Everest stands on a five-kilometre plateau. The flanks keep their measured
    ridges while the ground under them falls away, so height is above sea level.
    """
    z, spacing = data["z"].astype(float), float(data["spacing"])
    reach = int(EVEREST_REACH_KM * 1000 / spacing)
    mid = z.shape[0] // 2
    block = z[mid - reach : mid + reach + 1, mid - reach : mid + reach + 1]
    span = np.linspace(-1, 1, block.shape[0])
    radius = np.hypot(*np.meshgrid(span, span))
    radius = radius * (1 + 0.22 * fractal(block.shape, seed + 5, 2.4, 2))
    freq = np.hypot(np.fft.fftfreq(len(span))[:, None], np.fft.rfftfreq(len(span))[None])
    blur = np.exp(-2 * (math.pi * freq * 3500 / spacing) ** 2)
    relief = block - np.fft.irfft2(np.fft.rfft2(block) * blur, block.shape)
    relief *= 0.62 * np.clip((1 - radius) * 2, 0, 1)
    block = np.clip(1 - radius, 0, 1) * (EVEREST_M - relief[reach, reach]) + relief
    block *= EVEREST_M / block.max()
    block -= 4000 * np.clip(radius - 0.94, 0, 1)
    return block, span * reach * spacing / 1000


def depth_tint(n, color, scale):
    """Everything under water turns blue and dark with depth."""
    position = n.new("ShaderNodeSeparateXYZ")
    n.link(n.new("ShaderNodeNewGeometry").outputs["Position"], position.inputs[0])
    km = n.math("DIVIDE", position.outputs[2], KM * scale)
    under = n.map(km, 0.02, -0.05)
    fade = n.map(km, 0, -11.5, smooth=False)
    tint = n.ramp(fade, [(0, "#a5f3f0"), (0.12, "#45c4dd"), (0.4, "#1f7cc0"),
                         (0.75, "#15519a"), (1, "#103d80")])
    wet = n.mix(1.0, color, tint, "MULTIPLY")
    wet = n.mix(n.math("MULTIPLY", fade, 0.45), wet, tint)
    return n.mix(under, color, wet), under, fade, tint


def rock_material(scale):
    mat, n = planet.material("rock")
    pos = n.new("ShaderNodeNewGeometry")
    xyz = n.new("ShaderNodeSeparateXYZ")
    n.link(pos.outputs["Position"], xyz.inputs[0])
    normal = n.new("ShaderNodeSeparateXYZ")
    n.link(pos.outputs["Normal"], normal.inputs[0])
    grain = n.noise(pos.outputs["Position"], 9, 9, 0.62)
    sediment = n.map(normal.outputs[2], 0.55, 0.92)
    color = n.mix(sediment, rgb("#5b4a40"), rgb("#b79c78"))
    color = n.mix(n.map(grain, 0.3, 0.7), color, rgb("#7d6552"), "OVERLAY")
    color, under, fade, tint = depth_tint(n, color, scale)
    bump = n.new("ShaderNodeBump")
    n.link(0.5, bump.inputs["Strength"])
    n.link(0.04, bump.inputs["Distance"])
    n.link(grain, bump.inputs["Height"])
    shader = n.new("ShaderNodeBsdfPrincipled")
    n.link(color, shader.inputs["Base Color"])
    n.link(0.9, shader.inputs["Roughness"])
    n.link(bump.outputs[0], shader.inputs["Normal"])
    n.link(tint, shader.inputs["Emission Color"])
    n.link(n.math("MULTIPLY", under, 0.05), shader.inputs["Emission Strength"])
    n.link(shader.outputs[0], n.new("ShaderNodeOutputMaterial").inputs[0])
    return mat


def section_material():
    """The cut face: layered crust, darker and warmer with depth."""
    mat, n = planet.material("section")
    pos = n.new("ShaderNodeNewGeometry").outputs["Position"]
    split = n.new("ShaderNodeSeparateXYZ")
    n.link(pos, split.inputs[0])
    warp = n.noise(pos, 0.9, 5)
    layer = n.math("ADD", split.outputs[2], n.math("MULTIPLY", warp, 1.1))
    bands = n.new("ShaderNodeCombineXYZ")
    n.link(n.math("MULTIPLY", layer, 5.0), bands.inputs[2])
    stripes = n.noise(bands.outputs[0], 1.6, 6, 0.7)
    color = n.ramp(stripes, [(0.3, "#22140f"), (0.42, "#4d2d1f"), (0.5, "#80523a"),
                             (0.58, "#452a1f"), (0.72, "#291a16")])
    color = n.mix(n.map(n.noise(pos, 14, 8), 0.35, 0.75), color, rgb("#8d6a52"), "SOFT_LIGHT")
    color = n.mix(n.map(split.outputs[2], -2.5, -8.0), color, rgb("#150d0d"))
    shader = n.new("ShaderNodeBsdfPrincipled")
    n.link(color, shader.inputs["Base Color"])
    n.link(0.95, shader.inputs["Roughness"])
    n.link(shader.outputs[0], n.new("ShaderNodeOutputMaterial").inputs[0])
    return mat


def snow_material(scale):
    mat, n = planet.material("everest")
    geometry = n.new("ShaderNodeNewGeometry")
    local = n.new("ShaderNodeTexCoord").outputs["Object"]
    split = n.new("ShaderNodeSeparateXYZ")
    n.link(local, split.inputs[0])
    normal = n.new("ShaderNodeSeparateXYZ")
    n.link(geometry.outputs["Normal"], normal.inputs[0])
    grain = n.noise(local, 7, 10, 0.65)
    height = n.math("DIVIDE", split.outputs[2], KM * scale)
    cover = n.math("ADD", n.map(height, 1.6, 6.4),
                   n.math("MULTIPLY", n.math("SUBTRACT", grain, 0.5), 2.2))
    flat = n.map(normal.outputs[2], 0.10, 0.34)
    snow = n.math("MULTIPLY", n.map(cover, 0.35, 0.6), flat)
    stone = n.ramp(grain, [(0.3, "#2e2a2b"), (0.5, "#5d544f"), (0.7, "#8a7d72")])
    color = n.mix(snow, stone, rgb("#f3f7fb"))
    color, under, fade, tint = depth_tint(n, color, scale)
    bump = n.new("ShaderNodeBump")
    n.link(0.45, bump.inputs["Strength"])
    n.link(0.03, bump.inputs["Distance"])
    n.link(grain, bump.inputs["Height"])
    shader = n.new("ShaderNodeBsdfPrincipled")
    n.link(color, shader.inputs["Base Color"])
    n.link(0.7, shader.inputs["Roughness"])
    n.link(bump.outputs[0], shader.inputs["Normal"])
    n.link(tint, shader.inputs["Emission Color"])
    n.link(n.math("MULTIPLY", under, 0.22), shader.inputs["Emission Strength"])
    n.link(shader.outputs[0], n.new("ShaderNodeOutputMaterial").inputs[0])
    return mat


def water_materials(scale):
    """A tinted sheet at the cut and a rippled surface seen from the side."""
    front, n = planet.material("water_front")
    front.surface_render_method = "BLENDED"
    split = n.new("ShaderNodeSeparateXYZ")
    pos = n.new("ShaderNodeNewGeometry").outputs["Position"]
    n.link(pos, split.inputs[0])
    fade = n.map(n.math("DIVIDE", split.outputs[2], KM * scale), 0, -11, smooth=False)
    sheet = n.new("ShaderNodeEmission")
    n.link(n.ramp(fade, [(0, "#3fb6cf"), (0.25, "#15639c"), (0.7, "#0a2f62"),
                         (1, "#061c40")]), sheet.inputs[0])
    n.link(0.55, sheet.inputs[1])
    clear = n.new("ShaderNodeBsdfTransparent")
    mix = n.new("ShaderNodeMixShader")
    n.link(n.map(fade, 0, 1, 0.16, 0.42, smooth=False), mix.inputs[0])
    n.link(clear.outputs[0], mix.inputs[1])
    n.link(sheet.outputs[0], mix.inputs[2])
    n.link(mix.outputs[0], n.new("ShaderNodeOutputMaterial").inputs[0])

    top, m = planet.material("water_top")
    top.surface_render_method = "BLENDED"
    phase = m.value("phase")
    coord = m.new("ShaderNodeNewGeometry").outputs["Position"]
    wave = m.new("ShaderNodeTexNoise", noise_dimensions="4D")
    m.link(coord, wave.inputs["Vector"])
    m.link(phase, wave.inputs["W"])
    m.link(5.0, wave.inputs["Scale"])
    m.link(6.0, wave.inputs["Detail"])
    bump = m.new("ShaderNodeBump")
    m.link(0.35, bump.inputs["Strength"])
    m.link(0.03, bump.inputs["Distance"])
    m.link(wave.outputs[0], bump.inputs["Height"])
    skin = m.new("ShaderNodeBsdfPrincipled")
    m.link(rgb("#1c7f9f"), skin.inputs["Base Color"])
    m.link(0.12, skin.inputs["Roughness"])
    m.link(0.72, skin.inputs["Alpha"])
    m.link(bump.outputs[0], skin.inputs["Normal"])
    m.link(skin.outputs[0], m.new("ShaderNodeOutputMaterial").inputs[0])

    wall, w = planet.material("water_back")
    position = w.new("ShaderNodeSeparateXYZ")
    w.link(w.new("ShaderNodeNewGeometry").outputs["Position"], position.inputs[0])
    deep = w.map(w.math("DIVIDE", position.outputs[2], KM * scale), 0, -11, smooth=False)
    haze = w.new("ShaderNodeEmission")
    w.link(w.ramp(deep, [(0, "#4fc3d6"), (0.2, "#1f7fb0"), (0.6, "#0e3f7a"),
                         (1, "#07214a")]), haze.inputs[0])
    w.link(0.8, haze.inputs[1])
    w.link(haze.outputs[0], w.new("ShaderNodeOutputMaterial").inputs[0])
    return front, top, wall


def flat_mesh(name, vertices, faces, mat):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], faces)
    mesh.materials.append(mat)
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def bubbles(seed, count=260):
    """Constant data for each bubble: angle, radius, start delay, size, speed."""
    rng = np.random.default_rng(seed + 9)
    mat, n = planet.material("bubble")
    glow = n.new("ShaderNodeEmission")
    n.link(rgb("#c9f4ff"), glow.inputs[0])
    n.link(0.9, glow.inputs[1])
    n.link(glow.outputs[0], n.new("ShaderNodeOutputMaterial").inputs[0])
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=1)
    base = bpy.context.object
    mesh = base.data
    mesh.materials.append(mat)
    bpy.data.objects.remove(base)
    objects = []
    for _ in range(count):
        obj = bpy.data.objects.new("bubble", mesh)
        bpy.context.scene.collection.objects.link(obj)
        objects.append(obj)
    data = np.stack([rng.uniform(math.pi, 2 * math.pi, count), rng.uniform(0.1, 1.3, count),
                     rng.uniform(0, 1, count), rng.lognormal(-5.0, 0.45, count),
                     rng.uniform(0.7, 1.5, count), rng.uniform(0, 1, count)], -1)
    return objects, data


def gauge():
    """A line with two end bars that measures the water above the summit."""
    mat, n = planet.material("gauge")
    glow = n.new("ShaderNodeEmission")
    n.link(rgb("#ffd45c"), glow.inputs[0])
    n.link(1.2, glow.inputs[1])
    n.link(glow.outputs[0], n.new("ShaderNodeOutputMaterial").inputs[0])
    parts = []
    for _ in range(3):
        bpy.ops.mesh.primitive_cube_add(size=1)
        parts.append(bpy.context.object)
        parts[-1].data.materials.append(mat)
    return parts


def build(ctx):
    params = ctx["params"]
    scene = bpy.context.scene
    scale = params["vertical_scale"]
    unit = KM * scale / 1000
    ground, km_x, km_y = trench(np.load(ctx["assets"]["terrain_mariana"]), ctx["seed"])
    xyz = np.stack(np.broadcast_arrays(km_x[None, :] * KM, km_y[:, None] * KM,
                                       ground * unit), -1)
    uv = np.zeros((*ground.shape, 2), np.float32)
    planet.grid_mesh("trench", xyz, {"uv": uv}).data.materials.append(rock_material(scale))
    bottom = -60 * KM * scale
    profile = [(float(x), 0.0, float(z)) for x, _, z in xyz[0]]
    count = len(profile)
    flat_mesh("section", profile + [(x, 0.0, bottom) for x, _, _ in profile],
              [(k, k + count, k + count + 1, k + 1) for k in range(count - 1)],
              section_material())
    front, top, wall = water_materials(scale)
    flat_mesh("water_front", [(x, -0.004, z) for x, _, z in profile]
              + [(x, -0.004, 0.0) for x, _, _ in profile],
              [(k, k + 1, k + count + 1, k + count) for k in range(count - 1)
               if profile[k][2] < 0], front)
    edge, far = 60.0, float(xyz[-1, 0, 1])
    flat_mesh("water_top", [(-edge, 0, 0), (edge, 0, 0), (edge, far, 0), (-edge, far, 0)],
              [(0, 1, 2, 3)], top)
    # Open sea to the horizon, only seen while the camera is above the surface.
    horizon = flat_mesh("water_far", [(-edge, far, 0), (edge, far, 0), (edge, 120, 0),
                                      (-edge, 120, 0)], [(0, 1, 2, 3)], top)
    flat_mesh("water_back", [(-edge, far, bottom), (edge, far, bottom),
                             (edge, far, -0.01), (-edge, far, -0.01)],
              [(0, 1, 2, 3)], wall)

    block, km = everest(np.load(ctx["assets"]["everest"]), ctx["seed"])
    axis = float(km_x[ground[0].argmin()]) * KM
    shape = np.stack(np.broadcast_arrays(km[None, :] * KM, km[:, None] * KM,
                                         block * unit), -1)
    solid = np.maximum.reduce([block[:-1, :-1], block[1:, :-1], block[:-1, 1:],
                               block[1:, 1:]]) > 0
    mountain = planet.grid_mesh("everest", shape, {"uv": np.zeros((*block.shape, 2))},
                                keep=solid)
    mountain.data.materials.append(snow_material(scale))
    reach = EVEREST_REACH_KM * KM

    sun = bpy.data.lights.new("sun", "SUN")
    sun.energy, sun.angle, sun.color = 5.0, math.radians(1.0), (1, 0.9, 0.78)
    key = bpy.data.objects.new("sun", sun)
    key.rotation_euler = (math.radians(52), math.radians(0), math.radians(-52))
    scene.collection.objects.link(key)
    fill = bpy.data.lights.new("fill", "SUN")
    fill.energy, fill.color = 0.9, (0.45, 0.7, 1.0)
    fill.use_shadow = False
    cool = bpy.data.objects.new("fill", fill)
    cool.rotation_euler = (math.radians(75), 0, math.radians(35))
    scene.collection.objects.link(cool)
    n = planet.Nodes(scene.world.node_tree)
    split = n.new("ShaderNodeSeparateXYZ")
    n.link(n.new("ShaderNodeTexCoord").outputs["Generated"], split.inputs[0])
    back = n.new("ShaderNodeBackground")
    n.link(n.ramp(n.map(split.outputs[2], -0.02, 0.5, smooth=False),
                  [(0, "#e9f6f7"), (0.14, "#b4e0ee"), (0.45, "#4fa9da"), (1, "#1463a8")]),
           back.inputs[0])
    n.link(1.0, back.inputs[1])
    n.link(back.outputs[0], n.new("ShaderNodeOutputWorld").inputs[0])
    planet.bloom(scene, 0.25, 1.1)

    foam, grains = bubbles(ctx["seed"])
    cam = bpy.data.cameras.new("camera")
    cam.sensor_fit, cam.sensor_width, cam.lens = "HORIZONTAL", 36, params["lens_mm"]
    cam.clip_start, cam.clip_end = 0.01, 200
    camera = bpy.data.objects.new("camera", cam)
    scene.collection.objects.link(camera)
    scene.camera = camera
    start, stop = params["sink"]
    rest = FLOOR_M * unit
    summit = rest + EVEREST_M * unit
    measure = params["measure"]
    line, low, high = gauge() if measure is not None else (None, None, None)

    def base(t):
        """Slow to enter the water, sinks, settles into the floor sediment."""
        return ml.keyed(t, [(start, 0.03), (stop, rest, "in_out")])

    def update(frame, t):
        z = base(t)
        jolt = ml.impact(t, stop - 0.12, 1.0, 0.25) if t > stop - 0.4 else 0.0
        mountain.location = (axis, reach, z)
        top.node_tree.nodes["phase"].outputs[0].default_value = t * 0.5
        for obj, (angle, ring, delay, size, speed, phase) in zip(foam, grains):
            # Each bubble leaves the sinking flank on its own schedule and rises.
            period = 2.2
            born = math.floor((t - phase * period) / period) * period + phase * period
            age = t - born
            source = base(born) + EVEREST_M * unit * (1 - ring / 1.15) * 0.9
            height = source + 0.9 * speed * age
            visible = born > start - 0.1 and born < stop + 0.3 and height < -0.02
            wobble = 0.05 * math.sin(7 * age + delay * 20)
            obj.location = (axis + ring * math.cos(angle) + wobble,
                            max(0.02, reach + ring * math.sin(angle)), height)
            obj.scale = [size * (1 + age * 0.5) if visible else 0.0] * 3
        if line:
            grown = ml.keyed(t, [(measure, 0.0), (measure + 0.8, 1.0, "out")])
            tip = summit * (1 - grown)
            thick = 0.26 * KM
            line.location = (axis, reach, (summit + tip) / 2)
            line.scale = (thick, thick, max(1e-4, tip - summit))
            low.location, high.location = (axis, reach, summit), (axis, reach, tip)
            low.scale = high.scale = (2.4 * KM * min(1.0, 4 * grown), thick, thick)
            for part in (line, low, high):
                part.hide_render = grown <= 0
        eye = ml.spline(t, [(e["t"], (e["x"], e["z"], e["distance"], e["side"], e["lift"]))
                            for e in params["eyes"]]) if len(params["eyes"]) > 1 else [
                                params["eyes"][0][k] for k in
                                ("x", "z", "distance", "side", "lift")]
        x, depth, distance, side, lift = (float(v) for v in eye)
        target = Vector((axis + x * KM, 0.3, depth * KM * scale))
        away = Vector((side * KM, -distance * KM, lift * KM))
        horizon.hide_render = (target + away).z <= 0
        shake = Vector(ml.noise3(t, ctx["seed"] + 3, 9)) * jolt * 0.03
        planet.place_camera(camera, target + away + shake, target + shake, Vector((0, 0, 1)))

    return update
