"""Print Markdown tables of the Studio API routes from the OpenAPI document.

Usage: python scripts/studio_api_table.py [frontend/openapi.json] [--domain jobs]
One table per domain (the path segment after /api/v1/studio/). Only reads the file.
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PREFIX = "/api/v1/studio/"
METHODS = {"get", "post", "put", "patch", "delete"}


def rows(spec: dict, only: str | None) -> dict[str, list[str]]:
    grouped: dict[str, list[str]] = defaultdict(list)
    for path, methods in sorted(spec.get("paths", {}).items()):
        if not path.startswith(PREFIX):
            continue
        domain = path[len(PREFIX):].split("/", 1)[0]
        if only and domain != only:
            continue
        for method, op in sorted(methods.items()):
            if method not in METHODS:
                continue
            codes = ", ".join(sorted(str(c) for c in op.get("responses", {})))
            grouped[domain].append(f"| {method.upper()} | `{path}` | {op.get('summary', '')} | {codes} |")
    return grouped


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("openapi", nargs="?", default=str(ROOT / "frontend" / "openapi.json"))
    parser.add_argument("--domain", default=None)
    args = parser.parse_args()
    spec = json.loads(Path(args.openapi).read_text("utf-8"))
    for domain, lines in sorted(rows(spec, args.domain).items()):
        print(f"### {domain}\n")
        print("| Method | Path | Summary | Status codes |")
        print("|---|---|---|---|")
        print("\n".join(lines))
        print()


if __name__ == "__main__":
    main()
