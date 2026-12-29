"""Startup-safe sweep: removes only files a StagedRun recorded, only when its manifest is a day old."""

import json
import os
from pathlib import Path

import pytest

from app.studio import uploads
from app.studio.classic import generation
from test.studio.test_classic_generate_uploads import env, make_upload  # noqa: F401

DAY_AND_A_BIT = 25 * 3600


def _old(path: Path) -> None:
    stamp = os.path.getmtime(path) - DAY_AND_A_BIT
    os.utime(path, (stamp, stamp))


def _killed_run(tmp_path, name="killed0000001"):
    """A run whose process died: it tracked a file and never committed or rolled back."""
    run = generation.StagedRun(name)
    target = Path(generation.utils.task_dir(name)) / "custom-audio-x.wav"
    target.write_bytes(b"partial")
    run.track("task", str(target))
    _old(run.manifest_path)
    return run, target


def test_killed_run_is_swept_after_a_day(env, tmp_path):  # noqa: F811
    run, target = _killed_run(tmp_path)
    assert generation.sweep_stale_runs() == 1
    assert not target.exists()
    assert not run.manifest_path.exists()


def test_fresh_manifest_is_kept(env, tmp_path):  # noqa: F811
    run = generation.StagedRun("freshrun00001")
    target = Path(generation.utils.task_dir("freshrun00001")) / "custom-audio-y.wav"
    target.write_bytes(b"in progress")
    run.track("task", str(target))
    assert generation.sweep_stale_runs() == 0
    assert target.exists() and run.manifest_path.exists()


def test_manifest_pointing_outside_the_allowed_folders_removes_nothing(env, tmp_path):  # noqa: F811
    outside = tmp_path / "keep-me.txt"
    outside.write_text("not ours")
    run = generation.StagedRun("outsider00001")
    run._entries.append({"kind": "task", "path": str(outside)})
    run._write_manifest()
    _old(run.manifest_path)
    assert generation.sweep_stale_runs() == 0
    assert outside.read_text() == "not ours"


def test_user_uploads_are_never_swept(env, tmp_path):  # noqa: F811
    voice = make_upload(env, "voiceover", "mine.wav", b"keep")
    upload_file = Path(uploads.upload_root()) / f"{voice}.wav"
    run, _ = _killed_run(tmp_path, "killed0000002")
    generation.sweep_stale_runs(now=None)
    assert upload_file.read_bytes() == b"keep"


def test_committed_run_leaves_no_manifest(env, tmp_path):  # noqa: F811
    run = generation.StagedRun("committed0001")
    target = Path(generation.utils.task_dir("committed0001")) / "custom-audio-z.wav"
    target.write_bytes(b"done")
    run.track("task", str(target))
    with run:
        run.commit()
    assert not run.manifest_path.exists()
    assert target.exists()  # a finished run keeps its own files


def test_rollback_drops_manifest_and_files(env, tmp_path):  # noqa: F811
    run = generation.StagedRun("rolledback001")
    target = Path(generation.utils.task_dir("rolledback001")) / "custom-audio-q.wav"
    with pytest.raises(KeyboardInterrupt):
        with run:
            target.write_bytes(b"half")
            run.track("task", str(target))
            raise KeyboardInterrupt
    assert not target.exists()
    assert not run.manifest_path.exists()


def test_crash_through_generate_leaves_no_manifest(client, env, monkeypatch):  # noqa: F811
    from app.services import webui_task
    from test.studio.test_classic_generate_uploads import _body

    clip = make_upload(env, "material", "clip.mp4", b"clip-bytes")

    def crash(*args, **kwargs):
        raise KeyboardInterrupt

    monkeypatch.setattr(webui_task, "submit_generation", crash)
    with pytest.raises(KeyboardInterrupt):
        client.post("/api/v1/studio/classic/generate", json={
            "params": _body(video_materials=[{"provider": "upload", "url": clip}]),
            "signature": client.post("/api/v1/studio/classic/check", json=_body(
                video_materials=[{"provider": "upload", "url": clip}])).json()["signature"],
            "consents": [],
        })
    manifests = list((env["storage"] / "classic_staging").glob("*.json"))
    assert manifests == []
    assert all(json.loads(m.read_text())["entries"] == [] for m in manifests)


@pytest.fixture(autouse=True)
def _consent_record_in_tmp(tmp_path, monkeypatch):
    """Bought runs are recorded per test folder, never in the real studio storage (shared between runs)."""
    from app.studio.classic import consent_record

    monkeypatch.setattr(consent_record, "record_path", lambda: tmp_path / "consent-record" / "classic-consents.json")
    consent_record.reset_cache()
    yield
    consent_record.reset_cache()
