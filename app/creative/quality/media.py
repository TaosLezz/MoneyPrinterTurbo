"""Bounded ffmpeg calls shared by the quality checks."""

from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
import threading
from collections.abc import Iterator
from fractions import Fraction
from pathlib import Path

import numpy as np

QUIET = getattr(subprocess, "CREATE_NO_WINDOW", 0)
TIMEOUT = 300


class MediaError(RuntimeError):
    pass


def tool(name: str) -> str:
    if found := shutil.which(name):
        return found
    raise MediaError(f"{name} is not on PATH")


def source(path: str | Path) -> str:
    """An absolute path, so a file name can never be read as an option or URL."""
    path = Path(path).resolve()
    if not path.is_file():
        raise MediaError(f"No such file: {path}")
    return str(path)


def run(name: str, args: list[str]) -> tuple[bytes, str]:
    try:
        done = subprocess.run(
            [tool(name), *args], check=True, timeout=TIMEOUT, creationflags=QUIET,
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
    except subprocess.CalledProcessError as exc:
        text = exc.stderr.decode("utf-8", "replace")[-2000:]
        raise MediaError(f"{name} failed: {text}") from exc
    except subprocess.TimeoutExpired as exc:
        raise MediaError(f"{name} exceeded {TIMEOUT} s") from exc
    return done.stdout, done.stderr.decode("utf-8", "replace")


def probe(path: str | Path) -> dict:
    """Size, exact frame rate and the duration of each stream in seconds."""
    raw, _ = run(
        "ffprobe",
        ["-v", "error", "-show_entries",
         "stream=codec_type,codec_name,width,height,duration,avg_frame_rate,"
         "r_frame_rate,sample_rate,channels:format=duration",
         "-of", "json", source(path)],
    )
    info = json.loads(raw)
    streams = info.get("streams", [])
    total = float(info.get("format", {}).get("duration") or 0)

    def first(kind):
        return next((s for s in streams if s.get("codec_type") == kind), None)

    def rate(text):
        try:
            return Fraction(text or "0")
        except (ValueError, ZeroDivisionError):
            return Fraction(0)

    video, audio = first("video"), first("audio")
    result = {
        "duration": total, "video": None, "audio": None,
        "codecs": [s.get("codec_name") for s in streams],
    }
    if video:
        fps = rate(video.get("avg_frame_rate")) or rate(video.get("r_frame_rate"))
        result["video"] = {
            "width": int(video["width"]), "height": int(video["height"]),
            "fps": fps, "nominal_fps": rate(video.get("r_frame_rate")),
            "duration": float(video.get("duration") or total),
        }
    if audio:
        result["audio"] = {
            "duration": float(audio.get("duration") or total),
            "rate": int(audio.get("sample_rate") or 0),
            "channels": int(audio.get("channels") or 0),
        }
    return result


def frames(
    path: str | Path, fps: Fraction, width: int, height: int
) -> Iterator[np.ndarray]:
    """RGB frames at a constant rate, streamed so long videos stay in memory."""
    chain = f"fps={fps.numerator}/{fps.denominator},scale={width}:{height}:flags=area"
    size = width * height * 3
    # A file, not a pipe: an unread stderr pipe can block ffmpeg.
    with tempfile.TemporaryFile() as errors:
        process = subprocess.Popen(
            [tool("ffmpeg"), "-v", "error", "-nostdin", "-i", source(path),
             "-map", "0:v:0", "-an", "-sn", "-vf", chain,
             "-fps_mode", "passthrough", "-pix_fmt", "rgb24", "-f", "rawvideo",
             "pipe:1"],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=errors,
            creationflags=QUIET,
        )
        expired = threading.Event()

        def stop():
            expired.set()
            process.kill()

        timer = threading.Timer(TIMEOUT, stop)
        timer.daemon = True
        timer.start()
        finished = False
        try:
            while len(raw := process.stdout.read(size)) == size:
                yield np.frombuffer(raw, np.uint8).reshape(height, width, 3)
            finished = True
        finally:
            timer.cancel()
            if not finished:
                process.kill()
            process.stdout.close()
            process.wait()
        if expired.is_set():
            raise MediaError(f"decoding exceeded {TIMEOUT} s")
        if process.returncode or raw:
            errors.seek(0)
            text = errors.read()[-2000:].decode("utf-8", "replace")
            raise MediaError(f"decoding failed: {text or 'truncated frame'}")
