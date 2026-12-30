# MoneyPrinterTurbo Studio: new architecture (Next.js + FastAPI)

Status: implemented on branch `claude/nextjs-studio`. Owner of the launcher part: agent 09-A.
The Streamlit UI stays as the legacy UI and as the rollback path. Nothing in the engines changed.

## 1. Processes and ports

| Process | Started by | Address | Role |
|---|---|---|---|
| Next.js standalone server | `python -m app.studio.launcher` (or `studio.bat` / `studio.sh` / `studio.ps1`) | `127.0.0.1:8517` (`--web-port`) | The browser UI, and the proxy `/api/v1/*` → FastAPI |
| FastAPI (`app.asgi:app`, uvicorn) | launcher | `127.0.0.1:8518` (`--api-port`) | All business logic, jobs, media, health |
| Streamlit legacy UI | `--legacy` (or `legacy` command) | `127.0.0.1:8519` (`--legacy-port`); `legacy` command: `8517` exactly as `vn/launch.py` today | Rollback and parity reference |
| Engine jobs | started by the API (creative build, GPU worker `vn.jobs`, CUDA session, FFmpeg) | no port; stdin/stdout or files | Long work; see §5 |

Only the web port is meant for a browser. The API binds loopback only and is reached through the Next.js proxy.

## 2. Diagram

```mermaid
flowchart LR
    B[Browser<br/>127.0.0.1:8517] -->|HTML, JS, /api/v1/*| N[Next.js standalone<br/>server.js]
    N -->|/api/v1/* proxy<br/>launch token| A[FastAPI app.asgi<br/>127.0.0.1:8518]
    L[Launcher<br/>app.studio.launcher] -. starts, watches, stops .-> N
    L -. starts, watches, stops .-> A
    L -. optional .-> S[Streamlit legacy<br/>127.0.0.1:8519]
    A -->|start, stdin, files| E[Engine jobs<br/>creative, vn.jobs, FFmpeg]
    A --> D[(Data: runtime_root/storage<br/>config.toml, outputs, models)]
    S --> D
```

## 3. Launcher

`app/studio/launcher.py` is standard library only (Python 3.11+). It does, in order:

1. **Preflight.** Python modules importable (`fastapi`, `uvicorn`, `loguru`, `toml`, `pydantic`); Node ≥ 20.19; `node_modules` present; standalone build fresh; FFmpeg reported as a warning only. It never installs, never downloads models, never writes `config.toml`.
2. **Build.** `build`, `--build`, or `start` when the build is missing or stale and Node, `node_modules` and pnpm are already there. It never installs packages by itself. Runs `pnpm build` (pnpm from PATH, then corepack, then `npx pnpm@12.21.0`). Copies `public/` and `static/` next to `standalone/server.js`, as the Next.js standalone docs require, and writes `studio-build.json` with a SHA-256 fingerprint of `frontend/src`, `frontend/public` and the config files. A later source change makes the build stale.
3. **Ports.** If the web or API port is busy, the launcher asks the Studio health route through the web port. If the instance id matches its own state file, it opens the browser and exits. Otherwise it names the conflict, the holder if known (`lsof` or `netstat`), and a free port to try. It never kills a process it did not start.
4. **Start order.** API first (waits for health), then the web server (waits for HTTP), then the optional legacy UI. A new random instance id and a new random token are made per start.
5. **Supervision.** A loop checks the children every 0.5 s. If one exits, the launcher reports it and stops the rest. Ctrl+C, SIGTERM and SIGHUP are handled the same way.
6. **Shutdown order.** Legacy, then web, then API. Each child gets `terminate()`, then `kill()` after 15 s. Only the launcher's own child pids are signalled. Process groups and trees are never killed.
7. **State.** `storage/studio/launcher-state.json` holds the instance id, ports and pids. It never holds the token. `stop` uses it.
8. **Logs.** `storage/studio/{api,web,legacy}.log`, rotated at 5 MB with three kept.

The data folder is `app.paths.runtime_root() / "storage" / "studio"`, so `MPT_HOME` isolates test runs. The API keeps its own `uploads/` and `cache/` under the same folder (`app/studio/uploads.py`, `app/studio/thumbs.py`); the launcher only writes `launcher-state.json` and the three log files there.

## 4. Environment handed to the children

| Variable | Set for | Meaning |
|---|---|---|
| `MPT_STUDIO=1`, `MPT_VN_LOCAL=1` | API | Studio mode, as `vn/launch.py` sets today |
| `MPT_STUDIO_TOKEN` | API and web | Random per start (`secrets.token_urlsafe(32)`). Never printed, never in argv, never in the state file |
| `MPT_STUDIO_INSTANCE` | API | Random id per start. The health route should echo it as `instance_id` so the launcher can recognise its own Studio |
| `MPT_API_URL` | web | `http://127.0.0.1:<api-port>`, the proxy target |
| `MPT_VN_PYTHON` | API | Python for speech helpers. `vn/launch.py` passes the interpreter that started it, `studio.bat` and `studio.sh` the one of `.venv` |
| `HOSTNAME=127.0.0.1`, `PORT` | web | Next.js standalone bind address and port |

No `NEXT_PUBLIC_*` variable carries a secret. CORS is not opened: the browser talks to the same origin (the Next.js proxy), so `CORS_ALLOWED_ORIGINS` stays empty.

## 5. Job model and what survives the launcher

- The API owns jobs. Work longer than about 20 s runs as a background job with an id that survives a page reload (see `docs/creative/API_CONTRACT.md`).
- Engine processes are started by the API with `subprocess` and are not in the launcher's process group: the launcher starts uvicorn and Next with `start_new_session=True` (POSIX) or a new process group (Windows).
- Closing the launcher ends the web and API processes. It does not kill engine processes. A render already running keeps going on POSIX because its parent is reparented; on Windows this is **UNVERIFIED** and is a Windows check item.
- If the launcher is killed with SIGKILL, nothing cleans up. The next `stop` or `start` reads the state file and reports stale state; it does not kill anything it cannot verify.
- Two render locks exist today (`WORK/render.lock`, `HOME/render.lock`). That is an existing issue for the Windows GPU owner; the launcher does not change it.

## 6. Module map

Backend (Python):

| Module | Duty |
|---|---|
| `app/asgi.py` | FastAPI app, routers, `/tasks` guard, CORS policy (unchanged default: same origin only) |
| `app/controllers/studio/*` | `/api/v1/studio/*` routers (`system`, `settings`, `media`) and the token check on the proxy |
| `app/studio/*` | Streamlit-free services: `settings/`, `media.py`, `contracts.py`, `errors.py`, `openapi.py` |
| `app/studio/launcher.py` | Launcher (this document) |
| `vn/launch.py` | Starter. Opens the Next.js Studio (`DEFAULT_UI = "next"`); `--legacy` or `MPT_STUDIO_UI=legacy` opens the old UI. When nobody asked for next by name and the launcher answers "not ready" (exit code 3), it says what is missing and opens the old UI |
| `vn/*`, `app/creative/*`, `app/services/*` | Engines, unchanged |

Frontend (`frontend/`):

| Path | Duty |
|---|---|
| `src/app/(studio)/*` | Thin route files |
| `src/app/api/[...path]/route.ts` | Same-origin proxy to FastAPI, adds the token server-side |
| `src/features/*` | Feature components, query hooks, messages |
| `src/components/ui/*`, `src/lib/*`, `src/i18n/*` | Design system, API client, i18n |
| `next.config.ts` | `output: "standalone"`, `NEXT_DIST_DIR` for side-by-side builds |

## 7. Why this shape

- **Next.js standalone plus a BFF proxy plus FastAPI.** The engines are Python and must stay where they are. The proxy keeps the token out of the browser and keeps one origin, so no CORS policy has to be relaxed.
- **Not a static export.** A static export has no server routes, so the token and the proxy would have to live in FastAPI, and the browser would hold the token or call FastAPI cross-origin.
- **Not CORS to FastAPI.** Opening CORS on 8518 would let any local web page call the API. The proxy avoids that.
- **Standalone server, not `next dev`, for normal use.** It needs Node but not `node_modules` at run time, and it starts fast. `--dev` uses `next dev` and `uvicorn --reload`.
- **Standard library launcher.** It runs before dependencies are verified, so it can explain what is missing.

## 8. Trade-offs and known limits

- Two runtimes: Python 3.11+ and Node 20.19+. The launcher reports both; it does not install either.
- Child supervision uses polling (0.5 s). Crash reports are delayed by at most that.
- Windows signal delivery (window close, Ctrl+C with a console) is **UNVERIFIED** until run on Windows.
- The instance-id check falls back to recorded pids until the health route echoes `instance_id`.
- Legacy Streamlit on 8519 does not run the trends timer (only on 8517), by design.
- The Docker images still start the Streamlit UI. Frontend Docker support is not part of this change.

## 9. Packaging

`pyproject.toml` packages `app` and `webui` only. `frontend/` and `node_modules` sit outside those packages, so a wheel or sdist does not carry them. `app/studio/launcher.py` is part of `app` and ships in the wheel.
