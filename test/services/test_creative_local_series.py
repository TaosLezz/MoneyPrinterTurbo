import json
import pytest
from app.creative import local_series as series


def sample():
    return series.Narration(
        hook="Ánh sáng đi đâu rồi?",
        scene="Thử lặn sâu xuống nước nhé.",
        change="Ánh sáng đang yếu dần.",
        reveal="Nước hấp thụ ánh sáng.",
        ending="Bạn còn nhìn thấy gì?",
    )


def test_five_local_plans(tmp_path, monkeypatch):
    calls = []

    def ask(role, prompt, schema, *, request, ledger, check, local_series):
        assert local_series and role == "writer" and not request.allow_paid_api
        calls.append(prompt)
        return sample()

    monkeypatch.setattr(series.llm, "ask", ask)
    series.plan("Bí ẩn đại dương", tmp_path)
    assert len(set(calls)) == 5
    for i in range(5):
        title, rows = json.loads((tmp_path / str(i) / "story.json").read_text("utf8"))
        assert len(rows) == 5 and len({k for k, _ in rows}) == 1
        assert title == series.OCEAN[i][0]


@pytest.mark.parametrize(
    "index,bad",
    [
        (4, "Sứa thở bằng chiếc chuông."),
        (2, "Rùa lạc vào vùng nước sâu."),
        (1, "Con cá lao thẳng vào miệng."),
    ],
)
def test_scene_mismatch(index, bad):
    n = sample()
    n.change = bad
    with pytest.raises(ValueError):
        series.review(n, index)


def test_real_transport_boundary(monkeypatch):
    import http.client
    import io

    class Local:
        def __init__(self, host, port, timeout):
            assert (host, port) == ("127.0.0.1", 11434)

        def request(self, method, path, payload, headers):
            assert path == "/api/generate"
            assert json.loads(payload)["model"] == "qwen3.5:4b"

        def getresponse(self):
            b = io.BytesIO(b'{"response":"ok"}')
            b.status = 200
            return b

        def close(self):
            pass

    monkeypatch.setattr(http.client, "HTTPConnection", Local)
    assert (
        series.llm.transport("demo", {"_local_series_schema": {"type": "object"}}, 20)
        == "ok"
    )
