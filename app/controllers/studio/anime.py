"""Anime AI routes: options and readiness, plan three shots, render a film, follow runs, history."""

from app.controllers.studio import new_router
from app.studio.anime import service as service
from app.studio.anime.service import AnimeOptions, AnimeRun, PlanResult, PlanStart, RenderStart
from app.studio.contracts import Job

router = new_router("anime")


@router.get("/options", response_model=AnimeOptions, operation_id="anime_options",
            summary="Planners, sizes, limits and what this machine can render")
def options() -> AnimeOptions:
    return service.options()


@router.post("/plan", response_model=Job, operation_id="anime_plan_start",
             summary="Write three shot prompts from a brief (background run, idempotent)")
def plan(body: PlanStart) -> Job:
    return service.start_plan(body)


@router.get("/plan/{local}", response_model=PlanResult, operation_id="anime_plan_get",
            summary="State of a planning run and its three shots once written")
def plan_result(local: str) -> PlanResult:
    return service.plan_result(local)


@router.post("/render", response_model=Job, operation_id="anime_render_start",
             summary="Render one film from three shots on the GPU (background run, idempotent)")
def render(body: RenderStart) -> Job:
    return service.start_render(body)


@router.get("/runs/{local}", response_model=AnimeRun, operation_id="anime_run_get",
            summary="One film: state, stages, shots, seed, video and the three stills")
def run(local: str) -> AnimeRun:
    return service.run(local)


@router.post("/runs/{local}/cancel", response_model=Job, operation_id="anime_run_cancel",
             summary="Stop the run and everything it started")
def cancel(local: str) -> Job:
    return service.cancel(local)


@router.get("/history", response_model=list[AnimeRun], operation_id="anime_history",
            summary="Finished and unfinished films, newest first")
def history() -> list[AnimeRun]:
    return service.history()
