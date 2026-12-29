"""Listen to the sound of a storyboard, or to one effect or mood.

    python -m app.creative.sound board.json --out folder
    python -m app.creative.sound --try impact --out folder
    python -m app.creative.sound --list
"""

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

from app.creative.contracts import Storyboard, load
from app.creative.sound import mix, music, synth, voice


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("board", type=Path, nargs="?")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--try", dest="name", help="one sound or mood by name")
    parser.add_argument("--seconds", type=float)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--list", action="store_true")
    args = parser.parse_args(argv)
    if args.list:
        for title, table in (("sounds", synth.SOUNDS), ("music", music.MOODS)):
            print(title)
            for name, item in table.items():
                print(f"  {name:14} {item.use}")
        return
    if not args.out or bool(args.board) == bool(args.name):
        parser.error("give --out and either a storyboard or --try NAME")
    try:
        if args.name:
            seconds = args.seconds or (synth.SOUNDS[args.name].seconds if args.name in synth.SOUNDS else 0) or 12
            if args.name in music.MOODS:
                x = music.render(args.name, round(seconds * synth.SR), args.seed)
            else:
                x = synth.render(args.name, seconds, args.seed)
            target = args.out / f"{args.name}.wav"
            voice.write_wav(target, x)
            print(target)
        else:
            print(json.dumps(asdict(mix.mix(load(Storyboard, args.board), args.out)),
                             ensure_ascii=False, indent=1, default=str))
    except (ValueError, voice.VoiceError) as exc:
        sys.exit(str(exc))


if __name__ == "__main__":
    main()
