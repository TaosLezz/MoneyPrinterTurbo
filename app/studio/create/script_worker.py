"""Child process of a script write: ``python -m app.studio.create.script_worker <request-json>``.

It runs the same ``scripts.generate`` as the synchronous route and prints one line
``RESULT <json>`` at the end. The background runner keeps that line in job.log, so the result
survives a reload and the run can be cancelled (the child is killed as a whole process tree).
"""

from __future__ import annotations

import json
import sys

from app.studio.create.models import GenerateIn
from app.studio.errors import StudioError

PREFIX = "RESULT "


def run(payload: str) -> dict:
    try:
        from app.studio.create import scripts

        out = scripts.generate(GenerateIn.model_validate_json(payload))
        return {"ok": True, "result": out.model_dump()}
    except StudioError as exc:
        return {"ok": False, "problem": {"code": exc.code, "message": exc.message, "hint": exc.hint}}
    except Exception:  # noqa: BLE001 - a crash must still give the UI a Vietnamese answer
        return {"ok": False, "problem": {"code": "script_failed", "message": "Chưa viết được kịch bản.",
                                         "hint": "Thử lại sau. Nếu lỗi lặp lại, kiểm tra Cài đặt › Mô hình viết kịch bản."}}


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print(PREFIX + json.dumps({"ok": False, "problem": {"code": "bad_request", "message": "Yêu cầu không hợp lệ.", "hint": ""}}))
        return 2
    answer = run(argv[0])
    print(PREFIX + json.dumps(answer, ensure_ascii=False), flush=True)
    return 0 if answer["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
