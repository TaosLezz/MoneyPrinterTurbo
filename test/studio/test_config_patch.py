"""Saving one setting in the Studio changes that value in config.toml and nothing else."""

import random
import string

import pytest
import toml

from app.config import config, toml_patch
from app.config.config import _dump_value

FILE = '''# Cấu hình của tôi, đừng xóa dòng này
log_level = "INFO"   # đổi khi cần
unknown_top = 1

[app]
# khóa Pexels
pexels_api_keys = [
    "fake-one",  # khóa thứ nhất [cũ]
    'fake-two',
]
video_source = "pexels" # nguồn hình
prompt = """nhiều dòng
[không phải mục]
key = "không phải khóa"
"""
folder = 'C:\\xiaoming\\x64'
"quoted-key" = true

[my_plugin]          # mục lạ
note = "giữ nguyên"
when = 2026-01-02T03:04:05Z
[my_plugin.deep]
a.b = 1

[ui]
language = "vi"'''


def change(text, changes):
    return toml_patch.patch(text, changes, _dump_value)


def test_one_value_changes_and_every_other_byte_stays():
    out = change(FILE, {("app", "video_source"): "pixabay"})
    assert out == FILE.replace('video_source = "pexels" #', 'video_source = "pixabay" #')


@pytest.mark.parametrize("changes", [
    {("", "log_level"): "DEBUG"},
    {("app", "pexels_api_keys"): ["fake-three"]},
    {("app", "pexels_api_keys"): []},
    {("app", "prompt"): 'một "câu" \\ và\nhai dòng'},
    {("app", "folder"): "D:\\xa0\\nhạc"},
    {("app", "new_key"): 0.5},
    {("ui", "font"): "Be Vietnam"},
    {("", "new_top"): True},
    {("elevenlabs", "api_key"): "fake"},
    {("app", "video_source"): toml_patch.REMOVE},
    {("app", "video_source"): "a", ("ui", "language"): "en", ("app", "n"): 3, ("fish_audio", "x"): 1, ("fish_audio", "y"): 2},
])
@pytest.mark.parametrize("line_end", ["\n", "\r\n"])
@pytest.mark.parametrize("bom", ["", "\ufeff"])
def test_the_result_has_exactly_the_new_values(changes, line_end, bom):
    text = bom + FILE.replace("\n", line_end)
    out = change(text, changes)
    assert out is not None
    expected = toml_patch.read(text)
    for (section, key), value in changes.items():
        target = expected.setdefault(section, {}) if section else expected
        if value is toml_patch.REMOVE:
            target.pop(key)
        else:
            target[key] = value
    assert toml_patch.read(out) == expected
    assert out.startswith(bom)
    for comment in ("# Cấu hình của tôi, đừng xóa dòng này", "# khóa Pexels", "# mục lạ", "# đổi khi cần"):
        assert comment in out
    if line_end == "\r\n":
        assert out.replace("\r\n", "").count("\n") == 0


@pytest.mark.parametrize("text, changes", [
    ("a.b = 1\n[app]\nx = 1\n", {("app", "deep"): {"a": 1}}),      # a table as a value
    ("[app]\nx = {a = 1}\n", {("app", "x"): 2}),                    # a value that is a table now
    ("[app]\nx = 'open\n", {("app", "x"): 2}),                      # not TOML
    ("[[app]]\nx = 1\n", {("app", "x"): 2}),                        # an array of tables
])
def test_it_refuses_what_it_does_not_understand(text, changes):
    assert change(text, changes) is None


def test_random_files_and_changes_never_lose_a_value():
    rng = random.Random(7)
    values = ["", "a # b", "x = [1]", "[app]", 'q"uo"te', "back\\slash\\x41", "dòng\nmới", 'ba """ dấu', "'", 1, 2.5, True, False,
              [], ["a", "b]", "#c"], [1, 2]]
    for _ in range(300):
        sections = {"": {}, "app": {}, "ui": {}, "lạ".encode("ascii", "ignore").decode() or "other": {}}
        for body in sections.values():
            for _ in range(rng.randint(0, 6)):
                body["".join(rng.choices(string.ascii_lowercase, k=4))] = rng.choice(values)
        lines = [f"{k} = {_dump_value(v)}  # ghi chú" for k, v in sections.pop("").items()]
        for name, body in sections.items():
            lines += ["", f"[{name}]"] + [f"{k} = {_dump_value(v)}" for k, v in body.items()]
        text = "\n".join(lines)
        section = rng.choice(["", *sections])
        key = rng.choice(list(sections.get(section, {})) or ["fresh"])
        value = rng.choice(values)
        out = change(text, {(section, key): value})
        assert out is not None, (text, section, key, value)
        got = toml.loads(out)
        assert (got[section] if section else got)[key] == value


@pytest.fixture
def studio_file(tmp_path, monkeypatch):
    """A config.toml of its own, loaded as the application loads it, with the Studio switched on."""
    path = tmp_path / "config.toml"
    path.write_bytes(FILE.encode("utf-8"))
    monkeypatch.setenv("MPT_STUDIO", "1")
    monkeypatch.setattr(config, "config_file", str(path))
    monkeypatch.setattr(config, "root_dir", str(tmp_path))
    loaded = toml.loads(FILE)
    monkeypatch.setattr(config, "_cfg", loaded)
    defaults = {name: {} for name in config._SYNCHRONIZED_SECTIONS}
    defaults["app"] = {"redis_host": "localhost"}
    monkeypatch.setattr(config, "_runtime_defaults", defaults)
    for name in config._SYNCHRONIZED_SECTIONS:
        monkeypatch.setattr(config, name, config._SynchronizedConfig({**loaded.get(name, {}), **defaults[name]}))
    return path


def test_saving_without_a_change_writes_nothing(studio_file):
    before = studio_file.stat().st_mtime_ns
    config.save_config()
    assert studio_file.read_bytes() == FILE.encode("utf-8")
    assert studio_file.stat().st_mtime_ns == before


def test_save_config_writes_one_line_in_the_studio(studio_file):
    config.app["video_source"] = "pixabay"
    config.save_config()
    assert studio_file.read_text(encoding="utf-8") == FILE.replace('video_source = "pexels" #', 'video_source = "pixabay" #')
    assert config._cfg["app"]["video_source"] == "pixabay"


def test_a_key_another_program_added_or_changed_is_kept(studio_file):
    outside = FILE.replace('note = "giữ nguyên"', 'note = "giữ nguyên"\nadded = 5').replace("[ui]", '[ui]\ntheirs = "x"').replace("'fake-two'", "'fake-9'")
    studio_file.write_bytes(outside.encode("utf-8"))
    config.app["video_source"] = "pixabay"
    config.save_config()
    assert studio_file.read_text(encoding="utf-8") == outside.replace('video_source = "pexels" #', 'video_source = "pixabay" #')


def test_a_deleted_key_leaves_the_file(studio_file):
    config.app.pop("video_source")
    config.save_config()
    assert "video_source" not in toml.loads(studio_file.read_text(encoding="utf-8"))["app"]
    assert "# khóa Pexels" in studio_file.read_text(encoding="utf-8")


def test_the_old_page_still_writes_the_whole_file(studio_file, monkeypatch):
    monkeypatch.delenv("MPT_STUDIO")
    config.app["video_source"] = "pixabay"
    config.save_config()
    text = studio_file.read_text(encoding="utf-8")
    assert "#" not in text.split("prompt")[0] and toml.loads(text)["app"]["redis_host"] == "localhost"


def test_unrelated_save_keeps_an_external_deletion(studio_file):
    outside = FILE.replace('video_source = "pexels" #', '#')
    studio_file.write_bytes(outside.encode("utf-8"))
    config.app["threads"] = 4
    config.save_config()
    saved = toml.loads(studio_file.read_text(encoding="utf-8"))["app"]
    assert saved["threads"] == 4
    assert "video_source" not in saved
