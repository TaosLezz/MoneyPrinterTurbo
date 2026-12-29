"""A real process with a fresh MPT_HOME: one PATCH of one key adds exactly one line to a file with only [app]."""

import difflib
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CODE = """
import sys
from app.studio.settings import service, store
from app.config import config
path = config.config_file
service.save({"app.max_concurrent_tasks": 2}, [], store.revision_of(__import__("pathlib").Path(path)))
"""


def test_one_patch_in_a_fresh_home_adds_exactly_one_line(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    original = "[app]\nhide_config = false\n"
    (home / "config.toml").write_bytes(original.encode("utf-8"))
    env = {**os.environ, "MPT_HOME": str(home), "MPT_STUDIO": "1"}
    env.pop("MPT_DESKTOP", None)
    proc = subprocess.run([sys.executable, "-c", CODE], cwd=ROOT, env=env, capture_output=True, text=True, timeout=180)
    assert proc.returncode == 0, proc.stderr[-2000:]
    after = (home / "config.toml").read_text(encoding="utf-8")
    diff = [line for line in difflib.ndiff(original.splitlines(), after.splitlines()) if line[:1] in "+-"]
    assert diff == ["+ max_concurrent_tasks = 2"], diff
