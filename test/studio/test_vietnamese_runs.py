"""Studio Việt runs in the queue: state from the worker itself, stop, run again, remove. No model, no render."""

import json
import os
import subprocess
import sys
import time

import pytest
from filelock import FileLock

from app.studio import background, heavy
from app.studio.engines import vietnamese as engine
from vn import queue as vn_queue
from vn import runs

IDENT = "20261230-101010-abc123"


@pytest.fixture
def jobs(tmp_path, monkeypatch):
    folder = tmp_path / "work" / "web_jobs"
    folder.mkdir(parents=True)
    monkeypatch.setattr(engine, "_jobs_dir", lambda: folder)
    monkeypatch.setattr(engine, "_output_for", lambda ident: tmp_path / "outputs" / f"Video-{ident}.mp4")
    monkeypatch.setenv("MPT_STUDIO_JOBS", str(tmp_path / "jobs"))
    monkeypatch.setattr(vn_queue, "_SHARED", None)
    return folder


def _run(jobs, ident=IDENT, log="STEP plan\n", **request):
    (jobs / f"{ident}.log").write_text(log, "utf-8")
    if request is not None:
        runs.write_request(jobs, ident, {
            "topic": "Vì sao vàng tăng giá?", "voice": "Ly", "seconds": 20, "writer": "ollama", "script": "",
            "options": {"music": 21}, "created_at": time.time(), "pid": None, **request})
    return engine.VietnameseSource()


def _worker(jobs, ident=IDENT):
    """A worker that holds the alive lock and has a child of its own, in one process group."""
    code = (
        "import subprocess,sys,time\nfrom filelock import FileLock\n"
        "lock=FileLock(sys.argv[1]); lock.acquire()\n"
        "import os; open(sys.argv[1].replace('.alive.lock', f'.{os.getpid()}.claimed'), 'x').close()\n"
        "child=subprocess.Popen([sys.executable,'-c','import time; time.sleep(60)'])\n"
        "print(child.pid, flush=True); time.sleep(60)\n"
    )
    process = subprocess.Popen([sys.executable, "-c", code, str(jobs / f"{ident}.alive.lock")],
                               stdout=subprocess.PIPE, text=True, start_new_session=os.name != "nt")
    return process, int(process.stdout.readline())


def _gone(pid, seconds=5.0):
    from app.studio.launcher import pid_alive

    deadline = time.time() + seconds
    while time.time() < deadline:
        if not pid_alive(pid):
            return True
        time.sleep(0.1)
    return False


# --- state ------------------------------------------------------------------------------

def test_running_is_the_lock_not_a_quiet_log(jobs):
    source = _run(jobs, log="STEP plan\nSTEP voice\n", created_at=time.time() - 7200, pid=1)
    old = time.time() - 7200
    os.utime(jobs / f"{IDENT}.log", (old, old))
    with FileLock(str(jobs / f"{IDENT}.alive.lock")):
        job = source.get(IDENT)
        assert (job.state, job.can_cancel, job.can_retry, job.can_delete) == ("running", True, False, False)
        assert job.stage == "Đang tạo giọng đọc" and job.progress is None
        assert [s.state for s in job.stages] == ["done", "done", "running", "pending", "pending", "pending"]
        assert job.title == "Vì sao vàng tăng giá?" and job.elapsed > 7000
    job = source.get(IDENT)
    assert (job.state, job.can_cancel, job.can_retry, job.can_delete) == ("interrupted", False, True, True)


def test_a_worker_that_dies_while_loading_is_interrupted_at_once(jobs):
    dead = subprocess.Popen([sys.executable, "-c", ""])
    dead.wait()
    assert _run(jobs, pid=dead.pid).get(IDENT).state == "interrupted"
    assert _run(jobs, pid=os.getpid()).get(IDENT).state == "running"  # still loading its libraries


def test_runs_without_a_request_file_keep_the_old_rule(jobs):
    (jobs / f"{IDENT}.log").write_text("STEP plan\n", "utf-8")
    source = engine.VietnameseSource()
    job = source.get(IDENT)
    assert job.state == "running" and not job.can_cancel  # started by an older version: no pid to stop
    old = time.time() - 900
    os.utime(jobs / f"{IDENT}.log", (old, old))
    job = source.get(IDENT)
    assert job.state == "interrupted" and not job.can_retry


@pytest.mark.parametrize("metadata", [None, {"duration": 12.75}])
def test_finished_video_metadata_is_read_once(jobs, tmp_path, monkeypatch, metadata):
    from app.studio.contracts import MediaRef

    source = engine.VietnameseSource()
    (jobs / f"{IDENT}.log").touch()
    runs.write_result(jobs, IDENT, {"ok": True, "seconds": 37})
    output = tmp_path / "outputs" / f"Video-{IDENT}.mp4"
    output.parent.mkdir()
    output.touch()
    calls = []
    monkeypatch.setattr(engine, "media_ref", lambda root, name: MediaRef(
        url="/video", download="/download", kind="video", name=name, mime="video/mp4"))
    known = {}

    def probe(path):
        calls.append(path)
        known.update(metadata or {})
        return metadata

    monkeypatch.setattr(engine.thumbs, "probe", probe)
    monkeypatch.setattr(engine.thumbs, "cached_probe", lambda path: dict(known) or None)
    first = source.get(IDENT)  # never waits for ffprobe
    assert first.elapsed == 37 and first.outputs[0].duration is None
    for _ in range(100):
        if calls and str(output) not in engine.thumbs._warming:
            break
        time.sleep(0.02)
    for _ in range(2):
        assert source.get(IDENT).outputs[0].duration == (12.75 if metadata else None)
    assert calls == [output]


def test_done_needs_the_video_and_is_never_deletable(jobs, tmp_path):
    source = _run(jobs)
    runs.write_result(jobs, IDENT, {"ok": True})
    assert source.get(IDENT).state == "failed"  # the result says ok but there is no video
    (tmp_path / "outputs").mkdir()
    (tmp_path / "outputs" / f"Video-{IDENT}.mp4").write_bytes(b"x")
    job = source.get(IDENT)
    assert job.state == "done" and not job.can_delete and not job.can_retry
    with pytest.raises(RuntimeError):
        source.delete(IDENT)
    assert (jobs / f"{IDENT}.log").is_file()


# --- stop -------------------------------------------------------------------------------

@pytest.mark.skipif(os.name == "nt", reason="process groups; Windows uses taskkill /T")
def test_cancel_stops_the_worker_and_its_children(jobs):
    process, child = _worker(jobs)
    try:
        source = _run(jobs, pid=process.pid)
        assert source.get(IDENT).state == "running"
        job = source.cancel(IDENT)
        process.wait(timeout=5)
        assert job.state == "cancelled" and job.can_retry and job.problem is None
        assert _gone(child)
        assert json.loads((jobs / f"{IDENT}.done.json").read_text("utf-8")) == {"ok": False, "cancelled": True}
    finally:
        if process.poll() is None:
            background.kill_tree(process.pid, force=True)


def test_cancel_of_an_ended_run_touches_no_process(jobs, monkeypatch):
    source = _run(jobs, pid=os.getpid(), created_at=time.time() - 9999)
    monkeypatch.setattr(background, "kill_tree", lambda *a, **k: pytest.fail("the pid may belong to someone else"))
    assert source.cancel(IDENT).state == "interrupted"
    runs.write_result(jobs, IDENT, {"ok": False})
    assert source.cancel(IDENT).state == "failed"


# --- run again --------------------------------------------------------------------------

def test_retry_starts_the_same_request_as_a_new_run(jobs, monkeypatch):
    source = _run(jobs, review=True, fresh=True)
    runs.write_result(jobs, IDENT, {"ok": False})
    seen = {}

    def start(queue, run_id, kwargs, token=""):
        seen.update(kwargs, token=token)
        _run(jobs, run_id)
        return "running", run_id

    monkeypatch.setattr(heavy, "start_vietnamese", start)
    job = source.retry(IDENT)
    assert job.id != f"vietnamese:{IDENT}" and job.state == "running"
    assert seen == dict(topic="Vì sao vàng tăng giá?", voice="Ly", seconds=20, options={"music": 21}, review=True,
                        fresh=True, hermes=False, script="", api=None, codex=False, token="")
    assert source.get(IDENT).state == "failed"  # the old run stays in the history


@pytest.mark.parametrize("writer, script, allowed", [
    ("ollama", "", True), ("openai", "", False), ("codex", "", False), ("openai", "Lời của tôi.", True)])
def test_a_writer_that_may_cost_money_is_never_run_again_by_itself(jobs, monkeypatch, writer, script, allowed):
    source = _run(jobs, writer=writer, script=script)
    runs.write_result(jobs, IDENT, {"ok": False})
    job = source.get(IDENT)
    assert job.can_retry is allowed
    if not allowed:
        assert "tính phí" in job.problem.hint
        monkeypatch.setattr(heavy, "start_vietnamese", lambda *a, **k: pytest.fail("must not start"))
        with pytest.raises(PermissionError):
            source.retry(IDENT)


def test_busy_queue_is_said_in_plain_words(jobs, monkeypatch):
    from fastapi.testclient import TestClient

    from app.asgi import app

    _run(jobs)
    runs.write_result(jobs, IDENT, {"ok": False})
    monkeypatch.setattr(heavy, "start_vietnamese", lambda queue, run_id, kwargs, token="": ("busy", run_id))
    answer = TestClient(app, base_url="http://127.0.0.1").post(f"/api/v1/studio/jobs/vietnamese:{IDENT}/retry")
    assert answer.status_code == 409 and answer.json()["data"]["code"] == "busy"


# --- waiting for a turn -----------------------------------------------------------------

def _wait(what, seconds=15.0):
    deadline = time.time() + seconds
    while time.time() < deadline:
        if what():
            return True
        time.sleep(0.1)
    return False


def test_a_waiting_video_has_its_own_id_and_can_be_stopped_and_started_again(jobs, tmp_path, monkeypatch):
    foreign = tmp_path / "render.lock"
    monkeypatch.setenv("MPT_STUDIO_HEAVY_LOCKS", str(foreign))
    source = engine.VietnameseSource()
    kwargs = dict(topic="Biển", voice="Ly", seconds=20, api=None, options={}, script="", codex=False)
    with FileLock(str(foreign)):
        state, ident = heavy.start_vietnamese(vn_queue.shared_queue(), background.new_run_id(), kwargs)
        assert state == "queued"
        assert _wait(lambda: source.get(ident).stage == heavy.HEAVY_WAIT_REASON)
        job = source.get(ident)
        assert (job.id, job.engine, job.state, job.title) == (f"vietnamese:{ident}", "vietnamese", "queued", "Biển")
        assert [j.id for j in source.list()] == [job.id]
        job = source.cancel(ident)
        assert job.state == "cancelled" and job.can_retry
        again = source.retry(ident)
        assert again.state == "queued" and again.id != job.id and again.title == "Biển"
        assert source.cancel(again.id.split(":", 1)[1]).state == "cancelled"
        source.delete(ident)
        assert source.get(ident) is None


def test_a_waiting_paid_request_is_not_run_again(jobs, tmp_path, monkeypatch):
    foreign = tmp_path / "render.lock"
    monkeypatch.setenv("MPT_STUDIO_HEAVY_LOCKS", str(foreign))
    source = engine.VietnameseSource()
    kwargs = dict(topic="Biển", voice="Ly", seconds=20, api=None, options={}, script="", codex=True)
    with FileLock(str(foreign)):
        _, ident = heavy.start_vietnamese(vn_queue.shared_queue(), background.new_run_id(), kwargs)
        job = source.cancel(ident)  # at once, before the supervisor has loaded
        assert job.state == "cancelled" and not job.can_retry
        with pytest.raises(PermissionError):
            source.retry(ident)


# --- the queue writes the request -------------------------------------------------------

def test_the_queue_writes_the_request_without_key_or_address(jobs, tmp_path, monkeypatch):
    monkeypatch.setattr(vn_queue, "JOBS", jobs)
    monkeypatch.setattr(vn_queue, "WORK", tmp_path / "work")
    monkeypatch.setattr(vn_queue, "OUTPUT", tmp_path / "outputs")
    started = {}

    class Process:
        pid = 4321
        stdin = None

        def __init__(self, cmd, **kwargs):
            started.update(kwargs, cmd=cmd)

        def poll(self):
            return None

    monkeypatch.setattr(vn_queue.subprocess, "Popen", Process)
    queue = vn_queue.Queue()
    assert queue.start("Biển", "Ly", 20, api=("https://x.example/v1", "m", "SECRET-KEY"), ident=IDENT)
    text = runs.request_path(jobs, IDENT).read_text("utf-8")
    assert "SECRET-KEY" not in text and "x.example" not in text
    request = json.loads(text)
    assert (request["pid"], request["writer"], request["model"], request["topic"]) == (4321, "openai", "m", "Biển")
    assert started["start_new_session"] is (os.name != "nt")
    assert started["env"]["MPT_VN_CLAIM"] == "1"
    assert runs.pending(jobs, IDENT).is_file()


def test_reused_pid_is_never_signalled(jobs, monkeypatch):
    from app.studio.errors import StudioError

    source = _run(jobs, pid=os.getpid())  # a living process, but nothing says that it is the worker
    monkeypatch.setattr(background, "kill_tree", lambda *a, **kw: pytest.fail("unverified worker"))
    with pytest.raises(StudioError):
        source.cancel(IDENT)
    (jobs / f"{IDENT}.{os.getpid()}.claimed").touch()  # a claim without the lock: that worker is gone
    with pytest.raises(StudioError):
        source.cancel(IDENT)


def test_stop_reaches_the_worker_that_claimed_not_the_pid_of_the_queue(jobs):
    """In a Windows venv python.exe starts a second python: the queue knows only the first pid."""
    process, child = _worker(jobs)
    source = _run(jobs, pid=1)
    assert source.cancel(IDENT).state == "cancelled"
    process.wait(timeout=5)
    assert _gone(child)


def test_stop_before_imports_withdraws_start_even_if_history_is_removed(jobs, monkeypatch):
    import io
    from vn import jobs as worker

    source = _run(jobs, pid=os.getpid())
    runs.pending(jobs, IDENT).touch()
    monkeypatch.setattr(background, "kill_tree", lambda *a, **kw: pytest.fail("startup must not signal"))
    assert source.cancel(IDENT).state == "cancelled"
    assert not runs.pending(jobs, IDENT).exists()
    source.delete(IDENT)
    monkeypatch.setenv("MPT_VN_CLAIM", "1")
    monkeypatch.setenv("MPT_VN_REPORT", str(jobs / f"{IDENT}.qc.json"))
    monkeypatch.setattr(sys, "stdin", io.StringIO())
    worker.serve()
    assert not (jobs / f"{IDENT}.log").exists()


def test_worker_is_live_before_engine_imports(jobs, monkeypatch):
    import builtins
    from vn import jobs as worker

    source = _run(jobs, pid=os.getpid(), created_at=time.time() - 999)
    runs.pending(jobs, IDENT).touch()
    monkeypatch.setenv("MPT_VN_CLAIM", "1")
    monkeypatch.setenv("MPT_VN_REPORT", str(jobs / f"{IDENT}.qc.json"))
    original = builtins.__import__

    def intercept(name, globals=None, locals=None, fromlist=(), level=0):
        if level and "run" in (fromlist or ()):
            job = source.get(IDENT)
            assert job.state == "running" and not job.can_delete
            assert runs.worker_pid(jobs, IDENT) == os.getpid()
            raise ImportError("engine unavailable")
        return original(name, globals, locals, fromlist, level)

    monkeypatch.setattr(builtins, "__import__", intercept)
    with pytest.raises(ImportError, match="engine unavailable"):
        worker.serve()


def test_local_report_and_queue_agree_when_video_is_missing(jobs, monkeypatch):
    from app.studio.create import local

    source = _run(jobs)
    runs.write_result(jobs, IDENT, {"ok": True})
    monkeypatch.setattr(local, "_engine_paths", lambda: (jobs.parent.parent, jobs.parent))
    monkeypatch.setattr(local, "_idem_load", dict)
    report = local.report(IDENT)
    assert report.state == "failed" and report.video is None
    assert report.stage_label == source.get(IDENT).problem.message
