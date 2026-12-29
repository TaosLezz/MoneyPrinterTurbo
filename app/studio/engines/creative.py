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
from app.studio.project_details import (
    ProjectExtras, ProjectScene, ProjectSource, ProjectVoice, as_number, as_text, file_version,
    finding_texts, folder_files, read_json,
)


def _videos_dir() -> Path:
    from app.studio.media import root_path

    return root_path("creative-videos")


def trash_dir() -> Path:
    from app.studio.background import jobs_root

    return jobs_root().parent / "trash"


def _output(folder: Path) -> Path | None:
    found = sorted(folder.glob("*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True)
    return found[0] if found else None


def _out_of(argv: list) -> str | None:
    """The folder a background run writes into (its --out argument)."""
    if "--out" in argv:
        index = argv.index("--out")
        if index + 1 < len(argv):
            return str(argv[index + 1])
    return None


def _runs() -> dict[str, tuple[Path, dict]]:
    """Newest background run per output folder. Builds and topic requests both record --out."""
    from app.studio import background

    newest: dict[str, tuple[Path, dict]] = {}
    base = background.engine_dir("creative")
    if not base.is_dir():
        return newest
    for folder in base.iterdir():
        if not folder.is_dir():
            continue
        record = background.read_record(folder)
        out = _out_of(list(record.get("argv") or []))
        if not out:
            continue
        seen = newest.get(out)
        if seen is None or float(record.get("created_at") or 0) > float(seen[1].get("created_at") or 0):
            newest[out] = (folder, record)
    return newest


def _film_folders() -> list[tuple[str, Path]]:
    """(local id, folder) of every film: top-level folders, and idea folders of topic requests.

    A request's film is "<request>~<idea>", so it never collides with a top-level folder name.
    """
    base = _videos_dir()
    if not base.is_dir():
        return []
    found: list[tuple[str, Path]] = []
    for folder in base.iterdir():
        if not folder.is_dir() or folder.name.startswith(".") or folder.is_symlink():
            continue
        if (folder / "request.json").is_file():
            for child in folder.iterdir():
                if child.is_dir() and not child.name.startswith(".") and (
                        (child / "directed.json").is_file() or any(child.glob("*.mp4"))):
                    found.append((f"{folder.name}~{child.name}", child))
            continue
        found.append((folder.name, folder))
    return found


def _title_of(folder: Path) -> str:
    board = read_json(folder / "directed.json") or read_json(folder / "storyboard.json")
    if isinstance(board, dict) and as_text(board.get("title")):
        return as_text(board.get("title")) or folder.name
    return folder.name.replace("-", " ")


class CreativeSource(Source):
    makes_video = True
    engine = "creative"
    label = "Creative Engine"
    can_cancel = True
    can_delete = True

    def _job(self, local: str, folder: Path, run: tuple[Path, dict] | None) -> Job:
        """State from the newer of: the old job files in the folder, or the newest background run."""
        from app.studio import background

        output = _output(folder)
        old_running = cj.running(folder)
        old_at = (folder / "job.json").stat().st_mtime if (folder / "job.json").exists() else None
        use_run = run is not None and (old_at is None or float(run[1].get("created_at") or 0) >= old_at)
        if use_run:
            run_folder, record = run
            state = background.derive_state(run_folder, record)
            created = float(record.get("created_at") or 0) or None
            if state == "done":
                state = "finished"
            if state == "finished":
                state = "done" if output is not None else "failed"
            elif state in ("failed", "interrupted", "cancelled"):
                state = state
            stage_text = cj.progress(folder) if state in ("queued", "running") else ""
            _, fraction = cj.stage_key_and_percent(folder)
        else:
            created = old_at
            state = "running" if old_running else ("done" if output is not None else ("failed" if old_at else "interrupted"))
            stage_text = cj.progress(folder) if old_running else ""
            _, fraction = cj.stage_key_and_percent(folder)
        active = state in ("queued", "running")
        outputs = []
        if output is not None:
            try:
                outputs.append(media_ref("creative-videos", f"{local.replace('~', '/')}/{output.name}"))
            except Exception:
                pass
        problem = None
        if state in ("failed", "interrupted", "cancelled"):
            problem = Problem(code=state, message="Video này không hoàn thành.",
                              hint="Mở nhật ký để xem dòng cuối, rồi thử lại.")
        return Job(
            id=make_id(self.engine, local),
            engine=self.engine,
            title=_title_of(folder),
            state=state,  # type: ignore[arg-type]
            stage=stage_text if active else "",
            progress=fraction if active else (1.0 if state == "done" else None),
            created_at=created,
            problem=problem,
            outputs=outputs,
            parent_id=make_id("creative-request", local.split("~", 1)[0]) if "~" in local else None,
            can_cancel=active,
            can_delete=not active,
            has_log=(folder / "job.log").is_file() or (run is not None and (run[0] / "job.log").is_file()),
        )

    def list(self) -> list[Job]:
        runs = _runs()
        items = []
        for local, folder in _film_folders():
            run = runs.get(str(folder))
            if _output(folder) is None and run is None and not (folder / "job.json").exists() \
                    and not (folder / "job.log").exists():
                continue
            items.append((folder.stat().st_mtime, self._job(local, folder, run)))
        items.sort(key=lambda pair: pair[0], reverse=True)
        return [job for _, job in items[:300]]

    def folder(self, local: str) -> Path | None:
        if "/" in local or local.startswith("."):
            return None
        if "~" in local:
            request, idea = local.split("~", 1)
            path = _videos_dir() / request / idea
            return path if path.is_dir() and "/" not in idea else None
        path = _videos_dir() / local
        return path if path.is_dir() else None

    def _run_of(self, local: str):
        folder = self.folder(local)
        return folder, (_runs().get(str(folder)) if folder else None)

    def log(self, local: str, lines: int):
        from app.studio import background
        from app.studio.redact import redact

        folder, run = self._run_of(local)
        if folder is None:
            return None
        if run is not None and (run[0] / "job.log").is_file():
            text, truncated = background.tail(run[0], lines)
            return redact(text), truncated
        if not (folder / "job.log").is_file():
            return None
        text = (folder / "job.log").read_text("utf-8", "replace").splitlines()
        return redact("\n".join(text[-lines:])), len(text) > lines

    def details(self, local: str) -> ProjectExtras | None:
        """Shots, narration and sources from storyboard.json, output.json, sound and review files."""
        folder = self.folder(local)
        if folder is None:
            return None
        board = read_json(folder / "storyboard.json") or read_json(folder / "directed.json")
        output = read_json(folder / "output.json")
        sound = read_json(folder / "sound" / "sound.json")
        report = read_json(folder / "review" / "report.json")
        extras = ProjectExtras()
        if isinstance(board, dict) and isinstance(board.get("shots"), list):
            scenes = []
            for shot in board["shots"]:
                if not isinstance(shot, dict):
                    continue
                start = as_number(shot.get("start"))
                length = as_number(shot.get("duration"))
                end = start + length if start is not None and length is not None else None
                scenes.append(ProjectScene(index=len(scenes) + 1, name=as_text(shot.get("id")),
                                           start=start, end=end, text=as_text(shot.get("narration"))))
            extras.scenes = scenes
            lines = [scene.text for scene in scenes if scene.text]
            extras.script = "\n".join(lines) if lines else None
            voice = as_text(board.get("voice"))
            extras.voices = [ProjectVoice(name=voice)] if voice else None
        sources: list[ProjectSource] = []
        if isinstance(board, dict) and isinstance(board.get("facts"), list):
            for fact in board["facts"]:
                for item in (fact.get("sources") or []) if isinstance(fact, dict) else []:
                    if isinstance(item, dict):
                        name = as_text(item.get("name")) or as_text(item.get("title"))
                        licence = as_text(item.get("licence")) or as_text(item.get("license"))
                        url = as_text(item.get("url"))
                    else:
                        name, licence, url = as_text(item), None, None
                    if name:
                        sources.append(ProjectSource(name=name, licence=licence, url=url))
        if isinstance(output, dict) and isinstance(output.get("credits"), list):
            for credit in output["credits"]:
                if as_text(credit):
                    sources.append(ProjectSource(name=as_text(credit)))
        extras.sources = sources if (isinstance(board, dict) or isinstance(output, dict)) else None
        if output is not None or sound is not None or report is not None:
            findings = finding_texts((output or {}).get("warnings") if isinstance(output, dict) else None)
            findings += finding_texts((sound or {}).get("warnings") if isinstance(sound, dict) else None)
            if isinstance(report, dict):
                findings += finding_texts(report.get("findings"))
                if not report.get("scores"):
                    findings.append(finding_texts(["Chưa có chấm điểm chất lượng bằng mắt."], "info")[0])
            extras.findings = findings
        final = Path(str(output.get("video"))).name if isinstance(output, dict) and output.get("video") else None
        versions = []
        for path in sorted(folder.glob("*.mp4")):
            version = file_version(path, final)
            if version is not None:
                versions.append(version)
        extras.versions = versions
        extras.engine_files = folder_files(folder)
        return extras

    def cancel(self, local: str) -> Job:
        from app.studio import background

        folder, run = self._run_of(local)
        if folder is None:
            raise KeyError(local)
        if run is not None and background.derive_state(run[0], run[1]) in ("queued", "running"):
            background.cancel(run[0])
        else:
            cj.stop(folder)
            deadline = time.time() + 10
            while cj.running(folder) and time.time() < deadline:
                time.sleep(0.2)
        return self._job(local, folder, _runs().get(str(folder)))

    def delete(self, local: str) -> None:
        folder, run = self._run_of(local)
        if folder is None:
            raise KeyError(local)
        if cj.running(folder) or (run is not None and run[1].get("state") in (None, "queued", "running")
                                  and not run[1].get("finished_at")):
            raise RuntimeError("the video is still being made")
        trash_dir().mkdir(parents=True, exist_ok=True)
        target = trash_dir() / f"{local.replace('~', '--')}-{int(time.time())}"
        shutil.move(str(folder), str(target))


register(CreativeSource())
