"""Classic creation page: catalogue, admission check and generation (same rules as the old page)."""

import uuid

from typing import Literal

from fastapi import Path, Query
from pydantic import BaseModel, Field

from app.controllers.studio import new_router
from app.models.schema import VideoParams
from app.services import webui_task
from app.studio import errors
from app.studio import media as studio_media
from app.studio.classic import admission, charges, fonts, generation, narration
from app.studio.classic import restore as classic_restore
from app.studio.classic.catalogue import CatalogueOut, build_catalogue
from app.providers.tts.registry import qualified_provider_id
from app.studio.classic.models import ClassicVideoRequest
from app.services import llm

router = new_router("classic")


class ConsentIn(BaseModel):
    """A consent the person gave: its consent id and the signature the check returned for it."""

    id: str = Field(min_length=1, max_length=96, pattern=r"^[A-Za-z0-9_]+$")
    signature: str = Field(min_length=64, max_length=64, pattern=r"^[0-9a-f]+$")


class GenerateIn(BaseModel):
    params: ClassicVideoRequest
    signature: str = Field(min_length=64, max_length=64, pattern=r"^[0-9a-f]+$")
    quote_id: str | None = Field(default=None, min_length=32, max_length=32, pattern=r"^[0-9a-f]+$")
    # Transitional: a bare id is still accepted for the consents that existed before (confirm fields and the
    # useapi ones). Every other paid part needs a ConsentIn with the signature the check returned.
    consents: list[ConsentIn | str] = Field(default_factory=list, max_length=16)


class QuoteOut(BaseModel):
    """A live price, asked for only when the person presses "Xem giá". Valid for five minutes."""

    provider: str
    quote_id: str
    usd_per_image: float | None = None
    has_paid_balance: bool | None = None
    free_images_left: int | None = None
    expires_at: float  # unix time
    text: str


class GenerateOut(BaseModel):
    task_id: str
    rejoined: bool


@router.get("/catalogue", response_model=CatalogueOut)
def get_catalogue(lang: str = Query("vi", min_length=2, max_length=16, pattern=r"^[A-Za-z-]+$")) -> CatalogueOut:
    return build_catalogue(lang)


@router.post("/check", response_model=admission.CheckOut)
def check(params: ClassicVideoRequest, lang: str = Query("vi", min_length=2, max_length=16, pattern=r"^[A-Za-z-]+$"),
          quote_id: str | None = Query(None, min_length=32, max_length=32, pattern=r"^[0-9a-f]+$")):
    return admission.check(params, lang, quote_id=quote_id)


@router.post("/quote", response_model=QuoteOut)
def quote(params: ClassicVideoRequest) -> QuoteOut:
    """A free call to the provider's price list. Only for sources whose old page shows a live price."""
    from app.services import clipcloud

    if params.video_source not in admission.QUOTED:
        raise errors.StudioError(422, "quote_not_available", "Nguồn này chưa có báo giá trước khi tạo.",
                                 "Bỏ qua bước xem giá; giá sẽ được hiện khi có.")
    style = clipcloud.style_for(params.video_aspect)
    try:
        facts = clipcloud.quote_price(style, admission.charge_settings())
    except clipcloud.ClipCloudError as exc:
        raise errors.StudioError(502, "quote_failed", "Không lấy được giá từ dịch vụ.",
                                 "Kiểm tra khóa API rồi xem giá lại.") from exc
    keep = {"style": style, "usd": facts.get("usd_per_image"), "paid": facts.get("has_paid_balance"),
            "free": facts.get("free_images_left")}
    quote_id, expires = admission.issue_quote(params.video_source, keep)
    usd = keep["usd"]
    text = (f"{float(usd):g} USD mỗi ảnh" if usd is not None else "chưa biết giá")
    return QuoteOut(provider=params.video_source, quote_id=quote_id, usd_per_image=usd,
                    has_paid_balance=keep["paid"], free_images_left=keep["free"], expires_at=expires, text=text)


@router.get("/tasks/{task_id}/restore", response_model=classic_restore.RestoreOut)
def restore_task(task_id: str = Path(..., min_length=8, max_length=64)) -> classic_restore.RestoreOut:
    return classic_restore.restore(task_id)


@router.post("/generate", response_model=GenerateOut)
def generate(body: GenerateIn) -> GenerateOut:
    result = admission.check(body.params, quote_id=body.quote_id)
    if result.problems:
        first = result.problems[0]
        raise errors.StudioError(409, "not_ready", first.message, "Mở Cài đặt để hoàn tất cấu hình.")
    if body.signature != result.signature:
        raise errors.StudioError(
            402, "consent_required", "Thông số đã thay đổi. Hãy xác nhận lại trước khi tạo video.",
            "Kiểm tra lại rồi xác nhận.",
        )
    given: dict[str, str | None] = {}
    for item in body.consents:
        if isinstance(item, ConsentIn):
            given[item.id] = item.signature
        else:
            given.setdefault(item, None)
    for consent in result.consents:
        if consent.flag not in given:
            raise errors.StudioError(
                402, "consent_required", "Cần xác nhận chi phí của dịch vụ trước khi tạo video.",
                "Xác nhận chi phí rồi thử lại.",
            )
        sent = given[consent.flag]
        # Only the named useapi consents may travel as a bare id (the old REST contract). A confirm_* field
        # must carry the signature of the price the person saw, on this route.
        legacy = consent.kind == "named" and consent.flag in charges.LEGACY_CONSENTS
        if sent is None and not legacy:
            raise errors.StudioError(
                402, "consent_required", f"Thiếu xác nhận chi phí cho {consent.label}.",
                "Xác nhận lại chi phí trước khi tạo video.",
            )
        if sent is not None and sent != consent.signature:
            raise errors.StudioError(
                402, "consent_stale", f"Chi phí của {consent.label} đã thay đổi. Hãy xác nhận lại.",
                "Kiểm tra lại giá và xác nhận.",
            )
    task_id = str(uuid.uuid4())
    current, rejoined = admission.claim(result.signature, task_id)
    if rejoined:
        return GenerateOut(task_id=current, rejoined=True)
    paid = [consent.signature for consent in result.consents]
    if admission.spent(paid):
        admission.release(result.signature, task_id)
        raise errors.StudioError(
            402, "consent_required", "Lần chạy trước đã mua dịch vụ này. Hãy xác nhận chi phí lại để tạo lại.",
            "Xác nhận chi phí mới rồi thử lại.",
        )

    run = generation.StagedRun(task_id)
    done = False
    joined_id = task_id
    try:
        with run:
            params = admission.apply_voice_mode(body.params)
            if not params.font_name:
                text = str(params.video_script or params.video_subject or "")
                params.font_name = fonts.pick(text, str(params.video_language or "")) or VideoParams.model_fields["font_name"].default
            # confirm_* fields are excluded from JSON, so the tick travels as the consent itself: a valid
            # signature for that consent is the tick. The queue reads the field exactly as the old page set it.
            for consent in result.consents:
                if consent.kind == "field":
                    setattr(params, consent.flag, True)
            digests = generation.stage_uploads(run, task_id, params)
            voxcpm_kwargs = _stage_voxcpm(run, task_id, params)
            # The full narration the person already listened to (same script, voice, rate, provider settings) is
            # handed to the run, so the run does not buy the same voice a second time. Copied into this run's folder.
            voice_preview = narration.stage_for_task(
                task_id, params.video_script, params.voice_name, params.voice_rate, params.voice_volume,
            )
            if voice_preview:
                run.track("preview-audio", voice_preview["audio_file"])
            # Raw charge signatures go to the queue, which compares them again when the run starts.
            kwargs = admission.worker_charge_kwargs(params)
            submitted = webui_task.submit_generation(
                task_id=task_id, params=params, capture_logs=True, voice_preview=voice_preview,
                uploaded_audio_digests=digests or None, **voxcpm_kwargs, **kwargs,
            )
            if isinstance(submitted, str) and submitted != task_id:
                joined_id = submitted  # the queue already runs this request: drop our copies
            else:
                run.commit()
                admission.spend(paid)
                done = True
        if not done:
            return GenerateOut(task_id=joined_id, rejoined=True)
        return GenerateOut(task_id=task_id, rejoined=False)
    except errors.StudioError:
        raise
    except Exception as exc:  # the queue refused or a staged file failed: nothing is left registered
        raise errors.StudioError(
            500, "submit_failed", "Không thể đưa video vào hàng chờ.", "Thử lại sau ít phút.",
        ) from exc
    finally:
        if not done:
            admission.release(result.signature, task_id)


studio_media.register_root(narration.CACHE_ROOT, narration.cache_dir)


@router.post("/narration", response_model=narration.NarrationOut)
def start_narration(body: narration.NarrationIn) -> narration.NarrationOut:
    """Listen to the voice before the video: a short sample or the full script, as a background job."""
    return narration.start(body)


@router.get("/narration/{job_id}", response_model=narration.NarrationOut)
def get_narration(job_id: str = Path(..., min_length=8, max_length=64)) -> narration.NarrationOut:
    return narration.status(job_id)


@router.post("/narration/consents", response_model=list[narration.ConsentNeeded],
             operation_id="studio_classic_narration_consents")
def narration_consents(body: narration.NarrationIn) -> list[narration.ConsentNeeded]:
    """The paid consents of this preview with the signature each one must carry (reads only, nothing is started)."""
    return narration.consents_for(body)


@router.post("/narration/{job_id}/cancel", response_model=narration.NarrationOut)
def cancel_narration(job_id: str = Path(..., min_length=8, max_length=64)) -> narration.NarrationOut:
    return narration.cancel(job_id)


class DefaultPromptOut(BaseModel):
    system_prompt: str
    max_length: int


class ScriptPromptIn(BaseModel):
    """What the script prompt is built from. Nothing is saved: the preview only reads."""
    video_subject: str = Field(default="", max_length=2000)
    language: str = Field(default="", max_length=20)
    paragraph_number: int = Field(default=1, ge=1, le=10)
    video_script_prompt: str = Field(default="", max_length=llm.MAX_SCRIPT_PROMPT_LENGTH)
    custom_system_prompt: str = Field(default="", max_length=llm.MAX_SCRIPT_SYSTEM_PROMPT_LENGTH)


class ScriptPromptOut(BaseModel):
    prompt: str


@router.get("/script-prompt/default", response_model=DefaultPromptOut, operation_id="studio_classic_default_prompt")
def default_script_prompt() -> DefaultPromptOut:
    """The default system prompt of the script step (the text the old page's "Restore default" puts back)."""
    return DefaultPromptOut(
        system_prompt=llm.DEFAULT_SCRIPT_SYSTEM_PROMPT.strip(), max_length=llm.MAX_SCRIPT_SYSTEM_PROMPT_LENGTH,
    )


@router.post("/script-prompt/preview", response_model=ScriptPromptOut, operation_id="studio_classic_preview_prompt")
def preview_script_prompt(body: ScriptPromptIn) -> ScriptPromptOut:
    """The full prompt the script step sends to the language model (the old page's "Preview Final Prompt")."""
    try:
        prompt = llm.build_script_prompt(
            video_subject=body.video_subject, language=body.language, paragraph_number=body.paragraph_number,
            video_script_prompt=body.video_script_prompt, custom_system_prompt=body.custom_system_prompt,
        )
    except ValueError as exc:
        raise errors.StudioError(422, "prompt_too_long", "Nội dung prompt quá dài.",
                                 "Rút ngắn phần hướng dẫn rồi thử lại.") from exc
    return ScriptPromptOut(prompt=prompt)


class KeywordsIn(BaseModel):
    """The inputs of the old page's "Generate Video Keywords" (and the Aigei Chinese regenerate)."""
    video_subject: str = Field(default="", max_length=2000)
    video_script: str = Field(default="", max_length=20000)
    match_script_order: bool = False
    keyword_language: Literal["zh", "en"] = "en"


class KeywordsOut(BaseModel):
    terms: list[str]


@router.post("/keywords", response_model=KeywordsOut, operation_id="studio_classic_keywords")
def keywords(body: KeywordsIn) -> KeywordsOut:
    """Video keywords from the script, as the old page writes them (same call, same settings snapshot).

    A writing call of the language model: shown as a notice on the check, not a tick, like the script step.
    """
    from app.utils import utils

    if not utils.remove_pause_tags(body.video_script or "").strip():
        raise errors.StudioError(422, "keywords_need_script", "Cần có kịch bản để tạo từ khóa.",
                                 "Viết hoặc dán kịch bản trước.")
    try:
        terms = llm.generate_terms(
            body.video_subject, body.video_script, amount=8 if body.match_script_order else 5,
            match_script_order=body.match_script_order, app_config=admission.charge_settings(),
            keyword_language=body.keyword_language, split_commas=True,
        )
    except ValueError as exc:
        raise errors.StudioError(502, "keywords_failed", "Không tạo được từ khóa.",
                                 "Kiểm tra mô hình ngôn ngữ trong Cài đặt rồi thử lại.") from exc
    if not terms:
        raise errors.StudioError(502, "keywords_failed", "Không tạo được từ khóa.",
                                 "Kiểm tra mô hình ngôn ngữ trong Cài đặt rồi thử lại.")
    return KeywordsOut(terms=[str(t) for t in terms])


def _stage_voxcpm(run, task_id: str, params) -> dict:
    """VoxCPM audio for the run: normalised WAV copies in the run folder, handed over as bytes like the old page."""
    from app.studio.classic import voxcpm_inputs

    if qualified_provider_id(params.voice_name) != "voxcpm" or getattr(params, "voice_mode", "tts") != "tts":
        return {}
    reference = (voxcpm_inputs.stage_into_run(run, task_id, params.voxcpm_reference_upload, "reference")
                 if params.voxcpm_reference_upload else None)
    prompt = (voxcpm_inputs.stage_into_run(run, task_id, params.voxcpm_prompt_upload, "prompt")
              if params.voxcpm_high_fidelity and params.voxcpm_separate_prompt and params.voxcpm_prompt_upload
              else None)
    effective = voxcpm_inputs.effective_prompt(params.voxcpm_high_fidelity, params.voxcpm_separate_prompt,
                                               reference, prompt)
    return {
        "voxcpm_reference_audio": reference,
        "voxcpm_prompt_audio": effective,
        "voxcpm_prompt_text": params.voxcpm_prompt_text.strip() if effective is not None else "",
    }


class VoxcpmTranscriptIn(BaseModel):
    upload_id: str = Field(min_length=32, max_length=32, pattern=r"^[0-9a-f]{32}$")


class VoxcpmTranscriptOut(BaseModel):
    text: str


@router.post("/voxcpm/transcript", response_model=VoxcpmTranscriptOut, operation_id="studio_classic_voxcpm_transcript")
def voxcpm_transcript(body: VoxcpmTranscriptIn) -> VoxcpmTranscriptOut:
    """The prompt transcript of a VoxCPM audio sample, recognised on this machine (the old page's button)."""
    from app.studio.classic import voxcpm_inputs

    return VoxcpmTranscriptOut(text=voxcpm_inputs.transcribe(voxcpm_inputs.normalised_bytes(body.upload_id)))
