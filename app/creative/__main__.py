"""Build videos: from one storyboard file, or from a request with a topic."""

import argparse
import sys
from pathlib import Path

from app.creative import pipeline, render
from app.creative.contracts import CreativeRequest, Storyboard, load


def _printer():
    shown = [None]

    def progress(stage, fraction):
        line = f"{stage} {fraction:.0%}"
        if line != shown[0]:
            shown[0] = line
            print(line, flush=True)

    return progress


def _request(request, out, build):
    from app.creative import studio
    from app.creative.planner.llm import PlannerError

    try:
        result = studio.make(request, out, build=build, progress=_printer())
    except PlannerError as exc:
        print(exc, file=sys.stderr)
        return 1
    for video in result.videos:
        print(video.storyboard.id, video.video or (f"failed: {video.error}" if video.error else "written"))
    if not result.videos:
        print("No storyboard could be written, see errors.json", file=sys.stderr)
    return 0 if any(v.video or not v.error for v in result.videos) else 1


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m app.creative", description=__doc__)
    parser.add_argument("board", type=Path, nargs="?", help="storyboard JSON")
    parser.add_argument("--request", type=Path, help="request JSON: topic, count, ...")
    parser.add_argument("--write-only", action="store_true", help="with --request: storyboards, no rendering")
    parser.add_argument("--out", type=Path, help="folder for the video; not needed with --check")
    parser.add_argument("--draft", action="store_true", help="half size, fewer samples")
    parser.add_argument("--scale", type=int, choices=(25, 50, 67, 100))
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--no-captions", action="store_true")
    parser.add_argument("--check", action="store_true", help="validate only")
    args = parser.parse_args(argv)
    if bool(args.board) == bool(args.request):
        parser.error("give either a storyboard or --request")
    if not args.out and not args.check:
        parser.error("--out is needed to build")
    if args.request:
        return _request(load(CreativeRequest, args.request), args.out, not args.write_only)
    board = load(Storyboard, args.board)
    if args.check:
        problems = pipeline.check(board)
        print("\n".join(problems) or "OK")
        return 1 if problems else 0

    try:
        result = pipeline.build(
            board, args.out, scale=args.scale or (50 if args.draft else 100),
            quality="preview" if args.draft else "high", workers=args.workers,
            captions=not args.no_captions, progress=_printer(),
        )
    except (render.RenderError, ValueError) as exc:
        print(exc, file=sys.stderr)
        return 1
    print(result.video)
    for warning in result.warnings:
        print("warning:", warning)
    return 0


if __name__ == "__main__":
    render.stop_children_on_terminate()
    sys.exit(main())
