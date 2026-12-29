"""The documented rules of the Home page. No I/O here: every input is passed in, so the
rules can be tested without any engine installed.

Rule order for ``style="auto"``:
1. A pasted script can only be used by Studio Việt (and Review phim): when it is ready, it is chosen.
2. Phim hoạt hình AI (Creative Engine) when it is ready and wired. It writes films itself and
   handles several videos natively.
3. Studio Việt (B-roll on this machine) when it is ready and wired.
4. Video từ kho mạng (free stock source with a key) when it is ready and wired.
5. Otherwise there is no style to start: the plan names the ONE thing to set up, with its settings link.
"""

from __future__ import annotations

from dataclasses import dataclass, field

SECONDS_MIN, SECONDS_MAX, SECONDS_STEP = 15, 90, 5
RATIOS = ("9:16", "16:9", "1:1")
# Studio Việt renders landscape and portrait only.
LOCAL_RATIOS = ("9:16", "16:9")
LOCAL_SECONDS_MAX = 60
LOCAL_SECONDS_MIN = 10
PER_LINE_SECONDS = 5
STYLES = ("auto", "local", "review", "creative", "sitcom", "stock")
# Styles that accept a pasted script. Everything else says so before the start.
SCRIPT_STYLES = ("local", "review")
# Styles where several videos are made through a batch. Creative writes its own ideas; the others get
# their ideas from the app's writer, or the person types them on /create/batch (see the plan line).
BATCH_STYLES = ("creative", "local", "sitcom", "stock")

ENGINE_NAMES = {
    "local": "Studio Việt",
    "review": "Review phim",
    "creative": "Phim hoạt hình AI",
    "sitcom": "Hoạt hình ba nhân vật",
    "stock": "Video từ kho mạng",
}


@dataclass(frozen=True)
class Readiness:
    ready: bool
    wired: bool  # a start function exists for this style
    reason: str = ""
    settings: str | None = None  # the one settings link that fixes the reason


@dataclass(frozen=True)
class Problem:
    message: str
    settings: str | None = None


@dataclass(frozen=True)
class VoicePick:
    """The voice Studio Việt or the stock path will use. ``problem`` is set when none is installed."""

    id: str = ""
    name: str = ""
    how: str = ""  # "chosen" | "trending" | "default" | "chosen by you" | ""
    problem: Problem | None = None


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
    problems: list[Problem] = field(default_factory=list)
    voice_id: str = ""
    voice_name: str = ""
    script_used: bool = False


def round_seconds(seconds: int) -> int:
    clamped = min(SECONDS_MAX, max(SECONDS_MIN, seconds))
    return int(round(clamped / SECONDS_STEP) * SECONDS_STEP) if clamped % SECONDS_STEP else clamped


def choose_auto(ready: dict[str, Readiness], has_script: bool = False) -> str | None:
    order = ["local", "creative", "stock"] if has_script else ["creative", "local", "stock"]
    for key in order:
        info = ready.get(key)
        if info is not None and info.ready and info.wired:
            return key
    return None


def _first_blocker(ready: dict[str, Readiness]) -> Problem:
    """Auto with nothing ready: name the one thing to set up for the closest style."""
    for key in ("local", "stock", "creative"):
        info = ready.get(key)
        if info is not None and not info.ready and info.reason:
            return Problem(info.reason, info.settings)
    return Problem("Chưa có kiểu nào sẵn sàng trên máy này để bắt đầu.", None)


def make_plan(
    style: str,
    seconds: int,
    ratio: str,
    count: int,
    ready: dict[str, Readiness],
    *,
    script: str = "",
    script_lines: int = 0,
    script_problems: list[str] | None = None,
    voice: VoicePick | None = None,
) -> Plan:
    """One plan for one request. Adjustments say what changed; problems block the start.

    ``script_lines`` and ``script_problems`` come from the caller (the Studio Việt line check);
    ``voice`` is the voice the caller resolved for this style (None when the style has no voice).
    """
    adjustments: list[str] = []
    warnings: list[str] = []
    problems: list[Problem] = []
    has_script = bool(script.strip())

    chosen = style
    if style == "auto":
        chosen = choose_auto(ready, has_script) or "auto"

    rounded = round_seconds(seconds)
    used_ratio = ratio
    used_count = count
    used_voice = voice or VoicePick()

    if chosen in ("local", "review"):
        if has_script and script_lines:
            # A script has one line per 5 seconds: the length follows the lines, as the old page did.
            wanted = min(LOCAL_SECONDS_MAX, max(LOCAL_SECONDS_MIN, script_lines * PER_LINE_SECONDS))
            if wanted != rounded:
                rounded = wanted
                adjustments.append(f"Kịch bản có {script_lines} dòng nên video dài {rounded} giây.")
        if rounded > LOCAL_SECONDS_MAX:
            rounded = LOCAL_SECONDS_MAX
            adjustments.append(f"Studio Việt làm tối đa {LOCAL_SECONDS_MAX} giây mỗi video.")
        if ratio not in LOCAL_RATIOS:
            used_ratio = "9:16"
            adjustments.append("Studio Việt chỉ làm video ngang hoặc dọc, nên dùng tỷ lệ 9:16.")
    elif rounded != seconds:
        adjustments.append(f"Thời lượng làm tròn thành {rounded} giây (bước {SECONDS_STEP} giây).")
    if chosen == "creative" and ratio not in RATIOS:
        used_ratio = "9:16"

    if has_script and chosen not in SCRIPT_STYLES and chosen != "auto":
        warnings.append(
            f"{ENGINE_NAMES.get(chosen, chosen)} tự viết kịch bản từ chủ đề, nên kịch bản bạn dán sẽ không được dùng. "
            "Chọn Studio Việt hoặc Review phim để dùng kịch bản."
        )
    script_used = has_script and chosen in SCRIPT_STYLES
    if script_used and script_problems:
        problems.extend(Problem(message) for message in script_problems)

    if count > 1 and chosen not in BATCH_STYLES:
        warnings.append("Kiểu này làm một video mỗi lần. Để làm nhiều video, chọn Phim hoạt hình AI.")
        used_count = 1
    if count > 1 and chosen in BATCH_STYLES and chosen != "creative":
        warnings.append(f"{count} video, mỗi video một ý tưởng khác. AI viết ý tưởng trước; nếu chưa có AI, "
                        "bạn gõ ý tưởng ở trang Tạo lô. Lô không dùng kịch bản bạn dán.")
        if has_script:
            warnings.append("Lô nhiều video không dùng kịch bản bạn dán. Muốn dùng kịch bản, làm một video.")

    if chosen == "auto":
        blocker = _first_blocker(ready)
        problems.append(blocker)
        reason = "Không có kiểu nào sẵn sàng."
        engine = "none"
    else:
        info = ready.get(chosen)
        if info is None:
            problems.append(Problem("Kiểu này không có trên máy này.", None))
            reason = "Kiểu này không có."
            engine = "none"
        else:
            if not info.ready:
                problems.append(Problem(info.reason or "Kiểu này chưa sẵn sàng.", info.settings))
            if not info.wired:
                problems.append(Problem("Kiểu này chưa được nối với máy dựng video."))
            if used_voice.problem is not None and chosen in ("local", "review", "stock"):
                problems.append(used_voice.problem)
            engine = chosen
            reason = _reason(chosen, style, used_voice)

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
        voice_id=used_voice.id if chosen in ("local", "review", "stock") else "",
        voice_name=used_voice.name if chosen in ("local", "review", "stock") else "",
        script_used=script_used,
    )


def _reason(chosen: str, style: str, voice: VoicePick) -> str:
    if chosen == "creative" and style == "auto":
        return "Sẽ dựng bằng Phim hoạt hình AI vì máy đã sẵn sàng và chủ đề hợp với phim ngắn."
    if chosen == "local" and style == "auto":
        return "Sẽ dựng bằng Studio Việt vì máy đã sẵn sàng."
    if chosen == "stock" and style == "auto":
        return "Sẽ dựng bằng video từ kho mạng vì máy này chưa có Studio Việt sẵn sàng."
    return f"Sẽ dựng bằng {ENGINE_NAMES.get(chosen, chosen)} theo lựa chọn của bạn."
