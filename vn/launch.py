"""Start the localhost-only Vietnamese WebUI or reuse a running instance.

The Next.js Studio (``python -m app.studio.launcher``) opens by default. The way back:

* ``--legacy`` or ``MPT_STUDIO_UI=legacy``: the Streamlit UI on 8517, as before
* ``DEFAULT_UI = "legacy"`` below makes that the default again; ``--next`` then opens the new one

When the Next.js Studio is only the default (nobody asked for it) and this machine is not ready
for it (no Node.js, packages not installed), the launcher says what is missing and opens the old UI.
"""

from pathlib import Path
import os, sys, subprocess, time, urllib.request, webbrowser

DEFAULT_UI = "next"
UI_CHOICES = ("legacy", "next")
NOT_READY = 3  # app.studio.launcher.NOT_READY; not imported, this file also runs on the speech Python

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from vn.paths import WORK
state = WORK / "web_jobs"
state.mkdir(parents=True, exist_ok=True)
url = "http://127.0.0.1:8517"


def choose_ui(argv, environ):
    if "--legacy" in argv:
        return "legacy"
    if "--next" in argv:
        return "next"
    requested = environ.get("MPT_STUDIO_UI", "").strip().lower()
    return requested if requested in UI_CHOICES else DEFAULT_UI


def run_next(argv):
    """Hand over to the Next.js launcher, which supervises its own children."""
    ui_python = root / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    python = str(ui_python) if ui_python.is_file() else sys.executable
    forwarded = [arg for arg in argv if arg not in ("--next", "--legacy")]
    # The Python that runs this file has the speech packages; the server itself runs on .venv.
    env = {**os.environ, "MPT_VN_PYTHON": os.environ.get("MPT_VN_PYTHON") or sys.executable}
    return subprocess.call([python, "-X", "utf8", "-m", "app.studio.launcher", "start", *forwarded], cwd=root, env=env)


def healthy():
    try:
        with urllib.request.urlopen(url + "/_stcore/health", timeout=1) as r:
            return r.read() == b"ok"
    except OSError:
        return False


if choose_ui(sys.argv, os.environ) == "next":
    code = run_next(sys.argv[1:])
    asked = "--next" in sys.argv or os.environ.get("MPT_STUDIO_UI", "").strip().lower() == "next"
    if code != NOT_READY or asked:
        sys.exit(code)
    print("Máy này chưa đủ điều kiện chạy giao diện mới (xem các dòng ở trên), nên mở giao diện cũ.")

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
