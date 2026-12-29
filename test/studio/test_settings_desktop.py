"""Storage folder of the desktop app: refused outside the desktop app, busy, and invalid folders; writes only the preference file."""

import pytest
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

from app import desktop_storage, paths
from app.controllers.studio import settings as settings_routes
from app.studio.errors import StudioError
from app.studio.settings import desktop


@pytest.fixture
def client():
    app = FastAPI()

    @app.exception_handler(StudioError)
    async def _studio_error(_request, exc: StudioError):
        return JSONResponse(status_code=exc.status, content={"code": exc.code, "message": exc.message})

    app.include_router(settings_routes.router, prefix="/api/v1/studio")
    return TestClient(app, base_url="http://127.0.0.1")


@pytest.fixture
def runtime(tmp_path, monkeypatch):
    root = tmp_path / "runtime"
    root.mkdir()
    monkeypatch.setattr(paths, "runtime_root", lambda: root)
    monkeypatch.setattr(desktop_storage, "preference_file", lambda: root / "desktop-storage.txt")
    monkeypatch.setattr(desktop.webui_task, "has_active_generations", lambda: False)
    monkeypatch.setenv("MPT_DESKTOP", "1")
    return root


def test_read_outside_desktop_app_says_not_available(client, runtime, monkeypatch):
    monkeypatch.delenv("MPT_DESKTOP", raising=False)
    body = client.get("/api/v1/studio/settings/desktop-storage").json()
    assert body["available"] is False
    assert body["busy"] is False


def test_save_outside_desktop_app_is_refused_and_writes_nothing(client, runtime, monkeypatch, tmp_path):
    monkeypatch.delenv("MPT_DESKTOP", raising=False)
    target = tmp_path / "videos"
    target.mkdir()
    r = client.put("/api/v1/studio/settings/desktop-storage", json={"path": str(target)})
    assert r.status_code == 409 and r.json()["code"] == "desktop_only"
    assert not (runtime / "desktop-storage.txt").exists()


def test_save_writes_the_preference_file_like_the_old_page(client, runtime, tmp_path):
    target = tmp_path / "videos"
    target.mkdir()
    r = client.put("/api/v1/studio/settings/desktop-storage", json={"path": str(target)})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["configured"] == str(target)
    assert body["restart_needed"] is True
    assert (runtime / "desktop-storage.txt").read_text(encoding="utf-8") == str(target)
    # Nothing else is left in the runtime folder (no temp file).
    assert sorted(p.name for p in runtime.iterdir()) == ["desktop-storage.txt"]


def test_save_refused_while_a_video_runs(client, runtime, tmp_path, monkeypatch):
    monkeypatch.setattr(desktop.webui_task, "has_active_generations", lambda: True)
    target = tmp_path / "videos"
    target.mkdir()
    r = client.put("/api/v1/studio/settings/desktop-storage", json={"path": str(target)})
    assert r.status_code == 409 and r.json()["code"] == "busy"
    assert not (runtime / "desktop-storage.txt").exists()


def test_invalid_folder_is_refused_and_nothing_written(client, runtime, tmp_path):
    file_path = tmp_path / "a-file.txt"
    file_path.write_text("x", encoding="utf-8")
    r = client.put("/api/v1/studio/settings/desktop-storage", json={"path": str(file_path)})
    assert r.status_code == 422 and r.json()["code"] == "invalid_folder"
    assert not (runtime / "desktop-storage.txt").exists()
    r = client.put("/api/v1/studio/settings/desktop-storage", json={"path": "   "})
    assert r.status_code == 422
