"""Narration preview of the classic page: sample text, fingerprint, consent, cache, job, worker. Offline.

No TTS provider is called: the worker tests replace voice.tts with a local stand-in, the job tests run a fake
script through the real background runner.
"""

import json
import sys
import time
import wave
from pathlib import Path

import pytest

from app.config import config
from app.studio.classic import narration, narration_worker

VOICE = "vi-VN-HoaiMyNeural-Female"


@pytest.fixture
def cache(tmp_path, monkeypatch):
    folder = tmp_path / "classic-narration"
    monkeypatch.setattr(narration, "cache_dir", lambda: folder)
    folder.mkdir(parents=True, exist_ok=True)
    return folder


@pytest.fixture
def jobs(tmp_path, monkeypatch):
    monkeypatch.setenv("MPT_STUDIO_JOBS", str(tmp_path / "jobs"))
    return tmp_path / "jobs"


def _fake_tts_ready(monkeypatch):
    monkeypatch.setattr(narration, "_voice_ready", lambda voice: (True, ""))


# ---- sample text -------------------------------------------------------------------------------

def test_sample_keeps_short_text_whole():
    assert narration.sample_text("Xin chào. Đây là thử nghiệm.") == "Xin chào. Đây là thử nghiệm."


def test_sample_takes_first_sentences_within_the_limit():
    text = " ".join(f"Câu số {i} dài vừa phải để kiểm tra." for i in range(40))
    sample = narration.sample_text(text)
    assert sample.startswith("Câu số 0 ")
    assert len(sample) <= narration.SAMPLE_MAX_CHARS
    assert sample.endswith("kiểm tra.")


def test_sample_cuts_one_long_sentence_at_a_word():
    text = "từ " * 200
    sample = narration.sample_text(text)
    assert len(sample) <= narration.SAMPLE_MAX_CHARS
    assert sample == sample.strip() and not sample.endswith(" ")


def test_sample_of_empty_text_is_empty():
    assert narration.sample_text("   \n ") == ""


# ---- fingerprint -------------------------------------------------------------------------------

def test_fingerprint_changes_with_every_audible_input():
    base = dict(text="Xin chào", voice_name=VOICE, voice_rate=1.0, voice_volume=1.0)
    fp = narration.fingerprint(**base)
    assert fp == narration.fingerprint(**base)
    for key, value in [("text", "Tạm biệt"), ("voice_name", "vi-VN-NamMinhNeural-Male"),
                       ("voice_rate", 1.2), ("voice_volume", 0.8)]:
        assert narration.fingerprint(**{**base, key: value}) != fp, key


def test_fingerprint_and_signature_never_hold_a_secret(monkeypatch):
    secret = "sk-SECRET-VALUE-for-narration-test"
    monkeypatch.setitem(config.elevenlabs, "api_key", secret)
    fp = narration.fingerprint(text="x", voice_name="elevenlabs:demo", voice_rate=1.0, voice_volume=1.0)
    signature = json.dumps(narration.provider_signature("elevenlabs:demo"))
    assert secret not in signature
    assert secret not in fp
    assert len(fp) == 64


# ---- start: validation, consent, readiness, cache ------------------------------------------------

def test_empty_text_is_refused(cache, monkeypatch):
    _fake_tts_ready(monkeypatch)
    with pytest.raises(narration.errors.StudioError) as caught:
        narration.start(narration.NarrationIn(text="  ", voice_name=VOICE))
    assert caught.value.status == 422


def test_paid_voice_needs_its_consent(cache, monkeypatch):
    _fake_tts_ready(monkeypatch)
    monkeypatch.setattr(narration, "required_consents", lambda voice, *a, **k: [
        narration.ConsentNeeded(flag="useapi_voice", label="x", cost="y", signature="a" * 64)])
    with pytest.raises(narration.errors.StudioError) as caught:
        narration.start(narration.NarrationIn(text="Xin chào", voice_name=VOICE))
    assert caught.value.status == 402
    assert caught.value.code == "consent_required"


def test_paid_voice_consent_must_carry_the_signature_of_these_inputs(cache, jobs, monkeypatch):
    _fake_tts_ready(monkeypatch)
    monkeypatch.setattr(narration, "_voice_ready", lambda voice: (True, ""))
    from app.services import useapi_audio_billing

    monkeypatch.setattr(useapi_audio_billing, "voice_requires_confirmation", lambda voice: True)
    text = "Xin chào các bạn"
    fresh = narration.consents_for(narration.NarrationIn(text=text, sample=False, voice_name=VOICE))
    assert fresh and len(fresh[0].signature) == 64
    right = narration.NarrationConsentIn(id="useapi_voice", signature=fresh[0].signature)
    wrong = narration.NarrationConsentIn(id="useapi_voice", signature="0" * 64)
    with pytest.raises(narration.errors.StudioError) as stale:
        narration.start(narration.NarrationIn(text=text, sample=False, voice_name=VOICE, consents=[wrong]))
    assert stale.value.status == 402 and stale.value.code == "consent_stale"
    # Another text is another charge: the consent of this text does not carry over.
    other = narration.consents_for(narration.NarrationIn(text=text + " thêm", sample=False, voice_name=VOICE))
    assert other[0].signature != fresh[0].signature
    with pytest.raises(narration.errors.StudioError) as moved:
        narration.start(narration.NarrationIn(text=text + " thêm", sample=False, voice_name=VOICE, consents=[right]))
    assert moved.value.code == "consent_stale"


def test_not_ready_voice_is_refused_with_a_reason(cache, monkeypatch):
    monkeypatch.setattr(narration, "_voice_ready", lambda voice: (False, "Thiếu khóa API"))
    with pytest.raises(narration.errors.StudioError) as caught:
        narration.start(narration.NarrationIn(text="Xin chào", voice_name=VOICE))
    assert caught.value.status == 409
    assert "Thiếu khóa API" in caught.value.message


def test_cached_audio_is_returned_without_a_job(cache, jobs, monkeypatch):
    _fake_tts_ready(monkeypatch)
    fp = narration.fingerprint(text="Xin chào.", voice_name=VOICE, voice_rate=1.0, voice_volume=1.0)
    (cache / f"{fp}.mp3").write_bytes(b"ID3fake")
    (cache / f"{fp}.json").write_text(json.dumps({"duration": 1.5}), encoding="utf-8")
    out = narration.start(narration.NarrationIn(text="Xin chào.", voice_name=VOICE, sample=False))
    assert out.state == "done" and out.cached is True
    assert out.media_url == f"/api/v1/studio/media/classic-narration/{fp}.mp3"
    assert out.duration == 1.5
    assert not (jobs / "narration").exists()  # no run was started


def test_cache_needs_both_files(cache):
    (cache / "abc.mp3").write_bytes(b"x")
    assert narration.cached("abc") is None


# ---- the job, through the real background runner with a fake worker --------------------------------

FAKE_WORKER = r'''
import json, sys, pathlib
args = sys.argv[1:]
out = pathlib.Path(args[args.index("--out") + 1])
meta = pathlib.Path(args[args.index("--meta") + 1])
request = json.loads(sys.stdin.read())
out.write_bytes(b"ID3" + request["text"].encode("utf-8")[:20])
meta.write_text(json.dumps({"duration": 2.0, "voice_volume": request["voice_volume"]}), encoding="utf-8")
'''


def _wait_done(job_id, timeout=30):
    deadline = time.time() + timeout
    while time.time() < deadline:
        out = narration.status(job_id)
        if out.state in {"done", "failed", "cancelled", "interrupted"}:
            return out
        time.sleep(0.2)
    raise AssertionError("narration job did not finish")


def test_job_runs_and_its_audio_is_cached_and_served(cache, jobs, monkeypatch, tmp_path):
    _fake_tts_ready(monkeypatch)
    script = tmp_path / "fake_worker.py"
    script.write_text(FAKE_WORKER, encoding="utf-8")
    monkeypatch.setattr(narration, "_argv", lambda out, meta: [sys.executable, str(script), "--out", str(out),
                                                              "--meta", str(meta)])
    body = narration.NarrationIn(text="Xin chào. Đây là bản nghe thử.", voice_name=VOICE)
    started = narration.start(body)
    assert started.state in {"queued", "running"} and started.id
    assert started.cancelable is True

    again = narration.start(body)  # a double click joins the same run
    assert again.id == started.id

    finished = _wait_done(started.id)
    assert finished.state == "done"
    assert finished.media_url.startswith("/api/v1/studio/media/classic-narration/")
    assert finished.duration == 2.0
    assert (cache / f"{finished.fingerprint}.mp3").is_file()

    cached_now = narration.start(body)
    assert cached_now.cached is True and cached_now.state == "done"


def test_job_cancel_stops_a_running_preview(cache, jobs, monkeypatch, tmp_path):
    _fake_tts_ready(monkeypatch)
    slow = tmp_path / "slow_worker.py"
    slow.write_text("import time\ntime.sleep(60)\n", encoding="utf-8")
    monkeypatch.setattr(narration, "_argv", lambda out, meta: [sys.executable, str(slow)])
    started = narration.start(narration.NarrationIn(text="Xin chào", voice_name=VOICE))
    time.sleep(0.5)
    out = narration.cancel(started.id)
    assert out.state in {"cancelled", "running", "queued"}
    deadline = time.time() + 30
    while time.time() < deadline and narration.status(started.id).state in {"queued", "running"}:
        time.sleep(0.2)
    final = narration.status(started.id)
    assert final.state == "cancelled"
    assert final.media_url == ""


def test_unknown_or_malformed_job_id_is_404(jobs):
    for job_id in ("../../etc/passwd", "20990101-000000-deadbeef", "x"):
        with pytest.raises(narration.errors.StudioError) as caught:
            narration.status(job_id)
        assert caught.value.status == 404


# ---- routes ------------------------------------------------------------------------------------

def test_routes_validate_and_answer(client, cache, jobs, monkeypatch):
    _fake_tts_ready(monkeypatch)
    empty = client.post("/api/v1/studio/classic/narration", json={"text": "", "voice_name": VOICE})
    assert empty.status_code == 422
    missing = client.get("/api/v1/studio/classic/narration/20990101-000000-deadbeef")
    assert missing.status_code == 404
    bad_rate = client.post("/api/v1/studio/classic/narration",
                           json={"text": "Xin chào", "voice_name": VOICE, "voice_rate": 9})
    assert bad_rate.status_code == 422


# ---- the worker: one TTS call, the same loudness as the video -------------------------------------

def _wav(path: Path, seconds=0.2, rate=8000, amplitude=0x2000):
    import array

    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(array.array("h", [amplitude] * int(rate * seconds)).tobytes())


def _run_worker(monkeypatch, tmp_path, volume, calls):
    from app.services import voice

    def fake_tts(**kwargs):
        calls.append(kwargs)
        _wav(Path(kwargs["voice_file"]))
        return object()

    monkeypatch.setattr(voice, "tts", fake_tts)
    monkeypatch.setattr(voice, "get_audio_duration", lambda path: 0.2)
    monkeypatch.setattr(narration_worker.sys, "stdin", __import__("io").StringIO(json.dumps({
        "text": "Xin chào", "voice_name": VOICE, "voice_rate": 1.0, "voice_volume": volume})))
    out = tmp_path / "out.wav"
    meta = tmp_path / "out.json"
    code = narration_worker.main(["--out", str(out), "--meta", str(meta)])
    return code, out, meta


def test_worker_calls_tts_without_volume_like_the_video(monkeypatch, tmp_path):
    calls = []
    code, out, meta = _run_worker(monkeypatch, tmp_path, 1.0, calls)
    assert code == 0 and out.is_file()
    assert "voice_volume" not in calls[0]
    assert json.loads(meta.read_text(encoding="utf-8"))["duration"] == 0.2


def test_worker_applies_the_video_volume_to_the_audio(tmp_path):
    import array

    source = tmp_path / "raw.wav"
    _wav(source, seconds=0.2)
    target = tmp_path / "loud.wav"
    narration_worker._apply_volume(source, target, 2.0)

    def peak(path):
        with wave.open(str(path), "rb") as handle:
            samples = array.array("h", handle.readframes(handle.getnframes()))
        return max(abs(value) for value in samples)

    # The gain of 2 reaches the output (MultiplyVolume, as in the video). The encoder resamples and rounds,
    # so the measured peak is only approximately doubled: 1.3x is the floor this test accepts.
    assert peak(target) >= 1.3 * peak(source)


def test_worker_reports_a_voice_without_audio(monkeypatch, tmp_path):
    from app.services import voice

    monkeypatch.setattr(voice, "tts", lambda **kwargs: None)
    monkeypatch.setattr(narration_worker.sys, "stdin", __import__("io").StringIO(json.dumps({
        "text": "Xin chào", "voice_name": VOICE, "voice_rate": 1.0, "voice_volume": 1.0})))
    code = narration_worker.main(["--out", str(tmp_path / "a.mp3"), "--meta", str(tmp_path / "a.json")])
    assert code == 2
    assert not (tmp_path / "a.mp3").exists()


def test_worker_refuses_a_bad_request(monkeypatch, tmp_path):
    monkeypatch.setattr(narration_worker.sys, "stdin", __import__("io").StringIO("{}"))
    assert narration_worker.main(["--out", str(tmp_path / "a.mp3"), "--meta", str(tmp_path / "a.json")]) == 3
