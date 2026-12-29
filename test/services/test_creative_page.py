"""The Creative Engine page: storyboards listed, jobs tracked, no render started."""

import json
import os
import subprocess
import sys
import time
from types import SimpleNamespace

import pytest
from streamlit.testing.v1 import AppTest

from app.creative import models
from app.creative.contracts import CreativeRequest, Storyboard, load
from app.creative.planner import llm
from webui.features import creative, creative_jobs, creative_topic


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
    assert not creative_jobs.running(tmp_path)
    (tmp_path / "job.json").write_text(json.dumps({"pid": os.getpid()}), "utf-8")
    assert creative_jobs.running(tmp_path)
    (tmp_path / "job.json").write_text(json.dumps({"pid": 2**22 + 12345}), "utf-8")
    assert not creative_jobs.running(tmp_path)


def test_last_line_shows_progress(tmp_path):
    assert creative_jobs.last_line(tmp_path) == ""
    (tmp_path / "job.log").write_text("one\nshot 3/9\n\n", "utf-8")
    assert creative_jobs.last_line(tmp_path) == "shot 3/9"
    (tmp_path / "job.log").write_text("sound 0%\nshots 42%\n", "utf-8")
    assert creative_jobs.last_line(tmp_path) == "Dựng hình 42%"
    noise = "\x1b[32m2026-12-29 11:19:59\x1b[0m | INFO | llm provider: ollama\n"
    (tmp_path / "job.log").write_text("ideas 0%\nbig-fish: script 50%\n" + noise, "utf-8")
    assert creative_jobs.progress(tmp_path) == "Viết kịch bản 50%"
    (tmp_path / "job.log").write_text("ideas 0%\nwriter: ollama returned no text\n" + noise, "utf-8")
    assert creative_jobs.progress(tmp_path) == "Tìm ý tưởng 0%"
    assert creative_jobs.last_line(tmp_path) == "writer: ollama returned no text"


def test_stop_ends_the_build(tmp_path):
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    try:
        (tmp_path / "job.json").write_text(json.dumps({"pid": child.pid}), "utf-8")
        creative_jobs.stop(tmp_path)
        deadline = time.time() + 10
        while creative_jobs.running(tmp_path) and time.time() < deadline:
            time.sleep(0.05)
        assert not creative_jobs.running(tmp_path)
        creative_jobs.stop(tmp_path)  # nothing left to stop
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


def topic_page():
    from webui.features import creative, creative_topic

    creative_topic.section(creative.videos())


@pytest.fixture
def desk(tmp_path, monkeypatch):
    """The topic form with an empty data folder and no process started."""
    started = []
    monkeypatch.setattr(creative, "videos", lambda: tmp_path)
    monkeypatch.setattr(creative_topic, "launch", lambda folder, *a: started.append((folder, a)))
    monkeypatch.setattr(creative_topic, "running", lambda folder: False)

    def model(**settings):
        monkeypatch.setattr(llm, "settings_for", lambda role: settings)

    model(llm_provider="ollama", ollama_model_name="qwen3:14b")
    return SimpleNamespace(folder=tmp_path, started=started, model=model)


def test_a_topic_starts_writing_and_only_writing(desk):
    screen = AppTest.from_function(topic_page).run()
    screen.button(key="creative_topic_start").click().run()
    assert "Hãy nhập chủ đề" in screen.error[0].value and not desk.started
    screen.text_area(key="creative_topic").input("  Đáy biển\nphát sáng ").run()
    screen.button(key="creative_topic_start").click().run()
    assert not screen.exception
    (folder, arguments), = desk.started
    assert folder.name.startswith("day-bien-phat-sang-")
    assert arguments == ("--request", str(folder / "request.json"), "--write-only")
    request = load(CreativeRequest, folder / "request.json")
    assert (request.topic, request.count, request.allow_paid_api) == ("Đáy biển phát sáng", 1, False)


def test_a_paid_model_needs_consent_each_time(desk):
    desk.model(llm_provider="openai", openai_api_key="k", openai_model_name="m")
    screen = AppTest.from_function(topic_page).run()
    screen.text_area(key="creative_topic").input("x").run()
    assert screen.button(key="creative_topic_start").disabled
    screen.checkbox[0].check().run()
    screen.button(key="creative_topic_start").click().run()
    (folder, _), = desk.started
    assert load(CreativeRequest, folder / "request.json").allow_paid_api
    assert not screen.checkbox[0].value


def test_a_spending_limit_needs_both_prices(desk):
    desk.model(llm_provider="openai", openai_api_key="k", openai_model_name="m")
    screen = AppTest.from_function(topic_page).run()
    screen.text_area(key="creative_topic").input("x").run()
    screen.checkbox[0].check().run()
    screen.number_input(key="creative_topic_limit").set_value(2.0).run()
    assert screen.button(key="creative_topic_start").disabled
    screen.number_input(key="creative_topic_in_openai/m").set_value(1.5).run()
    screen.number_input(key="creative_topic_out_openai/m").set_value(6.0).run()
    screen.button(key="creative_topic_start").click().run()
    assert not screen.exception
    (folder, _), = desk.started
    request = load(CreativeRequest, folder / "request.json")
    assert (request.budget_usd, request.prices) == (2, {"openai/m": (1.5, 6)})
    # Stopped by the limit: say how to go on instead of offering the same limit again.
    (folder / "job.json").write_text("{}", "utf-8")
    (folder / "job.log").write_text("Stopped at about $1.99: the next call could pass budget_usd = $2.00.", "utf-8")
    screen = AppTest.from_function(topic_page).run()
    assert any("giới hạn cao hơn" in x.value for x in screen.info)
    assert not [b for b in screen.button if b.key == "creative_topic_retry"]


def test_a_model_without_key_leads_to_the_settings(desk):
    desk.model(llm_provider="openai", openai_api_key="", openai_model_name="m")
    screen = AppTest.from_function(topic_page).run()
    assert screen.button(key="creative_topic_start").disabled
    assert "khóa API" in screen.warning[0].value
    screen.button(key="creative_topic_settings").click().run()
    assert "settings" in screen.query_params["view"]


def test_a_failed_request_says_why_and_goes_on(desk):
    folder = creative_topic.begin(desk.folder, CreativeRequest(topic="x", quality="preview"), False)
    (folder / "job.json").write_text("{}", "utf-8")
    (folder / "job.log").write_text("research 0%\nresearcher: ollama: connection refused\n", "utf-8")
    screen = AppTest.from_function(topic_page).run()
    assert "connection refused" in screen.error[0].value
    screen.button(key="creative_topic_retry").click().run()
    assert desk.started[0] == desk.started[1]


def test_a_written_storyboard_is_listed_first_and_built_in_its_own_folder(tmp_path, monkeypatch):
    monkeypatch.setattr(creative, "videos", lambda: tmp_path)
    example = next(creative.EXAMPLES.rglob("*.json"))
    path = tmp_path / "day-bien-1a2b3c" / "i01-ca" / "directed.json"
    path.parent.mkdir(parents=True)
    path.write_text(example.read_text("utf-8"), "utf-8")
    first, board = next(iter(creative.boards().items()))
    assert first == path and creative.home(path, board) == path.parent
    assert creative.home(example, board) == tmp_path / board.id


def test_equal_titles_get_different_names(tmp_path, monkeypatch):
    monkeypatch.setattr(creative, "videos", lambda: tmp_path)
    example = next(creative.EXAMPLES.rglob("*.json"))
    for name in ("a", "b"):
        path = tmp_path / name / "directed.json"
        path.parent.mkdir()
        path.write_text(example.read_text("utf-8"), "utf-8")
        os.utime(path, (1, 1))
    names = creative.labels(creative.boards())
    assert len(set(names.values())) == len(names)


def test_a_problem_shared_by_shots_is_told_once():
    told = creative.gathered(["a: thiếu mẫu x", "b: thiếu mẫu x", "b: sai", "chung"])
    assert told == ["Cảnh a, b: thiếu mẫu x", "Cảnh b: sai", "chung"]
