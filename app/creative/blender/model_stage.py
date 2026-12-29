"""Draws the model_stage kit. Parameters are documented in kits/model_stage.py."""

import json
import math
import os

import bpy
import camera as framing
import gait
import motionlib as ml
import numpy as np
from landscape import Dust, Fall, Land
from mathutils import Matrix
from oceanlib import TAU, linear, rgba
from puppets import Model


HEAVY = 2.2  # metres: only animals this tall make the ground sound


class Beast:
    """One animal: where it is, what it plays and when its feet land."""

    def __init__(self, actor, model, scale, track, timeline):
        self.actor, self.model, self.scale = actor, model, scale
        self.track, self.timeline = track, timeline
        self.puppet = model.puppet()
        self.height = model.height * scale
        self.length = max(model.length * scale, 0.4 * self.height)
        if actor["tint"]:
            for obj in self.puppet.objects:
                obj.color = rgba(linear(actor["tint"]))

    def shown(self, t):
        a = self.actor
        return a["appear"] <= t + 1e-6 and (a["vanish"] is None or t < a["vanish"])

    def update(self, t, land):
        here = self.shown(t)
        self.puppet.hide(not here)
        if not here:
            return
        at, turn, lean = self.track(t)
        drift = self.puppet.play(self.timeline(t))
        at = at + [0, 0, float(land.height(at[0], at[1]))]
        self.puppet.stand(at, turn, self.scale, lean, drift)

    def falls(self, duration):
        """[(time, x, y)] of its footfalls in the scene, for dust and shaking."""
        model, found = self.model, []
        spin = -math.radians(model.front)
        for t, x, y in self.timeline.footfalls(model.landings):
            if not 0 <= t <= duration + 1 or not self.shown(t):
                continue
            at, turn, _ = self.track(t)
            if at[2] > 0.1 * self.height:
                continue
            a, (mx, my) = turn + spin, model.middle
            dx, dy = (x - mx) * self.scale, (y - my) * self.scale
            found.append((t, at[0] + dx * math.cos(a) - dy * math.sin(a),
                          at[1] + dx * math.sin(a) + dy * math.cos(a)))
        return found


def wander(seed, size, spacing):
    """Slow drift of one animal within a herd, so the group never looks rigid."""
    a, b, c, d = np.random.default_rng(seed).random(4)

    def offset(t):
        return np.stack([np.sin(TAU * (0.07 * t * (0.7 + a) + b)), np.sin(TAU * (0.09 * t * (0.7 + c) + d))], 1) * (
            min(0.25 * spacing, 0.6 * size))

    return offset


def cast(ctx):
    """Every animal of the shot, herds spread out, and the props."""
    p, library, loaded, beasts = ctx["params"], ctx["models"], {}, []

    def load(name, smooth=None):
        if (name, smooth) not in loaded:
            entry = library[name]
            loaded[name, smooth] = Model(name, entry["path"], entry["tracks"], entry["turn"], smooth)
        return loaded[name, smooth]

    for number, actor in enumerate(p["actors"]):
        model = load(actor["model"], actor["smooth"])
        rng = np.random.default_rng([ctx["seed"], number])
        tall = actor["height"] or library[actor["model"]]["height"] or 1.7
        base = tall / model.height
        gap = np.array([model.length, model.length]) * base * 0.75
        spread = actor["spread"] or [model.length * base * 1.4 * math.sqrt(actor["count"])] * 2
        for k, offset in enumerate(gait.herd(actor["count"], spread, gap, rng)):
            leads = k == 0
            scale = base * (1 if leads else rng.uniform(0.86, 1.08))
            move = None if actor["count"] == 1 else wander([ctx["seed"], number, k], tall, np.linalg.norm(gap))
            path = actor["path"]
            if actor["pace"] == "natural":  # the herd keeps the leader's times
                path = gait.own_pace(path, model.clips(base), actor["moves"])
            track = gait.Track(path, ctx["duration"], actor["heading"], actor["facing"],
                               (*offset, 0), move)
            late = 0 if leads else rng.uniform(0, 0.35)
            moves = [{**m, "t": m["t"] + (late if m["t"] else 0)} for m in actor["moves"]]
            line = gait.Timeline(model.clips(scale), track, moves, ctx["duration"], 0 if leads else rng.random())
            beasts.append(Beast(actor, model, scale, track, line))
    props = []
    for number, prop in enumerate(p["props"]):
        model = load(prop["model"])
        rng = np.random.default_rng([ctx["seed"], 1000 + number])
        tall = prop["height"] or library[prop["model"]]["height"] or 1.7
        for k in range(prop["count"]):
            r, a = prop["spread"] / 2 * math.sqrt(rng.random()), rng.random() * TAU
            alone = prop["count"] == 1
            at = np.array(prop["at"], float) + ([0, 0, 0] if alone else [r * math.cos(a), r * math.sin(a), 0])
            turn = math.radians(prop["heading"]) + (0 if alone else rng.random() * TAU)
            props.append((model.puppet(), at, turn, tall / model.height * (1 if alone else rng.uniform(0.75, 1.2))))
    return beasts, props, loaded


class Lens:
    """The camera: its own keys, or the framing the storyboard's camera asks for."""

    def __init__(self, ctx, beasts):
        p, shot = ctx["params"], ctx["shot"]["camera"]
        self.p, self.duration = p, ctx["duration"]
        self.group = [b for b in beasts if b.actor["id"] == p["focus"]]
        self.focus = self.group[0]
        self.leader = next((b for b in beasts if b.actor["id"] == p["follow"]), None)
        self.lens = p["lens_mm"] or shot["lens_mm"]
        aspect = ctx["width"] / ctx["height"]
        self.path = None
        if not p["camera"]:
            self.path = self._frame({**shot, "lens_mm": self.lens}, aspect)
        else:
            self.eye = [(k["t"], k["at"]) for k in p["camera"]]
            self.look = [(k["t"], k["look"]) for k in p["camera"]]
        self.shakes = []

    # Share of the frame's width the whole animal, or its head, takes up.
    WHOLE = {"establishing": 0.42, "wide": 0.68, "medium": 0.98}
    HEAD = {"close_up": 0.62, "extreme_close_up": 1.0}

    def _frame(self, shot, aspect):
        beast, size = self.focus, shot["size"]
        tall, long = beast.height, beast.length
        times = np.arange(0, self.duration + 1.2, 1 / 6)
        if size in self.HEAD:
            ahead, up = (x * beast.scale for x in beast.model.head)
            radius, fill = max(0.24 * tall, 0.1 * long), self.HEAD[size]
        else:
            # A long animal seen from its side needs its length in the frame, one that
            # comes towards the camera only its height.
            turn = beast.track(self.duration / 2)[1]
            seen = abs(math.cos(turn)) * long + abs(math.sin(turn)) * beast.model.width * beast.scale
            ahead, up = 0.0, 0.52 * tall
            # Of a herd most must be in the picture, without shrinking it to dots.
            middle = np.array([b.track(self.duration / 2)[0] for b in self.group])
            seen += 0.6 * float(np.ptp(middle[:, 0]))
            radius, fill = 0.5 * max(0.92 * tall, 0.9 * seen), self.WHOLE[size]
        subject = []
        for t in times:
            turn = beast.track(t)[1]
            who = [beast] if size in self.HEAD else self.group
            at = np.mean([self.smooth(b, t) for b in who], axis=0)
            at = at + [ahead * math.cos(turn), ahead * math.sin(turn), up]
            subject.append((float(t), at.tolist()))
        path = framing.rig(shot, self.duration, subject, radius, fill=fill, aspect=aspect, floor=0.1 * tall)
        if aspect < 1:
            # On land the lower part of a tall picture is bare ground. Lifting the camera
            # moves the animal down to the middle and gives the space to trees and sky.
            _, high = ml.half_extents(self.lens, aspect)
            down = 0.5 - framing.ANCHOR[1] if size in self.WHOLE else 0.04
            for eye, target in zip(path["eye"], path["target"]):
                axes = ml.camera_at(path, eye[0])[1]
                rise = np.asarray(axes)[:, 1] * down * 2 * high * np.linalg.norm(np.subtract(eye[1], target[1]))
                eye[1], target[1] = (np.add(x, rise).tolist() for x in (eye[1], target[1]))
        return path

    @staticmethod
    def smooth(beast, t):
        """Position without the surge of each step, as a camera with weight follows it."""
        return np.mean([beast.track(max(0.0, t + d))[0] for d in np.linspace(-0.3, 0.3, 9)], axis=0)

    def __call__(self, t):
        if self.path:
            eye, axes, _ = ml.camera_at(self.path, min(t, self.duration))
            eye = np.asarray(eye, float)
            look = eye - np.asarray(axes)[:, 2]
        else:
            eye, look = np.array(ml.spline(t, self.eye), float), np.array(ml.spline(t, self.look), float)
            if self.leader:
                at = self.smooth(self.leader, t)
                eye, look = eye + at, look + at
            axes = ml.look_at(eye, look)
        return eye, np.asarray(axes, float)

    def shake(self, t):
        """Jolts of heavy steps, each fading by itself."""
        jolt = np.zeros(3)
        for k, (start, strength) in enumerate(self.shakes):
            if 0 < t - start < 0.6:
                jolt += ml.impact(t, start, strength, 0.12) * np.asarray(ml.noise3(t, k + 3, 9.0))
        return jolt * [0.6, 0.6, 1.0]


def note(ctx, sounds):
    """Leave the sounds of what happens in the picture for the mixer (render.events)."""
    if sounds and ctx["worker"] == 0:
        with open(os.path.join(ctx["out"], "events.json"), "w", encoding="utf-8") as file:
            json.dump(sounds, file)


def build(ctx):
    scene, p, duration = bpy.context.scene, ctx["params"], ctx["duration"]
    beasts, props, models = cast(ctx)
    lens = Lens(ctx, beasts)
    times = np.linspace(0, duration, 25)
    spots = np.array([b.track(t)[0][:2] for b in beasts for t in times if b.shown(t)] or [[0.0, 0.0]])
    eyes = np.array([lens(t)[0] for t in times])
    centre = (spots.min(axis=0) + spots.max(axis=0)) / 2
    everything = np.concatenate([spots, eyes[:, :2]])
    reach = float(np.linalg.norm(everything - centre, axis=1).max())
    # Keep the lines from the camera to the animal free of trunks and rocks.
    aims = np.array([lens.focus.track(t)[0][:2] for t in times])
    lines = np.concatenate([eyes[:, :2] * (1 - w) + aims * w for w in np.linspace(0, 0.9, 8)])
    width = max(1.0, max(b.length for b in beasts) * 0.55)
    land = Land(ctx, centre, reach, spots, lines, list(zip(eyes, aims))[::2], width)

    for model in models.values():
        for obj in model.meshes:
            for slot in obj.material_slots:
                land.adopt(slot.material, hide=model.smoothed)
    for puppet, at, turn, scale in props:
        puppet.play([(gait.choose(puppet.model.clips(scale), 0), 0.0, 1.0)])
        puppet.stand(at + [0, 0, float(land.height(at[0], at[1]))], turn, scale)

    falls, steps = [], []
    for beast in beasts:
        size, landed = beast.height, beast.falls(duration)
        for t, x, y in landed:
            pace = float(np.interp(t, beast.track.t, beast.track.pace))
            strength = min(1.0, 0.25 + pace / (1.6 * size + 1.2))
            falls.append((t, x, y, 0.75 * size, strength))
            near = np.linalg.norm(lens(t)[0] - [x, y, 0.5 * size])
            if size >= HEAVY:
                loud = min(1.0, size / 4.5) * (0.5 + 0.5 * strength)
                steps.append((t, loud * min(1.0, 2.5 * size / (near + 0.1)) ** 0.5))
            force = p["quake"] * strength * 0.035 * size * min(1.0, 3.2 * size / (near + 0.1)) * min(1, size / 2.5)
            if force > 0.002 * near / 5:
                lens.shakes.append((t, force))
    note(ctx, gait.footsteps(steps, duration))
    dust = None
    if falls and p["dust"] and p["place"] != "studio":
        amount = p["dust"] * {"desert": 1.0, "grassland": 0.55, "snow": 0.9, "forest": 0.4, "jungle": 0.4}[p["place"]]
        amount *= 0.35 if p["time"] == "storm" or p["fall"] == "rain" else 1.0
        dust = Dust(land, falls, amount, ctx["seed"])
    kind = p["fall"]
    fall = Fall(land, kind, ctx["seed"]) if kind != "none" else None

    data = bpy.data.cameras.new("camera")
    camera = bpy.data.objects.new("camera", data)
    scene.collection.objects.link(camera)
    scene.camera = camera
    data.sensor_fit, data.sensor_width = "AUTO", 36.0
    data.lens, data.clip_start, data.clip_end = lens.lens, 0.02, 3000.0
    if p["fstop"]:
        data.dof.use_dof, data.dof.aperture_fstop = True, p["fstop"]
    wind = {"storm": 2.0, "day": 0.8, "golden": 0.7, "night": 0.6}[p["time"]]

    def update(_frame, t):
        for beast in beasts:
            beast.update(t, land)
        eye, axes = lens(t)
        eye = eye + lens.shake(t)
        if p["handheld"]:
            eye = eye + np.asarray(ml.handheld(t, ctx["seed"], p["handheld"]))
        eye[2] = max(eye[2], float(land.height(eye[0], eye[1])) + 0.06)
        matrix = np.eye(4)
        matrix[:3, :3], matrix[:3, 3] = axes, eye
        camera.matrix_world = Matrix(matrix.tolist())
        if p["fstop"]:
            at = lens.focus.track(t)[0] + [0, 0, 0.6 * lens.focus.height]
            data.dof.focus_distance = max(0.05, float(np.dot(eye - at, axes[:, 2])))
        land.update(t, wind)
        if dust:
            dust.update(t, axes)
        if fall:
            fall.update(t, eye, axes)

    return update
