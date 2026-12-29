"""Studio Việt start through the heavy slot (app/studio/heavy.py), with fakes at the edges.

The real worker is not started here: the background runner is replaced by a recorder, and the
render lock is replaced by a fake turn. What is checked: the immediate branch reports running,
the deferred branch writes a request without the key and hands the rest to the background runner.
"""
import json

from app.studio import background, heavy


class FakeQueue:
    job = None
    library = None

    def __init__(self, started: bool):
        self.started = started
        self.calls: list[dict] = []

    def busy(self):
        return False

    def start(self, **kwargs):
        self.calls.append(kwargs)
        return self.started


class FakeTurn:
    def __init__(self):
        self.released = False

    def release(self):
        self.released = True


def test_immediate_start_reports_running_and_releases_the_turn(monkeypatch):
    turn = FakeTurn()
    queue = FakeQueue(started=True)
    monkeypatch.setattr(heavy, "ensure_library_yield", lambda: None)
    monkeypatch.setattr(heavy, "try_turn", lambda: turn)
    monkeypatch.setattr(heavy, "_wait_taken", lambda run_id: None)

    state, run_id = heavy.start_vietnamese(queue, "run-now", {"topic": "a", "api": None}, token="")

    assert (state, run_id) == ("running", "run-now")
    assert queue.calls and queue.calls[0]["topic"] == "a"
    assert turn.released


def test_busy_queue_on_immediate_start_says_busy(monkeypatch):
    turn = FakeTurn()
    monkeypatch.setattr(heavy, "ensure_library_yield", lambda: None)
    monkeypatch.setattr(heavy, "try_turn", lambda: turn)
    monkeypatch.setattr(heavy, "_wait_taken", lambda run_id: None)

    state, _ = heavy.start_vietnamese(FakeQueue(started=False), "run-busy", {"topic": "a"}, token="")

    assert state == "busy" and turn.released


def test_deferred_start_writes_request_without_key_and_queues(monkeypatch, tmp_path):
    recorded: list[dict] = []
    monkeypatch.setattr(heavy, "ensure_library_yield", lambda: None)
    monkeypatch.setattr(heavy, "try_turn", lambda: None)
    monkeypatch.setattr(heavy, "_request_dir", lambda: tmp_path / "requests")
    monkeypatch.setattr(background, "start", lambda *args, **kwargs: recorded.append(kwargs) or {})

    kwargs = {"topic": "Vàng", "api": ("https://example.invalid/v1", "m1", "SECRET-KEY")}
    state, run_id = heavy.start_vietnamese(FakeQueue(started=True), "run-later", kwargs, token="SECRET-KEY")

    assert (state, run_id) == ("queued", "run-later")
    [request] = list((tmp_path / "requests").glob("run-later-*.json"))
    text = request.read_text("utf-8")
    assert "SECRET-KEY" not in text
    assert json.loads(text)["kwargs"]["api"] == ["https://example.invalid/v1", "m1"]
    assert recorded and recorded[0]["secret_env"] == {"MPT_HEAVY_VN_TOKEN": "SECRET-KEY"}
    assert recorded[0]["exclusive"] == "gpu"
    assert recorded[0]["idempotency_key"] == "vn:run-later"
