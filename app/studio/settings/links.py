"""The only place that builds links to the settings screen. Streamlit-free and FastAPI-free.

``SECTIONS`` are the ids the Studio settings screen shows. ``ALIASES`` are the names that older
links used (the classic UI, capability hints). ``settings_link`` always returns a canonical link.
The Next.js route ``/settings/[section]`` redirects an alias to its section.
"""

from urllib.parse import quote

SECTIONS = frozenset({
    "general", "backup", "llm", "material", "tts", "studio", "publish", "performance", "privacy", "advanced",
})

ALIASES = {
    "script": "llm",
    "voice": "tts",
    "voices": "tts",
    "video": "material",
    "materials": "material",
    "models": "studio",
    "tools": "studio",
    "system": "studio",
}

# Sections whose list has providers; ``?provider=`` opens and selects one of them.
PROVIDER_SECTIONS = frozenset({"llm", "material", "tts"})


def canonical(section: str) -> str:
    """Return the section id for a section or an alias; raise for anything unknown."""
    if section in SECTIONS:
        return section
    if section in ALIASES:
        return ALIASES[section]
    raise ValueError(f"unknown settings section: {section}")


def settings_link(section: str, provider: str = "") -> str:
    target = canonical(section)
    link = f"/settings/{target}"
    if provider and target in PROVIDER_SECTIONS:
        link += f"?provider={quote(provider, safe='')}"
    return link
