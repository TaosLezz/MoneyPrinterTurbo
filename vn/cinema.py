"""Render the bundled scene with the portable local Blender, without opening user files."""

import os, shutil, subprocess, tempfile, time, uuid
from pathlib import Path
from datetime import datetime
from vn.paths import WORK, HOME
from vn.duel import sound


def blender():
    local = WORK / "blender" / "blender.exe"
    return str(local) if local.is_file() else shutil.which("blender")


def movie(progress, full=True, plan=None):
    import json
    from vn.direction import validate, local

    plan = validate(local("") if plan is None else plan)
    exe = blender()
    ff = shutil.which("ffmpeg")
    if not exe or not ff:
        raise ValueError("Blender / FFmpeg")
    out = HOME / "outputs"
    out.mkdir(exist_ok=True, parents=True)
    if shutil.disk_usage(out).free < 2_500_000_000:
        raise ValueError("Disk")
    name = (
        datetime.now().strftime("Video-%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6] + ".mp4"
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
        }
    }
    with tempfile.TemporaryDirectory(dir=out, prefix=".animation-") as d:
        folder = Path(d)
        (folder / "direction.json").write_text(json.dumps(plan), "utf8")
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        script = Path(__file__).with_name("blender_scene.py").resolve()
        cmd = [
            exe,
            "-b",
            "--factory-startup",
            "--disable-autoexec",
            "-t",
            "8",
            "--python-exit-code",
            "1",
            "-P",
            str(script),
            "--",
            d,
            "100" if full else "50",
        ]
        with subprocess.Popen(
            cmd,
            cwd=d,
            env=env,
            creationflags=flags,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        ) as proc:
            start = time.monotonic()
            try:
                while proc.poll() is None:
                    if time.monotonic() - start > 900:
                        raise TimeoutError()
                    progress(len(list(folder.glob("shot*.png"))) / 675)
                    time.sleep(1)
            finally:
                if proc.poll() is None:
                    proc.kill()
        if proc.returncode or len(list(folder.glob("shot*.png"))) != 648:
            raise ValueError("Blender")
        progress(0.965)
        sound(folder / "sound.wav")
        subprocess.run(
            [
                ff,
                "-v",
                "error",
                "-nostdin",
                "-n",
                "-framerate",
                "36",
                "-start_number",
                "1",
                "-i",
                "shot%04d.png",
                "-i",
                "sound.wav",
                "-vf",
                "fade=in:0:12,fade=out:624:24,vignette=PI/5",
                "-c:v",
                "libx264",
                "-crf",
                "16",
                "-threads",
                "8",
                "-preset",
                "veryfast",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-movflags",
                "+faststart",
                "film.mp4",
            ],
            cwd=d,
            env=env,
            creationflags=flags,
            timeout=150,
            check=True,
        )
        path = out / name
        (folder / "film.mp4").rename(path)
        progress(1.0)
        return path
