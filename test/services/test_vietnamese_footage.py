from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

pytest.importorskip("scipy")  # part of the speech Python, not of the app's packages
from vn import footage, plan, run


def test_setting_precedes_incidental_actions():
    texts = ["Thiên văn • Vệt sáng", "Đại dương • Cá", "Robot công nghiệp • Robot"]
    assert plan.topic_pool(
        "Robot lặn dưới biển lần theo vệt sáng", texts, np.array([0.9, 0.2, 0.7])
    ) == [1]
    assert not footage.marine("Robot công nghiệp trong nhà máy")


def test_local_reel_filters_unavailable_and_unrelated_shots(tmp_path):
    folder = tmp_path / "S-Coral" / "MP4"
    folder.mkdir(parents=True)
    shot = folder / "S06-rov.mp4"
    shot.touch()
    (tmp_path / "NZ-Catalog.csv").write_text(
        "Clip,Nội dung,Ghi công\n"
        "S06-rov.mp4,Đèn tàu lặn chiếu vào san hô,NOAA Ocean Exploration\n"
        "S03-missing.mp4,Rạn san hô,NOAA Ocean Exploration\n"
        "N01-space.mp4,Bầu trời,NASA\n",
        encoding="utf8",
    )
    wreck = tmp_path / "V-Shipwreck" / "MP4"
    wreck.mkdir(parents=True)
    (wreck / "V01.mp4").touch()
    with (tmp_path / "NZ-Catalog.csv").open("a", encoding="utf8") as f:
        f.write("V01.mp4,Mũi tàu trong ánh đèn,NOAA Ocean Exploration\n")
    rows = footage.marine_rows("Rạn san hô", tmp_path)
    assert [row[0] for row in rows] == [shot]
    assert footage.light_context("robot lặn thấy vệt sáng ở san hô", rows)
    assert not footage.light_context("robot lặn thấy san hô tự phát sáng", rows)
    assert not footage.marine_rows("Thiên văn", tmp_path)
    assert not footage.marine_rows("san hô", tmp_path / "missing")


def test_subject_bonus_and_no_false_substring():
    clips = [(Path("T01.mp4"), "Cá cần câu", ""), (Path("S05.mp4"), "San hô", "")]
    assert np.argmax(footage.bonuses("Cận cảnh rạn san hô", clips)) == 1
    assert footage.bonuses("các con tàu", clips) == [0, 0]


def test_retry_same_text_before_rewriting(monkeypatch):
    calls = []

    def takes(options, speaker, frames, seed):
        calls.append((options, seed))
        return {} if len(calls) == 1 else {0: ["fresh"]}

    monkeypatch.setattr(run, "replacement_takes", takes)
    monkeypatch.setattr(
        run,
        "try_mix",
        lambda s, p, r, stats, *args: (s, ["fresh"], [dict(review=False)], stats),
    )
    _, paths, reports, _ = run.repair_export(
        dict(review=True),
        ["old"],
        [dict(expected="Lời cũ", review=True)],
        dict(frames=[120]),
        None,
        [],
        "test",
        SimpleNamespace(voice="v3:Quỳnh Anh"),
    )
    assert paths == ["fresh"] and not reports[0]["review"]
    assert calls == [({0: ["Lời cũ"]}, 812), ({0: ["Lời cũ"]}, 837)]


def test_light_reveal_is_grounded_in_available_photography():
    topic = "Robot lặn lần theo vệt sáng giữa cá và san hô"
    rows = [(Path("S06-rov.mp4"), "Đèn tàu lặn", ""), (Path("T01.mp4"), "Cá", "")]
    basis = footage.light_context(topic, rows)
    assert footage.light_sequence(topic, 6, rows) == [
        "robot",
        "cá",
        "san hô",
        "robot",
        "đèn pha",
        "san hô",
    ]
    with pytest.raises(ValueError):
        footage.constrain_conclusion(
            ["Đèn pha đổi hướng.", "Vệt sáng dẫn đường về."], basis
        )
    footage.constrain_conclusion(["Đèn pha đổi hướng.", "Ánh đèn lướt qua rạn."], basis)
    assert not footage.light_sequence("Robot lặn xem san hô phát sáng.", 6, rows)


def test_single_mention_keeps_fish_even_when_embedded_scores_favor_robot(monkeypatch):
    rows = [
        (Path("T01.mp4"), "Đại dương • Cá", "NOAA"),
        (Path("W04.mp4"), "Đại dương • Đèn pha robot", "NOAA"),
        (Path("W03.mp4"), "Đại dương • Robot", "NOAA"),
    ]
    monkeypatch.setattr(footage, "marine_rows", lambda topic: rows)
    monkeypatch.setattr(
        plan,
        "embed_groups",
        lambda *groups: (
            np.array([[0.0], [1.0], [0.8]]),
            np.ones((2, 1)),
            np.ones((1, 1)),
        ),
    )
    paths, _ = plan.search(
        dict(
            title="Robot lặn giữa đàn cá",
            scenes=[
                dict(visual="Robot", narration="Cá bơi sát robot."),
                dict(visual="Đèn", narration="Đèn pha trên robot."),
            ],
        )
    )
    assert paths[0] == Path("T01.mp4")


def test_repeated_mentions_do_not_lose_the_secondary_subject():
    clips = [(Path(name), name, "") for name in ("S01", "S02", "W03", "W04", "T01")]
    story = dict(
        title="Robot lặn giữa đàn cá và san hô",
        scenes=[
            dict(narration="Robot bơi gần đàn cá."),
            dict(narration="Robot bật đèn."),
            dict(narration="Đàn cá bên san hô."),
            dict(narration="Rạn san hô."),
        ],
    )
    scores = np.array(
        [
            [1.0, 0.0, 1.0, 0.0, 0.0],
            [0.0, 0.0, 1.0, 1.0, 0.0],
            [1.0, 1.0, 0.0, 0.0, 0.0],
            [1.0, 1.0, 0.0, 0.0, 0.0],
        ]
    )
    footage.cover_subjects(scores, clips, story)
    chosen = plan.match_shots(scores, list(range(len(clips))))
    assert 4 in (chosen[0], chosen[2])
    assert {clips[i][0].name[0] for i in chosen} == {"T", "W", "S"}


def test_grounded_edits_keep_duration_and_explain_the_moving_light():
    rows = [(Path("S06.mp4"), "Đèn tàu lặn chiếu lên san hô", "NOAA")]
    basis = footage.light_context("Robot lặn bên san hô và vệt sáng", rows)
    lines = [
        "Tại sao vệt sáng di chuyển dưới biển? Rạn san hô màu xanh lục. Cá bơi qua.",
        "Ánh đèn pha chiếu vào những nhánh nhỏ bên dưới. Chân trời tối dần khi robot dừng lại.",
    ]
    result, edits = footage.ground_observations(lines, basis, rows)
    assert "xanh lục" not in result[0]
    assert result[1].endswith(basis["effect"])
    assert [e["id"] for e in edits] == [2, 5]
    assert footage.ground_observations(lines, None, rows) == (lines, [])
