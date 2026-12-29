"""C-194: a real process reads the level the Studio writes (diagnostics.log_level wins over top-level log_level)."""

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CODE = "import app.config\nfrom app.utils.logging_utils import get_logging_options\nprint(get_logging_options()[0])"


def _level(home: Path, text: str) -> str:
    (home / "config.toml").write_text(text, encoding="utf-8")
    env = {**os.environ, "MPT_HOME": str(home)}
    env.pop("MPT_DESKTOP", None)
    proc = subprocess.run([sys.executable, "-c", CODE], cwd=ROOT, env=env, capture_output=True, text=True, timeout=180)
    assert proc.returncode == 0, proc.stderr[-1500:]
    return proc.stdout.strip().splitlines()[-1]


def test_diagnostics_level_written_by_the_studio_is_the_one_that_runs(tmp_path):
    home = tmp_path / "h"
    home.mkdir()
    assert _level(home, 'log_level = "DEBUG"\n[diagnostics]\nlog_level = "WARNING"\n') == "WARNING"


def test_top_level_level_runs_only_without_the_diagnostics_key(tmp_path):
    home = tmp_path / "h2"
    home.mkdir()
    assert _level(home, 'log_level = "ERROR"\n[diagnostics]\nlog_requests = false\n') == "ERROR"
