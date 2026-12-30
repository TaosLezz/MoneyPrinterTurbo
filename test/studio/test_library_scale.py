"""20,000 generated rows: the library must stay fast, and the ZIP must not hold files in RAM.

The rows are inserted with SQL in bulk (no files on disk, so ``store.file`` returns None and
media stays null). The timings are printed; run with ``-s`` to see them.
"""

from __future__ import annotations

import hashlib
import io
import os
import sys
import time
import zipfile

# ruff: noqa: F811, F401  (pytest fixtures: imported here, then named as test arguments)
from test_library_helpers import Catalogue, api, cat

from app.studio.library import archive, service
from app.studio.library.index import build

ROWS = 20_000
# Coverage traces every line, and the machines of GitHub are slow on top of that.
SLOWER = 4 if "coverage" in sys.modules else 1
BUDGET_S = 1.0  # every request, warm or cold, except the very first snapshot build
COLD_BUDGET_S = (
    2.5  # the first build of the snapshot after start-up (or after a big change)
)


def _generate(cat: Catalogue) -> None:
    kinds = ["video", "clip", "image", "speech", "script", "sub", "report", "audio"]
    topics = [f"Chủ đề số {n}" for n in range(400)]
    voices = [f"Giọng {n}" for n in range(12)]
    base = cat.clock * 10**9
    with cat.store.connect() as db:
        assets, locations, tags, jobs, exports, links = [], [], [], [], [], []
        for i in range(ROWS):
            aid = hashlib.sha256(f"row-{i}".encode()).hexdigest()
            kind = kinds[i % len(kinds)]
            topic = topics[i % len(topics)]
            speaker = voices[i % len(voices)] if kind in ("speech", "video") else ""
            body = ("Đây là lời đọc thử nghiệm cho cảnh số %d. " % i) * 20
            assets.append(
                (
                    aid,
                    kind,
                    f"Tiêu đề {i} · {topic}",
                    topic,
                    speaker,
                    float(5 + i % 120),
                    1080,
                    1920,
                    body,
                    1,
                )
            )
            locations.append(
                (
                    f"{cat.root}/tep-{i}.mp4",
                    cat.root,
                    aid,
                    1000 + i,
                    base + i * 10**6,
                    base + i,
                    "",
                    time.time_ns(),
                    1,
                )
            )
            tags.append((aid, f"the {i % 50}", f"Thẻ {i % 50}", "meta"))
            tags.append((aid, f"biển {i % 7}", f"Biển {i % 7}", "ai"))
            jobs.append(
                (aid, ["done", "pending", "error", "unknown"][i % 4], 0, 0, "", 1)
            )
            if kind == "video" and i % 3 == 0:
                run = f"run-{i}"
                exports.append(
                    (
                        run,
                        aid,
                        topic,
                        speaker,
                        ["Tiêu chuẩn", "Review phim"][i % 2],
                        "",
                        "",
                        time.time_ns(),
                    )
                )
        db.executemany("INSERT INTO assets VALUES(?,?,?,?,?,?,?,?,?,?)", assets)
        db.executemany("INSERT INTO locations VALUES(?,?,?,?,?,?,?,?,?)", locations)
        db.executemany("INSERT OR REPLACE INTO tags VALUES(?,?,?,?)", tags)
        db.executemany(
            "INSERT INTO jobs(asset,state,attempts,next,error,version) VALUES(?,?,?,?,?,?)",
            jobs,
        )
        db.executemany("INSERT INTO exports VALUES(?,?,?,?,?,?,?,?)", exports)
        for run, aid, *_ in exports[:200]:
            links.append((run, assets[0][0], "Cảnh đã dựng", 1))
        db.executemany("INSERT OR IGNORE INTO links VALUES(?,?,?,?)", links)


def _timed(fn):
    start = time.perf_counter()
    value = fn()
    return value, time.perf_counter() - start


def test_twenty_thousand_rows_stay_fast(cat, api, capsys):
    _generate(cat)
    service.invalidate()
    timings = {}

    snap, timings["snapshot (cold, 20k rows)"] = _timed(service.snapshot)
    assert len(snap.rows) == ROWS
    _, timings["snapshot (warm)"] = _timed(service.snapshot)

    def get(path, **params):
        return api.get(f"/api/v1/studio/library{path}", params=params)

    first, timings["list 60 newest (first page)"] = _timed(
        lambda: get("/items", limit=60).json()
    )
    assert first["total"] == ROWS and len(first["items"]) == 60
    _, timings["list 60 newest (cached sort)"] = _timed(
        lambda: get("/items", limit=60).json()
    )

    _, timings["search 'biển sâu' (no hit)"] = _timed(
        lambda: get("/items", q="biển sâu").json()
    )
    voice = get("/items", limit=1, kind="speech", voice="Giọng 3").json()
    assert voice["total"] > 0
    _, timings["filter kind + voice, first page"] = _timed(
        lambda: get("/items", limit=60, kind="speech", voice="Giọng 3").json()
    )

    cursor = first["next_cursor"]
    deep = None
    for _ in range(40):
        deep = get("/items", limit=100, cursor=cursor).json()
        cursor = deep["next_cursor"]
    _, timings["page 41 (100 per page, keyset)"] = _timed(
        lambda: get("/items", limit=100, cursor=cursor).json()
    )

    _, timings["facets (6 groups, 20k rows)"] = _timed(lambda: get("/facets").json())
    _, timings["facets with another filter"] = _timed(
        lambda: get("/facets", kind="video").json()
    )
    _, timings["summary"] = _timed(lambda: get("/summary").json())
    detail_id = first["items"][0]["id"]
    _, timings["item detail (body + exports)"] = _timed(
        lambda: get(f"/items/{detail_id}").json()
    )

    with capsys.disabled():
        print(f"\nTiming for {ROWS} rows (seconds):")
        for label, seconds in timings.items():
            print(f"  {label:<40} {seconds:8.3f}")
    for label, seconds in timings.items():
        if "warm" in label or "cached" in label:
            continue
        limit = COLD_BUDGET_S if "cold" in label else BUDGET_S
        assert seconds < limit * SLOWER, f"{label} took {seconds:.2f}s"


def test_zip_streams_in_small_chunks_not_one_buffer(tmp_path):
    big = tmp_path / "lon.bin"
    payload = os.urandom(3 * 1024 * 1024)  # random data, stored as-is
    big.write_bytes(payload)
    pieces = list(archive.stream([("lon.bin", big)], []))
    assert len(pieces) > 3, "the archive must arrive in several pieces"
    assert max(len(p) for p in pieces) <= archive.CHUNK + 1024 * 64
    data = b"".join(pieces)
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        assert zf.read("lon.bin") == payload
        assert zf.getinfo("lon.bin").compress_type == zipfile.ZIP_STORED


def test_snapshot_build_is_pure_read(cat):
    cat.add("only.mp4", title="Chỉ đọc")
    before = cat.store.path.stat().st_mtime_ns
    build(cat.store, 1)
    assert cat.store.path.stat().st_mtime_ns == before
