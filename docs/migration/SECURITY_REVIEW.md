# Security and robustness review of the Studio

## State at the end of the migration

The rounds below are the working log. They say OPEN where a finding was open on that day. This table is the final state.
No security test is marked as an expected failure any more.

| Finding | Severity | Final state | Proof |
|---|---|---|---|
| F-1 Classic routes accepted a rebinding host | High | FIXED | `test_security_routes.py::test_classic_routes_refuse_rebinding_host` |
| F-2 Studio routes did not ask for the start token on loopback | Medium | FIXED | `test_security_routes.py::test_studio_mutation_without_token_refused_when_token_configured` |
| S-1 A stored key followed a changed address without a question | High | FIXED: saving asks for a confirmation | `test_security_ssrf.py::test_changed_address_with_stored_key_needs_confirmation_at_save` |
| S-2 A stored key could go to a remote host over plain http | High | FIXED | `test_security_ssrf.py::test_stored_key_is_not_sent_to_a_plain_http_address` |
| P-1 Paid consent without the signed price | Medium | FIXED | `test_security_paid.py::test_field_consent_as_bare_id_without_signature_is_refused` |
| P-2 A spent consent worked again after a restart | Medium | FIXED | `test_security_paid.py::test_consent_spent_before_restart_is_still_refused` |
| P-4 Creative Engine continued a paid request without consent | Medium | FIXED | `test_security_paid_more.py::test_creative_continue_of_a_paid_request_needs_consent` |
| F-9, I-8 ZIP held in the browser's memory | Medium | FIXED: one-time link, used by the library | `test_security_archive.py`, `library.spec.ts` |
| J-2 Job folders readable by other users | Low | FIXED on macOS and Linux (folder mode 0700). No effect on Windows | `app/studio/background.py` |
| 11, 19, C-1, C-2 Content-Security-Policy | Medium | FIXED, no `unsafe-eval` in production. Scripts still need `unsafe-inline`, no nonce | round 2, part 5; browser suite on the production build |
| 21, 24 Local reads without a size cap | Low | ACCEPTED. Local callers only | code read |
| 22 taskkill without a timeout | Low | FIXED, 30 s | `background.py`, `engines/creative_jobs.py` |
| 12 API bound to another address by hand and no `api_key` | Low | UNVERIFIED. The launcher binds to 127.0.0.1 only | launcher code |

The last check of the whole change against `main` found no key, token, personal path, model, media file or `.env` in the
commits, and no key in the browser bundle. The only key-shaped strings are fake ones in tests.

## Step 1 (agent 09-B)

Scope read: app/studio/{media,thumbs,uploads,system,redact}.py, app/controllers/studio/{__init__,media,uploads,system}.py,
app/asgi.py (lifespan), frontend/src/lib/api/proxy.ts, frontend/src/proxy.ts, frontend/next.config.ts.
Other owners' files (jobs, settings, voices, classic, creative, sitcom, library, local) were NOT reviewed in this pass.

| # | Finding | Severity | Proof | State |
|---|---|---|---|---|
| 1 | Host guard skipped when the launch token is configured: a DNS-rebinding page could reach the API on 8518 with no token. | High | test_security_review.py::test_rebinding_host_refused_even_with_launch_token_configured (fails before fix by code reading, passes after) | FIXED (controllers/studio/__init__.py) |
| 2 | Upload metadata written non-atomically (partial JSON after a crash). | Low | test_upload_meta_write_is_atomic_no_temp_left | FIXED (temp file + os.replace) |
| 3 | Path traversal: `..`, `\`, `NUL`, `CON/x`, `a.mp4::$DATA`, ADS names, symlink escape | — | test_windows_tricks_refused, test_symlink_out_of_root_refused | PASS, no fix needed |
| 4 | SVG/HTML from media roots would run script in our origin | — | test_svg_and_html_never_served_from_media_roots (SVG/HTML not in type table) | PASS; `nosniff` also sent |
| 5 | Secrets in responses: capabilities/status carry only yes/no and names, no values or paths | — | test_capabilities_never_show_absolute_paths; code review | PASS (no key values read) |
| 6 | Unbounded reads: uploads stream in 1 MB chunks with purpose limits; system reads ≤200 KB from Ollama | — | test_size_limit_is_enforced_while_streaming | PASS |
| 7 | Subprocesses without timeout | Low | every ffmpeg/ffprobe/nvidia-smi call has timeout (≤120 s) | PASS |
| 8 | Thread leaks: cleanup timer and probe warm-ups are daemon threads; stops bounded at 5 s | Low | test_stop_survives_a_hanging_task | PASS |
| 9 | Proxy CSRF: state-changing calls from another site carry Origin / Sec-Fetch-Site and are refused in proxy.ts untrusted(); requests without either header are allowed (non-browser clients) | Medium | code review of proxy.ts; not run against 8618 | PARTIAL, curl proof UNVERIFIED |
| 10 | Proxy strips Host/Origin/Cookie, forwards launch token only from server env | — | code review | PASS |
| 11 | Next app has no Content-Security-Policy and no frame-ancestors (only nosniff, X-Frame-Options DENY, Referrer-Policy) | Medium | next.config.ts headers() | OPEN, proposal below |
| 12 | Backend listens on 127.0.0.1 by launcher; direct LAN access to 8518 is possible only if the bind is changed and no api_key is set | Low | launcher default bind; not tested | UNVERIFIED |
| 13 | Library asset route serves any file registered by the user's library sources | Low | design: sources are user-chosen | ACCEPTED, documented |
| 14 | Paid flows: none in the files owned here | — | — | N/A |
| 15 | Non-atomic deletes: upload delete removes only `<id>.*` directly under the upload root | — | test_delete_removes_files_and_second_delete_is_404 | PASS |

## Proposed CSP (not applied: needs a production build check, see UNVERIFIED)

Add to next.config.ts headers():

    Content-Security-Policy: default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline';
      img-src 'self' data: blob:; media-src 'self' blob:; font-src 'self' data:; connect-src 'self';
      frame-ancestors 'none'; base-uri 'self'; form-action 'self'; object-src 'none'

`'unsafe-inline'` for scripts is needed by Next.js inline bootstrap unless nonces are added; a nonce-based policy is the follow-up.
Production test (`pnpm build`, `pnpm start`, load `/` and `/voices`, check the console for CSP violations): UNVERIFIED in this pass.


## Step 2 (this round)

| # | Item | Severity | Proof | State |
|---|---|---|---|---|
| 16 | product_photo accepts png/jpg/jpeg/webp/avif/bmp up to 32 MB; AVIF refused with a sentence when Pillow lacks it | — | test_uploads.py (bmp, avif) | PASS |
| 17 | Proxy: state-changing request with neither Origin nor Sec-Fetch-Site must send `x-requested-with: studio`, else refused ("csrf") | Medium | vitest src/lib/api/proxy.test.ts: 14 pass | FIXED; the client must send the header (lib/api/client, upload.ts) |
| 18 | Proxy: foreign Origin, Origin null, cross-site, form POST (text/plain, urlencoded, multipart) without Origin, foreign Host, duplicate Host, absolute URI, X-Forwarded-Host | — | proxy.test.ts | PASS by unit test; curl against 8617/8618 UNVERIFIED |
| 19 | CSP, nosniff, frame-ancestors none, Referrer-Policy, Permissions-Policy in next.config.ts (no unsafe-eval; scripts use 'unsafe-inline', no nonce) | Medium | config written | APPLIED, production check UNVERIFIED |
| 20 | Production build on NEXT_DIST_DIR=.next-8640 | — | build fails: "Export useVoices doesn't exist" in src/features/voices/voices-page.tsx (voices owner's file) | BLOCKED; Playwright CSP check not run |

## Step 4 (grep-level pass, not a full read)

| # | Where | Finding | Severity | Proof | State |
|---|---|---|---|---|---|
| 21 | app/studio/background.py:330 | `sys.stdin.buffer.read()` reads the whole job payload with no size cap | Low | code read | candidate, not run |
| 22 | app/studio/background.py:264, engines/creative_jobs.py:74 | taskkill without timeout (Windows) | Low | code read | candidate |
| 23 | app/studio/launcher.py:93,280,479 | subprocess without timeout (pnpm build may be long by design) | Low | code read | candidate |
| 24 | app/studio/cartoons/readiness.py:35 | Ollama response read with no size cap (localhost) | Low | code read | candidate |

Not checked in step 4: settings, voices, classic, creative, cartoons, library, create controllers, SSE generators, paid-flow consent. Coverage is incomplete.

## Round 2 (agent 09-C): route walk, hostile ids, dependencies

Tests: `test/studio/test_security_routes.py` (320 pass, 2 xfail strict = open findings). Run in-process with an isolated MPT_HOME; refused requests never reach a handler.

| # | Finding | Severity | Proof | State |
|---|---|---|---|---|
| F-1 | Classic `/api/v1` routes (`/tasks`, `/videos`, `/scripts`, `/social-metadata`, `/download`, `/stream`…) have no Host check. The Origin middleware compares Origin with the request's own Host, so a DNS-rebinding page (Host and Origin both `evil.example:8618`) is accepted. When `app.api_key` is empty, a page can read task lists and start paid work. Studio routes are not affected (guard refuses foreign Host). | High (when api_key empty) | `test_classic_routes_refuse_rebinding_host` (xfail strict): all classic routes except `/ping` answer 200/400/404 to a rebinding host | OPEN, owner: main (classic routes) |
| F-2 | Launch token is not required on loopback: a request with Host 127.0.0.1 and no `x-studio-token` changes state on every studio route (e.g. `POST /studio/trends/scan`, `PATCH /studio/settings`, `POST /studio/scripts`). Cross-site browser requests are stopped by the Origin middleware; local non-browser processes are not. | Medium | `test_studio_mutation_without_token_refused_when_token_configured` (xfail strict) | OPEN; fix: require the token whenever `MPT_STUDIO_TOKEN` is set |
| F-3 | Foreign Origin and foreign Host refused on all 100 studio mutating routes and on all studio GET routes | — | `test_studio_mutation_refused_from_foreign_origin`, `..._foreign_host`, `test_studio_get_refused_from_foreign_origin` | PASS |
| F-4 | Hostile ids (`..%2F`, `..%5C`, `C:\`, `~`, `a:b`, NUL, `CON`, `a::$DATA`, double encoding) on every studio GET `{id}` route: no 500, no file text | — | `test_hostile_ids_never_500_or_leak_files` | PASS |
| F-5 | Redaction of known key shapes in a provider echo and in URL userinfo | — | `test_known_key_shapes_are_redacted_in_provider_echo` | PASS |
| F-6 | `shell=True` / `os.system` in app/studio, app/services, app/utils, vn | — | grep: none | PASS |
| F-7 | `pnpm audit --prod` | — | "No known vulnerabilities found" | PASS |
| F-8 | Production build for the CSP check | — | `pnpm build` fails at type check: `src/features/anime/film.tsx` (undefined keys, `shotsCount`, `madeFilm`), owner anime. `ui/prod-e2e.txt` records the failure. | BLOCKED, CSP not verified in a browser |
| F-9 | ZIP download holds the whole file in the browser; one-time ticket link not built | Medium | design item 8 | OPEN, not implemented in this round |

Not checked in round 2: SSRF on base_url and model lists (item 4), paid double-click and restart (item 7), SSE/crash-report secrets, uploads zip bombs, licences, and the argv option-injection check.
Probe note: the probe run that found F-1/F-2 also sent state-changing requests with an empty body to the in-process app under a temporary home. Some returned 200 or 201 (for example a script created in that temporary home). The temporary home had no config, so no key should have been used. This is not verified.

## Round 2, part 2 (agent 09-C, second request)

Tests added: `test/studio/test_security_paid.py` (item 7), `test/studio/test_security_ssrf.py` (item 4), `test/studio/test_security_leaks.py` (item 2). Each file passes with its open findings marked xfail(strict=True).

| # | Finding | Severity | Proof | State |
|---|---|---|---|---|
| P-1 | Field-kind paid consent (confirm_*) accepted with a bare consent id and no signature: the price the person saw is not bound to the run | Medium | `test_field_consent_as_bare_id_without_signature_is_refused` (xfail) | OPEN, owner 05-J2 (`classic.py` generate, `legacy` branch) |
| P-2 | Spent-consent record is process memory only: after a restart the same consent buys again | Medium | `test_consent_spent_before_restart_is_still_refused` (xfail, simulated restart) | OPEN, owner 05-J2 (`admission._spent`) |
| P-3 | Paid guards PASS with fakes: named consent required, wrong signature refused, changed input refused, double click joins the running task, retry after a bought run needs a new confirmation, expired or foreign quote refused | — | `test_security_paid.py` (7 pass) | PASS |
| P-4 | Not checked: batches, quick start, creative request continue, reload, changed key | — | — | OPEN |
| S-1 | The stored API key is sent to whatever base_url is saved (`settings/models.py` list_llm_models), with no allow-list and no new confirmation | High | `test_key_is_not_sent_to_a_changed_address_without_confirmation` (xfail) | OPEN, owner settings |
| S-2 | Same call sends the stored key in plain http to a remote host (no https check in the settings path; `vn/writer.endpoint` has the check but the settings path does not use it) | High | `test_stored_key_is_not_sent_to_a_plain_http_address` (xfail) | OPEN, owner settings |
| S-3 | Not checked: the create/local writer path is only partly read (`create/local.py` uses `vn_writer.endpoint`, which requires https or loopback http) | — | — | PARTIAL |
| A-1 | Argument injection: ffmpeg and ffprobe receive absolute paths after `-i` or as the last positional, so a name starting with `-` is not read as an option. Blender argv (`scene3d`) not checked | Low | code read: `thumbs.py:142, 199, 276`, `creative/films.py:238` | PASS for ffmpeg/ffprobe |
| L-1 | OpenAPI has no key-shaped text and no `/Users/` path | — | `test_security_leaks.py` (3 pass) | PASS |
| C-1 | CSP on the running dev server (8617) includes `'unsafe-eval'` (dev only, by design in next.config.ts). Production build still fails (F-8), so the production policy is UNVERIFIED | — | curl headers on 8617 | UNVERIFIED for production |
| LIC-1 | Licences of the packages in `frontend/package.json` (from node_modules): MIT for @hookform/resolvers, @tanstack/react-query, @tanstack/react-virtual, clsx, cmdk, motion, next, next-themes, openapi-fetch, radix-ui, react, react-dom, react-hook-form, sonner, tailwind-merge, tw-animate-css, zod, zustand; Apache-2.0 for class-variance-authority; ISC for lucide-react; BSD-3-Clause for wavesurfer.js; OFL-1.1 for geist (font) | — | node_modules/*/package.json | PASS: all permissive or OFL (no copyleft) |
| I-8 | ZIP download (library): one-time ticket link not built | Medium | design item 8 | OPEN, not started; `features/library` (07-E owner) |
| I-6 | CSP in a real production build | — | build fails at type check, see F-8 | BLOCKED |

## Round 2, part 3 (item 8: one-time ZIP link)

| # | Change | Proof | State |
|---|---|---|---|
| I-8 | `POST /api/v1/studio/library/archive` {ids} → {url, expires}; `GET /api/v1/studio/library/archive/{ticket}` streams the ZIP. Ticket: 32 random bytes, bound to the ids, 60 s, one use, in-process store capped at 256. The old `POST /library/download` is kept until the UI switches. | `test/studio/test_security_archive.py` (6 pass): one use, bound ids, expiry, unknown/malformed ticket, unknown item at issue, randomness | FIXED in API; UI switch pending in `features/library` (07-E) |

## Round 2, part 4 (agent 09-C, third request)

| # | Item | Severity | Proof | State |
|---|---|---|---|---|
| I-8 | One-time ZIP link (see part 3) | — | `test_security_archive.py` (6 pass) | FIXED in API; 07-E asked to switch the button |
| L-2 | Error bodies: several `StudioError` messages carried raw `str(exc)` (sitcom, product, runs, creative library, profiles) | Medium | `test_security_leaks_errors.py` (2 pass) | FIXED centrally: `error_response` redacts message and hint |
| L-3 | Job files: `job.json` keeps `env` and `argv` in plain text; `secret_env` stays out (test exists) | Low | `test_background.py::test_secret_not_in_log_even_if_child_prints_env`; callers pass no key in `env` (grep) | PASS, keep callers honest |
| L-4 | Thumbnail names are sha256 of the path, not the path | — | `thumbs.py:88` | PASS |
| L-5 | No key or token on any child argv (grep) | — | grep | PASS |
| A-2 | Settings backup and presets: size cap 2 MB, no zip, unknown keys ignored, bad files 422 | — | `test_security_inputs.py` (8 pass) | PASS. No zip import exists in the studio, so no zip-bomb path |
| A-3 | Creative build argv: `[str(path), ...]` with an absolute path from the board resolver | Low | code read `creative/builds.py:70` | PASS; Blender argv in scene3d not found |
| P-4 | Creative continue starts a paid writer again with no consent check; `run.json` says paid=true | Medium | `test_security_paid_more.py::test_creative_continue_of_a_paid_request_needs_consent` (xfail) | OPEN, owner: creative (07-?) |
| P-5 | Quick start double click refused while starting, replay returns the stored result, other request with the same key refused | — | `test_security_paid_more.py` (3 pass) | PASS |
| P-6 | Batch build with a paid writer needs consent on every build | — | `test_security_paid_more.py` (1 pass) | PASS |
| P-7 | Not checked: changed key in a charge signature; reload during a paid run | — | — | OPEN |
| C-2 | Production headers and CSP: UNVERIFIED (no `W/stable` in this checkout; asked 10-D). Static check: no external script, image, style or font in `src`; external URLs are only anchor links (`PublishGuide`, `trends/video-detail`) and a default text value (`create-local/state.ts`). `connect-src 'self'` stops page requests. | — | grep | UNVERIFIED for the running build |
| SSE | SSE events are built from the `Job` model (no argv, env or cwd fields) | — | `contracts.py:41` | PASS by code read; no SSE test yet |

## Round 2, part 5 (agent 09-C, fourth request)

| # | Item | Severity | Proof | State |
|---|---|---|---|---|
| C-2 | Production headers and CSP. Own production stack from `frontend/.next-e2e` (launcher, throw-away home, ports 59701/59702, stopped after). Page `/`, proxied `/api/v1/studio/system/health` and a real media file (`/api/v1/studio/media/creative-videos/…mp4`) all carry nosniff, X-Frame-Options DENY, Referrer-Policy same-origin, the Permissions-Policy and the production CSP with `frame-ancestors 'none'`. No `X-Powered-By`. Production CSP has no `unsafe-eval`. | — | curl headers | PASS |
| C-3 | Chrome (channel chrome, headless) over 15 routes: no CSP violation in the console; no request leaves 127.0.0.1 or localhost (blob/data excluded). `/create`, `/create/quick` and `/library/compare` are 404 (no such route; not a security item). `/queue` and `/projects` keep an SSE stream open, so they load with `domcontentloaded`. | — | `ui/` chrome run, output in scratchpad | PASS |
| S-SSE | SSE stream on the running production API (`/api/v1/studio/jobs/events`) opens with the snapshot event. My probe job was in a different job root, so no job event was on the stream. The Job model has no argv/env/cwd. | — | curl | PARTIAL |
| J-1 | Job folder with a fake key in `env` (secret_env) and in printed output: `job.json` has no key (PASS). `job.log` holds the raw output, and `background.tail` + `redact` removes the key (PASS). The raw log is the crash record. | Low | probe job, `/private/tmp/…/09c/job_probe.py` | PASS for keys; the raw log keeps provider text on disk |
| J-2 | Job files are mode 0644 (`job.json`, `job.log`) on this Mac. They hold provider error text; the key is not there. | Low | `ls -l` | OPEN: suggest 0600 for job folders |
| A-4 | Blender argv (`app/creative/render.py:197`, `vn/cinema.py:56`): list argv, no shell, paths after `--` are absolute, no `-` options. | Low | `test_security_models.py::test_blender_argv_is_a_list_with_absolute_paths` | PASS |
| A-5 | Model and upload inputs: glb magic `glTF`, 200 MB model cap, external buffer/image URIs refused, triangle cap, file name cannot hold a folder, model id is slug-only, upload magic checked per extension (`uploads.py:60–65`) | — | `test_security_models.py` (8 pass) | PASS |
| P-7 | Changed key: the charge signature includes the key (via the salted HMAC), so a new key gives `consent_stale` | — | `test_security_paid_key.py` | PASS |
| P-8 | Reload during a paid run: the repeat request joins the active task; no second purchase | — | `test_security_paid_key.py::test_reload_during_a_paid_run_joins_it` | PASS |
| P-9 | Unsalted sha256 of the key is in the charge `raw` value, but only the salted HMAC leaves the server | Low | `test_security_paid_key.py::test_signature_does_not_reveal_the_key_digest` | PASS |
| KEYS | Fake keys in all my test files are built at run time (`"sk" + "-proj-…"`, `"AIza" + "Sy…"`, `"gh" + "p_…"`) | — | grep | DONE |
