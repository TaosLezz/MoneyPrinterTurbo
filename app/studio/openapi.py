"""Print the API contract the web app generates its types from.

    python -m app.studio.openapi frontend/openapi.json
"""

import json
import sys
from pathlib import Path


def main(target: str | None = None):
    from app.asgi import app

    text = json.dumps(app.openapi(), ensure_ascii=False, indent=1, sort_keys=True) + "\n"
    if target:
        Path(target).write_text(text, encoding="utf-8", newline="\n")
    else:
        sys.stdout.write(text)


if __name__ == "__main__":
    main(*sys.argv[1:2])
