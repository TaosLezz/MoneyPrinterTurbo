"""The files of one Studio Việt run and what they say about its state. No Streamlit, no engine import.

``<web_jobs>/<id>.log``           stage lines (``STEP <key>``), written by the worker
``<web_jobs>/<id>.done.json``     the result: ``{"ok": …}``, plus ``"cancelled": true`` for a stopped run
``<web_jobs>/<id>.request.json``  what was asked for and the worker's pid, written by ``vn.queue``; never a key
``<web_jobs>/<id>.alive.lock``    held by the worker while it makes this video. The system frees it when the
                                  worker dies, so a reused pid cannot look like a running video.
``<web_jobs>/<id>.pending``       the start the queue grants; the worker renames it to ``<id>.<pid>.claimed``
"""

import json
import os
import time
from pathlib import Path

from filelock import FileLock, Timeout

STARTING_SECONDS = 180.0  # allow time for Python startup before the worker takes its lock
TAIL_BYTES = 64 * 1024
QUIET_SECONDS = 300.0  # runs from before the request file existed: judged by their log only


def request_path(jobs: Path, ident: str) -> Path:
    return jobs / f"{ident}.request.json"


def write_request(jobs: Path, ident: str, data: dict) -> None:
    path = request_path(jobs, ident)
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(temp, path)


def write_result(jobs: Path, ident: str, data: dict) -> None:
    """The result of a run whose worker was stopped before it could write one."""
    path = jobs / f"{ident}.done.json"
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(json.dumps(data), encoding="utf-8")
    os.replace(temp, path)


def read_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text("utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def read_request(jobs: Path, ident: str) -> dict:
    return read_json(request_path(jobs, ident))


def alive_lock(log: Path) -> FileLock:
    """The lock of the run with this log file (``<id>.log``)."""
    return FileLock(str(log.with_name(f"{log.stem}.alive.lock")))


def _held(path: Path) -> bool:
    if not path.is_file():
        return False
    lock = FileLock(str(path))
    try:
        lock.acquire(timeout=0)
    except Timeout:
        return True
    except OSError:
        return False
    lock.release()
    return False


def pending(jobs: Path, ident: str) -> Path:
    """The queue grants one start. Either the worker claims it or a stop withdraws it."""
    return jobs / f"{ident}.pending"


def claim(log: Path) -> bool:
    """Worker, holding the alive lock: take the start. False when it was withdrawn (stopped before it began)."""
    try:
        pending(log.parent, log.stem).rename(log.with_name(f"{log.stem}.{os.getpid()}.claimed"))
    except FileNotFoundError:
        return False
    return True


def worker_pid(jobs: Path, ident: str) -> int | None:
    """The process that makes this video now, or None when that is not certain.

    The worker wrote its own pid (a Windows venv starts it through a second process, so the pid the queue
    knows can be another one), and it holds the lock: the pid cannot belong to a stranger.
    """
    claims = [path.name.removeprefix(f"{ident}.").removesuffix(".claimed") for path in jobs.glob(f"{ident}.*.claimed")]
    if len(claims) != 1 or not claims[0].isdigit() or int(claims[0]) <= 1 or not holds_lock(jobs, ident):
        return None
    return int(claims[0])


def holds_lock(jobs: Path, ident: str) -> bool:
    return _held(jobs / f"{ident}.alive.lock")


def state(jobs: Path, ident: str, pid_alive=None) -> str:
    """running, done, failed, cancelled, interrupted, or unknown when there is no such run.

    ``pid_alive(pid)`` is asked only while the worker is still loading and holds no lock yet.
    """
    done = jobs / f"{ident}.done.json"
    log = jobs / f"{ident}.log"
    if done.is_file():
        result = read_json(done)
        return "done" if result.get("ok") else "cancelled" if result.get("cancelled") else "failed"
    if not log.is_file():
        return "unknown"
    request = read_request(jobs, ident)
    if not request:
        return "running" if time.time() - log.stat().st_mtime < QUIET_SECONDS else "interrupted"
    if holds_lock(jobs, ident):
        return "running"
    if done.is_file():  # the worker writes the result, then lets go: it finished between the two looks
        return state(jobs, ident, pid_alive)
    if (jobs / f"{ident}.alive.lock").is_file():  # the worker had it and let go without a result
        return "interrupted"
    young = time.time() - float(request.get("created_at") or 0) < STARTING_SECONDS
    pid = request.get("pid")
    if young and (not pid or pid_alive is None or pid_alive(int(pid))):
        return "running"
    return "interrupted"


def last_step(log: Path) -> str:
    """Key of the last ``STEP`` line, or an empty string."""
    try:
        with log.open("rb") as stream:
            stream.seek(max(0, log.stat().st_size - TAIL_BYTES))
            lines = stream.read().decode("utf-8", "replace").splitlines()
    except OSError:
        return ""
    return next((line[5:].strip() for line in reversed(lines) if line.startswith("STEP ")), "")


def paid_writer(request: dict) -> bool:
    """True when this run may have cost money or a plan's quota: it is never started again by itself."""
    return bool(request) and not request.get("script") and request.get("writer") != "ollama"
