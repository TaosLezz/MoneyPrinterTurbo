"""Pydantic shapes of the classic catalogue (shared by catalogue.py and sources.py). Streamlit-free."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from app.models.schema import TaskVideoRequest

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


class ClassicVideoRequest(TaskVideoRequest):
    """The request of the classic page. Clip lengths go up to 30 s because the old page offers them (useapi.net
    Kling and Seedance); the public REST request (``TaskVideoRequest``, up to 15 s) keeps its own limit.
    Which lengths a source really has is checked in ``admission.check`` against the catalogue."""

    video_clip_duration: int = Field(default=5, ge=1, le=30)
    # The public request replaces a blank voice by a Chinese default. Here it stays blank, so ``admission.check``
    # asks for a voice instead of reading a Vietnamese script with that one.
    voice_name: str | None = ""
    # Blank: the run gets a font that can draw the script (``fonts.pick``). The engine's default has no Vietnamese.
    font_name: str | None = ""
    # The old page's "Voiceover Mode": automatic (TTS voice), own file (upload), or no voiceover.
    voice_mode: Literal["tts", "upload", "none"] = "tts"
    # VoxCPM (self-hosted voice): reference audio and optional prompt audio as upload ids, the high-fidelity
    # switch, and the prompt transcript the person reviewed. Used only when the voice is a VoxCPM voice.
    voxcpm_reference_upload: str = Field(default="", max_length=32, pattern=r"^([0-9a-f]{32})?$")
    voxcpm_prompt_upload: str = Field(default="", max_length=32, pattern=r"^([0-9a-f]{32})?$")
    voxcpm_high_fidelity: bool = False
    voxcpm_separate_prompt: bool = False
    voxcpm_prompt_text: str = Field(default="", max_length=2000)
