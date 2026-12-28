"""One isolated CUDA context for speech synthesis and recognition across jobs."""

import json
import sys
import time


def serve():
    if "--preload" in sys.argv:
        start = time.perf_counter()
        if "--turbo" in sys.argv:
            from vn.turbo import synthesize
        else:
            from vn.voice import synthesize

        print(f"TIME load_voice {time.perf_counter()-start:.2f}s", flush=True)
    for line in sys.stdin:
        name, data, seed = json.loads(line)
        if name == "rest":
            import torch

            torch.cuda.empty_cache()
            result = None
        elif name == "verify_speaker":
            from vn.speaker import verify
            result = verify(data[0], data[1])
        elif name in ("voice", "long_voice", "variants") and data[0][2].startswith("f5:"):
            from vn.five import synthesize
            result = synthesize(data, seed)
        elif name in ("voice", "long_voice", "variants") and data[0][2].startswith(
            "v3:"
        ):
            from vn.turbo import synthesize

            result = synthesize(data, seed, long_form=name == "long_voice")
        elif name in ("voice", "long_voice"):
            from vn.voice import synthesize

            result = synthesize(data, seed, long_form=name == "long_voice")
        elif name == "variants":
            from vn.voice import synthesize
            from vn.pronunciation import synthesize_variants

            result = synthesize_variants(synthesize, data, seed)
        elif name == "phones":
            from vn.acoustic import recognize

            result = recognize(data)
        elif name in ("transcribe", "small"):
            from vn.transcribe import recognize

            result = recognize(data, "small" if name == "small" else "turbo")
        else:
            raise ValueError(name)
        print("RESULT " + json.dumps(result), flush=True)


if __name__ == "__main__":
    serve()
