"""Contracts, kit registry, source data, rendering and assembly without Blender."""

import json
import os
import shutil
import struct
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pytest
from pydantic import ValidationError

from app.creative import assets, kits, pipeline, render
from app.creative.contracts import (
    CONTRACT_VERSION, RUBRIC, CreativeRequest, Fact, QualityReport, Storyboard, load, schemas,
)

needs_ffmpeg = pytest.mark.skipif(
    not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="needs ffmpeg and ffprobe")
EXAMPLES = Path(kits.__file__).parents[1] / "examples"
BOARDS = sorted(EXAMPLES.rglob("*.json"))


def shot(ident="a", duration=1.0, **extra):
    return {
        "id": ident, "duration": duration, "purpose": "p", "visual": "v", "subject": "s",
        "environment": "e", "composition": "c", "action": "a", "lighting": "l", "color": "c",
        "camera": {"size": "wide", "reason": "r"}, "method": "blender", "kit": "globe",
        "params": {"views": [{"t": 0, "lat": 0, "lon": 0}]}, **extra,
    }


def board(*shots, **extra):
    return Storyboard.model_validate({
        "id": "t", "title": "t", "language": "vi", "format": "what_if",
        "width": 720, "height": 1280, "shots": list(shots) or [shot()], **extra,
    })


# Contracts


def test_the_brief_sent_by_other_programs_is_accepted():
    request = CreativeRequest.model_validate_json(json.dumps({
        "topic": "Bí ẩn đại dương", "count": 5, "language": "vi", "duration": 30,
        "aspect_ratio": "9:16", "style": "auto", "quality": "high",
        "allow_live_action": False, "allow_paid_api": False,
    }))
    assert (request.contract_version, request.budget_usd) == (CONTRACT_VERSION, 0)
    with pytest.raises(ValidationError):
        CreativeRequest(topic="x", budget_usd=5)
    with pytest.raises(ValidationError):
        CreativeRequest.model_validate({"topic": "x", "contract_version": "2.0"})


def test_a_claim_needs_a_source_or_a_check():
    with pytest.raises(ValidationError):
        Fact(id="a", claim="x", kind="fact")
    assert Fact(id="a", claim="x", kind="fiction")


@pytest.mark.parametrize("fps", [24, 30])
def test_frames_are_contiguous_and_do_not_drift(fps):
    b = board(*(shot(f"s{i}", 1.017) for i in range(40)), fps=fps)
    ranges = b.frames()
    assert ranges[0][0] == 0
    assert all(a[1] == c[0] for a, c in zip(ranges, ranges[1:]))
    assert ranges[-1][1] == round(40 * 1.017 * fps)
    assert b.timed().shots[7].start == ranges[7][0] / fps


def test_references_must_resolve():
    with pytest.raises(ValidationError):
        board(shot(), shot())
    with pytest.raises(ValidationError):
        board(shot(fact_ids=["missing"]))
    with pytest.raises(ValidationError):
        board(shot(character_ids=["missing"]))


def test_a_report_cannot_pass_on_scores_alone():
    full = {k: {"points": v, "evidence": "0:01"} for k, v in RUBRIC.items()}
    base = {"video": "v.mp4", "sha256": "0" * 64, "scores": full}
    assert sum(RUBRIC.values()) == 100
    assert not QualityReport(**base).passed
    assert not QualityReport(**base, reviewer="r", frames_viewed=3).passed
    good = QualityReport(**base, reviewer="r", frames_viewed=12)
    assert good.passed and good.total == 100
    blocker = {"check": "x", "severity": "blocker", "start": 0, "end": 1, "evidence": "e"}
    assert not QualityReport(**base, reviewer="r", frames_viewed=12, findings=[blocker]).passed


def test_every_public_document_has_a_schema():
    for name, schema in schemas().items():
        assert schema["additionalProperties"] is False, name


# Kits


@pytest.mark.parametrize("path", BOARDS, ids=lambda p: p.stem)
def test_example_storyboards_are_valid(path):
    b = load(Storyboard, path)
    for s in b.shots:
        kits.validate(s)
    assert all(f.sources or f.check for f in b.facts if f.kind != "fiction")


def test_only_listed_kits_can_be_named():
    for name in ("os", "../globe", "globe.build", "runner"):
        with pytest.raises((ValueError, ValidationError)):
            kits.kit(name)


@pytest.mark.parametrize("name", sorted(kits.available()))
def test_kits_reject_unknown_and_unbounded_parameters(name):
    module = kits.kit(name)
    assert len(module.SUMMARY) > 40
    schema = module.Params.model_json_schema()
    assert schema["additionalProperties"] is False
    for part in [schema, *schema.get("$defs", {}).values()]:
        if part.get("type") == "object":
            assert part.get("additionalProperties") is False, part.get("title")


@pytest.mark.parametrize("change", [
    {"level": [[1, 0], [0, -10]]}, {"level": [[0, -20000]]}, {"detail": "/etc/passwd"},
    {"football": [2, 2.2]}, {"views": []}, {"extra": 1},
    {"route": {"points": [[0, 0]], "draw": [0, 1]}},
    {"shift_y": [[1, 0], [0, 0.1]]}, {"shift_y": 0.9}, {"football_at": "above"},
])
def test_globe_refuses_bad_parameters(change):
    params = {"views": [{"t": 0, "lat": 0, "lon": 0}], **change}
    with pytest.raises(ValueError, match="^a: "):
        kits.validate(board(shot(params=params)).shots[0])


def test_the_globe_slides_by_one_number_or_by_keys():
    params = kits.kit("globe").Params
    views = [{"t": 0, "lat": 0, "lon": 0}]
    assert params(views=views, shift_y=0.2).shift_y == [(0, 0.2)]
    assert params(views=views, shift_y=[[0, 0.1], [2, 0.3]]).shift_y == [(0, 0.1), (2, 0.3)]


def test_the_globe_takes_the_camera_down_between_measured_walls():
    params = kits.kit("globe").Params
    low = {"t": 0, "lat": 11.4, "lon": 142.5, "range": 0.02, "pitch": 10, "centre": 0, "height": -9500}
    made = params(views=[low], detail="mariana", close=[12, 144, 8])
    assert made.views[0].height == -9500 and made.close == (12, 144, 8)
    for change in ({"detail": "none"}, {"close": [12, 144, 40]}, {"close": [7, 144, 8]}, {"close": [12, 10, 8]},
                   {"views": [{**low, "height": -20000}]}):
        with pytest.raises(ValidationError):
            params(**{"views": [low], "detail": "mariana", "close": [12, 144, 8], **change})


WATER, PAPER = {"kind": "water", "micrometres": 64}, {"kind": "paper", "micrometres": 103}


def test_thin_layers_keep_their_true_thickness():
    made = kits.kit("thin_layers").Params(layers=[WATER, {**PAPER, "measure": 1.6}])
    assert [layer.micrometres for layer in made.layers] == [64, 103]
    assert made.layers[0].measure is None
    dive = kits.kit("thin_layers").Params(
        layers=[WATER, {**PAPER, "text": "Tờ giấy\nnày"}], pitch=[[0, 52], [1, 17]], look_in=0.4,
        look_up=[[0, 0], [1, 0.24]])
    assert dive.pitch == [(0, 52), (1, 17)] and dive.look_in == [(0, 0.4)]
    assert dive.look_up == [(0, 0), (1, 0.24)]


@pytest.mark.parametrize("change", [
    {"layers": [WATER]}, {"layers": [WATER, {**PAPER, "kind": "steel"}]},
    {"layers": [{**WATER, "micrometres": 10}, {**PAPER, "micrometres": 400}]},
    {"width_mm": [[1, 5], [0, 0.4]]}, {"width_mm": [[0, 0.01]]}, {"path": "/etc/passwd"},
    {"layers": [{**WATER, "text": "Biển"}, PAPER]}, {"pitch": [[1, 20], [0, 50]]}, {"dive": "exec"},
    {"look_up": 2},
])
def test_thin_layers_refuse_bad_parameters(change):
    with pytest.raises(ValidationError):
        kits.kit("thin_layers").Params(**{"layers": [WATER, PAPER], **change})


# Source data


def netcdf(values):
    """A minimal classic netCDF file with one 2 x 3 float variable."""
    def name(text):
        raw = text.encode()
        return struct.pack(">i", len(raw)) + raw + b"\0" * (-len(raw) % 4)

    dims = struct.pack(">ii", 10, 2) + name("y") + struct.pack(">i", 2)
    dims += name("x") + struct.pack(">i", 3)
    note = struct.pack(">ii", 12, 1) + name("title") + struct.pack(">ii", 2, 5) + b"hello\0\0\0"
    head = b"CDF\x01" + struct.pack(">i", 0) + dims + note + struct.pack(">ii", 11, 1)
    head += name("z") + struct.pack(">iii", 2, 0, 1) + struct.pack(">ii", 0, 0)
    head += struct.pack(">ii", 5, 24)
    return head + struct.pack(">i", len(head) + 4) + np.asarray(values, ">f4").tobytes()


def test_netcdf_reader(tmp_path):
    path = tmp_path / "a.nc"
    path.write_bytes(netcdf([[1, 2, 3], [4, 5, 6]]))
    assert assets.read_netcdf3(path)["z"].tolist() == [[1, 2, 3], [4, 5, 6]]
    path.write_bytes(b"<html>busy</html>")
    with pytest.raises(ValueError):
        assets.read_netcdf3(path)


@pytest.mark.parametrize("name", ["../x", "unknown", "http://x", ""])
def test_assets_are_allow_listed(name, tmp_path, monkeypatch):
    monkeypatch.setattr(assets, "HOME", tmp_path)
    monkeypatch.setattr(assets, "_download", lambda *a: pytest.fail("network used"))
    with pytest.raises(ValueError):
        assets.fetch(name)


def test_implausible_terrain_is_not_cached(tmp_path, monkeypatch):
    monkeypatch.setattr(assets, "HOME", tmp_path)
    monkeypatch.setattr(
        assets, "_download", lambda url, target, *a: target.write_bytes(b"CDF\x01 broken"))
    with pytest.raises(Exception):
        assets.fetch("terrain_sunda")
    assert not (tmp_path / "assets" / "terrain_sunda.npz").exists()


# Rendering and assembly


class Flat:
    """Stands in for a kit: each frame has its own brightness."""

    @staticmethod
    def build(ctx):
        height, width = ctx["height"], ctx["width"]
        base = ctx["params"]["shade"]
        return lambda frame, t: np.full((height, width, 3), base + frame, np.uint8)


@pytest.fixture
def studio(tmp_path, monkeypatch):
    monkeypatch.setattr(render, "HOME", tmp_path / "home")
    monkeypatch.setattr(render, "context", lambda b, s, scale, quality: {
        "kit": s.kit, "params": s.params, "width": b.width, "height": b.height, "scale": scale,
        "frames": dict(zip([x.id for x in b.shots], [q - p for p, q in b.frames()]))[s.id],
    })
    monkeypatch.setattr(render, "import_module", lambda name: Flat)
    return tmp_path


def flat(ident, shade, duration=0.5, **extra):
    return shot(ident, duration, method="motion2d", kit="infographic",
                params={"shade": shade}, **extra)


@needs_ffmpeg
def test_clips_are_exact_and_reused(studio, monkeypatch):
    b = board(flat("a", 40), flat("b", 120))
    first = render.clip(b, b.shots[0], scale=50)
    assert not list((studio / "home" / "frames").glob("a-*"))
    monkeypatch.setattr(render, "frames", lambda *a, **k: pytest.fail("rendered again"))
    assert render.clip(b, b.shots[0], scale=50) == first


@needs_ffmpeg
def test_sounds_noted_by_the_scene_outlive_the_frames(studio, monkeypatch):
    b, real = board(flat("a", 40), flat("b", 120)), render.frames

    def frames(board, shot, *args, **more):
        files = real(board, shot, *args, **more)
        if shot.id == "a":
            (files[0].parent / "events.json").write_text('[{"at": 0.2, "sound": "heavy_step"}]')
        return files

    monkeypatch.setattr(render, "frames", frames)
    found = [render.events(render.clip(b, s, scale=50)) for s in b.shots]
    assert [[(e.at, e.sound) for e in x] for x in found] == [[(0.2, "heavy_step")], []]


def grey(path, width=360, height=640):
    """Average brightness of each frame, from the stored luma itself."""
    raw = subprocess.check_output(
        ["ffmpeg", "-v", "error", "-i", str(path), "-f", "rawvideo", "-pix_fmt", "yuv420p", "-"])
    luma = np.frombuffer(raw, np.uint8).reshape(-1, width * height * 3 // 2)[:, : width * height]
    return (luma.mean(1) - 16) * 255 / 219


@needs_ffmpeg
def test_shots_join_on_the_right_frame_and_dissolve(studio):
    pytest.importorskip("skia")
    b = board(flat("a", 40), flat("b", 120), flat("c", 200, transition="dissolve"))
    extra = max(2, round(pipeline.DISSOLVE * b.fps))
    clips = [render.clip(b, s, scale=50, extra=extra if s.id == "b" else 0) for s in b.shots]
    sound = studio / "s.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
                    "-t", "1.5", str(sound)], check=True)
    target = studio / "v.mp4"
    pipeline.compose(b, clips, [], sound, target, scale=50)
    level = grey(target)
    assert len(level) == 45
    assert abs(level[14] - 54) < 2 and abs(level[15] - 120) < 2
    # b keeps moving under the dissolve, then c is on its own.
    assert 130 < level[30] < level[34] < level[40] < 205
    assert abs(level[44] - 214) < 2
    assert not list(studio.glob("*.part*")) and not list(studio.glob("*.log"))


def test_blending_keeps_untouched_pixels():
    rgb = np.random.default_rng(1).integers(0, 255, (20, 30, 3), np.uint8)
    layer = np.zeros((20, 30, 4), np.uint8)
    assert pipeline._blend(rgb, layer) is rgb
    layer[5, 7] = (255, 0, 0, 255)
    layer[6, 7] = (64, 64, 64, 128)
    out = pipeline._blend(rgb, layer)
    assert out[5, 7].tolist() == [255, 0, 0]
    expected = 64 + rgb[6, 7].astype(int) * 127 / 255
    assert np.abs(out[6, 7] - expected).max() <= 1
    out[5, 7], out[6, 7] = rgb[5, 7], rgb[6, 7]
    assert (out == rgb).all()


def test_problems_are_listed_together_before_any_work(monkeypatch, tmp_path):
    b = board(shot("a", transition="dissolve", sounds=[{"at": 0, "sound": "kazoo"}]),
              shot("b", params={"views": []}))
    monkeypatch.setattr(render, "clip", lambda *a, **k: pytest.fail("rendered"))
    with pytest.raises(render.RenderError) as caught:
        pipeline.build(b, tmp_path / "out")
    text = str(caught.value)
    assert "kazoo" in text and "b: " in text and "dissolve" in text


def test_a_clip_depends_on_its_own_scene_code_only():
    names = {p.name for p in render.sources("globe", "blender")}
    assert {"globe.py", "planet.py", "motionlib.py", "runner.py"} <= names
    assert "trench_section.py" not in names
    flat = {p.name for p in render.sources("stick_figure", "skia")}
    assert {"stick_figure.py", "rig.py", "canvas.py"} <= flat
    assert "infographic.py" not in flat


def test_the_depth_line_waits_for_the_mountain():
    eyes = [{"t": 0, "z": 1, "distance": 60}]
    kit = kits.kit("trench_section")
    assert kit.Params(sink=(0.5, 2), measure=2, eyes=eyes).measure == 2
    with pytest.raises(ValidationError):
        kit.Params(sink=(0.5, 2), measure=1, eyes=eyes)


def test_the_trench_is_full_before_the_mountain_hits_the_water():
    eyes = [{"t": 0, "z": 1, "distance": 60}]
    params = kits.kit("trench_section").Params
    assert params(sink=(2, 4), level=[[0, -6000], [1.4, 0]], eyes=eyes).level[-1] == (1.4, 0)
    for level in ([[0, -6000], [2.5, 0]], [[0, -6000], [1, -100]], [[1, -10], [0, 0]]):
        with pytest.raises(ValidationError):
            params(sink=(2, 4), level=level, eyes=eyes)


def test_the_sea_may_drain_again_once_the_depth_is_measured():
    eyes = [{"t": 0, "z": 1, "distance": 60}]
    params = kits.kit("trench_section").Params
    full = [[0, -6000], [1.4, 0]]
    good = params(sink=(2, 4), measure=4.1, level=[*full, [5.5, 0], [6, -4000]], eyes=eyes)
    assert good.level[-1] == (6, -4000)
    for late in ([[6, -4000]], [[4.5, 0], [6, -4000]], [[3, -50], [5.5, 0]]):
        with pytest.raises(ValidationError):
            params(sink=(2, 4), measure=4.1, level=[*full, *late], eyes=eyes)


def test_no_example_is_silent():
    """The page offers them all; a film without a sound looks broken."""
    for path in BOARDS:
        b = load(Storyboard, path)
        assert b.music or any(shot.narration for shot in b.shots), path.name
        assert any(shot.sounds or shot.kit == "model_stage" for shot in b.shots), path.name


def test_the_drained_ocean_shows_what_it_says():
    path = next(p for p in BOARDS if p.stem == "drained_ocean")
    b = load(Storyboard, path)
    shots = {s.id: s for s in b.shots}
    params = {s.id: kits.kit(s.kit).Params(**s.params) for s in b.shots}
    # Empty when the opening line ends, full again at the cut to the walk, and the
    # last frame is the first one.
    first, last = params["hook"], params["home"]
    assert any(t <= 2.8 and z == -11000 for t, z in first.level)
    assert first.level[-1][1] == params["sunda"].level[0][1] == 0 and first.level[-1][0] <= shots["hook"].duration
    # The sea never jumps between the trench, the flood and the desert.
    assert params["mariana"].level[-1][1] == params["everest"].level[0][1]
    assert params["everest"].level[-1][1] == params["desert"].level[0][1]
    start, end = first.views[0], last.views[-1]
    assert end.model_copy(update={"t": 0}) == start and end.t == shots["home"].duration
    assert (last.shift_y[-1][1], last.clouds[-1][1], last.level[-1][1], last.sun) == (
        first.shift_y[0][1], first.clouds[0][1], first.level[0][1], first.sun)
    assert last.clouds_from + end.t == first.clouds_from
    # The walked distance is counted while its line is drawn.
    walk = next(h for h in shots["sunda"].hud if h.unit == "km")
    assert (walk.values[0][0], walk.values[-1][0]) == params["sunda"].route.draw
    # Both thicknesses stay on screen long enough to compare.
    assert all(shots["paper"].duration - h.values[-1][0] >= 1.2 for h in shots["paper"].hud)
    assert len(shots["paper"].hud) == len(params["paper"].layers) == 2


@pytest.mark.skipif(os.name == "nt", reason="Windows ends the process tree with taskkill")
def test_a_terminated_build_stops_its_workers(tmp_path):
    marker = tmp_path / "worker.pid"
    code = f"""
import subprocess, sys
from app.creative import render
render.stop_children_on_terminate()
child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
try:
    open({str(marker)!r}, "w").write(str(child.pid))
    child.wait()
finally:
    child.kill()
    child.wait()
"""
    build = subprocess.Popen([sys.executable, "-c", code])
    deadline = time.time() + 20
    while not (marker.exists() and marker.read_text()) and time.time() < deadline:
        time.sleep(0.05)
    build.terminate()
    assert build.wait(10) == 143
    with pytest.raises(ProcessLookupError):
        os.kill(int(marker.read_text()), 0)


def test_words_and_sounds_do_not_render_the_picture_again(monkeypatch):
    monkeypatch.setattr(assets, "fetch", lambda name: Path(name))
    path = EXAMPLES / "ocean" / "drained_ocean.json"

    def key(change):
        b = load(Storyboard, path)
        change(b.shots[0])
        return render.fingerprint(render.context(b, b.shots[0], 100, "high"), "blender")

    same = key(lambda s: None)
    assert key(lambda s: setattr(s, "narration", "Khác")) == same
    assert key(lambda s: (s.sounds.clear(), s.hud.clear())) == same
    assert key(lambda s: s.params["sun"].update(elevation=10)) != same


@pytest.mark.skipif(sys.platform == "win32", reason="signals")
def test_a_killed_blender_goes_on_with_one_process(tmp_path, monkeypatch):
    """The first run dies like a process out of memory; the second one finishes the rest."""
    fake = tmp_path / "blender"
    fake.write_text(
        f"#!{sys.executable}\n"
        "import json, os, pathlib, signal, sys\n"
        "job = json.loads(pathlib.Path(sys.argv[-1]).read_text())\n"
        "out = pathlib.Path(job['out']); tries = out / 'tries'\n"
        "tries.open('a').write('x')\n"
        "(out / f\"{job['render_frames'][0]:05d}.png\").touch()\n"
        "if job['many']: os.kill(os.getpid(), signal.SIGKILL)\n"
        "[(out / f'{n:05d}.png').touch() for n in job['render_frames']]\n"
    )
    fake.chmod(0o755)
    monkeypatch.setenv("MPT_BLENDER", str(fake))
    real = render._blender_run

    def run(ctx, frames, out, workers, progress):
        real({**ctx, "many": workers > 1}, frames, out, workers, progress)

    monkeypatch.setattr(render, "_blender_run", run)
    out = tmp_path / "frames"
    out.mkdir()
    render._blender_frames({}, list(range(40)), out, 2, None)
    assert len(list(out.glob("*.png"))) == 40

    for f in out.glob("*.png"):
        f.unlink()
    monkeypatch.setattr(render, "_blender_run", lambda c, f, o, w, p: real({**c, "many": True}, f, o, w, p))
    with pytest.raises(render.RenderKilled, match="signal 9"):
        render._blender_frames({}, list(range(40)), out, 1, None)


@pytest.mark.skipif(sys.platform == "win32", reason="runs a script as a program")
@pytest.mark.parametrize("fits_at, runs", [(1.0, 1), (0.5, 2), (0.0, 3)])
def test_a_shot_whose_shadows_do_not_fit_is_rendered_again(tmp_path, monkeypatch, fits_at, runs):
    """Blender reports success with holes in the light, so its log has to be read."""
    fake = tmp_path / "blender"
    fake.write_text(
        f"#!{sys.executable}\n"
        "import json, pathlib, sys\n"
        "job = json.loads(pathlib.Path(sys.argv[-1]).read_text())\n"
        "out = pathlib.Path(job['out']); (out / 'tries').open('a').write('x')\n"
        f"if job['shadow_detail'] > {fits_at}: print('Error: Shadow buffer full, may result in (2389 / 2048)')\n"
        "[(out / f'{n:05d}.png').write_text(str(job['shadow_detail'])) for n in job['render_frames']]\n"
    )
    fake.chmod(0o755)
    monkeypatch.setenv("MPT_BLENDER", str(fake))
    out = tmp_path / "frames"
    out.mkdir()
    render._blender_frames({"shot": {"id": "s"}}, list(range(8)), out, 1, None)
    assert (out / "tries").read_text() == "x" * runs
    detail = {f.read_text() for f in out.glob("*.png")}
    assert detail == {str(render.SHADOW_DETAIL[runs - 1])}, "one detail for the whole shot"
    # The preview of another frame later on keeps to what fits.
    render._blender_frames({"shot": {"id": "s"}}, [20], out, 1, None)
    assert (out / "00020.png").read_text() in detail
