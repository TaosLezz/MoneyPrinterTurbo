"""Entry point inside Blender: render frames of one shot described by a JSON job.

    blender -b --factory-startup --python-exit-code 1 -P runner.py -- job.json

A scene module defines ``build(ctx)`` and returns ``update(frame, t)``.
``update`` must set the whole scene from its arguments alone. Frames are
rendered out of order and by several processes, so it may not accumulate state,
read a clock or use an unseeded random source.

ctx is a dict: shot (the storyboard shot), params (validated), seed, fps,
frames (count in this shot), duration, width, height, assets (name to path).
"""

import importlib
import json
import sys
import time
from pathlib import Path

import bpy

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))


def prepare(job):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    render = scene.render
    render.engine = "BLENDER_EEVEE_NEXT"
    render.resolution_x, render.resolution_y = job["width"], job["height"]
    render.resolution_percentage = job["scale"]
    render.fps = job["fps"]
    render.image_settings.file_format = "PNG"
    render.image_settings.color_mode = "RGB"
    render.image_settings.compression = 15
    render.use_persistent_data = True
    scene.eevee.taa_render_samples = job["samples"]
    scene.eevee.shadow_pool_size = "1024"  # the default runs out in shots with several lamps
    scene.eevee.shadow_resolution_scale = job["shadow_detail"]
    scene.view_settings.view_transform = "AgX"
    scene.world = bpy.data.worlds.new("world")
    scene.world.use_nodes = True
    return scene


def main(path):
    job = json.loads(Path(path).read_text("utf-8"))
    scene = prepare(job)
    module = importlib.import_module(job["kit"])
    update = module.build(job)
    out = Path(job["out"])
    for frame in job["render_frames"]:
        target = out / f"{frame:05d}.png"
        if target.exists():
            continue
        start = time.perf_counter()
        scene.frame_set(frame)
        update(frame, frame / job["fps"])
        bpy.context.view_layer.update()
        partial = out / f"{frame:05d}.{job['worker']}.part.png"
        scene.render.filepath = str(partial)
        bpy.ops.render.render(write_still=True)
        partial.replace(target)
        print(f"FRAME {frame} {time.perf_counter() - start:.2f}", flush=True)


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1])
