"""Build the one voice list from the local engines and the saved voice profiles.

Nothing here runs a model. Readiness is read from files that the engines themselves use.
Online providers are added by their own modules later; they never guess attributes.
"""

from __future__ import annotations

import json
import re
import threading
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from app.studio.voices.models import VoiceOut, VoicePage

PROFILE_KEY = re.compile(r"[a-f0-9]{24}")
F5_LICENCE = "F5 Vietnamese ViVoice · CC BY-NC-SA 4.0 · Phi thương mại."
SELECTABLE_PRESETS = ("Ly", "Ngoc", "Doan", "Binh", "Tuyen", "Vinh")
TURBO_VOICES = {
    "v3:Quỳnh Anh": "Quỳnh Anh (nữ miền Bắc · đọc truyện · V3 Turbo)",
    "v3:Ngọc Linh": "Ngọc Linh (nữ miền Bắc · kể chuyện · V3 Turbo)",
    "v3:Trúc Ly": "Trúc Ly (nữ miền Bắc · tự nhiên · V3 Turbo)",
}


TURBO_FILES = ("v3turbo/update/model.safetensors", "moss-nano/model-00001-of-00001.safetensors")


@dataclass(frozen=True)
class Sources:
    """Where the local engines keep their files. Passed in, so tests can use a temp folder."""

    work: Path  # the VieNeu/Studio work folder (contains model/voices.json and voice-profiles/)

    @property
    def turbo_ready(self) -> bool:
        # Same files that vn.studio.turbo_ready() checks, without importing the engine.
        return all((self.work / f).is_file() for f in TURBO_FILES)


def normalise(text: str) -> str:
    """Lower case and without accents, so that `quynh` finds `Quỳnh`."""
    decomposed = unicodedata.normalize("NFD", text.replace("đ", "d").replace("Đ", "D"))
    return "".join(c for c in decomposed if unicodedata.category(c) != "Mn").lower()


def _presets(work: Path) -> list[VoiceOut]:
    path = work / "model" / "voices.json"
    try:
        presets = json.loads(path.read_text("utf-8")).get("presets", {})
    except (OSError, ValueError):
        return []
    rows = []
    for key, info in presets.items():
        if key not in SELECTABLE_PRESETS:
            continue
        description = str(info.get("description", key))
        rows.append(VoiceOut(id=key, name=description, provider="VieNeu", engine="VieNeu",
                             kind="tts", source="local", state="ready"))
    return rows


def _turbo(sources: Sources) -> list[VoiceOut]:
    ready = sources.turbo_ready
    state = "ready" if ready else "missing_model"
    reason = "" if ready else "Chưa cài bộ giọng V3 Turbo trên máy này."
    action = "" if ready else "Mở Cài đặt › Mô hình giọng để tải bộ V3 Turbo."
    return [VoiceOut(id=key, name=label, provider="VieNeu", engine="V3 Turbo", kind="tts",
                     source="local", state=state, reason=reason, action=action)
            for key, label in TURBO_VOICES.items()]


def _profiles(work: Path) -> list[VoiceOut]:
    rows = []
    folder_root = work / "voice-profiles"
    for folder in sorted(folder_root.glob("*")):
        if not PROFILE_KEY.fullmatch(folder.name) or not folder.is_dir():
            continue
        try:
            info = json.loads((folder / "profile.json").read_text("utf-8"))
            name = str(info["name"])
        except (OSError, ValueError, KeyError, TypeError):
            continue
        has_ref = (folder / "ref.wav").is_file()
        state = "ready" if has_ref else "missing_model"
        reason = "" if has_ref else "Thiếu file mẫu giọng của hồ sơ này."
        for prefix, engine in (("v3:ref-", "VieNeu V3 Turbo"), ("f5:", "F5 Vietnamese")):
            rows.append(VoiceOut(
                id=prefix + folder.name, name=name, provider="Hồ sơ trên máy", engine=engine,
                kind="profile", source="local", state=state if prefix == "v3:ref-" else
                ("unknown" if has_ref else "missing_model"),
                reason=reason,
                licence=F5_LICENCE if prefix == "f5:" else None,
            ))
    return rows


def _stat_key(path: Path) -> tuple:
    try:
        st = path.stat()
    except OSError:
        return (str(path), None, None)
    return (str(path), st.st_mtime_ns, st.st_size)


def _signature(sources: Sources) -> tuple:
    """Cheap fingerprint of every file the local rows are built from (stat only, no reads)."""
    work = sources.work
    parts = [_stat_key(work / "model" / "voices.json"), _stat_key(work / "voice-profiles")]
    parts += [_stat_key(work / f) for f in TURBO_FILES]
    try:
        folders = sorted(work.joinpath("voice-profiles").glob("*"))
    except OSError:
        folders = []
    for folder in folders:
        if PROFILE_KEY.fullmatch(folder.name) and folder.is_dir():
            parts.append(_stat_key(folder / "profile.json"))
            parts.append(_stat_key(folder / "ref.wav"))
    return tuple(parts)


_LOCAL_LOCK = threading.Lock()
_LOCAL_CACHE: dict[str, tuple[tuple, list[VoiceOut]]] = {}


def invalidate_local(work: Path | None = None) -> None:
    """Forget the cached local rows (call after a profile is saved, renamed or deleted)."""
    with _LOCAL_LOCK:
        if work is None:
            _LOCAL_CACHE.clear()
        else:
            _LOCAL_CACHE.pop(str(work), None)


def local_rows(sources: Sources) -> list[VoiceOut]:
    """Presets, V3 Turbo and profiles, rebuilt only when a file they come from changes."""
    key = str(sources.work)
    signature = _signature(sources)
    with _LOCAL_LOCK:
        cached = _LOCAL_CACHE.get(key)
    if cached is not None and cached[0] == signature:
        return cached[1]
    rows = _presets(sources.work) + _turbo(sources) + _profiles(sources.work)
    with _LOCAL_LOCK:
        _LOCAL_CACHE[key] = (signature, rows)
    return rows


def all_voices(sources: Sources) -> list[VoiceOut]:
    from app.studio.voices.providers import cloud_rows

    return [row.model_copy() for row in local_rows(sources)] + cloud_rows()


def _matches(row: VoiceOut, query: str, kind: str | None, source: str | None, state: str | None,
             tab: str, favourites: set[str] = frozenset(), recent_rank: dict[str, int] | None = None) -> bool:
    is_favourite = row.id in favourites
    is_recent = row.id in (recent_rank or {})
    if kind and row.kind != kind:
        return False
    if source and row.source != source:
        return False
    if state and row.state != state:
        return False
    if tab == "favourite" and not is_favourite:
        return False
    if tab == "recent" and not is_recent:
        return False
    if tab == "local" and row.source != "local":
        return False
    if tab == "service" and row.source != "api":
        return False
    if tab == "profile" and row.kind != "profile":
        return False
    if query:
        haystack = normalise(f"{row.name} {row.id} {row.engine} {row.provider}")
        if any(normalise(word) not in haystack for word in query.split()):
            return False
    return True


def search(sources: Sources, *, query: str = "", kind: str | None = None, source: str | None = None,
           state: str | None = None, tab: str = "all", sort: str = "name", page: int = 1,
           size: int = 50, favourites: set[str] = frozenset(), recents: list[str] = ()) -> VoicePage:
    from app.studio.voices.providers import cloud_rows

    recent_rank = {v: i for i, v in enumerate(recents)}
    needle = normalise(query.strip())
    # Filter the shared rows without copying; only the rows of the page are copied below.
    rows = local_rows(sources) + cloud_rows()
    picked = [r for r in rows if _matches(r, needle, kind, source, state, tab, favourites, recent_rank)]
    if sort == "recent":
        picked.sort(key=lambda r: recent_rank.get(r.id, len(recent_rank) + 1))
    else:
        picked.sort(key=lambda r: (normalise(r.name), r.id))
    size = max(1, min(size, 200))
    page = max(1, page)
    start = (page - 1) * size
    items = []
    for row in picked[start:start + size]:
        copy = row.model_copy()
        copy.favourite = row.id in favourites
        copy.recent = row.id in recent_rank
        items.append(copy)
    return VoicePage(items=items, total=len(picked), page=page, size=size)


def find(sources: Sources, voice_id: str) -> VoiceOut | None:
    return next((r for r in all_voices(sources) if r.id == voice_id), None)
