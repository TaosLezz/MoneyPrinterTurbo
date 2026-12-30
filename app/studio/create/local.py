"""Studio Việt: the local B-roll video, started through the engine's shared GPU queue.

The engine itself is ``vn.jobs`` run by the queue (``Queue.start`` in ``vn/queue.py``, moved there
from ``webui/features/vietnamese.py``). This module only checks the request, keeps the idempotency
record and reads the run's files. The writer key goes to the queue, which puts it in the child's
environment; it is never written to a file here.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import socket
import threading
import time
from pathlib import Path
from typing import Any

from vn import runs

from app.studio.create import report as report_mod
from app.studio.create.models import (
    CheckIn,
    CheckOut,
    LineProblem,
    LocalOptions,
    Readiness,
    RunReport,
    RunStart,
    StartIn,
    SecondsRange,
    StyleOption,
    SuggestionsOut,
    Suggestion,
    WriterOption,
)
from app.studio.errors import StudioError, busy, not_found, unavailable
from app.studio.redact import redact

LINE_LIMIT = 320  # vn.local_options.manual_story enforces the same limit
PER_LINE_SECONDS = 5
MUSIC_DEFAULT = 21
RUN_ID_RE = re.compile(r"\d{8}-\d{6}-(?:[0-9a-f]{6}|[0-9a-f]{8})")  # 8: a run that waited for its turn
CLIP_KEY_RE = re.compile(r"[a-f0-9]{64}")
OLLAMA_PORT = 11434

CONSENT_API = (
    "Tôi đồng ý gửi nội dung đến Base URL đã chọn và chấp nhận phí API nếu có "
    "(tối đa 3 yêu cầu mỗi video)."
)
CONSENT_CODEX = "Dùng tài khoản Codex CLI để viết, rà và sửa lời. Gửi chủ đề, tên cảnh và lời kể, có thể tốn hạn mức."
HERMES_HELP = (
    "Hermes dùng Qwen 3.5 trên Ollama local để lập đề cương cho kịch bản tự động. "
    "Đề cương được gửi cho nguồn viết đã chọn. Chờ GPU rảnh tối đa 30 phút mỗi lần."
)
REVIEW_HELP = (
    "Review phim dùng nhịp B, rà mâu thuẫn trước khi đọc và chọn các lượt đọc ăn khớp với nhau. "
    "Video 30 giây dùng 110–130 tiếng."
)

_IDEM_LOCK = threading.Lock()


# --- the engine's files and queue ------------------------------------------------------

def _engine_paths():
    """The Studio Việt folders. Absent when this machine has no local Vietnamese engine."""
    try:
        from vn.paths import HOME, WORK
    except Exception as exc:  # noqa: BLE001 - a missing optional engine must not break the API
        raise unavailable("local_engine_missing", "Chưa tìm thấy thư mục Studio Việt trên máy này.",
                          "Mở Cài đặt › Studio để chọn thư mục làm việc.") from exc
    return HOME, WORK


def _shared_queue():
    """The one GPU queue shared with the Streamlit page. Imported here, never at module import."""
    try:
        from vn.queue import shared_queue  # agent 04 moves the queue into vn/queue.py
    except ImportError as exc:
        raise unavailable("local_queue_missing", "Hàng đợi dựng video chưa sẵn sàng trên máy này.",
                          "Cập nhật ứng dụng rồi khởi động lại.") from exc
    return shared_queue()


def _jobs_dir() -> Path:
    _, work = _engine_paths()
    return work / "web_jobs"


def _output_dir() -> Path:
    home, _ = _engine_paths()
    return home / "outputs"


def _stage_table() -> dict[str, tuple[int, str]]:
    try:
        from vn.queue import STAGES  # type: ignore[attr-defined]
    except Exception:  # noqa: BLE001 - the table is a nicety; the raw stage key still shows
        return {}
    return dict(STAGES)


def _stage_label(state: str, step: str) -> str:
    from app.studio.heavy import HEAVY_WAIT_REASON

    if state == "failed":
        from app.studio.engines.vietnamese import FAILED_MESSAGE

        return FAILED_MESSAGE
    if state == "queued":
        return HEAVY_WAIT_REASON
    stages = _stage_table()
    return stages[step][1] if step in stages else ""


def _voices_ready() -> Readiness:
    try:
        _, work = _engine_paths()
    except StudioError:
        return Readiness(ready=False, reason="Chưa tìm thấy thư mục Studio Việt trên máy này.",
                         hint="Mở Cài đặt › Studio để chọn thư mục làm việc.")
    if not (work / "model" / "voices.json").is_file():
        return Readiness(ready=False, reason="Chưa tìm thấy bộ giọng VieNeu trên máy này.",
                         hint="Mở Cài đặt › Mô hình giọng để chọn thư mục mô hình.")
    return Readiness(ready=True)


def _ollama_ready() -> bool:
    try:
        with socket.create_connection(("127.0.0.1", OLLAMA_PORT), timeout=0.5):
            return True
    except OSError:
        return False


def _writer_options() -> list[WriterOption]:
    ollama = _ollama_ready()
    codex = shutil.which("codex") is not None
    return [
        WriterOption(
            id="ollama", label="Ollama · Qwen 3.5 (trên máy này)", ready=ollama,
            reason="" if ollama else "Ollama chưa chạy trên máy này.",
            hint="" if ollama else "Mở Ollama rồi thử lại, hoặc chọn một nguồn API.",
        ),
        WriterOption(
            id="openai", label="API tương thích ChatGPT", ready=True,
            consent_text=CONSENT_API, needs=["base_url", "model"],
        ),
        WriterOption(
            id="codex", label="Codex CLI", ready=codex,
            reason="" if codex else "Không tìm thấy Codex CLI trên máy này.",
            hint="" if codex else "Cài Codex CLI và đăng nhập, rồi thử lại.",
            consent_text=CONSENT_CODEX,
        ),
    ]


def options() -> LocalOptions:
    writers = _writer_options()
    ollama_ok = next(w for w in writers if w.id == "ollama").ready
    from app.studio import media

    try:
        sample_url = media.ref("vn-outputs", "JuniorAI-01.mp4").url
    except (StudioError, OSError):
        sample_url = None
    return LocalOptions(
        sample_url=sample_url,
        engine=_voices_ready(),
        writers=writers,
        hermes=Readiness(
            ready=ollama_ok,
            reason="" if ollama_ok else "Hermes cần Ollama đang chạy trên máy này.",
            hint="" if ollama_ok else "Mở Ollama rồi thử lại.",
        ),
        styles=[
            StyleOption(id="standard", label="Tiêu chuẩn", help="Kể theo kịch bản và cảnh đã chọn."),
            StyleOption(id="review", label="Review phim", help=REVIEW_HELP),
        ],
        seconds=SecondsRange(min=10, max=60, step=PER_LINE_SECONDS, default=20, per_line=PER_LINE_SECONDS),
        music={"min": 0, "max": 40, "default": MUSIC_DEFAULT},
        clip_modes=["auto", "ordered"],
        line_limit=LINE_LIMIT,
    )


def suggestions() -> SuggestionsOut:
    try:
        from vn.plan import catalog, suggestions as build

        _, texts = catalog(verify=False)
        ideas = build(texts)
    except (OSError, ValueError, ImportError):
        return SuggestionsOut(items=[], message="Chưa đọc được danh mục B-roll local.")
    return SuggestionsOut(items=[Suggestion(topic=k, clip_count=int(v)) for k, v in ideas.items()])


# --- checks ----------------------------------------------------------------------------

def _normalise_lines(script: str) -> list[str]:
    # Same normalisation as vn.local_options.manual_story.
    return [" ".join(s.split()) for s in script.splitlines() if s.strip()]


def check_script(script: str | None, seconds: int) -> tuple[list[LineProblem], list[str], int]:
    """Per-line result, global problems, and the number of lines the length needs."""
    expected = seconds // PER_LINE_SECONDS
    if seconds % PER_LINE_SECONDS:
        return [], ["Chọn thời lượng theo từng bước 5 giây."], expected
    if script is None:
        return [], [], expected
    lines = _normalise_lines(script)
    problems: list[str] = []
    rows = []
    for number, text in enumerate(lines, 1):
        too_long = len(text) > LINE_LIMIT
        rows.append(LineProblem(
            number=number, chars=len(text), ok=not too_long,
            problem=f"Dòng {number} dài {len(text)} ký tự. Tối đa {LINE_LIMIT} ký tự." if too_long else "",
        ))
    if not lines:
        problems.append(f"Cần {expected} dòng lời đọc, mỗi dòng cho một cảnh. Hiện chưa có dòng nào.")
    elif len(lines) != expected:
        problems.append(f"Cần {expected} dòng lời đọc, mỗi dòng cho một cảnh. Hiện có {len(lines)} dòng.")
    return rows, problems, expected


def _check_clips(clips: list[str], clip_mode: str, expected: int) -> tuple[list[str], bool]:
    if clip_mode != "ordered":
        return [], False
    problems: list[str] = []
    if len(clips) != expected:
        problems.append(f"Chọn đúng {expected} cảnh B-roll theo thứ tự phát. Hiện đã chọn {len(clips)}.")
    for index, key in enumerate(clips, 1):
        if not CLIP_KEY_RE.fullmatch(key or ""):
            problems.append(f"Cảnh {index} có mã không hợp lệ. Hãy chọn lại B-roll.")
    if problems:
        return problems, False
    library = getattr(_shared_queue(), "library", None)
    if library is None:
        return [], False  # the library indexer is not running here; the engine checks at start
    from vn.local_options import selected_clips

    try:
        selected_clips(clips, library.store)
    except ValueError as exc:
        return [str(exc)], True
    return [], True


def check(body: CheckIn) -> CheckOut:
    lines, problems, expected = check_script(body.script, body.seconds)
    clip_problems, checked = _check_clips(body.clips, body.clip_mode, expected)
    all_problems = problems + clip_problems
    ok = not all_problems and all(line.ok for line in lines)
    return CheckOut(ok=ok, expected_lines=expected, lines=lines, problems=all_problems,
                    clips_checked_against_library=checked)


# --- start -----------------------------------------------------------------------------

def _fingerprint(body: StartIn) -> str:
    # The writer key and the idempotency key are left out: they are never stored, not even hashed.
    payload = body.model_dump(mode="json", exclude={"api_key", "idempotency_key"})
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def _idem_path() -> Path:
    from app.paths import storage_root

    return storage_root() / "studio" / "create" / "local_runs.json"


def _idem_load() -> dict[str, Any]:
    path = _idem_path()
    if not path.is_file():
        return {}
    try:
        return json.loads(path.read_text("utf-8"))
    except (OSError, ValueError):
        return {}


def _idem_save(data: dict[str, Any]) -> None:
    path = _idem_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f"{path.name}.{time.time_ns()}.tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    temp.replace(path)


def _start_error(message: str, hint: str = "") -> StudioError:
    return StudioError(422, "invalid_request", message, hint)


def start(body: StartIn) -> RunStart:
    topic = " ".join(body.topic.split())
    if not topic:
        raise _start_error("Hãy nhập chủ đề trước khi tạo video.")
    rows, problems, expected = check_script(body.script, body.seconds)
    if problems or any(not row.ok for row in rows):
        first = problems[0] if problems else next(r.problem for r in rows if not r.ok)
        raise _start_error(first, "Sửa lời đọc theo từng dòng rồi thử lại.")
    clips = list(body.clips) if body.clip_mode == "ordered" else []
    if body.clip_mode == "ordered" and not clips:
        raise _start_error("Chọn B-roll từ thư viện trước khi xuất.")
    from vn.local_options import validate

    options_dict = dict(music=body.music, captions=body.captions, dissolve=body.dissolve, clips=clips)
    try:
        options_dict = validate(options_dict, body.seconds)
    except ValueError as exc:
        raise _start_error(str(exc)) from exc

    api = None
    codex = False
    hermes = False
    if body.script is None:
        if body.writer == "openai":
            if not body.base_url.strip() or not body.model.strip() or not body.consents.api:
                raise _start_error("Điền model và xác nhận sử dụng API cho video này.")
            from vn import writer as vn_writer

            try:
                vn_writer.endpoint(body.base_url.strip())
            except ValueError as exc:
                raise _start_error(str(exc)) from exc
            api = (body.base_url.strip(), body.model.strip(), body.api_key.get_secret_value() if body.api_key else "")
        elif body.writer == "codex":
            if not body.consents.codex:
                raise _start_error("Xác nhận sử dụng Codex CLI trước khi tạo.")
            codex = True
        hermes = body.hermes
    # With an own script no writer is called, so no writer consent is needed (old page behaviour).

    fingerprint = _fingerprint(body)
    with _IDEM_LOCK:
        records = _idem_load()
        seen = records.get(body.idempotency_key)
        if seen:
            if seen.get("fingerprint") != fingerprint:
                raise StudioError(409, "idempotency_conflict", "Mã yêu cầu này đã dùng cho một video khác.",
                                  "Tạo lại yêu cầu với mã mới.")
            return RunStart(run_id=seen["run_id"], state=_state_of(seen["run_id"]), topic=seen["topic"],
                            voice=seen["voice"], seconds=seen["seconds"],
                            report_url=_report_url(seen["run_id"]), replayed=True)
        queue = _shared_queue()
        if queue.busy():
            raise busy()
        from app.studio import background, heavy

        run_id = background.new_run_id()
        try:
            state, run_id = heavy.start_vietnamese(queue, run_id, dict(
                topic=topic, voice=body.voice, seconds=body.seconds,
                review=body.style == "review", fresh=body.fresh, api=api, options=options_dict,
                script=body.script or "", codex=codex, hermes=hermes,
            ), token=api[2] if api else "")
        except OSError as exc:
            raise StudioError(500, "start_failed", "Không bắt đầu được video. Thử lại sau.",
                              "Kiểm tra thư mục làm việc trong Cài đặt.") from exc
        if state == "busy":
            raise busy()
        records[body.idempotency_key] = dict(
            fingerprint=fingerprint, run_id=run_id, topic=topic, voice=body.voice,
            seconds=body.seconds, review=body.style == "review", created_at=time.time(),
        )
        _idem_save(records)
    return RunStart(run_id=run_id, state=state, topic=topic, voice=body.voice,
                    seconds=body.seconds, report_url=_report_url(run_id))


def _report_url(run_id: str) -> str:
    return f"/api/v1/studio/local/runs/{run_id}/report"


def _state_of(run_id: str) -> str:
    from app.studio import heavy
    from app.studio.engines.vietnamese import checked_state

    state = checked_state(_jobs_dir(), run_id, _output_dir() / f"Video-{run_id}.mp4")
    if state == "unknown":  # not started: it waits for its turn, or was stopped while it waited
        waiting = heavy.deferred_state(run_id)
        return "running" if waiting == "done" else waiting or "unknown"
    return state


# --- report ----------------------------------------------------------------------------

def report(run_id: str) -> RunReport:
    if not RUN_ID_RE.fullmatch(run_id):
        raise not_found("lượt dựng này")
    jobs = _jobs_dir()
    log = jobs / f"{run_id}.log"
    state = _state_of(run_id)
    if not log.is_file() and state == "unknown":
        raise not_found("lượt dựng này")
    text = log.read_text("utf-8", errors="replace") if log.is_file() else ""
    steps = [line[5:].strip() for line in text.splitlines() if line.startswith("STEP ")]
    step = steps[-1] if steps else ""
    record = next((r for r in _idem_load().values() if r.get("run_id") == run_id), {})
    record = {**record, **runs.read_request(jobs, run_id)}
    started = record.get("created_at")
    elapsed = max(0.0, time.time() - float(started)) if state == "running" and started else None

    hermes_brief = None
    hermes_metrics = None
    hermes_file = jobs / f"{run_id}.hermes.json"
    if hermes_file.is_file():
        try:
            info = json.loads(hermes_file.read_text("utf-8"))
            hermes_brief = str(info.get("brief", ""))
            hermes_metrics = {k: int(v) for k, v in (info.get("metrics") or {}).items() if isinstance(v, int)}
        except (OSError, ValueError, TypeError):
            pass

    video = None
    output = _output_dir() / f"Video-{run_id}.mp4"
    if state == "done" and output.is_file():
        from app.studio import media

        try:
            video = media.ref_path(output)
        except StudioError:
            video = None

    warnings = [line for line in text.splitlines() if line.startswith("Cần nghe lại") and not line.endswith("[]")]
    return RunReport(
        run_id=run_id,
        state=state,  # type: ignore[arg-type]
        step=step,
        stage_label=_stage_label(state, step),
        progress=None,  # the engine measures no percentage
        elapsed=elapsed,
        topic=str(record.get("topic", "")),
        voice=str(record.get("voice", "")),
        seconds=record.get("seconds"),
        review=bool(record.get("review", False)),
        timings=report_mod.parse_timings(text),
        comparison=report_mod.read_comparison(jobs / f"{run_id}.qc.json"),
        hermes_brief=hermes_brief,
        hermes_metrics=hermes_metrics,
        video=video,
        warnings=warnings,
        error_tail=redact(text[-1600:]) if state in ("failed", "interrupted") and text else None,
    )
