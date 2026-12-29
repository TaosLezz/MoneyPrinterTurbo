"""Narration preview re-used by the video run: same rule as the old page, subtitle timing kept, no real TTS call."""

import json
import math
from datetime import timedelta

import pytest
from edge_tts import SubMaker
from edge_tts.submaker import Subtitle

from app.studio.classic import narration
from app.studio.classic.narration_worker import cues_to_json
from app.utils import utils

VOICE = "zh-CN-XiaoxiaoNeural-Female"
SCRIPT = "  Xin chào các bạn.\nHôm nay là một ngày đẹp.  "


@pytest.fixture
def cache(tmp_path, monkeypatch):
    monkeypatch.setattr(narration, "storage_root", lambda: tmp_path)
    monkeypatch.setattr(utils, "task_dir", lambda sub_dir="": str(tmp_path / "tasks" / sub_dir))
    return tmp_path


def _write_preview(text, *, sample=False, volume=1.0, rate=1.0, cues=None, duration=3.5):
    # The worker fingerprints the stripped script, exactly as the run looks it up.
    fp = narration.fingerprint(text=text.strip(), voice_name=VOICE, voice_rate=rate, voice_volume=volume)
    audio, meta = narration._cache_paths(fp)
    audio.parent.mkdir(parents=True, exist_ok=True)
    audio.write_bytes(b"ID3fake-mp3-bytes")
    if cues is None:
        cues = [{"start_us": 0, "end_us": 1_500_000, "content": "Xin chào các bạn."},
                {"start_us": 1_500_000, "end_us": 3_500_000, "content": "Hôm nay là một ngày đẹp."}]
    meta.write_text(json.dumps({"duration": duration, "voice_volume": volume, "voice_rate": rate,
                                "sample": sample, "cues": cues}, ensure_ascii=False), encoding="utf-8")
    return fp


def test_cues_survive_the_round_trip_the_video_run_reads():
    sub = SubMaker()
    sub.cues = [Subtitle(index=1, start=timedelta(seconds=0.25), end=timedelta(seconds=1.5), content="Một"),
                Subtitle(index=2, start=timedelta(seconds=1.5), end=timedelta(seconds=3), content="Hai")]
    rebuilt = narration.sub_maker_from_cues(json.loads(json.dumps(cues_to_json(sub))))
    assert [c.content for c in rebuilt.cues] == ["Một", "Hai"]
    assert rebuilt.cues[0].start == timedelta(seconds=0.25)
    assert rebuilt.cues[1].end == timedelta(seconds=3)
    assert rebuilt.get_srt().count("-->") == 2


def test_full_preview_is_staged_into_the_task_folder(cache):
    _write_preview(SCRIPT)
    staged = narration.stage_for_task("t1", SCRIPT, VOICE, 1.0, 1.0)
    assert staged["script"] == SCRIPT.strip()
    assert staged["duration"] == 3.5
    assert staged["audio_file"].startswith(str(cache / "tasks" / "t1"))
    assert open(staged["audio_file"], "rb").read() == b"ID3fake-mp3-bytes"
    assert len(staged["sub_maker"].cues) == 2


def test_task_module_accepts_the_staged_preview(cache):
    from app.services import task

    _write_preview(SCRIPT)
    staged = narration.stage_for_task("t2", SCRIPT, VOICE, 1.0, 1.0)
    params = type("P", (), {"voice_name": VOICE, "voice_rate": 1.0, "voice_volume": 1.0})()
    resolved = task._resolve_reusable_voice_preview("t2", params, SCRIPT, staged)
    assert resolved is not None
    preview_file, seconds, sub_maker = resolved
    assert preview_file == staged["audio_file"] and seconds == 4 and len(sub_maker.cues) == 2


@pytest.mark.parametrize("kwargs", [
    {"sample": True},                 # a sample is never re-used
    {"volume": 1.5},                  # the run applies the volume itself
])
def test_refused_when_not_a_full_preview_at_volume_one(cache, kwargs):
    _write_preview(SCRIPT, **kwargs)
    volume = kwargs.get("volume", 1.0)
    assert narration.stage_for_task("t3", SCRIPT, VOICE, 1.0, volume) is None


def test_refused_without_cues_or_for_another_script_or_rate(cache):
    _write_preview(SCRIPT, cues=[])
    assert narration.stage_for_task("t4", SCRIPT, VOICE, 1.0, 1.0) is None
    _write_preview(SCRIPT)
    assert narration.stage_for_task("t4", SCRIPT + " Thêm câu.", VOICE, 1.0, 1.0) is None
    assert narration.stage_for_task("t4", SCRIPT, VOICE, 1.2, 1.0) is None
    assert narration.stage_for_task("t4", "", VOICE, 1.0, 1.0) is None


def test_full_text_is_sent_unchanged_except_stripping(cache, monkeypatch):
    seen = {}

    def fake_start(engine, label, argv, **kwargs):
        seen["stdin"] = json.loads(kwargs["stdin"])
        return cache / "job"

    monkeypatch.setattr(narration.background, "start", fake_start)
    monkeypatch.setattr(narration, "_voice_ready", lambda voice: (True, ""))
    monkeypatch.setattr(narration, "required_consents", lambda voice, *a, **k: [])
    monkeypatch.setattr(narration, "_state_of", lambda folder: "queued")
    monkeypatch.setattr(narration, "_active_run", lambda fp: None)
    narration.start(narration.NarrationIn(text=SCRIPT, sample=False, voice_name=VOICE))
    assert seen["stdin"]["text"] == SCRIPT.strip()
    assert seen["stdin"]["sample"] is False
    assert math.isclose(seen["stdin"]["voice_volume"], 1.0)
