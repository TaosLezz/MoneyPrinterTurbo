"""What this machine can make, read from the same probes as the System page.

Readiness here is measured, never guessed. A style is ``wired`` only when an adapter in
``ENGINES`` can really start it; a style that is not wired says so honestly.
"""

from __future__ import annotations

from app.studio import system as system_service
from app.studio.creative import writers as writers_service
from app.studio.create.rules import Readiness
from app.studio.settings.links import settings_link


def _caps() -> dict[str, str]:
    """capability id → state (ready | missing | unknown)."""
    return {item.id: item.state for item in system_service.capabilities()}


# What a person sees for each capability id. Never the raw id.
CAPABILITY_NAMES = {
    "ffmpeg": "FFmpeg (công cụ dựng video)",
    "vieneu": "giọng đọc VieNeu",
    "ollama": "Ollama (viết kịch bản trên máy)",
    "writer": "bộ viết kịch bản",
}
SETTINGS_FOR = {"local": settings_link("tts"), "review": settings_link("tts"), "creative": settings_link("llm"),
                "sitcom": settings_link("llm"), "stock": settings_link("material")}


def _ready(caps: dict[str, str], *ids: str) -> tuple[bool, str]:
    missing = [CAPABILITY_NAMES.get(i, "một thành phần cần thiết") for i in ids if caps.get(i) != "ready"]
    if not missing:
        return True, ""
    return False, "Chưa cài " + ", ".join(missing) + "."


def start_adapters_wired() -> dict[str, bool]:
    from app.studio.create import quick

    return {key: adapter is not None for key, adapter in quick.ENGINES.items()}


def readiness() -> dict[str, Readiness]:
    caps = _caps()
    ffmpeg_ok, ffmpeg_reason = _ready(caps, "ffmpeg")
    voice_ok, voice_reason = _ready(caps, "vieneu")
    writer = writers_service.readiness()
    wired = start_adapters_wired()
    local_ok = ffmpeg_ok and voice_ok
    return {
        "local": Readiness(local_ok, wired.get("local", False), ffmpeg_reason or voice_reason),
        "review": Readiness(local_ok, wired.get("local", False), ffmpeg_reason or voice_reason),
        "creative": Readiness(
            ffmpeg_ok and writer.ready, wired.get("creative", False),
            ffmpeg_reason or (writer.missing or "Chưa có bộ viết kịch bản."),
        ),
        "sitcom": Readiness(ffmpeg_ok, wired.get("sitcom", False), ffmpeg_reason),
        "stock": Readiness(ffmpeg_ok, wired.get("stock", False), ffmpeg_reason),
    }


STYLE_INFO: dict[str, dict] = {
    "auto": {"label": "Tự động", "line": "Chọn kiểu phù hợp nhất với máy này và chủ đề của bạn."},
    "local": {"label": "Video tư liệu", "line": "Giọng đọc tiếng Việt, cảnh B-roll lấy từ máy của bạn. Tối đa 60 giây."},
    "review": {"label": "Review phim", "line": "Như Studio Việt, nhịp đọc bám theo lời và chọn lại lượt đọc theo nhịp."},
    "creative": {"label": "Phim hoạt hình AI", "line": "Creative Engine: viết kịch bản và dựng phim hoạt hình ngắn."},
    "sitcom": {"label": "Hoạt hình ba nhân vật", "line": "Tình huống sitcom với ba nhân vật cố định."},
    "stock": {"label": "Video tư liệu từ kho mạng", "line": "Cảnh lấy từ kho video và ảnh trên mạng."},
}


def options() -> list[dict]:
    ready = readiness()
    out = []
    for key, info in STYLE_INFO.items():
        if key == "auto":
            usable = [k for k in ("creative", "local") if ready[k].ready and ready[k].wired]
            state = "ready" if usable else "missing"
            reason = "" if usable else "Chưa có kiểu nào sẵn sàng để tự chọn."
        else:
            r = ready[key]
            state = "ready" if (r.ready and r.wired) else "missing"
            reason = r.reason if not r.ready else ("" if r.wired else "Kiểu này chưa dựng được trong bản này.")
        out.append({
            "style": key,
            "label": info["label"],
            "line": info["line"],
            "state": state,
            "reason": reason,
            "settings": SETTINGS_FOR.get(key) if state != "ready" else None,
            "seconds": {"min": 10 if key in ("local", "review") else 15,
                        "max": 60 if key in ("local", "review") else 90, "step": 5},
            "ratios": ["9:16", "16:9"] if key in ("local", "review", "sitcom", "stock") else ["9:16", "16:9", "1:1"],
            "max_count": 10 if key == "creative" else 1,
            "accepts_script": key in ("local", "review", "sitcom"),
            "may_charge": key == "creative" and bool(writers_service.readiness().paid),
        })
    return out
