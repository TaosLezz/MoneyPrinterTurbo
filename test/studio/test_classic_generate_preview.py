"""/classic/generate hands the finished full narration to the run (voice_preview), once, with no second purchase."""

import hashlib

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.controllers import studio
from app.services import webui_task
from app.studio import errors
from app.studio.classic import admission, consent_record, generation, narration
from app.studio.classic.admission import CheckOut

BODY_SIG = hashlib.sha256(b"inputs-preview").hexdigest()
SCRIPT = "Xin chào các bạn."
VOICE = "edge-vi-VN-HoaiMyNeural"


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("MPT_HOME", str(tmp_path / "home"))
    monkeypatch.setattr(consent_record, "record_path", lambda: tmp_path / "studio" / "classic-consents.json")
    consent_record.reset_cache()
    admission._active.clear()
    submitted = []

    def fake_submit(**kwargs):
        submitted.append(kwargs)
        return kwargs["task_id"]

    monkeypatch.setattr(webui_task, "submit_generation", fake_submit)
    monkeypatch.setattr(webui_task, "is_generation_active", lambda task_id: True)
    monkeypatch.setattr(admission, "worker_charge_kwargs", lambda params: {})
    monkeypatch.setattr(generation, "stage_uploads", lambda run, task_id, params: None)
    monkeypatch.setattr(admission, "check", lambda *a, **k: CheckOut(ok=True, consents=[], signature=BODY_SIG))
    app = FastAPI()
    app.add_exception_handler(errors.StudioError, studio.error_response)
    app.include_router(studio.build())
    return TestClient(app, base_url="http://127.0.0.1"), submitted, monkeypatch, tmp_path


def _body(script=SCRIPT):
    return {"params": {"video_subject": "chủ đề", "video_script": script, "voice_name": VOICE},
            "signature": BODY_SIG, "consents": []}


def test_full_preview_is_handed_to_the_run_and_copied_into_its_folder(env, monkeypatch):
    client, submitted, mp, tmp = env
    audio = tmp / "preview.mp3"
    audio.write_bytes(b"ID3fake")
    calls = []

    def fake_stage(task_id, script, voice_name, rate, volume):
        calls.append((task_id, script, voice_name, rate, volume))
        return {"script": script, "voice_name": voice_name, "voice_rate": rate, "voice_volume": volume,
                "audio_file": str(audio), "duration": 2.0, "sub_maker": None}

    mp.setattr(narration, "stage_for_task", fake_stage)
    r = client.post("/api/v1/studio/classic/generate", json=_body())
    assert r.status_code == 200 and len(submitted) == 1
    assert calls and calls[0][1] == SCRIPT and calls[0][2] == VOICE
    assert submitted[0]["voice_preview"]["audio_file"] == str(audio)


def test_no_preview_means_the_run_makes_its_own_voice(env, monkeypatch):
    client, submitted, mp, _ = env
    mp.setattr(narration, "stage_for_task", lambda *a: None)
    r = client.post("/api/v1/studio/classic/generate", json=_body())
    assert r.status_code == 200 and submitted[0]["voice_preview"] is None


def test_preview_copy_is_removed_when_the_submission_fails(env, monkeypatch):
    client, submitted, mp, tmp = env
    copied = tmp / "tasks" / "copy.mp3"
    copied.parent.mkdir(parents=True)
    copied.write_bytes(b"ID3fake")
    mp.setattr(narration, "stage_for_task", lambda task_id, *a: {"audio_file": str(copied), "duration": 2.0,
                                                               "script": SCRIPT, "voice_name": VOICE,
                                                               "voice_rate": 1.0, "voice_volume": 1.0,
                                                               "sub_maker": None})

    def boom(**kwargs):
        raise RuntimeError("queue refused")

    mp.setattr(webui_task, "submit_generation", boom)
    r = client.post("/api/v1/studio/classic/generate", json=_body())
    assert r.status_code == 500
    assert not copied.exists()
