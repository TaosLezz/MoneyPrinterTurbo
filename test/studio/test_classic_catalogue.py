"""Classic catalogue: coverage of VideoParams, registries, defaults and no secret in the output."""

import pytest

from app.config import config
from app.models.schema import VideoParams
from app.providers.material.registry import MATERIAL_PROVIDER_REGISTRY
from app.providers.tts.registry import TTS_PROVIDER_REGISTRY
from app.studio.classic.catalogue import EXCLUDED_PARAMS, build_catalogue


def _all_params(catalogue):
    return {f.param for g in catalogue.groups for f in g.fields}


def test_every_video_param_is_shown_or_excluded_with_reason():
    catalogue = build_catalogue("vi")
    shown = _all_params(catalogue) | {f.param for s in catalogue.sources for f in s.fields}
    missing = set(VideoParams.model_fields) - shown - set(EXCLUDED_PARAMS)
    assert not missing, f"VideoParams fields neither shown nor excluded: {sorted(missing)}"
    assert all(reason.strip() for reason in EXCLUDED_PARAMS.values())


def test_every_material_source_and_tts_server_is_listed():
    catalogue = build_catalogue("vi")
    assert [s.id for s in catalogue.sources] == [spec.provider_id for spec in MATERIAL_PROVIDER_REGISTRY]
    assert [t.id for t in catalogue.tts] == [spec.provider_id for spec in TTS_PROVIDER_REGISTRY]


def test_ready_and_missing_are_consistent():
    catalogue = build_catalogue("vi")
    for item in [*catalogue.sources, *catalogue.tts]:
        if item.ready:
            assert item.missing == ""
        else:
            assert item.missing, f"{item.id} is not ready but has no reason"


def test_defaults_match_the_session_and_model():
    catalogue = build_catalogue("vi")
    fields = {f.param: f for g in catalogue.groups for f in g.fields}
    assert fields["video_count"].default == VideoParams.model_fields["video_count"].default
    assert fields["video_aspect"].default == VideoParams.model_fields["video_aspect"].default.value
    assert fields["voice_rate"].default == 1.0
    assert fields["paragraph_number"].default == 1
    assert fields["stroke_width"].default == 1.5


def test_no_secret_value_in_output(monkeypatch):
    secret = "sk-test-SECRET-VALUE-123"
    monkeypatch.setitem(config.app, "pexels_api_keys", [secret])
    monkeypatch.setitem(config.app, "gemini_api_key", secret)
    catalogue = build_catalogue("vi")
    assert secret not in catalogue.model_dump_json()
    pexels = next(s for s in catalogue.sources if s.id == "pexels")
    assert pexels.ready is True


def test_catalogue_route(client):
    response = client.get("/api/v1/studio/classic/catalogue", params={"lang": "vi"})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["lang"] == "vi"
    assert {g["id"] for g in body["groups"]} == {"script", "material", "video", "audio", "music", "subtitle", "publish"}
    assert len(body["sources"]) == len(MATERIAL_PROVIDER_REGISTRY)


def test_catalogue_rejects_bad_lang(client):
    response = client.get("/api/v1/studio/classic/catalogue", params={"lang": "../x"})
    assert response.status_code == 422


def test_fonts_list_is_a_list():
    pytest.importorskip("freetype")
    catalogue = build_catalogue("vi")
    assert isinstance(catalogue.fonts, list)


def test_config_backed_controls_say_where_they_are_saved():
    """The screen saves these through PATCH /studio/settings before the start: each names its config key."""
    from app.studio.classic.catalogue import build_catalogue

    catalogue = build_catalogue("vi")
    fields = {f.param: f for g in catalogue.groups for f in g.fields}
    fields.update({f.param: f for s in catalogue.sources for f in s.fields})
    fields.update({f.param: f for t in catalogue.tts for f in t.fields})
    music = fields["useapi_music_model"]
    assert music.writes == "app.useapi_music_model"
    assert music.options and all(o.value and o.label for o in music.options)
    assert fields["useapi_kling_tts_emotion"].writes == "app.useapi_kling_tts_emotion"


def test_jalapeno_model_and_resolution_are_config_backed_with_the_old_options():
    from app.services import jalapeno_video
    from app.services.volcengine_seedance import SUPPORTED_RESOLUTIONS
    from app.studio.classic import sources

    fields = {f.param: f for f in sources.source_extra_fields("jalapeno", lambda vi, en: en)}
    model, res = fields["jalapeno_video_model"], fields["jalapeno_video_resolution"]
    assert model.writes == "app.jalapeno_video_model" and res.writes == "app.jalapeno_video_resolution"
    assert {o.value for o in model.options} == set(jalapeno_video.MODEL_URLS)
    assert {o.value for o in res.options} == set(SUPPORTED_RESOLUTIONS)
    assert res.default == jalapeno_video.DEFAULT_RESOLUTION
    assert "4–15 s" in model.help  # the shortest clip the old notice names for the default model
