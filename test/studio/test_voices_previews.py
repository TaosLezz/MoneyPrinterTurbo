"""Previews: fingerprint cache, consent for paid voices, bounded cache folder, offline jobs."""

import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.controllers import studio
from app.controllers.studio import voices as route
from app.studio import background
from app.studio.errors import StudioError
from app.studio.voices import catalog, previews, providers
from app.studio.voices.models import VoiceOut

LOCAL = VoiceOut(id="Ly", name="Ly", provider="VieNeu", engine="VieNeu", kind="tts", source="local", state="ready")
CLOUD = VoiceOut(id="siliconflow:Ann", name="Ann", provider="SiliconFlow", engine="SiliconFlow", kind="tts",
                 source="api", state="ready",
                 adjustable=[providers.VoiceParam(key="rate", label="Tốc độ", min=0.5, max=2.0, default=1.0)]
                 if hasattr(providers, "VoiceParam") else [])


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("MPT_STUDIO_DATA", str(tmp_path / "data"))
    monkeypatch.setenv("MPT_STUDIO_JOBS", str(tmp_path / "jobs"))
    monkeypatch.delenv("MPT_STUDIO_TOKEN", raising=False)
    return tmp_path


def test_fingerprint_changes_with_voice_text_params_or_account():
    base = previews.fingerprint("Ly", "xin chào", {}, "local")
    assert base == previews.fingerprint("Ly", "xin chào", {}, "local")
    assert base != previews.fingerprint("Binh", "xin chào", {}, "local")
    assert base != previews.fingerprint("Ly", "xin chao!", {}, "local")
    assert base != previews.fingerprint("Ly", "xin chào", {"rate": 1.2}, "local")
    assert base != previews.fingerprint("Ly", "xin chào", {}, "other-account")


def test_cache_folder_is_bounded_and_keeps_the_new_item(env):
    folder = previews.cache_dir()
    for i in range(5):
        (folder / f"{i:024x}.wav").write_bytes(b"x" * 100)
        (folder / f"{i:024x}.json").write_text("{}")
    removed = previews.prune(keep={f"{4:024x}"}, limit=250)
    left = sorted(p.stem for p in folder.glob("*.wav"))
    assert removed == 3 and f"{4:024x}" in left and len(left) == 2


def test_store_and_read_result_roundtrip(env, tmp_path):
    audio = tmp_path / "a.wav"
    audio.write_bytes(b"RIFF0000")
    previews.store("a" * 24, audio, {"voice_id": "Ly", "voice_name": "Ly", "text": "t", "seconds": 1.0,
                                     "similarity": None, "source": "local"})
    meta = previews.read_result("a" * 24)
    assert meta["voice_id"] == "Ly" and meta["bytes"] == 8


def test_run_local_uses_engine_and_writes_cache(env, monkeypatch):
    calls = []

    def fake_local(voice_id, text, dest):
        calls.append((voice_id, text))
        dest.write_bytes(b"RIFF")
        return None

    monkeypatch.setattr(previews, "synthesize_local", fake_local)
    item = {"fingerprint": "b" * 24, "voice": LOCAL.model_dump(), "text": "xin chào", "params": {}}
    previews.run({"items": [item]})
    assert calls == [("Ly", "xin chào")]
    assert previews.read_result("b" * 24)["voice_id"] == "Ly"
    previews.run({"items": [item]})  # second run: cache hit, no engine call
    assert len(calls) == 1


def test_consent_required_for_paid_voice_is_402(env, monkeypatch):
    monkeypatch.setattr(route, "_voice", lambda vid: CLOUD)
    app = FastAPI()
    app.add_exception_handler(StudioError, studio.error_response)
    app.include_router(studio.build())
    client = TestClient(app, base_url="http://127.0.0.1")
    monkeypatch.setattr(route, "_sources", lambda: catalog.Sources(work=env / "none"))
    monkeypatch.setattr(route.catalog, "find", lambda sources, vid: CLOUD)
    body = {"voice_id": "siliconflow:Ann", "text": "xin chào"}
    response = client.post("/api/v1/studio/voices/preview", json=body)
    assert response.status_code == 402
    assert response.json()["data"]["code"] == "consent_required"
    assert "SiliconFlow" in response.json()["message"]


def test_preview_text_longer_than_200_is_rejected(env):
    app = FastAPI()
    app.add_exception_handler(StudioError, studio.error_response)
    app.include_router(studio.build())
    client = TestClient(app, base_url="http://127.0.0.1")
    response = client.post("/api/v1/studio/voices/preview", json={"voice_id": "Ly", "text": "a" * 201})
    assert response.status_code == 422


def test_cache_hit_answers_ready_with_media(env, monkeypatch):
    monkeypatch.setattr(route, "_voice", lambda vid: LOCAL)
    fp = previews.fingerprint("Ly", "xin chào", {}, "local")
    audio = env / "a.wav"
    audio.write_bytes(b"RIFF0000")
    previews.store(fp, audio, {"voice_id": "Ly", "voice_name": "Ly", "text": "xin chào", "seconds": 1.0,
                               "similarity": None, "source": "local"})
    app = FastAPI()
    app.add_exception_handler(StudioError, studio.error_response)
    app.include_router(studio.build())
    client = TestClient(app, base_url="http://127.0.0.1")
    body = client.post("/api/v1/studio/voices/preview", json={"voice_id": "Ly", "text": "xin chào"}).json()
    assert body["state"] == "ready"
    assert body["media"]["url"].endswith(f"/voice-previews/{fp}.wav")


def test_compare_needs_two_to_four_distinct_voices(env):
    app = FastAPI()
    app.add_exception_handler(StudioError, studio.error_response)
    app.include_router(studio.build())
    client = TestClient(app, base_url="http://127.0.0.1")
    one = client.post("/api/v1/studio/voices/compare", json={"voice_ids": ["Ly"], "text": "x"})
    assert one.status_code == 422
    five = client.post("/api/v1/studio/voices/compare", json={"voice_ids": list("abcde"), "text": "x"})
    assert five.status_code == 422


def test_job_results_read_from_the_job_facts(env, monkeypatch):
    started = {}

    def fake_start(engine, title, argv, **kwargs):
        started.update(kwargs)
        folder = background.engine_dir(engine) / "20260101-000000-abcdef12"
        folder.mkdir(parents=True)
        (folder / "job.json").write_text(json.dumps({"facts": kwargs["facts"], "state": "done",
                                                     "finished_at": 1, "created_at": 0}))
        return folder

    monkeypatch.setattr(background, "start", fake_start)
    monkeypatch.setattr(route, "_voice", lambda vid: LOCAL)
    monkeypatch.setattr(route, "_sources", lambda: None)
    monkeypatch.setattr(route.catalog, "find", lambda sources, vid: LOCAL)
    app = FastAPI()
    app.add_exception_handler(StudioError, studio.error_response)
    app.include_router(studio.build())
    client = TestClient(app, base_url="http://127.0.0.1")
    job = client.post("/api/v1/studio/voices/preview", json={"voice_id": "Ly", "text": "xin chào"}).json()
    assert job["state"] == "job" and job["job_id"] == "voice-preview:20260101-000000-abcdef12"
    assert started["exclusive"] == "gpu"
    status = client.get(f"/api/v1/studio/voices/previews/{job['job_id']}").json()
    assert status["state"] == "done" and status["results"][0]["error"]


def test_mixed_compare_runs_local_on_gpu_and_cloud_in_its_own_job(env, monkeypatch):
    calls = []

    def fake_start(engine, title, argv, **kwargs):
        calls.append((title, kwargs))
        folder = background.engine_dir(engine) / f"20260101-00000{len(calls)}-abcdef1{len(calls)}"
        folder.mkdir(parents=True)
        (folder / "job.json").write_text(json.dumps({"facts": kwargs["facts"], "state": "done",
                                                     "finished_at": 1, "created_at": 0}))
        return folder

    monkeypatch.setattr(background, "start", fake_start)
    voices = {"Ly": LOCAL, "siliconflow:Ann": CLOUD}
    monkeypatch.setattr(route, "_voice", lambda vid: voices[vid])
    monkeypatch.setattr(route, "_account", lambda voice: "acct")
    app = FastAPI()
    app.add_exception_handler(StudioError, studio.error_response)
    app.include_router(studio.build())
    client = TestClient(app, base_url="http://127.0.0.1")
    out = client.post("/api/v1/studio/voices/compare",
                      json={"voice_ids": ["Ly", "siliconflow:Ann"], "text": "xin chào", "consent": True}).json()
    assert len(out["job_ids"]) == 2 and out["job_id"] == out["job_ids"][0]
    local, cloud = calls
    assert local[1]["exclusive"] == "gpu" and cloud[1]["exclusive"] is None
    assert json.loads(local[1]["facts"]["fingerprints"]) != json.loads(cloud[1]["facts"]["fingerprints"])
    combined = client.get("/api/v1/studio/voices/compare/results",
                          params={"jobs": ",".join(out["job_ids"])}).json()
    assert combined["state"] == "done"
    # Not made yet: each voice still has its name, so the screen shows two cards that wait.
    assert [(r["voice_id"], r["name"]) for r in combined["results"]] == [(LOCAL.id, LOCAL.name), (CLOUD.id, CLOUD.name)]


def test_compare_results_state_is_the_worst_active_one():
    assert route._combine(["done", "done"]) == "done"
    assert route._combine(["done", "running"]) == "running"
    assert route._combine(["queued", "done"]) == "running"
    assert route._combine(["done", "failed"]) == "failed"
    assert route._combine(["cancelled", "done"]) == "cancelled"


def test_pitch_and_emotion_are_not_offered_nor_accepted():
    minimax = VoiceOut(id="minimax-tts:x", name="x", provider="MiniMax", engine="MiniMax", kind="tts",
                       source="api", state="ready", adjustable=providers._adjustable("minimax-tts"))
    assert {p.key for p in minimax.adjustable} == {"rate", "volume"}
    with pytest.raises(StudioError) as err:
        route._check_params(minimax, {"pitch": 1.0})
    assert err.value.status == 422 and err.value.code == "param_not_supported"
    kling = VoiceOut(id="useapi-kling:1", name="x", provider="Kling", engine="Kling", kind="tts",
                     source="api", state="ready", adjustable=providers._adjustable("useapi-kling"))
    assert kling.adjustable == []
    with pytest.raises(StudioError):
        route._check_params(kling, {"emotion": 1.0})
