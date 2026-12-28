"""Prosody measurements for Vietnamese narration. No speaker or emotion classifier."""

import math
from pathlib import Path
import wave
import numpy as np
from .comparison import clean
from . import review


def profile(x, info):
    # 40 ms frames every 15 ms. Use only periodic frames for F0.
    rate = review.RATE
    x = x[round(info["start"] * rate) : round(info["end"] * rate) : 2]
    if len(x) < 480:
        return {}
    frames = np.lib.stride_tricks.sliding_window_view(x, 480)[::180].astype(float)
    frames -= frames.mean(1, keepdims=True)
    rms = np.sqrt(np.mean(frames**2, axis=1))
    valid = rms > max(0.004, np.percentile(rms, 85) * 0.24)
    if not valid.any():
        return {}
    a = frames[valid]
    corr = np.fft.irfft(abs(np.fft.rfft(a, 1024)) ** 2, 1024)
    corr = corr[:, 28:154] / np.maximum(corr[:, :1], 1e-8)
    peaks = np.argmax(corr, axis=1)
    pitch = 12000 / (28 + peaks)
    pitch = pitch[corr.max(1) > 0.43]
    if len(pitch) < 6:
        return {}
    db = 20 * np.log10(rms[valid])
    n = min(24, len(pitch) // 2)

    def med(y):
        return round(float(np.median(y)), 2)

    # Compare broad spectral balance on voiced frames, independent of gain.
    power = abs(np.fft.rfft(a * np.hanning(480), 512)) ** 2
    bands = np.stack([power[:, lo:hi].sum(1) for lo, hi in
                      ((5, 15), (15, 32), (32, 64), (64, 128), (128, 224))], axis=1)
    balance = 10 * np.log10((bands + 1e-10) / (bands.sum(1, keepdims=True) + 1e-9))
    return dict(
        balance=np.median(balance, axis=0).round(2).tolist(),
        hz=med(pitch),
        head=med(pitch[:n]),
        tail=med(pitch[-n:]),
        db=med(db),
        head_db=med(db[:24]),
        tail_db=med(db[-24:]),
        rate=review.rating(info)["rate"],
    )


def transition(a, b):
    if not a or not b:
        return dict(cost=1.0, flags=["Thiếu mẫu hữu thanh"])
    pitch = round(12 * math.log2(b["head"] / a["tail"]), 2)
    level = round(b["head_db"] - a["tail_db"], 2)
    pace = round(b["rate"] - a["rate"], 2)
    flags = [
        s
        for s, v, t in (
            ("Cao độ", pitch, 4.5),
            ("Âm lượng", level, 5),
            ("Tốc độ", pace, 1.15),
        )
        if abs(v) > t
    ]
    cost = 0.45 * abs(pitch) + 0.28 * abs(level) + 1.35 * abs(pace) + 2 * len(flags)
    return dict(semitones=pitch, db=level, rate=pace, flags=flags, cost=round(cost, 2))


def color_distance(a, b):
    if not a or not b or not a.get("balance") or not b.get("balance"):
        return 0.0
    tone = abs(12 * math.log2(a["hz"] / b["hz"]))
    spectrum = np.mean(np.abs(np.subtract(a["balance"], b["balance"])))
    return float(2 * tone + spectrum)


def direction(info, previous, index, count, *, stable=False, expressive=False):
    # A bounded correction carries the preceding cadence across scene cuts.
    own = info.get("profile", {})
    delta = transition(previous, own) if previous and own else {}
    shift = max(-1.15, min(1.15, -0.36 * delta.get("semitones", 0)))
    level = max(-1.3, min(1.3, -0.3 * delta.get("db", 0)))
    parts = info["parts"]
    plan = []
    for j, s in enumerate(parts):
        w = clean(s)
        question = s.endswith("?")
        turn = bool(
            w and w[0] in ("nhưng", "bỗng", "đột", "chợt", "hóa", "rồi", "ngay", "bất")
        )
        finish = index == count - 1 and j == len(parts) - 1
        intro = index == 0 and j == 0
        reveal = index == count - 2 and j == 0 and count >= 4
        lead_in = index == count - 1 and j == len(parts) - 2
        focus = finish or turn or intro or reveal or s.endswith("!")
        pitch = 0.42 if question else -0.48 if finish else 0.32 if focus else 0
        plan.append(
            dict(
                pitch=0 if stable else round(pitch + (shift if j == 0 else 0), 2),
                gain=(0.35 if focus else 0) if stable else round(
                    (level if j == 0 else 0)
                    + (1.15 if finish else 0.9 if focus else 0),
                    2,
                ),
                pace=0.90 if finish else 0.94 if question or reveal else 1.04 if turn else 1,
                gap=0.31 if lead_in or question else 0.26 if reveal else 0.18 if turn else 0.21,
                focus=focus,
            )
        )
        if expressive:
            # Keep tonal contours within a phrase. Give the hook room,
            # build momentum through the middle and land the conclusion.
            detail = j == 0 and not (intro or reveal)
            plan[-1].update(
                pitch=0.55 if question else -0.42 if finish else 0.34 if focus else 0.14 if detail else -0.08,
                gain=1.05 if focus else 0.35 if detail else -0.18,
                pace=0.91 if finish else 0.94 if question else 0.97 if detail or reveal else 1.04,
                gap=0.33 if question or lead_in else 0.26 if detail or reveal else 0.16,
                beat=0.62 if question else 0.71 if finish or detail else 0.48,
            )
    return plan


def select(groups):
    """Globally minimize boundary changes after guarding speech and transcript quality."""
    profiles = [q["profile"] for group in groups for _, _, q, _ in group
                if q.get("profile", {}).get("balance") and not q.get("acoustic")]
    center = None
    if profiles:
        center = dict(hz=np.median([p["hz"] for p in profiles]),
                      balance=np.median([p["balance"] for p in profiles], axis=0).tolist())
    costs = []
    links = []
    for i, group in enumerate(groups):
        here = []
        prev = []
        for _, p, q, t in group:
            guard = int(bool(q.get("acoustic") or t.get("acoustic")))
            unverified = int(bool(q["review"] or t["review"]))
            errors = q["errors"] + 2 * t["errors"]
            flags = sum(len(o.get("phones", {}).get("flags", [])) for o in (q, t))
            penalty = (
                flags * 6.0 + (100 - t.get("rhythm", {}).get("score", 100)) * 0.075
            )
            if "similarity" in q:
                from .profiles import MIN_SIMILARITY
                score = min(q["similarity"], t.get("similarity", q["similarity"]))
                guard += int(score < MIN_SIMILARITY)
                penalty += 35 * (1 - score)
            candidates = []
            for k, prior in enumerate(costs if i else [(0, 0, 0, 0)]):
                cost = penalty + 1.8 * color_distance(center, q.get("profile"))
                if i:
                    before = groups[i - 1][k]
                    change = transition(before[3].get("profile"), t.get("profile"))
                    cost += color_distance(before[2].get("profile"), q.get("profile"))
                    cost += change["cost"] + 3 * len(change["flags"])
                    if q.get("continuous") and q.get("continuous") == before[2].get(
                        "continuous"
                    ):
                        cost -= 19.0
                candidates.append(
                    (
                        prior[0] + guard,
                        prior[1] + int(bool(q.get("confirmed") or t.get("confirmed"))),
                        prior[2] + errors,
                        prior[3] + cost + 1.5 * unverified,
                    )
                )
            k = min(range(len(candidates)), key=candidates.__getitem__)
            here.append(candidates[k])
            prev.append(k)
        costs = here
        links.append(prev)
    k = min(range(len(costs)), key=costs.__getitem__)
    path = []
    for prev in reversed(links):
        path.append(k)
        k = prev[k]
    return path[::-1]


def split_take(x, lines, stream):
    """Accept only verified word boundaries with a real valley in energy."""
    text = " ".join(lines)
    info = review.analyze(x, text, stream)
    anchors = review.word_times(text, stream)
    marks = [0]
    counts = [len(clean(s)) for s in lines]
    for pos in np.cumsum(counts)[:-1]:
        candidates = [
            g
            for g in info["gaps"]
            if g["kind"] == "sentence"
            and g["index"] == pos
            and pos in anchors
            and abs(g["end"] - anchors[pos]) < 0.22
        ]
        if len(candidates) != 1:
            raise ValueError("Không chắc điểm tách lời")
        g = candidates[0]
        marks.append(round((g["start"] + g["end"]) * 0.5 * review.RATE))
    marks.append(len(x))
    clips = [x[a:b] for a, b in zip(marks, marks[1:])]
    if any(
        not 1.8 < n * review.RATE / max(1, len(c)) < 7 for n, c in zip(counts, clips)
    ):
        raise ValueError("Độ dài câu bất thường")
    return clips


def continuous(lines, speaker, worker, cache, key, digest, voice_path, samples):
    if len(lines) < 2:
        return {}
    starts = (
        list(range(len(lines) - 1))
        if speaker.startswith(("v3:", "f5:"))
        else list(range(0, len(lines) - 1, 2))
    )
    if len(lines) % 2 and len(lines) - 2 not in starts:
        starts.append(len(lines) - 2)
    groups = [(i, lines[i : i + 2]) for i in starts]
    if speaker.startswith("v3:") and len(lines) >= 6:
        # Two longer spans for a 30s story, with overlapping pairs as fallbacks.
        groups += [(i, lines[i:i+3]) for i in range(0, len(lines)-2, 3)]
    # Repeat non-overlapping pairs to avoid patching a good phrase into a
    # different recording when only its neighbour failed recognition.
    repeats = [(i, lines[i:i+2]) for i in range(0, len(lines)-1, 2)] if (
        speaker.startswith("v3:") and len(lines) >= 6
    ) else []
    jobs = []
    takes = []
    for index, (i, group) in enumerate(groups + repeats * 2):
        text = " ".join(group)
        if len(clean(text)) > (72 if len(group) == 3 else 56):
            continue
        version = "long-v2" if speaker.startswith("v3:") else "long-v1"
        if index >= len(groups):
            version += f"-retry-{index}"
        name = key(version, speaker, group, digest(voice_path))
        path = cache / (name + ".wav")
        if not path.exists():
            jobs.append([text, str(path), speaker])
        takes.append((i, group, path))
    if jobs:
        for offset in range(0, len(jobs), 8):
            worker("long_voice", jobs[offset:offset+8], 419)
    if not takes:
        return {}
    streams = worker("phones", [str(p) for _, _, p in takes])
    result = {}
    for (i, group, path), stream in zip(takes, streams, strict=True):
        try:
            parts = split_take(samples(path), group, stream)
        except ValueError as exc:
            print("SKIP long take", i, str(exc), flush=True)
            continue
        for offset, x in enumerate(parts):
            part = cache / (
                key("part", digest(path), digest(Path(__file__)), offset) + ".wav"
            )
            with wave.open(str(part), "wb") as f:
                f.setparams((1, 2, review.RATE, 0, "NONE", ""))
                f.writeframes(
                    (np.clip(x, -1, 1) * 32768)
                    .clip(-32768, 32767)
                    .astype("<i2")
                    .tobytes()
                )
            result.setdefault(i + offset, []).append((part, path.stem))
    print("CONTINUOUS", len(result), "of", len(lines), flush=True)
    return result
