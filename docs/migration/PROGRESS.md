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

Real agents, each with its own files. The main session integrates, reviews, commits and pushes.

| Agent | Task | Status |
|---|---|---|
| 01-A, 01-B | Feature parity audit (classic, Studio) | done: `parity/classic.md`, `parity/studio.md` |
| 02, 02-B | Design system, video/audio/progress components | done |
| 02-C | Voice Studio screen, `/characters` | in progress |
| 03 | App shell, proxy client | done; the main session maintains it |
| 04, 04-B, 04-C | Jobs, background runner, projects, media, uploads, system; one heavy-work policy, API contract | first two done, 04-C in progress |
| 05 | Studio Việt and scripts | screens done, third round in progress |
| 05-B2, 05-E | Classic engine API: check, generate with uploads and rollback, restore | done |
| 05-J, 05-K | Classic engine: paid providers, full option catalogue, narration preview | in progress |
| 05-H | Screen `/create/sources` | in progress |
| 05-C, 05-F | Creative Engine API and screen `/create/creative` | done |
| 05-L, 05-M | Batches (engine and screen); film page, voice lock for characters | in progress |
| 05-D | Sitcom, product ads | done |
| 05-G | Anime, video analysis | in progress |
| 05-I | Home page: from a topic to a finished video | in progress |
| 06, 06-B | Voices, characters and trends API, `/trends` | done |
| 07, 07-C | Library API and screen | done, polish open |
| 07-B, 07-D | Projects, queue, history | first round done, second in progress |
| 08, 08-B | Settings, configuration safety | save path, screens, backup done; logins, connection test, model lists, caches in progress |
| 09-A, 09-B | Launcher, CI, Windows check; security review round 1 | done on the Mac; Windows UNVERIFIED |
| 10-A, 10-B | End-to-end stack, mandatory tests, accessibility, screenshots | in progress |

## Milestones

| Date | Commit | Content |
|---|---|---|
| 2026-12-30 | `fcf93b4` … `ca5c250` | Next.js application, design system, studio API, launcher, audit documents; first screens |
| 2026-12-30 | `00029d3`, `bc3aac0`, `d8a3bce` | Bilingual shell, library, voice trends, Creative Engine screen with storyboard editor and 3D models |

## Open points

- Interface languages: Vietnamese and English are complete in the shell; several feature screens still have Vietnamese text in the code (sweep planned after the features are finished).
  The twelve other languages of the old page show English (the old page translated only its classic part into them).

- The default UI stays Streamlit (`vn/launch.py: DEFAULT_UI = "legacy"`) until the parity table is complete.
- Everything that needs an NVIDIA GPU, Ollama, VieNeu/F5 or a paid key is UNVERIFIED on this Mac.
