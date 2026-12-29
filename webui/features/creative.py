"""Creative Engine page: storyboards, drafts, finished videos and their review.

Rendering runs in its own process and keeps going when the page is closed.
"""

import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import streamlit as st

from app.creative import kits, pipeline, render
from app.creative.contracts import RUBRIC, QualityReport, Storyboard, load
from webui.features import creative_models

ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = ROOT / "app" / "creative" / "examples"
FORMATS = {
    "what_if": "Điều gì xảy ra nếu", "size_comparison": "So sánh kích thước",
    "cinematic_journey": "Hành trình điện ảnh", "animated_story": "Truyện có nhân vật",
    "satisfying_loop": "Vòng lặp thỏa mãn", "stick_figure": "Người que",
    "infographic": "Đồ họa thông tin", "science_explainer": "Giải thích khoa học",
}
STAGES = {"sound": "Âm thanh", "shots": "Dựng hình", "join": "Ghép video", "done": "Xong"}


def videos():
    return render.HOME / "videos"


def boards():
    """Storyboards that load, generated and rendered ones first. Broken files are skipped."""
    found = {}
    examples = sorted(EXAMPLES.rglob("*.json"), key=lambda p: (p.parent.name != "ocean", p))
    for path in [*sorted(videos().glob("*/directed.json")), *examples]:
        try:
            found[path] = load(Storyboard, path)
        except (OSError, ValueError):
            continue
    return found


def running(folder: Path) -> bool:
    try:
        pid = json.loads((folder / "job.json").read_text("utf-8"))["pid"]
    except (OSError, ValueError, KeyError):
        return False
    if os.name == "nt":
        listed = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"],
                                capture_output=True, text=True, creationflags=render.QUIET)
        return str(pid) in listed.stdout
    try:
        os.waitpid(pid, os.WNOHANG)  # our own finished child would look alive
    except (ChildProcessError, OSError):
        pass
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def start(path: Path, folder: Path, draft: bool):
    folder.mkdir(parents=True, exist_ok=True)
    command = [sys.executable, "-X", "utf8", "-m", "app.creative", str(path), "--out", str(folder)]
    with (folder / "job.log").open("wb") as log:
        process = subprocess.Popen(
            command + (["--draft"] if draft else []), cwd=ROOT, stdin=subprocess.DEVNULL,
            stdout=log, stderr=subprocess.STDOUT, creationflags=render.QUIET,
        )
    (folder / "job.json").write_text(json.dumps({"pid": process.pid, "at": time.time()}), "utf-8")


def stop(folder: Path):
    """End a build and its Blender workers. Finished frames are kept for next time."""
    if not running(folder):
        return
    pid = json.loads((folder / "job.json").read_text("utf-8"))["pid"]
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"],
                       capture_output=True, creationflags=render.QUIET)
    else:
        os.kill(pid, signal.SIGTERM)


def last_line(folder: Path) -> str:
    try:
        lines = (folder / "job.log").read_text("utf-8", "replace").splitlines()
    except OSError:
        return ""
    line = next((x.strip() for x in reversed(lines) if x.strip()), "")
    stage, _, rest = line.partition(" ")
    return f"{STAGES[stage]} {rest}" if stage in STAGES else line


def show_review(folder: Path):
    path = folder / "review" / "report.json"
    if not path.is_file():
        st.caption("Chưa có báo cáo chất lượng cho bản này.")
        return
    report = load(QualityReport, path)
    total = report.total
    if total is None:
        st.warning("Đã đo kỹ thuật, chưa có người xem và chấm.")
    else:
        verdict = "Đạt" if report.passed else "Chưa đạt"
        st.metric("Điểm nội bộ", f"{total:g}/100", verdict, delta_color="off")
        st.dataframe(
            [{"Mục": k, "Điểm": f"{s.points:g}/{RUBRIC[k]}", "Căn cứ": s.evidence}
             for k, s in report.scores.items()],
            hide_index=True, width="stretch",
        )
    if report.findings:
        with st.expander(f"Lỗi đã ghi nhận ({len(report.findings)})"):
            for f in report.findings:
                st.write(f"**{f.start:.1f}–{f.end:.1f}s · {f.severity}** · {f.evidence}")


def render_creative():
    st.caption("Hoạt hình dựng từ storyboard, chạy trên máy này và không gọi API trả phí.")
    creative_models.section(videos())
    found = boards()
    if not found:
        st.info("Chưa có storyboard nào đọc được.")
        return
    path = st.selectbox(
        "Storyboard", list(found), key="creative_board",
        format_func=lambda p: found[p].title,
    )
    board = found[path]
    seconds = board.frames()[-1][1] / board.fps
    st.write(f"{FORMATS.get(board.format.value, board.format.value)} · {seconds:.0f} giây · "
             f"{len(board.shots)} cảnh · {board.width}×{board.height}")
    folder = videos() / board.id
    busy = running(folder)
    draft = st.toggle("Bản nháp nửa cỡ, nhanh hơn", value=True, key="creative_draft")
    problems = pipeline.check(board)
    for problem in problems:
        st.warning(problem)
    if st.button("Dựng video", type="primary", disabled=busy or bool(problems), key="creative_start"):
        try:
            render.blender()
        except render.RenderError as exc:
            if any(s.method.value == "blender" for s in board.shots):
                st.error(str(exc))
                return
        start(path, folder, draft)
        st.rerun()
    if busy:
        st.info(f"Đang dựng · {last_line(folder)}")
        refresh, cancel, _ = st.columns([1, 1, 3])
        refresh.button("Cập nhật tiến độ", key="creative_refresh")
        if cancel.button("Dừng", key="creative_stop"):
            stop(folder)
            time.sleep(1)
            st.rerun()
    elif (folder / "job.log").is_file() and not list(folder.glob("*.mp4")):
        st.error(f"Lượt dựng dừng giữa chừng: {last_line(folder)}")
    finished = sorted(folder.glob("*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True)
    finished = [p for p in finished if ".part" not in p.name]
    details = st.container()
    if finished:
        left, details = st.columns([1, 2])
        left.video(str(finished[0]))
    with details:
        if finished:
            show_review(folder)
        with st.expander("Các cảnh", expanded=not finished):
            st.dataframe(
                [{"Cảnh": s.id, "Giây": round(s.duration, 1), "Hình": s.visual,
                  "Lời": s.narration, "Kit": s.kit} for s in board.shots],
                hide_index=True, width="stretch",
            )
        if board.facts or pipeline.credits(board):
            with st.expander("Số liệu và nguồn"):
                for fact in board.facts:
                    st.write(f"- {fact.claim}")
                    for source in fact.sources:
                        st.caption(f"[{source.title}]({source.url})")
                    if fact.check:
                        st.caption(fact.check)
                for credit in pipeline.credits(board):
                    st.caption(credit)
    with st.expander("Kit hình đang có"):
        for name, module in kits.available().items():
            st.write(f"**{name}** · {module.SUMMARY}")
