"""Paid paths beyond classic generate (SECURITY_REVIEW round 2, item 7). Fakes only: nothing is started."""

import json

import pytest

from app.studio import batches, errors
from app.studio.create import quick
from app.studio.creative import requests as creative_requests


# --- quick start: the idempotency record -------------------------------------------------------

@pytest.fixture
def quick_store(tmp_path, monkeypatch):
    monkeypatch.setattr(quick, "_store_path", lambda: tmp_path / "quick.json")
    return tmp_path


def test_quick_start_double_click_is_refused_while_starting(quick_store):
    assert quick.claim("k1", "d1", now=1000.0) is None
    with pytest.raises(errors.StudioError) as err:
        quick.claim("k1", "d1", now=1001.0)
    assert err.value.code == "already_starting"


def test_quick_start_replay_returns_the_stored_result(quick_store):
    quick.claim("k2", "d2", now=1000.0)
    quick.finish("k2", {"task_id": "t-1"})
    assert quick.claim("k2", "d2", now=2000.0) == {"task_id": "t-1"}


def test_quick_start_same_key_other_request_refused(quick_store):
    quick.claim("k3", "d3", now=1000.0)
    quick.finish("k3", {"task_id": "t-3"})
    with pytest.raises(errors.StudioError) as err:
        quick.claim("k3", "other", now=2000.0)
    assert err.value.code == "idempotency_conflict"


# --- batch build: a paid writer needs consent on every build ------------------------------------

def test_batch_build_with_paid_writer_needs_consent(tmp_path, monkeypatch):
    rec = {"id": "b1", "engine": "creative", "phase": "ready",
           "items": [{"state": "queued", "idea": "Biển"}]}
    monkeypatch.setattr(batches, "_record", lambda batch_id: rec)
    monkeypatch.setattr(batches, "_paid", lambda: True)
    body = batches.BuildIn()  # consent defaults to False
    with pytest.raises(errors.StudioError) as err:
        batches.build("b1", body)
    assert err.value.code == "consent_required"


# --- creative request continue: a paid writer runs again without a new consent ------------------

def test_creative_continue_of_a_paid_request_needs_consent(tmp_path, monkeypatch):
    folder = tmp_path / "film-1"
    folder.mkdir()
    (folder / "request.json").write_text("{}", "utf8")
    (folder / "run.json").write_text(json.dumps({"writers": ["paid"], "paid": True}), "utf8")
    started = []
    monkeypatch.setattr(creative_requests, "_folder", lambda name: folder)
    monkeypatch.setattr(creative_requests.jobs, "active_for", lambda key: None)
    monkeypatch.setattr(creative_requests.jobs, "start_run",
                        lambda *a, **k: started.append(a) or (folder, True))
    monkeypatch.setattr(creative_requests, "get", lambda name: None)
    with pytest.raises(errors.StudioError) as err:
        creative_requests.continue_request("film-1")
    assert err.value.code == "consent_required" and started == []
