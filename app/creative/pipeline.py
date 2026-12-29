"""Storyboard to finished video: sound, shots, captions, final file.

    python -m app.creative board.json --out folder            # finished video
    python -m app.creative board.json --out folder --draft    # half size, fast

Every expensive step is cached by content, so running the same command again
after an interruption or an edit redoes only what changed. One video is built at
a time; see ``render.lock``.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

from app.creative import kits, render
from app.creative.contracts import Storyboard
from app.creative.render import QUIET, RenderError

DISSOLVE = 0.4  # seconds
# Where captions sit in a vertical frame, left out of motion measurements.
CAPTIONS = (0.1, 0.62, 0.9, 0.78)
FREE_SPACE = 3 * 1024**3


@dataclass
class Output:
    video: Path
    storyboard: Path
    mix: Path
    voice: Path
    background: Path
    words: Path
    seconds: float
    warnings: list[str]
    credits: list[str]


def check(board: Storyboard) -> list[str]:
    """Every problem that would stop the build, before anything is rendered."""
    from app.creative.sound import mix

    problems = list(mix.check(board))
    for shot in board.shots:
        try:
            params = kits.validate(shot)
            problems += [f"{shot.id}: {p}" for p in getattr(kits.kit(shot.kit), "check", lambda _: [])(params)]
        except ValueError as exc:
            problems.append(str(exc))
    if board.shots[0].transition == "dissolve":
        problems.append(f"{board.shots[0].id}: the first shot has nothing to dissolve from")
    return problems


def credits(board: Storyboard) -> list[str]:
    """Whom a published video must name: the storyboard's list and its 3D models'."""
    found = list(board.credits)
    for shot in board.shots:
        module = kits.kit(shot.kit)
        if hasattr(module, "credits"):
            try:
                found += [c for c in module.credits(kits.validate(shot)) if c not in found]
            except ValueError:
                continue  # check() reports a missing model
    return found


class Reader:
    """Decoded RGB frames of one clip, in order."""

    def __init__(self, path: Path, width: int, height: int):
        self.shape = (height, width, 3)
        self.process = subprocess.Popen(
            ["ffmpeg", "-v", "error", "-nostdin", "-i", str(path), "-vf",
             f"scale={width}:{height}:flags=lanczos+accurate_rnd+full_chroma_int:in_color_matrix=bt709",
             "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
            stdout=subprocess.PIPE, creationflags=QUIET,
        )

    def read(self) -> np.ndarray:
        size = int(np.prod(self.shape))
        data = self.process.stdout.read(size)
        if len(data) != size:
            raise RenderError("A clip ended early")
        return np.frombuffer(data, np.uint8).reshape(self.shape)

    def close(self):
        self.process.stdout.close()
        self.process.kill()
        self.process.wait()


def _blend(rgb: np.ndarray, layer: np.ndarray) -> np.ndarray:
    """Premultiplied RGBA over opaque RGB, only on rows and columns it covers."""
    alpha = layer[..., 3]
    rows, cols = np.flatnonzero(alpha.any(1)), np.flatnonzero(alpha.any(0))
    if not len(rows):
        return rgb
    area = np.s_[rows[0] : rows[-1] + 1, cols[0] : cols[-1] + 1]
    top = layer[area].astype(np.uint16)
    under = rgb[area].astype(np.uint16) * (255 - top[..., 3:]) + 127
    result = rgb.copy()
    result[area] = np.minimum(255, top[..., :3] + under // 255).astype(np.uint8)
    return result


def _size(board: Storyboard, scale: int) -> tuple[int, int]:
    return tuple(v * scale // 200 * 2 for v in (board.width, board.height))


def compose(board, clips: list[Path], words: list[dict], sound: Path, target: Path,
            *, scale=100, captions=True, progress=None):
    """Join clips, draw captions and readouts, and add the sound."""
    from app.creative.overlay import Overlay

    width, height = _size(board, scale)
    ranges = board.frames()
    total = ranges[-1][1]
    overlay = Overlay(board, words if captions else [])
    blend = max(2, round(DISSOLVE * board.fps))
    partial = target.with_suffix(".part.mp4")
    log = target.with_suffix(".log")
    with log.open("wb") as errors:
        encoder = subprocess.Popen(
            ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
             "-s", f"{width}x{height}", "-r", str(board.fps), "-i", "-", "-i", str(sound),
             "-map", "0:v", "-map", "1:a", "-frames:v", str(total),
             "-vf", "scale=flags=accurate_rnd+full_chroma_int:out_color_matrix=bt709:out_range=tv", "-c:v", "libx264",
             "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p", "-color_primaries",
             "bt709", "-color_trc", "bt709", "-colorspace", "bt709", "-c:a", "aac",
             "-b:a", "192k", "-movflags", "+faststart", str(partial)],
            stdin=subprocess.PIPE, stderr=errors, creationflags=QUIET,
        )
        previous = None
        try:
            for index, (shot, (first, last)) in enumerate(zip(board.shots, ranges)):
                reader = Reader(clips[index], width, height)
                try:
                    for frame in range(first, last):
                        image = reader.read()
                        if previous and frame - first < blend:
                            mix = (frame - first + 1) / (blend + 1)
                            image = np.rint(previous.read() * (1 - mix) + image * mix
                                            ).astype(np.uint8)
                        elif previous:
                            previous.close()
                            previous = None
                        layer = overlay.draw(frame)
                        if layer is not None:
                            if layer.shape[:2] != (height, width):
                                layer = _shrink(layer, width, height)
                            image = _blend(image, layer)
                        encoder.stdin.write(image.tobytes())
                        if progress and frame % 15 == 0:
                            progress(frame / total)
                finally:
                    if previous:
                        previous.close()
                        previous = None
                    if index + 1 < len(board.shots) and (
                        board.shots[index + 1].transition == "dissolve"
                    ):
                        previous = reader  # its extra frames fade into the next shot
                    else:
                        reader.close()
            encoder.stdin.close()
            code = encoder.wait()
        except BrokenPipeError:
            code = encoder.wait() or 1
        finally:
            if previous:
                previous.close()
            if encoder.poll() is None:
                encoder.kill()
                encoder.wait()
    if code:
        raise RenderError("Encoding failed:\n" + log.read_text("utf-8", "replace")[-2000:])
    log.unlink()
    partial.replace(target)


def _shrink(layer, width, height):
    from PIL import Image

    # Premultiplied values stay correct when each channel is averaged alone.
    planes = [Image.fromarray(layer[..., k]).resize((width, height), Image.Resampling.BOX)
              for k in range(4)]
    return np.stack([np.asarray(p) for p in planes], -1)


def build(board: Storyboard, out: Path, *, scale=100, quality="high", workers=2,
          captions=True, progress=None) -> Output:
    """Render, mix and join. progress(stage, fraction) is optional."""
    from app.creative.sound import mix as sound

    def tell(stage, fraction):
        if progress:
            progress(stage, fraction)

    if problems := check(board):
        raise RenderError("The storyboard has problems:\n" + "\n".join(problems))
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    render.HOME.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(render.HOME).free < FREE_SPACE:
        raise RenderError("Less than 3 GB is free, so rendering was not started")
    board = board.timed()
    tell("sound", 0)
    mixed = sound.mix(board, out / "sound")
    blend = max(2, round(DISSOLVE * board.fps))
    clips = []
    for index, shot in enumerate(board.shots):
        after = board.shots[index + 1] if index + 1 < len(board.shots) else None
        extra = blend if after and after.transition == "dissolve" else 0
        clips.append(render.clip(
            board, shot, scale=scale, quality=quality, workers=workers, extra=extra,
            progress=lambda f, k=index: tell("shots", (k + f) / len(board.shots)),
        ))
        tell("shots", (index + 1) / len(board.shots))
    events = {s.id: found for s, c in zip(board.shots, clips) if (found := render.events(c))}
    if events:  # the first mix came early only to fail before the long rendering
        mixed = sound.mix(board, out / "sound", events=events)
    words = json.loads(Path(mixed.words).read_text("utf-8"))
    name = re.sub(r"[^a-z0-9-]+", "-", board.id) + ("" if scale == 100 else f"-{scale}")
    video = out / f"{name}.mp4"
    compose(board, clips, words, mixed.mix, video, scale=scale, captions=captions,
            progress=lambda f: tell("join", f))
    saved = out / "storyboard.json"
    saved.write_text(board.model_dump_json(indent=1), "utf-8")
    result = Output(
        video, saved, mixed.mix, mixed.voice, mixed.background, mixed.words,
        board.frames()[-1][1] / board.fps, mixed.warnings, credits(board),
    )
    (out / "output.json").write_text(
        json.dumps(asdict(result), ensure_ascii=False, indent=1, default=str), "utf-8")
    tell("done", 1)
    return result
