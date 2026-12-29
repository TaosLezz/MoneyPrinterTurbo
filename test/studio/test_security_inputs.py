"""Imported files and argv (SECURITY_REVIEW round 2, item 5). Offline; nothing is run."""

import json

import pytest

from app.studio.errors import StudioError
from app.studio.settings import backup


def test_settings_backup_refuses_oversize_before_parsing():
    with pytest.raises(StudioError) as err:
        backup.parse(b" " * (backup.MAX_BYTES + 1))
    assert err.value.status == 413


@pytest.mark.parametrize("raw", [b"\x1f\x8b\x08\x00" + b"\x00" * 40, b"PK\x03\x04zip", b"\xff\xfe\x00bad",
                                  b"[1,2,3]", b"<html><script>x</script></html>"])
def test_zip_html_and_binary_are_not_settings(raw):
    with pytest.raises(StudioError) as err:
        backup.parse(raw)
    assert err.value.status == 422


def test_unknown_settings_keys_are_ignored_not_written():
    raw = json.dumps({"schema": backup.SCHEMA, "version": backup.VERSION,
                      "values": {"app.not_a_real_setting_xyz": "x"}}).encode()
    incoming, ignored = backup.parse(raw)
    assert incoming == {} and "app.not_a_real_setting_xyz" in ignored


def test_preset_refuses_oversize():
    with pytest.raises(StudioError) as err:
        backup.read_preset(b" " * (backup.MAX_BYTES + 1))
    assert err.value.status == 413
