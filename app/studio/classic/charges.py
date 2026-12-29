"""Every paid part of the classic engine: who is paid, what is sent, and the signatures that bind a consent to it.

One entry per paid provider. ``consent_signature`` is what the browser receives and must return; it is a salted
HMAC over the charge inputs, so no raw key or raw worker signature leaves the server. ``worker`` names the
``submit_generation`` keyword that carries the raw charge signature (or settings object) to the queue, exactly as
``webui/features/generation/submission.py`` passes it; the worker compares it again when the run starts.

Free providers are listed explicitly too, so that a provider added to a registry without a decision fails the tests.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import dataclasses
from dataclasses import dataclass
from typing import Any, Callable, Mapping

from app.config import config
from app.models.schema import TaskVideoRequest
from app.studio.classic import consent_record
from app.services import (
    aigei, beatapi_video, codex_image, hiapi_video, hotapi_video, imagineart_video, infistar_video,
    jalapeno_video, martllm_video, material_billing, modelflare_video, pixelrouter_video, studiorouter_video, useapi, useapi_audio_billing, yir_video,
)

# Material sources that never bill. Everything else in MATERIAL_PROVIDER_REGISTRY is paid.
FREE_MATERIAL = frozenset({"pexels", "pixabay", "coverr", "local"})
# TTS providers that never bill (free service or self-hosted). Everything else in TTS_PROVIDER_REGISTRY is paid.
FREE_TTS = frozenset({"azure-tts-v1", "voxcpm", "chatterbox", "kokoro", "useapi-kling"})
# LLM providers that run on this machine. Scripts from any other provider are paid.
FREE_LLM = frozenset({"ollama", "rapid_mlx", "dory2_metal"})

PART_LABEL = {
    "material": "Video",
    "voice": "Giọng đọc",
    "music": "Nhạc nền",
    "script": "Kịch bản",
}

# Pre-existing consent ids that 05-H and the earlier tests already send. They keep working with the
# top-level input signature; every other consent needs its own signature.
LEGACY_CONSENTS = frozenset({"useapi_voice", "useapi_music"})

def _mac(*parts: Any) -> str:
    """Salted digest. The salt is kept in the studio storage (consent_record), so it survives a restart."""
    payload = json.dumps(parts, sort_keys=True, default=str).encode("utf-8")
    return hmac.new(consent_record.salt(), payload, hashlib.sha256).hexdigest()


def _snapshot() -> Mapping[str, Any]:
    return config.snapshot_config_with_pending(config.app)


def _prefixed(settings: Mapping[str, Any], *prefixes: str) -> dict[str, Any]:
    """Every setting whose name starts with one of the prefixes (secrets included, but only ever hashed)."""
    return {key: settings.get(key) for key in sorted(settings) if any(key.startswith(p) for p in prefixes)}


def _section_values(section: str, keys: tuple[str, ...]) -> list[Any]:
    values = getattr(config, section, None)
    values = values if isinstance(values, dict) else {}
    return [values.get(key) for key in keys]


@dataclass(frozen=True)
class Charge:
    """One paid part of a run. ``value`` returns the raw charge signature (or settings object) for the worker."""

    consent: str                       # consent id the browser returns
    part: str                          # material | voice | music | script
    provider: str                      # registry id
    label: str                         # people words
    sent: str                          # what leaves the machine
    billed: str                        # what is bought or spent
    value: Callable[[TaskVideoRequest, Mapping[str, Any]], Any] | None  # None: provider not ready (or no key)
    worker: str | None = None          # submit_generation keyword the worker compares
    field: str | None = None           # REST confirm_*_charge field that must also be true
    applies: Callable[[TaskVideoRequest], bool] = dataclasses.field(default=lambda _p: True)
    inputs: Callable[[TaskVideoRequest], Any] = dataclasses.field(default=lambda _p: None)

    def raw(self, params: TaskVideoRequest, settings: Mapping[str, Any]) -> Any:
        return self.value(params, settings) if self.value is not None else None

    def worker_value(self, params: TaskVideoRequest, settings: Mapping[str, Any]) -> Any:
        """Raw value for the queue (server-side only). Never sent to the browser."""
        return self.raw(params, settings)

    def signature(self, params: TaskVideoRequest, settings: Mapping[str, Any], quote: Any = None) -> str | None:
        """Consent signature: over the provider's charge value, the inputs that change the price and, when the
        provider is quoted, the quote's facts (price, balance, free images, style)."""
        raw = self.raw(params, settings)
        if raw is None:
            return None
        if hasattr(raw, "charge_signature"):
            raw = raw.charge_signature()
        return _mac(self.consent, self.provider, str(raw), self.inputs(params), quote)


# --- helpers for providers whose charge value is a module function ---------------------------------------

def _material_source(source: str, label: str, sent: str, billed: str, *, field_name: str | None = None,
                     applies: Callable[[TaskVideoRequest], bool] | None = None) -> Charge:
    def value(params, settings):
        try:
            return material_billing.charge_signature(source, settings)
        except Exception:
            return None
    return Charge(
        consent=f"charge_material_{source}", part="material", provider=source, label=label, sent=sent,
        billed=billed, value=value, worker="material_charge_signature", field=field_name,
        applies=applies or (lambda _p: True), inputs=_material_inputs,
    )


def _module_source(provider: str, label: str, sent: str, billed: str, worker: str, charge_fn,
                   *, field_name: str | None = None) -> Charge:
    def value(params, settings):
        try:
            return charge_fn(settings)
        except Exception:
            return None
    return Charge(
        consent=f"charge_material_{provider}", part="material", provider=provider, label=label, sent=sent,
        billed=billed, value=value, worker=worker, field=field_name, inputs=_material_inputs,
    )


def _material_inputs(params: TaskVideoRequest) -> dict[str, Any]:
    """The inputs that change how many paid clips a run buys, as the old page's charge scope counts them."""
    return {
        "source": params.video_source, "aspect": str(params.video_aspect), "clip": params.video_clip_duration,
        "count": params.video_count, "speed": str(params.video_clip_speed), "subject": params.video_subject,
        "script": params.video_script, "terms": str(params.video_terms), "voice": params.voice_name,
        "rate": params.voice_rate, "match": params.match_materials_to_script,
        "uploaded_audio": bool(params.custom_audio_file),
    }


def _with_settings(fn: Callable[[Mapping[str, Any]], Any]) -> Callable[[TaskVideoRequest, Mapping[str, Any]], Any]:
    """Wrap a settings-only function, swallowing its configuration errors into 'not ready' (None)."""
    def value(_params, settings):
        try:
            return fn(settings)
        except Exception:
            return None
    return value


def _useapi_image_paid(params: TaskVideoRequest) -> bool:
    return params.video_source == "useapi_image" and useapi.image_requires_confirmation(_snapshot())


def _aigei_value(settings):
    key = aigei.api_key(settings)
    return aigei.key_fingerprint(key) if key else None


def _jalapeno_value(params, settings):
    if not jalapeno_video.is_enabled(settings):
        return None
    return _mac("jalapeno", _prefixed(settings, "jalapeno"))


def _codex_value(params, settings):
    try:
        codex_image.capture_context(settings)
    except Exception:
        return None
    return _mac("codex_image", _prefixed(settings, "codex", "openai_chatgpt"))


def _openai_image_value(params, settings):
    return _mac("openai_image", _prefixed(settings, "openai_image", "openai_api", "image_"))


def _loomloom_value(params, settings):
    # LoomLoom bills per quote in its own flow, which this page does not run yet.
    return None


# --- the registry of paid material sources -------------------------------------------------------------

MATERIAL_CHARGES: dict[str, Charge] = {}


def _register(charge: Charge) -> None:
    MATERIAL_CHARGES[charge.provider] = charge


for _charge in (
    _module_source("aigei", "Aigei", "Từ khóa và lựa chọn video được gửi tới Aigei.",
                   "Mỗi clip tải về trừ tài khoản Aigei của bạn.", "aigei_charge_signature", _aigei_value,
                   field_name="confirm_aigei_charge"),
    _module_source("infistar", "Infistar", "Mô tả cảnh và thông số video được gửi tới Infistar.",
                   "Mỗi clip trừ số dư Infistar của bạn.", "infistar_charge_signature",
                   infistar_video.charge_signature),
    _module_source("modelflare", "Modelflare", "Mô tả cảnh và thông số video được gửi tới Modelflare.",
                   "Mỗi clip trừ số dư Modelflare của bạn.", "modelflare_charge_signature",
                   lambda s: modelflare_video.video_settings(s).charge_signature(),
                   field_name="confirm_modelflare_charge"),
    _module_source("yir", "Yir AI Video", "Mô tả cảnh và thông số video được gửi tới Yir.",
                   "Mỗi clip trừ số dư Yir của bạn.", "yir_charge_signature",
                   lambda s: yir_video.video_settings(s).charge_signature(), field_name="confirm_yir_charge"),
    _module_source("pixelrouter", "Pixel Router AI Video", "Mô tả cảnh và thông số video được gửi tới Pixel Router.",
                   "Mỗi clip trừ số dư Pixel Router của bạn.", "pixelrouter_charge_signature",
                   lambda s: pixelrouter_video.video_settings(s).charge_signature(),
                   field_name="confirm_pixelrouter_charge"),
    _module_source("martllm", "MartLLM AI Video", "Mô tả cảnh và thông số video được gửi tới MartLLM.",
                   "Mỗi clip trừ số dư MartLLM của bạn, có trần chi tiêu theo cài đặt.", "martllm_charge_signature",
                   lambda s: martllm_video.video_settings(s).charge_signature(), field_name="confirm_martllm_charge"),
    _module_source("imagineart", "ImagineArt AI Video", "Mô tả cảnh và thông số video được gửi tới ImagineArt.",
                   "Mỗi clip trừ số dư ImagineArt của bạn.", "imagineart_charge_signature",
                   lambda s: imagineart_video.video_settings(s).charge_signature(),
                   field_name="confirm_imagineart_charge"),
    _module_source("beatapi", "BeatAPI AI Video", "Mô tả cảnh và thông số video được gửi tới BeatAPI.",
                   "Mỗi clip trừ số dư BeatAPI của bạn.", "beatapi_charge_signature",
                   lambda s: beatapi_video.video_settings(s).charge_signature(), field_name="confirm_beatapi_charge"),
    _module_source("studiorouter", "Studio Router AI Video", "Mô tả cảnh và thông số video được gửi tới Studio Router.",
                   "Mỗi clip trừ số dư Studio Router của bạn.", "studiorouter_charge_signature",
                   lambda s: studiorouter_video.video_settings(s).charge_signature(),
                   field_name="confirm_studiorouter_charge"),
):
    _register(_charge)

_register(_material_source(
    "wavespeed", "WaveSpeed AI Video", "Mô tả cảnh và thông số video được gửi tới WaveSpeed.",
    "Mỗi clip trừ số dư WaveSpeed của bạn."))
_register(_material_source(
    "volcengine_seedance", "Volcengine Ark · Seedance", "Mô tả cảnh và thông số video được gửi tới Volcengine Ark.",
    "Mỗi clip trừ số dư Volcengine Ark của bạn."))
_register(_material_source(
    "ofox", "OfoxAI", "Mô tả cảnh và thông số video được gửi tới OfoxAI.",
    "Mỗi clip trừ số dư OfoxAI của bạn."))
_register(_material_source(
    "metaso_minimax", "Metaso · MiniMax H3", "Mô tả cảnh và thông số video được gửi tới Metaso.",
    "Mỗi clip trừ số dư Metaso của bạn."))
_register(_material_source(
    "muapi", "MuAPI", "Mô tả cảnh và thông số video được gửi tới MuAPI.", "Mỗi clip trừ số dư MuAPI của bạn."))
_register(_material_source(
    "useapi", "useapi.net AI Video", "Mô tả cảnh và thông số video được gửi tới useapi.net.",
    "Mỗi clip trừ credit trong tài khoản useapi.net của bạn."))
_register(_material_source(
    "loopling", "loopling", "Mô tả cảnh và thông số video được gửi tới loopling.",
    "Mỗi clip trừ số dư loopling của bạn.", field_name="confirm_loopling_charge"))
_register(_material_source(
    "clipcloud_image", "ClipCloud AI Images", "Từ khóa và thông số ảnh được gửi tới ClipCloud.",
    "Mỗi ảnh trừ số dư ClipCloud của bạn.", field_name="confirm_clipcloud_charge"))
_register(_material_source(
    "useapi_image", "useapi.net AI Image", "Từ khóa và thông số ảnh được gửi tới useapi.net.",
    "Ảnh này trừ credit trong tài khoản useapi.net của bạn.", applies=_useapi_image_paid))
_register(Charge(
    consent="charge_material_hiapi", part="material", provider="hiapi", label="HiAPI",
    sent="Mô tả cảnh và thông số video được gửi tới HiAPI.", billed="Mỗi clip trừ số dư HiAPI của bạn.",
    value=_with_settings(lambda s: hiapi_video.video_settings(s)), worker="hiapi_video_settings",
    field="confirm_hiapi_charge", inputs=_material_inputs,
))
_register(Charge(
    consent="charge_material_hotapi", part="material", provider="hotapi", label="HotAPI",
    sent="Mô tả cảnh và thông số video được gửi tới HotAPI.", billed="Mỗi clip trừ số dư HotAPI của bạn.",
    value=_with_settings(lambda s: hotapi_video.video_settings(s)), worker="hotapi_video_settings",
    field="confirm_hotapi_charge", inputs=_material_inputs,
))
_register(Charge(
    consent="charge_material_jalapeno", part="material", provider="jalapeno", label="Jalapeno Cloud",
    sent="Mô tả cảnh và thông số video được gửi tới Jalapeno Cloud.",
    billed="Mỗi clip trừ số dư Jalapeno Cloud của bạn; clip tối thiểu có độ dài riêng.",
    value=_with_settings(lambda s: _jalapeno_value(None, s)), inputs=_material_inputs,
))
_register(Charge(
    consent="charge_material_codex_image", part="material", provider="codex_image", label="OpenAI Codex Images",
    sent="Từ khóa và thông số ảnh được gửi tới tài khoản OpenAI Codex của bạn.",
    billed="Ảnh trừ hạn mức của tài khoản OpenAI Codex.", value=_with_settings(lambda s: _codex_value(None, s)),
    inputs=_material_inputs,
))
_register(Charge(
    consent="charge_material_openai_image", part="material", provider="openai_image",
    label="OpenAI-compatible Image API", sent="Từ khóa và thông số ảnh được gửi tới dịch vụ ảnh bạn đã cấu hình.",
    billed="Mỗi ảnh trừ số dư của khóa API bạn đã nhập.",
    value=_with_settings(lambda s: _openai_image_value(None, s)), inputs=_material_inputs,
))
_register(Charge(
    consent="charge_material_loomloom", part="material", provider="loomloom", label="Shengsuan Cloud",
    sent="Kịch bản và thông số video được gửi tới Shengsuan Cloud.",
    billed="Giá do báo giá riêng của dịch vụ này quyết định.",
    value=_with_settings(_loomloom_value), inputs=_material_inputs,
))

# --- voices and music -----------------------------------------------------------------------------------

def _tts_spec(provider_id: str):
    from app.providers.tts.registry import TTS_PROVIDER_REGISTRY

    return next((spec for spec in TTS_PROVIDER_REGISTRY if spec.provider_id == provider_id), None)


def _voice_value(provider_id: str):
    def value(params, settings):
        spec = _tts_spec(provider_id)
        if spec is None:
            return None
        keys = tuple(k for _s, k in (*spec.required_fields, *spec.credential_fields))
        sections = tuple(s for s, _k in (*spec.required_fields, *spec.credential_fields))
        values = [_section_values(s, (k,))[0] for s, k in zip(sections, keys)]
        return _mac("tts", provider_id, values, spec.credential_env and os.environ.get(spec.credential_env, ""))
    return value


def _voice_inputs(params: TaskVideoRequest) -> dict[str, Any]:
    return {"voice": params.voice_name, "rate": params.voice_rate, "script": params.video_script,
            "subject": params.video_subject, "terms": str(params.video_terms)}


def _useapi_voice_value(params, settings):
    return useapi_audio_billing.charge_signature(params, settings)


def _music_inputs(params: TaskVideoRequest) -> dict[str, Any]:
    return {"bgm": params.bgm_type, "volume": params.bgm_volume, "prompt": params.video_music_prompt,
            "sonilo_prompt": params.sonilo_bgm_prompt, "script": params.video_script,
            "subject": params.video_subject, "terms": str(params.video_terms)}


VOICE_CHARGES: dict[str, Charge] = {}
MUSIC_CHARGES: dict[str, Charge] = {}
PAID_TTS = frozenset({
    "azure-tts-v2", "siliconflow", "gemini-tts", "mimo-tts", "minimax-tts", "elevenlabs", "fish_audio",
    "aniwaffle", "useapi-vids", "useapi-minimax", "useapi-mureka",
})
for _pid in sorted(PAID_TTS):
    if _pid.startswith("useapi-"):
        VOICE_CHARGES[_pid] = Charge(
            consent="useapi_voice", part="voice", provider=_pid, label="Giọng đọc trên useapi.net",
            sent="Kịch bản được gửi tới useapi.net.",
            billed="Giọng này trừ credit trong tài khoản useapi.net của bạn.",
            value=_useapi_voice_value, worker="useapi_audio_charge_signature",
            applies=lambda p: useapi_audio_billing.voice_requires_confirmation(p.voice_name),
            inputs=_voice_inputs,
        )
    else:
        VOICE_CHARGES[_pid] = Charge(
            consent=f"charge_voice_{_pid.replace('-', '_')}", part="voice", provider=_pid,
            label=f"Giọng đọc {_pid}", sent="Kịch bản được gửi tới dịch vụ giọng đọc này.",
            billed="Mỗi lần tổng hợp giọng đọc trừ số dư của dịch vụ này.",
            value=_voice_value(_pid), applies=lambda p, _pid=_pid: _voice_provider(p.voice_name) == _pid,
            inputs=_voice_inputs,
        )

MUSIC_CHARGES["useapi"] = Charge(
    consent="useapi_music", part="music", provider="useapi", label="Nhạc nền trên useapi.net",
    sent="Mô tả nhạc và độ dài video được gửi tới useapi.net.",
    billed="Nhạc này trừ credit trong tài khoản useapi.net của bạn.",
    value=_useapi_voice_value, worker="useapi_audio_charge_signature",
    applies=lambda p: useapi_audio_billing.uses_music(p) and useapi_audio_billing.music_requires_confirmation(),
    inputs=_music_inputs,
)
MUSIC_CHARGES["elevenlabs"] = Charge(
    consent="charge_music_elevenlabs", part="music", provider="elevenlabs", label="Nhạc nền ElevenLabs",
    sent="Mô tả nhạc và độ dài video được gửi tới ElevenLabs.", billed="Mỗi bản nhạc trừ số dư ElevenLabs của bạn.",
    value=_voice_value("elevenlabs"), applies=lambda p: p.bgm_type == "elevenlabs", inputs=_music_inputs,
)
MUSIC_CHARGES["sonilo"] = Charge(
    consent="charge_music_sonilo", part="music", provider="sonilo", label="Nhạc nền Sonilo",
    sent="Mô tả nhạc và độ dài video được gửi tới Sonilo.", billed="Mỗi bản nhạc trừ số dư Sonilo của bạn.",
    value=lambda p, s: _mac("sonilo", str(s.get("sonilo_api_key") or os.environ.get("SONILO_API_KEY", ""))),
    applies=lambda p: p.bgm_type == "sonilo", inputs=_music_inputs,
)


def _voice_provider(voice_name: str) -> str:
    from app.providers.tts.registry import qualified_provider_id

    return qualified_provider_id(voice_name) or "edge"


# --- script (LLM) ---------------------------------------------------------------------------------------------

def _llm_provider_id(settings: Mapping[str, Any]) -> str:
    from app.models.llm_provider import DEFAULT_LLM_PROVIDER_ID

    return str(settings.get("llm_provider", DEFAULT_LLM_PROVIDER_ID) or DEFAULT_LLM_PROVIDER_ID).strip()


def _script_value(params, settings):
    provider = _llm_provider_id(settings)
    return _mac("llm", provider, _prefixed(settings, "llm_", provider.replace("-", "_") + "_"))


SCRIPT_CHARGE = Charge(
    consent="charge_script_llm", part="script", provider="llm", label="Viết kịch bản bằng AI",
    sent="Chủ đề và yêu cầu kịch bản được gửi tới dịch vụ AI bạn đã chọn.",
    billed="Mỗi lần viết kịch bản trừ số dư của dịch vụ AI đó.",
    value=lambda p, s: _script_value(p, s) if _llm_provider_id(s) not in FREE_LLM else None,
    applies=lambda p: not (p.video_script or "").strip() and bool((p.video_subject or "").strip()),
    inputs=lambda p: {"subject": p.video_subject, "script_prompt": p.video_script_prompt},
)


def needs_tick(charge: Charge) -> bool:
    """A tick is required only where the old page required one: a confirm_* field or a named useapi consent.

    Every other paid part (the writing LLM, paid voices, paid music without a tick) is a notice on the check.
    """
    return charge.field is not None or charge.consent in LEGACY_CONSENTS


# --- the lookups used by admission and generation -------------------------------------------------------

def paid_charges(params: TaskVideoRequest) -> list[Charge]:
    """Every charge that applies to these inputs, in the order the page shows them."""
    charges: list[Charge] = []
    source = params.video_source or "pexels"
    if source in MATERIAL_CHARGES and MATERIAL_CHARGES[source].applies(params):
        charges.append(MATERIAL_CHARGES[source])
    voice = _voice_provider(params.voice_name or "")
    if voice in VOICE_CHARGES and params.voice_name and VOICE_CHARGES[voice].applies(params):
        charges.append(VOICE_CHARGES[voice])
    bgm = params.bgm_type or ""
    if bgm in MUSIC_CHARGES and MUSIC_CHARGES[bgm].applies(params):
        charges.append(MUSIC_CHARGES[bgm])
    if SCRIPT_CHARGE.applies(params) and _llm_provider_id(_snapshot()) not in FREE_LLM:
        charges.append(SCRIPT_CHARGE)
    return charges


def classified_providers() -> dict[str, set[str]]:
    """Registry ids grouped by decision. The tests use it to fail on any unclassified provider."""
    from app.providers.material.registry import MATERIAL_PROVIDER_REGISTRY
    from app.providers.tts.registry import TTS_PROVIDER_REGISTRY

    material = {spec.provider_id for spec in MATERIAL_PROVIDER_REGISTRY}
    tts = {spec.provider_id for spec in TTS_PROVIDER_REGISTRY}
    return {
        "material_paid": material - FREE_MATERIAL,
        "material_free": material & FREE_MATERIAL,
        "tts_paid": tts - FREE_TTS,
        "tts_free": tts & FREE_TTS,
    }


def unpriced_estimate() -> dict[str, Any]:
    """No provider in this build gives a price offline: the page says so instead of inventing one."""
    return {"amount": None, "currency": None, "sure": "unknown", "text": "chưa biết giá"}


__all__ = [
    "Charge", "FREE_LLM", "FREE_MATERIAL", "FREE_TTS", "LEGACY_CONSENTS", "MATERIAL_CHARGES", "MUSIC_CHARGES",
    "PAID_TTS", "PART_LABEL", "SCRIPT_CHARGE", "VOICE_CHARGES", "classified_providers", "needs_tick", "paid_charges",
    "unpriced_estimate",
]
