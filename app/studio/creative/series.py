"""Local series: five short films from one topic, made on this machine (app/creative/local_series.py).

Start is a durable background job (engine ``creative``). Its stdout stage lines ("Viết i",
"Thử giọng i", "Dựng phim i", "Xong tập i") are the per-episode stages. Folders are named
``series-<32 hex>`` as the legacy page does, so both UIs list the same series.
"""

from __future__ import annotations

import json
import re
import sys
import uuid
from datetime import datetime
from pathlib import Path

from pydantic import BaseModel, Field

from app.studio import background
from app.studio import media as media_service
from app.studio.creative import jobs, writers
from app.studio.errors import StudioError, busy, unavailable

ROOT = background.ROOT
EPISODES = 5
STAGE_PREFIX = {"Viết": "write", "Thử giọng": "voice", "Dựng phim": "build", "Xong tập": "done"}
SERIES_RE = re.compile(r"series-[0-9a-f]{32}")
# Tests replace this to run a fake child; the real command is the module below.
_argv = lambda folder: [sys.executable, "-B", "-X", "utf8", "-u", "-m", "app.creative.local_series", str(folder)]  # noqa: E731


class Episode(BaseModel):
    n: int
    title: str = ""
    stage: str = Field("waiting", description="waiting, write, voice, build, done or failed")
    voice: str = ""
    scores: dict | None = Field(None, description="Quality scores; null when the engine did not write any")
    film: dict | None = None


class SeriesSummary(BaseModel):
    id: str
    topic: str
    created_at: str
    state: str
    done: int


class SeriesDetail(SeriesSummary):
    job_id: str = ""
    last_line: str = ""
    episodes: list[Episode] = []
    history: list[str] = Field([], description="Stage lines in the order they were printed")
    writers: list[dict] = Field([], description="Writers as they were when this series started")


class SeriesStart(BaseModel):
    topic: str = Field(min_length=1, max_length=100)


def _root() -> Path:
    return media_service.root_path("creative-videos")


def _folder(name: str) -> Path:
    if not SERIES_RE.fullmatch(name):
        raise StudioError(404, "not_found", "Không tìm thấy loạt phim này.")
    folder = _root() / name
    if not ((folder / "plan.json").is_file() or (folder / "run.json").is_file()):
        raise StudioError(404, "not_found", "Không tìm thấy loạt phim này.")
    return folder


def _topic(folder: Path) -> str:
    for name in ("plan.json", "run.json"):
        try:
            return str(json.loads((folder / name).read_text("utf8"))["topic"])
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return folder.name


def _created(folder: Path) -> str:
    for name in ("plan.json", "run.json"):
        if (folder / name).is_file():
            return datetime.fromtimestamp((folder / name).stat().st_mtime).isoformat(timespec="minutes")
    return ""


def _lines(job: Path) -> list[str]:
    try:
        text = (job / "job.log").read_text("utf-8", "replace")
    except OSError:
        return []
    return [line.strip() for line in text.splitlines() if line.startswith(tuple(STAGE_PREFIX))]


def _last_job(name: str) -> Path | None:
    return jobs.latest_for(f"series:{name}")


def start(body: SeriesStart) -> SeriesDetail:
    ready = writers.readiness()
    if not ready.ready:
        raise unavailable("writer_missing", f"Chưa có AI để viết kịch bản: {ready.missing}.",
                          "Mở Cài đặt, mục creative_models, và chọn AI cho vai trò writer.")
    active = next((s for s in _all() if s.state in ("running", "queued")), None)
    if active is not None:
        raise busy("Đang làm một loạt phim khác trên máy này.")
    name = f"series-{uuid.uuid4().hex}"
    folder = _root() / name
    folder.mkdir(parents=True)
    topic = " ".join(body.topic.split())
    used = [{"role": w.role, "provider": w.provider, "model": w.model, "free": w.free} for w in ready.writers]
    (folder / "run.json").write_text(json.dumps({"writers": used, "topic": topic}, ensure_ascii=False), "utf8")
    job = background.start(
        "creative", f"Loạt 5 phim · {topic[:60]}", _argv(folder),
        workdir=ROOT, stdin=topic.encode("utf-8"),
        env={"PYTHONUTF8": "1"}, idempotency_key=f"series:{name}|{uuid.uuid4().hex[:8]}",
    )
    return get(name, job)


def _all() -> list[SeriesSummary]:
    root = _root()
    if not root.is_dir():
        return []
    found = []
    for folder in root.iterdir():
        if folder.is_dir() and SERIES_RE.fullmatch(folder.name) and (
                (folder / "plan.json").is_file() or (folder / "run.json").is_file()):
            found.append(folder)
    found.sort(key=lambda f: f.stat().st_mtime, reverse=True)
    return [_summary(f) for f in found]


def _state(name: str) -> tuple[str, Path | None]:
    job = _last_job(name)
    if job is None:
        return "written", None
    state = background.derive_state(job)
    if state == "done":
        state = "finished"
    return state, job


def _summary(folder: Path) -> SeriesSummary:
    state, _ = _state(folder.name)
    done = sum(1 for i in range(EPISODES) if (folder / str(i) / "film.mp4").is_file())
    return SeriesSummary(
        id=folder.name, topic=_topic(folder),
        created_at=_created(folder),
        state=state, done=done,
    )


def list_series() -> list[SeriesSummary]:
    return _all()


def get(name: str, job: Path | None = None) -> SeriesDetail:
    folder = _folder(name)
    state, found = _state(name)
    job = job or found
    summary = _summary(folder).model_dump()
    history = _lines(job) if job else []
    last = {}
    for line in history:  # the latest stage line per episode
        stage, _, number = line.rpartition(" ")
        if number.isdigit() and stage in STAGE_PREFIX:
            last[int(number) - 1] = STAGE_PREFIX[stage]
    episodes = []
    for i in range(EPISODES):
        d = folder / str(i)
        title, voice, scores, film = "", "", None, None
        try:
            title = str(json.loads((d / "story.json").read_text("utf8"))[0])
        except (OSError, ValueError, IndexError, TypeError):
            pass
        try:
            cast = json.loads((d / "cast.json").read_text("utf8"))
            voice = str(cast[0].get("voice", "")) if cast and isinstance(cast[0], dict) else ""
            scores = cast[0].get("scores") if cast and isinstance(cast[0], dict) else None
        except (OSError, ValueError, AttributeError, TypeError):
            pass
        if (d / "film.mp4").is_file():
            film = media_service.ref("creative-videos", f"{folder.name}/{i}/film.mp4").model_dump()
        stage = "done" if film else last.get(i, "waiting")
        if state in ("failed", "interrupted", "cancelled") and not film and i in last:
            stage = "failed"
        episodes.append(Episode(n=i + 1, title=title, stage=stage, voice=voice, scores=scores, film=film))
    run = job.name if job else ""
    last_line = history[-1] if history else ""
    try:
        writers_used = json.loads((folder / "run.json").read_text("utf8")).get("writers", [])
    except (OSError, ValueError, AttributeError):
        writers_used = []
    detail = SeriesDetail(**summary, job_id=run, last_line=last_line, episodes=episodes, history=history,
                          writers=writers_used)
    try:
        (folder / "progress.log").write_text("\n".join(history) + ("\n" if history else ""), "utf8")
    except OSError:
        pass
    return detail
