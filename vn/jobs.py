"""Serial WebUI jobs over a private stdin pipe. Keep the CUDA child warm."""

import contextlib
import json
import os
from pathlib import Path
import sys
import threading
import time
import traceback
from filelock import FileLock

from . import runs
from .paths import WORK


def serve():
    run = None
    lock = threading.Lock()
    idle = max(0, int(os.environ.get("MPT_VN_IDLE_SECONDS", "600")))
    generation = 0
    timer = None

    def release(token):
        with lock:
            if token == generation:
                run._session.close()

    def requests():
        yield sys.argv[1:], os.environ["MPT_VN_REPORT"]
        for line in sys.stdin:
            yield json.loads(line)

    try:
        for args, report in requests():
            with lock:
                os.environ["MPT_VN_REPORT"] = report
                log = Path(report).with_suffix("").with_suffix(".log")
                start = time.perf_counter()
                ok = False
                alive = runs.alive_lock(log)
                alive.acquire()
                if os.getenv("MPT_VN_CLAIM") == "1" and not runs.claim(log):  # stopped before it began
                    alive.release()
                    continue
                generation += 1
                if timer:
                    timer.cancel()
                from . import run, producer

                with (
                    log.open("a", encoding="utf8", buffering=1) as stream,
                    contextlib.redirect_stdout(stream),
                    contextlib.redirect_stderr(stream),
                ):
                    try:
                        proc = run._session.proc
                        print(
                            f"SESSION job={generation} gpu_pid={proc.pid if proc and proc.poll() is None else 'cold'}"
                        )
                        # Multiple local server instances can share the same GPU.
                        print("STEP wait_gpu", flush=True)
                        with FileLock(str(WORK / "render.lock")):
                            if os.getenv("MPT_VN_HERMES") == "1":
                                producer.wait_gpu()
                                producer.prepare(args, log)
                                print("STEP wait_gpu", flush=True)
                                producer.wait_gpu()
                            run._main(args)
                            try:
                                producer.remember(log)
                            except (OSError, ValueError, TypeError, KeyError):
                                print("Không lưu được thống kê kiểm tra lời đọc.")
                        ok = True
                    except (Exception, SystemExit):
                        traceback.print_exc()
                        run._session.close()
                    if run._session.proc:
                        try:
                            run.worker("rest", [])
                        except Exception:
                            run._session.close()
                run._atomic_json(
                    log.with_suffix(".done.json"),
                    dict(ok=ok, seconds=time.perf_counter() - start),
                )
                alive.release()
                timer = threading.Timer(idle, release, args=(generation,))
                timer.daemon = True
                timer.start()
                if os.getenv("MPT_VN_HERMES") == "1" or os.environ.get("MPT_VN_WRITER") in {"openai", "codex"}:
                    break
    finally:
        if timer:
            timer.cancel()
        with lock:
            if run is not None:
                run._session.close()


if __name__ == "__main__":
    serve()
