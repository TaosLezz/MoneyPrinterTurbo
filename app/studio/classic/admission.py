"""Admission for the classic page: the same problems and consents as the old form, without Streamlit.

A check never calls a provider. Costs are shown as text; the server only knows that a charge may happen.
"""

from __future__ import annotations

import hashlib
import json
import threading
from typing import Literal

from pydantic import BaseModel, Field

from app.models.schema import TaskVideoRequest
from app.providers.material.registry import MATERIAL_PROVIDERS
from app.studio.classic.catalogue import _material_ready, _paid_modes, translator
from app.studio.settings.links import settings_link

CONSENT_TEXT = "Dịch vụ này có thể tính phí trên tài khoản của bạn khi tạo video."


class ProblemOut(BaseModel):
    field: str
    message: str
    link: str = ""


class ConsentOut(BaseModel):
    provider: str
    flag: str
    label: str
    sent: str
    cost: str


class CheckOut(BaseModel):
    ok: bool
    problems: list[ProblemOut] = Field(default_factory=list)
    consents: list[ConsentOut] = Field(default_factory=list)
    signature: str
    quotes: Literal["none"] = "none"


def input_signature(params: TaskVideoRequest) -> str:
    """Hash of the exact inputs. A consent is valid only for this signature."""
    payload = json.dumps(params.model_dump(mode="json", warnings=False), sort_keys=True, default=str)
    return hashlib.sha256(payload.encode()).hexdigest()


def check(params: TaskVideoRequest, lang: str = "vi") -> CheckOut:
    t = translator(lang)
    problems: list[ProblemOut] = []
    source = params.video_source or "pexels"
    spec = MATERIAL_PROVIDERS.get(source)
    if spec is None:
        problems.append(ProblemOut(
            field="video_source", message=t("Unknown video source.", "Nguồn video không tồn tại."),
        ))
    else:
        ready, missing = _material_ready(t)[source]
        if not ready:
            problems.append(ProblemOut(
                field="video_source", message=missing,
                link=settings_link("video", source) if spec.group != "local" else "",
            ))
    consents: list[ConsentOut] = []
    if spec is not None and _paid_modes().get(source) == "may_charge":
        flag = f"confirm_{source}_charge"
        consents.append(ConsentOut(
            provider=source, flag=flag, label=spec.default_label,
            sent=t("The script and the video settings are sent to this service.",
                   "Kịch bản và thông số video được gửi tới dịch vụ này."),
            cost=CONSENT_TEXT,
        ))
    ok = not problems and all(bool(getattr(params, c.flag, False)) for c in consents)
    return CheckOut(ok=ok, problems=problems, consents=consents, signature=input_signature(params))


_lock = threading.Lock()
_active: dict[str, str] = {}  # signature -> task id


def claim(signature: str, new_task_id: str) -> tuple[str, bool]:
    """Return (task id, rejoined). An identical run still in progress is joined, not started again."""
    from app.services import webui_task

    with _lock:
        existing = _active.get(signature)
        if existing and webui_task.is_generation_active(existing):
            return existing, True
        _active[signature] = new_task_id
        return new_task_id, False


def release(signature: str, task_id: str) -> None:
    with _lock:
        if _active.get(signature) == task_id:
            _active.pop(signature, None)
