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


def _patch(client, changes):
    path = "/api/v1/studio/settings"
    revision = client.get(path).json()["revision"]
    return client.patch(path, json={"revision": revision, "changes": changes})


def test_useapi_music_model_choice(fake):
    from app.services import useapi_music
    from app.studio.settings.catalogue import find

    client = _client()
    path = "app.useapi_music_model"
    field = find(path)
    assert field.group == "useapi" and field.default == useapi_music.DEFAULT_MODEL
    assert field.options == tuple(useapi_music.MODELS)
    model = next(value for value in field.options if value != field.default)
    assert _patch(client, {path: model}).status_code == 200
    assert _patch(client, {path: "unknown:model"}).status_code == 422
    assert client.get("/api/v1/studio/settings").json()["values"][path] == model


def test_useapi_kling_voice_emotion_and_reset(fake):
    from app.studio.settings.catalogue import find

    client = _client()
    path = "app.useapi_kling_tts_emotion"
    field = find(path)
    assert field.group == "useapi-kling" and field.default == ""
    for emotion in ("happy", ""):
        assert _patch(client, {path: emotion}).status_code == 200
        assert client.get("/api/v1/studio/settings").json()["values"][path] == emotion


def test_sources_catalogue_app_writes_are_patchable(fake):
    from app.studio.classic.catalogue import build_catalogue
    from app.studio.settings import store
    from app.studio.settings.catalogue import find

    catalogue = build_catalogue("vi")
    fields = [field for group in (*catalogue.groups, *catalogue.sources, *catalogue.tts)
              for field in group.fields if field.writes.startswith("app.")]
    assert fields
    assert not {field.writes for field in fields if find(field.writes) is None}
    changes = {}
    for field in fields:
        setting = find(field.writes)
        for option in field.options:
            store.check(setting, option.value)
        value = field.default if field.default is not None else setting.default
        changes[field.writes] = value if value is not None else ""
    assert _patch(_client(), changes).status_code == 200



def test_kimi_code_only_accepts_registered_regions(fake):
    from app.studio.settings.catalogue import find

    client = _client()
    path = "app.kimi_code_base_url"
    regions = find(path).options
    assert len(regions) == 2
    assert _patch(client, {path: regions[1]}).status_code == 200
    assert _patch(client, {path: "https://example.invalid"}).status_code == 422


def test_studio_port_comes_from_launcher(monkeypatch):
    from app.studio.settings import studio_status

    monkeypatch.setattr(studio_status.system, "gpu_status", lambda: None)
    monkeypatch.setattr(studio_status, "_capability_rows", lambda: [])
    monkeypatch.setattr(studio_status, "_vn_folders", lambda: [])
    monkeypatch.setattr(studio_status, "_desktop", lambda: {})
    monkeypatch.setenv("MPT_STUDIO_WEB_PORT", "8654")
    assert studio_status.view()["web_port"] == 8654
    monkeypatch.delenv("MPT_STUDIO_WEB_PORT")
    assert studio_status.view()["web_port"] is None
