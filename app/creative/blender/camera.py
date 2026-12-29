"""Turn a contracts.Camera into motionlib keyframes that keep the subject framed.

Needs only math, numpy and motionlib (no pydantic), and takes the camera as a
model or as the dict in ctx["shot"]["camera"], so a Blender scene can use it.
"""

import math

import numpy as np

try:
    from app.creative.blender import motionlib as ml
except ImportError:  # inside Blender only the scene folder is on sys.path
    import motionlib as ml

# Subject diameter as a share of the frame's shorter side.
FILL = {
    "establishing": 0.15, "wide": 0.3, "medium": 0.55, "close_up": 0.82,
    "extreme_close_up": 1.6,
}
ELEVATION = {"eye": 4, "low": -18, "high": 35, "overhead": 82, "dutch": 4}
# Where the subject sits in a vertical frame, as 0-1 from the top left. The
# bottom 20 % and the right 12 % are covered by the platform's own controls.
SAFE_RIGHT, SAFE_BOTTOM = 0.88, 0.80
ANCHOR = (SAFE_RIGHT / 2, SAFE_BOTTOM / 2)
FOLLOW_LAG = 0.15


def _field(camera, name):
    return camera[name] if isinstance(camera, dict) else getattr(camera, name)


def distance(radius, fill, lens_mm, aspect=9 / 16, sensor_mm=36.0):
    """Distance at which a sphere's diameter is fill of the shorter side."""
    if min(radius, fill, lens_mm, aspect) <= 0:
        raise ValueError("radius, fill, lens_mm and aspect must be positive")
    half = fill * min(ml.half_extents(lens_mm, aspect, sensor_mm))
    return radius * math.sqrt(1 + 1 / half**2)


def _direction(azimuth, elevation):
    a, e = math.radians(azimuth), math.radians(elevation)
    return np.array([math.cos(a) * math.cos(e), math.sin(a) * math.cos(e), math.sin(e)])


def rig(
    camera, duration, subject=(0.0, 0.0, 0.0), radius=1.0, *, fill=None,
    aspect=9 / 16, sensor_mm=36.0, azimuth=-90.0, floor=None, near=None,
):
    """JSON-safe camera path for motionlib.camera_at(rig, t) and project().

    subject: a position, or motionlib.spline keys [(time, position)].
    fill: share of the shorter side; the default follows the shot size. It
        holds at the end of dolly_in, at the start of dolly_out, else throughout.
    azimuth: side the camera stands on; -90 is Blender's front view. follow
        ignores it and stays behind a moving subject.
    floor: lowest camera height. near: distance of the foreground object that
        rack_focus starts on (default 40 % of the way to the subject).
    """
    move, lens = _field(camera, "move"), _field(camera, "lens_mm")
    angle = _field(camera, "angle")
    if duration <= 0:
        raise ValueError("duration must be positive")
    fill = FILL[_field(camera, "size")] if fill is None else fill
    base = distance(radius, fill, lens, aspect, sensor_mm)
    wide, tall = ml.half_extents(lens, aspect, sensor_mm)
    anchor = ANCHOR if aspect < 1 else (0.5, 0.5)
    moving = isinstance(subject[0], (list, tuple))
    keys = subject if moving else [(0.0, subject)]
    elevation = ELEVATION[angle]
    roll = math.radians(10) if angle == "dutch" else 0.0
    # Seen from above, world up would spin the picture as the camera slides.
    up_axis = (-_direction(azimuth, 0)).tolist() if angle == "overhead" else [0, 0, 1]
    # How far the subject may drift across the frame without leaving the safe area.
    share = fill if aspect < 1 else fill / aspect
    room = min(0.25, max(0.0, (SAFE_RIGHT if aspect < 1 else 1) - share - 0.06))

    def where(t):
        return ml.spline(t, keys)

    def sample(t):
        u = t / duration
        # Half eased, half constant: it settles without stopping dead at a cut.
        u = (u + ml.ease("in_out", u)) / 2
        side, up, d, slide, drift = azimuth, elevation, base, 0.0, 0.0
        aim = where(t)
        if move == "dolly_in":
            d = base * (1.45 - 0.45 * u)
        elif move == "dolly_out":
            d = base * (1 + 0.45 * u)
        elif move == "orbit":
            side += 50 * (u - 0.5)
        elif move == "crane":
            up = min(82, elevation - 8 + 30 * u)
        elif move == "parallax":
            slide = 0.36 * (u - 0.5) * base
        elif move == "track" and not moving:
            slide = 0.36 * (u - 0.5) * base
            drift = room * (u - 0.5) * 2 * wide * base
        elif move == "follow":
            aim = ml.drag(where, t, FOLLOW_LAG)
            travel = ml.drag(lambda x: ml.spline_tangent(x, keys), t, FOLLOW_LAG)
            if math.hypot(travel[0], travel[1]) > 1e-6:
                side = math.degrees(math.atan2(-travel[1], -travel[0]))
            up = max(up, 12) if angle == "eye" else up
        out = _direction(side, up)
        axes = ml.look_at(out, (0, 0, 0), up_axis, roll)
        # Sliding eye and target together moves the subject off centre without
        # turning the camera, which would tilt the horizon.
        shift = axes[:, 0] * (0.5 - anchor[0]) * 2 * wide * d
        shift = shift + axes[:, 1] * (anchor[1] - 0.5) * 2 * tall * d
        shift = shift + axes[:, 0] * drift
        eye = aim + out * d + shift + axes[:, 0] * (slide - drift)
        if floor is not None:
            eye[2] = max(eye[2], floor)
        focus = float(np.linalg.norm(eye - where(t)))
        if move == "rack_focus":
            start = 0.4 * focus if near is None else near
            focus = start + (focus - start) * ml.ease("in_out_strong", t / duration)
        return eye, aim + shift, focus

    count = max(4, math.ceil(duration * 6))
    times = [duration * k / count for k in range(count + 1)]
    path = [sample(t) for t in times]
    return {
        "eye": [[t, p[0].tolist()] for t, p in zip(times, path)],
        "target": [[t, p[1].tolist()] for t, p in zip(times, path)],
        "focus": [[t, p[2]] for t, p in zip(times, path)],
        "up": up_axis,
        "roll": roll,
        "lens_mm": float(lens),
        "sensor_mm": float(sensor_mm),
        "aspect": float(aspect),
    }


def in_safe_area(x, y):
    """Whether a 0-1 screen point is clear of the platform's controls."""
    return 0 <= x <= SAFE_RIGHT and 0 <= y <= SAFE_BOTTOM


def subject_box(path, t, subject, radius):
    """Screen box (left, top, right, bottom) of the subject's sphere at time t."""
    eye, axes, _ = ml.camera_at(path, t)
    toward = np.asarray(subject, float) - eye
    reach = float(np.linalg.norm(toward))
    if reach <= radius:
        raise ValueError("The camera is inside the subject")
    # Silhouette circle: where the tangent cone from the eye touches the sphere.
    centre = eye + toward * (1 - (radius / reach) ** 2)
    size = radius * math.sqrt(1 - (radius / reach) ** 2)
    n = toward / reach
    a = np.cross(n, axes[:, 1])
    a /= np.linalg.norm(a)
    b = np.cross(n, a)
    ring = [
        ml.project(path, t, centre + size * (math.cos(k) * a + math.sin(k) * b))
        for k in np.linspace(0, 2 * math.pi, 48, endpoint=False)
    ]
    xs, ys = [p[0] for p in ring], [p[1] for p in ring]
    return min(xs), min(ys), max(xs), max(ys)
