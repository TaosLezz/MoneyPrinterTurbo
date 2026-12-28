import json

import pytest

from vn import continuity, direction, logic, plan, writer


def test_cli_requires_consent_and_returns_json(monkeypatch):
    monkeypatch.setenv("MPT_VN_WRITER", "codex")
    monkeypatch.delenv("MPT_VN_CODEX_CONFIRMED", raising=False)
    assert writer.external() and writer.identity() == "codex-cli"
    with pytest.raises(ValueError):
        writer.complete("test", logic.SCHEMA)

    def run(prompt, schema):
        assert schema["required"] == ["status", "edits"]
        assert schema["properties"]["edits"]["items"]["additionalProperties"] is False
        return {"status": "ok", "edits": []}

    monkeypatch.setenv("MPT_VN_CODEX_CONFIRMED", "1")
    monkeypatch.setattr(direction, "codex_json", run)
    assert json.loads(writer.complete("test", logic.SCHEMA)["response"])["status"] == "ok"
    assert logic.SCHEMA["required"] == ["status"]
    monkeypatch.setattr(direction, "codex_json", lambda *a: None)
    with pytest.raises(RuntimeError):
        writer.complete("test", logic.SCHEMA)


def test_local_ideas_and_coverage():
    texts = ["Nội thất • Ghế", "Chiếu sáng • Đèn", "Tennis • Bóng"]
    assert list(plan.suggestions(texts).values()) == [2, 1, 1, 1]
    assert plan.related_pool("Nội thất", texts, [0], 2) == [0, 1]
    assert plan.related_pool("Nội thất", texts, [0], 1) == [0]
    assert plan.related_pool("Tennis", texts, [2], 2) == [2]


def test_landing():
    info = {"parts": ["Đèn đã bật.", "Chiếc ghế vẫn thế."]}
    lead, end = continuity.direction(info, None, 5, 6)
    assert lead["gap"] > 0.25
    assert end["pace"] < 1 and end["pitch"] < 0 and end["gain"] > 0
