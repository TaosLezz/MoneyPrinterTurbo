"""Classic catalogue options: every source and TTS server is described, values validate, no secret leaks."""

import pytest

from app.config import config
from app.models.schema import TaskVideoRequest
from app.providers.material.registry import MATERIAL_PROVIDER_REGISTRY
from app.providers.tts.registry import TTS_PROVIDER_REGISTRY
from app.studio.classic.catalogue import build_catalogue
from app.studio.classic.sources import MODEL_SELECTORS, model_options


def _catalogue():
    return build_catalogue("vi")


def _groups_fields(catalogue):
    return [(g.id, f) for g in catalogue.groups for f in g.fields]


def test_every_source_and_tts_server_has_fields_or_a_no_options_note():
    catalogue = _catalogue()
    for item in [*catalogue.sources, *catalogue.tts]:
        assert item.fields or item.no_options_note.strip(), f"{item.id}: neither fields nor a note"
    assert {s.id for s in catalogue.sources} == {spec.provider_id for spec in MATERIAL_PROVIDER_REGISTRY}
    assert {t.id for t in catalogue.tts} == {spec.provider_id for spec in TTS_PROVIDER_REGISTRY}


def test_model_selectors_list_real_models_and_defaults_are_options():
    catalogue = _catalogue()
    by_id = {s.id: s for s in catalogue.sources}
    assert set(MODEL_SELECTORS) <= set(by_id)
    for provider_id in MODEL_SELECTORS:
        config_key, options, default = model_options(provider_id)
        field = by_id[provider_id].fields[0]
        assert field.param == config_key
        assert field.type == "choice"
        values = [option.value for option in field.options]
        assert values == [value for value, _ in options]
        assert default in values, f"{provider_id}: default {default!r} is not an option"
        assert len(values) == len(set(values))
        assert all(option.label.strip() for option in field.options)


def test_option_values_are_accepted_by_the_request_model():
    catalogue = _catalogue()
    checked = 0
    for group_id, field in _groups_fields(catalogue):
        if field.param not in TaskVideoRequest.model_fields:
            continue
        for option in field.options:
            TaskVideoRequest(video_subject="test", **{field.param: option.value})
            checked += 1
        if field.type == "slider" and field.min is not None:
            for value in (field.min, field.max):
                TaskVideoRequest(video_subject="test", **{field.param: value})
                checked += 1
    assert checked > 10


def test_defaults_equal_the_request_model_defaults():
    catalogue = _catalogue()
    defaults = TaskVideoRequest.model_fields
    for group_id, field in _groups_fields(catalogue):
        if field.param not in defaults or field.default is None:
            continue
        expected = defaults[field.param].get_default(call_default_factory=True)
        expected = getattr(expected, "value", expected)
        if field.param in ("paragraph_number", "subtitle_enabled", "match_materials_to_script"):
            continue  # defaults come from saved UI values, checked elsewhere
        assert field.default == expected, f"{field.param}: {field.default!r} != {expected!r}"


def test_choice_defaults_are_listed_options():
    catalogue = _catalogue()
    for item in [*catalogue.sources, *catalogue.tts, *catalogue.groups]:
        fields = item.fields if hasattr(item, "fields") else []
        for field in fields:
            if field.type in ("choice", "multichoice") and field.options and field.default is not None:
                values = [option.value for option in field.options]
                defaults = field.default if isinstance(field.default, list) else [field.default]
                for value in defaults:
                    assert value in values, f"{field.param}: default {value!r} not an option"


def test_tts_speed_slider_is_bounded_and_accepted_by_request():
    catalogue = _catalogue()
    for server in catalogue.tts:
        for field in server.fields:
            if field.param == "voice_rate":
                assert field.min == 0.5 and field.max == 2.0 and field.step == 0.05
                assert field.min <= field.default <= field.max


def test_publish_group_has_no_secret_and_valid_options():
    catalogue = _catalogue()
    publish = next(g for g in catalogue.groups if g.id == "publish")
    params = {f.param for f in publish.fields}
    assert "upload_post_api_key" not in params and "upload_post_username" not in params
    audience = next(f for f in publish.fields if f.param == "upload_post_youtube_made_for_kids")
    assert [o.value for o in audience.options] == [False, True]


def test_secrets_never_appear_in_the_output(monkeypatch):
    secret = "SECRET-TEST-VALUE-9f3a"
    monkeypatch.setitem(config.app, "upload_post_api_key", secret)
    monkeypatch.setitem(config.app, "pixabay_api_keys", [secret])
    monkeypatch.setitem(config.app, "elevenlabs_api_key", secret)
    monkeypatch.setitem(config.app, "minimax_api_key", secret)
    text = build_catalogue("vi").model_dump_json()
    assert secret not in text


def test_real_readiness_follows_saved_keys(monkeypatch):
    monkeypatch.setitem(config.app, "pexels_api_keys", [])
    before = next(s for s in build_catalogue("vi").sources if s.id == "pexels")
    assert before.ready is False
    assert before.settings_link == "/settings/video?provider=pexels"
    assert before.missing

    monkeypatch.setitem(config.app, "pexels_api_keys", ["k-test"])
    after = next(s for s in build_catalogue("vi").sources if s.id == "pexels")
    assert after.ready is True
    assert after.missing == ""
    assert after.settings_link == ""


def test_local_source_is_always_ready():
    local = next(s for s in build_catalogue("vi").sources if s.id == "local")
    assert local.ready is True and local.settings_link == ""


def test_tts_readiness_reads_required_settings(monkeypatch):
    server = next(t for t in build_catalogue("vi").tts if t.id == "siliconflow")
    assert server.ready is False
    assert server.settings_link == "/settings/voice?provider=siliconflow"
    edge = next(t for t in build_catalogue("vi").tts if t.id == "azure-tts-v1")
    assert edge.ready is True


@pytest.mark.parametrize("lang", ["vi", "en"])
def test_labels_exist_in_both_languages(lang):
    catalogue = build_catalogue(lang)
    assert catalogue.lang == lang
    for group in catalogue.groups:
        assert group.label.strip()
