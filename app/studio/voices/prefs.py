"""Favourites and recents of voices, stored on this machine in the app data folder (never in the browser)."""

import json
import os
import tempfile
from pathlib import Path

from app.paths import storage_root

MAX_RECENT = 20
MAX_IDS = 500


def prefs_path() -> Path:
    override = os.environ.get("MPT_STUDIO_DATA")
    folder = Path(override) if override else storage_root() / "studio"
    return folder / "voice_prefs.json"


def read() -> dict:
    path = prefs_path()
    try:
        data = json.loads(path.read_text("utf-8"))
    except (OSError, ValueError):
        data = {}
    favourites = [str(v) for v in data.get("favourites", []) if isinstance(v, str)]
    recents = [str(v) for v in data.get("recents", []) if isinstance(v, str)]
    return {"favourites": favourites[:MAX_IDS], "recents": recents[:MAX_RECENT]}


def write(data: dict) -> None:
    path = prefs_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def set_favourite(voice_id: str, on: bool) -> dict:
    data = read()
    ids = [v for v in data["favourites"] if v != voice_id]
    if on:
        ids.insert(0, voice_id)
    data["favourites"] = ids[:MAX_IDS]
    write(data)
    return data


def remember_recent(voice_id: str) -> dict:
    data = read()
    data["recents"] = ([voice_id] + [v for v in data["recents"] if v != voice_id])[:MAX_RECENT]
    write(data)
    return data
