"""Shapes of the library API. Paths on this machine never appear in them."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from app.studio.contracts import MediaRef

ListState = Literal["done", "unknown", "error", "pending", "processing", "missing"]
TagMode = Literal["any", "all"]
SortKey = Literal[
    "date_desc",
    "date_asc",
    "title_asc",
    "title_desc",
    "duration_asc",
    "duration_desc",
    "runs_desc",
    "topic_asc",
]
WorkerAction = Literal["pause", "resume", "rescan"]


class TagOut(BaseModel):
    label: str
    origin: Literal["meta", "user", "ai"] = Field(
        description="meta: from the file, user: typed, ai: model"
    )
    origin_label: str


class LibraryItem(BaseModel):
    id: str = Field(
        description="Content id (SHA-256), the same for every copy of a file"
    )
    kind: str
    kind_label: str
    title: str
    topic: str
    voice: str
    duration: float | None
    width: int | None
    height: int | None
    ratio: str | None = Field(
        None, description="Simplified width:height, for example 9:16"
    )
    style: str | None = Field(
        None, description="Style of the newest export that used it"
    )
    tags: list[TagOut]
    state: str
    state_label: str
    runs: int = Field(description="Exports that used or made this item")
    created_at: str | None
    seen_at: str | None
    copies: int
    online_copies: int
    online: bool
    media: MediaRef | None = None


class ItemPage(BaseModel):
    items: list[LibraryItem]
    total: int
    next_cursor: str | None
    sort: str


class FacetOption(BaseModel):
    value: str
    label: str
    count: int


class Facets(BaseModel):
    kinds: list[FacetOption]
    tags: list[FacetOption]
    voices: list[FacetOption]
    topics: list[FacetOption]
    sources: list[FacetOption]
    styles: list[FacetOption]


class Summary(BaseModel):
    exports: int = Field(description="Videos made, counting each export")
    items: int = Field(description="Distinct contents")
    copies: int = Field(description="Files on disk that the library knows")
    waiting: int = Field(description="Items waiting for AI tagging while readable")


class Location(BaseModel):
    source: str
    file_name: str
    online: bool
    credit: str = ""


class RunItem(BaseModel):
    asset_id: str
    title: str
    kind: str
    kind_label: str
    role: str
    scene: int = Field(description="Scene number, 0 for the whole video")


class Run(BaseModel):
    run: str
    output_id: str
    output_title: str
    style: str = ""
    topic: str = ""
    voice: str = ""
    revision: str = ""
    has_voice_report: bool = False
    flagged: str = Field("", description="Scenes the report asks to listen to again")
    has_scene_record: bool
    items: list[RunItem]


class ItemDetail(LibraryItem):
    can_reveal: bool = False
    body: str = Field("", description="Script or narration text, when the item has one")
    error: str = ""
    locations: list[Location]
    credits: list[str]
    exports: list[Run] = Field(description="Exports made from this item")
    used_in: list[Run] = Field(description="Exports where this item was used as a part")


class LibraryReport(BaseModel):
    text: str


class LibraryCompareIn(BaseModel):
    ids: list[str] = Field(min_length=2, max_length=4)


class CompareOut(BaseModel):
    items: list[ItemDetail]


class TagPatchIn(BaseModel):
    add_tags: list[str] = Field([], max_length=30)
    remove_tags: list[str] = Field([], max_length=30)


class BulkTagIn(TagPatchIn):
    ids: list[str] = Field(min_length=1, max_length=500)


class BulkTagOut(BaseModel):
    updated: int


class DownloadIn(BaseModel):
    ids: list[str] = Field(min_length=1, max_length=200)


class SourceOut(BaseModel):
    id: str = Field(description="Opaque id; the folder itself is never shown")
    label: str
    builtin: bool
    online: bool
    files: int
    error: str = ""
    can_remove: bool


class SourcesOut(BaseModel):
    status: str
    paused: bool
    last_scan_at: str | None
    sources: list[SourceOut]
    errors: list[str]


class SourceIn(BaseModel):
    path: str = Field(
        min_length=1,
        max_length=1000,
        description="Full folder path typed on this computer",
    )


class WorkerIn(BaseModel):
    action: WorkerAction


class BackupOut(BaseModel):
    file_name: str
    created_at: str
