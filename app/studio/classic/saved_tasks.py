"""Videos that are only on the disk. The task state lives in memory, so after a restart it knows none of them.

The old page (``webui/features/tasks/history.py``, Streamlit) reads the task folders again for its history. This does
the same without Streamlit and answers with task records in the shape of the task state.
"""

from __future__ import annotations

import os
import re
import time
from functools import lru_cache
from pathlib import Path

from app.models.const import TASK_STATE_COMPLETE, TASK_STATE_FAILED, TASK_STATE_PROCESSING
from app.studio.jobs import ID_RE
from app.studio.project_details import as_text, read_json

_FINAL = re.compile(r"final-(\d+)\.(mp4|mov|mkv|webm)", re.IGNORECASE)
# A folder this young may belong to a run that is just being put into the queue, or to another program.
_SETTLED_AFTER = 120
_MAYBE_RUNNING = 6 * 3600


@lru_cache(maxsize=4096)
def _read(folder: Path, _modified_ns: int) -> dict | None:
    names = [entry.name for entry in os.scandir(folder) if entry.is_file(follow_symlinks=False)]
    finals = sorted((int(match[1]), name) for name in names if (match := _FINAL.fullmatch(name)))
    saved = read_json(folder / "script.json") if "script.json" in names else None
    stopped = ".stopped" in names
    if not stopped and not finals and not isinstance(saved, dict):
        return None  # nothing a person made: an empty or foreign folder
    saved = saved if isinstance(saved, dict) else {}
    params = saved.get("params") if isinstance(saved.get("params"), dict) else {}
    videos = [str(folder / name) for _index, name in finals]
    at = max((os.path.getmtime(path) for path in videos), default=folder.stat().st_mtime)
    return {
        "task_id": folder.name,
        "title": as_text(params.get("video_subject")) or (as_text(saved.get("script")) or folder.name)[:60],
        "failed_stage": "stopped" if stopped else None,
        "state": TASK_STATE_COMPLETE if videos and not stopped else TASK_STATE_FAILED,
        "progress": 100 if videos and not stopped else None,
        "videos": videos,
        "combined_videos": [str(folder / name) for name in sorted(names) if name.startswith("combined-")],
        "generation_finished_at": at,
        "unfinished": not videos and not stopped,
        "folder_key": (str(folder), _modified_ns),  # changes with the content of the folder
    }


def _record(folder: Path, modified_ns: int) -> dict | None:
    try:
        task = _read(folder, modified_ns)
    except OSError:
        return None  # being deleted right now
    if task is None:
        return task
    age = time.time() - modified_ns / 1e9
    if task["unfinished"] and age < _SETTLED_AFTER:
        return None
    if age < _MAYBE_RUNNING:
        from app.services import task as tm

        if tm.is_task_directory_held(folder.name):  # the old page or the command line is working on it
            # A first final file can exist while the worker renders the rest of a batch.
            return {**task, "state": TASK_STATE_PROCESSING, "unfinished": False,
                    "progress": None, "generation_finished_at": None}
    return task


def scan(root: Path, known: set[str]) -> list[dict]:
    """Records of every task folder that the task state does not know."""
    found = []
    try:
        entries = list(os.scandir(root))
    except OSError:
        return []
    for entry in entries:
        if entry.name in known or not ID_RE.fullmatch(entry.name):
            continue
        try:
            if not entry.is_dir(follow_symlinks=False):
                continue
            modified_ns = entry.stat(follow_symlinks=False).st_mtime_ns
        except OSError:
            continue
        task = _record(root / entry.name, modified_ns)
        if task is not None:
            found.append(task)
    return found


def one(root: Path, task_id: str) -> dict | None:
    folder = root / task_id
    if not ID_RE.fullmatch(task_id) or folder.is_symlink() or not folder.is_dir():
        return None
    try:
        return _record(folder, folder.stat().st_mtime_ns)
    except OSError:
        return None
