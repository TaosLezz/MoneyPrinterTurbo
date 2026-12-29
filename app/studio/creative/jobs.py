"""Start, watch and stop Creative Engine runs through the background runner.

Each run is one durable job (app/studio/background.py, engine ``creative``). The film or
request folder is the output; the job folder holds the log. A second start while the same
output is running returns the running job instead of starting another one (double click).
"""

from __future__ import annotations

import sys
import uuid
from dataclasses import dataclass
from pathlib import Path

from app.studio import background
from app.studio.engines import creative_jobs

ENGINE = "creative"
ACTIVE = ("running", "queued")


@dataclass
class Run:
    job: Path
    state: str
    stage: str
    percent: float | None
    last_line: str


def _cmd(*args: str) -> list[str]:
    return [sys.executable, "-X", "utf8", "-m", "app.creative", *args]


def active_for(output_key: str) -> Path | None:
    """The job of this output that is queued or running, if any."""
    base = background.engine_dir(ENGINE)
    if not base.is_dir():
        return None
    for folder in sorted(base.iterdir(), reverse=True):
        if not folder.is_dir():
            continue
        record = background.read_record(folder)
        key = str(record.get("idempotency_key") or "")
        if key.startswith(output_key + "|") and background.derive_state(folder, record) in ACTIVE:
            return folder
    return None


def start_run(output_key: str, title: str, args: list[str], out: Path) -> tuple[Path, bool]:
    """(job folder, started_now). Returns the active run for this output instead of a new one."""
    existing = active_for(output_key)
    if existing is not None:
        return existing, False
    out.mkdir(parents=True, exist_ok=True)
    key = f"{output_key}|{uuid.uuid4().hex[:12]}"
    folder = background.start(
        ENGINE, title, [*_cmd(*args), "--out", str(out)],
        workdir=background.ROOT, idempotency_key=key,
    )
    return folder, True


def status(output_key: str, latest: Path | None) -> Run | None:
    """The run that matters for an output: the active one, else the latest one."""
    job = active_for(output_key) or latest
    if job is None:
        return None
    record = background.read_record(job)
    state = background.derive_state(job, record)
    if state == "done":  # the runner's word for a run that ended cleanly
        state = "finished"
    stage, percent = creative_jobs.stage_key_and_percent(job)
    return Run(job=job, state=state, stage=creative_jobs.progress(job) if state in ACTIVE else "",
               percent=percent, last_line=creative_jobs.last_line(job))


def latest_for(output_key: str) -> Path | None:
    base = background.engine_dir(ENGINE)
    if not base.is_dir():
        return None
    found = None
    for folder in base.iterdir():
        if folder.is_dir() and str(background.read_record(folder).get("idempotency_key") or "").startswith(output_key + "|"):
            if found is None or folder.name > found.name:
                found = folder
    return found


def stop_run(output_key: str) -> bool:
    job = active_for(output_key)
    if job is None:
        return False
    background.cancel(job)
    return True
