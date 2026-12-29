"""Procedural vertical shorts. Runs in the local speech Python environment."""

import json
import sys
import subprocess
import math
import random
from pathlib import Path
from functools import lru_cache
from math import sin, cos, pi
import numpy as np
from scipy.io import wavfile
from PIL import Image, ImageDraw, ImageFont

W, H = 720, 1280
FPS = 24
SR = 24000
INK = "#061731"
WHITE = "#fff5df"
colors = ["#ffe58b", "#9bffed", "#ffca85", "#fafa80", "#ffb6ed"]


@lru_cache(None)
def font(size):
    for face in ("arialbd.ttf", "DejaVuSans-Bold.ttf", "Arial Bold.ttf"):
        try:
            return ImageFont.truetype(face, size)
        except OSError:
            continue
    raise OSError("Thiếu font chữ")


def ellipse(d, x, y, w, h, c):
    d.ellipse((x - w, y - h, x + w, y + h), c)


def poly(d, pts, c):
    d.polygon(pts, fill=c)


def path(d, pts, c, w=3):
    d.line(pts, fill=c, width=w, joint="curve")


def text(d, x, y, s, size, c=WHITE):
    f = font(size)
    if f.getlength(s) > 648:
        f = font(max(12, int(size * 648 / f.getlength(s))))
    d.text((x, y), s, fill=c, font=f, anchor="mm")


def wrap(s):
    words = s.split()
    lines = [""]
    for w in words:
        if font(39).getlength(lines[-1] + " " + w) > 616:
            lines.append("")
        lines[-1] = (lines[-1] + " " + w).strip()
    return lines


def fish(d, x, y, s, t, c, side=1):
    def xy(a, b):
        return (x + a * s * side, y + b * s)

    def fin(points, color):
        poly(d, [xy(*p) for p in points], color)

    tail = sin(t * 7) * 12
    fin([(-26, 0), (-65, tail - 24), (-58, tail), (-65, tail + 24)], c)
    fin([(-26, -7), (-13, -29), (16, -11)], c)
    ellipse(d, x, y, 44 * s, 18 * s, c)
    fin([(3, 0), (-22, 6 + 6 * sin(t * 6)), (-7, 9)], "#238da3")
    ellipse(d, *xy(24, -4), 4 * s, 4 * s, INK)


def background(i):
    top, bot = [
        ((18, 182, 205), (3, 12, 44)),
        ((12, 60, 88), (4, 6, 29)),
        ((247, 136, 92), (34, 34, 88)),
        ((0, 148, 152), (9, 19, 64)),
        ((70, 43, 127), (5, 15, 53)),
    ][i]
    a = np.linspace(top, bot, H).astype("uint8")
    im = Image.fromarray(np.repeat(a[:, None, :], W, axis=1))
    d = ImageDraw.Draw(im, "RGBA")
    for j in range(13):
        x = j * 85 - 200
        poly(
            d, [(x, 0), (x + 28, 0), (x - 240, 990), (x - 420, 990)], (175, 253, 255, 9)
        )
    return im


def glow(d, x, y, r, c):
    for m in range(9, 0, -1):
        ellipse(d, x, y, r * m / 9, r * m / 9, (*c, 12))


def jelly(d, x, y, s, t):
    b = sin(4 * t)
    w = s * (128 + 22 * b)
    h = s * (107 - b * 18)
    glow(d, x, y - 25 * s, w * 1.47, (247, 139, 255))
    for j in range(11):
        pts = []
        for step in range(48):
            k = step / 47
            pts.append(
                (
                    x
                    + (j - 5) * w * 0.153 * (1 - k * 0.4)
                    + s * k * 45 * sin(j * 1.3 + 4 * t - k * 7),
                    y + s * k * (250 + 75 * cos(j * 7) + 18 * b),
                )
            )
        path(d, pts, (255, 173, 242, 165), max(1, int(s * (3 + j % 3 * 2))))
    edge = [(x + w * cos(z * pi / 64), y - h * sin(z * pi / 64)) for z in range(65)]
    lip = [(x + w * (j / 48 - 1), y + 9 * s * sin(j * pi / 8)) for j in range(97)]
    poly(d, edge + lip, (255, 143, 225, 126))
    path(d, edge + lip, (255, 211, 249, 236), max(2, int(5 * s)))
    for j in (-0.75, -0.38, 0, 0.38, 0.75):
        path(
            d,
            [
                (x + w * j * sin(a * pi / 60), y - h * cos(a * pi / 60))
                for a in range(31)
            ],
            (255, 226, 250, 148),
            3,
        )


def frame(bg, i, title, t, p, cap, marine):
    im = bg.copy()
    d = ImageDraw.Draw(im, "RGBA")
    accent = colors[i]
    rng = random.Random(128 + i)
    for j in range(126):
        x = rng.randrange(W)
        y = rng.randrange(H)
        s = rng.choice([1, 2, 3])
        ellipse(
            d, x + 10 * sin(t + j), (y - t * s * 10) % H, s, s, (216, 255, 255, 100)
        )
    if not marine:
        for j in range(7):
            a = t * 0.35 + j * pi * 2 / 7
            d.arc(
                (117 - j * 9, 340 - j * 9, 603 + j * 9, 826 + j * 9),
                a * 57,
                a * 57 + 102,
                accent,
                5,
            )
        text(d, 360, 580, title, 54)
    elif i == 0:
        for j in range(4):
            path(
                d,
                [
                    (x, 260 + j * 12 + 14 * sin(x * 0.026 + t * 1.6 + j * 0.3))
                    for x in range(-10, 735, 5)
                ],
                (187, 255, 251, 175),
                5,
            )
        for j, (c, end) in enumerate(
            [("#ff8056", 487), ("#ffda67", 626), ("#75f6cb", 760), ("#67c6ff", 938)]
        ):
            x = 143 + j * 145
            y = 300 + (end - 300) * min(1, p * 3.4)
            path(d, [(x, 300), (x, y)], c, 12)
            ellipse(d, x, y, 11, 11, c)
            for z in range(8):
                ellipse(d, x, 300 + (y - 300) * ((t * 0.36 + z / 8) % 1), 4, 8, WHITE)
            text(d, x, 338, ["ĐỎ", "VÀNG", "LỤC", "LAM"][j], 23, INK)
        for j in range(7):
            fish(
                d,
                (t * 84 + j * 118) % 980 - 120,
                468 + j * 69 + 23 * sin(t + j),
                0.52 + j * 0.045,
                t + j,
                "#063450",
            )
    elif i == 1:
        x = 293 + 48 * sin(t * 0.66)
        y = 666 + 32 * sin(t * 1.1)
        for j in range(3):
            poly(
                d,
                [
                    (x - 90, y),
                    (x - 235, y - 111 + j * 56 + 21 * sin(t * 4)),
                    (x - 194, y + 27 + j * 35),
                ],
                "#26728b",
            )
        ellipse(d, x, y, 176, 141, "#217993")
        ellipse(d, x + 7, y - 17, 163, 116, "#2695a5")
        path(
            d,
            [
                (
                    x + 26 + 189 * j / 50,
                    y - 90 - 183 * sin(j * pi / 61) - j * 2 + 9 * sin(t + j / 17),
                )
                for j in range(51)
            ],
            "#71dece",
            9,
        )
        a = x + 215
        b = y - 190 - 183 * sin(50 * pi / 61) + 9 * sin(t + 50 / 17)
        glow(d, a, b, 140, (79, 255, 211))
        ellipse(d, a, b, 27, 28, "#b6ffda")
        ellipse(d, a - 8, b - 7, 10, 10, WHITE)
        ellipse(d, x + 79, y - 56, 43, 43, WHITE)
        ellipse(d, x + 95, y - 66, 22, 22, INK)
        gape = 26 + 25 * (0.5 + 0.5 * cos(t * 2))
        poly(d, [(x + 57, y + 25), (x + 179, y - gape), (x + 169, y + gape + 28)], INK)
        for j in range(4):
            u = x + 88 + j * 22
            v = y + 24 - (31 + j * 22) * (gape + 25) / 122
            poly(d, [(u, v), (u + 13, v - 4), (u + 12, v + 22)], WHITE)
        fish(
            d,
            800 - 270 * min(1, p * 1.5) + 35 * cos(1.7 * t) + max(0, p - 0.78) * 1300,
            b + 60 + 25 * cos(t * 2),
            0.8,
            t,
            "#ffad50",
            -1 if p < 0.78 else 1,
        )
    elif i == 2:
        ellipse(d, 380, 398, 105, 105, "#ffe698")
        for j in range(7):
            y = 435 + j * 50
            poly(
                d,
                [(x, y + 13 * sin(x / 53 + t * 1.9 + j)) for x in range(-10, 741, 6)]
                + [(740, 1300), (-10, 1300)],
                (9, 143 - j * 12, 170 - j * 8),
            )
        y = 680 + 360 * p + 30 * sin(t * 1.7)
        shore = [(x, y + 18 * cos(x * 0.017 + t)) for x in range(-10, 742, 6)]
        poly(d, shore + [(740, 1300), (-10, 1300)], "#edb678")
        path(d, shore, "#f9f5d2", 17)
        x = 365 + sin(t * 1.6) * 20
        y = 890 - 324 * p
        s = 1.24 - 0.72 * p
        for side in [-1, 1]:
            for j in [-1, 1]:
                u = x + side * s * (117 if j < 0 else 85)
                v = y + j * 55 * s + 38 * s * sin(t * 5 + side)
                poly(d, [(x, y), (u, v), (u - side * 44 * s, v + 48 * s)], "#1d7369")
        ellipse(d, x, y - 93 * s, 35 * s, 43 * s, "#78cca4")
        for side in [-1, 1]:
            ellipse(d, x + side * 22 * s, y - 103 * s, 5 * s, 7 * s, INK)
        ellipse(d, x, y, 74 * s, 97 * s, "#16384a")
        ellipse(d, x, y, 66 * s, 89 * s, "#35936e")
        for j in range(3):
            path(
                d,
                [
                    (x - 51 * s, y + (j - 1) * 45 * s),
                    (x, y + (j - 1) * 45 * s - 22 * s),
                    (x + 51 * s, y + (j - 1) * 45 * s),
                ],
                "#86d889",
                4,
            )
    elif i == 3:
        ellipse(d, 364, 652, 81, 98, "#124461")
        ellipse(d, 340, 630, 43, 67, "#1c5974")
        for j in range(55):
            x = (t * 125 + j * 97) % 1230 - 225
            side = -1 if j % 2 else 1
            y = (
                650
                + side * (30 + 22 * (j % 7) + 137 * math.exp(-(((x - 365) / 158) ** 2)))
                + 17 * sin(x / 100 + j)
            )
            fish(
                d,
                x,
                y,
                0.42 + 0.23 * (j % 5) / 4,
                t + j,
                ["#ffcd66", "#f5ffae", "#a2efdf"][j % 3],
            )
    else:
        for j in range(6):
            jelly(
                d,
                70 + j * 118,
                1130 - (t * 36 + j * 197) % 915,
                0.22 + 0.09 * (j % 3),
                t + j,
            )
        jelly(d, 362 + 62 * sin(t * 0.6), 733 - p * 275 + 12 * cos(t * 4), 1.19, t)
    text(d, 360, 89, f"NHÀ MÌ     /     {i+1:02}   •   05", 23, accent)
    text(d, 360, 174, title, 51)
    d.rounded_rectangle((36, 983, 684, 1212), 32, (5, 14, 42, 219))
    lines = wrap(cap)
    for j, s in enumerate(lines):
        text(d, 360, 1093 + (j - (len(lines) - 1) / 2) * 51, s, 39)
    path(d, [(60, 1240), (60 + 600 * p, 1240)], accent, 5)
    return im


def render(stage, folder):
    title, rows = json.loads((stage / "story.json").read_text("utf8"))
    marine = json.loads((folder.parent / "plan.json").read_text("utf8"))["marine"]
    idx = int(folder.name)
    bg = background(idx)
    clips = []
    mix = []
    for j, (_, s) in enumerate(rows):
        rate, a = wavfile.read(stage / f"{j}.wav")
        if rate != SR:
            raise ValueError("sample rate")
        ev = json.loads((stage / f"{j}.json").read_text())
        a = (
            a[
                max(0, int(SR * (ev[0][0] - 0.22))) : int(SR * (ev[-1][0] + 0.35))
            ].astype(float)
            / 32768
        )
        a *= 0.125 / max(0.01, np.sqrt(np.mean(a * a)))
        n = math.ceil(len(a) / 1000) + (12 if j == len(rows) - 1 else 6)
        mix.append(np.pad(a, (0, n * 1000 - len(a))))
        words = s.split()
        m = math.ceil(len(words) / 10)
        for f in range(n):
            block = min(m - 1, int(f * m / max(1, n - 6)))
            clips.append(
                " ".join(
                    words[
                        round(block * len(words) / m) : round(
                            (block + 1) * len(words) / m
                        )
                    ]
                )
            )
    track = np.concatenate(mix)
    # Soft filtered surf, made from noise.
    rng = np.random.default_rng(idx)
    bed = np.convolve(rng.standard_normal(len(track)), np.ones(90) / 90, mode="same")
    track += bed * 0.034 * (1 + 0.48 * np.sin(np.arange(len(track)) * 1.6 / SR))
    wavfile.write(stage / "mix.wav", SR, (np.tanh(track) * 32760).astype("int16"))
    target = stage / "film.mp4"
    with subprocess.Popen(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-s",
            "720x1280",
            "-r",
            str(FPS),
            "-i",
            "-",
            "-i",
            str(stage / "mix.wav"),
            "-c:v",
            "libx264",
            "-threads",
            "4",
            "-crf",
            "17",
            "-preset",
            "veryfast",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "160k",
            "-movflags",
            "+faststart",
            str(target),
        ],
        stdin=subprocess.PIPE,
    ) as proc:
        for n, cap in enumerate(clips):
            proc.stdin.write(
                frame(bg, idx, title, n / FPS, n / len(clips), cap, marine).tobytes()
            )
        proc.stdin.close()
        if proc.wait():
            raise RuntimeError("FFmpeg")
    target.replace(folder / "film.mp4")


if __name__ == "__main__":
    render(*map(Path, sys.argv[1:]))
