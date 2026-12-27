import json
from unittest.mock import Mock

import pytest

from vn import logic, plan, studio


@pytest.mark.parametrize(
    "review, installed, expected",
    [(True, True, "v3:Quỳnh Anh"), (False, True, "Ly"), (True, False, "Ly")],
)
def test_default_voice(review, installed, expected):
    assert (
        studio.default_voice(review, studio.TURBO_VOICES if installed else {})
        == expected
    )


def test_motion_and_viewpoint():
    lines = [
        "Nhóm chúng ta thức trắng cả đêm. Vệt sáng mờ ảo chạy ngang khung hình.",
        "Chúng tôi nhận ra chấm sáng. Vệt sáng xuất hiện ở vị trí cố định.",
    ]
    assert len(logic.flags(lines)) == 2
    assert not logic.flags(["Vệt sáng đứng yên. Sau đó vệt sáng di chuyển."])
    assert not logic.flags(
        ["Vệt sáng đứng yên? Tôi tưởng vệt sáng đứng yên. Vệt sáng di chuyển."]
    )


@pytest.fixture
def script():
    return [
        "Sao mặt hồ lại yên ắng thế? Chiếc thuyền đứng yên giữa mặt hồ. Cánh buồm hứng đầy gió.",
        "Chiếc thuyền di chuyển trên mặt hồ. Một sợi dây neo giữ thuyền lại. Nước khẽ vỗ mạn thuyền.",
    ]


def patch(sentence):
    return dict(id=4, against=2, reason="Hướng chuyển động", after=sentence)


def test_review_repairs_only_conflicting_sentence(script, tmp_path, monkeypatch):
    monkeypatch.setattr(plan.writer, "external", lambda: False)
    patch_data = patch("Chiếc thuyền nằm yên trên mặt hồ.")
    generate = Mock(
        side_effect=[
            dict(response="The anchor keeps the boat in place."),
            dict(
                response=json.dumps(
                    dict(
                        cause="Thuyền có dây neo.",
                        keyword="dây neo",
                        effect="Thuyền được giữ tại chỗ.",
                    )
                )
            ),
            dict(
                response=json.dumps(
                    dict(groups=[logic.phrases([s]) for s in script], tu_khoa="dây neo")
                )
            ),
            dict(response=json.dumps(dict(status="conflict", edits=[patch_data]))),
        ]
    )
    monkeypatch.setattr(plan, "ollama", generate)
    story = plan.review_draft("Thuyền", 2, tmp_path / "draft.json")
    assert "Thuyền có dây neo." in generate.call_args_list[2].kwargs["prompt"]
    assert "Thuyền được giữ tại chỗ." in generate.call_args_list[3].kwargs["prompt"]
    assert generate.call_count == 4
    assert story["scenes"][0]["narration"] == script[0]
    assert story["scenes"][1]["narration"].startswith(patch_data["after"])
    assert story["logic"]["edits"][0]["before"] == "Chiếc thuyền di chuyển trên mặt hồ."


@pytest.mark.parametrize(
    "edits",
    [
        [],
        [dict(patch("Câu sửa sai."), id=0)],
        [patch("Lỗi.")],
        [patch("Câu sửa thứ nhất. Câu sửa thứ hai.")],
        [patch("Chiếc thuyền di chuyển giữa sóng nước.")],
        [patch("Chiếc thuyền đứng yên giữa mặt hồ.")],
    ],
)
def test_reject_invalid_edits(script, edits):
    with pytest.raises(ValueError):
        logic.audit(
            script,
            "Thuyền",
            "dây neo",
            lambda *_: json.dumps(
                dict(status="conflict" if edits else "ok", edits=edits)
            ),
        )


def test_keep_intact(script):
    script[1] = script[1].replace("di chuyển", "nằm yên")
    lines, audit = logic.audit(
        script, "Thuyền", "dây neo", lambda *_: '{"status":"ok"}'
    )
    assert lines == script and not audit["edits"]


def test_bounded_retry_returns_to_original(script):
    generate = Mock(
        side_effect=[
            json.dumps(
                dict(
                    status="conflict",
                    edits=[patch("Chiếc thuyền đứng yên giữa mặt hồ.")],
                )
            ),
            json.dumps(dict(cau_4="Chiếc thuyền nằm yên trên mặt hồ.")),
        ]
    )
    result, audit = logic.audit(script, "Thuyền", "dây neo", generate, retry=True)
    assert generate.call_args.args[1]["required"] == ["cau_4"]
    assert audit["edits"][0]["before"] == logic.phrases(script)[3]
    assert not logic.flags(result)


def test_no_extra_review_request_by_default(script):
    generate = Mock(return_value='{"status":"ok"}')
    with pytest.raises(ValueError):
        logic.audit(script, "Thuyền", "dây neo", generate)
    assert generate.call_count == 1


def test_targeted_repair_drops_duplicate_only_if_duration_still_fits(script):
    script[0] = script[0].replace(
        "Cánh buồm hứng đầy gió.", "Cánh buồm trắng hứng trọn từng đợt gió lớn."
    )
    script[1] = script[1].replace(
        "Nước khẽ vỗ mạn thuyền.", "Dòng nước trong xanh khẽ vỗ vào mạn thuyền."
    )
    generate = Mock(
        side_effect=[
            '{"status":"ok"}',
            json.dumps(dict(cau_4="Chiếc thuyền đứng yên giữa mặt hồ.")),
        ]
    )
    fixed, audit = logic.audit(script, "Thuyền", "dây neo", generate, retry=True)
    assert audit["edits"][0]["after"] == ""
    assert len(logic.phrases(fixed)) == 5
    assert not logic.flags(fixed)


def test_viewpoint_repair_uses_majority_without_an_extra_request(script):
    script[0] = script[0].replace(
        "Chiếc thuyền đứng yên giữa mặt hồ.", "Chúng ta đang quan sát mặt hồ."
    )
    script[1] = (
        script[1]
        .replace(
            "Chiếc thuyền di chuyển trên mặt hồ.", "Chúng tôi thấy một chiếc thuyền."
        )
        .replace("Nước khẽ vỗ mạn thuyền.", "Chúng tôi nghe tiếng nước vỗ.")
    )
    generate = Mock(return_value='{"status":"ok"}')
    result, audit = logic.audit(script, "Thuyền", "dây neo", generate, retry=True)
    assert "Chúng tôi đang quan sát" in result[0]
    assert len(audit["edits"]) == generate.call_count == 1
