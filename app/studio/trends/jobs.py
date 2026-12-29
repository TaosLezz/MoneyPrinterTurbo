"""The background steps of the Voice Trend Agent, one process each: ``python -m app.studio.task``.

Each step writes the stage the engine has just entered (``stage.json``) and, on failure, the plain
message the screen shows (``outcome.json``). The work itself is ``vn.trends``; nothing here guesses.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any

from vn import trends as engine

from app.studio.trends import service

Say = Callable[[str], None]


def _say(stage_path, label: str) -> None:
    engine.save(stage_path, {"label": label, "at": time.time()})


def _run(kind: str, key: str, default_message: str, body: Callable[[Say], None]) -> None:
    stage_path, outcome_path = service.paths(kind, key)
    stage_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        body(lambda label: _say(stage_path, label))
    except ValueError as exc:  # the engine's own messages are plain Vietnamese
        engine.save(outcome_path, {"ok": False, "message": str(exc)})
        raise
    except Exception:
        engine.save(outcome_path, {"ok": False, "message": default_message})
        raise
    finally:
        stage_path.unlink(missing_ok=True)


def scan(payload: Any = None) -> None:
    _run("scan", "", "Không cập nhật được. Giữ kết quả lần quét trước.",
         lambda say: (say("Xác minh ngày đăng và lượt xem"), engine.refresh(True)))


def separate(payload: dict[str, Any]) -> None:
    key = service.check_key(payload["key"])

    def body(say: Say) -> None:
        dest = engine.folder(key)
        dest.mkdir(parents=True, exist_ok=True)
        raw = dest / "excerpt.wav"
        try:
            say("Tải 40 giây đầu")
            engine.excerpt(key, raw)
            say("Tách giọng trên GPU")
            engine.invoke(raw, dest / "isolated.wav")
        finally:
            raw.unlink(missing_ok=True)

    _run("separate", key, "Không lấy được âm thanh hoặc GPU đang bận.", body)


def evaluate(payload: dict[str, Any]) -> None:
    key = service.check_key(payload["key"])

    def body(say: Say) -> None:
        say("Tạo 3 lượt và chấm điểm")
        engine.evaluate(key, float(payload["start"]), float(payload["duration"]), float(payload["other"]),
                        float(payload["length"]), payload.get("prompt", ""), payload.get("text", ""))

    _run("evaluate", key, "Không xử lý được đoạn này. Kiểm tra lại thời gian và GPU.", body)


def enroll(payload: dict[str, Any]) -> None:
    key = service.check_key(payload["key"])

    def body(say: Say) -> None:
        say("Lưu hồ sơ giọng")
        engine.enroll(key, payload["genre"])

    _run("enroll", key, "Không lưu được giọng. Thử lại sau.", body)
