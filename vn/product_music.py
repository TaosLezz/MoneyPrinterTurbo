"""Synthesize the original 12-second stereo score offline."""

import numpy as np
import wave


def soundtrack(path, pitch=0, beat=0.6):
    sr = 48000
    T = np.arange(12 * sr) / sr
    L = np.zeros((len(T), 2))
    rng = np.random.default_rng(423)

    def add(t, v, pan=0.5):
        n = round(t * sr)
        v = v[: len(T) - n]
        L[n : n + len(v)] += v[:, None] * np.sqrt([1 - pan, pan])

    def tone(t, m, a, d, p, attack=0.008, pad=False):
        x = T[: int((12 - t) * sr)]
        f = 440 * 2 ** ((m + pitch - 69) / 12)
        env = (1 - np.exp(-x / attack)) * np.exp(-x / d)
        v = 0
        for j, b in enumerate([1, 0.28, 0.095, 0.05] if not pad else [1, 0.38, 0.18]):
            v += (
                b
                * np.sin(
                    2 * np.pi * f * (j + 1.0004 * j**2 + 1) * x + 0.055 * np.sin(12 * x)
                )
                * np.exp(-x * j / d)
            )
        add(t, a * env * v, p)

    for j, ch in enumerate(
        [
            [38, 57, 60, 64, 65],
            [34, 53, 57, 60, 62],
            [36, 55, 58, 62, 64],
            [38, 53, 57, 60, 64],
            [38, 57, 62, 65, 69],
        ]
    ):
        t = j * 2.4
        for i, m in enumerate(ch):
            tone(
                t,
                m,
                0.29 if i == 0 else 0.086,
                1.48,
                0.5 if i == 0 else 0.18 + 0.17 * i,
                0.22,
                True,
            )
            if i:
                tone(t + 0.04, m + 0.085, 0.054, 1.35, 1 - (0.18 + 0.17 * i), 0.3, True)
        for b in (
            ([0, 1.2, 1.8] if not pitch else np.arange(0, 2.39, beat)) if j < 4 else [0]
        ):
            x = T[:24000]
            if pitch and beat < 0.6:
                tick = T[:3600]
                add(
                    t + b + 0.15,
                    0.064 * rng.standard_normal(len(tick)) * np.exp(-tick * 72),
                    0.68,
                )
            add(
                t + b,
                (0.52 if b == 0 else 0.21)
                * np.sin(2 * np.pi * (49 * x - 1.8 * np.exp(-x * 35)))
                * np.exp(-x * 11)
                * (1 - np.exp(-x * 250)),
            )
    for i, (t, m) in enumerate(
        [
            (0, 74),
            (0.9, 81),
            (1.2, 77),
            (2.4, 72),
            (3.6, 77),
            (3.9, 74),
            (4.8, 76),
            (5.7, 79),
            (6, 84),
            (6.6, 82),
            (7.2, 81),
            (8.4, 77),
            (8.7, 76),
            (9.6, 74),
            (9.66, 81),
            (9.72, 86),
        ]
    ):
        for delay, gain in [(0, 0.19), (0.45, 0.042), (0.9, 0.021)]:
            tone(t + delay, m, gain, 0.69, 0.32 + 0.36 * ((i + int(delay * 3)) % 2))
    for t in [2.4, 4.8, 7.2, 8.78]:
        for pan in [0.15, 0.85]:
            noise = (
                np.diff(
                    np.convolve(
                        rng.standard_normal(len(T)), np.hanning(14) / 6, mode="same"
                    ),
                    prepend=0,
                )
                * 6
            )
            add(0, 0.043 * noise * np.exp(-abs(T - t) * np.where(T < t, 4, 9)), pan)
    L *= np.minimum(1, np.minimum(T * 20, (12 - T) * 1.28))[:, None]
    L = 0.91 * np.tanh(L * 0.23 / np.std(L))
    with wave.open(str(path), "wb") as stream:
        stream.setparams((2, 2, sr, 0, "NONE", "NONE"))
        stream.writeframes(np.int16(L * 32767).tobytes())
