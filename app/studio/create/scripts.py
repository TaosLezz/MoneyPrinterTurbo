"""Script writing with the configured LLM, the options of the old Script panel, and readiness.

The LLM calls are the same functions the old panel calls (``app.services.llm``). The language list
lives in ``app/studio/create/languages.py`` and is shared with ``webui/Main.py``.
"""

from __future__ import annotations

from typing import Any

from app.models.llm_provider import get_llm_provider
from app.studio.create.languages import SUPPORT_LOCALES
from app.studio.create.models import (
    GenerateIn,
    GenerateOut,
    Readiness,
    ScriptOptions,
)
from app.studio.errors import StudioError
from app.studio.redact import redact

# "" is "Tự nhận diện" (auto detect); the rest is the shared list in languages.py.
LANGUAGES = ["", *SUPPORT_LOCALES]
KEYWORDS_DEFAULT = 5
KEYWORDS_MATCHED = 8


def snapshot() -> dict[str, Any]:
    """Settings as the old panel reads them: saved values plus changes not yet written to disk."""
    from app.config import config

    return config.snapshot_config_with_pending(config.app)


def writer_readiness(values: dict[str, Any]) -> Readiness:
    provider_id = str(values.get("llm_provider", "") or "").strip().lower()
    spec = get_llm_provider(provider_id)
    if spec is None:
        return Readiness(ready=False, reason="Chưa chọn nhà cung cấp viết kịch bản.",
                         hint="Mở Cài đặt › Mô hình viết kịch bản và chọn một nhà cung cấp.")
    if spec.requires_api_key and not str(values.get(spec.config_key("api_key"), "") or "").strip():
        return Readiness(ready=False, reason=f"Chưa có khóa API cho {spec.default_label}.",
                         hint="Mở Cài đặt › Mô hình viết kịch bản và nhập khóa API.")
    return Readiness(ready=True)


def script_backend(values: dict[str, Any]) -> str:
    backend = str(values.get("script_generation_backend", "local") or "local").strip()
    return backend if backend in {"local", "loomloom"} else "local"


def options() -> ScriptOptions:
    from app.services import llm

    values = snapshot()
    return ScriptOptions(
        writer=writer_readiness(values),
        backend=script_backend(values),  # type: ignore[arg-type]
        languages=LANGUAGES,
        paragraphs={"min": llm.MIN_SCRIPT_PARAGRAPH_NUMBER, "max": llm.MAX_SCRIPT_PARAGRAPH_NUMBER, "default": 1},
        prompt_limit=llm.MAX_SCRIPT_PROMPT_LENGTH,
        system_prompt_limit=llm.MAX_SCRIPT_SYSTEM_PROMPT_LENGTH,
        default_system_prompt=llm.DEFAULT_SCRIPT_SYSTEM_PROMPT,
        keyword_amount={"default": KEYWORDS_DEFAULT, "matched": KEYWORDS_MATCHED},
    )


def generate(body: GenerateIn) -> GenerateOut:
    """Script first, then keywords for it. A failed keyword step keeps the script (old panel rule)."""
    from app.services import llm

    values = snapshot()
    ready = writer_readiness(values)
    if not ready.ready:
        raise StudioError(424, "llm_not_ready", ready.reason, ready.hint)
    subject = " ".join(body.subject.split())
    try:
        script = llm.generate_script(
            video_subject=subject,
            language=body.language,
            paragraph_number=body.paragraphs,
            video_script_prompt=body.style_prompt,
            custom_system_prompt=body.system_prompt,
            app_config=values,
        )
    except ValueError as exc:  # the service's own length and format limits
        raise StudioError(422, "invalid_request", redact(str(exc)), "Kiểm tra lại các ô nhập.") from exc
    if not script:
        raise StudioError(502, "script_failed", "Chưa viết được kịch bản.",
                          "Kiểm tra khóa API và mô hình trong Cài đặt, rồi thử lại.")
    matched = body.match_keywords_to_script
    try:
        terms = llm.generate_terms(
            subject, script, amount=KEYWORDS_MATCHED if matched else KEYWORDS_DEFAULT,
            match_script_order=matched, app_config=values, split_commas=True,
        )
    except ValueError:
        terms = []  # the script is kept; the warning below says keywords are missing
    warnings = [] if terms else ["Chưa tạo được từ khóa. Kịch bản vẫn được giữ lại."]
    return GenerateOut(script=script, keywords=[str(t) for t in terms], warnings=warnings)
