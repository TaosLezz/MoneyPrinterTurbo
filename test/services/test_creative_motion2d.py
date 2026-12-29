import copy
import json
import math
from pathlib import Path

import numpy as np
import pytest
from pydantic import ValidationError

pytest.importorskip("skia")

from app.creative import kits  # noqa: E402
from app.creative.contracts import Storyboard, load  # noqa: E402
from app.creative.kits import infographic, stick_figure  # noqa: E402
from app.creative.motion2d import infographic as chart  # noqa: E402
from app.creative.motion2d import stick_figure as stage  # noqa: E402
from app.creative.motion2d.canvas import number, width, wrap  # noqa: E402
from app.creative.motion2d.rig import build_rigs, sole, two_bone  # noqa: E402
from app.creative.overlay import Overlay, group  # noqa: E402
from app.creative.render import context  # noqa: E402

EXAMPLES = Path(stick_figure.__file__).parents[1] / "examples" / "flat2d"
BOARDS = sorted(EXAMPLES.glob("*.json"))


def board(**changes):
    shot = {
        "id": "a", "duration": 4, "purpose": "x", "visual": "x", "subject": "x",
        "environment": "x", "composition": "x", "action": "x", "lighting": "x",
        "color": "x", "method": "motion2d", "kit": "stick_figure",
        "camera": {"size": "wide", "reason": "x"},
        "params": {"actors": [{"id": "a"}]},
    }
    shot.update(changes)
    return Storyboard.model_validate(
        {"id": "b", "title": "x", "language": "vi", "format": "infographic", "shots": [shot]}
    )


def words(sentence, step=0.25, start=0.0):
    out = []
    for k, w in enumerate(sentence.split()):
        out.append({"text": w, "start": start + k * step, "end": start + (k + 0.9) * step})
    return out


def texts(items):
    return [" ".join(w["text"] for w in items[a:b]) for a, b in group(items)]


# Overlay


def test_captions_cover_every_word_once_in_short_groups():
    items = words(
        "Ở độ sâu 10.935 mét, áp suất nghiền nát mọi thứ. Nhưng, ngay tại đây, "
        "vẫn có những sinh vật đang sống trong bóng tối tuyệt đối."
    )
    ranges = group(items)
    assert [i for a, b in ranges for i in range(a, b)] == list(range(len(items)))
    assert all(2 <= b - a <= 6 for a, b in ranges)
    assert any("10.935 mét," in t for t in texts(items))
    # A sentence never runs on into the next one.
    assert not any("." in t[:-1].replace("10.935", "") for t in texts(items))


@pytest.mark.parametrize("sentence, whole", [
    ("Cạnh nó, người thợ lặn chỉ nhỏ như một con cá con.", "như một con cá con."),
    ("Nếu Trái Đất chỉ bằng quả bóng đá, cả đại dương ấy còn mỏng hơn một tờ giấy.",
     "hơn một tờ giấy."),
    ("Đến sáu nghìn mét, biển chỉ còn là vài khe nứt.", "vài khe nứt."),
    ("Không phải mực khổng lồ: mười hai mét.", "Không phải mực khổng lồ:"),
    ("thì cả đại dương còn mỏng hơn một tờ giấy.", "còn mỏng hơn một tờ giấy."),
    ("Đổ đầy nước trở lại, rồi thả núi Everest xuống đây.", "núi Everest xuống đây."),
])
def test_captions_keep_a_noun_with_its_counter(sentence, whole):
    shown = texts(words(sentence))
    assert any(t.endswith(whole) for t in shown), shown
    assert not any(t.startswith(("ấy ", "này ", "con.")) for t in shown), shown


def test_numbers_and_names_stay_on_one_line():
    for sentence, whole in (
        ("Mới rút tám mươi mét,", "tám mươi mét,"),
        ("Từng có cá nhà táng lặn tới tận đây, để săn mực.", "cá nhà táng"),
    ):
        overlay = Overlay(board(), words(sentence))
        lines = {}
        for k, caption in enumerate(overlay.captions):
            for word, _, y, _ in caption["spots"]:
                lines.setdefault((k, y), []).append(word)
        lines = [" ".join(line) for line in lines.values()]
        assert any(whole in line for line in lines), lines


def test_a_caption_leaves_at_the_cut_and_can_stand_elsewhere():
    first = board(duration=1).shots[0]
    second = first.model_copy(update={"id": "b", "duration": 3, "caption_y": 0.5})
    both = board().model_copy(update={"shots": [first, second]})
    said = [{"text": "Trước.", "start": 0.5, "end": 0.9}, {"text": "Sau.", "start": 1.6, "end": 2.0}]
    before, after = Overlay(both, said).captions
    assert before["end"] == 1.0 and after["end"] == 2.4
    assert before["spots"][0][2] - after["spots"][0][2] > 0.1 * both.height


def test_no_word_stands_alone_on_a_line_of_a_longer_caption():
    for sentence in ("đầu người thợ lặn này.", "gần mười chín mét."):
        for caption in Overlay(board(), words(sentence)).captions:
            rows = {}
            for word, _, y, _ in caption["spots"]:
                rows.setdefault(y, []).append(word)
            assert len(rows) == 1 or min(map(len, rows.values())) > 1, rows


def test_captions_handle_no_words_and_one_word():
    assert group([]) == []
    assert group(words("Đi!")) == [(0, 1)]
    assert Overlay(board(), []).draw(0) is None


def test_overlay_is_premultiplied_and_inside_safe_margins():
    overlay = Overlay(board(), words("Ổ khoá Ễnh ương nghiêng ngả trường giang"))
    seen = 0
    for frame in range(0, 60, 6):
        layer = overlay.draw(frame)
        if layer is None:
            continue
        seen += 1
        assert layer.shape == (1920, 1080, 4) and layer.dtype == np.uint8
        assert (layer[..., :3] <= layer[..., 3:]).all()
        rows, columns = np.nonzero(layer[..., 3] > 200)
        if not len(rows):
            continue
        assert 0.62 * 1920 < rows.min() and rows.max() < 0.80 * 1920
        assert 0.06 * 1080 < columns.min() and columns.max() < 0.88 * 1080
    assert seen >= 9
    assert overlay.draw(119) is None


def test_long_words_shrink_to_fit():
    overlay = Overlay(board(), words("Nghiêngngảnghiêngngảnghiêngngả trườnggiangtrườnggiang"))
    for caption in overlay.captions:
        for _, x, _, w in caption["spots"]:
            assert x >= 0.12 * 1080 and x + w <= 0.88 * 1080


def test_counter_interpolates_and_uses_vietnamese_format():
    b = board(hud=[{"kind": "counter", "unit": "m", "values": [[0, 0], [2, 10935]]}])
    hud = b.shots[0].hud[0]
    assert Overlay.value(hud, 1) == pytest.approx(5467.5)
    assert Overlay.value(hud, 9) == 10935
    assert number(10935) == "10.935"
    assert number(-0.2) == "0"
    assert number(1234.5, 1) == "1.234,5"
    assert number(1234.5, 1, "en") == "1,234.5"
    assert Overlay(b, []).draw(30) is not None


@pytest.mark.parametrize("icon", ["ship", "mountain"])
def test_a_drawn_milestone_keeps_to_the_left_half(icon):
    hud = {"kind": "milestone", "text": "Xác tàu Titanic\n3.800 m", "icon": icon, "y": 0.6, "end": 2}
    layer = np.asarray(Overlay(board(hud=[hud]), []).draw(30))[..., 3]
    assert layer[:, : 540 + 20].max() > 200
    assert layer[:, 540 + 20 :].max() == 0


def test_a_counter_runs_on_through_a_cut():
    def two(second):
        b = board(hud=[{"kind": "counter", "text": "Sâu", "unit": "m", "values": [[0, 3], [2, 60]]}])
        shot = b.shots[0].model_dump()
        shot |= {"id": "next", "hud": [{"kind": "counter", "unit": "m", "values": [[0, 190]], **second}]}
        return Overlay(Storyboard.model_validate(b.model_dump() | {"shots": [b.shots[0].model_dump(), shot]}), [])

    joined = two({"text": "Sâu"})
    assert joined.carried == {(1, 0): 60}
    cut = joined.first[1]
    layer = np.asarray(joined.draw(cut))[..., 3]
    assert layer.max() > 250, "the number must not fade at the cut"
    assert not two({"text": "Cao"}).carried
    assert not two({"text": "Sâu", "start": 1}).carried


def test_labels_and_titles_stay_on_screen():
    for x in (0.0, 0.5, 1.0):
        for y in (0.0, 1.0):
            hud = [{"kind": k, "text": "Rãnh Mariana sâu nhất thế giới", "x": x, "y": y}
                   for k in ("label", "title")]
            layer = Overlay(board(hud=hud), []).draw(60)
            assert layer is not None


def test_a_label_follows_its_point():
    path = [[0.2, 0.3, 0.4], [1.0, 0.4, 0.5], [1.8, 0.6, 0.7]]
    hud = {"kind": "label", "text": "Cà Mau", "start": 0.2, "path": path}
    overlay = Overlay(board(hud=[hud]), [])
    for second, x, y in ((0.6, 0.35, 0.45), (1.4, 0.5, 0.6), (1.9, 0.6, 0.7)):
        layer = overlay.draw(round(second * overlay.board.fps)).astype(int)
        yellow = (layer[..., 0] > 200) & (layer[..., 2] < 90) & (layer[..., 3] > 200)
        rows, cols = np.nonzero(yellow)
        assert abs(cols.mean() / overlay.w - x) < 0.01 and abs(rows.mean() / overlay.h - y) < 0.01
    for bad in ({"path": path[::-1]}, {"kind": "title", "path": path}, {"path": [[0, 2, 0]]}):
        with pytest.raises(ValidationError):
            board(hud=[{**hud, **bad}])


def test_a_milestone_rises_and_leaves():
    hud = {"kind": "milestone", "text": "Xác tàu Titanic: 3.800 m", "start": 0.2, "end": 1.6, "y": 0.8}
    overlay = Overlay(board(hud=[hud]), [])
    rows = []
    for frame in (12, 24, 36):
        layer = overlay.draw(frame)[..., 3]
        rows.append(np.flatnonzero(layer.max(1) > 200).mean())
        assert np.flatnonzero(layer.max(0) > 40).max() < overlay.w * 0.97
    assert rows[0] > rows[1] > rows[2]
    assert overlay.draw(3) is None and overlay.draw(55) is None


def test_hud_respects_its_own_times():
    overlay = Overlay(board(hud=[{"kind": "title", "text": "Hi", "start": 1, "end": 2}]), [])
    assert overlay.draw(20) is None
    assert overlay.draw(45) is not None
    assert overlay.draw(61) is None


def test_wrap_leaves_no_lonely_word():
    rows = wrap("Nơi sâu nhất đại dương xanh", 40, width("Nơi sâu nhất đại dương", 40) + 1)
    assert len(rows) == 2 and " " in rows[-1]
    assert wrap("Rạn san hô\nkhi mặt trời lặn", 40, 900) == ["Rạn san hô", "khi mặt trời lặn"]


# Stick figure


def play(actions, env=None, **actor):
    return stick_figure.Params.model_validate(
        {
            "actors": [{"id": "a", **actor}],
            "timeline": [{"actor": "a", **a} for a in actions],
            "environment": env or {},
        }
    )


CRATE = {"props": [{"id": "box", "kind": "crate", "x": 160, "width": 70, "height": 70}]}
POOL = {"ground": [[-500, 0], [200, 0], [212, -160], [600, -160]], "water": -15}

ACTIONS = {
    "walk": (play([{"do": "walk", "to": 220, "duration": 2.4}]), 3),
    "back": (play([{"do": "walk", "to": -220, "duration": 2.4}]), 3),
    "run": (play([{"do": "run", "to": 700, "duration": 2.4}]), 3),
    "chain": (play([{"do": "walk", "to": 150}, {"do": "run", "to": 600},
                    {"do": "jump", "to": 760}, {"do": "run", "to": 1100}]), 6),
    "slope": (play([{"do": "walk", "to": 300, "duration": 3}],
                   {"ground": [[0, 0], [300, 60]]}), 3.5),
    "push": (play([{"do": "walk", "to": "box"}, {"do": "push", "to": 220, "target": "box"},
                   {"do": "pull", "to": 180, "target": "box"}], CRATE), 6),
    "climb": (play([{"do": "walk", "to": "box"}, {"do": "climb", "target": "box"},
                    {"do": "jump", "to": 300}, {"do": "land"}], CRATE), 6),
    "fall": (play([{"do": "fall"}, {"do": "land", "strength": 1}], height=200), 2),
    "stand": (play([{"do": "look", "target": [300, 200]}, {"do": "point", "target": [-200, 40]},
                    {"do": "cheer"}, {"do": "hit", "strength": 1}]), 6),
    "swim": (play([{"do": "run", "to": 180}, {"do": "jump", "to": 300}, {"do": "swim", "to": 480}],
                  POOL), 5),
}


@pytest.mark.parametrize("name", ACTIONS)
def test_joints_never_pop(name):
    params, seconds = ACTIONS[name]
    rig = build_rigs(params, 3)["a"]
    joints = []
    for k in range(int(seconds * 60)):
        p = rig.pose(k / 60)
        assert all(math.isfinite(v) for v in p.values())
        sx, sy = rig.shoulder(p)
        row = [p["x"], p["y"]]
        for i in (0, 1):
            knee, ankle = two_bone(p["x"], p["y"], p[f"fx{i}"], p[f"fy{i}"], 22.5, 21.5, p["dir"])
            elbow, hand = two_bone(sx, sy, p[f"hx{i}"], p[f"hy{i}"], 16.5, 16.5, -p["dir"])
            row += [*knee, *ankle, *elbow, *hand]
        joints.append(row)
    # The hips fall at most as fast as gravity allows over the drops staged here.
    hips = np.abs(np.diff(np.array(joints)[:, 1]))
    assert hips.max() < (14 if name in ("climb", "fall") else 8)
    steps = np.linalg.norm(np.diff(np.array(joints), axis=0).reshape(len(joints) - 1, -1, 2), axis=2)
    # A quarter of the body height in a sixtieth of a second would read as a jump cut.
    assert steps.max() < 26


@pytest.mark.parametrize("name", ["walk", "back", "run", "slope", "push", "chain"])
def test_planted_feet_do_not_slide(name):
    params, _ = ACTIONS[name]
    rig = build_rigs(params, 3)["a"]
    checked = 0
    for gait in {id(g): g for g in rig.gaits.values()}.values():
        for foot in (0, 1):
            for k in range(int((gait.t1 - gait.t0) * 60)):
                t = gait.t0 + k / 60
                c = gait.phase(t)
                x, _, pitch, weight = gait.foot(foot, c)
                if weight < 1:
                    continue
                contact = [x0 for land, lift, x0 in gait.contacts[foot] if land <= c <= lift]
                facing = gait.segments[-1].facing
                assert x - sole(pitch)[0] * facing == pytest.approx(contact[-1], abs=1e-6)
                checked += 1
    assert checked > 40


def test_legs_reach_planted_feet_while_walking():
    params, seconds = ACTIONS["walk"]
    rig = build_rigs(params, 3)["a"]
    for k in range(int(seconds * 30)):
        p = rig.pose(k / 30)
        for i in (0, 1):
            _, ankle = two_bone(p["x"], p["y"], p[f"fx{i}"], p[f"fy{i}"], 22.5, 21.5, 1)
            assert math.dist(ankle, (p[f"fx{i}"], p[f"fy{i}"])) < 2.5


def test_prop_moves_with_the_pusher_and_only_then():
    rig = build_rigs(ACTIONS["push"][0], 3)["a"]
    push = next(s for s in rig.segments if s.do == "push")
    pull = next(s for s in rig.segments if s.do == "pull")
    assert rig.prop_at("box", push.t0) == 160
    assert rig.prop_at("box", push.t1) == pytest.approx(160 + push.x1 - push.x0)
    assert rig.prop_at("box", pull.t1) < rig.prop_at("box", pull.t0)


@pytest.mark.parametrize(
    "actions, env, message",
    [
        ([{"do": "walk"}], None, "needs a position"),
        ([{"do": "walk", "to": 5000, "duration": 1}], None, "too fast"),
        ([{"do": "push", "to": 300, "target": "box"}], CRATE, "first walk to"),
        ([{"do": "swim", "to": 50}], None, "deep water"),
        ([{"do": "walk", "to": 400, "duration": 5}], POOL, "deep water in the way"),
        ([{"do": "land"}], None, "directly follow"),
        ([{"do": "fall"}], None, "nothing to fall from"),
        ([{"do": "climb", "target": "nope"}], None, "needs a prop"),
        ([{"do": "walk", "to": 90, "duration": 1, "at": 0}, {"do": "idle", "at": 0.5}], None, "lasts"),
        ([{"do": "walk", "to": "nowhere"}], None, "unknown place"),
    ],
)
def test_impossible_staging_is_refused(actions, env, message):
    with pytest.raises(ValueError, match=message):
        play(actions, env)


def test_events_are_inside_the_shot_and_sorted():
    b = load(Storyboard, EXAMPLES / "flag_and_crate.json")
    ctx = context(b, b.shots[1], 25, "preview")
    found = stage.events(ctx)
    assert "splash" in {kind for _, kind, _ in found}
    assert [t for t, _, _ in found] == sorted(t for t, _, _ in found)
    assert all(0 <= t < ctx["duration"] for t, _, _ in found)


# Infographic


def test_view_and_counter_agree():
    b = load(Storyboard, EXAMPLES / "ocean_depth.json")
    params = infographic.Params.model_validate(b.shots[0].params)
    keys = infographic.counter(b.shots[0].params, 11)
    assert keys[0][0] == 0 and keys[-1][0] == 11
    assert all(abs(infographic.view(params, t)[0] - v) <= 1 for t, v in keys)
    shown = b.shots[0].hud[0].values
    assert all(abs(infographic.view(params, t)[0] - v) <= 1 for t, v in shown)


def test_layers_must_join_up():
    layers = [{"start": 0, "end": 10, "color": "#112233"}, {"start": 12, "end": 20, "color": "#112233"}]
    with pytest.raises(ValueError, match="must start where"):
        infographic.Params.model_validate({"layers": layers, "camera": [{"at": 0, "value": 0, "span": 10}]})


def test_every_silhouette_draws_in_both_directions():
    kinds = [k for k in infographic.Kind.__args__]
    for direction in ("down", "up"):
        params = {
            "direction": direction, "layers": [{"start": 0, "end": 1000, "color": "#2266AA"}],
            "items": [{"value": 20 + 7 * i, "kind": k, "label": k, "x": 0.3 + 0.4 * (i % 2)}
                      for i, k in enumerate(kinds)],
            "camera": [{"at": 0, "value": 90, "span": 200}],
        }
        ctx = {"params": infographic.Params.model_validate(params).model_dump(mode="json"),
               "seed": 1, "fps": 30, "frames": 60, "width": 1080, "height": 1920, "scale": 20}
        image = chart.build(ctx)(45, 1.5)
        assert image.shape == (384, 216, 3) and image.std() > 5


# Both kits


@pytest.mark.parametrize("path", BOARDS, ids=lambda p: p.stem)
def test_examples_render_deterministically_in_any_order(path):
    b = load(Storyboard, path)
    for shot in b.shots:
        ctx = context(b, shot, 20, "preview")
        last = ctx["frames"] - 1
        order = [0, last // 2, last]
        first = {f: d.copy() for draw in [_build(shot, ctx)] for f in order for d in [draw(f, f / b.fps)]}
        draw = _build(shot, copy.deepcopy(ctx))
        for f in reversed(order):
            image = draw(f, f / b.fps)
            assert image.shape == (384, 216, 3) and image.dtype == np.uint8
            assert np.array_equal(image, first[f])
        assert not np.array_equal(first[0], first[last])


def _build(shot, ctx):
    return {"stick_figure": stage, "infographic": chart}[shot.kit].build(ctx)


@pytest.mark.parametrize("name", ["infographic", "stick_figure"])
def test_kits_follow_the_protocol(name):
    module = kits.kit(name)
    assert module.METHOD == "motion2d" and module.ASSETS == ()
    assert len(module.SUMMARY) > 200
    json.dumps(module.Params.model_json_schema())
    with pytest.raises(ValueError):
        module.Params.model_validate({"unknown": 1})


def test_examples_exist_for_both_kits():
    used = {s.kit for p in BOARDS for s in load(Storyboard, p).shots}
    assert used == {"infographic", "stick_figure"}
