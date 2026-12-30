"""Paid providers of the classic page: registry completeness, consent per run, refusals, never bought twice."""

import pytest

from app.models.schema import TaskVideoRequest
from app.services import webui_task
from app.studio.classic import admission, charges, consent_record
from test.studio.test_classic_admission import FakeQueue, _body  # noqa: F401  (shared fake queue)


@pytest.fixture(autouse=True)
def _fresh_admission_state(tmp_path, monkeypatch):
    """Consents spent or joined in one test must not leak into the next: the record lives in a temporary folder."""
    monkeypatch.setattr(consent_record, "record_path", lambda: tmp_path / "studio" / "classic-consents.json")
    consent_record.reset_cache()
    admission._active.clear()
    yield
    admission._active.clear()
    consent_record.reset_cache()


@pytest.fixture
def queue(monkeypatch):
    fake = FakeQueue()
    monkeypatch.setattr(webui_task, "submit_generation", fake.submit_generation)
    monkeypatch.setattr(webui_task, "is_generation_active", fake.is_generation_active)
    admission._active.clear()
    yield fake
    admission._active.clear()


@pytest.fixture
def aigei_key(monkeypatch):
    """The Aigei key lives in the in-memory config only; a test sets it, never the file on disk."""
    from app.config import config

    key = {"value": "fake-key-one"}

    def set_key(value):
        key["value"] = value
        monkeypatch.setitem(config.app, "aigei_api_key", value)

    set_key("fake-key-one")
    return set_key


def _aigei_params(**extra):
    """The person ticks the Aigei charge box (the old page's confirm field); the consent signature comes next."""
    extra.setdefault("confirm_aigei_charge", True)
    return TaskVideoRequest(video_subject="Đại dương", font_name="", video_source="aigei", **extra)


def test_every_registry_provider_has_a_decision():
    """A new provider with a price fails here until it has an entry in charges.py."""
    groups = charges.classified_providers()
    for pid in groups["material_paid"]:
        assert pid in charges.MATERIAL_CHARGES, f"priced material source without a charge entry: {pid}"
    for pid in groups["tts_paid"]:
        assert pid in charges.VOICE_CHARGES, f"priced voice provider without a charge entry: {pid}"
    assert set(charges.MATERIAL_CHARGES) - groups["material_paid"] - groups["material_free"] == set(), \
        "charge entries for providers the registry does not know"
    for pid in groups["tts_paid"]:
        assert pid in charges.PAID_TTS, f"priced voice provider without a decision: {pid}"
    assert charges.PAID_TTS <= groups["tts_paid"] | {"useapi-vids", "useapi-minimax", "useapi-mureka"}


def test_aigei_accepted_only_with_the_signature_of_this_key(client, queue, aigei_key):
    params = _aigei_params()
    check = client.post("/api/v1/studio/classic/check", json=params.model_dump(mode="json")).json()
    signature = next(c["signature"] for c in check["consents"] if c["provider"] == "aigei")
    ok = client.post("/api/v1/studio/classic/generate", json=_body(params, consents=[
        {"id": "confirm_aigei_charge", "signature": signature}]))
    assert ok.status_code == 200, ok.text
    assert len(queue.calls) == 1


def test_aigei_refused_without_consent(client, queue, aigei_key):
    params = _aigei_params(confirm_aigei_charge=False)
    r = client.post("/api/v1/studio/classic/generate", json=_body(params))
    assert r.status_code == 402
    assert queue.calls == []


def test_aigei_refused_after_a_changed_key(client, queue, aigei_key):
    params = _aigei_params()
    check = client.post("/api/v1/studio/classic/check", json=params.model_dump(mode="json")).json()
    signature = next(c["signature"] for c in check["consents"] if c["provider"] == "aigei")
    aigei_key("another-key")
    r = client.post("/api/v1/studio/classic/generate", json=_body(params, consents=[
        {"id": "confirm_aigei_charge", "signature": signature}]))
    assert r.status_code == 402
    assert r.json()["data"]["code"] == "consent_stale"
    assert queue.calls == []


def test_aigei_refused_after_a_changed_input(client, queue, aigei_key):
    params = _aigei_params()
    check = client.post("/api/v1/studio/classic/check", json=params.model_dump(mode="json")).json()
    signature = next(c["signature"] for c in check["consents"] if c["provider"] == "aigei")
    changed = _aigei_params(video_count=3)
    r = client.post("/api/v1/studio/classic/generate", json=_body(changed, consents=[
        {"id": "confirm_aigei_charge", "signature": signature}]))
    assert r.status_code == 402
    assert queue.calls == []


def test_double_click_and_retry_after_lost_answer_buy_once(client, queue, aigei_key):
    params = _aigei_params()
    check = client.post("/api/v1/studio/classic/check", json=params.model_dump(mode="json")).json()
    signature = next(c["signature"] for c in check["consents"] if c["provider"] == "aigei")
    body = _body(params, consents=[{"id": "confirm_aigei_charge", "signature": signature}])
    first = client.post("/api/v1/studio/classic/generate", json=body).json()
    second = client.post("/api/v1/studio/classic/generate", json=body).json()
    assert second.get("task_id") == first.get("task_id") and second.get("rejoined") is True, (first, second)
    assert len(queue.calls) == 1


def test_script_and_plain_paid_parts_are_notices_not_consents(client, queue, aigei_key):
    params = TaskVideoRequest(video_subject="Đại dương", font_name="", video_source="local")
    check = client.post("/api/v1/studio/classic/check", json=params.model_dump(mode="json")).json()
    assert check["consents"] == []
    assert all(n["provider"] for n in check["notices"]) or check["notices"] == []


# --- every registered paid material source, parametrised from the registry itself -----------------------
#
# The four cases use a fake charge value (the real per-provider value is covered by the worker tests). The
# server contract is what is tested here: missing tick, stale signature after a changed value, changed input,
# and one purchase for a double click. A new paid material source gets a parameter automatically.

# Quoted sources (ClipCloud) need a live quote before they have a consent: the quote tests cover them.
PAID_MATERIAL = sorted(charges.classified_providers()["material_paid"] - admission.QUOTED)


def _fake_material(monkeypatch, provider, value_ref):
    import dataclasses

    original = charges.MATERIAL_CHARGES[provider]
    fake = dataclasses.replace(original, value=lambda _p, _s: value_ref["v"], applies=lambda _p: True)
    monkeypatch.setitem(charges.MATERIAL_CHARGES, provider, fake)
    return fake


def _consent_for(client, params, provider):
    check = client.post("/api/v1/studio/classic/check", json=params.model_dump(mode="json")).json()
    return next((c for c in check["consents"] if c["provider"] == provider), None)


def _material_params(provider, **extra):
    # The old page offers only the source's own clip lengths (one fixed length for hiapi and the like): use one.
    from app.studio.classic import admission as adm

    extra.setdefault("video_clip_duration", min(adm._clip_options(provider)))
    return TaskVideoRequest(video_subject="Đại dương", font_name="", video_source=provider, **extra)


@pytest.mark.parametrize("provider", PAID_MATERIAL)
def test_paid_material_consent_contract(provider, client, queue, monkeypatch):
    from app.studio.classic import admission as adm

    value = {"v": f"{provider}-price-1"}
    fake = _fake_material(monkeypatch, provider, value)
    monkeypatch.setattr(adm, "charge_settings", lambda: {})
    monkeypatch.setattr(adm, "_material_ready", lambda t: {provider: (True, "")}, raising=False)

    if not fake.field:
        # Paid without a tick on the old page: a notice, never a consent. The run is accepted once.
        params = _material_params(provider)
        check = client.post("/api/v1/studio/classic/check", json=params.model_dump(mode="json")).json()
        assert all(c["provider"] != provider for c in check["consents"])
        assert any(n["provider"] == provider for n in check["notices"]) or check["problems"]
        r = client.post("/api/v1/studio/classic/generate", json=_body(params))
        assert r.status_code in (200, 409), r.text
        return

    params = _material_params(provider, **{fake.field: True})
    consent = _consent_for(client, params, provider)
    assert consent is not None and consent["flag"] == fake.field
    sig = consent["signature"]
    grant = [{"id": consent["flag"], "signature": sig}]

    # refused without the consent id (the tick is the consent)
    r = client.post("/api/v1/studio/classic/generate", json=_body(params))
    assert r.status_code == 402, r.text
    assert queue.calls == []

    # accepted with the signature
    ok = client.post("/api/v1/studio/classic/generate", json=_body(params, consents=grant))
    assert ok.status_code == 200, ok.text
    assert len(queue.calls) == 1

    # double click: the same request joins the running task, never a second purchase
    again = client.post("/api/v1/studio/classic/generate", json=_body(params, consents=grant))
    assert again.status_code == 200 and again.json()["rejoined"] is True
    assert len(queue.calls) == 1

    # refused after a changed price: the signature of the old value is stale
    value["v"] = f"{provider}-price-2"
    stale = client.post("/api/v1/studio/classic/generate", json=_body(params, consents=grant))
    assert stale.status_code == 402 and stale.json()["data"]["code"] == "consent_stale"
    assert len(queue.calls) == 1


# --- step 1: voices and music (named useapi consents, notices for the rest) ----------------------------------

from app.services import useapi_audio  # noqa: E402
from app.studio.classic import admission as _adm  # noqa: E402

USEAPI_VOICES = ["useapi-vids:alice", "useapi-minimax:bob", "useapi-mureka:carl"]


@pytest.fixture
def useapi_key(monkeypatch):
    """The useapi.net token is read from in-memory settings only, never from the file on disk."""
    key = {"v": "token-one"}
    monkeypatch.setattr(useapi_audio, "get_api_key", lambda settings=None: key["v"])
    monkeypatch.setattr(_adm, "_tts_ready", lambda spec, t: (True, ""))
    return key


def _voice_params(voice, **extra):
    extra.setdefault("video_subject", "Đại dương")
    return TaskVideoRequest(video_source="local", font_name="", voice_name=voice, **extra)


def _send(client, params, consents=()):
    body = {"params": params.model_dump(mode="json"), "signature": admission.input_signature(params),
            "consents": list(consents)}
    return client.post("/api/v1/studio/classic/generate", json=body)


@pytest.mark.parametrize("voice", USEAPI_VOICES)
def test_useapi_voice_consent_contract(voice, client, queue, useapi_key):
    params = _voice_params(voice)
    check = client.post("/api/v1/studio/classic/check", json=params.model_dump(mode="json")).json()
    consent = next(c for c in check["consents"] if c["flag"] == "useapi_voice")
    grant = [{"id": "useapi_voice", "signature": consent["signature"]}]

    assert _send(client, params).status_code == 402          # refused without the consent
    assert queue.calls == []
    assert _send(client, params, grant).status_code == 200  # accepted with it
    assert len(queue.calls) == 1
    again = _send(client, params, grant)                     # double click joins, never buys twice
    assert again.status_code == 200 and again.json()["rejoined"] is True and len(queue.calls) == 1

    useapi_key["v"] = "token-two"                             # changed key: the consent is stale
    stale = _send(client, params, grant)
    assert stale.status_code == 402 and stale.json()["data"]["code"] == "consent_stale"
    useapi_key["v"] = "token-one"

    changed = _voice_params(voice, video_subject="Rừng núi")  # changed input with the old signature
    stale_input = _send(client, changed, grant)
    assert stale_input.status_code == 402 and stale_input.json()["data"]["code"] == "consent_stale"
    assert len(queue.calls) == 1


def _music_params(**extra):
    return TaskVideoRequest(video_subject="Đại dương", font_name="", video_source="local", voice_name="vi-VN-HoaiMyNeural-Female",
                            bgm_type="useapi", bgm_volume=0.2, video_music_prompt="piano êm", **extra)


def test_useapi_music_consent_contract(client, queue, useapi_key):
    params = _music_params()
    check = client.post("/api/v1/studio/classic/check", json=params.model_dump(mode="json")).json()
    consent = next(c for c in check["consents"] if c["flag"] == "useapi_music")
    grant = [{"id": "useapi_music", "signature": consent["signature"]}]

    assert _send(client, params).status_code == 402
    assert _send(client, params, grant).status_code == 200
    assert len(queue.calls) == 1
    assert _send(client, params, grant).json()["rejoined"] is True and len(queue.calls) == 1
    useapi_key["v"] = "token-two"
    stale = _send(client, params, grant)
    assert stale.status_code == 402 and stale.json()["data"]["code"] == "consent_stale"


@pytest.mark.parametrize("bgm, extra", [
    ("elevenlabs", {}),
    ("sonilo", {"sonilo_bgm_prompt": "calm strings"}),
])
def test_notice_music_is_not_blocking(bgm, extra, client, queue, monkeypatch):
    """Paid music the old page ran without a tick: a notice on /check, and the run is accepted."""
    from app.config import config

    monkeypatch.setattr(_adm, "_tts_ready", lambda spec, t: (True, ""))
    monkeypatch.setitem(config.app, "sonilo_api_key", "fake-sonilo-key")
    params = TaskVideoRequest(video_subject="Đại dương", font_name="", video_source="local", voice_name="vi-VN-HoaiMyNeural-Female",
                              bgm_type=bgm, bgm_volume=0.2, **extra)
    check = client.post("/api/v1/studio/classic/check", json=params.model_dump(mode="json")).json()
    assert check["consents"] == []
    assert any(n["provider"] == bgm for n in check["notices"]), check
    r = _send(client, params)
    assert r.status_code == 200, r.text
    assert len(queue.calls) == 1


# --- step 2: a retry after a purchase asks for a new consent (no resume exists in the engine) ----------------

def test_retry_after_a_submitted_paid_run_asks_again(client, queue, aigei_key):
    """The first run was submitted and bought; the queue has finished it, so it is no longer active. The same
    consent signature must not buy again: the person confirms the charge once more."""
    params = _aigei_params()
    check = client.post("/api/v1/studio/classic/check", json=params.model_dump(mode="json")).json()
    signature = next(c["signature"] for c in check["consents"] if c["provider"] == "aigei")
    grant = [{"id": "confirm_aigei_charge", "signature": signature}]
    first = client.post("/api/v1/studio/classic/generate", json=_body(params, consents=grant))
    assert first.status_code == 200 and len(queue.calls) == 1

    queue.active.clear()  # the run has ended, failed or not: the queue no longer reports it active
    retry = client.post("/api/v1/studio/classic/generate", json=_body(params, consents=grant))
    assert retry.status_code == 402 and retry.json()["data"]["code"] == "consent_required"
    assert len(queue.calls) == 1, "a retry with the same signature must not buy again"

    fresh = client.post("/api/v1/studio/classic/generate", json=_body(params, consents=grant))
    assert fresh.status_code == 402  # same signature stays spent until a new check gives a new one
    assert len(queue.calls) == 1


def test_submission_that_fails_before_queue_is_not_spent(client, monkeypatch, aigei_key):
    """If the queue refuses the run, nothing was submitted: the same consent may be used for the next try."""
    from app.services import webui_task as wt

    params = _aigei_params()
    check = client.post("/api/v1/studio/classic/check", json=params.model_dump(mode="json")).json()
    signature = next(c["signature"] for c in check["consents"] if c["provider"] == "aigei")
    grant = [{"id": "confirm_aigei_charge", "signature": signature}]
    queue = FakeQueue(fail=True)
    monkeypatch.setattr(wt, "submit_generation", queue.submit_generation)
    monkeypatch.setattr(wt, "is_generation_active", queue.is_generation_active)
    assert client.post("/api/v1/studio/classic/generate", json=_body(params, consents=grant)).status_code == 500
    queue.fail = False
    ok = client.post("/api/v1/studio/classic/generate", json=_body(params, consents=grant))
    assert ok.status_code == 200, ok.text
    assert len(queue.calls) == 2


# --- step 3: live quote for ClipCloud (fakes only) -----------------------------------------------------------

from app.services import clipcloud  # noqa: E402


@pytest.fixture
def clipcloud_quote(monkeypatch):
    """A fake price list: the test sets the price, the free images and the balance. No network."""
    from app.config import config

    state = {"usd": 0.04, "free": 3, "paid": True, "calls": 0}

    def fake_quote_price(style, settings=None):
        state["calls"] += 1
        return {"style": style, "usd_per_image": state["usd"], "has_paid_balance": state["paid"],
                "free_images_left": state["free"]}

    monkeypatch.setattr(clipcloud, "quote_price", fake_quote_price)
    original_ready = _adm._material_ready

    def ready(t):
        result = original_ready(t)
        result = dict(result)
        result["clipcloud_image"] = (True, "")
        return result

    monkeypatch.setattr(_adm, "_material_ready", ready)
    monkeypatch.setitem(config.app, "clipcloud_api_key", "fake-clipcloud-key")
    return state


def _clip_params(**extra):
    return TaskVideoRequest(video_subject="Đại dương", font_name="", video_source="clipcloud_image",
                            voice_name="vi-VN-HoaiMyNeural-Female", **extra)


def _quote(client, params):
    r = client.post("/api/v1/studio/classic/quote", json=params.model_dump(mode="json"))
    assert r.status_code == 200, r.text
    return r.json()


def test_quote_is_free_and_only_for_quoted_sources(client, clipcloud_quote):
    q = _quote(client, _clip_params())
    assert q["usd_per_image"] == 0.04 and q["quote_id"] and q["expires_at"] > 0
    assert clipcloud_quote["calls"] == 1
    not_quoted = client.post("/api/v1/studio/classic/quote", json=_aigei_params().model_dump(mode="json"))
    assert not_quoted.status_code == 422 and not_quoted.json()["data"]["code"] == "quote_not_available"
    assert clipcloud_quote["calls"] == 1  # no provider call for a source without a quote


def test_clipcloud_needs_a_live_quote_and_signs_its_price(client, clipcloud_quote):
    params = _clip_params(confirm_clipcloud_charge=True)
    no_quote = client.post("/api/v1/studio/classic/check", json=params.model_dump(mode="json")).json()
    assert no_quote["consents"] == [] and no_quote["problems"]  # no price yet: check asks for one

    q = _quote(client, params)
    check = client.post(f"/api/v1/studio/classic/check?quote_id={q['quote_id']}",
                        json=params.model_dump(mode="json")).json()
    consent = next(c for c in check["consents"] if c["flag"] == "confirm_clipcloud_charge")
    assert consent["estimate"]["amount"] == 0.04 and consent["estimate"]["sure"] == "quoted"
    grant = [{"id": "confirm_clipcloud_charge", "signature": consent["signature"]}]

    ok = client.post("/api/v1/studio/classic/generate", json={
        "params": params.model_dump(mode="json"), "signature": check["signature"], "consents": grant,
        "quote_id": q["quote_id"]})
    assert ok.status_code == 200, ok.text


def test_changed_price_asks_again(client, clipcloud_quote):
    params = _clip_params(confirm_clipcloud_charge=True)
    q = _quote(client, params)
    check = client.post(f"/api/v1/studio/classic/check?quote_id={q['quote_id']}",
                        json=params.model_dump(mode="json")).json()
    sig = next(c["signature"] for c in check["consents"] if c["flag"] == "confirm_clipcloud_charge")

    clipcloud_quote["usd"] = 0.08  # the price went up: a new quote, the old consent is stale
    q2 = _quote(client, params)
    stale = client.post("/api/v1/studio/classic/generate", json={
        "params": params.model_dump(mode="json"), "signature": check["signature"],
        "consents": [{"id": "confirm_clipcloud_charge", "signature": sig}], "quote_id": q2["quote_id"]})
    assert stale.status_code == 402 and stale.json()["data"]["code"] == "consent_stale"


def test_fewer_free_images_asks_again(client, clipcloud_quote):
    """The old page also asks again when free images run out or a balance appears: the facts are signed."""
    params = _clip_params(confirm_clipcloud_charge=True)
    q = _quote(client, params)
    check = client.post(f"/api/v1/studio/classic/check?quote_id={q['quote_id']}",
                        json=params.model_dump(mode="json")).json()
    sig = next(c["signature"] for c in check["consents"] if c["flag"] == "confirm_clipcloud_charge")
    clipcloud_quote["free"] = 0
    q2 = _quote(client, params)
    recheck = client.post(f"/api/v1/studio/classic/check?quote_id={q2['quote_id']}",
                          json=params.model_dump(mode="json")).json()
    new_sig = next(c["signature"] for c in recheck["consents"] if c["flag"] == "confirm_clipcloud_charge")
    assert new_sig != sig


def test_expired_quote_is_refused(client, clipcloud_quote):
    import time

    params = _clip_params(confirm_clipcloud_charge=True)
    q = _quote(client, params)
    with admission._quotes_lock:
        admission._quotes[q["quote_id"]]["expires"] = time.time() - 1
    check = client.post(f"/api/v1/studio/classic/check?quote_id={q['quote_id']}",
                        json=params.model_dump(mode="json")).json()
    assert check["consents"] == [] and check["problems"]
    r = client.post("/api/v1/studio/classic/generate", json={
        "params": params.model_dump(mode="json"), "signature": check["signature"], "consents": [],
        "quote_id": q["quote_id"]})
    assert r.status_code == 409
    assert clipcloud_quote["calls"] == 1  # the expiry check never calls the provider
