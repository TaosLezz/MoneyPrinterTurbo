# Migration progress: Streamlit → Next.js

The migration started at `aabfe23`. The [test report](TEST_REPORT.md) records the results.
The [Windows handoff](WINDOWS_HANDOFF.md) covers setup, checks and rollback.

## Baseline before the migration (Mac, Python 3.11)

- `pytest test`: 6575 passed, 2 failed, 91 skipped. The two failures existed before:
  `test_video_project.py::test_scene_cover_preserves_display_aspect_ratio[2/1…]` and
  `test_video_project.py::test_dash_external_segments_cannot_escape_source_snapshot`.
- Not collectable on this machine, `scipy` is not installed: `test_vietnamese_footage.py`, `test_vietnamese_local.py`,
  `test_vietnamese_profiles.py`.
- This Mac has no NVIDIA GPU, no Ollama and no Vietnamese voice models. Everything that needs them stays UNVERIFIED here.

## Decisions

| # | Decision | Why |
|---|---|---|
| 1 | Next.js 16 (standalone server) on 8517, FastAPI on 8518, Streamlit on 8519 alongside Studio or 8517 alone | One address for the user and the engines stay in Python |
| 2 | The browser talks only to Next.js and `/api/v1/*` is forwarded by a route handler that checks Host, Origin and Sec-Fetch-Site and adds a token made at each start | No CORS, no key in the browser, works when `app.api_key` is set, protects against DNS rebinding |
| 3 | New routes are added to the existing FastAPI app under `/api/v1/studio` | One backend and the old REST API keeps working |
| 4 | Types come from OpenAPI (`frontend/openapi.json` → `schema.d.ts`) | One contract, checked by the compiler |
| 5 | Logic that sat inside Streamlit pages moves to `app/studio/` or `vn/` and the old pages import it | Both UIs do the same thing until the old one is removed |
| 6 | Work state comes from files and process ids, not from server memory | The queue can recover job state after a reload |
| 7 | Geist font from the npm package, not from Google at build time | Builds without network and covers all Vietnamese letters |

## Team

Real agents, each with its own files. The main session integrates, reviews, runs the browser tests, commits and pushes.
Agents 01 to 11 were Claude agents. The later rounds used Codex agents.

| Role in the brief | Agents | Task | Status |
|---|---|---|---|
| 01 Audit and parity | 01-A, 01-B, 01-C, X7 | Old pages, widget by widget and independent check of every row | done, see counts below |
| 02 Design system | 02, 02-B, 02-C, 02-D | Components, media players and look of voices, characters, scripts | done |
| 03 Frontend architecture | 03, then the main session | App shell, proxy, typed client, languages, notices | done |
| 04 Backend | 04, 04-B, 04-C, 04-D, X1, X9 | Jobs, background runs, projects, media, one heavy job at a time, API contract, classic engine and Studio Việt as full jobs | done |
| 05 Create studio | 05, 05-B2 to 05-P | Home, Studio Việt, scripts, Creative Engine, sitcom, ads, anime, analysis, batches, classic engine | done |
| | 05-Q, 05-R, 05-T, 05-U, 05-V | Creative and sitcom details, batches, classic engine details, `/create/sources`, LoomLoom | done, finished by X2, X3, X4 |
| 06 Voice studio | 06, 06-B | Voices, characters, trends API | done |
| 07 Media and queue | 07, 07-B, 07-C, 07-D | Library, projects, queue, history | done |
| | 07-E, 07-F | Second look at the same screens | done, finished by X5 |
| 08 Settings and data | 08, 08-B, 08-C, 08-D | Settings screens, changed lines only in `config.toml`, backup, connection checks | done |
| | 08-E | Presets, help texts, second look | done, finished by X6 |
| 09 Security and platform | 09-A, 09-B, 09-C, 11-A | Launcher, CI, Windows check, security review | done on the Mac and Windows UNVERIFIED |
| 10 QA | 10-A to 10-F, X8 | End-to-end stack, accessibility, layout, flows with fake engines, independent code review | done, findings fixed and final run complete |
| Last parity rows | Y1, Y2, Y3, Z1 | Rows that were PARTIAL or had no browser proof | done |
| Independent use | r1 | Real Voice Studio and queue checks. Reported voice selection, comparison and playback issues | done |
| Independent code review | r2 | Reviewed other agents' code. Seven fixes followed | done |
| Classic video | c1 | Stop queued and running videos at safe points | done |
| Errors | w1 | Show failures that previously went unreported | done |
| Batches | w2 | Batch limits, progress and retry | done |
| API documentation | d1 | Update the API contract | done |
| Migration documentation | d2 | Test report, Windows handoff and progress | done |
| Languages | i1 to i3 | Twelve packs at 100 %, 2115 of 2115 texts each | done |

## Milestones

| Date | Commit | Content |
|---|---|---|
| 2026-12-30 | `fcf93b4` … `ca5c250` | Next.js application, design system, studio API, launcher, audit documents and first screens |
| 2026-12-30 | `00029d3` … `d8a3bce` | Bilingual shell, library, voice trends, Creative Engine screen with storyboard editor and 3D models |
| 2026-12-30 | `06904a7` … `92d189c` | Anime, analysis, projects, queue, history, scripts, characters, batches, videos from many sources, home page with drafts |
| 2026-12-30 | `d0a5d47` | End-to-end stack on a throw-away home. First production run: 88 passed, 18 failed, 2 skipped |
| 2026-12-30 | `603fdbb` | Saving a setting changes only its own line in `config.toml` |
| 2026-12-30 | `d2dc55c` | Foreign hosts refused, start token needed on every studio route, errors without secrets |
| 2026-12-30 | `6c1f402` … `cd61b94` | Consent for every paid call, batches for every local engine, flows with fake engines, parity table |
| 2026-12-30 | `7cfca60` … `4b7d6ef` | Studio Việt runs with a true state, stop and run again; live events without gzip; second look at settings, library and trends |
| 2026-12-30 | `0d6e234` … `6a38bd9` | Classic engine as a full job, batches that hold after a crash, sources screen complete, browser flows with fake engines, parity table checked again (182 DONE, 72 UNVERIFIED, 22 PARTIAL, 1 MISSING, 20 NOT NEEDED) |
| 2026-12-30 | `2bc6ca9` … `417e656` | Settings and preset checks, shared controls and browser checks for twelve features |
| 2026-12-30 | `aadbb80` … `abe77c0` | Empty logs, source options, ordered clips, library reports, batch comparison and parity review |
| 2026-12-30 | `c910502` … `9211203` | Local uploads through the queue, Edge retries, API contract and browser evidence |
| 2026-12-30 | `d066db0` … `e576519` | Error messages, edited dialogue, project files, earlier jobs, batch limits and retry |
| 2026-12-30 | `abfcc16` … `f974ca2` | Batch validation, voice choice and playback, language checks and classic video cancellation |
| 2026-12-30 | `650b039` … `8ce155d` | Byte comparison, final translations, external deletions, queue state and launcher shutdown |
| 2026-12-30 | `9d18bd5` … `9c91b9a` | Source warnings, library tiles, layout fixes and Next.js as the default for `vn.launch` |

## Current parity

[Feature parity](FEATURE_PARITY.md) has 297 rows. The twelve additional language packs are complete.

| DONE | UNVERIFIED | PARTIAL | MISSING | NOT NEEDED |
|---:|---:|---:|---:|---:|
| 213 | 63 | 0 | 1 | 20 |

## Open points

- MISSING. The Tauri app in `desktop/` still opens Streamlit (C-216).
- UNVERIFIED. The 63 checks include GPU rendering, Ollama, VieNeu/F5, voice comparison and separation, Blender, live and paid providers, LoomLoom, publishing, YouTube scans, sign-in, updates and desktop storage.
- Docker still starts Streamlit.
- Manual runs on Windows and Linux remain UNVERIFIED.
