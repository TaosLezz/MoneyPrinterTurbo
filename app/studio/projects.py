"""Projects: every piece of work, finished or started, over all engines. A read model.

A project is a job seen as the thing the person made. Its id is the job id. Deleting goes
through the engine's own deletion (or the app trash for creative videos). Reveal opens the
engine folder on this machine with a fixed argv, never a shell.

Detail: each engine's Source adapter reports what its files contain (see project_details.py).
Anything the engine did not write is null. The only thing the Studio stores itself is a
project title, in a sidecar file under the app data folder; engine files are never changed.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import uuid
from pathlib import Path

from loguru import logger
from pydantic import BaseModel, Field

from app.paths import storage_root
from app.studio import jobs as svc
from app.studio.contracts import Job, MediaRef
from app.studio.project_details import (
    ProjectExtras,
    ProjectFile,
    ProjectFinding,
    ProjectScene,
    ProjectSource,
    ProjectVersion,
    ProjectVoice,
)

PROJECT_STATES = ("queued", "running", "done", "failed", "cancelled", "interrupted")
TITLE_MAX = 120
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")


class ProjectPage(BaseModel):
    projects: list[Job]
    next_cursor: str | None = None
    total: int


class ProjectDetail(BaseModel):
    project: Job
    files: list[MediaRef] = Field(
        [], description="The results first, then the voice, the subtitles and the picture track, when kept")
    can_reveal: bool = False
    scenes: list[ProjectScene] | None = Field(
        None, description="Shots or cues with start and end, when the engine wrote them")
    script: str | None = Field(None, description="Script or narration text, when the engine kept it")
    voices: list[ProjectVoice] | None = None
    sources: list[ProjectSource] | None = Field(
        None, description="Sources the engine named; licence only when written")
    findings: list[ProjectFinding] | None = Field(None, description="Quality checks and warnings the engine wrote")
    versions: list[ProjectVersion] | None = None
    engine_files: list[ProjectFile] | None = Field(None, description="Files in the engine folder with sizes")


class ProjectPatch(BaseModel):
    title: str = Field(min_length=1, max_length=TITLE_MAX)


class TitleError(ValueError):
    """The title is empty, too long or has control characters."""


# Finished videos first, then work still running or waiting, then failed or cancelled runs.
_RANK = {"done": 0, "running": 1, "queued": 1, "failed": 2, "interrupted": 2, "cancelled": 2}


def _best_output_first(job: Job) -> Job:
    """The video (with its poster when there is one) leads the outputs: the card picture comes from it."""
    ordered = sorted(job.outputs, key=lambda f: (f.kind != "video", f.poster is None))
    return job.model_copy(update={"outputs": ordered})


# --- sidecar titles ---------------------------------------------------------------------

def _meta_dir() -> Path:
    return storage_root() / "studio" / "project-meta"


def _meta_path(project_id: str) -> Path:
    digest = hashlib.sha256(project_id.encode("utf-8")).hexdigest()[:40]
    return _meta_dir() / f"{digest}.json"


def _saved_titles() -> dict[str, str]:
    base = _meta_dir()
    if not base.is_dir():
        return {}
    titles: dict[str, str] = {}
    for path in base.glob("*.json"):
        try:
            data = json.loads(path.read_text("utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(data, dict) and isinstance(data.get("id"), str) and isinstance(data.get("title"), str):
            titles[data["id"]] = data["title"]
    return titles


def clean_title(value: str) -> str:
    title = " ".join(_CONTROL.sub(" ", value).split())
    if not title or len(title) > TITLE_MAX:
        raise TitleError("title")
    return title


def _with_titles(job: Job, titles: dict[str, str]) -> Job:
    saved = titles.get(job.id)
    return job.model_copy(update={"title": saved}) if saved else job


# --- read model -------------------------------------------------------------------------

def _video_jobs() -> list[Job]:
    engines, sources = svc.video_engines(), svc.sources()
    return [job for job in svc.all_jobs()
            if job.engine in engines and (job.engine not in sources or sources[job.engine].is_project(job))]


def list_projects(*, search: str | None, engine: str | None, state: str | None,
                  sort: str, limit: int, cursor: str | None) -> ProjectPage:
    titles = _saved_titles()
    found = [_with_titles(job, titles) for job in _video_jobs()]
    found = svc.filter_jobs(found, state=state, engine=engine, search=search)
    if sort == "oldest":
        found = sorted(found, key=lambda j: (j.created_at or 0.0, j.id))
    # Stable sort: the state rank is the main key, the chosen order breaks ties.
    found = sorted(found, key=lambda j: _RANK.get(j.state, 3))
    found = [_best_output_first(job) for job in found]
    chunk, nxt = svc.page(found, limit, cursor)
    return ProjectPage(projects=chunk, next_cursor=nxt, total=len(found))


def _video_source(project_id: str):
    source, local = svc.source_for(project_id)
    if source.engine not in svc.video_engines():
        raise KeyError(project_id)
    return source, local


def _engine_details(source: svc.Source, local: str) -> ProjectExtras:
    """What the engine wrote. A broken file leaves that part unknown; it never fails the page."""
    try:
        return source.details(local) or ProjectExtras()
    except Exception:
        logger.exception(f"project details left out: {source.engine}")
        return ProjectExtras()


def _extra_files(source: svc.Source, local: str) -> list[MediaRef]:
    try:
        return source.extra_files(local)
    except Exception:
        logger.exception(f"project files left out: {source.engine}")
        return []


def detail(project_id: str) -> ProjectDetail:
    source, local = _video_source(project_id)
    job = source.get(local)
    if job is None:
        raise KeyError(project_id)
    job = _with_titles(_best_output_first(job), _saved_titles())
    extras = _engine_details(source, local)
    return ProjectDetail(
        project=job,
        files=list({ref.url: ref for ref in [*job.outputs, *_extra_files(source, local)]}.values()),
        can_reveal=source.folder(local) is not None,
        **extras.model_dump(),
    )


def rename(project_id: str, title: str) -> None:
    """Store a title for the project in the sidecar. Engine files stay as they are."""
    source, local = _video_source(project_id)
    if source.get(local) is None:
        raise KeyError(project_id)
    clean = clean_title(title)
    base = _meta_dir()
    base.mkdir(parents=True, exist_ok=True)
    target = _meta_path(project_id)
    temp = target.with_name(f"{target.name}.{uuid.uuid4().hex[:8]}.tmp")
    temp.write_text(json.dumps({"id": project_id, "title": clean}, ensure_ascii=False), "utf-8")
    os.replace(temp, target)


def delete(project_id: str) -> None:
    source, local = _video_source(project_id)
    source.delete(local)
    try:
        _meta_path(project_id).unlink()
    except OSError:
        pass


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
