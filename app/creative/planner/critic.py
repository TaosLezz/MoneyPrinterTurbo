"""One review from a model and from the deterministic checks."""

from __future__ import annotations

from collections.abc import Sequence
from statistics import mean
from typing import get_args

from app.creative.contracts import Cost, CreativeRequest, Fact, Idea, Script, ScriptReview
from app.creative.planner import checks, llm, prompts
from app.creative.planner.text import speaking_seconds

ITEMS = frozenset(get_args(get_args(ScriptReview.model_fields["scores"].annotation)[0]))
MEAN = 7.0
LOWEST = 5.0


def _complete(answer: ScriptReview) -> None:
    if missing := ITEMS - answer.scores.keys():
        raise ValueError(f"scores is missing {sorted(missing)}")


def rank(review: ScriptReview) -> tuple:
    """Sort key: fewest blockers, then fewest majors, then the best mean score."""
    severities = [i.severity for i in review.issues]
    return (
        review.accept, -severities.count("blocker"), -severities.count("major"),
        mean(review.scores.values()),
    )


def review(
    request: CreativeRequest, idea: Idea, script: Script, facts: Sequence[Fact],
    ledger: list[Cost], *, earlier_hooks: Sequence[str] = (),
) -> ScriptReview:
    """Accepted only when the model, the scores and the checks all agree."""
    found = checks.check(
        script, duration_seconds=idea.duration, facts=facts, earlier_hooks=earlier_hooks
    )
    spoken = speaking_seconds(" ".join(b.narration for b in script.beats), script.language)
    answer = llm.ask(
        "critic",
        prompts.review(request, idea.model_dump(mode="json"), script, facts, spoken, found),
        ScriptReview, request=request, ledger=ledger, check=_complete,
    )
    issues = [*found, *answer.issues]
    scores = answer.scores.values()
    return ScriptReview(
        scores=answer.scores,
        issues=issues,
        accept=answer.accept
        and all(i.severity == "minor" for i in issues)
        and mean(scores) >= MEAN
        and min(scores) >= LOWEST,
    )
