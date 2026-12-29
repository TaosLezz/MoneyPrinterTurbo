"""Adapter for the classic video tasks (``app.services.state`` + ``storage/tasks/<id>``)."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

from app.models.const import TASK_STATE_COMPLETE, TASK_STATE_FAILED, TASK_STATE_PROCESSING
from app.studio.contracts import Job, MediaRef, Problem, Publishing, PublishResult, RemoteId
from app.studio.jobs import Source, make_id, register
from app.studio.media import ref as media_ref
from app.studio.project_details import (
    ProjectExtras, ProjectSource, ProjectVoice, as_text, file_version, folder_files, parse_srt, read_json,
)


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


class ClassicSource(Source):
    makes_video = True
    engine = "classic"
    label = "Video tự động"
    can_delete = True

    def _job(self, task: dict) -> Job:
        from app.services import task as tm

        state_code = int(task.get("state") or 0)
        busy = tm.is_task_busy(task)
        if state_code == TASK_STATE_COMPLETE:
            state = "done"
        elif state_code == TASK_STATE_FAILED:
            state = "failed"
        elif busy or state_code == TASK_STATE_PROCESSING:
            state = "running" if busy else "interrupted"
        else:
            state = "queued"
        progress = None
        if state == "running":
            progress = min(max(int(task.get("progress") or 0), 0), 100) / 100
        elif state == "done":
            progress = 1.0
        outputs = []
        if state == "done":
            for key in ("combined_videos", "videos"):
                for path in task.get(key) or []:
                    ref = _ref_for(path)
                    if ref is not None:
                        outputs.append(ref)
            if not outputs and task.get("audio_file"):
                ref = _ref_for(task["audio_file"])
                outputs.extend([ref] if ref else [])
        problem = None
        if state in ("failed", "interrupted"):
            problem = Problem(code=state, message="Video này không hoàn thành.",
                              hint="Mở chi tiết để xem lý do, rồi tạo lại.")
        task_id = str(task.get("task_id", ""))
        return Job(
            id=make_id(self.engine, task_id),
            engine=self.engine,
            title=str(task.get("title") or task.get("subject") or task_id[:8]),
            state=state,  # type: ignore[arg-type]
            stage=str(task.get("failed_stage") or ""),
            stages=[],
            progress=progress,
            created_at=_created(task_id),
            problem=problem,
            outputs=outputs,
            can_delete=not busy,
            has_log=False,
            publishing=_publishing(task),
            remote_ids=_remote_ids(task),
        )

    def list(self) -> list[Job]:
        return [self._job(task) for task in _tasks() if task.get("task_id")]

    def get(self, local: str) -> Job | None:
        from app.services import state as sm

        task = sm.state.get_task(local)
        return self._job(task) if task else None

    def folder(self, local: str) -> Path | None:
        path = _task_dir() / local
        return path if path.is_dir() else None

    def details(self, local: str) -> ProjectExtras | None:
        """Script, voice and video source from script.json, timing from the subtitle file, outputs from the task."""
        from app.services import state as sm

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
        task = sm.state.get_task(local)
        if task:
            versions = []
            for key, final in (("combined_videos", True), ("videos", False)):
                for path in task.get(key) or []:
                    version = file_version(Path(path), None)
                    if version is not None:
                        version.final = final
                        versions.append(version)
            extras.versions = versions
        extras.engine_files = folder_files(folder)
        return extras

    def delete(self, local: str) -> None:
        from app.services import state as sm
        from app.services import task as tm

        task = sm.state.get_task(local)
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
