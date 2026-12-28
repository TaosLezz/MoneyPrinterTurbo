"""Discover completed originals, never promote cache fragments to videos."""

import csv
import json
import os
import re
import subprocess
import time
from pathlib import Path
from PIL import Image, ImageOps
from filelock import FileLock

from vn import paths
from .store import digest, inside, put_tags, fold

VIDEO = {".mp4", ".m4v", ".mov", ".webm", ".mkv", ".avi"}
AUDIO = {".wav", ".mp3", ".flac", ".m4a", ".ogg", ".aac"}
IMAGE = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
SKIP = {
    ".git",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    "models",
    "model",
    "temp",
    "tmp",
    "revisions",
    "cache",
    "cache_material_search",
    "assets-cache",
    "$recycle.bin",
    "system volume information",
}
JOB = re.compile(r"Video-(\d{8}-\d{6}-[a-z0-9]+)$", re.I)
QUIET = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def read_json(path, default=None):
    try:
        if path.stat().st_size <= 16_000_000:
            return json.loads(path.read_text("utf-8-sig"))
    except (OSError, ValueError):
        pass
    return default


def media(path, kind):
    if kind == "image":
        with Image.open(path) as im:
            return dict(width=im.width, height=im.height)
    if kind not in {"clip", "video", "speech", "audio"}:
        return {}
    raw = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-protocol_whitelist",
            "file,pipe",
            "-show_entries",
            "format=duration:format_tags=title,comment:stream=width,height,codec_type",
            "-of",
            "json",
            str(path),
        ],
        timeout=12,
        stderr=subprocess.DEVNULL,
        creationflags=QUIET,
    )
    info = json.loads(raw)
    fmt = info.get("format", {})
    video = next((s for s in info["streams"] if s.get("codec_type") == "video"), {})
    if kind in {"video", "clip"} and not video:
        raise ValueError("Không có hình ảnh")
    tags = fmt.get("tags", {})
    comment = tags.get("comment", "")
    result = dict(
        duration=round(float(fmt.get("duration") or 0), 3),
        width=video.get("width"),
        height=video.get("height"),
    )
    if tags.get("title"):
        result["title"] = tags["title"][:250]
    if "VieNeu-TTS" in comment:
        result["speaker"] = comment.split(" / ")[0][:65]
    return result


def thumbnail(path, kind, dest):
    if dest.exists() or kind not in ("clip", "video", "image"):
        return
    temp = dest.with_suffix(".part.jpg")
    try:
        if kind == "image":
            with Image.open(path) as image:
                image.thumbnail((460, 300))
                ImageOps.exif_transpose(image).convert("RGB").save(temp, quality=80)
        else:
            subprocess.run(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-nostdin",
                    "-y",
                    "-threads",
                    "1",
                    "-protocol_whitelist",
                    "file,pipe",
                    "-i",
                    str(path),
                    "-frames:v",
                    "1",
                    "-vf",
                    "scale=460:300:force_original_aspect_ratio=decrease",
                    "-q:v",
                    "4",
                    str(temp),
                ],
                timeout=12,
                check=True,
                stderr=subprocess.DEVNULL,
                creationflags=QUIET,
            )
        temp.replace(dest)
    except (OSError, ValueError, subprocess.SubprocessError):
        temp.unlink(missing_ok=True)


def subtitle(story, render):
    cues = []
    for start, scene in zip(render["marks"], story["scenes"], strict=True):
        timing = scene.get("timing")
        if not timing:
            return ""
        for offset, text in zip([0] + timing["cuts"], timing["parts"], strict=True):
            cues.append((round((start + offset) * 1000), text))

    def stamp(n):
        return f"{n//3600000:02}:{n//60000%60:02}:{n//1000%60:02},{n%1000:03}"

    lines = []
    for i, (start, text) in enumerate(cues):
        end = cues[i + 1][0] if i + 1 < len(cues) else round(render["seconds"] * 1000)
        if start < 0 or start >= end or not text.strip():
            return ""
        lines.append(f"{i+1}\n{stamp(start)} --> {stamp(end)}\n{text}\n")
    return "\n".join(lines)


def valid_srt(path):
    from app.utils.subtitle_reader import file_to_subtitles

    def seconds(stamp):
        h, m, s = stamp.strip().split(":")
        return int(h) * 3600 + int(m) * 60 + float(s.replace(",", "."))

    cues = file_to_subtitles(path)
    for _, header, text in cues:
        start, end = header.split("-->", 1)
        if not text or seconds(start) >= seconds(end.strip().split()[0]):
            return False
    return bool(cues)


def classify(p, mode):
    ext = p.suffix.lower()
    name = p.name.lower()
    if name.startswith((".", "~")) or ".part." in name or "partial" in name:
        return
    if ext in VIDEO:
        if mode == "tasks":
            return "video" if name.startswith("final-") else None
        if mode == "jobs" and not JOB.fullmatch(p.stem):
            return
        return (
            "video"
            if mode in {"out", "jobs"}
            or (
                mode == "external"
                and (JOB.fullmatch(p.stem) or name.startswith("final-"))
            )
            else "clip"
        )
    if ext in IMAGE:
        return "image"
    if ext in AUDIO:
        return (
            "speech"
            if mode == "tasks"
            or any(
                x in fold(name)
                for x in ("voice", "tts", "narrat", "giong", "ly-", "speech")
            )
            else "audio"
        )
    if ext in {".srt", ".vtt", ".ass"}:
        return "sub"
    if (
        name == "script.json"
        or name.endswith(".story.json")
        or (
            ext == ".txt"
            and mode == "external"
            and re.search("script|kich.ban|narration", fold(name))
        )
    ):
        return "script"
    if name.endswith((".qc.json", ".done.json")) or (
        ext == ".csv" and mode in ("out", "external")
    ):
        return "report"


def default_sources(data):
    root = data.ROOT
    return [
        (data.HOME / "outputs", "Video tiếng Việt", "out"),
        (root / "storage/tasks", "Tác vụ MoneyPrinterTurbo", "tasks"),
        (data.WORK / "web_jobs", "Báo cáo WebUI", "jobs"),
        (data.WORK / "runs", "Lượt xuất mới", "runs"),
        (data.WORK / "studio", "Dự án tiếng Việt", "studio"),
        (data.ASSETS / "audio", "Nhạc và hiệu ứng", "audio"),
        (data.SRC, "Kho B-roll", "source"),
        (data.HISTORY, "Kho tư liệu bổ sung", "history"),
        (root / "resource/songs", "Nhạc có sẵn", "audio"),
        (root / "storage/cache_videos", "Tư liệu đã tải", "source"),
        (root / "storage/local_videos", "Tư liệu tải lên", "source"),
        (root / "storage/bgm", "Nhạc đã thêm", "audio"),
        (root, "Tệp ở gốc dự án", "root"),
    ]


def files(root, mode, ignore):
    if mode == "runs":
        for folder in root.iterdir():
            if folder.is_dir() and not folder.is_symlink() and inside(folder, root):
                yield from folder.glob("*.story.json")
                yield from folder.glob("*.qc.json")
        return
    if mode in {"root", "out", "studio", "jobs"}:
        yield from root.iterdir()
        return
    for folder, dirs, names in os.walk(root, followlinks=False):
        parent = Path(folder)
        dirs[:] = [
            d
            for d in dirs
            if not d.startswith(".")
            and d.lower() not in SKIP
            and not (parent / d).is_symlink()
            and not getattr(parent / d, "is_junction", lambda: False)()
            and (parent / d).resolve() not in ignore
        ]
        for name in names:
            yield parent / name


def labels(root, mode):
    result = {}
    if mode == "source":
        f = root / "AI25Next/Danh-muc-120.csv"
        if f.exists() and inside(f, root):
            with f.open(encoding="utf-8-sig") as stream:
                for r in csv.DictReader(stream):
                    if r.get("MP4"):
                        result[(f.parent / r["MP4"]).resolve()] = dict(
                            topic=r.get("Chủ đề", ""),
                            title=r.get("Cảnh", ""),
                            body=r.get("Gợi ý lời đọc", ""),
                            credit=" · ".join(
                                filter(None, [r.get("Nguồn"), r.get("Quyền")])
                            ),
                        )
    if mode == "history":
        for f in root.glob("*/Catalog.csv"):
            if not inside(f, root):
                continue
            with f.open(encoding="utf-8-sig") as stream:
                for r in csv.DictReader(stream):
                    if r.get("Clip"):
                        result[(f.parent / "MP4" / r["Clip"]).resolve()] = dict(
                            title=r.get("Nội dung", ""),
                            credit=" · ".join(
                                filter(
                                    None,
                                    [
                                        r.get("Ghi công"),
                                        r.get("Trang nguồn"),
                                        r.get("Phạm vi sử dụng"),
                                    ],
                                )
                            ),
                        )
    return result


def story_text(obj):
    return "\n".join(
        s["narration"]
        for s in obj.get("scenes", [])
        if isinstance(s, dict) and s.get("narration")
    ) or str(obj.get("script") or "")


class Scan:
    def __init__(self, store, data=paths, sources=None, stable=2, previews=True):
        self.store = store
        self.data = data
        self.sources = default_sources(data) if sources is None else sources
        self.stable = stable
        self.previews = previews
        self.thumb = store.root / "thumb"
        self.derived = store.root / "derived"
        for folder in (self.thumb, self.derived):
            folder.mkdir(exist_ok=True)

    def run(self):
        with FileLock(str(self.store.root / "scan.lock"), timeout=0):
            with self.store.connect() as db:
                self.db = db
                self.seen = time.time_ns()
                self.failures = []
                self.count = 0
                self.visited = set()
                self.known = {
                    r["path"]: r for r in db.execute("SELECT * FROM locations")
                }
                self.by_id = {r["id"]: r for r in db.execute("SELECT * FROM assets")}
                modes = {}
                roots = []
                for path, label, mode in [
                    *self.sources,
                    (self.derived, "Dữ liệu trích từ lượt xuất", "derived"),
                ]:
                    path = path.resolve()
                    if not path.exists() and mode not in (
                        "out",
                        "runs",
                        "studio",
                        "jobs",
                    ):
                        continue
                    self.store.add(path, label, True)
                    modes[path] = mode
                roots = self.store.sources()
                self.roots = {
                    Path(s["root"]): modes.get(Path(s["root"]), "external")
                    for s in roots
                    if not s["builtin"] or Path(s["root"]) in modes
                }
                self.ignore = {
                    self.store.root,
                    self.data.WORK.resolve(),
                    self.data.ROOT.resolve(),
                    self.data.SRC.resolve(),
                    self.data.HOME.resolve(),
                    self.data.ASSETS.resolve(),
                }
                self.todo = []
                for root, mode in sorted(
                    self.roots.items(),
                    key=lambda r: (r[1] == "external", -len(r[0].parts)),
                ):
                    try:
                        online = root.is_dir()
                        self.db.execute(
                            "UPDATE sources SET online=?,error='' WHERE root=?",
                            (online, str(root)),
                        )
                        self.db.commit()
                        if online and mode != "derived":
                            self.walk(root, mode)
                    except (OSError, ValueError, csv.Error, RuntimeError) as exc:
                        self.failures.append(f"{root.name} · {exc}")
                        self.db.execute(
                            "UPDATE sources SET error=? WHERE root=?",
                            (str(exc)[:240], str(root)),
                        )
                    self.db.commit()
                for entry in self.todo:
                    try:
                        self.link(*entry)
                    except (
                        OSError,
                        ValueError,
                        TypeError,
                        KeyError,
                        IndexError,
                        AttributeError,
                        RuntimeError,
                    ) as exc:
                        self.failures.append(f"{entry[0].name} · {exc}")
                    self.db.commit()
                db.execute(
                    "UPDATE locations SET online=0 WHERE seen<>? AND online=1",
                    (self.seen,),
                )
                # Keep historical associations while a drive is unplugged.
                db.execute(
                    """DELETE FROM exports WHERE seen<>? AND EXISTS(
                  SELECT 1 FROM locations l JOIN sources s USING(root)
                  WHERE l.asset=exports.asset AND s.online AND s.active AND l.online)""",
                    (self.seen,),
                )
                db.commit()
                self.store.set(
                    "errors", json.dumps(self.failures[:20], ensure_ascii=False)
                )
                self.store.set("last", time.time())
                return self.count

    def walk(self, root, mode):
        hints = labels(root, mode)
        for p in files(root, mode, self.ignore):
            kind = classify(p, mode)
            if not kind or p in self.visited:
                continue
            try:
                if (
                    not p.is_file()
                    or p.is_symlink()
                    or not inside(p, root)
                    or inside(p, self.store.root)
                ):
                    continue
                if mode == "external" and (
                    inside(p, self.data.WORK)
                    or any(
                        part in SKIP or part.startswith(".")
                        for part in p.relative_to(root).parts[:-1]
                    )
                ):
                    continue
                if mode == "root" and p.suffix.lower() not in AUDIO | VIDEO | IMAGE:
                    continue
                if mode == "studio" and not p.name.endswith(
                    (".story.json", ".qc.json")
                ):
                    continue
                more = hints.get(p, {})
                ident = JOB.fullmatch(p.stem)
                if kind == "video" and ident and mode in ("jobs", "out"):
                    jid = ident[1]
                    jobs = self.data.WORK / "web_jobs"
                    done = read_json(jobs / (jid + ".done.json"))
                    if done is not None and not done.get("ok"):
                        continue
                    if (
                        done is None
                        and (jobs / (jid + ".log")).exists()
                        and time.time() - p.stat().st_mtime < 3600
                    ):
                        continue
                if mode == "tasks" and kind == "video":
                    script = read_json(p.parent / "script.json", {})
                    topic = (script.get("params") or {}).get("video_subject", "")
                    more = dict(topic=topic, title=topic or p.stem)
                a = self.add_file(
                    root,
                    p,
                    kind,
                    more,
                    priority=4 if kind == "video" else 2 if more else 1,
                )
                if a and kind == "video":
                    self.todo.append((p, a, mode, ident[1] if ident else ""))
            except (
                ValueError,
                TypeError,
                AttributeError,
                KeyError,
                OSError,
                RuntimeError,
                subprocess.SubprocessError,
                Image.DecompressionBombError,
            ) as exc:
                self.failures.append(f"{p.name} · {str(exc)[:140]}")

    def add_file(self, root, p, kind, more=None, priority=1, managed=False):
        if not inside(p, root) or not p.is_file():
            return
        st = p.stat()
        if not st.st_size or (not managed and time.time() - st.st_mtime < self.stable):
            return
        key = str(p)
        prev = self.known.get(key)
        signature = (st.st_size, st.st_mtime_ns, st.st_ctime_ns)
        same = prev and (prev["size"], prev["mtime"], prev["stamp"]) == signature
        if (
            kind == "sub"
            and p.suffix.lower() == ".srt"
            and not same
            and not valid_srt(p)
        ):
            raise ValueError("Mốc phụ đề không hợp lệ")
        a = prev["asset"] if same else digest(p)
        old = self.by_id.get(a)
        fields = dict(more or {})
        credit = fields.pop("credit", "")
        if not old or old["priority"] < priority:
            info = media(p, kind)
            if kind == "script" and p.suffix == ".json":
                obj = read_json(p, {})
                content = story_text(obj)
                if not content:
                    return
                info.update(
                    body=content,
                    title=obj.get("title") or content[:65],
                    topic=obj.get("title", ""),
                )
            elif kind in ("script", "sub", "report") and p.suffix.lower() != ".json":
                with p.open("r", encoding="utf-8-sig", errors="replace") as stream:
                    info["body"] = stream.read(12000)
            info.update({k: v for k, v in fields.items() if v})
            title = str(info.get("title") or p.stem)[:250]
            topic = info.get("topic") or (
                title if kind == "video" and title != p.stem else ""
            )
            speaker = info.get("speaker") or ""
            duration = info.get("duration") or 0
            if not same and p.stat().st_mtime_ns != st.st_mtime_ns:
                return
            self.db.execute(
                """INSERT INTO assets VALUES(?,?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET
                kind=excluded.kind,title=excluded.title,topic=excluded.topic,speaker=excluded.speaker,
                duration=excluded.duration,width=excluded.width,height=excluded.height,body=excluded.body,priority=excluded.priority""",
                (
                    a,
                    kind,
                    title,
                    topic,
                    speaker,
                    duration,
                    info.get("width") or 0,
                    info.get("height") or 0,
                    str(info.get("body", ""))[:16000],
                    priority,
                ),
            )
            self.by_id[a] = self.db.execute(
                "SELECT * FROM assets WHERE id=?", (a,)
            ).fetchone()
            tags = [topic, speaker]
            if duration:
                tags.append(f"{round(duration)} giây")
            w, h = info.get("width"), info.get("height")
            if w and h:
                tags.extend(
                    [f"{min(w,h)}p", "Dọc" if h > w else "Ngang" if w > h else "Vuông"]
                )
            if kind == "audio" and p.parent == self.data.ASSETS / "audio":
                tags.append("Nhạc nền" if p.stem == "bed" else "Hiệu ứng")
            put_tags(self.db, a, tags, "meta")
            self.db.execute("INSERT OR IGNORE INTO jobs(asset) VALUES(?)", (a,))
        self.db.execute(
            """INSERT INTO locations VALUES(?,?,?,?,?,?,?,?,1)
              ON CONFLICT(path) DO UPDATE SET root=excluded.root,asset=excluded.asset,size=excluded.size,
              mtime=excluded.mtime,stamp=excluded.stamp,credit=excluded.credit,seen=excluded.seen,online=1""",
            (key, str(root), a, *signature, credit, self.seen),
        )
        self.visited.add(p)
        self.count += 1
        if self.count % 20 == 0 or not same:
            self.db.commit()
        if self.previews and (not same or not (self.thumb / (a + ".jpg")).exists()):
            thumbnail(p, kind, self.thumb / (a + ".jpg"))
        return a

    def derived_file(self, folder, filename, body, kind, more):
        if not body:
            return
        path = self.derived / folder / filename
        if not inside(path, self.derived):
            return
        path.parent.mkdir(exist_ok=True, parents=True)
        content = body.encode("utf-8")
        if not path.exists() or path.read_bytes() != content:
            path.write_bytes(content)
        return self.add_file(self.derived, path, kind, more, priority=3, managed=True)

    def link(self, p, a, mode, jid):
        from .records import associate

        associate(self, p, a, mode, jid)
