"""An unknown voice id is refused in /classic/check and before a narration job starts. Fakes only, no TTS call."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.controllers import studio
from app.studio import errors
from app.studio.classic import admission, narration


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("MPT_HOME", str(tmp_path / "home"))
    monkeypatch.delenv("MPT_STUDIO_TOKEN", raising=False)
    app = FastAPI()
    app.add_exception_handler(errors.StudioError, studio.error_response)
    app.include_router(studio.build())
    return TestClient(app, base_url="http://127.0.0.1")


def test_listed_edge_voice_is_known_unknown_one_is_not():
    assert admission.voice_known("vi-VN-HoaiMyNeural-Female") is True
    assert admission.voice_known("vi-VN-HoaiMyNeural") is True
    assert admission.voice_known("vi-VN-NoSuchNeural-Female") is False


def test_provider_without_a_read_voice_list_is_not_refused_on_a_guess():
    assert admission.voice_known("minimax:someone") is None
    assert admission.voice_known("") is None


def test_check_refuses_an_unknown_voice(client):
    body = {"video_subject": "Đại dương", "video_source": "pexels", "voice_name": "vi-VN-NoSuchNeural-Female"}
    result = client.post("/api/v1/studio/classic/check", json=body).json()
    voice = [p for p in result["problems"] if p["field"] == "voice_name"]
    assert voice and "không có trong danh sách" in voice[0]["message"]
    assert result["ok"] is False


def test_check_accepts_a_listed_voice(client):
    body = {"video_subject": "Đại dương", "video_source": "pexels", "voice_name": "vi-VN-HoaiMyNeural-Female"}
    result = client.post("/api/v1/studio/classic/check", json=body).json()
    assert not [p for p in result["problems"] if p["field"] == "voice_name"]


def test_narration_with_unknown_voice_starts_no_job(client, tmp_path, monkeypatch):
    started = []
    monkeypatch.setattr(narration.background, "start", lambda *a, **k: started.append(a) or None, raising=False)
    r = client.post("/api/v1/studio/classic/narration",
                    json={"text": "Xin chào.", "sample": True, "voice_name": "vi-VN-NoSuchNeural-Female"})
    assert r.status_code == 422 and r.json()["data"]["code"] == "voice_unknown"
    assert started == []
