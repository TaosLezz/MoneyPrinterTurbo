"""Many ideas in, a small and really different set out."""

from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter
from collections.abc import Callable, Sequence
from typing import Annotated

import numpy as np
from loguru import logger
from pydantic import Field

from app.creative.contracts import (
    Cost, CreativeRequest, Format, Idea, Method, Model, Research, Structure, Text,
)
from app.creative.planner import llm, prompts
from app.creative.planner.text import normal, tokens

BATCH = 10
# Tuned on the few Vietnamese pairs in test_creative_planner.py, not on real output:
# loose paraphrases measure about 0.3 on text, different ideas at most 0.11.
SAME = 0.4
# Sentence embeddings of any two ideas on one topic are already close. Cosine at
# or below this floor counts as unrelated. Set it for the model you inject.
EMBED_FLOOR = 0.6
WEIGHTS = {"curiosity": 3, "motion": 3, "originality": 2, "feasibility": 2}

Embed = Callable[[list[str]], Sequence[Sequence[float]]]


class Concept(Idea):
    """An idea with the storytelling structure, which contracts.Idea cannot hold."""

    structure: Structure

    def idea(self) -> Idea:
        return Idea.model_validate(self.model_dump(exclude={"structure"}))


class Draft(Model):
    title: Text
    hook: Text
    audience: Text
    format: Format
    structure: Structure
    emotional_goal: Text
    visual_concept: Text
    narrative_concept: Text
    method: Method
    difficulty: Annotated[int, Field(ge=1, le=5)]
    fact_ids: list[str] = []
    animal_in_distress: bool


class Drafts(Model):
    ideas: Annotated[list[Draft], Field(min_length=1, max_length=20)]


Points = Annotated[float, Field(ge=0, le=10)]


class Judgement(Model):
    id: str
    curiosity: Points
    motion: Points
    originality: Points
    feasibility: Points
    reason: Text


class Judgements(Model):
    scores: list[Judgement]


_ANIMAL = (
    r"(?:chó|cún|mèo|chim|voi|khỉ|cá voi|cá heo|rùa|gấu|thỏ|ngựa|bò|hổ|sư tử|cáo|nai|"
    r"động vật|thú|puppy|puppies|dogs?|cats?|kittens?|birds?|elephants?|monkeys?|whales?|"
    r"dolphins?|turtles?|bears?|rabbits?|horses?|fox|deer|animals?)"
)
_HARM = (
    r"(?:bị thương|bỏ rơi|mắc kẹt|mắc bẫy|bị đánh|hành hạ|ngược đãi|bỏ đói|đói lả|chết đuối|"
    r"hấp hối|kiệt sức|giải cứu|cầu cứu|kêu cứu|cứu sống|injured|abandoned|trapped|abused|"
    r"starving|drowning|dying|rescued?|rescuing)"
)
_DISTRESS = re.compile(
    rf"\b{_ANIMAL}\b[^.!?]{{0,60}}\b{_HARM}\b|\b{_HARM}\b[^.!?]{{0,40}}\b{_ANIMAL}\b"
)


def animal_in_distress(idea: Idea) -> bool:
    text = " . ".join(
        (idea.title, idea.hook, idea.visual_concept, idea.narrative_concept)
    )
    return bool(_DISTRESS.search(normal(text)))


def _ident(number: int, title: str) -> str:
    flat = unicodedata.normalize("NFD", title.lower().replace("đ", "d"))
    slug = re.sub(r"[^a-z0-9]+", "-", flat.encode("ascii", "ignore").decode())
    return f"i{number:02d}-{slug.strip('-')[:40]}".strip("-")


def _text(idea: Idea) -> str:
    return f"{idea.title}. {idea.hook} {idea.narrative_concept}"


def text_similarity(texts: list[str], embed: Embed | None = None) -> np.ndarray:
    """TF-IDF cosine over content syllables and their pairs, 0 to 1.

    Pairs matter because most Vietnamese words are two syllables. Words shared by
    the whole set, such as the topic itself, weigh little.
    """
    documents = []
    for text in texts:
        found = tokens(text)
        documents.append(Counter(found + [f"{a} {b}" for a, b in zip(found, found[1:])]))
    index = {t: i for i, t in enumerate(dict.fromkeys(t for d in documents for t in d))}
    matrix = np.zeros((len(texts), max(1, len(index))))
    for row, document in enumerate(documents):
        for term, count in document.items():
            matrix[row, index[term]] = 1 + math.log(count)
    seen = (matrix > 0).sum(axis=0)
    matrix *= np.log((1 + len(texts)) / (1 + seen)) + 1
    matrix /= np.maximum(np.linalg.norm(matrix, axis=1, keepdims=True), 1e-9)
    result = matrix @ matrix.T
    if embed and texts:
        vectors = np.asarray(embed(texts), dtype=float)
        if vectors.ndim != 2 or len(vectors) != len(texts):
            raise ValueError("embed must return one vector per text")
        vectors /= np.maximum(np.linalg.norm(vectors, axis=1, keepdims=True), 1e-9)
        close = (vectors @ vectors.T - EMBED_FLOOR) / (1 - EMBED_FLOOR)
        result = np.maximum(result, close)
    return np.clip(result, 0, 1)


def _structure(idea: Idea) -> Structure | None:
    return getattr(idea, "structure", None)


def _pairs(ideas: Sequence[Idea], same: Callable[[Idea, Idea], bool]) -> np.ndarray:
    return np.array([[float(same(a, b)) for b in ideas] for a in ideas])


def _alike(ideas: Sequence[Idea]) -> tuple[np.ndarray, np.ndarray]:
    formats = _pairs(ideas, lambda a, b: a.format == b.format)
    structures = _pairs(
        ideas, lambda a, b: _structure(a) is not None and _structure(a) == _structure(b)
    )
    return formats, structures


def dedupe(
    ideas: Sequence[Idea], *, avoid: Sequence[Idea] = (), embed: Embed | None = None,
    threshold: float = SAME,
) -> list[Idea]:
    """Drop ideas that tell the same video as a better, earlier or avoided one."""
    ranked = sorted(ideas, key=lambda i: -(i.score or 0))
    everything = [*avoid, *ranked]
    if not ranked:
        return []
    formats, structures = _alike(everything)
    likeness = (
        text_similarity([_text(i) for i in everything], embed)
        + 0.08 * formats + 0.08 * structures
    )
    kept = list(range(len(avoid)))
    for i in range(len(avoid), len(everything)):
        if all(likeness[i, j] < threshold for j in kept):
            kept.append(i)
    chosen = {id(everything[i]) for i in kept[len(avoid):]}
    return [i for i in ideas if id(i) in chosen]


def select(
    ideas: Sequence[Idea], count: int, *, embed: Embed | None = None, quality: float = 0.5
) -> list[Idea]:
    """Maximal marginal relevance: strong ideas unlike those already chosen.

    ``quality`` weighs the score against difference. No format takes more than a
    third of the set while another format is available.
    """
    if not ideas:
        return []
    feelings = [set(tokens(i.emotional_goal)) for i in ideas]
    feeling = np.array([
        [len(a & b) / len(a | b) if a | b else 0.0 for b in feelings] for a in feelings
    ])
    formats, structures = _alike(ideas)
    likeness = (
        0.4 * text_similarity([_text(i) for i in ideas], embed)
        + 0.25 * formats + 0.2 * structures + 0.15 * feeling
    )
    worth = np.array([(50 if i.score is None else i.score) / 100 for i in ideas])
    limit = max(1, math.ceil(count / 3))
    chosen: list[int] = []
    while len(chosen) < min(count, len(ideas)):
        left = [i for i in range(len(ideas)) if i not in chosen]
        used = Counter(ideas[i].format for i in chosen)
        left = [i for i in left if used[ideas[i].format] < limit] or left
        chosen.append(max(left, key=lambda i: (
            quality * worth[i]
            - (1 - quality) * (max(likeness[i, j] for j in chosen) if chosen else 0)
        )))
    return [ideas[i] for i in chosen]


def generate(
    request: CreativeRequest, research: Research, ledger: list[Cost], *,
    avoid: Sequence[Idea] = (), embed: Embed | None = None,
) -> list[Concept]:
    """20 to 50 usable, distinct concepts, asked for in rounds of ten."""
    target = min(50, max(20, request.count * 4))
    allowed = prompts.methods(request)
    facts = {f.id for f in research.facts}
    pool: list[Concept] = []
    number = 0
    for batch in range(1, math.ceil(target / BATCH) + 3):
        if len(pool) >= target:
            break
        taken = [
            {"title": i.title, "format": i.format.value, "feeling": i.emotional_goal}
            for i in (*avoid, *pool)
        ]
        answer = llm.ask(
            "ideas",
            prompts.ideas(request, research, amount=BATCH, taken=taken, batch=batch),
            Drafts, request=request, ledger=ledger,
        )
        for draft in answer.ideas:
            number += 1
            fields = draft.model_dump(exclude={"animal_in_distress", "fact_ids"})
            concept = Concept(
                **fields, id=_ident(number, draft.title), duration=request.duration,
                fact_ids=[f for f in dict.fromkeys(draft.fact_ids) if f in facts],
            )
            if draft.animal_in_distress or animal_in_distress(concept):
                logger.info(f"idea dropped, animal in distress: {draft.title}")
            elif draft.method not in allowed:
                logger.info(f"idea dropped, {draft.method.value} unavailable: {draft.title}")
            else:
                pool.append(concept)
        pool = dedupe(pool, avoid=avoid, embed=embed)
    return pool[:target]


def judge(
    request: CreativeRequest, concepts: Sequence[Concept], ledger: list[Cost]
) -> list[Concept]:
    """The same concepts with a 0-100 score from the critic model."""
    expected = {c.id for c in concepts}

    def complete(answer: Judgements):
        ids = [s.id for s in answer.scores]
        if set(ids) != expected or len(ids) != len(expected):
            raise ValueError(
                f"Score every id exactly once. Missing: {sorted(expected - set(ids))}. "
                f"Unknown: {sorted(set(ids) - expected)}."
            )

    rows = [
        c.model_dump(mode="json", exclude={"score", "estimated_cost_usd", "duration"})
        for c in concepts
    ]
    answer = llm.ask(
        "critic", prompts.judge(request, rows), Judgements,
        request=request, ledger=ledger, check=complete,
    )
    scores = {
        s.id: round(sum(getattr(s, k) * w for k, w in WEIGHTS.items()), 1)
        for s in answer.scores
    }
    return [c.model_copy(update={"score": scores[c.id]}) for c in concepts]


def choose(
    request: CreativeRequest, research: Research, ledger: list[Cost], *,
    avoid: Sequence[Idea] = (), embed: Embed | None = None,
) -> list[Concept]:
    pool = generate(request, research, ledger, avoid=avoid, embed=embed)
    if not pool:
        raise llm.AnswerError("ideas: no usable idea survived the checks")
    if len(pool) < request.count:
        logger.warning(f"only {len(pool)} distinct ideas for {request.count} videos")
    return select(judge(request, pool, ledger), request.count, embed=embed)
