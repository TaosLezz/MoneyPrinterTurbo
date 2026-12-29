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
