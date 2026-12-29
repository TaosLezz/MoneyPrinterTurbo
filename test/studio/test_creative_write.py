"""Creative Engine write side: builds, topic requests, batches. Fake child processes only.

The background runner really starts a supervisor; the child it runs is a small script that
prints the engine's stage lines and writes the files the read side expects. No render, no network.
"""

import json
import shutil
import sys
import time
from pathlib import Path

import pytest

from app.creative.contracts import CreativeRequest, CreativeResult
from app.studio.creative import jobs, writers

EXAMPLE = Path(__file__).resolve().parents[2] / "app" / "creative" / "examples" / "ocean" / "drained_ocean.json"

FAKE_CHILD = '''
import pathlib, sys, time
args = sys.argv[1:]
out = pathlib.Path(args[args.index("--out") + 1])
out.mkdir(parents=True, exist_ok=True)
for step in ("research 10%", "shots 50%"):
    print(step, flush=True)
    time.sleep(0.2)
if "--request" in args:
    from app.creative.contracts import CreativeResult, CreativeRequest
    req = CreativeRequest.model_validate_json(pathlib.Path(args[args.index("--request") + 1]).read_text("utf-8"))
    (out / "result.json").write_text(CreativeResult(request=req).model_dump_json(), "utf-8")
print("done 100%", flush=True)
'''


@pytest.fixture(autouse=True)
def open_api(monkeypatch):
    """The isolated config may set an API key; these tests exercise the routes, not the key."""
    from app.config import config
    monkeypatch.setitem(config.app, "api_key", "")
    monkeypatch.setenv("MPT_ALLOWED_HOSTS", "testserver")  # TestClient's host name
    monkeypatch.delenv("MPT_STUDIO_TOKEN", raising=False)


@pytest.fixture
def fake_child(tmp_path, monkeypatch):
    script = tmp_path / "fake_child.py"
    script.write_text(FAKE_CHILD, "utf-8")
    monkeypatch.setenv("MPT_STUDIO_JOBS", str(tmp_path / "jobs"))
    monkeypatch.setattr(jobs, "_cmd", lambda *args: [sys.executable, str(script), *args])
    return script


@pytest.fixture
def ready_free(monkeypatch):
    monkeypatch.setattr(writers, "readiness", lambda: writers.Readiness(ready=True, writers=[], paid=[]))


@pytest.fixture
def made_board(studio_home):
    folder = studio_home / "videos" / "t1"
    folder.mkdir(parents=True)
    shutil.copy(EXAMPLE, folder / "directed.json")
    return folder


def _wait(client, url, states, seconds=20):
    deadline = time.time() + seconds
    while time.time() < deadline:
        body = client.get(url).json()
        if body.get("state") in states:
            return body
        time.sleep(0.2)
    raise AssertionError(f"{url} did not reach {states}: {body}")


def test_writers_reports_five_roles(client):
    body = client.get("/api/v1/studio/creative/writers").json()
    assert len(body["writers"]) == 5
    assert isinstance(body["ready"], bool)


def test_estimate_matches_legacy_numbers(client):
    body = client.get("/api/v1/studio/creative/writers/estimate?count=3").json()
    assert body == {"minimum": 2 + 2 + 9, "maximum": 2 + 2 + 2 + 27}  # calls=4 for count 3


def test_build_refuses_problems_with_grouped_list(client, made_board, monkeypatch):
    token = client.get("/api/v1/studio/creative/storyboards").json()[0]["id"]
    from app.creative import pipeline
    monkeypatch.setattr(pipeline, "check", lambda board: ["s1: thiếu lời", "s2: thiếu lời"])
    response = client.post("/api/v1/studio/creative/films", json={"token": token, "draft": True})
    assert response.status_code == 422
    assert response.json()["data"]["problems"] == ["Cảnh s1, s2: thiếu lời"]


def test_build_is_idempotent_while_running_and_finishes(client, made_board, fake_child, monkeypatch):
    token = client.get("/api/v1/studio/creative/storyboards").json()[0]["id"]
    from app.creative import pipeline
    monkeypatch.setattr(pipeline, "check", lambda board: [])
    from app.creative import render
    monkeypatch.setattr(render, "blender", lambda: "/fake/blender")  # no Blender render here
    first = client.post("/api/v1/studio/creative/films", json={"token": token, "draft": True}).json()
    second = client.post("/api/v1/studio/creative/films", json={"token": token, "draft": True}).json()
    assert first["job_id"] and first["job_id"] == second["job_id"]
    done = _wait(client, "/api/v1/studio/creative/films/t1/build", {"finished", "failed"})
    assert done["state"] == "finished"


def test_stop_on_idle_film_is_harmless(client, made_board):
    body = client.post("/api/v1/studio/creative/films/t1/build/stop").json()
    assert body["state"] == "idle"


def test_paid_request_needs_consent(client, monkeypatch):
    monkeypatch.setattr(writers, "readiness", lambda: writers.Readiness(
        ready=True, writers=[], paid=["cloud/model-x"]))
    response = client.post("/api/v1/studio/creative/requests", json={"topic": "Biển sâu"})
    assert response.status_code == 422
    assert response.json()["data"]["code"] == "consent_required"


def test_budget_needs_prices(client, monkeypatch):
    monkeypatch.setattr(writers, "readiness", lambda: writers.Readiness(
        ready=True, writers=[], paid=["cloud/model-x"]))
    response = client.post("/api/v1/studio/creative/requests",
                           json={"topic": "Biển sâu", "consent": True, "budget_usd": 5})
    assert response.status_code == 422
    assert response.json()["data"]["code"] == "prices_required"


def test_missing_writer_is_unavailable_not_a_crash(client, monkeypatch):
    monkeypatch.setattr(writers, "readiness", lambda: writers.Readiness(
        ready=False, writers=[], missing="Ollama chưa có tên model"))
    response = client.post("/api/v1/studio/creative/requests", json={"topic": "Biển sâu"})
    assert response.status_code == 424
    assert response.json()["data"]["code"] == "writer_missing"


def test_request_runs_and_shows_in_batches(client, fake_child, ready_free):
    body = client.post("/api/v1/studio/creative/requests",
                       json={"topic": "Biển sâu", "count": 2, "seconds": 30}).json()
    name = body["id"]
    detail = _wait(client, f"/api/v1/studio/creative/requests/{name}", {"done", "failed", "written"})
    assert detail["state"] in ("done", "written")
    assert client.get("/api/v1/studio/creative/requests").json()[0]["id"] == name
    batch = client.get(f"/api/v1/studio/creative/batches/{name}").json()
    assert batch["engine"] == "creative"
    assert batch["count"] == 2


def test_request_bad_seconds_rejected(client, ready_free):
    response = client.post("/api/v1/studio/creative/requests", json={"topic": "x", "seconds": 12})
    assert response.status_code == 422
