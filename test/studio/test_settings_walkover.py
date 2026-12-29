"""Walk-over of the old settings pages: every config key they read or write is on the Studio settings screen.

Method: the keys are the sections and keys of ``config.example.toml`` (read with tomllib; config.toml is never
opened). A key counts as used by the old pages when its name appears as a string literal in ``webui/settings/**``.
Such a key must be in the catalogue (``app/studio/settings/catalogue.py``) or in ``EXCLUDED`` with a reason.
Limit: keys built at run time from a variable (f-strings) are only checked through their literal names, so
the provider keys of ``provider_fields.py`` are also asserted by name below.
"""

import ast
import re
import tomllib
from pathlib import Path

from app.studio.settings.catalogue import ALL_FIELDS, CATALOGUE

ROOT = Path(__file__).resolve().parents[2]
SETTINGS_FILES = sorted((ROOT / "webui" / "settings").rglob("*.py"))
EXAMPLE = ROOT / "config.example.toml"

# Sections the old settings pages write to (config.example.toml sections, plus the top level).
SECTIONS = ("app", "ui", "diagnostics", "azure", "siliconflow", "minimax_tts", "elevenlabs", "fish_audio",
            "voxcpm", "aniwaffle", "chatterbox", "kokoro")

# Keys the old pages read but the Studio does not show. Each has a reason; the list must stay short.
EXCLUDED: dict[str, str] = {
    "app.api_key": "Khóa bảo vệ API: có trong mục Nâng cao, không phải khóa nhà cung cấp.",
    "app.video_source": "Nguồn video đang dùng: chọn theo từng video, không lưu trong cấu hình.",
    "fish_audio.voices": "Giọng Fish Audio: trang cũ không có ô nhập; giọng được chọn theo từng video.",
}


def _example_keys() -> set[str]:
    data = tomllib.loads(EXAMPLE.read_text(encoding="utf-8"))
    out = set()
    for name, body in data.items():
        if isinstance(body, dict) and name in SECTIONS:
            out.update(f"{name}.{k}" for k in body)
        elif not isinstance(body, dict) and name == "log_level":
            out.add("log_level")
    return out


def _literals() -> set[str]:
    out: set[str] = set()
    for path in SETTINGS_FILES:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and re.fullmatch(r"[a-z][a-z0-9_]*", node.value):
                out.add(node.value)
    return out


def _catalogue_paths() -> set[str]:
    return {f.path for f in ALL_FIELDS}


def test_every_config_key_of_the_old_settings_pages_is_on_the_studio_screen():
    literals = _literals()
    used = {p for p in _example_keys() if p.split(".")[-1] in literals and p.split(".")[0] in SECTIONS}
    missing = sorted(p for p in used if p not in _catalogue_paths() and p not in EXCLUDED)
    assert not missing, f"keys of the old settings pages missing on the Studio screen: {missing}"


def test_exclusions_are_real_and_have_reasons():
    catalogue = _catalogue_paths()
    for path, reason in EXCLUDED.items():
        assert reason.strip(), path
        if path in catalogue:
            continue
        # An excluded key that is neither on the screen nor in the example file is stale.
        assert path in _example_keys(), f"stale exclusion {path}"


def test_provider_keys_named_by_the_old_pages_are_on_the_screen():
    must = {
        "app.metaso_minimax_api_key", "app.metaso_minimax_base_url", "app.metaso_minimax_resolution",
        "app.ofox_api_key", "app.ofox_base_url", "app.ofox_text_to_video_model", "app.ofox_provider",
        "app.infistar_video_api_key", "app.infistar_video_base_url",
        "app.muapi_api_key", "app.muapi_base_url", "app.muapi_resolution",
        "app.jalapeno_video_model", "app.jalapeno_video_resolution", "app.jalapeno_video_base_url",
        "app.useapi_api_token", "app.useapi_video_model", "app.useapi_resolution", "app.useapi_image_model",
        "app.volcengine_seedance_api_key", "app.volcengine_seedance_model", "app.volcengine_seedance_base_url",
        "app.clipcloud_api_key", "app.clipcloud_style", "app.aigei_api_key", "app.loomloom_api_token",
        "app.openai_image_base_url", "app.openai_image_model", "app.openai_image_size",
        "app.openai_image_prompt_template", "app.codex_image_timeout",
        "minimax_tts.api_key", "minimax_tts.base_url", "elevenlabs.api_key", "fish_audio.api_key",
        "app.mimo_tts_model_name", "voxcpm.base_url", "minimax_tts.model_id",
        "ui.hide_log", "ui.tts_server", "ui.language", "diagnostics.log_level",
    }
    assert must <= _catalogue_paths(), sorted(must - _catalogue_paths())


def test_catalogue_sections_have_no_duplicate_paths():
    seen = []
    for section in CATALOGUE:
        seen.extend(f.path for f in section.fields)
    assert len(seen) == len(set(seen))
