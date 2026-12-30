"""Home page API: plan, consent, adapters (fake engines) and restart-safe idempotency."""

import threading

import pytest

from app.studio.create import local as local_service
from app.studio.create import options as options_service
from app.studio.create import quick as quick_service
from app.studio.create.rules import Readiness, VoicePick


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    """No real config, no real Studio Việt folder, storage in tmp_path."""
    from app.config import config
    import app.paths

    monkeypatch.setitem(config.app, "api_key", "")
    monkeypatch.setattr(app.paths, "storage_root", lambda: tmp_path)
    monkeypatch.setattr(quick_service, "vn_labels", lambda: {"Ly": "Ly · giọng miền Bắc", "Ngoc": "Ngọc"})


@pytest.fixture
def ready(monkeypatch):
    state = {
        "local": Readiness(True, True),
        "review": Readiness(True, True),
        "creative": Readiness(True, True),
        "sitcom": Readiness(True, True),
        "stock": Readiness(True, True),
    }
    monkeypatch.setattr(options_service, "readiness", lambda: state)
    monkeypatch.setattr(options_service.writers_service, "readiness",
                        lambda: type("R", (), {"ready": True, "paid": [], "missing": ""})())
    return state


def _post(client, path, payload):
    return client.post(f"/api/v1/studio/create/{path}", json=payload)


def test_home_counts_are_accepted_by_plan_for_every_style(client, ready, monkeypatch):
    monkeypatch.setattr(quick_service, "pick_vn_voice", lambda *a, **kw: VoicePick(id="Ly", name="Ly"))
    monkeypatch.setattr(quick_service, "pick_stock_voice", lambda *a: VoicePick(id="Ly", name="Ly"))
    for option in client.get("/api/v1/studio/create/options").json():
        style = option["style"]
        count = option["home_max_count"]
        assert count == (1 if style in ("auto", "review") else 10)
        assert count <= option["max_count"]
        response = _post(client, "plan", {"topic": "Vàng", "style": style, "count": count})
        assert response.status_code == 200
        assert response.json()["count"] == count


def test_options_lists_every_style_with_state(client, monkeypatch):
    monkeypatch.setattr(options_service, "readiness", lambda: {
        "local": Readiness(False, True, "Chưa cài giọng đọc tiếng Việt VieNeu.", "/settings/tts"),
        "review": Readiness(False, True, "Chưa cài giọng đọc tiếng Việt VieNeu.", "/settings/tts"),
        "creative": Readiness(True, True),
        "sitcom": Readiness(True, True),
        "stock": Readiness(True, True),
    })
    body = client.get("/api/v1/studio/create/options").json()
    styles = {item["style"]: item for item in body}
    assert set(styles) == {"auto", "local", "review", "creative", "sitcom", "stock"}
    assert styles["creative"]["state"] == "ready"
    assert styles["local"]["state"] == "missing"
    assert styles["local"]["settings"] == "/settings/tts"
    assert styles["local"]["accepts_script"] is True
    assert styles["creative"]["accepts_script"] is False


def test_plan_starts_nothing_and_explains(client, ready, monkeypatch):
    called = []
    monkeypatch.setitem(quick_service.ENGINES, "creative", lambda start: called.append(start) or {})
    body = _post(client, "plan", {"topic": "Tại sao vàng tăng giá?"}).json()
    assert body["style"] == "creative"
    assert body["problems"] == []
    assert called == []


def test_plan_names_the_voice_it_will_use(client, ready):
    body = _post(client, "plan", {"topic": "Tại sao vàng tăng giá?", "style": "local", "voice": "auto"}).json()
    assert body["voice_id"] == "Ly"
    assert body["voice_name"] == "Ly · giọng miền Bắc"
    assert body["problems"] == []


def test_plan_without_any_vietnamese_voice_links_to_settings(client, ready, monkeypatch):
    monkeypatch.setattr(quick_service, "vn_labels", lambda: {})
    body = _post(client, "plan", {"topic": "x", "style": "local"}).json()
    assert body["problems"][0]["settings"] == "/settings/tts"


def test_invalid_style_is_a_clear_400(client, ready):
    assert _post(client, "plan", {"topic": "x", "style": "nope"}).status_code == 400


def test_quick_refuses_an_unwired_style(client, ready, monkeypatch):
    ready["sitcom"] = Readiness(True, False)
    response = _post(client, "quick", {"topic": "x", "style": "sitcom"})
    assert response.status_code == 409
    assert response.json()["data"]["code"] == "not_ready"


def test_quick_needs_consent_for_paid_writers(client, ready, monkeypatch):
    monkeypatch.setattr(options_service.writers_service, "readiness",
                        lambda: type("R", (), {"ready": True, "paid": ["API X"], "missing": ""})())
    response = _post(client, "quick", {"topic": "x", "style": "creative"})
    assert response.status_code == 409
    assert response.json()["data"]["code"] == "consent_required"


def test_script_is_passed_to_studio_viet_and_said_unused_elsewhere(client, ready, monkeypatch):
    seen = []
    monkeypatch.setitem(quick_service.ENGINES, "local", lambda start: seen.append(start) or {"job_ids": ["local:1"], "project_id": None, "batch_id": None})
    monkeypatch.setitem(quick_service.ENGINES, "creative", lambda start: seen.append(start) or {"job_ids": [], "project_id": "p", "batch_id": None})
    script = "Dòng một.\nDòng hai.\nDòng ba.\nDòng bốn.\nDòng năm.\nDòng sáu."
    _post(client, "quick", {"topic": "Biển", "style": "local", "script": script, "seconds": 30})
    assert seen[-1].script == script and seen[-1].seconds == 30
    body = _post(client, "plan", {"topic": "Biển", "style": "creative", "script": script}).json()
    assert body["script_used"] is False
    assert any("không được dùng" in w for w in body["warnings"])
    _post(client, "quick", {"topic": "Biển", "style": "creative", "script": script})
    assert seen[-1].script == ""


def test_script_with_the_wrong_line_count_blocks_before_the_start(client, ready, monkeypatch):
    monkeypatch.setitem(quick_service.ENGINES, "local", lambda start: pytest.fail("must not start"))
    body = _post(client, "plan", {"topic": "Biển", "style": "local", "script": "chỉ một dòng", "seconds": 30}).json()
    assert body["problems"] and "dòng lời đọc" in body["problems"][0]["message"]


def test_creative_builds_the_film_and_uses_a_batch_for_several(client, ready, monkeypatch):
    from app.studio.creative import requests as creative_requests
    from app.studio import batches

    made = []

    class Detail:
        id = "req-1"
        job_id = "creative:1"

    monkeypatch.setattr(creative_requests, "create", lambda body: made.append(body) or Detail())
    _post(client, "quick", {"topic": "Vàng", "style": "creative", "seconds": 30})
    assert made[-1].build is True and made[-1].count == 1

    batched = []

    class Batch:
        id = "batch-1"

    monkeypatch.setattr(batches, "create", lambda body: batched.append(body) or Batch())
    out = _post(client, "quick", {"topic": "Vàng", "style": "creative", "count": 3}).json()
    assert out["batch_id"] == "batch-1" and out["job_ids"] == []
    assert batched[-1].options.count == 3 and batched[-1].auto is True


def test_review_goes_to_studio_viet_with_the_review_style(client, ready, monkeypatch):
    seen = []

    class Run:
        run_id = "r9"

    monkeypatch.setattr(local_service, "start", lambda body: seen.append(body) or Run())
    out = _post(client, "quick", {"topic": "Phim", "style": "review", "seconds": 20}).json()
    assert out["job_ids"] == ["vietnamese:r9"]
    assert seen[-1].style == "review"


def test_stock_uses_the_classic_engine_with_a_free_source_and_no_script(client, ready, monkeypatch):
    from app.controllers.studio import classic as classic_controller
    from app.studio.classic import admission

    sent = []

    class Out:
        task_id = "task-7"
        rejoined = False

    monkeypatch.setattr(options_service, "free_stock_source", lambda: ("pexels", "Pexels"))
    monkeypatch.setattr(admission, "check", lambda params: type("C", (), {"signature": "a" * 64, "consents": []})())
    monkeypatch.setattr(classic_controller, "generate", lambda body: sent.append(body) or Out())
    monkeypatch.setattr(quick_service, "free_stock_source", lambda: ("pexels", "Pexels"), raising=False)
    ready["stock"] = Readiness(True, True)
    res = _post(client, "quick", {"topic": "Biển", "style": "stock", "script": "a\nb\nc"})
    out = res.json()
    assert res.status_code == 200, out
    assert out["job_ids"] == ["classic:task-7"]
    params = sent[-1].params
    assert params.video_source == "pexels"
    assert params.video_subject == "Biển"
    assert params.video_script == ""
    assert params.voice_name.startswith("vi-VN")


def test_quick_starts_once_per_idempotency_key(client, ready, monkeypatch):
    calls = []

    def fake(start):
        calls.append(start)
        return {"job_ids": ["creative:1"], "project_id": "p1", "batch_id": None}

    monkeypatch.setitem(quick_service.ENGINES, "creative", fake)
    payload = {"topic": "x", "style": "creative", "idempotency_key": "home-k1-aaaa"}
    first = _post(client, "quick", payload).json()
    second = _post(client, "quick", payload).json()
    assert first == second == {"job_ids": ["creative:1"], "project_id": "p1", "batch_id": None}
    assert len(calls) == 1


def test_a_replay_survives_a_new_process(client, ready, monkeypatch, tmp_path):
    """The claim lives in a file: a restarted server (cleared module state) still answers the same start."""
    calls = []
    monkeypatch.setitem(quick_service.ENGINES, "creative",
                        lambda start: calls.append(start) or {"job_ids": [], "project_id": "p2", "batch_id": None})
    payload = {"topic": "x", "style": "creative", "idempotency_key": "home-k2-bbbb"}
    _post(client, "quick", payload)
    assert (tmp_path / "studio" / "create" / "quick_starts.json").is_file()
    monkeypatch.setattr(quick_service, "_LOCK", threading.Lock())  # a fresh lock, as after a restart
    again = _post(client, "quick", payload).json()
    assert again["project_id"] == "p2" and len(calls) == 1


def test_same_key_with_another_request_is_refused(client, ready, monkeypatch):
    monkeypatch.setitem(quick_service.ENGINES, "creative",
                        lambda start: {"job_ids": [], "project_id": "p3", "batch_id": None})
    _post(client, "quick", {"topic": "x", "style": "creative", "idempotency_key": "home-k3-cccc"})
    response = _post(client, "quick", {"topic": "y", "style": "creative", "idempotency_key": "home-k3-cccc"})
    assert response.status_code == 409
    assert response.json()["data"]["code"] == "idempotency_conflict"


def test_a_start_still_running_is_not_started_twice(client, ready, monkeypatch):
    calls = []
    monkeypatch.setitem(quick_service.ENGINES, "creative",
                        lambda start: calls.append(start) or {"job_ids": [], "project_id": "p4", "batch_id": None})
    quick_service.claim("home-k4-dddd", quick_service.fingerprint({"topic": "x", "style": "creative"}))
    response = _post(client, "quick", {"topic": "x", "style": "creative", "idempotency_key": "home-k4-dddd"})
    assert response.status_code == 409 and calls == []


def test_a_failed_start_releases_the_key(client, ready, monkeypatch):
    def boom(start):
        raise RuntimeError("engine down")

    monkeypatch.setitem(quick_service.ENGINES, "creative", boom)
    response = _post(client, "quick", {"topic": "x", "style": "creative", "idempotency_key": "home-k5-eeee"})
    assert response.status_code == 409
    monkeypatch.setitem(quick_service.ENGINES, "creative",
                        lambda start: {"job_ids": [], "project_id": "p5", "batch_id": None})
    assert _post(client, "quick", {"topic": "x", "style": "creative", "idempotency_key": "home-k5-eeee"}).json()["project_id"] == "p5"


def test_local_start_uses_its_own_start_with_a_stable_key(client, ready, monkeypatch):
    seen = []

    class Run:
        run_id = "r1"

    monkeypatch.setattr(local_service, "start", lambda body: seen.append(body) or Run())
    payload = {"topic": "Biển", "style": "local", "voice": "Ly", "seconds": 30}
    out = _post(client, "quick", payload).json()
    assert out["job_ids"] == ["vietnamese:r1"]
    assert seen[-1].voice == "Ly" and seen[-1].seconds == 30
    assert seen[-1].script is None  # no pasted script: the writer writes it
    _post(client, "quick", {**payload, "idempotency_key": "home-local-k1"})
    _post(client, "quick", {**payload, "idempotency_key": "home-local-k1"})
    assert len(seen) == 2  # the second identical call is a replay


def test_voice_pick_prefers_the_recommendation_then_the_default(monkeypatch):
    from app.studio.create import quick

    monkeypatch.setattr(quick, "vn_labels", lambda: {"Ly": "Ly", "Ngoc": "Ngọc", "v3:Quỳnh Anh": "Quỳnh Anh"})
    import vn.trends as trends

    monkeypatch.setattr(trends, "recommend", lambda topic, labels: "Ngoc")
    assert quick.pick_vn_voice("x", "auto", review=False) == VoicePick(id="Ngoc", name="Ngọc", how="trending")
    monkeypatch.setattr(trends, "recommend", lambda topic, labels: None)
    assert quick.pick_vn_voice("x", "auto", review=True).id == "v3:Quỳnh Anh"
    assert quick.pick_vn_voice("x", "auto", review=False).id == "Ly"
    assert quick.pick_vn_voice("x", "Ngoc", review=False).how == "chosen"
    assert quick.pick_vn_voice("x", "Đã xóa", review=False).problem is not None


def test_stock_with_a_remote_script_writer_needs_consent_first(client, ready, monkeypatch):
    from app.controllers.studio import classic as classic_controller
    from app.studio.classic import admission

    flag = type("K", (), {"flag": "script_llm", "signature": "b" * 64})()
    monkeypatch.setattr(options_service, "free_stock_source", lambda: ("pexels", "Pexels"))
    monkeypatch.setattr(admission, "check", lambda params: type("C", (), {"signature": "b" * 64, "consents": [flag]})())
    monkeypatch.setattr(classic_controller, "generate", lambda body: pytest.fail("must not start"))
    ready["stock"] = Readiness(True, True)
    response = _post(client, "quick", {"topic": "Biển", "style": "stock"})
    assert response.status_code == 409
    assert response.json()["data"]["code"] == "consent_required"


def test_every_returned_job_id_resolves_in_the_queue(monkeypatch, tmp_path):
    """Each adapter's job id must be a real queue id: the source of its engine answers for it."""
    from app.studio import jobs as jobs_registry
    from app.studio.engines import vietnamese as vn_engine

    monkeypatch.setattr(vn_engine, "_jobs_dir", lambda: tmp_path / "web_jobs")
    (tmp_path / "web_jobs").mkdir()
    (tmp_path / "web_jobs" / "20261230-run1.log").write_text("STEP plan\n", encoding="utf-8")

    class Run:
        run_id = "20261230-run1"

    monkeypatch.setattr(local_service, "start", lambda body: Run())
    out = quick_service._start_local(quick_service.Start(
        topic="Biển", script="", seconds=20, ratio="9:16", count=1, consent=False, voice_id="Ly", key="k"))
    job_id = out["job_ids"][0]
    source, local = jobs_registry.source_for(job_id)
    assert source.engine == "vietnamese"
    assert source.get(local) is not None  # the id answers 200 in the queue


def test_stock_and_creative_ids_point_to_their_engine(monkeypatch):
    from app.studio import jobs as jobs_registry
    from app.studio.creative import requests as creative_requests
    from app.controllers.studio import classic as classic_controller
    from app.studio.classic import admission

    class Detail:
        id = "dai-duong-beb693"
        job_id = "request:dai-duong-beb693"

    monkeypatch.setattr(creative_requests, "create", lambda body: Detail())
    out = quick_service._start_creative(quick_service.Start(
        topic="Biển", script="", seconds=30, ratio="9:16", count=1, consent=False, voice_id="", key="k"))
    assert out["project_id"] is None
    source, local = jobs_registry.source_for(out["job_ids"][0])
    assert (source.engine, local) == ("creative-request", "dai-duong-beb693")

    class Out:
        task_id = "task-9"

    monkeypatch.setattr(options_service, "free_stock_source", lambda: ("pexels", "Pexels"))
    monkeypatch.setattr(admission, "check", lambda params: type("C", (), {"signature": "a" * 64, "consents": []})())
    monkeypatch.setattr(classic_controller, "generate", lambda body: Out())
    out = quick_service._start_stock(quick_service.Start(
        topic="Biển", script="", seconds=30, ratio="9:16", count=1, consent=False, voice_id="", key="k"))
    source, local = jobs_registry.source_for(out["job_ids"][0])
    assert (source.engine, local) == ("classic", "task-9")


@pytest.mark.parametrize(("style", "limit"), [("sitcom", 80), ("local", 200), ("review", 200)])
def test_plan_checks_single_engine_topic_length(client, ready, style, limit, monkeypatch):
    monkeypatch.setattr(quick_service, "pick_vn_voice", lambda *a, **kw: VoicePick(id="Ly", name="Ly"))
    body = {"style": style, "topic": "á" * (limit + 1)}
    plan = _post(client, "plan", body).json()
    assert any(str(limit) in problem["message"] for problem in plan["problems"])
    assert _post(client, "quick", body).status_code == 409


@pytest.mark.parametrize(("style", "ratio"), [("sitcom", "16:9"), ("local", "9:16"), ("review", "9:16")])
def test_fixed_frame_matches_the_engine(client, ready, style, ratio, monkeypatch):
    monkeypatch.setattr(quick_service, "pick_vn_voice", lambda *a, **kw: VoicePick(id="Ly", name="Ly"))
    requested = "9:16" if ratio == "16:9" else "16:9"
    plan = _post(client, "plan", {"topic": "Mưa", "style": style, "ratio": requested}).json()
    assert plan["ratio"] == ratio and any(ratio in line for line in plan["adjustments"])
    options = client.get("/api/v1/studio/create/options").json()
    assert next(row["ratios"] for row in options if row["style"] == style) == [ratio]
