"""Connection test for the LLM provider the screen shows.

The test is the one the Streamlit settings page runs (``app.services.llm.test_connection``): one
short request with the stored key, base URL and model. It may be billed by the provider, so the
API refuses to start it without ``confirm_paid``. The screen shows that consent before the click.

A test runs in a background thread and is a job with an id: the screen polls it, can cancel it,
and a test that does not answer in time is reported as ``timeout``. The HTTP request itself
still ends by the engine's own timeout (``LLM_CONNECTION_TEST_TIMEOUT_SECONDS``); a cancelled or
timed-out job only stops being waited for, its late answer is dropped.
"""

import threading
import time
import uuid
from dataclasses import dataclass, field

from loguru import logger

from app.config import config
from app.studio.errors import StudioError
from app.studio.settings.llm_help import explain_error

# The screen waits at most this long; the engine's own request timeout is shorter (30 s).
WAIT_LIMIT_SECONDS = 45.0
# Finished jobs are kept this long so that a reload can still read the answer.
KEEP_SECONDS = 600.0

_lock = threading.Lock()
_jobs: dict[str, "Job"] = {}


@dataclass
class Job:
    id: str
    provider: str
    started_at: float
    state: str = "running"  # running | done | cancelled | timeout
    ok: bool | None = None
    message: str = ""
    explained: dict | None = None
    elapsed: float | None = None
    finished_at: float | None = None
    cancel: threading.Event = field(default_factory=threading.Event)

    def view(self) -> dict:
        now = time.monotonic()
        state = self.state
        if state == "running" and now - self.started_at > WAIT_LIMIT_SECONDS:
            state = "timeout"
        return {
            "id": self.id,
            "provider": self.provider,
            "state": state,
            "ok": self.ok if state == "done" else None,
            "message": self.message if state in ("done", "timeout", "cancelled") else "",
            "explained": self.explained if state == "done" else None,
            "elapsed_seconds": round(self.elapsed, 2) if self.elapsed is not None else None,
        }


def _llm_provider_or_none(provider_id: str):
    from app.models.llm_provider import LLM_PROVIDER_REGISTRY

    return next((p for p in LLM_PROVIDER_REGISTRY if p.provider_id == provider_id), None)


def _known_provider(provider_id: str) -> None:
    from app.models.llm_provider import LLM_PROVIDER_REGISTRY

    if provider_id not in {p.provider_id for p in LLM_PROVIDER_REGISTRY}:
        raise StudioError(422, "unknown_provider", "Nhà cung cấp này không có trong danh sách.",
                          "Chọn nhà cung cấp khác trong danh sách.")


def _check_address(provider_id: str) -> None:
    """The stored key is never sent over plain http to a public host (SECURITY_REVIEW S-2)."""
    from app.studio.settings import address

    p = _llm_provider_or_none(provider_id)
    if p is not None and p.show_base_url:
        saved = config.snapshot_config_with_pending(config.app).get(p.config_key("base_url"), "")
        address.refuse_plain_http_to_public(str(saved or p.effective_default_base_url))


def _test_config(provider_id: str) -> dict:
    return {**config.snapshot_config_with_pending(config.app), "llm_provider": provider_id}


def _run(job: Job) -> None:
    from app.services import llm

    try:
        ok, error, elapsed = llm.test_connection(app_config=_test_config(job.provider))
        message = "" if ok else (error or "Không có phản hồi từ nhà cung cấp.")
    except Exception as exc:  # the engine explains most failures itself; keep the job honest anyway
        logger.warning(f"settings: llm connection test crashed: {type(exc).__name__}")
        ok, message, elapsed = False, "Không kiểm tra được kết nối. Thử lại sau ít phút.", None
    with _lock:
        if job.cancel.is_set() or job.state != "running":
            return
        job.state = "done"
        job.ok = bool(ok)
        job.message = message
        job.explained = None if ok else explain_error(message)
        job.elapsed = elapsed
        job.finished_at = time.monotonic()


def _prune() -> None:
    now = time.monotonic()
    for key in [k for k, j in _jobs.items() if j.finished_at and now - j.finished_at > KEEP_SECONDS]:
        _jobs.pop(key, None)


def start_llm_test(provider_id: str, confirm_paid: bool) -> dict:
    """Start one test for this provider, or return the one already running (double click safe)."""
    if not confirm_paid:
        raise StudioError(422, "confirm_required", "Hãy xác nhận trước khi kiểm tra.",
                          "Đánh dấu ô đồng ý: kiểm tra có thể tính phí của nhà cung cấp.")
    _known_provider(provider_id)
    _check_address(provider_id)
    with _lock:
        _prune()
        for job in _jobs.values():
            if job.provider == provider_id and job.state == "running":
                return job.view()
        job = Job(id=uuid.uuid4().hex, provider=provider_id, started_at=time.monotonic())
        _jobs[job.id] = job
    threading.Thread(target=_run, args=(job,), name="settings-llm-test", daemon=True).start()
    return job.view()


def get_test(job_id: str) -> dict:
    with _lock:
        job = _jobs.get(job_id)
    if job is None:
        raise StudioError(404, "test_not_found", "Lần kiểm tra này không còn lưu.", "Bấm kiểm tra lại.")
    return job.view()


def cancel_test(job_id: str) -> dict:
    with _lock:
        job = _jobs.get(job_id)
        if job is None:
            raise StudioError(404, "test_not_found", "Lần kiểm tra này không còn lưu.", "Bấm kiểm tra lại.")
        if job.state == "running":
            job.cancel.set()
            job.state = "cancelled"
            job.finished_at = time.monotonic()
    return job.view()
