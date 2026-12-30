"""Voice routes: one list for every source, search and paging, favourites and recents,
cloud directories on request, previews and A/B comparisons as jobs, and voice references."""

from __future__ import annotations

import json
import sys
from typing import Literal

from fastapi import Query
from pydantic import BaseModel, Field

from app.controllers.studio import new_router
from app.studio import background, media, uploads
from app.studio.errors import StudioError, not_found
from app.studio.contracts import MediaRef
from app.studio.voices import catalog, prefs, previews, profiles as voice_profiles, providers
from app.studio.voices.models import VoiceOut, VoicePage

router = new_router("voices")
ENGINE = previews.ENGINE
JOB_PREFIX = f"{ENGINE}:"
RUN_FN = "app.studio.voices.previews:run"

media.register_root("voice-previews", previews.cache_dir)
media.register_root("voice-samples", voice_profiles.samples_dir)


def _sources() -> catalog.Sources:
    try:
        from vn.paths import WORK  # the engines' own folder; absent on a machine without local voices
    except Exception:  # noqa: BLE001 - a missing engine module must not break the list
        WORK = None
    if WORK is None:
        raise StudioError(424, "voices_unavailable", "Chưa tìm thấy thư mục giọng đọc trên máy.",
                          "Mở Cài đặt › Mô hình giọng để chọn thư mục mô hình.")
    return catalog.Sources(work=WORK)


class FavouriteIn(BaseModel):
    favourite: bool


class PrefsOut(BaseModel):
    favourites: list[str]
    recents: list[str]


@router.get("", response_model=VoicePage, summary="Voices, searched, filtered and paged")
def list_voices(
    q: str = Query("", max_length=120),
    tab: str = Query("all", pattern="^(all|favourite|recent|local|service|profile)$"),
    kind: str | None = Query(None, pattern="^(tts|profile)$"),
    source: str | None = Query(None, pattern="^(local|api)$"),
    state: str | None = Query(None, pattern="^(ready|missing_key|missing_model|needs_gpu|unknown)$"),
    sort: str = Query("name", pattern="^(name|recent)$"),
    page: int = Query(1, ge=1),
    size: int = Query(50, ge=1, le=200),
) -> VoicePage:
    stored = prefs.read()
    result = catalog.search(_sources(), query=q, kind=kind, source=source, state=state, tab=tab,
                            sort=sort, page=page, size=size, favourites=set(stored["favourites"]),
                            recents=stored["recents"])
    result.refreshed_at = providers.latest_refresh()
    return result


@router.get("/prefs", response_model=PrefsOut, summary="Favourites and recents")
def get_prefs() -> PrefsOut:
    return PrefsOut(**prefs.read())


@router.put("/{voice_id}/favourite", response_model=PrefsOut, summary="Mark or unmark a favourite")
def set_favourite(voice_id: str, body: FavouriteIn) -> PrefsOut:
    if catalog.find(_sources(), voice_id) is None:
        raise not_found("giọng này")
    return PrefsOut(**prefs.set_favourite(voice_id, body.favourite))


@router.post("/{voice_id}/recent", response_model=PrefsOut, summary="Remember that a voice was used")
def remember(voice_id: str) -> PrefsOut:
    if catalog.find(_sources(), voice_id) is None:
        raise not_found("giọng này")
    return PrefsOut(**prefs.remember_recent(voice_id))


# --- A. providers ------------------------------------------------------------------------

class ProviderOut(BaseModel):
    provider: str
    label: str
    group: str
    state: Literal["ready", "missing_key"]
    reason: str
    action: str
    settings_link: str
    refreshable: bool
    refreshed_at: str | None


class ProvidersOut(BaseModel):
    items: list[ProviderOut]


class RefreshIn(BaseModel):
    provider: str = Field(min_length=1, max_length=40)


class RefreshOut(BaseModel):
    provider: str
    ok: bool
    count: int
    refreshed_at: str | None
    error: str | None = Field(None, description="Exception name only; the last good list is kept")


@router.get("/providers", response_model=ProvidersOut, summary="Readiness of every cloud voice service")
def list_providers() -> ProvidersOut:
    return ProvidersOut(items=[ProviderOut(**row) for row in providers.provider_status()])


@router.post("/refresh", response_model=RefreshOut, summary="Fetch one cloud voice directory now")
def refresh_provider(body: RefreshIn) -> RefreshOut:
    if body.provider not in {row["provider"] for row in providers.provider_status()}:
        raise not_found("dịch vụ giọng này")
    if body.provider not in {row["provider"] for row in providers.provider_status() if row["refreshable"]}:
        raise StudioError(422, "not_refreshable", "Dịch vụ này không có danh sách giọng để tải lại.")
    return RefreshOut(**providers.refresh(body.provider))


# --- B. previews -------------------------------------------------------------------------

class PreviewIn(BaseModel):
    voice_id: str = Field(min_length=1, max_length=200)
    text: str = Field(min_length=1, max_length=previews.MAX_TEXT)
    params: dict[str, float] = Field(default_factory=dict)
    consent: bool = False


class PreviewOut(BaseModel):
    state: Literal["ready", "job"]
    media: MediaRef | None = None
    job_id: str | None = None


class CompareIn(BaseModel):
    voice_ids: list[str] = Field(min_length=2, max_length=4)
    text: str = Field(min_length=1, max_length=previews.MAX_TEXT)
    consent: bool = False


class CompareOut(BaseModel):
    state: Literal["job"]
    job_id: str = Field(description="First job; use job_ids to read the whole comparison")
    job_ids: list[str] = Field(description="One job for voices on this machine (GPU) and one for cloud voices")


class CompareResultsOut(BaseModel):
    state: str = Field(description="Combined state: running while any job is active, else the worst one")
    results: list[PreviewResult]
    error: str = ""


class PreviewResult(BaseModel):
    voice_id: str
    name: str
    media: MediaRef | None = None
    seconds: float | None = None
    similarity: float | None = Field(None, description="Only when the engine verifies the speaker")
    error: str = ""


class PreviewJobOut(BaseModel):
    job_id: str
    state: str = Field(description="queued, running, done, failed, cancelled or interrupted")
    results: list[PreviewResult]
    error: str = ""


def _voice(voice_id: str) -> VoiceOut:
    row = catalog.find(_sources(), voice_id)
    if row is None:
        raise not_found("giọng này")
    if row.state != "ready":
        raise StudioError(424, row.state, row.reason or "Giọng này chưa sẵn sàng.", row.action)
    return row


def _check_params(voice: VoiceOut, params: dict[str, float]) -> dict[str, float]:
    allowed = {p.key: p for p in voice.adjustable}
    for key, value in params.items():
        spec = allowed.get(key)
        if spec is None:
            raise StudioError(422, "param_not_supported", "Giọng này không có tham số này.",
                              "Bỏ tham số không dùng được cho giọng này.")
        if spec.min is not None and value < spec.min or spec.max is not None and value > spec.max:
            raise StudioError(422, "param_out_of_range", f"{spec.label} nằm ngoài khoảng cho phép.",
                              f"Chọn giá trị từ {spec.min} đến {spec.max}.")
    return params


def _consent_error(voice: VoiceOut, text: str) -> StudioError:
    who = voice.provider or "dịch vụ giọng"
    return StudioError(402, "consent_required",
                       f"Lời đọc thử sẽ được gửi đến {who} và có thể tính phí vào tài khoản của bạn.",
                       f"Lời đọc thử ({len(text)} ký tự) chỉ được gửi khi bạn đồng ý.")


def _account(voice: VoiceOut) -> str:
    spec = providers.spec_for_voice(voice)
    return providers.credential_digest(spec) if spec is not None and voice.source == "api" else "local"


def _job_argv(items: list[dict], needs_gpu: bool) -> list[str]:
    python = previews.python_for_local() if needs_gpu else sys.executable
    return [python, "-X", "utf8", "-m", "app.studio.task", RUN_FN, json.dumps({"items": items}, ensure_ascii=False)]


def _job_id(folder) -> str:
    return JOB_PREFIX + folder.name


def _folder_of(job_id: str):
    if not job_id.startswith(JOB_PREFIX):
        raise not_found("lượt nghe thử này")
    name = job_id[len(JOB_PREFIX):]
    import re

    if not re.fullmatch(r"\d{8}-\d{6}-[0-9a-f]{8}", name):
        raise not_found("lượt nghe thử này")
    folder = background.engine_dir(ENGINE) / name
    if not folder.is_dir():
        raise not_found("lượt nghe thử này")
    return folder


def _item(voice: VoiceOut, text: str, params: dict[str, float]) -> dict:
    fp = previews.fingerprint(voice.id, text, params, _account(voice))
    return {"fingerprint": fp, "voice": voice.model_dump(), "text": text, "params": params}


def _start(items: list[dict], title: str, key: str, needs_gpu: bool):
    folder = background.start(
        ENGINE, title, _job_argv(items, needs_gpu),
        exclusive="gpu" if needs_gpu else None,
        idempotency_key=key,
        facts={"fingerprints": json.dumps([i["fingerprint"] for i in items]),
               "voices": json.dumps([[i["voice"]["id"], i["voice"]["name"]] for i in items], ensure_ascii=False)},
    )
    return _job_id(folder)


@router.post("/preview", response_model=PreviewOut, summary="Listen to one voice")
def preview(body: PreviewIn) -> PreviewOut:
    voice = _voice(body.voice_id)
    params = _check_params(voice, body.params)
    if voice.source == "api" and not body.consent:
        raise _consent_error(voice, body.text)
    item = _item(voice, body.text.strip(), params)
    hit = previews.read_result(item["fingerprint"])
    if hit is not None:
        return PreviewOut(state="ready", media=media.ref("voice-previews", f"{item['fingerprint']}.wav"))
    job = _start([item], f"Nghe thử {voice.name}", item["fingerprint"], needs_gpu=previews.is_local(voice))
    return PreviewOut(state="job", job_id=job)


@router.post("/compare", response_model=CompareOut, summary="Compare two to four voices on one text")
def compare(body: CompareIn) -> CompareOut:
    if len(set(body.voice_ids)) != len(body.voice_ids):
        raise StudioError(422, "duplicate_voice", "Mỗi giọng chỉ chọn một lần.")
    voices = [_voice(v) for v in body.voice_ids]
    if any(v.source == "api" for v in voices) and not body.consent:
        raise _consent_error(next(v for v in voices if v.source == "api"), body.text)
    items = [_item(v, body.text.strip(), {}) for v in voices]
    key = "compare:" + ",".join(i["fingerprint"] for i in items)
    # Local voices need the GPU environment, cloud voices never run there: one clean job each.
    local_items = [i for i, v in zip(items, voices) if previews.is_local(v)]
    cloud_items = [i for i, v in zip(items, voices) if not previews.is_local(v)]
    job_ids: list[str] = []
    if local_items:
        job_ids.append(_start(local_items, "So sánh giọng trên máy", key + ":local", needs_gpu=True))
    if cloud_items:
        job_ids.append(_start(cloud_items, "So sánh giọng dịch vụ", key + ":cloud", needs_gpu=False))
    return CompareOut(state="job", job_id=job_ids[0], job_ids=job_ids)


_ACTIVE = ("queued", "running")


def _combine(states: list[str]) -> str:
    if any(s in _ACTIVE for s in states):
        return "running"
    for worst in ("failed", "interrupted", "cancelled"):
        if worst in states:
            return worst
    return "done"


@router.get("/compare/results", response_model=CompareResultsOut,
            summary="One result for the jobs of one comparison")
def compare_results(jobs: str = Query(min_length=1, max_length=400)) -> CompareResultsOut:
    job_ids = [j for j in jobs.split(",") if j]
    if not job_ids or len(job_ids) > 2:
        raise StudioError(422, "bad_jobs", "Cần một đến hai lượt so sánh.")
    states, results = [], []
    for job_id in job_ids:
        part = preview_job(job_id)
        states.append(part.state)
        results.extend(part.results)
    return CompareResultsOut(state=_combine(states), results=results,
                             error="Một số giọng chưa tạo được." if any(r.error for r in results) else "")


@router.get("/previews/{job_id}", response_model=PreviewJobOut, summary="Results of a preview or comparison")
def preview_job(job_id: str) -> PreviewJobOut:
    folder = _folder_of(job_id)
    state = background.derive_state(folder)
    record = background.read_record(folder)
    facts = record.get("facts", {})
    fingerprints = json.loads(facts.get("fingerprints", "[]"))
    asked = json.loads(facts.get("voices", "[]")) or [["", ""]] * len(fingerprints)
    results: list[PreviewResult] = []
    for fp, (voice_id, voice_name) in zip(fingerprints, asked):
        meta = previews.read_result(fp)
        if meta is None:
            failed = state in ("failed", "cancelled", "interrupted", "done")
            results.append(PreviewResult(voice_id=voice_id, name=voice_name, error=(
                "Không tạo được giọng nghe thử. Kiểm tra giọng và thử lại." if failed else "")))
            continue
        results.append(PreviewResult(
            voice_id=meta.get("voice_id", ""), name=meta.get("voice_name", ""),
            media=media.ref("voice-previews", f"{fp}.wav"),
            seconds=meta.get("seconds"), similarity=meta.get("similarity"),
        ))
    error = "Một số giọng chưa tạo được." if any(r.error for r in results) else ""
    return PreviewJobOut(job_id=job_id, state=state, results=results, error=error)


# --- C. profiles and references -----------------------------------------------------------

class SampleIn(BaseModel):
    upload_id: str = Field(min_length=1, max_length=80)
    start: float = Field(0.0, ge=0, le=86400)
    duration: float = Field(8.0, ge=3, le=12)


class SampleOut(BaseModel):
    sample_id: str
    seconds: float
    media: MediaRef


class ProfileIn(BaseModel):
    upload_id: str | None = Field(None, max_length=80)
    sample_id: str | None = Field(None, max_length=40)
    start: float = Field(0.0, ge=0, le=86400)
    duration: float = Field(8.0, ge=3, le=12)
    name: str = Field(min_length=1, max_length=48)
    transcript: str = Field(min_length=1, max_length=600)
    rights: bool


class EngineVoice(BaseModel):
    voice_id: str
    engine: str


class ProfileOut(BaseModel):
    key: str
    name: str
    engines: list[EngineVoice]
    can_delete: bool = False


class ProfilesOut(BaseModel):
    items: list[ProfileOut]
    can_delete: bool = Field(False, description="vn/profiles.py has no delete; always false")
    can_rename: bool = Field(False, description="vn/profiles.py has no rename; always false")


class ReferenceOut(ProfileOut):
    kind: Literal["audio_reference"] = "audio_reference"
    transcript: str = ""
    can_speak: bool
    reason: str = ""


class ReferencesOut(BaseModel):
    items: list[ReferenceOut]


@router.get("/profiles", response_model=ProfilesOut, summary="Saved voice profiles on this machine")
def list_profiles() -> ProfilesOut:
    return ProfilesOut(items=[ProfileOut(**row) for row in voice_profiles.list_profiles()])


@router.post("/profiles/sample", response_model=SampleOut, summary="Cut a reference sample from an upload")
def cut_sample(body: SampleIn) -> SampleOut:
    source = uploads.resolve_upload(body.upload_id, "voice_reference")
    info = voice_profiles.cut_sample(source, body.start, body.duration)
    return SampleOut(sample_id=info["sample_id"], seconds=info["seconds"],
                     media=media.ref("voice-samples", f"{info['sample_id']}.wav"))


@router.post("/profiles", response_model=ProfileOut, status_code=201, summary="Save a voice profile")
def save_profile(body: ProfileIn) -> ProfileOut:
    if not body.rights:
        raise StudioError(422, "rights_required", "Cần xác nhận bạn có quyền dùng giọng này làm mẫu.")
    if bool(body.upload_id) == bool(body.sample_id):
        raise StudioError(422, "one_source", "Chọn đúng một nguồn: tệp đã tải lên hoặc mẫu đã cắt.")
    if body.upload_id:
        sample = voice_profiles.sample_path(voice_profiles_sample_id(body))
    else:
        sample = voice_profiles.sample_path(body.sample_id or "")
    key = voice_profiles.save_profile(sample, body.name, body.transcript)
    row = next((r for r in voice_profiles.list_profiles() if r["key"] == key), None)
    if row is None:
        raise StudioError(500, "profile_missing", "Đã lưu nhưng không đọc lại được hồ sơ.")
    return ProfileOut(**row)


def voice_profiles_sample_id(body: ProfileIn) -> str:
    """Upload → sample: the same cut as POST /profiles/sample, kept on disk for the save."""
    source = uploads.resolve_upload(body.upload_id or "", "voice_reference")
    return voice_profiles.cut_sample(source, body.start, body.duration)["sample_id"]


@router.get("/references", response_model=ReferencesOut, summary="Profiles as audio references")
def references() -> ReferencesOut:
    return ReferencesOut(items=[ReferenceOut(**row) for row in voice_profiles.references()])
