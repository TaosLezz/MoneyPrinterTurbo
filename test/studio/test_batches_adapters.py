"""Batches for Studio Việt (local) and sitcom: fakes at the engine edge, no render, no writer.

The fake engines keep the same contract as the real ones: a start with the same idempotency key
answers the same run; a busy GPU queue raises the engine's ``busy`` error.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.studio import batches
from app.studio.cartoons import sitcom as sitcom_service
from app.studio.create import local as local_service
from app.studio.errors import StudioError


class Film:
    def __init__(self, name: str):
        self.name = name

    def model_dump(self, mode: str = "python"):
        return {"url": f"/media/{self.name}.mp4", "download": f"/media/{self.name}.mp4",
                "kind": "video", "name": f"{self.name}.mp4", "mime": "video/mp4", "size": 1}


class FakeAdapters:
    """Local and sitcom at the engine edge. A run is running for ``ticks`` reads, then ends."""

    def __init__(self, monkeypatch, *, ticks: int = 1, fail_ideas=(), busy_first: int = 0):
        self.ticks = ticks
        self.fail_ideas = set(fail_ideas)
        self.busy_first = busy_first
        self.runs: dict[str, dict] = {}  # local run id -> {"key", "topic", "reads", "stopped"}
        self.by_key: dict[str, str] = {}  # idempotency key -> run id (the engine's own record)
        self.starts: list[str] = []  # keys of the calls that really created a run
        self.calls = 0
        self.max_active = 0
        self.stopped: list[str] = []
        monkeypatch.setattr(batches, "POLL_SECONDS", 0)
        monkeypatch.setattr(batches.time, "sleep", lambda _s: None)
        monkeypatch.setattr(local_service, "start", self.local_start)
        monkeypatch.setattr(local_service, "report", self.local_report)
        monkeypatch.setattr(sitcom_service, "start", self.sitcom_start)
        monkeypatch.setattr(sitcom_service, "job", self.sitcom_job)
        monkeypatch.setattr(sitcom_service, "cancel", self.sitcom_cancel)
        from app.studio.create import quick
        from app.studio.create.rules import VoicePick
        self.voice_problem = False
        def pick(topic, voice, review):
            if self.voice_problem:
                return VoicePick(problem=quick.Problem("Chưa cài giọng đọc tiếng Việt nào trên máy này.", None)) if hasattr(quick, "Problem") else VoicePick(problem=SimpleNamespace(message="Chưa cài giọng đọc.", settings=None))
            return VoicePick(id="Ly" if voice in ("", "auto") else voice, name="Ly")
        monkeypatch.setattr(quick, "pick_vn_voice", pick)
        monkeypatch.setattr(batches, "_adapter_script", lambda engine, child: f"Mở đầu {child}\nKết thúc {child}")

    def _active(self) -> int:
        return sum(1 for r in self.runs.values() if r["reads"] < self.ticks and not r["stopped"])

    def local_start(self, body):
        self.calls += 1
        if self.calls <= self.busy_first:
            raise local_service.busy()
        run_id = self.by_key.get(body.idempotency_key)
        if run_id is None:
            assert body.writer == "ollama" and body.consents.api is False  # no paid writer for a batch
            run_id = f"20261230-0000{len(self.runs):02d}-{len(self.runs):06x}"
            self.by_key[body.idempotency_key] = run_id
            self.starts.append(body.idempotency_key)
            self.max_active = max(self.max_active, self._active() + 1)
            self.runs[run_id] = {"key": body.idempotency_key, "topic": body.topic, "reads": 0,
                                 "stopped": False, "voice": body.voice}
        return SimpleNamespace(run_id=run_id, state="queued", replayed=False)

    def local_report(self, run_id):
        run = self.runs.get(run_id)
        if run is None:
            raise StudioError(404, "not_found", "Không tìm thấy lượt dựng này.")
        run["reads"] += 1
        active = run["reads"] <= self.ticks and not run["stopped"]
        failed = run["topic"] in self.fail_ideas and not active
        done = not active and not failed and not run["stopped"]
        return SimpleNamespace(
            state="cancelled" if run["stopped"] else "running" if active else "failed" if failed else "done", progress=0.5 if active else None,
            stage_label="Ghép hình" if active else "", voice=run["voice"],
            video=Film(run_id) if done else None,
            error_tail="STEP plan\nSTEP render\nTraceback: ffmpeg exited 1" if failed else None,
        )

    def sitcom_start(self, body):
        run_id = self.by_key.get(body.idempotency_key)
        if run_id is None:
            run_id = f"sitcom-{len(self.runs):04d}"
            self.by_key[body.idempotency_key] = run_id
            self.starts.append(body.idempotency_key)
            self.runs[run_id] = {"key": body.idempotency_key, "topic": body.topic, "reads": 0,
                                 "stopped": False, "voice": ""}
        return SimpleNamespace(id=f"sitcom:{run_id}")

    def sitcom_job(self, local):
        run = self.runs[local]
        run["reads"] += 1
        active = run["reads"] <= self.ticks and not run["stopped"]
        state = "running" if active else ("cancelled" if run["stopped"] else "done")
        return SimpleNamespace(state=state, progress=None, stage="Dựng phim" if active else "",
                               outputs=[] if active or run["stopped"] else [Film(local)], problem=None)

    def stop(self, local):
        self.runs[local]["stopped"] = True
        self.stopped.append(local)

    def sitcom_cancel(self, local):
        self.stop(local)
        return self.sitcom_job(local)


def _local(ideas, **kw):
    options = kw.pop("options", None) or batches.BatchOptions(count=max(1, len(ideas)), seconds=30)
    return batches.BatchIn(engine="local", topic="Tại sao vàng tăng giá?", voice="vi-VN-HoaiMyNeural-Female",
                           ideas=ideas, options=options, **kw)


def _sitcom(ideas, **kw):
    return batches.BatchIn(engine="sitcom", topic="Tại sao vàng tăng giá?", ideas=ideas,
                           options=batches.BatchOptions(count=max(1, len(ideas)), seconds=30), **kw)


IDEAS = ["Vàng tăng vì lạm phát", "Vàng tăng vì USD yếu", "Vàng tăng vì ngân hàng mua"]


@pytest.fixture
def no_supervisor(monkeypatch):
    calls = []
    monkeypatch.setattr(batches, "ensure_supervisor", lambda batch_id: calls.append(batch_id))
    return calls


def test_local_batch_waits_for_build_then_runs_one_after_another(monkeypatch, studio_home, no_supervisor):
    fake = FakeAdapters(monkeypatch, ticks=1)
    created = batches.create(_local(IDEAS))
    assert created.phase == "ready" and created.state == "ready"
    assert fake.starts == []  # nothing starts before the build
    assert [i.provider for i in created.items] == [batches.ADAPTER_PROVIDER["local"]] * 3
    batches.build(created.id, batches.BuildIn())
    batches.supervise(created.id)
    done = batches.get(created.id)
    assert done.state == "done" and done.done == 3
    assert all(i.film and i.film["url"].startswith("/media/") for i in done.items)
    assert fake.max_active == 1  # never two heavy runs at once
    assert len(set(fake.starts)) == 3


def test_local_auto_builds_without_the_stop(monkeypatch, studio_home, no_supervisor):
    FakeAdapters(monkeypatch, ticks=0)
    created = batches.create(_local(IDEAS, auto=True))
    assert created.phase == "building"
    assert no_supervisor == [created.id]


@pytest.mark.parametrize("step", ["begin", "child_started", "running", "settled"])
def test_kill_at_each_step_then_resume_adopts_the_run(monkeypatch, studio_home, no_supervisor, step):
    fake = FakeAdapters(monkeypatch, ticks=1)
    created = batches.create(_local(IDEAS))
    batches.build(created.id, batches.BuildIn())
    seen = {"n": 0}
    def checkpoint(name: str) -> None:
        if name == step:
            seen["n"] += 1
            if seen["n"] == 2:
                raise RuntimeError("killed")
    monkeypatch.setattr(batches, "CHECKPOINT", checkpoint)
    with pytest.raises(RuntimeError):
        batches.supervise(created.id)
    monkeypatch.setattr(batches, "CHECKPOINT", lambda _s: None)
    batches.supervise(created.id)
    final = batches.get(created.id)
    assert final.state == "done" and final.done == 3
    assert len(fake.starts) == len(set(fake.starts)) == 3  # no run was created twice


def test_failed_video_does_not_stop_the_rest(monkeypatch, studio_home, no_supervisor):
    FakeAdapters(monkeypatch, ticks=1, fail_ideas=[IDEAS[1]])
    created = batches.create(_local(IDEAS))
    batches.build(created.id, batches.BuildIn())
    batches.supervise(created.id)
    result = batches.get(created.id)
    states = [i.state for i in result.items]
    assert states == ["done", "failed", "done"]
    assert result.items[1].error == "Video này không hoàn thành."  # never the tail of the log
    assert result.state == "partial"


def test_busy_gpu_slot_waits_instead_of_failing(monkeypatch, studio_home, no_supervisor):
    FakeAdapters(monkeypatch, ticks=1, busy_first=2)
    created = batches.create(_local(IDEAS[:1]))
    batches.build(created.id, batches.BuildIn())
    batches.supervise(created.id)
    result = batches.get(created.id)
    assert result.items[0].state == "done"


def test_retry_uses_a_new_key_so_the_engine_starts_a_new_run(monkeypatch, studio_home, no_supervisor):
    fake = FakeAdapters(monkeypatch, ticks=1, fail_ideas=[IDEAS[0]])
    created = batches.create(_local(IDEAS[:1]))
    batches.build(created.id, batches.BuildIn())
    batches.supervise(created.id)
    assert batches.get(created.id).items[0].state == "failed"
    fake.fail_ideas.clear()
    batches.retry(created.id, 1)
    batches.supervise(created.id)
    assert batches.get(created.id).items[0].state == "done"
    assert fake.starts[0].endswith("-1-1") and fake.starts[1].endswith("-1-2")


def test_cancel_batch_stops_sitcom_and_local(monkeypatch, studio_home, no_supervisor):
    fake = FakeAdapters(monkeypatch, ticks=5)
    sit = batches.create(_sitcom(IDEAS[:2]))
    batches.build(sit.id, batches.BuildIn())
    batches.ensure_supervisor = lambda _id: None
    batches._advance(sit.id)  # start the first sitcom run
    cancelled = batches.cancel(sit.id)
    assert cancelled.state == "cancelled"
    assert fake.stopped  # the running sitcom run was really stopped
    loc = batches.create(_local(IDEAS[:2]))
    batches.build(loc.id, batches.BuildIn())
    batches._advance(loc.id)
    from app.studio import jobs

    monkeypatch.setattr(jobs, "sources", lambda: {"vietnamese": SimpleNamespace(cancel=fake.stop)})
    after = batches.cancel(loc.id)
    assert after.state == "cancelled"
    assert not after.hint
    assert after.items[0].child_id == fake.stopped[-1]
    assert all(item.state == "cancelled" for item in after.items)


@pytest.mark.parametrize("where", ["item", "queue", "starting"])
def test_local_child_stopped(monkeypatch, studio_home, no_supervisor, where):
    from app.studio import jobs

    fake = FakeAdapters(monkeypatch, ticks=10)
    monkeypatch.setattr(jobs, "sources", lambda: {"vietnamese": SimpleNamespace(cancel=fake.stop)})
    batch = batches.create(_local(IDEAS[:2], auto=True))
    if where == "starting":
        monkeypatch.setattr(batches, "CHECKPOINT", lambda step:
                            batches.cancel_item(batch.id, 1) if step == "child_started" else None)
    batches._advance(batch.id)
    if where == "queue":
        jobs.sources()["vietnamese"].cancel(next(iter(fake.runs)))
        assert batches.get(batch.id).items[0].state == "cancelled"
        batches._advance(batch.id)
    elif where == "item":
        batches.cancel_item(batch.id, 1)
    assert fake.stopped == list(fake.runs)
    assert [item.state for item in batches.get(batch.id).items] == ["cancelled", "queued"]


def test_sitcom_batch_runs_and_reports_done(monkeypatch, studio_home, no_supervisor):
    FakeAdapters(monkeypatch, ticks=1)
    created = batches.create(_sitcom(IDEAS[:2]))
    batches.build(created.id, batches.BuildIn())
    batches.supervise(created.id)
    assert batches.get(created.id).state == "done"


def test_same_idempotency_key_returns_the_same_batch(monkeypatch, studio_home, no_supervisor):
    FakeAdapters(monkeypatch)
    first = batches.create(_local(IDEAS, idempotency_key="double-click-1"))
    second = batches.create(_local(IDEAS, idempotency_key="double-click-1"))
    assert first.id == second.id
    assert len(batches.list_batches()) == 1


def test_same_key_with_other_body_is_refused(monkeypatch, studio_home, no_supervisor):
    FakeAdapters(monkeypatch)
    batches.create(_local(IDEAS, idempotency_key="double-click-2"))
    with pytest.raises(StudioError) as err:
        batches.create(_local(IDEAS[:2], idempotency_key="double-click-2"))
    assert err.value.code == "idempotency_conflict"


def test_validation_refuses_before_anything_is_written(monkeypatch, studio_home, no_supervisor):
    fake = FakeAdapters(monkeypatch)
    with pytest.raises(StudioError) as err:
        batches.create(_local([]))
    assert err.value.code == "ideas_required"
    fake.voice_problem = True
    with pytest.raises(StudioError) as err:
        batches.create(batches.BatchIn(engine="local", topic="x", voice="", ideas=["a"]))
    assert err.value.code == "not_ready"
    fake.voice_problem = False
    with pytest.raises(StudioError) as err:
        batches.create(batches.BatchIn(engine="local", topic="x", voice="v", ideas=["a"],
                                       options=batches.BatchOptions(seconds=90)))
    assert err.value.code == "seconds_range"
    assert batches.list_batches() == []


# --- angles written by the configured writer (A) and the write_ideas path ----------------------

def _ready(monkeypatch, *, ready=True, paid=()):
    from app.studio.creative import writers
    row = writers.Writer(role="ideas", provider="ollama", model="qwen", free=not paid, configured=True)
    monkeypatch.setattr(writers, "readiness", lambda: writers.Readiness(
        ready=ready, writers=[row] if ready else [], paid=list(paid)))


def _llm(monkeypatch, angles=None, error=None):
    from app.creative.planner import llm
    calls = []
    def ask(role, prompt, model_cls, *, request, ledger, **_kw):
        calls.append((role, request.allow_paid_api))
        if error:
            raise error
        return model_cls(angles=angles)
    monkeypatch.setattr(llm, "ask", ask)
    return calls


def test_angles_need_a_ready_writer_and_say_so(monkeypatch, studio_home):
    _ready(monkeypatch, ready=False)
    with pytest.raises(StudioError) as err:
        batches.angles(batches.AnglesIn(topic="Vàng", count=3))
    assert err.value.code == "not_ready"


def test_angles_dedupe_and_keep_count(monkeypatch, studio_home):
    _ready(monkeypatch)
    _llm(monkeypatch, angles=["Lạm phát", "lạm  phát", "USD yếu", "Ngân hàng mua", "Thứ năm"])
    out = batches.angles(batches.AnglesIn(topic="Vàng", count=3))
    assert out.angles == ["Lạm phát", "USD yếu", "Ngân hàng mua"]
    assert out.paid is False and out.writer == "ollama/qwen"


def test_paid_writer_needs_consent_for_the_call(monkeypatch, studio_home):
    _ready(monkeypatch, paid=("openai/gpt",))
    calls = _llm(monkeypatch, angles=["A"])
    with pytest.raises(StudioError) as err:
        batches.angles(batches.AnglesIn(topic="Vàng", count=1))
    assert err.value.code == "consent_required" and calls == []
    out = batches.angles(batches.AnglesIn(topic="Vàng", count=1, consent=True))
    assert out.paid is True and calls == [("ideas", True)]


def test_writer_error_text_is_not_shown(monkeypatch, studio_home):
    _ready(monkeypatch)
    _llm(monkeypatch, error=RuntimeError("secret http://key@host failed"))
    with pytest.raises(StudioError) as err:
        batches.angles(batches.AnglesIn(topic="Vàng", count=2))
    assert err.value.code == "writer_failed" and "secret" not in err.value.message


def test_write_ideas_then_build_runs_end_to_end(monkeypatch, studio_home, no_supervisor):
    fake = FakeAdapters(monkeypatch, ticks=1)
    _ready(monkeypatch)
    _llm(monkeypatch, angles=IDEAS)
    created = batches.create(_local([], write_ideas=True, auto=True, options=batches.BatchOptions(count=3, seconds=30)))
    assert created.phase == "ideas" and fake.starts == []
    batches._advance(created.id)  # the ideas step
    assert batches.get(created.id).phase == "building"
    batches.supervise(created.id)
    done = batches.get(created.id)
    assert done.state == "done" and [i.idea for i in done.items] == IDEAS


def test_write_ideas_failure_hands_the_angles_to_the_person(monkeypatch, studio_home, no_supervisor):
    FakeAdapters(monkeypatch)
    _ready(monkeypatch)
    _llm(monkeypatch, error=RuntimeError("down"))
    created = batches.create(_local([], write_ideas=True, options=batches.BatchOptions(count=3, seconds=30)))
    batches._advance(created.id)
    result = batches.get(created.id)
    assert result.phase == "ready" and result.items == [] and result.error
    typed = batches.add_item(created.id, batches.ItemIn(idea="Vàng tăng vì lạm phát"))
    assert len(typed.items) == 1


# --- classic: free sources only -----------------------------------------------------------------

class FakeClassic:
    def __init__(self, monkeypatch, *, paid_consents=False):
        from app.controllers.studio import classic as classic_controller
        from app.studio.classic import admission
        from app.studio.engines import classic as classic_engine
        self.tasks: dict[str, dict] = {}
        self.generated: list[str] = []
        self.paid = paid_consents
        monkeypatch.setattr(batches, "_classic_free_source", lambda: ("pixabay", "Pixabay"))
        monkeypatch.setattr(admission, "check", self.check)
        monkeypatch.setattr(classic_controller, "generate", self.generate)
        monkeypatch.setattr(classic_engine.ClassicSource, "get", lambda _src, local: self.get_task(local))

    def check(self, params, *_a, **_k):
        consents = [SimpleNamespace(flag="paid")] if self.paid else []
        return SimpleNamespace(signature="a" * 64, consents=consents)

    def generate(self, body):
        task_id = f"task-{len(self.generated) + 1:04d}-abcd"
        self.generated.append(body.params.video_subject)
        self.tasks[task_id] = {"subject": body.params.video_subject, "reads": 0}
        return SimpleNamespace(task_id=task_id, rejoined=False)

    def get_task(self, local):
        task = self.tasks.get(local)
        if task is None:
            return None
        task["reads"] += 1
        done = task["reads"] >= 2
        return SimpleNamespace(state="done" if done else "running", progress=None, stage="Ghép video",
                               outputs=[Film(local)] if done else [], problem=None)


def test_classic_batch_runs_on_a_free_source(monkeypatch, studio_home, no_supervisor):
    fake = FakeClassic(monkeypatch)
    created = batches.create(batches.BatchIn(engine="classic", topic="Vàng", ideas=IDEAS[:2],
                                             options=batches.BatchOptions(count=2, seconds=30)))
    batches.build(created.id, batches.BuildIn())
    batches.supervise(created.id)
    done = batches.get(created.id)
    assert done.state == "done" and fake.generated == IDEAS[:2]
    assert done.items[0].provider.startswith("Nguồn video miễn phí")


def test_classic_batch_refuses_a_paid_source_without_generating(monkeypatch, studio_home, no_supervisor):
    fake = FakeClassic(monkeypatch, paid_consents=True)
    created = batches.create(batches.BatchIn(engine="classic", topic="Vàng", ideas=IDEAS[:1],
                                             options=batches.BatchOptions(count=1, seconds=30)))
    batches.build(created.id, batches.BuildIn())
    batches.supervise(created.id)
    result = batches.get(created.id)
    assert fake.generated == [] and result.items[0].state == "failed"
    assert result.items[0].error == "Nguồn này có phí, không đưa vào lô."


def test_classic_create_refuses_without_free_source(monkeypatch, studio_home, no_supervisor):
    monkeypatch.setattr(batches, "_classic_free_source", lambda: (_ for _ in ()).throw(
        StudioError(409, "not_ready", "Chưa có nguồn video miễn phí nào có khóa.")))
    with pytest.raises(StudioError) as err:
        batches.create(batches.BatchIn(engine="classic", topic="Vàng", ideas=IDEAS[:1]))
    assert err.value.code == "not_ready" and batches.list_batches() == []


# --- home page (C): several videos from the plan ----------------------------------------------

def test_home_plan_counts_local_sitcom_stock_as_batches():
    from app.studio.create import rules
    assert {"creative", "local", "sitcom", "stock"} <= set(rules.BATCH_STYLES)
    assert "review" not in rules.BATCH_STYLES


def test_home_several_local_videos_need_ideas_when_no_writer(monkeypatch, studio_home, no_supervisor):
    from app.studio.create import quick
    from app.studio.creative import writers
    monkeypatch.setattr(writers, "readiness", lambda: writers.Readiness(ready=False, writers=[], paid=[]))
    start = quick.Start(topic="Tại sao vàng tăng giá?", script="", seconds=30, ratio="9:16", count=3,
                        consent=False, voice_id="vi-VN-HoaiMyNeural-Female", key="home-key-1")
    with pytest.raises(StudioError) as err:
        quick._start_local(start)
    assert err.value.code == "ideas_needed" and "Tạo lô" in err.value.hint
    assert batches.list_batches() == []


def test_home_several_local_videos_start_a_batch_that_writes_ideas(monkeypatch, studio_home, no_supervisor):
    from app.studio.create import quick
    FakeAdapters(monkeypatch)
    _ready(monkeypatch)
    _llm(monkeypatch, angles=IDEAS)
    start = quick.Start(topic="Tại sao vàng tăng giá?", script="", seconds=30, ratio="9:16", count=3,
                        consent=False, voice_id="vi-VN-HoaiMyNeural-Female", key="home-key-2")
    out = quick._start_local(start)
    detail = batches.get(out["batch_id"])
    assert detail.engine == "local" and detail.phase == "ideas"
    again = quick._start_local(start)  # the same click again: the same batch
    assert again["batch_id"] == out["batch_id"]


# --- voice, script per video (read-only), paid writer flag -----------------------------------

def test_auto_voice_is_resolved_once_and_kept_for_every_video(monkeypatch, studio_home, no_supervisor):
    FakeAdapters(monkeypatch, ticks=1)
    created = batches.create(batches.BatchIn(engine="local", topic="Vàng", voice="", ideas=IDEAS[:2],
                                             options=batches.BatchOptions(count=2, seconds=30)))
    assert batches._record(created.id)["voice"] == "Ly"
    batches.build(created.id, batches.BuildIn())
    batches.supervise(created.id)
    assert all(i.voice == "Ly" for i in batches.get(created.id).items)


def test_each_video_shows_its_script_once_written(monkeypatch, studio_home, no_supervisor):
    FakeAdapters(monkeypatch, ticks=1)
    created = batches.create(_local(IDEAS[:2]))
    assert all(i.script == "" for i in created.items)  # nothing written before the build
    batches.build(created.id, batches.BuildIn())
    batches.supervise(created.id)
    done = batches.get(created.id)
    assert done.items[0].script.startswith("Mở đầu ") and "\nKết thúc " in done.items[0].script


def test_script_reader_uses_the_project_page_reader(monkeypatch, studio_home):
    from app.studio import jobs
    from app.studio.project_details import ProjectExtras
    seen = []
    class Source:
        def details(self, local):
            seen.append(local)
            return ProjectExtras(script="Dòng một")
    monkeypatch.setattr(jobs, "sources", lambda: {"vietnamese": Source(), "classic": Source()})
    monkeypatch.setattr(batches, "_adapter_script", batches.__dict__["_adapter_script"])
    assert batches._adapter_script("local", "20261230-000000-abcdef") == "Dòng một"
    assert seen == ["20261230-000000-abcdef"]


def test_batch_engines_stop_at_ten_videos_but_creative_goes_to_fifty():
    import pytest
    from app.studio import batches
    from app.studio.errors import StudioError

    with pytest.raises(StudioError) as info:
        batches.create(batches.BatchIn(engine="local", topic="Vàng", options={"count": 11}))
    assert info.value.code == "too_many"
    assert batches.BatchOptions(count=50).count == 50
    with pytest.raises(Exception):
        batches.BatchOptions(count=51)


def test_parallel_posts_each_make_one_batch_and_none_fails(monkeypatch, studio_home, no_supervisor):
    """Several POSTs at once (own idempotency key each) all succeed, and the idempotency file keeps every key."""
    from concurrent.futures import ThreadPoolExecutor

    FakeAdapters(monkeypatch, ticks=1)

    def post(n: int):
        return batches.create(batches.BatchIn(
            engine="local", topic=f"Vàng {n}", voice="", ideas=IDEAS[:2],
            options=batches.BatchOptions(count=2, seconds=30), idempotency_key=f"par-{n}"))

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(post, range(12)))
    assert len({r.id for r in results}) == 12
    assert len(batches._idem_load()) == 12


def test_parallel_http_posts_all_succeed(client, monkeypatch, no_supervisor):
    """The same burst over HTTP: every POST answers 200, no 500, and each key gets its own batch."""
    from concurrent.futures import ThreadPoolExecutor

    FakeAdapters(monkeypatch, ticks=1)

    def post(n: int):
        return client.post("/api/v1/studio/batches", json={
            "engine": "local", "topic": f"Vàng {n}", "voice": "", "ideas": IDEAS[:2],
            "options": {"count": 2, "seconds": 30}, "idempotency_key": f"http-{n}"})

    with ThreadPoolExecutor(max_workers=8) as pool:
        responses = list(pool.map(post, range(10)))
    assert [r.status_code for r in responses] == [200] * 10, [r.text[:200] for r in responses if r.status_code != 200]
    assert len({r.json()["id"] for r in responses}) == 10


def test_parallel_creative_posts_share_request_safely(client, monkeypatch, no_supervisor):
    """Exercise the real request.json writer and reader, with no worker or paid writer."""
    from concurrent.futures import ThreadPoolExecutor
    from pathlib import Path
    from threading import Barrier, Event, Lock

    monkeypatch.setattr(batches.writers, "readiness", lambda: SimpleNamespace(ready=True, paid=[], writers=[]))
    monkeypatch.setattr(batches.jobs, "latest_for", lambda *args: None)
    monkeypatch.setattr(batches.jobs, "status", lambda *args: None)
    # Widen the window between truncating a shared request file and finishing the write.
    write = Path.write_text
    first, partial, read = Event(), Event(), Event()
    guard = Lock()

    def slow_write(path, *args, **kwargs):
        if path.name == "request.json":
            with guard:
                if not first.is_set():
                    first.set()
                    return write(path, *args, **kwargs)
            write(path, "{", encoding="utf8")
            partial.set()
            read.wait(timeout=2)
        return write(path, *args, **kwargs)

    def start(*args):
        partial.wait(timeout=0.2)

    monkeypatch.setattr(batches.jobs, "start_run", start)
    monkeypatch.setattr(Path, "write_text", slow_write)
    barrier = Barrier(8)

    def post(n):
        barrier.wait(timeout=5)
        response = client.post("/api/v1/studio/batches", json={
            "topic": "Cùng chủ đề", "engine": "creative", "options": {"count": 50},
            "idempotency_key": "same" if n % 2 else "",
        })
        read.set()
        return response

    with ThreadPoolExecutor(max_workers=8) as pool:
        responses = list(pool.map(post, range(8)))
    assert [r.status_code for r in responses] == [200] * 8
    assert len({r.json()["id"] for r in responses}) == 5
    assert all(r.json()["total"] == 50 for r in responses)
    assert len(no_supervisor) == 5


def test_create_lock_timeout_is_retryable(client, monkeypatch, no_supervisor):
    FakeAdapters(monkeypatch)
    monkeypatch.setattr(batches, "LOCK_TIMEOUT", 0)
    payload = {"topic": "Vàng", "engine": "local", "ideas": IDEAS, "idempotency_key": "retry"}
    with batches.FileLock(str(batches._root() / "create.lock")):
        assert client.post("/api/v1/studio/batches", json=payload).status_code == 409
        assert not batches.list_batches()
    first = client.post("/api/v1/studio/batches", json=payload)
    assert first.status_code == 200
    assert client.post("/api/v1/studio/batches", json=payload).json()["id"] == first.json()["id"]


def test_batch_list_orders_by_creation_time(studio_home, monkeypatch, no_supervisor):
    FakeAdapters(monkeypatch)
    ids = sorted(batches.create(_local(IDEAS)).id for _ in range(3))
    for day, batch_id in enumerate(reversed(ids), start=1):
        batches._update(batch_id, created_at=f"2026-01-0{day}T12:00:00")
    assert [row.id for row in batches.list_batches()] == ids


def test_failed_local_stop_keeps_running_item(studio_home, monkeypatch, no_supervisor):
    from app.studio import jobs

    def failed_stop(child):
        raise RuntimeError("busy")

    FakeAdapters(monkeypatch, ticks=10)
    monkeypatch.setattr(jobs, "sources", lambda: {"vietnamese": SimpleNamespace(cancel=failed_stop)})
    batch = batches.create(_local(IDEAS[:2], auto=True))
    batches._advance(batch.id)
    with pytest.raises(StudioError) as error:
        batches.cancel(batch.id)
    assert error.value.code == "stop_failed"
    assert [row.state for row in batches.get(batch.id).items] == ["running", "queued"]


def test_oversized_generated_idea_pauses_auto_build_for_edit(monkeypatch, studio_home, no_supervisor):
    _ready(monkeypatch)
    calls = _llm(monkeypatch, angles=["á" * 81])
    created = batches.create(_sitcom([], write_ideas=True, auto=True))
    batches._advance(created.id)
    result = batches.get(created.id)
    assert result.phase == "ready" and "80" in result.error
    assert result.items[0].idea == "á" * 81
    with pytest.raises(StudioError, match="80"):
        batches.build(created.id, batches.BuildIn())
    batches.edit_item(created.id, 1, batches.ItemEdit(idea="Mưa đầu mùa"))
    assert batches.build(created.id, batches.BuildIn()).phase == "building"
    assert len(calls) == 1


def test_retry_while_the_supervisor_process_is_closing_starts_a_new_one(monkeypatch, studio_home):
    """The process lock outlives the last look at the batch by a moment: a retry then must not wait for nobody."""
    fake = FakeAdapters(monkeypatch, ticks=0, fail_ideas=[IDEAS[0]])
    started = []
    monkeypatch.setattr(batches.background, "start",
                        lambda *a, **kw: started.append(1) or SimpleNamespace(name=f"run-{len(started)}"))
    monkeypatch.setattr(batches.background, "is_alive", lambda folder: True)  # still closing
    created = batches.create(_local(IDEAS[:1]))
    batches.build(created.id, batches.BuildIn())
    batches.ensure_supervisor(created.id)
    assert len(started) == 1  # alive and still looking: no second one
    batches.supervise(created.id)
    fake.fail_ideas.clear()
    assert batches.retry(created.id, 1).state == "running"
    assert len(started) == 2
    batches.supervise(created.id)
    assert batches.get(created.id).state == "done"


def test_a_video_retried_during_the_last_look_is_not_left_behind(monkeypatch, studio_home, no_supervisor):
    fake = FakeAdapters(monkeypatch, ticks=0, fail_ideas=[IDEAS[0]])
    created = batches.create(_local(IDEAS[:1]))
    batches.build(created.id, batches.BuildIn())
    close, seen = batches._close, []

    def retried_first(batch_id):
        if not seen:
            seen.append(1)
            fake.fail_ideas.clear()
            batches.retry(batch_id, 1)
        return close(batch_id)

    monkeypatch.setattr(batches, "_close", retried_first)
    batches.supervise(created.id)
    assert batches.get(created.id).state == "done"
