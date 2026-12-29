"""Render storyboard shots to frames or silent clips, one heavy job at a time.

Preview any shot while developing a kit:

    python -m app.creative.render board.json --shot s1 --at 0.5 2 --scale 50 --out dir

2D kits define ``build(ctx)`` returning ``draw(frame, t)`` which returns an
``H x W x 3`` uint8 RGB array. ctx is the dict documented in blender/runner.py.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
from importlib import import_module
from pathlib import Path

from filelock import FileLock
from loguru import logger

from app.creative import assets, kits
from app.creative.contracts import Cue, Shot, Storyboard, load

ROOT = Path(__file__).resolve().parents[2]
HOME = Path(os.environ.get("MPT_CREATIVE_HOME", ROOT / "storage" / "creative"))
RUNNER = Path(__file__).with_name("blender") / "runner.py"
SAMPLES = {"preview": 16, "high": 24}  # 48 looks the same and takes twice as long
SHADOW_DETAIL = (1.0, 0.5, 0.25)
CLIP_VERSION = 2  # raise when the clip encoding changes
# Renders give way to whatever else the computer is doing.
QUIET = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(
    subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0
)
POLITE = ["nice", "-n", "10"] if os.name == "posix" and shutil.which("nice") else []


class RenderError(RuntimeError):
    pass


class RenderKilled(RenderError):
    """The system ended Blender, most often because memory ran out."""


class ShadowsFull(RenderError):
    """Blender ran out of shadow memory and left holes in the light."""


def lock() -> FileLock:
    """Held for every render: the GPU, memory and disk are shared."""
    HOME.mkdir(parents=True, exist_ok=True)
    return FileLock(str(HOME / "render.lock"))


def blender() -> str:
    """MPT_BLENDER, then the portable copy vn.cinema also uses, then PATH."""
    work = ROOT / "storage" / "vn" / "work" / "blender"
    for candidate in (
        os.environ.get("MPT_BLENDER"),
        work / "Blender.app/Contents/MacOS/Blender",
        work / "blender.exe",
        work / "blender",
    ):
        if candidate and Path(candidate).is_file():
            return str(candidate)
    if found := shutil.which("blender"):
        return found
    raise RenderError("Blender 4.5 not found. Set MPT_BLENDER to its executable.")


def context(board: Storyboard, shot: Shot, scale: int, quality: str) -> dict:
    """All a scene may use, and so all that can make a cached clip out of date.

    Of the shot itself only the id and the camera are passed: changing its words,
    sounds or labels must not render the picture again.
    """
    module = kits.kit(shot.kit)
    index = [s.id for s in board.shots].index(shot.id)
    params = kits.validate(shot)
    extra = getattr(module, "assets", lambda params: ())(params)
    more = module.extra(params) if hasattr(module, "extra") else {}
    first, last = board.frames()[index]
    return {
        "kit": shot.kit,
        "shot": {"id": shot.id, "camera": shot.camera.model_dump(mode="json", exclude={"reason"})},
        "params": params,
        "seed": board.seed,
        "fps": board.fps,
        "frames": last - first,
        "duration": (last - first) / board.fps,
        "width": board.width,
        "height": board.height,
        "scale": scale,
        "samples": SAMPLES[quality],
        "assets": {name: str(assets.fetch(name)) for name in (*module.ASSETS, *extra)},
        **more,
    }


def sources(kit: str, method: str) -> list[Path]:
    """The kit's scene code and every helper it imports, directly or not."""
    here = Path(__file__).parent
    folder = here / ("blender" if method == "blender" else "motion2d")
    pending, found = [folder / f"{kit}.py"], {}
    if method == "blender":
        pending.append(folder / "runner.py")
    while pending:
        path = pending.pop()
        if path in found or not path.is_file():
            continue
        found[path] = True
        for node in ast.walk(ast.parse(path.read_text("utf-8"))):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module, *(f"{node.module}.{a.name}" for a in node.names)]
            else:
                continue
            for name in names:
                if name.startswith("app.creative."):
                    pending.append(here.joinpath(*name.split(".")[2:]).with_suffix(".py"))
                elif "." not in name:
                    pending.append(folder / f"{name}.py")
    return sorted(found)


def fingerprint(ctx: dict, method: str) -> str:
    """Changes whenever the shot, its scene code or a helper it uses changes."""
    digest = hashlib.sha256(json.dumps(ctx, sort_keys=True).encode())
    for path in sources(ctx["kit"], method):
        digest.update(path.name.encode() + path.read_bytes())
    return digest.hexdigest()[:20]


def stop_children_on_terminate():
    """Turn SIGTERM into a normal exit, so the finally blocks stop Blender too."""
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))


def _blender_frames(ctx: dict, frames: list[int], out: Path, workers: int, progress):
    """Render what is missing; after a kill, go on with one process instead of several.

    When the shadows do not fit in Blender's memory for them, it drops square pieces of light
    at random and still reports success. The whole shot then starts again with coarser shadows:
    mixing the two within a shot would show as a flicker."""
    note = out / "shadow_detail.txt"
    while True:
        detail = float(note.read_text("utf-8")) if note.exists() else SHADOW_DETAIL[0]
        try:
            return _blender_run({**ctx, "shadow_detail": detail}, frames, out, workers, progress)
        except ShadowsFull:
            for done in out.glob("*.png"):
                done.unlink()
            coarser = next(d for d in SHADOW_DETAIL if d < detail)
            note.write_text(str(coarser), "utf-8")
            logger.warning(f"shadows of {ctx['shot']['id']} do not fit, again at {coarser:.0%} detail")
        except RenderKilled:
            if workers < 2:
                raise
            workers = 1


def _shadows_full(ctx: dict, logs: list[Path]) -> bool:
    """At the coarsest setting there is nothing left to try, so the frames are kept."""
    if ctx["shadow_detail"] <= SHADOW_DETAIL[-1]:
        return False
    return any(b"Shadow buffer full" in log.read_bytes() for log in logs)


def _blender_run(ctx: dict, frames: list[int], out: Path, workers: int, progress):
    pending = [f for f in frames if not (out / f"{f:05d}.png").exists()]
    if not pending:
        return
    workers = max(1, min(workers, len(pending) // 8 or 1))
    exe = blender()
    procs = []
    try:
        for k in range(workers):
            job = out / f"job{k}.json"
            job.write_text(
                json.dumps(
                    {**ctx, "render_frames": pending[k::workers], "worker": k,
                     "out": str(out)}
                ),
                "utf-8",
            )
            procs.append(
                subprocess.Popen(
                    [*POLITE, exe, "-b", "--factory-startup", "--disable-autoexec",
                     "--python-exit-code", "1", "-P", str(RUNNER), "--", str(job)],
                    stdin=subprocess.DEVNULL,
                    stdout=(out / f"job{k}.log").open("wb"),
                    stderr=subprocess.STDOUT,
                    creationflags=QUIET,
                )
            )
        logs = [out / f"job{k}.log" for k in range(workers)]
        while any(p.poll() is None for p in procs):
            if any(p.poll() for p in procs) or _shadows_full(ctx, logs):
                break
            try:
                next(p for p in procs if p.poll() is None).wait(timeout=2)
            except subprocess.TimeoutExpired:
                pass
            if progress:
                done = sum((out / f"{f:05d}.png").exists() for f in frames)
                progress(done / len(frames))
        if _shadows_full(ctx, logs):
            raise ShadowsFull(ctx["shot"]["id"])
        for k, proc in enumerate(procs):
            if code := proc.poll():
                text = (out / f"job{k}.log").read_text("utf-8", "replace")
                last = "\n".join(text.splitlines()[-25:])
                if code < 0:
                    raise RenderKilled(
                        f"The system stopped Blender (signal {-code}), probably for lack of memory. "
                        f"Close other programs and run again; finished frames are kept.\n{last}"
                    )
                raise RenderError(f"Blender failed (exit code {code}):\n{last}")
    finally:
        for proc in procs:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
    if missing := [f for f in frames if not (out / f"{f:05d}.png").exists()]:
        raise RenderError(f"Blender skipped {len(missing)} frames")


def frames(
    board: Storyboard, shot: Shot, numbers: list[int], *, scale=100, quality="high",
    workers=2, progress=None,
) -> list[Path]:
    """PNG files for the requested frame numbers, reusing finished ones."""
    ctx = context(board, shot, scale, quality)
    method = shot.method.value
    out = HOME / "frames" / f"{shot.id}-{fingerprint(ctx, method)}"
    out.mkdir(parents=True, exist_ok=True)
    with lock():
        if method == "blender":
            _blender_frames(ctx, numbers, out, workers, progress)
        else:
            from PIL import Image

            draw = import_module(f"app.creative.motion2d.{shot.kit}").build(ctx)
            size = (board.width * scale // 100, board.height * scale // 100)
            for done, number in enumerate(numbers, 1):
                target = out / f"{number:05d}.png"
                if not target.exists():
                    image = Image.fromarray(draw(number, number / board.fps))
                    if image.size != size:
                        image = image.resize(size, Image.Resampling.LANCZOS)
                    image.save(target, compress_level=1)
                if progress:
                    progress(done / len(numbers))
    return [out / f"{n:05d}.png" for n in numbers]


def clip(board: Storyboard, shot: Shot, *, scale=100, quality="high", workers=2,
         progress=None, keep_frames=False, extra=0) -> Path:
    """A silent near-lossless clip. Frames are deleted once it is verified.

    ``extra`` frames past the shot's end are for dissolving into the next shot.
    """
    ctx = context(board, shot, scale, quality)
    count = ctx["frames"] + extra
    ident = f"{shot.id}-{fingerprint(ctx, shot.method.value)}-v{CLIP_VERSION}"
    ident += f"-{extra}" if extra else ""
    target = HOME / "clips" / f"{ident}.mp4"
    if target.exists():
        return target
    target.parent.mkdir(parents=True, exist_ok=True)
    files = frames(board, shot, list(range(count)), scale=scale,
                   quality=quality, workers=workers, progress=progress)
    partial = target.with_suffix(".part.mp4")
    subprocess.run(
        ["ffmpeg", "-v", "error", "-nostdin", "-y", "-framerate", str(board.fps),
         "-i", str(files[0].parent / "%05d.png"), "-frames:v", str(count),
         "-c:v", "libx264", "-preset", "fast", "-crf", "10", "-pix_fmt", "yuv420p",
         # No transfer tag: recent FFmpeg would convert it when the clip is read back.
         "-colorspace", "bt709", "-vf", "scale=flags=accurate_rnd+full_chroma_int:out_color_matrix=bt709:out_range=tv", str(partial)],
        check=True, creationflags=QUIET,
    )
    found = subprocess.check_output(
        ["ffprobe", "-v", "error", "-count_packets", "-select_streams", "v:0",
         "-show_entries", "stream=nb_read_packets", "-of", "csv=p=0", str(partial)],
        text=True, creationflags=QUIET,
    )
    if int(re.sub(r"\D", "", found)) != count:
        raise RenderError(f"{shot.id}: clip has {found.strip()} frames, not {count}")
    noted = files[0].parent / "events.json"
    if noted.exists():
        shutil.copyfile(noted, target.with_suffix(".json"))
    partial.replace(target)
    if not keep_frames:
        shutil.rmtree(files[0].parent)
    return target


def events(clip: Path) -> list[Cue]:
    """Sounds that a scene noted while it was built, such as the footfalls it animated."""
    path = Path(clip).with_suffix(".json")
    return [Cue.model_validate(x) for x in json.loads(path.read_text("utf-8"))] if path.exists() else []


def main(argv=None):
    parser = argparse.ArgumentParser(description="Preview stills from one shot")
    parser.add_argument("board", type=Path)
    parser.add_argument("--shot", required=True)
    parser.add_argument("--at", type=float, nargs="+", default=[0], metavar="SECONDS")
    parser.add_argument("--scale", type=int, default=50)
    parser.add_argument("--quality", choices=SAMPLES, default="preview")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    board = load(Storyboard, args.board)
    shot = next((s for s in board.shots if s.id == args.shot), None)
    if shot is None:
        sys.exit(f"No shot {args.shot}")
    last = context(board, shot, args.scale, args.quality)["frames"] - 1
    numbers = sorted({min(last, round(t * board.fps)) for t in args.at})
    args.out.mkdir(parents=True, exist_ok=True)
    for number, path in zip(
        numbers,
        frames(board, shot, numbers, scale=args.scale, quality=args.quality, workers=1),
    ):
        target = args.out / f"{shot.id}-{number:05d}.png"
        shutil.copyfile(path, target)
        print(target)


if __name__ == "__main__":
    stop_children_on_terminate()
    main()
