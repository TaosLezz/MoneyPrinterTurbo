# Migration progress: Streamlit → Next.js

Branch `claude/nextjs-studio`, started from `main` at `aabfe23` (plus one documentation commit of `claude/creative-engine`).
Status words: **done**, **in progress**, **planned**, **UNVERIFIED** (built, not proven here), **FAIL**.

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
| 1 | Next.js 16 (standalone server) on 8517, FastAPI on 8518, Streamlit on 8519 only for comparison and rollback | One address for the user; the engines stay in Python |
| 2 | The browser talks only to Next.js; `/api/v1/*` is forwarded by a route handler that checks Host, Origin and Sec-Fetch-Site and adds a token made at each start | No CORS, no key in the browser, works when `app.api_key` is set, protects against DNS rebinding |
| 3 | New routes are added to the existing FastAPI app under `/api/v1/studio` | One backend; the old REST API keeps working |
| 4 | Types come from OpenAPI (`frontend/openapi.json` → `schema.d.ts`) | One contract, checked by the compiler |
| 5 | Logic that sat inside Streamlit pages moves to `app/studio/` or `vn/` and the old pages import it | Both UIs do the same thing until the old one is removed |
| 6 | Work state comes from files and process ids, not from server memory | A reload or a restart never loses a running job |
| 7 | Geist font from the npm package, not from Google at build time | Builds without network; covers all Vietnamese letters |

## Team

Real agents, each with its own files. The main session integrates, reviews, runs the browser tests, commits and pushes.
Numbers (01 to 11) are Claude agents; X, Y and Z are Codex agents, which took over on 2026-12-30 at 09:20.

| Role in the brief | Agents | Task | Status |
|---|---|---|---|
| 01 Audit and parity | 01-A, 01-B, 01-C, X7 | Old pages, widget by widget; independent check of every row | second check done; the last open rows are being closed |
| 02 Design system | 02, 02-B, 02-C, 02-D | Components, media players; look of voices, characters, scripts | done |
| 03 Frontend architecture | 03, then the main session | App shell, proxy, typed client, languages, notices | done; twelve language packs translated to 98 % |
| 04 Backend | 04, 04-B, 04-C, 04-D, X1, X9 | Jobs, background runs, projects, media, one heavy job at a time, API contract, classic engine and Studio Việt as full jobs | done |
| 05 Create studio | 05, 05-B2 to 05-P | Home, Studio Việt, scripts, Creative Engine, sitcom, ads, anime, analysis, batches, classic engine | done |
| | 05-Q, 05-R, 05-T, 05-U, 05-V | Creative and sitcom details, batches, classic engine details, `/create/sources`, LoomLoom | done, finished by X2, X3, X4 |
| 06 Voice studio | 06, 06-B | Voices, characters, trends API | done |
| 07 Media and queue | 07, 07-B, 07-C, 07-D | Library, projects, queue, history | done |
| | 07-E, 07-F | Second look at the same screens | done, finished by X5 |
| 08 Settings and data | 08, 08-B, 08-C, 08-D | Settings screens, changed lines only in `config.toml`, backup, connection checks | done |
| | 08-E | Presets, help texts, second look | done, finished by X6 |
| 09 Security and platform | 09-A, 09-B, 09-C, 11-A | Launcher, CI, Windows check, security review | done on the Mac; Windows UNVERIFIED |
| 10 QA | 10-A to 10-F, X8 | End-to-end stack, accessibility, layout, flows with fake engines, independent code review | review findings fixed; final run open |
| Last parity rows | Y1, Y2, Y3, Z1 | Rows that were PARTIAL or had no browser proof | in progress |

## Milestones

| Date | Commit | Content |
|---|---|---|
| 2026-12-30 | `fcf93b4` … `ca5c250` | Next.js application, design system, studio API, launcher, audit documents; first screens |
| 2026-12-30 | `00029d3` … `d8a3bce` | Bilingual shell, library, voice trends, Creative Engine screen with storyboard editor and 3D models |
| 2026-12-30 | `06904a7` … `92d189c` | Anime, analysis, projects, queue, history, scripts, characters, batches, videos from many sources, home page with drafts |
| 2026-12-30 | `d0a5d47` | End-to-end stack on a throw-away home. First production run: 88 passed, 18 failed, 2 skipped |
| 2026-12-30 | `603fdbb` | Saving a setting changes only its own line in `config.toml` |
| 2026-12-30 | `d2dc55c` | Foreign hosts refused, start token needed on every studio route, errors without secrets |
| 2026-12-30 | `6c1f402` … `cd61b94` | Consent for every paid call, batches for every local engine, flows with fake engines, parity table |
| 2026-12-30 | `7cfca60` … `4b7d6ef` | Studio Việt runs with a true state, stop and run again; live events without gzip; settings, library, trends, second look |
| 2026-12-30 | `0d6e234` … `6a38bd9` | Classic engine as a full job, batches that hold after a crash, sources screen complete, real flows in the browser, parity table checked again (182 DONE, 72 UNVERIFIED, 22 PARTIAL, 1 MISSING, 20 NOT NEEDED) |

## Open points

- Interface languages: Vietnamese and English are complete, the twelve other languages of the old page are translated to 98 %; texts added since then show English until the last translation run.
- The default UI stays Streamlit (`vn/launch.py: DEFAULT_UI = "legacy"`) until the parity table is complete.
- Everything that needs an NVIDIA GPU, Ollama, VieNeu/F5, Blender or a paid key is UNVERIFIED on this Mac.
- The desktop shell (`desktop/`) still opens the Streamlit page.
