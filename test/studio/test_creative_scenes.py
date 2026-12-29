"""Storyboards as the scene editor sees them: revision, stale saves, real film stills. No render, no network."""

import hashlib
import json
import shutil
from pathlib import Path

import pytest

EXAMPLE = Path(__file__).resolve().parents[2] / "app" / "creative" / "examples" / "ocean" / "drained_ocean.json"


@pytest.fixture(autouse=True)
def open_api(monkeypatch):
    from app.config import config
    monkeypatch.setitem(config.app, "api_key", "")
    monkeypatch.setenv("MPT_ALLOWED_HOSTS", "testserver")
    monkeypatch.delenv("MPT_STUDIO_TOKEN", raising=False)


@pytest.fixture
def made(studio_home):
    folder = studio_home / "videos" / "t1"
    folder.mkdir(parents=True)
    shutil.copy(EXAMPLE, folder / "directed.json")
    return folder


def _token(client):
    items = client.get("/api/v1/studio/creative/storyboards").json()
    return next(i["id"] for i in items if i["origin"] == "made")


def test_detail_carries_the_revision_of_the_file(client, made):
    token = _token(client)
    detail = client.get(f"/api/v1/studio/creative/storyboards/{token}").json()
    text = (made / "directed.json").read_text("utf-8")
    assert detail["revision"] == hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def test_save_with_a_stale_revision_is_refused(client, made):
    token = _token(client)
    body = {"revision": "0" * 16, "shots": []}
    response = client.put(f"/api/v1/studio/creative/storyboards/{token}", json=body)
    assert response.status_code == 409
    assert response.json()["data"]["code"] == "stale_revision"


def test_save_writes_a_new_version_and_keeps_the_original(client, made):
    token = _token(client)
    detail = client.get(f"/api/v1/studio/creative/storyboards/{token}").json()
    original = (made / "directed.json").read_text("utf-8")
    shot = detail["shots_detail"][0]
    body = {"revision": detail["revision"], "shots": [{"id": shot["id"], "narration": "Câu mới ngắn gọn."}]}
    response = client.put(f"/api/v1/studio/creative/storyboards/{token}", json=body)
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["token"] != token
    assert (made / "directed.json").read_text("utf-8") == original
    again = client.get(f"/api/v1/studio/creative/storyboards/{result['token']}").json()
    assert again["shots_detail"][0]["narration"] == "Câu mới ngắn gọn."


def test_finished_film_is_the_still_of_its_storyboard(client, made):
    (made / "final.mp4").write_bytes(b"\x00\x00\x00\x18ftypmp42")
    items = client.get("/api/v1/studio/creative/storyboards").json()
    item = next(i for i in items if i["origin"] == "made")
    assert item["film"] is not None
    assert item["film"]["url"]


def test_example_storyboards_have_no_still(client):
    items = client.get("/api/v1/studio/creative/storyboards").json()
    for item in items:
        if item["origin"] == "example":
            assert item["film"] is None
