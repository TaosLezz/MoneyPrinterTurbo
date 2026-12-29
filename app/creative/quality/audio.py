"""Sound defects measured from the decoded mix, and from stems when available.

Checked with synthetic sound after 192 kbit/s AAC:

* clipping: a corner score, entry slope times run length. A clean full-scale
  sine scores 0.2-0.27 and one clipped by 3.5 dB above 2, so the limit is 0.4.
  Five neighbouring samples must also be equal within 0.5% of the peak, because
  loud syllables rise fast but have round tops. 22 speech files, each at two
  levels, raw and as AAC, gave at most 1 hit; a finding needs 3. The same files
  clipped by 4 dB gave 20 or more. Clipping by 1 dB is mostly missed (6 of 22
  found), by 2 dB mostly found (19 of 22).
  Square-wave synths at full scale look like clipping.
* silence: a gap has to stay below -50 dBFS for 0.5 s, so room tone passes.
* abrupt end: the last 30 ms are within 10 dB of the second before them.
"""

from __future__ import annotations

import math
import re
from pathlib import Path

import numpy as np

from app.creative.contracts import Finding
from app.creative.quality import media

RATE = 48_000
SILENCE_DB = -50
SILENCE_SECONDS = 0.5
CORNER = 0.4
FLAT_STEP = 0.005  # Of the local peak, between neighbouring samples.
FLAT_SAMPLES = 5
VOICE_OVER_BED = 8  # dB below which words are hard to follow.
VOICE_BURIED = 3
SYNC_SECONDS = 0.1


def db(value: float) -> float:
    return round(20 * math.log10(max(1e-6, float(value))), 1)


def loudness(path: str | Path) -> dict:
    """Integrated loudness, range and true peak by EBU R 128.

    Mono counts as played on two speakers, which is how a phone plays it.
    """
    _, log = media.run(
        "ffmpeg",
        ["-hide_banner", "-nostats", "-nostdin", "-i", media.source(path), "-map",
         "0:a:0", "-vn", "-af", "ebur128=peak=true:dualmono=true:framelog=verbose", "-f", "null", "-"],
    )
    text = log[log.rfind("Summary:"):]

    def value(label):
        found = re.search(rf"\b{label}:\s+(-?[\d.]+|-inf)", text)
        return float(found[1]) if found and found[1] != "-inf" else None

    return {"integrated_lufs": value("I"), "range_lu": value("LRA"),
            "true_peak_db": value("Peak")}


def samples(path: str | Path) -> np.ndarray:
    """Float samples at 48 kHz, one column per channel, at most two."""
    info = media.probe(path)["audio"]
    if not info:
        raise media.MediaError(f"{Path(path).name} has no audio stream")
    # ffmpeg lowers mono by 3 dB when it makes stereo, so mono stays mono.
    channels = 1 if info["channels"] == 1 else 2
    raw, _ = media.run(
        "ffmpeg",
        ["-v", "error", "-nostdin", "-i", media.source(path), "-map", "0:a:0", "-vn",
         "-ac", str(channels), "-ar", str(RATE), "-f", "f32le", "pipe:1"],
    )
    size = 4 * channels
    return np.frombuffer(raw[: len(raw) // size * size], "<f4").reshape(-1, channels)


def _runs(flags):
    edges = np.flatnonzero(np.diff(np.r_[False, flags, False].astype(np.int8)))
    return edges.reshape(-1, 2)


def _level(mono, window):
    count = len(mono) // window
    return np.sqrt(np.mean(mono[: count * window].reshape(-1, window) ** 2, axis=1))


def clipped(channel: np.ndarray) -> list[int]:
    """Samples where the waveform meets a flat ceiling at a sharp corner."""
    size = np.abs(channel)
    block = RATE // 2
    found = []
    for start in range(0, len(size), block):
        part = size[start : start + block]
        top = float(np.percentile(part, 99.99)) if len(part) else 0
        if top < 0.7:
            continue
        for a, b in _runs(part >= 0.95 * min(top, 1.0)):
            if b - a < 3 or a < 2:
                continue
            entry = max(part[a] - part[a - 1], part[a - 1] - part[a - 2]) / top
            # A loud syllable also rises fast, but its top is round.
            level = np.abs(np.diff(part[a:b])) <= FLAT_STEP * top
            flat = max((y - x + 1 for x, y in _runs(level)), default=1)
            if entry * (b - a) >= CORNER and flat >= FLAT_SAMPLES:
                found.append(start + int(a))
    return found


def analyse(path: str | Path, stems: dict[str, str | Path] | None = None,
            loop: bool = False) -> tuple[dict, list[Finding]]:
    """stems maps "voice" and any bed names to files at their level in the mix."""
    info = media.probe(path)
    length = info["video"]["duration"] if info["video"] else info["duration"]
    findings: list[Finding] = []

    def add(check, severity, start, end, evidence, fix):
        findings.append(Finding(check=check, severity=severity, start=round(max(0, start), 3),
                                end=round(max(0, start, end), 3), evidence=evidence, fix=fix))

    if not info["audio"]:
        add("no_audio", "major", 0, length, "The file has no audio stream",
            "Add sound; a silent story still needs effects or music.")
        return {"present": False}, findings
    stereo = samples(path)
    mono = stereo.mean(axis=1) if len(stereo) else np.zeros(0, np.float32)
    if len(mono) < RATE // 10:
        add("no_audio", "major", 0, length, f"Only {len(mono)} audio samples decode",
            "Mix the sound again.")
        return {"present": False}, findings
    result = {"present": True, "duration": round(info["audio"]["duration"], 3),
              **loudness(path), "peak_db": db(np.abs(stereo).max()),
              "rms_db": db(np.sqrt(np.mean(mono**2)))}

    whole = len(mono) / RATE
    level = result["integrated_lufs"]
    if level is None or level <= -69:
        add("silent_audio", "major", 0, whole, "The audio stream holds only silence",
            "Check that the voice, music and effects reach the mix.")
        return result, findings
    if not -20 <= level <= -9:
        add("loudness", "minor", 0, whole, f"Integrated loudness is {level:.1f} LUFS",
            "Bring the mix to about -14 LUFS.")
    peak = result["true_peak_db"]
    if peak is not None and peak > -0.5:
        add("true_peak", "major" if peak > 0.5 else "minor", 0, whole,
            f"True peak is {peak:+.1f} dBTP", "Limit the mix to -1 dBTP.")

    hits = np.unique(np.concatenate([clipped(stereo[:, c]) for c in range(stereo.shape[1])]).astype(int))
    result["clipped_runs"] = len(hits)
    start = 0
    for k in range(1, len(hits) + 1):
        if k == len(hits) or hits[k] - hits[k - 1] > RATE / 2:
            if k - start >= 3:
                add("audio_clipping", "major", hits[start] / RATE, hits[k - 1] / RATE + 0.01,
                    f"The waveform is cut flat {k - start} times",
                    "Lower the gain before the limiter; do not clip the mix.")
            start = k

    window = RATE // 50
    rms = _level(mono, window)
    gaps = [(a / 50, b / 50) for a, b in _runs(rms < 10 ** (SILENCE_DB / 20))]
    gaps = [g for g in gaps if g[1] - g[0] >= SILENCE_SECONDS]
    result["silences"] = [[round(float(v), 2) for v in g] for g in gaps]
    for a, b in gaps:
        add("silence_gap", "major" if b - a >= 1.5 else "minor", a, b,
            f"{b - a:.2f} s below {SILENCE_DB} dBFS",
            "Carry room tone or music through the gap, or cut it.")

    # A decoder may pad the end with up to two AAC frames of zeros.
    loud = np.flatnonzero(np.abs(mono) > 1e-4)
    end = len(mono)
    if len(loud) and end - loud[-1] <= 2048:
        end = int(loud[-1]) + 1
    head = float(np.sqrt(np.mean(mono[: RATE // 100] ** 2)))
    tail = float(np.sqrt(np.mean(mono[max(0, end - RATE * 3 // 100) : end] ** 2)))
    before = float(np.sqrt(np.mean(mono[max(0, end - RATE) : end] ** 2)))
    result["start_db"], result["end_db"] = db(head), db(tail)
    if not loop:
        if db(head) > -26:
            add("abrupt_start", "minor", 0, 0.05,
                f"The first 10 ms already play at {db(head)} dBFS",
                "Fade in over 10-30 ms.")
        if db(tail) > -40 and db(tail) > db(before) - 10:
            add("abrupt_end", "minor", end / RATE - 0.05, end / RATE,
                f"The sound stops at {db(tail)} dBFS; the last second averages {db(before)}",
                "Fade out, or let the last sound ring.")

    if info["video"]:
        gap = info["audio"]["duration"] - length
        result["longer_than_video"] = round(gap, 3)
        if abs(gap) > SYNC_SECONDS:
            a, b = sorted((info["audio"]["duration"], length))
            add("av_duration", "major" if abs(gap) > 0.5 else "minor", a, b,
                f"Audio lasts {info['audio']['duration']:.2f} s, video {length:.2f} s",
                "Trim or pad the audio to the exact video length.")
    if stems and "voice" in stems:
        result["voice_over_bed_db"] = _balance(stems, window, add)
    return result, findings


def _balance(stems, window, add) -> float | None:
    """Voice level over everything else, only while the voice speaks."""
    voice = _level(samples(stems["voice"]).mean(axis=1), window)
    beds = [_level(samples(p).mean(axis=1), window) for n, p in stems.items() if n != "voice"]
    if not beds or not len(voice):
        return None
    bed = np.zeros(len(voice))
    for other in beds:
        n = min(len(bed), len(other))
        bed[:n] += other[:n] ** 2
    speaking = voice > max(10 ** (-45 / 20), float(voice.max()) * 10 ** (-25 / 20))
    if speaking.sum() < 10:
        return None
    ratio = 20 * np.log10(voice / np.sqrt(bed + 1e-12) + 1e-9)
    value = float(np.median(ratio[speaking]))
    if value < VOICE_OVER_BED:
        # Point at the worst second, where the problem is easiest to hear.
        scores = [(np.median(ratio[i : i + 50][speaking[i : i + 50]]), i)
                  for i in range(0, len(voice), 25) if speaking[i : i + 50].sum() >= 10]
        low, i = min(scores) if scores else (value, int(np.argmax(speaking)))
        add("voice_masked", "major" if value < VOICE_BURIED else "minor", i / 50, i / 50 + 1,
            f"The voice is {value:.1f} dB over the bed while speaking, {low:.1f} dB here",
            "Duck the music by 6-12 dB under the voice.")
    return round(value, 1)
