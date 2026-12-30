"""/api/v1/studio/jobs: one list of all work, its log, cancel, retry, delete and live events.

Routes are declared as plain ``def`` so they run in the thread pool. ``/events`` is declared
before ``/{job_id}`` so the path is not read as an id.
"""

from typing import Literal

from fastapi import Query
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel

from app.controllers.studio import new_router
from app.studio import jobs as svc
from app.studio.contracts import Job
from app.studio.errors import StudioError, not_found

router = new_router("jobs")
# Routes are declared with plain defs: FastAPI runs them in the thread pool.


class Done(BaseModel):
    ok: bool = True


def _lookup(job_id: str) -> tuple[svc.Source, str]:
    try:
        return svc.source_for(job_id)
    except (ValueError, KeyError):
        raise not_found("công việc này") from None


def _failed_action(exc: Exception) -> StudioError:
    if isinstance(exc, StudioError):
        return exc  # the engine already said it in plain words
    if isinstance(exc, PermissionError):
        return StudioError(409, "not_allowed", "Không thể làm việc này với công việc này.",
                           "Công việc này cần nhập lại thông tin hoặc không hỗ trợ thao tác này.")
    if isinstance(exc, RuntimeError):
        return StudioError(409, "busy", "Công việc đang chạy.",
                           "Đợi công việc xong hoặc dừng nó trước.")
    return not_found("công việc này")


@router.get("/events", summary="Live changes of jobs (server-sent events)",
            response_class=Response)
def events():
    return StreamingResponse(
        svc.stream(), media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("", response_model=svc.JobPage, summary="List jobs, newest first")
def list_jobs(
    state: Literal["queued", "running", "done", "failed", "cancelled", "interrupted"] | None = None,
    engine: str | None = Query(None, max_length=41),
    parent: str | None = Query(None, max_length=200),
    search: str | None = Query(None, max_length=200),
    limit: int = Query(50, ge=1, le=200),
    cursor: str | None = Query(None, max_length=12),
) -> svc.JobPage:
    filtered = svc.filter_jobs(svc.all_jobs(), state=state, engine=engine, parent=parent, search=search)
    chunk, nxt = svc.page(filtered, limit, cursor)
    return svc.JobPage(jobs=chunk, next_cursor=nxt, total=len(filtered))


@router.get("/{job_id}", response_model=Job, summary="One job")
def get_job(job_id: str) -> Job:
    source, local = _lookup(job_id)
    job = source.get(local)
    if job is None:
        raise not_found("công việc này")
    return job


@router.get("/{job_id}/log", response_model=svc.LogTail, summary="Last lines of the log, redacted")
def job_log(job_id: str, lines: int = Query(200, ge=1, le=1000)) -> svc.LogTail:
    source, local = _lookup(job_id)
    found = source.log(local, lines)
    if found is None:
        if source.get(local) is None:
            raise not_found("công việc này")
        found = "", False  # it waits for its turn, or its log was only in memory
    text, truncated = found
    return svc.LogTail(text=text, truncated=truncated)


@router.post("/{job_id}/cancel", response_model=Job, summary="Stop a running job and its children")
def cancel_job(job_id: str) -> Job:
    source, local = _lookup(job_id)
    if not source.can_cancel:
        raise StudioError(409, "not_allowed", "Công việc này không thể dừng từ đây.",
                          "Dừng nó ở màn hình gốc của công việc.")
    try:
        return source.cancel(local)
    except Exception as exc:  # map to a Vietnamese problem, never a traceback
        raise _failed_action(exc) from exc


@router.post("/{job_id}/retry", response_model=Job, summary="Run the same request again")
def retry_job(job_id: str) -> Job:
    source, local = _lookup(job_id)
    if not source.can_retry:
        raise StudioError(409, "not_allowed", "Công việc này không thể chạy lại.", "")
    try:
        return source.retry(local)
    except Exception as exc:
        raise _failed_action(exc) from exc


@router.delete("/{job_id}", response_model=Done, summary="Remove a finished job's files")
def delete_job(job_id: str) -> Done:
    source, local = _lookup(job_id)
    if not source.can_delete:
        raise StudioError(409, "not_allowed", "Công việc này không thể xóa từ đây.", "")
    try:
        source.delete(local)
    except Exception as exc:
        raise _failed_action(exc) from exc
    return Done()
