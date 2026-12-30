"""Classic /generate with uploads: staging, rollback, duplicates, consents. Offline: fake queue, fake validators."""

import json
import os
import subprocess
import uuid
from pathlib import Path

import pytest

from app.services import bgm as bgm_service
from app.services import material_upload as material_upload_service
from app.services import useapi_audio_billing, webui_task
from app.studio import uploads
from app.studio.classic import admission
from app.utils import utils

REAL_SAVE_MATERIAL = material_upload_service.save_material_upload  # the fixture below replaces both
REAL_SAVE_BGM = bgm_service.save_bgm_upload


class Queue:
    """Stands in for the task queue: records each submission, keeps its ids active."""

    def __init__(self):
        self.calls = []
        self.active = set()
        self.raise_with = None
        self.joined_to = None

    def submit_generation(self, task_id, params, capture_logs=True, **kwargs):
        self.calls.append({"task_id": task_id, "params": params, **kwargs})
        if self.raise_with is not None:
            raise self.raise_with
        if self.joined_to is not None:
            return self.joined_to
        self.active.add(task_id)
        return task_id

    def is_generation_active(self, task_id):
        return task_id in self.active


@pytest.fixture(autouse=True)
def _consent_record_in_tmp(tmp_path, monkeypatch):
    """Bought runs are recorded per test folder, never in the real studio storage."""
    from app.studio.classic import consent_record

    monkeypatch.setattr(consent_record, "record_path", lambda: tmp_path / "consent-record" / "classic-consents.json")
    consent_record.reset_cache()
    yield
    consent_record.reset_cache()


@pytest.fixture
def env(tmp_path, monkeypatch):
    storage = tmp_path / "storage"
    storage.mkdir()
    def storage_dir(sub="", create=False):
        folder = storage / sub if sub else storage
        if create:
            folder.mkdir(parents=True, exist_ok=True)
        return str(folder)

    monkeypatch.setattr(utils, "storage_dir", storage_dir)
    monkeypatch.setattr(uploads, "upload_root", lambda: Path(_ensure(tmp_path / "uploads")))
    monkeypatch.setattr(bgm_service, "uploaded_bgm_dir", lambda create=True: _ensure(storage / "bgm"))
    monkeypatch.setattr(bgm_service, "validate_bgm_upload", lambda name, source: None)
    monkeypatch.setattr(admission, "_tts_ready", lambda spec, t: (True, ""))  # keys are not part of these tests

    def save_bgm(name, source):
        target = Path(_ensure(storage / "bgm")) / f"bgm-{uuid.uuid4().hex}.mp3"
        target.write_bytes(source.read())
        return target.name

    def save_material(name, source):
        stored = f"{uuid.uuid4().hex}.mp4"
        (Path(_ensure(storage / "local_videos")) / stored).write_bytes(source.read())
        return stored

    monkeypatch.setattr(bgm_service, "save_bgm_upload", save_bgm)
    monkeypatch.setattr(material_upload_service, "save_material_upload", save_material)
    queue = Queue()
    monkeypatch.setattr(webui_task, "submit_generation", queue.submit_generation)
    monkeypatch.setattr(webui_task, "is_generation_active", queue.is_generation_active)
    admission._active.clear()
    yield {"storage": storage, "queue": queue, "uploads": tmp_path / "uploads"}
    admission._active.clear()


def _ensure(folder: Path) -> str:
    folder.mkdir(parents=True, exist_ok=True)
    return str(folder)


def make_upload(env, purpose, name, data=b"x" * 64):
    upload_id = uuid.uuid4().hex
    ext = os.path.splitext(name)[1].lower()
    root = Path(uploads.upload_root())
    (root / f"{upload_id}{ext}").write_bytes(data)
    record = {"id": upload_id, "purpose": purpose, "ext": ext, "name": name}
    (root / f"{upload_id}.json").write_text(json.dumps(record), encoding="utf-8")
    return upload_id


def _body(**extra):
    base = {"video_subject": "Đại dương", "video_source": "local", "voice_name": "vi-VN-HoaiMyNeural-Female"}
    base.update(extra)
    return base


def _generate(client, body_params, consents=(), signature=None):
    check = client.post("/api/v1/studio/classic/check", json=body_params).json()
    payload = {
        "params": body_params,
        "signature": signature or check["signature"],
        "consents": list(consents),
    }
    return client.post("/api/v1/studio/classic/generate", json=payload)


def _task_dirs(env):
    tasks = env["storage"] / "tasks"
    return sorted(p.name for p in tasks.iterdir()) if tasks.exists() else []


def _files(env):
    return sorted(str(p.relative_to(env["storage"])) for p in env["storage"].rglob("*") if p.is_file())


# --- consents -------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("voice", ["useapi-vids:alice", "useapi-minimax:bob", "useapi-mureka:carl"])
def test_paid_useapi_voice_needs_its_named_consent(client, env, monkeypatch, voice):
    monkeypatch.setattr(useapi_audio_billing, "charge_signature", lambda params, settings=None: "sig-voice")
    refused = _generate(client, _body(voice_name=voice))
    assert refused.status_code == 402
    assert env["queue"].calls == []
    accepted = _generate(client, _body(voice_name=voice), consents=["useapi_voice"])
    assert accepted.status_code == 200, accepted.text
    assert env["queue"].calls[0]["useapi_audio_charge_signature"] == "sig-voice"


def test_free_kling_voice_asks_no_consent(client, env, monkeypatch):
    monkeypatch.setattr(useapi_audio_billing, "charge_signature", lambda params, settings=None: "sig")
    response = _generate(client, _body(voice_name="useapi-kling:anna"))
    assert response.status_code == 200, response.text
    assert "useapi_audio_charge_signature" not in env["queue"].calls[0]


def test_paid_useapi_music_needs_consent_and_gets_signature(client, env, monkeypatch):
    monkeypatch.setattr(useapi_audio_billing, "music_requires_confirmation", lambda settings=None: True)
    monkeypatch.setattr(useapi_audio_billing, "charge_signature", lambda params, settings=None: "sig-music")
    body = _body(bgm_type="useapi", video_music_prompt="nhạc biển")
    assert _generate(client, body).status_code == 402
    assert _generate(client, body, consents=["useapi_music"]).status_code == 200
    assert env["queue"].calls[-1]["useapi_audio_charge_signature"] == "sig-music"


def test_changed_inputs_with_old_signature_are_refused(client, env):
    first = client.post("/api/v1/studio/classic/check", json=_body()).json()
    response = _generate(client, _body(video_subject="Chủ đề khác"), signature=first["signature"])
    assert response.status_code == 402
    assert env["queue"].calls == []


# --- uploads end to end ---------------------------------------------------------------------------------------

def test_uploads_are_staged_into_the_run_and_the_request_is_untouched(client, env):
    voice = make_upload(env, "voiceover", "loi-doc.mp3")
    bgm = make_upload(env, "bgm", "nhac.mp3")
    clip = make_upload(env, "material", "clip.mp4", b"clip-bytes")
    body = _body(custom_audio_file=voice, bgm_type="custom", bgm_file=bgm,
                 video_materials=[{"provider": "upload", "url": clip}], video_source="local")
    response = _generate(client, body)
    assert response.status_code == 200, response.text
    call = env["queue"].calls[0]
    params = call["params"]
    task_dir = env["storage"] / "tasks" / call["task_id"]
    assert Path(params.custom_audio_file).parent == task_dir
    assert params.bgm_file and not os.path.isabs(params.bgm_file)
    assert Path(params.video_materials[0].url).is_file()
    assert call["uploaded_audio_digests"] and set(call["uploaded_audio_digests"]) == {"custom_audio_file", "bgm_file"}
    # the upload ids are the person's files: they stay after a successful run
    assert (Path(uploads.upload_root()) / f"{voice}.mp3").is_file()


def test_failed_queue_rolls_back_staged_files_and_keeps_uploads(client, env):
    voice = make_upload(env, "voiceover", "loi-doc.mp3")
    clip = make_upload(env, "material", "clip.mp4", b"clip-bytes")
    before = _files(env)
    env["queue"].raise_with = RuntimeError("queue down")
    body = _body(custom_audio_file=voice, video_materials=[{"provider": "upload", "url": clip}])
    response = _generate(client, body)
    assert response.status_code == 500
    assert _files(env) == before  # nothing new left behind, nothing of the person deleted
    assert _task_dirs(env) == []
    assert admission._active == {}


def test_crash_between_staging_and_submission_leaves_nothing(client, env, monkeypatch):
    clip = make_upload(env, "material", "clip.mp4", b"clip-bytes")
    before = _files(env)

    def crash(*args, **kwargs):
        raise KeyboardInterrupt  # a crash in the middle: not a normal error

    monkeypatch.setattr(webui_task, "submit_generation", crash)
    with pytest.raises(KeyboardInterrupt):
        _generate(client, _body(video_materials=[{"provider": "upload", "url": clip}]))
    assert _files(env) == before
    assert admission._active == {}


def test_crash_in_the_middle_of_staging_rolls_back_the_first_file(client, env, monkeypatch):
    first = make_upload(env, "material", "a.mp4", b"aaa")
    second = make_upload(env, "material", "b.mp4", b"bbb")
    before = _files(env)
    calls = {"n": 0}
    real = material_upload_service.save_material_upload

    def flaky(name, source):
        calls["n"] += 1
        if calls["n"] == 2:
            raise KeyboardInterrupt
        return real(name, source)

    monkeypatch.setattr(material_upload_service, "save_material_upload", flaky)
    with pytest.raises(KeyboardInterrupt):
        _generate(client, _body(video_materials=[{"provider": "upload", "url": first},
                                                 {"provider": "upload", "url": second}]))
    assert _files(env) == before
    assert env["queue"].calls == []


def test_rejected_upload_is_a_vietnamese_error_and_leaves_nothing(client, env, monkeypatch):
    clip = make_upload(env, "material", "clip.mp4", b"clip-bytes")
    before = _files(env)

    def reject(name, source):
        raise material_upload_service.MaterialUploadError("bad")

    monkeypatch.setattr(material_upload_service, "save_material_upload", reject)
    response = _generate(client, _body(video_materials=[{"provider": "upload", "url": clip}]))
    assert response.status_code == 422
    assert "Tệp không hợp lệ" in response.text and "bad" not in response.text
    assert _files(env) == before


def _tiny(tmp_path, name, *source):
    """A real media file made by FFmpeg, so the engine's own checks can run on it."""
    target = tmp_path / name
    subprocess.run([utils.get_ffmpeg_binary(), "-v", "error", "-y", "-f", "lavfi", "-i", *source, str(target)], check=True)
    return target.read_bytes()


def test_real_clip_and_music_pass_the_engine_checks(client, env, monkeypatch, tmp_path):
    monkeypatch.setattr(material_upload_service, "save_material_upload", REAL_SAVE_MATERIAL)
    monkeypatch.setattr(bgm_service, "save_bgm_upload", REAL_SAVE_BGM)
    clip = make_upload(env, "material", "vàng 1.mp4",
                       _tiny(tmp_path, "clip.mp4", "color=gold:s=64x112:d=0.4:r=10", "-pix_fmt", "yuv420p"))
    music = make_upload(env, "bgm", "nhạc.mp3", _tiny(tmp_path, "music.mp3", "sine=440:d=0.4"))
    response = _generate(client, _body(video_materials=[{"provider": "upload", "url": clip}], bgm_file=music))
    assert response.status_code == 200, response.text
    params = env["queue"].calls[0]["params"]
    assert params.video_materials[0].provider == "local" and os.path.getsize(params.video_materials[0].url) > 0
    assert (env["storage"] / "bgm" / params.bgm_file).is_file()


def test_run_without_a_chosen_font_gets_one_with_vietnamese_letters(client, env):
    assert _generate(client, _body(video_script="Vẫn dự trữ vàng")).status_code == 200
    assert env["queue"].calls[0]["params"].font_name == "BeVietnamPro-Bold.ttf"


def test_broken_clip_names_the_file(client, env, monkeypatch):
    monkeypatch.setattr(material_upload_service, "save_material_upload", REAL_SAVE_MATERIAL)
    clip = make_upload(env, "material", "hỏng.mp4", b"not a video")
    response = _generate(client, _body(video_materials=[{"provider": "upload", "url": clip}]))
    assert response.status_code == 422 and "hỏng.mp4" in response.text


def test_a_check_that_could_not_run_does_not_blame_the_file(client, env, monkeypatch):
    def broken(name, source):
        raise material_upload_service.MaterialServiceError("ffmpeg missing")

    monkeypatch.setattr(material_upload_service, "save_material_upload", broken)
    clip = make_upload(env, "material", "clip.mp4", b"clip")
    response = _generate(client, _body(video_materials=[{"provider": "upload", "url": clip}]))
    assert response.status_code == 500 and "FFmpeg" in response.text and "Chọn file khác" not in response.text


# --- duplicates -----------------------------------------------------------------------------------------------

def test_double_click_joins_the_running_task(client, env):
    body = _body()
    first = _generate(client, body)
    second = _generate(client, body)
    assert first.status_code == second.status_code == 200
    assert second.json() == {"task_id": first.json()["task_id"], "rejoined": True}
    assert len(env["queue"].calls) == 1


def test_retry_after_a_lost_answer_gets_the_same_task(client, env):
    body = _body()
    first = _generate(client, body).json()
    retry = _generate(client, body).json()
    assert retry["task_id"] == first["task_id"] and retry["rejoined"] is True
    assert len(env["queue"].calls) == 1


def test_queue_that_joins_another_task_drops_our_copies(client, env):
    clip = make_upload(env, "material", "clip.mp4", b"clip-bytes")
    before = _files(env)
    env["queue"].joined_to = "someone-else-task"
    response = _generate(client, _body(video_materials=[{"provider": "upload", "url": clip}]))
    assert response.json() == {"task_id": "someone-else-task", "rejoined": True}
    assert _files(env) == before


def test_unsupported_saved_voiceover_is_rejected_before_submission(client, env):
    voice = make_upload(env, "voiceover", "speech.aac")
    response = _generate(client, _body(custom_audio_file=voice))
    assert response.status_code == 422
    assert "speech.aac" in response.json()["message"]
    assert env["queue"].calls == []
