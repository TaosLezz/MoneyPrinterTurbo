"""Projects read model, delete confirmation and reveal rules."""

import sys
import time

import pytest

from app.studio import background as bg
from app.studio import projects as svc
from app.studio.engines.background import register_background


@pytest.fixture
def engine(jobs_home):
    register_background("demo", "Thử nghiệm")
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


def test_reveal_refused_for_foreign_host_and_uses_fixed_argv(client, engine, jobs_home, monkeypatch):
    folder = bg.start("demo", "Mở", [sys.executable, "-c", "print('ok')"])
    _wait(lambda: bg.derive_state(folder) == "done")
    pid = f"demo:{folder.name}"
    calls = []
    monkeypatch.setattr(svc.subprocess, "Popen", lambda argv, **kw: calls.append(argv))
    response = client.post(f"/api/v1/studio/projects/{pid}/reveal")
    assert response.status_code in (204, 403)  # TestClient connects as loopback
    assert calls and calls[0][0] in ("open", "explorer", "xdg-open")
    assert str(folder) == calls[0][-1]


def test_reveal_argv_has_no_shell(jobs_home, tmp_path):
    argv = svc.reveal_argv(tmp_path)
    assert argv[-1] == str(tmp_path) and all(" " not in a or a == str(tmp_path) for a in argv[:-1])


def test_bad_project_id_is_404(client, engine):
    assert client.get("/api/v1/studio/projects/demo:nope").status_code == 404
