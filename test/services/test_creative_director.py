import ast
import json
import math
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from pydantic import BaseModel, ConfigDict, Field

from app.creative import kits
from app.creative.blender import motionlib as ml
from app.creative.contracts import Beat, Script, Storyboard
from app.creative.blender import camera
from app.creative.director import characters, storyboard, timing

# --- motionlib


def test_motionlib_imports_only_math_and_numpy():
    tree = ast.parse(Path(ml.__file__).read_text("utf-8"))
    names = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    assert names == {"math", "numpy"}
    assert not any(isinstance(n, ast.ImportFrom) for n in ast.walk(tree))


@pytest.mark.parametrize("name", ml.EASES)
def test_ease_ends_and_continuity(name):
    assert ml.ease(name, 0) == ml.ease(name, -1) == 0
    assert ml.ease(name, 1) == ml.ease(name, 2) == 1
    values = [ml.ease(name, k / 2000) for k in range(2001)]
    assert max(abs(b - a) for a, b in zip(values, values[1:])) < 0.006


def test_ease_shapes():
    grid = [k / 200 for k in range(201)]
    assert min(ml.ease("anticipate", u) for u in grid) < -0.05
    assert max(ml.ease("overshoot", u) for u in grid) > 1.05
    settle = [ml.ease("settle", u) for u in grid]
    assert max(settle) > 1.02
    assert abs(settle[-1] - settle[-2]) < 1e-3 and abs(settle[1]) < 0.02
    with pytest.raises(ValueError):
        ml.ease("bounce", 0.5)


def test_keyed_holds_and_uses_the_arriving_ease():
    keys = [(1, (0, 0)), (2, (10, 20), "linear"), (3, (0, 0))]
    assert ml.keyed(0, keys).tolist() == [0, 0]
    assert ml.keyed(1.25, keys).tolist() == [2.5, 5]
    assert ml.keyed(2, keys).tolist() == [10, 20]
    assert ml.keyed(9, keys).tolist() == [0, 0]
    assert isinstance(ml.keyed(0.5, [(0, 1), (1, 2)]), float)
    with pytest.raises(ValueError):
        ml.keyed(0, [(1, 0), (1, 2)])


def test_spline_hits_points_with_continuous_velocity():
    keys = [(0, (0, 0, 0)), (1, (2, 1, 0)), (1.5, (3, 0, 1)), (4, (0, 0, 5))]
    for t, point in keys:
        assert np.allclose(ml.spline(t, keys), point)
    for t in (1, 1.5):
        gap = ml.spline_tangent(t - 1e-7, keys) - ml.spline_tangent(t + 1e-7, keys)
        assert np.linalg.norm(gap) < 1e-4
    for t in (0.3, 1.2, 3.1):
        slope = (ml.spline(t + 1e-5, keys) - ml.spline(t - 1e-5, keys)) / 2e-5
        assert np.allclose(slope, ml.spline_tangent(t, keys), atol=1e-4)
    assert np.allclose(ml.spline_tangent(9, keys), ml.spline_tangent(4, keys))


@pytest.mark.parametrize("damping", [0.0, 0.3, 1.0, 2.0])
def test_spring_solves_its_equation(damping):
    def x(t):
        return ml.spring(t, 0, 1, 0.5, 1.5, damping)

    assert x(0.5) == 0 and abs(x(0.5 + 1e-6)) < 1e-6
    w, t, h = 2 * math.pi * 1.5, 0.8, 1e-4
    speed = (x(t + h) - x(t - h)) / (2 * h)
    force = (x(t + h) - 2 * x(t) + x(t - h)) / h**2
    assert force + 2 * damping * w * speed + w * w * (x(t) - 1) == pytest.approx(0, abs=1e-3)
    if damping:
        assert x(30) == pytest.approx(1, abs=1e-6)


def test_drag_lags_a_ramp_and_never_looks_ahead():
    assert ml.drag(lambda t: 3 * t, 2, 0.4) == pytest.approx(3 * 1.6)
    assert ml.drag(lambda t: float(t > 2), 2, 0.3, 5) == 0
    assert ml.drag(lambda t: (t, 1), 2, 0.5, 0.1) == pytest.approx([1.5, 1])


def test_noise_is_smooth_bounded_seeded_and_order_free():
    times = [k / 100 for k in range(-500, 3000)]
    values = [ml.noise(t, 5, 2, 3) for t in times]
    assert max(map(abs, values)) <= 1 and max(values) - min(values) > 0.8
    assert max(abs(b - a) for a, b in zip(values, values[1:])) < 0.12
    assert [ml.noise(t, 5, 2, 3) for t in reversed(times)] == values[::-1]
    assert values[:50] != [ml.noise(t, 6, 2, 3) for t in times[:50]]
    assert np.abs([ml.handheld(t, 1, 0.05) for t in times[::40]]).max() <= 0.05


def test_impact_envelope():
    assert ml.impact(0.9, 1) == ml.impact(1, 1) == 0
    assert ml.impact(1.001, 1) < 0.1
    assert ml.impact(1.05, 1, 2) > 1.5 > ml.impact(2, 1, 2) > 0


def test_look_at_is_a_blender_camera_rotation():
    for eye in [(0, -5, 0), (3, 2, 4), (0, 0, 9), (0, 0, -9)]:
        rotation = ml.look_at(eye, (0, 0, 0), roll=0.3)
        assert np.allclose(rotation.T @ rotation, np.eye(3))
        assert np.linalg.det(rotation) == pytest.approx(1)
        assert np.allclose(-rotation[:, 2], -np.array(eye) / np.linalg.norm(eye))
    level = ml.look_at((0, -5, 0), (0, 0, 0))
    assert np.allclose(level[:, 0], (1, 0, 0)) and np.allclose(level[:, 1], (0, 0, 1))


def test_swim_grows_to_the_tail_and_travels_backwards():
    times = np.linspace(0, 1, 200)
    assert max(ml.swim(0, t) for t in times) < 0.03
    assert max(ml.swim(1, t) for t in times) > 0.11
    # The same phase appears further back a little later.
    assert ml.swim(0.6, 0.1, amp_head=0.1, amp_tail=0.1) == pytest.approx(
        ml.swim(0.7, 0.2, amp_head=0.1, amp_tail=0.1))
    s = np.linspace(0.1, 0.9, 9)
    slope = (ml.swim(s + 1e-6, 0.3) - ml.swim(s - 1e-6, 0.3)) / 2e-6
    assert np.allclose(np.arctan(slope), ml.swim_angle(s, 0.3), atol=1e-6)
    assert isinstance(ml.swim(0.5, 0.3), float)


# --- camera


def cam(**changes):
    return {"size": "medium", "angle": "eye", "move": "static", "lens_mm": 35,
            "reason": "test", **changes}


MOVES = ("static", "dolly_in", "dolly_out", "track", "orbit", "crane", "parallax",
         "follow", "rack_focus")


@pytest.mark.parametrize("move", MOVES)
@pytest.mark.parametrize("size", ["establishing", "wide", "medium", "close_up"])
@pytest.mark.parametrize("angle", list(camera.ELEVATION))
def test_every_move_keeps_the_subject_in_the_safe_area(move, size, angle):
    path = camera.rig(cam(move=move, size=size, angle=angle), 4, (1, 2, 3), 0.7)
    json.dumps(path)
    for t in np.linspace(0, 4, 9):
        left, top, right, bottom = camera.subject_box(path, t, (1, 2, 3), 0.7)
        assert left >= 0 and top >= 0, (move, t)
        assert camera.in_safe_area(right, bottom), (move, t, right, bottom)


@pytest.mark.parametrize("lens", [24, 35, 85])
@pytest.mark.parametrize("aspect", [9 / 16, 16 / 9])
def test_subject_fills_the_stated_share(lens, aspect):
    path = camera.rig(cam(lens_mm=lens), 2, radius=3, fill=0.5, aspect=aspect)
    left, top, right, bottom = camera.subject_box(path, 1, (0, 0, 0), 3)
    assert (right - left if aspect < 1 else bottom - top) == pytest.approx(0.5, rel=0.05)


def test_moves_move_and_dolly_ends_on_the_framing():
    for move in set(MOVES) - {"static", "follow", "rack_focus"}:
        path = camera.rig(cam(move=move), 3)
        assert np.linalg.norm(ml.spline(0, path["eye"]) - ml.spline(3, path["eye"])) > 0.3
    still = camera.rig(cam(), 3)
    assert np.allclose(ml.spline(3, camera.rig(cam(move="dolly_in"), 3)["eye"]),
                       ml.spline(0, still["eye"]))


def test_follow_stays_behind_and_rack_focus_lands_on_the_subject():
    keys = [(0, (0, 0, 0)), (2, (4, 0, 0)), (4, (8, 0, 0))]
    path = camera.rig(cam(move="follow"), 4, keys, 0.5)
    for t in (0.5, 2, 3.5):
        x, y, _ = ml.project(path, t, ml.spline(t, keys))
        assert ml.camera_at(path, t)[0][0] < ml.spline(t, keys)[0]
        assert camera.in_safe_area(x, y)
    rack = camera.rig(cam(move="rack_focus"), 2)
    assert rack["focus"][0][1] < rack["focus"][-1][1]
    assert rack["focus"][-1][1] == pytest.approx(
        np.linalg.norm(ml.spline(2, rack["eye"])))
    low = camera.rig(cam(angle="low"), 2, floor=0.2)
    assert min(k[1][2] for k in low["eye"]) >= 0.2


# --- timing

SPEECH = [("a", "hook", 2.0), ("b", "setup", 3.4), ("c", "build", 3.4),
          ("d", "build", 3.4), ("e", "turn", 0), ("f", "reveal", 3.0),
          ("g", "payoff", 2.5)]


@pytest.mark.parametrize("duration", [21, 25, 30, 45])
@pytest.mark.parametrize("fps", [24, 30])
def test_timing_fits_speech_and_total_and_varies(duration, fps):
    result = timing.allocate(SPEECH, duration, fps)
    assert result.fits
    assert abs(result.total - duration) <= duration * 0.1 + 1e-6
    for slot in result.slots:
        assert slot.duration >= slot.speech + 0.1
        assert slot.duration * fps == pytest.approx(round(slot.duration * fps))
        assert slot.start * fps == pytest.approx(round(slot.start * fps))
    lengths = [s.duration for s in result.slots]
    if duration >= 25:
        assert min(abs(a - b) for a, b in zip(lengths, lengths[1:])) > 0.2


def test_timing_reports_speech_that_cannot_fit():
    result = timing.allocate(SPEECH, 15)
    assert not result.fits
    assert "Cut about" in result.issues[0].fix
    with pytest.raises(ValueError):
        timing.allocate([("a", "hook", float("nan"))], 10)


# --- characters and storyboard


class Params(BaseModel):
    model_config = ConfigDict(extra="forbid")
    depth: float = Field(1, ge=0, le=10)
    body: str = "teal"


@pytest.fixture(autouse=True)
def fake_kit(monkeypatch):
    module = SimpleNamespace(SUMMARY="A tank.", METHOD="blender", ASSETS=(), Params=Params)

    def kit(name):
        if name != "tank":
            raise ValueError(f"Unknown kit {name!r}")
        return module

    monkeypatch.setattr(kits, "kit", kit)
    monkeypatch.setattr(kits, "available", lambda: {"tank": module})


def hero(**changes):
    return {
        "id": "mira", "name": "Mira", "role": "diver", "appearance": "small round diver",
        "proportions": "head one third of height", "face": "two dot eyes, no nose",
        "costume": "yellow suit and black boots", "accessories": ["red scarf"],
        "palette": ["#ffcc00", "#111111"], "style": "flat toy", "personality": "curious",
        "expressions": {"calm": "flat mouth"}, "poses": {"dive": "arms ahead"},
        "locomotion": "slow frog kicks", "kit_params": {"body": "yellow"}, **changes,
    }


def shot(ident, size="wide", **changes):
    data = {
        "id": ident, "duration": 3, "purpose": "hook", "visual": "Mira dives past a wreck",
        "subject": "Mira", "environment": "deep blue ocean trench",
        "composition": "subject upper left", "character_ids": ["mira"], "pose": "dive",
        "action": "Mira kicks down to the right", "lighting": "dim", "color": "teal",
        "camera": cam(size=size), "foreground": "drifting plankton",
        "background": "trench wall", "method": "blender", "kit": "tank",
        "params": {"body": "yellow"},
    }
    return {**data, **changes}


def board(*shots, **changes):
    return Storyboard.model_validate({
        "id": "b", "title": "T", "language": "en", "format": "cinematic_journey",
        "characters": [hero()], "shots": list(shots), **changes,
    })


def found(result, text):
    return [i for i in result if text in i.problem]


def test_clean_board_has_no_issues():
    assert storyboard.check(board(shot("s1"), shot("s2", "medium", duration=4))) == []


@pytest.mark.parametrize("changes, text", [
    ({"params": {"body": "yellow", "depth": 99}}, "depth"),
    ({"kit": "nope"}, "Unknown kit"),
    ({"method": "motion2d"}, "kit tank is"),
    ({"camera": cam(move="dolly_in", reason="cinematic look")}, "no real reason"),
    ({"duration": 5, "action": "The camera slowly zooms in"}, "no action"),
    ({"duration": 5, "action": "Mira stands still"}, "no action"),
    ({"duration": 5, "action": "Mira đứng yên, máy quay tiến lại gần"}, "no action"),
    ({"action": "Mira stands still, then dives"}, "first second"),
    ({"action": "After 2 seconds, Mira dives"}, "first second"),
    ({"narration": "one two three four five six seven eight nine ten eleven twelve"},
     "of speech"),
    ({"sounds": [{"at": 3.5, "sound": "splash"}]}, "Sound splash starts"),
    ({"sounds": [{"at": 2.5, "sound": "splash", "duration": 2}]}, "runs past"),
    ({"hud": [{"kind": "counter", "values": [(0, 1), (6, 2)]}]}, "timed past"),
    ({"hud": [{"kind": "label", "text": "x", "y": 0.9}]}, "platform buttons"),
    ({"foreground": "", "background": "none"}, "foreground or background"),
    ({"params": {"body": "pink"}}, "always has"),
    ({"visual": "Mira in a blue scarf"}, "scarf is blue"),
    ({"action": "Mira swims without her scarf"}, "missing the red scarf"),
    ({"pose": "cartwheel"}, "not in Mira's bible"),
    ({"character_ids": []}, "not in character_ids"),
])
def test_check_catches(changes, text):
    assert found(storyboard.check(board(shot("s1", **changes))), text)


def test_moving_subjects_are_not_called_still():
    for action in ("Mira is still swimming", "The camera follows as Mira sinks",
                   "Cá bơi nhanh qua rạn san hô"):
        result = storyboard.check(board(shot("s1", duration=5, action=action)))
        assert not found(result, "no action") and not found(result, "first second")


def test_stated_changes_are_allowed():
    made = board(shot("s1", visual="Mira in a blue scarf",
                      continuity=["She swapped to a blue scarf"]))
    assert not characters.continuity(made)


def test_check_catches_pairs():
    result = storyboard.check(board(
        shot("s1"), shot("s2", action="Mira kicks to the left")))
    assert found(result, "Same size") and found(result, "reverses")
    turned = board(shot("s1"), shot("s2", action="Mira turns and kicks to the left"))
    assert not found(storyboard.check(turned), "reverses")


def test_check_loop_speech_and_equal_lengths():
    far = shot("s4", environment="sunny desert dunes")
    shots = [shot("s1"), shot("s2", "medium"), shot("s3"), far]
    result = storyboard.check(board(*shots, loop=True), {"s1": 9})
    assert found(result, "does not lead into s1") and found(result, "same length")
    result = storyboard.check(board(
        shot("s1", narration="Hi"), shot("s2", "medium"), loop=True), {"s1": 9})
    assert not found(result, "loops")
    assert found(result, "9.0 s of speech")[0].severity == "blocker"


def test_character_build_rejects_contradictions():
    assert characters.build(**hero()).id == "mira"
    with pytest.raises(ValueError, match="scarf"):
        characters.build(**hero(costume="blue scarf"))
    assert characters.coloured("khăn đỏ, mũ màu xanh lá") == {
        "khăn": {"red"}, "mũ": {"green"}}


SCRIPT = Script(
    idea_id="i", language="en", title="Dive", structure="curiosity_gap",
    hooks=["a", "b", "c"], beats=[
        Beat(id="b1", purpose="hook", narration="How deep is it?", visual_intent="dive"),
        Beat(id="b2", purpose="reveal", narration="Deeper than Everest is tall.",
             visual_intent="trench"),
    ],
)


def answer(slots, **changes):
    shots = []
    for ident, beat, slot, size in zip(
        ("s1", "s2"), SCRIPT.beats, slots.slots, ("wide", "medium")
    ):
        item = shot(ident, size, narration=beat.narration, transition="cut", music_cue="",
                    sounds=[], hud=[], continuity=[], fact_ids=[], **changes)
        for key in ("duration", "method", "params"):
            item.pop(key)
        shots.append({**item, "beat_id": beat.id, "seconds": round(slot.duration, 1),
                      "params_json": '{"depth": 2}'})
    return {"characters": [], "shots": shots}


def test_from_llm_revises_until_clean():
    speech = {"b1": 1.2, "b2": 2.0}
    slots = timing.from_script(SCRIPT, speech, 10)
    replies = ["not json", answer(slots, action="Mira stands still"),
               json.dumps(answer(slots))]
    asked = []

    def transport(text, schema):
        asked.append(text)
        return replies[len(asked) - 1]

    made, issues = storyboard.from_llm(
        SCRIPT, transport, id="b", format="cinematic_journey", duration=10,
        speech=speech, characters=[characters.build(**hero())], seed=7)
    assert issues == [] and len(asked) == 3
    assert "first second" in asked[2] and "A tank." in asked[0]
    assert made.seed == 7 and made.shots[0].params == {"depth": 2, "body": "yellow"}
    assert sum(s.duration for s in made.shots) == pytest.approx(slots.total)
    assert made.shots[1].start == pytest.approx(slots.slots[1].start)

    def altered(text, schema):
        reply = answer(slots)
        reply["shots"][0]["narration"] = "Something else"
        return reply

    with pytest.raises(ValueError, match="narration differs"):
        storyboard.from_llm(SCRIPT, altered, id="b", format="cinematic_journey",
                            duration=10, speech=speech)
    with pytest.raises(ValueError, match="Cut about"):
        storyboard.from_llm(SCRIPT, altered, id="b", format="cinematic_journey",
                            duration=10, speech={"b1": 9, "b2": 9})


def test_llm_schema_is_strict():
    def walk(node):
        if isinstance(node, dict):
            if node.get("type") == "object":
                assert node["additionalProperties"] is False
                assert set(node["required"]) == set(node["properties"])
            assert "default" not in node and "prefixItems" not in node
            for child in node.values():
                walk(child)
        elif isinstance(node, list):
            for child in node:
                walk(child)

    walk(storyboard.schema())


def test_retime_follows_the_recorded_voice():
    made = board(shot("s1", narration="Hi"), shot("s2", "medium"))
    result, plan = timing.retime(made, {"s1": "hook"}, {"s1": 4.0}, 10)
    assert plan.fits and result.shots[0].duration >= 4.1
    assert result.shots[1].start == pytest.approx(result.shots[0].duration)
    with pytest.raises(ValueError, match="s1"):
        timing.retime(made, {}, {}, 10)
