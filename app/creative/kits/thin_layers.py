"""Macro view of layers too thin to picture, side by side at true thickness."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

SUMMARY = (
    "A macro view of two or three very thin layers lying side by side on a cut block "
    "of rock, at their true relative thickness: a film of sea water, a sheet of "
    "paper. The camera dives in from a few millimetres and a yellow bracket measures "
    "each layer. Use it after a scale comparison, such as the ocean on a planet the "
    "size of a ball next to a sheet of paper."
)
METHOD = "blender"
ASSETS = ()

Time = Annotated[float, Field(ge=0, le=60)]
Width = Annotated[float, Field(ge=0.15, le=12)]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Layer(Strict):
    """Layers are laid out from left to right."""

    kind: Literal["water", "paper"]
    micrometres: Annotated[float, Field(ge=10, le=400)]
    # When its bracket opens; leave out for no bracket.
    measure: Time | None = None


class Params(Strict):
    layers: Annotated[list[Layer], Field(min_length=2, max_length=3)]
    # Radius of the ball the layers lie on. 110 is a football.
    ball_mm: Annotated[float, Field(ge=20, le=400)] = 110
    # Width of the picture at the cut, in millimetres: [seconds, width].
    width_mm: Annotated[list[tuple[Time, Width]], Field(min_length=1, max_length=8)] = [
        (0, 5), (0.9, 0.44)
    ]
    # Height of the camera above the cut, as an angle.
    pitch: Annotated[float, Field(ge=4, le=50)] = 20
    lens_mm: Annotated[float, Field(ge=20, le=100)] = 45

    @model_validator(mode="after")
    def ordered(self):
        times = [k[0] for k in self.width_mm]
        if times != sorted(set(times)):
            raise ValueError("width_mm: times must increase")
        thick = [layer.micrometres for layer in self.layers]
        if max(thick) > 12 * min(thick):
            raise ValueError("layers: the thinnest would be lost beside the thickest")
        return self
