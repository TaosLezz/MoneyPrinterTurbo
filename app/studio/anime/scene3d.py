"""Blender 3D bridge film: a short scene is written (by hand, or by ChatGPT through Codex) and
rendered on this machine with the local Blender 4.5 and FFmpeg.

The engines are ``vn.direction`` (the scene plan, nine fixed choices) and ``vn.cinema.movie``
(the render), called from ``app.studio.anime.workers`` in a durable run, exactly as the old page
called them. Nothing here imports Streamlit. Readiness says what is missing, in Vietnamese.
"""

from __future__ import annotations

import json
import os
import shutil
import uuid
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.studio import background, media
from app.studio.cartoons import runs
from app.studio.cartoons.readiness import Check
from app.studio.contracts import Job, MediaRef
from app.studio.errors import StudioError
from app.studio.settings.links import settings_link

ENGINE = "scene3d"
PLAN_ENGINE = "scene3d-plan"
BRIEF_MAX = 1200
FREE_BYTES_NEEDED = 2_500_000_000
DURATION_TEXT = "18 giây · 36 fps"
PLAN_STAGES = (("ask", "Gửi mô tả đến ChatGPT qua Codex"),)
RENDER_STAGES = (
    ("prepare", "Chuẩn bị cảnh Blender"),
    ("render", "Dựng khung hình 3D"),
    ("compose", "Ghép âm thanh và lưu MP4"),
)
# The nine choices of ``vn.direction.OPTIONS``, with the words an ordinary person reads.
FIELD_LABELS: dict[str, tuple[str, dict[str, str]]] = {
    "time": ("Thời điểm", {"sunset": "Hoàng hôn", "moon": "Trăng tròn", "dawn": "Bình minh"}),
    "weather": ("Thời tiết", {"petals": "Cánh hoa", "snow": "Tuyết rơi", "rain": "Mưa"}),
    "costume": ("Áo kiếm khách", {"crimson": "Đỏ thẫm", "jade": "Xanh ngọc", "violet": "Tím"}),
    "opening": ("Khung hình mở đầu", {"portrait": "Cận mặt", "wide": "Toàn cảnh", "overhead": "Nhìn từ trên"}),
    "first": ("Đòn đầu", {"leap": "Bật nhảy", "lunge": "Lao tới", "sweep": "Quét ngang"}),
    "second": ("Đòn đáp", {"parry": "Đỡ", "sweep": "Quét ngang", "lunge": "Lao tới"}),
    "finish": ("Kết thúc", {"dash": "Lướt đi", "leap": "Bật nhảy", "counter": "Phản đòn"}),
    "camera": ("Góc máy", {"orbit": "Xoay quanh", "low": "Góc thấp", "overhead": "Nhìn từ trên"}),
    "pace": ("Nhịp", {"balanced": "Vừa phải", "slow": "Chậm", "fast": "Nhanh"}),
}
FIELD_ORDER = tuple(FIELD_LABELS)


def _outputs(lines: list[str]) -> list[MediaRef]:
    return runs.output_refs(lines, "vn-outputs", media.ref)


class Option(BaseModel):
    id: str
    label: str


class SceneField(BaseModel):
    key: str
    label: str
    options: list[Option]


class Scene3DOptions(BaseModel):
    example: str
    brief_max_chars: int
    fields: list[SceneField]
    resolutions: list[Option]
    readiness: list[Check]
    can_render: bool
    blocked_reason: str = ""
    codex_ready: bool
    codex_reason: str = ""
    codex_link: str = ""


class PlanRow(BaseModel):
    key: str
    label: str
    value: str
    value_label: str


class Scene3DPlan(BaseModel):
    rows: list[PlanRow]
    values: dict[str, str]


class PlanStart(BaseModel):
    brief: str = Field(max_length=BRIEF_MAX)
    source: Literal["local", "codex"]
    consent_chatgpt: bool = Field(False, description="Required for codex: the brief is sent to ChatGPT")
    idempotency_key: str = Field(min_length=8, max_length=80)


class PlanResult(BaseModel):
    job: Job | None = Field(None, description="Only for a ChatGPT plan: the run that writes it")
    plan: Scene3DPlan | None = None


class RenderStart(BaseModel):
    plan: dict[str, str]
    resolution: Literal["full", "preview"] = "full"
    idempotency_key: str = Field(min_length=8, max_length=80)


class Scene3DRun(BaseModel):
    job: Job
    plan: Scene3DPlan | None = None
    resolution: str


def _example() -> str:
    from vn.direction import EXAMPLE

    return EXAMPLE


def _plan_of(values: dict[str, str]) -> Scene3DPlan:
    rows = []
    for key in FIELD_ORDER:
        label, words = FIELD_LABELS[key]
        value = values[key]
        rows.append(PlanRow(key=key, label=label, value=value, value_label=words.get(value, value)))
    return Scene3DPlan(rows=rows, values=dict(values))


def _check(key: str, label: str, ok: bool, ready: str, missing: str, action: str) -> Check:
    return Check(key=key, label=label, ok=ok, reason=ready if ok else missing, action="" if ok else action)


def render_checks() -> list[Check]:
    import vn.cinema as cinema
    from vn.paths import HOME

    blender_ok = bool(cinema.blender())
    ffmpeg_ok = bool(shutil.which("ffmpeg"))
    probe = Path(HOME)
    while not probe.exists() and probe != probe.parent:
        probe = probe.parent
    disk_ok = shutil.disk_usage(probe).free >= FREE_BYTES_NEEDED
    return [
        _check("blender", "Blender 4.5", blender_ok, "Đã có Blender trên máy.",
               "Cần Blender 4.5 LTS trong PATH hoặc trong thư mục work/blender.",
               "Cài Blender 4.5 LTS rồi mở lại Studio."),
        _check("ffmpeg", "FFmpeg", ffmpeg_ok, "FFmpeg sẵn sàng để ghép hình và âm thanh.",
               "Chưa có FFmpeg trên máy.", "Cài FFmpeg rồi mở lại Studio."),
        _check("disk", "Dung lượng trống", disk_ok, "Đủ dung lượng để lưu phim.",
               "Cần ít nhất 2,5 GB trống để dựng phim 3D.", "Giải phóng dung lượng ổ đĩa rồi thử lại."),
    ]


def _codex_ready() -> tuple[bool, str]:
    ok = bool(shutil.which("codex.exe" if os.name == "nt" else "codex"))
    return ok, ("" if ok else "Không tìm thấy Codex CLI trên máy này. Cài Codex CLI và đăng nhập để ChatGPT viết cảnh.")


def options() -> Scene3DOptions:
    checks = render_checks()
    blocked = [c for c in checks if not c.ok]
    codex_ok, codex_reason = _codex_ready()
    fields = [
        SceneField(key=key, label=FIELD_LABELS[key][0],
               options=[Option(id=oid, label=text) for oid, text in FIELD_LABELS[key][1].items()])
        for key in FIELD_ORDER
    ]
    return Scene3DOptions(
        example=_example(),
        brief_max_chars=BRIEF_MAX,
        fields=fields,
        resolutions=[Option(id="full", label="Full HD 1080p"), Option(id="preview", label="Xem thử 540p")],
        readiness=checks,
        can_render=not blocked,
        blocked_reason=blocked[0].reason if blocked else "",
        codex_ready=codex_ok,
        codex_reason=codex_reason,
        codex_link=settings_link("llm", "codex"),
    )


def _check_brief(text: str) -> str:
    cleaned = text.strip()
    if not cleaned or len(cleaned) > BRIEF_MAX:
        raise StudioError(422, "brief_invalid", f"Nhập mô tả từ một đến {BRIEF_MAX} ký tự.",
                          "Rút gọn mô tả rồi thử lại.")
    return cleaned


def _validated(values: dict[str, str]) -> dict[str, str]:
    from vn.direction import validate

    try:
        return validate(dict(values))
    except (ValueError, TypeError):
        raise StudioError(422, "scene_invalid", "Thông số cảnh chưa hợp lệ.",
                          "Chọn lại từng mục trong danh sách.") from None


def _local_plan(text: str) -> Scene3DPlan:
    from vn.direction import local

    try:
        values = local(text)
    except (ValueError, RecursionError):
        raise StudioError(422, "scene_json_invalid", "Thông số JSON không hợp lệ.",
                          "Dùng đúng các lựa chọn trong mẫu hoặc viết mô tả thường.") from None
    return _plan_of(_validated(values))


def _python_argv(request_file: Path) -> list[str]:
    return [runs.python_for_engine(), "-B", "-X", "utf8", "-u", "-m", "app.studio.anime.workers",
            "--request", str(request_file)]


def _workdir() -> Path:
    from vn.paths import ROOT

    return Path(ROOT)


def _request_of(folder: Path) -> dict[str, Any] | None:
    argv = background.read_record(folder).get("argv") or []
    if not argv:
        return None
    try:
        data = json.loads(Path(argv[-1]).read_text("utf8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _declared(folder: Path) -> tuple[tuple[str, str], ...]:
    request = _request_of(folder) or {}
    return PLAN_STAGES if request.get("mode") == "direction" else RENDER_STAGES


def _job(folder: Path) -> Job:
    declared = _declared(folder)
    return runs.job_of(folder.parent.name, folder, declared, outputs=_outputs, progress=runs.frame_progress)


def _find(local: str, engine: str = ENGINE) -> Path:
    return runs.run_folder(engine, local)


def start_plan(body: PlanStart) -> PlanResult:
    text = _check_brief(body.brief)
    if body.source == "local":
        return PlanResult(job=None, plan=_local_plan(text))
    if not body.consent_chatgpt:
        raise StudioError(422, "consent_required", "Cần đồng ý gửi mô tả đến ChatGPT qua Codex.",
                          "Bật ô đồng ý rồi bấm lại. Lượt này có thể dùng hạn mức tài khoản.")
    existing = background.find_by_key(PLAN_ENGINE, body.idempotency_key)
    if existing is None:
        ok, reason = _codex_ready()
        if not ok:
            raise StudioError(424, "codex_missing", reason, "Cài Codex CLI và đăng nhập, rồi thử lại.")
        out = runs.requests_dir() / f"{uuid.uuid4().hex}.scene3d-plan.json"
        request_file = runs.write_request({"mode": "direction", "text": text, "out": str(out)})
        existing = background.start(
            PLAN_ENGINE, "Viết cảnh 3D bằng ChatGPT", _python_argv(request_file), workdir=_workdir(),
            env={"PYTHONPATH": ""}, stages=list(PLAN_STAGES),
            facts={"Nguồn": "ChatGPT qua Codex"}, idempotency_key=body.idempotency_key,
        )
    return PlanResult(job=_job(existing), plan=None)


def plan_result(local: str) -> PlanResult:
    folder = _find(local, PLAN_ENGINE)
    job = _job(folder)
    request = _request_of(folder) or {}
    out = Path(str(request.get("out", "")))
    plan = None
    if job.state == "done" and out.is_file():
        try:
            plan = _plan_of(_validated(json.loads(out.read_text("utf8"))["plan"]))
        except (ValueError, KeyError, TypeError, StudioError):
            plan = None
    return PlanResult(job=job, plan=plan)


def start_render(body: RenderStart) -> Job:
    values = _validated(body.plan)
    existing = background.find_by_key(ENGINE, body.idempotency_key)
    if existing is not None:
        return _job(existing)
    for check in render_checks():
        if not check.ok:
            raise StudioError(424, f"{check.key}_missing", check.reason, check.action)
    full = body.resolution == "full"
    request_file = runs.write_request({"mode": "scene3d", "plan": values, "full": full})
    folder = background.start(
        ENGINE, "Cảnh 3D trên cầu · " + ("1080p" if full else "540p"), _python_argv(request_file),
        workdir=_workdir(), env={"PYTHONPATH": ""}, stages=list(RENDER_STAGES),
        facts={"Độ phân giải": "Full HD 1080p" if full else "Xem thử 540p", "Thời lượng": DURATION_TEXT},
        idempotency_key=body.idempotency_key,
    )
    return _job(folder)


def job(local: str) -> Job:
    return _job(_find(local))


def run(local: str) -> Scene3DRun:
    folder = _find(local)
    request = _request_of(folder) or {}
    if request.get("mode") != "scene3d":
        raise StudioError(404, "not_found", "Không tìm thấy phim 3D này.")
    plan = None
    values = request.get("plan")
    if isinstance(values, dict):
        plan = _plan_of({k: str(v) for k, v in values.items()})
    return Scene3DRun(job=_job(folder), plan=plan,
                      resolution="Full HD 1080p" if request.get("full") else "Xem thử 540p")


def history(limit: int = 30) -> list[Scene3DRun]:
    base = background.engine_dir(ENGINE)
    if not base.is_dir():
        return []
    found = []
    for folder in base.iterdir():
        if not (folder.is_dir() and runs.RUN_ID_RE.fullmatch(folder.name)):
            continue
        try:
            found.append(run(folder.name))
        except StudioError:
            continue
    found.sort(key=lambda item: item.job.created_at or 0, reverse=True)
    return found[:limit]


def cancel(local: str) -> Job:
    folder = _find(local)
    background.cancel(folder)
    return _job(folder)


class _Scene3DSource(runs.RunSource):
    def _job(self, folder: Path) -> Job:
        return _job(folder)


SOURCE = _Scene3DSource(ENGINE, "Cảnh 3D trên cầu", RENDER_STAGES, outputs=_outputs, progress=runs.frame_progress)
class _Scene3DPlanSource(runs.RunSource):
    """A ChatGPT scene run is a tool run: queue and history only, never a project."""

    makes_video = False

    def _job(self, folder: Path) -> Job:
        return _job(folder)


PLAN_SOURCE = _Scene3DPlanSource(PLAN_ENGINE, "Viết cảnh 3D", PLAN_STAGES)
