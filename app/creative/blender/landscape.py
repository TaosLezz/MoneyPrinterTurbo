"""Places on land for imported models: sky, haze, ground, plants, dust and weather.

One node group, ``Air``, gives the colour of the sky in a direction. The world shows it
and every material fades into it with distance, which is what makes models from
different makers look as if they stood in one place. One Blender unit is one metre.
"""

import math

import bpy
import numpy as np
import plants
from mathutils import Vector
from oceanlib import TAU, Nodes, fbm, grid_faces, linear, make_mesh, move_mesh, rgba, smooth

# Sky above and at the horizon, light, its strength, height in degrees and softness.
TIMES = {
    "day": dict(up="#2f6cb8", level="#b7d3e2", glow="#fff3dc", sun="#fff0da", power=4.6, high=44,
                soft=0.02, sky=0.85, fill=0.35, cloud=0.42, stars=0, gain=1.0),
    "golden": dict(up="#4a78bd", level="#eec4a0", glow="#ffb35c", sun="#ffb877", power=6.2, high=20,
                   soft=0.03, sky=0.8, fill=0.6, cloud=0.5, stars=0, gain=1.0),
    "night": dict(up="#0a1734", level="#2c4a7d", glow="#8fb0ee", sun="#b4caff", power=2.6, high=40,
                  soft=0.03, sky=1.0, fill=0.75, cloud=0.35, stars=1, gain=0.45),
    "storm": dict(up="#262e38", level="#6d7a85", glow="#aab6c0", sun="#cfd9e4", power=2.3, high=52,
                  soft=0.5, sky=0.95, fill=0.85, cloud=0.95, stars=0, gain=0.62),
}
# Two ground colours, haze distance, height of the hills and far mountains, then plants:
# (kind, number, nearest and farthest distance, height range, dark, light, bark).
PLACES = {
    "jungle": dict(
        ground=("#4c5526", "#76803a"), haze=300, hills=5, peaks=95, grass=("#4d6b1f", 0.26, 1.0),
        plants=(("palm", 34, 7, 90, (6, 12), "#1d3d14", "#6f9a35", "#5b4530"),
                ("broadleaf", 46, 14, 130, (11, 20), "#16330f", "#4f7f2a", "#4a3a28"),
                ("fern", 150, 0, 42, (0.5, 1.3), "#1f4714", "#7fae3e", "#000000"),
                ("bush", 40, 2, 60, (0.8, 1.8), "#1b3a12", "#5b8a2e", "#000000"),
                ("rock", 16, 2, 60, (0.3, 1.3), "#33332d", "#6f6e60", "#000000"))),
    "forest": dict(
        ground=("#57492c", "#75783c"), haze=330, hills=7, peaks=110, grass=("#5f7a2c", 0.2, 0.9),
        plants=(("conifer", 70, 8, 140, (9, 18), "#173219", "#3f6b34", "#513b29"),
                ("broadleaf", 26, 10, 110, (8, 14), "#27461a", "#7f9a35", "#5a4632"),
                ("fern", 60, 0, 36, (0.3, 0.7), "#29501b", "#7da343", "#000000"),
                ("bush", 26, 2, 50, (0.6, 1.3), "#25451a", "#6b8f38", "#000000"),
                ("rock", 18, 2, 60, (0.3, 1.5), "#3a3a35", "#77766a", "#000000"))),
    "grassland": dict(
        ground=("#6f6a30", "#8a8a3c"), haze=620, hills=9, peaks=70, grass=("#93983f", 0.36, 1.25),
        plants=(("acacia", 24, 22, 230, (5, 9), "#3a4a1c", "#8b9a40", "#6a5138"),
                ("bush", 30, 5, 120, (0.6, 1.5), "#4a5520", "#98a146", "#000000"),
                ("rock", 16, 3, 90, (0.25, 1.2), "#4a453a", "#8a8270", "#000000"))),
    "desert": dict(
        ground=("#b38f68", "#d8b78c"), haze=700, hills=8, peaks=85, grass=None,
        plants=(("cactus", 22, 9, 160, (2, 4.6), "#2f4f2a", "#7d9a55", "#000000"),
                ("bush", 18, 5, 90, (0.3, 0.8), "#6b6335", "#a89a5a", "#000000"),
                ("rock", 40, 3, 150, (0.25, 2.4), "#8a5a3a", "#cf9a6c", "#000000"))),
    "snow": dict(
        ground=("#cfdcea", "#f0f5fa"), haze=380, hills=9, peaks=130, grass=None,
        plants=(("conifer", 80, 9, 170, (7, 16), "#17301f", "#355a3a", "#4b382a"),
                ("rock", 20, 3, 80, (0.3, 1.8), "#566070", "#aab6c4", "#000000"))),
    "studio": dict(ground=("#6fb7c9", "#6fb7c9"), haze=1e9, hills=0, peaks=0, grass=None, plants=()),
}


def flash(t, starts):
    """Brightness of lightning: a strike, then a weaker one that dies away. Two pulses, so
    that it stays below the three flashes a second that can harm sensitive viewers."""
    pulses = [(0.0, 1.0, 0.06), (0.17, 0.7, 0.2)]
    return max((size * math.exp(-(t - s - late) / fade) for s in starts for late, size, fade in pulses
                if t >= s + late), default=0.0)


class Land:
    """World, light and ground. ``centre`` and ``reach`` bound where the action is;
    ``feet`` are places (x, y) of the actors, ``eyes`` points the camera looks through on
    its way to them, ``views`` pairs of a camera position and the place it looks at."""

    def __init__(self, ctx, centre, reach, feet, eyes, views, width):
        p = ctx["params"]
        self.seed = ctx["seed"]
        self.scene, self.rng = bpy.context.scene, np.random.default_rng(ctx["seed"])
        self.place, self.time = PLACES[p["place"]], TIMES[p["time"]]
        self.studio = p["place"] == "studio"
        self.flashes = p["lightning"]
        self.centre, self.reach = np.asarray(centre, float), float(reach)
        self.feet, self.eyes, self.views, self.width = feet, eyes, views, width
        haze = p["visibility"] or self.place["haze"] * {"night": 0.9, "storm": 0.45}.get(p["time"], 1)
        up, level = linear(self.time["up"]), linear(self.time["level"])
        if self.studio:
            shade = linear(p["backdrop"]) * self.time["gain"]
            up, level = shade * 0.8, shade * 1.1
        a, e = math.radians(p["sun_from"]), math.radians(self.time["high"])
        self.toward = np.array([math.cos(a) * math.cos(e), math.sin(a) * math.cos(e), math.sin(e)])
        self.air = self._air(up, level, haze)
        self._world()
        self._lights()
        # Under heavy cloud green turns cold, and rain darkens the ground.
        self.wet = p["fall"] == "rain" and not self.studio
        self.cast = np.array([0.66, 0.84, 0.92]) if p["time"] == "storm" and not self.studio else np.ones(3)
        self.tones = [linear(p["backdrop"] if self.studio else c) * self.cast for c in self.place["ground"]]
        self.sway = None
        self._ground()
        for kind in self.place["plants"]:
            self._plants(*kind, amount=p["density"])
        self._front(p["density"])
        if self.place["grass"] and p["density"]:
            self._grass(*self.place["grass"], amount=p["density"])
        self._finish_picture()

    # ------------------------------------------------ air and light

    def _air(self, up, level, haze):
        """Dir, Distance -> Sky, Haze (colour far things fade to), Fog (how much)."""
        tree = bpy.data.node_groups.new("Air", "ShaderNodeTree")
        for name, kind in (("Dir", "Vector"), ("Distance", "Float")):
            tree.interface.new_socket(name, in_out="INPUT", socket_type=f"NodeSocket{kind}")
        for name, kind in (("Sky", "Color"), ("Haze", "Color"), ("Fog", "Float")):
            tree.interface.new_socket(name, in_out="OUTPUT", socket_type=f"NodeSocket{kind}")
        n = Nodes(tree)
        inp, out = tree.nodes.new("NodeGroupInput"), tree.nodes.new("NodeGroupOutput")
        d = n.vec("NORMALIZE", inp.outputs["Dir"])
        z = n.add("ShaderNodeSeparateXYZ", {0: d}, 2)
        color = n.mix(n.math("POWER", n.range(z, -0.02, 0.62), 0.8), rgba(level), rgba(up))
        near = n.vec("DOT_PRODUCT", d, tuple(self.toward))
        flat = n.vec("DOT_PRODUCT", n.vec("NORMALIZE", n.vec("MULTIPLY", d, (1, 1, 0))),
                     tuple(self.toward / math.hypot(*self.toward[:2]) * (1, 1, 0)))
        glow = rgba(linear(self.time["glow"]) * self.time["gain"])
        broad = n.math("MULTIPLY", n.math("POWER", n.range(near, 0.0, 1.0), 3.0), 0.0 if self.studio else 0.42)
        n.put(out.inputs["Sky"], n.mix(broad, color, glow))
        side = n.math("MULTIPLY", n.math("POWER", n.range(flat, -0.2, 1.0), 2.0), 0.0 if self.studio else 0.35)
        lit = n.math("ADD", 1.0, n.math("MULTIPLY", n.value("flash"), 0.9))
        n.put(out.inputs["Haze"], n.vec("SCALE", n.mix(side, rgba(level), glow), scale=lit))
        far = n.math("DIVIDE", inp.outputs["Distance"], haze)
        fog = n.math("SUBTRACT", 1.0, n.math("EXPONENT", n.math("MULTIPLY", n.math("POWER", far, 1.25), -2.0)))
        n.put(out.inputs["Fog"], n.math("MULTIPLY", fog, 0.94))
        return tree

    def _world(self):
        n = Nodes(self.scene.world.node_tree)
        n.tree.nodes.clear()
        d = n.add("ShaderNodeTexCoord", out="Generated")
        air = n.tree.nodes.new("ShaderNodeGroup")
        air.node_tree = self.air
        n.put(air.inputs["Dir"], d)
        color = air.outputs["Sky"]
        time = self.time
        if not self.studio:
            z = n.add("ShaderNodeSeparateXYZ", {0: d}, 2)
            spread = n.math("DIVIDE", 1.0, n.math("ADD", n.math("MAXIMUM", z, 0.0), 0.14))
            flat = n.vec("SCALE", n.vec("MULTIPLY", d, (1, 1, 0)), scale=spread)
            self.drift = n.add("ShaderNodeCombineXYZ", {0: n.value("cloud_x")})
            p = n.vec("ADD", flat, self.drift)
            shape = n.noise(p, 0.55, 7.0, 0.56)
            lit = n.noise(n.vec("ADD", p, tuple(self.toward * (0.16, 0.16, 0))), 0.55, 7.0, 0.56)
            edge = 0.66 - 0.32 * time["cloud"]
            cover = n.math("MULTIPLY", n.range(shape, edge, edge + 0.13), n.range(z, 0.015, 0.2))
            bright = n.math("ADD", 0.62, n.math("MULTIPLY", n.math("SUBTRACT", shape, lit), 4.0), clamp=True)
            white = linear(time["sun"]) * 0.55 + linear(time["level"]) * 0.5
            white = white * time["gain"] * (0.75 if time["cloud"] > 0.9 else 1.0)
            cloud = n.mix(bright, rgba(white * 0.42 + linear(time["up"]) * 0.2), rgba(white))
            color = n.mix(n.math("MULTIPLY", cover, 0.92), color, cloud)
            near = n.vec("DOT_PRODUCT", n.vec("NORMALIZE", d), tuple(self.toward))
            disc = n.math("MULTIPLY", n.range(near, 0.99955, 0.99975), n.math("SUBTRACT", 1.0, cover))
            color = n.vec("ADD", color, n.vec("SCALE", rgba(linear(time["sun"]))[:3], scale=n.math(
                "MULTIPLY", disc, 1.2 if time["stars"] else 0.0 if time["cloud"] > 0.9 else 5.0)))
            if time["stars"]:
                stars = n.add("ShaderNodeTexVoronoi", {"Vector": d, "Scale": 95.0}, "Distance")
                stars = n.math("MULTIPLY", n.range(stars, 0.07, 0.0), n.range(z, 0.04, 0.4))
                stars = n.math("MULTIPLY", stars, n.math("SUBTRACT", 1.0, cover))
                color = n.vec("ADD", color, n.vec("SCALE", (0.8, 0.9, 1.0), scale=stars))
        lit = n.math("ADD", 1.0, n.math("MULTIPLY", n.value("flash"), 1.5))
        back = n.add("ShaderNodeBackground", {0: color, 1: lit})
        n.put(n.tree.nodes.new("ShaderNodeOutputWorld").inputs[0], back)

    def _lights(self):
        def sun(name, toward, color, energy, angle, shadow):
            data = bpy.data.lights.new(name, "SUN")
            data.color, data.energy, data.angle, data.use_shadow = color, energy, angle, shadow
            obj = bpy.data.objects.new(name, data)
            obj.rotation_euler = Vector([float(-c) for c in toward]).to_track_quat("-Z", "Y").to_euler()
            self.scene.collection.objects.link(obj)
            return obj

        time = self.time
        sun("sun", self.toward, linear(time["sun"]), time["power"], time["soft"], True)
        # Light bounced from the ground and sky keeps the dark side of an animal readable.
        x, y, _ = self.toward
        fill = linear(time["up"]) * 0.6 + linear(time["level"]) * 0.4
        sun("fill", (-x * 0.6 + 0.2, -abs(y) - 0.5, 0.55), fill / fill.max(), time["fill"] * 1.6, 1.0, False)
        sun("rim", (-x, 0.9, 0.5), linear(time["glow"]), time["fill"] * 1.4, 0.3, False)
        # Lightning strikes behind the action and draws the outline of an animal.
        self.bolt = sun("bolt", (0.35, 0.85, 0.55), (0.8, 0.9, 1.0), 0.0, 0.02, True) if self.flashes else None

    def _finish_picture(self):
        scene = self.scene
        scene.view_settings.look = "AgX - Medium High Contrast"
        scene.view_settings.exposure = 0.45
        scene.use_nodes = True
        tree = scene.node_tree
        tree.nodes.clear()
        layers = tree.nodes.new("CompositorNodeRLayers")
        glare = tree.nodes.new("CompositorNodeGlare")
        glare.glare_type, glare.quality = "BLOOM", "HIGH"
        for key, value in (("Threshold", 1.0), ("Strength", 0.35), ("Size", 0.55), ("Smoothness", 0.5)):
            if key in glare.inputs:
                glare.inputs[key].default_value = value
        out = tree.nodes.new("CompositorNodeComposite")
        rich = tree.nodes.new("CompositorNodeHueSat")
        rich.inputs["Saturation"].default_value = 1.18
        tree.links.new(layers.outputs[0], rich.inputs["Image"])
        tree.links.new(rich.outputs[0], glare.inputs[0])
        tree.links.new(glare.outputs[0], out.inputs[0])

    # ------------------------------------------------ materials

    def hazy(self, material):
        """Add the air between the camera and a surface to a finished material."""
        tree = material.node_tree
        out = next((x for x in tree.nodes if x.type == "OUTPUT_MATERIAL" and x.is_active_output), None)
        # Blended materials keep their holes open; haze would fill them.
        blended = material.surface_render_method == "BLENDED"
        if out is None or not out.inputs[0].is_linked or blended or material.get("hazy"):
            return material
        material["hazy"] = True
        n = Nodes(tree)
        shader = out.inputs[0].links[0].from_socket
        air = tree.nodes.new("ShaderNodeGroup")
        air.node_tree = self.air
        n.put(air.inputs["Dir"], n.vec("SCALE", n.add("ShaderNodeNewGeometry", out="Incoming"), scale=-1.0))
        n.put(air.inputs["Distance"], n.add("ShaderNodeCameraData", out="View Distance"))
        veil = n.add("ShaderNodeEmission", {0: air.outputs["Haze"], 1: 1.0})
        seen = n.add("ShaderNodeLightPath", out="Is Camera Ray")
        n.put(out.inputs[0], n.add("ShaderNodeMixShader", {
            0: n.math("MULTIPLY", air.outputs["Fog"], seen), 1: shader, 2: veil}))
        return material

    def adopt(self, material, hide=False):
        """Fit an imported material into the scene: haze, and a tint from the object.
        ``hide``: animal skin, which must not shine like plastic once smoothed."""
        if not material or not material.use_nodes or material.get("hazy"):
            return
        material.use_backface_culling = material.use_backface_culling_shadow = False
        tree = material.node_tree
        for node in list(tree.nodes):
            if node.type != "BSDF_PRINCIPLED":
                continue
            n, base = Nodes(tree), node.inputs["Base Color"]
            source = base.links[0].from_socket if base.is_linked else tuple(base.default_value)
            tint = tree.nodes.new("ShaderNodeObjectInfo").outputs["Color"]
            n.put(base, n.mix(1.0, source, tint, "MULTIPLY"))
            rough = node.inputs["Roughness"]
            if hide and not rough.is_linked:
                rough.default_value = max(0.62, rough.default_value)
        self.hazy(material)

    def matte(self, name, rough=0.85, leaf=0.0, soft=0.0):
        """Colours from the mesh; ``leaf`` lets light through, ``soft`` turns normals up."""
        mat = bpy.data.materials.new(name)
        mat.use_nodes = True
        mat.node_tree.nodes.clear()
        n = Nodes(mat.node_tree)
        color = n.attr("tint")
        random = n.add("ShaderNodeObjectInfo", out="Random")
        color = n.vec("SCALE", color, scale=n.math("ADD", 0.82, n.math("MULTIPLY", random, 0.36)))
        inputs = {"Base Color": color, "Roughness": rough, "Specular IOR Level": 0.2}
        if soft:
            normal = n.add("ShaderNodeNewGeometry", out="Normal")
            inputs["Normal"] = n.vec("NORMALIZE", n.vec("ADD", n.vec("SCALE", normal, scale=1 - soft), (0, 0, soft)))
        shader = n.add("ShaderNodeBsdfPrincipled", inputs)
        if leaf:
            through = n.add("ShaderNodeBsdfTranslucent", {0: color})
            shader = n.add("ShaderNodeMixShader", {0: leaf, 1: shader, 2: through})
        n.put(n.tree.nodes.new("ShaderNodeOutputMaterial").inputs[0], shader)
        return self.hazy(mat)

    # ------------------------------------------------ ground and plants

    def height(self, x, y):
        """Ground level: flat where the action is, hills around it, mountains far off."""
        x, y = np.asarray(x, float), np.asarray(y, float)
        r = np.hypot(x - self.centre[0], y - self.centre[1])
        p = np.stack([x, y, np.zeros_like(x)], -1)
        seed = self.seed % 97
        flat = self.reach + 12
        hills = (fbm(p, 0.021, 3, seed) - 0.42) * self.place["hills"] * 2 * smooth(flat, flat + 90, r)
        ridge = 1 - np.abs(2 * fbm(p, 0.0062, 4, seed + 5) - 1)
        return hills + ridge**2 * self.place["peaks"] * smooth(170, 420, r)

    def tone(self, x, y):
        p = np.stack([np.asarray(x, float), np.asarray(y, float), np.zeros(np.shape(x))], -1)
        w = smooth(0.32, 0.68, fbm(p, 0.13, 3, 11))[..., None]
        return self.tones[0] * (1 - w) + self.tones[1] * w

    def _ground(self):
        rings, spokes = 120, 200
        r = np.concatenate([[0.0], np.geomspace(0.6, 1100, rings - 1)])
        a = np.arange(spokes) / spokes * TAU
        x = self.centre[0] + r[:, None] * np.cos(a)
        y = self.centre[1] + r[:, None] * np.sin(a)
        z = self.height(x, y)
        color = self.tone(x, y)
        if self.place["peaks"]:  # bare rock on the mountains
            bare = smooth(18, 60, z)[..., None] * 0.6
            color = color * (1 - bare) + linear("#6d6a66") * bare
        verts = np.stack([x, y, z], -1).reshape(-1, 3)
        mat = bpy.data.materials.new("ground")
        mat.use_nodes = True
        mat.node_tree.nodes.clear()
        n = Nodes(mat.node_tree)
        base = n.attr("tint")
        at = n.add("ShaderNodeNewGeometry", out="Position")
        inputs = {"Roughness": 0.92, "Specular IOR Level": 0.15}
        if not self.studio:
            speck = n.noise(at, 2.6, 6.0, 0.62)
            grain = n.noise(at, 19.0, 4.0, 0.6)
            tone = n.math("ADD", 0.55, n.math("ADD", n.math("MULTIPLY", speck, 0.6), n.math("MULTIPLY", grain, 0.3)))
            base = n.vec("SCALE", base, scale=tone)
            relief = n.math("ADD", speck, n.math("MULTIPLY", grain, 0.25))
            if self.place is PLACES["desert"]:
                wave = n.add("ShaderNodeTexWave", {"Vector": at, "Scale": 1.1, "Distortion": 5.0,
                                                   "Detail": 2.0, "Detail Scale": 0.6}, 1)
                relief = n.math("ADD", n.math("MULTIPLY", relief, 0.5), n.math("MULTIPLY", wave, 0.45))
            bump = {"Height": relief, "Strength": 0.42, "Distance": 0.16}
            if self.wet:  # puddles hold the sky
                pool = n.range(n.noise(at, 0.42, 3.0, 0.5), 0.6, 0.64)
                base = n.vec("SCALE", base, scale=n.math("SUBTRACT", 0.8, n.math("MULTIPLY", pool, 0.45)))
                bump["Strength"] = n.math("MULTIPLY", n.math("SUBTRACT", 1.0, pool), 0.42)
                inputs["Roughness"] = n.math("SUBTRACT", 0.92, n.math("MULTIPLY", pool, 0.84))
                inputs["Specular IOR Level"] = n.math("ADD", 0.08, n.math("MULTIPLY", pool, 0.42))
            inputs["Normal"] = n.add("ShaderNodeBump", bump)
        inputs["Base Color"] = base
        shader = n.add("ShaderNodeBsdfPrincipled", inputs)
        n.put(n.tree.nodes.new("ShaderNodeOutputMaterial").inputs[0], shader)
        self.hazy(mat)
        make_mesh("ground", verts, [grid_faces(rings, spokes, wrap=True)], [mat],
                  colors={"tint": color.reshape(-1, 3)})

    def _free(self, points, clear):
        """Which points stay out of the actors' way and of the camera's view of them."""
        ok = np.ones(len(points), bool)
        for spots, room in ((self.feet, clear), (self.eyes, clear + 1.5)):
            if len(spots):
                gap = np.linalg.norm(points[:, None] - spots[None], axis=2).min(axis=1)
                ok &= gap > room
        return ok

    def _spots(self, count, near, far, clear, power=1.6):
        """Random places around the action, denser close to it."""
        found = np.empty((0, 2))
        for _ in range(12):
            r = near + (far - near) * self.rng.random(count * 2) ** power
            a = self.rng.random(count * 2) * TAU
            p = self.centre + np.stack([np.cos(a), np.sin(a)], 1) * (r + self.reach * self.rng.random(count * 2))[:, None]
            found = np.concatenate([found, p[self._free(p, clear)]])
            if len(found) >= count:
                break
        return found[:count]

    def _plants(self, kind, count, near, far, tall, dark, light, bark, amount=1.0):
        count = round(count * amount)
        if not count:
            return
        dark, light, bark = (linear(c) for c in (dark, light, bark))
        small = kind in ("fern", "bush", "rock")
        mat = self.matte(kind, 0.9 if kind == "rock" else 0.75, 0.0 if kind in ("rock", "cactus") else 0.28)
        shapes = []
        for _ in range(4):
            options = {"snow": 0.6} if kind == "conifer" and self.place is PLACES["snow"] else {}
            v, f, c = plants.KINDS[kind](self.rng, dark, light, bark, height=1.0, **options)
            obj = make_mesh(kind, v, [f], [mat], colors={"tint": c}, smooth=False)
            shapes.append(obj.data)
            bpy.data.objects.remove(obj)
        clear = self.width * (0.6 if small else 0.9) + (0.4 if small else 0.3 * tall[1])
        for x, y in self._spots(count, near, far, clear):
            size = self.rng.uniform(*tall)
            obj = bpy.data.objects.new(kind, shapes[self.rng.integers(len(shapes))])
            obj.location = (x, y, float(self.height(x, y)) - 0.01 * size)
            obj.rotation_euler = (0, 0, self.rng.random() * TAU)
            obj.scale = (size,) * 3
            self.scene.collection.objects.link(obj)

    def _front(self, amount):
        """Low plants between the camera and the action. They sweep past when the camera
        travels and give the picture depth, but stay below the animals' feet in frame."""
        kinds = [k for k in self.place["plants"] if k[0] in ("fern", "bush", "rock")]
        if not kinds or not amount or not self.views:
            return
        meshes = {k[0]: [m for m in bpy.data.meshes if m.name.split(".")[0] == k[0]] for k in kinds}
        rng, placed = self.rng, []
        # Mostly leaves: a plain lump near the lens draws the eye away from the animal.
        likely = np.array([{"fern": 8, "bush": 1, "rock": 1}[k[0]] for k in kinds], float)
        for eye, aim in self.views:
            level = eye[2] - float(self.height(eye[0], eye[1]))
            sight = aim - eye[:2]
            far = float(np.linalg.norm(sight))
            if far < 1e-3 or level <= 0:
                continue
            ahead, side = sight / far, np.array([-sight[1], sight[0]]) / far
            for _ in range(max(1, round(2 * amount))):
                share = rng.uniform(0.25, 0.62)
                spot = eye[:2] + ahead * far * share + side * far * share * rng.uniform(-0.55, 0.55)
                # Under the line from the lens to the ground below the animal.
                tall = min(1.3, 0.62 * level * (1 - share)) * rng.uniform(0.55, 1.0)
                gap = min((np.linalg.norm(spot - q) - r for q, r in placed), default=9e9)
                track = np.linalg.norm(self.feet - spot, axis=1).min()
                if tall < 0.03 or gap < 1.6 * tall or track < 0.5 * self.width + tall:
                    continue
                placed.append((spot, tall))
                kind = kinds[rng.choice(len(kinds), p=likely / likely.sum())][0]
                tall *= 1.0 if kind == "fern" else 0.6
                obj = bpy.data.objects.new(kind, meshes[kind][rng.integers(len(meshes[kind]))])
                obj.location = (*spot, float(self.height(*spot)) - 0.02 * tall)
                obj.rotation_euler, obj.scale = (0, 0, rng.random() * TAU), (tall,) * 3
                self.scene.collection.objects.link(obj)

    def _grass(self, color, tall, thick, amount):
        rng, count = self.rng, int(15000 * thick * amount)
        eyes = self.eyes if len(self.eyes) else self.centre[None]
        origin = eyes[rng.integers(len(eyes), size=count * 2)]
        r = 0.4 + (self.reach + 55) * rng.random(count * 2) ** 1.9
        a = rng.random(count * 2) * TAU
        spots = (origin + np.stack([np.cos(a), np.sin(a)], 1) * r[:, None])[:count]
        far = np.linalg.norm(spots[:, None] - eyes[None, :: max(1, len(eyes) // 12)], axis=2).min(axis=1)
        z = self.height(spots[:, 0], spots[:, 1])
        # Coarser with distance, where single blades would only flicker; short at the lens.
        size = tall * rng.uniform(0.6, 1.2, count) * (1 + far / 40) * (0.35 + 0.65 * smooth(0.5, 3.5, far))
        # Trampled along the path of the animals.
        if len(self.feet):
            gap = np.linalg.norm(spots[:, None] - self.feet[None], axis=2).min(axis=1)
            size *= 0.6 + 0.4 * smooth(0.2 * self.width, 0.9 * self.width, gap)
        tone = 0.45 * self.tone(spots[:, 0], spots[:, 1]) + 0.55 * linear(color) * self.cast
        v, f, c, bend = plants.blades(np.column_stack([spots, z - 0.01]), size, tone, rng)
        obj = make_mesh("grass", v, [f], [self.matte("grass", 0.8, 0.3, 0.6)], colors={"tint": c}, smooth=False)
        self.sway = (obj, v, bend)

    def update(self, t, wind=1.0):
        if self.sway:
            obj, v, bend = self.sway
            gust = np.sin(0.55 * v[:, 0] + 0.35 * v[:, 1] - 2.3 * t) * 0.6 + np.sin(1.7 * v[:, 0] - 1.1 * v[:, 1] - 5.1 * t) * 0.25
            now = v.copy()
            now[:, 0] += bend * (0.10 + 0.17 * gust) * wind
            now[:, 2] -= bend * 0.05 * np.abs(gust) * wind
            move_mesh(obj, now)
        if not self.studio:
            self.scene.world.node_tree.nodes["cloud_x"].outputs[0].default_value = 0.012 * t * wind
        if self.flashes:
            now = flash(t, self.flashes)
            self.bolt.data.energy = 9.0 * now
            for tree in (self.scene.world.node_tree, self.air):
                tree.nodes["flash"].outputs[0].default_value = now


class Cards:
    """Soft squares that face the camera, for dust, flakes and drops."""

    def __init__(self, name, count, color, land, soft=True, density=1.0):
        self.count = count
        corner = np.array([(0, 0), (1, 0), (1, 1), (0, 1)], float)
        faces = np.arange(count * 4).reshape(-1, 4)
        mat = bpy.data.materials.new(name)
        mat.use_nodes = True
        mat.node_tree.nodes.clear()
        n = Nodes(mat.node_tree)
        uv = n.add("ShaderNodeTexCoord", out="UV")
        centre = n.vec("SUBTRACT", uv, (0.5, 0.5, 0))
        shape = n.range(n.vec("LENGTH", centre), 0.5, 0.08 if soft else 0.3)
        info = n.attr("tint")
        parts = n.tree.nodes.new("ShaderNodeSeparateColor")
        n.put(parts.inputs[0], info)
        if soft:
            where = n.vec("ADD", n.vec("SCALE", uv, scale=1.6), n.vec("SCALE", info, scale=40.0))
            shape = n.math("MULTIPLY", shape, n.range(n.noise(where, 1.8, 4.0, 0.6), 0.28, 0.72))
        alpha = n.math("MULTIPLY", n.math("MULTIPLY", shape, parts.outputs[0]), density)
        light = n.add("ShaderNodeEmission", {0: rgba(color), 1: 1.0})
        n.put(n.tree.nodes.new("ShaderNodeOutputMaterial").inputs[0], n.add(
            "ShaderNodeMixShader", {0: alpha, 1: n.add("ShaderNodeBsdfTransparent"), 2: light}))
        mat.surface_render_method = "BLENDED"
        self.obj = make_mesh(name, np.zeros((count * 4, 3)), [faces], [mat], uv=np.tile(corner, (count, 1)),
                             colors={"tint": np.zeros((count * 4, 3))})
        self.obj.visible_shadow = False
        self.corner = corner - 0.5

    def place(self, at, size, alpha, eye_axes, seeds, roll=None, along=None, stretch=1.0):
        """``at`` (n, 3), ``size`` and ``alpha`` (n,); the rest of the cards are hidden."""
        right, up = np.asarray(eye_axes[:, 0]), np.asarray(eye_axes[:, 1])
        n = len(at)
        c = self.corner
        if along is not None:  # drops stretched along their fall
            up = np.asarray(along, float)
            right = np.cross(up, eye_axes[:, 2])
            right = right / np.linalg.norm(right)
        roll = np.zeros(n) if roll is None else roll
        cos, sin = np.cos(roll)[:, None], np.sin(roll)[:, None]
        x, y = c[:, 0] * cos - c[:, 1] * sin, c[:, 0] * sin + c[:, 1] * cos
        verts = np.zeros((self.count, 4, 3))
        verts[:n] = at[:, None] + (x[..., None] * right + y[..., None] * up * stretch) * size[:, None, None]
        tint = np.zeros((self.count, 4, 4), np.float32)
        tint[:n, :, 0] = alpha[:, None]
        tint[:n, :, 1] = seeds[:, None]
        tint[..., 3] = 1
        self.obj.data.attributes["tint"].data.foreach_set("color", tint.ravel())
        move_mesh(self.obj, verts.reshape(-1, 3))


class Dust:
    """Puffs where feet land. Each is a function of its own age, so order is free."""

    LIFE, PER = 1.8, 6

    def __init__(self, land, falls, amount, seed):
        # falls: (time, x, y, size in metres of the animal, strength 0-1)
        self.falls = np.array(falls, float).reshape(-1, 5)
        self.amount = amount
        rng = np.random.default_rng(seed + 77)
        self.random = rng.random((len(self.falls), self.PER, 5))
        snow = land.place is PLACES["snow"]
        # Paler than the ground it rises from, or it could not be seen against it.
        color = land.tones[1] * (0.6 if snow else 0.75) + 0.22
        color = color * (0.45 * land.time["gain"] + 0.6 * linear(land.time["sun"]) * min(1, land.time["power"] / 4.5))
        busiest = max((np.count_nonzero(np.abs(self.falls[:, 0] - f[0]) < self.LIFE) for f in self.falls), default=1)
        self.cards = Cards("dust", max(1, busiest * self.PER), color, land, density=0.75 * min(1.3, amount))

    def update(self, t, axes):
        age = t - self.falls[:, 0]
        live = np.flatnonzero((age > 0) & (age < self.LIFE))
        if not len(live):
            self.cards.place(np.zeros((0, 3)), np.zeros(0), np.zeros(0), axes, np.zeros(0))
            return
        u = np.repeat(age[live] / self.LIFE, self.PER)
        f = np.repeat(self.falls[live], self.PER, 0)
        r = self.random[live].reshape(-1, 5)
        size = f[:, 3]
        out = size * (0.05 + 0.30 * u**0.55 * (0.4 + r[:, 1]))
        a = r[:, 0] * TAU
        grow = size * (0.16 + 0.56 * u**0.6) * (0.6 + 0.8 * r[:, 2])
        at = np.stack([f[:, 1] + np.cos(a) * out, f[:, 2] + np.sin(a) * out,
                       grow * 0.30 + size * 0.12 * u * r[:, 3]], 1)
        alpha = np.minimum(1, u / 0.06) * (1 - u) ** 1.7 * f[:, 4] * (0.5 + 0.5 * r[:, 4])
        self.cards.place(at, grow, alpha, axes, r[:, 3], roll=a + u * 0.6)


class Fall:
    """Snow, ash or rain in a box that travels with the camera."""

    def __init__(self, land, kind, seed):
        rng = np.random.default_rng(seed + 5)
        self.kind = kind
        count = {"snow": 1500, "ash": 700, "rain": 1700}[kind]
        self.box = np.array([18.0, 18.0, 12.0])
        self.base = rng.random((count, 3)) * self.box
        self.random = rng.random((count, 4))
        shade = {"snow": 1.0, "ash": 0.16, "rain": 0.75}[kind]
        color = (linear(land.time["level"]) * 0.7 + 0.35 * land.time["gain"]) * shade
        self.cards = Cards(kind, count, color, land, soft=False, density={"rain": 0.3}.get(kind, 0.9))

    def update(self, t, eye, axes):
        r = self.random
        if self.kind == "rain":
            speed = np.array([1.6, 0.4, -10.5])
            size, along, stretch = 0.012 + 0.008 * r[:, 0], speed / np.linalg.norm(speed), 38.0
            move = speed * t
        else:
            size, along, stretch = 0.018 + 0.03 * r[:, 0] ** 2, None, 1.0
            fall = np.stack([0.5 + 0.3 * r[:, 1], 0.2 * r[:, 2], -0.8 - 0.7 * r[:, 3]], 1)
            sway = np.stack([np.sin(TAU * (0.4 * t + r[:, 1])), np.cos(TAU * (0.33 * t + r[:, 2])), 0 * r[:, 0]], 1)
            move = fall * t + 0.14 * sway
        near = (self.base + move - eye + self.box / 2) % self.box - self.box / 2
        away = np.linalg.norm(near, axis=1)
        alpha = smooth(*((1.6, 4.0) if self.kind == "rain" else (0.5, 1.4)), away) * smooth(9.0, 6.0, away)
        self.cards.place(near + eye, size, alpha, axes, r[:, 3], along=along, stretch=stretch)
