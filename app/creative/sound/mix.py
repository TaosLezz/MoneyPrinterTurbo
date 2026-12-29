"""Lay narration, music and effects on a storyboard's timeline.

Output is exactly as long as the picture: ``frames / fps`` seconds. The two
stems add up to the mix. Mistakes in the storyboard are collected and reported
together, before any narration is requested.
"""

from __future__ import annotations

import json
import re
import subprocess
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np

from app.creative.contracts import Cue, Storyboard
from app.creative.sound import music, synth, voice
from app.creative.sound.synth import SR, add, db, rms
from app.utils import utils

LUFS = -14.0
CEILING = -1.5  # dBTP before AAC, which adds a little back
LEAD, TAIL = 0.10, 0.05  # least air around narration; director/timing.py leaves the same
VOICE_LEVEL, MUSIC_LEVEL = -18.0, -24.0
DUCK_MUSIC, DUCK_EFFECTS = -11.0, -8.0
CLEAR = 10.0  # dB of speech over background that keeps every word easy to follow
FADE_OUT = 0.6  # seconds, for the background of a video that does not loop
HUSH, HUSH_LEVEL = 0.7, -22.0  # a faint bed remains: pure silence sounds like a fault
CUE_WORDS = ("silence", "drop", "soft", "swell")


class SoundError(ValueError):
    """Everything that is wrong with the storyboard's sound, one per line."""


@dataclass
class Mix:
    mix: Path
    voice: Path
    background: Path
    words: Path
    seconds: float
    lufs: float
    true_peak: float
    speech_over_background: dict[str, float]  # dB by shot id, in the speech band
    warnings: list[str] = field(default_factory=list)


def _music_cue(text: str) -> str | None:
    match = re.match(rf"\s*({'|'.join(CUE_WORDS)})\b", text.lower())
    return match and match[1]


def check(board: Storyboard) -> list[str]:
    """Problems that can be seen without speaking or rendering anything."""
    problems = []
    if board.music and board.music not in music.MOODS:
        problems.append(f"music {board.music!r} is unknown. Available: {', '.join(music.MOODS)}")
    for shot, (first, last) in zip(board.shots, board.frames()):
        length = (last - first) / board.fps
        for cue in shot.sounds:
            if cue.sound not in synth.SOUNDS:
                problems.append(f"{shot.id}: unknown sound {cue.sound!r}. "
                                f"Available: {', '.join(synth.SOUNDS)}")
            if cue.at >= length:
                problems.append(f"{shot.id}: {cue.sound} starts at {cue.at:g}s, "
                                f"after the shot ends ({length:.2f}s)")
    return problems


def narration(board: Storyboard, *, allow_paid=False) -> dict[str, voice.Line]:
    """Spoken lines by shot id. Speech that does not fit its shot is an error."""
    shots = [s for s in board.shots if s.narration.strip()]
    lines = voice.measure([s.narration for s in shots], board.voice, board.language,
                          allow_paid=allow_paid) if shots else []
    lengths = {s.id: (b - a) / board.fps for s, (a, b) in zip(board.shots, board.frames())}
    late = [
        f"{s.id}: narration needs {LEAD + line.seconds + TAIL:.2f}s but the shot lasts "
        f"{lengths[s.id]:.2f}s. Add {LEAD + line.seconds + TAIL - lengths[s.id]:.2f}s or shorten the line"
        for s, line in zip(shots, lines)
        if LEAD + line.seconds + TAIL > lengths[s.id] + 1e-6
    ]
    if late:
        raise SoundError("\n".join(late))
    return {s.id: line for s, line in zip(shots, lines)}


def _smooth(mask: np.ndarray, seconds: float, wrap: bool) -> np.ndarray:
    """Average over a window centred on each sample, so changes start early."""
    half = max(1, round(seconds * SR / 2))
    x = np.pad(mask, half, "wrap" if wrap else "edge")
    total = np.cumsum(np.r_[0.0, x])
    return (total[2 * half :] - total[: -2 * half])[: len(mask)] / (2 * half)


def true_peaks(x: np.ndarray) -> np.ndarray:
    """Highest level between neighbouring samples, over both channels."""
    n, up = len(x), 4
    spectrum = np.fft.rfft(x, axis=0)
    if n % 2 == 0:
        spectrum[-1] /= 2
    fine = np.fft.irfft(spectrum, n * up, axis=0) * up
    return np.abs(fine).max(axis=1).reshape(n, up).max(axis=1)


def speech_band(x: np.ndarray) -> np.ndarray:
    """Keep 200-6000 Hz. A sub-bass rumble is loud on a meter but hides no words."""
    spectrum = np.fft.rfft(x, axis=0)
    f = np.fft.rfftfreq(len(x), 1 / SR)
    spectrum[(f < 200) | (f > 6000)] = 0
    return np.fft.irfft(spectrum, len(x), axis=0)


def limiter(x: np.ndarray, ceiling: float, wrap: bool) -> np.ndarray:
    """Gain per sample that keeps true peaks under ``ceiling`` without clicks."""
    need = np.minimum(1, ceiling / np.maximum(true_peaks(x), 1e-9))
    half = round(0.004 * SR)
    held = np.pad(need, 2 * half, "wrap" if wrap else "edge")
    # Lowest gain within the window, found by doubling the reach each pass.
    size, reach = 2 * half + 1, 1
    while reach < size:
        step = min(reach, size - reach)
        held = np.minimum(held[:-step], held[step:])
        reach += step
    window = np.hanning(size + 2)[1:-1]
    return np.convolve(held, window / window.sum(), "valid")[: len(x)]


def loudness(x: np.ndarray) -> tuple[float, float]:
    """Integrated LUFS and true peak in dBTP, measured by FFmpeg (EBU R128)."""
    result = subprocess.run(
        [utils.get_ffmpeg_binary(), "-hide_banner", "-nostdin", "-f", "f32le",
         "-ar", str(SR), "-ac", "2", "-i", "-", "-af",
         "ebur128=peak=true:framelog=quiet", "-f", "null", "-"],
        input=x.astype("<f4").tobytes(), capture_output=True, timeout=300,
    )
    text = result.stderr.decode("utf-8", "replace")
    summary = text[text.rfind("Summary:") :]
    level = re.search(r"I:\s+(-?[\d.]+|-inf) LUFS", summary)
    peak = re.search(r"Peak:\s+(-?[\d.]+|-inf) dBFS", summary)
    if result.returncode or not level or not peak:
        raise RuntimeError("FFmpeg could not measure loudness: " + text[-300:])
    return float(level[1]), float(peak[1])


def _master(speech: np.ndarray, background: np.ndarray, wrap: bool):
    total = speech + background
    level, _ = loudness(total)
    if level <= -69:  # EBU R128 reports silence as -70
        return speech, background
    gain = np.full(len(total), db(LUFS - level))
    for _ in range(2):
        gain = gain * limiter(total * gain[:, None], db(CEILING), wrap)
        level, _ = loudness(total * gain[:, None])
        if abs(level - LUFS) < 0.2:
            break
        gain = gain * db(LUFS - level)
    gain = gain * limiter(total * gain[:, None], db(CEILING), wrap)
    return speech * gain[:, None], background * gain[:, None]


def _music(board: Storyboard, edges: list[int], n: int, warnings: list[str]):
    """The music bus, plus the gain that ``drop`` cues apply to everything but speech."""
    hush, wrap = np.ones(n), board.loop
    if board.music:
        x = music.render(board.music, n, board.seed, loop=wrap) * db(MUSIC_LEVEL + 20)
    else:
        x = np.zeros((n, 2))
    level = np.ones(n)
    for shot, a, b in zip(board.shots, edges, edges[1:]):
        cue = _music_cue(shot.music_cue)
        if shot.music_cue and not cue:
            warnings.append(f"{shot.id}: music_cue {shot.music_cue[:40]!r} was ignored. "
                            f"It must begin with {', '.join(CUE_WORDS)}")
        if cue == "silence":
            level[a:b] = 0
        elif cue == "soft":
            level[a:b] = db(-7)
        elif cue == "swell":
            level[a:b] = db(np.linspace(0, 5, b - a))
        elif cue == "drop":
            hush[max(0, a - round(HUSH * SR)) : a] = db(HUSH_LEVEL)
    return x * _smooth(level, 0.3, wrap)[:, None], _smooth(hush, 0.12, wrap)


def mix(board: Storyboard, folder: str | Path, *, allow_paid=False,
        events: dict[str, list[Cue]] | None = None) -> Mix:
    """Write mix.wav, voice.wav, background.wav, words.json and sound.json.

    ``events``: by shot id, sounds that the scene itself placed (render.events). A shot
    whose storyboard already uses one of those sounds keeps only its own."""
    if problems := check(board):
        raise SoundError("\n".join(problems))
    folder, wrap, warnings = Path(folder), board.loop, []
    frames = board.frames()
    edges = [round(a / board.fps * SR) for a, _ in frames]
    n = round(frames[-1][1] / board.fps * SR)
    edges.append(n)
    lines = narration(board, allow_paid=allow_paid)

    speech, spoken, words = np.zeros((n, 2)), np.zeros(n), []
    for shot, start in zip(board.shots, edges):
        if not (line := lines.get(shot.id)):
            continue
        x = line.samples()
        # Even out lines by the level of their voiced parts, not their pauses.
        voiced = x[np.abs(x) > db(-40)]
        at = start + round(LEAD * SR)
        add(speech, at, x * db(VOICE_LEVEL) / max(rms(voiced), 1e-6), wrap=False)
        spoken[at : at + len(x)] = 1
        words += [{"text": w["text"], "start": round(at / SR + w["start"], 3),
                   "end": round(at / SR + w["end"], 3)} for w in line.words]

    effects = np.zeros((n, 2))
    for i, (shot, a, b) in enumerate(zip(board.shots, edges, edges[1:])):
        own = {cue.sound for cue in shot.sounds}
        found = [cue for cue in (events or {}).get(shot.id, []) if cue.sound not in own]
        for j, cue in enumerate([*shot.sounds, *found]):
            sound = synth.SOUNDS[cue.sound]
            seconds = cue.duration or (None if not sound.ambient else (b - a) / SR - cue.at)
            whole = wrap and sound.ambient and seconds and round(seconds * SR) >= n
            x = synth.render(cue.sound, n / SR if whole else seconds,
                             board.seed * 1000 + i * 50 + j, seamless=bool(whole))
            add(effects, a + round(cue.at * SR), x * db(cue.gain_db), wrap=wrap)

    tune, hush = _music(board, edges, n, warnings)
    duck = _smooth(spoken, 0.35, wrap)[:, None]
    background = (tune * db(DUCK_MUSIC * duck) + effects * db(DUCK_EFFECTS * duck)) * hush[:, None]
    if not wrap:  # A looping video has no end; any other must not stop dead.
        tail = min(n, round(FADE_OUT * SR))
        background[n - tail :] *= np.linspace(1, 0, tail)[:, None] ** 2
    speech, background = _master(speech, background, wrap)

    total = speech + background
    lufs, peak = loudness(total)
    ratios = {}
    if spoken.any():
        near, far = speech_band(speech), speech_band(background)
        for shot, a, b in zip(board.shots, edges, edges[1:]):
            here = np.flatnonzero(spoken[a:b]) + a
            if len(here):
                ratios[shot.id] = round(20 * float(np.log10(rms(near[here]) / max(rms(far[here]), 1e-6))), 1)
        warnings += [f"{k}: speech is only {v} dB above the background; lower gain_db of its sounds or start music_cue with 'soft'"
                     for k, v in ratios.items() if v < CLEAR]
    if abs(lufs - LUFS) > 1 and total.any():
        warnings.append(f"loudness is {lufs} LUFS instead of {LUFS}; the sound has isolated loud peaks")
    result = Mix(folder / "mix.wav", folder / "voice.wav", folder / "background.wav",
                 folder / "words.json", n / SR, lufs, peak, ratios, warnings)
    for path, x in ((result.mix, total), (result.voice, speech), (result.background, background)):
        voice.write_wav(path, x)
    result.words.write_text(json.dumps(words, ensure_ascii=False, indent=1), "utf-8")
    report = {k: v.name if isinstance(v, Path) else v for k, v in asdict(result).items()}
    (folder / "sound.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), "utf-8")
    return result
