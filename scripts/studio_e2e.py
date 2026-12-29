"""Run the Studio end-to-end suite on a throw-away home.

    python scripts/studio_e2e.py [--dev] [--keep] [--skip-build] [-- <playwright args>]

--dev runs `next dev` and uvicorn --reload (no production build needed); the default builds the production frontend.

It creates a temporary MPT_HOME (fake config.toml with unknown keys, comments and absolute paths,
empty storage, a small seeded finished project when ffmpeg exists), builds the production frontend
into .next-e2e, starts API + web through app.studio.launcher on free ports, runs Playwright with
MPT_WEB_URL set, stops everything it started and removes the home. On failure the home and its logs
are kept and the path is printed. Standard library only (Python 3.11+), works on macOS, Windows, Linux.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
FRONTEND = REPO / "frontend"
MARKER = ".mpt-e2e-home"
HOST = "127.0.0.1"
DIST = ".next-e2e"
READY_TIMEOUT = 90.0

CONFIG_TOML = """# E2E fake configuration. Not a real key, not a real path.
# This comment must survive start and stop.
[app]
llm_api_key = "FAKE-E2E-KEY-0000"
e2e_unknown_key = "keep-me"
ffmpeg_path = "{abs_ffmpeg}"
output_dir = "{abs_out}"

[ui]
# Vietnamese by default
language = "vi"
"""

VN_LOCAL = {"e2e": True, "note": "fake local settings for the E2E suite", "unknown_key": 1}


def log(msg: str) -> None:
    print(f"[e2e] {msg}", flush=True)


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind((HOST, 0))
        return s.getsockname()[1]


def sha256(path: Path) -> str | None:
    if not path.is_file():
        return None
    return hashlib.sha256(path.read_bytes()).hexdigest()


def tree_digest(root: Path) -> str:
    """One hash over every file below root (path + content), order-stable."""
    h = hashlib.sha256()
    if not root.exists():
        return "missing"
    for p in sorted(root.rglob("*")):
        if p.is_file():
            h.update(p.relative_to(root).as_posix().encode("utf-8"))
            h.update(hashlib.sha256(p.read_bytes()).digest())
    return h.hexdigest()


def snapshot(home: Path) -> dict[str, str | None]:
    return {
        "config.toml": sha256(home / "config.toml"),
        "vn-local.json": sha256(home / "vn-local.json"),
        "storage": tree_digest(home / "storage"),
    }


def make_home(home: Path) -> None:
    home.mkdir(parents=True, exist_ok=True)
    (home / MARKER).write_text("created by scripts/studio_e2e.py; safe to delete\n", encoding="utf-8")
    (home / "storage").mkdir()
    out = home / "storage" / "out"
    out.mkdir()
    ffmpeg = shutil.which("ffmpeg") or "ffmpeg"
    (home / "config.toml").write_text(
        CONFIG_TOML.format(abs_ffmpeg=Path(ffmpeg).as_posix(), abs_out=out.as_posix()), encoding="utf-8"
    )
    (home / "vn-local.json").write_text(json.dumps(VN_LOCAL, indent=2), encoding="utf-8")
    seed_project(home)
    seed_fake_models(home)


def seed_fake_models(home: Path) -> None:
    """Readiness for the local engine: a fake voice model file, written by the E2E switch (vn/e2e_switch.py)."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("vn_e2e_switch", REPO / "vn" / "e2e_switch.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    module.seed_fake_models(home)
    log("fake voice model and vn folders written by the E2E switch")


def seed_project(home: Path) -> None:
    """A small finished project: a 2 s clip with a tone, made by ffmpeg, when ffmpeg exists."""
    folder = home / "seed" / "e2e-finished"
    folder.mkdir(parents=True)
    meta = {"id": "e2e-finished", "title": "Video thử nghiệm", "status": "finished", "fake": True}
    (folder / "project.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        log("ffmpeg not found: seeded project has metadata only")
        return
    cmd = [
        ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
        "-f", "lavfi", "-i", "testsrc=duration=2:size=320x568:rate=10",
        "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
        "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
        str(folder / "video.mp4"),
    ]
    try:
        subprocess.run(cmd, check=True, timeout=60, capture_output=True)
    except (subprocess.SubprocessError, OSError) as exc:
        log(f"ffmpeg seed clip failed ({exc.__class__.__name__}); metadata only")


def env_for(home: Path, api_port: int, web_port: int) -> dict[str, str]:
    env = dict(os.environ)
    env.update(
        {
            "MPT_HOME": str(home),
            "MPT_CREATIVE_HOME": str(home / "creative"),
            "MPT_VN_LOCAL": "1",
            "MPT_STUDIO": "1",
            # Fake outer-edge workers (vn/e2e_switch.py). Only this script sets it, and only for its marked home.
            "MPT_E2E_FAKE_ENGINES": "1",
            "PYTHONUTF8": "1",
            "NEXT_DIST_DIR": DIST,
            "NEXT_TELEMETRY_DISABLED": "1",
            "MPT_WEB_URL": f"http://{HOST}:{web_port}",
            "MPT_API_PORT": str(api_port),
            "MPT_E2E_HOME": str(home),
            "MPT_E2E_MANIFEST": str(home / "manifest.json"),
            "MPT_SHOTS": env_default("MPT_SHOTS", str(REPO.parent.parent / "ui" / "shots" / "qa" / "round-1")),
        }
    )
    return env


def env_default(name: str, default: str) -> str:
    return os.environ.get(name) or default


def python_exe() -> str:
    venv = REPO / ".venv" / ("Scripts" if os.name == "nt" else "bin") / ("python.exe" if os.name == "nt" else "python")
    return str(venv) if venv.exists() else sys.executable


def http_ok(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=2) as r:
            return r.status < 500
    except (urllib.error.URLError, OSError, ValueError):
        return False


def wait_for(url: str, proc: subprocess.Popen, what: str) -> None:
    deadline = time.monotonic() + READY_TIMEOUT
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise RuntimeError(f"{what} exited with code {proc.returncode}")
        if http_ok(url):
            return
        time.sleep(0.5)
    raise RuntimeError(f"{what} did not answer at {url} within {READY_TIMEOUT:.0f} s")


def run_build(env: dict[str, str], logs: Path) -> None:
    log("building the production frontend (NEXT_DIST_DIR=.next-e2e)")
    with (logs / "build.log").open("w", encoding="utf-8") as out:
        code = subprocess.run(
            [python_exe(), "-m", "app.studio.launcher", "build"],
            cwd=REPO, env=env, stdout=out, stderr=subprocess.STDOUT, timeout=900, check=False,
        ).returncode
    if code != 0:
        raise RuntimeError(f"frontend build failed (code {code}); see {logs / 'build.log'}")


def start_stack(env: dict[str, str], api_port: int, web_port: int, logs: Path, dev: bool) -> subprocess.Popen:
    args = [python_exe(), "-m", "app.studio.launcher", "start", "--no-browser",
            "--api-port", str(api_port), "--web-port", str(web_port)]
    if dev:
        args.append("--dev")
    log(f"starting API {api_port} and web {web_port} through the launcher ({'dev' if dev else 'production'})")
    out = (logs / "launcher.log").open("w", encoding="utf-8")
    proc = subprocess.Popen(args, cwd=REPO, env=env, stdout=out, stderr=subprocess.STDOUT, **_group_kwargs())
    proc._e2e_log = out  # type: ignore[attr-defined]
    try:
        wait_for(f"http://{HOST}:{api_port}/api/v1/studio/system/health", proc, "API")
        wait_for(f"http://{HOST}:{web_port}/", proc, "web")
    except BaseException:
        # The caller has no handle yet: stop what this function started before the error goes up.
        stop_stack(proc, env, api_port, web_port)
        raise
    return proc


def _group_kwargs() -> dict:
    """Own process group on Windows, so that CTRL_BREAK reaches the launcher and its children only."""
    if os.name == "nt":
        return {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
    return {}


def stop_stack(proc: subprocess.Popen | None, env: dict[str, str], api_port: int, web_port: int) -> None:
    if proc is None:
        return
    if proc.poll() is None:
        log("stopping the launcher (it stops its own API and web)")
        try:
            proc.send_signal(signal.SIGINT if os.name != "nt" else signal.CTRL_BREAK_EVENT)
        except (OSError, ValueError):
            proc.terminate()
        try:
            proc.wait(timeout=45)
        except subprocess.TimeoutExpired:
            log("launcher did not stop in 45 s; terminating it")
            proc.terminate()
            proc.wait(timeout=15)
    handle = getattr(proc, "_e2e_log", None)
    if handle:
        handle.close()


def leftover_listeners(*ports: int) -> list[int]:
    """Ports that still answer after the stop: a child process that did not die."""
    deadline = time.monotonic() + 10
    alive = [port for port in ports if http_ok(f"http://{HOST}:{port}/")]
    while alive and time.monotonic() < deadline:
        time.sleep(0.5)
        alive = [port for port in alive if http_ok(f"http://{HOST}:{port}/")]
    return alive


def run_playwright(env: dict[str, str], extra: list[str]) -> int:
    npx = shutil.which("pnpm") or shutil.which("npx")
    if npx is None:
        raise RuntimeError("pnpm or npx is needed to run Playwright")
    log("running Playwright")
    return subprocess.run([npx, "exec", "playwright", "test"] + extra, cwd=FRONTEND, env=env, check=False).returncode


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dev", action="store_true", help="next dev and uvicorn --reload instead of a production build")
    parser.add_argument("--keep", action="store_true", help="keep the home after a passing run too")
    parser.add_argument("--skip-build", action="store_true", help="reuse frontend/.next-e2e from the last run")
    parser.add_argument("pw_args", nargs=argparse.REMAINDER, help="arguments for playwright test (after --)")
    ns = parser.parse_args(argv)
    pw_args = [a for a in ns.pw_args if a != "--"]

    home = Path(tempfile.mkdtemp(prefix="mpt-e2e-"))
    env: dict[str, str] = {}
    api_port = web_port = 0
    if not home.name.startswith("mpt-e2e-"):
        raise SystemExit("refused: the home is not a temporary E2E home")
    logs = home / "logs"
    logs.mkdir()
    api_port, web_port = free_port(), free_port()
    proc: subprocess.Popen | None = None
    env = env_for(home, api_port, web_port)
    failed = True
    try:
        make_home(home)
        before = snapshot(home)
        # The launcher refuses a home that is not its own temporary one.
        if not (home / MARKER).is_file():
            raise SystemExit("refused: marker missing")
        if not ns.dev and not ns.skip_build:
            run_build(env, logs)
        proc = start_stack(env, api_port, web_port, logs, dev=ns.dev)
        after_start = snapshot(home)
        code = run_playwright(env, pw_args)
        stop_stack(proc, env, api_port, web_port)
        proc = None
        still = leftover_listeners(api_port, web_port)
        if still:
            log(f"ports still answering after stop: {still}")
            code = code or 1
        after_stop = snapshot(home)
        (home / "manifest.json").write_text(json.dumps(
            {"before": before, "after_start": after_start, "after_stop": after_stop}, indent=2), encoding="utf-8")
        # Config files must come back byte for byte. Storage is written by the running app (thumbnail and probe
        # caches, logs), so it is reported, not compared.
        changed = [k for k in ("config.toml", "vn-local.json") if before[k] != after_stop[k]]
        if changed:
            log(f"config changed by start/stop: {changed}")
            code = code or 1
        if before["storage"] != after_stop["storage"]:
            log("storage changed while the suite ran (app caches and logs; not a failure)")
        failed = code != 0
        log("Playwright passed" if not failed else f"Playwright failed (code {code})")
        return code
    except (RuntimeError, OSError, subprocess.SubprocessError) as exc:
        log(f"error: {exc}")
        return 1
    except KeyboardInterrupt:
        # Ctrl+C: the finally block below stops the launcher and its children; no traceback for the user.
        log("stopped with Ctrl+C")
        return 130
    finally:
        stop_stack(proc, env_for(home, api_port, web_port), api_port, web_port)
        if failed or ns.keep:
            log(f"kept home and logs: {home}")
        else:
            shutil.rmtree(home, ignore_errors=True)
            log("temporary home removed")


if __name__ == "__main__":
    sys.exit(main())
