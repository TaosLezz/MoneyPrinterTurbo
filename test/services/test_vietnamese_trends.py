import datetime as dt
import time
import pytest

from vn import trends as t


def test_discovery_boundary():
    today = dt.date(2026, 12, 29)
    row = dict(upload_date="20261130", view_count=1000000)
    assert t.eligible(row, today)
    for update in (dict(view_count=999999), dict(upload_date="20261129"),
                   dict(upload_date="20261230"), dict(is_live=True)):
        assert not t.eligible(dict(row, **update), today)


def test_no_overlap_or_arbitrary_path():
    with pytest.raises(ValueError):
        t.folder("../outside")
    with pytest.raises(ValueError):
        t.evaluate("G9DkyVAv5PQ", 0, 5, 4, 5)


def test_approved_only(monkeypatch, tmp_path):
    monkeypatch.setattr(t, "BASE", tmp_path)
    labels = {"f5:a":"Ngọc Lan", "f5:b":"B", "f5:c":"C"}
    assert t.recommend("marvel", labels) == "f5:a"
    for name, genre, score in [("b", "Hành động", .80), ("c", "Hài", .9)]:
        t.save(tmp_path/name/"approved.json", dict(voice="f5:"+name, genre=genre,
               similarity=score, metrics={"rate":5, "pauses":1}))
    assert t.recommend("Marvel", labels) == "f5:b"
    assert t.recommend("phim hài", labels) == "f5:c"
    assert t.guide("f5:c")["tieng_giay"] == 5


def test_refresh_once(monkeypatch, tmp_path):
    monkeypatch.setattr(t, "BASE", tmp_path)
    monkeypatch.setattr(t, "INDEX", tmp_path/"index.json")
    calls = []
    def discover():
        calls.append(1)
        t.save(t.INDEX, {"updated":time.time()})
    monkeypatch.setattr(t, "discover", discover)
    t.refresh()
    t.refresh()
    assert calls == [1]


def test_busy_gpu_defers_scan(monkeypatch):
    from vn import producer
    monkeypatch.setattr(producer, "gpu_ready", lambda: False)
    monkeypatch.setattr(t, "refresh", lambda: pytest.fail("busy"))
    t.weekly()


def test_reject_bad_transcript(monkeypatch, tmp_path):
    monkeypatch.setattr(t, "BASE", tmp_path)
    key = "G9DkyVAv5PQ"
    t.save(t.folder(key)/"result.json", {"takes":[{"errors":1,"similarity":0.98}]})
    with pytest.raises(ValueError):
        t.enroll(key, "Hài")


def test_weekly_approved_only(monkeypatch, tmp_path):
    from vn import producer
    monkeypatch.setattr(t, "BASE", tmp_path)
    monkeypatch.setattr(t, "WORK", tmp_path)
    monkeypatch.setattr(producer, "gpu_ready", lambda: True)
    monkeypatch.setattr(t, "refresh", lambda: None)
    calls = []
    monkeypatch.setattr(t, "evaluate", lambda *args: calls.append(args))
    sample = dict(offsets=[0, 4, 5, 4], prompt="mẫu thử", text="lời mới")
    dest = t.folder("G9DkyVAv5PQ")
    t.save(dest/"input.json", sample)
    t.save(dest/"result.json", {"takes":[{"errors":0, "similarity":.85}]})
    (dest/"isolated.wav").touch()
    t.weekly()
    assert not calls
    t.save(dest/"approved.json", dict(sample=sample, similarity=.8))
    t.weekly()
    t.weekly()
    assert len(calls) == 1
    assert t.read(dest/"approved.json")["similarity"] == .85


def test_evaluate_publishes_two_distinct_clips(monkeypatch, tmp_path):
    monkeypatch.setattr(t, "BASE", tmp_path)
    key = "hAXJjIcnQi8"
    dest = t.folder(key)
    dest.mkdir()
    (dest / "isolated.wav").write_bytes(b"audio")
    monkeypatch.setattr(t.profiles, "normalize", lambda data, start, length: bytes([start]))

    def audition(stage):
        assert t.read(stage / "input.json")["offsets"] == [0, 5, 7, 4]
        t.save(stage / "result.json", {"id": key})
        (stage / "take-0.wav").write_bytes(b"take")

    monkeypatch.setattr(t, "invoke", audition)
    t.evaluate(key, 0, 5, 7, 4)
    assert (dest / "reference.wav").read_bytes() == bytes([0])
    assert (dest / "original.wav").read_bytes() == bytes([7])
    assert (dest / "take-0.wav").read_bytes() == b"take"
    assert t.read(dest / "result.json")["id"] == key
