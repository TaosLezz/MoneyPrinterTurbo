"""What this machine can do, and how the Studio's background work is doing.

Nothing here starts or loads a model. Probes run in parallel, each with a short timeout,
and the capability list is cached for 30 seconds. Answers never contain absolute paths.
"""

from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, wait
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from filelock import FileLock, Timeout

from app.paths import storage_root
from app.studio.thumbs import _ffmpeg  # same lookup as the media tools
from app.studio.settings.links import settings_link

CACHE_SECONDS = 30
BUDGET_SECONDS = 0.9
_QUIET = getattr(subprocess, "CREATE_NO_WINDOW", 0)
State = Literal["ready", "missing", "unknown"]


@dataclass
class Capability:
    id: str
    label: str
    state: State
    detail: str
    hint: str = ""
    settings: str | None = None


_cache: dict[str, object] = {"at": 0.0, "items": []}
_cache_lock = threading.Lock()


def _vn_work() -> Path | None:
    try:
        from vn.paths import WORK

        return Path(WORK)
    except Exception:
        return None


def _vn_home() -> Path | None:
    try:
        from vn.paths import HOME

        return Path(HOME)
    except Exception:
        return None


def _creative_home() -> Path:
    return Path(os.environ.get("MPT_CREATIVE_HOME", storage_root() / "creative"))


def _nvidia() -> tuple[str, int, int] | None:
    """(name, VRAM total MB, VRAM used MB) of GPU 0, or None. Waits at most ~0.8 s."""
    command = shutil.which("nvidia-smi")
    if not command:
        return None
    try:
        out = subprocess.check_output(
            [command, "-i", "0", "--query-gpu=name,memory.total,memory.used",
             "--format=csv,noheader,nounits"],
            timeout=0.8, text=True, creationflags=_QUIET,
        ).strip()
        name, total, used = [part.strip() for part in out.split(",", 2)]
        return name, int(float(total)), int(float(used))
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def _gpu_probe() -> Capability:
    gpu = _nvidia()
    if gpu is None:
        return Capability("gpu", "Card đồ họa NVIDIA", "missing",
                          "Không thấy card NVIDIA. Máy vẫn dùng được, nhưng dựng video sẽ chậm hơn.",
                          "Video vẫn dựng được bằng CPU với chất lượng và tốc độ thấp hơn.")
    name, total, _ = gpu
    return Capability("gpu", "Card đồ họa NVIDIA", "ready", f"{name}, {total // 1024} GB VRAM",
                      "")


def _platform_probe() -> Capability:
    machine = platform.machine().lower()
    if platform.system() == "Darwin" and machine in ("arm64", "aarch64"):
        detail = "Apple Silicon (chạy CPU và Metal)"
    elif platform.system() == "Darwin":
        detail = "Mac Intel (CPU)"
    else:
        detail = f"{platform.system()} · CPU"
    return Capability("platform", "Máy tính", "ready", detail, "")


def _ffmpeg_probe() -> Capability:
    if _ffmpeg():
        return Capability("ffmpeg", "FFmpeg", "ready", "Sẵn sàng ghép và xuất video", "")
    return Capability("ffmpeg", "FFmpeg", "missing", "Chưa tìm thấy FFmpeg.",
                      "Cài FFmpeg rồi mở lại Studio.")


def _blender_probe() -> Capability:
    try:
        from app.creative.render import blender

        blender()
        return Capability("blender", "Blender 4.5", "ready", "Sẵn sàng dựng cảnh 3D", "")
    except Exception:
        return Capability("blender", "Blender 4.5", "missing",
                          "Chưa tìm thấy Blender 4.5. Chỉ cần cho cảnh 3D.",
                          "Đặt đường dẫn Blender trong cài đặt hoặc bỏ qua nếu không cần 3D.",
                          settings=settings_link("tools"))


def _ollama_probe() -> Capability:
    try:
        with urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=0.6) as response:
            data = json.loads(response.read(200_000).decode("utf-8", "replace"))
        models = [m.get("name", "") for m in data.get("models", []) if isinstance(m, dict)]
    except Exception:
        return Capability("ollama", "Ollama (chạy AI trên máy)", "missing",
                          "Ollama chưa chạy trên máy này.",
                          "Mở Ollama, tải một mô hình viết kịch bản rồi thử lại.",
                          settings=settings_link("script"))
    if not models:
        return Capability("ollama", "Ollama (chạy AI trên máy)", "missing",
                          "Ollama đang chạy nhưng chưa có mô hình nào.",
                          "Tải một mô hình viết kịch bản trong Ollama.", settings=settings_link("script"))
    return Capability("ollama", "Ollama (chạy AI trên máy)", "ready",
                      f"Có {len(models)} mô hình", "")


def _writer_probe() -> Capability:
    mode = os.getenv("MPT_VN_WRITER", "")
    if mode in ("ollama", "openai", "codex"):
        key_set = bool(os.getenv("MPT_VN_API_KEY")) or mode != "openai"
        if key_set:
            return Capability("writer", "Viết kịch bản", "ready", "Đã cấu hình", "")
        return Capability("writer", "Viết kịch bản", "missing", "Thiếu khóa API cho nhà cung cấp.",
                          "Nhập khóa API trong cài đặt.", settings=settings_link("script"))
    return Capability("writer", "Viết kịch bản", "missing", "Chưa chọn cách viết kịch bản.",
                      "Chọn Ollama trên máy hoặc một API trong cài đặt.", settings=settings_link("script"))


def _weights_probe(item_id: str, label: str, relative: str, hint: str) -> Capability:
    work = _vn_work()
    if work is None:
        return Capability(item_id, label, "unknown", "Chưa đọc được thư mục mô hình.", hint)
    target = work / relative
    present = target.is_file() or (target.is_dir() and any(target.iterdir()))
    if present:
        return Capability(item_id, label, "ready", "Đã có trọng số", "")
    return Capability(item_id, label, "missing", "Chưa có trọng số.", hint, settings=settings_link("models"))


def _turbo_probe() -> Capability:
    try:
        from vn.studio import turbo_ready

        ok = turbo_ready()
    except Exception:
        return Capability("turbo", "VieNeu V3 Turbo", "unknown", "Chưa kiểm tra được.", "")
    return Capability("turbo", "VieNeu V3 Turbo", "ready" if ok else "missing",
                      "Sẵn sàng" if ok else "Thiếu trọng số giọng đọc.",
                      "" if ok else "Tải mô hình giọng đọc trong cài đặt.", settings=settings_link("models"))


def _cuda_python_probe() -> Capability:
    configured = os.getenv("MPT_VN_PYTHON", "")
    if configured and Path(configured).is_file():
        return Capability("cuda_python", "Python cho giọng đọc GPU", "ready", "Đã cấu hình", "")
    return Capability("cuda_python", "Python cho giọng đọc GPU", "missing",
                      "Chưa cấu hình môi trường Python cho giọng đọc.",
                      "Dùng môi trường cài sẵn của Studio hoặc đặt MPT_VN_PYTHON.", settings=settings_link("models"))


def _codex_probe() -> Capability:
    if shutil.which("codex.exe" if os.name == "nt" else "codex"):
        return Capability("codex", "Codex CLI", "ready", "Đã cài", "")
    return Capability("codex", "Codex CLI", "missing", "Chưa cài Codex CLI.",
                      "Chỉ cần nếu muốn viết kịch bản bằng Codex.", settings=settings_link("script"))


def _hermes_probe() -> Capability:
    configured = os.getenv("MPT_HERMES_PYTHON") or os.getenv("MPT_VN_HERMES")
    if configured and Path(configured).exists():
        return Capability("hermes", "Hermes (cố vấn kịch bản)", "ready", "Đã cấu hình", "")
    return Capability("hermes", "Hermes (cố vấn kịch bản)", "missing",
                      "Chưa cấu hình Hermes. Studio vẫn chạy bình thường.", "",
                      settings=settings_link("script"))


def _library_probe() -> Capability:
    from app.studio import media

    try:
        media.library_store()
        return Capability("library", "Thư viện và tác vụ nền", "ready", "Sẵn sàng", "")
    except Exception:
        return Capability("library", "Thư viện và tác vụ nền", "unknown", "Chưa mở được thư viện.",
                          "Thử lại sau ít phút.")


def _probes() -> list:
    return [
        _ffmpeg_probe, _blender_probe, _gpu_probe, _platform_probe, _ollama_probe, _writer_probe,
        lambda: _weights_probe("vieneu", "VieNeu (giọng đọc)", "model/voices.json",
                               "Tải mô hình giọng đọc trong cài đặt."),
        _turbo_probe,
        lambda: _weights_probe("f5", "F5-TTS (giọng sao chép)", "f5", "Chỉ cần khi dùng giọng mẫu."),
        lambda: _weights_probe("whisper", "Whisper (nhận dạng lời)", "whisper-large-v3-turbo",
                               "Cần để đối chiếu lời đọc và phụ đề."),
        lambda: _weights_probe("phones", "Âm vị tiếng Việt", "phone-ipa",
                               "Cần để đọc đúng tiếng Việt."),
        _cuda_python_probe, _codex_probe, _hermes_probe, _library_probe,
    ]


def capabilities(refresh: bool = False) -> list[Capability]:
    """All capabilities, probed in parallel within ~0.9 s, cached for 30 s."""
    with _cache_lock:
        fresh = time.monotonic() - float(_cache["at"]) < CACHE_SECONDS
        if fresh and not refresh and _cache["items"]:
            return list(_cache["items"])  # type: ignore[arg-type]
    probes = _probes()
    pool = ThreadPoolExecutor(max_workers=8, thread_name_prefix="studio-probe")
    futures = [pool.submit(probe) for probe in probes]
    done, _ = wait(futures, timeout=BUDGET_SECONDS)
    pool.shutdown(wait=False, cancel_futures=True)
    items: list[Capability] = []
    for probe, future in zip(probes, futures):
        if future in done and future.exception() is None:
            items.append(future.result())
        else:
            name = getattr(probe, "__name__", "probe")
            items.append(Capability(name.strip("_").replace("_probe", ""), "Chưa kiểm tra xong",
                                    "unknown", "Máy đang bận, sẽ kiểm tra lại sau.", ""))
    with _cache_lock:
        _cache["at"] = time.monotonic()
        _cache["items"] = items
    return items


def _disk(label: str, folder: Path) -> dict | None:
    from vn.storage_space import low_space

    try:
        usage = shutil.disk_usage(folder)
    except OSError:
        return None
    # Same rule as the classic page: low_space() returns a warning text only when low.
    return {"label": label, "free_gb": round(usage.free / 2**30, 1),
            "total_gb": round(usage.total / 2**30, 1), "low": bool(low_space(folder))}


def disks() -> list[dict]:
    seen: set[int] = set()
    found: list[dict] = []
    targets = [("Dữ liệu Studio", storage_root()), ("Video đã tạo", _vn_home() or storage_root())]
    for label, folder in targets:
        try:
            device = os.stat(folder).st_dev
        except OSError:
            continue
        if device in seen:
            continue
        seen.add(device)
        item = _disk(label, folder)
        if item:
            found.append(item)
    return found


def library_state() -> dict:
    from app.studio import media

    worker = None
    try:
        from vn.library import worker as worker_module

        worker = worker_module._shared
    except Exception:
        pass
    pending = 0
    try:
        with media.library_store().connect() as db:
            pending = db.execute("SELECT count(*) FROM jobs WHERE state IN ('pending','processing')").fetchone()[0]
    except Exception:
        pending = 0
    if worker is None:
        return {"status": "Chưa bật", "paused": False, "pending": pending}
    return {"status": str(worker.status), "paused": bool(worker.paused), "pending": pending}


def heavy_job_running() -> bool:
    """True while a GPU video holds the render lock (checked without waiting)."""
    work = _vn_work()
    if work is None:
        return False
    lock = FileLock(str(work / "render.lock"))
    try:
        lock.acquire(timeout=0)
        lock.release()
        return False
    except Timeout:
        return True
    except OSError:
        return False


def gpu_status() -> dict | None:
    gpu = _nvidia()
    if gpu is None:
        return None
    command = shutil.which("nvidia-smi")
    load = None
    try:
        out = subprocess.check_output([command, "-i", "0", "--query-gpu=utilization.gpu",
                                       "--format=csv,noheader,nounits"], timeout=0.8,
                                      text=True, creationflags=_QUIET).strip()
        load = int(float(out))
    except (OSError, subprocess.SubprocessError, ValueError, TypeError):
        load = None
    name, total, used = gpu
    return {"name": name, "load_percent": load, "vram_used_mb": used, "vram_total_mb": total}


def status() -> dict:
    return {
        "gpu": gpu_status(),
        "disks": disks(),
        "library": library_state(),
        "heavy_job_running": heavy_job_running(),
    }


def set_library_paused(paused: bool) -> dict:
    from vn.library import worker as worker_module

    library = worker_module.shared()
    library.pause(bool(paused))
    return library_state()


def rescan() -> dict:
    from vn.library import worker as worker_module

    library = worker_module.shared()
    library.refresh.set()
    return library_state()
