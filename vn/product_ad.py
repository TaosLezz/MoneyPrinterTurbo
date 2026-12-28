"""Local four-shot product film. All coordinates are in the prepared portrait plate."""

import hashlib
import io
import json
import math
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from concurrent.futures import ThreadPoolExecutor
from collections import deque

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageOps
from filelock import FileLock

from vn.paths import ROOT
from vn.product_music import soundtrack
from vn.product_styles import STYLES, motion, lighting, decoration, accents

SIZE = (1080, 1920)
FPS = 60
FRAMES = 12 * FPS
VERSION = "one-photo-v2"
Y, X = np.mgrid[-240:240, -135:135].astype("f") * 4
VIGNETTE = 0.97 - 0.14 * ((X / 620) ** 2 + (Y / 1150) ** 2)


def decode(data):
    if len(data) > 32 * 1024**2:
        raise ValueError("Ảnh vượt quá 32 MB.")
    try:
        with Image.open(
            io.BytesIO(data), formats=["JPEG", "PNG", "WEBP", "AVIF", "BMP"]
        ) as raw:
            if raw.width * raw.height > 40_000_000 or min(raw.size) < 32:
                raise ValueError("Hãy dùng ảnh từ 32 px mỗi cạnh, tối đa 40 megapixel.")
            im = ImageOps.exif_transpose(raw).convert("RGBA")
    except (OSError, Image.DecompressionBombError, SyntaxError) as exc:
        raise ValueError(
            "Không đọc được ảnh. Hãy thử xuất lại dưới dạng JPG hoặc PNG."
        ) from exc
    bounds = im.getbbox()
    if not bounds:
        raise ValueError("Ảnh trong suốt hoàn toàn.")
    im = im.crop(bounds)
    if im.getchannel("A").getextrema()[0] < 255:
        bg = Image.new("RGB", im.size, (50, 43, 46))
        bg.paste(im, mask=im.getchannel("A"))
        return bg
    return im.convert("RGB")


def subject(im):
    """Estimate foreground on a uniform backdrop. Keep the full photo when unsure."""
    thumb = np.array(im.resize((128, 128)), dtype="f")
    edges = np.concatenate([thumb[0], thumb[-1], thumb[:, 0], thumb[:, -1]])
    base = np.median(edges, axis=0)
    if np.percentile(abs(edges - base), 85) > 24:
        return (0, 0, *im.size)
    y, x = np.where(np.max(abs(thumb - base), axis=2) > 30)
    if len(x) < 100:
        return (0, 0, *im.size)
    a, b = np.percentile(x, [0.25, 99.75])
    c, d = np.percentile(y, [0.25, 99.75])
    return (
        max(0, a - 4) * im.width / 128,
        max(0, c - 4) * im.height / 128,
        min(128, b + 5) * im.width / 128,
        min(128, d + 5) * im.height / 128,
    )


def prepare(im):
    a, b, c, d = subject(im)
    ratio = min(984 / (c - a), 1380 / (d - b), 3600 / max(im.size))
    width, height = max(1, round(im.width * ratio)), max(1, round(im.height * ratio))
    pic = im.resize((width, height), Image.Resampling.LANCZOS)
    left = round(540 - (a + c) * ratio / 2)
    top = round(960 - (b + d) * ratio / 2)
    plate = ImageOps.fit(im, (90, 160)).filter(ImageFilter.GaussianBlur(7)).resize(SIZE)
    plate = plate.point(lambda v: v * 0.55)
    # Soften the photograph's boundaries where it meets the extended backdrop.
    rim = min(44, min(pic.size) // 8)
    mask = Image.new("L", pic.size, 255)
    if rim:
        draw = ImageDraw.Draw(mask)
        for i in range(rim):
            draw.rectangle(
                (i, i, width - 1 - i, height - 1 - i), outline=round(255 * i / rim)
            )
    plate.paste(pic, (left, top), mask)
    w, h = (c - a) * ratio, (d - b) * ratio
    # In two bands pick textured areas, not a fixed position on a perfume bottle.
    lum = np.array(plate.convert("L").resize((135, 240)), dtype="f")
    dy, dx = np.gradient(lum)
    energy = np.hypot(dx, dy)
    yy, xx = np.mgrid[:240, :135] * 8
    targets = []
    for side, level in ((0.14, -0.25), (-0.23, 0.24), (0, 0)):
        weight = np.exp(
            -(((xx - 540 - side * w) / max(w * 0.27, 1)) ** 2)
            - ((yy - 960 - level * h) / max(h * 0.21, 1)) ** 2
        )
        score = weight * (energy + 1)
        targets.append(
            (
                float((score * xx).sum() / score.sum()),
                float((score * yy).sum() / score.sum()),
            )
        )
    return plate, targets


def caption(rows):
    canvas = Image.new("L", SIZE)
    draw = ImageDraw.Draw(canvas)
    for text, y, size, face in rows:
        if not text:
            continue
        fp = Path("C:/Windows/Fonts") / face
        if not fp.exists():
            fp = ROOT / "resource/fonts/BeVietnamPro-Medium.ttf"
        font = ImageFont.truetype(str(fp), size)
        width = draw.textlength(text, font)
        if width > 940:
            font = font.font_variant(size=max(10, int(size * 935 / width)))
        draw.text((540, y), text, 255, font=font, anchor="mm")
    return canvas


def titles(name, detail, slogan, style="luxury"):
    font = STYLES[style].font
    sub = "timesi.ttf" if style == "luxury" else font
    return [
        caption([(name, 222, 82, font)]),
        caption([(detail, 305, 83, sub)]),
        None,
        caption([(name, 178, 106, font), (slogan, 1690, 68, sub)]),
    ]


def bell(x):
    return 1 / (1 + x * x) ** 2


def frame(n, plate, targets, text, style="luxury", art=None):
    spec = STYLES[style]
    t = n / FPS
    k = min(3, n // 144)
    u = (n - 144 * k) / (288 if k == 3 else 144)
    zoom = (
        2.62 - 0.53 * u,
        2.98 - 0.48 * u,
        1.55 + 0.58 * (1 - u) ** 3,
        1 + 0.095 * (1 - u) ** 5,
    )[k]
    angle = (-0.15 + 0.13 * u, 0.12 - 0.12 * u, 0.095 * (1 - u) ** 2, 0)[k]
    if style != "luxury":
        zoom, angle = motion(style, k, u)
    a, b = math.cos(angle) / zoom, math.sin(angle) / zoom
    cx, cy = targets[k] if k < 3 else (540, 960)
    if k < 3:
        ex, ey = abs(a) * 540 + abs(b) * 960, abs(a) * 960 + abs(b) * 540
        cx = min(1080 - ex, max(ex, cx + (u - 0.5) * (85 if k != 1 else -110)))
        cy = min(1920 - ey, max(ey, cy + 58 * (u - 0.5)))
    photo = plate.transform(
        SIZE,
        Image.Transform.AFFINE,
        (a, b, cx - a * 540 - b * 960, -b, a, cy + b * 540 - a * 960),
        Image.Resampling.BILINEAR,
    )
    ray = bell((X + 0.31 * Y - (u - 0.45) * 1540) / 115)
    light = VIGNETTE + 0.32 * ray
    overlay = None
    if style != "luxury":
        light, overlay = lighting(style, X, Y, u, VIGNETTE)
    if k == 0 and style == "luxury":
        light *= 0.26 + 0.74 * np.clip(u * 1.8 + 0.00041 * X, 0, 1)
    if text[k] is not None:
        light *= 1 - 0.68 * np.clip((-Y - 405) / 290, 0, 1)
    if k == 3:
        light *= 1 - 0.76 * np.clip((Y - 455) / 230, 0, 1)
    fade = min(1, (t + 0.045) * 3.3, (12.1 - t) * 2.6)
    mask = Image.fromarray(np.uint8(np.minimum(light, 1) * 255 * fade)).resize(
        SIZE, Image.Resampling.BILINEAR
    )
    photo = Image.composite(photo, Image.new("RGB", SIZE), mask)
    flash = sum(
        bell((t - cut) * speed) for cut, speed in ((2.4, 12), (4.8, 11), (7.2, 7))
    )
    x, y = X - (235 if k % 2 == 0 else -240), Y + 175
    glint = bell((t - (1.23, 3.74, 5.96, 8.78)[k]) * 3.3)
    flare = glint * (
        155 / (1 + (x * x + y * y) * 0.00012)
        + 280 * bell(y / 4) * bell(x / 140)
        + 210 * bell(x / 4) * bell(y / 70)
    )
    add = fade * (flare + flash * (58 + 120 * bell((Y + 0.44 * X) / 400)) + ray * 32)
    if overlay is not None:
        add = fade * (
            overlay + flash * (88 if style in ("tech", "sport", "fashion") else 36)
        )
    glow = Image.fromarray(np.uint8(np.minimum(np.broadcast_to(add, X.shape), 255)))
    tint = ImageOps.colorize(glow, "black", spec.accent).resize(
        SIZE, Image.Resampling.BILINEAR
    )
    photo = ImageChops.add(photo, tint)
    if style != "luxury":
        accents(photo, plate, style, k, u, t, fade)
    if k == 3 and art is not None:
        photo.paste(
            art, mask=art.getchannel("A").point(lambda v: v * min(1, u * 7) * fade)
        )
    if text[k] is not None:
        alpha = max(0, min(1, (u - 0.075) * 4, 1 if k == 3 else (0.99 - u) * 6)) * fade
        photo.paste(spec.ink, mask=text[k].point(lambda v: v * alpha))
    return photo


def render(
    data, copy, output, progress=lambda n: None, *, style="luxury", direction=None
):
    spec = STYLES[style]
    digest = hashlib.sha256(
        data + json.dumps([VERSION, style, *copy]).encode()
    ).hexdigest()[:24]
    if direction:
        digest = hashlib.sha256(
            (digest + "director-v1" + json.dumps(direction, sort_keys=True)).encode()
        ).hexdigest()[:24]
    output.mkdir(parents=True, exist_ok=True)
    path = output / f"Quang-cao-{digest}.mp4"
    with FileLock(str(output / ".product-ad.lock"), timeout=0):
        if path.is_file() and path.stat().st_size:
            return path
        if direction:
            from vn.product_director import Film, TEMPOS

            film = Film(decode(data), direction, copy)
            make_frame = film.frame
            beat = TEMPOS[direction["score"]]
        else:
            from functools import partial

            plate, targets = prepare(decode(data))
            text = titles(*copy, style=style)
            art = decoration(style) if style != "luxury" else None
            make_frame = partial(
                frame, plate=plate, targets=targets, text=text, style=style, art=art
            )
            beat = spec.beat
        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg:
            from imageio_ffmpeg import get_ffmpeg_exe

            ffmpeg = get_ffmpeg_exe()
        with TemporaryDirectory(dir=output) as tmp:
            audio = Path(tmp) / "score.wav"
            video = Path(tmp) / "film.tmp"
            soundtrack(audio, spec.pitch, beat)
            cmd = [
                ffmpeg,
                "-v",
                "error",
                "-nostdin",
                "-f",
                "rawvideo",
                "-pix_fmt",
                "rgb24",
                "-s",
                "1080x1920",
                "-r",
                str(FPS),
                "-i",
                "-",
                "-i",
                str(audio),
                "-vf",
                "scale=out_color_matrix=bt709,format=yuv420p",
                "-colorspace",
                "bt709",
                "-color_trc",
                "bt709",
                "-color_primaries",
                "bt709",
                "-c:v",
                "libx264",
                "-threads",
                "5",
                "-preset",
                "veryfast",
                "-crf",
                "16",
                "-c:a",
                "aac",
                "-b:a",
                "256k",
                "-movflags",
                "+faststart",
                "-f",
                "mp4",
                str(video),
            ]
            with subprocess.Popen(
                cmd,
                stdin=subprocess.PIPE,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            ) as proc:
                with proc.stdin, ThreadPoolExecutor(3) as pool:
                    pending = deque()
                    for n in range(FRAMES):
                        pending.append(pool.submit(make_frame, n))
                        if len(pending) >= 4:
                            proc.stdin.write(pending.popleft().result().tobytes())
                        if n % 12 == 0:
                            progress(n)
                    for job in pending:
                        proc.stdin.write(job.result().tobytes())
                if proc.wait() != 0 or not video.stat().st_size:
                    raise RuntimeError("FFmpeg không xuất được MP4.")
            video.replace(path)
    return path
