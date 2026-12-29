"""One read model for every batch: a topic that makes several films side by side.

Engine ``creative`` (topic requests): one batch per request folder. The Local series engine
joins this list in its own step. Each item says what it is, what it is waiting for and,
when finished, its film and score. Nothing here starts work.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.studio.creative import jobs, requests


class BatchItem(BaseModel):
    n: int
    idea: str
    script: str
    style: str
    voice: str = Field("", description="Voice of the storyboard; empty when not written yet")
    writer: str = Field("", description="Writer role as it was when the run started")
    state: str = Field(description="queued, running, done, failed or written")
    stage: str = ""
    percent: float | None = None
    film: dict | None = None
    score: float | None = None
    error: str = ""


class BatchSummary(BaseModel):
    id: str
    engine: str
    title: str
    count: int
    done: int
    state: str
    created_at: str


class BatchDetail(BatchSummary):
    items: list[BatchItem] = []
    warnings: list[str] = []


def _state_of(detail: requests.RequestDetail) -> str:
    if detail.state in jobs.ACTIVE:
        return detail.state
    if detail.budget_reached or detail.errors:
        return "failed"
    return "done" if detail.videos and all(v.video for v in detail.videos) else "written"


def _writer_text(writers: list[dict]) -> str:
    """The writer role that wrote the scripts, as it was when the run started."""
    for row in writers:
        if row.get("role") == "writer":
            return f"{row.get('provider')}/{row.get('model')}" if row.get("model") else str(row.get("provider"))
    return ""


def _detail_to_batch(detail: requests.RequestDetail) -> BatchDetail:
    items = []
    for video in detail.videos:
        state = "failed" if video.error else ("done" if video.video else (
            detail.state if detail.state in jobs.ACTIVE else "written"))
        items.append(BatchItem(
            n=video.n, idea=video.idea, script=video.script, style=detail.style,
            writer=_writer_text(detail.writers), voice=video.voice,
            state=state, stage=detail.stage if state in jobs.ACTIVE else "",
            percent=detail.percent if state in jobs.ACTIVE else None,
            film=video.video, score=video.score, error=video.error,
        ))
    done = sum(1 for i in items if i.state == "done")
    warnings = [f"{k}: {v}" for k, v in detail.errors.items()] if detail.errors else []
    return BatchDetail(
        id=detail.id, engine="creative", title=detail.topic, count=detail.count, done=done,
        state=_state_of(detail), created_at=detail.created_at, items=items, warnings=warnings,
    )


def list_batches() -> list[BatchSummary]:
    out = []
    for summary in requests.list_requests():
        out.append(BatchSummary(id=summary.id, engine="creative", title=summary.topic,
                                count=summary.count, done=0, state=summary.state,
                                created_at=summary.created_at))
    return out


def get_batch(name: str) -> BatchDetail:
    return _detail_to_batch(requests.get(name))
