from PIL import Image, ImageDraw, ImageFont
import math, json, subprocess as sp, unicodedata as ud
from pathlib import Path
from functools import lru_cache
import numpy as np
from scipy.io import wavfile
from scipy.signal import resample_poly
from math import sin, pi

K = "#352139"
W = "#fff4dc"
Y = "#ffcf4a"
R = "#f05144"
T = "#118c83"


@lru_cache(None)
def font(s):
    for face in ("arialbd.ttf", "DejaVuSans-Bold.ttf", "Arial Bold.ttf"):
        try:
            return ImageFont.truetype(face, s)
        except OSError:
            continue
    raise OSError("Cần phông Arial Bold hoặc DejaVu Sans Bold")


def txt(x, y, t, s, c=W, stroke=0):
    d.text(
        (x, y), t, font=font(s), anchor="mm", fill=c, stroke_fill=K, stroke_width=stroke
    )


def box(x, y, u, v, c, r=20, b=5):
    d.rounded_rectangle((x, y, u, v), r, c, K, b)


def oval(x, y, a, b, c, z=5):
    d.ellipse((x - a, y - b, x + a, y + b), c, K, z)


def line(p, c=K, z=6):
    d.line(p, c, z, joint="curve")


def arc(x, y, a, b, i, j, c=K, z=6):
    d.arc((x - a, y - b, x + a, y + b), i, j, c, z)


def bread(x, y, s):
    oval(x, y, 116 * s, 43 * s, "#da7733", 5)
    oval(x, y - 7 * s, 109 * s, 32 * s, "#ffbb4a", 0)
    for i in [-55, 0, 55]:
        line(
            [(x + (i - 10) * s, y - 30 * s), (x + (i + 6) * s, y - 7 * s)],
            "#ffed9f",
            int(12 * s),
        )


skin = ["#ffb379", "#ffca94", "#ffc386"]
shirts = ["#3b9bbc", "#ef5a52", "#ffc03e"]


def actor(
    k, x, y, s, t, angry, amp, ph, active, pose, look, dy, lean, nod, brow, smile
):
    def X(a):
        return x + a * s

    def Yy(a):
        return y + a * s

    def o(a, b, r, h, c, z=5):
        oval(X(a), Yy(b), r * s, h * s, c, max(1, int(z * s)) if z else 0)

    def q(a, b, r, h, c, rad=22, z=5):
        box(X(a), Yy(b), X(r), Yy(h), c, rad * s, int(z * s))

    def l(points, c=K, z=6):
        line([(X(a), Yy(b)) for a, b in points], c, max(1, int(z * s)))

    def ar(a, b, r, h, i, j, c=K, z=6):
        arc(X(a), Yy(b), r * s, h * s, i, j, c, max(1, int(z * s)))

    col = skin[k]
    hair = ["#382239", "#59243e", "#362034"][k]
    sway = sin(t * 3 + k)
    if k == 1:
        o(1, -104, 97, 86, hair)
        o(0, 32, 188, 198, hair)
    q(-148, 122, 148, 510, shirts[k], 104, 7)
    if k == 1:
        for a in [-91, 63]:
            q(a, 161, a + 28, 312, W, 6)
        q(-107, 232, 107, 390, W)
    if k == 2:
        ar(0, 161, 75, 47, 0, 180, "#fff4d0", 16)
    q(-46, 70, 46, 189, col, 35)
    x += lean
    y += nod
    for a in [-151, 151]:
        o(a, 41, 33, 42, col)
        o(a, 43, 13, 20, "#eb805b", 0)
        if k == 1:
            o(a, 85, 13, 19, Y)
    q(-151, -109, 151, 159, col, 106 if k else 82, 7)
    if k == 0:
        o(-105, -93, 62, 45, hair)
        o(-40, -123, 85, 49, hair)
        o(82, -117, 83, 58, hair)
        ar(78, -115, 58, 34, 205, 285, "#74405a", 8)
        for a in [-44, -22, 0, 22, 44]:
            l([(a, 136), (a + 4, 144)], "#ad5e49", 4)
    elif k == 1:
        o(-77, -98, 92, 57, hair)
        o(79, -101, 79, 55, hair)
        ar(0, -47, 152, 111, 198, 341, R, 17)
        o(97, -138, 20, 20, Y)
    else:
        q(-157, -166, 146, -71, T, 55)
        o(-3, -168, 19, 13, Y)
        q(-70, -102, 183, -63, "#56c6ac", 18)
        o(-100, -73, 26, 25, hair)

    x += look * 20
    blink = any(0 < t - v < 0.125 for v in blinks[k])
    for a in [-66, 66]:
        o(a * 1.53, 56, 25, 11, "#f58a6d", 0)
        if blink:
            ar(a, 8, 28, 13, 190, 350)
        else:
            o(a, 10, 39, 44, "#fffcf3", 4)
            px = a + look * 16 + 1.3 * sin(t * 4)
            py = 10 + dy + 1.2 * sway
            o(px, py, 15, 22, K, 0)
            o(px - 5, py - 9, 5, 6, "white", 0)
            if k == 0:
                ar(a, 9, 51, 52, 0, 360, K, 6)
            if k == 1:
                l([(a + 29, -17), (a + 45, -23)], K, 6)
        h = -47 - 2 * sway - brow - (14 if angry and a < 0 else 0)
        l([(a - 28, h + angry * 9), (a, h - 8), (a + 28, h - angry * 9)], K, 9)
    if k == 0:
        l([(-15, 6), (15, 6)])
    ar(0, 43, 12, 9, 320, 515, K, 4)
    if not active or amp < 0.06 or ph in "mbp":
        if smile < -0.3:
            ar(0, 111, 34, 18, 198, 342)
        elif smile < 0.3:
            l([(-27, 93), (27, 93)], K, 5)
        else:
            ar(0, 78, 37, 17 + 9 * smile, 6, 174)
    else:
        roundv = ph in "ouôơ"
        a = 18 if roundv else 40 if ph in "ieyê" else 34
        h = 6 + amp * (12 if ph in "ieyê" else 23)
        o(0, 87 + h * 0.35, a, h, "#641e35", 4)
        if h > 10:
            o(0, 87 + h * 0.89, a * 0.63, h * 0.33, "#ff7682", 0)
        if not roundv:
            q(
                -a * 0.67,
                90 - h * 0.65,
                a * 0.67,
                90 - h * 0.65 + min(h * 0.58, 10),
                W,
                4,
                0,
            )

    x -= look * 20 + lean
    y -= nod
    side = [1, -1, -1][k]
    for sign in [-1, 1]:
        lift = pose if sign == side else 0
        ex = sign * 137
        ey = 255
        ax = sign * (86 + 123 * lift)
        ay = (295 if k != 2 else 221) - lift * (223 if k != 2 else 172)
        l([(sign * 111, 216), (ex, ey), (ax, ay)], K, 53)
        l([(sign * 111, 216), (ex, ey), (ax, ay)], col, 41)
        if lift > 0.32:
            q(ax - 15, ay - 23 - 55 * lift, ax + 14, ay + 7, col, 12, 4)
        o(ax, ay, 33, 28, col, 5)
        for f in [-8, 4]:
            ar(ax + sign * 9, ay + f, 13, 6, 5, 170, K, 3)


def scene():
    global d
    im = Image.new("RGB", (1280, 720), "#f9d88c")
    d = ImageDraw.Draw(im)
    for x in range(0, 1281, 80):
        line([(x, 0), (x, 570)], "#ecc079", 3)
    for x in [-130, 370, 895]:
        box(x, 104, x + 511, 564, "#965043", 55)
        box(x + 14, 118, x + 497, 550, "#52b6a7", 40)
        for y in (260, 416, 540):
            for xx in range(x + 118, x + 480, 148):
                bread(xx, y - 29, 0.62)
            box(x + 4, y, x + 507, y + 17, "#d1804c", 5)
    for j in range(17):
        box(j * 80 - 40, -50, j * 80 + 40, 85, [W, R][j % 2], 40)
    title = topic.upper()
    size = min(40, int(40 * 1140 / max(1, font(40).getlength(title))))
    width = font(size).getlength(title) / 2 + 36
    box(640 - width, 9, 640 + width, 96, K, 31)
    txt(640, 50, title, size, Y)
    return im


blinks = [
    [0.8 + k * 0.59 + j * (2.82 + 0.17 * k) + 0.34 * sin(j * 7 + k) for j in range(70)]
    for k in range(3)
]


def ease(q):
    q = max(0, min(1, q))
    return q * q * (3 - 2 * q)


def pulse(t, c, w):
    return math.exp(-(((t - c) / w) ** 2))


def draw(i, t, u, amp, ph, caption):
    global d
    im = bg.copy()
    d = ImageDraw.Draw(im)
    who = int(rows[i][0])
    for k in range(3):
        active = k == who

        def gaze(j):
            spk = int(rows[j][0])
            target = (
                spk
                if spk != k
                else next(
                    int(rows[h][0])
                    for h in range(j - 1, -len(rows) - 1, -1)
                    if int(rows[h][0]) != k
                )
            )
            return (1 if target > k else -1), (
                [262, 285, 353][target] - [262, 285, 353][k]
            ) * 0.124

        prev = gaze(max(0, i - 1))
        cur = gaze(i)
        f = ease((u - (0.0 if active else 0.11 + k * 0.057)) / 0.25) if i else 1
        look, dy = [a + (b - a) * f for a, b in zip(prev, cur)]
        down = pulse(u, 0.55, 0.24) if not active and (i + k) % 4 == 0 else 0
        look *= 1 - 0.72 * down
        dy += down * 14
        yes = (
            0
            if active
            else pulse(u, 0.75 + 0.24 * k, 0.16) + pulse(u, 1.16 + 0.24 * k, 0.14)
        )
        surprise = (
            pulse(u, 0.42 + 0.12 * k, 0.25)
            if "?" in rows[i][1] or i == len(rows) - 1
            else 0
        )
        pose = pulse(u, 0.85 + 0.17 * (i % 4), 0.41) if active else 0
        puzzled = k == 0 and ("?" in rows[i][1] or i == len(rows) - 1)
        smile = -1 if puzzled else int(k == 2 or i == len(rows) - 1 or not active)
        lean = look * (9 + 6 * sin(t * 1.9 + k) + pose * 9 - surprise * 19)
        nod = 10 * yes - 10 * surprise + down * 7 + sin(t * 2.6 + k) * 2
        actor(
            k,
            [215, 640, 1065][k],
            [262, 285, 353][k],
            [0.98, 0.92, 0.84][k],
            t,
            puzzled,
            amp if active else 0,
            ph,
            active,
            pose,
            look,
            dy,
            lean,
            nod,
            16 * surprise + 6 * pose,
            smile,
        )
    box(-10, 552, 1290, 641, "#aa533a", 4)
    box(-10, 550, 1290, 583, "#ffbd6e", 5)
    oval(638, 557, 164, 18, W)
    bread(636, 530, 1.01)
    box(44, 493, 227, 562, "#77d1b7", 12)
    txt(135, 527, "NHÀ MÌ", 31, K)
    box(867, 494, 1060, 562, Y, 12)
    txt(963, 528, "BÁNH MÌ", 29, K)
    box(-12, 605, 1292, 740, K, 0)
    txt(
        640,
        658,
        caption,
        min(43, int(44 * 1170 / max(1, font(44).getlength(caption)))),
        W,
    )
    return im


fps = 25
sr = 24000


def render():
    global topic, rows, bg
    topic, rows = json.loads(Path("story.json").read_text())
    bg = scene()
    clips = []
    mix = []
    nf = 0
    for i, (k, text) in enumerate(rows):
        name = str(i)
        ev = json.loads(Path(name + ".json").read_text())
        rate, a = wavfile.read(name + ".wav")
        if rate != sr:
            raise ValueError("Cần âm thanh 24 kHz")
        a = a.astype(float) / 32768
        if k == "2":
            a = resample_poly(a, 10, 11)
            ev = [(v / 1.1, c) for v, c in ev]
        a *= 0.116 / (np.sqrt(np.mean(a * a)) + 0.00001)
        start = max(0, int(sr * (ev[0][0] - 0.18)))
        a = a[start : int(sr * (ev[-1][0] + 0.31))]
        frames = int(
            np.ceil(
                (
                    len(a) / sr
                    + (
                        0.83
                        if i == len(rows) - 1
                        else 0.13 if i in [3, 9, 12] else 0.03
                    )
                )
                * fps
            )
        )
        a = np.pad(a, (0, frames * 960 - len(a)))
        words = text.split()
        br = [0] + [v - start / sr for v, c in ev if c == "|"]
        symbols = [
            (v - start / sr, ud.normalize("NFD", c)[0]) for v, c in ev if c != "|"
        ]
        chunks = max(1, math.ceil(len(words) / 10))
        cut = [round(j * len(words) / chunks) for j in range(chunks + 1)]
        times = [
            (
                br[round(j * len(br) / len(words))]
                if len(br) == len(words)
                else frames / fps * j / len(words) if j else 0
            )
            for j in cut[:-1]
        ]
        for n in range(frames):
            u = (n + 0.5) / fps
            window = a[max(0, n * 960 - 180) : n * 960 + 1140]
            vol = min(1, max(0, np.sqrt(np.mean(window**2)) - 0.008) * 6)
            v, c = min(symbols, key=lambda z: abs(z[0] - u))
            if abs(v - u) > 0.055 and c in "mbp":
                c = "a"
            j = max(0, sum(u >= q for q in times) - 1)
            clips.append(
                (i, (nf + n) / fps, u, vol, c, " ".join(words[cut[j] : cut[j + 1]]))
            )
        nf += frames
        mix.append(a)
    track = np.concatenate(mix)

    def tone(at, freq, volume, length):
        m = int(at * sr)
        x = np.arange(min(int(length * sr), len(track) - m)) / sr
        track[m : m + len(x)] += (
            volume
            * np.sin(2 * pi * freq * x)
            * np.exp(-5 * x / length)
            * np.minimum(1, 200 * x)
        )

    for j, t in enumerate(np.arange(0, len(track) / sr, 0.3125)):
        tone(
            t,
            [
                196,
                293.66,
                392,
                493.88,
                220,
                329.63,
                440,
                523.25,
                174.61,
                261.63,
                349.23,
                440,
                196,
                293.66,
                392,
                587.33,
            ][j % 16],
            0.016 if j % 2 == 0 else 0.009,
            0.27,
        )
        if j % 4 == 0:
            tone(t, [98, 110, 87.3, 98][(j // 4) % 4], 0.023, 0.52)
    for i, t, u, *_ in clips:
        if u < 0.04 and i in (0, 3, 7, len(rows) - 1):
            tone(t, 880, 0.066, 0.21)
            tone(t + 0.09, 1318, 0.05, 0.32)
    wavfile.write("mix.wav", sr, (np.tanh(track) * 32760).astype("int16"))
    print(len(clips) / fps, flush=True)
    out = "movie.mp4"
    proc = sp.Popen(
        [
            "ffmpeg",
            "-v",
            "error",
            "-y",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-s",
            "1280x720",
            "-r",
            "25",
            "-i",
            "-",
            "-i",
            "mix.wav",
            "-c:v",
            "libx264",
            "-threads",
            "4",
            "-preset",
            "veryfast",
            "-crf",
            "16",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "160k",
            "-movflags",
            "+faststart",
            out,
        ],
        stdin=sp.PIPE,
    )
    try:
        for z in clips:
            proc.stdin.write(draw(*z).tobytes())
    finally:
        proc.stdin.close()
        if proc.wait():
            raise RuntimeError("FFmpeg không xuất được phim")


if __name__ == "__main__":
    render()
