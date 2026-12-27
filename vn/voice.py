import faulthandler

faulthandler.dump_traceback_later(120, repeat=True)
import sys, os, json, re
from pathlib import Path

from vn.paths import WORK as work, SPEECH
sys.path.insert(0, str(SPEECH))
from localrun import *
import importlib.util as iu, time

spec = iu.spec_from_file_location(
    "torchtune.modules", "extra/torchtune/modules/position_embeddings.py"
)
mod = iu.module_from_spec(spec)
sys.modules[spec.name] = mod
spec.loader.exec_module(mod)
from neucodec import DistillNeuCodec
from vieneu.standard import VieNeuTTS
from transformers import HubertModel, AutoFeatureExtractor
from unittest.mock import patch
import soundfile as sf

import json, re
from tokenizers import Tokenizer


class Tok:
    def __init__(self):
        d = json.loads(Path("VieNeu-TTS-0.3B/tokenizer.json").read_text("utf8"))
        self.ids = {a["content"]: a["id"] for a in d["added_tokens"]}
        self.rev = {v: k for k, v in self.ids.items()}
        d["added_tokens"] = [a for a in d["added_tokens"] if a["id"] < 382]
        self.tok = Tokenizer.from_str(json.dumps(d))
        self.pad_token = self.eos_token = "<|endoftext|>"

    def convert_tokens_to_ids(self, s):
        return self.ids[s]

    def encode(self, s, **kw):
        if s.startswith("<|speech_"):
            return [self.ids[k] for k in re.findall(r"<\|speech_\d+\|>", s)]
        return self.tok.encode(s, add_special_tokens=False).ids

    def decode(self, ids, **kw):
        return "".join(
            self.rev.get(int(i), "")
            for i in list(ids.tolist() if hasattr(ids, "tolist") else ids)
        )


class Local(VieNeuTTS):
    def _load_backbone(self, *args):
        from transformers import AutoModelForCausalLM
        from transformers import Qwen3Config

        Qwen3Config.base_model_tp_plan = {}
        self.tokenizer = Tok()
        self.backbone = (
            AutoModelForCausalLM.from_pretrained(
                str(work / "model"), torch_dtype=torch.float16
            )
            .eval()
            .to("cuda")
        )

    def _warmup_model(self):
        pass

    def _load_codec(self, *args):
        h = HubertModel.from_pretrained("distilhubert", output_hidden_states=True)
        f = AutoFeatureExtractor.from_pretrained("distilhubert")
        with (
            patch.object(HubertModel, "from_pretrained", return_value=h),
            patch.object(AutoFeatureExtractor, "from_pretrained", return_value=f),
        ):
            self.codec = DistillNeuCodec(24000, 480)
        missing, extra = self.codec.load_state_dict(
            torch.load(
                "distill-neucodec/pytorch_model.bin",
                map_location="cpu",
                weights_only=True,
            ),
            strict=False,
        )
        print([k for k in missing if not k.startswith("semantic_model.")], len(extra))
        self.codec.eval().to("cuda")


def pad(self, inp, **kw):
    ids = inp["input_ids"]
    n = max(map(len, ids))
    x = torch.full((len(ids), n), 375, dtype=torch.long)
    mask = torch.zeros_like(x)
    for j, a in enumerate(ids):
        x[j, -len(a) :] = a
        mask[j, -len(a) :] = 1
    return dict(input_ids=x, attention_mask=mask)


Tok.pad = pad
from functools import partial
import transformers

transformers.logging.set_verbosity_error()
v = Local(
    backbone_repo=str(work / "model"),
    gguf_filename=None,
    codec_repo="distill-neucodec",
    emotion=None,
)
faulthandler.cancel_dump_traceback_later()
_generate = v.backbone.generate


def _long_generate(limit, **kwargs):
    # Leave room for the reference voice and phonemes inside the actual model context.
    room = v.backbone.config.max_position_embeddings - kwargs["input_ids"].shape[1]
    if room < 540:
        raise ValueError("Đoạn kể quá dài cho VieNeu")
    kwargs.pop("max_length", None)
    return _generate(**kwargs, max_new_tokens=min(limit, room))


def synthesize(jobs, seed, *, long_form=False):

    speaker = jobs[0][2] if len(jobs[0]) == 3 else "Ly"
    voice = json.loads((work / "model/voices.json").read_text("utf8"))["presets"][
        speaker
    ]
    for start in range(0, len(jobs), 8):
        batch = jobs[start : start + 8]
        torch.manual_seed(seed + start)
        # Multi-sentence narration must not be truncated at the old 6.6 s cap.
        v.backbone.generate = partial(
            _generate,
            max_new_tokens=(
                540
                if any(
                    len(j[0].split()) > 18 or ". " in j[0] or "? " in j[0]
                    for j in batch
                )
                else 330
            ),
        )
        if long_form:
            limit = min(1350, max(650, 24 * max(len(j[0].split()) for j in batch)))
            v.backbone.generate = partial(_long_generate, limit)
        waves = v.infer_batch(
            [j[0] for j in batch],
            ref_codes=torch.tensor(voice["codes"], device="cuda"),
            ref_text=voice["text"],
            temperature=0.65,
            top_k=34,
            apply_watermark=False,
        )
        for job, x in zip(batch, waves):
            target = job[1]
            path = Path(target)
            temp = path.with_suffix(".part.wav")
            sf.write(temp, x, 24000)
            temp.replace(path)
            print(path.name, round(len(x) / 24000, 2))


if __name__ == "__main__":
    synthesize(json.loads(Path(sys.argv[1]).read_text("utf-8-sig")), int(sys.argv[2]))
