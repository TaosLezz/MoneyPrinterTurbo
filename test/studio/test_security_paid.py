"""Paid-work proofs (SECURITY_REVIEW round 2, item 7). Fakes only: no provider, no queue, no network.

The check result is replaced by a hand-made CheckOut, the queue by a recorder. Findings still open
are xfail(strict=True) and turn red when the gap is closed.
"""

import hashlib

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.controllers import studio
from app.studio import errors
from app.studio.classic import admission, consent_record, generation
from app.studio.classic.admission import CheckOut, ConsentOut, EstimateOut

SIG = hashlib.sha256(b"charge-1").hexdigest()
BODY_SIG = hashlib.sha256(b"inputs-1").hexdigest()


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("MPT_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("MPT_CREATIVE_HOME", str(tmp_path / "creative"))
    monkeypatch.delenv("MPT_STUDIO_TOKEN", raising=False)
    monkeypatch.setattr(consent_record, "record_path", lambda: tmp_path / "studio" / "classic-consents.json")
    consent_record.reset_cache()
    admission._active.clear()
    from app.services import webui_task
    submitted = []

    def fake_submit(**kwargs):
        submitted.append(kwargs["task_id"])
        return kwargs["task_id"]

    monkeypatch.setattr(webui_task, "submit_generation", fake_submit)
    monkeypatch.setattr(webui_task, "is_generation_active", lambda task_id: True)
    monkeypatch.setattr(admission, "worker_charge_kwargs", lambda params: {})
    monkeypatch.setattr(generation, "stage_uploads", lambda run, task_id, params: None)
    app = FastAPI()
    app.add_exception_handler(errors.StudioError, studio.error_response)
    app.include_router(studio.build())
    return TestClient(app, base_url="http://127.0.0.1"), submitted, monkeypatch


def _check(consents):
    return CheckOut(ok=True, consents=consents, signature=BODY_SIG)


def _consent(kind="named", flag="useapi_music", signature=SIG):
    return ConsentOut(provider="useapi", flag=flag, kind=kind, label="Nhạc AI", sent="x", cost="có phí",
                      part="music", signature=signature, estimate=EstimateOut(**{"amount": None, "currency": None,
                                                                                 "sure": "unknown", "text": ""}))


def _body(consents, signature=BODY_SIG):
    return {"params": {"video_subject": "chủ đề"}, "signature": signature, "consents": consents}


def test_named_consent_is_required(env):
    client, submitted, mp = env
    mp.setattr(admission, "check", lambda *a, **k: _check([_consent()]))
    r = client.post("/api/v1/studio/classic/generate", json=_body([]))
    assert r.status_code == 402 and submitted == []


def test_wrong_consent_signature_refused(env):
    client, submitted, mp = env
    mp.setattr(admission, "check", lambda *a, **k: _check([_consent()]))
    r = client.post("/api/v1/studio/classic/generate", json=_body([{"id": "useapi_music", "signature": "0" * 64}]))
    assert r.status_code == 402 and submitted == []


def test_changed_input_needs_new_signature(env):
    client, submitted, mp = env
    mp.setattr(admission, "check", lambda *a, **k: _check([_consent()]))
    r = client.post("/api/v1/studio/classic/generate",
                    json=_body([{"id": "useapi_music", "signature": SIG}], signature="1" * 64))
    assert r.status_code == 402 and submitted == []


def test_double_click_joins_the_running_task(env):
    client, submitted, mp = env
    mp.setattr(admission, "check", lambda *a, **k: _check([_consent()]))
    body = _body([{"id": "useapi_music", "signature": SIG}])
    first = client.post("/api/v1/studio/classic/generate", json=body).json()
    second = client.post("/api/v1/studio/classic/generate", json=body).json()
    assert first["rejoined"] is False and second["rejoined"] is True
    assert second["task_id"] == first["task_id"] and len(submitted) == 1


def test_retry_after_a_bought_run_needs_a_new_confirmation(env):
    client, submitted, mp = env
    mp.setattr(admission, "check", lambda *a, **k: _check([_consent()]))
    body = _body([{"id": "useapi_music", "signature": SIG}])
    assert client.post("/api/v1/studio/classic/generate", json=body).status_code == 200
    from app.services import webui_task
    mp.setattr(webui_task, "is_generation_active", lambda task_id: False)  # the run has ended
    r = client.post("/api/v1/studio/classic/generate", json=body)
    assert r.status_code == 402 and len(submitted) == 1


def test_expired_quote_is_refused(env, monkeypatch):
    qid = admission.issue_quote("useapi", {"amount": 1})[0]
    assert admission.live_quote(qid, "useapi") is not None
    monkeypatch.setattr("time.time", lambda: 10**12)
    assert admission.live_quote(qid, "useapi") is None


def test_quote_for_another_provider_is_refused(env):
    qid = admission.issue_quote("useapi", {"amount": 1})[0]
    assert admission.live_quote(qid, "elevenlabs") is None


def test_field_consent_as_bare_id_without_signature_is_refused(env):
    client, submitted, mp = env
    mp.setattr(admission, "check", lambda *a, **k: _check([_consent(kind="field", flag="confirm_paid_material")]))
    r = client.post("/api/v1/studio/classic/generate", json=_body(["confirm_paid_material"]))
    assert r.status_code == 402 and submitted == []


def test_consent_spent_before_restart_is_still_refused(env):
    client, submitted, mp = env
    mp.setattr(admission, "check", lambda *a, **k: _check([_consent()]))
    body = _body([{"id": "useapi_music", "signature": SIG}])
    admission.spend([SIG])
    consent_record.reset_cache()  # what a restarted server starts with: the record is read from the file
    r = client.post("/api/v1/studio/classic/generate", json=body)
    assert r.status_code == 402 and submitted == []


def test_record_survives_restart_and_holds_no_raw_values(env, tmp_path):
    """P-2 proof: the spent digest and the salt are on disk; a restart reads them back; no raw signature is stored."""
    import json

    client, submitted, mp = env
    salt_before = consent_record.salt()
    admission.spend([SIG])
    consent_record.reset_cache()
    assert consent_record.salt() == salt_before
    assert admission.spent([SIG]) is True
    stored = json.loads((tmp_path / "studio" / "classic-consents.json").read_text(encoding="utf-8"))
    assert set(stored) == {"salt", "spent"}
    assert SIG not in (tmp_path / "studio" / "classic-consents.json").read_text(encoding="utf-8")


def test_bare_field_consent_refused_while_legacy_named_consent_still_works(env):
    """P-1: a confirm_* field is refused as a bare id; the old useapi named consent keeps its bare-id contract."""
    client, submitted, mp = env
    mp.setattr(admission, "check", lambda *a, **k: _check([_consent(kind="named", flag="useapi_voice")]))
    assert client.post("/api/v1/studio/classic/generate", json=_body(["useapi_voice"])).status_code == 200
    assert len(submitted) == 1
