"""Parameters of the animated cross-section: a journey along a measured axis."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field, model_validator

from app.creative.contracts import Hex, Model

METHOD = "motion2d"
ASSETS = ()
SUMMARY = (
    "An illustrated cross-section travelled by a camera along one true-to-scale "
    "vertical axis: down through the ocean or the ground, or up through the "
    "atmosphere. Layers have their own colour, light and texture; animals, "
    "vehicles and landmarks sit at their real value and get a callout with "
    "number, name and one short note as the camera reaches them; a submarine, "
    "diver, drill, balloon or rocket can lead the way and carry the light. Good "
    "for how deep, how high, what lives where, records on one scale, and a final "
    "pull-back that shows all of it at once. Hold the camera for about a second "
    "level with an item or just short of it, or its callout cannot be read. Keep items at least a quarter of the "
    "visible span apart. It cannot show maps, time series or realistic footage."
)

Value = Annotated[float, Field(ge=-1e6, le=1e9)]
Time = Annotated[float, Field(ge=0, le=120)]
Unit01 = Annotated[float, Field(ge=0, le=1)]
Label = Annotated[str, Field(max_length=48)]
Kind = Literal[
    "whale", "shark", "school", "turtle", "jellyfish", "squid", "anglerfish",
    "snailfish", "diver", "submarine", "ship", "plane", "balloon", "rocket",
    "satellite", "tower", "mountain", "fossil", "drill", "line", "point",
]


class Band(Model):
    name: Label = ""
    start: Value
    end: Value
    color: Hex
    kind: Literal["air", "space", "water", "ice", "soil", "rock", "magma"] = "water"

    @model_validator(mode="after")
    def has_thickness(self):
        if self.end <= self.start:
            raise ValueError(f"layer {self.name!r}: end must be greater than start")
        return self


class Item(Model):
    value: Value
    label: Label = ""
    note: Annotated[str, Field(max_length=90)] = ""
    kind: Kind = "point"
    # Horizontal centre and width, as fractions of the frame width.
    x: Unit01 = 0.62
    size: Annotated[float, Field(ge=0.04, le=0.9)] = 0.32
    # A tower or mountain can instead be drawn to scale from its foot at value.
    extent: Annotated[float, Field(gt=0, le=1e9)] | None = None
    color: Hex | None = None
    show_value: bool = True


class CameraKey(Model):
    at: Time
    value: Value
    # Height of the frame in axis units.
    span: Annotated[float, Field(gt=0, le=1e9)]


class Palette(Model):
    accent: Hex = "#FFC83D"
    text: Hex = "#FFFFFF"
    wall: Hex = "#1D4560"
    lamp: Hex = "#8FE3F5"


class Params(Model):
    # down: larger values are lower on screen (depth). up: altitude.
    direction: Literal["down", "up"] = "down"
    unit: Annotated[str, Field(max_length=8)] = "m"
    language: Literal["vi", "en"] = "vi"
    layers: Annotated[list[Band], Field(min_length=1, max_length=12)]
    items: Annotated[list[Item], Field(max_length=24)] = []
    camera: Annotated[list[CameraKey], Field(min_length=1, max_length=40)]
    probe: Literal["none", "submarine", "diver", "drill", "balloon", "rocket"] = "none"
    probe_x: Unit01 = 0.36
    # Rock on each side as [value, width 0-1]: the outline of the section.
    left_wall: Annotated[list[tuple[Value, Unit01]], Field(max_length=40)] = []
    right_wall: Annotated[list[tuple[Value, Unit01]], Field(max_length=40)] = []
    # Daylight is gone at this value. Omitted: no darkness.
    dark_at: Value | None = None
    particles: Unit01 = 0.6
    ruler: bool = True
    palette: Palette = Palette()

    @model_validator(mode="after")
    def in_order(self):
        for name in ("left_wall", "right_wall"):
            values = [v for v, _ in getattr(self, name)]
            if any(b <= a for a, b in zip(values, values[1:])):
                raise ValueError(f"{name} values must increase")
        times = [k.at for k in self.camera]
        if any(b <= a for a, b in zip(times, times[1:])):
            raise ValueError("camera keys must be in time order")
        for a, b in zip(self.layers, self.layers[1:]):
            if abs(b.start - a.end) > 1e-6 * max(1, abs(a.end)):
                raise ValueError(f"layer {b.name!r} must start where {a.name!r} ends")
        return self


def view(params: Params, t: float) -> tuple[float, float]:
    """Camera value and span at t, eased between keys."""
    keys = params.camera
    if t <= keys[0].at:
        return keys[0].value, keys[0].span
    for a, b in zip(keys, keys[1:]):
        if t < b.at:
            f = (t - a.at) / (b.at - a.at)
            f = f * f * f * (f * (f * 6 - 15) + 10)
            ratio = b.span / a.span
            span = a.span * ratio**f
            # While zooming, the value moves in step with the span: no swoop.
            g = f if abs(ratio - 1) < 1e-3 else (ratio**f - 1) / (ratio - 1)
            return a.value + (b.value - a.value) * g, span
    return keys[-1].value, keys[-1].span


def counter(params: dict, duration: float, step: float = 0.1) -> list[tuple[float, float]]:
    """Keyframes for a ``Hud`` counter that agrees with the picture."""
    p = Params.model_validate(params)
    count = max(1, round(duration / step))
    return [
        (round(k * duration / count, 3), round(max(0.0, view(p, k * duration / count)[0])))
        for k in range(count + 1)
    ]
