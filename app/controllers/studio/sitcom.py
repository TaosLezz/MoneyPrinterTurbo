"""Sitcom routes: options and readiness, start an episode, write a dialogue only, follow runs, list episodes."""

from app.controllers.studio import new_router
from app.studio.cartoons import sitcom as service
from app.studio.contracts import Job
from app.studio.cartoons.sitcom import (
    EpisodeDetail,
    EpisodeItem,
    SitcomOptions,
    SitcomStart,
    StartStory,
    StoryResult,
)

router = new_router("sitcom")


@router.get("/options", response_model=SitcomOptions, operation_id="sitcom_options",
            summary="Cast, voices allowed per role, and what this machine can run")
def options() -> SitcomOptions:
    return service.options()


@router.post("/start", response_model=Job, operation_id="sitcom_start",
             summary="Make one episode (background run, idempotent)")
def start(body: SitcomStart) -> Job:
    return service.start(body)


@router.post("/story", response_model=Job, operation_id="sitcom_story_start",
             summary="Write the dialogue only, to read or edit before rendering")
def start_story(body: StartStory) -> Job:
    return service.start_story(body)


@router.get("/story/{local}", response_model=StoryResult, operation_id="sitcom_story_get",
            summary="State of a dialogue run and its lines once written")
def story(local: str) -> StoryResult:
    return service.story(local)


@router.get("/runs/{local}", response_model=Job, operation_id="sitcom_run_get",
            summary="State and stages of one episode run")
def run(local: str) -> Job:
    return service.job(local)


@router.post("/runs/{local}/cancel", response_model=Job, operation_id="sitcom_run_cancel",
             summary="Stop the run and everything it started")
def cancel(local: str) -> Job:
    return service.cancel(local)


@router.get("/episodes", response_model=list[EpisodeItem], operation_id="sitcom_episodes",
            summary="Finished episodes, newest first")
def episodes() -> list[EpisodeItem]:
    return service.episodes()


@router.get("/episodes/{episode_id}", response_model=EpisodeDetail, operation_id="sitcom_episode_get",
            summary="One episode: dialogue, voices and casting scores")
def episode(episode_id: str) -> EpisodeDetail:
    return service.episode(episode_id)
