"""The E2E fake-engine switch: on only for a marked throw-away home, and the fake worker writes the real files."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
MARKER_TEXT = "created by scripts/studio_e2e.py; safe to delete\n"


def _env(home: Path | None, switch: str | None) -> dict:
    env = dict(os.environ)
    env.pop("MPT_E2E_FAKE_ENGINES", None)
    env.pop("MPT_HOME", None)
    if switch is not None:
        env["MPT_E2E_FAKE_ENGINES"] = switch
    if home is not None:
        env["MPT_HOME"] = str(home)
    env["PYTHONUTF8"] = "1"
    return env


def _probe(env: dict) -> dict:
    code = ("import json, vn.paths as p, vn.e2e_switch as s;"
            "print(json.dumps({'home': str(p.HOME), 'fake': str(s.fake_jobs_script() or '')}))")
    out = subprocess.run([sys.executable, "-c", code], cwd=REPO, env=env, capture_output=True, text=True, timeout=120)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout.strip().splitlines()[-1])


def _marked(tmp_path: Path, name: str = "mpt-e2e-probe") -> Path:
    home = tmp_path / name
    home.mkdir()
    (home / ".mpt-e2e-home").write_text(MARKER_TEXT, encoding="utf-8")
    return home


def test_refused_without_the_switch(tmp_path):
    home = _marked(tmp_path)
    assert _probe(_env(home, None))["fake"] == ""
    assert _probe(_env(home, "0"))["fake"] == ""


def test_refused_for_a_normal_home_even_with_the_switch(tmp_path):
    normal = tmp_path / "my-studio"
    normal.mkdir()
    (normal / ".mpt-e2e-home").write_text(MARKER_TEXT, encoding="utf-8")
    assert _probe(_env(normal, "1"))["fake"] == ""


def test_refused_without_the_marker_file(tmp_path):
    home = tmp_path / "mpt-e2e-nomarker"
    home.mkdir()
    assert _probe(_env(home, "1"))["fake"] == ""


def test_refused_with_a_wrong_marker_text(tmp_path):
    home = _marked(tmp_path)
    (home / ".mpt-e2e-home").write_text("something else\n", encoding="utf-8")
    assert _probe(_env(home, "1"))["fake"] == ""


def test_refused_without_any_home(tmp_path):
    assert _probe(_env(None, "1"))["fake"] == ""


def test_active_only_for_the_marked_home_and_redirects_the_vn_home(tmp_path):
    home = _marked(tmp_path)
    got = _probe(_env(home, "1"))
    assert got["fake"].endswith(str(Path("test") / "studio" / "fake_engines" / "vn_jobs.py"))
    assert got["home"] == str(home / "vn")


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg needed for the clip")
def test_fake_worker_writes_the_real_files_through_the_real_queue(tmp_path):
    home = _marked(tmp_path)
    code = (
        "import json, time, vn.queue as q;"
        "queue = q.Queue();"
        "assert queue.start('Tại sao vàng tăng giá?', 'auto', 30, ident='e2e-probe-1');"
        "job = queue.job;"
        "deadline = time.time() + 60;"
        "time.sleep(0.2)\n"
        "while not job['done'].exists() and time.time() < deadline: time.sleep(0.2)\n"
        "print(json.dumps({'done': job['done'].read_text('utf8'), 'out': str(job['path'])}))"
    )
    out = subprocess.run([sys.executable, "-c", code], cwd=REPO, env=_env(home, "1"),
                         capture_output=True, text=True, timeout=180)
    assert out.returncode == 0, out.stderr
    got = json.loads(out.stdout.strip().splitlines()[-1])
    assert json.loads(got["done"]) == {"ok": True}
    video = Path(got["out"])
    assert video.is_file() and video.parent == home / "vn" / "outputs"
    jobs = home / "vn" / "work" / "web_jobs"
    assert (jobs / "e2e-probe-1.log").read_text("utf-8").count("\n") >= 4
    library = json.loads((jobs / "e2e-probe-1.library.json").read_text("utf-8"))
    assert library["story"]["title"] == "Tại sao vàng tăng giá?"
