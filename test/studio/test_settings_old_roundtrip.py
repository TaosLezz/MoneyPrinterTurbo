"""Round trip with the OLD Streamlit code (webui/settings/transfer.py): what each side writes, the other reads.

Offline. The old functions are called directly; nothing is written to a real config or to the old UI.
"""

import json

from app.models.schema import VideoParams
from app.studio.settings import backup
from app.studio.settings.catalogue import find
from webui.settings import transfer as old

SECRETS = {
    "app.llm_provider": "openai",
    "app.openai_api_key": "sk-old-ROUNDTRIP0001",
    "app.pexels_api_keys": ["pk-one-RT01", "pk-two-RT02"],
    "app.upload_post_api_key": "up-key-RT0003",
    "app.upload_post_username": "studio-user",
    "app.api_key": "bearer-RT0004",
    "azure.speech_region": "eastasia",
    "azure.speech_key": "az-RT0005",
    "app.upload_post_platforms": ["tiktok"],
}


def _sections(values: dict) -> dict:
    out: dict[str, dict] = {}
    for path, value in values.items():
        section, key = path.split(".", 1)
        out.setdefault(section, {})[key] = value
    out.setdefault("ui", {})["language"] = "vi"
    return out


def test_key_file_from_studio_is_read_by_old_page():
    raw_obj = backup.export_keys(SECRETS, "1.3.14")
    assert raw_obj["schema"] == "moneyprinterturbo.key-backup" and raw_obj["version"] == 1
    raw = json.dumps(raw_obj, ensure_ascii=False).encode("utf-8")
    restored = old._parse_key_backup(raw, _sections(SECRETS))
    assert restored["app"]["openai_api_key"] == "sk-old-ROUNDTRIP0001"
    assert restored["app"]["pexels_api_keys"] == ["pk-one-RT01", "pk-two-RT02"]
    assert restored["azure"]["speech_key"] == "az-RT0005"
    assert "ui" not in restored


def test_old_key_file_is_read_by_studio_preview():
    sections = _sections(SECRETS)
    raw = json.dumps(old._build_key_backup_payload(sections, "1.3.14"), ensure_ascii=False).encode("utf-8")
    incoming, ignored = backup.parse(raw)
    assert incoming["app.openai_api_key"] == "sk-old-ROUNDTRIP0001"
    assert incoming["app.pexels_api_keys"] == ["pk-one-RT01", "pk-two-RT02"]
    assert incoming["azure.speech_key"] == "az-RT0005"
    # Keys the Studio does not list are reported by name, never written.
    assert all(find(p) is None for p in ignored)


def test_old_key_rule_is_the_same_as_the_old_code():
    for section, key in [("app", "openai_api_key"), ("app", "upload_post_username"), ("azure", "speech_region"),
                         ("app", "llm_provider"), ("app", "pexels_api_keys"), ("app", "hide_config")]:
        assert backup._old_key_rule(section, key) == old._is_backup_config_key(section, key), (section, key)


def test_studio_key_file_has_no_value_the_old_page_would_drop():
    raw_obj = backup.export_keys({**SECRETS, "app.api_key": "   "}, "1.3.14")
    assert "api_key" not in raw_obj["keys"].get("app", {})
    assert raw_obj["keys"]["app"]["upload_post_username"] == "studio-user"


def test_old_settings_preset_is_read_by_studio():
    params = VideoParams(video_subject="Biển sâu", video_language="vi-VN").model_dump(mode="json")
    raw = json.dumps(old._build_settings_preset_payload(params, "1.3.14"), ensure_ascii=False).encode("utf-8")
    back = backup.read_preset(raw)
    assert back["video_subject"] == "Biển sâu"
    assert back["video_language"] == "vi-VN"


def test_studio_refuses_a_preset_with_a_bad_value_without_stack():
    import pytest

    from app.studio.errors import StudioError

    raw = json.dumps({"schema": "moneyprinterturbo.settings-preset", "version": 1,
                      "params": {"video_subject": "x", "video_clip_duration": "nhiều"}}).encode("utf-8")
    with pytest.raises(StudioError) as err:
        backup.read_preset(raw)
    assert err.value.code == "bad_preset"


def test_preset_report_lists_bad_and_unknown_values_instead_of_dropping_them():
    raw = json.dumps({"schema": "moneyprinterturbo.settings-preset", "version": 1, "params": {
        "video_subject": "Biển sâu", "video_clip_duration": "nhiều", "not_a_field": 1,
        "bgm_file": "/Users/x/a.mp3", "video_language": "vi-VN"}}).encode("utf-8")
    rep = backup.read_preset_report(raw)
    assert rep["params"]["video_subject"] == "Biển sâu"
    assert rep["params"]["video_language"] == "vi-VN"
    assert [i["field"] for i in rep["invalid"]] == ["video_clip_duration"]
    assert rep["unknown"] == ["not_a_field"]
    assert rep["excluded"] == ["bgm_file"]
