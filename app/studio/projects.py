"""Projects: every piece of work, finished or started, over all engines. A read model.

A project is a job seen as the thing the person made. Its id is the job id. Deleting goes
through the engine's own deletion (or the app trash for creative videos). Reveal opens the
engine folder on this machine with a fixed argv, never a shell.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from pydantic import BaseModel, Field

from app.studio import jobs as svc
from app.studio.contracts import Job, MediaRef

PROJECT_STATES = ("queued", "running", "done", "failed", "cancelled", "interrupted")


class ProjectPage(BaseModel):
    projects: list[Job]
    next_cursor: str | None = None
    total: int


class ProjectDetail(BaseModel):
    project: Job
    files: list[MediaRef] = Field([], description="Files in the engine folder that the Studio may show")
    can_reveal: bool = False


# Finished videos first, then work still running or waiting, then failed or cancelled runs.
_RANK = {"done": 0, "running": 1, "queued": 1, "failed": 2, "interrupted": 2, "cancelled": 2}


def _best_output_first(job: Job) -> Job:
    """The video (with its poster when there is one) leads the outputs: the card picture comes from it."""
    ordered = sorted(job.outputs, key=lambda f: (f.kind != "video", f.poster is None))
    return job.model_copy(update={"outputs": ordered})


def _video_jobs() -> list[Job]:
    engines = svc.video_engines()
    return [job for job in svc.all_jobs() if job.engine in engines]


def list_projects(*, search: str | None, engine: str | None, state: str | None,
                  sort: str, limit: int, cursor: str | None) -> ProjectPage:
    found = svc.filter_jobs(_video_jobs(), state=state, engine=engine, search=search)
    if sort == "oldest":
        found = sorted(found, key=lambda j: (j.created_at or 0.0, j.id))
    # Stable sort: the state rank is the main key, the chosen order breaks ties.
    found = sorted(found, key=lambda j: _RANK.get(j.state, 3))
    found = [_best_output_first(job) for job in found]
    chunk, nxt = svc.page(found, limit, cursor)
    return ProjectPage(projects=chunk, next_cursor=nxt, total=len(found))


def detail(project_id: str) -> ProjectDetail:
    source, local = svc.source_for(project_id)
    if source.engine not in svc.video_engines():
        raise KeyError(project_id)
    job = source.get(local)
    if job is None:
        raise KeyError(project_id)
    job = _best_output_first(job)
    files: list[MediaRef] = list(job.outputs)
    return ProjectDetail(project=job, files=files, can_reveal=source.folder(local) is not None)


def delete(project_id: str) -> None:
    source, local = svc.source_for(project_id)
    if source.engine not in svc.video_engines():
        raise KeyError(project_id)
    source.delete(local)


def reveal_argv(folder: Path) -> list[str]:
    """Fixed argv per platform. The folder is the last argument and is never shell-parsed."""
    if sys.platform == "darwin":
        return ["open", str(folder)]
    if os.name == "nt":
        return ["explorer", str(folder)]
    return ["xdg-open", str(folder)]


def reveal(project_id: str) -> None:
    source, local = svc.source_for(project_id)
    folder = source.folder(local)
    if folder is None:
        raise KeyError(project_id)
    kwargs = {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)} if os.name == "nt" else {}
    subprocess.Popen(reveal_argv(folder), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, close_fds=True, **kwargs)
