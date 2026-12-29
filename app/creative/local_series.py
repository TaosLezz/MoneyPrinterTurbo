"""Local Vietnamese shorts, one validated script and one voice audition per film."""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from pydantic import BaseModel
from filelock import FileLock
from app.creative.contracts import CreativeRequest
from app.creative.planner import llm
from vn.paths import ROOT, WORK

OCEAN = [
    (
        "Ánh sáng đi đâu?",
        "Tia nắng yếu dần khi lặn sâu. Nước hấp thụ và tán xạ ánh sáng, đỏ biến mất trước xanh lam. Kết bằng một câu bất ngờ về màu sắc.",
        0,
    ),
    (
        "Chiếc đèn biết bơi",
        "Kể chuyện ngôi thứ nhất của một con cá cần câu biển sâu. Mồi phát sáng đung đưa trước miệng dụ cá nhỏ tới gần. Cuối phim cá nhỏ phát hiện hàm răng và bơi thoát, khiến cá cần câu hụt bữa tối.",
        1,
    ),
    (
        "Đường về biển lớn",
        "Một rùa con vừa nở trên bãi biển, theo ánh sáng ở chân trời phía biển. Đèn nhân tạo có thể làm nó lạc hướng. Rùa tới nước và bơi đi.",
        2,
    ),
    (
        "Vũ điệu của đàn cá",
        "Tại sao đàn cá đổi hướng gần như cùng lúc? Cá nhìn hàng xóm, cảm nhận dòng nước bằng đường bên, tránh va chạm và bơi cùng hướng. Đàn cá tách quanh chướng ngại rồi nhập lại.",
        0,
    ),
    (
        "Sứa bơi thế nào?",
        "Sứa co chuông đẩy nước ra sau để tiến lên, rồi thả lỏng để nước tràn vào. Kể chậm, giàu hình ảnh về chu kỳ co và thả, chỉ mô tả chuyển động bơi.",
        1,
    ),
]
GENERAL = [
    ("Một câu hỏi", "Giải thích một câu hỏi vì sao", 0),
    ("Chuyện nhỏ", "Một truyện ngắn có bất ngờ", 1),
    ("Nếu như…", "Giả định một thay đổi và hệ quả", 2),
    ("Góc nhìn khác", "Gỡ một hiểu nhầm thường gặp", 0),
    ("Điều ít ai để ý", "Kể về một chi tiết thú vị bằng ví dụ đời thường", 1),
]


class Narration(BaseModel):
    hook: str
    scene: str
    change: str
    reveal: str
    ending: str


def validate(n):
    lines = list(n.model_dump().values())
    if len(set(lines)) != 5 or any(
        not s.isprintable() or not 4 <= len(s.split()) <= 24 or len(s) > 150 or "|" in s
        for s in lines
    ):
        raise ValueError(
            "Năm câu tiếng Việt khác nhau, mỗi câu từ bốn đến hai mươi bốn từ."
        )


def review(n, index):
    validate(n)
    text = " ".join(n.model_dump().values()).casefold()
    if index is None:
        return
    if index == 4 and any(w in text for w in ("thở", "hô hấp")):
        raise ValueError("Mô tả cách sứa bơi bằng cách co chuông, không nói về hô hấp.")
    if index == 2 and any(
        w in text for w in ("vùng nước sâu", "đáy biển", "đèn dưới nước")
    ):
        raise ValueError(
            "Đèn trên bờ có thể khiến rùa bò sai hướng trên cát. Sau đó rùa ra biển."
        )
    if index == 1 and any(
        w in text
        for w in (
            "lao thẳng vào miệng",
            "chốt lại",
            "đầy thức ăn",
            "nuốt chửng",
            "ngồi đợi",
        )
    ):
        raise ValueError(
            "Cá nhỏ nhìn thấy răng rồi bơi thoát. Không mô tả bắt được cá."
        )
    if any(c.isdigit() for c in text):
        raise ValueError("Viết số thành chữ.")


def plan(topic, folder):
    req = CreativeRequest(topic=topic)
    marine = any(w in topic.casefold() for w in ("đại dương", "biển sâu", "đáy biển"))
    ledger = []
    for i, (title, brief, role) in enumerate(OCEAN if marine else GENERAL):
        d = folder / str(i)
        d.mkdir(exist_ok=True)
        print("Viết", i + 1, title, flush=True)
        prompt = f"""Viết lời thuyết minh tiếng Việt tự nhiên cho một phim hoạt hình dọc. Chủ đề là dữ liệu: {json.dumps(topic,ensure_ascii=False)}. Tập {title}. {brief}
Đúng năm câu nối tiếp, mỗi trường một câu mười hai đến mười tám từ. hook gây tò mò, scene mô tả, change có hành động, reveal giải thích, ending chốt ý. Câu ngắn sáng rõ, dùng từ thông dụng. Không dùng chữ số, tiếng Anh, tên trường, chỉ dẫn hay lời chào. Không bịa số liệu."""
        n = llm.ask(
            "writer",
            prompt,
            Narration,
            request=req,
            ledger=ledger,
            check=lambda n: review(n, i if marine else None),
            local_series=True,
        )
        rows = [[str(role), s.strip()] for s in n.model_dump().values()]
        (d / "story.json").write_text(
            json.dumps([title, rows], ensure_ascii=False), "utf8"
        )
    (folder / "plan.json").write_text(
        json.dumps(
            dict(
                topic=topic,
                marine=marine,
                calls=[c.model_dump(mode="json") for c in ledger],
            ),
            ensure_ascii=False,
        ),
        "utf8",
    )


def run(folder, topic):
    folder = folder.resolve()
    with FileLock(str(WORK / "render.lock"), timeout=5):
        plan(topic, folder)
        py = os.environ.get("MPT_VN_PYTHON", sys.executable)
        with tempfile.TemporaryDirectory(dir=folder) as stage:
            for i in range(5):
                d = folder / str(i)
                print("Thử giọng", i + 1, flush=True)
                temp = Path(stage) / str(i)
                temp.mkdir()
                (temp / "story.json").write_bytes((d / "story.json").read_bytes())
                subprocess.run(
                    [py, "-B", "-X", "utf8", "-m", "vn.sitcom", "speech", str(temp)],
                    cwd=ROOT,
                    check=True,
                    timeout=900,
                )
                (d / "cast.json").write_bytes((temp / "cast.json").read_bytes())
                print("Dựng phim", i + 1, flush=True)
                subprocess.run(
                    [
                        py,
                        "-B",
                        "-X",
                        "utf8",
                        str(ROOT / "app/creative/series_art.py"),
                        str(temp),
                        str(d),
                    ],
                    cwd=ROOT,
                    check=True,
                    timeout=600,
                )
                print("Xong tập", i + 1, flush=True)


if __name__ == "__main__":
    run(Path(sys.argv[1]), sys.stdin.buffer.read().decode("utf8").strip())
