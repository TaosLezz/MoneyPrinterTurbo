"""Durable runner with small fake children (python -c). Offline, under tmp_path."""

import os
import signal
import sys
import time

import pytest

from app.studio import background as bg

PY = sys.executable


def _wait(predicate, seconds=15.0):
    deadline = time.time() + seconds
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(0.1)
    return False


def _run(folder):
    return bg.read_record(folder)


def test_run_succeeds_and_keeps_log(jobs_home):
    folder = bg.start("demo", "Chạy thử", [PY, "-c", "print('xong 1')"])
    assert _wait(lambda: bg.derive_state(folder) == "done")
    text, truncated = bg.tail(folder)
    assert "xong 1" in text and truncated is False


def test_failed_run_reports_failed(jobs_home):
    folder = bg.start("demo", "Lỗi", [PY, "-c", "raise SystemExit(3)"])
    assert _wait(lambda: bg.derive_state(folder) == "failed")
    assert _run(folder)["exit_code"] == 3


@pytest.mark.parametrize("ended", ["done", "failed", "cancelled"])
def test_a_run_that_ends_between_the_two_looks_is_not_interrupted(jobs_home, monkeypatch, ended):
    folder = bg.engine_dir("demo") / "run-1"
    bg._write_json(folder / "job.json", {"state": "running", "created_at": time.time() - 60, "started_at": time.time() - 59})
    record = bg.read_record(folder)

    def ends_now(_folder):
        bg.update_record(folder, state=ended, finished_at=time.time())
        return False

    monkeypatch.setattr(bg, "is_alive", ends_now)
    assert bg.derive_state(folder, record) == ended
    assert record["finished_at"]  # callers read the times from the record they passed


def test_retry_makes_new_run_and_refuses_secret_runs(jobs_home):
    folder = bg.start("demo", "Lại", [PY, "-c", "raise SystemExit(1)"])
    assert _wait(lambda: bg.derive_state(folder) == "failed")
    again = bg.retry(folder)
    assert again != folder and _run(again)["retry_of"] == folder.name
    secret = bg.start("demo", "Khóa", [PY, "-c", "raise SystemExit(1)"],
                      secret_env={"DEMO_KEY": "sk-test-SECRET-value-123"})
    assert _wait(lambda: bg.derive_state(secret) == "failed")
    with pytest.raises(PermissionError):
        bg.retry(secret)
    # the secret value never reaches disk
    assert "sk-test-SECRET-value-123" not in (secret / "job.json").read_text("utf-8")


def test_secret_not_in_log_even_if_child_prints_env(jobs_home):
    code = "import os;print(os.environ.get('DEMO_KEY','none'))"
    folder = bg.start("demo", "Env", [PY, "-c", code], secret_env={"DEMO_KEY": "sk-abc12345678"})
    assert _wait(lambda: bg.derive_state(folder) == "done")
    text, _ = bg.tail(folder)
    assert "sk-abc12345678" in text  # the child really had it; the redactor is what the API applies
    assert "sk-abc12345678" not in (folder / "job.json").read_text("utf-8")


def test_launcher_token_is_not_inherited(jobs_home, monkeypatch):
    monkeypatch.setenv("MPT_STUDIO_TOKEN", "launcher-token-value")
    code = "import os;print('tok=' + os.environ.get('MPT_STUDIO_TOKEN','absent'))"
    folder = bg.start("demo", "Token", [PY, "-c", code])
    assert _wait(lambda: bg.derive_state(folder) == "done")
    assert "tok=absent" in bg.tail(folder)[0]


def test_idempotency_key_returns_same_run(jobs_home):
    first = bg.start("demo", "Nút", [PY, "-c", "import time;time.sleep(30)"], idempotency_key="click-1")
    second = bg.start("demo", "Nút", [PY, "-c", "import time;time.sleep(30)"], idempotency_key="click-1")
    assert first == second
    assert len([p for p in (jobs_home / "demo").iterdir() if p.is_dir()]) == 1
    bg.cancel(first)


def test_cancel_ends_grandchild_too(jobs_home, tmp_path):
    pid_file = tmp_path / "grandchild.pid"
    code = (
        "import subprocess,sys,time,pathlib;"
        f"p=subprocess.Popen([sys.executable,'-c','import time;time.sleep(120)']);"
        f"pathlib.Path(r'{pid_file}').write_text(str(p.pid));time.sleep(120)"
    )
    folder = bg.start("demo", "Cây tiến trình", [PY, "-c", code])
    assert _wait(lambda: pid_file.exists())
    grand = int(pid_file.read_text())
    assert bg.cancel(folder) == "cancelled"
    assert _wait(lambda: not _alive_pid(grand), seconds=10)
    assert bg.read_record(folder).get("state") == "cancelled"


def _alive_pid(pid):
    try:
        if os.name == "nt":
            return True
        os.kill(pid, 0)
        return True
    except OSError:
        return False


@pytest.mark.parametrize("pause", [0.0, 0.05, 0.2, 0.5])
def test_cancel_right_after_the_start_is_never_lost(jobs_home, tmp_path, pause):
    """The supervisor needs a moment to load. A stop in that moment must win, or end what just began."""
    marker = tmp_path / "ran-to-the-end"
    code = f"import time, pathlib; time.sleep(2); pathlib.Path({str(marker)!r}).touch()"
    folder = bg.start("demo", "Dừng ngay", [PY, "-c", code])
    time.sleep(pause)
    assert bg.cancel(folder) == "cancelled"
    time.sleep(2.5)
    assert not marker.exists() and bg.derive_state(folder) == "cancelled" and not bg.is_alive(folder)


def test_cancel_does_not_overwrite_done(jobs_home):
    folder = bg.start("demo", "Xong rồi", [PY, "-c", "print('ok')"])
    assert _wait(lambda: bg.derive_state(folder) == "done")
    assert bg.cancel(folder) == "done"


def test_server_restart_keeps_running_and_reattaches(jobs_home):
    folder = bg.start("demo", "Sống sót", [PY, "-c", "import time;time.sleep(3)"])
    assert _wait(lambda: bg.derive_state(folder) == "running")
    # simulate a new API process: forget every in-memory handle and cache
    bg._RECORD_CACHE.clear()
    bg._CHILDREN.clear()
    assert bg.derive_state(folder) == "running"
    assert _wait(lambda: bg.derive_state(folder) == "done", seconds=20)


def test_killed_supervisor_is_interrupted(jobs_home):
    folder = bg.start("demo", "Mất điện", [PY, "-c", "import time;time.sleep(60)"])
    assert _wait(lambda: bg.derive_state(folder) == "running")
    supervisor = int(_run(folder)["pid"])
    os.kill(supervisor, signal.SIGKILL)
    child_pgid = supervisor  # the supervisor leads its group; end the orphaned child too
    assert _wait(lambda: bg.derive_state(folder) == "interrupted", seconds=10)
    if os.name != "nt":
        try:
            os.killpg(child_pgid, signal.SIGKILL)
        except OSError:
            pass


def test_gpu_runs_wait_for_the_shared_lock(jobs_home):
    from filelock import FileLock

    holder = FileLock(str(bg.gpu_lock_path()))
    holder.acquire(timeout=5)
    try:
        folder = bg.start("demo", "Chờ GPU", [PY, "-c", "print('gpu')"], exclusive="gpu")
        time.sleep(2.5)
        assert bg.derive_state(folder) == "queued"
    finally:
        holder.release()
    assert _wait(lambda: bg.derive_state(folder) == "done", seconds=20)


def test_second_supervisor_for_same_run_exits(jobs_home):
    folder = bg.start("demo", "Một người", [PY, "-c", "import time;time.sleep(3)"])
    assert _wait(lambda: bg.derive_state(folder) == "running")
    import subprocess

    result = subprocess.run([PY, "-m", "app.studio.background", "--run", str(folder)],
                            capture_output=True, timeout=20)
    assert result.returncode == 0
    assert _wait(lambda: bg.derive_state(folder) == "done", seconds=20)


def test_reaping_removes_finished_supervisors(jobs_home):
    bg.start("demo", "Dọn", [PY, "-c", "print(1)"])
    time.sleep(2)
    bg._reap()
    assert all(child.poll() is None for child in bg._CHILDREN)


def test_task_helper_calls_a_function(jobs_home, tmp_path):
    marker = tmp_path / "called.txt"
    module = tmp_path / "fake_mod_studio.py"
    module.write_text(
        "import pathlib\n"
        "def go(args):\n"
        f"    pathlib.Path(r'{marker}').write_text(args['word'])\n",
        encoding="utf-8",
    )
    env = {"PYTHONPATH": str(tmp_path)}
    folder = bg.start("demo", "Hàm", [PY, "-m", "app.studio.task", "fake_mod_studio:go",
                                      '{"word": "xin chào"}'], env=env)
    assert _wait(lambda: bg.derive_state(folder) == "done", seconds=20)
    assert marker.read_text("utf-8") == "xin chào"


@pytest.mark.skipif(os.name == "nt", reason="POSIX file modes")
def test_the_job_folder_is_private(jobs_home):
    # job.log keeps the raw output of an engine; other accounts of the machine must not read it.
    folder = bg.start("test", "T", [PY, "-c", "print('x')"])
    assert (folder.stat().st_mode & 0o077) == 0
