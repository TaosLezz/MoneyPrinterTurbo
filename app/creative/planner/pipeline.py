"""The whole planning stage. Finished model calls are never repeated."""

from __future__ import annotations

import os
import uuid
from collections.abc import Callable, Sequence
from pathlib import Path

from filelock import FileLock
from loguru import logger
from pydantic import TypeAdapter

from app.creative import render
from app.creative.contracts import (
    Cost, CreativeRequest, CreativeResult, Fact, Idea, Research, Script, ScriptReview,
)
from app.creative.planner import ideas, llm
from app.creative.planner.research import research
from app.creative.planner.writer import develop

_COSTS = TypeAdapter(list[Cost])


class PlannedResult(CreativeResult):
    """CreativeResult plus what the director needs before a storyboard exists.

    contracts.VideoResult requires a storyboard, so scripts are held here, in the
    order of ``ideas``. ``errors`` maps an idea id to why it has no script.
    """

    research: Research
    scripts: list[Script] = []
    reviews: dict[str, ScriptReview] = {}
    errors: dict[str, str] = {}


def folder(request: CreativeRequest) -> Path:
    return render.HOME / "plans" / request.key(16)


def remember(request: CreativeRequest, ledger: Sequence[Cost]) -> None:
    """Keep what was spent, so that a later run of the request counts it too."""
    home = folder(request)
    home.mkdir(parents=True, exist_ok=True)
    _save(home / "costs.json", _COSTS.dump_json(list(ledger)).decode())


def _save(path: Path, text: str) -> None:
    temporary = path.with_name(f"{path.name}.{uuid.uuid4().hex}.tmp")
    temporary.write_text(text, "utf-8")
    os.replace(temporary, path)


def plan(
    request: CreativeRequest,
    *,
    known: Sequence[Fact] = (),
    avoid: Sequence[Idea] = (),
    embed: ideas.Embed | None = None,
    progress: Callable[[str, float], None] | None = None,
) -> PlannedResult:
    """Ideas and reviewed scripts for one request, also saved as plan.json.

    ``known`` are facts with real sources, ``avoid`` the ideas of earlier videos so
    a channel does not repeat itself. Call again with the same arguments after an
    interruption: answered calls come from the cache. ``costs`` covers every run.
    """
    tell = progress or (lambda stage, fraction: None)
    for role in ("researcher", "ideas", "critic", "writer"):
        llm.guard(role, request)  # Refuse before the first call, not halfway.
    home = folder(request)
    home.mkdir(parents=True, exist_ok=True)
    with FileLock(str(home / "plan.lock")):
        spent = home / "costs.json"
        ledger = _COSTS.validate_json(spent.read_bytes()) if spent.exists() else []
        try:
            tell("research", 0)
            found = research(request, ledger, known=known)
            tell("ideas", 0)
            concepts = ideas.choose(request, found, ledger, avoid=avoid, embed=embed)
            scripts, reviews, errors, hooks = [], {}, {}, []
            for number, concept in enumerate(concepts):
                tell("script", number / len(concepts))
                try:
                    script, review = develop(
                        request, concept, found.facts, ledger, earlier_hooks=hooks
                    )
                except llm.BudgetError as error:
                    # The scripts so far are worth keeping.
                    errors |= {c.id: str(error) for c in concepts[number:]}
                    break
                except llm.AnswerError as error:
                    # One stubborn script should not discard the others.
                    logger.warning(f"{concept.id}: {error}")
                    errors[concept.id] = str(error)
                    continue
                scripts.append(script)
                reviews[concept.id] = review
                hooks.append(script.hooks[script.selected_hook])
        finally:
            remember(request, ledger)
        result = PlannedResult(
            request=request, ideas=[c.idea() for c in concepts], costs=ledger,
            research=found, scripts=scripts, reviews=reviews, errors=errors,
        )
        _save(home / "plan.json", result.model_dump_json(indent=2))
    return result
