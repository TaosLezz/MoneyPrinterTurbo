"""Vietnamese script comparison. Transcription is evidence, not a pronunciation verdict."""

import re
import unicodedata

_DIGITS = "không một hai ba bốn năm sáu bảy tám chín".split()


def number(n):
    if n < 10:
        return _DIGITS[n]
    if n >= 1000:
        unit, rest = divmod(n, 1000)
        return (
            _DIGITS[unit]
            + " nghìn"
            + (
                (" không trăm" if rest < 100 else "")
                + (" lẻ " if rest < 10 else " ")
                + number(rest)
                if rest
                else ""
            )
        )
    if n >= 100:
        unit, rest = divmod(n, 100)
        return (
            _DIGITS[unit]
            + " trăm"
            + ((" lẻ " if rest < 10 else " ") + number(rest) if rest else "")
        )
    tens, unit = divmod(n, 10)
    prefix = "mười" if tens == 1 else _DIGITS[tens] + " mươi"
    if not unit:
        return prefix
    suffix = "mốt" if unit == 1 and tens > 1 else "lăm" if unit == 5 else _DIGITS[unit]
    return prefix + " " + suffix


def clean(text):
    text = unicodedata.normalize("NFC", text.casefold())
    text = re.sub(r"\b(?:0|[1-9][0-9]{0,3})\b", lambda m: number(int(m[0])), text)
    text = text.replace("%", " phần trăm ")
    return re.findall(r"[^\W_]+", text)


def edits(a, b):
    """Minimum word edits. Keep the positions for the review panel."""
    table = [[0] * (len(b) + 1) for _ in range(len(a) + 1)]
    table[0] = list(range(len(b) + 1))
    for i, left in enumerate(a, 1):
        table[i][0] = i
        for j, right in enumerate(b, 1):
            table[i][j] = min(
                table[i - 1][j - 1] + (left != right),
                table[i - 1][j] + 1,
                table[i][j - 1] + 1,
            )
    i, j = len(a), len(b)
    changes = []
    while i or j:
        if i and j and a[i - 1] == b[j - 1]:
            i -= 1
            j -= 1
            continue
        if i and j and table[i][j] == 1 + table[i - 1][j - 1]:
            i -= 1
            j -= 1
            changes.append((i, a[i], b[j]))
        elif i and table[i][j] == 1 + table[i - 1][j]:
            i -= 1
            changes.append((i, a[i], ""))
        else:
            j -= 1
            changes.append((i, "", b[j]))
    return changes[::-1]


def compare(expected, heard):
    ref, hyp = clean(expected), clean(heard)
    changes = edits(ref, hyp)
    return dict(
        expected=expected,
        heard=heard.strip(),
        words=len(ref),
        errors=len(changes),
        wer=round(len(changes) / max(1, len(ref)), 4),
        differences=[dict(index=i, expected=x, heard=y) for i, x, y in changes],
    )


def _base(word):
    return "".join(
        c for c in unicodedata.normalize("NFD", word) if not unicodedata.combining(c)
    )


def _ambiguous(left, right):
    # Keep accents in WER. Near-homophones alone should not force regeneration.
    if not left or not right:
        return False

    def sound(s):
        return re.sub(r"^tr", "ch", re.sub(r"^s", "x", _base(s)))

    return sound(left) == sound(right)


def decide(primary, secondary, acoustic):
    """Require independent evidence at the same reference position before retrying."""
    changes = primary["differences"]
    confirmed = []
    if secondary:
        for a in changes:
            for b in secondary["differences"]:
                if (a["index"], a["expected"]) != (b["index"], b["expected"]):
                    continue
                x, y, z = a["expected"], a["heard"], b["heard"]
                if _ambiguous(x, y) or _ambiguous(x, z):
                    continue
                # Conflicting single-word substitutions need human review.
                if y == z or (
                    x
                    and y
                    and z
                    and min(len(x), len(y), len(z)) >= 3
                    and (_base(y).endswith(_base(z)) or _base(z).endswith(_base(y)))
                ):
                    confirmed.append(a["index"])
                    break
    severe = (
        secondary
        and min(primary["wer"], secondary["wer"]) >= 0.25
        and min(primary["errors"], secondary["errors"]) >= 2
    )
    reason = list(acoustic)
    if confirmed or severe:
        reason.append("Hai bản chép cùng phát hiện sai khác")
    retry = bool(reason)
    if changes and not retry:
        reason.append("Bản chép khác lời gốc, cần nghe đối chiếu")
    return dict(retry=retry, review=bool(reason), reasons=reason, confirmed=confirmed)
