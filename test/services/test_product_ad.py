"""Offline single-product ad regression checks."""

import io
import wave

from PIL import Image, ImageDraw
import pytest

from vn import product_ad as ad


def encoded(im):
    data = io.BytesIO()
    im.save(data, "PNG")
    return data.getvalue()


def test_wide_off_center_packshot():
    im = Image.new("RGB", (1280, 640), "white")
    ImageDraw.Draw(im).rounded_rectangle((810, 80, 1120, 560), 32, fill="#003aaa")
    im = ad.decode(encoded(im))
    assert ad.subject(im)[0] > 720
    plate, targets = ad.prepare(im)
    assert plate.size == ad.SIZE
    assert len(targets) == 3
    text = ad.titles("Đồng hồ", "Tinh tế", "Khám phá ngay")
    for n in (60, 220, 360, 635):
        shot = ad.frame(n, plate, targets, text)
        assert shot.size == ad.SIZE
        r, _, b = shot.getpixel((540, 960))
        assert b > r


def test_transparency_and_orientation():
    im = Image.new("RGBA", (530, 610))
    ImageDraw.Draw(im).rectangle((410, 25, 489, 204), fill="green")
    assert ad.decode(encoded(im)).size == (80, 180)
    buf = io.BytesIO()
    meta = Image.Exif()
    meta[274] = 6
    Image.new("RGB", (640, 480)).save(buf, "JPEG", exif=meta)
    assert ad.decode(buf.getvalue()).size == (480, 640)


@pytest.mark.parametrize(
    "data",
    [
        b"broken",
        encoded(Image.new("RGBA", (40, 40))),
        encoded(Image.new("RGB", (8, 8))),
    ],
)
def test_bad_upload_never_publishes(data, tmp_path):
    with pytest.raises(ValueError):
        ad.render(data, ("", "", ""), tmp_path)
    assert not list(tmp_path.glob("*.mp4"))


def test_music_length(tmp_path):
    path = tmp_path / "ad.wav"
    ad.soundtrack(path)
    with wave.open(str(path)) as track:
        assert track.getnchannels() == 2
        assert track.getnframes() * ad.FPS == track.getframerate() * ad.FRAMES


@pytest.mark.parametrize("style", list(ad.STYLES))
def test_all_product_styles(style):
    im = Image.new("RGB", (1080, 1920), "#355285")
    captions = ad.titles("MẪU", ad.STYLES[style].detail, "Khám phá ngay", style)
    for frame in (75, 211, 370, 610):
        shot = ad.frame(
            frame, im, [(540, 960)] * 3, captions, style, ad.decoration(style)
        )
        assert shot.size == im.size
        assert shot.getbbox() is not None


@pytest.mark.parametrize(
    "response,expected",
    [
        ('{"category":"drink"}', "drink"),
        ('{"category":"unlisted"}', "studio"),
        ("invalid", "studio"),
        (None, "studio"),
    ],
)
def test_local_classifier_allowlist_and_fallback(response, expected, monkeypatch):
    from vn import product_styles as styles

    def request(self, endpoint, payload):
        assert endpoint == "generate"
        assert payload["images"] and payload["stream"] is False
        if response is None:
            raise TimeoutError
        return {"response": response}

    monkeypatch.setattr(styles.Analyzer, "request", request)
    assert styles.recognize(Image.new("RGB", (620, 400)))[0] == expected


def test_manual_selection_and_auto_copy(monkeypatch, tmp_path):
    from webui.features import product_ad as ui

    def fake_render(data, lines, output, progress, *, style):
        return (lines, style)

    monkeypatch.setattr(ad, "render", fake_render)
    monkeypatch.setattr(ui, "recognize", lambda im: ("sport", "AI"))
    job = ui._start(b"", ("", None, "X"), tmp_path, "auto", None, None)
    assert job["result"].result(timeout=5) == (
        ("", ad.STYLES["sport"].detail, "X"),
        "sport",
    )
    job = ui._start(b"", ("A", "", "B"), tmp_path, "home", None, None)
    assert job["result"].result(timeout=5) == (("A", "", "B"), "home")
