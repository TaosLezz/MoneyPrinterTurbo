"""What this machine can run for the cartoon studios. Each item says yes or no, and why in Vietnamese."""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
from http.client import HTTPConnection
from pathlib import Path

from pydantic import BaseModel, Field

OLLAMA_MODEL = "qwen3.5:4b"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class Check(BaseModel):
    key: str
    label: str
    ok: bool
    reason: str = Field(description="Why it is ready, or why it is not, in plain Vietnamese")
    action: str = Field("", description="What the person can do when it is not ready")


def ollama_models(timeout: float = 2.0) -> set[str] | None:
    """Model names Ollama reports on loopback, or None when it does not answer."""
    from vn.e2e_switch import fake_ollama_models  # E2E switch only (None unless the marked throw-away home)

    fake = fake_ollama_models()
    if fake is not None:
        return fake
    con = HTTPConnection("127.0.0.1", 11434, timeout=timeout)
    try:
        con.request("GET", "/api/tags")
        resp = con.getresponse()
        if resp.status != 200:
            return None
        return {str(m.get("name", "")) for m in json.loads(resp.read()).get("models", [])}
    except (OSError, ValueError, AttributeError):
        return None
    finally:
        con.close()


def ollama_check() -> Check:
    names = ollama_models()
    if names is None:
        return Check(key="ollama", label="Ollama", ok=False,
                     reason="Chưa thấy Ollama trên máy này.",
                     action="Mở Ollama rồi thử lại. Ứng dụng chỉ kết nối tới máy này, không cần khóa API.")
    if OLLAMA_MODEL not in names:
        return Check(key="ollama", label="Ollama", ok=False,
                     reason=f"Ollama đang chạy nhưng chưa có model {OLLAMA_MODEL}.",
                     action=f"Tải model {OLLAMA_MODEL} trong Ollama rồi thử lại.")
    return Check(key="ollama", label="Ollama", ok=True,
                 reason=f"Ollama đang chạy và có {OLLAMA_MODEL}.")


def voice_check() -> Check:
    from vn.sitcom import available_voices

    interpreter = os.environ.get("MPT_VN_PYTHON", "")
    if interpreter and not Path(interpreter).exists():
        return Check(key="voice", label="Môi trường giọng Việt", ok=False,
                     reason="Không tìm thấy trình thông dịch giọng Việt đã cấu hình.",
                     action="Sửa đường dẫn MPT_VN_PYTHON trong cài đặt giọng nói.")
    if not available_voices():
        return Check(key="voice", label="Môi trường giọng Việt", ok=False,
                     reason="Thiếu bộ giọng V3 nên không chọn được giọng theo vai.",
                     action="Cài bộ giọng tiếng Việt trong Cài đặt → Giọng nói.")
    return Check(key="voice", label="Môi trường giọng Việt", ok=True,
                 reason="Đã có bộ giọng V3 để chọn giọng theo vai.")


def gpu_check() -> Check:
    from vn.e2e_switch import fake_gpu_ready  # E2E switch only

    if fake_gpu_ready():
        return Check(key="gpu", label="GPU", ok=True, reason="GPU giả lập cho kiểm thử E2E.")
    tool = shutil.which("nvidia-smi")
    if tool:
        try:
            listed = subprocess.run([tool, "-L"], capture_output=True, text=True, timeout=5,
                                    creationflags=NO_WINDOW, check=False)
            if listed.returncode == 0 and "GPU" in listed.stdout:
                return Check(key="gpu", label="GPU", ok=True, reason="Có GPU NVIDIA để dựng và thử giọng.")
        except (OSError, subprocess.SubprocessError):
            pass
    return Check(key="gpu", label="GPU", ok=False,
                 reason="Không thấy GPU NVIDIA. Bước thử giọng và dựng hình cần GPU.",
                 action="Chạy trên máy có GPU NVIDIA và driver đã cài.")


def ffmpeg_check() -> Check:
    if shutil.which("ffmpeg") or importlib.util.find_spec("imageio_ffmpeg") is not None:
        return Check(key="ffmpeg", label="FFmpeg", ok=True, reason="FFmpeg sẵn sàng để ghép video.")
    return Check(key="ffmpeg", label="FFmpeg", ok=False,
                 reason="Chưa có FFmpeg trên máy.",
                 action="Cài FFmpeg rồi mở lại Studio.")
