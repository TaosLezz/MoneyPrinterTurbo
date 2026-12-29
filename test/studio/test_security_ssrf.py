"""SSRF and key forwarding (SECURITY_REVIEW round 2, item 4). No network: requests.get is replaced by a recorder."""

import pytest

from app.studio.settings import models, service

FAKE_KEY = "sk" + "-fake-0123456789abcdefghij"


def _openai_compatible_provider():
    from app.models.llm_provider import LLM_PROVIDER_REGISTRY

    for p in LLM_PROVIDER_REGISTRY:
        if p.adapter == "openai_compatible" and p.show_api_key:
            return p
    pytest.skip("no openai-compatible provider with a key field in this build")


@pytest.fixture
def recorder(monkeypatch):
    calls = []

    class Reply:
        status_code = 200

        def json(self):
            return {"data": [{"id": "m1"}]}

    def fake_get(url, headers=None, timeout=None):
        calls.append((url, headers))
        return Reply()

    monkeypatch.setattr(models.requests, "get", fake_get)
    return calls


def _set(monkeypatch, base):
    provider = _openai_compatible_provider()
    values = {provider.config_key("api_key"): FAKE_KEY, provider.config_key("base_url"): base}
    monkeypatch.setattr(service, "_live_value", lambda section, key: values.get(key))
    return provider


def test_stored_key_is_not_sent_to_a_plain_http_address(recorder, monkeypatch):
    provider = _set(monkeypatch, "http://8.8.8.8/v1")
    models.list_llm_models(provider.provider_id)
    assert not any(FAKE_KEY in str(h) for _, h in recorder), "key sent over plain http to a remote host"


def test_changed_address_with_stored_key_needs_confirmation_at_save(monkeypatch):
    """S-1: a changed address with a stored key answers 409 key_to_new_host until the host is confirmed."""
    from app.studio.errors import StudioError

    provider = _openai_compatible_provider()
    key_path = f"app.{provider.config_key('api_key')}"
    url_path = f"app.{provider.config_key('base_url')}"
    values = {provider.config_key("api_key"): FAKE_KEY, provider.config_key("base_url"): "https://old.example/v1"}
    monkeypatch.setattr(service, "_live_value", lambda section, key: values.get(key))
    with pytest.raises(StudioError) as err:
        service._check_key_addresses({url_path: "https://attacker.example/v1"}, [])
    assert err.value.status == 409 and err.value.code == "key_to_new_host"
    assert "attacker.example" in err.value.message
    # Confirmed host: no error. A key typed in the same request is the person's own key: no error.
    service._check_key_addresses({url_path: "https://attacker.example/v1"}, ["attacker.example"])
    service._check_key_addresses({url_path: "https://attacker.example/v1", key_path: "sk-new-typed-key-1234567890"}, [])


def test_stored_key_is_never_sent_over_plain_http_to_a_public_host_at_save(monkeypatch):
    from app.studio.errors import StudioError

    provider = _openai_compatible_provider()
    url_path = f"app.{provider.config_key('base_url')}"
    values = {provider.config_key("api_key"): FAKE_KEY, provider.config_key("base_url"): "https://old.example/v1"}
    monkeypatch.setattr(service, "_live_value", lambda section, key: values.get(key))
    with pytest.raises(StudioError) as err:
        service._check_key_addresses({url_path: "http://8.8.8.8/v1"}, ["8.8.8.8"])
    assert err.value.code == "key_over_plain_http"


def test_user_key_is_sent_to_the_saved_address_as_documented(recorder, monkeypatch):
    # Documented behaviour (models.py docstring): the stored key is used for GET {base_url}/models.
    provider = _set(monkeypatch, "http://127.0.0.1:9/v1")
    models.list_llm_models(provider.provider_id)
    assert recorder and recorder[0][0] == "http://127.0.0.1:9/v1/models"
