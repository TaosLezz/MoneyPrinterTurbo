"""Local Vietnamese production page, launched by MoneyPrinterTurbo Main.py."""

import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
from uuid import uuid4
from datetime import datetime

import streamlit as st
from vn import writer
from vn.studio import TURBO_VOICES, turbo_ready, default_voice

ROOT = Path(__file__).resolve().parents[2]
from vn.paths import HOME, WORK
OUTPUT = HOME / "outputs"
JOBS = WORK / "web_jobs"
STAGES = {
    "plan": (10, "Đang viết kịch bản"),
    "search": (26, "Đang chọn cảnh từ kho video"),
    "voice": (40, "Đang tạo giọng đọc"),
    "listen": (56, "Đang đối chiếu lời đọc với kịch bản"),
    "retry": (62, "Đang đọc lại những câu chưa rõ"),
    "continuity": (66, "Đang thử đọc liền và đối chiếu các điểm nối"),
    "render": (72, "Đang ghép hình, phụ đề và âm thanh"),
    "check": (95, "Đang kiểm tra file MP4"),
    "rewrite": (96, "Đang viết lại và thử giọng cho câu chưa rõ"),
    "remix": (98, "Đang ghép lời mới, cập nhật phụ đề và kiểm tra lại"),
    "finish": (99, "Đang lưu MP4"),
}


class Queue:
    """One GPU task across reruns and tabs. The subprocess survives refresh."""

    def __init__(self):
        self.lock = threading.Lock()
        self.process = None
        self.job = None

    def busy(self):
        return bool(
            self.job and not self.job["done"].is_file() and self.process.poll() is None
        )

    def succeeded(self):
        return bool(
            self.job
            and self.job["done"].is_file()
            and json.loads(self.job["done"].read_text("utf8"))["ok"]
        )

    def start(self, topic, voice, seconds, *, review=False, fresh=False, api=None):
        with self.lock:
            if self.busy():
                return False
            JOBS.mkdir(parents=True, exist_ok=True)
            ident = datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid4().hex[:6]
            path = OUTPUT / f"Video-{ident}.mp4"
            log = JOBS / f"{ident}.log"
            cmd = [
                os.environ.get("MPT_VN_PYTHON", sys.executable),
                "-X",
                "utf8",
                "-u",
                "-m",
                "vn.jobs",
                "--topic=" + topic,
                "--voice",
                voice,
                "--seconds",
                str(seconds),
                "--out",
                str(path),
            ]
            if review:
                cmd.append("--review")
            env = os.environ.copy()
            env["MPT_VN_WRITER"] = "openai" if api else "ollama"
            env.pop("MPT_VN_API_KEY", None)
            env.pop("OPENAI_API_KEY", None)
            if api:
                base, model, token = api
                env.update(
                    MPT_VN_BASE_URL=writer.endpoint(base),
                    MPT_VN_MODEL=model,
                    MPT_VN_API_KEY=token,
                    MPT_VN_API_CONFIRMED="1",
                    MPT_VN_IDLE_SECONDS="0",
                )
            if fresh:
                cache = WORK / "runs" / ident
                cache.mkdir(parents=True, exist_ok=False)
                env["MPT_VN_CACHE"] = str(cache)
                env["MPT_VN_IDLE_SECONDS"] = "0"
                env.pop("MPT_VN_BRIEF", None)
            if (
                self.process
                and self.process.poll() is None
                and (
                    api
                    or fresh
                    or (
                        self.job
                        and (
                            self.job.get("fresh")
                            or self.job.get("api")
                            or self.job["voice"].startswith("v3:")
                            != voice.startswith("v3:")
                        )
                    )
                )
            ):
                self.process.stdin.close()
                self.process.wait(timeout=40)
                self.process = None
            env.pop("PYTHONPATH", None)
            env["MPT_VN_REPORT"] = str(log.with_suffix(".qc.json"))
            log.touch()
            if self.process and self.process.poll() is None:
                try:
                    self.process.stdin.write(
                        (json.dumps([cmd[6:], env["MPT_VN_REPORT"]]) + "\n").encode(
                            "ascii"
                        )
                    )
                    self.process.stdin.flush()
                except (BrokenPipeError, OSError):
                    self.process = None
            if not self.process or self.process.poll() is not None:
                with (JOBS / "worker.log").open("ab") as stream:
                    self.process = subprocess.Popen(
                        cmd,
                        cwd=ROOT,
                        env=env,
                        stdin=subprocess.PIPE,
                        stdout=stream,
                        stderr=subprocess.STDOUT,
                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                    )
            self.job = dict(
                topic=topic,
                review=review,
                api=bool(api),
                fresh=fresh,
                voice=voice,
                seconds=seconds,
                path=path,
                log=log,
                done=log.with_suffix(".done.json"),
            )
            return True


@st.cache_resource
def queue():
    return Queue()


def show_timings(path):
    log = JOBS / (path.stem.removeprefix("Video-") + ".log")
    if not log.exists():
        return
    times = {}
    phone_time = 0.0
    for line in log.read_text("utf8", errors="replace").splitlines():
        fields = line.split()
        if (
            len(fields) >= 3
            and fields[0] in ("STAGE", "TIME")
            and fields[2].endswith("s")
        ):
            try:
                elapsed = float(fields[2][:-1])
                if fields[1] == "logic":
                    elapsed += times.get("logic", 0.0)
                times[fields[1]] = elapsed
                if fields[1] == "phones":
                    phone_time += times["phones"]
            except ValueError:
                continue
    if "plan" not in times or "total" not in times:
        return
    times["plan"] -= times.get("logic", 0.0) + times.get("premise", 0.0)
    with st.expander(f"Thời gian xử lý · {times['total']:.2f} giây"):
        labels = [
            ("premise", "Xác định nguyên nhân và kết quả"),
            ("plan", "Viết kịch bản"),
            ("logic", "Rà và sửa mâu thuẫn"),
            ("search", "Chọn cảnh"),
            ("initial_voice", "Tạo giọng lần đầu"),
            ("initial_check", "Đối chiếu lời đọc"),
            ("pairs", "Tạo và kiểm tra lượt đọc liền"),
            ("retry_1", "Đọc lại và chọn giọng · đợt 1"),
            ("retry_2", "Đọc lại và chọn giọng · đợt 2"),
            ("continuity", "Đọc liền và chọn tổ hợp giọng"),
            ("render", "Dựng và xuất MP4"),
            ("check", "Kiểm tra MP4 và lưu kết quả"),
            ("rewrite", "Viết lại, đọc thử và kiểm tra bản ghép mới"),
            ("finish", "Lưu kết quả cuối"),
        ]
        st.table(
            [
                {"Công đoạn": label, "Giây": f"{times[key]:.3f}"}
                for key, label in labels
                if key in times
            ]
        )
        if phone_time:
            st.caption(
                f"Nhận dạng âm vị mất {phone_time:.2f} giây, đã tính trong các bước đối chiếu và chọn giọng."
            )
        st.caption(
            "Tổng thời gian gồm cả khâu chuẩn bị. Các bước đã lưu có thể hoàn thành trong chưa đầy một giây."
        )


def show_comparison(path):
    report = JOBS / (path.stem.removeprefix("Video-") + ".qc.json")
    if not report.is_file():
        return
    rows = json.loads(report.read_text("utf8"))
    if rows and rows[0].get("logic"):
        edits = rows[0]["logic"]["edits"]
        with st.expander(f"Rà soát kịch bản · {len(edits)} câu đã sửa trước khi đọc"):
            if not edits:
                st.caption("Không phát hiện mâu thuẫn trong bản được chọn.")
            for edit in edits:
                st.text(f'Câu {edit["id"]} · {edit["reason"]}')
                st.text(
                    edit["before"] + " → " + (edit["after"] or "Đã lược bỏ câu trùng")
                )
    unit = "cụm" if any("rhythm" in row for row in rows) else "câu"
    mixed = all("mix" in row for row in rows)
    exact = sum(not row.get("mix", row)["errors"] for row in rows)
    with st.expander(
        f"Đối chiếu lời đọc · {exact}/{len(rows)} {unit} khớp chữ"
        + (" trong MP4" if mixed else "")
    ):
        st.caption(
            (
                "Whisper đã kiểm tra cả giọng gốc và âm thanh trong MP4."
                if mixed
                else "Whisper chép lại giọng đọc trước khi ghép nhạc."
            )
            + " Câu lệch chữ có thể do nhận dạng hoặc phát âm."
        )
        if unit == "cụm":
            st.caption(
                f"Review phim · Nhịp B · {sum(r['words'] for r in rows)} tiếng. Điểm nhịp dựa trên tốc độ, vị trí ngắt và độ liền mạch, chỉ dùng để so sánh lượt đọc."
            )
            joins = [r["join"] for r in rows if "join" in r]
            if joins:
                st.caption(
                    f"Đọc liền nhiều cảnh · {sum(bool(r.get('continuous')) for r in rows)}/{len(rows)} cụm lấy từ lượt đọc dài. "
                    f"Cần nghe lại {sum(bool(j['flags']) for j in joins)}/{len(joins)} điểm nối. "
                    "Các phép đo cao độ, âm lượng và tốc độ chỉ phản ánh sự thay đổi âm thanh."
                )
        for i, row in enumerate(rows, 1):
            status = "Cần nghe lại" if row["review"] else "Khớp"
            if row.get("original"):
                status += " · Đã tự viết lại"
            if row.get("retried"):
                status += f' · Tự chọn lượt {row["selected_take"]} trong {row.get("take_count",2)} lượt đọc'
            st.markdown(f"**{unit.capitalize()} {i} · {status}**")
            join = row.get("join")
            if join and "semitones" in join:
                st.caption(
                    f"So với cuối cụm trước · Cao độ {join['semitones']:+.1f} bán âm · Âm lượng {join['db']:+.1f} dB · Nhịp {join['rate']:+.2f} tiếng/giây"
                )
            if join and join["flags"]:
                st.warning("Nghe lại chỗ chuyển giọng · " + ", ".join(join["flags"]))
            rhythm = row.get("mix", row).get("rhythm")
            if rhythm:
                st.caption(
                    f"Nhịp kể {rhythm['score']:.0f}/100 · {rhythm['rate']:.2f} tiếng/giây khi nói · {len(rhythm['misplaced'])} chỗ ngắt cần kiểm tra"
                )
                for pause in rhythm["misplaced"]:
                    st.warning(
                        f"Khoảng nghỉ {pause['end']-pause['start']:.2f} giây ở giây {pause['start']:.2f} trong cụm."
                    )
            if row.get("original"):
                st.text("Ban đầu · " + row["original"])
                st.text("Lời mới · " + row["expected"])
            else:
                st.text("Gốc   · " + row["expected"])
            st.text(row["model"].title() + " · " + row["heard"])
            if row["secondary"]:
                st.text("Small · " + row["secondary"]["heard"])
            if row["differences"]:
                st.text(
                    "  ·  ".join(
                        (d["expected"] or "∅") + " → " + (d["heard"] or "∅")
                        for d in row["differences"]
                    )
                )
            for label, part in [
                ("Gốc", row),
                ("Sau căn thời lượng", row.get("timed", {})),
                ("Bản ghép", row.get("mix", {})),
            ]:
                evidence = part.get("phones")
                if not evidence:
                    continue
                if evidence["flags"]:
                    for item in evidence["flags"]:
                        st.warning(
                            f"{label} · Nghe lại “{item['expected']}” ở {item['ms']/1000:.2f} giây trong câu. Nghi ngờ {item.get('component','âm đầu')} {item['contrast']}."
                        )
                elif label == "Bản ghép":
                    st.caption(
                        f"Âm vị · Đã đối chiếu {evidence['checked']}/{part['words']} tiếng. Không có cảnh báo âm vị."
                    )
            if row["acoustic"]:
                st.caption(" · ".join(row["acoustic"]))
            if row.get("timed", {}).get("errors"):
                st.text("Sau căn thời lượng · " + row["timed"]["heard"])
            if "mix" in row:
                st.text("MP4 · " + row["mix"]["heard"])
                if row["mix"]["acoustic"]:
                    st.caption(" · ".join(row["mix"]["acoustic"]))


def render_studio():
    st.set_page_config(
        page_title="Video tiếng Việt · MoneyPrinterTurbo", page_icon="🎬", layout="wide"
    )
    st.markdown(
        """<style>
    #MainMenu,footer,header {visibility:hidden}
    .block-container {max-width:1010px;padding:42px 24px 24px}
    .brand {color:#11685e;letter-spacing:1.7px;font-size:13px;font-weight:750}
    .badge {float:right;color:#17624d;background:#dff6eb;border-radius:18px;padding:6px 13px;letter-spacing:0;font-size:13px}
    h1 {font-size:2.15rem!important;letter-spacing:-1.1px}
    [data-testid="stForm"] {border-radius:18px;padding:25px 26px 24px}
    [data-testid="stFormSubmitButton"] button {border-radius:10px;min-height:48px;font-weight:700}
    video {border-radius:14px;max-height:468px;background:#0b1829}
    [data-testid="stVideo"] {max-width:265px;margin:auto}
    .sublabel {font-size:13px;font-weight:700;letter-spacing:1px;margin:2px 0 12px;color:#567170}
    </style><div class="brand">MONEYPRINTERTURBO <span class="badge">● &nbsp; Chạy trên máy này</span></div>""",
        unsafe_allow_html=True,
    )
    st.title("Tạo video tiếng Việt")
    st.caption(
        "Video dọc 9:16  ·  720 × 1280  ·  Phụ đề tự động  ·  Nhạc nền và hiệu ứng"
    )
    if os.environ.get("MPT_VN_LOCAL") == "1" and st.get_option("server.address") in (
        "127.0.0.1", "localhost", "::1"
    ):
        from webui.features.reference import render_reference

        render_reference(OUTPUT, JOBS)
    voices_file = WORK / "model/voices.json"
    if not voices_file.is_file():
        st.warning("Chưa tìm thấy bộ giọng VieNeu. Xem vn/HUONG-DAN.md để cấu hình thư mục mô hình.")
        return
    presets = json.loads(voices_file.read_text("utf8"))["presets"]
    labels = {
        v: presets[v]["description"]
        for v in ["Ly", "Ngoc", "Doan", "Binh", "Tuyen", "Vinh"]
    }
    if turbo_ready():
        labels.update(TURBO_VOICES)
    q = queue()
    busy = q.busy()
    left, right = st.columns([1.65, 1], gap="large")
    with left:
        backend = st.selectbox(
            "Nguồn viết kịch bản",
            ["Ollama · Qwen 3.5 (local)", "OpenAI / API tương thích ChatGPT"],
            disabled=busy,
        )
        api = None
        if backend.startswith("OpenAI"):
            st.caption(
                "Dùng Chat Completions cho kịch bản và sửa lời. Chọn cảnh, giọng đọc và dựng phim trên máy. Chỉ nhập khóa dành cho máy chủ bạn chọn."
            )
            base = st.text_input(
                "Base URL",
                value=os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1"),
            )
            model = st.text_input(
                "Model API", value=os.getenv("OPENAI_MODEL", "gpt-4.1-mini")
            )
            token = st.text_input(
                "API key",
                type="password",
                help="Để trống nếu máy chủ riêng không yêu cầu khóa.",
            )
            consent = st.checkbox(
                "Tôi đồng ý gửi nội dung đến Base URL đã chọn và chấp nhận phí API nếu có (tối đa 3 yêu cầu mỗi video).",
                key="vn_api_consent_v3_" + str((base, model)),
            )
            api = (base.strip(), model.strip(), token.strip())
        topic = st.text_area(
            "Chủ đề video",
            placeholder="Ví dụ: Robot hút bụi tìm đường thế nào?",
            max_chars=200,
            height=104,
        )
        style = st.radio(
            "Phong cách kể",
            ["Tiêu chuẩn", "Review phim"],
            horizontal=True,
            disabled=busy,
            help="Review phim dùng nhịp B, rà mâu thuẫn trước khi đọc và chọn các lượt đọc ăn khớp với nhau. Video 30 giây dùng 110–130 tiếng.",
        )
        with st.form("local_movie"):
            voice = st.selectbox(
                "Giọng đọc",
                list(labels),
                format_func=labels.get,
                key="vn_voice_" + style,
                index=list(labels).index(default_voice(style == "Review phim", labels)),
            )
            seconds = st.selectbox(
                "Thời lượng",
                list(range(10, 61, 5)),
                index=2,
                format_func=lambda n: f"{n} giây",
            )
            fresh = st.checkbox(
                "Tạo mới, không dùng cache",
                help="Khởi động tiến trình mới và tạo lại kịch bản, giọng, phép kiểm tra và video. Vẫn sử dụng mô hình và kho cảnh trên máy.",
            )
            submit = st.form_submit_button(
                "Đang tạo video…" if busy else "Tạo video MP4",
                type="primary",
                use_container_width=True,
                disabled=busy,
            )
        if submit:
            topic = " ".join(topic.split())
            if api:
                try:
                    writer.endpoint(api[0])
                    if not api[1] or not consent:
                        raise ValueError(
                            "Điền model và xác nhận sử dụng API cho video này."
                        )
                except ValueError as exc:
                    st.warning(str(exc))
                    return
            if not topic:
                st.warning("Hãy nhập chủ đề trước khi tạo video.")
            elif q.start(
                topic,
                voice,
                seconds,
                review=style == "Review phim",
                fresh=fresh,
                api=api,
            ):
                st.rerun()
        job = q.job
        if job:
            log = job["log"].read_text("utf8", errors="replace")
            if busy:
                step = next(
                    (
                        line[5:]
                        for line in reversed(log.splitlines())
                        if line.startswith("STEP ")
                    ),
                    "plan",
                )
                value, msg = STAGES.get(step, STAGES["plan"])
                elapsed = max(0, int(time.time() - job["log"].stat().st_ctime))
                st.progress(value, text=f"{msg}…  {elapsed // 60:02}:{elapsed % 60:02}")
                st.caption(
                    f'{job["topic"]} · {labels[job["voice"]]} · {job["seconds"]} giây'
                    + (" · Review phim B" if job.get("review") else "")
                )
            elif not q.succeeded() or not job["path"].is_file():
                st.error(
                    "Chưa tạo được video. Bạn có thể thử lại sau khi kiểm tra thông tin bên dưới."
                )
                with st.expander("Chi tiết lỗi"):
                    st.code(log[-1600:])
            else:
                st.success("Đã xuất MP4 và kiểm tra đồng bộ âm thanh.")
                qc = job["log"].with_suffix(".qc.json")
                if qc.is_file():
                    changed = [
                        str(i)
                        for i, r in enumerate(json.loads(qc.read_text("utf8")), 1)
                        if r.get("original")
                    ]
                    if changed:
                        st.caption(
                            (
                                "Đã cập nhật lời và phụ đề cho cụm "
                                if job.get("review")
                                else "Đã tự viết lại và cập nhật phụ đề cho câu "
                            )
                            + ", ".join(changed)
                            + "."
                        )
                for line in log.splitlines():
                    if line.startswith("Cần nghe lại") and not line.endswith("[]"):
                        st.warning(line)
                st.caption("Đã lưu trên máy")
                st.code(str(job["path"]), language=None)
    with right:
        ready = bool(job and not busy and q.succeeded() and job["path"].exists())
        previous = sorted(
            OUTPUT.glob("Video-*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True
        )
        if ready:
            path = job["path"]
        elif previous:
            path = previous[0]
        else:
            path = OUTPUT / "JuniorAI-01.mp4"
        title = (
            "VIDEO VỪA TẠO"
            if ready
            else ("VIDEO GẦN NHẤT" if previous else "VIDEO MẪU  /  JUNIOR AI")
        )
        st.markdown(f'<div class="sublabel">{title}</div>', unsafe_allow_html=True)
        if path.exists():
            st.video(str(path))
            if ready:
                st.caption(
                    f'{job["topic"]} · {labels[job["voice"]]} · {job["seconds"]} giây'
                    + (" · Review phim B" if job.get("review") else "")
                )
            if path.name.startswith("Video-"):
                st.download_button(
                    "Tải MP4",
                    path.read_bytes(),
                    file_name=path.name,
                    mime="video/mp4",
                    use_container_width=True,
                )
    if not busy and path.is_file() and path.name.startswith("Video-"):
        show_comparison(path)
        show_timings(path)
    if busy:
        time.sleep(1.8)
        st.rerun()
