"""Local, content-addressed narrator profiles shared by Studio and render workers."""
import hashlib
import json
import re
import subprocess
import tempfile
from pathlib import Path

import numpy as np

from .paths import ROOT, WORK

MODELS = ROOT / "storage/voice-models"
PROFILES = WORK / "voice-profiles"
ENCODER = MODELS / "encoder/speaker_encoder.onnx"
ENGINES = {"v3:ref-": "VieNeu V3 Turbo", "f5:": "F5 Vietnamese"}
MIN_SIMILARITY = 0.45


def profile_id(voice):
    for prefix in ENGINES:
        if voice.startswith(prefix):
            key = voice[len(prefix):]
            if not re.fullmatch("[a-f0-9]{24}", key):
                raise ValueError("Mã giọng không hợp lệ.")
            return key
    return None


def labels():
    choices = {}
    for path in sorted(PROFILES.glob("*/profile.json")):
        try:
            key = path.parent.name
            if not re.fullmatch("[a-f0-9]{24}", key):
                continue
            info = json.loads(path.read_text("utf8"))
            if not (path.parent / "ref.wav").is_file():
                continue
            for prefix, engine in ENGINES.items():
                choices[prefix + key] = f'{info["name"]} · {engine} · {key[:6]}'
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return choices


def fingerprint(audio, name, transcript):
    return hashlib.sha256(audio + json.dumps([name, transcript]).encode()).hexdigest()[:24]


def load(voice):
    key = profile_id(voice)
    if not key:
        raise ValueError("Chưa chọn hồ sơ.")
    folder = PROFILES / key
    info = json.loads((folder / "profile.json").read_text("utf8"))
    wav = folder / "ref.wav"
    if fingerprint(wav.read_bytes(), info["name"], info["text"]) != key:
        raise ValueError("Mẫu giọng đã bị thay đổi.")
    return wav, info


def normalize(data, start, duration):
    if not 0 <= start <= 86400 or not 3 <= duration <= 12:
        raise ValueError("Cần đoạn mẫu từ 3 đến 12 giây.")
    with tempfile.TemporaryDirectory() as folder:
        src = Path(folder) / "source"
        src.write_bytes(data)
        dst = Path(folder) / "ref.wav"
        subprocess.run([
            "ffmpeg", "-v", "error", "-nostdin", "-protocol_whitelist", "file",
            "-ss", str(start), "-i", str(src), "-t", str(duration), "-map", "0:a:0",
            "-ac", "1", "-ar", "24000", "-af", "highpass=f=55", str(dst)
        ], timeout=40, check=True, capture_output=True)
        import wave
        with wave.open(str(dst)) as w:
            x = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(float)
        if len(x) < 72000 or np.mean(abs(x) > 300) < 0.09:
            raise ValueError("Mẫu quá ngắn hoặc quá nhỏ tiếng.")
        return dst.read_bytes()


def save(audio, name, transcript):
    name = " ".join(name.split())
    transcript = " ".join(transcript.split())
    if not 1 <= len(name) <= 48 or not 2 <= len(transcript.split()) <= 85:
        raise ValueError("Nhập tên và bản chép đúng lời của đoạn mẫu.")
    key = fingerprint(audio, name, transcript)
    PROFILES.mkdir(parents=True, exist_ok=True)
    dest = PROFILES / key
    if not dest.exists():
        with tempfile.TemporaryDirectory(dir=PROFILES) as temp:
            folder = Path(temp) / "new"
            folder.mkdir()
            (folder / "ref.wav").write_bytes(audio)
            (folder / "profile.json").write_text(json.dumps(dict(name=name, text=transcript)), "utf8")
            folder.rename(dest)
    return key


def similarity(a, b):
    a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    if a.shape != (192,) or b.shape != a.shape:
        raise ValueError("Sai kích thước đặc trưng giọng.")
    norm = np.linalg.norm(a) * np.linalg.norm(b)
    if norm < 1e-8 or not np.isfinite(norm):
        raise ValueError("Không xác định được người nói.")
    return round(float(np.clip(a @ b / norm, -1, 1)), 4)


def annotate(rows, scores):
    for row, value in zip(rows, scores, strict=True):
        row["similarity"] = value
        if value < MIN_SIMILARITY:
            row["review"] = row["retry"] = True
            row["reasons"].append("Giọng lệch mẫu tham chiếu")
