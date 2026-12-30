"""Fill a throw-away E2E home with fake, neutral content for the Studio end-to-end suite.

    python scripts/studio_e2e_seed.py <home>

Called by scripts/studio_e2e.py in a child process whose environment already points at the home
(MPT_HOME, MPT_CREATIVE_HOME, MPT_E2E_FAKE_ENGINES=1). It refuses any other folder: the name must start with
``mpt-e2e-`` and the marker file written by studio_e2e.py must be there.

What it writes, all through the engines' own file formats:
- creative films: one finished film "Phim thử 1" with two versions (two short mp4 files) and its storyboard;
  two written storyboards (directed.json) "Phim thử 2" and "Phim thử 3";
- Studio Việt projects: two finished jobs (log, done file, output mp4) in the Vietnamese engine's folders;
- trends: three fake found videos with separation and takes (vn.trends files, placeholder scores);
- library: a small folder of sounds, a picture and a clip, registered as a library folder.

Standard library + ffmpeg only. No network, no model, no GPU, no real name, no real path. Total well under 10 MB.
"""

from __future__ import annotations

import copy
import json
import shutil
import subprocess
import sys
import time
import wave
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
MARKER = ".mpt-e2e-home"
MARKER_TEXT = "created by scripts/studio_e2e.py; safe to delete\n"

FILM_ID = "phim-thu-1"
FILM_TITLE = "Phim thử 1"
BOARD_IDS = {"phim-thu-2": "Phim thử 2", "phim-thu-3": "Phim thử 3"}
VN_JOBS = {
    "seedvn000001": "Video thử tiếng Việt 1",
    "seedvn000002": "Video thử tiếng Việt 2",
}
TREND_SEEDS = {
    "discovered": "TrendSeed01",
    "separated": "TrendSeed03",
    "evaluated": "TrendSeed02",
}
FILM_SECONDS = 12


def log(msg: str) -> None:
    print(f"[e2e-seed] {msg}", flush=True)


def ffmpeg() -> str | None:
    return shutil.which("ffmpeg")


def make_video(ff: str, dest: Path, seconds: int, size: str = "320x568") -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        ff, "-y", "-hide_banner", "-loglevel", "error",
        "-f", "lavfi", "-i", f"testsrc=duration={seconds}:size={size}:rate=10",
        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-an", str(dest),
    ]
    subprocess.run(cmd, check=True, timeout=60, capture_output=True)


def make_picture(ff: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([ff, "-y", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
                    "testsrc=size=320x240", "-frames:v", "1", str(dest)], check=True, timeout=30, capture_output=True)


def wav(path: Path, seconds: float = 1.0, freq: int = 440) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    rate = 16000
    frames = bytearray()
    import math
    import struct

    for n in range(int(rate * seconds)):
        frames += struct.pack("<h", int(3000 * math.sin(2 * math.pi * freq * n / rate)))
    with wave.open(str(path), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(bytes(frames))


# A two-shot storyboard in the engine's own format (app/creative contracts). Neutral text, no real names.
SHOT_TEMPLATE = {
    "id": "shot", "start": 0.0, "duration": 4.0, "purpose": "setup",
    "visual": "Nhân vật que đứng giữa khung và bắt đầu di chuyển",
    "subject": "nhân vật que", "environment": "sân khấu nhìn ngang",
    "composition": "nhân vật ở giữa, chân trên vùng phụ đề", "character_ids": [], "pose": "",
    "action": "nhìn, đi, nhảy", "camera": {"size": "wide", "angle": "eye", "move": "follow", "lens_mm": 35.0,
                                           "reason": "giữ hành động trong khung"},
    "lighting": "nắng chiều", "color": "đào, chàm, cam", "foreground": "", "background": "",
    "transition": "cut", "narration": "", "music_cue": "", "sounds": [], "hud": [],
    "method": "motion2d", "kit": "stick_figure",
    "params": {
        "actors": [{"id": "mun", "x": 0}],
        "timeline": [{"actor": "mun", "do": "look", "target": "flag", "duration": 1},
                     {"actor": "mun", "do": "walk", "to": 200, "duration": 2}],
        "environment": {"props": [{"id": "flag", "kind": "flag", "x": 300, "width": 52, "height": 92, "on": "wall"}]},
        "camera": {"follow": "mun", "keys": [{"at": 0, "span": 430, "x": 110, "y": 50}]},
    },
    "continuity": [], "fact_ids": [],
}


def storyboard(board_id: str, title: str) -> dict:
    first = copy.deepcopy(SHOT_TEMPLATE)
    first["id"] = "scene-1"
    first["start"] = 0.0
    first["duration"] = 4.0
    second = copy.deepcopy(SHOT_TEMPLATE)
    second["id"] = "scene-2"
    second["start"] = 4.0
    second["duration"] = 8.0
    second["visual"] = "Nhân vật nhảy qua hồ và rơi xuống nước"
    second["purpose"] = "payoff"
    second["action"] = "chạy, nhảy, bơi"
    second["params"]["timeline"] = [{"actor": "mun", "do": "run", "to": 265, "duration": 1.25},
                                    {"actor": "mun", "do": "jump", "to": 400, "height": 62, "duration": 1.05}]
    return {
        "contract_version": "1.0", "id": board_id, "title": title, "language": "vi", "format": "stick_figure",
        "width": 1080, "height": 1920, "fps": 30, "seed": 7, "voice": "", "music": None, "loop": False,
        "characters": [], "facts": [], "credits": [], "shots": [first, second],
    }


def write_films(home: Path, ff: str | None) -> None:
    creative = home / "creative" / "videos"
    folder = creative / FILM_ID
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "storyboard.json").write_text(
        json.dumps(storyboard(FILM_ID, FILM_TITLE), ensure_ascii=False, indent=2), encoding="utf-8")
    (folder / "output.json").write_text(json.dumps({"seconds": float(FILM_SECONDS), "warnings": [], "fake": True},
                                                   ensure_ascii=False), encoding="utf-8")
    if ff:
        make_video(ff, folder / f"{FILM_ID}.mp4", FILM_SECONDS)
        make_video(ff, folder / f"{FILM_ID}-ban-2.mp4", FILM_SECONDS, size="240x426")
    else:
        log("ffmpeg not found: the film has no video")
    for board_id, title in BOARD_IDS.items():
        board_dir = creative / board_id
        board_dir.mkdir(parents=True, exist_ok=True)
        (board_dir / "directed.json").write_text(
            json.dumps(storyboard(board_id, title), ensure_ascii=False, indent=2), encoding="utf-8")


def write_vn_jobs(home: Path, ff: str | None) -> None:
    work = home / "vn" / "work"
    jobs = work / "web_jobs"
    outputs = home / "vn" / "outputs"
    jobs.mkdir(parents=True, exist_ok=True)
    outputs.mkdir(parents=True, exist_ok=True)
    for ident, title in VN_JOBS.items():
        (jobs / f"{ident}.log").write_text("Hoàn thành\n", encoding="utf-8")
        (jobs / f"{ident}.done.json").write_text(json.dumps({"ok": True}), encoding="utf-8")
        (jobs / f"{ident}.library.json").write_text(
            json.dumps({"story": {"title": title}}, ensure_ascii=False), encoding="utf-8")
        if ff:
            make_video(ff, outputs / f"Video-{ident}.mp4", 2, size="240x426")


def write_trends(home: Path) -> None:
    """The engine's own files (vn/trends.py) written with its save(); placeholder scores for the layout."""
    base = home / "vn" / "work" / "trends"
    base.mkdir(parents=True, exist_ok=True)
    index = base / "index.json"
    rows = [
        {"id": TREND_SEEDS["discovered"], "title": "Review phim hành động mới", "channel": "Kênh thử nghiệm A",
         "upload_date": "20261220", "view_count": 2400000, "duration": 1260},
        {"id": TREND_SEEDS["separated"], "title": "Tóm tắt phim tình cảm", "channel": "Kênh thử nghiệm B",
         "upload_date": "20261222", "view_count": 1600000, "duration": 980},
        {"id": TREND_SEEDS["evaluated"], "title": "Review phim hài cuối tuần", "channel": "Kênh thử nghiệm C",
         "upload_date": "20261225", "view_count": 1900000, "duration": 1100},
    ]
    index.write_text(json.dumps({"updated": time.time(), "videos": rows}, ensure_ascii=False), encoding="utf-8")
    sep = base / TREND_SEEDS["separated"]
    wav(sep / "isolated.wav", 0.5)
    ev = base / TREND_SEEDS["evaluated"]
    wav(ev / "isolated.wav", 0.5)
    wav(ev / "original.wav", 0.5)
    metrics = {"hz": 180.0, "rate": 2.4, "seconds": 5.0, "pauses": 2, "db": -20.0, "pitch_change": 3.0}
    takes = []
    for i, similarity in enumerate((0.52, 0.47, 0.31)):
        wav(ev / f"take-{i}.wav", 0.5)
        takes.append({"file": f"take-{i}.wav", "similarity": similarity, "errors": i,
                      "heard": "Xin chào, đây là câu thử.", "metrics": {**metrics, "pitch_change": 2.0 + i}})
    (ev / "result.json").write_text(json.dumps({
        "text": "Xin chào, đây là câu thử.", "prompt": "Mẫu giọng ví dụ.", "original_asr": "Đoạn gốc của video.",
        "original": metrics, "reference_similarity": 0.66, "takes": takes,
    }, ensure_ascii=False), encoding="utf-8")
    (ev / "input.json").write_text(json.dumps({
        "id": TREND_SEEDS["evaluated"], "offsets": [0, 5, 6, 5],
        "text": "Xin chào, đây là câu thử.", "prompt": "Mẫu giọng ví dụ."}, ensure_ascii=False), encoding="utf-8")


def write_library(home: Path, ff: str | None) -> None:
    """Sounds, a picture and a clip in a folder outside the library, registered as a library folder."""
    media = home / "seed-media"
    for n in (1, 2, 3):
        wav(media / f"sound-{n}.wav", 1.0, freq=330 + 110 * n)
    if ff:
        make_picture(ff, media / "picture-1.png")
        make_video(ff, media / "clip-1.mp4", 2, size="240x426")
    sys.path.insert(0, str(REPO))
    from vn.library.store import Store

    store = Store(root=home / "vn" / "work" / "library")
    store.add(media, label="Thư mục thử nghiệm")


def check_home(home: Path) -> None:
    if not home.name.startswith("mpt-e2e-") or not (home / MARKER).is_file():
        raise SystemExit("refused: not a marked E2E home")
    if (home / MARKER).read_text(encoding="utf-8") != MARKER_TEXT:
        raise SystemExit("refused: marker text differs")


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        raise SystemExit("usage: studio_e2e_seed.py <home>")
    home = Path(argv[1]).resolve()
    check_home(home)
    started = time.monotonic()
    ff = ffmpeg()
    write_films(home, ff)
    write_vn_jobs(home, ff)
    write_trends(home)
    write_library(home, ff)
    size = sum(p.stat().st_size for p in home.rglob("*") if p.is_file())
    log(f"seeded in {time.monotonic() - started:.1f} s, {size / 1_000_000:.1f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
