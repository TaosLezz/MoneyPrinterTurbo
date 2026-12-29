"""Typed report parser for Studio Việt runs: timings and quality comparison. Streamlit-free."""

import ast
import json
from pathlib import Path

from app.studio.create import report

LOG = """\
STEP plan
STAGE premise 1.000s
STAGE logic 0.500s
STAGE plan 4.000s
TIME search 2.000s
TIME phones 0.250s
TIME total 12.000s
"""


def test_timings_subtract_premise_and_logic_from_plan_like_the_old_page():
    timings = report.parse_timings(LOG)
    assert timings is not None
    rows = {row.key: row.seconds for row in timings.rows}
    assert rows["plan"] == 2.5  # 4.0 - (0.5 logic + 1.0 premise)
    assert rows["logic"] == 0.5
    assert timings.total == 12.0
    assert timings.phone_seconds == 0.25
    assert [row.key for row in timings.rows] == ["premise", "plan", "logic", "search"]  # TIMING_LABELS order


def test_no_timings_without_plan_and_total():
    assert report.parse_timings("TIME total 3.0s\n") is None
    assert report.parse_timings("TIME plan 3.0s\n") is None


def test_bad_numbers_are_skipped():
    timings = report.parse_timings("TIME plan xs\nTIME plan 2.0s\nTIME total 5.0s\n")
    assert timings is not None and timings.total == 5.0


def _sentence_row(**extra):
    row = {
        "expected": "Chào bạn", "model": "ly", "heard": "Chào bạn",
        "mix": {"errors": [], "heard": "Chào bạn", "similarity": 0.91, "acoustic": ["a"]},
        "review": False, "differences": [], "acoustic": [], "secondary": None,
    }
    row.update(extra)
    return row


def test_comparison_counts_exact_lines_and_flags_relisten():
    rows = [
        _sentence_row(),
        _sentence_row(review=True, mix={"errors": ["x"], "heard": "y", "similarity": 0.5}),
    ]
    rows[0]["logic"] = {"edits": [{"id": 1, "reason": "trùng", "before": "a", "after": None}]}
    comparison = report.parse_comparison(rows)
    assert comparison is not None
    assert comparison.unit == "sentence"
    assert comparison.exact == 1 and comparison.total == 2
    assert comparison.mixed is True
    assert comparison.logic_edits and comparison.logic_edits[0].after is None
    assert comparison.rows[1].relisten is True
    assert comparison.rows[0].similarity == 0.91


def test_phrase_unit_with_joins_and_rhythm():
    rows = [
        {"rhythm": {"score": 80},
         "words": 12, "continuous": True, "join": {"semitones": 1.2, "db": -0.5, "rate": 0.1, "flags": ["gap"]},
         "expected": "a", "model": "ly", "heard": "a",
         "mix": {"errors": [], "heard": "a", "rhythm": {"score": 80, "rate": 3.1, "misplaced": [{"start": 1, "end": 1.5}]}}},
    ]
    comparison = report.parse_comparison(rows)
    assert comparison is not None
    assert comparison.unit == "phrase"
    assert comparison.review_words == 12
    assert comparison.joins is not None and comparison.joins.relisten == 1
    assert comparison.rows[0].rhythm is not None and comparison.rows[0].rhythm.misplaced[0].end == 1.5


def test_read_comparison_handles_missing_and_broken_files(tmp_path: Path):
    assert report.read_comparison(tmp_path / "none.qc.json") is None
    broken = tmp_path / "bad.qc.json"
    broken.write_text("{not json", encoding="utf8")
    assert report.read_comparison(broken) is None
    good = tmp_path / "ok.qc.json"
    good.write_text(json.dumps([_sentence_row()]), encoding="utf8")
    assert report.read_comparison(good).total == 1


def test_parser_module_does_not_import_streamlit():
    source = Path(report.__file__).read_text(encoding="utf8")
    imported = {n.names[0].name.split(".")[0] for n in ast.walk(ast.parse(source))
                if isinstance(n, ast.Import)}
    imported |= {n.module.split(".")[0] for n in ast.walk(ast.parse(source))
                 if isinstance(n, ast.ImportFrom) and n.module}
    assert "streamlit" not in imported
