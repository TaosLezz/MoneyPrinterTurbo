"""A place where the user's own 3D models (.glb) walk, run and act."""

from typing import Annotated, Literal

from pydantic import Field, model_validator

from app.creative import models
from app.creative.kits.abyss import Hex, Metre, Name, Point, Strict, Time, increasing

SUMMARY = (
    "Stages 3D models from the user's library (.glb files, listed with their actions) in "
    "a landscape built in metres: jungle, forest, grassland, desert, snow or a plain "
    "studio, by day, at golden hour, at night or in a storm. Each actor follows a timed "
    "path and plays its own animations; steps are matched to its speed so the feet do "
    "not slide, and with no moves given it walks, runs or idles by itself. count makes a "
    "herd. Big animals raise dust and shake the camera. Library models can also be "
    "scattered as props. The camera frames the first actor by the shot's camera fields, "
    "or uses its own keys and may follow an actor. Only use models from the library."
)
METHOD = "blender"
ASSETS = ()

ActionName = Annotated[str, Field(pattern=r"^[a-z0-9_]{1,40}$")]
Degrees = Annotated[float, Field(ge=-720, le=720)]
Size = Annotated[float, Field(ge=0.02, le=200)]


class Step(Strict):
    """Where the actor's feet are. +X is right for a camera looking along +Y; z is the
    height above the ground, for a jump or flight."""

    t: Time
    at: Point


class Facing(Strict):
    """Degrees: 0 faces right, 90 away, -90 the camera."""

    t: Time
    heading: Degrees


class Move(Strict):
    """From t the actor plays this action from the model's own list."""

    t: Time
    action: ActionName
    # Playback rate. Default: matched to the path for walking and running, else 1.
    speed: Annotated[float, Field(ge=0.1, le=5)] | None = None
    # Stay in the last pose. Default: only for actions such as death or sitting. Other
    # single actions (attack, jump) play once and return to walking or idling.
    hold: bool | None = None
    # Repeat until the next move. Default: walking, running, idling and dancing repeat.
    repeat: bool | None = None


class Actor(Strict):
    id: Name
    model: Name
    # Real height in metres when standing. Default: the height noted in the library.
    height: Size | None = None
    # One step stands in place; more are travelled in order at the pace they imply.
    path: Annotated[list[Step], Field(min_length=1, max_length=24)]
    # natural: ignore the times after the first and travel at the speed of the model's own
    # steps; the first move, or else the pace of the path, tells whether it walks or runs.
    # Give a path long enough for the shot (a run covers about 3 body lengths a second).
    pace: Literal["path", "natural"] = "path"
    # Direction while standing in one place.
    heading: Degrees = -60
    # From the first key on the actor turns to these instead of along its path.
    facing: Annotated[list[Facing], Field(max_length=12)] = []
    moves: Annotated[list[Move], Field(max_length=16)] = []
    # A herd around the path: number, and its extent across x and y in metres.
    count: Annotated[int, Field(ge=1, le=24)] = 1
    spread: tuple[Annotated[float, Field(gt=0, le=200)], Annotated[float, Field(gt=0, le=200)]] | None = None
    appear: Time = 0
    vanish: Time | None = None
    # Rounds off a coarse model: 0 keeps its facets, 2 is smoothest. Default: 1 for a
    # coarse animal whose body is one skin.
    smooth: Annotated[int, Field(ge=0, le=2)] | None = None
    # Multiplies the model's own colours, for telling twins apart.
    tint: Hex | None = None

    @model_validator(mode="after")
    def ordered(self):
        increasing(self.path, f"{self.id}.path")
        increasing(self.facing, f"{self.id}.facing")
        increasing(self.moves, f"{self.id}.moves")
        if self.vanish is not None and self.vanish <= self.appear:
            raise ValueError(f"{self.id}: vanish must come after appear")
        return self


class Prop(Strict):
    """A library model that stands still; count scatters copies over spread."""

    model: Name
    at: Point
    height: Size | None = None
    heading: Degrees = 0
    count: Annotated[int, Field(ge=1, le=120)] = 1
    spread: Annotated[float, Field(ge=0, le=200)] = 0


class CameraKey(Strict):
    """Metres. With follow set, both points are offsets from that actor's feet."""

    t: Time
    at: Point
    look: Point


class Params(Strict):
    actors: Annotated[list[Actor], Field(min_length=1, max_length=8)]
    props: Annotated[list[Prop], Field(max_length=12)] = []
    place: Literal["jungle", "forest", "grassland", "desert", "snow", "studio"] = "grassland"
    time: Literal["day", "golden", "night", "storm"] = "day"
    # Colour of the studio.
    backdrop: Hex = "#6fb7c9"
    # Amount of plants and rocks.
    density: Annotated[float, Field(ge=0, le=2)] = 1
    # Distance in metres at which things are almost lost in haze. Default: by place.
    visibility: Annotated[float, Field(ge=5, le=2000)] | None = None
    # Direction the light comes from: -90 is behind the camera, 90 is against it.
    sun_from: Degrees = -140
    fall: Literal["none", "snow", "rain", "ash"] = "none"
    # Seconds at which lightning strikes behind the action.
    lightning: Annotated[list[Time], Field(max_length=4)] = []
    # Dust from the feet, and shaking of the camera by heavy steps.
    dust: Annotated[float, Field(ge=0, le=2)] = 1
    quake: Annotated[float, Field(ge=0, le=2)] = 0.5
    # Leave out to let the shot's camera (size, angle, move, lens) frame focus.
    camera: Annotated[list[CameraKey], Field(max_length=16)] = []
    follow: Name | None = None
    # The actor in focus and in frame. Default: the first.
    focus: Name | None = None
    lens_mm: Annotated[float, Field(ge=12, le=200)] | None = None
    handheld: Metre = 0
    fstop: Annotated[float, Field(ge=0, le=22)] = 0

    @model_validator(mode="after")
    def references(self):
        ids = [a.id for a in self.actors]
        if len(ids) != len(set(ids)):
            raise ValueError("Actor ids must be unique")
        for name in ("follow", "focus"):
            if getattr(self, name) not in (None, *ids):
                raise ValueError(f"{name}: unknown actor {getattr(self, name)}")
        if self.follow and not self.camera:
            raise ValueError("follow needs camera keys")
        if sum(a.count for a in self.actors) > 40:
            raise ValueError("At most 40 animals in one shot")
        increasing(self.camera, "camera")
        if any(b - a < 0.7 for a, b in zip(self.lightning, self.lightning[1:])):
            raise ValueError("lightning: strikes must be in order and at least 0.7 s apart")
        for key in self.camera:
            if sum((a - b) ** 2 for a, b in zip(key.at, key.look)) < 1e-8:
                raise ValueError("camera: at and look must differ")
        self.focus = self.focus or self.follow or ids[0]
        return self


def offer() -> str:
    """The user's models as the planner and director read them; empty without any."""
    found = [
        f"{e.id} ({e.name}{f', {e.height:g} m tall' if e.height else ''}; actions: "
        f"{', '.join(a.name for a in e.actions[:16]) or 'none, it stands still'})"
        for e in list(models.entries().values())[:40]
    ]
    return f"Models in the library: {'; '.join(found)}." if found else ""


def used(params: dict) -> list[str]:
    """Library ids this shot needs."""
    return sorted({x["model"] for x in (*params["actors"], *params["props"])})


def extra(params: dict) -> dict:
    """What the scene needs from the library: files, and what the user noted on them."""
    found = {}
    for name in used(params):
        entry = models.get(name)
        found[name] = {
            "path": str(entry.path), "height": entry.height, "turn": entry.turn,
            "tracks": {a.name: a.track for a in entry.actions},
        }
    return {"models": found}


def check(params: dict) -> list[str]:
    """Models and actions the library lacks, so a build stops before it starts."""
    problems, found = [], {}
    for name in used(params):
        try:
            found[name] = models.get(name)
        except models.ModelError as exc:
            problems.append(str(exc))
    for actor in params["actors"]:
        if entry := found.get(actor["model"]):
            have = [a.name for a in entry.actions]
            for move in actor["moves"]:
                if move["action"] not in have:
                    problems.append(
                        f"{actor['id']}: {entry.name} không có động tác {move['action']}. "
                        f"Đang có: {', '.join(have) or 'không có động tác nào'}."
                    )
    return problems


def credits(params: dict) -> list[str]:
    return [c for name in used(params) if (c := models.get(name).credit)]
