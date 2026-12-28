"""Reference audio and model comparison in the unified Vietnamese voice page."""
import contextlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

import streamlit as st
from filelock import FileLock, Timeout
from vn import profiles
from vn.paths import ROOT, WORK


def preview(voice, text):
    with tempfile.TemporaryDirectory(dir=WORK) as folder:
        dest = Path(folder) / "demo.wav"
        requests = [["voice", [[text, str(dest), voice]], 204],
                    ["verify_speaker", [voice, [str(dest)]], 0]]
        started = time.monotonic()
        process = subprocess.run(
            [os.getenv("MPT_VN_PYTHON", sys.executable), "-X", "utf8", "-m", "vn.cuda_session"],
            cwd=ROOT, timeout=240, capture_output=True, check=True,
            input="".join(json.dumps(r) + "\n" for r in requests).encode(),
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            env={k:v for k,v in os.environ.items() if k not in ("OPENAI_API_KEY", "MPT_VN_API_KEY")},
        )
        results = [json.loads(row[7:]) for row in process.stdout.splitlines() if row.startswith(b"RESULT ")]
        if len(results) != 2:
            raise ValueError("Thiếu kết quả so sánh giọng.")
        return dest.read_bytes(), results[1][0], time.monotonic()-started


def render(q, use_voice):
    st.subheader("Hồ sơ giọng tham chiếu")
    st.caption("Chọn một đoạn chỉ có một người nói, ít nhạc nền. Mẫu và lời chép được lưu trên máy.")
    with st.expander("Thêm giọng từ âm thanh hoặc video"):
        source = st.file_uploader("Mẫu WAV, MP3, M4A, FLAC, MP4 hoặc MOV",
                                  type=["wav", "mp3", "m4a", "flac", "mp4", "mov"],
                                  key="voice_source")
        a, b = st.columns(2)
        start = a.number_input("Bắt đầu (giây)", 0.0, 86400.0, 0.0, 0.1)
        duration = b.slider("Độ dài mẫu (giây)", 3, 12, 8)
        if source:
            try:
                sample = profiles.normalize(source.getvalue(), start, duration)
            except (OSError, subprocess.SubprocessError, ValueError):
                st.warning("Không đọc được đoạn này. Chọn ít nhất 3 giây có lời nói rõ.")
            else:
                st.audio(sample, format="audio/wav")
                name = st.text_input("Tên hồ sơ", max_chars=48)
                transcript = st.text_area("Chép đúng lời trong đoạn mẫu", max_chars=600)
                allowed = st.checkbox("Tôi có quyền sử dụng giọng này làm mẫu.", key="rights_"+source.file_id)
                if st.button("Lưu hồ sơ", disabled=not allowed):
                    try:
                        key = profiles.save(sample, name, transcript)
                        st.session_state["voice_reference"] = key
                        st.success("Đã lưu mẫu trên máy.")
                    except (ValueError, OSError) as exc:
                        st.error(str(exc))
    labels = profiles.labels()
    keys = [profiles.profile_id(v) for v in labels if v.startswith("v3:ref-")]
    if not keys:
        return
    key = st.selectbox("Hồ sơ trên máy", keys, key="voice_reference",
                       format_func=lambda k: labels["v3:ref-"+k].replace(" · VieNeu V3 Turbo", ""))
    try:
        wav, info = profiles.load("v3:ref-"+key)
    except (OSError, ValueError):
        st.error("Không xác thực được hồ sơ. Hãy lưu lại giọng mẫu.")
        return
    st.audio(wav.read_bytes(), format="audio/wav")
    st.caption(info["text"])
    text = st.text_area("Câu so sánh A/B", "Vì sao phải kiểm tra trụ sau mưa? Trận mưa lớn vừa rồi đã tạnh hẳn.",
                        max_chars=180).strip()
    st.caption("Hai model dùng cùng một mẫu. Điểm tương đồng cosine càng cao, âm sắc càng gần mẫu. Đây là chỉ báo thử nghiệm. F5 ViVoice chỉ dùng phi thương mại.")
    if st.button("Nghe so sánh A/B", disabled=q.busy() or not text):
        try:
            with (q.lock, q.library.priority() if q.library else contextlib.nullcontext(),
                  FileLock(str(WORK / "render.lock"), timeout=0)):
                if q.busy():
                    st.warning("Đợi lượt xuất hiện tại hoàn tất.")
                    return
                from vn.producer import wait_gpu
                for prefix, engine in profiles.ENGINES.items():
                    with st.spinner("Đang chuẩn bị " + engine):
                        try:
                            wait_gpu(60)
                            st.session_state["compare_"+prefix] = (key, text, preview(prefix+key, text))
                        except (OSError, ValueError, subprocess.SubprocessError, RuntimeError):
                            st.error(engine + " chưa chạy được. Kiểm tra GPU và bộ model local.")
        except Timeout:
            st.warning("GPU đang được sử dụng.")
    for col, (prefix, engine) in zip(st.columns(2), profiles.ENGINES.items()):
        with col:
            st.write(engine)
            result = st.session_state.get("compare_"+prefix)
            if result and result[:2] == (key, text):
                audio, score, elapsed = result[2]
                st.audio(audio, format="audio/wav")
                st.caption(f"Tương đồng {score:.3f} · {elapsed:.1f} giây gồm nạp model")
            st.button("Dùng " + engine, key="apply_"+prefix, on_click=use_voice, args=(prefix+key,))
    st.divider()
