"""Picture defects measured from the decoded video.

One decode at 320 pixels on the long side feeds every check. A 40 s 1080x1920
clip takes about 7 s. Levels are 0-255 luma, in blocks of 10x10 analysis pixels.

Calibration: synthetic 360x640 clips at 30 fps, x264 CRF 20. "Clean" is the worst
value over a parallax pan, slow ambient motion, dark deep sea, grain and an
ordinary shot; "defect" is the weakest synthetic defect that has to be found.

    check         measure                             clean    limit   defect
    black         99.5th percentile of luma             111       24        0
    frozen        strongest block change               0.91     0.35     0.27
    duplicate     change / usual change                0.39     0.20     0.05
    flicker       common change per frame, reversing   0.29*    0.7+      3.4
    jitter        px per frame around the path, 1080    1.5*     1.5      3.7
    pop           block change / its surroundings       0.9       4        24
    slideshow     blocks with their own motion         3.5%     0.7%     0.0%
    loop seam     seam / usual change                   1.4        3       8.9

* A single excursion; six reversals within one second are needed as well.
+ Or 0.8% of the mean luma, if higher.

Four finished stock-footage videos were also measured. The repeated frames of
24 and 25 fps clips converted to 30, a two-frame orphan shot and a pan over a
photo were found; the last one only with the caption area in `ignore`.

Known limits:

* Freeze has the thinnest margin (0.27 / 0.35 / 0.91): extremely slow movement
  can count as frozen. At CRF 30 the encoder removes 2% flicker and sub-pixel
  jitter, so check a high-quality file.
* Captions count as subject motion and as small pops. Pass their area in
  `ignore`; HUD positions are taken from the storyboard.
* Coarse grain over a zoomed still can hide the slideshow. Layers of a photo
  that slide against each other (2.5D) count as subject motion.
* On plain backgrounds (under 30% textured blocks) a camera cannot be told from
  a subject, so no slideshow is reported there.
* Deliberate one-frame effects such as impact flashes are reported as pops.
* A shift counts as shaking only if undoing it removes 30% of the change. A shaken
  picture leaves 16-53%; light shafts drifting through open water leave 79-107%.
"""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from app.creative.contracts import Finding, Storyboard
from app.creative.quality import media

LONG = 320  # Analysis size of the long side; the short side follows the aspect.
BLOCK = 10
BASELINE = 0.4  # Seconds between the two frames of a camera/subject measurement.
STEP = 0.2

BLACK_LEVEL = 24  # 99.5th percentile of luma, 0-255.
PURE_BLACK = 12
BLACK_SECONDS = 0.1
FREEZE_LEVEL = 0.35  # Strongest block change, 0-255.
FREEZE_SECONDS = 0.5
DUPLICATE_RATIO = 0.2
CUT_LEVEL = 10
CUT_RATIO = 4
POP_LEVEL = 8
POP_RATIO = 4
POP_BLOCKS = 4
FLICKER_LEVEL = 0.7
FLICKER_SHARE = 0.008
FLICKER_REVERSALS = 6  # In one second.
STROBE_LEVEL = 25
JITTER_PIXELS = 1.5  # Per frame, on a 1080-pixel short side.
JITTER_REVERSALS = 6
JITTER_EXPLAINED = 0.7  # Share of the change left after undoing the shift.
CAMERA_SPEED = 0.35  # Percent of the short side per second.
SUBJECT_AREA = 0.007
STILL_SHARE = 0.7
TEXTURED_SHARE = 0.3  # Below this a camera cannot be told from a subject.
RESIDUAL_LEVEL = 1.5
RESIDUAL_PIXELS = 0.2
BURNT_SHARE = 0.04
SHOULDER_RATIO = 0.25
SEAM_RATIO = 3
SEAM_LEVEL = 4


# --- registration ----------------------------------------------------------


def _blur(image: np.ndarray) -> np.ndarray:
    for axis in (0, 1):
        pad = [(1, 1) if a == axis else (0, 0) for a in range(2)]
        p = np.pad(image, pad, mode="edge")
        a, b, c = (
            p.take(range(k, k + image.shape[axis]), axis=axis) for k in range(3)
        )
        image = (a + 2 * b + c) / 4
    return image


def _half(image: np.ndarray) -> np.ndarray:
    h, w = (n // 2 * 2 for n in image.shape)
    x = image[:h, :w]
    return (x[::2, ::2] + x[1::2, ::2] + x[::2, 1::2] + x[1::2, 1::2]) / 4


def _warp(image, x, y):
    """Bilinear samples and whether each one lies inside the picture."""
    h, w = image.shape
    inside = (x >= 0) & (x <= w - 1) & (y >= 0) & (y <= h - 1)
    x, y = np.clip(x, 0, w - 1.001), np.clip(y, 0, h - 1.001)
    i, j = x.astype(np.int32), y.astype(np.int32)
    u, v = x - i, y - j
    flat, k = image.ravel(), j * w + i
    top = flat[k] * (1 - u) + flat[k + 1] * u
    low = flat[k + w] * (1 - u) + flat[k + w + 1] * u
    return top * (1 - v) + low * v, inside


def phase_shift(a: np.ndarray, b: np.ndarray) -> tuple[float, float]:
    """Translation (x, y) such that b(p) is close to a(p + shift)."""
    h, w = a.shape
    window = np.hanning(h)[:, None] * np.hanning(w)[None]
    fa, fb = (np.fft.rfft2((x - x.mean()) * window) for x in (a, b))
    cross = fa * np.conj(fb)
    surface = np.fft.irfft2(cross / (np.abs(cross) + 1e-3 * np.abs(cross).max() + 1e-9),
                            s=a.shape)
    y, x = np.unravel_index(np.argmax(surface), surface.shape)

    def refine(line, k):
        left, mid, right = line[k - 1], line[k], line[(k + 1) % len(line)]
        bend = left - 2 * mid + right
        return k + (0.5 * (left - right) / bend if bend < 0 else 0)

    fx, fy = refine(surface[y], x), refine(surface[:, x], y)
    return (float(fx - w if fx > w / 2 else fx), float(fy - h if fy > h / 2 else fy))


@dataclass
class Fit:
    """b(p) = gain * a(p + shift + zoom * p + turn * perp(p)) + offset."""

    shift: tuple[float, float]
    zoom: float = 0.0
    turn: float = 0.0
    gain: float = 1.0
    offset: float = 0.0
    reliable: bool = True


def _grid(shape):
    h, w = shape
    y, x = np.mgrid[:h, :w].astype(np.float32)
    return x, y, x - (w - 1) / 2, y - (h - 1) / 2


def _refine(a, b, p, zooming, rounds):
    """Robust Gauss-Newton. A moving subject is down-weighted as an outlier."""
    x, y, cx, cy = _grid(a.shape)
    used = [0, 1, 2, 3, 4, 5] if zooming else [0, 1, 4, 5]
    reliable = False
    for _ in range(rounds):
        moved, inside = _warp(
            a, x + p[0] + p[2] * cx - p[3] * cy, y + p[1] + p[2] * cy + p[3] * cx
        )
        gy, gx = np.gradient(moved)
        error = b - p[4] * moved - p[5]
        size = np.abs(error)
        scale = max(1.0, 2.0 * float(np.median(size[inside])) if inside.any() else 1.0)
        weight = inside / (1 + (size / scale) ** 2) ** 2
        columns = [gx, gy, gx * cx + gy * cy, gy * cx - gx * cy, moved,
                   np.ones_like(moved)]
        m = np.stack([columns[k][::2, ::2].ravel() for k in used], 1)
        w = weight[::2, ::2].ravel()
        if w.sum() < 50:
            break
        normal = (m * w[:, None]).T @ m
        texture = np.linalg.eigvalsh(normal[:2, :2] / w.sum())[0]
        reliable = bool(texture > 0.02)
        if not reliable:
            break
        ridge = np.diag(np.diag(normal) * 1e-4 + 1e-6)
        step = np.linalg.solve(normal + ridge, m.T @ (w * error[::2, ::2].ravel()))
        for k, value in zip(used, step):
            p[k] += value
        p[2:4] = np.clip(p[2:4], -0.4, 0.4)
        p[4] = min(4.0, max(0.25, p[4]))
        if np.abs(step[:2]).max() < 0.004 and (
            not zooming or np.abs(step[2:4]).max() < 0.004 / max(a.shape)
        ):
            break
    return p, reliable


def register(a: np.ndarray, b: np.ndarray, zooming: bool = True) -> Fit:
    """Fit camera motion between two luma frames, coarse to fine."""
    levels = [(_blur(a), _blur(b))]
    while max(levels[-1][0].shape) > 100:
        levels.append(tuple(_blur(_half(x)) for x in levels[-1]))
    p = np.array([0, 0, 0, 0, 1, 0], dtype=np.float64)
    coarse_a, coarse_b = levels[-1]
    shift = phase_shift(coarse_a, coarse_b)
    x, y, *_ = _grid(coarse_a.shape)
    moved, inside = _warp(coarse_a, x + shift[0], y + shift[1])
    if inside.mean() > 0.4 and np.median(np.abs(moved - coarse_b)[inside]) < np.median(
        np.abs(coarse_a - coarse_b)
    ):
        p[:2] = shift
    reliable = False
    for k, (one, two) in enumerate(reversed(levels)):
        if k:
            p[:2] *= 2
        p, reliable = _refine(one, two, p, zooming, 12 if k == 0 else 6)
        if not reliable:
            return Fit((0.0, 0.0), reliable=False)
    return Fit((float(p[0]), float(p[1])), *(float(v) for v in p[2:]), reliable=True)


# --- measurement -----------------------------------------------------------


def _blocks(image: np.ndarray) -> np.ndarray:
    rows, cols = (n // BLOCK for n in image.shape)
    x = image[: rows * BLOCK, : cols * BLOCK]
    return x.reshape(rows, BLOCK, cols, BLOCK).mean(axis=(1, 3))


@dataclass
class Pair:
    """Camera and subject motion between two frames of one shot."""

    first: int
    last: int
    fit: Fit
    speed: float  # Camera, percent of the short side per second.
    active: np.ndarray  # Residual over its tolerance per block; above 1 moves.
    overlay: np.ndarray  # Blocks fixed to the screen while the camera moves.
    valid: np.ndarray
    known: bool  # False on plain backgrounds, where the camera is ambiguous.


@dataclass
class Track:
    fps: float
    width: int
    height: int
    luma: np.ndarray  # Mean per frame.
    bright: np.ndarray  # 99.5th percentile per frame.
    black: np.ndarray  # Share of pixels at the floor.
    white: np.ndarray  # Share with every channel at the ceiling.
    shoulder: np.ndarray  # Share just under the ceiling.
    change: np.ndarray  # Frame, row, column: mean absolute change.
    signed: np.ndarray  # The same with its sign.
    shift: np.ndarray  # Pixels at a 1080 short side, from the previous frame.
    moved: np.ndarray  # Whether that shift explains how the picture changed.
    pairs: list[Pair]
    seam: np.ndarray  # Block change from the last frame to the first.

    def __len__(self):
        return len(self.luma)


def _explains(fit: Fit, a, b) -> bool:
    """Whether undoing the shift removes much of the change between two frames."""
    x, y, *_ = _grid(a.shape)
    fa, fb = _blur(a), _blur(b)
    moved, inside = _warp(fa, x + fit.shift[0], y + fit.shift[1])
    left, whole = (np.abs(fit.gain * one + fit.offset - fb)[inside].mean()
                   for one in (moved, fa))
    return bool(left <= JITTER_EXPLAINED * whole)


def _compare(a, b, first, last, fps) -> Pair:
    fit = register(a, b)
    x, y, cx, cy = _grid(a.shape)
    fa, fb = _blur(a), _blur(b)
    dx = fit.shift[0] + fit.zoom * cx - fit.turn * cy
    dy = fit.shift[1] + fit.zoom * cy + fit.turn * cx
    moved, inside = _warp(fa, x + dx, y + dy)
    moved = fit.gain * moved + fit.offset
    gy, gx = np.gradient(moved)
    detail = _blocks(np.hypot(gx, gy))
    # Averaging the signed error first cancels grain but keeps moving shapes.
    residual = _blocks(np.abs(_blur(_blur((fb - moved) * inside))))
    still = _blocks(np.abs(_blur(_blur(fit.gain * fa + fit.offset - fb))))
    tolerance = RESIDUAL_LEVEL + RESIDUAL_PIXELS * detail
    known = fit.reliable and float(np.mean(detail > 0.4)) >= TEXTURED_SHARE
    if not known:
        residual, inside, dx, dy = still, np.ones_like(inside), dx * 0, dy * 0
    active = residual / tolerance
    span = (last - first) / fps
    speed = float(np.sqrt(np.mean(dx**2 + dy**2))) / min(a.shape) * 100 / span
    fixed = (still < 0.5 * RESIDUAL_LEVEL) & (active > 1)
    return Pair(first, last, fit, speed, active, fixed, _blocks(inside * 1.0) > 0.9,
                known)


def measure(video: str | Path) -> Track:
    """Decode once and keep only per-frame numbers."""
    info = media.probe(video)
    if not (stream := info["video"]) or not stream["fps"]:
        raise media.MediaError("The file has no video stream")
    fps = float(stream["fps"])
    ratio = LONG / max(stream["width"], stream["height"])
    w, h = (max(4 * BLOCK, round(stream[k] * ratio / BLOCK) * BLOCK)
            for k in ("width", "height"))
    gap, step = max(1, round(BASELINE * fps)), max(1, round(STEP * fps))
    past: deque[np.ndarray] = deque(maxlen=gap + 1)
    rows: list[tuple] = []
    change, signed, shifts, explained, pairs = [], [], [], [], []
    opening = small = None
    weights = np.array([0.2126, 0.7152, 0.0722], np.float32)
    for n, rgb in enumerate(media.frames(video, stream["fps"], w, h)):
        gray = rgb.astype(np.float32) @ weights
        low = rgb.min(axis=2)
        rows.append((
            gray.mean(), np.percentile(gray, 99.5), np.mean(gray < 6),
            np.mean(low >= 251), np.mean((gray >= 215) & (low < 251)),
        ))
        tiny = _half(gray)
        if past:
            delta = gray - past[-1]
            change.append(_blocks(np.abs(delta)))
            signed.append(_blocks(delta))
            fit = None
            if change[-1].max() >= FREEZE_LEVEL:
                fit = register(small, tiny, zooming=False)
            moved = fit.shift if fit and fit.reliable else (0.0, 0.0)
            shifts.append([v * 1080 / min(tiny.shape) for v in moved])
            explained.append(any(moved) and _explains(fit, small, tiny))
        else:
            opening = gray
        past.append(gray)
        small = tiny
        if len(past) == gap + 1 and (n - gap) % step == 0:
            pairs.append(_compare(past[0], gray, n - gap, n, fps))
    if not rows:
        raise media.MediaError("No frame could be decoded")
    empty = np.zeros((1, h // BLOCK, w // BLOCK), np.float32)
    table = np.array(rows).T
    return Track(
        fps, stream["width"], stream["height"], *table,
        np.concatenate([empty, np.array(change, np.float32).reshape(-1, *empty.shape[1:])]),
        np.concatenate([empty, np.array(signed, np.float32).reshape(-1, *empty.shape[1:])]),
        np.array([[0, 0], *shifts], float), np.array([False, *explained]), pairs,
        _blocks(np.abs(past[-1] - opening)),
    )


# --- detection -------------------------------------------------------------


@dataclass
class ShotRange:
    id: str
    first: int
    last: int  # Exclusive.
    mask: np.ndarray = field(repr=False)  # Blocks that count; HUD is left out.


def _runs(flags) -> list[tuple[int, int]]:
    edges = np.flatnonzero(np.diff(np.r_[False, np.asarray(flags, bool), False].astype(int)))
    return [(int(a), int(b)) for a, b in edges.reshape(-1, 2)]


def _around(values, i, radius, first, last):
    """Neighbours of frame i inside one shot, without i."""
    lo, hi = max(first + 1, i - radius), min(last, i + radius + 1)
    return np.r_[values[lo:i], values[i + 1 : hi]]


def _strongest(change, mask, count=6):
    """Mean of the strongest blocks, so a small subject is not averaged away."""
    flat = np.where(mask, change, 0).reshape(len(change), -1)
    count = min(count, flat.shape[1])
    return np.partition(flat, -count, axis=1)[:, -count:].mean(axis=1)


def _spread(blocks, reach=2):
    """Largest value within `reach` blocks."""
    p = np.pad(blocks, reach)
    return np.lib.stride_tricks.sliding_window_view(p, (2 * reach + 1,) * 2).max(axis=(2, 3))


def find_cuts(track: Track) -> list[int]:
    """First frame of every shot after the first, for hard cuts only."""
    mean = track.change.mean(axis=(1, 2))
    wide = np.mean(track.change > np.maximum(3, 0.08 * track.luma)[:, None, None],
                   axis=(1, 2))
    cuts = []
    for i in range(1, len(track)):
        near = _around(mean, i, 6, 0, len(track))
        level = max(3, min(CUT_LEVEL, 0.2 * track.luma[max(0, i - 1) : i + 1].max()))
        if (mean[i] >= level and wide[i] >= 0.5
                and mean[i] >= CUT_RATIO * (np.median(near) if len(near) else 0)):
            cuts.append(i)
    return cuts


def shot_ranges(track: Track, board: Storyboard | None = None, ignore=()) -> list[ShotRange]:
    """Shots from the board, otherwise from detected cuts.

    ignore holds screen areas (x0, y0, x1, y1), 0-1, such as burnt-in captions.
    """
    rows, cols = track.change.shape[1:]
    y, x = (np.mgrid[:rows, :cols] + 0.5) / np.array([rows, cols])[:, None, None]
    base = np.ones((rows, cols), bool)
    for x0, y0, x1, y1 in ignore:
        base &= ~((x >= x0) & (x <= x1) & (y >= y0) & (y <= y1))
    if board is None:
        edges = [0, *find_cuts(track), len(track)]
        return [ShotRange(f"shot{k}", a, b, base)
                for k, (a, b) in enumerate(zip(edges, edges[1:]), 1)]
    result = []
    for shot, (a, b) in zip(board.shots, board.frames()):
        a, b = (min(len(track), round(n / board.fps * track.fps)) for n in (a, b))
        mask = base.copy()
        for hud in shot.hud:
            mask &= ~((np.abs(x - hud.x) < 0.4) & (np.abs(y - hud.y) < 0.07))
        if b > a:
            result.append(ShotRange(shot.id, a, b, mask))
    if result:
        result[-1].last = len(track)
    return result


def _busy_window(marks, first, need, span):
    """Joined ranges in which at least `need` marks fall within `span` frames."""
    found = []
    for k in range(len(marks) - need + 1):
        a, b = marks[k], marks[k + need - 1]
        if b - a <= span:
            if found and a <= found[-1][1]:
                found[-1][1] = b
            else:
                found.append([a, b])
    return [(max(first, a - 1), b + 1) for a, b in found]


def _reversals(values, level):
    """Frames where a series swings back within three frames."""
    marks, last, sign = [], -99, 0
    for i in np.flatnonzero(np.abs(values) >= level):
        now = np.sign(values[i])
        if now == -sign and i - last <= 3:
            marks.append(int(i))
        last, sign = i, now
    return marks


def detect(track: Track, board: Storyboard | None = None, ignore=()) -> tuple[dict, list[Finding]]:
    """Numbers for the report and one finding per defect and time range."""
    fps, total = track.fps, len(track)
    shots = shot_ranges(track, board, ignore)
    findings: list[Finding] = []

    def add(check, severity, a, b, evidence, fix):
        findings.append(Finding(
            check=check, severity=severity, start=round(a / fps, 3),
            end=round(min(total, max(a + 1, b)) / fps, 3), evidence=evidence, fix=fix,
        ))

    for a, b in _runs(track.bright < BLACK_LEVEL):
        if b - a >= max(2, BLACK_SECONDS * fps):
            edge = a == 0 or b == total
            dim = track.bright[a:b].max() >= PURE_BLACK or (edge and b - a < fps)
            add("black_frames", "major" if dim else "blocker", a, b,
                f"{b - a} frames with 99.5% of pixels at or below luma "
                f"{track.bright[a:b].max():.0f}/255",
                "Render these frames again, or trim them.")

    summary = []
    for shot in shots:
        summary.append(_detect_shot(track, shot, add, board))

    # Without a board an inserted frame shows up as a very short shot.
    if board is None:
        for shot in shots:
            if shot.last - shot.first <= 3 and 0 < shot.first and shot.last < total:
                add("flash_frame", "major", shot.first, shot.last,
                    f"{shot.last - shot.first} frame(s) unlike the frames on both sides",
                    "Remove the stray frame or give the image at least 0.3 s.")

    step = _strongest(track.change, np.ones_like(shots[0].mask))
    moving = step[1:][step[1:] >= FREEZE_LEVEL]
    typical = float(np.median(moving)) if len(moving) else 0.0
    # Something may be crossing the picture fast just there, so its pace counts too.
    near = step[np.r_[1:min(4, total), max(1, total - 3):total]]
    typical = max(typical, float(np.median(near)) if len(near) else 0.0)
    seam = float(_strongest(track.seam[None], np.ones_like(shots[0].mask))[0])
    if board is not None and board.loop and total > 2 and (
        seam >= SEAM_LEVEL and seam >= SEAM_RATIO * max(typical, 0.5)
    ):
        add("loop_seam", "major", total - 1, total,
            f"Last to first frame changes {seam:.1f} levels, a normal frame {typical:.1f} "
            f"({seam / max(typical, 0.5):.1f} times)",
            "End one frame before the opening pose, or match the last frame to the first.")

    findings.sort(key=lambda f: (f.start, f.check))
    metrics = {
        "fps": round(fps, 3), "frames": total, "duration": round(total / fps, 3),
        "width": track.width, "height": track.height,
        "shots_from": "storyboard" if board else "detected",
        "loop_seam": {"change": round(seam, 2), "typical": round(typical, 2)},
        "shots": summary,
    }
    return metrics, findings


def _detect_shot(track, shot, add, board) -> dict:
    fps, first, last = track.fps, shot.first, shot.last
    name = f"Shot {shot.id}: "
    change = track.change
    # Frame `first` differs from the previous shot, so comparisons start after it.
    inner = np.arange(len(track))
    inner = (inner > first) & (inner < last)
    peak = change.reshape(len(track), -1).max(axis=1)
    mean = change.mean(axis=(1, 2))
    strong = _strongest(change, shot.mask)

    # Frozen picture.
    frozen = np.zeros(len(track), bool)
    freezes = []
    for a, b in _runs((peak < FREEZE_LEVEL) & inner):
        if b - a + 1 >= FREEZE_SECONDS * fps:
            frozen[a:b] = True
            freezes.append((a - 1, b))
            if track.bright[a:b].max() < BLACK_LEVEL:
                continue  # Already reported as black.
            closing = b == last and b - a < 1.5 * fps
            add("frozen", "minor" if closing else "major", a - 1, b,
                f"{name}{b - a + 1} identical frames; the strongest block changes "
                f"{peak[a:b].max():.2f}/255",
                "Keep something moving, or shorten the hold.")

    # Repeated frames inside movement.
    live = inner & ~frozen
    repeated = []
    for i in np.flatnonzero(live & (peak < 4)):
        # Movement on both sides, so the start of a gesture is not a repeat.
        before, after = strong[max(first + 1, i - 3) : i], strong[i + 1 : min(last, i + 4)]
        if len(before) and len(after):
            usual = float(np.percentile(_around(strong, i, 6, first, last), 75))
            if (strong[i] < DUPLICATE_RATIO * usual
                    and min(before.max(), after.max()) > 0.5 * usual):
                repeated.append(int(i))
    cadence = 0
    if len(repeated) >= 2:
        fresh = np.setdiff1d(np.flatnonzero(live), repeated)
        gaps = np.diff(fresh)
        gaps = gaps[gaps <= 6]
        if len(gaps):
            common = int(np.bincount(gaps).argmax())
            if common >= 2 and np.mean(gaps == common) >= 0.8:
                cadence = common
    if cadence:
        add("held_cadence", "info", repeated[0], repeated[-1] + 1,
            f"{name}a new picture every {cadence} frames ({fps / cadence:.1f} per second)",
            "Fine for a deliberate stop-motion look; otherwise animate every frame.")
    elif repeated:
        share = len(repeated) / max(1, live.sum())
        add("duplicate_frames", "major" if share > 0.05 else "minor",
            repeated[0], repeated[-1] + 1,
            f"{name}{len(repeated)} repeated frames in motion ({share:.0%}), at "
            + ", ".join(f"{i / fps:.2f} s" for i in repeated[:8]),
            "Render at the output frame rate; do not convert the rate by repeating frames.")

    # Burnt highlights: a clipped area with a soft shoulder. Flat white has none.
    burnt = (track.white >= BURNT_SHARE) & (track.shoulder >= SHOULDER_RATIO * track.white)
    for a, b in _runs(burnt & (inner | (np.arange(len(track)) == first))):
        if b - a >= 0.3 * fps:
            add("exposure_clipping", "minor", a, b,
                f"{name}{track.white[a:b].max():.0%} of the picture is pure white with a "
                f"gradient around it ({track.shoulder[a:b].max():.0%})",
                "Lower the exposure or the light, or use a softer tone curve.")

    # Flicker: the whole picture brightens and darkens together.
    part = np.where(shot.mask, track.signed, 0)
    drift = part.sum(axis=(1, 2)) / shot.mask.sum()
    unity = np.abs(part.sum(axis=(1, 2))) / (np.abs(part).sum(axis=(1, 2)) + 1e-6)
    pulse = np.where(inner & (unity > 0.6), drift, 0)
    level = max(FLICKER_LEVEL, FLICKER_SHARE * float(track.luma[first:last].mean()))
    for a, b in _busy_window(_reversals(pulse, level), first, FLICKER_REVERSALS, fps):
        size = float(np.percentile(np.abs(pulse[a:b]), 90))
        strobe = size >= STROBE_LEVEL
        add("flicker", "blocker" if strobe else "major", a, b,
            f"{name}brightness reverses {len(_reversals(pulse[a:b], level))} times, about "
            f"{size:.1f}/255 per frame" + (", a photosensitivity risk" if strobe else ""),
            "Fix the light, exposure or seed across frames; raise the sample count.")

    # Jitter: movement around the local camera path that keeps turning back.
    jitter = 0.0
    marks: set[int] = set()
    away = np.zeros((len(track), 2))
    # A repeated frame does not move and the next one may move twice as far;
    # that is already reported and is not a shaking camera.
    steps = np.setdiff1d(np.flatnonzero(live & track.moved),
                         [i + k for i in repeated for k in (0, 1)])
    for k, i in enumerate(steps):
        away[i] = track.shift[i] - np.mean(track.shift[steps[max(0, k - 4) : k + 5]], axis=0)
    for axis in (0, 1):
        marks |= set(_reversals(away[:, axis], JITTER_PIXELS))
    if len(steps):
        jitter = float(np.sqrt(np.mean(away[steps] ** 2)))
    for a, b in _busy_window(sorted(marks), first, JITTER_REVERSALS, fps):
        size = float(np.percentile(np.abs(away[a:b]).max(axis=1), 90))
        add("jitter", "major", a, b,
            f"{name}the picture shakes about {size:.1f} px per frame (1080 px wide) and "
            f"reverses {sum(a <= m < b for m in marks)} times",
            "Smooth the camera path and avoid rounding positions to whole pixels.")

    # Pops: one frame changes far more than the frames on both sides.
    hud = set()
    if board:
        for item in next((s.hud for s in board.shots if s.id == shot.id), []):
            for moment in (item.start, item.end):
                if moment is not None:
                    k = first + round(moment * fps)
                    hud |= {k - 1, k, k + 1}
    pops = []
    after_freeze = {k for _, b in freezes for k in (b, b + 1)}
    for i in np.flatnonzero(inner):
        if i in hud or i in after_freeze or i <= first + 1 or i >= last - 1:
            continue
        if not np.any(change[i] >= POP_LEVEL):
            continue
        beside = np.concatenate(
            [change[max(first + 1, i - 4) : i], change[i + 1 : min(last, i + 5)]]
        )
        # What any block nearby did just before or after: moving things pass.
        usual = np.maximum(1.0, _spread(beside.max(axis=0)))
        jump = np.where(shot.mask, change[i] / usual, 0)
        hit = (jump >= POP_RATIO) & (change[i] >= POP_LEVEL)
        if hit.sum() >= POP_BLOCKS:
            pops.append((int(i), float(np.median(jump[hit])), float(hit.mean()),
                         float(change[i][hit].mean())))
    if len(pops) >= 2 and max(p[2] for p in pops) < 0.12:
        # Usually captions; one line is enough.
        add("pop", "minor", pops[0][0], pops[-1][0] + 1,
            f"{name}{len(pops)} small one-frame changes, at "
            + ", ".join(f"{p[0] / fps:.2f} s" for p in pops[:8]),
            "Expected for captions; otherwise ease objects in and out.")
    else:
        for i, ratio, area, size in pops:
            add("pop", "major" if area >= 0.12 else "minor", i, i + 1,
                f"{name}frame {i} changes {size:.0f}/255, {ratio:.0f} times the frames "
                f"around it, over {area:.0%} of the picture",
                "Interpolate the jump over several frames, or make it a real cut.")

    # Camera against subject motion.
    pairs = [p for p in track.pairs if p.first >= first and p.last < last]
    speeds, areas, energy = [], [], []
    for p in pairs:
        counted = p.valid & shot.mask
        if p.overlay[counted].mean() < 0.08 if counted.any() else False:
            counted &= ~p.overlay
        n = max(1, counted.sum())
        speeds.append(p.speed)
        areas.append(float(np.sum(p.active[counted] > 1) / n))
        energy.append(float(p.active[counted].sum() / n))
    camera = float(np.median(speeds)) if speeds else 0.0
    subject = float(np.median(areas)) if areas else 0.0
    quiet = float(np.mean(np.array(areas) < SUBJECT_AREA)) if areas else 0.0
    held = sum(b - a for a, b in freezes) / max(1, last - first)
    if len(pairs) >= 3 and quiet >= STILL_SHARE and held < 0.5:
        zoom = float(np.median([abs(p.fit.zoom) for p in pairs]))
        slide = float(np.median([math.hypot(*p.fit.shift) for p in pairs]))
        if camera >= CAMERA_SPEED and all(p.known for p in pairs):
            kind = "zoom" if zoom * LONG / 4 > slide else "pan"
            add("slideshow", "major", first, last,
                f"{name}{kind} on a still: the camera moves {camera:.1f}% of the width per "
                f"second, while {subject:.1%} of the picture moves on its own",
                "Animate the subject or its surroundings; do not rely on camera movement.")
        elif track.bright[first:last].max() >= BLACK_LEVEL:
            add("static_shot", "major", first, last,
                f"{name}neither the camera ({camera:.2f}%/s) nor the subject "
                f"({subject:.1%} of the picture) moves",
                "Add an action or ambient movement, or shorten the shot.")

    span = slice(first + 1, last) if last - first > 1 else slice(first, last)
    return {
        "id": shot.id, "start": round(first / fps, 3), "end": round(last / fps, 3),
        "camera_speed": round(camera, 3), "subject_area": round(subject, 4),
        "subject_energy": round(float(np.median(energy)) if energy else 0.0, 3),
        "still_share": round(quiet, 3), "jitter_px": round(jitter, 3),
        "change": round(float(mean[span].mean()), 3),
        "luma": round(float(track.luma[first:last].mean()), 1),
        "white": round(float(track.white[first:last].max()), 4),
        "black": round(float(track.black[first:last].max()), 4),
        "repeated_frames": len(repeated), "cadence": cadence or 1,
        "strongest_pop": round(max((p[1] for p in pops), default=0.0), 1),
    }


def analyse(video: str | Path, board: Storyboard | None = None, ignore=()) -> tuple[dict, list[Finding]]:
    return detect(measure(video), board, ignore)
