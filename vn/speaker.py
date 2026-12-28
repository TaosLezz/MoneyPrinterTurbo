"""Offline speaker verification inside the isolated speech worker."""
from functools import lru_cache
import sys
from .profiles import ENCODER, MODELS, load, similarity
from .paths import SPEECH

sys.path.insert(0, str(SPEECH))
from localrun import audio
sys.path[:0] = [str(MODELS / "ort"), str(MODELS / "lib")]
from vieneu._v3_turbo_engine.speaker import OnnxSpeakerEncoder


@lru_cache(maxsize=1)
def encoder():
    return OnnxSpeakerEncoder(str(ENCODER))


def embed(path):
    return encoder().embed(audio(str(path)), 16000)


@lru_cache(maxsize=8)
def reference(voice):
    return embed(load(voice)[0])


def verify(voice, paths):
    return [similarity(reference(voice), embed(p)) for p in paths]
