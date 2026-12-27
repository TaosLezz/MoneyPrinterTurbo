"""Original three-part score and compositing for freshly generated frames only."""

import math, random, subprocess, wave, shutil
import numpy as np
from PIL import Image, ImageDraw, ImageOps

W, H = 1280, 720


def score(path, seed):
    rate = 44100
    n = rate * 12
    rng = np.random.default_rng(seed)
    t = np.arange(n) / rate
    mix = np.zeros(n)
    noise = rng.normal(0, 1, n)
    air = np.convolve(noise, np.ones(130) / 11.4, "same")
    mix += 0.014 * air
    for j, note in enumerate(
        [
            50,
            53,
            55,
            57,
            58,
            60,
            62,
            65,
            64,
            60,
            57,
            53,
            50,
            57,
            62,
            69,
            65,
            62,
            57,
            53,
            55,
            60,
            64,
            67,
            69,
            74,
            72,
            69,
            65,
            62,
            57,
            53,
            50,
            57,
            62,
            69,
        ]
    ):
        k = int(j * rate / 3)
        u = t[: min(rate * 2, n - k)]
        f = 440 * 2 ** ((note - 69) / 12)
        mix[k : k + len(u)] += (
            0.085
            * (
                np.sin(6.283 * f * u)
                + 0.32 * np.sin(12.58 * f * u)
                + 0.12 * np.sin(18.92 * f * u)
            )
            * np.exp(-u * 3.8)
            * (1 - np.exp(-u * 80))
        )
    for j, f in enumerate([73.42, 58.27, 65.41, 73.42]):
        x = t - j * 8 / 3
        mix += 0.13 * air * np.exp(-(((x + 0.095) / 0.12) ** 2))
        a = np.maximum(x, 0)
        mix += (
            0.36
            * np.sin(2 * np.pi * (49 * a - 2 * np.exp(-22 * a)))
            * np.exp(-a * 8)
            * (x > 0)
        )
        for r in [1, 1.5, 2, 2.003, 3.005, 4]:
            mix += (
                0.052
                * np.sin(2 * np.pi * f * r * a + 0.17 * np.sin(9 * a))
                * np.minimum(1, a * 4)
                * np.exp(-a * 0.84)
            )
    gain = np.minimum(1, np.minimum(t * 6, (12 - t) * 1.2))
    with wave.open(str(path), "wb") as stream:
        stream.setparams((2, 2, rate, 0, "NONE", ""))
        stream.writeframes(
            (
                np.tanh(
                    np.stack([mix, 0.87 * mix + 0.13 * np.roll(mix, 580)], axis=1) * 1.6
                )
                * gain[:, None]
                * 30000
            )
            .astype("<i2")
            .tobytes()
        )


def fx(im, j, t, seed):
    rng = random.Random(seed + j)
    dr = ImageDraw.Draw(im, "RGBA")
    c = [(93, 215, 255), (255, 124, 27), (132, 250, 171)][j]
    for k in range(88):
        speed = rng.uniform(0.5, 1.4)
        x = (rng.uniform(0, 1500) + [90, 36, -350][j] * speed * t) % 1500 - 110
        y = (
            rng.uniform(0, 900)
            + [-104, -205, 32][j] * speed * t
            + 43 * math.sin(3 * t + k)
        ) % 900 - 90
        r = rng.uniform(1, 6)
        if abs(x - 640) < 240 and y < 537:
            continue
        if j == 0:
            dr.ellipse(
                (x - r, y - r, x + r, y + r),
                c + (45,),
                outline=(235, 255, 255, 167),
                width=1,
            )
            dr.ellipse((x - r * 0.65, y - r * 0.75, x, y), (255, 255, 255, 209))
        elif j == 1:
            dr.line((x, y, x - 3, y + 2 * r), c + (202,), width=int(r))
        else:
            dr.polygon(
                [
                    (x - r * 2, y),
                    (x, y + r * math.cos(t * 7 + k)),
                    (x + r * 2, y - 5),
                    (x, y - 3),
                ],
                c + (185,),
            )
    for i in range(4):
        q = (t * 0.62 + i * 0.25) % 1
        coords = [
            (
                x,
                775
                - 172 * q
                + 68 * math.sin(4 * q + x * 0.005 + j)
                + 0.00023 * x * (1280 - x),
            )
            for x in range(-5, 1290, 7)
        ]
        dr.line(
            coords, c + (round(155 * math.sin(q * math.pi)),), width=round(1 + 7 * q)
        )
    return im


def compose(folder, seed):
    ff = shutil.which("ffmpeg")
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    score(folder / "track.wav", seed)
    for j in range(3):
        # Motion-compensated inbetweens, only between frames of the same shot.
        subprocess.run(
            [
                ff,
                "-v",
                "error",
                "-n",
                "-nostdin",
                "-framerate",
                "6",
                "-start_number",
                "0",
                "-i",
                f"s{j}-%02d.png",
                "-vf",
                "tpad=stop_mode=clone:stop=4,minterpolate=fps=24:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1",
                "-frames:v",
                "64",
                "-start_number",
                "0",
                f"i{j}-%02d.png",
            ],
            cwd=folder,
            check=True,
            timeout=150,
            creationflags=flags,
        )

    def read(j, i):
        with Image.open(folder / f"i{j}-{i:02d}.png") as im:
            return ImageOps.fit(im.convert("RGB"), (W, H), Image.Resampling.LANCZOS)

    cmd = [
        ff,
        "-v",
        "error",
        "-nostdin",
        "-n",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        "1280x720",
        "-framerate",
        "24",
        "-i",
        "pipe:0",
        "-i",
        "track.wav",
        "-vf",
        "fade=in:0:7,fade=out:267:21,vignette=PI/5",
        "-threads",
        "6",
        "-c:v",
        "libx264",
        "-crf",
        "16",
        "-preset",
        "veryfast",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-movflags",
        "+faststart",
        "movie.mp4",
    ]
    masks = []
    for j in range(3):
        x = j * 427
        mask = Image.new("L", (W, H))
        ImageDraw.Draw(mask).polygon(
            [(x + 49, 0), (x + 472, 0), (x + 378, H), (x - 45, H)], 255
        )
        masks.append(mask)
    with subprocess.Popen(
        cmd, stdin=subprocess.PIPE, cwd=folder, creationflags=flags
    ) as proc:
        for n in range(288):
            j, i = divmod(n, 64)
            if n < 192:
                im = fx(read(j, i), j, n / 24, seed)
                if i < 4 and j:
                    im = Image.blend(
                        im, Image.new("RGB", im.size, "#fff6db"), 0.48 * (1 - i / 4)
                    )
            else:
                im = Image.new("RGB", (W, H), "#fffcec")
                i = n - 192
                for k in range(3):
                    shot = read(k, round(i * 63 / 95))
                    im.paste(
                        shot.crop((370, 0, 910, H)),
                        (k * 427 - 56, 0),
                        masks[k].crop((k * 427 - 56, 0, k * 427 + 484, H)),
                    )
                if i < 9:
                    im = Image.blend(
                        im,
                        Image.new("RGB", im.size, "#d5faff"),
                        0.78 * (1 - i / 9) ** 2,
                    )
            proc.stdin.write(im.tobytes())
        proc.stdin.close()
        if proc.wait(timeout=60):
            raise ValueError("Không mã hóa được phim.")
