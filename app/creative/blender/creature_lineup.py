"""Draws the creature_lineup kit. Parameters are documented in kits/creature_lineup.py."""

import math

import numpy as np
from creatures import SPECIES, make
from motionlib import ease, look_at
from oceanlib import Clock, Ocean, Seabed

REFERENCE = {"diver": (1.8, 3.0), "bus": (12.0, 9.0)}  # length, smallest animal it joins


def layout(p, aspect=9 / 16):
    """Where everything stands: a list of dicts in metres, bottoms above z = 0."""
    turn = math.radians(p["turn"])
    wide = 18 / p["lens_mm"] * min(1.0, aspect)  # tangent of half the horizontal view
    out, edge = [], 0.0
    measured = []
    for a in p["animals"]:
        kind, long = SPECIES[a["species"]], a["length"]
        drawn = long * kind.REACH
        tall, across = (size * long for size in kind.BOX)
        if a["species"] == "jellyfish":
            span = across
        else:
            span = drawn * math.cos(turn) + across * math.sin(turn)
        ref = REFERENCE.get(p["reference"])
        joined = bool(ref and long >= ref[1] and a["species"] != p["reference"])
        view = max(span, ref[0] * math.cos(turn) if joined else 0) / p["fill_frame"]
        # A tall animal is limited by the free part of the height instead.
        view = max(view, tall * aspect / 0.62)
        measured.append((a, kind, long, tall, span, ref, joined, view))
    widest = max(m[-1] for m in measured)
    for i, (a, kind, long, tall, span, ref, joined, view) in enumerate(measured):
        view = view ** (1 - p["same_scale"]) * widest ** p["same_scale"]
        if i:
            edge += p["gap"] * span
        # The path point is the spine's centre, not the middle of the body.
        shift = 0 if a["species"] == "jellyfish" else kind.behind() * long * math.cos(turn)
        under = (0.10 * view + 0.40 * ref[0] * SPECIES[p["reference"]].BOX[0]) if joined else 0.0
        middle = edge + span / 2
        z = 0.06 * view + 2 * under + (tall * 0.62 if a["species"] == "jellyfish" else tall / 2)
        out.append({"x": middle, "span": span, "at": (middle + shift, 0.0, z), "z": z - under * 0.8,
                    "distance": view / (2 * wide), "view": view,
                    "reference": (middle, 0.0, 0.06 * view + under * 0.6) if joined else None})
        edge += span
    return out


def arrivals(p, duration):
    times = [a["arrive"] for a in p["animals"]]
    if times[0] is not None:
        return times
    step = duration / len(times)
    return [step * i + step * (1 - p["hold"]) * (i > 0) for i in range(len(times))]


def progress(t, times, duration, hold):
    """0 at the first animal, 1 at the second and so on, with a slow creep while settled."""
    ends = [*times[1:], duration + (times[-1] - times[-2])]
    creep = 0.03
    for i, (a, b) in enumerate(zip(times, ends)):
        if t >= b:
            continue
        leave = a + (b - a) * hold
        u = max(0.0, (t - a) / (leave - a))
        if t <= leave:
            return i + creep * u
        return i + creep + (1 - creep) * ease("in_out", (t - leave) / (b - leave))
    return float(len(times) - 1)


def camera(x, spots):
    """Eye and target between two stops; distance changes by ratio, so growth looks even."""
    i = min(int(x), len(spots) - 1)
    a, b = spots[i], spots[min(i + 1, len(spots) - 1)]
    u = x - i
    d = a["distance"] * (b["distance"] / a["distance"]) ** u
    ratio = b["distance"] / a["distance"]
    v = (ratio**u - 1) / (ratio - 1) if abs(ratio - 1) > 1e-3 else u
    mid = {k: a[k] + (b[k] - a[k]) * v for k in ("x", "z", "view")}
    # The right-hand 12 % and the bottom fifth of the frame stay free.
    look = np.array([mid["x"] + 0.045 * mid["view"], 0.0, mid["z"] - 0.10 * mid["view"]])
    return look + [0.0, -d, 0.05 * d], look, d


def build(ctx):
    import bpy
    from mathutils import Matrix

    p = ctx["params"]
    clock = Clock(ctx["duration"])
    spots = layout(p, ctx["width"] / ctx["height"])
    times = arrivals(p, ctx["duration"])
    far = max(s["distance"] for s in spots)
    ocean = Ocean(ctx, clock, visibility=far * 3.6, scale=1.0, rays=p["rays"], snow=p["snow"], fill=p["fill"],
                  key=p["key"], bloom=p["bloom"], surface=False)
    cast = []
    for i, (a, s) in enumerate(zip(p["animals"], spots)):
        cast.append((make(a["species"], f"{a['species']}_{i}", a["length"], i), s["at"], a["length"], i))
    shared = None
    for i, s in enumerate(spots):
        if s["reference"]:
            long = REFERENCE[p["reference"]][0]
            model = make(p["reference"], f"reference_{i}", long, 40 + i)
            shared = shared or model
            at = np.add(s["reference"], [model.behind() * long * math.cos(math.radians(p["turn"])), 0, 0])
            cast.append((model, at, long, 40 + i))

    data = bpy.data.cameras.new("camera")
    cam = bpy.data.objects.new("camera", data)
    bpy.context.scene.collection.objects.link(cam)
    bpy.context.scene.camera = cam
    data.lens = p["lens_mm"]
    data.clip_start, data.clip_end = spots[0]["distance"] * 0.05, far * 12
    floor = None
    if p["environment"] == "seabed":
        middle = (spots[-1]["x"] / 2, 0.0)
        clear = [(s["x"], y * s["view"], 0.7 * s["view"], -0.02 * s["view"]) for s in spots for y in (0, -0.6, -1.2)]
        floor = Seabed("seabed", ctx, clock, scale=max(1.0, far / 14), visibility=far * 2, centre=middle, clear=clear)
    heading = -math.radians(p["turn"])
    visibility = ocean.group.nodes["visibility"].outputs[0]

    def update(frame, t):
        eye, look, distance = camera(progress(t, times, ctx["duration"], p["hold"]), spots)
        for model, at, long, seed in cast:
            sway = np.array([clock.wander(t, seed * 3 + k, 0.13) for k in range(3)])
            calm = 0.0 if isinstance(model, SPECIES["bus"]) else 1.0
            beat = model.TEMPO * (model.LENGTH / long) ** 0.6 * 0.85
            model.pose(np.add(at, sway * long * [0.018, 0.02, 0.008] * calm), heading + 0.035 * sway[0] * calm,
                       0.025 * sway[1] * calm, 0.05 * sway[2] * calm, cycles=beat * t + seed * 0.37, amp=0.92,
                       bend=0.10 * sway[0] * calm, t=t, smile=0.6, look=(0.1, 0.1, 0.0),
                       blink=max(0.0, 1 - abs((t + seed) % 3.4 - 1.6) / 0.09))
        matrix = np.eye(4)
        matrix[:3, :3], matrix[:3, 3] = look_at(eye, look), eye
        cam.matrix_world = Matrix(matrix)
        # Water clears as the camera backs off, or the largest animals would vanish.
        visibility.default_value = distance * 3.6
        ocean.update(t, p["depth"], eye, 0.0, None, look)
        if floor:
            floor.update(t, 0.0)

    return update
