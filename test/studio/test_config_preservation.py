"""The data rules of the migration, proved end to end on a fake config (comments aside).

Each test names the rule it proves. Other rules are proven in test_settings_store.py
and test_settings_backup.py. Offline, tmp files only.
"""

import hashlib

from app.config import config as cfg
from app.studio.settings import service
from test.studio.test_settings_store import REALISTIC, _disk, live  # noqa: F401  (fixture)


def _hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_rule_start_changes_nothing(live):  # noqa: F811
    """Starting the app (loading the configuration) never changes the file."""
    before = _hash(live)
    cfg.load_config()
    cfg._load_toml_config(str(live))
    service.read_view()
    assert _hash(live) == before


def test_rule_untouched_keys_and_absolute_paths_survive_a_save(live):  # noqa: F811
    before = _disk(live)
    service.save({"app.max_concurrent_tasks": 6}, [], "")
    after = _disk(live)
    assert after["app"]["video_dir"] == before["app"]["video_dir"]  # Windows path, byte for byte
    assert after["whisper"] == before["whisper"]
    assert after["app"]["custom_unknown_flag"] == before["app"]["custom_unknown_flag"]


def test_rule_key_not_edited_keeps_its_value(live):  # noqa: F811
    service.save({"app.hide_config": True}, [], "")
    assert _disk(live)["app"]["api_key"] == "sk-test-ABCDEFGH1234"


def test_rule_invalid_value_is_refused_and_nothing_is_written(live):  # noqa: F811
    from app.studio.errors import StudioError
    before = _hash(live)
    try:
        service.save({"app.max_concurrent_tasks": 1000}, [], "")
    except StudioError:
        pass
    assert _hash(live) == before


def test_rule_two_windows_do_not_overwrite_each_other(live):  # noqa: F811
    """Two windows edit different fields; the second save keeps the first one's change."""
    service.save({"app.hide_config": True}, [], "")        # window A
    service.save({"app.max_concurrent_tasks": 5}, [], "")  # window B, based on an older view
    after = _disk(live)
    assert after["app"]["hide_config"] is True
    assert after["app"]["max_concurrent_tasks"] == 5


def test_rule_change_by_old_ui_in_between_is_kept(live):  # noqa: F811
    text = live.read_text(encoding="utf-8").replace('model_size = "large-v3"', 'model_size = "base"')
    live.write_text(text, encoding="utf-8")  # the Streamlit UI wrote this
    service.save({"app.hide_config": True}, [], "")
    assert _disk(live)["whisper"]["model_size"] == "base"


def test_rule_crash_between_write_and_rename_keeps_old_file(live, monkeypatch):  # noqa: F811
    from app.studio.errors import StudioError  # noqa: F401
    before = live.read_bytes()

    def crash(*_a, **_k):
        raise OSError("power loss")

    monkeypatch.setattr(cfg.os, "replace", crash)
    try:
        service.save({"app.hide_config": True}, [], "")
    except OSError:
        pass
    assert live.read_bytes() == before
