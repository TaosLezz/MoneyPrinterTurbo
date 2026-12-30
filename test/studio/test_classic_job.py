"""Classic videos in the queue: stages, log, failure text, the heavy slot and the finished folder. Offline."""

import threading
import time
from contextlib import contextmanager
from functools import partial

import pytest
from filelock import FileLock, Timeout

from app.config import config
from app.models import const
from app.models.schema import VideoParams
from app.services import state as sm
from app.services import webui_task
from app.studio import heavy, projects
from app.studio.classic.models import ClassicVideoRequest
from app.studio.engines import classic

TASK = "abcdef12-3456-7890-abcd-ef1234567890"
OTHER = "bbcdef12-3456-7890-abcd-ef1234567890"
REAL_CLASSIC_PROBE = heavy._classic_locks_held  # the fixture below replaces it
PROCESSING, DONE, FAILED = const.TASK_STATE_PROCESSING, const.TASK_STATE_COMPLETE, const.TASK_STATE_FAILED


def _wait(predicate, seconds=15.0):
    deadline = time.time() + seconds
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(0.02)
    return False


@pytest.fixture(autouse=True)
def store(tmp_path, monkeypatch, jobs_home):
    """An empty task store, task folders under tmp_path, no foreign lock, no desktop."""
    state = sm.MemoryState()
    monkeypatch.setattr(sm, "state", state)
    monkeypatch.setattr(classic, "_task_dir", lambda: tmp_path / "tasks")
    monkeypatch.setattr(webui_task.tm, "task_lock_directory", lambda: str(tmp_path / "tasks" / ".locks"))
    monkeypatch.setattr(webui_task, "_task_logs", {})
    monkeypatch.setattr(webui_task, "_active_submissions", {})  # tests with a fake task manager leave theirs behind
    monkeypatch.setattr(webui_task, "run_guard", None)
    monkeypatch.setattr(heavy, "ensure_library_yield", lambda: None)
    monkeypatch.setattr(heavy, "_classic_locks_held", lambda: False)
    monkeypatch.setenv("MPT_STUDIO_HEAVY_LOCKS", "")
    for name in ("MPT_DESKTOP", "MPT_OPEN_FOLDERS", "MPT_STUDIO_TOKEN", "SSH_CONNECTION"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(classic, "_owner", None)
    yield state
    if classic._owner:
        classic._owner.release()


def _job(**fields):
    sm.state.update_task(TASK, **fields)
    return classic.ClassicSource().get(TASK)


def _states(job):
    return {stage.key: stage.state for stage in job.stages}


# --- stages and times ------------------------------------------------------------------------

def test_waiting_task_is_queued_without_a_percentage():
    job = _job(state=PROCESSING, progress=0, video_subject="Biển", generation_submitted_at=1000.0,
               generation_activity={"phase": "queued"})
    assert (job.state, job.stage, job.progress) == ("queued", "Đang chờ đến lượt", None)
    assert job.title == "Biển" and job.created_at == 1000.0
    assert job.started_at is None and job.elapsed is None
    assert set(_states(job).values()) == {"pending"}


def test_running_task_shows_stages_skipped_ones_and_elapsed():
    job = _job(state=PROCESSING, progress=30, generation_started_at=time.time() - 65,
               generation_skipped_stages=["terms"],
               generation_activity={"phase": "audio", "pipeline_phase": "audio"})
    assert (job.state, job.stage, job.progress) == ("running", "Đang tạo giọng đọc", 0.3)
    assert _states(job) == {"preparing": "done", "script": "done", "terms": "skipped", "audio": "running",
                            "subtitle": "pending", "materials": "pending", "rendering": "pending"}
    assert 64 < job.elapsed < 80 and job.finished_at is None


def test_remote_phase_provider_check_age_and_id():
    activity = {"phase": "generating", "pipeline_phase": "materials", "provider": "ofox", "remote_id": "job-1",
                "confirmed_at": time.time() - 12}
    job = _job(state=PROCESSING, progress=42, generation_started_at=time.time(), generation_activity=activity)
    assert job.stage == "Dịch vụ đang tạo hình ảnh và video" and _states(job)["materials"] == "running"
    assert job.facts["Dịch vụ"] == "OfoxAI"
    assert job.facts["Dịch vụ trả lời lần cuối"] in ("12 giây trước", "13 giây trước")
    assert [item.value for item in job.remote_ids] == ["job-1"]
    retry = _job(state=PROCESSING, progress=42, generation_activity={**activity, "phase": "checking", "retrying": True})
    assert "đang hỏi lại" in retry.stage


def test_a_stored_remote_id_is_listed_once():
    job = _job(state=PROCESSING, progress=42, ofox_task_id="job-1",
               generation_activity={"phase": "generating", "provider": "ofox", "remote_id": "job-1"})
    assert [item.value for item in job.remote_ids] == ["job-1"]


def test_done_task_has_a_fixed_elapsed_time_and_the_finished_video_first(tmp_path, monkeypatch):
    folder = tmp_path / "tasks" / TASK
    folder.mkdir(parents=True)
    (folder / "final-1.mp4").write_bytes(b"1")
    (folder / "combined-1.mp4").write_bytes(b"2")
    from app.studio import media

    monkeypatch.setattr(media, "resolve", lambda key, rel: tmp_path / "tasks" / rel)
    job = _job(state=DONE, progress=100, generation_started_at=100.0, generation_finished_at=160.0,
               videos=[str(folder / "final-1.mp4")], combined_videos=[str(folder / "combined-1.mp4")])
    assert job.state == "done" and job.elapsed == 60.0 and job.progress == 1.0
    assert set(_states(job).values()) == {"done"}
    # The picture track (no voice, no subtitles) is not a second version; the project page lists it as a file.
    assert [item.name for item in job.outputs] == ["final-1.mp4"]


# --- log -------------------------------------------------------------------------------------

def test_log_is_redacted_cut_and_absent_after_a_restart(client):
    secret = "sk-" + "a" * 30
    _job(state=PROCESSING, progress=5, generation_activity={"phase": "script"})
    url = f"/api/v1/studio/jobs/classic:{TASK}"
    assert client.get(url).json()["has_log"] is False
    assert client.get(url + "/log").json() == {"text": "", "truncated": False}
    assert client.get("/api/v1/studio/jobs/classic:nobody/log").status_code == 404
    for line in ("first", f"key {secret} in /Users/someone/private/clip.mp4", "last"):
        webui_task._append_task_log(TASK, line)
    assert client.get(url).json()["has_log"] is True
    body = client.get(url + "/log?lines=2").json()
    assert body["truncated"] is True and body["text"].splitlines()[-1] == "last"
    assert secret not in body["text"] and "/Users/someone" not in body["text"] and "first" not in body["text"]


# --- failure ---------------------------------------------------------------------------------

def test_failure_is_plain_vietnamese_with_the_technical_text_apart():
    secret = "sk-" + "b" * 30
    job = _job(state=FAILED, progress=30, failed_stage="audio", error=f"HTTP 401 {secret} /Users/someone/a/b.mp3")
    assert job.state == "failed" and job.problem.code == "audio" and job.stage == ""
    assert job.problem.message == "Không tạo được giọng đọc." and job.problem.hint
    assert "HTTP" not in job.problem.message + job.problem.hint
    detail = job.facts["Chi tiết kỹ thuật"]
    assert "HTTP 401" in detail and secret not in detail and "/Users/someone" not in detail
    assert _states(job)["audio"] == "failed" and _states(job)["script"] == "done"
    assert job.can_retry is False


def test_failure_with_a_remote_task_warns_about_paying_twice():
    activity = {"phase": "checking", "pipeline_phase": "materials", "provider": "ofox", "remote_id": "job-9"}
    job = _job(state=FAILED, progress=42, failed_stage="materials", error="timeout", generation_activity=activity)
    assert "không trả tiền hai lần" in job.problem.hint
    sm.state.delete_task(TASK)
    assert "hai lần" not in _job(state=FAILED, progress=42, failed_stage="materials", error="x").problem.hint


@pytest.mark.parametrize("stage", ["pipeline", "webui_worker", "new-stage", None])
def test_unknown_failures_still_say_something(stage):
    assert _job(state=FAILED, progress=0, failed_stage=stage, error="x").problem.message


def test_named_errors_of_aigei_and_codex_are_translated():
    from app.services import aigei

    assert {f"aigei.{reason}" for reason in aigei._ERROR_MESSAGES} == set(classic._KEYED_FAILURES)
    job = _job(state=FAILED, progress=40, failed_stage="materials", error="x", error_key="aigei.balance")
    assert "không đủ xu" in job.problem.message
    job = _job(state=FAILED, progress=40, failed_stage="materials", error="x", error_key="codex.oauth.http_error",
               error_params={"status": 500})
    assert "HTTP 500" in job.problem.message


def test_changed_billing_settings_ask_for_a_new_confirmation():
    job = _job(state=FAILED, progress=0, failed_stage="preflight",
               error="Yir billing settings changed; confirm the charge again")
    assert "đã thay đổi" in job.problem.message


def test_every_failed_stage_of_the_pipeline_has_a_text():
    import re
    from pathlib import Path

    source = Path(webui_task.tm.__file__).read_text("utf-8")
    used = set(re.findall(r'_mark_task_failed\(\s*task_id,\s*"(\w+)"', source))
    assert used and used - set(classic._FAILURES) <= {"pipeline"}


def test_warnings_become_findings(tmp_path):
    (tmp_path / "tasks" / TASK).mkdir(parents=True)
    _job(state=DONE, progress=100, warnings=[
        {"code": "sonilo_bgm_failed", "video_index": 1}, {"code": "batch_materials_reused", "video_index": 2, "count": 3}])
    texts = [finding.text for finding in classic.ClassicSource().details(TASK).findings]
    assert "không có nhạc nền" in texts[0] and "dùng lại 3 cảnh" in texts[1]


# --- the heavy slot --------------------------------------------------------------------------

def _slot_free():
    lock = heavy._slot_lock()
    try:
        lock.acquire(timeout=0)
    except Timeout:
        return False
    lock.release()
    return True


@contextmanager
def _slot_taken():
    """Another heavy run holds the slot: a separate lock object in a separate thread."""
    release, held = threading.Event(), threading.Event()

    def hold():
        path = heavy.slot_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        with FileLock(str(path)):
            held.set()
            release.wait(30)

    thread = threading.Thread(target=hold, daemon=True)
    thread.start()
    assert held.wait(5)
    try:
        yield release.set
    finally:
        release.set()
        thread.join(5)


@pytest.fixture
def guarded(monkeypatch):
    """The Studio server's guard with a fast poll. ``tm.start`` is a fake that records the slot."""
    assert webui_task.run_guard is None
    monkeypatch.setattr(heavy, "turn", partial(heavy.turn, poll=0.05))
    seen = []

    def start(task_id, **_):
        seen.append((task_id, _slot_free()))
        sm.state.update_task(task_id, state=DONE, progress=100, videos=["x.mp4"])
        return {"videos": ["x.mp4"]}

    monkeypatch.setattr(webui_task.tm, "start", start)
    return seen


def _submit(task_id, subject):
    return webui_task.submit_generation(task_id, ClassicVideoRequest(video_subject=subject), capture_logs=False)


def test_a_classic_video_waits_for_the_slot_and_settings_stay_editable(guarded, fake):
    from app.studio.settings import service, store

    with _slot_taken() as release:
        _submit(TASK, "một")
        source = classic.ClassicSource()
        assert _wait(lambda: source.get(TASK).stage == heavy.HEAVY_WAIT_REASON)
        assert source.get(TASK).state == "queued" and guarded == []
        with config.try_runtime_config_lock() as free:
            assert free  # the waiting run does not hold the settings
        assert webui_task.run_guard is classic.studio_run
        assert source.get(TASK).facts["Khung hình"] == "9:16"
        assert service.save({"app.hide_config": True}, [], store.revision_of(fake))["status"] == "saved"
        release()
        assert _wait(lambda: source.get(TASK).state == "done")
    assert guarded == [(TASK, False)]
    assert "wait_reason" not in sm.state.get_task(TASK)["generation_activity"]
    assert _wait(_slot_free) and _wait(lambda: not webui_task.has_active_generations())


def test_a_second_classic_video_runs_after_the_first(guarded):
    _submit(TASK, "một")
    _submit(OTHER, "hai")
    assert _wait(lambda: len(guarded) == 2)
    assert guarded == [(TASK, False), (OTHER, False)]
    assert _wait(lambda: not webui_task.has_active_generations()) and _wait(_slot_free)


@pytest.mark.parametrize("outcome", ["failure", "exception"])
def test_the_slot_is_free_after_a_run_that_fails(guarded, monkeypatch, outcome):
    def start(task_id, **_):
        guarded.append((_slot_free(), REAL_CLASSIC_PROBE()))
        if outcome == "exception":
            raise RuntimeError("boom")
        return webui_task.tm._mark_task_failed(task_id, "audio", "no voice")

    monkeypatch.setattr(webui_task.tm, "start", start)
    _submit(TASK, "một")
    assert _wait(lambda: not webui_task.has_active_generations())
    assert guarded == [(False, True)]
    assert classic.ClassicSource().get(TASK).state == "failed"
    assert sm.state.get_task(TASK)["failed_stage"] == ("audio" if outcome == "failure" else "webui_worker")
    assert _wait(_slot_free) and not REAL_CLASSIC_PROBE()


def test_no_deadlock_with_the_lock_of_a_running_classic_task(guarded, monkeypatch, tmp_path):
    """The real probe of the task locks: a queue worker's task blocks us, our own run never does."""
    folder = tmp_path / "tasks" / ".locks"
    folder.mkdir(parents=True)
    monkeypatch.setattr(webui_task.tm, "task_lock_directory", lambda: str(folder))
    monkeypatch.setattr(heavy, "_classic_locks_held", REAL_CLASSIC_PROBE)
    with webui_task.tm.task_directory_lock(OTHER):
        _submit(TASK, "một")
        assert _wait(lambda: classic.ClassicSource().get(TASK).stage == heavy.HEAVY_WAIT_REASON)
        assert guarded == []
    assert _wait(lambda: len(guarded) == 1)
    assert _wait(lambda: not webui_task.has_active_generations())


def test_without_the_guard_nothing_waits(monkeypatch):
    """The old Streamlit process: the slot is not looked at."""
    monkeypatch.setattr(webui_task.tm, "start", lambda **_: {"videos": []})
    with _slot_taken():
        assert webui_task._run_generation(TASK, VideoParams(video_subject="x"), capture_logs=False) == {"videos": []}


def test_a_waiting_run_gives_up_when_the_application_closes(monkeypatch):
    class Ended:
        @staticmethod
        def is_alive():
            return False

    with _slot_taken():
        monkeypatch.setattr(heavy.threading, "main_thread", lambda: Ended)
        with pytest.raises(RuntimeError, match="closing"):
            with heavy.turn(poll=0.05):
                pass


# --- the finished folder ---------------------------------------------------------------------

@pytest.fixture
def opened(monkeypatch):
    calls = []
    monkeypatch.setattr(projects, "reveal", calls.append)  # never a real folder window
    monkeypatch.setattr(classic.sys, "platform", "darwin")
    monkeypatch.setitem(config.ui, "open_task_folder_on_completion", True)
    return calls


@pytest.mark.parametrize("started_by", ["MPT_DESKTOP", "MPT_OPEN_FOLDERS"])
def test_folder_opens_once_on_a_desktop_start(guarded, opened, monkeypatch, started_by):
    monkeypatch.setenv(started_by, "1")
    monkeypatch.setattr(classic, "_under_test", lambda: False)
    _submit(TASK, "một")
    assert _wait(lambda: not webui_task.has_active_generations())
    assert classic.ClassicSource().get(TASK).state == "done"
    classic.ClassicSource().list()
    assert not classic.open_finished_folder(TASK)
    assert opened == [f"classic:{TASK}"]


@pytest.mark.parametrize("case", ["setting off", "plain server", "ssh", "headless linux", "failed", "pytest"])
def test_folder_stays_closed(opened, monkeypatch, case):
    monkeypatch.setenv("MPT_STUDIO_TOKEN", "t")
    if case != "pytest":
        monkeypatch.setattr(classic, "_under_test", lambda: False)
    if case != "plain server":
        monkeypatch.setenv("MPT_DESKTOP", "1")
    if case == "setting off":
        monkeypatch.setitem(config.ui, "open_task_folder_on_completion", False)
    if case == "ssh":
        monkeypatch.setenv("SSH_CONNECTION", "x")
    if case == "headless linux":
        monkeypatch.setattr(classic.sys, "platform", "linux")
        monkeypatch.delenv("DISPLAY", raising=False)
        monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    sm.state.update_task(TASK, state=FAILED if case == "failed" else DONE, videos=["x.mp4"])
    assert classic.open_finished_folder(TASK) is False and opened == []


@pytest.mark.parametrize("phase", ["queued", "generating"])
def test_lost_studio_worker_is_interrupted(phase, jobs_home):
    jobs_home.mkdir(exist_ok=True)
    owner = "a" * 32
    fields = dict(state=PROCESSING, progress=0, generation_activity={"phase": phase, "remote_id": "job-1"})
    with FileLock(str(jobs_home / f"{owner}.alive")):
        assert _job(**fields, studio_generation_owner=owner).state in ("queued", "running")
    job = classic.ClassicSource().get(TASK)
    assert job.state == "interrupted" and job.elapsed is None and job.progress is None
    assert "hai lần" in job.problem.hint and not job.can_retry
    assert "running" not in _states(job).values()


def test_legacy_submission_ignores_studio_environment(guarded, monkeypatch):
    monkeypatch.setenv("MPT_STUDIO", "1")
    with _slot_taken():
        webui_task.submit_generation(TASK, VideoParams(video_subject="x"), capture_logs=False)
        assert _wait(lambda: not webui_task.has_active_generations())
    assert guarded == [(TASK, False)] and webui_task.run_guard is None
    assert "studio_generation_owner" not in sm.state.get_task(TASK)


def test_probe_exception_releases_slot(monkeypatch):
    def broken():
        raise OSError("probe")

    monkeypatch.setattr(heavy, "foreign_busy", broken)
    with pytest.raises(OSError, match="probe"):
        with heavy.turn():
            pytest.fail("did not probe")
    assert _slot_free()


def test_generate_route_installs_guard_before_the_first_job(client, guarded, tmp_path, monkeypatch):
    from app.studio.classic import admission, generation, narration

    signature = "a" * 64
    monkeypatch.setenv("MPT_HOME", str(tmp_path))
    monkeypatch.setattr(admission, "_active", {})
    monkeypatch.setattr(admission, "check", lambda *a, **k: admission.CheckOut(ok=True, consents=[], signature=signature))
    monkeypatch.setattr(admission, "worker_charge_kwargs", lambda params: {})
    monkeypatch.setattr(generation, "stage_uploads", lambda *a: None)
    monkeypatch.setattr(narration, "stage_for_task", lambda *a: None)
    with _slot_taken() as release:
        response = client.post("/api/v1/studio/classic/generate",
                               json={"params": {"video_subject": "Biển"}, "signature": signature})
        assert response.status_code == 200
        task_id = response.json()["task_id"]
        assert _wait(lambda: classic.ClassicSource().get(task_id).stage == heavy.HEAVY_WAIT_REASON)
        assert guarded == []
        release()
        assert _wait(lambda: not webui_task.has_active_generations())
    assert guarded == [(task_id, False)]


def test_folder_error_preserves_completed_job(guarded, opened, monkeypatch):
    def unavailable(project_id):
        raise OSError("unavailable")

    monkeypatch.setattr(projects, "reveal", unavailable)
    monkeypatch.setenv("MPT_DESKTOP", "1")
    monkeypatch.setattr(classic, "_under_test", lambda: False)
    _submit(TASK, "một")
    assert _wait(lambda: not webui_task.has_active_generations())
    assert sm.state.get_task(TASK)["folder_open_requested"]
    assert classic.ClassicSource().get(TASK).state == "done" and _slot_free()


def test_saved_parameters_reach_queue_and_project_without_private_fields(monkeypatch):
    import json

    folder = classic._task_dir() / TASK
    folder.mkdir(parents=True)
    params = {"video_source": "pexels", "video_clip_duration": 7, "voice_rate": 1.25,
              "voice_name": "kokoro:test", "llm_provider": "openai", "subtitle_enabled": False,
              "private_setting": "never-display"}
    (folder / "script.json").write_text(json.dumps({"params": params}), encoding="utf-8")
    monkeypatch.setitem(config.app, "llm_provider", "moonshot")
    job = _job(state=DONE, video_aspect="9:16")
    assert job.facts == classic.ClassicSource().list()[0].facts
    assert job.facts["Mỗi đoạn"] == "7 s"
    assert job.facts["Tốc độ đọc"] == "1.25×"
    assert "Kokoro" in job.facts["Dịch vụ đọc"]
    assert "OpenAI" in job.facts["Dịch vụ viết đã chọn"]
    assert job.facts["Phụ đề"] == "Tắt"
    assert "never-display" not in str(job.facts)


def test_submission_keeps_selected_services_before_script_exists(monkeypatch):
    monkeypatch.setitem(config.app, "llm_provider", "openai")
    metadata = classic.submission_metadata(ClassicVideoRequest(video_subject="Biển", voice_mode="none"))
    monkeypatch.setitem(config.app, "llm_provider", "moonshot")
    job = _job(state=PROCESSING, **metadata)
    assert "OpenAI" in job.facts["Dịch vụ viết đã chọn"]
    assert job.facts["Lời đọc"] == "Không dùng"
    assert "Tốc độ đọc" not in job.facts


def test_legacy_voice_provider_and_unknown_provider_values():
    facts = classic._facts({"voice_name": "vi-VN-HoaiMyNeural-V2", "video_source": "unknown",
                            "llm_provider": "unknown"}, {}, "done")
    assert facts == {"Dịch vụ đọc": "Azure Speech"}
    assert classic._facts({"voice_name": "unknown:private"}, {"provider": "unknown"}, "done") == {}


@pytest.mark.parametrize("when", ["queued", "stage", "paid", "next_submission", "normal"])
def test_cooperative_stop(client, store, tmp_path, monkeypatch, when):
    from app.controllers.v1 import video
    from app.services import generation_progress as progress
    from app.utils import utils

    monkeypatch.setattr(utils, "storage_dir", lambda: str(tmp_path))
    client.app.include_router(video.router)
    client.app.dependency_overrides[video.base.verify_token] = lambda: None
    calls = []
    url = f"/api/v1/studio/jobs/classic:{TASK}"
    folder = tmp_path / "tasks" / TASK

    def stop():
        assert client.get(url).json()["can_cancel"]
        response = client.post(url + "/cancel")
        assert response.status_code == 200
        assert response.json()["stage"] == "Đang dừng"
        assert not response.json()["can_cancel"]

    def run(*args, **kwargs):
        calls.append("start")
        progress.stage("script")
        if when == "stage":
            stop()
        progress.stage("materials")
        progress.submitting("fake")
        calls.append("submit")
        progress.remote("fake", "paid-id", "running")
        if when in ("paid", "next_submission"):
            stop()
        progress.remote("fake", "paid-id", "completed")
        progress.downloading()
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "paid.mp4").write_bytes(b"saved")
        progress.verifying()
        calls.append("saved")
        if when == "next_submission":
            progress.submitting("fake")
            pytest.fail("second submission")
        progress.stage("rendering")
        return "complete"

    monkeypatch.setattr(webui_task.tm, "_run_pipeline", run)
    _job(state=PROCESSING, generation_activity={"phase": "queued"})
    if when == "queued":
        stop()
    result = webui_task.tm.start(TASK, VideoParams(video_subject="Biển"))
    assert not progress.stop_requested(TASK)
    if when == "normal":
        assert result == "complete" and calls == ["start", "submit", "saved"]
        return
    assert result["generation_activity"]["stopped"]
    assert calls == {"queued": [], "stage": ["start"]}.get(when, ["start", "submit", "saved"])
    if "saved" in calls:
        assert (folder / "paid.mp4").read_bytes() == b"saved"
    legacy = client.get(f"/api/v1/tasks/{TASK}").json()["data"]
    assert legacy["state"] == FAILED and legacy["failed_stage"] == "stopped"
    assert "stopped" not in legacy
    for disk in (False, True):
        if disk:
            store.delete_task(TASK)
        jobs = client.get("/api/v1/studio/jobs", params={"engine": "classic"}).json()["jobs"]
        job = next(item for item in jobs if item["id"] == f"classic:{TASK}")
        assert job["state"] == "cancelled" and not job["problem"]
        assert job["can_delete"] and not job["can_cancel"]
    with progress.task_scope(OTHER):
        progress.stage("script")
    classic.ClassicSource().delete(TASK)
    assert not folder.exists()


def test_cancel_while_waiting_does_not_need_the_slot(guarded, tmp_path, monkeypatch):
    from app.utils import utils

    monkeypatch.setattr(utils, "storage_dir", lambda: str(tmp_path))
    source = classic.ClassicSource()
    with _slot_taken():
        _submit(TASK, "một")
        assert _wait(lambda: source.get(TASK).stage == heavy.HEAVY_WAIT_REASON)
        source.cancel(TASK)
        stopped = _wait(lambda: source.get(TASK).state == "cancelled", seconds=2)
    assert _wait(lambda: not webui_task.has_active_generations())
    assert stopped and guarded == []
