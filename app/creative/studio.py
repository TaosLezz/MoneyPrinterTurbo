"""One topic in, several different videos out.

    python -m app.creative --request request.json --out folder
    python -m app.creative --request request.json --out folder --write-only

request.json is contracts.CreativeRequest. Everything is saved as it is made, so
running the same request again continues where it stopped. A finished file is not
an approved video: ``quality`` holds measurements until a reviewer scores it.
"""

from __future__ import annotations

import json
import os
from collections.abc import Callable, Sequence
from pathlib import Path

from loguru import logger

from app.creative import pipeline, quality
from app.creative.contracts import (
    Cost, CreativeRequest, CreativeResult, Fact, Idea, Script, Storyboard, VideoResult, load,
)
from app.creative.director import storyboard as director
from app.creative.planner import llm
from app.creative.planner.pipeline import plan, remember

SIZES = {"9:16": (1080, 1920), "16:9": (1920, 1080), "1:1": (1080, 1080)}
MOODS = {
    "animated_story": "wonder", "animal_story": "playful", "stick_figure": "playful",
    "silent_comedy": "playful", "satisfying_loop": "drift", "cinematic_journey": "wonder",
    "history": "tension",
}


def _save(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.name + ".part")
    partial.write_text(text, "utf-8")
    os.replace(partial, path)


def _director(request: CreativeRequest, ledger: list[Cost]):
    """The director's model behind the same cost guard as the planner's."""
    settings, _, _ = llm.guard("director", request)

    def call(prompt: str, schema: dict) -> str:
        answer = llm.submit(
            "director", f"{prompt}\n\nReturn only one JSON object for this JSON Schema:\n"
            + json.dumps(schema, ensure_ascii=False), settings, request=request, ledger=ledger)
        if not answer or answer.startswith("Error: "):
            raise llm.ProviderError(f"director: {answer or 'no text'}")
        return llm.service._strip_code_fence(answer)

    return call


def direct(request: CreativeRequest, idea: Idea, script: Script, facts: Sequence[Fact],
           ledger: list[Cost], index: int = 0) -> Storyboard:
    """A storyboard timed to the recorded voice."""
    from app.creative.sound import voice

    spoken = [b for b in script.beats if b.narration.strip()]
    lines = voice.measure([b.narration for b in spoken], voice=request.voice, language=request.language,
                          allow_paid=request.allow_paid_api) if spoken else []
    width, height = SIZES[request.aspect_ratio]
    used = {i for beat in script.beats for i in beat.fact_ids}
    board, issues = director.from_llm(
        script, _director(request, ledger), id=idea.id, format=idea.format,
        duration=request.duration,
        speech={b.id: line.seconds for b, line in zip(spoken, lines)},
        facts=[f for f in facts if f.id in used],
        style="" if request.style == "auto" else request.style,
        loop=idea.format.value == "satisfying_loop",
        # Another seed per video: music, noise and layouts never repeat.
        seed=(request.seed + index * 7919) % 2**31,
        music=MOODS.get(idea.format.value, "curious"), width=width, height=height,
        voice=request.voice,  # same voice for the mix; "" keeps the default, as before
    )
    if blockers := [i for i in issues if i.severity == "blocker"]:
        raise ValueError("; ".join(f"{i.where}: {i.problem}" for i in blockers))
    return board


def make(request: CreativeRequest, out: str | Path, *, known: Sequence[Fact] = (),
         avoid: Sequence[Idea] = (), build: bool = True,
         progress: Callable[[str, float], None] | None = None) -> CreativeResult:
    """Plan, direct, render and measure every video of a request, one at a time.

    One failed video is reported in its ``error`` and does not stop the others.
    ``build`` False stops at the storyboards, for someone to read before the long
    rendering; a later call with True goes on from them.
    """
    out = Path(out)
    llm.guard("director", request)
    (out / "errors.json").unlink(missing_ok=True)  # of an earlier try
    planned = plan(request, known=known, avoid=avoid, progress=progress)
    ideas = {i.id: i for i in planned.ideas}
    result = CreativeResult(request=request, ideas=planned.ideas, costs=planned.costs)
    draft = request.quality == "preview"
    for index, script in enumerate(planned.scripts):
        idea = ideas[script.idea_id]
        folder = out / idea.id
        saved = folder / "directed.json"
        board = None

        def tell(stage, fraction, name=idea.id):
            if progress:
                progress(f"{name}: {stage}", fraction)

        try:
            if saved.is_file():
                board = load(Storyboard, saved)
            else:
                tell("storyboard", 0)
                try:
                    board = direct(request, idea, script, planned.research.facts,
                                   result.costs, index)
                finally:
                    remember(request, result.costs)
                _save(saved, board.model_dump_json(indent=1))
            if not build:
                result.videos.append(VideoResult(idea=idea, script=script, storyboard=board))
                continue
            made = pipeline.build(
                board, folder, scale=50 if draft else 100,
                quality="preview" if draft else "high", progress=tell)
            tell("review", 0)
            report = quality.inspect(
                made.video, board, {"voice": made.voice, "music": made.background},
                folder / "review", ignore=[pipeline.CAPTIONS])
            video = VideoResult(idea=idea, script=script, storyboard=board,
                                video=str(made.video), quality=report)
        except llm.CostGuardError:
            raise
        except Exception as exc:  # noqa: BLE001 - the next video may still work
            logger.exception(f"{idea.id} failed")
            if board is None:
                planned.errors[idea.id] = str(exc)
                continue
            video = VideoResult(idea=idea, script=script, storyboard=board, error=str(exc))
        result.videos.append(video)
        _save(out / "result.json", result.model_dump_json(indent=1))
    _save(out / "result.json", result.model_dump_json(indent=1))
    if planned.errors:
        _save(out / "errors.json", json.dumps(
            planned.errors, ensure_ascii=False, indent=1))
    return result
