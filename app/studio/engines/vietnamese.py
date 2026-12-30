"""Adapter for the Vietnamese local studio: the run files in ``WORK/web_jobs`` (see ``vn/runs.py``).

The state comes from the worker itself (its lock, its result file), not from how quiet the log is.
A video that waits for its turn has no run files yet: it is read from its deferred start
(``app.studio.heavy``) and has the same job id before and after it starts.
Progress is not shown because the engine has no measured percentage; the stages are real.
"""

from __future__ import annotations

import time
from pathlib import Path

from vn import runs

from app.studio import background as runner
from app.studio import thumbs
from app.studio.contracts import Job, Problem
from app.studio.engines.background import BackgroundSource
from app.studio.jobs import Source, make_id, register, stage_rows
from app.studio.media import ref as media_ref
from app.studio.project_details import (
    ProjectExtras, ProjectFile, ProjectFinding, ProjectScene, as_text, file_version, read_json,
)

STAGES = [
    ("plan", "Kịch bản"), ("search", "Chọn cảnh"), ("voice", "Giọng đọc"), ("listen", "Kiểm tra lời đọc"),
    ("render", "Ghép video"), ("check", "Kiểm tra video"),
]
# Extra steps of the engine belong to one of the stages above.
STEP_STAGE = {"hermes": "plan", "wait_gpu": None, "retry": "listen", "continuity": "listen",
              "rewrite": "check", "remix": "check", "finish": "check"}
CANCEL_GRACE_SECONDS = 5.0
_ENDED: dict[str, tuple[tuple[int, bool], Job]] = {}
PAID_HINT = "Lượt này dùng AI viết có thể tính phí nên không tự chạy lại. Tạo lại ở Studio Việt để xác nhận."


def _jobs_dir() -> Path:
    from vn.paths import WORK

    return Path(WORK) / "web_jobs"


def _output_for(ident: str) -> Path:
    from vn.paths import HOME

    return Path(HOME) / "outputs" / f"Video-{ident}.mp4"


def run_state(jobs: Path, ident: str) -> str:
    """State of a started run. A worker of this process that has ended is collected first."""
    from app.studio.launcher import pid_alive
    from vn.queue import reap_shared

    reap_shared()
    return runs.state(jobs, ident, pid_alive)


FAILED_MESSAGE = "Video này không hoàn thành."


def checked_state(jobs: Path, ident: str, output: Path) -> str:
    state = run_state(jobs, ident)
    return "failed" if state == "done" and not output.is_file() else state


def stage_of(log: Path) -> tuple[str | None, str]:
    """(stage key, what the engine is doing now in plain words) from the last ``STEP`` line."""
    from vn.queue import STAGES as STEPS

    step = runs.last_step(log)
    label = STEPS[step][1] if step in STEPS else ""
    return STEP_STAGE.get(step, step or None), label


def _title_for(jobs: Path, ident: str, request: dict) -> str:
    """The story title the engine wrote, else the topic, else a plain label with the start time."""
    library = read_json(jobs / f"{ident}.library.json")
    story = library.get("story") if isinstance(library, dict) else None
    title = as_text(story.get("title")) if isinstance(story, dict) else None
    if title or request.get("topic"):
        return title or str(request["topic"])
    try:
        started = time.strftime("%H:%M", time.localtime((jobs / f"{ident}.log").stat().st_mtime))
    except OSError:
        return "Video tiếng Việt"
    return f"Video tiếng Việt, {started}"


class _Waiting(BackgroundSource):
    """The deferred start of a video that waits for its turn. Not registered: shown as the video itself."""

    def __init__(self) -> None:
        from app.studio.heavy import VN_ENGINE

        super().__init__(VN_ENGINE, "Video tiếng Việt")

    def folder_of(self, ident: str) -> Path | None:
        from app.studio import heavy

        return heavy.deferred_folder(ident)

    def folders(self) -> dict[str, Path]:
        base = self._base()
        if not base.is_dir():
            return {}
        found = {}
        for folder in base.iterdir():
            ident = (runner.read_record(folder).get("facts") or {}).get("run") if folder.is_dir() else None
            if ident:
                found[str(ident)] = folder
        return found

    def video(self, ident: str, folder: Path) -> Job | None:
        job = self._job(folder)
        if job.state == "done":
            return None  # it started: the run files speak for it, or somebody removed them
        return job.model_copy(update=dict(
            id=make_id("vietnamese", ident), engine="vietnamese", has_log=False, facts={}, stages=[],
            can_retry=job.can_retry and self.free(self.request(folder)),
        ))

    @staticmethod
    def request(folder: Path) -> dict:
        """What was asked for, from the file the deferred start has not used yet."""
        argv = runner.read_record(folder).get("argv") or [""]
        return runs.read_json(Path(str(argv[-1]))).get("kwargs") or {}

    @staticmethod
    def free(request: dict) -> bool:
        return bool(request) and (bool(request.get("script")) or not (request.get("api") or request.get("codex")))


def _not_stopped() -> Exception:
    from app.studio.errors import StudioError

    return StudioError(409, "stop_failed", "Chưa dừng được video này.", "Thử lại sau vài giây.")


class VietnameseSource(Source):
    makes_video = True
    engine = "vietnamese"
    label = "Video tiếng Việt"
    can_cancel = True
    can_retry = True
    can_delete = True

    def _job(self, log: Path) -> Job:
        """One started run. The files of an ended run do not change, so it is read once."""
        ident, jobs = log.stem, log.parent
        output = _output_for(ident)
        try:
            mark = ((jobs / f"{ident}.done.json").stat().st_mtime_ns, output.is_file())
        except OSError:
            return self._read(log, output)
        hit = _ENDED.get(str(log))
        if hit is None or hit[0] != mark:
            hit = _ENDED[str(log)] = (mark, self._read(log, output))
        for video in hit[1].outputs:
            if video.duration is None:
                thumbs.enrich(video, output)  # known facts only; a new film is measured in the background
        return hit[1].model_copy(deep=True)

    def _read(self, log: Path, output: Path) -> Job:
        ident, jobs = log.stem, log.parent
        request = runs.read_request(jobs, ident)
        result = runs.read_json(jobs / f"{ident}.done.json")
        state = checked_state(jobs, ident, output)
        created = request.get("created_at") or log.stat().st_mtime
        finished = (jobs / f"{ident}.done.json").stat().st_mtime if result else None
        ended = finished or (time.time() if state == "running" else None)
        current, doing = stage_of(log)
        outputs = []
        if state == "done":
            try:
                outputs.append(media_ref("vn-outputs", output.name))
            except Exception:
                pass
        elapsed = max(0.0, ended - created) if request and ended else None
        seconds = result.get("seconds")
        if elapsed is None and type(seconds) in (int, float) and 0 <= seconds < float("inf"):
            elapsed = seconds
        stopped = state in ("failed", "interrupted", "cancelled")
        again = stopped and bool(request) and not runs.paid_writer(request)
        problem = None
        if state in ("failed", "interrupted"):
            hint = "Thử chạy lại. Nếu lỗi lặp lại, xem nhật ký." if again else (
                PAID_HINT if runs.paid_writer(request) else "Xem nhật ký hoặc tạo lại video.")
            problem = Problem(code=state, hint=hint, message=(
                "Video này dừng giữa chừng." if state == "interrupted" else FAILED_MESSAGE))
        return Job(
            id=make_id(self.engine, ident),
            engine=self.engine,
            title=_title_for(jobs, ident, request),
            state=state,  # type: ignore[arg-type]
            stage=doing if state == "running" else "",
            stages=stage_rows(STAGES, current, state),
            progress=1.0 if state == "done" else None,
            created_at=created,
            started_at=created if request else None,
            finished_at=finished,
            elapsed=elapsed,
            problem=problem,
            outputs=outputs,
            can_cancel=state == "running" and bool(request.get("pid")),
            can_retry=again,
            can_delete=stopped,
            has_log=True,
        )

    def list(self) -> list[Job]:
        base = _jobs_dir()
        logs = sorted((p for p in base.glob("*.log") if p.name != "worker.log"),
                      key=lambda p: p.name, reverse=True) if base.is_dir() else []
        started = {p.stem for p in logs}
        waiting = _Waiting()
        found = [waiting.video(ident, folder) for ident, folder in waiting.folders().items() if ident not in started]
        return [job for job in found if job] + [self._job(p) for p in logs[:300]]

    def _log_file(self, local: str) -> Path | None:
        path = _jobs_dir() / f"{local}.log"
        return path if local == Path(local).name and local != "worker" and path.is_file() else None

    def get(self, local: str) -> Job | None:
        log = self._log_file(local)
        if log is not None:
            return self._job(log)
        folder = _Waiting().folder_of(local)
        return _Waiting().video(local, folder) if folder else None

    def _need(self, local: str) -> Job:
        job = self.get(local)
        if job is None:
            raise KeyError(local)
        return job

    def cancel(self, local: str) -> Job:
        """Stop the worker and everything it started. A finished video keeps its result."""
        log = self._log_file(local)
        if log is None:
            folder = _Waiting().folder_of(local)
            if folder is None:
                raise KeyError(local)
            runner.cancel(folder)
            return self._need(local)
        jobs = log.parent
        job = self._job(log)
        if not job.can_cancel:
            return job
        try:
            runs.pending(jobs, local).unlink()
        except FileNotFoundError:
            pass
        else:  # the worker had not begun, and now it never will
            runs.write_result(jobs, local, {"ok": False, "cancelled": True})
            return self._job(log)
        for force in (False, True):
            pid = runs.worker_pid(jobs, local)
            if pid is None:
                if run_state(jobs, local) == "running":
                    raise _not_stopped()  # the worker is not known for certain: nothing is signalled
                break  # it ended by itself in the meantime
            runner.kill_tree(pid, force=force)
            deadline = time.time() + CANCEL_GRACE_SECONDS
            while time.time() < deadline and run_state(jobs, local) == "running":
                time.sleep(0.2)
            if run_state(jobs, local) != "running":
                break
        else:
            raise _not_stopped()
        if not (jobs / f"{local}.done.json").is_file():
            runs.write_result(jobs, local, {"ok": False, "cancelled": True})
        return self._job(log)

    def retry(self, local: str) -> Job:
        """The same request again as a new video. The old run stays in the history."""
        from app.studio import heavy
        from app.studio.errors import busy
        from vn.queue import shared_queue

        log = self._log_file(local)
        if log is None:
            folder = _Waiting().folder_of(local)
            job = _Waiting().video(local, folder) if folder else None
            if folder is None or job is None:
                raise KeyError(local)
            request = _Waiting.request(folder)
        else:
            job = self._job(log)
            request = runs.read_request(log.parent, local)
        if not job.can_retry:
            raise PermissionError("this run is not started again by itself")
        kwargs = {key: request.get(key) for key in ("topic", "voice", "seconds", "options")}
        kwargs.update({key: bool(request.get(key)) for key in ("review", "fresh", "hermes")})
        kwargs.update(script=request.get("script") or "", api=None, codex=False)
        state, ident = heavy.start_vietnamese(shared_queue(), runner.new_run_id(), kwargs)
        if state == "busy":
            raise busy()
        return self._need(ident)

    def delete(self, local: str) -> None:
        """Remove the files of a run that made no video. A finished video is never removed here."""
        if not self._need(local).can_delete:
            raise RuntimeError("only a run without a video can be removed here")
        log = self._log_file(local)
        if log is None:
            runner.delete(_Waiting().folder_of(local))
            return
        for path in log.parent.glob(f"{local}.*"):
            if path.is_file():
                path.unlink(missing_ok=True)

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
                 for path in sorted(jobs.glob(f"{local}*")) if path.is_file() and path.suffix != ".lock"]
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
