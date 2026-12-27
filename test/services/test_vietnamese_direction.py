"""The scene accepts a fixed vocabulary and never interprets executable prompts."""

import json

import pytest

from vn import direction as d


def test_sample_and_roundtrip():
    plan = d.local(d.EXAMPLE)
    assert list(plan.values()) == [
        "moon",
        "snow",
        "violet",
        "portrait",
        "leap",
        "sweep",
        "counter",
        "orbit",
        "slow",
    ]
    assert d.local(json.dumps(plan)) == plan


def test_alternate_scene():
    plan = d.local(
        "Bình minh, trời mưa, áo xanh ngọc, toàn cảnh. Lao tới thật nhanh, góc thấp."
    )
    assert [
        plan[key]
        for key in ("time", "weather", "costume", "opening", "first", "camera", "pace")
    ] == ["dawn", "rain", "jade", "wide", "lunge", "low", "fast"]


@pytest.mark.parametrize(
    "text",
    [
        "{",
        "x" * 1201,
        '{"code":"execute"}',
        json.dumps(dict(d.local(""), weather="../file")),
        json.dumps(dict(d.local(""), script="invalid")),
    ],
)
def test_invalid(text):
    with pytest.raises(ValueError):
        d.local(text)


def test_provider(monkeypatch):
    prompt = "Trăng tròn; & --sandbox"
    monkeypatch.setenv("PRIVATE_TEST_KEY", "private")
    monkeypatch.setattr(d.shutil, "which", lambda name: "codex.exe")

    def provider(argv, **kw):
        assert prompt not in " ".join(argv)
        assert prompt in kw["input"].decode()
        assert "PRIVATE_TEST_KEY" not in kw["env"]
        assert "read-only" in argv and "--no-subagents" in argv
        (kw["cwd"] / "scene.json").write_text(json.dumps(d.local(prompt)), "utf8")

    monkeypatch.setattr(d.subprocess, "run", provider)
    assert d.chatgpt(prompt)["time"] == "moon"
