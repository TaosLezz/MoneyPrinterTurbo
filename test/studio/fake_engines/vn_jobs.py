"""Fake of the outermost Studio Việt worker (``python -m vn.jobs``), for scripts/studio_e2e.py only.

It takes the same arguments as vn.jobs and writes the same files in the same places: the log
``work/web_jobs/<id>.log`` with stage lines, ``library.json`` with the title, the video ``outputs/Video-<id>.mp4``
(a 2 s testsrc clip made by ffmpeg) and ``<id>.done.json``. No model, no TTS, no GPU, no render of a real film.

Flag files in the throw-away home root (MPT_E2E_HOME) change the outcome (created by a test, never by the app):
  ``e2e-fail-render``  the render fails: done.json says ok false and no video is written
  ``e2e-no-ffmpeg``   the worker cannot find FFmpeg (done ok false, error "ffmpeg")
  ``e2e-slow``         every stage waits 6 s (a job that is still running during a reload test); default 2.5 s per stage
  ``e2e-fail-topic``   the render fails only when the topic contains the text in this file (one video of a batch)
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

STAGES = ["plan", "search", "voice", "render"]  # keys of vn.queue.STAGES


def _home(out: Path) -> Path:
    return out.parent.parent  # <home>/outputs/Video-<id>.mp4


def _log(log: Path, line: str) -> None:
    with log.open("a", encoding="utf-8") as stream:
        stream.write(line + "\n")
        stream.flush()


def _clip(ffmpeg: str, out: Path) -> bool:
    cmd = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
           "-f", "lavfi", "-i", "testsrc=duration=2:size=270x480:rate=10",
           "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
           "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(out)]
    try:
        return subprocess.run(cmd, check=False, capture_output=True, timeout=60).returncode == 0 and out.is_file()
    except (OSError, subprocess.SubprocessError):
        return False


def main(argv: list[str] | None = None) -> int:
    """Hold the render lock for the whole video, as vn.jobs does, so that the start request returns at once."""
    from filelock import FileLock

    args_list = list(sys.argv[1:] if argv is None else argv)
    out = Path(args_list[args_list.index("--out") + 1])
    work = _home(out) / "work"
    work.mkdir(parents=True, exist_ok=True)
    ident = out.stem.removeprefix("Video-")
    (work / "web_jobs").mkdir(parents=True, exist_ok=True)
    # The alive lock is held until the result is written, as in vn.jobs (see vn/runs.py).
    with FileLock(str(work / "web_jobs" / f"{ident}.alive.lock")), FileLock(str(work / "render.lock")):
        start = work / "web_jobs" / f"{ident}.pending"
        try:  # take the start the queue granted, as vn.runs.claim does; without it the run was stopped already
            start.rename(start.with_name(f"{ident}.{os.getpid()}.claimed"))
        except FileNotFoundError:
            return 0
        return _work(args_list)


def _work(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="vn.jobs (fake)")
    parser.add_argument("--topic", required=True)
    parser.add_argument("--voice", default="auto")
    parser.add_argument("--seconds", type=int, default=30)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--story", type=Path)
    parser.add_argument("--local-options", default="{}")
    parser.add_argument("--review", action="store_true")
    args, _unknown = parser.parse_known_args(argv)

    out = args.out
    ident = out.stem.removeprefix("Video-")
    home = _home(out)
    jobs = home / "work" / "web_jobs"
    jobs.mkdir(parents=True, exist_ok=True)
    log = jobs / f"{ident}.log"
    done = jobs / f"{ident}.done.json"
    library = jobs / f"{ident}.library.json"
    out.parent.mkdir(parents=True, exist_ok=True)

    flags = Path(os.environ.get("MPT_E2E_HOME") or home)  # the throw-away home root, set by studio_e2e.py
    slow = (flags / "e2e-slow").exists()
    fail = (flags / "e2e-fail-render").exists()
    fail_topic = flags / "e2e-fail-topic"
    if fail_topic.exists():
        needle = fail_topic.read_text(encoding="utf-8").strip()
        fail = fail or bool(needle) and needle in " ".join(args.topic.split())
    # The real worker writes the story title early (after the script step), so the queue shows it while running.
    library.write_text(json.dumps({"story": {"title": " ".join(args.topic.split())}}, ensure_ascii=False), "utf-8")
    for stage in STAGES:
        _log(log, f"STEP {stage}")
        time.sleep(6.0 if slow else 2.5)
    if fail:
        _log(log, "Ghép video: lỗi, thử dựng lại.")
        done.write_text(json.dumps({"ok": False, "error": "render"}), "utf-8")
        return 1
    ffmpeg = None if (flags / "e2e-no-ffmpeg").exists() else shutil.which("ffmpeg")
    if not ffmpeg or not _clip(ffmpeg, out):
        _log(log, "Không tìm thấy FFmpeg để ghép video.")
        done.write_text(json.dumps({"ok": False, "error": "ffmpeg"}), "utf-8")
        return 1
    _log(log, "Xong.")
    done.write_text(json.dumps({"ok": True}), "utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
