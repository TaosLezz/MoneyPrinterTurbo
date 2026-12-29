"""Mariana Trench cutaway with Everest. Parameters: kits/trench_section.py.

One Blender unit is 10 km. Heights use the same exaggeration for the trench and
the mountain, so the two kilometres of water over the summit are to scale. The
mountain is drawn wider than it is (EVEREST_WIDER): with heights stretched four
times its real footprint would leave a needle instead of the pyramid people know.
"""

import math

import bpy
import motionlib as ml
import numpy as np
import planet
from mathutils import Vector
from planet import enlarge, fractal, rgb

FLOOR_M = -10_935
EVEREST_M = 8_849
EVEREST_REACH_KM = 24  # On screen, after widening.
EVEREST_WIDER = 2.2
KM = 0.1
GRAVITY = 7.2  # Of the splash, in units per second squared: slow enough to look huge.
FALL = 0.5  # Seconds in the air before the mountain touches the water.


def trench(data, seed):
    """Metres on a grid across the trench: rows run back from the cut, x across."""
    z, lat = data["z"], data["lat"]
    i, j = np.unravel_index(z.argmin(), z.shape)
    # The trench axis runs roughly east-west here, so a north-south line cuts it.
    half, back = 90, 70
    block = z[i - half : i + half + 1, j : j + back].T.astype(float)
    block = enlarge(block, 420, 1000)
    detail = fractal(block.shape, seed, 1.9, 8)
    slope = np.hypot(*np.gradient(block))
    block += detail * (180 + 14 * slope)
    block += FLOOR_M - block[0].min()
    km_x = np.linspace(-half, half, block.shape[1]) * 1.852
    km_y = np.linspace(0, back, block.shape[0]) * 1.852 * math.cos(math.radians(lat[i]))
    return block, km_x, km_y


def everest(data, seed):
    """The measured massif, lowered to sea level towards its rim.

    Everest stands on a five-kilometre plateau with Lhotse and Nuptse beside it.
    Peaks, ridges and valleys stay as measured while the ground under them falls
    away, so height is above sea level.
    """
    z, spacing = data["z"].astype(float), float(data["spacing"])
    freq = np.hypot(np.fft.fftfreq(z.shape[0])[:, None], np.fft.rfftfreq(z.shape[1])[None])

    def blur(metres):
        return np.fft.irfft2(np.fft.rfft2(z) * np.exp(-2 * (math.pi * freq * metres / spacing) ** 2), z.shape)

    ground, z = blur(3000), 0.5 * z + 0.5 * blur(160)
    reach = int(EVEREST_REACH_KM * 1000 / EVEREST_WIDER / spacing)
    mid = z.shape[0] // 2
    window = slice(mid - reach, mid + reach + 1)
    ground, relief = ground[window, window], (z - ground)[window, window]
    km = np.linspace(-1, 1, len(relief)) * EVEREST_REACH_KM
    away = np.hypot(*np.meshgrid(km, km)) * (1 + 0.2 * fractal(relief.shape, seed + 5, 2.4, 2))
    # Even slopes from the summit to the rim: a broad pyramid.
    left = np.clip(1 - away / (0.94 * EVEREST_REACH_KM), 0, 1)
    block = ground * left + relief * left**0.4
    block *= EVEREST_M / block[reach, reach]
    return np.rot90(np.minimum(block, EVEREST_M), 3), km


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
    # Broken rock: blocks and gullies push the surface in and out as well as down.
    blocks, gullies = (np.abs(f) / np.percentile(np.abs(f), 97) for f in (
        fractal((rings, around), seed + 7, 2.6, 3)[1:], fractal((rings, around), seed + 8, 2.4, 9)[1:]))
    rough = 1.15 - 0.6 * blocks - 0.3 * gullies * np.clip(2 * back, 0, 1)
    # A slab torn off the crust: a rugged but level underside with steep edges.
    root = -2100 * np.clip((1 - back) * 5, 0, 1) ** 0.7 * (0.5 + 0.55 * rough)
    wide = back * edge * (1 + (0.32 * (rough - 0.8)) * np.clip((1 - back) * 9, 0, 1))
    under = np.stack([wide * np.cos(angle), wide * np.sin(angle)], -1)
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


def plates(line_km, floor_km, axis):
    """Top of the plate that dives under the other one, along the cut, in km.

    Left of the axis it is the sea floor itself; beyond it, a slab that steepens.
    """
    smooth = np.exp(-0.5 * (np.linspace(-3, 3, 61)) ** 2)
    padded = np.pad(floor_km, 30, mode="edge")
    top = np.convolve(padded, smooth / smooth.sum(), "valid")
    k = int(np.argmin(np.abs(line_km - axis)))
    run = line_km[k:] - axis
    dip = np.radians(7 + 0.55 * np.minimum(run, 60))
    fall = np.concatenate([[0], np.cumsum(np.tan(dip[1:]) * np.diff(run))])
    top[k:] = top[k] - fall
    return top


def strata_material(dark_from, dark_to):
    """The cut through both plates: beds that follow them and a dark fault between.

    The uv map ``beds`` holds the kilometres below the sea floor and below the top
    of the diving plate. A schematic of the layers, not a survey.
    """
    mat, n = planet.material("section")
    pos = n.new("ShaderNodeNewGeometry").outputs["Position"]
    split = n.new("ShaderNodeSeparateXYZ")
    n.link(pos, split.inputs[0])
    uv = n.new("ShaderNodeSeparateXYZ")
    n.link(n.new("ShaderNodeUVMap", uv_map="beds").outputs[0], uv.inputs[0])
    broad, fine = n.noise(pos, 0.9, 6, 0.6), n.noise(pos, 9.0, 10, 0.7)
    wave = n.math("MULTIPLY", n.math("SUBTRACT", broad, 0.5), 2.2)
    wave = n.math("ADD", wave, n.math("MULTIPLY", n.math("SUBTRACT", fine, 0.5), 0.35))

    def beds(depth, stops):
        depth = n.math("ADD", depth, wave)
        along = n.new("ShaderNodeCombineXYZ")
        n.link(n.math("MULTIPLY", split.outputs[0], 0.5), along.inputs[0])
        n.link(n.math("MULTIPLY", depth, 1.9), along.inputs[2])
        lines = n.noise(along.outputs[0], 1.0, 7, 0.68)
        color = n.ramp(n.math("DIVIDE", depth, 16.0), stops)
        shade = n.ramp(lines, [(0.34, "#5f5a55"), (0.47, "#a8a29a"), (0.55, "#e4ded4"), (0.68, "#ffffff")])
        return n.mix(0.85, color, shade, "MULTIPLY"), lines

    upper, a = beds(uv.outputs[0], [(0.0, "#c9a574"), (0.07, "#8e6a48"), (0.2, "#a5754b"),
                                    (0.36, "#6d4c37"), (0.6, "#4a3429"), (1.0, "#2f2320")])
    diving, b = beds(uv.outputs[1], [(0.0, "#e0cda6"), (0.05, "#cdb58a"), (0.075, "#4b4a4f"),
                                     (0.17, "#5d5a5b"), (0.2, "#8b7f73"), (0.42, "#6f665f"),
                                     (0.47, "#4a5240"), (1.0, "#2c3328")])
    apart = n.math("ADD", uv.outputs[1], n.math("MULTIPLY", n.math("SUBTRACT", fine, 0.5), 0.5))
    side = n.map(apart, -0.06, 0.06)
    color = n.mix(side, upper, diving)
    lines = n.math("ADD", n.math("MULTIPLY", a, n.math("SUBTRACT", 1.0, side)), n.math("MULTIPLY", b, side))
    # The fault is visible only where two plates touch.
    both = n.map(n.math("SUBTRACT", uv.outputs[0], uv.outputs[1]), 0.15, 0.8)
    crack = n.math("MULTIPLY", n.map(n.math("ABSOLUTE", apart), 0.42, 0.1), both)
    color = n.mix(n.math("MULTIPLY", crack, 0.85), color, rgb("#120c0a"))
    color = n.mix(n.map(fine, 0.35, 0.7, 0.32, 0.0), color, rgb("#1d1512"))
    color = n.mix(n.map(split.outputs[2], dark_from, dark_to), color, rgb("#050404"))
    bump = n.new("ShaderNodeBump")
    n.link(0.9, bump.inputs["Strength"])
    n.link(0.09, bump.inputs["Distance"])
    n.link(n.math("ADD", n.math("MULTIPLY", lines, 0.8), n.math("MULTIPLY", fine, 0.4)), bump.inputs["Height"])
    shader = n.new("ShaderNodeBsdfPrincipled")
    n.link(color, shader.inputs["Base Color"])
    n.link(0.92, shader.inputs["Roughness"])
    n.link(n.map(split.outputs[2], dark_from, dark_to, 0.25, 0.0), shader.inputs["Specular IOR Level"])
    n.link(bump.outputs[0], shader.inputs["Normal"])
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
    # Ribs of bare rock run down the steep faces, as on the real north face.
    drawn = n.new("ShaderNodeVectorMath", operation="MULTIPLY")
    n.link(local, drawn.inputs[0])
    drawn.inputs[1].default_value = (1, 1, 0.22)
    ribs = n.math("MULTIPLY", n.map(n.noise(drawn.outputs[0], 5.5, 9, 0.68), 0.50, 0.60),
                  n.map(normal.outputs[2], 0.42, 0.16))
    snow = n.math("MULTIPLY", snow, n.math("SUBTRACT", 1.0, n.math("MULTIPLY", ribs, 0.85)))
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
    rise = n.new("ShaderNodeAttribute", attribute_name="rise").outputs["Fac"]
    km = n.math("SUBTRACT", n.math("DIVIDE", n.math("SUBTRACT", split.outputs[2], rise), KM * scale),
                n.value("level"))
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
    white = m.math("ADD", white, m.math("MULTIPLY", m.map(away, 2.4, 0.4), jet))
    white = m.map(m.math("ADD", white, m.math("MULTIPLY", m.math("SUBTRACT", lace, 0.5), 1.5)), 0.36, 0.86)
    white = m.math("MULTIPLY", white, m.map(foam, 0.0, 0.1))
    skin = m.new("ShaderNodeBsdfPrincipled")
    m.link(m.mix(white, rgb("#0f5f86"), rgb("#d9f0f6")), skin.inputs["Base Color"])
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


class Crown:
    """The sheet of water thrown up around the impact.

    Every row left the surface at its own moment and flies freely since, so the
    sheet rises, leans out, thins and falls back without any scripted pose.
    """

    ROWS, AROUND, LASTS = 46, 720, 0.55

    def __init__(self, centre, ring, up, seed):
        self.centre, self.up = centre, up
        turn = np.linspace(0, 2 * np.pi, self.AROUND + 1)
        self.cos, self.sin = np.cos(turn), np.sin(turn)
        self.left = np.linspace(0, 1, self.ROWS)[:, None] ** 1.3 * self.LASTS
        jets, tongues, broad = (fractal((4, self.AROUND), seed + k, rough, low)[0]
                                for k, rough, low in ((0, 1.6, 9), (1, 1.8, 5), (2, 2.0, 2)))
        power = (0.62 + 0.16 * np.abs(jets) / np.abs(jets).max() + 0.34 * np.abs(tongues) / np.abs(tongues).max()
                 + 0.22 * broad / np.abs(broad).max())
        self.power = np.append(power, power[0])[None]
        ragged = np.append(tongues, tongues[0]) / np.abs(tongues).max()
        self.ring = ring + 0.28 * ragged[None]
        uv = np.stack(np.broadcast_arrays(turn[None] / (2 * np.pi), self.left / self.LASTS), -1)
        self.co = np.zeros((self.ROWS, self.AROUND + 1, 3), np.float32)
        self.obj = planet.grid_mesh("crown", self.co, {"flow": uv})
        self.obj.data.materials.append(self.material())
        self.obj.visible_shadow = False

    @staticmethod
    def material():
        mat, n = planet.material("crown")
        mat.surface_render_method = "BLENDED"
        age = n.value("age")
        uv = n.new("ShaderNodeSeparateXYZ")
        n.link(n.new("ShaderNodeUVMap", uv_map="flow").outputs[0], uv.inputs[0])
        turn = n.math("MULTIPLY", uv.outputs[0], 2 * math.pi)

        def flow(around, along, detail):
            """Noise that runs round the ring without a seam and rides on the water."""
            at = n.new("ShaderNodeCombineXYZ")
            n.link(n.math("MULTIPLY", n.math("COSINE", turn), around), at.inputs[0])
            n.link(n.math("MULTIPLY", n.math("SINE", turn), around), at.inputs[1])
            n.link(n.math("MULTIPLY", uv.outputs[1], along), at.inputs[2])
            return n.noise(at.outputs[0], 1.0, detail, 0.66, 0.4)

        threads, lumps = flow(20, 3.4, 9), flow(7, 3.6, 6)
        body = n.math("ADD", n.math("MULTIPLY", threads, 0.45), n.math("MULTIPLY", lumps, 0.55))
        # It starts as a closed sheet and tears from the top as it stretches.
        torn = n.math("ADD", n.map(age, 0.05, 1.0, 0.30, 0.60, smooth=False),
                      n.map(uv.outputs[1], 0.0, 0.5, 0.10, 0.0))
        alpha = n.map(body, torn, n.math("ADD", torn, 0.30))
        # The upper hem frays into spray.
        alpha = n.math("MULTIPLY", alpha, n.map(uv.outputs[1], 0.0, 0.22))
        alpha = n.math("MULTIPLY", alpha, n.map(age, 1.25, 0.7))
        place = n.new("ShaderNodeSeparateXYZ")
        n.link(n.new("ShaderNodeNewGeometry").outputs["Position"], place.inputs[0])
        alpha = n.math("MULTIPLY", alpha, n.map(place.outputs[1], 0.0, 0.25))
        # No hem: the foot of the sheet melts into the foam it rises from.
        geometry = n.new("ShaderNodeNewGeometry")
        facing = n.new("ShaderNodeVectorMath", operation="DOT_PRODUCT")
        n.link(geometry.outputs["Normal"], facing.inputs[0])
        n.link(geometry.outputs["Incoming"], facing.inputs[1])
        # Seen edge-on the sheet would stack up into a hard wall.
        alpha = n.math("MULTIPLY", alpha, n.map(n.math("ABSOLUTE", facing.outputs["Value"]), 0.05, 0.6))
        foot = n.math("SUBTRACT", place.outputs[2], n.value("sea"))
        alpha = n.math("MULTIPLY", alpha, n.map(foot, 0.0, 0.32))
        color = n.ramp(body, [(0.38, "#5fb4cc"), (0.52, "#bfe4ee"), (0.66, "#ffffff")])
        shader = n.new("ShaderNodeBsdfPrincipled")
        n.link(color, shader.inputs["Base Color"])
        n.link(0.55, shader.inputs["Roughness"])
        n.link(color, shader.inputs["Emission Color"])
        n.link(0.28, shader.inputs["Emission Strength"])
        n.link(n.math("MULTIPLY", alpha, 0.94), shader.inputs["Alpha"])
        n.link(shader.outputs[0], n.new("ShaderNodeOutputMaterial").inputs[0])
        return mat

    def pose(self, age, level):
        self.obj.hide_render = not 0 < age < 1.3
        if self.obj.hide_render:
            return
        left = np.minimum(self.left, age)
        flight = age - left
        rise = self.up * (1 - 0.75 * left / self.LASTS) * self.power
        height = rise * flight - 0.5 * GRAVITY * flight**2
        out = self.ring + 2.2 * left + (1.1 + 1.5 * self.power) * flight
        self.co[..., 0] = self.centre[0] + out * self.cos
        self.co[..., 1] = self.centre[1] + out * self.sin
        self.co[..., 2] = level + np.maximum(height, -0.04)
        mesh = self.obj.data
        mesh.vertices.foreach_set("co", self.co.ravel())
        mesh.update()
        knobs = mesh.materials[0].node_tree.nodes
        knobs["age"].outputs[0].default_value = age
        knobs["sea"].outputs[0].default_value = level


class Drops:
    """Thousands of drops in one mesh, each a sliver along its own path."""

    def __init__(self, centre, ring, up, count, rng):
        self.centre, self.count = centre, count
        angle = rng.uniform(0, 2 * np.pi, count)
        self.around = np.stack([np.cos(angle), np.sin(angle), np.zeros(count)], -1)
        self.ring = ring + rng.uniform(-0.1, 0.5, count)
        self.out = 0.4 + 1.5 * rng.beta(1.6, 3, count)
        # A few drops outrun the sheet; most stay near its edge.
        self.up = up * (0.35 + 1.0 * rng.beta(2.4, 3.0, count))
        self.size = np.minimum(rng.lognormal(-5.6, 0.45, count), 0.010)
        self.wait = rng.uniform(0, 0.22, count)
        mat, n = planet.material("drops")
        shader = n.new("ShaderNodeBsdfDiffuse")
        n.link(rgb("#f4fbff"), shader.inputs[0])
        glow = n.new("ShaderNodeEmission")
        n.link(rgb("#e6f7ff"), glow.inputs[0])
        n.link(0.35, glow.inputs[1])
        both = n.new("ShaderNodeAddShader")
        n.link(shader.outputs[0], both.inputs[0])
        n.link(glow.outputs[0], both.inputs[1])
        n.link(both.outputs[0], n.new("ShaderNodeOutputMaterial").inputs[0])
        corner = np.arange(count)[:, None, None] * 6
        sides = np.array([(0, 2, 4), (0, 4, 3), (0, 3, 5), (0, 5, 2),
                          (1, 4, 2), (1, 3, 4), (1, 5, 3), (1, 2, 5)])
        self.obj = flat_mesh("drops", np.zeros((count * 6, 3)).tolist(),
                             (corner + sides).reshape(-1, 3).tolist(), mat)
        self.obj.visible_shadow = False

    def pose(self, age, level):
        self.obj.hide_render = not 0 < age < 2.2
        if self.obj.hide_render:
            return
        flight = np.maximum(age - self.wait, 0)
        height = self.up * flight - 0.5 * GRAVITY * flight**2
        at = self.around * (self.ring + self.out * flight)[:, None]
        at += (self.centre[0], self.centre[1], level)
        at[:, 2] += height
        speed = self.around * self.out[:, None]
        speed[:, 2] = self.up - GRAVITY * flight
        pace = np.linalg.norm(speed, axis=1)
        speed /= pace[:, None]
        shown = (flight > 0) & (height > 0) & (at[:, 1] > 0.02)
        size = np.where(shown, self.size, 0)[:, None]
        side = np.cross(speed, (0, 1, 0))
        side /= np.maximum(np.linalg.norm(side, axis=1), 1e-6)[:, None]
        depth = np.cross(speed, side)
        long = speed * size * (1 + 0.75 * pace[:, None])
        corners = np.stack([at + long, at - long, at + side * size, at - side * size,
                            at + depth * size, at - depth * size], 1)
        self.obj.data.vertices.foreach_set("co", corners.astype(np.float32).ravel())
        self.obj.data.update()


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
    jet = 0.42 * rebound(age)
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
    diving = plates(km_x, ground[0] / 1000, float(km_x[ground[0].argmin()]))
    height = face[..., 2] / (KM * scale)
    beds = np.stack([ground[0] / 1000 - height, diving - height], -1)
    planet.grid_mesh("section", face[::-1], {"beds": beds[::-1]}).data.materials.append(
        strata_material(low_floor * 1.25, low_floor * 2.3))

    axis, reach = float(km_x[ground[0].argmin()]) * KM, EVEREST_REACH_KM * KM
    front, top, wall = water_materials(scale, (axis, reach))
    sheet = flat_mesh("water_front", [(x, -0.004, z) for x, z in zip(line_x, line_z)] * 2,
                      [(k, k + 1, k + count + 1, k + count) for k in range(count - 1)
                       if line_z[k] < 0], front)
    rise = sheet.data.attributes.new("rise", "FLOAT", "POINT")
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
                       rng.uniform(0, 1, 420), np.minimum(rng.lognormal(-5.0, 0.5, 420), 0.015),
                       rng.uniform(1.0, 2.2, 420), rng.uniform(0, 20, 420)], -1)
    crowns = [Crown((axis, reach), 2.3, 4.9, ctx["seed"] + 21), Crown((axis, reach), 2.05, 3.6, ctx["seed"] + 22)]
    drops = Drops((axis, reach), 2.35, 3.9, 5200, rng)
    mist = billows("mist", 44, "#f4fbff")
    puffs = np.stack([np.linspace(0, 2 * math.pi, 44, endpoint=False) + rng.normal(0, 0.1, 44),
                      rng.uniform(1.9, 2.9, 44), rng.uniform(0.3, 0.75, 44), rng.uniform(1.0, 2.8, 44)], -1)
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
        # It digs in, then the mud pushes it back up.
        return rest - 0.24 * math.exp(-after / 0.2) * math.sin(min(math.pi, 9 * after))

    def lean(t):
        """Askew while it sinks; the floor knocks it upright and it rocks to rest."""
        tilt = math.radians(7) * float(ml.keyed(t, [(start - FALL, 0.35), (start + 0.5, 1.0), (stop, 1.0)]))
        if t < stop:
            return tilt
        after = t - stop
        return tilt * math.exp(-after / 0.15) * math.cos(11 * after)

    def update(frame, t):
        level_km = float(ml.keyed(t, params["level"])) / 1000
        level = level_km * KM * scale
        for mat in materials:
            mat.node_tree.nodes["level"].outputs[0].default_value = level_km
        hit, landed = t - start, t - stop
        lake[..., 2] = level + swell(from_impact, hit)
        surface.data.vertices.foreach_set("co", lake.ravel())
        surface.data.update()
        heave = swell(cut_impact, hit)
        rise.data.foreach_set("value", np.tile(heave, 2).astype(np.float32))
        rim = np.maximum(line_z, level + heave)
        points = np.concatenate([np.stack([line_x, np.full(count, -0.004), z], -1) for z in (line_z, rim)])
        sheet.data.vertices.foreach_set("co", points.astype(np.float32).ravel())
        sheet.data.update()
        horizon.location.z = level
        backdrop.location.z = level
        knobs = top.node_tree.nodes
        knobs["phase"].outputs[0].default_value = t * 0.5
        knobs["ring"].outputs[0].default_value = 3.4 * max(0, hit) + 1.6
        knobs["jet"].outputs[0].default_value = 0.55 * rebound(hit - 0.08)
        knobs["foam"].outputs[0].default_value = 0.0 if hit <= 0 else min(1, hit / 0.06) * math.exp(-hit / 2.2)

        z = base(t)
        mountain.location = (axis, reach, z)
        mountain.rotation_euler = (0.4 * lean(t), lean(t), 0)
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
        for crown, late in zip(crowns, (0, 0.12)):
            crown.pose(hit - late, level)
        drops.pose(hit, level)
        for obj, (angle, ring, size, up) in zip(mist, puffs):
            age = max(0.0, hit)
            away = ring + 1.5 * (1 - math.exp(-age * 1.6))
            grow = size * (0.5 + 1.2 * (1 - math.exp(-age * 2.4)))
            obj.location = (axis + away * math.cos(angle), max(grow * 0.6, reach + away * math.sin(angle)),
                            level + up * (1 - math.exp(-age * 2.4)) * 0.4)
            # Flat and short-lived: sea spray falls back, only smoke climbs.
            obj.scale = (max(grow, 1e-4), max(grow, 1e-4), max(grow * 0.55, 1e-4))
            obj.color = (1, 1, 1, 0.8 * min(1, age / 0.06) * max(0.0, math.exp(-age / 0.42) - 0.04))
            obj.hide_render = not 0 < hit < 1.35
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
                part.hide_render = grown <= 0 or tip - summit < 0.02
        eye = ml.spline(t, [(e["t"], (e["x"], e["z"], e["distance"], e["side"], e["lift"]))
                            for e in params["eyes"]]) if len(params["eyes"]) > 1 else [
                                params["eyes"][0][k] for k in
                                ("x", "z", "distance", "side", "lift")]
        x, depth, distance, side, lift = (float(v) for v in eye)
        target = Vector((axis + x * KM, 0.3, depth * KM * scale))
        away = Vector((side * KM, -distance * KM, lift * KM))
        horizon.hide_render = (target + away).z <= level
        jolt = ml.impact(t, start, 1.0, 0.3) + ml.impact(t, stop, 3.2, 0.35)
        shake = Vector(ml.noise3(t, ctx["seed"] + 3, 9)) * jolt * 0.05
        # The whole view drops once under the landing and swings back.
        shake.z -= 0.30 * ml.impact(t, stop, 1.0, 0.18) * math.cos(9 * max(0.0, landed))
        planet.place_camera(camera, target + away + shake, target + shake, Vector((0, 0, 1)))

    return update
