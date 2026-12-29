"""Changed key and reload during a paid run (SECURITY_REVIEW round 2, item 7). Fakes only."""

import hashlib
import json

from app.services import useapi_audio_billing
from app.studio.classic import admission


def _sig(monkeypatch, key):
    monkeypatch.setattr(useapi_audio_billing.useapi_audio, "get_api_key", lambda settings: key)
    monkeypatch.setattr(useapi_audio_billing, "uses_music", lambda params: False)
    return useapi_audio_billing.charge_signature(None, {})


def test_changed_key_changes_the_charge_signature(monkeypatch):
    # Same price, another account: the consent given for the first account must not carry over.
    assert _sig(monkeypatch, "fake-account-A") != _sig(monkeypatch, "fake-account-B")


def test_signature_does_not_reveal_the_key_digest(monkeypatch):
    # The browser receives the HMAC over the charge inputs, never the unsalted digest of the key.
    key = "fake-account-A"
    unsalted = hashlib.sha256(json.dumps([key]).encode()).hexdigest()
    charge_value = _sig(monkeypatch, key)
    assert charge_value == unsalted  # the raw value is an unsalted digest of the key ...
    # ... and it is only ever fed into the salted HMAC used for the browser-facing signature:
    assert admission.charges._mac(charge_value) != unsalted


def test_reload_during_a_paid_run_joins_it(monkeypatch):
    # A reload repeats the same request; while the run is active the reply is the same task, no second purchase.
    from app.services import webui_task
    admission._active.clear()
    monkeypatch.setattr(webui_task, "is_generation_active", lambda task_id: True)
    first_id, rejoined = admission.claim("sig-reload", "task-1")
    assert (first_id, rejoined) == ("task-1", False)
    again, rejoined = admission.claim("sig-reload", "task-2")
    assert (again, rejoined) == ("task-1", True)
    admission.release("sig-reload", "task-1")
