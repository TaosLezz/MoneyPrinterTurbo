"""Characters: built-in cast, revision checks, locked voices, rules casting, audition gating."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.controllers import studio
from app.controllers.studio import characters as route
from app.studio.errors import StudioError
from app.studio.voices import characters
from app.studio.voices.models import VoiceOut


def V(id, name, gender=None, state="ready", style=()):
    return VoiceOut(id=id, name=name, provider="p", engine="e", kind="tts", source="api", state=state,
                    gender=gender, style=list(style))


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("MPT_STUDIO_DATA", str(tmp_path / "data"))
    monkeypatch.delenv("MPT_STUDIO_TOKEN", raising=False)
    monkeypatch.setattr(route, "_sources", lambda: None)
    pool = [V("a", "An", "Female"), V("b", "Bình", "Male"), V("d", "Dũng", "Male"),
            V("c", "Chi", "Female", state="missing_key")]
    monkeypatch.setattr(route.catalog, "all_voices", lambda sources: pool)
    app = FastAPI()
    app.add_exception_handler(StudioError, studio.error_response)
    app.include_router(studio.build())
    return TestClient(app, base_url="http://127.0.0.1")


def test_built_in_cast_is_there_and_not_deletable(client):
    body = client.get("/api/v1/studio/characters").json()
    names = [c["name"] for c in body["items"]]
    assert names == ["Bố Bình", "Mẹ Ly", "Vinh"]
    assert all(c["built_in"] for c in body["items"])
    bad = client.delete(f"/api/v1/studio/characters/binh?revision={body['revision']}")
    assert bad.status_code == 409 and bad.json()["data"]["code"] == "built_in"


def test_stale_revision_is_refused(client):
    rev = client.get("/api/v1/studio/characters").json()["revision"]
    ok = client.post("/api/v1/studio/characters", json={"revision": rev, "name": "Ông Nam", "traits": ["nam"]})
    assert ok.status_code == 201
    stale = client.post("/api/v1/studio/characters", json={"revision": rev, "name": "Cô Nữ"})
    assert stale.status_code == 409 and stale.json()["data"]["code"] == "revision_conflict"


def test_locked_voice_is_not_changed(client):
    rev = client.get("/api/v1/studio/characters").json()["revision"]
    client.patch("/api/v1/studio/characters/ly", json={"revision": rev, "voice_id": "a", "locked": True})
    rev = client.get("/api/v1/studio/characters").json()["revision"]
    refused = client.patch("/api/v1/studio/characters/ly", json={"revision": rev, "voice_id": "b"})
    assert refused.status_code == 409 and refused.json()["data"]["code"] == "locked"


def test_rules_cast_distinct_voices_with_reasons(client):
    body = {"roles": [{"character_id": "binh", "lines": []}, {"character_id": "ly", "lines": []},
                      {"traits": ["nam"], "lines": []}], "mode": "rules"}
    out = client.post("/api/v1/studio/characters/cast", json=body).json()
    ids = [r["voice_id"] for r in out["roles"]]
    assert len(set(ids)) == 3 and "c" not in ids
    assert all(r["reason"] for r in out["roles"])
    assert out["roles"][0]["voice_id"] == "b"  # Bố Bình has the male trait


def test_rules_keep_locked_voice(client):
    rev = client.get("/api/v1/studio/characters").json()["revision"]
    client.patch("/api/v1/studio/characters/vinh", json={"revision": rev, "voice_id": "a", "locked": True})
    out = client.post("/api/v1/studio/characters/cast", json={
        "roles": [{"character_id": "vinh", "lines": []}], "mode": "rules"}).json()
    assert out["roles"][0]["voice_id"] == "a" and "khóa" in out["roles"][0]["reason"]


def test_rules_without_ready_voice_is_424(client, monkeypatch):
    monkeypatch.setattr(route.catalog, "all_voices", lambda sources: [V("c", "Chi", state="missing_key")])
    response = client.post("/api/v1/studio/characters/cast", json={
        "roles": [{"traits": ["nữ"], "lines": []}], "mode": "rules"})
    assert response.status_code == 424 and response.json()["data"]["code"] == "no_ready_voice"


def test_audition_is_424_when_voice_environment_missing(client, monkeypatch):
    monkeypatch.setattr(route, "_audition_ready", lambda: (_ for _ in ()).throw(
        StudioError(424, "audition_unavailable", "Thử giọng chưa sẵn sàng trên máy này.", "Cài bộ giọng.")))
    response = client.post("/api/v1/studio/characters/cast", json={
        "roles": [{"traits": ["nam"], "lines": ["xin chào"]}], "mode": "audition"})
    assert response.status_code == 424 and response.json()["data"]["code"] == "audition_unavailable"


def test_audition_refuses_more_than_three_roles(client, monkeypatch):
    monkeypatch.setattr(route, "_audition_ready", lambda: None)
    roles = [{"traits": [], "lines": ["xin chào"]} for _ in range(4)]
    response = client.post("/api/v1/studio/characters/cast", json={"roles": roles, "mode": "audition"})
    assert response.status_code == 422 and response.json()["data"]["code"] == "too_many_roles"


def test_store_file_is_versioned_json(client, tmp_path):
    client.get("/api/v1/studio/characters")
    rev = client.get("/api/v1/studio/characters").json()["revision"]
    client.post("/api/v1/studio/characters", json={"revision": rev, "name": "Bé Na"})
    stored = characters.store_path().read_text("utf8")
    assert '"revision"' in stored and "Bé Na" in stored


def test_audition_refuses_locked_characters(client, monkeypatch):
    monkeypatch.setattr(route, "_audition_ready", lambda: None)
    rev = client.get("/api/v1/studio/characters").json()["revision"]
    client.patch("/api/v1/studio/characters/ly", json={"revision": rev, "voice_id": "a", "locked": True})
    response = client.post("/api/v1/studio/characters/cast", json={
        "roles": [{"character_id": "ly", "lines": ["xin chào"]}], "mode": "audition"})
    assert response.status_code == 409 and response.json()["data"]["code"] == "locked"


def test_list_says_which_engines_read_each_voice_and_whether_audition_runs(client, monkeypatch):
    # Sitcom and the Creative Engine read the store when a character is chosen for them.
    body = client.get("/api/v1/studio/characters").json()
    assert body["items"] and all(item["used_by"] == ["sitcom", "creative"] for item in body["items"])
    # Audition readiness is answered before the click, with the reason in plain words.
    def unavailable():
        raise StudioError(424, "audition_unavailable", "Thiếu bộ giọng V3 Turbo nên chưa thử giọng được.",
                          "Mở Cài đặt › Mô hình giọng để tải bộ V3 Turbo.")
    monkeypatch.setattr(route, "_audition_ready", unavailable)
    audition = client.get("/api/v1/studio/characters").json()["audition"]
    assert audition == {"ready": False, "reason": "Thiếu bộ giọng V3 Turbo nên chưa thử giọng được.",
                        "action": "Mở Cài đặt › Mô hình giọng để tải bộ V3 Turbo."}
    monkeypatch.setattr(route, "_audition_ready", lambda: None)
    assert client.get("/api/v1/studio/characters").json()["audition"] == {"ready": True, "reason": "", "action": ""}
