"""Staging of a classic run's uploads, with rollback, and the named useapi.net charge signature. Streamlit-free.

The old page staged files in ``webui/features/generation/submission.py`` (Streamlit). The file helpers it uses
(``build_uploaded_file_path``, ``stage_task_audio``) are already Streamlit-free and are imported, not copied.
A run that fails or is interrupted removes only the files it created; the person's uploads stay.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
import uuid
from pathlib import Path
from types import SimpleNamespace

from loguru import logger

from app.models.schema import MaterialInfo, TaskVideoRequest
from app.services import bgm as bgm_service
from app.services import material_upload as material_upload_service
from app.services import useapi_audio_billing
from app.studio import errors
from app.studio.uploads import file_of, load
from app.utils import utils
from webui.features.generation.staging import build_uploaded_file_path, stage_task_audio

UPLOAD_KIND = "upload"  # MaterialInfo.provider for a material that is an upload id
VOICEOVER_EXTENSIONS = frozenset({".wav", ".mp3", ".m4a", ".flac", ".ogg"})
USEAPI_VOICE = "useapi_voice"
USEAPI_MUSIC = "useapi_music"


def _rejected(exc: Exception, name: str) -> errors.StudioError:
    logger.warning(f"classic upload rejected: {type(exc).__name__}")
    if isinstance(exc, (bgm_service.BgmServiceError, material_upload_service.MaterialServiceError, OSError)):
        # The file may be fine: FFmpeg did not run, the check took too long or the disk refused the copy.
        return errors.StudioError(
            500, "upload_not_checked", f"Máy chủ chưa kiểm tra được tệp “{name}”.",
            "Kiểm tra FFmpeg và ổ đĩa còn trống, rồi thử lại.",
        )
    return errors.StudioError(
        422, "upload_rejected", f"Tệp không hợp lệ hoặc không đọc được: “{name}”.", "Chọn file khác rồi thử lại.",
    )


def _digest(path: str, extension: str) -> str:
    sha = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            sha.update(chunk)
    return f"{extension}:{sha.hexdigest()}"


STALE_AFTER_SECONDS = 24 * 3600
MANIFEST_DIR = "classic_staging"


def _manifest_dir() -> Path:
    return Path(utils.storage_dir(MANIFEST_DIR, create=True))


def _allowed_roots() -> tuple[str, ...]:
    """The only folders a sweep may touch: task folders, local materials and the BGM library."""
    return (
        os.path.realpath(utils.task_dir()),
        os.path.realpath(utils.storage_dir("local_videos", create=True)),
        os.path.realpath(bgm_service.uploaded_bgm_dir(create=True)),
    )


class StagedRun:
    """Files created for one run. Leaving the block without ``commit()`` removes them, also on a crash.

    Every file is written into a manifest before the run can rely on it, so a killed process leaves a
    record that ``sweep_stale_runs`` can use later. Nothing else is ever removed.
    """

    def __init__(self, task_id: str) -> None:
        self.task_id = task_id
        self.run_id = uuid.uuid4().hex
        self._entries: list[dict[str, str]] = []  # {"kind": ..., "path": ...}
        self._committed = False

    @property
    def manifest_path(self) -> Path:
        return _manifest_dir() / f"{self.run_id}.json"

    def __enter__(self) -> StagedRun:
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        if not self._committed:
            self.rollback()
        return False

    def track(self, kind: str, path: str) -> None:
        """Record a file this run creates or saves. Call before it is written where possible."""
        self._entries.append({"kind": kind, "path": os.path.realpath(path)})
        self._write_manifest()

    def _write_manifest(self) -> None:
        payload = {"task_id": self.task_id, "created_at": time.time(), "entries": self._entries}
        target = self.manifest_path
        temp = target.with_name(target.name + ".tmp")
        temp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        os.replace(temp, target)

    def commit(self) -> None:
        self._committed = True
        _drop_manifest(self.manifest_path)

    def rollback(self) -> None:
        for entry in reversed(self._entries):
            if entry["kind"] == "task_folder":
                continue
            _remove(entry["path"])
        self._entries.clear()
        try:  # the folder of this run goes too, but only when nothing else is in it
            os.rmdir(utils.task_dir(self.task_id))
        except OSError:
            pass
        _drop_manifest(self.manifest_path)


def _drop_manifest(path: Path) -> None:
    try:
        path.unlink()
    except FileNotFoundError:
        pass
    except OSError as exc:
        logger.warning(f"failed to remove a staging manifest: {exc}")


def sweep_stale_runs(now: float | None = None) -> int:
    """Remove files of runs that were killed before commit or rollback. Returns how many files were removed.

    Only paths listed in a manifest older than one day are removed, and only inside the allowed folders.
    """
    current = time.time() if now is None else now
    roots = _allowed_roots()
    removed = 0
    for manifest in _manifest_dir().glob("*.json"):
        try:
            if current - manifest.stat().st_mtime < STALE_AFTER_SECONDS:
                continue
            payload = json.loads(manifest.read_text(encoding="utf-8"))
            entries = payload.get("entries", [])
        except (OSError, ValueError):
            _drop_manifest(manifest)  # unreadable: nothing can be proven, so nothing is removed
            continue
        for entry in entries:
            path = os.path.realpath(str(entry.get("path", "")))
            if entry.get("kind") == "task_folder" or not any(
                os.path.commonpath([root, path]) == root for root in roots
            ):
                continue
            if os.path.isfile(path):
                _remove(path)
                removed += 1
        _drop_manifest(manifest)
    return removed


def _remove(path: str) -> None:
    try:
        os.unlink(path)
    except FileNotFoundError:
        pass
    except OSError as exc:
        logger.warning(f"failed to remove a staged file during rollback: {exc}")


def _upload_file(upload_id: str, purpose: str):
    """Return (record, path) of an upload made for ``purpose``, or raise a Vietnamese StudioError."""
    try:
        record = load(upload_id)
    except errors.StudioError:
        raise
    except Exception as exc:
        raise errors.StudioError(404, "upload_not_found", "Không tìm thấy tệp đã tải lên.",
                                 "Tải lại tệp rồi thử lại.") from exc
    if record.get("purpose") != purpose:
        raise errors.StudioError(422, "upload_wrong_purpose", "Tệp này không dùng được ở bước này.",
                                 "Tải lại tệp đúng loại.")
    return record, file_of(record)


def stage_uploads(run: StagedRun, task_id: str, params: TaskVideoRequest) -> dict[str, str]:
    """Copy the referenced uploads into this run and point ``params`` at the staged copies.

    Returns content digests (``custom_audio_file``, ``bgm_file``) for the duplicate check, as the old page does.
    ``params`` is changed in place: the caller passes a copy.
    """
    digests: dict[str, str] = {}

    if params.bgm_file and bgm_service.should_use_bgm(params.bgm_type, params.bgm_volume):
        record, path = _upload_file(params.bgm_file, "bgm")
        try:
            with open(path, "rb") as handle:
                saved = bgm_service.save_bgm_upload(record["name"], handle)
        except (bgm_service.BgmUploadError, bgm_service.BgmServiceError, OSError) as exc:
            raise _rejected(exc, record["name"]) from exc
        run.track("bgm", os.path.join(bgm_service.uploaded_bgm_dir(create=False), saved))
        params.bgm_file = saved  # a file name in the BGM library, never a server path
        with open(path, "rb") as handle:
            digests["bgm_file"] = _digest(path, os.path.splitext(record["ext"])[1])
    elif params.bgm_file:
        params.bgm_file = ""  # volume 0: no music is used, nothing is kept

    if params.custom_audio_file:
        record, path = _upload_file(params.custom_audio_file, "voiceover")
        extension = os.path.splitext(record["name"])[1].lower() or record["ext"]
        if extension not in VOICEOVER_EXTENSIONS:
            raise _rejected(ValueError("voiceover extension"), record["name"])
        try:
            with open(path, "rb") as handle:
                bgm_service.validate_bgm_upload(record["name"], handle)
            with open(path, "rb") as handle:
                audio_bytes = handle.read()
            task_dir = utils.task_dir(task_id)
            target = build_uploaded_file_path(
                SimpleNamespace(name=record["name"]), task_dir, VOICEOVER_EXTENSIONS, "custom-audio",
            )
            # The target is registered before the write, so a crash mid-write still removes it.
            run.track("task", target)
            stage_task_audio(target, audio_bytes)
        except (bgm_service.BgmUploadError, bgm_service.BgmServiceError, OSError, ValueError) as exc:
            raise _rejected(exc, record["name"]) from exc
        params.custom_audio_file = target
        digests["custom_audio_file"] = f"{extension}:{hashlib.sha256(audio_bytes).hexdigest()}"

    if params.video_materials:
        staged = []
        for item in params.video_materials:
            upload_id = item.url if isinstance(item, MaterialInfo) else str(item)
            record, path = _upload_file(upload_id, "material")
            try:
                with open(path, "rb") as handle:
                    stored = material_upload_service.save_material_upload(record["name"], handle)
            except (material_upload_service.MaterialUploadError, material_upload_service.MaterialServiceError,
                    OSError) as exc:
                raise _rejected(exc, record["name"]) from exc
            local_path = os.path.join(utils.storage_dir("local_videos", create=True), stored)
            run.track("material", local_path)
            material = MaterialInfo()
            material.provider = "local"
            material.url = local_path
            staged.append(material)
        params.video_materials = staged

    return digests


def useapi_charge(params: TaskVideoRequest) -> str | None:
    """The useapi.net charge signature when the run spends that account's credits, else None.

    The named consents ``useapi_voice`` and ``useapi_music`` are checked by the route, against the signature.
    """
    need_voice = useapi_audio_billing.voice_requires_confirmation(params.voice_name)
    need_music = useapi_audio_billing.uses_music(params) and useapi_audio_billing.music_requires_confirmation()
    if not (need_voice or need_music):
        return None
    return useapi_audio_billing.charge_signature(params)
