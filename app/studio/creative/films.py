"""Finished films of the Creative Engine: their video, storyboard, quality report and sources.

Only what the engine wrote is shown. A film without a review says so ("Chưa có người xem và
chấm"); the internal total is never called a pass.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from pydantic import BaseModel, Field

from app.creative.contracts import RUBRIC, CreativeResult, QualityReport, Storyboard, load
from app.creative.planner.research import is_unverified
from app.studio import media as media_service
from app.studio.contracts import MediaRef
from app.studio.errors import not_found

NO_REVIEW = "Đã đo kỹ thuật, chưa có người xem và chấm."
MADE_BY_ENGINE = {"directed.json", "storyboard.json"}


class FilmItem(BaseModel):
    id: str = Field(description="The film's folder name")
    title: str
    created_at: str
    seconds: float | None = None
    video: MediaRef | None = None
    videos: list[MediaRef] = []
    review_state: str = Field(description="'none', 'technical' (no reviewer) or 'scored'")
    total: float | None = None
    passed: bool = False


class Score(BaseModel):
    name: str
    points: float
    max_points: int
    evidence: str


class Finding(BaseModel):
    check: str
    severity: str
    start: float
    end: float
    evidence: str
    fix: str = ""


class Fact(BaseModel):
    claim: str
    kind: str
    unverified: bool
    sources: list[dict] = []
    check: str = ""


class Shot(BaseModel):
    id: str
    start: float
    seconds: float
    visual: str
    narration: str
    kit: str


class FilmDetail(FilmItem):
    shots: list[Shot] = []
    scores: list[Score] = []
    findings: list[Finding] = []
    facts: list[Fact] = []
    facts_warning: bool = False
    credits: list[str] = []
    kits_note: str = ""
    review_message: str = ""


def _folder(name: str) -> Path:
    if not name or "/" in name or "\\" in name or name in (".", "..") or name.startswith("."):
        raise not_found("phim này")
    root = media_service.root_path("creative-videos")
    folder = root / name
    if not folder.is_dir() or folder.is_symlink():
        raise not_found("phim này")
    return folder


def _films_root() -> Path:
    return media_service.root_path("creative-videos")


def _mp4s(folder: Path) -> list[Path]:
    """Finished videos, newest first. Partial downloads ('.part') are not finished."""
    found = [p for p in folder.glob("*.mp4") if p.is_file() and ".part" not in p.name]
    return sorted(found, key=lambda p: p.stat().st_mtime, reverse=True)


def _refs(folder: Path, videos: list[Path]) -> list[MediaRef]:
    refs = []
    for video in videos:
        rel = f"{folder.name}/{video.name}"
        refs.append(media_service.ref("creative-videos", rel))
    return refs


def _storyboard(folder: Path) -> Storyboard | None:
    for name in ("directed.json", "storyboard.json"):
        path = folder / name
        if path.is_file():
            try:
                return load(Storyboard, path)
            except (OSError, ValueError):
                return None
    return None


def _report(folder: Path) -> QualityReport | None:
    path = folder / "review" / "report.json"
    if not path.is_file():
        return None
    try:
        return load(QualityReport, path)
    except (OSError, ValueError):
        return None


def _state(report: QualityReport | None) -> tuple[str, float | None, bool]:
    if report is None:
        return "none", None, False
    if report.total is None:
        return "technical", None, False
    return "scored", report.total, report.passed


def _title(folder: Path, board: Storyboard | None) -> str:
    if board is not None:
        return board.title
    result = folder / "result.json"
    if result.is_file():
        try:
            data = load(CreativeResult, result)
            for video in data.videos:
                if video.idea is not None:
                    return video.idea.title
        except (OSError, ValueError, AttributeError):
            pass
    return folder.name


def _seconds(folder: Path, board: Storyboard | None) -> float | None:
    if board is not None:
        return round(board.frames()[-1][1] / board.fps, 1)
    output = folder / "output.json"
    if output.is_file():
        try:
            value = json.loads(output.read_text("utf-8")).get("seconds")
            return float(value) if value is not None else None
        except (OSError, ValueError, TypeError):
            return None
    return None


def list_films() -> list[FilmItem]:
    root = _films_root()
    if not root.is_dir():
        return []
    items = []
    folders = [f for f in root.iterdir() if f.is_dir() and not f.is_symlink() and not f.name.startswith(".")]
    for folder in sorted(folders, key=lambda f: f.stat().st_mtime, reverse=True):
        videos = _mp4s(folder)
        if not videos:
            continue
        board = _storyboard(folder)
        state, total, passed = _state(_report(folder))
        items.append(FilmItem(
            id=folder.name,
            title=_title(folder, board),
            created_at=datetime.fromtimestamp(folder.stat().st_mtime).isoformat(timespec="minutes"),
            seconds=_seconds(folder, board),
            video=_refs(folder, videos)[0],
            videos=_refs(folder, videos),
            review_state=state,
            total=total,
            passed=passed,
        ))
    return items


def get_film(name: str) -> FilmDetail:
    folder = _folder(name)
    videos = _mp4s(folder)
    board = _storyboard(folder)
    report = _report(folder)
    state, total, passed = _state(report)
    detail = FilmDetail(
        id=folder.name,
        title=_title(folder, board),
        created_at=datetime.fromtimestamp(folder.stat().st_mtime).isoformat(timespec="minutes"),
        seconds=_seconds(folder, board),
        video=_refs(folder, videos)[0] if videos else None,
        videos=_refs(folder, videos),
        review_state=state,
        total=total,
        passed=passed,
    )
    if report is None:
        detail.review_message = "Chưa có báo cáo chất lượng cho phim này."
    elif report.total is None:
        detail.review_message = NO_REVIEW
    if report is not None:
        detail.scores = [
            Score(name=k, points=s.points, max_points=RUBRIC[k], evidence=s.evidence)
            for k, s in report.scores.items()
        ]
        detail.findings = [
            Finding(check=f.check, severity=f.severity, start=f.start, end=f.end,
                    evidence=f.evidence, fix=f.fix)
            for f in report.findings
        ]
    if board is not None:
        detail.shots = [
            Shot(id=s.id, start=round(first / board.fps, 2), seconds=round(s.duration, 2),
                 visual=s.visual, narration=s.narration, kit=s.kit)
            for s, (first, _) in zip(board.shots, board.frames())
        ]
        detail.facts = [
            Fact(claim=f.claim, kind=f.kind, unverified=is_unverified(f),
                 sources=[s.model_dump() for s in f.sources], check=f.check)
            for f in board.facts
        ]
        detail.facts_warning = any(is_unverified(f) for f in board.facts)
    return detail
