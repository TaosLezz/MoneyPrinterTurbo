"""Offline tests for the voice list: fake VieNeu folder, fake profiles, temp preference store."""

import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.controllers import studio
from app.studio.errors import StudioError
from app.studio.voices import catalog

PID = "a" * 24


def _all(client, **params):
    """Every page of the list (the list is paged at 200 at most)."""
    first = client.get("/api/v1/studio/voices", params={"size": 200, **params}).json()
    items = list(first["items"])
    page = 2
    while len(items) < first["total"]:
        more = client.get("/api/v1/studio/voices", params={"size": 200, "page": page, **params}).json()
        items += more["items"]
        page += 1
    return {"items": items, "total": first["total"]}


@pytest.fixture
def work(tmp_path, monkeypatch):
    root = tmp_path / "work"
    (root / "model").mkdir(parents=True)
    presets = {"presets": {
        "Ly": {"description": "Ly (nữ · mẫu)"},
        "Binh": {"description": "Bình (nam)"},
        "Other": {"description": "không chọn"},
    }}
    (root / "model" / "voices.json").write_text(json.dumps(presets), "utf8")
    folder = root / "voice-profiles" / PID
    folder.mkdir(parents=True)
    (folder / "profile.json").write_text(json.dumps({"name": "Giọng Hà", "text": "xin chào"}), "utf8")
    (folder / "ref.wav").write_bytes(b"RIFF")
    monkeypatch.setenv("MPT_STUDIO_DATA", str(tmp_path / "data"))
    monkeypatch.delenv("MPT_STUDIO_TOKEN", raising=False)
    monkeypatch.setattr("app.studio.voices.catalog.TURBO_FILES", ("missing.safetensors",))
    from app.controllers.studio import voices as route
    monkeypatch.setattr(route, "_sources", lambda: catalog.Sources(work=root))
    return root


@pytest.fixture
def client(work):
    app = FastAPI()
    app.add_exception_handler(StudioError, studio.error_response)
    app.include_router(studio.build())
    return TestClient(app, base_url="http://127.0.0.1")  # loopback Host: studio host guard


def test_lists_only_selectable_presets_and_profiles(client):
    body = _all(client)
    ids = [v["id"] for v in body["items"]]
    assert "Ly" in ids and "Binh" in ids and "Other" not in ids
    assert f"v3:ref-{PID}" in ids and f"f5:{PID}" in ids
    assert body["total"] == len(ids)


def test_turbo_missing_is_shown_with_reason_not_hidden(client):
    rows = {v["id"]: v for v in _all(client)["items"]}
    turbo = rows["v3:Quỳnh Anh"]
    assert turbo["state"] == "missing_model"
    assert turbo["reason"] and turbo["action"]


def test_f5_profile_carries_licence_and_unknown_state(client):
    rows = {v["id"]: v for v in _all(client)["items"]}
    assert rows[f"f5:{PID}"]["licence"].startswith("F5 Vietnamese ViVoice")
    assert rows[f"f5:{PID}"]["state"] == "unknown"


def test_search_ignores_accents_and_filters(client):
    hit = client.get("/api/v1/studio/voices", params={"q": "binh"}).json()["items"]
    assert [v["id"] for v in hit] == ["Binh"]
    only_profiles = client.get("/api/v1/studio/voices", params={"kind": "profile"}).json()
    assert only_profiles["total"] == 2
    api_rows = client.get("/api/v1/studio/voices", params={"source": "api"}).json()["items"]
    assert api_rows and all(v["source"] == "api" and v["provider"] for v in api_rows)


def test_paging_reports_total(client):
    page = client.get("/api/v1/studio/voices", params={"size": 2, "page": 2}).json()
    assert page["total"] >= 4 and len(page["items"]) == 2 and page["page"] == 2


def test_favourite_and_recent_are_stored_on_server(client, work, tmp_path):
    fav = client.put("/api/v1/studio/voices/Ly/favourite", json={"favourite": True})
    assert fav.status_code == 200 and fav.json()["favourites"] == ["Ly"]
    client.post("/api/v1/studio/voices/Binh/recent")
    listing = client.get("/api/v1/studio/voices", params={"tab": "favourite"}).json()
    assert [v["id"] for v in listing["items"]] == ["Ly"] and listing["items"][0]["favourite"]
    saved = json.loads((tmp_path / "data" / "voice_prefs.json").read_text("utf8"))
    assert saved["recents"] == ["Binh"]


def test_unknown_voice_is_not_found(client):
    response = client.put("/api/v1/studio/voices/nope/favourite", json={"favourite": True})
    assert response.status_code == 404
    assert response.json()["data"]["code"] == "not_found"
