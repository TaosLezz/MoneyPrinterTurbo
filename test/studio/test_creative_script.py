"""Full script text of each video of a topic request, read only from the engine's result.json."""

import json
from pathlib import Path

from app.creative.contracts import CreativeRequest, CreativeResult, VideoResult

EXAMPLE = Path(__file__).resolve().parents[2] / "app" / "creative" / "examples" / "ocean" / "drained_ocean.json"

IDEA = {
    "id": "idea-1", "title": "Đại dương đã mất đi", "hook": "Một nửa đáy biển đã biến mất.",
    "audience": "Người xem phổ thông", "format": "science_explainer",
    "emotional_goal": "Tò mò", "visual_concept": "Đáy biển", "narrative_concept": "Từ hỏi đến đáp",
    "duration": 30, "method": "motion2d", "difficulty": 2,
}
SCRIPT = {
    "idea_id": "idea-1", "language": "vi", "title": "Kịch bản đáy biển",
    "structure": "curiosity_gap",
    "hooks": ["Hook một", "Hook hai", "Hook ba"], "selected_hook": 1,
    "beats": [
        {"id": "b1", "purpose": "hook", "narration": "Bạn có biết đáy biển đang đổi màu?",
         "visual_intent": "Mặt nước sáng"},
        {"id": "b2", "purpose": "setup", "narration": "", "visual_intent": "Rạn san hô"},
        {"id": "b3", "purpose": "payoff", "narration": "Đó là lý do chúng ta cần biết.",
         "visual_intent": "Bình minh trên biển"},
    ],
}


def _write_request(studio_home, name="ban-tin-bien-abc123"):
    folder = studio_home / "videos" / name
    folder.mkdir(parents=True)
    request = CreativeRequest(topic="đại dương", quality="preview")
    (folder / "request.json").write_text(request.model_dump_json(indent=1), "utf-8")
    return folder, request


def test_script_text_is_read_from_result_json(client, studio_home, monkeypatch):
    from app.creative.contracts import Idea, Script, Storyboard
    folder, request = _write_request(studio_home)
    script = Script.model_validate(SCRIPT)
    board = json.loads(EXAMPLE.read_text("utf-8"))
    (folder / "idea-1").mkdir()
    (folder / "idea-1" / "directed.json").write_text(json.dumps(board), "utf-8")
    storyboard = Storyboard.model_validate(board)
    result = CreativeResult(
        request=request,
        ideas=[Idea.model_validate(IDEA)],
        videos=[VideoResult(idea=Idea.model_validate(IDEA), script=script, storyboard=storyboard)],
    )
    (folder / "result.json").write_text(result.model_dump_json(), "utf-8")
    detail = client.get(f"/api/v1/studio/creative/requests/{folder.name}").json()
    assert len(detail["videos"]) == 1
    text = detail["videos"][0]["script_text"]
    assert text["title"] == "Kịch bản đáy biển"
    assert text["hooks"] == ["Hook một", "Hook hai", "Hook ba"]
    assert text["selected_hook"] == 1
    assert [b["narration"] for b in text["beats"]] == [
        "Bạn có biết đáy biển đang đổi màu?", "", "Đó là lý do chúng ta cần biết."]
    assert text["beats"][0]["purpose"] == "hook"
    assert detail["videos"][0]["beats"] == 3  # counts unchanged for the existing screen


def test_script_text_is_none_without_script(studio_home):
    from app.studio.creative import requests as requests_service

    assert requests_service._script_text(None) is None
