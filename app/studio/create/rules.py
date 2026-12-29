"""The documented rules of the Home page. No I/O here: every input is passed in, so the
rules can be tested without any engine installed.

Rule order for ``style="auto"``:
1. Phim hoạt hình AI (Creative Engine) when it is ready and wired. It writes films itself and
   handles several videos natively.
2. Studio Việt (B-roll on this machine) when it is ready and wired.
3. Otherwise there is no style to start: the plan lists what is missing.
"""

from __future__ import annotations

from dataclasses import dataclass, field

SECONDS_MIN, SECONDS_MAX, SECONDS_STEP = 15, 90, 5
RATIOS = ("9:16", "16:9", "1:1")
# Studio Việt renders landscape and portrait only.
LOCAL_RATIOS = ("9:16", "16:9")
LOCAL_SECONDS_MAX = 60
STYLES = ("auto", "local", "review", "creative", "sitcom", "stock")


@dataclass(frozen=True)
class Readiness:
    ready: bool
    wired: bool  # a start function exists for this style
    reason: str = ""


@dataclass
class Plan:
    style: str
    engine: str
    reason: str
    seconds: int
    ratio: str
    count: int
    adjustments: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)


def round_seconds(seconds: int) -> int:
    clamped = min(SECONDS_MAX, max(SECONDS_MIN, seconds))
    return int(round(clamped / SECONDS_STEP) * SECONDS_STEP) if clamped % SECONDS_STEP else clamped


def choose_auto(ready: dict[str, Readiness]) -> str | None:
    if ready["creative"].ready and ready["creative"].wired:
        return "creative"
    if ready["local"].ready and ready["local"].wired:
        return "local"
    return None


def make_plan(
    style: str,
    seconds: int,
    ratio: str,
    count: int,
    ready: dict[str, Readiness],
) -> Plan:
    """One plan for one request. Adjustments say what changed; problems block the start."""
    adjustments: list[str] = []
    warnings: list[str] = []
    problems: list[str] = []

    chosen = style
    if style == "auto":
        chosen = choose_auto(ready) or "auto"
    engine_style = {"review": "local"}.get(chosen, chosen)

    rounded = round_seconds(seconds)
    if engine_style == "local" and rounded > LOCAL_SECONDS_MAX:
        rounded = LOCAL_SECONDS_MAX
        adjustments.append(f"Studio Việt làm tối đa {LOCAL_SECONDS_MAX} giây mỗi video.")
    if rounded != seconds and rounded == round_seconds(seconds):
        adjustments.append(f"Thời lượng làm tròn thành {rounded} giây (bước {SECONDS_STEP} giây).")

    used_ratio = ratio
    if engine_style == "local" and ratio not in LOCAL_RATIOS:
        used_ratio = "9:16"
        adjustments.append("Studio Việt chỉ làm video ngang hoặc dọc, nên dùng tỷ lệ 9:16.")
    if engine_style == "creative" and ratio not in RATIOS:
        used_ratio = "9:16"

    used_count = count
    if engine_style != "creative" and count > 1:
        warnings.append("Nhiều video cùng lúc cho kiểu này sẽ có ở bước sau. Hiện chỉ làm 1 video.")
        used_count = 1

    if chosen == "auto":
        problems.append("Chưa có kiểu nào sẵn sàng trên máy này để bắt đầu.")
        reason = "Không có kiểu nào sẵn sàng."
        engine = "none"
    else:
        info = ready.get(chosen)
        if info is None:
            problems.append("Kiểu này không có trên máy này.")
            reason = "Kiểu này không có."
            engine = "none"
        else:
            if not info.ready:
                problems.append(info.reason or "Kiểu này chưa sẵn sàng.")
            if not info.wired:
                problems.append("Kiểu này chưa được nối với máy dựng video trong bản này.")
            engine = engine_style
            reason = (
                "Sẽ dựng bằng Phim hoạt hình AI vì máy đã sẵn sàng và chủ đề hợp với phim ngắn."
                if chosen == "creative" and style == "auto"
                else "Sẽ dựng bằng Studio Việt vì máy đã sẵn sàng."
                if chosen == "local" and style == "auto"
                else f"Sẽ dựng bằng {ENGINE_NAMES.get(chosen, chosen)} theo lựa chọn của bạn."
            )

    return Plan(
        style=chosen,
        engine=engine,
        reason=reason,
        seconds=rounded,
        ratio=used_ratio,
        count=used_count,
        adjustments=adjustments,
        warnings=warnings,
        problems=problems,
    )


ENGINE_NAMES = {
    "local": "Studio Việt",
    "review": "Review phim",
    "creative": "Phim hoạt hình AI",
    "sitcom": "Hoạt hình ba nhân vật",
    "stock": "Video tư liệu từ kho mạng",
}
