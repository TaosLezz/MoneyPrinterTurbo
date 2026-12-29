"""The Creative Engine page: storyboards listed, jobs tracked, no render started."""

import json
import os
import subprocess
import sys
import time

from streamlit.testing.v1 import AppTest

from app.creative import models
from app.creative.contracts import Storyboard, load
from webui.features import creative


def test_example_storyboards_are_listed_and_broken_files_skipped(tmp_path, monkeypatch):
    good = next(p for p in creative.EXAMPLES.rglob("*.json"))
    (tmp_path / "good.json").write_text(good.read_text("utf-8"), "utf-8")
    (tmp_path / "broken.json").write_text("{", "utf-8")
    monkeypatch.setattr(creative, "EXAMPLES", tmp_path)
    monkeypatch.setattr(creative, "videos", lambda: tmp_path / "none")
    found = creative.boards()
    assert [p.name for p in found] == ["good.json"]
    assert isinstance(found[tmp_path / "good.json"], Storyboard)


def test_every_example_storyboard_loads_and_has_its_own_folder():
    seen = {}
    for path in creative.EXAMPLES.rglob("*.json"):
        board = load(Storyboard, path)
        assert board.shots, path
        assert board.id not in seen, f"{path} and {seen.get(board.id)} build into one folder"
        seen[board.id] = path


def test_running_follows_the_process(tmp_path):
    assert not creative.running(tmp_path)
    (tmp_path / "job.json").write_text(json.dumps({"pid": os.getpid()}), "utf-8")
    assert creative.running(tmp_path)
    (tmp_path / "job.json").write_text(json.dumps({"pid": 2**22 + 12345}), "utf-8")
    assert not creative.running(tmp_path)


def test_last_line_shows_progress(tmp_path):
    assert creative.last_line(tmp_path) == ""
    (tmp_path / "job.log").write_text("one\nshot 3/9\n\n", "utf-8")
    assert creative.last_line(tmp_path) == "shot 3/9"
    (tmp_path / "job.log").write_text("sound 0%\nshots 42%\n", "utf-8")
    assert creative.last_line(tmp_path) == "Dựng hình 42%"


def test_stop_ends_the_build(tmp_path):
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    try:
        (tmp_path / "job.json").write_text(json.dumps({"pid": child.pid}), "utf-8")
        creative.stop(tmp_path)
        deadline = time.time() + 10
        while creative.running(tmp_path) and time.time() < deadline:
            time.sleep(0.05)
        assert not creative.running(tmp_path)
        creative.stop(tmp_path)  # nothing left to stop
    finally:
        child.kill()
        child.wait()


def test_an_empty_model_library_offers_the_free_set(tmp_path, monkeypatch):
    def page():
        from pathlib import Path

        from webui.features import creative_models

        creative_models.section(Path("unused"))

    def refused():
        raise OSError("no network")

    monkeypatch.setattr(models, "LIBRARY", tmp_path / "models")
    monkeypatch.setattr(models, "starter", refused)
    screen = AppTest.from_function(page).run()
    assert not screen.exception
    screen.button(key="creative_model_starter").click().run()
    assert not screen.exception
    assert any("no network" in x.value for x in screen.info)
