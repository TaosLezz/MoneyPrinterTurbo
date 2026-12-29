"""Home page API: plan, consent and start, with the readiness faked."""

import pytest

from app.studio.create import options as options_service
from app.studio.create import quick as quick_service
from app.studio.create.rules import Readiness


@pytest.fixture(autouse=True)
def no_api_key(monkeypatch):
    """The local machine may configure an API key; these tests only check the Home rules."""
    from app.config import config

    monkeypatch.setitem(config.app, "api_key", "")


@pytest.fixture
def ready(monkeypatch):
    state = {
        "local": Readiness(True, True),
        "review": Readiness(True, True),
        "creative": Readiness(True, True),
        "sitcom": Readiness(True, False),
        "stock": Readiness(True, False),
    }
    monkeypatch.setattr(options_service, "readiness", lambda: state)
    monkeypatch.setattr(options_service.writers_service, "readiness",
                        lambda: type("R", (), {"ready": True, "paid": [], "missing": ""})())
    return state


def test_options_lists_every_style_with_state(client, ready):
    body = client.get("/api/v1/studio/create/options").json()
    styles = {item["style"]: item for item in body}
    assert set(styles) == {"auto", "local", "review", "creative", "sitcom", "stock"}
    assert styles["creative"]["state"] == "ready"
    assert styles["sitcom"]["state"] == "missing"
    assert styles["sitcom"]["reason"]


def test_plan_starts_nothing_and_explains(client, ready, monkeypatch):
    called = []
    monkeypatch.setitem(quick_service.ENGINES, "creative", lambda **kw: called.append(kw) or {})
    response = client.post("/api/v1/studio/create/plan", json={"topic": "Tại sao vàng tăng giá?"})
    assert response.status_code == 200
    body = response.json()
    assert body["style"] == "creative"
    assert body["problems"] == []
    assert called == []


def test_quick_refuses_an_unwired_style(client, ready):
    response = client.post("/api/v1/studio/create/quick",
                           json={"topic": "x", "style": "sitcom"})
    assert response.status_code == 409
    assert response.json()["data"]["code"] == "not_ready"


def test_quick_needs_consent_for_paid_writers(client, ready, monkeypatch):
    monkeypatch.setattr(options_service.writers_service, "readiness",
                        lambda: type("R", (), {"ready": True, "paid": ["API X"], "missing": ""})())
    response = client.post("/api/v1/studio/create/quick", json={"topic": "x", "style": "creative"})
    assert response.status_code == 409
    assert response.json()["data"]["code"] == "consent_required"


def test_quick_starts_once_per_idempotency_key(client, ready, monkeypatch):
    calls = []

    def fake(**kw):
        calls.append(kw)
        return {"job_ids": ["creative:1"], "project_id": "p1", "batch_id": None}

    monkeypatch.setitem(quick_service.ENGINES, "creative", fake)
    payload = {"topic": "x", "style": "creative", "idempotency_key": "k1"}
    first = client.post("/api/v1/studio/create/quick", json=payload).json()
    second = client.post("/api/v1/studio/create/quick", json=payload).json()
    assert first == second == {"job_ids": ["creative:1"], "project_id": "p1", "batch_id": None}
    assert len(calls) == 1


def test_invalid_style_is_a_clear_400(client, ready):
    response = client.post("/api/v1/studio/create/plan", json={"topic": "x", "style": "nope"})
    assert response.status_code == 400


def test_local_refuses_auto_voice_with_a_fix(client, ready, monkeypatch):
    monkeypatch.setitem(quick_service.ENGINES, "local", quick_service._start_local)
    ready["local"] = Readiness(True, True)
    monkeypatch.setattr(options_service, "readiness", lambda: ready)
    response = client.post("/api/v1/studio/create/quick", json={"topic": "x", "style": "local", "voice": "auto"})
    assert response.status_code == 409
    assert "giọng" in response.json()["message"]


def test_local_start_uses_its_own_start_with_a_stable_key(client, ready, monkeypatch):
    seen = []

    class Run:
        run_id = "r1"

    def fake_start(body):
        seen.append(body)
        return Run()

    from app.studio.create import local as local_service

    monkeypatch.setattr(local_service, "start", fake_start)
    monkeypatch.setitem(quick_service.ENGINES, "local", quick_service._start_local)
    ready["local"] = Readiness(True, True)
    monkeypatch.setattr(options_service, "readiness", lambda: ready)
    payload = {"topic": "Biển", "style": "local", "voice": "Ly", "seconds": 30}
    out = client.post("/api/v1/studio/create/quick", json=payload).json()
    assert out["job_ids"] == ["local:r1"]
    assert seen[0].voice == "Ly" and seen[0].seconds == 30
    before = len(seen)
    first = client.post("/api/v1/studio/create/quick", json={**payload, "idempotency_key": "local-k1"}).json()
    again = client.post("/api/v1/studio/create/quick", json={**payload, "idempotency_key": "local-k1"}).json()
    assert first == again  # a repeated attempt returns the first answer, starts nothing new
    assert len(seen) == before + 1
    other = client.post("/api/v1/studio/create/quick", json={**payload, "idempotency_key": "local-k2"}).json()
    assert other["job_ids"] == ["local:r1"]
    assert seen[-1].idempotency_key != seen[-2].idempotency_key  # a new attempt is a new run
