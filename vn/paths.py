"""Keep models, media and user data outside version control."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "storage" / "vn-local.json"
_config = json.loads(CONFIG.read_text("utf-8-sig")) if CONFIG.exists() else {}


def local_path(key, default):
    return (ROOT / Path(_config.get(key, default)).expanduser()).resolve()


from vn.e2e_switch import throwaway_home  # noqa: E402  (None unless the E2E switch is on)

HOME = (throwaway_home() / "vn") if throwaway_home() else local_path("home", "storage/vn")
WORK = HOME / "work"
SRC = local_path("source", HOME / "source")
SPEECH = local_path("speech", WORK / "speech")
HISTORY = local_path("history", HOME / "history")
ASSETS = local_path("assets", HOME / "assets")
