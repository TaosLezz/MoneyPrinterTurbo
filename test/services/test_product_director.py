"""Local art direction tests. No Ollama process or external model download required."""

import json

import pytest
from PIL import Image, ImageDraw

from vn import product_director as director
from webui.features import product_ad as ui


@pytest.fixture
def concept():
    return dict(
        category="tech",
        material="matte",
        palette="eclipse",
        motif="wave",
        score="drive",
        key_light="left",
        headline="Tai nghe không dây",
        tagline="Giá 99",
        focus0=[50, 12],
        focus1=[32, 65],
        focus2=[68, 66],
        move0="push",
        move1="pull",
        move2="drift",
    )


def test_director_plan_is_local(monkeypatch, concept):
    def request(self, endpoint, payload):
        assert endpoint == "generate" and payload["images"]
        assert payload["format"]["properties"]["focus0"]["maxItems"] == 2
        return dict(response=json.dumps(concept))

    monkeypatch.setattr(director.Analyzer, "request", request)
    result = director.plan(Image.new("RGB", (180, 220)))
    assert result == concept
    polished = director.refine(result)
    assert "không dây" not in polished["headline"] and polished["headline"]
    assert "99" not in polished["tagline"]


@pytest.mark.parametrize(
    "edit",
    [
        dict(focus1=[-1, 20]),
        dict(focus0=[50]),
        dict(focus2=["12", 5]),
        dict(motif="unsupported"),
        dict(tagline="x" * 70),
    ],
)
def test_reject_unusable_plans(concept, edit):
    with pytest.raises(ValueError):
        director.validate({**concept, **edit})


def test_focus_adjustment(concept):
    mask = Image.new("L", (160, 160))
    ImageDraw.Draw(mask).rectangle((15, 35, 145, 136), 255)
    for i in range(3):
        concept[f"focus{i}"] = [50, 20]
    points = director.focus_points(mask, concept)
    assert len(set(points)) == 3
    assert all(y > 0.21 for x, y in points)


@pytest.mark.parametrize("motif", ["wave", "silk", "sun", "orbit"])
def test_directed_shots(monkeypatch, concept, motif):
    concept["motif"] = motif
    mask = Image.new("L", (140, 240))
    ImageDraw.Draw(mask).ellipse((15, 25, 124, 216), 255)
    monkeypatch.setattr(director, "matte", lambda im: mask if motif != "sun" else None)
    film = director.Film(
        Image.new("RGB", mask.size, "#672413"), concept, ("Tên", "", "Câu kết")
    )
    for n in [67, 200, 390, 550, 710]:
        shot = film.frame(n)
        assert shot.size == (1080, 1920) and shot.getbbox()


def test_director_preserves_copy_and_fallback(monkeypatch, tmp_path, concept):
    def render(data, lines, output, progress, **kwargs):
        return lines, kwargs

    monkeypatch.setattr(ui.product_ad, "render", render)
    job = ui._start(
        b"", ("Tên riêng", "", "Chữ riêng"), tmp_path, "director", None, concept
    )
    lines, opts = job["result"].result(timeout=5)
    assert lines == ("Tên riêng", "", "Chữ riêng")
    assert opts["direction"]["palette"] == "eclipse"

    def unavailable(*args, **kwargs):
        raise TimeoutError

    monkeypatch.setattr(director.Analyzer, "request", unavailable)
    job = ui._start(
        b"",
        (None, None, None),
        tmp_path,
        "director",
        Image.new("RGB", (100, 100)),
        None,
    )
    assert job["result"].result(timeout=5)[1] == {"style": "studio"}
