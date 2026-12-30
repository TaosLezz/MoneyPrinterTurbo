"""Vietnamese local production using MoneyPrinterTurbo VideoProject."""

import os
import base64, hashlib, inspect, io, json, math, subprocess as sp, wave
from functools import lru_cache
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from .pcm import read_pcm
from . import review
from app.services.video_project import VideoProject, _digest, _atomic_json

HERE = Path(__file__).resolve().parent
from .paths import HOME, WORK, SRC, ASSETS
CACHE = Path(os.environ.get("MPT_VN_CACHE", WORK / "studio")).resolve()
CACHE.mkdir(parents=True, exist_ok=True)
AUDIO = ASSETS / "audio"
TURBO_VOICES = {
    "v3:Quỳnh Anh": "Quỳnh Anh (nữ miền Bắc · đọc truyện · V3 Turbo)",
    "v3:Ngọc Linh": "Ngọc Linh (nữ miền Bắc · kể chuyện · V3 Turbo)",
    "v3:Trúc Ly": "Trúc Ly (nữ miền Bắc · tự nhiên · V3 Turbo)",
}


def default_voice(review_mode, available):
    if review_mode and "v3:Quỳnh Anh" in available:
        return "v3:Quỳnh Anh"
    return "Ly"


def turbo_ready():
    return all(
        (WORK / f).is_file()
        for f in (
            "v3turbo/update/model.safetensors",
            "moss-nano/model-00001-of-00001.safetensors",
        )
    )


FF = ["ffmpeg", "-v", "error", "-nostdin", "-y"]


@lru_cache(maxsize=1)
def video_encoder():
    gpu = [
        "-c:v",
        "h264_nvenc",
        "-preset",
        "p4",
        "-rc",
        "constqp",
        "-qp",
        "19",
        "-bf",
        "0",
    ]
    if os.environ.get("MPT_VN_ENCODER") != "cpu":
        test = sp.run(
            FF
            + [
                "-f",
                "lavfi",
                "-i",
                "color=s=720x1280:r=30",
                "-frames:v",
                "2",
                *gpu,
                "-f",
                "null",
                "-",
            ],
            capture_output=True,
        )
        if not test.returncode:
            print("VIDEO h264_nvenc", flush=True)
            return gpu
    print("VIDEO libx264", flush=True)
    return ["-c:v", "libx264", "-preset", "veryfast", "-crf", "15", "-bf", "0"]


INK = "#0b1829"
MINT = "#70ecd2"


def key(*a):
    return hashlib.sha256(
        json.dumps(a, ensure_ascii=False, sort_keys=True).encode()
    ).hexdigest()[:24]


def samples(path, rate=24000):
    data = read_pcm(path, rate)
    if data is not None:
        return data
    return np.frombuffer(
        sp.check_output(
            FF + ["-i", str(path), "-ac", "1", "-ar", str(rate), "-f", "f32le", "-"]
        ),
        "<f4",
    ).copy()


def frame_budget(lengths, seconds):
    if not seconds:
        return [None] * len(lengths)
    # Round cumulative speech times, retaining a pause between sentences.
    weights = np.maximum(1, np.array(lengths) - 12)
    remaining = 30 * seconds - 12 * len(weights)
    if remaining < len(weights) * 20:
        raise ValueError("Thời lượng quá ngắn cho số cảnh đã chọn")
    edges = np.rint(np.cumsum(weights) * remaining / weights.sum()).astype(int)
    return (np.diff(edges, prepend=0) + 12).tolist()


def speech(path, cue=None, target=None):
    if review.active():
        return review.fit(path, samples(path), target, CACHE, FF, key, _digest)
    dest = CACHE / (
        key("wav5", _digest(path), _digest(AUDIO / f"{cue}.wav") if cue else "", target)
        + ".wav"
    )
    if dest.exists():
        with wave.open(str(dest)) as w:
            return dest, w.getnframes() // 800
    x = samples(path)
    j = np.where(abs(x) > 0.006)[0]
    if len(j) < 100:
        raise ValueError(f"Không nghe thấy giọng đọc {path}")
    x = x[max(0, j[0] - 1800) : j[-1] + 2400]
    x[:90] *= np.linspace(0, 1, 90)
    x[-90:] *= np.linspace(1, 0, 90)
    x *= min(0.097 / np.sqrt(np.mean(x * x)), 0.90 / np.max(abs(x)))
    frames = math.ceil(len(x) / 800) + 12
    if target and target != frames:
        frames = target
        budget = (frames - 12) * 800
        speed = max(0.87, len(x) / budget)
        # atempo preserves pitch. Reserve space for its overlap window.
        if speed > 1 or speed < 0.97:
            if speed > 1.6:
                raise ValueError("Lời đọc quá dài cho thời lượng đã chọn")
            raw = sp.check_output(
                FF
                + [
                    "-f",
                    "f32le",
                    "-ar",
                    "24000",
                    "-ac",
                    "1",
                    "-i",
                    "-",
                    "-af",
                    f"atempo={speed}",
                    "-f",
                    "f32le",
                    "-",
                ],
                input=x.astype("<f4").tobytes(),
            )
            x = np.frombuffer(raw, "<f4")
        if len(x) > frames * 800 - 4200:
            raise ValueError("Không đủ khoảng nghỉ giữa hai câu")
    x = np.pad(x, (4100, frames * 800 - len(x) - 4100))
    if cue:
        effect = samples(AUDIO / f"{cue}.wav")
        a = int(len(x) * 0.36)
        n = min(len(effect), len(x) - a)
        x[a : a + n] += effect[:n] * (0.52 if cue == "tap" else 0.15)
    with wave.open(str(dest), "wb") as w:
        w.setparams((1, 2, 24000, 0, "NONE", ""))
        w.writeframes((np.clip(x, -0.98, 0.98) * 32767).astype("<i2").tobytes())
    return dest, frames


@lru_cache(None)
def font(size, face="segoeuib"):
    path = Path("C:/Windows/Fonts") / f"{face}.ttf"
    if not path.is_file():  # macOS, Linux: the font that comes with the project draws every Vietnamese letter
        weight = "Bold" if face.endswith("b") else "Medium"
        path = Path(__file__).resolve().parents[1] / "resource" / "fonts" / f"BeVietnamPro-{weight}.ttf"
    return ImageFont.truetype(str(path), size)


def put(draw, x, y, s, size, color="white", face="segoeuib", width=615, anchor="lm"):
    while size > 12 and font(size, face).getlength(s) > width:
        size -= 1
    draw.text((x, y), s, font=font(size, face), fill=color, anchor=anchor)


def wrap(s, limit=590):
    for size in range(41, 22, -1):
        lines = [""]
        for word in s.split():
            t = (lines[-1] + " " + word).strip()
            if font(size).getlength(t) > limit:
                lines.append(word)
            else:
                lines[-1] = t
        if len(lines) <= 3:
            return size, lines
    raise ValueError("Câu quá dài")


@lru_cache(1)
def original():
    html = (SRC / "video-studio/Demo-01.html").read_text("utf8")
    frames = json.loads(html.split("const files=")[1].split(";")[0])
    return [Image.open(io.BytesIO(base64.b64decode(f))).convert("RGB") for f in frames]


def captions(story, k, text=None):
    """Transparent full-frame layer. Credits appear once, at the end."""
    im = Image.new("RGBA", (720, 1280), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for y in range(740, 1280) if story.get("local_options", {}).get("captions", True) else ():
        a = int(175 * min(1, (y - 740) / 340) ** 1.45)
        d.line((0, y, 719, y), fill=(3, 10, 17, a))
    s = (text or story["scenes"][k]["narration"]) if story.get("local_options", {}).get("captions", True) else ""
    size, lines = wrap(s, 610) if s else (12, [])
    # Avoid leaving short words alone at the end of a subtitle.
    for i in range(len(lines) - 1, 0, -1):
        while len(lines[i].split()) < len(lines[i - 1].split()) - 1:
            head, _, word = lines[i - 1].rpartition(" ")
            candidate = word + " " + lines[i]
            if not head or font(size).getlength(candidate) > 610:
                break
            lines[i - 1], lines[i] = head, candidate
    for j, line in enumerate(lines):
        d.text(
            (360, 1020 + (j - (len(lines) - 1) / 2) * 56),
            line,
            font=font(size),
            anchor="mm",
            fill="white",
            stroke_width=2,
            stroke_fill="#0a111c",
        )
    if k == len(story["scenes"]) - 1 and story.get("credit"):
        put(d, 360, 1190, story["credit"], 19, "#e1e6eb", "segoeui", anchor="mm")
    return im


def demo_source(k):
    frames = original()[24 * k : 24 * k + 24]
    raw = b"".join(x.tobytes() for x in frames)
    path = CACHE / (hashlib.sha256(raw).hexdigest() + ".mkv")
    if not path.exists():
        sp.run(
            FF
            + [
                "-f",
                "rawvideo",
                "-pix_fmt",
                "rgb24",
                "-s",
                "162x288",
                "-r",
                "8",
                "-i",
                "-",
                "-c:v",
                "ffv1",
                str(path),
            ],
            input=raw,
            check=True,
        )
    return path


def footage(story, k, frames, clips, durations):
    """Use the next clip's opening frames for the dissolve, then resume after them."""
    repeats = [
        min(2, clips[:j].count(clips[j])) for j in range(k, min(k + 2, len(clips)))
    ]
    timing = story["scenes"][k].get("timing")
    current = clips[k]
    options = story.get("local_options", {})
    dissolve = options.get("dissolve", True)
    following = clips[k + 1] if dissolve and k + 1 < len(clips) else None
    overlap = min(8, frames // 4, durations[k + 1] // 4) if following else 0
    skip = min(8, frames // 4, durations[k - 1] // 4) if k and dissolve else 0
    ident = key(
        [inspect.getsource(f) for f in (footage, captions, wrap, put, font)],
        video_encoder(),
        options.get("captions", True),
        story["scenes"][k]["narration"],
        story.get("credit") if k == len(clips) - 1 else "",
        frames,
        skip,
        overlap,
        repeats,
        timing,
        _digest(current),
        _digest(following) if following else None,
        durations[k + 1] if following else None,
    )
    out = CACHE / (ident + ".mp4")
    if out.exists():
        return out
    overlay = out.with_suffix(".png")
    if not timing:
        captions(story, k).save(overlay)
    temp = out.with_suffix(".tmp.mp4")
    args = FF + ["-i", str(current)]

    def scale(i, path, n):
        dur = float(
            sp.check_output(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-show_entries",
                    "format=duration",
                    "-of",
                    "csv=p=0",
                    str(path),
                ]
            )
        )
        return (
            f"[{i}:v]settb=AVTB,setpts=(PTS-STARTPTS)*{n/30/dur},fps=30,"
            f"tpad=stop_mode=clone:stop_duration=1,scale={720+90*repeats[i]}:{1280+160*repeats[i]}:force_original_aspect_ratio=increase,"
            "crop=720:1280,setsar=1,format=yuv420p"
        )

    filters = [
        scale(0, current, frames + skip)
        + f",trim=start_frame={skip}:end_frame={frames+skip},setpts=PTS-STARTPTS[base]"
    ]
    bg = "base"
    if following:
        args += ["-i", str(following)]
        filters.append(
            scale(1, following, durations[k + 1] + overlap)
            + f",trim=end_frame={overlap},format=yuva420p,fade=t=in:s=0:n={overlap-1}:alpha=1,setpts=PTS-STARTPTS+{frames-overlap}[next]"
        )
        filters.append("[base][next]overlay=eof_action=pass:repeatlast=0[blended]")
        bg = "blended"
    if timing:
        edges = [0] + [round(t * 30) for t in timing["cuts"]] + [frames]
        if any(y <= x for x, y in zip(edges, edges[1:])):
            raise ValueError("Mốc phụ đề không hợp lệ")
        for j, text in enumerate(timing["parts"]):
            png = out.with_suffix(f".{j}.png")
            captions(story, k, text).save(png)
            args += ["-i", str(png)]
            idx = (2 if following else 1) + j
            label = f"[cap{j}]" if j < len(timing["parts"]) - 1 else ""
            filters.append(
                f"[{bg}][{idx}:v]overlay=eof_action=repeat:enable='between(n,{edges[j]},{edges[j+1]-1})'{label}"
            )
            bg = f"cap{j}"
    else:
        args += ["-i", str(overlay)]
        last = 2 if following else 1
        filters.append(
            f"[{last}:v]format=rgba,loop=loop=-1:size=1:start=0,setpts=N/(30*TB),fps=30,"
            f"fade=t=in:s=0:n=4:alpha=1,fade=t=out:s={frames-5}:n=4:alpha=1[sub]"
        )
        filters.append(f"[{bg}][sub]overlay=shortest=1")
    sp.run(
        args
        + [
            "-filter_complex",
            ";".join(filters),
            "-an",
            "-frames:v",
            str(frames),
            *video_encoder(),
            "-pix_fmt",
            "yuv420p",
            str(temp),
        ],
        check=True,
    )
    temp.replace(out)
    return out


def render(
    story, voices, clips, out, project, demo=False, seconds=None, *, fixed_frames=None
):
    scenes = []
    total = 0
    marks = []
    if fixed_frames is not None:
        if len(fixed_frames) != len(voices) or (
            seconds and sum(fixed_frames) != 30 * seconds
        ):
            raise ValueError("Mốc lời đọc không khớp với thời lượng video")
        budgets = fixed_frames
    else:
        budgets = (
            review.budgets(voices, seconds)
            if review.active()
            else frame_budget([speech(p)[1] for p in voices], seconds)
        )
    durations = []
    tracks = []
    if demo:
        clips = [demo_source(i) for i in range(len(voices))]
    for k, s in enumerate(story["scenes"]):
        cue = (
            {1: "tap", 5: "done"}.get(k)
            if demo
            else ("done" if k == len(voices) - 1 else None)
        )
        wav, n = speech(voices[k], cue, budgets[k])
        if review.active():
            s["timing"] = json.loads(wav.with_suffix(".timing.json").read_text("utf8"))
        durations.append(n)
        tracks.append(wav)
    for k, (s, n, wav) in enumerate(zip(story["scenes"], durations, tracks)):
        vid = footage(story, k, n, clips, durations)
        print(k + 1, s["label"], n, flush=True)
        marks.append(round(total / 30, 3))
        total += n
        scenes.append(
            dict(
                id=f"s{k+1}", audio=str(wav), footage=str(vid), narration=s["narration"]
            )
        )
    p = VideoProject(CACHE / project)
    spec = p.create_revision(
        dict(
            project_id=project,
            scenes=scenes,
            settings=dict(width=720, height=1280, prepared_h264=True),
        )
    )
    status = p.render(
        on_stage=lambda stage, hit: print(
            stage.key, "cache" if hit else "render", flush=True
        )
    )
    src = status["export"]["path"]
    tmp = out.with_suffix(".part.mp4")
    # Avoid a separate AAC encoder delay for every concatenated scene.
    pcm = out.with_suffix(".mix.wav")
    with wave.open(str(pcm), "wb") as target:
        target.setparams((1, 2, 24000, 0, "NONE", ""))
        for scene in scenes:
            with wave.open(scene["audio"]) as w:
                target.writeframes(w.readframes(w.getnframes()))
    sp.run(
        FF
        + [
            "-i",
            src,
            "-i",
            str(pcm),
            "-stream_loop",
            "-1",
            "-i",
            str(AUDIO / "bed.wav"),
            "-filter_complex",
            f"[2:a]volume={story.get('local_options', {}).get('music', 21)/100},afade=t=out:st={total/30-.52}:d=0.52[bed];[1:a]pan=stereo|c0=c0|c1=c0[voice];[voice][bed]amix=inputs=2:duration=first:normalize=0,highpass=f=55,loudnorm=I=-16:TP=-2:LRA=7,afade=t=in:d=0.1,afade=t=out:st={total/30-.035}:d=0.035[mix]",
            "-map",
            "0:v:0",
            "-map",
            "[mix]",
            "-c:v",
            "copy",
            "-ar",
            "48000",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-metadata:s:a:0",
            "language=vie",
            "-metadata",
            "title=" + story["title"],
            "-metadata",
            "comment="
            + story.get("speaker", "Ly")
            + (
                " / F5-TTS Vietnamese ViVoice hynt CC BY-NC-SA 4.0 | Sound | MoneyPrinterTurbo"
                if story.get("tts") == "f5"
                else " / VieNeu-TTS v3 Turbo pnnbao-ump https://huggingface.co/pnnbao-ump/VieNeu-TTS-v3-Turbo | Sound | MoneyPrinterTurbo"
                if story.get("tts") == "v3"
                else " / VieNeu-TTS pnnbao-ump CC BY-NC 4.0 https://huggingface.co/pnnbao-ump/VieNeu-TTS-0.3B | Sound | MoneyPrinterTurbo"
            ),
            "-movflags",
            "+faststart",
            str(tmp),
        ],
        check=True,
    )
    sp.run(FF + ["-xerror", "-i", str(tmp), "-f", "null", "-"], check=True)
    info = json.loads(
        sp.check_output(
            ["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(tmp)]
        )
    )
    v, a = info["streams"][:2]
    if (v["width"], v["height"], a["codec_name"]) != (720, 1280, "aac") or abs(
        float(v["duration"]) - float(a["duration"])
    ) > 0.13:
        raise RuntimeError("Lệch thời lượng hoặc sai định dạng")
    tmp.replace(out)
    pcm.unlink()
    result = dict(
        revision=spec["revision_id"],
        marks=marks,
        frames=durations,
        seconds=float(v["duration"]),
        cached=sum(z["reused"] for z in status["stages"].values()),
        stages=len(status["stages"]),
    )
    print(result)
    _atomic_json(CACHE / (project + ".json"), result)
    return result
