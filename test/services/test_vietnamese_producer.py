import json
from types import SimpleNamespace

import pytest

from vn import producer


def test_admission_requires_two_consecutive_idle_samples(monkeypatch):
    samples = iter([True, False, True, True])
    monkeypatch.setattr(producer, "gpu_ready", lambda: next(samples))
    monkeypatch.setattr(producer.time, "sleep", lambda _: None)
    producer.wait_gpu()
    assert list(samples) == []
    with pytest.raises(TimeoutError):
        producer.wait_gpu(0)


@pytest.mark.parametrize("gpu,other,expected", [
    ("8000, 1", "12345", False),
    ("8000, 1", "", True),
    ("5000, 1", "", False),
    ("8000, 55", "", False),
])
def test_does_not_take_busy_gpu(monkeypatch, gpu, other, expected):
    monkeypatch.setattr(producer.shutil, "which", lambda _: "nvidia-smi")
    samples = iter([gpu, other])
    monkeypatch.setattr(producer.subprocess, "check_output", lambda *a, **kw: next(samples))
    assert producer.gpu_ready() == expected


def test_memory_matches_voice_and_style_and_ignores_incomplete(tmp_path):
    log = tmp_path / "20261227-1.log"
    manifest = dict(story=dict(speaker="QA", review=True), originals=["x", "x"])
    log.with_suffix(".library.json").write_text(json.dumps(manifest))
    assert producer.history(tmp_path, "QA", True) == []
    rows = [dict(review=True, mix=dict(errors=0)), dict(review=False, mix=dict(errors=0))]
    log.with_suffix(".qc.json").write_text(json.dumps(rows))
    assert producer.history(tmp_path, "QA", False) == []
    assert producer.history(tmp_path, "Z", True) == []
    row, = producer.history(tmp_path, "v3:QA", True)
    assert row["warnings"] == [1] and row["mix_errors"] == 0 and row["repeats"] == 1
    assert len(producer.history(tmp_path, "QA", True)) == 1


def test_hermes_isolated(monkeypatch):
    monkeypatch.setenv("MPT_HERMES_PYTHON", "fake")
    monkeypatch.setenv("MPT_VN_API_KEY", "secret")
    def call(cmd, **kw):
        assert kw["input"] == "test topic"
        assert "MPT_VN_API_KEY" not in kw["env"]
        assert kw["cwd"] == kw["env"]["HERMES_HOME"]
        return SimpleNamespace(stdout='RESULT "Use a short closing sentence"', returncode=0)
    monkeypatch.setattr(producer.subprocess, "run", call)
    assert producer.advice("test topic").startswith("Use")
    monkeypatch.setattr(producer.subprocess, "run", lambda *a, **kw: SimpleNamespace(stdout="", returncode=1))
    with pytest.raises(RuntimeError):
        producer.advice("test topic")
