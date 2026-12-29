"""Several library files as one ZIP, streamed: stored (no compression), never held in RAM.

The archive is written to a small buffer that is drained after every chunk, so memory use
stays at one chunk (256 KB) plus the zip directory. Names are made safe for Windows,
macOS and Linux: no separators or control characters, no reserved device names, no
duplicates (also case-insensitively), and the Unicode is kept.
"""

from __future__ import annotations

import io
import re
import time
import unicodedata
import zipfile
from collections.abc import Iterator
from pathlib import Path

CHUNK = 256 * 1024
MAX_NAME = 120
_RESERVED = {
    "con",
    "prn",
    "aux",
    "nul",
    *(f"com{i}" for i in range(1, 10)),
    *(f"lpt{i}" for i in range(1, 10)),
}
_BAD = re.compile(r'[<>:"/\\|?*\x00-\x1f\x7f]')
MANIFEST = "khong-dua-vao.txt"


def safe_stem(title: str, fallback: str = "tep") -> str:
    text = unicodedata.normalize("NFC", title or "")
    text = _BAD.sub(" ", text)
    text = " ".join(text.split()).strip(" .")
    text = text[:MAX_NAME].rstrip(" .")
    if not text:
        text = fallback
    if text.split(".")[0].lower() in _RESERVED:
        text = "_" + text
    return text


def unique_names(entries: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """(title, suffix) pairs to (name, suffix) pairs that never collide."""
    used: set[str] = {MANIFEST.casefold()}
    result = []
    for title, suffix in entries:
        stem = safe_stem(title)
        candidate, n = stem, 1
        while (candidate + suffix).casefold() in used:
            n += 1
            candidate = f"{stem} ({n})"
        used.add((candidate + suffix).casefold())
        result.append((candidate, suffix))
    return result


class _Sink(io.RawIOBase):
    """Write-only, unseekable buffer. zipfile then uses data descriptors, which is what we want."""

    def __init__(self) -> None:
        self._parts: list[bytes] = []
        self._pos = 0

    def writable(self) -> bool:
        return True

    def seekable(self) -> bool:
        return False

    def write(self, data) -> int:  # type: ignore[override]
        chunk = bytes(data)
        self._parts.append(chunk)
        self._pos += len(chunk)
        return len(chunk)

    def tell(self) -> int:
        return self._pos

    def drain(self) -> bytes:
        data = b"".join(self._parts)
        self._parts.clear()
        return data


def _stamp(path: Path) -> tuple[int, int, int, int, int, int]:
    try:
        return time.localtime(path.stat().st_mtime)[:6]  # type: ignore[return-value]
    except OSError:
        return time.localtime()[:6]  # type: ignore[return-value]


def stream(files: list[tuple[str, Path]], manifest: list[str]) -> Iterator[bytes]:
    """Yield the zip in pieces. ``files`` are (name in archive, path on disk)."""
    sink = _Sink()
    with zipfile.ZipFile(
        sink, "w", compression=zipfile.ZIP_STORED, allowZip64=True
    ) as archive:
        for name, path in files:
            info = zipfile.ZipInfo(name, date_time=_stamp(path))
            info.compress_type = zipfile.ZIP_STORED
            with (
                archive.open(info, "w", force_zip64=True) as target,
                path.open("rb") as source,
            ):
                for block in iter(lambda: source.read(CHUNK), b""):
                    target.write(block)
                    pending = sink.drain()
                    if pending:
                        yield pending
            pending = sink.drain()
            if pending:
                yield pending
        if manifest:
            body = "\n".join(manifest) + "\n"
            info = zipfile.ZipInfo(MANIFEST, date_time=time.localtime()[:6])
            info.compress_type = zipfile.ZIP_STORED
            with archive.open(info, "w", force_zip64=True) as target:
                target.write(body.encode("utf-8"))
    tail = sink.drain()
    if tail:
        yield tail
