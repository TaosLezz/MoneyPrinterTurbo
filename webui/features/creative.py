"""Creative Engine page: storyboards, drafts, finished videos and their review.

Rendering runs in its own process and keeps going when the page is closed.
"""

from datetime import datetime
from pathlib import Path

import streamlit as st

from app.creative import kits, pipeline, render
from app.creative.contracts import RUBRIC, QualityReport, Storyboard, load
from app.creative.planner.research import is_unverified
from webui.features import creative_models, creative_topic
from webui.features.creative_jobs import ROOT, follow, last_line, launch, running

EXAMPLES = ROOT / "app" / "creative" / "examples"
FORMATS = {
    "what_if": "Điều gì xảy ra nếu", "size_comparison": "So sánh kích thước",
    "cinematic_journey": "Hành trình điện ảnh", "animated_story": "Truyện có nhân vật",
    "satisfying_loop": "Vòng lặp thỏa mãn", "stick_figure": "Người que",
    "infographic": "Đồ họa thông tin", "science_explainer": "Giải thích khoa học",
}


def videos():
    return render.HOME / "videos"


def boards():
    """Storyboards that load: written from topics first, newest on top, then examples.
    Broken files are skipped."""
    found = {}
    examples = sorted(EXAMPLES.rglob("*.json"), key=lambda p: (p.parent.name != "ocean", p))
    made = {*videos().glob("*/directed.json"), *videos().glob("*/*/directed.json")}
    for path in [*sorted(made, key=lambda p: p.stat().st_mtime, reverse=True), *examples]:
        try:
            found[path] = load(Storyboard, path)
        except (OSError, ValueError):
            continue
    return found


def labels(found: dict[Path, Storyboard]) -> dict[Path, str]:
    """A different name for each: the browser sends back the name that was chosen, so
    of two storyboards with one title the wrong one would be built."""
    names = {}
    for path, board in found.items():
        made = videos() in path.parents
        when = f"{datetime.fromtimestamp(path.stat().st_mtime):%d/%m %H:%M}" if made else "có sẵn"
        name, number = f"{board.title} · {when}", 2
        while name in names.values():
            name, number = f"{board.title} · {when} ({number})", number + 1
        names[path] = name
    return names


def gathered(problems: list[str]) -> list[str]:
    """One line for a problem that several shots share."""
    shots = {}
    for problem in problems:
        shot, _, text = problem.partition(": ")
        shots.setdefault(text or problem, []).append(shot if text else "")
    return [f"Cảnh {', '.join(dict.fromkeys(ids))}: {text}" if all(ids) else text for text, ids in shots.items()]


def home(path: Path, board: Storyboard) -> Path:
    """Where a storyboard's video goes. A generated one already has its own folder."""
    return path.parent if videos() in path.parents else videos() / board.id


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
    st.caption("Nhập một chủ đề để AI viết kịch bản, hoặc chọn kịch bản có sẵn. "
               "Hình, giọng và nhạc được dựng trên máy này, không gọi API trả phí.")
    from webui.features.local_series import section as series_section
    series_section(videos())
    creative_topic.section(videos())
    creative_models.section(videos())
    found = boards()
    if not found:
        st.info("Chưa có storyboard nào đọc được.")
        return
    st.subheader("Dựng video")
    names = labels(found)
    path = st.selectbox("Kịch bản", list(found), key="creative_board", format_func=names.get)
    board = found[path]
    seconds = board.frames()[-1][1] / board.fps
    st.write(f"{FORMATS.get(board.format.value, board.format.value)} · {seconds:.0f} giây · "
             f"{len(board.shots)} cảnh · {board.width}×{board.height}")
    folder = home(path, board)
    busy = running(folder)
    draft = st.toggle("Bản nháp nửa cỡ, nhanh hơn", value=True, key="creative_draft")
    problems = pipeline.check(board)
    for problem in gathered(problems):
        st.warning(problem)
    if st.button("Dựng video", type="primary", disabled=busy or bool(problems), key="creative_start"):
        try:
            render.blender()
        except render.RenderError as exc:
            if any(s.method.value == "blender" for s in board.shots):
                st.error(str(exc))
                return
        launch(folder, str(path), *(["--draft"] if draft else []))
        st.rerun()
    if busy:
        follow(folder, "Đang dựng", "creative_stop")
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
                if any(is_unverified(f) for f in board.facts):
                    st.warning("Có số liệu do AI tự nhớ, chưa ai mở nguồn. Hãy kiểm tra trước khi đăng.")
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
