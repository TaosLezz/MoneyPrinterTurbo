"""Cloud TTS providers as voices: readiness from local settings, adjustable ranges from the engine code.

Nothing here calls a provider. Readiness only checks that a key or endpoint is present in the
local configuration (or the environment variable the engine itself reads). Remote voice
directories are fetched only by ``refresh`` (POST /voices/refresh), and the last complete list
is kept in memory together with the time it was read. Language, gender and style come only
from what the provider returns or from the bundled Edge list; nothing is guessed.
"""

from __future__ import annotations

import os
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.providers.tts.registry import TTS_PROVIDER_REGISTRY, TTSProviderSpec
from app.studio.voices.labels import (
    friendly_edge_name, gender_code, language_names, region_names, split_locale,
)
from app.studio.voices.models import VoiceOut, VoiceParam
from app.studio.settings.links import settings_link

MISSING_KEY_REASON = "Chưa nhập khóa hoặc địa chỉ cho dịch vụ này."
MISSING_KEY_ACTION = "Mở Cài đặt › Giọng nói để nhập khóa hoặc địa chỉ."
EDGE_LIST = Path(__file__).resolve().parents[3] / "docs" / "voice-list.txt"


@dataclass(frozen=True)
class Adjust:
    """Ranges the provider code really accepts (clamped or rejected outside them)."""

    rate: tuple[float, float] | None = None
    volume: tuple[float, float] | None = None


# Values read from the provider modules (speed/vol/pitch clamps and documented limits).
ADJUST: dict[str, Adjust] = {
    "azure-tts-v1": Adjust(rate=(0.25, 4.0)),
    "azure-tts-v2": Adjust(rate=(0.25, 4.0)),
    # Pitch and emotion are not offered: the engines (services/voice.tts) take rate and volume only.
    "minimax-tts": Adjust(rate=(0.5, 2.0), volume=(0.0, 10.0)),
    "fish_audio": Adjust(rate=(0.5, 2.0)),
    "chatterbox": Adjust(rate=(0.25, 4.0)),
    "kokoro": Adjust(rate=(0.25, 4.0)),
    "elevenlabs": Adjust(rate=(0.7, 1.2)),
    "useapi-kling": Adjust(),
}


def _settings_section(section: str) -> dict:
    from app.config import config

    value = getattr(config, section, None)
    return value if isinstance(value, dict) or hasattr(value, "get") else {}


def _credential(spec: TTSProviderSpec) -> str:
    """The first configured credential, read the way the engine reads it. Never returned to clients."""
    for section, field_name in spec.credential_fields:
        value = _settings_section(section).get(field_name)
        if isinstance(value, str) and value.strip():
            return value.strip()
    if spec.credential_env:
        return os.environ.get(spec.credential_env, "").strip()
    return ""


def _configured(spec: TTSProviderSpec) -> bool:
    for section, field_name in spec.required_fields:
        value = _settings_section(section).get(field_name)
        if not (isinstance(value, str) and value.strip()):
            return False
    if spec.credential_fields or spec.credential_env:
        return bool(_credential(spec))
    return True


def _state(spec: TTSProviderSpec) -> tuple[str, str, str]:
    if _configured(spec):
        return "ready", "", ""
    return "missing_key", MISSING_KEY_REASON, MISSING_KEY_ACTION


def credential_digest(spec: TTSProviderSpec) -> str:
    """Short digest of the account, used only inside preview fingerprints. Never shown."""
    import hashlib

    return hashlib.sha256(_credential(spec).encode("utf-8")).hexdigest()[:16]


def _adjustable(provider_id: str) -> list[VoiceParam]:
    adjust = ADJUST.get(provider_id, Adjust())
    rows: list[VoiceParam] = []
    if adjust.rate:
        rows.append(VoiceParam(key="rate", label="Tốc độ", min=adjust.rate[0], max=adjust.rate[1], default=1.0))
    if adjust.volume:
        rows.append(VoiceParam(key="volume", label="Âm lượng", min=adjust.volume[0], max=adjust.volume[1], default=1.0))
    return rows


def _edge_bundled() -> list[dict[str, Any]]:
    """Edge voices shipped in docs/voice-list.txt: name (locale is part of it) and gender."""
    rows: list[dict[str, Any]] = []
    try:
        text = EDGE_LIST.read_text("utf-8")
    except OSError:
        return rows
    current: dict[str, str] = {}
    for line in text.splitlines():
        if ":" not in line:
            continue
        key, _, value = line.partition(":")
        current[key.strip()] = value.strip()
        if key.strip() == "Gender":
            rows.append({"id": current.get("Name", ""), "gender": current.get("Gender") or None})
            current = {}
    return [row for row in rows if row["id"]]


# --- loaders: each one is a network call, only ever reached through refresh() -----------------

def _loaders() -> dict[str, Callable[[str], list[Any]]]:
    def edge(_: str) -> list[Any]:
        from app.providers.tts import azure
        return list(azure.get_edge_voices())

    def v2(_: str) -> list[Any]:
        from app.providers.tts import azure
        return list(azure.get_azure_v2_voices())

    def siliconflow(_: str) -> list[Any]:
        from app.providers.tts import siliconflow
        return list(siliconflow.get_siliconflow_voices())

    def gemini(_: str) -> list[Any]:
        from app.providers.tts import gemini
        return list(gemini.get_gemini_voices())

    def mimo(_: str) -> list[Any]:
        from app.providers.tts import mimo
        return list(mimo.get_mimo_voices())

    def minimax(key: str) -> list[Any]:
        from app.providers.tts import minimax
        return list(minimax.get_minimax_voice_catalog(api_key=key, endpoint=minimax.get_minimax_tts_endpoint(), voice_type="all"))

    def elevenlabs(key: str) -> list[Any]:
        from app.providers.tts import elevenlabs
        return list(elevenlabs.get_elevenlabs_voices(key) or [])

    def fish(_: str) -> list[Any]:
        from app.providers.tts import fish_audio
        return list(fish_audio.get_fish_audio_voices())

    def voxcpm(_: str) -> list[Any]:
        from app.providers.tts import voxcpm
        return list(voxcpm.get_voxcpm_voices())

    def aniwaffle(key: str) -> list[Any]:
        from app.providers.tts import aniwaffle
        return list(aniwaffle.get_aniwaffle_voices(key) or [])

    def kling(key: str) -> list[Any]:
        from app.providers.tts import useapi
        return list(useapi.get_kling_voice_catalog(key) or [])

    def useapi_minimax(key: str) -> list[Any]:
        from app.providers.tts import useapi
        return list(useapi.get_minimax_voice_catalog(key) or [])

    def mureka(key: str) -> list[Any]:
        from app.providers.tts import useapi
        return list(useapi.get_mureka_voice_catalog(key) or [])

    def vids(_: str) -> list[Any]:
        from app.providers.tts import useapi
        return list(useapi.get_vids_voices())

    def chatterbox(_: str) -> list[Any]:
        from app.providers.tts import self_hosted
        return list(self_hosted.get_chatterbox_voices())

    def kokoro(_: str) -> list[Any]:
        from app.providers.tts import self_hosted
        return list(self_hosted.get_kokoro_voices(fallback=False) or [])

    return {
        "azure-tts-v1": edge, "azure-tts-v2": v2, "siliconflow": siliconflow, "gemini-tts": gemini,
        "mimo-tts": mimo, "minimax-tts": minimax, "elevenlabs": elevenlabs, "fish_audio": fish,
        "voxcpm": voxcpm, "aniwaffle": aniwaffle, "useapi-kling": kling,
        "useapi-minimax": useapi_minimax, "useapi-mureka": mureka, "useapi-vids": vids,
        "chatterbox": chatterbox, "kokoro": kokoro,
    }


@dataclass
class _Cache:
    lock: threading.Lock = field(default_factory=threading.Lock)
    generation: int = 0
    entries: dict[str, tuple[float, list[dict[str, Any]]]] = field(default_factory=dict)
    merged: tuple[Any, list[VoiceOut]] | None = None


_CACHE = _Cache()


def _to_row(spec: TTSProviderSpec, item: Any) -> VoiceOut | None:
    if isinstance(item, dict):
        raw_id = str(item.get("voice_id") or item.get("id") or item.get("speaker_id") or "").strip()
        name = str(item.get("voice_name") or item.get("name") or raw_id)
        gender = item.get("gender") or None
        language = item.get("language") or item.get("locale") or None
        style = [str(s) for s in item.get("emotions", []) if isinstance(s, str)] if spec.provider_id == "useapi-kling" else []
    else:
        raw_id = str(item).strip()
        name = raw_id
        gender = None
        language = None
        style = []
    if not raw_id:
        return None
    if spec.voice_prefix and ":" not in raw_id:
        voice_id = f"{spec.voice_prefix}:{raw_id}"
    else:
        voice_id = raw_id
    if spec.provider_id == "azure-tts-v1" and "-" in raw_id:
        language = raw_id.split("-", 2)[0] + "-" + raw_id.split("-", 2)[1]
        name = friendly_edge_name(raw_id)
    lang_code, region_code = split_locale(language)
    lang_vi, lang_en = language_names(lang_code)
    reg_vi, reg_en = region_names(region_code)
    state, reason, action = _state(spec)
    return VoiceOut(
        id=voice_id, name=name, provider=spec.label, engine=spec.label, language=language,
        region=region_code, language_name=lang_vi, language_name_en=lang_en,
        region_name=reg_vi, region_name_en=reg_en,
        gender=gender_code(gender), style=style, kind="tts", source="api", state=state, reason=reason,
        action=action or "", adjustable=_adjustable(spec.provider_id),
    )


def refresh(provider_id: str) -> dict[str, Any]:
    """Fetch one remote directory now. Keeps the previous complete list when the call fails."""
    spec = next((s for s in TTS_PROVIDER_REGISTRY if s.provider_id == provider_id), None)
    if spec is None:
        raise KeyError(provider_id)
    loader = _loaders()[provider_id]
    with _CACHE.lock:
        previous = _CACHE.entries.get(provider_id)
    try:
        items = [dict(i) if isinstance(i, dict) else i for i in loader(_credential(spec))]
    except Exception as exc:  # noqa: BLE001 - a failed fetch must not drop the last good list
        return {"provider": provider_id, "ok": False, "count": len(previous[1]) if previous else 0,
                "refreshed_at": _iso(previous[0]) if previous else None,
                "error": type(exc).__name__}
    now = time.time()
    with _CACHE.lock:
        _CACHE.entries[provider_id] = (now, [{"raw": i} for i in items])
        _CACHE.generation += 1
        _CACHE.merged = None
    return {"provider": provider_id, "ok": True, "count": len(items), "refreshed_at": _iso(now), "error": None}


def _iso(stamp: float | None) -> str | None:
    if stamp is None:
        return None
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(stamp))


def _bundled_rows() -> list[VoiceOut]:
    spec = next(s for s in TTS_PROVIDER_REGISTRY if s.provider_id == "azure-tts-v1")
    rows = []
    for item in _edge_bundled():
        row = _to_row(spec, item)
        if row is not None:
            rows.append(row)
    return rows


def cloud_rows() -> list[VoiceOut]:
    """Every cloud provider's voices: bundled lists plus the last refreshed directory."""
    settings_key = tuple(_state(s)[0] for s in TTS_PROVIDER_REGISTRY)
    with _CACHE.lock:
        generation = _CACHE.generation
        merged = _CACHE.merged
    if merged is not None and merged[0] == (generation, settings_key):
        return merged[1]
    rows: list[VoiceOut] = []
    for spec in TTS_PROVIDER_REGISTRY:
        if spec.provider_id == "azure-tts-v1":
            rows.extend(_bundled_rows())
            continue
        with _CACHE.lock:
            entry = _CACHE.entries.get(spec.provider_id)
        for wrapped in (entry[1] if entry else []):
            row = _to_row(spec, wrapped["raw"])
            if row is not None:
                rows.append(row)
    with _CACHE.lock:
        _CACHE.merged = ((generation, settings_key), rows)
    return rows


def provider_status() -> list[dict[str, Any]]:
    """One line per provider: readiness, link to settings and when its list was read."""
    out = []
    for spec in TTS_PROVIDER_REGISTRY:
        state, reason, action = _state(spec)
        with _CACHE.lock:
            entry = _CACHE.entries.get(spec.provider_id)
        out.append({
            "provider": spec.provider_id, "label": spec.label, "group": spec.group,
            "state": state, "reason": reason, "action": action,
            "settings_link": settings_link("tts", spec.provider_id),
            "refreshable": spec.provider_id in _loaders(),
            "refreshed_at": _iso(entry[0]) if entry else None,
        })
    return out


def reset_cache() -> None:
    """For tests."""
    with _CACHE.lock:
        _CACHE.entries.clear()
        _CACHE.merged = None
        _CACHE.generation += 1


def latest_refresh() -> str | None:
    """When the most recent remote directory was read (for the list's `refreshed_at`)."""
    with _CACHE.lock:
        stamps = [stamp for stamp, _ in _CACHE.entries.values()]
    return _iso(max(stamps)) if stamps else None


def spec_for_voice(voice: VoiceOut) -> TTSProviderSpec | None:
    return next((s for s in TTS_PROVIDER_REGISTRY if s.label == voice.provider), None)
