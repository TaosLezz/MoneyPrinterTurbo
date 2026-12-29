"""Narration preview of the classic page: a short or full voice-over made the way the video run makes it.

Streamlit-free. The preview runs as a durable background job (``app.studio.background``) so that it survives a
reload and can be cancelled. The audio is cached by a fingerprint of the exact text, voice, rate, volume and the
non-secret provider settings; a secret only enters the fingerprint as a SHA-256 digest.

Loudness: the video run calls the TTS without the volume and multiplies the voice clip by ``voice_volume`` when it
composes the video (``app/services/video.py``). The preview does the same, so what the person hears here is what
the video will carry.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import sys
import uuid
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.config import config
from app.paths import storage_root
from app.providers.tts.registry import TTS_PROVIDER_REGISTRY, qualified_provider_id
from app.studio import background, errors
from app.studio import media as studio_media

ENGINE = "narration"
CACHE_ROOT = "classic-narration"  # media root that serves the cached audio
RENDER_VERSION = 1  # bump when the audio the worker writes for the same inputs changes
SAMPLE_MAX_CHARS = 240
_SENTENCE_END = re.compile(r"(?<=[.!?…])\s+")
_RUN_ID = re.compile(r"^[0-9]{8}-[0-9]{6}-[0-9a-f]{8}$")
ACTIVE_STATES = frozenset({"queued", "running"})
PAID_FLAG_PREFIX = "useapi"  # named consents the admission check also uses (useapi.net voices)

NarrationState = Literal["queued", "running", "done", "failed", "cancelled", "interrupted"]


class NarrationIn(BaseModel):
    text: str = Field(default="", max_length=20000)
    sample: bool = True  # True: the first sentences only; False: the full text (the video's script)
    voice_name: str = Field(min_length=1, max_length=200)
    voice_rate: float = Field(default=1.0, ge=0.5, le=2.0)
    voice_volume: float = Field(default=1.0, ge=0.0, le=3.0)
    consents: list[NarrationConsentIn] = Field(default_factory=list, max_length=8)


class NarrationConsentIn(BaseModel):
    """A paid consent the person gave: its id and the signature the consent check returned for it (same shape as /generate)."""
    id: str = Field(min_length=1, max_length=96, pattern=r"^[A-Za-z0-9_]+$")
    signature: str = Field(min_length=64, max_length=64, pattern=r"^[0-9a-f]+$")


class NarrationOut(BaseModel):
    id: str = ""  # job id; empty when the audio came from the cache at once
    fingerprint: str
    state: NarrationState
    sample: bool
    cached: bool = False
    media_url: str = ""
    duration: float | None = None
    cancelable: bool = False
    error: str = ""
    hint: str = ""


class ConsentNeeded(BaseModel):
    flag: str
    label: str
    cost: str
    # Signature over the exact inputs of this preview (text, voice, rate, volume, provider): a consent is valid for it only.
    signature: str = ""


def sample_text(text: str) -> str:
    """The first sentences of the text, at most SAMPLE_MAX_CHARS. Never more than the video would say."""
    flat = " ".join(str(text or "").split())
    if not flat:
        return ""
    parts = _SENTENCE_END.split(flat)
    out = ""
    for part in parts:
        candidate = f"{out} {part}".strip() if out else part
        if len(candidate) > SAMPLE_MAX_CHARS:
            break
        out = candidate
    if not out:  # one long sentence: cut at a word boundary
        cut = flat[:SAMPLE_MAX_CHARS]
        out = cut.rsplit(" ", 1)[0] if " " in cut else cut
    return out


def _digest(value: str) -> str:
    return hashlib.sha256(str(value or "").encode("utf-8")).hexdigest()


def provider_signature(voice_name: str) -> dict[str, Any]:
    """Non-secret settings that change the audio of this voice. Credentials appear only as digests."""
    provider_id = qualified_provider_id(voice_name) or "edge"
    spec = next((item for item in TTS_PROVIDER_REGISTRY if item.provider_id == provider_id), None)
    if spec is None:
        return {"provider": provider_id}
    signature: dict[str, Any] = {"provider": provider_id}
    for section, key in (*spec.required_fields, *spec.credential_fields):
        values = getattr(config, section, None)
        raw = values.get(key) if isinstance(values, dict) else None
        signature[f"{section}.{key}"] = _digest(str(raw or ""))  # digests only: URLs may carry credentials too
    if spec.credential_env:
        signature["env"] = _digest(os.environ.get(spec.credential_env, ""))
    return signature


def fingerprint(*, text: str, voice_name: str, voice_rate: float, voice_volume: float) -> str:
    payload = {
        "version": RENDER_VERSION,
        "text": text,
        "voice_name": voice_name,
        "voice_rate": float(voice_rate),
        "voice_volume": float(voice_volume),
        "provider": provider_signature(voice_name),
    }
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def cache_dir() -> Path:
    folder = Path(storage_root()) / CACHE_ROOT
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _cache_paths(fp: str) -> tuple[Path, Path]:
    return cache_dir() / f"{fp}.mp3", cache_dir() / f"{fp}.json"


def cached(fp: str) -> dict[str, Any] | None:
    """The cached audio and its duration, when both files of this fingerprint exist."""
    audio, meta = _cache_paths(fp)
    if not (audio.is_file() and meta.is_file()):
        return None
    try:
        data = json.loads(meta.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    duration = data.get("duration")
    return {"duration": float(duration) if isinstance(duration, (int, float)) and duration > 0 else None,
            "media_url": studio_media.media_url(CACHE_ROOT, audio.name)}


def _read_meta(fp: str) -> dict[str, Any] | None:
    audio, meta = _cache_paths(fp)
    if not (audio.is_file() and meta.is_file()):
        return None
    try:
        return json.loads(meta.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def sub_maker_from_cues(cues: list[dict[str, Any]]):
    """Rebuild the subtitle timing the video run reads (edge_tts SubMaker cues)."""
    from datetime import timedelta

    from edge_tts import SubMaker
    from edge_tts.submaker import Subtitle

    from app.providers.tts.audio import ensure_legacy_submaker_fields

    sub_maker = ensure_legacy_submaker_fields(SubMaker())
    sub_maker.cues = [
        Subtitle(index=index, start=timedelta(microseconds=int(item["start_us"])),
                 end=timedelta(microseconds=int(item["end_us"])), content=str(item["content"]))
        for index, item in enumerate(cues, start=1)
    ]
    return sub_maker


def stage_for_task(task_id: str, script: str, voice_name: str, voice_rate: float, voice_volume: float) -> dict[str, Any] | None:
    """The full narration already made by the preview, as the video run takes it (``voice_preview``).

    Same rule as the old page (webui/features/audio/preview.py): only a full preview of the same script, voice, rate
    and provider settings, and only at volume 1.0 (the run applies the volume itself otherwise). The audio is copied into
    the task folder so that the run reads only its own file. None means: the run makes its own voice-over.
    """
    import shutil

    from app.utils import utils

    if not str(script or "").strip() or not math.isclose(float(voice_volume), 1.0):
        return None
    text = str(script).strip()
    fp = fingerprint(text=text, voice_name=voice_name, voice_rate=voice_rate, voice_volume=voice_volume)
    meta = _read_meta(fp)
    if not meta or meta.get("sample") or not meta.get("cues"):
        return None
    duration = meta.get("duration")
    audio, _ = _cache_paths(fp)
    if not isinstance(duration, (int, float)) or not math.isfinite(duration) or duration <= 0 or not audio.is_file():
        return None
    folder = Path(utils.task_dir(task_id))
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"preview-audio-{uuid.uuid4().hex}.mp3"
    shutil.copyfile(audio, target)
    return {
        "script": text, "voice_name": voice_name, "voice_rate": float(voice_rate),
        "voice_volume": float(voice_volume), "audio_file": str(target), "duration": float(duration),
        "sub_maker": sub_maker_from_cues(meta["cues"]),
    }


def required_consents(voice_name: str, text: str = "", voice_rate: float = 1.0,
                      voice_volume: float = 1.0) -> list[ConsentNeeded]:
    """The same named consent the classic generate step asks for a paid voice (useapi.net)."""
    from app.services import useapi_audio_billing

    if not useapi_audio_billing.voice_requires_confirmation(voice_name):
        return []
    signature = fingerprint(text=text, voice_name=voice_name, voice_rate=voice_rate, voice_volume=voice_volume)
    return [ConsentNeeded(
        flag="useapi_voice",
        label="Giọng đọc trên useapi.net",
        cost="Giọng này trừ credit trong tài khoản useapi.net của bạn.",
        signature=signature,
    )]


def consents_for(body: NarrationIn) -> list[ConsentNeeded]:
    """What this preview costs, with the signature the person must send back for each paid part."""
    text = sample_text(body.text) if body.sample else str(body.text or "").strip()
    return required_consents(body.voice_name, text, body.voice_rate, body.voice_volume)


def _voice_ready(voice_name: str) -> tuple[bool, str]:
    from app.studio.classic.catalogue import _tts_ready, translator

    provider_id = qualified_provider_id(voice_name) or "edge"
    spec = next((item for item in TTS_PROVIDER_REGISTRY if item.provider_id == provider_id), None)
    if spec is None:
        return True, ""
    return _tts_ready(spec, translator("vi"))


def _state_of(folder: Path) -> str:
    return background.derive_state(folder)


def _fingerprint_of(folder: Path) -> str:
    """The fingerprint is the audio file name the worker writes (argv: --out <fingerprint>.mp3)."""
    argv = background.read_record(folder).get("argv") or []
    try:
        return Path(argv[argv.index("--out") + 1]).stem
    except (ValueError, IndexError):
        return ""


def _active_run(fp: str) -> Path | None:
    """A run of this fingerprint that is queued or running: a double click joins it, never starts a second one."""
    root = background.engine_dir(ENGINE)
    if not root.is_dir():
        return None
    for folder in sorted(root.iterdir(), reverse=True):
        if folder.is_dir() and _state_of(folder) in ACTIVE_STATES and _fingerprint_of(folder) == fp:
            return folder
    return None


def _argv(out: Path, meta: Path) -> list[str]:
    return [sys.executable, "-B", "-X", "utf8", "-u", "-m", "app.studio.classic.narration_worker",
            "--out", str(out), "--meta", str(meta)]


def _voice_unknown(voice_name: str) -> bool:
    from app.studio.classic import admission

    return admission.voice_known(voice_name) is False


def start(body: NarrationIn) -> NarrationOut:
    # The full text is sent exactly as the video run sends its script (stripped, nothing else changed).
    text = sample_text(body.text) if body.sample else str(body.text or "").strip()
    if not text:
        raise errors.StudioError(422, "narration_empty", "Chưa có lời đọc để nghe thử.",
                                 "Nhập kịch bản hoặc chủ đề trước.")
    ready, missing = _voice_ready(body.voice_name)
    if not ready:
        raise errors.StudioError(409, "not_ready", missing, "Mở Cài đặt để hoàn tất cấu hình giọng đọc.")
    if _voice_unknown(body.voice_name):
        raise errors.StudioError(422, "voice_unknown", "Giọng này không có trong danh sách giọng.",
                                 "Chọn giọng khác rồi nghe thử lại.")
    given = {item.id: item.signature for item in body.consents}
    for item in consents_for(body):
        if item.flag not in given:
            raise errors.StudioError(402, "consent_required", "Cần xác nhận chi phí của giọng đọc trước khi nghe thử.",
                                     "Xác nhận chi phí rồi thử lại.")
        if given[item.flag] != item.signature:
            raise errors.StudioError(402, "consent_stale", "Chi phí của giọng đọc đã thay đổi. Hãy xác nhận lại.",
                                     "Kiểm tra lại giá và xác nhận.")

    fp = fingerprint(text=text, voice_name=body.voice_name, voice_rate=body.voice_rate,
                     voice_volume=body.voice_volume)
    hit = cached(fp)
    if hit is not None:
        return NarrationOut(fingerprint=fp, state="done", sample=body.sample, cached=True,
                            media_url=hit["media_url"], duration=hit["duration"])

    running = _active_run(fp)
    if running is not None:
        return _job_out(running, fp, body.sample)

    audio, meta = _cache_paths(fp)
    payload = json.dumps({"text": text, "voice_name": body.voice_name, "voice_rate": body.voice_rate,
                          "voice_volume": body.voice_volume, "sample": body.sample},
                         ensure_ascii=False).encode("utf-8")
    folder = background.start(
        ENGINE, "Nghe thử giọng đọc",
        _argv(audio, meta),
        workdir=Path(__file__).resolve().parents[3],
        env={"PYTHONPATH": ""},
        stdin=payload,
        facts={"Mẫu": "Một phần" if body.sample else "Toàn bộ"},
        # Stdin runs cannot be retried by the background runner, so every start gets its own key;
        # double clicks are joined by _active_run above.
        idempotency_key=f"{fp}:{uuid.uuid4().hex[:8]}",
    )
    return _job_out(folder, fp, body.sample)


def _job_out(folder: Path, fp: str, sample: bool) -> NarrationOut:
    state = _state_of(folder)
    result = cached(fp) if state == "done" else None
    error = "Không tạo được bản nghe thử." if state in {"failed", "interrupted"} else ""
    return NarrationOut(
        id=folder.name, fingerprint=fp, sample=sample,
        state=state if state in {"queued", "running", "done", "failed", "cancelled", "interrupted"} else "failed",
        cached=False,
        media_url=result["media_url"] if result else "",
        duration=result["duration"] if result else None,
        cancelable=state in ACTIVE_STATES,
        error=error,
        hint="Kiểm tra giọng đọc trong Cài đặt rồi thử lại." if state in {"failed", "interrupted"} else "",
    )


def _folder_of(job_id: str) -> Path:
    if not _RUN_ID.match(job_id):
        raise errors.StudioError(404, "job_not_found", "Không tìm thấy bản nghe thử này.", "Nghe thử lại.")
    folder = background.engine_dir(ENGINE) / job_id
    if not folder.is_dir():
        raise errors.StudioError(404, "job_not_found", "Không tìm thấy bản nghe thử này.", "Nghe thử lại.")
    return folder


def status(job_id: str) -> NarrationOut:
    folder = _folder_of(job_id)
    return _job_out(folder, _fingerprint_of(folder), sample=_is_sample(folder))


def cancel(job_id: str) -> NarrationOut:
    folder = _folder_of(job_id)
    background.cancel(folder)
    return _job_out(folder, _fingerprint_of(folder), sample=_is_sample(folder))


def _is_sample(folder: Path) -> bool:
    return str(background.read_record(folder).get("facts", {}).get("Mẫu", "")) != "Toàn bộ"
