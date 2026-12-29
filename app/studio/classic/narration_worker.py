"""Background worker of the narration preview: one TTS call, the same way the video run makes its voice-over.

Run as ``python -m app.studio.classic.narration_worker --out <fingerprint>.mp3 --meta <fingerprint>.json`` with the
request as JSON on stdin (text, voice_name, voice_rate, voice_volume). Writes the audio and a small metadata file
into the cache folder; both are replaced atomically, so the cache never holds half a file.

Exit codes: 0 done, 2 the voice produced no audio, 3 the request was not valid.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
from pathlib import Path


def cues_to_json(sub_maker) -> list[dict]:
    """Subtitle cues as plain numbers: microseconds from the start, and the text."""
    out = []
    for cue in getattr(sub_maker, "cues", None) or []:
        out.append({
            "start_us": int(cue.start.total_seconds() * 1_000_000),
            "end_us": int(cue.end.total_seconds() * 1_000_000),
            "content": str(cue.content),
        })
    return out


def _write_meta(path: Path, data: dict) -> None:
    tmp = path.with_suffix(".json.part")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def _apply_volume(source: Path, target: Path, volume: float) -> None:
    """The same gain the video composition applies (MultiplyVolume on the voice clip)."""
    from moviepy import AudioFileClip, afx

    clip = AudioFileClip(str(source))
    try:
        louder = clip.with_effects([afx.MultiplyVolume(volume)])
        louder.write_audiofile(str(target), logger=None)
    finally:
        clip.close()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="narration_worker")
    parser.add_argument("--out", required=True)
    parser.add_argument("--meta", required=True)
    args = parser.parse_args(argv)
    out = Path(args.out)
    meta = Path(args.meta)
    out.parent.mkdir(parents=True, exist_ok=True)

    try:
        request = json.loads(sys.stdin.read() or "{}")
        text = str(request["text"]).strip()
        voice_name = str(request["voice_name"]).strip()
        voice_rate = float(request["voice_rate"])
        voice_volume = float(request.get("voice_volume", 1.0))
        sample = bool(request.get("sample", True))
    except (KeyError, TypeError, ValueError):
        print("narration request is not valid", file=sys.stderr)
        return 3
    if not text or not voice_name or not math.isfinite(voice_rate) or not math.isfinite(voice_volume):
        print("narration request is not valid", file=sys.stderr)
        return 3

    # Import here: the module stays cheap to read, and the config is loaded like the API does.
    from app.providers.tts.voices import parse_voice_name
    from app.services import voice

    raw = out.with_suffix(".raw.mp3")
    part = out.with_suffix(".part.mp3")
    try:
        # No volume here: the video run does not pass it to the TTS either (see the module docstring).
        sub_maker = voice.tts(
            text=text,
            voice_name=parse_voice_name(voice_name),
            voice_rate=voice_rate,
            voice_file=str(raw),
        )
        if sub_maker is None or not raw.is_file() or raw.stat().st_size == 0:
            _write_meta(meta, {"error": "no audio"})
            return 2
        if math.isclose(voice_volume, 1.0):
            os.replace(raw, part)
        else:
            _apply_volume(raw, part, voice_volume)
        duration = voice.get_audio_duration(str(part))
        duration_ok = isinstance(duration, (int, float)) and math.isfinite(duration) and duration > 0
        os.replace(part, out)
        _write_meta(meta, {
            "duration": float(duration) if duration_ok else None,
            "voice_volume": voice_volume,
            "voice_rate": voice_rate,
            "sample": sample,
            # The subtitle timing the video run needs when it re-uses this audio (see narration.stage_for_task).
            "cues": cues_to_json(sub_maker),
        })
        return 0
    finally:
        for leftover in (raw, part):
            try:
                leftover.unlink()
            except FileNotFoundError:
                pass


if __name__ == "__main__":
    raise SystemExit(main())
