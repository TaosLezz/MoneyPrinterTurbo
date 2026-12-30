"""Check a Windows machine is ready to run the Next.js Studio. Standard library only.

Run from the project folder, in PowerShell::

    .\\.venv\\Scripts\\python.exe -X utf8 scripts\\verify_windows_studio.py

Prints PASS / FAIL / UNVERIFIED per item and exits 1 if any item FAILs. Nothing is
installed, downloaded or changed. GPU items are reported, never assumed: a machine
without NVIDIA hardware is a valid result for the CPU path.
"""

from __future__ import annotations

import importlib.util
import os
import platform
import shutil
import socket
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MIN_NODE = (20, 19, 0)
PORTS = (8517, 8518, 8519)
results: list[tuple[str, str, str]] = []


def record(name: str, status: str, detail: str) -> None:
    results.append((status, name, detail))


def run(argv: list[str], timeout: int = 15) -> str | None:
    try:
        done = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=timeout, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout if done.returncode == 0 else None


def check_python() -> None:
    venv_python = ROOT / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if sys.version_info >= (3, 11):
        record("Python 3.11+", "PASS", platform.python_version())
    else:
        record("Python 3.11+", "FAIL", platform.python_version())
    if venv_python.is_file():
        record("Môi trường .venv", "PASS", "có python của dự án")
    else:
        record("Môi trường .venv", "FAIL", "chưa có: chạy `uv sync --frozen`")
    missing = [m for m in ("fastapi", "uvicorn", "loguru", "toml", "pydantic") if importlib.util.find_spec(m) is None]
    record("Thư viện Python", "FAIL" if missing else "PASS", ", ".join(missing) or "đủ")


def check_node_and_build() -> None:
    node = shutil.which("node")
    if not node:
        record("Node.js 20.19+", "FAIL", "không có trên PATH")
    else:
        out = run([node, "--version"]) or ""
        parts = out.strip().lstrip("v").split(".")
        try:
            version = tuple(int(p) for p in parts[:3])
        except ValueError:
            version = ()
        record("Node.js 20.19+", "PASS" if version >= MIN_NODE else "FAIL", out.strip() or "không đọc được")
    pnpm = shutil.which("pnpm") or shutil.which("corepack")
    record("pnpm hoặc corepack", "PASS" if pnpm else "FAIL", "có" if pnpm else "chưa có")
    frontend = ROOT / "frontend"
    record(
        "Gói giao diện (node_modules)",
        "PASS" if (frontend / "node_modules").is_dir() else "FAIL",
        "đã cài" if (frontend / "node_modules").is_dir() else "chạy `pnpm install --frozen-lockfile`",
    )
    server = frontend / ".next" / "standalone" / "server.js"
    record(
        "Bản dựng giao diện",
        "PASS" if server.is_file() else "FAIL",
        "có server.js" if server.is_file() else "chạy `python -m app.studio.launcher build`",
    )


def check_ffmpeg() -> None:
    if shutil.which("ffmpeg"):
        out = (run(["ffmpeg", "-version"]) or "").splitlines()[:1]
        record("FFmpeg", "PASS" if out else "UNVERIFIED", out[0] if out else "không đọc được phiên bản")
    else:
        record("FFmpeg", "UNVERIFIED", "không có trên PATH; cần để xuất video")


def check_ports() -> None:
    for port in PORTS:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            try:
                sock.bind(("127.0.0.1", port))
                record(f"Cổng {port}", "PASS", "trống")
            except OSError:
                record(f"Cổng {port}", "UNVERIFIED", "đang bận: đóng chương trình đang dùng hoặc đổi cổng")


def check_gpu() -> None:
    smi = shutil.which("nvidia-smi")
    if not smi:
        record("GPU NVIDIA", "UNVERIFIED", "không thấy nvidia-smi: bỏ qua nếu chỉ chạy CPU")
        return
    out = (run([smi, "--query-gpu=name,memory.total", "--format=csv,noheader"]) or "").strip()
    record("GPU NVIDIA", "PASS" if out else "UNVERIFIED", out or "nvidia-smi không trả kết quả")


def check_windows_specific() -> None:
    record(
        "Ctrl+C và đóng cửa sổ dừng Studio",
        "UNVERIFIED",
        "cần chạy thật: studio.bat, rồi đóng cửa sổ; kiểm tra cổng 8517/8518 đã trống",
    )
    record(
        "Video đang xuất không bị dừng khi đóng launcher",
        "UNVERIFIED",
        "cần chạy thật trên máy Windows có GPU",
    )


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    print(f"Thư mục dự án: {ROOT.name}")
    for step in (check_python, check_node_and_build, check_ffmpeg, check_ports, check_gpu, check_windows_specific):
        step()
    for status, name, detail in results:
        print(f"[{status:<12}] {name}: {detail}")
    return 1 if any(status == "FAIL" for status, _, _ in results) else 0


if __name__ == "__main__":
    sys.exit(main())
