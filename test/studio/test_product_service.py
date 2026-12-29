"""Product ad service: plan (the old _start decisions), options, start, durable run, results.
Fakes only: no Ollama, no FFmpeg, no render (the frame loop is replaced by a fake that reports frames)."""

import hashlib
import io
import json
import time
from pathlib import Path

import pytest
from filelock import Timeout
from PIL import Image

from app.studio import background, uploads
from app.studio.cartoons import product
from app.studio.cartoons.readiness import Check
from app.studio.errors import StudioError

KEY = "product-test-0001"
DIRECTION = {
    "category": "tech", "material": "metal", "palette": "eclipse", "motif": "wave", "score": "drive",
    "key_light": "left", "headline": "Tai nghe không dây", "tagline": "Nghe trọn từng nhịp.",
    "focus0": [10, 20], "move0": "push", "focus1": [30, 40], "move1": "pull",
    "focus2": [50, 60], "move2": "drift",
}


def png_bytes(size=(240, 240)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, "#2244aa").save(buf, "PNG")
    return buf.getvalue()


@pytest.fixture
def vn_home(tmp_path, monkeypatch):
    import vn.paths

    home = tmp_path / "vn-home"
    (home / "outputs").mkdir(parents=True)
    monkeypatch.setattr(vn.paths, "HOME", home)
    return home / "outputs"


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(uploads, "storage_root", lambda: tmp_path / "data")
    monkeypatch.setenv("MPT_STUDIO_JOBS", str(tmp_path / "jobs"))
    monkeypatch.setattr(background, "jobs_root", lambda: tmp_path / "jobs")
    return tmp_path


@pytest.fixture
def ready(monkeypatch):
    monkeypatch.setattr(product, "ffmpeg_check", lambda: Check(key="ffmpeg", label="FFmpeg", ok=True, reason="ok"))
    monkeypatch.setattr(product, "ollama_check", lambda: Check(key="ollama", label="Ollama", ok=True, reason="ok"))


@pytest.fixture
def starter(monkeypatch):
    calls = []

    def fake_start(engine, title, argv, **kwargs):
        calls.append({"engine": engine, "title": title, "argv": list(argv), **kwargs})
        folder = background.engine_dir(engine) / f"20260101-000000-{len(calls):08x}"
        folder.mkdir(parents=True)
        background._write_json(folder / "job.json", {
            "engine": engine, "title": title, "argv": list(argv), "created_at": time.time(),
            "idempotency_key": kwargs.get("idempotency_key"), "state": "queued",
            "stages": [{"key": k, "label": v} for k, v in kwargs.get("stages", [])],
            "facts": kwargs.get("facts", {}), "has_secret": False, "has_stdin": False,
        })
        return folder

    monkeypatch.setattr(background, "start", fake_start)
    return calls


def upload(store) -> str:
    record = uploads.store("product_photo", "san-pham.png", io.BytesIO(png_bytes()))
    return record["id"]


# --- plan: the decisions of the former Streamlit _start ---------------------------------

@pytest.fixture
def fakes(monkeypatch):
    from vn import product_director, product_styles

    state = {"plan_calls": [], "recognize_calls": 0, "direction": None}

    def fake_plan(image):
        state["plan_calls"].append(image)
        return state["direction"]

    monkeypatch.setattr(product_director, "plan", fake_plan)
    monkeypatch.setattr(product_director, "refine", lambda d: dict(d, refined=True))

    def fake_recognize(image):
        state["recognize_calls"] += 1
        return "fashion", "AI trên máy"

    monkeypatch.setattr(product_styles, "recognize", fake_recognize)
    return state


def test_director_with_qwen_direction_uses_its_headline_and_tagline(fakes):
    fakes["direction"] = dict(DIRECTION)
    plan = product.plan_ad("director", (None, None, None), object(), None)
    assert plan.style == "tech"
    assert plan.lines == ("Tai nghe không dây", "", "Nghe trọn từng nhịp.")
    assert plan.selection == ("tech", "AI Art Director · Qwen trên máy")
    assert plan.direction["refined"] is True
    assert plan.render_kwargs() == {"style": "tech", "direction": plan.direction}


def test_director_fallback_uses_studio_template_and_no_direction(fakes):
    fakes["direction"] = None
    plan = product.plan_ad("director", ("Đồng hồ", "", None), object(), None)
    assert plan.style == "studio" and plan.direction is None
    assert plan.lines == ("Đồng hồ", "", "Khám phá ngay")
    assert plan.render_kwargs() == {"style": "studio"}


def test_hidden_text_is_empty_and_none_lets_the_style_decide(fakes):
    plan = product.plan_ad("tech", ("", None, ""), object(), None)
    from vn.product_styles import STYLES

    assert plan.lines == ("", STYLES["tech"].detail, "")
    assert plan.selection == ("tech", "Bạn chọn")


def test_auto_reuses_previous_choice_or_recognises(fakes):
    assert product.plan_ad("auto", (None, None, None), object(), ("beauty", "AI trên máy")).style == "beauty"
    assert fakes["recognize_calls"] == 0
    plan = product.plan_ad("auto", (None, None, None), object(), None)
    assert plan.selection == ("fashion", "AI trên máy") and fakes["recognize_calls"] == 1


def test_director_reuses_previous_direction_without_asking_qwen(fakes):
    plan = product.plan_ad("director", (None, None, None), object(), dict(DIRECTION))
    assert plan.style == "tech" and fakes["plan_calls"] == []


# --- options ----------------------------------------------------------------------------

def test_options_explain_when_the_director_needs_ollama(monkeypatch):
    monkeypatch.setattr(product, "ollama_check", lambda: Check(key="ollama", label="Ollama", ok=False,
                                                              reason="Chưa thấy Ollama trên máy này."))
    monkeypatch.setattr(product, "ffmpeg_check", lambda: Check(key="ffmpeg", label="FFmpeg", ok=True, reason="ok"))
    out = product.options()
    director = next(c for c in out.choices if c.key == "director")
    auto = next(c for c in out.choices if c.key == "auto")
    assert director.available is False and "Tự động" in director.reason
    assert auto.available is True and "mẫu chung" in auto.reason
    assert out.can_start is True
    assert out.limits.seconds == 12 and (out.limits.width, out.limits.height) == (1080, 1920)
    assert "tech" in [s.key for s in out.styles]


def test_options_block_start_without_ffmpeg(monkeypatch):
    monkeypatch.setattr(product, "ffmpeg_check", lambda: Check(key="ffmpeg", label="FFmpeg", ok=False,
                                                              reason="Chưa có FFmpeg trên máy."))
    monkeypatch.setattr(product, "ollama_check", lambda: Check(key="ollama", label="Ollama", ok=True, reason="ok"))
    out = product.options()
    assert out.can_start is False and out.blocked_reason == "Chưa có FFmpeg trên máy."


# --- start ------------------------------------------------------------------------------

def test_start_starts_a_durable_run_with_the_photo_and_the_copy(store, ready, starter, vn_home):
    body = product.ProductStart(upload_id=upload(store), choice="tech", name="Tai nghe X",
                                detail=None, slogan="", idempotency_key=KEY)
    job = product.start(body)
    assert job.engine == "product-ad" and job.id.startswith("product-ad:")
    call = starter[0]
    assert call["engine"] == "product-ad" and call["idempotency_key"] == KEY
    argv = call["argv"]
    assert argv[argv.index("-m") + 1] == "app.studio.task"
    assert argv[-2] == "app.studio.cartoons.product:run"
    payload = json.loads(argv[-1])
    assert payload["choice"] == "tech"
    assert payload["copy"] == ["Tai nghe X", None, ""]
    assert Path(payload["image"]).is_file() and payload["previous"] is None
    assert payload["source_sha256"] == hashlib.sha256(png_bytes()).hexdigest()
    assert [s.key for s in job.stages] == ["plan", "render", "save"]


def test_start_refuses_bad_image_style_and_missing_tools(store, ready, starter, vn_home, monkeypatch):
    tiny = uploads.store("product_photo", "nho.png", io.BytesIO(png_bytes((8, 8))))["id"]
    with pytest.raises(StudioError) as err:
        product.start(product.ProductStart(upload_id=tiny, idempotency_key=KEY))
    assert err.value.status == 422 and err.value.code == "image_invalid"
    good = upload(store)
    with pytest.raises(StudioError) as err:
        product.start(product.ProductStart(upload_id=good, choice="khong-co", idempotency_key=KEY))
    assert err.value.status == 422
    monkeypatch.setattr(product, "ffmpeg_check", lambda: Check(key="ffmpeg", label="FFmpeg", ok=False,
                                                              reason="Chưa có FFmpeg trên máy.", action="Cài."))
    with pytest.raises(StudioError) as err:
        product.start(product.ProductStart(upload_id=good, idempotency_key=KEY))
    assert err.value.status == 424 and starter == []


def test_same_key_returns_the_same_run(store, ready, starter, vn_home):
    body = product.ProductStart(upload_id=upload(store), idempotency_key=KEY)
    first = product.start(body)
    second = product.start(body)
    assert len(starter) == 1 and first.id == second.id


def test_reuse_needs_the_same_photo(store, ready, starter, vn_home):
    photo = upload(store)
    name = "Quang-cao-" + "a" * 24
    (vn_home / f"{name}.mp4").write_bytes(b"mp4")
    (vn_home / f"{name}.json").write_text(json.dumps({
        "style": "tech", "selection": ["tech", "AI trên máy"], "direction": dict(DIRECTION),
        "source_sha256": "f" * 64, "lines": ["", "", ""], "created_at": 1.0,
    }), "utf8")
    with pytest.raises(StudioError) as err:
        product.start(product.ProductStart(upload_id=photo, choice="director", reuse_of=name,
                                           idempotency_key=KEY))
    assert err.value.status == 409 and err.value.code == "reuse_other_photo"
    (vn_home / f"{name}.json").write_text(json.dumps({
        "style": "tech", "selection": ["tech", "AI trên máy"], "direction": dict(DIRECTION),
        "source_sha256": hashlib.sha256(png_bytes()).hexdigest(), "lines": ["", "", ""], "created_at": 1.0,
    }), "utf8")
    product.start(product.ProductStart(upload_id=photo, choice="director", reuse_of=name,
                                       idempotency_key="product-test-0002"))
    payload = json.loads(starter[0]["argv"][-1])
    assert payload["previous"]["headline"] == DIRECTION["headline"]


# --- run: what the background runner executes -----------------------------------------

@pytest.fixture
def fake_render(monkeypatch, vn_home):
    from vn import product_ad

    state = {"calls": [], "error": None}

    def render(data, copy, output, progress=lambda n: None, *, style="luxury", direction=None):
        state["calls"].append({"copy": copy, "style": style, "direction": direction})
        if state["error"]:
            raise state["error"]
        for n in (0, 12, 144):
            progress(n)
        name = "Quang-cao-" + hashlib.sha256(data + repr(copy).encode()).hexdigest()[:24]
        path = Path(output) / f"{name}.mp4"
        path.write_bytes(b"mp4")
        return path

    monkeypatch.setattr(product_ad, "render", render)
    return state


def test_run_renders_reports_frames_and_saves_the_result(store, fake_render, vn_home, capsys):
    photo = store / "photo.png"
    photo.write_bytes(png_bytes())
    product.run({"image": str(photo), "choice": "auto", "copy": [None, None, None], "previous": None,
                 "output": str(vn_home)})
    out = capsys.readouterr().out.splitlines()
    assert out[0].startswith("STEP Nhận diện")
    assert "FRAME 144 720" in out and out[-1].startswith("DONE Quang-cao-")
    video = next(vn_home.glob("Quang-cao-*.mp4"))
    meta = json.loads(video.with_suffix(".json").read_text("utf8"))
    assert meta["selection"] == [meta["style"], meta["selection"][1]]
    assert meta["source_sha256"] == hashlib.sha256(png_bytes()).hexdigest()
    assert fake_render["calls"][0]["style"] == meta["style"]


def test_run_reports_a_busy_gpu_and_a_render_failure_in_plain_words(store, fake_render, vn_home, capsys):
    photo = store / "photo.png"
    photo.write_bytes(png_bytes())
    fake_render["error"] = Timeout("busy")
    with pytest.raises(SystemExit):
        product.run({"image": str(photo), "choice": "tech", "copy": [None, None, None], "previous": None,
                     "output": str(vn_home)})
    assert "BUSY" in capsys.readouterr().out
    fake_render["error"] = OSError("[Errno 28] No space left on device")
    with pytest.raises(SystemExit):
        product.run({"image": str(photo), "choice": "tech", "copy": [None, None, None], "previous": None,
                     "output": str(vn_home)})
    printed = capsys.readouterr().out
    assert "FAILED Không thể xuất video" in printed and "No space" not in printed


def test_progress_and_problem_come_from_what_the_engine_printed():
    assert product.runs.frame_progress(["STEP Dựng", "FRAME 360 720"]) == 0.5
    assert product.runs.frame_progress(["STEP Dựng"]) is None
    assert product.runs.problem_of(["BUSY"], "failed").code == "busy"
    assert product.runs.problem_of(["FAILED Ảnh không hợp lệ."], "failed").message == "Ảnh không hợp lệ."
    assert product.runs.problem_of([], "done") is None


# --- results and history ----------------------------------------------------------------

def test_result_and_history_read_the_saved_sidecar(vn_home):
    from vn.product_styles import STYLES

    name = "Quang-cao-" + "b" * 24
    (vn_home / f"{name}.mp4").write_bytes(b"mp4")
    (vn_home / f"{name}.json").write_text(json.dumps({
        "style": "tech", "selection": ["tech", "Bạn chọn"], "direction": None,
        "lines": ["Tai nghe", "Chi tiết", "Nghe ngay"], "source_sha256": "0" * 64, "created_at": 5.0,
    }, ensure_ascii=False), "utf8")
    result = product.result(name)
    assert result.name == "Tai nghe" and result.selection == "Bạn chọn"
    assert result.video is not None and result.style_label == STYLES["tech"].label
    assert [r.id for r in product.history()] == [name]
    with pytest.raises(StudioError):
        product.result("Quang-cao-" + "c" * 24)
    with pytest.raises(StudioError):
        product.job("../../x")


def test_routes_answer_with_the_contract(client, ready, vn_home):
    out = client.get("/api/v1/studio/product/options")
    assert out.status_code == 200 and out.json()["limits"]["fps"] == 60
    bad = client.post("/api/v1/studio/product/start", json={"upload_id": "short", "idempotency_key": "x"})
    assert bad.status_code == 422
    assert client.get("/api/v1/studio/product/history").json() == []
