"""Classic creation page: catalogue, admission check and generation (same rules as the old page)."""

import uuid

from fastapi import Path, Query
from pydantic import BaseModel, Field

from app.controllers.studio import new_router
from app.models.schema import TaskVideoRequest
from app.services import webui_task
from app.studio import errors
from app.studio.classic import admission
from app.studio.classic import restore as classic_restore
from app.studio.classic.catalogue import CatalogueOut, build_catalogue

router = new_router("classic")


class GenerateIn(BaseModel):
    params: TaskVideoRequest
    signature: str = Field(min_length=64, max_length=64, pattern=r"^[0-9a-f]+$")
    consents: list[str] = Field(default_factory=list, max_length=8)


class GenerateOut(BaseModel):
    task_id: str
    rejoined: bool


@router.get("/catalogue", response_model=CatalogueOut)
def get_catalogue(lang: str = Query("vi", min_length=2, max_length=16, pattern=r"^[A-Za-z-]+$")) -> CatalogueOut:
    return build_catalogue(lang)


@router.post("/check", response_model=admission.CheckOut)
def check(params: TaskVideoRequest, lang: str = Query("vi", min_length=2, max_length=16, pattern=r"^[A-Za-z-]+$")):
    return admission.check(params, lang)


@router.get("/tasks/{task_id}/restore", response_model=classic_restore.RestoreOut)
def restore_task(task_id: str = Path(..., min_length=8, max_length=64)) -> classic_restore.RestoreOut:
    return classic_restore.restore(task_id)


@router.post("/generate", response_model=GenerateOut)
def generate(body: GenerateIn) -> GenerateOut:
    result = admission.check(body.params)
    if result.problems:
        first = result.problems[0]
        raise errors.StudioError(409, "not_ready", first.message, "Mở Cài đặt để hoàn tất cấu hình.")
    if body.signature != result.signature:
        raise errors.StudioError(
            402, "consent_required", "Thông số đã thay đổi. Hãy xác nhận lại trước khi tạo video.",
            "Kiểm tra lại rồi xác nhận.",
        )
    missing = [c.flag for c in result.consents
               if c.flag not in body.consents or not getattr(body.params, c.flag, False)]
    if missing:
        raise errors.StudioError(
            402, "consent_required", "Cần xác nhận chi phí của dịch vụ trước khi tạo video.",
            "Xác nhận chi phí rồi thử lại.",
        )
    task_id = str(uuid.uuid4())
    current, rejoined = admission.claim(result.signature, task_id)
    if rejoined:
        return GenerateOut(task_id=current, rejoined=True)
    try:
        webui_task.submit_generation(task_id=task_id, params=body.params, capture_logs=True)
    except Exception as exc:  # the queue refused: nothing is left registered as running
        admission.release(result.signature, task_id)
        raise errors.StudioError(
            500, "submit_failed", "Không thể đưa video vào hàng chờ.", "Thử lại sau ít phút.",
        ) from exc
    return GenerateOut(task_id=task_id, rejoined=False)
