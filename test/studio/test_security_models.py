"""Model and upload inputs and Blender argv (SECURITY_REVIEW round 2, item 5). Fakes only: nothing runs."""

import json
import struct

import pytest

from app.creative import models, render
from app.studio import uploads


def _glb(doc: dict, body: bytes = b"") -> bytes:
    raw = json.dumps(doc).encode()
    raw += b" " * (-len(raw) % 4)
    chunk = struct.pack("<II", len(raw), 0x4E4F534A) + raw
    total = 12 + len(chunk)
    return b"glTF" + struct.pack("<II", 2, total) + chunk


def test_glb_with_external_buffer_is_refused():
    data = _glb({"asset": {"version": "2.0"}, "buffers": [{"uri": "http://203.0.113.5/x.bin", "byteLength": 4}]})
    with pytest.raises(models.ModelError) as err:
        models.inspect(data)
    assert "bên ngoài" in str(err.value)


def test_glb_with_external_image_is_refused():
    data = _glb({"asset": {"version": "2.0"}, "images": [{"uri": "file:///etc/passwd"}]})
    with pytest.raises(models.ModelError):
        models.inspect(data)


def test_not_a_glb_is_refused():
    with pytest.raises(models.ModelError):
        models.inspect(b"<html>not a model</html>" * 10)


def test_oversize_model_is_refused(monkeypatch):
    monkeypatch.setattr(models, "MAX_BYTES", 100)
    with pytest.raises(models.ModelError):
        models.inspect(b"glTF" + b"\0" * 200)


def test_model_id_cannot_carry_a_path():
    assert "/" not in models.slug("../../etc/passwd") and "\\" not in models.slug("..\\..\\x")
    assert models.slug("../../etc/passwd").replace("_", "").isalnum()


def test_upload_display_name_keeps_no_folder():
    assert uploads.safe_display_name("../../secret/clip.mp4") == "clip.mp4"
    assert uploads.safe_display_name("C:\\Users\\x\\a.mp3") == "a.mp3"


def test_upload_magic_must_match_the_extension():
    assert uploads._sniff_ok(".glb", b"glTF" + b"\0" * 8)
    assert not uploads._sniff_ok(".glb", b"<html><script>")
    assert not uploads._sniff_ok(".png", b"<svg onload=alert(1)>")


def test_blender_argv_is_a_list_with_absolute_paths(tmp_path, monkeypatch):
    calls = []

    class FakeProc:
        def __init__(self, argv, **kw):
            calls.append((argv, kw))
            self.returncode = 0

        def wait(self, *a, **k):
            return 0

    monkeypatch.setattr(render, "blender", lambda: "/fake/blender")
    monkeypatch.setattr(render.subprocess, "Popen", FakeProc)
    monkeypatch.setattr(render, "RUNNER", tmp_path / "runner.py")
    frames = list(range(16))
    out = tmp_path / "out"
    out.mkdir()
    try:
        render._blender_run({"scene": "x"}, frames, out, 2, lambda *a, **k: None)
    except Exception:
        pass  # the fake process never writes frames; only the argv matters here
    assert calls, "no Blender process was started"
    for argv, kw in calls:
        assert isinstance(argv, list) and not kw.get("shell")
        after = argv[argv.index("--") + 1:]
        assert all(part.startswith("/") or part.startswith(str(tmp_path)) for part in after), after
        assert not any(part.startswith("-") for part in after)
