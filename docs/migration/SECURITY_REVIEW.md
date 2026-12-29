# Security and robustness review: Studio backend (agent 09-B, step 1)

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
