"""Preset songs (the built-in background music the old page offers), served so that the browser can preview them.

Only names the preset list returns are served: the name is checked against that list, never joined to a path.
"""

from __future__ import annotations

import os

from fastapi import Path
from fastapi.responses import FileResponse

from app.controllers.studio import new_router
from app.services import bgm
from app.studio.errors import not_found

router = new_router("songs")


@router.get("/{name}")
def preset_song(name: str = Path(..., min_length=1, max_length=255)) -> FileResponse:
    """The mp3 of one preset song, for the preview in the music step."""
    listed = {os.path.basename(path): path for path in bgm.list_builtin_bgm_files()}
    if name not in listed:
        raise not_found("bài nhạc này")
    return FileResponse(listed[name], media_type="audio/mpeg")
