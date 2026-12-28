"""Offline separation, speech analysis and same-script evaluation."""
import json
import subprocess
import sys
from pathlib import Path

from .paths import SPEECH
from .profiles import MODELS

sys.path.insert(0, str(SPEECH))
from localrun import torch, np
import soundfile as sf


def isolate(src, dst):
    import torchaudio
    net = torchaudio.models.hdemucs_high(sources=["drums", "bass", "other", "vocals"])
    net.load_state_dict(torch.load(MODELS / "trends/hdemucs_high_trained.pt",
                                   map_location="cpu", weights_only=True))
    net.eval().cuda()
    raw = subprocess.check_output(["ffmpeg", "-v", "error", "-nostdin", "-protocol_whitelist",
                                   "file", "-i", str(src), "-t", "45", "-ac", "2",
                                   "-ar", "44100", "-f", "f32le", "-"], timeout=30)
    x = torch.from_numpy(np.frombuffer(raw, "<f4").copy().reshape(-1, 2).T).cuda()
    scale = x.mean(0).std().clamp_min(1e-6)
    out = []
    with torch.inference_mode():
        for start in range(0, x.size(1), 6*44100):
            left = max(0, start-44100)
            end = min(x.size(1), start+6*44100)
            segment = x[:, left:end+44100]
            pad = 8*44100 - segment.size(1)
            segment = torch.nn.functional.pad(segment, (0, pad))
            vocals = net(segment[None] / scale)[0, 3].mean(0)
            out.append(vocals[start-left:end-left] * scale)
    y = torchaudio.functional.resample(torch.cat(out).cpu(), 44100, 24000)
    sf.write(dst, (y * (0.92 / y.abs().max().clamp_min(.001))).numpy(), 24000)



def measure(path, text):
    from vn import continuity, review
    x, sr = sf.read(path)
    if sr != 24000 or x.ndim != 1:
        raise ValueError("Expected 24 kHz mono")
    info = review.analyze(x, text)
    features = continuity.profile(x, info)
    if not features:
        raise ValueError("No voiced speech")
    seconds = len(x) / sr
    return dict(hz=features["hz"], rate=round(len(text.split()) / seconds, 2),
                seconds=round(seconds, 3), pauses=len(info["gaps"]),
                db=features["db"], pitch_change=round(features["tail"]-features["head"], 2))


def audition(folder):
    from vn import profiles, comparison
    from vn.five import synthesize
    from vn.speaker import embed
    from vn.transcribe import recognize
    meta = json.loads((folder / "input.json").read_text("utf8"))
    ref, original = folder / "reference.wav", folder / "original.wav"
    ref_asr, text_asr = recognize([str(ref), str(original)])
    prompt = meta.get("prompt") or ref_asr
    text = meta.get("text") or text_asr
    target = measure(original, text)
    # Keep auditions separate from the production voice picker.
    profiles.PROFILES = folder / "profiles"
    key = profiles.save(ref.read_bytes(), "A/B " + meta["id"], prompt)
    voice = "f5:" + key
    paths = [folder / f"take-{i}.wav" for i in range(3)]
    for i, path in enumerate(paths):
        synthesize([[text, str(path), voice]], 204+73*i,
                   target_seconds=target["seconds"] * (1.03, 1.09, 1.15)[i])
    transcripts = recognize([str(p) for p in paths])
    anchor = embed(original)
    rows = []
    for path, heard in zip(paths, transcripts):
        stats = measure(path, text)
        score = profiles.similarity(anchor, embed(path))
        rows.append(dict(file=path.name, similarity=score, metrics=stats,
                         **comparison.compare(text, heard)))
    rows.sort(key=lambda r: (r["errors"], -r["similarity"] + .12 * abs(
        r["metrics"]["seconds"]/target["seconds"] - 1)))
    result = dict(id=meta["id"], reference_similarity=profiles.similarity(embed(ref), anchor),
                  original=target, text=text, prompt=prompt, original_asr=text_asr, takes=rows)
    (folder / "result.tmp").write_text(json.dumps(result, ensure_ascii=False), "utf8")
    (folder / "result.tmp").replace(folder / "result.json")


if __name__ == "__main__":
    if len(sys.argv) == 2:
        audition(Path(sys.argv[1]))
    else:
        isolate(*sys.argv[1:])
