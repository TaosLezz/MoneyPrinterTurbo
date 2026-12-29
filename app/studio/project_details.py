"""What a project contains, as the engine wrote it. Shared by the Source adapters and the projects read model.

Rule: a field is filled only from something the engine wrote. When the engine did not write it, the
field is ``null`` (the page leaves it out). Never a guess, never a placeholder. Paths on this machine
never appear: file entries carry a name relative to the engine folder and a size.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

MAX_FILES = 200


class ProjectScene(BaseModel):
    index: int = Field(description="1-based order the engine used")
    name: str | None = Field(None, description="The engine's own name for the shot, when it has one")
    start: float | None = Field(None, description="Seconds from the start of the video, when the engine wrote it")
    end: float | None = Field(None, description="Seconds from the start of the video, when the engine wrote it")
    text: str | None = Field(None, description="Spoken or on-screen text of the scene")


class ProjectVoice(BaseModel):
    name: str


class ProjectSource(BaseModel):
    name: str
    licence: str | None = Field(None, description="Only when the engine wrote a licence")
    url: str | None = Field(None, description="Only when the engine wrote a link")


class ProjectFinding(BaseModel):
    level: Literal["info", "warning"]
    text: str
    at: float | None = Field(None, description="Seconds into the video, when the finding has a time")


class ProjectVersion(BaseModel):
    name: str
    size: int | None = None
    created_at: float | None = None
    final: bool | None = Field(None, description="True for the file the engine marked as the result")


class ProjectFile(BaseModel):
    name: str = Field(description="Path inside the engine folder, with / separators")
    size: int | None = None
    modified_at: float | None = None


class ProjectExtras(BaseModel):
    """Everything an engine can tell about one project. ``None`` means unknown."""

    scenes: list[ProjectScene] | None = None
    script: str | None = None
    voices: list[ProjectVoice] | None = None
    sources: list[ProjectSource] | None = None
    findings: list[ProjectFinding] | None = None
    versions: list[ProjectVersion] | None = None
    engine_files: list[ProjectFile] | None = None


def read_json(path: Path) -> Any:
    """A JSON file or None. Missing, unreadable or broken files are unknown, never an error."""
    try:
        return json.loads(path.read_text("utf-8"))
    except (OSError, ValueError):
        return None


def as_text(value: Any) -> str | None:
    if isinstance(value, str) and value.strip():
        return " ".join(value.split())
    return None


def as_number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def finding_texts(values: Any, level: Literal["info", "warning"] = "warning") -> list[ProjectFinding]:
    """Engine messages that are plain text or a dict with a text/message field."""
    out: list[ProjectFinding] = []
    if not isinstance(values, list):
        return out
    for item in values:
        if isinstance(item, dict):
            text = as_text(item.get("text")) or as_text(item.get("message"))
            at = as_number(item.get("at"))
        else:
            text, at = as_text(item), None
        if text:
            out.append(ProjectFinding(level=level, text=text, at=at))
    return out


def folder_files(folder: Path, limit: int = MAX_FILES) -> list[ProjectFile] | None:
    """Every file under ``folder`` with its size, relative and sorted. None when the folder is missing."""
    if not folder.is_dir():
        return None
    found: list[ProjectFile] = []
    for root, _dirs, names in os.walk(folder):
        for name in names:
            path = Path(root) / name
            try:
                info = path.stat()
            except OSError:
                continue
            rel = path.relative_to(folder).as_posix()
            found.append(ProjectFile(name=rel, size=info.st_size, modified_at=info.st_mtime))
    found.sort(key=lambda item: item.name)
    return found[:limit]


def file_version(path: Path, final_name: str | None) -> ProjectVersion | None:
    try:
        info = path.stat()
    except OSError:
        return None
    return ProjectVersion(name=path.name, size=info.st_size, created_at=info.st_mtime,
                          final=(path.name == final_name) if final_name else None)


def parse_srt(text: str) -> list[ProjectScene]:
    """Cues of an SRT file: index, start, end, text. Times are seconds."""
    scenes: list[ProjectScene] = []
    for block in text.replace("\r\n", "\n").split("\n\n"):
        lines = [line for line in block.split("\n") if line.strip()]
        if len(lines) < 2 or "-->" not in lines[1]:
            continue
        start_raw, _, end_raw = lines[1].partition("-->")
        start, end = _srt_time(start_raw), _srt_time(end_raw)
        body = as_text(" ".join(lines[2:]))
        scenes.append(ProjectScene(index=len(scenes) + 1, start=start, end=end, text=body))
    return scenes


def _srt_time(value: str) -> float | None:
    parts = value.strip().replace(",", ".").split(":")
    try:
        hours, minutes, seconds = (float(p) for p in parts)
    except ValueError:
        return None
    return hours * 3600 + minutes * 60 + seconds
