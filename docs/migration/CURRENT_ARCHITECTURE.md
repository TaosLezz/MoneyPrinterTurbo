# MoneyPrinterTurbo: current architecture (baseline before the Next.js migration)

Baseline: branch `claude/nextjs-studio`, HEAD `2730dd8`. Read by code inspection; nothing was started. Items marked **unverified** were not traced in code.

## 1. Processes and ports

| Process | Started by | Default address | Purpose |
|---|---|---|---|
| FastAPI backend (uvicorn) | `main.py` (`uvicorn.run`, `config.listen_port`) | `127.0.0.1:<listen_port>`, default `8080` in `config.example.toml`; `/docs` for OpenAPI | Original MPT REST API and task engine |
| Streamlit WebUI (original + Studio) | `webui.sh` / `webui.bat` (`streamlit run ./webui/Main.py`), Docker `CMD` | `127.0.0.1:8501` by default (`MPT_WEBUI_PORT`); scripts scan 8501–8599 if busy; Docker publishes `127.0.0.1:8501` | Full MPT UI (01-A half) and, in unified mode, the Studio pages |
| Vietnamese Studio / Library server | `python -X utf8 -m vn.launch` → `vn.library.server` runs `streamlit run webui/Main.py` | `127.0.0.1:8517` (fixed) | Studio, library, voice tools; reuses a running instance via `/_stcore/health` |
| GPU worker `vn.jobs` (child of the Studio server) | `webui/features/vietnamese.py` `Queue.start` | stdin/stdout pipes, no port | Serial video jobs, warm CUDA session |
| CUDA session `vn.cuda_session` | `vn/jobs.py`, voice preview, voice profile tools | stdin/stdout JSON lines, no port | Voice synthesis, model warm-up |
| Creative build `app.creative` | `webui/features/creative_jobs.py` (`subprocess.Popen`) | no port | Storyboard → MP4 (Blender / motion2d / ffmpeg) |
| Local series `app.creative.local_series`, sitcom `vn.sitcom` | Streamlit page subprocess | no port | Batch episodes |
| Hermes worker `vn/hermes_worker.py` | `vn/producer.py:advice` | stdin/stdout, `HERMES_HOME` temp dir | Advisory brief for the writer |
| Desktop shell | `desktop/backend.py` (starts uvicorn for the API and a local Streamlit app; watches stdin on non-Windows, uses imageio-ffmpeg), `desktop/src-tauri` (Tauri shell), `desktop/ui`, `build-macos.sh` / `build-ubuntu.sh` / `build-windows.ps1` | local | Packaged desktop app. Port selection and Tauri wiring **unverified** beyond the backend file header |
| Docker | `docker-compose.yml`: `127.0.0.1:8501` (Streamlit) and `127.0.0.1:8080` (API); `Dockerfile` `EXPOSE 8501` | container | Release and GPU/Claude compose variants also exist (`docker-compose.*.yml`) |

## 2. Entry points

| Entry | File | What it does |
|---|---|---|
| `main.py` | `main.py` | Starts uvicorn on `config.listen_port` |
| `mpt` console script | `pyproject.toml` `[project.scripts]` → `app.launcher:main` | Packaged launcher (body **unverified**) |
| `cli.py` | `cli.py` | `python cli.py vn …` dispatches straight to `vn.run.main` (local Vietnamese profile, no online provider imports). Other subcommands use the online provider registry (**unverified** list) |
| WebUI | `webui/Main.py` | Streamlit app. Routes: if `MPT_UNIFIED=1` and bind `127.0.0.1` → `webui.features.studio.navigation()`; if `MPT_VN_LOCAL=1` or `?studio=vn` → `vietnamese.render_studio()` only |
| Vietnamese launcher | `vn/launch.py` | Starts or reuses the Studio server on 8517, opens browser (`--no-browser` to skip) |
| Creative CLI | `python -m app.creative` (`app/creative/__main__.py`) | `board.json` or `--request req.json`, `--out`, `--draft`, `--write-only`, `--check`, `--scale`, `--workers` (default 2) |
| Local series | `python -m app.creative.local_series <folder>` | Reads topic on stdin |
| Sitcom | `python -m vn.sitcom` (topic on stdin) or `python -m vn.sitcom speech <folder>` | Sitcom generation |
| VN job worker | `python -m vn.jobs` | Serial jobs; first job in argv, later jobs on stdin |
| CUDA session | `python -m vn.cuda_session` | Reads JSON lines `[name, data, seed]` |
| Library server | `python -m vn.library.server run webui/Main.py …` | Streamlit host for the Studio |
| Hermes worker | `vn/hermes_worker.py` (run with Hermes' own Python) | One conversation, prints `RESULT` |

## 3. Modules and duties

| Area | Module(s) | Duty |
|---|---|---|
| MPT core (original) | `app/` (config, services, tasks, endpoints) | Script, terms, audio, subtitle, video material, tasks (**unverified** list) |
| Studio UI | `webui/features/{studio,vietnamese,library,creative*,local_series,sitcom,voice_*,reference,product_ad,anime}.py` | Streamlit pages (see `docs/migration/parity/studio.md`) |
| Vietnamese engine | `vn/run.py`, `vn/jobs.py`, `vn/cuda_session.py`, `vn/studio.py`, `vn/plan.py`, `vn/writer.py`, `vn/rewrite.py`, `vn/review.py`, `vn/comparison.py`, `vn/continuity.py`, `vn/phones.py`, `vn/verify.py`, `vn/transcribe.py`, `vn/acoustic.py`, `vn/pcm.py`, `vn/speaker.py`, `vn/turbo.py`, `vn/voice.py`, `vn/pronunciation.py`, `vn/footage.py` | Script → B-roll → voice → check → MP4 |
| Vietnamese creative extras | `vn/sitcom*.py`, `vn/anime*.py`, `vn/duel.py`, `vn/five.py`, `vn/cinema.py`, `vn/blender_scene.py`, `vn/product_*.py`, `vn/trends.py`, `vn/trend_audio.py`, `vn/profiles.py`, `vn/reference*.py`, `vn/logic.py`, `vn/direction.py`, `vn/phones.py` | Specialised outputs and tools |
| Hermes / producer | `vn/producer.py`, `vn/hermes_worker.py` | GPU wait, brief, quality memory |
| Library | `vn/library/{store,scan,worker,analyze,records,server}.py` | SQLite index of outputs and B-roll; background scan |
| Creative engine | `app/creative/{contracts,pipeline,studio,render,assets,overlay,local_series,series_art,models}.py`, `planner/`, `director/`, `quality/`, `sound/`, `blender/`, `motion2d/`, `kits/`, `examples/` | Topic → ideas → script → storyboard → render → quality report |
| Storage / paths | `vn/paths.py`, `vn/storage_space.py`, `vn/local_options.py` | Paths from `vn-local.json`, low-space check, option validation |

## 4. Configuration and data locations

| Item | Location | Notes |
|---|---|---|
| MPT config | `config.toml` (from `config.example.toml`) | Holds provider keys. **Not read for this document.** Never commit |
| Studio paths | `storage/vn-local.json` (optional) keys `home`, `source`, `speech`, `history`, `assets` | Defaults under `storage/vn` |
| Studio home (`HOME`) | `storage/vn` (default) | Contains `outputs/`, `work/`, `source/`, `history/`, `assets/` |
| Studio work (`WORK`) | `HOME/work` | Models (`model/voices.json`, `v3turbo/`, `whisper-large-v3-turbo/`, `phone-ipa/`, `f5/`), `web_jobs/`, `runs/`, `profiles/`, `render.lock`, `library.sqlite3` (**unverified** exact location) |
| Studio outputs (`OUTPUT`) | `HOME/outputs/` | `Video-<id>.mp4`, `Sitcom-*.mp4`, `Quang-cao-*.mp4`, `Kiem-anh.mp4` |
| Creative home | `$MPT_CREATIVE_HOME` or `storage/creative` | `videos/`, `frames/`, `clips/`, `models/`, `render.lock` |
| MPT outputs | `storage/` (**unverified** subfolders) | Original pipeline |
| Docs / contracts | `docs/creative/*.md`, `docs/migration/` | |

Environment variables used (verified by grep):
- `MPT_VN_LOCAL=1` enables the Studio pages and library on loopback.
- `MPT_UNIFIED=1` routes Main to the unified Studio navigation (set by `vn/launch.py` when `.venv` exists).
- `MPT_VN_PYTHON` interpreter for speech and Studio subprocesses (defaults to `sys.executable`).
- `MPT_CREATIVE_HOME` moves the creative home.
- `MPT_BLENDER` explicit Blender 4.5 executable (also portable `WORK/blender`, then PATH).
- `MPT_VN_WRITER` (`ollama`, `openai`, `codex`), `MPT_VN_BASE_URL`, `MPT_VN_MODEL`, `MPT_VN_API_KEY`, `MPT_VN_API_CONFIRMED`, `MPT_VN_CODEX_CONFIRMED`.
- `MPT_VN_HERMES`, `MPT_HERMES_PYTHON`, `MPT_VN_BRIEF`.
- `MPT_VN_IDLE_SECONDS` (default 600), `MPT_VN_CACHE`, `MPT_VN_REPORT`.
- `OPENAI_BASE_URL`, `OPENAI_MODEL` (defaults in the API form); `OPENAI_API_KEY` is removed from child environments.
- `LOCALAPPDATA` (Hermes install lookup on Windows).

## 5. Job execution

| Job | Starter | State | Progress | Cancel |
|---|---|---|---|---|
| Studio video (`vn.jobs`) | Streamlit `Queue.start` → Popen | `WORK/web_jobs/<id>.*` | stage labels, fixed % | none in UI |
| Voice preview | `subprocess.run` cuda_session | none | spinner | none |
| Creative build | `creative_jobs.launch` → Popen | `<creative>/videos/<id>/job.json`, `job.log`, `result.json` | real per-shot % | SIGTERM / taskkill |
| Creative topic writing | same, `--request` | same folder | stage lines | "Dừng" |
| Local series / sitcom | Popen from Streamlit | `progress.log` / `story.json` | step text | none |
| Product ad | thread in Streamlit | session memory | frame counter | none |
| Library scan | `vn/library/worker.py` threads | `library.sqlite3` | none | none |

Concurrency rule: GPU work holds `render.lock` (`filelock.FileLock`). Two lock files exist by default: `WORK/render.lock` (Studio) and `<creative home>/render.lock` (creative). They do not exclude each other. **Flagged for decision.**

## 6. Diagram

```mermaid
flowchart LR
  subgraph Browser
    UI[Streamlit pages<br/>webui/features]
  end
  subgraph Streamlit["Streamlit host 127.0.0.1:8517 (vn.library.server)"]
    NAV[webui/Main.py<br/>navigation]
    Q[Queue + library<br/>session-held handles]
  end
  subgraph Workers
    VNJ[vn.jobs serial worker<br/>stdin JSON jobs]
    CUDA[vn.cuda_session<br/>voice / warm model]
    HER[Hermes worker<br/>own Python]
    CRE[app.creative CLI<br/>Blender / ffmpeg]
    SER[local_series / sitcom]
  end
  subgraph Data
    VNH[(storage/vn<br/>outputs, work, web_jobs)]
    CRH[(storage/creative<br/>videos, models)]
    LIB[(library.sqlite3)]
    LOCK1{{WORK/render.lock}}
    LOCK2{{creative render.lock}}
  end
  subgraph MPT["Original MPT API 127.0.0.1:8080"]
    API[main.py FastAPI]
  end
  UI --> NAV --> Q
  Q -->|Popen argv + env| VNJ
  VNJ --> CUDA
  VNJ --> HER
  VNJ --> LOCK1
  Q --> SER
  SER --> CUDA
  UI --> CRE
  CRE --> LOCK2
  VNJ --> VNH
  CRE --> CRH
  Q --> LIB
  UI -.->|future| API
```

## 7. Operational notes
- Logs: `WORK/web_jobs/server.log`, `worker.log`, per-job `.log`; creative `job.log`; sensitive content can include absolute paths, topics and tracebacks.
- Windows-specific: `creationflags` CREATE_NO_WINDOW, `taskkill`, `tasklist`, `LOCALAPPDATA` for Hermes. Other OS paths are not yet covered by tests (**unverified**).
- Low disk warning below a threshold (see parity S-003).
- `frontend/` was not reviewed for this document (**unverified**).
