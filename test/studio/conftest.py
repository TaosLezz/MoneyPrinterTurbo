"""Shared fixtures for Studio API tests: offline, everything under tmp_path."""

import copy

import pytest

from app.config import config as cfg


@pytest.fixture(autouse=True)
def config_is_put_back():
    """config.py keeps its sections in module state: a test must not leave a key in them for the next one."""
    names = [name for name in dir(cfg) if isinstance(getattr(cfg, name), cfg._SynchronizedConfig)]
    before = {name: copy.deepcopy(dict(getattr(cfg, name))) for name in names}
    base = copy.deepcopy(dict(cfg._cfg))
    yield
    for name in names:
        section = getattr(cfg, name)
        dict.clear(section)
        dict.update(section, before[name])
    cfg._cfg.clear()
    cfg._cfg.update(base)


@pytest.fixture
def studio_home(tmp_path, monkeypatch):
    home = tmp_path / "creative"
    (home / "videos").mkdir(parents=True)
    (home / "models").mkdir(parents=True)
    monkeypatch.setenv("MPT_CREATIVE_HOME", str(home))
    monkeypatch.delenv("MPT_STUDIO_TOKEN", raising=False)
    return home


@pytest.fixture
def client(studio_home):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from app.controllers import studio

    from app.studio.errors import StudioError

    app = FastAPI()
    app.add_exception_handler(StudioError, studio.error_response)
    app.include_router(studio.build())
    return TestClient(app, base_url="http://127.0.0.1")  # loopback Host: studio host guard


@pytest.fixture
def jobs_home(tmp_path, monkeypatch):
    """Runner data under tmp_path. Children are stopped at the end of each test."""
    root = tmp_path / "jobs"
    monkeypatch.setenv("MPT_STUDIO_JOBS", str(root))
    from app.studio import background

    background._RECORD_CACHE.clear()
    yield root
    for engine_folder in root.glob("*") if root.exists() else []:
        for run in engine_folder.glob("*"):
            if (run / "job.json").exists():
                try:
                    background.cancel(run)
                except Exception:
                    pass


# Fake config.toml for the settings tests (shared by test_settings_preservation and test_settings_actions).

FAKE = (
    "\ufeff"
    "# Cấu hình thử nghiệm: có chú thích, tiếng Việt và đường dẫn Windows\n"
    "[app]\n"
    "hide_config = false\n"
    "api_key = \"sk-fake-SECRET0001\"\n"
    "max_concurrent_tasks = 2\n"
    "video_dir = \"C:\\\\Users\\\\nguoi-dung\\\\videos\"\n"
    "absolute_model_dir = \"/opt/mpt/models\"\n"
    "custom_unknown_flag = \"giữ nguyên\"\n"
    "pexels_api_keys = [\"pk-one-SECRET0002\"]\n"
    "[diagnostics]\n"
    "log_requests = false\n"
    "[ui]\n"
    "language = \"vi\"\n"
    "[unknown_section]\n"
    "keep_me = 42\n"
)


@pytest.fixture
def fake(tmp_path, monkeypatch):
    path = tmp_path / "config.toml"
    path.write_bytes(FAKE.encode("utf-8"))
    monkeypatch.setattr(cfg, "config_file", str(path))
    monkeypatch.setattr(cfg, "root_dir", str(tmp_path))
    saved_cfg = {k: (dict(v) if isinstance(v, dict) else v) for k, v in cfg._cfg.items()}
    sections = {name: dict(getattr(cfg, name)) for name in ("app", "ui", "diagnostics")}
    parsed = cfg._load_toml_config(str(path))
    cfg._cfg.clear()
    cfg._cfg.update(parsed)
    for name in sections:
        obj = getattr(cfg, name)
        dict.clear(obj)
        dict.update(obj, parsed.get(name, {}))
    yield path
    cfg._cfg.clear()
    cfg._cfg.update(saved_cfg)
    for name, body in sections.items():
        obj = getattr(cfg, name)
        dict.clear(obj)
        dict.update(obj, body)
