"""Parameters of the hand-inked stick figure stage and the staging they imply."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Annotated, Literal

from pydantic import Field, model_validator

from app.creative.contracts import Hex, Identifier, Model

METHOD = "motion2d"
ASSETS = ()
SUMMARY = (
    "Physical comedy, action and small dramas with one to four inked stick "
    "figures that have a real skeleton, expressive eyes and a scarf that trails. "
    "One figure is 100 units tall and stands on a side-view stage: a ground "
    "profile with cliffs and pools, crates, blocks, ladders, balls, rocks and "
    "flags, layered scenery, water, dust and a following camera. Each actor plays "
    "a timeline of idle, walk, run, jump, fall, land, push, pull, climb, look, "
    "point, cheer, swim and hit; `to` is an x position or a prop id, and omitted "
    "times follow on from the previous action. Good for a chase, a stubborn crate, "
    "a leap that goes wrong, a triumph on a summit. It cannot show dialogue, "
    "crowds, fine hand work or realistic places."
)

X = Annotated[float, Field(ge=-20000, le=20000)]
Y = Annotated[float, Field(ge=-3000, le=3000)]
Time = Annotated[float, Field(ge=0, le=120)]
Mood = Literal[
    "neutral", "happy", "scared", "angry", "surprised", "sad", "strain", "determined"
]
Do = Literal[
    "idle", "walk", "run", "jump", "fall", "land", "push", "pull", "climb", "look",
    "point", "cheer", "swim", "hit",
]


class Actor(Model):
    id: Identifier
    x: X = 0
    # Above the surface. Anything over 0 means the first action is a fall.
    height: Annotated[float, Field(ge=0, le=1500)] = 0
    facing: Literal["left", "right"] = "right"
    size: Annotated[float, Field(ge=0.5, le=1.8)] = 1
    body: Hex = "#1B2030"
    accent: Hex = "#E4572E"
    crest: Literal["sprout", "swept", "spikes", "none"] = "sprout"
    scarf: bool = True
    mood: Mood = "neutral"


class Action(Model):
    actor: Identifier
    do: Do
    # Omitted: as soon as the actor's previous action ends.
    at: Time | None = None
    # Omitted: a natural length, shortened if the next action starts earlier.
    duration: Annotated[float, Field(ge=0.15, le=60)] | None = None
    # Where to go: an x position, or a prop to stop beside, push, pull or climb.
    to: X | Identifier | None = None
    # What to look or point at: an actor, a prop or an [x, y] position.
    target: Identifier | tuple[X, Y] | None = None
    # Peak of a jump above the higher of its two ends.
    height: Annotated[float, Field(ge=5, le=400)] | None = None
    strength: Annotated[float, Field(ge=0, le=1)] = 0.6
    mood: Mood | None = None


class Prop(Model):
    id: Identifier
    kind: Literal["crate", "block", "ladder", "ball", "rock", "flag"]
    x: X
    width: Annotated[float, Field(ge=8, le=1200)] = 60
    height: Annotated[float, Field(ge=8, le=900)] = 60
    color: Hex | None = None
    # Another prop this one stands on, such as a flag on a block.
    on: Identifier | None = None


class Layer(Model):
    kind: Literal["mountains", "hills", "forest", "city", "clouds"]
    # 0 is the horizon and hardly moves, 1 travels with the ground.
    depth: Annotated[float, Field(ge=0, le=0.95)]
    height: Annotated[float, Field(ge=10, le=500)] = 120
    color: Hex | None = None


class Environment(Model):
    # [x, y] corners of the ground, left to right, flat beyond both ends.
    ground: Annotated[list[tuple[X, Y]], Field(min_length=1, max_length=60)] = [(0, 0)]
    # Wherever the ground is lower than this there is water.
    water: Y | None = None
    layers: Annotated[list[Layer], Field(max_length=6)] = [
        Layer(kind="clouds", depth=0.06, height=260),
        Layer(kind="mountains", depth=0.14, height=190),
        Layer(kind="hills", depth=0.36, height=110),
        Layer(kind="forest", depth=0.6, height=90),
    ]
    props: Annotated[list[Prop], Field(max_length=16)] = []
    sun: tuple[
        Annotated[float, Field(ge=0, le=1)], Annotated[float, Field(ge=0, le=1)]
    ] | None = (0.68, 0.24)
    air: Literal["clear", "motes", "snow", "rain", "leaves"] = "motes"
    dust: Annotated[float, Field(ge=0, le=1)] = 0.7
    foreground: bool = True

    @model_validator(mode="after")
    def left_to_right(self):
        xs = [x for x, _ in self.ground]
        if any(b <= a for a, b in zip(xs, xs[1:])):
            raise ValueError("ground x positions must increase")
        props = {p.id: p for p in self.props}
        for p in self.props:
            if p.on is not None and (p.on not in props or props[p.on].on is not None):
                raise ValueError(f"{p.id!r} must stand on a prop that stands on the ground")
        return self


class Palette(Model):
    sky_top: Hex = "#2C6FB0"
    sky_bottom: Hex = "#FFCFA3"
    sun: Hex = "#FFF3CF"
    far: Hex = "#7C86C2"
    ground: Hex = "#2A3550"
    grass: Hex = "#3FA07F"
    water: Hex = "#2C7DA0"
    prop: Hex = "#B9783F"
    dust: Hex = "#E9D8B8"


class CameraKey(Model):
    at: Time
    # With follow these are offsets from the actor, otherwise stage positions.
    x: X = 0
    y: Y = 0
    # Units across the shorter side of the frame. 300 is a full figure, 130 a close-up.
    span: Annotated[float, Field(ge=60, le=3000)] = 300


class StageCamera(Model):
    follow: Identifier | Literal["all"] | None = None
    keys: Annotated[list[CameraKey], Field(max_length=40)] = []
    # Reaction to landings and blows.
    shake: Annotated[float, Field(ge=0, le=1)] = 0.6

    @model_validator(mode="after")
    def in_order(self):
        times = [k.at for k in self.keys]
        if any(b <= a for a, b in zip(times, times[1:])):
            raise ValueError("camera keys must be in time order")
        return self


class Params(Model):
    actors: Annotated[list[Actor], Field(min_length=1, max_length=4)]
    timeline: Annotated[list[Action], Field(max_length=80)] = []
    environment: Environment = Environment()
    palette: Palette = Palette()
    camera: StageCamera = StageCamera()

    @model_validator(mode="after")
    def can_be_staged(self):
        actors = [a.id for a in self.actors]
        names = actors + [p.id for p in self.environment.props]
        if len(names) != len(set(names)):
            raise ValueError("actor and prop ids must be unique")
        if self.camera.follow not in (None, "all", *actors):
            raise ValueError(f"camera follows unknown actor {self.camera.follow}")
        stage(self)
        return self


# Staging: turns the timeline into segments with positions, so that impossible
# requests are refused before anything is drawn and the renderer cannot differ.

SPEED = {"walk": 105, "run": 290, "push": 48, "pull": 42, "swim": 75}
FASTEST = {"walk": 190, "run": 700, "push": 130, "pull": 110, "swim": 220}
LENGTH = {
    "idle": 1.0, "land": 0.6, "look": 1.2, "point": 1.3, "cheer": 1.8, "hit": 0.8,
}
# Distance from the pelvis to the face of a prop.
REACH = {"push": 45, "pull": 21, "climb": 22}
STEP = 16  # highest edge that can simply be walked over


@dataclass
class Segment:
    do: str
    t0: float
    t1: float
    x0: float
    x1: float
    y0: float
    y1: float
    facing: int
    on: str | None = None  # prop under the feet at the end, or "water"
    was_on: str | None = None
    prop: str | None = None
    target: object = None
    height: float | None = None
    strength: float = 0.6
    mood: str = "neutral"


@dataclass
class Stage:
    segments: dict[str, list[Segment]] = field(default_factory=dict)
    # prop id -> [(t0, t1, actor id)] while somebody moves it
    moves: dict[str, list[tuple[float, float, str]]] = field(default_factory=dict)


def ground_y(points, x: float) -> float:
    """Eased between corners, so slopes start and end flat."""
    if x <= points[0][0]:
        return points[0][1]
    for (xa, ya), (xb, yb) in zip(points, points[1:]):
        if x < xb:
            f = (x - xa) / (xb - xa)
            return ya + (yb - ya) * f * f * (3 - 2 * f)
    return points[-1][1]


def base_y(env: Environment, prop: Prop, x: float) -> float:
    """Height of the bottom of a prop."""
    below = next((p.height for p in env.props if p.id == prop.on), 0.0)
    return ground_y(env.ground, x) + below


def stage(params: Params) -> Stage:
    env = params.environment
    props = {p.id: p for p in env.props}
    prop_x = {p.id: p.x for p in env.props}
    solid = {p.id for p in env.props if p.kind in ("crate", "block", "rock")}
    actors = {a.id: a for a in params.actors}
    out = Stage({a: [] for a in actors}, {})
    now = {a.id: 0.0 for a in params.actors}
    place = {}

    def ground(x):
        return ground_y(env.ground, x)

    def top(name):
        return base_y(env, props[name], prop_x[name]) + props[name].height

    def deep(x, size=1.0):
        return env.water is not None and ground(x) < env.water - 48 * size

    def landing(x, size):
        """Height and support under x: the highest solid prop, water or ground."""
        under = [n for n in solid if abs(x - prop_x[n]) <= props[n].width / 2]
        if under:
            best = max(under, key=top)
            return top(best), best
        if deep(x, size):
            return env.water, "water"
        return ground(x), None

    for a in params.actors:
        y, on = landing(a.x, a.size)
        place[a.id] = [a.x, y + a.height, on if not a.height else None,
                       1 if a.facing == "right" else -1]

    mine: dict[str, list[Action]] = {a: [] for a in actors}
    for action in params.timeline:
        if action.actor not in actors:
            raise ValueError(f"unknown actor {action.actor} in the timeline")
        mine[action.actor].append(action)

    # Resolve in time order over all actors because props move.
    index = {a: 0 for a in actors}
    while True:
        ready = []
        for name, todo in mine.items():
            if index[name] < len(todo):
                at = todo[index[name]].at
                ready.append((now[name] if at is None else at, name))
        if not ready:
            break
        start, name = min(ready)
        action = mine[name][index[name]]
        index[name] += 1
        where = f"{name} {action.do} at {start:g} s"
        if start < now[name] - 1e-6:
            raise ValueError(f"{where}: the previous action ends at {now[name]:g} s")
        actor, (x0, y0, on, facing) = actors[name], place[name]
        size = actor.size
        do = action.do
        later = mine[name][index[name]:]
        limit = later[0].at - start if later and later[0].at is not None else None
        if limit is not None and limit <= 0:
            raise ValueError(f"{where}: the next action must start later")

        airborne = y0 - landing(x0, size)[0] > 1 and on is None
        if airborne and do != "fall":
            raise ValueError(f"{where}: an actor in the air must fall first")
        if start > now[name] + 1e-6:
            if airborne:
                raise ValueError(f"{where}: an actor in the air must fall at once")
            out.segments[name].append(
                Segment("idle", now[name], start, x0, x0, y0, y0, facing, on, on,
                        mood=actor.mood)
            )

        prop, shuffled = None, 0.0
        x1, y1, now_on = x0, y0, on
        if do in ("push", "pull", "climb"):
            if action.to not in props and action.target not in props:
                raise ValueError(f"{where}: needs a prop id in `to` or `target`")
            prop = action.target if action.target in props else action.to
            if do == "climb" and props[prop].kind not in ("crate", "block", "ladder", "rock"):
                raise ValueError(f"{where}: cannot climb a {props[prop].kind}")
            if do != "climb" and props[prop].kind in ("ladder", "flag", "block"):
                raise ValueError(f"{where}: a {props[prop].kind} does not move")
            half = props[prop].width / 2
            facing = 1 if prop_x[prop] >= x0 else -1
            want = prop_x[prop] - facing * (half + REACH[do] * size)
            if abs(want - x0) > 40 * size:
                raise ValueError(
                    f"{where}: first walk to {prop!r} (stand at x={want:.0f}, "
                    f"the actor is at x={x0:.0f})"
                )
            if abs(want - x0) > 3 * size and (limit is None or limit > 1):
                # Shuffle into reach first, out of the same time.
                spare = 0.4
                out.segments[name].append(
                    Segment("walk", start, start + spare, x0, want, y0, y0, facing, on, on,
                            mood=actor.mood)
                )
                start, x0 = start + spare, want
                shuffled = spare
        if do in ("walk", "run", "swim", "jump", "fall", "push", "pull"):
            goal = action.to
            if isinstance(goal, str) and do in ("push", "pull"):
                goal = None
            if goal is None and do not in ("jump", "fall"):
                raise ValueError(f"{where}: needs a position in `to`")
            if isinstance(goal, str):
                if goal in actors:
                    other = place[goal][0]
                    goal = other - (1 if other >= x0 else -1) * 48 * size
                elif goal not in props:
                    raise ValueError(f"{where}: unknown place {goal!r}")
                elif do in ("jump", "fall"):
                    goal = prop_x[goal]
                else:
                    side = 1 if prop_x[goal] >= x0 else -1
                    then = later[0].do if later else ""
                    gap = REACH.get(then, 34) * size
                    goal = prop_x[goal] - side * (props[goal].width / 2 + gap)
            if goal is not None:
                x1 = goal
            if do == "push" and (x1 - x0) * facing <= 0:
                raise ValueError(f"{where}: `to` must lie beyond the prop")
            if do == "pull" and (x1 - x0) * facing >= 0:
                raise ValueError(f"{where}: `to` must lie away from the prop")
            if do not in ("push", "pull") and abs(x1 - x0) > 1:
                facing = 1 if x1 > x0 else -1
        if do in ("jump", "fall"):
            y1, now_on = landing(x1, size)
            if do == "fall" and y0 - y1 < 10:
                raise ValueError(f"{where}: there is nothing to fall from")
            if on == "water":
                raise ValueError(f"{where}: climb or walk out of the water first")
        elif do in ("walk", "run", "push", "pull"):
            if on == "water" and deep(x0, size):
                raise ValueError(f"{where}: the actor is in deep water, use swim")
            now_on = None
            if on in props and abs(x1 - prop_x[on]) <= props[on].width / 2:
                now_on = on
            elif on in props and top(on) - ground(x1) > STEP:
                raise ValueError(
                    f"{where}: {on!r} ends at x="
                    f"{prop_x[on] + facing * props[on].width / 2:.0f}, jump or fall off it"
                )
            y1 = y0 if now_on else ground(x1)
            if now_on is None:
                steps = [x0 + (x1 - x0) * k / 40 for k in range(41)]
                if any(deep(x, size) for x in steps):
                    raise ValueError(f"{where}: deep water in the way, jump or swim")
                near = max(4.0, abs(x1 - x0) / 40)
                if any(
                    abs(ground(p) - ground(q)) > max(STEP, 1.4 * near)
                    for p, q in zip(steps, steps[1:])
                ):
                    raise ValueError(f"{where}: a cliff in the way, jump or climb")
        elif do == "swim":
            if env.water is None or not deep(x0, size) or not deep(x1, size):
                raise ValueError(f"{where}: both ends must be in deep water")
            y1, now_on = env.water, "water"
        elif do == "climb":
            y1, now_on = top(prop), prop if prop in solid else None
            if y1 - (ground(x0) if on is None else y0) < 12:
                raise ValueError(f"{where}: {prop!r} is not higher than the actor's feet")
            if props[prop].kind == "ladder":
                # A ladder leans on something: step off onto what is behind it.
                x1 = prop_x[prop] + facing * (props[prop].width / 2 + 22 * size)
                y1, now_on = landing(x1, size)
                if abs(y1 - top(prop)) > 25:
                    raise ValueError(f"{where}: nothing to step onto above {prop!r}")
            else:
                inside = min(22 * size, props[prop].width / 2)
                x1 = prop_x[prop] - facing * (props[prop].width / 2 - inside)
        elif do == "land":
            before = out.segments[name][-1].do if out.segments[name] else ""
            if before not in ("jump", "fall") or start > now[name] + 1e-6:
                raise ValueError(f"{where}: must directly follow a jump or a fall")
        elif do in ("look", "point") and action.target is not None:
            if isinstance(action.target, str):
                if action.target not in props and action.target not in actors:
                    raise ValueError(f"{where}: unknown target {action.target!r}")
                goal = (prop_x if action.target in props else
                        {k: v[0] for k, v in place.items()})[action.target]
            else:
                goal = action.target[0]
            if abs(goal - x0) > 6:
                facing = 1 if goal > x0 else -1
        elif do == "hit":
            if on == "water":
                raise ValueError(f"{where}: not possible in water")
            x1 = x0 - facing * 30 * action.strength * size
            if on in props:
                half = props[on].width / 2
                x1 = min(max(x1, prop_x[on] - half), prop_x[on] + half)
            elif abs(ground(x1) - y0) > STEP:
                x1 = x0

        if limit is not None:
            limit -= shuffled
        distance = abs(x1 - x0)
        if do in SPEED:
            natural = max(0.35, distance / (SPEED[do] * size))
        elif do == "jump":
            rise = action.height or max(28.0, 0.2 * distance)
            natural = 0.75 + 0.06 * rise**0.5
        elif do == "fall":
            natural = max(0.25, (2 * (y0 - y1) / 900) ** 0.5)
        elif do == "climb":
            natural = 0.8 + (y1 - y0) / (95 * size)
        else:
            natural = LENGTH[do]
        length = action.duration
        if length is None:
            length = natural if limit is None else min(natural, limit)
        elif shuffled:
            length = max(0.5, length - shuffled)
        elif limit is not None and length > limit + 1e-6:
            raise ValueError(f"{where}: lasts {length:g} s but the next starts after {limit:g} s")
        if do in FASTEST and distance / length > FASTEST[do] * size:
            raise ValueError(
                f"{where}: {distance:.0f} units in {length:.2f} s is too fast, "
                f"allow at least {distance / (FASTEST[do] * size):.1f} s"
            )
        if do in ("jump", "climb") and length < 0.45:
            raise ValueError(f"{where}: needs at least 0.45 s")
        end = start + length
        out.segments[name].append(
            Segment(do, start, end, x0, x1, y0, y1, facing, now_on, on, prop,
                    action.target, action.height, action.strength,
                    action.mood or MOODS.get(do, actor.mood))
        )
        if do in ("push", "pull"):
            for a, b, who in out.moves.get(prop, []):
                if a < end and start < b:
                    raise ValueError(f"{where}: {who} is already moving {prop!r}")
            out.moves.setdefault(prop, []).append((start, end, name))
            prop_x[prop] += x1 - x0
        place[name] = [x1, y1, now_on, facing]
        now[name] = end
    for a in params.actors:
        x, y, on, facing = place[a.id]
        if y - landing(x, a.size)[0] > 1 and on is None:
            raise ValueError(f"{a.id} starts in the air and needs a fall")
        out.segments[a.id].append(
            Segment("idle", now[a.id], 1e6, x, x, y, y, facing, on, on, mood=a.mood)
        )
    return out


MOODS = {
    "run": "determined", "jump": "determined", "fall": "scared", "land": "strain",
    "push": "strain", "pull": "strain", "climb": "strain", "cheer": "happy",
    "hit": "surprised", "swim": "determined",
}
