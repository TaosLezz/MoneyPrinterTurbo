"""Duel animation: readiness, durable render with the real frame progress, film and history.

The engine is a child script that prints the protocol lines of ``app.studio.anime.workers``;
FFmpeg is never run. The worker is also run in process with ``vn.duel.render`` replaced.
"""

import json
import sys
import time

import pytest

from app.studio.anime import duel
from app.studio.cartoons.readiness import Check
from app.studio.errors import StudioError

KEY_A = "duel-test-0001"
KEY_B = "duel-test-0002"
FAKE = r'''
import json, pathlib, sys, time
req = json.loads(pathlib.Path(sys.argv[-1]).read_text("utf8"))
print("STEP Dựng khung hình và âm thanh", flush=True)
for n in (135, 270, 540):
    print(f"FRAME {n} 540", flush=True)
    time.sleep(0.05)
out = pathlib.Path(req["out"])
out.parent.mkdir(parents=True, exist_ok=True)
out.write_bytes(b"\x00\x00\x00\x18ftypmp42fake")
print(f"DONE {out.name}", flush=True)
'''


@pytest.fixture
def ready(monkeypatch):
    monkeypatch.setattr(duel, "render_checks", lambda: [Check(key="ffmpeg", label="FFmpeg", ok=True, reason="ok")])


@pytest.fixture
def home(tmp_path, monkeypatch, jobs_home):
    monkeypatch.setattr(duel, "_films_root", lambda: tmp_path / "films")
    from app.studio import media
    monkeypatch.setitem(media.ROOTS, duel.FILMS_ROOT, lambda: tmp_path / "films")
    fake = tmp_path / "fake_duel.py"
    fake.write_text(FAKE, "utf8")
    monkeypatch.setattr("app.studio.cartoons.runs.requests_dir", lambda: _dir(tmp_path, "requests"))
    monkeypatch.setattr(duel, "_python_argv", lambda request: [sys.executable, str(fake), str(request)])
    monkeypatch.setattr(duel, "_workdir", lambda: tmp_path)
    return tmp_path


def _dir(tmp_path, name):
    folder = tmp_path / name
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _wait(predicate, seconds=20.0):
    deadline = time.time() + seconds
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(0.1)
    return False


def _local(job):
    return job.id.split(":", 1)[1]


def test_options_offer_the_two_lights_and_name_a_missing_ffmpeg(monkeypatch):
    out = duel.options()
    assert [p.id for p in out.palettes] == ["sunset", "moon"]
    assert [p.label for p in out.palettes] == ["Hoàng hôn", "Đêm trăng"]
    assert (out.seconds, out.fps, out.width, out.height) == (18, 30, 1920, 1080)
    monkeypatch.setattr(duel, "render_checks", lambda: [
        Check(key="ffmpeg", label="FFmpeg", ok=False, reason="Chưa có FFmpeg trên máy.", action="Cài FFmpeg rồi mở lại Studio.")])
    blocked = duel.options()
    assert blocked.can_render is False and blocked.blocked_reason == "Chưa có FFmpeg trên máy."


def test_render_refused_without_ffmpeg(home, monkeypatch):
    monkeypatch.setattr(duel, "render_checks", lambda: [
        Check(key="ffmpeg", label="FFmpeg", ok=False, reason="Chưa có FFmpeg trên máy.", action="Cài FFmpeg.")])
    with pytest.raises(StudioError) as info:
        duel.start(duel.DuelStart(palette="moon", idempotency_key=KEY_A))
    assert info.value.status == 424 and info.value.code == "ffmpeg_missing"


def test_render_runs_with_progress_and_ends_with_a_playable_film(ready, home):
    job = duel.start(duel.DuelStart(palette="moon", idempotency_key=KEY_A))
    assert job.title == "Đấu kiếm trên hồ · Đêm trăng"
    local = _local(job)
    assert _wait(lambda: duel.job(local).state == "done")
    done = duel.run(local)
    assert done.palette == "moon" and done.palette_label == "Đêm trăng"
    assert done.job.progress == 1.0
    assert done.video is not None
    assert done.video.name.startswith("Kiem-anh-") and done.video.name.endswith(".mp4")
    assert done.video.mime == "video/mp4"
    assert (home / "films" / done.video.name).is_file()


def test_same_key_returns_the_same_run(ready, home):
    first = duel.start(duel.DuelStart(palette="sunset", idempotency_key=KEY_B))
    second = duel.start(duel.DuelStart(palette="sunset", idempotency_key=KEY_B))
    assert _local(first) == _local(second)


def test_history_lists_duels_and_unknown_run_is_not_found(ready, home):
    duel.start(duel.DuelStart(palette="sunset", idempotency_key=KEY_A))
    assert _wait(lambda: duel.history() and duel.history()[0].job.state == "done")
    assert len(duel.history()) == 1
    with pytest.raises(StudioError) as info:
        duel.run("20260101-000000-abcdef12")
    assert info.value.status == 404


def test_worker_reports_real_frames_in_process(tmp_path, monkeypatch, capsys):
    from app.studio.anime import workers
    import vn.duel

    seen = []

    def fake_render(moon, progress):
        seen.append(moon)
        progress(0.5)
        return b"film"

    monkeypatch.setattr(vn.duel, "render", fake_render)
    out = tmp_path / "Kiem-anh-x.mp4"
    request = tmp_path / "req.json"
    request.write_text(json.dumps({"mode": "duel", "moon": True, "out": str(out)}), "utf8")
    assert workers.run(str(request)) == 0
    assert seen == [True] and out.read_bytes() == b"film"
    text = capsys.readouterr().out
    assert "FRAME 500 1000" in text and text.splitlines()[-1] == "DONE Kiem-anh-x.mp4"
