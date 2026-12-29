"""VoxCPM inputs of the classic page: reference audio, prompt audio (high fidelity) and the prompt transcript.

Files travel as upload ids (purpose ``voice_reference``), are normalised by the engine's own
``prepare_voxcpm_reference_audio`` and copied into the run folder. Nothing is sent anywhere by the check or
by the transcript: the transcript is recognised on this machine. The audio goes out only in the run/preview to
the VoxCPM address the person has set (the same call as the old page).
"""

from __future__ import annotations

import os
from pathlib import Path

from app.providers.tts import voxcpm
from app.studio import errors
from app.studio.uploads import resolve_upload

UPLOAD_PURPOSE = "voice_reference"
TYPES = frozenset(f".{ext}" for ext in voxcpm.VOXCPM_REFERENCE_AUDIO_FILE_TYPES)
MAX_BYTES = voxcpm.VOXCPM_REFERENCE_AUDIO_MAX_UPLOAD_BYTES


def upload_path(upload_id: str) -> Path:
    """The file of a reference upload, after the type and size limits of VoxCPM. Raises StudioError."""
    path = resolve_upload(upload_id, UPLOAD_PURPOSE)
    if path.suffix.lower() not in TYPES:
        raise errors.StudioError(422, "voxcpm_type", "Tệp mẫu giọng VoxCPM phải là âm thanh (wav, mp3, m4a, aac, ogg, flac).",
                                 "Tải lên tệp âm thanh khác.")
    if path.stat().st_size > MAX_BYTES:
        raise errors.StudioError(422, "voxcpm_size", "Tệp mẫu giọng quá lớn (tối đa 20 MB).",
                                 "Tải lên tệp nhỏ hơn.")
    return path


def normalised_bytes(upload_id: str) -> bytes:
    """The engine's bounded WAV of an upload (what the old page passes to VoxCPM)."""
    path = upload_path(upload_id)
    try:
        with open(path, "rb") as handle:
            raw = handle.read()
        return voxcpm.prepare_voxcpm_reference_audio(raw, path.suffix)
    except (ValueError, OSError) as exc:
        raise errors.StudioError(422, "voxcpm_audio", "Không đọc được tệp mẫu giọng.",
                                 "Tải lên tệp âm thanh khác.") from exc


def stage_into_run(run, task_id: str, upload_id: str, name: str) -> bytes:
    """Write the normalised WAV into the run folder (tracked, so a failed run removes it) and return its bytes."""
    from app.utils import utils

    data = normalised_bytes(upload_id)
    folder = Path(utils.task_dir(task_id))
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"voxcpm-{name}-{os.urandom(6).hex()}.wav"
    target.write_bytes(data)
    run.track("voxcpm-audio", str(target))
    return data


def effective_prompt(high_fidelity: bool, separate: bool, reference: bytes | None, prompt: bytes | None) -> bytes | None:
    """The old page's rule: no prompt audio without high fidelity; separate prompt audio, else the reference."""
    if not high_fidelity:
        return None
    return prompt if separate else reference


def transcribe(audio: bytes) -> str:
    """The prompt transcript, recognised on this machine (the old page's subtitle recogniser)."""
    from app.services import subtitle

    if not audio:
        raise errors.StudioError(422, "voxcpm_empty", "Chưa có âm thanh để phiên âm.", "Tải lên tệp mẫu trước.")
    try:
        text = subtitle.transcribe_audio_bytes(audio)
    except Exception as exc:
        raise errors.StudioError(502, "transcribe_failed", "Không phiên âm được âm thanh mẫu.",
                                 "Viết lời mẫu bằng tay rồi tiếp tục.") from exc
    if not text.strip():
        raise errors.StudioError(502, "transcribe_failed", "Không phiên âm được âm thanh mẫu.",
                                 "Viết lời mẫu bằng tay rồi tiếp tục.")
    return text.strip()
