"""Files the Studio shows: /api/v1/studio/media/...

* ``/{root}/{path}``: the file itself, with Range support (GET and HEAD)
* ``/library/{asset_id}``: a file of the library, by content id (GET and HEAD)
* ``/thumb/{root}/{path}`` and ``/thumb/library/{asset_id}``: a small jpg still
* ``/peaks/{root}/{path}`` and ``/peaks/library/{asset_id}``: waveform peaks as JSON

The helpers live in ``app/studio/media.py`` and ``app/studio/thumbs.py``.
"""

from email.utils import formatdate, parsedate_to_datetime
from pathlib import Path

from fastapi import Query, Request
from fastapi.responses import FileResponse, Response, StreamingResponse

from app.controllers.studio import new_router
from app.studio import media as media_service
from app.studio import thumbs
from app.studio.errors import StudioError

router = new_router("media")


def _not_modified_since(header: str | None, mtime: float) -> bool:
    if not header:
        return False
    try:
        since = parsedate_to_datetime(header).timestamp()
    except (TypeError, ValueError):
        return False
    return int(mtime) <= int(since)


def _serve_file(request: Request, target: Path, mime: str, name: str, download: int, cache: str) -> Response:
    checks = media_service.validators(target)
    headers = {
        "Accept-Ranges": "bytes",
        "ETag": checks.etag,
        "Last-Modified": formatdate(checks.last_modified_epoch, usegmt=True),
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": cache,
        "Content-Disposition": media_service.content_disposition(name, not download),
    }
    if_none_match = request.headers.get("if-none-match")
    if if_none_match and if_none_match.strip() in (checks.etag, "*"):
        return Response(status_code=304, headers=headers)
    if not if_none_match and _not_modified_since(
        request.headers.get("if-modified-since"), checks.last_modified_epoch
    ):
        return Response(status_code=304, headers=headers)

    span = media_service.parse_range(request.headers.get("range"), checks.size)
    if span == "unsatisfiable":
        return Response(status_code=416, headers={**headers, "Content-Range": f"bytes */{checks.size}"})
    if_range = request.headers.get("if-range")
    if if_range and if_range.strip() != checks.etag:
        span = None  # validator mismatch: send the whole file

    if span is None:
        headers["Content-Length"] = str(checks.size)
        if request.method == "HEAD":
            return Response(status_code=200, headers=headers, media_type=mime)
        return FileResponse(target, media_type=mime, headers=headers)

    start, end = span
    headers["Content-Range"] = f"bytes {start}-{end}/{checks.size}"
    headers["Content-Length"] = str(end - start + 1)
    if request.method == "HEAD":
        return Response(status_code=206, headers=headers, media_type=mime)
    return StreamingResponse(
        media_service.iter_file(target, start, end), status_code=206,
        media_type=mime, headers=headers,
    )


@router.get("/library/{asset_id}", operation_id="studio_media_library",
            summary="Serve one library asset by its content id")
def serve_library(asset_id: str, request: Request, download: int = 0):
    target = media_service.library_file(asset_id)
    _, mime = media_service.kind_and_mime(target)
    return _serve_file(request, target, mime, target.name, download, "private, max-age=0, must-revalidate")


@router.api_route("/library/{asset_id}", methods=["HEAD"], include_in_schema=False)
def serve_library_head(asset_id: str, request: Request, download: int = 0):
    return serve_library(asset_id, request, download)


@router.get("/thumb/library/{asset_id}", operation_id="studio_media_thumb_library",
            summary="Still image of a library asset")
def thumb_library(asset_id: str, w: int = Query(320, ge=1, le=4096)):
    source = media_service.library_file(asset_id)
    kind, _ = media_service.kind_and_mime(source)
    still = thumbs.poster(source, kind, w)
    return FileResponse(still, media_type="image/jpeg",
                        headers={"Cache-Control": "private, max-age=3600"})


@router.get("/thumb/{root}/{path:path}", operation_id="studio_media_thumb",
            summary="Small still image of a file in an allow-listed folder")
def thumb(root: str, path: str, w: int = Query(320, ge=1, le=4096)):
    source = media_service.resolve(root, path)
    kind, _ = media_service.kind_and_mime(source, root)
    still = thumbs.poster(source, kind, w)
    return FileResponse(still, media_type="image/jpeg",
                        headers={"Cache-Control": "private, max-age=3600"})


def _peaks(source, kind: str, n: int) -> list[float]:
    if kind not in ("audio", "video"):
        raise StudioError(415, "media_type_refused", "File này không có sóng âm.")
    return thumbs.peaks(source, n)


@router.get("/peaks/library/{asset_id}", response_model=list[float], operation_id="studio_media_peaks_library",
            summary="Waveform peaks of a library asset")
def peaks_library(asset_id: str, n: int = Query(400, ge=50, le=800)):
    source = media_service.library_file(asset_id)
    kind, _ = media_service.kind_and_mime(source)
    return _peaks(source, kind, n)


@router.get("/peaks/{root}/{path:path}", response_model=list[float], operation_id="studio_media_peaks",
            summary="Waveform peaks, 0 to 1, for drawing")
def peaks(root: str, path: str, n: int = Query(400, ge=50, le=800)):
    source = media_service.resolve(root, path)
    kind, _ = media_service.kind_and_mime(source, root)
    return _peaks(source, kind, n)


@router.api_route("/{root}/{path:path}", methods=["GET"], operation_id="studio_media_serve",
                  summary="Serve one file from an allow-listed folder")
def serve(root: str, path: str, request: Request, download: int = 0):
    target = media_service.resolve(root, path)
    _, mime = media_service.kind_and_mime(target, root)
    return _serve_file(request, target, mime, target.name, download,
                       "private, max-age=0, must-revalidate")


@router.api_route("/{root}/{path:path}", methods=["HEAD"], include_in_schema=False)
def serve_head(root: str, path: str, request: Request, download: int = 0):
    return serve(root, path, request, download)
