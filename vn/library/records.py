"""Only attach evidence from this export, never a similarly named project."""

import re

from .scan import read_json, subtitle
from .store import inside, put_tags


def associate(scan, path, asset, mode, jid):
    if mode not in ("out", "tasks", "jobs"):
        return
    db = scan.db
    work = scan.data.WORK
    meta = scan.by_id[asset]
    topic, speaker = meta["topic"], meta["speaker"]
    style = revision = flagged = body = ""
    items = set()

    def lookup(p):
        r = db.execute(
            "SELECT asset FROM locations WHERE path=? AND seen=?", (str(p), scan.seen)
        ).fetchone()
        return r[0] if r else None

    def link(key, role, index=0):
        if key:
            items.add((key, role, index))

    run = (
        str(path.relative_to(scan.data.ROOT / "storage/tasks"))
        if mode == "tasks"
        else jid or path.name
    )
    if mode == "jobs" and lookup(scan.data.HOME / "outputs" / path.name):
        if lookup(scan.data.HOME / "outputs" / path.name) == asset:
            return
        run = "backup/" + run
    if mode == "tasks":
        for name, role in (
            ("audio.mp3", "Giọng đọc"),
            ("subtitle.srt", "Phụ đề"),
            ("script.json", "Kịch bản"),
        ):
            key = lookup(path.parent / name)
            link(key, role)
            if key and role == "Kịch bản":
                body = scan.by_id[key]["body"]
        style = "MoneyPrinterTurbo"
    elif jid:
        jobs = work / "web_jobs"
        qc = jobs / f"{jid}.qc.json"
        link(lookup(qc), "Kiểm tra giọng")
        link(lookup(jobs / f"{jid}.done.json"), "Thời gian")
        voice = read_json(qc, [])
        if not isinstance(voice, list):
            voice = []
        expected = [r.get("expected", "") for r in voice]
        if expected and all(expected):
            body = "\n".join(expected)
            flagged = ", ".join(
                str(i) for i, r in enumerate(voice, 1) if r.get("review")
            )
        cache = work / "runs" / jid
        fresh = cache.is_dir() and inside(cache, work / "runs")
        report = jobs / f"{jid}.library.json"
        data = read_json(report, {})
        project = data.get("project", "")
        if data and data.get("output") != asset:
            # A replacement at the same path must not inherit the original QC.
            items.clear()
            data = {}
            body = flagged = ""
        elif not data and fresh and body:
            candidates = list(cache.glob("*.qc.json"))
            if len(candidates) == 1 and lookup(candidates[0]):
                candidate = read_json(candidates[0], {})
                if [
                    s.get("narration")
                    for s in candidate.get("story", {}).get("scenes", [])
                ] == expected:
                    data = candidate
                    project = candidates[0].name[:-8]
                    link(lookup(candidates[0]), "Báo cáo bản dựng")
        if data:
            story = data["story"]
            render = data["render"]
            revision = render.get("revision", "")
            style = "Review phim" if story.get("review") else "Tiêu chuẩn"
            topic = data.get("topic") or story.get("title") or topic
            speaker = story.get("speaker") or speaker
            scenes = story["scenes"]
            body = "\n".join(s["narration"] for s in scenes)
            hashes = data.get("originals", [])
            for i, choice in enumerate(data.get("selection", []), 1):
                if not isinstance(choice, dict) or not choice.get("file"):
                    continue
                source = choice["file"]
                row = db.execute(
                    "SELECT asset,mtime FROM locations WHERE path=? AND seen=?",
                    (source, scan.seen),
                ).fetchone()
                if i <= len(hashes) and hashes[i - 1] in scan.by_id:
                    link(hashes[i - 1], "B-roll", i)
                elif not hashes and row and row["mtime"] <= path.stat().st_mtime_ns:
                    link(row["asset"], "B-roll", i)
            if not fresh:
                cache = work / "studio"
            root = cache.parent if fresh else cache
            spec = {}
            if re.fullmatch(
                r"(vi-[\da-f]+(-review)?|junior)", project
            ) and re.fullmatch(r"[\da-f]{32}", revision):
                directory = cache / project
                spec_path = directory / "revisions" / revision / "spec.json"
                if inside(spec_path, root):
                    spec = read_json(spec_path, {})
            for i, (shot, scene) in enumerate(zip(spec.get("scenes", []), scenes), 1):
                if shot.get("narration") != scene.get("narration"):
                    continue
                for field, role, kind in (
                    ("footage", "Cảnh đã dựng", "clip"),
                    ("audio", "Giọng đọc", "speech"),
                ):
                    ref = shot.get(field) or {}
                    sha = ref.get("sha256", "")
                    if not re.fullmatch(r"[\da-f]{64}", sha):
                        continue
                    p = directory / "assets" / sha
                    if not inside(p, directory) or not p.is_file():
                        continue
                    more = dict(title=f"{role} {i} · {meta['title']}", topic=topic)
                    if field == "audio":
                        more.update(body=scene["narration"], speaker=speaker)
                    key = scan.add_file(
                        root,
                        p,
                        kind,
                        more,
                        priority=3 if kind == "speech" else 1,
                        managed=True,
                    )
                    if key == sha:
                        link(key, role, i)
            bed = lookup(scan.data.ASSETS / "audio/bed.wav")
            if bed and data.get("bed") == bed:
                link(bed, "Nhạc nền")
            if story.get("review") and render.get("marks"):
                srt = subtitle(story, render)
                link(
                    scan.derived_file(
                        asset,
                        "subtitles.srt",
                        srt,
                        "sub",
                        dict(topic=topic, title=meta["title"]),
                    ),
                    "Phụ đề",
                )
        if body:
            link(
                scan.derived_file(
                    asset,
                    "script.txt",
                    body,
                    "script",
                    dict(topic=topic, title=meta["title"]),
                ),
                "Kịch bản",
            )
    if body:
        db.execute(
            "UPDATE assets SET body=?,topic=?,speaker=? WHERE id=?",
            (body[:16000], topic, speaker, asset),
        )
    put_tags(db, asset, [style, topic, speaker], "meta")
    db.execute(
        """INSERT INTO exports VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(run) DO UPDATE SET
        asset=excluded.asset,topic=excluded.topic,speaker=excluded.speaker,style=excluded.style,
        revision=excluded.revision,flagged=excluded.flagged,seen=excluded.seen""",
        (run, asset, topic, speaker, style, revision, flagged, scan.seen),
    )
    db.execute("DELETE FROM links WHERE run=?", (run,))
    db.executemany(
        "INSERT INTO links VALUES(?,?,?,?)", [(run, *item) for item in items]
    )
