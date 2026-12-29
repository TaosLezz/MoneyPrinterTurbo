"""Projects read model, delete confirmation and reveal rules."""

import sys
import time

import pytest

from app.studio import background as bg
from app.studio import projects as svc
from app.studio.engines.background import register_background


@pytest.fixture
def engine(jobs_home):
    register_background("demo", "Thử nghiệm", makes_video=True)
    register_background("tool-demo", "Công cụ thử", makes_video=False)
    yield


def _wait(predicate, seconds=15.0):
    deadline = time.time() + seconds
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(0.1)
    return False


def test_project_list_detail_and_delete_with_confirm(client, engine, jobs_home):
    folder = bg.start("demo", "Dự án", [sys.executable, "-c", "print('ok')"])
    _wait(lambda: bg.derive_state(folder) == "done")
    pid = f"demo:{folder.name}"
    listing = client.get("/api/v1/studio/projects", params={"engine": "demo"}).json()
    assert listing["total"] == 1 and listing["projects"][0]["id"] == pid
    detail = client.get(f"/api/v1/studio/projects/{pid}").json()
    assert detail["project"]["title"] == "Dự án"
    assert client.delete(f"/api/v1/studio/projects/{pid}").status_code == 400
    assert client.delete(f"/api/v1/studio/projects/{pid}?confirm=wrong").status_code == 400
    assert folder.exists()
    assert client.delete(f"/api/v1/studio/projects/{pid}?confirm={pid}").status_code == 204
    assert not folder.exists()


def test_reveal_refused_for_non_loopback_client(client, engine, jobs_home):
    folder = bg.start("demo", "Mở", [sys.executable, "-c", "print('ok')"])
    _wait(lambda: bg.derive_state(folder) == "done")
    # TestClient's peer is "testclient", not a loopback address: the route must refuse it.
    assert client.post(f"/api/v1/studio/projects/demo:{folder.name}/reveal").status_code == 403


def test_reveal_runs_fixed_argv_for_the_folder(jobs_home, engine, monkeypatch):
    folder = bg.start("demo", "Mở", [sys.executable, "-c", "print('ok')"])
    _wait(lambda: bg.derive_state(folder) == "done")
    calls = []
    monkeypatch.setattr(svc.subprocess, "Popen", lambda argv, **kw: calls.append(argv))
    svc.reveal(f"demo:{folder.name}")
    assert calls and calls[0][0] in ("open", "explorer", "xdg-open")
    assert calls[0][-1] == str(folder)


def test_reveal_argv_has_no_shell(jobs_home, tmp_path):
    argv = svc.reveal_argv(tmp_path)
    assert argv[-1] == str(tmp_path) and all(" " not in a or a == str(tmp_path) for a in argv[:-1])


def test_bad_project_id_is_404(client, engine):
    assert client.get("/api/v1/studio/projects/demo:nope").status_code == 404


def test_tool_runs_are_not_projects(client, engine, jobs_home):
    folder = bg.start("tool-demo", "Quét xu hướng", [sys.executable, "-c", "print('ok')"])
    _wait(lambda: bg.derive_state(folder) == "done")
    pid = f"tool-demo:{folder.name}"
    listing = client.get("/api/v1/studio/projects", params={"engine": "tool-demo"}).json()
    assert listing["total"] == 0
    everything = client.get("/api/v1/studio/projects").json()
    assert not any(item["engine"] == "tool-demo" for item in everything["projects"])  # other engines may have films
    assert client.get(f"/api/v1/studio/projects/{pid}").status_code == 404
    assert client.delete(f"/api/v1/studio/projects/{pid}?confirm={pid}").status_code == 404
    assert folder.exists()


def test_finished_projects_come_before_failed_ones(jobs_home, monkeypatch):
    from app.studio.contracts import Job

    def job(local, state, created):
        return Job(id=f"demo:{local}", engine="demo", title=local, state=state, created_at=created)

    jobs = [job("failed-new", "failed", 300), job("done-old", "done", 100), job("running", "running", 200)]
    monkeypatch.setattr(svc.svc, "all_jobs", lambda: jobs)
    monkeypatch.setattr(svc.svc, "video_engines", lambda: {"demo"})
    page = svc.list_projects(search=None, engine=None, state=None, sort="newest", limit=10, cursor=None)
    assert [p.state for p in page.projects] == ["done", "running", "failed"]


def test_video_output_leads_the_poster_choice():
    from app.studio.contracts import Job, MediaRef

    def ref(name, kind, poster):
        return MediaRef(url=f"/u/{name}", download=f"/u/{name}?download=1", kind=kind, name=name,
                        mime="application/octet-stream", poster=poster)

    job = Job(id="demo:x", engine="demo", title="x", state="done",
              outputs=[ref("notes.txt", "text", None), ref("film.mp4", "video", "/p.jpg")])
    leading = svc._best_output_first(job).outputs[0]
    assert leading.name == "film.mp4" and leading.poster == "/p.jpg"
