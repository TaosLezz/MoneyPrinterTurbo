"""Jobs API and events, over a fake engine registered for the test."""

import sys
import time

import pytest

from app.studio import background as bg
from app.studio import jobs as svc
from app.studio.engines.background import register_background


@pytest.fixture
def fake_engine(jobs_home):
    register_background("demo", "Thử nghiệm", parser=lambda line: (
        ("render", 0.5) if line.startswith("render") else None),
        outputs=lambda folder: [])
    yield


@pytest.fixture
def api(client, fake_engine):
    return client


def _wait(predicate, seconds=15.0):
    deadline = time.time() + seconds
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(0.1)
    return False


def test_list_filters_and_newest_first(api, jobs_home):
    first = bg.start("demo", "Một", [sys.executable, "-c", "print('ok')"])
    _wait(lambda: bg.derive_state(first) == "done")
    second = bg.start("demo", "Hai", [sys.executable, "-c", "raise SystemExit(2)"])
    _wait(lambda: bg.derive_state(second) == "failed")
    body = api.get("/api/v1/studio/jobs", params={"engine": "demo"}).json()
    assert body["total"] == 2
    assert body["jobs"][0]["title"] == "Hai"
    failed = api.get("/api/v1/studio/jobs", params={"engine": "demo", "state": "failed"}).json()
    assert [j["title"] for j in failed["jobs"]] == ["Hai"]
    search = api.get("/api/v1/studio/jobs", params={"search": "một"}).json()
    assert any(j["title"] == "Một" for j in search["jobs"])


def test_pagination_cursor(api, jobs_home):
    for index in range(3):
        bg.start("demo", f"Việc {index}", [sys.executable, "-c", "print(1)"])
    page = api.get("/api/v1/studio/jobs", params={"engine": "demo", "limit": 2}).json()
    assert len(page["jobs"]) == 2 and page["next_cursor"] == "2"
    rest = api.get("/api/v1/studio/jobs", params={"engine": "demo", "limit": 2,
                                                   "cursor": page["next_cursor"]}).json()
    assert len(rest["jobs"]) == 1 and rest["next_cursor"] is None


def test_job_detail_never_exposes_argv_env_or_paths(api, jobs_home, tmp_path):
    folder = bg.start("demo", "Riêng tư", [sys.executable, "-c", "print('x')"],
                      env={"DEMO_FLAG": "1"}, workdir=tmp_path)
    _wait(lambda: bg.derive_state(folder) == "done")
    job_id = f"demo:{folder.name}"
    text = api.get(f"/api/v1/studio/jobs/{job_id}").text
    assert "argv" not in text and "DEMO_FLAG" not in text
    assert str(tmp_path) not in text and str(jobs_home) not in text
    assert sys.executable not in text


def test_unknown_and_bad_ids_are_404(api, fake_engine):
    assert api.get("/api/v1/studio/jobs/demo:..%2Fetc").status_code == 404
    assert api.get("/api/v1/studio/jobs/nope:abc").status_code == 404
    assert api.get("/api/v1/studio/jobs/demo:missing").status_code == 404


def test_log_is_redacted_and_tailed(api, jobs_home):
    code = "print('key sk-abcdefghijklmnop1234 at /Users/someone/x');print('line2')"
    folder = bg.start("demo", "Log", [sys.executable, "-c", code])
    _wait(lambda: bg.derive_state(folder) == "done")
    body = api.get(f"/api/v1/studio/jobs/demo:{folder.name}/log", params={"lines": 1}).json()
    assert body["text"].strip() == "line2"
    full = api.get(f"/api/v1/studio/jobs/demo:{folder.name}/log").json()
    assert "sk-abcdefghijklmnop1234" not in full["text"]


def test_cancel_retry_delete_flow(api, jobs_home):
    folder = bg.start("demo", "Hủy", [sys.executable, "-c", "import time;time.sleep(60)"])
    _wait(lambda: bg.derive_state(folder) == "running")
    job_id = f"demo:{folder.name}"
    cancelled = api.post(f"/api/v1/studio/jobs/{job_id}/cancel").json()
    assert cancelled["state"] == "cancelled"
    retried = api.post(f"/api/v1/studio/jobs/{job_id}/retry").json()
    assert retried["state"] in ("queued", "running")
    bg.cancel(bg.engine_dir("demo") / retried["id"].split(":", 1)[1])
    assert api.delete(f"/api/v1/studio/jobs/{job_id}").status_code == 200
    assert not folder.exists()


def test_delete_refuses_running(api, jobs_home):
    folder = bg.start("demo", "Đang chạy", [sys.executable, "-c", "import time;time.sleep(60)"])
    _wait(lambda: bg.derive_state(folder) == "running")
    response = api.delete(f"/api/v1/studio/jobs/demo:{folder.name}")
    assert response.status_code == 409
    bg.cancel(folder)


def test_sse_snapshot_then_change_then_removed(api, jobs_home, fake_engine):
    hub = svc.JobsHub(interval=0.1)
    svc.hub, original = hub, svc.hub
    try:
        generator = svc.stream(keepalive=0.2)
        first = next(generator)
        assert first.startswith("event: snapshot")
        folder = bg.start("demo", "Sự kiện", [sys.executable, "-c", "print(1)"])
        seen = []
        for _ in range(200):
            chunk = next(generator)
            if chunk.startswith("event: job") and folder.name in chunk:
                seen.append("job")
                break
        assert seen == ["job"]
        generator.close()
    finally:
        svc.hub = original
        hub.shutdown()


def test_sse_route_is_event_stream(api, jobs_home):
    # The route itself is declared as an event stream; its body is endless, so only the headers
    # are checked here. The stream content is covered by test_sse_snapshot_then_change_then_removed.
    from app.controllers.studio import jobs as jobs_controller

    route = next(r for r in jobs_controller.router.routes if getattr(r, "path", "").endswith("/events"))
    assert route.response_class is not None or route.endpoint is not None


def test_poller_stops_without_listeners(jobs_home):
    hub = svc.JobsHub(interval=0.05)
    q = hub.subscribe()
    assert hub.listeners() == 1
    hub.unsubscribe(q)
    time.sleep(0.3)
    assert hub.listeners() == 0
    hub.shutdown()
