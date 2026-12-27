"""Vietnamese Studio reference analysis, scoped to one local session."""

import json
import textwrap
import streamlit as st

from vn import reference as ref
from vn.reference_report import label, offline_html, pdf_report, summary


def render_reference(output, jobs):
    with st.expander("Hoạt hình nhân vật · Kiếm ảnh trên mặt hồ"):
        from vn.duel import frame, render

        st.caption(
            "Mẫu võ hiệp 2D cố định · 18 giây · Full HD 30 fps · Âm thanh và hình ảnh dựng trên máy. Tải MP4 để lưu."
        )
        palette = st.radio(
            "Ánh sáng", ["Hoàng hôn", "Đêm trăng"], horizontal=True, key="duel_light"
        )
        moon = palette == "Đêm trăng"
        if st.button("Dựng hoạt hình", key="duel_start"):
            bar = st.progress(0, text="Đang dựng 540 khung hình…")
            try:
                st.session_state["duel_result"] = (moon, render(moon, bar.progress))
            except (OSError, ValueError, RuntimeError):
                st.error("Dựng phim thất bại. Kiểm tra FFmpeg và dung lượng trống.")
            finally:
                bar.empty()
        key, video = st.session_state.get("duel_result", (None, None))
        if key == moon and video:
            st.video(video)
            st.download_button("Tải hoạt hình MP4", video, "Kiem-anh.mp4", "video/mp4")
        else:
            st.image(frame(5.3, moon).resize((800, 450)), use_column_width=True)

    with st.expander("Phân tích video mẫu · Tách cảnh và kiểm tra âm thanh"):
        st.caption(
            "Xử lý trên máy với FFmpeg. Chỉ nhận MP4 tối đa 150 MB, 120 giây và 4K. Không gọi API."
        )
        names = ref.local_videos(output)
        upload = "Chọn MP4 từ máy"
        choice = st.selectbox("Video cần phân tích", names + [upload], key="ref_choice")
        file = None
        if choice == upload:
            file = st.file_uploader("Chọn video MP4", type=["mp4"], key="ref_input")
            if file and file.size > ref.LIMIT:
                st.error("Tệp vượt quá 150 MB.")
                return
        key = file.file_id if file else choice
        state = st.session_state
        if state.get("ref_key") != key:
            state.pop("ref_result", None)
            state["ref_key"] = key
        if st.button(
            "Phân tích trên máy",
            disabled=choice == upload and file is None,
            type="primary",
        ):
            state.pop("ref_result", None)
            try:
                with st.spinner("Đang đọc hình ảnh và âm thanh…"):
                    data, record = (
                        (file.getvalue(), None)
                        if file
                        else ref.read_local(output, jobs, choice)
                    )
                    analysis = ref.analyze(data, record)
                    lines = []
                    if record and analysis[0]["source"] == "studio":
                        story = record.get("story")
                        scenes = (
                            story.get("scenes") if isinstance(story, dict) else None
                        )
                        if isinstance(scenes, list) and len(scenes) == len(analysis[1]):
                            lines = [
                                (
                                    str(s.get("narration", ""))[:600]
                                    if isinstance(s, dict)
                                    else ""
                                )
                                for s in scenes
                            ]
                    state["ref_result"] = analysis, lines
            except (
                OSError,
                KeyError,
                TypeError,
                ValueError,
                OverflowError,
                MemoryError,
            ):
                st.error(
                    "Không phân tích được video. Kiểm tra định dạng MP4, giới hạn tệp và FFmpeg/FFprobe."
                )
        if "ref_result" not in state:
            return
        (report, images, wave), lines = state["ref_result"]
        shots = report["shots"]
        metrics = st.columns(3)
        metrics[0].metric("Thời lượng", f"{report['duration']:.2f} s")
        metrics[1].metric("Số cảnh", len(shots))
        metrics[2].metric(
            "Trung bình mỗi cảnh", f"{report['duration']/len(shots):.2f} s"
        )
        source, sound = summary(report)
        st.caption(f"{source} · {report['width']} × {report['height']} px")
        st.image(wave, use_column_width=True)
        st.caption("Vạch cam là điểm chuyển cảnh. " + sound)
        pauses = report["audio"].get("pauses", [])
        if pauses:
            st.caption(
                "Khoảng lặng dưới −35 dBFS · "
                + ", ".join(f"{a:.2f}–{b:.2f} s" for a, b in pauses[:12])
            )
        st.caption(
            "HTML và PDF chứa ảnh trích từ video. JSON chỉ chứa số liệu và mốc thời gian."
        )
        buttons = st.columns(3)
        buttons[0].download_button(
            "Tải HTML",
            offline_html(report, images, wave),
            "phan-tich.html",
            "text/html",
        )
        buttons[1].download_button(
            "Tải JSON",
            json.dumps(report, ensure_ascii=False, indent=2).encode(),
            "nhip-dung.json",
            "application/json",
        )
        try:
            pdf = pdf_report(report, images, wave)
        except (OSError, ValueError):
            st.caption("Có thể mở HTML và dùng chức năng In để lưu PDF.")
        else:
            buttons[2].download_button(
                "Tải PDF", pdf, "phan-tich.pdf", "application/pdf"
            )
        st.markdown("#### Đối chiếu hình và lời")
        st.caption(
            "Ảnh ở 10%, 50% và 90% mỗi cảnh. Cảnh báo hình tối hoặc ít chuyển động cần được xem lại bằng mắt."
        )
        for i, (shot, img) in enumerate(zip(shots, images, strict=True)):
            left, right = st.columns([1, 1.35])
            left.image(img, use_column_width=True)
            right.markdown("**" + label(shot) + "**")
            if lines:
                right.text(textwrap.fill(lines[i], width=41))
            if shot["checks"]:
                right.warning(" · ".join(shot["checks"]))
