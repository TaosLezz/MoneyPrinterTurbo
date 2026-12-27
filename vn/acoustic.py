"""Local speech evidence, independent of Whisper's language decoder."""

import json
from functools import lru_cache
from .transcribe import base, read_audio, torch
from transformers import Wav2Vec2ForCTC, Wav2Vec2FeatureExtractor


class VietnameseCTC(Wav2Vec2ForCTC):
    """VLSP-2020 base uses three extra projections before the character logits."""

    def __init__(self, config):
        super().__init__(config)
        self.feature_transform = torch.nn.Sequential()
        for i in range(1, 4):
            size = config.hidden_size
            self.feature_transform.add_module(f"linear{i}", torch.nn.Linear(size, size))
            self.feature_transform.add_module(f"bn{i}", torch.nn.BatchNorm1d(size))
            self.feature_transform.add_module(f"activation{i}", torch.nn.LeakyReLU())

    def forward(self, wave):
        hidden = self.wav2vec2(wave).last_hidden_state
        projected = self.feature_transform(hidden.flatten(0, 1))
        return self.lm_head(projected.view_as(hidden))


@lru_cache(maxsize=1)
def load():
    folder = base / "work/vi-ctc"
    labels = {
        i: t for t, i in json.loads((folder / "vocab.json").read_text("utf8")).items()
    }
    model = (
        VietnameseCTC.from_pretrained(
            str(folder), local_files_only=True, weights_only=True
        )
        .eval()
        .cuda()
    )
    processor = Wav2Vec2FeatureExtractor.from_pretrained(
        str(folder), local_files_only=True
    )
    return model, processor, labels


@lru_cache(maxsize=1)
def load_ipa():
    folder = base / "work/phone-ipa"
    labels = {
        i: t for t, i in json.loads((folder / "vocab.json").read_text("utf8")).items()
    }
    torch.cuda.empty_cache()
    model = (
        Wav2Vec2ForCTC.from_pretrained(
            str(folder),
            local_files_only=True,
            weights_only=True,
            torch_dtype=torch.float16,
        )
        .eval()
        .cuda()
    )
    processor = Wav2Vec2FeatureExtractor.from_pretrained(
        str(folder), local_files_only=True
    )
    return model, processor, labels


def events(logits, labels, blank):
    prob, ids = logits[0].float().softmax(-1).max(-1)
    out = []
    previous = None
    for i, (token, p) in enumerate(zip(ids.tolist(), prob.tolist())):
        label = labels.get(token, "")
        if token != blank and label and not label.startswith(("<", "[")):
            if token != previous:
                out.append([i, label, round(p, 3)])
            elif p > out[-1][2]:
                out[-1][2] = round(p, 3)
        previous = token
    return out


@torch.inference_mode()
def recognize(paths):
    model, processor, labels = load()
    ipa, extractor, phones = load_ipa()
    result = []
    for path in paths:
        wave = read_audio(path)

        def inputs(p):
            return p(wave, sampling_rate=16000, return_tensors="pt").input_values.cuda()

        result.append(
            dict(
                vi=events(model(inputs(processor)), labels, 95),
                ipa=events(ipa(inputs(extractor).half()).logits, phones, 0),
            )
        )
    return result
