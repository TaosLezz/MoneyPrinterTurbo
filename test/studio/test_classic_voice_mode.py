"""Voiceover mode of the classic page: automatic (TTS), own file (upload), no voiceover. Fakes only."""

from app.services.voice import NO_VOICE_NAME
from app.studio.classic import admission
from app.studio.classic.models import ClassicVideoRequest


def _req(**kw):
    base = {"video_subject": "Đại dương", "video_source": "pexels", "voice_name": "vi-VN-HoaiMyNeural-Female"}
    base.update(kw)
    return ClassicVideoRequest(**base)


def test_default_mode_is_automatic_and_keeps_the_voice():
    assert _req().voice_mode == "tts"
    assert admission.apply_voice_mode(_req()).voice_name == "vi-VN-HoaiMyNeural-Female"


def test_none_mode_runs_without_voice_and_drops_an_uploaded_file():
    out = admission.apply_voice_mode(_req(voice_mode="none", custom_audio_file="a" * 32))
    assert out.voice_name == NO_VOICE_NAME and out.custom_audio_file == ""


def test_upload_mode_needs_the_file():
    result = admission.check(_req(voice_mode="upload", custom_audio_file=""), "vi")
    assert any(p.field == "custom_audio_file" for p in result.problems)


def test_none_mode_is_not_refused_as_an_unknown_voice():
    result = admission.check(_req(voice_mode="none"), "vi")
    assert not [p for p in result.problems if p.field == "voice_name"]


def test_signature_follows_the_mode():
    tts = admission.input_signature(admission.apply_voice_mode(_req()))
    none = admission.input_signature(admission.apply_voice_mode(_req(voice_mode="none")))
    assert tts != none


def test_a_blank_voice_is_asked_for_instead_of_read_by_the_chinese_default():
    for blank in ("", "  ", None):
        problems = admission.check(_req(voice_name=blank), "vi").problems
        assert [p.message for p in problems if p.field == "voice_name"] == ["Chọn giọng đọc."]
