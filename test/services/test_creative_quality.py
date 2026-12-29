"""Each detector must fire on its own defect and stay quiet on valid pictures."""

import json
import math
import shutil
import subprocess
from functools import lru_cache

import numpy as np
import pytest
from PIL import Image, ImageDraw

from app.creative.contracts import RUBRIC, QualityReport, Storyboard
from app.creative.quality import (
    apply_review, audio, inspect, markdown, media, metrics, prompt_for_vision, speech,
)
from app.creative.quality.__main__ import main

pytestmark = pytest.mark.skipif(
    not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="needs ffmpeg"
)

W, H, FPS = 360, 640, 30


@lru_cache(maxsize=8)
def photo(seed=1, w=W * 2, h=H * 2):
    """A detailed picture: soft noise at several sizes and hard-edged shapes."""
    rng = np.random.default_rng(seed)
    total = np.zeros((h, w, 3), np.float32)
    for cells, weight in ((4, 70), (12, 45), (40, 30), (120, 16)):
        small = rng.uniform(-1, 1, (cells * h // w, cells, 3)).astype(np.float32)
        for c in range(3):
            layer = Image.fromarray(small[..., c]).resize((w, h), Image.Resampling.BICUBIC)
            total[..., c] += weight * np.asarray(layer)
    image = Image.fromarray(np.clip(total + 115, 12, 225).astype(np.uint8))
    draw = ImageDraw.Draw(image)
    for _ in range(14):
        x, y, s = rng.integers(0, w), rng.integers(0, h), rng.integers(w // 20, w // 6)
        color = tuple(int(v) for v in rng.integers(20, 220, 3))
        (draw.rectangle if rng.random() < 0.5 else draw.ellipse)((x, y, x + s, y + s), color)
    return image


def view(image, x=0.0, y=0.0, scale=1.0, size=(W, H)):
    """A sub-pixel crop around the centre, as a virtual camera would take it."""
    w, h = size
    ratio = image.width / w / 2 / scale
    return image.transform(
        size, Image.Transform.AFFINE,
        (ratio, 0, image.width / 2 + (x - w / 2) * ratio,
         0, ratio, image.height / 2 + (y - h / 2) * ratio),
        Image.Resampling.BICUBIC,
    )


def ball(image, x, y, r, color=(235, 190, 40)):
    """An antialiased disc with a stripe, so rotation and movement both show."""
    k = 4
    box = Image.new("L", (int(2 * r + 4) * k,) * 2)
    fx, fy = x - math.floor(x), y - math.floor(y)
    a = ((2 + fx) * k, (2 + fy) * k)
    ImageDraw.Draw(box).ellipse((*a, a[0] + (2 * r - 1) * k, a[1] + (2 * r - 1) * k), fill=255)
    mask = box.resize((box.width // k,) * 2, Image.Resampling.BOX)
    image.paste(color, (math.floor(x) - int(r) - 2, math.floor(y) - int(r) - 2), mask)
    return image


def scene(t, seed=1, x=0.0, y=0.0, scale=1.0, size=(W, H)):
    """A normal shot: still camera unless told otherwise, two moving subjects."""
    w, h = size
    image = view(photo(seed, w * 2, h * 2), x, y, scale, size)
    ball(image, w * (0.3 + 0.12 * t), h * (0.5 + 0.06 * math.sin(4 * t)), w * 0.12)
    return ball(image, w * (0.75 - 0.07 * t), h * 0.75, w * 0.09, (40, 60, 200))


def deep_sea(t):
    """Dark but valid: a weak light cone, drifting snow and one fish."""
    y, x = np.mgrid[:H, :W].astype(np.float32)
    glow = 60 * np.exp(-(((x - W / 2) / 70) ** 2) - ((y - H * 0.45) / 130) ** 2)
    base = np.stack([2 + glow * 0.4, 5 + glow * 0.8, 10 + glow], 2)
    image = Image.fromarray(base.astype(np.uint8))
    rng = np.random.default_rng(5)
    for a, b, r in rng.uniform(0, 1, (45, 3)):
        ball(image, a * W + 6 * math.sin(t + 9 * a), (b * H + 22 * t) % H, 1 + 2 * r,
             (70, 90, 95))
    return ball(image, W * (0.35 + 0.08 * t), H * 0.45, 26, (90, 120, 110))


def ambient(t, seed=2):
    """Slow ambient life: a swaying plant and a drifting cloud, camera locked."""
    image = view(photo(seed))
    ball(image, W * 0.5 + 9 * math.sin(1.5 * t), H * 0.4, 45, (60, 140, 70))
    return ball(image, W * 0.2 + 7 * t, H * 0.15, 38, (200, 205, 215))


def parallax_pan(t, seed=3):
    image = view(photo(seed), x=14 * t)
    ball(image, W * 0.7 - 40 * t, H * 0.8, 60, (90, 60, 40))
    return ball(image, W * 0.45 - 12 * t, H * (0.5 + 0.02 * math.sin(5 * t)), 30)


def grainy(t, seed=1, amount=9):
    rng = np.random.default_rng(int(t * 1000) + 7)
    pixels = np.asarray(scene(t, seed), np.float32)
    return np.clip(pixels + rng.normal(0, amount, (H, W, 1)), 0, 255).astype(np.uint8)


def write(path, pictures, audio=None, rate=FPS, crf=20):
    """Encode RGB frames; audio is a WAV path."""
    pictures = iter(pictures)
    first = np.asarray(next(pictures))
    h, w = first.shape[:2]
    sound = ["-i", str(audio), "-c:a", "aac", "-b:a", "192k"] if audio else []
    process = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
         "-s", f"{w}x{h}", "-r", str(rate), "-i", "pipe:0", *sound,
         "-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf), "-threads", "2",
         "-pix_fmt", "yuv420p", str(path)],
        stdin=subprocess.PIPE,
    )
    process.stdin.write(first.tobytes())
    for picture in pictures:
        process.stdin.write(np.asarray(picture).tobytes())
    process.stdin.close()
    assert process.wait() == 0
    return path


def times(seconds=3.0):
    return [n / FPS for n in range(round(seconds * FPS))]


def frozen(ts):
    return [scene(1.0 if 1.0 <= t < 2.0 else t) for t in ts]


def black(ts):
    return [Image.new("RGB", (W, H)) if 1.0 <= t < 1.5 else scene(t) for t in ts]


def flicker(ts, amount=0.05):
    return [
        np.clip(np.asarray(scene(t), np.float32) * (1 + amount * (-1) ** n * (1 <= t < 2)),
                0, 255).astype(np.uint8)
        for n, t in enumerate(ts)
    ]


def jitter(ts, pixels=1.5):
    rng = np.random.default_rng(3)
    return [scene(t, x=pixels * (-1) ** n * rng.uniform(0.7, 1.3) * (1 <= t < 2))
            for n, t in enumerate(ts)]


def zoom_still(ts, speed=0.03, seed=1):
    return [view(photo(seed), scale=1 + speed * t) for t in ts]


def zoom_subject(ts, speed=0.03):
    return [scene(t, scale=1 + speed * t) for t in ts]


def pop(ts):
    return [ball(scene(t), W * 0.5, H * 0.3, 50, (220, 60, 60)) if t >= 1.5 else scene(t)
            for t in ts]


def stutter(ts):
    return [scene(t - (n % 6 == 5) / FPS) for n, t in enumerate(ts)]


CLEAN = {
    "pan": parallax_pan, "ambient": ambient, "deep_sea": deep_sea, "grain": grainy,
    "scene": scene,
}


def board(*durations, loop=False, hud=None, narration=()):
    shots = []
    for k, duration in enumerate(durations):
        shots.append({
            "id": f"s{k + 1}", "duration": duration, "purpose": "p", "visual": "v",
            "subject": "s", "environment": "e", "composition": "c", "action": "a",
            "camera": {"size": "wide", "reason": "r"}, "lighting": "l", "color": "c",
            "method": "motion2d", "kit": "k", "hud": hud or [],
            "narration": narration[k] if k < len(narration) else "",
        })
    return Storyboard.model_validate({
        "id": "b", "title": "T", "language": "vi", "format": "satisfying_loop",
        "fps": FPS, "loop": loop, "shots": shots,
    })


def picture_findings(tmp_path, pictures, plan=None, **options):
    video = write(tmp_path / "v.mp4", pictures)
    return metrics.analyse(video, plan, **options)


@pytest.mark.parametrize("name", CLEAN)
def test_valid_pictures_raise_nothing(tmp_path, name):
    summary, findings = picture_findings(tmp_path, [CLEAN[name](t) for t in times()])
    assert findings == []
    assert len(summary["shots"]) == 1


@pytest.mark.parametrize(
    "check, make, start, end",
    [
        ("frozen", frozen, 1.0, 2.0),
        ("black_frames", black, 1.0, 1.5),
        ("flicker", flicker, 1.0, 2.0),
        ("jitter", jitter, 1.0, 2.0),
        ("slideshow", zoom_still, 0.0, 3.0),
        ("pop", pop, 1.5, 1.533),
        ("duplicate_frames", stutter, 0.167, 3.0),
    ],
)
def test_each_defect_is_found_where_it_is(tmp_path, check, make, start, end):
    _, findings = picture_findings(tmp_path, make(times()))
    assert {f.check for f in findings} == {check}
    [found] = findings
    assert found.start == pytest.approx(start, abs=0.1)
    assert found.end == pytest.approx(end, abs=0.21)
    assert any(c.isdigit() for c in found.evidence) and found.fix


def test_zoom_with_a_moving_subject_is_not_a_slideshow(tmp_path):
    summary, findings = picture_findings(tmp_path, zoom_subject(times()))
    assert findings == []
    assert summary["shots"][0]["camera_speed"] > 3 * metrics.CAMERA_SPEED


def test_captions_over_a_still_can_be_ignored(tmp_path):
    def captioned(n, t):
        image = view(photo(3), x=14 * t)
        draw = ImageDraw.Draw(image)
        for k in range(6):
            if (n // 12 + k) % 3:
                draw.rectangle((40 + 48 * k, 560, 75 + 48 * k, 590), fill="white")
        return image

    pictures = [captioned(n, t) for n, t in enumerate(times())]
    _, findings = picture_findings(tmp_path, pictures, ignore=[(0, 0.85, 1, 0.95)])
    assert [f.check for f in findings] == ["slideshow"]


def test_repeated_frames_in_a_pan_are_not_jitter(tmp_path):
    pictures = [scene(t - (n % 6 == 5) / FPS, x=90 * (t - (n % 6 == 5) / FPS))
                for n, t in enumerate(times(2))]
    _, findings = picture_findings(tmp_path, pictures)
    assert [f.check for f in findings] == ["duplicate_frames"]


def test_light_shafts_in_open_water_are_not_a_shaking_camera(tmp_path, monkeypatch):
    y, x = np.mgrid[:H, :W].astype(np.float32)
    rng = np.random.default_rng(5)
    shafts = [(rng.uniform(0, W * 1.6), rng.choice((-1, 1)) * rng.uniform(60, 160),
               rng.uniform(8, 26), rng.uniform(5, 11), rng.uniform(0, 6)) for _ in range(9)]

    def water(t, drift=1.0):
        light = 120 - 70 * y / H
        for left, speed, width, pace, phase in shafts:
            away = x + 0.35 * y - left - speed * drift * t
            light = light + 30 * (1 + np.sin(pace * t + phase)) * np.exp(-((away / width) ** 2))
        return np.clip(light[..., None] * (0.35, 0.8, 1.0), 0, 255).astype(np.uint8)

    pictures = [water(t) for t in times(2)]
    _, findings = picture_findings(tmp_path, pictures)
    assert "jitter" not in {f.check for f in findings}
    # With some Windows FFmpeg builds the encoded original does not cross
    # the reversal threshold even with the safeguard disabled. Keep the
    # original and also exercise faster rays as the positive control.
    pictures = [water(t, 1.25) for t in times(2)]
    _, findings = picture_findings(tmp_path, pictures)
    assert "jitter" not in {f.check for f in findings}
    monkeypatch.setattr(metrics, "JITTER_EXPLAINED", 99)
    _, findings = picture_findings(tmp_path, pictures)
    assert "jitter" in {f.check for f in findings}  # What the check was fooled by.


def test_camera_speed_is_measured(tmp_path):
    summary, _ = picture_findings(tmp_path, [view(photo(3), x=14 * t) for t in times(2)])
    # 14 pixels a second across a 360-pixel picture.
    assert summary["shots"][0]["camera_speed"] == pytest.approx(14 / 360 * 100, rel=0.05)


def test_subject_on_a_plain_background_is_not_taken_for_a_camera(tmp_path):
    white = Image.new("RGB", (W, H), "white")
    _, findings = picture_findings(
        tmp_path, [ball(white.copy(), W * (0.3 + 0.1 * t), H / 2, 40, (20, 20, 20))
                   for t in times()])
    assert findings == []


def test_burnt_highlight_but_not_flat_white(tmp_path):
    y, x = np.mgrid[:H, :W]
    glow = 420 * np.exp(-(((x - 180) / 110) ** 2) - ((y - 250) / 110) ** 2)[..., None]

    def lit(t):
        return np.clip(np.asarray(scene(t), np.float32) * 0.6 + glow, 0, 255).astype(np.uint8)

    _, findings = picture_findings(tmp_path, [lit(t) for t in times(1.5)])
    assert [f.check for f in findings] == ["exposure_clipping"]


def test_strobe_is_a_blocker(tmp_path):
    _, findings = picture_findings(tmp_path, flicker(times(), 0.3))
    assert [(f.check, f.severity) for f in findings if f.check == "flicker"] == [
        ("flicker", "blocker")]


def test_stop_motion_cadence_is_only_information(tmp_path):
    _, findings = picture_findings(tmp_path, [scene(n // 2 * 2 / FPS) for n in range(90)])
    assert [(f.check, f.severity) for f in findings] == [("held_cadence", "info")]


def test_cuts_split_shots_and_a_stray_frame_is_reported(tmp_path):
    ts = times()
    summary, findings = picture_findings(
        tmp_path, [scene(t) if t < 1.5 else ambient(t) for t in ts])
    assert [s["end"] for s in summary["shots"]] == [1.5, 3.0] and findings == []
    _, findings = picture_findings(
        tmp_path, [ambient(t) if n == 45 else scene(t) for n, t in enumerate(ts)])
    assert [(f.check, f.start) for f in findings] == [("flash_frame", 1.5)]


def test_storyboard_cut_is_expected_but_an_unplanned_one_is_a_pop(tmp_path):
    pictures = [scene(t) if t < 1.5 else ambient(t) for t in times()]
    assert picture_findings(tmp_path, pictures, board(1.5, 1.5))[1] == []
    _, findings = picture_findings(tmp_path, pictures, board(3))
    assert [(f.check, f.severity, f.start) for f in findings] == [("pop", "major", 1.5)]


def test_hud_and_ignored_areas_do_not_count(tmp_path):
    def labelled(t):
        image = scene(t)
        if t >= 1.5:
            ImageDraw.Draw(image).rectangle((90, 110, 270, 145), fill="white")
        return image

    pictures = [labelled(t) for t in times()]
    label = [{"kind": "label", "text": "x", "start": 1.5, "x": 0.5, "y": 0.2}]
    assert [f.check for f in picture_findings(tmp_path, pictures)[1]] == ["pop"]
    assert picture_findings(tmp_path, pictures, board(3, hud=label))[1] == []
    assert picture_findings(tmp_path, pictures, ignore=[(0.1, 0.1, 0.9, 0.3)])[1] == []


def test_loop_seam(tmp_path):
    def orbit(t, period=3.0):
        a = 2 * math.pi * t / period
        return ball(view(photo(2)), W * (0.5 + 0.2 * math.cos(a)), H * (0.5 + 0.1 * math.sin(a)), 40)

    assert picture_findings(tmp_path, [orbit(t) for t in times()], board(3, loop=True))[1] == []
    broken = [orbit(t, 4.0) for t in times()]
    _, findings = picture_findings(tmp_path, broken, board(3, loop=True))
    assert [f.check for f in findings] == ["loop_seam"]
    assert findings[0].start > 2.9
    assert picture_findings(tmp_path, broken, board(3))[1] == []


def test_a_subject_racing_through_the_seam_is_no_jump(tmp_path):
    def dash(t, period=3.0):  # slow for most of the loop, fast around its seam
        u = t / period
        u = u + 0.75 * math.sin(2 * math.pi * u) / (2 * math.pi)
        a = 2 * math.pi * u
        return ball(view(photo(2)), W * (0.5 + 0.3 * math.cos(a)), H * (0.5 + 0.3 * math.sin(a)), 40)

    _, findings = picture_findings(tmp_path, [dash(t) for t in times()], board(3, loop=True))
    assert [f for f in findings if f.check == "loop_seam"] == []


# --- sound -----------------------------------------------------------------

RATE = 48_000


def tone(seconds=3.0, gain=0.2, seed=0):
    """Speech-like: modulated harmonics that fade in and out."""
    t = np.arange(round(seconds * RATE)) / RATE
    wave = sum(np.sin(2 * np.pi * f * t + f) / k for k, f in enumerate((180, 367, 741, 1490), 1))
    wave *= 0.6 + 0.4 * np.sin(2 * np.pi * 3 * t + seed)
    fade = np.clip(np.minimum(t, seconds - t) / 0.08, 0, 1)
    return gain * wave * fade


def wav(path, wave):
    data = (np.clip(wave, -1, 1) * 32767).astype("<i2").tobytes()
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "s16le", "-ar", str(RATE), "-ac", "1",
                    "-i", "pipe:0", str(path)], input=data, check=True)
    return path


def mixed(tmp_path, wave, seconds=3.0):
    still = [Image.new("RGB", (64, 64), (n, 90, 90)) for n in range(round(seconds * FPS))]
    return write(tmp_path / "a.mp4", still, wav(tmp_path / "a.wav", wave))


def test_clean_sound_raises_nothing(tmp_path):
    result, findings = audio.analyse(mixed(tmp_path, tone()))
    assert findings == []
    assert result["present"] and -20 <= result["integrated_lufs"] <= -9


@pytest.mark.parametrize("hertz", [60, 440, 3000])
def test_full_scale_sine_is_not_called_clipped(tmp_path, hertz):
    t = np.arange(RATE) / RATE
    assert audio.clipped(np.sin(2 * np.pi * hertz * t) * 0.99) == []
    assert audio.clipped(np.clip(np.sin(2 * np.pi * hertz * t) * 1.5, -0.99, 0.99))


@pytest.mark.parametrize(
    "top, flat",
    [
        # The peak of an untouched speech file, as reported by the sound module.
        ((0.787, 0.799, 0.802, 0.796, 0.785), False),
        ((0.802, 0.802, 0.801, 0.802, 0.802), True),
    ],
)
def test_a_round_speech_peak_is_not_a_flat_top(top, flat):
    wave = tone(1, gain=0.1)
    places = (9000, 15000, 21000)
    for k in places:
        wave[k - 3 : k + 8] = [0.1, 0.3, 0.55, *top, 0.55, 0.3, 0.1]
    assert len(audio.clipped(wave)) == (3 if flat else 0)


def test_sound_defects_have_their_time_range(tmp_path):
    wave = tone()
    wave[RATE : RATE * 3 // 2] = np.clip(wave[RATE : RATE * 3 // 2] * 12, -0.99, 0.99)
    _, findings = audio.analyse(mixed(tmp_path, wave))
    [hit] = [f for f in findings if f.check == "audio_clipping"]
    assert (hit.start, hit.end) == (pytest.approx(1, abs=0.06), pytest.approx(1.5, abs=0.06))

    wave = tone()
    wave[RATE : RATE * 7 // 4] = 0
    _, findings = audio.analyse(mixed(tmp_path, wave))
    assert [f.check for f in findings] == ["silence_gap"]
    assert findings[0].start == pytest.approx(1, abs=0.05)
    assert findings[0].end == pytest.approx(1.75, abs=0.05)


def test_abrupt_edges_and_length_mismatch(tmp_path):
    cut = tone(5)[RATE : RATE * 7 // 2]
    checks = {f.check for f in audio.analyse(mixed(tmp_path, cut))[1]}
    assert checks == {"abrupt_start", "abrupt_end", "av_duration"}
    video = mixed(tmp_path, tone(5)[RATE : 4 * RATE])
    assert audio.analyse(video, loop=True)[1] == []


def test_missing_and_silent_sound(tmp_path):
    video = write(tmp_path / "v.mp4", [Image.new("RGB", (64, 64), (n, 0, 0)) for n in range(30)])
    assert [f.check for f in audio.analyse(video)[1]] == ["no_audio"]
    assert "silent_audio" in {
        f.check for f in audio.analyse(mixed(tmp_path, np.zeros(3 * RATE)))[1]}


def test_voice_level_over_the_bed(tmp_path):
    video = mixed(tmp_path, tone())
    voice = wav(tmp_path / "voice.wav", tone())
    for gain, expected in ((0.04, []), (0.18, ["voice_masked"])):
        bed = wav(tmp_path / "bed.wav", tone(gain=gain, seed=1))
        result, findings = audio.analyse(video, {"voice": voice, "music": bed})
        assert [f.check for f in findings] == expected
        assert result["voice_over_bed_db"] == pytest.approx(20 * math.log10(0.2 / gain), abs=2.5)


# --- speech, review and command line ---------------------------------------


def test_transcript_mismatch_is_a_hint_in_the_right_shot():
    if speech.comparison is None:
        pytest.skip("vn.comparison is unavailable")
    plan = board(2, 2, narration=("Con cá bơi rất sâu", "Nó gặp một ánh sáng lạ"))
    result, findings = speech.analyse(
        speech.lines(plan), transcribe=lambda _: "con cá bơi rất sâu nó gặp một ánh trăng lạ",
        audio="voice.wav")
    assert result["errors"] == 1
    [hint] = findings
    assert (hint.severity, hint.start, hint.end) == ("info", 2.0, 4.0)
    assert speech.analyse(speech.lines(plan))[1] == []


@pytest.fixture(scope="module")
def inspected(tmp_path_factory):
    folder = tmp_path_factory.mktemp("inspect")
    video = write(folder / "v.mp4", [scene(t) if t < 1.5 else ambient(t) for t in times()],
                  wav(folder / "a.wav", tone()))
    return inspect(video, board(1.5, 1.5), out=folder / "out"), folder


def review(report, **changes):
    score = {name: {"points": points, "evidence": "Seen at 1.2 s"}
             for name, points in RUBRIC.items()}
    return {"reviewer": "tester", "frames_viewed": 12, "listened": True, "scores": score,
            "sha256": report.sha256, **changes}


def test_measuring_never_scores_or_passes(inspected):
    report, folder = inspected
    # A 360-pixel clip of a 1080-pixel storyboard is noted as a preview.
    assert [f.check for f in report.findings] == ["resolution"]
    assert report.scores == {} and not report.passed
    saved = QualityReport.model_validate_json((folder / "out/report.json").read_text("utf-8"))
    assert saved == report
    text = (folder / "out/report.md").read_text("utf-8")
    assert "NOT REVIEWED" in text and "no reviewer" in text


def test_sheets_are_legible_and_cover_every_shot(inspected):
    report, _ = inspected
    sheets = report.metrics["sheets"]
    assert {s["kind"] for s in sheets} == {"contact", "motion"}
    assert report.metrics["frames_offered"] >= 12
    for item in sheets:
        with Image.open(item["path"]) as image:
            assert image.format == "JPEG" and max(image.size) <= 2000
    contact = [t for s in sheets if s["kind"] == "contact" for t in s["times"]]
    assert min(contact) < 0.1 and max(contact) > 2.8 and len(contact) >= 12
    assert all(len(s["times"]) == 8 for s in sheets if s["kind"] == "motion")


def test_review_is_merged_and_can_pass(inspected):
    report, _ = inspected
    done = apply_review(report, json.dumps(review(report)))
    assert done.passed and done.total == 100 and "PASSED" in markdown(done)
    assert not report.passed
    blocker = {"check": "extra-hand", "severity": "blocker", "start": 1, "end": 2,
               "evidence": "A third hand at 1.4 s", "fix": "Render again"}
    failed = apply_review(report, review(report, findings=[blocker]))
    assert not failed.passed and "1 blocker(s)" in markdown(failed)


@pytest.mark.parametrize(
    "changes, message",
    [
        ({"reviewer": " "}, "reviewer"),
        ({"frames_viewed": None}, "frames_viewed"),
        ({"frames_viewed": 9999}, "sheets hold"),
        ({"sha256": "0" * 64}, "another version"),
        ({"listened": False}, "listening"),
        ({"scores": {"hook": {"points": 9, "evidence": "Very good"}}}, "cite a time"),
        ({"scores": {"hook": {"points": 11, "evidence": "At 1 s"}}}, "at most 10"),
        ({"approved": True}, "Unknown review fields"),
    ],
)
def test_weak_reviews_are_refused(inspected, changes, message):
    with pytest.raises(ValueError, match=message):
        apply_review(inspected[0], review(inspected[0], **changes))


def test_prompt_holds_rubric_images_and_defects(inspected):
    report, _ = inspected
    text = prompt_for_vision(report, report.metrics["sheets"])
    for name, points in RUBRIC.items():
        assert f"{name} (max {points})" in text
    assert text.count("25% =") == text.count("100% =") == len(RUBRIC)
    assert "contact-01.jpg" in text and report.sha256 in text and "generous" in text


def test_command_line(tmp_path, capsys):
    video = write(tmp_path / "v.mp4", black(times()), wav(tmp_path / "a.wav", tone()))
    plan = tmp_path / "board.json"
    plan.write_text(board(3).model_dump_json(), "utf-8")
    out = tmp_path / "out"
    assert main([str(video), "--board", str(plan), "--out", str(out)]) == 1
    assert "black_frames" in capsys.readouterr().out
    assert (out / "review-prompt.txt").exists()
    report = QualityReport.model_validate_json((out / "report.json").read_text("utf-8"))
    (tmp_path / "r.json").write_text(json.dumps(review(report)), "utf-8")
    assert main([str(video), "--review", str(tmp_path / "r.json"), "--out", str(out)]) == 1
    assert main([str(tmp_path / "missing.mp4"), "--out", str(out)]) == 2


def test_broken_files_fail_clearly(tmp_path):
    (tmp_path / "x.mp4").write_bytes(b"not a video")
    with pytest.raises(media.MediaError):
        metrics.measure(tmp_path / "x.mp4")
