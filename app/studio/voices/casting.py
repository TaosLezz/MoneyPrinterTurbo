"""Audition casting: the measured voice test of vn/sitcom.py, run as a background job.

The engine picks voices by listening: it synthesises each role's lines with the candidate
voices, recognises the speech and scores the match, pitch and pace. It needs the local voice
environment (GPU, V3 Turbo files). The web API checks that first and answers 424 otherwise.
The engine's sitcom casting is built for three roles (father, mother, child), so audition
accepts at most three roles.
"""

from __future__ import annotations

import hashlib
import json
import tempfile
from pathlib import Path
from typing import Any

MAX_ROLES = 3


def audition_key(rows: list[list[str]]) -> str:
    return hashlib.sha256(json.dumps(rows, ensure_ascii=False).encode("utf-8")).hexdigest()[:24]


def result_path(key: str) -> Path:
    from app.studio.voices.previews import data_dir

    folder = data_dir() / "voice-audition"
    folder.mkdir(parents=True, exist_ok=True)
    return folder / f"{key}.json"


def run_audition(payload: dict[str, Any]) -> None:
    """Job body (child process, voice environment). Writes the result beside the cache."""
    from vn.sitcom import speech

    rows = [[str(k), str(text)] for k, text in payload["rows"]]
    with tempfile.TemporaryDirectory() as folder:
        speech(Path(folder), rows)
        report = json.loads((Path(folder) / "cast.json").read_text("utf-8"))
    roles = [{"voice_id": item["voice"], "rate": item["rate"], "scores": item["scores"]} for item in report]
    result_path(payload["key"]).write_text(json.dumps({"roles": roles}, ensure_ascii=False), "utf-8")


def read_result(key: str) -> dict[str, Any] | None:
    path = result_path(key)
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text("utf-8"))
    except (OSError, ValueError):
        return None
