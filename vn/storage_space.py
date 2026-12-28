"""Reclaim disposable data only from isolated, completed Studio jobs."""

import json
import re
import shutil
from pathlib import Path

from . import paths
from .library.store import digest


def low_space(folder, threshold=30):
    try:
        free = shutil.disk_usage(folder).free / 2**30
    except OSError:
        return ""
    if free >= threshold:
        return ""
    return (
        f"Ổ {Path(folder).anchor} còn {free:.1f} GB, dưới ngưỡng {threshold} GB. "
        "Hãy kiểm tra dung lượng trước khi xuất thêm video."
    )


def clean_run(cache, output, work=paths.WORK):
    """Never walk project assets, shared caches, or the original footage."""
    job = cache.name
    if (
        not re.fullmatch(r"\d{8}-\d{6}-[a-f0-9]{6}", job)
        or cache.resolve() != work.resolve() / "runs" / job
        or output.name != f"Video-{job}.mp4"
    ):
        return 0
    record = work / "web_jobs" / (job + ".library.json")
    if not record.is_file() or not output.is_file():
        return 0
    snapshot = json.loads(record.read_text("utf8"))
    if snapshot.get("output") != digest(output):
        return 0
    project = snapshot["project"]
    revision = snapshot["render"]["revision"]
    if not re.fullmatch(r"vi-[a-f0-9]+(-review)?|junior", project) or not re.fullmatch(
        r"[a-f0-9]{32}", revision
    ):
        return 0
    root = cache / project
    spec = root / "revisions" / revision / "spec.json"
    if not spec.is_file():
        return 0
    scenes = json.loads(spec.read_text("utf8"))["scenes"]
    if not scenes or len(scenes) != len(snapshot["story"]["scenes"]):
        return 0
    for scene in scenes:
        for kind in ("audio", "footage"):
            sha = scene[kind]["sha256"]
            if not re.fullmatch(r"[a-f0-9]{64}", sha):
                return 0
            asset = root / "assets" / sha
            if not asset.is_file() or asset.is_symlink() or digest(asset) != sha:
                return 0
    freed = 0
    for file in cache.iterdir():
        if not re.fullmatch(r"[a-f0-9]{24}\.(mp4|wav)|[a-f0-9]{64}\.mkv", file.name):
            continue
        try:
            if (
                file.is_file()
                and not file.is_symlink()
                and file.resolve().parent == cache.resolve()
            ):
                size = file.stat().st_size
                file.unlink()
                freed += size
        except OSError:
            continue
    return freed
