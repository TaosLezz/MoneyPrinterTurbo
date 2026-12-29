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
| 02 | Design system; Voice Studio screen | components done, `/voices` in progress |
| 02-B | Video, audio and progress components | in progress |
| 03 | App shell, proxy client, home page | shell done, home in progress |
| 04 | Jobs, background runner, projects, queue backend | in progress |
| 04-B / 09-B | Media, uploads, system state; security review | API done, review round 1 done (`SECURITY_REVIEW.md`), round 2 planned |
| 05 | Studio Việt and scripts | backend done, screens in progress |
| 05-B2, 05-E | Classic engine API (`/classic/*`) | catalogue, check, generate done; previews, restore, uploads in progress |
| 05-C, 05-F | Creative Engine and batches | backend done, screens in progress |
| 05-D | Sitcom, product ads, anime, video analysis | sitcom and product backend done, screens in progress; anime and analysis planned |
| 06, 06-B | Voices, characters, trends | voices and characters backend done, trends in progress |
| 07, 07-C | Library | backend done, screen in progress |
| 07-B | Projects, queue, history | in progress |
| 08 | Settings, configuration safety | save path and first screens done, rest in progress |
| 09-A | Launcher, CI, Windows check | done on the Mac; Windows UNVERIFIED |
| 10-A | End-to-end stack, mandatory tests 01, 06, 07, accessibility, screenshots | in progress |

## Milestones

| Date | Commit | Content |
|---|---|---|
| 2026-12-30 | `fcf93b4` … `ca5c250` | Next.js application, design system, studio API, launcher, audit documents; first screens |

## Open points

- The default UI stays Streamlit (`vn/launch.py: DEFAULT_UI = "legacy"`) until the parity table is complete.
- Everything that needs an NVIDIA GPU, Ollama, VieNeu/F5 or a paid key is UNVERIFIED on this Mac.
