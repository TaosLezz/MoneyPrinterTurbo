"""Deterministic script checks. No model, no network, same answer every time."""

from __future__ import annotations

import re
from collections.abc import Iterable

from app.creative.contracts import Fact, Issue, Script, Structure
from app.creative.planner.text import (
    SPELLED,
    figures,
    normal,
    sentences,
    speakable,
    speaking_seconds,
    tokens,
    units_spoken,
    words,
)

UNVERIFIED = "UNVERIFIED"
LONG = {"vi": (20, 28), "en": (20, 30)}  # words per sentence: minor, major
HOOK_SECONDS = 4.5

CLICHES = {
    "vi": (
        "chào mừng (?:các )?bạn", "xin chào (?:các|mọi)", "hôm nay (?:chúng ta|mình) sẽ",
        "trong video (?:này|hôm nay)", "bạn có biết", "bạn đã bao giờ tự hỏi",
        "hãy cùng (?:tìm hiểu|khám phá)", "cùng (?:mình )?khám phá", "điều thú vị là",
        "bạn sẽ (?:phải )?(?:bất ngờ|kinh ngạc|sốc)", "không thể tin (?:nổi|được)",
        "đừng quên (?:like|thích|đăng ký|theo dõi|chia sẻ)", "đăng ký kênh",
        "và đó là lý do", "tóm lại", "nói tóm lại", "sự thật là", "thật vậy",
        "như chúng ta đã biết", "có thể nói rằng", "một hành trình đầy", "xem đến cuối",
        "đón xem", "bí ẩn đằng sau", "điều gì sẽ xảy ra nếu",
    ),
    "en": (
        "welcome (?:back )?to", "in this video", "did you know", "have you ever wondered",
        "let s dive in", "buckle up", "you won t believe", "stay tuned", "smash that",
        "don t forget to (?:like|subscribe)", "in conclusion", "at the end of the day",
        "the truth is", "mind blowing", "little did (?:he|she|they) know",
        "watch (?:until|till) the end", "here s the crazy part",
    ),
}
_ANSWERS = {
    "vi": r"\b(?:bởi vì|đó là (?:vì|do)|là (?:vì|do)|câu trả lời là|lý do là|nguyên nhân là)\b",
    "en": r"\b(?:because|the answer is|the reason is|that s why)\b",
}
_ODD = re.compile(r"[%°º$€£/²³×=<>~≈&+@#*_|\\^\[\]{}]|(?<!\w)[−-]\d")
_CAPS = re.compile(r"(?<!\w)[A-Z]{2,}[0-9]*(?!\w)|(?<!\w)(?=\w*\d)(?=\w*[A-Z])\w+")


def issue(where: str, severity: str, problem: str, fix: str) -> Issue:
    return Issue(where=where, severity=severity, problem=problem[:900], fix=fix[:900])


def duration(script: Script, seconds: float) -> list[Issue]:
    text = " ".join(b.narration for b in script.beats).strip()
    if not text or script.structure == Structure.silent:
        return []
    spoken = speaking_seconds(text, script.language)
    if spoken > seconds * 1.02:
        return [issue(
            "script", "major", f"Narration needs about {spoken:.0f} s, the video is "
            f"{seconds:.0f} s.", f"Cut about {round((spoken / seconds - 0.9) * 100)}% of "
            "the words. Drop a detail, do not speak faster.",
        )]
    if spoken < seconds * 0.45:
        return [issue(
            "script", "minor", f"Narration fills only about {spoken:.0f} s of "
            f"{seconds:.0f} s.", "Confirm that the pictures carry the silence, or add one "
            "step to the build.",
        )]
    return []


def pronunciation(where: str, text: str, language: str) -> list[Issue]:
    """Anything a voice may misread. The fix holds the spoken form when known."""
    found = []
    ready = speakable(text, language)
    if ready != text:
        found.append(issue(
            where, "minor", "Numbers or units are written as symbols.", f"Write: {ready}"
        ))
    for word in dict.fromkeys(_CAPS.findall(ready)):
        spelled = SPELLED.get(word) if language == "vi" else None
        found.append(issue(
            where, "minor", f"The voice may misread {word!r}.",
            f"Say {spelled!r} or use the full name." if spelled
            else "Use the full name, or write it as it is spoken.",
        ))
    rest = _CAPS.sub(" ", ready)
    if language == "vi" and (left := re.findall(r"\d[\d.,]*", rest)):
        found.append(issue(
            where, "major", f"Ambiguous number {left[0].rstrip('.,')!r}: a comma is a "
            "decimal mark in Vietnamese and a dot groups thousands.",
            "Write the number in Vietnamese words.",
        ))
    if odd := _ODD.search(rest):
        found.append(issue(
            where, "major", f"The voice cannot read {odd[0]!r}.", "Write it in words."
        ))
    return found


def wording(where: str, text: str, language: str) -> list[Issue]:
    found = []
    soft, hard = LONG[language]
    for sentence in sentences(text):
        n = units_spoken(sentence, language)
        if n > soft:
            found.append(issue(
                where, "major" if n > hard else "minor",
                f"Sentence of {n} words: {sentence[:80]!r}",
                "Split it into two sentences, one idea each.",
            ))
    if len(sentences(text)) > 3:
        found.append(issue(
            where, "minor", "More than three sentences in one beat.",
            "Keep one idea in this beat and move the rest.",
        ))
    flat = " ".join(words(text))
    for pattern in CLICHES[language]:
        if match := re.search(rf"\b{pattern}\b", flat):
            found.append(issue(
                where, "major", f"Template phrase {match[0]!r}.",
                "Delete it and start with the concrete thing on screen.",
            ))
    return found


def language_match(script: Script) -> list[Issue]:
    text = " ".join([script.title, *(b.narration for b in script.beats)])
    letters = [w for w in words(text) if w.isalpha()]
    if re.search(r"[\u3040-\u30ff\u3400-\u9fff\u0400-\u04ff]", text):
        problem = "Contains characters from another script."
    elif len(letters) < 8:
        return []
    else:
        accented = sum(not w.isascii() for w in letters) / len(letters)
        if script.language == "vi" and accented < 0.25:
            problem = "Not Vietnamese, or written without diacritics."
        elif script.language == "en" and accented > 0.25:
            problem = "Not English."
        else:
            return []
    return [issue("script", "blocker", problem, f"Write everything in {script.language}.")]


def overlap(a: str, b: str) -> float:
    """Shared share of the shorter text's content words."""
    x, y = set(tokens(a)), set(tokens(b))
    return len(x & y) / min(len(x), len(y)) if min(len(x), len(y)) >= 3 else 0.0


def repetition(script: Script) -> list[Issue]:
    rows = [
        (beat, i, sentence)
        for i, beat in enumerate(script.beats)
        for sentence in sentences(beat.narration)
    ]
    found = []
    for n, (beat, i, sentence) in enumerate(rows):
        for earlier, j, other in rows[:n]:
            # A loop is supposed to land on its opening line again.
            if beat.purpose == "loop" and j == 0 and i == len(script.beats) - 1:
                continue
            same = words(sentence) == words(other)
            if same or overlap(sentence, other) >= 0.75:
                found.append(issue(
                    beat.id, "major" if same else "minor",
                    f"Repeats {earlier.id}: {other[:80]!r}",
                    "Replace it with the next new fact or consequence, or cut it.",
                ))
                break
    return found


def hook(script: Script) -> list[Issue]:
    first = script.beats[0]
    opening = first.narration.strip()
    if not opening:
        return []
    found = []
    seconds = speaking_seconds(opening, script.language)
    if seconds > HOOK_SECONDS:
        found.append(issue(
            first.id, "minor", f"The hook takes about {seconds:.1f} s to say.",
            f"Get it under {HOOK_SECONDS} s.",
        ))
    if match := re.search(_ANSWERS[script.language], " ".join(words(opening))):
        found.append(issue(
            first.id, "major", f"The hook explains itself ({match[0]!r}).",
            "Open the question only. Move the reason to the reveal.",
        ))
    ending = [b for b in script.beats[1:] if b.purpose in ("reveal", "payoff")]
    if ending and script.structure != Structure.perfect_loop:
        known = set(tokens(script.title))
        answer = set(tokens(ending[-1].narration)) - known
        told = answer & set(tokens(opening))
        if len(told) >= 3 and len(told) / len(answer) >= 0.5:
            found.append(issue(
                first.id, "major", "The hook already gives away the ending: "
                + ", ".join(sorted(told)), "Hold back what the last beat reveals.",
            ))
    return found


def sourcing(script: Script, facts: Iterable[Fact]) -> list[Issue]:
    known = {f.id: f for f in facts}
    found, used = [], {}
    for beat in script.beats:
        if missing := [i for i in beat.fact_ids if i not in known]:
            found.append(issue(
                beat.id, "blocker", f"Unknown fact ids {missing}.",
                "Cite only ids from the research, or remove the claim.",
            ))
        cited = [known[i] for i in beat.fact_ids if i in known]
        used.update({f.id: f for f in cited})
        numbers = figures(beat.narration, script.language)
        if numbers and not cited:
            found.append(issue(
                beat.id, "major", f"Figure without a source: {', '.join(numbers)}.",
                "Add the fact_id that supports it, or remove the figure.",
            ))
        elif numbers:
            claims = " | ".join(
                normal(speakable(f.claim, script.language, comma_thousands=True))
                for f in cited
            )
            if wrong := [n for n in numbers if n not in claims]:
                found.append(issue(
                    beat.id, "minor", f"Not in the cited facts: {', '.join(wrong)}.",
                    "Use the figure of the fact. If it is rounded, say 'about'.",
                ))
    if doubtful := [i for i, f in used.items() if f.check.startswith(UNVERIFIED)]:
        found.append(issue(
            "script", "minor", f"Facts nobody has checked: {', '.join(doubtful)}.",
            "Open a source for each before publishing.",
        ))
    return found


def sameness(script: Script, earlier_hooks: Iterable[str]) -> list[Issue]:
    """Openings that would make the channel look produced from one template."""
    opening = script.beats[0].narration or script.hooks[script.selected_hook]
    for other in earlier_hooks:
        start = words(opening)[:4]
        if overlap(opening, other) >= 0.7 or (len(start) == 4 and start == words(other)[:4]):
            return [issue(
                script.beats[0].id, "major", f"Opens like another video: {other[:80]!r}",
                "Open with a different kind of moment, not other words.",
            )]
    return []


def check(
    script: Script,
    *,
    duration_seconds: float,
    facts: Iterable[Fact] = (),
    earlier_hooks: Iterable[str] = (),
) -> list[Issue]:
    """Every deterministic finding for a script, worst first."""
    found = language_match(script)
    if script.structure == Structure.silent and any(b.narration for b in script.beats):
        found.append(issue(
            "script", "major", "A silent script has narration.",
            "Tell it with action, or choose another structure.",
        ))
    found += duration(script, duration_seconds)
    for beat in script.beats:
        if beat.narration.strip():
            found += pronunciation(beat.id, beat.narration, script.language)
            found += wording(beat.id, beat.narration, script.language)
    found += hook(script) + repetition(script) + sourcing(script, facts)
    found += sameness(script, earlier_hooks)
    order = {"blocker": 0, "major": 1, "minor": 2}
    return sorted(found, key=lambda i: order[i.severity])
