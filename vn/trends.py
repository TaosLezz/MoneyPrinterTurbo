"""Recent Vietnamese recap discovery and local audition orchestration."""
import datetime as dt
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import threading
import time
import urllib.request
from uuid import uuid4
from filelock import FileLock, Timeout

from .paths import WORK, ROOT
from . import profiles

BASE = WORK / "trends"
WEEK = 7 * 86400
INDEX = BASE / "index.json"
CATEGORIES = {
    "Hành động": ("hành động", "siêu anh hùng", "marvel", "chiến", "đặc vụ"),
    "Kinh dị": ("kinh dị", "ma quái", "ám ảnh", "quỷ"),
    "Tình cảm": ("tình", "ngôn tình", "hôn nhân", "tổng tài"),
    "Hài": ("hài", "vui nhộn", "cười"),
}


def category(title):
    return next((k for k, terms in CATEGORIES.items()
                 if any(t in title.casefold() for t in terms)), "Tổng hợp")


def folder(key):
    if not re.fullmatch(r"[A-Za-z0-9_-]{11}", key):
        raise ValueError("Mã video không hợp lệ")
    return BASE / key


def read(path):
    try:
        return json.loads(path.read_text("utf8"))
    except (OSError, ValueError):
        return {}


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix("." + uuid4().hex + ".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False), "utf8")
    temp.replace(path)


def youtube():
    sys.path.insert(0, str(profiles.MODELS / "trends"))
    import yt_dlp
    return yt_dlp.YoutubeDL(dict(quiet=True, no_warnings=True, extract_flat=True,
        socket_timeout=12, retries=1, extractor_retries=1, playlistend=65,
        skip_download=True, ignore_no_formats_error=True))


def eligible(row, today):
    try:
        date = dt.datetime.strptime(row["upload_date"], "%Y%m%d").date()
        return (0 <= (today - date).days < 30 and row["view_count"] >= 1000000
                and not row.get("is_live"))
    except (KeyError, ValueError, TypeError):
        return False


def discover():
    today = dt.date.today()
    found = {}
    with youtube() as y:
        for query in ("review+phim", "tom+tat+phim+review"):
            search = y.extract_info("https://www.youtube.com/results?search_query="
                                    + query + "&sp=CAMSAggE", download=False)
            for item in search["entries"]:
                if not item or (item.get("view_count") or 0) < 1000000:
                    continue
                name = (item.get("title", "") + " " + (item.get("channel") or "")).casefold()
                if not any(term in name for term in ("review", "tóm tắt phim", "tóm tắt bộ phim")):
                    continue
                key = item["id"]
                if key in found:
                    continue
                try:
                    detail = y.extract_info("https://www.youtube.com/watch?v=" + folder(key).name,
                                            download=False)
                except Exception:
                    continue
                if eligible(detail, today):
                    found[key] = {k: detail.get(k) for k in
                                  ("id", "title", "channel", "upload_date", "view_count", "duration")}
                if len(found) >= 8:
                    break
            if len(found) >= 8:
                break
    if not found:
        raise ValueError("Chưa xác minh được video triệu lượt xem trong 30 ngày.")
    save(INDEX, dict(updated=time.time(), videos=sorted(found.values(),
         key=lambda x: -x["view_count"])))


def excerpt(key, dest):
    with youtube() as y:
        info = y.extract_info("https://www.youtube.com/watch?v=" + folder(key).name,
                              download=False)
        fmt = next((f for f in info["formats"] if f["format_id"] == "140"), None)
        if not fmt:
            raise ValueError("Thiếu âm thanh AAC")
        request = urllib.request.Request(fmt["url"], headers={"Range": "bytes=0-1100000"})
        with urllib.request.urlopen(request, timeout=20) as response:
            data = response.read(1100001)
    subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-y", "-protocol_whitelist", "pipe",
                    "-i", "pipe:0", "-t", "40", "-ar", "44100", "-ac", "2", str(dest)],
                   input=data, check=True, capture_output=True, timeout=30)


def invoke(*args):
    proc = subprocess.run([os.getenv("MPT_VN_PYTHON", sys.executable), "-X", "utf8",
                           "-m", "vn.trend_audio", *map(str, args)], cwd=ROOT,
                          timeout=300, capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if proc.returncode:
        raise ValueError("Không phân tích được mẫu. Kiểm tra model, GPU và khoảng lời nói.")


def separate(key):
    dest = folder(key)
    dest.mkdir(parents=True, exist_ok=True)
    raw = dest / "excerpt.wav"
    try:
        excerpt(key, raw)
        invoke(raw, dest / "isolated.wav")
    finally:
        raw.unlink(missing_ok=True)


def evaluate(key, start, duration, other, length, prompt="", text=""):
    if min(start+duration, other+length) > max(start, other):
        raise ValueError("Hai đoạn không được chồng nhau.")
    dest = folder(key)
    data = (dest / "isolated.wav").read_bytes()
    import tempfile
    with tempfile.TemporaryDirectory(dir=dest) as tmp:
        stage = Path(tmp)
        for name, offset, seconds in [("reference", start, duration), ("original", other, length)]:
            sample = profiles.normalize(data, offset, seconds)
            (stage / (name + ".wav")).write_bytes(sample)
        save(stage / "input.json", dict(id=key, text=text.strip(), prompt=prompt.strip(),
                                        offsets=[start, duration, other, length]))
        invoke(stage)
        for p in list(stage.glob("*.wav")) + [stage/"input.json", stage/"result.json"]:
            p.replace(dest / p.name)

def enroll(key, genre):
    dest = folder(key)
    result = read(dest / "result.json")
    best = result["takes"][0]
    if best["errors"] or best["similarity"] < profiles.MIN_SIMILARITY:
        raise ValueError("Chưa có lượt đạt cả lời và âm sắc.")
    code = profiles.save((dest / "reference.wav").read_bytes(), "Trend " + key, result["prompt"])
    save(dest / "approved.json", dict(voice="f5:"+code, genre=genre,
         similarity=best["similarity"], metrics=result["original"], updated=time.time(),
         sample=read(dest/"input.json")))
    return "f5:"+code


def recommend(topic, labels):
    genre = category(topic)
    candidates = []
    for p in BASE.glob("*/approved.json"):
        row = read(p)
        if row.get("voice") in labels:
            candidates.append((row["genre"] == genre, row["similarity"], row["voice"]))
    if candidates:
        return max(candidates)[2]
    return next((k for k in labels if k.startswith("f5:") and "Ngọc Lan" in labels[k]), None)


def guide(voice):
    for path in BASE.glob("*/approved.json"):
        row = read(path)
        if row.get("voice") == voice:
            return {"tieng_giay": row["metrics"]["rate"], "ngat": row["metrics"]["pauses"]}
    return {}


def refresh(force=False):
    BASE.mkdir(parents=True, exist_ok=True)
    with FileLock(str(BASE/"scan.lock"), timeout=0):
        if not force and time.time() - read(INDEX).get("updated", 0) < WEEK:
            return
        discover()


def weekly():
    from .producer import gpu_ready
    if not gpu_ready():
        return
    refresh()
    # Refresh acoustic statistics only for approved samples. No automatic
    # enrolment or replacement of a voice based on popularity.
    for path in BASE.glob("*/approved.json"):
        row = read(path)
        if time.time() - row.get("updated", 0) < WEEK:
            continue
        with FileLock(str(WORK/"render.lock"), timeout=0):
            if not gpu_ready():
                return
            key = path.parent.name
            previous = row.get("sample", {})
            if previous != read(path.parent/"input.json"):
                continue
            if "offsets" in previous and (path.parent/"isolated.wav").exists():
                evaluate(key, *previous["offsets"], previous["prompt"], previous["text"])
                best = read(path.parent/"result.json")["takes"][0]
                if not best["errors"] and best["similarity"] >= row["similarity"]:
                    save(path, dict(row, similarity=best["similarity"], updated=time.time()))
                else:
                    save(path, dict(row, updated=time.time()))


def start():
    stop = threading.Event()
    def run():
        while not stop.wait(45):
            if (BASE/"paused").exists():
                continue
            try:
                weekly()
                stop.wait(3555)
            except Timeout:
                continue
            except Exception as exc:
                save(BASE/"failure.json", dict(at=time.time(), kind=type(exc).__name__))
                stop.wait(1800)
    threading.Thread(target=run, name="voice-trend", daemon=True).start()
    return stop
