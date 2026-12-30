"""Typed shapes for Studio Việt (local video), the script editor and LoomLoom script runs."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, SecretStr

from app.studio.contracts import MediaRef

# --- Studio Việt -----------------------------------------------------------------------

WriterId = Literal["ollama", "openai", "codex"]
StyleId = Literal["standard", "review"]
ClipMode = Literal["auto", "ordered"]
RunState = Literal["queued", "running", "done", "failed", "cancelled", "interrupted", "unknown"]


class Readiness(BaseModel):
    ready: bool
    reason: str = Field("", description="Why it is not ready, in plain Vietnamese; empty when ready")
    hint: str = Field("", description="What the person can do about it")


class WriterOption(Readiness):
    id: WriterId
    label: str
    consent_text: str | None = Field(None, description="Shown next to the consent box; None when no consent is needed")
    needs: list[str] = Field([], description="Fields to fill in before this writer can run")


class StyleOption(BaseModel):
    id: StyleId
    label: str
    help: str


class SecondsRange(BaseModel):
    min: int
    max: int
    step: int
    default: int
    per_line: int = Field(5, description="One line of the script per this many seconds")


class LocalOptions(BaseModel):
    sample_url: str | None = None
    engine: Readiness
    writers: list[WriterOption]
    hermes: Readiness
    styles: list[StyleOption]
    seconds: SecondsRange
    music: dict[str, int] = Field(description="min, max, default of the background music percentage")
    captions: bool = True
    dissolve: bool = True
    clip_modes: list[ClipMode]
    line_limit: int = Field(320, description="Characters per script line")
    topic_limit: int = 200


class Suggestion(BaseModel):
    topic: str
    clip_count: int


class SuggestionsOut(BaseModel):
    items: list[Suggestion]
    message: str | None = Field(None, description="Set when the B-roll catalogue could not be read")


class Consents(BaseModel):
    api: bool = Field(False, description="Send the content to the API address and accept its fees")
    codex: bool = Field(False, description="Use the Codex CLI account for this run")


LOCAL_TOPIC_MAX = 200


class LocalDraft(BaseModel):
    """Everything the page sends. Secrets are only here for one request and are never stored."""

    topic: str = Field("", max_length=LOCAL_TOPIC_MAX)
    voice: str = Field(..., min_length=1, max_length=120, pattern=r"^[^\x00-\x1f]+$")
    seconds: int = Field(20, ge=10, le=60)
    style: StyleId = "standard"
    writer: WriterId = "ollama"
    hermes: bool = False
    fresh: bool = False
    script: str | None = Field(None, description="Own script, one line per scene. None = the writer writes it")
    clip_mode: ClipMode = "auto"
    clips: list[str] = Field([], description="B-roll keys in play order, only for clip_mode=ordered")
    music: int = Field(21, ge=0, le=40)
    captions: bool = True
    dissolve: bool = True
    base_url: str = Field("", max_length=300)
    model: str = Field("", max_length=120)
    consents: Consents = Consents()


class StartIn(LocalDraft):
    api_key: SecretStr | None = Field(None, description="Writer key, sent once; kept only in the child's environment")
    idempotency_key: str = Field(..., min_length=8, max_length=80, pattern=r"^[A-Za-z0-9._:-]+$")


class LineProblem(BaseModel):
    number: int
    chars: int
    ok: bool
    problem: str = ""


class CheckIn(BaseModel):
    script: str | None = None
    seconds: int = Field(20, ge=10, le=60)
    clips: list[str] = []
    clip_mode: ClipMode = "auto"


class CheckOut(BaseModel):
    ok: bool
    expected_lines: int
    lines: list[LineProblem]
    problems: list[str] = Field([], description="Problems about the line count or the B-roll clips")
    clips_checked_against_library: bool = False


class RunStart(BaseModel):
    run_id: str
    state: RunState
    topic: str
    voice: str
    seconds: int
    report_url: str
    replayed: bool = Field(False, description="True when this idempotency key had already started the run")


class TimingRow(BaseModel):
    key: str
    label: str
    seconds: float


class Timings(BaseModel):
    total: float
    rows: list[TimingRow]
    phone_seconds: float = 0.0


class LogicEdit(BaseModel):
    id: str | int | None = None
    reason: str = ""
    before: str = ""
    after: str | None = None


class PhoneFlag(BaseModel):
    expected: str = ""
    ms: float = 0.0
    component: str = ""
    contrast: str = ""


class PhoneEvidence(BaseModel):
    part: str = Field("", description="Gốc, Sau căn thời lượng or Bản ghép")
    checked: int | None = None
    flags: list[PhoneFlag] = []


class JoinMeasure(BaseModel):
    semitones: float | None = None
    db: float | None = None
    rate: float | None = None
    flags: list[str] = []


class Pause(BaseModel):
    start: float
    end: float


class Rhythm(BaseModel):
    score: float
    rate: float
    misplaced: list[Pause] = []


class Difference(BaseModel):
    expected: str | None = None
    heard: str | None = None


class ComparisonRow(BaseModel):
    number: int
    relisten: bool = Field(description="True when the line needs listening again (the 'Cần nghe lại' status)")
    similarity: float | None = None
    rewritten: bool = False
    original: str | None = None
    expected: str = ""
    model: str = ""
    heard: str = ""
    secondary_heard: str | None = None
    differences: list[Difference] = []
    acoustic: list[str] = []
    retried: bool = False
    selected_take: int | None = None
    take_count: int | None = None
    join: JoinMeasure | None = None
    rhythm: Rhythm | None = None
    phones: list[PhoneEvidence] = Field([], description="One entry per part checked: Gốc, Sau căn thời lượng, Bản ghép")
    errors: list[str] = []
    timed_heard: str | None = None
    mix_heard: str | None = None
    mix_acoustic: list[str] = []
    words: int | None = None
    continuous: bool = False


class JoinSummary(BaseModel):
    continuous: int
    total: int
    relisten: int


class Comparison(BaseModel):
    unit: Literal["sentence", "phrase"]
    exact: int
    total: int
    mixed: bool = Field(description="True when Whisper checked the MP4 itself, not only the voice")
    logic_edits: list[LogicEdit] | None = None
    review_words: int | None = None
    joins: JoinSummary | None = None
    rows: list[ComparisonRow]


class RunReport(BaseModel):
    run_id: str
    state: RunState
    step: str = Field("", description="Last stage key the engine printed; empty before the first")
    stage_label: str = ""
    progress: float | None = Field(None, ge=0, le=1, description="Always null: the engine measures no percentage")
    elapsed: float | None = None
    topic: str = ""
    voice: str = ""
    seconds: int | None = None
    review: bool = False
    timings: Timings | None = None
    comparison: Comparison | None = None
    hermes_brief: str | None = None
    hermes_metrics: dict[str, int] | None = None
    video: MediaRef | None = Field(None, description="The finished MP4, when it exists")
    warnings: list[str] = Field([], description="Lines the engine flagged 'Cần nghe lại'")
    error_tail: str | None = Field(None, description="Last 1600 characters of the log, redacted, when it failed")


# --- Script editor ---------------------------------------------------------------------

TargetEngine = Literal["local", "classic", "sitcom", "creative"]


class ScriptLine(BaseModel):
    id: str = Field("", max_length=40)
    speaker: str | None = Field(None, max_length=40)
    text: str = Field("", max_length=2000)
    voice: str | None = Field(None, max_length=120)
    note: str | None = Field(None, max_length=300, description="Visual note for the scene")
    seconds: float | None = Field(None, ge=0.5, le=600)


class ScriptBody(BaseModel):
    title: str = Field("", max_length=120)
    topic: str = Field("", max_length=200)
    lines: list[ScriptLine] = Field([], max_length=400)
    target_engine: TargetEngine = "local"


class ScriptSaveIn(ScriptBody):
    base_revision: int | None = Field(None, ge=1, description="Revision you edited; required when updating")


class ScriptRecord(ScriptBody):
    id: str
    revision: int
    created_at: float
    updated_at: float
    reading_seconds: float


class ScriptSummary(BaseModel):
    id: str
    title: str
    topic: str
    target_engine: TargetEngine
    line_count: int
    word_count: int
    reading_seconds: float
    revision: int
    updated_at: float


class ScriptPage(BaseModel):
    items: list[ScriptSummary]
    total: int


class TrashItem(BaseModel):
    trash_id: str
    script_id: str
    title: str
    topic: str
    line_count: int
    deleted_at: float


class TrashPage(BaseModel):
    items: list[TrashItem]
    total: int


class ImportIn(BaseModel):
    text: str = Field("", max_length=200_000)
    title: str = Field("", max_length=120)
    topic: str = Field("", max_length=200)
    target_engine: TargetEngine = "local"


class ScriptStats(BaseModel):
    word_count: int
    line_count: int
    reading_seconds: float


class ScriptOptions(BaseModel):
    writer: Readiness
    backend: Literal["local", "loomloom"]
    languages: list[str]
    paragraphs: dict[str, int]
    prompt_limit: int
    system_prompt_limit: int
    default_system_prompt: str
    keyword_amount: dict[str, int]


class GenerateIn(BaseModel):
    idempotency_key: str | None = Field(None, min_length=8, max_length=80, pattern=r"^[A-Za-z0-9._:-]+$")
    subject: str = Field(..., min_length=1, max_length=500)
    language: str = Field("", max_length=16, pattern=r"^[A-Za-z-]*$")
    paragraphs: int = Field(1, ge=1, le=10)
    style_prompt: str = Field("", max_length=2000)
    system_prompt: str = Field("", max_length=8000)
    match_keywords_to_script: bool = False


class GenerateOut(BaseModel):
    script: str
    keywords: list[str]
    warnings: list[str] = []


# --- LoomLoom script batch -------------------------------------------------------------

class LoomQuoteIn(BaseModel):
    subject: str = Field(..., min_length=1, max_length=500)
    language: str = Field("", max_length=16, pattern=r"^[A-Za-z-]*$")
    candidate_count: int = Field(1, ge=1, le=10)
    duration_seconds: int = Field(60, ge=10, le=600)
    style: str = Field("", max_length=2000)


class LoomQuoteOut(BaseModel):
    quote_token: str
    task_count: int
    currency: str
    amount_text: str
    expires_at: float
    input_matches_quote: bool = True


class LoomRunIn(BaseModel):
    quote_token: str = Field(..., min_length=8, max_length=80)
    confirm: Literal[True] = Field(description="The person accepted the charge shown in the quote")


class LoomCandidate(BaseModel):
    row_index: int
    script: str
    video_terms: list[str]


class LoomCandidateError(BaseModel):
    row_index: int
    message: str


class LoomRunOut(BaseModel):
    run_id: str
    status: Literal["running", "completed", "failed", "cancelled", "paused", "account_changed"]
    total_tasks: int | None = None
    completed_tasks: int | None = None
    error: str = ""
    retry_after: float | None = None
    poll_failures: int = 0
    candidates: list[LoomCandidate] = []
    candidate_errors: list[LoomCandidateError] = []


class GenerateProblem(BaseModel):
    code: str
    message: str
    hint: str = ""


class GenerateRun(BaseModel):
    """A script write runs as a background job: it survives a reload and can be cancelled."""

    job_id: str
    state: Literal["queued", "running", "done", "failed", "cancelled", "interrupted"]
    result: GenerateOut | None = None
    problem: GenerateProblem | None = Field(None, description="What went wrong, in Vietnamese")
