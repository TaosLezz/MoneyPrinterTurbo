"""Align 20 ms CTC events to Vietnamese syllables. Keep ambiguous evidence soft."""

import unicodedata
from .comparison import clean, edits

ONSETS = {
    "ngh": "ŋ",
    "ng": "ŋ",
    "gh": "ɣ",
    "gi": "z",
    "ch": "tʃ",
    "tr": "tʃ",
    "nh": "ɲ",
    "th": "tʰ",
    "kh": "x",
    "ph": "f",
    "qu": "k",
    "c": "k",
    "k": "k",
    "q": "k",
    "đ": "ɗ",
    "d": "z",
    "r": "z",
    "g": "ɣ",
    "s": "s",
    "x": "s",
    "b": "ɓ",
    **{c: c for c in "hlmnptv"},
}
TONES = "\u0300\u0301\u0309\u0303\u0323"
# The multilingual recognizer frequently merges voicing and aspiration.
SWAPS = {
    "k": {"t", "p", "b", "m", "n"},
    "ɗ": {"b", "p", "m", "v", "n"},
    "tʰ": {"p", "b"},
    "x": {"f"},
    "ɣ": {"h", "x"},
    "ɓ": {"d", "t"},
    "m": {"t", "k"},
    "n": {"p", "k"},
    "t": {"k", "ɡ"},
}


def parts(word):
    decomposed = unicodedata.normalize("NFD", word)
    tone = next((c for c in decomposed if c in TONES), "")
    base = unicodedata.normalize(
        "NFC", "".join(c for c in decomposed if c not in TONES)
    )
    onset = next((s for s in ONSETS if base.startswith(s) and len(base) > len(s)), "")
    if base.startswith("gi") and (len(base) == 2 or base[2] not in "aăâeêioôơuưy"):
        return "z", base[1:], tone
    return ONSETS.get(onset, ""), base[len(onset) :], tone


CODAS = {
    "nh": "ɲ",
    "ng": "ŋ",
    "ch": "k",
    "c": "k",
    "m": "m",
    "n": "n",
    "p": "p",
    "t": "t",
}


def rime_parts(rime):
    for spelling, phone in CODAS.items():
        if rime.endswith(spelling):
            return rime[: -len(spelling)], phone
    return rime, ""


def assess(line, stream):
    words = []
    start = True
    for frame, token, p in stream["vi"]:
        if token == "|":
            start = True
        elif start:
            words.append([frame, token, p, frame])
            start = False
        else:
            words[-1][1] += token
            words[-1][3] = frame
    ref = clean(line)
    hyp = [w[1] for w in words]
    mapping = list(range(len(ref)))
    for i, a, b in reversed(edits(ref, hyp)):
        if not a:
            mapping.insert(i, None)
        elif not b:
            del mapping[i]
    flags = []
    uncertain = []
    checked = 0
    penalty = 0
    for i, (frame, word, p, end) in zip(mapping, words, strict=True):
        if i is None:
            continue
        target = ref[i]
        a, r, tone = parts(target)
        b, s, other = parts(word)
        if not r or r[0] not in "aăâeêioôơuưy":
            continue
        near = [x for x in stream["ipa"] if -2 <= x[0] - frame <= 2]
        _, phone, confidence = min(
            near, key=lambda x: abs(x[0] - frame), default=(0, "", 0)
        )
        checked += 1
        reason = None
        component = "âm đầu"
        if a != b and r == s and p >= 0.65:
            reason = f"{a or '∅'} → {b or '∅'}"
        elif a and a == b and phone in SWAPS.get(a, ()):
            if confidence >= 0.55 or (i == 0 and confidence >= 0.45):
                reason = f"{a} → {phone}"
            else:
                penalty += confidence
        elif (
            a == "k"
            and b == a
            and any(
                0 <= j - frame <= 3 and ph[0] in "aeiouəɔʊɑɛɪ"
                for j, ph, _ in stream["ipa"]
            )
            and not any(
                -3 <= j - frame <= 2 and ph in ("k", "ɡ", "g", "x", "q", "kʰ")
                for j, ph, _ in stream["ipa"]
            )
            and (not near or phone[0] in "aeiouəɔʊɑɛɪ")
        ):
            reason = f"{a} → ∅"
        elif (
            i == 0
            and a in SWAPS
            and a == b
            and not near
            and any(
                2 < j - frame <= 5 and ph[0] in "aeiuoəɔʊɑɛɪ"
                for j, ph, _ in stream["ipa"]
            )
        ):
            reason = f"{a} → ∅"
        elif a == b and (r != s or tone != other):
            nucleus, coda = rime_parts(r)
            decoded, final = rime_parts(s)
            # Coda substitutions require agreement between both acoustic models.
            corroboration = next(
                (
                    x
                    for x in stream["ipa"]
                    if abs(x[0] - end) <= 3 and x[1] == final and x[2] >= 0.75
                ),
                None,
            )
            if (
                nucleus == decoded
                and coda
                and final
                and coda != final
                and corroboration
            ):
                component = "âm cuối"
                frame, phone, confidence = corroboration
                reason = f"{coda} → {final}"
            else:
                uncertain.append(
                    dict(
                        index=i,
                        expected=target,
                        heard=word,
                        ms=frame * 20,
                        component="vần" if r != s else "thanh",
                    )
                )
                penalty += 0.5
        if reason:
            flags.append(
                dict(
                    index=i,
                    expected=target,
                    heard=word,
                    ms=frame * 20,
                    component=component,
                    contrast=reason,
                    ipa=phone,
                    confidence=confidence,
                )
            )
    return dict(
        heard=" ".join(hyp),
        checked=checked,
        flags=flags,
        uncertain=uncertain,
        penalty=round(penalty, 3),
    )


def apply_report(q, stream):
    report = assess(q["expected"], stream)
    q["phones"] = report
    for f in report["flags"]:
        q["reasons"].append(
            f"{f['component'].capitalize()} {f['expected']} ({f['contrast']})"
        )
        q["retry"] = q["review"] = True
