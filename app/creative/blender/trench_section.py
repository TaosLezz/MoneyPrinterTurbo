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
FALL = 0.5  # Seconds in the air before the mountain touches the water.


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
    return block, span * reach * spacing / 1000


def massif(block, km, seed, around=900, rings=300):
    """The mountain as one closed body, in kilometres and metres.

    The top is the measured relief out to where it reaches sea level. Below that
    line a rough root closes it, so no cut edge shows while it falls.
    """
    size = len(km)
    angle = np.linspace(0, 2 * np.pi, around, endpoint=False)
    walk = np.linspace(0, 1, 600)[:, None]

    def sample(x, y):
        """Bilinear height at positions given in units of the block's half width."""
        i, j = (np.clip((v + 1) / 2 * (size - 1), 0, size - 1.001) for v in (y, x))
        a, b = i.astype(int), j.astype(int)
        u, v = i - a, j - b
        return ((block[a, b] * (1 - v) + block[a, b + 1] * v) * (1 - u)
                + (block[a + 1, b] * (1 - v) + block[a + 1, b + 1] * v) * u)

    along = sample(walk * np.cos(angle), walk * np.sin(angle))
    edge = 1 - np.argmax((along > 120)[::-1], 0) / (len(walk) - 1)
    soft = np.exp(-0.5 * (np.minimum(np.arange(around), around - np.arange(around)) / 7) ** 2)
    edge = np.fft.irfft(np.fft.rfft(edge) * np.fft.rfft(soft / soft.sum()), around)
    edge = np.minimum(edge, 0.97 / np.maximum(np.abs(np.sin(angle)), 0.5))
    rho = np.linspace(0, 1, rings)[:, None]
    x, y = rho * edge * np.cos(angle), rho * edge * np.sin(angle)
    top = np.maximum(sample(x, y), 0) * np.clip((1 - rho) * 9, 0, 1)
    back = rho[::-1][1:]
    lumps = fractal((rings, around), seed + 7, 2.3, 3)[1:] * np.clip(back * 2.5, 0, 1)
    root = -2900 * (1 - back**1.8) * (1 + 0.5 * lumps)
    under = np.stack([back * edge * np.cos(angle), back * edge * np.sin(angle)], -1)
    flat = np.concatenate([np.stack([x, y], -1), under])
    return flat * float(km[-1]), np.concatenate([top, root])


def underwater(n, color, scale):
    """Tints everything below the moving sea level; darker with depth."""
    level = n.value("level")
    position = n.new("ShaderNodeSeparateXYZ")
    n.link(n.new("ShaderNodeNewGeometry").outputs["Position"], position.inputs[0])
    km = n.math("SUBTRACT", n.math("DIVIDE", position.outputs[2], KM * scale), level)
    under = n.map(km, 0.02, -0.05)
    fade = n.map(km, 0, -11.5, smooth=False)
    tint = n.ramp(fade, [(0, "#a5f3f0"), (0.12, "#45c4dd"), (0.4, "#1f7cc0"),
                         (0.75, "#15519a"), (1, "#103d80")])
    wet = n.mix(1.0, color, tint, "MULTIPLY")
    wet = n.mix(n.math("MULTIPLY", fade, 0.45), wet, tint)
    return n.mix(under, color, wet), under, tint


def rock_material(scale):
    """Dry sea floor in the colours of the ``globe`` kit."""
    mat, n = planet.material("rock")
    pos = n.new("ShaderNodeNewGeometry")
    normal = n.new("ShaderNodeSeparateXYZ")
    n.link(pos.outputs["Normal"], normal.inputs[0])
    grain = n.noise(pos.outputs["Position"], 9, 10, 0.66)
    broad = n.noise(pos.outputs["Position"], 1.6, 6, 0.6)
    color = n.ramp(n.math("ADD", n.math("MULTIPLY", grain, 0.6), n.math("MULTIPLY", broad, 0.4)),
                   [(0.34, "#3b2d25"), (0.46, "#6f5a48"), (0.56, "#9a7f60"), (0.68, "#c3a67c")])
    color = n.mix(n.map(normal.outputs[2], 0.75, 0.35), color, rgb("#4a3a31"))
    color, under, tint = underwater(n, color, scale)
    bump = n.new("ShaderNodeBump")
    n.link(0.7, bump.inputs["Strength"])
    n.link(0.05, bump.inputs["Distance"])
    n.link(grain, bump.inputs["Height"])
    shader = n.new("ShaderNodeBsdfPrincipled")
    n.link(color, shader.inputs["Base Color"])
    n.link(0.9, shader.inputs["Roughness"])
    n.link(bump.outputs[0], shader.inputs["Normal"])
    n.link(tint, shader.inputs["Emission Color"])
    n.link(n.math("MULTIPLY", under, 0.05), shader.inputs["Emission Strength"])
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
    stone = n.ramp(grain, [(0.3, "#2a221e"), (0.5, "#62513f"), (0.7, "#977d60")])
    stone = n.mix(n.map(height, 0.3, -1.2), stone, rgb("#2b211b"))
    color = n.mix(snow, stone, rgb("#f3f7fb"))
    color, under, tint = underwater(n, color, scale)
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


def water_materials(scale, centre):
    """A tinted sheet at the cut and a rippled, foaming surface."""
    front, n = planet.material("water_front")
    front.surface_render_method = "BLENDED"
    split = n.new("ShaderNodeSeparateXYZ")
    n.link(n.new("ShaderNodeNewGeometry").outputs["Position"], split.inputs[0])
    km = n.math("SUBTRACT", n.math("DIVIDE", split.outputs[2], KM * scale), n.value("level"))
    fade = n.map(km, 0, -11, smooth=False)
    sheet = n.new("ShaderNodeEmission")
    n.link(n.ramp(fade, [(0, "#3fb6cf"), (0.25, "#15639c"), (0.7, "#0a2f62"),
                         (1, "#061c40")]), sheet.inputs[0])
    n.link(0.5, sheet.inputs[1])
    # A bright line of light where the cut meets the surface.
    n.link(n.map(km, -0.35, 0.0, 0.5, 1.5), sheet.inputs[1])
    clear = n.new("ShaderNodeBsdfTransparent")
    mix = n.new("ShaderNodeMixShader")
    n.link(n.math("MAXIMUM", n.map(fade, 0, 1, 0.16, 0.42, smooth=False),
                  n.map(km, -0.3, 0.0, 0.0, 0.8)), mix.inputs[0])
    n.link(clear.outputs[0], mix.inputs[1])
    n.link(sheet.outputs[0], mix.inputs[2])
    n.link(mix.outputs[0], n.new("ShaderNodeOutputMaterial").inputs[0])

    top, m = planet.material("water_top")
    top.surface_render_method = "BLENDED"
    phase, ring, foam, jet = (m.value(name) for name in ("phase", "ring", "foam", "jet"))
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
    place = m.new("ShaderNodeSeparateXYZ")
    m.link(coord, place.inputs[0])
    away = m.math("SQRT", m.math("ADD",
                                 m.math("POWER", m.math("ABSOLUTE", m.math("SUBTRACT", place.outputs[0], centre[0])), 2),
                                 m.math("POWER", m.math("ABSOLUTE", m.math("SUBTRACT", place.outputs[1], centre[1])), 2)))
    lace = m.noise(coord, 3.2, 9, 0.68, 0.7)
    front_edge = m.map(m.math("ABSOLUTE", m.math("SUBTRACT", away, ring)), 0.9, 0.0)
    inside = m.math("MULTIPLY", m.map(m.math("SUBTRACT", away, ring), 0.2, -0.4), 0.62)
    white = m.math("MULTIPLY", m.math("MAXIMUM", front_edge, inside), foam)
    white = m.math("ADD", white, m.math("MULTIPLY", m.map(away, 2.0, 0.6), jet))
    white = m.map(m.math("ADD", white, m.math("MULTIPLY", m.math("SUBTRACT", lace, 0.5), 1.5)), 0.42, 0.68)
    white = m.math("MULTIPLY", white, m.map(foam, 0.0, 0.1))
    skin = m.new("ShaderNodeBsdfPrincipled")
    m.link(m.mix(white, rgb("#0f5f86"), rgb("#eefaff")), skin.inputs["Base Color"])
    m.link(m.map(white, 0, 1, 0.14, 0.9), skin.inputs["Roughness"])
    m.link(m.map(white, 0, 1, 0.8, 1.0), skin.inputs["Alpha"])
    m.link(bump.outputs[0], skin.inputs["Normal"])
    m.link(skin.outputs[0], m.new("ShaderNodeOutputMaterial").inputs[0])

    wall, w = planet.material("water_back")
    position = w.new("ShaderNodeSeparateXYZ")
    w.link(w.new("ShaderNodeNewGeometry").outputs["Position"], position.inputs[0])
    deep = w.map(w.math("SUBTRACT", w.math("DIVIDE", position.outputs[2], KM * scale), w.value("level")),
                 0, -11, smooth=False)
    haze = w.new("ShaderNodeEmission")
    w.link(w.ramp(deep, [(0, "#2f9fc0"), (0.2, "#176a9c"), (0.6, "#0b3468"),
                         (1, "#051a3c")]), haze.inputs[0])
    w.link(0.7, haze.inputs[1])
    w.link(haze.outputs[0], w.new("ShaderNodeOutputMaterial").inputs[0])
    return front, top, wall


def flat_mesh(name, vertices, faces, mat):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], faces)
    mesh.materials.append(mat)
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def specks(name, count, color, strength):
    """Many objects that share one small sphere."""
    mat, n = planet.material(name)
    glow = n.new("ShaderNodeEmission")
    n.link(rgb(color), glow.inputs[0])
    n.link(strength, glow.inputs[1])
    n.link(glow.outputs[0], n.new("ShaderNodeOutputMaterial").inputs[0])
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=1)
    base = bpy.context.object
    mesh = base.data
    mesh.materials.append(mat)
    bpy.data.objects.remove(base)
    objects = []
    for _ in range(count):
        obj = bpy.data.objects.new(name, mesh)
        obj.visible_shadow = False
        bpy.context.scene.collection.objects.link(obj)
        objects.append(obj)
    return objects


def billows(name, count, color):
    """Soft clouds. Object colour alpha is the density of each one."""
    mat, n = planet.material(name)
    mat.surface_render_method = "BLENDED"
    mat.use_backface_culling = True
    geometry = n.new("ShaderNodeNewGeometry")
    facing = n.new("ShaderNodeVectorMath", operation="DOT_PRODUCT")
    n.link(geometry.outputs["Normal"], facing.inputs[0])
    n.link(geometry.outputs["Incoming"], facing.inputs[1])
    info = n.new("ShaderNodeObjectInfo")
    where = n.new("ShaderNodeVectorMath", operation="ADD")
    n.link(n.new("ShaderNodeTexCoord").outputs["Object"], where.inputs[0])
    n.link(info.outputs["Location"], where.inputs[1])
    curls = n.noise(where.outputs[0], 1.7, 7, 0.62, 0.5)
    alpha = n.math("MULTIPLY", n.map(facing.outputs["Value"], 0.12, 0.95), n.map(curls, 0.34, 0.66))
    alpha = n.math("MULTIPLY", alpha, info.outputs["Alpha"])
    body = n.new("ShaderNodeBsdfDiffuse")
    n.link(rgb(color), body.inputs[0])
    glow = n.new("ShaderNodeEmission")
    n.link(rgb(color), glow.inputs[0])
    n.link(0.35, glow.inputs[1])
    lit = n.new("ShaderNodeAddShader")
    n.link(body.outputs[0], lit.inputs[0])
    n.link(glow.outputs[0], lit.inputs[1])
    clear = n.new("ShaderNodeBsdfTransparent")
    mix = n.new("ShaderNodeMixShader")
    n.link(alpha, mix.inputs[0])
    n.link(clear.outputs[0], mix.inputs[1])
    n.link(lit.outputs[0], mix.inputs[2])
    n.link(mix.outputs[0], n.new("ShaderNodeOutputMaterial").inputs[0])
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=4, radius=1)
    base = bpy.context.object
    bpy.ops.object.shade_smooth()
    mesh = base.data
    mesh.materials.append(mat)
    bpy.data.objects.remove(base)
    objects = []
    for _ in range(count):
        obj = bpy.data.objects.new(name, mesh)
        obj.visible_shadow = False
        bpy.context.scene.collection.objects.link(obj)
        objects.append(obj)
    return objects


def gauge():
    """A line with two end bars that measures the water above the summit."""
    mat, n = planet.material("gauge")
    glow = n.new("ShaderNodeEmission")
    n.link(rgb("#ffd45c"), glow.inputs[0])
    n.link(1.0, glow.inputs[1])
    n.link(glow.outputs[0], n.new("ShaderNodeOutputMaterial").inputs[0])
    parts = []
    for _ in range(3):
        bpy.ops.mesh.primitive_cube_add(size=1)
        parts.append(bpy.context.object)
        parts[-1].data.materials.append(mat)
    return parts


def rebound(age):
    """Strength of the water column thrown up when the hole closes."""
    return math.exp(-(((age - 0.62) / 0.26) ** 2)) if age > 0 else 0.0


def swell(r, age):
    """Height of the surface at distance r, age seconds after the impact."""
    if age <= 0:
        return np.zeros_like(r)
    front = 3.4 * age + 1.6
    ring = 0.55 * math.exp(-age / 1.0) * np.exp(-((r - front) / 0.8) ** 2)
    trough = -0.30 * math.exp(-age / 0.8) * np.exp(-((r - front + 1.5) / 0.9) ** 2)
    hollow = -0.75 * math.exp(-age / 0.22) * min(1, age / 0.05)
    jet = 0.8 * rebound(age)
    return ring + trough + (hollow + jet) * np.exp(-((r / 1.25) ** 2))


def build(ctx):
    params = ctx["params"]
    scene = bpy.context.scene
    scale = params["vertical_scale"]
    unit = KM * scale / 1000
    rng = np.random.default_rng(ctx["seed"] + 9)
    ground, km_x, km_y = trench(np.load(ctx["assets"]["terrain_mariana"]), ctx["seed"])
    xyz = np.stack(np.broadcast_arrays(km_x[None, :] * KM, km_y[:, None] * KM,
                                       ground * unit), -1)
    uv = np.zeros((*ground.shape, 2), np.float32)
    rock = rock_material(scale)
    planet.grid_mesh("trench", xyz, {"uv": uv}).data.materials.append(rock)
    bottom = -60 * KM * scale
    line_x, line_z = xyz[0, :, 0], xyz[0, :, 2]
    count = len(line_x)
    down = np.linspace(0, 1, 90)[:, None] ** 1.4
    face = np.stack(np.broadcast_arrays(line_x[None, :], 0.0, line_z * (1 - down) + bottom * down), -1)
    low_floor = FLOOR_M * unit
    planet.grid_mesh("section", face[::-1], {"uv": np.zeros((*face.shape[:2], 2))}).data.materials.append(
        planet.cut_rock("section", low_floor * 0.8, low_floor * 1.9, 1.3))

    axis, reach = float(km_x[ground[0].argmin()]) * KM, EVEREST_REACH_KM * KM
    front, top, wall = water_materials(scale, (axis, reach))
    sheet = flat_mesh("water_front", [(x, -0.004, z) for x, z in zip(line_x, line_z)] * 2,
                      [(k, k + 1, k + count + 1, k + count) for k in range(count - 1)
                       if line_z[k] < 0], front)
    edge, far = 60.0, float(xyz[-1, 0, 1])
    # Fine around the mountain, coarse further out.
    across = np.concatenate([[-edge, -30], np.linspace(axis - 9, axis + 9, 260), [30, edge]])
    behind = np.linspace(0, far, 130)
    lake = np.stack(np.broadcast_arrays(across[None, :], behind[:, None], 0.0), -1).astype(np.float32)
    surface = planet.grid_mesh("water_top", lake, {"uv": np.zeros((*lake.shape[:2], 2))})
    surface.data.materials.append(top)
    from_impact = np.hypot(lake[..., 0] - axis, lake[..., 1] - reach)
    cut_impact = np.hypot(line_x - axis, reach)
    horizon = flat_mesh("water_far", [(-edge, far, 0), (edge, far, 0), (edge, 120, 0),
                                      (-edge, 120, 0)], [(0, 1, 2, 3)], top)
    backdrop = flat_mesh("water_back", [(-edge, far, bottom), (edge, far, bottom),
                                        (edge, far, -0.01), (-edge, far, -0.01)],
                         [(0, 1, 2, 3)], wall)

    flat, high_m = massif(*everest(np.load(ctx["assets"]["everest"]), ctx["seed"]), ctx["seed"])
    shape = np.dstack([flat[..., 0] * KM, flat[..., 1] * KM, high_m * unit])
    shape = np.concatenate([shape, shape[:, :1]], 1)[:, ::-1]
    mountain = planet.grid_mesh("everest", shape[::-1], {"uv": np.zeros((*shape.shape[:2], 2))})
    snow = snow_material(scale)
    mountain.data.materials.append(snow)

    def sun(name, energy, color, tilt, turn, size=0.8, shadow=True):
        data = bpy.data.lights.new(name, "SUN")
        data.energy, data.color, data.angle, data.use_shadow = energy, color, math.radians(size), shadow
        obj = bpy.data.objects.new(name, data)
        obj.rotation_euler = (math.radians(tilt), 0, math.radians(turn))
        scene.collection.objects.link(obj)

    sun("sun", 5.4, (1, 0.93, 0.84), 58, -58)
    sun("fill", 0.55, (0.45, 0.7, 1.0), 75, 35, 5, False)
    planet.stars(scene, 1.4)
    planet.horizon_air(scene, -0.09, 0.11, 0.8)
    planet.bloom(scene, 0.25, 1.1)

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

    # Bubbles: angle, ring, phase, size, speed, wobble.
    air = specks("bubble", 420, "#c9f4ff", 0.9)
    grains = np.stack([rng.uniform(math.pi, 2 * math.pi, 420), rng.uniform(0.1, 1.5, 420),
                       rng.uniform(0, 1, 420), rng.lognormal(-4.55, 0.55, 420),
                       rng.uniform(1.0, 2.2, 420), rng.uniform(0, 20, 420)], -1)
    # Splash: angle, start ring, outward speed, upward speed, size, delay.
    spray = specks("spray", 900, "#f2fbff", 0.95)
    drops = np.stack([rng.uniform(0, 2 * math.pi, 900), rng.uniform(0.9, 2.3, 900),
                      rng.uniform(0.3, 2.3, 900), 5.6 * rng.beta(2.2, 2.4, 900) + 0.6,
                      np.minimum(rng.lognormal(-4.35, 0.45, 900), 0.026), rng.uniform(0, 0.16, 900)], -1)
    mist = billows("mist", 26, "#f4fbff")
    puffs = np.stack([np.linspace(0, 2 * math.pi, 26, endpoint=False) + rng.normal(0, 0.1, 26),
                      rng.uniform(1.2, 2.3, 26), rng.uniform(0.35, 0.8, 26), rng.uniform(1.0, 2.6, 26)], -1)
    dust = billows("dust", 34, "#5d7480")
    clouds = np.stack([rng.uniform(math.pi * 0.95, math.pi * 2.05, 34), rng.uniform(0.6, 1.9, 34),
                       rng.uniform(0.35, 0.8, 34), rng.uniform(0.5, 1.4, 34), rng.uniform(0, 0.12, 34)], -1)
    materials = (rock, snow, front, wall)

    enter, slow = 7.5, 0.22  # Units per second at the surface; time to lose that speed.
    lost = slow * (1 - math.exp(-(stop - start) / slow))
    steady = max(0.0, (-rest - enter * lost) / max(0.05, stop - start - lost))
    if enter * lost > -rest:
        enter = -rest / lost
    ceiling = 6.5

    def base(t):
        """Falls out of the sky, is braked by the water, sinks, lands and settles."""
        if t < start:
            u = max(0.0, 1 - (start - t) / FALL)
            return ceiling * (1 - u * u)
        age = t - start
        if t < stop:
            return -(steady * age + (enter - steady) * slow * (1 - math.exp(-age / slow)))
        after = t - stop
        return rest + 0.13 * abs(math.sin(math.pi * after / 0.34)) * math.exp(-after / 0.16)

    def update(frame, t):
        level_km = float(ml.keyed(t, params["level"])) / 1000
        level = level_km * KM * scale
        for mat in materials:
            mat.node_tree.nodes["level"].outputs[0].default_value = level_km
        hit, landed = t - start, t - stop
        lake[..., 2] = level + swell(from_impact, hit)
        surface.data.vertices.foreach_set("co", lake.ravel())
        surface.data.update()
        rim = np.maximum(line_z, level + swell(cut_impact, hit))
        points = np.concatenate([np.stack([line_x, np.full(count, -0.004), z], -1) for z in (line_z, rim)])
        sheet.data.vertices.foreach_set("co", points.astype(np.float32).ravel())
        sheet.data.update()
        horizon.location.z = level
        backdrop.location.z = level
        knobs = top.node_tree.nodes
        knobs["phase"].outputs[0].default_value = t * 0.5
        knobs["ring"].outputs[0].default_value = 3.4 * max(0, hit) + 1.6
        knobs["jet"].outputs[0].default_value = 0.9 * rebound(hit - 0.08)
        knobs["foam"].outputs[0].default_value = 0.0 if hit <= 0 else min(1, hit / 0.06) * math.exp(-hit / 2.2)

        z = base(t)
        mountain.location = (axis, reach, z)
        mountain.hide_render = t < start - FALL
        for obj, (angle, ring, phase, size, speed, sway) in zip(air, grains):
            # Each bubble leaves the sinking flank on its own schedule and rises.
            period = 1.7
            born = math.floor((t - phase * period) / period) * period + phase * period
            age = t - born
            source = base(born) + EVEREST_M * unit * (1 - ring / 1.5) * 0.9
            height = source + speed * age
            shown = start < born < stop + 0.35 and height < level - 0.05
            wobble = 0.07 * math.sin(7 * age + sway)
            obj.location = (axis + ring * (1 + 0.3 * age) * math.cos(angle) + wobble,
                            max(0.03, reach + ring * math.sin(angle) * 1.2), height)
            obj.scale = [size * (1 + age * 0.6) if shown else 0.0] * 3
        for obj, (angle, ring, out, up, size, delay) in zip(spray, drops):
            age = hit - delay
            height = level + up * age - 0.5 * 7.2 * age * age
            away = ring + out * age
            shown = age > 0 and height > level - 0.05
            obj.location = (axis + away * math.cos(angle), max(0.03, reach + away * math.sin(angle)), height)
            stretch = 1 + 0.6 * abs(up - 7.2 * age)
            obj.scale = (size, size, size * stretch) if shown else (0, 0, 0)
        for obj, (angle, ring, size, up) in zip(mist, puffs):
            age = max(0.0, hit)
            away = ring + 1.5 * (1 - math.exp(-age * 1.6))
            grow = size * (0.5 + 1.2 * (1 - math.exp(-age * 2.4)))
            obj.location = (axis + away * math.cos(angle), max(grow * 0.6, reach + away * math.sin(angle)),
                            level + up * (1 - math.exp(-age * 2.4)) * 0.4)
            # Flat and short-lived: sea spray falls back, only smoke climbs.
            obj.scale = (max(grow, 1e-4), max(grow, 1e-4), max(grow * 0.55, 1e-4))
            obj.color = (1, 1, 1, 0.85 * min(1, age / 0.06) * math.exp(-age / 0.27))
            obj.hide_render = not 0 < hit < 1.5
        for obj, (angle, ring, size, up, delay) in zip(dust, clouds):
            age = max(0.0, landed - delay)
            away = ring + 1.5 * (1 - math.exp(-age * 1.5))
            grow = size * (0.35 + 0.75 * (1 - math.exp(-age * 1.8)))
            obj.location = (axis + away * math.cos(angle), max(grow * 0.5, reach + away * math.sin(angle)),
                            rest + 0.1 + 0.34 * away + 0.45 * up * (1 - math.exp(-age * 1.1)))
            obj.scale = [max(grow, 1e-4)] * 3
            obj.color = (1, 1, 1, 0.6 * min(1, age / 0.08) * math.exp(-age / 1.1))
            obj.hide_render = age <= 0
        if line:
            grown = ml.keyed(t, [(measure, 0.0), (measure + 0.8, 1.0, "out")])
            tip = summit + (level - summit) * grown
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
        horizon.hide_render = (target + away).z <= level
        jolt = ml.impact(t, start, 1.0, 0.3) + ml.impact(t, stop, 0.8, 0.25)
        shake = Vector(ml.noise3(t, ctx["seed"] + 3, 9)) * jolt * 0.05
        planet.place_camera(camera, target + away + shake, target + shake, Vector((0, 0, 1)))

    return update
