"""Who writes the topic: readiness, free or paid, and the calls a request is expected to make.

Logic moved from ``webui/features/creative_topic.py`` (the legacy page keeps its own copy until
it is switched over). No network here: readiness reads settings only.
"""

from __future__ import annotations

import math

from pydantic import BaseModel, Field

from app.creative.planner import llm
from app.models.llm_provider import get_llm_provider

SETTINGS_SECTION = "creative_models"


class Writer(BaseModel):
    role: str
    provider: str
    model: str
    free: bool
    configured: bool
    missing: str = Field("", description="What is missing, in plain Vietnamese")


class Readiness(BaseModel):
    ready: bool
    writers: list[Writer]
    paid: list[str] = Field([], description="Provider/model names that may bill")
    missing: str = ""
    settings_hint: str = Field(f"Mở Cài đặt, mục {SETTINGS_SECTION}", description="Where to fix it")


class CallEstimate(BaseModel):
    minimum: int
    maximum: int


def estimate_calls(count: int) -> CallEstimate:
    """Same numbers as the legacy page: research, ideas in tens, judging, then per film."""
    calls = 2 + math.ceil(min(50, max(20, 4 * count)) / 10)
    return CallEstimate(minimum=calls + 3 * count, maximum=calls + 2 + 9 * count)


def readiness() -> Readiness:
    rows: list[Writer] = []
    for role in llm.ROLES:
        settings = llm.settings_for(role)
        provider, model, base = llm.identify(settings)
        spec = get_llm_provider(provider)
        lacks = [word for needed, value, word in (
            (spec.requires_api_key, settings.get(spec.config_key("api_key")), "khóa API"),
            (spec.requires_model_name, model, "tên model"),
        ) if needed and not str(value or "").strip()]
        missing = f"{spec.default_label} chưa có {' và '.join(lacks)}" if lacks else ""
        rows.append(Writer(role=role, provider=provider, model=model,
                           free=llm.is_free(provider, model, base),
                           configured=not lacks, missing=missing))
    missing = next((w.missing for w in rows if w.missing), "")
    names = sorted({f"{w.provider}/{w.model}" if w.model else w.provider for w in rows if not w.free})
    return Readiness(ready=not missing, writers=rows, paid=names, missing=missing)
