"""Character bibles, and checks that shots do not contradict them."""

from __future__ import annotations

import re
import unicodedata
from typing import Any

from app.creative.contracts import Character, Issue, Shot, Storyboard

# Spelling to colour family. Vietnamese "xanh" alone may be blue or green.
COLOURS = {
    "red": "red", "crimson": "red", "scarlet": "red", "đỏ": "red",
    "blue": "blue", "navy": "blue", "xanh dương": "blue", "xanh lam": "blue",
    "xanh nước biển": "blue", "green": "green", "xanh lá": "green",
    "xanh lục": "green", "xanh": "blue|green", "yellow": "yellow",
    "gold": "yellow", "golden": "yellow", "vàng": "yellow", "orange": "orange",
    "màu cam": "orange", "purple": "purple", "violet": "purple", "tím": "purple",
    "white": "white", "trắng": "white", "black": "black", "đen": "black",
    "pink": "pink", "hồng": "pink", "brown": "brown", "nâu": "brown",
    "grey": "grey", "gray": "grey", "xám": "grey",
}
_COLOUR = "|".join(sorted(map(re.escape, COLOURS), key=len, reverse=True))
_VIETNAMESE = set("ăâđêôơưáàảãạắằẳẵặấầẩẫậéèẻẽẹếềểễệíìỉĩịóòỏõọốồổỗộớờởỡợúùủũụứừửữựýỳỷỹỵ")
_STOP = {
    "a", "an", "the", "and", "with", "of", "in", "on", "at", "to", "his", "her",
    "its", "their", "màu", "một", "cái", "chiếc", "và", "có", "với", "là",
    "is", "are", "by", "from", "into",
}


def normal(text: str) -> str:
    return unicodedata.normalize("NFC", text).lower()


def coloured(text: str) -> dict[str, set[str]]:
    """Things given a colour in the text: "red scarf", "khăn đỏ"."""
    found: dict[str, set[str]] = {}
    for part in re.split(r"[.,;:()\n]|\band\b|\bvà\b|\bwith\b", normal(text)):
        for match in re.finditer(rf"\b({_COLOUR})\b", part):
            families = set(COLOURS[match[1]].split("|"))
            if set(match[1]) & _VIETNAMESE or match[1].startswith("xanh"):
                words = [w for w in re.findall(r"\w+", part[: match.start()]) if w != "màu"]
                nouns = words[-1:]
            else:
                after = re.findall(r"\w+", part[match.end():])
                nouns = []
                for word in after[:3]:
                    if word in _STOP or word in COLOURS:
                        break
                    nouns.append(word)
                    if len(nouns) == 2:
                        break
            for noun in nouns:
                if noun not in _STOP:
                    found.setdefault(noun, set()).update(families)
    return found


def _missing(text: str, item: str) -> bool:
    """The text says the item is gone: "without his hat", "không đội mũ"."""
    head = re.escape(item)
    return bool(re.search(
        rf"\b(?:without|no|loses|lost|missing|không|mất|bỏ|chẳng)\s+(?:\w+\s+){{0,2}}{head}\b",
        normal(text),
    ))


def _heads(item: str) -> list[str]:
    """Words that name an accessory: last in English, first in Vietnamese."""
    words = [
        w for w in re.findall(r"\w+", normal(item)) if w not in _STOP and w not in COLOURS
    ]
    if not words:
        return []
    return [words[0] if set(normal(item)) & _VIETNAMESE else words[-1]]


def build(**fields: Any) -> Character:
    """A validated bible, or ValueError listing what is missing or vague."""
    character = Character.model_validate(fields)
    if problems := [i for i in validate(character) if i.severity == "blocker"]:
        raise ValueError("; ".join(f"{i.where}: {i.problem}" for i in problems))
    return character


def validate(character: Character) -> list[Issue]:
    issues = []

    def add(severity, problem, fix):
        issues.append(Issue(
            where=f"character {character.id}", severity=severity, problem=problem, fix=fix
        ))

    palette = [c.lower() for c in character.palette]
    if len(set(palette)) != len(palette):
        add("minor", "The palette repeats a colour", "List each colour once")
    if not character.expressions:
        add("major", "No expressions are defined", "Name the faces the story needs")
    if not character.poses:
        add("major", "No poses are defined", "Name the poses the shots use")
    for name in ("appearance", "proportions", "face", "locomotion"):
        if len(getattr(character, name).split()) < 3:
            add("major", f"{name} is too vague to redraw the same way",
                f"Describe {name} with measurable detail")
    own = [coloured(t) for t in (
        character.appearance, character.costume, character.face, *character.accessories
    )]
    for noun in sorted({n for found in own for n in found}):
        sets = [found[noun] for found in own if noun in found]
        if len(sets) > 1 and not set.intersection(*sets):
            add("blocker", f"The bible gives {noun} different colours", "Keep one")
    return issues


def merge_params(character: Character, params: dict, accepted: set[str]) -> dict:
    """Shot params plus the character's fixed look, for fields the kit accepts."""
    fixed = {k: v for k, v in character.kit_params.items() if k in accepted}
    return {**params, **fixed}


def _shot_issues(shot: Shot, character: Character) -> list[Issue]:
    issues = []

    def add(severity, problem, fix):
        issues.append(Issue(where=shot.id, severity=severity, problem=problem, fix=fix))

    for key, value in character.kit_params.items():
        if key in shot.params and shot.params[key] != value:
            add("blocker", f"params.{key} is {shot.params[key]!r} but {character.name} "
                f"always has {value!r}", "Use the value from the character bible")
    # Colours are only attributable when the character is alone in the shot.
    if len(shot.character_ids) == 1:
        text = ". ".join((shot.visual, shot.subject, shot.action, shot.pose))
        planned = " . ".join(shot.continuity)
        bible: dict[str, set[str]] = {}
        for source in (character.appearance, character.costume, character.face,
                       *character.accessories):
            for noun, colours in coloured(source).items():
                bible.setdefault(noun, set()).update(colours)
        stated = coloured(planned)
        for noun, colours in coloured(text).items():
            if noun not in bible or colours & bible[noun] or colours & stated.get(noun, set()):
                continue
            add("major", f"{noun} is {'/'.join(sorted(colours))} here but "
                f"{'/'.join(sorted(bible[noun]))} in {character.name}'s bible",
                "Match the bible, or state the change in continuity")
        for item in character.accessories:
            for head in _heads(item):
                if _missing(text, head) and not _missing(planned, head):
                    add("major", f"{character.name} is missing the {item}",
                        "Keep the accessory, or state the change in continuity")
    if shot.pose and character.poses and len(shot.character_ids) == 1:
        if shot.pose not in character.poses:
            add("major", f"Pose {shot.pose!r} is not in {character.name}'s bible",
                f"Use one of {', '.join(character.poses)}, or add the pose")
    return issues


def continuity(board: Storyboard) -> list[Issue]:
    """Every place where a shot contradicts a character bible."""
    bibles = {c.id: c for c in board.characters}
    issues = []
    for shot in board.shots:
        for ident in shot.character_ids:
            issues += _shot_issues(shot, bibles[ident])
        text = normal(f"{shot.subject}. {shot.action}")
        for character in board.characters:
            if character.id in shot.character_ids:
                continue
            if re.search(rf"\b{re.escape(normal(character.name))}\b", text):
                issues.append(Issue(
                    where=shot.id, severity="major",
                    problem=f"{character.name} is on screen but not in character_ids",
                    fix=f"Add {character.id} to character_ids",
                ))
    return issues
