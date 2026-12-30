import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from vn.local_options import manual_story, selected_clips, validate
from vn.library.store import digest


def test_manual_story_matches_time_slots():
    lines = "Một.\n\nHai.\nBa.\nBốn.\nNăm.\nSáu."
    story = manual_story("Chủ đề", lines, 30)
    assert [s["narration"] for s in story["scenes"]] == [
        s for s in lines.splitlines() if s
    ]
    with pytest.raises(ValueError):
        manual_story("Thiếu cảnh", lines, 40)


@pytest.mark.parametrize(
    "bad",
    [
        {"music": 41},
        {"music": -1},
        {"captions": "False"},
        {"clips": ["a" * 64]},
        {"clips": ["../", "../"]},
        {"extra": True},
    ],
)
def test_invalid_controls(bad):
    with pytest.raises(ValueError):
        validate(bad, 10)


def test_preserve_clip_order_and_verify_before_use(tmp_path):
    files = {}
    for name in ("B", "A"):
        p = tmp_path / name
        p.write_bytes(name.encode())
        files[digest(p)] = p
    store = SimpleNamespace(
        rows=lambda: [dict(id=k, kind="clip", title=v.name) for k, v in files.items()],
        file=files.get,
        paths=lambda k: [dict(credit="Creator")],
    )
    keys = validate({"clips": list(files)}, 10)["clips"]
    clips, selected = selected_clips(keys, store)
    assert [p.name for p in clips] == ["B", "A"]
    assert selected[0]["credit"] == "Creator"
    clips[0].write_bytes(b"changed")
    with pytest.raises(ValueError):
        selected_clips(keys, store)


def test_review_manual_queue(tmp_path, monkeypatch):
    # The queue lives in vn/queue.py since the Studio extraction; the behaviour is unchanged.
    from vn import queue as ui

    monkeypatch.setattr(ui, "JOBS", tmp_path)
    spawn = Mock()
    spawn.return_value.pid = 4321  # the request file names the worker
    monkeypatch.setattr(ui.subprocess, "Popen", spawn)
    options = validate(dict(music=0, dissolve=False, captions=False), 10)
    q = ui.Queue()
    assert q.start(
        "Thử",
        "v3:Quỳnh Anh",
        10,
        review=True,
        script="Cảnh một.\nCảnh hai.",
        options=options,
    )
    cmd = spawn.call_args.args[0]
    assert "--review" in cmd and "v3:Quỳnh Anh" in cmd
    assert not any(x.startswith("--topic") for x in cmd)
    assert json.loads(cmd[cmd.index("--local-options") + 1]) == options
    assert (
        json.loads(Path(cmd[cmd.index("--story") + 1]).read_text("utf8"))["scenes"][1][
            "narration"
        ]
        == "Cảnh hai."
    )
