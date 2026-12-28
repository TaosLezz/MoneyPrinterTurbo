"""Cutaway of the Mariana Trench with Mount Everest lowered into it."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, model_validator

SUMMARY = (
    "A cutaway of the real Mariana Trench: rock section, water column and surface. "
    "Mount Everest, from real terrain and at the same vertical scale, sinks to the "
    "trench floor and its summit stops about two kilometres under water. Use it for "
    "one beat about how deep the deepest ocean is."
)
METHOD = "blender"
ASSETS = ("terrain_mariana", "everest")

Time = Annotated[float, Field(ge=0, le=60)]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Eye(Strict):
    """x and z are kilometres (z is true depth), distance is kilometres."""

    t: Time
    x: Annotated[float, Field(ge=-60, le=60)] = 0
    z: Annotated[float, Field(ge=-12, le=12)]
    distance: Annotated[float, Field(ge=10, le=250)]
    side: Annotated[float, Field(ge=-60, le=60)] = 0
    lift: Annotated[float, Field(ge=-20, le=45)] = 6


class Params(Strict):
    sink: tuple[Time, Time] = (0.5, 4.5)
    eyes: Annotated[list[Eye], Field(min_length=1, max_length=12)]
    vertical_scale: Annotated[float, Field(ge=1, le=8)] = 3
    lens_mm: Annotated[float, Field(ge=15, le=120)] = 40
    # When a line starts to grow from the summit up to the surface, after the sink.
    measure: Time | None = None

    @model_validator(mode="after")
    def ordered(self):
        times = [e.t for e in self.eyes]
        if times != sorted(set(times)) or self.sink[1] <= self.sink[0]:
            raise ValueError("times must increase")
        if self.measure is not None and self.measure < self.sink[1]:
            raise ValueError("measure must start after the mountain has landed")
        return self
