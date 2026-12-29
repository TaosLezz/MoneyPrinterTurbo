"""Real check of the Studio mandatory tests 02, 03 and 04 through the API of a running Studio.

    python scripts/studio_real_check.py [--api-url URL] [--only 02,03,04] [--allow-paid]
                                        [--yes] [--dry-run] [--timeout-minutes N] [--out FILE]

What it does, in order:
  02  one 30 s, 9:16 video of "Tại sao vàng tăng giá?" with automatic voice and style (POST /create/quick)
  03  one three-character episode of "Tại sao tiền mất giá?": the engine writes the dialogue, the script
      changes the first line, then the episode is built with that edited line (POST /sitcom/story, POST /sitcom/start)
  04  5 videos of "Tại sao vàng tăng giá?" in one batch, built one after another (POST /batches, POST /batches/{id}/build)

The script is the real pipeline: it renders real videos on this machine. It prints what it will call, which
services are used, and what may cost money BEFORE it starts, and waits for a yes (--yes skips the question).
Only free or local providers are used. A paid writer or voice is refused unless --allow-paid is given; with
--allow-paid the script sends the consent flag of the batch and quick requests, and nothing else is paid by this script.

--dry-run prints the plan and the calls and makes no request at all.

Writes a JSON report (default: ./studio-real-check.json in the current folder, or --out) and prints a readable summary.
Standard library only; no hardcoded paths. Works on Windows, macOS and Linux.

Exit codes: 0 all selected tests passed; 1 at least one test failed or timed out; 2 refused (no yes, paid
provider without --allow-paid, bad arguments); 3 the API could not be reached or is not a Studio API.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path

PREFIX = "/api/v1/studio"
# The address of the open Studio page: it forwards /api to the backend with the token of this start.
# The backend port itself (8518) answers other programs with 401.
DEFAULT_API = "http://127.0.0.1:8517"
TERMINAL = {"done", "failed", "cancelled", "interrupted"}
TOPIC_GOLD = "Tại sao vàng tăng giá?"
TOPIC_MONEY = "Tại sao tiền mất giá?"
EDITED_LINE = "Dòng thử nghiệm đã được sửa tay."
TESTS = {
    "02": "Video đơn 30 giây, 9:16, giọng và phong cách tự động",
    "03": "Tập sitcom ba nhân vật, sửa một lời thoại rồi dựng",
    "04": "Lô 5 video, dựng lần lượt",
}


class Refused(Exception):
    """A reason to stop before any real work starts."""


class ApiError(Exception):
    def __init__(self, status: int, body: str):
        super().__init__(f"HTTP {status}")
        self.status = status
        self.body = body


class Api:
    def __init__(self, base: str, timeout: float = 30.0):
        self.base = base.rstrip("/")
        self.timeout = timeout
        self.calls: list[str] = []

    def _request(self, method: str, path: str, body: dict | None = None):
        url = f"{self.base}{PREFIX}{path}"
        self.calls.append(f"{method} {PREFIX}{path}")
        data = None if body is None else json.dumps(body, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(url, data=data, method=method, headers={
            "Accept": "application/json", "Content-Type": "application/json; charset=utf-8",
            "X-Requested-With": "studio"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read().decode("utf-8")
                return json.loads(raw) if raw else None
        except urllib.error.HTTPError as exc:
            raise ApiError(exc.code, exc.read().decode("utf-8", "replace")) from None

    def get(self, path: str):
        return self._request("GET", path)

    def post(self, path: str, body: dict | None = None):
        return self._request("POST", path, body or {})


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def say(text: str = "") -> None:
    print(text, flush=True)


def check_api(api: Api) -> dict:
    try:
        health = api.get("/system/health")
    except (urllib.error.URLError, OSError, ApiError, ValueError) as exc:
        raise SystemExit_(3, f"Không kết nối được API Studio tại {api.base} ({exc.__class__.__name__}).") from None
    if not isinstance(health, dict):
        raise SystemExit_(3, f"{api.base} không trả lời như API Studio.")
    return health


class SystemExit_(Exception):
    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def paid_state(api: Api) -> dict:
    """Who writes and voices the topic, and whether a paid provider is in the path."""
    try:
        writers = api.get("/creative/writers")
    except (ApiError, urllib.error.URLError, OSError, ValueError) as exc:
        return {"error": str(exc), "paid": [], "writers": []}
    paid = list((writers or {}).get("paid") or [])
    return {"paid": paid, "writers": (writers or {}).get("writers") or []}


def plan_text(selected: list[str], paid: dict | None, allow_paid: bool) -> list[str]:
    lines = ["Kiểm tra thật qua API Studio. Sẽ dựng video thật trên máy này."]
    for key in selected:
        lines.append(f"  {key}. {TESTS[key]}")
    calls = ["GET /system/health", "GET /creative/writers", "GET /jobs"]
    if "02" in selected:
        calls.append("POST /create/quick")
    if "03" in selected:
        calls.append("POST /sitcom/story, POST /sitcom/start, GET /sitcom/runs")
    if "04" in selected:
        calls.append("POST /batches, POST /batches/{id}/build, GET /batches")
    lines.append("Gọi API: " + "; ".join(calls))
    lines.append("Dịch vụ dùng: Studio API trên máy này, trình viết kịch bản và giọng đọc đã cài sẵn.")
    if paid is None:
        lines.append("Chạy thử: chưa kiểm tra nhà cung cấp trả phí (cần Studio đang chạy).")
        return lines
    if paid.get("error"):
        lines.append("Không đọc được trạng thái trình viết (" + paid["error"] + "). Có thể tốn tiền nếu máy gọi dịch vụ trả phí.")
    if paid.get("paid"):
        status = "được phép (--allow-paid)" if allow_paid else "KHÔNG được phép, script sẽ dừng"
        lines.append(f"Có nhà cung cấp trả phí trong đường đi: {', '.join(map(str, paid['paid']))}. Trả phí {status}.")
    else:
        lines.append("Không có nhà cung cấp trả phí trong đường đi: không tốn tiền theo kiểm tra này.")
    return lines


def wait_job(api: Api, job_id: str, deadline: float, poll: float) -> dict:
    last: dict = {}
    while time.monotonic() < deadline:
        last = api.get(f"/jobs/{urllib.parse.quote(job_id, safe='')}")
        if last.get("state") in TERMINAL:
            return last
        time.sleep(poll)
    return {**last, "state": "timeout"}


def run_02(api: Api, consent: bool, key: str, deadline: float, poll: float) -> dict:
    body = {"topic": TOPIC_GOLD, "seconds": 30, "ratio": "9:16", "voice": "auto", "style": "auto",
            "count": 1, "consent": consent, "idempotency_key": key}
    out = api.post("/create/quick", body)
    job_ids = out.get("job_ids") or []
    if not job_ids:
        return {"ok": False, "detail": "API không trả mã công việc."}
    job = wait_job(api, job_ids[0], deadline, poll)
    ok = job.get("state") == "done"
    return {"ok": ok, "job_ids": job_ids, "state": job.get("state"), "stage": job.get("stage"),
            "project_id": out.get("project_id"), "detail": "" if ok else f"Trạng thái cuối: {job.get('state')}"}


def run_03(api: Api, consent: bool, key: str, deadline: float, poll: float) -> dict:
    started = api.post("/sitcom/story", {"topic": TOPIC_MONEY, "idempotency_key": key})
    local = (started.get("job") or {}).get("id", "")
    local = local.split(":", 1)[-1]
    story = None
    while time.monotonic() < deadline:
        cur = api.get(f"/sitcom/story/{urllib.parse.quote(local, safe='')}")
        if cur.get("dialogue"):
            story = cur["dialogue"]
            break
        if (cur.get("job") or {}).get("state") in TERMINAL:
            return {"ok": False, "detail": f"Viết lời thoại dừng ở trạng thái {cur['job'].get('state')}."}
        time.sleep(poll)
    if not story or len(story) < 2:
        return {"ok": False, "detail": "Không có lời thoại để sửa (hết thời gian hoặc quá ít dòng)."}
    lines = [{"role": int(x.get("role", 0)), "text": str(x.get("text", ""))} for x in story[:24]]
    lines[0] = {"role": lines[0]["role"], "text": EDITED_LINE}
    body = {"topic": TOPIC_MONEY, "story": lines, "voices": [None, None, None], "character_ids": None,
            "idempotency_key": uuid.uuid4().hex}
    run = api.post("/sitcom/start", body)
    run_id = (run.get("id") or "").split(":", 1)[-1]
    job = run
    while time.monotonic() < deadline and job.get("state") not in TERMINAL:
        time.sleep(poll)
        job = api.get(f"/sitcom/runs/{urllib.parse.quote(run_id, safe='')}")
    if job.get("state") != "done":
        return {"ok": False, "state": job.get("state"), "detail": f"Trạng thái cuối: {job.get('state')}"}
    ep = api.get(f"/sitcom/episodes/{urllib.parse.quote(run_id, safe='')}") if run_id else {}
    texts = " ".join(str(x.get("text", "")) for x in (ep.get("dialogue") or []))
    edited_in_result = EDITED_LINE in texts
    return {"ok": edited_in_result, "state": "done", "run_id": run_id,
            "edited_line_in_result": edited_in_result,
            "detail": "" if edited_in_result else "Dòng đã sửa không có trong tập đã dựng."}


def run_04(api: Api, consent: bool, deadline: float, poll: float) -> dict:
    body = {"engine": "creative", "topic": TOPIC_GOLD, "options": {"count": 5, "seconds": 30,
            "aspect_ratio": "9:16", "style": ""}, "auto": True, "consent": consent}
    batch = api.post("/batches", body)
    batch_id = batch["id"]
    api.post(f"/batches/{urllib.parse.quote(batch_id, safe='')}/build", {"consent": consent, "budget_usd": 0})
    state: dict = {}
    while time.monotonic() < deadline:
        state = api.get(f"/batches/{urllib.parse.quote(batch_id, safe='')}")
        if state.get("state") in TERMINAL or state.get("state") in {"done", "finished"}:
            break
        time.sleep(poll)
    done, total = state.get("done"), state.get("total")
    items = state.get("items") or []
    failed = [i for i in items if i.get("state") == "failed" or i.get("error")]
    ok = total == 5 and done == 5 and not failed
    return {"ok": ok, "batch_id": batch_id, "state": state.get("state"), "done": done, "total": total,
            "failed_items": len(failed), "detail": "" if ok else
            f"Lô: {done} xong trên {total}, {len(failed)} lỗi, trạng thái {state.get('state')}"}


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--api-url", default=os.environ.get("MPT_API_URL", DEFAULT_API),
                   help="address of the running Studio (default: $MPT_API_URL or %(default)s)")
    p.add_argument("--only", default="02,03,04", help="comma list of tests to run (default: 02,03,04)")
    p.add_argument("--allow-paid", action="store_true", help="allow paid writers or voices (asks for consent per run)")
    p.add_argument("--yes", action="store_true", help="do not wait for the yes")
    p.add_argument("--dry-run", action="store_true", help="print the plan and the calls; make no request to the engine")
    p.add_argument("--timeout-minutes", type=float, default=90.0, help="total time for all selected tests")
    p.add_argument("--poll-seconds", type=float, default=5.0)
    p.add_argument("--out", default="studio-real-check.json", help="report file (JSON)")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    selected = [x.strip() for x in args.only.split(",") if x.strip()]
    if any(x not in TESTS for x in selected) or not selected:
        say(f"Số test không hợp lệ: {args.only}. Chọn trong {', '.join(TESTS)}.")
        return 2
    api = Api(args.api_url)

    if args.dry_run:
        say("CHẠY THỬ (--dry-run): không gửi yêu cầu nào tới Studio.")
        for line in plan_text(selected, None, args.allow_paid):
            say(line)
        say(f"Sẽ ghi báo cáo vào: {Path(args.out).resolve()}")
        return 0

    try:
        check_api(api)
    except SystemExit_ as exc:
        say(exc.message)
        return exc.code

    paid = paid_state(api)
    for line in plan_text(selected, paid, args.allow_paid):
        say(line)
    if paid.get("error") and not args.allow_paid:
        say(f"Dừng: không đọc được nhà cung cấp nào sẽ viết kịch bản ({paid['error']}), nên không biết có tốn tiền không.")
        return 3
    if paid.get("paid") and not args.allow_paid:
        say("Dừng: có nhà cung cấp trả phí. Chạy lại với --allow-paid nếu bạn đồng ý tốn tiền.")
        return 2
    if not args.yes:
        if not sys.stdin.isatty():
            say("Dừng: không có người trả lời (không phải terminal). Dùng --yes nếu bạn đã đồng ý.")
            return 2
        answer = input("Bắt đầu dựng video thật? Gõ 'co' hoặc 'yes' để tiếp tục: ").strip().lower()
        if answer not in {"co", "có", "yes", "y"}:
            say("Đã hủy. Không có gì được gửi tới Studio.")
            return 2

    consent = bool(args.allow_paid)
    deadline = time.monotonic() + args.timeout_minutes * 60
    runners = {"02": lambda: run_02(api, consent, uuid.uuid4().hex, deadline, args.poll_seconds),
               "03": lambda: run_03(api, consent, uuid.uuid4().hex, deadline, args.poll_seconds),
               "04": lambda: run_04(api, consent, deadline, args.poll_seconds)}
    results: dict[str, dict] = {}
    started = now()
    for key in selected:
        say(f"\n== Test {key}: {TESTS[key]}")
        try:
            results[key] = runners[key]()
        except (ApiError, urllib.error.URLError, OSError, ValueError, KeyError) as exc:
            results[key] = {"ok": False, "detail": f"Lỗi khi gọi API: {exc.__class__.__name__}"}
            if isinstance(exc, ApiError):
                results[key]["http_status"] = exc.status
        say(("  ĐẠT" if results[key]["ok"] else "  KHÔNG ĐẠT") + (f" - {results[key].get('detail')}" if results[key].get("detail") else ""))
    report = {
        "finished_at": now(), "started_at": started, "api_url": args.api_url,
        "allow_paid": args.allow_paid, "selected": selected, "results": results,
        "api_calls": api.calls,
    }
    out = Path(args.out)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    say("\nTóm tắt:")
    for key in selected:
        say(f"  {key}: {'ĐẠT' if results[key]['ok'] else 'KHÔNG ĐẠT'}  {TESTS[key]}")
    say(f"Báo cáo: {out.resolve()}")
    return 0 if all(results[k]["ok"] for k in selected) else 1


if __name__ == "__main__":
    sys.exit(main())
