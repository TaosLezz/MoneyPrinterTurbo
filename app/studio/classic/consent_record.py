"""The paid-consent record of the classic page: a random salt and the digests of runs already bought.

Kept in the studio storage so that a restart does not make a bought run buyable again. The file holds no API key,
no raw charge value and no prompt: only a random salt (so that signatures stay the same across a restart) and
SHA-256 digests of consent signatures. Written atomically (temporary file, then ``os.replace``).
"""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import threading
from pathlib import Path

from app.paths import storage_root

_lock = threading.Lock()
_cache: dict | None = None
_cache_path: Path | None = None


def record_path() -> Path:
    """Where the record lives. Tests replace this function to use a temporary folder."""
    return storage_root() / "studio" / "classic-consents.json"


def _load() -> dict:
    global _cache, _cache_path
    path = record_path()
    if _cache is not None and _cache_path == path:
        return _cache
    data: dict = {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError, OSError):
        data = {}
    if not isinstance(data, dict) or not isinstance(data.get("salt"), str) or not data.get("salt"):
        data = {"salt": secrets.token_hex(32), "spent": []}
        _write(path, data)
    if not isinstance(data.get("spent"), list):
        data["spent"] = []
    _cache, _cache_path = data, path
    return data


def _write(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, sort_keys=True), encoding="utf-8")
    os.replace(tmp, path)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass  # Windows: the folder is already the user's own


def salt() -> bytes:
    """The salt the consent signatures are made with: the same after a restart."""
    with _lock:
        return bytes.fromhex(_load()["salt"])


def _digest(signature: str) -> str:
    return hashlib.sha256(signature.encode("utf-8")).hexdigest()


def is_spent(signatures: list[str]) -> bool:
    with _lock:
        spent = set(_load()["spent"])
    return any(_digest(sig) in spent for sig in signatures if sig)


def mark_spent(signatures: list[str]) -> None:
    with _lock:
        data = _load()
        known = set(data["spent"])
        new = [_digest(sig) for sig in signatures if sig]
        if not new or all(d in known for d in new):
            return
        data["spent"] = sorted(known | set(new))
        _write(record_path(), data)


def reset_cache() -> None:
    """Forget the loaded copy (the next call reads the file again)."""
    global _cache, _cache_path
    with _lock:
        _cache, _cache_path = None, None
