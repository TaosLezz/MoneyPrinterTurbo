"""Tiny inputs across the Studio/engine boundary. No providers, models or renders."""

import io
import json
import subprocess

import pytest

from app.studio import thumbs, uploads
from app.studio.errors import StudioError
from app.studio.voices import profiles
from app.utils import utils

API = "/api/v1/studio"


@pytest.fixture
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(uploads, "storage_root", lambda: tmp_path)
    monkeypatch.setenv("MPT_STUDIO_DATA", str(tmp_path))
    return tmp_path


@pytest.mark.skipif(thumbs._ffprobe() is None, reason="ffprobe not installed")
def test_real_profile_short_tail(client, isolated, monkeypatch):
    from vn import profiles as engine

    monkeypatch.setattr(engine, "PROFILES", isolated / "profiles")
    src = isolated / "mẫu.wav"
    subprocess.run([utils.get_ffmpeg_binary(), "-v", "error", "-f", "lavfi", "-i",
                    "sine=frequency=440:duration=5", str(src)], check=True)
    with src.open("rb") as stream:
        record = uploads.store("voice_reference", src.name, stream)
    sample = client.post(f"{API}/voices/profiles/sample", json={"upload_id": record["id"], "start": 1, "duration": 8})
    assert sample.status_code == 200, sample.text
    assert sample.json()["seconds"] == 4
    result = client.post(f"{API}/voices/profiles", json={
        "sample_id": sample.json()["sample_id"], "name": "Hà · Bắc", "transcript": "Xin chào", "rights": True,
    })
    assert result.status_code == 201, result.text
    assert result.json()["name"] == "Hà · Bắc"
    for item in result.json()["engines"]:
        assert engine.load(item["voice_id"])[1]["text"] == "Xin chào"


def test_real_sample_without_audio(isolated):
    src = isolated / "silent.mp4"
    subprocess.run([utils.get_ffmpeg_binary(), "-v", "error", "-f", "lavfi", "-i",
                    "color=size=32x32:duration=0.2", str(src)], check=True)
    with pytest.raises(StudioError) as error:
        profiles.cut_sample(src, 0, 4)
    assert error.value.code == "sample_unreadable"


def test_real_glb_to_trial_and_cli_check(client, isolated, studio_home, monkeypatch):
    from app.creative import __main__, models
    from app.studio.creative import builds, jobs
    from test.services.test_creative_models import glb

    monkeypatch.setattr(models, "LIBRARY", studio_home / "models")
    sent = client.post(f"{API}/uploads/model_3d", files={"file": ("Mèo con.glb", glb())})
    model = client.post(f"{API}/creative/models", json={"upload_id": sent.json()["id"], "name": "", "height": 1.2})
    assert model.status_code == 200, model.text
    assert model.json()["name"] == "Mèo con"
    trial = client.post(f"{API}/creative/models/{model.json()['id']}/trial", json={"place": "forest", "time": "golden"})
    assert trial.status_code == 200, trial.text
    token = trial.json()["token"]
    assert client.get(f"{API}/creative/storyboards/{token}").status_code == 200
    folder, board, path = builds._film_folder(token)
    argv = jobs._cmd(str(path), "--draft", "--out", str(folder))
    assert __main__.main([*argv[argv.index("app.creative") + 1:], "--check"]) == 0


def test_local_batch_reaches_real_parser(isolated, monkeypatch):
    from app.studio import batches, heavy
    from app.studio.create import local
    import importlib.util
    import sys
    from types import SimpleNamespace

    from vn import queue

    # The CLI imports the post-render SciPy audit even when only parsing.
    monkeypatch.setitem(sys.modules, "vn.verify", SimpleNamespace(audit=None))
    spec = importlib.util.find_spec("vn.run")
    run = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(run)

    (isolated / "model").mkdir()
    (isolated / "model/voices.json").write_text('{"presets":{"Ly":{}}}', encoding="utf8")
    monkeypatch.setattr(run, "WORK", isolated)
    monkeypatch.setattr(queue, "JOBS", isolated / "jobs")
    monkeypatch.setattr(queue, "OUTPUT", isolated)
    monkeypatch.setattr(local, "_idem_path", lambda: isolated / "idem.json")
    monkeypatch.setattr(local, "_shared_queue", queue.Queue)
    monkeypatch.setattr(heavy, "ensure_library_yield", lambda: None)
    monkeypatch.setattr(heavy, "try_turn", lambda: SimpleNamespace(release=lambda: None))
    monkeypatch.setattr(heavy, "_wait_taken", lambda ident: None)
    monkeypatch.setattr(run, "produce", lambda opt, presets, parser: opt)

    class ParseOnly:
        pid = 1234

        def __init__(self, cmd, **kwargs):
            assert cmd[5] == "vn.jobs"
            opt = run._main(cmd[6:])
            assert (opt.topic, opt.voice, opt.seconds) == ("- Mùa hè", "Ly", 25)
            assert opt.local_options["music"] == 21
            assert opt.out.parent == isolated

    monkeypatch.setattr(queue.subprocess, "Popen", ParseOnly)
    record = {"engine": "local", "id": "abc", "voice": "Ly", "options": {"seconds": 25}}
    ident = batches._adapter_start(record, {"n": 1, "attempt": 1, "idea": "- Mùa hè"})
    assert (isolated / "jobs" / f"{ident}.log").exists()


def test_local_check_rejects_seconds_outside_cli_step():
    from app.studio.create import local
    from app.studio.create.models import CheckIn

    assert not local.check(CheckIn(seconds=22)).ok


@pytest.mark.parametrize(("engine", "limit"), [("sitcom", 80), ("local", 200)])
def test_batch_refuses_oversize_child_before_queue(client, engine, limit):
    response = client.post(f"{API}/batches", json={"engine": engine, "topic": "Mưa", "ideas": ["á" * (limit + 1)]})
    assert response.status_code == 422, response.text
    assert str(limit) in response.json()["message"]


def test_narration_cli_and_preview_use_real_silent_tts(isolated, monkeypatch):
    from app.studio.classic import narration, narration_worker
    from app.studio.voices import previews
    from app.studio.voices.models import VoiceOut

    out, meta = isolated / "lời.mp3", isolated / "meta.json"
    argv = narration._argv(out, meta)
    body = {"text": "Mưa mùa hè", "voice_name": "no-voice", "voice_rate": 1.0}
    monkeypatch.setattr(narration_worker.sys, "stdin", io.StringIO(json.dumps(body)))
    assert narration_worker.main(argv[argv.index("--out"):]) == 0
    assert json.loads(meta.read_text("utf8"))["duration"] > 0
    voice = VoiceOut(id="no-voice", name="Im lặng", provider="none", engine="none",
                     kind="tts", source="api", state="ready")
    previews.synthesize_cloud(voice, body["text"], {}, isolated / "preview.wav")


def test_script_worker_real_script_and_terms(monkeypatch):
    from app.services import llm
    from app.studio.create import script_worker, scripts

    answers = iter(["Mưa rơi nhẹ.", '["rain", "water"]'])
    monkeypatch.setattr(scripts, "snapshot", lambda: {"llm_provider": "ollama"})
    monkeypatch.setattr(llm, "_generate_response", lambda *a, **kw: next(answers))
    reply = script_worker.run(json.dumps({"subject": "Mưa", "language": "vi", "paragraphs": 1}))
    assert reply["result"]["keywords"] == ["rain", "water"]


def test_loomloom_real_script_rows():
    from app.studio.create import loomloom_scripts
    from app.studio.create.models import LoomQuoteIn

    body = LoomQuoteIn(subject="Mưa", language="vi", candidate_count=2, duration_seconds=45, style="Ngắn")
    backend = loomloom_scripts._backend({"loomloom_api_token": "offline"})
    rows = backend.prepare_script_batch(**body.model_dump()).input_rows
    assert [row["candidateIndex"] for row in rows] == ["1", "2"]
    assert all(value in rows[0]["requirements"] for value in ["vi", "45", "Ngắn"])


def test_anime_render_prompts_pass_engine_rules():
    from app.studio.anime import service
    from vn import anime

    body = service.RenderStart(shots=["Mưa trên phố", "Nắng lên cao", "Trời tối dần"], seed=99999999,
                               size="light", idempotency_key="offline-1")
    shots = service._check_shots(body.shots)
    assert anime.validate(dict(zip(anime.KEYS, shots, strict=True))) == body.shots
    assert service.spec.small_of(body.size) is True


def test_sitcom_batch_respects_frame_and_dialogue_limit(client):
    from app.studio import batches

    response = client.post(f"{API}/batches", json={"engine": "sitcom", "topic": "Mưa", "ideas": ["Mưa đầu mùa"]})
    batch = response.json()
    assert batch["options"]["aspect_ratio"] == "16:9"
    with pytest.raises(StudioError, match="80"):
        batches.add_item(batch["id"], batches.ItemIn(idea="a" * 81))
    with pytest.raises(StudioError, match="80"):
        batches.edit_item(batch["id"], 1, batches.ItemEdit(idea="a" * 81))
    assert batches.get(batch["id"]).items[0].idea == "Mưa đầu mùa"


def test_trend_enrollment_loads_as_voice_profile(isolated, monkeypatch):
    from app.studio import task
    from app.studio.trends import service
    from vn import profiles as engine, trends

    monkeypatch.setattr(engine, "PROFILES", isolated / "profiles")
    monkeypatch.setattr(trends, "BASE", isolated / "trends")
    key = "AbCdEfGhIjK"
    folder = trends.folder(key)
    folder.mkdir(parents=True)
    subprocess.run([utils.get_ffmpeg_binary(), "-v", "error", "-f", "lavfi", "-i",
                    "sine=frequency=440:duration=4", "-ar", "24000", str(folder / "reference.wav")], check=True)
    trends.save(folder / "result.json", {"takes": [{"errors": [], "similarity": engine.MIN_SIMILARITY}],
                                         "prompt": "Xin chào", "original": {}})
    payload = json.dumps({"key": key, "genre": service.GENRES[0]})
    assert task.main([f"{service.RUN_MODULE}:enroll", payload]) == 0
    voice = service.use(key).voice_id
    assert voice.startswith("f5:") and engine.load(voice)[1]["text"] == "Xin chào"


def test_loomloom_real_video_rows():
    from app.services import loomloom
    from app.studio.classic import loomloom as studio

    body = studio.LoomVideoQuoteIn(subject="Mùa mưa", terms=["Phố", "Sông"], scenes=2, model="offline", aspect="16:9")
    prompts = studio.scene_prompts(body.terms, body.subject, body.scenes)
    backend = loomloom.LoomLoomVideoBackend(loomloom.video_settings_from_mapping({"loomloom_api_token": "offline"}))
    batch = backend.prepare_video_batch(subject=body.subject, scene_prompts=prompts,
                                        model_id=body.model, aspect_ratio=body.aspect)
    for term, row in zip(body.terms, batch.input_rows, strict=True):
        assert term in row["prompt"] and row["aspectRatio"] == "16:9" and row["modelChoice"] == "offline"
