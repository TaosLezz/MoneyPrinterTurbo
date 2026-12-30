"""Start, check, supervise and stop the Studio: FastAPI backend + Next.js frontend.

Standard library only. Nothing here imports FastAPI, Streamlit or the engines,
so ``python -m app.studio.launcher status`` works before the dependencies exist.

Commands::

    python -m app.studio.launcher [start|build|status|stop|legacy] [options]

Processes (see docs/migration/NEW_ARCHITECTURE.md):

* FastAPI ``app.asgi:app`` on 127.0.0.1:<api-port> (default 8518)
* Next.js standalone ``frontend/.next/standalone/server.js`` on 127.0.0.1:<web-port> (default 8517)
* optional Streamlit legacy UI on 127.0.0.1:<legacy-port> (default 8519, ``--legacy``)

Engine jobs (creative builds, GPU worker, FFmpeg) are started by the API in their own
processes. The launcher only ends the processes it started directly; it never kills
process groups or process trees, so a running render is not killed by closing the window.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import re
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
import webbrowser
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FRONTEND = ROOT / "frontend"
HOST = "127.0.0.1"
DEFAULT_WEB_PORT = 8517
DEFAULT_API_PORT = 8518
DEFAULT_LEGACY_PORT = 8519
HEALTH_PATH = "/api/v1/studio/system/health"
MIN_NODE = (20, 19, 0)
REQUIRED_MODULES = ("fastapi", "uvicorn", "loguru", "toml", "pydantic")
# Only these inputs decide whether the frontend build is stale.
FINGERPRINT_DIRS = ("src", "public")
FINGERPRINT_FILES = (
    "package.json",
    "pnpm-lock.yaml",
    "next.config.ts",
    "tsconfig.json",
    "postcss.config.mjs",
)
STATE_FILE = "launcher-state.json"
LOG_ROTATE_BYTES = 5 * 1024 * 1024
LOG_KEEP = 3
STOP_TIMEOUT_SECONDS = 15
START_TIMEOUT_SECONDS = 90
API_GRACEFUL_SHUTDOWN_SECONDS = 3
NOT_READY = 3  # exit code of `start` when something must be installed or built first; vn/launch.py then opens the old UI

# Stored in the Studio data folder, so it follows MPT_HOME and never lands in the repository.
def studio_dir() -> Path:
    from app.paths import runtime_root

    return runtime_root() / "storage" / "studio"


def dist_dir_name() -> str:
    name = os.environ.get("NEXT_DIST_DIR") or ".next"
    if not re.fullmatch(r"\.next[A-Za-z0-9._-]*", name):
        raise SystemExit("NEXT_DIST_DIR phải là tên thư mục bắt đầu bằng .next, không có dấu / hoặc \\.")
    return name


def standalone_server(dist: str | None = None) -> Path:
    return FRONTEND / (dist or dist_dir_name()) / "standalone" / "server.js"


def _node_version_tuple(text: str) -> tuple[int, ...] | None:
    match = re.search(r"v?(\d+)\.(\d+)\.(\d+)", text)
    return tuple(int(part) for part in match.groups()) if match else None


def find_node() -> tuple[str | None, tuple[int, ...] | None]:
    node = shutil.which("node")
    if not node:
        return None, None
    try:
        done = subprocess.run(
            [node, "--version"], capture_output=True, text=True, timeout=10, check=False
        )
    except (OSError, subprocess.SubprocessError):
        return node, None
    return node, _node_version_tuple(done.stdout)


def source_fingerprint(frontend: Path | None = None) -> str:
    """Hash the frontend inputs; any change means the standalone build is stale."""
    frontend = frontend or FRONTEND
    digest = hashlib.sha256()
    files: list[Path] = []
    for name in FINGERPRINT_DIRS:
        base = frontend / name
        if base.is_dir():
            files.extend(
                p
                for p in base.rglob("*")
                if p.is_file() and not p.name.endswith((".test.ts", ".test.tsx"))
            )
    files.extend(frontend / name for name in FINGERPRINT_FILES if (frontend / name).is_file())
    for path in sorted(files, key=lambda p: p.relative_to(frontend).as_posix()):
        digest.update(path.relative_to(frontend).as_posix().encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def build_stamp_path(dist: str | None = None) -> Path:
    return FRONTEND / (dist or dist_dir_name()) / "studio-build.json"


def build_status(dist: str | None = None) -> tuple[bool, str]:
    """Return (fresh, reason) for the standalone build."""
    server = standalone_server(dist)
    if not server.is_file():
        return False, "chưa có bản dựng giao diện"
    stamp = build_stamp_path(dist)
    try:
        recorded = json.loads(stamp.read_text("utf-8")).get("fingerprint")
    except (OSError, ValueError):
        return False, "bản dựng không có dấu nguồn, cần dựng lại"
    if recorded != source_fingerprint():
        return False, "mã giao diện đã đổi sau lần dựng cuối"
    return True, "bản dựng khớp mã nguồn"


def python_modules_missing() -> list[str]:
    return [name for name in REQUIRED_MODULES if importlib.util.find_spec(name) is None]


def ffmpeg_status() -> Check:
    if shutil.which("ffmpeg"):
        return Check("FFmpeg", "ok", "đã tìm thấy FFmpeg trên PATH")
    if importlib.util.find_spec("imageio_ffmpeg") is not None:
        return Check("FFmpeg", "warn", "không có FFmpeg trên PATH; imageio-ffmpeg có thể thay thế cho một số tác vụ")
    return Check("FFmpeg", "warn", "chưa có FFmpeg; video sẽ không xuất được cho đến khi cài FFmpeg")


@dataclass
class Check:
    name: str
    status: str  # ok | warn | fail
    message: str


@dataclass
class Plan:
    """Result of preflight: what is missing and what to tell the user."""

    checks: list[Check] = field(default_factory=list)

    @property
    def failed(self) -> bool:
        return any(c.status == "fail" for c in self.checks)


def preflight(*, need_build: bool = True, dev: bool = False) -> Plan:
    plan = Plan()
    missing = python_modules_missing()
    if missing:
        plan.checks.append(
            Check("Thư viện Python", "fail", "thiếu: " + ", ".join(missing) + ". Chạy `uv sync --frozen` ở thư mục gốc.")
        )
    else:
        plan.checks.append(Check("Thư viện Python", "ok", "đã đủ"))

    node, version = find_node()
    if node is None:
        plan.checks.append(Check("Node.js", "fail", "chưa cài Node.js 20.19 trở lên (nodejs.org)"))
    elif version is None or version < MIN_NODE:
        shown = ".".join(map(str, version)) if version else "không đọc được"
        plan.checks.append(Check("Node.js", "fail", f"phiên bản {shown}; cần 20.19 trở lên"))
    else:
        plan.checks.append(Check("Node.js", "ok", ".".join(map(str, version))))

    if not (FRONTEND / "node_modules").is_dir():
        plan.checks.append(
            Check("Gói giao diện", "fail", "chưa cài. Chạy `pnpm install --frozen-lockfile` trong thư mục frontend.")
        )
    if dev:
        if not (FRONTEND / "node_modules" / "next" / "dist" / "bin" / "next").is_file():
            plan.checks.append(Check("Next.js dev", "fail", "chưa có Next.js. Chạy `pnpm install --frozen-lockfile` trong frontend."))
    elif need_build:
        fresh, reason = build_status()
        plan.checks.append(
            Check("Bản dựng giao diện", "ok" if fresh else "fail", reason + ("" if fresh else ". Chạy `python -m app.studio.launcher build`."))
        )
    plan.checks.append(ffmpeg_status())
    return plan


# ---------------------------------------------------------------- networking

def port_is_free(port: int, host: str = HOST) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        if os.name != "nt":
            # Servers on POSIX bind with SO_REUSEADDR, so leftover TIME_WAIT sockets do not
            # block them. Match that, or a restart reports a false conflict. Not on Windows,
            # where the same flag would let a second process take the port.
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind((host, port))
        except OSError:
            return False
    return True


def suggest_port(start: int) -> int | None:
    for port in range(start + 1, start + 30):
        if port_is_free(port):
            return port
    return None


def http_json(url: str, timeout: float = 1.5) -> dict | None:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:  # noqa: S310 - loopback only
            body = response.read(64 * 1024)
    except (OSError, ValueError):
        return None
    try:
        data = json.loads(body.decode("utf-8"))
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def http_ok(url: str, timeout: float = 2.0) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:  # noqa: S310 - loopback only
            return response.status < 500
    except urllib.error.HTTPError as error:
        return error.code < 500
    except OSError:
        return False


def listener_hint(port: int) -> str:
    """Best-effort name of the program holding a port. Never fatal."""
    try:
        if os.name == "nt":
            out = subprocess.run(["netstat", "-ano", "-p", "tcp"], capture_output=True, text=True, timeout=5).stdout
            pattern = re.compile(rf"[:.]{port}\s+\S+\s+LISTENING\s+(\d+)")
            match = pattern.search(out)
            if match:
                return f"tiến trình số {match.group(1)}"
            return ""
        lsof = shutil.which("lsof")
        if not lsof:
            return ""
        out = subprocess.run(
            [lsof, "-nP", f"-iTCP:{port}", "-sTCP:LISTEN", "-Fpc"], capture_output=True, text=True, timeout=5
        ).stdout
        pid = next((line[1:] for line in out.splitlines() if line.startswith("p")), "")
        name = next((line[1:] for line in out.splitlines() if line.startswith("c")), "")
        return f"{name} (pid {pid})" if pid else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def pid_alive(pid: int) -> bool:
    if not pid:
        return False
    if os.name == "nt":
        done = subprocess.run(
            ["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True, timeout=10, check=False
        )
        return str(pid) in done.stdout
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


# ---------------------------------------------------------------- state

def read_state() -> dict | None:
    try:
        return json.loads((studio_dir() / STATE_FILE).read_text("utf-8"))
    except (OSError, ValueError):
        return None


def write_state(state: dict) -> None:
    folder = studio_dir()
    folder.mkdir(parents=True, exist_ok=True)
    # Never contains the launch token: only ids, ports and process ids.
    temporary = folder / (STATE_FILE + ".tmp")
    temporary.write_text(json.dumps(state, ensure_ascii=False, indent=2), "utf-8")
    os.replace(temporary, folder / STATE_FILE)


def clear_state() -> None:
    (studio_dir() / STATE_FILE).unlink(missing_ok=True)


def find_own_studio(web_port: int, api_port: int) -> dict | None:
    """Return the state of a Studio started by this launcher that still answers on the ports."""
    state = read_state()
    if not state or state.get("web_port") != web_port or state.get("api_port") != api_port:
        return None
    health = http_json(f"http://{HOST}:{web_port}{HEALTH_PATH}")
    if not health:
        return None
    if "instance_id" in health:
        return state if health["instance_id"] == state.get("instance") else None
    # The backend has not echoed the instance id yet: fall back to the recorded pids.
    pids = state.get("pids", {})
    return state if pid_alive(int(pids.get("api", 0))) and pid_alive(int(pids.get("web", 0))) else None


# ---------------------------------------------------------------- logs and processes

def open_log(name: str) -> object:
    folder = studio_dir()
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    try:
        if path.stat().st_size > LOG_ROTATE_BYTES:
            for index in range(LOG_KEEP, 0, -1):
                older = folder / f"{name}.{index}"
                if index == LOG_KEEP:
                    older.unlink(missing_ok=True)
                elif older.exists():
                    os.replace(older, folder / f"{name}.{index + 1}")
            os.replace(path, folder / f"{name}.1")
    except OSError:
        pass
    return path.open("ab")


def _spawn_kwargs() -> dict:
    if os.name == "nt":
        return {
            "creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | getattr(subprocess, "CREATE_NO_WINDOW", 0),
        }
    # A new session keeps terminal Ctrl+C away from the children, so the launcher
    # decides the shutdown order itself. Engine jobs started by the API inherit this
    # session and are not signalled by the launcher.
    return {"start_new_session": True}


def spawn(name: str, argv: list[str], env: dict[str, str], cwd: Path) -> subprocess.Popen:
    log = open_log(f"{name}.log")
    try:
        return subprocess.Popen(
            argv,
            cwd=str(cwd),
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=subprocess.STDOUT,
            **_spawn_kwargs(),
        )
    finally:
        log.close()


def stop_child(proc: subprocess.Popen, timeout: float = STOP_TIMEOUT_SECONDS) -> None:
    """End one child we started. Only its own pid; never its group or tree."""
    if proc.poll() is not None:
        return
    try:
        proc.terminate()
        proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=5)
    except OSError:
        pass


def wait_until(check, timeout: float, proc: subprocess.Popen | None = None) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if check():
            return True
        if proc is not None and proc.poll() is not None:
            return False
        time.sleep(0.4)
    return check()


def child_env(api_port: int, token: str, instance: str, browser: bool = False) -> dict[str, str]:
    env = dict(os.environ)
    env.update(
        {
            "MPT_STUDIO": "1",
            "MPT_VN_LOCAL": "1",
            "MPT_STUDIO_TOKEN": token,
            "MPT_STUDIO_INSTANCE": instance,
            "MPT_API_URL": f"http://{HOST}:{api_port}",
            # Someone sits at this computer (the browser opens here): finished folders may open too.
            "MPT_OPEN_FOLDERS": "1" if browser else "0",
            "PYTHONUTF8": "1",
            "NEXT_TELEMETRY_DISABLED": "1",
        }
    )
    env.setdefault("MPT_VN_PYTHON", sys.executable)
    return env


def _apply_storage(env: dict[str, str]) -> None:
    """The saved folder belongs to the desktop app. Studio in a browser keeps the storage it has: switching the
    root here would hide the person's videos and projects without a word."""
    if env.get("MPT_DESKTOP") != "1" or env.get("MPT_DESKTOP_STORAGE_DIR"):
        return
    from app import desktop_storage

    configured = desktop_storage.configured_directory()
    if configured:
        try:
            folder = desktop_storage.writable_directory(configured)
            desktop_storage.writable_directory(folder / "temp")
        except (OSError, ValueError):
            _say("Không dùng được thư mục đã lưu. Kiểm tra lại trong Cài đặt.")
            return
        env["MPT_DESKTOP_STORAGE_DIR"] = str(folder)


def api_argv(api_port: int, reload: bool) -> list[str]:
    # An open SSE client would otherwise keep uvicorn waiting forever on shutdown.
    argv = [
        sys.executable, "-X", "utf8", "-m", "uvicorn", "app.asgi:app",
        "--host", HOST, "--port", str(api_port), "--log-level", "warning",
        "--timeout-graceful-shutdown", str(API_GRACEFUL_SHUTDOWN_SECONDS),
    ]
    if reload:
        argv += ["--reload", "--reload-dir", str(ROOT / "app"), "--reload-dir", str(ROOT / "vn")]
    return argv


def web_argv(web_port: int, dev: bool) -> tuple[list[str], Path]:
    node = shutil.which("node") or "node"
    if dev:
        return [node, str(FRONTEND / "node_modules" / "next" / "dist" / "bin" / "next"), "dev", "-H", HOST, "-p", str(web_port)], FRONTEND
    server = standalone_server()
    return [node, str(server)], server.parent


def legacy_argv(legacy_port: int) -> list[str]:
    return [
        sys.executable, "-X", "utf8", "-m", "vn.library.server", "run", "webui/Main.py",
        f"--server.address={HOST}", f"--server.port={legacy_port}", "--server.headless=true",
        "--browser.gatherUsageStats=false", "--server.fileWatcherType=none",
    ]


# ---------------------------------------------------------------- build

def find_pnpm(allow_fallback: bool) -> list[str] | None:
    pnpm = shutil.which("pnpm")
    if pnpm:
        return [pnpm]
    if not allow_fallback:
        return None
    corepack = shutil.which("corepack")
    if corepack:
        return [corepack, "pnpm"]
    npx = shutil.which("npx")
    if npx:
        return [npx, "--yes", "pnpm@12.21.0"]
    return None


def build_frontend(allow_fallback: bool = True) -> int:
    plan = preflight(need_build=False)
    node_check = next(c for c in plan.checks if c.name == "Node.js")
    if node_check.status == "fail":
        print(f"Không dựng được: {node_check.message}.")
        return 1
    if not (FRONTEND / "node_modules").is_dir():
        print("Chưa cài gói giao diện. Chạy `pnpm install --frozen-lockfile` trong thư mục frontend, rồi thử lại.")
        return 1
    pnpm = find_pnpm(allow_fallback)
    if pnpm is None:
        print("Không tìm thấy pnpm. Cài pnpm hoặc bật corepack (`corepack enable`), rồi thử lại.")
        return 1
    dist = dist_dir_name()
    print(f"Đang dựng giao diện (thư mục {dist}). Có thể mất vài phút…")
    done = subprocess.run(pnpm + ["build"], cwd=str(FRONTEND), env={**os.environ, "NEXT_TELEMETRY_DISABLED": "1"}, check=False)
    if done.returncode != 0:
        print("Dựng giao diện thất bại. Xem lỗi ở trên, sửa rồi chạy lại `build`.")
        return done.returncode or 1
    standalone = FRONTEND / dist / "standalone"
    if not (standalone / "server.js").is_file():
        print("Không tìm thấy server.js sau khi dựng. Kiểm tra cấu hình output: standalone.")
        return 1
    # The standalone server does not serve static files or public/ on its own. Copy
    # them next to it, as the Next.js standalone docs describe.
    shutil.copytree(FRONTEND / "public", standalone / "public", dirs_exist_ok=True)
    shutil.copytree(FRONTEND / dist / "static", standalone / dist / "static", dirs_exist_ok=True)
    build_stamp_path(dist).write_text(
        json.dumps({"fingerprint": source_fingerprint(), "built_at": time.strftime("%Y-%m-%dT%H:%M:%S")}, indent=2),
        "utf-8",
    )
    print("Đã dựng xong giao diện.")
    return 0


# ---------------------------------------------------------------- commands

def _say(text: str = "") -> None:
    print(text, flush=True)


def _print_plan(plan: Plan) -> None:
    for check in plan.checks:
        mark = {"ok": "OK  ", "warn": "CẢNH BÁO", "fail": "LỖI "}[check.status]
        _say(f"[{mark}] {check.name}: {check.message}")


def _port_conflict(port: int, label: str) -> str:
    holder = listener_hint(port)
    who = f" Cổng đang do {holder} dùng." if holder else ""
    alt = suggest_port(port)
    tip = f" Thử cổng khác: --{label}-port {alt}." if alt else ""
    return f"Cổng {port} ({label}) đang bận và không phải Studio này.{who}{tip}"


def start(args: argparse.Namespace) -> int:
    web_port, api_port = args.web_port, args.api_port
    if args.legacy and args.legacy_port in (web_port, api_port):
        _say("Cổng Streamlit trùng với cổng khác. Đổi --legacy-port.")
        return 2
    # A Studio that is already running is only opened, so check it before any build or preflight.
    own = find_own_studio(web_port, api_port)
    if own is not None:
        url = f"http://{HOST}:{web_port}/"
        _say(f"Studio đang chạy sẵn: {url}")
        if not args.no_browser:
            webbrowser.open(url)
        return 0

    for port, label in ((web_port, "web"), (api_port, "api")):
        if not port_is_free(port):
            _say(_port_conflict(port, label))
            return 1
    if args.legacy and not port_is_free(args.legacy_port):
        _say(_port_conflict(args.legacy_port, "legacy"))
        return 1

    if not args.dev:
        fresh, reason = build_status()
        # Everything but the build is in place (after a `git pull`, for example): build it now, nothing is downloaded.
        if args.build or (not fresh and not preflight(need_build=False).failed and find_pnpm(allow_fallback=False)):
            _say(f"Giao diện: {reason}. Đang dựng, thường mất một đến hai phút…")
            if build_frontend(allow_fallback=args.build) != 0:
                return NOT_READY
    plan = preflight(need_build=not args.dev, dev=args.dev)
    _print_plan(plan)
    if plan.failed:
        return NOT_READY

    token = secrets.token_urlsafe(32)
    instance = uuid.uuid4().hex
    env = child_env(api_port, token, instance, browser=not args.no_browser)
    env["MPT_STUDIO_WEB_PORT"] = str(web_port)
    _apply_storage(env)
    children: dict[str, subprocess.Popen] = {}
    try:
        _say("Khởi động API…")
        children["api"] = spawn("api", api_argv(api_port, args.dev), env, ROOT)
        api_ready = wait_until(
            lambda: (http_json(f"http://{HOST}:{api_port}{HEALTH_PATH}") or {}).get("instance_id") == instance
            or _api_responds(api_port),
            START_TIMEOUT_SECONDS,
            children["api"],
        )
        if not api_ready:
            _say(f"API không sẵn sàng. Xem {studio_dir() / 'api.log'}")
            return _abort(children, 1)

        web_argv_list, web_cwd = web_argv(web_port, args.dev)
        web_env = dict(env)
        web_env.update({"HOSTNAME": HOST, "PORT": str(web_port)})
        _say("Khởi động giao diện…")
        children["web"] = spawn("web", web_argv_list, web_env, web_cwd)
        if not wait_until(lambda: http_ok(f"http://{HOST}:{web_port}/"), START_TIMEOUT_SECONDS, children["web"]):
            _say(f"Giao diện không sẵn sàng. Xem {studio_dir() / 'web.log'}")
            return _abort(children, 1)

        if args.legacy:
            children["legacy"] = spawn("legacy", legacy_argv(args.legacy_port), env, ROOT)
            wait_until(lambda: http_ok(f"http://{HOST}:{args.legacy_port}/_stcore/health"), START_TIMEOUT_SECONDS, children["legacy"])

        write_state(
            {
                "version": 1,
                "instance": instance,
                "web_port": web_port,
                "api_port": api_port,
                "legacy_port": args.legacy_port if args.legacy else None,
                "pids": {name: proc.pid for name, proc in children.items()},
                "dev": bool(args.dev),
                "started_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
            }
        )
    except BaseException:
        _abort(children, 1)
        raise

    url = f"http://{HOST}:{web_port}/"
    _say("")
    _say(f"Studio đã sẵn sàng: {url}")
    _say("Nhấn Ctrl+C để dừng Studio.")
    if not args.no_browser:
        webbrowser.open(url)
    return supervise(children, instance)


def _api_responds(api_port: int) -> bool:
    return http_ok(f"http://{HOST}:{api_port}/docs", timeout=1.0) or http_json(f"http://{HOST}:{api_port}{HEALTH_PATH}") is not None


def _abort(children: dict[str, subprocess.Popen], code: int) -> int:
    # Web goes first, then API, the reverse of the order they came up in.
    for name in ("legacy", "web", "api"):
        if name in children:
            stop_child(children[name])
    return code


def _stop_marker(instance: str) -> Path:
    return studio_dir() / ("stop-" + uuid.UUID(instance).hex)


def _stop_requested(instance: str) -> bool:
    state = read_state()
    return state is None or state.get("instance") != instance


def supervise(children: dict[str, subprocess.Popen], instance: str | None = None) -> int:
    """Wait until Ctrl+C, a termination signal, a `stop` command, or a child crash; then stop the rest.

    With ``instance`` set, a removed or replaced state file means `stop` ran: that is a
    requested shutdown, not a crash.
    """
    stopping = {"signal": None}

    def request_stop(signum, _frame):
        stopping["signal"] = signum

    for name in ("SIGINT", "SIGTERM", "SIGHUP", "SIGBREAK"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), request_stop)
    code = 0
    marker = _stop_marker(instance) if instance and re.fullmatch("[0-9a-f]{32}", instance) else None
    try:
        while stopping["signal"] is None:
            crashed = next((n for n, p in children.items() if p.poll() is not None), None)
            if instance is not None and (
                (marker and marker.is_file()) or (crashed is not None and _stop_requested(instance))
            ):
                _say("Đã nhận lệnh dừng Studio.")
                break
            if crashed is not None:
                _say(
                    f"Tiến trình {crashed} đã dừng bất ngờ (mã {children[crashed].returncode}). "
                    f"Xem {studio_dir() / (crashed + '.log')}"
                )
                code = 1
                break
            time.sleep(0.5)
        if stopping["signal"] is not None:
            _say("Đang dừng Studio…")
    except KeyboardInterrupt:
        _say("Đang dừng Studio…")
    finally:
        _abort(children, code)
        if instance is not None and (read_state() or {}).get("instance") == instance:
            clear_state()
        if marker:
            marker.unlink(missing_ok=True)
        _say("Đã dừng.")
    return code


def stop(args: argparse.Namespace) -> int:
    state = read_state()
    if not state:
        _say("Không có Studio nào do launcher này khởi chạy.")
        return 0
    if not _own_api_alive(state):
        _say("Trạng thái cũ, không còn tiến trình Studio nào trả lời. Xóa trạng thái.")
        clear_state()
        return 0
    # A windowless Windows child may ignore taskkill. Ask its own supervisor to stop it too.
    if re.fullmatch("[0-9a-f]{32}", str(state.get("instance"))):
        _stop_marker(state["instance"]).touch()
    clear_state()
    for name in ("legacy", "web", "api"):
        pid = state.get("pids", {}).get(name)
        if pid and pid_alive(int(pid)):
            _terminate_pid(int(pid))
            _say(f"Đã yêu cầu dừng {name} (pid {pid}).")
    return 0


def _own_api_alive(state: dict) -> bool:
    health = http_json(f"http://{HOST}:{state.get('api_port')}{HEALTH_PATH}")
    if not health:
        return False
    if "instance_id" in health:
        return health["instance_id"] == state.get("instance")
    pids = state.get("pids", {})
    return pid_alive(int(pids.get("api", 0)))


def _terminate_pid(pid: int) -> None:
    # Only pids recorded by this launcher reach here, and only the pid itself.
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(pid)], capture_output=True, timeout=15, check=False)
        else:
            os.kill(pid, signal.SIGTERM)
    except OSError:
        pass


def status(args: argparse.Namespace) -> int:
    plan = preflight(need_build=not args.dev, dev=args.dev)
    _print_plan(plan)
    state = read_state()
    running = find_own_studio(args.web_port, args.api_port) is not None
    _say(f"Studio do launcher này đang chạy: {'có' if running else 'không'}")
    for label, port in (("web", args.web_port), ("api", args.api_port)):
        _say(f"Cổng {label} {port}: {'trống' if port_is_free(port) else 'đang bận'}")
    if state:
        _say(f"Lần khởi động gần nhất: {state.get('started_at')}")
    return 1 if plan.failed else 0


def legacy(args: argparse.Namespace) -> int:
    """Pure rollback: the Streamlit UI on 8517, exactly as vn/launch.py starts it today."""
    argv = [sys.executable, "-X", "utf8", str(ROOT / "vn" / "launch.py"), "--legacy"]
    if args.no_browser:
        argv.append("--no-browser")
    return subprocess.call(argv, cwd=str(ROOT))


def build_command(args: argparse.Namespace) -> int:
    return build_frontend(allow_fallback=True)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="python -m app.studio.launcher", description="Studio launcher")
    parser.add_argument("command", nargs="?", default="start", choices=("start", "build", "status", "stop", "legacy"))
    parser.add_argument("--dev", action="store_true", help="next dev and uvicorn --reload")
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--build", action="store_true", help="build the frontend first if it is stale")
    parser.add_argument("--web-port", type=int, default=DEFAULT_WEB_PORT)
    parser.add_argument("--api-port", type=int, default=DEFAULT_API_PORT)
    parser.add_argument("--legacy", action="store_true", help="also start the Streamlit UI")
    parser.add_argument("--legacy-port", type=int, default=DEFAULT_LEGACY_PORT)
    return parser.parse_args(argv)


COMMANDS = {
    "start": start,
    "build": build_command,
    "status": status,
    "stop": stop,
    "legacy": legacy,
}


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    args = parse_args(argv)
    if args.command in {"start", "build"}:
        dist_dir_name()
    if args.command == "build":
        return build_frontend(allow_fallback=True)
    return COMMANDS[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
