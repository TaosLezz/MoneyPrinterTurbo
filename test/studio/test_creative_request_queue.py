"""A topic run is its own queue entry: creative-request, its films as children (parent_id).

Fake child process only (the fake_child fixture), fake writer readiness, no network, no render.
"""

import sys
import time

import pytest

from app.studio.create import options as create_options
from app.studio.create import rules
from app.studio.creative import jobs, writers

FAKE_CHILD = '''
import pathlib, sys, time
args = sys.argv[1:]
out = pathlib.Path(args[args.index("--out") + 1])
out.mkdir(parents=True, exist_ok=True)
for step in ("research 10%", "shots 50%"):
    print(step, flush=True)
    time.sleep(0.2)
if "--request" in args:
    from app.creative.contracts import CreativeResult, CreativeRequest
    req = CreativeRequest.model_validate_json(pathlib.Path(args[args.index("--request") + 1]).read_text("utf-8"))
    (out / "result.json").write_text(CreativeResult(request=req).model_dump_json(), "utf-8")
print("done 100%", flush=True)
'''


@pytest.fixture
def fake_child(tmp_path, monkeypatch, jobs_home):
    script = tmp_path / "fake_child.py"
    script.write_text(FAKE_CHILD, "utf-8")
    monkeypatch.setattr(jobs, "_cmd", lambda *args: [sys.executable, str(script), *args])
    return script


@pytest.fixture
def writers_ready(monkeypatch, tmp_path):
    # quick starts remember their idempotency keys in storage: keep that file under tmp_path
    from app.studio.create import quick
    monkeypatch.setattr(quick, "_store_path", lambda: tmp_path / "quick_starts.json")
    monkeypatch.setattr(writers, "readiness", lambda: writers.Readiness(ready=True, writers=[], paid=[]))
    monkeypatch.setattr(create_options, "readiness", lambda: {
        "creative": rules.Readiness(ready=True, wired=True),
        "local": rules.Readiness(ready=False, wired=True, reason="Chưa có giọng"),
        "stock": rules.Readiness(ready=False, wired=True, reason="Chưa có khóa"),
    })


def _wait_jobs(client, predicate, seconds=20.0):
    deadline = time.time() + seconds
    body = {}
    while time.time() < deadline:
        body = client.get("/api/v1/studio/jobs", params={"engine": "creative-request"}).json()
        if predicate(body):
            return body
        time.sleep(0.2)
    raise AssertionError(f"not reached: {body}")


def _ids(body):
    return {job["id"]: job for job in body["jobs"]}


def test_quick_topic_start_returns_request_entry_and_lists_it(client, writers_ready, fake_child, studio_home):
    plan = client.post("/api/v1/studio/create/quick", json={
        "topic": "Đại dương bị hút cạn", "style": "creative", "seconds": 30, "ratio": "9:16",
        "count": 1, "consent": False, "idempotency_key": "q-test-1",
    })
    assert plan.status_code == 200, plan.text
    job_id = plan.json()["job_ids"][0]
    assert job_id.startswith("creative-request:")
    folder = job_id.split(":", 1)[1]
    assert (studio_home / "videos" / folder / "request.json").is_file(), sorted(p.name for p in (studio_home / "videos").iterdir())

    body = _wait_jobs(client, lambda b: any(j["id"] == job_id and j["state"] in ("done", "failed")
                                            for j in b["jobs"]))
    job = _ids(body)[job_id]
    assert job["engine"] == "creative-request"
    assert job["title"] == "Đại dương bị hút cạn"
    assert 0 < job["created_at"] <= job["started_at"] <= job["finished_at"]
    assert job["has_log"] is True
    assert job["can_delete"] is False
    assert [s["key"] for s in job["stages"]][:2] == ["research", "ideas"]

    log = client.get(f"/api/v1/studio/jobs/{job_id}/log", params={"lines": 50})
    assert log.status_code == 200 and "research" in log.json()["text"]

    # the same entry is found by its own id, and the queue opens it there
    one = client.get(f"/api/v1/studio/jobs/{job_id}")
    assert one.status_code == 200 and one.json()["id"] == job_id
    assert folder


def test_films_are_children_of_the_request_entry(client, writers_ready, fake_child, studio_home):
    import shutil
    from pathlib import Path

    example = Path(__file__).resolve().parents[2] / "app" / "creative" / "examples" / "ocean" / "drained_ocean.json"
    req = studio_home / "videos" / "chu-de-con"
    req.mkdir(parents=True)
    (req / "request.json").write_text("{}", "utf-8")
    idea = req / "phim-a"
    idea.mkdir()
    shutil.copy(example, idea / "directed.json")
    (idea / "phim-a.mp4").write_bytes(b"0" * 10)

    body = client.get("/api/v1/studio/jobs", params={"engine": "creative"}).json()
    films = [j for j in body["jobs"] if j["id"] == "creative:chu-de-con~phim-a"]
    assert films and films[0]["parent_id"] == "creative-request:chu-de-con"


def test_request_entry_cancel_then_retry_continues(client, writers_ready, fake_child, monkeypatch, studio_home):
    slow = studio_home.parent / "slow_child.py"
    slow.write_text("import time\nprint('shots 30%', flush=True)\ntime.sleep(60)\n", "utf-8")
    monkeypatch.setattr(jobs, "_cmd", lambda *args: [sys.executable, str(slow), *args])
    plan = client.post("/api/v1/studio/create/quick", json={
        "topic": "Rừng mưa nhiệt đới", "style": "creative", "seconds": 30, "ratio": "9:16",
        "count": 1, "consent": False, "idempotency_key": "q-test-cancel",
    })
    job_id = plan.json()["job_ids"][0]
    _wait_jobs(client, lambda b: any(j["id"] == job_id and j["state"] == "running" for j in b["jobs"]))

    cancelled = client.post(f"/api/v1/studio/jobs/{job_id}/cancel")
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["state"] == "cancelled"
    assert cancelled.json()["can_retry"] is True

    monkeypatch.setattr(jobs, "_cmd", lambda *args: [sys.executable, str(fake_child), *args])
    retried = client.post(f"/api/v1/studio/jobs/{job_id}/retry")
    assert retried.status_code == 200, retried.text
    assert retried.json()["id"] == job_id
    assert retried.json()["state"] in ("queued", "running", "done")


def test_request_without_run_uses_file_times(client, studio_home):
    folder = studio_home / "videos" / "old-topic"
    folder.mkdir(parents=True)
    request = folder / "request.json"
    request.write_text("{}", "utf-8")
    url = "/api/v1/studio/jobs/creative-request:old-topic"
    job = client.get(url).json()
    assert job["created_at"] == request.stat().st_mtime
    assert job["started_at"] is None
    assert job["finished_at"] is None

    result = folder / "result.json"
    result.write_text("{}", "utf-8")
    assert client.get(url).json()["finished_at"] == result.stat().st_mtime


def test_films_filter_by_parent(client, writers_ready, fake_child, studio_home):
    import shutil
    from pathlib import Path

    example = Path(__file__).resolve().parents[2] / "app" / "creative" / "examples" / "ocean" / "drained_ocean.json"
    req = studio_home / "videos" / "cha-con"
    req.mkdir(parents=True)
    (req / "request.json").write_text("{}", "utf-8")
    for name in ("p1", "p2"):
        idea = req / name
        idea.mkdir()
        shutil.copy(example, idea / "directed.json")
        (idea / f"{name}.mp4").write_bytes(b"0" * 10)
    body = client.get("/api/v1/studio/jobs", params={"parent": "creative-request:cha-con"}).json()
    assert {j["id"] for j in body["jobs"]} == {"creative:cha-con~p1", "creative:cha-con~p2"}
