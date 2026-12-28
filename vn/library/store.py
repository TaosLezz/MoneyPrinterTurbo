"""Content identities are independent of file locations and export runs."""

import hashlib
import sqlite3
import unicodedata
from contextlib import contextmanager, closing
from pathlib import Path

from vn.paths import WORK

KINDS = {
    "video": "Video đã tạo",
    "clip": "B-roll",
    "image": "Hình ảnh",
    "speech": "Giọng đọc",
    "audio": "Âm thanh",
    "script": "Kịch bản",
    "sub": "Phụ đề",
    "report": "Báo cáo",
}
SCHEMA = """
CREATE TABLE IF NOT EXISTS sources(
 root TEXT PRIMARY KEY, label TEXT, builtin INTEGER, active INTEGER DEFAULT 1,
 online INTEGER DEFAULT 1, error TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS assets(
 id TEXT PRIMARY KEY, kind TEXT, title TEXT, topic TEXT, speaker TEXT,
 duration REAL, width INTEGER, height INTEGER, body TEXT, priority INTEGER);
CREATE TABLE IF NOT EXISTS locations(
 path TEXT PRIMARY KEY, root TEXT REFERENCES sources, asset TEXT REFERENCES assets,
 size INTEGER, mtime INTEGER, stamp INTEGER, credit TEXT, seen INTEGER, online INTEGER);
CREATE INDEX IF NOT EXISTS by_content ON locations(asset,online);
CREATE INDEX IF NOT EXISTS by_source ON locations(root);
CREATE TABLE IF NOT EXISTS exports(
 run TEXT PRIMARY KEY, asset TEXT REFERENCES assets, topic TEXT, speaker TEXT, style TEXT,
 revision TEXT, flagged TEXT, seen INTEGER);
CREATE INDEX IF NOT EXISTS by_output ON exports(asset);
CREATE TABLE IF NOT EXISTS links(
 run TEXT REFERENCES exports ON DELETE CASCADE, asset TEXT REFERENCES assets,
 role TEXT, scene INTEGER, PRIMARY KEY(run,asset,role,scene));
CREATE INDEX IF NOT EXISTS by_use ON links(asset);
CREATE TABLE IF NOT EXISTS tags(
 asset TEXT REFERENCES assets, norm TEXT, label TEXT, origin TEXT, PRIMARY KEY(asset,norm,origin));
CREATE INDEX IF NOT EXISTS tag_keys ON tags(norm);
CREATE TABLE IF NOT EXISTS jobs(
 asset TEXT PRIMARY KEY REFERENCES assets, state TEXT DEFAULT 'pending',
 attempts INTEGER DEFAULT 0, next REAL DEFAULT 0, error TEXT DEFAULT '', version INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
PRAGMA user_version=1;
"""


def fold(value):
    value = unicodedata.normalize("NFD", str(value).casefold().replace("đ", "d"))
    return " ".join("".join(c for c in value if not unicodedata.combining(c)).split())


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def inside(path, root):
    try:
        return path.resolve().is_relative_to(Path(root).resolve())
    except (OSError, ValueError, RuntimeError):
        return False


def unique_tags(text):
    return [
        s
        for s in (" ".join(t.split()) for t in text)
        if 0 < len(s) <= 64 and s.isprintable()
    ]


def put_tags(db, asset, tags, origin):
    db.executemany(
        "INSERT OR REPLACE INTO tags VALUES(?,?,?,?)",
        [(asset, fold(s), s, origin) for s in unique_tags(tags)],
    )


def tags_for(db, asset):
    # Never let an asynchronous result override the user's exclusion.
    return db.execute(
        """SELECT label,origin FROM tags t WHERE asset=? AND origin!='removed'
        AND NOT EXISTS(SELECT 1 FROM tags r WHERE r.asset=t.asset AND r.norm=t.norm AND r.origin='removed')
        ORDER BY CASE origin WHEN 'user' THEN 0 WHEN 'meta' THEN 1 ELSE 2 END,norm""",
        (asset,),
    ).fetchall()


class Store:
    def __init__(self, root=None):
        self.root = Path(root or WORK / "library").resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.path = self.root / "library.sqlite3"
        with self.connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version > 1:
                raise RuntimeError("Cần phiên bản thư viện mới hơn.")
            if version == 0:
                if db.execute(
                    "SELECT count(*) FROM sqlite_master WHERE type='table'"
                ).fetchone()[0]:
                    with closing(
                        sqlite3.connect(self.root / "before-v1.sqlite3")
                    ) as backup:
                        db.backup(backup)
                db.executescript(SCHEMA)

    @contextmanager
    def connect(self):
        with closing(sqlite3.connect(self.path, timeout=12)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            with db:
                yield db

    def get(self, key, default=""):
        with self.connect() as db:
            row = db.execute(
                "SELECT value FROM settings WHERE key=?", (key,)
            ).fetchone()
            return row[0] if row else default

    def set(self, key, value):
        with self.connect() as db:
            db.execute("INSERT OR REPLACE INTO settings VALUES(?,?)", (key, str(value)))

    def add(self, path, label=None, builtin=False):
        path = Path(path).expanduser().resolve()
        if not builtin and (
            not path.is_dir() or path == Path(path.anchor) or inside(path, self.root)
        ):
            raise ValueError("Hãy chọn một thư mục dữ liệu có thể đọc trên máy chủ.")
        with self.connect() as db:
            old = db.execute(
                "SELECT builtin,active FROM sources WHERE root=?", (str(path),)
            ).fetchone()
            if old and old["active"] and not builtin:
                raise ValueError("Thư mục này đã có trong danh sách.")
            if old and builtin and not old["builtin"]:
                db.execute(
                    "UPDATE sources SET active=1,builtin=1,label=? WHERE root=?",
                    (label, str(path)),
                )
            if not old:
                db.execute(
                    "INSERT INTO sources(root,label,builtin) VALUES(?,?,?)",
                    (str(path), label or path.name, int(builtin)),
                )
            elif not builtin:
                db.execute("UPDATE sources SET active=1 WHERE root=?", (str(path),))
        return path

    def sources(self):
        with self.connect() as db:
            return [
                dict(r)
                for r in db.execute(
                    """SELECT s.*,count(l.path) AS n FROM sources s
            LEFT JOIN locations l ON l.root=s.root AND l.online=1 WHERE s.active=1
            GROUP BY s.root ORDER BY s.builtin DESC,s.label"""
                )
            ]

    def remove(self, path):
        with self.connect() as db:
            db.execute(
                "UPDATE sources SET active=0 WHERE root=? AND builtin=0", (str(path),)
            )

    def edit(self, asset, add=(), remove=()):
        with self.connect() as db:
            for labels, origin in ((remove, "removed"), (add, "user")):
                for tag in unique_tags(labels):
                    db.execute(
                        "DELETE FROM tags WHERE asset=? AND norm=? AND origin IN ('removed','user')",
                        (asset, fold(tag)),
                    )
                    put_tags(db, asset, [tag], origin)

    def tags(self, asset):
        with self.connect() as db:
            return [(r["label"], r["origin"]) for r in tags_for(db, asset)]

    def paths(self, asset):
        with self.connect() as db:
            return [
                dict(row)
                for row in db.execute(
                    """SELECT l.*,s.label FROM locations l JOIN sources s
                ON s.root=l.root WHERE asset=? AND active=1 ORDER BY online DESC,path""",
                    (asset,),
                )
            ]

    def file(self, asset):
        for item in self.paths(asset):
            path = Path(item["path"])
            if not item["online"] or not inside(path, item["root"]):
                continue
            try:
                stat = path.stat()
                if (stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns) == (
                    item["size"],
                    item["mtime"],
                    item["stamp"],
                ):
                    return path
            except OSError:
                pass
        return None

    def related(self, asset):
        with self.connect() as db:
            where = "EXISTS(SELECT 1 FROM locations l JOIN sources s ON s.root=l.root WHERE l.asset=a.id AND s.active=1)"
            runs = [
                dict(r)
                for r in db.execute(
                    f"""SELECT e.*,a.title FROM exports e JOIN assets a ON a.id=e.asset
              WHERE {where} AND (e.asset=? OR e.run IN(SELECT run FROM links WHERE asset=?))
              ORDER BY e.run DESC""",
                    (asset, asset),
                )
            ]
            for run in runs:
                run["items"] = [
                    dict(r)
                    for r in db.execute(
                        f"""SELECT a.id,a.title,a.kind,k.role,k.scene
                    FROM links k JOIN assets a ON a.id=k.asset WHERE k.run=? AND {where}
                    ORDER BY k.scene,k.role""",
                        (run["run"],),
                    )
                ]
            return runs

    def rows(self):
        with self.connect() as db:
            items = {
                r["id"]: dict(
                    r, tags={}, names=[], sources=[], runs=0, styles=[], versions=[]
                )
                for r in db.execute(
                    """
               SELECT a.*,max(l.mtime) AS date,sum(l.online) AS online,count(*) AS copies,j.state,j.error
               FROM assets a JOIN locations l ON l.asset=a.id JOIN sources s ON s.root=l.root
               LEFT JOIN jobs j ON a.id=j.asset WHERE s.active=1 GROUP BY a.id ORDER BY date DESC"""
                )
            }
            for r in db.execute(
                "SELECT asset,label,path FROM locations JOIN sources USING(root) WHERE active=1"
            ):
                item = items[r["asset"]]
                item["names"].append(Path(r["path"]).name)
                item["sources"].append(r["label"])
            for r in db.execute("SELECT asset,style,topic,speaker,run FROM exports"):
                if r["asset"] in items:
                    v = items[r["asset"]]
                    v["runs"] += 1
                    v["styles"].append(r["style"])
                    v["versions"].extend([r["topic"], r["speaker"], r["run"]])
            for r in db.execute(
                """SELECT asset,norm,label,origin FROM tags t WHERE NOT EXISTS(
              SELECT 1 FROM tags r WHERE r.asset=t.asset AND r.norm=t.norm AND r.origin='removed')
              ORDER BY CASE origin WHEN 'user' THEN 0 WHEN 'meta' THEN 1 ELSE 2 END"""
            ):
                if r["asset"] in items:
                    items[r["asset"]]["tags"].setdefault(r["norm"], r["label"])
            for item in items.values():
                item["search"] = fold(
                    " ".join(
                        [
                            item["title"],
                            item["topic"],
                            item["speaker"],
                            item["body"],
                            *item["tags"].values(),
                            *item["names"],
                            *item["versions"],
                        ]
                    )
                )
            return list(items.values())

    def backup(self):
        dest = self.root / "backup.sqlite3"
        with self.connect() as db, closing(sqlite3.connect(dest)) as other:
            db.backup(other)
        return dest
