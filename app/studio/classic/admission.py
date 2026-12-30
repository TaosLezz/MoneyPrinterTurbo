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
from app.providers.tts.registry import qualified_provider_id
from app.studio.classic import charges, consent_record, fonts
from app.studio.classic.catalogue import _material_ready, _tts_ready, translator
from app.studio.settings.links import settings_link

CONSENT_TEXT = "Dịch vụ này có thể tính phí trên tài khoản của bạn khi tạo video."


class ProblemOut(BaseModel):
    field: str
    message: str
    link: str = ""


class EstimateOut(BaseModel):
    amount: float | None = None
    currency: str | None = None
    sure: Literal["unknown", "quoted", "fixed"] = "unknown"
    text: str = "chưa biết giá"


QUOTE_SECONDS = 300  # the old page re-checks a price after five minutes too
QUOTED = frozenset({"clipcloud_image"})  # providers whose old page shows a live price before the charge


class ConsentOut(BaseModel):
    provider: str
    flag: str  # consent id: a VideoParams confirm field (kind "field") or a named consent (kind "named")
    kind: Literal["field", "named"] = "field"
    label: str
    sent: str
    cost: str  # what is bought or spent, in people words
    part: Literal["material", "voice", "music", "script"] = "material"
    signature: str = ""  # salted digest over the charge inputs; the browser returns it with the consent
    estimate: EstimateOut = Field(default_factory=EstimateOut)


def _estimate(quote: dict) -> EstimateOut:
    usd = quote.get("usd")
    if usd is None:
        return EstimateOut(**charges.unpriced_estimate())
    return EstimateOut(amount=float(usd), currency="USD", sure="quoted",
                       text=f"{float(usd):g} USD mỗi ảnh (báo giá có hạn {QUOTE_SECONDS // 60} phút)")


class NoticeOut(BaseModel):
    """A paid part the old page ran without a tick: shown, never blocking, no signature needed."""

    provider: str
    part: Literal["material", "voice", "music", "script"]
    label: str
    sent: str
    cost: str
    estimate: EstimateOut = Field(default_factory=EstimateOut)


class CheckOut(BaseModel):
    ok: bool
    problems: list[ProblemOut] = Field(default_factory=list)
    consents: list[ConsentOut] = Field(default_factory=list)
    notices: list[NoticeOut] = Field(default_factory=list)
    signature: str
    quotes: Literal["none"] = "none"


def charge_settings() -> dict:
    """The settings a charge is priced from: the same snapshot the old page used at submit time."""
    return config.snapshot_config_with_pending(config.app)


CLASSIC_ONLY_FIELDS = (
    "voice_mode", "voxcpm_reference_upload", "voxcpm_prompt_upload", "voxcpm_high_fidelity",
    "voxcpm_separate_prompt", "voxcpm_prompt_text",
)


def input_signature(params: TaskVideoRequest) -> str:
    """Hash of the exact inputs. A consent is valid only for this signature."""
    # voice_mode is folded into voice_name by apply_voice_mode, so it is left out: the signature then matches a
    # restored request that does not carry the field.
    dumped = params.model_dump(mode="json", warnings=False)
    # Classic-only fields are signed only when set (voice_mode is folded into voice_name), so a request
    # without them signs exactly as the public request does.
    dumped.pop("voice_mode", None)
    for key in CLASSIC_ONLY_FIELDS:
        if not dumped.get(key):
            dumped.pop(key, None)
    payload = json.dumps(dumped, sort_keys=True, default=str)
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


def _voxcpm_problems(params: TaskVideoRequest, t) -> list[ProblemOut]:
    """The old page's VoxCPM rules: a reference clip, and for high fidelity a prompt transcript (and a prompt clip
    when the separate prompt is on). Uploads are checked for type and size; nothing is sent by the check."""
    from app.studio import errors
    from app.studio.classic import voxcpm_inputs

    out: list[ProblemOut] = []
    if params.voxcpm_reference_upload:
        problem = _upload_problem(params.voxcpm_reference_upload, voxcpm_inputs.UPLOAD_PURPOSE,
                                  "voxcpm_reference_upload", t)
        if problem is None:
            try:
                voxcpm_inputs.upload_path(params.voxcpm_reference_upload)
            except errors.StudioError as exc:
                problem = ProblemOut(field="voxcpm_reference_upload", message=exc.message)
        if problem:
            out.append(problem)
    if params.voxcpm_high_fidelity:
        if not params.voxcpm_reference_upload:
            out.append(ProblemOut(field="voxcpm_reference_upload", message=t(
                "Upload a VoxCPM reference clip.", "Tải lên mẫu giọng VoxCPM.")))
        if params.voxcpm_separate_prompt and not params.voxcpm_prompt_upload:
            out.append(ProblemOut(field="voxcpm_prompt_upload", message=t(
                "Upload the prompt audio.", "Tải lên âm thanh mẫu.")))
        if not params.voxcpm_prompt_text.strip():
            out.append(ProblemOut(field="voxcpm_prompt_text", message=t(
                "Write or transcribe the prompt text.", "Viết hoặc phiên âm lời mẫu.")))
    return out


def apply_voice_mode(params: TaskVideoRequest) -> TaskVideoRequest:
    """A copy of the request with the voice of its mode: "none" and "upload" run without a TTS voice."""
    from app.services.voice import NO_VOICE_NAME

    mode = getattr(params, "voice_mode", "tts")
    if mode == "tts":
        return params
    out = params.model_copy(deep=True)
    out.voice_name = NO_VOICE_NAME
    if mode == "none":
        out.custom_audio_file = ""
    return out


def voice_known(voice_name: str) -> bool | None:
    """Is the voice id in the provider's voice list? True / False, or None when that list is not known here.

    Only a list that has been read is used (the bundled Edge list today): a provider whose directory was never
    fetched gives None, and the id is not refused on a guess.
    """
    from app.providers.tts.voices import parse_voice_name
    from app.studio.voices import providers

    name = str(voice_name or "").strip()
    if not name:
        return None
    spec = _tts_spec(qualified_provider_id(name) or "azure-tts-v1")  # unprefixed ids are Edge voices
    if spec is None:
        return None
    rows = [row for row in providers.cloud_rows() if row.engine == spec.label]
    if not rows:
        return None
    wanted = {name, parse_voice_name(name)}
    return any(row.id in wanted for row in rows)


def _tts_spec(provider_id: str):
    from app.providers.tts.registry import TTS_PROVIDER_REGISTRY

    return next((spec for spec in TTS_PROVIDER_REGISTRY if spec.provider_id == provider_id), None)


_quotes: dict[str, dict] = {}
_quotes_lock = threading.Lock()


def issue_quote(provider: str, facts: dict) -> tuple[str, float]:
    """Keep the facts of a live quote for ``QUOTE_SECONDS``. Returns (quote id, expiry as a unix time)."""
    import time
    import uuid

    quote_id = uuid.uuid4().hex
    expires = time.time() + QUOTE_SECONDS
    with _quotes_lock:
        for key in [k for k, v in _quotes.items() if v["expires"] < time.time()]:
            _quotes.pop(key, None)
        _quotes[quote_id] = {"provider": provider, "facts": dict(facts), "expires": expires}
    return quote_id, expires


def live_quote(quote_id: str | None, provider: str) -> dict | None:
    """The facts of a quote that is still valid for this provider, else None (expired or unknown)."""
    import time

    if not quote_id:
        return None
    with _quotes_lock:
        entry = _quotes.get(quote_id)
    if not entry or entry["provider"] != provider or entry["expires"] < time.time():
        return None
    return dict(entry["facts"])


def _clip_options(source: str) -> set[int]:
    """Every clip length the source offers on the old page, over all its models."""
    from app.studio.classic import sources

    out: set[int] = set()
    for options, _default in sources.clip_durations(source).values():
        out.update(int(value) for value in options)
    return out


def check(params: TaskVideoRequest, lang: str = "vi", quote_id: str | None = None) -> CheckOut:

    from app.services.voice import NO_VOICE_NAME

    params = apply_voice_mode(params)
    t = translator(lang)
    problems: list[ProblemOut] = []
    consents: list[ConsentOut] = []
    notices: list[NoticeOut] = []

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
    # Clip length: only the lengths the chosen source really has (the old page's "Clip Duration" options).
    if spec is not None and params.video_clip_duration not in _clip_options(source):
        problems.append(ProblemOut(field="video_clip_duration", message=t(
            "Choose a clip length from the list for this source.",
            "Chọn độ dài clip trong danh sách của nguồn này.")))
    for item in params.video_materials or []:
        value = getattr(item, "url", item)
        if value:
            problem = _upload_problem(str(value), "material", "video_materials", t)
            if problem:
                problems.append(problem)

    # Voice. A voice without a provider prefix belongs to the default (Edge) provider.

    provider_id = qualified_provider_id(params.voice_name) or "edge"
    voice_spec = _tts_spec(provider_id)
    if params.voice_name == NO_VOICE_NAME:
        if getattr(params, "voice_mode", "tts") == "upload" and not params.custom_audio_file:
            problems.append(ProblemOut(field="custom_audio_file", message=t(
                "Upload the voiceover file.", "Tải lên tệp giọng đọc.")))
    elif not (params.voice_name or "").strip():
        problems.append(ProblemOut(field="voice_name", message=t("Choose a voice.", "Chọn giọng đọc.")))
    elif voice_spec is not None:
        ready, missing = _tts_ready(voice_spec, t)
        if not ready:
            problems.append(ProblemOut(
                field="voice_name", message=missing,
                link=settings_link("voice", provider_id),
            ))
    if ((params.voice_name or "").strip() and params.voice_name != NO_VOICE_NAME
            and voice_known(params.voice_name) is False):
        problems.append(ProblemOut(field="voice_name", message=t(
            "This voice is not in the voice list. Choose another voice.",
            "Giọng này không có trong danh sách giọng. Chọn giọng khác.")))
    if qualified_provider_id(params.voice_name) == "voxcpm" and getattr(params, "voice_mode", "tts") == "tts":
        problems.extend(_voxcpm_problems(params, t))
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
    # Subtitles.
    if params.subtitle_enabled:
        from app.studio.classic.catalogue import _fonts

        font_ids = {font.value for font in _fonts(lang)}
        if params.font_name and font_ids and params.font_name not in font_ids:
            problems.append(ProblemOut(field="font_name", message=t(
                "Choose a font from the list.", "Chọn phông chữ có trong danh sách.")))
        elif params.font_name:
            text = str(params.video_script or params.video_subject or "")
            missing = fonts.missing_letters(params.font_name, text)
            if missing:
                better = next((font.label for font in _fonts(lang) if font.value == fonts.pick(text)), "")
                letters = " ".join(missing[:6])
                problems.append(ProblemOut(field="font_name", message=t(
                    f"This font cannot draw: {letters}. " + (f"Choose {better}." if better else "Choose another font."),
                    f"Phông này không có chữ: {letters}. " + (f"Chọn {better}." if better else "Chọn phông khác."))))

    # Every paid part of the run: one consent each, with its own signature over the charge inputs.
    snapshot = charge_settings()
    for charge in charges.paid_charges(params):
        raw = charge.raw(params, snapshot)
        quote = None
        if charge.provider in QUOTED and raw is not None:
            quote = live_quote(quote_id, charge.provider)
            if quote is None:
                problems.append(ProblemOut(
                    field="video_source", message=t(
                        "Check the price again: the quote is missing or has expired.",
                        "Xem giá lại: báo giá chưa có hoặc đã hết hạn."),
                ))
                continue
        if raw is None:
            problems.append(ProblemOut(
                field="video_source" if charge.part == "material" else (
                    "voice_name" if charge.part == "voice" else "bgm_type"),
                message=(t("This source is not available on this page yet.",
                           "Nguồn này chưa dùng được trên trang này.") if charge.provider == "loomloom"
                         else t("Missing key or settings", "Chưa có khóa API hoặc cấu hình cho dịch vụ này.")),
                link=settings_link("video" if charge.part == "material" else "voice", charge.provider)
                if charge.provider != "loomloom" else "",
            ))
            continue
        if not charges.needs_tick(charge):
            notices.append(NoticeOut(
                provider=charge.provider, part=charge.part, label=charge.label, sent=charge.sent,
                cost=charge.billed, estimate=EstimateOut(**charges.unpriced_estimate()),
            ))
            continue
        consents.append(ConsentOut(
            provider=charge.provider, flag=charge.field or charge.consent,
            kind="field" if charge.field else "named", label=charge.label,
            sent=charge.sent, cost=charge.billed, part=charge.part,
            signature=charge.signature(params, snapshot, quote) or "",
            estimate=_estimate(quote) if quote else EstimateOut(**charges.unpriced_estimate()),
        ))

    ok = not problems
    return CheckOut(ok=ok, problems=problems, consents=consents, notices=notices,
                    signature=input_signature(params))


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


# Consent signatures of runs already submitted. Kept in the studio storage (consent_record), so a restart does not
# make a bought run buyable again. A retry must be confirmed again: the old signature is spent.


def spent(signatures: list[str]) -> bool:
    return consent_record.is_spent(signatures)


def spend(signatures: list[str]) -> None:
    consent_record.mark_spent(signatures)


def release(signature: str, task_id: str) -> None:
    with _lock:
        if _active.get(signature) == task_id:
            _active.pop(signature, None)


def worker_charge_kwargs(params: TaskVideoRequest) -> dict:
    """The keywords ``submit_generation`` takes for each paid part, as ``webui/features/generation/submission.py`` passes them."""
    snapshot = charge_settings()
    kwargs: dict = {}
    for charge in charges.paid_charges(params):
        if charge.worker is None:
            continue
        kwargs[charge.worker] = charge.worker_value(params, snapshot)
    return kwargs
