"""vn.sitcom: the old topic-only path is unchanged; the request path (edited dialogue, fixed voices,
story only) is covered with fakes. No Ollama, no GPU, no render."""

import json
import subprocess
import sys

import pytest

from vn import sitcom

ROWS = [[str(k), f"Câu thoại số {i} của phim?"] for i, k in enumerate(sitcom.ROLES)]


@pytest.fixture
def engine(tmp_path, monkeypatch):
    """Redirect WORK/HOME into tmp_path and record what the speech and scene steps receive."""
    work = tmp_path / "work"
    home = tmp_path / "home"
    (home / "outputs").mkdir(parents=True)
    monkeypatch.setattr(sitcom, "WORK", work)
    monkeypatch.setattr(sitcom, "HOME", home)
    calls = {"script": 0, "subprocess": []}

    def fake_script(topic):
        calls["script"] += 1
        return [list(r) for r in ROWS]

    def fake_run(cmd, **kwargs):
        calls["subprocess"].append(cmd)
        if "speech" in cmd:
            folder = cmd[-1]
            # the real speech step writes cast.json; mimic it so the render step can finish
            (sitcom.Path(folder) / "cast.json").write_text(json.dumps([{"voice": "v3:Thanh Bình"}]))
        else:
            (sitcom.Path(kwargs["cwd"]) / "movie.mp4").write_bytes(b"mp4")
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(sitcom, "script", fake_script)
    monkeypatch.setattr(sitcom.subprocess, "run", fake_run)
    return calls


def test_topic_only_path_writes_the_same_story_file(engine, capsys):
    sitcom.generate("Tại sao tiền mất giá?")
    assert engine["script"] == 1
    printed = capsys.readouterr().out
    assert "STEP Viết lời thoại với Ollama" in printed
    assert printed.rstrip().splitlines()[-1].startswith("DONE Sitcom-")


def test_default_story_bytes_are_topic_and_rows_only(engine, monkeypatch, tmp_path):
    written = {}
    real_write = sitcom.Path.write_text

    def spy(self, data, *a, **kw):
        if self.name == "story.json":
            written["data"] = data
        return real_write(self, data, *a, **kw)

    monkeypatch.setattr(sitcom.Path, "write_text", spy)
    sitcom.generate("Vì sao có mưa?")
    assert written["data"] == json.dumps(["Vì sao có mưa?", ROWS])


def test_edited_story_skips_the_writing_step(engine, monkeypatch):
    edited = [[0, "Con ơi, hôm nay bánh bán được không?"], [2, "Đông lắm bố, hết sạch rồi!"]]
    monkeypatch.setattr(sitcom, "script", lambda topic: pytest.fail("Ollama must not run"))
    sitcom.generate("Bánh mì", rows=edited)
    assert "speech" in engine["subprocess"][0]


def test_edited_story_is_validated(engine):
    with pytest.raises(ValueError):
        sitcom.generate("Bánh mì", rows=[[0, "Hãy bán hết vàng ngay!"], [1, "Được."]])
    with pytest.raises(ValueError):
        sitcom.generate("Bánh mì", rows=[[5, "Một câu bình thường."], [1, "Hai câu bình thường."]])
    assert engine["script"] == 0 and engine["subprocess"] == []


def test_chosen_voices_travel_in_the_story_file(engine, monkeypatch):
    """generate() stores the voices as the third item, which speech() reads back."""
    written = {}
    real_write = sitcom.Path.write_text

    def spy(self, data, *a, **kw):
        if self.name == "story.json":
            written["data"] = data
        return real_write(self, data, *a, **kw)

    monkeypatch.setattr(sitcom.Path, "write_text", spy)
    sitcom.generate("Bánh mì", voices=["v3:Thanh Bình", None, None])
    assert json.loads(written["data"]) == ["Bánh mì", ROWS, ["v3:Thanh Bình", None, None]]


def test_fixed_voice_must_be_installed(tmp_path, monkeypatch):
    monkeypatch.setattr(sitcom, "available_voices", lambda: set())
    with pytest.raises(ValueError, match="chưa có trên máy"):
        sitcom.speech(tmp_path, ROWS, ["v3:Thanh Bình", None, None])


def test_voices_shape_is_checked(engine):
    with pytest.raises(ValueError):
        sitcom.generate("Bánh mì", voices=["Thanh Bình", None, None])
    with pytest.raises(ValueError):
        sitcom.generate("Bánh mì", voices=["v3:Thanh Bình"])


def test_fixed_voice_overrides_candidates(monkeypatch, tmp_path):
    """speech() must use only the fixed voice for its role, and keep the other roles' candidates."""
    seen = []
    monkeypatch.setattr(sitcom, "available_voices", lambda: {"Thanh Bình", "Trúc Ly", "Mạnh Dũng", "Phạm Tuyên"})

    def fake_plans(rows, available):
        return [(["v3:Mạnh Dũng", "v3:Phạm Tuyên"], 3.9), (["v3:Trúc Ly"], 4.0), (["v3:Anh Khôi"], 4.4)]

    monkeypatch.setattr(sitcom, "candidates", fake_plans)

    class Stop(Exception):
        pass

    def fake_synthesize(jobs, seed):
        seen.append([j[2] for j in jobs])
        raise Stop

    import types

    fake_turbo = types.SimpleNamespace(synthesize=fake_synthesize)
    monkeypatch.setitem(sys.modules, "vn.turbo", fake_turbo)
    monkeypatch.setitem(sys.modules, "vn.acoustic",
                        types.SimpleNamespace(load=lambda: (None, None, None), events=None, torch=None))
    monkeypatch.setitem(sys.modules, "localrun", types.SimpleNamespace(audio=None))
    with pytest.raises(Stop):
        sitcom.speech(tmp_path, ROWS, ["v3:Phạm Tuyên", None, None])
    assert set(seen[0]) == {"v3:Phạm Tuyên"}  # role 0 only ever auditions the fixed voice


def test_request_story_mode_writes_only_the_dialogue(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(sitcom, "script", lambda topic: [list(r) for r in ROWS])
    out = tmp_path / "story.json"
    request = tmp_path / "req.json"
    request.write_text(json.dumps({"mode": "story", "topic": "Bánh mì", "out": str(out)}), "utf8")
    sitcom.run_request(str(request))
    assert json.loads(out.read_text("utf8")) == ["Bánh mì", ROWS]
    assert "DONE_STORY" in capsys.readouterr().out


def test_request_render_mode_passes_rows_and_voices(tmp_path, monkeypatch):
    got = {}

    def fake_generate(topic, rows=None, voices=None):
        got.update(topic=topic, rows=rows, voices=voices)

    monkeypatch.setattr(sitcom, "generate", fake_generate)
    request = tmp_path / "req.json"
    request.write_text(json.dumps({"mode": "render", "topic": "Bánh mì",
                                   "story": [[0, "Con ơi?"]], "voices": [None, None, None]}), "utf8")
    sitcom.run_request(str(request))
    assert got == {"topic": "Bánh mì", "rows": [[0, "Con ơi?"]], "voices": [None, None, None]}


@pytest.mark.parametrize("body", ["[]", '{"mode": "x", "topic": "a"}', '{"mode": "story", "topic": "a"}'])
def test_request_file_is_refused_when_malformed(tmp_path, body):
    request = tmp_path / "req.json"
    request.write_text(body, "utf8")
    with pytest.raises(ValueError):
        sitcom.run_request(str(request))


def test_stdin_path_still_reads_plain_topic():
    """Without --request the engine reads a plain topic from stdin, as before."""
    result = subprocess.run([sys.executable, "-B", "-X", "utf8", "-m", "vn.sitcom"], input="   ",
                            capture_output=True, text=True, encoding="utf8", cwd=sitcom.ROOT)
    assert result.returncode != 0
    assert "Chủ đề cần từ một đến tám mươi ký tự" in result.stderr


def test_request_failure_is_reported_as_one_plain_line(tmp_path):
    request = tmp_path / "req.json"
    request.write_text("[]", "utf8")
    result = subprocess.run([sys.executable, "-B", "-X", "utf8", "-m", "vn.sitcom", "--request", str(request)],
                            capture_output=True, text=True, encoding="utf8", cwd=sitcom.ROOT)
    assert result.returncode == 1
    assert "FAILED Yêu cầu không đúng định dạng" in result.stdout
    assert "Traceback" not in result.stdout + result.stderr
