"""Posters, probes, peaks and the cache bound. Tiny clips are made with FFmpeg when present."""

import os
import subprocess

import pytest
from PIL import Image

from app.studio import media, thumbs
from app.studio.contracts import MediaRef
from app.studio.errors import StudioError

needs_ffmpeg = pytest.mark.skipif(thumbs._ffmpeg() is None, reason="ffmpeg not installed")


@pytest.fixture(autouse=True)
def cache(tmp_path, monkeypatch):
    base = tmp_path / "data"
    monkeypatch.setattr(thumbs, "storage_root", lambda: base)
    home = tmp_path / "creative"
    (home / "videos").mkdir(parents=True)
    monkeypatch.setenv("MPT_CREATIVE_HOME", str(home))
    return base


def _clip(path, seconds=1.2):
    ffmpeg = thumbs._ffmpeg()
    subprocess.run([ffmpeg, "-v", "error", "-y", "-f", "lavfi", "-i",
                    f"testsrc=size=320x180:rate=10:duration={seconds}", "-f", "lavfi", "-i",
                    f"sine=frequency=440:duration={seconds}", "-shortest", "-pix_fmt", "yuv420p",
                    str(path)], check=True, timeout=60)
    return path


def test_image_poster_is_scaled_and_cached_outside_source(tmp_path, cache):
    source = tmp_path / "creative" / "videos" / "pic.png"
    Image.new("RGB", (900, 600), (10, 200, 30)).save(source)
    before = sorted(p.name for p in source.parent.iterdir())
    still = thumbs.poster(source, "image", 320)
    assert still.is_file() and still.parent == thumbs.cache_dir()
    assert sorted(p.name for p in source.parent.iterdir()) == before
    with Image.open(still) as image:
        assert image.width <= 320
    assert thumbs.poster(source, "image", 320) == still  # cache hit


def test_poster_key_changes_when_source_changes(tmp_path):
    source = tmp_path / "pic.png"
    Image.new("RGB", (100, 80)).save(source)
    first = thumbs.poster(source, "image", 320)
    Image.new("RGB", (100, 80), (255, 255, 255)).save(source)
    os.utime(source, (1_000_000_000, 1_000_000_000))
    assert thumbs.poster(source, "image", 320) != first


def test_non_visual_kind_gives_no_poster(tmp_path):
    source = tmp_path / "a.txt"
    source.write_text("x")
    with pytest.raises(StudioError) as caught:
        thumbs.poster(source, "text", 320)
    assert caught.value.code == "no_poster" and caught.value.status == 404


@needs_ffmpeg
@pytest.mark.skipif(thumbs._ffprobe() is None, reason="ffprobe not installed")
def test_video_poster_and_probe(tmp_path):
    source = _clip(tmp_path / "clip.mp4")
    still = thumbs.poster(source, "video", 320)
    assert still.is_file() and still.stat().st_size > 1000
    facts = thumbs.probe(source)
    assert facts["width"] == 320 and facts["height"] == 180
    assert 1.0 < facts["duration"] < 1.6
    assert thumbs.cached_probe(source) == facts


@needs_ffmpeg
def test_peaks_have_requested_bins_and_range(tmp_path):
    source = _clip(tmp_path / "tone.mp4")
    values = thumbs.peaks(source, 100)
    assert len(values) == 100
    assert max(values) == pytest.approx(1.0) and min(values) >= 0


def test_enrich_never_probes_on_list_calls(tmp_path, monkeypatch):
    source = tmp_path / "creative" / "videos" / "x.mp4"
    source.write_bytes(b"0" * 10)
    item = MediaRef(url="u", download="d", kind="video", name="x.mp4", mime="video/mp4")

    def boom(_path):
        raise AssertionError("list endpoints must not run ffprobe")

    monkeypatch.setattr(thumbs, "probe", boom)
    monkeypatch.setattr(thumbs, "warm", lambda path: None)
    out = thumbs.enrich(item, source)
    assert out.duration is None and out.width is None


def test_enrich_uses_cached_facts(tmp_path):
    source = tmp_path / "x.mp4"
    source.write_bytes(b"0" * 10)
    temp = thumbs.cache_dir() / f"probe-{thumbs._key(source)}.json"
    temp.write_text('{"duration": 4.5, "width": 1080, "height": 1920}', encoding="utf-8")
    item = MediaRef(url="u", download="d", kind="video", name="x.mp4", mime="video/mp4")
    out = thumbs.enrich(item, source)
    assert (out.duration, out.width, out.height) == (4.5, 1080, 1920)


def test_cache_is_trimmed_least_recently_used_first(tmp_path):
    folder = thumbs.cache_dir()
    old = folder / "old.jpg"
    new = folder / "new.jpg"
    old.write_bytes(b"x" * 600)
    new.write_bytes(b"x" * 600)
    os.utime(old, (1_000_000_000, 1_000_000_000))
    thumbs.trim_cache(limit=700)
    assert not old.exists() and new.exists()


def test_thumb_urls_and_widths():
    assert media.thumb_url("creative-videos", "a b/c.mp4", 640).endswith("?w=640")
    assert "/thumb/" in media.thumb_url("creative-videos", "a.mp4")
    assert media.library_url("abc123ef").endswith("/media/library/abc123ef")


def test_two_requests_for_the_same_facts_do_not_collide(tmp_path, monkeypatch):
    """The warm-up thread and a page may probe one file at the same moment."""
    import threading
    from concurrent.futures import ThreadPoolExecutor

    source = tmp_path / "a.mp4"
    source.write_bytes(b"x")
    together = threading.Barrier(2, timeout=10)

    def fake_run(args, **_):
        together.wait()
        return b'{"format": {"duration": "2.0"}, "streams": []}'

    monkeypatch.setattr(thumbs, "_run", fake_run)
    monkeypatch.setattr(thumbs, "_ffprobe", lambda: "ffprobe", raising=False)
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda _: thumbs.probe(source), range(2)))
    assert results[0] == results[1]
    assert not list(thumbs.cache_dir().glob("*.part*"))
