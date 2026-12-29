"""Storage folder of the desktop app: the same preference file and checks as the Streamlit settings page.

The folder is not a config.toml key. It is saved by ``app/desktop_storage.py`` (``save_directory``), which
tests that the folder is writable before it replaces the preference file. Only the desktop app
(``MPT_DESKTOP=1``) has it; the browser build answers ``available: false`` and nothing is written.
"""

import os

from app import desktop_storage, paths
from app.services import webui_task
from app.studio.errors import StudioError


def available() -> bool:
    return os.environ.get("MPT_DESKTOP") == "1"


def state() -> dict:
    current = paths.storage_root()
    configured = desktop_storage.configured_directory()
    return {
        "available": available(),
        "current": str(current),
        "configured": str(configured) if configured else "",
        "can_pick": bool(available() and desktop_storage.can_pick_directory()),
        "busy": bool(available() and webui_task.has_active_generations()),
        # The app reads the saved folder at start; a new value applies after a restart.
        "restart_needed": bool(configured and configured != current),
    }


def save(path: str) -> dict:
    if not available():
        raise StudioError(409, "desktop_only", "Thư mục lưu trữ chỉ đổi được trong ứng dụng máy tính.",
                          "Mở ứng dụng máy tính để đổi thư mục.")
    if webui_task.has_active_generations():
        raise StudioError(409, "busy", "Đang có video được tạo. Thư mục chỉ đổi sau khi xong.",
                          "Chờ video xong rồi thử lại.")
    value = (path or "").strip()
    if not value or len(value) > 1024 or "\x00" in value:
        raise StudioError(422, "invalid_folder", "Đường dẫn thư mục không hợp lệ.", "Chọn một thư mục khác.")
    try:
        desktop_storage.save_directory(value)
    except (OSError, ValueError):
        raise StudioError(422, "invalid_folder", "Không ghi được vào thư mục này.",
                          "Chọn thư mục mà ứng dụng có quyền ghi.") from None
    return state()
