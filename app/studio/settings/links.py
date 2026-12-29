"""Links from a problem message to the settings section that fixes it. Streamlit-free."""

from urllib.parse import quote

SECTIONS = frozenset({
    "general", "llm", "materials", "voice", "video", "studio", "performance", "privacy",
})


def settings_link(section: str, provider: str = "") -> str:
    if section not in SECTIONS:
        raise ValueError(f"unknown settings section: {section}")
    link = f"/settings/{section}"
    if provider:
        link += f"?provider={quote(provider, safe='')}"
    return link
