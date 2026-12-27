"""Serial WebUI jobs over a private stdin pipe. Keep the CUDA child warm."""

import contextlib
import json
import os
from pathlib import Path
import sys
import threading
import time
import traceback

from . import run


def serve():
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
                generation += 1
                if timer:
                    timer.cancel()
                os.environ["MPT_VN_REPORT"] = report
                log = Path(report).with_suffix("").with_suffix(".log")
                start = time.perf_counter()
                ok = False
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
                        run._main(args)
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
                timer = threading.Timer(idle, release, args=(generation,))
                timer.daemon = True
                timer.start()
                if os.environ.get("MPT_VN_WRITER") == "openai":
                    break
    finally:
        if timer:
            timer.cancel()
        with lock:
            run._session.close()


if __name__ == "__main__":
    serve()
