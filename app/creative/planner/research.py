"""Topic -> angles and facts. Nothing a model says here counts as verified."""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Annotated, Literal

from pydantic import Field

from app.creative.contracts import Cost, CreativeRequest, Fact, Model, Research, Text
from app.creative.planner import llm, prompts
from app.creative.planner.checks import UNVERIFIED, overlap


class FactDraft(Model):
    claim: Text
    kind: Literal["fact", "estimate", "fiction"]
    surprising: bool = False
    how_to_check: Annotated[str, Field(max_length=400)] = ""
    source_title: Annotated[str, Field(max_length=200)] = ""
    source_url: Annotated[str, Field(max_length=300)] = ""


class ResearchDraft(Model):
    angles: Annotated[list[Text], Field(min_length=3, max_length=20)]
    facts: Annotated[list[FactDraft], Field(min_length=1, max_length=30)]


def _fact(ident: str, draft: FactDraft) -> Fact:
    """A model that recalled an address did not open it.

    contracts.Source records a page and the day it was accessed. Filling that in
    here would invent evidence, so the address goes to ``check`` for an editor.
    """
    note = ""
    if draft.kind != "fiction":
        title, url = draft.source_title.strip(), draft.source_url.strip()
        place = " ".join(filter(None, [
            title, url if re.fullmatch(r"https?://\S+", url) else ""
        ]))
        note = f"{UNVERIFIED}: stated by a language model, no page was opened."
        if place:
            note += f" Claimed source: {place}."
        if draft.how_to_check.strip():
            note += f" To check: {draft.how_to_check.strip()}"
    return Fact(
        id=ident, claim=draft.claim, kind=draft.kind, surprising=draft.surprising,
        check=note[:1000],
    )


def is_unverified(fact: Fact) -> bool:
    return fact.check.startswith(UNVERIFIED)


def research(
    request: CreativeRequest, ledger: list[Cost], *, known: Sequence[Fact] = ()
) -> Research:
    """``known`` facts, for example ones an editor sourced, are kept unchanged."""
    draft = llm.ask(
        "researcher", prompts.research(request, known), ResearchDraft,
        request=request, ledger=ledger,
    )
    facts, used = list(known), {f.id for f in known}
    number = 0
    for item in draft.facts:
        if any(
            item.claim == f.claim or overlap(item.claim, f.claim) == 1.0 for f in known
        ):
            continue
        number += 1
        while f"f{number}" in used:
            number += 1
        facts.append(_fact(f"f{number}", item))
    return Research(topic=request.topic, angles=draft.angles, facts=facts)
