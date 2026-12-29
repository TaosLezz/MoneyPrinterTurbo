"""Offline MP4 analysis. Audio envelope adapted from Video Code Studio (MIT).
See VIDEO_CODE_STUDIO_LICENSE.txt for attribution.
"""

import hashlib
import io
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

import numpy as np
from PIL import Image, ImageDraw

LIMIT = 150 * 1024**2
MAX_TIME = 120
RATE = 6
NAME = re.compile(r"Video-(\d{8}-\d{6}-[a-f0-9]{6})\.mp4")


def local_videos(folder):
    return sorted(
        (
            p.name
            for p in folder.glob("Video-*.mp4")
            if NAME.fullmatch(p.name)
            and p.is_file()
            and not p.is_symlink()
            and p.resolve().parent == folder.resolve()
            and p.stat().st_size <= LIMIT
        ),
        reverse=True,
    )


def read_local(folder, jobs, name):
    match = NAME.fullmatch(name)
    if not match or name not in local_videos(folder):
        raise ValueError("Video không còn trong thư mục xuất.")
    with (folder / name).open("rb") as f:
        data = f.read(LIMIT + 1)
    side = jobs / (match[1] + ".library.json")
    try:
        if (
            side.is_symlink()
            or side.resolve().parent != jobs.resolve()
            or side.stat().st_size > 4_000_000
        ):
            return data, None
        record = json.loads(side.read_text("utf-8"))
        if (
            isinstance(record, dict)
            and record.get("output") == hashlib.sha256(data).hexdigest()
        ):
            return data, record
    except (OSError, ValueError, RecursionError):
        pass
    return data, None


def _tool(program, path, options):
    exe = shutil.which(program)
    if not exe:
        raise ValueError("Cần cài FFmpeg và FFprobe.")
    cmd = [exe, "-v", "error", "-max_alloc", "134217728"]
    if program == "ffmpeg":
        cmd += ["-nostdin", "-n", "-threads", "2", "-filter_threads", "1", "-xerror"]
    cmd += [
        "-protocol_whitelist",
        "file",
        "-f",
        "mov",
        "-enable_drefs",
        "0",
        "-use_absolute_path",
        "0",
        "-i",
        str(path),
    ]
    # Never pass user names, URLs, playlists, provider keys or shell commands.
    env = {
        k: v
        for k, v in os.environ.items()
        if k.upper() in {"SYSTEMROOT", "WINDIR", "TEMP", "TMP", "LANG", "LC_ALL"}
    }
    try:
        return subprocess.run(
            cmd + options,
            check=True,
            timeout=75,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            env=env,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ).stdout
    except (OSError, subprocess.SubprocessError):
        raise ValueError(
            "Không giải mã được MP4 hoặc đã quá thời gian xử lý."
        ) from None


def _decode(path):
    info = json.loads(
        _tool(
            "ffprobe",
            path,
            [
                "-show_entries",
                "stream=codec_type,codec_name,width,height,duration,avg_frame_rate:format=duration",
                "-of",
                "json",
            ],
        )
    )
    streams = info.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), {})
    w, h = int(video.get("width", 0)), int(video.get("height", 0))
    duration = float(video.get("duration") or info.get("format", {}).get("duration", 0))
    if not (
        0.5 <= duration <= MAX_TIME
        and 16 <= min(w, h)
        and max(w, h) <= 4096
        and w * h <= 9_000_000
    ):
        raise ValueError("Cần MP4 dài 0,5–120 giây, kích thước tối đa 4K.")
    if video.get("codec_name") not in ("h264", "hevc", "vp9", "av1", "mpeg4"):
        raise ValueError("Bộ mã video không hỗ trợ. Hãy xuất MP4 H.264.")
    a, b = (max(2, round(x * 224 / max(w, h))) for x in (w, h))
    args = ["-t", str(duration)]
    raw = _tool(
        "ffmpeg",
        path,
        args
        + [
            "-map",
            "0:v:0",
            "-an",
            "-vf",
            f"fps={RATE},scale={a}:{b}",
            "-frames:v",
            str(MAX_TIME * RATE),
            "-pix_fmt",
            "rgb24",
            "-f",
            "rawvideo",
            "pipe:1",
        ],
    )
    frames = np.frombuffer(raw, dtype=np.uint8).reshape(-1, b, a, 3)
    if len(frames) < max(1, duration * RATE - 2):
        raise ValueError("Thiếu khung hình. Hãy kiểm tra video nguồn.")
    audio = None
    if any(s["codec_type"] == "audio" for s in streams):
        pcm = _tool(
            "ffmpeg",
            path,
            args
            + [
                "-map",
                "0:a:0",
                "-vn",
                "-ac",
                "1",
                "-ar",
                "8000",
                "-f",
                "s16le",
                "pipe:1",
            ],
        )
        audio = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768
    return duration, w, h, frames, audio


def audio_metrics(samples):
    if samples is None or len(samples) < 160:
        return {"present": False}, []
    rms = np.sqrt(
        np.mean(samples[: len(samples) // 160 * 160].reshape(-1, 160) ** 2, axis=1)
    )
    edges = np.flatnonzero(
        np.diff(np.r_[False, rms < 10 ** (-35 / 20), False].astype(int))
    )
    pauses = [
        [int(a) / 50, int(b) / 50] for a, b in edges.reshape(-1, 2) if b - a >= 23
    ]
    # Onset autocorrelation at 20 ms intervals, 65–175 BPM. Suppress weak estimates.
    onset = np.maximum(0, np.diff(rms, prepend=rms[0]))
    onset -= onset.mean()
    bpm = None
    if len(onset) >= 300 and onset.std() > 1e-5:
        corr, lag = max(
            (float(np.dot(onset[:-k], onset[k:]) / np.dot(onset, onset)), k)
            for k in range(18, 47)
        )
        if corr >= 0.20:
            bpm = round(3000 / lag)

    def db(x):
        return round(20 * math.log10(max(1e-6, float(x))), 1)

    return (
        dict(
            present=True,
            peak_dbfs=db(np.max(np.abs(samples))),
            rms_dbfs=db(np.sqrt(np.mean(samples**2))),
            pauses=pauses,
            bpm_est=bpm,
        ),
        rms,
    )


def boundaries(duration, delta, record):
    if record and isinstance(record.get("render"), dict):
        counts = record["render"].get("frames")
        if (
            isinstance(counts, list)
            and 1 <= len(counts) <= 60
            and all(type(n) is int and 1 <= n <= MAX_TIME * 30 for n in counts)
            and abs(sum(counts) / 30 - duration) < 0.04
        ):
            return [0.0] + [round(int(n) / 30, 3) for n in np.cumsum(counts)[:-1]] + [
                duration
            ], True
    # Non-maximum suppression across adjacent frames of a dissolve.
    cuts = []
    threshold = max(0.065, 3 * np.median(delta)) if len(delta) else 1
    for i in np.argsort(-delta):
        if delta[i] < threshold or len(cuts) >= 59:
            break
        # Reject continuous motion (e.g. a long pan) instead of splitting every second.
        surround = delta[max(0, i - RATE) : i + RATE + 1]
        if delta[i] < 1.8 * np.median(surround):
            continue
        t = (int(i) + 1) / RATE
        if 0.5 <= t <= duration - 0.5 and all(abs(t - c) >= 0.8 for c in cuts):
            cuts.append(t)
    return [0.0] + sorted(cuts) + [duration], False


def jpeg(image):
    buf = io.BytesIO()
    image.save(buf, "JPEG", quality=87)
    return buf.getvalue()


def analyze(data, record=None):
    if not 12 <= len(data) <= LIMIT or data[4:8] != b"ftyp":
        raise ValueError("Chỉ nhận MP4 có tiêu đề hợp lệ, tối đa 150 MB.")
    with tempfile.TemporaryDirectory(prefix="mpt-ref-") as tmp:
        path = Path(tmp) / "source.mp4"
        with path.open("xb") as f:
            f.write(data)
        duration, w, h, frames, samples = _decode(path)
    tiny = frames[:, ::4, ::4].astype(np.float32) / 255
    delta = np.mean(np.abs(np.diff(tiny, axis=0)), axis=(1, 2, 3))
    edges, exact = boundaries(duration, delta, record)
    audio, rms = audio_metrics(samples)
    wave = Image.new("RGB", (960, 94), "#102b39")
    draw = ImageDraw.Draw(wave)
    for x, v in enumerate(np.array_split(rms, 960)) if len(rms) else []:
        peak = min(44, int(np.max(v, initial=0) * 200))
        draw.line((x, 47 - peak, x, 47 + peak), fill="#67e4cf")
    for t in edges[1:-1]:
        x = int(t / duration * 960)
        draw.line((x, 0, x, 94), fill="#ffb35c", width=2)
    shots, images = [], []
    for i, (start, end) in enumerate(zip(edges, edges[1:]), 1):
        first = min(len(frames) - 1, round(start * RATE))
        stop = min(len(frames), max(first + 1, round(end * RATE)))
        chunk = frames[first:stop]
        strip = Image.new("RGB", (3 * frames.shape[2] + 8, frames.shape[1]), "#112b38")
        for j, fraction in enumerate((0.1, 0.5, 0.9)):
            strip.paste(
                Image.fromarray(chunk[int(len(chunk) * fraction)]),
                ((frames.shape[2] + 4) * j, 0),
            )
        motion = delta[first : stop - 1]
        warnings = []
        if len(motion) and np.mean(motion) < 0.002 and end - start > 1:
            warnings.append("Ít chuyển động")
        if float(chunk.mean()) < 14:
            warnings.append("Rất tối")
        if end - start < 0.75:
            warnings.append("Cảnh ngắn")
        shots.append(
            dict(
                id=i,
                start=round(start, 3),
                end=round(end, 3),
                duration=round(end - start, 3),
                checks=warnings,
            )
        )
        images.append(jpeg(strip))
    return (
        dict(
            duration=round(duration, 3),
            width=w,
            height=h,
            source="studio" if exact else "estimate",
            audio=audio,
            shots=shots,
        ),
        images,
        jpeg(wave),
    )


def narration_lines(record, count, source):
    """Narration per shot, only when the record is a verified Studio film with matching scenes."""
    if not record or source != "studio":
        return []
    story = record.get("story")
    scenes = story.get("scenes") if isinstance(story, dict) else None
    if isinstance(scenes, list) and len(scenes) == count:
        return [
            str(s.get("narration", ""))[:600] if isinstance(s, dict) else ""
            for s in scenes
        ]
    return []


def _request_main(path):
    """Analyse one request written by the studio and write its results into ``out``.

    ``source`` is ``{"kind": "local", "output", "jobs", "name"}`` or ``{"kind": "upload", "path"}``.
    Writes ``report.json`` (report, narration, source label), ``shot-NN.jpg`` and ``wave.jpg``
    atomically at the end. Prints ``STEP`` lines, then ``FAILED <Vietnamese>`` on error.
    """
    import sys

    def step(text):
        print("STEP " + text, flush=True)

    try:
        request = json.loads(Path(path).read_text("utf8"))
        source = request["source"]
        step("Đọc khung hình và âm thanh")
        if source["kind"] == "local":
            data, record = read_local(Path(source["output"]), Path(source["jobs"]), source["name"])
        elif source["kind"] == "upload":
            upload = Path(source["path"])
            if upload.stat().st_size > LIMIT:
                raise ValueError("Tệp vượt quá 150 MB.")
            data, record = upload.read_bytes(), None
        else:
            raise ValueError("Nguồn video không hợp lệ.")
        report, images, wave = analyze(data, record)
        step("Ghi báo cáo và ảnh")
        out = Path(request["out"])
        out.mkdir(parents=True, exist_ok=True)
        for i, raw in enumerate(images, 1):
            (out / f"shot-{i:02}.jpg").write_bytes(raw)
        (out / "wave.jpg").write_bytes(wave)
        payload = {
            "label": source.get("label", ""),
            "report": report,
            "narration": narration_lines(record, len(images), report["source"]),
        }
        tmp = out / "report.json.part"
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), "utf8")
        tmp.replace(out / "report.json")
        return 0
    except ValueError as exc:
        print(f"FAILED {exc}", flush=True)
        return 1
    except (OSError, KeyError, TypeError, OverflowError, MemoryError) as exc:
        print("FAILED Không phân tích được video. Kiểm tra định dạng MP4, giới hạn tệp và FFmpeg/FFprobe.", flush=True)
        print(f"detail {type(exc).__name__}", file=sys.stderr, flush=True)
        return 1


if __name__ == "__main__":
    import sys

    if sys.argv[1:2] != ["--request"] or len(sys.argv) != 3:
        print("FAILED Yêu cầu không hợp lệ.", flush=True)
        sys.exit(2)
    sys.exit(_request_main(sys.argv[2]))
