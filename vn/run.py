"""Run from the MoneyPrinterTurbo root with python -m vn.run."""

import time
import os
from copy import deepcopy
from . import rewrite, review, continuity, logic, profiles
from contextvars import ContextVar

_reference = ContextVar("reference_speaker", default=None)
import argparse, json, re, sys, subprocess, tempfile
from .comparison import clean, compare, decide
from pathlib import Path
import numpy as np
from .studio import CACHE, HOME, HERE, WORK, render, key, samples, _atomic_json, _digest
from .studio import speech, frame_budget, TURBO_VOICES, turbo_ready, default_voice
from .plan import search, draft, draft_path, use_history, check_arc
from .verify import audit
from .paths import ASSETS


def phonetic(s):
    return re.sub(r"\bcode\b", "cốt", re.sub(r"\bAI\b", "ây ai", s), flags=re.I)


class AudioSession:
    def __init__(self):
        self.proc = None

    def start(self, preload=False, turbo=False):
        if self.proc and self.proc.poll() is not None:
            self.close()
        if not self.proc:
            self.proc = subprocess.Popen(
                [
                    sys.executable,
                    "-X",
                    "utf8",
                    "-u",
                    "-m",
                    "vn.cuda_session",
                    *(["--preload"] if preload else []),
                    *(["--turbo"] if turbo else []),
                ],
                cwd=HERE.parent,
                env={
                    k: v
                    for k, v in os.environ.items()
                    if k not in ("MPT_VN_API_KEY", "OPENAI_API_KEY")
                },
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                text=True,
                encoding="utf8",
            )

    def call(self, name, data, seed):
        self.start()
        start = time.perf_counter()
        self.proc.stdin.write(json.dumps([name, data, seed]) + "\n")
        self.proc.stdin.flush()
        for line in self.proc.stdout:
            if line.startswith("RESULT "):
                print(
                    f"TIME {name} {time.perf_counter()-start:.3f}s count={len(data)} pid={self.proc.pid}",
                    flush=True,
                )
                return json.loads(line[7:])
            print(line, end="", flush=True)
        raise RuntimeError(f"GPU process stopped during {name}: {self.proc.wait()}")

    def close(self):
        if self.proc:
            self.proc.stdin.close()
            try:
                self.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait()
            self.proc.stdout.close()
            self.proc = None


_session = AudioSession()


def worker(name, data, seed=0):
    return _session.call(name, data, seed)


def quality(path, expected, heard, second=None):
    x = samples(path)
    envelope = np.abs(x[: len(x) // 480 * 480].reshape(-1, 480)).max(1)
    active = np.flatnonzero(envelope > 0.012)
    gap = round(float(max(np.diff(active), default=0)) * 0.02, 2)
    acoustic = []
    if len(active) < 10:
        acoustic.append("Thiếu tiếng nói")
    if gap > 0.84:
        acoustic.append("Khoảng ngắt dài")
    if len(x) / 24000 >= 6.49 and len(active) and active[-1] >= len(envelope) - 4:
        acoustic.append("Có thể bị cắt cuối câu")
    primary = compare(expected, heard)
    other = compare(expected, second) if second is not None else None
    return dict(
        **primary,
        match=round(max(0, 1 - primary["wer"]), 4),
        gap=gap,
        secondary=other,
        acoustic=acoustic,
        **decide(primary, other, acoustic),
    )


def inspect(paths, lines, *, mixed=False):
    if len(paths) != len(lines):
        raise ValueError("Số câu và số đoạn âm thanh không khớp")
    turbo = (WORK / "whisper-large-v3-turbo/model.safetensors").is_file()
    model = "turbo" if turbo else "small"
    digests = [_digest(p) for p in paths]
    version = _digest(HERE / "transcribe.py") + _digest(HERE / "pcm.py")

    def read(ids, name):
        found = {}
        missing = []
        for i in ids:
            path = CACHE / (key("vi-asr-v3", name, digests[i], version) + ".json")
            if path.exists():
                found[i] = json.loads(path.read_text("utf8"))["heard"]
            else:
                missing.append((i, path))
        if missing:
            print("STEP listen", flush=True)
            texts = worker(
                "transcribe" if name == "turbo" else "small",
                [str(paths[i]) for i, _ in missing],
            )
            for (i, path), heard in zip(missing, texts, strict=True):
                found[i] = heard
                _atomic_json(path, dict(heard=heard, model=name))
        return found

    primary = read(range(len(paths)), model)
    uncertain = [i for i, line in enumerate(lines) if clean(line) != clean(primary[i])]
    secondary = read(uncertain, "small") if turbo else {}
    rows = [
        dict(model=model, **quality(path, lines[i], primary[i], secondary.get(i)))
        for i, path in enumerate(paths)
    ]

    streams = [None] * len(rows)
    if all((WORK / m / "pytorch_model.bin").is_file() for m in ("vi-ctc", "phone-ipa")):
        from .phones import apply_report

        version += _digest(HERE / "acoustic.py")
        files = [CACHE / (key("phones", version, d) + ".json") for d in digests]
        ids = [i for i, p in enumerate(files) if not p.exists()]
        if ids:
            for i, stream in zip(
                ids, worker("phones", [str(paths[i]) for i in ids]), strict=True
            ):
                _atomic_json(files[i], stream)
        streams = [json.loads(p.read_text("utf8")) for p in files]
        for row, stream in zip(rows, streams, strict=True):
            apply_report(row, stream)
        print(
            "PHONES",
            len(rows),
            "flags",
            sum(len(r["phones"]["flags"]) for r in rows),
            flush=True,
        )
    if review.active():
        for path, line, row, stream in zip(paths, lines, rows, streams, strict=True):
            review.register(
                path,
                samples(path),
                line,
                stream,
                row,
                mixed or Path(path).with_suffix(".timing.json").exists(),
            )
    voice = _reference.get()
    if voice and paths:
        profiles.annotate(rows, worker("verify_speaker", [voice, [str(p) for p in paths]]))
    return rows


def rank(q):
    return (
        not q.get("acoustic"),
        q["match"],
        -len(q.get("phones", {}).get("flags", [])),
        not q.get("retry", q["review"]),
        -(q.get("secondary") or {}).get("wer", 0),
        -q.get("phones", {}).get("penalty", 0),
        q.get("rhythm", {}).get("score", 0),
        -q["gap"],
    )


def voice_source(speaker):
    if speaker.startswith("f5:"):
        return HERE / "five.py"
    return HERE / ("turbo.py" if speaker.startswith("v3:") else "voice.py")


def accepted_path(speaker, line):
    return CACHE / (
        "accepted-"
        + key(
            speaker,
            line,
            _digest(voice_source(speaker)),
            _digest(HERE / "pronunciation.py"),
            review.active(),
        )
        + ".wav"
    )


def remember_verified(speaker, paths, reports):
    """Only reuse speech that matched the script on both sides of the mix."""
    for path, q in zip(paths, reports, strict=True):
        if (
            q.get("continuous")
            or q["review"]
            or q["errors"]
            or q.get("mix", {}).get("errors") != 0
        ):
            continue
        dest = accepted_path(speaker, q["expected"])
        if path == dest:
            continue
        with tempfile.NamedTemporaryFile(dir=CACHE, delete=False) as tmp:
            tmp.write(path.read_bytes())
        Path(tmp.name).replace(dest)


def generate(lines, speaker, ids, seed, variants=None):
    version = _digest(voice_source(speaker)) + ("-B" if review.active() else "")
    if variants:
        version += _digest(HERE / "pronunciation.py")
    jobs, paths = {}, []
    reused = 0
    for j, i in enumerate(ids):
        if seed == 204:
            accepted = accepted_path(speaker, lines[i])
            if accepted.is_file():
                paths.append(accepted)
                reused += 1
                continue
        text = phonetic(lines[i])
        extra = variants[j] if variants else []
        path = CACHE / (key(speaker, seed, text, version, *extra) + ".wav")
        paths.append(path)
        if not path.exists():
            jobs[path] = [text, str(path), speaker, *extra]
    print(f"VOICE requested={len(ids)} verified={reused} synth={len(jobs)}", flush=True)
    pending = list(jobs.values())
    for offset in range(0, len(pending), 8):
        worker(
            "variants" if variants else "voice",
            pending[offset : offset + 8],
            seed + offset,
        )
    return paths


def choose_takes(
    lines, pools, targets=None, known=None, spares=None, *, together=False
):
    """Compare independent takes of each line. Never regress to a worse retry."""
    items = [(i, p) for i, group in enumerate(pools) for p in dict.fromkeys(group)]
    if known is None:
        known = {}
    missing = [(i, p) for i, p in items if (i, p) not in known]
    if missing:
        known.update(
            zip(
                missing,
                inspect([p for i, p in missing], [lines[i] for i, p in missing]),
                strict=True,
            )
        )
    raw = [known[k] for k in items]
    groups = [[] for _ in lines]
    timed = {}
    if targets:
        checks = {}
        for j, ((i, p), q) in enumerate(zip(items, raw, strict=True)):
            if q.get("acoustic") or (
                not together and (len(pools[i]) < 2 or q["review"])
            ):
                continue
            try:
                checks[j] = speech(p, target=targets[i])[0]
            except ValueError:
                q["acoustic"].append("Không vừa thời lượng")
                q["review"] = True
        if checks:
            timed = dict(
                zip(
                    checks,
                    inspect(
                        list(checks.values()), [lines[items[j][0]] for j in checks]
                    ),
                    strict=True,
                )
            )
    for j, ((i, p), q) in enumerate(zip(items, raw, strict=True)):
        fit = timed.get(j, q)
        score = (
            (not (q["review"] or fit["review"]), min(q.get("similarity", 1), fit.get("similarity", 1)) >= profiles.MIN_SIMILARITY)
            + rank(fit)[:3]
            + rank(q)
            + rank(fit)[3:]
        )
        groups[i].append((score, p, q, fit))
    selected = continuity.select(groups) if together else None
    paths, reports = [], []
    for i, group in enumerate(groups):
        best = (
            selected[i]
            if together
            else max(range(len(group)), key=lambda k: group[k][0])
        )
        _, path, q, fit = group[best]
        row = dict(q)
        if together:
            row["joint_selection"] = True
            row["target_frames"] = targets[i]
            row["timed"] = fit
            row["review"] |= fit["review"]
        if len(group) > 1:
            row.update(
                retried=True,
                selected_take=best + 1,
                take_count=len(group),
                alternative=group[0 if best else 1][2]["heard"],
                takes=[
                    dict(
                        heard=r["heard"],
                        matched=r["match"],
                        gap=r["gap"],
                        timed=t["heard"] if t is not r else None,
                        flags=r.get("phones", {}).get("flags", []),
                        timed_flags=t.get("phones", {}).get("flags", []),
                        rhythm=r.get("rhythm"),
                        acoustic=r.get("acoustic", []),
                    )
                    for _, _, r, t in group
                ],
            )
            if fit is not q:
                row["timed"] = fit
                row["review"] |= fit["review"]
        if spares is not None and len(group) > 1:
            # Keep only recordings from this call that passed both dry and timed checks.
            spares[i] = [
                (
                    p,
                    dict(
                        r,
                        timed=t,
                        selected_take=k + 1,
                        take_count=len(group),
                        retried=True,
                        takes=row["takes"],
                    ),
                )
                for k, (_, p, r, t) in sorted(
                    enumerate(group), key=lambda x: x[1][0], reverse=True
                )
                if k != best and t is not r and not (r["review"] or t["review"])
            ]
        paths.append(path)
        reports.append(row)
    return paths, reports


def paired_takes(lines, speaker, pools, known):
    print("STEP continuity", flush=True)
    start = time.perf_counter()
    try:
        extra = (
            continuity.continuous(
                [phonetic(s) for s in lines],
                speaker,
                worker,
                CACHE,
                key,
                _digest,
                voice_source(speaker),
                samples,
            )
            if all(
                (WORK / m / "pytorch_model.bin").is_file()
                for m in ("vi-ctc", "phone-ipa")
            )
            else {}
        )
    except (RuntimeError, ValueError, OSError) as exc:
        print("Long take unavailable", exc, flush=True)
        extra = {}
    new = [(i, p, name) for i, items in extra.items() for p, name in items]
    if new:
        checks = inspect([p for i, p, name in new], [lines[i] for i, p, name in new])
        for (i, p, name), q in zip(new, checks, strict=True):
            if not q["acoustic"] and q["wer"] < 0.2:
                pools[i].append(p)
                known[i, p] = dict(q, continuous=name)
    print(f"TIME pairs {time.perf_counter()-start:.3f}s", flush=True)


def coherent_takes(lines, speaker, pools, known, targets, spares):
    """Estimate continuity from raw takes, then optimize after timing."""
    print("STEP continuity", flush=True)
    start = time.perf_counter()
    initial = continuity.select(
        [
            [(None, p, known[i, p], known[i, p]) for p in dict.fromkeys(pool)]
            for i, pool in enumerate(pools)
        ]
    )
    # Identical words may occur at different positions in a story. Their raw
    # recordings can be shared, but their delivery and timing cannot.
    seen = set()
    prev = None
    for i, pool in enumerate(pools):
        pool[:] = list(dict.fromkeys(pool))
        for j, p in enumerate(pool):
            if p in seen and str(p) in review.session.get():
                alias = CACHE / (key("reprise", i, _digest(p)) + ".wav")
                if not alias.exists():
                    alias.write_bytes(p.read_bytes())
                review.session.get()[str(alias)] = dict(review.session.get()[str(p)])
                known[i, alias] = dict(known[i, p])
                pool[j] = p = alias
            seen.add(p)
            info = review.session.get().get(str(p))
            if info:
                info["delivery"] = continuity.direction(
                    info, prev, i, len(lines), stable=speaker.startswith(("v3:", "f5:")),
                    expressive=speaker.startswith("f5:"),
                )
        prev = known[i, pool[initial[i]]].get("profile")
    if spares is not None:
        spares.clear()
    paths, rows = choose_takes(lines, pools, targets, known, spares, together=True)
    print(
        f"TIME continuity {time.perf_counter()-start:.3f}s selected_long={sum('continuous' in q for q in rows)}",
        flush=True,
    )
    return paths, rows


def retry_counts(indices, timed):
    """Share one eight-sample batch fairly on timed jobs, with at least one take per line."""
    n = len(indices)
    if not n:
        return []
    if not timed or n <= 2:
        return [4] * n
    size, extra = divmod(max(n, 8), n)
    return [size + int(i < extra) for i in range(n)]


def voices(
    lines,
    speaker="Ly",
    *,
    initial=None,
    seconds=None,
    alternatives=None,
    targets=None,
    spares=None,
):
    started = time.perf_counter()
    paths = (
        list(initial)
        if initial is not None
        else generate(lines, speaker, range(len(lines)), 204)
    )
    print(f"TIME initial_voice {time.perf_counter()-started:.3f}s", flush=True)
    started = time.perf_counter()
    reports = inspect(paths, lines)
    print(f"TIME initial_check {time.perf_counter()-started:.3f}s", flush=True)
    known = {(i, p): reports[i] for i, p in enumerate(paths)}
    pools = [[p] for p in paths]
    if review.active() and seconds:
        paired_takes(lines, speaker, pools, known)
        paths, reports = choose_takes(lines, pools, known=known)
    bad = [i for i, q in enumerate(reports) if q["review"]]
    if not bad and not (review.active() and seconds):
        return paths, reports
    if bad:
        print("STEP retry", flush=True)
    if targets is None and seconds and all(not q.get("acoustic") for q in reports):
        targets = (
            review.budgets(paths, seconds)
            if review.active()
            else frame_budget([speech(p)[1] for p in paths], seconds)
        )
    if alternatives:
        for i in bad:
            pools[i].extend(alternatives.get(i, []))
        paths, reports = choose_takes(lines, pools, targets, known, spares)
    # Try different stress patterns early. Only unresolved lines consume the second round.
    for round_no, options in enumerate(((0, 1, 2, 3), (4, 5, 6, 7)), 1):
        unresolved = [i for i in bad if reports[i]["review"]]
        if review.active() and round_no == 2:
            unresolved = [
                i
                for i in unresolved
                if reports[i]["errors"]
                or reports[i]["acoustic"]
                or reports[i].get("phones", {}).get("flags")
            ]
        if not unresolved:
            break
        started = time.perf_counter()
        ids, variants = [], []
        counts = retry_counts(unresolved, targets is not None)
        if review.active():
            counts = [
                min(n, 2 if reports[i]["errors"] or speaker.startswith("v3:") else 1)
                for i, n in zip(unresolved, counts)
            ]
        if targets is not None:
            options = (0, 2, 1, 3) if round_no == 1 else (4, 5, 7, 6)
        for i, limit in zip(unresolved, counts, strict=True):
            q = reports[i]
            words = sorted(
                {
                    d["expected"]
                    for evidence in [q, q.get("timed", {})]
                    for d in evidence.get("differences", [])
                    + evidence.get("phones", {}).get("flags", [])
                    if d["expected"]
                }
            )
            for variant in options[:limit]:
                ids.append(i)
                variants.append([words, variant])
        generated = generate(lines, speaker, ids, 782 + 8 * (round_no - 1), variants)
        for i, p in zip(ids, generated, strict=True):
            pools[i].append(p)
        paths, reports = choose_takes(
            lines, pools, None if review.active() else targets, known, spares
        )
        print(
            f"TIME retry_{round_no} {time.perf_counter()-started:.3f}s lines={len(unresolved)} remaining={sum(q['review'] for q in reports)}",
            flush=True,
        )
    if review.active() and seconds:
        if targets is None:
            targets = review.budgets(paths, seconds)
        return coherent_takes(lines, speaker, pools, known, targets, spares)
    return paths, reports


def main(argv=None):
    try:
        return _main(argv)
    finally:
        _session.close()


def check_export(candidate, stats, paths, reports):
    """Check real AAC output, keeping pre-mix and post-mix evidence separate."""
    stats["alignment"] = audit(candidate, paths, stats["marks"], stats["frames"])
    with tempfile.TemporaryDirectory(dir=candidate.parent) as folder:
        clips = []
        start = 0
        for i, frames in enumerate(stats["frames"]):
            clip = Path(folder) / f"{i}.wav"
            subprocess.run(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-nostdin",
                    "-ss",
                    str(start / 30),
                    "-i",
                    str(candidate),
                    "-t",
                    str(frames / 30),
                    "-vn",
                    "-ar",
                    "16000",
                    "-ac",
                    "1",
                    str(clip),
                ],
                check=True,
            )
            clips.append(clip)
            start += frames
        mix = inspect(clips, [r["expected"] for r in reports], mixed=True)
    for row, after in zip(reports, mix, strict=True):
        row["mix"] = after
        row["review"] |= after["review"]
    if review.active():
        for i, row in enumerate(reports):
            info = review.session.get().get(str(paths[i]), {})
            row["delivery"] = info.get("delivery", [])
            if i:
                row["join"] = continuity.transition(
                    mix[i - 1].get("profile"), mix[i].get("profile")
                )


def replacement_takes(options, speaker, frames, seed=204):
    """Check fresh recordings against their own scripts and the actual time slots."""
    items = [(i, t) for i, choices in options.items() for t in choices]
    if not items:
        return {}
    texts = [t for i, t in items]
    files = generate(texts, speaker, range(len(texts)), seed)
    raw = inspect(files, texts)
    timed = {}
    for j, ((i, _), path, q) in enumerate(zip(items, files, raw, strict=True)):
        if q["review"]:
            continue
        if review.active():
            info = review.session.get()[str(path)]
            info["delivery"] = continuity.direction(
                info, None, i, len(frames), stable=speaker.startswith(("v3:", "f5:")),
                expressive=speaker.startswith("f5:"),
            )
        try:
            timed[j] = speech(path, target=frames[i])[0]
        except ValueError:
            continue
    if not timed:
        return {}
    fitted = inspect(list(timed.values()), [texts[j] for j in timed])
    result = {}
    for j, q in zip(timed, fitted, strict=True):
        if not q["review"]:
            i, _ = items[j]
            result.setdefault(i, []).append((files[j], dict(raw[j], timed=q)))
    return result


def repair_export(
    story, paths, reports, stats, candidate, clips, project, opt, spares=None
):
    """Keep the checked MP4 until a new mix fixes at least one line without regressions."""
    pending = {i for i, r in enumerate(reports) if r["review"]}
    if not pending:
        return story, paths, reports, stats
    frames = stats["frames"]
    print("STEP rewrite", flush=True)
    available = {i: list(spares[i]) for i in pending if spares and spares.get(i)}
    if available:
        print("REUSE alternate takes", sorted(i + 1 for i in available), flush=True)
        story, paths, reports, stats = try_mix(
            story, paths, reports, stats, candidate, clips, project, opt, available
        )
        pending = {i for i, r in enumerate(reports) if r["review"]}
        if not pending:
            return story, paths, reports, stats
    if story.get("review") and opt.voice.startswith(("v3:", "f5:")):
        # A consonant can be lost only after tempo adjustment or AAC mixing.
        # Re-read the same words with independent seeds before changing the script.
        for seed in (812, 837):
            options = {i: [reports[i]["expected"]] for i in sorted(pending)}
            choices = replacement_takes(options, opt.voice, frames, seed=seed)
            for i in sorted(choices):
                if reports[i]["review"]:
                    story, paths, reports, stats = try_mix(
                        story, paths, reports, stats, candidate, clips, project, opt,
                        {i: choices[i]},
                    )
            pending = {i for i, r in enumerate(reports) if r["review"]}
            if not pending:
                return story, paths, reports, stats
    print("REWRITE lines", sorted(i + 1 for i in pending), flush=True)
    try:
        options = (
            rewrite.review_alternatives if story.get("review") else rewrite.alternatives
        )(story, reports, sorted(pending))
        choices = replacement_takes(options, opt.voice, frames)
    except (OSError, ValueError, KeyError, RuntimeError) as exc:
        print(f"REWRITE retained original: {exc}", flush=True)
        return story, paths, reports, stats
    return try_mix(
        story, paths, reports, stats, candidate, clips, project, opt, choices
    )


def try_mix(story, paths, reports, stats, candidate, clips, project, opt, choices):
    pending = {i for i, r in enumerate(reports) if r["review"]}
    frames = stats["frames"]
    trial = candidate.with_name("rewrite.mp4")
    for attempt in range(3):
        ids = [i for i in sorted(pending) if choices.get(i)]
        if not ids:
            break
        updated = deepcopy(story)
        audio = list(paths)
        rows = deepcopy(reports)
        for i in ids:
            audio[i], row = choices[i].pop(0)
            rows[i] = dict(
                row,
                previous_heard=reports[i]["mix"]["heard"],
            )
            if row["expected"] != reports[i]["expected"] or "original" in reports[i]:
                rows[i]["original"] = reports[i].get("original", reports[i]["expected"])
            updated["scenes"][i]["narration"] = row["expected"]
        if updated.get("logic"):
            lines = [scene["narration"] for scene in updated["scenes"]]
            try:
                logic.validate(lines)
                check_arc(lines, updated["logic"]["answer"])
                from .footage import constrain_conclusion
                constrain_conclusion(lines, updated["logic"].get("basis"))
            except ValueError as err:
                print("SKIP rewrite", str(err), flush=True)
                continue
        print("STEP remix", flush=True)
        try:
            new_stats = render(
                updated,
                audio,
                clips,
                trial,
                project,
                seconds=opt.seconds,
                fixed_frames=frames,
            )
            check_export(trial, new_stats, audio, rows)
        except (
            OSError,
            RuntimeError,
            ValueError,
            subprocess.CalledProcessError,
        ) as exc:
            print(f"REWRITE could not verify: {exc}", flush=True)
            break
        failed = {i for i, r in enumerate(rows) if r["review"]}
        if review.active() and sum(
            len(q.get("join", {}).get("flags", [])) for q in rows
        ) > sum(len(q.get("join", {}).get("flags", [])) for q in reports):
            print("REWRITE retained previous transitions", flush=True)
            continue
        if review.active() and opt.voice.startswith(("v3:", "f5:")):
            def drift(records):
                return sum(continuity.color_distance(a["mix"].get("profile"), b["mix"].get("profile"))
                           for a, b in zip(records, records[1:]))
            if drift(rows) > drift(reports) + 1.0:
                print("REWRITE retained more consistent voice", flush=True)
                continue
        if failed < pending and not failed.intersection(ids):
            trial.replace(candidate)
            story, paths, reports, stats = updated, audio, rows, new_stats
            pending = failed
        elif failed <= pending:
            # Reuse the passing candidates with a different choice for failed slots.
            for i in set(ids) - failed:
                choices[i].insert(0, (audio[i], rows[i]))
    return story, paths, reports, stats


def _main(argv=None):
    parser = argparse.ArgumentParser()
    args = parser.add_mutually_exclusive_group(required=True)
    args.add_argument("--topic")
    args.add_argument("--story", type=Path)
    args.add_argument("--junior", action="store_true")
    presets = json.loads((WORK / "model/voices.json").read_text("utf8"))["presets"]
    if turbo_ready():
        presets.update({k: dict(description=v) for k, v in TURBO_VOICES.items()})
    presets.update({k: dict(description=v) for k,v in profiles.labels().items()})
    parser.add_argument("--voice", choices=list(presets))
    parser.add_argument("--seconds", type=int, choices=range(10, 61, 5))
    parser.add_argument("--scenes", type=int, choices=range(2, 13), default=5)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--review", action="store_true")
    parser.add_argument("--local-options", type=json.loads, default={})
    parser.add_argument("--plan-only", action="store_true")
    opt = parser.parse_args(argv)
    if opt.voice is None:
        opt.voice = default_voice(opt.review, presets)
    if opt.review and (not opt.seconds or opt.junior):
        parser.error("Review phim cần --topic hoặc --story và --seconds")
    ref_token = _reference.set(opt.voice if profiles.profile_id(opt.voice) else None)
    token = review.session.set({} if opt.review else None)
    try:
        return produce(opt, presets, parser)
    finally:
        review.session.reset(token)
        _reference.reset(ref_token)


def produce(opt, presets, parser):
    if opt.seconds and opt.topic:
        opt.scenes = opt.seconds // 5
    if (
        opt.topic
        and not opt.voice.startswith("f5:")
        and not opt.plan_only
        and (opt.review or not use_history(opt.topic, opt.scenes))
        and not draft_path(opt.topic, opt.scenes).exists()
    ):
        _session.start(preload=True, turbo=opt.voice.startswith("v3:"))
    started = time.perf_counter()
    previous = started
    current = None

    def stage(label):
        nonlocal previous, current
        now = time.perf_counter()
        if current:
            print(f"STAGE {current} {now-previous:.3f}s", flush=True)
        previous, current = now, label
        print(f"TIME elapsed {time.perf_counter()-started:.2f}s", flush=True)
        print("STEP " + label, flush=True)

    stage("plan")
    if opt.junior:
        story = json.loads((ASSETS / "junior.json").read_text("utf8"))
        clips = [None] * 7
        selection = [s["visual"] for s in story["scenes"]]
    else:
        story = (
            draft(opt.topic, opt.scenes)
            if opt.topic
            else json.loads(opt.story.read_text("utf-8-sig"))
        )
        if opt.review:
            story["review"] = True
        stage("search")
        from .local_options import selected_clips, validate

        options = validate(getattr(opt, "local_options", {}), opt.seconds or 5 * len(story["scenes"]))
        if options["clips"]:
            from .library.store import Store

            if len(options["clips"]) != len(story["scenes"]):
                raise ValueError("Số cảnh không khớp với lời đọc")
            clips, selection = selected_clips(options["clips"], Store())
            credits = list(dict.fromkeys(item["credit"] for item in selection if item["credit"]))
            if credits:
                story["credit"] = " · ".join(credits)
        else:
            clips, selection = search(story)
        story["local_options"] = options
        for scene, match in zip(story["scenes"], selection):
            scene["visual"] = match["clip"].split(" • ")[1]
    print(story, selection, flush=True)
    project = "junior" if opt.junior else "vi-" + key(story["title"])
    if opt.review:
        project += "-review"
    default = "JuniorAI-01.mp4" if opt.junior else project + ".mp4"
    out = (opt.out or HOME / "outputs" / default).resolve()
    if out.suffix.lower() != ".mp4":
        parser.error("Cần tên file .mp4")
    out.parent.mkdir(parents=True, exist_ok=True)
    _atomic_json(CACHE / (project + ".story.json"), story)
    if opt.plan_only:
        return
    # Only generated topics may be paraphrased. Never alter a supplied script or Junior.
    edits = (
        CACHE / ("rewritten-" + key(story, opt.voice, opt.seconds, "v1") + ".json")
        if opt.topic
        else None
    )
    original = [s["narration"] for s in story["scenes"]]
    fixed = None
    if edits and edits.is_file():
        saved = json.loads(edits.read_text("utf8"))
        fixed = saved["frames"]
        for scene, text in zip(story["scenes"], saved["lines"], strict=True):
            scene["narration"] = text
    lines = [s["narration"] for s in story["scenes"]]
    story["speaker"] = presets[opt.voice]["description"].split(" (")[0]
    if _reference.get():
        story["voice_id"] = opt.voice.removeprefix("v3:")
    else:
        story.pop("voice_id", None)
    if opt.voice.startswith("f5:"):
        story["tts"] = "f5"
    elif opt.voice.startswith("v3:"):
        story["tts"] = "v3"
    else:
        story.pop("tts", None)
    stage("voice")
    spares = {}
    if opt.junior and opt.voice == "Ly":
        paths = [
            WORK / f"{x}.wav"
            for x in ["200-1", "204-2", "204-3", "fixed3", "202-5", "200-6", "204-7"]
        ]
        reports = inspect(paths, lines)
    else:
        paths, reports = voices(
            lines, opt.voice, seconds=opt.seconds, targets=fixed, spares=spares
        )
        if opt.review:
            fixed = [q["target_frames"] for q in reports]
    for i, row in enumerate(reports):
        if row["expected"] != original[i]:
            row["original"] = original[i]
    with tempfile.TemporaryDirectory(dir=out.parent) as folder:
        candidate = Path(folder) / "candidate.mp4"
        stage("render")
        stats = render(
            story,
            paths,
            clips,
            candidate,
            project,
            opt.junior,
            opt.seconds,
            fixed_frames=fixed,
        )
        stage("check")
        check_export(candidate, stats, paths, reports)
        if opt.topic and any(r["review"] for r in reports):
            stage("rewrite")
            story, paths, reports, stats = repair_export(
                story, paths, reports, stats, candidate, clips, project, opt, spares
            )
            stage("finish")
        if opt.seconds and abs(stats["seconds"] - opt.seconds) > 0.034:
            raise RuntimeError("Thời lượng xuất chưa khớp")
        if _reference.get() and any(
            r["mix"].get("similarity", -1) < profiles.MIN_SIMILARITY for r in reports
        ):
            raise RuntimeError("Có đoạn lệch giọng mẫu sau khi phối nhạc. Hãy chọn mẫu rõ hơn.")
        candidate.replace(out)
    if not opt.junior:
        remember_verified(opt.voice, paths, reports)
    if edits and any("original" in q for q in reports):
        _atomic_json(CACHE / (project + ".story.json"), story)
        if not any(q["review"] for q in reports):
            _atomic_json(
                edits,
                dict(frames=stats["frames"], lines=[q["expected"] for q in reports]),
            )
    _atomic_json(
        CACHE / (project + ".qc.json"),
        dict(story=story, selection=selection, voice=reports, render=stats),
    )
    if os.environ.get("MPT_VN_REPORT"):
        if story.get("logic"):
            reports[0]["logic"] = story["logic"]
        _atomic_json(Path(os.environ["MPT_VN_REPORT"]), reports)
        # A reusable project may be overwritten on the next run. Freeze only
        # final decisions, after the last rewrite and mux have succeeded.
        try:
            from .library.store import digest

            report = Path(os.environ["MPT_VN_REPORT"])
            _atomic_json(
                report.with_suffix("").with_suffix(".library.json"),
                dict(
                    output=digest(out),
                    project=project,
                    topic=opt.topic or story["title"],
                    story=story,
                    selection=selection,
                    originals=[digest(p) if p else None for p in clips],
                    render=stats,
                    bed=digest(ASSETS / "audio/bed.wav") if story.get("local_options", {}).get("music", 21) else None,
                ),
            )
            from .storage_space import clean_run

            print("CACHE reclaimed bytes", clean_run(CACHE, out), flush=True)
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
            print("LIBRARY", exc, flush=True)
    print(f"STAGE {current} {time.perf_counter()-previous:.3f}s", flush=True)
    print("Cần nghe lại", [i + 1 for i, r in enumerate(reports) if r["review"]])
    print(f"TIME total {time.perf_counter()-started:.2f}s", flush=True)
    print(out)


if __name__ == "__main__":
    main()
