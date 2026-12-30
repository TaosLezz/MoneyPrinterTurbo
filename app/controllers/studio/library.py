"""Library routes: the local catalogue of videos, clips, voices, scripts and reports.

Business logic lives in ``app/studio/library``; this file only checks input and maps errors.
"""

from __future__ import annotations

import ipaddress
import re
from collections import Counter
from datetime import datetime
from typing import Literal

from fastapi import Depends, Path, Query, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.controllers.studio import new_router
from app.studio.errors import StudioError
from app.studio.library import archive, details, query, service, sources, tickets
from app.studio.library.models import (
    BackupOut,
    BulkTagIn,
    BulkTagOut,
    CompareOut,
    DownloadIn,
    Facets,
    FacetOption,
    ItemDetail,
    ItemPage,
    LibraryCompareIn,
    LibraryItem,
    LibraryReport,
    SourceIn,
    SourcesOut,
    SortKey,
    Summary,
    TagPatchIn,
    WorkerIn,
)
from app.studio.library.query import Filters, make_filters
from vn.library.store import KINDS

router = new_router("library")

_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_MAX_TAGS = 20


def _is_local(request: Request) -> bool:
    host = request.client.host if request.client else ""
    if host == "localhost":
        return True
    try:
        address = ipaddress.ip_address(host.split("%")[0])
    except ValueError:
        return False
    if address.version == 6 and address.ipv4_mapped is not None:
        address = address.ipv4_mapped
    return address.is_loopback


def filters_dep(
    q: str = Query("", max_length=200),
    kind: str | None = Query(None, max_length=20),
    tag: list[str] = Query([], max_length=_MAX_TAGS),
    tag_mode: Literal["any", "all"] = "all",
    topic: str | None = Query(None, max_length=200),
    voice: str | None = Query(None, max_length=200),
    source: str | None = Query(None, max_length=200),
    style: str | None = Query(None, max_length=200),
    orientation: Literal["landscape", "portrait", "square"] | None = None,
    state: Literal["done", "unknown", "error", "pending", "processing", "missing"]
    | None = None,
    duration_min: float | None = Query(None, ge=0, le=86400),
    duration_max: float | None = Query(None, ge=0, le=86400),
    date_from: str | None = Query(None, max_length=10),
    date_to: str | None = Query(None, max_length=10),
) -> Filters:
    if len(tag) > _MAX_TAGS:
        raise StudioError(
            422,
            "library_tags_too_many",
            "Chọn tối đa 20 thẻ để lọc.",
            "Bỏ bớt thẻ rồi thử lại.",
        )
    if kind and kind not in KINDS:
        raise StudioError(
            422,
            "library_kind_invalid",
            "Loại tài nguyên không có trong thư viện.",
            "Chọn một loại trong danh sách.",
        )
    for value in (date_from, date_to):
        if value and not _DATE.match(value):
            raise StudioError(
                422,
                "library_date_invalid",
                "Ngày phải có dạng năm-tháng-ngày.",
                "Ví dụ: 2026-12-29.",
            )
    if date_from and date_to and date_from > date_to:
        raise StudioError(
            422,
            "library_date_range",
            "Ngày bắt đầu sau ngày kết thúc.",
            "Đổi lại khoảng ngày.",
        )
    if (
        duration_min is not None
        and duration_max is not None
        and duration_min > duration_max
    ):
        raise StudioError(
            422,
            "library_duration_range",
            "Thời lượng tối thiểu lớn hơn tối đa.",
            "Đổi lại khoảng thời lượng.",
        )
    return make_filters(
        q=q,
        kind=kind,
        tags=tag,
        tag_mode=tag_mode,
        topic=topic,
        voice=voice,
        source=source,
        style=style,
        state=state,
        duration_min=duration_min,
        duration_max=duration_max,
        day_from=date_from,
        day_to=date_to,
        orientation=orientation,
    )


class LibraryOverview(BaseModel):
    kinds: list[FacetOption]
    exports: int
    waiting: int
    other: int
    newest: list[LibraryItem]


@router.get("/overview", response_model=LibraryOverview)
def overview() -> LibraryOverview:
    snap = service.snapshot()
    counts = Counter(row.kind for row in snap.rows)
    videos, _, _ = query.page(snap, Filters(kind="video"), "date_desc", 3, None)
    return LibraryOverview(
        kinds=[FacetOption(value=k, label=label, count=counts[k]) for k, label in KINDS.items()],
        exports=sum(row.runs for row in snap.rows),
        waiting=sum(row.state == "pending" for row in snap.rows),
        other=len(snap.rows) - counts["video"],
        newest=[service.item(row, with_media=True) for row in videos],
    )


@router.get(
    "/items",
    response_model=ItemPage,
    summary="Library items, filtered, sorted and paged",
)
def list_items(
    f: Filters = Depends(filters_dep),
    sort: SortKey = "date_desc",
    limit: int = Query(60, ge=1, le=100),
    cursor: str | None = Query(None, max_length=400),
) -> ItemPage:
    snap = service.snapshot()
    try:
        chunk, total, next_cursor = query.page(snap, f, sort, limit, cursor)
    except ValueError:
        raise StudioError(
            422,
            "library_cursor_invalid",
            "Danh sách đã thay đổi. Tải lại trang.",
            "Bấm Làm mới để xem kết quả mới nhất.",
        ) from None
    return ItemPage(
        items=[service.item(row, with_media=True) for row in chunk],
        total=total,
        next_cursor=next_cursor,
        sort=sort,
    )


@router.get(
    "/facets",
    response_model=Facets,
    summary="Counts for each filter, given the other filters",
)
def facets(f: Filters = Depends(filters_dep)) -> Facets:
    found = query.facets(service.snapshot(), f)

    def options(name: str) -> list[FacetOption]:
        return [
            FacetOption(value=v, label=label, count=n) for v, label, n in found[name]
        ]

    return Facets(
        kinds=options("kinds"),
        tags=options("tags"),
        voices=options("voices"),
        topics=options("topics"),
        sources=options("sources"),
        styles=options("styles"),
    )


@router.get("/summary", response_model=Summary, summary="The four overview numbers")
def summary() -> Summary:
    return Summary(**query.summary(service.snapshot()))


@router.get(
    "/items/{asset_id}",
    response_model=ItemDetail,
    summary="One item with its text, places and exports",
)
def get_item(request: Request, asset_id: str) -> ItemDetail:
    return details.detail(service.require(asset_id), local=_is_local(request))


@router.patch(
    "/items/{asset_id}",
    response_model=ItemDetail,
    summary="Add or remove tags of an item",
)
def patch_item(request: Request, asset_id: str, body: TagPatchIn) -> ItemDetail:
    row = service.require(asset_id)
    service.edit_tags([row.id], body.add_tags, body.remove_tags)
    return details.detail(service.require(asset_id), local=_is_local(request))


@router.post(
    "/items/{asset_id}/retry",
    response_model=ItemDetail,
    summary="Analyse the item again",
)
def retry_item(request: Request, asset_id: str) -> ItemDetail:
    row = service.require(asset_id)
    service.retry_analysis(row)
    return details.detail(service.require(asset_id), local=_is_local(request))


@router.post(
    "/tags/bulk",
    response_model=BulkTagOut,
    summary="Add or remove the same tags on many items",
)
def bulk_tags(body: BulkTagIn) -> BulkTagOut:
    ids = list(dict.fromkeys(body.ids))
    for asset_id in ids:
        service.require(asset_id)
    return BulkTagOut(updated=service.edit_tags(ids, body.add_tags, body.remove_tags))


@router.get("/items/{asset_id}/report", response_model=LibraryReport)
def read_report(asset_id: str) -> LibraryReport:
    return details.report(service.require(asset_id))


@router.post("/items/{asset_id}/reveal", status_code=204)
def reveal(request: Request, asset_id: str) -> Response:
    if not _is_local(request):
        raise StudioError(403, "loopback_only", "Chỉ mở được thư mục trên máy chạy Studio.")
    details.reveal(service.require(asset_id))
    return Response(status_code=204)


@router.post("/compare", response_model=CompareOut, summary="Compare selected library items")
def compare_selected(body: LibraryCompareIn) -> CompareOut:
    return details.compare(body.ids)


@router.get("/compare", response_model=CompareOut, summary="2 to 4 items side by side")
def compare(ids: list[str] = Query(..., max_length=4)) -> CompareOut:
    return details.compare(ids)


class ArchiveOut(BaseModel):
    url: str = Field(description="Relative link; the browser navigates to it once")
    expires: float = Field(description="Unix time when the link stops working")


@router.post(
    "/archive",
    response_model=ArchiveOut,
    summary="A one-time link to a ZIP of these items, streamed by the browser",
)
def archive_link(body: DownloadIn) -> ArchiveOut:
    ids = list(dict.fromkeys(body.ids))
    for asset_id in ids:
        service.require(asset_id)  # every id must exist now; the file is read when the link is used
    ticket, expires = tickets.issue(ids)
    return ArchiveOut(url=f"/api/v1/studio/library/archive/{ticket}", expires=expires)


@router.get(
    "/archive/{ticket}",
    response_class=StreamingResponse,
    summary="The ZIP behind a one-time link (60 s, one use)",
    responses={200: {"content": {"application/zip": {}}}},
)
def archive_by_ticket(ticket: str = Path(..., min_length=20, max_length=96, pattern=r"^[A-Za-z0-9_-]+$")) -> StreamingResponse:
    ids = tickets.take(ticket)
    if ids is None:
        raise StudioError(404, "library_link_expired", "Liên kết tải đã hết hạn hoặc đã dùng.",
                          "Bấm Tải ZIP lại để lấy liên kết mới.")
    plan_rows = _archive_plan(ids)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    return StreamingResponse(
        archive.stream(*plan_rows),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="thu-vien-{stamp}.zip"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


def _archive_plan(ids: list[str]) -> tuple[list[tuple[str, object]], list[str]]:
    """The (name, path) pairs and the manifest lines for these ids; the same rules as /download."""
    found, manifest = [], []
    for asset_id in ids:
        row = service.require(asset_id)
        path = service.readable_path(row)
        if path is None:
            manifest.append(f"{row.title or row.id} · thiếu tệp hoặc nguồn đang ngoại tuyến")
            continue
        found.append((row, path))
    names = archive.unique_names([(row.title or row.id, path.suffix) for row, path in found])
    plan = [(stem + suffix, path) for (stem, suffix), (_, path) in zip(names, found)]
    if not plan:
        raise StudioError(409, "library_nothing_to_download", "Không có tệp nào đọc được để tải.",
                          "Kết nối lại nguồn rồi quét lại thư viện.")
    return plan, manifest


@router.post(
    "/download",
    response_class=StreamingResponse,
    summary="Several files as one ZIP, streamed",
    responses={200: {"content": {"application/zip": {}}}},
)
def download(body: DownloadIn) -> StreamingResponse:
    ids = list(dict.fromkeys(body.ids))
    found = []  # (row, path) for every item that has a readable copy
    manifest = []
    for asset_id in ids:
        row = service.require(asset_id)
        path = service.readable_path(row)
        if path is None:
            manifest.append(
                f"{row.title or row.id} · thiếu tệp hoặc nguồn đang ngoại tuyến"
            )
            continue
        found.append((row, path))
    names = archive.unique_names(
        [(row.title or row.id, path.suffix) for row, path in found]
    )
    plan = [(stem + suffix, path) for (stem, suffix), (_, path) in zip(names, found)]
    if not plan:
        raise StudioError(
            409,
            "library_nothing_to_download",
            "Không có tệp nào đọc được để tải.",
            "Kết nối lại nguồn rồi quét lại thư viện.",
        )
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    return StreamingResponse(
        archive.stream(plan, manifest),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="thu-vien-{stamp}.zip"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get(
    "/sources",
    response_model=SourcesOut,
    summary="Folders, worker status and recent problems",
)
def list_sources() -> SourcesOut:
    return sources.overview()


@router.post(
    "/sources", response_model=SourcesOut, summary="Add a folder typed on this computer"
)
def add_source(body: SourceIn, request: Request) -> SourcesOut:
    return sources.add(body.path, _is_local(request))


@router.delete(
    "/sources/{source}",
    response_model=SourcesOut,
    summary="Stop watching a folder; files stay",
)
def remove_source(source: str) -> SourcesOut:
    if not re.fullmatch(r"[0-9a-f]{16}", source):
        raise StudioError(404, "not_found", "Không tìm thấy thư mục này.")
    return sources.remove(source)


@router.post(
    "/worker",
    response_model=SourcesOut,
    summary="Pause, resume or rescan the background tagger",
)
def worker(body: WorkerIn) -> SourcesOut:
    return sources.worker_action(body.action)


@router.post(
    "/backup", response_model=BackupOut, summary="Save a copy of the library index"
)
def backup() -> BackupOut:
    return sources.backup()
