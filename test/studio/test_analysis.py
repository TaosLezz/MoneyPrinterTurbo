"""Sample video analysis: report building, readiness, runs through the real runner, exports.

The fast tests use a child script that writes the same files as ``vn.reference``. One test runs
the real engine entry point on a two-second clip made by FFmpeg (skipped when FFmpeg is missing).
"""

import json
import shutil
import subprocess
import sys
import time

import pytest

from app.studio import media
from app.studio.analysis import report as rep
from app.studio.analysis import service
from app.studio.errors import StudioError

KEY_A = "analysis-test-0001"
REAL_READINESS = service._readiness  # the fixture stubs it; this test needs the real check
NAME = "Video-20260101-000000-abcdef.mp4"
FAKE = r'''
import json, pathlib, sys
req = json.loads(pathlib.Path(sys.argv[-1]).read_text("utf8"))
src = req["source"]
if src.get("name") == "Video-20260101-000000-bad000.mp4":
    print("FAILED Cần MP4 dài 0,5–120 giây, kích thước tối đa 4K.", flush=True)
    sys.exit(1)
print("STEP Đọc khung hình và âm thanh", flush=True)
out = pathlib.Path(req["out"]); out.mkdir(parents=True, exist_ok=True)
print("STEP Ghi báo cáo và ảnh", flush=True)
for i in (1, 2, 3):
    (out / f"shot-{i:02}.jpg").write_bytes(b"\xff\xd8\xff" + bytes([i]) * 8)
(out / "wave.jpg").write_bytes(b"\xff\xd8\xff" + b"w" * 8)
payload = {"label": src.get("label", ""), "narration": ["Mở đầu", "Giữa", "Kết thúc"], "report": {
    "duration": 4.0, "width": 640, "height": 360, "source": "studio",
    "audio": {"present": True, "peak_dbfs": -3.2, "rms_dbfs": -18.4, "pauses": [[1.0, 1.6]], "bpm_est": 120},
    "shots": [
        {"id": 1, "start": 0.0, "end": 1.5, "duration": 1.5, "checks": []},
        {"id": 2, "start": 1.5, "end": 1.6, "duration": 0.1, "checks": ["Cảnh ngắn"]},
        {"id": 3, "start": 1.6, "end": 4.0, "duration": 2.4, "checks": ["Rất tối"]},
    ]}}
tmp = out / "report.json.part"
tmp.write_text(json.dumps(payload, ensure_ascii=False), "utf8")
tmp.replace(out / "report.json")
'''


def _payload_report(shots):
    return {"duration": 4.0, "width": 640, "height": 360, "source": "estimate",
            "audio": {"present": False}, "shots": shots}


@pytest.fixture
def home(tmp_path, monkeypatch, jobs_home):
    import vn.paths

    monkeypatch.setattr(vn.paths, "HOME", tmp_path / "vn-home")
    monkeypatch.setattr(vn.paths, "WORK", tmp_path / "vn-home" / "work")
    outputs = tmp_path / "vn-home" / "outputs"
    outputs.mkdir(parents=True)
    (outputs / NAME).write_bytes(b"\x00\x00\x00\x18ftypmp42" + b"0" * 64)
    (outputs / "Video-20260101-000000-bad000.mp4").write_bytes(b"\x00\x00\x00\x18ftypmp42" + b"0" * 64)
    frames = tmp_path / "frames"
    monkeypatch.setattr(service, "_frames_root", lambda: frames)
    monkeypatch.setitem(media.ROOTS, service.FRAMES_ROOT, lambda: frames)
    monkeypatch.setattr("app.studio.cartoons.runs.requests_dir", lambda: _dir(tmp_path, "requests"))
    fake = tmp_path / "fake_reference.py"
    fake.write_text(FAKE, "utf8")
    monkeypatch.setattr(service, "_python_argv", lambda request: [sys.executable, str(fake), "--request", str(request)])
    monkeypatch.setattr(service, "_readiness", lambda: [service.Check(key="ffmpeg", label="FFmpeg", ok=True, reason="ok")])
    monkeypatch.setattr(service, "_root", lambda: str(tmp_path))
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


# --- report -----------------------------------------------------------------------------

def test_rhythm_counts_cuts_and_medians_from_measured_shots():
    shots = [{"duration": 1.5}, {"duration": 0.1}, {"duration": 2.4}]
    rhythm = rep.rhythm_of(shots, 4.0)
    assert rhythm.shot_count == 3 and rhythm.cuts_per_minute == 30.0
    assert rhythm.median_seconds == 1.5 and rhythm.shortest_seconds == 0.1 and rhythm.longest_seconds == 2.4
    assert rep.rhythm_of([], 0.0).cuts_per_minute == 0.0


def test_findings_point_to_the_second_of_each_check():
    shots = [{"id": 2, "start": 1.5, "checks": ["Cảnh ngắn"]}, {"id": 3, "start": 1.6, "checks": ["Rất tối", "Ít chuyển động"]}]
    found = rep.findings_of(shots)
    assert [(f.shot_id, f.at, f.kind) for f in found] == [(2, 1.5, "short"), (3, 1.6, "dark"), (3, 1.6, "motion")]
    assert found[0].text.startswith("Cảnh 02:")


def test_narration_only_when_the_counts_match_and_the_film_is_verified():
    raw = _payload_report([{"id": 1, "start": 0.0, "end": 2.0, "duration": 2.0, "checks": []},
                           {"id": 2, "start": 2.0, "end": 4.0, "duration": 2.0, "checks": []}])
    with_lines = rep.build({"report": raw, "narration": ["Một", ""]})
    assert with_lines.has_narration is True and with_lines.shots[1].narration is None
    assert with_lines.source_label == "Mốc ước lượng từ hình ảnh"
    without = rep.build({"report": raw, "narration": ["Một"]})
    assert without.has_narration is False and without.shots[0].narration is None


def test_audio_without_sound_is_stated_plainly():
    raw = _payload_report([{"id": 1, "start": 0.0, "end": 4.0, "duration": 4.0, "checks": []}])
    built = rep.build({"report": raw, "narration": []})
    assert built.audio.present is False and built.audio.pauses == []


# --- readiness and options --------------------------------------------------------------

def test_options_list_library_videos_and_say_what_is_missing(home, monkeypatch):
    out = service.options()
    assert sorted(v.name for v in out.local_videos) == sorted([NAME, "Video-20260101-000000-bad000.mp4"])
    assert out.limits.max_mb == 150 and out.limits.max_seconds == 120 and out.limits.max_side_px == 4096
    assert out.can_run is True
    monkeypatch.setattr(service, "_readiness", REAL_READINESS)
    monkeypatch.setattr(service.shutil, "which", lambda name: None)
    blocked = service.options()
    assert blocked.can_run is False
    assert blocked.blocked_reason == "Chưa có FFmpeg trên máy."
    assert blocked.readiness[0].action


# --- runs through the real runner -------------------------------------------------------

def test_local_video_run_gives_report_strips_wave_and_exports(home):
    job = service.start(service.AnalysisStart(kind="local", name=NAME, idempotency_key=KEY_A))
    local = _local(job)
    assert job.stages[0].key == "read"
    assert _wait(lambda: service.job(local).state == "done")
    run = service.run(local)
    assert run.report is not None and run.report.duration == 4.0
    assert run.report.rhythm.shot_count == 3 and run.report.rhythm.cuts_per_minute == 30.0
    assert [f.kind for f in run.report.findings] == ["short", "dark"]
    assert run.report.has_narration is True and run.report.shots[0].narration == "Mở đầu"
    assert [s.image.name for s in run.strips] == ["shot-01.jpg", "shot-02.jpg", "shot-03.jpg"]
    assert run.wave is not None and run.wave.name == "wave.jpg"
    assert run.exports == ["html", "pdf", "json"]
    assert run.source is not None and run.source.name == NAME
    assert "/api/v1/studio/media/" in run.strips[0].image.url


def test_same_key_returns_the_same_analysis(home):
    first = service.start(service.AnalysisStart(kind="local", name=NAME, idempotency_key="analysis-same-01"))
    second = service.start(service.AnalysisStart(kind="local", name=NAME, idempotency_key="analysis-same-01"))
    assert first.id == second.id


def test_a_video_that_is_gone_is_refused(home):
    with pytest.raises(StudioError) as err:
        service.start(service.AnalysisStart(kind="local", name="Video-20260101-000000-zzz999.mp4",
                                            idempotency_key="analysis-gone-01"))
    assert err.value.status == 404


def test_upload_must_be_mp4_and_for_sample_video(home, monkeypatch):
    clip = home / "clip.mov"
    clip.write_bytes(b"x")
    monkeypatch.setattr(service.uploads, "load", lambda uid: {"purpose": "sample_video", "ext": ".mov", "name": "a.mov"})
    monkeypatch.setattr(service.uploads, "file_of", lambda record: clip)
    with pytest.raises(StudioError) as err:
        service.start(service.AnalysisStart(kind="upload", upload_id="u1", idempotency_key="analysis-up-001"))
    assert err.value.code == "format_invalid"
    monkeypatch.setattr(service.uploads, "load", lambda uid: {"purpose": "material", "ext": ".mp4", "name": "a.mp4"})
    with pytest.raises(StudioError) as err:
        service.start(service.AnalysisStart(kind="upload", upload_id="u1", idempotency_key="analysis-up-002"))
    assert err.value.code == "upload_purpose"


def test_engine_refusal_shows_its_reason(home):
    job = service.start(service.AnalysisStart(kind="local", name="Video-20260101-000000-bad000.mp4",
                                              idempotency_key=KEY_A))
    local = _local(job)
    assert _wait(lambda: service.job(local).state == "failed")
    assert service.job(local).problem.message.startswith("Cần MP4 dài")


def test_exports_are_the_same_files_as_the_old_page(home):
    job = service.start(service.AnalysisStart(kind="local", name=NAME, idempotency_key=KEY_A))
    local = _local(job)
    assert _wait(lambda: service.job(local).state == "done")
    body, name, mime = service.export(local, "json")
    assert name == "nhip-dung.json" and json.loads(body)["duration"] == 4.0
    html, name, mime = service.export(local, "html")
    assert name == "phan-tich.html" and mime.startswith("text/html") and b"<!doctype html>" in html
    try:
        pdf, name, mime = service.export(local, "pdf")
    except StudioError as exc:
        assert exc.code == "pdf_unavailable"
    else:
        assert pdf.startswith(b"%PDF") and mime == "application/pdf"


def test_history_lists_analyses_newest_first(home):
    first = service.start(service.AnalysisStart(kind="local", name=NAME, idempotency_key="analysis-hist-01"))
    assert _wait(lambda: service.job(_local(first)).state == "done")
    items = service.history()
    assert [item.job.id for item in items] == [first.id]


# --- the real engine entry point on a tiny clip -----------------------------------------

@pytest.mark.skipif(shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None, reason="needs FFmpeg")
def test_engine_entry_point_reads_a_tiny_real_clip(tmp_path, monkeypatch):
    from vn import reference as ref

    clip = tmp_path / "clip.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=160x120:rate=6:duration=2",
                    "-f", "lavfi", "-i", "sine=frequency=440:duration=2", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-shortest", str(clip)], check=True, timeout=120)
    out = tmp_path / "out"
    request = tmp_path / "request.json"
    request.write_text(json.dumps({"mode": "analyze", "out": str(out), "rid": "t",
                                   "source": {"kind": "upload", "path": str(clip), "label": "clip.mp4"}}), "utf8")
    assert ref._request_main(str(request)) == 0
    payload = json.loads((out / "report.json").read_text("utf8"))
    assert 1.5 <= payload["report"]["duration"] <= 2.5
    assert payload["report"]["audio"]["present"] is True
    assert (out / "shot-01.jpg").read_bytes()[:3] == b"\xff\xd8\xff"
    built = rep.build(payload)
    assert built.rhythm.shot_count >= 1


def test_routes_return_the_report_and_refuse_unknown_exports(client, home):
    options = client.get("/api/v1/studio/analysis/options")
    assert options.status_code == 200 and options.json()["limits"]["max_mb"] == 150
    started = client.post("/api/v1/studio/analysis/runs", json={"kind": "local", "name": NAME,
                                                                 "idempotency_key": "analysis-http-01"})
    assert started.status_code == 200 and started.json()["engine"] == "sample-analysis"
    local = started.json()["id"].split(":", 1)[1]
    assert _wait(lambda: client.get(f"/api/v1/studio/analysis/runs/{local}").json()["job"]["state"] == "done")
    run = client.get(f"/api/v1/studio/analysis/runs/{local}").json()
    assert run["report"]["rhythm"]["shot_count"] == 3 and run["exports"] == ["html", "pdf", "json"]
    exported = client.get(f"/api/v1/studio/analysis/runs/{local}/export/json")
    assert exported.status_code == 200 and exported.headers["content-disposition"].endswith('"nhip-dung.json"')
    assert client.get(f"/api/v1/studio/analysis/runs/{local}/export/exe").status_code == 422


def test_analysis_is_not_a_project(client, home):
    job = service.start(service.AnalysisStart(kind="local", name=NAME, idempotency_key="analysis-prj-01"))
    assert _wait(lambda: service.job(_local(job)).state == "done")
    ids = [item["id"] for item in client.get("/api/v1/studio/projects").json()["projects"]]
    assert job.id not in ids and not any(i.startswith("sample-analysis:") for i in ids)
