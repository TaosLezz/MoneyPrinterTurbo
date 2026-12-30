import numpy as np
import pytest

pytest.importorskip("scipy")  # part of the speech Python, not of the app's packages
from vn import plan, run, verify


def test_distinct_global_matching():
    assert plan.pick(np.array([[0.91, 0.90], [0.95, 0.1]])) == [1, 0]
    with pytest.raises(ValueError):
        plan.pick(np.zeros((2, 1)))


def test_batch_embedding_with_partial_cache(monkeypatch, tmp_path):
    monkeypatch.setattr(plan, "CACHE", tmp_path)
    calls = []

    def request(endpoint, model, input):
        calls.append(input)
        return dict(embeddings=[[int(t), 1] for t in input])

    monkeypatch.setattr(plan, "ollama", request)
    a, b = plan.embed_groups(["1", "2"], ["3"])
    c, d, e = plan.embed_groups(["4"], ["3"], ["1", "2"])
    assert calls == [["1", "2", "3"], ["4"]]
    assert np.array_equal(a, e) and np.array_equal(b, d)
    assert np.allclose(c, [[4, 1]] / np.sqrt(17))


def test_numerals_and_case():
    assert run.phonetic("AI gửi hai lần") == "ây ai gửi hai lần"
    assert run.clean("hai lần") == run.clean("2 lần")
    assert run.clean("30%") == run.clean("Ba mươi phần trăm.")
    assert run.clean("giỏ") != run.clean("giò")
    assert run.clean("gio\u0309") == run.clean("giỏ")


def test_word_edits():
    result = run.compare("Tôi đọc câu cuối", "Tôi sẽ đọc câu")
    assert result["wer"] == 0.5
    assert result["differences"] == [
        dict(index=1, expected="", heard="sẽ"),
        dict(index=3, expected="cuối", heard=""),
    ]


@pytest.mark.parametrize(
    "first,second,retry",
    [
        ("giò hàng của tôi", "giò hàng của tôi", False),
        ("hàng của tôi", "hàng của tôi", True),
        ("giỏ hàng của tôi xin đăng ký", "giỏ hàng của tôi", False),
        ("giỏ vàng của tôi", "giỏ hàng của cô", False),
        ("giỏ vàng của tôi", "giỏ vàng của tôi", True),
    ],
)
def test_review_and_retry(monkeypatch, first, second, retry):
    monkeypatch.setattr(run, "samples", lambda _: np.ones(24000))
    q = run.quality(None, "giỏ hàng của tôi", first, second)
    assert q["review"] and q["retry"] is retry


def test_long_gap_and_cut(monkeypatch):
    for x in [np.r_[np.ones(4800), np.zeros(24000), np.ones(4800)], np.ones(156000)]:
        monkeypatch.setattr(run, "samples", lambda _: x)
        q = run.quality(None, "đọc đúng", "đọc đúng")
        assert q["acoustic"] and q["retry"]


def test_cache_and_independent_verification(monkeypatch, tmp_path):
    monkeypatch.setattr(run, "WORK", tmp_path)
    monkeypatch.setattr(run, "CACHE", tmp_path)
    monkeypatch.setattr(run, "samples", lambda _: np.ones(24000))
    model = tmp_path / "whisper-large-v3-turbo/model.safetensors"
    model.parent.mkdir()
    model.touch()
    files = [tmp_path / "a.wav", tmp_path / "b.wav"]
    for f in files:
        f.write_text(f.name)
    calls = []

    def worker(name, data):
        calls.append((name, data))
        return ["một", "ba"] if name == "transcribe" else ["hai"]

    monkeypatch.setattr(run, "worker", worker)
    first = run.inspect(files, ["một", "hai"])
    assert first[1]["review"] and not first[1]["retry"]
    assert first[0]["secondary"] is None
    assert not run.inspect(files, ["một", "ba"])[1]["review"]
    assert calls == [("transcribe", list(map(str, files))), ("small", [str(files[1])])]
    model.unlink()
    assert run.inspect(files[1:], ["hai"])[0]["model"] == "small"
    assert len(calls) == 2


def test_silence_and_wrong_words(monkeypatch):
    monkeypatch.setattr(run, "samples", lambda _: np.zeros(24000))
    assert run.quality(None, "đơn hàng", "đơn hàng")["review"]
    monkeypatch.setattr(run, "samples", lambda _: np.ones(24000))
    assert run.quality(None, "đơn hàng", "bữa sáng")["review"]


def test_reuse_only_verified_audio(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "CACHE", tmp_path)
    wav = tmp_path / "speech.wav"
    wav.write_bytes(b"verified")
    row = dict(review=False, errors=0, expected="lời gốc", mix=dict(errors=1))
    run.remember_verified("Ly", [wav], [row])
    assert not run.accepted_path("Ly", "lời gốc").exists()
    row["mix"]["errors"] = 0
    run.remember_verified("Ly", [wav], [row])
    assert not run.accepted_path("Binh", "lời gốc").exists()
    assert not run.accepted_path("Ly", "lời khác").exists()
    assert run.generate(["lời gốc"], "Ly", [0], 204)[0].read_bytes() == b"verified"


def test_sync(monkeypatch):
    reference = np.random.default_rng(5).normal(size=12000)
    monkeypatch.setattr(verify, "speech", lambda p: (p, 30))
    monkeypatch.setattr(
        verify, "samples", lambda p, r: np.pad(reference, (int(p), 5000))
    )
    assert verify.audit(0, [0], [0])[0]["offset_ms"] == 0
    with pytest.raises(RuntimeError):
        verify.audit(2400, [0], [0])


@pytest.mark.parametrize(
    "text",
    [
        "Máy nhận biết hai chai nhựa ở đây.",
        "Máy không nhận biết ba chai nhựa ở đây.",
        "Máy có thể nhận biết ba chai nhựa ở đây.",
        "Máy nhận biết ba chai nhựa ở đây. Hãy đăng ký.",
        "Máy nhận biết ba chai nhựa ở đây.",
        "Máy nhận biết ba chai nhựa tại Hà Nội.",
    ],
)
def test_rewrite_rejects_altered_facts_or_duplicate(text):
    assert not run.rewrite.safe_change("Máy nhận biết ba chai nhựa ở đây.", text)


def test_rewrite_context_and_similarity_filter(monkeypatch):
    import json

    story = {
        "title": "Phân loại chai nhựa và giấy",
        "scenes": [
            {"narration": "Máy nhận biết chai, lon và giấy."},
            {"narration": "Giấy đi vào một ngăn riêng."},
        ],
    }
    rows = [{"mix": {"differences": [{"expected": "chai", "heard": "trai"}]}}, {}]
    options = ["Máy nhận biết chai nhựa, lon và giấy.", "Máy nhận biết thẻ và ví."]

    def completion(endpoint, **kwargs):
        assert endpoint == "generate" and "trai" not in kwargs["prompt"]
        assert "chai nhựa" in kwargs["prompt"] and kwargs["format"]["required"] == [
            "c1"
        ]
        return {
            "response": json.dumps({"c1": options, "c2": ["Câu không được yêu cầu."]})
        }

    monkeypatch.setattr(run.rewrite, "ollama", completion)
    monkeypatch.setattr(
        run.rewrite,
        "embed_groups",
        lambda a, b: (np.array([[1, 0], [1, 0]]), np.eye(2)),
    )
    assert run.rewrite.alternatives(story, rows, [0]) == {0: options[:1]}


@pytest.mark.parametrize("errors", [[False, False], [False, True], [True, False]])
def test_replace_only_when_mix_improves(monkeypatch, tmp_path, errors):
    from types import SimpleNamespace

    story = dict(scenes=[dict(narration="Câu chưa rõ"), dict(narration="Câu đạt")])
    rows = [
        dict(review=True, expected="Câu chưa rõ", mix=dict(heard="Câu mờ")),
        dict(review=False, expected="Câu đạt", mix=dict(heard="Câu đạt")),
    ]
    candidate = tmp_path / "candidate.mp4"
    candidate.write_bytes(b"original")
    stats = dict(frames=[150, 150])
    monkeypatch.setattr(run.rewrite, "alternatives", lambda *args: {0: ["Câu mới"]})
    monkeypatch.setattr(
        run,
        "replacement_takes",
        lambda *args: {0: [("new", dict(expected="Câu mới", review=False))]},
    )

    def render(s, p, clips, path, name, **kwargs):
        assert p == ["new", "keep"] and kwargs["fixed_frames"] == [150, 150]
        assert [x["narration"] for x in s["scenes"]] == ["Câu mới", "Câu đạt"]
        path.write_bytes(b"fixed")
        return stats

    def check(path, stats, p, trial):
        for q, bad in zip(trial, errors):
            q["review"] = bad

    monkeypatch.setattr(run, "render", render)
    monkeypatch.setattr(run, "check_export", check)
    s, p, r, _ = run.repair_export(
        story,
        ["old", "keep"],
        rows,
        stats,
        candidate,
        [],
        "demo",
        SimpleNamespace(voice="Ly", seconds=10),
    )
    assert candidate.read_bytes() == (b"original" if any(errors) else b"fixed")
    assert s["scenes"][0]["narration"] == r[0]["expected"]
    assert p[1] == "keep" and story["scenes"][0]["narration"] == "Câu chưa rõ"
    if not any(errors):
        assert r[0]["original"] == "Câu chưa rõ" and p[0] == "new"


def test_retry_only_bad_lines(monkeypatch, tmp_path):
    monkeypatch.setattr(run, "CACHE", tmp_path)
    calls = []
    monkeypatch.setattr(run, "worker", lambda name, jobs, seed: calls.append(len(jobs)))

    def check(paths, lines):
        return [
            dict(
                review=s == "lỗi" and len(calls) == 1,
                match=1,
                gap=0,
                heard=f"{s} {len(calls)}",
            )
            for s in lines
        ]

    monkeypatch.setattr(run, "inspect", check)
    _, reports = run.voices(["tốt", "lỗi"])
    assert calls == [2, 4] and not any(r["review"] for r in reports)
    assert reports[1]["selected_take"] == 2
    assert reports[1]["alternative"] == "lỗi 1"


def test_retry_near_homophone_and_keep_best(monkeypatch, tmp_path):
    monkeypatch.setattr(run, "CACHE", tmp_path)
    monkeypatch.setattr(run, "samples", lambda _: np.ones(24000))
    texts = {}
    calls = []

    def synth(kind, jobs, seed):
        calls.append((kind, len(jobs)))
        for j, job in enumerate(jobs):
            texts[job[1]] = "trạm sạc" if kind == "variants" and j == 2 else "chạm sạc"

    monkeypatch.setattr(run, "worker", synth)
    monkeypatch.setattr(
        run,
        "inspect",
        lambda paths, lines: [
            run.quality(p, s, texts[str(p)], texts[str(p)])
            for p, s in zip(paths, lines)
        ],
    )
    paths, rows = run.voices(["trạm sạc"])
    assert calls == [("voice", 1), ("variants", 4)]
    assert rows[0]["selected_take"] == 4 and rows[0]["take_count"] == 5
    assert not rows[0]["review"] and texts[str(paths[0])] == "trạm sạc"


def test_batch_four_then_only_remaining(monkeypatch, tmp_path):
    monkeypatch.setattr(run, "CACHE", tmp_path)
    monkeypatch.setattr(run, "samples", lambda _: np.ones(24000))
    output, batches = {}, []

    def synth(kind, jobs, seed):
        batches.append((kind, [j[0] for j in jobs]))
        for j in jobs:
            passed = kind == "variants" and (j[0] != "câu hai" or j[4] >= 4)
            output[j[1]] = j[0] if passed else "khác"

    monkeypatch.setattr(run, "worker", synth)
    monkeypatch.setattr(
        run,
        "inspect",
        lambda paths, lines: [
            run.quality(p, s, output[str(p)]) for p, s in zip(paths, lines)
        ],
    )
    _, rows = run.voices(["câu một", "câu hai", "câu ba"])
    assert [len(j) for _, j in batches] == [3, 8, 4, 4]
    assert batches[-1] == ("variants", ["câu hai"] * 4)
    assert [r["take_count"] for r in rows] == [5, 9, 5]
    assert all(not r["review"] for r in rows)


def test_pcm_no_subprocess(monkeypatch, tmp_path):
    import wave
    from vn import studio

    x = np.arange(-12000, 12000, dtype="<i2")
    p = tmp_path / "mono.wav"
    with wave.open(str(p), "wb") as w:
        w.setparams((1, 2, 24000, 0, "NONE", ""))
        w.writeframes(x.tobytes())
    monkeypatch.setattr(
        studio.sp, "check_output", lambda *a, **kw: pytest.fail("unexpected FFmpeg")
    )
    assert np.array_equal(studio.samples(p), x.astype(np.float32) / 32768.0)
    assert studio.samples(p, 16000).shape == (16000,)
    assert studio.samples(p, 12000).dtype == np.float32


def test_reject_lost_syllable_after_timing(monkeypatch):
    monkeypatch.setattr(run, "samples", lambda _: np.ones(24000))
    monkeypatch.setattr(run, "speech", lambda p, target: (p + "-fit", target))
    monkeypatch.setattr(
        run,
        "inspect",
        lambda paths, lines: [
            run.quality(p, s, "ế hoạch" if p == "a-fit" else s)
            for p, s in zip(paths, lines)
        ],
    )
    paths, rows = run.choose_takes(["kế hoạch"], [["a", "b"]], [125])
    assert paths == ["b"] and rows[0]["take_count"] == 2
    assert rows[0]["takes"][0]["timed"] == "ế hoạch"


def test_tied_takes_keep_original_and_warning(monkeypatch):
    monkeypatch.setattr(run, "samples", lambda _: np.ones(24000))
    monkeypatch.setattr(
        run,
        "inspect",
        lambda paths, lines: [
            run.quality(p, s, "khoản chống") for p, s in zip(paths, lines)
        ],
    )
    paths, rows = run.choose_takes(["khoảng trống"], [["a", "b", "a"]])
    assert paths == ["a"] and rows[0]["review"] and rows[0]["take_count"] == 2


def test_pronunciation_preserves_tone_and_avoids_ambiguous_tokens():
    from vn.pronunciation import adjust

    def encode(words, **kwargs):
        return ["tʃˈaː6m."]

    original = "tʃˈaː6m sˈaː6c."
    assert adjust(original, ["trạm"], 2, encode) == "trˈaː6m sˈaː6c."
    assert adjust(original, ["chạm"], 2, encode) == original
    repeated = original + " " + original
    assert adjust(repeated, ["trạm"], 2, encode) == repeated


@pytest.mark.parametrize("seconds", range(10, 61, 5))
def test_exact_time(seconds):
    from vn.studio import frame_budget

    parts = frame_budget([98 + 7 * i for i in range(seconds // 5)], seconds)
    assert sum(parts) == 30 * seconds
    assert min(parts) > 20
    assert parts == sorted(parts)


def test_voice_isolation(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "CACHE", tmp_path)
    jobs = []
    monkeypatch.setattr(run, "worker", lambda name, data, seed: jobs.extend(data))
    monkeypatch.setattr(run, "inspect", lambda paths, lines: [{"review": False}])
    run.voices(["Giọng đọc thử"], "Ly")
    run.voices(["Giọng đọc thử"], "Binh")
    assert jobs[0][1] != jobs[1][1]
    assert [j[2] for j in jobs] == ["Ly", "Binh"]


def test_queue_double_submission_and_topic_as_data(monkeypatch, tmp_path):
    from vn import queue as ui
    from unittest.mock import Mock

    monkeypatch.setattr(ui, "JOBS", tmp_path)
    child = Mock()
    child.pid = 4321  # the request file names the worker
    child.poll.return_value = None
    start = Mock(return_value=child)
    monkeypatch.setattr(ui.subprocess, "Popen", start)
    q = ui.Queue()
    assert q.start("--out abc & ghi chú", "Ngoc", 25)
    assert not q.start("bận", "Ly", 30)
    assert start.call_count == 1
    cmd = start.call_args.args[0]
    assert "--topic=--out abc & ghi chú" in cmd
    assert cmd[cmd.index("--seconds") + 1] == "25"
    assert cmd[cmd.index("--voice") + 1] == "Ngoc"
    import json

    q.job["done"].write_text('{"ok":true}')
    assert not q.busy() and q.succeeded()
    assert q.start("Chủ đề mới", "Ly", 30)
    assert start.call_count == 1 and q.busy()
    args, report = json.loads(child.stdin.write.call_args.args[0])
    assert args == [
        "--topic=Chủ đề mới",
        "--voice",
        "Ly",
        "--seconds",
        "30",
        "--out",
        str(q.job["path"]),
    ]
    assert report == str(q.job["log"].with_suffix(".qc.json"))
    child.poll.return_value = 1
    assert not q.busy() and not q.succeeded()
    assert q.start("Thử lại", "Ly", 20) and start.call_count == 2


def test_jobs_clear_failed_session_and_continue(tmp_path, monkeypatch):
    import json
    import io
    import sys
    from vn import jobs
    from unittest.mock import Mock

    monkeypatch.setattr(jobs, "WORK", tmp_path)

    monkeypatch.setattr(sys, "argv", ["worker", "--topic=x"])
    monkeypatch.setenv("MPT_VN_REPORT", str(tmp_path / "a.qc.json"))
    monkeypatch.setattr(
        sys,
        "stdin",
        io.StringIO(json.dumps([["--topic=y"], str(tmp_path / "b.qc.json")]) + "\n"),
    )
    session = Mock(proc=None)
    monkeypatch.setattr(run, "_session", session)
    main = Mock(side_effect=[ValueError("bad topic"), None])
    monkeypatch.setattr(run, "_main", main)
    jobs.serve()
    assert main.call_count == 2
    assert session.close.call_count == 2
    assert not json.loads((tmp_path / "a.done.json").read_text())["ok"]
    assert json.loads((tmp_path / "b.done.json").read_text())["ok"]
    assert "bad topic" in (tmp_path / "a.log").read_text()


def test_fit_audio_with_voice_preserved(tmp_path, monkeypatch):
    import wave
    from vn import studio

    monkeypatch.setattr(studio, "CACHE", tmp_path)
    ref = tmp_path / "ref.wav"
    x = (np.sin(np.arange(24000 * 5) * 2 * np.pi * 250 / 24000) * 3600).astype("<i2")
    with wave.open(str(ref), "wb") as w:
        w.setparams((1, 2, 24000, 0, "NONE", ""))
        w.writeframes(x.tobytes())
    for target in (120, 180):
        wav, n = studio.speech(ref, target=target)
        out = studio.samples(wav)
        assert n == target and len(out) == 800 * target
        peak = np.argmax(abs(np.fft.rfft(out))) * 24000 / len(out)
        assert abs(peak - 250) < 2


def test_encoder_fallback(monkeypatch):
    from vn import studio
    from unittest.mock import Mock

    probe = Mock()
    monkeypatch.setattr(studio.sp, "run", probe)
    monkeypatch.delenv("MPT_VN_ENCODER", raising=False)
    for code, expected in [(0, "h264_nvenc"), (1, "libx264")]:
        studio.video_encoder.cache_clear()
        probe.return_value.returncode = code
        assert expected in studio.video_encoder()
    studio.video_encoder.cache_clear()


def test_full_bleed_subtitles():
    from vn.studio import captions

    image = captions({"scenes": [{"narration": "Một câu ngắn."}]}, 0)
    assert image.size == (720, 1280)
    assert image.crop((0, 0, 720, 735)).getbbox() is None
    assert np.array(image)[950:1100, :, 3].max() == 255


def test_prepared_setting_rejects_string():
    from app.services.video_project import RenderSettings, ProjectError

    with pytest.raises(ProjectError):
        RenderSettings.parse({"prepared_h264": "false"})
    assert RenderSettings.parse({}).prepared_h264 is False


def test_subject_pool_overrides_off_topic_action():
    texts = ["Chim di cư • Bay", "Cá • Bơi", "Chim di cư • Đậu", "Chim di cư • Đàn"]
    pool = plan.topic_pool("Đếm đàn CHIM DI CƯ?", texts, np.array([0.1, 0.9, 0.1, 0.1]))
    assert pool == [0, 2, 3]
    selected = plan.match_shots(np.tile([0.3, 0.99, 0.7, 0.5], (7, 1)), pool)
    assert set(selected) == set(pool) and len(set(selected[:3])) == 3
    assert all(a != b for a, b in zip(selected, selected[1:]))
    assert plan.topic_pool("Cách nhìn", texts, np.ones(4)) == list(range(4))
    assert plan.match_shots(np.zeros((3, 4)), [1]) == [1, 1, 1]


def test_phones_overrule_exact_transcript():
    from vn.phones import apply_report, assess

    vi = [[10, "k", 1], [12, "ế", 1], [14, "t", 1]]
    row = dict(expected="Kết", match=1, review=False, retry=False, reasons=[], gap=0.1)
    good = dict(row)
    apply_report(row, dict(vi=vi, ipa=[[10, "t", 0.9]]))
    apply_report(good, dict(vi=vi, ipa=[[9, "k", 0.9]]))
    assert row["review"] and row["retry"] and run.rank(row) < run.rank(good)
    assert row["phones"]["flags"][0]["ms"] == 200
    assert not assess("Kết", dict(vi=vi, ipa=[[10, "t", 0.2]]))["flags"]
    assert assess("Kết", dict(vi=vi, ipa=[[13, "e", 1]]))["flags"]


def test_phones_preserve_indices_across_word_edits():
    from vn.phones import assess

    vi = [
        [1, "à", 1],
        [4, "|", 1],
        [7, "h", 1],
        [9, "i", 1],
        [11, "|", 1],
        [13, "l", 1],
        [15, "ạ", 1],
        [16, "i", 1],
    ]
    for line, idx in [("ghi lại", 0), ("à máy ghi lại", 2)]:
        report = assess(line, dict(vi=vi, ipa=[[7, "h", 0.98]]))
        assert report["flags"][0]["index"] == idx
        assert report["flags"][0]["contrast"] == "ɣ → h"


def test_coda_needs_two_sources_and_tone_is_soft():
    from vn.phones import assess

    vi = [[1, "g", 1], [2, "h", 1], [4, "é", 1], [6, "t", 1]]
    assert not assess("ghép", dict(vi=vi, ipa=[]))["flags"]
    q = assess("ghép", dict(vi=vi, ipa=[[7, "t", 0.97]]))
    assert q["flags"][0]["component"] == "âm cuối"
    q = assess(
        "ghét",
        dict(
            vi=[[1, "g", 1], [2, "h", 1], [4, "ẹ", 1], [6, "t", 1]],
            ipa=[[7, "t", 0.97]],
        ),
    )
    assert q["uncertain"][0]["component"] == "thanh" and not q["flags"]


def test_medial_vietnamese_onset_and_neighboring_stop():
    from vn.phones import assess

    vi = [
        [1, "b", 1],
        [3, "ạ", 1],
        [5, "n", 1],
        [8, "|", 1],
        [10, "c", 1],
        [12, "ó", 1],
    ]
    ipa = [[1, "b", 1], [3, "a", 1], [5, "n", 1], [12, "o", 1]]
    assert assess("bạn có", dict(vi=vi, ipa=ipa))["flags"][0]["index"] == 1
    assert not assess("bạn có", dict(vi=vi, ipa=ipa + [[9, "k", 0.8]]))["flags"]
    vi = [[1, "t", 1], [3, "h", 1], [5, "e", 1], [6, "o", 1]]
    assert (
        assess("theo", dict(vi=vi, ipa=[[1, "p", 0.99]]))["flags"][0]["contrast"]
        == "tʰ → p"
    )


@pytest.mark.parametrize("n", [1, 2, 3, 4, 6, 8, 9, 12])
def test_timed_retries_share_batch(n):
    counts = run.retry_counts(range(n), True)
    assert sum(counts) == min(4 * n, max(n, 8))
    assert min(counts) >= 1 and max(counts) - min(counts) <= 1
    assert run.retry_counts(range(n), False) == [4] * n


def test_spares_must_pass_twice(monkeypatch):
    monkeypatch.setattr(run, "samples", lambda _: np.ones(24000))
    checked = []

    def timing(p, target):
        checked.append(p)
        return p + "-timed", target

    monkeypatch.setattr(run, "speech", timing)
    monkeypatch.setattr(
        run,
        "inspect",
        lambda paths, lines: [
            run.quality(p, line, "mất từ" if p in {"bad", "fault-timed"} else line)
            for p, line in zip(paths, lines)
        ],
    )
    spares = {}
    paths, rows = run.choose_takes(
        ["thử giọng"], [["bad", "best", "fault", "backup"]], [150], spares=spares
    )
    assert checked == ["best", "fault", "backup"]
    assert paths == ["best"] and not rows[0]["review"]
    assert [p for p, _ in spares[0]] == ["backup"]
    assert spares[0][0][1]["selected_take"] == 4


def test_remix_spare_before_rewriting(monkeypatch, tmp_path):
    from types import SimpleNamespace

    story = dict(scenes=[dict(narration="Giữ nguyên lời")])
    rows = [dict(expected="Giữ nguyên lời", review=True, mix=dict(heard="Giữ lời"))]
    spares = {0: [("spare", dict(expected="Giữ nguyên lời", review=False))]}
    out = tmp_path / "candidate.mp4"
    out.write_bytes(b"old")

    def render(story, paths, clips, trial, project, **kwargs):
        assert paths == ["spare"] and kwargs["fixed_frames"] == [150]
        trial.write_bytes(b"new")
        return dict(frames=[150])

    monkeypatch.setattr(run, "render", render)
    monkeypatch.setattr(run, "check_export", lambda *args: None)
    monkeypatch.setattr(
        run.rewrite, "alternatives", lambda *args: pytest.fail("unexpected Qwen call")
    )
    _, paths, r, _ = run.repair_export(
        story,
        ["primary"],
        rows,
        dict(frames=[150]),
        out,
        [],
        "test",
        SimpleNamespace(voice="Ly", seconds=5),
        spares,
    )
    assert paths == ["spare"] and "original" not in r[0] and out.read_bytes() == b"new"


def test_brief_separates_plans(monkeypatch, tmp_path):
    monkeypatch.setattr(plan, "CACHE", tmp_path)
    monkeypatch.delenv("MPT_VN_BRIEF", raising=False)
    default = plan.draft_path("Chủ đề", 6)
    monkeypatch.setenv("MPT_VN_BRIEF", "Sửa câu ba")
    assert plan.draft_path("Chủ đề", 6) != default


def test_northern_kh_f_substitution():
    from vn.phones import assess

    vi = [[2, "k", 1], [3, "h", 1], [5, "i", 1]]
    assert (
        assess("Khi", dict(vi=vi, ipa=[[2, "f", 0.91]]))["flags"][0]["contrast"]
        == "x → f"
    )
    assert not assess("Khi", dict(vi=vi, ipa=[[2, "x", 0.91]]))["flags"]


def test_review_script_limits_and_complete_sentences():
    from vn import review

    group = [
        "Một hai ba bốn năm sáu bảy tám?",
        "Hai ba bốn năm sáu bảy tám chín.",
        "Thêm một chi tiết nữa.",
    ]
    lines = review.assemble([group] * 6, 6)
    assert 110 <= sum(len(run.clean(s)) for s in lines) <= 130
    assert {len(review.sentences(s)) for s in lines} == {2, 3}
    assert all(s.startswith(group[0] + " " + group[1]) for s in lines)
    with pytest.raises(ValueError):
        review.assemble([["Chữ 中文", "không đủ lời"]] * 6, 6)
    with pytest.raises(ValueError):
        review.assemble([group] * 5, 6)


def test_review_timing_cuts_and_silence(tmp_path, monkeypatch):
    from vn import review, studio

    wave = np.sin(2 * np.pi * 220 * np.arange(12000) / 24000) * 0.11
    x = np.r_[
        np.zeros(2400),
        wave,
        np.zeros(8400),
        wave,
        np.zeros(8400),
        wave,
        wave,
        np.zeros(3600),
    ]
    line = "Một hai ba bốn. Năm sáu bảy tám."
    data = review.analyze(x, line)
    assert [v["kind"] for v in data["gaps"]] == ["inside", "sentence"]
    assert len(review.rating(data)["misplaced"]) == 1
    assert (
        review.rating(data)["score"]
        < review.rating(dict(data, gaps=data["gaps"][1:]))["score"]
    )
    info = {str(i): data for i in range(6)}
    tok = review.session.set(info)
    try:
        frames = review.budgets(list(info), 30)
        assert sum(frames) == 900 and min(frames) > 0

        def fake_tempo(args, input):
            speed = float(args[args.index("-af") + 1].split("=")[1])
            return np.zeros(round(len(input) / 4 / speed), dtype=np.float32).tobytes()

        monkeypatch.setattr(review.subprocess, "check_output", fake_tempo)
        audio, cuts = review.paced_audio(x, data, 67, studio.FF)
        assert len(audio) == 67 * 800 and len(cuts) == 1 and 0.7 < cuts[0] < 1.6
        with pytest.raises(ValueError):
            review.analyze(np.zeros(12000), line)
    finally:
        review.session.reset(tok)


def test_review_scoring_and_job_isolation(tmp_path, monkeypatch):
    from vn import review

    monkeypatch.setattr(plan, "CACHE", tmp_path)
    old = plan.draft_path("A", 6)
    token = review.session.set({})
    try:
        assert plan.draft_path("A", 6) != old
        assert review.tempo("Vì sao vậy?") < review.tempo("Rồi ta sẽ thấy.")
        base = dict(match=1, review=False, gap=0.4)
        assert run.rank(dict(base, rhythm={"score": 94})) > run.rank(
            dict(base, rhythm={"score": 62})
        )
        assert run.rank(dict(base, rhythm={"score": 60})) > run.rank(
            dict(base, match=0.9, rhythm={"score": 99})
        )
    finally:
        review.session.reset(token)
    assert not review.active() and old == plan.draft_path("A", 6)


def test_review_check_fresh_job(tmp_path, monkeypatch):
    from vn import queue as ui
    from unittest.mock import Mock

    monkeypatch.setattr(ui, "WORK", tmp_path)
    monkeypatch.setattr(ui, "JOBS", tmp_path / "jobs")
    monkeypatch.setenv("MPT_VN_BRIEF", "old editing instructions")
    fake = Mock()
    fake.return_value.pid = 4321  # the request file names the worker
    monkeypatch.setattr(ui.subprocess, "Popen", fake)
    q = ui.Queue()
    assert q.start("Chủ đề mới", "Ly", 30, review=True, fresh=True)
    env = fake.call_args.kwargs["env"]
    assert "--review" in fake.call_args.args[0]
    assert "MPT_VN_BRIEF" not in env
    assert env["MPT_VN_CACHE"] == str(tmp_path / "runs" / q.job["log"].stem)
    assert not list((tmp_path / "runs" / q.job["log"].stem).iterdir())


def test_review_regroups_long_pairs_without_rewriting():
    from vn import review

    groups = [
        [
            f"Đây là hình ảnh thứ {i} trong bài thuyết minh hôm nay".replace(
                str(i), name
            ),
            "Phần sau sẽ làm rõ điểm đặc biệt của hiện tượng này.",
            "Bạn thử nhìn kỹ hơn.",
        ]
        for i, name in enumerate("nhất hai ba tư năm sáu".split())
    ]
    result = review.assemble(groups, 6)
    assert len(result) == 6 and 110 <= sum(len(run.clean(s)) for s in result) <= 130
    assert all(2 <= len(review.sentences(s)) <= 3 for s in result)
    assert all(
        x.rstrip(".") in {s.rstrip(".") for g in groups for s in g}
        for line in result
        for x in review.sentences(line)
    )
