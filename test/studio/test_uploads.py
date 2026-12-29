"""Uploads: purposes, limits, content checks, ids, delete, clean-up. Offline, under tmp_path."""

import io
import os
import subprocess
import time

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from app.controllers import studio
from app.studio import uploads
from app.studio.errors import StudioError


@pytest.fixture
def root(tmp_path, monkeypatch):
    base = tmp_path / "data"
    monkeypatch.setattr(uploads, "storage_root", lambda: base)
    monkeypatch.delenv("MPT_STUDIO_TOKEN", raising=False)
    monkeypatch.setenv("MPT_CREATIVE_HOME", str(tmp_path / "creative"))
    return base


@pytest.fixture
def client(root):
    app = FastAPI()
    app.add_exception_handler(StudioError, studio.error_response)
    app.include_router(studio.build())
    return TestClient(app, base_url="http://127.0.0.1")


def _png(width=40, height=30) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), (200, 30, 30)).save(buffer, "PNG")
    return buffer.getvalue()


def _wav(seconds=0.5) -> bytes:
    rate = 8000
    frames = int(rate * seconds)
    data = b"\x00\x10" * frames
    header = (b"RIFF" + (36 + len(data)).to_bytes(4, "little") + b"WAVEfmt "
              + (16).to_bytes(4, "little") + (1).to_bytes(2, "little") + (1).to_bytes(2, "little")
              + rate.to_bytes(4, "little") + (rate * 2).to_bytes(4, "little")
              + (2).to_bytes(2, "little") + (16).to_bytes(2, "little")
              + b"data" + len(data).to_bytes(4, "little"))
    return header + data


def test_image_upload_roundtrip(client, root):
    response = client.post("/api/v1/studio/uploads/product_photo",
                           files={"file": ("Sản phẩm mới.png", _png(), "image/png")})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["purpose"] == "product_photo"
    assert body["original_name"] == "Sản phẩm mới.png"
    assert len(body["id"]) == 32 and "/" not in body["id"]
    assert body["media"]["kind"] == "image"
    assert "Sản phẩm mới" not in body["media"]["url"]  # name never becomes the id
    assert str(root) not in response.text
    served = client.get(body["media"]["url"])
    assert served.status_code == 200 and served.headers["content-type"].startswith("image/png")


def test_content_must_match_extension(client):
    response = client.post("/api/v1/studio/uploads/product_photo",
                           files={"file": ("fake.png", b"not a png at all", "image/png")})
    assert response.status_code == 415
    assert response.json()["data"]["code"] == "upload_type_refused"


def test_extension_must_be_allowed_for_purpose(client):
    response = client.post("/api/v1/studio/uploads/subtitle",
                           files={"file": ("a.png", _png(), "image/png")})
    assert response.status_code == 415


def test_unknown_purpose_is_not_found(client):
    response = client.post("/api/v1/studio/uploads/font",
                           files={"file": ("a.ttf", b"\x00\x01\x00\x00", "font/ttf")})
    assert response.status_code == 404


def test_size_limit_is_enforced_while_streaming(client, monkeypatch):
    monkeypatch.setitem(uploads.PURPOSES, "subtitle", uploads.Purpose(
        "subtitle", 100, frozenset({".srt"}), "Phụ đề"))
    response = client.post("/api/v1/studio/uploads/subtitle",
                           files={"file": ("a.srt", b"1\n00:00:00,000 --> 00:00:01,000\n" + b"x" * 500,
                                           "text/plain")})
    assert response.status_code == 413
    assert response.json()["data"]["code"] == "upload_too_large"


def test_subtitle_must_be_utf8(client):
    good = client.post("/api/v1/studio/uploads/subtitle",
                       files={"file": ("ok.srt", "Xin chào\n".encode("utf-8"), "text/plain")})
    assert good.status_code == 200, good.text
    bad = client.post("/api/v1/studio/uploads/subtitle",
                      files={"file": ("bad.srt", b"\xff\xfe\x00bad", "text/plain")})
    assert bad.status_code in (415, 422)


def test_glb_magic_is_checked(client):
    response = client.post("/api/v1/studio/uploads/model_3d",
                           files={"file": ("m.glb", b"glTF" + b"\x02\x00\x00\x00" * 8, "model/gltf-binary")})
    assert response.status_code == 200, response.text
    assert response.json()["media"]["mime"] == "model/gltf-binary"


def test_audio_is_probed_when_ffmpeg_exists(client):
    from app.studio import thumbs

    if thumbs._ffprobe() is None:
        pytest.skip("ffprobe not installed")
    response = client.post("/api/v1/studio/uploads/voiceover",
                           files={"file": ("loi.wav", _wav(), "audio/wav")})
    assert response.status_code == 200, response.text
    assert response.json()["media"]["kind"] == "audio"


def test_delete_removes_files_and_second_delete_is_404(client, root):
    body = client.post("/api/v1/studio/uploads/product_photo",
                       files={"file": ("a.png", _png(), "image/png")}).json()
    assert client.delete(f"/api/v1/studio/uploads/{body['id']}").status_code == 204
    assert not any(p.name.startswith(body["id"]) for p in uploads.upload_root().iterdir())
    assert client.delete(f"/api/v1/studio/uploads/{body['id']}").status_code == 404


def test_bad_ids_never_touch_the_disk(client):
    assert client.delete("/api/v1/studio/uploads/..%2F..%2Fetc").status_code == 404
    assert client.delete("/api/v1/studio/uploads/" + "a" * 32 + "x").status_code == 404


def test_resolve_upload_checks_purpose(client):
    body = client.post("/api/v1/studio/uploads/product_photo",
                       files={"file": ("a.png", _png(), "image/png")}).json()
    path = uploads.resolve_upload(body["id"], "product_photo")
    assert path.is_file() and path.parent == uploads.upload_root()
    with pytest.raises(StudioError) as caught:
        uploads.resolve_upload(body["id"], "bgm")
    assert caught.value.status == 400


def test_cleanup_removes_only_old_files_inside_uploads(root):
    folder = uploads.upload_root()
    old = folder / ("a" * 32 + ".png")
    fresh = folder / ("b" * 32 + ".png")
    old.write_bytes(b"x")
    fresh.write_bytes(b"x")
    outside = root / "keep.txt"
    outside.write_text("keep")
    past = time.time() - 49 * 3600
    os.utime(old, (past, past))
    assert uploads.cleanup() == 1
    assert not old.exists() and fresh.exists() and outside.exists()


def test_display_name_keeps_unicode_and_drops_folders():
    assert uploads.safe_display_name("C:\\Users\\An\\Lời đọc.mp3") == "Lời đọc.mp3"
    assert uploads.safe_display_name("../../etc/passwd") == "passwd"
    assert uploads.safe_display_name("") == "file"


def test_bmp_product_photo_accepted(client):
    buffer = io.BytesIO()
    Image.new("RGB", (16, 16), (1, 2, 3)).save(buffer, "BMP")
    response = client.post("/api/v1/studio/uploads/product_photo",
                           files={"file": ("sp.bmp", buffer.getvalue(), "image/bmp")})
    assert response.status_code == 200, response.text


def test_avif_accepted_or_refused_with_sentence(client):
    from PIL import features

    buffer = io.BytesIO()
    Image.new("RGB", (16, 16)).save(buffer, "AVIF") if features.check("avif") else None
    data = buffer.getvalue() or (b"\x00\x00\x00\x18ftypavif" + b"\x00" * 64)
    response = client.post("/api/v1/studio/uploads/product_photo",
                           files={"file": ("sp.avif", data, "image/avif")})
    if features.check("avif"):
        assert response.status_code == 200, response.text
    else:
        assert response.status_code == 415
        assert response.json()["data"]["code"] == "avif_unsupported"
