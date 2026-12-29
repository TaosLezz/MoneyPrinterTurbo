"""GET /studio/creative/kits lists the kits present, with the summary each module gives."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.controllers import studio


@pytest.fixture
def client(monkeypatch):
    fake = {"alpha": type("M", (), {"SUMMARY": "Kit một"})(), "beta": type("M", (), {})()}
    import app.creative.kits as kit_modules

    monkeypatch.setattr(kit_modules, "available", lambda: fake)
    app = FastAPI()
    app.include_router(studio.build())
    return TestClient(app, base_url="http://127.0.0.1")


def test_kits_lists_name_and_summary(client):
    body = client.get("/api/v1/studio/creative/kits").json()
    assert body == [{"name": "alpha", "summary": "Kit một"}, {"name": "beta", "summary": ""}]
