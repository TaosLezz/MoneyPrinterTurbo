"""One heavy-work policy across processes: offline, with fake jobs and real file locks.

Holders are small child processes that take the same file lock the engines take. A holder that
is killed (SIGKILL) must release its lock at once, like an engine that crashes.
"""

import json
import os
import signal
import subprocess
import sys
import threading
import time
from contextlib import contextmanager

import pytest

from app.studio import background as bg
from app.studio import heavy

PY = sys.executable
HOLD = (
    "import sys, time\n"
    "from filelock import FileLock\n"
    "lock = FileLock(sys.argv[1])\n"
    "lock.acquire()\n"
    "print('held', flush=True)\n"
    "time.sleep(float(sys.argv[2]))\n"
)


def _wait(predicate, seconds=30.0):
    deadline = time.time() + seconds
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(0.1)
    return False


def _holder(path, seconds):
    """A child process that holds ``path``. Returns once it has the lock."""
    proc = subprocess.Popen([PY, "-c", HOLD, str(path), str(seconds)],
                            stdout=subprocess.PIPE, text=True, start_new_session=True)
    assert proc.stdout.readline().strip() == "held"
    return proc


@pytest.fixture
def foreign(tmp_path, monkeypatch, jobs_home):
    """One foreign render lock, as the old UI would hold it. Only this file is respected."""
    lock_file = tmp_path / "vn-work" / "render.lock"
    monkeypatch.setenv("MPT_STUDIO_HEAVY_LOCKS", str(lock_file))
    return lock_file


@pytest.fixture(autouse=True)
def _no_yield_thread(monkeypatch):
    monkeypatch.setattr(heavy, "ensure_library_yield", lambda: None)


def _kill(proc):
    if proc.poll() is None:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            proc.kill()
    proc.wait(timeout=10)


def test_foreign_lock_is_seen_and_released(foreign):
    assert heavy.foreign_busy() is None
    proc = _holder(foreign, 30)
    try:
        assert heavy.foreign_busy() == "render.lock"
        assert heavy.heavy_busy() is True
    finally:
        _kill(proc)
    assert _wait(lambda: heavy.foreign_busy() is None, 10)


def test_probing_never_deletes_a_lock_file(foreign):
    foreign.parent.mkdir(parents=True)
    foreign.write_bytes(b"")
    heavy.foreign_busy()
    assert foreign.exists()


def test_heavy_run_waits_for_foreign_lock_then_runs(jobs_home, foreign):
    proc = _holder(foreign, 60)
    try:
        folder = bg.start("demo", "Chờ", [PY, "-c", "print('ok')"], exclusive="gpu")
        assert _wait(lambda: bg.read_record(folder).get("wait_reason") == heavy.HEAVY_WAIT_REASON, 15)
        assert bg.derive_state(folder) == "queued"
        assert bg.read_record(folder)["wait_reason"] == heavy.HEAVY_WAIT_REASON
    finally:
        _kill(proc)  # the old UI "crashes" while its render is running
    assert _wait(lambda: bg.derive_state(folder) == "done", 30)
    assert bg.read_record(folder)["wait_reason"] == ""


def test_light_run_is_not_blocked_by_a_render(jobs_home, foreign):
    proc = _holder(foreign, 60)
    try:
        folder = bg.start("demo", "Nhẹ", [PY, "-c", "print('light')"])  # no exclusive: light work
        assert _wait(lambda: bg.derive_state(folder) == "done", 30)
    finally:
        _kill(proc)


def test_queued_run_shows_the_reason_as_stage(jobs_home, foreign, monkeypatch):
    from app.studio.engines import background as engine_adapter

    proc = _holder(foreign, 60)
    try:
        folder = bg.start("demo", "Chờ", [PY, "-c", "print('ok')"], exclusive="gpu")
        assert _wait(lambda: bg.read_record(folder).get("wait_reason"), 15)
        source = engine_adapter.BackgroundSource("demo", "Demo")
        job = source.get(folder.name)
        assert job.state == "queued"
        assert job.stage == heavy.HEAVY_WAIT_REASON
    finally:
        _kill(proc)
        bg.cancel(folder)


def test_heavy_runs_never_overlap_across_processes(jobs_home, tmp_path):
    """Three supervisors race for the slot. Each fake render writes its start and end time."""
    log = tmp_path / "renders.log"
    code = (
        "import os, sys, time\n"
        "log = os.environ['FAKE_LOG']\n"
        "name = sys.argv[1]\n"
        "open(log, 'a').write(f'{name} start {time.time()}\\n')\n"
        "time.sleep(1.0)\n"
        "open(log, 'a').write(f'{name} end {time.time()}\\n')\n"
    )
    folders = [
        bg.start("demo", f"r{i}", [PY, "-c", code, f"r{i}"], env={"FAKE_LOG": str(log)}, exclusive="gpu")
        for i in range(3)
    ]
    assert _wait(lambda: all(bg.derive_state(f) == "done" for f in folders), 60)
    spans = {}
    for line in log.read_text("utf-8").splitlines():
        name, kind, stamp = line.split()
        spans.setdefault(name, {})[kind] = float(stamp)
    ordered = sorted(spans.values(), key=lambda s: s["start"])
    assert len(ordered) == 3
    for before, after in zip(ordered, ordered[1:]):
        assert after["start"] >= before["end"] - 0.05


def test_holder_crash_releases_the_slot(jobs_home, foreign):
    """A process that holds the slot and dies (SIGKILL) must not block the next heavy run."""
    slot = bg.gpu_lock_path()
    slot.parent.mkdir(parents=True, exist_ok=True)
    crashing = _holder(slot, 600)
    try:
        folder = bg.start("demo", "Sau khi sập", [PY, "-c", "print('after crash')"], exclusive="gpu")
        assert _wait(lambda: bg.read_record(folder).get("wait_reason"), 15)
        assert bg.derive_state(folder) == "queued"
        os.killpg(crashing.pid, signal.SIGKILL)
        crashing.wait(timeout=10)
        assert _wait(lambda: bg.derive_state(folder) == "done", 30)
    finally:
        _kill(crashing)


def test_crashed_foreign_holder_releases_the_render_lock(jobs_home, foreign):
    proc = _holder(foreign, 600)
    folder = bg.start("demo", "Sau khi sập render", [PY, "-c", "print('next')"], exclusive="gpu")
    assert _wait(lambda: bg.read_record(folder).get("wait_reason"), 15)
    os.killpg(proc.pid, signal.SIGKILL)
    proc.wait(timeout=10)
    assert _wait(lambda: bg.derive_state(folder) == "done", 30)


def test_try_turn_refuses_while_slot_is_held_elsewhere(jobs_home, foreign):
    slot = bg.gpu_lock_path()
    slot.parent.mkdir(parents=True, exist_ok=True)
    proc = _holder(slot, 60)
    try:
        assert heavy.try_turn() is None
    finally:
        _kill(proc)
    turn = heavy.try_turn()
    assert turn is not None
    turn.release()


def test_try_turn_refuses_while_foreign_render_runs(jobs_home, foreign):
    proc = _holder(foreign, 60)
    try:
        assert heavy.try_turn() is None
    finally:
        _kill(proc)


def test_no_foreign_lock_means_no_wait(jobs_home, monkeypatch, tmp_path):
    monkeypatch.setenv("MPT_STUDIO_HEAVY_LOCKS", "")
    folder = bg.start("demo", "Trống", [PY, "-c", "print('free')"], exclusive="gpu")
    assert _wait(lambda: bg.derive_state(folder) == "done", 30)


def test_creative_runs_are_heavy_by_default(jobs_home, foreign):
    proc = _holder(foreign, 60)
    try:
        folder = bg.start("creative", "Phim", [PY, "-c", "print('film')"], idempotency_key="k1")
        assert _wait(lambda: bg.read_record(folder).get("wait_reason"), 15)
        assert bg.read_record(folder)["exclusive"] == "gpu"
    finally:
        _kill(proc)
        bg.cancel(folder)


@contextmanager
def _fake_library(calls):
    """A stand-in library worker: records when the indexer is asked to step back."""
    from contextlib import contextmanager as cm

    class Worker:
        @cm
        def priority(self):
            calls.append(("enter", "lib"))
            try:
                yield
            finally:
                calls.append(("exit", "lib"))

    module = type(sys)("vn.library.worker")
    module._shared = Worker()
    previous = sys.modules.get("vn.library.worker")
    sys.modules["vn.library.worker"] = module
    try:
        yield calls
    finally:
        if previous is None:
            sys.modules.pop("vn.library.worker", None)
        else:
            sys.modules["vn.library.worker"] = previous


def test_library_pauses_while_heavy_work_runs(jobs_home, foreign):
    calls = []
    stop = threading.Event()
    with _fake_library(calls):
        worker = threading.Thread(target=heavy.yield_library_while_busy,
                                  kwargs={"interval": 0.05, "stop": stop}, daemon=True)
        worker.start()
        try:
            assert calls == []
            proc = _holder(foreign, 60)
            assert _wait(lambda: ("enter", "lib") in calls, 10)
            _kill(proc)
            assert _wait(lambda: ("exit", "lib") in calls, 10)
        finally:
            stop.set()
            worker.join(timeout=5)
    assert calls[0] == ("enter", "lib") and calls[-1] == ("exit", "lib")


def test_vietnamese_start_is_deferred_and_keeps_the_run_id(jobs_home, foreign, tmp_path):
    class FakeQueue:
        job = None

        def start(self, **kwargs):  # must not be reached while the render runs elsewhere
            raise AssertionError("the queue must wait")

    proc = _holder(foreign, 60)
    try:
        state, run_id = heavy.start_vietnamese(
            FakeQueue(), "20261230-000000-abc123",
            dict(topic="t", voice="v", seconds=30, api=("https://x.example/v1", "m", "SECRET-KEY")),
            token="SECRET-KEY",
        )
        assert state == "queued" and run_id == "20261230-000000-abc123"
        folder = bg.find_by_key(heavy.VN_ENGINE, f"vn:{run_id}")
        assert folder is not None
        assert _wait(lambda: bg.read_record(folder).get("wait_reason"), 15)
        assert heavy.deferred_state(run_id) == "queued"
        # the key never reaches a file under the jobs root
        stored = list((bg.jobs_root() / "vn-start-requests").glob("*.json"))
        assert stored and all("SECRET-KEY" not in p.read_text("utf-8") for p in stored)
        assert "SECRET-KEY" not in (folder / "job.json").read_text("utf-8")
        assert bg.read_record(folder)["has_secret"] is True
    finally:
        _kill(proc)
        bg.cancel(folder)


def test_vietnamese_child_starts_the_worker_with_the_token_from_env(tmp_path, monkeypatch):
    calls = {}

    class FakeQueue:
        job = None

        def start(self, **kwargs):
            calls.update(kwargs)
            return True

    request = tmp_path / "req.json"
    request.write_text(json.dumps({"run_id": "rid", "kwargs": {
        "topic": "t", "voice": "v", "seconds": 30, "api": ["https://x.example/v1", "m"],
    }}), "utf-8")
    monkeypatch.setenv("MPT_HEAVY_VN_TOKEN", "TOKEN-VALUE")
    monkeypatch.setattr(heavy, "_wait_taken", lambda run_id: None)
    import vn.queue as vq

    monkeypatch.setattr(vq, "Queue", FakeQueue)
    assert heavy.main(["--vn-start", str(request)]) == 0
    assert calls["ident"] == "rid"
    assert calls["api"] == ("https://x.example/v1", "m", "TOKEN-VALUE")
    assert "MPT_HEAVY_VN_TOKEN" not in os.environ
    assert not request.exists()
