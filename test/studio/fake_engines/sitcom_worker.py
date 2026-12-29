"""Fake of the outermost sitcom worker (``python -m vn.sitcom --request <file>``), for scripts/studio_e2e.py only.

Same arguments, same stage lines (``STEP …``), same output names: ``outputs/Sitcom-<id>.mp4`` (a 3 s clip made by
ffmpeg) and the sidecar ``Sitcom-<id>.json`` = [topic, [[role, text], …], [{voice, rate, scores}, …]].
Story mode writes the fixed three-character dialogue to the requested file and prints ``DONE_STORY``.
No Ollama, no voice model, no GPU. Active only through vn/e2e_switch.py.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path

# Three characters (0 bố, 1 mẹ, 2 con), short neutral lines about money.
FIXED_DIALOGUE = [
    [0, "Tiền để lâu có bị mất giá không con?"],
    [2, "Con nghe nói lạm phát làm tiền ít giá trị hơn."],
    [1, "Đúng vậy, giá hàng tăng thì tiền trong túi cũng mua được ít hơn."],
    [0, "Vậy mình nên giữ tiền thế nào cho đỡ mất giá?"],
    [2, "Con nghĩ chia tiền ra nhiều phần, và đọc thêm về tiết kiệm."],
    [1, "Ý kiến hay, mình cùng lập kế hoạch vào cuối tuần này."],
]
DEFAULT_VOICES = ["v3:Thanh Bình", "v3:Trúc Ly", "v3:Anh Khôi"]
STAGES_RENDER = [
    "Thử giọng theo từng vai, chọn bản đọc và căn khẩu hình",
    "Dựng hoạt hình và ghép nhạc",
]


def _home() -> Path:
    flags = os.environ.get("MPT_E2E_HOME")
    if not flags:
        raise SystemExit("refused: MPT_E2E_HOME is not set (fake sitcom worker runs only in the E2E home)")
    return Path(flags) / "vn"


def _step(text: str) -> None:
    print(f"STEP {text}", flush=True)


def _clip(out: Path) -> bool:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return False
    cmd = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
           "-f", "lavfi", "-i", "testsrc=duration=3:size=480x270:rate=10",
           "-f", "lavfi", "-i", "sine=frequency=330:duration=3",
           "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(out)]
    try:
        return subprocess.run(cmd, check=False, capture_output=True, timeout=60).returncode == 0 and out.is_file()
    except (OSError, subprocess.SubprocessError):
        return False


def run_request(path: str) -> int:
    request = json.loads(Path(path).read_text("utf8"))
    topic = str(request.get("topic", ""))
    if request.get("mode") == "story":
        _step("Viết lời thoại với Ollama")
        time.sleep(1.0)
        Path(request["out"]).write_text(json.dumps([topic, FIXED_DIALOGUE], ensure_ascii=False), encoding="utf8")
        print("DONE_STORY", flush=True)
        return 0

    rows = request.get("story") or FIXED_DIALOGUE
    rows = [[int(role), str(text)] for role, text in rows]
    if request.get("story"):
        _step("Dùng lời thoại đã sửa")
    else:
        _step("Viết lời thoại với Ollama")
        time.sleep(1.0)
    voices = request.get("voices") or [None, None, None]
    chosen = [voices[i] or DEFAULT_VOICES[i] for i in range(3)]
    for stage in STAGES_RENDER:
        _step(stage)
        time.sleep(1.5)
    home = _home()
    outputs = home / "outputs"
    outputs.mkdir(parents=True, exist_ok=True)
    name = f"Sitcom-{uuid.uuid4().hex[:12]}"
    video = outputs / f"{name}.mp4"
    if not _clip(video):
        print("FAILED Không tìm thấy FFmpeg để ghép phim.", flush=True)
        return 1
    cast = [{"voice": voice, "rate": 2.5, "scores": {"fake": 1.0}} for voice in chosen]
    video.with_suffix(".json").write_text(json.dumps([topic, rows, cast], ensure_ascii=False), encoding="utf8")
    print(f"DONE {video.name}", flush=True)
    return 0


def main(argv: list[str]) -> int:
    if argv[:1] == ["--request"] and len(argv) == 2:
        return run_request(argv[1])
    raise SystemExit("usage: sitcom_worker.py --request <file>")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
