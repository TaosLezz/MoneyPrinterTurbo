"""LoomLoom video source: options, quote, confirmed start, worker, candidates, choice, cancel, resume. All offline.

LoomLoom is replaced by a fake backend; the run folders, the worker and the HTTP routes are the real code.
The background supervisor is not started: ``runner.start`` writes the same job.json and remembers the stdin
payload, and the worker is then called in-process with that payload.
"""

import json
import time

import pytest

from app.services import loomloom as svc
from app.studio import background as runner
from app.studio.classic import consent_record
from app.studio.classic import loomloom as lm

KEY = "sk-loomloom-SECRET-0001"
DIGEST = "a" * 64
BASE = "/api/v1/studio/loomloom"
REAL_BACKEND = svc.LoomLoomVideoBackend  # the fixture patches the module attribute; keep the real class


class FakeBackend:
    """Stands in for LoomLoomVideoBackend. Records every paid call."""

    def __init__(self):
        self.executed = []
        self.waited = []
        self.quotes = 0
        self.fail_execute = None
        self.fail_wait = None
        self.models = (
            svc.LoomLoomVideoModel("veo31fast", "Veo 3.1 Fast"),
            svc.LoomLoomVideoModel("unknown-model", "Mô hình lạ"),
        )

    def resolve_video_capability(self):
        return svc.LoomLoomVideoCapability(models=self.models, default_model_id="veo31fast",
                                           aspect_ratios=("9:16", "16:9"))

    def prepare_video_batch(self, *, subject, scene_prompts, model_id, aspect_ratio):
        return REAL_BACKEND.prepare_video_batch(
            object.__new__(REAL_BACKEND), subject=subject, scene_prompts=scene_prompts,
            model_id=model_id, aspect_ratio=aspect_ratio)

    def quote(self, batch):
        self.quotes += 1
        return svc.LoomLoomQuote(quote_id="q-1", listing_version_id="lv-1", currency="CNY", task_count=len(batch.input_rows),
                                 estimated_buyer_payable_t=12, estimated_buyer_payable_amount="¥1.20",
                                 input_rows=batch.input_rows)

    def execute(self, batch, *, client_request_id, listing_version_id, confirm):
        assert confirm is True
        if self.fail_execute:
            raise self.fail_execute
        self.executed.append((client_request_id, listing_version_id, len(batch.input_rows)))
        return svc.LoomLoomExecution(run_id="remote-1", transaction_id="t-1", transaction_status="ok",
                                     listing_version_id=listing_version_id)

    def wait_for_run(self, run_id):
        self.waited.append(run_id)
        if self.fail_wait:
            raise self.fail_wait
        return svc.LoomLoomRun(run_id, "completed", 2, 2, 0, 0, "")

    def download_video_results(self, run_id, destination_dir):
        import os
        os.makedirs(destination_dir, exist_ok=True)
        paths = []
        for n in (1, 2):
            path = os.path.join(destination_dir, f"loomloom-video-{n:02d}.mp4")
            with open(path, "wb") as out:
                out.write(b"fake-mp4-bytes")
            paths.append(path)
        return tuple(paths)


@pytest.fixture
def fake(jobs_home, monkeypatch, tmp_path):
    backend = FakeBackend()
    values = {"loomloom_api_token": KEY, "llm_provider": "", "loomloom_base_url": "https://fake.invalid/v1"}
    monkeypatch.setattr(lm, "_values", lambda: dict(values))
    monkeypatch.setattr(lm, "_digest", lambda: DIGEST)
    monkeypatch.setattr(lm.loomloom, "LoomLoomVideoBackend", lambda settings: backend)
    monkeypatch.setattr(lm.loomloom, "video_settings_from_mapping", lambda mapping: svc.LoomLoomSettings(
        base_url="https://fake.invalid/v1", api_token=mapping.get("loomloom_api_token", ""),
        market_listing_id="x"))
    monkeypatch.setattr(consent_record, "record_path", lambda: tmp_path / "consents.json")
    consent_record.reset_cache()
    starts = []

    def fake_start(engine, title, argv, *, workdir=None, env=None, secret_env=None, stdin=None,
                   stages=(), facts=None, exclusive=None, idempotency_key=None, parent_id=None, **_):
        existing = runner.find_by_key(engine, idempotency_key) if idempotency_key else None
        if existing is not None:
            return existing
        folder = runner.engine_dir(engine) / runner.new_run_id()
        folder.mkdir(parents=True)
        runner._write_json(folder / "job.json", {
            "engine": engine, "title": title, "argv": list(argv), "env": dict(env or {}),
            "stages": [{"key": k, "label": v} for k, v in stages], "facts": dict(facts or {}),
            "idempotency_key": idempotency_key, "parent_id": parent_id, "created_at": time.time(),
            "has_secret": bool(secret_env), "has_stdin": stdin is not None, "state": "queued",
        })
        starts.append({"folder": folder, "argv": list(argv), "secret_env": dict(secret_env or {}),
                       "stdin": json.loads(stdin) if stdin else None, "key": idempotency_key})
        return folder

    monkeypatch.setattr(lm.runner, "start", fake_start)
    # run state comes from job.json here: the supervisor is not running in tests
    monkeypatch.setattr(lm.runner, "derive_state",
                        lambda folder, record=None: (record or runner.read_record(folder)).get("state", "queued"))
    lm._Shared.quotes.clear()
    lm._Shared.started.clear()
    lm._Shared.models.clear()
    return {"backend": backend, "starts": starts, "values": values}


def _set_state(folder, state, **extra):
    runner.update_record(folder, **{"state": state, **extra})


def _quote(client, **over):
    body = {"subject": "Đại dương", "terms": ["cá voi", "san hô"], "scenes": 2, "model": "veo31fast",
            "aspect": "9:16", "clip_seconds": 5, "narration_seconds": 12}
    body.update(over)
    return client.post(f"{BASE}/quote", json=body)


def _start(client, quoted, confirm=True):
    return client.post(f"{BASE}/runs", json={"quote_token": quoted["quote_token"],
                                              "signature": quoted["consent"]["signature"], "confirm": confirm})


# --- pure helpers -----------------------------------------------------------------------------------

def test_model_prices_come_from_the_old_table_and_unknown_models_show_none():
    assert lm.model_price("veo31fast", "Veo 3.1 Fast")[0] == "￥0.700/秒"
    assert lm.model_price("nope", "Mô hình lạ") == ("", "")


def test_scene_prompts_cycle_keywords_and_fall_back_to_the_subject():
    assert lm.scene_prompts(["a", "b"], "chủ đề", 3) == (
        "a", "b", "a; alternative camera angle 3")
    assert lm.scene_prompts("x, y\nz", "", 2) == ("x", "y")
    assert lm.scene_prompts([], "chủ đề", 1) == ("chủ đề",)
    assert lm.scene_prompts([], "", 2) == ()


def test_coverage_counts_needed_clips_and_shortfall():
    cov = lm.coverage(12, 5, 2)
    assert cov["needed"] == 3 and cov["covered_seconds"] == 10 and cov["shortfall_seconds"] == 2
    assert lm.coverage(None, 5, 2) is None
    assert lm.coverage(100, 5, 1)["needed"] == lm.MAX_SCENES  # never above the paid limit


# --- options ----------------------------------------------------------------------------------------

def test_options_without_a_key_make_no_call(fake, client, monkeypatch):
    monkeypatch.setitem(fake["values"], "loomloom_api_token", "")
    monkeypatch.setattr(fake["backend"], "resolve_video_capability", lambda: pytest.fail("no call without a key"))
    body = client.get(f"{BASE}/options").json()
    assert body["state"] == "no_key" and body["models"] == []
    assert "Cài đặt" in body["hint"]


def test_options_list_models_with_price_facts(fake, client):
    body = client.get(f"{BASE}/options").json()
    assert body["state"] == "ready" and body["default_model"] == "veo31fast"
    by_id = {m["id"]: m for m in body["models"]}
    assert by_id["veo31fast"]["price_short"] == "￥0.700/秒"
    assert by_id["veo31fast"]["price_detail"] == "￥0.700/秒"
    assert by_id["unknown-model"]["price_detail"] == ""
    assert by_id["unknown-model"]["price_short"] == ""
    assert body["aspect_ratios"] == ["9:16", "16:9"]


def test_options_error_is_plain_and_keeps_the_key_out(fake, client, monkeypatch):
    def boom():
        raise svc.LoomLoomAPIError(f"401 for token {KEY}", status_code=401)
    monkeypatch.setattr(fake["backend"], "resolve_video_capability", boom)
    body = client.get(f"{BASE}/options?refresh=true").json()
    assert body["state"] == "error" and KEY not in json.dumps(body)


def test_options_are_cached_per_account(fake, client, monkeypatch):
    reads = []
    original = fake["backend"].resolve_video_capability
    monkeypatch.setattr(fake["backend"], "resolve_video_capability", lambda: reads.append(1) or original())
    client.get(f"{BASE}/options")
    client.get(f"{BASE}/options")
    assert len(reads) == 1  # the second page view uses the cached list
    client.get(f"{BASE}/options?refresh=true")
    assert len(reads) == 2


# --- quote --------------------------------------------------------------------------------------------

def test_quote_makes_no_charge_and_returns_consent_and_coverage(fake, client):
    resp = _quote(client)
    assert resp.status_code == 200
    body = resp.json()
    assert fake["starts"] == [] and fake["backend"].executed == []
    assert body["task_count"] == 2 and body["amount_text"] == "¥1.20"
    assert len(body["consent"]["signature"]) == 64
    assert body["coverage"]["needed"] == 3 and body["coverage"]["shortfall_seconds"] == 2
    assert body["prompts"][0] == "cá voi"
    assert KEY not in json.dumps(body)


def test_quote_without_a_key_is_refused(fake, client, monkeypatch):
    monkeypatch.setitem(fake["values"], "loomloom_api_token", "")
    resp = _quote(client)
    assert resp.status_code == 424 and resp.json()["data"]["code"] == "loomloom_key_missing"


def test_quote_rejects_too_many_scenes(client):
    assert _quote(client, scenes=lm.MAX_SCENES + 1).status_code == 422


# --- start: confirmation, one charge per quote, double submit, account change ------------------------

def test_start_refuses_without_confirmation_and_keeps_the_quote(fake, client):
    q = _quote(client).json()
    resp = _start(client, q, confirm=False)
    assert resp.status_code == 402 and fake["starts"] == []
    assert _start(client, q).status_code == 200  # the quote is still there for a real confirmation


def test_start_with_a_wrong_signature_is_refused(fake, client):
    q = _quote(client).json()
    resp = client.post(f"{BASE}/runs", json={"quote_token": q["quote_token"], "signature": "0" * 64, "confirm": True})
    assert resp.status_code == 402 and fake["starts"] == []


def test_start_creates_one_background_run_with_key_only_in_secret_env(fake, client):
    q = _quote(client).json()
    resp = _start(client, q)
    body = resp.json()
    assert resp.status_code == 200 and body["joined"] is False
    assert body["run"]["state"] == "queued"
    (start,) = fake["starts"]
    assert start["secret_env"] == {lm.SECRET_ENV: KEY}
    assert KEY not in json.dumps(start["stdin"]) and KEY not in " ".join(start["argv"])
    assert start["stdin"]["request"]["listing_version_id"] == "lv-1"
    assert start["stdin"]["request"]["client_request_id"].startswith("mpt-")
    assert start["stdin"]["request"]["rows"][0]["modelChoice"] == "veo31fast"
    assert fake["backend"].executed == []  # the charge happens in the worker, not in the request


def test_double_submit_joins_the_same_run(fake, client):
    q = _quote(client).json()
    first = _start(client, q).json()
    second = _start(client, q).json()
    assert second["joined"] is True and second["run"]["id"] == first["run"]["id"]
    assert len(fake["starts"]) == 1


def test_a_second_quote_for_the_same_batch_cannot_buy_again(fake, client):
    q1 = _quote(client).json()
    assert _start(client, q1).status_code == 200
    q2 = _quote(client).json()
    assert q2["consent"]["signature"] == q1["consent"]["signature"]
    resp = _start(client, q2)
    assert resp.status_code == 409 and resp.json()["data"]["code"] == "quote_spent"
    assert len(fake["starts"]) == 1


def test_start_refuses_when_the_key_changed_after_the_quote(fake, client, monkeypatch):
    q = _quote(client).json()
    monkeypatch.setattr(lm, "_digest", lambda: "b" * 64)
    resp = _start(client, q)
    assert resp.status_code == 409 and resp.json()["data"]["code"] == "account_changed"
    assert fake["starts"] == []


def test_an_unknown_quote_is_refused(fake, client):
    resp = client.post(f"{BASE}/runs", json={"quote_token": "f" * 32, "signature": "0" * 64, "confirm": True})
    assert resp.status_code == 409 and resp.json()["data"]["code"] == "quote_unavailable"


# --- worker (runs inside the background supervisor in production) ----------------------------------------

def _worker_run(fake, monkeypatch, capsys, start_index=0, payload=None):
    import io
    start = fake["starts"][start_index]
    stdin = payload if payload is not None else json.dumps(start["stdin"])
    monkeypatch.setattr("sys.stdin", io.StringIO(stdin))
    monkeypatch.setenv(lm.SECRET_ENV, KEY)
    monkeypatch.setattr(lm.loomloom, "video_settings_from_mapping",
                        lambda mapping: svc.LoomLoomSettings(base_url="https://fake.invalid/v1",
                                                            api_token=mapping["loomloom_api_token"],
                                                            market_listing_id="x"))
    code = lm._worker(start["key"])
    out = capsys.readouterr().out
    return code, out, start["folder"]


def test_worker_executes_once_downloads_clips_and_writes_candidates(fake, client, monkeypatch, capsys):
    q = _quote(client).json()
    _start(client, q)
    code, out, folder = _worker_run(fake, monkeypatch, capsys)
    assert code == 0
    assert "[loomloom] stage=submit" in out and "[loomloom] stage=download" in out
    assert KEY not in out
    assert len(fake["backend"].executed) == 1
    remote = json.loads((folder / "remote.json").read_text(encoding="utf-8"))
    assert remote["run_id"] == "remote-1"
    result = json.loads((folder / "result.json").read_text(encoding="utf-8"))
    assert [c["index"] for c in result["clips"]] == [1, 2]
    assert result["clips"][0]["scene"] == "cá voi"
    assert (folder / "clips" / "loomloom-video-01.mp4").is_file()
    assert KEY not in (folder / "job.json").read_text(encoding="utf-8")
    assert KEY not in (folder / "request.json").read_text(encoding="utf-8")


def test_worker_failure_is_logged_in_plain_text_without_the_key(fake, client, monkeypatch, capsys):
    q = _quote(client).json()
    _start(client, q)
    fake["backend"].fail_execute = svc.LoomLoomAPIError(f"rejected {KEY}", status_code=400)
    code, out, folder = _worker_run(fake, monkeypatch, capsys)
    assert code == 1 and KEY not in out
    assert "[loomloom] error=" in out
    assert not (folder / "remote.json").exists()  # nothing was accepted, so a resume is refused later


def test_resume_waits_for_the_same_remote_run_and_never_executes_again(fake, client, monkeypatch, capsys):
    q = _quote(client).json()
    _start(client, q)
    folder = fake["starts"][0]["folder"]
    lm._atomic_json(folder / "remote.json", {"run_id": "remote-1", "transaction_id": "t-1"})
    payload = json.dumps({"request": fake["starts"][0]["stdin"]["request"],
                          "remote": {"run_id": "remote-1", "transaction_id": "t-1"}})
    code, _out, _ = _worker_run(fake, monkeypatch, capsys, payload=payload)
    assert code == 0
    assert fake["backend"].executed == []
    assert fake["backend"].waited == ["remote-1"]


# --- runs: state, candidates, choice ------------------------------------------------------------------------

def _finished_run(fake, client, monkeypatch, capsys):
    q = _quote(client).json()
    _start(client, q)
    code, _out, folder = _worker_run(fake, monkeypatch, capsys)
    assert code == 0
    _set_state(folder, "done", finished_at=time.time())
    return folder


def test_run_detail_lists_candidates_as_media_urls_and_no_key(fake, client, monkeypatch, capsys):
    folder = _finished_run(fake, client, monkeypatch, capsys)
    body = client.get(f"{BASE}/runs/{folder.name}").json()
    assert body["state"] == "done" and len(body["candidates"]) == 2
    first = body["candidates"][0]
    assert first["url"].startswith("/api/v1/studio/media/studio-jobs/loomloom-video/")
    assert first["url"].endswith("clips/loomloom-video-01.mp4")
    assert body["chosen"] == [] and KEY not in json.dumps(body)


def test_choice_is_saved_and_shown(fake, client, monkeypatch, capsys):
    folder = _finished_run(fake, client, monkeypatch, capsys)
    resp = client.put(f"{BASE}/runs/{folder.name}/choice", json={"chosen": [2]})
    assert resp.status_code == 200 and resp.json()["chosen"] == [2]
    again = client.get(f"{BASE}/runs/{folder.name}").json()
    assert again["chosen"] == [2] and again["candidates"][1]["chosen"] is True


def test_choice_refuses_clips_that_are_not_in_the_run(fake, client, monkeypatch, capsys):
    folder = _finished_run(fake, client, monkeypatch, capsys)
    resp = client.put(f"{BASE}/runs/{folder.name}/choice", json={"chosen": [9]})
    assert resp.status_code == 422


def test_choice_is_refused_while_the_run_is_not_finished(fake, client, monkeypatch, capsys):
    q = _quote(client).json()
    _start(client, q)
    folder = fake["starts"][0]["folder"]
    _set_state(folder, "running")
    resp = client.put(f"{BASE}/runs/{folder.name}/choice", json={"chosen": [1]})
    assert resp.status_code == 409


def test_unknown_run_is_not_found(fake, client):
    assert client.get(f"{BASE}/runs/does-not-exist").status_code == 404
    assert client.get(f"{BASE}/runs/..%2Fetc").status_code in (404, 422)


def test_runs_list_shows_the_recent_run(fake, client, monkeypatch, capsys):
    folder = _finished_run(fake, client, monkeypatch, capsys)
    items = client.get(f"{BASE}/runs").json()["items"]
    assert [i["id"] for i in items] == [folder.name]


# --- cancel and resume ---------------------------------------------------------------------------------------

def test_cancel_only_stops_a_running_run_here(fake, client, monkeypatch):
    q = _quote(client).json()
    _start(client, q)
    folder = fake["starts"][0]["folder"]
    calls = []
    monkeypatch.setattr(lm.runner, "cancel", lambda f: calls.append(f) or "cancelled")
    _set_state(folder, "running")
    resp = client.post(f"{BASE}/runs/{folder.name}/cancel")
    assert resp.status_code == 200 and calls == [folder]
    _set_state(folder, "done", finished_at=time.time())
    assert client.post(f"{BASE}/runs/{folder.name}/cancel").status_code == 409


def test_resume_is_refused_when_the_remote_run_is_unknown(fake, client):
    q = _quote(client).json()
    _start(client, q)
    folder = fake["starts"][0]["folder"]
    _set_state(folder, "failed", finished_at=time.time())
    resp = client.post(f"{BASE}/runs/{folder.name}/resume")
    assert resp.status_code == 409 and resp.json()["data"]["code"] == "cannot_resume"
    assert fake["backend"].executed == []


def test_resume_of_a_known_remote_run_starts_a_child_without_a_charge(fake, client):
    q = _quote(client).json()
    _start(client, q)
    folder = fake["starts"][0]["folder"]
    lm._atomic_json(folder / "request.json", fake["starts"][0]["stdin"]["request"])  # the worker wrote it first
    lm._atomic_json(folder / "remote.json", {"run_id": "remote-1", "transaction_id": "t-1"})
    _set_state(folder, "interrupted", finished_at=time.time())
    resp = client.post(f"{BASE}/runs/{folder.name}/resume")
    assert resp.status_code == 200
    child = fake["starts"][-1]
    assert child["stdin"]["remote"] == {"run_id": "remote-1", "transaction_id": "t-1"}
    assert child["key"].startswith("resume-")
    assert fake["backend"].executed == []


def test_resume_refuses_another_account(fake, client, monkeypatch):
    q = _quote(client).json()
    _start(client, q)
    folder = fake["starts"][0]["folder"]
    lm._atomic_json(folder / "request.json", fake["starts"][0]["stdin"]["request"])
    lm._atomic_json(folder / "remote.json", {"run_id": "remote-1", "transaction_id": "t-1"})
    _set_state(folder, "failed", finished_at=time.time())
    monkeypatch.setattr(lm, "_digest", lambda: "c" * 64)
    resp = client.post(f"{BASE}/runs/{folder.name}/resume")
    assert resp.status_code == 409 and resp.json()["data"]["code"] == "account_changed"


# --- no secret in any answer, route shape -------------------------------------------------------------------

def test_no_answer_carries_the_key(fake, client, monkeypatch, capsys):
    folder = _finished_run(fake, client, monkeypatch, capsys)
    answers = [client.get(f"{BASE}/options").text, client.get(f"{BASE}/runs").text,
               client.get(f"{BASE}/runs/{folder.name}").text]
    assert all(KEY not in text for text in answers)


def test_routes_are_under_the_studio_api(client):
    spec = client.get("/openapi.json").json()
    assert f"{BASE}/quote" in spec["paths"] and f"{BASE}/runs/{{run_id}}/choice" in spec["paths"]


def test_the_registry_knows_the_loomloom_video_source_without_importing_the_controller():
    import subprocess
    import sys
    code = ("from app.studio import jobs; s = jobs.sources().get('loomloom-video'); "
            "print(s is not None and s.makes_video)")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=str(lm.Path(__file__).resolve().parents[2]))
    assert out.stdout.strip().endswith("True"), out.stderr[-500:]
