"""Test-only switch: replace the outermost Studio Việt worker by a fake that writes the same files.

Active only when BOTH hold: the environment variable ``MPT_E2E_FAKE_ENGINES=1`` and ``MPT_HOME`` points to a
folder that scripts/studio_e2e.py created (its name starts with ``mpt-e2e-`` and it holds the marker file with
the exact text below). Nothing else turns it on. A normal start never reaches this code path with the switch on.
"""

from __future__ import annotations

import os
from pathlib import Path

ENV = "MPT_E2E_FAKE_ENGINES"
MARKER = ".mpt-e2e-home"
MARKER_TEXT = "created by scripts/studio_e2e.py; safe to delete\n"
ROOT = Path(__file__).resolve().parents[1]
FAKE_JOBS = ROOT / "test" / "studio" / "fake_engines" / "vn_jobs.py"


def throwaway_home() -> Path | None:
    """The marked E2E home, or None when the switch is not active."""
    if os.environ.get(ENV) != "1":
        return None
    raw = os.environ.get("MPT_HOME", "")
    if not raw:
        return None
    home = Path(raw)
    if not home.name.startswith("mpt-e2e-"):
        return None
    marker = home / MARKER
    try:
        if marker.read_text(encoding="utf-8") != MARKER_TEXT:
            return None
    except OSError:
        return None
    return home


def fake_jobs_script() -> Path | None:
    """The fake worker script when the switch is active and the script exists."""
    if throwaway_home() is None or not FAKE_JOBS.is_file():
        return None
    return FAKE_JOBS


def seed_fake_models(home: Path) -> Path:
    """Fake model folder for the throwaway home: the readiness probes find a voice model file.

    Writes ``<home>/vn/work/model/voices.json`` with preset names only (no weights). Called by scripts/studio_e2e.py
    while it builds its own home; refuses any other folder.
    """
    import json

    if not home.name.startswith("mpt-e2e-") or not (home / MARKER).is_file():
        raise ValueError("refused: not a marked E2E home")
    model = home / "vn" / "work" / "model"
    model.mkdir(parents=True, exist_ok=True)
    presets = {
        name: {"description": f"Giọng {name} (giả lập E2E)"}
        for name in ("Ly", "Ngoc", "Doan", "Binh", "Tuyen", "Vinh")
    }
    target = model / "voices.json"
    target.write_text(json.dumps({"fake": True, "presets": presets}, ensure_ascii=False, indent=2), encoding="utf-8")
    (home / "vn" / "outputs").mkdir(parents=True, exist_ok=True)
    return target
