import hashlib
import json
import shutil
import subprocess
import numpy as np
import pytest
from vn import reference as ref
from vn.reference_report import offline_html, pdf_report


def test_offline_only(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setenv("OPENAI_API_KEY", "test-private-marker")
    monkeypatch.setattr(shutil, "which", lambda x: x)
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *a, **kw: calls.append((a, kw))
        or subprocess.CompletedProcess([], 0, b""),
    )
    ref._tool("ffmpeg", tmp_path / "source.mp4", [])
    (args,), kwargs = calls[0]
    assert not kwargs.get("shell") and "OPENAI_API_KEY" not in kwargs["env"]
    assert args[args.index("-protocol_whitelist") + 1] == "file"
    assert "-n" in args and "-y" not in args
    assert kwargs["timeout"] > 0
    with pytest.raises(ValueError):
        ref.analyze(b"#EXTM3U\nhttps://example.org/movie.mp4")
    assert len(calls) == 1


def test_local_scope_and_verified_timing(tmp_path):
    name = "Video-20261227-123456-abcdef.mp4"
    src = tmp_path / name
    src.write_bytes(b"sample")
    side = tmp_path / "20261227-123456-abcdef.library.json"
    side.write_text(
        json.dumps(
            {
                "output": hashlib.sha256(b"sample").hexdigest(),
                "render": {"frames": [30, 60]},
            }
        )
    )
    with pytest.raises(ValueError):
        ref.read_local(tmp_path, tmp_path, "../" + name)
    _, record = ref.read_local(tmp_path, tmp_path, name)
    assert ref.boundaries(3, np.zeros(17), record) == ([0, 1, 3], True)
    assert not ref.boundaries(4, np.zeros(23), record)[1]
    src.write_bytes(b"changed")
    assert ref.read_local(tmp_path, tmp_path, name)[1] is None
    assert not ref.boundaries(3, np.zeros(17), {"render": {"frames": [-1, 91]}})[1]


def test_dark_cut_and_silence():
    delta = np.full(35, 0.01)
    delta[11] = 0.085
    assert ref.boundaries(6, delta, None) == ([0, 2, 6], False)
    assert ref.audio_metrics(None)[0] == {"present": False}
    signal = np.zeros(8000, dtype=np.float32)
    signal[4000:] = 0.25
    assert ref.audio_metrics(signal)[0]["pauses"] == [[0, 0.5]]
    assert ref.audio_metrics(np.zeros(80000))[0]["bpm_est"] is None


@pytest.mark.skipif(
    not all(shutil.which(x) for x in ("ffmpeg", "ffprobe")),
    reason="local FFmpeg required",
)
def test_no_audio_report(tmp_path):
    src = tmp_path / "private-user.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=black:s=128x96:d=2",
            "-c:v",
            "libx264",
            str(src),
        ],
        check=True,
    )
    result = ref.analyze(src.read_bytes())
    report, images, _ = result
    assert not report["audio"]["present"] and len(images) == 1
    assert "Rất tối" in report["shots"][0]["checks"]
    report["shots"][0]["checks"].append("<script>fail()</script>")
    html = offline_html(*result)
    assert (
        b"<script" not in html
        and b"private-user" not in html
        and b"default-src 'none'" in html
    )
    assert pdf_report(*result).startswith(b"%PDF")
    assert list(tmp_path.iterdir()) == [src]
