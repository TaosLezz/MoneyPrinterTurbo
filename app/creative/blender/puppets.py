"""Imported .glb models as puppets: every pose is set from the time alone.

Blender's own animation is read once into arrays and removed. Setting bones from the
arrays lets two actions blend, copies of a model run out of step, and frames render in
any order.
"""

import math

import bpy
import gait
import numpy as np
from mathutils import Matrix

SAMPLES = 32  # poses measured in one loop
# Apple's matrix library raises false alarms for ordinary float32 products.
np.seterr(divide="ignore", over="ignore", invalid="ignore")


def points(meshes):
    """World positions of every vertex as posed now: (n, 3)."""
    deps = bpy.context.evaluated_depsgraph_get()
    found = []
    for obj in meshes:
        shown = obj.evaluated_get(deps)
        mesh = shown.to_mesh()
        co = np.empty(len(mesh.vertices) * 3, np.float32)
        mesh.vertices.foreach_get("co", co)
        shown.to_mesh_clear()
        m = np.array(shown.matrix_world)
        found.append(co.reshape(-1, 3) @ m[:3, :3].T + m[:3, 3])
    return np.concatenate(found)


def _nlerp(a, b, w):
    b = np.where((a * b).sum(-1, keepdims=True) < 0, -b, b)
    q = a * (1 - w) + b * w
    return q / np.maximum(np.linalg.norm(q, axis=-1, keepdims=True), 1e-9)


class Pose:
    """Location, rotation and scale of every part, and shape key values."""

    __slots__ = ("place", "turn", "size", "keys")

    def __init__(self, place, turn, size, keys):
        self.place, self.turn, self.size, self.keys = place, turn, size, keys

    def blend(self, other, w):
        lerp = lambda a, b: a * (1 - w) + b * w  # noqa: E731
        return Pose(lerp(self.place, other.place), _nlerp(self.turn, other.turn, w),
                    lerp(self.size, other.size), lerp(self.keys, other.keys))


class Model:
    """One imported file, its actions as arrays, and what they reveal about its gait."""

    def __init__(self, name, path, tracks, turn=None, smooth=None):
        self.name = name
        before = set(bpy.data.objects)
        # The default heuristic gives some rigs bones of almost no length, which throws
        # parts fixed to them out of place.
        options = {"filepath": path, "bone_heuristic": "TEMPERANCE"}
        if "disable_bone_shape" in bpy.ops.import_scene.gltf.get_rna_type().properties:
            options["disable_bone_shape"] = True
        bpy.ops.import_scene.gltf(**options)
        fresh = [o for o in bpy.data.objects if o not in before]
        extra = bpy.data.collections.get("glTF_not_exported")
        drop = [o for o in fresh if o.type in ("LIGHT", "CAMERA") or (extra and o.name in extra.objects)]
        self.objects = [o for o in fresh if o not in drop]
        for obj in drop:
            for child in obj.children:
                if child in self.objects:
                    child.parent = obj.parent
            bpy.data.objects.remove(obj)
        self.root = bpy.data.objects.new(name, None)
        bpy.context.scene.collection.objects.link(self.root)
        for obj in self.objects:
            if obj.parent is None:
                obj.parent = self.root
        self.meshes = [o for o in self.objects if o.type == "MESH"]
        if not self.meshes:
            raise ValueError(f"{name}: no mesh in the file")
        self._read(tracks)
        skin = [o for o in self.meshes if any(m.type == "ARMATURE" for m in o.modifiers)
                and not o.data.shape_keys]
        if smooth is None:  # a coarse animal of one skin gains; a robot of parts would melt
            size = sum(len(o.data.polygons) for o in self.meshes)
            smooth = int(len(skin) == len(self.meshes) and size < 12000)
        self.smoothed = bool(smooth)
        if smooth:
            self._weld(skin)
        self._measure(turn)
        for obj in skin if smooth else ():
            obj.modifiers.new("smooth", "SUBSURF").render_levels = smooth
            obj.modifiers["smooth"].levels = smooth

    # ------------------------------------------------ reading

    def _parts(self, objects):
        """[(object, bone or None)] and the shape key blocks, in a fixed order."""
        parts = []
        for obj in objects:
            parts.append((obj, None))
            if obj.type == "ARMATURE":
                parts += [(obj, bone) for bone in obj.pose.bones]
        keys = [block for obj in objects if obj.type == "MESH" and obj.data.shape_keys
                for block in obj.data.shape_keys.key_blocks]
        return parts, keys

    def _read(self, tracks):
        parts, keys = self._parts(self.objects)
        spot = {(o.name, b.name if b else None): i for i, (o, b) in enumerate(parts)}
        key_spot = {(b.id_data.name, b.name): i for i, b in enumerate(keys)}
        things = [b or o for o, b in parts]
        for thing in things:
            if thing.rotation_mode != "QUATERNION":
                turn = thing.matrix_basis.to_quaternion()
                thing.rotation_mode = "QUATERNION"
                thing.rotation_quaternion = turn
        self.rest = Pose(np.array([x.location for x in things], float),
                         np.array([x.rotation_quaternion for x in things], float),
                         np.array([x.scale for x in things], float),
                         np.array([b.value for b in keys], float))
        fps = bpy.context.scene.render.fps
        self.moving_objects = set()
        owners = []
        for obj in self.objects:
            owners.append((obj, obj.animation_data, obj.name))
            if obj.type == "MESH" and obj.data.shape_keys:
                owners.append((None, obj.data.shape_keys.animation_data, obj.data.shape_keys.name))
        self.actions, self.seconds = {}, {}
        for name, title in tracks.items():
            curves = []
            for obj, data, owner in owners:
                for track in data.nla_tracks if data else ():
                    if track.name != title and not (len(track.name) > 55 and title.startswith(track.name)):
                        continue
                    strip = track.strips[0]
                    layer = strip.action.layers[0].strips[0]
                    if bag := layer.channelbag(strip.action_slot):
                        curves.append((obj, owner, strip.action.frame_range, list(bag.fcurves)))
            if not curves:
                continue
            first = min(r[0] for _, _, r, _ in curves)
            last = max(r[1] for _, _, r, _ in curves)
            count = max(2, math.ceil((last - first) / fps * 60) + 1)
            frames = np.linspace(first, last, count)
            place, turn, size, value = (np.repeat(a[None], count, 0) for a in (
                self.rest.place, self.rest.turn, self.rest.size, self.rest.keys))
            for obj, owner, _, fcurves in curves:
                for curve in fcurves:
                    path = curve.data_path
                    line = [curve.evaluate(f) for f in frames]
                    if obj is None:
                        block = path.split('"')[1] if '"' in path else ""
                        if (owner, block) in key_spot:
                            value[:, key_spot[owner, block]] = line
                        continue
                    bone, prop = None, path
                    if path.startswith('pose.bones["'):
                        bone, prop = path[len('pose.bones["') :].rsplit('"].', 1)
                        bone = bone.replace('\\"', '"').replace("\\\\", "\\")
                    i = spot.get((owner, bone))
                    into = {"location": place, "rotation_quaternion": turn, "scale": size}.get(prop)
                    if i is None or into is None:
                        continue
                    into[:, i, curve.array_index] = line
                    if bone is None:
                        self.moving_objects.add(i)
            turn /= np.maximum(np.linalg.norm(turn, axis=-1, keepdims=True), 1e-9)
            for k in range(1, count):  # the short way round between samples
                flip = (turn[k] * turn[k - 1]).sum(-1) < 0
                turn[k][flip] *= -1
            self.actions[name] = Pose(place, turn, size, value)
            self.seconds[name] = max(1e-3, (last - first) / fps)
        for _, data, _ in owners:
            if data:
                for track in list(data.nla_tracks):
                    data.nla_tracks.remove(track)
                data.action = None

    def pose(self, name, phase):
        if name is None or name not in self.actions:
            return self.rest
        data = self.actions[name]
        x = phase * (len(data.place) - 1)
        i = min(int(x), len(data.place) - 2)
        a, b = (Pose(data.place[k], data.turn[k], data.size[k], data.keys[k]) for k in (i, i + 1))
        return a.blend(b, x - i)

    def _weld(self, objects):
        """Join the corners a flat-shaded export keeps apart, or smoothing tears them open."""
        import bmesh

        for mesh in {o.data for o in objects}:
            work = bmesh.new()
            work.from_mesh(mesh)
            size = max((max(v.co) for v in work.verts), default=1) - min((min(v.co) for v in work.verts), default=0)
            bmesh.ops.remove_doubles(work, verts=work.verts, dist=1e-4 * size)
            work.to_mesh(mesh)
            work.free()
            if "custom_normal" in mesh.attributes:
                mesh.attributes.remove(mesh.attributes["custom_normal"])
            mesh.shade_smooth()

    # ------------------------------------------------ measuring

    def _measure(self, turn):
        own = Puppet(self, self.root, self.objects)
        view = bpy.context.view_layer
        travel, self.landings, self.reach, self.drift, self.course = {}, {}, {}, {}, {}

        def sample(name, count):
            shots = []
            for k in range(count + 1):
                own.apply(self.pose(name, k / count))
                view.update()
                shots.append(points(self.meshes))
            return np.array(shots)

        still = gait.choose({n: gait.Clip(n, s) for n, s in self.seconds.items()}, 0)
        own.apply(self.pose(still, 0.0))
        view.update()
        stand = points(self.meshes)
        low, high = stand.min(axis=0), stand.max(axis=0)
        self.height = float(high[2] - low[2])
        self.floor = float(low[2])
        self.middle = (low + high)[:2] / 2
        named = any(gait.TRAVEL.search(n) for n in self.actions)
        for name in self.actions:
            if gait.FINAL.search(name) or gait.STILL.search(name) or "jump" in name:
                continue
            if named and not gait.TRAVEL.search(name):
                continue
            found = gait.cycle(sample(name, SAMPLES), self.height, bool(gait.RUN.search(name)))
            if found.travel is None:
                continue
            reach = float(np.linalg.norm(found.travel))
            if not named and not found.drift.any() and reach < 0.6 * self.height:
                continue  # shuffling feet in an attack or a dance
            travel[name], self.reach[name] = found.travel, reach
            self.landings[name], self.course[name] = found.landings, found.course
            if found.drift.any():
                self.drift[name] = found.drift
        best = max((n for n in travel if gait.TRAVEL.search(n)), key=lambda n: self.reach[n], default=None)
        self.front = float(turn) - 90 if turn is not None else gait.front(travel.get(best))
        ahead = np.array([math.cos(math.radians(self.front)), math.sin(math.radians(self.front))])
        flat = stand[:, :2] - self.middle
        self.length = float(np.ptp(flat @ ahead))
        self.width = float(np.ptp(flat @ np.array([-ahead[1], ahead[0]])))
        # Where a close-up looks: the front end of a long animal, the top of an upright one.
        first = flat @ ahead
        if self.length > 1.2 * self.width:
            face = stand[first > first.max() - 0.16 * self.length]
        else:
            face = stand[stand[:, 2] > high[2] - 0.24 * self.height]
        self.head = (float(((face[:, :2] - self.middle) @ ahead).mean()), float(face[:, 2].mean()) - self.floor)
        own.apply(self.pose(still, 0.0))
        self.used = False

    def clips(self, scale):
        return {n: gait.Clip(n, s, self.reach.get(n, 0) * scale, self.course.get(n, (0.0, 1.0)))
                for n, s in self.seconds.items()}

    def puppet(self):
        """The imported objects themselves the first time, then copies that share meshes."""
        if not self.used:
            self.used = True
            return Puppet(self, self.root, self.objects)
        copies = {self.root: self.root.copy()}
        for obj in self.objects:
            copies[obj] = obj.copy()
            if obj.type == "MESH" and obj.data.shape_keys:
                copies[obj].data = obj.data.copy()
        for old, new in copies.items():
            bpy.context.scene.collection.objects.link(new)
            if old.parent in copies:
                new.parent = copies[old.parent]
                new.matrix_parent_inverse = old.matrix_parent_inverse
            for modifier in new.modifiers:
                if getattr(modifier, "object", None) in copies:
                    modifier.object = copies[modifier.object]
        return Puppet(self, copies[self.root], [copies[o] for o in self.objects])


class Puppet:
    """One copy of a model in the scene."""

    def __init__(self, model, root, objects):
        self.model, self.root, self.objects = model, root, objects
        self.parts, self.keys = model._parts(objects)

    def apply(self, pose):
        moving = self.model.moving_objects
        for i, (obj, bone) in enumerate(self.parts):
            if bone is None and i not in moving:
                continue
            thing = bone or obj
            thing.location = pose.place[i]
            thing.rotation_quaternion = pose.turn[i]
            thing.scale = pose.size[i]
        for block, value in zip(self.keys, pose.keys):
            block.value = value

    def stand(self, at, heading, scale, lean=0.0, drift=(0.0, 0.0)):
        """Feet at a point, facing ``heading`` radians, resized by ``scale``."""
        model = self.model
        middle = Matrix.Translation((-model.middle[0] - drift[0], -model.middle[1] - drift[1], -model.floor))
        # The lean is about the direction of travel, so it is applied before the heading.
        spin = Matrix.Rotation(-math.radians(model.front), 4, "Z")
        tilt = Matrix.Rotation(lean, 4, "X")
        turn = Matrix.Rotation(heading, 4, "Z")
        self.root.matrix_world = (
            Matrix.Translation([float(x) for x in at]) @ turn @ tilt @ spin
            @ Matrix.Scale(scale, 4) @ middle
        )

    def play(self, mix):
        """Apply [(action, phase, weight)]; returns the root motion to take away."""
        pose, total, drift = None, 0.0, np.zeros(2)
        for name, phase, weight in mix:
            part = self.model.pose(name, phase)
            total += weight
            pose = part if pose is None else pose.blend(part, weight / total)
            drift += np.asarray(self.model.drift.get(name, (0, 0))) * phase * weight
        self.apply(pose)
        return drift

    def hide(self, hidden):
        for obj in self.objects:
            obj.hide_render = hidden
