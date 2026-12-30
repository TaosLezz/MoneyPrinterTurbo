"""Posters, scaled stills, media facts and waveform peaks for the Studio.

Everything derived lives in the app's data folder (``storage/studio/cache``), never next
to the source file. Cache keys include the source path, mtime, size and the requested
width, so a changed file produces a new entry. The cache has a total size bound and is
trimmed least-recently-used first.

Rules that keep the page fast:

* ``enrich`` (used by list endpoints) reads only the on-disk probe cache. Missing facts
  become ``null`` and a background thread warms them, so a list of hundreds of files never
  runs ffprobe in the request.
* At most ``MAX_CONCURRENT`` ffmpeg/ffprobe runs at a time, each with a timeout.
* When a still cannot be made, the endpoint answers 404 with code ``no_poster``.
"""

from __future__ import annotations

import array
import hashlib
import json
import os
import queue
import shutil
import subprocess
import sys
import threading
import uuid
from pathlib import Path

from loguru import logger

from app.paths import storage_root
from app.studio.contracts import MediaRef
from app.studio.errors import StudioError

MAX_CONCURRENT = 2
TIMEOUT_SECONDS = 25
CACHE_LIMIT_BYTES = 300 * 1024 * 1024
WIDTHS = (320, 640)
PEAK_BINS = (50, 100, 200, 400, 800)
_QUIET = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_gate = threading.BoundedSemaphore(MAX_CONCURRENT)
_warm_lock = threading.Lock()
_warming: set[str] = set()
_to_warm: queue.Queue[Path] = queue.Queue()
_workers = 0
_WARM_WORKERS = 2
_unreadable: set[str] = set()  # not asked again until the file changes


def cache_dir() -> Path:
    folder = storage_root() / "studio" / "cache"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _ffmpeg() -> str | None:
    """Same lookup as the classic pipeline (config, PATH, bundled imageio binary)."""
    try:
        from app.utils.utils import get_ffmpeg_binary

        found = get_ffmpeg_binary()
    except Exception:
        found = shutil.which("ffmpeg")
    if found and (Path(found).is_file() or shutil.which(found)):
        return found
    return None


def _ffprobe() -> str | None:
    ffmpeg = _ffmpeg()
    if ffmpeg and Path(ffmpeg).is_file():
        sibling = Path(ffmpeg).with_name("ffprobe" + (".exe" if os.name == "nt" else ""))
        if sibling.is_file():
            return str(sibling)
    return shutil.which("ffprobe")


def _run(args: list[str], timeout: int = TIMEOUT_SECONDS) -> bytes:
    with _gate:
        completed = subprocess.run(
            args, capture_output=True, timeout=timeout, creationflags=_QUIET, check=False
        )
    if completed.returncode != 0:
        raise StudioError(422, "no_poster", "Không tạo được ảnh xem trước cho file này.")
    return completed.stdout


def _key(path: Path, *parts: object) -> str:
    info = path.stat()
    raw = "|".join([str(path.resolve()), str(info.st_mtime_ns), str(info.st_size), *map(str, parts)])
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:40]


def _touch(path: Path) -> None:
    try:
        os.utime(path, None)
    except OSError:
        pass


def trim_cache(limit: int = CACHE_LIMIT_BYTES) -> None:
    """Delete least-recently-used cache files until the folder is under ``limit`` bytes."""
    folder = cache_dir()
    files = []
    for path in folder.iterdir():
        try:  # another request may finish or remove a file while this one looks
            info = path.stat()
        except OSError:
            continue
        if path.is_file():
            files.append((info.st_mtime, info.st_size, path))
    total = sum(size for _, size, _ in files)
    for _, size, path in sorted(files, key=lambda item: item[:2]):
        if total <= limit:
            break
        try:
            path.unlink()
            total -= size
        except OSError:
            continue


def _part(dest: Path, suffix: str = "") -> Path:
    """A temp file of this call only: two requests may prepare the same picture at the same time."""
    return dest.with_name(f"{dest.stem}.{uuid.uuid4().hex[:8]}.part{suffix}")


def _store(temp: Path, final: Path) -> Path:
    os.replace(temp, final)
    trim_cache()
    return final


def _poster_from_video(source: Path, width: int, dest: Path) -> None:
    ffmpeg = _ffmpeg()
    if ffmpeg is None:
        raise StudioError(424, "ffmpeg_missing", "Chưa có FFmpeg nên chưa tạo được ảnh xem trước.",
                          "Cài FFmpeg rồi thử lại.")
    facts = probe(source) or {}
    duration = facts.get("duration") or 0.0
    # Skip black openings: try about 10 % into the film, then a little later, then the start.
    seeks = [duration * 0.10, duration * 0.30, 0.0] if duration > 1 else [0.0]
    temp = _part(dest, ".jpg")
    for seek in seeks:
        args = [ffmpeg, "-v", "error", "-nostdin", "-y", "-ss", f"{seek:.2f}", "-i", str(source),
                "-frames:v", "1", "-vf", f"scale={width}:-2", "-q:v", "4", str(temp)]
        try:
            _run(args)
        except StudioError:
            continue
        if temp.is_file() and temp.stat().st_size > 1500:  # tiny files are nearly black frames
            _store(temp, dest)
            return
    temp.unlink(missing_ok=True)
    raise StudioError(422, "no_poster", "Không tạo được ảnh xem trước cho file này.")


def _poster_from_image(source: Path, width: int, dest: Path) -> None:
    from PIL import Image, ImageOps

    try:
        with Image.open(source) as image:
            if image.width * image.height > 80_000_000:
                raise StudioError(422, "no_poster", "Ảnh quá lớn để xem trước.")
            image = ImageOps.exif_transpose(image).convert("RGB")
            image.thumbnail((width, width * 4))
            temp = _part(dest, ".jpg")
            image.save(temp, "JPEG", quality=82)
    except StudioError:
        raise
    except Exception:
        raise StudioError(422, "no_poster", "Không đọc được ảnh này.")
    _store(temp, dest)


def poster(path: Path, kind: str, width: int = 320) -> Path:
    """A jpg still of ``width`` pixels, cached. Raises StudioError(404, 'no_poster')."""
    if width not in WIDTHS:
        width = 320 if width < 480 else 640
    dest = cache_dir() / f"poster-{_key(path, kind, width)}.jpg"
    if dest.is_file():
        _touch(dest)
        return dest
    if kind == "video":
        _poster_from_video(path, width, dest)
    elif kind == "image":
        _poster_from_image(path, width, dest)
    else:
        raise StudioError(404, "no_poster", "File này không có ảnh xem trước.")
    return dest


def probe(path: Path) -> dict | None:
    """Duration, width, height via ffprobe, cached on disk. None when it cannot be read."""
    cached = cached_probe(path)
    if cached is not None:
        return cached
    ffprobe = _ffprobe()
    if ffprobe is None:
        return None
    try:
        raw = _run([ffprobe, "-v", "error", "-print_format", "json", "-show_entries",
                    "format=duration:stream=codec_type,width,height", str(path)], timeout=15)
        data = json.loads(raw.decode("utf-8", "replace") or "{}")
    except (StudioError, subprocess.TimeoutExpired, ValueError):
        return None
    video = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), {})
    try:
        duration = float(data.get("format", {}).get("duration") or 0)
    except ValueError:
        duration = 0.0
    facts = {"duration": round(duration, 3) if duration else None,
             "width": video.get("width"), "height": video.get("height")}
    dest = cache_dir() / f"probe-{_key(path)}.json"
    temp = _part(dest)
    temp.write_text(json.dumps(facts), encoding="utf-8")
    _store(temp, dest)
    return facts


def cached_probe(path: Path) -> dict | None:
    dest = cache_dir() / f"probe-{_key(path)}.json"
    if not dest.is_file():
        return None
    try:
        return json.loads(dest.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def warm(path: Path) -> None:
    """Probe in the background so the next list call has the facts. Never blocks."""
    global _workers
    marker = str(path)
    with _warm_lock:
        if marker in _warming or _key(path) in _unreadable:
            return
        _warming.add(marker)
        _to_warm.put(path)
        # A folder with hundreds of old videos must not start hundreds of ffprobe processes.
        if _workers < _WARM_WORKERS:
            _workers += 1
            threading.Thread(target=_warm_up, name="studio-probe", daemon=True).start()


def _warm_up() -> None:
    global _workers
    while True:
        try:
            path = _to_warm.get(timeout=2)
        except queue.Empty:
            with _warm_lock:
                if _to_warm.empty():
                    _workers -= 1
                    return
            continue
        try:
            if probe(path) is None:
                _unreadable.add(_key(path))
        except Exception:
            logger.debug("studio probe warm-up failed")
        finally:
            with _warm_lock:
                _warming.discard(str(path))


def enrich(item: MediaRef, path: Path) -> MediaRef:
    """Fill duration, width and height from the cache only; queue a warm-up if missing."""
    if item.kind not in ("video", "audio", "image"):
        return item
    facts = cached_probe(path)
    if facts is None:
        warm(path)
        return item
    item.duration = facts.get("duration")
    item.width = facts.get("width")
    item.height = facts.get("height")
    return item


def peaks(path: Path, bins: int = 400) -> list[float]:
    """Normalised 0..1 peak per bin from mono 8 kHz audio. Cached as JSON."""
    if bins not in PEAK_BINS:
        bins = min(PEAK_BINS, key=lambda b: abs(b - bins))
    dest = cache_dir() / f"peaks-{_key(path, bins)}.json"
    if dest.is_file():
        _touch(dest)
        return json.loads(dest.read_text(encoding="utf-8"))
    ffmpeg = _ffmpeg()
    if ffmpeg is None:
        raise StudioError(424, "ffmpeg_missing", "Chưa có FFmpeg nên chưa vẽ được sóng âm.",
                          "Cài FFmpeg rồi thử lại.")
    with _gate:
        completed = subprocess.run(
            [ffmpeg, "-v", "error", "-nostdin", "-i", str(path), "-vn", "-ac", "1",
             "-ar", "8000", "-f", "s16le", "-"],
            capture_output=True, timeout=120, creationflags=_QUIET, check=False,
        )
    if completed.returncode != 0 or not completed.stdout:
        raise StudioError(422, "no_audio", "File này không có tiếng để vẽ sóng âm.")
    raw = completed.stdout
    samples = array.array("h")
    samples.frombytes(raw[: len(raw) - len(raw) % 2])
    if sys.byteorder == "big":
        samples.byteswap()
    total = len(samples)
    if total == 0:
        values = [0.0] * bins
    else:
        size = max(1, total // bins)
        values = []
        for index in range(bins):
            chunk = samples[index * size:(index + 1) * size] if index < bins - 1 else samples[index * size:]
            values.append(max((abs(v) for v in chunk), default=0) / 32768)
        top = max(values) or 1.0
        values = [round(v / top, 3) for v in values]
    temp = _part(dest)
    temp.write_text(json.dumps(values), encoding="utf-8")
    _store(temp, dest)
    return values
