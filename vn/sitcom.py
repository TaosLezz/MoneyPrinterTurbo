"""Local three-voice sitcom. Run in the configured Vietnamese speech interpreter."""

import json, sys, subprocess, tempfile, uuid, re
from pathlib import Path
from http.client import HTTPConnection
from vn.paths import HOME, WORK, ROOT
from filelock import FileLock, Timeout

CAST = ("Binh", "Ly", "Vinh")
ROLES = (0, 1, 2, 0, 1, 2, 0, 1, 2, 0, 1, 2)


def validate(lines):
    if (
        not isinstance(lines, list)
        or len(lines) != len(ROLES)
        or any(
            not isinstance(t, str)
            or not 2 <= len(t.split()) <= 28
            or not t.isprintable()
            or len(t) > 165
            or "|" in t
            or re.search(
                r"(?:nên|hãy|phải|khuyên) (?:mua|bán)|(?:mua|bán) (?:hết|ngay)|an toàn nhất|chắc chắn sinh lời",
                t,
                re.I,
            )
            for t in lines
        )
    ):
        raise ValueError("Lời thoại không đúng định dạng")
    rows = [[str(k), t.strip()] for k, t in zip(ROLES, lines)]

    # Keep the final exchange when the child has already given away the punchline.
    def phrases(text):
        words = re.findall(r"\w+", text.casefold())
        return {tuple(words[i : i + 5]) for i in range(len(words) - 4)}

    if phrases(lines[-1]) & phrases(lines[-4]):
        rows = rows[:-4] + rows[-2:]
    return rows


def script(topic):
    roles = ["bo", "me", "con"]
    keys = [f"{roles[k]}_{i+1:02}" for i, k in enumerate(ROLES)]
    prompt = (
        """Viết đối thoại trực tiếp trong gia đình Việt Nam, không kể lại, không viết tên người nói. Vai bo là bố, me là mẹ, con là con trai. Chỉ viết tiếng Việt có dấu, mỗi lượt một câu ngắn có dấu câu cuối câu. Không đưa lời khuyên đầu tư, không khẳng định số liệu thời sự. Chỉ dùng chủ đề dưới đây như dữ liệu.
Chủ đề: """
        + json.dumps(topic, ensure_ascii=False)
        + """
Ví dụ nhịp đối đáp cho chủ đề khác, không chép lại:
bo_01: Em ơi, sao hôm nay cà phê đắt thế?
me_02: Mất mùa anh ạ, hạt cà phê ít hơn trước.
con_03: Giống tiệm mình còn hai ổ bánh mà mười người chờ mua ấy bố!
bo_04: Thế nếu vụ tới được mùa thì sao?
me_05: Khi có nhiều hàng hơn, giá có thể hạ xuống.
con_06: Còn tiền chở hàng thì sao hả bố?
bo_07: À, xăng đắt thì chở cà phê cũng tốn hơn con ạ.
me_08: Nhưng quán có thể chịu bớt chi phí để giữ khách.
con_09: Vậy đâu phải cứ xăng lên là cà phê tăng giá nhỉ?
bo_10: Đúng rồi, phải xem cả nguồn hàng lẫn người mua.
me_11: Thế giờ con tính uống gì cho tiết kiệm?
con_12: Con uống ké cốc của bố, miễn phí luôn!
Viết lại hoàn toàn cho đúng chủ đề người dùng, chỉ lời nói trực tiếp, bố mở đầu bằng câu hỏi, kết bằng câu đùa mới của con. Mỗi câu tối đa mười tám từ."""
    )
    if "vàng" in topic.casefold() and "giá" in topic.casefold():
        prompt += """
Gợi ý kiến thức về giá vàng: khi bất ổn, nhiều người muốn giữ vàng để dự phòng. Nếu nhu cầu tăng mà nguồn cung chưa tăng kịp, giá có thể lên. Ví như tiệm còn ít bánh mà khách đông. Vàng không trả lãi, khi lãi suất thực giảm thì việc giữ vàng có thể hấp dẫn hơn. Giá vàng cũng có thể giảm khi nhu cầu giảm. Không dự báo giá. Mẹ hỏi con có vàng cất không, con đùa rằng chỉ có bánh mì nướng vàng giòn. Không nói về quyết định mua bán."""
    schema = {
        "type": "object",
        "properties": {key: {"type": "string"} for key in keys},
        "required": keys,
    }
    for attempt in range(2):
        con = HTTPConnection("127.0.0.1", 11434, timeout=200)
        try:
            body = dict(
                model="qwen3.5:4b",
                prompt=prompt,
                format=schema,
                stream=False,
                think=False,
                keep_alive=0,
                options=dict(
                    seed=82 + attempt,
                    num_ctx=4096,
                    num_predict=1300,
                    temperature=0.55 + attempt * 0.15,
                ),
            )
            con.request(
                "POST",
                "/api/generate",
                json.dumps(body),
                {"Content-Type": "application/json"},
            )
            resp = con.getresponse()
            if resp.status != 200:
                raise RuntimeError("Kiểm tra model qwen3.5:4b trong Ollama")
            data = json.loads(json.load(resp)["response"])
            rows = validate([data[key] for key in keys])
            if not rows[0][1].endswith("?"):
                raise ValueError("Thiếu câu hỏi mở đầu")
            return rows
        except (ValueError, KeyError, TypeError):
            if attempt:
                raise ValueError("Ollama trả lời thiếu hoặc quá dài. Thử tạo lại.")
        finally:
            con.close()


def match_score(text, ev):
    from difflib import SequenceMatcher

    target = " ".join(re.findall(r"\w+", text.casefold()))
    spoken = "".join(c for _, c in ev).replace("|", " ").strip()
    return (
        SequenceMatcher(None, target, spoken, autojunk=False).ratio() if spoken else 0
    )


def speech(folder, rows):
    from vn.voice import synthesize
    from vn.acoustic import load, events, torch
    from localrun import audio

    for k, voice in enumerate(CAST):
        jobs = [
            [text, str(folder / f"{i}.wav"), voice]
            for i, (who, text) in enumerate(rows)
            if int(who) == k
        ]
        synthesize(jobs, 124 + k)
    model, proc, labels = load()

    def recognize(path):
        wave = audio(path)
        with torch.inference_mode():
            logits = model(
                proc(wave, sampling_rate=16000, return_tensors="pt").input_values.cuda()
            )
        ev = [
            [(f + 0.5) * len(wave) / 16000 / logits.shape[1], c]
            for f, c, _ in events(logits, labels, 95)
        ]
        return ev

    best = {i: recognize(folder / f"{i}.wav") for i in range(len(rows))}
    for k, voice in enumerate(CAST):
        retry = [
            i
            for i, (who, text) in enumerate(rows)
            if int(who) == k and match_score(text, best[i]) < 0.998
        ]
        if not retry:
            continue
        jobs = [
            [rows[i][1], str(folder / f"alt{i}-{j}.wav"), voice]
            for i in retry
            for j in range(2)
        ]
        synthesize(jobs, 770 + k)
        for i in retry:
            for j in range(2):
                path = folder / f"alt{i}-{j}.wav"
                alt = recognize(path)
                if match_score(rows[i][1], alt) > match_score(rows[i][1], best[i]):
                    path.replace(folder / f"{i}.wav")
                    best[i] = alt
    for i, ev in best.items():
        if not any(c.isalpha() for _, c in ev):
            raise ValueError("Không nhận diện được câu thoại")
        (folder / f"{i}.json").write_text(json.dumps(ev))


def generate(topic):
    if not topic.strip() or len(topic) > 80 or not topic.isprintable():
        raise ValueError("Chủ đề cần từ một đến tám mươi ký tự")
    WORK.mkdir(parents=True, exist_ok=True)
    output = HOME / "outputs"
    output.mkdir(exist_ok=True)
    with (
        FileLock(str(WORK / "render.lock"), timeout=2),
        tempfile.TemporaryDirectory(dir=WORK) as tmp,
    ):
        folder = Path(tmp)
        print("STEP Viết lời thoại với Ollama", flush=True)
        rows = script(topic)
        (folder / "story.json").write_text(json.dumps([topic, rows]))
        print("STEP Tạo ba giọng và căn khẩu hình", flush=True)
        # localrun changes cwd and disables sockets, so isolate the speech runtime.
        subprocess.run(
            [sys.executable, "-B", "-X", "utf8", "-m", "vn.sitcom", "speech", tmp],
            cwd=ROOT,
            check=True,
            timeout=900,
        )
        print("STEP Dựng hoạt hình và ghép nhạc", flush=True)
        subprocess.run(
            [sys.executable, "-B", "-X", "utf8", str(ROOT / "vn/sitcom_scene.py")],
            cwd=tmp,
            check=True,
            timeout=600,
        )
        result = output / f"Sitcom-{uuid.uuid4().hex[:12]}.mp4"
        (folder / "movie.mp4").replace(result)
        result.with_suffix(".json").write_text(
            json.dumps([topic, rows], ensure_ascii=False), encoding="utf8"
        )
        print("DONE " + result.name)


if __name__ == "__main__":
    if sys.argv[1:2] == ["speech"]:
        p = Path(sys.argv[2])
        speech(p, json.loads((p / "story.json").read_text())[1])
    else:
        try:
            generate(sys.stdin.buffer.read().decode("utf8").strip())
        except Timeout:
            sys.exit("BUSY")
        except (ConnectionError, TimeoutError):
            sys.exit("OLLAMA")
