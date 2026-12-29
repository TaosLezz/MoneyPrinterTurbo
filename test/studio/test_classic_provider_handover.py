"""Every catalogue source (video, image, local) goes studio request -> check -> generate -> the queue, and the
VideoParams handed over name that source, its clip length and aspect. Readiness is faked (no key, no network);
the consents are taken from the check and returned as the browser does. The queue is a recorder."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.controllers import studio
from app.services import webui_task
from app.studio import errors
from app.studio.classic import admission, consent_record, generation
from app.studio.classic.catalogue import build_catalogue
from app.studio.classic.models import ClassicVideoRequest
from app.utils import utils

VOICE = "vi-VN-HoaiMyNeural-Female"
PLACEHOLDER = "test-key-not-real"
# Some providers validate the key's shape before anything is priced (pixelrouter: pr_test_/pr_live_ + hex,
# martllm: mart_/ull_ + characters). The placeholders keep that shape and stay fake.
PROVIDER_PLACEHOLDER = {
    "pixelrouter_api_key": "pr_test_" + "0" * 48,
    "martllm_api_key": "mart_test-key-not-real",
}
PLACEHOLDER_KEYS = [
    "aigei_api_key", "beatapi_api_key", "beatapi_video_api_key", "clipcloud_api_key", "hiapi_api_key",
    "hiapi_video_api_key", "imagineart_api_key", "infistar_video_api_key", "jalapeno_api_key",
    "jalapeno_video_api_key", "loomloom_api_token", "loopling_api_key", "martllm_api_key", "metaso_minimax_api_key",
    "modelflare_api_key", "modelflare_video_api_key", "muapi_api_key", "pixelrouter_api_key", "shengsuanyun_api_key",
    "sonilo_api_key", "studiorouter_api_key", "useapi_api_token", "volcengine_api_key", "volcengine_seedance_api_key",
    "yir_api_key", "pexels_api_keys", "pixabay_api_keys", "coverr_api_keys", "wavespeed_api_keys",
    "openai_image_api_keys", "hotapi_api_key", "ofox_api_key",
]
SOURCES = [s.id for s in build_catalogue("vi").sources]


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("MPT_HOME", str(tmp_path / "home"))
    # The bundled resources (fonts, songs: ~140 MB) must never be copied into a temporary home.
    from app import paths

    monkeypatch.setattr(paths, "_copy_missing_resource", lambda source, target: None)
    monkeypatch.setattr(consent_record, "record_path", lambda: tmp_path / "rec" / "c.json")
    monkeypatch.setattr(utils, "task_dir", lambda sub_dir="": str(tmp_path / "tasks" / sub_dir))
    consent_record.reset_cache()
    admission._active.clear()
    handed = []

    def recorder(**kwargs):
        handed.append(kwargs)
        return kwargs["task_id"]

    monkeypatch.setattr(webui_task, "submit_generation", recorder)
    monkeypatch.setattr(webui_task, "is_generation_active", lambda t: True)
    monkeypatch.setattr(admission, "worker_charge_kwargs", lambda p: {})
    monkeypatch.setattr(generation, "stage_uploads", lambda run, t, p: None)
    # Placeholder keys only ("test-key-not-real"), set in the in-process config the providers read. Readiness
    # stays the real one; the socket guard makes any connection fail the test.
    from app.config import config as app_config

    for key in PLACEHOLDER_KEYS:
        monkeypatch.setitem(app_config.app, key, PROVIDER_PLACEHOLDER.get(key, PLACEHOLDER))
    # Non-secret settings the OpenAI-compatible image source needs before it is ready (address never contacted).
    monkeypatch.setitem(app_config.app, "openai_image_base_url", "https://images.example.invalid/v1")
    monkeypatch.setitem(app_config.app, "openai_image_model", "test-image-model")
    # ClipCloud prices every image with a live quote: the quote call is replaced by a fixed fake price.
    from app.services import clipcloud

    monkeypatch.setattr(clipcloud, "quote_price", lambda style, settings=None: {
        "usd_per_image": 0.01, "has_paid_balance": True, "free_images_left": 0})
    import socket

    def no_socket(*a, **k):
        raise AssertionError("a real network connection was attempted")

    monkeypatch.setattr(socket.socket, "connect", no_socket)
    monkeypatch.setattr(socket, "create_connection", no_socket)
    app = FastAPI()
    app.add_exception_handler(errors.StudioError, studio.error_response)
    app.include_router(studio.build())
    return TestClient(app, base_url="http://127.0.0.1"), handed


@pytest.mark.parametrize("source", SOURCES)
def test_source_hands_its_choices_to_the_queue(source, env, monkeypatch):
    """Either the source is ready (no key needed) and the queue gets its choices, or it has no key here and
    nothing at all is handed over. Both branches are asserted; the second is reported as NOT DRIVEN."""
    client, handed = env
    seconds = min(sorted(admission._clip_options(source)) or [5])
    req = ClassicVideoRequest(video_subject="Đại dương", video_source=source, voice_name=VOICE,
                              video_clip_duration=seconds, video_aspect="9:16")
    quote_qs = ""
    if source in admission.QUOTED:
        q = client.post("/api/v1/studio/classic/quote", json=req.model_dump(mode="json")).json()
        quote_qs = f"?quote_id={q['quote_id']}"
    check = client.post(f"/api/v1/studio/classic/check{quote_qs}", json=req.model_dump(mode="json")).json()
    key_missing = [p for p in check["problems"] if p["field"] == "video_source"]
    consents = [{"id": c["flag"], "signature": c["signature"]} for c in check["consents"]]
    body = {"params": req.model_dump(mode="json"), "signature": check["signature"], "consents": consents}
    if quote_qs:
        body["quote_id"] = quote_qs.split("=", 1)[1]
    if check["consents"] and not key_missing:
        # A paid source without its consent {id, signature} is refused with 4xx, and nothing reaches the queue.
        refused = client.post("/api/v1/studio/classic/generate",
                              json={**body, "consents": []})
        assert 400 <= refused.status_code < 500, refused.text
        assert handed == []
        assert PLACEHOLDER not in refused.text
    r = client.post("/api/v1/studio/classic/generate", json=body)
    if key_missing:
        assert r.status_code in (409, 402), r.text
        assert handed == [], "a source without its key must not hand anything to the queue"
        pytest.skip(f"NOT DRIVEN here: {source} needs its provider key in settings (refusal asserted)")
    assert r.status_code == 200, r.text
    assert len(handed) == 1
    params = handed[0]["params"]
    assert params.video_source == source
    assert params.video_clip_duration == seconds
    assert params.voice_name == VOICE
    # The placeholder key never appears in a response body or in what the queue was given.
    assert PLACEHOLDER not in r.text
    assert PLACEHOLDER not in repr(handed)
