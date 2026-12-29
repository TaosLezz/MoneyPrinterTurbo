"""From a topic to storyboards: the form, what it may cost, and what came out."""

import hashlib
import json
import math
import re
import unicodedata
from pathlib import Path

import streamlit as st

from app.creative.contracts import CreativeRequest, load
from app.creative.planner import llm
from app.models.llm_provider import get_llm_provider
from webui.features.creative_jobs import follow, last_line, launch, running

SHAPES = {"9:16": "Dọc 9:16", "16:9": "Ngang 16:9", "1:1": "Vuông 1:1"}


def folder_name(request: CreativeRequest) -> str:
    """The same request always lands in one folder, so asking again continues it."""
    plain = unicodedata.normalize("NFD", request.topic.lower().replace("đ", "d"))
    words = re.sub(r"[^a-z0-9]+", "-", "".join(c for c in plain if not unicodedata.combining(c)))
    key = hashlib.sha256(request.model_dump_json(exclude={"allow_paid_api", "budget_usd"}).encode()).hexdigest()[:6]
    return f"{words.strip('-')[:40].strip('-') or 'phim'}-{key}"


def writers() -> tuple[list[str], bool, str]:
    """(names of the models that would write, whether all are free, what is missing)."""
    names, free = [], True
    for role in llm.ROLES:
        settings = llm.settings_for(role)
        provider, model, base = llm.identify(settings)
        spec = get_llm_provider(provider)
        lacks = [word for needed, value, word in (
            (spec.requires_api_key, settings.get(spec.config_key("api_key")), "khóa API"),
            (spec.requires_model_name, model, "tên model"),
        ) if needed and not str(value or "").strip()]
        if lacks:
            return [], False, f"{spec.default_label} chưa có {' và '.join(lacks)}"
        name = f"{spec.default_label} · {model}" if model else spec.default_label
        if name not in names:
            names.append(name)
        free = free and llm.is_free(provider, model, base)
    return names, free, ""


def requests(videos: Path) -> list[Path]:
    """Folders of earlier requests, the latest first. Unreadable ones are skipped."""
    found = {}
    for path in videos.glob("*/request.json"):
        try:
            load(CreativeRequest, path)
            found[path.parent] = (path.parent / "job.json").stat().st_mtime
        except (OSError, ValueError):
            continue
    return sorted(found, key=found.get, reverse=True)


def begin(videos: Path, request: CreativeRequest, build: bool) -> Path:
    folder = videos / folder_name(request)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "request.json"
    path.write_text(request.model_dump_json(indent=1), "utf-8")
    launch(folder, "--request", str(path), *([] if build else ["--write-only"]))
    return folder


def _open_settings():
    st.query_params["view"] = "settings"


def _form(videos: Path, busy: bool):
    topic = st.text_area(
        "Chủ đề", max_chars=300, height=80, key="creative_topic",
        placeholder="Ví dụ: Vì sao cá ở đáy biển sâu lại phát sáng?",
    )
    a, b, c = st.columns(3)
    count = a.number_input("Số phim, mỗi phim một ý tưởng khác nhau", 1, 10, 1, key="creative_topic_count")
    seconds = b.slider("Độ dài mỗi phim (giây)", 15, 90, 30, 5, key="creative_topic_seconds")
    shape = c.selectbox("Khổ hình", list(SHAPES), format_func=SHAPES.get, key="creative_topic_shape")
    style = st.text_input("Phong cách (không bắt buộc)", max_chars=200, key="creative_topic_style",
                          placeholder="Ví dụ: hài hước, hoặc bí ẩn như phim tài liệu")
    build = st.toggle("Dựng luôn bản nháp khi viết xong", key="creative_topic_build",
                      help="Tắt thì AI chỉ viết kịch bản để bạn đọc trước. Dựng một phim có thể mất cả giờ.")

    names, free, missing = writers()
    calls = 2 + math.ceil(min(50, max(20, 4 * count)) / 10)  # research, ideas in tens, judging
    agreed = free
    if missing:
        st.warning(f"Chưa có AI để viết kịch bản: {missing}.")
        st.button("Mở trang Cài đặt", on_click=_open_settings, key="creative_topic_settings")
    elif free:
        st.caption(f"Viết bằng {', '.join(names)}, chạy trên máy này, miễn phí.")
    else:
        st.caption(f"Viết bằng {', '.join(names)}. Dịch vụ này có thể tính phí. Thường cần khoảng "
                   f"{calls + 3 * count}–{calls + 2 + 9 * count} lượt gọi. App không biết giá nên không tự dừng theo số tiền.")
        # A new box for every request: consent to one bill is not consent to the next.
        turn = st.session_state.setdefault("creative_topic_turn", 0)
        agreed = st.checkbox("Tôi đồng ý dùng dịch vụ này cho lượt viết này", key=f"creative_topic_paid_{turn}")
    if st.button("Viết kịch bản", type="primary", key="creative_topic_start",
                 disabled=busy or bool(missing) or not agreed):
        # Not a disabled button: the text only arrives here once the field loses focus.
        if not topic.strip():
            st.error("Hãy nhập chủ đề trước.")
            return
        request = CreativeRequest(
            topic=" ".join(topic.split()), count=count, duration=seconds, aspect_ratio=shape,
            style=style.strip() or "auto", quality="preview", allow_paid_api=not free,
        )
        st.session_state["creative_topic_watch"] = begin(videos, request, build).name
        st.session_state["creative_topic_turn"] = st.session_state.get("creative_topic_turn", 0) + 1
        st.rerun()


def _outcome(folder: Path):
    """What the latest request left, and a way to go on after a failure."""
    topic = load(CreativeRequest, folder / "request.json").topic
    written = sorted(folder.glob("*/directed.json"))
    if st.session_state.get("creative_topic_watch") == folder.name:
        del st.session_state["creative_topic_watch"]
        if written:  # show it in the list below, which is drawn after this
            st.session_state["creative_board"] = written[0]
    try:
        errors = json.loads((folder / "errors.json").read_text("utf-8"))
    except (OSError, ValueError):
        errors = {}
    if written:
        st.success(f"Đã viết {len(written)} kịch bản cho “{topic}”. Chọn ở phần Dựng video bên dưới để đọc và dựng.")
    if errors or not written:
        reason = "\n".join(f"- {k}: {v}" for k, v in errors.items()) or last_line(folder)
        st.error(f"{'Một phần' if written else 'Lượt'} viết cho “{topic}” chưa xong:\n\n{reason}")
        if st.button("Viết tiếp phần còn thiếu", key="creative_topic_retry",
                     help="Câu trả lời đã có được giữ lại. Với dịch vụ trả phí, phần còn thiếu vẫn tính phí."):
            st.session_state["creative_topic_watch"] = folder.name
            launch(folder, "--request", str(folder / "request.json"), "--write-only")
            st.rerun()


def section(videos: Path):
    earlier = requests(videos)
    active = next((f for f in earlier if running(f)), None)
    with st.container(border=True):
        st.subheader("Viết kịch bản từ chủ đề")
        _form(videos, active is not None)
        if active:
            follow(active, "Đang viết", "creative_topic_stop")
        elif earlier:
            _outcome(earlier[0])
