"""Work that outlives the page: one process per folder, followed through its log.

job.json holds the process id, job.log what it printed. Closing the browser stops nothing.
"""

import json
import os
import re
import signal
import subprocess
import sys
import time
from pathlib import Path

import streamlit as st

from app.creative import render

ROOT = Path(__file__).resolve().parents[2]
STAGES = {
    "research": "Tìm hiểu chủ đề", "ideas": "Tìm ý tưởng", "script": "Viết kịch bản",
    "storyboard": "Chia cảnh và đọc thử lời", "sound": "Âm thanh", "shots": "Dựng hình",
    "join": "Ghép video", "review": "Kiểm tra chất lượng", "done": "Xong",
}


def running(folder: Path) -> bool:
    try:
        pid = json.loads((folder / "job.json").read_text("utf-8"))["pid"]
    except (OSError, ValueError, KeyError):
        return False
    if os.name == "nt":
        listed = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"],
                                capture_output=True, text=True, creationflags=render.QUIET)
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
        )
    (folder / "job.json").write_text(json.dumps({"pid": process.pid, "at": time.time()}), "utf-8")


def stop(folder: Path):
    """End a job and its Blender workers. Finished frames are kept for next time."""
    if not running(folder):
        return
    pid = json.loads((folder / "job.json").read_text("utf-8"))["pid"]
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"],
                       capture_output=True, creationflags=render.QUIET)
    else:
        os.kill(pid, signal.SIGTERM)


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


def last_line(folder: Path) -> str:
    """Where the job stands or, after a failure, what it said last."""
    line = next(iter(_lines(folder)), "")
    return _stage(line) or line


def progress(folder: Path) -> str:
    return next(filter(None, map(_stage, _lines(folder))), "Đang khởi động")


@st.fragment(run_every="3s")
def _follow(folder: Path, doing: str, key: str):
    if not running(folder):
        st.rerun()  # the whole page: buttons and results change with it
    st.info(f"{doing} · {progress(folder)}")
    if st.button("Dừng", key=key):
        stop(folder)
        time.sleep(1)
        st.rerun()


def follow(folder: Path, doing: str, key: str):
    """Progress that refreshes by itself, and a way to stop."""
    _follow(folder, doing, key)
