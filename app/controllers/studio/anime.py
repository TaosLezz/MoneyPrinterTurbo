"""Anime AI routes: options and readiness, plan three shots, render a film, follow runs, history."""

from app.controllers.studio import new_router
from app.studio.anime import duel as duel_service
from app.studio.anime import scene3d as scene3d_service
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


# --- Blender 3D bridge film (S-104) ---------------------------------------------------------

@router.get("/scene3d/options", response_model=scene3d_service.Scene3DOptions, operation_id="scene3d_options",
            summary="Scene choices, Blender and FFmpeg readiness, ChatGPT availability")
def scene3d_options() -> scene3d_service.Scene3DOptions:
    return scene3d_service.options()


@router.post("/scene3d/plan", response_model=scene3d_service.PlanResult, operation_id="scene3d_plan_start",
             summary="Read a scene from the brief (local, at once) or write it with ChatGPT (background run)")
def scene3d_plan(body: scene3d_service.PlanStart) -> scene3d_service.PlanResult:
    return scene3d_service.start_plan(body)


@router.get("/scene3d/plan/{local}", response_model=scene3d_service.PlanResult, operation_id="scene3d_plan_get",
            summary="State of a ChatGPT scene run and its plan once written")
def scene3d_plan_get(local: str) -> scene3d_service.PlanResult:
    return scene3d_service.plan_result(local)


@router.post("/scene3d/render", response_model=Job, operation_id="scene3d_render_start",
             summary="Render the 3D bridge film with Blender (background run, idempotent)")
def scene3d_render(body: scene3d_service.RenderStart) -> Job:
    return scene3d_service.start_render(body)


@router.get("/scene3d/runs/{local}", response_model=scene3d_service.Scene3DRun, operation_id="scene3d_run_get",
            summary="One 3D film: state, stage, progress, plan and video")
def scene3d_run(local: str) -> scene3d_service.Scene3DRun:
    return scene3d_service.run(local)


@router.post("/scene3d/runs/{local}/cancel", response_model=Job, operation_id="scene3d_run_cancel",
             summary="Stop the 3D render and everything it started")
def scene3d_cancel(local: str) -> Job:
    return scene3d_service.cancel(local)


@router.get("/scene3d/history", response_model=list[scene3d_service.Scene3DRun], operation_id="scene3d_history",
            summary="3D films, newest first")
def scene3d_history() -> list[scene3d_service.Scene3DRun]:
    return scene3d_service.history()


# --- Duel animation (S-105) ----------------------------------------------------------------

@router.get("/duel/options", response_model=duel_service.DuelOptions, operation_id="duel_options",
            summary="Light choices and what this machine can render")
def duel_options() -> duel_service.DuelOptions:
    return duel_service.options()


@router.post("/duel/render", response_model=Job, operation_id="duel_render_start",
             summary="Render the duel animation (background run, idempotent)")
def duel_render(body: duel_service.DuelStart) -> Job:
    return duel_service.start(body)


@router.get("/duel/runs/{local}", response_model=duel_service.DuelRun, operation_id="duel_run_get",
            summary="One duel animation: state, progress and the film once done")
def duel_run(local: str) -> duel_service.DuelRun:
    return duel_service.run(local)


@router.post("/duel/runs/{local}/cancel", response_model=Job, operation_id="duel_run_cancel",
             summary="Stop the duel render")
def duel_cancel(local: str) -> Job:
    return duel_service.cancel(local)


@router.get("/duel/history", response_model=list[duel_service.DuelRun], operation_id="duel_history",
            summary="Duel animations, newest first")
def duel_history() -> list[duel_service.DuelRun]:
    return duel_service.history()
