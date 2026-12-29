"""Voice previews: a cache keyed by a fingerprint, and the jobs that fill it.

Local voices run the engine exactly as the Studio preview did (``vn.cuda_session``, one
``voice`` request, no API keys in its environment, exclusive GPU lock). Cloud voices are
sent to their provider with the same ``tts`` call the video pipeline uses; the caller must
have given consent first (see the controller). Results are written into one folder in the
app data folder, bounded in size; a job only reports what the child wrote.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

from app.studio.voices.models import VoiceOut

ROOT = Path(__file__).resolve().parents[3]

ENGINE = "voice-preview"
CACHE_LIMIT_BYTES = 300 * 1024 * 1024
MAX_TEXT = 200
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
DROP_ENV = ("OPENAI_API_KEY", "MPT_VN_API_KEY")
DEFAULT_TEXT = "Bạn có biết vì sao bầu trời đêm lại có nhiều ngôi sao đến vậy?"


def data_dir() -> Path:
    """Read at call time so MPT_STUDIO_DATA and tests can move it."""
    from app.paths import storage_root

    override = os.environ.get("MPT_STUDIO_DATA")
    return Path(override) if override else storage_root() / "studio"


def cache_dir() -> Path:
    path = data_dir() / "voice-previews"
    path.mkdir(parents=True, exist_ok=True)
    return path


def fingerprint(voice_id: str, text: str, params: dict[str, float], account: str) -> str:
    """Voice, text, parameters and the account digest. Changing any of them misses the cache."""
    body = json.dumps([voice_id, text, sorted(params.items()), account], ensure_ascii=False)
    return hashlib.sha256(body.encode("utf-8")).hexdigest()[:24]


def is_local(voice: VoiceOut) -> bool:
    return voice.source == "local"


def python_for_local() -> str:
    return os.environ.get("MPT_VN_PYTHON", sys.executable)


def _clean_env() -> dict[str, str]:
    return {k: v for k, v in os.environ.items() if k not in DROP_ENV}


def _cuda_session(requests: list[list[Any]], timeout: int = 240) -> list[Any]:
    """Run the engine's CUDA session once. Returns each RESULT row decoded, in order."""
    payload = "".join(json.dumps(r) + "\n" for r in requests).encode()
    process = subprocess.run(
        [python_for_local(), "-X", "utf8", "-m", "vn.cuda_session"],
        cwd=ROOT, timeout=timeout, capture_output=True, check=True, input=payload,
        creationflags=NO_WINDOW, env=_clean_env(),
    )
    return [json.loads(row[7:]) for row in process.stdout.splitlines() if row.startswith(b"RESULT ")]


def synthesize_local(voice_id: str, text: str, dest: Path) -> float | None:
    """Local voice to a WAV file. Returns the speaker similarity when the engine verifies it, else None."""
    is_profile = voice_id.startswith(("v3:ref-", "f5:"))
    requests: list[list[Any]] = [["voice", [[text, str(dest), voice_id]], 204]]
    if is_profile:
        requests.append(["verify_speaker", [voice_id, [str(dest)]], 0])
    results = _cuda_session(requests)
    if not dest.is_file() or dest.stat().st_size == 0:
        raise RuntimeError("the engine wrote no audio")
    if is_profile:
        if len(results) != len(requests):
            raise RuntimeError("the engine returned no similarity")
        return round(float(results[1][0]), 4)
    return None


def profile_compare_sample(voice: str, text: str) -> tuple[bytes, float | None, float]:
    """The A/B sample used by the voice profile page: audio, similarity and seconds."""
    from vn.paths import WORK

    started = time.monotonic()
    with tempfile.TemporaryDirectory(dir=WORK) as folder:
        dest = Path(folder) / "demo.wav"
        score = synthesize_local(voice, text, dest)
        return dest.read_bytes(), score, time.monotonic() - started


def synthesize_cloud(voice: VoiceOut, text: str, params: dict[str, float], dest: Path) -> None:
    from app.services import voice as voice_service

    rate = float(params.get("rate", 1.0))
    volume = float(params.get("volume", 1.0))
    voice_service.tts(text=text, voice_name=voice.id, voice_rate=rate, voice_file=str(dest),
                      voice_volume=volume)
    if not dest.is_file() or dest.stat().st_size == 0:
        raise RuntimeError("the provider returned no audio")


def _cache_paths(fp: str) -> tuple[Path, Path]:
    folder = cache_dir()
    return folder / f"{fp}.wav", folder / f"{fp}.json"


def read_result(fp: str) -> dict[str, Any] | None:
    wav, meta = _cache_paths(fp)
    if not (wav.is_file() and meta.is_file()):
        return None
    try:
        return json.loads(meta.read_text("utf-8"))
    except (OSError, ValueError):
        return None


def store(fp: str, audio: Path, meta: dict[str, Any]) -> None:
    wav, meta_path = _cache_paths(fp)
    wav.write_bytes(audio.read_bytes())
    meta_path.write_text(json.dumps({**meta, "fingerprint": fp, "bytes": wav.stat().st_size},
                                    ensure_ascii=False), "utf-8")
    prune(keep={fp})


def prune(keep: set[str] = frozenset(), limit: int = CACHE_LIMIT_BYTES) -> int:
    """Drop the oldest previews until the folder is within ``limit``. Returns the files removed."""
    folder = cache_dir()
    files = sorted(folder.glob("*.wav"), key=lambda p: p.stat().st_mtime)
    total = sum(p.stat().st_size for p in files)
    removed = 0
    for wav in files:
        if total <= limit:
            break
        if wav.stem in keep:
            continue
        size = wav.stat().st_size
        for path in (wav, wav.with_suffix(".json")):
            try:
                path.unlink()
            except OSError:
                pass
        total -= size
        removed += 1
    return removed


def run(payload: dict[str, Any]) -> None:
    """The job: one item per voice, each written to the cache. Runs in the child process."""
    for item in payload["items"]:
        fp = item["fingerprint"]
        if read_result(fp) is not None:
            continue
        voice = VoiceOut.model_validate(item["voice"])
        text = item["text"]
        params = {k: float(v) for k, v in item.get("params", {}).items()}
        with tempfile.TemporaryDirectory(dir=cache_dir()) as folder:
            dest = Path(folder) / "preview.wav"
            started = time.monotonic()
            if is_local(voice):
                score = synthesize_local(voice.id, text, dest)
            else:
                score = None
                synthesize_cloud(voice, text, params, dest)
            store(fp, dest, {
                "voice_id": voice.id, "voice_name": voice.name, "text": text,
                "seconds": round(time.monotonic() - started, 2),
                "similarity": score, "source": voice.source,
            })
