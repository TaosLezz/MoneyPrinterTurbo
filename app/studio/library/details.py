"""One item in full: its text, credits, where its copies are, the exports on both sides."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

from app.studio.library import service
from app.studio.library.index import Row
from app.studio.library.models import (
    CompareOut,
    ItemDetail,
    LibraryReport,
    Location,
    Run,
    RunItem,
)
from app.studio.library.query import kind_label
from app.studio.errors import StudioError, not_found
from app.studio.local_desktop import local_desktop
from app.studio.redact import redact


def _run(entry: dict) -> Run:
    revision = entry.get("revision") or ""
    return Run(
        run=entry["run"],
        output_id=entry["asset"],
        output_title=entry.get("title") or "",
        style=entry.get("style") or "",
        topic=entry.get("topic") or "",
        voice=entry.get("speaker") or "",
        revision=revision,
        flagged=entry.get("flagged") or "",
        has_voice_report=any(
            part["kind"] == "report" and part["role"] == "Kiểm tra giọng"
            for part in entry.get("items", [])
        ),
        has_scene_record=bool(revision),
        items=[
            RunItem(
                asset_id=part["id"],
                title=part.get("title") or "",
                kind=part.get("kind") or "",
                kind_label=kind_label(part.get("kind") or ""),
                role=part.get("role") or "",
                scene=int(part.get("scene") or 0),
            )
            for part in entry.get("items", [])
        ],
    )


def detail(row: Row, *, local: bool = False) -> ItemDetail:
    engine = service.store()
    with engine.connect() as db:
        body_row = db.execute(
            "SELECT body FROM assets WHERE id=?", (row.id,)
        ).fetchone()
        places = db.execute(
            """SELECT l.path,l.online,l.credit,s.label FROM locations l
               JOIN sources s ON s.root=l.root WHERE l.asset=? AND s.active=1
               ORDER BY l.online DESC,l.path""",
            (row.id,),
        ).fetchall()
    locations = [
        Location(
            source=place["label"],
            file_name=Path(place["path"]).name,
            online=bool(place["online"]),
            credit=place["credit"] or "",
        )
        for place in places
    ]
    credits = list(
        dict.fromkeys(place["credit"] for place in places if place["credit"])
    )
    exports: list[Run] = []
    used_in: list[Run] = []
    for entry in engine.related(row.id):
        (exports if entry["asset"] == row.id else used_in).append(_run(entry))
    base = service.item(row, with_media=True)
    body = (body_row["body"] if body_row else "") or ""
    return ItemDetail(
        **base.model_dump(),
        can_reveal=local and local_desktop() and service.readable_path(row) is not None,
        body=redact(body) if row.kind == "report" else body,
        error=redact(row.error) if row.error else "",
        locations=locations,
        credits=credits,
        exports=exports,
        used_in=used_in,
    )


def compare(ids: list[str]) -> CompareOut:
    unique = list(dict.fromkeys(ids))
    if not 2 <= len(unique) <= 4:
        raise StudioError(
            422,
            "library_compare_count",
            "Chọn từ 2 đến 4 bản để so sánh.",
            "Bỏ bớt mục hoặc chọn thêm mục.",
        )
    return CompareOut(items=[detail(service.require(asset_id)) for asset_id in unique])


_REPORT_LIMIT = 128 * 1024
_PRIVATE = re.compile(
    r"password|secret|token|authorization|api[-_ ]?key|credential|cookie", re.I
)


def _report_fields(fields: dict) -> dict:
    return {
        redact(k): "***"
        if _PRIVATE.search(k)
        else redact(v)
        if isinstance(v, str)
        else v
        for k, v in fields.items()
    }


def report(row: Row) -> LibraryReport:
    path = service.readable_path(row) if row.kind == "report" else None
    if not path or not path.name.lower().endswith((".qc.json", ".done.json", ".csv")):
        raise not_found("báo cáo này")
    try:
        with path.open("rb") as stream:
            data = stream.read(_REPORT_LIMIT + 1)
        if len(data) > _REPORT_LIMIT:
            raise StudioError(413, "report_too_large", "Báo cáo quá dài để hiển thị.")
        text = data.decode("utf-8-sig").strip()
        if path.suffix.lower() == ".json":
            value = json.loads(text, object_hook=_report_fields)
            text = json.dumps(value, ensure_ascii=False, indent=2)
        if not text:
            raise ValueError
        text = redact(text)
        if len(text.encode("utf-8")) > _REPORT_LIMIT:
            raise StudioError(413, "report_too_large", "Báo cáo quá dài để hiển thị.")
        return LibraryReport(text=text)
    except (OSError, ValueError, RecursionError):
        raise StudioError(
            422, "report_unavailable", "Không đọc được báo cáo."
        ) from None


def reveal(row: Row) -> None:
    from app.studio.projects import reveal_argv

    if not local_desktop():
        raise StudioError(
            403, "desktop_only", "Chỉ mở được thư mục trên máy chạy Studio."
        )
    path = service.readable_path(row)
    if not path:
        raise not_found("tệp này")
    try:
        subprocess.Popen(
            reveal_argv(path.resolve(strict=True).parent),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except OSError:
        raise StudioError(503, "folder_unavailable", "Không mở được thư mục.") from None
