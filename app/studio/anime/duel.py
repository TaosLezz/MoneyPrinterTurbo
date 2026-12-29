"""Duel animation: two swordsmen on a bridge over a lake, drawn in 2D and mixed with sound.

The engine is ``vn.duel.render(moon, progress)``, called from ``app.studio.anime.workers`` in a
durable run. Its real frame count is the progress. The finished MP4 is kept in its own folder so
that the page can play and download it. Nothing here imports Streamlit.
"""

from __future__ import annotations

import json
import shutil
import uuid
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.paths import storage_root
from app.studio import background, media
from app.studio.cartoons import runs
from app.studio.cartoons.readiness import Check
from app.studio.contracts import Job, MediaRef
from app.studio.errors import StudioError

ENGINE = "duel"
FILMS_ROOT = "studio-duel-films"
STAGES = (("draw", "Dựng khung hình và âm thanh"),)
PALETTES = (("sunset", "Hoàng hôn", False), ("moon", "Đêm trăng", True))
SECONDS = 18
FPS = 30
WIDTH, HEIGHT = 1920, 1080


def _films_root() -> Path:
    return storage_root() / "studio" / "duel-films"


media.register_root(FILMS_ROOT, _films_root)


class PaletteOption(BaseModel):
    id: Literal["sunset", "moon"]
    label: str
    moon: bool


class DuelOptions(BaseModel):
    palettes: list[PaletteOption]
    seconds: int
    fps: int
    width: int
    height: int
    readiness: list[Check]
    can_render: bool
    blocked_reason: str = ""


class DuelStart(BaseModel):
    palette: Literal["sunset", "moon"] = "sunset"
    idempotency_key: str = Field(min_length=8, max_length=80)


class DuelRun(BaseModel):
    job: Job
    palette: str
    palette_label: str
    video: MediaRef | None = Field(None, description="The finished film, only when it is done")


def render_checks() -> list[Check]:
    ffmpeg = bool(shutil.which("ffmpeg"))
    return [Check(key="ffmpeg", label="FFmpeg", ok=ffmpeg,
                  reason="FFmpeg sẵn sàng để ghép hình và âm thanh." if ffmpeg
                  else "Chưa có FFmpeg trên máy.",
                  action="" if ffmpeg else "Cài FFmpeg rồi mở lại Studio.")]


def options() -> DuelOptions:
    checks = render_checks()
    blocked = [c for c in checks if not c.ok]
    return DuelOptions(
        palettes=[PaletteOption(id=pid, label=label, moon=moon) for pid, label, moon in PALETTES],
        seconds=SECONDS, fps=FPS, width=WIDTH, height=HEIGHT,
        readiness=checks, can_render=not blocked,
        blocked_reason=blocked[0].reason if blocked else "",
    )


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


def _outputs(lines: list[str]) -> list[MediaRef]:
    return runs.output_refs(lines, FILMS_ROOT, media.ref)


def _job(folder: Path) -> Job:
    return runs.job_of(folder.parent.name, folder, STAGES, outputs=_outputs, progress=runs.frame_progress)


def _label_of(moon: bool) -> tuple[str, str]:
    pid, label, _ = next(p for p in PALETTES if p[2] == moon)
    return pid, label


def start(body: DuelStart) -> Job:
    existing = background.find_by_key(ENGINE, body.idempotency_key)
    if existing is not None:
        return _job(existing)
    for check in render_checks():
        if not check.ok:
            raise StudioError(424, f"{check.key}_missing", check.reason, check.action)
    moon = body.palette == "moon"
    out = _films_root() / f"Kiem-anh-{uuid.uuid4().hex[:12]}.mp4"
    request_file = runs.write_request({"mode": "duel", "moon": moon, "out": str(out)})
    folder = background.start(
        ENGINE, "Đấu kiếm trên hồ · " + _label_of(moon)[1], _python_argv(request_file),
        workdir=_workdir(), env={"PYTHONPATH": ""}, stages=list(STAGES),
        facts={"Ánh sáng": _label_of(moon)[1], "Thời lượng": f"{SECONDS} giây · {FPS} fps"},
        idempotency_key=body.idempotency_key,
    )
    return _job(folder)


def _find(local: str) -> Path:
    return runs.run_folder(ENGINE, local)


def job(local: str) -> Job:
    return _job(_find(local))


def run(local: str) -> DuelRun:
    folder = _find(local)
    request = _request_of(folder) or {}
    if request.get("mode") != "duel":
        raise StudioError(404, "not_found", "Không tìm thấy hoạt hình này.")
    current = _job(folder)
    moon = bool(request.get("moon"))
    pid, label = _label_of(moon)
    video = None
    if current.outputs:
        video = current.outputs[0]
    return DuelRun(job=current, palette=pid, palette_label=label, video=video)


def history(limit: int = 30) -> list[DuelRun]:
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


class _DuelSource(runs.RunSource):
    def _job(self, folder: Path) -> Job:
        return _job(folder)


SOURCE = _DuelSource(ENGINE, "Đấu kiếm trên hồ", STAGES, outputs=_outputs, progress=runs.frame_progress)
