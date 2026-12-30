"""One policy for heavy work: one video renders at a time on this machine, across processes.

Heavy work is every render that needs the GPU, most memory and disk: Creative Engine videos, local
series, Studio Việt videos, cartoon and anime runs, voice cloning, trend scans that use the GPU, and
classic videos. Light work (previews, scans without GPU, script writing) never waits.

The lock inventory (every lock and queue that a heavy run can hold or wait on)
    slot            <jobs root>/gpu.lock. The studio's one heavy slot. Held by a studio heavy run
                    (``exclusive="gpu"``) for the child's whole life, and by a studio start of a
                    Studio Việt video until its worker has taken the render lock below.
    vn render       <vn work>/render.lock. Taken by ``vn.jobs`` for every video, by the sitcom,
                    trend and local-series engines, and by the old Streamlit page.
    creative render <creative home>/render.lock. Taken by ``app.creative.render`` for each render.
    classic tasks   ``<tasks>/.locks/*.lock``. One lock per running classic task, held by its worker.
    library         ``vn/library/worker.py`` yields (``priority()``) to any of the above.
    vn queue        ``vn/queue.py`` one worker process per Studio Việt request; in-process only.

Rules
    1. A studio heavy start waits while the slot is held or any foreign heavy lock is held.
       Its state is ``queued`` with the reason ``HEAVY_WAIT_REASON``.
    2. Locks are only probed and taken, never deleted. A lock file left by a crashed process is
       not held by anyone, so it does not block: the OS releases a file lock when its holder dies.
    3. A foreign holder is respected even when it is not a studio run (the old UI, a command line).
    4. While anything heavy holds a lock in this process's view, the library indexer pauses.
    5. A waiting run holds nothing. The slot is released between checks.

Tests and operators can replace the foreign lock list with ``MPT_STUDIO_HEAVY_LOCKS`` (paths
separated by ``os.pathsep``; an empty value means no foreign lock).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from filelock import FileLock, Timeout

HEAVY_WAIT_REASON = "Đang chờ video khác dựng xong"
POLL_SECONDS = 2.0
VN_TAKE_SECONDS = 120.0  # how long a Studio Việt start waits for its worker to take the render lock
VN_ENGINE = "vn-start"
_YIELD_LOCK = threading.Lock()
_YIELD_THREAD: threading.Thread | None = None
_YIELD_STOP = threading.Event()


# --- probing ----------------------------------------------------------------------------

def slot_path() -> Path:
    from app.studio import background

    return background.gpu_lock_path()


def foreign_lock_paths() -> list[Path]:
    """Render locks that studio heavy runs must respect. Never created or deleted here."""
    override = os.environ.get("MPT_STUDIO_HEAVY_LOCKS")
    if override is not None:
        return [Path(part) for part in override.split(os.pathsep) if part]
    found: list[Path] = []
    try:
        from vn.paths import WORK

        found.append(Path(WORK) / "render.lock")
    except Exception:  # no Studio Việt folder on this machine: nothing to respect there
        pass
    try:
        from app.creative.render import HOME

        found.append(Path(HOME) / "render.lock")
    except Exception:
        pass
    return found


def _held(path: Path) -> bool:
    """True while another holder owns the lock. Takes it briefly when free, then releases it."""
    if not path.parent.is_dir():
        return False  # no folder, so no engine can be holding a lock in it; probing creates nothing
    try:
        lock = FileLock(str(path))
        lock.acquire(timeout=0)
    except Timeout:
        return True
    except OSError:
        return False  # cannot open it: no engine can hold it through this path either
    lock.release()
    return False


def _classic_locks_held() -> bool:
    try:
        from app.services.task import task_lock_directory
    except Exception:
        return False
    folder = Path(task_lock_directory())
    if not folder.is_dir():
        return False
    return any(_held(path) for path in folder.glob("*.lock"))


def foreign_busy() -> str | None:
    """Name of the first foreign heavy lock that is held, else None."""
    for path in foreign_lock_paths():
        if _held(path):
            return path.name
    if _classic_locks_held():
        return "classic"
    return None


def heavy_busy() -> bool:
    """True while any heavy work holds the slot or a foreign render lock. Used by the library watch."""
    return _held(slot_path()) or foreign_busy() is not None


# --- the slot ---------------------------------------------------------------------------

def _slot_lock() -> FileLock:
    path = slot_path()
    path.parent.mkdir(parents=True, exist_ok=True)  # the studio's own folder: created on first use
    return FileLock(str(path))


def acquire_turn(on_wait: Callable[[str], None] | None = None, poll: float = POLL_SECONDS) -> FileLock:
    """Block until this run may render. Returns the held slot. Used by the supervisor of a heavy run."""
    slot = _slot_lock()
    while True:
        try:
            slot.acquire(timeout=poll)
        except Timeout:
            if on_wait:
                on_wait(HEAVY_WAIT_REASON)
            continue
        try:
            if foreign_busy() is None:
                return slot
        except BaseException:
            slot.release()
            raise
        slot.release()
        if on_wait:
            on_wait(HEAVY_WAIT_REASON)
        time.sleep(poll)


@contextmanager
def turn(on_wait: Callable[[str], None] | None = None, poll: float = POLL_SECONDS) -> Iterator[None]:
    """Hold the slot inside the ``with`` block, for heavy work that runs in a thread of this process.

    Such a thread is not a daemon: once the main thread has ended, a wait would keep the closing
    application alive until the other video is done. So the wait gives up then.
    """

    def waiting(reason: str) -> None:
        if not threading.main_thread().is_alive():
            raise RuntimeError("the application is closing")
        if on_wait:
            on_wait(reason)

    ensure_library_yield()
    slot = acquire_turn(on_wait=waiting, poll=poll)
    try:
        yield
    finally:
        slot.release()


def try_turn() -> FileLock | None:
    """The slot now, or None when heavy work is running or waiting. Never waits."""
    slot = _slot_lock()
    try:
        slot.acquire(timeout=0)
    except Timeout:
        return None
    if foreign_busy() is not None:
        slot.release()
        return None
    return slot


# --- library yield ----------------------------------------------------------------------

def _library_worker():
    """The library indexer of this process, if it runs here. Never imports it on its own."""
    module = sys.modules.get("vn.library.worker")
    return getattr(module, "_shared", None) if module else None


def yield_library_while_busy(interval: float = POLL_SECONDS, stop: threading.Event | None = None) -> None:
    """Pause the library indexer while heavy work runs (the old UI does the same around a render)."""
    stop = stop or _YIELD_STOP
    paused = None
    try:
        while not stop.is_set():
            busy = heavy_busy()
            worker = _library_worker()
            if busy and worker is not None and paused is None:
                paused = worker.priority()
                paused.__enter__()
            elif not busy and paused is not None:
                paused.__exit__(None, None, None)
                paused = None
            stop.wait(interval)
    finally:
        if paused is not None:
            paused.__exit__(None, None, None)


def ensure_library_yield() -> None:
    """Start the yield thread once per process. Called before a heavy start from this process."""
    global _YIELD_THREAD
    with _YIELD_LOCK:
        if _YIELD_THREAD is None or not _YIELD_THREAD.is_alive():
            _YIELD_THREAD = threading.Thread(target=yield_library_while_busy, name="studio-heavy-yield",
                                             daemon=True)
            _YIELD_THREAD.start()


# --- Studio Việt starts -----------------------------------------------------------------

def _request_dir() -> Path:
    from app.studio import background

    return background.jobs_root() / "vn-start-requests"


def start_vietnamese(queue: Any, run_id: str, kwargs: dict[str, Any], token: str = "") -> tuple[str, str]:
    """Start a Studio Việt video now, or queue it behind the heavy slot. Returns (state, run id).

    ``state`` is ``running`` when the worker took the render lock, ``queued`` when a deferred run
    was created. The deferred run holds the slot until the worker has taken the render lock, so no
    other studio heavy run can start in between. A token is passed only through the environment.
    """
    from app.studio import background

    ensure_library_yield()
    turn = try_turn()
    if turn is not None:
        try:
            started = queue.start(**kwargs)  # the queue names the run: its log file is the run id
            if started and queue.job is not None:
                run_id = queue.job["log"].stem
                _wait_taken(run_id)
        finally:
            turn.release()
        if started:
            return "running", run_id
        return "busy", run_id
    requests = _request_dir()
    requests.mkdir(parents=True, exist_ok=True)
    stored = dict(kwargs)
    if stored.get("api"):  # the key never goes to a file: it reaches the child through its environment
        base, model, _ = stored["api"]
        stored["api"] = [base, model]
    request = requests / f"{run_id}-{uuid.uuid4().hex[:6]}.json"
    request.write_text(json.dumps({"run_id": run_id, "kwargs": stored}, ensure_ascii=False), "utf-8")
    secret = {"MPT_HEAVY_VN_TOKEN": token} if token else None
    background.start(
        VN_ENGINE, str(kwargs.get("topic") or "Video tiếng Việt")[:120], [sys.executable, "-X", "utf8", "-m", "app.studio.heavy",
                                        "--vn-start", str(request)],
        workdir=background.ROOT, secret_env=secret, exclusive="gpu",
        facts={"run": run_id}, idempotency_key=f"vn:{run_id}",
    )
    return "queued", run_id


def _wait_taken(run_id: str) -> None:
    """Wait until the Studio Việt worker holds the render lock, or its job has finished."""
    from vn.paths import WORK

    done = Path(WORK) / "web_jobs" / f"{run_id}.done.json"
    deadline = time.time() + VN_TAKE_SECONDS
    time.sleep(0.2)
    while time.time() < deadline:
        if _held(Path(WORK) / "render.lock") or done.is_file():
            return
        time.sleep(0.5)


def deferred_folder(run_id: str) -> Path | None:
    """Folder of the deferred run for a Studio Việt run id, or None when it started at once."""
    from app.studio import background

    return background.find_by_key(VN_ENGINE, f"vn:{run_id}")


def deferred_state(run_id: str) -> str | None:
    """State of the deferred run for a Studio Việt run id, or None when there is none."""
    from app.studio import background

    folder = deferred_folder(run_id)
    return background.derive_state(folder) if folder else None


def _vn_child(request_path: Path) -> int:
    """Child of a deferred start: start the worker, wait until it holds the render lock, exit."""
    data = json.loads(request_path.read_text("utf-8"))
    request_path.unlink(missing_ok=True)
    token = os.environ.pop("MPT_HEAVY_VN_TOKEN", "")
    from vn.queue import Queue

    kwargs = dict(data["kwargs"])
    api = kwargs.get("api")
    if api:
        kwargs["api"] = (api[0], api[1], token)
    queue = Queue()
    started = queue.start(ident=data["run_id"], **kwargs)
    if not started:
        return 1
    _wait_taken(data["run_id"])
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="app.studio.heavy")
    parser.add_argument("--vn-start", type=Path, required=True)
    args = parser.parse_args(argv)
    return _vn_child(args.vn_start)


if __name__ == "__main__":
    raise SystemExit(main())
