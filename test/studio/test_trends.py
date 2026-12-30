"""Voice Trend Agent: states, rights, GPU gate, double click, job steps and failures. Offline, with fakes."""

import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.controllers import studio
from app.studio import background
from app.studio.cartoons.readiness import Check
from app.studio.errors import StudioError
from app.studio.trends import jobs, service
from vn import trends as engine

KEY = "AbCdEfGhIjK"
OTHER = "ZyXwVuTsRqP"


@pytest.fixture
def env(tmp_path, monkeypatch):
    base = tmp_path / "trends"
    base.mkdir()
    import vn.paths
    monkeypatch.setattr(vn.paths, "WORK", tmp_path)  # media roots read WORK/trends, as in production
    monkeypatch.setattr(engine, "BASE", base)
    monkeypatch.setattr(engine, "INDEX", base / "index.json")
    monkeypatch.setenv("MPT_STUDIO_DATA", str(tmp_path / "data"))
    monkeypatch.setenv("MPT_STUDIO_JOBS", str(tmp_path / "jobs"))
    monkeypatch.delenv("MPT_STUDIO_TOKEN", raising=False)
    monkeypatch.setattr(service, "gpu_check", lambda: Check(key="gpu", label="GPU", ok=True, reason="có GPU"))
    index = {"updated": 1767000000.0, "videos": [
        {"id": KEY, "title": "Review phim hành động", "channel": "Kênh A", "upload_date": "20261201",
         "view_count": 2000000, "duration": 900},
        {"id": OTHER, "title": "Tóm tắt phim tình cảm", "channel": "Kênh B", "upload_date": "20261205",
         "view_count": 1500000, "duration": 1200},
    ]}
    (base / "index.json").write_text(json.dumps(index, ensure_ascii=False), "utf8")
    return base


@pytest.fixture
def client(env):
    app = FastAPI()
    app.add_exception_handler(StudioError, studio.error_response)
    app.include_router(studio.build())
    return TestClient(app, base_url="http://127.0.0.1")


def _fake_start(monkeypatch, state="running"):
    """Record each started job, and report it as active so a second click finds it."""
    calls = []

    def start(engine_name, title, argv, **kwargs):
        calls.append(kwargs)
        folder = background.engine_dir(engine_name) / f"20260101-00000{len(calls)}-abcdef1{len(calls)}"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "job.json").write_text(json.dumps({"facts": kwargs["facts"], "state": state,
                                                     "started_at": 1, "created_at": 0}))
        return folder

    monkeypatch.setattr(background, "start", start)
    monkeypatch.setattr(background, "derive_state", lambda folder, record=None: state)
    return calls


# --- list, states, settings ------------------------------------------------------------------

def test_states_follow_the_files_the_engine_writes(client, env):
    assert client.get("/api/v1/studio/trends/videos").json()["items"][0]["state"] == "discovered"
    (env / KEY).mkdir()
    (env / KEY / "isolated.wav").write_bytes(b"x")
    rows = {r["id"]: r for r in client.get("/api/v1/studio/trends/videos").json()["items"]}
    assert rows[KEY]["state"] == "separated" and rows[KEY]["state_label"] == "Đã tách mẫu"
    assert rows[OTHER]["state"] == "discovered"
    (env / KEY / "result.json").write_text(json.dumps({"takes": []}), "utf8")
    (env / KEY / "approved.json").write_text(json.dumps({"voice": "f5:abc", "genre": "Hài"}), "utf8")
    rows = {r["id"]: r for r in client.get("/api/v1/studio/trends/videos").json()["items"]}
    assert rows[KEY]["state"] == "saved" and rows[KEY]["state_label"] == "Đã lưu cho thể loại"


def test_list_is_empty_without_scan_and_dates_are_iso(client, env):
    (env / "index.json").unlink()
    page = client.get("/api/v1/studio/trends/videos").json()
    assert page["items"] == [] and page["total"] == 0 and page["updated_at"] is None
    (env / "index.json").write_text(json.dumps({"updated": 1767000000.0, "videos": [
        {"id": KEY, "title": "Review", "channel": "A", "upload_date": "20261201", "view_count": 5}]}), "utf8")
    row = client.get("/api/v1/studio/trends/videos").json()["items"][0]
    assert row["upload_date"] == "2026-12-01" and row["category"] == "Tổng hợp"


def test_weekly_toggle_writes_and_removes_the_paused_flag(client, env):
    assert client.get("/api/v1/studio/trends/settings").json() == {"weekly": True}
    assert client.put("/api/v1/studio/trends/settings", json={"weekly": False}).json() == {"weekly": False}
    assert (env / "paused").exists()
    assert client.put("/api/v1/studio/trends/settings", json={"weekly": True}).json() == {"weekly": True}
    assert not (env / "paused").exists()


def test_bad_video_id_is_refused_and_unknown_is_not_found(client):
    assert client.get("/api/v1/studio/trends/videos/../../etc").status_code in (404, 422)
    assert client.get("/api/v1/studio/trends/videos/short").status_code == 422
    assert client.get("/api/v1/studio/trends/videos/" + "Q" * 11).status_code == 404


# --- rights, GPU gate, duplicate clicks ------------------------------------------------------

def test_separate_without_rights_is_refused_and_starts_nothing(client, monkeypatch):
    calls = _fake_start(monkeypatch)
    out = client.post(f"/api/v1/studio/trends/videos/{KEY}/separate", json={"rights": False})
    assert out.status_code == 403 and out.json()["data"]["code"] == "rights_required"
    assert calls == []


def test_gpu_steps_answer_424_with_a_plain_reason_without_gpu(client, monkeypatch):
    monkeypatch.setattr(service, "gpu_check", lambda: Check(key="gpu", label="GPU", ok=False,
                                                            reason="Không thấy GPU NVIDIA.", action="Chạy trên máy có GPU."))
    calls = _fake_start(monkeypatch)
    out = client.post(f"/api/v1/studio/trends/videos/{KEY}/separate", json={"rights": True})
    assert out.status_code == 424 and calls == []
    body = json.dumps(out.json(), ensure_ascii=False)
    assert "Không thấy GPU NVIDIA." in body


def test_double_click_returns_the_running_job_not_a_second_one(client, monkeypatch):
    calls = _fake_start(monkeypatch)
    first = client.post(f"/api/v1/studio/trends/videos/{KEY}/separate", json={"rights": True}).json()
    second = client.post(f"/api/v1/studio/trends/videos/{KEY}/separate", json={"rights": True}).json()
    assert first["job_id"] == second["job_id"] and len(calls) == 1
    assert calls[0]["exclusive"] == "gpu" and calls[0]["facts"] == {"kind": "separate", "key": KEY}


def test_evaluate_needs_separation_and_valid_non_overlapping_offsets(client, monkeypatch, env):
    _fake_start(monkeypatch)
    url = f"/api/v1/studio/trends/videos/{KEY}/evaluate"
    body = {"rights": True, "start": 0, "duration": 5, "other": 6, "length": 5}
    assert client.post(url, json=body).status_code == 409
    (env / KEY).mkdir()
    (env / KEY / "isolated.wav").write_bytes(b"x")
    assert client.post(url, json=dict(body, other=2)).status_code == 422
    assert client.post(url, json=dict(body, duration=2)).status_code == 422
    assert client.post(url, json=dict(body, rights=False)).status_code in (403, 422)
    ok = client.post(url, json=body).json()
    assert ok["kind"] == "evaluate" and ok["state"] == "running"


def test_enroll_needs_a_test_result_and_a_listed_genre(client, monkeypatch, env):
    _fake_start(monkeypatch)
    url = f"/api/v1/studio/trends/videos/{KEY}/enroll"
    assert client.post(url, json={"rights": True, "genre": "Hài"}).status_code == 409
    (env / KEY).mkdir()
    (env / KEY / "result.json").write_text(json.dumps({"takes": []}), "utf8")
    assert client.post(url, json={"rights": True, "genre": "Không có"}).status_code == 422
    assert client.post(url, json={"rights": False, "genre": "Hài"}).status_code == 403
    assert client.post(url, json={"rights": True, "genre": "Hài"}).json()["kind"] == "enroll"


# --- use -----------------------------------------------------------------------------------

def test_use_needs_a_saved_voice_and_returns_only_the_voice(client, env):
    assert client.post(f"/api/v1/studio/trends/videos/{KEY}/use").status_code == 409
    (env / KEY).mkdir()
    (env / KEY / "approved.json").write_text(json.dumps({"voice": "f5:abc123", "genre": "Hài",
                                                         "similarity": 0.61, "updated": 1767000000}), "utf8")
    out = client.post(f"/api/v1/studio/trends/videos/{KEY}/use").json()
    assert out["voice"]["voice_id"] == "f5:abc123" and out["voice"]["genre"] == "Hài"


# --- detail ----------------------------------------------------------------------------------

def test_detail_reads_takes_transcripts_and_offsets_from_the_engine_files(client, env):
    (env / KEY).mkdir()
    for name in ("original.wav", "isolated.wav", "take-0.wav"):
        (env / KEY / name).write_bytes(b"RIFF")
    (env / KEY / "result.json").write_text(json.dumps({
        "text": "xin chào", "prompt": "mẫu", "original_asr": "nghe được",
        "original": {"hz": 180.0, "rate": 2.5, "seconds": 5.0, "pauses": 2, "db": -20.0, "pitch_change": 3.0},
        "reference_similarity": 0.7,
        "takes": [{"file": "take-0.wav", "similarity": 0.55, "errors": 0, "heard": "xin chào",
                   "metrics": {"hz": 170.0, "rate": 2.4, "seconds": 5.1, "pauses": 2, "db": -19.0,
                               "pitch_change": 2.0}}]}), "utf8")
    (env / KEY / "input.json").write_text(json.dumps({"offsets": [1, 6, 7, 4]}), "utf8")
    d = client.get(f"/api/v1/studio/trends/videos/{KEY}").json()
    assert d["original_asr"] == "nghe được" and d["takes"][0]["heard"] == "xin chào"
    assert d["offsets"] == {"start": 1, "duration": 6, "other": 7, "length": 4}
    assert d["takes"][0]["media"] is not None and d["original"] is not None
    assert d["video"]["state"] == "evaluated"


# --- job steps: success, engine failure, crash -----------------------------------------------

def test_scan_step_writes_stage_then_clears_it(env, monkeypatch):
    seen = []

    def refresh(force=False):
        seen.append(force)
        assert (env / "scan.stage.json").exists()

    monkeypatch.setattr(engine, "refresh", refresh)
    jobs.scan()
    assert seen == [True] and not (env / "scan.stage.json").exists()


def test_scan_failure_keeps_old_result_and_says_so(env, monkeypatch):
    def refresh(force=False):
        raise RuntimeError("network down /secret/path")

    monkeypatch.setattr(engine, "refresh", refresh)
    with pytest.raises(RuntimeError):
        jobs.scan()
    outcome = json.loads((env / "scan.outcome.json").read_text("utf8"))
    assert outcome["message"] == "Không cập nhật được. Giữ kết quả lần quét trước."
    assert "secret" not in outcome["message"]


def test_separate_step_reports_each_stage_and_engine_message_on_failure(env, monkeypatch):
    stages = []

    def excerpt(key, raw):
        stages.append(json.loads((env / key / "stage.json").read_text("utf8"))["label"])
        raw.write_bytes(b"x")

    def invoke(src, dst):
        stages.append(json.loads((env / KEY / "stage.json").read_text("utf8"))["label"])
        raise ValueError("Không phân tích được mẫu. Kiểm tra model, GPU và khoảng lời nói.")

    monkeypatch.setattr(engine, "excerpt", excerpt)
    monkeypatch.setattr(engine, "invoke", invoke)
    with pytest.raises(ValueError):
        jobs.separate({"key": KEY})
    assert stages == ["Tải 40 giây đầu", "Tách giọng trên GPU"]
    outcome = json.loads((env / KEY / "outcome.json").read_text("utf8"))
    assert outcome["message"].startswith("Không phân tích được mẫu")
    assert not (env / KEY / "excerpt.wav").exists()


def test_separate_success_leaves_isolated_audio(env, monkeypatch):
    monkeypatch.setattr(engine, "excerpt", lambda key, raw: raw.write_bytes(b"x"))
    monkeypatch.setattr(engine, "invoke", lambda src, dst: dst.write_bytes(b"RIFF"))
    jobs.separate({"key": KEY})
    assert (env / KEY / "isolated.wav").exists() and not (env / KEY / "outcome.json").exists()


def test_evaluate_step_crash_is_a_plain_message(env, monkeypatch):
    def evaluate(*args):
        raise RuntimeError("CUDA out of memory at /private/x")

    monkeypatch.setattr(engine, "evaluate", evaluate)
    with pytest.raises(RuntimeError):
        jobs.evaluate({"key": KEY, "start": 0, "duration": 5, "other": 6, "length": 5, "prompt": "", "text": ""})
    outcome = json.loads((env / KEY / "outcome.json").read_text("utf8"))
    assert outcome["message"] == "Không xử lý được đoạn này. Kiểm tra lại thời gian và GPU."


def test_enroll_rejects_a_weak_take_with_the_engine_reason(env, monkeypatch):
    def enroll(key, genre):
        raise ValueError("Chưa có lượt đạt cả lời và âm sắc.")

    monkeypatch.setattr(engine, "enroll", enroll)
    with pytest.raises(ValueError):
        jobs.enroll({"key": KEY, "genre": "Hài"})
    assert json.loads((env / KEY / "outcome.json").read_text("utf8"))["message"] == \
        "Chưa có lượt đạt cả lời và âm sắc."


def test_job_status_reports_stage_while_running_and_interruption_after_a_crash(client, monkeypatch, env):
    calls = _fake_start(monkeypatch, state="running")
    job = client.post(f"/api/v1/studio/trends/videos/{KEY}/separate", json={"rights": True}).json()
    (env / KEY).mkdir(exist_ok=True)
    (env / KEY / "stage.json").write_text(json.dumps({"label": "Tách giọng trên GPU"}), "utf8")
    status = client.get(f"/api/v1/studio/trends/jobs/{job['job_id']}").json()
    assert status["state"] == "running" and status["stage"] == "Tách giọng trên GPU"
    monkeypatch.setattr(background, "derive_state", lambda folder, record=None: "interrupted")
    (env / KEY / "stage.json").unlink()
    status = client.get(f"/api/v1/studio/trends/jobs/{job['job_id']}").json()
    assert status["state"] == "interrupted" and status["message"] == "Lượt xử lý bị gián đoạn. Thử lại."
    assert client.get("/api/v1/studio/trends/jobs/voice-trend:../x").status_code == 404
    assert len(calls) == 1


def test_scan_job_is_started_once_per_click_and_uses_no_gpu(client, monkeypatch):
    calls = _fake_start(monkeypatch)
    a = client.post("/api/v1/studio/trends/scan").json()
    b = client.post("/api/v1/studio/trends/scan").json()
    assert a["job_id"] == b["job_id"] and len(calls) == 1 and calls[0]["exclusive"] is None


def test_weekly_flag_is_the_file_the_timer_reads(env):
    # vn.trends.start() skips a round while (BASE/"paused") exists; the toggle must write that exact file.
    service.set_weekly(False)
    assert (engine.BASE / "paused").exists() and not service.weekly_enabled()
    service.set_weekly(True)
    assert not (engine.BASE / "paused").exists() and service.weekly_enabled()


def test_second_process_cannot_scan_while_the_scan_lock_is_held(env, monkeypatch):
    from filelock import FileLock, Timeout

    holder = FileLock(str(engine.BASE / "scan.lock"))
    holder.acquire(timeout=0)  # another process (the old UI or the timer) is scanning
    try:
        with pytest.raises(Timeout):
            engine.refresh(True)  # engine.refresh takes the same lock with timeout=0
        with pytest.raises(Timeout):
            jobs.scan()
        outcome = json.loads((env / "scan.outcome.json").read_text("utf8"))
        assert outcome["message"] == "Không cập nhật được. Giữ kết quả lần quét trước."
    finally:
        holder.release()


def test_readiness_says_why_the_gpu_steps_are_off(client, monkeypatch):
    monkeypatch.setattr(service, "gpu_check", lambda: Check(key="gpu", label="GPU", ok=False,
                                                            reason="Không thấy GPU NVIDIA.", action="Chạy trên máy có GPU."))
    out = client.get("/api/v1/studio/trends/readiness").json()
    assert out == {"ok": False, "reason": "Không thấy GPU NVIDIA.", "action": "Chạy trên máy có GPU."}
    monkeypatch.setattr(service, "gpu_check", lambda: Check(key="gpu", label="GPU", ok=True, reason="có GPU"))
    assert client.get("/api/v1/studio/trends/readiness").json() == {"ok": True, "reason": "", "action": ""}


def test_reveal_uses_only_the_local_result_folder(env, monkeypatch):
    calls = []
    monkeypatch.setattr(service.subprocess, "Popen", lambda args, **kwargs: calls.append(args))
    monkeypatch.setattr(service, "local_desktop", lambda: False)
    with pytest.raises(StudioError):
        service.reveal(KEY)
    monkeypatch.setattr(service, "local_desktop", lambda: True)
    with pytest.raises(StudioError):
        service.reveal("../outside")
    with pytest.raises(StudioError):
        service.reveal(KEY)
    folder = env / KEY
    folder.mkdir()
    (folder / "result.json").write_text("{}", "utf8")
    service.reveal(KEY)
    assert [args[-1] for args in calls] == [str(folder.resolve())]


def test_reveal_route_blocks_remote_clients(client, monkeypatch):
    monkeypatch.setattr(service, "reveal", lambda key: pytest.fail("remote folder request"))
    response = client.post(f"/api/v1/studio/trends/videos/{KEY}/reveal")
    assert response.status_code == 403


def test_reveal_rejects_redirected_folder(env, monkeypatch):
    monkeypatch.setattr(service, "local_desktop", lambda: True)
    monkeypatch.setattr(service.subprocess, "Popen", lambda *a, **kw: pytest.fail("redirected folder"))
    folder = env / KEY
    folder.mkdir()
    (folder / "result.json").write_text("{}", "utf8")
    resolve = type(folder).resolve
    monkeypatch.setattr(type(folder), "resolve", lambda path: env.parent if path == folder else resolve(path))
    with pytest.raises(StudioError):
        service.reveal(KEY)
