"""Shared fixtures for the library tests: a temporary catalogue with real tiny files.

The catalogue rows are written with the same columns the scanner uses, so the code under
test reads what the real engine would have written. No scan, no ffprobe, no worker thread.
"""

from __future__ import annotations

import hashlib
import os
import threading
import time
from pathlib import Path

import pytest

from app.studio.library import service
from vn.library.store import Store, fold


class FakeWorker:
    """Stands in for vn.library.worker.Library: no threads, no GPU."""

    def __init__(self) -> None:
        self.status = "Đã cập nhật"
        self.paused = False
        self.refresh = threading.Event()

    def pause(self, value: bool) -> None:
        self.paused = value


class Catalogue:
    def __init__(self, tmp_path: Path) -> None:
        self.tmp = tmp_path
        self.store = Store(root=tmp_path / "library")
        self.media = tmp_path / "kho-phim"
        self.media.mkdir()
        self.store.add(self.media, "Kho thử")
        self.root = str(self.media.resolve())
        self.clock = 1_767_000_000  # seconds; each item gets its own mtime
        self.count = 0

    def add(
        self,
        name: str,
        *,
        kind: str = "video",
        title: str | None = None,
        topic: str = "",
        speaker: str = "",
        duration: float = 0.0,
        width: int = 0,
        height: int = 0,
        body: str = "",
        tags: tuple[str, ...] = (),
        state: str = "done",
        error: str = "",
        data: bytes | None = None,
        credit: str = "",
        online: int = 1,
        folder: Path | None = None,
    ) -> str:
        folder = folder or self.media
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = data if data is not None else f"noi-dung-{name}".encode("utf-8")
        path.write_bytes(payload)
        self.count += 1
        os.utime(
            path,
            ns=((self.clock + self.count) * 10**9, (self.clock + self.count) * 10**9),
        )
        info = path.stat()
        asset_id = hashlib.sha256(payload + name.encode("utf-8")).hexdigest()
        with self.store.connect() as db:
            db.execute(
                "INSERT OR IGNORE INTO assets VALUES(?,?,?,?,?,?,?,?,?,?)",
                (
                    asset_id,
                    kind,
                    title or name,
                    topic,
                    speaker,
                    duration,
                    width,
                    height,
                    body,
                    1,
                ),
            )
            db.execute(
                "INSERT INTO locations VALUES(?,?,?,?,?,?,?,?,?)",
                (
                    str(path),
                    str(folder.resolve()) if folder != self.media else self.root,
                    asset_id,
                    info.st_size,
                    info.st_mtime_ns,
                    info.st_ctime_ns,
                    credit,
                    time.time_ns(),
                    online,
                ),
            )
            db.execute(
                "INSERT OR IGNORE INTO jobs(asset,state,error) VALUES(?,?,?)",
                (asset_id, state, error),
            )
            for label in tags:
                db.execute(
                    "INSERT OR REPLACE INTO tags VALUES(?,?,?,?)",
                    (asset_id, fold(label), label, "meta"),
                )
        service.invalidate()  # the scanner would do this on its own; tests need it now
        return asset_id

    def export(
        self,
        run: str,
        asset: str,
        *,
        style: str = "Tiêu chuẩn",
        topic: str = "",
        speaker: str = "",
        revision: str = "",
        flagged: str = "",
        links: tuple[tuple[str, str, int], ...] = (),
    ) -> None:
        with self.store.connect() as db:
            db.execute(
                "INSERT INTO exports VALUES(?,?,?,?,?,?,?,?)",
                (run, asset, topic, speaker, style, revision, flagged, time.time_ns()),
            )
            for item, role, scene in links:
                db.execute(
                    "INSERT INTO links VALUES(?,?,?,?)", (run, item, role, scene)
                )

    def write_file(self, name: str, data: bytes = b"x") -> Path:
        path = self.media / name
        path.write_bytes(data)
        return path


@pytest.fixture
def cat(tmp_path, monkeypatch) -> Catalogue:
    from app.studio.library import index as index_mod
    from app.studio.library import service

    monkeypatch.delenv("MPT_STUDIO_TOKEN", raising=False)
    catalogue = Catalogue(tmp_path)
    service.set_store(catalogue.store)
    service.set_worker(FakeWorker())
    index_mod._indexes.clear()
    yield catalogue
    service.set_store(None)
    service.set_worker(None)
    index_mod._indexes.clear()


@pytest.fixture
def api(cat):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from app.controllers import studio
    from app.studio.errors import StudioError

    app = FastAPI()
    app.add_exception_handler(StudioError, studio.error_response)
    app.include_router(studio.build())
    return TestClient(
        app, base_url="http://127.0.0.1"
    )  # loopback Host for the studio host guard
