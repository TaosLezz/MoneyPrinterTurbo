"""Prompt and local animation controls."""

import subprocess
import streamlit as st
from app.studio.anime import spec
from vn import anime


def render_anime():
    with st.expander("Anime AI · Từ mô tả đến phim", expanded=True):
        st.caption(
            "3 cảnh + đoạn kết chia ba khung · 12 giây · 720p · 24 fps · Không cần ảnh, video nguồn hay API key."
        )
        brief = st.text_area(
            "Kịch bản anime", value=anime.EXAMPLE, key="anime_brief", max_chars=spec.BRIEF_MAX
        )
        mode = st.radio(
            "Viết phân cảnh",
            ["Ollama local", "ChatGPT qua Codex", "Tự nhập 3 cảnh"],
            horizontal=True,
            key="anime_planner",
        )
        if mode.startswith("ChatGPT"):
            st.caption(
                "Khi bấm Viết 3 cảnh, mô tả được gửi tới ChatGPT qua Codex đã đăng nhập, có thể dùng hạn mức tài khoản. Ảnh và video vẫn được dựng trên máy."
            )
        identity = (brief, mode)
        manual = mode.startswith("Tự")
        if not manual and st.button(
            "Viết 3 cảnh", key="anime_plan", disabled=not brief.strip()
        ):
            with st.spinner("Đang chuyển kịch bản thành mô tả hình ảnh…"):
                try:
                    shots = anime.plan(
                        brief, "local" if mode.startswith("Ollama") else "codex"
                    )
                    for i, v in enumerate(shots):
                        st.session_state[f"anime_line_{i}"] = v
                    st.session_state.anime_ready = identity
                except (
                    ValueError,
                    KeyError,
                    OSError,
                    subprocess.SubprocessError,
                    RecursionError,
                    TypeError,
                ):
                    st.error(
                        "Chưa nhận đủ 3 cảnh. Kiểm tra nguồn phân cảnh hoặc chọn Tự nhập 3 cảnh."
                    )
        if manual or st.session_state.get("anime_ready") == identity:
            st.caption(
                "Mỗi cảnh dùng một mô tả tiếng Anh. Giữ nguyên chi tiết tóc và trang phục khi nhân vật xuất hiện lại."
            )
            shots = [
                st.text_area(
                    f"Cảnh {i+1}", key=f"anime_line_{i}", max_chars=spec.SHOT_MAX, height=83
                )
                for i in range(3)
            ]
            a, b = st.columns(2)
            seed = a.number_input("Seed", spec.SEED_MIN, spec.SEED_MAX, spec.SEED_DEFAULT, key="anime_seed")
            labels = [label for _key, _w, _h, label in spec.SIZES]
            picked = b.selectbox("Độ phân giải sinh ảnh", labels, key="anime_size")
            small = spec.small_of(spec.SIZES[labels.index(picked)][0])
            st.caption(
                "AnyLoRA vẽ 3 ảnh. AnimateDiff sinh 16 khung hình mỗi cảnh. FFmpeg nội suy, ghép cảnh và phối nhạc. Kết quả tự lưu trong thư mục video."
            )
            if not anime.available():
                st.error("Thiếu môi trường anime hoặc trọng số local.")
            if st.button(
                "Dựng anime trên GPU",
                key="anime_start",
                disabled=not anime.available()
                or not spec.shots_ready(shots),
            ):
                message = st.empty()
                try:
                    st.session_state.anime_result = anime.movie(
                        shots, seed, small, message.info
                    )
                except ValueError as e:
                    st.error(str(e))
                except (OSError, subprocess.SubprocessError):
                    st.error(
                        "Không hoàn tất dựng phim. Kiểm tra GPU, FFmpeg và dung lượng trống."
                    )
                finally:
                    message.empty()
        result = st.session_state.get("anime_result")
        if result and result[0].is_file():
            path, images, peak = result
            st.caption(
                f"Phim gần nhất · {path.name} · Bộ nhớ GPU cao nhất do PyTorch cấp phát {peak} MiB"
            )
            st.video(str(path))
            st.download_button(
                "Tải anime MP4",
                path.read_bytes(),
                path.name,
                "video/mp4",
                key="anime_dl",
            )
            for i, (col, img) in enumerate(zip(st.columns(3), images)):
                col.image(img, caption=f"Ảnh gốc do AI vẽ · {i+1}")
                col.download_button(
                    f"Tải ảnh {i+1}",
                    img,
                    f"scene-{i+1}.png",
                    "image/png",
                    key=f"anime_still_{i}",
                )
