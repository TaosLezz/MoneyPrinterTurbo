"""Adapter for the classic video tasks (``app.services.state`` + ``storage/tasks/<id>``)."""

from __future__ import annotations

import os
import shutil
import sys
import threading
import uuid
import time
from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path

from filelock import FileLock
from loguru import logger

from app.models.const import TASK_STATE_COMPLETE, TASK_STATE_FAILED, TASK_STATE_PROCESSING
from app.studio import thumbs
from app.studio.classic import saved_tasks
from app.studio.contracts import Job, JobStage, MediaRef, Problem, Publishing, PublishResult, RemoteId
from app.studio.jobs import Source, make_id, register
from app.studio.media import ref as media_ref
from app.studio.project_details import (
    ProjectExtras, ProjectFinding, ProjectSource, ProjectVoice, as_text, file_version, folder_files, parse_srt, read_json,
)
from app.studio.redact import redact
from webui.features.generation import progress as steps  # Streamlit-free: the old page's own rules


def _task_dir() -> Path:
    from app.utils import utils

    return Path(utils.task_dir())


def _tasks(limit_pages: int = 20) -> list[dict]:
    from app.services import state as sm

    found: list[dict] = []
    for page in range(1, limit_pages + 1):
        rows, _total = sm.state.get_all_tasks(page, 100)
        found.extend(rows)
        if len(rows) < 100:
            break
    return found


def _ref_for(path: str) -> MediaRef | None:
    base = _task_dir()
    try:
        rel = os.path.relpath(path, base)
    except ValueError:
        return None  # another drive on Windows: not one of ours
    if rel.startswith("..") or os.path.isabs(rel):
        return None
    try:
        return media_ref("classic-tasks", rel.replace(os.sep, "/"))
    except Exception:
        return None


# Ids that outside services return while a paid job runs. Stored as top-level task keys.
_REMOTE_ID_KEYS = (
    ("volcengine_seedance_task_id", "Volcengine Seedance"),
    ("ofox_task_id", "Ofox"),
    ("metaso_minimax_task_id", "Metaso MiniMax"),
    ("infistar_task_id", "Infistar"),
    ("muapi_task_id", "MuAPI"),
    ("useapi_job_id", "useapi.net"),
)


def _publishing(task: dict) -> Publishing | None:
    """Automatic publishing state of a finished video, or None when it was never asked for."""
    state = task.get("cross_post_state")
    if state not in ("pending", "processing", "complete", "failed"):
        return None
    results = []
    for index, item in enumerate(task.get("cross_post_results") or []):
        if not isinstance(item, dict):
            continue
        if item.get("status") == "processing":
            status = "processing"
        elif item.get("success"):
            status = "success"
        else:
            status = "failed"
        number = item.get("video_index")
        results.append(
            PublishResult(
                video_index=int(number) if isinstance(number, int) else index + 1,
                status=status,
                error=str(item.get("error") or item.get("message") or "") or None,
                request_id=str(item.get("request_id") or "") or None,
            )
        )
    return Publishing(state=state, error=task.get("cross_post_error") or None, results=results)


def _remote_ids(task: dict) -> list[RemoteId]:
    ids = []
    for key, label in _REMOTE_ID_KEYS:
        value = str(task.get(key) or "").strip()
        if value:
            ids.append(RemoteId(label=label, value=value))
    return ids


# --- plain words for what the engine reports ----------------------------------------------

_STAGE_LABELS = {
    "Generation Step Preparing": ("preparing", "Chuẩn bị"),
    "Generation Step Script": ("script", "Kịch bản"),
    "Generation Step Terms": ("terms", "Từ khóa"),
    "Generation Step Audio": ("audio", "Giọng đọc"),
    "Generation Step Subtitle": ("subtitle", "Phụ đề"),
    "Generation Step Materials": ("materials", "Hình ảnh"),
    "Generation Step Rendering": ("rendering", "Dựng video"),
}
_PHASES = {
    "queued": "Đang chờ đến lượt",
    "preparing": "Đang kiểm tra cài đặt",
    "script": "Đang viết kịch bản",
    "terms": "Đang chọn từ khóa tìm hình",
    "audio": "Đang tạo giọng đọc",
    "subtitle": "Đang tạo phụ đề",
    "materials": "Đang chuẩn bị hình ảnh và video",
    "submitting": "Đang gửi yêu cầu đến dịch vụ",
    "checking": "Đang hỏi dịch vụ về tiến độ",
    "remote_queued": "Đang xếp hàng ở dịch vụ",
    "generating": "Dịch vụ đang tạo hình ảnh và video",
    "generated": "Dịch vụ đã tạo xong, chuẩn bị tải về",
    "downloading": "Đang tải hình ảnh và video",
    "verifying": "Đã tải xong, đang kiểm tra",
    "rendering": "Đang dựng video",
}
_RETRYING = "Tạm mất liên lạc với dịch vụ, đang hỏi lại"

# failed_stage → (what happened, what to do)
_FAILURES = {
    "stopped": ("Đã dừng.", ""),
    "preflight": ("Video chưa bắt đầu vì cài đặt chưa dùng được.", "Kiểm tra dịch vụ và khóa API trong Cài đặt, rồi tạo lại."),
    "script": ("Không viết được kịch bản.", "Kiểm tra mô hình ngôn ngữ trong Cài đặt, hoặc tự dán kịch bản."),
    "terms": ("Không tạo được từ khóa để tìm hình.", "Kiểm tra mô hình ngôn ngữ trong Cài đặt, hoặc tự nhập từ khóa."),
    "audio": ("Không tạo được giọng đọc.", "Kiểm tra kết nối mạng, nghe thử giọng đã chọn hoặc đổi giọng khác."),
    "subtitle": ("Không tạo được phụ đề.", "Tắt phụ đề hoặc đổi cách tạo phụ đề, rồi tạo lại."),
    "materials": ("Không lấy được hình ảnh hoặc video cho nội dung này.", "Đổi từ khóa hoặc nguồn hình ảnh, rồi tạo lại."),
    "video": ("Không dựng được video.", "Xem nhật ký để biết bước bị lỗi, kiểm tra dung lượng ổ đĩa rồi tạo lại."),
    "scheduling": ("Không đưa được video vào hàng chờ.", "Đợi các video khác xong rồi tạo lại."),
    "dequeue": ("Không lấy được video ra khỏi hàng chờ.", "Tạo lại video này."),
    "worker": ("Tiến trình dựng video đã dừng giữa chừng.", "Khởi động lại ứng dụng rồi tạo lại."),
}
_UNKNOWN_FAILURE = ("Video dừng vì một lỗi bất ngờ.", "Xem nhật ký để biết lý do, rồi tạo lại.")
_CHARGE_CHANGED = ("Cài đặt của dịch vụ trả phí đã thay đổi sau khi bạn xác nhận chi phí.",
                   "Xem lại chi phí và xác nhận lại khi tạo video.")
_PAID_TWICE = ("Dịch vụ có thể vẫn giữ việc đã gửi. Hãy tìm mã việc trên trang của dịch vụ trước khi tạo lại, "
               "để không trả tiền hai lần.")

# error_key of the two services that name their errors → (what happened, what to do)
_KEYED_FAILURES = {
    "aigei.key_required": ("Chưa có khóa API của Aigei.", "Thêm khóa API trong Cài đặt, mục nguồn hình ảnh."),
    "aigei.charge_changed": _CHARGE_CHANGED,
    "aigei.invalid_key": ("Aigei không nhận khóa API này.", "Kiểm tra khóa API trong Cài đặt."),
    "aigei.blocked": ("Aigei đang giới hạn tài khoản này.", "Kiểm tra tài khoản trên aigei.com."),
    "aigei.rate_limit": ("Aigei đang nhận quá nhiều yêu cầu.", "Đợi vài phút rồi tạo lại."),
    "aigei.quota": ("Đã hết lượt tìm kiếm trên Aigei.", "Đợi lượt mới hoặc đổi nguồn hình ảnh."),
    "aigei.balance": ("Tài khoản Aigei không đủ xu.", "Nạp thêm xu hoặc đổi nguồn hình ảnh."),
    "aigei.search_failed": ("Không tìm được video trên Aigei.", "Kiểm tra kết nối mạng rồi tạo lại."),
    "aigei.no_matches": ("Aigei không có video phù hợp.", "Đổi từ khóa hoặc cài đặt video."),
    "aigei.aspect_mismatch": ("Video tải từ Aigei sai chiều khung hình.", "Đổi từ khóa hoặc khung hình. Ứng dụng đã dừng tải thêm."),
    "aigei.sideways_content": ("Video tải từ Aigei bị xoay ngang.", "Đổi từ khóa. Ứng dụng đã dừng tải thêm."),
    "aigei.link_failed": ("Chưa xác nhận được lượt tải từ Aigei.", "Xem lịch sử tải trên Aigei trước khi tạo lại, để không trả tiền hai lần."),
    "aigei.file_failed": ("Không lưu được video tải từ Aigei.", "Xem lịch sử tải trên Aigei trước khi tạo lại, để không trả tiền hai lần."),
}

_MUSIC_WARNINGS = {
    "sonilo_bgm_failed": "Sonilo",
    "elevenlabs_bgm_failed": "ElevenLabs",
    "useapi_bgm_failed": "useapi.net",
}


@lru_cache(maxsize=1)
def _vietnamese() -> dict:
    from app.studio.settings.labels import _table

    return _table("vi")


@lru_cache(maxsize=1)
def _provider_names() -> dict[str, str]:
    from app.providers.material.registry import material_provider_labels

    return material_provider_labels(lambda key: _vietnamese().get(key))


def _provider_name(provider: object) -> str:
    from app.models.llm_provider import get_llm_provider
    from app.providers.tts.registry import TTS_PROVIDER_LABELS

    text = str(provider or "")
    writer = get_llm_provider(text)
    return _provider_names().get(text) or TTS_PROVIDER_LABELS.get(text) or (writer.default_label if writer else "")


def _stage_rows(task: dict, state_code: int) -> list[JobStage]:
    rows = []
    for name, status in steps.generation_steps(task, state_code):
        key, label = _STAGE_LABELS[name]
        rows.append(JobStage(key=key, label=label, state="running" if status == "active" else status))
    return rows


def _stage_text(activity: dict) -> str:
    """What happens now. While waiting: why it waits."""
    if activity.get("retrying"):
        return _RETRYING
    phase = activity.get("phase")
    if phase == "queued" and activity.get("wait_reason"):
        return redact(str(activity["wait_reason"]))
    return _PHASES.get(phase, "") if isinstance(phase, str) else ""


def _keyed_failure(task: dict) -> tuple[str, str] | None:
    key = task.get("error_key")
    if not isinstance(key, str):
        return None
    if key in _KEYED_FAILURES:
        return _KEYED_FAILURES[key]
    text = _vietnamese().get(key) if key.startswith("codex.") else None
    if not text:
        return None
    params = task.get("error_params")
    try:
        text = text.format(**(params if isinstance(params, dict) else {}))
    except (KeyError, IndexError, ValueError):
        return None
    return redact(text), "Kiểm tra kết nối ChatGPT và mô hình tạo ảnh trong Cài đặt."


def _problem(task: dict, has_remote: bool) -> Problem:
    stage = str(task.get("failed_stage") or "")
    found = _keyed_failure(task)
    if found is None and stage == "preflight" and "settings changed" in str(task.get("error") or ""):
        found = _CHARGE_CHANGED
    message, hint = found or _FAILURES.get(stage, _UNKNOWN_FAILURE)
    return Problem(code=redact(stage) or "failed", message=message, hint=f"{_PAID_TWICE} {hint}" if has_remote else hint)


def _warning_texts(task: dict) -> list[str]:
    """Compromises the engine made, in plain words. An unknown one is kept as the engine wrote it."""
    texts = []
    for warning in task.get("warnings") or []:
        code = warning.get("code") if isinstance(warning, dict) else None
        if code == "batch_materials_reused":
            texts.append(f"Video {warning.get('video_index', '')} dùng lại {warning.get('count', 0)} cảnh của các video "
                         "trước vì không đủ hình ảnh mới.")
        elif code in _MUSIC_WARNINGS:
            texts.append(f"Video {warning.get('video_index', '')} không có nhạc nền vì {_MUSIC_WARNINGS[code]} "
                         "không tạo được nhạc.")
        else:
            texts.append(redact(str(code or warning)))
    return texts


@lru_cache(maxsize=512)
def _saved_parameters(path: Path, modified_ns: int) -> dict:
    # The queue polls the full list. Cache only display fields, never the script or other settings.
    saved = read_json(path)
    if not isinstance(saved, dict) or not isinstance(saved.get("params"), dict):
        return {}
    params = saved["params"]
    return {key: params[key] for key in (
        "video_source", "video_aspect", "video_count", "video_clip_duration", "video_clip_speed",
        "voice_mode", "voice_name", "voice_rate", "subtitle_enabled", "llm_provider",
    ) if key in params} | {"custom_audio_file": bool(params.get("custom_audio_file"))}


def _facts(task: dict, activity: dict, state: str) -> dict[str, str]:
    from app.models.llm_provider import get_llm_provider
    from app.providers.tts.registry import DEFAULT_TTS_PROVIDER_ID, TTS_PROVIDER_LABELS, qualified_provider_id
    from app.providers.tts.voices import is_azure_v2_voice

    local = str(task.get("task_id") or "")
    if "video_clip_duration" not in task and local and Path(local).name == local and local != "..":
        path = _task_dir() / local / "script.json"
        try:
            task = {**_saved_parameters(path, path.stat().st_mtime_ns), **task}
        except OSError:
            pass
    facts = {}
    if task.get("video_subject") and task.get("title") and task["title"] != task["video_subject"]:
        facts["Chủ đề"] = redact(str(task["video_subject"]))[:200]
    writer = get_llm_provider(str(task.get("llm_provider") or ""))
    if writer:
        facts["Dịch vụ viết đã chọn"] = writer.default_label
    source = _provider_names().get(str(task.get("video_source")))
    if source:
        facts["Nguồn hình ảnh"] = source
    aspect = task.get("video_aspect")
    if aspect in ("9:16", "16:9", "1:1"):
        facts["Khung hình"] = aspect
    for field, label, unit in (
        ("video_count", "Số video", ""),
        ("video_clip_duration", "Mỗi đoạn", " s"),
        ("video_clip_speed", "Tốc độ video", "×"),
    ):
        value = task.get(field)
        if type(value) in (int, float) and value > 0:
            facts[label] = f"{value:g}{unit}"
    voice = as_text(task.get("voice_name"))
    if task.get("voice_mode") == "none":
        facts["Lời đọc"] = "Không dùng"
    elif task.get("voice_mode") == "upload" or task.get("custom_audio_file"):
        facts["Lời đọc"] = "Tệp tải lên"
    elif voice in ("no-voice", "none"):
        facts["Lời đọc"] = "Không dùng"
    elif voice:
        provider = qualified_provider_id(voice)
        if ":" not in voice:
            provider = "azure-tts-v2" if is_azure_v2_voice(voice) else DEFAULT_TTS_PROVIDER_ID
        if provider in TTS_PROVIDER_LABELS:
            facts["Dịch vụ đọc"] = TTS_PROVIDER_LABELS[provider]
        rate = task.get("voice_rate")
        if type(rate) in (int, float) and rate > 0:
            facts["Tốc độ đọc"] = f"{rate:g}×"
    if isinstance(task.get("subtitle_enabled"), bool):
        facts["Phụ đề"] = "Bật" if task["subtitle_enabled"] else "Tắt"
    if active := _provider_name(activity.get("provider")):
        facts["Dịch vụ"] = active
    if state == "running":
        age = steps.last_successful_check_age(activity, time.time())
        if age is not None:
            facts["Dịch vụ trả lời lần cuối"] = f"{age} giây trước"
        if activity.get("phase") == "downloading" and activity.get("downloaded_bytes"):
            facts["Đã tải"] = f"{activity['downloaded_bytes'] / (1024 * 1024):.1f} MB"
    if state == "failed" and task.get("error"):
        facts["Chi tiết kỹ thuật"] = redact(str(task["error"]))[:300]
    return facts


# --- a run in the Studio server --------------------------------------------------------------

def _set_wait_reason(task_id: str, reason: str | None) -> None:
    from app.services import state as sm

    try:
        activity = dict(steps.activity_of(sm.state.get_task(task_id) or {}))
        if activity.get("wait_reason") == reason:
            return
        activity.pop("wait_reason", None)
        if reason:
            activity["wait_reason"] = reason
        sm.state.patch_task(task_id, generation_activity=activity)
    except Exception as exc:  # only the text on screen: a state outage must not fail the video
        logger.warning(f"could not store why a video waits: {type(exc).__name__}")


@contextmanager
def studio_run(task_id: str) -> Iterator[None]:
    """Around one classic run: wait for the heavy slot, hold it, then show the finished folder."""
    from app.services import generation_progress, task as tm
    from app.studio import heavy

    def waiting(reason: str) -> None:
        if generation_progress.stop_requested(task_id):
            raise generation_progress.TaskStopped()
        _set_wait_reason(task_id, reason)

    # The slot probes every classic task lock, including ours.
    with heavy.turn(on_wait=waiting), tm.task_directory_lock(task_id):
        _set_wait_reason(task_id, None)
        yield
    open_finished_folder(task_id)


# One liveness lock per server, separate from render locks. It covers tasks
# still in the in-memory queue and cannot be mistaken for a reused process id.
_owner_lock = threading.Lock()
_owner: FileLock | None = None


def _writer_at_submission() -> str:
    from app.config import config
    from app.models.llm_provider import DEFAULT_LLM_PROVIDER_ID, get_llm_provider

    provider = get_llm_provider(str(config.app.get("llm_provider", DEFAULT_LLM_PROVIDER_ID)))
    return provider.provider_id if provider else ""


def submission_metadata(params) -> dict:
    from app.studio.background import jobs_root

    global _owner
    with _owner_lock:
        if _owner is None:
            path = jobs_root() / f"{uuid.uuid4().hex}.alive"
            path.parent.mkdir(parents=True, exist_ok=True)
            lock = FileLock(str(path), thread_local=False)
            lock.acquire(timeout=0)
            _owner = lock
        return {
            "studio_generation_owner": Path(_owner.lock_file).stem,
            "video_source": params.video_source,
            "video_aspect": params.video_aspect.value,
            "video_count": params.video_count,
            "video_clip_duration": params.video_clip_duration,
            "video_clip_speed": params.video_clip_speed,
            "voice_mode": getattr(params, "voice_mode", "tts"),
            "voice_name": params.voice_name,
            "voice_rate": params.voice_rate,
            "subtitle_enabled": params.subtitle_enabled,
            "llm_provider": _writer_at_submission(),
        }


def _owner_alive(owner: str, task_id: str) -> bool:
    from app.services import webui_task
    from app.studio import heavy
    from app.studio.background import jobs_root

    if _owner and owner == Path(_owner.lock_file).stem:
        return webui_task.is_generation_active(task_id)
    if not isinstance(owner, str) or len(owner) != 32 or not owner.isalnum():
        return False
    path = jobs_root() / f"{owner}.alive"
    return path.is_file() and heavy._held(path)


def install_run_guard() -> None:
    """Installed on the first Studio submission. The old Streamlit process never calls it."""
    from app.services import webui_task

    webui_task.run_guard = studio_run


def _under_test() -> bool:
    return "pytest" in sys.modules or "PYTEST_CURRENT_TEST" in os.environ


def _local_desktop() -> bool:
    from app.studio.local_desktop import local_desktop

    return not _under_test() and local_desktop()


def open_finished_folder(task_id: str) -> bool:
    """Open the folder of a finished video when the setting asks for it, as the old page did.

    ``studio_run`` calls it, and that wraps each task exactly once.
    """
    from app.config import config
    from app.services import state as sm
    from app.studio import projects

    if not _local_desktop() or not config.ui.get("open_task_folder_on_completion", True):
        return False
    try:
        task = sm.state.get_task(task_id) or {}
        if task.get("state") != TASK_STATE_COMPLETE or not task.get("videos"):
            return False
        if task.get("folder_open_requested") or not sm.state.patch_task(task_id, folder_open_requested=True):
            return False
        projects.reveal(make_id(ClassicSource.engine, task_id))
        return True
    except Exception as exc:  # the video is done: a file manager that does not open must not change that
        logger.warning(f"could not open the folder of a finished video: {type(exc).__name__}")
        return False


class ClassicSource(Source):
    makes_video = True
    engine = "classic"
    label = "Video tự động"
    can_cancel = True
    can_delete = True

    def __init__(self) -> None:
        self._kept: dict[tuple[str, int], Job] = {}

    def _job(self, task: dict) -> Job:
        from app.services import task as tm
        from app.services import generation_progress, webui_task

        state_code = int(task.get("state") or 0)
        task_id = str(task.get("task_id", ""))
        owner = task.get("studio_generation_owner")
        busy = tm.is_task_busy(task)
        activity = dict(steps.activity_of(task))
        # Nothing has begun yet: in the queue, or accepted by the REST route and not started.
        waiting = activity.get("phase") == "queued" or not (
            activity or task.get("generation_started_at") or task.get("progress"))
        if state_code == TASK_STATE_COMPLETE:
            state = "done"
        elif task.get("unfinished"):  # only its folder is left, without a finished video
            state = "interrupted"
        elif state_code == TASK_STATE_FAILED:
            state = "cancelled" if task.get("failed_stage") == "stopped" else "failed"
        elif state_code == TASK_STATE_PROCESSING and owner and not _owner_alive(owner, task_id):
            state = "interrupted"
        elif busy or state_code == TASK_STATE_PROCESSING:
            state = "queued" if waiting else "running"
        else:
            state = "queued"
        active = state in ("queued", "running")
        stopping = active and generation_progress.stop_requested(task_id)
        progress = None
        if state in ("running", "done") and task.get("progress") is not None:
            progress = steps.reported_progress(task) / 100
        outputs = []
        if state in ("done", "failed", "cancelled"):  # a failed batch keeps the videos it finished
            # "combined" is the picture track before voice and subtitles: a result only when nothing else is there.
            for key in ("videos", "combined_videos"):
                outputs = outputs or [ref for ref in map(_ref_for, task.get(key) or []) if ref is not None]
            if not outputs and task.get("audio_file"):
                ref = _ref_for(task["audio_file"])
                outputs.extend([ref] if ref else [])
        problem = None
        remote_ids = _remote_ids(task)
        remote = str(activity.get("remote_id") or "")
        if remote and all(item.value != remote for item in remote_ids):
            remote_ids.append(RemoteId(label=_provider_name(activity.get("provider")) or "Mã việc", value=remote))
        if state == "failed":
            # The provider may still hold a paid task: always while it was being asked for one.
            problem = _problem(task, bool(remote or (remote_ids and task.get("failed_stage") == "materials")))
        elif state == "interrupted":
            problem = Problem(code="interrupted", message="Ứng dụng đã dừng trước khi tạo xong video.",
                              hint=_PAID_TWICE if remote_ids else "Kiểm tra cài đặt trước khi tạo lại.")
        started = steps._timestamp(task.get("generation_started_at"))
        finished = steps._timestamp(task.get("generation_finished_at")) if state in ("done", "failed", "cancelled") else None
        end = time.time() if state == "running" else finished
        return Job(
            id=make_id(self.engine, task_id),
            engine=self.engine,
            title=str(task.get("title") or task.get("video_subject") or task_id[:8]).strip()[:200],
            state=state,  # type: ignore[arg-type]
            stage="Đang dừng" if stopping else _stage_text(activity) if active else "",
            stages=_stage_rows(task, TASK_STATE_FAILED if state == "interrupted" else state_code),
            progress=progress,
            created_at=steps._timestamp(task.get("generation_submitted_at")) or _created(task_id),
            started_at=started,
            finished_at=finished,
            elapsed=end - started if started and end and end >= started else None,
            problem=problem,
            facts=_facts(task, activity, state),
            outputs=outputs,
            can_cancel=active and not stopping,
            can_delete=not busy,
            has_log=bool(webui_task.get_task_logs(task_id)),
            publishing=_publishing(task),
            remote_ids=remote_ids,
        )

    def list(self) -> list[Job]:
        tasks = [task for task in _tasks() if task.get("task_id")]
        saved = saved_tasks.scan(_task_dir(), {str(task["task_id"]) for task in tasks})
        # The queue asks every second. A folder that did not change gives the same entry.
        kept = {task["folder_key"]: self._kept.get(task["folder_key"]) or self._job(task)
                for task in saved if task["state"] != TASK_STATE_PROCESSING}
        self._kept = kept
        running = [self._job(task) for task in saved if task["state"] == TASK_STATE_PROCESSING]
        jobs = [*(self._job(task) for task in tasks), *running, *kept.values()]
        return [self._measured(job) for job in jobs]

    def _measured(self, job: Job) -> Job:
        """Length and size of the videos: known facts only, a new video is measured in the background."""
        folder = _task_dir() / job.id.partition(":")[2]
        for video in job.outputs:
            if video.kind == "video" and video.duration is None:
                thumbs.enrich(video, folder / video.name)
        return job.model_copy(deep=True)

    def _task(self, local: str) -> dict | None:
        from app.services import state as sm

        return sm.state.get_task(local) or saved_tasks.one(_task_dir(), local)

    def get(self, local: str) -> Job | None:
        task = self._task(local)
        return self._measured(self._job(task)) if task else None

    def log(self, local: str, lines: int) -> tuple[str, bool] | None:
        """The live log of a run. It is kept in memory only: None after the application restarted."""
        from app.services import webui_task

        records = webui_task.get_task_logs(local)
        if not records:
            return None
        rows = "\n".join(records).splitlines()
        return redact("\n".join(rows[-lines:])), len(rows) > lines

    def folder(self, local: str) -> Path | None:
        path = _task_dir() / local
        return path if path.is_dir() else None

    def details(self, local: str) -> ProjectExtras | None:
        """Script, voice and video source from script.json, timing from the subtitle file, outputs from the task."""
        folder = self.folder(local)
        if folder is None:
            return None
        extras = ProjectExtras()
        saved = read_json(folder / "script.json")
        if isinstance(saved, dict):
            script = saved.get("script")
            extras.script = script.strip() if isinstance(script, str) and script.strip() else None
            params = saved.get("params") if isinstance(saved.get("params"), dict) else {}
            voice = as_text(params.get("voice_name"))
            extras.voices = [ProjectVoice(name=voice)] if voice else None
            source = as_text(params.get("video_source"))
            extras.sources = [ProjectSource(name=source)] if source else None
        subtitles = sorted(folder.glob("*.srt"))
        if subtitles:
            extras.scenes = parse_srt(subtitles[0].read_text("utf-8", "replace"))
        task = self._task(local)
        if task:
            versions = []
            for key, final in (("videos", True), ("combined_videos", False)):
                for path in task.get(key) or []:
                    version = file_version(Path(path), None)
                    if version is not None:
                        version.final = final
                        versions.append(version)
            extras.versions = versions
            extras.findings = [ProjectFinding(level="warning", text=text) for text in _warning_texts(task)] or None
        extras.engine_files = folder_files(folder)
        return extras

    def extra_files(self, local: str) -> list[MediaRef]:
        folder = self.folder(local)
        if folder is None:
            return []
        found = [p for pattern in ("audio.*", "custom-audio*", "subtitle*.srt", "combined-*.mp4")
                 for p in sorted(folder.glob(pattern)) if p.is_file()]
        return [ref for ref in (_ref_for(str(path)) for path in found) if ref is not None]

    def cancel(self, local: str) -> Job:
        from app.services import generation_progress

        job = self.get(local)
        if job is None:
            raise KeyError(local)
        if not job.can_cancel:
            raise PermissionError(local)
        generation_progress.request_stop(local)
        job = self.get(local)
        if job is None or job.state not in ("queued", "running"):
            generation_progress.clear_request(local)
        if job is None:
            raise KeyError(local)
        return job

    def delete(self, local: str) -> None:
        from app.services import state as sm
        from app.services import task as tm

        task = self._task(local)
        if task is None:
            raise KeyError(local)
        if tm.is_task_busy(task) or tm.is_task_directory_held(local):
            raise RuntimeError("the task is still running")
        folder = _task_dir() / local
        if folder.exists():
            shutil.rmtree(folder)
        sm.state.delete_task(local)


def _created(task_id: str) -> float | None:
    folder = _task_dir() / task_id
    try:
        return folder.stat().st_mtime
    except OSError:
        return None


register(ClassicSource())
