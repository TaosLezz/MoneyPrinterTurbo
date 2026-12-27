"""Compare the decoded final mix with each reference voice, independent of music."""

import numpy as np
from scipy.signal import correlate
from .studio import samples, speech


def audit(path, voices, marks, frames=None):
    rate = 12000
    mix = samples(path, rate)
    checks = []
    for i, (voice, mark) in enumerate(zip(voices, marks)):
        wav = speech(voice, target=frames[i]) if frames else speech(voice)
        ref = samples(wav[0], rate)
        first = np.flatnonzero(abs(ref) > 0.006)[0]
        ref = ref[first : np.flatnonzero(abs(ref) > 0.006)[-1] + 1]
        expected = round(mark * rate + first)
        begin = max(0, expected - rate // 2)
        segment = mix[begin : expected + len(ref) + rate // 2]
        pos = int(correlate(segment, ref, mode="valid", method="fft").argmax())
        aligned = segment[pos : pos + len(ref)]
        corr = float(np.corrcoef(ref, aligned)[0, 1]) if len(aligned) == len(ref) else 0
        offset = round((begin + pos - expected) * 1000 / rate)
        if not np.isfinite(corr) or corr < 0.55 or abs(offset) > 60:
            raise RuntimeError(
                f"Kiểm tra lời đọc ở giây {mark} thất bại, độ lệch {offset} ms"
            )
        checks.append(dict(offset_ms=offset, correlation=round(corr, 3)))
    return checks
