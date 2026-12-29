"""Home page API.

    GET  /api/v1/studio/create/options   styles, readiness, ranges, consent needs
    POST /api/v1/studio/create/plan      what would happen for this input (starts nothing)
    POST /api/v1/studio/create/quick     start the plan (paid writers need consent)
"""

from __future__ import annotations

import threading

from pydantic import BaseModel, Field

from app.controllers.studio import new_router
from app.studio.create import options as options_service
from app.studio.create import quick as quick_service
from app.studio.create.rules import RATIOS, STYLES, make_plan
from app.studio.errors import StudioError
from app.studio.creative import writers as writers_service

router = new_router("create")


class StyleOut(BaseModel):
    style: str
    label: str
    line: str
    state: str = Field(description="ready | missing")
    reason: str = ""
    settings: str | None = None
    seconds: dict[str, int]
    ratios: list[str]
    max_count: int
    accepts_script: bool
    may_charge: bool


class PlanIn(BaseModel):
    topic: str = Field(min_length=1, max_length=300)
    script: str = Field("", max_length=20000)
    style: str = "auto"
    count: int = Field(1, ge=1, le=10)
    seconds: int = Field(30, ge=1, le=600)
    ratio: str = "9:16"
    voice: str = "auto"


class Consent(BaseModel):
    provider: str
    what_is_sent: str


class ProblemOut(BaseModel):
    code: str
    message: str
    settings: str | None = None


class PlanOut(BaseModel):
    style: str
    engine: str
    reason: str
    seconds: int
    ratio: str
    count: int
    adjustments: list[str]
    warnings: list[str]
    consent: Consent | None
    problems: list[ProblemOut]


class QuickIn(PlanIn):
    consent: bool = False
    idempotency_key: str = Field("", max_length=120)


class QuickOut(BaseModel):
    job_ids: list[str]
    project_id: str | None
    batch_id: str | None


_started: dict[str, QuickOut] = {}
_lock = threading.Lock()


def _validate(body: PlanIn) -> None:
    if body.style not in STYLES:
        raise StudioError(400, "invalid", "Kiểu video này không có.", "Chọn một kiểu trong danh sách.")
    if body.ratio not in RATIOS:
        raise StudioError(400, "invalid", "Tỷ lệ khung hình không hợp lệ.", "Chọn 9:16, 16:9 hoặc 1:1.")


def _plan(body: PlanIn) -> PlanOut:
    _validate(body)
    ready = options_service.readiness()
    plan = make_plan(body.style, body.seconds, body.ratio, body.count, ready)
    consent = None
    if plan.engine == "creative":
        paid = writers_service.readiness().paid
        if paid:
            consent = Consent(
                provider=", ".join(paid),
                what_is_sent="Chủ đề và yêu cầu của bạn được gửi tới nhà cung cấp trả phí để viết kịch bản.",
            )
    problems = [
        ProblemOut(code="not_ready", message=message, settings=options_service.SETTINGS_FOR.get(plan.style))
        for message in plan.problems
    ]
    return PlanOut(
        style=plan.style,
        engine=plan.engine,
        reason=plan.reason,
        seconds=plan.seconds,
        ratio=plan.ratio,
        count=plan.count,
        adjustments=plan.adjustments,
        warnings=plan.warnings,
        consent=consent,
        problems=problems,
    )


@router.get("/options", response_model=list[StyleOut])
def get_options() -> list[StyleOut]:
    return [StyleOut(**item) for item in options_service.options()]


@router.post("/plan", response_model=PlanOut)
def post_plan(body: PlanIn) -> PlanOut:
    return _plan(body)


@router.post("/quick", response_model=QuickOut)
def post_quick(body: QuickIn) -> QuickOut:
    key = body.idempotency_key.strip()
    with _lock:
        if key and key in _started:
            return _started[key]
    plan = _plan(body)
    if plan.problems:
        raise StudioError(409, "not_ready", plan.problems[0].message, "Sửa mục này rồi bấm tạo lại.")
    if plan.consent and not body.consent:
        raise StudioError(409, "consent_required", "Cần đồng ý gửi yêu cầu tới nhà cung cấp trả phí.",
                          "Đánh dấu đồng ý ngay dưới ô nhập rồi bấm tạo lại.")
    adapter = quick_service.ENGINES.get(plan.engine)
    if adapter is None:
        raise StudioError(409, "not_ready", "Kiểu này chưa được nối với máy dựng video.", "Chọn kiểu khác.")
    try:
        result = adapter(
            topic=body.topic, seconds=plan.seconds, ratio=plan.ratio, count=plan.count,
            consent=body.consent, voice=body.voice, idempotency_key=key or body.topic,
        )
    except StudioError:
        raise
    except Exception as exc:  # an engine's own failure is shown as a plain problem, never a stack trace
        raise StudioError(409, "start_failed", "Chưa bắt đầu được video.", str(type(exc).__name__)) from exc
    out = QuickOut(**result)
    if key:
        with _lock:
            _started[key] = out
    return out
