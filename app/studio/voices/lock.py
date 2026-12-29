"""The voice lock of a character: "nhân vật → giọng", read by the engines that take a cast.

A lock is optional. Without one, an engine chooses its voices exactly as before (sitcom: by
audition, creative: the default narrator). A lock names a character of the store; its voice
wins over the automatic choice for that role or film.
"""

from __future__ import annotations

from app.studio.errors import StudioError
from app.studio.voices import characters

# Engines that read the store when a character is chosen for them.
ENGINES = ("sitcom", "creative")


def used_by() -> list[str]:
    """Every character can be chosen by both engines; the lock is only read when chosen."""
    return list(ENGINES)


def character_voice(character_id: str | None) -> tuple[str, str] | None:
    """(character name, voice id) of a stored character, or None when no lock was given."""
    if character_id is None or not character_id.strip():
        return None
    items = characters.list_characters()["items"]
    item = next((i for i in items if i["id"] == character_id.strip()), None)
    if item is None:
        raise StudioError(422, "character_missing", "Không tìm thấy nhân vật đã chọn.",
                          "Chọn lại nhân vật trong danh sách, hoặc để trống để máy tự chọn giọng.")
    voice = str(item.get("voice_id") or "").strip()
    if not voice:
        raise StudioError(422, "character_no_voice", f"{item['name']} chưa có giọng.",
                          "Chọn giọng cho nhân vật này ở trang Nhân vật, hoặc để trống.")
    return str(item["name"]), voice
