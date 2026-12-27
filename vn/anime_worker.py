"""Offline diffusion process. Only accepts validated shot descriptions and a seed."""

import os, sys, json, gc, time, subprocess, shutil
from pathlib import Path

STYLE = "masterpiece, best quality, anime film still, cel shading, dramatic lighting, detailed eyes, sharp line art, solo, adult, fully clothed, dynamic angle, upper body, "
NEG = "bad quality, deformed, malformed hands, extra fingers, duplicate, twins, two people, cropped head, text, watermark, logo, nsfw, nudity, exposed chest, child, blurry, photograph, 3d, collage, signature"


def status(text):
    print("STAGE " + text, flush=True)


def gpu_idle():
    """Query without creating another CUDA context. Never evict another user."""
    exe = shutil.which("nvidia-smi")
    if not exe:
        raise RuntimeError("NO_CUDA")

    def query(field):
        return subprocess.check_output(
            [exe, "-i", "0", "--query-" + field, "--format=csv,noheader,nounits"],
            timeout=8,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            text=True,
        ).strip()

    others = query("compute-apps=pid").splitlines()
    if any(row.strip() != str(os.getpid()) for row in others):
        return False
    free, usage = map(int, query("gpu=memory.free,utilization.gpu").split(","))
    return free >= 6300 and usage < 30


def wait_gpu():
    consecutive = 0
    for i in range(200):
        consecutive = consecutive + 1 if gpu_idle() else 0
        if consecutive == 3:
            return
        if not i % 10:
            status("Chờ GPU rảnh · không dừng tác vụ đang chạy")
        time.sleep(3)
    raise RuntimeError("GPU_BUSY")


def main():
    wait_gpu()
    status("Khởi động PyTorch")
    os.environ.update(
        HF_HUB_OFFLINE="1",
        TRANSFORMERS_OFFLINE="1",
        USE_TF="0",
        USE_FLAX="0",
        HF_HUB_DISABLE_TELEMETRY="1",
    )
    import torch
    from diffusers import (
        StableDiffusionPipeline,
        AnimateDiffVideoToVideoPipeline,
        MotionAdapter,
        DDIMScheduler,
        DPMSolverMultistepScheduler,
    )

    if not torch.cuda.is_available():
        raise RuntimeError("NO_CUDA")
    root = Path(sys.argv[1])
    spec = json.loads(Path("scene.json").read_text("utf8"))
    seed = spec["seed"]
    small = spec["small"]
    width, height = (448, 256) if small else (576, 320)

    def gen(n):
        return torch.Generator(device="cuda").manual_seed(n)

    if not gpu_idle():
        wait_gpu()
    status("Nạp AnyLoRA từ ổ đĩa")
    params = dict(
        torch_dtype=torch.float16,
        variant="fp16",
        use_safetensors=True,
        local_files_only=True,
    )
    base = StableDiffusionPipeline.from_pretrained(
        str(root / "sd"), **params, safety_checker=None, requires_safety_checker=False
    )
    base.set_progress_bar_config(disable=True)
    base.scheduler = DPMSolverMultistepScheduler.from_config(
        base.scheduler.config, algorithm_type="dpmsolver++", use_karras_sigmas=True
    )
    base.to("cuda")
    stills = []
    for j, shot in enumerate(spec["shots"]):
        status(f"Vẽ nhân vật {j+1}/3")
        im = base(
            STYLE + shot,
            negative_prompt=NEG,
            width=width,
            height=height,
            num_inference_steps=17 if small else 24,
            guidance_scale=7,
            generator=gen(seed + j),
        ).images[0]
        im.save(f"key{j}.png")
        stills.append(im)
    base.to("cpu")
    torch.cuda.empty_cache()
    if not gpu_idle():
        wait_gpu()
    status("Nạp AnimateDiff, chuyển sang dựng từng cảnh")
    adapter = MotionAdapter.from_pretrained(str(root / "motion"), **params)
    pipe = AnimateDiffVideoToVideoPipeline(
        unet=base.unet,
        vae=base.vae,
        text_encoder=base.text_encoder,
        tokenizer=base.tokenizer,
        motion_adapter=adapter,
        scheduler=DDIMScheduler(
            beta_start=0.00085,
            beta_end=0.012,
            beta_schedule="linear",
            clip_sample=False,
            timestep_spacing="linspace",
            steps_offset=1,
            set_alpha_to_one=False,
        ),
    )
    del base, adapter
    gc.collect()
    pipe.set_progress_bar_config(disable=True)
    pipe.unet.enable_forward_chunking(chunk_size=1, dim=1)
    pipe.vae.enable_slicing()
    pipe.to(dtype=torch.float16)
    pipe.enable_model_cpu_offload()
    for j, shot in enumerate(spec["shots"]):
        status(f"Tạo chuyển động {j+1}/3")

        def step(p, i, t, kw):
            if i % 3 == 0:
                status(f"Chuyển động {j+1}/3 · bước {i+1}/{p.num_timesteps}")
            return kw

        frames = pipe(
            prompt=STYLE
            + shot
            + ", flowing hair, moving, strong gust of wind, cinematic motion",
            video=[stills[j]] * 16,
            negative_prompt=NEG,
            width=width,
            height=height,
            num_inference_steps=20 if small else 28,
            strength=0.74,
            guidance_scale=7.0,
            decode_chunk_size=1,
            generator=gen(seed + 200 + j),
            callback_on_step_end=step,
        ).frames[0]
        if len(frames) != 16:
            raise ValueError("Frame count")
        for i, im in enumerate(frames):
            im.save(f"s{j}-{i:02}.png")
        print("PEAK", round(torch.cuda.max_memory_allocated() / 1024**2), flush=True)
        torch.cuda.empty_cache()


def run_exclusive(root):
    """An OS lock is released automatically even if the server exits mid-render."""
    with (root / "render.lock").open("a+b") as lock:
        try:
            if os.name == "nt":
                import msvcrt

                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise RuntimeError("GPU_BUSY") from exc
        main()


if __name__ == "__main__":
    run_exclusive(Path(sys.argv[1]))
