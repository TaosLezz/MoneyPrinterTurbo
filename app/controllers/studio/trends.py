"""Voice Trend Agent routes: weekly toggle, explicit scan, list, states, jobs, A/B, save, use."""

from __future__ import annotations

from fastapi import Query, Request, Response
from pydantic import BaseModel, Field

from app.controllers.studio import new_router
from app.studio.errors import StudioError
from app.studio.trends import service
from app.studio.trends.service import (
    GENRES, Approved, JobRef, Offsets, TrendSettingsOut, VideoDetail, VideoPage,
)

router = new_router("trends")


class SettingsIn(BaseModel):
    weekly: bool


class SeparateIn(BaseModel):
    rights: bool = Field(False, description="The person confirmed they may use this voice")


class EvaluateIn(BaseModel):
    rights: bool = False
    start: float = Field(0.0, ge=0, le=37)
    duration: float = Field(5.0, ge=3, le=12)
    other: float = Field(6.0, ge=0, le=37)
    length: float = Field(5.0, ge=3, le=12)
    prompt: str = Field("", max_length=400)
    text: str = Field("", max_length=400)


class EnrollIn(BaseModel):
    rights: bool = False
    genre: str = Field("Tổng hợp", min_length=1, max_length=40)


class UseOut(BaseModel):
    voice: Approved
    message: str


class GenresOut(BaseModel):
    genres: list[str]


@router.get("/settings", response_model=TrendSettingsOut, summary="Weekly refresh switch")
def get_settings() -> TrendSettingsOut:
    return TrendSettingsOut(weekly=service.weekly_enabled())


@router.put("/settings", response_model=TrendSettingsOut, summary="Turn the weekly refresh on or off")
def put_settings(body: SettingsIn) -> TrendSettingsOut:
    return service.set_weekly(body.weekly)


@router.post("/scan", response_model=JobRef, summary="Scan YouTube for recap videos with a million views (explicit click)")
def scan() -> JobRef:
    return service.start_scan()


@router.get("/videos", response_model=VideoPage, summary="Scanned videos with their state")
def videos(q: str = Query("", max_length=120)) -> VideoPage:
    return service.list_videos(query=q)


@router.get("/videos/{key}", response_model=VideoDetail, summary="One video: states, takes, transcripts, job")
def video(key: str) -> VideoDetail:
    return service.detail(key)


@router.post("/videos/{key}/reveal", status_code=204, summary="Show the folder shared by the takes")
def reveal(key: str, request: Request) -> Response:
    if not request.client or request.client.host not in {"127.0.0.1", "::1", "localhost"}:
        raise StudioError(403, "loopback_only", "Chỉ mở được thư mục trên máy chạy Studio.")
    service.reveal(key)
    return Response(status_code=204)


@router.post("/videos/{key}/separate", response_model=JobRef, summary="Separate the voice of the first 40 seconds")
def separate(key: str, body: SeparateIn) -> JobRef:
    return service.start_separate(key, body.rights)


@router.post("/videos/{key}/evaluate", response_model=JobRef, summary="Make three takes and score them")
def evaluate(key: str, body: EvaluateIn) -> JobRef:
    offsets = Offsets(start=body.start, duration=body.duration, other=body.other, length=body.length)
    return service.start_evaluate(key, body.rights, offsets, body.prompt, body.text)


@router.post("/videos/{key}/enroll", response_model=JobRef, summary="Save the tested voice for a genre")
def enroll(key: str, body: EnrollIn) -> JobRef:
    return service.start_enroll(key, body.rights, body.genre)


@router.post("/videos/{key}/use", response_model=UseOut, summary="Use the saved voice in a video")
def use(key: str) -> UseOut:
    voice = service.use(key)
    return UseOut(voice=voice, message="Đã chọn giọng đã lưu để dùng trong video.")


@router.get("/readiness", response_model=service.ReadyOut, summary="Whether this machine can run the GPU steps")
def readiness() -> service.ReadyOut:
    return service.readiness()


@router.get("/genres", response_model=GenresOut, summary="Genres a saved voice can be filed under")
def genres() -> GenresOut:
    return GenresOut(genres=list(GENRES))


@router.get("/jobs/{job_id}", response_model=JobRef, summary="Status and current step of one trend job")
def job(job_id: str) -> JobRef:
    return service.job_status(job_id)
