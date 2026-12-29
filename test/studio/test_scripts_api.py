"""Script routes: writer readiness, LLM generation with fakes, and the LoomLoom quote → run flow."""

import pytest

from app.services import loomloom
from app.studio.create import loomloom_scripts, script_store
from app.studio.create import scripts as script_service

BASE = "/api/v1/studio/scripts"


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(script_store, "root", lambda: tmp_path / "scripts")
    return tmp_path / "scripts"


@pytest.fixture
def settings(monkeypatch):
    values = {"llm_provider": "ollama", "script_generation_backend": "local"}
    monkeypatch.setattr(script_service, "snapshot", lambda: dict(values))
    return values


# --- saved scripts over HTTP -------------------------------------------------------------

def test_create_update_list_and_conflict(client, store):
    created = client.post(BASE, json=dict(title="Vàng", topic="Kinh tế", lines=[{"text": "Vàng là kim loại."}]))
    assert created.status_code == 201, created.text
    record = created.json()
    assert record["revision"] == 1 and record["reading_seconds"] > 0
    updated = client.put(f"{BASE}/{record['id']}",
                         json=dict(title="Vàng 2", lines=[{"text": "Mới."}], base_revision=1))
    assert updated.status_code == 200 and updated.json()["revision"] == 2
    stale = client.put(f"{BASE}/{record['id']}", json=dict(title="Cũ", lines=[], base_revision=1))
    assert stale.status_code == 409 and stale.json()["data"]["code"] == "revision_conflict"
    listed = client.get(BASE, params={"q": "mới"}).json()
    assert listed["total"] == 1 and listed["items"][0]["title"] == "Vàng 2"


def test_duplicate_delete_and_export(client, store):
    record = client.post(BASE, json=dict(title="Ngủ", lines=[{"speaker": "An", "text": "Ngủ đủ giấc."}])).json()
    copy = client.post(f"{BASE}/{record['id']}/duplicate")
    assert copy.status_code == 201 and copy.json()["title"].endswith("(bản sao)")
    txt = client.get(f"{BASE}/{record['id']}/export", params={"format": "txt"})
    assert txt.status_code == 200 and txt.text == "An: Ngủ đủ giấc.\n"
    assert "attachment" in txt.headers["content-disposition"] and "filename*=UTF-8''" in txt.headers["content-disposition"]
    js = client.get(f"{BASE}/{record['id']}/export", params={"format": "json"})
    assert js.json()["id"] == record["id"]
    assert client.delete(f"{BASE}/{record['id']}").status_code == 204
    assert client.get(f"{BASE}/{record['id']}").status_code == 404


def test_bad_id_in_path_is_rejected(client, store):
    assert client.get(f"{BASE}/..%2F..%2Fsecret").status_code in (404, 422)
    assert client.get(f"{BASE}/ZZZZZZZZZZZZ").status_code in (404, 422)


def test_import_and_estimate(client, store):
    draft = client.post(f"{BASE}/import-text", json=dict(text="Một.\n\nHai ba.\n", title="T")).json()
    assert [line["text"] for line in draft["lines"]] == ["Một.", "Hai ba."]
    stats = client.post(f"{BASE}/estimate", json=draft).json()
    assert stats["word_count"] == 3 and stats["line_count"] == 2


def test_options_say_when_no_writer_key_is_set(client, store, settings, monkeypatch):
    from app.models.llm_provider import get_llm_provider

    settings["llm_provider"] = "openai"
    monkeypatch.setattr(script_service, "snapshot", lambda: dict(settings))
    body = client.get(f"{BASE}/options").json()
    spec = get_llm_provider("openai")
    assert body["writer"]["ready"] is False
    assert spec.default_label in body["writer"]["reason"]
    assert body["backend"] == "local" and body["keyword_amount"] == {"default": 5, "matched": 8}


def test_generate_refuses_without_key(client, store, settings, monkeypatch):
    settings["llm_provider"] = "openai"
    monkeypatch.setattr(script_service, "snapshot", lambda: dict(settings))
    resp = client.post(f"{BASE}/generate", json=dict(subject="Vàng"))
    assert resp.status_code == 424 and resp.json()["data"]["code"] == "llm_not_ready"


def test_generate_keeps_script_when_keywords_fail(store, settings, monkeypatch):
    from app.services import llm

    calls = {}

    def fake_script(**kwargs):
        calls["script"] = kwargs
        return "Vàng tăng giá khi lạm phát cao."

    def fake_terms(subject, script, **kwargs):
        calls["terms"] = kwargs
        return []

    monkeypatch.setattr(llm, "generate_script", fake_script)
    monkeypatch.setattr(llm, "generate_terms", fake_terms)
    from app.studio.create.models import GenerateIn

    body = script_service.generate(GenerateIn(subject="Vàng", paragraphs=2, match_keywords_to_script=True)).model_dump()
    assert body["script"].startswith("Vàng tăng giá")
    assert body["keywords"] == [] and body["warnings"]
    assert calls["script"]["paragraph_number"] == 2 and calls["terms"]["amount"] == 8


def test_generate_failed_script_is_an_error(store, settings, monkeypatch):
    from app.services import llm
    from app.studio.create.models import GenerateIn
    from app.studio.errors import StudioError

    monkeypatch.setattr(llm, "generate_script", lambda **kw: "")
    with pytest.raises(StudioError) as caught:
        script_service.generate(GenerateIn(subject="Vàng"))
    assert caught.value.status == 502 and caught.value.code == "script_failed"


# --- LoomLoom --------------------------------------------------------------------------

class FakeBackend:
    def __init__(self, log):
        self.log = log
        self.status = "running"
        self.error = None
        self.completed = 0

    def prepare_script_batch(self, **kwargs):
        self.log.append(("prepare", kwargs))
        return loomloom.LoomLoomScriptBatch(input_rows=({"subject": kwargs["subject"]},))

    def quote(self, batch):
        return loomloom.LoomLoomQuote(
            quote_id="quote-1", listing_version_id="lv-1", currency="T", task_count=len(batch.input_rows),
            estimated_buyer_payable_t=12, estimated_buyer_payable_amount="", input_rows=batch.input_rows)

    def execute(self, batch, *, client_request_id, listing_version_id, confirm):
        self.log.append(("execute", client_request_id, listing_version_id, confirm))
        return loomloom.LoomLoomExecution(run_id="run-1", transaction_id="t-1", transaction_status="ok",
                                          listing_version_id=listing_version_id)

    def get_run(self, run_id):
        self.log.append(("get_run", run_id))
        if self.error is not None:
            raise self.error
        return loomloom.LoomLoomRun(run_id, self.status, 1, self.completed, 0, 0, "")

    def get_script_results(self, run_id):
        return loomloom.LoomLoomScriptBatchResult(
            candidates=(loomloom.LoomLoomScriptCandidate(0, "Kịch bản vàng", ("vàng", "giá")),),
            errors=(loomloom.LoomLoomCandidateError(1, "Hết hạn mức"),))


@pytest.fixture
def remote(monkeypatch, store):
    log = []
    backend = FakeBackend(log)
    state = {"digest": "digest-A"}
    monkeypatch.setattr(loomloom_scripts, "_backend", lambda values: backend)
    monkeypatch.setattr(loomloom_scripts, "_credentials",
                        lambda: ({}, "secret-token", state["digest"]))
    monkeypatch.setattr(loomloom_scripts.script_service, "snapshot", lambda: {})
    loomloom_scripts.reset_for_tests()
    return dict(log=log, backend=backend, state=state)


def _quote(client):
    resp = client.post(f"{BASE}/loomloom/quote", json=dict(subject="Vàng", candidate_count=2, duration_seconds=60))
    assert resp.status_code == 200, resp.text
    return resp.json()


def test_quote_run_poll_and_candidates(client, remote):
    quoted = _quote(client)
    assert quoted["task_count"] == 1 and "quote_token" in quoted
    assert "secret-token" not in str(quoted)
    run = client.post(f"{BASE}/loomloom/runs", json=dict(quote_token=quoted["quote_token"], confirm=True))
    assert run.status_code == 200 and run.json()["run_id"] == "run-1"
    execute = next(entry for entry in remote["log"] if entry[0] == "execute")
    assert execute[1].startswith("mpt-") and execute[2] == "lv-1" and execute[3] is True
    remote["backend"].status, remote["backend"].completed = "completed", 1
    done = client.get(f"{BASE}/loomloom/runs/run-1").json()
    assert done["status"] == "completed"
    assert done["candidates"][0]["script"] == "Kịch bản vàng"
    assert done["candidate_errors"][0]["message"] == "Hết hạn mức"
    # A completed run is not polled again.
    calls_before = len([e for e in remote["log"] if e[0] == "get_run"])
    client.get(f"{BASE}/loomloom/runs/run-1")
    assert len([e for e in remote["log"] if e[0] == "get_run"]) == calls_before


def test_one_quote_cannot_charge_twice(client, remote):
    quoted = _quote(client)
    body = dict(quote_token=quoted["quote_token"], confirm=True)
    assert client.post(f"{BASE}/loomloom/runs", json=body).status_code == 200
    again = client.post(f"{BASE}/loomloom/runs", json=body)
    assert again.status_code == 409 and again.json()["data"]["code"] == "quote_unavailable"
    assert len([e for e in remote["log"] if e[0] == "execute"]) == 1


def test_run_needs_explicit_confirmation(client, remote):
    quoted = _quote(client)
    resp = client.post(f"{BASE}/loomloom/runs", json=dict(quote_token=quoted["quote_token"], confirm=False))
    assert resp.status_code == 422
    assert not [e for e in remote["log"] if e[0] == "execute"]


def test_changed_account_never_reaches_the_remote_run(client, remote):
    quoted = _quote(client)
    remote["state"]["digest"] = "digest-B"
    resp = client.post(f"{BASE}/loomloom/runs", json=dict(quote_token=quoted["quote_token"], confirm=True))
    assert resp.status_code == 409 and resp.json()["data"]["code"] == "account_changed"
    assert not [e for e in remote["log"] if e[0] == "execute"]


def test_run_for_other_account_is_not_polled(client, remote):
    quoted = _quote(client)
    client.post(f"{BASE}/loomloom/runs", json=dict(quote_token=quoted["quote_token"], confirm=True))
    remote["state"]["digest"] = "digest-B"
    body = client.get(f"{BASE}/loomloom/runs/run-1").json()
    assert body["status"] == "account_changed"
    assert not [e for e in remote["log"] if e[0] == "get_run"]


def test_retryable_poll_errors_back_off_then_pause(client, remote, monkeypatch):
    quoted = _quote(client)
    client.post(f"{BASE}/loomloom/runs", json=dict(quote_token=quoted["quote_token"], confirm=True))
    remote["backend"].error = loomloom.LoomLoomAPIError("timeout", retryable=True)
    first = client.get(f"{BASE}/loomloom/runs/run-1").json()
    assert first["status"] == "running" and first["poll_failures"] == 1 and first["retry_after"] > 0
    # While waiting, no remote call is made.
    before = len([e for e in remote["log"] if e[0] == "get_run"])
    client.get(f"{BASE}/loomloom/runs/run-1")
    assert len([e for e in remote["log"] if e[0] == "get_run"]) == before
    # Skip the wait and fail until the limit is reached.
    records = loomloom_scripts._load_runs()
    for _ in range(loomloom_scripts.MAX_POLL_FAILURES):
        records["run-1"]["retry_after"] = 0
        loomloom_scripts._save_runs(records)
        body = client.get(f"{BASE}/loomloom/runs/run-1").json()
        records = loomloom_scripts._load_runs()
    assert body["status"] == "paused"
    assert records["run-1"]["paused"] is True
    resumed = client.post(f"{BASE}/loomloom/runs/run-1/resume").json()
    assert resumed["status"] in ("running", "paused")


def test_stop_tracking_forgets_only_locally(client, remote):
    quoted = _quote(client)
    client.post(f"{BASE}/loomloom/runs", json=dict(quote_token=quoted["quote_token"], confirm=True))
    assert client.delete(f"{BASE}/loomloom/runs/run-1").status_code == 204
    assert client.get(f"{BASE}/loomloom/runs/run-1").status_code == 404
    assert not [e for e in remote["log"] if e[0] == "get_run"]


def test_missing_loomloom_key_is_refused_before_any_call(client, store, monkeypatch):
    monkeypatch.setattr(loomloom_scripts.script_service, "snapshot", lambda: {})
    resp = client.post(f"{BASE}/loomloom/quote", json=dict(subject="Vàng"))
    assert resp.status_code == 424 and resp.json()["data"]["code"] == "loomloom_key_missing"
