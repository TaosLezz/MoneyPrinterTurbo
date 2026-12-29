"""LoomLoom batch script flow: quote, confirmed run, polling and candidates.

The old panel kept this state in the browser session. Here it lives on the server so that a
paid run survives a reload:

- a quote is kept in memory for 30 minutes and is used by exactly one run (popped on use), so a
  charge can never be made twice from one quote;
- each quote gets its own ``client_request_id`` (``mpt-<uuid>``) sent with the paid execute;
- every run records a digest of the account (base URL and key, hashed, never the key). Polling,
  results and resumes refuse when the key changed, so a run is never shown under another account;
- run records are written to ``loomloom_runs.json``. Stopping the tracking only forgets the local
  record. It does not cancel the remote run, and the UI must say so.
"""

from __future__ import annotations

import json
import threading
import time
import uuid
from dataclasses import asdict
from pathlib import Path
from typing import Any

from app.services import loomloom
from app.studio.create import script_store
from app.studio.create import scripts as script_service
from app.studio.create.models import (
    LoomCandidate,
    LoomCandidateError,
    LoomQuoteIn,
    LoomQuoteOut,
    LoomRunIn,
    LoomRunOut,
)
from app.studio.errors import StudioError, not_found
from app.studio.redact import redact
from webui.features.loomloom import loomloom_account_signature

QUOTE_TTL_SECONDS = 30 * 60
MAX_POLL_FAILURES = 5  # same limit as the old panel
TERMINAL = {"completed", "failed", "cancelled"}
RUN_ID_MAX = 120

_LOCK = threading.Lock()
_QUOTES: dict[str, dict[str, Any]] = {}


def _runs_path() -> Path:
    return script_store.root() / "loomloom_runs.json"


def _load_runs() -> dict[str, dict[str, Any]]:
    path = _runs_path()
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text("utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _save_runs(runs: dict[str, dict[str, Any]]) -> None:
    path = _runs_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f"{path.name}.{uuid.uuid4().hex[:8]}.tmp")
    temp.write_text(json.dumps(runs, ensure_ascii=False, indent=1), encoding="utf-8")
    temp.replace(path)


def _credentials() -> tuple[dict[str, Any], str, str]:
    values = script_service.snapshot()
    token = loomloom.resolve_api_token(values)
    if not token:
        raise StudioError(424, "loomloom_key_missing", "Chưa có khóa API của LoomLoom (Shengsuan Cloud).",
                          "Mở Cài đặt › Kịch bản và nhập khóa API.")
    return values, token, loomloom_account_signature(token, values=values)


def _backend(values: dict[str, Any]) -> loomloom.LoomLoomScriptBackend:
    try:
        return loomloom.LoomLoomScriptBackend(loomloom.LoomLoomSettings.from_mapping(values))
    except loomloom.LoomLoomConfigurationError as exc:
        raise StudioError(424, "loomloom_not_configured", "LoomLoom chưa được cấu hình đủ.",
                          redact(str(exc))[:200]) from exc
    except loomloom.LoomLoomError as exc:
        raise StudioError(424, "loomloom_not_configured", "LoomLoom chưa được cấu hình đủ.",
                          redact(str(exc))[:200]) from exc


def _map(exc: Exception) -> StudioError:
    if isinstance(exc, ValueError):
        return StudioError(422, "invalid_request", redact(str(exc)), "Kiểm tra lại các ô nhập.")
    return StudioError(502, "loomloom_error", "Không gọi được LoomLoom. Thử lại sau.",
                       redact(str(exc))[:200])


def quote(body: LoomQuoteIn) -> LoomQuoteOut:
    values, _token, digest = _credentials()
    backend = _backend(values)
    try:
        batch = backend.prepare_script_batch(
            subject=" ".join(body.subject.split()), candidate_count=body.candidate_count,
            language=body.language, duration_seconds=body.duration_seconds, style=body.style,
        )
        result = backend.quote(batch)
    except (loomloom.LoomLoomError, ValueError) as exc:
        raise _map(exc) from exc
    token = uuid.uuid4().hex
    now = time.time()
    with _LOCK:
        for key in [k for k, v in _QUOTES.items() if v["expires"] < now]:
            _QUOTES.pop(key, None)
        _QUOTES[token] = dict(
            batch=batch, quote=result, digest=digest, client_request_id=f"mpt-{uuid.uuid4()}",
            expires=now + QUOTE_TTL_SECONDS,
        )
    amount = result.estimated_buyer_payable_amount or f"{result.estimated_buyer_payable_t} T"
    return LoomQuoteOut(quote_token=token, task_count=result.task_count, currency=result.currency,
                        amount_text=amount, expires_at=now + QUOTE_TTL_SECONDS)


def run(body: LoomRunIn) -> LoomRunOut:
    with _LOCK:
        pending = _QUOTES.pop(body.quote_token, None)  # one quote, one charge
    if pending is None or pending["expires"] < time.time():
        raise StudioError(409, "quote_unavailable", "Báo giá đã hết hạn hoặc đã được dùng.",
                          "Lấy báo giá mới rồi xác nhận lại.")
    values, _token, digest = _credentials()
    if digest != pending["digest"]:
        raise StudioError(409, "account_changed", "Khóa API đã đổi sau khi lấy báo giá.",
                          "Lấy báo giá mới bằng khóa hiện tại.")
    backend = _backend(values)
    try:
        execution = backend.execute(
            pending["batch"], client_request_id=pending["client_request_id"],
            listing_version_id=pending["quote"].listing_version_id, confirm=True,
        )
    except (loomloom.LoomLoomError, ValueError) as exc:
        raise _map(exc) from exc
    record = {
        "run_id": execution.run_id, "digest": digest, "status": "running",
        "total_tasks": pending["quote"].task_count, "completed_tasks": 0,
        "poll_failures": 0, "retry_after": 0.0, "paused": False, "error": "",
        "candidates": [], "candidate_errors": [], "created_at": time.time(),
    }
    with _LOCK:
        runs = _load_runs()
        runs[execution.run_id] = record
        _save_runs(runs)
    return _out(record, status="running")


def _out(record: dict[str, Any], *, status: str | None = None) -> LoomRunOut:
    return LoomRunOut(
        run_id=record["run_id"],
        status=status or ("paused" if record.get("paused") else record["status"]),  # type: ignore[arg-type]
        total_tasks=record.get("total_tasks"), completed_tasks=record.get("completed_tasks"),
        error=record.get("error", ""),
        retry_after=max(0.0, float(record.get("retry_after", 0.0)) - time.time()) or None,
        poll_failures=int(record.get("poll_failures", 0)),
        candidates=[LoomCandidate(row_index=c["row_index"], script=c["script"], video_terms=c["video_terms"])
                    for c in record.get("candidates", [])],
        candidate_errors=[LoomCandidateError(**e) for e in record.get("candidate_errors", [])],
    )


def status(run_id: str) -> LoomRunOut:
    """Poll one run. Refuses to query the remote side for another account or while paused."""
    if not run_id or len(run_id) > RUN_ID_MAX:
        raise not_found("lượt viết kịch bản này")
    with _LOCK:
        runs = _load_runs()
        record = runs.get(run_id)
        if record is None:
            raise not_found("lượt viết kịch bản này")
        if record["status"] in TERMINAL or record.get("paused"):
            return _out(record)
        try:
            _values, _token, digest = _credentials()
        except StudioError:
            return _out(record, status="account_changed")
        if digest != record["digest"]:
            return _out(record, status="account_changed")
        if float(record.get("retry_after", 0.0)) > time.time():
            return _out(record)
        values = script_service.snapshot()
        backend = _backend(values)
        try:
            remote = backend.get_run(run_id)
            if remote.status == "completed":
                results = backend.get_script_results(run_id)
                record["candidates"] = [asdict(c) for c in results.candidates]
                record["candidate_errors"] = [asdict(e) for e in results.errors]
            state = "cancelled" if remote.status == "canceled" else remote.status
            record["status"] = state if state in TERMINAL else "running"
            record["completed_tasks"] = remote.completed_tasks
            record["total_tasks"] = remote.total_tasks
            if state in ("failed", "cancelled", "canceled"):
                record["error"] = redact(remote.first_error_message or remote.status)
        except loomloom.LoomLoomError as exc:
            retryable = isinstance(exc, loomloom.LoomLoomAPIError) and exc.retryable
            failures = int(record.get("poll_failures", 0)) + 1
            if not retryable or failures >= MAX_POLL_FAILURES:
                # A failed check is not a failed paid run. Keep the id, stop polling, let the person resume.
                record.update(paused=True, poll_failures=0, error=redact(str(exc))[:300])
            else:
                record.update(poll_failures=failures, retry_after=time.time() + min(2 ** failures, 30))
            runs[run_id] = record
            _save_runs(runs)
            return _out(record, status="paused" if record["paused"] else "running")
        record.update(poll_failures=0, retry_after=0.0)
        runs[run_id] = record
        _save_runs(runs)
    return _out(record)


def resume(run_id: str) -> LoomRunOut:
    with _LOCK:
        runs = _load_runs()
        record = runs.get(run_id)
        if record is None:
            raise not_found("lượt viết kịch bản này")
        record.update(paused=False, poll_failures=0, retry_after=0.0, error="")
        _save_runs(runs)
    return status(run_id)


def forget(run_id: str) -> None:
    """Stop tracking here. The remote run is not cancelled by this."""
    with _LOCK:
        runs = _load_runs()
        if runs.pop(run_id, None) is None:
            raise not_found("lượt viết kịch bản này")
        _save_runs(runs)


def reset_for_tests() -> None:
    with _LOCK:
        _QUOTES.clear()
