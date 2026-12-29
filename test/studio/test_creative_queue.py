"""Creative films in Projects and the queue: runs from the background runner, old folders, requests.

Fake children only (a python one-liner through the real background runner and registry).
"""

import shutil
import sys
import time
from pathlib import Path

import pytest

from app.studio import background as bg
from app.studio.engines.creative import CreativeSource

EXAMPLE = Path(__file__).resolve().parents[2] / "app" / "creative" / "examples" / "ocean" / "drained_ocean.json"


@pytest.fixture
def home(studio_home, jobs_home):
    return studio_home


def _wait(predicate, seconds=20.0):
    deadline = time.time() + seconds
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(0.1)
    return False


def _film(home: Path, name: str, mp4: bool = True) -> Path:
    folder = home / "videos" / name
    folder.mkdir(parents=True, exist_ok=True)
    shutil.copy(EXAMPLE, folder / "directed.json")
    if mp4:
        (folder / f"{name}.mp4").write_bytes(b"0" * 10)
    return folder


def _idea(request_folder: Path, name: str, mp4: bool) -> Path:
    folder = request_folder / name
    folder.mkdir(parents=True)
    shutil.copy(EXAMPLE, folder / "directed.json")
    if mp4:
        (folder / f"{name}.mp4").write_bytes(b"0" * 10)
    return folder


def _run(out: Path, code: str, title: str = "Dựng phim"):
    return bg.start("creative", title, [sys.executable, "-c", code, "--out", str(out)],
                    idempotency_key=f"build:{out.name}|{time.time_ns()}")


def test_folder_with_only_an_mp4_is_a_film(home):
    (home / "videos" / "bare").mkdir(parents=True)
    (home / "videos" / "bare" / "bare.mp4").write_bytes(b"0" * 10)
    jobs = {j.id: j for j in CreativeSource().list()}
    assert "creative:bare" in jobs and jobs["creative:bare"].state == "done"


def test_request_films_are_listed_as_request_tilde_idea(home):
    req = home / "videos" / "chu-de-abc"
    req.mkdir(parents=True)
    (req / "request.json").write_text("{}", "utf-8")
    _idea(req, "idea-a", mp4=False)
    _idea(req, "idea-b", mp4=True)
    ids = {j.id for j in CreativeSource().list()}
    assert "creative:chu-de-abc~idea-b" in ids
    assert "creative:chu-de-abc~idea-a" not in ids  # no video yet and no run: not a film


def test_background_run_drives_state_and_no_duplicates(home):
    folder = _film(home, "run-me", mp4=False)
    run = _run(folder, "import time; time.sleep(0.5); print('shots 40%', flush=True)")
    assert _wait(lambda: any(j.id == "creative:run-me" and j.state == "running"
                             for j in CreativeSource().list()) or bg.derive_state(run) == "done")
    assert _wait(lambda: bg.derive_state(run) == "done")
    listed = [j for j in CreativeSource().list() if j.id == "creative:run-me"]
    assert len(listed) == 1  # one entry, not one per file
    assert listed[0].state == "failed"  # done but no mp4 was written: honest, not a fake success


def test_failed_run_is_failed_with_log(home):
    folder = _film(home, "broken", mp4=False)
    run = _run(folder, "import sys; print('boom', flush=True); sys.exit(2)")
    assert _wait(lambda: bg.derive_state(run) in ("failed", "done"))
    job = next(j for j in CreativeSource().list() if j.id == "creative:broken")
    assert job.state == "failed"
    text, _ = CreativeSource().log("broken", 20)
    assert "boom" in text


def test_cancelled_run_is_cancelled(home):
    folder = _film(home, "stop-me", mp4=False)
    run = _run(folder, "import time; time.sleep(60)")
    assert _wait(lambda: bg.derive_state(run) == "running")
    CreativeSource().cancel("stop-me")
    job = next(j for j in CreativeSource().list() if j.id == "creative:stop-me")
    assert job.state == "cancelled"


def test_run_with_mp4_done_is_done(home):
    folder = _film(home, "made", mp4=False)
    run = _run(folder, "import pathlib; pathlib.Path(__import__('sys').argv[-1], 'made.mp4').write_bytes(b'0'*10)")
    assert _wait(lambda: bg.derive_state(run) == "done")
    job = next(j for j in CreativeSource().list() if j.id == "creative:made")
    assert job.state == "done" and job.outputs and job.outputs[0].url.endswith("/made/made.mp4")


def test_request_with_two_films_lists_both(home):
    req = home / "videos" / "hai-phim"
    req.mkdir(parents=True)
    (req / "request.json").write_text("{}", "utf-8")
    _idea(req, "p1", mp4=True)
    _idea(req, "p2", mp4=True)
    ids = {j.id for j in CreativeSource().list()}
    assert {"creative:hai-phim~p1", "creative:hai-phim~p2"} <= ids
    assert CreativeSource().folder("hai-phim~p1") == req / "p1"
    assert CreativeSource().folder("hai-phim/../x") is None
