"""Sitcom service and routes: readiness, start validation, idempotency, runs, episodes.
Engines are faked: no Ollama, no GPU, no FFmpeg, no render. Runs go through a fake starter."""

import json
import time
from pathlib import Path

import pytest

from app.studio import background
from app.studio.cartoons import readiness, sitcom
from app.studio.cartoons.readiness import Check
from app.studio.errors import StudioError

KEY = "sitcom-test-0001"


def ok(key, label):
    return lambda: Check(key=key, label=label, ok=True, reason="sẵn sàng")


@pytest.fixture
def ready(monkeypatch):
    monkeypatch.setattr(sitcom, "ollama_check", ok("ollama", "Ollama"))
    monkeypatch.setattr(sitcom, "voice_check", ok("voice", "Giọng"))
    monkeypatch.setattr(sitcom, "gpu_check", ok("gpu", "GPU"))
    monkeypatch.setattr(sitcom, "ffmpeg_check", ok("ffmpeg", "FFmpeg"))
    installed = {n for role in sitcom.VOICE_NAMES.values() for n in role}
    monkeypatch.setattr("vn.sitcom.available_voices", lambda: installed)
    return installed


@pytest.fixture
def home(tmp_path, monkeypatch):
    import vn.paths

    out = tmp_path / "vn-home" / "outputs"
    out.mkdir(parents=True)
    monkeypatch.setattr(vn.paths, "HOME", tmp_path / "vn-home")
    monkeypatch.setenv("MPT_STUDIO_JOBS", str(tmp_path / "jobs"))
    monkeypatch.setattr("app.studio.cartoons.runs.requests_dir", lambda: _req_dir(tmp_path))
    return out


def _req_dir(tmp_path):
    folder = tmp_path / "requests"
    folder.mkdir(exist_ok=True)
    return folder


@pytest.fixture
def starter(monkeypatch, tmp_path):
    """Replaces the detached supervisor: writes a run folder the way background.start does."""
    calls = []

    def fake_start(engine, title, argv, **kwargs):
        calls.append({"engine": engine, "title": title, "argv": list(argv), **kwargs})
        folder = background.engine_dir(engine) / f"20260101-000000-{len(calls):08x}"
        folder.mkdir(parents=True)
        background._write_json(folder / "job.json", {
            "engine": engine, "title": title, "argv": list(argv), "created_at": time.time(),
            "idempotency_key": kwargs.get("idempotency_key"), "state": "queued",
            "stages": [{"key": k, "label": v} for k, v in kwargs.get("stages", [])],
            "facts": kwargs.get("facts", {}), "has_secret": False, "has_stdin": False,
        })
        return folder

    monkeypatch.setattr(background, "start", fake_start)
    monkeypatch.setattr(background, "jobs_root", lambda: tmp_path / "jobs")
    return calls


def test_options_when_nothing_is_installed_explain_each_blocker(monkeypatch):
    monkeypatch.setattr(readiness, "ollama_models", lambda timeout=2.0: None)
    monkeypatch.setattr("vn.sitcom.available_voices", lambda: set())
    monkeypatch.setattr(sitcom, "gpu_check", lambda: Check(key="gpu", label="GPU", ok=False, reason="Không thấy GPU."))
    monkeypatch.setattr(sitcom, "ffmpeg_check", lambda: Check(key="ffmpeg", label="FFmpeg", ok=True, reason="ok"))
    out = sitcom.options()
    assert out.can_start is False
    assert out.blocked_reason == "Chưa thấy Ollama trên máy này."
    by_key = {c.key: c for c in out.readiness}
    assert by_key["ollama"].ok is False and by_key["ollama"].action
    assert by_key["voice"].ok is False
    assert by_key["gpu"].reason == "Không thấy GPU."
    assert [m.voices for m in out.cast] == [[], [], []]


def test_options_lists_cast_and_defaults(ready):
    monkeypatch_free = sitcom.options()
    assert [m.name for m in monkeypatch_free.cast] == ["Bố Bình", "Mẹ Ly", "Vinh"]
    bo = monkeypatch_free.cast[0]
    assert bo.default_voice == "v3:Thanh Bình"
    assert "v3:Mạnh Dũng" in [v.id for v in bo.voices]
    assert monkeypatch_free.topic_max_chars == 80


def test_start_refuses_bad_input_before_any_run(ready, home, starter):
    bad = [
        sitcom.SitcomStart.model_construct(topic="   ", story=None, voices=None, idempotency_key=KEY),
        sitcom.SitcomStart.model_construct(topic="Chủ\nđề", story=None, voices=None, idempotency_key=KEY),
        sitcom.SitcomStart.model_construct(topic="Bánh mì", story=None, voices=["v3:Ai Đó", None, None],
                                           idempotency_key=KEY),
        sitcom.SitcomStart.model_construct(topic="Bánh mì", story=None, voices=["v3:Trúc Ly", None, None],
                                           idempotency_key=KEY),
    ]
    for body in bad:
        with pytest.raises(StudioError) as err:
            sitcom.start(body)
        assert err.value.status == 422
    assert starter == []


def test_start_refuses_when_not_ready_and_says_why(home, starter, monkeypatch):
    monkeypatch.setattr(sitcom, "ollama_check", lambda: Check(key="ollama", label="Ollama", ok=False,
                                                             reason="Chưa thấy Ollama trên máy này.",
                                                             action="Mở Ollama."))
    monkeypatch.setattr(sitcom, "voice_check", ok("voice", "Giọng"))
    monkeypatch.setattr(sitcom, "gpu_check", ok("gpu", "GPU"))
    monkeypatch.setattr(sitcom, "ffmpeg_check", ok("ffmpeg", "FFmpeg"))
    with pytest.raises(StudioError) as err:
        sitcom.start(sitcom.SitcomStart(topic="Bánh mì", idempotency_key=KEY))
    assert err.value.status == 424 and err.value.code == "ollama_missing"
    assert "Ollama" in err.value.message and starter == []


def test_start_runs_the_engine_with_a_request_file_and_no_secret(ready, home, starter):
    body = sitcom.SitcomStart(
        topic="Tại sao vàng tăng giá?",
        story=[{"role": 0, "text": "Con ơi, vàng lên giá rồi kìa?"}, {"role": 2, "text": "Bố ơi, con mua ít thôi!"}],
        voices=["v3:Mạnh Dũng", None, "v3:Anh Khôi"],
        idempotency_key=KEY,
    )
    job = sitcom.start(body)
    assert job.engine == "sitcom" and job.state == "queued"
    call = starter[0]
    assert call["exclusive"] == "gpu" and call["idempotency_key"] == KEY
    assert call["env"] == {"PYTHONPATH": ""}
    argv = call["argv"]
    assert argv[argv.index("-m") + 1] == "vn.sitcom" and argv[-2] == "--request"
    request = json.loads(Path(argv[-1]).read_text("utf8"))
    assert request["mode"] == "render" and request["topic"] == "Tại sao vàng tăng giá?"
    from vn.sitcom import validate_pairs

    assert validate_pairs(request["story"]) == [["0", "Con ơi, vàng lên giá rồi kìa?"], ["2", "Bố ơi, con mua ít thôi!"]]
    assert request["voices"] == ["v3:Mạnh Dũng", None, "v3:Anh Khôi"]
    assert not any("key" in k.lower() or "token" in k.lower() for k in request)


def test_same_key_returns_the_existing_run_without_a_second_start(ready, home, starter):
    first = sitcom.start(sitcom.SitcomStart(topic="Bánh mì", idempotency_key=KEY))
    second = sitcom.start(sitcom.SitcomStart(topic="Bánh mì", idempotency_key=KEY))
    assert len(starter) == 1
    assert first.id == second.id


def test_topic_only_start_has_no_story_or_voices_in_request(ready, home, starter):
    sitcom.start(sitcom.SitcomStart(topic="Vì sao có mưa?", idempotency_key=KEY))
    request = json.loads(Path(starter[0]["argv"][-1]).read_text("utf8"))
    assert request == {"mode": "render", "topic": "Vì sao có mưa?"}


def test_only_films_are_projects(ready, home, starter):
    from app.studio import projects

    film = sitcom.start(sitcom.SitcomStart(topic="Bánh mì", idempotency_key=KEY))
    story = sitcom.start_story(sitcom.StartStory(topic="Bánh mì", idempotency_key=KEY + "-story"))
    assert film.title == "Bánh mì"  # the topic, as the user wrote it
    assert {job.id for job in sitcom.SOURCE.list()} == {film.id, story.id}
    assert [job.id for job in projects._video_jobs() if job.engine == sitcom.ENGINE] == [film.id]


def test_story_start_and_result_once_written(ready, home, starter, monkeypatch):
    monkeypatch.setattr(sitcom, "ollama_check", ok("ollama", "Ollama"))
    job = sitcom.start_story(sitcom.StartStory(topic="Bánh mì", idempotency_key=KEY))
    assert job.stages[0].key == "script"
    local = job.id.split(":", 1)[1]
    pending = sitcom.story(local)
    assert pending.dialogue is None
    request = json.loads(Path(starter[0]["argv"][-1]).read_text("utf8"))
    Path(request["out"]).write_text(json.dumps(["Bánh mì", [["0", "Con ăn chưa?"], ["2", "Dạ rồi bố!"]]],
                                               ensure_ascii=False), "utf8")
    folder = background.engine_dir("sitcom") / local
    background.update_record(folder, state="done", finished_at=2.0, started_at=1.0)
    done = sitcom.story(local)
    assert done.job.state == "done" and done.topic == "Bánh mì"
    assert [line.speaker for line in done.dialogue] == ["Bố Bình", "Vinh"]


def test_run_ids_are_checked_before_any_path_is_built(home, tmp_path):
    with pytest.raises(StudioError):
        sitcom.job("../../etc")
    with pytest.raises(StudioError):
        sitcom.episode("../Sitcom-abc")


def test_episodes_list_and_detail_from_outputs(home, tmp_path):
    name = "Sitcom-0123456789ab"
    (home / f"{name}.mp4").write_bytes(b"\x00\x00\x00\x18ftypmp42" + b"0" * 64)
    story = ["Vì sao có mưa?", [["0", "Mưa đến rồi, con ơi?"], ["2", "Dạ, mưa to lắm bố!"]],
             [{"voice": "v3:Thanh Bình", "rate": 3.95, "pitches": {}, "scores": {"v3:Thanh Bình": 0.8, "v3:Mạnh Dũng": 0.7}},
              {"voice": "v3:Trúc Ly", "rate": 4.05, "pitches": {}, "scores": {"v3:Trúc Ly": 0.6}},
              {"voice": "v3:Anh Khôi", "rate": 4.42, "pitches": {}, "scores": {"v3:Anh Khôi": 0.9}}]]
    (home / f"{name}.json").write_text(json.dumps(story, ensure_ascii=False), "utf8")
    (home / "Sitcom-ffffffffffff.mp4").write_bytes(b"x")  # no sidecar: not an episode
    listed = sitcom.episodes()
    assert [e.id for e in listed] == [name]
    assert listed[0].video is not None and listed[0].video.kind == "video"
    detail = sitcom.episode(name)
    assert [d.speaker for d in detail.dialogue] == ["Bố Bình", "Vinh"]
    assert detail.casting[0].voice_name == "Thanh Bình" and detail.casting[0].rate == 3.95
    assert detail.casting[2].scores == {"v3:Anh Khôi": 0.9}
    with pytest.raises(StudioError):
        sitcom.episode("Sitcom-ffffffffffff")


def test_routes_answer_with_the_contract(client, ready, home):
    out = client.get("/api/v1/studio/sitcom/options")
    assert out.status_code == 200 and out.json()["cast"][1]["name"] == "Mẹ Ly"
    bad = client.post("/api/v1/studio/sitcom/start", json={"topic": "x", "idempotency_key": "short"})
    assert bad.status_code == 422
    missing = client.get("/api/v1/studio/sitcom/episodes/Sitcom-000000000000")
    assert missing.status_code == 404
    assert client.get("/api/v1/studio/sitcom/episodes").json() == []
