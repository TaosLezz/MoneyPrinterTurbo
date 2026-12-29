"""Fake trend videos for the e2e spec, written with the engine's own files in the isolated home.

Run from the worktree root with ``. ../ui/env.sh`` so that vn.paths points at the isolated home.
No network, no GPU: the WAV files are silence and the scores are placeholders for the layout only.
"""
import json
import sys
import time
import wave
from pathlib import Path

# Run as a file, Python puts this folder first, not the worktree: put the worktree root first so that
# `vn` is the worktree's package and not another checkout's.
WORKTREE = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(WORKTREE))
assert (WORKTREE / "vn" / "trends.py").is_file(), WORKTREE

from vn import trends as engine  # noqa: E402

SEEDS = {
    "discovered": "TrendSeed01",
    "separated": "TrendSeed03",
    "evaluated": "TrendSeed02",
}


def wav(path: Path, seconds: float = 0.5) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(24000)
        out.writeframes(b"\x00\x00" * int(24000 * seconds))


def main() -> None:
    assert str(engine.BASE).startswith(str(WORKTREE.parent / "ui")), engine.BASE
    engine.BASE.mkdir(parents=True, exist_ok=True)
    rows = [
        {"id": SEEDS["discovered"], "title": "Review phim hành động mới", "channel": "Kênh thử nghiệm A",
         "upload_date": "20261220", "view_count": 2400000, "duration": 1260},
        {"id": SEEDS["separated"], "title": "Tóm tắt phim tình cảm", "channel": "Kênh thử nghiệm B",
         "upload_date": "20261222", "view_count": 1600000, "duration": 980},
        {"id": SEEDS["evaluated"], "title": "Review phim hài cuối tuần", "channel": "Kênh thử nghiệm C",
         "upload_date": "20261225", "view_count": 1900000, "duration": 1100},
    ]
    engine.save(engine.INDEX, {"updated": time.time(), "videos": rows})
    sep = engine.BASE / SEEDS["separated"]
    wav(sep / "isolated.wav")
    ev = engine.BASE / SEEDS["evaluated"]
    wav(ev / "isolated.wav")
    wav(ev / "original.wav")
    metrics = {"hz": 180.0, "rate": 2.4, "seconds": 5.0, "pauses": 2, "db": -20.0, "pitch_change": 3.0}
    takes = []
    for i, similarity in enumerate((0.52, 0.47, 0.31)):
        wav(ev / f"take-{i}.wav")
        takes.append({"file": f"take-{i}.wav", "similarity": similarity, "errors": i,
                      "heard": "Xin chào, đây là câu thử.", "metrics": {**metrics, "pitch_change": 2.0 + i}})
    engine.save(ev / "result.json", {
        "text": "Xin chào, đây là câu thử.", "prompt": "Mẫu giọng ví dụ.", "original_asr": "Đoạn gốc của video.",
        "original": metrics, "reference_similarity": 0.66, "takes": takes,
    })
    engine.save(ev / "input.json", {"id": SEEDS["evaluated"], "offsets": [0, 5, 6, 5],
                                    "text": "Xin chào, đây là câu thử.", "prompt": "Mẫu giọng ví dụ."})
    print(json.dumps({"seeded": SEEDS}, ensure_ascii=False))


if __name__ == "__main__":
    main()
