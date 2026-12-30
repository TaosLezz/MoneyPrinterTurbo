"""Topic requests of the Creative Engine as their own queue entries (engine ``creative-request``).

One entry per request folder. Its films are children: the film jobs of the Creative Engine carry
``parent_id`` = this entry. The run that writes and builds the request is the background run
started by ``app.studio.creative.jobs`` with the key ``request:<folder>``; this adapter only reads it
and reuses the same stop and continue paths. Deleting is not offered: the films belong to it.
"""

from __future__ import annotations

import time
from pathlib import Path

from app.studio.contracts import Job, Problem
from app.studio.engines import creative_jobs as cj
from app.studio.jobs import Source, make_id, register, stage_rows

ENGINE = "creative-request"


def _videos_dir() -> Path:
    from app.studio.media import root_path

    return root_path("creative-videos")


def _request_title(folder: Path) -> str:
    from app.creative.contracts import CreativeRequest, load

    try:
        return load(CreativeRequest, folder / "request.json").topic or folder.name
    except (OSError, ValueError):
        return folder.name


class CreativeRequestSource(Source):
    engine = ENGINE
    label = "Viết phim theo chủ đề"
    can_cancel = True
    can_retry = True  # retry = continue: writes what is still missing, same as the topic page
    can_delete = False
    makes_video = False

    def folder(self, local: str) -> Path | None:
        if not local or "/" in local or "\\" in local or local.startswith(".") or "~" in local:
            return None
        path = _videos_dir() / local
        return path if (path / "request.json").is_file() else None

    def _run(self, local: str):
        from app.studio.creative import jobs as creative_run

        return creative_run.latest_for(f"request:{local}")

    def _job(self, local: str) -> Job:
        from app.studio import background
        from app.studio.creative import jobs as creative_run

        folder = self.folder(local)
        if folder is None:
            raise KeyError(local)
        key = f"request:{local}"
        # The run's own state: cancelled stays cancelled (the page's summary maps it to failed).
        run = creative_run.status(key, creative_run.latest_for(key))
        written = any(folder.glob("*/directed.json"))
        if run is None:
            state = "done" if written else "failed"
        else:
            state = "done" if run.state == "finished" else run.state
        run_folder = run.job if run is not None else None
        record = background.read_record(run_folder) if run_folder is not None else {}
        active = state in ("queued", "running")
        stage_key, fraction = (None, None)
        if active and run_folder is not None:
            stage_key, fraction = cj.stage_key_and_percent(run_folder)
        stage_text = cj.progress(run_folder) if active and run_folder is not None else ""
        problem = None
        if state in ("failed", "interrupted", "cancelled"):
            problem = Problem(code=state, message="Viết phim chưa xong.",
                              hint="Bấm Làm tiếp để viết phần còn thiếu, hoặc xem nhật ký.")
        created = float(record.get("created_at") or 0) or (folder / "request.json").stat().st_mtime
        finished = float(record.get("finished_at") or 0) or None
        if run is None and (folder / "result.json").is_file():
            finished = (folder / "result.json").stat().st_mtime
        return Job(
            id=make_id(ENGINE, local),
            engine=ENGINE,
            title=_request_title(folder),
            state=state,  # type: ignore[arg-type]
            stage=stage_text,
            stages=stage_rows(list(cj.STAGES.items()), stage_key, state),
            progress=fraction if active else (1.0 if state == "done" else None),
            created_at=created,
            started_at=float(record.get("started_at") or 0) or None,
            finished_at=finished,
            problem=problem,
            can_cancel=active,
            can_retry=state in ("failed", "cancelled", "interrupted"),
            can_delete=False,
            has_log=run_folder is not None and (run_folder / "job.log").is_file(),
        )

    def list(self) -> list[Job]:
        base = _videos_dir()
        if not base.is_dir():
            return []
        folders = [f for f in base.iterdir() if f.is_dir() and (f / "request.json").is_file()
                   and not f.name.startswith(".")]
        folders.sort(key=lambda f: (f / "request.json").stat().st_mtime, reverse=True)
        return [self._job(f.name) for f in folders[:300]]

    def get(self, local: str) -> Job | None:
        return self._job(local) if self.folder(local) else None

    def log(self, local: str, lines: int):
        from app.studio import background
        from app.studio.redact import redact

        if self.folder(local) is None:
            return None
        run = self._run(local)
        if run is None or not (run / "job.log").is_file():
            return "", False
        text, truncated = background.tail(run, lines)
        return redact(text), truncated

    def cancel(self, local: str) -> Job:
        from app.studio.creative import jobs as creative_run

        if self.folder(local) is None:
            raise KeyError(local)
        creative_run.stop_run(f"request:{local}")
        deadline = time.time() + 10
        while time.time() < deadline and creative_run.active_for(f"request:{local}") is not None:
            time.sleep(0.2)
        return self._job(local)

    def retry(self, local: str) -> Job:
        from app.studio.creative import requests as creative_requests

        if self.folder(local) is None:
            raise KeyError(local)
        creative_requests.continue_request(local)
        return self._job(local)


register(CreativeRequestSource())
