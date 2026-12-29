"""Connection test, model lists, logins, caches and the studio status. Offline: every engine is a fake."""

import threading
import time
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

from app.controllers.studio import settings as settings_routes
from app.services import chatgpt_oauth, cache_manager, codex_oauth, kimi_code_oauth, llm
from app.studio import system
from app.studio.errors import StudioError
from app.studio.settings import caches, connection, models, oauth


@pytest.fixture(autouse=True)
def no_real_login(monkeypatch):
    """Every login status is answered by a fake: no network, no token store, no browser."""
    oauth._flows.clear()
    oauth._messages.clear()
    monkeypatch.setattr(chatgpt_oauth, "account_details", lambda: {"connected": False, "authorized": False, "email": ""})
    monkeypatch.setattr(codex_oauth, "account_status", lambda: False)
    monkeypatch.setattr(kimi_code_oauth, "is_authorized", lambda: False)


def _client():
    app = FastAPI()
    app.include_router(settings_routes.router, prefix="/api/v1/studio")

    @app.exception_handler(StudioError)
    async def _studio_error(_request, exc: StudioError):
        return JSONResponse(status_code=exc.status, content={"code": exc.code, "message": exc.message})

    return TestClient(app, base_url="http://127.0.0.1")


# ---- 1. connection test ----------------------------------------------------------------------

def test_llm_test_refuses_without_paid_confirmation(fake):
    c = _client()
    r = c.post("/api/v1/studio/settings/connection/llm", json={"provider": "openai", "confirm_paid": False})
    assert r.status_code == 422 and r.json()["code"] == "confirm_required"


def test_llm_test_rejects_unknown_provider(fake):
    c = _client()
    r = c.post("/api/v1/studio/settings/connection/llm", json={"provider": "nope", "confirm_paid": True})
    assert r.status_code == 422 and r.json()["code"] == "unknown_provider"


def test_llm_test_runs_once_and_reports_plain_result(fake, monkeypatch):
    gate = threading.Event()
    calls = []

    def fake_test(app_config=None):
        calls.append(app_config["llm_provider"])
        gate.wait(2)
        return True, "", 0.5

    monkeypatch.setattr(llm, "test_connection", fake_test)
    c = _client()
    first = c.post("/api/v1/studio/settings/connection/llm", json={"provider": "openai", "confirm_paid": True}).json()
    second = c.post("/api/v1/studio/settings/connection/llm", json={"provider": "openai", "confirm_paid": True}).json()
    assert first["id"] == second["id"] and first["state"] == "running"
    gate.set()
    for _ in range(100):
        body = c.get(f"/api/v1/studio/settings/connection/{first['id']}").json()
        if body["state"] != "running":
            break
        time.sleep(0.02)
    assert body["state"] == "done" and body["ok"] is True and body["message"] == ""
    assert calls == ["openai"]


def test_llm_test_failure_is_shown_in_plain_words(fake, monkeypatch):
    monkeypatch.setattr(llm, "test_connection", lambda app_config=None: (False, "Khóa API không đúng.", 0.1))
    c = _client()
    job = c.post("/api/v1/studio/settings/connection/llm", json={"provider": "openai", "confirm_paid": True}).json()
    for _ in range(100):
        body = c.get(f"/api/v1/studio/settings/connection/{job['id']}").json()
        if body["state"] != "running":
            break
        time.sleep(0.02)
    assert body["ok"] is False and body["message"] == "Khóa API không đúng."


def test_llm_test_cancel_drops_the_late_answer(fake, monkeypatch):
    gate = threading.Event()
    monkeypatch.setattr(llm, "test_connection", lambda app_config=None: (gate.wait(2), "", 0.1)[1:] and (True, "", 0.1))
    c = _client()
    job = c.post("/api/v1/studio/settings/connection/llm", json={"provider": "openai", "confirm_paid": True}).json()
    cancelled = c.post(f"/api/v1/studio/settings/connection/{job['id']}/cancel").json()
    assert cancelled["state"] == "cancelled"
    gate.set()
    time.sleep(0.1)
    assert c.get(f"/api/v1/studio/settings/connection/{job['id']}").json()["state"] == "cancelled"


def test_llm_test_times_out_for_the_screen(fake, monkeypatch):
    monkeypatch.setattr(llm, "test_connection", lambda app_config=None: (time.sleep(0.3), (True, "", 0.1))[1])
    monkeypatch.setattr(connection, "WAIT_LIMIT_SECONDS", 0.05)
    c = _client()
    job = c.post("/api/v1/studio/settings/connection/llm", json={"provider": "openai", "confirm_paid": True}).json()
    time.sleep(0.1)
    assert c.get(f"/api/v1/studio/settings/connection/{job['id']}").json()["state"] == "timeout"


def test_unknown_test_id_is_404(fake):
    assert _client().get("/api/v1/studio/settings/connection/deadbeef").status_code == 404


# ---- 2. model lists ----------------------------------------------------------------------------

def test_models_without_key_say_so_and_keep_free_input(fake):
    body = _client().get("/api/v1/studio/settings/models/llm", params={"provider": "openai"}).json()
    assert body["supported"] is False and body["models"] == [] and "khóa api" in body["reason"].lower()


def test_models_list_from_provider_with_stored_key(fake, monkeypatch):
    from app.config import config as cfg
    from app.models.llm_provider import LLM_PROVIDER_REGISTRY

    spec = next(p for p in LLM_PROVIDER_REGISTRY if p.provider_id == "openai")
    dict.__setitem__(cfg.app, spec.config_key("api_key"), "sk-live-TEST")
    seen = {}

    def fake_get(url, headers=None, timeout=None):
        seen["url"], seen["auth"] = url, headers.get("Authorization")
        return SimpleNamespace(status_code=200, json=lambda: {"data": [{"id": "b-model"}, {"id": "a-model"}, {"x": 1}]})

    monkeypatch.setattr(models.requests, "get", fake_get)
    body = _client().get("/api/v1/studio/settings/models/llm", params={"provider": "openai"}).json()
    assert body == {"supported": True, "models": ["a-model", "b-model"], "reason": "", "error": False}
    assert seen["url"].endswith("/models") and seen["auth"] == "Bearer sk-live-TEST"


def test_models_bad_key_is_reported_without_the_key(fake, monkeypatch):
    from app.config import config as cfg
    from app.models.llm_provider import LLM_PROVIDER_REGISTRY

    spec = next(p for p in LLM_PROVIDER_REGISTRY if p.provider_id == "openai")
    dict.__setitem__(cfg.app, spec.config_key("api_key"), "sk-live-TEST")
    monkeypatch.setattr(models.requests, "get", lambda *a, **k: SimpleNamespace(status_code=401))
    body = _client().get("/api/v1/studio/settings/models/llm", params={"provider": "openai"}).json()
    assert body["error"] is True and "sk-live-TEST" not in str(body)


def test_media_models_are_honest_not_invented(fake):
    body = _client().get("/api/v1/studio/settings/models/tts", params={"provider": "azure-tts-v1"}).json()
    assert body["supported"] is False and body["models"] == []


# ---- 3. logins -------------------------------------------------------------------------------

def test_chatgpt_login_start_poll_cancel_disconnect(fake, monkeypatch):
    state = {"done": False, "cancelled": False, "disconnected": False}
    monkeypatch.setattr(chatgpt_oauth, "begin_login", lambda **kw: {"id": "x", "authorize_url": "https://auth.example/authorize?state=abc"})
    monkeypatch.setattr(chatgpt_oauth, "poll_login", lambda flow: state["done"])
    monkeypatch.setattr(chatgpt_oauth, "cancel_login", lambda flow: state.update(cancelled=True))
    monkeypatch.setattr(chatgpt_oauth, "disconnect", lambda: state.update(disconnected=True) or True)
    monkeypatch.setattr(chatgpt_oauth, "account_details", lambda: {"connected": False, "authorized": state["done"], "email": "a@b.c"})
    c = _client()
    s = c.post("/api/v1/studio/settings/logins/chatgpt/start").json()
    assert s["pending"] is True and s["open_url"].startswith("https://auth.example/")
    assert "token" not in str(s).lower()
    assert c.post("/api/v1/studio/settings/logins/chatgpt/poll").json()["pending"] is True
    state["done"] = True
    done = c.post("/api/v1/studio/settings/logins/chatgpt/poll").json()
    assert done["pending"] is False and done["level"] == "success"
    c.post("/api/v1/studio/settings/logins/chatgpt/disconnect")
    assert state["disconnected"] is True


def test_chatgpt_login_cancel_stops_the_flow(fake, monkeypatch):
    seen = {}
    monkeypatch.setattr(chatgpt_oauth, "begin_login", lambda **kw: {"id": "y", "authorize_url": "https://auth.example/a"})
    monkeypatch.setattr(chatgpt_oauth, "cancel_login", lambda flow: seen.setdefault("flow", flow["id"]))
    c = _client()
    c.post("/api/v1/studio/settings/logins/chatgpt/start")
    body = c.post("/api/v1/studio/settings/logins/chatgpt/cancel").json()
    assert body["pending"] is False and seen["flow"] == "y"


def test_codex_device_flow_shows_code_only(fake, monkeypatch):
    monkeypatch.setattr(codex_oauth, "request_device_code", lambda: {
        "user_code": "ABCD-1234", "device_auth_id": "secret-device", "interval": 5, "expires_at": time.time() + 600})
    monkeypatch.setattr(codex_oauth, "account_status", lambda: False)
    c = _client()
    body = c.post("/api/v1/studio/settings/logins/codex/start").json()
    assert body["user_code"] == "ABCD-1234" and body["open_url"] == codex_oauth.VERIFY_URL
    assert "secret-device" not in str(body)


def test_codex_failure_is_plain(fake, monkeypatch):
    def boom():
        raise codex_oauth.CodexError("codex.oauth.expired")
    monkeypatch.setattr(codex_oauth, "request_device_code", boom)
    body = _client().post("/api/v1/studio/settings/logins/codex/start").json()
    assert body["level"] == "error" and body["pending"] is False and body["message"]


def test_kimi_start_uses_only_a_known_region(fake, monkeypatch):
    seen = {}

    def fake_request(region):
        seen["region"] = region
        return {"device_code": "dev", "user_code": "KIMI-1", "verification_uri_complete": "https://kimi.example/v",
                "expires_in": 600, "interval": 5}

    monkeypatch.setattr(kimi_code_oauth, "request_device_code", fake_request)
    monkeypatch.setattr(kimi_code_oauth, "is_authorized", lambda: False)
    body = _client().post("/api/v1/studio/settings/logins/kimi/start", json={"region": "../../etc"}).json()
    assert seen["region"] in kimi_code_oauth.region_ids()
    assert body["user_code"] == "KIMI-1" and "dev" not in str(body)


def test_kimi_disconnect_clears_credentials(fake, monkeypatch):
    seen = {}
    monkeypatch.setattr(kimi_code_oauth, "clear_credentials", lambda: seen.setdefault("cleared", True))
    monkeypatch.setattr(kimi_code_oauth, "is_authorized", lambda: False)
    _client().post("/api/v1/studio/settings/logins/kimi/disconnect")
    assert seen["cleared"] is True


def test_unknown_login_is_404(fake):
    assert _client().get("/api/v1/studio/settings/logins/unknown").status_code == 404


# ---- 4. caches -------------------------------------------------------------------------------

@pytest.fixture
def cache_dirs(tmp_path, monkeypatch):
    video = tmp_path / "cache_videos"
    search = tmp_path / "cache_material_search"
    video.mkdir()
    search.mkdir()
    monkeypatch.setattr(cache_manager, "video_cache_dir", lambda: str(video))
    monkeypatch.setattr(caches, "_search_dir", lambda: search)
    return video, search


def test_cache_stats_read_only(fake, cache_dirs):
    video, search = cache_dirs
    (video / ("vid-" + "b" * 32 + ".mp4")).write_bytes(b"x" * 10)
    (search / ("c" * 64 + ".json")).write_bytes(b"y" * 5)
    body = _client().get("/api/v1/studio/settings/caches").json()
    by = {c["cache"]: c for c in body["caches"]}
    assert by["video"]["file_count"] == 1 and by["video"]["total_size"] == 10
    assert by["material_search"]["file_count"] == 1 and by["material_search"]["total_size"] == 5
    assert body["ranges"] == [7, 30, 90, None]


def test_cache_clear_needs_confirmation_and_deletes_nothing_by_default(fake, cache_dirs):
    video, _ = cache_dirs
    clip = video / ("vid-" + "d" * 32 + ".mp4")
    clip.write_bytes(b"x")
    c = _client()
    r = c.post("/api/v1/studio/settings/caches/video/clear", json={"max_age_days": None})
    assert r.status_code == 422 and clip.exists()
    r = c.post("/api/v1/studio/settings/caches/video/clear", json={"max_age_days": None, "confirm": False})
    assert r.status_code == 422 and clip.exists()


def test_cache_clear_touches_only_cache_files(fake, cache_dirs, tmp_path):
    video, search = cache_dirs
    clip = video / ("vid-" + "e" * 32 + ".mp4")
    clip.write_bytes(b"x")
    other = video / "notes.txt"
    other.write_text("keep", encoding="utf-8")
    hit = search / ("f" * 64 + ".json")
    hit.write_text("{}", encoding="utf-8")
    keep_search = search / "not-a-cache.json"
    keep_search.write_text("{}", encoding="utf-8")
    projects = tmp_path / "projects" / "p1"
    projects.mkdir(parents=True)
    (projects / "final.mp4").write_bytes(b"film")
    c = _client()
    r = c.post("/api/v1/studio/settings/caches/material_search/clear", json={"max_age_days": None, "confirm": True}).json()
    assert r["deleted_count"] == 1 and not hit.exists() and keep_search.exists()
    r = c.post("/api/v1/studio/settings/caches/video/clear", json={"max_age_days": None, "confirm": True}).json()
    assert r["deleted_count"] == 1 and not clip.exists()
    assert other.exists() and (projects / "final.mp4").exists()


def test_cache_clear_rejects_unknown_range_and_cache(fake, cache_dirs):
    c = _client()
    assert c.post("/api/v1/studio/settings/caches/video/clear", json={"max_age_days": 3, "confirm": True}).status_code == 422
    assert c.post("/api/v1/studio/settings/caches/projects/clear", json={"max_age_days": None, "confirm": True}).status_code == 404


# ---- 5. studio status ------------------------------------------------------------------------

def test_studio_status_is_read_only_and_shows_no_paths(fake, monkeypatch):
    monkeypatch.setattr(system, "capabilities", lambda refresh=False: [
        system.Capability("ollama", "Ollama", "missing", "Chưa chạy", "Mở Ollama", settings="/settings/llm"),
        system.Capability("gpu", "Card đồ họa", "missing", "Không thấy NVIDIA"),
    ])
    monkeypatch.setattr(system, "gpu_status", lambda: None)
    body = _client().get("/api/v1/studio/settings/studio").json()
    assert [c["id"] for c in body["capabilities"]] == ["ollama", "gpu"]
    assert body["comfyui"]["configured"] is False
    assert all("/" not in v["where"] or v["where"].startswith(("storage", "Thư mục riêng")) for v in body["vn_folders"])
