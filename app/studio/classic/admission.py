"""Admission for the classic page: the same problems and consents as the old form, without Streamlit.

A check never calls a provider. Costs are shown as text; the server only knows that a charge may happen.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import threading
from typing import Literal

from pydantic import BaseModel, Field

from app.models.schema import TaskVideoRequest
from app.providers.material.registry import MATERIAL_PROVIDERS
from app.config import config
from app.studio.classic.catalogue import _material_ready, _paid_modes, _tts_ready, translator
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


# BGM modes that bill through an AI music provider, with the TTS registry id that holds their credentials.
AI_MUSIC_PROVIDERS: dict[str, str] = {"elevenlabs": "elevenlabs", "useapi": "useapi-kling"}
AI_MUSIC_NEEDS_PROMPT: dict[str, str] = {"sonilo": "sonilo_bgm_prompt", "useapi": "video_music_prompt"}
UPLOAD_PURPOSE: dict[str, str] = {
    "custom_audio_file": "voiceover",
    "bgm_file": "bgm",
}
_UPLOAD_ID = re.compile(r"^[0-9a-f]{32}$")


def _upload_problem(value: str, purpose: str, field: str, t) -> ProblemOut | None:
    """A file reference must be an upload id from the uploads API, never a path from the browser."""
    from app.studio import errors
    from app.studio.uploads import resolve_upload

    if not _UPLOAD_ID.match(value):
        return ProblemOut(field=field, message=t(
            "Upload the file again in this step.", "Hãy tải tệp lên lại trong bước này."))
    try:
        resolve_upload(value, purpose)
    except errors.StudioError as exc:
        return ProblemOut(field=field, message=exc.message)
    return None


def _tts_spec(provider_id: str):
    from app.providers.tts.registry import TTS_PROVIDER_REGISTRY

    return next((spec for spec in TTS_PROVIDER_REGISTRY if spec.provider_id == provider_id), None)


def check(params: TaskVideoRequest, lang: str = "vi") -> CheckOut:
    from app.providers.tts.registry import qualified_provider_id

    t = translator(lang)
    problems: list[ProblemOut] = []
    consents: list[ConsentOut] = []

    if not (params.video_subject or params.video_script or params.video_terms):
        problems.append(ProblemOut(
            field="video_subject", message=t("Enter a topic or a script.", "Nhập chủ đề hoặc kịch bản."),
        ))

    # Material source.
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
    if spec is not None and _paid_modes().get(source) == "may_charge":
        consents.append(ConsentOut(
            provider=source, flag=f"confirm_{source}_charge", label=spec.default_label,
            sent=t("The script and the video settings are sent to this service.",
                   "Kịch bản và thông số video được gửi tới dịch vụ này."),
            cost=CONSENT_TEXT,
        ))
    for value in params.video_materials or []:
        if value:
            problem = _upload_problem(value, "material", "video_materials", t)
            if problem:
                problems.append(problem)

    # Voice. A voice without a provider prefix belongs to the default (Edge) provider.
    provider_id = qualified_provider_id(params.voice_name) or "edge"
    voice_spec = _tts_spec(provider_id)
    if not (params.voice_name or "").strip():
        problems.append(ProblemOut(field="voice_name", message=t("Choose a voice.", "Chọn giọng đọc.")))
    elif voice_spec is not None:
        ready, missing = _tts_ready(voice_spec, t)
        if not ready:
            problems.append(ProblemOut(
                field="voice_name", message=missing,
                link=settings_link("voice", provider_id),
            ))
    if params.custom_audio_file:
        problem = _upload_problem(params.custom_audio_file, UPLOAD_PURPOSE["custom_audio_file"],
                                  "custom_audio_file", t)
        if problem:
            problems.append(problem)

    # Background music.
    bgm = params.bgm_type or ""
    if bgm == "custom":
        if not params.bgm_file:
            problems.append(ProblemOut(field="bgm_file", message=t("Upload a music file.", "Tải lên tệp nhạc nền.")))
        else:
            problem = _upload_problem(params.bgm_file, UPLOAD_PURPOSE["bgm_file"], "bgm_file", t)
            if problem:
                problems.append(problem)
    if bgm in AI_MUSIC_PROVIDERS or bgm == "sonilo":
        prompt_field = AI_MUSIC_NEEDS_PROMPT.get(bgm)
        if prompt_field and not str(getattr(params, prompt_field, "") or "").strip():
            problems.append(ProblemOut(field=prompt_field, message=t(
                "Describe the music.", "Mô tả nhạc nền cần tạo.")))
        if bgm == "sonilo":
            key_ready = bool(str(config.app.get("sonilo_api_key", "") or "").strip()
                             or os.environ.get("SONILO_API_KEY", "").strip())
            if not key_ready:
                problems.append(ProblemOut(
                    field="bgm_type", message=t("Missing key", "Chưa có khóa API trong Cài đặt."),
                    link=settings_link("voice", "sonilo"),
                ))
        else:
            music_spec = _tts_spec(AI_MUSIC_PROVIDERS[bgm])
            if music_spec is not None:
                ready, missing = _tts_ready(music_spec, t)
                if not ready:
                    problems.append(ProblemOut(
                        field="bgm_type", message=missing,
                        link=settings_link("voice", AI_MUSIC_PROVIDERS[bgm]),
                    ))
        # Paid per run. The schema has no confirm flag for these yet, so the run stays refused until it does.
        consents.append(ConsentOut(
            provider=bgm, flag=f"confirm_{bgm}_charge", label=bgm,
            sent=t("The music prompt and the video length are sent to this service.",
                   "Mô tả nhạc và độ dài video được gửi tới dịch vụ này."),
            cost=CONSENT_TEXT,
        ))

    # Subtitles.
    if params.subtitle_enabled:
        from app.studio.classic.catalogue import _fonts

        font_ids = {font.value for font in _fonts(lang)}
        if params.font_name and font_ids and params.font_name not in font_ids:
            problems.append(ProblemOut(field="font_name", message=t(
                "Choose a font from the list.", "Chọn phông chữ có trong danh sách.")))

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
