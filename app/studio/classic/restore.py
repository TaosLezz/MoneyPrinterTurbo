"""Restore the saved parameters of an earlier classic run into form fields. Streamlit-free.

The old page saved ``script.json`` (script, terms, params) in the task folder. Values that point to files on
this machine never leave the server: they are listed in ``cannot_restore`` with the reason, and the form asks
the person to upload them again.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field, ValidationError

from app.studio.classic.models import ClassicVideoRequest
from app.studio.errors import StudioError
from app.utils import utils

_TASK_ID = re.compile(r"^[A-Za-z0-9_-]{8,64}$")

# Fields whose saved value is a path on this machine (or a list of them): never returned.
PATH_FIELDS: dict[str, str] = {
    "custom_audio_file": "Giọng đọc tự tải lên không lưu lại trên máy này. Hãy tải file lên lại.",
    "video_materials": "Tư liệu tự tải lên không lưu lại trên máy này. Hãy tải lại trong bước Nguồn hình ảnh.",
    "bgm_file": "Nhạc nền tự tải lên không lưu lại trên máy này. Hãy tải file lên lại.",
}


class RestoreGap(BaseModel):
    field: str
    reason: str


class RestoreOut(BaseModel):
    task_id: str
    subject: str
    script: str = ""
    terms: list[str] = Field(default_factory=list)
    params: dict[str, Any]
    cannot_restore: list[RestoreGap] = Field(default_factory=list)


def _task_script_path(task_id: str) -> Path:
    if not _TASK_ID.match(task_id):
        raise StudioError(404, "task_not_found", "Không tìm thấy video này.", "Chọn video khác trong lịch sử.")
    root = Path(utils.task_dir()).resolve()
    folder = (root / task_id).resolve()
    if folder.parent != root or not folder.is_dir():
        raise StudioError(404, "task_not_found", "Không tìm thấy video này.", "Chọn video khác trong lịch sử.")
    return folder / "script.json"


def load_saved(task_id: str) -> dict[str, Any]:
    path = _task_script_path(task_id)
    try:
        with open(path, encoding="utf-8") as file:
            payload = json.load(file)
    except (OSError, ValueError):
        payload = None
    if not isinstance(payload, dict) or not isinstance(payload.get("params"), dict):
        raise StudioError(
            409, "not_restorable", "Video này không còn thông số đã lưu.", "Tạo video mới với thông số mong muốn.",
        )
    return payload


def restore(task_id: str) -> RestoreOut:
    saved = load_saved(task_id)
    raw = dict(saved["params"])
    gaps: list[RestoreGap] = []

    bgm_type = raw.get("bgm_type")
    for field, reason in PATH_FIELDS.items():
        value = raw.pop(field, None)
        if field == "bgm_file" and bgm_type == "preset":
            # A preset is a name of a bundled track, not a file of this machine: keep it.
            raw[field] = value
            continue
        if value in (None, "", []):
            continue
        gaps.append(RestoreGap(field=field, reason=reason))

    if raw.get("video_source") == "local" and not any(g.field == "video_materials" for g in gaps):
        gaps.append(RestoreGap(field="video_materials", reason=PATH_FIELDS["video_materials"]))
    raw["video_materials"] = []

    script = saved.get("script") if isinstance(saved.get("script"), str) else ""
    terms_raw = saved.get("search_terms")
    terms = [str(item) for item in terms_raw] if isinstance(terms_raw, list) else []

    try:
        params = ClassicVideoRequest.model_validate(raw)
    except ValidationError as exc:
        fields = sorted({str(err["loc"][0]) for err in exc.errors() if err.get("loc")})
        raise StudioError(
            409, "not_restorable",
            "Một số thông số đã lưu không còn hợp lệ: " + ", ".join(fields),
            "Tạo video mới với thông số mong muốn.",
        ) from exc

    dumped = params.model_dump(mode="json", warnings=False)
    for field in PATH_FIELDS:
        if field == "bgm_file" and bgm_type == "preset":
            continue
        dumped.pop(field, None)
    dumped["video_materials"] = []
    return RestoreOut(
        task_id=task_id,
        subject=str(dumped.get("video_subject") or script[:40] or task_id),
        script=script,
        terms=terms,
        params=dumped,
        cannot_restore=gaps,
    )
