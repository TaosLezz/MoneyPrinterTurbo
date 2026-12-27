"""Contract checks for the optional local Blender renderer."""

from types import SimpleNamespace

import pytest

from vn import cinema


def test_no_blender(monkeypatch):
    monkeypatch.setattr(cinema, "blender", lambda: None)
    with pytest.raises(ValueError):
        cinema.movie(lambda x: None)


def test_incomplete_render_is_never_published(tmp_path, monkeypatch):
    monkeypatch.setattr(cinema, "HOME", tmp_path)
    monkeypatch.setattr(cinema, "blender", lambda: "blender")
    monkeypatch.setattr(cinema.shutil, "which", lambda name: name)
    monkeypatch.setattr(
        cinema.shutil, "disk_usage", lambda path: SimpleNamespace(free=10**10)
    )
    monkeypatch.setenv("PRIVATE_TEST_KEY", "private")

    class Partial:
        returncode = 0

        def __init__(self, cmd, **kw):
            assert "--disable-autoexec" in cmd and "--factory-startup" in cmd
            assert cmd[-1] == "50"
            assert "PRIVATE_TEST_KEY" not in kw["env"]
            (cinema.Path(kw["cwd"]) / "shot0001.png").write_bytes(b"partial")

        def poll(self):
            return 0

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

    monkeypatch.setattr(cinema.subprocess, "Popen", Partial)
    with pytest.raises(ValueError, match="Blender"):
        cinema.movie(lambda x: None, False)
    assert not list((tmp_path / "outputs").iterdir())
