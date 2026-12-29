"""Every link to the settings screen resolves to a section the screen shows."""

import pathlib
import re
from urllib.parse import parse_qs, urlparse

from app.models.llm_provider import LLM_PROVIDER_REGISTRY
from app.providers.material.registry import MATERIAL_PROVIDER_REGISTRY
from app.providers.tts.registry import TTS_PROVIDER_REGISTRY
from app.studio.settings import links
from app.studio.settings.catalogue import CATALOGUE

# Sections the Next.js screen renders itself (not from the catalogue).
LOCAL = {"general", "backup"}
ROOT = pathlib.Path(__file__).resolve().parents[2]


def _resolves(link: str) -> bool:
    parsed = urlparse(link)
    parts = parsed.path.strip("/").split("/")
    if len(parts) != 2 or parts[0] != "settings":
        return False
    section = parts[1]
    return section in links.SECTIONS and section in ({s.id for s in CATALOGUE} | LOCAL | {"advanced", "studio", "privacy"})


def test_every_alias_points_to_a_shown_section():
    for alias, target in links.ALIASES.items():
        assert target in links.SECTIONS, alias


def test_catalogue_sections_and_shown_sections_match():
    shown = {s.id for s in CATALOGUE} | LOCAL
    assert shown == set(links.SECTIONS)


def test_provider_links_open_the_right_section_and_provider():
    for spec in LLM_PROVIDER_REGISTRY:
        link = links.settings_link("script", spec.provider_id)
        assert _resolves(link), link
        assert parse_qs(urlparse(link).query)["provider"] == [spec.provider_id]
    for spec in MATERIAL_PROVIDER_REGISTRY:
        link = links.settings_link("video", spec.provider_id)
        assert _resolves(link) and link.startswith("/settings/material?provider=")
    for spec in TTS_PROVIDER_REGISTRY:
        link = links.settings_link("voice", spec.provider_id)
        assert _resolves(link) and link.startswith("/settings/tts?provider=")


def test_every_link_string_in_studio_code_is_built_by_settings_link():
    """No hard-coded /settings/... path anywhere in app/studio except the builder itself."""
    offenders = []
    for path in (ROOT / "app" / "studio").rglob("*.py"):
        if path.name == "links.py":
            continue
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if re.search(r"[\"']/settings/", line):
                offenders.append(f"{path.relative_to(ROOT)}:{lineno}")
    assert offenders == []


def test_create_options_links_resolve():
    from app.studio.create import options

    for name, link in vars(options).items():
        if isinstance(link, dict):
            for value in link.values():
                if isinstance(value, str) and value.startswith("/settings/"):
                    assert _resolves(value), value


def test_unknown_section_is_refused():
    import pytest

    with pytest.raises(ValueError):
        links.settings_link("nope")
