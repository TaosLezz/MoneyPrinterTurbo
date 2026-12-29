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


SITCOM_WORKER = ROOT / "test" / "studio" / "fake_engines" / "sitcom_worker.py"
FAKE_OLLAMA_MODEL = "qwen3.5:4b"  # the model name the readiness check looks for (app/studio/cartoons/readiness.py)
V3_VOICES = [
    "Thanh Bình", "Mạnh Dũng", "Phạm Tuyên", "Trúc Ly", "Quỳnh Anh", "Ngọc Linh", "Anh Khôi", "Minh Quân Pro", "Xuân Vĩnh",
]


def fake_sitcom_script() -> Path | None:
    """The fake sitcom worker when the switch is active; the real vn.sitcom otherwise."""
    if throwaway_home() is None or not SITCOM_WORKER.is_file():
        return None
    return SITCOM_WORKER


def fake_ollama_models() -> set[str] | None:
    """Readiness answer for Ollama: the model the sitcom needs is 'installed'. None = not active (ask the real service)."""
    return {FAKE_OLLAMA_MODEL} if throwaway_home() is not None else None


def fake_gpu_ready() -> bool:
    """Readiness answer for the GPU check: the E2E stack has no GPU, the fake worker needs none."""
    return throwaway_home() is not None


def seed_fake_v3(home: Path) -> Path:
    """Fake V3 voice bundle: the manifest with the voice names and empty weight files (readiness only)."""
    import json

    if not home.name.startswith("mpt-e2e-") or not (home / MARKER).is_file():
        raise ValueError("refused: not a marked E2E home")
    work = home / "vn" / "work"
    manifest = work / "v3turbo" / "gguf" / "voices" / "manifest.json"
    manifest.parent.mkdir(parents=True, exist_ok=True)
    manifest.write_text(json.dumps({"fake": True, "voices": [{"name": f"v3:{name}"} for name in V3_VOICES]},
                                   ensure_ascii=False, indent=2), encoding="utf-8")
    for rel in ("v3turbo/update/model.safetensors", "moss-nano/model-00001-of-00001.safetensors"):
        target = work / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.touch(exist_ok=True)
    return manifest
