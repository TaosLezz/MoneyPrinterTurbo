"""Serve files that the Studio shows, without ever handing out a path.

Roots are allow-listed by key. Each key maps to a function, so environment overrides
(``MPT_CREATIVE_HOME``, ``MPT_HOME``) are read at request time and tests can point them
at ``tmp_path``. A file is reachable only as ``/media/<root>/<relative path>``.

Refused, always: ``..``, absolute paths, drive letters, UNC paths, alternate data streams
(``name:stream``), Windows reserved device names, hidden files and folders, symlinks at
any level, and extensions that could run as active content or leak secrets.
"""

from __future__ import annotations

import os
import re
import threading
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote

from app.paths import storage_root
from app.studio.contracts import MediaKind, MediaRef
from app.studio.errors import StudioError

CHUNK = 256 * 1024

# Extension -> (kind, mime). Nothing outside this list is ever served.
_TYPES: dict[str, tuple[str, str]] = {
    ".mp4": ("video", "video/mp4"),
    ".mov": ("video", "video/quicktime"),
    ".webm": ("video", "video/webm"),
    ".mkv": ("video", "video/x-matroska"),
    ".mp3": ("audio", "audio/mpeg"),
    ".wav": ("audio", "audio/wav"),
    ".m4a": ("audio", "audio/mp4"),
    ".ogg": ("audio", "audio/ogg"),
    ".flac": ("audio", "audio/flac"),
    ".png": ("image", "image/png"),
    ".jpg": ("image", "image/jpeg"),
    ".jpeg": ("image", "image/jpeg"),
    ".webp": ("image", "image/webp"),
    ".avif": ("image", "image/avif"),
    ".bmp": ("image", "image/bmp"),
    ".srt": ("file", "application/x-subrip"),
    ".vtt": ("file", "text/vtt"),
    ".json": ("file", "application/json"),
    ".txt": ("text", "text/plain"),
    ".zip": ("file", "application/zip"),
    ".ttf": ("file", "font/ttf"),
    ".otf": ("file", "font/otf"),
    ".ttc": ("file", "font/collection"),
    ".glb": ("file", "model/gltf-binary"),
}

AUDIO_EXT = frozenset({".mp3", ".wav", ".m4a", ".ogg", ".flac"})
VIDEO_EXT = frozenset({".mp4", ".mov", ".webm", ".mkv"})
IMAGE_EXT = frozenset({".png", ".jpg", ".jpeg", ".webp", ".avif", ".bmp"})
FONT_EXT = frozenset({".ttf", ".otf", ".ttc"})
SUBTITLE_EXT = frozenset({".srt", ".vtt"})
# Text and data files (.json, .txt, .zip, subtitles) are served only from these roots.
TEXT_ROOTS = frozenset({"creative-videos", "creative-models", "classic-tasks",
                        "vn-outputs", "vn-web-jobs"})

# Reserved Windows device names, with or without an extension.
_RESERVED = re.compile(r"^(con|prn|aux|nul|com[0-9]|lpt[0-9])(\..*)?$", re.IGNORECASE)
# Bookkeeping files of the durable runner: never served, even though .json is allowed.
_INTERNAL_NAMES = {"job.json", "alive.lock", "record.lock", "claim", "gpu.lock"}
_DRIVE = re.compile(r"^[A-Za-z]:")


def _creative_home() -> Path:
    return Path(os.environ.get("MPT_CREATIVE_HOME", storage_root() / "creative"))


def _classic_tasks() -> Path:
    from app.utils import utils

    return Path(utils.task_dir())


def _studio_jobs() -> Path:
    from app.studio.background import jobs_root

    return jobs_root()


def _vn_home() -> Path:
    from vn.paths import HOME  # imported lazily: reads storage/vn-local.json

    return Path(HOME)


def _vn_work() -> Path:
    from vn.paths import WORK

    return Path(WORK)


def _uploads() -> Path:
    from app.studio.uploads import upload_root

    return upload_root()


def _bgm_user() -> Path:
    from app.services.bgm import uploaded_bgm_dir

    return Path(uploaded_bgm_dir(create=False))


def _resource(sub: str) -> Callable[[], Path]:
    def factory() -> Path:
        from app.utils import utils

        return Path(utils.resource_dir(sub))

    return factory


# Key -> folder. Add a root here, once, to expose a new folder to the Studio.
ROOTS: dict[str, Callable[[], Path]] = {
    "creative-videos": lambda: _creative_home() / "videos",
    "creative-models": lambda: _creative_home() / "models",
    "classic-tasks": _classic_tasks,
    "vn-outputs": lambda: _vn_home() / "outputs",
    "vn-web-jobs": lambda: _vn_work() / "web_jobs",
    "vn-voice-samples": lambda: _vn_work() / "voice-profiles",
    "vn-trends": lambda: _vn_work() / "trends",
    "studio-uploads": _uploads,
    "bgm-user": _bgm_user,
    "bgm-builtin": _resource("songs"),
    "fonts": _resource("fonts"),
    "studio-jobs": _studio_jobs,
}

# Audio-only roots: a voice sample or a song is never served as anything else.
AUDIO_ROOTS = frozenset({"vn-voice-samples", "vn-trends", "bgm-user", "bgm-builtin"})
FONT_ROOTS = frozenset({"fonts"})


def register_root(key: str, folder: Callable[[], Path]) -> None:
    """Expose one more folder. ``folder`` is called on each request."""
    if not re.fullmatch(r"[a-z][a-z0-9-]{1,40}", key):
        raise ValueError("root key must be lowercase letters, digits and dashes")
    ROOTS[key] = folder


def allowed_extensions(key: str | None) -> frozenset[str]:
    """Extensions a root may serve. Unknown roots and no root: everything in ``_TYPES``."""
    if key in AUDIO_ROOTS:
        return AUDIO_EXT
    if key in FONT_ROOTS:
        return FONT_EXT
    if key == "studio-uploads":
        return VIDEO_EXT | AUDIO_EXT | IMAGE_EXT | SUBTITLE_EXT | frozenset({".glb"})
    if key in TEXT_ROOTS or key is None:
        return frozenset(_TYPES)
    return frozenset(_TYPES) - {".json", ".txt", ".zip", ".srt", ".vtt"}


def root_path(key: str) -> Path:
    factory = ROOTS.get(key)
    if factory is None:
        raise StudioError(404, "not_found", "Không tìm thấy thư mục này.")
    return Path(factory())


def check_relative(rel: str) -> list[str]:
    """Validate a client-supplied relative path. Returns its parts or raises."""
    refuse = StudioError(400, "media_path_refused", "Đường dẫn file không hợp lệ.",
                         "Chọn lại file từ danh sách.")
    if not rel or len(rel) > 1024 or "\x00" in rel or "\\" in rel:
        raise refuse
    if rel.startswith("/") or _DRIVE.match(rel) or ":" in rel:
        raise refuse
    parts = rel.split("/")
    for part in parts:
        if part in ("", ".", "..") or part.startswith("."):
            raise refuse
        if part in _INTERNAL_NAMES:
            raise refuse
        if part != part.strip() or part.endswith("."):
            raise refuse
        if _RESERVED.match(part):
            raise refuse
    return parts


def resolve(key: str, rel: str) -> Path:
    """Map (root, relative path) to a real file inside the root, or raise 404/400."""
    parts = check_relative(rel)
    base = root_path(key)
    if not base.is_dir():
        raise StudioError(404, "not_found", "Không tìm thấy file này.")
    current = base
    for index, part in enumerate(parts):
        current = current / part
        if current.is_symlink():
            raise StudioError(400, "media_path_refused", "Đường dẫn file không hợp lệ.")
        is_last = index == len(parts) - 1
        if is_last and not current.is_file():
            raise StudioError(404, "not_found", "Không tìm thấy file này.")
        if not is_last and not current.is_dir():
            raise StudioError(404, "not_found", "Không tìm thấy file này.")
    real_base = os.path.realpath(base)
    real_file = os.path.realpath(current)
    if os.path.commonpath([real_base, real_file]) != real_base:
        raise StudioError(400, "media_path_refused", "Đường dẫn file không hợp lệ.")
    return current


def kind_and_mime(path: Path, root: str | None = None) -> tuple[MediaKind, str]:
    suffix = path.suffix.lower()
    entry = _TYPES.get(suffix)
    if entry is None or suffix not in allowed_extensions(root):
        raise StudioError(415, "media_type_refused", "Loại file này không được mở trong Studio.")
    return entry  # type: ignore[return-value]


def find_root(path: Path) -> tuple[str, str] | None:
    """The (root key, relative path) of a real file that lies inside an allow-listed root."""
    real = os.path.realpath(path)
    for key in ROOTS:
        try:
            base = os.path.realpath(root_path(key))
        except (OSError, StudioError):
            continue
        if os.path.commonpath([base, real]) == base and real != base:
            rel = Path(real).relative_to(base).as_posix()
            try:
                resolve(key, rel)
            except StudioError:
                continue
            return key, rel
    return None


_library_store = None
_library_lock = threading.Lock()
_ASSET = re.compile(r"^[0-9a-f]{8,64}$")


def library_store():
    """One store object per process, opened without starting the library worker."""
    global _library_store
    with _library_lock:
        if _library_store is None:
            from vn.library.store import Store

            _library_store = Store()
        return _library_store


def library_file(asset_id: str) -> Path:
    """The file of a library asset, through its own store (its online locations)."""
    if not _ASSET.match(asset_id or ""):
        raise StudioError(404, "not_found", "Không tìm thấy mục này.")
    found = library_store().file(asset_id)
    if found is None or not Path(found).is_file():
        raise StudioError(404, "not_found", "Không tìm thấy file của mục này.")
    return Path(found)


def ref_path(path: Path | str) -> MediaRef:
    """ref() for a path that is already known on disk, e.g. one an engine wrote."""
    found = find_root(Path(path))
    if found is None:
        raise StudioError(404, "not_found", "Không tìm thấy file này.")
    return ref(*found)


def media_url(key: str, rel: str) -> str:
    return f"/api/v1/studio/media/{quote(key)}/{quote(rel, safe='/')}"


def thumb_url(key: str, rel: str, width: int = 320) -> str:
    return f"/api/v1/studio/media/thumb/{quote(key)}/{quote(rel, safe='/')}?w={width}"


def library_url(asset_id: str) -> str:
    return f"/api/v1/studio/media/library/{quote(asset_id)}"


def ref(key: str, rel: str) -> MediaRef:
    """A ready-to-use reference to a file inside an allow-listed root.

    Cheap: no decoding and no ffprobe. ``poster``, ``duration``, ``width`` and ``height``
    are filled by ``app.studio.thumbs.enrich`` only when they are already cached.
    """
    path = resolve(key, rel)
    kind, mime = kind_and_mime(path, key)
    url = media_url(key, rel)
    poster = thumb_url(key, rel) if kind in ("video", "image") else None
    return MediaRef(
        url=url,
        download=url + "?download=1",
        kind=kind,
        name=path.name,
        mime=mime,
        size=path.stat().st_size,
        poster=poster,
    )


def parse_range(header: str | None, size: int) -> tuple[int, int] | None | str:
    """Return (start, end) inclusive, None for a full response, or ``"unsatisfiable"``.

    Only single ranges are supported; a multi-range request is answered with the full file.
    """
    if not header or not header.startswith("bytes="):
        return None
    spec = header[len("bytes="):].strip()
    if "," in spec:
        return None
    start_text, _, end_text = spec.partition("-")
    try:
        if start_text == "":
            suffix = int(end_text)
            if suffix <= 0:
                return "unsatisfiable"
            start = max(size - suffix, 0)
            end = size - 1
        else:
            start = int(start_text)
            end = int(end_text) if end_text else size - 1
    except ValueError:
        return None
    if start >= size or start < 0 or end < start:
        return "unsatisfiable"
    return start, min(end, size - 1)


def iter_file(path: Path, start: int, end: int) -> Iterator[bytes]:
    """Stream bytes start..end without loading the file."""
    remaining = end - start + 1
    with open(path, "rb") as handle:
        handle.seek(start)
        while remaining > 0:
            chunk = handle.read(min(CHUNK, remaining))
            if not chunk:
                break
            remaining -= len(chunk)
            yield chunk


def content_disposition(name: str, inline: bool) -> str:
    """ASCII fallback plus RFC 5987 UTF-8 name, so Vietnamese names survive."""
    fallback = "".join(ch if 32 <= ord(ch) < 127 and ch not in '"\\' else "_" for ch in name)
    mode = "inline" if inline else "attachment"
    return f"{mode}; filename=\"{fallback or 'file'}\"; filename*=UTF-8''{quote(name, safe='')}"


@dataclass(frozen=True)
class Validators:
    etag: str
    last_modified_epoch: float
    size: int


def validators(path: Path) -> Validators:
    info = path.stat()
    return Validators(
        etag=f'"{info.st_size:x}-{info.st_mtime_ns:x}"',
        last_modified_epoch=info.st_mtime,
        size=info.st_size,
    )
