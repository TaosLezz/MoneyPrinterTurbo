"""Script writing as a background job: the worker, the result line, and cancel. Fake LLM, no network."""

import json
import time

import pytest

from app.services import llm
from app.studio import background
from app.studio.create import script_worker
from app.studio.create import scripts as script_service


@pytest.fixture
def jobs(tmp_path, monkeypatch):
    monkeypatch.setenv("MPT_STUDIO_JOBS", str(tmp_path / "jobs"))
    monkeypatch.setattr(script_service, "snapshot", lambda: {"llm_provider": "ollama"})
    return tmp_path / "jobs"


def _finished(folder, state, log):
    folder.mkdir(parents=True)
    (folder / "job.log").write_text(log, encoding="utf8")
    background._write_json(folder / "job.json", {
        "engine": "script-writer", "created_at": time.time(), "started_at": time.time(),
        "finished_at": time.time(), "state": state, "argv": [], "exit_code": 0 if state == "done" else 1,
    })


def test_worker_prints_a_result_line(monkeypatch, capsys, jobs):
    monkeypatch.setattr(llm, "generate_script", lambda **kw: "Vàng tăng giá.")
    monkeypatch.setattr(llm, "generate_terms", lambda *a, **kw: ["gold", "price"])
    code = script_worker.main([json.dumps({"subject": "Vàng", "paragraphs": 1})])
    line = capsys.readouterr().out.strip().splitlines()[-1]
    assert code == 0 and line.startswith("RESULT ")
    answer = json.loads(line[len("RESULT "):])
    assert answer["ok"] and answer["result"]["keywords"] == ["gold", "price"]


def test_worker_turns_a_crash_into_a_vietnamese_problem(monkeypatch, capsys, jobs):
    def boom(**kwargs):
        raise RuntimeError("secret-token-xyz leaked in a traceback")

    monkeypatch.setattr(llm, "generate_script", boom)
    code = script_worker.main([json.dumps({"subject": "Vàng"})])
    line = capsys.readouterr().out.strip().splitlines()[-1]
    answer = json.loads(line[len("RESULT "):])
    assert code == 1 and answer["ok"] is False
    assert answer["problem"]["code"] == "script_failed"
    assert "secret-token" not in line


def test_start_returns_a_job_and_status_reads_its_result(client, jobs, monkeypatch):
    calls = {}

    def fake_start(engine, title, argv, **kwargs):
        calls["argv"] = argv
        calls["key"] = kwargs.get("idempotency_key")
        folder = jobs / engine / "20261229-120000-abcdef"
        _finished(folder, "done", 'RESULT {"ok": true, "result": {"script": "Xong.", "keywords": [], "warnings": []}}\n')
        return folder

    monkeypatch.setattr(background, "start", fake_start)
    resp = client.post("/api/v1/studio/scripts/generate",
                       json=dict(subject="Vàng", idempotency_key="gen-key-0001"))
    assert resp.status_code == 202, resp.text
    run = resp.json()
    assert run["state"] == "done" and run["result"]["script"] == "Xong."
    assert calls["key"] == "gen-key-0001"
    assert "app.studio.create.script_worker" in calls["argv"]
    again = client.get(f"/api/v1/studio/scripts/generate/{run['job_id']}").json()
    assert again["result"]["script"] == "Xong."


def test_failed_write_shows_the_problem(client, jobs, monkeypatch):
    def fake_start(engine, title, argv, **kwargs):
        folder = jobs / engine / "20261229-120000-badbad"
        _finished(folder, "failed", 'RESULT {"ok": false, "problem": {"code": "script_failed", "message": "Chưa viết được kịch bản.", "hint": "Thử lại."}}\n')
        return folder

    monkeypatch.setattr(background, "start", fake_start)
    run = client.post("/api/v1/studio/scripts/generate", json=dict(subject="Vàng")).json()
    assert run["state"] == "failed" and run["problem"]["message"] == "Chưa viết được kịch bản."


def test_cancel_calls_the_runner_and_unknown_ids_are_404(client, jobs, monkeypatch):
    folder = jobs / "script-writer" / "20261229-120000-cafe00"
    _finished(folder, "cancelled", "")
    seen = {}
    monkeypatch.setattr(background, "cancel", lambda f: seen.setdefault("folder", f) and "cancelled")
    body = client.delete(f"/api/v1/studio/scripts/generate/{folder.name}").json()
    assert seen["folder"] == folder and body["state"] == "cancelled"
    assert client.get("/api/v1/studio/scripts/generate/does-not-exist").status_code == 404
    assert client.get("/api/v1/studio/scripts/generate/..%2Fx").status_code in (404, 422)


def test_start_refused_without_writer_key(client, jobs, monkeypatch):
    monkeypatch.setattr(script_service, "snapshot", lambda: {"llm_provider": "openai"})
    resp = client.post("/api/v1/studio/scripts/generate", json=dict(subject="Vàng"))
    assert resp.status_code == 424 and resp.json()["data"]["code"] == "llm_not_ready"


def test_languages_are_shared_with_the_old_page():
    from app.studio.create.languages import SUPPORT_LOCALES

    assert "vi-VN" in SUPPORT_LOCALES and len(SUPPORT_LOCALES) == 15
    assert script_service.LANGUAGES[0] == "" and script_service.LANGUAGES[1:] == list(SUPPORT_LOCALES)


def test_real_background_run_reports_a_failure_without_a_model(client, jobs, monkeypatch):
    """No fake runner: the real supervisor starts the real worker. With no model it must fail cleanly."""
    monkeypatch.setattr(script_service, "snapshot", lambda: {"llm_provider": "ollama", "ollama_model_name": ""})
    resp = client.post("/api/v1/studio/scripts/generate", json=dict(subject="Vàng"))
    assert resp.status_code == 202, resp.text
    job_id = resp.json()["job_id"]
    deadline = time.time() + 60
    run = resp.json()
    while run["state"] in ("queued", "running") and time.time() < deadline:
        time.sleep(0.3)
        run = client.get(f"/api/v1/studio/scripts/generate/{job_id}").json()
    assert run["state"] == "failed", run
    assert run["problem"]["code"] in ("script_failed", "llm_not_ready")
    assert "Traceback" not in json.dumps(run)
