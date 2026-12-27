import numpy as np
import pytest
from vn import continuity as flow, review


def tone(hz=200, seconds=1):
    return 0.18 * np.sin(2 * np.pi * hz * np.arange(round(24000 * seconds)) / 24000)


def profile(hz):
    x = tone(hz)
    return flow.profile(x, review.analyze(x, "Một câu ngắn."))


def test_pitch_jump_and_silence():
    p = profile(200)
    assert p["hz"] == pytest.approx(200, abs=5)
    assert flow.transition(p, p)["flags"] == []
    assert "Cao độ" in flow.transition(p, profile(310))["flags"]
    assert flow.transition({}, p)["flags"]
    assert not flow.profile(np.zeros(24000), dict(start=0, end=1))


def test_joint_selection_looks_ahead_but_never_prefers_missing_words():
    def take(hz, errors=0, source=None):
        q = dict(errors=errors, review=False, profile=profile(hz), continuous=source)
        return (None, None, q, q)

    assert flow.select([[take(310), take(200)], [take(200)]]) == [1, 0]
    assert flow.select([[take(310), take(200, 1)], [take(200)]]) == [0, 0]
    assert flow.select(
        [[take(200), take(200, source="x")], [take(200, source="x")]]
    ) == [1, 0]


def test_split_requires_word_alignment_and_silence():
    x = np.r_[tone(), np.zeros(7200), tone()]
    lines = ["Tôi về rồi.", "Bạn thấy chưa?"]
    vi = []
    for i, word in zip([1, 18, 35, 65, 80, 96], "tôi về rồi bạn thấy chưa".split()):
        vi.extend([[i, word, 0.98], [i + 1, "|", 0.96]])
    clips = flow.split_take(x, lines, dict(vi=vi))
    assert len(clips) == 2 and np.array_equal(np.concatenate(clips), x)
    assert clips[0][-1] == clips[1][0] == 0
    with pytest.raises(ValueError):
        flow.split_take(x, lines, {})
    with pytest.raises(ValueError):
        flow.split_take(tone(200, 2.3), lines, dict(vi=vi))


def test_prosody_carries_voice_and_respects_ending():
    info = dict(profile=profile(270), parts=["Nhưng sao thế?", "Ta đã về."])
    plan = flow.direction(info, profile(180), 1, 2)
    assert plan[0]["pitch"] < flow.direction(info, None, 1, 2)[0]["pitch"]
    assert plan[0]["focus"] and plan[0]["gain"] > 0
    assert plan[-1]["pace"] < 1 and plan[-1]["pitch"] < 0


def test_paired_narration_handles_missing_boundary(tmp_path, monkeypatch):
    def worker(kind, data, *args):
        if kind == "phones":
            return [{} for _ in data]

    def key(*args):
        return "clip"

    assert (
        flow.continuous(
            ["Một câu.", "Hai câu."],
            "Ly",
            worker,
            tmp_path,
            key,
            lambda p: "v",
            None,
            lambda p: tone(),
        )
        == {}
    )
