"""The user's own 3D models on the Creative Engine page: add, list, try and remove."""

from pathlib import Path

import streamlit as st

from app.creative import models
from app.creative.director import trial

LICENCES = {
    "unknown": "Chưa rõ",
    "CC0": "CC0: dùng tự do",
    "CC-BY": "CC BY: phải ghi tên tác giả",
    "own": "Tôi tự làm",
    "purchased": "Tôi đã mua bản quyền",
}


def _try(folder: Path, id: str):
    state = st.session_state
    try:
        state["creative_board"] = trial.save(
            folder, id, state["creative_model_place"], state["creative_model_time"])
        state["creative_model_note"] = "Đã tạo storyboard thử và chọn sẵn ở bên dưới. Bấm Dựng video để xem."
    except (OSError, ValueError) as exc:
        state["creative_model_note"] = str(exc)


def _starter():
    try:
        names = ", ".join(e.name for e in models.starter())
        st.session_state["creative_model_note"] = f"Đã thêm {names}. Mở thẻ Dùng mẫu để dựng thử."
    except (OSError, ValueError) as exc:
        st.session_state["creative_model_note"] = f"Chưa tải được mẫu: {exc}"


def _add():
    file = st.file_uploader("File .glb", type=["glb"], key="creative_model_file")
    left, right = st.columns(2)
    name = left.text_input("Tên mẫu", placeholder=Path(file.name).stem if file else "Lấy theo tên file",
                           key="creative_model_name")
    height = right.number_input("Chiều cao thật (mét)", min_value=0.02, max_value=200.0, value=1.7,
                                step=0.1, key="creative_model_height")
    licence = left.selectbox("Giấy phép", list(LICENCES), format_func=LICENCES.get, key="creative_model_licence")
    author = right.text_input("Tác giả", key="creative_model_author")
    source = st.text_input("Đường dẫn nguồn (nếu có)", key="creative_model_source")
    if licence == "unknown":
        st.caption("Chưa rõ giấy phép thì chỉ nên dựng thử, đừng đăng.")
    if st.button("Thêm vào thư viện", disabled=file is None, key="creative_model_add"):
        try:
            entry = models.add(file.getvalue(), name.strip() or Path(file.name).stem, licence, author=author, source=source, height=height)
        except (OSError, ValueError) as exc:
            st.error(str(exc))
        else:
            moves = ", ".join(a.name for a in entry.actions)
            st.success(f"Đã thêm {entry.name} ({entry.id}). "
                       + (f"Động tác: {moves}." if moves else "File không có động tác nào, mẫu sẽ đứng yên."))


def _list(folder: Path, found: dict[str, models.Entry]):
    st.dataframe(
        [{"Mã": e.id, "Tên": e.name, "Cao (m)": e.height, "Động tác": ", ".join(a.name for a in e.actions) or "không có",
          "Giấy phép": e.licence, "Tác giả": e.author} for e in found.values()],
        hide_index=True, width="stretch",
    )
    chosen, place, time = st.columns(3)
    id = chosen.selectbox("Mẫu", list(found), format_func=lambda i: found[i].name, key="creative_model_id")
    place.selectbox("Khung cảnh", list(trial.PLACES), format_func=trial.PLACES.get, key="creative_model_place")
    time.selectbox("Thời điểm", list(trial.TIMES), format_func=trial.TIMES.get, key="creative_model_time")
    make, drop, _ = st.columns([2, 2, 3])
    make.button("Tạo video thử", on_click=_try, args=(folder, id), key="creative_model_try")
    if drop.toggle("Tôi muốn xóa mẫu này", key=f"creative_model_sure_{id}"):
        if drop.button("Xóa khỏi thư viện", key="creative_model_drop"):
            models.remove(id)
            st.rerun()


def section(folder: Path):
    found = models.entries()
    with st.expander(f"Thư viện mẫu 3D ({len(found)})", expanded=False):
        st.caption("Thả file .glb có sẵn động tác (đi, chạy, đứng yên). App tự đọc động tác, khớp bước "
                   "chân với tốc độ và dựng cảnh quanh mẫu. File chỉ lưu trên máy này.")
        add, use = st.tabs(["Thêm mẫu", "Dùng mẫu"])
        with add:
            _add()
        with use:
            # Read again: a model may just have been added in the other tab.
            if found := models.entries():
                _list(folder, found)
            else:
                st.info("Chưa có mẫu nào.")
                st.button("Tải 4 khủng long miễn phí (1,4 MB)", on_click=_starter, key="creative_model_starter",
                          help="Của tác giả Quaternius, giấy phép CC0, lấy từ poly.pizza")
    if note := st.session_state.pop("creative_model_note", None):
        st.info(note)
