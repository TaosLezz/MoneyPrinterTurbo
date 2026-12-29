"""Proofs for the security review of the Studio backend (docs/migration/SECURITY_REVIEW.md)."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.controllers import studio
from app.studio import media
from app.studio.errors import StudioError


@pytest.fixture
def home(tmp_path, monkeypatch):
    creative = tmp_path / "creative"
    (creative / "videos").mkdir(parents=True)
    monkeypatch.setenv("MPT_CREATIVE_HOME", str(creative))
    return creative


def _client(base_url):
    app = FastAPI()
    app.add_exception_handler(StudioError, studio.error_response)
    app.include_router(studio.build())
    return TestClient(app, base_url=base_url)


def test_rebinding_host_refused_even_with_launch_token_configured(home, monkeypatch):
    monkeypatch.setenv("MPT_STUDIO_TOKEN", "launch-token-123456")
    (home / "videos" / "a.mp4").write_bytes(b"0" * 10)
    response = _client("http://evil.example").get("/api/v1/studio/media/creative-videos/a.mp4")
    assert response.status_code == 403, response.text
    assert "launch-token" not in response.text


def test_launch_token_still_accepted_from_loopback(home, monkeypatch):
    monkeypatch.setenv("MPT_STUDIO_TOKEN", "launch-token-123456")
    (home / "videos" / "a.mp4").write_bytes(b"0" * 10)
    response = _client("http://127.0.0.1").get(
        "/api/v1/studio/media/creative-videos/a.mp4", headers={"x-studio-token": "launch-token-123456"})
    assert response.status_code == 200


@pytest.mark.parametrize("rel", [
    "NUL", "nul.mp4", "a.mp4::$DATA", "a.mp4:Zone.Identifier", "..%5Cx.mp4", "..\\x.mp4",
    "sub/../../x.mp4", "CON/a.mp4",
])
def test_windows_tricks_refused(home, rel):
    (home.parent / "x.mp4").write_bytes(b"0")
    with pytest.raises(StudioError) as caught:
        media.resolve("creative-videos", rel)
    assert caught.value.status in (400, 404)


def test_symlink_out_of_root_refused(home, tmp_path):
    outside = tmp_path / "outside.mp4"
    outside.write_bytes(b"0" * 10)
    link = home / "videos" / "link.mp4"
    try:
        link.symlink_to(outside)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks not available")
    with pytest.raises(StudioError):
        media.resolve("creative-videos", "link.mp4")


def test_svg_and_html_never_served_from_media_roots(home):
    (home / "videos" / "x.svg").write_text("<svg onload=alert(1)/>")
    (home / "videos" / "x.html").write_text("<script>1</script>")
    for name in ("x.svg", "x.html"):
        with pytest.raises(StudioError):
            media.kind_and_mime(media.resolve("creative-videos", name), "creative-videos")


def test_upload_meta_write_is_atomic_no_temp_left(tmp_path, monkeypatch):
    from app.studio import uploads
    import io
    from PIL import Image

    monkeypatch.setattr(uploads, "storage_root", lambda: tmp_path / "data")
    buffer = io.BytesIO()
    Image.new("RGB", (8, 8)).save(buffer, "PNG")
    buffer.seek(0)
    record = uploads.store("product_photo", "a.png", buffer)
    names = {p.name for p in uploads.upload_root().iterdir()}
    assert not any(n.endswith(".tmp") or n.endswith(".part") for n in names)
    assert uploads.load(record["id"])["purpose"] == "product_photo"
