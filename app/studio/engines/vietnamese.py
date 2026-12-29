"""Adapter for the Vietnamese local studio: ``WORK/web_jobs/<id>.log`` and ``<id>.done.json``.

Read-only for now: the Streamlit page still owns starting and stopping. A job is ``running``
only while its log moves; a run without a done file that has been silent for a while is
``interrupted``. Progress is not shown because the log has no measured percentage.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

from app.studio.contracts import Job, Problem
from app.studio.jobs import Source, make_id, register
from app.studio.media import ref as media_ref
from app.studio.project_details import (
    ProjectExtras, ProjectFile, ProjectFinding, ProjectScene, as_text, file_version, read_json,
)

QUIET_SECONDS = 300.0


def _jobs_dir() -> Path:
    from vn.paths import WORK

    return Path(WORK) / "web_jobs"


def _output_for(ident: str) -> Path:
    from vn.paths import HOME

    return Path(HOME) / "outputs" / f"Video-{ident}.mp4"


def _last_line(log: Path) -> str:
    try:
        text = log.read_text("utf-8", "replace")
    except OSError:
        return ""
    for line in reversed(text.splitlines()):
        line = line.strip()
        if line:
            return line[:200]
    return ""


def _title_for(log: Path, ident: str) -> str:
    """The story title the engine wrote, else a plain label with the start time."""
    library = read_json(log.with_name(f"{ident}.library.json"))
    story = library.get("story") if isinstance(library, dict) else None
    title = as_text(story.get("title")) if isinstance(story, dict) else None
    if title:
        return title
    try:
        started = time.strftime("%H:%M", time.localtime(log.stat().st_mtime))
    except OSError:
        return "Video tiếng Việt"
    return f"Video tiếng Việt, {started}"


class VietnameseSource(Source):
    makes_video = True
    engine = "vietnamese"
    label = "Video tiếng Việt"

    def _job(self, log: Path) -> Job:
        ident = log.stem
        done = log.with_suffix(".done.json")
        output = _output_for(ident)
        created = log.stat().st_mtime if log.exists() else None
        if done.is_file():
            try:
                ok = bool(json.loads(done.read_text("utf8")).get("ok"))
            except (OSError, ValueError):
                ok = False
            state = "done" if ok and output.is_file() else "failed"
        elif time.time() - (created or 0) < QUIET_SECONDS:
            state = "running"
        else:
            state = "interrupted"
        outputs = []
        if state == "done":
            try:
                outputs.append(media_ref("vn-outputs", output.name))
            except Exception:
                pass
        problem = None
        if state in ("failed", "interrupted"):
            problem = Problem(code=state, message="Video này không hoàn thành.",
                              hint="Xem nhật ký hoặc tạo lại video.")
        return Job(
            id=make_id(self.engine, ident),
            engine=self.engine,
            title=_title_for(log, ident),
            state=state,  # type: ignore[arg-type]
            stage=_last_line(log) if state == "running" else "",
            progress=1.0 if state == "done" else None,
            created_at=created,
            problem=problem,
            outputs=outputs,
            can_delete=state != "running",
            has_log=True,
        )

    def list(self) -> list[Job]:
        base = _jobs_dir()
        if not base.is_dir():
            return []
        logs = sorted((p for p in base.glob("*.log") if p.name != "worker.log"),
                      key=lambda p: p.name, reverse=True)
        return [self._job(p) for p in logs[:300]]

    def details(self, local: str) -> ProjectExtras | None:
        """Lines and story from the run's library file, per-line checks from its QC report."""
        jobs = _jobs_dir()
        if not (jobs / f"{local}.log").is_file():
            return None
        library = read_json(jobs / f"{local}.library.json")
        report = read_json(jobs / f"{local}.qc.json")
        extras = ProjectExtras()
        story = library.get("story") if isinstance(library, dict) else None
        if isinstance(story, dict) and isinstance(story.get("scenes"), list):
            scenes = [
                ProjectScene(index=i, text=as_text(scene.get("narration")))
                for i, scene in enumerate((s for s in story["scenes"] if isinstance(s, dict)), 1)
            ]
            extras.scenes = scenes
            lines = [scene.text for scene in scenes if scene.text]
            extras.script = "\n".join(lines) if lines else None
        if isinstance(report, list):
            findings: list[ProjectFinding] = []
            for number, row in enumerate(report, 1):
                if not isinstance(row, dict):
                    continue
                if row.get("review"):
                    findings.append(ProjectFinding(level="warning", text=f"Cần nghe lại câu {number}."))
                for message in row.get("acoustic") or []:
                    text = as_text(message)
                    if text:
                        findings.append(ProjectFinding(level="warning", text=f"Câu {number}: {text}"))
            extras.findings = findings
        output = _output_for(local)
        versions = []
        version = file_version(output, output.name) if output.is_file() else None
        if version is not None:
            versions.append(version)
        extras.versions = versions
        files = [ProjectFile(name=path.name, size=path.stat().st_size, modified_at=path.stat().st_mtime)
                 for path in sorted(jobs.glob(f"{local}*")) if path.is_file()]
        if output.is_file():
            files.append(ProjectFile(name=output.name, size=output.stat().st_size,
                                     modified_at=output.stat().st_mtime))
        extras.engine_files = files
        return extras

    def log(self, local: str, lines: int):
        from app.studio.redact import redact

        path = _jobs_dir() / f"{local}.log"
        if not path.is_file():
            return None
        text, truncated = _tail_file(path, lines)
        return redact(text), truncated


def _tail_file(path: Path, lines: int) -> tuple[str, bool]:
    data = path.read_text("utf-8", "replace").splitlines()
    return "\n".join(data[-lines:]), len(data) > lines


register(VietnameseSource())
