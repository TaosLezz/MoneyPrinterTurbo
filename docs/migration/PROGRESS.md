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

| Agent | Task | Status |
|---|---|---|
| 01-A, 01-B | Feature parity audit (classic, Studio) | in progress (second pass) |
| 02 | Design system | in progress |
| 03 | Frontend architecture, shell, proxy | in progress |
| 04 | API foundation: jobs, media, system, projects, uploads | in progress |
| 08 | Settings, configuration safety | in progress |
| 09-A | Launcher, CI, cross-platform | in progress |
| 05, 06, 07 | Create studio, voices and characters, library and queue | planned (after the foundation) |
| 09-B, 10 | Security review, QA and visual review | planned |
