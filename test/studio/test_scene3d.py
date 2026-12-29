"""Blender 3D bridge film: readiness, plan (local and ChatGPT), render through the durable runner.

The engine is a child script that prints the same STEP/FRAME/DONE/FAILED lines as
``app.studio.anime.workers``; Blender, Codex and FFmpeg are never run. The worker itself is
also run in-process with ``vn.cinema.movie`` and ``vn.direction.chatgpt`` replaced.
"""

import json
import sys
import time

import pytest

from app.studio import background
from app.studio.anime import scene3d
from app.studio.cartoons.readiness import Check
from app.studio.errors import StudioError

KEY_A = "scene3d-test-0001"
KEY_B = "scene3d-test-0002"
KEY_PLAN = "scene3d-plan-0001"
PLAN_JSON = {"time": "moon", "weather": "snow", "costume": "jade", "opening": "wide", "first": "leap",
             "second": "parry", "finish": "counter", "camera": "orbit", "pace": "balanced"}
FAKE = r'''
import json, os, pathlib, sys, time
path = pathlib.Path(sys.argv[-1])
req = json.loads(path.read_text("utf8"))
if req["mode"] == "direction":
    print("STEP Gửi mô tả đến ChatGPT qua Codex", flush=True)
    plan = {"time": "moon", "weather": "snow", "costume": "jade", "opening": "wide", "first": "leap",
            "second": "parry", "finish": "counter", "camera": "orbit", "pace": "balanced"}
    pathlib.Path(req["out"]).write_text(json.dumps({"plan": plan}), "utf8")
    sys.exit(0)
print("STEP Chuẩn bị cảnh Blender", flush=True)
for n in (250, 500, 970):
    print(f"FRAME {n} 1000", flush=True)
    time.sleep(0.05)
print("STEP Dựng khung hình 3D", flush=True)
print("STEP Ghép âm thanh và lưu MP4", flush=True)
out = pathlib.Path(os.environ["MPT_TEST_VN_OUT"])
out.mkdir(parents=True, exist_ok=True)
(out / "Video-20260101-000000-abcdef.mp4").write_bytes(b"\x00\x00\x00\x18ftypmp42fake")
print("DONE Video-20260101-000000-abcdef.mp4", flush=True)
'''


@pytest.fixture
def ready(monkeypatch):
    monkeypatch.setattr(scene3d, "render_checks", lambda: [
        Check(key="blender", label="Blender", ok=True, reason="ok"),
        Check(key="ffmpeg", label="FFmpeg", ok=True, reason="ok"),
        Check(key="disk", label="Dung lượng", ok=True, reason="ok"),
    ])
    monkeypatch.setattr(scene3d, "_codex_ready", lambda: (True, ""))


@pytest.fixture
def home(tmp_path, monkeypatch, jobs_home):
    import vn.paths

    monkeypatch.setattr(vn.paths, "HOME", tmp_path / "vn-home")
    (tmp_path / "vn-home" / "outputs").mkdir(parents=True)
    monkeypatch.setenv("MPT_TEST_VN_OUT", str(tmp_path / "vn-home" / "outputs"))
    monkeypatch.setattr("app.studio.cartoons.runs.requests_dir", lambda: _dir(tmp_path, "requests"))
    fake = tmp_path / "fake_scene3d.py"
    fake.write_text(FAKE, "utf8")
    monkeypatch.setattr(scene3d, "_python_argv", lambda request: [sys.executable, str(fake), "--request", str(request)])
    monkeypatch.setattr(scene3d, "_workdir", lambda: tmp_path)
    return tmp_path


def _dir(tmp_path, name):
    folder = tmp_path / name
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _wait(predicate, seconds=20.0):
    deadline = time.time() + seconds
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(0.1)
    return False


def _local(job):
    return job.id.split(":", 1)[1]


# --- readiness and the plan -------------------------------------------------------------

def test_options_say_what_is_missing_in_plain_words(monkeypatch):
    monkeypatch.setattr(scene3d.shutil, "which", lambda name, *a, **k: None)
    monkeypatch.setattr("vn.cinema.blender", lambda: None)
    monkeypatch.setattr(scene3d, "_codex_ready", lambda: (False, "Không tìm thấy Codex CLI trên máy này."))
    out = scene3d.options()
    assert out.can_render is False
    assert out.blocked_reason == "Cần Blender 4.5 LTS trong PATH hoặc trong thư mục work/blender."
    failing = {c.key: c for c in out.readiness if not c.ok}
    assert set(failing) >= {"blender", "ffmpeg"}
    assert all(c.reason and c.action for c in failing.values())
    assert out.codex_ready is False and out.codex_link == "/settings/llm?provider=codex"
    assert [f.key for f in out.fields] == ["time", "weather", "costume", "opening", "first", "second",
                                           "finish", "camera", "pace"]
    assert out.fields[0].label == "Thời điểm" and out.fields[0].options[1].label == "Trăng tròn"


def test_local_plan_reads_the_brief_into_plain_rows(ready):
    result = scene3d.start_plan(scene3d.PlanStart(brief="trăng tròn, tuyết rơi, áo xanh ngọc, bật nhảy", source="local", idempotency_key=KEY_PLAN))
    assert result.job is None and result.plan is not None
    rows = {r.key: r for r in result.plan.rows}
    assert rows["weather"].value == "snow" and rows["weather"].value_label == "Tuyết rơi"
    assert rows["costume"].value_label == "Xanh ngọc"
    assert set(result.plan.values) == set(PLAN_JSON)


def test_local_plan_refuses_broken_json_in_vietnamese(ready):
    with pytest.raises(StudioError) as info:
        scene3d.start_plan(scene3d.PlanStart(brief='{"time": "mặt trời"}', source="local", idempotency_key=KEY_PLAN))
    assert info.value.status == 422
    assert info.value.message == "Thông số JSON không hợp lệ."


def test_chatgpt_plan_needs_consent_before_anything_runs(ready, home):
    with pytest.raises(StudioError) as info:
        scene3d.start_plan(scene3d.PlanStart(brief="Hai kiếm khách", source="codex", idempotency_key=KEY_PLAN))
    assert info.value.code == "consent_required"
    assert background.find_by_key(scene3d.PLAN_ENGINE, KEY_PLAN) is None


def test_chatgpt_plan_runs_in_background_and_returns_the_plan(ready, home):
    result = scene3d.start_plan(scene3d.PlanStart(brief="Hai kiếm khách trên cầu", source="codex",
                                                  consent_chatgpt=True, idempotency_key=KEY_PLAN))
    assert result.job is not None and result.plan is None
    local = _local(result.job)
    assert _wait(lambda: scene3d.plan_result(local).job.state == "done")
    done = scene3d.plan_result(local)
    assert done.plan is not None and done.plan.values == PLAN_JSON


# --- render -----------------------------------------------------------------------------

def test_render_is_refused_when_blender_is_missing(home, monkeypatch):
    monkeypatch.setattr(scene3d, "render_checks", lambda: [
        Check(key="blender", label="Blender", ok=False, reason="Cần Blender 4.5 LTS trong PATH hoặc trong thư mục work/blender.",
              action="Cài Blender 4.5 LTS rồi mở lại Studio.")])
    with pytest.raises(StudioError) as info:
        scene3d.start_render(scene3d.RenderStart(plan=PLAN_JSON, idempotency_key=KEY_A))
    assert info.value.status == 424 and info.value.code == "blender_missing"


def test_render_rejects_an_unknown_choice(ready, home):
    bad = dict(PLAN_JSON, time="mặt trời")
    with pytest.raises(StudioError) as info:
        scene3d.start_render(scene3d.RenderStart(plan=bad, idempotency_key=KEY_A))
    assert info.value.status == 422


def test_render_runs_durably_with_real_progress_and_the_same_key_returns_one_run(ready, home):
    job = scene3d.start_render(scene3d.RenderStart(plan=PLAN_JSON, idempotency_key=KEY_A))
    again = scene3d.start_render(scene3d.RenderStart(plan=PLAN_JSON, idempotency_key=KEY_A))
    assert _local(job) == _local(again)
    local = _local(job)
    assert _wait(lambda: scene3d.job(local).state == "done")
    done = scene3d.run(local)
    assert done.job.progress == 1.0
    assert done.resolution == "Full HD 1080p"
    assert [o.name for o in done.job.outputs] == ["Video-20260101-000000-abcdef.mp4"]
    assert done.plan is not None and done.plan.values == PLAN_JSON
    assert [s.key for s in done.job.stages] == ["prepare", "render", "compose"]


def test_run_history_lists_films_newest_first(ready, home):
    scene3d.start_render(scene3d.RenderStart(plan=PLAN_JSON, idempotency_key=KEY_A))
    assert _wait(lambda: len(scene3d.history()) == 1 and scene3d.history()[0].job.state == "done")
    assert scene3d.history()[0].job.title.startswith("Cảnh 3D trên cầu")


def test_unknown_run_is_not_found(home):
    with pytest.raises(StudioError) as info:
        scene3d.run("20260101-000000-abcdef12")
    assert info.value.status == 404


# --- the worker itself, in process ------------------------------------------------------

def test_worker_reports_frames_and_names_the_film(tmp_path, monkeypatch, capsys):
    from app.studio.anime import workers

    import vn.cinema

    calls = {}

    def fake_movie(progress, full, plan):
        calls["plan"], calls["full"] = plan, full
        for value in (0.2, 0.5, 0.97, 1.0):
            progress(value)
        out = tmp_path / "Video-x.mp4"
        out.write_bytes(b"x")
        return out

    monkeypatch.setattr(vn.cinema, "movie", fake_movie)
    request = tmp_path / "req.json"
    request.write_text(json.dumps({"mode": "scene3d", "plan": PLAN_JSON, "full": False}), "utf8")
    assert workers.run(str(request)) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[-1] == "DONE Video-x.mp4"
    assert "STEP Ghép âm thanh và lưu MP4" in lines
    assert "FRAME 200 1000" in lines and "FRAME 970 1000" in lines
    assert calls == {"plan": PLAN_JSON, "full": False}


def test_worker_turns_a_missing_blender_into_plain_words(tmp_path, monkeypatch, capsys):
    from app.studio.anime import workers

    import vn.cinema

    def no_blender(progress, full, plan):
        raise ValueError("Blender / FFmpeg")

    monkeypatch.setattr(vn.cinema, "movie", no_blender)
    request = tmp_path / "req.json"
    request.write_text(json.dumps({"mode": "scene3d", "plan": PLAN_JSON, "full": True}), "utf8")
    assert workers.run(str(request)) == 1
    assert "FAILED Thiếu Blender hoặc FFmpeg trên máy này." in capsys.readouterr().out
