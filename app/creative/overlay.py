"""Captions and readouts drawn over finished frames as premultiplied RGBA.

    overlay = Overlay(board, words)
    layer = overlay.draw(frame)      # None when there is nothing to show

``words`` is ``[{"text", "start", "end"}]`` in seconds on the full timeline,
punctuation kept. Composite with ``rgb * (1 - a) + layer``.
"""

from __future__ import annotations

import re
from bisect import bisect_right

import skia

from app.creative.contracts import Hud, Storyboard
from app.creative.motion2d.canvas import (
    clamp, fill, font, line, mix, number, out_back, out_cubic, polygon, smooth,
    surface, text, width, wrap,
)

ACCENT = "#FFC83D"
WHITE = "#FFFFFF"
SHADE = "#070B12"
SENTENCE = re.compile(r"[.!?…:]+[\"'”’)\]]*$")
CLAUSE = re.compile(r"[,;–—-]+[\"'”’)\]]*$")
# Words that belong to what follows, so a caption should not end on them.
LEADING = set(
    "và của là một những các mọi mỗi với trong ngoài trên dưới từ đến tới ở tại cho "
    "bằng về như thì mà nhưng nếu khi vì để không chưa đã đang sẽ sắp rất quá hơn "
    "bị được do hai ba bốn năm sáu bảy tám chín mười "
    "con cái chiếc tờ quả loài người còn vẫn chỉ cũng lại vừa cả ngay tận sang nhiều "
    "hãy đừng tự cùng theo vài mấy trăm nghìn triệu tỷ xuống "
    "the a an of to in on at by for and or but if is are was were be with from "
    "this that these those its his her their our your my not no very more".split()
)
# Words that complete what stands before them, so a caption should not begin with them.
TRAILING = set("ấy này đó kia nhất hết nữa rồi lạ thôi đâu nhau mình".split())
# Common two-syllable words that read badly when a caption splits them.
PAIRS = {
    tuple(pair.split())
    for pair in (
        "sinh vật,bóng tối,áp suất,đại dương,trái đất,mặt trời,mặt trăng,thế giới,"
        "con người,cơ thể,ánh sáng,nhiệt độ,độ sâu,độ cao,tàu ngầm,động vật,thực vật,"
        "tuyệt đối,khổng lồ,bí ẩn,nguy hiểm,bất ngờ,tưởng tượng,khám phá,phát hiện,"
        "tồn tại,xuất hiện,biến mất,bắt đầu,kết thúc,tiếp tục,trở thành,cuối cùng,"
        "đầu tiên,duy nhất,hoàn toàn,thực sự,có thể,không thể,chưa từng,bao giờ,"
        "bao nhiêu,tại sao,vì sao,như thế,thế nào,điều gì,chuyện gì,ở đâu,nơi đây,"
        "bên trong,bên ngoài,bên dưới,phía trên,phía dưới,hàng triệu,hàng nghìn,"
        "hàng tỷ,việt nam,nhật bản,trung quốc,châu á,núi lửa,trọng lực,không khí,"
        "vũ trụ,hành tinh,thiên hà,khoa học,nghiên cứu,công nghệ,lịch sử,thời gian,"
        "không gian,cuộc sống,sự sống,câu chuyện,bí mật,gia đình,bạn bè,nhân vật,"
        "chiến tranh,vua chúa,ngôi nhà,thành phố,đáy biển,mặt nước,cá voi,cá mập,"
        "nghiền nát,sụp đổ,di chuyển,tốc độ,ki lô,lô mét,mét vuông,phần trăm,"
        "đi bộ,san hô,thợ lặn,cá con,đốm sáng,nín thở,xe buýt,bóng đá,tờ giấy,áp lực,"
        "lòng đất,mặt đất,hơn nửa,rút cạn,mở mắt,nhắm mắt,cá nhà,nhà táng,cá nhám,"
        "nhám voi,con tàu,xác tàu,chiều cao,phát sáng,săn mực,tắt đèn,khe nứt,vũng nước,"
        "núi everest,mỏng hơn,dày hơn,lớn hơn,nhỏ hơn,cao hơn,sâu hơn,dài hơn,ngắn hơn,"
        "nặng hơn,nhẹ hơn,nhanh hơn,chậm hơn,mạnh hơn,nhiều hơn,ít hơn"
    ).split(",")
}
# Spoken numbers are read as one thing: "tám mươi", "hai mươi mốt", "ba nghìn".
ONES = set("một mốt hai ba bốn tư năm lăm sáu bảy tám chín mười mấy vài".split())
TENS = set("mười mươi trăm nghìn ngàn triệu tỷ".split())
FADE = 0.12
LONGEST = 6  # Words in one caption.


def _bare(word: str) -> str:
    return word.strip(".,;:!?…\"'“”‘’()[]–—-").lower()


def _tie(before: str, after: str) -> float:
    """How much two neighbouring words want to stay together, on screen and on a line."""
    before, after = _bare(before), _bare(after)
    cost = 2.0 * (after in TRAILING) + 2.0 * (before in LEADING) + 3.0 * ((before, after) in PAIRS)
    if (before in ONES | TENS and after in TENS) or (before in TENS and after in ONES):
        cost += 3.0
    return cost


def _break_cost(words, i, j) -> float:
    """How bad it is to show words[i:j] as one caption. Lower is better."""
    count = j - i
    # Three to five words normally; a short clause stays whole on two lines.
    letters = sum(len(w["text"]) for w in words[i:j]) + count - 1
    cost = {1: 9.0, 2: 1.4, 3: 0.3, 4: 0.0, 5: 0.2, 6: 0.9}[count]
    cost += max(0, letters - 23) * 0.35
    if j < len(words):
        cost += _tie(words[j - 1]["text"], words[j]["text"])
        if re.search(r"\d", words[j - 1]["text"]):
            cost += 3.0  # keep a number with its unit
    if words[j - 1]["end"] - words[i]["start"] < 0.45:
        cost += 1.5
    return cost


def group(words: list[dict]) -> list[tuple[int, int]]:
    """Half-open word ranges, one per caption, broken at phrase boundaries."""
    phrases, start = [], 0
    for i, word in enumerate(words):
        last = i == len(words) - 1
        gap = 9 if last else words[i + 1]["start"] - word["end"]
        if last or gap > 0.45 or SENTENCE.search(word["text"]) or (
            CLAUSE.search(word["text"])
        ):
            phrases.append((start, i + 1, gap))
            start = i + 1
    # A phrase of one word joins its neighbour unless a real pause isolates it.
    merged: list[tuple[int, int, float]] = []
    for a, b, gap in phrases:
        if merged:
            p, q, before = merged[-1]
            hard = SENTENCE.search(words[q - 1]["text"]) and before > 0.15
            if before <= 0.45 and not hard and (q - p == 1 or b - a == 1) and b - p <= LONGEST:
                merged[-1] = (p, b, gap)
                continue
        merged.append((a, b, gap))
    out = []
    for a, b, _ in merged:
        part = words[a:b]
        best = [(0.0, 0)] + [(float("inf"), 0)] * len(part)
        for j in range(1, len(part) + 1):
            best[j] = min(
                (best[i][0] + _break_cost(part, i, j), i)
                for i in range(max(0, j - LONGEST), j)
            )
        cuts, j = [], len(part)
        while j:
            i = best[j][1]
            cuts.append((a + i, a + j))
            j = i
        out += reversed(cuts)
    return out


# Outlines in widths of the drawing, from its lower left corner upwards.
ICONS = {
    "ship": [
        [(0.03, 0.0), (0.965, 0.0), (1.0, 0.085), (0.90, 0.075), (0.10, 0.072), (0.0, 0.082)],
        [(0.17, 0.079), (0.80, 0.079), (0.80, 0.108), (0.17, 0.108)],
        [(0.24, 0.114), (0.74, 0.114), (0.74, 0.134), (0.24, 0.134)],
        *([(x, 0.139), (x + 0.045, 0.139), (x + 0.033, 0.245), (x - 0.012, 0.245)]
          for x in (0.29, 0.40, 0.51, 0.62)),
        [(0.115, 0.079), (0.123, 0.079), (0.113, 0.27), (0.108, 0.27)],
        [(0.868, 0.079), (0.876, 0.079), (0.866, 0.27), (0.861, 0.27)],
    ],
    "mountain": [
        [(0.0, 0.0), (0.16, 0.13), (0.24, 0.12), (0.33, 0.24), (0.37, 0.30), (0.46, 0.27),
         (0.55, 0.21), (0.66, 0.235), (0.78, 0.13), (0.86, 0.12), (1.0, 0.0)],
        [(0.385, 0.315), (0.445, 0.40), (0.468, 0.455), (0.492, 0.42), (0.512, 0.405), (0.60, 0.29),
         (0.655, 0.25), (0.60, 0.245), (0.555, 0.225), (0.505, 0.27), (0.46, 0.288), (0.42, 0.302)],
    ],
}


def _follow(hud: Hud, t: float) -> tuple[float, float]:
    """Where the anchor of a label is, t seconds into the shot."""
    if not hud.path:
        return hud.x, hud.y
    k = bisect_right([p[0] for p in hud.path], t)
    if k in (0, len(hud.path)):
        return hud.path[min(k, len(hud.path) - 1)][1:]
    (a, *p), (b, *q) = hud.path[k - 1 : k + 1]
    u = (t - a) / (b - a)
    return mix(p[0], q[0], u), mix(p[1], q[1], u)


class Overlay:
    def __init__(self, board: Storyboard, words: list[dict], accent: str = ACCENT):
        self.board = board
        self.w, self.h = board.width, board.height
        self.unit = min(self.w, self.h) / 1080
        self.accent = accent
        ratio = self.h / self.w
        self.caption_y = 0.69 if ratio > 1.2 else 0.80 if ratio > 0.8 else 0.85
        # Platform buttons cover the right 12 %; captions stay centred, so the
        # same margin applies on both sides.
        self.margin = 0.125 * self.w
        self.words = sorted(
            (w for w in words if w["text"].strip()), key=lambda w: w["start"]
        )
        self.ranges = board.frames()
        self.first = [a for a, _ in self.ranges]
        self.captions = self._captions()
        self.starts = [c["start"] for c in self.captions]
        self.carried = self._carried()

    # Captions

    def _captions(self) -> list[dict]:
        groups = group(self.words)
        out = []
        for k, (a, b) in enumerate(groups):
            words = self.words[a:b]
            following = (
                self.words[groups[k + 1][0]]["start"] if k + 1 < len(groups) else 1e9
            )
            # A caption leaves with the picture it was spoken over.
            k = bisect_right(self.first, round(words[-1]["start"] * self.board.fps)) - 1
            shot, cut = self.board.shots[max(k, 0)], self.ranges[max(k, 0)][1] / self.board.fps
            out.append(
                {
                    "start": words[0]["start"],
                    "end": max(words[-1]["end"], min(following, words[-1]["end"] + 0.4, cut)),
                    "words": words,
                    **self._layout([w["text"].strip() for w in words], shot.caption_y),
                }
            )
        return out

    def _layout(self, parts: list[str], y: float | None = None) -> dict:
        room = self.w - 2 * self.margin
        size = 86 * self.unit
        whole = sum(width(p, size) for p in parts) + width(" ", size) * 1.25 * (len(parts) - 1)
        if room < whole <= 1.13 * room:  # a little smaller reads better than two lines
            size *= 0.995 * room / whole
        while True:
            space = width(" ", size) * 1.25
            sizes = [width(p, size) for p in parts]

            def span(a, b):
                return sum(sizes[a:b]) + space * (b - a - 1)

            if span(0, len(parts)) <= room:
                cuts = [(0, len(parts))]
            else:
                cut = min(
                    range(1, len(parts)) or [0],
                    key=lambda c: (wide := max(span(0, c), span(c, len(parts))) / room)
                    + 9 * (wide > 1) + 0.2 * _tie(parts[c - 1], parts[c])
                    + 0.3 * (len(parts) > 3 and c in (1, len(parts) - 1)) if c else 0,
                )
                cuts = [(0, cut), (cut, len(parts))] if cut else [(0, len(parts))]
            if all(span(a, b) <= room for a, b in cuts) or size < 40 * self.unit:
                break
            size *= 0.94
        leading = size * 1.24
        top = (y or self.caption_y) * self.h - leading * (len(cuts) - 1) / 2 + size * 0.36
        spots = []
        for row, (a, b) in enumerate(cuts):
            x = (self.w - span(a, b)) / 2
            for i in range(a, b):
                spots.append((parts[i], x, top + row * leading, sizes[i]))
                x += sizes[i] + space
        return {"size": size, "spots": spots}

    def _caption(self, canvas, t):
        i = bisect_right(self.starts, t + 1e-6) - 1
        if i < 0 or t >= self.captions[i]["end"]:
            return False
        c = self.captions[i]
        size = c["size"]
        age = t - c["start"]
        leave = smooth(c["end"] - t, 0, 0.08) if c["end"] - c["words"][-1]["end"] > 0.1 else 1
        alpha = mix(0.35, 1, smooth(age, 0, FADE)) * leave
        canvas.saveLayerAlpha(None, round(255 * alpha))
        rise = (1 - out_cubic(age / 0.18)) * 14 * self.unit
        current = max(
            (k for k, w in enumerate(c["words"]) if w["start"] <= t + 1e-6), default=0
        )
        f = font(size)
        placed = []
        for k, (word, x, y, w) in enumerate(c["spots"]):
            grow = 1.0
            hot = 0.0
            if k == current:
                hot = smooth(t - c["words"][k]["start"], -0.02, 0.07)
                grow = 1 + 0.055 * hot
            placed.append((word, x, y + rise, w, grow, hot))

        def each(paint_for):
            for word, x, y, w, grow, hot in placed:
                canvas.save()
                canvas.translate(x + w / 2, y - size * 0.34)
                canvas.scale(grow, grow)
                canvas.drawString(word, -w / 2, size * 0.34, f, paint_for(hot))
                canvas.restore()

        # A wide soft halo carries bright footage, a tight rim carries busy one.
        halo = line(SHADE, size * 0.26, 0.42, size * 0.13)
        rim = line(SHADE, size * 0.13, 0.92)
        each(lambda hot: halo)
        each(lambda hot: rim)
        base = tuple(int(self.accent[k:k + 2], 16) for k in (1, 3, 5))
        each(lambda hot: fill(tuple(mix(255, b, hot) for b in base)))
        canvas.restore()
        return True

    # Readouts

    def _carried(self) -> dict:
        """{(shot, readout): value it takes over} for a counter that runs on through a cut."""
        out = {}
        for i in range(1, len(self.board.shots)):
            before, shot = self.board.shots[i - 1 : i + 1]
            a, b = self.ranges[i - 1]
            length = (b - a) / self.board.fps
            for k, hud in enumerate(shot.hud):
                if hud.kind != "counter" or hud.start > 0.05:
                    continue
                for old in before.hud:
                    same = (old.kind, old.text, old.unit, old.x, old.y) == (
                        hud.kind, hud.text, hud.unit, hud.x, hud.y,
                    )
                    lasts = old.end is None or old.end >= length - 0.05
                    if same and lasts and old.values and hud.values:
                        out[i, k] = self.value(old, length)
        return out

    def _hud(self, canvas, frame):
        i = bisect_right(self.first, frame) - 1
        a, b = self.ranges[i]
        if frame >= b:
            return False
        t = (frame - a) / self.board.fps
        length = (b - a) / self.board.fps
        drawn = False
        for k, hud in enumerate(self.board.shots[i].hud):
            end = min(length, hud.end if hud.end is not None else length)
            if not hud.start - 1e-6 <= t < end:
                continue
            age = t - hud.start
            # Fade out only when it leaves before the cut.
            leave = smooth(end - t, 0, 0.18) if end < length - 0.05 else 1.0
            more = (self.carried.get((i, k)),) if hud.kind == "counter" else ()
            if getattr(self, f"_{hud.kind}")(canvas, hud, t, age, leave, *more) is not False:
                drawn = True
        return drawn

    def _shadowed(self, canvas, content, x, y, size, color, alpha, weight="Bold", align=0.0):
        if alpha <= 0:
            return
        if alpha < 1:
            canvas.saveLayerAlpha(None, round(255 * alpha))
        rim = 0.05 * size + 2.5 * self.unit
        for paint in (
            line(SHADE, rim * 2.6, 0.45, rim * 1.7), line(SHADE, rim, 0.85), fill(color)
        ):
            text(canvas, content, x, y, size, paint, weight, align)
        if alpha < 1:
            canvas.restore()

    @staticmethod
    def value(hud: Hud, t: float) -> float:
        """Linear between keyframes, held outside them."""
        keys = sorted(hud.values)
        if t <= keys[0][0]:
            return keys[0][1]
        for (t0, v0), (t1, v1) in zip(keys, keys[1:]):
            if t < t1:
                return mix(v0, v1, (t - t0) / (t1 - t0))
        return keys[-1][1]

    def _counter(self, canvas, hud, t, age, leave, carried=None):
        """`carried`: the value the same counter had before the cut. It rolls on from there."""
        if not hud.values:
            return False
        u = self.unit
        size = 112 * u
        decimals = max(
            (len(f"{v:.2f}".rstrip("0").split(".")[1]) for _, v in hud.values), default=0
        )
        cell = max(width(d, size) for d in "0123456789")
        punctuation = width(".", size) * 1.05

        def cells(s):
            return [cell if ch.isdigit() else punctuation for ch in s]

        def spell(at):
            value = self.value(hud, at)
            if carried is not None:
                value = mix(carried, value, smooth(at, 0, 0.5))
            return number(value, decimals, self.board.language)

        shown = spell(t)
        unit_size = size * 0.46
        tail = width(hud.unit, unit_size, "Medium") + size * 0.14 if hud.unit else 0
        # Averaging the width over time glides the block when a digit appears.
        total = sum(sum(cells(spell(t + k * 0.04))) for k in range(-5, 6)) / 11 + tail
        total_now = sum(cells(shown)) + tail
        left = clamp(hud.x * self.w - total / 2, 0.055 * self.w, 0.88 * self.w - total)
        if carried is not None:
            age = 1.0
        alpha = smooth(age, 0, 0.2) * leave
        y = clamp(hud.y * self.h, 0.075 * self.h, 0.78 * self.h) + size * 0.36
        y += (1 - out_cubic(age / 0.3)) * 18 * u
        x = left + total - total_now
        for ch, w in zip(shown, cells(shown)):
            self._shadowed(canvas, ch, x + w / 2, y, size, WHITE, alpha, "Bold", 0.5)
            x += w
        if hud.unit:
            self._shadowed(canvas, hud.unit, x + size * 0.14, y, unit_size, self.accent, alpha, "Medium")
        if hud.text:
            self._shadowed(
                canvas, hud.text, left + total / 2, y - size * 0.98, 36 * u, WHITE,
                0.92 * alpha, "Medium", 0.5,
            )
        return True

    def _label(self, canvas, hud, t, age, leave):
        if not hud.text:
            return False
        u = self.unit
        size = 40 * u
        x, y = _follow(hud, t)
        px, py = x * self.w, y * self.h
        # It keeps to one side even if the point it follows crosses the middle.
        right = _follow(hud, hud.start)[0] < 0.5
        side = 1 if right else -1
        low, high = 0.055 * self.w, 0.88 * self.w
        rows = wrap(hud.text, size, 0.42 * self.w)
        block = max(width(r, size) for r in rows)
        up = -1 if py > 0.2 * self.h else 1
        elbow_x, elbow_y = px + side * 62 * u, py + up * 84 * u
        far = elbow_x + side * (block + 8 * u)
        shift = clamp(far, low, high) - far
        elbow_x += shift
        far += shift
        ink_in = out_cubic(age / 0.34)
        path = [(px, py), (elbow_x, elbow_y), (far, elbow_y)]
        lengths = [
            ((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2) ** 0.5 for a, b in zip(path, path[1:])
        ]
        left_over = ink_in * sum(lengths)
        points = [path[0]]
        for a, b, d in zip(path, path[1:], lengths):
            part = clamp(left_over / d) if d else 1
            points.append((mix(a[0], b[0], part), mix(a[1], b[1], part)))
            left_over -= d
            if left_over <= 0:
                break
        leader = polygon(points, False)
        canvas.drawPath(leader, line(SHADE, 8 * u, 0.4 * leave, 3 * u))
        canvas.drawPath(leader, line(WHITE, 3 * u, 0.95 * leave))
        dot = out_back(age / 0.22) * 8 * u
        canvas.drawCircle(px, py, dot + 4 * u, fill(SHADE, 0.45 * leave, 2 * u))
        canvas.drawCircle(px, py, dot, fill(self.accent, leave))
        alpha = smooth(age, 0.14, 0.4) * leave
        slide = (1 - out_cubic((age - 0.14) / 0.35)) * 16 * u * side
        x = min(elbow_x, far) + (4 * u if right else 0)
        first = elbow_y - 20 * u - (len(rows) - 1) * size * 1.25
        for k, row in enumerate(rows):
            self._shadowed(
                canvas, row, x - slide, first + k * size * 1.25, size, WHITE, alpha
            )
        return True

    def _milestone(self, canvas, hud, t, age, leave):
        """A line across the picture that rises from ``y`` to the top as it is passed."""
        if not hud.text:
            return False
        u = self.unit
        stay = (hud.end if hud.end is not None else hud.start + 1.4) - hud.start
        share = clamp(age / stay)
        # Slow through the middle, where it is read.
        path = 0.5 * share + 0.5 * (0.5 + 4 * (share - 0.5) ** 3)
        y = mix(hud.y, 0.30 if hud.icon else 0.17, path) * self.h
        alpha = smooth(age, 0, 0.12) * smooth(stay - age, 0, 0.22) * leave
        low, high = 0.055 * self.w, (0.50 if hud.icon else 0.945) * self.w
        reach = low + (high - low) * out_cubic(age / 0.30)
        canvas.drawLine(low, y, reach, y, line(SHADE, 9 * u, 0.45 * alpha, 3 * u))
        canvas.drawLine(low, y, reach, y, line(self.accent, 4 * u, alpha))
        if not hud.icon:
            size = 56 * u
            while width(hud.text, size) > high - low:
                size *= 0.94
            self._shadowed(canvas, hud.text, low, y - 22 * u, size, WHITE, alpha)
            return True
        size = 46 * u
        for k, row in enumerate(wrap(hud.text, size, high - low)):
            self._shadowed(canvas, row, low, y + (58 + 58 * k) * u, size, WHITE, alpha)
        k = (high - low) * 0.92
        shape = skia.Path()
        for part in ICONS[hud.icon]:
            shape.addPoly([skia.Point(low + px * k, y - 6 * u - py * k) for px, py in part], True)
        canvas.drawPath(shape, line(SHADE, 10 * u, 0.5 * alpha, 5 * u))
        canvas.drawPath(shape, fill(WHITE, 0.92 * alpha))
        return True

    def _title(self, canvas, hud, t, age, leave):
        if not hud.text:
            return False
        u = self.unit
        size = 78 * u
        room = 0.76 * self.w
        while len(rows := wrap(hud.text, size, room)) > 3 and size > 44 * u:
            size *= 0.92
        while max(width(r, size) for r in rows) > room:
            size *= 0.95
        leading = size * 1.26
        half = max(width(r, size) for r in rows) / 2
        x = clamp(hud.x * self.w, 0.055 * self.w + half, 0.88 * self.w - half)
        y = clamp(hud.y * self.h, 0.07 * self.h + leading * len(rows) / 2, 0.8 * self.h)
        y += size * 0.36 - leading * (len(rows) - 1) / 2
        for k, row in enumerate(rows):
            enter = age - 0.07 * k
            self._shadowed(
                canvas, row, x, y + k * leading + (1 - out_cubic(enter / 0.4)) * 26 * u,
                size, WHITE, smooth(enter, 0, 0.22) * leave, "Bold", 0.5,
            )
        rule = out_cubic((age - 0.15) / 0.4) * 56 * u
        if rule > 0.5:
            under = y + leading * (len(rows) - 1) + size * 0.62
            canvas.drawLine(x - rule, under, x + rule, under, line(SHADE, 12 * u, 0.35 * leave, 4 * u))
            canvas.drawLine(x - rule, under, x + rule, under, line(self.accent, 6 * u, leave))
        return True

    def draw(self, frame: int):
        """Premultiplied ``H x W x 4`` uint8, or None when nothing is shown."""
        t = frame / self.board.fps
        i = bisect_right(self.starts, t + 1e-6) - 1
        speaking = i >= 0 and t < self.captions[i]["end"]
        k = bisect_right(self.first, frame) - 1
        if not speaking and not (k >= 0 and self.board.shots[k].hud):
            return None
        pixels, target = surface(self.w, self.h)
        with target as canvas:
            canvas.clear(skia.ColorTRANSPARENT)
            drawn = self._hud(canvas, frame) if k >= 0 else False
            drawn = self._caption(canvas, t) or drawn
        target.flushAndSubmit()
        return pixels if drawn else None
