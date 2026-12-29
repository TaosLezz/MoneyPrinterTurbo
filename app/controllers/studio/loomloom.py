"""LoomLoom video source: models with prices, quote, confirmed paid run, candidates, choice, cancel, resume."""

from fastapi import Path, Query

from app.controllers.studio import new_router
from app.studio.classic import loomloom

router = new_router("loomloom")
RUN = Path(..., min_length=1, max_length=160, description="Run id of the LoomLoom video run")


@router.get("/options", response_model=loomloom.LoomVideoOptionsOut, summary="Video models with prices (no charge)")
def get_options(refresh: bool = Query(False)) -> loomloom.LoomVideoOptionsOut:
    return loomloom.options(refresh=refresh)


@router.post("/quote", response_model=loomloom.LoomVideoQuoteOut, summary="Quote the clips (no charge)")
def post_quote(body: loomloom.LoomVideoQuoteIn) -> loomloom.LoomVideoQuoteOut:
    return loomloom.quote(body)


@router.post("/runs", response_model=loomloom.LoomVideoStartOut, summary="Start a quoted run (charges, once per quote)")
def post_run(body: loomloom.LoomVideoStartIn) -> loomloom.LoomVideoStartOut:
    return loomloom.start(body)


@router.get("/runs", response_model=loomloom.LoomVideoRunsOut, summary="Recent LoomLoom video runs")
def get_runs() -> loomloom.LoomVideoRunsOut:
    return loomloom.runs()


@router.get("/runs/{run_id}", response_model=loomloom.LoomVideoRunOut, summary="One run: stage, candidates, choice")
def get_run(run_id: str = RUN) -> loomloom.LoomVideoRunOut:
    return loomloom.run(run_id)


@router.put("/runs/{run_id}/choice", response_model=loomloom.LoomVideoRunOut, summary="Choose the clips to keep")
def put_choice(body: loomloom.LoomVideoChoiceIn, run_id: str = RUN) -> loomloom.LoomVideoRunOut:
    return loomloom.choose(run_id, body)


@router.post("/runs/{run_id}/cancel", response_model=loomloom.LoomVideoRunOut,
             summary="Stop this run here (the remote run is not cancelled)")
def post_cancel(run_id: str = RUN) -> loomloom.LoomVideoRunOut:
    return loomloom.cancel(run_id)


@router.post("/runs/{run_id}/resume", response_model=loomloom.LoomVideoStartOut,
             summary="Wait for the same remote run again (never charges twice)")
def post_resume(run_id: str = RUN) -> loomloom.LoomVideoStartOut:
    return loomloom.resume(run_id)
