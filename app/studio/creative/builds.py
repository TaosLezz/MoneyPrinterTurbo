"""Build a finished film from a storyboard, follow it, stop it, list its versions."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from pydantic import BaseModel, Field

from app.creative import pipeline, render
from app.creative.contracts import Storyboard, load
from app.studio import media as media_service
from app.studio import background
from app.studio.creative import boards as boards_service
from app.studio.creative import films as films_service
from app.studio.creative import jobs
from app.studio.errors import StudioError, unavailable


class BuildStatus(BaseModel):
    film: str
    state: str = Field(description="idle, queued, running, finished, failed, cancelled or interrupted")
    stage: str = ""
    percent: float | None = Field(None, description="0-1 from the engine's own per-shot count, or null")
    last_line: str = ""
    job_id: str = ""
    started_at: str = ""


class Version(BaseModel):
    name: str
    kind: str = Field(description="'draft' when the engine named it with a scale other than 100 (drafts are 50), else 'full'")
    size: int
    created_at: str
    url: str


class BuildProblems(StudioError):
    """Storyboard problems, grouped so that one line says each thing once."""

    def __init__(self, problems: list[str]):
        super().__init__(422, "storyboard_problems", "Kịch bản này chưa dựng được.",
                         "Sửa các mục bên dưới rồi thử lại.")
        self.problems = problems


def _film_folder(token: str) -> tuple[Path, Storyboard, Path]:
    path, origin = boards_service._resolve(token)
    board = load(Storyboard, path)
    made = media_service.root_path("creative-videos")
    if made in path.parents:
        folder = path.parent
    else:
        folder = made / board.id
    return folder, board, path


def start_build(token: str, draft: bool) -> BuildStatus:
    folder, board, path = _film_folder(token)
    problems = pipeline.check(board)
    if problems:
        raise BuildProblems(gathered(problems))
    if any(s.method.value == "blender" for s in board.shots):
        try:
            render.blender()
        except render.RenderError as exc:
            raise unavailable("blender_missing", str(exc),
                              "Cài Blender 4.5 hoặc đặt MPT_BLENDER trỏ tới file chạy Blender.") from None
    key = f"build:{folder.name}"
    args = [str(path), *(["--draft"] if draft else [])]
    jobs.start_run(key, f"Dựng phim · {board.title}", args, folder)
    return status(folder.name)


def gathered(problems: list[str]) -> list[str]:
    """Same grouping as the legacy page: one line for a problem several shots share."""
    grouped: dict[str, list[str]] = {}
    for problem in problems:
        shot, _, text = problem.partition(": ")
        grouped.setdefault(text or problem, []).append(shot if text else "")
    out = []
    for text, ids in grouped.items():
        out.append(f"Cảnh {', '.join(dict.fromkeys(ids))}: {text}" if all(ids) else text)
    return out


def _output_key(name: str) -> str:
    return f"build:{name}"


def status(name: str) -> BuildStatus:
    films_service._folder(name)
    run = jobs.status(_output_key(name), jobs.latest_for(_output_key(name)))
    if run is None:
        return BuildStatus(film=name, state="idle")
    started = ""
    record = background.read_record(run.job)
    if record.get("started_at"):
        started = datetime.fromtimestamp(float(record["started_at"])).isoformat(timespec="seconds")
    return BuildStatus(film=name, state=run.state, stage=run.stage, percent=run.percent,
                       last_line=run.last_line, job_id=run.job.name, started_at=started)


def stop(name: str) -> BuildStatus:
    films_service._folder(name)
    jobs.stop_run(_output_key(name))
    return status(name)


def versions(name: str) -> list[Version]:
    folder = films_service._folder(name)
    out = []
    for video in films_service._mp4s(folder):
        stat = video.stat()
        # pipeline.build names a video "<id>" at scale 100 and "<id>-<scale>" otherwise (drafts use 50).
        tail = video.stem.rsplit("-", 1)[-1]
        kind = "draft" if tail.isdigit() and tail != "100" else "full"
        out.append(Version(
            name=video.name, kind=kind, size=stat.st_size,
            created_at=datetime.fromtimestamp(stat.st_mtime).isoformat(timespec="minutes"),
            url=media_service.ref("creative-videos", f"{folder.name}/{video.name}").url,
        ))
    return out
