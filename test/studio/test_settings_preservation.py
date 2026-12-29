"""The ten rules of the settings screen, one test each. Offline, tmp files only.

A fake config.toml with comments, unknown keys, an unknown section, absolute and Windows paths,
and Vietnamese text is written to tmp_path. The real save path (app/config/config.py) is used.
Each rule is also checked through the HTTP API the screen calls (FastAPI TestClient).
Which rule each test proves is listed in docs/migration/CONFIGURATION.md.
"""

import hashlib
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

from app.config import config as cfg
from app.controllers.studio import settings as settings_routes
from app.services import cache_manager
from app.studio.errors import StudioError
from app.studio.settings import caches



def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _toml(path: Path) -> dict:
    return cfg._load_toml_config(str(path))


def _client():
    app = FastAPI()
    app.include_router(settings_routes.router, prefix="/api/v1/studio")

    @app.exception_handler(StudioError)
    async def _studio_error(_request, exc: StudioError):
        return JSONResponse(status_code=exc.status, content={"code": exc.code, "message": exc.message})

    return TestClient(app, base_url="http://127.0.0.1")


def _rev(c):
    return c.get("/api/v1/studio/settings").json()["revision"]


# Rule 1: starting the app changes nothing. Reading the settings, the catalogue and the status changes no byte.
def test_rule_start_changes_nothing(fake):
    before = _digest(fake)
    c = _client()
    c.get("/api/v1/studio/settings/catalogue")
    c.get("/api/v1/studio/settings")
    c.get("/api/v1/studio/settings/caches")
    assert _digest(fake) == before


# Rule 2: nothing is reset. A save touches only the fields it names; no reset action exists.
def test_rule_never_resets_other_values(fake):
    c = _client()
    before = _toml(fake)
    r = c.patch("/api/v1/studio/settings", json={"revision": _rev(c), "changes": {"app.max_concurrent_tasks": 3}})
    assert r.status_code == 200
    after = _toml(fake)
    assert after["app"]["max_concurrent_tasks"] == 3
    for key, value in before["app"].items():
        if key != "max_concurrent_tasks":
            assert after["app"][key] == value, key
    assert not any("reset" in getattr(r, "path", "") for r in settings_routes.router.routes)


# Rule 3: a save never overwrites the whole file for one field. Sections the screen does not manage survive.
def test_rule_never_overwrites_whole_file_for_one_field(fake):
    c = _client()
    c.patch("/api/v1/studio/settings", json={"revision": _rev(c), "changes": {"app.hide_config": True}})
    data = _toml(fake)
    assert data["app"]["hide_config"] is True
    assert data["unknown_section"]["keep_me"] == 42
    assert data["ui"]["language"] == "vi"


# Rule 4: unknown keys are never deleted, in any section.
def test_rule_never_deletes_unknown_keys(fake):
    c = _client()
    c.patch("/api/v1/studio/settings", json={"revision": _rev(c), "changes": {"diagnostics.log_requests": True}})
    data = _toml(fake)
    assert data["app"]["custom_unknown_flag"] == "giữ nguyên"
    assert data["unknown_section"]["keep_me"] == 42
    assert data["diagnostics"]["log_requests"] is True


# Rule 5: models, projects and media are never moved or changed by a save or a cache clear.
def test_rule_never_moves_models_or_data(fake, tmp_path, monkeypatch):
    storage = tmp_path / "storage"
    keep = {
        storage / "models" / "weights.bin": b"model-bytes",
        storage / "creative" / "videos" / "film" / "final.mp4": b"video-bytes",
        storage / "voices" / "profile.json": b"{\"name\": \"a\"}",
    }
    for p, body in keep.items():
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(body)
    cache_dir = storage / "cache_videos"
    cache_dir.mkdir()
    (cache_dir / ("vid-" + "a" * 32 + ".mp4")).write_bytes(b"clip")
    monkeypatch.setattr(cache_manager, "video_cache_dir", lambda: str(cache_dir))
    monkeypatch.setattr(caches, "_search_dir", lambda: storage / "cache_material_search")
    c = _client()
    c.patch("/api/v1/studio/settings", json={"revision": _rev(c), "changes": {"app.hide_config": True}})
    c.post("/api/v1/studio/settings/caches/video/clear", json={"max_age_days": None, "confirm": True})
    for p, body in keep.items():
        assert p.read_bytes() == body, p


# Rule 6: absolute and Windows paths keep their exact value through a save.
def test_rule_never_changes_absolute_paths(fake):
    c = _client()
    c.patch("/api/v1/studio/settings", json={"revision": _rev(c), "changes": {"app.max_concurrent_tasks": 1}})
    data = _toml(fake)
    assert data["app"]["video_dir"] == "C:\\Users\\nguoi-dung\\videos"
    assert data["app"]["absolute_model_dir"] == "/opt/mpt/models"


# Rule 7: no destructive migration. A save writes the one file in place; nothing is removed or renamed beside it.
def test_rule_no_destructive_migration(fake):
    before_names = sorted(p.name for p in fake.parent.iterdir())
    c = _client()
    c.patch("/api/v1/studio/settings", json={"revision": _rev(c), "changes": {"app.hide_config": True}})
    assert sorted(p.name for p in fake.parent.iterdir()) == before_names
    assert "api_key" in _toml(fake)["app"]


# Rule 8: no copies. A save creates no backup or second config file, and no temporary file stays behind.
def test_rule_no_copies_left_behind(fake):
    c = _client()
    c.patch("/api/v1/studio/settings", json={"revision": _rev(c), "changes": {"app.hide_config": True}})
    c.post("/api/v1/studio/settings/caches/video/clear", json={"max_age_days": 7, "confirm": True})
    assert [p.name for p in fake.parent.iterdir()] == ["config.toml"]


# Rule 9: no secret reaches the frontend. Every answer that the screen can read is searched for the secret values.
def test_rule_no_secret_in_frontend_answers(fake):
    c = _client()
    secrets = ["sk-fake-SECRET0001", "pk-one-SECRET0002"]
    bodies = [
        c.get("/api/v1/studio/settings").text,
        c.get("/api/v1/studio/settings/catalogue").text,
        c.get("/api/v1/studio/settings/backup").text,
        c.get("/api/v1/studio/settings/caches").text,
        c.get("/api/v1/studio/settings/logins/codex").text,
    ]
    for body in bodies:
        for s in secrets:
            assert s not in body


# Rule 10: a key that is not edited keeps its value, through the HTTP API too.
def test_rule_key_not_edited_keeps_its_value(fake):
    c = _client()
    c.patch("/api/v1/studio/settings", json={"revision": _rev(c), "changes": {"app.hide_config": True}})
    assert _toml(fake)["app"]["api_key"] == "sk-fake-SECRET0001"
    assert _toml(fake)["app"]["pexels_api_keys"] == ["pk-one-SECRET0002"]
    r = c.patch("/api/v1/studio/settings", json={"revision": _rev(c), "changes": {"app.hide_config": False}, "clear": []})
    assert r.status_code == 200
    assert _toml(fake)["app"]["api_key"] == "sk-fake-SECRET0001"
