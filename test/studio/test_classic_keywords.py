"""POST /classic/keywords: the old page's keyword call (generate_terms), no tick, no paid consent. Fake LLM."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.controllers import studio
from app.services import llm
from app.studio import errors
from app.studio.classic import admission

SCRIPT = "Đại dương rộng lớn. Cá voi bơi qua san hô."


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("MPT_HOME", str(tmp_path / "home"))
    monkeypatch.delenv("MPT_STUDIO_TOKEN", raising=False)
    monkeypatch.setattr(admission, "charge_settings", lambda: {"fake": True})
    app = FastAPI()
    app.add_exception_handler(errors.StudioError, studio.error_response)
    app.include_router(studio.build())
    return TestClient(app, base_url="http://127.0.0.1")


def test_keywords_call_generate_terms_with_the_old_arguments(client, monkeypatch):
    seen = {}

    def fake(subject, script, **kw):
        seen.update(subject=subject, script=script, **kw)
        return ["ocean", "whale"]

    monkeypatch.setattr(llm, "generate_terms", fake)
    r = client.post("/api/v1/studio/classic/keywords", json={
        "video_subject": "Đại dương", "video_script": SCRIPT, "match_script_order": True, "keyword_language": "zh"})
    assert r.status_code == 200 and r.json() == {"terms": ["ocean", "whale"]}
    assert seen["amount"] == 8 and seen["match_script_order"] is True
    assert seen["keyword_language"] == "zh" and seen["split_commas"] is True
    assert seen["app_config"] == {"fake": True}


def test_default_english_five_keywords(client, monkeypatch):
    seen = {}
    monkeypatch.setattr(llm, "generate_terms", lambda s, sc, **kw: seen.update(kw) or ["sea"])
    client.post("/api/v1/studio/classic/keywords", json={"video_subject": "x", "video_script": SCRIPT})
    assert seen["amount"] == 5 and seen["keyword_language"] == "en"


def test_empty_script_is_refused_without_a_call(client, monkeypatch):
    monkeypatch.setattr(llm, "generate_terms", lambda *a, **k: pytest.fail("must not call the model"))
    r = client.post("/api/v1/studio/classic/keywords", json={"video_subject": "x", "video_script": " [pause] "})
    assert r.status_code == 422


def test_no_keywords_is_a_plain_failure(client, monkeypatch):
    monkeypatch.setattr(llm, "generate_terms", lambda *a, **k: [])
    r = client.post("/api/v1/studio/classic/keywords", json={"video_subject": "x", "video_script": SCRIPT})
    assert r.status_code == 502 and r.json()["data"]["code"] == "keywords_failed"


def test_bad_language_is_refused(client):
    r = client.post("/api/v1/studio/classic/keywords", json={"video_script": SCRIPT, "keyword_language": "fr"})
    assert r.status_code == 422
