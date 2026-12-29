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


def rain(rng, n):
    near = drift(rng, n, 6.0)[:, None]
    x = noise(rng, n, 700, 9500, tilt=-2.5, width=1.0) * (0.8 + 0.2 * near)
    x += 0.5 * noise(rng, n, 120, 700, tilt=-3) * (0.6 + 0.4 * near)
    for _ in range(int(26 * n / SR)):  # single drops on leaves
        m = int(0.03 * SR)
        t = clock(m)
        drop = np.sin(2 * np.pi * rng.uniform(900, 2600) * t) * np.exp(-t * rng.uniform(160, 320))
        add(x, int(rng.integers(n)), drop * rng.uniform(0.3, 1.5), rng.random())
    return x


def jungle(rng, n):
    """Leaves, insects in waves and a few distant birds."""
    x = 0.55 * noise(rng, n, 200, 1800, tilt=-4, width=1.0) * (0.5 + 0.5 * drift(rng, n, 6.0)[:, None])
    t = clock(n)
    for _ in range(3):
        f, beat = _whole(rng.uniform(3900, 6400), n), _whole(rng.uniform(17, 31), n)
        pulse = np.clip(np.sin(2 * np.pi * beat * t), 0, 1) ** 2 * drift(rng, n, rng.uniform(3, 6)) ** 1.5
        add(x, 0, 0.22 * np.sin(2 * np.pi * f * t) * pulse, rng.random())
    for _ in range(max(1, int(0.55 * n / SR))):
        m = int(rng.uniform(0.09, 0.2) * SR)
        u = np.linspace(0, 1, m)
        f = rng.uniform(1300, 2900) * 2 ** (rng.uniform(-0.6, 0.6) * u + 0.10 * np.sin(2 * np.pi * rng.uniform(1, 4) * u))
        call = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.sin(np.pi * u) ** 1.5 * rng.uniform(0.3, 0.8)
        start, pan = int(rng.integers(n)), rng.random()
        for k in range(int(rng.integers(1, 5))):
            add(x, start + int(k * 1.45 * m), call, pan)
    return reverb(x, 1.6, rng, wet=0.35, wrap=True)


def crickets(rng, n):
    x = 0.35 * noise(rng, n, 150, 1200, tilt=-4, width=1.0)
    t = clock(n)
    for _ in range(4):
        f, chirp, buzz = _whole(rng.uniform(3600, 5200), n), _whole(rng.uniform(1.3, 2.4), n), _whole(rng.uniform(30, 44), n)
        phase = rng.uniform(0, 2 * np.pi)
        gate = np.clip(np.sin(2 * np.pi * chirp * t + phase) * 2.5 - 0.9, 0, 1)
        add(x, 0, 0.5 * np.sin(2 * np.pi * f * t) * gate * (0.5 + 0.5 * np.sin(2 * np.pi * buzz * t)), rng.random())
    return x


def thunder(rng, n):
    t = clock(n)
    x = np.zeros((n, 2))
    for k in range(6):  # the crack, then its echoes from farther air
        at = 0.0 if k == 0 else rng.uniform(0.12, 1.6)
        late = np.clip(t - at, 0, None)
        shape = (t >= at) * np.exp(-late * (3.5 if k == 0 else 1.7)) * (1 - np.exp(-late * 90))
        x += noise(rng, n, 32, 2600 if k == 0 else 420, tilt=-5) * (shape * (1.0 if k == 0 else 0.75 / k**0.4))[:, None]
    return reverb(np.tanh(1.6 * x), min(3.0, n / SR), rng, wet=0.5)


def heavy_step(rng, n):
    """The foot of something that weighs tonnes: a thud, soil and a rattle of gravel."""
    t = clock(n)
    f = 44 + 58 * np.exp(-t * 26)
    thud = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 9)
    thud = np.tanh(2.4 * thud)
    x = np.stack([thud, thud], axis=1)
    x += 0.7 * noise(rng, n, 90, 700, tilt=-4) * np.exp(-t * 15)[:, None]
    x += 0.10 * noise(rng, n, 1500, 6000, tilt=-3, width=1.0) * (np.exp(-t * 11) * (1 - np.exp(-t * 60)))[:, None]
    return reverb(x, min(1.2, n / SR), rng, wet=0.25) * (1 - np.exp(-t * 900))[:, None]


def roar(rng, n):
    """A large throat: rough pulses through a mouth that opens and closes."""
    u, t = np.linspace(0, 1, n), clock(n)
    glide = np.interp(u, (0, 0.12, 0.35, 0.7, 1), (0.0, 0.75, 1.0, 0.7, -0.2))
    wobble = np.interp(t, np.arange(0, n / SR + 0.05, 0.035), rng.normal(0, 1, int(n / SR / 0.035) + 3)[: len(np.arange(0, n / SR + 0.05, 0.035))])
    f = 62 * 2 ** (0.95 * glide + 0.10 * wobble)
    phase = np.cumsum(f) / SR
    throat = 2 * (phase % 1.0) - 1 + 0.7 * (2 * ((phase * 0.5) % 1.0) - 1)
    breath = noise(rng, n, 180, 4200, tilt=-3, width=0.4).mean(axis=1)
    raw = throat * (0.7 + 0.5 * np.abs(breath)) + 0.55 * breath
    size, hop = 4096, 1024  # the mouth: two resonances that move with its opening
    window, out = np.hanning(size), np.zeros(n + size)
    freq = np.fft.rfftfreq(size, 1 / SR) + 1
    raw = np.pad(raw, (0, size))
    for start in range(0, n, hop):
        a = float(np.interp(start / n, (0, 0.15, 0.4, 0.75, 1), (0.1, 0.8, 1.0, 0.65, 0.05)))
        shape = sum(g * np.exp(-((np.log2(freq / c) / 0.42) ** 2)) for c, g in
                    ((190 + 260 * a, 1.0), (560 + 720 * a, 0.75), (2300 + 500 * a, 0.22))) + 0.05
        out[start : start + size] += np.fft.irfft(np.fft.rfft(raw[start : start + size] * window) * shape, size) * window
    voice = out[:n] / max(np.abs(out[:n]).max(), 1e-9)
    voice = np.tanh(3.2 * voice) * np.clip(u / 0.07, 0, 1) ** 0.7 * np.clip((1 - u) / 0.32, 0, 1) ** 1.2
    return reverb(np.stack([voice, voice], axis=1), min(2.4, n / SR), rng, wet=0.55)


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
    "rain": Sound(rain, "steady rain on leaves", True, level=-29),
    "jungle": Sound(jungle, "leaves, insects and distant birds", True, level=-32),
    "crickets": Sound(crickets, "a quiet night outdoors", True, level=-35),
    "whoosh": Sound(whoosh, "fast move or transition", seconds=1.1, level=-12),
    "impact": Sound(impact, "low hit on a reveal", seconds=3.2, level=-6),
    "riser": Sound(riser, "tension that ends on the next cut", seconds=3.0, level=-12),
    "whale_call": Sound(whale_call, "stylised whale song", seconds=5.0, level=-14),
    "sonar_ping": Sound(sonar_ping, "submarine ping with an echo", seconds=2.4, level=-15),
    "thunder": Sound(thunder, "a crack and rolling echoes", seconds=4.5, level=-9),
    "heavy_step": Sound(heavy_step, "one footfall of a huge animal", seconds=1.0, level=-13),
    "roar": Sound(roar, "a large animal roaring, stylised", seconds=2.6, level=-10),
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
