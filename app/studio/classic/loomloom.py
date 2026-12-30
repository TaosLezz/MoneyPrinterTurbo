"""LoomLoom video source for the Studio: models with price facts, quote, confirmed paid run, candidates, choice.

The same calls and the same paid confirmation as the old page (``webui/features/generation/loomloom_video.py``):

1. options: the live model list of the fixed video profile (a read, nothing is charged);
2. quote: ``:quote`` for the exact batch (nothing is charged). Kept in memory for 30 minutes, used by one start;
3. start: needs the quote's consent signature and ``confirm=true``. ``:execute`` runs once per quote with a stable
   ``clientRequestId``. The run is a durable background run of engine ``loomloom-video`` (a project when it
   finishes);
4. the worker (``python -m app.studio.classic.loomloom --worker <idempotency key>``) reads its request from stdin,
   executes or waits for the remote run, downloads the MP4 files into the run folder and writes ``result.json``.

No secret is written into a run folder: the key reaches the worker through ``secret_env`` only. The remote run id
is kept in ``remote.json``; a resume after a restart waits for that remote run and never executes (charges) again.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import sys
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.config import config
from app.services import loomloom
from app.studio import background as runner
from app.studio.classic import consent_record
from app.studio.errors import StudioError, not_found
from app.studio.media import ref as media_ref
from app.studio.redact import redact
from webui.features.loomloom import loomloom_account_signature

ENGINE = "loomloom-video"
QUOTE_SECONDS = 30 * 60
MODELS_SECONDS = 10 * 60
MAX_SCENES = loomloom.MAX_VIDEO_SCENES
SECRET_ENV = "MPT_LOOMLOOM_RUN_KEY"  # the key reaches the worker through its environment only
STAGES = (("submit", "Gửi yêu cầu tới LoomLoom"), ("wait", "LoomLoom đang dựng clip"), ("download", "Tải clip về máy"))
STAGE_LINE = re.compile(r"^\[loomloom\] stage=(\w+)$")
PROGRESS_LINE = re.compile(r"LoomLoom run progress:.*finished=(\d+)/(\d+)")
RUN_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,159}$")
MAX_RUNS = 30

# Reference prices from the old page. LoomLoom's capability list has no prices; an unknown model shows none.
MODEL_PRICES: tuple[tuple[tuple[str, ...], str, str], ...] = (
    (("veo31fast", "googleveo31fastpreview"), "￥0.700/秒", "￥0.700/秒"),
    (
        (
            "通义万相22图生视频fastlora",
            "通义万相22文生视频fastlora",
            "tongyiwanxiang22i2vfastlora",
            "tongyiwanxiang22t2vfastlora",
            "wanx22i2vfastlora",
            "wanx22t2vfastlora",
        ),
        "￥0.350–0.770/条",
        "￥0.350/条（480P）；￥0.770/条（720P）",
    ),
    (("即梦30文生视频720p", "jimeng30t2v720p"), "￥0.230/秒", "￥0.230/秒"),
    (("即梦30pro视频", "jimeng30pro视频", "jimeng30provideo"), "￥1.000/秒", "￥1.000/秒"),
    (("veo3", "googleveo3"), "￥1.400/秒", "￥1.400/秒"),
    (("veo31", "googleveo31"), "￥1.400/秒", "￥1.400/秒"),
    (
        ("klingv2", "可灵v2"),
        "￥10.00–20.00/条",
        "￥10.00/条（5 秒）；￥20.00/条（10 秒）",
    ),
    (
        ("klingv21master", "可灵v21master"),
        "￥10.00–20.00/条",
        "￥10.00/条（5 秒）；￥20.00/条（10 秒）",
    ),
    (
        ("viduq3pro",),
        "￥0.440–1.000/秒",
        "￥0.440/秒（540P）；￥0.940/秒（720P）；￥1.000/秒（1080P）",
    ),
)


class _Shared:
    lock = threading.Lock()
    quotes: dict[str, dict[str, Any]] = {}
    started: dict[str, str] = {}  # quote token -> run folder name: a double submit joins that run
    models: dict[str, tuple[float, Any]] = {}  # account signature -> (loaded at, capability)


# --- helpers -------------------------------------------------------------------------------------

def _norm(value: str) -> str:
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "", str(value or "").lower())


def model_price(model_id: str, display_name: str) -> tuple[str, str]:
    """(short price for the list, reference price of the chosen model); ('', '') when the model is unknown."""
    names = {_norm(model_id), _norm(display_name)}
    for aliases, short, detail in MODEL_PRICES:
        if names & set(aliases):
            return short, detail
    return "", ""


def scene_prompts(terms: list[str] | str | None, subject: str, count: int) -> tuple[str, ...]:
    """Scene focus per clip from the keywords (cycled), the same rule as the old page."""
    if isinstance(terms, str):
        items = [t.strip() for t in re.split(r"[,，\n]", terms) if t.strip()]
    else:
        items = [str(t or "").strip() for t in (terms or []) if str(t or "").strip()]
    fallback = str(subject or "").strip()
    if not items and fallback:
        items = [fallback]
    if not items:
        return ()
    return tuple(
        items[i % len(items)] if i < len(items)
        else f"{items[i % len(items)]}; alternative camera angle {i + 1}"
        for i in range(int(count))
    )


def coverage(narration_seconds: float | None, clip_seconds: float, count: int) -> dict[str, Any] | None:
    """How many clips the narration needs and what is still missing (the old page's coverage line)."""
    if not narration_seconds or narration_seconds <= 0 or clip_seconds <= 0:
        return None
    needed = min(max(math.ceil(float(narration_seconds) / float(clip_seconds)), 1), MAX_SCENES)
    covered = count * float(clip_seconds)
    return {
        "narration_seconds": round(float(narration_seconds), 1),
        "needed": needed,
        "covered_seconds": round(covered, 1),
        "shortfall_seconds": round(max(float(narration_seconds) - covered, 0.0), 1),
    }


def _values() -> dict[str, Any]:
    return config.snapshot_config_with_pending(config.app)


def _key() -> str:
    return loomloom.resolve_api_token(_values())


def _digest() -> str:
    return loomloom_account_signature(_key(), values=_values())


def _settings() -> loomloom.LoomLoomSettings:
    try:
        return loomloom.video_settings_from_mapping(_values())
    except loomloom.LoomLoomConfigurationError as exc:
        raise StudioError(424, "loomloom_not_configured", "LoomLoom chưa được cấu hình đủ.",
                          "Mở Cài đặt › Kịch bản và nhập khóa API.") from exc


def _map(exc: Exception) -> StudioError:
    if isinstance(exc, ValueError):
        return StudioError(422, "invalid_request", redact(str(exc)), "Kiểm tra lại các ô nhập.")
    return StudioError(502, "loomloom_error", "Không gọi được LoomLoom. Thử lại sau.",
                       redact(str(exc))[:200])


def _signature(rows: list[dict[str, str]], listing_version_id: str, digest: str) -> str:
    payload = json.dumps({"rows": rows, "listing": listing_version_id, "account": digest},
                         ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256((consent_record.salt().hex() + payload).encode("utf-8")).hexdigest()


def _atomic_json(path: Path, data: Any) -> None:
    temp = path.with_name(f"{path.name}.{uuid.uuid4().hex[:8]}.tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(temp, path)


def _read_json(path: Path) -> dict[str, Any] | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


# --- API models ----------------------------------------------------------------------------------

class LoomVideoModelOut(BaseModel):
    id: str
    name: str
    price_short: str = ""
    price_detail: str = ""


class LoomVideoOptionsOut(BaseModel):
    state: Literal["ready", "no_key", "error"]
    message: str = ""
    hint: str = ""
    models: list[LoomVideoModelOut] = Field(default_factory=list)
    default_model: str = ""
    aspect_ratios: list[str] = Field(default_factory=list)
    max_scenes: int = MAX_SCENES
    loaded_at: float | None = None


class LoomVideoQuoteIn(BaseModel):
    subject: str = Field(min_length=1, max_length=400)
    terms: list[str] = Field(default_factory=list, max_length=40)
    scenes: int = Field(default=1, ge=1, le=MAX_SCENES)
    model: str = Field(min_length=1, max_length=200)
    aspect: Literal["9:16", "16:9"] = "9:16"
    clip_seconds: float = Field(default=5.0, gt=0, le=60)
    narration_seconds: float | None = Field(default=None, ge=0, le=3600)


class LoomVideoConsentOut(BaseModel):
    signature: str
    text: str


class LoomVideoQuoteOut(BaseModel):
    quote_token: str
    scenes: int
    model: str
    aspect: str
    task_count: int
    currency: str
    amount_text: str
    estimated: bool
    expires_at: float
    consent: LoomVideoConsentOut
    coverage: dict[str, Any] | None = None
    prompts: list[str] = Field(default_factory=list)


class LoomVideoStartIn(BaseModel):
    quote_token: str = Field(min_length=32, max_length=32, pattern=r"^[0-9a-f]+$")
    signature: str = Field(min_length=64, max_length=64, pattern=r"^[0-9a-f]+$")
    confirm: bool = False


class LoomVideoCandidateOut(BaseModel):
    index: int
    scene: str
    url: str
    download: str
    chosen: bool = False


class LoomVideoRunOut(BaseModel):
    id: str
    title: str
    state: str
    stage: str
    progress: float | None = None
    created_at: float | None = None
    message: str = ""
    hint: str = ""
    can_cancel: bool = False
    can_resume: bool = False
    candidates: list[LoomVideoCandidateOut] = Field(default_factory=list)
    chosen: list[int] = Field(default_factory=list)


class LoomVideoRunsOut(BaseModel):
    items: list[LoomVideoRunOut]


class LoomVideoStartOut(BaseModel):
    run: LoomVideoRunOut
    joined: bool


class LoomVideoChoiceIn(BaseModel):
    chosen: list[int] = Field(default_factory=list, max_length=MAX_SCENES)


# --- options, quote, start -----------------------------------------------------------------------

def options(refresh: bool = False) -> LoomVideoOptionsOut:
    if not _key():
        return LoomVideoOptionsOut(state="no_key", message="Chưa có khóa API của LoomLoom (Shengsuan Cloud).",
                          hint="Mở Cài đặt › Kịch bản và nhập khóa API.")
    signature = _digest()
    now = time.time()
    with _Shared.lock:
        cached = _Shared.models.get(signature)
    if cached is None or refresh or now - cached[0] >= MODELS_SECONDS:
        try:
            capability = loomloom.LoomLoomVideoBackend(_settings()).resolve_video_capability()
        except (loomloom.LoomLoomError, ValueError):
            return LoomVideoOptionsOut(state="error", message="Không tải được danh sách model video.",
                              hint="Thử tải lại sau. Nếu vẫn lỗi, kiểm tra khóa API trong Cài đặt.")
        with _Shared.lock:
            _Shared.models[signature] = (now, capability)
        cached = (now, capability)
    capability = cached[1]
    models = []
    for model in capability.models:
        short, detail = model_price(model.model_id, model.display_name)
        models.append(LoomVideoModelOut(id=model.model_id, name=model.display_name,
                                        price_short=short, price_detail=detail))
    return LoomVideoOptionsOut(state="ready", models=models, default_model=capability.default_model_id,
                      aspect_ratios=list(capability.aspect_ratios), loaded_at=cached[0])


def quote(body: LoomVideoQuoteIn) -> LoomVideoQuoteOut:
    if not _key():
        raise StudioError(424, "loomloom_key_missing", "Chưa có khóa API của LoomLoom (Shengsuan Cloud).",
                          "Mở Cài đặt › Kịch bản và nhập khóa API.")
    digest = _digest()
    prompts = scene_prompts(body.terms, body.subject, body.scenes)
    backend = loomloom.LoomLoomVideoBackend(_settings())
    try:
        batch = backend.prepare_video_batch(subject=body.subject, scene_prompts=prompts,
                                            model_id=body.model, aspect_ratio=body.aspect)
        result = backend.quote(batch)
    except (loomloom.LoomLoomError, ValueError) as exc:
        raise _map(exc) from exc
    now = time.time()
    rows = [dict(r) for r in batch.input_rows]
    sig = _signature(rows, result.listing_version_id, digest)
    token = uuid.uuid4().hex
    amount = result.estimated_buyer_payable_amount or f"{result.estimated_buyer_payable_t} T"
    with _Shared.lock:
        for key in [k for k, v in _Shared.quotes.items() if v["expires"] < now]:
            _Shared.quotes.pop(key, None)
        _Shared.quotes[token] = {
            "batch": batch, "quote": result, "digest": digest, "signature": sig,
            "client_request_id": f"mpt-{uuid.uuid4()}", "expires": now + QUOTE_SECONDS,
            "request": {
                "subject": body.subject, "model": body.model, "aspect": body.aspect,
                "scenes": body.scenes, "clip_seconds": body.clip_seconds, "prompts": list(prompts),
            },
        }
    return LoomVideoQuoteOut(
        quote_token=token, scenes=body.scenes, model=body.model, aspect=body.aspect,
        task_count=result.task_count, currency=result.currency, amount_text=amount,
        estimated=result.estimated_buyer_payable_t > 0, expires_at=now + QUOTE_SECONDS,
        consent=LoomVideoConsentOut(signature=sig, text="Dịch vụ này có thể tính phí trên tài khoản LoomLoom của bạn "
                                               "khi bắt đầu dựng clip."),
        coverage=coverage(body.narration_seconds, body.clip_seconds, body.scenes),
        prompts=list(prompts),
    )


def start(body: LoomVideoStartIn) -> LoomVideoStartOut:
    if not body.confirm:
        raise StudioError(402, "consent_required", "Chưa xác nhận tính phí.",
                          "Tick ô xác nhận tính phí rồi bấm bắt đầu.")
    with _Shared.lock:
        joined = _Shared.started.get(body.quote_token)
    if joined is not None:  # a double submit joins the run of the first one: no second charge
        return LoomVideoStartOut(run=_run_out(_folder(joined)), joined=True)
    with _Shared.lock:
        pending = _Shared.quotes.get(body.quote_token)
        if pending is None or pending["expires"] < time.time():
            _Shared.quotes.pop(body.quote_token, None)
            raise StudioError(409, "quote_unavailable", "Báo giá đã hết hạn hoặc đã được dùng.",
                              "Lấy báo giá mới rồi xác nhận lại.")
        if pending["signature"] != body.signature:
            raise StudioError(402, "consent_changed", "Thông tin đã đổi sau khi báo giá.",
                              "Lấy báo giá mới rồi xác nhận lại.")
        if pending["digest"] != _digest():
            raise StudioError(409, "account_changed", "Khóa API đã đổi sau khi lấy báo giá.",
                              "Lấy báo giá mới bằng khóa hiện tại.")
        if consent_record.is_spent([pending["signature"]]):
            raise StudioError(409, "quote_spent", "Báo giá này đã dùng để chạy rồi.",
                              "Lấy báo giá mới rồi xác nhận lại.")
        _Shared.quotes.pop(body.quote_token, None)  # one quote, one charge
    request = dict(pending["request"], listing_version_id=pending["quote"].listing_version_id,
                   client_request_id=pending["client_request_id"], task_count=pending["quote"].task_count,
                   digest=pending["digest"], rows=[dict(r) for r in pending["batch"].input_rows])
    folder = _create_run(request, key_name=pending["client_request_id"], remote=None)
    consent_record.mark_spent([pending["signature"]])
    with _Shared.lock:
        _Shared.started[body.quote_token] = folder.name
    return LoomVideoStartOut(run=_run_out(folder), joined=False)


def _create_run(request: dict[str, Any], *, key_name: str, remote: dict[str, Any] | None,
                parent: str | None = None) -> Path:
    payload = {"request": request, "remote": remote}
    title = f"Clip LoomLoom: {str(request.get('subject', '')).strip()[:60]}"
    folder = runner.start(
        ENGINE, title,
        [sys.executable, "-X", "utf8", "-m", "app.studio.classic.loomloom", "--worker", key_name],
        env={}, secret_env={SECRET_ENV: _key()},
        stdin=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        stages=STAGES,
        facts={"Số cảnh": str(request.get("scenes", "")), "Mô hình": str(request.get("model", ""))},
        idempotency_key=key_name, parent_id=parent,
    )
    return folder


def _worker(key_name: str) -> int:
    """Runs inside the background supervisor. Prints plain lines for the run log; never prints the key."""
    folder = runner.find_by_key(ENGINE, key_name)
    if folder is None:
        print("[loomloom] error=run folder not found", flush=True)
        return 2
    try:
        payload = json.loads(sys.stdin.read() or "{}")
    except ValueError:
        payload = {}
    request = payload.get("request") or {}
    remote = payload.get("remote")
    _atomic_json(folder / "request.json", request)  # holds a digest of the account, never the key
    key = os.environ.get(SECRET_ENV, "")
    if not key:
        print("[loomloom] error=no key for this run", flush=True)
        return 1
    try:
        values = {**_values(), "llm_provider": "", "loomloom_api_token": key}
        backend = loomloom.LoomLoomVideoBackend(loomloom.video_settings_from_mapping(values))
        batch = loomloom.LoomLoomVideoBatch(input_rows=tuple(request.get("rows") or ()))
        remote_file = folder / "remote.json"
        if remote is None and remote_file.is_file():
            remote = _read_json(remote_file)
        print("[loomloom] stage=submit", flush=True)
        if not remote or not remote.get("run_id"):
            execution = backend.execute(batch, client_request_id=request["client_request_id"],
                                        listing_version_id=request["listing_version_id"], confirm=True)
            remote = {"run_id": execution.run_id, "transaction_id": execution.transaction_id}
            _atomic_json(remote_file, remote)  # written at once: a resume never executes again
        print("[loomloom] stage=wait", flush=True)
        backend.wait_for_run(remote["run_id"])
        print("[loomloom] stage=download", flush=True)
        clips_dir = folder / "clips"
        paths = backend.download_video_results(remote["run_id"], str(clips_dir))
        prompts = list(request.get("prompts") or [])
        clips = []
        for number, path in enumerate(paths, start=1):
            clips.append({"index": number, "scene": str(prompts[number - 1]) if number <= len(prompts) else "",
                          "file": f"clips/{Path(path).name}"})
        _atomic_json(folder / "result.json", {"clips": clips})
        return 0
    except (loomloom.LoomLoomError, ValueError) as exc:
        print(f"[loomloom] error={redact(str(exc))[:300]}", flush=True)
        return 1


# --- runs: state, candidates, choice, cancel, resume -----------------------------------------------

def _folder(local: str) -> Path:
    if not RUN_ID.match(local or ""):
        raise not_found("lượt clip này")
    path = runner.engine_dir(ENGINE) / local
    if not path.is_dir():
        raise not_found("lượt clip này")
    return path


def _stage(folder: Path) -> tuple[str | None, float | None]:
    text, _ = runner.tail(folder, lines=400)
    for line in reversed([x.strip() for x in text.splitlines() if x.strip()]):
        progress = PROGRESS_LINE.search(line)
        if progress and int(progress.group(2)) > 0:
            return "wait", min(int(progress.group(1)) / int(progress.group(2)), 1.0)
        stage = STAGE_LINE.match(line)
        if stage:
            return stage.group(1), None
    return None, None


def _run_out(folder: Path) -> LoomVideoRunOut:
    record = runner.read_record(folder)
    state = runner.derive_state(folder, record)
    stage_key, fraction = (None, None)
    if state in ("running", "queued", "failed", "interrupted"):
        stage_key, fraction = _stage(folder)
    labels = dict(STAGES)
    stage_text = labels.get(stage_key or "", "")
    message, hint = "", ""
    if state == "queued":
        stage_text = str(record.get("wait_reason") or "Đang xếp hàng")
    if state in ("failed", "interrupted"):
        message = ("Lượt này dừng giữa chừng." if state == "interrupted"
                   else "LoomLoom không hoàn thành lượt này.")
        hint = ("Tiếp tục để nhận kết quả của lượt đã gửi. Không cần báo giá mới và không bị tính phí thêm."
                if (folder / "remote.json").is_file()
                else "Lượt này chưa được LoomLoom nhận. Lấy báo giá mới để thử lại.")
    candidates, chosen = [], []
    result = _read_json(folder / "result.json") if state == "done" else None
    if result is not None:
        picks = set((_read_json(folder / "choice.json") or {}).get("chosen") or [])
        for clip in result.get("clips") or []:
            rel = str(clip.get("file", ""))
            try:
                ref = media_ref("studio-jobs", f"{ENGINE}/{folder.name}/{rel}")
            except Exception:
                continue
            index = int(clip.get("index", 0))
            candidates.append(LoomVideoCandidateOut(index=index, scene=str(clip.get("scene", "")), url=ref.url,
                                           download=ref.download, chosen=index in picks))
        chosen = sorted(c.index for c in candidates if c.chosen)
    return LoomVideoRunOut(
        id=folder.name, title=str(record.get("title") or "Clip LoomLoom"), state=state,
        stage=stage_text, progress=(1.0 if state == "done" else fraction if state == "running" else None),
        created_at=record.get("created_at"), message=message, hint=hint,
        can_cancel=state in ("running", "queued"),
        can_resume=state in ("failed", "interrupted", "cancelled") and (folder / "remote.json").is_file(),
        candidates=candidates, chosen=chosen,
    )


def runs() -> LoomVideoRunsOut:
    base = runner.engine_dir(ENGINE)
    if not base.is_dir():
        return LoomVideoRunsOut(items=[])
    folders = sorted((f for f in base.iterdir() if f.is_dir() and (f / "job.json").is_file()),
                     key=lambda f: f.name, reverse=True)[:MAX_RUNS]
    return LoomVideoRunsOut(items=[_run_out(f) for f in folders])


def run(local: str) -> LoomVideoRunOut:
    return _run_out(_folder(local))


def choose(local: str, body: LoomVideoChoiceIn) -> LoomVideoRunOut:
    folder = _folder(local)
    out = _run_out(folder)
    if out.state != "done":
        raise StudioError(409, "not_finished", "Chỉ chọn được clip khi lượt đã xong.",
                          "Đợi lượt này dựng xong rồi chọn.")
    valid = {c.index for c in out.candidates}
    picks = sorted(set(body.chosen))
    if not set(picks) <= valid:
        raise StudioError(422, "invalid_choice", "Có clip không thuộc lượt này.", "Chọn lại trong danh sách clip.")
    _atomic_json(folder / "choice.json", {"chosen": picks})
    return _run_out(folder)


def cancel(local: str) -> LoomVideoRunOut:
    folder = _folder(local)
    if runner.derive_state(folder) not in ("running", "queued"):
        raise StudioError(409, "not_running", "Lượt này không còn chạy.", "")
    runner.cancel(folder)
    return _run_out(folder)


def resume(local: str) -> LoomVideoStartOut:
    folder = _folder(local)
    out = _run_out(folder)
    if not out.can_resume:
        raise StudioError(409, "cannot_resume", "Lượt này không thể tiếp tục.",
                          "Lấy báo giá mới để chạy lại.")
    request = _read_json(folder / "request.json") or {}
    remote = _read_json(folder / "remote.json")
    if not remote or not remote.get("run_id"):
        raise StudioError(409, "cannot_resume", "Lượt này chưa có mã của LoomLoom.",
                          "Lấy báo giá mới để chạy lại.")
    if not request.get("client_request_id"):
        raise StudioError(409, "cannot_resume", "Thiếu thông tin của lượt này.", "Lấy báo giá mới để chạy lại.")
    if request.get("digest") != _digest():
        raise StudioError(409, "account_changed", "Khóa API đã đổi so với lượt này.",
                          "Đổi lại khóa API cũ để xem tiếp, hoặc lấy báo giá mới.")
    key_name = f"resume-{uuid.uuid4()}"
    new_folder = _create_run(request, key_name=key_name, remote=remote, parent=folder.name)
    return LoomVideoStartOut(run=_run_out(new_folder), joined=False)


# --- registration and entry point -------------------------------------------------------------------

def parse_line(line: str):
    progress = PROGRESS_LINE.search(line)
    if progress and int(progress.group(2)) > 0:
        return "wait", min(int(progress.group(1)) / int(progress.group(2)), 1.0)
    stage = STAGE_LINE.match(line)
    return (stage.group(1), None) if stage else None


def outputs_of(folder: Path) -> list[str]:
    clips = folder / "clips"
    if not clips.is_dir():
        return []
    return [f"clips/{p.name}" for p in sorted(clips.glob("*.mp4"))]


if __name__ == "__main__":
    args = sys.argv[1:]
    if len(args) == 2 and args[0] == "--worker":
        raise SystemExit(_worker(args[1]))
    print("usage: python -m app.studio.classic.loomloom --worker <key>", file=sys.stderr)
    raise SystemExit(2)
