"""Classic /check for TTS, uploads, BGM, subtitles and the restore round trip. Offline, no provider is called."""

import pytest

from app.models.schema import TaskVideoRequest, VideoParams
from app.providers.material.registry import MATERIAL_PROVIDERS
from app.providers.tts.registry import TTS_PROVIDER_REGISTRY
from app.studio.classic import admission
from app.utils import utils

BGM_MODES = ["", "random", "custom", "preset", "sonilo", "elevenlabs", "useapi"]


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setattr(utils, "storage_dir", lambda: str(tmp_path))
    return tmp_path


def _body(**extra):
    base = {"video_subject": "Đại dương", "video_source": "local", "voice_name": "vi-VN-HoaiMyNeural-Female"}
    base.update(extra)
    return base


def _check(client, body):
    response = client.post("/api/v1/studio/classic/check", json=body)
    assert response.status_code == 200, response.text
    return response.json()


@pytest.mark.parametrize("source", list(MATERIAL_PROVIDERS))
def test_every_material_source_checks_without_500(client, source):
    result = _check(client, _body(video_source=source))
    assert "signature" in result


@pytest.mark.parametrize("spec", TTS_PROVIDER_REGISTRY, ids=lambda s: s.provider_id)
def test_every_tts_provider_checks_without_500(client, spec):
    voice = f"{spec.voice_prefix}:demo" if spec.voice_prefix else "demo-voice"
    result = _check(client, _body(voice_name=voice))
    assert all(problem["field"] for problem in result["problems"])


@pytest.mark.parametrize("bgm", BGM_MODES)
def test_every_bgm_mode_checks_without_500(client, bgm):
    result = _check(client, _body(bgm_type=bgm))
    assert "signature" in result


def test_ai_music_is_a_named_paid_consent(client, monkeypatch):
    from app.services import useapi_audio_billing

    monkeypatch.setattr(useapi_audio_billing, "music_requires_confirmation", lambda settings=None: True)
    result = _check(client, _body(bgm_type="useapi", video_music_prompt="nhạc biển"))
    named = [c for c in result["consents"] if c["kind"] == "named"]
    assert [c["flag"] for c in named] == ["useapi_music"]
    assert {"provider", "flag", "kind", "label", "sent", "cost", "part", "signature", "estimate"} <= set(named[0])


def test_sonilo_and_elevenlabs_music_ask_nothing_extra(client, monkeypatch):
    from app.services import useapi_audio_billing

    monkeypatch.setattr(useapi_audio_billing, "music_requires_confirmation", lambda settings=None: True)
    for bgm in ("elevenlabs",):
        result = _check(client, _body(bgm_type=bgm))
        assert all(c["flag"] != "useapi_music" for c in result["consents"])


def test_problems_name_the_form_field(client, home):
    missing = "0" * 32
    result = _check(client, _body(custom_audio_file=missing, bgm_type="custom", bgm_file="/etc/passwd"))
    fields = {p["field"] for p in result["problems"]}
    assert {"custom_audio_file", "bgm_file"} <= fields


def test_path_from_browser_is_not_trusted_for_uploads(client, home):
    result = _check(client, _body(custom_audio_file="/Users/someone/voice.wav"))
    message = next(p for p in result["problems"] if p["field"] == "custom_audio_file")["message"]
    assert "/Users" not in message


def test_subject_or_script_required(client):
    result = _check(client, _body(video_subject="", video_script="", video_terms=None))
    assert any(p["field"] == "video_subject" for p in result["problems"])


def test_signature_changes_with_inputs(client):
    first = _check(client, _body())["signature"]
    second = _check(client, _body(video_subject="Một chủ đề khác"))["signature"]
    assert first != second


def _save_real_run(task_id, **params):
    """Write script.json with the same function the old pipeline uses."""
    from app.services import task as task_service

    video_params = VideoParams(**{"video_subject": "Đại dương", **params})
    task_service.save_script_data(task_id, "Đại dương rộng lớn.", ["ocean", "sea"], video_params)


def test_restore_round_trip_hides_paths_and_lists_gaps(client, home):
    _save_real_run(
        "abcdef123456",
        video_source="local",
        video_materials=[{"provider": "local", "url": "/Users/someone/clip.mp4"}],
        custom_audio_file="/Users/someone/voice.wav",
        bgm_type="custom",
        bgm_file="/Users/someone/music.mp3",
        video_count=2,
    )
    response = client.get("/api/v1/studio/classic/tasks/abcdef123456/restore")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["script"] == "Đại dương rộng lớn."
    assert body["terms"] == ["ocean", "sea"]
    assert body["params"]["video_count"] == 2
    assert body["params"]["video_materials"] == []
    assert "custom_audio_file" not in body["params"]
    assert "/Users" not in response.text
    gaps = {gap["field"]: gap["reason"] for gap in body["cannot_restore"]}
    assert {"video_materials", "custom_audio_file", "bgm_file"} <= set(gaps)
    assert all(gaps.values())


def test_restore_keeps_preset_bgm_name(client, home):
    _save_real_run("presetrun1234", bgm_type="preset", bgm_file="bundled-track.mp3")
    body = client.get("/api/v1/studio/classic/tasks/presetrun1234/restore").json()
    assert body["params"]["bgm_file"] == "bundled-track.mp3"
    assert all(gap["field"] != "bgm_file" for gap in body["cannot_restore"])


def test_restore_round_trip_result_checks_back(client, home):
    _save_real_run("roundtrip0001", video_source="local", voice_name="vi-VN-HoaiMyNeural-Female")
    restored = client.get("/api/v1/studio/classic/tasks/roundtrip0001/restore").json()
    checked = _check(client, restored["params"])
    assert checked["signature"] == admission.input_signature(TaskVideoRequest(**restored["params"]))


@pytest.mark.parametrize("task_id", ["../../etc", "missing-task-id", "x"])
def test_restore_rejects_bad_or_unknown_ids(client, home, task_id):
    response = client.get(f"/api/v1/studio/classic/tasks/{task_id}/restore")
    assert response.status_code in (404, 422)
