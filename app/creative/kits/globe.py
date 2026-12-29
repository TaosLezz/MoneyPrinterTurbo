"""Measured Earth with a sea level that can move."""

from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, model_validator

from app.creative.assets import REGIONS

SUMMARY = (
    "The real Earth from space, built from measured terrain and sea-floor depth. "
    "The sea level is animated in metres, so oceans can drain or flood and expose "
    "true shelves, ridges and trenches. Clouds, air glow, dryness, sun and a free "
    "camera (whole planet to one region) are animated. Relief is exaggerated. A "
    "football of equal size can roll in beside the planet to give a sense of scale."
)
METHOD = "blender"
ASSETS = ("terrain_world", "earth_color")


def assets(params):
    detail = params["detail"]
    return () if detail == "none" else (f"terrain_{detail}",)


Time = Annotated[float, Field(ge=0, le=120)]
Unit = Annotated[float, Field(ge=0, le=1)]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class View(Strict):
    """Look at a surface point. pitch 90 is straight down, 10 is near the ground."""

    t: Time
    lat: Annotated[float, Field(ge=-85, le=85)]
    lon: Annotated[float, Field(ge=-360, le=360)]
    heading: Annotated[float, Field(ge=-360, le=360)] = 0
    pitch: Annotated[float, Field(ge=5, le=90)] = 90
    range: Annotated[float, Field(ge=0.01, le=12)] = 3
    # 1 looks at the planet's centre (whole globe), 0 at the surface point.
    centre: Unit = 1
    # Metres above sea level of the surface point: -9000 takes the camera down
    # between the walls of a trench.
    height: Annotated[float, Field(ge=-11000, le=9000)] = 0


class Sun(Strict):
    """Measured at one surface point: ``at`` (lat, lon), or the first view's."""

    at: tuple[Annotated[float, Field(ge=-85, le=85)],
              Annotated[float, Field(ge=-360, le=360)]] | None = None
    azimuth: Annotated[float, Field(ge=-360, le=360)] = 300
    elevation: Annotated[float, Field(ge=-30, le=90)] = 35
    strength: Annotated[float, Field(ge=0, le=20)] = 5


class Route(Strict):
    """A dashed footpath drawn over the ground through [lat, lon] points."""

    points: Annotated[
        list[tuple[Annotated[float, Field(ge=-85, le=85)],
                   Annotated[float, Field(ge=-360, le=360)]]],
        Field(min_length=2, max_length=200),
    ]
    draw: tuple[Time, Time]
    color: Annotated[str, Field(pattern=r"^#[0-9a-fA-F]{6}$")] = "#FFC83D"


Slide = Annotated[
    list[tuple[Time, Annotated[float, Field(ge=-0.8, le=0.8)]]],
    BeforeValidator(lambda v: [(0, v)] if isinstance(v, (int, float)) else v),
    Field(min_length=1),
]


class Params(Strict):
    level: Annotated[
        list[tuple[Time, Annotated[float, Field(ge=-11000, le=100)]]],
        Field(min_length=1, max_length=40),
    ] = [(0, 0)]
    views: Annotated[list[View], Field(min_length=1, max_length=20)]
    sun: Sun = Sun()
    clouds: Annotated[list[tuple[Time, Unit]], Field(min_length=1)] = [(0, 0.6)]
    # Seconds already drifted at the start; match it across shots or for a loop.
    clouds_from: Annotated[float, Field(ge=-120, le=120)] = 0
    dryness: Annotated[list[tuple[Time, Unit]], Field(min_length=1)] = [(0, 0)]
    air: Annotated[list[tuple[Time, Unit]], Field(min_length=1)] = [(0, 1)]
    exaggeration: Annotated[float, Field(ge=1, le=60)] = 18
    lens_mm: Annotated[float, Field(ge=12, le=200)] = 50
    # Slide the picture, in frame widths: shift_x 0.25 puts the planet a quarter
    # frame to the left, shift_y 0.25 the same distance down. One number or keys.
    shift_x: Slide = [(0, 0)]
    shift_y: Slide = [(0, -0.04)]
    # A ball as large as the planet rolls in beside it and out again: (in, out).
    football: tuple[Time, Time] | None = None
    # "below_right" leaves room for two larger balls in a vertical picture.
    football_at: Literal["right", "below_right"] = "right"
    route: Route | None = None
    sway: Annotated[float, Field(ge=0, le=1)] = 0.15
    # A tile of 1.8 km terrain laid into the globe, for close views of that area.
    detail: Literal["none", "sunda", "atlantic", "mariana"] = "none"
    # (lat, lon, degrees across): lay only this part of the tile, on a finer grid with
    # broken rock. For a camera low above the ground.
    close: tuple[Annotated[float, Field(ge=-85, le=85)],
                 Annotated[float, Field(ge=0, le=360)],
                 Annotated[float, Field(ge=3, le=16)]] | None = None

    @model_validator(mode="after")
    def ordered(self):
        for name in ("level", "clouds", "dryness", "air", "shift_x", "shift_y"):
            times = [k[0] for k in getattr(self, name)]
            if times != sorted(set(times)):
                raise ValueError(f"{name}: times must increase")
        times = [v.t for v in self.views]
        if times != sorted(set(times)):
            raise ValueError("views: times must increase")
        if self.close:
            if self.detail == "none":
                raise ValueError("close: needs a detail tile")
            south, north, west, east, _ = REGIONS[f"terrain_{self.detail}"]
            lat, lon, half = self.close[0], self.close[1], self.close[2] / 2
            if not (south <= lat - half and lat + half <= north and west <= lon - half and lon + half <= east):
                raise ValueError(f"close: must lie inside latitude {south}-{north}, longitude {west}-{east}")
        if self.football and self.football[1] < self.football[0] + 1:
            raise ValueError("football: must stay at least one second")
        return self
