"""One-photo product ad: photo → style or art direction → 4-shot 12 s film (1080 × 1920).

The logic that used to live in ``webui/features/product_ad.py`` (``_start``) is here as
``plan_ad``; the Streamlit page imports it back, so both UIs decide the same way. A render is a
durable run: ``python -m app.studio.task app.studio.cartoons.product:run <json>`` through the
background runner. Nothing here imports Streamlit or FastAPI.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from collections.abc import Callable
from typing import Any

from pydantic import BaseModel, Field

from app.studio import background, media, uploads
from app.studio.cartoons import runs
from app.studio.cartoons.readiness import Check, ffmpeg_check, ollama_check
from app.studio.contracts import Job, MediaRef
from app.studio.errors import StudioError

ENGINE = "product-ad"  # the engine name the queue already knows (app/studio/engines)
RESULT_RE = re.compile(r"Quang-cao-[0-9a-f]{24}")
NAME_MAX, DETAIL_MAX, SLOGAN_MAX = 42, 48, 48
STAGES = (
    ("plan", "Nhận diện sản phẩm và chọn phong cách"),
    ("render", "Dựng 4 cảnh"),
    ("save", "Lưu video và thông tin"),
)
IMAGE_FORMATS = ("jpg", "jpeg", "png", "webp", "avif", "bmp")
DIRECTOR_HINT = "AI Art Director đọc ảnh bằng Ollama và qwen3.5:4b trên máy. Có thể chọn Tự động hoặc một phong cách."


@dataclass
class AdPlan:
    style: str
    direction: dict[str, Any] | None
    lines: tuple[str, str, str]
    selection: tuple[str, str]

    def render_kwargs(self) -> dict[str, Any]:
        kwargs: dict[str, Any] = {"style": self.style}
        if self.direction:
            kwargs["direction"] = self.direction
        return kwargs


def plan_ad(choice: str, copy: tuple[Any, Any, Any], preview, previous, *,
            recognizer: Callable[[Any], tuple[str, str]] | None = None) -> AdPlan:
    """Choose the style, the direction and the caption lines. ``None`` in ``copy`` means "let AI or the style decide".

    Same decisions as the former Streamlit ``_start``: director → refined plan or the "studio"
    fallback; auto → previous choice or recognition; a named style → that style.
    """
    from vn import product_director
    from vn.product_styles import STYLES, recognize as default_recognize

    recognize = recognizer or default_recognize

    name, detail, slogan = copy
    direction = None
    if choice == "director":
        direction = previous or product_director.plan(preview)
        if direction:
            direction = product_director.refine(direction)
            style = direction["category"]
            source = "AI Art Director · Qwen trên máy"
            lines = (
                direction["headline"] if name is None else name,
                detail or "",
                direction["tagline"] if slogan is None else slogan,
            )
        else:
            style, source = "studio", "Qwen chưa lập được kịch bản · Dùng mẫu dự phòng"
            lines = (
                name or "",
                detail or "",
                slogan if slogan is not None else "Khám phá ngay",
            )
    else:
        if choice == "auto":
            style, source = previous or recognize(preview)
        else:
            style, source = choice, "Bạn chọn"
        lines = (
            name or "",
            STYLES[style].detail if detail is None else detail,
            slogan if slogan is not None else "Khám phá ngay",
        )
    return AdPlan(style=style, direction=direction if direction else None,
                  lines=lines, selection=(style, source))


# --- options ------------------------------------------------------------------------------

class StyleOption(BaseModel):
    key: str
    label: str
    detail: str = Field(description="Default caption for the close-up shot")
    accent: str
    ink: str


class ChoiceOption(BaseModel):
    key: str = Field(description="director, auto, or a style key")
    label: str
    description: str
    available: bool
    reason: str = ""


class ProductLimits(BaseModel):
    upload_max_mb: int
    formats: list[str]
    seconds: int
    width: int
    height: int
    fps: int
    name_max: int = NAME_MAX
    detail_max: int = DETAIL_MAX
    slogan_max: int = SLOGAN_MAX


class ProductOptions(BaseModel):
    choices: list[ChoiceOption]
    styles: list[StyleOption]
    limits: ProductLimits
    readiness: list[Check]
    can_start: bool
    blocked_reason: str = ""


def options() -> ProductOptions:
    from vn.product_ad import FPS, FRAMES, SIZE
    from vn.product_styles import STYLES

    ollama = ollama_check()
    ffmpeg = ffmpeg_check()
    styles = [StyleOption(key=k, label=s.label, detail=s.detail, accent=s.accent, ink=s.ink)
              for k, s in STYLES.items()]
    choices = [
        ChoiceOption(key="director", label="AI Art Director · Dựng riêng theo ảnh",
                     description="Phân tích ảnh để chọn điểm lấy nét, ánh sáng, chuyển động và nhạc.",
                     available=ollama.ok, reason="" if ollama.ok else DIRECTOR_HINT),
        ChoiceOption(key="auto", label="Tự động · Chọn mẫu theo sản phẩm",
                     description="Nhận diện loại sản phẩm rồi chọn một mẫu có sẵn.", available=True,
                     reason="" if ollama.ok else "Không có Ollama nên dùng mẫu chung."),
    ]
    blocked = [c for c in (ffmpeg,) if not c.ok]
    return ProductOptions(
        choices=choices,
        styles=styles,
        limits=ProductLimits(upload_max_mb=20, formats=list(IMAGE_FORMATS), seconds=FRAMES // FPS,
                             width=SIZE[0], height=SIZE[1], fps=FPS),
        readiness=[ffmpeg, ollama],
        can_start=not blocked,
        blocked_reason=blocked[0].reason if blocked else "",
    )


# --- start --------------------------------------------------------------------------------

class ProductStart(BaseModel):
    upload_id: str = Field(min_length=32, max_length=32, description="Id of a product_photo upload")
    choice: str = Field(default="director", max_length=40, description="director, auto, or a style key")
    name: str | None = Field(None, max_length=NAME_MAX,
                             description="null: AI or the style decides. Empty string: hide the title.")
    detail: str | None = Field(None, max_length=DETAIL_MAX,
                               description="null: the style decides. Empty string: hide it.")
    slogan: str | None = Field(None, max_length=SLOGAN_MAX,
                               description="null: AI or the style decides. Empty string: hide it.")
    reuse_of: str | None = Field(None, description="A finished ad of the same photo to reuse its direction")
    idempotency_key: str = Field(min_length=8, max_length=80)


def _copy(name: str | None, detail: str | None, slogan: str | None) -> tuple[Any, Any, Any]:
    def one(value: str | None) -> str | None:
        return None if value is None else value.strip()

    return one(name), one(detail), one(slogan)


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _output_dir() -> Path:
    from vn.paths import HOME

    return Path(HOME) / "outputs"


def _result_meta(result_id: str) -> dict[str, Any] | None:
    if not RESULT_RE.fullmatch(result_id):
        return None
    try:
        data = json.loads((_output_dir() / f"{result_id}.json").read_text("utf8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _previous(reuse_of: str | None, choice: str, digest: str) -> Any:
    if not reuse_of:
        return None
    meta = _result_meta(reuse_of)
    if meta is None or not (_output_dir() / f"{reuse_of}.mp4").is_file():
        raise StudioError(404, "not_found", "Không tìm thấy video để dùng lại.")
    if meta.get("source_sha256") != digest:
        raise StudioError(409, "reuse_other_photo", "Video này làm từ ảnh khác.",
                          "Bỏ chọn dùng lại hoặc chọn video của cùng ảnh.")
    if choice == "director":
        return meta.get("direction") or None
    if choice == "auto":
        selection = meta.get("selection")
        if isinstance(selection, list) and len(selection) == 2 and selection[0] != "studio":
            return (str(selection[0]), str(selection[1]))
    return None


def start(body: ProductStart) -> Job:
    from vn.product_styles import STYLES

    if body.choice not in ("director", "auto", *STYLES):
        raise StudioError(422, "style_invalid", "Phong cách này không có trong danh sách.",
                          "Chọn AI Art Director, Tự động hoặc một phong cách có sẵn.")
    existing = background.find_by_key(ENGINE, body.idempotency_key)
    if existing is not None:
        return runs.job_of(ENGINE, existing, STAGES, outputs=_outputs)
    path = uploads.resolve_upload(body.upload_id, "product_photo")
    data = path.read_bytes()
    digest = _digest(data)
    from vn import product_ad

    try:
        product_ad.decode(data)
    except ValueError as exc:
        raise StudioError(422, "image_invalid", str(exc),
                          "Chọn ảnh rõ nét, có một sản phẩm chính rồi thử lại.") from exc
    previous = _previous(body.reuse_of, body.choice, digest)
    ffmpeg = ffmpeg_check()
    if not ffmpeg.ok:
        raise StudioError(424, "ffmpeg_missing", ffmpeg.reason, ffmpeg.action)
    if body.choice == "director" and not ollama_check().ok:
        raise StudioError(424, "ollama_missing", "AI Art Director cần Ollama với qwen3.5:4b.",
                          "Mở Ollama rồi thử lại, hoặc chọn Tự động.")
    payload = {
        "image": str(path),
        "choice": body.choice,
        "copy": list(_copy(body.name, body.detail, body.slogan)),
        "previous": list(previous) if isinstance(previous, tuple) else previous,
        "output": str(_output_dir()),
        "source_sha256": digest,
    }
    argv = [sys.executable, "-B", "-X", "utf8", "-u", "-m", "app.studio.task",
            "app.studio.cartoons.product:run", json.dumps(payload, ensure_ascii=False)]
    from app.studio.background import ROOT

    folder = runs.start_run(
        ENGINE, "Quảng cáo từ ảnh", argv, declared=STAGES,
        facts={"Phong cách": body.choice}, idempotency_key=body.idempotency_key, workdir=ROOT,
    )
    return runs.job_of(ENGINE, folder, STAGES, outputs=_outputs, progress=runs.frame_progress)


def job(local: str) -> Job:
    folder = runs.run_folder(ENGINE, local)
    return runs.job_of(ENGINE, folder, STAGES, outputs=_outputs, progress=runs.frame_progress)


def cancel(local: str) -> Job:
    background.cancel(runs.run_folder(ENGINE, local))
    return job(local)


def _outputs(lines: list[str]) -> list[MediaRef]:
    return runs.output_refs(lines, "vn-outputs", media.ref)


# --- durable entry point ------------------------------------------------------------------

def _write_result(video: Path, plan: AdPlan, digest: str) -> None:
    meta = {
        "id": video.stem,
        "style": plan.style,
        "selection": [plan.selection[0], plan.selection[1]],
        "direction": plan.direction,
        "lines": list(plan.lines),
        "source_sha256": digest,
        "created_at": time.time(),
    }
    target = video.with_suffix(".json")
    temp = target.with_name(f"{target.name}.{os.getpid()}.tmp")
    temp.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf8")
    os.replace(temp, target)


def run(payload: dict[str, Any]) -> None:
    """Run in the background runner: decide the style, render 12 s, save the result beside it."""
    from filelock import Timeout

    from vn import product_ad

    data = Path(payload["image"]).read_bytes()
    digest = str(payload.get("source_sha256") or _digest(data))
    choice = str(payload["choice"])
    copy = tuple(payload["copy"])
    previous = payload.get("previous")
    if isinstance(previous, list) and len(previous) == 2 and not isinstance(previous[0], dict):
        previous = (str(previous[0]), str(previous[1]))
    output = Path(payload["output"])
    print("STEP Nhận diện sản phẩm và chọn phong cách", flush=True)
    try:
        preview = product_ad.decode(data)
        preview.thumbnail((420, 360))
        plan = plan_ad(choice, copy, preview, previous)
        print("STEP Dựng 4 cảnh", flush=True)

        def progress(n: int) -> None:
            print(f"FRAME {n} {product_ad.FRAMES}", flush=True)

        video = product_ad.render(data, plan.lines, output, progress, **plan.render_kwargs())
    except Timeout:
        print("BUSY", flush=True)
        raise SystemExit(1)
    except ValueError as exc:
        print(f"FAILED {exc}", flush=True)
        raise SystemExit(1)
    except (OSError, RuntimeError):
        print("FAILED Không thể xuất video. Kiểm tra ảnh, FFmpeg và dung lượng ổ đĩa.", flush=True)
        raise SystemExit(1)
    print("STEP Lưu video và thông tin", flush=True)
    _write_result(video, plan, digest)
    print(f"DONE {video.name}", flush=True)


# --- results ------------------------------------------------------------------------------

class ShotPlan(BaseModel):
    shot: int = Field(description="1 to 3; shot 4 is always the full product and the closing line")
    move: str
    focus_x: int = Field(ge=0, le=100)
    focus_y: int = Field(ge=0, le=100)


class DirectionView(BaseModel):
    category: str
    material: str
    palette: str
    motif: str
    score: str
    key_light: str
    headline: str
    tagline: str
    shots: list[ShotPlan]


class ProductResult(BaseModel):
    id: str
    style: str
    style_label: str
    selection: str = Field(description="Why this style was chosen, in Vietnamese")
    direction: DirectionView | None
    name: str
    detail: str
    slogan: str
    created_at: float
    video: MediaRef | None


def _direction_view(direction: dict[str, Any] | None) -> DirectionView | None:
    if not direction:
        return None
    shots = []
    for i in range(3):
        focus = direction.get(f"focus{i}") or [50, 50]
        shots.append(ShotPlan(shot=i + 1, move=str(direction.get(f"move{i}", "drift")),
                              focus_x=int(focus[0]), focus_y=int(focus[1])))
    return DirectionView(
        category=str(direction.get("category", "")), material=str(direction.get("material", "")),
        palette=str(direction.get("palette", "")), motif=str(direction.get("motif", "")),
        score=str(direction.get("score", "")), key_light=str(direction.get("key_light", "")),
        headline=str(direction.get("headline", "")), tagline=str(direction.get("tagline", "")),
        shots=shots,
    )


def _result_of(meta: dict[str, Any], video: Path) -> ProductResult:
    from vn.product_styles import STYLES

    style = str(meta.get("style", "studio"))
    lines = list(meta.get("lines") or ["", "", ""])
    lines += [""] * (3 - len(lines))
    selection = meta.get("selection") or [style, ""]
    ref = media.ref("vn-outputs", video.name) if video.is_file() else None
    return ProductResult(
        id=video.stem, style=style,
        style_label=STYLES[style].label if style in STYLES else style,
        selection=str(selection[1]) if len(selection) > 1 else "",
        direction=_direction_view(meta.get("direction")),
        name=str(lines[0]), detail=str(lines[1]), slogan=str(lines[2]),
        created_at=float(meta.get("created_at", 0) or 0), video=ref,
    )


def result(result_id: str) -> ProductResult:
    meta = _result_meta(result_id)
    video = _output_dir() / f"{result_id}.mp4"
    if meta is None or not video.is_file():
        raise StudioError(404, "not_found", "Không tìm thấy video quảng cáo này.")
    return _result_of(meta, video)


def history() -> list[ProductResult]:
    folder = _output_dir()
    if not folder.is_dir():
        return []
    found = []
    for meta_file in folder.glob("Quang-cao-*.json"):
        if not RESULT_RE.fullmatch(meta_file.stem):
            continue
        video = folder / f"{meta_file.stem}.mp4"
        meta = _result_meta(meta_file.stem)
        if meta is None or not video.is_file():
            continue
        found.append((video.stat().st_mtime, _result_of(meta, video)))
    return [item for _, item in sorted(found, key=lambda pair: pair[0], reverse=True)]


# Queue adapter. ``app.studio.engines`` registers it (it replaces the generic background source
# for this engine name), so the queue shows stages and frames and the finished outputs.
SOURCE = runs.RunSource(ENGINE, "Quảng cáo từ ảnh", STAGES, outputs=_outputs, progress=runs.frame_progress)
