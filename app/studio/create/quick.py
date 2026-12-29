"""Start a plan. Each style goes through its own engine's start function (an adapter).

An adapter is ``None`` when the engine has no start function in this build. Such a style
never fakes a start: the plan already lists it as a blocking problem.
Every adapter takes the same keyword arguments and returns ``{job_ids, project_id, batch_id}``.
"""

from __future__ import annotations

from typing import Callable

from app.studio.create import local as local_service
from app.studio.cartoons.sitcom import SitcomStart
from app.studio.cartoons.sitcom import start as sitcom_start
from app.studio.create.models import StartIn
from app.studio.creative import requests as creative_requests
from app.studio.errors import StudioError


def _start_creative(*, topic: str, seconds: int, ratio: str, count: int, consent: bool,
                    voice: str, idempotency_key: str) -> dict:
    body = creative_requests.RequestIn(
        topic=topic, count=count, seconds=seconds, aspect_ratio=ratio, style="", build=False, consent=consent,
    )
    detail = creative_requests.create(body)
    return {
        "job_ids": [detail.job_id] if detail.job_id else [],
        "project_id": detail.id,
        "batch_id": None,
    }


def _start_local(*, topic: str, seconds: int, ratio: str, count: int, consent: bool,
                 voice: str, idempotency_key: str) -> dict:
    if voice in ("", "auto"):
        raise StudioError(409, "not_ready", "Chọn một giọng đọc cụ thể cho Studio Việt.",
                          "Mở Giọng nói, chọn giọng rồi tạo lại.")
    body = StartIn(
        topic=topic, voice=voice, seconds=seconds,
        idempotency_key=_key(idempotency_key, "local"),
    )
    run = local_service.start(body)
    return {"job_ids": [f"local:{run.run_id}"], "project_id": None, "batch_id": None}


def _start_sitcom(*, topic: str, seconds: int, ratio: str, count: int, consent: bool,
                  voice: str, idempotency_key: str) -> dict:
    job = sitcom_start(SitcomStart(topic=topic, idempotency_key=_key(idempotency_key, "sitcom")))
    return {"job_ids": [job.id], "project_id": None, "batch_id": None}


def _key(raw: str, engine: str) -> str:
    """Engines want 8–80 safe characters; the same request always gets the same key."""
    import hashlib

    digest = hashlib.sha256(f"{engine}:{raw}".encode("utf-8")).hexdigest()[:40]
    return f"home-{engine}-{digest}"


ENGINES: dict[str, Callable[..., dict] | None] = {
    "creative": _start_creative,
    "local": _start_local,
    "review": None,
    "sitcom": _start_sitcom,
    "stock": None,
}
