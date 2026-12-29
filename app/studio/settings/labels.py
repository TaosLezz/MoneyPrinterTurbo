"""Texts of the settings screen, taken from the existing webui/i18n files (no second copy).

A label is the first part of the existing text: ``Khóa API (:red[Bắt Buộc])`` becomes ``Khóa API``.
Missing text falls back to English, then to the given default. Never shows a raw config key.
"""

import json
import re
from functools import lru_cache
from pathlib import Path

_I18N = Path(__file__).resolve().parents[3] / "webui" / "i18n"
_TAG = re.compile(r":\w+\[([^\]]*)\]")
_LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")


@lru_cache(maxsize=32)
def _table(lang: str) -> dict:
    path = _I18N / f"{lang}.json"
    if not path.is_file():
        return {}
    with path.open(encoding="utf-8-sig") as fp:
        return json.load(fp).get("Translation", {})


def clean(text: str) -> str:
    """Drop markdown links, colour tags and help in brackets; keep the name."""
    text = _LINK.sub(r"\1", text)
    text = _TAG.sub(r"\1", text)
    cut = re.search(r"[(\[]", text)
    if cut and cut.start() > 0:
        text = text[: cut.start()]
    return text.replace("**", "").strip()


def label(key: str | None, lang: str, default: str) -> str:
    if not key:
        return default
    for code in (lang, "en"):
        value = _table(code).get(key)
        if value:
            return clean(value) or default
    return default
