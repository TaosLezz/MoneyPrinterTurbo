"""Characters of a video and the voice each one speaks with.

Stored as one versioned JSON file in the app data folder. Every write carries the revision the
client read; a stale write is refused (409) instead of overwriting another change. Locked voices
are never changed by casting. The built-in sitcom cast (Bố Bình, Mẹ Ly, Vinh) is created on
first read and can be edited, but not deleted.
"""

from __future__ import annotations

import json
import os
import tempfile
import threading
import uuid
from pathlib import Path
from typing import Any

from app.studio.errors import StudioError
from app.studio.voices.catalog import normalise

BUILT_IN = (
    {"id": "binh", "name": "Bố Bình", "role": "Bố", "personality": "Trầm, điềm đạm, hay lo xa.",
     "traits": ["nam", "trầm"], "voice_id": "Binh"},
    {"id": "ly", "name": "Mẹ Ly", "role": "Mẹ", "personality": "Ấm áp, nhanh nhẹn, hay nhắc nhở.",
     "traits": ["nữ", "ấm"], "voice_id": "Ly"},
    {"id": "vinh", "name": "Vinh", "role": "Con", "personality": "Trẻ, sáng, hay hỏi.",
     "traits": ["nam", "trẻ", "sáng"], "voice_id": "Vinh"},
)
MAX_CHARACTERS = 50
_LOCK = threading.Lock()


def store_path() -> Path:
    from app.studio.voices.previews import data_dir

    return data_dir() / "characters.json"


def _built_in_items() -> list[dict[str, Any]]:
    return [{**item, "locked": False, "built_in": True} for item in BUILT_IN]


def _read() -> dict[str, Any]:
    path = store_path()
    try:
        data = json.loads(path.read_text("utf-8"))
        items = data.get("items")
        revision = int(data.get("revision", 0))
        if isinstance(items, list):
            return {"revision": revision, "items": items}
    except (OSError, ValueError, TypeError):
        pass
    return {"revision": 1, "items": _built_in_items()}


def _write(data: dict[str, Any]) -> None:
    path = store_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def list_characters() -> dict[str, Any]:
    with _LOCK:
        return _read()


def _check_revision(data: dict[str, Any], revision: int | None) -> None:
    if revision != data["revision"]:
        raise StudioError(409, "revision_conflict", "Danh sách nhân vật vừa được sửa ở nơi khác.",
                          "Tải lại danh sách rồi thử lại.")


def _find(items: list[dict[str, Any]], character_id: str) -> dict[str, Any]:
    item = next((i for i in items if i["id"] == character_id), None)
    if item is None:
        raise StudioError(404, "not_found", "Không tìm thấy nhân vật này.")
    return item


def create(revision: int | None, fields: dict[str, Any]) -> dict[str, Any]:
    with _LOCK:
        data = _read()
        _check_revision(data, revision)
        if len(data["items"]) >= MAX_CHARACTERS:
            raise StudioError(409, "too_many", "Đã đủ số nhân vật cho một video.", "Xóa bớt nhân vật cũ.")
        item = {"id": uuid.uuid4().hex[:12], "locked": False, "built_in": False, **_clean(fields)}
        data["items"].append(item)
        data["revision"] += 1
        _write(data)
        return item


def update(character_id: str, revision: int | None, fields: dict[str, Any]) -> dict[str, Any]:
    with _LOCK:
        data = _read()
        _check_revision(data, revision)
        item = _find(data["items"], character_id)
        if item.get("locked") and "voice_id" in fields and fields["voice_id"] != item.get("voice_id"):
            if fields.get("locked") is not False:
                raise StudioError(409, "locked", "Giọng của nhân vật này đã khóa.",
                                  "Mở khóa trước khi đổi giọng.")
        item.update(_clean(fields, partial=True))
        data["revision"] += 1
        _write(data)
        return item


def delete(character_id: str, revision: int | None) -> None:
    with _LOCK:
        data = _read()
        _check_revision(data, revision)
        item = _find(data["items"], character_id)
        if item.get("built_in"):
            raise StudioError(409, "built_in", "Không xóa được nhân vật có sẵn.",
                              "Có thể đổi giọng hoặc tính cách của nhân vật này.")
        data["items"] = [i for i in data["items"] if i["id"] != character_id]
        data["revision"] += 1
        _write(data)


def _clean(fields: dict[str, Any], partial: bool = False) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key in ("name", "role", "personality"):
        if key in fields and fields[key] is not None:
            out[key] = " ".join(str(fields[key]).split())[:80 if key != "personality" else 300]
    if "traits" in fields and fields["traits"] is not None:
        out["traits"] = [" ".join(str(t).split())[:24] for t in fields["traits"] if str(t).strip()][:12]
    if "voice_id" in fields:
        out["voice_id"] = fields["voice_id"] or None
    if "locked" in fields and fields["locked"] is not None:
        out["locked"] = bool(fields["locked"])
    if not partial and not out.get("name"):
        raise StudioError(422, "name_required", "Nhập tên nhân vật.")
    return out


GENDER_WORDS = {"nam": "male", "nu": "female"}  # keys are normalised (no accents)


def _score(traits: list[str], voice: Any) -> tuple[int, list[str]]:
    """Plain rules: a trait counts when it appears in the voice's stated gender, style or name."""
    haystack = normalise(" ".join([voice.name, voice.gender or "", *voice.style]))
    gender = normalise(voice.gender or "")
    hits: list[str] = []
    for trait in traits:
        t = normalise(trait)
        if t in GENDER_WORDS:
            if gender.startswith(GENDER_WORDS[t]):
                hits.append(trait)
        elif t and t in haystack:
            hits.append(trait)
    return len(hits), hits


def cast_by_rules(roles: list[dict[str, Any]], pool: list[Any], characters: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """One voice per role from ready voices, distinct across roles, locked and saved voices kept.

    Rule order: locked voice, then the character's saved voice (if ready), then the voice whose
    stated gender, style or name best matches the traits (ties keep the list order).
    """
    ready = {v.id: v for v in pool if v.state == "ready"}
    if not ready:
        raise StudioError(424, "no_ready_voice", "Chưa có giọng nào sẵn sàng để phân vai.",
                          "Thêm khóa cho một dịch vụ giọng hoặc cài giọng trên máy.")
    chosen: set[str] = set()
    out: list[dict[str, Any]] = []
    for role in roles:
        character = characters.get(role.get("character_id") or "")
        traits = list(role.get("traits") or (character or {}).get("traits") or [])
        saved = (character or {}).get("voice_id")
        if character and saved and (character.get("locked") or saved in ready) and (
                character.get("locked") or saved not in chosen):
            reason = ("Giọng đã khóa cho nhân vật này." if character.get("locked")
                      else "Giữ giọng đã gắn cho nhân vật này.")
            chosen.add(saved)
            out.append({"voice_id": saved, "reason": reason, "scores": None})
            continue
        candidates = [v for vid, v in ready.items() if vid not in chosen] or list(ready.values())
        ranked = sorted(candidates, key=lambda v: (-_score(traits, v)[0], v.name, v.id))
        best = ranked[0]
        hits = _score(traits, best)[1]
        if hits:
            reason = "Chọn vì khớp với đặc điểm: " + ", ".join(hits) + "."
        else:
            reason = "Không có giọng nào khớp rõ đặc điểm này, nên chọn giọng sẵn sàng đầu tiên."
        chosen.add(best.id)
        out.append({"voice_id": best.id, "reason": reason, "scores": None})
    return out
