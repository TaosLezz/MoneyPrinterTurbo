"""Compare the narration with a transcription. A mismatch is only a hint:
recognisers mishear names, numbers and tones, so a person has to listen."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from pathlib import Path

from app.creative.contracts import Finding, Storyboard

try:
    from vn import comparison
except ImportError:  # The Vietnamese studio is an optional part of the checkout.
    comparison = None

Line = tuple[float, float, str]


def lines(board: Storyboard) -> list[Line]:
    """Narration of each shot with its time range."""
    return [(a / board.fps, b / board.fps, s.narration)
            for s, (a, b) in zip(board.shots, board.frames()) if s.narration.strip()]


def analyse(
    narration: Sequence[Line], transcript: str | None = None,
    transcribe: Callable[[Path], str] | None = None, audio: str | Path | None = None,
) -> tuple[dict, list[Finding]]:
    """Give the transcript, or a callable that makes one from the audio file."""
    if comparison is None:
        return {"checked": False, "reason": "vn.comparison is unavailable"}, []
    narration = [line for line in narration if line[2].strip()]
    if transcript is None and transcribe and audio and narration:
        transcript = transcribe(Path(audio))
    if transcript is None or not narration:
        return {"checked": False, "reason": "no transcript or no narration"}, []
    result = comparison.compare(" ".join(text for *_, text in narration), transcript)
    # Word position in the whole text gives the line, and so the time.
    owner = [k for k, line in enumerate(narration) for _ in comparison.clean(line[2])]
    grouped: dict[int, list[str]] = {}
    for item in result["differences"]:
        k = owner[min(item["index"], len(owner) - 1)] if owner else 0
        grouped.setdefault(k, []).append(
            f"'{item['expected'] or '-'}' heard as '{item['heard'] or '-'}'"
        )
    findings = [
        Finding(
            check="transcript_mismatch", severity="info",
            start=round(narration[k][0], 3), end=round(narration[k][1], 3),
            evidence=f"{len(items)} word(s) differ: " + "; ".join(items[:6]),
            fix="Listen to this line. The recogniser may be wrong, not the voice.",
        )
        for k, items in sorted(grouped.items())
    ]
    return {"checked": True, "words": result["words"], "errors": result["errors"],
            "wer": result["wer"], "heard": result["heard"]}, findings
