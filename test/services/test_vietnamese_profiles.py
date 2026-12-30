import json
import numpy as np
import pytest

pytest.importorskip("scipy")  # part of the speech Python, not of the app's packages
from vn import profiles, continuity, run


def test_normalized_voice_is_shared_and_immutable(tmp_path, monkeypatch):
    monkeypatch.setattr(profiles, "PROFILES", tmp_path)
    key = profiles.save(b"wave", "Lan", "Xin chào")
    assert profiles.save(b"wave", "Lan", "Xin chào") == key
    assert profiles.save(b"wave", "Lan", "Hẹn gặp lại") != key
    for prefix in profiles.ENGINES:
        assert prefix+key in profiles.labels()
        path, info = profiles.load(prefix+key)
        assert info["text"] == "Xin chào"
    path.write_bytes(b"changed")
    with pytest.raises(ValueError):
        profiles.load("f5:"+key)


@pytest.mark.parametrize("name", ["v3:ref-../../foo", "f5:xx", "f5:/tmp/private"])
def test_bad_profile_path(name):
    with pytest.raises(ValueError):
        profiles.load(name)


def test_verification_threshold_and_selection():
    x = np.arange(192)
    assert profiles.similarity(x, x*3) == 1
    with pytest.raises(ValueError):
        profiles.similarity(x, x*0)
    rows = [dict(review=False, errors=0, reasons=[]) for _ in range(3)]
    profiles.annotate(rows, [0.2, 0.58, 0.91])
    assert rows[0]["review"] and rows[0]["retry"] and not rows[1]["review"]
    assert continuity.select([[(None, None, q, q) for q in rows]]) == [2]


def test_profile_reset_after_error(monkeypatch, tmp_path):
    monkeypatch.setattr(run, "WORK", tmp_path)
    (tmp_path/"model").mkdir()
    (tmp_path/"model/voices.json").write_text(json.dumps({"presets":{}}))
    voice = "f5:"+"a"*24
    monkeypatch.setattr(profiles, "labels", lambda: {voice: "Test"})
    def fail(*args):
        assert run._reference.get() == voice
        raise RuntimeError("abort")
    monkeypatch.setattr(run, "produce", fail)
    with pytest.raises(RuntimeError):
        run._main(["--voice", voice, "--story", "dummy.json"])
    assert run._reference.get() is None
