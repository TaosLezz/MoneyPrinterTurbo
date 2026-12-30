# Studio migration test report

## Scope

The team tested the standalone production build of `c2caab2` (`next build`) on a Mac with 16 GB of RAM.
It had no NVIDIA GPU, Ollama or paid key. Every run used a throw-away `MPT_HOME`.
The user's configuration and data were never used.

## Final automatic results

Run Python commands from the repository root in the project environment. Run pnpm commands in `frontend/`.
The browser runner starts Next.js and FastAPI on free ports, seeds a temporary home and enables fake engines.
It checks the files again after shutdown. The real runs below were separate.

| Check | Result | How to run |
|---|---|---|
| Playwright | 425 passed, 0 failed, 13 skipped. `config.toml` came back byte for byte | `python scripts/studio_e2e.py` |
| Python | 8411 passed, 2 failed (both older than this work, see below), 98 skipped, whole suite in one process | `python -X utf8 -m pytest -q test` |
| Python without FFmpeg | 8248 passed, 0 failed, 263 skipped | The same command with FFmpeg off the `PATH`, as in the first test step on GitHub |
| Speech modules | 100 passed with SciPy installed for the run (`test_vietnamese_footage.py`, `test_vietnamese_local.py`, `test_vietnamese_profiles.py`, `test_sitcom.py`) | The first three are skipped where SciPy is missing. It is one of the speech packages, not of `pyproject.toml` |
| GitHub, Linux, browser suite | 424 passed, 1 passed only at the second try (`library.spec.ts`, Escape closes the details), 13 skipped | Job `Studio end-to-end` |
| GitHub, Linux, Python 3.13 | 8244 passed, 0 failed, 209 skipped | First test step of the job `Python 3.13 tests` |
| GitHub, Windows | PASS, smoke tests only, including `test_launcher.py` | Job `Windows smoke tests` |
| Vitest | 398 passed, 0 failed | `pnpm test` |
| TypeScript strict | PASS | `pnpm typecheck` |
| ESLint | PASS | `pnpm lint` |
| Interface texts | PASS | `pnpm check:i18n` |
| Language packs | PASS, 2115 of 2115 texts in each of twelve languages | `pnpm i18n:packs --check` |
| Ruff | PASS | `ruff check app cli.py main.py webui test docs/skill` |

The 13 skipped browser cases need something the seeded home does not have (a running job in the plain queue test, a
waiting batch, a 3D model), only take pictures, or belong to the other screen size. Reload during a job, retry and the busy
port are covered by `flow-recovery.spec.ts` and `test_launcher.py`, batches by `flow-batch.spec.ts`, the trial scene of a
3D model by `test_creative_models_trial.py`.

`python -m vn.launch` was started for real on a temporary home: the new Studio answered on the chosen ports, both servers
listened on 127.0.0.1 only, a foreign host, a foreign origin and a write without the start token got 403, and
`launcher stop` freed both ports.

## Seven mandatory tests

Browser specs are in `frontend/tests/e2e/`. A PASS with fake engines covers the user actions and the handoff to the engine.

| Test | Result and evidence | Limit |
|---|---|---|
| 01 Open Studio | PASS. Every page opened in the browser suite. Health, dark and light themes, console and hydration checks passed. See `app.spec.ts`, `visual.spec.ts` and `a11y.spec.ts`. | Windows and Linux manual launches remain UNVERIFIED. |
| 02 “Tại sao vàng tăng giá?” | PASS, real. Twice the classic engine used local clips, an Edge voice, subtitles and FFmpeg. The MP4 was downloaded both times. The automatic home page flow passed with fake engines in `flow-simple.spec.ts`. | The real Studio Việt home page flow is UNVERIFIED. It needs Ollama or a configured writing service and the voice models. |
| 03 Three-character sitcom | PASS with fake engines. `flow-sitcom.spec.ts` covered writing, editing a line, choosing three voices and checking the episode. | Real voices and render UNVERIFIED. |
| 04 Batch of five | PASS with fake engines. `flow-batch.spec.ts` and `batch.spec.ts` covered entering an idea, provider and voice, progress, results, retrying one failed video and comparing two results. | Real batch UNVERIFIED. |
| 05 Voice Studio | PASS, real. Edge TTS produced 3.8 s of sound for Hoài My and 3.0 s for Nam Minh. Both voices were compared. The favourite and selection survived an app restart. Home and Sources used the chosen voice. Configuration was preserved. `voices.spec.ts` covers the controls separately. | Local GPU voices and mixed comparisons remain UNVERIFIED. |
| 06 Preserve configuration | PASS. `config-safety.spec.ts`, `test/studio/test_config_patch.py` and the runner checked unknown keys, comments and order. Switching a setting back restored every byte. Start and stop left the file unchanged. A setting deleted externally stayed deleted after saving. | Tested on temporary files. |
| 07 Recover from failure | PASS. `failures.spec.ts` simulated an offline backend, missing key, model or FFmpeg, timeout and render failure. `flow-recovery.spec.ts` covered reload during rendering and retry. `test/studio/test_launcher.py` used a busy port. A real running classic video reached cancelled 1.8 s after the click. | Simulated errors do not establish live service behaviour. Windows process shutdown remains UNVERIFIED. |

## Visual review

Reviewers inspected screenshots twice after integration, in dark and light themes at 1920×1080, 1440×900,
1366×768, 1280×800, 768×1024 and 390×844. No page showed horizontal overflow or a console error in the final review.

- `f974ca2` fixed previews that needed a second click. Playback starts on request and the button returns when the sound ends.
- `9d18bd5` cleared stale errors after a source change. Library tiles now fit the whole picture in a common frame. Run IDs appear only in details.
- `d91d1a7` removed premature warnings on untouched batch forms and finished projects. The selection bar and selects keep their shape. Labels use sentence case and rounded dimensions such as 320×568 display as 9:16.
- `9c91b9a` put the library's selection bar in one row at the bottom of a phone. The browser suite had failed twice on it, because the bar covered the second item. The suite was run again after the fix.

| Home | Batch of five | Three voices |
|---|---|---|
| ![Home](screenshots/home-dark.jpg) | ![Batch results](screenshots/batch-results.jpg) | ![Sitcom voices](screenshots/sitcom-voices.jpg) |

| Voices, light theme | Library | Phone |
|---|---|---|
| ![Voices](screenshots/voices-light.jpg) | ![Library](screenshots/library-dark.jpg) | ![Phone](screenshots/home-phone.jpg) |

The pictures show seeded test data. [Batch review](screenshots/batch-review.jpg) and [a finished film](screenshots/project-film.jpg) are in the same folder.

## Bugs found and fixed

| What the user saw | Commit and subject |
|---|---|
| Saving a setting rewrote unrelated lines | `603fdbb` fix(settings): save only the changed lines of config.toml in studio mode |
| Queue updates arrived late | `bf856a6` fix(api): deliver live job events at once |
| Stop could be lost just after starting | `0d6e234` fix(jobs): a stop right after the start is never lost |
| A run without a video could look complete | `88777e9` fix(runs): stop only the worker that claimed the video, and never call a run without a video finished |
| A repeated request could start another batch | `1003a06` fix(batch): one batch per request, stops that hold, consent per price, limits per engine |
| Opening a new job's log returned an error | `aadbb80` fix(api): a job without a log yet answers with an empty log, not 404 |
| Uploaded clips did not reach the new queue entry correctly | `564ba11` fix(ui): send uploaded clips in the engine's shape and open the new job in the queue |
| The engine rejected uploaded clips without naming the file | `2a27710` fix(api): let uploaded clips pass the engine's own checks and name a refused file |
| Edge immediately retried an empty audio response | `64a84aa` fix(tts): pause between Edge attempts when the service answers without audio |
| Older videos disappeared after restarting | `83c6f4e` fix(studio): videos of an earlier start stay in projects and history |
| A retry could stay queued as the batch closed | `e576519` fix(studio): a video retried while the batch closes is built, not left waiting |
| The batch form did not locate the invalid idea | `abfcc16` fix(ui): the batch button goes to the idea that needs a change; voices are found by language code |
| The chosen voice was missing or appeared twice in comparison | `db1d9e6` fix(ui): a voice picked for the next video is really there, and a comparison shows one card per voice |
| Home did not name the selected voice | `aa87ae1` fix(ui): the voice chip on the home page shows the voice's name |
| Saving restored a setting deleted elsewhere | `f5c26c7` fix(config): a setting removed by another program does not come back with the next save |
| A waiting video ignored Stop and an active batch looked finished | `8092dad` fix(studio): a video waiting for the render slot stops at once, a running batch never looks finished, a wrong voice file is named |
| A failed launch could disturb a running Studio | `8ce155d` fix(launcher): stop also works where a child ignores the signal, and a failed start leaves the running Studio alone |
| Two quick language changes left the first one in `config.toml` | `c2caab2` fix(settings): two quick language changes end with the second one in the file; favicon.ico answers |

## Independent review

Codex agents X8, r1 and r2 reviewed work they had not written. r1 also used Voice Studio and the queue with real jobs.
r2's code review led to seven fixes. Earlier Claude reviews are recorded in [Progress](PROGRESS.md) and the [security review](SECURITY_REVIEW.md).

## Baseline before migration

- FAIL. Two cases in `test_video_project.py` already failed. They cover scene display aspect ratio and external DASH segments escaping the source snapshot. This Mac has FFmpeg 9.1: one picture edge lands one pixel off, and FFmpeg refuses the external segments with another message than the test expects. The render is still refused.
- Without SciPy `test_vietnamese_footage.py`, `test_vietnamese_local.py` and `test_vietnamese_profiles.py` could not be collected, which stopped the whole run, on GitHub too. They are now skipped there. With SciPy they showed two outdated tests and a caption font that was only looked for in `C:/Windows/Fonts`, all three fixed.

## UNVERIFIED on this Mac

Follow the [Windows checklist](WINDOWS_HANDOFF.md). Record each result separately.

- **Platform**. Use `scripts/verify_windows_studio.py` for prerequisites, ports and GPU detection. Use `scripts/studio_e2e.py` for browser coverage. Check shutdown, child processes and long Unicode paths manually. Neither Windows nor Linux was tested by hand.
- **Real jobs**. Run `scripts/studio_real_check.py --dry-run`, then `scripts/studio_real_check.py` against Studio for 02, 03 and 04. It checks API results. Repeat the home page flow and inspect the video and voices by hand.
- **Hardware and services**. The [63 open checks](FEATURE_PARITY.md) include CUDA, VieNeu/F5, voice separation, Ollama, Blender, live media and speech services, paid calls, publishing, sign-in, updates and desktop storage. These need separate checks. The scripts cannot certify them all.
