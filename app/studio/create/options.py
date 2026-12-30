"""What this machine can make, read from the same probes as the System page.

Readiness here is measured, never guessed. A style is ``wired`` only when an adapter in
``quick.ENGINES`` can really start it. Every reason names ONE thing to fix and carries the settings link to it.
"""

from __future__ import annotations

from app.studio import system as system_service
from app.studio.creative import writers as writers_service
from app.studio.create.rules import BATCH_STYLES, Readiness
from app.studio.settings.links import settings_link


HOME_MAX_COUNT = 10


def _caps() -> dict[str, str]:
    """capability id → state (ready | missing | unknown)."""
    return {item.id: item.state for item in system_service.capabilities()}


# What a person sees for each capability id. Never the raw id.
CAPABILITY_NAMES = {
    "ffmpeg": "FFmpeg (công cụ dựng video)",
    "vieneu": "giọng đọc tiếng Việt VieNeu",
    "ollama": "Ollama (viết kịch bản trên máy)",
    "writer": "bộ viết kịch bản",
}
FFMPEG_SETTINGS = settings_link("studio")
VOICE_SETTINGS = settings_link("tts")
WRITER_SETTINGS = settings_link("llm")


def _ffmpeg_ready(caps: dict[str, str]) -> Readiness:
    if caps.get("ffmpeg") == "ready":
        return Readiness(True, True)
    return Readiness(False, True, "Chưa cài FFmpeg (công cụ dựng video).", FFMPEG_SETTINGS)


def free_stock_source() -> tuple[str, str] | None:
    """The first stock source that is free (no paid charge) and has its key set: (provider id, label)."""
    from app.providers.material.registry import MATERIAL_PROVIDER_REGISTRY, VIDEO_SOURCE_GROUPS
    from app.studio.classic.catalogue import _paid_modes
    from webui.settings.provider_readiness import configured_material_providers

    from app.config import config

    configured: set[str] = set()
    for providers in configured_material_providers(config.app, VIDEO_SOURCE_GROUPS).values():
        configured.update(providers)
    paid = _paid_modes()
    for spec in MATERIAL_PROVIDER_REGISTRY:
        if spec.group == "stock_video" and spec.provider_id not in paid and spec.provider_id in configured:
            return spec.provider_id, spec.default_label
    return None


def first_free_stock_without_key() -> tuple[str, str] | None:
    """The first free stock source (for the settings link that adds its key)."""
    from app.providers.material.registry import MATERIAL_PROVIDER_REGISTRY
    from app.studio.classic.catalogue import _paid_modes

    paid = _paid_modes()
    for spec in MATERIAL_PROVIDER_REGISTRY:
        if spec.group == "stock_video" and spec.provider_id not in paid:
            return spec.provider_id, spec.default_label
    return None


def _stock_ready(ffmpeg: Readiness) -> Readiness:
    if not ffmpeg.ready:
        return ffmpeg
    if free_stock_source() is not None:
        return Readiness(True, True)
    first = first_free_stock_without_key()
    provider = first[0] if first else None
    label = first[1] if first else "kho video"
    return Readiness(
        False, True,
        f"Chưa có khóa cho {label}, nguồn video miễn phí.",
        settings_link("material", provider or ""),
    )


def readiness() -> dict[str, Readiness]:
    from app.studio.create import quick

    caps = _caps()
    ffmpeg = _ffmpeg_ready(caps)
    voice_ok = caps.get("vieneu") == "ready"
    voice = Readiness(
        voice_ok, True,
        "" if voice_ok else "Chưa cài giọng đọc tiếng Việt VieNeu.",
        None if voice_ok else VOICE_SETTINGS,
    )
    writer = writers_service.readiness()
    wired = {key: adapter is not None for key, adapter in quick.ENGINES.items()}
    local = _combine(ffmpeg, voice)
    creative_ready = _combine(ffmpeg, Readiness(
        writer.ready, True, "" if writer.ready else (writer.missing or "Chưa có bộ viết kịch bản."), WRITER_SETTINGS,
    ))
    return {
        "local": _with_wired(local, wired.get("local", False)),
        "review": _with_wired(local, wired.get("review", False)),
        "creative": _with_wired(creative_ready, wired.get("creative", False)),
        "sitcom": _with_wired(_sitcom_ready(), wired.get("sitcom", False)),
        "stock": _with_wired(_stock_ready(ffmpeg), wired.get("stock", False)),
    }


def _sitcom_ready() -> Readiness:
    """The same four checks the sitcom engine runs before it starts (first failing one is the one to fix)."""
    from app.studio.cartoons import sitcom

    for check in (sitcom.ollama_check(), sitcom.voice_check(), sitcom.gpu_check(), sitcom.ffmpeg_check()):
        if not check.ok:
            return Readiness(False, True, check.reason, settings_link("studio"))
    return Readiness(True, True)


def _combine(*items: Readiness) -> Readiness:
    for item in items:
        if not item.ready:
            return Readiness(False, True, item.reason, item.settings)
    return Readiness(True, True)


def _with_wired(item: Readiness, wired: bool) -> Readiness:
    return Readiness(item.ready, wired, item.reason, item.settings)


STYLE_INFO: dict[str, dict] = {
    "auto": {"label": "Tự động", "line": "Chọn kiểu phù hợp nhất với máy này và chủ đề của bạn."},
    "local": {"label": "Studio Việt", "line": "Giọng Việt, cảnh lấy từ thư viện trên máy. Tối đa 60 giây."},
    "review": {"label": "Review phim", "line": "Như Studio Việt, nhịp đọc bám theo lời và chọn lại lượt đọc theo nhịp."},
    "creative": {"label": "Phim hoạt hình AI", "line": "Viết kịch bản và dựng phim hoạt hình ngắn."},
    "sitcom": {"label": "Hoạt hình ba nhân vật", "line": "Tình huống sitcom với ba nhân vật cố định."},
    "stock": {"label": "Video từ kho mạng", "line": "Cảnh lấy từ kho video miễn phí, lời đọc tiếng Việt."},
}


def auto_state(ready: dict[str, Readiness]) -> tuple[str, str]:
    usable = [k for k in ("creative", "local", "stock") if ready[k].ready and ready[k].wired]
    if usable:
        return "ready", ""
    blocker = ready["local"] if not ready["local"].ready else ready["stock"]
    return "missing", blocker.reason


def options() -> list[dict]:
    ready = readiness()
    out = []
    for key, info in STYLE_INFO.items():
        if key == "auto":
            state, reason = auto_state(ready)
            settings = None if state == "ready" else (ready["local"].settings or None)
        else:
            r = ready[key]
            state = "ready" if (r.ready and r.wired) else "missing"
            reason = r.reason if not r.ready else ""
            settings = None if state == "ready" else r.settings
        max_count = 50 if key == "creative" else 10 if key in BATCH_STYLES else 1
        out.append({
            "style": key,
            "label": info["label"],
            "line": info["line"],
            "state": state,
            "reason": reason,
            "settings": settings,
            "seconds": {"min": 10 if key in ("local", "review") else 15,
                        "max": 60 if key in ("local", "review") else 90, "step": 5},
            "ratios": ["9:16", "16:9"] if key in ("local", "review", "sitcom", "stock") else ["9:16", "16:9", "1:1"],
            "max_count": max_count,
            "home_max_count": min(HOME_MAX_COUNT, max_count),
            "accepts_script": key in ("local", "review"),
            "may_charge": key == "creative" and bool(writers_service.readiness().paid),
        })
    return out
