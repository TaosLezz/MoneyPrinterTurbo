"""Files the user sends to the Studio: checked, stored under the app's data folder, and
referred to by server-chosen ids. A path from the browser is never trusted.

Purposes and limits (bytes) are fixed here. Each upload is checked by its magic bytes and
then by the real decoder (ffprobe for audio and video, Pillow for images, a UTF-8 check for
subtitles). Abandoned uploads (no use for 48 hours) are removed at start-up and once a day.
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
import unicodedata
import uuid
from dataclasses import dataclass
from pathlib import Path

from loguru import logger

from app.paths import storage_root
from app.studio.contracts import MediaRef
from app.studio.errors import StudioError

MB = 1024 * 1024
CHUNK = 1024 * 1024
MAX_AGE_SECONDS = 48 * 3600
MAX_IMAGE_PIXELS = 80_000_000
_ID = re.compile(r"^[0-9a-f]{32}$")


@dataclass(frozen=True)
class Purpose:
    name: str
    limit: int
    exts: frozenset[str]
    label: str


PURPOSES: dict[str, Purpose] = {
    p.name: p for p in (
        Purpose("material", 200 * MB, frozenset({".mp4", ".mov", ".webm", ".mkv", ".png", ".jpg", ".jpeg", ".webp"}),
                "Tư liệu video hoặc ảnh"),
        Purpose("voice_reference", 50 * MB, frozenset({".wav", ".mp3", ".m4a", ".flac", ".ogg", ".mp4", ".mov"}),
                "Mẫu giọng"),
        Purpose("voiceover", 50 * MB, frozenset({".wav", ".mp3", ".m4a", ".flac", ".ogg"}), "Lời đọc"),
        Purpose("bgm", 30 * MB, frozenset({".mp3", ".wav", ".m4a", ".flac", ".ogg"}), "Nhạc nền"),
        Purpose("product_photo", 32 * MB, frozenset({".png", ".jpg", ".jpeg", ".webp", ".avif", ".bmp"}),
                "Ảnh sản phẩm"),
        Purpose("model_3d", 100 * MB, frozenset({".glb"}), "Mẫu 3D"),
        Purpose("sample_video", 150 * MB, frozenset({".mp4", ".mov", ".webm", ".mkv"}), "Video mẫu"),
        Purpose("subtitle", 2 * MB, frozenset({".srt", ".vtt"}), "Phụ đề"),
    )
}

_MAGIC_OK = {
    ".mp4": lambda h: h[4:8] == b"ftyp", ".mov": lambda h: h[4:8] in (b"ftyp", b"moov", b"wide", b"mdat"),
    ".m4a": lambda h: h[4:8] == b"ftyp", ".webm": lambda h: h[:4] == b"\x1a\x45\xdf\xa3",
    ".mkv": lambda h: h[:4] == b"\x1a\x45\xdf\xa3", ".mp3": lambda h: h[:3] == b"ID3" or h[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2"),
    ".wav": lambda h: h[:4] == b"RIFF" and h[8:12] == b"WAVE", ".flac": lambda h: h[:4] == b"fLaC",
    ".ogg": lambda h: h[:4] == b"OggS", ".png": lambda h: h[:8] == b"\x89PNG\r\n\x1a\n",
    ".jpg": lambda h: h[:3] == b"\xff\xd8\xff", ".jpeg": lambda h: h[:3] == b"\xff\xd8\xff",
    ".webp": lambda h: h[:4] == b"RIFF" and h[8:12] == b"WEBP", ".glb": lambda h: h[:4] == b"glTF",
    ".avif": lambda h: h[4:8] == b"ftyp" and h[8:12] in (b"avif", b"avis"),
    ".bmp": lambda h: h[:2] == b"BM",
}
_MEDIA_EXT = {".mp4", ".mov", ".webm", ".mkv", ".mp3", ".wav", ".m4a", ".flac", ".ogg"}
_IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".avif", ".bmp"}
_VIDEO_EXT = {".mp4", ".mov", ".webm", ".mkv"}


def upload_root() -> Path:
    folder = storage_root() / "studio" / "uploads"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def purpose_info(purpose: str) -> Purpose:
    found = PURPOSES.get(purpose)
    if found is None:
        raise StudioError(404, "not_found", "Loại tệp này không tồn tại.")
    return found


def safe_display_name(name: str | None) -> str:
    """The name the user knows: Unicode kept, folders and control characters removed."""
    base = (name or "file").replace("\\", "/").split("/")[-1]
    base = "".join(ch for ch in unicodedata.normalize("NFC", base) if ch.isprintable())
    base = base.strip().strip(".") or "file"
    return base[:120]


def _write_atomic(target: Path, text: str) -> None:
    """Write through a temp file and replace, so a crash never leaves half a record."""
    temp = target.with_name(target.name + ".tmp")
    temp.write_text(text, encoding="utf-8")
    os.replace(temp, target)


def _meta_path(upload_id: str) -> Path:
    return upload_root() / f"{upload_id}.json"


def _check_id(upload_id: str) -> None:
    if not _ID.match(upload_id or ""):
        raise StudioError(404, "not_found", "Không tìm thấy tệp này.")


def _sniff_ok(ext: str, head: bytes) -> bool:
    if ext in (".srt", ".vtt"):
        return b"\x00" not in head[:4096]
    check = _MAGIC_OK.get(ext)
    return bool(check and check(head))


def _probe_media(path: Path, ext: str) -> None:
    from app.studio import thumbs

    facts = thumbs.probe(path)
    if facts is None:
        if thumbs._ffprobe() is None:
            raise StudioError(424, "ffmpeg_missing", "Chưa có FFmpeg nên chưa kiểm tra được tệp này.",
                              "Cài FFmpeg rồi thử lại.")
        raise StudioError(422, "upload_unreadable", "Tệp này bị hỏng hoặc không phải âm thanh/video.",
                          "Thử xuất lại file rồi tải lên.")
    if ext in _VIDEO_EXT and not facts.get("duration"):
        raise StudioError(422, "upload_unreadable", "Không đọc được thời lượng của video này.")


def _verify_image(path: Path) -> None:
    from PIL import Image, features

    if path.suffix.lower() == ".avif" and not features.check("avif"):
        path.unlink(missing_ok=True)
        raise StudioError(415, "avif_unsupported",
                          "Máy này chưa đọc được ảnh AVIF.",
                          "Lưu lại ảnh dạng PNG, JPG hoặc WEBP rồi tải lên.")
    try:
        with Image.open(path) as image:
            image.verify()
        with Image.open(path) as image:
            if image.width * image.height > MAX_IMAGE_PIXELS:
                raise StudioError(422, "image_too_large", "Ảnh có kích thước quá lớn.",
                                  "Thu nhỏ ảnh rồi tải lại.")
    except StudioError:
        raise
    except Exception:
        raise StudioError(422, "upload_unreadable", "Ảnh này bị hỏng hoặc không đọc được.",
                          "Thử lưu lại ảnh rồi tải lên.")


def store(purpose: str, original_name: str | None, source) -> dict:
    """Stream ``source`` (a binary file object) to disk, check it and return its record."""
    info = purpose_info(purpose)
    display = safe_display_name(original_name)
    ext = Path(display).suffix.lower()
    if ext not in info.exts:
        raise StudioError(415, "upload_type_refused", f"{info.label}: định dạng file này chưa được hỗ trợ.",
                          "Chọn file đúng định dạng: " + ", ".join(sorted(e[1:] for e in info.exts)) + ".")
    upload_id = uuid.uuid4().hex
    temp = upload_root() / f"{upload_id}.part"
    total = 0
    head = b""
    try:
        with open(temp, "wb") as out:
            while True:
                chunk = source.read(CHUNK)
                if not chunk:
                    break
                total += len(chunk)
                if total > info.limit:
                    raise StudioError(413, "upload_too_large",
                                      f"{info.label} lớn hơn {info.limit // MB} MB.",
                                      "Nén hoặc cắt file nhỏ hơn rồi thử lại.")
                if len(head) < 4096:
                    head += chunk[: 4096 - len(head)]
                out.write(chunk)
        if total == 0:
            raise StudioError(422, "upload_empty", "Tệp rỗng.", "Chọn file khác.")
        if not _sniff_ok(ext, head):
            raise StudioError(415, "upload_type_refused", "Nội dung file không khớp với đuôi file.",
                              "Xuất lại file đúng định dạng rồi tải lên.")
        final = upload_root() / f"{upload_id}{ext}"
        os.replace(temp, final)
        if ext in _IMAGE_EXT:
            _verify_image(final)
        elif ext in _MEDIA_EXT:
            _probe_media(final, ext)
        elif ext in (".srt", ".vtt"):
            try:
                final.read_bytes().decode("utf-8-sig")
            except UnicodeDecodeError:
                raise StudioError(422, "upload_unreadable", "Phụ đề phải được lưu bằng UTF-8.",
                                  "Lưu lại file phụ đề với mã UTF-8.")
        _write_atomic(_meta_path(upload_id), json.dumps({
            "id": upload_id, "purpose": purpose, "ext": ext, "name": display,
            "size": total, "created_at": time.time(),
        }, ensure_ascii=False))
    except BaseException:
        temp.unlink(missing_ok=True)
        for leftover in upload_root().glob(f"{upload_id}.*"):
            if leftover.suffix != ".json":
                leftover.unlink(missing_ok=True)
        raise
    return load(upload_id)


def load(upload_id: str) -> dict:
    _check_id(upload_id)
    try:
        return json.loads(_meta_path(upload_id).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise StudioError(404, "not_found", "Không tìm thấy tệp này.")


def file_of(record: dict) -> Path:
    path = upload_root() / f"{record['id']}{record['ext']}"
    real = os.path.realpath(path)
    if os.path.commonpath([os.path.realpath(upload_root()), real]) != os.path.realpath(upload_root()):
        raise StudioError(404, "not_found", "Không tìm thấy tệp này.")
    if not path.is_file():
        raise StudioError(404, "not_found", "Không tìm thấy tệp này.")
    return path


def resolve_upload(upload_id: str, purpose: str) -> Path:
    """For engines: the file of an upload, only when it was made for ``purpose``."""
    record = load(upload_id)
    if record.get("purpose") != purpose:
        raise StudioError(400, "upload_purpose", "Tệp này không dùng cho mục đích này.")
    return file_of(record)


def media_ref(record: dict) -> MediaRef:
    from app.studio import media

    return media.ref("studio-uploads", f"{record['id']}{record['ext']}")


def delete(upload_id: str) -> None:
    _check_id(upload_id)
    root = upload_root()
    removed = False
    for path in root.glob(f"{upload_id}.*"):
        if path.parent == root:
            path.unlink(missing_ok=True)
            removed = True
    if not removed:
        raise StudioError(404, "not_found", "Không tìm thấy tệp này.")


def cleanup(now: float | None = None) -> int:
    """Remove uploads older than 48 hours, and stale partial files. Returns the count."""
    current = time.time() if now is None else now
    root = upload_root()
    count = 0
    for path in root.iterdir():
        if not path.is_file() or path.is_symlink():
            continue
        if current - path.stat().st_mtime < MAX_AGE_SECONDS:
            continue
        try:
            path.unlink()
            count += 1
        except OSError:
            logger.warning("studio upload cleanup skipped one file")
    return count


_timer_stop: threading.Event | None = None


def start_cleanup_timer() -> threading.Event:
    """Clean now, then once a day, in a daemon thread. Set the returned event to stop it."""
    global _timer_stop
    stop = threading.Event()
    _timer_stop = stop

    def run() -> None:
        while True:
            try:
                cleanup()
            except Exception:
                logger.warning("studio upload cleanup failed")
            if stop.wait(24 * 3600):
                return

    threading.Thread(target=run, name="studio-upload-cleanup", daemon=True).start()
    return stop
