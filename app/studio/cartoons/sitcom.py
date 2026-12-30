"""Sitcom "Tiệm bánh nhà Mì": topic → dialogue → cast voices → 16:9 episode.

The engine is ``vn.sitcom`` run in the Vietnamese speech interpreter, exactly as the old
Streamlit page runs it. This module only builds the request, follows the run and lists the
finished episodes. Nothing here imports Streamlit or FastAPI.
"""

from __future__ import annotations

import json
import re
import uuid
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from app.studio import background, media
from app.studio.cartoons import runs
from app.studio.cartoons.readiness import Check, ffmpeg_check, gpu_check, ollama_check, voice_check
from app.studio.contracts import Job, MediaRef
from app.studio.errors import StudioError
from app.studio.voices.lock import character_voice

ENGINE = "sitcom"
TOPIC_MAX = 80
EPISODE_RE = re.compile(r"Sitcom-[0-9a-f]{12}")
STAGES = (
    ("script", "Viết lời thoại với Ollama"),
    ("speech", "Thử giọng theo từng vai, chọn bản đọc và căn khẩu hình"),
    ("render", "Dựng hoạt hình và ghép nhạc"),
)
STORY_STAGES = (("script", "Viết lời thoại với Ollama"),)
ROLE_NAMES = ("Bố Bình", "Mẹ Ly", "Vinh")
ROLE_LABELS = ("Bố", "Mẹ", "Con")
ROLE_KEYS = ("bo", "me", "vinh")
# Names the engine may pick per role (vn.sitcom.candidates); the first one is the calm default.
VOICE_NAMES = {
    0: ("Thanh Bình", "Mạnh Dũng", "Phạm Tuyên"),
    1: ("Trúc Ly", "Quỳnh Anh", "Ngọc Linh"),
    2: ("Anh Khôi", "Minh Quân Pro", "Xuân Vĩnh"),
}


class VoiceChoice(BaseModel):
    id: str = Field(description="Voice id sent to the engine, for example v3:Thanh Bình")
    name: str


class CastMember(BaseModel):
    role: int = Field(ge=0, le=2)
    key: str
    name: str
    label: str
    default_voice: str | None = Field(None, description="Null means the engine chooses from the lines")
    voices: list[VoiceChoice]


class SitcomOptions(BaseModel):
    topic_max_chars: int = TOPIC_MAX
    format: str = "16:9 · 1280 × 720 · 25 khung hình mỗi giây"
    cast: list[CastMember]
    readiness: list[Check]
    can_start: bool
    blocked_reason: str = ""


class StoryLine(BaseModel):
    role: int = Field(ge=0, le=2, description="0 bố, 1 mẹ, 2 con")
    text: str = Field(min_length=1, max_length=165)


class SitcomStart(BaseModel):
    topic: str = Field(max_length=TOPIC_MAX)
    story: list[StoryLine] | None = Field(None, min_length=2, max_length=24,
                                          description="Edited dialogue. Null means the engine writes it.")
    voices: list[str | None] | None = Field(None, min_length=3, max_length=3,
                                            description="Voice id per role; null entries are chosen by the engine")
    character_ids: list[str | None] | None = Field(
        None, min_length=3, max_length=3,
        description="Character of the store per role (bố, mẹ, con). Its voice wins over the audition; "
                    "null entries are chosen by the engine. Null list: no lock, as before.")
    idempotency_key: str = Field(min_length=8, max_length=80)


class StartStory(BaseModel):
    topic: str = Field(max_length=TOPIC_MAX)
    idempotency_key: str = Field(min_length=8, max_length=80)


class DialogueLine(BaseModel):
    role: int
    speaker: str
    text: str


class CastResult(BaseModel):
    role: int
    speaker: str
    voice: str
    voice_name: str
    rate: float = Field(description="Target speech rate in words per second")
    scores: dict[str, float] = Field(description="Audition score per candidate voice; higher is better")


class EpisodeItem(BaseModel):
    id: str
    topic: str
    created_at: float
    line_count: int
    video: MediaRef | None


class EpisodeDetail(EpisodeItem):
    dialogue: list[DialogueLine]
    casting: list[CastResult]


class StoryResult(BaseModel):
    job: Job
    topic: str | None = None
    dialogue: list[DialogueLine] | None = Field(None, description="Null until the run has finished")


def cast_members() -> list[CastMember]:
    from vn.sitcom import available_voices

    installed = available_voices()
    members = []
    for role in range(3):
        voices = [VoiceChoice(id=f"v3:{n}", name=n) for n in VOICE_NAMES[role] if n in installed]
        default = f"v3:{VOICE_NAMES[role][0]}" if VOICE_NAMES[role][0] in installed else None
        members.append(CastMember(role=role, key=ROLE_KEYS[role], name=ROLE_NAMES[role],
                                  label=ROLE_LABELS[role], default_voice=default, voices=voices))
    return members


def options() -> SitcomOptions:
    checks = [ollama_check(), voice_check(), gpu_check(), ffmpeg_check()]
    blocked = [c for c in checks if not c.ok]
    return SitcomOptions(
        cast=cast_members(),
        readiness=checks,
        can_start=not blocked,
        blocked_reason=blocked[0].reason if blocked else "",
    )


def check_topic(topic: str) -> str:
    cleaned = topic.strip()
    if not cleaned or len(topic) > TOPIC_MAX or not topic.isprintable():
        raise StudioError(422, "topic_invalid", "Nhập chủ đề từ một đến tám mươi ký tự.",
                          "Chủ đề chỉ gồm chữ và dấu câu thường.")
    return cleaned


def _story_rows(story: list[StoryLine] | None) -> list[list[Any]] | None:
    if story is None:
        return None
    from vn.sitcom import validate_pairs

    try:
        # validate_pairs returns the speech worker's string roles. The request reader still needs integers.
        rows = validate_pairs([[line.role, line.text] for line in story])
        return [[int(role), text] for role, text in rows]
    except ValueError as exc:
        raise StudioError(422, "story_invalid", str(exc),
                          "Sửa các lượt thoại quá dài, trống hoặc có cụm từ không phù hợp.") from exc


def _voices_for_engine(voices: list[str | None] | None) -> list[str | None] | None:
    if voices is None:
        return None
    from vn.sitcom import available_voices

    installed = available_voices()
    allowed = {f"v3:{n}" for role in VOICE_NAMES for n in VOICE_NAMES[role]}
    chosen: list[str | None] = []
    for role, voice in enumerate(voices):
        if voice is None:
            chosen.append(None)
            continue
        if voice not in allowed or voice.removeprefix("v3:") not in VOICE_NAMES[role]:
            raise StudioError(422, "voice_invalid", "Giọng này không dùng cho vai đã chọn.",
                              "Chọn lại giọng trong danh sách của từng nhân vật.")
        if voice.removeprefix("v3:") not in installed:
            raise StudioError(424, "voice_missing", "Giọng đã chọn chưa có trên máy.",
                              "Chọn giọng khác hoặc để trống để máy tự chọn.")
        chosen.append(voice)
    return chosen if any(chosen) else None


def _locked_voices(character_ids: list[str | None] | None,
                   voices: list[str | None] | None) -> list[str | None] | None:
    """Character voices per role; a lock wins over an explicit or automatic choice for that role."""
    if character_ids is None:
        return voices
    locked: list[str | None] = []
    for cid in character_ids:
        found = character_voice(cid)
        locked.append(found[1] if found else None)
    if not any(locked):
        return voices
    given = voices or [None, None, None]
    return [lock or given_voice for lock, given_voice in zip(locked, given)]


def _python_argv(request_file: Path) -> list[str]:
    from vn.e2e_switch import fake_sitcom_script  # E2E switch only: the outermost worker is replaced

    fake = fake_sitcom_script()
    if fake is not None:
        return [runs.python_for_engine(), "-B", "-X", "utf8", "-u", str(fake), "--request", str(request_file)]
    return [runs.python_for_engine(), "-B", "-X", "utf8", "-u", "-m", "vn.sitcom", "--request", str(request_file)]


def _workdir() -> Path:
    from vn.paths import ROOT

    return Path(ROOT)


def _require_ready() -> None:
    checks = [ollama_check(), voice_check(), gpu_check(), ffmpeg_check()]
    for check in checks:
        if not check.ok:
            raise StudioError(424, f"{check.key}_missing", check.reason, check.action)


def start(body: SitcomStart) -> Job:
    topic = check_topic(body.topic)
    rows = _story_rows(body.story)
    voices = _voices_for_engine(_locked_voices(body.character_ids, body.voices))
    existing = background.find_by_key(ENGINE, body.idempotency_key)
    if existing is not None:
        return runs.job_of(ENGINE, existing, STAGES)
    _require_ready()
    request: dict[str, Any] = {"mode": "render", "topic": topic}
    if rows is not None:
        request["story"] = rows
    if voices is not None:
        request["voices"] = voices
    request_file = runs.write_request(request)
    folder = runs.start_run(
        ENGINE, topic, _python_argv(request_file), declared=STAGES,
        facts={"Chủ đề": topic, "Lời thoại": "Đã sửa" if rows else "Máy viết"},
        idempotency_key=body.idempotency_key, workdir=_workdir(),
        env={"PYTHONPATH": ""},
    )
    return runs.job_of(ENGINE, folder, STAGES, outputs=_outputs, progress=None)


def start_story(body: StartStory) -> Job:
    topic = check_topic(body.topic)
    existing = background.find_by_key(ENGINE, body.idempotency_key)
    if existing is not None:
        return runs.job_of(ENGINE, existing, STORY_STAGES)
    _require_ready_story()
    out = runs.requests_dir() / f"{uuid.uuid4().hex}.story.json"
    request_file = runs.write_request({"mode": "story", "topic": topic, "out": str(out)})
    folder = runs.start_run(
        ENGINE, f"Viết lời thoại: {topic}", _python_argv(request_file), declared=STORY_STAGES,
        facts={"Chủ đề": topic}, idempotency_key=body.idempotency_key, workdir=_workdir(),
        env={"PYTHONPATH": ""},
    )
    return runs.job_of(ENGINE, folder, STORY_STAGES)


def _require_ready_story() -> None:
    check = ollama_check()
    if not check.ok:
        raise StudioError(424, "ollama_missing", check.reason, check.action)


def job(local: str) -> Job:
    folder = runs.run_folder(ENGINE, local)
    declared = _declared_for(folder)
    return runs.job_of(ENGINE, folder, declared, outputs=_outputs, progress=None)


def cancel(local: str) -> Job:
    background.cancel(runs.run_folder(ENGINE, local))
    return job(local)


def _declared_for(folder: Path) -> tuple[tuple[str, str], ...]:
    argv = background.read_record(folder).get("argv") or []
    return STORY_STAGES if "--request" in argv and _is_story(argv) else STAGES


def _is_story(argv: list[str]) -> bool:
    try:
        request = json.loads(Path(argv[-1]).read_text("utf8"))
    except (OSError, ValueError, IndexError):
        return False
    return request.get("mode") == "story"


def _outputs(lines: list[str]) -> list[MediaRef]:
    return runs.output_refs(lines, "vn-outputs", media.ref)


def story(local: str) -> StoryResult:
    folder = runs.run_folder(ENGINE, local)
    current = job(local)
    if not _is_story(background.read_record(folder).get("argv") or []):
        raise StudioError(404, "not_found", "Tác vụ này không phải lời thoại.")
    request_file = Path(background.read_record(folder)["argv"][-1])
    request = json.loads(request_file.read_text("utf8"))
    out = Path(request["out"])
    if current.state != "done" or not out.is_file():
        return StoryResult(job=current)
    topic, rows = json.loads(out.read_text("utf8"))[:2]
    return StoryResult(job=current, topic=topic, dialogue=_dialogue(rows))


def _speaker(role: int) -> str:
    return ROLE_NAMES[role] if 0 <= role <= 2 else "Khách"


def _dialogue(rows: list[list[Any]]) -> list[DialogueLine]:
    return [DialogueLine(role=int(k), speaker=_speaker(int(k)), text=str(t)) for k, t in rows]


def _episode_item(video: Path, data: list[Any]) -> EpisodeItem:
    ref = media.ref("vn-outputs", video.name)
    return EpisodeItem(id=video.stem, topic=str(data[0]), created_at=video.stat().st_mtime,
                       line_count=len(data[1]), video=ref)


def _load(video: Path) -> list[Any] | None:
    sidecar = video.with_suffix(".json")
    try:
        data = json.loads(sidecar.read_text("utf8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, list) and len(data) >= 2 else None


def episodes() -> list[EpisodeItem]:
    folder = _outputs_dir()
    if not folder.is_dir():
        return []
    found = []
    for video in folder.glob("Sitcom-*.mp4"):
        if not EPISODE_RE.fullmatch(video.stem):
            continue
        data = _load(video)
        if data is None:
            continue
        found.append((video.stat().st_mtime, _episode_item(video, data)))
    return [item for _, item in sorted(found, key=lambda pair: pair[0], reverse=True)]


def episode(episode_id: str) -> EpisodeDetail:
    if not EPISODE_RE.fullmatch(episode_id):
        raise StudioError(404, "not_found", "Không tìm thấy tập phim này.")
    video = _outputs_dir() / f"{episode_id}.mp4"
    data = _load(video) if video.is_file() else None
    if data is None:
        raise StudioError(404, "not_found", "Không tìm thấy tập phim này.")
    item = _episode_item(video, data)
    casting = []
    for role, entry in enumerate(data[2] if len(data) > 2 else []):
        voice = str(entry.get("voice", ""))
        casting.append(CastResult(
            role=role, speaker=_speaker(role), voice=voice,
            voice_name=voice.removeprefix("v3:"), rate=float(entry.get("rate", 0)),
            scores={str(k): float(v) for k, v in (entry.get("scores") or {}).items()},
        ))
    return EpisodeDetail(**item.model_dump(), dialogue=_dialogue(data[1]), casting=casting)


def _outputs_dir() -> Path:
    from vn.paths import HOME

    return Path(HOME) / "outputs"


# Queue adapter. ``app.studio.engines`` registers it (it replaces the generic background source
# for this engine name), so the queue shows stages and frames and the finished outputs.
class _SitcomSource(runs.RunSource):
    """A run that only writes the dialogue is work for the queue and history, not a project."""

    def is_project(self, job: Job) -> bool:
        return [stage.key for stage in job.stages] != [key for key, _ in STORY_STAGES]


SOURCE = _SitcomSource(ENGINE, "Hoạt hình ba nhân vật", _declared_for, outputs=_outputs)
