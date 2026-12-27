"""Whisper verification on the per-video CUDA worker."""

import json, sys
from functools import lru_cache
from pathlib import Path
from vn.pcm import read_pcm

from vn.paths import HOME as base, SPEECH
sys.path.insert(0, str(SPEECH))
from localrun import audio, torch
from transformers import WhisperForConditionalGeneration, WhisperProcessor


@lru_cache(maxsize=2)
def load_model(name):
    folder = (
        str(base / "work/whisper-large-v3-turbo")
        if name == "turbo"
        else "whisper-small"
    )
    processor = WhisperProcessor.from_pretrained(folder, local_files_only=True)
    model = (
        WhisperForConditionalGeneration.from_pretrained(
            folder, local_files_only=True, torch_dtype=torch.float16
        )
        .eval()
        .to("cuda")
    )
    return processor, model


def read_audio(path):
    pcm = read_pcm(path, 16000)
    return pcm if pcm is not None else audio(path)


def recognize(paths, name="turbo"):
    p, m = load_model(name)
    beams = 1 if name == "turbo" else 3
    results = []

    for i in range(0, len(paths), 6):
        f = p(
            [read_audio(path) for path in paths[i : i + 6]],
            sampling_rate=16000,
            return_tensors="pt",
            device="cuda",
            return_attention_mask=True,
        ).to("cuda")
        with torch.inference_mode():
            f["input_features"] = f["input_features"].half()
            ids = m.generate(
                **f,
                language="vi",
                task="transcribe",
                num_beams=beams,
                max_new_tokens=88,
            )
        results.extend(p.batch_decode(ids, skip_special_tokens=True))

    return results


if __name__ == "__main__":
    manifest = Path(sys.argv[1])
    results = recognize(json.loads(manifest.read_text("utf8")))
    manifest.with_suffix(".result.json").write_text(json.dumps(results), "utf8")
