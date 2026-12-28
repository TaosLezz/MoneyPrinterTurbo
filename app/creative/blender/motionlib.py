"""Stateless motion helpers, shared by Blender scenes and the app.

Imports only math and numpy. Every value depends on time and seed alone, so
frames can render in any order and in several processes. Times are seconds,
angles are radians, Z is up.
"""

import math

import numpy as np

_MASK = (1 << 64) - 1


def _smooth(u):
    u = min(1.0, max(0.0, u))
    return u * u * u * (u * (6 * u - 15) + 10)


def _anticipate(u):
    dip = math.sin(2 * math.pi * u) ** 2 if u < 0.5 else 0.0
    return _smooth((u - 0.25) / 0.75) - 0.1 * dip


def _settle(u):
    # The sine term cancels the starting slope, (1-u)^2 the final one.
    wave = 4 * math.pi
    ring = math.cos(wave * u) + 6 / wave * math.sin(wave * u)
    return 1 - (1 - u) ** 2 * math.exp(-4 * u) * ring


EASES = {
    "linear": lambda u: u,
    "in": lambda u: u**3,
    "out": lambda u: 1 - (1 - u) ** 3,
    "in_out": lambda u: u * u * (3 - 2 * u),
    "in_out_strong": lambda u: 16 * u**5 if u < 0.5 else 1 - 16 * (1 - u) ** 5,
    "anticipate": _anticipate,
    "overshoot": lambda u: 1 - _anticipate(1 - u),
    "settle": _settle,
}


def ease(name, u):
    """Progress 0 to 1. anticipate dips below 0, overshoot and settle pass 1."""
    if name not in EASES:
        raise ValueError(f"Unknown ease {name!r}")
    if u <= 0:
        return 0.0
    return 1.0 if u >= 1 else float(EASES[name](u))


def _value(v):
    return float(v) if np.ndim(v) == 0 else np.array(v, dtype=float)


def _segment(t, keys):
    """Index i with keys[i] <= t < keys[i + 1], for t strictly inside."""
    return next(i for i in range(len(keys) - 1) if t < keys[i + 1][0])


def _check(keys):
    if not keys:
        raise ValueError("At least one key is required")
    if any(b[0] <= a[0] for a, b in zip(keys, keys[1:])):
        raise ValueError("Key times must increase")


def keyed(t, keys, default_ease="in_out"):
    """Interpolate [(time, value, optional ease)]; held outside the range.

    A key's ease shapes the move that arrives at that key.
    """
    _check(keys)
    if t <= keys[0][0]:
        return _value(keys[0][1])
    if t >= keys[-1][0]:
        return _value(keys[-1][1])
    i = _segment(t, keys)
    a, b = keys[i], keys[i + 1]
    u = ease(b[2] if len(b) > 2 else default_ease, (t - a[0]) / (b[0] - a[0]))
    start = _value(a[1])
    return start + (_value(b[1]) - start) * u


def _hermite(t, keys):
    times = [float(k[0]) for k in keys]
    points = [_value(k[1]) for k in keys]
    i = _segment(t, keys) if t < times[-1] else len(keys) - 2

    def slope(j):
        a, b = max(0, j - 1), min(len(keys) - 1, j + 1)
        return (points[b] - points[a]) / (times[b] - times[a])

    h = times[i + 1] - times[i]
    return (t - times[i]) / h, h, points[i], points[i + 1], slope(i), slope(i + 1)


def spline(t, keys):
    """C1 Catmull-Rom through [(time, point)]; held outside the range."""
    _check(keys)
    if t <= keys[0][0]:
        return _value(keys[0][1])
    if t >= keys[-1][0]:
        return _value(keys[-1][1])
    u, h, p, q, m, n = _hermite(t, keys)
    return (
        (1 + 2 * u) * (1 - u) ** 2 * p
        + u * u * (3 - 2 * u) * q
        + h * u * (1 - u) ** 2 * m
        - h * u * u * (1 - u) * n
    )


def spline_tangent(t, keys):
    """Velocity along spline(). Outside the range it keeps the end velocity,
    so a subject oriented by it never loses its heading."""
    _check(keys)
    if len(keys) == 1:
        return _value(keys[0][1]) * 0
    t = min(max(t, keys[0][0]), keys[-1][0])
    u, h, p, q, m, n = _hermite(t, keys)
    return (
        6 * u * (1 - u) / h * (q - p)
        + (1 - u) * (1 - 3 * u) * m
        + u * (3 * u - 2) * n
    )


def spring(t, start, target, t0=0.0, frequency=2.0, damping=0.4):
    """Release from rest at t0. frequency in Hz; damping 1 has no overshoot."""
    if frequency <= 0 or damping < 0:
        raise ValueError("frequency must be positive and damping not negative")
    start, target = _value(start), _value(target)
    x = t - t0
    if x <= 0:
        return start
    w = 2 * math.pi * frequency
    if abs(damping - 1) < 1e-6:
        left = (1 + w * x) * math.exp(-w * x)
    elif damping < 1:
        root = math.sqrt(1 - damping**2)
        left = math.exp(-damping * w * x) * (
            math.cos(w * root * x) + damping / root * math.sin(w * root * x)
        )
    else:
        root = math.sqrt(damping**2 - 1)
        a, b = w * (damping - root), w * (damping + root)
        left = (b * math.exp(-a * x) - a * math.exp(-b * x)) / (b - a)
    return target + (start - target) * left


def drag(fn, t, lag, softness=None):
    """Follow-through: fn averaged around t - lag, never looking ahead of t.

    softness is the half-width of the window, at most lag. fn is also called
    with times before the shot, so it must be defined there (keyed holds).
    """
    if lag < 0:
        raise ValueError("lag must not be negative")
    softness = min(lag, lag if softness is None else softness)
    if softness <= 0:
        return _value(fn(t - lag))
    total = 0.0
    weights = 0.0
    for k in range(-4, 5):
        weight = 1 + math.cos(math.pi * k / 5)
        total = total + weight * _value(fn(t - lag + softness * k / 4))
        weights += weight
    return total / weights


def _hash(i, seed):
    x = (i * 0x9E3779B97F4A7C15 + seed * 0xD1B54A32D192ED03 + 0x632BE59BD9B4E019) & _MASK
    x = ((x ^ (x >> 30)) * 0xBF58476D1CE4E5B9) & _MASK
    x = ((x ^ (x >> 27)) * 0x94D049BB133111EB) & _MASK
    return (x ^ (x >> 31)) / _MASK * 2 - 1


def noise(t, seed=0, frequency=1.0, octaves=2):
    """Smooth value noise in [-1, 1]."""
    total = weights = 0.0
    for k in range(octaves):
        x = t * frequency * 2**k
        i = math.floor(x)
        a, b = _hash(i, seed * 31 + k), _hash(i + 1, seed * 31 + k)
        total += (a + (b - a) * _smooth(x - i)) * 0.5**k
        weights += 0.5**k
    return total / weights


def noise3(t, seed=0, frequency=1.0, octaves=2):
    return np.array(
        [noise(t, seed * 3 + axis + 7919, frequency, octaves) for axis in range(3)]
    )


def handheld(t, seed=0, amount=0.02):
    """Slow camera sway to add to an eye position, each axis within amount."""
    return amount * noise3(t, seed, 0.4, 2)


def impact(t, t0, strength=1.0, decay=0.3):
    """Shake envelope: 0 before t0, a 40 ms attack, then a fall with time
    constant decay seconds. Multiply it with noise3(t, seed, 12)."""
    x = t - t0
    if x <= 0:
        return 0.0
    return strength * min(1.0, x / 0.04) * math.exp(-x / decay)


def look_at(eye, target, up=(0, 0, 1), roll=0.0):
    """3x3 matrix whose columns are a Blender camera's right, up and back axes."""
    eye, target = np.asarray(eye, float), np.asarray(target, float)
    back = eye - target
    size = np.linalg.norm(back)
    if size < 1e-9:
        raise ValueError("eye and target coincide")
    back = back / size
    right = np.cross(np.asarray(up, float), back)
    if np.linalg.norm(right) < 1e-6:  # looking along up
        right = np.cross((0.0, 1.0, 0.0) if abs(back[1]) < 0.9 else (1.0, 0, 0), back)
    right = right / np.linalg.norm(right)
    above = np.cross(back, right)
    c, s = math.cos(roll), math.sin(roll)
    return np.column_stack([c * right + s * above, c * above - s * right, back])


def camera_at(rig, t):
    """Evaluate a rig from camera.py: (eye, 3x3 rotation, focus distance)."""
    eye = spline(t, rig["eye"])
    target = spline(t, rig["target"])
    return eye, look_at(eye, target, rig["up"], rig["roll"]), spline(t, rig["focus"])


def half_extents(lens_mm, aspect, sensor_mm=36.0):
    """Tangents of the half field of view (horizontal, vertical).

    Matches Blender's sensor_fit AUTO: the sensor width spans the longer side.
    aspect is width / height.
    """
    long = sensor_mm / 2 / lens_mm
    return (long * aspect, long) if aspect < 1 else (long, long / aspect)


def project(rig, t, point):
    """Screen position (x, y, depth); x and y are 0-1 from the top left."""
    eye, rotation, _ = camera_at(rig, t)
    x, y, z = rotation.T @ (np.asarray(point, float) - eye)
    if z >= -1e-9:
        raise ValueError("The point is behind the camera")
    wide, tall = half_extents(rig["lens_mm"], rig["aspect"], rig["sensor_mm"])
    return 0.5 + x / -z / wide / 2, 0.5 - y / -z / tall / 2, -z


def _envelope(s, head, tail, power):
    return head + (tail - head) * np.asarray(s, float) ** power


def _scalar(v):
    return float(v) if np.ndim(v) == 0 else v


def swim(s, t, wavelength=1.0, frequency=1.0, amp_head=0.02, amp_tail=0.12, power=2):
    """Sideways offset of a fish midline at s (0 snout, 1 tail), number or array.

    Lengths are in body lengths. The wave travels from head to tail.
    """
    phase = 2 * math.pi * (np.asarray(s, float) / wavelength - frequency * t)
    return _scalar(_envelope(s, amp_head, amp_tail, power) * np.sin(phase))


def swim_angle(s, t, wavelength=1.0, frequency=1.0, amp_head=0.02, amp_tail=0.12, power=2):
    """Angle of the midline at s: atan of d swim / d s. power must be >= 1."""
    s = np.asarray(s, float)
    k = 2 * math.pi / wavelength
    phase = k * s - 2 * math.pi * frequency * t
    slope = (amp_tail - amp_head) * power * s ** (power - 1) * np.sin(phase)
    slope = slope + _envelope(s, amp_head, amp_tail, power) * k * np.cos(phase)
    return _scalar(np.arctan(slope))
