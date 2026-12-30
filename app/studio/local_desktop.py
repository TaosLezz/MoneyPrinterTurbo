"""Native windows belong only to the interactive machine running Studio."""

import os
import sys


def local_desktop() -> bool:
    if os.environ.get("SSH_CONNECTION"):
        return False
    if os.environ.get("MPT_OPEN_FOLDERS", os.environ.get("MPT_DESKTOP")) != "1":
        return False
    return sys.platform in ("darwin", "win32") or bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))
