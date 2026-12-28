"""One persistent catalogue worker per local WebUI server."""

import atexit
import os
from contextlib import contextmanager
import subprocess
import threading
import time
from filelock import FileLock, Timeout

from .analyze import Analyzer, Interrupted
from .scan import Scan, QUIET
from vn.paths import WORK
from .store import Store, put_tags, KINDS


def idle(loaded):
    try:
        values = subprocess.check_output(
            [
                "nvidia-smi",
                "--query-gpu=utilization.gpu,memory.free",
                "--format=csv,noheader,nounits",
            ],
            timeout=4,
            creationflags=QUIET,
            stderr=subprocess.DEVNULL,
        )
        load, free = map(int, values.splitlines()[0].split(b","))
        return load < 25 and free >= (950 if loaded else 5500)
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        return False


class Library:
    def __init__(self, busy=lambda: False, store=None, autostart=True):
        self.store = store or Store()
        self.busy = busy
        self.status = "Đang khởi động"
        self.halt = threading.Event()
        self.request = threading.Event()
        self.analyzing = threading.Event()
        self.refresh = threading.Event()
        self.other = threading.Event()
        self.gate = threading.Lock()
        self.ai = Analyzer(self.store, self.blocked)
        self.last_scan = float(self.store.get("last", 0))
        self.paused = self.store.get("paused") == "1"
        self.thread = threading.Thread(
            target=self.loop, daemon=True, name="local-library"
        )
        if autostart:
            self.check_exports()
            threading.Thread(
                target=self.watch, daemon=True, name="library-export-watch"
            ).start()
            self.thread.start()
            atexit.register(self.stop)

    def stop(self):
        self.halt.set()
        self.ai.interrupt()
        if self.thread.is_alive():
            self.thread.join(10)

    def pause(self, value):
        self.paused = value
        self.store.set("paused", int(value))
        if value:
            self.ai.interrupt()

    def blocked(self):
        return (
            self.halt.is_set()
            or self.request.is_set()
            or self.busy()
            or self.paused
            or self.other.is_set()
        )

    def check_exports(self):
        # Also observe jobs from an older local server that cannot call priority().
        try:
            active = any(
                not p.with_suffix(".done.json").exists()
                and time.time() - p.stat().st_mtime < 600
                for p in (WORK / "web_jobs").glob("20??????-??????-*.log")
            )
        except OSError:
            return
        if active and not self.other.is_set():
            self.other.set()
            self.ai.interrupt()
        elif not active and self.other.is_set():
            self.refresh.set()
            self.other.clear()

    def watch(self):
        while not self.halt.wait(1):
            self.check_exports()

    @contextmanager
    def priority(self):
        self.request.set()
        self.ai.interrupt()
        try:
            with self.gate:
                self.ai.unload()
                self.status = "Nhường GPU cho video"
                yield
                self.refresh.set()
        finally:
            self.request.clear()

    def loop(self):
        lock = FileLock(str(self.store.root / "worker.lock"))
        while not self.halt.is_set():
            try:
                with lock.acquire(timeout=1):
                    with self.store.connect() as db:
                        db.execute(
                            "UPDATE jobs SET state='pending' WHERE state='processing'"
                        )
                    while not self.halt.is_set():
                        wait = self.tick()
                        self.halt.wait(wait)
                    self.ai.unload()
            except Timeout:
                self.status = "Một tiến trình khác đang cập nhật thư viện"
            except Exception as exc:
                self.status = f"Chờ thử lại · {type(exc).__name__} · {str(exc)[:120]}"
                self.halt.wait(12)

    def tick(self):
        if self.blocked():
            self.status = "Đã tạm dừng" if self.paused else "Nhường GPU cho video"
            with self.gate:
                self.ai.unload()
            return 0.65
        if self.refresh.is_set() or time.time() - self.last_scan > 120:
            self.refresh.clear()
            self.status = "Đang quét nguồn"
            try:
                Scan(self.store).run()
            except Timeout:
                self.refresh.set()
                return 2
            self.last_scan = time.time()
            return 0
        with self.store.connect() as db:
            row = db.execute(
                """SELECT a.*,j.attempts FROM jobs j JOIN assets a ON a.id=j.asset
             WHERE j.state IN ('pending','error') AND j.attempts<3 AND j.next<=?
             AND EXISTS(SELECT 1 FROM locations l JOIN sources s USING(root)
                 WHERE l.asset=a.id AND s.active AND l.online)
             ORDER BY (j.next<0) DESC, CASE a.kind WHEN 'video' THEN 0 WHEN 'script' THEN 1 WHEN 'clip' THEN 3
             WHEN 'image' THEN 4 ELSE 2 END, a.rowid DESC LIMIT 1""",
                (time.time(),),
            ).fetchone()
        if not row:
            self.status = "Đã cập nhật"
            with self.gate:
                self.ai.unload()
            return 3
        if not idle(bool(self.ai.loaded)):
            self.status = "Chờ GPU rảnh"
            with self.gate:
                self.ai.unload()
            return 4
        with self.gate:
            if self.blocked():
                return 0.2
            try:
                with FileLock(str(self.store.root.parent / "render.lock"), timeout=0):
                    return self.analyze(row)
            except Timeout:
                self.status = "Nhường GPU cho video"
                return 1

    def analyze(self, row):
        key = row["id"]
        self.status = "Đang phân tích · " + KINDS[row["kind"]]
        with self.store.connect() as db:
            db.execute("UPDATE jobs SET state='processing' WHERE asset=?", (key,))
        self.analyzing.set()
        state, error, delay = "pending", "", 0
        tags = []
        try:
            tags = self.ai.tags(row)
            self.ai.check()
            state = "done" if tags else "unknown"
            if row["kind"] == "audio":
                error = (
                    "Chưa có mô hình nghe nhạc và hiệu ứng. Chỉ dùng thông tin nguồn."
                )
        except Exception as exc:
            if not self.blocked() and not isinstance(exc, Interrupted):
                state = "error"
                error = f"{type(exc).__name__} · {str(exc)[:140]}"
                delay = 60 * (row["attempts"] + 1)
            elif not self.blocked():
                self.refresh.set()
        finally:
            self.analyzing.clear()
            with self.store.connect() as db:
                if state in ("done", "unknown"):
                    db.execute("DELETE FROM tags WHERE asset=? AND origin='ai'", (key,))
                    put_tags(db, key, tags, "ai")
                db.execute(
                    "UPDATE jobs SET state=?,attempts=attempts+?,next=?,error=? WHERE asset=?",
                    (state, int(state == "error"), time.time() + delay, error, key),
                )
            if self.blocked():
                self.ai.unload()
        # Let NVIDIA's utilization sample roll past our own inference before
        # deciding another process needs the card. Keep the models warm.
        return 5 if state == "error" else 1.25


_shared = None
_init = threading.Lock()


def shared():
    global _shared
    with _init:
        if _shared is None:
            _shared = Library(autostart=os.getenv("MPT_LIBRARY_OFF") != "1")
            if os.getenv("MPT_LIBRARY_OFF") == "1":
                _shared.status = "Tác vụ nền đã tắt"
        return _shared
