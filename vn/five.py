"""F5-TTS Vietnamese ViVoice, isolated local inference with Vocos."""
import sys
import types
from functools import lru_cache
from pathlib import Path

from .profiles import MODELS as M, load
from .paths import SPEECH

sys.path.insert(0, str(SPEECH))
from localrun import torch, np
import soundfile as sf
sys.path[:0] = [str(M / "ort"), str(M / "lib")]

# Import inference modules only. The package __init__ imports training and wandb.
ns = types.ModuleType("f5_tts.model")
ns.__path__ = [str(M / "lib/f5_tts/model")]
sys.modules[ns.__name__] = ns
from f5_tts.model.backbones.dit import DiT
from f5_tts.model.cfm import CFM
from vocos import Vocos


@lru_cache(maxsize=1)
def models():
    vocab = {c:i for i,c in enumerate((M/"f5/config.json").read_text("utf8").splitlines())}
    model = CFM(transformer=DiT(
        text_num_embeds=len(vocab), dim=1024, depth=22, heads=16, ff_mult=2,
        text_dim=512, conv_layers=4, text_mask_padding=False, pe_attn_head=1
    ), vocab_char_map=vocab)
    state = torch.load(M/"f5/model_last.pt", weights_only=True, mmap=True, map_location="cpu")["ema_model_state_dict"]
    weights = {k.removeprefix("ema_model."):v for k,v in state.items()
               if k.startswith("ema_model.") and "mel_spec." not in k}
    model.load_state_dict(weights, strict=True)
    vocos = Vocos.from_hparams(str(M/"vocos/config.yaml"))
    vocos.load_state_dict(torch.load(M/"vocos/pytorch_model.bin", map_location="cpu", weights_only=True))
    return model.eval().cuda(), vocos.eval().cuda()


@torch.inference_mode()
def synthesize(jobs, seed, *, target_seconds=None):
    model, vocos = models()
    ref, info = load(jobs[0][2])
    x, rate = sf.read(ref, dtype="float32")
    if rate != 24000 or x.ndim != 1:
        raise ValueError("Mẫu phải là mono 24 kHz")
    # Supply a silent boundary after the reference so the first consonant
    # of the continuation does not overlap the demonstrated speech.
    x = np.pad(x, (0, 3600))
    cond = torch.from_numpy(x).unsqueeze(0).cuda()
    cond *= 0.1 / cond.square().mean().sqrt().clamp_min(1e-5)
    prefix = info["text"].strip().lower()
    if prefix[-1] not in ".!?":
        prefix += "."
    n = len(x) // 256
    for j, job in enumerate(jobs):
        words = job[0].strip().lower()
        if len(job) >= 5 and job[4] in (1, 2, 5, 6):
            words = words.replace(". ", ", ")
        length = min(22, max(1.1, len(words.split()) / 4.35 + 0.18 * words.count(".")))
        if target_seconds is not None:
            length = max(1.1, min(12.5, target_seconds))
        with torch.autocast("cuda", dtype=torch.float16):
            mel, trajectory = model.sample(
                cond=cond, text=[prefix + " " + words], duration=n+round(length*24000/256),
                steps=24, cfg_strength=2, sway_sampling_coef=-1, seed=seed+j
            )
        del trajectory
        y = vocos.decode(mel[:, n:, :].float().permute(0, 2, 1)).flatten().cpu().numpy()
        if not np.isfinite(y).all() or np.max(abs(y)) < 0.005:
            raise ValueError("F5 không tạo được lời đọc.")
        dest = Path(job[1])
        tmp = dest.with_suffix(".part.wav")
        sf.write(tmp, y * (0.9 / np.max(abs(y))), 24000)
        tmp.replace(dest)
