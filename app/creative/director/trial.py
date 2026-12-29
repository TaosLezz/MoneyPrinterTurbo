"""A short storyboard that shows what one 3D model of the library can do.

It needs no language model: the shots follow from the actions the file contains. The
result is an ordinary storyboard, so it can be rendered as it is or edited.
"""

from __future__ import annotations

import re
from pathlib import Path

from app.creative import models
from app.creative.contracts import Storyboard

PLACES = {"jungle": "Rừng nhiệt đới", "forest": "Rừng thông", "grassland": "Đồng cỏ",
          "desert": "Sa mạc", "snow": "Tuyết", "studio": "Phông trơn"}
TIMES = {"day": "Ban ngày", "golden": "Hoàng hôn", "night": "Ban đêm", "storm": "Trời bão"}
AMBIENCE = {"jungle": "jungle", "forest": "jungle", "grassland": "dry_wind", "desert": "dry_wind",
            "snow": "dry_wind", "studio": "space_drone"}


def find(entry: models.Entry, *patterns: str) -> str | None:
    """The first action whose name matches, trying the patterns in order."""
    for pattern in patterns:
        for action in entry.actions:
            if re.search(pattern, action.name):
                return action.name
    return None


def board(entry: models.Entry, place="grassland", time="day", height: float | None = None) -> Storyboard:
    if place not in PLACES or time not in TIMES:
        raise ValueError("Unknown place or time")
    tall = height or entry.height or 1.7
    run, walk = find(entry, r"gallop|run|sprint"), find(entry, r"walk|trot|crawl")
    still = find(entry, r"idle|survey|stand|breath")
    act = find(entry, r"attack|roar|bite", r"wave|danc", r"jump", r"punch|kick|yes|fly|flap")
    big = tall >= 2 and bool(run or walk)
    sound = {"night": "crickets", "storm": "rain"}.get(time, AMBIENCE[place])
    base = {"place": place, "time": time, "fall": "rain" if time == "storm" else
            "snow" if place == "snow" else "none"}

    def shot(id, seconds, purpose, action, actor, view, reason, *, hud=(), sounds=(), **params):
        size, angle, move, lens = view
        return {
            "id": id, "duration": seconds, "purpose": purpose, "visual": f"{entry.name} {action}",
            "subject": entry.name, "environment": f"{PLACES[place]}, {TIMES[time].lower()}",
            "composition": "Chủ thể ở giữa, cây và đá ở tiền cảnh", "action": action,
            "camera": {"size": size, "angle": angle, "move": move, "lens_mm": lens, "reason": reason},
            "lighting": TIMES[time], "color": PLACES[place], "method": "blender", "kit": "model_stage",
            "sounds": [{"at": 0, "sound": sound}, *sounds], "hud": list(hud),
            "params": {**base, **params, "actors": [
                {"id": "main", "model": entry.id, "height": tall, **actor}]},
        }

    title = {"kind": "title", "text": entry.name, "start": 0.3, "end": 3.0, "x": 0.5, "y": 0.16}
    # Not a label with a pointer: where the head ends up differs from model to model.
    size = {**title, "text": f"Cao {tall:g} m".replace(".", ","), "end": 2.6}
    shots = []
    go = run or walk
    if go:
        shots.append(shot(
            "cross", 3.4, "Cho thấy con vật di chuyển", "chạy ngang khung hình" if run else "đi ngang khung hình",
            {"pace": "natural", "path": [{"t": 0, "at": [-15 * tall, 0, 0]}, {"t": 6, "at": [15 * tall, 0, 0]}],
             "moves": [{"t": 0, "action": go}]},
            ("wide", "eye", "track", 35), "Máy chạy song song để thấy rõ nhịp chân", hud=[title],
            sounds=[{"at": 0, "sound": "whoosh", "gain_db": -6}]))
    else:
        shots.append(shot(
            "orbit", 3.6, "Giới thiệu mẫu", "hiện ra khi máy quay vòng quanh",
            {"path": [{"t": 0, "at": [0, 0, 0]}], "heading": -60, "moves": [{"t": 0, "action": still}] if still else []},
            ("wide", "eye", "orbit", 35), "Quay vòng để thấy hình khối", hud=[title]))
    shots.append(shot(
        "portrait", 2.8, "Cho thấy chi tiết", "nhìn quanh" if still else "đứng trước ống kính",
        {"path": [{"t": 0, "at": [0, 0, 0]}], "heading": -62, "moves": [{"t": 0, "action": still}] if still else []},
        ("close_up", "eye", "dolly_in", 50), "Tiến lại gần để thấy khuôn mặt", hud=[size]))
    if act:
        roars = big and re.search("attack|roar|bite", act)
        shots.append(shot(
            "act", 3.2, "Cho thấy động tác mạnh nhất", f"thực hiện động tác {act}",
            {"path": [{"t": 0, "at": [0, 0, 0]}], "heading": -48,
             "moves": ([{"t": 0, "action": still}] if still else []) + [{"t": 0.7, "action": act}]},
            ("medium", "low", "dolly_in", 28), "Góc thấp làm chủ thể trông lớn hơn",
            sounds=[{"at": 0.6, "sound": "roar"}] if roars else [{"at": 0.7, "sound": "impact", "gain_db": -8}]))
    if go:
        # Near enough at the end for the head to fill the picture, whatever the size.
        seconds, pace = 3.4, (2.2 if run else 0.8) * tall**0.9
        shots.append(shot(
            "approach", seconds, "Kết bằng hình ảnh lao về phía người xem", "tiến thẳng về phía ống kính",
            {"path": [{"t": 0, "at": [0.5 * tall, seconds * pace - 2.5 * tall, 0]},
                      {"t": seconds, "at": [-0.1 * tall, -2.5 * tall, 0]}], "moves": [{"t": 0, "action": go}]},
            ("wide", "low", "static", 38), "Máy đứng yên, thấp, để chủ thể lớn dần tới khi lấp đầy khung hình",
            sounds=[{"at": 0.4, "sound": "riser", "gain_db": -4}] + ([{"at": 2.2, "sound": "roar"}] if big else []),
            camera=[{"t": 0, "at": [0, -4.4 * tall, 0.3 * tall], "look": [0, 0, 0.72 * tall]}]))
    return Storyboard.model_validate({
        "id": f"mau-3d-{entry.id}", "title": f"Thử mẫu 3D: {entry.name}", "language": "vi",
        "format": "cinematic_journey", "music": "tension" if big else "curious",
        "credits": [entry.credit] if entry.credit else [], "shots": shots,
    }).timed()


def save(folder: Path, id: str, place: str, time: str) -> Path:
    """Write the trial storyboard where the page lists it, and return its path."""
    made = board(models.get(id), place, time)
    target = Path(folder) / made.id / "directed.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(made.model_dump_json(indent=1), "utf-8")
    return target
