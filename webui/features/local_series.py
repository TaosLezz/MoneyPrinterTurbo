import sys
import os
import subprocess
import uuid
import json
import re
from datetime import datetime
import streamlit as st
from vn.paths import ROOT


def section(videos):
    st.subheader("Loạt 5 phim ngắn · Local")
    st.caption(
        "Qwen 3.5 · Tự thử giọng từng tập · Dọc 9:16. Chủ đề đại dương dùng năm cảnh minh họa riêng. Chủ đề khác dùng đồ họa chữ."
    )
    with st.form("local_series_form"):
        topic = st.text_input(
            "Chủ đề loạt phim", max_chars=100, placeholder="Bí ẩn đại dương"
        )
        start = st.form_submit_button("Tạo 5 phim local", type="primary")
    if start and not topic.strip():
        st.warning("Hãy nhập chủ đề.")
    if start and topic.strip():
        folder = videos / ("series-" + uuid.uuid4().hex)
        folder.mkdir(parents=True)
        st.session_state.local_series_folder = folder.name
        with st.status("Đang làm phim trên máy", expanded=True) as status:
            with subprocess.Popen(
                [
                    sys.executable,
                    "-B",
                    "-X",
                    "utf8",
                    "-u",
                    "-m",
                    "app.creative.local_series",
                    str(folder),
                ],
                cwd=ROOT,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                env={**os.environ, "PYTHONUTF8": "1"},
                encoding="utf8",
                errors="replace",
            ) as proc:
                proc.stdin.write(topic.strip())
                proc.stdin.close()
                with (folder / "progress.log").open("w", encoding="utf8") as log:
                    for line in proc.stdout:
                        if line.startswith(
                            ("Viết ", "Thử giọng ", "Dựng phim ", "Xong tập ")
                        ):
                            st.write(line.strip())
                            print(line.strip(), file=log, flush=True)
                        elif "Error:" in line or "Timeout:" in line:
                            print(line.split(":")[0][:60], file=log, flush=True)
                if proc.wait():
                    status.update(
                        state="error",
                        label="Tác vụ dừng. Kiểm tra Ollama, GPU và môi trường giọng Việt.",
                    )
                else:
                    status.update(state="complete", label="Đã dựng xong 5 phim")
    history = {}
    for plan in videos.glob("series-*/plan.json"):
        if (
            not re.fullmatch(r"series-[0-9a-f]{32}", plan.parent.name)
            or plan.parent.is_symlink()
        ):
            continue
        try:
            when = datetime.fromtimestamp(plan.stat().st_mtime).strftime(
                "%Y-%m-%d %H:%M"
            )
            topic = json.loads(plan.read_text("utf8"))["topic"]
            history[plan.parent.name] = f"{when} · {topic} · {plan.parent.name[-5:]}"
        except (OSError, ValueError, TypeError, KeyError):
            continue
    if history:
        keys = sorted(history, key=history.get, reverse=True)
        if start or st.session_state.get("series_history") not in keys:
            st.session_state.series_history = (
                st.session_state.get("local_series_folder")
                if st.session_state.get("local_series_folder") in keys
                else keys[0]
            )
        key = st.selectbox(
            "Loạt phim đã tạo", keys, key="series_history", format_func=history.get
        )

        cols = st.columns(3)
        for i in range(5):
            d = videos / key / str(i)
            film = d / "film.mp4"
            if (
                film.is_file()
                and (d / "story.json").is_file()
                and (d / "cast.json").is_file()
            ):
                with cols[i % 3]:
                    st.write(json.loads((d / "story.json").read_text("utf8"))[0])
                    st.video(str(film))
                    st.caption(json.loads((d / "cast.json").read_text())[0]["voice"])
                    st.download_button(
                        f"Tải tập {i+1}",
                        film.read_bytes(),
                        file_name=f"Tap-{i+1}.mp4",
                        mime="video/mp4",
                        key=f"series_dl{i}",
                    )
