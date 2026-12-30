"""Provider finder data: lanes (free, recommended), one plain help sentence and the key-page link."""

from app.controllers.studio.settings import _provider_entries
from app.studio.settings import provider_help


def _by_id():
    return {(e.section, e.id): e for e in _provider_entries()}


def test_lanes_put_free_and_suggested_providers_first():
    es = _by_id()
    assert es[("llm", "ollama")].lane == "free" if ("llm", "ollama") in es else True
    assert es[("material", "local")].lane == "free"
    assert es[("material", "pexels")].lane == "free"
    assert es[("tts", "edge-tts-v1" if ("tts", "edge-tts-v1") in es else "azure-tts-v1")].lane == "free"
    assert es[("llm", "moonshot")].lane == "recommended"
    assert es[("material", "metaso_minimax")].lane == "recommended"
    assert es[("material", "muapi")].lane == ""


def test_help_is_one_plain_sentence_without_markup_or_labels():
    for e in _provider_entries():
        assert "**" not in e.help and ":green[" not in e.help and ":red[" not in e.help, e.id
        assert e.help.count(". ") == 0, f"{e.id}: more than one sentence"
        assert not e.help.lower().startswith(("khóa api", "api key")), e.id


def test_key_links_are_https_or_the_documented_referral():
    for e in _provider_entries():
        if e.key_url:
            assert e.key_url.startswith("https://"), e.id
    assert _by_id()[("material", "yir")].key_url == "https://yir.ai/console/api-keys"
    assert _by_id()[("llm", "moonshot")].key_url.startswith("https://")


def test_guide_text_comes_from_the_vietnamese_table_first():
    sentence, url = provider_help.for_provider("material", "ofox")
    assert sentence.startswith("Một Key")
    assert url.startswith("https://ofox.ai/")


def test_material_price_and_key_requirements():
    entries = _by_id()
    for source in ("coverr", "pexels", "pixabay"):
        entry = entries[("material", source)]
        assert entry.badge == "free" and entry.needs_key
    assert entries[("material", "local")].badge == "local"
    assert entries[("material", "wavespeed")].badge == "paid"


def test_region_shortcuts_and_material_references():
    entries = _by_id()
    for provider in ("moonshot", "kimi_code"):
        regions = entries["llm", provider].regions
        assert [r.id for r in regions] == ["china", "global"]
        assert regions[0].key_url != regions[1].key_url
    assert entries["material", "yir"].references["docs"].startswith("https://")
    assert entries["material", "jalapeno"].references
    assert "assets" in entries["material", "aigei"].references
