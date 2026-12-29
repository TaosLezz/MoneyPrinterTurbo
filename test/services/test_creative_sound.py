"""Sound for storyboards. Speech is faked: no test contacts a TTS service."""

import json
import threading
import types
import wave
from datetime import timedelta

import numpy as np
import pytest

from app.creative.contracts import Cue, Storyboard
from app.creative.sound import music, synth, voice
from app.creative.sound import mix as mixing
from app.creative.sound.synth import SR, rms


def shot(ident, duration, **extra):
    text = "x"
    return {
        "id": ident, "duration": duration, "purpose": text, "visual": text, "subject": text,
        "environment": text, "composition": text, "action": text, "lighting": text, "color": text,
        "camera": {"size": "wide", "reason": text}, "method": "blender", "kit": "globe", **extra,
    }


def board(*shots, **extra):
    return Storyboard.model_validate(
        {"id": "b", "title": "t", "language": "vi", "format": "what_if", "shots": list(shots), **extra})


@pytest.fixture
def speech(monkeypatch, tmp_path):
    """0.3 s of silence, then 0.25 s of tone per word, then 0.5 s of silence."""
    calls = []

    def tts(text, name, rate, target):
        calls.append(text)
        words = [w.strip(".,?!\"") for w in text.split()]
        tone = 0.3 * np.sin(2 * np.pi * 220 * synth.clock(round(0.25 * len(words) * SR)))
        voice.write_wav(tmp_path / f"raw-{threading.get_ident()}.wav", np.r_[np.zeros(round(0.3 * SR)), tone, np.zeros(SR // 2)])
        with open(target, "wb") as f:
            f.write((tmp_path / f"raw-{threading.get_ident()}.wav").read_bytes())
        return types.SimpleNamespace(cues=[
            types.SimpleNamespace(content=w, start=timedelta(seconds=0.3 + 0.25 * i),
                                  end=timedelta(seconds=0.55 + 0.25 * i))
            for i, w in enumerate(words)])

    monkeypatch.setattr(voice, "HOME", tmp_path / "home")
    monkeypatch.setattr(voice.tts_service, "tts", tts)
    monkeypatch.setattr(voice.time, "sleep", lambda _: None)
    return calls


def read(path):
    with wave.open(str(path), "rb") as f:
        assert (f.getframerate(), f.getnchannels(), f.getsampwidth()) == (SR, 2, 2)
        return np.frombuffer(f.readframes(f.getnframes()), "<i2").reshape(-1, 2) / 32768


@pytest.mark.parametrize("name", synth.SOUNDS)
def test_every_sound_is_audible_finite_and_repeatable(name):
    seconds = 3 if synth.SOUNDS[name].ambient else None
    x = synth.render(name, seconds, 7)
    assert np.isfinite(x).all() and 0.001 < np.abs(x).max() < 1
    assert np.array_equal(x, synth.render(name, seconds, 7))
    assert not np.array_equal(x, synth.render(name, seconds, 8))


@pytest.mark.parametrize("mood", music.MOODS)
@pytest.mark.parametrize("seconds", [5, 23.7])
def test_music_fills_the_requested_length(mood, seconds):
    n = round(seconds * SR)
    x = music.render(mood, n, 3)
    assert x.shape == (n, 2) and np.isfinite(x).all() and np.abs(x).max() < 1
    assert np.array_equal(x, music.render(mood, n, 3))
    assert not np.array_equal(x, music.render(mood, n, 4))
    assert rms(x[-SR // 50 :]) < 0.1 * rms(x)


def seam(x):
    """Jump across the loop point compared with ordinary movement in the sound."""
    inside = np.abs(np.diff(x, axis=0)).max()
    return np.abs(x[0] - x[-1]).max() / inside


@pytest.mark.parametrize("mood", music.MOODS)
def test_looping_music_has_no_click_or_gap(mood):
    x = music.render(mood, 16 * SR, 5, loop=True)
    assert seam(x) <= 1
    edge = SR // 2
    assert rms(np.r_[x[-edge:], x[:edge]]) > 0.35 * rms(x)


@pytest.mark.parametrize("name", [k for k, s in synth.SOUNDS.items() if s.ambient and k != "water_drain"])
def test_seamless_ambience_has_no_click(name):
    assert seam(synth.render(name, 6, 5, seamless=True)) <= 1


def test_mix_length_follows_the_frames_and_stems_add_up(speech, tmp_path):
    b = board(shot("s1", 2.51, narration="Một hai ba.", sounds=[{"at": 0, "sound": "ocean_surface"}]),
              shot("s2", 3.337, sounds=[{"at": 0.2, "sound": "impact"}]), music="curious", fps=24)
    result = mixing.mix(b, tmp_path / "out")
    total, spoken, rest = (read(p) for p in (result.mix, result.voice, result.background))
    assert len(total) == len(spoken) == len(rest) == round(b.frames()[-1][1] / 24 * SR)
    assert np.abs(total - spoken - rest).max() < 3 / 32768
    assert np.abs(total).max() < 1
    assert result.true_peak <= -1
    assert abs(result.lufs - mixing.LUFS) < 1


def test_word_times_keep_punctuation_and_follow_the_timeline(speech, tmp_path):
    b = board(shot("s1", 2), shot("s2", 3, narration="Biển, “sâu” lắm!"))
    result = mixing.mix(b, tmp_path / "out")
    words = json.loads(result.words.read_text("utf-8"))
    assert [w["text"] for w in words] == ["Biển,", "“sâu”", "lắm!"]
    assert all(set(w) == {"text", "start", "end"} for w in words)
    # The tone starts at the first word, after the 20 ms kept by the trim.
    assert words[0]["start"] == pytest.approx(2 + mixing.LEAD + 0.02, abs=0.02)
    assert words[1]["start"] - words[0]["start"] == pytest.approx(0.25, abs=0.005)
    heard = np.flatnonzero(np.abs(read(result.voice)).max(axis=1) > 0.05)[0] / SR
    assert heard == pytest.approx(words[0]["start"], abs=0.03)


def test_background_drops_under_speech(speech, tmp_path):
    b = board(shot("s1", 4), shot("s2", 4, narration="một hai ba bốn năm sáu bảy tám chín mười"),
              music="drift", loop=True)
    result = mixing.mix(b, tmp_path / "out")
    x = read(result.background)
    assert rms(x[5 * SR : 6 * SR]) < 0.6 * rms(x[SR : 3 * SR])
    assert result.speech_over_background.keys() == {"s2"}
    assert result.speech_over_background["s2"] > mixing.CLEAR and not result.warnings


def test_looping_video_has_no_click_where_it_restarts(speech, tmp_path):
    b = board(shot("s1", 5, sounds=[{"at": 0, "sound": "underwater", "duration": 9},
                                    {"at": 2, "sound": "shimmer", "gain_db": 4}]),
              shot("s2", 4, sounds=[{"at": 3.5, "sound": "whale_call"}]), music="drift", loop=True)
    x = read(mixing.mix(b, tmp_path / "out").mix)
    assert seam(x) <= 1
    edge = SR // 5
    assert rms(np.r_[x[-edge:], x[:edge]]) > 0.3 * rms(x)


def test_background_fades_out_where_the_video_ends(speech, tmp_path):
    b = board(shot("s1", 5, sounds=[{"at": 0, "sound": "underwater"},
                                    {"at": 3.5, "sound": "whale_call"}]), music="drift")
    x = read(mixing.mix(b, tmp_path / "out").mix)
    edge = SR // 20
    assert rms(x[-edge:]) < 0.03 * rms(x[2 * SR : 4 * SR])
    assert rms(x[-SR : -SR + edge]) > 0.3 * rms(x[2 * SR : 4 * SR])


def test_drop_leaves_a_hush_before_the_shot(speech, tmp_path):
    b = board(shot("s1", 4, sounds=[{"at": 0, "sound": "dry_wind"}]),
              shot("s2", 3, music_cue="drop: before the last line"), music="tension")
    x = read(mixing.mix(b, tmp_path / "out").background)
    quiet = x[round(3.5 * SR) : round(3.9 * SR)]
    assert 0 < rms(quiet) < 0.15 * rms(x[SR : 3 * SR])
    assert rms(x[round(4.3 * SR) : 5 * SR]) > 0.2 * rms(x[SR : 3 * SR])


def test_free_text_music_cue_is_reported_not_guessed(speech, tmp_path):
    result = mixing.mix(board(shot("s1", 2, music_cue="hopeful strings"), music="wonder"), tmp_path / "o")
    assert any("hopeful strings" in w for w in result.warnings)


def test_all_mistakes_are_reported_before_anything_is_spoken(speech, tmp_path):
    b = board(shot("s1", 2, narration="Một hai.", sounds=[{"at": 0, "sound": "kazoo"}]),
              shot("s2", 2, sounds=[{"at": 5, "sound": "impact"}]), music="polka")
    with pytest.raises(mixing.SoundError) as error:
        mixing.mix(b, tmp_path / "out")
    text = str(error.value)
    assert "s1: unknown sound 'kazoo'" in text and "s2: impact starts" in text and "polka" in text
    assert speech == [] and not (tmp_path / "out").exists()


def test_loud_effects_under_speech_name_the_shot(speech, tmp_path):
    b = board(shot("s1", 2, sounds=[{"at": 0, "sound": "dry_wind", "gain_db": 12}]),
              shot("s2", 3, narration="một hai ba", sounds=[{"at": 0, "sound": "water_drain", "gain_db": 12}]))
    warnings = mixing.mix(b, tmp_path / "out").warnings
    assert len(warnings) == 1 and warnings[0].startswith("s2: speech is only")


def test_long_narration_names_the_missing_time(speech, tmp_path):
    b = board(shot("s1", 1, narration="một hai ba bốn năm sáu bảy tám"))
    with pytest.raises(mixing.SoundError, match=r"s1: narration needs 2\.\d+s but the shot lasts 1\.00s\. Add 1\.\d+s"):
        mixing.mix(b, tmp_path / "out")


def test_silent_storyboard_gives_silence(speech, tmp_path):
    result = mixing.mix(board(shot("s1", 1)), tmp_path / "out")
    assert not read(result.mix).any() and result.speech_over_background == {}


def test_measured_line_is_reused_by_the_mix(speech, tmp_path):
    line = voice.measure(["Một hai ba."])[0]
    assert line.seconds == pytest.approx(0.75, abs=0.06)
    assert len(line.samples()) == round(line.seconds * SR)
    mixing.mix(board(shot("s1", 2, narration="Một  hai ba.")), tmp_path / "out")
    assert speech == ["Một hai ba."]


def test_edge_is_retried_but_a_paid_voice_is_called_once(speech, monkeypatch):
    working, tries = voice.tts_service.tts, []

    def flaky(text, name, rate, target):
        tries.append(name)
        return working(text, name, rate, target) if len(tries) == 3 else None

    monkeypatch.setattr(voice.tts_service, "tts", flaky)
    assert voice.measure(["Một."])[0].seconds > 0
    assert len(tries) == 3

    tries.clear()
    paid = "elevenlabs:abc:Voice"
    with pytest.raises(voice.VoiceError, match="may cost money"):
        voice.measure(["Hai."], paid)
    assert tries == []
    with pytest.raises(voice.VoiceError, match="returned no audio"):
        voice.measure(["Hai."], paid, allow_paid=True)
    assert len(tries) == 1


def test_refused_lines_take_turns_when_retried(speech, monkeypatch):
    seen, active, busiest, guard = {}, set(), [], threading.Lock()

    def refuse(text, *rest):
        with guard:
            seen[text] = seen.get(text, 0) + 1
            retry = seen[text] > 1
            if retry:
                active.add(text)
                busiest.append(len(active))
        threading.Event().wait(0.01)
        with guard:
            active.discard(text)

    monkeypatch.setattr(voice, "EDGE_ROUNDS", 4)
    monkeypatch.setattr(voice.tts_service, "tts", refuse)
    with pytest.raises(voice.VoiceError, match="3 of 3 lines"):
        voice.measure(["Một.", "Hai.", "Ba."])
    assert set(seen.values()) == {4} and max(busiest) == 1


def test_one_failed_line_does_not_lose_the_others(speech, monkeypatch):
    working = voice.tts_service.tts
    monkeypatch.setattr(voice, "EDGE_ROUNDS", 2)
    monkeypatch.setattr(voice.tts_service, "tts",
                        lambda text, *rest: None if text == "Hai." else working(text, *rest))
    with pytest.raises(voice.VoiceError, match=r"1 of 3 lines(.|\n)*Hai\."):
        voice.measure(["Một.", "Hai.", "Ba."])
    monkeypatch.setattr(voice.tts_service, "tts", working)
    speech.clear()
    assert len(voice.measure(["Một.", "Hai.", "Ba."])) == 3
    assert speech == ["Hai."]


def test_punctuation_falls_back_when_marks_do_not_match_the_text():
    assert voice.with_punctuation("Sâu 11 km.", ["Sâu", "mười", "một"]) == ["Sâu", "mười", "một"]
    assert voice.with_punctuation("Sâu 11 km.", ["Sâu", "11", "km"]) == ["Sâu", "11", "km."]


def test_limiter_controls_peaks_between_samples():
    t = synth.clock(SR)
    # At a quarter of the sample rate and 45 degrees, samples miss the crests by 3 dB.
    x = np.repeat(np.sin(2 * np.pi * SR / 4 * t + np.pi / 4)[:, None], 2, axis=1)
    assert np.abs(x).max() < 0.72 and mixing.true_peaks(x).max() == pytest.approx(1, abs=0.01)
    y = x * mixing.limiter(x, 0.5, True)[:, None]
    assert mixing.true_peaks(y).max() <= 0.505


def test_sounds_noted_by_a_scene_join_the_mix_unless_the_author_placed_them(speech, tmp_path):
    noted = {"s1": [Cue(at=1.0, sound="heavy_step")], "s2": [Cue(at=0.5, sound="heavy_step")]}
    b = board(shot("s1", 2), shot("s2", 2, sounds=[{"at": 1.5, "sound": "heavy_step"}]))
    x = np.abs(read(mixing.mix(b, tmp_path / "out", events=noted).background)).max(axis=1)
    loud = [float(x[round(t * SR) : round((t + 0.2) * SR)].max()) for t in (0.5, 1.0, 2.5, 3.5)]
    assert loud[1] > 0.05 and loud[3] > 0.05
    assert loud[0] < 0.1 * loud[1] and loud[2] < 0.5 * loud[1]
