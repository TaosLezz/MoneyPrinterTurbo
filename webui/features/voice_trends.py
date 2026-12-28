"""Local Voice Trend Agent controls."""
import contextlib
import datetime as dt
import streamlit as st
from filelock import FileLock
from vn import trends as t
from vn.producer import wait_gpu


def guarded(q, fn, *args):
    with (q.lock, q.library.priority() if q.library else contextlib.nullcontext(),
          FileLock(str(t.WORK/"render.lock"), timeout=0)):
        if q.busy():
            raise ValueError("Đang xuất video.")
        wait_gpu(60)
        fn(*args)


def render(q, use_voice):
    st.subheader("Voice Trend Agent")
    t.BASE.mkdir(parents=True, exist_ok=True)
    paused = t.BASE/"paused"
    left, right = st.columns(2)
    if left.toggle("Cập nhật mỗi tuần khi GPU rảnh", value=not paused.exists()):
        paused.unlink(missing_ok=True)
    else:
        paused.touch()
    if right.button("Quét video triệu view", disabled=q.busy()):
        try:
            with st.spinner("Đang xác minh ngày đăng và lượt xem…"):
                t.refresh(True)
        except Exception:
            st.warning("Không cập nhật được. Giữ kết quả lần quét trước.")
    index = t.read(t.INDEX)
    rows = {r["id"]: r for r in index.get("videos", [])}
    if not rows:
        st.info("Quét YouTube để tìm video review có ít nhất một triệu lượt xem trong 30 ngày.")
        return
    stamp = dt.datetime.fromtimestamp(index["updated"])
    st.caption(f"{len(rows)} video trong 30 ngày tính đến {stamp:%d/%m/%Y %H:%M} · YouTube")
    key = st.selectbox("Video tham khảo", sorted(rows, key=lambda k: not (t.folder(k)/"result.json").exists()),
                       format_func=lambda k: rows[k]["channel"] + " · " + rows[k]["title"])
    row = rows[key]
    st.caption(f'{row["view_count"]:,} lượt xem · {dt.datetime.strptime(row["upload_date"], "%Y%m%d"):%d/%m/%Y}')
    st.link_button("Xem trên YouTube", "https://www.youtube.com/watch?v="+key)
    dest = t.folder(key)
    result = t.read(dest/"result.json")
    if result:
        best = result["takes"][0]
        a, b = st.columns(2)
        for col, label, filename, info in [(a, "A · Giọng gốc đã tách nhạc", "original.wav", result["original"]),
                                          (b, "B · F5 đọc cùng lời", best["file"], best["metrics"])]:
            col.write(label)
            col.audio((dest/filename).read_bytes(), format="audio/wav")
            col.caption(f'{info["seconds"]:.2f} giây · {info["rate"]} tiếng/giây · {info["hz"]} Hz · {info["pauses"]} khoảng nghỉ')
        st.write(result["text"])
        st.caption(f'Cosine {best["similarity"]:.4f} · {best["errors"]} khác biệt theo Whisper · Điểm càng cao thì âm sắc càng gần. F5 ViVoice chỉ dùng phi thương mại.')
        with st.expander("Chi tiết ba lượt đọc và nhịp giọng"):
            st.write("Whisper nghe bản gốc", result["original_asr"])
            for take in result["takes"]:
                m = take["metrics"]
                st.caption(f'{take["similarity"]:.4f} · {m["rate"]} tiếng/giây · chênh cao độ cuối–đầu {m["pitch_change"]} Hz · {m["db"]} dBFS · {take["errors"]} khác biệt')
                st.audio((dest/take["file"]).read_bytes(), format="audio/wav")
                st.write(take["heard"])
    with st.expander("Tách giọng, thử A/B và lưu hồ sơ", expanded=not result):
        allowed = st.checkbox("Tôi có quyền sử dụng giọng này làm mẫu.", key="trend_rights_"+key)
        if st.button("Tách nhạc 40 giây đầu", disabled=not allowed or q.busy()):
            try:
                with st.spinner("HDemucs đang tách giọng…"):
                    guarded(q, t.separate, key)
            except Exception:
                st.warning("Không lấy được âm thanh hoặc GPU đang bận.")
        if not (dest/"isolated.wav").exists():
            return
        st.audio((dest/"isolated.wav").read_bytes(), format="audio/wav")
        args = t.read(dest/"input.json")
        offsets = args.get("offsets", [0., 5., 6., 5.])
        fields = ("Mẫu từ giây", "Độ dài mẫu", "Câu thử từ giây", "Độ dài câu thử")
        values = [col.number_input(name, 3. if i%2 else 0., 12. if i%2 else 37.,
                  float(offsets[i]), .01, key=key+name) for i,(col,name) in enumerate(zip(st.columns(4),fields))]
        prompt = st.text_area("Lời mẫu · bỏ trống để Whisper tự chép", args.get("prompt",""), key=key+"prompt", max_chars=400)
        text = st.text_area("Lời câu thử · bỏ trống để Whisper tự chép", args.get("text",""), key=key+"target", max_chars=400)
        if st.button("Tạo 3 lượt F5 và chấm điểm", disabled=not allowed or q.busy()):
            try:
                with st.spinner("Đang tạo giọng và so sánh với câu gốc…"):
                    guarded(q, t.evaluate, key, *values, prompt, text)
                st.rerun()
            except (ValueError, OSError) as exc:
                st.error(str(exc))
            except Exception:
                st.warning("Không xử lý được đoạn này. Kiểm tra lại thời gian và GPU.")
        if result:
            genres = ["Tổng hợp", *t.CATEGORIES]
            genre = st.selectbox("Thể loại ưu tiên", genres, index=genres.index(t.category(row["title"])), key=key+"genre")
            if st.button("Lưu giọng đã thử cho Auto Trending", disabled=not allowed or q.busy()):
                try:
                    t.enroll(key, genre)
                    st.success("Đã lưu hồ sơ từ lượt A/B vừa hiển thị.")
                except ValueError as exc:
                    st.warning(str(exc))
            saved = t.read(dest/"approved.json")
            if saved:
                st.button("Dùng giọng đã lưu", on_click=use_voice, args=(saved["voice"],))
