"""Pydantic shapes of the classic catalogue (shared by catalogue.py and sources.py). Streamlit-free."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

FieldType = Literal[
    "text",
    "textarea",
    "choice",
    "multichoice",
    "switch",
    "number",
    "slider",
    "color",
    "font",
    "voice",
    "file",
    "files",
]
PaidMode = Literal["none", "may_charge", "quote"]


class OptionOut(BaseModel):
    value: str | int | float | bool
    label: str
    hint: str = ""  # short plain facts from the service's own registry, e.g. "5 giây · 720p"
    disabled_reason: str | None = None


class FieldOut(BaseModel):
    param: str
    label: str
    help: str = ""
    type: FieldType
    options: list[OptionOut] = Field(default_factory=list)
    default: Any = None
    min: float | None = None
    max: float | None = None
    step: float | None = None
    advanced: bool = False
    visible_when: dict[str, list[str]] | None = None
    # Config-only options (not a VideoParams field): the "section.key" the old page writes.
    writes: str = ""
