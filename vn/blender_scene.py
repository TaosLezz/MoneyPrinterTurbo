"""Blender scene for the local swordfight. Run only through vn.cinema."""

import bpy as b
import math, sys, random
from math import pi, sin, cos
from mathutils import Vector as V
from pathlib import Path

args = sys.argv[sys.argv.index("--") + 1 :]
dest = Path(args[0])
import json

cfg = dest / "direction.json"
plan = json.loads(cfg.read_text("utf-8-sig")) if cfg.exists() else {}
night = plan.get("time") == "moon"
dawn = plan.get("time") == "dawn"
weather = plan.get("weather", "petals")
moves = [
    plan.get("first", "leap"),
    plan.get("second", "parry"),
    "lunge",
    "parry",
    plan.get("finish", "dash"),
]
hits = [5.3, 6.65, 10.1, 11.15, 13.45]


def beat(t):
    i = min(range(len(hits)), key=lambda i: abs(t - hits[i]))
    return i, t - hits[i]


def clock(t):
    i, u = beat(t)
    a = {"fast": 0.44, "slow": -0.78}.get(plan.get("pace"), -0.32)
    return t + a * u * math.exp(-((u / 0.213) ** 2))


def height(t):
    return max(0, 1 - ((t - 5.3) / 0.77) ** 2) if moves[0] == "leap" else 0


b.ops.wm.read_factory_settings(use_empty=True)
sc = b.context.scene
sc.render.engine = "BLENDER_WORKBENCH"
sc.render.resolution_x = 1920
sc.render.resolution_y = 1080
sc.render.resolution_percentage = int(args[1])
sc.render.fps = 36
sc.frame_end = 648
sc.render.image_settings.file_format = "PNG"
sc.render.image_settings.compression = 10
sc.view_settings.view_transform = "Standard"
sh = sc.display.shading
sh.light = "FLAT"
sh.color_type = "MATERIAL"
sh.show_specular_highlight = False
sh.show_object_outline = False
sc.display.render_aa = "8"
sc.world = b.data.worlds.new("Dusk")
sc.world.color = (0.034, 0.082, 0.18)
random.seed(15)
Z = V((0, 0, 1))
O = (0, 0, 0)
ink = "100e22"
gold = "ffbd60"
white = "fff7da"
mats = {}


def mat(c):
    if c not in mats:
        m = b.data.materials.new(c)
        m.diffuse_color = [(int(c[i : i + 2], 16) / 255) ** 2.2 for i in (0, 2, 4)] + [
            1
        ]
        mats[c] = m
    return mats[c]


def obj(parent, name="joint", data=None, p=O):
    o = b.data.objects.new(name, data)
    sc.collection.objects.link(o)
    o.parent = parent
    o.location = p
    return o


def mesh(par, v, faces, c, name="facet"):
    m = b.data.meshes.new(name)
    m.from_pydata(v, [], faces)
    m.update()
    o = obj(par, name, m)
    colors = [c] if isinstance(c, str) else c
    for color in colors:
        m.materials.append(mat(color))
    if len(colors) > 1:
        for f in m.polygons:
            d = f.normal.dot(V((-0.68, -0.48, 0.55)))
            f.material_index = 0 if d < -0.12 else 1 if d < 0.57 else len(colors) - 1
    return o


def poly(par, v, c):
    return mesh(par, v, [list(range(len(v)))], c)


def loft(par, rows, c, n=12, name="silk"):
    v = []
    faces = []
    for j, row in enumerate(rows):
        z, w, d, *offset = row
        x, y = (offset + [0, 0])[:2]
        for i in range(n):
            a = i * 2 * pi / n
            v.append((x + w * sin(a), y - d * cos(a), z))
            if j:
                k = j * n + i
                l = j * n + (i + 1) % n
                faces.append((k - n, l - n, l, k))
    faces.extend([list(reversed(range(n))), list(range(len(v) - n, len(v)))])
    return mesh(par, v, faces, c, name)


def aim(o, a, d):
    o.location = a
    q = V(d) - V(a)
    o.rotation_mode = "QUATERNION"
    o.rotation_quaternion = q.to_track_quat("Z", "Y")
    o.scale.z = q.length
    return o


def rod(par, a, d, r, c, r2=None, n=8):
    return aim(
        loft(
            par,
            [(0, r, r), (1, r if r2 is None else r2, r if r2 is None else r2)],
            c,
            n,
        ),
        a,
        d,
    )


def line(par, v, r, c):
    for a, d in zip(v, v[1:]):
        rod(par, a, d, r, c)


def box(par, p, size, c):
    x, y, z = size
    o = loft(par, [(-z / 2, x * 0.707, y * 0.707), (z / 2, x * 0.707, y * 0.707)], c, 4)
    # square cross section scaled in local axes
    for vt in o.data.vertices:
        a, d = vt.co.x / (x * 0.707), vt.co.y / (y * 0.707)
        vt.co.x = (a - d) * x * 0.5
        vt.co.y = (a + d) * y * 0.5
    o.location = p
    return o


def lock(par, path, widths, c):
    v = []
    faces = []
    for j, (p, w) in enumerate(zip(path, widths)):
        x, y, z = p
        v.extend(
            [(x - w, y, z), (x, y - w * 0.51, z), (x + w, y, z), (x, y + w * 0.42, z)]
        )
        if j:
            for i in range(4):
                a = j * 4 + i
                d = j * 4 + (i + 1) % 4
                faces.append((a, d, d - 4, a - 4))
    return mesh(par, v, faces, c, "blade fringe")


skin = ["c3747b", "ffb394", "ffdbb9"]


def head(torso, red, accent, shade):
    h = obj(torso, "Gaze")
    hair = [ink, "201934", "453150"] if red else ["282142", "7186a8", "e0eaff"]
    loft(
        h,
        [
            (-0.105, 0.019, 0.021, 0, -0.067),
            (-0.075, 0.064, 0.066, 0, -0.026),
            (-0.023, 0.101, 0.096, 0, -0.003),
            (0.05, 0.109, 0.109),
            (0.103, 0.089, 0.09),
            (0.134, 0.035, 0.036),
        ],
        skin,
        48,
        "Jaw",
    )
    loft(
        h,
        [
            (0.047, 0.12, 0.115, 0, 0.009),
            (0.102, 0.107, 0.107, 0, 0.01),
            (0.145, 0.065, 0.082, 0, 0.016),
            (0.161, 0.013, 0.023, 0, 0.024),
        ],
        hair,
        20,
    )
    loft(
        h,
        [
            (-0.09, 0.085, 0.044, 0, 0.063),
            (0.012, 0.125, 0.085, 0, 0.048),
            (0.09, 0.105, 0.08, 0, 0.03),
        ],
        hair,
    )
    for f in [-1, 1]:

        def face(points, c, off=0):
            poly(
                h,
                [
                    (f * x, -0.1035 + 4.55 * x * x + max(0, -z - 0.026) * 0.16 - off, z)
                    for x, z in points
                ],
                c,
            )

        face(
            [
                (0.012, 0.004),
                (0.032, 0.009),
                (0.073, 0.022),
                (0.087, 0.033),
                (0.078, 0.015),
                (0.085, 0.015),
                (0.066, 0.001),
                (0.042, -0.009),
                (0.021, -0.005),
            ],
            ink,
            0.002,
        )
        face(
            [
                (0.021, 0.003),
                (0.039, 0.006),
                (0.07, 0.016),
                (0.062, 0.001),
                (0.042, -0.006),
            ],
            "fff4da",
            0.004,
        )
        face(
            [
                (0.034, 0.008),
                (0.053, 0.013),
                (0.054, 0.002),
                (0.048, -0.005),
                (0.039, -0.005),
            ],
            ink,
            0.006,
        )
        face(
            [(0.037, 0.004), (0.051, 0.008), (0.048, -0.003), (0.041, -0.004)],
            accent,
            0.007,
        )
        face([(0.041, 0.01), (0.048, 0.011), (0.045, -0.002)], ink, 0.008)
        face(
            [(0.037, 0.008), (0.041, 0.009), (0.041, 0.005), (0.037, 0.004)],
            white,
            0.009,
        )
        face(
            [
                (0.011, 0.016),
                (0.054, 0.037),
                (0.084, 0.041),
                (0.064, 0.034),
                (0.031, 0.017),
            ],
            ink,
            0.003,
        )
        face([(0.056, -0.016), (0.079, -0.01), (0.061, -0.018)], "c2776a", 0.003)
        if red and f == 1:
            face([(0.065, 0.043), (0.069, 0.04), (0.048, -0.036)], "ad4246", 0.009)
        rod(h, (f * 0.097, 0, -0.047), (f * 0.109, 0, 0.014), 0.017, skin)
        rod(h, (f * 0.113, -0.008, -0.033), (f * 0.113, -0.008, -0.095), 0.004, gold)
        rod(
            h,
            (f * 0.113, -0.008, -0.095),
            (f * 0.123, -0.003, -0.157),
            0.009,
            accent,
            0.001,
        )
        # Lacquered hairpin, gold comb, drop jewel
        rod(
            h, (f * 0.105, -0.043, 0.046), (f * 0.139, 0.074, 0.104), 0.004, gold, 0.002
        )
        for m in range(3):
            rod(
                h,
                (f * 0.111, -0.038 + m * 0.012, 0.05 + m * 0.006),
                (f * 0.122, 0.005 + m * 0.011, 0.096 + m * 0.007),
                0.008,
                gold,
                0.0004,
            )
        for m in range(3):
            rod(
                h,
                (f * 0.115, -0.012, -0.068 - m * 0.013),
                (f * 0.115, -0.012, -0.078 - m * 0.013),
                0.006,
                gold,
                0.004,
            )
        for j in range(5):
            y = -0.054 + 0.037 * j
            lock(
                h,
                [
                    (f * 0.062, y * 0.6, 0.117),
                    (f * 0.099, y, 0.063),
                    (f * (0.103 + 0.004 * j), y, -0.013),
                    (f * (0.084 + j * 0.018), y + 0.016, -0.142 + 0.017 * j),
                ],
                [0.024, 0.027, 0.019, 0.0003],
                hair,
            )
    for j in range(-4, 5):
        x = j * 0.023
        end = x + (
            0.012 * sin(j * 1.9) - 0.024 if red else 0.009 * cos(j * 1.8) + 0.029
        )
        y = -0.126 + 3 * x * x - 0.004 * cos(j * 3)
        z = (
            0.047
            - 0.068 * (j == 0)
            - 0.04 * (abs(j) == 4)
            - 0.024 * (j % 2)
            + 0.009 * sin(5 * j)
        )
        tip = (end, y + 0.004, z)
        lock(
            h,
            [
                (x * 0.45, 0.004, 0.151),
                (x * 0.66, y * 0.42, 0.146),
                (x * 0.91, y * 0.85, 0.118),
                (x, y, 0.084),
                ((x + end) * 0.5, y - 0.002, 0.047 + z * 0.4),
                tip,
            ],
            [0.014, 0.028, 0.031, 0.022, 0.012, 0.0003],
            hair,
        )
        if j % 3 != 1:
            poly(
                h,
                [
                    (x * 0.93 - 0.004, y * 0.85 - 0.015, 0.116),
                    (x + 0.002, y - 0.013, 0.084),
                    (x + 0.003, y - 0.013, 0.093),
                ],
                "735173" if red else "f4ffff",
            )
        if j in [-4, -2, 1, 3]:
            lock(
                h,
                [
                    (x, y, 0.096),
                    (x + 0.013, y - 0.013, 0.067),
                    (end + 0.011, y - 0.006, z - 0.024),
                ],
                [0.006, 0.009, 0],
                hair,
            )
    # soft cheek markings, catchlights and a forehead jewel
    for f in [-1, 1]:
        for i in range(3):
            x = 0.041 + 0.006 * i
            face(
                [(x, -0.014), (x + 0.004, -0.012), (x - 0.002, -0.019)], "f69586", 0.003
            )
        face(
            [(0.038, 0.008), (0.042, 0.008), (0.042, 0.004), (0.038, 0.004)],
            white,
            0.011,
        )
        face([(0.044, -0.001), (0.049, 0.001), (0.048, -0.003)], "ffe599", 0.011)
    poly(
        h,
        [
            (-0.005, -0.111, 0.035),
            (0, -0.115, 0.048),
            (0.005, -0.111, 0.035),
            (0, -0.113, 0.023),
        ],
        accent,
    )
    poly(
        h,
        [
            (0, -0.101, 0.009),
            (-0.009, -0.1, -0.033),
            (0, -0.119, -0.031),
            (0.008, -0.098, -0.035),
        ],
        "de8469",
    )
    poly(
        h, [(0, -0.12, -0.031), (0.008, -0.102, -0.033), (0, -0.111, -0.036)], "7d4047"
    )
    poly(
        h,
        [
            (-0.026, -0.092, -0.057),
            (0.002, -0.098, -0.055),
            (0.025, -0.092, -0.053),
            (0, -0.098, -0.059),
        ],
        "702f3d",
    )
    pony = obj(h, "Flow", p=(0, 0.09, 0.115))
    rod(pony, O, (0, 0.054, 0.039), 0.047, gold, 0.039)
    for j in range(-4, 5):
        k = j * 0.015
        lock(
            pony,
            [
                (0, 0.043, 0.032),
                (k, 0.111, 0.079),
                (k * 1.21, 0.179, 0.086),
                (k * 1.4, 0.26, 0.044),
                (k * 0.8, 0.36, -0.056),
                (k * 0.5, 0.44, -0.097),
                (k + 0.02, 0.528, -0.116 + k * 0.52),
                (
                    k + 0.06,
                    0.64 - abs(k) + 0.041 * cos(j * 2),
                    -0.09 + k + 0.043 * sin(2 * j),
                ),
            ],
            [0.019, 0.026, 0.03, 0.026, 0.022, 0.017, 0.009, 0],
            hair,
        )
    return h, pony


def hero(f):
    red = f == 1
    cloth = ["490f33", "ac1637", "f63936"] if red else ["103357", "03768b", "00cdbd"]
    suit = [ink, "251729", "553147"] if red else ["12162f", "203456", "365073"]
    if red and plan.get("costume") == "violet":
        cloth = ["381858", "8037b4", "da77ff"]
    if red and plan.get("costume") == "jade":
        cloth = ["043a41", "098866", "5df3a1"]
    accent = cloth[2]
    shade = cloth[0]
    root = obj(None, "Crane" if red else "Tide")
    torso = obj(root, "Tilt")
    loft(
        torso,
        [
            (0, 0.138, 0.103),
            (0.16, 0.119, 0.093),
            (0.335, 0.196, 0.122),
            (0.395, 0.192, 0.103),
            (0.453, 0.064, 0.07),
        ],
        suit,
    )
    rod(torso, (0, 0, 0.391), (0, 0, 0.56), 0.061, skin)
    for sign in [-1, 1]:
        pts = [
            (sign * 0.107, -0.083, 0.422),
            (sign * 0.046, -0.129, 0.323),
            (-sign * 0.099, -0.102, 0.129),
        ]
        line(torso, pts, 0.026, cloth)
        line(torso, [(x, y - 0.027, z) for x, y, z in pts], 0.004, gold)
        for j in range(3):
            w = 0.023 * j
            rod(
                torso,
                (sign * 0.15, 0, 0.377 - w),
                (sign * (0.231 + w), 0, 0.362 - w),
                0.079 - w * 0.3,
                suit,
                0.057,
            )
            line(
                torso,
                [
                    (sign * 0.156, -0.082, 0.408 - w),
                    (sign * (0.25 + w), -0.057, 0.38 - w),
                ],
                0.005,
                gold,
            )
        # Edged shoulder lamellae, set stones and braided collar
        for m in range(4):
            a = (sign * (0.096 + m * 0.022), -0.108, 0.344 + 0.008 * m)
            rod(torso, a, (a[0], -0.121, a[2]), 0.008, gold)
        line(
            torso,
            [
                (sign * 0.04, -0.124, 0.304),
                (sign * 0.123, -0.105, 0.294),
                (sign * 0.18, -0.054, 0.329),
            ],
            0.003,
            gold,
        )
        for m in range(6):
            a = m * pi / 3
            rod(
                torso,
                (sign * 0.102, -0.118, 0.294),
                (sign * 0.102 + 0.027 * cos(a), -0.12, 0.294 + 0.027 * sin(a)),
                0.008,
                gold,
                0.001,
            )
        rod(
            torso,
            (sign * 0.102, -0.119, 0.294),
            (sign * 0.102, -0.127, 0.294),
            0.012,
            accent,
        )
    for z, r, c in [
        (0.067, 0.154, cloth),
        (0.088, 0.155, gold),
        (0.115, 0.15, ink),
        (0.146, 0.151, gold),
    ]:
        loft(
            torso,
            [(z, r, r * 0.77), (z + 0.009 if c == gold else z + 0.033, r, r * 0.77)],
            c,
            16,
        )
    box(torso, (0, -0.124, 0.117), (0.065, 0.015, 0.065), gold).rotation_euler.y = 0.785
    box(torso, (0, -0.134, 0.117), (0.043, 0.012, 0.043), shade).rotation_euler.y = (
        0.785
    )
    loft(
        torso,
        [(0.389, 0.137, 0.116), (0.441, 0.112, 0.114), (0.49, 0.098, 0.091)],
        cloth,
        15,
    )
    h, pony = head(torso, red, accent, shade)
    tails = []
    for i in [-1, 1]:
        tail = obj(torso, "streamer", p=(0, 0.068, 0.434))
        for j in range(11):
            u = j * 0.077

            def edge(v):
                return (i * (0.055 + 0.27 * v), v, 0.071 * sin(v * 8 + i) - v * 0.14)

            a, y, z = edge(u)
            d, Y, g = edge(u + 0.077)
            poly(
                tail,
                [(a, y, z), (a, y, z + 0.062), (d, Y, g + 0.062), (d, Y, g)],
                cloth[1 if j % 4 else 2],
            )
            rod(tail, (a, y, z), (d, Y, g), 0.0025, gold)
        tails.append(tail)
        coat = obj(root, "split robe", p=(i * 0.071, 0, 0.07))
        loft(
            coat,
            [
                (-0.57, 0.13, 0.028, i * 0.162, 0.377),
                (-0.39, 0.166, 0.073, i * 0.093, 0.247),
                (-0.15, 0.123, 0.107, i * 0.03, 0.064),
                (0, 0.075, 0.091),
            ],
            cloth,
            9,
        )
        line(
            coat,
            [
                (0, -0.093, 0),
                (i * 0.03, -0.047, -0.15),
                (i * 0.094, 0.168, -0.39),
                (i * 0.162, 0.341, -0.57),
            ],
            0.006,
            gold,
        )
        tails.append(coat)
    limbs = []
    for j in range(4):
        leg = j < 2
        upper = loft(
            root,
            (
                [
                    (0, 0.081, 0.081),
                    (0.48, 0.104, 0.094),
                    (0.87, 0.087, 0.078),
                    (1, 0.057, 0.057),
                ]
                if leg
                else [
                    (0, 0.065, 0.065),
                    (0.5, 0.089, 0.083),
                    (0.95, 0.069, 0.066),
                    (1, 0.053, 0.05),
                ]
            ),
            suit if leg else cloth,
        )
        lower = loft(
            root,
            [
                (0, 0.058, 0.057),
                (0.19, 0.069, 0.069),
                (0.86, 0.04, 0.039),
                (1, 0.044, 0.042),
            ],
            suit,
        )
        for u in [0.09, 0.22, 0.73, 0.85]:
            rod(
                lower,
                (0, 0, u),
                (0, 0, u + 0.038),
                0.071 if u < 0.5 else 0.047,
                gold if u in [0.09, 0.85] else accent,
            )
        if leg:
            foot = loft(
                root,
                [
                    (-0.056, 0.056, 0.138, 0, -0.05),
                    (-0.029, 0.059, 0.14, 0, -0.051),
                    (0.018, 0.049, 0.09, 0, -0.018),
                    (0.065, 0.048, 0.045),
                ],
                suit,
            )
        else:
            foot = loft(
                root,
                [(-0.05, 0.036, 0.033), (0, 0.045, 0.049), (0.05, 0.037, 0.031)],
                ink,
            )
        if not leg:
            for g in range(4):
                rod(
                    foot,
                    (0.023, -0.026, -0.031 + 0.019 * g),
                    (0.011, -0.048, -0.029 + 0.019 * g),
                    0.011,
                    ["391d2f", "723849", "af6252"],
                )
            rod(foot, (-0.015, -0.031, 0.028), (0.024, -0.047, 0.015), 0.012, gold)
        limbs.append((upper, lower, foot))
    sword = obj(root, "Jade" if red else "Ice")
    rod(sword, (0, 0, -0.236), (0, 0, 0.087), 0.018, ink)
    for j in range(12):
        rod(
            sword,
            (0, 0, -0.235 + j * 0.026),
            (0, 0, -0.228 + j * 0.026),
            0.019,
            gold if j % 4 == 0 else accent,
        )
    rod(sword, (0, 0, 0.075), (0, 0, 0.094), 0.086, gold, 0.061)
    rod(sword, (0, 0, 0.094), (0, 0, 0.117), 0.044, shade, 0.026)
    for i, c in [(-1, white), (1, "80ddff")]:
        poly(
            sword,
            [
                (0, -0.009, 0.115),
                (0.029 * i, 0, 0.115),
                (0.019 * i, 0, 0.99),
                (0, 0, 1.111),
            ],
            c,
        )
        poly(
            sword,
            [
                (0, 0.009, 0.115),
                (0.029 * i, 0, 0.115),
                (0.019 * i, 0, 0.99),
                (0, 0, 1.111),
            ],
            white,
        )
    rod(sword, (0, 0, 0.115), (0, 0, 1.1), 0.007, white, 0.001)
    return root, torso, h, pony, tails, limbs, sword


A = hero(1)
B = hero(-1)


def clamp(u):
    return min(1, max(u, 0))


def smooth(u):
    u = clamp(u)
    return u * u * (3 - 2 * u)


def pose(ch, f, t):
    root, torso, h, pony, tails, limbs, sword = ch
    i, u = beat(t)
    move = moves[i]
    wind = sum(math.exp(-(((t - k + 0.31) / 0.166) ** 2)) for k in hits)
    follow = sum(math.exp(-(((t - k - 0.21) / 0.18) ** 2)) for k in hits)
    sweep = move == "sweep"
    guard = move in ("counter", "parry") and f < 0
    strike = math.exp(-6 * u * u)
    leap = clamp((t - 4.53) / 1.54)
    jump = height(t)
    if moves[-1] == "leap":
        jump += max(0, 1 - ((t - 13.45) / 0.62) ** 2)
    crouch = (
        0.122
        * (math.exp(-(((t - 4.5) / 0.16) ** 2)) + math.exp(-(((t - 6.12) / 0.18) ** 2)))
        if moves[0] == "leap"
        else 0
    )
    run = smooth((t - 3.25) / 0.55) * (1 - smooth((t - 4.65) / 0.4)) + smooth(
        (t - 7.6) / 0.55
    ) * (1 - smooth((t - 9.78) / 0.4))
    phase = 10.2 * t + f * 0.42
    final = (
        smooth((t - 13.18) / 1.04)
        if moves[-1] != "counter"
        else 0.16 * smooth((t - 12.75) / 0.69)
        + 0.065 * math.exp(-(((t - 13.45) / 0.29) ** 2))
    )
    dist = (
        2.48
        - 1.43 * smooth((t - 3.35) / 1.9)
        + 0.82 * smooth((t - 7) / 1.1)
        - 0.72 * smooth((t - 8.45) / 1.57)
        + 0.74 * smooth((t - 11.4) / 1.1)
        - 3.92 * final
    )
    dist += 0.34 * sin((t - 5.3) * pi / 1.35) ** 2 if 5.3 < t < 6.65 else 0
    dist += 0.12 * wind - 0.053 * follow
    rise = jump * (1.03 + f * 0.17)
    lean = (
        0.17
        - 0.134 * wind
        + 0.094 * follow
        + 0.082 * strike * (not guard)
        + 0.33 * run
        + 0.25 * strike
        + 0.21 * jump
        + 0.38 * math.exp(-3 * (t - 14.25) ** 2)
    )
    hip = (
        0.806
        - crouch
        + 0.016 * sin(t * 3.62)
        - 0.064 * wind
        - 0.053 * follow
        - 0.132 * strike
        - 0.094 * jump
        - 0.07 * run * abs(sin(phase))
        - 0.14 * math.exp(-4 * (t - 14.2) ** 2)
    )
    root.location = (
        -f * dist,
        -f * (0.13 + 0.32 * math.exp(-3 * (t - 13.45) ** 2)),
        hip + rise,
    )
    root.rotation_euler.z = f * pi / 2
    torso.rotation_euler = (
        lean,
        0.06 * sin(3 * t),
        -0.42
        + 0.48 * strike
        - 0.45 * wind
        + 0.52 * follow
        + 0.11 * sin(t * 2.1)
        + (0.52 * follow if sweep else 0),
    )
    h.location = (0, -0.025, 0.578)
    h.rotation_euler = (
        -lean + 0.075 + 0.05 * sin(2 * t),
        -0.09,
        0.45
        - 0.44 * strike
        + 0.43 * wind
        - 0.35 * follow
        + (0.03 if moves[-1] == "counter" else 0.54) * smooth((t - 14.6) / 1.55),
    )
    pony.rotation_euler = (
        0.16 * sin(5 * t) + 0.31 * run + 0.32 * wind - 0.28 * follow,
        0,
        0.22 * sin(3 * t) + 0.39 * follow,
    )
    for j, o in enumerate(tails):
        o.rotation_euler = (
            (
                0.24 * sin(4 * t + j) + 0.47 * run
                if j % 2 == 0
                else 0.41 * run + 0.16 * sin(t * 6 + j)
            ),
            0,
            0.21 * sin(t * 4 + j),
        )
    draw = smooth((t - 2.72) / 0.79)
    swing = smooth((u + 0.36) / 0.38) - smooth((u - 0.08) / 0.57)
    attack = max(swing, 0.42 * strike)
    hand = V(
        (
            0.29 - 0.31 * attack,
            -0.31 - 0.355 * attack - 0.14 * lean,
            0.245 + 0.27 * attack + 0.23 * jump - 0.07 * f + 0.059 * sin(t * 4),
        )
    )
    hand.z -= 0.19 * jump + 0.11 * attack
    hand.x -= 0.49 * (1 - draw)
    hand.x += 0.146 * wind - (0.46 if sweep else 0.23) * follow
    hand.z += 0.16 * wind - 0.155 * follow + (0.07 if guard else -0.044) * strike
    if sweep:
        hand.z -= 0.171 * strike
    hand.y += 0.106 * wind - 0.06 * follow
    angle = (
        -0.88
        + draw * (1.51 + 0.16 * sin(3 * t))
        + 0.92 * math.exp(-34 * (u + 0.34) ** 2)
        - 0.65 * attack
        + 0.49 * f * attack
        - 0.99 * smooth((t - 14) / 0.74)
    )
    angle -= 0.82 * follow
    if sweep:
        angle -= 0.74 * wind
    vec = V(
        (
            0.32 * (1 - attack) + 0.55 * wind - (0.89 if sweep else 0.37) * follow,
            -cos(angle),
            sin(angle),
        )
    )
    if draw < 1:
        vec = V((-0.4, 0.84, -0.41)).lerp(vec, draw)
    shoulder = torso.rotation_euler.to_matrix() @ V((0.182, 0, 0.35))
    if (hand - shoulder).length > 0.656:
        hand = shoulder + (hand - shoulder).normalized() * 0.656
    hit = V((0, 0, 1.24 + jump * 1.03))
    target = root.rotation_euler.to_matrix().transposed() @ (hit - root.location)
    vec = vec.normalized().lerp(
        (target - hand).normalized(), smooth((0.32 - abs(u)) / 0.27)
    )
    aim(sword, hand, hand + vec.normalized())
    for j, (top, low, end) in enumerate(limbs):
        s = 1 if j % 2 == 0 else -1
        leg = j < 2
        if leg:
            a = V((s * 0.085, 0, 0))
            stride = phase + (pi if s < 0 else 0)
            lift = max(0, sin(stride)) ** 2
            d = V(
                (
                    s * (0.165 + 0.047 * strike),
                    -s * (0.285 + 0.132 * strike) * (1 - run)
                    + 0.319 * run * cos(stride)
                    + jump * (0.29 - 0.15 * s),
                    0.058 - hip + jump * (0.24 - 0.148 * s) + run * 0.214 * lift,
                )
            )
            if (d - a).length > 0.878:
                d.y = math.copysign(
                    math.sqrt(max(0.001, 0.878**2 - (d.x - a.x) ** 2 - d.z**2)), d.y
                )
            bend = V((s * 0.41, -1, 0))
            length = 0.439
        else:
            a = torso.rotation_euler.to_matrix() @ V((s * 0.182, 0, 0.35))
            d = (
                hand
                if s == 1
                else V(
                    (
                        -0.38 - 0.065 * run,
                        0.035 + 0.29 * strike - 0.42 * wind + 0.064 * follow,
                        0.14 + 0.19 * strike + 0.096 * sin(t * 3) + 0.29 * wind,
                    )
                )
            )
            bend = V((s * 0.85, 0.4, -1))
            length = 0.336
        if not leg and (d - a).length > 0.66:
            d = a + (d - a).normalized() * 0.66
        v = (d - a).normalized()
        bend = (bend - v * bend.dot(v)).normalized()
        joint = (a + d) * 0.5 + bend * math.sqrt(
            max(0.001, length**2 - ((d - a).length * 0.5) ** 2)
        )
        aim(top, a, joint)
        aim(low, joint, d)
        end.location = d
        end.rotation_euler = (jump * 0.55 if leg else 0, 0, s * 0.34)


cam = obj(None, "Cinema", b.data.cameras.new("35mm"))
sc.camera = cam


def camera(p, q, lens=44, roll=0):
    cam.location = p
    cam.rotation_euler = (V(q) - V(p)).to_track_quat("-Z", "Y").to_euler()
    cam.rotation_euler.rotate_axis("Z", roll)
    cam.data.lens = lens


def update(t):
    t = clock(t)
    pose(A, 1, t)
    pose(B, -1, t)
    atmos(t)
    if t < 2.6 and plan.get("opening") == "wide":
        camera((1.18 - t * 0.72, -7.9 + t * 0.77, 1.28), (0, 0, 0.92), 37, 0.025)
    elif t < 2.6 and plan.get("opening") == "overhead":
        camera((1.48, -1.6, 9 - t * 0.64), (0, 0, 0.4), 38, t * 0.16)
    elif t < 2.6 or t >= 15.5:
        f = 1 if t < 2.6 else -1
        ch = A if f == 1 else B
        h = (
            ch[0].location
            + ch[0].rotation_euler.to_matrix()
            @ ch[1].rotation_euler.to_matrix()
            @ ch[2].location
        )
        camera(
            h + V((f * (1.26 - 0.185 * (t if f == 1 else t - 15.5)), -0.71, 0.07)),
            h + V((0, 0.02, -0.035)),
            58,
            -0.08,
        )
    elif t < 3.65:
        camera((-1.48, -1.51, 0.56 + 0.36 * (t - 2.6)), (-2.27, -0.2, 1.09), 48, 0.19)
    elif t < 4.53:
        camera((-1.7, -5.22, 0.42), (0, 0, 0.87), 36, -0.1)
    elif t < 6.1:
        camera(
            (2.4 * sin((t - 5.3) * 2), -4.62, 0.65),
            (0, 0, 1.04 + height(t)),
            38,
            0.18 * cos(3 * t),
        )
    elif t < 7.6:
        camera((0.82, -2.65, 1.83), (0, 0, 1.14), 39, -0.17)
    elif t < 9.45 and plan.get("camera") == "low":
        camera((1.4 * sin(t * 2), -4.84, 0.23), (0, 0, 0.84), 37, 0.14 * cos(t * 2))
    elif t < 9.45:
        camera((1.42 + 1.8 * (t - 8.3), -2.2, 7.65), (0, 0, 0.38), 40, 0.15)
    elif t < 11.85 and plan.get("camera") == "overhead":
        camera((1.1, -2.3, 5.4), (0, 0, 0.61), 41, 0.3 * (t - 10))
    elif t < 11.85 and plan.get("camera") == "orbit":
        camera(
            (
                3.96 * sin((t - 10.63) * 0.87),
                -3.96 * cos((t - 10.63) * 0.87),
                1.38 + 0.88 * cos(2 * t),
            ),
            (0, 0, 1.02),
            42,
            0.096 * sin(t * 3),
        )
    elif t < 11.85:
        camera((-1.4 + 1.2 * (t - 9.45), -3.42, 0.93), (0, 0, 1), 41, -0.07)
    elif t < 13.18:
        camera((-3.11, -1.07, 1.61), (0.21, 0, 1.1), 34, 0.13)
    else:
        camera(
            (0.52, -4.49 - (t - 13.2) * 0.95, 0.42),
            (
                0,
                0,
                0.81
                + (max(0, 1 - ((t - 13.45) / 0.62) ** 2) if moves[-1] == "leap" else 0),
            ),
            39,
        )


# Distant painted sky, mountain ridges and lacquered bridge.
def mix(a, d, u):
    return "".join(
        "%02x" % round(int(a[i : i + 2], 16) * (1 - u) + int(d[i : i + 2], 16) * u)
        for i in (0, 2, 4)
    )


def ring(a, r, z):
    return (r * sin(a), r * cos(a), z)


for j in range(90):
    z = j * 0.6 - 5
    c = (
        mix("f89975", "472653", clamp((z + 1) / 18))
        if z < 17
        else mix("472653", "141736", clamp((z - 17) / 28))
    )
    if night:
        c = mix("4574a6", "101335", clamp((z + 4) / 21))
    elif dawn:
        c = mix("ffcc99", "5366ac", clamp((z + 3) / 23))
    v = []
    faces = []
    for k in range(41):
        a = k * pi / 20
        v.extend([ring(a, 53, z), ring(a, 53, z + 0.61)])
        if k:
            faces.append((2 * k - 2, 2 * k, 2 * k + 1, 2 * k - 1))
    mesh(None, v, faces, c)
rod(None, (3, 49, 7), (3, 49.03, 7), 6.55, "d7faff" if night else "fff3b3", n=96)
for j in range(95):
    a = random.uniform(-pi, pi)
    z = random.uniform(1, 17)
    poly(
        None,
        [
            ring(a - 0.17, 43, z),
            ring(a, 43, z + 0.18),
            ring(a + 0.24, 43, z),
            ring(a, 43, z - 0.07),
        ],
        "5079a2" if night else "ffb37f" if z < 7 else "c76b76",
    )
for j, c in enumerate(
    ["416498", "274470", "222e54", "171635"]
    if night
    else ["ad5869", "803956", "512745", "2d213e"]
):
    v = []
    faces = []
    for k in range(901):
        a = k * pi / 450
        z = (
            2.9
            - j * 0.68
            + sin(9 * a + j) * 1.12
            + 0.41 * sin(28 * a + j)
            + random.random() * 0.45
        )
        v.extend([ring(a, 37 - j * 6, -6), ring(a, 37 - j * 6, z)])
        if k:
            faces.append((2 * k - 2, 2 * k, 2 * k + 1, 2 * k - 1))
    mesh(None, v, faces, c)
box(None, (0, 0, -0.48), (80, 80, 0.06), "633057")
for i in range(350):
    x = random.uniform(-13, 13)
    y = random.uniform(-14, 17)
    box(
        None,
        (x, y, -0.438),
        (random.uniform(0.16, 2), 0.037, 0.004),
        random.choice(["a54561", "c95760", "37254b"]),
    )
box(None, (0, 0, -0.134), (24, 3.3, 0.24), ink)
for j in range(-38, 39):
    x = j * 0.297
    box(
        None,
        (x, 0, -0.023),
        (0.289, 3.24, 0.043),
        random.choice(["523247", "61364a", "553045", "4e2941"]),
    )
    for k in range(3):
        box(
            None,
            (x + random.uniform(-0.1, 0.1), random.uniform(-1, 1), -0.001),
            (0.007, random.uniform(0.2, 1), 0.002),
            "844458",
        )
for s in [-1, 1]:
    for i in range(-5, 6):
        x = i * 1.8
        y = 1.58 * s
        if s < 0 and abs(x) < 4:
            continue
        box(None, (x, y, 0.29), (0.119, 0.119, 0.58), ["340f27", "8c1931", "d23533"])
        box(None, (x, y, 0.58), (0.15, 0.15, 0.052), gold)
        if i % 2 == 0:
            rod(None, (x, y, 0.61), (x, y, 0.93), 0.117, "ffb648", 0.117, 8)
            rod(None, (x, y, 0.93), (x, y, 1.04), 0.195, ink, 0.044)
            for m in range(4):
                rod(
                    None,
                    (x, y, 0.62 + 0.096 * m),
                    (x, y, 0.632 + 0.096 * m),
                    0.121,
                    "ab332a",
                )
    if s == 1:
        for z in [0.18, 0.452]:
            box(None, (0, 1.58, z), (22, 0.067, 0.057), "a52c37")
for x, y in [(-6, 6), (5.5, 8), (-9, -5)]:
    for s in [-1, 1]:
        rod(
            None,
            (x + s * 1.44, y, -0.6),
            (x + s * 1.35, y, 4.1),
            0.175,
            ["501531", "a01d36", "ef492d"],
        )
        rod(None, (x + s * 1.44, y, -0.6), (x + s * 1.42, y, 0.43), 0.2, ink)
    box(None, (x, y, 3.24), (4.17, 0.18, 0.19), "a51d31")
    box(None, (x, y, 3.99), (5.14, 0.37, 0.22), "da3122")
    box(None, (x, y, 4.14), (5.48, 0.49, 0.14), ink)
    for s in [-1, 1]:
        rod(None, (x + s * 2.22, y, 4.15), (x + s * 3.04, y, 4.39), 0.195, ink, 0.026)
    box(None, (x, y - 0.19, 3.63), (0.35, 0.13, 0.669), gold)
    box(None, (x, y - 0.27, 3.63), (0.3, 0.1, 0.61), ink)
leaves = []
for j in range(224):
    leaf = poly(
        None,
        [(-0.053, 0, 0), (0, -0.019, 0.016), (0.042, 0, 0), (0, 0.017, -0.023)],
        random.choice(["ff3742", "fe7352", "ffd284"]),
    )
    if weather != "petals":
        leaf.data.materials[0] = mat("b6d5ff" if j % 3 else "ffffff")
        leaf.scale = (0.23, 0.35, 0.31) if weather == "snow" else (0.09, 0.062, 4)
    leaves.append(
        (leaf, random.uniform(-8, 8), random.uniform(-3, 6), random.uniform(0, 5))
    )
shadows = [rod(None, (0, 0, 0), (0, 0, 0.002), 1, "271b35", n=32) for _ in range(2)]
sparks = []
for j in range(80):
    p = loft(
        None,
        [(0, 0.002, 0.002), (0.36, 0.012, 0.012), (1, 0.0001, 0.0001)],
        random.choice([white, gold, "ff5836"]),
        4,
    )
    sparks.append(
        (
            p,
            V(
                (
                    random.uniform(-1, 1),
                    random.uniform(-0.55, 0.55),
                    random.uniform(-1, 1),
                )
            ).normalized()
            * random.uniform(1.7, 7),
        )
    )


def atmos(t):
    for j, (o, x, y, z) in enumerate(leaves):
        o.location = (
            (x + 1.27 * t) % 16 - 8,
            y + 0.35 * sin(t * 2 + j),
            (z - 0.72 * t) % 5,
        )
        o.rotation_euler = (t * 3 + j, j + 2 * t, j + t * 1.87)
        if weather == "rain":
            o.location = ((x + 0.9 * t) % 16 - 8, y, (z - 7 * t) % 5)
            o.rotation_euler = (0, -0.16, 0)
        elif weather == "snow":
            o.location = (
                (x + 0.35 * t) % 16 - 8 + 0.12 * sin(2 * t + j),
                y,
                (z - 0.57 * t) % 5,
            )
    for ch, o in zip((A, B), shadows):
        o.location = (*ch[0].location.xy, 0.003)
        o.scale = (0.67, 0.23, 0.002)
    dt = beat(t)[1]
    for p, v in sparks:
        p.hide_render = not -0.012 <= dt < 0.32
        if p.hide_render:
            continue
        a = V(
            (
                0,
                0,
                1.24
                + 1.03
                * (
                    height(t)
                    + (
                        max(0, 1 - ((t - 13.45) / 0.62) ** 2)
                        if moves[-1] == "leap"
                        else 0
                    )
                ),
            )
        )
        aim(
            p,
            a + v * dt + Z * (-4 * dt * dt),
            a + v * (dt + 0.041) + Z * (-4 * dt * dt),
        )
        p.scale *= 1 - dt / 0.32


sc.render.filepath = str(dest / "shot")
if len(args) > 2 and args[2] != "bake":
    for k in args[2:]:
        update(float(k))
        sc.render.filepath = str(dest / (k + ".png"))
        b.ops.render.render(write_still=True)
else:
    dynamic = (
        [cam]
        + [
            o
            for ch in [A, B]
            for o in [*ch[:4], *ch[4], *[p for limb in ch[5] for p in limb], ch[6]]
        ]
        + [o for o, *rest in leaves + sparks]
        + shadows
    )
    for frame in range(1, 649):
        update((frame - 1) / 36)
        for o in dynamic:
            prop = (
                "rotation_quaternion"
                if o.rotation_mode == "QUATERNION"
                else "rotation_euler"
            )
            for k in ("location", prop, "scale"):
                o.keyframe_insert(data_path=k, frame=frame)
        for p, v in sparks:
            p.keyframe_insert(data_path="hide_render", frame=frame)
            p.hide_viewport = p.hide_render
            p.keyframe_insert(data_path="hide_viewport", frame=frame)
        cam.data.keyframe_insert(data_path="lens", frame=frame)
    sc.frame_set(1)
    if len(args) > 2:
        sc.render.filepath = "//frames/shot"
        sc.render.resolution_percentage = 100
        for area in b.context.screen.areas:
            if area.type == "VIEW_3D":
                space = area.spaces.active
                space.region_3d.view_perspective = "CAMERA"
                space.overlay.show_overlays = False
                space.shading.light = "FLAT"
                space.shading.color_type = "MATERIAL"
        b.ops.wm.save_as_mainfile(
            filepath=str(dest / "Tuyet-kiem.blend"), compress=True
        )
    else:
        b.ops.render.render(animation=True)
