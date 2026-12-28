"""Original background music of any length, composed from a mood and a seed.

The tempo bends slightly so a whole number of bars fills the requested length:
a normal piece lands on its last chord, a loop returns exactly to its start.
The seed changes key, arpeggio and melody, so two videos do not share a tune.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import numpy as np

from app.creative.sound.synth import SR, add, clock, db, drift, fade, noise, reverb, rms


@dataclass(frozen=True)
class Mood:
    use: str
    bpm: float
    root: int  # MIDI note of the bass
    chords: tuple[tuple[int, ...], ...]  # semitones above the root, bass first
    scale: tuple[int, ...]
    pluck: str  # "bell", "mallet" or "pulse"
    steps: int  # plucked notes in a bar
    drums: str = ""
    wet: float = 0.35


MOODS: dict[str, Mood] = {
    "curious": Mood(
        "explainers and questions", 98, 38,
        ((0, 12, 15, 19, 26), (-4, 12, 15, 20, 24), (3, 15, 19, 22, 27), (-2, 14, 17, 22, 26)),
        (0, 2, 3, 5, 7, 10), "mallet", 8, "soft", 0.28,
    ),
    "wonder": Mood(
        "large, slow, beautiful scenes", 70, 38,
        ((0, 12, 19, 26, 28), (-3, 12, 16, 21, 28), (5, 12, 17, 21, 28), (-5, 14, 19, 23, 26)),
        (0, 2, 4, 7, 9), "bell", 8, "", 0.6,
    ),
    "tension": Mood(
        "danger, depth, a mystery not yet solved", 84, 38,
        ((0, 12, 19, 24), (0, 13, 20, 24), (-4, 12, 15, 24), (-5, 11, 14, 23)),
        (0, 1, 3, 7, 8), "pulse", 8, "heart", 0.42,
    ),
    "playful": Mood(
        "comedy and small characters", 112, 36,
        ((0, 12, 16, 19), (-3, 12, 16, 21), (5, 12, 17, 21), (-5, 14, 17, 23)),
        (0, 2, 4, 7, 9), "mallet", 8, "bounce", 0.2,
    ),
    "drift": Mood(
        "calm repeating visuals, best with loop", 80, 43,
        ((0, 12, 16, 19, 26), (-3, 12, 16, 19, 24), (5, 9, 12, 16, 24), (-5, 14, 16, 19, 23)),
        (0, 2, 4, 7, 9), "mallet", 6, "", 0.5,
    ),
}


def _hz(note: float) -> float:
    return 440 * 2 ** ((note - 69) / 12)


@lru_cache(maxsize=512)
def _note(kind: str, note: float, n: int) -> np.ndarray:
    t, f = clock(n), _hz(note)
    if kind == "pad":
        x = sum(np.sin(2 * np.pi * f * k * t) / k**1.6 * np.exp(-k / 9) for k in range(1, 8))
        rise, u = 0.32, t / t[-1]
        return x * np.sin(np.pi / 2 * np.clip(u / rise, 0, 1)) ** 2 * np.cos(np.pi / 2 * np.clip((u - 0.7) / 0.3, 0, 1)) ** 2
    if kind == "bass":
        x = np.sin(2 * np.pi * f * t) + 0.5 * np.sin(4 * np.pi * f * t) + 0.22 * np.sin(6 * np.pi * f * t)
        x *= np.exp(-t * 1.1) * (1 - np.exp(-t * 90))
    elif kind == "bell":
        x = sum(a * np.sin(2 * np.pi * f * k * t) * np.exp(-t * d)
                for k, a, d in ((1, 1, 1.9), (2.0, 0.35, 2.8), (3.01, 0.16, 4.5), (5.4, 0.07, 9)))
        x *= 1 - np.exp(-t * 260)
    elif kind == "mallet":
        x = sum(a * np.sin(2 * np.pi * f * k * t) * np.exp(-t * d)
                for k, a, d in ((1, 1, 5.5), (3.93, 0.22, 16), (9.2, 0.07, 38)))
        x *= 1 - np.exp(-t * 500)
    else:  # pulse
        x = sum(np.sin(2 * np.pi * f * k * t) / k for k in (1, 2, 3, 5)) * np.exp(-t * 11)
        x *= 1 - np.exp(-t * 350)
    m = min(n, round(0.02 * SR))
    x[-m:] *= np.linspace(1, 0, m)
    return x


def _drum(kind: str, rng) -> np.ndarray:
    if kind == "kick":
        t = clock(round(0.32 * SR))
        x = np.sin(2 * np.pi * (52 * t + 1.7 * (1 - np.exp(-t * 34)))) * np.exp(-t * 11)
        return x + 0.3 * np.tanh(2 * x)
    n = round((0.07 if kind == "shaker" else 0.12) * SR)
    x = noise(rng, n, 4500 if kind == "shaker" else 1400, 11_000, width=0)[:, 0]
    return 0.3 * x * np.exp(-clock(n) * (60 if kind == "shaker" else 34))


def render(mood: str, n: int, seed: int, loop=False) -> np.ndarray:
    """``n`` stereo samples at -20 dBFS RMS."""
    if mood not in MOODS:
        raise ValueError(f"Unknown music {mood!r}. Available: {', '.join(MOODS)}")
    m = MOODS[mood]
    rng = np.random.default_rng([seed, list(MOODS).index(mood)])
    bars = max(2, round(n / SR / (240 / m.bpm)))
    bar = n / bars
    root = m.root + int(rng.integers(-3, 4))
    order = rng.permutation(len(m.chords[0]) - 1)
    accents = rng.uniform(0.55, 1, m.steps)
    keep = np.r_[True, rng.random(m.steps - 1) > 0.22]
    turn = int(rng.integers(0, len(m.scale)))
    pads, notes, low = (np.zeros((n, 2)) for _ in range(3))

    def put(bus, at, x, pan=0.5):
        add(bus, round(at) if loop else min(round(at), n - 1), x, pan, wrap=loop)

    for i in range(bars):
        last = i == bars - 1 and not loop
        chord = m.chords[0 if last else i % len(m.chords)]
        u = i / max(1, bars - 1)
        # Energy grows to three quarters of the piece, then the last bar settles.
        power = 0.72 + 0.18 * np.sin(2 * np.pi * i / bars) if loop else 0.32 + 0.68 * min(1, u / 0.72)
        start = i * bar
        for k, step in enumerate(chord[1:]):
            for detune, pan in ((-0.04, 0.12 + 0.2 * k), (0.04, 0.88 - 0.2 * k)):
                x = _note("pad", root + step + detune, round(bar * 1.3))
                put(pads, start, 0.16 * (0.6 + 0.4 * power) * x, float(np.clip(pan, 0, 1)))
        if power > 0.38 or last:
            hits = (0,) if last or m.pluck == "bell" else (0, 0.625)
            for h in hits:
                put(low, start + h * bar, (0.62 if h == 0 else 0.4) * _note("bass", root + chord[0], round(bar * 0.9)))
        if last:
            put(notes, start, 0.5 * _note("bell", root + 24, round(bar)), 0.5)
            continue
        if power > 0.42:
            for s in range(m.steps):
                if not keep[s]:
                    continue
                tones = chord[1:]
                step = tones[order[s % len(order)] % len(tones)] + (12 if s % 4 == 3 else 0)
                swing = 0.04 * (s % 2) if m.drums == "bounce" else 0
                put(notes, start + (s + swing) / m.steps * bar,
                    0.30 * accents[s] * power * _note(m.pluck, root + step + (0 if m.pluck == "pulse" else 12), round(SR * 1.4)),
                    0.25 + 0.5 * ((s * 5) % m.steps) / m.steps)
        if power > 0.6 and m.pluck != "pulse":
            for beat in (0, 1.5, 3):
                turn = int(np.clip(turn + rng.integers(-2, 3), 0, 2 * len(m.scale) - 1))
                degree = m.scale[turn % len(m.scale)] + 12 * (turn // len(m.scale))
                put(notes, start + beat / 4 * bar, 0.2 * power * _note("bell", root + 36 + degree, round(SR * 2.2)),
                    float(rng.uniform(0.3, 0.7)))
        if m.drums and power > 0.62:
            pattern = {
                "soft": (("kick", (0, 2)), ("shaker", (0.5, 1, 1.5, 2.5, 3, 3.5))),
                "heart": (("kick", (0, 0.42)),),
                "bounce": (("kick", (0, 2)), ("clap", (1, 3)), ("shaker", (0.5, 1.5, 2.5, 3.5))),
            }[m.drums]
            for kind, beats in pattern:
                for beat in beats:
                    put(low, start + beat / 4 * bar, 0.55 * power * _drum(kind, rng), 0.5)

    pads *= (0.85 + 0.15 * drift(rng, n, 6))[:, None]
    x = reverb(pads + notes, 2.6, rng, wet=m.wet, wrap=loop) + low
    x *= db(-20) / max(rms(x), 1e-9)
    # Soft clipping rounds the few peaks that would otherwise drive the limiter.
    x = np.tanh(x * 1.6) / 1.6
    return x if loop else fade(x, 0.05, min(1.6, n / SR / 4))
