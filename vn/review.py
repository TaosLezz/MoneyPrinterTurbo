"""Review phim B. Linked narration, aligned captions and speech-led timing."""

import contextvars
import math
import re
import subprocess
import wave
from pathlib import Path

import numpy as np
from .comparison import clean, edits

# A worker can serve multiple WebUI tabs over its lifetime.
session = contextvars.ContextVar("review_session", default=None)
RATE = 24000


def active():
    return session.get() is not None


def sentences(text):
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s.strip()]


def limits(count):
    return math.ceil(count * 110 / 6), math.floor(count * 130 / 6)


def assemble(groups, count):
    """Pick whole sentences only. The third sentence must be optional."""
    if len(groups) != count:
        raise ValueError("Sai số cụm")
    low, high = limits(count)
    plans = {0: (0, [])}
    for group in groups:
        options = []
        for sentence in group:
            sentence = " ".join(sentence.split()).strip(' "“”')
            if not sentence or re.search(r"[\u3400-\u9fff\d]|[.!?]\s+\S", sentence):
                break
            if sentence[-1] not in ".!?":
                sentence += "."
            if not 3 <= len(clean(sentence)) <= 16:
                break
            options.append(sentence)
        result = {}
        for n in range(2, min(3, len(options)) + 1):
            line = " ".join(options[:n])
            words = len(clean(line))
            if not 13 <= words <= 26:
                continue
            if len({tuple(clean(x)) for x in options[:n]}) < n:
                continue
            for size, (cost, lines) in plans.items():
                total = size + words
                if total > high:
                    continue
                value = cost + (words - 19.5) ** 2 + 3 * (n - 2)
                if total not in result or value < result[total][0]:
                    result[total] = (value, lines + [line])
        plans = result
    valid = [
        (cost + 2 * (size - count * 19.5) ** 2, lines)
        for size, (cost, lines) in plans.items()
        if low <= size <= high
    ]
    if not valid:
        return regroup(groups, count, low, high)
    return min(valid, key=lambda item: item[0])[1]


def regroup(groups, count, low, high):
    """Repartition full sentences across adjacent groups if original pairs don't fit."""
    seq = []
    for i, group in enumerate(groups):
        for j, phrase in enumerate(group):
            for sentence in sentences(" ".join(phrase.split()).strip(' "“”')):
                if not sentence or re.search(r"[\u3400-\u9fff\d]", sentence):
                    continue
                n = len(clean(sentence))
                if 3 <= n <= 17:
                    seq.append(
                        (sentence if sentence[-1] in ".?!" else sentence + ".", n, i, j)
                    )
    # State = number of completed groups, total syllables, current group length and size.
    states = {(0, 0, 0, 0): (0, (), ())}
    for t, (sentence, n, i, j) in enumerate(seq):
        new = {}

        def keep(state, value):
            done, total, words, length = state
            if total > high or done > count or words > 26 or (done == count and words):
                return
            if (count - done) * 2 - length > len(seq) - t - 1:
                return
            if state not in new or new[state][0] > value[0]:
                new[state] = value

        for (done, total, words, length), (cost, lines, part) in states.items():
            drop = (
                180
                if t in (0, len(seq) - 1)
                else (70 if j == 0 else 45 if j == 1 else 5)
            )
            keep((done, total, words, length), (cost + drop, lines, part))
            if sentence in part or words + n > 26 or done >= count:
                continue
            full = part + (sentence,)
            if length < 2:
                keep((done, total + n, words + n, length + 1), (cost, lines, full))
            if length >= 1 and words + n >= 13:
                score = cost + (words + n - 19.5) ** 2 + abs(i - done) * 6
                keep(
                    (done + 1, total + n, 0, 0), (score, lines + (" ".join(full),), ())
                )
        states = new
    valid = [
        (score + (size - count * 19.5) ** 2, lines)
        for (done, size, words, length), (score, lines, _) in states.items()
        if done == count and low <= size <= high
    ]
    if not valid:
        raise ValueError(f"Cần {low}–{high} tiếng trong {count} cụm")
    return list(min(valid)[1])


def word_times(text, stream):
    """Return time anchors in reference order even if the CTC drops a word."""
    words = []
    new = True
    for frame, token, _ in (stream or {}).get("vi", []):
        if token == "|":
            new = True
        elif new:
            words.append([token, frame * 0.02])
            new = False
        else:
            words[-1][0] += token
    ref = clean(text)
    mapping = list(range(len(ref)))
    for i, a, b in reversed(edits(ref, [w[0] for w in words])):
        if not a:
            mapping.insert(i, None)
        elif not b:
            del mapping[i]
    return {i: t for i, (_, t) in zip(mapping, words, strict=True) if i is not None}


def analyze(x, text, stream=None):
    """Detect gaps by energy, then classify by aligned punctuation."""
    blocks = len(x) // 240
    if blocks < 10:
        raise ValueError("Đoạn đọc quá ngắn")
    rms = np.sqrt(np.mean(x[: blocks * 240].reshape(-1, 240) ** 2, axis=1))
    mask = rms > max(0.0035, np.percentile(rms, 90) * 0.074)
    ids = np.flatnonzero(np.convolve(mask.astype(int), np.ones(5), "same") >= 3)
    if not len(ids):
        raise ValueError("Đoạn đọc im lặng")
    start, end = ids[0].item() * 0.01, (ids[-1].item() + 1) * 0.01
    spans = [
        ((int(ids[i]) + 1) * 0.01, int(ids[i + 1]) * 0.01)
        for i in np.flatnonzero(np.diff(ids) >= 15)
    ]
    parts = sentences(text)
    count = len(clean(text))
    times = word_times(text, stream)
    stops = np.cumsum([len(clean(s)) for s in parts])[:-1].tolist()
    commas = {len(clean(text[: m.end()])) for m in re.finditer("[,;:…]", text)}

    def anchor(n):
        return times.get(n, start + (end - start) * n / max(1, count))

    gaps = []
    voice_seconds = end - start - sum(b - a for a, b in spans)
    elapsed_quiet = 0.0
    for a, b in spans:
        next_word = (
            min(times, key=lambda i: abs(times[i] - b))
            if times
            else round((a - start - elapsed_quiet) * count / max(0.01, voice_seconds))
        )
        elapsed_quiet += b - a
        if next_word in stops and (not times or abs(anchor(next_word) - b) < 0.34):
            kind = "sentence"
        elif next_word in commas:
            kind = "clause"
        else:
            kind = "inside"
        gaps.append(
            dict(start=round(a, 3), end=round(b, 3), kind=kind, index=next_word)
        )
    cuts = []
    for n in stops:
        boundary = next(
            (g for g in gaps if g["index"] == n and g["kind"] == "sentence"), None
        )
        cuts.append(
            (boundary["start"] + boundary["end"]) / 2 if boundary else anchor(n)
        )
    return dict(start=start, end=end, parts=parts, cuts=cuts, gaps=gaps, words=count)


def rating(info, final=False):
    """Heuristic naturalness score, separate from recognition accuracy."""
    gaps = info["gaps"]
    duration = info["end"] - info["start"] - sum(g["end"] - g["start"] for g in gaps)
    rate = info["words"] / max(0.1, duration)
    wrong = [g for g in gaps if g["kind"] == "inside" and g["end"] - g["start"] > 0.24]
    missing = max(
        0, len(info["parts"]) - 1 - sum(g["kind"] == "sentence" for g in gaps)
    )
    penalty = (
        12 * len(wrong)
        + 5 * missing
        + sum(20 * max(0, g["end"] - g["start"] - 0.55) for g in gaps)
    )
    penalty += min(32, 10 * abs(rate - (5.15 if final else 3.85)))
    return dict(
        score=round(max(0.0, 100 - penalty), 1),
        rate=round(rate, 2),
        misplaced=wrong,
        missing=missing,
    )


def register(path, x, text, stream, row, final=False):
    from .continuity import profile

    try:
        info = analyze(x, text, stream)
    except ValueError:
        row["review"] = row["retry"] = True
        row["acoustic"].append("Không đo được nhịp kể")
        return
    row["profile"] = info["profile"] = profile(x, info)
    session.get()[str(path)] = info
    row["rhythm"] = rating(info, final)
    if final and row["rhythm"]["misplaced"]:
        row["review"] = row["retry"] = True
        row["reasons"].append("Ngắt dài giữa cụm từ")


def tempo(text):
    # Let a question or conclusion breathe. Longer action phrases move faster.
    words = clean(text)
    if text.endswith("?") or words[:2] in (
        ["hóa", "ra"],
        ["vì", "vậy"],
        ["cuối", "cùng"],
    ):
        return 0.94
    if words[:1] in (["nhưng"], ["bỗng"], ["rồi"], ["ngay"]) or len(words) > 11:
        return 1.055
    return 1.0


def budgets(paths, seconds):
    infos = [session.get()[str(p)] for p in paths]
    weights = []
    for data in infos:
        spoken = (
            data["end"]
            - data["start"]
            - sum(g["end"] - g["start"] for g in data["gaps"])
        )
        target = sum(len(clean(s)) / tempo(s) for s in data["parts"]) / 5.15
        weights.append(0.7 * target + 0.3 * spoken / 1.36 + 0.3 * len(data["parts"]))
    edges = np.rint(np.cumsum(weights) * seconds * 30 / sum(weights)).astype(int)
    return np.diff(edges, prepend=0).tolist()


def paced_audio(x, info, frames, ff):
    # All cuts are inside a measured quiet interval. Never cut at an estimated word time.
    plan = info.get("delivery")

    def settings(index):
        return plan[min(index, len(plan) - 1)] if plan else {}

    begin = max(0, round((info["start"] - 0.048) * RATE))
    end = min(len(x), round((info["end"] + 0.055) * RATE))
    sections = []
    pieces = []
    sentence = 0
    for g in info["gaps"]:
        a, b = round(g["start"] * RATE), round(g["end"] * RATE)
        if g["kind"] == "sentence":
            pieces.append(x[begin : a + 720])
            sections.append(
                (
                    np.concatenate(pieces),
                    tempo(info["parts"][sentence]) * settings(sentence).get("pace", 1),
                    settings(sentence).get(
                        "gap", 0.32 if info["parts"][sentence].endswith("?") else 0.27
                    ),
                )
            )
            begin = b - 720
            pieces = []
            sentence = min(sentence + 1, len(info["parts"]) - 1)
        elif g["kind"] == "inside" and b - a >= 0.20 * RATE:
            pieces.extend([x[begin : a + 720], np.zeros(600, dtype=x.dtype)])
            begin = b - 720
        elif b - a > 0.35 * RATE:
            pieces.append(x[begin : a + 2640])
            begin = b - 2640
    pieces.append(x[begin:end])
    sections.append(
        (
            np.concatenate(pieces),
            tempo(info["parts"][sentence]) * settings(sentence).get("pace", 1),
            0.0,
        )
    )
    total = frames * 800
    pause = sum(g for _, _, g in sections)
    available = total - round(((0.23 if plan else 0.29) + pause) * RATE)
    if available <= 0:
        raise ValueError("Thiếu thời lượng lời đọc")
    weight = sum(len(v) / pace for v, pace, _ in sections)
    lead = 2400 if plan else 3000
    chunks = [np.zeros(lead, dtype=np.float32)]
    cuts = []
    for j, (v, pace, gap) in enumerate(sections):
        speed = weight * pace / available
        if not 0.55 <= speed <= 2.15:
            raise ValueError("Tốc độ ngoài dải nhịp kể")
        # Small pitch offsets preserve the relative tonal contour within each syllable.
        setting = settings(j)
        hz = round(RATE * 2 ** (setting.get("pitch", 0) / 12))
        filters = f"atempo={speed:.6f}"
        if hz != RATE:
            filters = f"asetrate={hz},aresample={RATE},atempo={speed*RATE/hz:.6f}"
        y = subprocess.check_output(
            ff
            + [
                "-f",
                "f32le",
                "-ar",
                "24000",
                "-ac",
                "1",
                "-i",
                "-",
                "-af",
                filters,
                "-f",
                "f32le",
                "-",
            ],
            input=v.astype("<f4").tobytes(),
        )
        audio = np.frombuffer(y, "<f4").copy()
        if len(audio) < 240:
            raise ValueError("Đoạn giọng quá ngắn")
        audio[:120] *= np.linspace(0, 1, 120)
        audio[-120:] *= np.linspace(1, 0, 120)
        if plan:
            audio *= 10 ** (setting["gain"] / 20)
            if "beat" in setting:
                # A gradual swell toward the stressed phrase, with no hard gain jumps.
                u = np.linspace(0, 1, len(audio))
                peak = 1.65 if setting["focus"] else 1.05
                envelope = np.exp(-0.5 * ((u - setting["beat"]) / 0.13) ** 2)
                audio *= 10 ** ((peak * envelope - 0.35) / 20)
            elif setting["focus"]:
                # Smooth emphasis on the opening beat, never a step in the waveform.
                u = np.arange(len(audio)) / RATE
                audio *= 1 + 0.13 * np.exp(-(((u - 0.20) / 0.14) ** 2))
        chunks.append(audio)
        if gap:
            cuts.append((sum(map(len, chunks)) / RATE + gap / 2))
            chunks.append(np.zeros(round(gap * RATE), dtype=np.float32))
    data = np.concatenate(chunks)
    if len(data) > total:
        raise ValueError("Lời kể vượt quá số khung hình")
    data *= min(
        0.097
        * (10 ** (np.mean([s["gain"] for s in plan]) / 20) if plan else 1)
        / max(1e-6, np.sqrt(np.mean(data**2))),
        0.89 / max(1e-6, np.max(abs(data))),
    )
    if len(cuts) != len(info["cuts"]):
        cuts = [
            lead / RATE
            + (c - info["start"])
            / max(0.01, info["end"] - info["start"])
            * (total / RATE - (0.23 if plan else 0.29))
            for c in info["cuts"]
        ]
    return np.pad(data, (0, total - len(data))), cuts


def fit(path, x, frames, cache, ff, key, digest):
    info = session.get()[str(path)]
    if frames is None:
        frames = round((info["words"] / 5.15 + 0.31 * len(info["parts"])) * 30)
    dest = cache / (
        key("review-B", digest(Path(__file__)), digest(path), frames, info) + ".wav"
    )
    side = dest.with_suffix(".timing.json")
    if not dest.exists() or not side.exists():
        audio, cuts = paced_audio(x, info, frames, ff)
        with wave.open(str(dest), "wb") as w:
            w.setparams((1, 2, 24000, 0, "NONE", ""))
            w.writeframes((np.clip(audio, -0.98, 0.98) * 32767).astype("<i2").tobytes())
        import json

        side.write_text(
            json.dumps(dict(parts=info["parts"], cuts=cuts), ensure_ascii=False), "utf8"
        )
    return dest, frames
