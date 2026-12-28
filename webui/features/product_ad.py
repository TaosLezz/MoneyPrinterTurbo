"""One-photo product ads for the local Studio."""

from concurrent.futures import Future
import hashlib
import threading

import streamlit as st
from filelock import Timeout

from vn import product_ad, product_director
from vn.product_styles import recognize, STYLES


def _start(data, copy, output, choice, preview, previous):
    job = {"result": Future(), "frame": 0}

    def run():
        try:
            direction = None
            name, detail, slogan = copy
            if choice == "director":
                direction = previous or product_director.plan(preview)
                if direction:
                    direction = product_director.refine(direction)
                    job["direction"] = direction
                    style = direction["category"]
                    source = "AI Art Director · Qwen trên máy"
                    lines = (
                        direction["headline"] if name is None else name,
                        detail or "",
                        direction["tagline"] if slogan is None else slogan,
                    )
                else:
                    style, source = (
                        "studio",
                        "Qwen chưa lập được kịch bản · Dùng mẫu dự phòng",
                    )
                    lines = (
                        name or "",
                        detail or "",
                        slogan if slogan is not None else "Khám phá ngay",
                    )
            else:
                if choice == "auto":
                    style, source = previous or recognize(preview)
                else:
                    style, source = choice, "Bạn chọn"
                lines = (
                    name or "",
                    STYLES[style].detail if detail is None else detail,
                    slogan if slogan is not None else "Khám phá ngay",
                )
            job["selection"] = (style, source)
            kwargs = {"style": style}
            if direction:
                kwargs["direction"] = direction
            path = product_ad.render(
                data, lines, output, lambda n: job.update(frame=n), **kwargs
            )
        except Exception as exc:
            job["result"].set_exception(exc)
        else:
            job["result"].set_result(path)

    threading.Thread(target=run, name="product-ad", daemon=True).start()
    return job


@st.fragment(run_every=1)
def _progress(job):
    if job["result"].done():
        st.rerun()
    if "selection" not in job:
        st.info("Đang nhận diện sản phẩm trên máy và chọn mẫu…")
        return
    _selection(job)
    n = job["frame"]
    st.progress(
        n / product_ad.FRAMES,
        text=f"Đang dựng cảnh {min(4, n // 144 + 1)}/4 · {n * 100 // product_ad.FRAMES}%",
    )
    st.caption(
        "Bạn có thể chuyển sang mục khác trong lúc chờ. Video sẽ được lưu vào thư viện."
    )


def _selection(job):
    style, reason = job["selection"]
    st.caption(reason)
    if "direction" in job:
        d = job["direction"]
        palette = {
            "eclipse": "Xanh đêm",
            "ember": "Đỏ ánh vàng",
            "sand": "Hổ phách",
            "forest": "Ngọc bích",
            "orchid": "Tím lan",
        }
        motif = {
            "wave": "Sóng âm",
            "orbit": "Quỹ đạo",
            "silk": "Dải lụa",
            "sun": "Nắng xiên",
        }
        st.markdown(f"**{palette[d['palette']]} · {motif[d['motif']]}**")
        with st.expander("Kịch bản hình ảnh"):
            moves = {"push": "Tiến gần", "pull": "Lùi xa", "drift": "Lướt ngang"}
            for i in range(3):
                x, y = d[f"focus{i}"]
                st.caption(
                    f"Cảnh {i + 1} · {moves[d[f'move{i}']]} · Điểm ngắm {x}% ngang, {y}% dọc"
                )
            st.caption("Cảnh 4 · Toàn cảnh sản phẩm và câu kết")
    else:
        st.markdown(f"**{STYLES[style].label}**")


def render_product_ad(output):
    st.title("Quảng cáo từ ảnh")
    st.caption(
        "Một ảnh sản phẩm · 4 cảnh · 12 giây · 1080 × 1920 · 60 fps · Nhạc nền tự tạo"
    )
    state = st.session_state
    current = state.get("product_current")
    busy = current is not None and not current["result"].done()
    left, right = st.columns([1.25, 1], gap="large")
    with left:
        st.subheader("Ảnh sản phẩm")
        st.write(
            "Tải ảnh lên để tự động dựng video trên máy. Nên chọn ảnh rõ nét, có một sản phẩm chính."
        )
        choice = st.selectbox(
            "Phong cách quảng cáo",
            ["director", "auto", *STYLES],
            format_func=lambda k: (
                "AI Art Director · Dựng riêng theo ảnh"
                if k == "director"
                else "Tự động · Chọn mẫu theo sản phẩm"
                if k == "auto"
                else STYLES[k].label
            ),
            key="product_style",
            disabled=busy,
        )
        st.caption(
            "AI Art Director phân tích ảnh trên máy để chọn điểm lấy nét, ánh sáng, chuyển động và nhạc. Nếu Qwen không phản hồi, ứng dụng sẽ dùng mẫu Tối giản."
        )
        with st.expander("Chữ trên video (tùy chọn)"):
            with st.form("product_caption"):
                name = st.text_input("Tên sản phẩm hoặc thương hiệu", max_chars=42)
                detail = st.text_input(
                    "Chữ ở cảnh cận", placeholder="Tự chọn theo mẫu", max_chars=48
                )
                hide_detail = st.checkbox("Ẩn chữ ở cảnh cận")
                slogan = st.text_input(
                    "Câu kết", placeholder="Tự chọn theo cảnh", max_chars=48
                )
                hide_name = st.checkbox("Ẩn tiêu đề")
                hide_slogan = st.checkbox("Ẩn câu kết")
                applied = st.form_submit_button("Áp dụng", disabled=busy)
            st.caption(
                "Bấm Áp dụng trước khi tải ảnh lên, hoặc sau khi xem để dựng lại. Để trống để AI viết. Kiểm tra nội dung trước khi đăng."
            )
        if applied:
            state.product_copy = (
                "" if hide_name else (name.strip() or None),
                "" if hide_detail else (detail.strip() or None),
                "" if hide_slogan else (slogan.strip() or None),
            )
        copy = state.get("product_copy", (None, None, None))
        upload = st.file_uploader(
            "Chọn ảnh JPG, PNG, WebP, AVIF hoặc BMP",
            type=["jpg", "jpeg", "png", "webp", "avif", "bmp"],
            key="product_upload",
            disabled=busy,
            max_upload_size=32,
        )
        if upload is not None:
            data = upload.getvalue()
            key = (hashlib.sha256(data).hexdigest(), copy, choice)
            if not busy and (current is None or current["key"] != key):
                try:
                    preview = product_ad.decode(data)
                except ValueError as exc:
                    st.error(str(exc))
                    return
                preview.thumbnail((420, 360))
                previous = None
                if (
                    current
                    and current["key"][0] == key[0]
                    and current["key"][2] == "auto"
                    and current.get("selection", ("",))[0] != "studio"
                ):
                    previous = current.get("selection")
                if choice == "director" and current and current["key"][0] == key[0]:
                    previous = current.get("direction")
                current = _start(data, copy, output, choice, preview, previous)
                current.update(key=key, preview=preview)
                state.product_current = current
                st.rerun()
        if current:
            st.image(current["preview"], width="content")
    with right:
        st.subheader("Video quảng cáo")
        if not current:
            st.info("Video sẽ xuất hiện tại đây sau khi tải ảnh lên.")
            return
        if busy:
            _progress(current)
            return
        try:
            path = current["result"].result()
            if not path.is_file():
                raise FileNotFoundError
        except (Timeout, OSError, RuntimeError, ValueError) as exc:
            st.error(
                "Một video khác đang được dựng. Hãy thử lại sau."
                if isinstance(exc, Timeout)
                else "Không thể xuất video. Kiểm tra ảnh, FFmpeg và dung lượng ổ đĩa."
            )
            if upload and st.button("Thử lại"):
                del state.product_current
                st.rerun()
            return
        _selection(current)
        st.video(str(path), width=300)
        st.download_button(
            "Tải MP4",
            path.read_bytes(),
            file_name=f"{'director' if current.get('direction') else current['selection'][0]}-{path.name}",
            mime="video/mp4",
            type="primary",
            on_click="ignore",
        )
        st.caption(f"Đã lưu trong thư viện · {path.name}")
