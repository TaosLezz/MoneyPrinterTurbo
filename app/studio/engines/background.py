"""Generic adapter for runs made by ``app.studio.background.start``. One source per engine name.

A stage parser turns a log line into ``(stage key, fraction or None)``. It is read only for
unfinished runs, and only lines the engine printed are used. Lists are capped to the newest runs.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from pathlib import Path

from app.studio import background as runner
from app.studio.contracts import Job, MediaRef, Problem
from app.studio.jobs import Source, make_id, register, stage_rows
from app.studio.media import ref as media_ref
from app.studio.redact import redact

Parser = Callable[[str], "tuple[str, float | None] | None"]
Outputs = Callable[[Path], list[str]]  # paths relative to the run folder
MAX_LIST = 300


class BackgroundSource(Source):
    can_cancel = True
    can_retry = True
    can_delete = True

    def __init__(self, engine: str, label: str, parser: Parser | None = None,
                 outputs: Outputs | None = None, makes_video: bool = False):
        self.engine = engine
        self.label = label
        self.makes_video = makes_video
        self.parser = parser
        self.outputs = outputs

    def _base(self) -> Path:
        return runner.engine_dir(self.engine)

    def folder(self, local: str) -> Path | None:
        path = self._base() / local
        return path if path.is_dir() else None

    def _current_stage(self, folder: Path) -> tuple[str | None, float | None]:
        if self.parser is None:
            return None, None
        text, _ = runner.tail(folder, lines=400)
        for line in reversed([x.strip() for x in text.splitlines() if x.strip()]):
            hit = self.parser(line)
            if hit:
                return hit
        return None, None

    def _job(self, folder: Path) -> Job:
        record = runner.read_record(folder)
        state = runner.derive_state(folder, record)
        current, fraction = (None, None)
        if state in ("running", "queued", "failed", "interrupted"):
            current, fraction = self._current_stage(folder)
        started = record.get("started_at")
        finished = record.get("finished_at")
        end = finished or (time.time() if state in ("running", "queued") else started)
        problem = None
        if state in ("failed", "interrupted"):
            problem = Problem(
                code=state,
                message="Việc này dừng giữa chừng." if state == "interrupted" else "Việc này không hoàn thành.",
                hint="Thử chạy lại. Nếu lỗi lặp lại, xem nhật ký.",
            )
        outputs: list[MediaRef] = []
        if self.outputs is not None and state == "done":
            for rel in self.outputs(folder):
                try:
                    outputs.append(media_ref("studio-jobs", f"{self.engine}/{folder.name}/{rel}"))
                except Exception:
                    continue
        stage_text = ""
        if current:
            stage_text = next((str(s.get("label", current)) for s in record.get("stages", [])
                               if s.get("key") == current), current)
        if state == "queued" and record.get("wait_reason"):
            stage_text = str(record["wait_reason"])  # why it has not started yet, in plain words
        return Job(
            id=make_id(self.engine, folder.name),
            engine=self.engine,
            title=str(record.get("title") or self.label),
            state=state,  # type: ignore[arg-type]
            stage=stage_text,
            stages=stage_rows([(s["key"], s["label"]) for s in record.get("stages", [])],
                              current, state),
            progress=fraction if state == "running" else (1.0 if state == "done" else None),
            created_at=record.get("created_at"),
            started_at=started,
            finished_at=finished,
            elapsed=(end - started) if started and end else None,
            problem=problem,
            # Lowercase ASCII names are the app's own notes (fingerprints, keys); a person reads the others.
            facts={str(k): str(v) for k, v in (record.get("facts") or {}).items()
                   if not (str(k).isascii() and str(k).islower())},
            outputs=outputs,
            parent_id=record.get("parent_id"),
            project_id=record.get("project_id"),
            can_cancel=state in ("running", "queued"),
            can_retry=state in ("failed", "cancelled", "interrupted")
            and not (record.get("has_secret") or record.get("has_stdin")),
            can_delete=state not in ("running", "queued"),
            has_log=(folder / "job.log").is_file(),
        )

    def list(self) -> list[Job]:
        base = self._base()
        if not base.is_dir():
            return []
        folders = [f for f in base.iterdir() if f.is_dir() and (f / "job.json").is_file()]
        folders.sort(key=lambda f: f.name, reverse=True)  # run ids sort by time, newest first
        return [self._job(f) for f in folders[:MAX_LIST]]

    def get(self, local: str) -> Job | None:
        folder = self.folder(local)
        return self._job(folder) if folder else None

    def details(self, local: str):
        """Only the files of the run: a generic runner knows nothing about the engine's content."""
        from app.studio.project_details import ProjectExtras, folder_files

        folder = self.folder(local)
        if folder is None:
            return None
        return ProjectExtras(engine_files=folder_files(folder))

    def log(self, local: str, lines: int):
        folder = self.folder(local)
        if folder is None:
            return None
        text, truncated = runner.tail(folder, lines=lines)
        return redact(text), truncated

    def cancel(self, local: str) -> Job:
        folder = self.folder(local)
        if folder is None:
            raise KeyError(local)
        runner.cancel(folder)
        return self._job(folder)

    def retry(self, local: str) -> Job:
        folder = self.folder(local)
        if folder is None:
            raise KeyError(local)
        return self._job(runner.retry(folder))

    def delete(self, local: str) -> None:
        folder = self.folder(local)
        if folder is None:
            raise KeyError(local)
        runner.delete(folder)


def register_background(engine: str, label: str, parser: Parser | None = None,
                        outputs: Outputs | None = None, makes_video: bool = False) -> None:
    """Expose a background engine. Call once per engine at import time.

    ``makes_video=True`` puts its runs in Projects; otherwise they are tool runs.
    """
    register(BackgroundSource(engine, label, parser=parser, outputs=outputs, makes_video=makes_video))
