"""Local Vietnamese production queue: one GPU task at a time, survives page reloads. Streamlit-free.

``Queue`` starts and follows the ``vn.jobs`` worker. ``shared_queue()`` is the process-wide queue
used by the Studio API; the legacy Streamlit page keeps its own ``queue()`` on top of the same class.
"""

from contextlib import ExitStack
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
from uuid import uuid4
from datetime import datetime

from vn import runs, writer
from vn.e2e_switch import fake_jobs_script

ROOT = Path(__file__).resolve().parents[1]
from vn.paths import HOME, WORK  # noqa: E402

OUTPUT = HOME / "outputs"
JOBS = WORK / "web_jobs"

STAGES = {
    "hermes": (4, "Hermes đang lập đề cương từ kho cảnh và lịch sử chất lượng"),
    "wait_gpu": (2, "Chờ phiên khác dùng xong GPU"),
    "plan": (10, "Đang viết kịch bản"),
    "search": (26, "Đang chọn cảnh từ kho video"),
    "voice": (40, "Đang tạo giọng đọc"),
    "listen": (56, "Đang đối chiếu lời đọc với kịch bản"),
    "retry": (62, "Đang đọc lại những câu chưa rõ"),
    "continuity": (66, "Đang thử đọc liền và đối chiếu các điểm nối"),
    "render": (72, "Đang ghép hình, phụ đề và âm thanh"),
    "check": (95, "Đang kiểm tra file MP4"),
    "rewrite": (96, "Đang viết lại và thử giọng cho câu chưa rõ"),
    "remix": (98, "Đang ghép lời mới, cập nhật phụ đề và kiểm tra lại"),
    "finish": (99, "Đang lưu MP4"),
}


class Queue:
    """One GPU task across reruns and tabs. The subprocess survives refresh."""

    def __init__(self):
        self.lock = threading.Lock()
        self.process = None
        self.job = None
        self.library = None

    def busy(self):
        return bool(
            self.job and not self.job["done"].is_file() and self.process.poll() is None
        )

    def succeeded(self):
        return bool(
            self.job
            and self.job["done"].is_file()
            and json.loads(self.job["done"].read_text("utf8"))["ok"]
        )

    def start(self, topic, voice, seconds, *, review=False, fresh=False, api=None, options=None, script="", codex=False, hermes=False, ident=None):
        """Start one video. ``ident`` is given only when the caller already promised a run id (studio queue)."""
        with self.lock, ExitStack() as stack:
            if self.busy():
                return False
            if self.library:
                stack.enter_context(self.library.priority())
            JOBS.mkdir(parents=True, exist_ok=True)
            ident = ident or datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid4().hex[:6]
            path = OUTPUT / f"Video-{ident}.mp4"
            log = JOBS / f"{ident}.log"
            cmd = [
                os.environ.get("MPT_VN_PYTHON", sys.executable),
                "-X",
                "utf8",
                "-u",
                "-m",
                "vn.jobs",
                "--topic=" + topic,
                "--voice",
                voice,
                "--seconds",
                str(seconds),
                "--out",
                str(path),
            ]
            if script:
                from vn.local_options import manual_story

                story = JOBS / f"{ident}.input.json"
                story.write_text(json.dumps(manual_story(topic, script, seconds)), encoding="utf8")
                cmd[6:7] = ["--story", str(story)]
            if options:
                cmd.extend(["--local-options", json.dumps(options)])
            if review:
                cmd.append("--review")
            env = os.environ.copy()
            env["MPT_VN_WRITER"] = "openai" if api else "ollama"
            env.pop("MPT_VN_API_KEY", None)
            env.pop("OPENAI_API_KEY", None)
            env["MPT_VN_HERMES"] = "1" if hermes else "0"
            if hermes:
                env["MPT_VN_IDLE_SECONDS"] = "0"
            if codex:
                env.update(MPT_VN_WRITER="codex", MPT_VN_CODEX_CONFIRMED="1", MPT_VN_IDLE_SECONDS="0")
            if api:
                base, model, token = api
                env.update(
                    MPT_VN_BASE_URL=writer.endpoint(base),
                    MPT_VN_MODEL=model,
                    MPT_VN_API_KEY=token,
                    MPT_VN_API_CONFIRMED="1",
                    MPT_VN_IDLE_SECONDS="0",
                )
            if fresh:
                cache = WORK / "runs" / ident
                cache.mkdir(parents=True, exist_ok=False)
                env["MPT_VN_CACHE"] = str(cache)
                env["MPT_VN_IDLE_SECONDS"] = "0"
                env.pop("MPT_VN_BRIEF", None)
            if (
                self.process
                and self.process.poll() is None
                and (
                    api
                    or hermes
                    or codex
                    or fresh
                    or (
                        self.job
                        and (
                            self.job.get("fresh")
                            or self.job.get("api")
                            or self.job.get("hermes")
                            or self.job.get("codex")
                            or self.job["voice"].startswith("f5:") != voice.startswith("f5:")
                            or self.job["voice"].startswith("v3:")
                            != voice.startswith("v3:")
                        )
                    )
                )
            ):
                self.process.stdin.close()
                self.process.wait(timeout=40)
                self.process = None
            env.pop("PYTHONPATH", None)
            request = dict(
                topic=topic, voice=voice, seconds=seconds, review=review, fresh=fresh, options=options, script=script,
                writer="openai" if api else "codex" if codex else "ollama", hermes=hermes,
                model=api[1] if api else "",  # the key and the address are never written
                created_at=time.time(), pid=None,
            )
            env["MPT_VN_CLAIM"] = "1"
            runs.pending(JOBS, ident).touch(exist_ok=False)
            runs.write_request(JOBS, ident, request)
            env["MPT_VN_REPORT"] = str(log.with_suffix(".qc.json"))
            log.touch()
            if self.process and self.process.poll() is None:
                try:
                    self.process.stdin.write(
                        (json.dumps([cmd[6:], env["MPT_VN_REPORT"]]) + "\n").encode(
                            "ascii"
                        )
                    )
                    self.process.stdin.flush()
                except (BrokenPipeError, OSError):
                    self.process = None
            fake = fake_jobs_script()
            if fake is not None:  # E2E switch only: the outermost worker module is replaced by the fake script
                cmd[4:6] = [str(fake)]
            if not self.process or self.process.poll() is not None:
                with (JOBS / "worker.log").open("ab") as stream:
                    self.process = subprocess.Popen(
                        cmd,
                        cwd=ROOT,
                        env=env,
                        stdin=subprocess.PIPE,
                        stdout=stream,
                        stderr=subprocess.STDOUT,
                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                        start_new_session=os.name != "nt",  # one group, so a stop reaches the children too
                    )
            runs.write_request(JOBS, ident, {**request, "pid": self.process.pid})
            self.job = dict(
                topic=topic,
                review=review,
                api=bool(api),
                hermes=hermes,
                codex=codex,
                fresh=fresh,
                voice=voice,
                seconds=seconds,
                path=path,
                log=log,
                done=log.with_suffix(".done.json"),
            )
            return True

    def reap(self):
        """Collect a worker that ended, so that it does not look alive as a zombie."""
        process = self.process
        return process.poll() if process else None


_SHARED = None
_SHARED_LOCK = threading.Lock()


def shared_queue() -> "Queue":
    """The one queue of this process, for the Studio API. Use it instead of building a Queue."""
    global _SHARED
    with _SHARED_LOCK:
        if _SHARED is None:
            _SHARED = Queue()
        return _SHARED


def reap_shared():
    """``reap`` for the shared queue, without creating it."""
    if _SHARED is not None:
        _SHARED.reap()
