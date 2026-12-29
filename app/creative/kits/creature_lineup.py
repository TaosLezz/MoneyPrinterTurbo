"""Sea animals at true relative size, side by side, from the smallest to the largest."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.creative.kits.abyss import LENGTHS

SUMMARY = (
    "A size comparison under water. Two to eight animals (hero_fish, anglerfish, "
    "jellyfish, whale_shark, giant_squid, sperm_whale, blue_whale, diver, bus) stand in "
    "a row at their true relative sizes, each swimming on the spot. The camera travels "
    "from the first to the last and backs away as they grow, so every arrival is a "
    "reveal of scale. A diver or a 12 m bus is repeated under the big ones. Give the "
    "real length of each animal and, to match narration and labels, arrival times."
)
METHOD = "blender"
ASSETS = ()


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Entry(Strict):
    species: Literal[
        "hero_fish", "anglerfish", "jellyfish", "whale_shark", "giant_squid",
        "sperm_whale", "blue_whale", "diver", "bus",
    ]
    # Metres, head to tail; bell diameter for a jellyfish. Default: the usual size.
    length: Annotated[float, Field(gt=0, le=33)] | None = None
    # Seconds at which the camera has settled on it. Give it for all or for none.
    arrive: Annotated[float, Field(ge=0, le=120)] | None = None

    @model_validator(mode="after")
    def real_size(self):
        small, usual, large = LENGTHS[self.species]
        self.length = usual if self.length is None else self.length
        if not small <= self.length <= large:
            raise ValueError(f"a {self.species} is {small}-{large} m long")
        return self


class Params(Strict):
    animals: Annotated[list[Entry], Field(min_length=2, max_length=8)]
    reference: Literal["none", "diver", "bus"] = "diver"
    # Empty space between neighbours, as a share of the larger one.
    gap: Annotated[float, Field(ge=0.05, le=1.5)] = 0.25
    # Degrees each animal turns toward the camera. 0 shows the full side.
    turn: Annotated[float, Field(ge=0, le=60)] = 24
    # Share of the frame width the animal fills at its stop.
    fill_frame: Annotated[float, Field(ge=0.3, le=0.84)] = 0.8
    # 0 fits every animal to the frame; 1 keeps one camera distance, so the small ones
    # look small and each arrival is visibly larger than the last.
    same_scale: Annotated[float, Field(ge=0, le=1)] = 0
    # Share of each step spent settled on the animal instead of travelling.
    hold: Annotated[float, Field(ge=0.1, le=0.8)] = 0.45
    lens_mm: Annotated[float, Field(ge=18, le=85)] = 35
    depth: Annotated[float, Field(ge=3, le=11000)] = 14
    environment: Literal["open_water", "seabed"] = "open_water"
    rays: Annotated[float, Field(ge=0, le=2.5)] = 1
    snow: Annotated[float, Field(ge=0, le=2)] = 0.7
    fill: Annotated[float, Field(ge=0, le=4)] = 1
    key: Annotated[float, Field(ge=0, le=4)] = 1.2
    bloom: Annotated[float, Field(ge=0, le=1)] = 0.5

    @model_validator(mode="after")
    def ordered(self):
        lengths = [a.length for a in self.animals]
        if lengths != sorted(lengths):
            raise ValueError("animals must go from the smallest to the largest")
        times = [a.arrive for a in self.animals]
        if any(t is not None for t in times):
            if any(t is None for t in times):
                raise ValueError("give arrive for every animal or for none")
            if any(b - a < 0.5 for a, b in zip(times, times[1:])):
                raise ValueError("arrivals must be at least 0.5 s apart")
        return self
