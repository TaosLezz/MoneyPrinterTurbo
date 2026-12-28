import json
from types import SimpleNamespace

from vn import storage_space as space


def test_disk_warning(monkeypatch, tmp_path):
    monkeypatch.setattr(
        space.shutil, "disk_usage", lambda _: SimpleNamespace(free=29 * 2**30)
    )
    assert "30 GB" in space.low_space(tmp_path)
    assert not space.low_space(tmp_path, threshold=29)


def test_only_verified_scratch_is_cleaned(tmp_path):
    job = "20261227-171717-123abc"
    cache = tmp_path / "runs" / job
    project = "vi-ab12"
    rev = "a" * 32
    spec = cache / project / "revisions" / rev / "spec.json"
    spec.parent.mkdir(parents=True)
    out = tmp_path / f"Video-{job}.mp4"
    out.write_bytes(b"final")
    scratch = cache / ("a" * 24 + ".mp4")
    scratch.write_bytes(b"raw")
    kept = cache / "accepted-user.wav"
    kept.write_bytes(b"voice")
    shared = tmp_path / "studio"
    shared.mkdir()
    assert space.clean_run(shared, out, tmp_path) == 0
    assert space.clean_run(cache, out, tmp_path) == 0
    record = tmp_path / "web_jobs" / (job + ".library.json")
    record.parent.mkdir()
    record.write_text(
        json.dumps(
            dict(
                output=space.digest(out),
                project=project,
                render=dict(revision=rev),
                story=dict(scenes=[{}]),
            )
        )
    )
    sha = space.digest(scratch)
    asset = cache / project / "assets" / sha
    asset.parent.mkdir()
    ref = dict(sha256=sha)
    spec.write_text(json.dumps(dict(scenes=[dict(audio=ref, footage=ref)])))
    assert space.clean_run(cache, out, tmp_path) == 0
    asset.write_bytes(scratch.read_bytes())
    out.write_bytes(b"changed")
    assert space.clean_run(cache, out, tmp_path) == 0
    out.write_bytes(b"final")
    assert space.clean_run(cache, out, tmp_path) == 3
    assert asset.exists() and kept.exists() and out.exists() and record.exists()
    assert not scratch.exists()
    assert space.clean_run(cache, out, tmp_path) == 0
