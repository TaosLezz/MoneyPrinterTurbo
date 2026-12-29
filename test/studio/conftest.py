"""Shared fixtures for Studio API tests: offline, everything under tmp_path."""

import pytest


@pytest.fixture
def studio_home(tmp_path, monkeypatch):
    home = tmp_path / "creative"
    (home / "videos").mkdir(parents=True)
    (home / "models").mkdir(parents=True)
    monkeypatch.setenv("MPT_CREATIVE_HOME", str(home))
    monkeypatch.delenv("MPT_STUDIO_TOKEN", raising=False)
    return home


@pytest.fixture
def client(studio_home):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from app.controllers import studio

    from app.studio.errors import StudioError

    app = FastAPI()
    app.add_exception_handler(StudioError, studio.error_response)
    app.include_router(studio.build())
    return TestClient(app, base_url="http://127.0.0.1")  # loopback Host: studio host guard


@pytest.fixture
def jobs_home(tmp_path, monkeypatch):
    """Runner data under tmp_path. Children are stopped at the end of each test."""
    root = tmp_path / "jobs"
    monkeypatch.setenv("MPT_STUDIO_JOBS", str(root))
    from app.studio import background

    background._RECORD_CACHE.clear()
    yield root
    for engine_folder in root.glob("*") if root.exists() else []:
        for run in engine_folder.glob("*"):
            if (run / "job.json").exists():
                try:
                    background.cancel(run)
                except Exception:
                    pass
