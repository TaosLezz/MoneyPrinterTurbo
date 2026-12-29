"""In-memory snapshot of the local library, rebuilt only when the catalogue changes.

The Streamlit page loaded every row on each rerun. Here the rows are read once into
plain Python objects and reused by every request until the SQLite file (and its WAL)
changes. Writes made by this process call ``invalidate`` so the next read is fresh.
While the background scanner writes, the snapshot is at most ``MAX_AGE`` seconds old.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import re
import unicodedata

from vn.library.store import Store

# Same result as vn.library.store.fold, but the per-character Python loop is replaced by one
# regular expression: about twice as fast on a full catalogue of long scripts.
_COMBINING = re.compile(
    "["
    + "".join(chr(c) for c in range(0x300, 0x10000) if unicodedata.combining(chr(c)))
    + "]"
)


def fold(value) -> str:
    text = unicodedata.normalize("NFD", str(value).casefold().replace("đ", "d"))
    return " ".join(_COMBINING.sub("", text).split())


MAX_AGE = (
    2.0  # seconds a changed catalogue may be served stale while the scanner writes
)


@dataclass(slots=True)
class Row:
    id: str
    kind: str
    title: str
    topic: str
    voice: str
    duration: float
    width: int
    height: int
    search: str  # folded text the query matches against
    tags: list[tuple[str, str]]  # (label, origin), best origin first
    tag_norms: frozenset[str]
    sources: frozenset[str]  # labels of active sources holding a copy
    names: tuple[str, ...]  # file names only, never paths
    styles: tuple[str, ...]  # newest export first, empty ones dropped
    topics_all: frozenset[str]  # own topic plus topics of exports
    voices_all: frozenset[str]
    runs: int
    date: int  # newest mtime, ns
    day: str  # local calendar day of ``date``, ISO
    seen: int  # newest scan time, ns
    state: str | None
    error: str
    online: int  # copies that can be read now
    copies: int

    @property
    def is_online(self) -> bool:
        return self.online > 0


@dataclass(slots=True)
class Snapshot:
    rows: list[Row]
    by_id: dict[str, Row]
    built_at: float
    signature: tuple
    generation: int


def _signature(path: Path) -> tuple:
    parts = []
    for candidate in (path, path.with_name(path.name + "-wal")):
        try:
            stat = candidate.stat()
            parts.append((stat.st_size, stat.st_mtime_ns))
        except OSError:
            parts.append(None)
    return tuple(parts)


def _day(ns: int) -> str:
    return datetime.fromtimestamp(ns / 1e9).date().isoformat()


_BASENAME = re.compile(
    r"[\\/]"
)  # Windows and POSIX separators, without pathlib per row
_folded: dict[str, tuple[str, str]] = {}  # item id -> (raw text, folded text)


def build(store: Store, generation: int) -> Snapshot:
    with store.connect() as db:
        items = db.execute(
            """SELECT a.id,a.kind,a.title,a.topic,a.speaker,a.duration,a.width,a.height,a.body,
               max(l.mtime) AS date,max(l.seen) AS seen,sum(l.online) AS online,count(*) AS copies,
               j.state AS state,j.error AS error
               FROM assets a JOIN locations l ON l.asset=a.id JOIN sources s ON s.root=l.root
               LEFT JOIN jobs j ON j.asset=a.id WHERE s.active=1 GROUP BY a.id"""
        ).fetchall()
        tags = db.execute(
            """SELECT asset,norm,label,origin FROM tags t WHERE origin!='removed' AND NOT EXISTS(
               SELECT 1 FROM tags r WHERE r.asset=t.asset AND r.norm=t.norm AND r.origin='removed')
               ORDER BY CASE origin WHEN 'user' THEN 0 WHEN 'meta' THEN 1 ELSE 2 END,norm"""
        ).fetchall()
        places = db.execute(
            """SELECT l.asset,l.path,s.label FROM locations l JOIN sources s ON s.root=l.root
               WHERE s.active=1"""
        ).fetchall()
        exports = db.execute(
            "SELECT asset,run,style,topic,speaker FROM exports ORDER BY run DESC"
        ).fetchall()

    tag_map: dict[str, list[tuple[str, str]]] = {}
    norm_map: dict[str, set[str]] = {}
    for r in tags:
        tag_map.setdefault(r["asset"], []).append((r["label"], r["origin"]))
        norm_map.setdefault(r["asset"], set()).add(r["norm"])
    source_map: dict[str, set[str]] = {}
    name_map: dict[str, list[str]] = {}
    for r in places:
        source_map.setdefault(r["asset"], set()).add(r["label"])
        name_map.setdefault(r["asset"], []).append(_BASENAME.split(r["path"])[-1])
    style_map: dict[str, list[str]] = {}
    topic_map: dict[str, set[str]] = {}
    voice_map: dict[str, set[str]] = {}
    run_map: dict[str, int] = {}
    version_map: dict[str, list[str]] = {}
    for r in exports:
        a = r["asset"]
        run_map[a] = run_map.get(a, 0) + 1
        style_map.setdefault(a, []).append(r["style"] or "")
        topic_map.setdefault(a, set()).add(r["topic"] or "")
        voice_map.setdefault(a, set()).add(r["speaker"] or "")
        version_map.setdefault(a, []).extend(
            [r["topic"] or "", r["speaker"] or "", r["run"]]
        )

    rows: list[Row] = []
    for r in items:
        a = r["id"]
        labels = [label for label, _ in tag_map.get(a, [])]
        date = int(r["date"] or 0)
        topic_all = {r["topic"] or "", *topic_map.get(a, ())} - {""}
        voice_all = {r["speaker"] or "", *voice_map.get(a, ())} - {""}
        raw = " ".join(
            [
                r["title"] or "",
                r["topic"] or "",
                r["speaker"] or "",
                r["body"] or "",
                *labels,
                *name_map.get(a, ()),
                *version_map.get(a, ()),
            ]
        )
        # Folding is the costly step; reuse it while the text of this item is unchanged.
        cached = _folded.get(a)
        if cached is not None and cached[0] == raw:
            search = cached[1]
        else:
            search = fold(raw)
            _folded[a] = (raw, search)
        rows.append(
            Row(
                id=a,
                kind=r["kind"],
                title=r["title"] or "",
                topic=r["topic"] or "",
                voice=r["speaker"] or "",
                duration=float(r["duration"] or 0),
                width=int(r["width"] or 0),
                height=int(r["height"] or 0),
                search=search,
                tags=tag_map.get(a, []),
                tag_norms=frozenset(norm_map.get(a, ())),
                sources=frozenset(source_map.get(a, ())),
                names=tuple(name_map.get(a, ())),
                styles=tuple(s for s in style_map.get(a, []) if s),
                topics_all=frozenset(topic_all),
                voices_all=frozenset(voice_all),
                runs=run_map.get(a, 0),
                date=date,
                day=_day(date) if date else "",
                seen=int(r["seen"] or 0),
                state=r["state"],
                error=r["error"] or "",
                online=int(r["online"] or 0),
                copies=int(r["copies"] or 0),
            )
        )
    rows.sort(key=lambda x: x.date, reverse=True)
    return Snapshot(
        rows=rows,
        by_id={row.id: row for row in rows},
        built_at=time.monotonic(),
        signature=_signature(store.path),
        generation=generation,
    )


class Index:
    """One snapshot per catalogue folder. Thread-safe; rebuilds happen under a lock."""

    def __init__(self, store: Store):
        self.store = store
        self._lock = threading.Lock()
        self._snapshot: Snapshot | None = None
        self._generation = 0
        self._forced = True

    def invalidate(self) -> None:
        with self._lock:
            self._forced = True

    def snapshot(self) -> Snapshot:
        with self._lock:
            current = self._snapshot
            if current is not None and not self._forced:
                if current.signature == _signature(self.store.path):
                    return current
                if time.monotonic() - current.built_at < MAX_AGE:
                    return current
            self._generation += 1
            self._snapshot = build(self.store, self._generation)
            self._forced = False
            return self._snapshot


_indexes: dict[str, Index] = {}
_indexes_lock = threading.Lock()


def index_for(store: Store) -> Index:
    key = str(store.root)
    with _indexes_lock:
        found = _indexes.get(key)
        if found is None or found.store is not store:
            found = _indexes[key] = Index(store)
        return found
