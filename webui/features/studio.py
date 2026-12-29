"""Local navigation for the combined Streamlit runtime."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from collections import Counter

import streamlit as st
from filelock import FileLock, Timeout

from vn.paths import HOME, ROOT, WORK
from vn.library.store import KINDS
from vn.library.scan import read_json
from vn.storage_space import low_space
from webui.features.vietnamese import JOBS, OUTPUT, queue

PAGES = {
    "overview": ("Tổng quan", "dashboard"),
    "quick": ("Tạo video nhanh", "movie"),
    "product": ("Quảng cáo từ ảnh", "photo_camera"),
    "advanced": ("Tạo video nâng cao", "tune"),
    "script": ("Kịch bản AI", "edit_note"),
    "voice": ("Studio giọng đọc", "mic"),
    "library": ("Thư viện", "video_library"),
    "analysis": ("Phân tích video mẫu", "query_stats"),
    "animation": ("Hoạt hình", "animation"),
    "creative": ("Phim hoạt hình AI", "auto_awesome"),
    "tasks": ("Quản lý tác vụ", "assignment"),
    "settings": ("Cài đặt", "settings"),
}


def go(page):
    st.query_params["view"] = page


def use_local_script():
    st.session_state["studio_engine"] = "Studio Việt · B-roll local"
    st.session_state["studio_script_mode"] = (
        "Dùng kịch bản có sẵn"
        if st.session_state.get("video_script", "").strip()
        else "AI viết theo chủ đề"
    )
    go("advanced")


def use_voice(speaker):
    style = st.session_state.get("vn_keep_style", "Tiêu chuẩn")
    st.session_state["vn_voice_" + style] = speaker
    st.session_state["studio_engine"] = "Studio Việt · B-roll local"
    go("advanced")


def navigation():
    page = st.query_params.get("view", "quick")
    if page not in PAGES:
        page = "quick"
    if st.session_state.get("task_restore_candidate_id") and page != "advanced":
        go("advanced")
        page = "advanced"
    st.set_page_config(
        page_title=PAGES[page][0] + " · MoneyPrinterTurbo",
        page_icon="🎬",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    # Clients reconnecting from an older Studio may send obsolete widget IDs.
    # Keep only named draft fields, never enumerate stale widgets or retain API keys.
    for name in (
        "video_subject",
        "studio_engine",
        "studio_music",
        "studio_captions",
        "studio_dissolve",
        "studio_clips",
        "studio_source",
        "studio_script_mode",
        "vn_base",
        "vn_model",
        "video_script",
        "video_terms",
        "video_script_prompt",
        "custom_system_prompt",
        "duel_light",
        "blade_res",
        "ref_choice",
        "preview_text",
        "preview_voice",
        "vn_voice_Tiêu chuẩn",
        "vn_voice_Review phim",
        *("vn_keep_" + k for k in ("writer", "topic", "style", "length", "fresh")),
        *(
            "lib_keep_" + k
            for k in (
                "search",
                "kind",
                "tags",
                "topic",
                "voice",
                "duration",
                "source",
                "state",
                "style",
                "dates",
                "mode",
            )
        ),
    ):
        if name in st.session_state:
            st.session_state[name] = st.session_state[name]
    st.markdown(
        """<style>
    [data-testid=stSidebar] {min-width:255px;max-width:295px;background:#f0f6f4}
    [data-testid=stSidebar] button[kind=secondary] {background:transparent;border:0}
    [data-testid=stSidebar] button {justify-content:flex-start;border-radius:10px;padding:9px 14px}
    [data-testid=stSidebar] [data-testid=stVerticalBlock] {gap:.32rem}
    [data-testid=stSidebarUserContent] {padding-top:2rem}
    [data-testid=stMainBlockContainer] {padding-top:3rem}
    </style>""",
        unsafe_allow_html=True,
    )
    q = queue()
    with st.sidebar:
        st.markdown("### MoneyPrinterTurbo")
        st.caption("STUDIO  /  LOCAL")
        for key, (title, icon) in PAGES.items():
            st.button(
                title,
                key="open_page_" + key,
                icon=f":material/{icon}:",
                type="primary" if key == page else "secondary",
                width="stretch",
                on_click=go,
                args=(key,),
            )
        st.divider()
        st.caption(
            "Đang tạo MP4"
            if q.busy()
            else f"Máy chủ nội bộ · {st.get_option('server.port')}"
        )
        if page != "quick":
            warning = low_space(HOME)
            if warning:
                st.warning(warning)
    if page == "advanced":
        if st.session_state.get("task_restore_candidate_id"):
            st.session_state.studio_engine = "Nguồn và dịch vụ gốc"
        engine = st.radio(
            "Quy trình dựng",
            ["Studio Việt · B-roll local", "Nguồn và dịch vụ gốc"],
            key="studio_engine",
            horizontal=True,
        )
        if engine.startswith("Studio"):
            from webui.features.vietnamese import render_studio

            render_studio(unified=True, advanced=True)
            st.stop()
    if page in ("advanced", "script", "voice", "settings", "tasks"):
        return page
    if page == "quick":
        from webui.features.vietnamese import render_studio

        render_studio(unified=True)
    elif page == "product":
        from webui.features.product_ad import render_product_ad

        render_product_ad(OUTPUT)
    elif page == "analysis":
        from webui.features.reference import render_analysis

        st.title(PAGES[page][0])
        render_analysis(OUTPUT, JOBS, expanded=True)
    elif page == "animation":
        from webui.features.reference import render_animation

        st.title(PAGES[page][0])
        render_animation(expanded=True)
    elif page == "creative":
        from webui.features.creative import render_creative

        st.title(PAGES[page][0])
        render_creative()
    elif not q.library:
        st.error("Không mở được chỉ mục thư viện.")
    elif page == "library":
        from webui.features.library import render_library

        render_library(q)
    else:
        overview(q)
    st.stop()


def overview(q):
    st.title("Tổng quan")
    st.caption("Số liệu từ thư viện trên máy này")
    rows = q.library.store.rows()
    counts = Counter(r["kind"] for r in rows)
    cols = st.columns(4)
    cols[0].metric("Video riêng biệt", counts["video"])
    cols[1].metric("Bản xuất", sum(r["runs"] for r in rows))
    cols[2].metric("Tài nguyên khác", len(rows) - counts["video"])
    cols[3].metric("Đợi phân tích", sum(r["state"] == "pending" for r in rows))
    a, b = st.columns(2)
    with a:
        with st.container(border=True):
            st.subheader("GPU và lưu trữ")
            try:
                data = subprocess.check_output(
                    [
                        "nvidia-smi",
                        "--query-gpu=name,utilization.gpu,memory.used,memory.total",
                        "--format=csv,noheader,nounits",
                    ],
                    timeout=4,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                name, load, used, total = data.decode().splitlines()[0].split(", ")
                st.write(f"{name} · {load}%")
                st.progress(int(used) / int(total), text=f"VRAM · {used} / {total} MiB")
            except (ValueError, IndexError, OSError, subprocess.SubprocessError):
                st.caption("Chưa đọc được số liệu GPU")
            for disk in dict.fromkeys([HOME.anchor, ROOT.anchor]):
                usage = shutil.disk_usage(disk)
                st.progress(
                    usage.used / usage.total,
                    text=f"{disk} · Còn {usage.free/2**30:.1f} GB",
                )
            st.caption(q.library.status)
            st.button("Cập nhật số liệu")
    with b:
        with st.container(border=True):
            st.subheader("Kho nội dung")
            st.table(
                [{"Nhóm": label, "Số mục": counts[k]} for k, label in KINDS.items()]
            )
    st.subheader("Video mới nhất")
    from webui.features.library import preview

    for col, row in zip(st.columns(3), (r for r in rows if r["kind"] == "video")):
        with col:
            preview(q.library.store, row)
            st.text(row["title"])
            st.button(
                "Xem chi tiết",
                key="recent_" + row["id"],
                on_click=open_item,
                args=(row["id"],),
            )


def open_item(key):
    st.session_state["lib_history"] = [key]
    go("library")


def local_tasks(q):
    if q.busy():
        st.info("Đang dựng · " + q.job["topic"])
        st.button("Theo dõi tiến độ", on_click=go, args=("quick",))
    table = []
    for f in sorted(JOBS.glob("20*.log"), reverse=True):
        done = read_json(f.with_suffix(".done.json"), {})
        result = read_json(f.with_suffix(".library.json"), {})
        state = ("Hoàn tất" if done.get("ok") else "Lỗi") if done else "Chưa có kết quả"
        table.append(
            {
                "Mã lượt": f.stem,
                "Chủ đề": result.get("topic", ""),
                "Trạng thái": state,
                "Giây": round(done.get("seconds", 0), 1),
            }
        )
    if table:
        st.dataframe(table, hide_index=True, width="stretch", height=300)
    st.button("Làm mới danh sách")


def preview_voice(q):
    from vn.studio import TURBO_VOICES, turbo_ready

    presets = read_json(WORK / "model/voices.json", {}).get("presets", {})
    voices = {
        k: v["description"]
        for k, v in presets.items()
        if k in ("Ly", "Ngoc", "Doan", "Binh", "Tuyen", "Vinh")
    }
    if turbo_ready():
        voices = {**TURBO_VOICES, **voices}
    if not voices:
        st.warning("Chưa tìm thấy bộ giọng trên máy.")
        return
    speaker = st.selectbox(
        "Giọng Việt trên máy", list(voices), format_func=voices.get, key="preview_voice"
    )
    st.button("Dùng giọng này trong bản dựng", on_click=use_voice, args=(speaker,))
    st.session_state.setdefault(
        "preview_text", "Bạn có biết vì sao bầu trời đêm lại có nhiều ngôi sao đến vậy?"
    )
    text = st.text_area("Lời đọc thử", max_chars=200, key="preview_text")
    if st.button(
        "Tạo giọng nghe thử", type="primary", disabled=q.busy() or not text.strip()
    ):
        try:
            with (
                st.spinner("Đang tạo giọng trên máy…"),
                q.lock,
                q.library.priority(),
                FileLock(str(WORK / "render.lock"), timeout=0),
                tempfile.TemporaryDirectory(dir=WORK) as folder,
            ):
                if q.busy():
                    st.warning("Đang tạo MP4. Vui lòng đợi lượt xuất hoàn tất.")
                    return
                dest = Path(folder) / "voice.wav"
                env = {
                    k: v
                    for k, v in os.environ.items()
                    if k not in ("OPENAI_API_KEY", "MPT_VN_API_KEY")
                }
                subprocess.run(
                    [
                        env.get("MPT_VN_PYTHON", sys.executable),
                        "-X",
                        "utf8",
                        "-m",
                        "vn.cuda_session",
                    ],
                    input=(
                        json.dumps(["voice", [[text.strip(), str(dest), speaker]], 204])
                        + "\n"
                    ).encode(),
                    cwd=ROOT,
                    env=env,
                    check=True,
                    timeout=150,
                    stdout=subprocess.DEVNULL,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                st.session_state.voice_demo = (text, speaker, dest.read_bytes())
        except Timeout:
            st.warning("GPU đang phục vụ lượt xuất khác.")
        except (OSError, subprocess.SubprocessError):
            st.error("Không tạo được giọng. Kiểm tra CUDA và mô hình giọng trên máy.")
    demo = st.session_state.get("voice_demo")
    if demo and demo[:2] == (text, speaker):
        st.audio(demo[2], format="audio/wav")
        st.download_button("Tải WAV", demo[2], "giong-doc.wav", "audio/wav")


def original_page(
    page, tr, is_desktop, script, settings, audio, open_tts, locales, sync, params_type
):
    q = queue()
    st.title(PAGES[page][0])
    if st.session_state.get("settings_dialog_open"):
        settings()
    if page == "script":
        st.caption("Kịch bản và từ khóa được dùng chung với Tạo video nâng cao.")
        script(st.container(), params_type(video_subject=""))
        st.button("Dùng kịch bản để dựng video", on_click=use_local_script)
    elif page == "voice":
        from webui.features import voice_profiles
        from . import voice_trends
        voice_trends.render(q, use_voice)
        st.divider()
        voice_profiles.render(q, use_voice)
        a, b = st.columns(2)
        with a:
            st.subheader("Nghe thử VieNeu")
            if q.library:
                preview_voice(q)
        with b:
            st.caption("Âm thanh cho chế độ Nguồn và dịch vụ gốc")
            audio(
                st.container(),
                params_type(video_subject=""),
                tr=tr,
                locales=locales,
                open_tts_settings=open_tts,
                sync_provider_widgets=sync,
            )
    elif page == "tasks":
        from webui.features.tasks.panel import _render_task_manager_panel

        st.subheader("Tạo nhanh")
        local_tasks(q)
        st.subheader("Tạo nâng cao")
        _render_task_manager_panel(tr=tr, is_desktop=is_desktop)
    elif page == "settings":
        from webui.settings.navigation import open_settings_dialog

        st.button(
            "Mở cài đặt MoneyPrinterTurbo",
            type="primary",
            on_click=open_settings_dialog,
        )
        st.caption(
            "Cấu hình nhà cung cấp AI, giọng, tư liệu, đăng tải, giao diện, bộ nhớ đệm và sao lưu."
        )
        st.subheader("Studio tiếng Việt")
        st.write(
            "Tạo nhanh dùng Ollama với Qwen 3.5 hoặc API tương thích OpenAI. Khóa API được nhập tại màn hình tạo nhanh."
        )
        st.button("Chọn nguồn viết kịch bản", on_click=go, args=("quick",))
        with st.expander("GPU và mô hình trên máy"):
            from vn.studio import turbo_ready

            st.write(
                "VieNeu V3 Turbo · "
                + ("Sẵn sàng" if turbo_ready() else "Thiếu trọng số")
            )
            for label, folder in (
                ("Whisper Large V3 Turbo", "whisper-large-v3-turbo"),
                ("Âm vị", "phone-ipa"),
            ):
                st.write(
                    label
                    + " · "
                    + (
                        "Có thư mục mô hình"
                        if (WORK / folder).is_dir()
                        else "Chưa tìm thấy"
                    )
                )
            st.caption(
                "Tạo nhanh tự chọn NVENC khi khả dụng. Chọn bộ mã hóa thủ công trong Tạo video nâng cao."
            )
        st.text(f"Video · {OUTPUT}\nMô hình và bộ nhớ đệm · {WORK}\nMã nguồn · {ROOT}")
        st.caption(
            "GPU được ưu tiên cho lượt xuất. Cảnh báo khi còn dưới 30 GB. Dọn tệp tạm sau khi xác minh lượt xuất không dùng cache."
        )
        if q.library:
            from webui.features.library import manage

            manage(q.library)
