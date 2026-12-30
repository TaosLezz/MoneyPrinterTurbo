"""Voice references: short samples cut from an upload, saved as profiles on this machine.

Wraps vn/profiles.py (the engines' own format). ``vn.profiles`` has no delete or rename,
so profiles cannot be removed or renamed from here; the API says so with ``can_delete: false``.
"""

from __future__ import annotations

import hashlib
import io
import subprocess
import wave
from pathlib import Path
from typing import Any

from app.studio.errors import StudioError

SAMPLE_LIMIT = 50 * 1024 * 1024


def samples_dir() -> Path:
    from app.studio.voices.previews import data_dir

    path = data_dir() / "voice-samples"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _profiles():
    from vn import profiles

    return profiles


def cut_sample(upload_path: Path, start: float, duration: float) -> dict[str, Any]:
    """Normalise a 3–12 s piece of an upload to mono 24 kHz WAV and keep it. Returns the sample id."""
    profiles = _profiles()
    if not 3 <= duration <= 12 or not 0 <= start <= 86400:
        raise StudioError(422, "bad_sample_range", "Đoạn mẫu cần dài từ 3 đến 12 giây.",
                          "Chọn lại đoạn bắt đầu và độ dài.")
    if upload_path.stat().st_size > SAMPLE_LIMIT:
        raise StudioError(413, "upload_too_large", "Tệp quá lớn để cắt mẫu.")
    try:
        audio = profiles.normalize(upload_path.read_bytes(), start, duration)
        with wave.open(io.BytesIO(audio)) as wav:
            seconds = wav.getnframes() / wav.getframerate()
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError, EOFError, wave.Error) as exc:
        raise StudioError(422, "sample_unreadable",
                          "Không đọc được đoạn này. Chọn ít nhất 3 giây có lời nói rõ.",
                          "Thử đoạn khác hoặc tệp khác.") from exc
    sample_id = hashlib.sha256(audio).hexdigest()[:24]
    (samples_dir() / f"{sample_id}.wav").write_bytes(audio)
    return {"sample_id": sample_id, "seconds": round(seconds, 2)}


def sample_path(sample_id: str) -> Path:
    if not len(sample_id) == 24 or any(c not in "0123456789abcdef" for c in sample_id):
        raise StudioError(404, "not_found", "Không tìm thấy mẫu này.")
    path = samples_dir() / f"{sample_id}.wav"
    if not path.is_file():
        raise StudioError(404, "not_found", "Không tìm thấy mẫu này.", "Cắt lại đoạn mẫu.")
    return path


def save_profile(sample_path_: Path, name: str, transcript: str) -> str:
    profiles = _profiles()
    try:
        return profiles.save(sample_path_.read_bytes(), name, transcript)
    except (ValueError, OSError) as exc:
        raise StudioError(422, "profile_invalid", str(exc) or "Hồ sơ không hợp lệ.",
                          "Kiểm tra tên và bản chép lời.") from exc


def list_profiles() -> list[dict[str, Any]]:
    """Saved profiles with the engine voices they produce. Same checks as ``profiles.labels()``."""
    profiles = _profiles()
    rows: dict[str, dict[str, Any]] = {}
    for prefix, engine in profiles.ENGINES.items():
        for voice_id, label in profiles.labels().items():
            if not voice_id.startswith(prefix):
                continue
            key = profiles.profile_id(voice_id)
            name = label.rsplit(" · ", 2)[0]
            row = rows.setdefault(key, {"key": key, "name": name, "engines": [], "can_delete": False})
            row["engines"].append({"voice_id": voice_id, "engine": engine})
    return sorted(rows.values(), key=lambda r: r["name"])


def references() -> list[dict[str, Any]]:
    """Every profile as an audio reference, with whether it can be used to speak now."""
    profiles = _profiles()
    out = []
    for row in list_profiles():
        voice = row["engines"][0]["voice_id"]
        try:
            _, info = profiles.load(voice)
            can_speak, reason = True, ""
        except (OSError, ValueError, KeyError, TypeError):
            info, can_speak, reason = {}, False, "Không xác thực được mẫu giọng. Hãy lưu lại mẫu."
        out.append({
            "key": row["key"], "name": row["name"], "kind": "audio_reference",
            "engines": row["engines"], "transcript": str(info.get("text", "")) if can_speak else "",
            "can_speak": can_speak, "reason": reason, "can_delete": False,
        })
    return out
