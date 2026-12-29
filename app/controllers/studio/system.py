"""Machine capabilities, live status and the library controls.

    GET  /api/v1/studio/system/health        backend health (kept)
    GET  /api/v1/studio/system/capabilities  what this machine can do (cached 30 s, refresh=1)
    GET  /api/v1/studio/system/status        GPU load, disk space, library, heavy job
    Library pause and rescan live in controllers/studio/library.py (POST .../library/worker).
"""

import os

from fastapi import Query
from pydantic import BaseModel, Field

from app.controllers.studio import failed, new_router
from app.studio import system as service

router = new_router("system")


class Health(BaseModel):
    ok: bool
    version: str
    failed_routes: dict[str, str] = Field({}, description="Route module → exception name")
    instance_id: str = Field("", description="Which launcher start this server belongs to; empty without the launcher")


class CapabilityOut(BaseModel):
    id: str
    label: str
    state: str = Field(description="ready | missing | unknown")
    detail: str
    hint: str = ""
    settings: str | None = Field(None, description="Relative link to the settings place, when one exists")


class Capabilities(BaseModel):
    items: list[CapabilityOut]
    checked_at: float = Field(description="Seconds since 1970 when the probes last ran")


class GpuStatus(BaseModel):
    name: str
    load_percent: int | None
    vram_used_mb: int
    vram_total_mb: int


class DiskStatus(BaseModel):
    label: str
    free_gb: float
    total_gb: float
    low: bool


class LibraryStatus(BaseModel):
    status: str
    paused: bool
    pending: int


class SystemStatus(BaseModel):
    gpu: GpuStatus | None
    disks: list[DiskStatus]
    library: LibraryStatus
    heavy_job_running: bool


class UpdateNotice(BaseModel):
    version: str
    url: str


class Notices(BaseModel):
    """What the shell shows on every page. Data only: the words are the interface's."""

    low_disks: list[DiskStatus] = Field(description="Disks under the warning limit of the old page (30 GB)")
    update: UpdateNotice | None = Field(None, description="A newer release; None while the check runs, fails or finds none")


@router.get("/health", response_model=Health, summary="Backend health")
def health() -> Health:
    try:
        from app import __version__ as version
    except ImportError:
        version = "unknown"
    return Health(ok=True, version=str(version), failed_routes=dict(failed), instance_id=os.environ.get("MPT_STUDIO_INSTANCE", ""))


@router.get("/capabilities", response_model=Capabilities, operation_id="studio_system_capabilities",
            summary="What this machine can run, in plain words")
def capabilities(refresh: int = Query(0, ge=0, le=1)) -> Capabilities:
    import time

    items = service.capabilities(refresh=bool(refresh))
    return Capabilities(
        items=[CapabilityOut(id=i.id, label=i.label, state=i.state, detail=i.detail,
                             hint=i.hint, settings=i.settings) for i in items],
        checked_at=time.time(),
    )


@router.get("/status", response_model=SystemStatus, operation_id="studio_system_status",
            summary="GPU load, disk space, library and background work")
def status() -> SystemStatus:
    data = service.status()
    return SystemStatus(
        gpu=GpuStatus(**data["gpu"]) if data["gpu"] else None,
        disks=[DiskStatus(**d) for d in data["disks"]],
        library=LibraryStatus(**data["library"]),
        heavy_job_running=data["heavy_job_running"],
    )


@router.get("/notices", response_model=Notices, operation_id="studio_system_notices",
            summary="Low disk space and a newer release")
def notices() -> Notices:
    from app.config import config
    from app.services import version_checker

    # Same check as the old page: in the background, at most every 12 hours, silent when it fails.
    found = version_checker.poll_available_update(config.project_version)
    return Notices(
        low_disks=[DiskStatus(**d) for d in service.disks() if d["low"]],
        update=UpdateNotice(version=found.available_version, url=version_checker.LATEST_RELEASE_PAGE_URL)
        if found.available_version else None,
    )
