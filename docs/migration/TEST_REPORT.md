# Test report: Studio end-to-end and mandatory tests

Date: 2026-12-30. Commit: `682c1bc` (worktree `claude/nextjs-studio`, uncommitted changes on top). Machine: macOS 27, 16 GB RAM.
Servers: shared web http://127.0.0.1:8617 (next-server) and API http://127.0.0.1:8618, not started by this run.

## Commands that were run
- `../ui/e2e.sh tests/e2e/config-safety.spec.ts --project=mutating --reporter=line` (2 tests: 2 passed)
- `../ui/e2e.sh tests/e2e/failures.spec.ts --project=mutating --reporter=line` (9 tests: 7 passed, 2 fixme)
- `../ui/e2e.sh tests/e2e/a11y.spec.ts --project=readonly --reporter=line` (26 tests: 12 passed, 14 failed)
- `../ui/e2e.sh tests/e2e/visual.spec.ts --project=readonly --reporter=line` (26 tests: 19 passed, 7 failed)
- `curl` on the served HTML of `/`, `/history`, `/settings/video`, `/settings/llm` (document head only)

## Mandatory tests
| Test | Status | Evidence |
|---|---|---|
| 06 config safety | PASS for the parts run; PARTIAL | Settings read, one boolean flipped through the API, reload, every other value key-for-key equal, value restored; no secret-like pattern in API responses, HTML of all routes, JS chunks or localStorage. NOT run: byte-for-byte check of `config.toml` (needs `MPT_HOME` in the runner), API restart (UNVERIFIED, needs an own API on a throwaway home). |
| 07 failures | PASS for 7 of 9 | Backend offline at load (PASS), backend offline mid-session with reload (PASS), missing key, missing model, missing FFmpeg, timeout, failed render (PASS, these are **mocked** HTTP error bodies in the Studio error shape; the real engines did not produce them). Reload during a running job and port already used in the launcher: UNVERIFIED (`test.fixme`). |
| 02 to 04 simulated | NOT DONE | Fake writer/voice/renderer writing the real job files: not written in this run. |
| 02 to 04 real | UNVERIFIED | `scripts/studio_real_check.py` for Windows: not written in this run. |
| studio_e2e.py production mode | UNVERIFIED | Not run: the first production build needs the Orchestrator's OK (memory limit). `--dev` not run either. |

## Accessibility (`a11y.spec.ts`), run 2
Fixed in the spec: theme key is `mpt.theme`; one page per theme (the dark init script no longer gets overwritten); Next dev overlay hidden in the scan.
Result: 12 passed, 14 failed. All 14 failures are the same two rules on the served document:
- `html-has-lang` and `document-title` (serious): the document served by 127.0.0.1:8617 has `<html>` without `lang` and no `<title>` in the head. `src/app/layout.tsx` sets `lang="vi"` and the metadata title, so the running server appears to serve an old or different build. Owner: Orchestrator ("main"). Proof: `curl` of `/settings/llm` returned `<html>` with no `lang`; `ui/shots/10-C/served-settings-llm.html`.
- Two `label-content-name-mismatch` findings (serious): sitcom voice buttons with `aria-label` "Giọng của …" that differ from their visible text (owner 05-Q). Run 1 also showed one on a history/trends list row (`aria-current` rows; owner main) and one critical `button-name` on `.justify-between` (run 1 only, not reproduced in run 2).

## Visual (`visual.spec.ts`)
19 passed, 7 failed. All 7 are the layout check at 390×844 (dark and light) on `/`, `/create/creative`, `/create/anime`, `/create/local`, `/create/batch`, `/scripts`, `/trends`:
- `outside-window`: some inputs start at x = -14 to -32 px (boxes extend left of the screen). Owner: main for the shell and screens, and the input owner for the control.
- `tap-target-under-40px`: checkboxes (13×13 box, 33×40 with the `::after` touch area not counted yet), selects (1×40) and some inputs (20×20, 30×40). The spec must measure the `::after` touch area of checkboxes and switches (step 3 of 10-B), which is not done yet.

## Not done or open
- Tests 02–04 simulated and the real-run script: not started.
- Production build and `studio_e2e.py` production run: waiting for the Orchestrator's OK.
- Ctrl+C path of `studio_e2e.py`: not checked.
- Windows, Linux runs: not done.

## QA round 3 (10-D), 2026-12-30
Machine: macOS, 16 GB. Only throw-away homes; no renders; no paid or external calls.

| Item | Status | Evidence |
|---|---|---|
| 1. Fake engines at the outer edge behind an env switch | NOT DONE | Not built in this round. Needs fakes for the classic task, the creative subprocess and the sitcom voices. |
| 2. Flows 02/03/04 simulated (`flow-*.spec.ts`) | NOT DONE | Depends on item 1. |
| 3. Reload during a job, failed render, missing FFmpeg, port in use | NOT DONE | Not run in this round. |
| 4. Test 06 byte for byte | FAIL | `studio_e2e.py --dev --keep -- tests/e2e/config-safety.spec.ts --project=mutating`: both Playwright tests passed, then "config changed by start/stop: ['config.toml']". Diff in `ui/shots/10-D/config-diff.txt`: comments lost, default keys and empty sections added. Cause: `app/config/config.py save_config` (unchanged from HEAD), reached through `app/studio/settings/service.py save()`. Owner 08-B confirms the full rewrite is documented in CONFIGURATION.md and that a fix needs a decision by main. |
| 5. `scripts/studio_real_check.py` | DONE, logic verified against a stub | `--dry-run` exit 0; unreachable API exit 3; no `--yes` with no terminal exit 2; paid provider without `--allow-paid` exit 2; stub pass exit 0 with 02/03/04 ĐẠT; stub fail (edited line missing, 4 of 5 built) exit 1. Stub = throw-away server in scratchpad, not Studio. The real run is UNVERIFIED. |
| 6. Ctrl+C on `studio_e2e.py` | PASS | SIGINT during start: "stopped with Ctrl+C", exit 130, no launcher, next or uvicorn process left. SIGINT during Playwright: same result, ports free. Fix: `KeyboardInterrupt` handled in `main()` (it used to exit -2 with a traceback). |
| Production build run of `studio_e2e.py` | UNVERIFIED | Not run: needs main's OK for the build. |

Stop note: an earlier `studio_e2e.py --dev` run without a spec ran the whole suite. Its processes were stopped by hand.

## QA round 3, continued (10-D): runs really made on the dev stack (studio_e2e.py --dev)
- flow-simple (test 02, Studio Việt through the fake worker): PASS, 1 test, 16-24 s; screenshots in ui/shots/10-D/flow-simple/.
- flow-recovery (test 07): reload during a running job PASS (the slow flag keeps the job running); failed render shows plain Vietnamese cause and next step PASS; retry from the queue FAIL (Studio Việt has no retry: vietnamese.py has no retry, "Chạy lại" is never offered), re-creating the video PASS; missing FFmpeg (worker level) PASS.
- Product findings (not fixed here): the queue status does not update live after a job finishes (25 s after the worker wrote "Xong.", the list still says "Đang chạy"; a reload shows Xong); the queue detail drawer runs past the right edge at 1440 px; the job-events stream is cut when leaving /queue (one console error ERR_INCOMPLETE_CHUNKED_ENCODING, allowed only in flow specs).
- Config (test 06): FAIL, comments lost on save (see earlier entry).
- Sitcom (test 03): fake worker, readiness hooks (Ollama list, GPU, V3 files) and argv hook written; flow-sitcom.spec.ts NOT written and NOT run.
- Batch (test 04) and port-in-use: NOT done.
- Coordinator's production follow-up (seed data for the stack, spec fixes, production-mode failures): NOT started.
