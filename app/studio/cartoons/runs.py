"""Durable runs of the cartoon studios: start, state, progress from the log, queue sources.

Progress is only what the engine prints: ``STEP <text>`` lines name the stage, and an engine
that measures frames prints ``FRAME <done> <total>``. Anything else stays ``null``.
Streamlit-free and FastAPI-free.
"""

from __future__ import annotations

import re
import time
import uuid
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

from app.paths import storage_root
from app.studio import background, jobs
from app.studio.contracts import Job, MediaRef, Problem
from app.studio.errors import StudioError
from app.studio.jobs import Source, make_id

STEP_RE = re.compile(r"^STEP (.+)$")
FRAME_RE = re.compile(r"^FRAME (\d+) (\d+)$")
FAILED_RE = re.compile(r"^FAILED (.+)$")
RUN_ID_RE = re.compile(r"\d{8}-\d{6}-[0-9a-f]{8}")
GENERIC_FAILURE = "Không dựng được video. Kiểm tra môi trường giọng Việt, GPU và FFmpeg."
DONE_RE = re.compile(r"^DONE ([A-Za-z0-9-]+\.mp4)$")


def requests_dir() -> Path:
    """Request files of the cartoon engines. They hold no secrets and are kept for retry."""
    folder = storage_root() / "studio" / "requests"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def write_request(payload: Mapping[str, Any]) -> Path:
    import json

    path = requests_dir() / f"{uuid.uuid4().hex}.json"
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf8")
    return path


def python_for_engine() -> str:
    """The Vietnamese speech interpreter, as the old page chose it."""
    import os
    import sys

    return os.environ.get("MPT_VN_PYTHON", sys.executable)


def lines_of(folder: Path, count: int = 400) -> list[str]:
    text, _ = background.tail(folder, lines=count)
    return [line.strip() for line in text.splitlines()]


def problem_of(lines: Sequence[str], state: str, generic: str = GENERIC_FAILURE) -> Problem | None:
    if state not in ("failed", "interrupted"):
        return None
    for line in lines:
        if line == "BUSY":
            return Problem(code="busy", message="Đang có video khác sử dụng GPU. Hãy thử lại sau.",
                           hint="Đợi lượt đang chạy xong hoặc dừng nó trong Hàng đợi.")
        if line == "OLLAMA" or ("Ollama" in line and not line.startswith("STEP")):
            return Problem(code="ollama", message="Kiểm tra Ollama và qwen3.5:4b rồi thử lại.",
                           hint="Mở Ollama trên máy này và kiểm tra model qwen3.5:4b.")
        match = FAILED_RE.match(line)
        if match:
            return Problem(code="render_failed", message=match.group(1)[:200],
                           hint="Kiểm tra đầu vào rồi thử lại.")
    if state == "interrupted":
        return Problem(code="interrupted", message="Tác vụ bị dừng giữa chừng.",
                       hint="Thử lại để chạy từ đầu.")
    return Problem(code="render_failed", message=generic, hint="Kiểm tra môi trường rồi thử lại.")


def done_names(lines: Sequence[str]) -> list[str]:
    names = []
    for line in lines:
        match = DONE_RE.match(line)
        if match:
            names.append(match.group(1))
    return names


def frame_progress(lines: Sequence[str]) -> float | None:
    for line in reversed(lines):
        match = FRAME_RE.match(line)
        if match and int(match.group(2)):
            return min(1.0, int(match.group(1)) / int(match.group(2)))
    return None


def output_refs(lines: Sequence[str], root: str, media_ref: Callable[[str, str], MediaRef]) -> list[MediaRef]:
    refs = []
    for name in done_names(lines):
        try:
            refs.append(media_ref(root, name))
        except (OSError, StudioError, ValueError):
            continue
    return refs


def job_of(engine: str, folder: Path, declared: Sequence[tuple[str, str]], *,
           outputs: Callable[[list[str]], list[MediaRef]] | None = None,
           progress: Callable[[list[str]], float | None] | None = None,
           steps_as_stages: bool = True) -> Job:
    record = background.read_record(folder)
    state = background.derive_state(folder, record)
    lines = lines_of(folder)
    steps = [m.group(1) for line in lines if (m := STEP_RE.match(line))]
    keys = [key for key, _ in declared]
    current = None
    if state in ("queued", "running") and keys and steps_as_stages:
        current = keys[min(len(steps), len(keys)) - 1] if steps else keys[0]
    stages = jobs.stage_rows(list(declared), current, state)
    fraction = progress(lines) if progress else None
    if state == "done":
        fraction = 1.0
    stage_text = steps[-1] if steps else ""
    if state == "queued" and not stage_text:
        stage_text = "Đang xếp hàng"
    if state == "done":
        stage_text = "Xong"
    created = float(record.get("created_at", 0) or 0) or None
    started = float(record.get("started_at", 0) or 0) or None
    finished = float(record.get("finished_at", 0) or 0) or None
    elapsed = None
    if started:
        elapsed = (finished or time.time()) - started
    facts = dict(record.get("facts") or {})
    return Job(
        id=make_id(engine, folder.name),
        engine=engine,
        title=str(record.get("title", "")),
        state=state,  # type: ignore[arg-type]
        stage=stage_text,
        stages=stages,
        progress=fraction,
        created_at=created,
        started_at=started,
        finished_at=finished,
        elapsed=elapsed,
        problem=problem_of(lines, state) if state != "done" else None,
        facts={str(k): str(v) for k, v in facts.items()},
        outputs=outputs(lines) if outputs and state == "done" else [],
        parent_id=record.get("parent_id"),
        project_id=record.get("project_id"),
        can_cancel=state in ("queued", "running"),
        can_retry=state in ("failed", "cancelled", "interrupted")
        and not (record.get("has_secret") or record.get("has_stdin")),
        can_delete=state not in ("queued", "running"),
        has_log=True,
    )


def start_run(engine: str, title: str, argv: Sequence[str], *, declared: Sequence[tuple[str, str]],
              facts: Mapping[str, str], idempotency_key: str, workdir: Path,
              env: Mapping[str, str] | None = None) -> Path:
    """Start (or return the run already started under this key) through the durable runner."""
    existing = background.find_by_key(engine, idempotency_key)
    if existing is not None:
        return existing
    return background.start(
        engine, title, list(argv), workdir=workdir, env=env, stages=list(declared),
        facts=dict(facts), exclusive="gpu", idempotency_key=idempotency_key,
    )


def run_folder(engine: str, local: str) -> Path:
    if not RUN_ID_RE.fullmatch(local):
        raise StudioError(404, "not_found", "Không tìm thấy tác vụ này.")
    folder = background.engine_dir(engine) / local
    if not folder.is_dir():
        raise StudioError(404, "not_found", "Không tìm thấy tác vụ này.")
    return folder


class RunSource(Source):
    """Queue adapter: lists, follows, cancels, retries and removes runs of one engine."""

    makes_video = True  # sitcom and product-ad runs produce videos

    def __init__(self, engine: str, label: str,
                 declared: Sequence[tuple[str, str]] | Callable[[Path], Sequence[tuple[str, str]]],
                 outputs: Callable[[list[str]], list[MediaRef]] | None = None,
                 progress: Callable[[list[str]], float | None] | None = None):
        self.engine = engine
        self.label = label
        self.can_cancel = True
        self.can_retry = True
        self.can_delete = True
        self._declared = declared
        self._outputs = outputs
        self._progress = progress

    def _job(self, folder: Path) -> Job:
        declared = self._declared(folder) if callable(self._declared) else self._declared
        return job_of(self.engine, folder, declared, outputs=self._outputs, progress=self._progress)

    def list(self) -> list[Job]:
        base = background.engine_dir(self.engine)
        if not base.is_dir():
            return []
        found = [self._job(f) for f in base.iterdir() if f.is_dir() and RUN_ID_RE.fullmatch(f.name)]
        return sorted(found, key=lambda j: j.created_at or 0, reverse=True)

    def folder(self, local: str) -> Path | None:
        try:
            return run_folder(self.engine, local)
        except StudioError:
            return None

    def log(self, local: str, lines: int) -> tuple[str, bool] | None:
        folder = self.folder(local)
        return background.tail(folder, lines) if folder else None

    def cancel(self, local: str) -> Job:
        folder = run_folder(self.engine, local)
        background.cancel(folder)
        return self._job(folder)

    def retry(self, local: str) -> Job:
        folder = run_folder(self.engine, local)
        try:
            new = background.retry(folder)
        except (RuntimeError, PermissionError) as exc:
            raise StudioError(409, "not_retryable", str(exc) or "Không thể thử lại tác vụ này.") from exc
        return self._job(new)

    def delete(self, local: str) -> None:
        folder = run_folder(self.engine, local)
        try:
            background.delete(folder)
        except RuntimeError as exc:
            raise StudioError(409, "busy", "Tác vụ còn đang chạy.", "Dừng tác vụ trước khi xóa.") from exc
