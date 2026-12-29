"""Creative Engine runs: one process per folder, followed through its log. Streamlit-free.

job.json holds the process id and start time, job.log what it printed. Closing a browser stops
nothing. Stopping ends the whole process group on POSIX, so Blender workers go too.
"""

import json
import os
import re
import signal
import subprocess
import sys
import time
from pathlib import Path

from app.creative import render

ROOT = Path(__file__).resolve().parents[3]
STAGES = {
    "research": "Tìm hiểu chủ đề", "ideas": "Tìm ý tưởng", "script": "Viết kịch bản",
    "storyboard": "Chia cảnh và đọc thử lời", "sound": "Âm thanh", "shots": "Dựng hình",
    "join": "Ghép video", "review": "Kiểm tra chất lượng", "done": "Xong",
}


def _pid(folder: Path) -> int | None:
    try:
        return int(json.loads((folder / "job.json").read_text("utf-8"))["pid"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


def running(folder: Path) -> bool:
    pid = _pid(folder)
    if pid is None:
        return False
    if os.name == "nt":
        try:
            listed = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"],
                                    capture_output=True, text=True, creationflags=render.QUIET,
                                    timeout=15)
        except (OSError, subprocess.SubprocessError):
            return False
        return str(pid) in listed.stdout
    try:
        os.waitpid(pid, os.WNOHANG)  # our own finished child would look alive
    except (ChildProcessError, OSError):
        pass
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def launch(folder: Path, *arguments: str):
    """Run ``python -m app.creative`` with these arguments for a folder."""
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / "job.log").open("wb") as log:
        process = subprocess.Popen(
            [sys.executable, "-X", "utf8", "-m", "app.creative", *arguments, "--out", str(folder)],
            cwd=ROOT, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
            creationflags=render.QUIET,
            # Own process group on POSIX: stop() can end Blender workers with the parent.
            start_new_session=os.name != "nt",
        )
    (folder / "job.json").write_text(json.dumps({"pid": process.pid, "at": time.time()}), "utf-8")


def stop(folder: Path):
    """End a job and its Blender workers. Finished frames are kept for next time."""
    if not running(folder):
        return
    pid = _pid(folder)
    if pid is None:
        return
    if os.name == "nt":
        try:
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"],
                           capture_output=True, creationflags=render.QUIET, timeout=30)
        except (OSError, subprocess.SubprocessError):
            pass
        return
    try:
        os.killpg(pid, signal.SIGTERM)  # the group: parent and its Blender children
    except (ProcessLookupError, PermissionError):
        try:
            os.kill(pid, signal.SIGTERM)
        except OSError:
            pass


def _lines(folder: Path) -> list[str]:
    """What the job itself printed, the latest first, without the log of its libraries."""
    try:
        text = (folder / "job.log").read_text("utf-8", "replace")
    except OSError:
        return []
    lines = (re.sub(r"\x1b\[[\d;]*m", "", x).strip() for x in reversed(text.splitlines()))
    return [x for x in lines if x and not re.match(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d", x)]


def _stage(line: str) -> str:
    # "shots 43%", or "giant_squid: shots 43%" when a request makes several videos.
    found = re.fullmatch(r"(?:[\w-]+: )?(\w+) (\d+%)", line)
    return f"{STAGES[found[1]]} {found[2]}" if found and found[1] in STAGES else ""


def stage_key_and_percent(folder: Path) -> tuple[str | None, float | None]:
    """The latest stage the engine printed, and its percentage when it printed one."""
    for line in _lines(folder):
        found = re.fullmatch(r"(?:[\w-]+: )?(\w+) (\d+)%", line)
        if found and found[1] in STAGES:
            return found[1], int(found[2]) / 100
    return None, None


def last_line(folder: Path) -> str:
    """Where the job stands or, after a failure, what it said last."""
    line = next(iter(_lines(folder)), "")
    return _stage(line) or line


def progress(folder: Path) -> str:
    return next(filter(None, map(_stage, _lines(folder))), "Đang khởi động")
