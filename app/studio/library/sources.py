"""Folders the library reads, the background worker and the index backup.

What the old page offered, and only that: add a folder typed on this computer, stop
watching a folder (its files stay where they are), pause or resume the tagger, rescan,
and save a backup of the index. Built-in folders cannot be removed. Nothing here deletes
media files. Folder paths never leave the server: sources are shown by label and count.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime
from pathlib import Path

from app.studio.errors import StudioError, not_found
from app.studio.library import service
from app.studio.library.models import BackupOut, SourceOut, SourcesOut
from app.studio.redact import redact


def source_id(root: str) -> str:
    return hashlib.sha256(root.encode("utf-8")).hexdigest()[:16]


def _status_text(lib, last: str) -> str:
    text = lib.status or ""
    if last:
        try:
            stamp = datetime.fromtimestamp(float(last)).strftime("%H:%M:%S")
            text += f"   ·   Quét gần nhất {stamp}"
        except (TypeError, ValueError, OSError):
            pass
    return text


def overview() -> SourcesOut:
    engine = service.store()
    lib = service.worker()
    last = engine.get("last", "")
    try:
        errors = json.loads(engine.get("errors", "[]"))
    except ValueError:
        errors = []
    sources = [
        SourceOut(
            id=source_id(src["root"]),
            label=redact(src["label"] or ""),
            builtin=bool(src["builtin"]),
            online=bool(src["online"]),
            files=int(src["n"] or 0),
            error=redact(src["error"] or ""),
            can_remove=not src["builtin"],
        )
        for src in engine.sources()
    ]
    return SourcesOut(
        status=_status_text(lib, last),
        paused=bool(lib.paused),
        last_scan_at=datetime.fromtimestamp(float(last)).isoformat(timespec="seconds")
        if last
        else None,
        sources=sources,
        errors=[redact(str(e)) for e in errors][:20]
        if isinstance(errors, list)
        else [],
    )


def add(text: str, local: bool) -> SourcesOut:
    if not local:
        raise StudioError(
            403,
            "library_local_only",
            "Chỉ thêm thư mục từ chính máy đang chạy thư viện.",
            "Mở Studio trên máy có thư viện để thêm thư mục.",
        )
    cleaned = text.strip().strip('"').strip()
    if not cleaned or "\x00" in cleaned:
        raise StudioError(
            422,
            "library_path_invalid",
            "Nhập đường dẫn thư mục.",
            "Dán đường dẫn đầy đủ của thư mục chứa video, hình hoặc âm thanh.",
        )
    folder = Path(cleaned)
    if not folder.is_absolute():
        raise StudioError(
            422,
            "library_path_relative",
            "Nhập đường dẫn đầy đủ.",
            "Ví dụ trên Windows: D:\\Kho video. Trên macOS: /Users/ten/Kho video.",
        )
    try:
        service.store().add(folder)
    except ValueError as exc:
        raise StudioError(
            422,
            "library_source_invalid",
            str(exc),
            "Chọn một thư mục khác, không phải thư mục gốc hoặc thư mục của thư viện.",
        ) from None
    except OSError:
        raise StudioError(
            422,
            "library_source_unreadable",
            "Không đọc được thư mục này.",
            "Kiểm tra thư mục còn tồn tại và máy có quyền đọc.",
        ) from None
    service.worker().refresh.set()
    service.invalidate()
    return overview()


def remove(source: str) -> SourcesOut:
    engine = service.store()
    for src in engine.sources():
        if source_id(src["root"]) != source:
            continue
        if src["builtin"]:
            raise StudioError(
                409,
                "library_source_builtin",
                "Thư mục có sẵn không thể bỏ theo dõi.",
                "Bạn có thể tắt tác vụ nền hoặc để nguyên danh sách.",
            )
        engine.remove(src["root"])
        service.worker().refresh.set()
        service.invalidate()
        return overview()
    raise not_found("thư mục này")


def worker_action(action: str) -> SourcesOut:
    lib = service.worker()
    if action == "pause":
        lib.pause(True)
    elif action == "resume":
        lib.pause(False)
    elif action == "rescan":
        if lib.paused:
            raise StudioError(
                409,
                "library_paused",
                "Thư viện đang tạm dừng.",
                "Bấm Tiếp tục rồi quét lại.",
            )
        lib.refresh.set()
    else:  # pragma: no cover - the schema already limits the values
        raise StudioError(422, "library_action_invalid", "Thao tác không hợp lệ.")
    return overview()


def backup() -> BackupOut:
    path = service.store().backup()
    return BackupOut(
        file_name=Path(path).name,
        created_at=datetime.now().isoformat(timespec="seconds"),
    )
