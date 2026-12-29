"""One voice model for every source: built-in engines, installed voice profiles and online services."""

from typing import Literal

from pydantic import BaseModel, Field

from app.studio.contracts import MediaRef

VoiceKind = Literal["tts", "profile"]
VoiceSource = Literal["local", "api"]
VoiceState = Literal["ready", "missing_key", "missing_model", "needs_gpu", "unknown"]


class VoiceParam(BaseModel):
    """A real parameter the engine accepts, with its range. Never invented."""

    key: str
    label: str
    min: float | None = None
    max: float | None = None
    default: float | None = None


class VoiceOut(BaseModel):
    id: str = Field(description="Stable id sent back to the engines, e.g. `Ly`, `v3:Quỳnh Anh`, `v3:ref-<key>`")
    name: str
    provider: str
    engine: str
    language: str | None = Field(None, description="Only when the provider states it")
    region: str | None = None
    language_name: str | None = Field(None, description="Vietnamese display name, e.g. Tiếng Việt")
    language_name_en: str | None = None
    region_name: str | None = Field(None, description="Vietnamese display name, e.g. Việt Nam")
    region_name_en: str | None = None
    gender: str | None = Field(None, description="Code: female, male or neutral; only when the provider states it")
    style: list[str] = Field(default_factory=list, description="Only when the provider states them")
    kind: VoiceKind
    source: VoiceSource
    state: VoiceState
    reason: str = Field("", description="Why the voice is not ready, in plain Vietnamese")
    action: str = Field("", description="What the person can do about it")
    licence: str | None = None
    preview: MediaRef | None = None
    adjustable: list[VoiceParam] = Field(default_factory=list)
    favourite: bool = False
    recent: bool = False


class VoicePage(BaseModel):
    items: list[VoiceOut]
    total: int
    page: int
    size: int
    refreshed_at: str | None = Field(None, description="When an online catalogue was last fetched, if ever")
