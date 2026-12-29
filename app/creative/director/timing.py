"""Shot lengths from measured speech: varied, frame exact, inside the brief."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from types import SimpleNamespace

from app.creative.contracts import Issue, Script, Storyboard

TOLERANCE = 0.10
TIGHT = 0.15  # least silence around a line before cuts sound clipped
STEP = 0.35  # neighbours closer than this feel like a metronome
SILENT_MIN = 1.2
# purpose: (room around the line, least time to read the picture, share of spare time)
PACE = {
    "hook": (0.2, 1.6, 0.6),
    "setup": (0.35, 2.0, 1.0),
    "build": (0.35, 1.8, 1.0),
    "turn": (0.5, 1.6, 0.9),
    "reveal": (0.8, 2.6, 1.8),
    "payoff": (0.7, 2.4, 1.5),
    "loop": (0.2, 1.4, 0.5),
}


@dataclass(frozen=True)
class Slot:
    id: str
    purpose: str
    start: float
    duration: float
    speech: float


@dataclass
class Timing:
    slots: list[Slot]
    issues: list[Issue] = field(default_factory=list)

    @property
    def total(self) -> float:
        return sum(s.duration for s in self.slots)

    @property
    def fits(self) -> bool:
        return not any(i.severity == "blocker" for i in self.issues)


def estimate(text: str, language: str) -> float:
    """Rough spoken seconds, for drafts only. Measure the real voice when it exists."""
    words = re.findall(r"\w+", text)
    digits = sum(len(w) for w in words if w.isdigit())
    spoken = sum(not w.isdigit() for w in words) + digits * 1.3
    pauses = len(re.findall(r"[.!?…;:,](?:\s|$)", text))
    # A written Vietnamese word is one syllable; an English one averages 1.5.
    return spoken / (4.4 if language == "vi" else 2.7) + 0.15 * pauses


def _edges(durations, fps):
    """The storyboard's own rounding, so slots and rendered frames agree."""
    shots = [SimpleNamespace(duration=d) for d in durations]
    return Storyboard.frames(SimpleNamespace(shots=shots, fps=fps))


def _vary(lengths, floors):
    """Move time between neighbours of nearly equal length. Keeps the total."""
    for i in range(len(lengths) - 1):
        gap = lengths[i + 1] - lengths[i]
        if abs(gap) >= STEP:
            continue
        # Widening the gap away from the shot before keeps that pair apart too.
        rising = gap > 0 if i == 0 else lengths[i] < lengths[i - 1]
        for up in (rising, not rising):
            give, take = (i, i + 1) if up else (i + 1, i)
            move = (STEP + 0.05 - (gap if up else -gap)) / 2
            if lengths[give] - move >= floors[give]:
                lengths[give] -= move
                lengths[take] += move
                break
    return lengths


def allocate(items: list[tuple[str, str, float]], duration: float, fps: int = 30) -> Timing:
    """Lengths for [(id, beat purpose, measured speech seconds)]."""
    if not items:
        raise ValueError("Nothing to time")
    if any(p not in PACE for _, p, _ in items):
        raise ValueError(f"Purposes are {', '.join(PACE)}")
    if any(not (s >= 0 and math.isfinite(s)) for _, _, s in items):
        raise ValueError("Speech lengths must be zero or more seconds")
    frame = 1 / fps
    floors = [max(s + TIGHT, 0.8) + frame if s else SILENT_MIN for _, _, s in items]
    wanted = [max(s + PACE[p][0], PACE[p][1]) if s else PACE[p][1] for _, p, s in items]
    wanted = [max(w, f) for w, f in zip(wanted, floors)]
    issues = []
    spare = duration - sum(wanted)
    if spare >= 0:
        shares = [PACE[p][2] * (1 if s else 1.4) for _, p, s in items]
        lengths = [w + spare * x / sum(shares) for w, x in zip(wanted, shares)]
    else:
        most = duration * (1 + TOLERANCE) - len(items) * frame
        room = sum(wanted) - sum(floors)
        keep = min(1.0, max(0.0, (most - sum(floors)) / room)) if room > 0 else 0.0
        lengths = [f + (w - f) * keep for w, f in zip(wanted, floors)]
        if sum(floors) > most:
            over = sum(floors) - most
            issues.append(Issue(
                where="timing", severity="blocker",
                problem=f"The narration needs {sum(floors):.1f} s but {duration:g} s "
                f"allows at most {duration * (1 + TOLERANCE):.1f} s",
                fix=f"Cut about {over:.1f} s of narration, or drop a beat",
            ))
    lengths = _vary(lengths, floors)
    slots = [
        Slot(ident, purpose, first / fps, (last - first) / fps, speech)
        for (ident, purpose, speech), (first, last) in zip(items, _edges(lengths, fps))
    ]
    for slot in slots:
        if slot.duration > 6 and slot.speech < slot.duration * 0.4:
            issues.append(Issue(
                where=slot.id, severity="minor",
                problem=f"{slot.duration:.1f} s with only {slot.speech:.1f} s of speech",
                fix="Split it into more shots or add an event halfway",
            ))
    return Timing(slots, issues)


def from_script(
    script: Script, speech: dict[str, float] | None, duration: float, fps: int = 30
) -> Timing:
    """One slot per beat. speech maps beat id to measured seconds; None estimates."""
    items = []
    for beat in script.beats:
        text = beat.narration.strip()
        if not text:
            seconds = 0.0
        elif speech is None:
            seconds = estimate(text, script.language)
        elif beat.id in speech:
            seconds = speech[beat.id]
        else:
            raise ValueError(f"{beat.id}: narrated but no speech length was measured")
        items.append((beat.id, beat.purpose, seconds))
    return allocate(items, duration, fps)


def retime(
    board: Storyboard, purposes: dict[str, str], speech: dict[str, float],
    duration: float,
) -> tuple[Storyboard, Timing]:
    """Fit a board to its recorded voice. Both dicts are keyed by shot id.

    Cues, readouts and kit keyframes are not moved: run storyboard.check after.
    """
    for shot in board.shots:
        if shot.narration.strip() and shot.id not in speech:
            raise ValueError(f"{shot.id}: narrated but no speech length was measured")
    timing = allocate(
        [(s.id, purposes.get(s.id, "build"), speech.get(s.id, 0.0)) for s in board.shots],
        duration, board.fps,
    )
    data = board.model_dump()
    for shot, slot in zip(data["shots"], timing.slots):
        shot["duration"] = slot.duration
    return Storyboard.model_validate(data).timed(), timing
