"""Test 07, port in use, with the REAL launcher process (not an in-process call).

A foreign HTTP listener holds the web port. ``python -m app.studio.launcher start`` must:
exit with code 1, name the conflict in Vietnamese, suggest a free port, start nothing, and leave the foreign
listener alive and untouched. Runs offline; the launcher stops at the port check, before any build or preflight.
"""

from __future__ import annotations

import http.server
import os
import socket
import subprocess
import sys
import threading
import urllib.request
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
MARKER = ".mpt-e2e-home"
MARKER_TEXT = "created by scripts/studio_e2e.py; safe to delete\n"
FOREIGN_BODY = b"<html>not studio</html>"


class _Foreign(http.server.BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802 - http.server API
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(FOREIGN_BODY)))
        self.end_headers()
        self.wfile.write(FOREIGN_BODY)

    def log_message(self, *_args):
        return


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _fetch(port: int) -> bytes | None:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=3) as r:
            return r.read()
    except OSError:
        return None


@pytest.fixture()
def throwaway_home(tmp_path):
    home = tmp_path / "mpt-e2e-port"
    home.mkdir()
    (home / MARKER).write_text(MARKER_TEXT, encoding="utf-8")
    (home / "config.toml").write_text("# fake e2e config\n[app]\nllm_api_key = \"FAKE-E2E-KEY-0000\"\n", encoding="utf-8")
    return home


def test_real_launcher_refuses_a_port_held_by_a_foreign_process(throwaway_home, tmp_path):
    web_port = _free_port()
    api_port = _free_port()
    server = http.server.ThreadingHTTPServer(("127.0.0.1", web_port), _Foreign)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    env = dict(os.environ)
    env.update({"MPT_HOME": str(throwaway_home), "PYTHONUTF8": "1", "MPT_E2E_FAKE_ENGINES": "1"})
    env.pop("MPT_WEB_URL", None)
    try:
        proc = subprocess.run(
            [sys.executable, "-m", "app.studio.launcher", "start", "--no-browser",
             "--web-port", str(web_port), "--api-port", str(api_port)],
            cwd=REPO, env=env, capture_output=True, text=True, encoding="utf-8", timeout=120,
        )
        still_foreign = _fetch(web_port)
    finally:
        server.shutdown()
        server.server_close()
    out = proc.stdout + proc.stderr

    # 1. exit code: a conflict is an error, not a success and not a crash
    assert proc.returncode == 1, out
    # 2. named conflict, in Vietnamese, with the port
    assert f"Cổng {web_port} (web) đang bận" in out, out
    assert "không phải Studio này" in out, out
    # 3. a free port is suggested (the launcher picks it; it must be free and must not be the busy one)
    assert "--web-port " in out, out
    tip = out.split("--web-port ", 1)[1].split(".", 1)[0].strip()
    assert tip.isdigit() and int(tip) != web_port, out
    # 4. nothing was started and no state was written
    assert not (throwaway_home / "storage" / "studio" / "launcher-state.json").exists()
    assert "Traceback" not in out
    # 5. the foreign listener is still alive and unchanged
    assert still_foreign == FOREIGN_BODY, still_foreign
