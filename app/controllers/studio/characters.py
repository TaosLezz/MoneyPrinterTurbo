"""Character routes: the cast of a video, with revisions, and casting by rules or by audition."""

from __future__ import annotations

import json
from typing import Any, Literal

from fastapi import Query
from pydantic import BaseModel, Field

from app.controllers.studio import new_router
from app.controllers.studio.voices import _sources
from app.studio import background
from app.studio.errors import StudioError, not_found
from app.studio.voices import casting, catalog, characters, lock
from app.studio.voices import previews as voice_previews

router = new_router("characters")
AUDITION_ENGINE = "voice-audition"
AUDITION_FN = "app.studio.voices.casting:run_audition"


class CharacterOut(BaseModel):
    id: str
    name: str
    role: str = ""
    personality: str = ""
    traits: list[str] = []
    voice_id: str | None = None
    locked: bool = False
    built_in: bool = False
    used_by: list[str] = Field(
        default_factory=list,
        description="Engines that really read this character's voice. Empty: none reads the store yet.",
    )


class AuditionReady(BaseModel):
    ready: bool
    reason: str = ""
    action: str = ""


class CastOut(BaseModel):
    revision: int
    items: list[CharacterOut]
    audition: AuditionReady = Field(description="Whether 'Thử giọng bằng máy' can run here, before the click")


class CharacterIn(BaseModel):
    revision: int = Field(description="The revision you read; a stale write gets 409")
    name: str = Field(min_length=1, max_length=80)
    role: str = Field("", max_length=80)
    personality: str = Field("", max_length=300)
    traits: list[str] = Field(default_factory=list, max_length=12)
    voice_id: str | None = Field(None, max_length=200)
    locked: bool = False


class CharacterPatch(BaseModel):
    revision: int
    name: str | None = Field(None, min_length=1, max_length=80)
    role: str | None = Field(None, max_length=80)
    personality: str | None = Field(None, max_length=300)
    traits: list[str] | None = Field(None, max_length=12)
    voice_id: str | None = Field(None, max_length=200)
    locked: bool | None = None


class RoleIn(BaseModel):
    character_id: str | None = Field(None, max_length=40)
    traits: list[str] = Field(default_factory=list, max_length=12)
    lines: list[str] = Field(default_factory=list, max_length=40)


class CastIn(BaseModel):
    roles: list[RoleIn] = Field(min_length=1, max_length=12)
    context: str = Field("", max_length=600)
    mode: Literal["rules", "audition"] = "rules"


class RoleCast(BaseModel):
    role_index: int
    character_id: str | None = None
    voice_id: str
    reason: str
    scores: dict[str, float] | None = None
    rate: float | None = None


class CastResultOut(BaseModel):
    state: Literal["ready"] = "ready"
    mode: Literal["rules"] = "rules"
    roles: list[RoleCast]


class CastJobOut(BaseModel):
    state: Literal["job"] = "job"
    mode: Literal["audition"] = "audition"
    job_id: str


class AuditionStatusOut(BaseModel):
    job_id: str
    state: str
    roles: list[RoleCast] = []
    error: str = ""


def _used_by(_character: dict) -> list[str]:
    # Only the engines that read the store when a character is chosen for them (app/studio/voices/lock.py).
    return lock.used_by()


def _audition_status() -> AuditionReady:
    try:
        _audition_ready()
    except StudioError as exc:
        return AuditionReady(ready=False, reason=str(exc), action=exc.hint)
    return AuditionReady(ready=True)


@router.get("", response_model=CastOut, summary="All characters and the store revision")
def list_characters() -> CastOut:
    data = characters.list_characters()
    items = [CharacterOut(**{**i, "used_by": _used_by(i)}) for i in data["items"]]
    return CastOut(revision=data["revision"], items=items, audition=_audition_status())


@router.post("", response_model=CharacterOut, status_code=201, summary="Add a character")
def create(body: CharacterIn) -> CharacterOut:
    fields = body.model_dump(exclude={"revision"})
    return CharacterOut(**characters.create(body.revision, fields))


@router.patch("/{character_id}", response_model=CharacterOut, summary="Edit a character")
def update(character_id: str, body: CharacterPatch) -> CharacterOut:
    fields = body.model_dump(exclude={"revision"}, exclude_unset=True)
    return CharacterOut(**characters.update(character_id, body.revision, fields))


@router.delete("/{character_id}", status_code=204, summary="Delete a character (not the built-in cast)")
def delete(character_id: str, revision: int = Query(...)) -> None:
    characters.delete(character_id, revision)


def _rules_roles(body: CastIn, pool: list[Any]) -> list[RoleCast]:
    stored = {i["id"]: i for i in characters.list_characters()["items"]}
    for role in body.roles:
        if role.character_id and role.character_id not in stored:
            raise not_found("nhân vật này")
    chosen = characters.cast_by_rules(
        [r.model_dump() for r in body.roles], pool, stored)
    return [RoleCast(role_index=i, character_id=body.roles[i].character_id, **c) for i, c in enumerate(chosen)]


def _audition_rows(body: CastIn) -> list[list[str]]:
    if len(body.roles) > casting.MAX_ROLES:
        raise StudioError(422, "too_many_roles", "Thử giọng chỉ hỗ trợ tối đa 3 vai.",
                          "Dùng chế độ theo quy tắc cho nhiều vai hơn.")
    rows: list[list[str]] = []
    for index, role in enumerate(body.roles):
        if not role.lines:
            raise StudioError(422, "no_lines", "Mỗi vai cần ít nhất một câu thoại để thử giọng.")
        rows.extend([str(index), line] for line in role.lines)
    return rows


def _audition_ready() -> None:
    try:
        import vn.sitcom  # noqa: F401 - the engine's casting module must import here
        from vn.studio import turbo_ready
    except Exception as exc:  # noqa: BLE001 - a missing engine means no audition on this machine
        raise StudioError(424, "audition_unavailable", "Thử giọng chưa sẵn sàng trên máy này.",
                          "Cài bộ giọng V3 Turbo và môi trường GPU, rồi thử lại.") from exc
    if not turbo_ready():
        raise StudioError(424, "audition_unavailable", "Thiếu bộ giọng V3 Turbo nên chưa thử giọng được.",
                          "Mở Cài đặt › Mô hình giọng để tải bộ V3 Turbo.")


@router.post("/cast", summary="Cast voices to roles: by rules now, or by audition as a job",
             response_model=CastResultOut | CastJobOut)
def cast(body: CastIn) -> CastResultOut | CastJobOut:
    if body.mode == "rules":
        pool = catalog.all_voices(_sources())
        return CastResultOut(roles=_rules_roles(body, pool))
    stored = {i["id"]: i for i in characters.list_characters()["items"]}
    if any(stored.get(r.character_id or "", {}).get("locked") for r in body.roles):
        raise StudioError(409, "locked", "Có nhân vật đã khóa giọng nên không thử giọng lại được.",
                          "Mở khóa nhân vật hoặc chọn theo quy tắc.")
    _audition_ready()
    rows = _audition_rows(body)
    key = casting.audition_key(rows)
    folder = background.start(
        AUDITION_ENGINE, "Thử giọng cho nhân vật", [
            _vn_python(), "-X", "utf8", "-m", "app.studio.task",
            AUDITION_FN, json.dumps({"rows": rows, "key": key}, ensure_ascii=False),
        ],
        exclusive="gpu", idempotency_key=key,
        facts={"key": key, "roles": str(len(body.roles))},
    )
    return CastJobOut(job_id=f"{AUDITION_ENGINE}:{folder.name}")


def _vn_python() -> str:
    return voice_previews.python_for_local()


@router.get("/cast/{job_id}", response_model=AuditionStatusOut, summary="Result of an audition job")
def cast_job(job_id: str) -> AuditionStatusOut:
    if not job_id.startswith(AUDITION_ENGINE + ":"):
        raise not_found("lượt thử giọng này")
    name = job_id.split(":", 1)[1]
    import re

    if not re.fullmatch(r"\d{8}-\d{6}-[0-9a-f]{8}", name):
        raise not_found("lượt thử giọng này")
    folder = background.engine_dir(AUDITION_ENGINE) / name
    if not folder.is_dir():
        raise not_found("lượt thử giọng này")
    state = background.derive_state(folder)
    key = background.read_record(folder).get("facts", {}).get("key", "")
    result = casting.read_result(key) if key else None
    if result is None:
        error = "Không thử giọng được. Kiểm tra GPU và bộ giọng rồi thử lại." if state in (
            "failed", "cancelled", "interrupted", "done") else ""
        return AuditionStatusOut(job_id=job_id, state=state, error=error)
    roles = [RoleCast(role_index=i, voice_id=r["voice_id"], rate=r.get("rate"),
                      scores=r.get("scores"),
                      reason="Chọn sau khi thử giọng trên lời thoại thật: điểm khớp lời và nhịp cao nhất.")
             for i, r in enumerate(result["roles"])]
    return AuditionStatusOut(job_id=job_id, state=state, roles=roles)
