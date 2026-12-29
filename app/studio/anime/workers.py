"""Worker entry for the 3D bridge film, the duel animation and the ChatGPT direction.

Run as ``python -m app.studio.anime.workers --request <file>`` from the repository root, so that
``vn`` is importable. The request file is JSON with ``mode``:

- ``direction``: ask Codex for one scene plan (``vn.direction.chatgpt``) and write it to ``out``.
- ``scene3d``: render the bridge film with Blender and FFmpeg (``vn.cinema.movie``).
- ``duel``: render the duel animation (``vn.duel.render``) into ``out``.

Printed lines (the same protocol as ``vn.anime``): ``STEP <text>`` for each stage, ``FRAME <done>
<total>`` for measured progress, ``DONE <file>.mp4`` at the end, or ``FAILED <Vietnamese text>``.
Progress is only what the engine reports. Nothing here imports Streamlit.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

FRAME_TOTAL = 1000
BLENDER_COMPOSE_AT = 0.965


def _say(line: str) -> None:
    print(line, flush=True)


def _frame(value: float) -> None:
    done = max(0, min(FRAME_TOTAL, round(value * FRAME_TOTAL)))
    _say(f"FRAME {done} {FRAME_TOTAL}")


def _direction(request: dict) -> int:
    from vn.direction import chatgpt

    _say("STEP Gửi mô tả đến ChatGPT qua Codex")
    plan = chatgpt(str(request["text"]))
    Path(request["out"]).write_text(json.dumps({"plan": plan}, ensure_ascii=False), "utf8")
    return 0


def _scene3d(request: dict) -> int:
    from vn.cinema import movie

    state = {"stage": "prepare"}
    _say("STEP Chuẩn bị cảnh Blender")

    def progress(value: float) -> None:
        if state["stage"] == "prepare" and value > 0:
            state["stage"] = "render"
            _say("STEP Dựng khung hình 3D")
        if state["stage"] == "render" and value >= BLENDER_COMPOSE_AT:
            state["stage"] = "compose"
            _say("STEP Ghép âm thanh và lưu MP4")
        _frame(value)

    path = movie(progress, bool(request["full"]), request["plan"])
    _say(f"DONE {Path(path).name}")
    return 0


def _duel(request: dict) -> int:
    from vn.duel import render

    _say("STEP Dựng khung hình và âm thanh")
    video = render(bool(request["moon"]), _frame)
    out = Path(request["out"])
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(video)
    _say(f"DONE {out.name}")
    return 0


MODES = {"direction": _direction, "scene3d": _scene3d, "duel": _duel}


def _failed_text(exc: BaseException) -> str:
    text = str(exc)
    if text == "Codex":
        return "Không nhận được cảnh từ ChatGPT qua Codex. Kiểm tra đăng nhập Codex hoặc viết cảnh bằng tay."
    if text == "Blender / FFmpeg":
        return "Thiếu Blender hoặc FFmpeg trên máy này."
    if text == "Disk":
        return "Không đủ dung lượng trống để lưu phim. Cần ít nhất 2,5 GB."
    if text == "FFmpeg":
        return "Dựng phim thất bại. Kiểm tra FFmpeg và dung lượng trống."
    if text == "Blender":
        return "Không xuất được phim. Kiểm tra Blender 4.5, FFmpeg và dung lượng trống tối thiểu 2,5 GB."
    if text == "scene":
        return "Thông số cảnh không hợp lệ. Chọn lại từ danh sách."
    return "Không hoàn tất dựng phim. Kiểm tra Blender, FFmpeg và dung lượng trống."


def run(path: str) -> int:
    try:
        request = json.loads(Path(path).read_text("utf8"))
        handler = MODES.get(str(request.get("mode", "")))
        if handler is None:
            raise ValueError("request")
        return handler(request)
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError, RuntimeError) as exc:
        _say(f"FAILED {_failed_text(exc)}")
        _say(f"detail {type(exc).__name__}")
        return 1


def main(argv: list[str]) -> int:
    if argv[:1] != ["--request"] or len(argv) != 2:
        _say("FAILED Yêu cầu không hợp lệ.")
        return 2
    return run(argv[1])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
