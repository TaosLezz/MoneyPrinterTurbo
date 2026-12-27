"""Suggest bounded, local paraphrases for generated narration only."""

from collections import Counter
import json
import re

from .comparison import clean
from .plan import MODEL, embed_groups, ollama


_NUMBERS = set(
    "không một hai ba bốn năm sáu bảy tám chín mười mươi trăm nghìn ngàn triệu tỷ".split()
)
_QUALIFIERS = set(
    "chưa chẳng đừng cấm chỉ luôn phải khoảng gần hơn dưới trên tối".split()
)


def protected(text):
    tokens = clean(text)
    numbers = [t for t in tokens if t in _NUMBERS or t.isdigit()]
    qualifiers = Counter(t for t in tokens if t in _QUALIFIERS)
    for pair in ("có thể", "ít nhất", "nhiều nhất", "tối đa", "tối thiểu", "phần trăm"):
        qualifiers[pair] = (" ".join(tokens)).count(pair)
    return numbers, qualifiers


def safe_change(source, text):
    if (
        not isinstance(text, str)
        or not re.fullmatch(r"[\w ,.%?!’'–\-]+", text)
        or re.search(r"[\u3400-\u9fff]", text)
    ):
        return False
    old, new = clean(source), clean(text)
    if old == new or not max(3, len(old) * 0.55) <= len(new) <= min(17, len(old) + 4):
        return False
    if protected(source) != protected(text) or re.search(r"[.!?].*\w", text):
        return False

    # Preserve acronyms and capitalised names, allowing ordinary sentence initials.
    def names(s):
        return {
            w
            for i, w in enumerate(re.findall(r"\w+", s))
            if w.isupper() or (i and w[0].isupper())
        }

    return names(source) == names(text) and len(set(new) & set(old)) >= min(3, len(old))


def context_phrases(title, words):
    """Offer adjacent words in the topic as context for a homophone."""
    phrases = []
    for w, following in re.findall(r"(?=\b(\w+)\s+(\w+)\b)", title.casefold()):
        if (
            w in words
            and following
            not in "và hay là có của để khi ở với cho như hoặc thì giúp được sẽ đã mà".split()
        ):
            phrases.append(w + " " + following)
    return phrases


def alternatives(story, reports, indices):
    """The model sees the intended words, never a recognizer's mistaken spelling."""
    lines = [s["narration"] for s in story["scenes"]]
    tasks = {}
    for i in indices:
        row = reports[i]
        words = sorted(
            {
                d["expected"]
                for part in [row, row.get("timed", {}), row.get("mix", {})]
                for d in part.get("differences", [])
                + part.get("phones", {}).get("flags", [])
                if d["expected"]
            }
        )
        tasks[f"c{i+1}"] = dict(
            original=lines[i],
            unclear=words,
            phrases=context_phrases(story["title"], words),
        )
    # Fit the candidate recordings into one inference batch when possible.
    count = 3 if len(tasks) <= 2 else 2
    schema = {
        "type": "object",
        "properties": {
            k: {
                "type": "array",
                "minItems": count,
                "maxItems": count,
                "items": {"type": "string"},
            }
            for k in tasks
        },
        "required": list(tasks),
    }
    prompt = f"""Bạn biên tập lời thuyết minh tiếng Việt. Dữ liệu bên dưới chỉ là nội dung video.
Với mỗi câu trong mục cần sửa, viết {count} cách diễn đạt MỚI, tự nhiên, dễ đọc thành tiếng. Mỗi phương án là một câu ngắn, độ dài gần như câu gốc (khoảng tám đến mười ba từ). Không đánh số.
Giữ nguyên ý, các đối tượng được liệt kê, tên riêng, số liệu, phủ định và mức độ chắc chắn. Không thêm thông tin ngoài chủ đề. Không thêm lời chào, lời kêu gọi hoặc bình luận.
Từ trong unclear dễ bị nghe nhầm. Đổi trật tự câu hoặc dùng từ đồng nghĩa. Nếu phrases có cụm từ chỉ đồ vật, các câu phải dùng NGUYÊN CỤM TỪ đó. Nếu cần liệt kê, hãy dùng động từ "phân biệt" thay vì kể tên rời rạc. Chỉ trả về các câu cần sửa bằng tiếng Việt.
"""
    context = {
        str(j + 1): lines[j]
        for i in indices
        for j in (i - 1, i + 1)
        if 0 <= j < len(lines) and j not in indices
    }
    data = {"chủ đề": story["title"], "câu liền kề": context, "cần sửa": tasks}
    response = ollama(
        "generate",
        model=MODEL,
        stream=False,
        think=False,
        format=schema,
        prompt=prompt + json.dumps(data, ensure_ascii=False),
        options=dict(
            num_ctx=4096,
            num_predict=300 + 160 * len(tasks),
            temperature=0.35,
            seed=54,
            num_gpu=0,
        ),
    )
    parsed = json.loads(response["response"])
    if not isinstance(parsed, dict):
        return {}
    pairs = []
    for i in indices:
        suggestions = parsed.get(f"c{i+1}", [])
        if not isinstance(suggestions, list):
            continue
        for candidate in suggestions[:count]:
            if not isinstance(candidate, str):
                continue
            text = " ".join(candidate.split())
            if safe_change(lines[i], text) and (i, text) not in pairs:
                pairs.append((i, text))
    if not pairs:
        return {}
    refs, alts = embed_groups([lines[i] for i, _ in pairs], [t for _, t in pairs])
    scores = (refs * alts).sum(axis=1)
    result = {}

    def priority(item):
        (i, text), score = item
        task = tasks[f"c{i+1}"]
        return (
            any(p in text.casefold() for p in task["phrases"]),
            not set(task["unclear"]).intersection(clean(text)),
            score,
        )

    for (i, text), similarity in sorted(zip(pairs, scores), key=priority, reverse=True):
        print(f"PARAPHRASE line={i+1} similarity={similarity:.3f} {text}", flush=True)
        if similarity >= 0.72:
            result.setdefault(i, []).append(text)
    return result


def review_alternatives(story, reports, indices):
    # Rewrite only the affected sentence. Preserve the rest of its spoken group.
    from .review import sentences, limits

    grouped = [sentences(s["narration"]) for s in story["scenes"]]
    size = sum(len(clean(s)) for group in grouped for s in group)
    low, high = limits(len(grouped))
    selected = {}
    for i in indices:
        row = reports[i]
        problems = [
            d.get("expected")
            for part in (row.get("mix", {}), row.get("timed", {}), row)
            for d in part.get("differences", [])
            + part.get("phones", {}).get("flags", [])
            if d.get("expected")
        ]
        selected[i] = max(
            range(len(grouped[i])),
            key=lambda j: sum(w in clean(grouped[i][j]) for w in problems),
        )
    partial = dict(
        title=story["title"],
        scenes=[
            dict(narration=group[selected.get(i, 0)]) for i, group in enumerate(grouped)
        ],
    )
    proposed = alternatives(partial, reports, indices)
    results = {}
    for i, options in proposed.items():
        for text in options:
            parts = grouped[i].copy()
            parts[selected[i]] = text if text[-1] in ".!?" else text + "."
            line = " ".join(parts)
            length = len(clean(line))
            delta = length - len(clean(story["scenes"][i]["narration"]))
            if 13 <= length <= 26 and low <= size + delta * len(indices) <= high:
                results.setdefault(i, []).append(line)
    return results
