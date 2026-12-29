"""The measured Earth with a movable sea level. Parameters: kits/globe.py."""

import math

import bpy
import motionlib as ml
import numpy as np
import planet
from mathutils import Quaternion, Vector
from planet import rgb


AIR = 1.035  # Radius of the shell of air.


def sight(n, sun):
    """How bright the air is along a line of sight, and at what cosine it meets the shell.

    Ground and sky both use the point where the line enters the shell on the viewer's
    side, so they fit together at the horizon and nothing jumps when the camera flies
    down through the shell.
    """
    geometry = n.new("ShaderNodeNewGeometry")
    position, back = geometry.outputs["Position"], geometry.outputs["Incoming"]

    def vector(operation, a, b):
        node = n.new("ShaderNodeVectorMath", operation=operation)
        n.link(a, node.inputs[0])
        n.link(b, node.inputs["Scale" if operation == "SCALE" else 1])
        return node.outputs["Value" if operation == "DOT_PRODUCT" else 0]

    # The point of the line nearest to the planet's centre.
    nearest = vector("SUBTRACT", position, vector("SCALE", back, vector("DOT_PRODUCT", position, back)))
    passes = n.math("DIVIDE", vector("DOT_PRODUCT", nearest, nearest), AIR**2)
    f = n.math("SQRT", n.math("MAXIMUM", n.math("SUBTRACT", 1.0, passes), 0.0))
    enters = vector("ADD", nearest, vector("SCALE", back, n.math("MULTIPLY", f, AIR)))
    lit = n.map(vector("DOT_PRODUCT", enters, sun), -0.25, 0.45)
    # Rises from the ground horizon outwards and fades to space at the shell edge.
    rim = n.math("MULTIPLY", n.map(f, 0.5, 0.2), n.map(f, 0.0, 0.2))
    glow = n.math("ADD", rim, n.math("MULTIPLY", n.map(f, 0.95, 0.2), 0.10))
    return n.math("MULTIPLY", n.math("MULTIPLY", glow, lit), 1.15), f


def surface(params, image, color, name, sun):
    mat, n = planet.material(name)
    mat.displacement_method = "DISPLACEMENT"
    level = n.value("level")
    dry = n.value("dry")
    scale = params["exaggeration"] / planet.RADIUS_M

    uv = n.new("ShaderNodeUVMap", uv_map="terrain").outputs[0]
    tex = n.new("ShaderNodeTexImage", image=image, interpolation="Cubic",
                extension="EXTEND" if name == "detail" else "REPEAT")
    n.link(uv, tex.inputs[0])
    split = n.new("ShaderNodeSeparateColor")
    n.link(tex.outputs[0], split.inputs[0])
    h = split.outputs[0]
    pos = n.new("ShaderNodeNewGeometry").outputs["Position"]
    detail = n.noise(pos, 26, 9, 0.6)
    broad = n.noise(pos, 5, 5, 0.55)

    # Rubble finer than the measured grid. It fades in as the camera comes close;
    # from afar it would only shimmer.
    near = n.map(n.new("ShaderNodeCameraData").outputs["View Distance"], 0.75, 0.2)
    grit = n.math("MULTIPLY", n.math("SUBTRACT", n.noise(pos, 420, 9, 0.7, 0.6), 0.5), near)
    # In patches: even rubble would look like carpet.
    grit = n.math("MULTIPLY", grit, n.map(n.noise(pos, 38, 5, 0.6), 0.38, 0.66, 0.15, 1.0))

    depth = n.math("SUBTRACT", level, h)
    water = n.map(depth, -6, 14)

    # Dry sea floor: colour follows depth, broken up by two scales of noise.
    h_mix = n.math("ADD", h, n.math("MULTIPLY", n.math("SUBTRACT", detail, 0.5), 1500))
    h_mix = n.math("ADD", h_mix, n.math("MULTIPLY", grit, 2200))
    floor = n.ramp(
        n.map(h_mix, -10000, 300, smooth=False),
        [(0.0, "#2b2320"), (0.30, "#4a3a31"), (0.46, "#7d6650"), (0.62, "#9a7f60"),
         (0.76, "#6f5a48"), (0.90, "#a58a66"), (0.985, "#c3ab82")],
    )
    floor = n.mix(n.map(broad, 0.35, 0.7), floor, rgb("#8a6a4c"), "SOFT_LIGHT")
    # Recently exposed ground is darker and shinier, then dries.
    above = n.math("MULTIPLY", depth, -1.0)
    wet = n.math("MULTIPLY", n.map(above, 900, 0), n.math("SUBTRACT", 1.0, dry))
    floor = n.mix(n.math("MULTIPLY", wet, 0.55), floor, rgb("#2e2a26"), "MULTIPLY")

    photo = n.new("ShaderNodeTexImage", image=color, interpolation="Cubic")
    n.link(n.new("ShaderNodeUVMap", uv_map="photo").outputs[0], photo.inputs[0])
    land = photo.outputs[0]
    channels = n.new("ShaderNodeSeparateColor")
    n.link(land, channels.inputs[0])
    blue = n.map(n.math("SUBTRACT", channels.outputs[2], channels.outputs[0]), 0.0, 0.03)
    # The photo has sea colour right up to the coast; replace it on dry ground.
    land = n.mix(n.math("MULTIPLY", blue, n.map(h, 60, 0)), land, rgb("#a58f6a"))
    land = n.mix(near, land, n.ramp(n.math("ADD", grit, 0.5), [(0.25, "#4a4a48"), (0.5, "#808080"), (0.75, "#b4b2ae")]),
                 "OVERLAY")
    parched = n.ramp(n.map(n.math("ADD", h, n.math("MULTIPLY", detail, 900)), 0, 5200),
                     [(0.0, "#a07e55"), (0.35, "#b28a5c"), (0.75, "#8d6f55"),
                      (1.0, "#c9b8a6")])
    ice = n.map(channels.outputs[0], 0.45, 0.8)
    parched = n.mix(ice, parched, rgb("#d8d0c6"))
    land = n.mix(n.math("MULTIPLY", dry, 0.88), land, parched)
    ground = n.mix(n.map(h, -30, 10), floor, land)

    sea = n.ramp(n.map(depth, 0, 6500, smooth=False),
                 [(0.0, "#49b8b0"), (0.012, "#1f8fa6"), (0.045, "#0f5f8f"),
                  (0.3, "#0a3f78"), (0.75, "#062a5a"), (1.0, "#041c42")])
    foam = n.math("MULTIPLY", n.map(depth, 90, 4), n.map(level, -20, -160))
    sea = n.mix(n.math("MULTIPLY", foam, 0.65), sea, rgb("#d8f4f2"))

    bump = n.new("ShaderNodeBump")
    n.link(0.55, bump.inputs["Strength"])
    n.link(scale * 1.0, bump.inputs["Distance"])
    rugged = n.math("ADD", h, n.math("MULTIPLY", detail, 700))
    rugged = n.math("ADD", rugged, n.math("MULTIPLY", grit, 620 * 16 / params["exaggeration"]))
    n.link(rugged, bump.inputs["Height"])
    ripple = n.new("ShaderNodeBump")
    n.link(0.035, ripple.inputs["Strength"])
    n.link(0.004, ripple.inputs["Distance"])
    n.link(n.noise(pos, 160, 4), ripple.inputs["Height"])

    rock = n.new("ShaderNodeBsdfPrincipled")
    n.link(ground, rock.inputs["Base Color"])
    n.link(n.math("SUBTRACT", 0.92, n.math("MULTIPLY", wet, 0.45)), rock.inputs["Roughness"])
    n.link(0.25, rock.inputs["Specular IOR Level"])
    n.link(bump.outputs[0], rock.inputs["Normal"])
    ocean = n.new("ShaderNodeBsdfPrincipled")
    n.link(sea, ocean.inputs["Base Color"])
    # Almost no gloss: from this far a sun glint reads as a smudge on the sea.
    n.link(0.55, ocean.inputs["Roughness"])
    n.link(0.015, ocean.inputs["Specular IOR Level"])
    n.link(ripple.outputs[0], ocean.inputs["Normal"])
    both = n.new("ShaderNodeMixShader")
    n.link(water, both.inputs[0])
    n.link(rock.outputs[0], both.inputs[1])
    n.link(ocean.outputs[0], both.inputs[2])

    lift = n.new("ShaderNodeDisplacement")
    n.link(n.math("MAXIMUM", h, level), lift.inputs["Height"])
    n.link(0.0, lift.inputs["Midlevel"])
    n.link(scale, lift.inputs["Scale"])
    haze = n.new("ShaderNodeEmission")
    n.link(n.mix(dry, rgb("#5aa6ff"), rgb("#e0a878")), haze.inputs[0])
    # The shell of air is drawn on its far side, behind the ground: this is the air
    # in front of it. There is little between the ground and a camera low above it.
    glow, _ = sight(n, sun)
    far = n.map(n.new("ShaderNodeCameraData").outputs["View Distance"], 0.015, 0.22)
    n.link(n.math("MULTIPLY", n.math("MULTIPLY", glow, far), n.value("air")), haze.inputs[1])
    seen = n.new("ShaderNodeAddShader")
    n.link(both.outputs[0], seen.inputs[0])
    n.link(haze.outputs[0], seen.inputs[1])
    out = n.new("ShaderNodeOutputMaterial")
    n.link(seen.outputs[0], out.inputs["Surface"])
    n.link(lift.outputs[0], out.inputs["Displacement"])
    return mat


def shell(name, radius, mat):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=256, ring_count=128, radius=radius)
    obj = bpy.context.object
    obj.name = name
    bpy.ops.object.shade_smooth()
    obj.data.materials.append(mat)
    obj.visible_shadow = False
    return obj


def cloud_material(seed):
    mat, n = planet.material("clouds")
    mat.surface_render_method = "BLENDED"
    amount = n.value("clouds")
    drift = n.value("drift")
    coord = n.new("ShaderNodeTexCoord").outputs["Object"]
    move = n.new("ShaderNodeVectorRotate", rotation_type="Z_AXIS")
    n.link(coord, move.inputs["Vector"])
    n.link(drift, move.inputs["Angle"])
    shift = n.new("ShaderNodeVectorMath", operation="ADD")
    n.link(move.outputs[0], shift.inputs[0])
    shift.inputs[1].default_value = (seed % 97, seed % 89, seed % 83)
    stretch = n.new("ShaderNodeVectorMath", operation="MULTIPLY")
    n.link(shift.outputs[0], stretch.inputs[0])
    stretch.inputs[1].default_value = (1, 1, 1.9)
    fronts = n.noise(stretch.outputs[0], 2.1, 12, 0.62, 1.1)
    puffs = n.noise(stretch.outputs[0], 9, 8, 0.65, 0.4)
    body = n.math("ADD", n.math("MULTIPLY", fronts, 0.75), n.math("MULTIPLY", puffs, 0.25))
    # Clouds thin out from the edges as the amount falls.
    edge = n.map(amount, 0, 1, 0.66, 0.42, smooth=False)
    alpha = n.map(body, edge, n.math("ADD", edge, 0.13))
    alpha = n.math("MULTIPLY", alpha, n.map(amount, 0, 0.15, 0, 0.93))
    diffuse = n.new("ShaderNodeBsdfDiffuse")
    diffuse.inputs[0].default_value = (0.92, 0.94, 0.97, 1)
    clear = n.new("ShaderNodeBsdfTransparent")
    mix = n.new("ShaderNodeMixShader")
    n.link(alpha, mix.inputs[0])
    n.link(clear.outputs[0], mix.inputs[1])
    n.link(diffuse.outputs[0], mix.inputs[2])
    n.link(mix.outputs[0], n.new("ShaderNodeOutputMaterial").inputs[0])
    return mat


def air_material(sun):
    """Limb glow: brightest at the edge of the disc, only on the day side."""
    mat, n = planet.material("air")
    mat.surface_render_method = "BLENDED"
    mat.use_backface_culling = True
    bright, f = sight(n, sun)
    # Looking up from inside, only a short piece of the line runs through air. Deep
    # down the sky is blue all the same.
    chord = n.math("MAXIMUM", n.math("MULTIPLY", f, 2 * AIR), 1e-4)
    reach = n.math("DIVIDE", n.new("ShaderNodeCameraData").outputs["View Distance"], chord)
    filled = n.math("MAXIMUM", n.map(reach, 0.1, 0.55), n.value("deep"))
    glow = n.new("ShaderNodeEmission")
    n.link(n.mix(n.value("dry"), rgb("#5aa6ff"), rgb("#e0a878")), glow.inputs[0])
    n.link(n.math("MULTIPLY", n.math("MULTIPLY", bright, filled), n.value("air")), glow.inputs[1])
    clear = n.new("ShaderNodeBsdfTransparent")
    add = n.new("ShaderNodeAddShader")
    n.link(glow.outputs[0], add.inputs[0])
    n.link(clear.outputs[0], add.inputs[1])
    n.link(add.outputs[0], n.new("ShaderNodeOutputMaterial").inputs[0])
    return mat


def camera_state(views, t, lift):
    """Smooth path through the views. Range is interpolated as a ratio, and ``lift``
    turns the metres of a view's height into planet radii."""
    keys = [(v["t"], (v["lat"], v["lon"], v["heading"], v["pitch"],
                      math.log(v["range"]), v["centre"], v["height"])) for v in views]
    state = ml.spline(t, keys) if len(keys) > 1 else keys[0][1]
    lat, lon, heading, pitch, distance, centre, height = (float(v) for v in state)
    east, north, up = planet.frame_at(lat, lon)
    a = math.radians(heading)
    ahead = north * math.cos(a) + east * math.sin(a)
    p = math.radians(min(pitch, 89.9))
    target = up * (1 - min(1, max(0, centre))) * (1 + height * lift)
    eye = target + (up * math.sin(p) - ahead * math.cos(p)) * math.exp(distance)
    return eye, target, ahead


def sphere(lat, lon):
    """Unit positions and world texture coordinates for a grid of degrees."""
    a, b = np.radians(lat)[:, None], np.radians(lon)[None, :]
    xyz = np.stack(np.broadcast_arrays(np.cos(a) * np.cos(b), np.cos(a) * np.sin(b),
                                       np.sin(a)), -1)
    uv = np.stack(np.broadcast_arrays(np.asarray(lon)[None, :] / 360,
                                      np.asarray(lat)[:, None] / 180 + 0.5), -1)
    return xyz, uv


class Trail:
    """A dashed footpath lying flat on the ground. height(lat, lon) gives metres.

    The dashes are drawn along the route as far as ``pose`` is told.
    """

    DASH, GAP, CUTS = 15_000, 10_000, 6  # Metres, metres, sections in one dash.

    def __init__(self, route, height):
        points = np.array(route["points"], float)
        # Fine steps, so that the line follows the ground between the given points.
        at = np.linspace(0, len(points) - 1, 12 * (len(points) - 1) + 1)
        lat, lon = (np.interp(at, np.arange(len(points)), points[:, k]) for k in (0, 1))
        path = np.array([np.array(planet.direction(a, o)) * (1 + height(a, o) / planet.RADIUS_M + 0.0004)
                         for a, o in zip(lat, lon)])
        step = np.linalg.norm(np.diff(path, axis=0), axis=1)
        self.along, self.path = np.concatenate([[0], np.cumsum(step)]), path
        ahead = np.gradient(path, axis=0)
        # Corners are turned over a few steps instead of folding the ribbon.
        kernel = np.ones(9) / 9
        ahead = np.stack([np.convolve(np.pad(ahead[:, k], 4, "edge"), kernel, "valid") for k in range(3)], -1)
        side = np.cross(ahead, path)
        self.side = side / np.linalg.norm(side, axis=1)[:, None]
        period, dash = ((m / planet.RADIUS_M) for m in (self.DASH + self.GAP, self.DASH))
        starts = np.arange(0, self.along[-1], period)
        self.cuts = np.minimum(starts[:, None] + np.linspace(0, dash, self.CUTS), self.along[-1])
        count = self.cuts.size
        self.co = np.zeros((count, 2, 3), np.float32)
        left = np.arange(count).reshape(self.cuts.shape)[:, :-1].ravel() * 2
        mesh = bpy.data.meshes.new("route")
        mesh.from_pydata(self.co.reshape(-1, 3).tolist(), [],
                         np.stack([left, left + 1, left + 3, left + 2], -1).tolist())
        mat, n = planet.material("route")
        glow = n.new("ShaderNodeEmission")
        n.link(rgb(route["color"]), glow.inputs[0])
        n.link(1.5, glow.inputs[1])
        n.link(glow.outputs[0], n.new("ShaderNodeOutputMaterial").inputs[0])
        mesh.materials.append(mat)
        self.obj = bpy.data.objects.new("route", mesh)
        self.obj.visible_shadow = False
        bpy.context.scene.collection.objects.link(self.obj)

    def pose(self, done, width):
        """Shows the first part ``done`` (0-1) of the route."""
        self.obj.hide_render = done <= 0
        if self.obj.hide_render:
            return
        s = np.minimum(self.cuts, done * self.along[-1]).ravel()
        middle, side = (np.stack([np.interp(s, self.along, field[:, k]) for k in range(3)], -1)
                        for field in (self.path, self.side))
        self.co[:, 0], self.co[:, 1] = middle - side * width / 2, middle + side * width / 2
        self.obj.data.vertices.foreach_set("co", self.co.ravel())
        self.obj.data.update()


def ball(sun):
    """A classic stitched football of radius 1: 12 black pentagons, 20 hexagons."""
    g = (1 + math.sqrt(5)) / 2
    corners = np.array([(0, a, b * g) for a in (1, -1) for b in (1, -1)])
    corners = np.concatenate([np.roll(corners, k, 1) for k in range(3)])
    corners /= np.linalg.norm(corners[0])
    middles = np.array([a + b + c for i, a in enumerate(corners)
                        for j, b in enumerate(corners[:i]) for c in corners[:j]
                        if min(a @ b, b @ c, a @ c) > 0.4])
    middles /= np.linalg.norm(middles, axis=1)[:, None]
    # Face planes of a truncated icosahedron, by distance from the centre.
    faces = np.concatenate([corners / 0.9393, middles / 0.9149])
    lat, lon = np.linspace(-90, 90, 541), np.linspace(0, 360, 1081)
    xyz, uv = sphere(lat, lon)
    reach = np.sort(xyz @ faces.T, -1)
    seam = np.clip((reach[..., -1] - reach[..., -2]) / 0.035, 0, 1)
    dark = (xyz @ faces.T).argmax(-1) < 12
    # Shallow seams: deep ones would notch the outline.
    xyz = xyz * (0.989 + 0.011 * np.sqrt(1 - (1 - seam) ** 2))[..., None]
    tone = np.stack([np.where(dark, 1.0, 0.0), seam], -1)
    obj = planet.grid_mesh("football", xyz, {"tone": tone}, wrap=False)
    mat, n = planet.material("football")
    split = n.new("ShaderNodeSeparateXYZ")
    n.link(n.new("ShaderNodeUVMap", uv_map="tone").outputs[0], split.inputs[0])
    color = n.mix(n.map(split.outputs[0], 0.4, 0.6), rgb("#f2f1ec"), rgb("#15171b"))
    color = n.mix(n.map(split.outputs[1], 0.0, 0.35), rgb("#0c0c0e"), color)
    grain = n.noise(n.new("ShaderNodeTexCoord").outputs["Object"], 60, 4)
    bump = n.new("ShaderNodeBump")
    n.link(0.12, bump.inputs["Strength"])
    n.link(0.01, bump.inputs["Distance"])
    n.link(grain, bump.inputs["Height"])
    # Lit from the sun's direction with a soft falloff: cast shadows would cut a
    # grey crescent out of the edge and the ball would no longer look round.
    day = n.new("ShaderNodeVectorMath", operation="DOT_PRODUCT")
    n.link(bump.outputs[0], day.inputs[0])
    day.inputs[1].default_value = sun
    lit = n.math("POWER", n.map(day.outputs["Value"], -0.45, 1.0, smooth=False), 1.6)
    shader = n.new("ShaderNodeBsdfPrincipled")
    n.link((0.0, 0.0, 0.0, 1.0), shader.inputs["Base Color"])
    n.link(0.38, shader.inputs["Roughness"])
    n.link(bump.outputs[0], shader.inputs["Normal"])
    # Black panels at the edge need a rim, or they melt into the black sky.
    facing = n.new("ShaderNodeVectorMath", operation="DOT_PRODUCT")
    geometry = n.new("ShaderNodeNewGeometry")
    n.link(geometry.outputs["Normal"], facing.inputs[0])
    n.link(geometry.outputs["Incoming"], facing.inputs[1])
    rim = n.map(facing.outputs["Value"], 0.42, 0.0)
    color = n.mix(n.math("MULTIPLY", rim, 0.6), color, rgb("#8d97a6"))
    n.link(color, shader.inputs["Emission Color"])
    n.link(n.math("ADD", n.math("MULTIPLY", lit, 0.95), 0.05), shader.inputs["Emission Strength"])
    n.link(shader.outputs[0], n.new("ShaderNodeOutputMaterial").inputs[0])
    obj.data.materials.append(mat)
    obj.rotation_mode = "QUATERNION"
    return obj


BESIDE, OUTSIDE = 2.16, 7.5  # ball centre, in planet radii to the right


def ball_offset(t, stay):
    """Rolls in with a little overshoot, rests, and rolls away again."""
    enter, leave = stay
    if t < leave:
        u = max(0.0, t - enter)
        return BESIDE + (OUTSIDE - BESIDE) * math.exp(-4.2 * u) * math.cos(3.4 * u)
    return ml.keyed(t, [(leave, BESIDE), (leave + 0.9, OUTSIDE, "in")])


def resample(z, lat, lon, to_lat, to_lon):
    """Bilinear heights on another grid of degrees. Both grids run upwards."""
    def between(axis, wanted):
        at = np.interp(wanted, axis, np.arange(len(axis)))
        low = np.minimum(at.astype(int), len(axis) - 2)
        return low, (at - low).astype(np.float32)

    i, u = between(lat, to_lat)
    j, v = between(lon, to_lon)
    z = z[i] * (1 - u[:, None]) + z[i + 1] * u[:, None]
    return z[:, j] * (1 - v) + z[:, j + 1] * v


def melt_edges(tile, data, margin=0.14):
    """The heights of a fine tile, turning into the globe's coarser ones at its border.

    Otherwise the rougher ground of the tile ends in a straight line.
    """
    fine = tile["z"].astype(np.float32)
    # Blurred to about the globe's mesh; the mesh itself would show as facets.
    coarse = data["z"].astype(np.float32)
    for axis in (0, 1, 0, 1):
        coarse = (np.roll(coarse, 1, axis) + 2 * coarse + np.roll(coarse, -1, axis)) / 4
    coarse = resample(coarse, data["lat"], data["lon"], tile["lat"], tile["lon"])

    def inner(n):
        x = np.linspace(0, 1, n, dtype=np.float32)
        x = np.clip(np.minimum(x, 1 - x) / margin, 0, 1)
        return x * x * (3 - 2 * x)

    weight = np.minimum.outer(inner(fine.shape[0]), inner(fine.shape[1]))
    return coarse + (fine - coarse) * weight


def refine(tile, area, seed, points=1300):
    """Part of a tile on a finer grid, with rubble between the measured points.

    The measured grid has a point every 1.8 km. Seen from low above the ground it
    would be smooth as wax, so broken rock is added where the ground is steep.
    """
    lat, lon, size = area
    rows, cols = (np.nonzero(np.abs(tile[axis] - middle) <= size / 2)[0]
                  for axis, middle in (("lat", lat), ("lon", lon % 360)))
    rows, cols = slice(rows[0], rows[-1] + 1), slice(cols[0], cols[-1] + 1)
    south, west = tile["lat"][rows], tile["lon"][cols]
    z = planet.enlarge(tile["z"][rows, cols].astype(float), points, points)
    slope = np.hypot(*np.gradient(z))
    slope = np.minimum(slope, np.percentile(slope, 98))
    broken = 1 - 2 * np.abs(planet.fractal(z.shape, seed + 3, 1.7, 40)) / 0.5
    z += planet.fractal(z.shape, seed, 1.8, 24) * (60 + 4 * slope) + np.clip(broken, -1, 1) * 0.5 * slope
    return {"z": z.astype(np.float32), "lat": np.linspace(south[0], south[-1], points),
            "lon": np.linspace(west[0], west[-1], points)}


def build(ctx):
    params = ctx["params"]
    scene = bpy.context.scene
    data = np.load(ctx["assets"]["terrain_world"])
    z = data["z"].astype(np.float32)
    rows, cols = (1081, 2160) if ctx["scale"] > 60 else (721, 1440)
    lat = np.linspace(-90, 90, rows)
    lon = np.linspace(0, 360, cols, endpoint=False)
    tile = keep = None
    if params["detail"] != "none":
        tile = np.load(ctx["assets"][f"terrain_{params['detail']}"])
        if params["close"]:
            tile = refine(tile, params["close"], ctx["seed"])
        south, north, west, east = (tile["lat"][0], tile["lat"][-1],
                                    tile["lon"][0], tile["lon"][-1])
        inside = np.outer((lat[:-1] > south) & (lat[1:] < north),
                          (lon > west) & (lon + 360 / cols < east))
        keep = ~inside
    first = params["views"][0]
    east, north, up = planet.frame_at(*(params["sun"]["at"] or (first["lat"], first["lon"])))
    azimuth = math.radians(params["sun"]["azimuth"])
    height_angle = math.radians(params["sun"]["elevation"])
    sun_dir = ((north * math.cos(azimuth) + east * math.sin(azimuth))
               * math.cos(height_angle) + up * math.sin(height_angle)).normalized()
    xyz, photo = sphere(lat, lon)
    globe = planet.grid_mesh("globe", xyz, {"terrain": photo, "photo": photo},
                             wrap=True, keep=keep)
    color = bpy.data.images.load(ctx["assets"]["earth_color"])
    # Blue Marble starts at 180 W while the terrain grid starts at 0 E.
    width, height = color.size
    pixels = np.empty(width * height * 4, np.float32)
    color.pixels.foreach_get(pixels)
    pixels = np.roll(pixels.reshape(height, width, 4), -width // 2, 1)
    turned = bpy.data.images.new("earth", width, height)
    turned.pixels.foreach_set(pixels.ravel())
    turned.pack()
    grounds = [surface(params, planet.elevation_image(z), turned, "surface", sun_dir)]
    globe.data.materials.append(grounds[0])
    if tile is not None:
        fine = melt_edges(tile, data)
        step = (2 if ctx["scale"] > 60 else 3) - bool(params["close"])
        a = np.linspace(0, fine.shape[0] - 1, fine.shape[0] // step)
        b = np.linspace(0, fine.shape[1] - 1, fine.shape[1] // step)
        xyz, photo = sphere(np.interp(a, np.arange(fine.shape[0]), tile["lat"]),
                            np.interp(b, np.arange(fine.shape[1]), tile["lon"]))
        local = np.stack(np.broadcast_arrays(
            (b[None, :] + 0.5) / fine.shape[1], (a[:, None] + 0.5) / fine.shape[0]), -1)
        patch = planet.grid_mesh("detail", xyz, {"terrain": local, "photo": photo})
        grounds.append(surface(params, planet.elevation_image(fine, "detail"),
                               turned, "detail", sun_dir))
        patch.data.materials.append(grounds[1])

    light = bpy.data.lights.new("sun", "SUN")
    light.energy = params["sun"]["strength"]
    light.angle = math.radians(0.6)
    light.color = (1.0, 0.955, 0.9)
    sun = bpy.data.objects.new("sun", light)
    sun.rotation_mode = "QUATERNION"
    sun.rotation_quaternion = sun_dir.to_track_quat("Z", "Y")
    scene.collection.objects.link(sun)

    if params["close"]:
        # Between two walls almost no sun arrives; the sky still lights the ground.
        sky = bpy.data.lights.new("sky", "SUN")
        sky.energy, sky.color, sky.use_shadow = 0.8, (0.62, 0.78, 1.0), False
        above = bpy.data.objects.new("sky", sky)
        above.rotation_mode = "QUATERNION"
        above.rotation_quaternion = planet.direction(*params["close"][:2]).to_track_quat("Z", "Y")
        scene.collection.objects.link(above)

    top = 9000 * params["exaggeration"] / planet.RADIUS_M
    clouds = cloud_material(ctx["seed"])
    shell("clouds", 1 + max(0.004, top), clouds)
    air = air_material(tuple(sun_dir))
    shell("air", AIR, air).data.flip_normals()  # Only the far side is drawn.
    planet.stars(scene)
    planet.bloom(scene)

    cam = bpy.data.cameras.new("camera")
    cam.sensor_fit = "HORIZONTAL"
    cam.sensor_width = 36
    cam.lens = params["lens_mm"]
    cam.clip_start, cam.clip_end = 0.001, 100
    camera = bpy.data.objects.new("camera", cam)
    scene.collection.objects.link(camera)
    scene.camera = camera

    football = ball(tuple(sun_dir)) if params["football"] else None
    trail = None
    if params["route"]:
        source = tile if tile is not None else data

        def height(a, b):
            i = int(abs(source["lat"] - a).argmin())
            j = int(abs(source["lon"] - b % 360).argmin())
            around = source["z"][max(0, i - 1) : i + 2, max(0, j - 1) : j + 2]
            return float(around.max()) * params["exaggeration"]

        trail = Trail(params["route"], height)

    def knob(material, name):
        return material.node_tree.nodes[name].outputs[0]

    def update(frame, t):
        dry = float(ml.keyed(t, params["dryness"]))
        for ground in grounds:
            knob(ground, "level").default_value = float(ml.keyed(t, params["level"]))
            knob(ground, "dry").default_value = dry
        knob(air, "dry").default_value = dry
        for mat in (air, *grounds):
            knob(mat, "air").default_value = float(ml.keyed(t, params["air"]))
        knob(clouds, "clouds").default_value = float(ml.keyed(t, params["clouds"]))
        knob(clouds, "drift").default_value = 0.012 * (t + params["clouds_from"])
        eye, target, ahead = camera_state(params["views"], t, params["exaggeration"] / planet.RADIUS_M)
        if params["sway"]:
            reach = (eye - target).length * 0.004 * params["sway"]
            eye = eye + Vector(ml.noise3(t, ctx["seed"], 0.25)) * reach
        knob(air, "deep").default_value = min(1.0, max(0.0, (1.02 - eye.length) / 0.02))
        planet.place_camera(camera, eye, target, ahead)
        cam.shift_x = float(ml.keyed(t, params["shift_x"]))
        cam.shift_y = float(ml.keyed(t, params["shift_y"]))
        if trail:
            start, stop = params["route"]["draw"]
            done = float(ml.keyed(t, [(start, 0.0), (stop, 1.0)]))
            # About the same width on screen from any distance.
            trail.pose(done, 0.0065 * (eye - target).length)
        if football:
            side = float(ball_offset(t, params["football"]))
            right, top, back = camera.matrix_world.to_3x3().transposed()
            path = right if params["football_at"] == "right" else (right - top) / math.sqrt(2)
            football.location = target + path * side
            tilt = Quaternion(right, 0.5) @ Quaternion(back, -0.35)
            # It keeps turning on the spot like a globe after it has rolled in.
            spin = Quaternion(top, 0.9 * t)
            football.rotation_quaternion = spin @ Quaternion(back, -side) @ tilt
            football.hide_render = side > OUTSIDE - 0.05

    return update
