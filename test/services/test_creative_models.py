"""Library of 3D models, how their gait is read, and the stage they act on. No Blender."""

import hashlib
import io
import json
import math
import struct

import numpy as np
import pytest

from app.creative import kits, models, pipeline
from app.creative.blender import gait
from app.creative.contracts import Storyboard
from app.creative.director import trial


def glb(names=("Armature|Cat_Walk", "Armature|Cat_Idle", "Armature|Cat_Death"), **change):
    """A box with one-second animations of its node, as small as a valid file gets."""
    corners = np.array([(x, y, z) for x in (0, 1) for y in (0, 1) for z in (0, 1)], np.float32)
    faces = np.array([0, 1, 3, 0, 3, 2, 4, 6, 7, 4, 7, 5, 0, 4, 5, 0, 5, 1, 2, 3, 7, 2, 7, 6,
                      0, 2, 6, 0, 6, 4, 1, 5, 7, 1, 7, 3], np.uint16)
    times = np.array([0, 1], np.float32)
    moves = np.array([(0, 0, 0), (0, 0.2, 0)], np.float32)
    parts, views, body = [corners, faces, times, moves], [], b""
    for part in parts:
        views.append({"buffer": 0, "byteOffset": len(body), "byteLength": part.nbytes})
        body += part.tobytes() + b"\0" * (-part.nbytes % 4)
    doc = {
        "asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0]}],
        "nodes": [{"mesh": 0, "name": "box"}],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0}, "indices": 1}]}],
        "buffers": [{"byteLength": len(body)}], "bufferViews": views,
        "accessors": [
            {"bufferView": 0, "componentType": 5126, "count": 8, "type": "VEC3", "min": [0, 0, 0], "max": [1, 1, 1]},
            {"bufferView": 1, "componentType": 5123, "count": 36, "type": "SCALAR"},
            {"bufferView": 2, "componentType": 5126, "count": 2, "type": "SCALAR", "min": [0], "max": [1]},
            {"bufferView": 3, "componentType": 5126, "count": 2, "type": "VEC3"},
        ],
        "animations": [{"name": n, "samplers": [{"input": 2, "output": 3}],
                        "channels": [{"sampler": 0, "target": {"node": 0, "path": "translation"}}]} for n in names],
        **change,
    }
    text = json.dumps(doc).encode()
    text += b" " * (-len(text) % 4)
    return (struct.pack("<4sII", b"glTF", 2, 12 + 8 + len(text) + 8 + len(body))
            + struct.pack("<II", len(text), 0x4E4F534A) + text
            + struct.pack("<II", len(body), 0x004E4942) + body)


@pytest.fixture
def library(tmp_path, monkeypatch):
    monkeypatch.setattr(models, "LIBRARY", tmp_path / "models")
    return tmp_path


# The library


def test_a_file_is_stored_under_its_content_and_read_back(library):
    entry = models.add(glb(), "Mèo Đen", "CC0", height=0.3)
    assert entry.id == "meo_den"
    assert [a.name for a in entry.actions] == ["walk", "idle", "death"]
    assert entry.actions[0].track == "Armature|Cat_Walk"
    assert (entry.triangles, entry.actions[0].seconds, entry.skinned) == (12, 1.0, False)
    assert models.get("meo_den") == entry and entry.path.read_bytes() == glb()
    # Another file under the same id replaces the old one, and its path changes with it.
    again = models.add(glb(("Run",)), "Mèo Đen", "own")
    assert again.path != entry.path and not entry.path.exists()
    assert models.change("meo_den", height=0.4).height == 0.4
    models.remove("meo_den")
    assert models.entries() == {}
    with pytest.raises(models.ModelError):
        models.get("meo_den")
    with pytest.raises(ValueError):
        models.get("../meo_den")


@pytest.mark.parametrize("data,word", [
    (b"solid cube", "không phải file .glb"),
    (glb()[:200], "thiếu dữ liệu"),
    (glb(meshes=[]), "không có hình khối"),
    (glb(meshes=[{"primitives": [{"attributes": {"POSITION": 9}}]}]), "hỏng"),
    (glb(extensionsRequired=["EXT_meshopt_compression"]), "EXT_meshopt_compression"),
    (glb(images=[{"uri": "../../secret.png"}]), "bên ngoài"),
    (glb(animations=[{"samplers": [{"input": 0}]}]), None),
])
def test_unusable_files_are_refused_in_plain_words(library, data, word):
    if word is None:  # an unnamed action still gets a name
        assert models.inspect(data)["actions"][0].name == "action_1"
        return
    with pytest.raises(models.ModelError, match=word):
        models.add(data, "x", "CC0")
    assert models.entries() == {}


def test_attribution_is_required_and_reaches_the_credits(library):
    with pytest.raises(models.ModelError, match="tác giả"):
        models.add(glb(), "Cáo", "CC-BY")
    models.add(glb(), "Cáo", "CC-BY", author="Lan", source="https://example.org/fox")
    board = trial.board(models.get("cao"))
    assert "Lan" in pipeline.credits(board)[0]
    models.add(glb(), "Cáo", "own")
    assert pipeline.credits(trial.board(models.get("cao"))) == []


def test_action_names_lose_only_what_all_share():
    assert models.action_names(["Armature|TRex_Run", "Armature|TRex_Idle"]) == ["run", "idle"]
    assert models.action_names(["Walk", "Walk", "WalkJump"]) == ["walk", "walk_2", "walkjump"]
    assert models.action_names(["Take 001"]) == ["take_001"]


# The kit


def stage(**params):
    actor = {"id": "a", "model": "cao", "path": [{"t": 0, "at": [0, 0, 0]}], **params.pop("actor", {})}
    return kits.kit("model_stage").Params.model_validate({"actors": [actor], **params}).model_dump(mode="json")


def test_missing_models_and_actions_stop_the_build(library):
    check = kits.kit("model_stage").check
    assert "cao" in check(stage())[0]
    models.add(glb(), "Cáo", "own")
    assert check(stage()) == []
    assert "fly" in check(stage(actor={"moves": [{"t": 0, "action": "fly"}]}))[0]
    board = trial.board(models.get("cao"))
    assert pipeline.check(board) == []
    models.remove("cao")
    assert "cao" in pipeline.check(board)[0]


def test_the_planner_sees_the_library_and_nothing_without_one(library):
    assert "model_stage" not in kits.offered() and "abyss" in kits.offered()
    models.add(glb(), "Cáo", "own", height=0.6)
    text = kits.offered()["model_stage"]
    assert "cao (Cáo, 0.6 m tall; actions: walk, idle, death)" in text


@pytest.mark.parametrize("bad", [
    {"follow": "a"}, {"focus": "b"}, {"actor": {"path": []}},
    {"actor": {"path": [{"t": 1, "at": [0, 0, 0]}, {"t": 0, "at": [1, 0, 0]}]}},
    {"camera": [{"t": 0, "at": [0, 0, 0], "look": [0, 0, 0]}]},
])
def test_senseless_stages_are_refused(bad):
    with pytest.raises(ValueError):
        stage(**bad)


@pytest.mark.parametrize("names", [
    ("Run", "Idle", "Attack", "Walk"), ("Walk",), ("Idle",), ("Dance", "Idle"), (),
])
def test_a_trial_fits_whatever_actions_a_model_has(library, names):
    entry = models.add(glb(names), "Con vật", "own", height=2.5)
    board = trial.board(entry, "jungle", "storm")
    assert isinstance(board, Storyboard) and pipeline.check(board) == []
    assert 5 < board.frames()[-1][1] / board.fps < 16
    # A pointer needs a place to point at, and that differs from model to model.
    texts = [h for shot in board.shots for h in shot.hud]
    assert "Cao 2,5 m" in [h.text for h in texts] and all(h.kind == "title" for h in texts)
    path = trial.save(library, entry.id, "desert", "golden")
    assert path.name == "directed.json"
    assert Storyboard.model_validate_json(path.read_text("utf-8")).id == path.parent.name


# Reading a walk


def walker(reach=1.0, steps=32, hold=0.0, toward=-1, feet=((-0.2, 0.0), (0.2, 0.5))):
    """Points of a body on two feet that stand for more than half the cycle."""
    sole = np.array([(x, y, 0) for x in (-0.05, 0.05) for y in (-0.1, 0.0, 0.1)])
    body = np.array([(x, y, z) for x in (-0.3, 0.3) for y in (-0.5, 0.5) for z in (0.6, 1.0)])
    shots = []
    for k in range(steps + 1):
        u = min(1.0, (k / steps) / (1 - hold))
        points = [body]
        for side, phase in feet:
            p = (u + phase) % 1.0
            if p < 0.5:  # on the ground, sliding back under the body
                y, z = toward * (0.25 - p) * reach, 0.0
            else:  # in the air, swinging forward
                y, z = toward * (p - 0.75) * reach, 0.15 * math.sin(math.pi * (p - 0.5) * 2)
            points.append(sole + [side, y, z])
        shots.append(np.concatenate(points))
    return np.array(shots)


def test_speed_and_front_come_from_the_standing_foot():
    found = gait.cycle(walker(reach=1.2), 1.0)
    assert np.allclose(found.travel, (0, -1.2), atol=0.12)
    assert gait.front(found.travel) == -90
    assert gait.front(gait.cycle(walker(toward=1), 1.0).travel) == 90
    assert len(found.landings) == 2 and {x > 0 for _, x, _ in found.landings} == {True, False}


def test_a_pause_between_strides_stops_the_body():
    course = gait.cycle(walker(hold=0.5), 1.0).course
    assert course[len(course) // 2] > 0.93


def test_standing_and_root_motion():
    still = np.repeat(walker()[:1], 33, 0)
    assert gait.cycle(still, 1.0).travel is None
    forward = still + np.linspace(0, 1, 33)[:, None, None] * [0, -2.0, 0]
    found = gait.cycle(forward, 1.0)
    assert np.allclose(found.drift, (0, -2)) and np.allclose(found.travel, (0, -2))


# Playing it


CLIPS = {"idle": gait.Clip("idle", 2.0), "walk": gait.Clip("walk", 1.0, 1.5),
         "run": gait.Clip("run", 0.6, 3.0), "attack": gait.Clip("attack", 1.2), "death": gait.Clip("death", 1.0)}


def track(*points, seconds=6, **more):
    return gait.Track([{"t": t, "at": p} for t, p in points], seconds, **more)


def test_an_animal_chooses_its_gait_by_pace():
    assert gait.choose(CLIPS, 0) == "idle"
    assert gait.choose(CLIPS, 1.3) == "walk"
    assert gait.choose(CLIPS, 5.5) == "run"
    assert gait.choose({}, 1) is None
    path = track((0, (0, 0, 0)), (3, (4.5, 0, 0)), (6, (4.5, 0, 0)))
    line = gait.Timeline(CLIPS, path, [], 6)
    assert line(1.0)[0][0] == "walk" and line(5.0)[0][0] == "idle"


def test_the_feet_cover_exactly_the_path():
    path = track((0, (0, 0, 0)), (6, (12, 0, 0)))
    line = gait.Timeline(CLIPS, path, [{"t": 0, "action": "walk", "speed": None, "hold": None, "repeat": None}], 6)
    table = line.parts[0][3]
    one, two = np.searchsorted(line.t, (1.0, 5.0))
    walked = (table[two] - table[one]) * CLIPS["walk"].reach
    assert walked == pytest.approx(path(5.0)[0][0] - path(1.0)[0][0], rel=0.02)


def test_single_actions_end_and_a_death_lasts():
    path = track((0, (0, 0, 0)))
    move = {"speed": None, "hold": None, "repeat": None}
    line = gait.Timeline(CLIPS, path, [{"t": 1, "action": "attack", **move}], 6)
    assert line(0.5)[0][0] == "idle" and line(1.8)[0][0] == "attack" and line(4)[0][0] == "idle"
    line = gait.Timeline(CLIPS, path, [{"t": 1, "action": "death", **move}], 6)
    assert line(5.5) == [("death", 1.0, 1.0)]
    # Any moment is a function of the time alone, and the weights always add up.
    for t in np.linspace(0, 6, 50):
        assert sum(w for *_, w in line(t)) == pytest.approx(1)


def test_own_pace_ignores_the_given_times():
    path = [{"t": 0, "at": [0, 0, 0]}, {"t": 60, "at": [15, 0, 0]}]
    move = [{"t": 0, "action": "run"}]
    assert gait.own_pace(path, CLIPS, move)[-1]["t"] == pytest.approx(3.0)
    assert gait.own_pace(path, CLIPS, [])[-1]["t"] == pytest.approx(10.0)
    assert gait.own_pace(path, {"idle": CLIPS["idle"]}, []) == path


def test_headings_follow_the_path_then_the_cue():
    path = track((0, (0, 0, 0)), (3, (0, 6, 0)), facing=[{"t": 4, "heading": -90}])
    assert math.degrees(path(1.5)[1]) == pytest.approx(90, abs=1)
    assert math.degrees(path(5)[1]) % 360 == pytest.approx(270, abs=1)


def test_a_herd_keeps_its_distance():
    places = gait.herd(6, (20, 20), np.array([3.0, 3.0]), np.random.default_rng(1))
    gaps = [np.linalg.norm(a - b) for i, a in enumerate(places) for b in places[:i]]
    assert len(places) == 6 and tuple(places[0]) == (0, 0) and min(gaps) > 2.4


def test_heavy_feet_are_heard_once_per_landing():
    found = gait.footsteps([(1.0, 0.5), (1.05, 1.0), (0.2, 0.1), (2.0, 0.25), (5.0, 1.0)], 3.0)
    assert [(x["at"], x["gain_db"]) for x in found] == [(1.0, 0.0), (2.0, -12.0)]
    crowd = gait.footsteps([(k * 0.2, 0.3 + 0.01 * k) for k in range(40)], 9.0, most=10)
    assert len(crowd) == 10 and crowd == sorted(crowd, key=lambda x: x["at"])


def test_the_starter_set_is_checked_before_it_is_kept(library, monkeypatch):
    data, asked = glb(), []

    def answer(request, timeout):
        asked.append(request.full_url)
        return io.BytesIO(data)

    monkeypatch.setattr("urllib.request.urlopen", answer)
    with pytest.raises(models.ModelError):
        models.starter()
    assert models.entries() == {}
    good = hashlib.sha256(data).hexdigest()
    monkeypatch.setattr(models, "STARTER", [(*x[:5], good) for x in models.STARTER[:2]])
    assert [e.id for e in models.starter()] == ["trex", "raptor"]
    asked.clear()
    assert models.starter() == [] and asked == []


def test_lightning_strikes_stay_slow_enough_to_be_safe(library):
    actor = {"id": "a", "model": "cat", "path": [{"t": 0, "at": [0, 0, 0]}]}
    stage = kits.kit("model_stage").Params
    assert stage(actors=[actor], lightning=[0.2, 1.5]).lightning == [0.2, 1.5]
    with pytest.raises(ValueError):
        stage(actors=[actor], lightning=[0.2, 0.5])
