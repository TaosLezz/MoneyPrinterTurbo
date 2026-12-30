"""Subtitle fonts and the letters they can draw.

The engine's own default font has no Vietnamese letters with two marks: a subtitle then shows empty boxes. The Studio
picks a font that can draw the script, and refuses a chosen font that cannot.
"""

from __future__ import annotations

import os
from functools import lru_cache

from PIL import ImageFont

from app.config import config
from app.utils import utils
from webui.features.subtitle.font_catalog import discover_fonts

# Tried first, in this order: Vietnamese and Latin, then Chinese and Japanese. Then every other font.
PREFERRED = ("BeVietnamPro-Bold.ttf", "STHeitiMedium.ttc", "MicrosoftYaHeiBold.ttc")
# A few letters of a script language, for a run whose script is not written yet.
SAMPLES = {"vi": "ạẫểỗự", "zh": "中国", "ja": "あア", "ko": "한", "hi": "अ", "ru": "Жя", "uk": "Її", "ar": "ع", "th": "ก"}


def available() -> list[str]:
    return discover_fonts(utils.font_dir())


@lru_cache(maxsize=32)
def _face(path: str, _modified: float) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path, 32)


def _drawn(face: ImageFont.FreeTypeFont, letter: str) -> tuple:
    mask = face.getmask(letter)
    return mask.size, bytes(mask)


@lru_cache(maxsize=8192)
def _has(path: str, modified: float, letter: str) -> bool:
    # FreeType draws the font's "missing" box for a letter it does not have: the same picture as for a code point
    # that no font has.
    face = _face(path, modified)
    return _drawn(face, letter) != _drawn(face, "\U0010fffe")


def missing_letters(font_id: str, text: str) -> str:
    """The letters of ``text`` that the font cannot draw, in reading order. Signs and emoji do not count."""
    if font_id not in available():
        return ""  # an unknown name is reported elsewhere and never opened
    path = os.path.join(utils.font_dir(), font_id)
    try:
        modified = os.path.getmtime(path)
        return "".join(c for c in dict.fromkeys(text) if c.isalpha() and not _has(path, modified, c))
    except OSError:
        return ""  # an unreadable font is reported elsewhere


def pick(text: str, language: str = "") -> str:
    """The first font that can draw the text and the letters of its language, or "" when none can."""
    needed = text + SAMPLES.get((language or "").split("-")[0].lower(), "")
    ids = available()
    ordered = [f for f in PREFERRED if f in ids] + [f for f in ids if f not in PREFERRED]
    return next((f for f in ordered if not missing_letters(f, needed)), "")


def default_for(ui_language: str) -> str:
    """The font shown before any choice: the saved one when it can draw the interface language, else a fitting one."""
    sample = SAMPLES.get(ui_language.split("-")[0].lower(), "")
    saved = str(config.ui.get("font_name") or "")
    if saved in available() and not missing_letters(saved, sample):
        return saved
    return pick("", ui_language)
