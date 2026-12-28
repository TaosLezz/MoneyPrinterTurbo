"""Start the localhost-only Vietnamese WebUI or reuse a running instance."""

from pathlib import Path
import os, sys, subprocess, time, urllib.request, webbrowser

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from vn.paths import WORK
state = WORK / "web_jobs"
state.mkdir(parents=True, exist_ok=True)
url = "http://127.0.0.1:8517"


def healthy():
    try:
        with urllib.request.urlopen(url + "/_stcore/health", timeout=1) as r:
            return r.read() == b"ok"
    except OSError:
        return False


if not healthy():
    ui_python = root / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    unified = ui_python.is_file()
    speech_python = os.environ.get("MPT_VN_PYTHON", sys.executable)
    with (state / "server.log").open("ab") as stream:
        child = subprocess.Popen(
            [
                str(ui_python) if unified else sys.executable,
                "-X",
                "utf8",
                "-m",
                "vn.library.server",
                "run",
                "webui/Main.py",
                "--server.address=127.0.0.1",
                "--server.port=8517",
                "--server.headless=true",
                "--browser.gatherUsageStats=false",
                "--server.fileWatcherType=none",
                "--theme.base=light",
                "--theme.primaryColor=#08766b",
                "--theme.textColor=#132c37",
                "--theme.secondaryBackgroundColor=#f1f5f6",
            ],
            cwd=root,
            env={
                **os.environ, "MPT_VN_LOCAL": "1", "MPT_UNIFIED": str(int(unified)),
                "MPT_VN_PYTHON": speech_python,
            },
            stdin=subprocess.DEVNULL,
            stdout=stream,
            stderr=subprocess.STDOUT,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    for i in range(80):
        if healthy():
            break
        if child.poll() is not None:
            break
        time.sleep(0.3)
    if not healthy():
        sys.exit("Cannot start local server. See " + str(state / "server.log"))
print(url)
if "--no-browser" not in sys.argv:
    webbrowser.open(url)
