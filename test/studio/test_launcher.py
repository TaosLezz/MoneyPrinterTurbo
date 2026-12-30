"""Offline tests for the Studio launcher: ports, ownership, tokens, checks, supervision."""

from __future__ import annotations

import http.server
import json
import runpy
import subprocess
import sys
import threading
import urllib.request
import webbrowser
from pathlib import Path

import pytest

from app.studio import launcher


@pytest.fixture()
def studio_home(tmp_path, monkeypatch):
    folder = tmp_path / "studio"
    monkeypatch.setattr(launcher, "studio_dir", lambda: folder)
    return folder


def _args(**overrides):
    base = dict(
        command="start",
        dev=False,
        no_browser=True,
        build=False,
        web_port=launcher.DEFAULT_WEB_PORT,
        api_port=launcher.DEFAULT_API_PORT,
        legacy=False,
        legacy_port=launcher.DEFAULT_LEGACY_PORT,
    )
    base.update(overrides)
    return _Namespace(**base)


class _Namespace:
    def __init__(self, **kwargs):
        self.__dict__.update(kwargs)


def _ok_plan(**_kwargs):
    return launcher.Plan([launcher.Check("x", "ok", "ok")])


@pytest.fixture()
def free_port():
    import socket

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class _ForeignHandler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802 - http.server API
        body = b"<html>not studio</html>"
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args):
        return


def test_port_conflict_with_foreign_process_is_named_and_not_killed(monkeypatch, capsys, studio_home, free_port):
    monkeypatch.setattr(launcher, "preflight", _ok_plan)
    monkeypatch.setattr(launcher, "listener_hint", lambda port: "python (pid 4242)")
    monkeypatch.setattr(launcher, "suggest_port", lambda port: port + 1)
    server = http.server.HTTPServer(("127.0.0.1", free_port), _ForeignHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        spawned = []
        monkeypatch.setattr(launcher, "spawn", lambda *a, **k: spawned.append(a))
        code = launcher.start(_args(web_port=free_port))
    finally:
        server.shutdown()
        server.server_close()
    out = capsys.readouterr().out
    assert code == 1
    assert spawned == []
    assert str(free_port) in out
    assert "python (pid 4242)" in out
    assert f"--web-port {free_port + 1}" in out


def test_own_running_studio_is_detected_and_browser_opened_only(monkeypatch, capsys, studio_home, free_port):
    monkeypatch.setattr(launcher, "preflight", _ok_plan)
    state = {"instance": "abc", "web_port": free_port, "api_port": 8518}
    monkeypatch.setattr(launcher, "read_state", lambda: state)
    monkeypatch.setattr(
        launcher,
        "http_json",
        lambda url, timeout=1.5: {"instance_id": "abc"} if url.endswith(launcher.HEALTH_PATH) else None,
    )
    opened = []
    monkeypatch.setattr(launcher.webbrowser, "open", lambda url: opened.append(url) or True)
    monkeypatch.setattr(launcher, "spawn", lambda *a, **k: pytest.fail("must not start a second Studio"))
    code = launcher.start(_args(web_port=free_port, no_browser=False))
    assert code == 0
    assert opened == [f"http://127.0.0.1:{free_port}/"]
    assert "đang chạy sẵn" in capsys.readouterr().out


def test_other_instance_id_is_not_treated_as_own(monkeypatch, studio_home):
    monkeypatch.setattr(launcher, "read_state", lambda: {"instance": "mine", "web_port": 8517, "api_port": 8518})
    monkeypatch.setattr(launcher, "http_json", lambda url, timeout=1.5: {"instance_id": "someone-else"})
    assert launcher.find_own_studio(8517, 8518) is None


def test_token_never_in_argv_state_or_logs(monkeypatch, studio_home, free_port):
    token = "SECRET-TOKEN-VALUE-123"
    env = launcher.child_env(8518, token, "inst")
    argv_all = launcher.api_argv(8518, False) + launcher.web_argv(8517, False)[0] + launcher.legacy_argv(8519)
    assert token not in " ".join(argv_all)
    assert env["MPT_STUDIO_TOKEN"] == token
    launcher.write_state({"instance": "inst", "web_port": 8517, "api_port": 8518, "pids": {"api": 1}})
    assert token not in (studio_home / launcher.STATE_FILE).read_text("utf-8")


def test_child_env_has_required_flags(monkeypatch):
    monkeypatch.delenv("MPT_VN_PYTHON", raising=False)
    env = launcher.child_env(8518, "t", "i")
    assert env["MPT_STUDIO"] == "1"
    assert env["MPT_VN_LOCAL"] == "1"
    assert env["MPT_API_URL"] == "http://127.0.0.1:8518"
    assert env["MPT_VN_PYTHON"] == sys.executable
    # Folders open by themselves only when the browser opens on this computer too.
    monkeypatch.setenv("MPT_OPEN_FOLDERS", "1")
    assert launcher.child_env(8518, "t", "i")["MPT_OPEN_FOLDERS"] == "0"
    assert launcher.child_env(8518, "t", "i", browser=True)["MPT_OPEN_FOLDERS"] == "1"


def test_api_is_loopback_only():
    argv = launcher.api_argv(8518, False)
    assert argv[argv.index("--host") + 1] == "127.0.0.1"


def test_missing_node_is_a_failure(monkeypatch):
    monkeypatch.setattr(launcher.shutil, "which", lambda name: None if name == "node" else "/usr/bin/x")
    node, version = launcher.find_node()
    assert node is None and version is None
    plan = launcher.preflight(need_build=False)
    node_check = next(c for c in plan.checks if c.name == "Node.js")
    assert node_check.status == "fail"


def test_old_node_is_a_failure(monkeypatch):
    monkeypatch.setattr(launcher, "find_node", lambda: ("/bin/node", (20, 18, 0)))
    plan = launcher.preflight(need_build=False)
    assert next(c for c in plan.checks if c.name == "Node.js").status == "fail"


def test_node_version_parse():
    assert launcher._node_version_tuple("v20.19.0\n") == (20, 19, 0)
    assert launcher._node_version_tuple("garbage") is None


def test_missing_build_reported(tmp_path, monkeypatch):
    monkeypatch.setattr(launcher, "FRONTEND", tmp_path)
    fresh, reason = launcher.build_status(".next")
    assert fresh is False
    assert "chưa" in reason


def test_stale_build_detected_after_source_change(tmp_path, monkeypatch):
    monkeypatch.setattr(launcher, "FRONTEND", tmp_path)
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "page.tsx").write_text("a", "utf-8")
    (tmp_path / "package.json").write_text("{}", "utf-8")
    server = tmp_path / ".next" / "standalone" / "server.js"
    server.parent.mkdir(parents=True)
    server.write_text("//", "utf-8")
    stamp = tmp_path / ".next" / "studio-build.json"
    stamp.write_text(json.dumps({"fingerprint": launcher.source_fingerprint(tmp_path)}), "utf-8")
    assert launcher.build_status(".next") == (True, "bản dựng khớp mã nguồn")
    (tmp_path / "src" / "page.tsx").write_text("b", "utf-8")
    fresh, _ = launcher.build_status(".next")
    assert fresh is False


def test_fingerprint_ignores_test_files(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "a.tsx").write_text("1", "utf-8")
    before = launcher.source_fingerprint(tmp_path)
    (tmp_path / "src" / "a.test.tsx").write_text("x", "utf-8")
    assert launcher.source_fingerprint(tmp_path) == before


def test_missing_python_module_is_reported(monkeypatch):
    monkeypatch.setattr(launcher.importlib.util, "find_spec", lambda name: None if name == "uvicorn" else object())
    assert launcher.python_modules_missing() == ["uvicorn"]


def test_shutdown_order_is_legacy_web_api(monkeypatch):
    order = []
    monkeypatch.setattr(launcher, "stop_child", lambda proc, timeout=0: order.append(proc))
    monkeypatch.setattr(launcher, "clear_state", lambda: None)
    children = {"api": "API", "web": "WEB", "legacy": "LEG"}
    launcher._abort(children, 0)
    assert order == ["LEG", "WEB", "API"]


def test_crashed_child_stops_the_other(monkeypatch, studio_home):
    crash = subprocess.Popen([sys.executable, "-c", "import sys; sys.exit(3)"])
    sleeper = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], start_new_session=False)
    try:
        code = launcher.supervise({"api": sleeper, "web": crash})
        assert code == 1
        assert sleeper.poll() is not None
    finally:
        if sleeper.poll() is None:
            sleeper.kill()
        crash.wait(timeout=5)


def test_stop_child_only_terminates_its_own_pid(monkeypatch):
    calls = []

    class Fake:
        returncode = None

        def poll(self):
            return None

        def terminate(self):
            calls.append("terminate")

        def wait(self, timeout=None):
            calls.append("wait")
            self.returncode = 0

        def kill(self):
            calls.append("kill")

    launcher.stop_child(Fake(), timeout=1)
    assert calls == ["terminate", "wait"]


def test_status_reports_free_ports_without_starting(monkeypatch, capsys, studio_home, free_port):
    monkeypatch.setattr(launcher, "preflight", lambda **k: launcher.Plan([launcher.Check("x", "ok", "ok")]))
    code = launcher.status(_args(web_port=free_port, api_port=free_port + 1))
    out = capsys.readouterr().out
    assert code == 0
    assert "trống" in out


def test_log_rotation_keeps_bounded_files(studio_home, monkeypatch):
    monkeypatch.setattr(launcher, "LOG_ROTATE_BYTES", 10)
    studio_home.mkdir(parents=True, exist_ok=True)
    (studio_home / "api.log").write_bytes(b"x" * 20)
    handle = launcher.open_log("api.log")
    handle.close()
    assert (studio_home / "api.log.1").exists()
    assert not (studio_home / "api.log.2").exists()


def test_legacy_argv_uses_chosen_port():
    argv = launcher.legacy_argv(8519)
    assert "--server.port=8519" in argv
    assert "--server.address=127.0.0.1" in argv


def test_wrappers_have_crlf_for_bat():
    bat = launcher.ROOT / "studio.bat"
    if not bat.exists():
        pytest.skip("studio.bat not present")
    data = bat.read_bytes()
    assert b"\r\n" in data
    assert data.count(b"\n") == data.count(b"\r\n")


def test_stop_command_is_not_reported_as_crash(studio_home, monkeypatch, capsys):
    # `stop` clears the state file; a supervisor that still has its instance id
    # treats the exit of its children as a requested shutdown, with exit code 0.
    monkeypatch.setattr(launcher, "read_state", lambda: None)
    child = subprocess.Popen([sys.executable, "-c", "import sys; sys.exit(0)"])
    child.wait(timeout=10)
    code = launcher.supervise({"api": child}, instance="running-instance")
    out = capsys.readouterr().out
    assert code == 0
    assert "dừng bất ngờ" not in out


def test_api_argv_sets_graceful_shutdown_limit_in_both_modes():
    for reload in (False, True):
        argv = launcher.api_argv(8518, reload)
        index = argv.index("--timeout-graceful-shutdown")
        assert argv[index + 1] == "3"


def test_dev_api_watches_vn_and_app_folders():
    argv = launcher.api_argv(8518, True)
    watched = [argv[i + 1] for i, a in enumerate(argv) if a == "--reload-dir"]
    assert str(launcher.ROOT / "app") in watched
    assert str(launcher.ROOT / "vn") in watched


def _ports_are_free(monkeypatch):
    monkeypatch.setattr(launcher, "find_own_studio", lambda web, api: None)
    monkeypatch.setattr(launcher, "port_is_free", lambda port: True)


def test_start_says_not_ready_when_node_is_missing(monkeypatch, capsys, studio_home):
    _ports_are_free(monkeypatch)
    monkeypatch.setattr(launcher, "find_node", lambda: (None, None))
    monkeypatch.setattr(launcher, "build_status", lambda dist=None: (False, "chưa có bản dựng giao diện"))
    monkeypatch.setattr(launcher, "build_frontend", lambda **k: pytest.fail("nothing to build with"))
    monkeypatch.setattr(launcher, "spawn", lambda *a, **k: pytest.fail("must not start"))
    assert launcher.start(_args()) == launcher.NOT_READY
    assert "Node.js" in capsys.readouterr().out


def test_start_builds_a_stale_frontend_once(monkeypatch, studio_home):
    _ports_are_free(monkeypatch)
    built = []
    monkeypatch.setattr(launcher, "preflight", _ok_plan)
    monkeypatch.setattr(launcher, "find_pnpm", lambda allow_fallback: ["pnpm"])
    monkeypatch.setattr(launcher, "build_status", lambda dist=None: (bool(built), "mã giao diện đã đổi"))
    monkeypatch.setattr(launcher, "build_frontend", lambda **k: built.append(k) or 1)
    monkeypatch.setattr(launcher, "spawn", lambda *a, **k: pytest.fail("a failed build must not start"))
    assert launcher.start(_args()) == launcher.NOT_READY
    assert built == [{"allow_fallback": False}]


def _run_vn_launch(monkeypatch, argv, code, home, calls=None):
    """Runs vn/launch.py with a fake hand-over; returns (exit code, whether the old UI was opened)."""
    path = Path(launcher.ROOT) / "vn" / "launch.py"
    source = path.read_text("utf-8")
    assert 'DEFAULT_UI = "next"' in source
    copy = home / "repo" / "vn" / "launch.py"
    copy.parent.mkdir(parents=True)
    copy.write_text(source, "utf-8")
    calls = [] if calls is None else calls
    monkeypatch.setattr(subprocess, "call", lambda *a, **k: calls.append(k) or code)

    class Healthy:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return b"ok"

    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **k: Healthy())
    opened = []
    monkeypatch.setattr(webbrowser, "open", opened.append)
    monkeypatch.setattr(sys, "argv", ["launch.py", *argv])
    monkeypatch.delenv("MPT_STUDIO_UI", raising=False)
    try:
        runpy.run_path(str(copy))
    except SystemExit as stop:
        return stop.code, bool(opened)
    return 0, bool(opened)


@pytest.mark.parametrize("argv, code, expected", [
    ([], 0, (0, False)),                       # the new UI ran and ended normally
    ([], launcher.NOT_READY, (0, True)),       # nobody asked for it, machine not ready: the old UI opens
    ([], 1, (1, False)),                       # a real error stays an error
    (["--next"], launcher.NOT_READY, (launcher.NOT_READY, False)),
    (["--legacy"], 0, (0, True)),
])
def test_old_ui_opens_only_when_the_new_one_is_not_ready(monkeypatch, tmp_path, argv, code, expected):
    assert _run_vn_launch(monkeypatch, argv, code, tmp_path) == expected


@pytest.mark.parametrize("configured", [None, "/speech/python"])
def test_the_new_ui_gets_the_speech_python_that_started_it(monkeypatch, tmp_path, configured):
    if configured:
        monkeypatch.setenv("MPT_VN_PYTHON", configured)
    else:
        monkeypatch.delenv("MPT_VN_PYTHON", raising=False)
    calls: list[dict] = []
    _run_vn_launch(monkeypatch, [], 0, tmp_path, calls)
    assert calls[0]["env"]["MPT_VN_PYTHON"] == (configured or sys.executable)


@pytest.mark.parametrize("folder", ["src", "../src", ".next/src", r".next\src", " .next"])
def test_build_directories_reject_sources_and_paths(monkeypatch, folder):
    monkeypatch.setitem(launcher.COMMANDS, "start", lambda args: pytest.fail("unsafe launch"))
    monkeypatch.setenv("NEXT_DIST_DIR", folder)
    with pytest.raises(SystemExit, match="NEXT_DIST_DIR.*[.]next"):
        launcher.main(["start", "--dev"])
    monkeypatch.setenv("MPT_E2E_DIST", folder)
    with pytest.raises(SystemExit, match="MPT_E2E_DIST.*[.]next"):
        runpy.run_path(str(Path(__file__).parents[2] / "scripts/studio_e2e.py"))


def test_parallel_build_directory(monkeypatch):
    monkeypatch.setenv("NEXT_DIST_DIR", ".next-e2e-2")
    assert launcher.dist_dir_name() == ".next-e2e-2"


def test_failed_windows_tools_do_not_pass(monkeypatch):
    from scripts import verify_windows_studio as verify

    monkeypatch.setattr(verify, "results", [])
    monkeypatch.setattr(verify.shutil, "which", lambda name: name)
    monkeypatch.setattr(subprocess, "run", lambda argv, **kw: subprocess.CompletedProcess(argv, 1, "", "failed"))
    verify.check_gpu()
    verify.check_ffmpeg()
    assert [status for status, _, _ in verify.results] == ["UNVERIFIED", "UNVERIFIED"]


def test_stop_reaches_live_children_when_pid_command_fails(studio_home, monkeypatch):
    instance = "a" * 32
    launcher.write_state({"instance": instance, "pids": {"api": 123}})
    monkeypatch.setattr(launcher, "_own_api_alive", lambda state: True)
    monkeypatch.setattr(launcher, "pid_alive", lambda pid: True)
    monkeypatch.setattr(launcher, "_terminate_pid", lambda pid: None)
    assert launcher.stop(_args()) == 0
    stopped = []
    child = _Namespace(poll=lambda: None)
    monkeypatch.setattr(launcher.signal, "signal", lambda *args: None)
    monkeypatch.setattr(launcher, "stop_child", stopped.append)
    monkeypatch.setattr(launcher.time, "sleep", lambda _: pytest.fail("ignored stop request"))
    assert launcher.supervise({"api": child}, instance=instance) == 0
    assert stopped == [child]


def test_failed_start_keeps_other_studio_state(studio_home):
    launcher.write_state({"instance": "running"})
    launcher._abort({}, 1)
    assert launcher.read_state() == {"instance": "running"}
