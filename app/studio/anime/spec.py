"""Limits and defaults of the anime film, shared by the studio API and the Streamlit page.

Streamlit-free and FastAPI-free. The numbers are the ones ``vn.anime`` enforces.
"""

from __future__ import annotations

from collections.abc import Iterable

SEED_DEFAULT = 74136
SEED_MIN = 0
SEED_MAX = 99999999
BRIEF_MAX = 1200
SHOT_MIN = 8
SHOT_MAX = 420
SHOTS = 3
FREE_BYTES_NEEDED = 1500 * 1024**2
# (id, width, height, label). The first one is the default.
SIZES = (
    ("standard", 576, 320, "576 × 320"),
    ("light", 448, 256, "448 × 256 · nhẹ"),
)


def small_of(size: str) -> bool:
    """True for the light size. Unknown values raise, so a typo never renders the wrong size."""
    for key, _w, _h, _label in SIZES:
        if key == size:
            return key == "light"
    raise ValueError("Độ phân giải không hợp lệ.")


def shot_ok(text: str) -> bool:
    return SHOT_MIN <= len(text.strip()) <= SHOT_MAX and text.isprintable()


def shots_ready(shots: Iterable[str]) -> bool:
    """What the old page checked before enabling the render button: every shot has text."""
    return all(len(s.strip()) >= SHOT_MIN for s in shots)
