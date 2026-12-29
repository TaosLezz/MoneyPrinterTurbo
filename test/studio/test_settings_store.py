"""Settings save path: what a save may change and what it must leave alone. Offline, tmp files only.

The tests use the real app/config/config.py machinery (section objects, pending queue,
try_save_config). Only the file location and the in-memory sections are pointed at tmp_path,
and both are restored afterwards.
"""

import os
import stat
import threading
import time

import pytest
import toml

from app.config import config as cfg
from app.studio.errors import StudioError
from app.studio.settings import service, store
from app.studio.settings.catalogue import all_fields

REALISTIC = (
    "\ufeff\ufeff"
    "# Đường dẫn Windows và tiếng Việt\n"
    "[app]\n"
    "hide_config = false\n"
    "api_key = \"sk-test-ABCDEFGH1234\"\n"
    "max_concurrent_tasks = 2\n"
    "pexels_api_keys = [\"pk-one-AAAA1111\", \"pk-two-BBBB2222\"]\n"
    "custom_unknown_flag = \"giữ nguyên\"  # không có trong danh sách\n"
    "video_dir = \"C:\\\\Users\\\\xiaoming\\\\x64\\\\videos\"\n"
    "tags = [\"a\", \"b\"]\n"
    "[ui]\n"
    "language = \"vi\"\n"
    "[whisper]\n"
    "model_size = \"large-v3\"\n"
)


@pytest.fixture
def live(tmp_path, monkeypatch):
    """Point config.py at a temp config.toml and load its sections as the process would."""
    path = tmp_path / "config.toml"
    path.write_bytes(REALISTIC.encode("utf-8"))
    monkeypatch.setattr(cfg, "config_file", str(path))
    monkeypatch.setattr(cfg, "root_dir", str(tmp_path))
    saved_cfg = dict(cfg._cfg)
    sections = {}
    for name in ("app", "ui", "whisper"):
        obj = getattr(cfg, name)
        sections[name] = dict(obj)
    _reload(path)
    yield path
    cfg._cfg.clear()
    cfg._cfg.update(saved_cfg)
    for name, body in sections.items():
        obj = getattr(cfg, name)
        dict.clear(obj)
        dict.update(obj, body)


def _reload(path):
    parsed = cfg._load_toml_config(str(path))
    cfg._cfg.clear()
    cfg._cfg.update(parsed)
    for name in ("app", "ui", "diagnostics"):
        obj = getattr(cfg, name)
        dict.clear(obj)
        dict.update(obj, parsed.get(name, {}))


def _disk(path):
    return cfg._load_toml_config(str(path))


def test_read_view_masks_secrets_and_lists_unknown_by_name(live):
    view = service.read_view()
    assert view["values"]["app.api_key"] == {"set": True, "masked": "sk-…1234"}
    assert view["values"]["app.pexels_api_keys"]["count"] == 2
    assert "ABCDEFGH1234" not in str(view) and "AAAA1111" not in str(view)
    assert "app.custom_unknown_flag" in view["advanced"]
    assert "whisper.model_size" in view["advanced"]
    assert "giữ nguyên" not in str(view)


def test_read_never_writes_the_file(live):
    before = live.read_bytes()
    service.read_view()
    assert live.read_bytes() == before


def test_patch_one_field_keeps_every_other_value(live):
    before = _disk(live)
    result = service.save({"app.max_concurrent_tasks": 4}, [], "")
    assert result["status"] == "saved"
    after = _disk(live)
    assert after["app"]["max_concurrent_tasks"] == 4
    for section, body in before.items():
        for key, value in body.items():
            if (section, key) != ("app", "max_concurrent_tasks"):
                assert after[section][key] == value, f"{section}.{key} changed"
    assert after["app"]["video_dir"] == "C:\\Users\\xiaoming\\x64\\videos"
    assert after["app"]["tags"] == ["a", "b"]
    assert cfg.app["max_concurrent_tasks"] == 4


def test_memory_and_file_hold_the_same_value(live):
    service.save({"app.hide_config": True}, [], "")
    assert cfg.app["hide_config"] is True
    assert _disk(live)["app"]["hide_config"] is True


def test_omitted_secret_kept_and_explicit_clear_empties_it(live):
    service.save({"app.hide_config": True}, [], "")
    assert _disk(live)["app"]["api_key"] == "sk-test-ABCDEFGH1234"
    service.save({}, ["app.api_key"], "")
    assert _disk(live)["app"]["api_key"] == ""
    assert service.read_view()["values"]["app.api_key"]["set"] is False


def test_secret_list_is_replaced_only_when_sent(live):
    service.save({"app.max_concurrent_tasks": 3}, [], "")
    assert _disk(live)["app"]["pexels_api_keys"] == ["pk-one-AAAA1111", "pk-two-BBBB2222"]
    service.save({"app.pexels_api_keys": ["pk-new-CCCC3333"]}, [], "")
    assert _disk(live)["app"]["pexels_api_keys"] == ["pk-new-CCCC3333"]


def test_unknown_path_and_bad_values_are_refused_and_file_untouched(live):
    before = live.read_bytes()
    with pytest.raises(StudioError) as err:
        service.save({"whisper.model_size": "tiny"}, [], "")
    assert err.value.code == "unknown_setting"
    with pytest.raises(StudioError) as err:
        service.save({"app.max_concurrent_tasks": 99}, [], "")
    assert err.value.code == "invalid_value"
    with pytest.raises(StudioError) as err:
        service.save({"app.hide_config": "yes"}, [], "")
    assert err.value.code == "invalid_value"
    with pytest.raises(StudioError) as err:
        service.save({}, ["app.max_concurrent_tasks"], "")
    assert err.value.code == "not_clearable"
    assert live.read_bytes() == before


def test_external_edit_to_untouched_field_is_kept_and_reported(live):
    # Another program (the legacy UI, an editor) changes a key this request does not touch.
    text = live.read_text(encoding="utf-8").replace('model_size = "large-v3"', 'model_size = "tiny"')
    live.write_text(text, encoding="utf-8")
    result = service.save({"app.hide_config": True}, [], "")
    assert "whisper.model_size" in result["merged"]
    assert _disk(live)["whisper"]["model_size"] == "tiny"
    assert cfg._cfg["whisper"]["model_size"] == "tiny"


def test_busy_lock_queues_edit_and_writes_nothing(live):
    before = live.read_bytes()
    hold = threading.Event()
    release = threading.Event()

    def video():
        with cfg._config_save_lock:
            hold.set()
            release.wait(5)

    t = threading.Thread(target=video)
    t.start()
    try:
        assert hold.wait(5)
        result = service.save({"app.max_concurrent_tasks": 5}, [], "")
        assert result["status"] == "pending"
        assert result["pending"] == ["app.max_concurrent_tasks"]
        assert live.read_bytes() == before
        view = service.read_view()
        assert view["pending"] == ["app.max_concurrent_tasks"]
        assert view["values"]["app.max_concurrent_tasks"] == 5
    finally:
        release.set()
        t.join(5)
    # The deferred flush thread may hold the lock for a moment after release; wait for it.
    for _ in range(100):
        with cfg.try_runtime_config_lock() as acquired:
            if acquired:
                break
        time.sleep(0.05)
    assert _disk(live)["app"]["max_concurrent_tasks"] == 5


def test_crash_during_write_leaves_old_file(live, monkeypatch):
    before = live.read_bytes()

    def boom(*_a, **_k):
        raise OSError("disk full")

    monkeypatch.setattr(cfg.os, "replace", boom)
    with pytest.raises(OSError):
        service.save({"app.max_concurrent_tasks": 6}, [], "")
    assert live.read_bytes() == before
    assert not [f for f in live.parent.iterdir() if f.name.startswith(".config-")]


def test_file_mode_never_gets_looser_on_save(live):
    """Saving may tighten the mode (today: 0600 after a save), never add permission bits."""
    if os.name == "nt":
        pytest.skip("POSIX file modes")
    for old in (0o600, 0o644):
        os.chmod(live, old)
        service.save({"app.hide_config": old == 0o644}, [], "")
        new = stat.S_IMODE(live.stat().st_mode)
        assert new & ~old == 0, f"mode {oct(new)} is looser than {oct(old)}"


def test_mask_and_check_helpers():
    assert store.mask("") == {"set": False, "masked": ""}
    assert store.mask("short") == {"set": True, "masked": "•" * 6}
    assert store.mask("sk-abcdefgh1234")["masked"] == "sk-…1234"


def test_catalogue_matches_config_example_keys():
    """Every catalogue path must be a real key of config.example.toml, unless marked runtime_only."""
    root = os.path.join(os.path.dirname(__file__), "..", "..")
    with open(os.path.join(root, "config.example.toml"), encoding="utf-8") as fp:
        example = toml.loads(fp.read())
    for f in all_fields():
        if f.runtime_only:
            continue
        if "." not in f.path:
            assert f.path in example, f.path
            continue
        section, _, key = f.path.partition(".")
        assert key in example.get(section, {}), f.path
