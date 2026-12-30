"""Classic admission and generation: consent, signatures, double click, failures, no 500 for any source."""

import pytest

from app.models.schema import TaskVideoRequest
from app.providers.material.registry import MATERIAL_PROVIDER_REGISTRY
from app.services import webui_task
from app.studio.classic import admission
from app.studio.settings.links import settings_link


class FakeQueue:
    def __init__(self, fail=False):
        self.calls = []
        self.active = set()
        self.fail = fail

    def submit_generation(self, task_id, params, capture_logs=True, **_):
        self.calls.append(task_id)
        if self.fail:
            raise RuntimeError("queue down")
        self.active.add(task_id)
        return task_id

    def is_generation_active(self, task_id):
        return task_id in self.active


@pytest.fixture
def queue(monkeypatch):
    fake = FakeQueue()
    monkeypatch.setattr(webui_task, "submit_generation", fake.submit_generation)
    monkeypatch.setattr(webui_task, "is_generation_active", fake.is_generation_active)
    admission._active.clear()
    yield fake
    admission._active.clear()


def _params(**extra):
    # The local source needs no key, so the request is ready without configuration.
    return TaskVideoRequest(video_subject="Đại dương", font_name="", video_source="local", **extra)


def _body(params, signature=None, consents=()):
    return {
        "params": params.model_dump(mode="json"),
        "signature": signature or admission.input_signature(params),
        "consents": list(consents),
    }


def test_ready_local_request_generates_once(client, queue):
    r = client.post("/api/v1/studio/classic/generate", json=_body(_params()))
    assert r.status_code == 200, r.text
    assert r.json()["rejoined"] is False
    assert queue.calls == [r.json()["task_id"]]


def test_double_click_rejoins_the_running_task(client, queue):
    first = client.post("/api/v1/studio/classic/generate", json=_body(_params())).json()
    second = client.post("/api/v1/studio/classic/generate", json=_body(_params())).json()
    assert second == {"task_id": first["task_id"], "rejoined": True}
    assert len(queue.calls) == 1


def test_signature_of_other_inputs_is_refused(client, queue):
    other = admission.input_signature(_params(video_count=2))
    r = client.post("/api/v1/studio/classic/generate", json=_body(_params(), signature=other))
    assert r.status_code == 402
    assert "consent_required" in r.text
    assert queue.calls == []


def test_queue_failure_leaves_nothing_registered(client, monkeypatch):
    fake = FakeQueue(fail=True)
    monkeypatch.setattr(webui_task, "submit_generation", fake.submit_generation)
    monkeypatch.setattr(webui_task, "is_generation_active", fake.is_generation_active)
    admission._active.clear()
    r = client.post("/api/v1/studio/classic/generate", json=_body(_params()))
    assert r.status_code == 500
    assert admission._active == {}


def test_paid_source_requires_consent(client, queue, monkeypatch):
    from app.services import aigei

    monkeypatch.setattr(aigei, "api_key", lambda settings=None: "fake-key-for-test")  # the key is ready; only the tick is missing
    params = TaskVideoRequest(video_subject="x", video_source="aigei")
    check = client.post("/api/v1/studio/classic/check", json=params.model_dump(mode="json")).json()
    assert check["consents"][0]["flag"] == "confirm_aigei_charge"
    assert check["problems"] == []  # a missing tick is a consent, not a problem
    r = client.post("/api/v1/studio/classic/generate", json=_body(params))
    assert r.status_code in (402, 409)
    assert queue.calls == []


@pytest.mark.parametrize("source", [spec.provider_id for spec in MATERIAL_PROVIDER_REGISTRY])
def test_every_material_source_goes_through_check_without_500(client, source):
    params = TaskVideoRequest(video_subject="x", video_source=source)
    r = client.post("/api/v1/studio/classic/check", json=params.model_dump(mode="json"))
    assert r.status_code == 200, (source, r.text)
    body = r.json()
    assert len(body["signature"]) == 64
    assert body["quotes"] == "none"
    for problem in body["problems"]:
        assert problem["message"]


def test_unready_source_points_to_its_settings_section(client):
    params = TaskVideoRequest(video_subject="x", video_source="pexels")
    body = client.post("/api/v1/studio/classic/check", json=params.model_dump(mode="json")).json()
    assert body["ok"] is False
    assert body["problems"][0]["link"] == "/settings/material?provider=pexels"


def test_settings_link_rejects_unknown_section():
    assert settings_link("voice", "azure-tts-v2") == "/settings/tts?provider=azure-tts-v2"
    with pytest.raises(ValueError):
        settings_link("nope")


@pytest.fixture(autouse=True)
def _consent_record_in_tmp(tmp_path, monkeypatch):
    """Bought runs are recorded per test folder, never in the real studio storage (shared between runs)."""
    from app.studio.classic import consent_record

    monkeypatch.setattr(consent_record, "record_path", lambda: tmp_path / "consent-record" / "classic-consents.json")
    consent_record.reset_cache()
    yield
    consent_record.reset_cache()
