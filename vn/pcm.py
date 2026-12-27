"""Read the mono PCM16 files produced by our voice and timing stages."""

from math import gcd
from pathlib import Path
import wave
import numpy as np


def read_pcm(path, rate):
    if Path(path).suffix.lower() != ".wav":
        return None
    try:
        with wave.open(str(path), "rb") as f:
            if (
                f.getnchannels() != 1
                or f.getsampwidth() != 2
                or f.getcomptype() != "NONE"
            ):
                return None
            source = f.getframerate()
            data = f.readframes(f.getnframes())
            if len(data) != 2 * f.getnframes():
                raise ValueError(f"WAV bị thiếu dữ liệu: {path}")
    except (wave.Error, EOFError):
        return None
    x = np.frombuffer(data, dtype="<i2").astype(np.float32) / 32768.0
    if source != rate and x.size:
        from scipy.signal import resample_poly

        common = gcd(source, rate)
        x = resample_poly(x, rate // common, source // common)
    return x
