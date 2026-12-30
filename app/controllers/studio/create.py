"""Home page API.

    GET  /api/v1/studio/create/options   styles, readiness, ranges, consent needs
    POST /api/v1/studio/create/plan      what would happen for this input (starts nothing)
    POST /api/v1/studio/create/quick     start the plan (paid writers need consent)
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.controllers.studio import new_router
from app.studio.cartoons.sitcom import TOPIC_MAX as SITCOM_TOPIC_MAX
from app.studio.create.models import LOCAL_TOPIC_MAX
from app.studio.create import local as local_service
from app.studio.create import options as options_service
from app.studio.create import quick as quick_service
from app.studio.create.rules import (
    LOCAL_SECONDS_MAX,
    LOCAL_SECONDS_MIN,
    PER_LINE_SECONDS,
    RATIOS,
    STYLES,
    VoicePick,
    make_plan,
)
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
    home_max_count: int  # the most the home page sends in one start (PlanIn limit)
    accepts_script: bool
    may_charge: bool


class PlanIn(BaseModel):
    topic: str = Field(min_length=1, max_length=300)
    script: str = Field("", max_length=20000)
    style: str = "auto"
    count: int = Field(1, ge=1, le=options_service.HOME_MAX_COUNT)
    seconds: int = Field(30, ge=1, le=600)
    ratio: str = "9:16"
    voice: str = Field("auto", max_length=120)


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
    voice_id: str = Field("", description="Voice the engine will use; empty when the style has none")
    voice_name: str = Field("", description="Name of that voice, shown in the plan line")
    script_used: bool = Field(False, description="True when the pasted script is what the engine will read")


class QuickIn(PlanIn):
    consent: bool = False
    idempotency_key: str = Field("", max_length=120)


class QuickOut(BaseModel):
    job_ids: list[str]
    project_id: str | None
    batch_id: str | None


def _validate(body: PlanIn) -> None:
    if body.style not in STYLES:
        raise StudioError(400, "invalid", "Kiểu video này không có.", "Chọn một kiểu trong danh sách.")
    if body.ratio not in RATIOS:
        raise StudioError(400, "invalid", "Tỷ lệ khung hình không hợp lệ.", "Chọn 9:16, 16:9 hoặc 1:1.")


def _script_check(script: str) -> tuple[int, list[str]]:
    """Lines of a pasted script and the problems of each line (Studio Việt's own rules)."""
    lines = local_service._normalise_lines(script)
    if not lines:
        return 0, []
    seconds = min(LOCAL_SECONDS_MAX, max(LOCAL_SECONDS_MIN, len(lines) * PER_LINE_SECONDS))
    rows, problems, _ = local_service.check_script(script, seconds)
    return len(lines), [row.problem for row in rows if not row.ok] + list(problems)


def _voice_for(chosen: str, body: PlanIn) -> VoicePick:
    if chosen in ("local", "review"):
        return quick_service.pick_vn_voice(body.topic, body.voice, review=chosen == "review")
    if chosen == "stock":
        return quick_service.pick_stock_voice(body.voice)
    return VoicePick()


def _plan(body: PlanIn) -> PlanOut:
    _validate(body)
    ready = options_service.readiness()
    has_script = bool(body.script.strip())
    lines, script_problems = _script_check(body.script) if has_script else (0, [])
    first = make_plan(body.style, body.seconds, body.ratio, body.count, ready, script=body.script,
                      script_lines=lines, script_problems=script_problems)
    plan = make_plan(body.style, body.seconds, body.ratio, body.count, ready, script=body.script,
                     script_lines=lines, script_problems=script_problems,
                     voice=_voice_for(first.style, body))
    consent = None
    if plan.engine == "creative":
        paid = writers_service.readiness().paid
        if paid:
            consent = Consent(
                provider=", ".join(paid),
                what_is_sent="Chủ đề và yêu cầu của bạn được gửi tới nhà cung cấp trả phí để viết kịch bản.",
            )
    problems = [ProblemOut(code="not_ready", message=p.message, settings=p.settings) for p in plan.problems]
    limit = {"local": LOCAL_TOPIC_MAX, "review": LOCAL_TOPIC_MAX, "sitcom": SITCOM_TOPIC_MAX}.get(plan.style)
    if plan.count == 1 and limit and len(" ".join(body.topic.split())) > limit:
        problems.append(ProblemOut(code="topic_length", message=f"Rút gọn chủ đề còn tối đa {limit} ký tự."))
    warnings = list(plan.warnings)
    if plan.count > 1 and plan.style in ("local", "sitcom", "stock") and not writers_service.readiness().ready:
        warnings.append("Chưa có AI viết ý tưởng sẵn sàng, nên nhiều video sẽ không bắt đầu từ đây. "
                        "Mở Tạo lô để gõ ý tưởng cho từng video.")
    return PlanOut(
        style=plan.style,
        engine=plan.engine,
        reason=plan.reason,
        seconds=plan.seconds,
        ratio=plan.ratio,
        count=plan.count,
        adjustments=plan.adjustments,
        warnings=warnings,
        consent=consent,
        problems=problems,
        voice_id=plan.voice_id,
        voice_name=plan.voice_name,
        script_used=plan.script_used,
    )


@router.get("/options", response_model=list[StyleOut])
def get_options() -> list[StyleOut]:
    return [StyleOut(**item) for item in options_service.options()]


@router.post("/plan", response_model=PlanOut)
def post_plan(body: PlanIn) -> PlanOut:
    return _plan(body)


@router.post("/quick", response_model=QuickOut)
def post_quick(body: QuickIn) -> QuickOut:
    plan = _plan(body)
    if plan.problems:
        raise StudioError(409, "not_ready", plan.problems[0].message,
                          "Sửa mục này rồi bấm tạo lại.")
    if plan.consent and not body.consent:
        raise StudioError(409, "consent_required", "Cần đồng ý gửi yêu cầu tới nhà cung cấp trả phí.",
                          "Đánh dấu đồng ý ngay dưới ô nhập rồi bấm tạo lại.")
    adapter = quick_service.ENGINES.get(plan.engine)
    if adapter is None:
        raise StudioError(409, "not_ready", "Kiểu này chưa được nối với máy dựng video.", "Chọn kiểu khác.")
    key = body.idempotency_key.strip()
    if key:
        digest = quick_service.fingerprint({"topic": body.topic.strip(), "script": body.script, "style": plan.style,
                                            "seconds": plan.seconds, "ratio": plan.ratio, "count": plan.count,
                                            "voice": plan.voice_id})
        replay = quick_service.claim(key, digest)
        if replay is not None:
            return QuickOut(**replay)
    start = quick_service.Start(
        topic=" ".join(body.topic.split()),
        script=body.script if plan.script_used else "",
        seconds=plan.seconds, ratio=plan.ratio, count=plan.count, consent=body.consent,
        voice_id=plan.voice_id, key=key or " ".join(body.topic.split()),
    )
    try:
        result = adapter(start)
    except StudioError:
        if key:
            quick_service.finish(key, None)
        raise
    except Exception as exc:  # an engine's own failure is shown as a plain problem, never a stack trace
        if key:
            quick_service.finish(key, None)
        raise StudioError(409, "start_failed", "Chưa bắt đầu được video.", str(type(exc).__name__)) from exc
    if key:
        quick_service.finish(key, result)
    return QuickOut(**result)
