"""Macro view of layers too thin to picture, side by side at true thickness."""

from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, model_validator

SUMMARY = (
    "A macro view of two or three very thin layers lying side by side on a cut block "
    "of rock, at their true relative thickness: a film of sea water, a sheet of "
    "paper. The camera dives in from a few centimetres, where the print on the paper "
    "can be read, to its fibres at the cut, and a yellow bracket measures "
    "each layer. Use it after a scale comparison, such as the ocean on a planet the "
    "size of a ball next to a sheet of paper."
)
METHOD = "blender"
ASSETS = ()

Time = Annotated[float, Field(ge=0, le=60)]
Width = Annotated[float, Field(ge=0.15, le=40)]


def keys(low, high):
    """One number, or [seconds, value] keys."""
    return Annotated[
        list[tuple[Time, Annotated[float, Field(ge=low, le=high)]]],
        BeforeValidator(lambda v: [(0, v)] if isinstance(v, (int, float)) else v),
        Field(min_length=1, max_length=8),
    ]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Layer(Strict):
    """Layers are laid out from left to right."""

    kind: Literal["water", "paper"]
    micrometres: Annotated[float, Field(ge=10, le=400)]
    # When its bracket opens; leave out for no bracket.
    measure: Time | None = None
    # Printed on a sheet of paper, line by line; its corner is at the end of the text.
    text: Annotated[str, Field(max_length=600)] = ""
    text_mm: Annotated[float, Field(ge=1, le=12)] = 3.6

    @model_validator(mode="after")
    def printable(self):
        if self.text and self.kind != "paper":
            raise ValueError("text: only paper can be printed on")
        return self


class Params(Strict):
    layers: Annotated[list[Layer], Field(min_length=2, max_length=3)]
    # Radius of the ball the layers lie on. 110 is a football.
    ball_mm: Annotated[float, Field(ge=20, le=400)] = 110
    # Width of the picture at the cut, in millimetres: [seconds, width].
    width_mm: Annotated[list[tuple[Time, Width]], Field(min_length=1, max_length=8)] = [
        (0, 5), (0.9, 0.44)
    ]
    # "out" arrives already moving, "in_out" holds the first picture for a moment.
    dive: Literal["out", "in_out"] = "out"
    # Height of the camera above the cut, as an angle. One number or keys.
    pitch: keys(4, 80) = [(0, 20)]
    # The point looked at, in picture widths behind the cut and to the right.
    look_in: keys(0, 1.5) = [(0, 0)]
    look_right: keys(-1, 1) = [(0, 0)]
    # Picture widths above the layers: 0.2 moves them down in the frame, so that less
    # of the bare ground below them shows.
    look_up: keys(0, 0.6) = [(0, 0)]
    lens_mm: Annotated[float, Field(ge=20, le=100)] = 45

    @model_validator(mode="after")
    def ordered(self):
        for name in ("width_mm", "pitch", "look_in", "look_right", "look_up"):
            times = [k[0] for k in getattr(self, name)]
            if times != sorted(set(times)):
                raise ValueError(f"{name}: times must increase")
        thick = [layer.micrometres for layer in self.layers]
        if max(thick) > 12 * min(thick):
            raise ValueError("layers: the thinnest would be lost beside the thickest")
        return self
