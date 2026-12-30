"""Filtering, sorting, keyset paging, facets and the overview numbers.

Filter meaning is the same as the Streamlit page (``webui/features/library.py``):
every word of the query must appear in the folded search text; a topic, voice or style
matches the item's own value or the value of any export that used it; "missing" means no
readable copy. Two intentional changes: duration is a range instead of a rounded value,
and tags can match in ``any`` mode as well as ``all``.
"""

from __future__ import annotations

import base64
import json
from collections import OrderedDict
from dataclasses import dataclass
from math import gcd
from threading import Lock
from typing import Iterable

from vn.library.store import KINDS, fold

from .index import Row, Snapshot

STATE_LABELS = {
    "done": "Đã gắn thẻ AI",
    "unknown": "Chưa phân loại",
    "error": "Cần thử lại",
    "pending": "Đang chờ",
    "processing": "Đang phân tích",
    "missing": "Thiếu tệp",
}
ORIGIN_LABELS = {"meta": "Dữ liệu tệp", "user": "Thủ công", "ai": "AI"}
SORTS = {
    "date_desc": ("date", True),
    "date_asc": ("date", False),
    "title_asc": ("title", False),
    "title_desc": ("title", True),
    "duration_asc": ("duration", False),
    "duration_desc": ("duration", True),
    "runs_desc": ("runs", True),
    "topic_asc": ("topic", False),
}
FACET_LIMIT = 200


@dataclass(frozen=True)
class Filters:
    q: tuple[str, ...] = ()
    kind: str | None = None
    tags: frozenset[str] = frozenset()
    tag_mode: str = "all"
    topic: str | None = None
    voice: str | None = None
    source: str | None = None
    style: str | None = None
    state: str | None = None
    duration_min: float | None = None
    duration_max: float | None = None
    day_from: str | None = None
    day_to: str | None = None
    orientation: str | None = None

    def key(self) -> tuple:
        return (
            self.q,
            self.kind,
            tuple(sorted(self.tags)),
            self.tag_mode,
            self.topic,
            self.voice,
            self.source,
            self.style,
            self.state,
            self.duration_min,
            self.duration_max,
            self.day_from,
            self.day_to,
            self.orientation,
        )


def make_filters(
    q: str = "",
    kind: str | None = None,
    tags: Iterable[str] = (),
    tag_mode: str = "all",
    topic: str | None = None,
    voice: str | None = None,
    source: str | None = None,
    style: str | None = None,
    state: str | None = None,
    duration_min: float | None = None,
    duration_max: float | None = None,
    day_from: str | None = None,
    day_to: str | None = None,
    orientation: str | None = None,
) -> Filters:
    return Filters(
        q=tuple(fold(q).split()),
        kind=kind or None,
        tags=frozenset(fold(t) for t in tags if fold(t)),
        tag_mode=tag_mode,
        topic=topic or None,
        voice=voice or None,
        source=source or None,
        style=style or None,
        state=state or None,
        duration_min=duration_min,
        duration_max=duration_max,
        day_from=day_from,
        day_to=day_to,
        orientation=orientation or None,
    )


def _match(row: Row, f: Filters, skip: str | None = None) -> bool:
    if skip != "q" and f.q and not all(t in row.search for t in f.q):
        return False
    if skip != "kind" and f.kind and row.kind != f.kind:
        return False
    if skip != "tags" and f.tags:
        hits = f.tags & row.tag_norms
        if (len(hits) < len(f.tags)) if f.tag_mode == "all" else not hits:
            return False
    if skip != "topic" and f.topic and f.topic not in row.topics_all:
        return False
    if skip != "voice" and f.voice and f.voice not in row.voices_all:
        return False
    if skip != "source" and f.source and f.source not in row.sources:
        return False
    if skip != "style" and f.style and f.style not in row.styles:
        return False
    if skip != "state" and f.state:
        if f.state == "missing":
            if row.is_online:
                return False
        elif row.state != f.state:
            return False
    if skip != "duration" and (
        f.duration_min is not None or f.duration_max is not None
    ):
        if not row.duration:
            return False
        if f.duration_min is not None and row.duration < f.duration_min:
            return False
        if f.duration_max is not None and row.duration > f.duration_max:
            return False
    if skip != "orientation" and f.orientation:
        if not row.width or not row.height:
            return False
        shape = (
            "landscape"
            if row.width > row.height
            else "portrait"
            if row.width < row.height
            else "square"
        )
        if shape != f.orientation:
            return False
    if skip != "day" and (f.day_from or f.day_to):
        if not row.day:
            return False
        if f.day_from and row.day < f.day_from:
            return False
        if f.day_to and row.day > f.day_to:
            return False
    return True


def _primary(row: Row, field: str):
    if field == "title":
        return fold(row.title)
    if field == "duration":
        return row.duration
    if field == "runs":
        return row.runs
    if field == "topic":
        # Items without a topic go last, under the same heading order as the saved topics.
        return fold(row.topic) or "\uffff"
    return row.date


class Cache:
    """Filtered and sorted id lists, reused while the snapshot does not change."""

    def __init__(self, size: int = 48):
        self._data: OrderedDict = OrderedDict()
        self._size = size
        self._lock = Lock()

    def get(self, key):
        with self._lock:
            if key in self._data:
                self._data.move_to_end(key)
                return self._data[key]
        return None

    def put(self, key, value):
        with self._lock:
            self._data[key] = value
            self._data.move_to_end(key)
            while len(self._data) > self._size:
                self._data.popitem(last=False)


_cache = Cache()


def sorted_rows(snap: Snapshot, f: Filters, sort: str) -> list[Row]:
    key = ("rows", id(snap), snap.generation, f.key(), sort)
    found = _cache.get(key)
    if found is not None:
        return found
    field, desc = SORTS[sort]
    rows = [r for r in snap.rows if _match(r, f)]
    rows.sort(key=lambda r: (_primary(r, field), r.id), reverse=desc)
    _cache.put(key, rows)
    return rows


def encode_cursor(sort: str, row: Row) -> str:
    field, _ = SORTS[sort]
    raw = json.dumps([_primary(row, field), row.id], separators=(",", ":"))
    return base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")


def decode_cursor(token: str | None):
    if not token:
        return None
    try:
        padded = token + "=" * (-len(token) % 4)
        value = json.loads(base64.urlsafe_b64decode(padded.encode()).decode())
        if isinstance(value, list) and len(value) == 2 and isinstance(value[1], str):
            return value[0], value[1]
    except (ValueError, TypeError, UnicodeDecodeError):
        pass
    return "invalid"


def page(snap: Snapshot, f: Filters, sort: str, limit: int, cursor: str | None):
    """Return (rows of this page, total matches, next cursor or None)."""
    rows = sorted_rows(snap, f, sort)
    position = decode_cursor(cursor)
    if position == "invalid":
        raise ValueError("cursor")
    desc = SORTS[sort][1]
    start = 0
    if position is not None:
        lo, hi = 0, len(rows)
        # Rows are ordered by (primary, id); find the first one after the cursor.
        target = position
        while lo < hi:
            mid = (lo + hi) // 2
            here = (_primary(rows[mid], SORTS[sort][0]), rows[mid].id)
            after = here < target if desc else here > target
            if after:
                hi = mid
            else:
                lo = mid + 1
        start = lo
    chunk = rows[start : start + limit]
    more = start + limit < len(rows)
    next_cursor = encode_cursor(sort, chunk[-1]) if chunk and more else None
    return chunk, len(rows), next_cursor


COMMON_RATIOS = ((9, 16), (16, 9), (1, 1), (3, 4), (4, 3), (4, 5), (5, 4), (2, 3), (3, 2), (21, 9))


def ratio_label(width: int, height: int) -> str | None:
    """ "9:16", also when the size was rounded to even pixels (320x568). Same rule as the frontend."""
    if not width or not height:
        return None
    for w, h in COMMON_RATIOS:
        if abs(width * h / (height * w) - 1) < 0.01:
            return f"{w}:{h}"
    g = gcd(width, height)
    return f"{width // g}:{height // g}"


def facets(snap: Snapshot, f: Filters) -> dict[str, list[tuple[str, str, int]]]:
    """Counts per value for each facet, with the facet's own filter left out.

    Each count answers "how many results if I pick this value": the other filters still apply.
    """
    key = ("facets", id(snap), snap.generation, f.key())
    found = _cache.get(key)
    if found is not None:
        return found

    def count(dimension, values_of):
        tally: dict[str, int] = {}
        for row in snap.rows:
            if not _match(row, f, skip=dimension):
                continue
            for value in values_of(row):
                tally[value] = tally.get(value, 0) + 1
        return tally

    labels_by_norm: dict[str, str] = {}
    for row in snap.rows:
        for label, _ in row.tags:
            labels_by_norm.setdefault(fold(label), label)

    result: dict[str, list[tuple[str, str, int]]] = {}
    kinds = count("kind", lambda r: (r.kind,))
    result["kinds"] = [(k, KINDS.get(k, k), n) for k, n in kinds.items()]
    tags = count("tags", lambda r: r.tag_norms)
    result["tags"] = [(n, labels_by_norm.get(n, n), c) for n, c in tags.items()]
    voices = count("voice", lambda r: r.voices_all)
    result["voices"] = [(v, v, c) for v, c in voices.items()]
    topics = count("topic", lambda r: r.topics_all)
    result["topics"] = [(t, t, c) for t, c in topics.items()]
    sources = count("source", lambda r: r.sources)
    result["sources"] = [(s, s, c) for s, c in sources.items()]
    styles = count("style", lambda r: r.styles)
    result["styles"] = [(s, s, c) for s, c in styles.items()]
    for name in result:
        result[name] = sorted(result[name], key=lambda x: (-x[2], fold(x[1])))[
            :FACET_LIMIT
        ]
    _cache.put(key, result)
    return result


def summary(snap: Snapshot) -> dict[str, int]:
    return {
        "exports": sum(max(1, r.runs) for r in snap.rows if r.kind == "video"),
        "items": len(snap.rows),
        "copies": sum(r.copies for r in snap.rows),
        "waiting": sum(
            1 for r in snap.rows if r.state in ("pending", "processing") and r.is_online
        ),
    }


def state_label(state: str | None) -> str:
    return STATE_LABELS.get(state or "", "Chưa phân loại")


def kind_label(kind: str) -> str:
    return KINDS.get(kind, kind)
