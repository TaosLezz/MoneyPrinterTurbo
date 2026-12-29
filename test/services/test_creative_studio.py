"""One request through planning, directing and building, with every service faked."""

import json
from types import SimpleNamespace

import pytest

from app.creative import kits, pipeline, quality, render, studio
from app.creative.contracts import (
    CreativeRequest, CreativeResult, Fact, Idea, QualityReport, Research, Script,
    ScriptReview, load,
)
from app.creative.planner import llm
from app.creative.planner.pipeline import PlannedResult
from app.creative.sound import voice


def script(ident):
    return Script(
        idea_id=ident, language="vi", title=ident, structure="escalation",
        hooks=["Một", "Hai", "Ba"],
        beats=[
            {"id": "b1", "purpose": "hook", "narration": "Biển đang cạn dần.",
             "visual_intent": "v", "fact_ids": ["f1"]},
            {"id": "b2", "purpose": "payoff", "narration": "Và đây là đáy biển.",
             "visual_intent": "v"},
        ],
    )


def idea(ident):
    return Idea(id=ident, title=ident, hook="h", audience="a", format="what_if",
                emotional_goal="e", visual_concept="v", narrative_concept="n",
                duration=10, method="blender", difficulty=2)


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.setattr(render, "HOME", tmp_path / "home")
    calls = SimpleNamespace(plan=0, direct=0, build=[], fail=set())
    review = ScriptReview(scores={"logic": 8}, accept=True)

    def plan(request, *, known=(), avoid=(), progress=None):
        calls.plan += 1
        return PlannedResult(
            request=request, ideas=[idea("one"), idea("two")],
            research=Research(topic="t", angles=["a"], facts=[
                Fact(id="f1", claim="c", kind="estimate", check="x"),
                Fact(id="f2", claim="c", kind="estimate", check="x")]),
            scripts=[script("one"), script("two")], reviews={"one": review, "two": review})

    def from_llm(text, transport, **options):
        calls.direct += 1
        calls.options = options
        if text.idea_id in calls.fail:
            raise ValueError("no usable storyboard")
        shot = {
            "duration": 5, "purpose": "p", "visual": "v", "subject": "s", "environment": "e",
            "composition": "c", "action": "a", "lighting": "l", "color": "c",
            "camera": {"size": "wide", "reason": "r"}, "method": "blender", "kit": "globe",
            "params": {"views": [{"t": 0, "lat": 0, "lon": 0}]},
        }
        keep = ("id", "seed", "music", "width", "height", "loop")
        from app.creative.contracts import Storyboard
        return Storyboard(
            title="t", language="vi", format=options["format"],
            facts=options["facts"], shots=[{**shot, "id": "s1", "fact_ids": ["f1"]}],
            **{k: options[k] for k in keep}), []

    def build(board, folder, *, scale, quality, progress):
        calls.build.append((board.id, scale, quality))
        return SimpleNamespace(video=folder / "v.mp4", voice="v.wav", background="b.wav")

    monkeypatch.setattr(studio, "plan", plan)
    monkeypatch.setattr(studio.director, "from_llm", from_llm)
    monkeypatch.setattr(voice, "measure", lambda lines, **k: [
        SimpleNamespace(seconds=1.5) for _ in lines])
    monkeypatch.setattr(pipeline, "build", build)
    monkeypatch.setattr(quality, "inspect", lambda video, *a, **k: QualityReport(
        video=str(video), sha256="0" * 64))
    monkeypatch.setattr(llm, "settings_for", lambda role: {"llm_provider": "ollama"})
    return calls


def test_a_request_becomes_videos_that_still_need_a_reviewer(world, tmp_path):
    request = CreativeRequest(topic="Đại dương", count=2, duration=10)
    result = studio.make(request, tmp_path / "out")
    assert [v.storyboard.id for v in result.videos] == ["one", "two"]
    assert not any(v.quality.passed for v in result.videos)
    seeds = [v.storyboard.seed for v in result.videos]
    assert seeds[0] != seeds[1]
    assert [f.id for f in world.options["facts"]] == ["f1"]
    assert world.options["speech"] == {"b1": 1.5, "b2": 1.5}
    assert world.build == [("one", 100, "high"), ("two", 100, "high")]
    assert load(CreativeResult, tmp_path / "out" / "result.json").videos == result.videos


def test_running_again_keeps_finished_storyboards(world, tmp_path):
    request = CreativeRequest(topic="x", duration=10, quality="preview", aspect_ratio="16:9")
    first = studio.make(request, tmp_path / "out")
    assert first.videos[0].storyboard.width == 1920
    studio.make(request, tmp_path / "out")
    assert world.direct == 2
    assert {(s, q) for _, s, q in world.build} == {(50, "preview")}


def test_one_failure_does_not_stop_the_rest(world, tmp_path):
    world.fail.add("one")
    result = studio.make(CreativeRequest(topic="x", duration=10), tmp_path / "out")
    assert [v.storyboard.id for v in result.videos] == ["two"]
    errors = json.loads((tmp_path / "out" / "errors.json").read_text("utf-8"))
    assert "no usable storyboard" in errors["one"]


def test_storyboards_can_be_read_before_anything_is_rendered(world, tmp_path):
    request, out = CreativeRequest(topic="x", duration=10), tmp_path / "out"
    world.fail.add("two")
    written = studio.make(request, out, build=False)
    assert [(v.storyboard.id, v.video, v.error) for v in written.videos] == [("one", None, "")]
    assert (out / "one" / "directed.json").is_file() and (out / "errors.json").is_file()
    assert world.build == []
    world.fail.clear()
    studio.make(request, out)
    assert world.direct == 3  # the first storyboard was kept
    assert [name for name, *_ in world.build] == ["one", "two"]
    assert not (out / "errors.json").exists()


def test_a_paid_model_is_refused_before_planning(world, tmp_path, monkeypatch):
    monkeypatch.setattr(llm, "settings_for", lambda role: {"llm_provider": "openai"})
    with pytest.raises(llm.CostGuardError):
        studio.make(CreativeRequest(topic="x"), tmp_path / "out")
    assert world.plan == 0


def test_what_the_director_spends_is_remembered(world, tmp_path, monkeypatch):
    """Otherwise a second run would start its budget again."""
    from app.creative.planner.pipeline import folder

    monkeypatch.setattr(llm, "settings_for", lambda role: {"llm_provider": "openai", "openai_model_name": "m"})
    monkeypatch.setattr(llm, "transport", lambda *a: "Error: busy")
    monkeypatch.setattr(studio.director, "from_llm", lambda text, call, **k: call("p", {}))
    request = CreativeRequest(topic="x", duration=10, allow_paid_api=True, budget_usd=0.1,
                              prices={"openai/m": (1, 10)})
    result = studio.make(request, tmp_path / "out")
    errors = json.loads((tmp_path / "out" / "errors.json").read_text("utf-8"))
    assert "busy" in errors["one"] and "budget_usd" in errors["two"]
    assert not result.videos and [c.stage for c in result.costs] == ["director"]
    assert json.loads((folder(request) / "costs.json").read_text("utf-8"))[0]["usd"] > 0


def test_every_music_choice_exists():
    from app.creative.contracts import Format
    from app.creative.sound.music import MOODS

    assert set(studio.MOODS.values()) <= set(MOODS)
    assert set(studio.MOODS) <= {f.value for f in Format}
    assert kits.available()
