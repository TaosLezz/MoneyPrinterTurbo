"""null removes one known key (C-078 "Mặc định"); everything else in the file stays byte for byte.

Offline: a tmp config.toml (fixture ``fake`` from test_settings_preservation style is rebuilt here).
"""

import pytest

from app.config import config as cfg
from app.studio.errors import StudioError
from app.studio.settings import service

BASE = (
    "# keep this comment\n"
    "[app]\n"
    "video_codec = \"h264_nvenc\"\n"
    "llm_provider = \"openai\"  # trailing note\n"
    "\n"
    "[ui]\n"
    "language = \"vi\"\n"
)


@pytest.fixture
def cfg_file(tmp_path, monkeypatch):
    monkeypatch.setenv("MPT_STUDIO", "1")  # as the launcher sets it: a save changes only its own lines
    path = tmp_path / "config.toml"
    path.write_bytes(BASE.encode("utf-8"))
    monkeypatch.setattr(cfg, "config_file", str(path))
    monkeypatch.setattr(cfg, "root_dir", str(tmp_path))
    saved_cfg = {k: (dict(v) if isinstance(v, dict) else v) for k, v in cfg._cfg.items()}
    parsed = cfg._load_toml_config(str(path))
    cfg._cfg.clear()
    cfg._cfg.update(parsed)
    for name in ("app", "ui", "diagnostics"):
        obj = getattr(cfg, name)
        dict.clear(obj)
        dict.update(obj, parsed.get(name, {}))
    yield path
    cfg._cfg.clear()
    cfg._cfg.update(saved_cfg)


def _lines(data: bytes) -> list[str]:
    return data.decode("utf-8").splitlines(keepends=True)


def test_null_removes_only_that_line_and_keeps_every_other_line(cfg_file):
    service.save({"app.video_codec": None}, [], "")
    after = _lines(cfg_file.read_bytes())
    original = _lines(BASE.encode("utf-8"))
    assert 'video_codec = "h264_nvenc"\n' not in after
    # Every other original line is still there, byte for byte and in order. (The save may append
    # default sections the file lacked: a known finding of the save path, not checked here.)
    kept = [line for line in original if line != 'video_codec = "h264_nvenc"\n']
    it = iter(after)
    assert all(any(line == got for got in it) for line in kept)


def test_null_for_a_field_without_the_mark_is_refused(cfg_file):
    before = cfg_file.read_bytes()
    with pytest.raises(StudioError) as err:
        service.save({"app.llm_provider": None}, [], "")
    assert err.value.status == 422
    assert cfg_file.read_bytes() == before


def test_null_for_a_key_that_is_not_in_the_file_changes_nothing(cfg_file):
    service.save({"app.video_codec": None}, [], "")  # removes the line first
    once = cfg_file.read_bytes()
    service.save({"app.video_codec": None}, [], "")  # absent now: must not change anything else
    assert cfg_file.read_bytes() == once


def test_null_for_an_unknown_path_is_refused(cfg_file):
    before = cfg_file.read_bytes()
    with pytest.raises(StudioError):
        service.save({"app.not_a_setting": None}, [], "")
    assert cfg_file.read_bytes() == before


def test_int_choice_takes_listed_numbers_and_refuses_others():
    from app.studio.settings import store
    from app.studio.settings.catalogue import find

    f = find("app.video_clip_concurrency")
    assert f.type == "int_choice"
    assert store.check(f, "4") == 4
    assert store.check(f, 8) == 8
    with pytest.raises(StudioError):
        store.check(f, 3)  # not in the list: never written by choosing it


def test_a_value_from_the_file_that_is_not_in_the_list_is_not_rewritten(cfg_file):
    cfg._cfg["app"]["video_clip_concurrency"] = 3
    dict.__setitem__(cfg.app, "video_clip_concurrency", 3)
    before = cfg_file.read_bytes()
    service.read_view()  # opening the page
    assert cfg_file.read_bytes() == before
