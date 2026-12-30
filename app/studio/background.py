"""Durable runner: work that keeps going when the web server stops, reloads or restarts.

Layout, one folder per run::

    <jobs root>/<engine>/<run id>/
        job.json     what was asked and where it stands. Never holds secret values.
        job.log      what the child printed (stdout and stderr together)
        alive.lock   held by the supervisor for its whole life: liveness without pids
        claim        created once by the supervisor (O_EXCL): at most one supervisor per run
        record.lock  short lock around every read-modify-write of job.json

A detached supervisor (``python -m app.studio.background --run <folder>``) owns the child.
It is a session leader (POSIX) or a process-group leader (Windows), so it survives the API
process. Liveness comes from the ``alive.lock`` file lock, never from a pid.

Secrets: ``secret_env`` goes into the supervisor's environment at start only. It is never
written to job.json or job.log. A run that used secrets or stdin cannot be retried silently.
Launcher internals (``MPT_STUDIO_*``) are removed from what children inherit.

Heavy work: ``exclusive="gpu"`` runs wait for the studio's one heavy slot (``gpu.lock``) and for every
foreign render lock before the child starts. See ``app/studio/heavy.py`` for the whole policy.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
import uuid
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from filelock import FileLock, Timeout

from app.paths import storage_root

ROOT = Path(__file__).resolve().parents[2]
ENGINE_RE = re.compile(r"[a-z][a-z0-9-]{1,40}")
QUEUE_GRACE_SECONDS = 30.0
HEAVY_ENGINES = frozenset({"creative"})  # runs that are heavy unless the caller says otherwise
CANCEL_GRACE_SECONDS = 10.0
MAX_STDIN_BYTES = 1024 * 1024  # a run never takes more input than this
KILL_TIMEOUT = 30.0  # taskkill must never hang the API
SUPERVISOR_LOCK_TIMEOUT = 15.0  # outlasts a liveness probe, never waits forever
RECORD_LOCK_TIMEOUT = 10.0
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
NEW_GROUP = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
# Launcher internals never reach a child: the token, and any MPT_STUDIO_* secret-looking name.
_STRIPPED_SUFFIXES = ("TOKEN", "SECRET", "PASSWORD", "API_KEY")
_INTERNAL = {"job.json", "alive.lock", "claim", "record.lock"}

_CHILDREN: list[subprocess.Popen] = []  # supervisors started by this process, reaped later
_CHILDREN_LOCK = threading.Lock()
_START_LOCK = threading.Lock()
_RECORD_CACHE: dict[str, tuple[int, int, dict[str, Any]]] = {}


def jobs_root() -> Path:
    """Read at call time so MPT_STUDIO_JOBS and tests can move it."""
    override = os.environ.get("MPT_STUDIO_JOBS")
    return Path(override) if override else storage_root() / "studio" / "jobs"


def gpu_lock_path() -> Path:
    return jobs_root() / "gpu.lock"


def engine_dir(engine: str) -> Path:
    if not ENGINE_RE.fullmatch(engine):
        raise ValueError(f"bad engine name: {engine!r}")
    return jobs_root() / engine


def _reap() -> None:
    """Collect supervisors that finished, so POSIX does not keep them as zombies."""
    with _CHILDREN_LOCK:
        _CHILDREN[:] = [child for child in _CHILDREN if child.poll() is None]


def _write_json(path: Path, data: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f"{path.name}.{uuid.uuid4().hex[:8]}.tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(temp, path)


def read_record(folder: Path) -> dict[str, Any]:
    """job.json, cached by file stat so a poller does not re-read unchanged runs."""
    path = folder / "job.json"
    try:
        info = path.stat()
    except OSError:
        return {}
    key = str(path)
    hit = _RECORD_CACHE.get(key)
    if hit and hit[0] == info.st_mtime_ns and hit[1] == info.st_size:
        return dict(hit[2])
    try:
        data = json.loads(path.read_text("utf-8"))
    except (OSError, ValueError):
        return {}
    _RECORD_CACHE[key] = (info.st_mtime_ns, info.st_size, data)
    return dict(data)


def update_record(folder: Path, *, only_unfinished: bool = False, **changes: Any) -> dict[str, Any]:
    """Read-modify-write under the per-run record lock. Returns the new record.

    ``only_unfinished`` makes the change a no-op once the run has ended.
    """
    lock = FileLock(str(folder / "record.lock"))
    with lock.acquire(timeout=RECORD_LOCK_TIMEOUT):
        record = read_record(folder)
        if only_unfinished and record.get("finished_at"):
            return record
        record.update(changes)
        _write_json(folder / "job.json", record)
        return record


def is_alive(folder: Path) -> bool:
    """True while a supervisor holds alive.lock. A pid reused by another process cannot fool this."""
    lock = FileLock(str(folder / "alive.lock"))
    try:
        lock.acquire(timeout=0)
    except Timeout:
        return True
    lock.release()
    return False


def derive_state(folder: Path, record: dict[str, Any] | None = None) -> str:
    """Where the run stands. A ``record`` that went stale meanwhile is brought up to date in place."""
    record = read_record(folder) if record is None else record
    if record.get("finished_at"):
        return str(record.get("state", "failed"))  # ended runs never probe the lock again
    if is_alive(folder):
        return "running" if record.get("started_at") else "queued"
    # The supervisor writes the result, then lets go of the lock: it may have finished between the two looks.
    record.update(read_record(folder))
    if record.get("finished_at"):
        return str(record.get("state", "failed"))
    age = time.time() - float(record.get("created_at", 0) or 0)
    if not record.get("started_at") and age < QUEUE_GRACE_SECONDS:
        return "queued"  # supervisor is still starting
    return "interrupted"


def new_run_id() -> str:
    return time.strftime("%Y%m%d-%H%M%S-", time.localtime()) + uuid.uuid4().hex[:8]


def find_by_key(engine: str, key: str) -> Path | None:
    base = engine_dir(engine)
    if not base.is_dir():
        return None
    for folder in base.iterdir():
        if folder.is_dir() and read_record(folder).get("idempotency_key") == key:
            return folder
    return None


def _supervisor_env(env: Mapping[str, str] | None, secret_env: Mapping[str, str] | None) -> dict[str, str]:
    base = {
        k: v for k, v in os.environ.items()
        if not (k.startswith("MPT_STUDIO_") and k.upper().endswith(_STRIPPED_SUFFIXES))
    }
    base.update({k: str(v) for k, v in (env or {}).items()})
    base.update({k: str(v) for k, v in (secret_env or {}).items()})
    base["PYTHONUTF8"] = "1"
    return base


def start(
    engine: str,
    title: str,
    argv: Sequence[str],
    *,
    workdir: str | Path | None = None,
    env: Mapping[str, str] | None = None,
    secret_env: Mapping[str, str] | None = None,
    stdin: bytes | None = None,
    stages: Sequence[tuple[str, str]] = (),
    facts: Mapping[str, str] | None = None,
    exclusive: str | None = None,
    idempotency_key: str | None = None,
    parent_id: str | None = None,
    project_id: str | None = None,
    retry_of: str | None = None,
) -> Path:
    """Start one durable run and return its folder. Returns at once; the work goes on.

    ``exclusive="gpu"`` (the default for ``HEAVY_ENGINES``) waits for the studio's heavy slot and for
    foreign render locks; while it waits, ``wait_reason`` is set and the state is ``queued``.
    A repeated ``idempotency_key`` for the same engine returns the run that already exists.
    """
    if not argv or not all(isinstance(part, str) for part in argv):
        raise ValueError("argv must be a non-empty list of strings")
    if stdin is not None and len(stdin) > MAX_STDIN_BYTES:
        raise ValueError("stdin is larger than the run accepts")
    if exclusive is None and engine in HEAVY_ENGINES:
        exclusive = "gpu"
    if exclusive == "gpu":
        from app.studio import heavy

        heavy.ensure_library_yield()
    _reap()
    with _START_LOCK:
        if idempotency_key:
            existing = find_by_key(engine, idempotency_key)
            if existing is not None:
                return existing
        folder = engine_dir(engine) / new_run_id()
        folder.mkdir(parents=True, exist_ok=False)
        folder.chmod(0o700)  # job.log is raw output of the engine: for this user only (no effect on Windows)
        _write_json(folder / "job.json", {
            "engine": engine,
            "title": title,
            "argv": list(argv),
            "cwd": str(Path(workdir).resolve()) if workdir else "",
            "env": dict(env or {}),
            "stages": [{"key": k, "label": v} for k, v in stages],
            "facts": dict(facts or {}),
            "exclusive": exclusive,
            "idempotency_key": idempotency_key,
            "parent_id": parent_id,
            "project_id": project_id,
            "retry_of": retry_of,
            "has_secret": bool(secret_env),
            "has_stdin": stdin is not None,
            "created_at": time.time(),
            "state": "queued",
            "wait_reason": "",
            "pid": None,
        })
        kwargs: dict[str, Any] = {}
        if os.name == "nt":
            kwargs["creationflags"] = NEW_GROUP | NO_WINDOW
        else:
            kwargs["start_new_session"] = True
        process = subprocess.Popen(
            [sys.executable, "-X", "utf8", "-m", "app.studio.background", "--run", str(folder)],
            cwd=str(ROOT), env=_supervisor_env(env, secret_env),
            stdin=subprocess.PIPE if stdin is not None else subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True, **kwargs,
        )
        with _CHILDREN_LOCK:
            _CHILDREN.append(process)
        update_record(folder, pid=process.pid)
        if stdin is not None:
            try:
                process.stdin.write(stdin)  # type: ignore[union-attr]
                process.stdin.close()  # type: ignore[union-attr]
            except OSError:
                pass
        return folder


def retry(folder: Path) -> Path:
    """Run the same request again as a new run. Refused when secrets or stdin were used."""
    record = read_record(folder)
    state = derive_state(folder, record)
    if state not in ("failed", "cancelled", "interrupted"):
        raise RuntimeError("only a finished or interrupted run can be retried")
    if record.get("has_secret") or record.get("has_stdin"):
        raise PermissionError("this run needed a secret or input that is not kept")
    return start(
        record["engine"], record.get("title", ""), record["argv"],
        workdir=record.get("cwd") or None, env=record.get("env") or None,
        stages=[(s["key"], s["label"]) for s in record.get("stages", [])],
        facts=record.get("facts") or None, exclusive=record.get("exclusive"),
        idempotency_key=f"retry:{folder.name}", parent_id=record.get("parent_id"),
        project_id=record.get("project_id"), retry_of=folder.name,
    )


def kill_tree(pid: int, *, force: bool) -> None:
    """Stop a process that leads its own group (or, on Windows, its tree) and everything it started."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True,
                       creationflags=NO_WINDOW, check=False, timeout=KILL_TIMEOUT)
        return
    try:
        os.killpg(pid, signal.SIGKILL if force else signal.SIGTERM)
    except ProcessLookupError:
        pass


def cancel(folder: Path) -> str:
    """Stop the run and everything it started. Returns the state afterwards.

    A run that already ended keeps its own state: cancel never turns "done" into "cancelled".
    """
    if not is_alive(folder):
        if derive_state(folder) != "queued":
            return derive_state(folder)
        # Started a moment ago: whoever takes the claim first decides. With ours the supervisor starts nothing.
        try:
            (folder / "claim").touch(exist_ok=False)
        except FileExistsError:
            deadline = time.time() + SUPERVISOR_LOCK_TIMEOUT
            while not is_alive(folder) and derive_state(folder) == "queued" and time.time() < deadline:
                time.sleep(0.05)
        else:
            update_record(folder, only_unfinished=True, cancel_requested=True, state="cancelled",
                          finished_at=time.time())
            return derive_state(folder)
    record = update_record(folder, only_unfinished=True, cancel_requested=True)
    pid = int(record.get("pid") or 0)
    if pid:
        kill_tree(pid, force=False)
        deadline = time.time() + CANCEL_GRACE_SECONDS
        while is_alive(folder) and time.time() < deadline:
            time.sleep(0.2)
        if is_alive(folder):
            kill_tree(pid, force=True)
            time.sleep(0.5)
    if not is_alive(folder):
        update_record(folder, only_unfinished=True, state="cancelled", finished_at=time.time())
    return derive_state(folder)


def delete(folder: Path) -> None:
    """Remove a run that is not running. Refuses a live run."""
    if is_alive(folder):
        raise RuntimeError("the run is still going")
    shutil.rmtree(folder)


def tail(folder: Path, lines: int = 200, max_bytes: int = 256 * 1024) -> tuple[str, bool]:
    """Last lines of job.log. Returns (text, truncated). Raw: callers redact before showing."""
    path = folder / "job.log"
    try:
        size = path.stat().st_size
    except OSError:
        return "", False
    with open(path, "rb") as handle:
        start_at = max(size - max_bytes, 0)
        handle.seek(start_at)
        data = handle.read()
    parts = data.decode("utf-8", "replace").splitlines()
    return "\n".join(parts[-lines:]), start_at > 0 or len(parts) > lines


# --- supervisor -------------------------------------------------------------------------

def _supervise(folder: Path) -> int:
    try:
        (folder / "claim").touch(exist_ok=False)  # O_EXCL-style: a second supervisor stops here
    except FileExistsError:
        return 0
    alive = FileLock(str(folder / "alive.lock"))
    try:
        alive.acquire(timeout=SUPERVISOR_LOCK_TIMEOUT)  # waits out a short liveness probe
    except Timeout:
        return 1
    record = read_record(folder)
    payload = None
    if record.get("has_stdin"):
        payload = sys.stdin.buffer.read(MAX_STDIN_BYTES + 1)
        if len(payload) > MAX_STDIN_BYTES:
            update_record(folder, only_unfinished=True, state="failed", exit_code=2,
                          finished_at=time.time())
            alive.release()
            return 2
    update_record(folder, pid=os.getpid())
    gate = None
    if record.get("exclusive") == "gpu":
        from app.studio import heavy

        def waiting(reason: str) -> None:
            update_record(folder, only_unfinished=True, wait_reason=reason)

        gate = heavy.acquire_turn(on_wait=waiting)  # cancel kills us while we wait
        update_record(folder, wait_reason="")
    update_record(folder, state="running", started_at=time.time())
    code = 1
    with open(folder / "job.log", "ab") as log:
        child_env = _supervisor_env(record.get("env") or {}, None)
        try:
            child = subprocess.Popen(
                record["argv"], cwd=record.get("cwd") or str(ROOT), env=child_env,
                stdin=subprocess.PIPE if payload is not None else subprocess.DEVNULL,
                stdout=log, stderr=subprocess.STDOUT,
                creationflags=NO_WINDOW if os.name == "nt" else 0,
            )
            if payload is not None:
                child.stdin.write(payload)  # type: ignore[union-attr]
                child.stdin.close()  # type: ignore[union-attr]
            code = child.wait()
        except OSError as exc:
            log.write(f"Không chạy được lệnh: {type(exc).__name__}\n".encode("utf-8"))
    if gate is not None:
        gate.release()
    cancelled = bool(read_record(folder).get("cancel_requested"))
    state = "cancelled" if cancelled else ("done" if code == 0 else "failed")
    update_record(folder, only_unfinished=True, state=state, exit_code=code, finished_at=time.time())
    alive.release()
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) == 2 and args[0] == "--run":
        return _supervise(Path(args[1]))
    print("usage: python -m app.studio.background --run <folder>", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
