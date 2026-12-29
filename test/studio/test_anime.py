"""Anime AI: readiness, validation, planning and rendering through the real durable runner.

The engine is faked with a child script that prints the same STEP/FAILED/DONE lines as
``vn.anime``; no Ollama, Codex, GPU, FFmpeg or model is touched. ``_request_main`` is also run
in-process with ``movie`` and ``plan`` replaced.
"""

import json
import sys
import time

import pytest

from app.studio import background, jobs, media, projects
from app.studio.anime import service, spec
from app.studio.cartoons.readiness import Check
from app.studio.errors import StudioError

KEY_A = "anime-test-0001"
KEY_B = "anime-test-0002"
FAKE = r'''
import json, os, pathlib, sys, time
path = pathlib.Path(sys.argv[-1])
req = json.loads(path.read_text("utf8"))
if req["mode"] == "plan":
    print("STEP Viết ba cảnh", flush=True)
    pathlib.Path(req["out"]).write_text(json.dumps({"shots": ["cô gái tóc lam cầm gậy phép", "chàng trai tóc đỏ giáp đen", "nữ kiếm sĩ tóc xanh lục"]}), "utf8")
    print("STEP Đã viết ba cảnh", flush=True)
    sys.exit(0)
if req["seed"] == 2:
    print("STEP Khởi động PyTorch", flush=True)
    print("FAILED Thiếu VRAM. Thử bản nhẹ khi GPU rảnh.", flush=True)
    sys.exit(1)
if req["seed"] == 1:
    print("STEP Khởi động PyTorch", flush=True)
    print("STEP Vẽ nhân vật 1/3", flush=True)
    time.sleep(120)
print("STEP Khởi động PyTorch", flush=True)
print("STEP Vẽ nhân vật 1/3", flush=True)
print("STEP Tạo chuyển động 2/3", flush=True)
print("STEP Dựng ba cảnh, nội suy chuyển động và phối âm", flush=True)
stills = pathlib.Path(req["stills"])
stills.mkdir(parents=True, exist_ok=True)
for n in (1, 2, 3):
    (stills / f"scene-{n}.png").write_bytes(b"\x89PNG\r\n\x1a\nfake")
out = pathlib.Path(os.environ["MPT_TEST_VN_OUT"])
out.mkdir(parents=True, exist_ok=True)
(out / "Video-20260101-000000-abcdef.mp4").write_bytes(b"\x00\x00\x00\x18ftypmp42fake")
print("PEAK 1200", flush=True)
print("DONE Video-20260101-000000-abcdef.mp4", flush=True)
'''


def _ok(key, label):
    return lambda: Check(key=key, label=label, ok=True, reason="sẵn sàng")


@pytest.fixture
def ready(monkeypatch):
    monkeypatch.setattr(service, "render_checks", lambda: [
        Check(key="env", label="Môi trường", ok=True, reason="ok"),
        Check(key="weights", label="Mô hình", ok=True, reason="ok"),
        Check(key="ffmpeg", label="FFmpeg", ok=True, reason="ok"),
        Check(key="gpu", label="GPU", ok=True, reason="ok"),
        Check(key="disk", label="Dung lượng", ok=True, reason="ok"),
    ])
    monkeypatch.setattr(service, "_planner_list", lambda: [
        service.Planner(id="local", label="Ollama", ok=True),
        service.Planner(id="codex", label="Codex", ok=True, paid=True),
        service.Planner(id="manual", label="Tự nhập", ok=True),
    ])


@pytest.fixture
def home(tmp_path, monkeypatch, jobs_home):
    import vn.paths

    monkeypatch.setattr(vn.paths, "HOME", tmp_path / "vn-home")
    (tmp_path / "vn-home" / "outputs").mkdir(parents=True)
    monkeypatch.setenv("MPT_TEST_VN_OUT", str(tmp_path / "vn-home" / "outputs"))
    monkeypatch.setattr("app.studio.cartoons.runs.requests_dir", lambda: _dir(tmp_path, "requests"))
    stills = _dir(tmp_path, "stills")
    monkeypatch.setattr(service, "_stills_root", lambda: stills)
    monkeypatch.setitem(media.ROOTS, service.STILLS_ROOT, lambda: stills)
    fake = tmp_path / "fake_anime.py"
    fake.write_text(FAKE, "utf8")
    monkeypatch.setattr(service, "_python_argv", lambda request: [sys.executable, str(fake), "--request", str(request)])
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


def _render(seed=74136, key=KEY_A, shots=None):
    body = service.RenderStart(shots=shots or ["cô gái tóc lam cầm gậy phép", "chàng trai tóc đỏ giáp đen",
                                              "nữ kiếm sĩ tóc xanh lục"], seed=seed, size="standard",
                               idempotency_key=key)
    return service.start_render(body)


# --- readiness --------------------------------------------------------------------------

def test_options_name_every_missing_part_in_plain_vietnamese(monkeypatch, tmp_path):
    import vn.anime as engine

    monkeypatch.setattr(engine, "PY", tmp_path / "missing-python")
    monkeypatch.setattr(service, "gpu_check", lambda: Check(key="gpu", label="GPU", ok=False,
                                                           reason="Không thấy GPU NVIDIA."))
    monkeypatch.setattr(service, "ollama_check", lambda: Check(key="ollama", label="Ollama", ok=False,
                                                              reason="Chưa thấy Ollama trên máy này.",
                                                              action="Mở Ollama rồi thử lại."))
    monkeypatch.setattr(service.shutil, "which", lambda name, *a, **k: None)
    out = service.options()
    assert out.can_render is False
    assert out.blocked_reason == "Chưa cài môi trường anime trên máy này."
    failing = [c for c in out.readiness if not c.ok]
    assert {c.key for c in failing} >= {"env", "weights", "ffmpeg", "gpu"}
    assert all(c.reason and c.action for c in failing if c.key != "gpu")
    planners = {p.id: p for p in out.planners}
    assert planners["local"].ok is False and planners["local"].link == "/settings/llm?provider=ollama"
    assert planners["manual"].ok is True and planners["manual"].paid is False
    assert planners["codex"].paid is True


def test_options_ready_when_everything_is_there(ready):
    out = service.options()
    assert out.can_render is True and out.blocked_reason == ""
    assert [s.id for s in out.sizes] == ["standard", "light"] and out.sizes[0].default is True
    assert out.seed_default == spec.SEED_DEFAULT
    assert out.example and "tóc" in out.example


def test_render_refused_with_reason_when_gpu_missing(home, monkeypatch, ready):
    monkeypatch.setattr(service, "render_checks", lambda: [
        Check(key="gpu", label="GPU", ok=False, reason="Không thấy GPU NVIDIA.", action="Chạy trên máy có GPU.")
    ])
    with pytest.raises(StudioError) as err:
        _render()
    assert err.value.status == 424 and err.value.code == "gpu_missing"
    assert err.value.hint == "Chạy trên máy có GPU."
    assert background.find_by_key("anime", KEY_A) is None


# --- validation -------------------------------------------------------------------------

def test_codex_plan_needs_explicit_consent(home, ready):
    body = service.PlanStart(brief="Một cô gái đi qua biển mây.", planner="codex", idempotency_key=KEY_A)
    with pytest.raises(StudioError) as err:
        service.start_plan(body)
    assert err.value.status == 422 and err.value.code == "consent_required"


def test_short_or_empty_shot_is_refused(home, ready):
    with pytest.raises(StudioError) as err:
        service.start_render(service.RenderStart(shots=["ngắn", "chàng trai tóc đỏ giáp đen", "nữ kiếm sĩ tóc xanh"],
                                                 seed=1, idempotency_key=KEY_A))
    assert err.value.status == 422 and err.value.code == "shot_invalid"


def test_size_and_seed_limits_come_from_the_engine_rules(ready):
    assert spec.small_of("light") is True and spec.small_of("standard") is False
    with pytest.raises(ValueError):
        spec.small_of("4k")
    assert spec.shots_ready(["abcdefgh", "abcdefgh", "abcdefgh"])
    assert not spec.shots_ready(["abcdefgh", "   ", "abcdefgh"])
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        service.RenderStart(shots=["a" * 8] * 3, seed=spec.SEED_MAX + 1, idempotency_key=KEY_A)


# --- runs through the real runner -------------------------------------------------------

def test_plan_run_writes_three_shots(home, ready):
    job = service.start_plan(service.PlanStart(brief="Ba người thức tỉnh sức mạnh.", planner="local",
                                               idempotency_key=KEY_A))
    local = _local(job)
    assert job.engine == "anime-plan" and job.stages[0].key == "plan"
    assert _wait(lambda: service.job(local).state == "done")
    result = service.plan_result(local)
    assert result.job.state == "done"
    assert result.shots == ["cô gái tóc lam cầm gậy phép", "chàng trai tóc đỏ giáp đen", "nữ kiếm sĩ tóc xanh lục"]


def test_render_run_reports_stages_stills_and_video(home, ready):
    job = _render()
    local = _local(job)
    assert _wait(lambda: service.job(local).state == "done")
    run = service.run(local)
    assert run.job.state == "done" and run.job.progress == 1.0
    assert run.job.outputs and run.job.outputs[0].name == "Video-20260101-000000-abcdef.mp4"
    assert [s.key for s in run.job.stages] == ["boot", "draw", "motion", "compose"]
    assert all(s.state == "done" for s in run.job.stages)
    assert [s.name for s in run.stills] == ["scene-1.png", "scene-2.png", "scene-3.png"]
    assert run.size == "576 × 320"
    assert run.seed == 74136 and len(run.shots) == 3


def test_same_key_returns_the_same_run_and_starts_once(home, ready):
    first = _render(key=KEY_B)
    second = _render(key=KEY_B)
    assert first.id == second.id
    assert len(list(background.engine_dir("anime").iterdir())) == 1


def test_failed_render_shows_the_engine_reason(home, ready):
    job = _render(seed=2, key="anime-test-fail")
    local = _local(job)
    assert _wait(lambda: service.job(local).state == "failed")
    problem = service.job(local).problem
    assert problem is not None and problem.message == "Thiếu VRAM. Thử bản nhẹ khi GPU rảnh."


def test_cancel_stops_a_running_film(home, ready):
    job = _render(seed=1, key="anime-test-cancel")
    local = _local(job)
    assert _wait(lambda: service.job(local).state == "running")
    cancelled = service.cancel(local)
    assert cancelled.state in ("cancelled", "running", "queued")
    assert _wait(lambda: service.job(local).state == "cancelled", seconds=20)


def test_history_lists_films_newest_first_and_skips_plans(home, ready):
    service.start_plan(service.PlanStart(brief="Một cảnh biển mây.", planner="local", idempotency_key="anime-plan-x1"))
    done = _render(key="anime-test-hist1")
    assert _wait(lambda: service.job(_local(done)).state == "done")
    items = service.history()
    assert len(items) == 1 and items[0].job.id == done.id


# --- engine command, in process ---------------------------------------------------------

def test_request_entry_point_prints_steps_peak_and_done(home, monkeypatch, capsys):
    import vn.anime as engine

    def fake_movie(shots, seed, small, progress):
        progress("Khởi động PyTorch")
        progress("Vẽ nhân vật 1/3")
        target = home / "vn-home" / "outputs" / "Video-20260101-000000-000001.mp4"
        target.write_bytes(b"x")
        return target, [b"\x89PNGone", b"\x89PNGtwo", b"\x89PNGthree"], 987

    monkeypatch.setattr(engine, "movie", fake_movie)
    stills = home / "stills-cli"
    request = home / "render.json"
    request.write_text(json.dumps({"mode": "render", "shots": ["a" * 9] * 3, "seed": 5, "small": True,
                                   "stills": str(stills)}), "utf8")
    assert engine._request_main(str(request)) == 0
    out = capsys.readouterr().out.splitlines()
    assert "STEP Khởi động PyTorch" in out and "PEAK 987" in out
    assert out[-1] == "DONE Video-20260101-000000-000001.mp4"
    assert (stills / "scene-3.png").read_bytes() == b"\x89PNGthree"


def test_request_entry_point_maps_codex_and_gpu_errors(home, monkeypatch, capsys):
    import vn.anime as engine

    def no_codex(text, mode):
        raise ValueError("Codex")

    monkeypatch.setattr(engine, "plan", no_codex)
    request = home / "plan.json"
    request.write_text(json.dumps({"mode": "plan", "text": "x" * 10, "planner": "codex", "out": str(home / "o.json")}),
                       "utf8")
    assert engine._request_main(str(request)) == 1
    assert "FAILED Không nhận được cảnh từ Codex." in capsys.readouterr().out


def test_stage_key_follows_worker_status_text(home):
    declared = service.RENDER_STAGES
    assert service._current_stage(["STEP Khởi động PyTorch"], "running", declared) == "boot"
    assert service._current_stage(["STEP Vẽ nhân vật 2/3"], "running", declared) == "draw"
    assert service._current_stage(["STEP Tạo chuyển động 1/3"], "running", declared) == "motion"
    assert service._current_stage(["STEP Dựng ba cảnh, nội suy"], "running", declared) == "compose"
    assert service._current_stage(["STEP Vẽ nhân vật 2/3"], "done", declared) is None


# --- HTTP ---------------------------------------------------------------------------------

def test_routes_answer_with_typed_json_and_stable_codes(client, home, ready):
    options = client.get("/api/v1/studio/anime/options")
    assert options.status_code == 200 and options.json()["seed_default"] == 74136
    refused = client.post("/api/v1/studio/anime/render", json={
        "shots": ["ngắn", "chàng trai tóc đỏ giáp đen", "nữ kiếm sĩ tóc xanh"], "seed": 1,
        "idempotency_key": KEY_A})
    assert refused.status_code == 422 and refused.json()["data"]["code"] == "shot_invalid"
    started = client.post("/api/v1/studio/anime/render", json={
        "shots": ["cô gái tóc lam cầm gậy phép", "chàng trai tóc đỏ giáp đen", "nữ kiếm sĩ tóc xanh lục"],
        "seed": 74136, "size": "light", "idempotency_key": "anime-http-0001"})
    assert started.status_code == 200 and started.json()["engine"] == "anime"
    local = started.json()["id"].split(":", 1)[1]
    assert _wait(lambda: client.get(f"/api/v1/studio/anime/runs/{local}").json()["job"]["state"] == "done")
    run = client.get(f"/api/v1/studio/anime/runs/{local}").json()
    assert run["size"] == "448 × 256 · nhẹ" and len(run["stills"]) == 3
    assert run["stills"][0]["url"].startswith("/api/v1/studio/media/studio-anime-stills/")
    assert client.get("/api/v1/studio/anime/runs/not-a-run").status_code == 404


def test_planning_is_not_a_project_but_a_film_is(client, home, ready):
    service.start_plan(service.PlanStart(brief="Một cảnh biển mây.", planner="local", idempotency_key="anime-plan-prj1"))
    done = _render(key="anime-test-prj-2")
    assert _wait(lambda: service.job(_local(done)).state == "done")
    ids = [item["id"] for item in client.get("/api/v1/studio/projects").json()["projects"]]
    assert done.id in ids
    assert not any(i.startswith("anime-plan:") for i in ids)


# --- titles and Projects -----------------------------------------------------------------

def test_planner_run_is_not_a_project(ready, home):
    service.start_plan(service.PlanStart(brief="Hai kiếm khách trên cầu", planner="local", idempotency_key="anime-plan-t1"))
    time.sleep(0.5)
    ids = [j.id for j in jobs.all_jobs() if j.engine == "anime-plan"]
    assert ids, "the planner run must exist in the queue"
    project_ids = [j.id for j in projects._video_jobs()]
    assert not any(i.startswith("anime-plan:") for i in project_ids)


def test_film_title_uses_the_brief_first_line(ready, home):
    body = service.RenderStart(shots=["cô gái tóc lam cầm gậy phép", "chàng trai tóc đỏ giáp đen", "nữ kiếm sĩ tóc xanh lục"],
                               seed=74136, size="standard", idempotency_key="anime-title-1", brief="Kiếm khách trên biển mây\nchi tiết")
    job = service.start_render(body)
    assert job.title == "Kiếm khách trên biển mây"


def test_film_without_brief_uses_time(ready, home):
    body = service.RenderStart(shots=["cô gái tóc lam cầm gậy phép", "chàng trai tóc đỏ giáp đen", "nữ kiếm sĩ tóc xanh lục"],
                               seed=74136, size="standard", idempotency_key="anime-title-2")
    job = service.start_render(body)
    assert job.title.startswith("Anime 3 cảnh, ")
