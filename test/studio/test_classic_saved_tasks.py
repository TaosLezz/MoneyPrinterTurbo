"""Videos of an earlier start of the application: they stay in projects, history and downloads."""

import json
import os
import sys
import time

import pytest

from app.services import state as sm
from app.services import task as tm
from app.studio import media, projects
from app.studio.classic import saved_tasks
from app.studio.engines import classic

DAY = 86400


@pytest.fixture
def tasks(tmp_path, monkeypatch):
    root = tmp_path / "tasks"
    root.mkdir()
    monkeypatch.setattr(classic, "_task_dir", lambda: root)
    monkeypatch.setitem(media.ROOTS, "classic-tasks", lambda: root)
    monkeypatch.setattr(sm, "state", sm.MemoryState())
    monkeypatch.setattr(tm, "is_task_directory_held", lambda task_id: False)
    monkeypatch.setattr(projects, "_meta_dir", lambda: tmp_path / "meta")

    def make(name, *files, subject="Biển sâu", age=DAY):
        folder = root / name
        folder.mkdir()
        if subject is not None:
            (folder / "script.json").write_text(json.dumps(
                {"script": "Đoạn một.", "params": {"video_subject": subject, "video_aspect": "9:16"}}), "utf-8")
        for file in files:
            (folder / file).write_bytes(b"x")
        at = time.time() - age
        for path in [*folder.iterdir(), folder]:
            os.utime(path, (at, at))
        return folder

    return make


def _jobs():
    return {job.id.partition(":")[2]: job for job in classic.ClassicSource().list()}


def test_finished_videos_are_back_after_a_restart(tasks):
    tasks("old", "final-2.mp4", "final-1.mp4", "combined-1.mp4", "audio.mp3", "subtitle.srt")
    job = _jobs()["old"]
    assert (job.state, job.title, job.can_delete) == ("done", "Biển sâu", True)
    assert [ref.name for ref in job.outputs] == ["final-1.mp4", "final-2.mp4"]
    assert abs(job.finished_at - (time.time() - DAY)) < 5 and job.facts["Khung hình"] == "9:16"
    assert classic.ClassicSource().get("old") == job
    detail = projects.detail("classic:old")
    assert detail.script == "Đoạn một." and "audio.mp3" in [ref.name for ref in detail.files]


def test_a_known_task_is_listed_once_with_its_live_state(tasks):
    tasks("live", "final-1.mp4")
    sm.state.update_task("live", state=tm.const.TASK_STATE_PROCESSING, progress=40)
    assert _jobs()["live"].state != "done" and len(classic.ClassicSource().list()) == 1


def test_a_folder_without_a_video_is_interrupted_and_can_be_deleted(tasks):
    folder = tasks("half", "audio.mp3")
    job = _jobs()["half"]
    assert job.state == "interrupted" and job.outputs == [] and job.can_delete
    classic.ClassicSource().delete("half")
    assert not folder.exists() and _jobs() == {}


def test_foreign_young_and_linked_folders_are_left_out(tasks, tmp_path):
    tasks("empty", subject=None)
    tasks("starting", age=1)
    target = tmp_path / "elsewhere"
    target.mkdir()
    (target / "final-1.mp4").write_bytes(b"x")
    try:
        (tmp_path / "tasks" / "link").symlink_to(target, target_is_directory=True)
    except OSError:
        pass  # Windows without the right to make links
    assert _jobs() == {}
    assert classic.ClassicSource().get("link") is None and classic.ClassicSource().get("..") is None


def test_a_folder_that_another_program_is_working_on_is_running(tasks, monkeypatch):
    folder = tasks("busy", "audio.mp3", age=600)
    monkeypatch.setattr(tm, "is_task_directory_held", lambda task_id: True)
    job = _jobs()["busy"]
    assert job.state in ("running", "queued") and not job.can_delete
    with pytest.raises(RuntimeError):
        classic.ClassicSource().delete("busy")
    assert folder.exists()


def test_a_thousand_old_videos_stay_quick(tasks):
    for number in range(1000):
        tasks(f"v{number}", "final-1.mp4")
    root = classic._task_dir()
    saved_tasks.scan(root, set())  # the first look reads every script.json
    started = time.perf_counter()
    assert len(saved_tasks.scan(root, set())) == 1000
    assert time.perf_counter() - started < (2.0 if "coverage" in sys.modules else 0.5)


def test_first_final_does_not_finish_another_workers_batch(tasks, monkeypatch):
    tasks("batch", "final-1.mp4", age=1)
    source = classic.ClassicSource()
    monkeypatch.setattr(tm, "is_task_directory_held", lambda task_id: True)
    job, = source.list()
    assert job.state in ("running", "queued")
    assert not job.can_delete and job.progress is None
    monkeypatch.setattr(tm, "is_task_directory_held", lambda task_id: False)
    assert source.get("batch").state == "done"
