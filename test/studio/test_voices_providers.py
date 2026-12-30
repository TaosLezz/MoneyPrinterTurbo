"""Cloud voices: readiness from local settings, refresh only on request, cached merged list."""

import sys
import time

import pytest

from app.providers.tts.registry import TTS_PROVIDER_REGISTRY
from app.studio.voices import providers
from app.studio.voices.models import VoiceOut


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    providers.reset_cache()
    monkeypatch.setattr(providers, "_settings_section", lambda section: {})
    yield
    providers.reset_cache()


def _row(provider_id):
    return next(r for r in providers.provider_status() if r["provider"] == provider_id)


def test_every_registry_provider_has_a_status_line():
    ids = [r["provider"] for r in providers.provider_status()]
    assert ids == [s.provider_id for s in TTS_PROVIDER_REGISTRY]


def test_missing_key_gives_reason_and_settings_link():
    row = _row("elevenlabs")
    assert row["state"] == "missing_key"
    assert row["reason"] and row["action"]
    assert row["settings_link"] == "/settings/tts?provider=elevenlabs"


def test_key_from_settings_makes_provider_ready(monkeypatch):
    monkeypatch.setattr(providers, "_settings_section",
                        lambda section: {"elevenlabs_api_key": "x"} if section == "elevenlabs" else {})
    monkeypatch.setattr(providers, "_credential", lambda spec: "k" if spec.provider_id == "elevenlabs" else "")
    assert _row("elevenlabs")["state"] == "ready"


def test_bundled_edge_voices_have_gender_only_from_the_list(monkeypatch, tmp_path):
    listing = tmp_path / "voice-list.txt"
    listing.write_text("Name: vi-VN-HoaiMyNeural\nGender: Female\n\nName: vi-VN-NamMinhNeural\nGender: Male\n", "utf8")
    monkeypatch.setattr(providers, "EDGE_LIST", listing)
    rows = {v.id: v for v in providers.cloud_rows()}
    assert rows["vi-VN-HoaiMyNeural"].gender == "female"
    assert rows["vi-VN-HoaiMyNeural"].language == "vi-VN"
    assert rows["vi-VN-HoaiMyNeural"].adjustable[0].key == "rate"


def test_no_remote_call_without_refresh(monkeypatch):
    calls = []
    monkeypatch.setattr(providers, "_loaders", lambda: {"gemini-tts": lambda key: calls.append(key) or []})
    providers.cloud_rows()
    providers.provider_status()
    assert calls == []


def test_refresh_keeps_last_good_list_when_fetch_fails(monkeypatch):
    results = iter([["gemini:Kore", "gemini:Puck"], RuntimeError("network")])

    def loader(key):
        value = next(results)
        if isinstance(value, Exception):
            raise value
        return value

    monkeypatch.setattr(providers, "_loaders", lambda: {"gemini-tts": loader})
    good = providers.refresh("gemini-tts")
    assert good["ok"] and good["count"] == 2 and good["refreshed_at"]
    bad = providers.refresh("gemini-tts")
    assert bad["ok"] is False and bad["error"] == "RuntimeError" and bad["count"] == 2
    gemini = {v.id for v in providers.cloud_rows() if v.provider == "Google Gemini TTS"}
    assert gemini == {"gemini:Kore", "gemini:Puck"}


def test_dict_directory_keeps_name_and_only_provider_metadata(monkeypatch):
    item = {"voice_id": "abc", "voice_name": "Lan", "gender": "Female"}
    monkeypatch.setattr(providers, "_loaders", lambda: {"minimax-tts": lambda key: [item]})
    providers.refresh("minimax-tts")
    row = next(v for v in providers.cloud_rows() if v.name == "Lan")
    assert isinstance(row, VoiceOut) and row.gender == "female" and row.language is None
    assert row.source == "api" and row.kind == "tts"
    keys = {p.key for p in row.adjustable}
    assert keys == {"rate", "volume"}


def test_unknown_provider_refresh_is_key_error():
    with pytest.raises(KeyError):
        providers.refresh("nope")


def test_merged_list_is_cached_and_fast_for_1000_voices(monkeypatch):
    many = [f"v3:voice{i}" for i in range(1000)]
    monkeypatch.setattr(providers, "_loaders", lambda: {"siliconflow": lambda key: many})
    providers.refresh("siliconflow")
    providers.cloud_rows()
    started = time.perf_counter()
    rows = providers.cloud_rows()
    elapsed = time.perf_counter() - started
    assert len([r for r in rows if r.provider == "SiliconFlow"]) == 1000 and elapsed < (0.4 if "coverage" in sys.modules else 0.1)


def test_edge_voice_has_friendly_name_and_display_fields(monkeypatch):
    from app.studio.voices.models import VoiceOut
    from app.providers.tts.registry import TTS_PROVIDER_REGISTRY

    spec = next(s for s in TTS_PROVIDER_REGISTRY if s.provider_id == "azure-tts-v1")
    monkeypatch.setattr(providers, "_edge_bundled", lambda: [{"id": "vi-VN-HoaiMyNeural", "gender": "Female"}])
    row = next(r for r in providers._bundled_rows())
    assert isinstance(row, VoiceOut)
    assert row.name == "Hoài My" and row.id == "vi-VN-HoaiMyNeural"
    assert row.language == "vi-VN" and row.region == "VN"
    assert row.language_name == "Tiếng Việt" and row.language_name_en == "Vietnamese"
    assert row.region_name == "Việt Nam" and row.region_name_en == "Vietnam"
    assert row.gender == "female"
    assert spec.provider_id == "azure-tts-v1"


def test_label_helpers_only_state_what_the_provider_says():
    from app.studio.voices import labels

    assert labels.friendly_edge_name("af-ZA-AdriNeural") == "Adri"
    assert labels.split_locale("en-US") == ("en", "US")
    assert labels.split_locale(None) == (None, None)
    assert labels.gender_code("Male") == "male" and labels.gender_code("???") is None
    assert labels.language_names("xx") == ("xx", "xx")
    assert labels.region_names(None) == (None, None)
