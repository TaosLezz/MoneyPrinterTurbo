"""Cache sizes and clearing for the settings screen.

Two caches exist and only these two are ever touched:
- ``video``: online material clips downloaded for reuse (``cache_videos``, files ``vid-<32 hex>.mp4``).
  Cleared through ``cache_manager.clean_video_cache``, which only deletes files of that pattern.
- ``material_search``: saved material search results (``cache_material_search``, files ``<64 hex>.json``).
  Cleared here, and only files whose name has that exact shape.

Projects, videos, models, voice profiles and config.toml are never in these folders and are never touched.
Reading the sizes changes nothing. A clear needs ``confirm=True`` and the range the user chose.
"""

import os
import re
import time
from pathlib import Path

from app.services import cache_manager
from app.studio.errors import StudioError
from app.utils import utils

CACHES = ("video", "material_search")
# Age ranges offered by the screen, in days. None means everything.
RANGES = (7, 30, 90, None)
_SEARCH_FILE = re.compile(r"^[0-9a-f]{64}\.json$")
_DAY = 24 * 60 * 60


def _search_dir() -> Path:
    return Path(utils.storage_dir("cache_material_search", create=False))


def _search_entries(max_age_days: int | None):
    folder = _search_dir()
    if not folder.is_dir():
        return []
    now = time.time()
    out = []
    with os.scandir(folder) as it:
        for entry in it:
            if not entry.is_file(follow_symlinks=False) or not _SEARCH_FILE.fullmatch(entry.name):
                continue
            st = entry.stat(follow_symlinks=False)
            if max_age_days is None or st.st_mtime < now - max_age_days * _DAY:
                out.append((entry.path, st.st_size, st.st_mtime))
    return out


def _check_range(max_age_days) -> None:
    if max_age_days is not None and max_age_days not in RANGES[:-1]:
        raise StudioError(422, "bad_range", "Khoảng thời gian này không có.", "Chọn 7, 30 hoặc 90 ngày, hoặc tất cả.")


def stats(cache: str, max_age_days: int | None = None) -> dict:
    _check_range(max_age_days)
    if cache == "video":
        s = cache_manager.get_video_cache_stats(max_age_days=max_age_days)
        count, size, oldest = s.file_count, s.total_size, s.oldest_mtime
    elif cache == "material_search":
        rows = _search_entries(max_age_days)
        count, size = len(rows), sum(r[1] for r in rows)
        oldest = min((r[2] for r in rows), default=None)
    else:
        raise StudioError(404, "unknown_cache", "Không có bộ nhớ đệm này.", "Tải lại trang cài đặt.")
    return {"cache": cache, "file_count": count, "total_size": size, "oldest_mtime": oldest}


def overview() -> dict:
    return {"caches": [stats(c) for c in CACHES], "ranges": list(RANGES)}


def clear(cache: str, max_age_days: int | None, confirm: bool) -> dict:
    if not confirm:
        raise StudioError(422, "confirm_required", "Hãy xác nhận trước khi xóa.", "Đánh dấu ô xác nhận rồi bấm xóa.")
    _check_range(max_age_days)
    if cache == "video":
        before = stats(cache, max_age_days)
        result = cache_manager.clean_video_cache(max_age_days=max_age_days)
        return {"cache": cache, "deleted_count": result.deleted_count, "deleted_size": result.deleted_size,
                "failed_count": result.failed_count, "before_count": before["file_count"]}
    if cache == "material_search":
        deleted = failed = size = 0
        rows = _search_entries(max_age_days)
        for path, file_size, _mtime in rows:
            try:
                os.remove(path)
                deleted += 1
                size += file_size
            except OSError:
                failed += 1
        return {"cache": cache, "deleted_count": deleted, "deleted_size": size, "failed_count": failed,
                "before_count": len(rows)}
    raise StudioError(404, "unknown_cache", "Không có bộ nhớ đệm này.", "Tải lại trang cài đặt.")
