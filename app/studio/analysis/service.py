"""Analysis of a sample video: pick one MP4 from the library or upload it, read its report.

The engine is ``vn.reference`` run as ``python -m vn.reference --request <file>``. It reads
frames and sound with FFmpeg on this machine, never calls an API, and writes the report,
the shot strips and the waveform into a run folder. The page shows that report; the export
routes give the same HTML, PDF and JSON that the Streamlit page offered.
"""

from __future__ import annotations

import json
import shutil
import uuid
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.paths import storage_root
from app.studio import background, jobs, media, uploads
from app.studio.analysis import report as rep
from app.studio.cartoons import runs
from app.studio.cartoons.readiness import Check
from app.studio.contracts import Job, MediaRef
from app.studio.errors import StudioError

ENGINE = "sample-analysis"
UPLOAD_PURPOSE = "sample_video"
FRAMES_ROOT = "studio-analysis-runs"
STAGES = (
    ("read", "Đọc khung hình và âm thanh"),
    ("report", "Ghi báo cáo và ảnh"),
)
RIGHTS_NOTE = (
    "Xử lý trên máy với FFmpeg. Không gọi API. Ảnh trích từ video bạn tải lên; "
    "chỉ dùng video bạn có quyền sử dụng. JSON chỉ chứa số liệu và mốc thời gian."
)


def _frames_root() -> Path:
    return storage_root() / "studio" / "analysis-runs"


media.register_root(FRAMES_ROOT, _frames_root)


class LocalVideo(BaseModel):
    name: str
    size: int
    video: MediaRef


class Limits(BaseModel):
    max_mb: int = rep.LIMIT_MB
    max_seconds: int = rep.MAX_SECONDS
    max_side_px: int = rep.MAX_SIDE
    formats: str = "MP4 H.264"


class AnalysisOptions(BaseModel):
    limits: Limits
    upload_purpose: str = UPLOAD_PURPOSE
    local_videos: list[LocalVideo]
    readiness: list[Check]
    can_run: bool
    blocked_reason: str = ""
    rights_note: str = RIGHTS_NOTE


class AnalysisStart(BaseModel):
    kind: Literal["local", "upload"]
    name: str | None = Field(None, max_length=200, description="For kind=local: a Video-*.mp4 from the library")
    upload_id: str | None = Field(None, max_length=80, description="For kind=upload: from POST /uploads/sample_video")
    idempotency_key: str = Field(min_length=8, max_length=80)


class Strip(BaseModel):
    shot_id: int
    image: MediaRef = Field(description="One picture with the frames at 10%, 50% and 90% of the shot")


class AnalysisRun(BaseModel):
    job: Job
    source_label: str = ""
    source: MediaRef | None = Field(None, description="The analysed video, to play next to the report")
    report: rep.AnalysisReport | None = None
    strips: list[Strip] = []
    wave: MediaRef | None = Field(None, description="Loudness strip with the cut marks")
    exports: list[str] = Field([], description="html, pdf and json, when the run is done")


def _outputs_dir() -> Path:
    from vn.paths import HOME

    return Path(HOME) / "outputs"


def _work_dir() -> Path:
    from vn.paths import WORK

    return Path(WORK) / "web_jobs"


def _check(key: str, label: str, ok: bool, ready: str, missing: str, action: str) -> Check:
    return Check(key=key, label=label, ok=ok, reason=ready if ok else missing,
                 action="" if ok else action)


def _readiness() -> list[Check]:
    return [
        _check("ffmpeg", "FFmpeg", bool(shutil.which("ffmpeg")),
               "FFmpeg sẵn sàng để đọc hình và âm thanh.", "Chưa có FFmpeg trên máy.",
               "Cài FFmpeg rồi mở lại Studio."),
        _check("ffprobe", "FFprobe", bool(shutil.which("ffprobe")),
               "FFprobe sẵn sàng để đọc thông số video.", "Chưa có FFprobe trên máy.",
               "Cài FFprobe cùng gói với FFmpeg rồi thử lại."),
    ]


def options() -> AnalysisOptions:
    from vn import reference as ref

    checks = _readiness()
    blocked = [c for c in checks if not c.ok]
    folder = _outputs_dir()
    videos = []
    if folder.is_dir():
        for name in ref.local_videos(folder):
            path = folder / name
            videos.append(LocalVideo(name=name, size=path.stat().st_size,
                                     video=media.ref("vn-outputs", name)))
    return AnalysisOptions(
        limits=Limits(),
        local_videos=videos,
        readiness=checks,
        can_run=not blocked,
        blocked_reason=blocked[0].reason if blocked else "",
    )


def _python_argv(request_file: Path) -> list[str]:
    return [runs.python_for_engine(), "-B", "-X", "utf8", "-u", "-m", "vn.reference", "--request", str(request_file)]


def _source_of(body: AnalysisStart) -> dict[str, Any]:
    if body.kind == "upload":
        if not body.upload_id:
            raise StudioError(422, "upload_missing", "Chọn video MP4 cần phân tích.", "Tải video lên rồi bấm phân tích.")
        record = uploads.load(body.upload_id)
        if record.get("purpose") != UPLOAD_PURPOSE:
            raise StudioError(400, "upload_purpose", "Tệp này không dùng cho mục đích này.")
        if record.get("ext") != ".mp4":
            raise StudioError(422, "format_invalid", "Chỉ nhận MP4 H.264.",
                              "Xuất video thành MP4 rồi tải lại.")
        return {"kind": "upload", "path": str(uploads.file_of(record)),
                "label": str(record.get("name") or "Video tải lên")}
    from vn import reference as ref

    name = body.name or ""
    if name not in ref.local_videos(_outputs_dir()):
        raise StudioError(404, "not_found", "Video không còn trong thư mục xuất.",
                          "Chọn video khác trong danh sách.")
    return {"kind": "local", "output": str(_outputs_dir()), "jobs": str(_work_dir()), "name": name,
            "label": name}


def start(body: AnalysisStart) -> Job:
    existing = background.find_by_key(ENGINE, body.idempotency_key)
    if existing is not None:
        return _job(existing)
    for check in _readiness():
        if not check.ok:
            raise StudioError(424, f"{check.key}_missing", check.reason, check.action)
    source = _source_of(body)
    rid = uuid.uuid4().hex
    request_file = runs.write_request({"mode": "analyze", "source": source, "out": str(_frames_root() / rid), "rid": rid})
    folder = background.start(
        ENGINE, f"Phân tích: {source['label']}", _python_argv(request_file), workdir=Path(_root()),
        env={"PYTHONPATH": ""}, stages=list(STAGES), facts={"Nguồn": source["label"]},
        idempotency_key=body.idempotency_key,
    )
    return _job(folder)


def _root() -> str:
    from vn.paths import ROOT

    return str(ROOT)


def _request_of(folder: Path) -> dict[str, Any] | None:
    argv = background.read_record(folder).get("argv") or []
    if not argv:
        return None
    try:
        data = json.loads(Path(argv[-1]).read_text("utf8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) and data.get("mode") == "analyze" else None


def _current(lines: list[str], state: str) -> str | None:
    if state not in ("queued", "running"):
        return None
    if any(line.startswith("STEP Ghi báo cáo") for line in lines):
        return "report"
    return "read"


def _job(folder: Path) -> Job:
    job = runs.job_of(ENGINE, folder, STAGES, steps_as_stages=False)
    job.stages = jobs.stage_rows(list(STAGES), _current(runs.lines_of(folder), job.state), job.state)
    return job


def _source_ref(source: dict[str, Any]) -> MediaRef | None:
    try:
        if source.get("kind") == "local":
            return media.ref("vn-outputs", str(source["name"]))
        return media.ref_path(str(source["path"]))
    except (OSError, KeyError, StudioError, ValueError):
        return None


def job(local: str) -> Job:
    return _job(runs.run_folder(ENGINE, local))


def run(local: str) -> AnalysisRun:
    folder = runs.run_folder(ENGINE, local)
    request = _request_of(folder)
    if request is None:
        raise StudioError(404, "not_found", "Không tìm thấy lượt phân tích này.")
    current = _job(folder)
    out = Path(request["out"])
    rid = str(request["rid"])
    result = AnalysisRun(job=current, source_label=str(request["source"].get("label", "")),
                         source=_source_ref(request["source"]))
    if current.state != "done" or not (out / "report.json").is_file():
        return result
    payload = json.loads((out / "report.json").read_text("utf8"))
    report = rep.build(payload)
    result.report = report
    result.strips = [Strip(shot_id=s.id, image=media.ref(FRAMES_ROOT, f"{rid}/shot-{s.id:02}.jpg"))
                     for s in report.shots]
    result.wave = media.ref(FRAMES_ROOT, f"{rid}/wave.jpg")
    result.exports = ["html", "pdf", "json"]
    return result


def history(limit: int = 30) -> list[AnalysisRun]:
    base = background.engine_dir(ENGINE)
    if not base.is_dir():
        return []
    found = []
    for folder in base.iterdir():
        if not (folder.is_dir() and runs.RUN_ID_RE.fullmatch(folder.name)) or _request_of(folder) is None:
            continue
        try:
            found.append(run(folder.name))
        except (StudioError, ValueError, KeyError):
            continue
    found.sort(key=lambda item: item.job.created_at or 0, reverse=True)
    return found[:limit]


def cancel(local: str) -> Job:
    folder = runs.run_folder(ENGINE, local)
    background.cancel(folder)
    return _job(folder)


def export(local: str, fmt: Literal["html", "pdf", "json"]) -> tuple[bytes, str, str]:
    """The same files as the Streamlit page: (bytes, file name, media type)."""
    from vn import reference_report as portable

    folder = runs.run_folder(ENGINE, local)
    request = _request_of(folder)
    if request is None or _job(folder).state != "done":
        raise StudioError(404, "not_found", "Báo cáo này chưa sẵn sàng.")
    out = Path(request["out"])
    payload = json.loads((out / "report.json").read_text("utf8"))
    raw = payload["report"]
    if fmt == "json":
        body = json.dumps(raw, ensure_ascii=False, indent=2).encode()
        return body, "nhip-dung.json", "application/json"
    shots = sorted(out.glob("shot-*.jpg"))
    strips = [p.read_bytes() for p in shots]
    wave = (out / "wave.jpg").read_bytes()
    if fmt == "html":
        return portable.offline_html(raw, strips, wave), "phan-tich.html", "text/html; charset=utf-8"
    try:
        return portable.pdf_report(raw, strips, wave), "phan-tich.pdf", "application/pdf"
    except (OSError, ValueError) as exc:
        raise StudioError(409, "pdf_unavailable", "Không tạo được PDF trên máy này.",
                          "Tải HTML rồi dùng chức năng In để lưu PDF.") from exc


class _AnalysisSource(runs.RunSource):
    """Queue adapter for analysis runs: two stages, the report as result."""

    makes_video = False  # a report, not a video: it stays in the queue and history only

    def _job(self, folder: Path) -> Job:
        return _job(folder)


SOURCE = _AnalysisSource(ENGINE, "Phân tích video mẫu", STAGES)
