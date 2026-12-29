"""Glue between the HTTP routes and the existing library engine (``vn.library``).

The engine (store, scanner, tagger) is not changed. This module owns: one Store per
catalogue folder, access to the background worker, the snapshot index, and the writes
the old page made (tags, retry analysis). Writes always invalidate the snapshot.
"""

from __future__ import annotations

import threading
from datetime import datetime
from pathlib import Path

from app.studio import media as media_service
from app.studio.contracts import MediaRef
from app.studio.errors import StudioError, not_found
from app.studio.library import index as index_mod
from app.studio.library import query
from app.studio.library.index import Row, Snapshot
from app.studio.library.models import LibraryItem, TagOut
from app.studio.library.query import ORIGIN_LABELS
from vn.library.store import Store, unique_tags

ASSET_ID_LENGTH = (8, 64)
_store_lock = threading.Lock()
_store: Store | None = None
_store_override: Store | None = None
_worker_override = None


def is_asset_id(value: str) -> bool:
    if not (ASSET_ID_LENGTH[0] <= len(value) <= ASSET_ID_LENGTH[1]):
        return False
    return all(c in "0123456789abcdef" for c in value)


def store() -> Store:
    """The catalogue of this computer (``storage/.../library``), opened once."""
    global _store
    if _store_override is not None:
        return _store_override
    with _store_lock:
        if _store is None:
            _store = Store()
        return _store


def set_store(found: Store | None) -> None:
    """Tests only: point the service at a temporary catalogue."""
    global _store_override
    _store_override = found


def worker():
    """The background tagger. Starts the scanner on first use, as the old page did at launch."""
    if _worker_override is not None:
        return _worker_override
    from vn.library.worker import shared

    return shared()


def set_worker(found) -> None:
    global _worker_override
    _worker_override = found


def snapshot() -> Snapshot:
    return index_mod.index_for(store()).snapshot()


def invalidate() -> None:
    index_mod.index_for(store()).invalidate()


def media_ref(row: Row, path: Path | None) -> MediaRef | None:
    """A ready URL for the file of a library item. None when no readable copy exists."""
    if path is None:
        return None
    try:
        kind, mime = media_service.kind_and_mime(path)
        size = path.stat().st_size
    except (StudioError, OSError):
        return None
    url = media_service.library_url(row.id)
    poster = (
        f"/api/v1/studio/media/thumb/library/{row.id}?w=320"
        if kind in ("video", "image")
        else None
    )
    return MediaRef(
        url=url,
        download=url + "?download=1",
        kind=kind,
        name=path.name,
        mime=mime,
        size=size,
        poster=poster,
        duration=row.duration or None,
        width=row.width or None,
        height=row.height or None,
    )


def readable_path(row: Row) -> Path | None:
    if not row.is_online:
        return None
    try:
        found = store().file(row.id)
    except OSError:
        return None
    return Path(found) if found else None


def tag_out(pairs) -> list[TagOut]:
    return [
        TagOut(
            label=label, origin=origin, origin_label=ORIGIN_LABELS.get(origin, origin)
        )
        for label, origin in pairs
    ]


def stamp(ns: int) -> str | None:
    if not ns:
        return None
    return datetime.fromtimestamp(ns / 1e9).isoformat(timespec="seconds")


def item(row: Row, with_media: bool = False) -> LibraryItem:
    return LibraryItem(
        id=row.id,
        kind=row.kind,
        kind_label=query.kind_label(row.kind),
        title=row.title,
        topic=row.topic,
        voice=row.voice,
        duration=row.duration or None,
        width=row.width or None,
        height=row.height or None,
        ratio=query.ratio_label(row.width, row.height),
        style=row.styles[0] if row.styles else None,
        tags=tag_out(row.tags),
        state=row.state or "unknown",
        state_label=query.state_label(row.state),
        runs=row.runs,
        created_at=stamp(row.date),
        seen_at=stamp(row.seen),
        copies=row.copies,
        online_copies=row.online,
        online=row.is_online,
        media=media_ref(row, readable_path(row)) if with_media else None,
    )


def require(asset_id: str) -> Row:
    """The item if it is in a readable folder that the library watches; else 404."""
    if not is_asset_id(asset_id):
        raise not_found("mục này")
    row = snapshot().by_id.get(asset_id)
    if row is None:
        raise not_found("mục này")
    return row


def edit_tags(asset_ids: list[str], add: list[str], remove: list[str]) -> int:
    """Same rule as the old page: removed labels stay removed until the user adds them back."""
    clean_add = unique_tags(add)
    clean_remove = unique_tags(remove)
    if not clean_add and not clean_remove:
        raise StudioError(
            422,
            "library_tags_empty",
            "Chưa có thẻ nào để thêm hoặc gỡ.",
            "Nhập thẻ, phân cách bằng dấu phẩy, rồi lưu.",
        )
    engine = store()
    for asset_id in asset_ids:
        engine.edit(asset_id, clean_add, clean_remove)
    invalidate()
    return len(asset_ids)


def retry_analysis(row: Row) -> str:
    """Same statement as the old page's 'Phân tích lại' / 'Ưu tiên phân tích'."""
    if row.state not in ("error", "unknown", "pending"):
        raise StudioError(
            409,
            "library_not_retryable",
            "Mục này không cần phân tích lại.",
            "Chỉ mục đang chờ, cần thử lại hoặc chưa phân loại mới phân tích lại.",
        )
    with store().connect() as db:
        db.execute(
            "UPDATE jobs SET state='pending',attempts=0,next=-1,error='' "
            "WHERE asset=? AND state IN ('pending','error','unknown')",
            (row.id,),
        )
    invalidate()
    return "pending"
