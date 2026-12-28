"""Sound effects and ambiences made from arithmetic, so nothing needs a licence.

Every sound is ``fn(rng, n) -> n x 2 float array``. The same seed gives the same
samples. Ambiences are periodic over ``n``, which lets a looping video use one
without a seam. These are stylised designs, not field recordings.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

import numpy as np

SR = 48_000


def db(value: float) -> float:
    return 10 ** (value / 20)


def rms(x: np.ndarray) -> float:
    return float(np.sqrt(np.mean(np.square(x)))) if x.size else 0.0


def clock(n: int) -> np.ndarray:
    return np.arange(n) / SR


def add(bus: np.ndarray, start: int, x: np.ndarray, pan: float = 0.5, wrap=True):
    """Mix mono or stereo ``x`` into ``bus``. Past the end it wraps or is cut."""
    n = len(bus)
    if x.ndim == 1:
        x = x[:, None] * np.sqrt([1 - pan, pan]) * np.sqrt(2)
    start %= n
    while len(x):
        part = x[: n - start]
        bus[start : start + len(part)] += part
        if not wrap:
            return
        x, start = x[len(part) :], 0


def noise(rng, n: int, low: float, high: float, tilt=0.0, width=0.6) -> np.ndarray:
    """Unit-RMS stereo noise between two frequencies. ``tilt`` is dB per octave."""
    f = np.fft.rfftfreq(n, 1 / SR)
    f[0] = f[1] if n > 1 else 1
    shape = (f / 1000) ** (tilt / 6.02)
    shape /= np.sqrt(1 + (low / f) ** 8) * np.sqrt(1 + (f / high) ** 8)
    shape[0] = 0
    mid, side = (
        np.fft.irfft(np.fft.rfft(rng.standard_normal(n)) * shape, n) for _ in "ms"
    )
    x = np.stack([mid + width * side, mid - width * side], axis=1)
    return x / max(rms(x), 1e-9)


def drift(rng, n: int, period: float) -> np.ndarray:
    """A slow random movement from 0 to 1 that ends where it began."""
    base = max(1, round(n / SR / period))
    phase = 2 * np.pi * np.arange(n) / n
    x = sum(
        np.sin(phase * base * k + rng.uniform(0, 2 * np.pi)) / k for k in (1, 2, 3)
    )
    return (x - x.min()) / max(np.ptp(x), 1e-9)


def sweep(rng, n: int, centre: np.ndarray, spread=0.8) -> np.ndarray:
    """Noise whose colour follows ``centre`` (Hz per sample)."""
    out = np.zeros((n, 2))
    where = np.log2(centre)
    for f in np.geomspace(70, 11_000, 12):
        weight = np.exp(-(((where - np.log2(f)) / spread) ** 2))
        out += noise(rng, n, f / 1.25, f * 1.25) * weight[:, None]
    return out


def reverb(x: np.ndarray, seconds: float, rng, wet=0.3, wrap=False) -> np.ndarray:
    """A diffuse stereo tail. ``wrap`` folds the tail onto the start for loops."""
    n, m = len(x), round(seconds * SR)
    tail = noise(rng, m, 180, 5200, tilt=-3, width=1.0)
    tail *= np.exp(-6.9 * np.arange(m) / m)[:, None]
    tail /= np.sqrt(np.sum(tail**2, axis=0))
    if wrap:
        size = n
        folded = np.zeros((n, 2))
        add(folded, 0, tail)
        tail = folded
    else:
        size = n + m
    spectrum = np.fft.rfft(x, size, axis=0) * np.fft.rfft(tail, size, axis=0)
    return x + wet * np.fft.irfft(spectrum, size, axis=0)[:n]


def fade(x: np.ndarray, begin: float, end: float) -> np.ndarray:
    x = x.copy()
    for seconds, side in ((begin, slice(None)), (end, slice(None, None, -1))):
        m = min(len(x), round(seconds * SR))
        if m:
            x[side][:m] *= (0.5 - 0.5 * np.cos(np.pi * np.arange(m) / m))[:, None]
    return x


def _whole(f: float, n: int) -> float:
    """The nearest frequency that completes whole cycles in ``n`` samples."""
    return max(1, round(f * n / SR)) * SR / n


# Ambiences ------------------------------------------------------------------


def ocean_surface(rng, n):
    swell = drift(rng, n, 7.0)[:, None]
    body = noise(rng, n, 90, 900, tilt=-3) * (0.45 + 0.55 * swell)
    wash = noise(rng, n, 900, 7500, tilt=-2, width=1.0) * swell**2.2
    return body + 0.55 * wash


def underwater(rng, n):
    slow = drift(rng, n, 9.0)[:, None]
    x = noise(rng, n, 45, 380, tilt=-4) * (0.6 + 0.4 * slow)
    x += 0.10 * noise(rng, n, 500, 1800, tilt=-4, width=1.0) * drift(rng, n, 5.0)[:, None]
    return x + 0.35 * bubbles(rng, n, rate=0.8)


def dry_wind(rng, n):
    gust = drift(rng, n, 5.5)
    x = sweep(rng, n, 260 * 2 ** (1.7 * gust), spread=0.55) * (0.25 + 0.75 * gust[:, None])
    dust = noise(rng, n, 3000, 9000, tilt=-3, width=1.0) * (gust**3)[:, None]
    return x + 0.22 * dust


def deep_rumble(rng, n):
    slow = drift(rng, n, 4.0)[:, None]
    x = noise(rng, n, 28, 110, tilt=-2, width=0.3) * (0.5 + 0.5 * slow)
    # Overtones keep it audible on a phone, which plays almost nothing below 200 Hz.
    return x + 0.45 * np.tanh(2.2 * x) + 0.12 * noise(rng, n, 120, 420, tilt=-5) * slow


def space_drone(rng, n):
    t = clock(n)
    x = np.zeros((n, 2))
    for f, level in ((55, 1), (82.4, 0.6), (110, 0.7), (164.8, 0.4), (220, 0.28), (329.6, 0.12)):
        for detune, pan in ((-0.0025, 0.15), (0.0025, 0.85)):
            wave = np.sin(2 * np.pi * _whole(f * (1 + detune), n) * t + rng.uniform(0, 6.28))
            add(x, 0, level * wave * (0.55 + 0.45 * drift(rng, n, 8.0)), pan)
    return x + 0.10 * noise(rng, n, 1500, 6000, tilt=-4, width=1.0) * drift(rng, n, 6)[:, None]


def bubbles(rng, n, rate=7.0):
    x = np.zeros((n, 2))
    clusters = max(1, round(rate * n / SR / 3))
    for start in rng.integers(0, n, clusters):
        pan = rng.uniform(0.15, 0.85)
        for _ in range(rng.integers(1, 6)):
            f = rng.uniform(420, 1700)
            t = clock(round(0.13 * SR))
            # A rising bubble rings at a pitch that climbs as it nears the surface.
            phase = 2 * np.pi * f * (t + rng.uniform(0.6, 2.4) * t**2)
            ring = np.sin(phase) * np.exp(-t * rng.uniform(26, 60)) * (1 - np.exp(-t * 900))
            start += round(rng.uniform(0.02, 0.12) * SR)
            add(x, int(start), rng.uniform(0.3, 1) * 600 / f * ring, pan)
    return x


def water_drain(rng, n):
    """Water leaving: a wide roar that narrows, falls in pitch and gurgles out."""
    u = np.linspace(0, 1, n)
    roar = sweep(rng, n, 1500 * 2 ** (-3.2 * u), spread=1.5 - 0.8 * u)
    gurgle = sweep(rng, n, 330 * 2 ** (1.1 * drift(rng, n, 0.45)), spread=0.35)
    flutter = (0.35 + 0.65 * drift(rng, n, 0.3))[:, None]
    return roar * (0.95 - 0.6 * u)[:, None] + 1.3 * gurgle * flutter * (u**1.5)[:, None]


def shimmer(rng, n):
    x = np.zeros((n, 2))
    scale = np.array([0, 2, 4, 7, 9, 12, 14, 16, 19])
    for start in rng.integers(0, n, max(2, round(2.6 * n / SR))):
        f = 1046.5 * 2 ** (rng.choice(scale) / 12)
        t = clock(round(1.6 * SR))
        bell = np.sin(2 * np.pi * f * t) + 0.3 * np.sin(2 * np.pi * 2.76 * f * t) * np.exp(-t * 6)
        add(x, int(start), rng.uniform(0.3, 1) * bell * np.exp(-t * 3.4) * (1 - np.exp(-t * 220)),
            rng.uniform(0.05, 0.95))
    return reverb(x, 2.2, rng, wet=0.8, wrap=True)


# One-shots ------------------------------------------------------------------


def whoosh(rng, n):
    u = np.linspace(0, 1, n)
    arc = np.sin(np.pi * u**0.8)
    x = sweep(rng, n, 260 * 2 ** (3.6 * arc), spread=0.9) * (arc**2.4)[:, None]
    pan = 0.15 + 0.7 * u
    return x * np.sqrt(np.stack([1 - pan, pan], axis=1))


def impact(rng, n):
    t = clock(n)
    phase = 2 * np.pi * (36 * t + 62 * (1 - np.exp(-t * 11)) / 11)
    boom = np.sin(phase) * np.exp(-t * 2.4)
    boom = boom + 0.4 * np.tanh(3 * boom)
    x = np.stack([boom, boom], axis=1)
    x += 0.5 * noise(rng, n, 60, 900, tilt=-5) * np.exp(-t * 7)[:, None]
    x += 0.16 * noise(rng, n, 1200, 7000, tilt=-3) * np.exp(-t * 42)[:, None]
    return reverb(x, min(2.6, n / SR), rng, wet=0.35) * (1 - np.exp(-t * 700))[:, None]


def riser(rng, n):
    u = np.linspace(0, 1, n)
    x = sweep(rng, n, 180 * 2 ** (5 * u**1.4), spread=0.7) * (u**2)[:, None]
    f = 110 * 2 ** (1.0 * u)
    tone = sum(np.sin(2 * np.pi * np.cumsum(f * k) / SR) / k for k in (1, 1.5, 2, 3))
    return x + 0.28 * (tone * u**2.4)[:, None]


def whale_call(rng, n):
    u = np.linspace(0, 1, n)
    points = np.cumsum(rng.uniform(-0.5, 0.65, 5))
    glide = np.interp(u, np.linspace(0, 0.75, 5), points - points[0])
    f = 150 * 2 ** (np.convolve(np.pad(glide, 2400, "edge"), np.hanning(4801) / 2400, "valid"))
    f = f[:n] * (1 + 0.008 * np.sin(2 * np.pi * 5.2 * u * n / SR))
    phase = 2 * np.pi * np.cumsum(f) / SR
    voice = sum(a * np.sin(k * phase) for k, a in ((1, 1), (2, 0.55), (3, 0.3), (4, 0.12), (5, 0.07)))
    voice *= np.clip(u / 0.12, 0, 1) * np.clip((0.75 - u) / 0.25, 0, 1)
    return reverb(np.stack([voice, voice], axis=1), 3.0, rng, wet=0.9)


def sonar_ping(rng, n):
    t = clock(n)
    ping = np.sin(2 * np.pi * 920 * t) * np.exp(-t * 5) * (1 - np.exp(-t * 300))
    return reverb(np.stack([ping, ping], axis=1), min(2.4, n / SR), rng, wet=0.8)


def tick(rng, n):
    t = clock(n)
    x = np.sin(2 * np.pi * 2300 * t) * np.exp(-t * 130) + 0.4 * rng.standard_normal(n) * np.exp(-t * 400)
    return np.stack([x, x], axis=1)


@dataclass(frozen=True)
class Sound:
    build: Callable
    use: str
    ambient: bool = False
    seconds: float = 0.0  # default length of a one-shot
    level: float = -9.0  # peak dBFS of a one-shot, RMS dBFS of an ambience


SOUNDS: dict[str, Sound] = {
    "ocean_surface": Sound(ocean_surface, "waves and open water", True, level=-29),
    "underwater": Sound(underwater, "muffled water with a few bubbles", True, level=-29),
    "dry_wind": Sound(dry_wind, "gusts over bare ground", True, level=-30),
    "deep_rumble": Sound(deep_rumble, "ground or pressure, felt more than heard", True, level=-29),
    "space_drone": Sound(space_drone, "still, very large space", True, level=-30),
    "bubbles": Sound(bubbles, "clusters of rising bubbles", True, level=-34),
    "water_drain": Sound(water_drain, "water pulling away and gurgling out", True, level=-25),
    "shimmer": Sound(shimmer, "sparse bells for glowing or magical things", True, level=-33),
    "whoosh": Sound(whoosh, "fast move or transition", seconds=1.1, level=-12),
    "impact": Sound(impact, "low hit on a reveal", seconds=3.2, level=-6),
    "riser": Sound(riser, "tension that ends on the next cut", seconds=3.0, level=-12),
    "whale_call": Sound(whale_call, "stylised whale song", seconds=5.0, level=-14),
    "sonar_ping": Sound(sonar_ping, "submarine ping with an echo", seconds=2.4, level=-15),
    "tick": Sound(tick, "counter or label step", seconds=0.1, level=-20),
}


def render(name: str, seconds: float | None, seed: int, *, seamless=False) -> np.ndarray:
    """One sound at its nominal level. ``seconds`` None means the default length."""
    if name not in SOUNDS:
        raise ValueError(f"Unknown sound {name!r}. Available: {', '.join(SOUNDS)}")
    sound = SOUNDS[name]
    seconds = seconds or sound.seconds
    if not seconds:
        raise ValueError(f"{name} is an ambience and needs a duration")
    n = max(64, round(seconds * SR))
    x = sound.build(np.random.default_rng(seed), n)
    size = rms(x) if sound.ambient else float(np.abs(x).max())
    x = x * db(sound.level) / max(size, 1e-9)
    if seamless:
        return x
    if sound.ambient:
        edge = min(0.6, seconds / 3)
        return fade(x, edge, edge)
    return fade(x, 0, min(0.05, seconds / 4))
