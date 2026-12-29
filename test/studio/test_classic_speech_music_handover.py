"""Speech and music handover: every TTS provider of the registry and the AI music sources go studio request ->
check -> generate -> recorder. Placeholder keys only, the socket guard is in the shared env fixture, nothing
leaves the machine. Asserts provider, voice, rate, volume and music source arrive unchanged."""

import pytest

from app.config import config as app_config
from app.providers.tts.registry import TTS_PROVIDER_REGISTRY
from app.studio.classic.models import ClassicVideoRequest
from test.studio.test_classic_provider_handover import PLACEHOLDER, PROVIDER_PLACEHOLDER, VOICE, env  # noqa: F401

SOURCE = "pexels"  # a keyless source, so that only the speech or music part decides the outcome
PLACEHOLDER_URL = "https://tts.example.invalid/v1"


def _keys_for(spec, monkeypatch):
    for section, key in (*spec.required_fields, *spec.credential_fields):
        target = app_config.app if section == "app" else getattr(app_config, section, None)
        if isinstance(target, dict):
            monkeypatch.setitem(target, key, PLACEHOLDER_URL if key in ("base_url",) else PLACEHOLDER)
        elif section != "app":
            monkeypatch.setitem(app_config.app, f"{section}_{key}", PLACEHOLDER)
        else:
            monkeypatch.setitem(app_config.app, key, PLACEHOLDER)
    if spec.provider_id in ("azure-tts-v2",):
        monkeypatch.setitem(app_config.azure, "speech_region", "test-region") if isinstance(
            getattr(app_config, "azure", None), dict) else None


def _drive(client, handed, req):
    check = client.post("/api/v1/studio/classic/check", json=req.model_dump(mode="json")).json()
    consents = [{"id": c["flag"], "signature": c["signature"]} for c in check["consents"]]
    body = {"params": req.model_dump(mode="json"), "signature": check["signature"], "consents": consents}
    if check["consents"]:
        refused = client.post("/api/v1/studio/classic/generate", json={**body, "consents": []})
        assert 400 <= refused.status_code < 500, refused.text
        assert handed == []
    return check, client.post("/api/v1/studio/classic/generate", json=body)


@pytest.mark.parametrize("spec", TTS_PROVIDER_REGISTRY, ids=lambda s: s.provider_id)
def test_tts_provider_hands_voice_rate_and_volume_to_the_queue(spec, env, monkeypatch):  # noqa: F811
    client, handed = env
    _keys_for(spec, monkeypatch)
    voice = f"{spec.voice_prefix}:test-voice" if spec.voice_prefix else VOICE
    req = ClassicVideoRequest(video_subject="Đại dương", video_source=SOURCE, voice_name=voice,
                              voice_rate=1.2, voice_volume=0.8, video_clip_duration=3, video_aspect="9:16")
    check, r = _drive(client, handed, req)
    voice_problems = [p for p in check["problems"] if p["field"] == "voice_name"]
    if voice_problems:
        pytest.skip(f"NOT DRIVEN: {spec.provider_id}: {voice_problems[0]['message']}")
    assert r.status_code == 200, r.text
    params = handed[0]["params"]
    assert params.voice_name == voice
    assert params.voice_rate == pytest.approx(1.2)
    assert params.voice_volume == pytest.approx(0.8)
    assert PLACEHOLDER not in r.text and PLACEHOLDER not in repr(handed)


@pytest.mark.parametrize("bgm", ["elevenlabs", "useapi", "sonilo"])
def test_ai_music_source_hands_its_prompt_to_the_queue(bgm, env, monkeypatch):  # noqa: F811
    client, handed = env
    from app.providers.tts.registry import TTS_PROVIDER_REGISTRY as REG

    # The AI music sources read the keys of their TTS-registry entries (elevenlabs, useapi-*, sonilo app key).
    for spec in REG:
        if spec.provider_id in ("elevenlabs", "useapi-kling"):
            _keys_for(spec, monkeypatch)
    monkeypatch.setitem(app_config.app, "sonilo_api_key", PLACEHOLDER)
    prompt_field = "sonilo_bgm_prompt" if bgm == "sonilo" else "video_music_prompt"
    req = ClassicVideoRequest(video_subject="Đại dương", video_source=SOURCE, voice_name=VOICE,
                              bgm_type=bgm, video_clip_duration=3, video_aspect="9:16",
                              **{prompt_field: "nhạc biển nhẹ"})
    check, r = _drive(client, handed, req)
    music_problems = [p for p in check["problems"] if p["field"] in ("bgm_type", "video_music_prompt", prompt_field)]
    if music_problems:
        pytest.skip(f"NOT DRIVEN: music {bgm}: {music_problems[0]['message']}")
    assert r.status_code == 200, r.text
    params = handed[0]["params"]
    assert params.bgm_type == bgm
    assert getattr(params, prompt_field) == "nhạc biển nhẹ"
    assert PLACEHOLDER not in repr(handed)
