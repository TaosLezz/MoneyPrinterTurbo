# Studio API contract

Use the relative paths below from the web app. The route tables cover every operation in
[the OpenAPI snapshot](../../frontend/openapi.json), including the separate public API.
FastAPI serves its live schema at `/openapi.json`. A Studio controller that fails to import
is omitted at startup. Inspect `failed_routes` in system health if a group is missing.

## Local access and authentication

The launcher binds Next.js to `127.0.0.1:8517` and FastAPI to `127.0.0.1:8518` by default.
Keep both on loopback. The browser calls the same-origin Next.js proxy at `/api/v1/*`.
It checks Host, Origin and Fetch Metadata (403 `untrusted_origin`). A write without Origin
or Sec-Fetch-Site needs `x-requested-with: studio`. The proxy replaces any incoming
`x-studio-token` with the per-launch token shared by the servers via `MPT_STUDIO_TOKEN`.
Keep it out of the browser, URLs and logs.

The Studio guard accepts a valid launch token. Otherwise it requires a loopback Host or
an entry in `MPT_ALLOWED_HOSTS` (403 `host_refused`). If an API key is configured,
send it once in `x-api-key` (401 on rejection). With a launch token configured and no
API key, direct requests without the token fail with 403 `token_required` except for
system health. Local folder actions can additionally require a loopback client or desktop mode.

## Responses and failures

Studio JSON success returns the model directly. Raise `StudioError(status, code, message, hint)`
for expected failures. The HTTP status matches the JSON status. Branch on `data.code`.
Display the redacted Vietnamese message and optional guidance.

```json
{"status":404,"message":"Không tìm thấy công việc này.","data":{"code":"not_found","hint":""}}
```

Missing resources commonly return 404 `not_found`. A conflicting operation can return
409 `busy`. Missing dependencies use 424 with a specific code. The group notes highlight
additional errors by group. FastAPI request validation uses the app-wide **400** handler
with an array in `data`, even where OpenAPI advertises 422. Domain checks can still
return 422. Handle proxy, authentication and unexpected server failures without assuming
a Studio error body. Never log rejected input or raw responses.

Stored secrets are never returned by settings reads, job logs or normal exports.
Use `set` and `masked` for a secret and `count` and `items` for a list. Redact diagnostics
with `app/studio/redact.py`. The explicit legacy credential download is sensitive.
Only request `format=keys&confirm=true` after separate confirmation. It contains credentials.

## Jobs and scheduling

- A unified `Job.id` has the form `engine:native`. Treat the whole string as opaque.
  Use the native ID in domain routes that take a run, task or local ID. Some domains
  have their own polling model. Follow the returned ID or report URL.
- Keep the ID across reloads. States are `queued`, `running`, `done`, `failed`, `cancelled`
  and `interrupted` (worker lost without a final result). Progress is a measured fraction
  from 0 to 1 or `null`. Show the stage when the fraction is unknown.
- Open the jobs events route as `text/event-stream`. Replace the list on `snapshot`
  (`{"jobs":[...]}`), upsert the full Job on `job` and remove by ID on `removed` (`{"id":"..."}`).
  A keep-alive comment follows 15 seconds of silence. Reconnect for a fresh snapshot.
- Check `can_cancel`, `can_retry` and `can_delete` on each Job. Closing the stream does
  not cancel work. Use the returned Job after cancel or retry. Background runs that
  require secret environment values or stdin cannot be replayed through generic retry.
  Reuse an `idempotency_key` only for the same submission. The background runner
  deduplicates by engine and key.
- `app/studio/heavy.py` coordinates the shared GPU slot with Studio Việt and Creative
  render locks and classic task locks. Contending heavy jobs wait automatically.
  The library indexer yields during heavy work. Classic workers take `heavy.turn()`
  before the task directory lock. Creative background runs default to the GPU slot.
  Studio Việt can defer a start until the slot is available. A queued start and its
  worker share one `vietnamese:<run_id>` Job.
- Studio Việt cancellation stops the deferred start or the verified worker and its
  children. A completed result survives. Refresh on 409 `stop_failed`. Retry creates
  a new video for an eligible failed, cancelled or interrupted request. A paid writer
  requires a fresh submission with consent.

## Paid actions

Show the charge for the current inputs and require explicit consent before submission.
Never automatically resubmit a paid action after a timeout. Look up the existing run first.

1. For classic video, get a quote when required. Pass its `quote_id` to the check and
   generation calls. Resolve blocking problems. Keep the check's top-level `signature`.
2. Send each accepted charge in `consents` as `{id, signature}`. Copy `id` from its
   `flag` and `signature` from that charge. Use the narration consent endpoint for
   narration previews. Always send the signed pair, including for legacy named consents.
3. Identical active video requests can rejoin (`rejoined`). Spent or changed approvals
   require a new check and confirmation. Never reuse a signature after editing inputs.
4. LoomLoom video requires `quote_token`, the quote consent's `signature` and `confirm: true`.
   LoomLoom scripts require `quote_token` and `confirm: true`. One quote funds one run.
   Resume polling the same remote run after interruption. Stopping local tracking
   does not cancel remote work or reverse a charge.
5. Use each other model's explicit fields. Quick creation, paid voice previews and
   comparisons, batches and Creative paid writing use `consent`. Confirm paid continuations
   separately. Studio Việt uses `consents.api` or `consents.codex` for online writing.
   A supplied script skips that writer. Billed settings tests require `confirm_paid`.

## Extending the API

Add a module in `app/controllers/studio/` with `router = new_router("domain")`.
Discovery is automatic. Keep blocking handlers as plain `def`. Declare the response model.
Move long work to `app.studio.background.start` and pass `exclusive="gpu"` for heavy jobs.
Register a Source in `app/studio/engines/`. Use `register_background` for a generic worker
and `makes_video=True` for project outputs. Test offline with a temporary jobs root.

Regenerate from the repository root with the project virtual environment active.
Use the team's isolated environment for development. Run the commands separately on Windows.

```sh
python -m app.studio.openapi frontend/openapi.json
cd frontend
pnpm gen:api
```

Import `components` from `@/lib/api/schema`. Use `api` and `unwrap` from `@/lib/api/client`.
Keep `frontend/src/lib/api/schema.d.ts` generated. Update the tables from OpenAPI and
check controllers for file responses, raw request bodies and domain errors.

## Route reference

Request and response names are OpenAPI component keys. `[]` means an array.
A dash means no body. Query-only rows also have no body. Query names follow `?`. See OpenAPI for required fields,
defaults and bounds. Success is HTTP 200 unless indicated. File and stream rows give
the wire format. Error lists cover common decisions a caller must handle.

### analysis

Use a library video or a sample upload. Poll the run for the report. Errors include 422 `upload_missing` and 409 `pdf_unavailable`.

| Method | Path | Purpose | Request | Response |
|---|---|---|---|---|
| GET | `/api/v1/studio/analysis/history` | Earlier analyses, newest first | – | `AnalysisRun[]` |
| GET | `/api/v1/studio/analysis/options` | Limits, library videos, upload purpose and what this machine can read | – | `AnalysisOptions` |
| POST | `/api/v1/studio/analysis/runs` | Analyse one MP4 from the library or an upload (background run, idempotent) | `AnalysisStart` | `Job` |
| GET | `/api/v1/studio/analysis/runs/{local}` | State of one analysis, and its report once it is done | – | `AnalysisRun` |
| POST | `/api/v1/studio/analysis/runs/{local}/cancel` | Stop the analysis | – | `Job` |
| GET | `/api/v1/studio/analysis/runs/{local}/export/{fmt}` | Export the report as HTML, PDF or JSON | – | `HTML, PDF or JSON` |

### anime

Poll planning and rendering separately. Errors include 422 `brief_invalid`, `shot_invalid`, `scene_invalid` or `consent_required` and 424 `codex_missing`.

| Method | Path | Purpose | Request | Response |
|---|---|---|---|---|
| GET | `/api/v1/studio/anime/duel/history` | Duel animations, newest first | – | `DuelRun[]` |
| GET | `/api/v1/studio/anime/duel/options` | Light choices and what this machine can render | – | `DuelOptions` |
| POST | `/api/v1/studio/anime/duel/render` | Render the duel animation (background run, idempotent) | `DuelStart` | `Job` |
| GET | `/api/v1/studio/anime/duel/runs/{local}` | Read duel progress and the finished film | – | `DuelRun` |
| POST | `/api/v1/studio/anime/duel/runs/{local}/cancel` | Stop the duel render | – | `Job` |
| GET | `/api/v1/studio/anime/history` | Finished and unfinished films, newest first | – | `AnimeRun[]` |
| GET | `/api/v1/studio/anime/options` | Planners, sizes, limits and what this machine can render | – | `AnimeOptions` |
| POST | `/api/v1/studio/anime/plan` | Write three shot prompts from a brief (background run, idempotent) | `app__studio__anime__service__PlanStart` | `Job` |
| GET | `/api/v1/studio/anime/plan/{local}` | State of a planning run and its three shots once written | – | `app__studio__anime__service__PlanResult` |
| POST | `/api/v1/studio/anime/render` | Render one film from three shots on the GPU (background run, idempotent) | `app__studio__anime__service__RenderStart` | `Job` |
| GET | `/api/v1/studio/anime/runs/{local}` | Read shot progress, seed, video and stills | – | `AnimeRun` |
| POST | `/api/v1/studio/anime/runs/{local}/cancel` | Stop the run and everything it started | – | `Job` |
| GET | `/api/v1/studio/anime/scene3d/history` | 3D films, newest first | – | `Scene3DRun[]` |
| GET | `/api/v1/studio/anime/scene3d/options` | Scene choices, Blender and FFmpeg readiness, ChatGPT availability | – | `Scene3DOptions` |
| POST | `/api/v1/studio/anime/scene3d/plan` | Read a scene from the brief (local, at once) or write it with ChatGPT (background run) | `app__studio__anime__scene3d__PlanStart` | `app__studio__anime__scene3d__PlanResult` |
| GET | `/api/v1/studio/anime/scene3d/plan/{local}` | State of a ChatGPT scene run and its plan once written | – | `app__studio__anime__scene3d__PlanResult` |
| POST | `/api/v1/studio/anime/scene3d/render` | Render the 3D bridge film with Blender (background run, idempotent) | `app__studio__anime__scene3d__RenderStart` | `Job` |
| GET | `/api/v1/studio/anime/scene3d/runs/{local}` | Read 3D render progress, plan and video | – | `Scene3DRun` |
| POST | `/api/v1/studio/anime/scene3d/runs/{local}/cancel` | Stop the 3D render and everything it started | – | `Job` |

### batches

Poll batch detail for individual outcomes. Child jobs link to their parent. Errors include 409 `batch_busy`, `wrong_phase`, `wrong_state` or `paid_source` and 422 `consent_required` or `retry_unsupported`.

| Method | Path | Purpose | Request | Response |
|---|---|---|---|---|
| GET | `/api/v1/studio/batches` | Batches, newest first | – | `BatchSummary[]` |
| POST | `/api/v1/studio/batches` | Write ideas for a batch of films from one topic | `BatchIn` | `BatchDetail` |
| POST | `/api/v1/studio/batches/angles` | Different angles for one topic, written by the configured writer (409 when none is ready) | `AnglesIn` | `AnglesOut` |
| GET | `/api/v1/studio/batches/{batch_id}` | One batch, item by item | – | `BatchDetail` |
| POST | `/api/v1/studio/batches/{batch_id}/build` | Build the ideas, one video after another | `BuildIn` | `BatchDetail` |
| POST | `/api/v1/studio/batches/{batch_id}/cancel` | Stop the rest of the batch | – | `BatchDetail` |
| POST | `/api/v1/studio/batches/{batch_id}/items` | Add one more video to the batch | `ItemIn` | `BatchDetail` |
| DELETE | `/api/v1/studio/batches/{batch_id}/items/{n}` | Remove a video not built yet | – | `BatchDetail` |
| PATCH | `/api/v1/studio/batches/{batch_id}/items/{n}` | Change the idea of a video not built yet | `ItemEdit` | `BatchDetail` |
| POST | `/api/v1/studio/batches/{batch_id}/items/{n}/cancel` | Stop one video | – | `BatchDetail` |
| POST | `/api/v1/studio/batches/{batch_id}/items/{n}/retry` | Build again one video that failed | – | `BatchDetail` |

### characters

Preserve the store revision on edits. Errors include 409 `revision_conflict` or `locked`, 422 `too_many_roles` and 424 `audition_unavailable`.

| Method | Path | Purpose | Request | Response |
|---|---|---|---|---|
| GET | `/api/v1/studio/characters` | All characters and the store revision | – | `CastOut` |
| POST | `/api/v1/studio/characters` | Add a character | `CharacterIn` | `201 CharacterOut` |
| POST | `/api/v1/studio/characters/cast` | Cast by rule immediately or start an audition job | `CastIn` | `CastResultOut or CastJobOut` |
| GET | `/api/v1/studio/characters/cast/{job_id}` | Result of an audition job | – | `AuditionStatusOut` |
| DELETE | `/api/v1/studio/characters/{character_id}` | Delete a character (not the built-in cast) | `?revision` | `204 –` |
| PATCH | `/api/v1/studio/characters/{character_id}` | Edit a character | `CharacterPatch` | `CharacterOut` |

### classic

Poll the submitted task through jobs. Cached narration can return immediately with an empty ID. Handle 402 `consent_required` or `consent_stale`, 409 `not_ready` or `not_restorable`, 502 `quote_failed` and 500 `submit_failed`.

| Method | Path | Purpose | Request | Response |
|---|---|---|---|---|
| GET | `/api/v1/studio/classic/catalogue` | List creation options and providers | `?lang` | `app__studio__classic__catalogue__CatalogueOut` |
| POST | `/api/v1/studio/classic/check` | Check readiness and required charges | `ClassicVideoRequest ?lang, quote_id` | `app__studio__classic__admission__CheckOut` |
| POST | `/api/v1/studio/classic/generate` | Submit a classic video | `app__controllers__studio__classic__GenerateIn` | `app__controllers__studio__classic__GenerateOut` |
| POST | `/api/v1/studio/classic/keywords` | Suggest search terms from a script | `KeywordsIn` | `KeywordsOut` |
| POST | `/api/v1/studio/classic/narration` | Start or reuse a narration preview | `NarrationIn` | `NarrationOut` |
| POST | `/api/v1/studio/classic/narration/consents` | List required narration approvals | `NarrationIn` | `ConsentNeeded[]` |
| GET | `/api/v1/studio/classic/narration/{job_id}` | Poll narration and read the audio result | – | `NarrationOut` |
| POST | `/api/v1/studio/classic/narration/{job_id}/cancel` | Stop narration | – | `NarrationOut` |
| POST | `/api/v1/studio/classic/quote` | Fetch the current provider price | `ClassicVideoRequest` | `QuoteOut` |
| GET | `/api/v1/studio/classic/script-prompt/default` | Read the default writing prompt | – | `DefaultPromptOut` |
| POST | `/api/v1/studio/classic/script-prompt/preview` | Preview the filled writing prompt | `ScriptPromptIn` | `ScriptPromptOut` |
| GET | `/api/v1/studio/classic/tasks/{task_id}/restore` | Recover creation inputs from a task | – | `RestoreOut` |
| POST | `/api/v1/studio/classic/voxcpm/transcript` | Transcribe an uploaded VoxCPM sample locally | `VoxcpmTranscriptIn` | `VoxcpmTranscriptOut` |

### create

Check the plan before submitting. Follow the returned job IDs, project or batch. Errors include 400 `invalid` and 409 `not_ready`, `consent_required`, `already_starting` or `idempotency_conflict`.

| Method | Path | Purpose | Request | Response |
|---|---|---|---|---|
| GET | `/api/v1/studio/create/options` | List quick creation styles | – | `StyleOut[]` |
| POST | `/api/v1/studio/create/plan` | Check options and select an engine | `PlanIn` | `PlanOut` |
| POST | `/api/v1/studio/create/quick` | Start the planned video or batch | `QuickIn` | `QuickOut` |

### creative

Follow a topic request, series or film build by name. Errors include 409 `stale_revision`, 422 `storyboard_problems`, `prices_required` or `consent_required` and 502 `starter_unavailable`.

| Method | Path | Purpose | Request | Response |
|---|---|---|---|---|
| GET | `/api/v1/studio/creative/films` | Finished films, newest first | – | `FilmItem[]` |
| POST | `/api/v1/studio/creative/films` | Build a film from a storyboard | `FilmBuildIn` | `BuildStatus` |
| GET | `/api/v1/studio/creative/films/{name}` | One film with its quality report | – | `FilmDetail` |
| GET | `/api/v1/studio/creative/films/{name}/build` | State of the build of a film | – | `BuildStatus` |
| POST | `/api/v1/studio/creative/films/{name}/build/stop` | Stop the build | – | `BuildStatus` |
| GET | `/api/v1/studio/creative/films/{name}/stills/{index}` | Real still of one shot | – | `JPEG` |
| GET | `/api/v1/studio/creative/films/{name}/versions` | Videos written for a film | – | `Version[]` |
| GET | `/api/v1/studio/creative/kits` | Kits present on this machine | – | `KitItem[]` |
| GET | `/api/v1/studio/creative/models` | 3D models in the library | – | `ModelItem[]` |
| POST | `/api/v1/studio/creative/models` | Add a model from an upload | `AddIn` | `ModelItem` |
| GET | `/api/v1/studio/creative/models/guide` | How to add a model | – | `Guide` |
| POST | `/api/v1/studio/creative/models/starter` | Download the starter set (explicit action) | – | `ModelItem[]` |
| GET | `/api/v1/studio/creative/models/trial-options` | Places and times of day for a trial storyboard | – | `TrialOptions` |
| DELETE | `/api/v1/studio/creative/models/{id}` | Delete one model's own files | – | `204 –` |
| POST | `/api/v1/studio/creative/models/{id}/trial` | Write a trial storyboard with one model (no render) | `TrialIn` | `TrialOut` |
| GET | `/api/v1/studio/creative/requests` | Topic requests, newest first | – | `RequestSummary[]` |
| POST | `/api/v1/studio/creative/requests` | Write films from one topic | `RequestIn` | `RequestDetail` |
| GET | `/api/v1/studio/creative/requests/{name}` | One topic request | – | `RequestDetail` |
| POST | `/api/v1/studio/creative/requests/{name}/continue` | Write what is missing after a failure | `ContinueIn or null` | `RequestDetail` |
| GET | `/api/v1/studio/creative/series` | Local series, newest first | – | `SeriesSummary[]` |
| POST | `/api/v1/studio/creative/series` | Start a local series of 5 films | `SeriesStart` | `SeriesDetail` |
| GET | `/api/v1/studio/creative/series/{name}` | One series, episode by episode | – | `SeriesDetail` |
| GET | `/api/v1/studio/creative/storyboards` | Storyboards that can be built | – | `BoardItem[]` |
| GET | `/api/v1/studio/creative/storyboards/{token}` | One storyboard, shot by shot | – | `BoardDetail` |
| PUT | `/api/v1/studio/creative/storyboards/{token}` | Save an edited storyboard as a new version (the original stays) | `EditIn` | `EditResult` |
| GET | `/api/v1/studio/creative/writers` | Who writes the topic, free or paid, and what is missing | – | `app__studio__creative__writers__Readiness` |
| GET | `/api/v1/studio/creative/writers/estimate` | Expected number of writer calls | `?count` | `CallEstimate` |

### jobs

Filter by engine, state or parent. Pass `next_cursor` as the next cursor. Unsupported actions return 409 `not_allowed`. Active work can return 409 `busy`.

| Method | Path | Purpose | Request | Response |
|---|---|---|---|---|
| GET | `/api/v1/studio/jobs` | List jobs, newest first | `?state, engine, parent, search, limit, cursor` | `JobPage` |
| GET | `/api/v1/studio/jobs/events` | Live changes of jobs (server-sent events) | – | `text/event-stream` |
| DELETE | `/api/v1/studio/jobs/{job_id}` | Delete an eligible job and its files | – | `Done` |
| GET | `/api/v1/studio/jobs/{job_id}` | One job | – | `Job` |
| POST | `/api/v1/studio/jobs/{job_id}/cancel` | Request cancellation where supported | – | `Job` |
| GET | `/api/v1/studio/jobs/{job_id}/log` | Last lines of the log, redacted | `?lines` | `LogTail` |
| POST | `/api/v1/studio/jobs/{job_id}/retry` | Retry an eligible job | – | `Job` |

### library

Archive tickets expire after 60 seconds or one use (404 `library_link_expired`). Other errors include 403 `library_local_only`, 409 `library_not_retryable` or `library_paused` and 422 `library_cursor_invalid`.

| Method | Path | Purpose | Request | Response |
|---|---|---|---|---|
| POST | `/api/v1/studio/library/archive` | A one-time link to a ZIP of these items, streamed by the browser | `DownloadIn` | `ArchiveOut` |
| GET | `/api/v1/studio/library/archive/{ticket}` | The ZIP behind a one-time link (60 s, one use) | – | `ZIP` |
| POST | `/api/v1/studio/library/backup` | Save a copy of the library index | – | `BackupOut` |
| GET | `/api/v1/studio/library/compare` | 2 to 4 items side by side | `?ids` | `app__studio__library__models__CompareOut` |
| POST | `/api/v1/studio/library/compare` | Compare selected library items | `LibraryCompareIn` | `app__studio__library__models__CompareOut` |
| POST | `/api/v1/studio/library/download` | Several files as one ZIP, streamed | `DownloadIn` | `ZIP` |
| GET | `/api/v1/studio/library/facets` | Counts for each filter, given the other filters | `?q, kind, tag, tag_mode, topic, voice, source, style, orientation, state, duration_min, duration_max, date_from, date_to` | `Facets` |
| GET | `/api/v1/studio/library/items` | Library items, filtered, sorted and paged | `?sort, limit, cursor, q, kind, tag, tag_mode, topic, voice, source, style, orientation, state, duration_min, duration_max, date_from, date_to` | `ItemPage` |
| GET | `/api/v1/studio/library/items/{asset_id}` | One item with its text, places and exports | – | `ItemDetail` |
| PATCH | `/api/v1/studio/library/items/{asset_id}` | Add or remove tags of an item | `TagPatchIn` | `ItemDetail` |
| GET | `/api/v1/studio/library/items/{asset_id}/report` | Read the asset analysis | – | `LibraryReport` |
| POST | `/api/v1/studio/library/items/{asset_id}/retry` | Analyse the item again | – | `ItemDetail` |
| POST | `/api/v1/studio/library/items/{asset_id}/reveal` | Show the asset in its folder | – | `204 –` |
| GET | `/api/v1/studio/library/overview` | Read library statistics | – | `LibraryOverview` |
| GET | `/api/v1/studio/library/sources` | Folders, worker status and recent problems | – | `SourcesOut` |
| POST | `/api/v1/studio/library/sources` | Add a folder typed on this computer | `SourceIn` | `SourcesOut` |
| DELETE | `/api/v1/studio/library/sources/{source}` | Stop watching a folder and keep its files | – | `SourcesOut` |
| GET | `/api/v1/studio/library/summary` | The four overview numbers | – | `Summary` |
| POST | `/api/v1/studio/library/tags/bulk` | Add or remove the same tags on many items | `BulkTagIn` | `BulkTagOut` |
| POST | `/api/v1/studio/library/worker` | Pause, resume or rescan the background tagger | `WorkerIn` | `SourcesOut` |

### local

Use `run_id` for reports. Repeating the same keyed request returns `replayed: true`. Changed inputs can return 409 `idempotency_conflict`. Other errors include 422 `invalid_request` and 500 `start_failed`.

| Method | Path | Purpose | Request | Response |
|---|---|---|---|---|
| POST | `/api/v1/studio/local/check` | Check an own script and B-roll clips, line by line | `CheckIn` | `app__studio__create__models__CheckOut` |
| GET | `/api/v1/studio/local/options` | What Studio Việt can do on this machine | – | `LocalOptions` |
| GET | `/api/v1/studio/local/runs/{run_id}/report` | Progress, timings and quality report of one run | – | `RunReport` |
| POST | `/api/v1/studio/local/start` | Start one Studio Việt video | `StartIn` | `RunStart` |
| GET | `/api/v1/studio/local/suggestions` | Topic ideas from the B-roll catalogue | – | `SuggestionsOut` |

### loomloom

Poll by run ID. Check `can_resume` before resuming. Errors include 402 `consent_required` or `consent_changed`, 409 `quote_unavailable`, `quote_spent`, `account_changed` or `cannot_resume` and 502 `loomloom_error`.

| Method | Path | Purpose | Request | Response |
|---|---|---|---|---|
| GET | `/api/v1/studio/loomloom/options` | Video models with prices (no charge) | `?refresh` | `LoomVideoOptionsOut` |
| POST | `/api/v1/studio/loomloom/quote` | Quote the clips (no charge) | `LoomVideoQuoteIn` | `LoomVideoQuoteOut` |
| GET | `/api/v1/studio/loomloom/runs` | Recent LoomLoom video runs | – | `LoomVideoRunsOut` |
| POST | `/api/v1/studio/loomloom/runs` | Start a quoted run (charges, once per quote) | `LoomVideoStartIn` | `LoomVideoStartOut` |
| GET | `/api/v1/studio/loomloom/runs/{run_id}` | Read stage, candidates and selected clips | – | `LoomVideoRunOut` |
| POST | `/api/v1/studio/loomloom/runs/{run_id}/cancel` | Stop this run here (the remote run is not cancelled) | – | `LoomVideoRunOut` |
| PUT | `/api/v1/studio/loomloom/runs/{run_id}/choice` | Choose the clips to keep | `LoomVideoChoiceIn` | `LoomVideoRunOut` |
| POST | `/api/v1/studio/loomloom/runs/{run_id}/resume` | Wait for the same remote run again (never charges twice) | – | `LoomVideoStartOut` |

### media

Use the relative `url`, `download` and `poster` from MediaRef. Only allow-listed roots and library IDs are served. Both file GET routes also support HEAD outside OpenAPI. Range requests can return 206 or 416. Conditional reads can return 304. Errors include 400 `media_path_refused`, 415 `media_type_refused` and 422 `no_audio`.

| Method | Path | Purpose | Request | Response |
|---|---|---|---|---|
| GET | `/api/v1/studio/media/library/{asset_id}` | Serve one library asset by its content id | `?download` | `file` |
| GET | `/api/v1/studio/media/peaks/library/{asset_id}` | Waveform peaks of a library asset | `?n` | `number[]` |
| GET | `/api/v1/studio/media/peaks/{root}/{path}` | Waveform peaks, 0 to 1, for drawing | `?n` | `number[]` |
| GET | `/api/v1/studio/media/thumb/library/{asset_id}` | Still image of a library asset | `?w` | `image` |
| GET | `/api/v1/studio/media/thumb/{root}/{path}` | Small still image of a file in an allow-listed folder | `?w` | `image` |
| GET | `/api/v1/studio/media/{root}/{path}` | Serve one file from an allow-listed folder | `?download` | `file` |

### product

Use a product photo upload. Errors include 409 `reuse_other_photo` and 422 `image_invalid` or `style_invalid`.

| Method | Path | Purpose | Request | Response |
|---|---|---|---|---|
| GET | `/api/v1/studio/product/history` | Finished ads, newest first | – | `ProductResult[]` |
| GET | `/api/v1/studio/product/options` | Styles, choices, limits and what this machine can run | – | `ProductOptions` |
| GET | `/api/v1/studio/product/results/{result_id}` | One finished ad with its direction or selection | – | `ProductResult` |
| GET | `/api/v1/studio/product/runs/{local}` | State, stage and frames done of one ad run | – | `Job` |
| POST | `/api/v1/studio/product/runs/{local}/cancel` | Stop the run and everything it started | – | `Job` |
| POST | `/api/v1/studio/product/start` | Make one product ad from an uploaded photo (background run, idempotent) | `ProductStart` | `Job` |

### projects

Use the video job ID. Missing engine detail can be null. Rename changes Studio metadata only. Delete requires the exact ID in `confirm`. Errors include 400 `confirm_required`, 403 `loopback_only`, 409 `busy` or `not_allowed` and 422 `bad_title`.

| Method | Path | Purpose | Request | Response |
|---|---|---|---|---|
| GET | `/api/v1/studio/projects` | Projects, newest first | `?search, engine, state, sort, limit, cursor` | `ProjectPage` |
| DELETE | `/api/v1/studio/projects/{project_id}` | Delete a confirmed project | `?confirm` | `204 –` |
| GET | `/api/v1/studio/projects/{project_id}` | One project | – | `ProjectDetail` |
| PATCH | `/api/v1/studio/projects/{project_id}` | Rename the project title only | `ProjectPatch` | `ProjectDetail` |
| POST | `/api/v1/studio/projects/{project_id}/reveal` | Open the folder on this computer | – | `204 –` |

### scripts

Poll writing jobs separately from saved scripts. Errors include 409 `revision_conflict`, `quote_unavailable` or `account_changed`, 422 `too_many_lines` and 424 `llm_not_ready`.

| Method | Path | Purpose | Request | Response |
|---|---|---|---|---|
| GET | `/api/v1/studio/scripts` | Saved scripts, newest first, with search | `?q, offset, limit` | `ScriptPage` |
| POST | `/api/v1/studio/scripts` | Save a new script | `ScriptSaveIn` | `201 ScriptRecord` |
| POST | `/api/v1/studio/scripts/estimate` | Word count and reading time of a draft | `ScriptBody` | `ScriptStats` |
| POST | `/api/v1/studio/scripts/generate` | Start writing a script with the configured LLM (background, cancellable) | `app__studio__create__models__GenerateIn` | `202 GenerateRun` |
| DELETE | `/api/v1/studio/scripts/generate/{job_id}` | Cancel a script write | – | `GenerateRun` |
| GET | `/api/v1/studio/scripts/generate/{job_id}` | State and result of a script write | – | `GenerateRun` |
| POST | `/api/v1/studio/scripts/import-text` | Plain text → script lines (not saved yet) | `ImportIn` | `ScriptBody` |
| POST | `/api/v1/studio/scripts/loomloom/quote` | Quote a LoomLoom script batch (no charge) | `LoomQuoteIn` | `LoomQuoteOut` |
| POST | `/api/v1/studio/scripts/loomloom/runs` | Run a quoted batch (charges, once per quote) | `LoomRunIn` | `LoomRunOut` |
| DELETE | `/api/v1/studio/scripts/loomloom/runs/{run_id}` | Stop tracking a run here (does not cancel it) | – | `204 –` |
| GET | `/api/v1/studio/scripts/loomloom/runs/{run_id}` | Status and candidates of a run | – | `LoomRunOut` |
| POST | `/api/v1/studio/scripts/loomloom/runs/{run_id}/resume` | Resume checking a paused run | – | `LoomRunOut` |
| GET | `/api/v1/studio/scripts/options` | Writer readiness and the script options | – | `ScriptOptions` |
| GET | `/api/v1/studio/scripts/trash` | Deleted scripts that can be restored | – | `TrashPage` |
| POST | `/api/v1/studio/scripts/trash/{trash_id}/restore` | Restore a deleted script | – | `ScriptRecord` |
| DELETE | `/api/v1/studio/scripts/{script_id}` | Move a script to the trash | – | `204 –` |
| GET | `/api/v1/studio/scripts/{script_id}` | One saved script | – | `ScriptRecord` |
| PUT | `/api/v1/studio/scripts/{script_id}` | Save changes with base_revision | `ScriptSaveIn` | `ScriptRecord` |
| POST | `/api/v1/studio/scripts/{script_id}/duplicate` | Copy a script | – | `201 ScriptRecord` |
| GET | `/api/v1/studio/scripts/{script_id}/export` | Export as txt or json | `?format` | `TXT or JSON` |

### settings

Patch changed fields with the current revision. Use `clear` for explicit removal. Preview imports as raw file bytes. Errors include 409 `key_to_new_host` or `desktop_only`, 413 `file_too_large` and 422 `confirm_required`, `invalid_value` or `bad_file`.

| Method | Path | Purpose | Request | Response |
|---|---|---|---|---|
| GET | `/api/v1/studio/settings` | Read masked values and revision | – | `SettingsOut` |
| PATCH | `/api/v1/studio/settings` | Save selected settings | `PatchIn` | `PatchOut` |
| GET | `/api/v1/studio/settings/backup` | Download settings or confirmed credentials | `?format, confirm` | `JSON file` |
| POST | `/api/v1/studio/settings/backup/apply` | Import selected settings | `BackupApplyIn` | `PatchOut` |
| POST | `/api/v1/studio/settings/backup/creation-params/preview` | Check a creation preset | `raw file` | `PresetPreviewOut` |
| POST | `/api/v1/studio/settings/backup/preview` | Compare imported settings | `raw file` | `BackupPreviewOut` |
| GET | `/api/v1/studio/settings/caches` | List caches and sizes | – | `CachesOut` |
| POST | `/api/v1/studio/settings/caches/{cache}/clear` | Clear confirmed cache entries | `CacheClearIn` | `CacheClearOut` |
| GET | `/api/v1/studio/settings/catalogue` | List settings fields and choices | `?lang` | `app__controllers__studio__settings__CatalogueOut` |
| POST | `/api/v1/studio/settings/checks/{check_id}` | Free connection check of a background-music service (no credits, no music made) | – | `app__controllers__studio__settings__CheckOut` |
| POST | `/api/v1/studio/settings/connection/llm` | Start a billed LLM test with confirm_paid | `ConnectionIn` | `ConnectionOut` |
| GET | `/api/v1/studio/settings/connection/{job_id}` | Poll the connection test | – | `ConnectionOut` |
| POST | `/api/v1/studio/settings/connection/{job_id}/cancel` | Stop the connection test | – | `ConnectionOut` |
| GET | `/api/v1/studio/settings/desktop-storage` | Storage folder of the desktop app (read only outside the desktop app) | – | `DesktopStorageOut` |
| PUT | `/api/v1/studio/settings/desktop-storage` | Save the storage folder of the desktop app (refused while a video runs) | `DesktopStorageIn` | `DesktopStorageOut` |
| POST | `/api/v1/studio/settings/desktop-storage/{action}` | Open or select a storage folder | – | `FolderActionOut` |
| GET | `/api/v1/studio/settings/logins/{provider}` | Read provider login state | – | `LoginStateOut` |
| POST | `/api/v1/studio/settings/logins/{provider}/cancel` | Cancel sign-in | – | `LoginStateOut` |
| POST | `/api/v1/studio/settings/logins/{provider}/disconnect` | Disconnect the account | – | `LoginStateOut` |
| POST | `/api/v1/studio/settings/logins/{provider}/poll` | Poll sign-in | – | `LoginStateOut` |
| POST | `/api/v1/studio/settings/logins/{provider}/start` | Start provider sign-in | `LoginStartIn or null` | `LoginStateOut` |
| GET | `/api/v1/studio/settings/models/{kind}` | List provider models for llm, tts, video or image | `?provider` | `ModelListOut` |
| GET | `/api/v1/studio/settings/studio` | Inspect GPU, Ollama, FFmpeg and Studio Việt folders | – | `StudioStatusOut` |

### sitcom

Poll dialogue and episode jobs separately. Errors include 422 `story_invalid` or `voice_invalid` and 424 `voice_missing`.

| Method | Path | Purpose | Request | Response |
|---|---|---|---|---|
| GET | `/api/v1/studio/sitcom/episodes` | Finished episodes, newest first | – | `EpisodeItem[]` |
| GET | `/api/v1/studio/sitcom/episodes/{episode_id}` | Read dialogue, voices and casting scores | – | `EpisodeDetail` |
| GET | `/api/v1/studio/sitcom/options` | Cast, voices allowed per role, and what this machine can run | – | `SitcomOptions` |
| GET | `/api/v1/studio/sitcom/runs/{local}` | State and stages of one episode run | – | `Job` |
| POST | `/api/v1/studio/sitcom/runs/{local}/cancel` | Stop the run and everything it started | – | `Job` |
| POST | `/api/v1/studio/sitcom/start` | Make one episode (background run, idempotent) | `SitcomStart` | `Job` |
| POST | `/api/v1/studio/sitcom/story` | Write the dialogue only, to read or edit before rendering | `StartStory` | `Job` |
| GET | `/api/v1/studio/sitcom/story/{local}` | State of a dialogue run and its lines once written | – | `StoryResult` |

### songs

Use a listed preset filename. Unknown names return 404 `not_found`.

| Method | Path | Purpose | Request | Response |
|---|---|---|---|---|
| GET | `/api/v1/studio/songs/{name}` | Preview a built-in music track | – | `MP3` |

### system

Read readiness before starting work. The shared access and validation errors apply.

| Method | Path | Purpose | Request | Response |
|---|---|---|---|---|
| GET | `/api/v1/studio/system/capabilities` | What this machine can run, in plain words | `?refresh` | `Capabilities` |
| GET | `/api/v1/studio/system/health` | Backend health | – | `Health` |
| GET | `/api/v1/studio/system/notices` | Low disk space and a newer release | – | `Notices` |
| GET | `/api/v1/studio/system/status` | GPU load, disk space, library and background work | – | `SystemStatus` |

### trends

Poll the trend job after starting a step. Errors include 403 `rights_required`, 409 `not_separated`, `not_evaluated` or `not_saved` and 424 `needs_gpu`.

| Method | Path | Purpose | Request | Response |
|---|---|---|---|---|
| GET | `/api/v1/studio/trends/genres` | Genres a saved voice can be filed under | – | `GenresOut` |
| GET | `/api/v1/studio/trends/jobs/{job_id}` | Status and current step of one trend job | – | `JobRef` |
| GET | `/api/v1/studio/trends/readiness` | Whether this machine can run the GPU steps | – | `ReadyOut` |
| POST | `/api/v1/studio/trends/scan` | Scan YouTube for recap videos with a million views (explicit click) | – | `JobRef` |
| GET | `/api/v1/studio/trends/settings` | Weekly refresh switch | – | `TrendSettingsOut` |
| PUT | `/api/v1/studio/trends/settings` | Turn the weekly refresh on or off | `SettingsIn` | `TrendSettingsOut` |
| GET | `/api/v1/studio/trends/videos` | Scanned videos with their state | `?q` | `VideoPage` |
| GET | `/api/v1/studio/trends/videos/{key}` | Read video status, takes, transcripts and job | – | `VideoDetail` |
| POST | `/api/v1/studio/trends/videos/{key}/enroll` | Save the tested voice for a genre | `EnrollIn` | `JobRef` |
| POST | `/api/v1/studio/trends/videos/{key}/evaluate` | Make three takes and score them | `EvaluateIn` | `JobRef` |
| POST | `/api/v1/studio/trends/videos/{key}/reveal` | Show the folder shared by the takes | – | `204 –` |
| POST | `/api/v1/studio/trends/videos/{key}/separate` | Separate the voice of the first 40 seconds | `SeparateIn` | `JobRef` |
| POST | `/api/v1/studio/trends/videos/{key}/use` | Use the saved voice in a video | – | `UseOut` |

### uploads

Send one multipart field named `file`. Reuse the returned ID only for its purpose. The server checks content and size. Images are limited to 80 million pixels. Subtitles require UTF-8. Unused uploads are eligible for cleanup after 48 hours.

| Purpose | MiB | Extensions |
|---|---:|---|
| `material` | 200 | mp4, mov, webm, mkv, png, jpg, jpeg, webp |
| `voice_reference` | 50 | wav, mp3, m4a, flac, ogg, mp4, mov |
| `voiceover` | 50 | wav, mp3, m4a, flac, ogg |
| `bgm` | 30 | mp3, wav, m4a, flac, ogg |
| `product_photo` | 32 | png, jpg, jpeg, webp, avif, bmp |
| `model_3d` | 100 | glb |
| `sample_video` | 150 | mp4, mov, webm, mkv |
| `subtitle` | 2 | srt, vtt |

Handle 400 `upload_purpose`, 413 `upload_too_large`, 415 `upload_type_refused` or `avif_unsupported`, 422 `upload_empty`, `upload_unreadable` or `image_too_large` and 424 `ffmpeg_missing`.

| Method | Path | Purpose | Request | Response |
|---|---|---|---|---|
| POST | `/api/v1/studio/uploads/{purpose}` | Send one file for a Studio purpose | `multipart Body_studio_upload_create` | `UploadResult` |
| DELETE | `/api/v1/studio/uploads/{upload_id}` | Remove an upload that is no longer needed | – | `204 –` |

### voices

Poll preview IDs or fetch combined comparison results. Errors include 402 `consent_required`, 422 `rights_required`, `bad_sample_range` or `duplicate_voice` and 424 `no_ready_voice`.

| Method | Path | Purpose | Request | Response |
|---|---|---|---|---|
| GET | `/api/v1/studio/voices` | Voices, searched, filtered and paged | `?q, tab, kind, source, state, sort, page, size` | `VoicePage` |
| POST | `/api/v1/studio/voices/compare` | Compare two to four voices on one text | `CompareIn` | `app__controllers__studio__voices__CompareOut` |
| GET | `/api/v1/studio/voices/compare/results` | One result for the jobs of one comparison | `?jobs` | `CompareResultsOut` |
| GET | `/api/v1/studio/voices/prefs` | Favourites and recents | – | `PrefsOut` |
| POST | `/api/v1/studio/voices/preview` | Listen to one voice | `PreviewIn` | `PreviewOut` |
| GET | `/api/v1/studio/voices/previews/{job_id}` | Results of a preview or comparison | – | `PreviewJobOut` |
| GET | `/api/v1/studio/voices/profiles` | Saved voice profiles on this machine | – | `ProfilesOut` |
| POST | `/api/v1/studio/voices/profiles` | Save a voice profile | `ProfileIn` | `201 ProfileOut` |
| POST | `/api/v1/studio/voices/profiles/sample` | Cut a reference sample from an upload | `SampleIn` | `SampleOut` |
| GET | `/api/v1/studio/voices/providers` | Readiness of every cloud voice service | – | `ProvidersOut` |
| GET | `/api/v1/studio/voices/references` | Profiles as audio references | – | `ReferencesOut` |
| POST | `/api/v1/studio/voices/refresh` | Fetch one cloud voice directory now | `RefreshIn` | `RefreshOut` |
| PUT | `/api/v1/studio/voices/{voice_id}/favourite` | Mark or unmark a favourite | `FavouriteIn` | `PrefsOut` |
| POST | `/api/v1/studio/voices/{voice_id}/recent` | Remember that a voice was used | – | `PrefsOut` |

### Public API and health

The existing `/api/v1/videos` workflow stays compatible. Submit the public request model, poll tasks with the returned task ID and use the artifact routes. Keep the public response envelopes and configured `x-api-key` authentication. Public task IDs do not need a Studio engine prefix. Public errors use the existing handlers, including 401 for invalid credentials and 400 for validation. The root ping route is on FastAPI only.

| Method | Path | Purpose | Request | Response |
|---|---|---|---|---|
| POST | `/api/v1/audio` | Generate audio only | `AudioRequest` | `TaskResponse` |
| GET | `/api/v1/download/{file_path}` | Download Video | – | `file` |
| HEAD | `/api/v1/download/{file_path}` | Inspect artifact download metadata | – | `headers` |
| GET | `/api/v1/musics` | Retrieve local BGM files | – | `BgmRetrieveResponse` |
| POST | `/api/v1/musics` | Upload a background music file | `multipart Body_upload_bgm_file_api_v1_musics_post` | `BgmUploadResponse` |
| POST | `/api/v1/scripts` | Create a script for the video | `VideoScriptRequest` | `VideoScriptResponse` |
| POST | `/api/v1/social-metadata` | Generate social publishing metadata | `VideoSocialMetadataRequest` | `VideoSocialMetadataResponse` |
| GET | `/api/v1/stream/{file_path}` | Stream Video | – | `file` |
| HEAD | `/api/v1/stream/{file_path}` | Inspect video stream metadata | – | `headers` |
| POST | `/api/v1/subtitle` | Generate subtitle only | `SubtitleRequest` | `TaskResponse` |
| GET | `/api/v1/tasks` | Get all tasks | `?page, page_size` | `TaskListResponse` |
| DELETE | `/api/v1/tasks/{task_id}` | Delete a generated short video task | – | `TaskDeletionResponse` |
| GET | `/api/v1/tasks/{task_id}` | Query task status | – | `TaskQueryResponse` |
| POST | `/api/v1/terms` | Generate video terms based on the video script | `VideoTermsRequest` | `VideoTermsResponse` |
| GET | `/api/v1/video_materials` | Retrieve local video materials | – | `VideoMaterialRetrieveResponse` |
| POST | `/api/v1/video_materials` | Upload the video material file to the local videos directory | `multipart Body_upload_video_material_file_api_v1_video_materials_post` | `VideoMaterialUploadResponse` |
| POST | `/api/v1/videos` | Generate a short video | `TaskVideoRequest` | `TaskResponse` |
| GET | `/ping` | Check API reachability | – | `string` |
