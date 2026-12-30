"""Storage preferences apply on restart. Native actions only target the active root."""

import os
import subprocess

from app import desktop_storage, paths
from app.services import webui_task
from app.studio import heavy
from app.studio.errors import StudioError
from app.studio.local_desktop import local_desktop


def available() -> bool:
    """Only the desktop app has a movable storage folder, as before."""
    return os.environ.get("MPT_DESKTOP") == "1"


def _busy() -> bool:
    return webui_task.has_active_generations() or heavy.heavy_busy()


def state() -> dict:
    current = paths.storage_root()
    configured = desktop_storage.configured_directory()
    return {
        "available": available(),
        "current": str(current),
        "configured": str(configured) if configured else "",
        "can_open": local_desktop(),
        "can_pick": bool(local_desktop() and desktop_storage.can_pick_directory()),
        "busy": bool(available() and _busy()),
        # The app reads the saved folder at start; a new value applies after a restart.
        "restart_needed": bool(configured and configured != current),
    }


def save(path: str) -> dict:
    if not available():
        raise StudioError(409, "desktop_only", "Thư mục lưu trữ chỉ đổi được trong ứng dụng máy tính.",
                          "Mở ứng dụng máy tính để đổi thư mục.")
    if _busy():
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


def native_action(action: str) -> dict:
    if not local_desktop() or (action == "pick" and not desktop_storage.can_pick_directory()):
        raise StudioError(409, "desktop_only", "Không thể mở cửa sổ trên máy này.", "Nhập đường dẫn thư mục.")
    current = paths.storage_root()
    try:
        if action == "pick":
            if _busy():
                raise StudioError(409, "busy", "Đang tạo video.", "Chờ video xong rồi thử lại.")
            return {"path": desktop_storage.pick_directory(current)}
        from app.studio.projects import reveal_argv

        subprocess.Popen(reveal_argv(current), creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return {"path": ""}
    except (OSError, UnicodeError):
        raise StudioError(422, "folder_failed", "Không mở được thư mục.", "Kiểm tra quyền truy cập.") from None
