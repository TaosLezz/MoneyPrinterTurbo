"""CPU-only checks: no checkpoints, source videos, network, or CUDA."""

import json
import shutil
import subprocess
import pytest
from PIL import Image, ImageDraw
from vn import anime

SHOTS = {k: f"adult in {k} scene" for k in anime.KEYS}


@pytest.mark.parametrize(
    "invalid",
    [
        None,
        {},
        dict(SHOTS, extra="stuff"),
        dict(SHOTS, water=""),
        dict(SHOTS, wind="x" * 421),
        dict(SHOTS, fire="line1\nline2"),
    ],
)
def test_validate(invalid):
    with pytest.raises(ValueError):
        anime.validate(invalid)


def test_local_story(monkeypatch):
    class Local:
        def __init__(self, host, port, **kwargs):
            assert (host, port) == ("127.0.0.1", 11434)

        def request(self, method, path, body, headers):
            assert method == "POST" and path == "/api/generate"
            q = json.loads(body)
            assert q["prompt"].endswith("mây trời") and q["keep_alive"] == 0

        def getresponse(self):
            return self

        status = 200

        def read(self, n):
            return json.dumps({"response": json.dumps(SHOTS)})

        def close(self):
            pass

    monkeypatch.setattr(anime, "HTTPConnection", Local)
    assert anime.plan("mây trời", "local") == list(SHOTS.values())


def test_no_duplicate(monkeypatch):
    monkeypatch.setattr(anime, "available", lambda: True)
    with anime.LOCK, pytest.raises(ValueError, match="GPU"):
        anime.movie(list(SHOTS.values()), 12, False, print)


@pytest.mark.skipif(
    not (shutil.which("ffprobe") and shutil.which("ffmpeg")), reason="requires FFmpeg"
)
def test_edit(tmp_path):
    from vn.anime_edit import compose

    for j in range(3):
        for i in range(16):
            im = Image.new("RGB", (128, 72), ["navy", "red", "green"][j])
            ImageDraw.Draw(im).ellipse((i * 4 + 22, 20, i * 4 + 46, 44), "yellow")
            im.save(tmp_path / f"s{j}-{i:02d}.png")
    compose(tmp_path, 9)
    streams = json.loads(
        subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_streams",
                "-of",
                "json",
                str(tmp_path / "movie.mp4"),
            ]
        )
    )["streams"]
    assert [s["codec_name"] for s in streams] == ["h264", "aac"]
    assert streams[0]["nb_frames"] == "288"
    assert all(abs(float(s["duration"]) - 12) < 0.05 for s in streams)


@pytest.mark.parametrize(
    "pids,stats,expected",
    [
        ("4567", "7900, 0", False),
        ("", "4700, 0", False),
        ("", "7100, 80", False),
        ("", "7400, 1", True),
        ("1234", "7500, 4", True),
    ],
)
def test_gpu_guard_without_cuda(monkeypatch, pids, stats, expected):
    from vn import anime_worker as worker

    monkeypatch.setattr(worker.shutil, "which", lambda name: name)
    monkeypatch.setattr(worker.os, "getpid", lambda: 1234)

    def probe(args, **kw):
        return pids if "--query-compute-apps=pid" in args else stats

    monkeypatch.setattr(worker.subprocess, "check_output", probe)
    assert worker.gpu_idle() is expected


def test_wait_for_three_consecutive_idle_checks(monkeypatch):
    from vn import anime_worker as worker

    samples = iter([True, True, False, True, True, True])
    monkeypatch.setattr(worker, "gpu_idle", lambda: next(samples))
    monkeypatch.setattr(worker.time, "sleep", lambda seconds: None)
    worker.wait_gpu()
    assert list(samples) == []


def test_worker_lock_released_on_failure(tmp_path, monkeypatch):
    from vn import anime_worker as worker

    def nested():
        with pytest.raises(RuntimeError, match="GPU_BUSY"):
            worker.run_exclusive(tmp_path)
        raise ValueError("failed")

    monkeypatch.setattr(worker, "main", nested)
    with pytest.raises(ValueError, match="failed"):
        worker.run_exclusive(tmp_path)
    monkeypatch.setattr(worker, "main", lambda: None)
    worker.run_exclusive(tmp_path)


def test_detail_guard():
    from vn.anime_worker import check_motion

    im = Image.new("RGB", (128, 72), "black")
    dr = ImageDraw.Draw(im)
    for x in range(0, 128, 12):
        dr.rectangle((x, 0, x + 4, 72), fill="white")
    check_motion(im, [im] * 16)
    with pytest.raises(ValueError, match="LOST_DETAIL"):
        check_motion(im, [Image.new("RGB", im.size, "navy")] * 16)
    with pytest.raises(ValueError, match="Frame count"):
        check_motion(im, [im] * 15)


def test_resume_only_matching_scene(tmp_path):
    from vn.anime_worker import recover_stills

    old = tmp_path / "anime-job-interrupted"
    new = tmp_path / "anime-job-new"
    old.mkdir()
    new.mkdir()
    (old / "scene.json").write_bytes(b"one")
    (new / "scene.json").write_bytes(b"two")
    Image.new("RGB", (64, 32), "red").save(old / "key0.png")
    (old / "key1.png").write_bytes(b"interrupted")
    Image.new("RGB", (8, 8)).save(old / "key2.png")
    recover_stills(new, (64, 32))
    assert not list(new.glob("*.png"))
    (new / "scene.json").write_bytes(b"one")
    recover_stills(new, (64, 32))
    assert list(new.glob("*.png")) == [new / "key0.png"]


def test_wait_requires_consecutive_idle_samples(monkeypatch):
    from vn import anime_worker as worker

    states = iter([True, True, False, True, True, True])
    monkeypatch.setattr(worker, "gpu_idle", lambda: next(states))
    monkeypatch.setattr(worker.time, "sleep", lambda seconds: None)
    worker.wait_gpu()
    assert list(states) == []
    monkeypatch.setattr(worker, "gpu_idle", lambda: False)
    with pytest.raises(RuntimeError, match="GPU_BUSY"):
        worker.wait_gpu()
