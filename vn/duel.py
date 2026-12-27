"""Original procedural martial arts short. All times in seconds."""

import math, random, subprocess, tempfile, wave, shutil
from math import sin, cos, pi
from pathlib import Path
from functools import lru_cache
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

W, H = 1920, 1080
FPS = 30
S = 1.5
INK = "#0b1923"
IVORY = "#fff6c8"
HITS = (5.3, 6.65, 10.1, 11.15, 13.45)


def ease(x):
    x = max(0, min(1, x))
    return x * x * (3 - 2 * x)


def ramp(t, a, b):
    return ease((t - a) / (b - a))


def pts(seq):
    return [(round(x * S), round(y * S)) for x, y in seq]


@lru_cache(maxsize=4)
def landscape(scene):
    rng = random.Random(657 + scene)
    y, x = np.mgrid[:H, :W].astype("f") / S
    cx = [640, 910, 640, 370][scene]
    cy = [295, 270, 314, 310][scene]
    r = [179, 275, 211, 188][scene]
    d = np.hypot(x - cx, y - cy)

    def mix(a, b, f):
        return (
            np.array(a, dtype="f")
            + (np.array(b, dtype="f") - a) * np.clip(f, 0, 1)[:, :, None]
        )

    base = mix([29, 65, 83], [248, 181, 121], (y + 105) / 590)
    base += np.exp(-d[:, :, None] / 265) * [76, 38, 8]
    sky = np.where(
        (d < r)[:, :, None],
        mix([255, 249, 199], [250, 133, 66], (y - cy + r) / (2 * r)),
        base,
    )
    im = Image.fromarray(np.uint8(np.clip(sky, 0, 255)))
    dr = ImageDraw.Draw(im, "RGBA")
    for j in range(85):
        a, b = rng.randrange(1280), rng.randrange(40, 455)
        dr.ellipse(
            pts([(a - 150, b), (a + rng.randrange(20, 380), b + rng.uniform(0.5, 5))]),
            (255, 221, 174, rng.randrange(10, 65)),
        )
    for j, c in enumerate(["#bc8270", "#996563", "#654e57", "#354052", "#172e3d"]):
        ph = rng.random() * 8
        line = []
        for a in range(-2, 1284, 2):
            b = (
                340
                + 49 * j
                - abs(a - 640) * 0.25
                + 52 * sin(a / 137 + ph)
                + 24 * cos(a / 48 + ph)
                + 8 * cos(a / 13)
                + rng.uniform(-4, 4)
            )
            line.append((a, b))
            if j >= 2 and rng.random() < 0.35:
                h = rng.uniform(4, 9 * j)
                dr.polygon(pts([(a - 4, b + 6), (a, b - h), (a + 3, b + 7)]), c)
        dr.polygon(pts(line + [(1282, 620), (-2, 620)]), c)
        for k in range(75):
            a = rng.uniform(0, 1280)
            b = 309 + j * 53 + rng.uniform(-21, 54)
            dr.ellipse(
                pts([(a - 235, b), (a + 192, b + rng.uniform(1, 16))]),
                (255, 224, 178, rng.randrange(4, 24)),
            )
    # A distant pagoda
    a = 1030 if scene != 1 else 235
    for i in range(4):
        b = 442 - 31 * i
        w = 59 - i * 9
        dr.rectangle(pts([(a - w * 0.48, b), (a + w * 0.48, b + 39)]), "#253341")
        for sign in (-1, 1):
            dr.polygon(
                pts(
                    [
                        (a, b - 32),
                        (a + sign * w * 0.55, b - 9),
                        (a + sign * w, b - 12),
                        (a + sign * w * 0.8, b - 2),
                        (a, b + 4),
                    ]
                ),
                "#253341",
            )
        for k in (-1, 0, 1):
            dr.rectangle(
                pts([(a + k * 10 - 2, b + 6), (a + k * 10 + 2, b + 14)]), "#f6ad62"
            )
    dr.line(pts([(a, 327), (a, 291)]), "#253341", 3)
    water = mix([113, 105, 99], [6, 26, 41], (y - 540) / 133)
    water += np.exp(-abs(x - cx)[:, :, None] / 160) * [105, 39, 3]
    im.paste(Image.fromarray(np.uint8(water[825:])), (0, 825))
    dr = ImageDraw.Draw(im, "RGBA")
    for _ in range(1600):
        a = rng.uniform(0, 1280)
        b = rng.uniform(550, 720)
        dr.line(
            pts([(a, b), (a + rng.uniform(6, 110), b)]),
            (7, 21, 36, rng.randrange(10, 95)),
            rng.randrange(1, 4),
        )
    arr = np.asarray(im, dtype="f")
    arr += np.random.default_rng(9).normal(0, 2.7, (H, W, 1)).astype("f")
    return Image.fromarray(np.uint8(arr.clip(0, 255)))


def fighter(dr, x, y, f, z, t, angle, lean, run, air, red, drawn=1):
    cloth = "#c53427" if red else "#64d9d1"
    rim = "#ffad64" if red else "#caffef"
    mid = "#3d2029" if red else "#164052"

    def p(a, b):
        return (x + z * f * a, y + z * b)

    def poly(q, c=INK):
        dr.polygon(pts([p(*i) for i in q]), c)

    def line(q, c, w):
        dr.line(pts([p(*i) for i in q]), c, max(1, int(S * z * w)), joint="curve")

    def oval(a, b, w, h, c):
        dr.ellipse(pts([p(a - f * w, b - h), p(a + f * w, b + h)]), c)

    # Hinged knees, trailing fabric and boots
    for i in [-1, 1]:
        u = i * cos(t * 12)
        a = i * (34 + lean * 26) * (1 - run) + run * u * 77 - air * 18
        b = -run * max(0, i * sin(t * 12)) * 42 - air * (36 - 20 * i)
        k = (a * 0.52 + 16 + air * 25, b * 0.55 - 32)
        line([(0, -71), k, (a, b - 5)], INK, 14)
        poly([(-13, -79), (13, -76), (k[0] + 11, k[1]), (k[0] - 11, k[1] + 5)])
        poly(
            [(a - 8, b - 12), (a + 7, b - 9), (a + 19, b - 3), (a + 18, b), (a - 8, b)]
        )
        line([(a - 6, b - 15), (a + 6, b - 17)], mid, 3)
    h = lean * 38
    for j in (0, 1):
        length = 99 + lean * 54 + j * 36
        q = [
            (
                h - 4 - i * length / 24,
                -127
                + j * 7
                - i * (0.25 + lean * 0.6)
                + i * 0.64 * sin(i * 0.32 - 8 * t + j),
            )
            for i in range(25)
        ]
        poly(
            q + [(a, b + 12 - i * 0.42) for i, (a, b) in reversed(list(enumerate(q)))],
            cloth if j else mid,
        )
    poly(
        [
            (h - 14, -131),
            (h + 16, -123),
            (14, -74),
            (28, -44),
            (-50 - lean * 56, -22 + air * 10),
            (-28, -49),
            (-78 - lean * 38, -35),
            (-16, -79),
        ]
    )
    poly([(h - 14, -122), (-5, -71), (-53 - lean * 44, -33), (-15, -78)], mid)
    poly([(h + 12, -127), (h - 3, -108), (0, -79), (h + 7, -108)], mid)
    line([(-16, -76), (12, -79)], cloth, 6)
    line([(-14, -73), (-51 - lean * 56, -40)], cloth, 2)
    # Rear arm
    poly(
        [
            (h - 9, -124),
            (-29, -102),
            (-50 - lean * 29, -108),
            (-58 - lean * 23, -84),
            (-24, -82),
            (h, -102),
        ]
    )
    line([(h - 9, -124), (-29, -102), (-61 - lean * 25, -105)], mid, 4)
    # Face, topknot, hat
    oval(h, -141, 15, 20, INK)
    oval(h - 6, -165, 7, 8, INK)
    poly([(h + 10, -146), (h + 18, -136), (h + 12, -136)])
    line([(h + 6, -140), (h + 14, -141)], rim, 1.6)
    poly([(h - 19, -131), (h + 14, -134), (h + 12, -125), (h - 10, -119)], cloth)
    if red:
        poly([(h - 44, -147), (h - 8, -166), (h + 43, -141), (h + 6, -144)])
        line([(h - 44, -147), (h - 8, -166), (h + 43, -141)], "#e3995d", 1)
    else:
        poly(
            [
                (h - 4, -159),
                (h - 25, -156),
                (h - 57, -147 + 6 * sin(8 * t)),
                (h - 29, -148),
                (h - 17, -138),
            ]
        )
        line([(h - 18, -148), (h + 16, -145)], cloth, 3)
    # Wrist and tapered steel
    a = h + 15 + 38 * drawn
    b = -89 - 14 * drawn + sin(angle) * 20
    poly(
        [
            (h + 2, -120),
            (a - 4, b - 10),
            (a + 3, b + 6),
            (a - 18, b + 23),
            (h - 5, -94),
        ],
        mid,
    )
    line([(h + 7, -117), (a - 3, b - 4)], INK, 10)
    line([(a - 10, b - 7), (a - 11, b + 7)], cloth, 4)

    def sword(l, w):
        return (
            a + l * cos(angle) - w * sin(angle),
            b + l * sin(angle) + w * cos(angle),
        )

    line([sword(-23, 0), sword(11, 0)], INK, 6)
    line([sword(9, -10), sword(9, 10)], "#eab465", 4)
    end = 12 + 101 * drawn
    poly([sword(11, -3), sword(end, -5), sword(end - 10, 0), sword(11, 3)], rim)
    line([sword(11, -2), sword(end, -5)], IVORY, 1.8)
    oval(a, b, 6, 6, INK)


def frame(t, moon=False):
    scene = 0 if t < 2.6 else 1 if t < 4 else 2 if t < 8 else 3 if t < 12 else 2
    im = landscape(scene).copy()
    dr = ImageDraw.Draw(im, "RGBA")
    rng = random.Random(104)
    cx = [640, 910, 640, 370][scene]
    for j in range(235):
        b = rng.uniform(551, 714)
        a = cx + rng.gauss(0, 66) + 15 * sin(b + t * 3)
        dr.line(
            pts([(a, b), (a + rng.uniform(4, 68), b)]),
            (255, 197, 109, int(92 + 80 * sin(t * 4 + j))),
            rng.randrange(1, 5),
        )
    for j in range(10):
        a = (100 + 37 * j + 21 * t) % 1360 - 45
        b = 144 + 38 * sin(j * 0.7) + 9 * sin(j + t)
        dr.line(
            pts(
                [
                    (a - 8, b + 4 * sin(t * 6 + j)),
                    (a, b + 3),
                    (a + 8, b + 4 * sin(t * 6 + j)),
                ]
            ),
            "#273343",
            2,
        )
    nearest = min(HITS, key=lambda h: abs(h - t))
    dt = t - nearest
    impact = math.exp(-abs(dt) * 15)
    people = []
    for f in [1, -1]:
        red = f == 1
        air = run = 0
        z = 1.12
        lean = 0.12
        y = 585
        a = -0.23
        drawn = ramp(t, 2.85, 3.46)
        if t < 2.6:
            x = 640 - f * (411 - t * 20)
            drawn = 0
        elif t < 4:
            if not red:
                continue
            z = 3.42 + 0.35 * (t - 2.6)
            x = 351
            y = 813
            a = 0.16 - 0.58 * drawn
            lean = 0.1 + 0.42 * drawn
        elif t < 8:
            u = min(1, (t - 4) / 2.55)
            air = 4 * u * (1 - u)
            y -= air * (263 + f * 32)
            x = 640 - f * (
                151
                + 319 * (1 - air)
                + 200 * ramp(t, 5.36, 6.1) * (1 - ramp(t, 6.08, 6.65))
                - 319 * ramp(t, 6.1, 6.65)
                + 105 * ramp(t, 6.7, 7.8)
            )
            lean = 0.8
            run = 0.8 * (1 - air) * (1 - ramp(t, 6.4, 6.7))
            a = (
                -1.86
                + 1.58 * ramp(t, 4.88, 5.32)
                + f * 0.43
                - 1.42 * ramp(t, 5.56, 6.18)
                + 1.4 * ramp(t, 6.3, 6.65)
            )
            if t > 6.55:
                a = -0.32 + 0.61 * ramp(t, 6.7, 7.7)
        elif t < 12:
            run = 1
            lean = 1
            y -= abs(sin(12 * t)) * 13
            x = 640 - f * (152 + min(235, abs(dt) * 182)) + 100 * sin(3 * (t - 10.1))
            a = (
                -1.62
                + 1.46 * ramp(dt, -0.38, 0.02)
                + 0.7 * ramp(dt, 0.05, 0.28)
                - 2.16 * ramp(dt, 0.28, 0.52)
            )
        else:
            u = ramp(t, 12.85, 14.45)
            x = 640 - f * (460 - 920 * u)
            lean = 0.98 - 0.85 * ramp(t, 14.35, 16)
            run = ramp(t, 12, 12.74) * (1 - ramp(t, 14, 14.55))
            y -= abs(sin(12 * t)) * run * 14
            a = -1.75 + 2.02 * ramp(t, 13.08, 13.57)
            drawn = 1 - ramp(t, 15.35, 16.28)
            if not red:
                y += 8
        y += 2 * sin(4 * t + f)
        people.append((x, y, f, z, t, a, lean, run, air, red, drawn))
        if z < 2:
            for j in range(7):
                q = (t * 0.65 + j / 7) % 1
                w = 17 + q * 121
                dr.ellipse(
                    pts([(x - w, 585 - 9 * q), (x + w, 587 + 11 * q)]),
                    (255, 221, 151, int(110 * (1 - q) * (1 - air))),
                    2,
                )
            for j in range(45):
                u = (t * 2 + rng.random()) % 1
                b = 585 - u * (1 - u) * rng.uniform(35, 285) * max(run, impact)
                v = x - f * (u * rng.uniform(50, 212) + rng.uniform(-37, 33))
                dr.line(
                    pts([(v, b), (v + f * 5, b + 3 - 6 * u)]),
                    (255, 241, 192, int(190 * (1 - u) * (1 - air))),
                    3,
                )
    for args in people:
        fighter(dr, *args)
    if scene != 1:
        strip = ImageOps.flip(im.crop((0, round(450 * S), W, round(585 * S))))
        for j in range(0, 201, 4):
            dx = int(16 * sin(t * 6 + j * 0.27) + 5 * cos(j))
            im.paste(
                strip.crop((0, j, W, j + 4)),
                (dx, 878 + j),
                Image.new("L", (W, 4), max(0, 102 - j // 2)),
            )
    if -0.26 < dt < 0.6:
        xx = 640 + (100 * sin(3 * (t - 10.1)) if scene == 3 else 0)
        yy = 166 if nearest == 5.3 else 443
        if nearest == 13.45:
            yy = 413
        for f in (-1, 1):
            col = (255, 91, 38) if f == 1 else (92, 249, 255)
            q = ramp(dt, -0.26, 0.15)
            for j in range(36):
                ang = -1.55 + q * 2.15 - j * 0.028
                v = xx - f * 170
                seq = [
                    (
                        v + f * 184 * cos(ang - k * 0.008),
                        yy + 175 * sin(ang - k * 0.008),
                    )
                    for k in range(6)
                ]
                dr.line(
                    pts(seq),
                    col + (int(225 * (1 - j / 36) * (1 - ramp(dt, 0, 0.28))),),
                    max(1, int((1 - j / 36) * 17)),
                )
        if dt >= -0.0001:
            for j in range(145):
                ang = rng.random() * pi * 2
                speed = rng.uniform(160, 1280)

                def spark(u):
                    return (
                        xx + cos(ang) * speed * u,
                        yy + sin(ang) * speed * u * 0.67 + 325 * u * u,
                    )

                dr.line(
                    pts([spark(dt * 0.87), spark(dt)]),
                    (255, rng.randint(145, 246), 100, int(255 * (1 - dt / 0.6) ** 2)),
                    rng.randrange(1, 5),
                )
            for radius in (112, 68, 32, 13):
                d = radius * impact
                dr.ellipse(
                    pts([(xx - d, yy - d), (xx + d, yy + d)]), (255, 242, 176, 60)
                )
            dr.line(pts([(xx - 540 * impact, yy), (xx + 540 * impact, yy)]), IVORY, 3)
    # Foreground petals
    for j in range(64):
        a = (rng.uniform(0, 1490) + t * (74 + 3 * j)) % 1490 - 115
        b = (rng.uniform(0, 830) + t * 34 + 28 * cos(j + t * 2)) % 830 - 50
        w = 3 + j * 0.09
        dr.polygon(
            pts(
                [
                    (a - w, b - 4),
                    (a, b + sin(j + t * 4) * 5),
                    (a + w, b + 2),
                    (a, b + 2),
                ]
            ),
            "#b12a20" if j % 3 else "#572433",
        )
    if t < 2.6 or t >= 15:
        fade = (
            ramp(t, 0.18, 0.78) * (1 - ramp(t, 1.78, 2.43))
            if t < 3
            else ramp(t, 15, 15.8)
        )
        overlay = im.copy()
        title = ImageDraw.Draw(overlay)
        for b, string, size in [
            (228, "K I Ế M   Ả N H", 62),
            (296, "T R Ê N   M Ặ T   H Ồ", 21),
        ]:
            try:
                font = ImageFont.truetype("times.ttf", round(size * S))
            except OSError:
                font = ImageFont.load_default(size=int(size * S))
            title.text((960, b * S), string, font=font, anchor="mm", fill=INK)
        im = Image.blend(im, overlay, fade)
    if t < 0.4 or t > 17.25:
        im = Image.blend(
            Image.new("RGB", im.size, INK),
            im,
            min(ramp(t, 0, 0.4), 1 - ramp(t, 17.25, 18)),
        )
    if moon:
        im = im.point(
            [
                int(min(255, v * scale))
                for scale in (0.62, 1.01, 1.43)
                for v in range(256)
            ]
        )
    return im


def sound(path):
    rate = 48000
    rng = np.random.default_rng(191)
    n = 18 * rate
    t = np.arange(n) / rate
    noise = rng.standard_normal(n)
    wind = np.convolve(noise, np.ones(160) / 13, "same")
    hiss = np.convolve(noise, np.ones(8) / 3, "same")
    mix = 0.024 * wind * (1 + 0.4 * np.sin(t * 2)) + 0.003 * noise
    for hit in (3.28, *HITS, 15.9):
        u = t - hit
        mix += np.exp(-(((u + 0.12) / 0.116) ** 2)) * (0.13 * wind + 0.052 * hiss)
        v = np.maximum(0, u)
        for k, hz in enumerate([1541, 2153, 3607, 4800]):
            mix += (
                0.092
                * np.sin(2 * pi * hz * (1 + 0.05 * sin(hit)) * v)
                * np.exp(-v * (3 + k * 2))
            )
        if hit in HITS:
            mix += (
                0.48
                * np.sin(2 * pi * (46 * v - 2 * np.exp(-v * 29)))
                * np.exp(-v * 11)
                * (u >= 0)
            )
            mix += noise * (u >= 0) * np.exp(-v * 61) * 0.18
    for step in [4.02, 6.53, *np.arange(8, 11.96, 0.257), 12.84, 14.25]:
        u = t - step
        mix += (0.11 * hiss + 0.03 * noise) * np.exp(-np.maximum(u, 0) * 14) * (u >= 0)
    mix *= np.clip(np.minimum(t, 18 - t) * 2, 0, 1)
    with wave.open(str(path), "wb") as a:
        a.setparams((1, 2, rate, 0, "NONE", ""))
        a.writeframes((np.tanh(mix * 1.6) * 30000).astype("<i2").tobytes())


def render(moon=False, progress=None):
    exe = shutil.which("ffmpeg")
    if not exe:
        raise ValueError("FFmpeg")
    with tempfile.TemporaryDirectory() as tmp:
        audio = Path(tmp) / "fx.wav"
        video = Path(tmp) / "duel.mp4"
        sound(audio)
        cmd = [
            exe,
            "-v",
            "error",
            "-nostdin",
            "-n",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-s",
            f"{W}x{H}",
            "-r",
            str(FPS),
            "-i",
            "pipe:0",
            "-i",
            str(audio),
            "-c:v",
            "libx264",
            "-threads",
            "6",
            "-preset",
            "veryfast",
            "-crf",
            "17",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-movflags",
            "+faststart",
            str(video),
        ]
        with subprocess.Popen(
            cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL
        ) as proc:
            for i in range(18 * FPS):
                proc.stdin.write(frame(i / FPS, moon).tobytes())
                if progress and i % 10 == 0:
                    progress((i + 1) / (18 * FPS))
            proc.stdin.close()
            if proc.wait(timeout=60):
                raise ValueError("FFmpeg")
        return video.read_bytes()
