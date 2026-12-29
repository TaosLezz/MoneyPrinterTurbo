"""An underwater scene with animated sea life, from the surface to the trenches."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

SUMMARY = (
    "An underwater scene in metres, from just below the waves to 11,000 m. Depth "
    "keyframes drive water colour, god rays, caustics and darkness, and make the scene "
    "sink past drifting marine snow. Up to 12 anatomically shaped animals swim along "
    "timed paths and bend, bank and trail their fins: hero_fish (Lumo, an original "
    "amber character with moods, gaze, blinking and a light of its own when glow is "
    "above 1.5), blue_whale, whale_shark, "
    "sperm_whale, giant_squid, anglerfish with a light, jellyfish, a school of up to "
    "400 fish that parts around others, amphipods and sea cucumbers that crawl on deep "
    "mud, sea_turtle, a submersible with a pilot and a light beam, a diver and a bus for scale. "
    "Animals can turn to face the camera and jaws can open and snap shut on cue; "
    "silhouette hides what an animal is. Daylight can fade to night. The floor can be "
    "sand, a coral reef, a glowing garden or black-smoker vents. The camera has its own "
    "keys and may follow an animal. Landings can throw up mud, and a sunken liner's bow or "
    "a ghostly mountain can pass by for scale. loop closes every motion exactly."
)
METHOD = "blender"
ASSETS = ()

Time = Annotated[float, Field(ge=0, le=120)]
Metre = Annotated[float, Field(ge=-500, le=500)]
Point = tuple[Metre, Metre, Metre]
Unit = Annotated[float, Field(ge=0, le=1)]
Hex = Annotated[str, Field(pattern=r"^#[0-9a-fA-F]{6}$")]
Name = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9_-]{0,31}$")]
Species = Literal[
    "hero_fish", "blue_whale", "whale_shark", "anglerfish", "jellyfish", "school",
    "giant_squid", "sperm_whale", "amphipod", "sea_cucumber", "diver", "bus",
    "submersible", "sea_turtle",
]
Environment = Literal["open_water", "seabed", "reef", "glow_garden", "vents"]

# Real sizes in metres a creature may have: smallest, usual, largest.
LENGTHS = {
    "hero_fish": (0.03, 0.12, 0.6),
    "blue_whale": (6, 25, 33),
    "whale_shark": (0.5, 11, 19),
    "anglerfish": (0.03, 0.15, 1.2),
    "jellyfish": (0.02, 0.35, 2.5),
    "school": (0.03, 0.18, 1.5),
    "giant_squid": (1, 12, 14),
    "sperm_whale": (3.5, 16, 24),
    "amphipod": (0.02, 0.06, 0.3),
    "sea_cucumber": (0.03, 0.12, 0.4),
    "diver": (1.4, 1.8, 2.1),
    "bus": (9, 12, 14),
    "submersible": (2, 4, 12),
    "sea_turtle": (0.3, 1.1, 1.5),
}


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Waypoint(Strict):
    """The animal's centre at a time. +X is right for a camera looking along +Y, +Z up."""

    t: Time
    at: Point


class Mood(Strict):
    t: Time
    mood: Literal["neutral", "happy", "curious", "afraid", "sad", "sleepy", "asleep", "awe"]


class Level(Strict):
    t: Time
    value: Annotated[float, Field(ge=0, le=5)]


class Jaw(Strict):
    """-1 is shut, 0 the animal's usual mouth, 1 wide open."""

    t: Time
    value: Annotated[float, Field(ge=-1, le=1)]


class Facing(Strict):
    """Degrees: heading 0 faces right, 90 away, -90 the camera; pitch lifts the nose."""

    t: Time
    heading: Annotated[float, Field(ge=-720, le=720)]
    pitch: Annotated[float, Field(ge=-88, le=88)] = 0


class DepthKey(Strict):
    t: Time
    metres: Annotated[float, Field(ge=1, le=11000)]


class DaylightKey(Strict):
    t: Time
    value: Unit


class Creature(Strict):
    id: Name
    species: Species
    # Head to tail; bell diameter for a jellyfish. Default: the usual size.
    length: Annotated[float, Field(gt=0, le=33)] | None = None
    # One waypoint hovers in place (a school circles there); more are swum in order.
    path: Annotated[list[Waypoint], Field(min_length=1, max_length=24)]
    # Direction in degrees while hovering: 0 swims right, 90 away, -90 to the camera.
    heading: Annotated[float, Field(ge=-360, le=360)] = 0
    appear: Time = 0
    vanish: Time | None = None
    tempo: Annotated[float, Field(ge=0.2, le=3)] = 1
    glow: Annotated[float, Field(ge=0, le=4)] = 1
    glow_keys: Annotated[list[Level], Field(max_length=12)] = []
    # How much of its light falls on things around it. Less keeps a floor close to the
    # lamps from burning out; the beam and the cabin stay as bright.
    lamps: Annotated[float, Field(ge=0, le=2)] = 1
    lamps_keys: Annotated[list[Level], Field(max_length=12)] = []
    color: Hex | None = None
    accent: Hex | None = None
    # A dark shape without markings, for hiding what the animal is. Not for schools.
    silhouette: bool = False
    # From the first key on the animal turns to these instead of along its path, for
    # looking at the camera or backing away.
    facing: Annotated[list[Facing], Field(max_length=12)] = []
    # Acting, for hero_fish; gaze is the id of another creature. A diver turns the head.
    moods: Annotated[list[Mood], Field(max_length=12)] = []
    gaze: Name | None = None
    # Until then a diver has not noticed what gaze names, and looks ahead.
    gaze_from: Time = 0
    # The moment a diver recoils: hands up, knees in, no more kicking for a second or two.
    startle: Time | None = None
    # How far the mouth is open. mouth_keys move it: anglerfish, sperm_whale, hero_fish;
    # on a submersible, how hard it vents bubbles.
    mouth: Unit = 0
    mouth_keys: Annotated[list[Jaw], Field(max_length=16)] = []
    # amphipod and sea_cucumber: keep the feet on the floor; the path's z is ignored.
    crawl: bool = False
    # 1 fades the body into the water; the bulb of an anglerfish keeps shining alone.
    hide_keys: Annotated[list[DaylightKey], Field(max_length=12)] = []
    # Number of animals: 2-400 in a school (default 120), 1-40 loose amphipods (default
    # 1), 1 for all others. spread is the extent of the group in metres, avoid lists
    # animals a school keeps clear of.
    count: Annotated[int, Field(ge=1, le=400)] | None = None
    spread: tuple[
        Annotated[float, Field(gt=0, le=80)],
        Annotated[float, Field(gt=0, le=80)],
        Annotated[float, Field(gt=0, le=80)],
    ] | None = None
    avoid: Annotated[list[Name], Field(max_length=4)] = []

    @model_validator(mode="after")
    def sensible(self):
        small, usual, large = LENGTHS[self.species]
        self.length = usual if self.length is None else self.length
        if not small <= self.length <= large:
            raise ValueError(f"{self.id}: a {self.species} is {small}-{large} m long")
        increasing(self.path, f"{self.id}.path")
        increasing(self.moods, f"{self.id}.moods")
        increasing(self.glow_keys, f"{self.id}.glow_keys")
        increasing(self.facing, f"{self.id}.facing")
        increasing(self.lamps_keys, f"{self.id}.lamps_keys")
        increasing(self.mouth_keys, f"{self.id}.mouth_keys")
        increasing(self.hide_keys, f"{self.id}.hide_keys")
        if self.hide_keys and self.species == "school":
            raise ValueError(f"{self.id}: a school cannot use hide_keys")
        if (self.startle is not None or self.gaze_from) and self.species != "diver":
            raise ValueError(f"{self.id}: only a diver has gaze_from and startle")
        if self.vanish is not None and self.vanish <= self.appear:
            raise ValueError(f"{self.id}: vanish must come after appear")
        school, most = self.species == "school", {"school": 400, "amphipod": 40}.get(self.species, 1)
        if self.count is None:
            self.count = 120 if school else 1
        if self.count > most or (school and self.count < 2):
            raise ValueError(f"{self.id}: count for a {self.species} is at most {most}")
        if self.spread is None:
            self.spread = (4, 2, 2) if school else (8 * self.length, 6 * self.length, 3 * self.length)
        if self.crawl and self.species not in ("amphipod", "sea_cucumber"):
            raise ValueError(f"{self.id}: a {self.species} cannot crawl")
        if self.avoid and self.species != "school":
            raise ValueError(f"{self.id}: only a school can avoid others")
        return self


class Dust(Strict):
    """Mud thrown up at a place on the floor, for a landing. reach is how far it rolls."""

    t: Time
    at: tuple[Metre, Metre]
    reach: Annotated[float, Field(gt=0, le=20)] = 3


class Landmark(Strict):
    """Something huge to pass: a liner's bow, nose along the heading, or a ghostly peak that
    shows a height. It exists between its first and last waypoint."""

    kind: Literal["wreck_bow", "mountain"]
    # Length of the bow or half the width of the mountain, which is as tall as this.
    size: Annotated[float, Field(ge=5, le=200)] = 40
    path: Annotated[list[Waypoint], Field(min_length=2, max_length=12)]
    heading: Annotated[float, Field(ge=-360, le=360)] = 0
    pitch: Annotated[float, Field(ge=-90, le=90)] = 0
    roll: Annotated[float, Field(ge=-90, le=90)] = 0
    light: Annotated[float, Field(ge=0, le=4)] = 1

    @model_validator(mode="after")
    def ordered(self):
        increasing(self.path, f"{self.kind}.path")
        return self


class Clearing(Strict):
    """No plant or rock reaches above ``at`` within ``radius``."""

    at: Point
    radius: Annotated[float, Field(gt=0, le=20)]


class CameraKey(Strict):
    """Metres. With follow set, both points are offsets from that animal."""

    t: Time
    at: Point
    look: Point


def increasing(keys, name):
    if any(b.t <= a.t for a, b in zip(keys, keys[1:])):
        raise ValueError(f"{name}: times must increase")


class Params(Strict):
    depth: Annotated[list[DepthKey], Field(min_length=1, max_length=12)] = [
        DepthKey(t=0, metres=15)
    ]
    # Fastest visible fall in metres a second for scale 1. Specks blur into streaks.
    rush: Annotated[float, Field(ge=0.5, le=40)] = 3
    creatures: Annotated[list[Creature], Field(max_length=12)] = []
    camera: Annotated[list[CameraKey], Field(min_length=1, max_length=16)]
    follow: Name | None = None
    lens_mm: Annotated[float, Field(ge=12, le=120)] = 32
    # Metres of camera sway; keep it near 1 % of the distance to the subject.
    handheld: Annotated[float, Field(ge=0, le=2)] = 0
    # Lens blur: 0 is off, small values blur more. Focus is on the followed animal
    # or the camera target.
    fstop: Annotated[float, Field(ge=0, le=22)] = 0

    environment: Environment = "open_water"
    # Height of the floor at the scene origin once it has been reached.
    floor: Annotated[float, Field(ge=-200, le=0)] = -3
    # Real depth of the floor: descending toward it makes it rise into view.
    floor_depth: Annotated[float, Field(ge=2, le=11000)] | None = None
    # Size of plants, rocks, ripples and light patterns: 1 suits a diver, 0.1 a small
    # fish, 6 a whale.
    scale: Annotated[float, Field(ge=0.03, le=12)] = 1
    density: Annotated[float, Field(ge=0, le=2)] = 1
    # Plants and rocks keep out of the way of the camera and the animals, so the same place
    # looks different in every shot. Two shots with the same clearings, seed, floor, scale,
    # visibility and density share one garden.
    clearings: Annotated[list[Clearing], Field(max_length=16)] = []
    landmarks: Annotated[list[Landmark], Field(max_length=3)] = []
    # Clouds of mud from things that land.
    dust: Annotated[list[Dust], Field(max_length=4)] = []
    # Distance in metres at which things are almost lost in the water.
    visibility: Annotated[float, Field(ge=0.5, le=250)] = 25

    rays: Annotated[float, Field(ge=0, le=2.5)] = 1
    caustics: Annotated[float, Field(ge=0, le=3)] = 1
    snow: Annotated[float, Field(ge=0, le=2)] = 1
    # Floating glowing specks.
    sparks: Annotated[float, Field(ge=0, le=2)] = 0
    # Their brightness over time, for lamps that go out and let them show.
    sparks_keys: Annotated[list[Level], Field(max_length=12)] = []
    # Brightness of glowing plants. On a reef corals and anemones fluoresce, which is
    # off unless glow or glow_keys is given.
    glow: Annotated[float, Field(ge=0, le=3)] | None = None
    glow_keys: Annotated[list[Level], Field(max_length=12)] = []
    # Sunlight independent of depth: 1 is noon and 0 is night. Scales surface light,
    # rays, caustics and the brightness of the water.
    daylight: Annotated[list[DaylightKey], Field(max_length=12)] = []
    # Share of the light lost while something huge passes overhead. The water keeps its colour.
    shade_keys: Annotated[list[DaylightKey], Field(max_length=12)] = []
    # Soft blue light that keeps shapes readable, a neutral light on the subject and
    # a lamp at the camera.
    fill: Annotated[float, Field(ge=0, le=4)] = 1
    key: Annotated[float, Field(ge=0, le=4)] = 1
    headlight: Annotated[float, Field(ge=0, le=4)] = 0
    bloom: Annotated[float, Field(ge=0, le=1)] = 0.6

    # Every motion returns to its start at the end of the shot. Paths, depth and
    # camera close by themselves: leave out the final key that repeats the first.
    loop: bool = False

    @model_validator(mode="after")
    def references(self):
        ids = [c.id for c in self.creatures]
        if len(ids) != len(set(ids)):
            raise ValueError("Creature ids must be unique")
        known = set(ids)
        for c in self.creatures:
            for other in [*c.avoid, *([c.gaze] if c.gaze else [])]:
                if other not in known or other == c.id:
                    raise ValueError(f"{c.id}: unknown creature {other}")
            if c.crawl and self.environment == "open_water":
                raise ValueError(f"{c.id}: crawling needs an environment with a floor")
            if self.loop and (c.facing or c.mouth_keys):
                raise ValueError(f"{c.id}: a loop cannot use facing or mouth_keys")
            if self.loop and (c.appear or c.vanish is not None):
                raise ValueError(f"{c.id}: a loop cannot use appear or vanish")
        if self.follow and self.follow not in known:
            raise ValueError(f"follow: unknown creature {self.follow}")
        if self.glow is None:
            self.glow = 0 if self.environment == "reef" and not self.glow_keys else 1
        increasing(self.depth, "depth")
        increasing(self.daylight, "daylight")
        increasing(self.shade_keys, "shade_keys")
        increasing(self.camera, "camera")
        increasing(self.glow_keys, "glow_keys")
        increasing(self.sparks_keys, "sparks_keys")
        for key in self.camera:
            if sum((a - b) ** 2 for a, b in zip(key.at, key.look)) < 1e-8:
                raise ValueError("camera: at and look must differ")
        if self.landmarks and self.loop:
            raise ValueError("landmarks pass once, so they need a shot without loop")
        if self.dust and (self.environment == "open_water" or self.loop):
            raise ValueError("dust needs an environment with a floor and no loop")
        if self.clearings and self.environment == "open_water":
            raise ValueError("clearings need an environment with a floor")
        if self.floor_depth is not None and self.environment == "open_water":
            raise ValueError("floor_depth needs an environment with a floor")
        return self
