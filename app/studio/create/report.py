"""Timings and voice/quality comparison of one Studio Việt run, as typed data.

Streamlit-free. It reads the same two files the old page reads: the job log (``STAGE`` / ``TIME``
lines) and the ``.qc.json`` sidecar written through ``MPT_VN_REPORT``. The Streamlit page in
``webui/features/vietnamese.py`` should call these functions instead of parsing again.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.studio.create.models import (
    Comparison,
    ComparisonRow,
    Difference,
    JoinMeasure,
    JoinSummary,
    LogicEdit,
    PhoneEvidence,
    PhoneFlag,
    Pause,
    Rhythm,
    Timings,
    TimingRow,
)

# Same labels and order as show_timings() in the old page.
TIMING_LABELS: tuple[tuple[str, str], ...] = (
    ("premise", "Xác định nguyên nhân và kết quả"),
    ("plan", "Viết kịch bản"),
    ("logic", "Rà và sửa mâu thuẫn"),
    ("search", "Chọn cảnh"),
    ("initial_voice", "Tạo giọng lần đầu"),
    ("initial_check", "Đối chiếu lời đọc"),
    ("pairs", "Tạo và kiểm tra lượt đọc liền"),
    ("retry_1", "Đọc lại và chọn giọng · đợt 1"),
    ("retry_2", "Đọc lại và chọn giọng · đợt 2"),
    ("continuity", "Đọc liền và chọn tổ hợp giọng"),
    ("render", "Dựng và xuất MP4"),
    ("check", "Kiểm tra MP4 và lưu kết quả"),
    ("rewrite", "Viết lại, đọc thử và kiểm tra bản ghép mới"),
    ("finish", "Lưu kết quả cuối"),
)
PARTS = ("Gốc", "Sau căn thời lượng", "Bản ghép")


def parse_timings(log_text: str) -> Timings | None:
    """None when the log lacks the plan or total line (the old page then shows nothing)."""
    times: dict[str, float] = {}
    phone_time = 0.0
    for line in log_text.splitlines():
        fields = line.split()
        if len(fields) >= 3 and fields[0] in ("STAGE", "TIME") and fields[2].endswith("s"):
            try:
                elapsed = float(fields[2][:-1])
                if fields[1] == "logic":
                    elapsed += times.get("logic", 0.0)
                times[fields[1]] = elapsed
                if fields[1] == "phones":
                    phone_time += times["phones"]
            except ValueError:
                continue
    if "plan" not in times or "total" not in times:
        return None
    times["plan"] -= times.get("logic", 0.0) + times.get("premise", 0.0)
    rows = [TimingRow(key=key, label=label, seconds=round(times[key], 3))
            for key, label in TIMING_LABELS if key in times]
    return Timings(total=round(times["total"], 3), rows=rows, phone_seconds=round(phone_time, 3))


def _phones(source: dict[str, Any], label: str) -> PhoneEvidence | None:
    evidence = source.get("phones")
    if not evidence:
        return None
    return PhoneEvidence(
        part=label,
        checked=evidence.get("checked"),
        flags=[PhoneFlag(expected=str(f.get("expected", "")), ms=float(f.get("ms", 0.0)),
                         component=str(f.get("component", "")), contrast=str(f.get("contrast", "")))
               for f in evidence.get("flags", [])],
    )


def _join(raw: dict[str, Any] | None) -> JoinMeasure | None:
    if not raw:
        return None
    return JoinMeasure(semitones=raw.get("semitones"), db=raw.get("db"), rate=raw.get("rate"),
                       flags=[str(f) for f in raw.get("flags", [])])


def _rhythm(raw: dict[str, Any] | None) -> Rhythm | None:
    if not raw:
        return None
    return Rhythm(score=float(raw["score"]), rate=float(raw["rate"]),
                  misplaced=[Pause(start=float(p["start"]), end=float(p["end"]))
                             for p in raw.get("misplaced", [])])


def _row(index: int, row: dict[str, Any]) -> ComparisonRow:
    mix = row.get("mix", row)
    phones = [p for p in (_phones(row, PARTS[0]), _phones(row.get("timed", {}), PARTS[1]),
                          _phones(row.get("mix", {}), PARTS[2])) if p]
    return ComparisonRow(
        number=index,
        relisten=bool(row.get("review")),
        similarity=mix.get("similarity"),
        rewritten=bool(row.get("original")),
        original=row.get("original"),
        expected=str(row.get("expected", "")),
        model=str(row.get("model", "")),
        heard=str(row.get("heard", "")),
        secondary_heard=(row.get("secondary") or {}).get("heard"),
        differences=[Difference(expected=d.get("expected"), heard=d.get("heard"))
                     for d in row.get("differences", [])],
        acoustic=[str(a) for a in row.get("acoustic", [])],
        retried=bool(row.get("retried")),
        selected_take=row.get("selected_take"),
        take_count=row.get("take_count", 2) if row.get("retried") else None,
        join=_join(row.get("join")),
        rhythm=_rhythm(mix.get("rhythm")),
        phones=phones,
        errors=[str(e) for e in mix.get("errors", [])],
        timed_heard=(row.get("timed") or {}).get("heard") if (row.get("timed") or {}).get("errors") else None,
        mix_heard=row["mix"].get("heard") if "mix" in row else None,
        mix_acoustic=[str(a) for a in row.get("mix", {}).get("acoustic", [])] if "mix" in row else [],
        words=row.get("words"),
        continuous=bool(row.get("continuous")),
    )


def parse_comparison(rows: list[dict[str, Any]]) -> Comparison | None:
    """Same numbers as show_comparison(): exact matches out of all lines, MP4 check, joins."""
    if not isinstance(rows, list) or not rows:
        return None
    edits = None
    if rows[0].get("logic"):
        edits = [LogicEdit(id=e.get("id"), reason=str(e.get("reason", "")),
                           before=str(e.get("before", "")), after=e.get("after"))
                 for e in rows[0]["logic"].get("edits", [])]
    unit = "phrase" if any("rhythm" in row for row in rows) else "sentence"
    mixed = all("mix" in row for row in rows)
    exact = sum(not row.get("mix", row).get("errors") for row in rows)
    joins = [row["join"] for row in rows if "join" in row]
    return Comparison(
        unit=unit,
        exact=exact,
        total=len(rows),
        mixed=mixed,
        logic_edits=edits,
        review_words=sum(int(r.get("words", 0)) for r in rows) if unit == "phrase" else None,
        joins=JoinSummary(
            continuous=sum(bool(r.get("continuous")) for r in rows),
            total=len(joins),
            relisten=sum(bool(j.get("flags")) for j in joins),
        ) if unit == "phrase" and joins else None,
        rows=[_row(i, row) for i, row in enumerate(rows, 1)],
    )


def read_comparison(qc_path: Path) -> Comparison | None:
    if not qc_path.is_file():
        return None
    try:
        rows = json.loads(qc_path.read_text("utf-8"))
    except (OSError, ValueError):
        return None
    return parse_comparison(rows)
