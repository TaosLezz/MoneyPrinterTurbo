"""Read-only facts for the "studio" section: what this machine has, and where the Vietnamese studio keeps its data.

Nothing here writes. The Vietnamese studio's folders come from ``storage/vn-local.json`` (read by
``vn.paths``); the screen shows them relative to the project when they are inside it, and otherwise
only says that a custom folder is set. GPU, Ollama, FFmpeg and Blender come from the same probes
as the home page (``app.studio.system``). ComfyUI has no setting or probe in this product, so it is
reported as not configured rather than checked.
"""

import os
from pathlib import Path

from app.studio import system
from app.studio.settings.links import settings_link

ROOT = Path(__file__).resolve().parents[3]
# Only these capabilities are shown on the settings screen; the rest belong to the home page.
SHOWN = ("ollama", "gpu", "ffmpeg", "blender", "turbo", "writer")


def _vn_folders() -> list[dict]:
    try:
        from vn import paths
    except Exception:
        return []
    rows = []
    for key, label, folder in (
        ("home", "Thư mục chính của studio Việt", paths.HOME),
        ("source", "Thư mục nguồn", paths.SRC),
        ("speech", "Thư mục giọng nói", paths.SPEECH),
        ("history", "Thư mục lịch sử", paths.HISTORY),
        ("assets", "Thư mục tài nguyên", paths.ASSETS),
    ):
        try:
            shown = str(Path(folder).resolve().relative_to(ROOT.resolve())).replace("\\", "/")
            where = shown or "."
            custom = False
        except ValueError:
            where = "Thư mục riêng, đặt trong vn-local.json"
            custom = True
        rows.append({"key": key, "label": label, "where": where, "custom": custom,
                     "exists": Path(folder).exists()})
    return rows


def _capability_rows() -> list[dict]:
    rows = []
    for cap in system.capabilities():
        if cap.id not in SHOWN:
            continue
        rows.append({"id": cap.id, "label": cap.label, "state": cap.state, "detail": cap.detail,
                     "hint": cap.hint, "settings": cap.settings})
    return rows


def _desktop() -> dict:
    try:
        from app import desktop_storage
        from app.studio.settings import desktop

        current = desktop_storage.configured_directory()
        return {"available": desktop.available(), "folder_set": current is not None,
                "can_pick_here": desktop.local_desktop() and desktop_storage.can_pick_directory(),
                "note": "Đổi thư mục lưu trong ứng dụng máy tính. Cần khởi động lại ứng dụng sau khi đổi."}
    except Exception:
        return {"available": False, "folder_set": False, "can_pick_here": False, "note": ""}


def view() -> dict:
    port = os.environ.get("MPT_STUDIO_WEB_PORT", "")
    gpu = system.gpu_status()
    return {
        "gpu": gpu,
        "web_port": int(port) if port.isdecimal() and len(port) <= 5 and 0 < int(port) <= 65535 else None,
        "capabilities": _capability_rows(),
        "vn_folders": _vn_folders(),
        "comfyui": {"configured": False, "note": "ComfyUI chưa được cấu hình trong ứng dụng này."},
        "desktop": _desktop(),
        "settings_link": settings_link("studio"),
    }
