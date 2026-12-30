"""Kill the supervisor at each step; a resumed supervisor must finish without starting a child twice."""

from __future__ import annotations

import pytest

from app.studio import batches
from test.studio.test_batches_fakes import FakeEngine, new_batch


@pytest.fixture
def no_supervisor(monkeypatch):
    calls = []
    monkeypatch.setattr(batches, "ensure_supervisor", lambda batch_id: calls.append(batch_id))
    return calls


class Killed(Exception):
    """Stands in for the supervisor process dying at that exact step."""


def _kill_at(monkeypatch, name: str, hit: int):
    seen = {"n": 0}
    def checkpoint(step: str) -> None:
        if step == name:
            seen["n"] += 1
            if seen["n"] == hit:
                raise Killed(step)
    monkeypatch.setattr(batches, "CHECKPOINT", checkpoint)


STEPS = ["ideas_written", "ideas_recorded", "begin", "child_started", "running", "settled"]


@pytest.mark.parametrize("step", STEPS)
@pytest.mark.parametrize("hit", [1, 2])
def test_kill_at_each_step_then_resume_finishes_without_double_start(monkeypatch, studio_home, no_supervisor, step, hit):
    if step.startswith("ideas") and hit > 1:
        pytest.skip("the ideas step runs once per batch")
    engine = FakeEngine(monkeypatch, ideas=3, ticks=1)
    created = new_batch(count=3, auto=True)
    _kill_at(monkeypatch, step, hit)
    with pytest.raises(Killed):
        batches.supervise(created.id)
    monkeypatch.setattr(batches, "CHECKPOINT", lambda _step: None)  # the next supervisor runs to the end
    assert batches.supervise(created.id) == 0
    detail = batches.get(created.id)
    assert [i.state for i in detail.items] == ["done", "done", "done"], detail.items
    assert len(engine.created) == len(set(engine.created)) == 4  # ideas child + one per video


def test_second_supervisor_exits_while_the_first_holds_the_lock(monkeypatch, studio_home, no_supervisor):
    from filelock import FileLock

    FakeEngine(monkeypatch, ideas=2, ticks=0)
    created = new_batch(count=2)
    lock = FileLock(str(batches._root() / created.id / "supervisor.lock"))
    lock.acquire()
    try:
        assert batches.supervise(created.id) == 0
        assert batches.get(created.id).phase == "ideas"  # it did nothing
    finally:
        lock.release()


def test_item_added_while_supervisor_was_leaving_is_not_lost(monkeypatch, studio_home, no_supervisor):
    FakeEngine(monkeypatch, ideas=1, ticks=0)
    created = new_batch(count=1)
    assert batches.supervise(created.id) == 0
    batches.build(created.id, batches.BuildIn())
    batches.add_item(created.id, batches.ItemIn(idea="Thêm sau khi dựng"))
    assert batches.supervise(created.id) == 0
    assert batches.get(created.id).done == 2


def test_no_supervisor_after_a_crash_shows_interrupted_and_resume_finishes(monkeypatch, studio_home, no_supervisor):
    FakeEngine(monkeypatch, ideas=2, ticks=0)
    created = new_batch(count=2)
    assert batches.supervise(created.id) == 0
    batches.build(created.id, batches.BuildIn())
    assert batches.get(created.id).state == "interrupted"  # nobody is supervising the build
    resumed = batches.build(created.id, batches.BuildIn())  # resume: no new consent needed
    assert resumed.phase == "building" and no_supervisor[-1] == created.id
    assert batches.supervise(created.id) == 0
    assert batches.get(created.id).state == "done"


@pytest.mark.parametrize("bad", ["..\\outside", "A"*32, "0"*31, "0"*33, "g"*32, "a"*32+"\n"])
def test_invalid_id_never_touches_storage(monkeypatch, bad):
    monkeypatch.setattr(batches, "_root", lambda: pytest.fail("accessed storage before validating id"))
    for call in (batches.get, batches.cancel, batches.ensure_supervisor, batches.supervise,
                 lambda key: batches.build(key, batches.BuildIn()),
                 lambda key: batches.add_item(key, batches.ItemIn(idea="Vàng")),
                 lambda key: batches.edit_item(key, 1, batches.ItemEdit(idea="Vàng")),
                 lambda key: batches.remove_item(key, 1), lambda key: batches.cancel_item(key, 1),
                 lambda key: batches.retry(key, 1)):
        with pytest.raises(batches.StudioError) as exc:
            call(bad)
        assert exc.value.code == "not_found"


def test_crash_after_start_replays_reserved_id(monkeypatch, studio_home, no_supervisor):
    engine = FakeEngine(monkeypatch)
    body = batches.BatchIn(topic="Vàng", idempotency_key="once", consent=True)
    def crash(batch_id):
        raise Killed(batch_id)
    monkeypatch.setattr(batches, "ensure_supervisor", crash)
    with pytest.raises(Killed) as error:
        batches.create(body)
    monkeypatch.setattr(batches, "ensure_supervisor", no_supervisor.append)
    assert batches.create(body).id == str(error.value)
    assert len(engine.created) == 1


def test_failed_reservation_starts_nothing(monkeypatch, studio_home, no_supervisor):
    from pathlib import Path

    engine = FakeEngine(monkeypatch)
    body = batches.BatchIn(topic="Vàng", idempotency_key="write")
    replace = Path.replace
    def fail(path, target):
        if target == batches._idem_path():
            raise OSError("full")
        return replace(path, target)
    with monkeypatch.context() as patch:
        patch.setattr(Path, "replace", fail)
        with pytest.raises((OSError, batches.StudioError)):
            batches.create(body)
    assert not engine.created
    assert batches.create(body).id == batches.create(body).id
    assert len(engine.created) == 1


@pytest.mark.parametrize("whole", [True, False])
def test_stop_before_begin_preserves_consent(monkeypatch, studio_home, no_supervisor, whole):
    engine = FakeEngine(monkeypatch, paid=True)
    batch = new_batch(count=1, auto=True, consent=True)
    batches._advance(batch.id)
    begin = batches._begin
    def stop(key, n):
        batches.cancel(key) if whole else batches.cancel_item(key, n)
        return begin(key, n)
    monkeypatch.setattr(batches, "_begin", stop)
    batches._advance(batch.id)
    assert batches.get(batch.id).items[0].state == "cancelled"
    assert batches._record(batch.id)["consent_items"] == 1
    assert not engine.consents


def test_dead_ideas_supervisor_resumes_existing_request(monkeypatch, studio_home, no_supervisor):
    engine = FakeEngine(monkeypatch)
    batch = new_batch(count=1)
    batches._update(batch.id, supervisor="gone", supervisor_at=0)
    monkeypatch.setattr(batches.background, "is_alive", lambda folder: False)
    assert batches.get(batch.id).state == "interrupted"
    batches.build(batch.id, batches.BuildIn())
    assert no_supervisor == [batch.id, batch.id]
    batches.supervise(batch.id)
    assert batches.get(batch.id).state == "ready"
    assert len(engine.created) == 1


def test_recover_finished_unattached_retry(monkeypatch, studio_home, no_supervisor):
    engine = FakeEngine(monkeypatch, fail_topics=["Ý tưởng 1"])
    batch = new_batch(count=1, auto=True)
    batches.supervise(batch.id)
    engine.fail_topics.clear()
    batches.retry(batch.id, 1)
    _kill_at(monkeypatch, "child_started", 1)
    with pytest.raises(Killed):
        batches.supervise(batch.id)
    batches.supervise(batch.id)
    assert batches.get(batch.id).done == 1
    assert len(engine.created) == 3


def test_missing_film_is_not_done_in_list_or_detail(monkeypatch, studio_home, no_supervisor):
    engine = FakeEngine(monkeypatch)
    batch = new_batch(count=1, auto=True)
    batches.supervise(batch.id)
    assert batches.list_batches()[0].done == 1
    engine.children.pop(engine.created[-1])
    row = batches.list_batches()[0]
    assert row.done == 0 and row.state == "failed"
    assert batches.get(batch.id).items[0].state == "failed"
    batches.retry(batch.id, 1)
    batches.supervise(batch.id)
    assert batches.get(batch.id).done == 1


def test_crash_before_parent_write_keeps_reservation(monkeypatch, studio_home, no_supervisor):
    engine = FakeEngine(monkeypatch)
    body = batches.BatchIn(topic="Vàng", idempotency_key="reserve")
    with monkeypatch.context() as patch:
        def crash(key, record):
            raise Killed(key)
        patch.setattr(batches, "_save", crash)
        with pytest.raises(Killed) as error:
            batches.create(body)
    assert not engine.created
    assert batches.create(body).id == str(error.value)
    assert len(engine.created) == 1
