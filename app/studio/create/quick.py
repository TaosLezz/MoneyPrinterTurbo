"""Start a plan. Each style goes through its own engine's start function (an adapter).

Every adapter takes one ``Start`` and returns ``{job_ids, project_id, batch_id}``. A style with no
adapter (``None``) never fakes a start: the plan already lists it as a blocking problem.

Idempotency is persisted (``storage/studio/create/quick_starts.json``), so a double click, a reload or
a server restart during the start never starts the same video twice.
"""

from __future__ import annotations

import hashlib
import json
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from app.studio.create import local as local_service
from app.studio.create.models import StartIn
from app.studio.create.rules import Problem, VoicePick
from app.studio.cartoons.sitcom import SitcomStart
from app.studio.cartoons.sitcom import start as sitcom_start
from app.studio.creative import requests as creative_requests
from app.studio.errors import StudioError
from app.studio.jobs import make_id
from app.studio.settings.links import settings_link

VN_VOICE_SETTINGS = settings_link("tts")
# Free Edge voice used by the classic engine when the person keeps "Tự động" for a stock video.
STOCK_VOICE = "vi-VN-HoaiMyNeural-Female"
STARTING_STALE_SECONDS = 90


@dataclass(frozen=True)
class Start:
    topic: str
    script: str
    seconds: int
    ratio: str
    count: int
    consent: bool
    voice_id: str
    key: str  # the idempotency key of this attempt, already namespaced by the adapter


def _key(raw: str, engine: str) -> str:
    """Engines want 8–80 safe characters; the same request always gets the same key."""
    digest = hashlib.sha256(f"{engine}:{raw}".encode("utf-8")).hexdigest()[:40]
    return f"home-{engine}-{digest}"


# --- Studio Việt voices ------------------------------------------------------------

def vn_labels() -> dict[str, str]:
    """Voice id → name, the same list the old Studio Việt page offered (presets, V3 Turbo, own profiles)."""
    labels: dict[str, str] = {}
    try:
        from vn.paths import WORK
        from vn import profiles
        from vn.studio import TURBO_VOICES, turbo_ready
    except Exception:  # noqa: BLE001 - an optional engine must not break the page
        return labels
    voices_file = WORK / "model" / "voices.json"
    try:
        presets = json.loads(voices_file.read_text("utf8"))["presets"] if voices_file.is_file() else {}
    except (OSError, ValueError, KeyError, TypeError):
        presets = {}
    for key in ("Ly", "Ngoc", "Doan", "Binh", "Tuyen", "Vinh"):
        if key in presets:
            labels[key] = str(presets[key].get("description") or key)
    if turbo_ready():
        labels.update(TURBO_VOICES)
    try:
        labels.update(profiles.labels())
    except (OSError, ValueError):
        pass
    return labels


def _default_vn_voice(review: bool, labels: dict[str, str]) -> str | None:
    from vn.studio import default_voice

    chosen = default_voice(review, labels)
    if chosen in labels:
        return chosen
    return next(iter(labels), None)


def pick_vn_voice(topic: str, voice: str, review: bool) -> VoicePick:
    """``auto``: the recommended voice for this topic (trends), else the default voice, else the first installed one."""
    labels = vn_labels()
    no_voice = VoicePick(problem=Problem("Chưa cài giọng đọc tiếng Việt nào trên máy này.", VN_VOICE_SETTINGS))
    if not labels:
        return no_voice
    if voice in ("", "auto", "trending"):
        how = "trending"
        chosen = None
        try:
            from vn import trends

            chosen = trends.recommend(topic, labels)
        except Exception:  # noqa: BLE001 - the recommendation is a nicety; the default still works
            chosen = None
        if chosen not in labels:
            how = "default"
            chosen = _default_vn_voice(review, labels)
        if chosen is None:
            return no_voice
        return VoicePick(id=chosen, name=labels[chosen], how=how)
    if voice not in labels:
        return VoicePick(problem=Problem("Giọng này không còn trên máy. Chọn giọng khác.", VN_VOICE_SETTINGS))
    return VoicePick(id=voice, name=labels[voice], how="chosen")


def pick_stock_voice(voice: str) -> VoicePick:
    if voice in ("", "auto"):
        return VoicePick(id=STOCK_VOICE, name="Hoài My (nữ, giọng Edge)", how="default")
    return VoicePick(id=voice, name=voice, how="chosen")


# --- adapters ----------------------------------------------------------------------

def _start_creative(start: Start) -> dict:
    if start.count > 1:
        from app.studio import batches

        detail = batches.create(batches.BatchIn(
            engine="creative", topic=start.topic, consent=start.consent, auto=True,
            options=batches.BatchOptions(count=start.count, seconds=start.seconds,
                                         aspect_ratio=start.ratio, style=""),
        ))
        return {"job_ids": [], "project_id": None, "batch_id": detail.id}
    body = creative_requests.RequestIn(
        topic=start.topic, count=1, seconds=start.seconds, aspect_ratio=start.ratio,
        style="", build=True, consent=start.consent,
    )
    detail = creative_requests.create(body)
    # The queue entry is the request itself; its films are children (parent_id) and become projects when built.
    return {"job_ids": [make_id("creative-request", detail.id)], "project_id": None, "batch_id": None}


def _batch(start: Start, engine: str, voice: str = "") -> dict:
    """Several videos: one batch whose ideas the app's writer writes first (the person types them if no writer)."""
    from app.studio import batches

    try:
        detail = batches.create(batches.BatchIn(
            engine=engine, topic=start.topic, auto=True, write_ideas=True, consent=start.consent,
            voice=voice, options=batches.BatchOptions(count=start.count, seconds=start.seconds,
                                                      aspect_ratio=start.ratio, style=""),
            idempotency_key=_key(start.key, f"{engine}-batch"),
        ))
    except StudioError as exc:
        if exc.code == "not_ready":
            raise StudioError(409, "ideas_needed", "Nhiều video cần ý tưởng. Chưa có AI viết ý tưởng sẵn sàng.",
                              "Mở Tạo lô, gõ ý tưởng cho từng video rồi dựng.") from exc
        raise
    return {"job_ids": [], "project_id": None, "batch_id": detail.id}


def _start_local(start: Start, *, review: bool = False) -> dict:
    if not start.voice_id:
        raise StudioError(409, "not_ready", "Chưa chọn giọng đọc.", "Mở danh sách giọng rồi chọn một giọng.")
    if start.count > 1 and not review:
        return _batch(start, "local", voice=start.voice_id)
    body = StartIn(
        topic=start.topic, voice=start.voice_id, seconds=start.seconds,
        style="review" if review else "standard",
        script=start.script.strip() or None,
        idempotency_key=_key(start.key, "review" if review else "local"),
    )
    run = local_service.start(body)
    return {"job_ids": [make_id("vietnamese", run.run_id)], "project_id": None, "batch_id": None}


def _start_review(start: Start) -> dict:
    return _start_local(start, review=True)


def _start_stock(start: Start) -> dict:
    from app.controllers.studio import classic as classic_controller
    from app.models.schema import VideoAspect
    from app.studio.create.options import free_stock_source
    from app.studio.classic import admission
    from app.studio.classic.models import ClassicVideoRequest

    if start.count > 1:
        return _batch(start, "classic", voice=start.voice_id or STOCK_VOICE)
    source = free_stock_source()
    if source is None:
        raise StudioError(409, "not_ready", "Chưa có nguồn video miễn phí nào có khóa.",
                          "Mở Cài đặt › Video và thêm khóa cho một nguồn miễn phí.")
    params = ClassicVideoRequest(
        video_subject=start.topic,
        video_script="",  # the configured LLM writes the script from the topic
        video_language="vi",
        video_source=source[0],
        video_aspect=VideoAspect(start.ratio),
        voice_name=start.voice_id or STOCK_VOICE,
        video_count=1,
    )
    checked = admission.check(params)
    if checked.consents and not start.consent:
        raise StudioError(409, "consent_required", "Cần đồng ý chi phí của dịch vụ viết kịch bản trước khi tạo video.",
                          "Đánh dấu đồng ý rồi bấm tạo lại.")
    consents = [{"id": c.flag, "signature": checked.signature} for c in checked.consents]
    out = classic_controller.generate(classic_controller.GenerateIn(
        params=params, signature=checked.signature, consents=[c["id"] for c in consents]))
    return {"job_ids": [make_id("classic", out.task_id)], "project_id": None, "batch_id": None}


def _start_sitcom(start: Start) -> dict:
    if start.count > 1:
        return _batch(start, "sitcom")
    job = sitcom_start(SitcomStart(topic=start.topic, idempotency_key=_key(start.key, "sitcom")))
    return {"job_ids": [job.id], "project_id": None, "batch_id": None}


ENGINES: dict[str, Callable[[Start], dict] | None] = {
    "creative": _start_creative,
    "local": _start_local,
    "review": _start_review,
    "sitcom": _start_sitcom,
    "stock": _start_stock,
}


# --- persisted claim ---------------------------------------------------------------

_LOCK = threading.Lock()


def _store_path() -> Path:
    from app.paths import storage_root

    return storage_root() / "studio" / "create" / "quick_starts.json"


def _load() -> dict:
    path = _store_path()
    if not path.is_file():
        return {}
    try:
        return json.loads(path.read_text("utf8"))
    except (OSError, ValueError):
        return {}


def _save(data: dict) -> None:
    path = _store_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f"{path.name}.{time.time_ns()}.tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    temp.replace(path)


def fingerprint(payload: dict) -> str:
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def claim(key: str, digest: str, now: float | None = None) -> dict | None:
    """Reserve ``key`` for one start. Returns the stored result for a replay (None = you may start).

    Raises StudioError for a conflict (same key, other request) or a start still running.
    """
    now = time.time() if now is None else now
    with _LOCK:
        records = _load()
        seen = records.get(key)
        if seen:
            if seen.get("fingerprint") != digest:
                raise StudioError(409, "idempotency_conflict", "Mã yêu cầu này đã dùng cho một video khác.",
                                  "Tạo lại yêu cầu với mã mới.")
            if seen.get("state") == "done":
                return seen["result"]
            if now - float(seen.get("at", 0)) < STARTING_STALE_SECONDS:
                raise StudioError(409, "already_starting", "Video này đang được tạo.",
                                  "Mở Hàng đợi để xem tiến trình, không cần bấm lại.")
        records[key] = {"fingerprint": digest, "state": "starting", "at": now}
        _save(records)
    return None


def finish(key: str, result: dict | None) -> None:
    with _LOCK:
        records = _load()
        if result is None:
            records.pop(key, None)
        else:
            records[key] = {"fingerprint": records.get(key, {}).get("fingerprint", ""), "state": "done",
                            "result": result, "at": time.time()}
        _save(records)
