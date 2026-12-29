"""One batch model for the whole Studio: a topic that makes several films, side by side.

A batch is a parent record on disk (``<creative home>/batches/<id>/batch.json``) with one child
run. The child is a Creative Engine topic request (count 1–10) or a local series. Its items are read
from the child's own files, so what is shown is what the engine wrote. The child folder name is
fixed by its content (requests) or stored in the parent before the start (series), and a child
that is already there is never started again: a restart resumes, it does not resubmit.

Known limits: a single child per batch, so no sequential submission yet; retry only for
creative requests (continue); cancel stops the child run.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime
from pathlib import Path

from pydantic import BaseModel, Field

from app.studio import background
from app.studio import media as media_service
from app.studio.creative import jobs, requests as requests_service, series as series_service
from app.studio.creative.requests import RequestIn
from app.studio.creative.series import SeriesStart
from app.studio.errors import StudioError


class Item(BaseModel):
    n: int
    engine: str
    job_id: str = ""
    project_id: str | None = None
    state: str
    stage: str = ""
    percent: float | None = None
    title: str = ""
    idea: str = ""
    script: str = ""
    style: str = ""
    voice: str = ""
    provider: str = ""
    film: dict | None = None
    score: float | None = None
    error: str = ""


class BatchOptions(BaseModel):
    count: int = Field(1, ge=1, le=10, description="Films for a creative batch; ignored for a series")
    seconds: int = Field(30, ge=15, le=90)
    aspect_ratio: str = Field("9:16", pattern=r"^(9:16|16:9|1:1)$")
    style: str = Field("", max_length=200)
    build: bool = False


class BatchIn(BaseModel):
    engine: str = Field(pattern=r"^(creative|series)$")
    topic: str = Field(min_length=1, max_length=300)
    options: BatchOptions = BatchOptions()
    consent: bool = Field(False, description="Paid writers: consent for this run only, never stored")
    budget_usd: float = Field(0, ge=0, le=100)
    prices: dict[str, dict] = {}


class BatchSummary(BaseModel):
    id: str
    engine: str
    topic: str
    created_at: str
    state: str
    done: int
    total: int


class BatchDetail(BatchSummary):
    options: BatchOptions
    items: list[Item] = []
    warnings: list[str] = []


def _root() -> Path:
    return media_service._creative_home() / "batches"


def _record(batch_id: str) -> dict:
    try:
        return json.loads((_root() / batch_id / "batch.json").read_text("utf8"))
    except (OSError, ValueError):
        raise StudioError(404, "not_found", "Không tìm thấy lô phim này.") from None


def _save(batch_id: str, record: dict) -> None:
    folder = _root() / batch_id
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "batch.json").write_text(json.dumps(record, ensure_ascii=False, indent=1), "utf8")


def create(body: BatchIn) -> BatchDetail:
    batch_id = uuid.uuid4().hex
    record = {
        "id": batch_id, "engine": body.engine, "topic": " ".join(body.topic.split()),
        "options": body.options.model_dump(), "created_at": datetime.now().isoformat(timespec="seconds"),
        "children": [], "cancelled": False,
    }
    _save(batch_id, record)  # the parent exists before any child is started
    if body.engine == "creative":
        detail = requests_service.create(RequestIn(
            topic=body.topic, count=body.options.count, seconds=body.options.seconds,
            aspect_ratio=body.options.aspect_ratio, style=body.options.style, build=body.options.build,
            consent=body.consent, budget_usd=body.budget_usd, prices=body.prices,
        ))
        child = detail.id
    else:
        child = series_service.start(SeriesStart(topic=body.topic)).id
    record["children"] = [{"n": 1, "engine": body.engine, "child_id": child}]
    _save(batch_id, record)
    return get(batch_id)


def _items(child: dict) -> list[Item]:
    if child["engine"] == "creative":
        detail = requests_service.get(child["child_id"])
        job = detail.job_id
        items = []
        for v in detail.videos:
            state = "failed" if v.error else ("done" if v.video else
                                             (detail.state if detail.state in jobs.ACTIVE else "written"))
            items.append(Item(
                n=v.n, engine="creative", job_id=job, state=state,
                stage=detail.stage if state in jobs.ACTIVE else "",
                percent=detail.percent if state in jobs.ACTIVE else None,
                title=v.idea, idea=v.idea, script=v.script, style=detail.style, voice=v.voice,
                provider=_writer(detail.writers), film=v.video, score=v.score, error=v.error,
            ))
        return items
    detail = series_service.get(child["child_id"])
    return [Item(
        n=e.n, engine="series", job_id=detail.job_id, state=e.stage if e.stage != "waiting" else "queued",
        stage=e.stage, title=e.title, idea=e.title, voice=e.voice, provider=_writer(detail.writers),
        film=e.film, score=None, error="",
    ) for e in detail.episodes]


def _writer(writers: list[dict]) -> str:
    for row in writers:
        if row.get("role") == "writer":
            return f"{row.get('provider')}/{row.get('model')}" if row.get("model") else str(row.get("provider"))
    return ""


def _state(items: list[Item], cancelled: bool) -> str:
    if cancelled:
        return "cancelled"
    if any(i.state in jobs.ACTIVE or i.state in ("running", "build", "write", "voice") for i in items):
        return "running"
    if items and all(i.state == "done" for i in items):
        return "done"
    if any(i.state == "failed" for i in items):
        return "failed"
    return "written" if items else "queued"


def get(batch_id: str) -> BatchDetail:
    record = _record(batch_id)
    items: list[Item] = []
    for child in record.get("children", []):
        items.extend(_items(child))
    state = _state(items, record.get("cancelled", False))
    return BatchDetail(
        id=batch_id, engine=record["engine"], topic=record["topic"], created_at=record["created_at"],
        state=state, done=sum(1 for i in items if i.state == "done"), total=len(items) or record["options"]["count"],
        options=BatchOptions(**record["options"]), items=items,
    )


def list_batches() -> list[BatchSummary]:
    root = _root()
    if not root.is_dir():
        return []
    out = []
    for folder in sorted(root.iterdir(), reverse=True):
        try:
            detail = get(folder.name)
        except StudioError:
            continue
        out.append(BatchSummary(id=detail.id, engine=detail.engine, topic=detail.topic,
                                created_at=detail.created_at, state=detail.state, done=detail.done,
                                total=detail.total))
    return out


def cancel(batch_id: str) -> BatchDetail:
    record = _record(batch_id)
    record["cancelled"] = True
    _save(batch_id, record)
    for child in record.get("children", []):
        if child["engine"] == "creative":
            job = jobs.active_for(f"request:{child['child_id']}")
        else:
            job = jobs.active_for(f"series:{child['child_id']}")
        if job is not None:
            background.cancel(job)
    return get(batch_id)


def retry(batch_id: str, n: int) -> BatchDetail:
    record = _record(batch_id)
    child = next((c for c in record.get("children", []) if c["engine"] == "creative"), None)
    if child is None:
        raise StudioError(422, "retry_unsupported", "Chỉ thử lại được phim trong lô viết kịch bản.",
                          "Với loạt phim, chạy lại bằng cách tạo lô mới.")
    requests_service.continue_request(child["child_id"])
    return get(batch_id)
