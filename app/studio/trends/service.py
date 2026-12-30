"""The trend list, the states as the engine stores them, and the jobs that change them."""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, Field

from app.studio import background, media
from app.studio.contracts import MediaRef
from app.studio.cartoons.readiness import gpu_check
from app.studio.errors import StudioError, not_found
from app.studio.local_desktop import local_desktop
from vn import trends as engine

ENGINE = "voice-trend"
JOB_PREFIX = ENGINE + ":"
RUN_MODULE = "app.studio.trends.jobs"
MEDIA_ROOT = "vn-trends"
KEY = re.compile(r"[A-Za-z0-9_-]{11}")
STAGES = {
    "scan": (("scan", "Xác minh ngày đăng và lượt xem"),),
    "separate": (("excerpt", "Tải 40 giây đầu"), ("separate", "Tách giọng trên GPU")),
    "evaluate": (("evaluate", "Tạo 3 lượt và chấm điểm"),),
    "enroll": (("enroll", "Lưu hồ sơ giọng"),),
}
STATE_LABELS = {
    "discovered": "Đã phát hiện",
    "separated": "Đã tách mẫu",
    "evaluated": "Đã tạo bản thử",
    "saved": "Đã lưu cho thể loại",
}
GENRES = ["Tổng hợp", *engine.CATEGORIES]
OFFSET_LIMITS = {"start": (0.0, 37.0), "duration": (3.0, 12.0), "other": (0.0, 37.0), "length": (3.0, 12.0)}
DEFAULT_OFFSETS = [0.0, 5.0, 6.0, 5.0]
DEFAULT_MESSAGE = "Không hoàn tất. Thử lại sau."
_START_LOCK = threading.Lock()
_ACTIVE = ("queued", "running")


# --- models -------------------------------------------------------------------------------

class Metrics(BaseModel):
    hz: float | None = None
    rate: float | None = Field(None, description="Words per second")
    seconds: float | None = None
    pauses: int | None = None
    db: float | None = None
    pitch_change: float | None = Field(None, description="Last minus first pitch, in Hz")


class VideoRow(BaseModel):
    id: str
    title: str
    channel: str
    upload_date: str = Field(description="YYYY-MM-DD")
    view_count: int
    duration: int | None = None
    category: str = Field(description="Genre guessed from the title by the engine's rules")
    state: str = Field(description="discovered, separated, evaluated or saved")
    state_label: str


class VideoPage(BaseModel):
    items: list[VideoRow]
    total: int
    updated_at: str | None = Field(None, description="When the last scan finished")


class Offsets(BaseModel):
    start: float
    duration: float
    other: float
    length: float


class TakeOut(BaseModel):
    media: MediaRef | None = None
    similarity: float
    errors: int
    heard: str
    metrics: Metrics


class Approved(BaseModel):
    voice_id: str
    genre: str
    similarity: float | None = None
    saved_at: str | None = None


class JobRef(BaseModel):
    job_id: str
    kind: str
    state: str
    stage: str | None = Field(None, description="The step the engine reports now, or null")
    message: str = ""


class VideoDetail(BaseModel):
    can_reveal: bool = False
    video: VideoRow
    original: MediaRef | None = None
    isolated: MediaRef | None = None
    original_asr: str = ""
    text: str = ""
    prompt: str = ""
    offsets: Offsets
    original_metrics: Metrics | None = None
    reference_similarity: float | None = None
    takes: list[TakeOut] = Field(default_factory=list)
    approved: Approved | None = None
    job: JobRef | None = None
    genres: list[str]


class TrendSettingsOut(BaseModel):
    weekly: bool = Field(description="Weekly refresh while the GPU is free")


# --- files and states ----------------------------------------------------------------------

def check_key(key: str) -> str:
    if not KEY.fullmatch(key or ""):
        raise StudioError(422, "bad_video", "Mã video không hợp lệ.", "Chọn video trong danh sách.")
    return key


def _folder(key: str) -> Path:
    folder = engine.BASE / check_key(key)
    if folder.is_symlink() or folder.resolve().parent != engine.BASE.resolve():
        raise not_found("video này")
    return folder


def paths(kind: str, key: str) -> tuple[Path, Path]:
    """(stage file, outcome file) for one job. Scans keep theirs in the trend folder root."""
    if kind == "scan":
        return engine.BASE / "scan.stage.json", engine.BASE / "scan.outcome.json"
    return _folder(key) / "stage.json", _folder(key) / "outcome.json"


def _read_json(path: Path) -> dict[str, Any]:
    return engine.read(path) if path.is_file() else {}


def _index() -> dict[str, Any]:
    return _read_json(engine.INDEX)


def _state(folder: Path) -> str:
    if (folder / "approved.json").is_file():
        return "saved"
    if (folder / "result.json").is_file():
        return "evaluated"
    if (folder / "isolated.wav").is_file():
        return "separated"
    return "discovered"


def _metrics(raw: dict[str, Any] | None) -> Metrics | None:
    if not raw:
        return None
    return Metrics(**{k: raw.get(k) for k in Metrics.model_fields})


def _date(raw: str) -> str:
    try:
        return dt.datetime.strptime(raw, "%Y%m%d").strftime("%Y-%m-%d")
    except (TypeError, ValueError):
        return ""


def _row(entry: dict[str, Any]) -> VideoRow:
    key = str(entry.get("id", ""))
    state = _state(engine.BASE / key) if KEY.fullmatch(key) else "discovered"
    return VideoRow(
        id=key, title=str(entry.get("title", "")), channel=str(entry.get("channel") or ""),
        upload_date=_date(str(entry.get("upload_date", ""))),
        view_count=int(entry.get("view_count") or 0),
        duration=int(entry["duration"]) if isinstance(entry.get("duration"), (int, float)) else None,
        category=engine.category(str(entry.get("title", ""))),
        state=state, state_label=STATE_LABELS[state],
    )


def updated_at() -> str | None:
    stamp = _index().get("updated")
    return dt.datetime.fromtimestamp(stamp).isoformat(timespec="seconds") if stamp else None


def list_videos(*, query: str = "") -> VideoPage:
    rows = [_row(e) for e in _index().get("videos", []) if isinstance(e, dict)]
    if query.strip():
        needle = query.strip().casefold()
        rows = [r for r in rows if needle in f"{r.title} {r.channel}".casefold()]
    return VideoPage(items=rows, total=len(rows), updated_at=updated_at())


def weekly_enabled() -> bool:
    return not (engine.BASE / "paused").exists()


def set_weekly(enabled: bool) -> TrendSettingsOut:
    engine.BASE.mkdir(parents=True, exist_ok=True)
    flag = engine.BASE / "paused"
    if enabled:
        flag.unlink(missing_ok=True)
    else:
        flag.touch()
    return TrendSettingsOut(weekly=enabled)


# --- jobs ----------------------------------------------------------------------------------

def _job_folders(limit: int = 80) -> list[Path]:
    root = background.engine_dir(ENGINE)
    if not root.is_dir():
        return []
    return sorted((p for p in root.iterdir() if p.is_dir()), reverse=True)[:limit]


def _facts(folder: Path) -> dict[str, str]:
    try:
        return background.read_record(folder).get("facts", {})
    except Exception:  # noqa: BLE001 - a half-written record is treated as no facts
        return {}


def _active(kind: str, key: str) -> Path | None:
    for folder in _job_folders():
        facts = _facts(folder)
        if facts.get("kind") == kind and facts.get("key") == key:
            if background.derive_state(folder) in _ACTIVE:
                return folder
    return None


def job_ref(folder: Path) -> JobRef:
    record = background.read_record(folder)
    facts = record.get("facts", {})
    kind, key = facts.get("kind", ""), facts.get("key", "")
    state = background.derive_state(folder, record)
    stage_path, outcome_path = paths(kind, key) if kind else (None, None)
    stage = None
    message = ""
    if state in _ACTIVE and stage_path is not None:
        stage = _read_json(stage_path).get("label") or None
    if state in ("failed", "interrupted", "cancelled") and outcome_path is not None:
        message = str(_read_json(outcome_path).get("message") or "")
    if state == "interrupted" and not message:
        message = "Lượt xử lý bị gián đoạn. Thử lại."
    elif state == "failed" and not message:
        message = DEFAULT_MESSAGE
    return JobRef(job_id=JOB_PREFIX + folder.name, kind=kind, state=state, stage=stage, message=message)


def job_status(job_id: str) -> JobRef:
    if not job_id.startswith(JOB_PREFIX):
        raise not_found("lượt xử lý này")
    name = job_id[len(JOB_PREFIX):]
    if not re.fullmatch(r"\d{8}-\d{6}-[0-9a-f]{8}", name):
        raise not_found("lượt xử lý này")
    folder = background.engine_dir(ENGINE) / name
    if not folder.is_dir():
        raise not_found("lượt xử lý này")
    return job_ref(folder)


def require_gpu() -> None:
    check = gpu_check()
    if not check.ok:
        raise StudioError(424, "needs_gpu", check.reason, check.action or "Chạy trên máy có GPU NVIDIA.")


def start(kind: str, key: str, payload: dict[str, Any], title: str, *, needs_gpu: bool) -> JobRef:
    """Start one job, or return the one already running for the same video (double click)."""
    with _START_LOCK:
        active = _active(kind, key)
        if active is None:
            if needs_gpu:
                require_gpu()
            stage_path, outcome_path = paths(kind, key)
            outcome_path.unlink(missing_ok=True)
            python = os.environ.get("MPT_VN_PYTHON", sys.executable) if needs_gpu else sys.executable
            argv = [python, "-X", "utf8", "-m", "app.studio.task",
                    f"{RUN_MODULE}:{kind}", json.dumps(payload, ensure_ascii=False)]
            active = background.start(
                ENGINE, title, argv,
                exclusive="gpu" if needs_gpu else None,
                idempotency_key=f"{kind}:{key}:{uuid4().hex}",
                facts={"kind": kind, "key": key},
                stages=STAGES[kind],
            )
    return job_ref(active)


def start_scan() -> JobRef:
    return start("scan", "", {}, "Quét video triệu view", needs_gpu=False)


def _check_rights(rights: bool) -> None:
    if not rights:
        raise StudioError(403, "rights_required", "Cần xác nhận quyền sử dụng giọng này trước khi tiếp tục.",
                          "Tick ô xác nhận quyền sử dụng giọng rồi thử lại.")


def _require_listed(key: str) -> None:
    check_key(key)
    listed = any(isinstance(e, dict) and e.get("id") == key for e in _index().get("videos", []))
    if not listed and not _folder(key).is_dir():
        raise not_found("video này")


def start_separate(key: str, rights: bool) -> JobRef:
    _check_rights(rights)
    _require_listed(key)
    return start("separate", key, {"key": key}, "Tách giọng video tham khảo", needs_gpu=True)


def start_evaluate(key: str, rights: bool, offsets: Offsets, prompt: str, text: str) -> JobRef:
    _check_rights(rights)
    _require_listed(key)
    if not (_folder(key) / "isolated.wav").is_file():
        raise StudioError(409, "not_separated", "Chưa tách mẫu giọng của video này.",
                          "Bấm Tách nhạc 40 giây đầu trước.")
    for name, (low, high) in OFFSET_LIMITS.items():
        value = getattr(offsets, name)
        if not low <= value <= high:
            raise StudioError(422, "offset_out_of_range", "Thời gian đoạn nằm ngoài khoảng cho phép.",
                              f"Chọn từ {low:g} đến {high:g} giây.")
    if min(offsets.start + offsets.duration, offsets.other + offsets.length) > max(offsets.start, offsets.other):
        raise StudioError(422, "segments_overlap", "Hai đoạn không được chồng nhau.",
                          "Chọn hai đoạn ở hai vị trí khác nhau.")
    if len(prompt) > 400 or len(text) > 400:
        raise StudioError(422, "text_too_long", "Lời mẫu hoặc lời câu thử quá dài.", "Giới hạn 400 ký tự.")
    payload = {"key": key, "start": offsets.start, "duration": offsets.duration, "other": offsets.other,
               "length": offsets.length, "prompt": prompt.strip(), "text": text.strip()}
    return start("evaluate", key, payload, "Thử giọng và chấm điểm", needs_gpu=True)


def start_enroll(key: str, rights: bool, genre: str) -> JobRef:
    _check_rights(rights)
    _require_listed(key)
    if genre not in GENRES:
        raise StudioError(422, "bad_genre", "Thể loại không có trong danh sách.", "Chọn một thể loại có sẵn.")
    if not (_folder(key) / "result.json").is_file():
        raise StudioError(409, "not_evaluated", "Chưa có lượt thử để lưu.", "Tạo 3 lượt thử trước.")
    return start("enroll", key, {"key": key, "genre": genre}, "Lưu giọng cho thể loại", needs_gpu=False)


def approved(key: str) -> Approved | None:
    row = _read_json(_folder(key) / "approved.json")
    if not row.get("voice"):
        return None
    saved = row.get("updated")
    return Approved(voice_id=str(row["voice"]), genre=str(row.get("genre") or ""),
                    similarity=row.get("similarity"),
                    saved_at=dt.datetime.fromtimestamp(saved).isoformat(timespec="seconds") if saved else None)


def use(key: str) -> Approved:
    """The saved voice, to be used in a video. Only the voice id leaves here; nothing is sent anywhere."""
    found = approved(key)
    if found is None:
        raise StudioError(409, "not_saved", "Chưa lưu giọng cho video này.", "Lưu giọng đã thử trước.")
    return found


def _media(key: str, name: str) -> MediaRef | None:
    return media.ref(MEDIA_ROOT, f"{key}/{name}") if (_folder(key) / name).is_file() else None


def reveal(key: str) -> None:
    from app.studio.projects import reveal_argv

    if not local_desktop():
        raise StudioError(403, "desktop_only", "Chỉ mở được thư mục trên máy chạy Studio.")
    _require_listed(key)
    folder = _folder(key)
    if not (folder / "result.json").is_file():
        raise not_found("báo cáo này")
    try:
        subprocess.Popen(reveal_argv(folder.resolve()), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except OSError:
        raise StudioError(503, "folder_unavailable", "Không mở được thư mục.") from None


def detail(key: str) -> VideoDetail:
    _require_listed(key)
    entry = next((e for e in _index().get("videos", []) if isinstance(e, dict) and e.get("id") == key), {"id": key})
    video = _row(entry)
    folder = _folder(key)
    result = _read_json(folder / "result.json")
    args = _read_json(folder / "input.json")
    offsets = args.get("offsets") or DEFAULT_OFFSETS
    takes = [TakeOut(media=_media(key, t["file"]) if t.get("file") else None,
                     similarity=float(t.get("similarity") or 0), errors=int(t.get("errors") or 0),
                     heard=str(t.get("heard") or ""), metrics=_metrics(t.get("metrics")) or Metrics())
             for t in result.get("takes", [])]
    active = _active("separate", key) or _active("evaluate", key) or _active("enroll", key)
    return VideoDetail(
        can_reveal=local_desktop() and bool(takes),
        video=video,
        original=_media(key, "original.wav"),
        isolated=_media(key, "isolated.wav"),
        original_asr=str(result.get("original_asr") or ""),
        text=str(result.get("text") or args.get("text") or ""),
        prompt=str(result.get("prompt") or args.get("prompt") or ""),
        offsets=Offsets(start=offsets[0], duration=offsets[1], other=offsets[2], length=offsets[3]),
        original_metrics=_metrics(result.get("original")),
        reference_similarity=result.get("reference_similarity"),
        takes=takes,
        approved=approved(key),
        job=job_ref(active) if active else None,
        genres=GENRES,
    )


class ReadyOut(BaseModel):
    ok: bool
    reason: str = ""
    action: str = ""


def readiness() -> ReadyOut:
    """Whether this machine can run the GPU steps (separate, evaluate). Read-only; no network."""
    check = gpu_check()
    return ReadyOut(ok=check.ok, reason="" if check.ok else check.reason,
                    action="" if check.ok else (check.action or "Chạy trên máy có GPU NVIDIA."))
