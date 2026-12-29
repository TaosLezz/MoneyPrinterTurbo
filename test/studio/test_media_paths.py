"""Path rules of the media service: what is refused, and what is served."""

import pytest

from app.studio import media
from app.studio.errors import StudioError


@pytest.mark.parametrize("rel", [
    "../secret.txt", "a/../b.txt", "/etc/passwd", "C:/x.txt", "C:x.txt", "\\\\server\\share\\a.txt",
    "a\\b.txt", "file.txt:stream", "CON.txt", "lpt1", ".env", "dir/.hidden.txt", "trailing./a.txt",
    "", "a\x00b.txt", "a//b.txt",
])
def test_refuses_unsafe_relative_paths(rel):
    with pytest.raises(StudioError) as caught:
        media.check_relative(rel)
    assert caught.value.status == 400


def test_serves_plain_relative_path(studio_home):
    (studio_home / "videos" / "t1").mkdir()
    (studio_home / "videos" / "t1" / "Chào bạn.mp4").write_bytes(b"0" * 10)
    ref = media.ref("creative-videos", "t1/Chào bạn.mp4")
    assert ref.kind == "video" and ref.mime == "video/mp4" and ref.size == 10
    assert ref.name == "Chào bạn.mp4"
    assert ref.url.startswith("/api/v1/studio/media/creative-videos/t1/")


def test_refuses_dangerous_extensions(studio_home):
    (studio_home / "videos" / "a.toml").write_text("x")
    (studio_home / "videos" / "b.html").write_text("x")
    for name in ("a.toml", "b.html"):
        with pytest.raises(StudioError) as caught:
            media.kind_and_mime(media.resolve("creative-videos", name))
        assert caught.value.status == 415


def test_unknown_root_is_not_found():
    with pytest.raises(StudioError) as caught:
        media.resolve("nope", "a.mp4")
    assert caught.value.status == 404


def test_symlink_inside_root_is_refused(studio_home, tmp_path):
    outside = tmp_path / "outside.txt"
    outside.write_text("secret")
    link = studio_home / "videos" / "link.txt"
    try:
        link.symlink_to(outside)
    except OSError:
        pytest.skip("symlinks not available here")
    with pytest.raises(StudioError):
        media.resolve("creative-videos", "link.txt")


def test_parse_range_variants():
    assert media.parse_range("bytes=0-99", 1000) == (0, 99)
    assert media.parse_range("bytes=900-", 1000) == (900, 999)
    assert media.parse_range("bytes=-100", 1000) == (900, 999)
    assert media.parse_range("bytes=0-5000", 1000) == (0, 999)
    assert media.parse_range("bytes=2000-", 1000) == "unsatisfiable"
    assert media.parse_range("bytes=0-1,5-6", 1000) is None
    assert media.parse_range(None, 1000) is None


def test_content_disposition_keeps_vietnamese_name():
    value = media.content_disposition("Chào bạn.mp4", inline=False)
    assert value.startswith("attachment;")
    assert "filename*=UTF-8''Ch%C3%A0o%20b%E1%BA%A1n.mp4" in value
    assert 'filename="Ch_o b_n.mp4"' in value
