import pytest
from vn import sitcom


def test_roles_and_punchline():
    lines = [f"Câu thoại thứ {i}." for i in range(12)]
    assert [int(k) for k, _ in sitcom.validate(lines)] == list(sitcom.ROLES)
    lines[-4] = "Nhà mình có bánh mì nướng vàng giòn thôi!"
    lines[-1] = "Con chỉ có bánh mì nướng vàng giòn."
    rows = sitcom.validate(lines)
    assert len(rows) == 10
    assert rows[-1] == ["2", lines[-1]]
    assert [int(k) for k, _ in rows] == list(sitcom.ROLES[:8] + sitcom.ROLES[-2:])
    assert lines[-4] not in [t for _, t in rows]


@pytest.mark.parametrize(
    "bad", ["", "Hãy bán hết vàng ngay!", "Tên|vai", "a " * 40, None]
)
def test_invalid_lines(bad):
    with pytest.raises(ValueError):
        sitcom.validate(["Một câu."] * 11 + [bad])


def test_missing_lines():
    with pytest.raises(ValueError):
        sitcom.validate(["Một câu."] * 11)


@pytest.mark.parametrize("bad", [" ", "x" * 81, "Chào\nbạn"])
def test_invalid_topic(bad):
    with pytest.raises(ValueError):
        sitcom.generate(bad)


def test_other_topic_without_network(monkeypatch):
    import io, json
    from unittest.mock import MagicMock

    transport = MagicMock()
    data = {
        f"{['bo','me','con'][k]}_{i+1:02}": f"Câu số {i} trong phim?"
        for i, k in enumerate(sitcom.ROLES)
    }
    response = io.BytesIO(json.dumps({"response": json.dumps(data)}).encode())
    response.status = 200
    transport.getresponse.return_value = response
    monkeypatch.setattr(sitcom, "HTTPConnection", lambda *a, **kw: transport)
    rows = sitcom.script("Vì sao có mưa?")
    payload = json.loads(transport.request.call_args.args[2])
    assert "Vì sao có mưa?" in payload["prompt"]
    assert "giá vàng" not in payload["prompt"]
    assert len(rows) == 12


def test_retry_prefers_closer_vietnamese_audio():
    def cues(s):
        return list(enumerate(s))

    score = sitcom.match_score
    assert score("Vàng đắt!", cues("vàng|đắt")) == 1
    assert score("Vàng đắt!", cues("vàng|nắt")) < 1
    assert not score("Vàng đắt!", [])
