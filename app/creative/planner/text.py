"""Language helpers that need no model: tokens, spoken numbers, speaking time."""

from __future__ import annotations

import re
import unicodedata

DIGITS = "không một hai ba bốn năm sáu bảy tám chín".split()
NUMBER = r"\d+(?:[.,]\d+)*"

# "hoà" and "hòa" are the same syllable. Keep the older placement.
_TONES = {
    pair[0]: pair[1]
    for pair in (
        "oà òa", "oá óa", "oả ỏa", "oã õa", "oạ ọa", "oè òe", "oé óe", "oẻ ỏe",
        "oẽ õe", "oẹ ọe", "uỳ ùy", "uý úy", "uỷ ủy", "uỹ ũy", "uỵ ụy",
    )
    for pair in [pair.split()]
}
_TONE = re.compile(rf"(?<!q)({'|'.join(_TONES)})\b")

STOP = set(
    "là và của một những các cho với thì mà có được trong ở này đó kia khi sẽ đã đang "
    "rất gì sao nào thế như nếu bạn chúng ta tôi mình ra vào lên xuống từ đến về cũng "
    "chỉ còn lại bị người ấy hay hoặc rồi vậy điều cái chiếc con chuyện "
    "the a an and of to in on is are was be it this that what if you your we our how "
    "why when with for from would will by at as i".split()
)
# Folding only the synonyms that make paraphrased short-video titles look new.
_SYNONYMS = [
    (re.compile(rf"\b(?:{pattern})\b"), target)
    for pattern, target in (
        ("địa cầu|quả đất|hành tinh xanh|hành tinh của chúng ta", "trái đất"),
        ("ngừng lại|dừng lại|đứng yên|ngưng|ngừng", "dừng"),
        ("bỗng nhiên|bỗng dưng|đột nhiên|đột ngột|bất ngờ|bất thình lình", "bỗng"),
        ("tự quay|xoay", "quay"),
        ("đại dương|biển cả", "biển"),
        ("khổng lồ|to lớn|vĩ đại|to", "lớn"),
        ("xảy ra|diễn ra", "xảy_ra"),
    )
]


def normal(text: str) -> str:
    text = " ".join(unicodedata.normalize("NFC", text).casefold().split())
    return _TONE.sub(lambda m: _TONES[m[1]], text)


def words(text: str) -> list[str]:
    return re.findall(r"[^\W_]+", normal(text))


def tokens(text: str) -> list[str]:
    """Content words for similarity, with synonyms folded."""
    text = re.sub(r"(?<=\d)[.,](?=\d{3}\b)", "", normal(text))
    for pattern, target in _SYNONYMS:
        text = pattern.sub(target, text)
    return [w for w in re.findall(r"\w+", text) if w not in STOP]


def sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?…])\s+", text) if re.search(r"\w", s)]


# --- Vietnamese numbers -----------------------------------------------------


def _triple(n: int, full: bool) -> list[str]:
    hundreds, tens, ones = n // 100, n // 10 % 10, n % 10
    out = [DIGITS[hundreds], "trăm"] if hundreds or full else []
    if tens == 0:
        if ones:
            out += (["linh"] if out else []) + [DIGITS[ones]]
    elif tens == 1:
        out += ["mười"] + ([] if not ones else ["lăm" if ones == 5 else DIGITS[ones]])
    else:
        out += [DIGITS[tens], "mươi"]
        if ones:
            out.append({1: "mốt", 4: "tư", 5: "lăm"}.get(ones, DIGITS[ones]))
    return out


def vi_number(n: int) -> str:
    """1969 -> một nghìn chín trăm sáu mươi chín."""
    if n < 0:
        return "âm " + vi_number(-n)
    if n == 0:
        return DIGITS[0]

    def read(value, full):
        if value >= 10**9:
            head, rest = divmod(value, 10**9)
            return read(head, full) + ["tỷ"] + (read(rest, True) if rest else [])
        out = []
        for size, name in ((10**6, "triệu"), (1000, "nghìn"), (1, "")):
            part, value = divmod(value, size)
            if part:
                out += _triple(part, full or bool(out)) + ([name] if name else [])
        return out

    return " ".join(read(n, False))


def vi_numeral(raw: str, *, comma_thousands: bool = False) -> str | None:
    """Spoken form of a written number, or None when it can be read two ways.

    Vietnamese writes 1.670 for a thousand and 1,5 for a fraction, but models
    often write 1,670 the English way, so a single comma group is ambiguous.
    """
    groups = re.split(r"[.,]", raw)
    marks = re.findall(r"[.,]", raw)
    if len(raw) > 18:
        return None
    if not marks:
        if len(raw) > 1 and raw[0] == "0":
            return " ".join(DIGITS[int(c)] for c in raw)
        return vi_number(int(raw))

    def thousands(parts):
        return (
            len(parts[0]) <= 3
            and parts[0][0] != "0"
            and all(len(p) == 3 for p in parts[1:])
        )

    if len(set(marks)) == 1 and thousands(groups):
        if marks == [","] and not comma_thousands:
            return None
        return vi_number(int("".join(groups)))
    head, tail = groups[:-1], groups[-1]
    if len(head) > 1 and (
        not thousands(head) or len(set(marks[:-1])) > 1 or marks[-1] == marks[0]
    ):
        return None
    fraction = (
        " ".join(DIGITS[int(c)] for c in tail)
        if tail[0] == "0" or len(tail) > 2
        else vi_number(int(tail))
    )
    return f"{vi_number(int(''.join(head)))} phẩy {fraction}"


_UNITS = {
    "vi": {
        "km/h": "ki lô mét trên giờ", "km/s": "ki lô mét trên giây",
        "m/s²": "mét trên giây bình phương", "m/s": "mét trên giây",
        "km²": "ki lô mét vuông", "km2": "ki lô mét vuông", "km³": "ki lô mét khối",
        "m²": "mét vuông", "m2": "mét vuông", "m³": "mét khối", "m3": "mét khối",
        "km": "ki lô mét", "cm": "xen ti mét", "mm": "mi li mét", "nm": "na nô mét",
        "kg": "ki lô gam", "mg": "mi li gam", "ml": "mi li lít", "kWh": "ki lô oát giờ",
        "kW": "ki lô oát", "MW": "mê ga oát", "Hz": "héc", "°C": "độ C", "°F": "độ F",
        "ºC": "độ C", "°": "độ", "%": "phần trăm", "m": "mét", "g": "gam", "l": "lít",
        "s": "giây", "h": "giờ", "W": "oát", "V": "vôn", "$": "đô la",
        "USD": "đô la", "VND": "đồng", "đ": "đồng", "€": "ơ rô",
    },
    "en": {
        "km/h": "kilometers per hour", "km/s": "kilometers per second",
        "mph": "miles per hour", "m/s²": "meters per second squared",
        "m/s": "meters per second", "km²": "square kilometers", "m²": "square meters",
        "km³": "cubic kilometers", "m³": "cubic meters", "km": "kilometers",
        "cm": "centimeters", "mm": "millimeters", "nm": "nanometers", "kg": "kilograms",
        "°C": "degrees Celsius", "°F": "degrees Fahrenheit", "°": "degrees",
        "%": "percent", "Hz": "hertz", "kW": "kilowatts",
    },
}
# Only units that cannot be mistaken for a word or a letter stand alone.
_BARE = {"km/h", "km/s", "m/s", "km²", "km³", "m²", "m³", "km", "cm", "mm", "kg", "mph"}
_SHORT = {
    "vi": {"TP.HCM": "Thành phố Hồ Chí Minh", "TP. HCM": "Thành phố Hồ Chí Minh",
           "TPHCM": "Thành phố Hồ Chí Minh", "v.v.": "vân vân", "VD:": "ví dụ"},
    "en": {"e.g.": "for example", "i.e.": "that is", "etc.": "and so on"},
}
# Suggested in an issue, not applied: captions would show the respelling.
SPELLED = {
    "NASA": "na sa", "ADN": "a đê en", "DNA": "đi en ây", "AI": "ây ai",
    "GPS": "gi pi ét", "UFO": "u ép ô", "CO2": "xê ô hai", "H2O": "hát hai ô",
}


def _alternatives(keys) -> str:
    return "|".join(re.escape(k) for k in sorted(keys, key=len, reverse=True))


def speakable(text: str, language: str, *, comma_thousands: bool = False) -> str:
    """Write numbers and units the way a voice should read them.

    Anything ambiguous is left as it is, so checks.pronunciation reports it.
    """
    text = unicodedata.normalize("NFC", text)
    units = _UNITS[language]
    unit = rf"(?:\s?(?P<unit>{_alternatives(units)})(?![\w²³/%°]))?"
    for short, full in _SHORT[language].items():
        text = re.sub(rf"(?<!\w){re.escape(short)}(?!\w)", full, text)
    text = re.sub(  # 1 000 000 -> 1000000
        r"(?<![\w.,])\d{1,3}(?:[ \u00a0\u202f]\d{3})+(?![\d.,])",
        lambda m: re.sub(r"\s", "", m[0]), text,
    )
    if language == "vi":
        def say(raw):
            return vi_numeral(raw, comma_thousands=comma_thousands)

        def money(m):
            number = say(m["n"])
            return f"{number}{m['scale'] or ''} đô la" if number else m[0]

        def span(m):
            a, b = say(m["a"]), say(m["b"])
            tail = f" {units[m['unit']]}" if m["unit"] else ""
            return f"{a} đến {b}{tail}" if a and b else m[0]

        def fraction(m):
            a, b = int(m[1]), int(m[2])
            if not 0 < a < b <= 10:
                return m[0]
            return f"{vi_number(a)} phần {'tư' if b == 4 else vi_number(b)}"

        def single(m):
            number = say(m["n"])
            if not number:
                return m[0]
            tail = f" {units[m['unit']]}" if m["unit"] else ""
            return f"{'âm ' if m['minus'] else ''}{number}{tail}"

        edge, end = r"(?<![\w.,/\-–−])", r"(?![\w/]|[.,\-–−]\d)"
        text = re.sub(
            rf"\$(?P<n>{NUMBER})(?P<scale>\s(?:nghìn|triệu|tỷ|tỉ))?(?!\w)", money, text
        )
        text = re.sub(
            rf"{edge}(?P<a>{NUMBER})\s?[-–−]\s?(?P<b>{NUMBER}){unit}{end}", span, text
        )
        text = re.sub(rf"{edge}(\d+)/(\d+){end}", fraction, text)
        text = re.sub(
            rf"(?<![\w.,/])(?<!\d[-–−])(?P<minus>(?<!\w)[-−])?(?P<n>{NUMBER}){unit}{end}",
            single, text,
        )
        text = re.sub(r"(?<=\w)\s?%", " phần trăm", text)
    else:
        text = re.sub(
            rf"(?<!\w)(?P<n>{NUMBER}){unit}(?!\w)",
            lambda m: f"{m['n']} {units[m['unit']]}" if m["unit"] else m[0],
            text,
        )
    bare = _alternatives(_BARE & units.keys())
    return re.sub(rf"(?<![\w/])(?:{bare})(?![\w²³/])", lambda m: units[m[0]], text)


# --- Speaking time ----------------------------------------------------------

# Vietnamese: syllables per second and pause per sentence that vn/review.py fits
# to its own voice. English: ordinary narration, about 155 words a minute.
RATE = {"vi": 5.15, "en": 2.6}
PAUSE = 0.31


def units_spoken(text: str, language: str) -> int:
    """Vietnamese syllables (one written word each) or English words."""
    total = 0
    for word in re.findall(r"[^\W_]+", speakable(text, language, comma_thousands=True)):
        spelled = word.isdigit() or (word.isascii() and word.isupper())
        total += len(word) if spelled else 1
    return total


def speaking_seconds(text: str, language: str) -> float:
    spoken = units_spoken(text, language)
    return round(spoken / RATE[language] + PAUSE * len(sentences(text)), 2)


def word_budget(duration: float, language: str) -> int:
    """Words that leave a tenth of the video, plus pauses, without speech."""
    pauses = PAUSE * duration / 4
    return round((duration * 0.9 - pauses) * RATE[language])


# --- Figures ----------------------------------------------------------------

_MAGNITUDE = {
    "vi": set("mươi trăm nghìn ngàn vạn triệu tỷ tỉ".split()),
    "en": set("hundred hundreds thousand thousands million millions billion billions "
              "trillion percent".split()),
}
_NUMERAL = {
    "vi": set(DIGITS) | _MAGNITUDE["vi"]
    | set("mười mốt tư lăm linh lẻ phẩy phần hàng vài mấy".split()),
    "en": set("one two three four five six seven eight nine ten eleven twelve thirteen "
              "fourteen fifteen sixteen seventeen eighteen nineteen twenty thirty forty "
              "fifty sixty seventy eighty ninety point several".split())
    | _MAGNITUDE["en"],
}
_SIZE = {
    "vi": set("mét ki xen mi độ tấn gam lít lần giây phút giờ ngày tuần tháng năm".split()),
    "en": set("meters metres kilometers kilometres miles feet degrees tons tonnes kilograms "
              "times seconds minutes hours days weeks months years".split()),
}


def figures(text: str, language: str) -> list[str]:
    """Quantities stated as fact, in digits or words: "ba trăm", "1,670"."""
    numerals, size, big = _NUMERAL[language], _SIZE[language], _MAGNITUDE[language]
    parts = re.findall(rf"{NUMBER}|[^\W\d_]+|[^\w\s]", normal(speakable(text, language)))
    found, run = [], []

    def close(after):
        run_, unit = list(run), after in size
        run.clear()
        if language == "vi" and run_:
            # "năm" is both five and year; a numeral decides which one it is.
            if len(run_) > 1 and run_[-1] == "năm" and run_[-2] not in {
                "linh", "lẻ", "phẩy", "phần"
            }:
                run_, unit = run_[:-1], True
            while len(run_) > 1 and run_[0] in {"năm", "không"} and run_[1] not in (
                big | {"phẩy", "phần"}
            ):
                run_ = run_[1:]
        if not run_:
            return
        magnitude = len(run_) > 1 and (
            big & set(run_[1:]) or "phần" in run_[1:-1] or run_[0] == "mười"
        )
        single = unit and run_ not in (["một"], ["one"], ["mấy"], ["vài"], ["several"])
        if magnitude or single:
            found.append(" ".join(run_))

    for part in parts:
        if part[0].isdigit():
            close("")
            found.append(part)
        elif part in numerals:
            run.append(part)
        else:
            close(part)
    close("")
    return found
