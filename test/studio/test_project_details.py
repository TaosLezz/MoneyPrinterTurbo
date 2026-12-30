"""Project detail: what each engine wrote, unknown left as null, and the title sidecar.

Fake engine folders under tmp_path only. Nothing here starts an engine or renders.
"""

import hashlib
import json
import time

import pytest

from app.studio import media
from app.studio import projects as svc
from app.studio.project_details import parse_srt


def _write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(data, (dict, list)):
        path.write_text(json.dumps(data, ensure_ascii=False), "utf-8")
    elif isinstance(data, str):
        path.write_text(data, "utf-8")
    else:
        path.write_bytes(data)


@pytest.fixture
def sidecar(tmp_path, monkeypatch):
    """Title sidecars go to tmp_path, never to the real app data folder."""
    folder = tmp_path / "app-data" / "project-meta"
    monkeypatch.setattr(svc, "_meta_dir", lambda: folder)
    return folder


@pytest.fixture
def creative_video(studio_home):
    """A finished Creative Engine film, as the engine leaves it."""
    folder = studio_home / "videos" / "drained-ocean"
    _write(folder / "job.log", b"done\n")
    _write(folder / "drained-ocean.mp4", b"\x00" * 1234)
    _write(folder / "drained-ocean-50.mp4", b"\x00" * 99)
    _write(folder / "storyboard.json", {
        "voice": "",
        "facts": [
            {"id": "relief", "sources": [{"name": "NOAA ETOPO 2022", "licence": "public domain",
                                          "url": "https://example.org/etopo"}]},
            {"id": "x", "sources": ["NASA Blue Marble"]},
        ],
        "shots": [
            {"id": "hook", "start": 0.0, "duration": 3.4, "narration": "Nếu rút cạn đại dương."},
            {"id": "sunda", "start": 3.4, "duration": 5.4, "narration": "Đáy biển hiện ra."},
            {"id": "ball", "start": 8.8, "duration": 2.0},
        ],
    })
    _write(folder / "output.json", {
        "video": "storage/creative/videos/drained-ocean/drained-ocean.mp4",
        "credits": ["Địa hình: NOAA NCEI ETOPO 2022"], "warnings": ["Âm thanh hơi to"],
    })
    _write(folder / "sound" / "sound.json", {"warnings": []})
    _write(folder / "review" / "report.json", {"findings": [], "scores": None})
    return folder


def test_creative_detail_has_scenes_script_sources_findings_versions(client, creative_video, sidecar):
    body = client.get("/api/v1/studio/projects/creative:drained-ocean").json()
    scenes = body["scenes"]
    assert [s["name"] for s in scenes] == ["hook", "sunda", "ball"]
    assert scenes[0]["start"] == 0.0 and scenes[0]["end"] == pytest.approx(3.4)
    assert scenes[2]["text"] is None and scenes[2]["end"] == pytest.approx(10.8)
    assert body["script"] == "Nếu rút cạn đại dương.\nĐáy biển hiện ra."
    assert body["voices"] is None  # the storyboard names no voice: unknown, left out
    names = [s["name"] for s in body["sources"]]
    assert names == ["NOAA ETOPO 2022", "NASA Blue Marble", "Địa hình: NOAA NCEI ETOPO 2022"]
    assert body["sources"][0]["licence"] == "public domain"
    assert body["sources"][1]["licence"] is None and body["sources"][1]["url"] is None
    findings = {f["text"]: f["level"] for f in body["findings"]}
    assert findings["Âm thanh hơi to"] == "warning"
    assert findings["Chưa có chấm điểm chất lượng bằng mắt."] == "info"
    versions = {v["name"]: v for v in body["versions"]}
    assert versions["drained-ocean.mp4"]["final"] is True
    assert versions["drained-ocean-50.mp4"]["final"] is False
    assert versions["drained-ocean.mp4"]["size"] == 1234
    files = {f["name"]: f["size"] for f in body["engine_files"]}
    assert files["drained-ocean.mp4"] == 1234
    assert files["sound/sound.json"] is not None
    assert all(not f["name"].startswith("/") for f in body["engine_files"])


def test_detail_never_shows_a_path_on_this_machine(client, creative_video, sidecar, studio_home):
    text = client.get("/api/v1/studio/projects/creative:drained-ocean").text
    assert str(studio_home) not in text


def test_broken_storyboard_leaves_that_part_unknown(client, creative_video, sidecar):
    (creative_video / "storyboard.json").write_bytes(b"{ not json")
    body = client.get("/api/v1/studio/projects/creative:drained-ocean").json()
    assert body["scenes"] is None and body["script"] is None
    assert body["project"]["id"] == "creative:drained-ocean"


def test_tool_engine_detail_is_files_only(client, jobs_home, sidecar, monkeypatch):
    from app.studio.engines.background import register_background

    register_background("tool-demo", "Công cụ", makes_video=False)
    register_background("demo", "Thử", makes_video=True)
    folder = jobs_home / "demo" / "20261230-000001-aaaaaaaa"
    _write(folder / "job.json", {"engine": "demo", "title": "Thử", "argv": ["x"], "state": "done",
                                 "finished_at": time.time(), "created_at": time.time()})
    _write(folder / "job.log", b"ok\n")
    body = client.get("/api/v1/studio/projects/demo:20261230-000001-aaaaaaaa").json()
    assert body["scenes"] is None and body["script"] is None and body["sources"] is None
    assert body["findings"] is None and body["versions"] is None
    names = {f["name"] for f in body["engine_files"]}
    assert {"job.json", "job.log"} <= names


def test_vietnamese_detail_from_library_and_qc_files(client, sidecar, tmp_path, monkeypatch):
    from app.studio.engines import vietnamese as vn

    jobs = tmp_path / "web_jobs"
    outputs = tmp_path / "outputs"
    ident = "20261230-101010-abcdef"
    _write(jobs / f"{ident}.log", b"done\n")
    _write(jobs / f"{ident}.done.json", {"ok": True})
    _write(outputs / f"Video-{ident}.mp4", b"\x00" * 50)
    _write(jobs / f"{ident}.library.json", {"story": {"title": "t", "scenes": [
        {"narration": "Câu một."}, {"narration": "Câu hai."}]}})
    _write(jobs / f"{ident}.qc.json", [
        {"expected": "Câu một.", "review": False, "acoustic": []},
        {"expected": "Câu hai.", "review": True, "acoustic": ["Có thể bị cắt cuối câu"]},
    ])
    monkeypatch.setattr(vn, "_jobs_dir", lambda: jobs)
    monkeypatch.setattr(vn, "_output_for", lambda ident_: outputs / f"Video-{ident_}.mp4")
    monkeypatch.setattr(svc.svc, "video_engines", lambda: {"vietnamese"})
    body = client.get(f"/api/v1/studio/projects/vietnamese:{ident}").json()
    assert body["script"] == "Câu một.\nCâu hai."
    assert [s["text"] for s in body["scenes"]] == ["Câu một.", "Câu hai."]
    assert all(s["start"] is None for s in body["scenes"])  # no timing written: unknown
    texts = [f["text"] for f in body["findings"]]
    assert texts == ["Cần nghe lại câu 2.", "Câu 2: Có thể bị cắt cuối câu"]
    assert body["versions"][0]["final"] is True and body["versions"][0]["size"] == 50
    assert body["sources"] is None and body["voices"] is None


def test_classic_detail_reads_script_voice_source_and_subtitles(client, sidecar, tmp_path, monkeypatch):
    from app.studio.engines import classic

    task_root = tmp_path / "tasks"
    task_id = "abcdef12-3456-7890-abcd-ef1234567890"
    folder = task_root / task_id
    _write(folder / "script.json", {"script": "Đoạn một.\n\nĐoạn hai.", "search_terms": ["biển"],
                                    "params": {"voice_name": "vi-VN-HoaiMyNeural", "video_source": "pexels"}})
    _write(folder / "subtitle.srt", "1\n00:00:00,000 --> 00:00:02,500\nĐoạn một.\n\n"
                                    "2\n00:00:02,500 --> 00:00:05,000\nĐoạn hai.\n")
    _write(folder / "final-1.mp4", b"\x00" * 10)
    _write(folder / "combined-1.mp4", b"\x00" * 20)
    _write(folder / "audio.mp3", b"\x00" * 5)
    task = {"task_id": task_id, "state": 1, "title": "Biển", "combined_videos": [str(folder / "combined-1.mp4")],
            "videos": [str(folder / "final-1.mp4")]}
    monkeypatch.setattr(classic, "_task_dir", lambda: task_root)
    monkeypatch.setitem(media.ROOTS, "classic-tasks", lambda: task_root)
    from app.services import state as sm

    monkeypatch.setattr(sm.state, "get_task", lambda tid: task if tid == task_id else None)
    monkeypatch.setattr(svc.svc, "video_engines", lambda: {"classic"})
    body = client.get(f"/api/v1/studio/projects/classic:{task_id}").json()
    assert body["script"] == "Đoạn một.\n\nĐoạn hai."
    assert body["voices"] == [{"name": "vi-VN-HoaiMyNeural"}]
    assert body["sources"] == [{"name": "pexels", "licence": None, "url": None}]
    assert body["scenes"][1]["start"] == pytest.approx(2.5) and body["scenes"][1]["end"] == pytest.approx(5.0)
    finals = {v["name"]: v["final"] for v in body["versions"]}
    # "combined" is the picture track before voice and subtitles
    assert finals == {"final-1.mp4": True, "combined-1.mp4": False}
    assert [f["name"] for f in body["project"]["outputs"]] == ["final-1.mp4"]
    assert [f["name"] for f in body["files"]] == ["final-1.mp4", "audio.mp3", "subtitle.srt", "combined-1.mp4"]
    assert client.get(body["files"][2]["url"]).text.startswith("1\n00:00:00,000")


def test_srt_parser_ignores_broken_cues():
    cues = parse_srt("1\n00:00:01,000 --> 00:00:02,000\nMột\n\nxx\nbroken\n\n"
                     "3\n00:00:02,000 --> nope\nHai\n")
    assert [c.text for c in cues] == ["Một", "Hai"]
    assert cues[1].end is None


def test_rename_stores_title_and_leaves_engine_files_alone(client, creative_video, sidecar):
    before = sorted((p.name, p.read_bytes()) for p in creative_video.rglob("*") if p.is_file())
    response = client.patch("/api/v1/studio/projects/creative:drained-ocean", json={"title": "  Đáy   biển "})
    assert response.status_code == 200
    assert response.json()["project"]["title"] == "Đáy biển"
    after = sorted((p.name, p.read_bytes()) for p in creative_video.rglob("*") if p.is_file())
    assert before == after
    listed = client.get("/api/v1/studio/projects?search=Đáy").json()
    assert [p["id"] for p in listed["projects"]] == ["creative:drained-ocean"]
    stored = list(sidecar.glob("*.json"))
    assert len(stored) == 1
    assert json.loads(stored[0].read_text("utf-8")) == {"id": "creative:drained-ocean", "title": "Đáy biển"}
    assert stored[0].name == hashlib.sha256(b"creative:drained-ocean").hexdigest()[:40] + ".json"


def test_rename_rejects_empty_and_control_characters(client, creative_video, sidecar):
    blank = client.patch("/api/v1/studio/projects/creative:drained-ocean", json={"title": "   "})
    assert blank.status_code == 422 and blank.json()["data"]["code"] == "bad_title"
    control = client.patch("/api/v1/studio/projects/creative:drained-ocean", json={"title": "a\x07b"})
    assert control.json()["project"]["title"] == "a b"  # control characters become spaces, not an error
    too_long = client.patch("/api/v1/studio/projects/creative:drained-ocean", json={"title": "x" * 121})
    assert too_long.status_code == 422  # the request model refuses it before the service


def test_rename_unknown_project_is_404(client, creative_video, sidecar):
    response = client.patch("/api/v1/studio/projects/creative:nope", json={"title": "Tên"})
    assert response.status_code == 404
    assert not sidecar.exists() or not list(sidecar.glob("*.json"))


def test_delete_removes_the_sidecar(client, creative_video, sidecar, studio_home):
    client.patch("/api/v1/studio/projects/creative:drained-ocean", json={"title": "Tạm"})
    assert len(list(sidecar.glob("*.json"))) == 1
    response = client.delete("/api/v1/studio/projects/creative:drained-ocean?confirm=creative:drained-ocean")
    assert response.status_code == 204
    assert not list(sidecar.glob("*.json"))
