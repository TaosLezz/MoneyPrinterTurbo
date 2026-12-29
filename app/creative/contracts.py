"""Versioned JSON contract between the creative stages, renderers and the UI.

Every stage reads and writes these models only. Unknown fields are rejected so
a producer and a consumer cannot silently disagree. Add optional fields for a
compatible change; bump the major version for anything else.
"""

from __future__ import annotations

import hashlib
import json
from enum import Enum
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

CONTRACT_VERSION = "1.0"

Identifier = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9_-]{0,63}$")]
Text = Annotated[str, Field(min_length=1, max_length=4000)]
Seconds = Annotated[float, Field(ge=0, le=3600)]
Share = Annotated[float, Field(ge=0, le=1)]
Hex = Annotated[str, Field(pattern=r"^#[0-9a-fA-F]{6}$")]
Dollars = Annotated[float, Field(ge=0, le=10000)]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Format(str, Enum):
    science_explainer = "science_explainer"
    what_if = "what_if"
    size_comparison = "size_comparison"
    cinematic_journey = "cinematic_journey"
    animated_story = "animated_story"
    animal_story = "animal_story"
    stick_figure = "stick_figure"
    physics_simulation = "physics_simulation"
    satisfying_loop = "satisfying_loop"
    infographic = "infographic"
    animated_map = "animated_map"
    history = "history"
    silent_comedy = "silent_comedy"
    mechanical = "mechanical"


class Structure(str, Enum):
    curiosity_gap = "curiosity_gap"
    setup_payoff = "setup_payoff"
    escalation = "escalation"
    mystery_reveal = "mystery_reveal"
    countdown = "countdown"
    problem_solution = "problem_solution"
    emotional_reversal = "emotional_reversal"
    unexpected_ending = "unexpected_ending"
    visual_storytelling = "visual_storytelling"
    perfect_loop = "perfect_loop"
    silent = "silent"


class Method(str, Enum):
    """How the pictures are made. Paid methods need allow_paid_api and a budget."""

    blender = "blender"
    motion2d = "motion2d"
    ai_video = "ai_video"


class CreativeRequest(Model):
    contract_version: Literal["1.0"] = CONTRACT_VERSION
    topic: Annotated[str, Field(min_length=1, max_length=300)]
    count: Annotated[int, Field(ge=1, le=50)] = 5
    language: Literal["vi", "en"] = "vi"
    duration: Annotated[float, Field(ge=10, le=180)] = 30
    aspect_ratio: Literal["9:16", "16:9", "1:1"] = "9:16"
    style: Annotated[str, Field(max_length=200)] = "auto"
    quality: Literal["preview", "high"] = "high"
    allow_live_action: bool = False
    allow_paid_api: bool = False
    # Writing stops before the estimated cost passes this. 0 sets no limit.
    budget_usd: Dollars = 0
    # Dollars per million tokens (read, written) by "provider/model", from the
    # provider's own page. The app has no price list, so a budget needs them.
    prices: dict[Annotated[str, Field(min_length=1, max_length=200)], tuple[Dollars, Dollars]] = {}
    seed: Annotated[int, Field(ge=0, le=2**31 - 1)] = 1
    # Narration voice chosen by the person (a character's lock). Empty: the default voice of the language.
    voice: Annotated[str, Field(max_length=200)] = ""

    @model_validator(mode="after")
    def paid_needs_budget(self):
        if self.budget_usd and not self.allow_paid_api:
            raise ValueError("budget_usd requires allow_paid_api")
        return self

    def key(self, length: int) -> str:
        """Names the work itself: the same request with a higher budget goes on with it."""
        exclude = {"allow_paid_api", "budget_usd", "prices"}
        if not self.voice:  # no lock: the name stays the one it had before the field existed
            exclude.add("voice")
        wanted = self.model_dump_json(exclude=exclude)
        return hashlib.sha256(wanted.encode()).hexdigest()[:length]


class Source(Model):
    title: Text
    url: Annotated[str, Field(pattern=r"^https?://\S+$", max_length=1000)]
    accessed: Annotated[str, Field(pattern=r"^\d{4}-\d{2}-\d{2}$")]
    quote: Annotated[str, Field(max_length=600)] = ""


class Fact(Model):
    """A claim the script may state. Fiction is labelled, never sourced."""

    id: Identifier
    claim: Text
    kind: Literal["fact", "estimate", "fiction"]
    surprising: bool = False
    sources: list[Source] = []
    check: Annotated[str, Field(max_length=1000)] = ""

    @model_validator(mode="after")
    def facts_have_evidence(self):
        if self.kind != "fiction" and not (self.sources or self.check):
            raise ValueError(f"{self.id}: a {self.kind} needs a source or a check")
        return self


class Research(Model):
    topic: Text
    angles: list[Text]
    facts: list[Fact]


class Idea(Model):
    id: Identifier
    title: Text
    hook: Text
    audience: Text
    format: Format
    emotional_goal: Text
    visual_concept: Text
    narrative_concept: Text
    duration: Annotated[float, Field(ge=5, le=180)]
    method: Method
    estimated_cost_usd: Annotated[float, Field(ge=0)] = 0
    difficulty: Annotated[int, Field(ge=1, le=5)]
    fact_ids: list[Identifier] = []
    score: Annotated[float, Field(ge=0, le=100)] | None = None


class Beat(Model):
    id: Identifier
    purpose: Literal["hook", "setup", "build", "turn", "reveal", "payoff", "loop"]
    narration: Annotated[str, Field(max_length=600)] = ""
    visual_intent: Text
    fact_ids: list[Identifier] = []


class Script(Model):
    idea_id: Identifier
    language: Literal["vi", "en"]
    title: Text
    structure: Structure
    hooks: Annotated[list[Text], Field(min_length=3)]
    selected_hook: Annotated[int, Field(ge=0)] = 0
    beats: Annotated[list[Beat], Field(min_length=1)]

    @model_validator(mode="after")
    def hook_exists(self):
        if self.selected_hook >= len(self.hooks):
            raise ValueError("selected_hook is out of range")
        ids = [b.id for b in self.beats]
        if len(ids) != len(set(ids)):
            raise ValueError("Beat ids must be unique")
        return self


class Issue(Model):
    where: Text
    problem: Text
    fix: Text
    severity: Literal["blocker", "major", "minor"]


class ScriptReview(Model):
    scores: dict[
        Literal[
            "engagement", "logic", "originality", "accuracy", "pacing",
            "visualisable", "duration_fit", "natural_speech", "pronunciation",
            "economy",
        ],
        Annotated[float, Field(ge=0, le=10)],
    ]
    issues: list[Issue] = []
    accept: bool


class Character(Model):
    """Everything that must stay the same whenever the character appears."""

    id: Identifier
    name: Text
    role: Text
    appearance: Text
    proportions: Text
    face: Text
    costume: Text = "none"
    accessories: list[Text] = []
    palette: Annotated[list[Hex], Field(min_length=1, max_length=8)]
    style: Text
    personality: Text
    expressions: dict[Identifier, Text] = {}
    poses: dict[Identifier, Text] = {}
    locomotion: Text
    kit_params: dict[str, Any] = {}


class Camera(Model):
    size: Literal[
        "establishing", "wide", "medium", "close_up", "extreme_close_up"
    ]
    angle: Literal["eye", "low", "high", "overhead", "dutch"] = "eye"
    move: Literal[
        "static", "dolly_in", "dolly_out", "track", "orbit", "crane", "parallax",
        "follow", "rack_focus",
    ] = "static"
    lens_mm: Annotated[float, Field(ge=8, le=300)] = 35
    reason: Text


class Cue(Model):
    """A sound at a moment inside the shot, in seconds from the shot start."""

    at: Seconds
    sound: Identifier
    gain_db: Annotated[float, Field(ge=-60, le=12)] = 0
    duration: Seconds | None = None


class Hud(Model):
    """An on-screen readout or label drawn over the picture, never baked in."""

    # milestone: a line that sweeps up past the viewer, for a depth or height left behind.
    kind: Literal["counter", "label", "title", "milestone"]
    text: Annotated[str, Field(max_length=120)] = ""
    start: Seconds = 0
    end: Seconds | None = None
    # counter: value keyframes as [seconds from shot start, value].
    values: list[tuple[float, float]] = []
    unit: Annotated[str, Field(max_length=12)] = ""
    # milestone: a drawing that rises with the line; the text then keeps to the left half.
    icon: Literal["", "ship", "mountain"] = ""
    # Screen position of the anchor, 0-1 from the top left.
    x: Annotated[float, Field(ge=0, le=1)] = 0.5
    y: Annotated[float, Field(ge=0, le=1)] = 0.2
    # label: the anchor on a moving picture, as [seconds from shot start, x, y].
    path: Annotated[list[tuple[Seconds, Share, Share]], Field(max_length=60)] = []

    @model_validator(mode="after")
    def path_runs_forward(self):
        times = [k[0] for k in self.path]
        if self.path and (self.kind != "label" or times != sorted(set(times))):
            raise ValueError("path: only a label can follow a point, and its times must increase")
        return self


class Shot(Model):
    id: Identifier
    start: Seconds = 0
    duration: Annotated[float, Field(gt=0, le=120)]
    purpose: Text
    visual: Text
    subject: Text
    environment: Text
    composition: Text
    character_ids: list[Identifier] = []
    pose: str = ""
    action: Text
    camera: Camera
    lighting: Text
    color: Text
    foreground: str = ""
    background: str = ""
    transition: Literal["cut", "match", "dissolve", "none"] = "cut"
    narration: Annotated[str, Field(max_length=600)] = ""
    # Height of the captions, 0-1 from the top, where the usual place would cover the subject.
    caption_y: Annotated[float, Field(ge=0.25, le=0.9)] | None = None
    music_cue: str = ""
    sounds: list[Cue] = []
    hud: list[Hud] = []
    method: Method
    kit: Identifier
    params: dict[str, Any] = {}
    continuity: list[Text] = []
    fact_ids: list[Identifier] = []


class Storyboard(Model):
    contract_version: Literal["1.0"] = CONTRACT_VERSION
    id: Identifier
    title: Text
    language: Literal["vi", "en"]
    format: Format
    width: Literal[720, 1080, 1280, 1920] = 1080
    height: Literal[720, 1080, 1280, 1920] = 1920
    fps: Literal[24, 30] = 30
    seed: Annotated[int, Field(ge=0, le=2**31 - 1)] = 1
    voice: str = ""
    music: Identifier | None = None
    loop: bool = False
    characters: list[Character] = []
    facts: list[Fact] = []
    credits: list[Text] = []
    shots: Annotated[list[Shot], Field(min_length=1)]

    @model_validator(mode="after")
    def references_resolve(self):
        ids = [s.id for s in self.shots]
        if len(ids) != len(set(ids)):
            raise ValueError("Shot ids must be unique")
        characters = {c.id for c in self.characters}
        facts = {f.id for f in self.facts}
        for shot in self.shots:
            if missing := set(shot.character_ids) - characters:
                raise ValueError(f"{shot.id}: unknown characters {sorted(missing)}")
            if missing := set(shot.fact_ids) - facts:
                raise ValueError(f"{shot.id}: unknown facts {sorted(missing)}")
        return self

    def frames(self) -> list[tuple[int, int]]:
        """Half-open frame ranges. Cumulative rounding keeps shots contiguous."""
        edges = [0]
        total = 0.0
        for shot in self.shots:
            total += shot.duration
            edges.append(max(edges[-1] + 1, round(total * self.fps)))
        return list(zip(edges, edges[1:]))

    def timed(self) -> Storyboard:
        """The same storyboard with every start derived from the durations."""
        data = self.model_dump()
        for shot, (first, _) in zip(data["shots"], self.frames()):
            shot["start"] = first / self.fps
        return Storyboard.model_validate(data)


class Finding(Model):
    """One observed defect. A time range and evidence are mandatory."""

    check: Identifier
    severity: Literal["blocker", "major", "minor", "info"]
    start: Seconds
    end: Seconds
    evidence: Text
    fix: str = ""


RUBRIC: dict[str, int] = {
    "hook": 10,
    "script_logic": 15,
    "image": 15,
    "motion": 20,
    "camera_composition": 10,
    "audio": 10,
    "pacing": 10,
    "originality": 5,
    "ending_rewatch": 5,
}


class Score(Model):
    points: Annotated[float, Field(ge=0, le=20)]
    evidence: Text


class QualityReport(Model):
    """Technical success alone never passes: a reviewer and frames are required."""

    contract_version: Literal["1.0"] = CONTRACT_VERSION
    video: Text
    sha256: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
    metrics: dict[str, Any] = {}
    findings: list[Finding] = []
    scores: dict[str, Score] = {}
    reviewer: str = ""
    frames_viewed: Annotated[int, Field(ge=0)] = 0

    @model_validator(mode="after")
    def scores_fit_rubric(self):
        for name, score in self.scores.items():
            if name not in RUBRIC:
                raise ValueError(f"Unknown rubric item {name}")
            if score.points > RUBRIC[name]:
                raise ValueError(f"{name} is worth at most {RUBRIC[name]}")
        return self

    @property
    def total(self) -> float | None:
        if self.scores.keys() != RUBRIC.keys():
            return None
        return round(sum(s.points for s in self.scores.values()), 1)

    @property
    def passed(self) -> bool:
        return bool(
            self.total is not None
            and self.total >= 85
            and self.reviewer
            and self.frames_viewed >= 12
            and not any(f.severity == "blocker" for f in self.findings)
        )


class Cost(Model):
    stage: Identifier
    provider: Text
    usd: Annotated[float, Field(ge=0)]
    estimated: bool


class VideoResult(Model):
    idea: Idea | None = None
    script: Script | None = None
    storyboard: Storyboard
    video: str | None = None
    quality: QualityReport | None = None
    assets: list[str] = []
    error: str = ""


class CreativeResult(Model):
    contract_version: Literal["1.0"] = CONTRACT_VERSION
    request: CreativeRequest
    ideas: list[Idea] = []
    videos: list[VideoResult] = []
    costs: list[Cost] = []

    @property
    def cost_usd(self) -> float:
        return round(sum(c.usd for c in self.costs if not c.estimated), 4)


def load(model: type[Model], path: str | Path) -> Any:
    return model.model_validate_json(Path(path).read_text("utf-8"))


def schemas() -> dict[str, dict]:
    """JSON Schema for every document that crosses a process or repo boundary."""
    return {
        m.__name__: m.model_json_schema()
        for m in (
            CreativeRequest, Research, Idea, Script, ScriptReview, Character,
            Storyboard, QualityReport, CreativeResult,
        )
    }


if __name__ == "__main__":
    print(json.dumps(schemas(), ensure_ascii=False, indent=2, sort_keys=True))
