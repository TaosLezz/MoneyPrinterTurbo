"""Display-ready names for voices: language, region, gender code and friendly Edge names.

Only what a provider states is shown. A code that is not in the small tables below is
returned as the provider wrote it, never guessed. Vietnamese is the default; English
is returned next to it for the interface switch.
"""

from __future__ import annotations

import re

LANGUAGE_NAMES: dict[str, tuple[str, str]] = {
    "vi": ("Tiếng Việt", "Vietnamese"),
    "en": ("Tiếng Anh", "English"),
    "zh": ("Tiếng Trung", "Chinese"),
    "ja": ("Tiếng Nhật", "Japanese"),
    "ko": ("Tiếng Hàn", "Korean"),
    "fr": ("Tiếng Pháp", "French"),
    "de": ("Tiếng Đức", "German"),
    "es": ("Tiếng Tây Ban Nha", "Spanish"),
    "it": ("Tiếng Ý", "Italian"),
    "pt": ("Tiếng Bồ Đào Nha", "Portuguese"),
    "ru": ("Tiếng Nga", "Russian"),
    "th": ("Tiếng Thái", "Thai"),
    "id": ("Tiếng Indonesia", "Indonesian"),
    "hi": ("Tiếng Hindi", "Hindi"),
    "ar": ("Tiếng Ả Rập", "Arabic"),
}

REGION_NAMES: dict[str, tuple[str, str]] = {
    "VN": ("Việt Nam", "Vietnam"),
    "US": ("Hoa Kỳ", "United States"),
    "GB": ("Anh", "United Kingdom"),
    "AU": ("Úc", "Australia"),
    "CN": ("Trung Quốc", "China"),
    "TW": ("Đài Loan", "Taiwan"),
    "HK": ("Hồng Kông", "Hong Kong"),
    "JP": ("Nhật Bản", "Japan"),
    "KR": ("Hàn Quốc", "South Korea"),
    "FR": ("Pháp", "France"),
    "DE": ("Đức", "Germany"),
    "ES": ("Tây Ban Nha", "Spain"),
    "IT": ("Ý", "Italy"),
    "BR": ("Brazil", "Brazil"),
    "IN": ("Ấn Độ", "India"),
    "TH": ("Thái Lan", "Thailand"),
    "ID": ("Indonesia", "Indonesia"),
}

# Friendly names for Edge (Azure neural) voices whose ids carry a person's name.
EDGE_FRIENDLY_NAMES: dict[str, str] = {
    "vi-VN-HoaiMyNeural": "Hoài My",
    "vi-VN-NamMinhNeural": "Nam Minh",
}

GENDER_CODES = {
    "female": "female", "f": "female", "woman": "female", "nữ": "female", "nu": "female",
    "male": "male", "m": "male", "man": "male", "nam": "male",
    "neutral": "neutral", "non-binary": "neutral", "trung tính": "neutral",
}


def gender_code(raw: object) -> str | None:
    """`Female` → `female`. Only values the provider states; anything else is None."""
    if not isinstance(raw, str):
        return None
    return GENDER_CODES.get(raw.strip().lower())


def split_locale(locale: str | None) -> tuple[str | None, str | None]:
    """`vi-VN` → (`vi`, `VN`). Only the first two parts; longer tags keep their language only."""
    if not locale:
        return None, None
    parts = re.split(r"[-_]", locale.strip())
    language = parts[0].lower() if parts and parts[0] else None
    region = parts[1].upper() if len(parts) > 1 and len(parts[1]) == 2 and parts[1].isalpha() else None
    return language, region


def language_names(language: str | None) -> tuple[str | None, str | None]:
    if not language:
        return None, None
    names = LANGUAGE_NAMES.get(language.lower())
    return (names[0], names[1]) if names else (language, language)


def region_names(region: str | None) -> tuple[str | None, str | None]:
    if not region:
        return None, None
    names = REGION_NAMES.get(region.upper())
    return (names[0], names[1]) if names else (region, region)


def friendly_edge_name(voice_id: str) -> str:
    """`vi-VN-HoaiMyNeural` → `Hoài My`. Unknown ids are split into words: `af-ZA-AdriNeural` → `Adri`."""
    if voice_id in EDGE_FRIENDLY_NAMES:
        return EDGE_FRIENDLY_NAMES[voice_id]
    parts = voice_id.split("-", 2)
    person = parts[2] if len(parts) == 3 else voice_id
    person = re.sub(r"Neural$", "", person)
    return re.sub(r"(?<=[a-z])(?=[A-Z])", " ", person) or voice_id
