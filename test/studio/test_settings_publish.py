"""Publish fields, the top-level log level, the interface language and single-key removal.

Offline: tmp config.toml through the real save path (fixture ``live`` from test_settings_store).
"""

import pytest

from app.config import config as cfg
from app.studio.errors import StudioError
from app.studio.settings import service, store
from app.studio.settings.catalogue import find
from test.studio.test_settings_store import _disk, live  # noqa: F401  (fixture)


def _rev(path):
    return store.revision_of(path)


def test_platforms_are_a_multi_choice_kept_in_order_without_repeats():
    f = find("app.upload_post_platforms")
    assert f is not None and f.type == "multi"
    assert store.check(f, ["youtube", "tiktok", "youtube"]) == ["youtube", "tiktok"]
    with pytest.raises(StudioError):
        store.check(f, ["myspace"])
    with pytest.raises(StudioError):
        store.check(f, "tiktok")


def test_publish_fields_save_and_old_ui_reads_them(live):  # noqa: F811
    service.save({
        "app.upload_post_platforms": ["youtube", "instagram"],
        "app.upload_post_youtube_privacy_status": "unlisted",
        "app.upload_post_youtube_made_for_kids": True,
        "app.upload_post_auto_upload": False,
    }, [], _rev(live))
    disk = _disk(live)["app"]
    assert disk["upload_post_platforms"] == ["youtube", "instagram"]
    assert disk["upload_post_youtube_privacy_status"] == "unlisted"
    assert disk["upload_post_youtube_made_for_kids"] is True
    # The engine reads the same keys from config.app (app/services/upload_post.py).
    assert cfg.app["upload_post_platforms"] == ["youtube", "instagram"]


def test_publish_invalid_choice_and_switch_are_refused_and_nothing_written(live):  # noqa: F811
    before = live.read_bytes()
    with pytest.raises(StudioError):
        service.save({"app.upload_post_youtube_privacy_status": "friends"}, [], _rev(live))
    with pytest.raises(StudioError):
        service.save({"app.upload_post_youtube_made_for_kids": "yes"}, [], _rev(live))
    assert live.read_bytes() == before


def test_log_level_writes_the_key_the_old_page_writes(live):  # noqa: F811
    """The old page writes diagnostics.log_level; the Studio writes the same key and keeps the rest."""
    service.save({"diagnostics.log_level": "WARNING"}, [], _rev(live))
    disk = _disk(live)
    assert disk["diagnostics"]["log_level"] == "WARNING"
    assert "log_level" not in disk or disk["log_level"] != "WARNING"
    assert disk["app"]["hide_config"] is False
    assert disk["app"]["custom_unknown_flag"] == "giữ nguyên"
    view = service.read_view()
    assert view["values"]["diagnostics.log_level"] == "WARNING"


def test_effective_log_level_shows_top_level_only_when_section_key_is_missing(live):  # noqa: F811
    """diagnostics.log_level has priority (app/config/__init__.py); the screen shows the value that runs."""
    cfg._cfg["log_level"] = "ERROR"
    cfg._cfg.get("diagnostics", {}).pop("log_level", None)
    view = service.read_view()
    assert view["values"]["diagnostics.log_level"] == "ERROR"
    service.save({"diagnostics.log_level": "INFO"}, [], _rev(live))
    assert service.read_view()["values"]["diagnostics.log_level"] == "INFO"


def test_log_level_refuses_unknown_level(live):  # noqa: F811
    with pytest.raises(StudioError):
        service.save({"diagnostics.log_level": "TRACE"}, [], _rev(live))


def test_ui_language_only_offers_vi_and_en(live):  # noqa: F811
    f = find("ui.language")
    assert f.options == ("vi", "en")
    service.save({"ui.language": "en"}, [], _rev(live))
    assert _disk(live)["ui"]["language"] == "en"
    with pytest.raises(StudioError):
        service.save({"ui.language": "zh"}, [], _rev(live))


def test_remove_one_key_keeps_the_others_in_order(live):  # noqa: F811
    service.save({}, [], _rev(live), remove={"app.pexels_api_keys": [0]})
    assert _disk(live)["app"]["pexels_api_keys"] == ["pk-two-BBBB2222"]
    view = service.read_view()
    assert view["values"]["app.pexels_api_keys"]["count"] == 1
    assert "pk-two-BBBB2222" not in str(view)


def test_remove_refuses_bad_index_and_conflicting_edit(live):  # noqa: F811
    before = live.read_bytes()
    with pytest.raises(StudioError):
        service.save({}, [], _rev(live), remove={"app.pexels_api_keys": [5]})
    with pytest.raises(StudioError):
        service.save({"app.pexels_api_keys": ["x"]}, [], _rev(live), remove={"app.pexels_api_keys": [0]})
    with pytest.raises(StudioError):
        service.save({}, [], _rev(live), remove={"app.api_key": [0]})
    assert live.read_bytes() == before


def test_remove_on_the_http_api(live):  # noqa: F811
    from test.studio.test_settings_api import _client

    c = _client()
    rev = c.get("/api/v1/studio/settings").json()["revision"]
    r = c.patch("/api/v1/studio/settings", json={"revision": rev, "changes": {}, "clear": [],
                                                  "remove": {"app.pexels_api_keys": [1]}})
    assert r.status_code == 200, r.text
    assert _disk(live)["app"]["pexels_api_keys"] == ["pk-one-AAAA1111"]
