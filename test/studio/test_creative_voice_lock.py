"""Voice lock ("nhân vật → giọng") for sitcom and the Creative Engine.

Without a lock the casting input is exactly what it was before: the default output is tested.
"""

import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.controllers import studio
from app.creative.contracts import CreativeRequest
from app.studio.cartoons import sitcom
from app.studio.creative import requests as requests_service
from app.studio.errors import StudioError
from app.studio.voices import characters, lock


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setenv("MPT_STUDIO_DATA", str(tmp_path / "data"))
    monkeypatch.delenv("MPT_STUDIO_TOKEN", raising=False)
    data = characters.list_characters()
    item = {"id": "bo-cua-toi", "name": "Bố Tí", "role": "Bố", "personality": "", "traits": [],
            "voice_id": "v3:Thanh Bình", "locked": True, "built_in": False}
    data["items"].append(item)
    data["revision"] += 1
    characters._write(data)
    return data


@pytest.fixture
def client(store, monkeypatch):
    from app.controllers.studio import characters as route

    monkeypatch.setattr(route, "_sources", lambda: None)
    app = FastAPI()
    app.add_exception_handler(StudioError, studio.error_response)
    app.include_router(studio.build())
    return TestClient(app, base_url="http://127.0.0.1")


def test_casting_without_lock_is_unchanged():
    assert sitcom._locked_voices(None, None) is None
    given = ["v3:Quỳnh Anh", None, None]
    assert sitcom._locked_voices(None, given) is given


def test_all_null_locks_keep_the_explicit_choice():
    given = [None, "v3:Trúc Ly", None]
    assert sitcom._locked_voices([None, None, None], given) == given
    assert sitcom._locked_voices([None, None, None], None) is None


def test_character_lock_wins_over_audition_and_explicit_voice(store):
    out = sitcom._locked_voices(["bo-cua-toi", None, None], [None, "v3:Trúc Ly", None])
    assert out == ["v3:Thanh Bình", "v3:Trúc Ly", None]
    out = sitcom._locked_voices(["bo-cua-toi", None, None], ["v3:Mạnh Dũng", None, None])
    assert out[0] == "v3:Thanh Bình"


def test_unknown_character_is_refused(store):
    with pytest.raises(StudioError) as err:
        lock.character_voice("khong-co")
    assert err.value.status == 422 and err.value.code == "character_missing"


def test_character_without_voice_is_refused(store, monkeypatch):
    data = characters.list_characters()
    data["items"][-1]["voice_id"] = None
    characters._write(data)
    with pytest.raises(StudioError) as err:
        lock.character_voice("bo-cua-toi")
    assert err.value.code == "character_no_voice"


def test_characters_list_reports_both_engines(client):
    items = client.get("/api/v1/studio/characters").json()["items"]
    assert all(i["used_by"] == ["sitcom", "creative"] for i in items)


def test_creative_request_key_is_unchanged_without_lock():
    plain = CreativeRequest(topic="đại dương")
    dumped = json.loads(plain.model_dump_json())
    assert dumped["voice"] == ""
    without = CreativeRequest(topic="đại dương", voice="")
    assert plain.key(8) == without.key(8)
    locked = CreativeRequest(topic="đại dương", voice="vi-VN-HoaiMyNeural")
    assert locked.key(8) != plain.key(8)


def test_creative_request_takes_the_character_voice(store, monkeypatch):
    monkeypatch.setattr(requests_service.writers, "readiness",
                        lambda: requests_service.writers.Readiness(ready=True, writers=[], paid=[]))
    from app.studio.creative.requests import RequestIn
    from app.studio.creative import jobs

    captured = {}

    def fake_start(key, title, args, folder):
        captured["args"] = args
        captured["folder"] = folder

    monkeypatch.setattr(jobs, "start_run", fake_start)
    monkeypatch.setattr(requests_service, "get", lambda name: None)
    requests_service.create(RequestIn(topic="đại dương", character_id="bo-cua-toi"))
    saved = json.loads((captured["folder"] / "request.json").read_text("utf-8"))
    assert saved["voice"] == "v3:Thanh Bình"


def test_creative_request_without_lock_has_empty_voice(store, monkeypatch):
    monkeypatch.setattr(requests_service.writers, "readiness",
                        lambda: requests_service.writers.Readiness(ready=True, writers=[], paid=[]))
    from app.studio.creative.requests import RequestIn
    from app.studio.creative import jobs

    captured = {}
    monkeypatch.setattr(jobs, "start_run", lambda key, title, args, folder: captured.setdefault("f", folder))
    monkeypatch.setattr(requests_service, "get", lambda name: None)
    requests_service.create(RequestIn(topic="đại dương"))
    saved = json.loads((captured["f"] / "request.json").read_text("utf-8"))
    assert "voice" not in saved  # written exactly as before the lock existed
