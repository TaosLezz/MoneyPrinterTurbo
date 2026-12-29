"""Adapter for Creative Engine videos: one folder per video under ``<creative home>/videos``.

A folder counts as a job when it has ``job.json`` (a started process) or ``job.log``.
Stopping ends the whole process group (see ``creative_jobs.stop``). Deleting moves the folder
to the app trash, because the engine has no deletion of its own.
"""

from __future__ import annotations

import shutil
import time
from pathlib import Path

from app.studio.contracts import Job, Problem
from app.studio.engines import creative_jobs as cj
from app.studio.jobs import Source, make_id, register
from app.studio.media import ref as media_ref


def _videos_dir() -> Path:
    from app.studio.media import root_path

    return root_path("creative-videos")


def trash_dir() -> Path:
    from app.studio.background import jobs_root

    return jobs_root().parent / "trash"


def _output(folder: Path) -> Path | None:
    found = sorted(folder.glob("*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True)
    return found[0] if found else None


class CreativeSource(Source):
    makes_video = True
    engine = "creative"
    label = "Creative Engine"
    can_cancel = True
    can_delete = True

    def _job(self, folder: Path) -> Job:
        running = cj.running(folder)
        output = _output(folder)
        created = (folder / "job.json").stat().st_mtime if (folder / "job.json").exists() else None
        _, fraction = cj.stage_key_and_percent(folder)
        if running:
            state = "running"
        elif output is not None:
            state = "done"
        elif (folder / "job.json").exists():
            state = "failed"
        else:
            state = "interrupted"
        outputs = []
        if output is not None:
            try:
                outputs.append(media_ref("creative-videos", f"{folder.name}/{output.name}"))
            except Exception:
                pass
        problem = None
        if state in ("failed", "interrupted"):
            problem = Problem(code=state, message="Video này không hoàn thành.",
                              hint="Mở nhật ký để xem dòng cuối, rồi thử lại.")
        return Job(
            id=make_id(self.engine, folder.name),
            engine=self.engine,
            title=folder.name.replace("-", " "),
            state=state,  # type: ignore[arg-type]
            stage=(cj.progress(folder) if running else ""),
            progress=fraction if running else (1.0 if state == "done" else None),
            created_at=created,
            problem=problem,
            outputs=outputs,
            can_cancel=running,
            can_delete=not running,
            has_log=(folder / "job.log").is_file(),
        )

    def list(self) -> list[Job]:
        base = _videos_dir()
        if not base.is_dir():
            return []
        folders = [f for f in base.iterdir() if f.is_dir()
                   and ((f / "job.json").is_file() or (f / "job.log").is_file())]
        folders.sort(key=lambda f: f.stat().st_mtime, reverse=True)
        return [self._job(f) for f in folders[:300]]

    def folder(self, local: str) -> Path | None:
        path = _videos_dir() / local
        return path if path.is_dir() and "/" not in local else None

    def log(self, local: str, lines: int):
        from app.studio.redact import redact

        folder = self.folder(local)
        if folder is None or not (folder / "job.log").is_file():
            return None
        text = (folder / "job.log").read_text("utf-8", "replace").splitlines()
        return redact("\n".join(text[-lines:])), len(text) > lines

    def cancel(self, local: str) -> Job:
        folder = self.folder(local)
        if folder is None:
            raise KeyError(local)
        cj.stop(folder)
        deadline = time.time() + 10
        while cj.running(folder) and time.time() < deadline:
            time.sleep(0.2)
        return self._job(folder)

    def delete(self, local: str) -> None:
        folder = self.folder(local)
        if folder is None:
            raise KeyError(local)
        if cj.running(folder):
            raise RuntimeError("the video is still being made")
        trash_dir().mkdir(parents=True, exist_ok=True)
        target = trash_dir() / f"{local}-{int(time.time())}"
        shutil.move(str(folder), str(target))


register(CreativeSource())
