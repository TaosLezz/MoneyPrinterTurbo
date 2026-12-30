"""One topic, several videos: /api/v1/studio/batches.

A batch is a parent record on disk (``<creative home>/batches/<id>/batch.json``).

Creative batches (one video per item):
1. **Ideas**: one write-only Creative request with ``count`` films. Its ideas become the items.
   With ``auto`` the batch goes on to build at once; otherwise it waits in phase ``ready`` where the
   person can edit or remove items.
2. **Building**: a detached supervisor (background engine ``batch``) starts the items one after
   another. Each item is one Creative request with ``count=1`` and ``build=True``. A heavy job
   never runs in parallel because the supervisor waits for each child to end.

Crash safety: every step is written before the next one starts. An item is ``starting`` with
its child folder name recorded before the child is created; on resume an existing child folder
is adopted, never created again. Items that are ``done`` are never started again. A failed
item does not stop the rest. One supervisor per batch holds ``supervisor.lock``.

Adapter batches (``local`` = Studio Việt, ``sitcom``): the person types one idea per video
(no writer is called to invent them here). Each item is one child run started through the
engine's own start function with a key that is unique per item and attempt
(``batch-<id>-<n>-<attempt>``). The engine answers the same run for the same key, so a crash
between "started" and "recorded" adopts the run instead of starting it again. A busy GPU queue
is not a failure: the item waits in ``queued`` and the supervisor tries again.
Studio Việt stops through its job source.

Series batches keep the old single-child behaviour (a local series, no items).
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import time
import uuid
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

from filelock import FileLock, Timeout
from pydantic import BaseModel, Field

from app.creative.contracts import CreativeRequest
from app.studio import background
from app.studio import media as media_service
from app.studio.cartoons import sitcom as sitcom_service
from app.studio.cartoons.sitcom import SitcomStart
from app.studio.create import local as local_service
from app.studio.create.models import LOCAL_TOPIC_MAX, StartIn
from app.studio.create.rules import FIXED_RATIOS
from app.studio.creative import jobs, requests as requests_service, series as series_service, writers
from app.studio.creative.requests import PriceIn, RequestIn
from app.studio.creative.series import SeriesStart
from app.studio.errors import StudioError

ENGINE = "batch"  # background engine name of the supervisor job
ADAPTER_ENGINES = ("local", "sitcom", "classic")  # children started through the engine's own start function
ADAPTER_PROVIDER = {  # who writes and what runs, in people words
    "local": "Ollama trên máy này", "sitcom": "Ollama trên máy này",
    "classic": "Nguồn video miễn phí có khóa, AI viết kịch bản đã cài",
}
IDEAS_MAX = 10
NO_STOP_HINT = "Video từ kho mạng vẫn chạy đến hết. Kết quả sẽ không được thêm vào lô."
POLL_SECONDS = 2.0
LOCK_TIMEOUT = 10.0
ACTIVE_ITEM = ("starting", "running")
OPEN_ITEM = ("queued", "starting", "running")
# Crash tests replace this. Called at each step, after the step is written to disk.
def CHECKPOINT(name: str) -> None:  # noqa: N802 - replaced by tests
    return None


class Item(BaseModel):
    n: int
    state: str = Field(description="queued, starting, running, done, failed or cancelled")
    idea: str = ""
    hook: str = ""
    child_id: str = ""
    stage: str = ""
    percent: float | None = None
    style: str = ""
    voice: str = ""
    provider: str = ""
    film: dict | None = None
    script: str = Field("", description="The script the engine wrote for this video (read-only); empty until it exists")
    score: float | None = None
    error: str = ""
    hint: str = ""


class BatchOptions(BaseModel):
    count: int = Field(1, ge=1, le=50, description="Films for a creative batch (up to 50); the other engines take up to 10")
    seconds: int = Field(30, ge=15, le=90)
    aspect_ratio: str = Field("9:16", pattern=r"^(9:16|16:9|1:1)$")
    style: str = Field("", max_length=200)


class BatchIn(BaseModel):
    engine: str = Field("creative", pattern=r"^(creative|series|local|sitcom|classic)$")
    topic: str = Field(min_length=1, max_length=300)
    options: BatchOptions = BatchOptions()
    auto: bool = Field(False, description="Tự làm luôn: build every idea without the stop to review")
    consent: bool = Field(False, description="Paid writers: consent for this batch, never a standing setting")
    budget_usd: float = Field(0, ge=0, le=100, description="Limit per video; 0 means no limit")
    prices: dict[str, PriceIn] = {}
    voice: str = Field("", max_length=120, description="Studio Việt only: the voice of every video")
    ideas: list[str] = Field([], max_length=IDEAS_MAX,
                             description="local and sitcom: one idea per video, typed by the person")
    write_ideas: bool = Field(False, description="local and sitcom: the writer of the app writes the angles first")
    idempotency_key: str = Field("", max_length=80, description="Same key, same batch: a double click creates one")


class BuildIn(BaseModel):
    consent: bool = False
    budget_usd: float = Field(0, ge=0, le=100)
    prices: dict[str, PriceIn] = {}


class ItemIn(BaseModel):
    idea: str = Field(min_length=1, max_length=300)
    consent: bool = False


class ItemEdit(BaseModel):
    idea: str = Field(min_length=1, max_length=300)


class BatchSummary(BaseModel):
    id: str
    engine: str
    topic: str
    created_at: str
    state: str
    done: int
    total: int


class BatchDetail(BatchSummary):
    phase: str = ""
    auto: bool = False
    options: BatchOptions
    items: list[Item] = []
    error: str = ""
    hint: str = ""
    warnings: list[str] = []


# --- storage ----------------------------------------------------------------------------

def _root() -> Path:
    return media_service._creative_home() / "batches"


_BATCH_ID = re.compile(r"[0-9a-f]{32}")


def _folder(batch_id: str) -> Path:
    if not isinstance(batch_id, str) or not _BATCH_ID.fullmatch(batch_id):
        raise StudioError(404, "not_found", "Không tìm thấy lô phim này.")
    return _root() / batch_id


def _record(batch_id: str) -> dict:
    try:
        return json.loads((_folder(batch_id) / "batch.json").read_text("utf8"))
    except (OSError, ValueError):
        raise StudioError(404, "not_found", "Không tìm thấy lô phim này.") from None


def _save(batch_id: str, record: dict) -> None:
    folder = _folder(batch_id)
    folder.mkdir(parents=True, exist_ok=True)
    _write_json(folder / "batch.json", record)


def _write_json(path: Path, data: dict) -> None:
    temp = path.with_suffix(f".{uuid.uuid4().hex}.tmp")
    try:
        with temp.open("x", encoding="utf8") as stream:
            json.dump(data, stream, ensure_ascii=False, indent=1)
            stream.flush()
            os.fsync(stream.fileno())
        temp.replace(path)
        if os.name == "posix":
            directory = os.open(path.parent, os.O_RDONLY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
    except OSError as exc:
        temp.unlink(missing_ok=True)
        raise StudioError(503, "batch_storage", "Chưa lưu được yêu cầu tạo lô.", "Thử lại sau.") from exc


def _acquire(path: Path):
    try:
        return FileLock(str(path)).acquire(timeout=LOCK_TIMEOUT)
    except Timeout:
        raise StudioError(409, "batch_busy", "Đang cập nhật lô video.", "Thử lại sau vài giây.") from None


def _update(batch_id: str, fn: Callable[[dict], None] | None = None, **changes: Any) -> dict:
    """Read-modify-write under the batch record lock."""
    folder = _folder(batch_id)
    folder.mkdir(parents=True, exist_ok=True)
    with _acquire(folder / "record.lock"):
        record = _record(batch_id)
        if fn is not None:
            fn(record)
        record.update(changes)
        _save(batch_id, record)
        return record


def _item(record: dict, n: int) -> dict:
    found = next((i for i in record.get("items", []) if i["n"] == n), None)
    if found is None:
        raise StudioError(404, "not_found", "Không tìm thấy video này trong lô.")
    return found


def _prices(record: dict) -> dict[str, PriceIn]:
    return {k: PriceIn(**v) for k, v in (record.get("prices") or {}).items()}


def _clean(text: str) -> str:
    return " ".join(text.split())


def _child_request(record: dict, idea: str) -> CreativeRequest:
    """The same request create() makes for one item: same folder name, so a child is found again."""
    opt = record["options"]
    return CreativeRequest(topic=_clean(idea), count=1, duration=opt["seconds"],
                           aspect_ratio=opt["aspect_ratio"], style=opt["style"].strip() or "auto",
                           quality="preview")


# --- create / read ----------------------------------------------------------------------

def _idem_path() -> Path:
    return _root() / "idempotency.json"


def _idem_load() -> dict[str, Any]:
    try:
        records = json.loads(_idem_path().read_text("utf8"))
        if not isinstance(records, dict):
            raise ValueError
        return records
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        raise StudioError(503, "batch_storage", "Chưa đọc được danh sách lô.", "Thử lại sau.") from exc


def _fingerprint(body: BatchIn) -> str:
    payload = body.model_dump(mode="json", exclude={"idempotency_key"})
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf8")).hexdigest()


def create(body: BatchIn) -> BatchDetail:
    """Create a batch. With ``idempotency_key`` the same request returns the same batch (no second one)."""
    if body.engine != "creative" and body.options.count > 10:
        raise StudioError(422, "too_many", "Kiểu này làm tối đa 10 video trong một lô.",
                          "Chọn số video từ 1 đến 10, hoặc dùng Phim hoạt hình AI để làm tới 50.")
    if not body.idempotency_key and body.engine != "creative":
        return _create(body, uuid.uuid4().hex)
    # Creative requests with identical inputs share request.json even without an idempotency key.
    folder = _root()
    folder.mkdir(parents=True, exist_ok=True)
    with _acquire(folder / "create.lock"):
        if not body.idempotency_key:
            return _create(body, uuid.uuid4().hex)
        digest = _fingerprint(body)
        records = _idem_load()
        seen = records.get(body.idempotency_key)
        if seen:
            if seen.get("fingerprint") != digest:
                raise StudioError(409, "idempotency_conflict", "Mã yêu cầu này đã dùng cho một lô khác.",
                                  "Tạo lại yêu cầu với mã mới.")
            batch_id = seen["batch_id"]
            if (_folder(batch_id) / "batch.json").is_file():
                return get(batch_id)
        else:
            batch_id = uuid.uuid4().hex
            records[body.idempotency_key] = {"fingerprint": digest, "batch_id": batch_id}
            _write_json(_idem_path(), records)
        # A reservation without a parent means the process died before dispatch.
        return _create(body, batch_id)


def _create(body: BatchIn, batch_id: str) -> BatchDetail:
    if body.engine in ADAPTER_ENGINES:
        return _create_adapter(body, batch_id)
    topic = _clean(body.topic)
    record: dict[str, Any] = {
        "id": batch_id, "engine": body.engine, "topic": topic,
        "options": body.options.model_dump(), "created_at": datetime.now().isoformat(),
        "phase": "ideas" if body.engine == "creative" else "series", "auto": body.auto,
        "budget_usd": body.budget_usd, "prices": {k: v.model_dump() for k, v in body.prices.items()},
        "consent_items": 0, "children": [], "items": [], "cancelled": False, "supervisor": "",
        "error": "", "hint": "",
    }
    if body.engine == "creative":
        request = _child_request(record, topic).model_copy(update={"count": body.options.count})
        record["children"] = [{"n": 0, "engine": "creative", "role": "ideas",
                               "child_id": requests_service.folder_name(request)}]
        if body.auto and body.consent:
            record["consent_items"] = body.options.count
        record["ideas_started_at"] = time.time()
    _save(batch_id, record)  # the parent exists before any child is started
    try:
        if body.engine == "creative":
            planned = requests_service.create(RequestIn(
                topic=topic, count=body.options.count, seconds=body.options.seconds,
                aspect_ratio=body.options.aspect_ratio, style=body.options.style, build=False,
                consent=body.consent, budget_usd=body.budget_usd, prices=body.prices,
            ))
            child = planned.id
            children = [{"n": 0, "engine": "creative", "role": "ideas", "child_id": child}]
        else:
            child = series_service.start(SeriesStart(topic=topic)).id
            children = [{"n": 1, "engine": "series", "role": "series", "child_id": child}]
    except StudioError as exc:
        _update(batch_id, phase="failed", error=exc.message, hint=exc.hint)
        raise
    _update(batch_id, children=children)
    if body.engine == "creative":
        ensure_supervisor(batch_id)
    return get(batch_id)


class AnglesIn(BaseModel):
    topic: str = Field(min_length=1, max_length=300)
    count: int = Field(3, ge=1, le=IDEAS_MAX)
    seconds: int = Field(30, ge=15, le=90)
    aspect_ratio: str = Field("9:16", pattern=r"^(9:16|16:9|1:1)$")
    consent: bool = Field(False, description="Paid writer: consent for this one call")


class AnglesOut(BaseModel):
    angles: list[str] = Field(description="Different angles, equal ones removed; may be fewer than asked")
    writer: str = Field(description="Which configured writer answered, people words")
    paid: bool = Field(description="True when the writer may bill; consent was needed")


class _AnglesAnswer(BaseModel):
    angles: list[str] = Field(min_length=1, max_length=IDEAS_MAX)


def _angle_key(text: str) -> str:
    return " ".join(text.lower().split())


def angles(body: AnglesIn) -> AnglesOut:
    """Ask the configured writer (the same LLM functions the Creative engine uses) for n different angles.

    No writer ready: a 409, and the person types the angles. A paid writer: consent is required per call.
    """
    from app.creative.planner import llm  # the writer's own function; no prompt of its own beyond the brief
    from app.creative.contracts import CreativeRequest as Request

    ready = writers.readiness()
    if not ready.ready:
        raise StudioError(409, "not_ready", "Chưa có AI viết ý tưởng sẵn sàng.",
                          "Gõ ý tưởng của bạn, hoặc mở Cài đặt để thêm AI viết kịch bản.")
    paid = bool(ready.paid)
    if paid and not body.consent:
        raise StudioError(422, "consent_required", "Cần đồng ý dùng dịch vụ trả phí để viết ý tưởng.",
                          "Đánh dấu ô đồng ý, hoặc gõ ý tưởng của bạn.")
    topic = _clean(body.topic)
    request = Request(topic=topic, count=body.count, duration=body.seconds, aspect_ratio=body.aspect_ratio,
                      quality="preview", allow_paid_api=paid and body.consent)
    prompt = (f"Viết {body.count} góc nhìn khác nhau cho video ngắn về chủ đề: {topic}. "
              "Mỗi góc nhìn là một câu tiếng Việt ngắn, nói rõ điều khác với các góc nhìn còn lại. "
              "Không trùng nhau, không đánh số.")
    try:
        answer = llm.ask("ideas", prompt, _AnglesAnswer, request=request, ledger=[])
    except StudioError:
        raise
    except Exception as exc:  # the writer's own error text is not shown: it may name a key or a URL
        raise StudioError(502, "writer_failed", "AI viết ý tưởng chưa trả lời.",
                          "Thử lại, hoặc gõ ý tưởng của bạn.") from exc
    seen: set[str] = set()
    out: list[str] = []
    for text in answer.angles:
        clean = _clean(text)
        if clean and _angle_key(clean) not in seen:
            seen.add(_angle_key(clean))
            out.append(clean[:300])
    if not out:
        raise StudioError(502, "writer_failed", "AI viết ý tưởng chưa trả về ý tưởng nào.",
                          "Thử lại, hoặc gõ ý tưởng của bạn.")
    row = next((w for w in ready.writers if w.role == "ideas" and w.configured), None)
    label = (f"{row.provider}/{row.model}" if row and row.model else (row.provider if row else "writer"))
    return AnglesOut(angles=out[: body.count], writer=label, paid=paid)


def _check_idea(engine: str, idea: str) -> None:
    limit = {"sitcom": sitcom_service.TOPIC_MAX, "local": LOCAL_TOPIC_MAX}.get(engine)
    if limit and not 1 <= len(idea) <= limit:
        raise StudioError(422, "idea_length", f"Mỗi ý tưởng cần từ 1 đến {limit} ký tự.",
                          "Sửa ý tưởng rồi thử lại.")


def _create_adapter(body: BatchIn, batch_id: str) -> BatchDetail:
    """Studio Việt or sitcom: the ideas are typed here, or written first by the app's writer."""
    ideas = [_clean(idea) for idea in body.ideas if _clean(idea)]
    for idea in ideas:
        _check_idea(body.engine, idea)
    if body.write_ideas and ideas:
        raise StudioError(422, "ideas_conflict", "Chọn hoặc tự gõ ý tưởng, không cả hai.",
                          "Xóa ý tưởng đã gõ, hoặc bỏ chọn viết ý tưởng tự động.")
    if not body.write_ideas and not 1 <= len(ideas) <= IDEAS_MAX:
        raise StudioError(422, "ideas_required", "Cần từ 1 đến 10 ý tưởng cho lô này.",
                          "Nhập một ý tưởng cho mỗi video.")
    if body.write_ideas:
        ready = writers.readiness()
        if not ready.ready:
            raise StudioError(409, "not_ready", "Chưa có AI viết ý tưởng sẵn sàng.",
                              "Gõ ý tưởng của bạn, hoặc mở Cài đặt để thêm AI viết kịch bản.")
        if ready.paid and not body.consent:
            raise StudioError(422, "consent_required", "Cần đồng ý dùng dịch vụ trả phí để viết ý tưởng.",
                              "Đánh dấu ô đồng ý, hoặc gõ ý tưởng của bạn.")
    if body.engine == "classic":
        _classic_free_source()  # refuses at create time, not on the tenth video
    voice = body.voice.strip()
    if body.engine == "local":
        from app.studio.create import quick

        pick = quick.pick_vn_voice(_clean(body.topic), voice or "auto", False)
        if pick.problem is not None:
            raise StudioError(409, "not_ready", pick.problem.message, "Mở Cài đặt › Giọng nói để cài giọng đọc.")
        voice = pick.id
        if body.options.seconds % local_service.PER_LINE_SECONDS:
            raise StudioError(422, "seconds_range", "Chọn thời lượng theo từng bước 5 giây.")
        if body.options.seconds > 60:
            raise StudioError(422, "seconds_range", "Studio Việt chỉ làm video tới 60 giây.",
                              "Chọn độ dài từ 15 đến 60 giây.")
    options = body.options.model_dump()
    if body.engine in FIXED_RATIOS:
        options["aspect_ratio"] = FIXED_RATIOS[body.engine]
    if not body.write_ideas:
        options["count"] = len(ideas)
    record: dict[str, Any] = {
        "id": batch_id, "engine": body.engine, "topic": _clean(body.topic),
        "options": options,
        "created_at": datetime.now().isoformat(), "phase": "ready", "auto": body.auto,
        "budget_usd": 0, "prices": {}, "consent_items": 0, "children": [],
        "items": [_new_item(n, idea) for n, idea in enumerate(ideas, start=1)],
        "cancelled": False, "supervisor": "", "error": "", "hint": "", "voice": voice,
    }
    if body.write_ideas:
        record.update(phase="ideas", items=[], ideas_started_at=time.time(), ideas_consent=bool(body.consent))
    elif body.auto:
        record["phase"] = "building"
    _save(batch_id, record)
    if body.write_ideas or body.auto:
        ensure_supervisor(batch_id)
    return get(batch_id)


# --- adapters for the other engines ----------------------------------------------------------

class Busy(Exception):
    """The engine has no free slot right now: the item waits and is tried again."""


def _child_key(record: dict, item: dict) -> str:
    return f"batch-{record['id']}-{item['n']}-{item['attempt']}"


def _adapter_start(record: dict, item: dict) -> str:
    """Start (or adopt) the child run. Returns the engine's local id of the run."""
    key = _child_key(record, item)
    opt = record["options"]
    try:
        if record["engine"] == "local":
            run = local_service.start(StartIn(
                topic=item["idea"], voice=record.get("voice", ""), seconds=opt["seconds"],
                style="standard", writer="ollama", idempotency_key=key,
            ))
            return run.run_id
        if record["engine"] == "classic":
            return _classic_start(record, item)
        job = sitcom_service.start(SitcomStart(topic=item["idea"], idempotency_key=key))
        return job.id.split(":", 1)[-1]
    except StudioError as exc:
        if exc.code == "busy":
            raise Busy from exc
        raise
    except ValueError as exc:  # pydantic: a value the engine does not take
        raise StudioError(422, "invalid_request", "Lô này có giá trị không hợp lệ.",
                          "Sửa độ dài hoặc giọng đọc rồi tạo lại.") from exc


def _adapter_status(engine: str, child: str) -> dict[str, Any]:
    """What the engine reports for one run: state, percent (or None), stage, film, error."""
    if engine == "local":
        from app.studio.engines.vietnamese import FAILED_MESSAGE

        report = local_service.report(child)
        return {
            "state": report.state, "percent": report.progress, "stage": report.stage_label,
            "film": report.video.model_dump(mode="json") if report.video else None,
            # The tail of the log stays in the queue detail: it is not a sentence for a person.
            "voice": report.voice, "error": FAILED_MESSAGE if report.state in ("failed", "interrupted") else "",
        }
    if engine == "classic":
        from app.studio.engines.classic import ClassicSource

        found = ClassicSource().get(child)
        if found is None:
            raise StudioError(404, "not_found", "Không tìm thấy video này.")
        film = found.outputs[0].model_dump(mode="json") if found.outputs else None
        return {"state": found.state, "percent": found.progress, "stage": found.stage, "film": film,
                "voice": "", "error": found.problem.message if found.problem else ""}
    job = sitcom_service.job(child)
    film = job.outputs[0].model_dump(mode="json") if job.outputs else None
    return {
        "state": job.state, "percent": job.progress, "stage": job.stage, "film": film,
        "voice": "", "error": job.problem.message if job.problem else "",
    }


def _adapter_script(engine: str, child: str) -> str:
    """The script the engine wrote for one run, from the same readers the project page uses."""
    if engine == "local":
        from app.studio import jobs

        extras = jobs.sources()["vietnamese"].details(child)
        return (extras.script or "") if extras else ""
    if engine == "classic":
        from app.studio.engines.classic import ClassicSource

        extras = ClassicSource().details(child)
        return (extras.script or "") if extras else ""
    job = sitcom_service.job(child)
    if not job.outputs:
        return ""
    name = job.outputs[0].url.split("vn-outputs/", 1)[-1]
    data = sitcom_service._load(sitcom_service._outputs_dir() / name)
    if not data:
        return ""
    return "\n".join(f"{line.speaker}: {line.text}" for line in sitcom_service._dialogue(data[1]))


def _adapter_view(record: dict, raw: dict) -> Item:
    view = Item(**{k: raw[k] for k in ("n", "state", "idea", "hook", "child_id", "error", "hint") if k in raw})
    view.provider = ADAPTER_PROVIDER.get(record["engine"], "")
    if not raw.get("child_id") or raw["state"] in ("queued", "cancelled"):
        return view
    try:
        status = _adapter_status(record["engine"], raw["child_id"])
    except StudioError:
        return view
    view.voice = status["voice"]
    if raw["state"] in ACTIVE_ITEM and status["state"] == "cancelled":
        view.state = "cancelled"
        return view
    if raw["state"] in ACTIVE_ITEM:
        view.stage = status["stage"]
        view.percent = status["percent"]
    if status["film"] and raw["state"] == "done":
        view.film = status["film"]
    try:
        view.script = _adapter_script(record["engine"], raw["child_id"])
    except (StudioError, OSError, ValueError, KeyError):
        view.script = ""  # the script is shown when the engine has written it; no script yet is not an error
    return view


def _writer(writers_: list[dict]) -> str:
    for row in writers_:
        if row.get("role") == "writer":
            return f"{row.get('provider')}/{row.get('model')}" if row.get("model") else str(row.get("provider"))
    return ""


def _item_view(raw: dict) -> Item:
    view = Item(**{k: raw[k] for k in ("n", "state", "idea", "hook", "child_id", "error", "hint") if k in raw})
    if not raw.get("child_id") or raw["state"] == "queued" or raw["state"] == "cancelled":
        return view
    try:
        detail = requests_service.get(raw["child_id"])
    except StudioError:
        return view
    view.style = detail.style
    view.provider = _writer(detail.writers)
    if raw["state"] in ACTIVE_ITEM:
        view.stage = detail.stage
        view.percent = detail.percent
    if detail.videos:
        video = detail.videos[0]
        view.script = getattr(video, "script", "") or ""
        view.voice = video.voice
        view.film = video.video
        view.score = video.score
    return view


def _series_items(child: dict) -> list[Item]:
    detail = series_service.get(child["child_id"])
    return [Item(
        n=e.n, state=e.stage if e.stage != "waiting" else "queued", idea=e.title, hook="",
        child_id=child["child_id"], stage=e.stage, voice=e.voice, provider=_writer(detail.writers),
        film=e.film,
    ) for e in detail.episodes]


SUPERVISOR_START_GRACE = 15.0  # a supervisor that was just started takes a moment to take its lock


def _supervisor_alive(record: dict) -> bool:
    job = str(record.get("supervisor") or "")
    if not job or record.get("supervisor_closed"):
        return False
    if time.time() - float(record.get("supervisor_at") or 0) < SUPERVISOR_START_GRACE:
        return True
    return background.is_alive(background.engine_dir(ENGINE) / job)


def _batch_state(record: dict, items: list[Item]) -> str:
    if record.get("cancelled") or record.get("phase") == "cancelled":
        return "cancelled"
    phase = record.get("phase")
    if phase == "failed":
        return "failed"
    if record.get("engine") == "series":
        return _series_state(record, items)
    if phase == "ideas":
        starting = not record.get("supervisor") and time.time() - record.get("ideas_started_at", 0) < SUPERVISOR_START_GRACE
        return "writing" if starting or _supervisor_alive(record) else "interrupted"
    if phase == "ready":
        return "ready"
    states = [i.state for i in items]
    if any(s in OPEN_ITEM for s in states):
        return "running" if _supervisor_alive(record) else "interrupted"
    if states and all(s == "cancelled" for s in states):
        return "cancelled"
    done = sum(1 for s in states if s == "done")
    if done == len(states) and states:
        return "done"
    if done == 0:
        return "failed"
    return "partial"


def _series_state(record: dict, items: list[Item]) -> str:
    if any(i.state in ("running", "queued", "waiting", "write", "voice", "build") for i in items):
        return "running"
    if items and all(i.state == "done" for i in items):
        return "done"
    if any(i.state == "failed" for i in items):
        return "failed"
    return "written" if items else "queued"


def get(batch_id: str) -> BatchDetail:
    record = _record(batch_id)
    if record.get("engine") == "series":
        items: list[Item] = []
        for child in record.get("children", []):
            items.extend(_series_items(child))
    elif record.get("engine") in ADAPTER_ENGINES:
        items = [_adapter_view(record, raw) for raw in record.get("items", [])]
    else:
        items = [_item_view(raw) for raw in record.get("items", [])]
    for item in items:
        if item.state == "done" and not item.film:
            item.state = "failed"
            item.error = "Không tìm thấy tệp video."
            item.hint = "Thử dựng lại video này."
    state = _batch_state(record, items)
    if state == "interrupted" and _record(batch_id) != record:
        return get(batch_id)  # the supervisor saved its last change and ended between the two looks
    total = len(items) or record["options"]["count"]
    warnings: list[str] = []  # the header already says what to do next
    return BatchDetail(
        id=batch_id, engine=record["engine"], topic=record["topic"], created_at=record["created_at"],
        state=state, done=sum(1 for i in items if i.state == "done"), total=total,
        phase=str(record.get("phase", "")), auto=bool(record.get("auto")),
        options=BatchOptions(**record["options"]), items=items, error=record.get("error", ""),
        hint=record.get("hint", ""), warnings=warnings,
    )


def list_batches() -> list[BatchSummary]:
    root = _root()
    if not root.is_dir():
        return []
    out = []
    for folder in root.iterdir():
        if not _BATCH_ID.fullmatch(folder.name) or not (folder / "batch.json").is_file():
            continue
        try:
            detail = get(folder.name)
        except StudioError:
            continue
        out.append(BatchSummary(id=detail.id, engine=detail.engine, topic=detail.topic,
                                created_at=detail.created_at, state=detail.state, done=detail.done,
                                total=detail.total))
    return sorted(out, key=lambda row: row.created_at, reverse=True)


# --- user actions -----------------------------------------------------------------------

def _paid() -> bool:
    return bool(writers.readiness().paid)


def build(batch_id: str, body: BuildIn) -> BatchDetail:
    record = _record(batch_id)
    if record.get("phase") == "ideas" and not record.get("cancelled"):
        if not _supervisor_alive(record):
            ensure_supervisor(batch_id)
        return get(batch_id)
    if record.get("phase") == "building" and any(i["state"] in OPEN_ITEM for i in record["items"]):
        ensure_supervisor(batch_id)  # resume after an interruption: consent was given when it started
        return get(batch_id)
    if record.get("phase") != "ready":
        raise StudioError(409, "wrong_phase", "Lô này chưa sẵn sàng để dựng.",
                          "Chỉ dựng được khi các ý tưởng đã viết xong.")
    queued = [i for i in record["items"] if i["state"] == "queued"]
    for item in queued:
        _check_idea(record["engine"], item["idea"])
    if not queued:
        raise StudioError(422, "nothing_to_build", "Không còn video nào để dựng.",
                          "Thêm ý tưởng mới hoặc tạo lô khác.")
    if record.get("engine") == "creative" and _paid() and not body.consent:
        raise StudioError(422, "consent_required", "Cần đồng ý dùng dịch vụ trả phí cho lô này.",
                          "Đánh dấu ô đồng ý, hoặc chọn một AI chạy trên máy này.")
    def apply(rec: dict) -> None:
        rec["phase"] = "building"
        rec["budget_usd"] = body.budget_usd
        rec["prices"] = {k: v.model_dump() for k, v in body.prices.items()}
        rec["consent_items"] = len(queued) if body.consent else 0
    _update(batch_id, apply)
    ensure_supervisor(batch_id)
    return get(batch_id)


def add_item(batch_id: str, body: ItemIn) -> BatchDetail:
    record = _record(batch_id)
    engine = record.get("engine")
    if record.get("phase") not in ("ready", "building", "done", "failed") or engine not in ("creative", *ADAPTER_ENGINES):
        raise StudioError(409, "wrong_phase", "Không thêm được video vào lô này.",
                          "Chỉ thêm được khi lô đã có ý tưởng.")
    if engine == "creative" and _paid() and not body.consent:
        raise StudioError(422, "consent_required", "Cần đồng ý dùng dịch vụ trả phí cho video này.",
                          "Đánh dấu ô đồng ý, hoặc chọn một AI chạy trên máy này.")
    def apply(rec: dict) -> None:
        n = max([i["n"] for i in rec["items"]] or [0]) + 1
        idea = _clean(body.idea)
        _check_idea(engine, idea)
        rec["items"].append(_new_item(n, idea))
        if body.consent:
            rec["consent_items"] = rec.get("consent_items", 0) + 1
        if rec["phase"] in ("done", "failed"):
            rec["phase"] = "building"
    _update(batch_id, apply)
    if record.get("phase") in ("building", "done", "failed"):
        ensure_supervisor(batch_id)
    return get(batch_id)


def _new_item(n: int, idea: str, hook: str = "") -> dict:
    return {"n": n, "state": "queued", "idea": idea, "hook": hook, "child_id": "", "attempt": 0,
            "consent": False, "error": "", "hint": ""}


def edit_item(batch_id: str, n: int, body: ItemEdit) -> BatchDetail:
    def apply(rec: dict) -> None:
        item = _item(rec, n)
        if item["state"] != "queued":
            raise StudioError(409, "wrong_state", "Chỉ sửa được ý tưởng chưa dựng.",
                              "Video này đã bắt đầu hoặc đã xong.")
        idea = _clean(body.idea)
        _check_idea(rec["engine"], idea)
        item["idea"] = idea
    _update(batch_id, apply)
    return get(batch_id)


def remove_item(batch_id: str, n: int) -> BatchDetail:
    def apply(rec: dict) -> None:
        item = _item(rec, n)
        if item["state"] != "queued":
            raise StudioError(409, "wrong_state", "Chỉ bỏ được video chưa dựng.",
                              "Dùng Dừng để dừng video đang chạy.")
        rec["items"].remove(item)
    _update(batch_id, apply)
    return get(batch_id)


def cancel(batch_id: str) -> BatchDetail:
    record = _record(batch_id)
    if record.get("engine") in ADAPTER_ENGINES:
        def stop_all(rec: dict) -> None:
            rec["cancelled"] = True
            for item in rec.get("items", []):
                if item["state"] in OPEN_ITEM:
                    _stop_item(rec, item)
        _update(batch_id, stop_all)
        return get(batch_id)
    stops = [f"request:{c['child_id']}" for c in record.get("children", []) if c.get("engine") == "creative"]
    stops += [i["child_id"] for i in record.get("items", []) if i["state"] in ACTIVE_ITEM and i["child_id"]]
    def apply(rec: dict) -> None:
        rec["cancelled"] = True
        for item in rec.get("items", []):
            if item["state"] in OPEN_ITEM:
                item["state"] = "cancelled"
    _update(batch_id, apply)
    for key in dict.fromkeys(stops):
        jobs.stop_run(key if key.startswith("request:") else f"request:{key}")
    if record.get("engine") == "series":
        for child in record.get("children", []):
            job = jobs.active_for(f"series:{child['child_id']}")
            if job is not None:
                background.cancel(job)
    return get(batch_id)


def _stop_item(record: dict, item: dict) -> None:
    engine = record["engine"]
    if item["state"] in ACTIVE_ITEM and item["child_id"]:
        if engine in ADAPTER_ENGINES:
            _stop_adapter(engine, item["child_id"])
            if engine == "classic":
                record["hint"] = NO_STOP_HINT
        else:
            jobs.stop_run(f"request:{item['child_id']}")
    item["state"] = "cancelled"


def cancel_item(batch_id: str, n: int) -> BatchDetail:
    def apply(rec: dict) -> None:
        item = _item(rec, n)
        if item["state"] not in OPEN_ITEM:
            raise StudioError(409, "wrong_state", "Video này đã xong hoặc đã dừng.")
        _stop_item(rec, item)
    _update(batch_id, apply)
    return get(batch_id)


def retry(batch_id: str, n: int) -> BatchDetail:
    record = _record(batch_id)
    engine = record.get("engine")
    if engine == "series":
        raise StudioError(422, "retry_unsupported", "Chỉ thử lại được video trong lô viết kịch bản.",
                          "Với loạt phim, chạy lại bằng cách tạo lô mới.")
    item = _item(record, n)
    if item["state"] == "done":
        # A previously completed file can have disappeared since the last write.
        view = _adapter_view(record, item) if engine in ADAPTER_ENGINES else _item_view(item)
        if view.film:
            raise StudioError(409, "wrong_state", "Video này đã dựng xong.")
    elif item["state"] not in ("failed", "cancelled"):
        raise StudioError(409, "wrong_state", "Chỉ thử lại được video bị lỗi hoặc đã dừng.")
    if record.get("phase") not in ("building", "done"):
        raise StudioError(409, "wrong_phase", "Lô chưa dựng nên chưa thử lại được.",
                          "Bấm dựng lô trước.")
    def apply(rec: dict) -> None:
        target = _item(rec, n)
        if target["state"] != item["state"] or target["attempt"] != item["attempt"]:
            raise StudioError(409, "wrong_state", "Video này đã thay đổi. Hãy tải lại trang.")
        # Adapter engines: a new attempt is a new child key, so the engine starts a new run.
        target.update(state="queued", error="", hint="", child_id="" if engine in ADAPTER_ENGINES else target["child_id"])
        rec["phase"] = "building"
        rec["cancelled"] = False
    _update(batch_id, apply)
    ensure_supervisor(batch_id)
    return get(batch_id)


def _classic_free_source() -> tuple[str, str]:
    """Only a free stock source with its key set, and no paid writer: a batch never bills."""
    from app.studio.create.options import free_stock_source

    if writers.readiness().paid:
        raise StudioError(409, "paid_writer", "Lô này không dùng AI viết trả phí.",
                          "Chọn AI chạy trên máy này, hoặc tạo từng video riêng.")
    source = free_stock_source()
    if source is None:
        raise StudioError(409, "not_ready", "Chưa có nguồn video miễn phí nào có khóa.",
                          "Mở Cài đặt › Video và thêm khóa cho một nguồn miễn phí.")
    return source


def _classic_start(record: dict, item: dict) -> str:
    """The classic engine's own generate, for a free source only. Its claim joins a run that is still going."""
    from app.controllers.studio import classic as classic_controller
    from app.models.schema import VideoAspect
    from app.studio.classic import admission
    from app.studio.classic.models import ClassicVideoRequest

    source_id, _label = _classic_free_source()
    params = ClassicVideoRequest(
        video_subject=item["idea"], video_script="", video_language="vi", video_source=source_id,
        video_aspect=VideoAspect(record["options"]["aspect_ratio"]),
        voice_name=record.get("voice") or "vi-VN-HoaiMyNeural-Female", video_count=1,
    )
    checked = admission.check(params)
    if checked.consents:
        raise StudioError(409, "paid_source", "Nguồn này có phí, không đưa vào lô.",
                          "Chọn nguồn miễn phí có khóa, hoặc tạo video này riêng.")
    out = classic_controller.generate(classic_controller.GenerateIn(
        params=params, signature=checked.signature, consents=[]))
    return out.task_id


def _stop_adapter(engine: str, child: str) -> None:
    if engine == "sitcom":
        try:
            sitcom_service.cancel(child)
        except StudioError:
            pass  # the run already ended; the item is marked cancelled either way
    elif engine == "local":
        # The Studio Việt source stops its worker and everything it started (its own cancel, not a kill here).
        from app.studio import jobs as studio_jobs

        try:
            studio_jobs.sources()["vietnamese"].cancel(child)
        except KeyError:
            pass  # the run is gone; the item is marked cancelled either way
        except RuntimeError as exc:
            raise StudioError(409, "stop_failed", "Chưa dừng được video đang chạy trên Studio Việt.",
                              "Thử lại sau vài giây.") from exc


# --- supervisor -------------------------------------------------------------------------

def ensure_supervisor(batch_id: str) -> None:
    """Start the detached supervisor unless one is alive. Safe to call twice."""
    record = _record(batch_id)
    job = str(record.get("supervisor") or "")
    # A supervisor that signed off never looks again, even while its process is still closing.
    if job and not record.get("supervisor_closed") and background.is_alive(background.engine_dir(ENGINE) / job):
        return
    _update(batch_id, supervisor_closed=False)
    folder = background.start(
        ENGINE, f"Lô phim · {record['topic'][:50]}",
        [sys.executable, "-X", "utf8", "-m", "app.studio.batches", "--supervise", batch_id],
        workdir=background.ROOT, idempotency_key=f"batch:{batch_id}:{uuid.uuid4().hex[:10]}",
        parent_id=batch_id,
    )
    _update(batch_id, supervisor=folder.name, supervisor_at=time.time())


def _has_work(record: dict) -> bool:
    if record.get("cancelled") or record.get("engine") not in ("creative", *ADAPTER_ENGINES):
        return False
    if record.get("phase") == "ideas":
        return True
    return record.get("phase") == "building" and any(i["state"] in OPEN_ITEM for i in record["items"])


def _sign_off(batch_id: str) -> bool:
    """End the supervisor, decided under the record lock: work added before is seen here, work added
    after finds ``supervisor_closed`` and starts a new supervisor. Returns False when there is work."""
    def apply(rec: dict) -> None:
        rec["supervisor_closed"] = not _has_work(rec)
    return bool(_update(batch_id, apply)["supervisor_closed"])


def _close(batch_id: str) -> bool:
    """Mark the batch as done, unless a video was added or retried since the caller looked."""
    def apply(rec: dict) -> None:
        if rec.get("phase") == "building" and not any(i["state"] in OPEN_ITEM for i in rec["items"]):
            rec["phase"] = "done"
    return _update(batch_id, apply).get("phase") != "building"


def _advance(batch_id: str) -> bool:
    """One step. Returns True when the supervisor should look again later."""
    record = _record(batch_id)
    if record.get("cancelled"):
        return False
    if record.get("engine") in ADAPTER_ENGINES:
        return _advance_adapter(batch_id, record)
    if record.get("engine") != "creative":
        return False
    if record.get("phase") == "ideas":
        return _ideas_step(batch_id, record)
    if record.get("phase") != "building":
        return False
    item = next((i for i in record["items"] if i["state"] in ACTIVE_ITEM), None)
    if item is None:
        queued = next((i for i in record["items"] if i["state"] == "queued"), None)
        if queued is None:
            return not _close(batch_id)
        item = _begin(batch_id, queued["n"])
        if item is None:
            return True
    n = item["n"]
    if item["state"] == "starting":
        _start_child(batch_id, record, item)
        if _item(_record(batch_id), n)["state"] != "running":
            return True  # the start itself failed and is recorded; the next item goes on
    try:
        detail = requests_service.get(_child_of(batch_id, n))
    except StudioError:
        _fail(batch_id, n, "Không đọc được video này.", "Thử lại video này.")
        return True
    if detail.state in jobs.ACTIVE:
        return True
    _settle(batch_id, n, detail)
    return True


def _advance_adapter(batch_id: str, record: dict) -> bool:
    """One step for an adapter engine: start the next queued item, or look at the running one."""
    if record.get("phase") == "ideas":
        return _adapter_ideas_step(batch_id, record)
    if record.get("phase") != "building":
        return False
    n = next((i["n"] for i in record["items"] if i["state"] in ACTIVE_ITEM), None)
    if n is None:
        queued = next((i for i in record["items"] if i["state"] == "queued"), None)
        if queued is None:
            return not _close(batch_id)
        n = _begin_adapter(batch_id, queued["n"])["n"]
    item = _item(_record(batch_id), n)
    def transition(**changes: Any) -> dict:
        # A stop or retry can arrive while the engine starts or reports its result.
        def apply(rec: dict) -> None:
            current = _item(rec, n)
            if current["state"] == item["state"] and current["attempt"] == item["attempt"]:
                current.update(changes)
        return _item(_update(batch_id, apply), n)

    if item["state"] == "starting":
        try:
            child = _adapter_start(record, item)
        except Busy:
            transition(state="queued")  # the GPU slot is taken: wait
            return True
        except StudioError as exc:
            transition(state="failed", error=exc.message, hint=exc.hint)
            return True
        CHECKPOINT("child_started")
        attached = transition(state="running", child_id=child)
        if attached["child_id"] != child:
            _stop_adapter(record["engine"], child)
            return True
        CHECKPOINT("running")
        item = _item(_record(batch_id), n)
    if item["state"] != "running":
        return True
    try:
        status = _adapter_status(record["engine"], item["child_id"])
    except StudioError:
        return True  # the engine has not written its first file yet; look again
    if status["state"] in ("queued", "running", "unknown"):
        return True
    if status["state"] == "cancelled":
        # Stopped on purpose (from the batch, the item, or the queue): shown as stopped, never as failed.
        transition(state="cancelled", hint="")
        return True
    if status["state"] == "done" and status["film"]:
        transition(state="done", error="", hint="")
        CHECKPOINT("settled")
        return True
    transition(state="failed", error=status["error"] or "Chưa dựng được video này.", hint="Thử lại video này.")
    CHECKPOINT("settled")
    return True


def _adapter_ideas_step(batch_id: str, record: dict) -> bool:
    """The writer writes the angles once. Failure hands the batch to the person (phase ready, no items)."""
    opt = record["options"]
    # A restart must not repeat a paid call on the original approval.
    if record.get("ideas_consent"):
        _update(batch_id, ideas_consent=False)
    try:
        out = angles(AnglesIn(topic=record["topic"], count=opt["count"], seconds=opt["seconds"],
                              aspect_ratio=opt["aspect_ratio"], consent=bool(record.get("ideas_consent"))))
    except StudioError as exc:
        _update(batch_id, phase="ready", error=exc.message, hint=exc.hint)
        return False
    items = [_new_item(n, angle) for n, angle in enumerate(out.angles, start=1)]
    try:
        for item in items:
            _check_idea(record["engine"], item["idea"])
    except StudioError as exc:
        _update(batch_id, phase="ready", items=items, error=exc.message, hint=exc.hint)
        return False
    CHECKPOINT("ideas_written")
    phase = "building" if record.get("auto") else "ready"
    _update(batch_id, phase=phase, items=items, error="", hint=f"Ý tưởng do {out.writer} viết. Sửa trước khi dựng."
            if phase == "ready" else "", options={**opt, "count": len(items)})
    return phase == "building"


def _begin_adapter(batch_id: str, n: int) -> dict:
    """queued → starting, with the attempt written first: the child key is then fixed for this attempt."""
    holder: dict[str, dict] = {}
    def apply(rec: dict) -> None:
        item = _item(rec, n)
        if item["state"] != "queued" or rec.get("cancelled"):
            holder["item"] = dict(item)
            return
        item.update(state="starting", attempt=item.get("attempt", 0) + 1, error="", hint="", child_id="")
        holder["item"] = dict(item)
    _update(batch_id, apply)
    CHECKPOINT("begin")
    return holder["item"]


def _child_of(batch_id: str, n: int) -> str:
    return _item(_record(batch_id), n)["child_id"]


def _ideas_step(batch_id: str, record: dict) -> bool:
    if not record.get("children"):
        _update(batch_id, phase="failed", error="Không tìm thấy lượt viết ý tưởng.", hint="Tạo lô mới.")
        return False
    child = record["children"][0]["child_id"]
    try:
        detail = requests_service.get(child)
    except StudioError:
        _update(batch_id, phase="failed", error="Không tìm thấy lượt viết ý tưởng.",
                hint="Tạo lô mới.")
        return False
    if detail.state in jobs.ACTIVE:
        return True
    if not detail.ideas:
        reason = next(iter(detail.errors.values()), "") or "Chưa viết được ý tưởng nào."
        _update(batch_id, phase="failed", error=reason,
                hint="Mở Cài đặt, kiểm tra AI viết kịch bản, rồi tạo lô mới.")
        return False
    items = [_new_item(n, idea.title, idea.hook)
             for n, idea in enumerate(detail.ideas[: record["options"]["count"]], start=1)]
    CHECKPOINT("ideas_written")
    phase = "building" if record.get("auto") else "ready"
    _update(batch_id, phase=phase, items=items)
    CHECKPOINT("ideas_recorded")
    return phase == "building"


def _begin(batch_id: str, n: int) -> dict | None:
    """queued → starting, with the child name written first. A crash after this line is recovered."""
    holder: dict[str, dict] = {}
    def apply(rec: dict) -> None:
        item = _item(rec, n)
        if rec.get("cancelled") or item["state"] != "queued":
            return
        child = _child_request(rec, item["idea"]) if item["idea"] else None
        item.update(state="starting", attempt=item["attempt"] + 1, error="", hint="",
                    child_id=requests_service.folder_name(child) if child else "")
        # The output folder is reused across retries. Remember which job predates this attempt.
        previous = _existing_child(item["child_id"])
        item["previous_job"] = previous.job_id if previous and previous.state not in jobs.ACTIVE else None
        paid_consent = rec.get("consent_items", 0) > 0
        item["consent"] = paid_consent
        if paid_consent:
            rec["consent_items"] -= 1
        holder["item"] = dict(item)
    _update(batch_id, apply)
    CHECKPOINT("begin")
    return holder.get("item")


def _existing_child(child_id: str) -> Any:
    try:
        return requests_service.get(child_id)
    except StudioError as exc:
        if exc.code != "not_found":
            raise
        return None


def _start_child(batch_id: str, record: dict, item: dict) -> None:
    """A new job in the same output folder can already have finished during a crash."""
    existing = _existing_child(item["child_id"])
    exists = existing and (existing.state in jobs.ACTIVE or
                           (existing.job_id and existing.job_id != item.get("previous_job")))
    if not exists:
        try:
            requests_service.create(RequestIn(
                topic=_clean(item["idea"]), count=1, seconds=record["options"]["seconds"],
                aspect_ratio=record["options"]["aspect_ratio"], style=record["options"]["style"],
                build=True, consent=bool(item.get("consent")), budget_usd=record.get("budget_usd", 0),
                prices=_prices(record),
            ))
        except StudioError as exc:
            _fail(batch_id, item["n"], exc.message, exc.hint)
            return
    CHECKPOINT("child_started")
    def attach(rec: dict) -> None:
        current = _item(rec, item["n"])
        if not rec.get("cancelled") and current["state"] == "starting" and current["attempt"] == item["attempt"]:
            current["state"] = "running"
    _update(batch_id, attach)
    CHECKPOINT("running")


def _settle(batch_id: str, n: int, detail: Any) -> None:
    video = detail.videos[0] if detail.videos else None
    if video is not None and video.video and not video.error:
        _update(batch_id, lambda rec: _item(rec, n).update(state="done", error="", hint=""))
        CHECKPOINT("settled")
        return
    reason = (video.error if video is not None and video.error else "") or next(iter(detail.errors.values()), "")
    _fail(batch_id, n, reason or "Chưa dựng được video này.", "Thử lại video này.")
    CHECKPOINT("settled")


def _fail(batch_id: str, n: int, message: str, hint: str) -> None:
    _update(batch_id, lambda rec: _item(rec, n).update(state="failed", error=message, hint=hint))


def supervise(batch_id: str) -> int:
    """The detached loop. One per batch: a second one exits at once."""
    folder = _folder(batch_id)
    lock = FileLock(str(folder / "supervisor.lock"))
    while True:
        try:
            lock.acquire(timeout=0)
        except Timeout:
            return 0
        try:
            interval = min(1.0, POLL_SECONDS) if _record(batch_id)["engine"] == "local" else POLL_SECONDS
            while _advance(batch_id):
                time.sleep(interval)
        finally:
            lock.release()
        if _sign_off(batch_id):  # an item added while we were releasing is not left behind
            return 0


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) == 2 and args[0] == "--supervise":
        return supervise(args[1])
    print("usage: python -m app.studio.batches --supervise <batch id>", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
