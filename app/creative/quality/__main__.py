"""python -m app.creative.quality VIDEO [--board board.json] --out DIR"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from app.creative.contracts import QualityReport, Storyboard, load
from app.creative.quality import report as reports
from app.creative.quality.media import MediaError


def _stem(text: str) -> tuple[str, Path]:
    name, separator, path = text.partition("=")
    if not separator or not name or not path:
        raise argparse.ArgumentTypeError("use NAME=FILE, for example voice=voice.wav")
    return name, Path(path)


def main(argv: list[str] | None = None) -> int:
    """0: measured or passed. 1: a blocker, or a review that does not pass. 2: error."""
    parser = argparse.ArgumentParser(description="Measure a finished video")
    parser.add_argument("video", type=Path)
    parser.add_argument("--board", type=Path)
    parser.add_argument("--stem", type=_stem, action="append", default=[], metavar="NAME=FILE",
                        help="voice=FILE and any bed, at their level in the mix")
    parser.add_argument("--transcript", type=Path, help="text file to compare with the narration")
    parser.add_argument("--ignore", type=float, nargs=4, action="append", default=[],
                        metavar=("X0", "Y0", "X1", "Y1"),
                        help="screen area, 0-1, to leave out of motion checks")
    parser.add_argument("--review", type=Path, help="merge this review into DIR/report.json")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    try:
        if args.review:
            report = load(QualityReport, args.out / "report.json")
            if reports.digest(args.video) != report.sha256:
                raise ValueError("The video changed after it was measured; measure it again")
            report = reports.apply_review(report, args.review.read_text("utf-8"))
            reports.save(report, args.out)
        else:
            report = reports.inspect(
                args.video, load(Storyboard, args.board) if args.board else None,
                dict(args.stem), args.out,
                transcript=args.transcript.read_text("utf-8") if args.transcript else None,
                ignore=args.ignore,
            )
            (args.out / "review-prompt.txt").write_text(
                reports.prompt_for_vision(report), "utf-8")
    except (MediaError, ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    for item in report.findings:
        print(f"{item.severity:8} {item.start:7.2f}-{item.end:<7.2f} {item.check}: "
              f"{item.evidence}")
    print(args.out / "report.md")
    failed = any(f.severity == "blocker" for f in report.findings)
    return int(failed or bool(args.review and not report.passed))


if __name__ == "__main__":
    sys.exit(main())
