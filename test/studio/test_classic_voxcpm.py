"""VoxCPM inputs of the classic page: uploads checked, run copies removed on failure, prompt transcript on this
machine. Fakes only: no VoxCPM call, no whisper model, no FFmpeg."""

from pathlib import Path

import pytest

from app.services import subtitle
from app.studio import errors
from app.studio.classic import admission, consent_record, generation, voxcpm_inputs
from app.studio.classic.models import ClassicVideoRequest
from app.utils import utils

UP = "a" * 32


def _req(**kw):
    base = {"video_subject": "x", "video_source": "pexels", "voice_name": "voxcpm:alice"}
    base.update(kw)
    return ClassicVideoRequest(**base)


def test_effective_prompt_follows_the_old_rule():
    ref, prm = b"REF", b"PRM"
    assert voxcpm_inputs.effective_prompt(False, True, ref, prm) is None
    assert voxcpm_inputs.effective_prompt(True, False, ref, prm) == ref
    assert voxcpm_inputs.effective_prompt(True, True, ref, prm) == prm


def test_high_fidelity_needs_reference_and_transcript(monkeypatch):
    monkeypatch.setattr(admission, "qualified_provider_id", lambda v: "voxcpm")
    result = admission.check(_req(voxcpm_high_fidelity=True), "vi")
    fields = {p.field for p in result.problems}
    assert {"voxcpm_reference_upload", "voxcpm_prompt_text"} <= fields


def test_reference_upload_of_the_wrong_type_is_refused(monkeypatch, tmp_path):
    f = tmp_path / "clip.mp4"
    f.write_bytes(b"x")
    monkeypatch.setattr(voxcpm_inputs, "resolve_upload", lambda up, purpose: f)
    monkeypatch.setattr(admission, "_upload_problem", lambda *a, **k: None)
    with pytest.raises(errors.StudioError) as exc:
        voxcpm_inputs.upload_path(UP)
    assert exc.value.code == "voxcpm_type"


def test_run_copy_is_tracked_and_removed_on_failure(monkeypatch, tmp_path):
    monkeypatch.setattr(utils, "task_dir", lambda sub_dir="": str(tmp_path / "tasks" / sub_dir))
    monkeypatch.setattr(voxcpm_inputs, "normalised_bytes", lambda up: b"RIFFwav")
    monkeypatch.setattr(consent_record, "record_path", lambda: tmp_path / "rec" / "c.json")
    run = generation.StagedRun("tvoxcpm0001")
    copies = []
    with pytest.raises(RuntimeError):
        with run:
            data = voxcpm_inputs.stage_into_run(run, "tvoxcpm0001", UP, "reference")
            copies = list((tmp_path / "tasks" / "tvoxcpm0001").glob("voxcpm-reference-*.wav"))
            assert data == b"RIFFwav" and len(copies) == 1
            raise RuntimeError("submission failed")
    assert copies and not copies[0].exists()


def test_generate_hands_the_voxcpm_bytes_to_the_queue(monkeypatch, tmp_path):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from app.controllers import studio
    from app.services import webui_task

    monkeypatch.setenv("MPT_HOME", str(tmp_path / "home"))
    monkeypatch.setattr(consent_record, "record_path", lambda: tmp_path / "rec" / "c.json")
    monkeypatch.setattr(utils, "task_dir", lambda sub_dir="": str(tmp_path / "tasks" / sub_dir))
    monkeypatch.setattr(voxcpm_inputs, "normalised_bytes", lambda up: b"WAVREF")
    sent = {}

    def fake_submit(**kw):
        sent.update(kw)
        return kw["task_id"]

    monkeypatch.setattr(webui_task, "submit_generation", fake_submit)
    monkeypatch.setattr(webui_task, "is_generation_active", lambda t: True)
    monkeypatch.setattr(admission, "worker_charge_kwargs", lambda p: {})
    monkeypatch.setattr(generation, "stage_uploads", lambda run, t, p: None)
    monkeypatch.setattr(admission, "qualified_provider_id", lambda v: "voxcpm")
    from app.controllers.studio import classic as classic_controller

    monkeypatch.setattr(classic_controller, "qualified_provider_id", lambda v: "voxcpm")
    monkeypatch.setattr(admission, "_tts_ready", lambda spec, t: (True, ""))
    monkeypatch.setattr(admission, "_material_ready", lambda t: {"pexels": (True, "")})
    monkeypatch.setattr(admission, "charge_settings", lambda: {})
    monkeypatch.setattr(admission, "_upload_problem", lambda *a, **k: None)
    monkeypatch.setattr(voxcpm_inputs, "upload_path", lambda up: Path("reference.wav"))
    body_req = _req(voxcpm_reference_upload=UP)
    result = admission.check(body_req, "vi")
    app = FastAPI()
    app.add_exception_handler(errors.StudioError, studio.error_response)
    app.include_router(studio.build())
    client = TestClient(app, base_url="http://127.0.0.1")
    monkeypatch.setattr(admission, "check", lambda *a, **k: result)
    r = client.post("/api/v1/studio/classic/generate",
                    json={"params": body_req.model_dump(mode="json"), "signature": result.signature, "consents": []})
    assert r.status_code == 200, r.text
    assert sent["voxcpm_reference_audio"] == b"WAVREF"
    assert sent["voxcpm_prompt_audio"] is None  # no high fidelity: no prompt audio is sent
    assert sent["voxcpm_prompt_text"] == ""


def test_transcript_uses_only_this_machines_recogniser(monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from app.controllers import studio

    seen = {}
    monkeypatch.setattr(voxcpm_inputs, "normalised_bytes", lambda up: b"WAV")
    monkeypatch.setattr(subtitle, "transcribe_audio_bytes", lambda audio: seen.setdefault("a", audio) and "xin chào")
    app = FastAPI()
    app.include_router(studio.build())
    client = TestClient(app, base_url="http://127.0.0.1")
    r = client.post("/api/v1/studio/classic/voxcpm/transcript", json={"upload_id": UP})
    assert r.status_code == 200 and r.json() == {"text": "xin chào"} and seen["a"] == b"WAV"
