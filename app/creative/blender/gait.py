"""How an imported animal moves: numbers only, so it is tested without Blender.

A walk cycle holds its own speed: while a foot stands, it slides backwards under the
body exactly as fast as the animal would travel. Reading that from the mesh lets the
playback follow any path without the feet sliding, and tells which way the model faces.
"""

import math
import re

import numpy as np

try:
    from app.creative.blender.oceanlib import pchip, smooth
except ImportError:  # inside Blender only the scene folder is on sys.path
    from oceanlib import pchip, smooth

RATE = 120  # samples a second in every table
STILL = re.compile(r"idle|stand|survey|breath|rest|wait")
RUN = re.compile(r"run|gallop|canter|jog|sprint")
TRAVEL = re.compile(r"walk|run|trot|gallop|canter|jog|sprint|crawl|sneak|march")
ALOFT = re.compile(r"fly|flap|glid|soar|hover|swim")
REPEAT = re.compile(r"danc|eat|graz|roar_loop|loop")
FINAL = re.compile(r"death|die|dead|sit|sleep|lie|lay")


class Cycle:
    """travel: model units covered in one loop (x, y), or None when nothing steps.
    drift: root motion in the file, to take away. course: how much of the travel is done
    at evenly spaced phases, 0 to 1. landings: [(phase, x, y)] of footfalls."""

    def __init__(self, travel, drift, course=(0.0, 1.0), landings=()):
        self.travel, self.drift = travel, drift
        self.course, self.landings = np.asarray(course, float), list(landings)


def cycle(points, height, flying=False):
    """Read one loop. points: vertex positions (samples + 1, vertices, 3); the last sample
    is the first one again. flying: a run, whose feet only brush the ground, so the body
    moves at one speed and the fastest contact tells it."""
    points = np.asarray(points, float)
    steps = len(points) - 1
    drift = (points[-1] - points[0]).mean(axis=0)[:2]
    if np.linalg.norm(drift) < 0.2 * height:
        drift = np.zeros(2)
    points = points.copy()
    points[..., :2] -= drift * (np.arange(steps + 1) / steps)[:, None, None]
    none = Cycle(drift if drift.any() else None, drift)
    lowest = points[..., 2].min(axis=0)
    ever = np.flatnonzero(lowest < lowest.min() + 0.15 * height)
    # Tails and bellies hang near the ground too, but hardly move along it.
    ever = ever[np.ptp(points[:, ever, :2], axis=0).max(axis=1) > 0.1 * height]
    if len(ever) < 3:
        return none
    low = points[:, ever]
    rise = np.abs(np.diff(low[..., 2], axis=0))
    middle = (low[1:, :, 2] + low[:-1, :, 2]) / 2
    # The ground is where soles linger. Toes may dip below it as a foot lifts off.
    grid = np.linspace(lowest.min(), lowest.min() + 0.15 * height, 100)
    resting = middle[rise < 0.004 * height]
    if not len(resting):
        return none
    dwell = np.exp(-0.5 * ((grid[:, None] - resting) / (0.006 * height)) ** 2).sum(axis=1)
    level = grid[np.argmax(dwell >= 0.5 * dwell.max())]
    weight = np.exp(-((rise / (0.006 * height)) ** 2)) * (np.abs(middle - level) < 0.03 * height)
    total = weight.sum(axis=1)
    known = np.flatnonzero(total > 0.15 * np.median(total[total > 0.5])) if (total > 0.5).any() else []
    if len(known) < 2:
        return none
    move = np.diff(low[..., :2], axis=0)
    slip = np.zeros((steps, 2))
    slip[known] = (weight[known, :, None] * move[known]).sum(axis=1) / total[known, None]
    around = np.concatenate([known - steps, known, known + steps])
    for i in range(2):  # in flight, between two stances, the body keeps its speed
        slip[:, i] = np.interp(np.arange(steps), around, np.tile(slip[known, i], 3))
    if flying:
        floor = np.percentile(low[..., 2], 0.2)
        brush = low[..., 2] < floor + 0.035 * height
        brush = brush[:-1] & brush[1:]
        speeds = np.array([move[k][brush[k]].mean(axis=0) for k in range(steps) if brush[k].any()]).reshape(-1, 2)
        size = np.array([brush[k].sum() for k in range(steps) if brush[k].any()], float)
        if len(speeds):
            # Feet skim forward too; the direction that carries most of the soles is the push.
            axis = int(np.abs(speeds).sum(axis=0).argmax())
            push = np.sign((size * speeds[:, axis]).sum()) or 1.0
            pushing = speeds[:, axis] * push > 0
            along = np.sort(speeds[pushing, axis] * push)
            slip[:] = np.median(speeds[pushing], axis=0)
            slip[:, axis] = push * along[int(0.65 * (len(along) - 1))]
    travel = -slip.sum(axis=0)
    reach = np.linalg.norm(travel)
    if reach < 0.12 * height:
        return none
    ahead = travel / reach
    pace = np.maximum(-slip @ ahead, 0)
    # A step that rests between strides must stop the body with it. In an even walk the
    # full rhythm would look like jerking, so only half of it is passed on.
    if np.mean(pace < 0.08 * pace.mean()) < 0.25:
        pace = 0.5 * pace + 0.5 * pace.mean()
    pace = (np.roll(pace, 1) + 2 * pace + np.roll(pace, -1)) / 4 + 0.02 * reach / steps
    course = np.concatenate([[0], np.cumsum(pace)])
    # A footfall is where soles start to rest, on each side of the body.
    planted = weight > 0.35
    fresh = planted & np.roll(planted, -1, 0) & ~np.roll(planted, 1, 0) & ~np.roll(planted, 2, 0)
    across = (low[:-1, :, :2].mean(axis=0) - np.median(points[0][:, :2], axis=0)) @ [-ahead[1], ahead[0]]
    landings = []
    for side in (across > 0, across <= 0):
        for k in range(steps):
            new = np.flatnonzero(fresh[k] & side)
            if len(new) < 2:
                continue
            spot = low[k, new, :2].mean(axis=0)
            near = [f for f in landings if f[3] is side and np.linalg.norm(spot - f[1:3]) < 0.6 * height
                    and min(abs(f[0] - k), steps - abs(f[0] - k)) <= steps // 5]
            if not near:
                landings.append((k, *spot, side))
    landings = sorted((k / steps, float(x), float(y)) for k, x, y, _ in landings)
    return Cycle(travel, drift, course / course[-1], landings)


def front(travel):
    """Degrees the model faces, seen from above; the glTF front is -90."""
    if travel is None:
        return -90.0
    angle = math.degrees(math.atan2(travel[1], travel[0]))
    square = round(angle / 90) * 90
    return float(square if abs(angle - square) < 20 else angle)


def _blur(values, seconds):
    """Gaussian smoothing over time; the ends hold."""
    sigma = seconds * RATE
    reach = int(3 * sigma) + 1
    kernel = np.exp(-0.5 * (np.arange(-reach, reach + 1) / sigma) ** 2)
    kernel /= kernel.sum()
    values = np.asarray(values, float)
    flat = values.reshape(len(values), -1)
    wide = np.concatenate([np.repeat(flat[:1], reach, 0), flat, np.repeat(flat[-1:], reach, 0)])
    return np.stack([np.convolve(c, kernel, "valid") for c in wide.T], 1).reshape(values.shape)


class Track:
    """Position, heading and pace of one animal at every moment of the shot."""

    def __init__(self, path, duration, heading=-60.0, facing=(), offset=(0, 0, 0), wander=None):
        # A second more than the shot, for the frames that dissolve into the next one.
        self.t = np.arange(int((duration + 1) * RATE) + 2) / RATE
        times = [k["t"] for k in path]
        points = np.array([k["at"] for k in path], float)
        if len(path) == 1:
            at = np.repeat(points, len(self.t), 0)
        else:
            at = np.stack([pchip(times, points[:, i], self.t) for i in range(3)], 1)
            at = _blur(at, 0.12)
        self.at = at + np.asarray(offset, float)
        if wander is not None:
            self.at[:, :2] += wander(self.t)
        step = np.diff(self.at, axis=0, append=self.at[-1:])
        step[-1] = step[-2]
        self.pace = np.linalg.norm(step[:, :2], axis=1) * RATE
        going = self.pace > max(0.02, 0.08 * self.pace.max())
        turn = np.full(len(self.t), np.radians(heading))
        if len(path) > 1 and going.any():
            angle = np.arctan2(step[:, 1], step[:, 0])
            last = np.maximum.accumulate(np.where(going, np.arange(len(going)), -1))
            last[last < 0] = np.argmax(going)
            turn = _blur(np.unwrap(angle[last]), 0.14)
        if facing:
            keys = np.radians([k["heading"] for k in facing])
            keys = keys + math.tau * np.round((np.interp(facing[0]["t"], self.t, turn) - keys[0]) / math.tau)
            start = [k["t"] for k in facing]
            aim = pchip(start, keys, self.t) if len(keys) > 1 else np.full(len(self.t), keys[0])
            w = smooth(start[0] - 0.45, start[0], self.t) if start[0] > 0 else np.ones(len(self.t))
            turn = turn * (1 - w) + aim * w
        self.turn = turn
        # Lean into a bend, as a running animal does.
        rate = np.gradient(turn, 1 / RATE)
        self.lean = _blur(np.clip(-rate * self.pace / 9.8 * 0.6, -0.22, 0.22), 0.15)

    def shift(self, ahead):
        """Move along the path by some metres at every moment."""
        gone = np.concatenate([[0], np.cumsum(self.pace)[:-1]]) / RATE
        gone = gone + np.arange(len(gone)) * 1e-9
        for i in range(2):
            self.at[:, i] = np.interp(gone + ahead, gone, self.at[:, i])

    def __call__(self, t):
        """(position, heading in radians, lean in radians)"""
        at = np.array([np.interp(t, self.t, self.at[:, i]) for i in range(3)])
        return at, float(np.interp(t, self.t, self.turn)), float(np.interp(t, self.t, self.lean))


class Clip:
    """What the timeline must know about one action."""

    def __init__(self, name, seconds, reach=0.0, course=(0.0, 1.0)):
        self.name, self.seconds = name, max(1e-3, float(seconds))
        self.reach = float(reach)  # metres travelled in one loop, 0 when it does not step
        self.course = np.asarray(course, float)

    @property
    def speed(self):
        return self.reach / self.seconds


def choose(clips, pace, aloft=False):
    """The action that suits a pace in metres a second, or None without any."""
    names = list(clips)
    if aloft and (found := [n for n in names if ALOFT.search(n)]):
        return found[0]
    steps = [n for n in names if clips[n].reach and TRAVEL.search(n)] or [
        n for n in names if clips[n].reach]
    slowest = min((clips[n].speed for n in steps), default=0)
    if steps and pace > 0.12 * slowest:
        return min(steps, key=lambda n: abs(math.log(pace / clips[n].speed)))
    still = [n for n in names if STILL.search(n)]
    if still:
        return still[0]
    if pace > 0 and (found := [n for n in names if TRAVEL.search(n) or ALOFT.search(n)]):
        return found[0]
    return None


def natural(clips, track, start, end):
    """[(time, action)] an animal does by itself between two times."""
    grid = np.arange(start, end, 0.1)
    if not len(grid):
        return []
    pace = np.interp(grid, track.t, _blur(track.pace, 0.15))
    high = np.interp(grid, track.t, track.at[:, 2]) > 0.05
    picks = [choose(clips, p, h) for p, h in zip(pace, high)]
    runs = []
    for t, name in zip(grid, picks):
        if not runs or runs[-1][1] != name:
            runs.append([float(t), name])
    # A gait held for less than half a second would only be a stumble.
    kept = []
    for k, (t, name) in enumerate(runs):
        until = runs[k + 1][0] if k + 1 < len(runs) else end
        if until - t < 0.5 and len(runs) > 1 and (kept or k + 1 < len(runs)):
            if not kept:
                runs[k + 1][0] = t
            continue
        if not kept or kept[-1][1] != name:
            kept.append((t, name))
    return kept


def own_pace(path, clips, moves):
    """The same path, timed so that the model walks or runs it at the speed of its own
    steps. The times given only order the points and hint at how fast it should be."""
    if len(path) < 2:
        return path
    points = np.array([k["at"] for k in path], float)
    gone = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(points[:, :2], axis=0), axis=1))])
    first = path[0]["t"]
    name = next((m["action"] for m in moves if m["t"] <= first + 1e-6), None)
    if name is None or not clips[name].reach:
        name = choose(clips, gone[-1] / (path[-1]["t"] - first))
    if name is None or not clips[name].reach or gone[-1] < 1e-6:
        return path
    times = first + np.maximum(gone / clips[name].speed, np.arange(len(path)) * 1e-3)
    return [{"t": float(t), "at": k["at"]} for t, k in zip(times, path)]


class Timeline:
    """Which action plays when, and how far it has got."""

    FADE = 0.28

    def __init__(self, clips, track, moves, duration, offset=0.0):
        self.parts = []  # (start, clip name, repeats, phase table over track.t)
        end = duration + 1.0
        plan = []
        keys = sorted(moves, key=lambda m: m["t"])
        if not keys or keys[0]["t"] > 0:
            plan += [(t, n, None, None, None) for t, n in
                     natural(clips, track, 0.0, keys[0]["t"] if keys else end)]
        for k, move in enumerate(keys):
            until = keys[k + 1]["t"] if k + 1 < len(keys) else end
            clip = clips[move["action"]]
            repeat = move["repeat"]
            if repeat is None:
                repeat = bool(clip.reach or STILL.search(clip.name) or REPEAT.search(clip.name)
                              or TRAVEL.search(clip.name) or ALOFT.search(clip.name))
                repeat = repeat and not (FINAL.search(clip.name) or "jump" in clip.name)
            hold = move["hold"] if move["hold"] is not None else bool(FINAL.search(clip.name))
            plan.append((move["t"], clip.name, move["speed"], repeat, None))
            done = move["t"] + clip.seconds / (move["speed"] or 1) - 0.8 * self.FADE
            if not repeat and not hold and done < until - 0.3:
                plan += [(t, n, None, None, None) for t, n in natural(clips, track, done, until)]
        dt = 1 / RATE
        for k, (start, name, speed, repeat, _) in enumerate(plan):
            if name is None:
                self.parts.append((start, None, False, np.zeros(len(track.t))))
                continue
            clip = clips[name]
            stop = plan[k + 1][0] if k + 1 < len(plan) else end
            inside = (track.t >= start) & (track.t <= stop)
            pace = track.pace
            if speed is not None:
                rate = np.full(len(track.t), speed / clip.seconds)
            elif clip.reach and pace[inside].mean() > 0.05 * clip.speed:
                rate = np.clip(pace / clip.speed, 0.3, 3.0) / clip.seconds
            else:
                rate = np.full(len(track.t), 1 / clip.seconds)
            phase = np.concatenate([[0], np.cumsum(rate)[:-1]]) * dt
            phase -= np.interp(start, track.t, phase)
            repeats = True if repeat is None else repeat
            if repeats:
                first = offset
                if k and (last := self.parts[-1])[1] and clip.reach and clips[last[1]].reach:
                    first = np.interp(start, track.t, last[3])  # keep step from walk to run
                phase += first
            self.parts.append((start, name, repeats, phase))
        self.t = track.t
        self._push(clips, track)

    def _push(self, clips, track):
        """Let the body advance in the rhythm its feet push, not at an even speed."""
        ahead = np.zeros(len(self.t))
        for k, (start, name, repeats, phase) in enumerate(self.parts):
            if not name or not repeats or not clips[name].reach or not track.pace.any():
                continue
            stop = self.parts[k + 1][0] if k + 1 < len(self.parts) else self.t[-1] + 1
            w = smooth(start, start + self.FADE, self.t) if k else 1.0
            w = w * (1 - smooth(stop, stop + self.FADE, self.t))
            part = phase % 1.0
            course = clips[name].course
            done = np.interp(part, np.linspace(0, 1, len(course)), course)
            # Slower or faster playback than the path keeps its share of the push only.
            fits = np.clip(track.pace / max(1e-6, clips[name].speed), 0, 1)
            ahead += w * fits * (done - part) * clips[name].reach
        track.shift(ahead)

    def _at(self, part, t):
        _, name, repeats, table = part
        phase = float(np.interp(t, self.t, table))
        return name, (phase % 1.0 if repeats else min(1.0, max(0.0, phase)))

    def __call__(self, t):
        """[(action, phase, weight)], at most two while one fades into the next."""
        k = max([i for i, p in enumerate(self.parts) if p[0] <= t + 1e-9], default=0)
        now = self._at(self.parts[k], t)
        if k == 0:
            return [(*now, 1.0)]
        w = float(smooth(0, self.FADE, t - self.parts[k][0]))
        if w >= 1:
            return [(*now, 1.0)]
        return [(*self._at(self.parts[k - 1], t), 1 - w), (*now, w)]

    def footfalls(self, landings):
        """[(time, x, y)] in the animal's own frame for every landing in the shot."""
        found = []
        for k, (start, name, repeats, table) in enumerate(self.parts):
            if not name or not landings.get(name):
                continue
            stop = self.parts[k + 1][0] if k + 1 < len(self.parts) else self.t[-1]
            a, b = np.searchsorted(self.t, (start, stop))
            seg, times = table[a:b], self.t[a:b]
            if len(seg) < 2 or seg[-1] - seg[0] < 1e-6:
                continue
            for phase, x, y in landings[name]:
                n = np.arange(math.ceil(seg[0] - phase), math.floor(seg[-1] - phase) + 1)
                found += [(float(np.interp(m + phase, seg, times)), x, y) for m in n]
        return sorted(found)


def herd(count, spread, gap, rng):
    """Offsets of animals that keep ``gap`` apart where the spread allows; one leads."""
    if count == 1:
        return np.zeros((1, 2))
    half = np.asarray(spread, float) / 2
    placed = [np.zeros(2)]
    for _ in range(count - 1):
        tries = rng.uniform(-half, half, (60, 2))
        room = np.min([np.linalg.norm((tries - p) / gap, axis=1) for p in placed], axis=0)
        placed.append(tries[np.argmax(np.minimum(room, 1.6) + rng.random(60) * 0.15)])
    return np.array(placed)


def clear(point, offsets, radius):
    """Whether a point keeps ``radius`` away from every one of the offsets."""
    return not len(offsets) or np.min(np.linalg.norm(offsets - point, axis=1)) >= radius


def footsteps(steps, duration, gap=0.15, most=24):
    """Sounds of the heavy steps among ``(time, loudness 0..1)``. Feet that land together
    are one thud, and steps too far away to be heard make none."""
    heard = []
    for t, loud in sorted(steps):
        if loud < 0.16 or not 0 <= t < duration - 0.05:
            continue
        if heard and t - heard[-1][0] < gap:
            heard[-1] = (heard[-1][0], max(heard[-1][1], loud))
        else:
            heard.append((t, loud))
    keep = sorted(sorted(heard, key=lambda x: -x[1])[:most])
    return [{"at": round(t, 3), "sound": "heavy_step", "gain_db": round(20 * math.log10(x), 1)} for t, x in keep]
