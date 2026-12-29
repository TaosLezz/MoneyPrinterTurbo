"""Settings backup: export without secrets by default, preview, apply only the chosen fields."""

import json

import pytest

from app.studio.errors import StudioError
from app.studio.settings import backup, service
from test.studio.test_settings_store import REALISTIC, live  # noqa: F401  (fixture)


def _current():
    return service.read_raw()


def test_export_leaves_secrets_out_by_default(live):  # noqa: F811
    body = backup.export(_current(), include_secrets=False)
    assert body["includes_secrets"] is False
    assert "app.api_key" not in body["values"]
    assert "app.pexels_api_keys" not in body["values"]
    assert "app.hide_config" in body["values"]
    assert "ABCDEFGH1234" not in json.dumps(body)


def test_export_with_secrets_only_when_asked(live):  # noqa: F811
    body = backup.export(_current(), include_secrets=True)
    assert body["values"]["app.api_key"] == "sk-test-ABCDEFGH1234"


def test_parse_rejects_foreign_files(live):  # noqa: F811
    with pytest.raises(StudioError) as err:
        backup.parse(b'{"schema": "other", "version": 1}')
    assert err.value.code == "bad_file"
    with pytest.raises(StudioError):
        backup.parse(b"not json")
    with pytest.raises(StudioError) as err:
        backup.parse(b"x" * (backup.MAX_BYTES + 1))
    assert err.value.code == "file_too_large"


def test_parse_ignores_unknown_keys_by_name_and_never_writes_them(live):  # noqa: F811
    raw = json.dumps({"schema": backup.SCHEMA, "version": 1,
                      "values": {"app.hide_config": True, "whisper.model_size": "tiny"}}).encode()
    incoming, ignored = backup.parse(raw)
    assert incoming == {"app.hide_config": True}
    assert ignored == ["whisper.model_size"]


def test_key_backup_from_streamlit_ui_is_read(live):  # noqa: F811
    raw = json.dumps({"schema": backup.KEY_SCHEMA, "version": 1,
                      "keys": {"app": {"api_key": "sk-from-old-ui-ZZZZ"}}}).encode()
    incoming, _ = backup.parse(raw)
    assert incoming == {"app.api_key": "sk-from-old-ui-ZZZZ"}


def test_preview_shows_secrets_masked_and_marks_changes(live):  # noqa: F811
    incoming = {"app.api_key": "sk-other-QQQQ9999", "app.hide_config": False}
    rows = {r["path"]: r for r in backup.preview(_current(), incoming)}
    assert rows["app.api_key"]["secret"] is True and rows["app.api_key"]["changed"] is True
    assert "sk-other-QQQQ9999" not in json.dumps(list(rows.values()))
    assert rows["app.hide_config"]["changed"] is False


def test_apply_writes_only_chosen_fields(live, monkeypatch):  # noqa: F811
    from fastapi import FastAPI
    from fastapi.responses import JSONResponse
    from fastapi.testclient import TestClient

    from app.controllers.studio import settings as routes
    from app.studio.errors import StudioError as SErr

    app = FastAPI()
    app.include_router(routes.router, prefix="/api/v1/studio")

    @app.exception_handler(SErr)
    async def _h(_r, exc):
        return JSONResponse(status_code=exc.status, content={"code": exc.code})

    c = TestClient(app)
    file_text = json.dumps({"schema": backup.SCHEMA, "version": 1,
                            "values": {"app.hide_config": True, "app.max_concurrent_tasks": 3}})
    r = c.post("/api/v1/studio/settings/backup/apply", json={"file_text": file_text, "paths": ["app.hide_config"]})
    assert r.status_code == 200 and r.json()["status"] == "saved"
    text = live.read_text(encoding="utf-8")
    assert "hide_config = true" in text
    assert "max_concurrent_tasks = 2" in text  # not chosen, unchanged


def test_apply_never_wipes_a_key_with_an_empty_value(live):  # noqa: F811
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from app.controllers.studio import settings as routes

    app = FastAPI()
    app.include_router(routes.router, prefix="/api/v1/studio")
    file_text = json.dumps({"schema": backup.KEY_SCHEMA, "version": 1, "keys": {"app": {"api_key": ""}}})
    r = TestClient(app).post("/api/v1/studio/settings/backup/apply",
                             json={"file_text": file_text, "paths": ["app.api_key"]})
    assert r.status_code == 200
    assert 'api_key = "sk-test-ABCDEFGH1234"' in live.read_text(encoding="utf-8")
