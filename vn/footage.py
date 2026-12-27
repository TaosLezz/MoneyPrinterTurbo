"""Select local footage by setting before scoring individual actions."""

import csv
import re

from .paths import HISTORY

MARINE = (
    "biển sâu",
    "đáy biển",
    "dưới biển",
    "đại dương",
    "san hô",
    "tàu lặn",
    "robot lặn",
    "sứa biển",
    "sứa lược",
    "cá biển",
    "đáy đại dương",
)
GROUPS = {
    "Q": ("sứa", "xúc tu"),
    "S": ("rạn", "san hô", "nhánh", "polyp"),
    "T": ("cá", "vây"),
    "W": ("robot", "rô bốt", "tàu lặn", "máy lặn", "đèn pha"),
    "Z": ("sứa lược",),
    "R": ("bạch tuộc",),
    "U": ("thủy nhiệt", "thuỷ nhiệt"),
    "Y": ("giáp xác", "cua", "tôm"),
    "V": ("xác tàu", "tàu đắm"),
    "X": ("khảo cổ", "hiện vật"),
}


def words(value):
    return " " + " ".join(re.findall(r"[^\W_]+", value.casefold())) + " "


def contains(text, phrases):
    return any(f" {p} " in words(text) for p in phrases)


def marine(topic):
    return contains(topic, MARINE)


def marine_rows(topic, base=HISTORY):
    index = base / "NZ-Catalog.csv"
    if not marine(topic) or not index.is_file():
        return []
    folders = {p.name[0]: p / "MP4" for p in base.glob("?-*") if p.is_dir()}
    rows = []
    with index.open(encoding="utf-8-sig") as stream:
        for row in csv.DictReader(stream):
            name = row["Clip"]
            group = name[:1]
            if (
                group not in folders
                or group not in GROUPS
                or name[:3] in {"W01", "W02"}
            ):
                continue
            path = (folders[group] / name).resolve()
            if not path.is_relative_to(base.resolve()) or not path.is_file():
                continue
            credit = row["Ghi công"]
            if not credit.startswith("NOAA Ocean Exploration"):
                continue
            rows.append((path, "Đại dương • " + row["Nội dung"], credit))
    # A shared setting is insufficient: a shipwreck is not a diving robot.
    focused = [row for row in rows if contains(topic, GROUPS[row[0].name[0]])]
    return focused or rows


def bonuses(query, rows):
    # Give an explicit subject more weight than a generic verb or a light effect.
    result = []
    for path, text, _ in rows:
        group = path.name[0]
        score = 0.32 if contains(query, GROUPS[group]) else 0
        if contains(
            query, ("vệt sáng", "vùng sáng", "chùm sáng", "chiếu sáng")
        ) and contains(text, ("đèn", "chiếu")):
            score += 0.17
        for phrase in (
            "đèn",
            "ánh đèn",
            "đèn pha",
            "robot",
            "san hô",
            "cá",
            "sứa",
            "sứa lược",
            "vách đá",
            "màu hồng",
            "cam",
            "nhánh",
            "xúc tu",
            "cận cảnh",
            "cá cần câu",
            "ngụy trang",
            "tàu lặn",
            "rạn",
        ):
            if contains(query, [phrase]) and contains(text, [phrase]):
                score += 0.13
        result.append(score)
    return result


def light_context(topic, rows):
    """A moving light is ambiguous. Narrate a possible explanation supported by the reel."""
    if not contains(topic, ("vệt sáng", "đốm sáng", "vùng sáng", "chùm sáng")):
        return None
    if contains(topic, ("phát quang", "tự phát sáng", "tắt đèn", "không có đèn")):
        return None
    if not (
        contains(topic, GROUPS["W"])
        and contains(topic, ("sáng", "đèn"))
        and contains(topic, GROUPS["S"])
    ):
        return None
    if not any("Đèn tàu lặn" in text for _, text, _ in rows):
        return None
    return dict(
        keyword="đèn pha",
        term="headlamp",
        source="A moving beam from a submersible can light up successive patches of coral.",
        cause="Đèn pha trên tàu lặn chiếu sáng từng vùng khi tàu đổi hướng.",
        effect="Khi robot xoay, chùm sáng cũng đổi hướng.",
    )


def light_sequence(topic, count, rows):
    """Plan the available subjects in narrative order, without prescribing dialogue."""
    if count < 4 or not light_context(topic, rows):
        return []
    middle = ["san hô", "robot"]
    if contains(topic, GROUPS["T"]) and any(r[0].name.startswith("T") for r in rows):
        middle.insert(0, "cá")
    return (
        ["robot"]
        + [middle[i % len(middle)] for i in range(count - 3)]
        + ["đèn pha", "san hô"]
    )


def constrain_conclusion(lines, basis):
    """Reject claims of intent or destinations inferred solely from motion."""
    if not basis or basis.get("term") != "headlamp":
        return
    ending = " ".join(lines[-2:])
    if contains(ending, ("an toàn", "ảo giác", "dẫn đường", "đích đến", "đường về")):
        raise ValueError(
            "Kết bằng vùng sáng dịch theo hướng đèn, không suy diễn đường đi hay ảo giác"
        )
    if not contains(
        ending, ("đổi", "xoay", "góc", "quay", "hướng", "dịch", "di chuyển")
    ):
        raise ValueError("Cần nói rõ quan hệ giữa đổi hướng và vị trí vùng sáng")


def cover_subjects(scores, rows, story):
    """Reserve distinct scenes for title subjects, minimizing lost relevance."""
    import numpy as np
    from scipy.optimize import linear_sum_assignment

    groups, benefits = [], []
    lines = [s["narration"] for s in story["scenes"]]
    for group, terms in GROUPS.items():
        columns = [
            i for i, (path, _, _) in enumerate(rows) if path.name.startswith(group)
        ]
        if not columns or not contains(story["title"], terms):
            continue
        mentions = np.array([contains(line, terms) for line in lines])
        if not mentions.any():
            continue
        groups.append(columns)
        relative = scores[:, columns].max(axis=1) - scores.max(axis=1)
        benefits.append(np.where(mentions, relative, -1000))
    if not benefits:
        return
    for group, scene in zip(*linear_sum_assignment(-np.asarray(benefits))):
        if benefits[group][scene] > -1000:
            # Keep the original scores for diagnostics. Each reserved group
            # has disjoint clips, so all anchors fit in a single assignment.
            scores[scene, groups[group]] += 10.0 * len(lines)


def ground_observations(lines, basis, rows):
    """Remove unsupported details from a moving-light story before voice synthesis."""
    from . import review, logic

    if not basis or basis.get("term") != "headlamp" or not rows:
        return lines, []
    result, edits = [], []
    caption_text = " ".join(r[1] for r in rows)
    seen_coral = False
    sentence_id = 0
    for i, line in enumerate(lines):
        parts = review.sentences(line)
        for j, old in enumerate(parts):
            sentence_id += 1
            # Prefer unambiguous spoken forms in generated narration only.
            new = re.sub(r"^Sao ", "Vì sao ", old) if old.endswith("?") else old
            new = re.sub(
                r"\b[Qq]uầng sáng\b",
                lambda m: "Vùng sáng" if m[0][0].isupper() else "vùng sáng",
                new,
            )
            if contains(new, ["cá"]):
                new = new.replace("chập chờn", "lướt qua")
            if contains(new, ["san hô"]):
                # Remove invented colours, retaining a grammatical predicate.
                color = re.search(
                    r"\bmàu (?:xanh lục|xanh lam|đỏ|tím|hồng|vàng|xanh|trắng)\b",
                    new,
                    re.I,
                )
                if color and not contains(caption_text, [color[0].lower()]):
                    new = new.replace(
                        color[0],
                        (
                            "hiện dần trong bóng tối"
                            if new[: color.start()].strip().casefold()
                            in {"rạn san hô", "san hô", "nhánh san hô"}
                            else "dưới ánh đèn"
                        ),
                    )
                if seen_coral and not color:
                    new = re.sub(
                        r"(?i)\b(từng nhánh|nhánh|rạn) san hô\b",
                        lambda m: m[1]
                        + (" ấy" if m[1].lower() != "từng nhánh" else ""),
                        new,
                    )
                else:
                    new = re.sub(
                        r"(?i)\brạn san hô\b",
                        lambda m: "Cụm san hô" if m[0][0].isupper() else "cụm san hô",
                        new,
                    )
                seen_coral = True
            if (
                0 < i < len(lines) - 2
                and new.endswith("?")
                and contains(line, GROUPS["W"])
            ):
                new = "Vùng sáng cũng đổi hướng theo."
            if (
                i == len(lines) - 2
                and contains(new, ["đèn pha"])
                and not contains(line, ["gắn", "trên thân", "của robot"])
            ):
                new = "Đèn pha gắn ngay trên thân robot."
            if i == len(lines) - 1 and j == len(parts) - 1:
                if not contains(
                    new, ("góc chiếu", "xoay", "đổi hướng", "hướng mới")
                ) or contains(new, ("chân trời", "ảo giác", "dẫn đường")):
                    new = basis["effect"]
            if new != old:
                edits.append(
                    dict(
                        id=sentence_id,
                        reason="Bám sát hình và nguyên nhân",
                        before=old,
                        after=new,
                    )
                )
                parts[j] = new
        result.append(" ".join(parts))
    logic.validate(result)
    return result, edits
