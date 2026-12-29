"""Studio Việt routes: options, suggestions, script check, start and the run report."""

from app.controllers.studio import new_router
from app.studio.create import local
from app.studio.create.models import (
    CheckIn,
    CheckOut,
    LocalOptions,
    RunReport,
    RunStart,
    StartIn,
    SuggestionsOut,
)

router = new_router("local")


@router.get("/options", response_model=LocalOptions, summary="What Studio Việt can do on this machine")
def get_options() -> LocalOptions:
    return local.options()


@router.get("/suggestions", response_model=SuggestionsOut, summary="Topic ideas from the B-roll catalogue")
def get_suggestions() -> SuggestionsOut:
    return local.suggestions()


@router.post("/check", response_model=CheckOut, summary="Check an own script and B-roll clips, line by line")
def post_check(body: CheckIn) -> CheckOut:
    return local.check(body)


@router.post("/start", response_model=RunStart, summary="Start one Studio Việt video")
def post_start(body: StartIn) -> RunStart:
    return local.start(body)


@router.get("/runs/{run_id}/report", response_model=RunReport, summary="Progress, timings and quality report of one run")
def get_report(run_id: str) -> RunReport:
    return local.report(run_id)
