"""Run one Python function as a durable job: ``python -m app.studio.task module:function '<json>'``.

The JSON argument is passed to the function as its only parameter. Use this when a job needs a
Python function rather than a command line. Prints nothing; the function's own output goes to job.log.
"""

from __future__ import annotations

import importlib
import json
import sys


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or ":" not in args[0]:
        print("usage: python -m app.studio.task module:function [json]", file=sys.stderr)
        return 2
    module_name, _, function_name = args[0].partition(":")
    payload = json.loads(args[1]) if len(args) > 1 else None
    function = getattr(importlib.import_module(module_name), function_name)
    function(payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
