"""Batch engine: ideas, sequential build, failures, retry, cancel, edit, consent. Fake Creative engine."""

from __future__ import annotations

import pytest

from app.studio import batches
from app.studio.errors import StudioError
import pytest as _pytest  # noqa: E402

from test.studio.test_batches_fakes import FakeEngine, fake_stop, new_batch


@_pytest.fixture
def no_supervisor(monkeypatch):
    calls = []
    monkeypatch.setattr(batches, "ensure_supervisor", lambda batch_id: calls.append(batch_id))
    return calls


def _drive(batch_id):
    """Run the supervisor until it has nothing left to do, as the detached process would."""
    assert batches.supervise(batch_id) == 0


def test_ideas_are_written_then_wait_for_review(monkeypatch, studio_home, no_supervisor):
    engine = FakeEngine(monkeypatch, ideas=3, ticks=1)
    created = new_batch(count=3)
    assert created.phase == "ideas" and created.state == "writing"
    _drive(created.id)
    detail = batches.get(created.id)
    assert detail.phase == "ready"
    assert [i.idea for i in detail.items] == ["Ý tưởng 1", "Ý tưởng 2", "Ý tưởng 3"]
    assert all(i.state == "queued" for i in detail.items)
    assert len(engine.created) == 1  # only the ideas child so far


def test_build_runs_one_video_after_another_in_order(monkeypatch, studio_home, no_supervisor):
    engine = FakeEngine(monkeypatch, ideas=3, ticks=1)
    created = new_batch(count=3)
    _drive(created.id)
    detail = batches.build(created.id, batches.BuildIn())
    assert detail.phase == "building" and detail.state == "interrupted"  # supervisor faked: nobody runs it
    assert no_supervisor[-1] == created.id  # build asked for a supervisor
    _drive(created.id)
    detail = batches.get(created.id)
    assert detail.state == "done" and detail.done == 3
    assert [i.state for i in detail.items] == ["done", "done", "done"]
    assert detail.items[0].voice == "Giọng nữ" and detail.items[0].score == 7.5
    children = engine.created[1:]  # first was the ideas child
    assert len(children) == 3 and len(set(children)) == 3


def test_a_batch_that_ends_while_it_is_read_is_done_not_interrupted(monkeypatch, studio_home, no_supervisor):
    FakeEngine(monkeypatch, ideas=2, ticks=0)
    created = new_batch(count=2)
    _drive(created.id)
    batches.build(created.id, batches.BuildIn())

    def ends_now(_record):
        monkeypatch.setattr(batches, "_supervisor_alive", lambda _record: False)
        _drive(created.id)
        return False

    monkeypatch.setattr(batches, "_supervisor_alive", ends_now)
    detail = batches.get(created.id)
    assert detail.state == "done" and detail.done == 2


def test_auto_builds_without_review(monkeypatch, studio_home, no_supervisor):
    FakeEngine(monkeypatch, ideas=2, ticks=0)
    created = new_batch(count=2, auto=True, consent=True)
    _drive(created.id)
    detail = batches.get(created.id)
    assert detail.state == "done" and detail.done == 2 and detail.auto


def test_one_failed_video_does_not_stop_the_rest(monkeypatch, studio_home, no_supervisor):
    FakeEngine(monkeypatch, ideas=3, ticks=0, fail_topics=["Ý tưởng 2"])
    created = new_batch(count=3, auto=True)
    _drive(created.id)
    detail = batches.get(created.id)
    assert [i.state for i in detail.items] == ["done", "failed", "done"]
    assert detail.state == "partial" and detail.done == 2
    assert detail.items[1].error == "Dựng hình lỗi, thử lại."
    assert detail.items[1].hint  # the next step is always said


def test_retry_builds_only_the_failed_video(monkeypatch, studio_home, no_supervisor):
    engine = FakeEngine(monkeypatch, ideas=3, ticks=0, fail_topics=["Ý tưởng 2"])
    created = new_batch(count=3, auto=True)
    _drive(created.id)
    before = len(engine.created)
    engine.fail_topics.clear()
    retried = batches.retry(created.id, 2)
    assert retried.items[1].state == "queued"
    _drive(created.id)
    assert batches.get(created.id).state == "done"
    assert len(engine.created) - before == 1  # the two that were done were not started again


def test_cancel_stops_the_queue_and_the_running_child(monkeypatch, studio_home, no_supervisor):
    engine = FakeEngine(monkeypatch, ideas=3, ticks=0)
    fake_stop(engine, monkeypatch)
    created = new_batch(count=3)
    _drive(created.id)
    batches.build(created.id, batches.BuildIn())
    detail = batches.cancel(created.id)
    assert detail.state == "cancelled"
    assert all(i.state == "cancelled" for i in detail.items)
    _drive(created.id)  # the supervisor must not start anything after cancel
    assert len(engine.created) == 1


def test_cancel_one_video_keeps_the_others(monkeypatch, studio_home, no_supervisor):
    FakeEngine(monkeypatch, ideas=3, ticks=0)
    created = new_batch(count=3)
    _drive(created.id)
    batches.remove_item(created.id, 2)
    batches.build(created.id, batches.BuildIn())
    detail = batches.cancel_item(created.id, 1)
    assert [i.state for i in detail.items] == ["cancelled", "queued"]
    _drive(created.id)
    assert [i.state for i in batches.get(created.id).items] == ["cancelled", "done"]


def test_edit_and_remove_only_before_build(monkeypatch, studio_home, no_supervisor):
    FakeEngine(monkeypatch, ideas=3, ticks=0)
    created = new_batch(count=3)
    _drive(created.id)
    edited = batches.edit_item(created.id, 1, batches.ItemEdit(idea="Vàng tăng vì lạm phát"))
    assert edited.items[0].idea == "Vàng tăng vì lạm phát"
    removed = batches.remove_item(created.id, 3)
    assert [i.n for i in removed.items] == [1, 2]
    batches.build(created.id, batches.BuildIn())
    _drive(created.id)
    with pytest.raises(StudioError) as exc:
        batches.edit_item(created.id, 1, batches.ItemEdit(idea="Muộn"))
    assert exc.value.status == 409  # built already: no more edits


def test_add_item_after_ready_and_build_it(monkeypatch, studio_home, no_supervisor):
    FakeEngine(monkeypatch, ideas=2, ticks=0)
    created = new_batch(count=2)
    _drive(created.id)
    added = batches.add_item(created.id, batches.ItemIn(idea="Một góc nhìn mới"))
    assert [i.n for i in added.items] == [1, 2, 3]
    batches.build(created.id, batches.BuildIn())
    _drive(created.id)
    assert batches.get(created.id).done == 3


def test_paid_writer_needs_consent_for_the_build(monkeypatch, studio_home, no_supervisor):
    FakeEngine(monkeypatch, ideas=2, ticks=0, paid=True)
    created = new_batch(count=2, consent=True)
    _drive(created.id)
    with pytest.raises(StudioError) as exc:
        batches.build(created.id, batches.BuildIn(consent=False))
    assert exc.value.code == "consent_required"
    assert exc.value.hint


def test_consent_covers_exactly_the_videos_in_the_build(monkeypatch, studio_home, no_supervisor):
    engine = FakeEngine(monkeypatch, ideas=3, ticks=0, paid=True)
    created = new_batch(count=3, consent=True)
    _drive(created.id)
    batches.remove_item(created.id, 3)
    batches.build(created.id, batches.BuildIn(consent=True))
    _drive(created.id)
    assert engine.consents == [True, True]  # two videos queued at build, consent covers both
    assert batches._record(created.id)["consent_items"] == 0


def test_unknown_batch_is_404(studio_home):
    with pytest.raises(StudioError) as exc:
        batches.get("0" * 32)
    assert exc.value.status == 404
