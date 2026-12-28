"""Narration through the app's own TTS providers, trimmed, timed and cached.

Shot lengths follow the speech, so ``measure`` runs before anything is rendered.
The mix later asks for the same line and gets the same file from the cache.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import tempfile
import time
import unicodedata
import wave
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from dataclasses import dataclass
from pathlib import Path
from threading import Lock
from uuid import uuid4

import numpy as np

from app.creative.sound.synth import SR, db
from app.services import voice as tts_service
from app.utils import utils

ROOT = Path(__file__).resolve().parents[3]
HOME = Path(os.environ.get("MPT_CREATIVE_HOME", ROOT / "storage" / "creative"))
CACHE_VERSION = 1
DEFAULT_VOICE = {"vi": "vi-VN-NamMinhNeural", "en": "en-US-AndrewNeural"}
EDGE = tts_service.DEFAULT_TTS_PROVIDER_ID
# No bill can arise here: Edge needs no account, the others run on your machine.
FREE = {EDGE, "chatterbox", "kokoro", "voxcpm"}
WORKERS = 3
EDGE_ROUNDS = 24  # rounds of three tries, about 10 s each, before a line fails
EDGE_RETRY = Lock()
OPENERS = re.compile(r"[\s\"'“‘«(\[]+$")


class VoiceError(RuntimeError):
    pass


@dataclass(frozen=True)
class Line:
    text: str
    path: Path  # 48 kHz mono, silence trimmed from both ends
    seconds: float
    words: list[dict]  # {"text", "start", "end"} in seconds from the line start

    def samples(self) -> np.ndarray:
        with wave.open(str(self.path), "rb") as f:
            return np.frombuffer(f.readframes(f.getnframes()), "<i2") / 32768.0


def write_wav(path: Path, x: np.ndarray):
    """Publish 16-bit PCM atomically, so a stopped run leaves no partial file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    # Not mkstemp: its files are private, and a container may read as another user.
    draft = path.with_name(f".{path.stem}-{uuid4().hex}.part.wav")
    try:
        with wave.open(str(draft), "wb") as f:
            f.setparams((1 if x.ndim == 1 else x.shape[1], 2, SR, 0, "NONE", ""))
            f.writeframes(np.round(np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
        os.replace(draft, path)
    finally:
        draft.unlink(missing_ok=True)


def _decode(path: Path) -> np.ndarray:
    result = subprocess.run(
        [utils.get_ffmpeg_binary(), "-v", "error", "-nostdin", "-i", str(path),
         "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
        capture_output=True, timeout=120,
    )
    if result.returncode or not result.stdout:
        raise VoiceError("Narration is not readable audio: " + result.stderr.decode()[-300:])
    return np.frombuffer(result.stdout, "<f4").astype(np.float64)


def speech_range(x: np.ndarray) -> tuple[int, int]:
    """First and last sample of speech, with 20 ms kept around it."""
    hop = SR // 100
    level = np.sqrt(np.mean(x[: len(x) // hop * hop].reshape(-1, hop) ** 2, axis=1))
    loud = np.flatnonzero(level > level.max(initial=0) * db(-38))
    if not len(loud) or level.max() < db(-60):
        raise VoiceError("Narration is silent")
    return max(0, (loud[0] - 2) * hop), min(len(x), (loud[-1] + 3) * hop)


def _marks(maker) -> list[tuple[str, float, float]]:
    if cues := getattr(maker, "cues", None):
        return [(c.content, c.start.total_seconds(), c.end.total_seconds()) for c in cues]
    # Providers without word events report whole sentences, in 100 ns units.
    return [(text, a / 1e7, b / 1e7)
            for text, (a, b) in zip(getattr(maker, "subs", []), getattr(maker, "offset", []))]


def with_punctuation(text: str, marks: list[str]) -> list[str]:
    """Give each spoken mark the punctuation it has in the script."""
    folded, at, starts = text.lower(), 0, []
    for mark in marks:
        found = folded.find(mark.lower(), at)
        if found < 0:
            return marks
        starts.append(found)
        at = found + len(mark)
    if not starts:
        return []
    starts[0] = 0
    for i in range(1, len(starts)):
        # An opening quote belongs to the word after it.
        gap = OPENERS.search(text[starts[i - 1] : starts[i]])
        if gap:
            starts[i] = starts[i - 1] + gap.start()
    return [text[a:b].strip() for a, b in zip(starts, starts[1:] + [len(text)])]


def _synthesize(text: str, voice: str, rate: float, target: Path):
    # Edge often gives up after 3 s on a Vietnamese sentence it has not spoken
    # before, and answers at once when it has. Each try is a new, free chance, but
    # refused lines take turns so that a free service never gets a burst. For any
    # other provider a repeat could be a second purchase, so it gets a single call.
    rounds = EDGE_ROUNDS if tts_service.infer_tts_provider(voice) == EDGE else 1
    for attempt in range(rounds):
        with EDGE_RETRY if attempt else nullcontext():
            if attempt:
                time.sleep(1)
            maker = tts_service.tts(text, voice, rate, str(target))
        if maker is not None and target.is_file() and target.stat().st_size:
            return maker
    raise VoiceError(f"{voice} returned no audio for: {text[:60]}")


def speak(text: str, voice: str, rate: float = 1.0) -> Line:
    """One line of narration, from the cache when it was spoken before."""
    text = unicodedata.normalize("NFC", " ".join(text.split()))
    key = hashlib.sha256(
        json.dumps([CACHE_VERSION, voice, rate, text], ensure_ascii=False).encode()
    ).hexdigest()[:24]
    path, info = HOME / "voice" / f"{key}.wav", HOME / "voice" / f"{key}.json"
    if path.is_file() and info.is_file():
        saved = json.loads(info.read_text("utf-8"))
        return Line(text, path, saved["seconds"], saved["words"])
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as work:
        raw = Path(work) / "raw.mp3"
        marks = _marks(_synthesize(text, voice, rate, raw))
        x = _decode(raw)
        first, last = speech_range(x)
        x = x[first:last]
        seconds = len(x) / SR
        words = [
            {"text": word,
             "start": round(min(max(0.0, a - first / SR), seconds), 3),
             "end": round(min(max(0.0, b - first / SR), seconds), 3)}
            for word, (_, a, b) in zip(with_punctuation(text, [m[0] for m in marks]), marks)
        ]
        write_wav(path, x)
        draft = Path(work) / "info.json"
        draft.write_text(
            json.dumps({"seconds": seconds, "words": words, "voice": voice, "text": text},
                       ensure_ascii=False), "utf-8")
        os.replace(draft, info)
    return Line(text, path, seconds, words)


def measure(lines: list[str], voice="", language="vi", *, rate=1.0, allow_paid=False) -> list[Line]:
    """Speak every line and report how long it takes. Order is kept."""
    voice = voice or DEFAULT_VOICE[language]
    provider = tts_service.infer_tts_provider(voice)
    if provider not in FREE and not allow_paid:
        raise VoiceError(f"{voice} may cost money. Pass allow_paid=True after the user agrees.")
    with ThreadPoolExecutor(WORKERS) as pool:
        jobs = [pool.submit(speak, text, voice, rate) for text in lines]
    failed = [str(e) for job in jobs if (e := job.exception())]
    if failed:
        raise VoiceError(f"{len(failed)} of {len(lines)} lines were not spoken. Run again: "
                         "finished lines are kept.\n" + "\n".join(failed))
    return [job.result() for job in jobs]
