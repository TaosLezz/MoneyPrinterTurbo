"""Studio Việt routes with a fake GPU queue: no engine, no network, no model."""

import json

import pytest

from app.studio.create import local

SECRET = "sk-test-SECRET-VALUE-123"
IDENT = "20261229-120000-abcdef"
BASE = "https://api.example.test/v1"


class FakeQueue:
    def __init__(self, jobs):
        self.jobs = jobs
        self.library = None
        self.job = None
        self.calls = []
        self.is_busy = False

    def busy(self):
        return self.is_busy

    def start(self, topic, voice, seconds, **kwargs):
        if self.is_busy:
            return False
        self.calls.append(dict(topic=topic, voice=voice, seconds=seconds, **kwargs))
        log = self.jobs / f"{IDENT}.log"
        log.write_text("STEP plan\n", encoding="utf8")
        self.job = dict(log=log, topic=topic, voice=voice, seconds=seconds)
        return True


@pytest.fixture
def jobs(tmp_path, monkeypatch):
    folder = tmp_path / "web_jobs"
    folder.mkdir()
    monkeypatch.setattr(local, "_jobs_dir", lambda: folder)
    monkeypatch.setattr(local, "_output_dir", lambda: tmp_path / "outputs")
    monkeypatch.setattr(local, "_idem_path", lambda: tmp_path / "idem" / "local_runs.json")
    return folder


@pytest.fixture
def queue(jobs, monkeypatch):
    fake = FakeQueue(jobs)
    monkeypatch.setattr(local, "_shared_queue", lambda: fake)
    from app.studio import heavy

    def start_now(queue, run_id, kwargs, token=""):
        # The real heavy slot is not used here; the fake queue records the call.
        started = queue.start(ident=run_id, **kwargs)
        return ("running" if started else "busy"), run_id

    monkeypatch.setattr(heavy, "start_vietnamese", start_now)
    from app.studio import background
    monkeypatch.setattr(background, "new_run_id", lambda: IDENT)
    monkeypatch.setattr(local, "_ollama_ready", lambda: False)
    monkeypatch.setattr(local.shutil, "which", lambda name: None)
    return fake


def _lines(count, text="Một câu lời đọc ngắn cho cảnh này."):
    return "\n".join(text for _ in range(count))


def _draft(**extra):
    body = dict(topic="Vì sao vàng tăng giá?", voice="Ly", seconds=20, writer="ollama",
                idempotency_key="key-0001-abcdef")
    body.update(extra)
    return body


# --- options and suggestions ----------------------------------------------------------

def test_options_show_writers_with_readiness_and_consent(client, queue):
    body = client.get("/api/v1/studio/local/options").json()
    writers = {w["id"]: w for w in body["writers"]}
    assert writers["ollama"]["ready"] is False and "Ollama" in writers["ollama"]["reason"]
    assert writers["codex"]["ready"] is False and writers["codex"]["hint"]
    assert writers["openai"]["consent_text"].startswith("Tôi đồng ý gửi nội dung")
    assert body["seconds"] == {"min": 10, "max": 60, "step": 5, "default": 20, "per_line": 5}
    assert body["music"] == {"min": 0, "max": 40, "default": 21}
    assert body["line_limit"] == 320


def test_suggestions_report_missing_catalogue_instead_of_failing(client, queue, monkeypatch):
    def broken(verify=True):
        raise OSError("no catalogue")

    import vn.plan

    monkeypatch.setattr(vn.plan, "catalog", broken)
    body = client.get("/api/v1/studio/local/suggestions").json()
    assert body["items"] == [] and body["message"] == "Chưa đọc được danh mục B-roll local."


# --- own script rules -------------------------------------------------------------------

def test_check_reports_each_bad_line(client, queue):
    script = "\n".join(["ngắn", "x" * 321, "ngắn"])
    out = client.post("/api/v1/studio/local/check", json=dict(script=script, seconds=15)).json()
    assert out["ok"] is False
    assert out["expected_lines"] == 3
    assert [line["ok"] for line in out["lines"]] == [True, False, True]
    assert "321" in out["lines"][1]["problem"]


def test_check_counts_lines_like_the_engine(client, queue):
    out = client.post("/api/v1/studio/local/check", json=dict(script=_lines(2), seconds=20)).json()
    assert out["ok"] is False and "Cần 4 dòng" in out["problems"][0]


@pytest.mark.parametrize("seconds", [10, 20, 35, 60])
def test_check_agrees_with_engine_rule(seconds):
    from vn.local_options import manual_story

    good = "\n".join(f"Câu số {i} rất ngắn." for i in range(seconds // 5))
    assert local.check_script(good, seconds)[1] == []
    manual_story("chủ đề", good, seconds)  # the engine accepts it
    too_long = "\n".join(["x" * 321] + [f"Câu {i}." for i in range(seconds // 5 - 1)])
    assert any(not row.ok for row in local.check_script(too_long, seconds)[0])
    with pytest.raises(ValueError):
        manual_story("chủ đề", too_long, seconds)


# --- start ----------------------------------------------------------------------------

def test_start_passes_all_parameters_and_keeps_the_key_out_of_the_response(client, queue, jobs):
    body = _draft(writer="openai", base_url=BASE, model="gpt-test", consents=dict(api=True),
                  api_key=SECRET, style="review", clip_mode="auto", music=10, captions=False)
    resp = client.post("/api/v1/studio/local/start", json=body)
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["run_id"] == IDENT and data["state"] == "running"
    assert data["report_url"].endswith(f"/local/runs/{IDENT}/report")
    call = queue.calls[0]
    assert call["review"] is True and call["seconds"] == 20 and call["voice"] == "Ly"
    assert call["api"] == (BASE, "gpt-test", SECRET)  # the queue puts it in the child's environment only
    assert call["options"] == dict(music=10, captions=False, dissolve=True, clips=[])
    assert call["script"] == "" and call["codex"] is False
    assert SECRET not in resp.text
    stored = (jobs.parent / "idem" / "local_runs.json").read_text("utf8")
    assert SECRET not in stored and "api_key" not in stored


def test_api_writer_needs_consent_and_a_model(client, queue):
    body = _draft(writer="openai", base_url=BASE, model="gpt-test", consents=dict(api=False))
    resp = client.post("/api/v1/studio/local/start", json=body)
    assert resp.status_code == 422 and "xác nhận" in resp.json()["message"]
    assert queue.calls == []


def test_codex_needs_consent(client, queue):
    resp = client.post("/api/v1/studio/local/start", json=_draft(writer="codex"))
    assert resp.status_code == 422 and "Codex" in resp.json()["message"]
    ok = client.post("/api/v1/studio/local/start",
                     json=_draft(writer="codex", consents=dict(codex=True), idempotency_key="key-codex-01"))
    assert ok.status_code == 200 and queue.calls[-1]["codex"] is True


def test_own_script_skips_writer_and_its_consent(client, queue):
    body = _draft(writer="openai", base_url=BASE, model="m", script=_lines(4), seconds=20,
                  idempotency_key="key-script-1")
    resp = client.post("/api/v1/studio/local/start", json=body)
    assert resp.status_code == 200, resp.text
    call = queue.calls[0]
    assert call["script"] and call["api"] is None and call["codex"] is False


def test_bad_script_is_refused_before_the_queue(client, queue):
    body = _draft(script=_lines(2), idempotency_key="key-badscript")
    resp = client.post("/api/v1/studio/local/start", json=body)
    assert resp.status_code == 422 and queue.calls == []


def test_ordered_clips_need_exactly_the_right_count(client, queue):
    body = _draft(clip_mode="ordered", clips=[], idempotency_key="key-clips-01")
    resp = client.post("/api/v1/studio/local/start", json=body)
    assert resp.status_code == 422 and "B-roll" in resp.json()["message"]


def test_busy_queue_answers_409(client, queue):
    queue.is_busy = True
    resp = client.post("/api/v1/studio/local/start", json=_draft(idempotency_key="key-busy-001"))
    assert resp.status_code == 409 and resp.json()["data"]["code"] == "busy"


def test_idempotency_key_replays_instead_of_starting_twice(client, queue):
    first = client.post("/api/v1/studio/local/start", json=_draft(idempotency_key="key-replay-1")).json()
    queue.is_busy = True  # even when busy, a replay is answered from the record
    second = client.post("/api/v1/studio/local/start", json=_draft(idempotency_key="key-replay-1")).json()
    assert len(queue.calls) == 1
    assert second["run_id"] == first["run_id"] and second["replayed"] is True


def test_same_key_with_other_request_is_a_conflict(client, queue):
    client.post("/api/v1/studio/local/start", json=_draft(idempotency_key="key-conflict-1"))
    resp = client.post("/api/v1/studio/local/start",
                       json=_draft(idempotency_key="key-conflict-1", topic="Chủ đề khác"))
    assert resp.status_code == 409 and resp.json()["data"]["code"] == "idempotency_conflict"


# --- report ---------------------------------------------------------------------------

def test_report_for_finished_run(client, queue, jobs, tmp_path):
    client.post("/api/v1/studio/local/start", json=_draft(idempotency_key="key-report-1"))
    log = jobs / f"{IDENT}.log"
    log.write_text("STEP render\nSTAGE plan 3.0s\nTIME total 9.0s\nCần nghe lại câu 2 [1]\n", encoding="utf8")
    (jobs / f"{IDENT}.done.json").write_text(json.dumps({"ok": False, "seconds": 9}), encoding="utf8")
    (jobs / f"{IDENT}.qc.json").write_text(json.dumps([{
        "expected": "a", "model": "ly", "heard": "a", "mix": {"errors": []},
    }]), encoding="utf8")
    body = client.get(f"/api/v1/studio/local/runs/{IDENT}/report").json()
    assert body["state"] == "failed"
    assert body["topic"] == "Vì sao vàng tăng giá?" and body["seconds"] == 20
    assert body["timings"]["total"] == 9.0
    assert body["comparison"]["exact"] == 1
    assert body["warnings"] == ["Cần nghe lại câu 2 [1]"]
    assert body["error_tail"] and "STEP render" in body["error_tail"]


def test_report_rejects_bad_ids_and_unknown_runs(client, queue):
    assert client.get("/api/v1/studio/local/runs/../../etc/report").status_code in (404, 422)
    assert client.get("/api/v1/studio/local/runs/not-a-run/report").status_code == 404
    assert client.get("/api/v1/studio/local/runs/20261229-120000-abcdef/report").status_code == 404


def test_report_is_running_while_the_queue_works_on_it(client, queue, jobs):
    client.post("/api/v1/studio/local/start", json=_draft(idempotency_key="key-running-1"))
    queue.is_busy = True
    body = client.get(f"/api/v1/studio/local/runs/{IDENT}/report").json()
    assert body["state"] == "running" and body["elapsed"] is not None
    assert body["step"] == "plan"


def test_report_still_answers_when_the_queue_module_is_missing(client, jobs, monkeypatch):
    from app.studio.errors import unavailable

    def missing():
        raise unavailable("local_queue_missing", "Hàng đợi chưa sẵn sàng.")

    monkeypatch.setattr(local, "_shared_queue", missing)
    (jobs / f"{IDENT}.log").write_text("TIME total 4.0s\n", encoding="utf8")
    (jobs / f"{IDENT}.done.json").write_text(json.dumps({"ok": True}), encoding="utf8")
    report = f"/api/v1/studio/local/runs/{IDENT}/report"
    assert client.get(report).json()["state"] == "failed", "a result without a video file is not a finished video"
    (jobs.parent / "outputs").mkdir()
    (jobs.parent / "outputs" / f"Video-{IDENT}.mp4").write_bytes(b"video")
    assert client.get(report).json()["state"] == "done"


def test_start_says_queue_missing_instead_of_crashing(client, jobs, monkeypatch):
    from app.studio.errors import unavailable

    def missing():
        raise unavailable("local_queue_missing", "Hàng đợi chưa sẵn sàng.")

    monkeypatch.setattr(local, "_shared_queue", missing)
    resp = client.post("/api/v1/studio/local/start", json=_draft(idempotency_key="key-noqueue-1"))
    assert resp.status_code == 424 and resp.json()["data"]["code"] == "local_queue_missing"


def test_options_only_offer_an_existing_sample(client, queue, tmp_path, monkeypatch):
    from app.studio import media

    monkeypatch.setattr(media, "root_path", lambda key: tmp_path)
    url = "/api/v1/studio/local/options"
    assert client.get(url).json()["sample_url"] is None
    (tmp_path / "JuniorAI-01.mp4").write_bytes(b"sample")
    assert client.get(url).json()["sample_url"] == "/api/v1/studio/media/vn-outputs/JuniorAI-01.mp4"


def test_ordered_clips_reach_queue_in_playback_order(client, queue):
    clips = ["b" * 64, "a" * 64]
    body = _draft(seconds=10, clip_mode="ordered", clips=clips)
    response = client.post("/api/v1/studio/local/start", json=body)
    assert response.is_success
    assert queue.calls[0]["options"]["clips"] == clips
