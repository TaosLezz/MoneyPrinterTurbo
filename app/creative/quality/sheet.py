"""Timestamped pictures that let a person or a vision model judge the video."""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from app.creative.quality import media

LIMIT = 2000
LABEL = 30
GAP = 6
MOTION_CHECKS = {"slideshow", "static_shot", "frozen", "duplicate_frames", "flicker",
                 "jitter", "pop", "flash_frame"}


@dataclass
class Sheet:
    path: str
    kind: str  # contact or motion
    title: str
    times: list[float]


def _cell(width: int, height: int) -> tuple[int, int]:
    wide = 320 if height > width * 1.2 else 640 if width > height * 1.2 else 480
    return wide, max(2, round(wide * height / width))


def _grab(video, numbers, info) -> dict[int, Image.Image]:
    """All wanted frames in one decode."""
    stream = info["video"]
    wanted, last, result = set(numbers), max(numbers), {}
    source = media.frames(video, stream["fps"], *_cell(stream["width"], stream["height"]))
    for n, rgb in enumerate(source):
        if n in wanted:
            result[n] = Image.fromarray(rgb)
        if n >= last:
            source.close()
            break
    return result


def _tile(cells: list[tuple[str, Image.Image]], columns: int, title: str) -> Image.Image:
    font, (w, h) = ImageFont.load_default(20), cells[0][1].size
    rows = math.ceil(len(cells) / columns)
    page = Image.new("RGB", (columns * (w + GAP) + GAP, rows * (h + LABEL + GAP) + LABEL + GAP),
                     "#101418")
    draw = ImageDraw.Draw(page)
    draw.text((GAP, 3), title, fill="#9fb4c0", font=font)
    for k, (label, image) in enumerate(cells):
        x, y = GAP + k % columns * (w + GAP), LABEL + GAP + k // columns * (h + LABEL + GAP)
        draw.text((x + 2, y + 2), label, fill="#ffffff", font=font)
        page.paste(image, (x, y + LABEL))
    if max(page.size) > LIMIT:
        page.thumbnail((LIMIT, LIMIT), Image.Resampling.LANCZOS)
    return page


def _spread(first, last, count):
    """Frames from the opening to the end of a range, clear of the cuts."""
    a, b = first + min(2, (last - first) // 4), last - 1 - min(2, (last - first) // 4)
    return sorted({round(a + (b - a) * k / (count - 1)) for k in range(count)})


def make(
    video: str | Path, shots: list[dict], out: str | Path, windows: list[float] | None = None,
    seconds: float = 1.0,
) -> list[Sheet]:
    """Contact sheets of every shot and one motion strip per window.

    shots are the report's shots with id, start and end in seconds. windows are
    the strip starts; by default the opening and the middle of each shot.
    """
    info = media.probe(video)
    if not (stream := info["video"]):
        raise media.MediaError("The file has no video stream")
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    fps = float(stream["fps"])
    total = max(1, round(stream["duration"] * fps))
    each = max(3, min(12, math.ceil(12 / max(1, len(shots)))))
    picks = []
    for shot in shots:
        a = min(total - 1, round(shot["start"] * fps))
        b = min(total, max(a + 1, round(shot["end"] * fps)))
        picks += [(n, shot["id"]) for n in _spread(a, b, each)]
    if windows is None:
        windows = [0.0] + [(s["start"] + s["end"] - seconds) / 2 for s in shots][:11]
    strips = []
    for start in windows:
        a = max(0, min(total - round(seconds * fps), round(start * fps)))
        b = min(total - 1, a + round(seconds * fps))
        strip = sorted({round(a + (b - a) * k / 7) for k in range(8)})
        if strip not in strips:
            strips.append(strip)
    images = _grab(video, [n for n, _ in picks] + [n for s in strips for n in s], info)
    sheets = []

    def save(kind, index, title, cells, columns, numbers):
        path = out / f"{kind}-{index:02d}.jpg"
        _tile(cells, columns, title).save(path, "JPEG", quality=88)
        sheets.append(Sheet(str(path), kind, title, [round(n / fps, 3) for n in numbers]))

    picks = [(n, name) for n, name in picks if n in images]
    w, h = _cell(stream["width"], stream["height"])
    columns = (LIMIT - GAP) // (w + GAP)
    if columns >= each:
        columns -= columns % each  # Keep the frames of a shot on one row.
    rows = max(1, (LIMIT - LABEL - GAP) // (h + LABEL + GAP))
    pages = math.ceil(len(picks) / (columns * rows))
    for k in range(pages):
        part = picks[k * columns * rows : (k + 1) * columns * rows]
        save("contact", k + 1, f"Contact sheet {k + 1}/{pages}",
             [(f"{name[:18]} {n / fps:.2f}s", images[n]) for n, name in part],
             min(columns, len(part)), [n for n, _ in part])
    for k, strip in enumerate(strips, 1):
        strip = [n for n in strip if n in images]
        if not strip:
            continue
        tall = h > w * 1.2
        across = 8 if tall else 4
        wide = (LIMIT - GAP) // across - GAP
        cells = [(f"{n / fps:.3f}s", images[n].resize((wide, round(wide * h / w)),
                                                      Image.Resampling.LANCZOS))
                 for n in strip]
        save("motion", k, f"Motion {strip[0] / fps:.2f}-{strip[-1] / fps:.2f} s, in order",
             cells, across, strip)
    return sheets


def windows_for(shots: list[dict], findings, limit: int = 12) -> list[float]:
    """The opening, then the suspicious moments, then the middle of each shot."""
    starts = [0.0]
    starts += [max(0.0, (f.start + f.end) / 2 - 0.5) for f in findings
               if f.check in MOTION_CHECKS]
    starts += [max(0.0, (s["start"] + s["end"]) / 2 - 0.5) for s in shots]
    kept: list[float] = []
    for start in starts:
        if all(abs(start - other) >= 0.5 for other in kept):
            kept.append(start)
    return sorted(kept[:limit])


def as_dicts(sheets: list[Sheet]) -> list[dict]:
    return [asdict(s) for s in sheets]
