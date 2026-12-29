"""Config and contract coverage of the paid providers (C-026..C-048, C-091..C-111), without network.

1. Every config key a provider module reads with .get() is on a studio screen (a classic field with writes, or the
   settings catalogue text) or listed in ADVANCED_ONLY with a reason.
2. Every provider has a named test file in test/services that covers its HTTP contract (CONTRACT_TESTS).
3. C-133: the subtitle recogniser passes the configured language to a fake whisper model; nothing is downloaded.
"""

import ast
import pathlib

import pytest

from app.config import config
from app.services import subtitle

ROOT = pathlib.Path(__file__).resolve().parents[2]
PROVIDER_MODULES = [
    "jalapeno_video", "volcengine_seedance", "useapi", "useapi_music", "useapi_audio", "hiapi_video",
    "infistar_video", "modelflare_video", "yir_video", "pixelrouter_video", "martllm_video", "imagineart_video",
    "beatapi_video", "studiorouter_video", "loopling_video", "muapi", "metaso_minimax", "aigei", "codex_image",
    "clipcloud", "sonilo", "loomloom",
]
# Keys a provider module reads that no studio screen names as text. Each one is still a setting of the
# advanced section, or a secret that is only typed into Cài đặt; the reason is written next to it.
ADVANCED_ONLY = {
    "beatapi_api_key": "secret: the screen does not name this key by text; placement UNVERIFIED (grep only).",
    "hiapi_api_key": "secret: the screen does not name this key by text; placement UNVERIFIED (grep only).",
    "modelflare_api_key": "secret: the screen does not name this key by text; placement UNVERIFIED (grep only).",
    "jalapeno_api_key": "shared LLM key reused by Jalapeno video when set; screen placement UNVERIFIED.",
    "volcengine_api_key": "shared Ark key used when the Seedance key is empty; screen placement UNVERIFIED.",
    "volcengine_seedance_resolution": "Seedance resolution: read from config; the screen field is the Jalapeno one for now.",
    "clipcloud_negative_prompt": "ClipCloud negative prompt: advanced config only (no screen field yet).",
    "martllm_video_max_usd": "MartLLM spending cap: advanced config only (no screen field yet).",
    "sonilo_timeout": "Sonilo request timeout: advanced config only.",
    "loomloom_base_url": "LoomLoom service address; screen placement UNVERIFIED (grep only).",
    "loomloom_poll_interval_seconds": "LoomLoom poll timing: advanced config only.",
    "loomloom_request_timeout_seconds": "LoomLoom request timing: advanced config only.",
    "loomloom_run_timeout_seconds": "LoomLoom run timing: advanced config only.",
    "loomloom_video_run_timeout_seconds": "LoomLoom video run timing: advanced config only.",
    "shengsuanyun_api_key": "secret of the LoomLoom account; screen placement UNVERIFIED (grep only).",
}
# Named test file of each provider's HTTP contract (must exist).
CONTRACT_TESTS = {
    "jalapeno_video": "test/services/test_jalapeno.py", "volcengine_seedance": "test/services/test_volcengine_seedance.py",
    "useapi": "test/services/test_useapi.py", "useapi_music": "test/services/test_useapi_music.py",
    "useapi_audio": "test/services/test_useapi_audio.py", "hiapi_video": "test/services/test_hiapi_video.py",
    "infistar_video": "test/services/test_infistar_video.py", "modelflare_video": "test/services/test_modelflare_video.py",
    "yir_video": "test/services/test_yir_video.py", "pixelrouter_video": "test/services/test_pixelrouter_video.py",
    "martllm_video": "test/services/test_martllm_video.py", "imagineart_video": "test/services/test_imagineart_video.py",
    "beatapi_video": "test/services/test_beatapi_video.py", "studiorouter_video": "test/services/test_studiorouter_video.py",
    "loopling_video": "test/services/test_loopling_video.py", "muapi": "test/services/test_muapi.py",
    "metaso_minimax": "test/services/test_metaso_minimax.py", "aigei": "test/services/test_aigei.py",
    "codex_image": "test/services/test_codex_image.py", "clipcloud": "test/services/test_clipcloud_image.py",
    "sonilo": "test/services/test_sonilo.py", "loomloom": "test/services/test_loomloom.py",
}


def _read_keys(module: str) -> set[str]:
    tree = ast.parse((ROOT / "app" / "services" / f"{module}.py").read_text(encoding="utf-8"))
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "get" and node.args:
            arg = node.args[0]
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str) and ast.unparse(node.func.value) in (
                    "config.app", "settings", "values", "snapshot"):
                found.add(arg.value)
    return found


def _screen_text() -> str:
    parts = [p.read_text(encoding="utf-8") for p in (ROOT / "app" / "studio" / "settings").rglob("*.py")]
    parts += [(ROOT / "app" / "studio" / "classic" / name).read_text(encoding="utf-8")
              for name in ("catalogue.py", "sources.py")]
    return "\n".join(parts)


@pytest.mark.parametrize("module", PROVIDER_MODULES)
def test_provider_config_keys_are_on_a_screen_or_listed_as_advanced(module):
    keys = {k for k in _read_keys(module) if k not in ("tls_verify",)}
    text = _screen_text()
    unlisted = sorted(k for k in keys if f'"{k}"' not in text and k not in ADVANCED_ONLY)
    assert not unlisted, f"{module}: config keys neither on a screen nor in ADVANCED_ONLY: {unlisted}"


@pytest.mark.parametrize("module", PROVIDER_MODULES)
def test_provider_has_a_named_contract_test_file(module):
    assert module in CONTRACT_TESTS, f"{module}: no HTTP contract test file named"
    assert (ROOT / CONTRACT_TESTS[module]).is_file(), f"{module}: {CONTRACT_TESTS[module]} does not exist"


def _settings_paths() -> set[str]:
    from app.studio.settings import catalogue as settings_catalogue

    return {f.path for f in settings_catalogue.all_fields()}


# Keys that are not a settings field. Checked against webui/ (the old page): none of them has an editor there.
# They are only in config.toml, as on the old page; the studio must leave them alone when it saves.
FILE_ONLY = {
    "volcengine_seedance_resolution": "config.toml only: the old page has a model widget for Seedance but no resolution widget.",
    "clipcloud_negative_prompt": "config.toml only: no widget in webui/ (grep).",
    "martllm_video_max_usd": "config.toml only: the old page shows the cap in a notice and its error text tells to set it in config.toml.",
    "sonilo_timeout": "config.toml only: no widget in webui/ (grep).",
    "loomloom_base_url": "config.toml only: webui/features/loomloom.py reads it for its cache key; no editor in webui/.",
    "loomloom_poll_interval_seconds": "config.toml only: no widget in webui/ (grep).",
    "loomloom_request_timeout_seconds": "config.toml only: no widget in webui/ (grep).",
    "loomloom_run_timeout_seconds": "config.toml only: no widget in webui/ (grep).",
    "loomloom_video_run_timeout_seconds": "config.toml only: no widget in webui/ (grep).",
}


@pytest.mark.parametrize("key", sorted(ADVANCED_ONLY))
def test_advanced_only_key_is_a_settings_field_or_file_only(key):
    """Every ADVANCED_ONLY key is either a settings field (app.<key>) or listed in FILE_ONLY with its reason."""
    if key in FILE_ONLY:
        assert FILE_ONLY[key].strip()
        assert f"app.{key}" not in _settings_paths()
        return
    assert f"app.{key}" in _settings_paths(), f"{key} is neither a settings field nor in FILE_ONLY"


def test_file_only_keys_are_all_advanced_only_and_not_editable_in_the_settings_catalogue():
    assert set(FILE_ONLY) <= set(ADVANCED_ONLY)
    assert not [k for k in FILE_ONLY if f"app.{k}" in _settings_paths()]


def test_advanced_only_entries_have_reasons():
    assert all(reason.strip() for reason in ADVANCED_ONLY.values())


class _Seg:
    def __init__(self, text, start, end):
        self.text, self.start, self.end, self.words = text, start, end, None


class _Info:
    language = "vi"
    language_probability = 0.99


class _FakeWhisper:
    def __init__(self):
        self.calls = []

    def transcribe(self, audio, **kwargs):
        self.calls.append(kwargs)
        return iter([_Seg(" Xin chào. ", 0.0, 1.2)]), _Info()


def test_c133_whisper_gets_the_configured_language_and_writes_the_subtitle(tmp_path, monkeypatch):
    fake = _FakeWhisper()
    monkeypatch.setattr(subtitle, "model", fake)
    monkeypatch.setattr(subtitle, "_ensure_model_loaded", lambda: True)
    monkeypatch.setitem(config.whisper, "language", "vi")
    monkeypatch.setattr(subtitle, "language", subtitle._INITIAL_LANGUAGE)
    audio = tmp_path / "a.wav"
    audio.write_bytes(b"RIFF")
    out = tmp_path / "a.srt"
    subtitle.create(str(audio), str(out), log_details=False)
    assert fake.calls and fake.calls[0].get("language") == "vi"
    assert "Xin chào." in out.read_text(encoding="utf-8")


def test_c133_auto_language_is_passed_as_no_language(tmp_path, monkeypatch):
    fake = _FakeWhisper()
    monkeypatch.setattr(subtitle, "model", fake)
    monkeypatch.setattr(subtitle, "_ensure_model_loaded", lambda: True)
    monkeypatch.setitem(config.whisper, "language", "")
    monkeypatch.setattr(subtitle, "language", subtitle._INITIAL_LANGUAGE)
    audio = tmp_path / "a.wav"
    audio.write_bytes(b"RIFF")
    subtitle.create(str(audio), str(tmp_path / "b.srt"), log_details=False)
    assert "language" not in fake.calls[0]
