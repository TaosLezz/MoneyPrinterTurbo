"""Media roots added for the classic outputs, library ids, thumbs and peaks routes."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.controllers import studio
from app.studio import media, thumbs
from app.studio.errors import StudioError


@pytest.fixture
def roots(tmp_path, monkeypatch):
    vn_home = tmp_path / "vn"
    monkeypatch.setitem(media.ROOTS, "vn-outputs", lambda: vn_home / "outputs")
    monkeypatch.setitem(media.ROOTS, "bgm-user", lambda: tmp_path / "bgm")
    monkeypatch.setitem(media.ROOTS, "fonts", lambda: tmp_path / "resource" / "fonts")
    monkeypatch.setenv("MPT_CREATIVE_HOME", str(tmp_path / "creative"))
    monkeypatch.delenv("MPT_STUDIO_TOKEN", raising=False)
    for folder in ("outputs", "web_jobs", "voice-profiles/abc", "trends", "bgm",
                   "resource/fonts", "resource/songs"):
        (tmp_path / ("vn/work/" + folder if folder in ("web_jobs", "voice-profiles/abc", "trends")
                     else folder)).mkdir(parents=True, exist_ok=True)
    (vn_home / "outputs").mkdir(parents=True, exist_ok=True)
    return tmp_path


@pytest.fixture
def client(roots):
    app = FastAPI()
    app.add_exception_handler(StudioError, studio.error_response)
    app.include_router(studio.build())
    return TestClient(app, base_url="http://127.0.0.1")


def test_vietnamese_outputs_are_served(roots, client):
    (roots / "vn/outputs" / "Video-1.mp4").write_bytes(b"0" * 20)
    response = client.get("/api/v1/studio/media/vn-outputs/Video-1.mp4")
    assert response.status_code == 200 and response.headers["content-type"] == "video/mp4"


def test_audio_only_roots_refuse_other_types(roots):
    (roots / "bgm" / "song.txt").write_text("x")
    (roots / "bgm" / "song.mp3").write_bytes(b"ID3" + b"0" * 10)
    with pytest.raises(StudioError):
        media.kind_and_mime(media.resolve("bgm-user", "song.txt"), "bgm-user")
    assert media.kind_and_mime(media.resolve("bgm-user", "song.mp3"), "bgm-user")[1] == "audio/mpeg"


def test_fonts_only_from_font_root(roots):
    (roots / "resource/fonts" / "Arial.ttf").write_bytes(b"\x00\x01\x00\x00" + b"0" * 10)
    ref = media.ref("fonts", "Arial.ttf")
    assert ref.mime == "font/ttf" and ref.kind == "file"
    (roots / "resource/fonts" / "a.mp4").write_bytes(b"0")
    with pytest.raises(StudioError):
        media.kind_and_mime(media.resolve("fonts", "a.mp4"), "fonts")


def test_json_is_refused_outside_known_roots(roots):
    (roots / "bgm" / "data.json").write_text("{}")
    with pytest.raises(StudioError):
        media.kind_and_mime(media.resolve("bgm-user", "data.json"), "bgm-user")


def test_ref_path_finds_the_root(roots):
    target = roots / "vn/outputs" / "Chào.mp4"
    target.write_bytes(b"0" * 5)
    item = media.ref_path(target)
    assert item.url.startswith("/api/v1/studio/media/vn-outputs/") and item.name == "Chào.mp4"
    with pytest.raises(StudioError):
        media.ref_path(roots / "elsewhere.mp4")


def test_head_has_no_duplicate_operation_id(roots, client):
    schema = client.app.openapi() if hasattr(client.app, "openapi") else None  # noqa: F841
    from app.asgi import app as real_app

    ids = []
    for path, methods in real_app.openapi()["paths"].items():
        for method, op in methods.items():
            if "operationId" in op:
                ids.append(op["operationId"])
    assert len(ids) == len(set(ids)), [i for i in ids if ids.count(i) > 1]


def test_library_asset_route_uses_store(roots, client, monkeypatch):
    target = roots / "vn/outputs" / "Video-7.mp4"
    target.write_bytes(b"0" * 30)

    class FakeStore:
        def file(self, asset):
            return target if asset == "abcdef12" else None

    monkeypatch.setattr(media, "library_store", lambda: FakeStore())
    assert client.get("/api/v1/studio/media/library/abcdef12").status_code == 200
    assert client.head("/api/v1/studio/media/library/abcdef12").status_code == 200
    assert client.get("/api/v1/studio/media/library/ffffffff").status_code == 404
    assert client.get("/api/v1/studio/media/library/../../x").status_code in (404, 400)


def test_peaks_route_refuses_images(roots, client):
    (roots / "vn/outputs" / "pic.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 10)
    assert client.get("/api/v1/studio/media/peaks/vn-outputs/pic.png").status_code == 415


def test_peaks_of_a_library_asset(roots, client, monkeypatch):
    sound = roots / "bgm" / "sea.mp3"
    sound.write_bytes(b"0" * 30)

    class FakeStore:
        def file(self, asset):
            return sound if asset == "abcdef12" else None

    monkeypatch.setattr(media, "library_store", lambda: FakeStore())
    monkeypatch.setattr(thumbs, "peaks", lambda source, n: [0.5] * n if source == sound else [])
    answer = client.get("/api/v1/studio/media/peaks/library/abcdef12?n=50")
    assert answer.status_code == 200 and answer.json() == [0.5] * 50
    assert client.get("/api/v1/studio/media/peaks/library/ffffffff").status_code == 404
