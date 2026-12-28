"""Per-export options shared by Quick and Advanced Studio."""

import re


def validate(options, seconds):
    if not isinstance(options, dict) or set(options) - {
        "music",
        "captions",
        "dissolve",
        "clips",
    }:
        raise ValueError("Cấu hình dựng không hợp lệ.")
    music = options.get("music", 21)
    if type(music) is not int or not 0 <= music <= 40:
        raise ValueError("Âm lượng nhạc nằm trong khoảng 0–40%.")
    clips = options.get("clips", [])
    if not isinstance(clips, list) or (clips and len(clips) != seconds // 5):
        raise ValueError(f"Chọn đúng {seconds//5} cảnh B-roll theo thứ tự phát.")
    if any(
        not isinstance(k, str) or not re.fullmatch("[a-f0-9]{64}", k) for k in clips
    ):
        raise ValueError("Mã B-roll không hợp lệ.")
    for field in ("captions", "dissolve"):
        if type(options.get(field, True)) is not bool:
            raise ValueError("Tùy chọn hình ảnh không hợp lệ.")
    return dict(
        music=music,
        captions=options.get("captions", True),
        dissolve=options.get("dissolve", True),
        clips=clips,
    )


def manual_story(topic, script, seconds):
    lines = [" ".join(s.split()) for s in script.splitlines() if s.strip()]
    if len(lines) != seconds // 5:
        raise ValueError(f"Cần {seconds//5} dòng lời đọc, mỗi dòng cho một cảnh.")
    if any(len(s) > 320 for s in lines):
        raise ValueError("Mỗi cảnh tối đa 320 ký tự.")
    return dict(
        title=topic,
        scenes=[
            dict(label=f"Cảnh {i}", visual=topic, narration=line)
            for i, line in enumerate(lines, 1)
        ],
    )


def selected_clips(keys, store):
    from .library.store import digest

    rows = {row["id"]: row for row in store.rows() if row["kind"] == "clip"}
    clips = []
    choices = []
    for key in keys:
        path = store.file(key)
        if key not in rows or not path or digest(path) != key:
            raise ValueError("Cảnh đã thay đổi hoặc mất kết nối. Hãy chọn lại B-roll.")
        row = rows[key]
        credit = next((p["credit"] for p in store.paths(key) if p["credit"]), "")
        clips.append(path)
        choices.append(
            dict(file=str(path), clip="Thư viện • " + row["title"], credit=credit)
        )
    return clips, choices
