"""Creative Engine: storyboards, films, builds, topic requests, batches.

Reads are plain; anything that starts work takes an explicit body and returns the run's state.
Long work runs in the background runner (app/studio/background.py), so it survives a reload.
"""

from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from app.controllers.studio import new_router
from app.studio.creative import batches as batches_service
from app.studio.creative import boards as boards_service
from app.studio.creative import edits as edits_service
from app.studio.creative import library as library_service
from app.studio.creative import series as series_service
from app.studio.creative import builds
from app.studio.creative import films as films_service
from app.studio.creative import requests as requests_service
from app.studio.creative import writers as writers_service
from app.studio.creative.boards import BoardDetail, BoardItem
from app.studio.creative.films import FilmDetail, FilmItem
from app.studio.creative.requests import RequestDetail, RequestIn, RequestSummary
from app.studio.creative.writers import CallEstimate, Readiness

router = new_router("creative")


class FilmBuildIn(BaseModel):
    token: str = Field(description="Storyboard token from /creative/storyboards")
    draft: bool = Field(True, description="Half-size preview, faster")


@router.get("/storyboards", response_model=list[BoardItem], summary="Storyboards that can be built")
def storyboards() -> list[BoardItem]:
    return boards_service.list_boards()


@router.get("/storyboards/{token}", response_model=BoardDetail, summary="One storyboard, shot by shot")
def storyboard(token: str) -> BoardDetail:
    return boards_service.get_board(token)


@router.get("/films", response_model=list[FilmItem], summary="Finished films, newest first")
def films() -> list[FilmItem]:
    return films_service.list_films()


@router.get("/films/{name}", response_model=FilmDetail, summary="One film with its quality report")
def film(name: str) -> FilmDetail:
    return films_service.get_film(name)


@router.post("/films", response_model=builds.BuildStatus, summary="Build a film from a storyboard",
             responses={422: {"description": "Storyboard problems, grouped"}})
def build_film(body: FilmBuildIn):
    try:
        return builds.start_build(body.token, body.draft)
    except builds.BuildProblems as exc:
        return JSONResponse(status_code=422, content={
            "status": 422, "message": exc.message,
            "data": {"code": exc.code, "hint": exc.hint, "problems": exc.problems},
        })


@router.get("/films/{name}/stills/{index}", response_class=FileResponse, summary="Real still of one shot",
            responses={200: {"content": {"image/jpeg": {}}}})
def film_still(name: str, index: int):
    return FileResponse(films_service.still(name, index), media_type="image/jpeg")


@router.get("/films/{name}/build", response_model=builds.BuildStatus, summary="State of the build of a film")
def build_status(name: str) -> builds.BuildStatus:
    return builds.status(name)


@router.post("/films/{name}/build/stop", response_model=builds.BuildStatus, summary="Stop the build")
def build_stop(name: str) -> builds.BuildStatus:
    return builds.stop(name)


@router.get("/films/{name}/versions", response_model=list[builds.Version], summary="Videos written for a film")
def versions(name: str) -> list[builds.Version]:
    return builds.versions(name)


@router.get("/writers", response_model=Readiness, summary="Who writes the topic, free or paid, and what is missing")
def writers() -> Readiness:
    return writers_service.readiness()


@router.get("/writers/estimate", response_model=CallEstimate, summary="Expected number of writer calls")
def writers_estimate(count: int = 1) -> CallEstimate:
    return writers_service.estimate_calls(max(1, min(10, count)))


@router.get("/requests", response_model=list[RequestSummary], summary="Topic requests, newest first")
def requests_list() -> list[RequestSummary]:
    return requests_service.list_requests()


@router.post("/requests", response_model=RequestDetail, summary="Write films from one topic")
def requests_create(body: RequestIn) -> RequestDetail:
    return requests_service.create(body)


@router.get("/requests/{name}", response_model=RequestDetail, summary="One topic request")
def requests_get(name: str) -> RequestDetail:
    return requests_service.get(name)


@router.post("/requests/{name}/continue", response_model=RequestDetail,
             summary="Write what is missing after a failure")
def requests_continue(name: str, body: requests_service.ContinueIn | None = None) -> RequestDetail:
    return requests_service.continue_request(name, consent=bool(body and body.consent))


@router.get("/batches", response_model=list[batches_service.BatchSummary], summary="Batches of films")
def batches() -> list[batches_service.BatchSummary]:
    return batches_service.list_batches()


@router.get("/batches/{name}", response_model=batches_service.BatchDetail, summary="One batch, item by item")
def batch(name: str) -> batches_service.BatchDetail:
    return batches_service.get_batch(name)


@router.put("/storyboards/{token}", response_model=edits_service.EditResult,
            summary="Save an edited storyboard as a new version (the original stays)")
def storyboard_edit(token: str, body: edits_service.EditIn) -> edits_service.EditResult:
    return edits_service.apply(token, body)


@router.get("/models", response_model=list[library_service.ModelItem], summary="3D models in the library")
def models() -> list[library_service.ModelItem]:
    return library_service.list_models()


@router.post("/models", response_model=library_service.ModelItem, summary="Add a model from an upload")
def model_add(body: library_service.AddIn) -> library_service.ModelItem:
    return library_service.add(body)


@router.delete("/models/{id}", status_code=204, summary="Delete one model's own files")
def model_delete(id: str):
    library_service.delete(id)
    return None


@router.get("/models/trial-options", response_model=library_service.TrialOptions,
            summary="Places and times of day for a trial storyboard")
def model_trial_options() -> library_service.TrialOptions:
    return library_service.trial_options()


@router.post("/models/{id}/trial", response_model=library_service.TrialOut,
             summary="Write a trial storyboard with one model (no render)")
def model_trial(id: str, body: library_service.TrialIn) -> library_service.TrialOut:
    return library_service.make_trial(id, body)


@router.get("/models/guide", response_model=library_service.Guide, summary="How to add a model")
def model_guide() -> library_service.Guide:
    return library_service.guide()


@router.post("/models/starter", response_model=list[library_service.ModelItem],
             summary="Download the starter set (explicit action)")
def model_starter() -> list[library_service.ModelItem]:
    return library_service.starter()


@router.get("/series", response_model=list[series_service.SeriesSummary], summary="Local series, newest first")
def series_list() -> list[series_service.SeriesSummary]:
    return series_service.list_series()


@router.post("/series", response_model=series_service.SeriesDetail, summary="Start a local series of 5 films")
def series_start(body: series_service.SeriesStart) -> series_service.SeriesDetail:
    return series_service.start(body)


@router.get("/series/{name}", response_model=series_service.SeriesDetail, summary="One series, episode by episode")
def series_get(name: str) -> series_service.SeriesDetail:
    return series_service.get(name)
