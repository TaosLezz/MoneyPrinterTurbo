"""Anime AI: a brief becomes three shot prompts, then a short film.

The engine is ``vn.anime`` run as ``python -m vn.anime --request <file>``, exactly the calls the
Streamlit page makes (``plan`` and ``movie``). Planning and rendering are durable runs through
``app.studio.background``: they survive a reload, show in the queue and can be cancelled.
Nothing here imports Streamlit or FastAPI. Readiness says what is missing, in Vietnamese.
"""

from __future__ import annotations

import json
import os
import shutil
import time
import uuid
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.paths import storage_root
from app.studio import background, jobs, media
from app.studio.anime import spec
from app.studio.cartoons import runs
from app.studio.cartoons.readiness import Check, gpu_check, ollama_check
from app.studio.contracts import Job, MediaRef
from app.studio.errors import StudioError
from app.studio.settings.links import settings_link

ENGINE = "anime"
# Planning writes scenes, not a video: its own engine name keeps it out of Projects.
PLAN_ENGINE = "anime-plan"
STILLS_ROOT = "studio-anime-stills"
PLAN_STAGES = (("plan", "Viết ba cảnh"),)
RENDER_STAGES = (
    ("boot", "Khởi động mô hình trên máy"),
    ("draw", "Vẽ ba nhân vật"),
    ("motion", "Tạo chuyển động"),
    ("compose", "Ghép cảnh và phối âm"),
)
# Worker stage text (vn/anime_worker.py ``status``) → stage key, matched by prefix.
_STAGE_PREFIXES = (
    ("boot", ("Khởi động", "Chờ GPU")),
    ("draw", ("Nạp AnyLoRA", "Vẽ nhân vật", "Khôi phục nhân vật")),
    ("motion", ("Nạp AnimateDiff", "Tạo chuyển động", "Khôi phục chuyển động", "Chuyển động")),
    ("compose", ("Dựng ba cảnh", "Đã viết")),
)
WEIGHTS = (
    "motion/diffusion_pytorch_model.fp16.safetensors",
    "sd/unet/diffusion_pytorch_model.fp16.safetensors",
    "sd/vae/diffusion_pytorch_model.fp16.safetensors",
    "sd/text_encoder/model.fp16.safetensors",
)


def _stills_root() -> Path:
    return storage_root() / "studio" / "anime-stills"


media.register_root(STILLS_ROOT, _stills_root)


class Planner(BaseModel):
    id: Literal["local", "codex", "manual"]
    label: str
    ok: bool
    reason: str = ""
    action: str = ""
    link: str = ""
    paid: bool = Field(False, description="True when the brief leaves the machine")


class SizeOption(BaseModel):
    id: str
    label: str
    width: int
    height: int
    default: bool


class AnimeOptions(BaseModel):
    example: str
    brief_max_chars: int
    shot_min_chars: int
    shot_max_chars: int
    shots: int
    seed_default: int
    seed_min: int
    seed_max: int
    sizes: list[SizeOption]
    planners: list[Planner]
    readiness: list[Check]
    can_render: bool
    blocked_reason: str = ""


class PlanStart(BaseModel):
    brief: str = Field(max_length=spec.BRIEF_MAX)
    planner: Literal["local", "codex"]
    consent_chatgpt: bool = Field(False, description="Required for codex: the brief is sent to ChatGPT")
    idempotency_key: str = Field(min_length=8, max_length=80)


class PlanResult(BaseModel):
    job: Job
    shots: list[str] | None = Field(None, description="Three shot prompts once the planner has finished")


class RenderStart(BaseModel):
    shots: list[str] = Field(min_length=spec.SHOTS, max_length=spec.SHOTS)
    seed: int = Field(ge=spec.SEED_MIN, le=spec.SEED_MAX)
    size: Literal["standard", "light"] = "standard"
    brief: str = Field("", max_length=spec.BRIEF_MAX, description="The story; its first line names the film")
    idempotency_key: str = Field(min_length=8, max_length=80)


class AnimeRun(BaseModel):
    job: Job
    shots: list[str]
    seed: int
    size: str
    stills: list[MediaRef] = Field([], description="Three key stills, only when the film is done")


def _example() -> str:
    from vn.anime import EXAMPLE as text

    return text


def _size_label(small: bool) -> str:
    key = "light" if small else "standard"
    return next(label for sid, _w, _h, label in spec.SIZES if sid == key)


# --- readiness --------------------------------------------------------------------------

def _disk_check() -> Check:
    from vn.paths import HOME

    probe = Path(HOME)
    while not probe.exists() and probe != probe.parent:
        probe = probe.parent
    free = shutil.disk_usage(probe).free
    if free < spec.FREE_BYTES_NEEDED:
        return Check(key="disk", label="Dung lượng trống", ok=False,
                     reason="Cần ít nhất 1,5 GB trống để lưu phim.",
                     action="Giải phóng dung lượng ổ đĩa rồi thử lại.")
    return Check(key="disk", label="Dung lượng trống", ok=True, reason="Đủ dung lượng để lưu phim.")


def render_checks() -> list[Check]:
    import vn.anime as engine

    missing = [name for name in WEIGHTS if not (engine.ROOT / name).is_file()]
    return [
        Check(key="env", label="Môi trường anime", ok=engine.PY.is_file(),
              reason="Đã có môi trường anime." if engine.PY.is_file()
              else "Chưa cài môi trường anime trên máy này.",
              action="" if engine.PY.is_file() else "Cài bộ anime theo hướng dẫn trong thư mục work/anime."),
        Check(key="weights", label="Mô hình", ok=not missing,
              reason="Đã có đủ mô hình hình ảnh và chuyển động." if not missing
              else "Thiếu mô hình hình ảnh hoặc chuyển động.",
              action="" if not missing else "Tải lại bộ mô hình anime rồi thử lại."),
        Check(key="ffmpeg", label="FFmpeg", ok=bool(shutil.which("ffmpeg")),
              reason="FFmpeg sẵn sàng để ghép cảnh." if shutil.which("ffmpeg")
              else "Chưa có FFmpeg trên máy.",
              action="" if shutil.which("ffmpeg") else "Cài FFmpeg rồi mở lại Studio."),
        gpu_check(),
        _disk_check(),
    ]


def _planner_list() -> list[Planner]:
    local = ollama_check()
    codex_ok = bool(shutil.which("codex.exe" if os.name == "nt" else "codex"))
    return [
        Planner(id="local", label="Ollama trên máy này", ok=local.ok, reason=local.reason if not local.ok else "",
                action=local.action if not local.ok else "", link=settings_link("llm", "ollama")),
        Planner(id="codex", label="ChatGPT qua Codex", ok=codex_ok, paid=True,
                reason="" if codex_ok else "Không tìm thấy Codex CLI trên máy này.",
                action="" if codex_ok else "Cài Codex CLI và đăng nhập, rồi thử lại.",
                link=settings_link("llm", "codex")),
        Planner(id="manual", label="Tự nhập 3 cảnh", ok=True,
                reason="Không cần mô hình. Bạn tự viết mô tả từng cảnh bằng tiếng Anh."),
    ]


def options() -> AnimeOptions:
    checks = render_checks()
    blocked = [c for c in checks if not c.ok]
    return AnimeOptions(
        example=_example(),
        brief_max_chars=spec.BRIEF_MAX,
        shot_min_chars=spec.SHOT_MIN,
        shot_max_chars=spec.SHOT_MAX,
        shots=spec.SHOTS,
        seed_default=spec.SEED_DEFAULT,
        seed_min=spec.SEED_MIN,
        seed_max=spec.SEED_MAX,
        sizes=[SizeOption(id=i, label=label, width=w, height=h, default=(i == "standard"))
               for i, w, h, label in spec.SIZES],
        planners=_planner_list(),
        readiness=checks,
        can_render=not blocked,
        blocked_reason=blocked[0].reason if blocked else "",
    )


def _require_render() -> None:
    for check in render_checks():
        if not check.ok:
            raise StudioError(424, f"{check.key}_missing", check.reason, check.action)


def _require_planner(planner: str) -> None:
    for item in _planner_list():
        if item.id == planner and not item.ok:
            raise StudioError(424, f"{planner}_missing", item.reason, item.action)


# --- runs -------------------------------------------------------------------------------

def _python_argv(request_file: Path) -> list[str]:
    return [runs.python_for_engine(), "-B", "-X", "utf8", "-u", "-m", "vn.anime", "--request", str(request_file)]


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


def _mode_of(folder: Path) -> str | None:
    request = _request_of(folder)
    return request.get("mode") if request else None


def _declared_for(folder: Path) -> tuple[tuple[str, str], ...]:
    return PLAN_STAGES if _mode_of(folder) == "plan" else RENDER_STAGES


def _current_stage(lines: list[str], state: str, declared: tuple[tuple[str, str], ...]) -> str | None:
    if state not in ("queued", "running"):
        return None
    keys = [key for key, _ in declared]
    if keys == ["plan"]:
        return "plan"
    current = keys[0]
    for line in lines:
        match = runs.STEP_RE.match(line)
        if not match:
            continue
        for key, prefixes in _STAGE_PREFIXES:
            if match.group(1).startswith(prefixes):
                current = key
    return current


def _stills(request: dict[str, Any]) -> list[MediaRef]:
    stills_id = str(request.get("stills_id", ""))
    if not stills_id:
        return []
    found = []
    for n in range(1, spec.SHOTS + 1):
        rel = f"{stills_id}/scene-{n}.png"
        try:
            found.append(media.ref(STILLS_ROOT, rel))
        except (OSError, StudioError, ValueError):
            continue
    return found


def _outputs(lines: list[str]) -> list[MediaRef]:
    return runs.output_refs(lines, "vn-outputs", media.ref)


def _find(local: str) -> Path:
    """A run folder of either engine: a film (``anime``) or a planning run (``anime-plan``)."""
    try:
        return runs.run_folder(ENGINE, local)
    except StudioError:
        return runs.run_folder(PLAN_ENGINE, local)


def _job(folder: Path, declared: tuple[tuple[str, str], ...]) -> Job:
    job = runs.job_of(folder.parent.name, folder, declared, outputs=_outputs, steps_as_stages=False)
    lines = runs.lines_of(folder)
    current = _current_stage(lines, job.state, declared)
    job.stages = jobs.stage_rows(list(declared), current, job.state)
    return job


def _check_brief(text: str) -> str:
    cleaned = text.strip()
    if not cleaned or len(cleaned) > spec.BRIEF_MAX:
        raise StudioError(422, "brief_invalid", f"Nhập kịch bản từ một đến {spec.BRIEF_MAX} ký tự.",
                          "Rút gọn kịch bản rồi thử lại.")
    return cleaned


def _check_shots(shots: list[str]) -> list[str]:
    if not all(spec.shot_ok(s) for s in shots):
        raise StudioError(422, "shot_invalid", "Mỗi cảnh cần từ 8 đến 420 ký tự trên một dòng.",
                          "Viết lại cảnh còn trống hoặc quá ngắn.")
    return [s.strip() for s in shots]


def start_plan(body: PlanStart) -> Job:
    text = _check_brief(body.brief)
    if body.planner == "codex" and not body.consent_chatgpt:
        raise StudioError(422, "consent_required", "Cần đồng ý gửi mô tả đến ChatGPT qua Codex.",
                          "Bật ô đồng ý rồi bấm lại. Lượt này có thể dùng hạn mức tài khoản.")
    existing = background.find_by_key(PLAN_ENGINE, body.idempotency_key)
    if existing is not None:
        return _job(existing, PLAN_STAGES)
    _require_planner(body.planner)
    out = runs.requests_dir() / f"{uuid.uuid4().hex}.anime-plan.json"
    request_file = runs.write_request({"mode": "plan", "text": text, "planner": body.planner, "out": str(out)})
    folder = runs.start_run(
        PLAN_ENGINE, "Viết ba cảnh anime", _python_argv(request_file), declared=PLAN_STAGES,
        facts={"Nguồn": "Ollama trên máy" if body.planner == "local" else "ChatGPT qua Codex"},
        idempotency_key=body.idempotency_key, workdir=_workdir(), env={"PYTHONPATH": ""},
    )
    return _job(folder, PLAN_STAGES)


def plan_result(local: str) -> PlanResult:
    folder = _find(local)
    if _mode_of(folder) != "plan":
        raise StudioError(404, "not_found", "Tác vụ này không phải viết cảnh.")
    job = _job(folder, PLAN_STAGES)
    request = _request_of(folder) or {}
    out = Path(str(request.get("out", "")))
    shots = None
    if job.state == "done" and out.is_file():
        try:
            shots = [str(s) for s in json.loads(out.read_text("utf8"))["shots"]][: spec.SHOTS]
        except (ValueError, KeyError, TypeError):
            shots = None
    return PlanResult(job=job, shots=shots if shots and len(shots) == spec.SHOTS else None)


def _film_title(brief: str, shots: int) -> str:
    """The person's own words name the film; without them, the count and the time."""
    first = next((line.strip() for line in brief.splitlines() if line.strip()), "")
    if first:
        return first if len(first) <= 60 else first[:59].rstrip() + "…"
    return time.strftime(f"Anime {shots} cảnh, %H:%M")


def start_render(body: RenderStart) -> Job:
    shots = _check_shots(body.shots)
    small = spec.small_of(body.size)
    existing = background.find_by_key(ENGINE, body.idempotency_key)
    if existing is not None:
        return _job(existing, RENDER_STAGES)
    _require_render()
    stills_id = uuid.uuid4().hex
    request_file = runs.write_request({
        "mode": "render", "shots": shots, "seed": body.seed, "small": small,
        "stills": str(_stills_root() / stills_id), "stills_id": stills_id,
    })
    folder = runs.start_run(
        ENGINE, _film_title(body.brief, len(shots)), _python_argv(request_file), declared=RENDER_STAGES,
        facts={"Seed": str(body.seed), "Độ phân giải": _size_label(small)},
        idempotency_key=body.idempotency_key, workdir=_workdir(), env={"PYTHONPATH": ""},
    )
    return _job(folder, RENDER_STAGES)


def job(local: str) -> Job:
    folder = _find(local)
    return _job(folder, _declared_for(folder))


def run(local: str) -> AnimeRun:
    folder = runs.run_folder(ENGINE, local)
    request = _request_of(folder)
    if not request or request.get("mode") != "render":
        raise StudioError(404, "not_found", "Không tìm thấy phim anime này.")
    current = _job(folder, RENDER_STAGES)
    return AnimeRun(job=current, shots=list(request.get("shots", [])), seed=int(request.get("seed", 0)),
                    size=_size_label(bool(request.get("small"))),
                    stills=_stills(request) if current.state == "done" else [])


def history(limit: int = 30) -> list[AnimeRun]:
    base = background.engine_dir(ENGINE)
    if not base.is_dir():
        return []
    found = []
    for folder in base.iterdir():
        if not (folder.is_dir() and runs.RUN_ID_RE.fullmatch(folder.name)) or _mode_of(folder) != "render":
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
    return _job(folder, _declared_for(folder))


class _AnimeSource(runs.RunSource):
    """Queue adapter for film runs: same stage mapping as the Anime page. Films are projects."""

    def _job(self, folder: Path) -> Job:
        return _job(folder, _declared_for(folder))


class _PlanSource(runs.RunSource):
    """Planner runs are tool runs: queue and history only, never a project."""

    makes_video = False

    def _job(self, folder: Path) -> Job:
        return _job(folder, PLAN_STAGES)


SOURCE = _AnimeSource(ENGINE, "Hoạt hình", _declared_for, outputs=_outputs)
PLAN_SOURCE = _PlanSource(PLAN_ENGINE, "Viết cảnh anime", PLAN_STAGES)


# The 3D bridge film and the duel animation are queue sources too (see app.studio.engines).
from app.studio.anime import duel as _duel  # noqa: E402
from app.studio.anime import scene3d as _scene3d  # noqa: E402
from app.studio.jobs import register as _register  # noqa: E402

_register(SOURCE)
_register(PLAN_SOURCE)
_register(_scene3d.SOURCE)
_register(_scene3d.PLAN_SOURCE)
_register(_duel.SOURCE)
