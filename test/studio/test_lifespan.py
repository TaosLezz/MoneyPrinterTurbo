"""Studio background work at start-up and shutdown (MPT_STUDIO=1). Offline; no library starts."""

import threading
import time

import pytest
from filelock import FileLock

import app.asgi as asgi


@pytest.fixture(autouse=True)
def _no_real_cleanup(monkeypatch, tmp_path):
    from app.studio import uploads

    monkeypatch.setattr(uploads, "storage_root", lambda: tmp_path / "data")
    monkeypatch.setattr(uploads, "start_cleanup_timer", lambda: threading.Event())


def test_nothing_starts_without_studio_flag(monkeypatch):
    monkeypatch.delenv("MPT_STUDIO", raising=False)
    assert asgi._start_studio_background() == []


def test_library_off_only_keeps_upload_cleanup(monkeypatch):
    monkeypatch.setenv("MPT_STUDIO", "1")
    monkeypatch.setenv("MPT_LIBRARY_OFF", "1")
    stops = asgi._start_studio_background()
    assert len(stops) == 1


def test_no_double_work_when_legacy_holds_the_lock(monkeypatch, tmp_path):
    monkeypatch.setenv("MPT_STUDIO", "1")
    monkeypatch.delenv("MPT_LIBRARY_OFF", raising=False)
    monkeypatch.setattr(asgi, "_legacy_lock_path", lambda: tmp_path / "worker.lock")
    holder = FileLock(str(tmp_path / "worker.lock"))
    holder.acquire()
    started = []
    import vn.library.worker as worker
    monkeypatch.setattr(worker, "shared", lambda: started.append(1))
    try:
        asgi._start_studio_background()
    finally:
        holder.release()
    assert started == []


def test_free_lock_starts_the_indexer_and_stop_is_quick(monkeypatch, tmp_path):
    monkeypatch.setenv("MPT_STUDIO", "1")
    monkeypatch.delenv("MPT_LIBRARY_OFF", raising=False)
    monkeypatch.setattr(asgi, "_legacy_lock_path", lambda: tmp_path / "worker.lock")

    class FakeLibrary:
        stopped = False

        def stop(self):
            time.sleep(0.05)
            self.stopped = True

    fake = FakeLibrary()
    import vn.library.worker as worker
    monkeypatch.setattr(worker, "shared", lambda: fake)
    import vn.trends as trends
    monkeypatch.setattr(trends, "start", lambda: threading.Event())
    stops = asgi._start_studio_background()
    started = time.monotonic()
    asgi._stop_studio_background(stops)
    assert fake.stopped and time.monotonic() - started < 5


def test_failing_pieces_are_tolerated(monkeypatch, tmp_path):
    monkeypatch.setenv("MPT_STUDIO", "1")
    monkeypatch.delenv("MPT_LIBRARY_OFF", raising=False)
    monkeypatch.setattr(asgi, "_legacy_lock_path", lambda: tmp_path / "worker.lock")
    import vn.library.worker as worker

    def broken():
        raise RuntimeError("no library here")

    monkeypatch.setattr(worker, "shared", broken)
    stops = asgi._start_studio_background()
    assert len(stops) == 1  # upload clean-up only
    asgi._stop_studio_background(stops)


def test_stop_survives_a_hanging_task(monkeypatch):
    release = threading.Event()

    def hang():
        release.wait(10)

    started = time.monotonic()
    asgi._stop_studio_background([hang])
    assert time.monotonic() - started < 7
    release.set()
