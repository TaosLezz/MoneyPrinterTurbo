"""Storyboards the Creative Engine can build: written from topics, and bundled examples.

Mirrors ``webui/features/creative.py:boards`` so that both UIs list the same storyboards.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
from datetime import datetime
from pathlib import Path

from pydantic import BaseModel, Field

from app.creative import pipeline
from app.creative.contracts import Storyboard, load
from app.creative.planner.research import is_unverified
from app.studio import media as media_service
from app.studio.contracts import MediaRef
from app.studio.errors import not_found

EXAMPLES = Path(__file__).resolve().parents[2] / "creative" / "examples"
FORMAT_LABELS = {
    "what_if": "Điều gì xảy ra nếu",
    "size_comparison": "So sánh kích thước",
    "cinematic_journey": "Hành trình điện ảnh",
    "animated_story": "Truyện có nhân vật",
    "satisfying_loop": "Vòng lặp thỏa mãn",
    "stick_figure": "Người que",
    "infographic": "Đồ họa thông tin",
    "science_explainer": "Giải thích khoa học",
}


def revision_of(text: str) -> str:
    """Version of a storyboard file: an edit must name the one it was made from."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def _finished_film(path: Path, origin: str) -> MediaRef | None:
    """The newest finished video of a made storyboard: its real still is the poster. Examples have none."""
    if origin != "made":
        return None
    made = media_service.root_path("creative-videos")
    videos = [p for p in path.parent.glob("*.mp4") if p.is_file() and ".part" not in p.name]
    if not videos:
        return None
    newest = max(videos, key=lambda p: p.stat().st_mtime)
    return media_service.ref("creative-videos", newest.relative_to(made).as_posix())


class BoardItem(BaseModel):
    id: str = Field(description="Opaque id; pass it back unchanged")
    title: str
    origin: str = Field(description="'made' (written from a topic) or 'example'")
    format: str
    format_label: str
    language: str
    seconds: float
    shots: int
    width: int
    height: int
    created_at: str = ""
    problems: list[str] = Field([], description="Problems that would stop a build, in plain Vietnamese")
    film: MediaRef | None = Field(None, description="Finished video of this storyboard; its poster is the still")


class BoardDetail(BoardItem):
    revision: str = Field(description="Version of the file; pass it back in an edit")
    shots_detail: list[dict] = Field([], description="Per shot: id, seconds, visual, narration, kit")
    credits: list[str] = []
    facts: list[dict] = Field([], description="Facts with sources; unverified ones are flagged")


def _encode(relative: str) -> str:
    return base64.urlsafe_b64encode(relative.encode("utf-8")).decode("ascii").rstrip("=")


def _decode(token: str) -> str:
    try:
        padded = token + "=" * (-len(token) % 4)
        return base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8")
    except (ValueError, binascii.Error, UnicodeDecodeError):
        raise not_found("kịch bản này") from None


def _resolve(token: str) -> tuple[Path, str]:
    """Token → (file, origin). Only the engine's two folders are ever read."""
    relative = _decode(token)
    if relative.startswith("videos/"):
        rel = relative[len("videos/"):]
        path = media_service.resolve("creative-videos", rel)
        if path.name != "directed.json":
            raise not_found("kịch bản này")
        return path, "made"
    if relative.startswith("examples/"):
        path = (EXAMPLES / relative[len("examples/"):]).resolve()
        root = EXAMPLES.resolve()
        if path.suffix != ".json" or root not in path.parents or not path.is_file():
            raise not_found("kịch bản này")
        return path, "example"
    raise not_found("kịch bản này")


def _sort_key(path: Path) -> tuple:
    return (path.parent.name != "ocean", str(path))


def _candidates() -> list[tuple[str, Path]]:
    """Made storyboards newest first, then examples ('ocean' first), as the old page lists them."""
    made = media_service.root_path("creative-videos")
    found: list[tuple[str, Path]] = []
    if made.is_dir():
        paths = [*made.glob("*/directed.json"), *made.glob("*/*/directed.json")]
        paths = [p for p in paths if p.is_file() and not p.is_symlink()]
        for path in sorted(paths, key=lambda p: p.stat().st_mtime, reverse=True):
            found.append((f"videos/{path.relative_to(made).as_posix()}", path))
    if EXAMPLES.is_dir():
        for path in sorted(EXAMPLES.rglob("*.json"), key=_sort_key):
            found.append((f"examples/{path.relative_to(EXAMPLES).as_posix()}", path))
    return found


def _problems(board: Storyboard) -> list[str]:
    try:
        return list(pipeline.check(board))
    except Exception:  # the engine's own check failing must show as a problem, not a 500
        return ["Không kiểm tra được kịch bản này, hãy thử lại hoặc chọn kịch bản khác."]


def _item(token: str, path: Path, origin: str, board: Storyboard) -> BoardItem:
    seconds = board.frames()[-1][1] / board.fps
    created = ""
    if origin == "made":
        created = datetime.fromtimestamp(path.stat().st_mtime).isoformat(timespec="minutes")
    return BoardItem(
        id=token,
        title=board.title,
        origin=origin,
        format=board.format.value,
        format_label=FORMAT_LABELS.get(board.format.value, board.format.value),
        language=board.language,
        seconds=round(seconds, 1),
        shots=len(board.shots),
        width=board.width,
        height=board.height,
        created_at=created,
        problems=_problems(board),
        film=_finished_film(path, origin),
    )


def list_boards() -> list[BoardItem]:
    items = []
    for relative, path in _candidates():
        try:
            board = load(Storyboard, path)
        except (OSError, ValueError):
            continue  # broken files are skipped, as before
        origin = "made" if relative.startswith("videos/") else "example"
        items.append(_item(_encode(relative), path, origin, board))
    return items


def get_board(token: str) -> BoardDetail:
    path, origin = _resolve(token)
    try:
        board = load(Storyboard, path)
    except (OSError, ValueError):
        raise not_found("kịch bản này") from None
    base = _item(token, path, origin, board)
    shots = []
    for shot, (first, _) in zip(board.shots, board.frames()):
        shots.append({
            "id": shot.id,
            "seconds": round(shot.duration, 2),
            "start": round(first / board.fps, 2),
            "visual": shot.visual,
            "narration": shot.narration,
            "kit": shot.kit,
        })
    facts = [
        {
            "id": f.id,
            "claim": f.claim,
            "kind": f.kind,
            "verified": not is_unverified(f) and bool(f.sources or f.check),
            "check": f.check,
            "sources": [s.model_dump() for s in f.sources],
        }
        for f in board.facts
    ]
    revision = revision_of(path.read_text("utf-8"))
    return BoardDetail(**base.model_dump(), revision=revision, shots_detail=shots, facts=facts,
                       credits=board.credits)
