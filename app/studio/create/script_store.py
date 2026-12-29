"""Saved scripts: one versioned JSON file per script, in the app's data folder.

Layout (``storage_root()/studio/scripts``)::

    <id>.json                 {"schema": 1, "revision": n, ...}   the current version
    trash/<id>-<stamp>.json   a deleted script, kept so that nothing is lost by mistake

Every save raises ``revision`` by one. An update must name the revision it was made from
(``base_revision``); a stale editor gets 409 instead of silently overwriting another tab's work.
"""

from __future__ import annotations

import json
import re
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from app.studio.create.models import (
    ImportIn,
    ScriptBody,
    ScriptLine,
    ScriptPage,
    ScriptRecord,
    ScriptSaveIn,
    ScriptStats,
    ScriptSummary,
)
from app.studio.errors import StudioError, not_found

SCHEMA = 1
ID_RE = re.compile(r"[a-f0-9]{12}")
WORDS_PER_SECOND = 4.0  # Review phim help: 110–130 words for 30 seconds, so about 3.7–4.3 a second
MAX_LINES = 400
_LOCK = threading.Lock()


def root() -> Path:
    from app.paths import storage_root

    return storage_root() / "studio" / "scripts"


def _file(script_id: str) -> Path:
    if not ID_RE.fullmatch(script_id or ""):
        raise not_found("kịch bản này")
    return root() / f"{script_id}.json"


def _write(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f"{path.name}.{uuid.uuid4().hex[:8]}.tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    temp.replace(path)


def _read(path: Path) -> dict[str, Any] | None:
    try:
        data = json.loads(path.read_text("utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or int(data.get("schema", 0)) > SCHEMA:
        return None  # written by a newer version of the app: left alone, not shown
    return data


def stats(lines: list[ScriptLine]) -> ScriptStats:
    words = sum(len(line.text.split()) for line in lines)
    return ScriptStats(word_count=words, line_count=len(lines),
                       reading_seconds=round(words / WORDS_PER_SECOND, 1))


def line_seconds(line: ScriptLine) -> float:
    """What the editor shows: the time the person set, else the reading estimate."""
    if line.seconds is not None:
        return line.seconds
    return round(len(line.text.split()) / WORDS_PER_SECOND, 1)


def _clean_lines(lines: list[ScriptLine]) -> list[ScriptLine]:
    if len(lines) > MAX_LINES:
        raise StudioError(422, "too_many_lines", f"Kịch bản tối đa {MAX_LINES} dòng.", "Tách thành nhiều kịch bản.")
    seen: set[str] = set()
    out: list[ScriptLine] = []
    for line in lines:
        line_id = line.id.strip() or uuid.uuid4().hex[:8]
        if line_id in seen:
            line_id = uuid.uuid4().hex[:8]
        seen.add(line_id)
        out.append(line.model_copy(update={"id": line_id, "text": line.text.strip()}))
    return out


def _record(data: dict[str, Any]) -> ScriptRecord:
    lines = [ScriptLine(**line) for line in data.get("lines", [])]
    return ScriptRecord(
        id=data["id"], title=data.get("title", ""), topic=data.get("topic", ""),
        lines=lines, target_engine=data.get("target_engine", "local"),
        revision=int(data["revision"]), created_at=float(data["created_at"]),
        updated_at=float(data["updated_at"]), reading_seconds=stats(lines).reading_seconds,
    )


def get(script_id: str) -> ScriptRecord:
    data = _read(_file(script_id))
    if data is None:
        raise not_found("kịch bản này")
    return _record(data)


def save(body: ScriptSaveIn, script_id: str | None = None) -> ScriptRecord:
    """Create when ``script_id`` is None, else update the revision the editor started from."""
    with _LOCK:
        now = time.time()
        lines = _clean_lines(body.lines)
        if script_id is None:
            new_id = uuid.uuid4().hex[:12]
            data = dict(schema=SCHEMA, id=new_id, revision=1, created_at=now, updated_at=now)
        else:
            current = _read(_file(script_id))
            if current is None:
                raise not_found("kịch bản này")
            if body.base_revision != current["revision"]:
                raise StudioError(409, "revision_conflict",
                                  "Kịch bản đã được sửa ở nơi khác.",
                                  "Tải lại kịch bản để xem bản mới nhất, rồi sửa tiếp.")
            data = dict(current, revision=int(current["revision"]) + 1, updated_at=now)
        data.update(
            title=body.title.strip(), topic=body.topic.strip(), target_engine=body.target_engine,
            lines=[line.model_dump() for line in lines],
        )
        _write(_file(data["id"]), data)
        return _record(data)


def duplicate(script_id: str) -> ScriptRecord:
    original = get(script_id)
    copy_body = ScriptSaveIn(
        title=f"{original.title or 'Kịch bản'} (bản sao)", topic=original.topic,
        lines=[line.model_copy(update={"id": ""}) for line in original.lines],
        target_engine=original.target_engine,
    )
    return save(copy_body)


def delete(script_id: str) -> None:
    path = _file(script_id)
    with _LOCK:
        if not path.is_file():
            raise not_found("kịch bản này")
        trash = root() / "trash"
        trash.mkdir(parents=True, exist_ok=True)
        path.replace(trash / f"{script_id}-{time.time_ns()}.json")


def list_trash() -> list[dict[str, Any]]:
    """Deleted scripts, newest first. ``trash_id`` is the file stem and is what restore takes."""
    folder = root() / "trash"
    rows = []
    if folder.is_dir():
        for path in folder.glob("*.json"):
            data = _read(path)
            stem_id, _, stamp = path.stem.partition("-")
            if data is None or not ID_RE.fullmatch(stem_id) or not stamp.isdigit():
                continue
            rows.append({"trash_id": path.stem, "script_id": stem_id, "title": data.get("title", ""),
                         "topic": data.get("topic", ""), "deleted_at": int(stamp) / 1_000_000_000,
                         "line_count": len(data.get("lines", []))})
    rows.sort(key=lambda row: row["deleted_at"], reverse=True)
    return rows


def restore(trash_id: str) -> ScriptRecord:
    if not re.fullmatch(r"[a-f0-9]{12}-\d{1,20}", trash_id or ""):
        raise not_found("kịch bản trong thùng rác")
    script_id = trash_id.split("-", 1)[0]
    with _LOCK:
        source = root() / "trash" / f"{trash_id}.json"
        if not source.is_file():
            raise not_found("kịch bản trong thùng rác")
        target = _file(script_id)
        if target.exists():
            raise StudioError(409, "id_taken", "Đã có kịch bản khác dùng mã này.",
                              "Không khôi phục được. Hãy sao chép nội dung thủ công.")
        source.replace(target)
    return get(script_id)


def _matches(data: dict[str, Any], needle: str) -> bool:
    haystack = " ".join([data.get("title", ""), data.get("topic", "")]
                        + [line.get("text", "") for line in data.get("lines", [])])
    return needle in haystack.casefold()


def list_scripts(query: str = "", offset: int = 0, limit: int = 50) -> ScriptPage:
    needle = " ".join(query.split()).casefold()
    base = root()
    rows: list[dict[str, Any]] = []
    if base.is_dir():
        for path in base.glob("*.json"):
            data = _read(path)
            if data is None or not ID_RE.fullmatch(str(data.get("id", ""))):
                continue
            if needle and not _matches(data, needle):
                continue
            rows.append(data)
    rows.sort(key=lambda d: float(d.get("updated_at", 0)), reverse=True)
    items = []
    for data in rows[offset: offset + limit]:
        lines = [ScriptLine(**line) for line in data.get("lines", [])]
        s = stats(lines)
        items.append(ScriptSummary(
            id=data["id"], title=data.get("title", ""), topic=data.get("topic", ""),
            target_engine=data.get("target_engine", "local"), line_count=s.line_count,
            word_count=s.word_count, reading_seconds=s.reading_seconds,
            revision=int(data["revision"]), updated_at=float(data["updated_at"]),
        ))
    return ScriptPage(items=items, total=len(rows))


def from_text(body: ImportIn) -> ScriptBody:
    """Plain text → lines, one per non-empty line. Not saved until the person saves it."""
    lines = [ScriptLine(text=" ".join(raw.split())) for raw in body.text.splitlines() if raw.strip()]
    return ScriptBody(title=body.title.strip(), topic=body.topic.strip(),
                      lines=_clean_lines(lines), target_engine=body.target_engine)


def export_text(record: ScriptRecord) -> str:
    rows = []
    for line in record.lines:
        rows.append(f"{line.speaker}: {line.text}" if line.speaker else line.text)
    return "\n".join(rows) + "\n"


def safe_name(title: str) -> str:
    cleaned = re.sub(r"[^\w\- ]+", "", title, flags=re.UNICODE).strip().replace(" ", "-")
    return cleaned[:60] or "kich-ban"
