"""Sample video analysis routes: options, start from the library or an upload, report, exports, history."""

from typing import Literal

from fastapi import Response

from app.controllers.studio import new_router
from app.studio.analysis import service
from app.studio.analysis.service import AnalysisOptions, AnalysisRun, AnalysisStart
from app.studio.contracts import Job

router = new_router("analysis")


@router.get("/options", response_model=AnalysisOptions, operation_id="analysis_options",
            summary="Limits, library videos, upload purpose and what this machine can read")
def options() -> AnalysisOptions:
    return service.options()


@router.post("/runs", response_model=Job, operation_id="analysis_start",
             summary="Analyse one MP4 from the library or an upload (background run, idempotent)")
def start(body: AnalysisStart) -> Job:
    return service.start(body)


@router.get("/runs/{local}", response_model=AnalysisRun, operation_id="analysis_run_get",
            summary="State of one analysis, and its report once it is done")
def run(local: str) -> AnalysisRun:
    return service.run(local)


@router.post("/runs/{local}/cancel", response_model=Job, operation_id="analysis_run_cancel",
             summary="Stop the analysis")
def cancel(local: str) -> Job:
    return service.cancel(local)


@router.get("/runs/{local}/export/{fmt}", operation_id="analysis_export",
            summary="Report as HTML, PDF or JSON, the same files as the old page",
            responses={200: {"content": {"text/html": {}, "application/pdf": {}, "application/json": {}}}})
def export(local: str, fmt: Literal["html", "pdf", "json"]) -> Response:
    body, name, mime = service.export(local, fmt)
    return Response(content=body, media_type=mime, headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.get("/history", response_model=list[AnalysisRun], operation_id="analysis_history",
            summary="Earlier analyses, newest first")
def history() -> list[AnalysisRun]:
    return service.history()
