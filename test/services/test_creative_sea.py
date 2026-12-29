"""Sea kits: parameters, examples and the numbers behind the motion. Offline."""

import copy
import math
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from pydantic import ValidationError

from app.creative import kits, render
from app.creative.contracts import Storyboard, load
from app.creative.kits.abyss import LENGTHS, Mood, Params as Abyss
from app.creative.kits.creature_lineup import Params as Lineup

ROOT = Path(__file__).resolve().parents[2] / "app" / "creative"
EXAMPLES = sorted((ROOT / "examples" / "sea").glob("*.json"))
sys.path.insert(0, str(ROOT / "blender"))

import abyss  # noqa: E402
import creature_lineup  # noqa: E402
import creatures  # noqa: E402
from oceanlib import Clock, pchip  # noqa: E402

CAMERA = [{"t": 0, "at": [0, -5, 0], "look": [0, 0, 0]}]


def fish(**extra):
    return {"id": "a", "species": "hero_fish", "path": [{"t": 0, "at": [0, 0, 0]}], **extra}


class ParamsTest(unittest.TestCase):
    def test_defaults_fill_in_real_sizes(self):
        whale = fish(species="blue_whale")
        self.assertEqual(Abyss(camera=CAMERA, creatures=[whale]).creatures[0].length, 25)

    def test_rejects_bad_values(self):
        bad = [
            {"creatures": [fish(length=5)]},
            {"creatures": [fish(species="kraken")]},
            {"creatures": [fish(), fish()]},
            {"creatures": [fish(gaze="nobody")]},
            {"creatures": [fish(path=[{"t": 2, "at": [0, 0, 0]}, {"t": 1, "at": [1, 0, 0]}])]},
            {"creatures": [fish(path=[{"t": 0, "at": [0, 0, 9999]}])]},
            {"creatures": [fish(species="school", count=5000)]},
            {"creatures": [fish(species="blue_whale", count=2)]},
            {"creatures": [fish(species="amphipod", count=41)]},
            {"creatures": [fish(crawl=True)], "environment": "seabed"},
            {"creatures": [fish(species="amphipod", crawl=True)]},
            {"creatures": [fish(species="sea_cucumber", crawl=True), fish(id="b")]},
            {"daylight": [{"t": 0, "value": 1.5}]},
            {"creatures": [fish(appear=1)], "loop": True},
            {"creatures": [fish(facing=[{"t": 0, "heading": 0}])], "loop": True},
            {"creatures": [fish(facing=[{"t": 0, "heading": 0, "pitch": 90}])]},
            {"creatures": [fish(mouth_keys=[{"t": 0, "value": 0}])], "loop": True},
            {"creatures": [fish(mouth_keys=[{"t": 1, "value": 0}, {"t": 0, "value": 1}])]},
            {"creatures": [fish(appear=2, vanish=1)]},
            {"depth": [{"t": 0, "metres": 12000}]},
            {"follow": "nobody"},
            {"floor_depth": 100},
            {"visibility": 0},
            {"script": "import os"},
            {"camera": [{"t": 0, "at": [1, 1, 1], "look": [1, 1, 1]}]},
        ]
        for extra in bad:
            with self.subTest(extra=extra), self.assertRaises(ValidationError):
                Abyss.model_validate({"camera": CAMERA, **extra})

    def test_crawling_needs_a_floor(self):
        crab = fish(species="amphipod", crawl=True, count=5)
        Abyss(camera=CAMERA, creatures=[crab], environment="seabed")
        with self.assertRaisesRegex(ValidationError, "needs an environment with a floor"):
            Abyss(camera=CAMERA, creatures=[crab])

    def test_dust_and_landmarks_need_the_right_shot(self):
        dust = [{"t": 1, "at": [0, 0]}]
        peak = {"kind": "mountain", "path": [{"t": 0, "at": [0, 9, -9]}, {"t": 2, "at": [0, 9, 9]}]}
        Abyss(camera=CAMERA, environment="seabed", dust=dust, landmarks=[peak])
        for wrong in (
            {"dust": dust},
            {"dust": dust, "environment": "seabed", "loop": True},
            {"landmarks": [peak], "loop": True},
            {"landmarks": [{**peak, "path": peak["path"][::-1]}]},
            {"landmarks": [{**peak, "kind": "castle"}]},
        ):
            with self.subTest(wrong=wrong), self.assertRaises(ValidationError):
                Abyss(camera=CAMERA, **wrong)

    def test_lamp_keys_must_be_in_order(self):
        keys = [{"t": 1, "value": 0}, {"t": 2, "value": 1}]
        self.assertEqual(Abyss(camera=CAMERA, creatures=[fish(lamps_keys=keys)]).creatures[0].lamps, 1)
        with self.assertRaises(ValidationError):
            Abyss(camera=CAMERA, creatures=[fish(lamps_keys=keys[::-1])])

    def test_reef_fluoresces_only_when_asked(self):
        self.assertEqual(Abyss(camera=CAMERA, environment="reef").glow, 0)
        self.assertEqual(Abyss(camera=CAMERA, environment="glow_garden").glow, 1)
        self.assertEqual(
            Abyss(camera=CAMERA, environment="reef", glow_keys=[{"t": 0, "value": 1}]).glow, 1)

    def test_lineup_order_and_arrivals(self):
        big, small = {"species": "blue_whale"}, {"species": "diver"}
        Lineup(animals=[small, big])
        for animals in (
            [big, small],
            [small],
            [{**small, "arrive": 1}, big],
            [{**small, "arrive": 1}, {**big, "arrive": 1.2}],
        ):
            with self.subTest(animals=animals), self.assertRaises(ValidationError):
                Lineup.model_validate({"animals": animals})

    def test_every_species_can_be_built(self):
        self.assertEqual(set(LENGTHS), set(creatures.SPECIES))
        for name, kind in creatures.SPECIES.items():
            self.assertLessEqual(LENGTHS[name][0], kind.LENGTH)
            self.assertGreaterEqual(LENGTHS[name][2], kind.LENGTH)

    def test_examples_validate(self):
        self.assertTrue(EXAMPLES)
        for path in EXAMPLES:
            board = load(Storyboard, path)
            for shot in board.shots:
                with self.subTest(board=path.name, shot=shot.id):
                    params = kits.validate(shot)
                    self.assertEqual(render.context(board, shot, 40, "preview")["params"], params)


class LineupTest(unittest.TestCase):
    def setUp(self):
        self.params = Lineup(animals=[
            {"species": s} for s in ("anglerfish", "diver", "whale_shark", "sperm_whale", "blue_whale")
        ]).model_dump(mode="json")
        self.spots = creature_lineup.layout(self.params)

    def test_neighbours_do_not_overlap(self):
        for a, b in zip(self.spots, self.spots[1:]):
            space = (b["x"] - b["span"] / 2) - (a["x"] + a["span"] / 2)
            self.assertAlmostEqual(space, self.params["gap"] * b["span"], places=6)

    def test_true_relative_size(self):
        shark, whale = self.spots[2], self.spots[4]
        self.assertAlmostEqual(whale["span"] / shark["span"], 25 / 11, delta=0.12)

    def test_same_scale_makes_each_arrival_larger_on_screen(self):
        def shares(value):
            spots = creature_lineup.layout({**self.params, "same_scale": value})
            return [s["span"] / s["view"] for s in spots]

        fitted, fixed = shares(0), shares(1)
        self.assertEqual(max(fixed), fixed[-1])
        self.assertTrue(all(a < b for a, b in zip(fixed, fixed[1:])))
        self.assertAlmostEqual(fixed[-1], fitted[-1])

    def test_animals_fit_the_frame_at_their_stop(self):
        tangent = 18 / self.params["lens_mm"] * 9 / 16
        for i, spot in enumerate(self.spots):
            eye, look, distance = creature_lineup.camera(i, self.spots)
            right = (spot["x"] + spot["span"] / 2 - eye[0]) / distance / tangent
            left = (spot["x"] - spot["span"] / 2 - eye[0]) / distance / tangent
            self.assertGreater(left, -1)
            self.assertLess(right, 0.76)

    def test_camera_only_moves_forward_and_settles_on_time(self):
        times, duration = [0, 3, 6.5, 10, 13.5], 16
        steps = [creature_lineup.progress(t, times, duration, 0.45) for t in np.linspace(0, 16, 400)]
        self.assertTrue(np.all(np.diff(steps) >= 0))
        for i, t in enumerate(times):
            self.assertAlmostEqual(creature_lineup.progress(t, times, duration, 0.45), i, places=6)


class MotionTest(unittest.TestCase):
    PATH = [{"t": 0, "at": [2, 0, 0]}, {"t": 2, "at": [0, 3, 1]}, {"t": 4, "at": [-2, 0, 0]},
            {"t": 6, "at": [0, -3, -1]}]

    def test_loop_is_exactly_periodic(self):
        track = abyss.Track(self.PATH, 1.0, Clock(8, True))
        for table in (track.p, track.pitch, track.bend, track.roll, track.amp):
            np.testing.assert_allclose(table[0], table[-1], atol=1e-9)
        self.assertAlmostEqual(math.sin(track.yaw[0]), math.sin(track.yaw[-1]), places=6)
        beats = track.cycles[-1] - track.cycles[0]
        self.assertAlmostEqual(beats / 2, round(beats / 2), places=6)
        self.assertGreaterEqual(round(beats), 2)
        # No jump in velocity across the seam either.
        inside = track.p[1] - track.p[0]
        across = track.p[-1] - track.p[-2]
        np.testing.assert_allclose(inside, across, atol=2e-3)

    def test_clock_closes_a_loop(self):
        clock = Clock(7.3, True)
        seeds = np.arange(20) * 0.61
        np.testing.assert_allclose(clock.wander(0, seeds), clock.wander(7.3, seeds), atol=1e-9)

    def test_descent_and_camera_close_a_loop(self):
        clock = Clock(8, True)
        descent = abyss.Descent([{"t": 0, "metres": 20}, {"t": 4, "metres": 300}], clock, 3)
        self.assertAlmostEqual(descent.depth(0), descent.depth(8), places=6)
        self.assertAlmostEqual(descent.scroll(0), descent.scroll(8), places=9)
        keys = [{"t": 0, "at": [0, -5, 0], "look": [0, 0, 0]}, {"t": 4, "at": [1, -4, 0], "look": [0, 0, 1]}]
        rig = abyss.Rig({"camera": keys, "follow": None, "handheld": 0.1}, clock, {}, 1080, 1920)
        np.testing.assert_allclose(rig.at(0), rig.at(8), atol=1e-9)

    def test_animals_face_where_they_go_and_lean_into_turns(self):
        track = abyss.Track([{"t": 0, "at": [0, 0, 0]}, {"t": 5, "at": [10, 0, 0]}], 1.0, Clock(5))
        self.assertAlmostEqual(float(track.at(2.5, track.yaw)), 0, places=3)
        left = abyss.Track([{"t": t, "at": [4 * math.sin(t), -4 * math.cos(t), 0]} for t in range(5)], 1.0, Clock(4))
        self.assertGreater(float(left.at(2, left.bend)), 0.05)
        self.assertLess(float(left.at(2, left.roll)), -0.05)

    def test_facing_takes_over_from_the_path_the_short_way_round(self):
        path = [{"t": 0, "at": [0, 0, 0]}, {"t": 4, "at": [-8, 0, 0]}]
        facing = [{"t": 2, "heading": -90, "pitch": 80}]
        track = abyss.Track(path, 0.5, Clock(4), facing=facing)
        self.assertAlmostEqual(abs(float(track.at(1.5, track.yaw))), math.pi, places=2)
        end = float(track.at(3.9, track.yaw))
        self.assertAlmostEqual(math.sin(end), -1, places=2)
        self.assertLess(np.ptp(track.yaw), math.pi * 0.6)
        self.assertAlmostEqual(float(track.at(3.9, track.pitch)), math.radians(80), places=2)

    def test_a_diver_notices_then_recoils_and_calms_down(self):
        spec = Abyss(camera=CAMERA, creatures=[
            {"id": "d", "species": "diver", "path": [{"t": 0, "at": [0, 0, 0]}], "gaze": "a",
             "gaze_from": 1, "startle": 1.5},
            fish(path=[{"t": 0, "at": [0, 0, 9]}]),
        ]).model_dump()["creatures"]
        cast = {s["id"]: abyss.Actor(s, i, Clock(5), build=False) for i, s in enumerate(spec)}
        acts = {t: cast["d"].acting(t, cast) for t in (0.9, 1.4, 1.9, 4.5)}
        self.assertLess(abs(acts[0.9]["head"][1]), 0.2)
        self.assertGreater(acts[1.4]["head"][1], 0.8)
        self.assertEqual([acts[t]["startle"] for t in (0.9, 1.4)], [0, 0])
        self.assertGreater(acts[1.9]["startle"], 0.95)
        self.assertLess(acts[4.5]["startle"], 0.3)
        with self.assertRaises(ValidationError):
            Abyss(camera=CAMERA, creatures=[fish(startle=1)])

    def test_a_jellyfish_tips_slowly_and_never_far(self):
        # A path that doubles back within a second used to swing the bell like a pendulum.
        zigzag = [{"t": t, "at": [(-1) ** t * 0.6, 0, 0.3 * t]} for t in range(9)]
        spec = Abyss(camera=CAMERA, creatures=[fish(species="jellyfish", path=zigzag)]).model_dump()["creatures"][0]
        actor = abyss.Actor(spec, 0, Clock(8), build=False)
        lean = np.degrees(np.linalg.norm(actor.lean, axis=1))
        rate = np.degrees(np.linalg.norm(np.diff(actor.lean, axis=0), axis=1)) / actor.track.t[1]
        self.assertLess(lean.max(), 15.1)
        self.assertLess(rate.max(), 15)
        self.assertIsNone(abyss.Actor({**spec, "path": zigzag[:1]}, 0, Clock(8), build=False).lean)

    def test_hiding_and_clearings_need_the_right_shot(self):
        dark, room = [{"t": 0, "value": 1}, {"t": 1, "value": 0}], [{"at": [0, 0, -1], "radius": 0.5}]
        Abyss(camera=CAMERA, environment="glow_garden", clearings=room, creatures=[fish(hide_keys=dark)])
        for wrong in ({"clearings": room}, {"creatures": [fish(hide_keys=dark[::-1])]},
                      {"creatures": [fish(species="school", hide_keys=dark)]}):
            with self.subTest(wrong=wrong), self.assertRaises(ValidationError):
                Abyss(camera=CAMERA, **wrong)

    def test_the_same_clearings_make_the_same_garden(self):
        room = Abyss(camera=CAMERA, environment="reef", clearings=[{"at": [1, 2, -1], "radius": 0.5}]).model_dump()
        for x in (0, 3):  # wherever the camera stands
            rig = abyss.Rig({**room, "camera": [{"t": 0, "at": [x, -5, 0], "look": [0, 0, 0]}]}, Clock(4), {}, 1080, 1920)
            self.assertEqual(abyss.clearings({}, rig, Clock(4), room), ([(1, 2, 0.5, -1)], []))

    def test_every_mood_has_a_face(self):
        moods = Mood.model_fields["mood"].annotation.__args__
        self.assertEqual(set(moods), set(abyss.MOODS))

    def test_a_stopped_animal_keeps_its_heading(self):
        path = [{"t": 0, "at": [0, 0, 0]}, {"t": 2, "at": [0, 4, 0]}, {"t": 5, "at": [0, 4, 0]}, {"t": 6, "at": [0, 4, 0]}]
        track = abyss.Track(path, 0.5, Clock(6))
        self.assertAlmostEqual(float(track.at(5.8, track.yaw)), math.pi / 2, places=1)

    def test_reading_a_frame_does_not_depend_on_order(self):
        track = abyss.Track(self.PATH, 1.0, Clock(8))
        first = track.position(5.0).copy()
        track.position(np.linspace(0, 8, 50))
        np.testing.assert_array_equal(first, track.position(5.0))

    def test_school_keeps_its_spacing(self):
        school = creatures.School.__new__(creatures.School)
        school.count, school.spread = 80, np.array([2.0, 1.0, 1.0])
        spots = school.places(np.random.default_rng(1))
        gaps = np.linalg.norm(spots[:, None] - spots[None], axis=2) + np.eye(80) * 9
        self.assertGreater(gaps.min(), 0.15)
        self.assertTrue(np.all(np.abs(spots) <= school.spread + 1e-9))


class SiltTest(unittest.TestCase):
    def test_mud_rises_after_the_landing_rolls_out_and_thins(self):
        import silt

        moved = []
        obj = mock.MagicMock()
        floor = mock.Mock(height=lambda x, y: 0 * x)
        floor.root.location.z = -3.0
        with mock.patch.object(silt, "make_mesh", return_value=obj), mock.patch.object(silt.Silt, "_skin"), \
                mock.patch.object(silt, "move_mesh", side_effect=lambda _, v: moved.append(v)):
            cloud = silt.Silt(floor, [{"t": 1.0, "at": [2, 5], "reach": 3}])
            paint = obj.data.attributes["life"].data.foreach_set
            solid = []
            for t in (0.9, 1.6, 4.5):
                cloud.update(t)
                solid.append(paint.call_args.args[1][::4].max())
        self.assertEqual(solid[0], 0)
        self.assertGreater(solid[1], 4 * solid[2])
        self.assertEqual(np.ptp(moved[0].reshape(silt.PER, -1, 3), axis=1).max(), 0)  # no puff yet
        early, late = (np.abs(v[:, 0] - 2).max() for v in moved[1:])
        self.assertLess(early, late)
        self.assertLess(late, 2 * 3 + 1)
        self.assertGreater(moved[2][:, 2].min(), -4.5)


class ShapeTest(unittest.TestCase):
    def test_profiles_do_not_overshoot(self):
        x = np.linspace(0, 3, 200)
        y = pchip([0, 1, 2, 3], [0, 1, 1, 0], x)
        self.assertLessEqual(y.max(), 1 + 1e-9)
        self.assertGreaterEqual(y.min(), -1e-9)

    def test_spine_bends_without_stretching(self):
        for kind in (creatures.HeroFish, creatures.BlueWhale):
            animal = kind.__new__(kind)
            state = animal.state(cycles=0.3, bend=0.6, climb=0.2)
            s, p, ahead, left, above = animal.spine(state)
            length = np.linalg.norm(np.diff(p, axis=0), axis=1)
            np.testing.assert_allclose(length, s[1] - s[0], rtol=2e-3)
            for a, b in ((ahead, left), (ahead, above), (left, above)):
                np.testing.assert_allclose((a * b).sum(1), 0, atol=1e-9)

    def test_wave_travels_from_head_to_tail(self):
        fish = creatures.HeroFish.__new__(creatures.HeroFish)

        def crest(cycles):
            s, p, *_ = fish.spine(fish.state(cycles=cycles))
            part = (s > 0.45) & (s < 1.2)
            return s[part][np.argmax(p[part, 1])]

        self.assertGreater(crest(0.62), crest(0.50))


class BlenderSmokeTest(unittest.TestCase):
    def test_one_small_frame(self):
        try:
            render.blender()
        except render.RenderError as exc:
            self.skipTest(str(exc))
        board = load(Storyboard, ROOT / "examples" / "sea" / "lumo.json")
        board = copy.deepcopy(board)
        from PIL import Image

        # Its own folder: a fresh frame, and no waiting for a long render's lock.
        with tempfile.TemporaryDirectory() as home, mock.patch.object(render, "HOME", Path(home)):
            path, = render.frames(board, board.shots[0], [30], scale=10, quality="preview", workers=1)
            pixels = np.asarray(Image.open(path).convert("RGB"), float)
        self.assertEqual(pixels.shape, (192, 108, 3))
        self.assertGreater(pixels.std(), 8)


if __name__ == "__main__":
    unittest.main()
