"""Capabilities and status: shape, no absolute paths, cache, fast answers, no model loads."""

import time

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.controllers import studio
from app.studio import system
from app.studio.errors import StudioError


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("MPT_STUDIO_TOKEN", "")
    monkeypatch.setenv("MPT_CREATIVE_HOME", str(tmp_path / "creative"))
    monkeypatch.setattr(system, "storage_root", lambda: tmp_path / "data")
    monkeypatch.setattr(system, "_cache", {"at": 0.0, "items": []})
    app = FastAPI()
    app.add_exception_handler(StudioError, studio.error_response)
    app.include_router(studio.build())
    return TestClient(app, base_url="http://127.0.0.1")


def test_capabilities_have_the_contract_shape(client):
    started = time.perf_counter()
    response = client.get("/api/v1/studio/system/capabilities")
    elapsed = time.perf_counter() - started
    assert response.status_code == 200, response.text
    items = response.json()["items"]
    ids = {i["id"] for i in items}
    for required in ("ffmpeg", "blender", "gpu", "platform", "ollama", "writer", "turbo",
                     "cuda_python", "codex", "hermes", "library"):
        assert required in ids, required
    for item in items:
        assert item["state"] in ("ready", "missing", "unknown")
        assert item["label"] and "detail" in item
    assert elapsed < 3.0  # generous for CI; the target is under one second


def test_capabilities_never_show_absolute_paths(client, tmp_path):
    text = client.get("/api/v1/studio/system/capabilities?refresh=1").text
    assert str(tmp_path) not in text
    assert "/Users/" not in text and "C:\\" not in text


def test_capabilities_are_cached_until_refresh(client, monkeypatch):
    calls = {"n": 0}
    original = system._probes

    def counting():
        calls["n"] += 1
        return original()

    monkeypatch.setattr(system, "_probes", counting)
    client.get("/api/v1/studio/system/capabilities")
    client.get("/api/v1/studio/system/capabilities")
    assert calls["n"] == 1
    client.get("/api/v1/studio/system/capabilities?refresh=1")
    assert calls["n"] == 2


def test_missing_model_is_reported_as_missing_not_loaded(client):
    items = {i["id"]: i for i in client.get("/api/v1/studio/system/capabilities").json()["items"]}
    assert items["whisper"]["state"] in ("ready", "missing")
    assert items["whisper"]["hint"] or items["whisper"]["state"] == "ready"


def test_status_shape_and_disks_without_paths(client, tmp_path):
    response = client.get("/api/v1/studio/system/status")
    assert response.status_code == 200, response.text
    body = response.json()
    assert set(body) >= {"gpu", "disks", "library", "heavy_job_running"}
    assert body["gpu"] is None or {"name", "vram_used_mb", "vram_total_mb"} <= set(body["gpu"])
    for disk in body["disks"]:
        assert set(disk) == {"label", "free_gb", "total_gb", "low"}
        assert str(tmp_path) not in str(disk)
    assert body["library"]["status"] and "pending" in body["library"]


def test_heavy_job_detected_by_render_lock(tmp_path, monkeypatch):
    from filelock import FileLock

    monkeypatch.setattr(system, "_vn_work", lambda: tmp_path)
    assert system.heavy_job_running() is False
    holder = FileLock(str(tmp_path / "render.lock"))
    holder.acquire()
    try:
        assert system.heavy_job_running() is True
    finally:
        holder.release()


def test_notices_show_only_low_disks_and_a_real_update(client, monkeypatch):
    from app.services import version_checker
    from app.studio import system

    snapshot = version_checker.UpdateCheckSnapshot
    monkeypatch.setattr(system, "disks", lambda: [
        {"label": "A", "free_gb": 12.0, "total_gb": 228.0, "low": True},
        {"label": "B", "free_gb": 500.0, "total_gb": 1000.0, "low": False},
    ])
    monkeypatch.setattr(version_checker, "poll_available_update", lambda _v: snapshot(complete=False))
    body = client.get("/api/v1/studio/system/notices").json()
    assert [d["label"] for d in body["low_disks"]] == ["A"] and body["update"] is None

    monkeypatch.setattr(version_checker, "poll_available_update", lambda _v: snapshot(True, "9.9.9"))
    update = client.get("/api/v1/studio/system/notices").json()["update"]
    assert update["version"] == "9.9.9" and update["url"].startswith("https://github.com/")
