"""The analysis report as people read it: numbers from the engine, sentences in Vietnamese.

Pure functions over the ``report`` dict that ``vn.reference.analyze`` returns. Nothing here
decodes video or imports Streamlit or FastAPI. Every number is measured by the engine or is
computed from its shot list; nothing is guessed. Speech is not measured by this engine.
"""

from __future__ import annotations

from statistics import median
from typing import Any, Literal

from pydantic import BaseModel, Field

LIMIT_MB = 150
MAX_SECONDS = 120
MAX_SIDE = 4096  # 4K, the longest side of the frame
CHECK_KIND = {
    "Ít chuyển động": "motion",
    "Rất tối": "dark",
    "Cảnh ngắn": "short",
}
CHECK_TEXT = {
    "motion": "Ít chuyển động. Nên xem lại bằng mắt.",
    "dark": "Hình rất tối. Kiểm tra độ sáng của cảnh.",
    "short": "Cảnh ngắn hơn 0,75 giây. Có thể quá nhanh để người xem kịp đọc.",
}


class AnalysisPause(BaseModel):
    start: float
    end: float


class AnalysisAudio(BaseModel):
    present: bool
    peak_dbfs: float | None = None
    rms_dbfs: float | None = None
    pauses: list[AnalysisPause] = []
    bpm_est: int | None = Field(None, description="Estimated tempo, only when the beat is clear")


class AnalysisRhythm(BaseModel):
    shot_count: int
    average_seconds: float
    median_seconds: float
    shortest_seconds: float
    longest_seconds: float
    cuts_per_minute: float


class AnalysisFinding(BaseModel):
    shot_id: int
    at: float = Field(description="Second in the video to jump to")
    kind: Literal["motion", "dark", "short"]
    text: str


class AnalysisShot(BaseModel):
    id: int
    start: float
    end: float
    duration: float
    checks: list[str]
    narration: str | None = None


class AnalysisReport(BaseModel):
    duration: float
    width: int
    height: int
    source: Literal["studio", "estimate"]
    source_label: str
    shots: list[AnalysisShot]
    rhythm: AnalysisRhythm
    audio: AnalysisAudio
    findings: list[AnalysisFinding]
    has_narration: bool


def source_label(source: str) -> str:
    return "Mốc dựng đã xác minh" if source == "studio" else "Mốc ước lượng từ hình ảnh"


def rhythm_of(shots: list[dict[str, Any]], duration: float) -> AnalysisRhythm:
    lengths = [float(s["duration"]) for s in shots] or [0.0]
    cuts = max(0, len(shots) - 1)
    return AnalysisRhythm(
        shot_count=len(shots),
        average_seconds=round(sum(lengths) / len(lengths), 2),
        median_seconds=round(float(median(lengths)), 2),
        shortest_seconds=round(min(lengths), 2),
        longest_seconds=round(max(lengths), 2),
        cuts_per_minute=round(cuts * 60 / duration, 1) if duration > 0 else 0.0,
    )


def findings_of(shots: list[dict[str, Any]]) -> list[AnalysisFinding]:
    found = []
    for shot in shots:
        for check in shot.get("checks", []):
            kind = CHECK_KIND.get(check)
            if kind:
                found.append(AnalysisFinding(shot_id=int(shot["id"]), at=float(shot["start"]), kind=kind,
                                     text=f"Cảnh {int(shot['id']):02}: {CHECK_TEXT[kind]}"))
    return found


def build(payload: dict[str, Any]) -> AnalysisReport:
    """``payload`` is what the analysis run wrote: ``{label, report, narration}``."""
    raw = payload["report"]
    narration = list(payload.get("narration") or [])
    shots = raw["shots"]
    has_narration = len(narration) == len(shots) and any(narration)
    rows = [
        AnalysisShot(id=int(s["id"]), start=float(s["start"]), end=float(s["end"]),
                duration=float(s["duration"]), checks=[str(c) for c in s.get("checks", [])],
                narration=(narration[i] or None) if has_narration else None)
        for i, s in enumerate(shots)
    ]
    audio = raw["audio"]
    return AnalysisReport(
        duration=float(raw["duration"]), width=int(raw["width"]), height=int(raw["height"]),
        source=raw["source"], source_label=source_label(raw["source"]),
        shots=rows, rhythm=rhythm_of(shots, float(raw["duration"])),
        audio=AnalysisAudio(
            present=bool(audio.get("present")),
            peak_dbfs=audio.get("peak_dbfs"), rms_dbfs=audio.get("rms_dbfs"),
            pauses=[AnalysisPause(start=float(a), end=float(b)) for a, b in audio.get("pauses", [])],
            bpm_est=audio.get("bpm_est"),
        ),
        findings=findings_of(shots),
        has_narration=has_narration,
    )
