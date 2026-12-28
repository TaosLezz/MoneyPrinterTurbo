"""Local v3 Turbo presets, running in the isolated speech worker."""

import os
import sys
from pathlib import Path
from unittest.mock import patch

from vn.paths import WORK as work, SPEECH
from vn import profiles
from functools import lru_cache
sys.path.insert(0, str(SPEECH))
from localrun import torch, np
import soundfile as sf
from scipy.signal import resample_poly
from vieneu.v3turbo import V3TurboVieNeuTTS
from vieneu._v3_turbo_engine.speaker import OnnxSpeakerEncoder

# Keep preset-only installations usable, sharing the offline encoder when installed.
def local_encoder(*args, **kwargs):
    if profiles.ENCODER.is_file():
        from vn.speaker import encoder
        return encoder()
    return None

with (
    patch.object(OnnxSpeakerEncoder, "from_pretrained", side_effect=local_encoder),
    patch.dict(os.environ, VIENEU_TRUST_REMOTE_CODE="1"),
):
    model = V3TurboVieNeuTTS(
        backbone_repo=str(work / "v3turbo"),
        moss_tokenizer=str(work / "moss-nano"),
        device="cuda",
        backend="pytorch",
        max_batch_size=8,
    )


@lru_cache(maxsize=6)
def enrolled(voice):
    ref, _ = profiles.load(voice)
    if model.engine.speaker_encoder is None:
        raise RuntimeError("Thiếu speaker_encoder.onnx")
    emb, codes = model.encode_reference(str(ref), denoise=False)
    if emb is None or codes is None:
        raise ValueError("Không mã hóa được mẫu giọng.")
    return {"speaker_emb": emb, "codes": codes}


def synthesize(jobs, seed, *, long_form=False):
    speaker = jobs[0][2].removeprefix("v3:")
    if profiles.profile_id(jobs[0][2]):
        speaker = enrolled(jobs[0][2])
    torch.manual_seed(seed)
    temperature = 0.74 if seed < 700 else 0.62 if seed == 782 else 0.82
    # V3 consumes text, not the phoneme overrides used by the standard voice.
    # On retries vary the sentence boundaries without changing any words.
    texts = []
    for job in jobs:
        text = job[0]
        if len(job) >= 5 and job[4] in (1, 2, 5, 6):
            text = text.replace(". ", ", ")
        elif seed == 837:
            text = text.replace(". ", "; ")
        texts.append(text)
    if seed in (790, 812, 837):
        temperature = {790: 0.68, 812: 0.59, 837: 0.71}[seed]
    if long_form:
        temperature = 0.58
    waves = model.infer_batch(
        texts,
        voice=speaker,
        temperature=temperature,
        max_chars=440 if long_form else 220,
        max_new_frames=295 if long_form else 140,
    )
    for job, x in zip(jobs, waves, strict=True):
        y = resample_poly(np.asarray(x).reshape(-1), 1, 2)
        if not np.isfinite(y).all() or len(y) < 2400:
            raise ValueError("V3 trả về đoạn giọng không hợp lệ")
        dest = Path(job[1])
        tmp = dest.with_suffix(".part.wav")
        sf.write(tmp, y, 24000)
        tmp.replace(dest)
        print(dest.name, round(len(y) / 24000, 2))
