"""Settings routes through FastAPI, against the same temp config as test_settings_store."""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.controllers.studio import settings as settings_routes
from test.studio.test_settings_store import live  # noqa: F401  (fixture)


def _client():
    from fastapi.responses import JSONResponse

    from app.studio.errors import StudioError

    app = FastAPI()
    app.include_router(settings_routes.router, prefix="/api/v1/studio")

    @app.exception_handler(StudioError)
    async def _studio_error(_request, exc: StudioError):
        return JSONResponse(status_code=exc.status, content={"code": exc.code, "message": exc.message})

    return TestClient(app, base_url="http://127.0.0.1")  # loopback Host: studio host guard


def test_catalogue_and_values_without_secret(live):  # noqa: F811
    c = _client()
    cat = c.get("/api/v1/studio/settings/catalogue").json()
    ids = [s["id"] for s in cat["sections"]]
    assert ids[:2] == ["general", "advanced"]
    body = c.get("/api/v1/studio/settings").json()
    assert "ABCDEFGH1234" not in str(body)
    assert body["values"]["app.api_key"]["set"] is True


def test_patch_saves_and_writes_the_file(live):  # noqa: F811
    c = _client()
    rev = c.get("/api/v1/studio/settings").json()["revision"]
    r = c.patch("/api/v1/studio/settings", json={"revision": rev, "changes": {"app.hide_config": True}})
    assert r.status_code == 200 and r.json()["status"] == "saved"
    assert "hide_config = true" in live.read_text(encoding="utf-8")


def test_unknown_path_is_422_with_stable_code(live):  # noqa: F811
    r = _client().patch("/api/v1/studio/settings", json={"changes": {"whisper.model_size": "x"}})
    assert r.status_code == 422
    assert r.json()["code"] == "unknown_setting"
