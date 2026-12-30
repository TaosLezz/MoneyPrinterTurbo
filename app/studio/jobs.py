"""One list of all work the Studio runs, whichever engine does it.

Sources
    A ``Source`` adapts one engine's storage to the shared ``Job`` shape: list, get, log,
    cancel, retry, delete, folder. Engines register at import (see ``app/studio/engines``).
    Job ids are ``<engine>:<local id>``; the local id is checked before any path is built.

Events
    ``JobsHub`` runs one poller thread while anyone listens to ``/jobs/events``. It compares
    snapshots and emits only changes. Nothing polls when nobody listens.
"""

from __future__ import annotations

import json
import queue
import re
import threading
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from app.studio.contracts import Job, JobStage, MediaRef
from app.studio.project_details import ProjectExtras

ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,159}")
POLL_SECONDS = 1.0


class JobPage(BaseModel):
    jobs: list[Job]
    next_cursor: str | None = Field(None, description="Pass back as cursor for the next page")
    total: int


class LogTail(BaseModel):
    text: str = Field(description="Last lines, redacted")
    truncated: bool


def split_id(job_id: str) -> tuple[str, str]:
    """``engine:local`` → (engine, local). Raises ValueError on anything else."""
    engine, sep, local = job_id.partition(":")
    if not sep or not ID_RE.fullmatch(local) or not re.fullmatch(r"[a-z][a-z0-9-]{1,40}", engine):
        raise ValueError(job_id)
    return engine, local


def make_id(engine: str, local: str) -> str:
    return f"{engine}:{local}"


class Source:
    """Base class. Subclasses override what their engine can really do."""

    engine = ""
    label = ""
    can_cancel = False
    can_retry = False
    can_delete = False
    # True when the engine's runs are videos a person keeps (projects). Tool runs (voice
    # previews, trend scans, analysis) stay in the queue and history only.
    makes_video = False

    def is_project(self, job: Job) -> bool:
        """Is this run a video? An engine that also has runs that only write a text overrides it."""
        return self.makes_video

    def list(self) -> list[Job]:  # pragma: no cover - interface
        raise NotImplementedError

    def get(self, local: str) -> Job | None:
        for job in self.list():
            if job.id == make_id(self.engine, local):
                return job
        return None

    def folder(self, local: str) -> Path | None:
        return None

    def log(self, local: str, lines: int) -> tuple[str, bool] | None:
        return None

    def details(self, local: str) -> ProjectExtras | None:
        """What the engine wrote for this project. None when this engine says nothing about it."""
        return None

    def extra_files(self, local: str) -> list[MediaRef]:
        """Files of the run that are worth a download but are not its result: voice, subtitles, picture track."""
        return []

    def cancel(self, local: str) -> Job:
        raise PermissionError("this kind of job cannot be cancelled")

    def retry(self, local: str) -> Job:
        raise PermissionError("this kind of job cannot be retried")

    def delete(self, local: str) -> None:
        raise PermissionError("this kind of job cannot be deleted")


_SOURCES: dict[str, Source] = {}


def register(source: Source) -> None:
    if not source.engine:
        raise ValueError("a Source needs an engine name")
    _SOURCES[source.engine] = source


def video_engines() -> set[str]:
    """Engines whose runs are projects (videos). Imports the built-in sources first."""
    return {name for name, source in sources().items() if source.makes_video}


def sources() -> dict[str, Source]:
    from app.studio import engines  # noqa: F401  (import registers the built-in sources)

    return dict(_SOURCES)


def source_for(job_id: str) -> tuple[Source, str]:
    engine, local = split_id(job_id)
    source = sources().get(engine)
    if source is None:
        raise KeyError(job_id)
    return source, local


def all_jobs() -> list[Job]:
    found: list[Job] = []
    for source in sources().values():
        try:
            found.extend(source.list())
        except Exception:  # one broken engine must not hide the others
            from loguru import logger

            logger.exception(f"job source failed: {source.engine}")
    found.sort(key=lambda job: (job.created_at or 0.0, job.id), reverse=True)
    return found


def filter_jobs(
    jobs: Iterable[Job], *, state: str | None = None, engine: str | None = None,
    parent: str | None = None, search: str | None = None,
) -> list[Job]:
    needle = (search or "").strip().casefold()
    out = []
    for job in jobs:
        if state and job.state != state:
            continue
        if engine and job.engine != engine:
            continue
        if parent and job.parent_id != parent:
            continue
        if needle and needle not in job.title.casefold() and needle not in job.id.casefold():
            continue
        out.append(job)
    return out


def page(jobs: list[Job], limit: int, cursor: str | None) -> tuple[list[Job], str | None]:
    try:
        offset = max(int(cursor or 0), 0)
    except ValueError:
        offset = 0
    chunk = jobs[offset: offset + limit]
    nxt = str(offset + limit) if offset + limit < len(jobs) else None
    return chunk, nxt


def stage_rows(declared: list[tuple[str, str]], current: str | None, state: str) -> list[JobStage]:
    """Stage table from what the engine declared. Only the current stage is marked running."""
    rows: list[JobStage] = []
    seen_current = False
    for key, label in declared:
        if state == "done":
            st = "done"
        elif key == current:
            seen_current = True
            st = "failed" if state in ("failed", "interrupted", "cancelled") else "running"
        elif not seen_current and current is not None:
            st = "done"
        else:
            st = "pending"
        rows.append(JobStage(key=key, label=label, state=st))
    return rows


# --- events -----------------------------------------------------------------------------

def _dump(job: Job) -> dict[str, Any]:
    return job.model_dump(mode="json")


class JobsHub:
    """One poller for all listeners. Starts with the first listener, stops with the last."""

    def __init__(self, interval: float = POLL_SECONDS):
        self.interval = interval
        self._lock = threading.Lock()
        self._subscribers: set[queue.Queue] = set()
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._last: dict[str, str] = {}

    def subscribe(self) -> queue.Queue:
        q: queue.Queue = queue.Queue()
        with self._lock:
            self._subscribers.add(q)
            if self._thread is None or not self._thread.is_alive():
                self._stop.clear()
                self._thread = threading.Thread(target=self._run, name="studio-jobs-poller", daemon=True)
                self._thread.start()
        return q

    def unsubscribe(self, q: queue.Queue) -> None:
        with self._lock:
            self._subscribers.discard(q)

    def listeners(self) -> int:
        with self._lock:
            return len(self._subscribers)

    def _publish(self, event: str, data: Any) -> None:
        with self._lock:
            targets = list(self._subscribers)
        for q in targets:
            q.put((event, data))

    def _run(self) -> None:
        while not self._stop.is_set():
            with self._lock:
                if not self._subscribers:
                    break
            try:
                jobs = all_jobs()
            except Exception:
                jobs = None
            if jobs is not None:
                current = {job.id: _dump(job) for job in jobs}
                for job_id, data in current.items():
                    marker = json.dumps(data, sort_keys=True, ensure_ascii=False)
                    if self._last.get(job_id) != marker:
                        self._last[job_id] = marker
                        self._publish("job", data)
                for gone in [key for key in self._last if key not in current]:
                    del self._last[gone]
                    self._publish("removed", {"id": gone})
            self._stop.wait(self.interval)

    def shutdown(self) -> None:
        """Stop the poller and wake every listener so their streams end."""
        self._stop.set()
        with self._lock:
            targets = list(self._subscribers)
            self._subscribers.clear()
        for q in targets:
            q.put((None, None))
        thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=3)
        self._thread = None


hub = JobsHub()


def sse(event: str, data: Any) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def stream(keepalive: float = 15.0):
    """Synchronous SSE generator: snapshot first, then changes, a comment every ``keepalive`` s."""
    q = hub.subscribe()
    try:
        yield sse("snapshot", {"jobs": [_dump(job) for job in all_jobs()]})
        while True:
            try:
                event, data = q.get(timeout=keepalive)
            except queue.Empty:
                yield ": keep-alive\n\n"
                continue
            if event is None:
                return
            yield sse(event, data)
    finally:
        hub.unsubscribe(q)
