"""Topic-only local sitcom generation."""

import os, sys, subprocess, json, re
import streamlit as st
from vn.paths import ROOT, HOME


def render_sitcom():
    st.subheader("Tiệm bánh nhà Mì · Hoạt hình ba nhân vật")
    st.caption(
        "Bố Bình, mẹ Ly và Vinh đối thoại trong cùng một cảnh · 16:9 · Tạo trên máy bằng Ollama, VieNeu và GPU NVIDIA."
    )
    with st.form("sitcom_form"):
        topic = st.text_input(
            "Chủ đề hội thoại", max_chars=80, placeholder="Tại sao vàng tăng giá?"
        )
        start = st.form_submit_button("Tạo hoạt hình ba nhân vật", type="primary")
    if start and not topic.strip():
        st.warning("Nhập chủ đề để bắt đầu.")
    elif start:
        with st.status("Đang làm phim", expanded=True) as status:
            result = None
            env = os.environ.copy()
            env.pop("PYTHONPATH", None)
            with subprocess.Popen(
                [
                    env.get("MPT_VN_PYTHON", sys.executable),
                    "-B",
                    "-X",
                    "utf8",
                    "-u",
                    "-m",
                    "vn.sitcom",
                ],
                cwd=ROOT,
                env=env,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                encoding="utf8",
                errors="replace",
            ) as p:
                p.stdin.write(topic.strip())
                p.stdin.close()
                error = "Không dựng được video. Kiểm tra môi trường giọng Việt, GPU và FFmpeg."
                for line in p.stdout:
                    line = line.strip()
                    if line.startswith("STEP "):
                        st.write(line[5:])
                    if line == "BUSY":
                        error = "Đang có video khác sử dụng GPU. Hãy thử lại sau."
                    if (
                        line == "OLLAMA"
                        or "Ollama" in line
                        and not line.startswith("STEP")
                    ):
                        error = "Kiểm tra Ollama và qwen3.5:4b rồi thử lại."
                    if re.fullmatch(r"DONE Sitcom-[a-f0-9]{12}\.mp4", line):
                        result = line[5:]
                if p.wait() or not result:
                    status.update(label=error, state="error")
                    return
            st.session_state.sitcom_movie = result
            status.update(label="Đã dựng xong", state="complete", expanded=False)
    if name := st.session_state.get("sitcom_movie"):
        video = HOME / "outputs" / name
        if video.is_file():
            st.video(str(video))
            st.download_button(
                "Tải phim MP4", video.read_bytes(), file_name=name, mime="video/mp4"
            )
            with st.expander("Xem lời thoại"):
                for k, t in json.loads(video.with_suffix(".json").read_text("utf8"))[1]:
                    st.text(["Bố Bình", "Mẹ Ly", "Vinh"][int(k)] + " · " + t)
