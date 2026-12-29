"""Topic requests: start writing films from one topic, list them, follow them, continue them.

Same rules as the legacy topic form (``webui/features/creative_topic.py``): paid writers need
consent for that run, a budget needs a price for every paid model, and a missing writer is shown
as missing with the settings place, never a failure after the click.
"""

from __future__ import annotations

import json
import re
import unicodedata
from datetime import datetime
from pathlib import Path

from pydantic import BaseModel, Field

from app.creative.contracts import CreativeRequest, CreativeResult, Storyboard, load
from app.studio import media as media_service
from app.studio.creative import boards as boards_service
from app.studio.creative import jobs, writers
from app.studio.errors import StudioError, unavailable
from app.studio.voices.lock import character_voice


class PriceIn(BaseModel):
    read: float = Field(ge=0, le=1000, description="USD per million input tokens")
    write: float = Field(ge=0, le=1000, description="USD per million output tokens")


class ContinueIn(BaseModel):
    consent: bool = Field(False, description="Consent for a paid writer, for this continue only")


class RequestIn(BaseModel):
    topic: str = Field(min_length=1, max_length=300)
    count: int = Field(1, ge=1, le=50)
    seconds: int = Field(30, ge=15, le=90, description="Length of each film, step 5")
    aspect_ratio: str = Field("9:16", pattern=r"^(9:16|16:9|1:1)$")
    style: str = Field("", max_length=200)
    build: bool = Field(False, description="Build the draft right after the storyboards are written")
    consent: bool = Field(False, description="Explicit consent for paid writers, for this run only")
    budget_usd: float = Field(0, ge=0, le=100, description="0 means no limit")
    prices: dict[str, PriceIn] = {}
    character_id: str | None = Field(None, max_length=64,
                                     description="Character of the store whose voice narrates. Null: default voice")


class Idea(BaseModel):
    id: str
    title: str
    hook: str
    format: str
    duration: float
    method: str
    estimated_cost_usd: float
    score: float | None


class ScriptBeat(BaseModel):
    id: str
    purpose: str
    narration: str = Field("", description="Words the voice says; empty for a silent beat")
    visual_intent: str


class ScriptText(BaseModel):
    """The whole script of one video, read from the engine's result.json (read only)."""

    title: str
    language: str
    hooks: list[str]
    selected_hook: int
    beats: list[ScriptBeat]


class VideoItem(BaseModel):
    n: int
    idea: str
    script: str
    hooks: int
    beats: int
    voice: str = Field("", description="Voice of the storyboard this run wrote")
    storyboard: str = Field("", description="Token for /creative/storyboards/{token}, empty if none")
    video: dict | None = None
    score: float | None = None
    error: str = ""
    script_text: ScriptText | None = Field(None, description="Full script: hooks and every beat's words")


class RequestSummary(BaseModel):
    id: str
    topic: str
    count: int
    seconds: int
    aspect_ratio: str
    style: str
    state: str
    created_at: str
    paid: bool


class RequestDetail(RequestSummary):
    job_id: str = ""
    stage: str = ""
    percent: float | None = None
    last_line: str = ""
    ideas: list[Idea] = []
    videos: list[VideoItem] = []
    costs: list[dict] = []
    spent_usd: float = 0
    errors: dict[str, str] = {}
    budget_reached: bool = False
    can_continue: bool = False
    writers: list[dict] = Field([], description="Writers as they were when this run started")


def folder_name(request: CreativeRequest) -> str:
    """Same request, same folder: asking again continues it (as the legacy page does)."""
    plain = unicodedata.normalize("NFD", request.topic.lower().replace("đ", "d"))
    words = re.sub(r"[^a-z0-9]+", "-", "".join(c for c in plain if not unicodedata.combining(c)))
    return f"{words.strip('-')[:40].strip('-') or 'phim'}-{request.key(6)}"


def _videos() -> Path:
    return media_service.root_path("creative-videos")


def _folder(name: str) -> Path:
    if not name or "/" in name or "\\" in name or name.startswith("."):
        raise StudioError(404, "not_found", "Không tìm thấy yêu cầu này.")
    folder = _videos() / name
    if not (folder / "request.json").is_file():
        raise StudioError(404, "not_found", "Không tìm thấy yêu cầu này.")
    return folder


def _paid(request: CreativeRequest) -> bool:
    return request.allow_paid_api


def create(body: RequestIn) -> RequestDetail:
    ready = writers.readiness()
    if not ready.ready:
        raise unavailable("writer_missing", f"Chưa có AI để viết kịch bản: {ready.missing}.",
                          ready.settings_hint)
    if ready.paid and not body.consent:
        raise StudioError(422, "consent_required",
                          "Cần đồng ý dùng dịch vụ trả phí cho lượt viết này.",
                          "Đánh dấu ô đồng ý, hoặc chọn một AI chạy trên máy này.")
    if ready.paid and body.budget_usd:
        missing = [n for n in ready.paid if n not in body.prices]
        if missing:
            raise StudioError(422, "prices_required",
                              f"Cần giá của {', '.join(missing)} để đặt giới hạn chi phí.",
                              "Nhập giá đọc vào và viết ra, lấy trên trang bảng giá của nhà cung cấp.")
    locked = character_voice(body.character_id)
    request = CreativeRequest(
        topic=" ".join(body.topic.split()), count=body.count, duration=body.seconds,
        aspect_ratio=body.aspect_ratio, style=body.style.strip() or "auto", quality="preview",
        allow_paid_api=bool(ready.paid), budget_usd=body.budget_usd,
        prices={k: (v.read, v.write) for k, v in body.prices.items()} if ready.paid else {},
        voice=locked[1] if locked else "",
    )
    folder = _videos() / folder_name(request)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "request.json"
    # An empty voice is left out, so a request without a lock is written exactly as before.
    path.write_text(request.model_dump_json(indent=1, exclude=None if request.voice else {"voice"}), "utf-8")
    used = [{"role": w.role, "provider": w.provider, "model": w.model, "free": w.free}
            for w in ready.writers]
    (folder / "run.json").write_text(json.dumps({"writers": used, "paid": ready.paid}, ensure_ascii=False), "utf-8")
    args = ["--request", str(path), *([] if body.build else ["--write-only"])]
    jobs.start_run(f"request:{folder.name}", f"Viết kịch bản · {request.topic[:60]}", args, folder)
    return get(folder.name)


def _errors_exist(folder: Path) -> bool:
    try:
        return bool(json.loads((folder / "errors.json").read_text("utf-8")))
    except (OSError, ValueError, AttributeError):
        return False


def continue_request(name: str, consent: bool = False) -> RequestDetail:
    """Write what is missing. A paid writer runs again only with a new consent for this run.

    A continue that makes no writer call (every film written, no errors) starts without a question.
    """
    folder = _folder(name)
    if jobs.active_for(f"request:{name}") is None:
        try:
            paid = bool(json.loads((folder / "run.json").read_text("utf-8")).get("paid"))
        except (OSError, ValueError, AttributeError):
            paid = False
        needs_writer = not any(folder.glob("*/directed.json")) or _errors_exist(folder)
        if paid and needs_writer and not consent:
            raise StudioError(422, "consent_required",
                              "Cần đồng ý dùng dịch vụ trả phí để viết tiếp lượt này.",
                              "Đánh dấu ô đồng ý rồi bấm Tiếp tục.")
        jobs.start_run(f"request:{name}", f"Viết tiếp · {name}",
                       ["--request", str(folder / "request.json"), "--write-only"], folder)
    return get(name)


def _load_request(folder: Path) -> CreativeRequest | None:
    try:
        return load(CreativeRequest, folder / "request.json")
    except (OSError, ValueError):
        return None


def _when(path: Path) -> str:
    return datetime.fromtimestamp(path.stat().st_mtime).isoformat(timespec="minutes")


def _state(name: str, written: bool) -> tuple[str, object]:
    run = jobs.status(f"request:{name}", jobs.latest_for(f"request:{name}"))
    if run is not None and run.state in jobs.ACTIVE:
        return run.state, run
    if run is None:
        return ("written" if written else "idle"), run
    if run.state == "finished":
        return "done", run
    return ("failed" if run.state in ("failed", "interrupted", "cancelled") else run.state), run


def _script_text(script) -> ScriptText | None:
    if script is None:
        return None
    return ScriptText(
        title=script.title, language=script.language, hooks=list(script.hooks),
        selected_hook=script.selected_hook,
        beats=[ScriptBeat(id=b.id, purpose=b.purpose, narration=b.narration,
                          visual_intent=b.visual_intent) for b in script.beats],
    )


def _summary(folder: Path, request: CreativeRequest) -> RequestSummary:
    written = any(folder.glob("*/directed.json"))
    state, _ = _state(folder.name, written)
    return RequestSummary(
        id=folder.name, topic=request.topic, count=request.count, seconds=int(request.duration),
        aspect_ratio=request.aspect_ratio, style=request.style, state=state,
        created_at=_when(folder / "request.json"), paid=_paid(request),
    )


def list_requests() -> list[RequestSummary]:
    root = _videos()
    if not root.is_dir():
        return []
    found = []
    for path in root.glob("*/request.json"):
        request = _load_request(path.parent)
        if request is not None:
            found.append((path.parent, request))
    found.sort(key=lambda item: (item[0] / "request.json").stat().st_mtime, reverse=True)
    return [_summary(folder, request) for folder, request in found]


def get(name: str) -> RequestDetail:
    folder = _folder(name)
    request = _load_request(folder)
    if request is None:
        raise StudioError(404, "not_found", "Không tìm thấy yêu cầu này.")
    written = any(folder.glob("*/directed.json"))
    state, run = _state(name, written)
    base = _summary(folder, request).model_dump()
    detail = RequestDetail(**base)
    if run is not None:
        detail.job_id = run.job.name
        detail.stage = run.stage
        detail.percent = run.percent
        detail.last_line = run.last_line
    try:
        result = load(CreativeResult, folder / "result.json")
    except (OSError, ValueError):
        result = None
    if result is not None:
        detail.ideas = [
            Idea(id=i.id, title=i.title, hook=i.hook, format=i.format.value, duration=i.duration,
                 method=i.method.value, estimated_cost_usd=i.estimated_cost_usd, score=i.score)
            for i in result.ideas
        ]
        made = _videos()
        for number, item in enumerate(result.videos, start=1):
            token = ""
            board = folder / (item.idea.id if item.idea else "") / "directed.json"
            if item.idea and board.is_file():
                token = boards_service._encode(f"videos/{board.relative_to(made).as_posix()}")
            video = None
            if item.video:
                candidate = Path(item.video)
                try:
                    rel = candidate.relative_to(made).as_posix()
                    video = media_service.ref("creative-videos", rel).model_dump()
                except (ValueError, StudioError, OSError):
                    video = None
            voice = ""
            if item.idea and board.is_file():
                try:
                    voice = load(Storyboard, board).voice  # the voice the engine wrote into the storyboard
                except (OSError, ValueError):
                    voice = ""
            detail.videos.append(VideoItem(
                n=number, idea=item.idea.title if item.idea else "",
                script=item.script.title if item.script else "",
                hooks=len(item.script.hooks) if item.script else 0,
                beats=len(item.script.beats) if item.script else 0,
                voice=voice, storyboard=token, video=video,
                score=item.quality.total if item.quality else None,
                error=item.error,
                script_text=_script_text(item.script),
            ))
        detail.costs = [c.model_dump() for c in result.costs]
        detail.spent_usd = round(sum(c.usd for c in result.costs), 4)
    try:
        errors = json.loads((folder / "errors.json").read_text("utf-8"))
        detail.errors = {str(k): str(v) for k, v in errors.items()}
    except (OSError, ValueError, AttributeError):
        detail.errors = {}
    try:
        detail.writers = json.loads((folder / "run.json").read_text("utf-8")).get("writers", [])
    except (OSError, ValueError, AttributeError):
        detail.writers = []
    detail.budget_reached = any("budget_usd" in v for v in detail.errors.values())
    detail.can_continue = state not in jobs.ACTIVE and (bool(detail.errors) or not written)
    return detail
