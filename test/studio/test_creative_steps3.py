"""Step 3: storyboard edits, 3D model library, local series, one batch model. Fake children only."""

import json
import shutil
import sys
import time
from datetime import date
from pathlib import Path

import pytest

from app.creative import models as engine_models
from app.creative import pipeline
from app.studio import batches as batch_service
from app.studio.creative import edits, jobs, library, series, writers
from app.studio.creative.boards import _encode

EXAMPLE = Path(__file__).resolve().parents[2] / "app" / "creative" / "examples" / "ocean" / "drained_ocean.json"
FAKE = '''
import pathlib, sys, time
args = sys.argv[1:]
folder = pathlib.Path(args[-1])
folder.mkdir(parents=True, exist_ok=True)
print("Viết 1 Mở đầu", flush=True)
time.sleep(0.2)
print("Dựng phim 1", flush=True)
(folder / "1").mkdir(exist_ok=True)
print("Xong tập 1", flush=True)
'''


@pytest.fixture(autouse=True)
def open_api(monkeypatch):
    from app.config import config
    monkeypatch.setitem(config.app, "api_key", "")
    monkeypatch.setenv("MPT_ALLOWED_HOSTS", "testserver")
    monkeypatch.delenv("MPT_STUDIO_TOKEN", raising=False)


@pytest.fixture
def jobs_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("MPT_STUDIO_JOBS", str(tmp_path / "jobs"))
    return tmp_path


@pytest.fixture
def fake_children(tmp_path, monkeypatch, jobs_dir):
    script = tmp_path / "fake.py"
    script.write_text(FAKE, "utf-8")
    monkeypatch.setattr(series, "_argv", lambda folder: [sys.executable, str(script), str(folder)])
    monkeypatch.setattr(jobs, "_cmd", lambda *a: [sys.executable, str(script), *a])
    monkeypatch.setattr(writers, "readiness", lambda: writers.Readiness(ready=True, writers=[], paid=[]))


@pytest.fixture
def made(studio_home):
    folder = studio_home / "videos" / "t1"
    folder.mkdir(parents=True)
    shutil.copy(EXAMPLE, folder / "directed.json")
    return folder


def _token(client):
    return _encode("videos/t1/directed.json")


def test_edit_narration_saves_new_version_and_keeps_original(client, made):
    text = (made / "directed.json").read_text("utf-8")
    rev = edits.revision_of(text)
    shot = json.loads(text)["shots"][0]["id"]
    body = {"revision": rev, "shots": [{"id": shot, "narration": "Câu mới, ngắn và rõ."}]}
    response = client.put(f"/api/v1/studio/creative/storyboards/{_token(client)}", json=body)
    assert response.status_code == 200, response.text
    result = response.json()
    assert (made / "directed.json").read_text("utf-8") == text  # original untouched
    assert result["token"] != _token(client)
    assert result["redraw_shots"] == []  # words do not redraw the picture
    assert shot in result["sound_only_shots"]


def test_stale_revision_is_refused(client, made):
    shot = json.loads((made / "directed.json").read_text("utf-8"))["shots"][0]["id"]
    response = client.put(f"/api/v1/studio/creative/storyboards/{_token(client)}",
                          json={"revision": "0" * 16, "shots": [{"id": shot, "narration": "x"}]})
    assert response.status_code == 409


def test_duration_change_says_redraw(client, made):
    data = json.loads((made / "directed.json").read_text("utf-8"))
    shot = data["shots"][0]
    rev = edits.revision_of((made / "directed.json").read_text("utf-8"))
    response = client.put(f"/api/v1/studio/creative/storyboards/{_token(client)}",
                          json={"revision": rev, "shots": [{"id": shot["id"], "duration": shot["duration"] + 1}]})
    assert response.status_code == 200, response.text
    assert shot["id"] in response.json()["redraw_shots"]


def test_invalid_duration_is_refused_and_nothing_written(client, made):
    rev = edits.revision_of((made / "directed.json").read_text("utf-8"))
    shot = json.loads((made / "directed.json").read_text("utf-8"))["shots"][0]["id"]
    response = client.put(f"/api/v1/studio/creative/storyboards/{_token(client)}",
                          json={"revision": rev, "shots": [{"id": shot, "duration": 500}]})
    assert response.status_code == 422
    assert not any(p.name != "t1" for p in (made.parent).iterdir())


def test_problems_refuse_the_save(client, made, monkeypatch):
    monkeypatch.setattr(pipeline, "check", lambda board: ["s1: thiếu lời"])
    rev = edits.revision_of((made / "directed.json").read_text("utf-8"))
    shot = json.loads((made / "directed.json").read_text("utf-8"))["shots"][0]["id"]
    response = client.put(f"/api/v1/studio/creative/storyboards/{_token(client)}",
                          json={"revision": rev, "shots": [{"id": shot, "narration": "x"}]})
    assert response.status_code == 422
    assert response.json()["data"]["code"] == "storyboard_problems"


def test_model_delete_removes_only_its_files(client, studio_home, monkeypatch):
    lib = studio_home / "models"
    monkeypatch.setattr(engine_models, "LIBRARY", lib)
    folder = lib / "trex"
    folder.mkdir(parents=True)
    glb = folder / ("a" * 12 + ".glb")
    glb.write_bytes(b"glTF")
    (folder / "keep.txt").write_text("mine", "utf-8")
    entry = engine_models.Entry(id="trex", name="T-Rex", sha256="a" * 64, bytes=4, licence="CC0",
                                added=date.today().isoformat(), triangles=1, skinned=False)
    (folder / "model.json").write_text(entry.model_dump_json(), "utf-8")
    response = client.delete("/api/v1/studio/creative/models/trex")
    assert response.status_code == 204
    assert not glb.exists() and not (folder / "model.json").exists()
    assert (folder / "keep.txt").exists()  # the folder stays because something else is there


def test_model_guide_and_starter_is_a_separate_action(client):
    body = client.get("/api/v1/studio/creative/models/guide").json()
    assert body["formats"] == [".glb"]
    assert "CC-BY" in body["licences"]


def test_series_runs_as_durable_job_with_stages(client, fake_children):
    response = client.post("/api/v1/studio/creative/series", json={"topic": "Bí ẩn đại dương"})
    assert response.status_code == 200, response.text
    name = response.json()["id"]
    deadline = time.time() + 20
    while time.time() < deadline:
        detail = client.get(f"/api/v1/studio/creative/series/{name}").json()
        if detail["state"] in ("finished", "failed"):
            break
        time.sleep(0.2)
    assert detail["state"] == "finished"
    assert detail["episodes"][0]["stage"] == "done"
    assert len(detail["episodes"]) == 5
    assert detail["episodes"][1]["stage"] == "waiting"


def test_batch_creative_resumes_without_double_submit(client, fake_children, monkeypatch):
    from app.studio.creative import requests as requests_service
    calls = []
    real = requests_service.create
    monkeypatch.setattr(requests_service, "create", lambda body: calls.append(body) or real(body))
    created = client.post("/api/v1/studio/batches", json={"engine": "creative", "topic": "Biển sâu",
                                                           "options": {"count": 2}}).json()
    assert created["engine"] == "creative"
    again = client.get(f"/api/v1/studio/batches/{created['id']}").json()
    assert again["id"] == created["id"]
    assert len(calls) == 1
    assert len(batch_service._record(created["id"])["children"]) == 1


def test_batch_retry_on_series_is_refused(client, fake_children):
    created = client.post("/api/v1/studio/batches", json={"engine": "series", "topic": "Biển sâu"}).json()
    response = client.post(f"/api/v1/studio/batches/{created['id']}/items/1/retry")
    assert response.status_code == 422


def test_batch_cancel_marks_cancelled(client, fake_children):
    created = client.post("/api/v1/studio/batches", json={"engine": "creative", "topic": "Rạn san hô"}).json()
    body = client.post(f"/api/v1/studio/batches/{created['id']}/cancel").json()
    assert body["state"] == "cancelled"
