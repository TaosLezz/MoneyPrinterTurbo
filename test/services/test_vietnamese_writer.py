import json
import urllib.error
from contextlib import nullcontext
from unittest.mock import Mock
from io import BytesIO

import pytest
from vn import writer, plan, review, continuity


def test_api_separate_config(monkeypatch, tmp_path):
    monkeypatch.setattr(plan, "CACHE", tmp_path)
    monkeypatch.setenv("MPT_VN_WRITER", "ollama")
    offline = plan.draft_path("nhạc", 6)
    monkeypatch.setenv("MPT_VN_WRITER", "openai")
    monkeypatch.setenv("MPT_VN_BASE_URL", "http://127.0.0.1:8000/v1/")
    monkeypatch.setenv("MPT_VN_MODEL", "test")
    monkeypatch.setenv("MPT_VN_API_KEY", "sample")
    monkeypatch.delenv("MPT_VN_API_CONFIRMED", raising=False)
    assert plan.draft_path("nhạc", 6) != offline
    client = Mock()
    monkeypatch.setattr(writer.urllib.request, "build_opener", lambda *a: client)
    with pytest.raises(ValueError):
        writer.complete("test", {})
    assert not client.open.called
    monkeypatch.setenv("MPT_VN_API_CONFIRMED", "1")
    client.open.return_value = BytesIO(
        json.dumps(dict(choices=[dict(message=dict(content='{"ok":1}'))])).encode()
    )
    assert plan.ollama("generate", prompt="test", format={})["response"] == '{"ok":1}'
    req = client.open.call_args.args[0]
    assert req.full_url == "http://127.0.0.1:8000/v1/chat/completions"
    assert req.get_header("Authorization") == "Bearer sample"
    assert json.loads(req.data)["model"] == "test"
    assert b"sample" not in req.data
    x, y = plan.embed_groups(["Thử máy", "Vườn hoa"], ["Vườn hoa"])
    assert (x @ y.T).argmax() == 1
    client.open.side_effect = urllib.error.HTTPError(
        req.full_url, 500, "internal", None, None
    )
    with pytest.raises(RuntimeError, match="500"):
        writer.complete("test", {})
    assert client.open.call_count == 2


@pytest.mark.parametrize(
    "url",
    [
        "http://example.com",
        "https://user:key@example.com",
        "https://example.com?key=x",
        "file:///tmp",
    ],
)
def test_invalid_endpoint(url):
    with pytest.raises(ValueError):
        writer.endpoint(url)


def test_local_cpu_recovery(monkeypatch):
    monkeypatch.setenv("MPT_VN_WRITER", "ollama")
    monkeypatch.setattr(
        plan.socket, "create_connection", lambda *a, **kw: nullcontext()
    )
    monkeypatch.setattr(plan.time, "sleep", lambda t: None)
    calls = []

    def request(endpoint, data):
        calls.append(data["options"].copy())
        if len(calls) == 1:
            raise urllib.error.HTTPError("", 500, "full", None, None)
        return {"response": "ok"}

    monkeypatch.setattr(plan, "local_request", request)
    assert plan.ollama("generate", options={"seed": 5})["response"] == "ok"
    assert calls == [{"seed": 5}, {"seed": 5, "num_gpu": 0}]


def test_arc_requires_late_answer():
    plan.check_arc(["Gì vậy?", "Đợi đã.", "Một con mèo.", "Nó chạy mất."], "con mèo")
    with pytest.raises(ValueError):
        plan.check_arc(
            ["Con mèo đi đâu?", "Đợi đã.", "Một con mèo.", "Nó chạy mất."], "con mèo"
        )
    with pytest.raises(ValueError):
        plan.check_arc(["Ở đâu?", "Kết thúc."], "con mèo")


def test_v3_pairs_cover_all_joins(tmp_path, monkeypatch):
    jobs = []

    def worker(kind, data, seed=None):
        if kind == "long_voice":
            jobs.extend(data)
        else:
            return [{} for p in data]

    monkeypatch.setattr(
        continuity, "split_take", Mock(side_effect=ValueError("silence"))
    )
    lines = ["Một.", "Hai.", "Ba.", "Bốn."]
    continuity.continuous(
        lines,
        "v3:Quỳnh Anh",
        worker,
        tmp_path,
        lambda *a: "x",
        lambda p: "v",
        None,
        lambda p: None,
    )
    assert [j[0] for j in jobs] == ["Một. Hai.", "Hai. Ba.", "Ba. Bốn."]
