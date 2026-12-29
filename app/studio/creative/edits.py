"""Edit a written storyboard: only what the engine accepts, saved as a new version.

The original file is never changed. An edit is validated by the engine's own contract
(``Storyboard``) and checked by ``pipeline.check``; a problem refuses the save. A stale
revision (someone else saved first) is refused with 409.

Which shots get drawn again follows ``app/creative/render.py:context``: that function's
docstring says a shot's words, sounds and labels do not render its picture again. The
picture inputs are the kit, the camera, the parameters, the shot length, and the board's
seed, fps and size. This is read from that code, not measured by running the engine.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import uuid
from pathlib import Path

from pydantic import BaseModel, Field, ValidationError

from app.creative import pipeline
from app.creative.contracts import Storyboard, load
from app.studio import media as media_service
from app.studio.creative import boards as boards_service
from app.studio.creative.builds import gathered
from app.studio.errors import StudioError

PICTURE_FIELDS = ("kit", "camera", "params")
BOARD_PICTURE_FIELDS = ("seed", "fps", "width", "height")


class ShotEdit(BaseModel):
    id: str
    narration: str | None = Field(None, max_length=600)
    duration: float | None = Field(None, gt=0, le=120)
    hud_text: dict[str, str] = Field({}, description="Index of a label in the shot's hud list → new text")


class EditIn(BaseModel):
    revision: str = Field(description="Revision the edit was made from (from the storyboard detail)")
    title: str | None = Field(None, max_length=200)
    shots: list[ShotEdit] = []


class EditResult(BaseModel):
    token: str
    revision: str
    redraw_shots: list[str] = Field([], description="Shots whose picture the engine will draw again")
    sound_only_shots: list[str] = Field([], description="Shots whose words or labels change, picture kept")


def revision_of(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def _videos() -> Path:
    return media_service.root_path("creative-videos")


def _next_folder(base: str) -> Path:
    root = _videos()
    root.mkdir(parents=True, exist_ok=True)
    numbers = [int(m.group(1)) for p in root.iterdir() if (m := re.fullmatch(rf"{re.escape(base)}-v(\d+)", p.name))]
    return root / f"{base}-v{max(numbers, default=0) + 1}"


def _safe_base(board_id: str) -> str:
    return re.sub(r"[^a-z0-9-]+", "-", board_id.lower()).strip("-") or "storyboard"


def apply(token: str, body: EditIn) -> EditResult:
    path, origin = boards_service._resolve(token)
    text = path.read_text("utf-8")
    current = revision_of(text)
    if body.revision != current:
        raise StudioError(409, "stale_revision", "Kịch bản này đã được sửa ở chỗ khác.",
                          "Tải lại kịch bản rồi sửa lại.")
    data = json.loads(text)
    by_id = {s["id"]: s for s in data["shots"]}
    changed_words = []
    for edit in body.shots:
        if edit.id not in by_id:
            raise StudioError(422, "unknown_shot", f"Không có cảnh {edit.id} trong kịch bản.",
                              "Chọn lại cảnh từ danh sách.")
        shot = by_id[edit.id]
        before = json.dumps(shot, sort_keys=True)
        if edit.narration is not None:
            shot["narration"] = edit.narration
        if edit.duration is not None and edit.duration != shot["duration"]:
            shot["duration"] = edit.duration
        for index, value in edit.hud_text.items():
            hud = shot.get("hud", [])
            if not index.isdigit() or int(index) >= len(hud):
                raise StudioError(422, "unknown_label", "Không có nhãn này trong cảnh.",
                                  "Chọn lại nhãn từ danh sách.")
            hud[int(index)]["text"] = value
        if body.title is not None:
            data["title"] = body.title
        if json.dumps(shot, sort_keys=True) != before:
            changed_words.append(edit.id)
    try:
        board = Storyboard.model_validate(data)
    except ValidationError as exc:
        reason = "; ".join(e["msg"] for e in exc.errors()[:3])
        raise StudioError(422, "storyboard_invalid", "Kịch bản sau khi sửa không hợp lệ.", reason) from None
    problems = pipeline.check(board)
    if problems:
        raise StudioError(422, "storyboard_problems", "Kịch bản sau khi sửa còn lỗi: " + "; ".join(gathered(problems)),
                          "Sửa các mục đó rồi lưu lại.")
    old = load(Storyboard, path)
    redraw = _picture_changes(old, board)
    all_changed = sorted(set(changed_words) | set(redraw))
    folder = _next_folder(_safe_base(board.id))
    folder.mkdir(parents=True)
    target = folder / "directed.json"
    temp = target.with_name(f"directed.{uuid.uuid4().hex[:8]}.tmp")
    temp.write_text(board.model_dump_json(indent=1), "utf-8")
    os.replace(temp, target)
    (folder / "edit.json").write_text(json.dumps({
        "from": token, "from_revision": current, "changed": all_changed,
    }, ensure_ascii=False, indent=1), "utf-8")
    new_token = boards_service._encode(f"videos/{target.relative_to(_videos()).as_posix()}")
    return EditResult(
        token=new_token, revision=revision_of(target.read_text("utf-8")),
        redraw_shots=redraw, sound_only_shots=[i for i in changed_words if i not in redraw],
    )


def _picture_changes(old: Storyboard, new: Storyboard) -> list[str]:
    if any(getattr(old, f) != getattr(new, f) for f in BOARD_PICTURE_FIELDS):
        return [s.id for s in new.shots]
    old_shots = {s.id: s for s in old.shots}
    redraw = []
    for shot in new.shots:
        prior = old_shots.get(shot.id)
        if prior is None or prior.kit != shot.kit or prior.camera != shot.camera or prior.params != shot.params:
            redraw.append(shot.id)
            continue
        if prior.duration != shot.duration:
            redraw.append(shot.id)
    return redraw
