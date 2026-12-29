"""Local text -> storyboard -> stills -> temporal diffusion -> short film."""

from pathlib import Path
from datetime import datetime
from http.client import HTTPConnection
import json
import os
import subprocess
import time
import tempfile
import shutil
import uuid
import threading
from vn.paths import WORK, HOME

ROOT = WORK / "anime"
PY = ROOT / "env" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
EXAMPLE = "Trên biển mây lúc bình minh, ba người trưởng thành thức tỉnh sức mạnh. Nữ pháp sư tóc lam áo choàng trắng triệu hồi sóng nước. Nam chiến binh tóc đỏ giáp đen bùng lên trong lửa. Nữ kiếm sĩ tóc xanh lục áo choàng ngọc tung gió cuốn lá. Cả ba hợp lực."
KEYS = ("water", "fire", "wind")
SCHEMA = {
    "type": "object",
    "required": list(KEYS),
    "properties": {k: {"type": "string"} for k in KEYS},
    "additionalProperties": False,
}
DIRECTIONS = """Write exactly three independent anime shot prompts in English for this brief in chronological order. Use fields water, fire, wind as shot 1, 2, 3 even if the elements differ. Each is a concise list of visual tags, at most 32 words. One fully clothed adult per shot. Start with gender and role, hair style and color, eyes, clothes, then visible action, element and environment. For a recurring person repeat the exact attributes. No text on screen, no franchise names or real people, no tools or code. Output JSON only. Brief: """
LOCK = threading.Lock()


def validate(data):
    if not isinstance(data, dict) or data.keys() != SCHEMA["properties"].keys():
        raise ValueError("Cần đúng ba cảnh.")
    shots = []
    for k in KEYS:
        s = data[k]
        if (
            not isinstance(s, str)
            or not 8 <= len(s.strip()) <= 420
            or not s.isprintable()
        ):
            raise ValueError("Mỗi cảnh cần từ 8 đến 420 ký tự trên một dòng.")
        shots.append(s.strip())
    return shots


def plan(text, mode):
    if not isinstance(text, str) or not text.strip() or len(text) > 1200:
        raise ValueError("Kiểm tra độ dài mô tả.")
    if mode == "codex":
        from vn.direction import codex_json

        return validate(codex_json(DIRECTIONS + text, SCHEMA))
    if mode != "local":
        raise ValueError("Nguồn kịch bản không hợp lệ.")
    conn = HTTPConnection("127.0.0.1", 11434, timeout=140)
    try:
        data = dict(
            model="qwen3.5:4b",
            prompt=DIRECTIONS + text,
            format=SCHEMA,
            think=False,
            stream=False,
            keep_alive=0,
            options=dict(num_gpu=0, num_ctx=2048, num_predict=500, temperature=0.35),
        )
        conn.request(
            "POST",
            "/api/generate",
            json.dumps(data).encode(),
            {"Content-Type": "application/json"},
        )
        result = conn.getresponse()
        if result.status != 200:
            raise ValueError("Ollama chưa sẵn sàng.")
        return validate(json.loads(json.loads(result.read(65536))["response"]))
    finally:
        conn.close()


def available():
    return (
        PY.is_file()
        and all(
            (ROOT / f).is_file()
            for f in (
                "motion/diffusion_pytorch_model.fp16.safetensors",
                "sd/unet/diffusion_pytorch_model.fp16.safetensors",
                "sd/vae/diffusion_pytorch_model.fp16.safetensors",
                "sd/text_encoder/model.fp16.safetensors",
            )
        )
        and bool(shutil.which("ffmpeg"))
    )


def movie(shots, seed, small, progress):
    from vn.anime_edit import compose

    if type(seed) is not int or not 0 <= seed <= 99999999 or type(small) is not bool:
        raise ValueError("Thiết lập không hợp lệ.")
    shots = validate(dict(zip(KEYS, shots, strict=True)))
    if not available():
        raise ValueError("Thiếu bộ mô hình anime hoặc FFmpeg.")
    out = HOME / "outputs"
    out.mkdir(exist_ok=True, parents=True)
    if shutil.disk_usage(out).free < 1500 * 1024**2:
        raise ValueError("Cần 1,5 GB trống.")
    if not LOCK.acquire(False):
        raise ValueError("GPU đang dựng một phim anime khác.")
    try:
        with tempfile.TemporaryDirectory(dir=WORK, prefix="anime-job-") as tmp:
            folder = Path(tmp)
            (folder / "scene.json").write_text(
                json.dumps(dict(shots=shots, seed=seed, small=small)), "utf8"
            )
            env = {
                k: v
                for k, v in os.environ.items()
                if k.upper()
                in {
                    "PATH",
                    "SYSTEMROOT",
                    "WINDIR",
                    "TEMP",
                    "TMP",
                    "APPDATA",
                    "LOCALAPPDATA",
                    "USERPROFILE",
                    "PROGRAMDATA",
                    "PROGRAMFILES",
                    "SYSTEMDRIVE",
                    "CUDA_PATH",
                }
            }
            cmd = [
                str(PY),
                "-I",
                "-X",
                "utf8",
                "-u",
                str(Path(__file__).with_name("anime_worker.py").resolve()),
                str(ROOT),
            ]
            progress("Khởi động mô hình trên máy")
            log = folder / "job.log"
            with (
                log.open("wb") as stream,
                subprocess.Popen(
                    cmd,
                    cwd=tmp,
                    env=env,
                    stdin=subprocess.DEVNULL,
                    stdout=stream,
                    stderr=subprocess.STDOUT,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                ) as proc,
            ):
                try:
                    start = time.monotonic()
                    last = ""
                    while proc.poll() is None:
                        if time.monotonic() - start > 1800:
                            raise TimeoutError("GPU")
                        lines = log.read_text("utf8", errors="replace").splitlines()
                        hints = [
                            line[6:] for line in lines if line.startswith("STAGE ")
                        ]
                        if hints and hints[-1] != last:
                            last = hints[-1]
                            progress(last)
                        time.sleep(1)
                finally:
                    if proc.poll() is None:
                        proc.kill()
            lines = log.read_text("utf8", errors="replace").splitlines()
            if proc.returncode:
                if any("LOST_DETAIL" in line for line in lines):
                    raise ValueError(
                        "Cảnh bị mất chi tiết sau khi tạo chuyển động. Hãy thử đổi seed hoặc mô tả cảnh."
                    )
                if any("GPU_BUSY" in line for line in lines):
                    raise ValueError("GPU đang bận. Chờ tác vụ hiện tại kết thúc.")
                gpu = any("out of memory" in s.lower() for s in lines)
                raise ValueError(
                    "Thiếu VRAM. Thử bản nhẹ khi GPU rảnh."
                    if gpu
                    else "Không thể sinh ảnh. Kiểm tra CUDA và mô hình đã cài."
                )
            progress("Dựng ba cảnh, nội suy chuyển động và phối âm")
            compose(folder, seed)
            target = out / (
                datetime.now().strftime("Video-%Y%m%d-%H%M%S-")
                + uuid.uuid4().hex[:6]
                + ".mp4"
            )
            (folder / "movie.mp4").rename(target)
            return (
                target,
                [(folder / f"key{j}.png").read_bytes() for j in range(3)],
                max(
                    [int(line.split()[1]) for line in lines if line.startswith("PEAK ")]
                    or [0]
                ),
            )
    finally:
        LOCK.release()


def _request_main(path):
    """Run one request written by the studio: ``mode`` is ``plan`` or ``render``.

    Prints ``STEP <text>`` for each stage the engine reports, ``PEAK <MiB>``, then
    ``DONE <file>.mp4`` (render) or ``FAILED <Vietnamese message>``. The Streamlit page calls
    ``plan`` and ``movie`` directly and does not use this entry point.
    """
    import sys

    def step(text):
        print("STEP " + text, flush=True)

    try:
        request = json.loads(Path(path).read_text("utf8"))
        if request.get("mode") == "plan":
            shots = plan(request["text"], request["planner"])
            Path(request["out"]).write_text(json.dumps({"shots": shots}, ensure_ascii=False), "utf8")
            step("Đã viết ba cảnh")
            return 0
        if request.get("mode") != "render":
            raise ValueError("Yêu cầu không hợp lệ.")
        target, images, peak = movie(request["shots"], request["seed"], request["small"], step)
        stills = Path(request["stills"])
        stills.mkdir(parents=True, exist_ok=True)
        for j, raw in enumerate(images):
            (stills / f"scene-{j + 1}.png").write_bytes(raw)
        print(f"PEAK {peak}", flush=True)
        print(f"DONE {target.name}", flush=True)
        return 0
    except ValueError as exc:
        text = str(exc)
        if text == "Codex":  # vn.direction raises this when the Codex CLI is missing
            text = "Không nhận được cảnh từ Codex. Kiểm tra đăng nhập Codex hoặc nhập 3 cảnh bằng tay."
        print(f"FAILED {text}", flush=True)
        return 1
    except (OSError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        print("FAILED Không hoàn tất dựng phim. Kiểm tra GPU, FFmpeg và dung lượng trống.", flush=True)
        print(f"detail {type(exc).__name__}", file=sys.stderr, flush=True)
        return 1


if __name__ == "__main__":
    import sys

    if sys.argv[1:2] != ["--request"] or len(sys.argv) != 3:
        print("FAILED Yêu cầu không hợp lệ.", flush=True)
        sys.exit(2)
    sys.exit(_request_main(sys.argv[2]))
