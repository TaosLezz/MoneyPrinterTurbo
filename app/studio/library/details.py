"""One item in full: its text, credits, where its copies are, the exports on both sides."""

from __future__ import annotations

from pathlib import Path

from app.studio.library import service
from app.studio.library.index import Row
from app.studio.library.models import CompareOut, ItemDetail, Location, Run, RunItem
from app.studio.library.query import kind_label
from app.studio.errors import StudioError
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


def detail(row: Row) -> ItemDetail:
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
    return ItemDetail(
        **base.model_dump(),
        body=(body_row["body"] if body_row else "") or "",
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
