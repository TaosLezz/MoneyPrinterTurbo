"""Offline checks for the combined local navigation."""

from webui.features import studio


def test_studio_pages_and_legacy_library_url():
    assert set(studio.PAGES) == {
        "overview",
        "quick",
        "product",
        "advanced",
        "script",
        "voice",
        "library",
        "analysis",
        "animation",
        "creative",
        "tasks",
        "settings",
    }
    assert len({label for label, _ in studio.PAGES.values()}) == 12


def test_open_item_preserves_filters(monkeypatch):
    state = {"lib_keep_search": "thuyền"}
    params = {"view": "overview"}
    monkeypatch.setattr(studio.st, "session_state", state)
    monkeypatch.setattr(studio.st, "query_params", params)
    studio.open_item("abc")
    assert params["view"] == "library"
    assert state == {"lib_keep_search": "thuyền", "lib_history": ["abc"]}
