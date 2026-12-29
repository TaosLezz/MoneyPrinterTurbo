"""/api/v1/studio/projects: the read model of all work, with a guarded delete and reveal."""

from typing import Literal

from fastapi import Query, Request
from fastapi.responses import Response

from app.controllers.studio import new_router
from app.studio import projects as svc
from app.studio.errors import StudioError, not_found

router = new_router("projects")


def _is_loopback(request: Request) -> bool:
    host = request.client.host if request.client else ""
    return host in {"127.0.0.1", "::1", "localhost"}


@router.get("", response_model=svc.ProjectPage, summary="Projects, newest first")
def list_projects(
    search: str | None = Query(None, max_length=200),
    engine: str | None = Query(None, max_length=41),
    state: Literal["queued", "running", "done", "failed", "cancelled", "interrupted"] | None = None,
    sort: Literal["newest", "oldest"] = "newest",
    limit: int = Query(30, ge=1, le=200),
    cursor: str | None = Query(None, max_length=12),
) -> svc.ProjectPage:
    return svc.list_projects(search=search, engine=engine, state=state, sort=sort,
                             limit=limit, cursor=cursor)


@router.get("/{project_id}", response_model=svc.ProjectDetail, summary="One project")
def get_project(project_id: str) -> svc.ProjectDetail:
    try:
        return svc.detail(project_id)
    except (KeyError, ValueError):
        raise not_found("dự án này") from None


@router.patch("/{project_id}", response_model=svc.ProjectDetail,
              summary="Rename a project (title only; engine files are not changed)")
def rename_project(project_id: str, body: svc.ProjectPatch) -> svc.ProjectDetail:
    try:
        svc.rename(project_id, body.title)
    except svc.TitleError:  # before ValueError: a title error is a ValueError too
        raise StudioError(422, "bad_title", "Tên dự án không hợp lệ.",
                          f"Nhập từ 1 đến {svc.TITLE_MAX} ký tự, không có ký tự điều khiển.") from None
    except (KeyError, ValueError):
        raise not_found("dự án này") from None
    return svc.detail(project_id)


@router.delete("/{project_id}", status_code=204, summary="Delete a project (confirm=<id> required)")
def delete_project(project_id: str, confirm: str = Query("", max_length=200)) -> Response:
    if confirm != project_id:
        raise StudioError(400, "confirm_required", "Chưa xác nhận xóa dự án này.",
                          "Gửi lại yêu cầu với confirm bằng mã của dự án.")
    try:
        svc.delete(project_id)
    except (KeyError, ValueError):
        raise not_found("dự án này") from None
    except PermissionError:
        raise StudioError(409, "not_allowed", "Dự án này không thể xóa từ đây.", "") from None
    except RuntimeError:
        raise StudioError(409, "busy", "Dự án đang được làm.", "Đợi xong hoặc dừng trước.") from None
    return Response(status_code=204)


@router.post("/{project_id}/reveal", status_code=204, summary="Open the folder on this computer")
def reveal_project(project_id: str, request: Request) -> Response:
    if not _is_loopback(request):
        raise StudioError(403, "loopback_only", "Chỉ mở được thư mục trên máy đang chạy Studio.", "")
    try:
        svc.reveal(project_id)
    except (KeyError, ValueError):
        raise not_found("thư mục của dự án này") from None
    return Response(status_code=204)
