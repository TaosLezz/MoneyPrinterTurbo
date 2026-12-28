"""Local media browser. Load playable bytes for the selected asset only."""

import base64
from collections import defaultdict
from datetime import datetime
from html import escape
import json
import mimetypes
from pathlib import Path

import streamlit as st

from vn.library.store import KINDS, fold
from vn.library.scan import read_json

STATES = {
    "done": "Đã gắn thẻ AI",
    "unknown": "Chưa phân loại",
    "error": "Cần thử lại",
    "pending": "Đang chờ",
    "processing": "Đang phân tích",
}
ORIGIN = {"meta": "Dữ liệu tệp", "user": "Thủ công", "ai": "AI"}
ALL = "Tất cả"


def date(row):
    return datetime.fromtimestamp(row["date"] / 1e9)


def describe(row):
    parts = [date(row).strftime("%d/%m/%Y · %H:%M")]
    if row["duration"]:
        parts.append(f'{round(row["duration"], 1):g} giây')
    if row["width"]:
        parts.append(f'{row["width"]} × {row["height"]}')
    if row["speaker"]:
        parts.append(row["speaker"])
    return "  ·  ".join(parts)


def matches(
    row, query, kind, tags, source, topic, voice, duration, status, dates, style
):
    return (
        all(t in row["search"] for t in fold(query).split())
        and (kind == ALL or row["kind"] == kind)
        and all(fold(t) in row["tags"] for t in tags)
        and (source == ALL or source in row["sources"])
        and (topic == ALL or topic == row["topic"] or topic in row["versions"])
        and (voice == ALL or voice == row["speaker"] or voice in row["versions"])
        and (style == ALL or style in row["styles"])
        and (duration == ALL or duration == round(row["duration"]))
        and (
            status == ALL
            or (status == "missing" and not row["online"])
            or status == row["state"]
        )
        and (not dates or dates[0] <= date(row).date() <= dates[-1])
    )


def filters(rows):
    left, right, extra = st.columns([2, 1.2, 1.6])
    query = left.text_input(
        "Tìm trong thư viện",
        placeholder="Chủ đề, tên tệp, lời đọc hoặc thẻ…",
        key="lib_keep_search",
    )
    kind = right.selectbox(
        "Loại tài nguyên",
        [*KINDS, ALL],
        format_func=lambda k: KINDS.get(k, k),
        key="lib_keep_kind",
    )
    labels = {}
    for r in rows:
        labels.update(r["tags"])
    tags = extra.multiselect(
        "Thẻ",
        sorted(labels.values(), key=fold),
        key="lib_keep_tags",
        placeholder="Lọc theo thẻ",
    )

    def choice(column, label, options, key, fmt=str):
        return column.selectbox(
            label,
            [ALL, *sorted(set(options))],
            key="lib_keep_" + key,
            format_func=lambda x: fmt(x) if x != ALL else ALL,
        )

    with st.expander("Lọc theo chủ đề, giọng, thời lượng, nguồn và ngày"):
        a, b, c = st.columns([2, 1, 1])
        topic = choice(a, "Chủ đề", (r["topic"] for r in rows if r["topic"]), "topic")
        voice = choice(
            b, "Giọng", (r["speaker"] for r in rows if r["speaker"]), "voice"
        )
        duration = choice(
            c,
            "Thời lượng",
            (round(r["duration"]) for r in rows if r["duration"]),
            "duration",
            lambda s: f"{s} giây",
        )
        a, b, c = st.columns(3)
        source = choice(a, "Nguồn", (s for r in rows for s in r["sources"]), "source")
        status = choice(
            b,
            "Trạng thái",
            [*STATES, "missing"],
            "state",
            lambda k: STATES.get(k, "Thiếu tệp"),
        )
        style = choice(
            c, "Phong cách", (s for r in rows for s in r["styles"] if s), "style"
        )
        dates = st.date_input(
            "Khoảng ngày", value=[], format="DD/MM/YYYY", key="lib_keep_dates"
        )
        st.button("Xóa bộ lọc", on_click=reset)
    args = (query, kind, tags, source, topic, voice, duration, status, dates, style)
    if st.session_state.get("lib_filters") != args:
        st.session_state.lib_page = 0
        st.session_state.lib_filters = args
    return [r for r in rows if matches(r, *args)]


def reset():
    for name in list(st.session_state):
        if name.startswith("lib_keep_") or name in ("lib_page", "lib_filters"):
            del st.session_state[name]


def navigate(asset=None):
    stack = st.session_state.setdefault("lib_history", [])
    if asset:
        stack.append(asset)
    elif stack:
        stack.pop()


def preview(store, row):
    key = row["id"]
    thumb = store.root / "thumb" / (key + ".jpg")
    if thumb.is_file():
        data = base64.b64encode(thumb.read_bytes()).decode()
        content = f'<img src="data:image/jpeg;base64,{data}" alt="" />'
    else:
        content = escape(KINDS[row["kind"]])
    st.markdown(f'<div class="lib-thumb">{content}</div>', unsafe_allow_html=True)


def card(store, row, number, group=None):
    with st.container(border=True):
        preview(store, row)
        label = escape(group or row["title"])
        st.markdown(
            f'<div class="lib-title" title="{label}">{label}</div>',
            unsafe_allow_html=True,
        )
        st.caption(describe(row))
        tags = list(row["tags"].values())[:3]
        line = " · ".join(tags) if tags else STATES[row["state"]]
        st.markdown(
            f'<div class="lib-tags">{escape(line)}</div>', unsafe_allow_html=True
        )
        caption = "Mở chi tiết" if row["online"] else "Xem thông tin · thiếu tệp"
        st.button(
            (
                (f"So sánh {number} mục" if number > 1 else "Mở chủ đề")
                if group
                else caption
            ),
            key="open_" + row["id"],
            use_container_width=True,
            on_click=navigate,
            args=(("group", group) if group else row["id"],),
        )


def groups(rows):
    result = defaultdict(list)
    for row in rows:
        result[row["topic"] or "Chưa rõ chủ đề"].append(row)
    return result


def browser(store, rows):
    mode = st.radio(
        "Cách xem",
        ["Theo ngày", "Theo chủ đề"],
        horizontal=True,
        label_visibility="collapsed",
        key="lib_keep_mode",
    )
    entries = (
        [(r, 1, None) for r in rows]
        if mode == "Theo ngày"
        else [
            (v[0], sum(max(1, r["runs"]) for r in v), k)
            for k, v in groups(rows).items()
        ]
    )
    if not entries:
        st.info("Chưa có kết quả phù hợp. Thử bỏ bớt bộ lọc hoặc quét lại nguồn.")
        return
    pages = (len(entries) + 8) // 9
    page = min(st.session_state.get("lib_page", 0), pages - 1)
    left, back, nxt = st.columns([4, 1, 1])
    left.caption(f"{len(rows)} mục · Trang {page+1}/{pages} · Mới nhất trước")
    if back.button("← Trước", disabled=page == 0, use_container_width=True):
        st.session_state.lib_page = page - 1
        st.rerun()
    if nxt.button("Sau →", disabled=page + 1 >= pages, use_container_width=True):
        st.session_state.lib_page = page + 1
        st.rerun()
    for i, (r, n, name) in enumerate(entries[page * 9 : page * 9 + 9]):
        if i % 3 == 0:
            cols = st.columns(3)
        with cols[i % 3]:
            card(store, r, n, name)


def compare(store, rows, title):
    st.subheader(title)
    st.caption(
        "Các mục cùng chủ đề trong kết quả lọc · Chọn bản để xem lời và tài nguyên."
    )
    for r in rows:
        with st.container(border=True):
            a, b = st.columns([1, 2])
            with a:
                preview(store, r)
            with b:
                st.text(r["title"])
                st.caption(describe(r))
                st.text(
                    " · ".join(
                        [*dict.fromkeys(filter(None, r["styles"])), r["names"][0]]
                    )
                )
                for run in store.related(r["id"]):
                    if run["asset"] == r["id"] and r["runs"] > 1:
                        st.caption(f'{run["run"]} · {run["speaker"]} · {run["style"]}')
                    if run["asset"] == r["id"] and run["flagged"]:
                        st.warning("Cần nghe lại câu " + run["flagged"])
                if r["body"]:
                    with st.expander("Đối chiếu nội dung"):
                        st.text(r["body"])
                st.button(
                    "Xem bản này",
                    key="version_" + r["id"],
                    on_click=navigate,
                    args=(r["id"],),
                )


def play(store, r):
    path = store.file(r["id"])
    if not path:
        st.warning(
            "Không đọc được tệp ở các vị trí đã lưu. Kết nối lại nguồn rồi quét lại."
        )
        return
    kind = r["kind"]
    name = path.name
    mime = mimetypes.guess_type(name)[0] or "application/octet-stream"
    if kind == "script" and path.suffix.lower() == ".json":
        # Task JSON can also contain private provider options.
        data = r["body"].encode("utf8")
        name = "kich-ban.txt"
        mime = "text/plain"
    else:
        if path.stat().st_size > 250_000_000:
            st.info("Tệp lớn hơn 250 MB. Mở tại đường dẫn gốc trong phần Vị trí.")
            return
        data = path.read_bytes()
    if kind in ("video", "clip"):
        if not path.suffix:
            name = "canh.mp4"
            mime = "video/mp4"
        st.video(data, format=mime)
    elif kind in ("speech", "audio"):
        if not path.suffix:
            name = "giong.wav"
            mime = "audio/wav"
        st.audio(data, format=mime)
    elif kind == "image":
        st.image(data, use_column_width=True)
    elif kind == "report" and path.suffix.lower() == ".json":
        with st.expander("Đọc báo cáo"):
            st.json(read_json(path, {}), expanded=False)
    elif r["body"]:
        st.text(r["body"])
    st.download_button(
        "Tải tệp", data, file_name=name, mime=mime, use_container_width=True
    )


def edit_tags(store, r):
    key = r["id"]
    st.markdown("**Thẻ dùng chung cho mọi bản sao**")
    tags = store.tags(key)
    for source, label in ORIGIN.items():
        values = [tag for tag, origin in tags if origin == source]
        if values:
            st.caption(label + " · " + ", ".join(values))
    with st.form("tags_" + key, clear_on_submit=True):
        add = st.text_input("Thêm thẻ", placeholder="Phân cách bằng dấu phẩy")
        remove = st.multiselect("Gỡ thẻ", list(r["tags"].values()))
        if st.form_submit_button("Lưu thay đổi", use_container_width=True):
            store.edit(key, add.split(","), remove)
            st.rerun()
    st.caption("Đổi tên bằng cách gỡ thẻ cũ và thêm thẻ mới trong cùng lần lưu.")
    if r["state"] in ("error", "unknown", "pending"):
        if r["error"]:
            st.caption(r["error"])
        if st.button(
            "Ưu tiên phân tích" if r["state"] == "pending" else "Phân tích lại"
        ):
            with store.connect() as db:
                db.execute(
                    "UPDATE jobs SET state='pending',attempts=0,next=-1,error='' WHERE asset=? AND state IN ('pending','error','unknown')",
                    (key,),
                )
            st.rerun()


def details(store, r):
    st.subheader(r["title"])
    st.caption(KINDS[r["kind"]] + " · " + describe(r) + " · " + STATES[r["state"]])
    a, b = st.columns([1, 1])
    with a:
        try:
            play(store, r)
        except (OSError, ValueError):
            st.warning("Không mở được bản xem trước.")
    with b:
        edit_tags(store, r)
    with st.expander(f'Vị trí · {r["online"]}/{r["copies"]} có thể đọc'):
        for p in store.paths(r["id"]):
            st.caption(p["label"] + ("" if p["online"] else " · thiếu tệp"))
            st.code(p["path"], language=None)
            if p["credit"]:
                st.text(p["credit"])
        st.caption("SHA-256 · " + r["id"])
    if r["body"] and r["kind"] in ("video", "speech", "clip"):
        with st.expander("Lời đọc"):
            st.text(r["body"])
    runs = store.related(r["id"])
    if not runs:
        st.caption("Chưa có dữ liệu liên kết với bản xuất.")
    for run in runs:
        if r["id"] != run["asset"]:
            st.button(
                "Xem video · " + run["title"] + " · " + run["run"],
                key="used_" + run["run"],
                on_click=navigate,
                args=(run["asset"],),
            )
            continue
        st.markdown("#### Tài nguyên của bản xuất")
        st.caption(
            " · ".join(filter(None, [run["style"], run["run"], run["revision"]]))
        )
        if run["flagged"]:
            st.warning("Báo cáo đề nghị nghe lại câu " + run["flagged"])
        if not run["revision"]:
            st.info(
                "Bản này thiếu hồ sơ dựng từng cảnh. Chỉ hiện các liên kết có bằng chứng."
            )
        scenes = defaultdict(list)
        for item in run["items"]:
            scenes[item["scene"]].append(item)
        for i, items in scenes.items():
            st.caption(f"Cảnh {i}" if i else "Toàn video")
            cols = st.columns(min(3, len(items)))
            for j, item in enumerate(items):
                cols[j % 3].button(
                    item["role"],
                    help=item["title"],
                    use_container_width=True,
                    key=f'link_{run["run"]}_{i}_{j}',
                    on_click=navigate,
                    args=(item["id"],),
                )


def manage(lib):
    store = lib.store
    with st.expander("Nguồn dữ liệu và tác vụ nền"):
        st.caption(
            "AI chạy trên máy này khi GPU rảnh. Bấm tạo video sẽ được ưu tiên. Thẻ hình dựa trên một khung đại diện. Nhạc và hiệu ứng chỉ dùng nhãn có sẵn."
        )
        a, b, c = st.columns(3)
        if a.button("Tiếp tục" if lib.paused else "Tạm dừng", use_container_width=True):
            lib.pause(not lib.paused)
            st.rerun()
        if b.button("Quét lại", disabled=lib.paused, use_container_width=True):
            lib.refresh.set()
            st.info("Đã xếp lịch quét.")
        if c.button("Sao lưu chỉ mục", use_container_width=True):
            st.code(str(store.backup()))
        with st.form("lib_source", clear_on_submit=True):
            path = st.text_input("Thư mục ngoài dự án", placeholder=r"D:\Kho video")
            if st.form_submit_button("Thêm thư mục"):
                try:
                    p = Path(path.strip().strip('"'))
                    if not p.is_absolute():
                        raise ValueError("Nhập đường dẫn đầy đủ.")
                    store.add(p)
                    lib.refresh.set()
                    st.rerun()
                except (ValueError, OSError) as exc:
                    st.warning(str(exc))
        for src in store.sources():
            st.text(
                f'{src["label"]} · {src["n"]} tệp'
                if src["online"]
                else src["label"] + " · ngoại tuyến"
            )
            st.caption(src["root"])
            if src["error"]:
                st.warning(src["error"])
            if not src["builtin"] and st.button(
                "Bỏ theo dõi · giữ nguyên tệp", key="drop_" + src["root"]
            ):
                store.remove(src["root"])
                lib.refresh.set()
                st.rerun()
        for err in json.loads(store.get("errors", "[]")):
            st.text(err)


def render_library(q):
    lib = q.library
    store = lib.store
    st.markdown(
        """<style>
    .lib-thumb {height:158px;border-radius:11px;background:#edf4ef;display:flex;align-items:center;justify-content:center;color:#286c61;font-weight:650;overflow:hidden}
    .lib-thumb img {width:100%;height:100%;object-fit:contain;background:#172f31}
    .lib-title {margin-top:10px;color:#142f34;font-weight:650;font-size:16px;line-height:22px;height:44px;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
    .lib-tags {font-size:13px;color:#08766b;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;margin-bottom:10px}
    [data-testid="stMetricValue"] {color:#11685e;font-size:1.7rem}
    </style>""",
        unsafe_allow_html=True,
    )
    rows = store.rows()
    left, right = st.columns([5, 1])
    left.markdown("## Thư viện")
    right.button("Làm mới", use_container_width=True)
    last = store.get("last")
    st.caption(
        lib.status
        + (
            "   ·   Quét gần nhất "
            + datetime.fromtimestamp(float(last)).strftime("%H:%M:%S")
            if last
            else ""
        )
    )
    stack = st.session_state.setdefault("lib_history", [])
    if stack:
        st.button("← Quay lại", on_click=navigate)
        current = stack[-1]
        if isinstance(current, tuple):
            compare(
                store,
                groups([r for r in rows if matches(r, *st.session_state.lib_filters)])[
                    current[1]
                ],
                current[1],
            )
        else:
            r = next((r for r in rows if r["id"] == current), None)
            if r:
                details(store, r)
            else:
                st.warning("Tài nguyên này không còn trong các nguồn đang theo dõi.")
        return
    a, b, c, d = st.columns(4)
    a.metric("Bản xuất", sum(max(1, r["runs"]) for r in rows if r["kind"] == "video"))
    b.metric("Nội dung riêng biệt", len(rows))
    c.metric("Vị trí tệp", sum(r["copies"] for r in rows))
    d.metric(
        "Chờ AI",
        sum(
            r["state"] in ("pending", "processing") and bool(r["online"]) for r in rows
        ),
    )
    manage(lib)
    browser(store, filters(rows))
