"""Shapes that every part of the Studio shares: files to show and work in progress."""

from typing import Literal

from pydantic import BaseModel, Field

MediaKind = Literal["video", "audio", "image", "text", "file"]
JobState = Literal["queued", "running", "done", "failed", "cancelled", "interrupted"]
StageState = Literal["pending", "running", "done", "failed", "skipped"]


class MediaRef(BaseModel):
    """A file the browser may open. Never carries a path on this machine."""

    url: str = Field(description="Relative URL, answers Range requests")
    download: str = Field(description="Same file, sent as an attachment")
    kind: MediaKind
    name: str = Field(description="File name to show and to save under")
    mime: str
    size: int | None = None
    poster: str | None = Field(None, description="Relative URL of a small still image")
    duration: float | None = Field(None, description="Seconds, when known without decoding")
    width: int | None = None
    height: int | None = None


class Problem(BaseModel):
    code: str
    message: str
    hint: str = ""


class JobStage(BaseModel):
    key: str
    label: str
    state: StageState
    progress: float | None = Field(None, ge=0, le=1, description="Only when the engine measures it")
    seconds: float | None = Field(None, description="Time spent in this stage, when known")


class PublishResult(BaseModel):
    """One video sent to the automatic publishing service (cross-post)."""

    video_index: int | None = None
    status: Literal["processing", "success", "failed"]
    error: str | None = None
    request_id: str | None = Field(None, description="Ticket of the publishing service, for checking it there")


class Publishing(BaseModel):
    """Automatic publishing of a finished video, after the render."""

    state: Literal["pending", "processing", "complete", "failed"]
    error: str | None = None
    results: list[PublishResult] = []


class RemoteId(BaseModel):
    """An id the outside service gave for this work, so it can be found there. Not secret."""

    label: str
    value: str


class Job(BaseModel):
    """One piece of work, whichever engine does it. ``interrupted``: its process is gone
    and it left no result, for example after the computer was switched off."""

    id: str = Field(description="<engine>:<id inside the engine>")
    engine: str
    title: str
    state: JobState
    stage: str = Field("", description="What is happening now, in Vietnamese")
    stages: list[JobStage] = []
    progress: float | None = Field(None, ge=0, le=1, description="null when the engine cannot tell")
    created_at: float | None = Field(None, description="Seconds since 1970")
    started_at: float | None = None
    finished_at: float | None = None
    elapsed: float | None = Field(None, description="Seconds of work so far, or in total")
    problem: Problem | None = None
    facts: dict[str, str] = Field({}, description="Short facts to show, label to value")
    outputs: list[MediaRef] = []
    project_id: str | None = None
    parent_id: str | None = Field(None, description="The batch this job belongs to")
    can_cancel: bool = False
    can_retry: bool = False
    can_delete: bool = False
    has_log: bool = False
    publishing: Publishing | None = None
    remote_ids: list[RemoteId] | None = None
