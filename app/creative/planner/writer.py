"""Concept -> script, then a bounded edit loop that never returns a worse draft."""

from __future__ import annotations

from collections.abc import Callable, Sequence

from app.creative.contracts import (
    Cost, CreativeRequest, Fact, Script, ScriptReview, Structure,
)
from app.creative.planner import critic, llm, prompts
from app.creative.planner.ideas import Concept
from app.creative.planner.text import speakable, words

ROUNDS = 2


def _rules(request: CreativeRequest, structure: Structure) -> Callable[[Script], None]:
    def check(script: Script) -> None:
        problems = []
        if script.language != request.language:
            problems.append(f"language must be {request.language!r}")
        if script.structure != structure:
            problems.append(f"structure must be {structure.value!r}")
        if len({" ".join(words(h)) for h in script.hooks}) < 3:
            problems.append("hooks must hold at least three different openings")
        if script.beats[0].purpose != "hook":
            problems.append("the first beat must have purpose 'hook'")
        if len(script.beats) < 3:
            problems.append("a script needs at least three beats")
        if structure != Structure.silent and not any(b.narration for b in script.beats):
            problems.append("only the 'silent' structure may have no narration")
        if problems:
            raise ValueError("; ".join(problems))

    return check


def tidy(script: Script, idea_id: str) -> Script:
    """Spell out what is unambiguous and make the selected hook the spoken one."""
    data = script.model_dump()
    data["idea_id"] = idea_id
    for beat in data["beats"]:
        spoken = speakable(beat["narration"], script.language).strip()
        # Spelled-out numbers are longer; keep the original if they do not fit.
        beat["narration"] = spoken if len(spoken) <= 600 else beat["narration"]
    data["hooks"] = [speakable(h, script.language).strip() for h in data["hooks"]]
    opening = data["beats"][0]["narration"]
    if opening:
        same = [i for i, h in enumerate(data["hooks"]) if words(h) == words(opening)]
        if not same:
            data["hooks"].append(opening)
            same = [len(data["hooks"]) - 1]
        data["selected_hook"] = same[0]
    return Script.model_validate(data)


def write(
    request: CreativeRequest, concept: Concept, facts: Sequence[Fact], ledger: list[Cost],
    *, earlier_hooks: Sequence[str] = (),
) -> Script:
    prompt = prompts.script(
        request, concept.model_dump(mode="json"), facts, concept.structure.value,
        earlier_hooks,
    )
    draft = llm.ask(
        "writer", prompt, Script, request=request, ledger=ledger,
        check=_rules(request, concept.structure),
    )
    return tidy(draft, concept.id)


def develop(
    request: CreativeRequest, concept: Concept, facts: Sequence[Fact], ledger: list[Cost],
    *, earlier_hooks: Sequence[str] = (), rounds: int = ROUNDS,
) -> tuple[Script, ScriptReview]:
    """Write, review and rewrite at most ``rounds`` times. Returns the best version.

    The result may still be rejected: read ``review.accept``.
    """
    rounds = min(max(rounds, 0), ROUNDS)
    script = write(request, concept, facts, ledger, earlier_hooks=earlier_hooks)
    review = critic.review(
        request, concept, script, facts, ledger, earlier_hooks=earlier_hooks
    )
    best = script, review
    for _ in range(rounds):
        if review.accept:
            break
        prompt = prompts.rewrite(
            request, concept.model_dump(mode="json"), script, facts, review.issues,
            earlier_hooks,
        )
        try:
            changed = tidy(
                llm.ask(
                    "writer", prompt, Script, request=request, ledger=ledger,
                    check=_rules(request, concept.structure),
                ),
                concept.id,
            )
            if changed == script:
                break
            script, review = changed, critic.review(
                request, concept, changed, facts, ledger, earlier_hooks=earlier_hooks
            )
        except llm.AnswerError:
            break  # An unusable rewrite must not cost the reviewed draft.
        if critic.rank(review) > critic.rank(best[1]):
            best = script, review
    return best
