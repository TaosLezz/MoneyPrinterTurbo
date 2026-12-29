# Studio half: feature parity inventory

Scope: `webui/features/{studio,vietnamese,library,creative,creative_topic,creative_jobs,creative_models,local_series,sitcom,voice_profiles,voice_trends,reference,product_ad,anime}.py`, `vn/`, `app/creative/`, `docs/creative/`, `vn/*.md`.
Baseline: worktree branch `claude/nextjs-studio`, HEAD `2730dd8`. Read-only on source.

Path conventions used below:
- `ROOT` = repository root. `HOME` = `vn/paths.py` value: `storage/vn` unless `storage/vn-local.json` key `home` overrides it.
- `WORK` = `HOME/work`. `OUTPUT` = `HOME/outputs` (Studio MP4s). `JOBS` = `WORK/web_jobs` (job logs).
- Creative home = `$MPT_CREATIVE_HOME`, default `ROOT/storage/creative` (`app/creative/render.py:33`, `assets.py:23`).

Coverage and honesty: every webui Studio file was read in full or by widget grep. The `vn/` pipeline and `app/creative/` (about 22.5k lines) were surveyed by top-level definitions, entry points and file outputs, not read line by line. Anything not traced is marked **unverified**. Nothing here was run.

Counts: about 90 feature rows (IDs S-001 to S-122, with gaps; S-120 to S-122 are process notes), 9 long-running job types (section 2), 4 harness-like mechanisms (section 5).

---

## 1. Feature table

Columns: ID · Area · Feature (what the user does; options and defaults) · Old UI location · Backend (function or argv) · Files (read/written) · Hardware/model needs · Needs new API.

### 1a. Navigation and shell

| ID | Area | Feature | Old UI location | Backend | Files | Hardware / model | Needs new API |
|---|---|---|---|---|---|---|---|
| S-001 | Navigation | Sidebar with 12 pages. Keys and labels: `overview` Tổng quan, `quick` Tạo video nhanh (default), `product` Quảng cáo từ ảnh, `advanced` Tạo video nâng cao, `script` Kịch bản AI, `voice` Studio giọng đọc, `library` Thư viện, `analysis` Phân tích video mẫu, `animation` Hoạt hình, `creative` Phim hoạt hình AI, `tasks` Quản lý tác vụ, `settings` Cài đặt. Unknown `view` falls back to `quick`. | `webui/features/studio.py:21-34, 58-66, 130-139` | none (Streamlit query param `?view=`) | none | none | Route per page; URL query `view` |
| S-002 | Navigation | Forced redirect to Advanced while a task-restore candidate exists in session (`task_restore_candidate_id`); forces engine to "Nguồn và dịch vụ gốc". | `studio.py:62-64, 151-152` | none | session state only | none | Restore-candidate state in API |
| S-003 | Navigation | Low-disk warning banner on every page except Quick (`vn.storage_space.low_space(HOME)`). Caption text says the threshold is 30 GB; threshold value **unverified** in `storage_space.py`. | `studio.py:146-149`; `vietnamese.py:431-435` | `vn/storage_space.py:low_space` | reads disk of HOME | none | `GET /studio/status` (disk) |
| S-004 | Navigation | Sidebar status caption: "Đang tạo MP4" while the GPU queue is busy, otherwise "Máy chủ nội bộ · {port}". | `studio.py:141-145` | `Queue.busy()` | none | none | Queue status endpoint |
| S-005 | Navigation | Advanced page radio "Quy trình dựng": `Studio Việt · B-roll local` (default) or `Nguồn và dịch vụ gốc` (original MPT pipeline, owned by 01-A). | `studio.py:150-163` | `render_studio(unified=True, advanced=True)` | `session_state["studio_engine"]` | none | Pipeline selector |
| S-006 | Navigation | Stale-widget guard: keeps only named draft keys (video_subject, studio_*, vn_base, vn_model, video_script, preview_text, vn_voice_*, vn_keep_*, lib_keep_*). API keys never kept. | `studio.py:71-114` | none | session state | none | Draft persistence rules (do not persist API keys) |
| S-007 | Overview | Four metrics: "Video riêng biệt" (count of `kind=video`), "Bản xuất" (sum `runs`), "Tài nguyên khác", "Đợi phân tích" (count `state=pending`). | `studio.py:200-209` | `q.library.store.rows()` | `HOME/work/library.sqlite3` (see 1 library note) | none | `GET /library/summary` |
| S-008 | Overview | GPU card: `nvidia-smi --query-gpu=name,utilization.gpu,memory.used,memory.total --format=csv,noheader,nounits`, timeout 4 s. If absent: "Chưa đọc được số liệu GPU". Refresh button "Cập nhật số liệu" (no-op rerun). | `studio.py:213-236` | `subprocess.check_output(nvidia-smi …)` | none | NVIDIA optional | `GET /system/gpu` (must tolerate no NVIDIA) |
| S-009 | Overview | Disk cards for the anchors of HOME and ROOT (free GB and used %). | `studio.py:229-235` | `shutil.disk_usage` | none | none | `GET /system/disk` |
| S-010 | Overview | "Kho nội dung" table: rows from `vn/library/store.py:KINDS` (video, clip, image, speech, audio, script, sub, report) with counts. | `studio.py:237-242` | `KINDS` dict | library DB | none | Library summary endpoint |
| S-011 | Overview | "Video mới nhất": up to 3 newest `kind=video` rows, preview card, title, "Xem chi tiết" → opens Library item (`lib_history=[id]`). | `studio.py:243-255, 258-260` | `library.preview` | library DB | none | Library item route |
| S-012 | Tasks | "Tạo nhanh" table of `web_jobs/20*.log` (newest first): Mã lượt (log stem), Chủ đề (from `*.library.json` `topic`), Trạng thái (Hoàn tất / Lỗi / Chưa có kết quả), Giây (`*.done.json` `seconds`). "Làm mới danh sách" button. "Theo dõi tiến độ" when a job is busy. | `studio.py:263-282, 389-395` | `local_tasks(q)` | `JOBS/*.log`, `*.done.json`, `*.library.json` | none | `GET /jobs/local` |
| S-013 | Tasks | "Tạo nâng cao" panel (task manager of original MPT). | `studio.py:394-395` | `webui.features.tasks.panel` (01-A) | 01-A | 01-A | 01-A |
| S-014 | Settings | Studio section: opens original settings dialog; static text "Tạo nhanh dùng Ollama với Qwen 3.5 hoặc API tương thích OpenAI"; readiness lines: VieNeu V3 Turbo ("Sẵn sàng" or "Thiếu trọng số"), `Whisper Large V3 Turbo` and `Âm vị` folder present or "Chưa tìm thấy" (folders `whisper-large-v3-turbo`, `phone-ipa` under WORK); paths text (Video, Mô hình, Mã nguồn); caption that NVENC is auto in Quick. Plus library `manage()` panel. | `studio.py:396-442` | `vn.studio.turbo_ready`, `library.manage` | WORK folders | VieNeu weights | `GET /studio/readiness`; `GET /system/paths` |

### 1b. Quick and advanced video (vn Studio)

Quick = `render_studio(unified=True)`; Advanced = `render_studio(unified=True, advanced=True)`. Advanced differs only by (a) the topic-suggestion expander and (b) the local-controls expander open by default and the info caption hidden.

| ID | Area | Feature | Old UI location | Backend | Files | Hardware / model | Needs new API |
|---|---|---|---|---|---|---|---|
| S-020 | Quick create | Writer source selectbox `vn_keep_writer`: `Ollama · Qwen 3.5 (local)` (default), `OpenAI / API tương thích ChatGPT`, `Codex CLI`. Disabled while busy. | `vietnamese.py:479-483` | env `MPT_VN_WRITER` = `ollama` / `openai` / `codex` (`Queue.start`) | none | Ollama with Qwen 3.5 (local) | `POST /vn/jobs` with `writer` |
| S-021 | Quick create | API branch: Base URL (default env `OPENAI_BASE_URL` or `https://api.openai.com/v1`), Model (default env `OPENAI_MODEL` or `gpt-4.1-mini`), API key (password, not persisted), consent checkbox "Tôi đồng ý gửi nội dung đến Base URL đã chọn… (tối đa 3 yêu cầu mỗi video)". Key is passed only in env `MPT_VN_API_KEY` for the child. Empty key allowed for private servers. Submit needs model and consent. | `vietnamese.py:485-505, 598-607` | env `MPT_VN_BASE_URL`, `MPT_VN_MODEL`, `MPT_VN_API_KEY`, `MPT_VN_API_CONFIRMED=1` | none | Paid API (user accepts cost) | `POST /vn/jobs` with `writer.api` + consent; key must go to server only |
| S-022 | Quick create | Hermes checkbox "Hermes Agent · Điều phối GPU và học từ kết quả kiểm tra" (`vn_keep_hermes`, default off). Sets `MPT_VN_HERMES=1`, `MPT_VN_IDLE_SECONDS=0`. Only when not using a fixed script. Waits up to 30 min for the GPU. | `vietnamese.py:506-512` | env `MPT_VN_HERMES`; see section 5 | `WORK/web_jobs/<id>.hermes.json` | Ollama Qwen 3.5 + Hermes Python (`MPT_HERMES_PYTHON` or `%LOCALAPPDATA%\hermes`) | `POST /vn/jobs` with `hermes` |
| S-023 | Quick create | Codex CLI consent checkbox "Dùng tài khoản Codex CLI…" (`vn_codex_consent`). Without consent: warning, no start. Sets `MPT_VN_WRITER=codex`, `MPT_VN_CODEX_CONFIRMED=1`, idle 0. | `vietnamese.py:513-518, 608-610` | env `MPT_VN_WRITER=codex` | none | Codex CLI account | `POST /vn/jobs` with `writer.codex` + consent |
| S-024 | Advanced | Expander "Gợi ý chủ đề từ kho B-roll local": selectbox of `suggestions(texts)` from `vn/plan.py:catalog(verify=False)`, shown as "topic · N clip"; button "Dùng chủ đề này" writes into the topic. Shown only when advanced. Errors show "Chưa đọc được danh mục B-roll local." | `vietnamese.py:519-530` | `vn.plan.catalog`, `vn.plan.suggestions` | reads B-roll catalog under HOME/source (unverified path) | B-roll folder | `GET /vn/topic-suggestions` |
| S-025 | Quick create | Topic textarea "Chủ đề video", max 200 chars, height 104, placeholder "Ví dụ: Robot hút bụi tìm đường thế nào?". Whitespace collapsed on submit. | `vietnamese.py:531-536, 584` | argv `--topic` | none | none | `POST /vn/jobs` |
| S-026 | Quick create | Style radio `vn_keep_style`: `Tiêu chuẩn` (default) or `Review phim`. Review sets `--review` (nhịp B, pre-read contradiction fix, rhythm-based take selection); 30-second Review uses 110–130 words. | `vietnamese.py:537-543, 617` | argv `--review` | none | none | `POST /vn/jobs` with `style` |
| S-027 | Quick create | Voice selectbox `vn_voice_<style>`, options (key → label): VieNeu presets `Ly`, `Ngoc`, `Doan`, `Binh`, `Tuyen`, `Vinh` (labels from `WORK/model/voices.json` `presets[*].description`); `v3:Quỳnh Anh`, `v3:Ngọc Linh`, `v3:Trúc Ly` (and any further keys in `TURBO_VOICES`, `vn/studio.py:18-24`) when `turbo_ready()`; every profile from `vn/profiles.labels()`; `trending` ("Auto Trending · Chọn theo chủ đề"). Default: `default_voice(review, labels)` = `v3:Quỳnh Anh` for Review when available, else `Ly`. | `vietnamese.py:467-475, 545-551` | argv `--voice <key>` | `WORK/model/voices.json`, `WORK/profiles/*/profile.json` (see S-050) | VieNeu weights; V3 Turbo weights for `v3:` | `GET /vn/voices` |
| S-028 | Quick create | "trending" voice resolves via `vn.trends.recommend(topic, labels)`, fallback to default; caption "Đã chọn … · Ưu tiên hồ sơ đã duyệt theo thể loại". | `vietnamese.py:552-554` | `vn.trends.recommend` | `trends` index (see S-070s) | none | `GET /vn/voices/recommend?topic=` |
| S-029 | Quick create | Voice-profile captions: "Khóa theo giọng mẫu…"; F5 license notice "F5 Vietnamese ViVoice · CC BY-NC-SA 4.0 · Phi thương mại." shown for `f5:` voices. | `vietnamese.py:555-558` | none | none | F5 weights for `f5:` | none |
| S-030 | Quick create | Duration selectbox `vn_keep_length`: `range(10, 61, 5)` shown as "N giây"; default index 2 = **20 seconds**. Lines = seconds // 5 (one per 5-second scene). | `vietnamese.py:559-564` | argv `--seconds N` | none | none | `POST /vn/jobs` with `seconds` (10–60 step 5) |
| S-031 | Quick create | Checkbox "Tạo mới, không dùng cache" (`vn_keep_fresh`, default off). Creates `WORK/runs/<id>` (must not exist), env `MPT_VN_CACHE`, `MPT_VN_IDLE_SECONDS=0`, drops `MPT_VN_BRIEF`. Regenerates script, voice, checks and video; models and B-roll still used. | `vietnamese.py:565-568, 113-118` | env `MPT_VN_CACHE` | `WORK/runs/<id>/` | none | `POST /vn/jobs` with `fresh` |
| S-032 | Script | Script-mode radio `studio_script_mode`: `AI viết theo chủ đề` (default) or `Dùng kịch bản có sẵn`. Second mode shows textarea `video_script` (height 190, help "Dùng chung với Kịch bản AI và trình dựng gốc"); needs exactly seconds//5 non-empty lines, each ≤320 chars; script is then not sent to any writer. | `vietnamese.py:369-380`; `vn/local_options.py:manual_story` | argv `--story <JOBS>/<id>.input.json` (dict `title`, `scenes[{label,visual,narration}]`) | writes `WORK/web_jobs/<id>.input.json` | none | `POST /vn/jobs` with `script` |
| S-033 | B-roll | Source selectbox `studio_source`: `Kho local · Tự chọn theo nội dung` (default; the pipeline chooses clips) or `Thư viện local · Chọn theo thứ tự` (multiselect of exactly seconds//5 library clips in play order, label "title · Ns · id6"; preview cards "Cảnh i"). Only library rows with `kind=clip` and `online`. | `vietnamese.py:381-406` | `options.clips` = list of 64-hex digests, validated by `local_options.validate` and `selected_clips()` | library DB (`store.file(key)`) | B-roll on disk | `POST /vn/jobs` with `clips[]`; `GET /library/clips` |
| S-034 | Render | Checkbox "Chuyển cảnh mượt" (`studio_dissolve`, default on) → `options.dissolve`. | `vietnamese.py:407` | `options.dissolve` | none | none | `POST /vn/jobs` `options.dissolve` |
| S-035 | Render | Checkbox "Hiện phụ đề trên video" (`studio_captions`, default on) → `options.captions`. | `vietnamese.py:408` | `options.captions` | none | none | `options.captions` |
| S-036 | Render | Slider "Âm lượng nhạc nền (%)", 0–40, default **21** (`studio_music`) → `options.music`. | `vietnamese.py:409` | `options.music` | none | none | `options.music` |
| S-037 | Render | Submit button "Tạo video MP4" (primary) / "Đang tạo video…" while busy. Validation messages: missing clips, empty script, missing topic, API model/consent, Codex consent. | `vietnamese.py:577-612` | `Queue.start(...)` | none | none | `POST /vn/jobs` (validation errors as 422 with same Vietnamese text) |
| S-038 | Render | Job progress card: stage label + elapsed `mm:ss` from log `STEP` lines (table in section 2); caption "topic · voice label · N giây · Review phim B". | `vietnamese.py:636-651` | reads `JOBS/<id>.log` | log | none | `GET /vn/jobs/{id}` (stage, elapsed) |
| S-039 | Render | Failure card "Chưa tạo được video…" + expander "Chi tiết lỗi" with the last 1600 characters of the log. | `vietnamese.py:652-656` | log tail | log | none | job detail endpoint, redacted (see section 2) |
| S-040 | Render | Success card "Đã xuất MP4 và kiểm tra đồng bộ âm thanh." + caption listing rewritten sentences (`original` rows), warnings for "Cần nghe lại" lines in the log, "Đã lưu trên máy" and the absolute output path (`st.code`). | `vietnamese.py:658-681` | `qc.json`, log | `OUTPUT/Video-<id>.mp4` | none | `GET /vn/jobs/{id}/result` |
| S-041 | Render | Right column: video player of the job result, else most recent `OUTPUT/Video-*.mp4`, else sample `OUTPUT/JuniorAI-01.mp4` ("VIDEO MẪU / JUNIOR AI"). Title labels "VIDEO VỪA TẠO" / "VIDEO GẦN NHẤT". Download "Tải MP4" for `Video-*` only (`st.download_button`). | `vietnamese.py:682-713` | none | `OUTPUT/*.mp4` | none | `GET /vn/outputs/{name}` (stream), `GET /vn/outputs` |
| S-042 | Render | Expander "Đề cương Hermes và bộ nhớ chất lượng": brief text and metrics (videos, flags, endings, repeats, scene repeats). | `vietnamese.py:629-635` | `<id>.hermes.json` | log sidecar | Hermes | `GET /vn/jobs/{id}/hermes` |
| S-043 | Render | Expander "Rà soát kịch bản · N câu đã sửa trước khi đọc": before/after per contradiction fix (review-mode rows). | `vietnamese.py:258-270` | `qc.json[0].logic.edits` | `<id>.qc.json` | none | `GET /vn/jobs/{id}/qc` |
| S-044 | Render | Expander "Đối chiếu lời đọc · X/Y câu khớp chữ": per line status (Khớp / Cần nghe lại), similarity score of voice, "Đã tự viết lại", take selection, join measurements (semitones, dB, rate), rhythm score and misplaced pauses, phonetic flags, Whisper vs secondary recognition, differences. | `vietnamese.py:273-364` | `qc.json` rows | `<id>.qc.json` | Whisper (`whisper-large-v3-turbo`), phone model | `GET /vn/jobs/{id}/qc` |
| S-045 | Render | Expander "Thời gian xử lý · N giây": per-stage table (14 labels) from `TIME`/`STAGE` lines; caption on phone-ID time. | `vietnamese.py:200-255` | `<id>.log` | log | none | `GET /vn/jobs/{id}/timings` |
| S-046 | Layout | Tab radio "Tạo video" / "Thư viện" shown only when the library exists and the page is not unified (`vn_page`). | `vietnamese.py:437-451` | `render_library(q)` | library | none | route |
| S-047 | Layout | Reference analysis block (`render_reference`) only in non-unified local page on loopback. | `vietnamese.py:456-461` | `webui.features.reference.render_reference` | `OUTPUT`, `JOBS` | ffmpeg | `POST /analysis` (see S-100) |
| S-048 | Layout | Missing VieNeu voice file: warning "Chưa tìm thấy bộ giọng VieNeu. Xem vn/HUONG-DAN.md…"; page stops. | `vietnamese.py:462-465` | reads `WORK/model/voices.json` | WORK | VieNeu presets | `GET /vn/status` |

### 1c. Voice Studio (page `voice`)

| ID | Area | Feature | Old UI location | Backend | Files | Hardware / model | Needs new API |
|---|---|---|---|---|---|---|---|
| S-050 | Voice | Preview voice selectbox "Giọng Việt trên máy" (key `preview_voice`): VieNeu presets limited to `Ly, Ngoc, Doan, Binh, Tuyen, Vinh`, plus `TURBO_VOICES` when `turbo_ready()`. Button "Dùng giọng này trong bản dựng" writes `vn_voice_<style>` and selects Studio engine. | `studio.py:285-305, 302` | `use_voice(speaker)` | session | VieNeu | `GET /vn/voices` |
| S-051 | Voice | Textarea "Lời đọc thử", max 200 chars, default sentence "Bạn có biết vì sao bầu trời đêm lại có nhiều ngôi sao đến vậy?". | `studio.py:303-306` | none | session | none | request body `text` (≤200) |
| S-052 | Voice | Button "Tạo giọng nghe thử" (primary; disabled while busy or empty text). Runs `vn.cuda_session` (argv `-X utf8 -m vn.cuda_session`, stdin JSON `["voice", [[text, dest, speaker]], 204]`, timeout 150 s) under `render.lock` (timeout 0), library priority, and `q.lock`. Result WAV kept in session only; player "st.audio" and download "Tải WAV" as `giong-doc.wav`. Errors: "GPU đang phục vụ lượt xuất khác." / "Không tạo được giọng. Kiểm tra CUDA và mô hình giọng trên máy." | `studio.py:307-354` | `subprocess.run([MPT_VN_PYTHON or python, -X, utf8, -m, vn.cuda_session], …)` | temp dir under WORK; `WORK/render.lock` | CUDA, VieNeu | `POST /vn/voice-preview` (returns WAV or job id) |
| S-053 | Voice | Voice profile upload expander "Thêm giọng từ âm thanh hoặc video": file types WAV, MP3, M4A, FLAC, MP4, MOV; at least 3 s of clear speech; name (≤48), transcript "Chép đúng lời trong đoạn mẫu" (≤600), rights checkbox "Tôi có quyền sử dụng giọng này làm mẫu." required before "Lưu hồ sơ". Saved to a profile folder with the audio and `profile.json`. | `voice_profiles.py:36-62` | `vn.profiles.save(audio, name, transcript)`; `vn.profiles.normalize` | `WORK/profiles/<id>/` (see section 3) | ffmpeg for media, Whisper for check (unverified) | `POST /voices/profiles` (multipart) |
| S-054 | Voice | Profile selectbox "Hồ sơ trên máy" (key `voice_reference`) with a player; error "Không xác thực được hồ sơ. Hãy lưu lại giọng mẫu." when fingerprint mismatch. | `voice_profiles.py:64-75` | `vn.profiles.load` | profile folder | none | `GET /voices/profiles`, `GET /voices/profiles/{id}` |
| S-055 | Voice | A/B compare: textarea "Câu so sánh A/B" (default "Vì sao phải kiểm tra trụ sau mưa? Trận mưa lớn vừa rồi đã tạnh hẳn."); button "Nghe so sánh A/B"; for each engine in `profiles.ENGINES` (keys listed in `vn/profiles.py`, unverified list) it waits `wait_gpu(60)`, renders a preview, shows audio, then "Dùng <engine>" applies it as voice. | `voice_profiles.py:76-104` | `profiles.preview`/`preview(prefix+key, text)`; `vn.producer.wait_gpu` | temp WAVs | CUDA, engines | `POST /voices/ab` |
| S-056 | Voice trends | Scan button: discovers YouTube review videos with ≥1 M views in 30 days (`vn.trends.discover`). Info text "Quét YouTube…". Warning "Không cập nhật được. Giữ kết quả lần quét trước." on failure. | `voice_trends.py:19-37` | `vn.trends.discover`, `youtube()` | trends index (section 3) | network to YouTube | `POST /trends/scan` (requires network; see harness) |
| S-057 | Voice trends | Reference selectbox, ordered by "already analysed first"; link button "Xem trên YouTube". Expander "Chi tiết ba lượt đọc và nhịp giọng" with three take players. | `voice_trends.py:41-63` | `vn.trends.folder`, `result.json` | `WORK/trends/<key>/` (unverified) | none | `GET /trends`, `GET /trends/{key}` |
| S-058 | Voice trends | Expander "Tách giọng, thử A/B và lưu hồ sơ": rights checkbox, button "Tách nhạc 40 giây đầu" (first 40 s, `trends.separate(key)`), isolated vocal player; sample prompt textarea (≤400; blank → Whisper transcribes), target text textarea (≤400), button "Tạo 3 lượt F5 và chấm điểm" (`trends.invoke`/F5 three takes, scored), genre selectbox "Thể loại ưu tiên" (default `trends.category(title)`), button "Lưu giọng đã thử cho Auto Trending", button "Dùng giọng đã lưu" (`use_voice`). All GPU work under `render.lock` with library priority. | `voice_trends.py:65-103` | `vn.trends.separate`, `vn.trends.invoke`, `vn.trends.save` | trends folder, `WORK/render.lock` | F5, separator model (unverified), Whisper, CUDA | `POST /trends/{key}/separate`, `…/takes`, `…/save` |

### 1d. Script writing

| ID | Area | Feature | Old UI location | Backend | Files | Hardware / model | Needs new API |
|---|---|---|---|---|---|---|---|
| S-060 | Script | Page "Kịch bản AI" (original MPT script widgets from `script()` callback, owned by 01-A) plus button "Dùng kịch bản để dựng video" → sets `studio_engine` to Studio and `studio_script_mode` to "Dùng kịch bản có sẵn" if `video_script` non-empty, else "AI viết theo chủ đề"; navigates to advanced. | `studio.py:357-367, 41-48` | `use_local_script()` | session | none | route |
| S-061 | Script | Writer backends (argv unchanged, selected by env): Ollama Qwen 3.5 (`MPT_VN_WRITER=ollama`, model name from `vn/writer.py` (unverified default)), OpenAI-compatible (`MPT_VN_WRITER=openai`, `MPT_VN_BASE_URL`, `MPT_VN_MODEL`), Codex (`MPT_VN_WRITER=codex`). Roles: writer, critic, Hermes brief. | `vietnamese.py:479-518`; `vn/writer.py`, `vn/plan.py` | `vn.writer`, `vn.plan`, `vn.rewrite` | none | Ollama / network | `POST /vn/jobs` |
| S-062 | Script | Local series script writer for the 5-episode batch: `app/creative/local_series.py:plan()` uses role `writer` through `planner.llm` (provider from `config.toml` `creative_models`; not read here). | `local_series.py` (webui) | `app.creative.local_series plan` | `<series>/<i>/story.json` | Ollama default (unverified) | `POST /series` |
| S-063 | Script | Creative topic writer (role set `researcher`, `ideas`, `writer`, `critic`, `director`; `app/creative/planner/llm.py:ROLES`). Shows missing key or model; checkbox "Tôi đồng ý dùng dịch vụ này cho lượt viết này" for paid providers; "Dừng khi ước tính tới (USD), 0 là không giới hạn" (default 0 = no limit, step 0.5); per-provider prices in USD per million tokens (input and output). "Viết tiếp phần còn thiếu" retry. | `creative_topic.py:26-63, 89-166` | `creative_jobs.launch` → `python -X utf8 -m app.creative --request <file> --out <folder> [--write-only]` | `<creative>/videos/<folder>/job.json`, `job.log`, `result.json`, `errors.json` | LLM provider (local or paid) | `POST /creative/requests`, `GET /creative/requests/{id}` |
| S-064 | Script | Budget guard: `llm.guard` refuses paid providers unless `allow_paid_api`; `budget_usd` requires `prices` entry for the model. Messages reference `creative_models.<role>` settings. | `app/creative/planner/llm.py:138-160` | `CostGuardError` | none | none | Surface as typed error |

### 1e. Voices (engine detail)

| ID | Area | Feature | Old UI location | Backend | Files | Hardware / model | Needs new API |
|---|---|---|---|---|---|---|---|
| S-065 | Voices | VieNeu presets (6): `Ly, Ngoc, Doan, Binh, Tuyen, Vinh`. Default `Ly`. | `vietnamese.py:467-470`; `vn/studio.py:25-28` | `vn/run.py` argv `--voice` choices from presets | `WORK/model/voices.json` | VieNeu weights | `GET /vn/voices` |
| S-066 | Voices | V3 Turbo voices (`v3:` prefix; default for Review = `v3:Quỳnh Anh`). Available only when `turbo_ready()` (`vn/studio.py:31`, checks for weight files under WORK). | `vn/studio.py:18-34` | `vn.studio` | `WORK/v3turbo/…` (path under WORK) | V3 Turbo GGUF | same |
| S-067 | Voices | F5 Vietnamese (`f5:` prefix) and profile voices (`profile_id`). Non-commercial licence notice. | `vietnamese.py:555-558`; `vn/profiles.py` | `vn/five.py`, `vn/profiles.py` | `WORK/...` | F5 weights | same |

### 1f. Creative engine (topic → ideas → scripts → storyboards → render → quality)

| ID | Area | Feature | Old UI location | Backend | Files | Hardware / model | Needs new API |
|---|---|---|---|---|---|---|---|
| S-070 | Creative | Page "Phim hoạt hình AI" (`creative`): storyboard selectbox `creative_board` (newest made storyboards `<creative>/videos/*/directed.json` first, then bundled examples under `app/creative/examples`, "ocean" first). Broken files skipped. | `creative.py:26-43, 95-108` | `creative.boards()` | `directed.json` | none | `GET /creative/storyboards` |
| S-071 | Creative | Toggle "Bản nháp nửa cỡ, nhanh hơn" (default on) → `quality=preview`, scale 50. | `creative.py:115` | `pipeline.build(scale=50, quality="preview")` | none | none | `POST /creative/builds` `draft` |
| S-072 | Creative | Button "Dựng video" (disabled while busy or storyboard has problems, which are listed). Starts `python -X utf8 -m app.creative <board.json> --out <folder> [--draft]`. | `creative.py:116-131`; `creative_jobs.py:47-56` | `creative_jobs.launch` | `<creative>/videos/<id>/job.json` (pid), `job.log` | Blender 4.5 or motion2d/ffmpeg | `POST /creative/builds` |
| S-073 | Creative | Progress panel: "Đang …" + last stage line mapped to labels (research "Tìm hiểu chủ đề", ideas "Tìm ý tưởng", script "Viết kịch bản", storyboard "Chia cảnh và đọc thử lời", sound "Âm thanh", shots "Dựng hình", join "Ghép video", review "Kiểm tra chất lượng", done "Xong"), each with percentage; 3-second auto refresh; button "Dừng" (SIGTERM / taskkill on Windows). | `creative_jobs.py:27-106` | `running`, `stop`, `progress`, `_follow` fragment | `job.log` lines like `shots 43%` | none | `GET /creative/builds/{id}` (SSE or poll), `POST …/stop` |
| S-074 | Creative | Storyboard "Các cảnh" table (`st.dataframe`), "Số liệu và nguồn" expander (warning when facts are AI memory with no opened source). | `creative.py:139-157` | `Storyboard`, `Fact`, `Source` | `directed.json`, `result.json` | none | `GET /creative/storyboards/{id}` |
| S-075 | Creative | Quality panel: "Đã đo kỹ thuật, chưa có người xem và chấm" when no reviewer frames; table of scores; expander "Lỗi đã ghi nhận (N)" with findings. | `creative.py:72-92` | `QualityReport` | `<video>/review/*.json` (unverified filename) | ffmpeg, numpy | `GET /creative/quality/{id}` |
| S-076 | Creative | Panel "Kit hình đang có" (available motion kits). | `creative.py:159-161` | `app.creative.kits` | `app/creative/kits` | none | `GET /creative/kits` |

### 1g. 3D and motion models

| ID | Area | Feature | Old UI location | Backend | Files | Hardware / model | Needs new API |
|---|---|---|---|---|---|---|---|
| S-080 | 3D models | Expander "Thư viện mẫu 3D (N)". Tab "Thêm mẫu": `.glb` upload (type glb), name (default from file stem), licence, author, source path, height; "Thêm vào thư viện" (disabled without file); errors from `inspect`. Tab "Dùng mẫu": list table; "Tải 4 khủng long miễn phí (1,4 MB)" starter button when empty. | `creative_models.py:37-95` | `app.creative.models.add`, `starter`, `inspect` | `HOME/models/<id>/model.json` plus `.glb` (`HOME` = creative home) | none | `POST /creative/models` (multipart), `GET /creative/models`, `POST /creative/models/starter` |
| S-081 | 3D models | Blender 4.5 locate: `MPT_BLENDER`, portable `storage/vn/work/blender/` (`blender.exe` on Windows), then PATH. Error "Blender 4.5 not found. Set MPT_BLENDER to its executable." | `app/creative/render.py:63-76`; `vn/cinema.py:10-12` | `render.blender()` | none | Blender 4.5 LTS | `GET /system/tools` |

### 1h. Sitcom, series and batch

| ID | Area | Feature | Old UI location | Backend | Files | Hardware / model | Needs new API |
|---|---|---|---|---|---|---|---|
| S-090 | Batch | "Loạt 5 phim ngắn · Local": topic ≤100 chars (placeholder "Bí ẩn đại dương"); button "Tạo 5 phim local". Runs `python -B -X utf8 -u -m app.creative.local_series <folder>` with topic on stdin. Output lines "Viết i", "Thử giọng i", "Dựng phim i", "Xong tập i" are shown and copied to `progress.log`. Ocean topic uses five illustrated scenes; other topics use typography. Folder `videos/series-<uuid4hex>`. Result players and download per episode (selectbox `key`). | `webui/features/local_series.py:1-107`; `app/creative/local_series.py` | `subprocess.Popen` (stdin topic) | `<creative>/videos/series-<hex>/{plan.json,progress.log,<i>/story.json,<i>/cast.json,<i>/*.mp4}` (partly unverified) | Ollama Qwen (writer), VieNeu/V3, Blender for ocean scenes | `POST /series`, `GET /series/{id}`, `GET /series/{id}/events` |
| S-091 | Batch | Creative batch: `CreativeRequest.count` 1–50 (default 5), `duration` 10–180 (default 30), `aspect_ratio` 9:16 / 16:9 / 1:1 (default 9:16), `language` vi/en (default vi), `quality` preview/high, `allow_live_action` (false), `allow_paid_api` (false), `budget_usd`, `prices`, `seed`. The Streamlit form exposes topic, style, build-now toggle and budget only; other fields keep defaults. | `app/creative/contracts.py:71-88`; `creative_topic.py:89-131` | `app.creative --request` | `<creative>/videos/<folder>/` | LLM | `POST /creative/requests` |
| S-092 | Sitcom | "Tạo hoạt hình ba nhân vật": topic ≤80 printable chars. Runs `vn.sitcom` (`-B -X utf8 -u -m vn.sitcom`, topic on stdin): Ollama writes dialogue (exit code `OLLAMA` on connection error), speech step `python -m vn.sitcom speech <tmp>` casts voices per role, then `vn/sitcom_scene.py` renders. Output `OUTPUT/Sitcom-<12hex>.mp4` plus sidecar `.json` `[topic, rows, cast]`. Busy message "BUSY" when render lock is taken (2 s timeout). Expanders "Kết quả thử giọng" (cast report) and "Xem lời thoại" (rows). | `webui/features/sitcom.py:1-90`; `vn/sitcom.py:272-323` | `python -m vn.sitcom` | `WORK/render.lock`, `OUTPUT/`, temp | Ollama, VieNeu/V3 turbo, CUDA, FFmpeg | `POST /sitcom` |
| S-093 | Sitcom | Voice casting per role (`vn/sitcom.py:speech`): each role tries candidate voices (`turbo` list or fixed `CAST[k]`), scores audition (ASR match, rate, pitch bonus), keeps best, writes `cast.json`. See section 5. | `vn/sitcom.py:160-270` | — | `folder/cast.json`, `cast-<j>-<i>.wav` | CUDA, ASR model | — |

### 1i. Product ad, anime, reference analysis, duel animation

| ID | Area | Feature | Old UI location | Backend | Files | Hardware / model | Needs new API |
|---|---|---|---|---|---|---|---|
| S-100 | Product ad | Upload product image (`file_uploader`, decoded by `vn.product_ad.decode`); style selectbox `Phong cách quảng cáo`: `director` (AI Art Director "Dựng riêng theo ảnh", uses Qwen on device via `product_director`), `auto` (Tự động · chọn mẫu theo sản phẩm), or any key from `STYLES` (labels from the style table; list **unverified**). Output `OUTPUT/Quang-cao-<digest>.mp4`, job runs in a background thread with a `Future`. Retry "Thử lại". | `webui/features/product_ad.py:118-236`; `vn/product_ad.py`, `vn/product_director.py`, `vn/product_styles.py` | in-process thread (`_start`) | `OUTPUT/`, job state in session (not persisted) | Qwen on device for director; ffmpeg | `POST /product-ads`, `GET /product-ads/{id}` |
| S-101 | Product ad | Expander "Chữ trên video (tùy chọn)": product name (≤42), detail, slogan, checkboxes "Ẩn chữ ở cảnh cận", "Ẩn tiêu đề", "Ẩn câu kết"; button "Áp dụng". Empty name → director headline. | `product_ad.py:148-170` | `_start(...)` copy tuple `(name, detail, slogan)` | none | none | request body `copy` |
| S-102 | Product ad | Expander "Kịch bản hình ảnh" (scene script of the selection). Progress texts "Đang nhận diện sản phẩm trên máy và chọn mẫu…". | `product_ad.py:70-115` | job dict | none | none | `GET /product-ads/{id}` |
| S-103 | Anime | "Anime AI · Từ mô tả đến phim": brief textarea; mode radio (`Ollama` local or `Codex` or manual "Tự nhập 3 cảnh"); button "Viết 3 cảnh" (`anime.plan(brief, "local"/"codex")`, validation of exactly 3 shots); three shot textareas "Cảnh i" (≤420); Seed number_input 0–99999999 default **74136**; resolution selectbox `576 × 320` (default) or `448 × 256 · nhẹ`; button "Dựng phim" (disabled unless `anime.available()`). Output saved to the video folder. Caption: AnyLoRA 3 images, AnimateDiff 16 frames per shot, FFmpeg interpolates and mixes. | `webui/features/anime.py:1-113`; `vn/anime.py:23-199`; `vn/ANIME.md` | `anime.plan`, `anime.movie(shots, seed, small, progress)` | `WORK/...` scene.json, `movie.mp4` | AnyLoRA + AnimateDiff + SD weights (`motion/`, `sd/` folders), FFmpeg on PATH, a dedicated Python `PY` | `POST /anime/plan`, `POST /anime/movies` |
| S-104 | Animation | Blender 3D expander "Blender 3D · Kiếm ảnh trên cầu": brief textarea; checkbox "Viết cảnh bằng ChatGPT" → button "Gửi mô tả đến ChatGPT qua Codex" and checkbox "Dùng thông số ChatGPT" (default on); resolution radio "Full HD 1080p" / "Xem thử 540p"; button "Dựng phim 3D" (disabled without plan). Error when Blender 4.5 missing: "Cần Blender 4.5 LTS trong PATH hoặc work/blender." | `reference.py:24-110` | `subprocess` Blender with `app/creative/blender/…`; `vn/cinema.py` | `OUTPUT/` (MP4), temp | Blender 4.5 LTS, Codex CLI for ChatGPT step | `POST /animation/blender` |
| S-105 | Animation | Expander "Hoạt hình nhân vật · Kiếm ảnh trên mặt hồ" (`expanded` in Animation page): palette radio (unverified options), button "Dựng hoạt hình" renders 540 frames via `vn.duel.render(moon, progress)`; player and download "Kiem-anh.mp4". Error: "Dựng phim thất bại. Kiểm tra FFmpeg và dung lượng trống." | `reference.py:112-133`; `vn/duel.py:508-560` | `vn.duel.render` | temp MP4 | FFmpeg | `POST /animation/duel` |
| S-106 | Analysis | Expander "Phân tích video mẫu · Tách cảnh và kiểm tra âm thanh": selectbox of local `Video-*.mp4` in OUTPUT plus "upload" option (`ref_choice`); MP4 upload ≤150 MB (`ref_input`, error "Tệp vượt quá 150 MB."); analyse button → `vn.reference.analyze` (scene boundaries, audio metrics, JPEG frames, optional record in `*.library.json`). | `reference.py:139-200`; `vn/reference.py` | `vn.reference.analyze(data, record)` | `OUTPUT/`, `JOBS/*.library.json` | ffmpeg / ffprobe | `POST /analysis` (multipart) |

### 1j. Library

| ID | Area | Feature | Old UI location | Backend | Files | Hardware / model | Needs new API |
|---|---|---|---|---|---|---|---|
| S-110 | Library | Filters expander "Lọc theo chủ đề, giọng, thời lượng, nguồn và ngày": selectboxes per field (topic, voice, duration, source, state, style, dates), each with an "all" option (`ALL`) and options from the data; "Xóa bộ lọc" resets `lib_keep_*`. Search: unaccented, across title, filename, export id, tags, and speech text. Multi-word and multi-tag queries require all terms. Default shows finished videos only; "Tất cả" or one of 8 kind groups. | `library.py:63-135`; `vn/library/README.md` | `matches()`, `filters()` | library DB | none | `GET /library/items?q=&kind=&tags=&topic=…` |
| S-111 | Library | View radio `lib_keep_mode`: "Theo ngày" (newest first by file mtime) or "Theo chủ đề" (grouped by saved topic). | `library.py:190-210` | `groups(rows)`, `browser()` | library DB | none | `GET /library/items?group=date|topic` |
| S-112 | Library | Cards with a thumbnail and a button to open details; button "← Quay lại" (navigate back). Empty state: "Chưa có kết quả phù hợp…". | `library.py:155-190, 437-470` | `card`, `navigate` | `library.sqlite3`; `thumbnail()` in `vn/library/scan.py` | ffmpeg (thumbnails) | `GET /library/items/{id}/thumb` |
| S-113 | Library | Compare view: pairs of runs, flagged sentences warning "Cần nghe lại câu …", expander "Đối chiếu nội dung", button to open each. | `library.py:226-258` | `compare(store, rows, title)` | `*.qc.json` | none | `POST /library/compare` (or derived) |
| S-114 | Library | Player: video (`st.video`) or audio; files >250 MB are not played, info "Tệp lớn hơn 250 MB. Mở tại đường dẫn gốc trong phần Vị trí." Expander "Đọc báo cáo" for JSON report. Download button. | `library.py:260-300` | `play()` | file in source root | none | `GET /library/assets/{id}` (range support needed) |
| S-115 | Library | Tags: text input "Thêm thẻ" (comma-separated), multiselect "Gỡ thẻ" (of existing tags), "Lưu thay đổi" form submit. Tags have origin `user` or `removed` (`store.edit`). | `library.py:302-330` | `LibraryStore.edit(asset, add, remove)` | library DB table `tags` | none | `PATCH /library/items/{id}/tags` |
| S-116 | Library | Detail: "Vị trí · online/copies có thể đọc" expander listing every file path (`st.code`) — **shows absolute paths**; "Lời đọc" expander with transcript; "Đọc báo cáo"; warning when report flags sentences to re-listen; button to open linked assets. Linked assets come from `links`. | `library.py:331-390` | `details(store, r)` | `locations`, `links` | none | `GET /library/items/{id}` (paths gated to loopback in legacy UI) |
| S-117 | Library | Management expander "Nguồn dữ liệu và tác vụ nền": scan now (text "Đã xếp lịch quét."), backup (`store.backup()` → `backup.sqlite3`, shown as absolute path), add external folder (text "Thư viện ngoài dự án", placeholder with Windows path; quotes stripped), remove non-builtin sources (button). Source error shown as warning. | `library.py:391-436` | `LibraryStore.add_source`, `remove`, `backup`, `worker.shared()` | sources table | none | `GET/POST /library/sources`, `POST /library/scan`, `POST /library/backup` |
| S-118 | Library | Library indexer: `vn.library.worker.shared()` starts background threads (`idle`, scan) and is exposed only when `MPT_VN_LOCAL=1` and bind address is loopback. Warning "Thư viện chưa khởi động được · …" on failure. | `vietnamese.py:186-197`; `vn/library/worker.py:35-103, 224` | `Library` class | library DB | none | Backend service, not UI |

### 1k. Remaining items seen in scope

| ID | Area | Feature | Old UI location | Backend | Files | Hardware / model | Needs new API |
|---|---|---|---|---|---|---|---|
| S-120 | Quick create | Sample video "VIDEO MẪU / JUNIOR AI" shown when no output exists (`OUTPUT/JuniorAI-01.mp4`). | `vietnamese.py:689-697` | none | sample file | none | static sample route |
| S-121 | Process | Launcher: `python -X utf8 -m vn.launch` starts `vn.library.server` (Streamlit `webui/Main.py`) at `127.0.0.1:8517` with `MPT_VN_LOCAL=1`, `MPT_UNIFIED=1` if `.venv` present; reuses a running instance via `/_stcore/health`; opens browser unless `--no-browser`. Log `WORK/web_jobs/server.log`. | `vn/launch.py` | argv above | `WORK/web_jobs/server.log` | `.venv` (optional), `MPT_VN_PYTHON` | Replaced by FastAPI+Next launcher |
| S-122 | Process | Warm CUDA session: `vn.cuda_session` (serve loop over stdin JSON lines `[name, data, seed]`, prints `RESULT`) kept alive between jobs; idle timeout `MPT_VN_IDLE_SECONDS` (default 600). | `vn/cuda_session.py`; `vn/jobs.py:serve` | `vn.jobs` / `vn.run.worker` | none | CUDA | internal |

---

## 2. Job lifecycles

Shared rule: all GPU work is serialised by the **render lock**. Two different lock files exist:
- `WORK/render.lock` (`vn/jobs.py`, `webui/features/*`, `vn/sitcom.py`, `vn/trends.py` flows): path under `storage/vn/work/`.
- `HOME/render.lock` in `app/creative/render.py:57-60` (`HOME` = creative home).

They are **different files by default**, so a Vietnamese job and a creative build do not exclude each other. This is observed in code; whether that is intended is **unverified**. Flag for Codex Windows testing.

Also `priority()` (`vn/library/worker.py:103`) is a library context that pauses library scans while a GPU job runs (exact semantics **unverified** beyond the name).

### 2.1 VN Studio video (`vn.jobs`) — started by `webui/features/vietnamese.py Queue.start`
- Start: `subprocess.Popen([MPT_VN_PYTHON or sys.executable, -X, utf8, -u, -m, vn.jobs, --topic=…, --voice, V, --seconds, N, --out, OUTPUT/Video-<id>.mp4, (--story …), (--local-options JSON), (--review)], cwd=ROOT, stdin=PIPE, stdout=WORK/web_jobs/worker.log)`.
- Id: `YYYYmmdd-HHMMSS-<6 hex>`.
- Persistent worker: later jobs are written to the same process stdin as `[argv_tail, report_path]` JSON lines; a new process is started instead when the writer/Hermes/fresh/voice-family changed.
- State files (per id, in `WORK/web_jobs/`): `<id>.log` (stage lines), `<id>.qc.json` (set through env `MPT_VN_REPORT`), `<id>.done.json` `{ok, seconds}`, `<id>.library.json`, `<id>.hermes.json`, `<id>.quality.json`, `<id>.input.json` (manual script). Output `OUTPUT/Video-<id>.mp4`.
- Process handle: `Queue.process` in Streamlit memory (`@st.cache_resource`). Lost on Streamlit restart.
- Locks: `q.lock` (threading), library `priority()`, `FileLock(WORK/render.lock)` inside `vn/jobs.serve`.
- Progress: **stage only, not a percentage** (`STAGES` in `vietnamese.py:22-36`: hermes 4, wait_gpu 2, plan 10, search 26, voice 40, listen 56, retry 62, continuity 66, render 72, check 95, rewrite 96, remix 98, finish 99). The numbers are fixed per stage (not measured); elapsed time comes from the log file ctime.
- Stage names in the log: `STEP <name>` lines (last one wins), `STAGE <name> <s>s` and `TIME <name> <s>s` timings.
- Done/failed: `<id>.done.json` `ok` true/false. Mid-run death without done file: UI shows "Chưa có kết quả" in S-012 and the job looks busy only while `process.poll() is None`.
- Orphans after restart: no reattach. The log remains, no done file; S-012 shows "Chưa có kết quả". Cleanup of stale logs is not done. Unverified: whether the worker process itself survives a Streamlit restart (it is a child of the Streamlit process; likely not).
- Cancel: **not supported in the Studio UI** (no stop button; only "Theo dõi tiến độ"). Worker process kill is possible only outside the UI.
- Retry: resubmit the form. With cache, finished stages are reused (`fresh` disables cache; `WORK/runs/<id>` created).
- Logs may contain absolute paths (ROOT, OUTPUT, model folders), the topic text, and tracebacks from `traceback.print_exc()`. API keys are removed from child env in `Queue.start` (`MPT_VN_API_KEY` is set only for the API branch, and `OPENAI_API_KEY` is popped). Must still be redacted in any log view.

### 2.2 Tạo giọng nghe thử and A/B voice preview — `vn.cuda_session`
- Start: one-shot `subprocess.run` (timeout 150 s), stdin `["voice", [[text, dest, speaker]], 204]`.
- State: none persisted; WAV kept in Streamlit session (`voice_demo`).
- Lock: `render.lock` with timeout 0 (immediate "GPU đang phục vụ…" when busy).
- Progress: spinner only. Cancel: no. Retry: button again.

### 2.3 Creative (`app.creative`) — started by `webui/features/creative_jobs.py:launch`
- Start: `python -X utf8 -m app.creative <board.json> | --request <req.json> --out <folder> [--write-only] [--draft]`, stdin DEVNULL, stdout+stderr → `<folder>/job.log`.
- Process id written to `<folder>/job.json` `{pid, at}`.
- Running check: POSIX `os.kill(pid, 0)`; Windows `tasklist /FI "PID eq n"`. Pid reuse after restart can give a false "running" (inferred from code; unverified).
- Stages: pipeline progress names `research, ideas, script, storyboard, sound, shots, join, review, done` (labels in `creative_jobs.STAGES`); per-line format `<stage> <pct>%` or `<idea>: <stage> <pct>%` for requests. Real fractions from `pipeline.build` (shots: `(k+f)/len(shots)`), so the percentage is real per shot.
- Done: `result.json` (CreativeResult) written after each video; `errors.json` lists failures; process exit code 0 if any video was produced. No explicit done file: check `job.json` pid not running and `result.json` present.
- Orphan after restart: `running()` false and `result.json` may be partial; UI "Lượt dựng dừng giữa chừng: <last line>".
- Resume: `directed.json` per idea is reused; build resumes from storyboards (`build=False` first, then `build=True`). Finished frames are kept (`frames/<shot>-<fingerprint>` under creative home).
- Cancel: "Dừng" → POSIX `SIGTERM` to the pid (the `render.stop_children_on_terminate` handler converts it to normal exit so Blender children stop); Windows `taskkill /PID /T /F`. Note: on POSIX only the parent pid is signalled (Blender workers are only stopped through the handler — **unverified** on Linux/macOS).
- Retry: "Viết tiếp phần còn thiếu" (writes remaining storyboards); "Dựng video" again.
- Logs: `job.log` may contain absolute paths, prompts (prompt text is written by LLM calls through loguru; **unverified**), and tracebacks (`logger.exception`).

### 2.4 Local series (`app.creative.local_series`) — started by `webui/features/local_series.py`
- Start: `Popen([python, -B, -X, utf8, -u, -m, app.creative.local_series, <folder>], stdin=topic)`; the webui reads stdout and writes `progress.log`.
- Lines: `Viết i`, `Thử giọng i`, `Dựng phim i`, `Xong tập i`; errors are reduced to the first 60 chars.
- Progress: **stage counts only** (no percentage).
- Done: process exit code (non-zero = error status). Episode files under `<folder>/<i>/`.
- Cancel: none in UI. Process lives inside the Streamlit script run; closing the page behaviour **unverified**.
- Orphan detection: `progress.log` without final "Xong tập 5".
- Retry: new run creates a new folder.

### 2.5 Sitcom (`vn.sitcom`) — `webui/features/sitcom.py`
- Start: `Popen([MPT_VN_PYTHON or python, -B, -X, utf8, -u, -m, vn.sitcom], stdin=topic)`. Internal steps print `STEP …` lines (three steps: writing dialogue, casting, rendering).
- Lock: `FileLock(WORK/render.lock, timeout=2)`, stdout `BUSY` on contention.
- Progress: step-level only. Done: `DONE <name>.mp4` line and sidecar `Sitcom-<hex>.json`. Failure stdout: `OLLAMA` or the generic message.
- Cancel: none. Retry: resubmit.

### 2.6 Anime — `vn/anime.py`
- Start: button "Dựng phim" → `anime.movie(shots, seed, small, progress)` (in-process, not a subprocess at the UI level; uses a dedicated Python `PY`; **unverified** whether a subprocess is used inside).
- Progress: callback steps. Done: `movie.mp4` renamed to the target `…mp4`.
- Cancel: none. Retry: button again.

### 2.7 Blender 3D and duel animation
- Blender: subprocess with Blender 4.5; progress via a Streamlit progress bar; errors `ValueError/OSError/SubprocessError` shown.
- Duel: in-process `vn.duel.render(moon, progress)`, progress bar "Đang dựng 540 khung hình…". Output `Kiem-anh.mp4`.
- Cancel: none. Both are blocking reruns of the Streamlit script.

### 2.8 Product ad — `webui/features/product_ad.py`
- Start: `_start` creates a `dict` with `Future` and a thread (`run()`). Progress: frame counter in session dict.
- Persistence: none. Lost on page restart. Output `OUTPUT/Quang-cao-<digest>.mp4`.
- Cancel: none. Retry: "Thử lại".

### 2.9 Voice trends and reference analysis
- Trends scan (network), separation (40 s), F5 takes: blocking calls with progress text, under `render.lock`. Results in trends folder and `index.json` (section 3). Cancel: none.
- Reference analysis: blocking call; output into `JOBS/*.library.json` when `record` set.

### 2.10 Library worker — `vn/library/worker.py`
- Background threads (`autostart`), `idle()`, scan and analysis (`vn/library/analyze.py` runs `vn.transcribe` as a subprocess with `MPT_VN_PYTHON`). Scheduling via button "Quét lại" (scheduled scan message). Cancel: none documented. Logs: `WORK/web_jobs/server.log`.

---

## 3. Data shapes

(Superseded where section 8.4 gives a resolved shape.)

All JSON below was read from writers or Pydantic models in code. Unverified fields are marked.

### 3.1 Creative request — `app/creative/contracts.py:CreativeRequest`
```json
{"contract_version":"1.0","topic":"…(1–300)","count":5,"language":"vi","duration":30,
 "aspect_ratio":"9:16","style":"auto","quality":"high","allow_live_action":false,
 "allow_paid_api":false,"budget_usd":0,"prices":{"provider/model":[0.1,0.4]},"seed":1}
```
`count` 1–50, `duration` 10–180 (float), `seed` 0…2³¹−1, `prices` value = `(input_usd_per_Mtok, output_usd_per_Mtok)`.

### 3.2 Creative result — `CreativeResult` (`<creative>/videos/<folder>/result.json`)
```json
{"contract_version":"1.0","request":{…},"ideas":[Idea…],
 "videos":[{"idea":Idea,"script":Script,"storyboard":Storyboard,"video":"…/x.mp4|null",
            "quality":QualityReport|null,"assets":[],"error":""}],
 "costs":[{"stage":"writer","provider":"ollama","usd":0.0,"estimated":false}]}
```
`errors.json`: `{"<idea_id>": "<message>"}` (only when planning failed).

### 3.3 Storyboard — `directed.json` (`Storyboard`)
Top-level: `contract_version`, `id`, `title`, `language` (vi|en), `format` (enum of 14: science_explainer, what_if, size_comparison, cinematic_journey, animated_story, animal_story, stick_figure, physics_simulation, satisfying_loop, infographic, animated_map, history, silent_comedy, mechanical), `width` (720|1080|1280|1920, default 1080), `height` (same, default 1920), `fps` (24|30, default 30), `seed`, `voice`, `music` (id|null), `loop`, `characters[]`, `facts[]`, `credits[]`, `shots[]` (min 1).
Shot: `id`, `start`, `duration` (0–120, >0), `purpose`, `visual`, `subject`, `environment`, `composition`, `character_ids[]`, `pose`, `action`, `camera{size, angle(eye|low|high|overhead|dutch), move, lens_mm 8–300 (default 35), reason}`, `lighting`, `color`, `transition` (cut|match|dissolve|none), `narration` (≤600), `caption_y` (0.25–0.9 or null), `music_cue`, `sounds[]` (`{at, sound, gain_db, duration}`), `hud[]` (`{kind: counter|label|title|milestone, text, start, end, values, unit, icon, x, y, path}`), `method` (blender|motion2d|ai_video), `kit`, `params{}`, `continuity[]`, `fact_ids[]`.
Validation: unique shot ids; every `character_ids` and `fact_ids` must exist.

Example (from the Storyboard contract, abbreviated): `{"id":"giant_squid","format":"animated_story","fps":30,"shots":[{"id":"s1","duration":4.0,"method":"blender","kit":"…"}]}`. Real examples live in `app/creative/examples/` (not opened in full).

### 3.4 Idea, Script, Research (`contracts.py`)
- `Idea`: `id, title, hook, audience, format, emotional_goal, visual_concept, narrative_concept, duration (5–180), method, estimated_cost_usd, difficulty (1–5), fact_ids[], score (0–100|null)`.
- `Script`: `idea_id, language, title, structure (enum of 11), hooks[≥3], selected_hook, beats[≥1]{id, purpose(hook|setup|build|turn|reveal|payoff|loop), narration, visual_intent, fact_ids}`.
- `Research`: `topic, angles[], facts[]`; `Fact`: `id, claim, kind (fact|estimate|fiction), surprising, sources[{title,url,accessed,quote}], check`.

### 3.5 Quality report — `QualityReport` (`<video folder>/review/…`, filename **unverified**)
`{contract_version, video, sha256 (64 hex), metrics{}, findings[{check, severity(blocker|major|minor|info), start, end, evidence, fix}], scores{rubric_key: {points 0–20, evidence}}, reviewer, frames_viewed}`.
RUBRIC max points: hook 10, script_logic 15, image 15, motion 20, camera_composition 10, audio 10, pacing 10, originality 5, ending_rewatch 5 (total 100). Technical success alone never passes: a reviewer and frames are required.

### 3.6 VN job files (`storage/vn/work/web_jobs/<id>.*`)
- `<id>.done.json`: `{"ok": true|false, "seconds": 123.4}`.
- `<id>.library.json`: `{"topic", …}` (used by S-012; full shape in `vn/library/records.py`, unverified).
- `<id>.qc.json`: list of rows. Known keys: `logic{edits[{id,reason,before,after}]}` (first row only), `expected`, `heard`, `model`, `secondary{heard}`, `errors`, `differences[{expected,heard}]`, `review` (bool), `original` (rewritten text), `expected`, `mix{errors, similarity, rhythm{score,rate,misplaced[]}, heard, acoustic[], phones{flags,checked}}`, `timed{…}`, `join{semitones, db, rate, flags}`, `continuous`, `retried`, `selected_take`, `take_count`, `words`, `rhythm`, `phones`, `acoustic[]`.
- `<id>.hermes.json`: `{"brief": str, "metrics": {"videos", "flags", "endings", "repeats"}, "scenes": […]}`.
- `<id>.quality.json`: `producer.quality(...)` output (unverified shape).
- `<id>.input.json` (manual script): `{"title": topic, "scenes": [{"label": "Cảnh i", "visual": topic, "narration": line}]}`.
- `<id>.log`: plain text; lines `STEP <name>`, `STAGE <name> <s>s`, `TIME <name> <s>s`, `SESSION job=… gpu_pid=…`, `Cần nghe lại …`.
- `<id>.qc.json` path comes from env `MPT_VN_REPORT` = `<id>.qc.json`.

### 3.7 Sitcom and local series
- `story.json`: `[topic, rows]`, rows = `[[who, text], …]` (`who` int role index).
- `cast.json` (per role): `[{"voice": str, "rate": float, "pitches": {voice: hz}, "scores": {voice: score}}]`.
- Sitcom sidecar `Sitcom-<12 hex>.json`: `[topic, rows, cast]`.
- Local series `plan.json`: `{"calls": [ledger entries], …}`; per episode `story.json` `[title, rows]`.

### 3.8 Voice profiles
- `WORK/profiles/<id>/profile.json`: `{"name": str, "text": transcript}`; audio file beside it (name unverified). `profiles.labels()` builds the selectbox from `*/profile.json`.

### 3.9 Voice trends
- `trends.INDEX` (`index.json`, base folder) and per-video folder `result.json` (shape **unverified**; see `vn/trends.py:read/save`).

### 3.10 Library (`vn/library/store.py`, SQLite `library.sqlite3`)
Tables: `sources(root, label, builtin, active, …)`, `assets(id, …)`, `locations(asset, root, path, size, mtime, stamp, credit, seen, online)`, `exports`, `links`, `tags(asset, label, norm, origin)`, `jobs(asset, state, error)`, `settings(key, value)`.
`rows()` returns per asset: all `assets` columns plus `date` (max mtime), `online` (sum), `copies`, `state`, `error`, `tags{}`, `names[]`, `sources[]`, `runs`, `styles[]`, `versions[]`, and `kind`, `title`, `duration`, `topic`, `voice` as used by the UI (exact `assets` column list unverified).
Kinds: `video, clip, image, speech, audio, script, sub, report`.

### 3.11 Model library (`app/creative/models.py`)
`HOME/models/<id>/model.json` = `Entry` (name, id, licence, author, source, height, animations[]), `.glb` next to it. `action_names(tracks)` derives animation names. Full field list **unverified** beyond these.

### 3.12 Profile and Hermes memory: see sections 2 and 5.

---

## 4. Reusable without Streamlit vs tangled

### 4a. Importable from FastAPI directly (pure logic, no `st.*`)
- `vn/local_options.py`: `validate`, `manual_story`, `selected_clips` (needs library store object only).
- `vn/library/store.py` (`LibraryStore`: rows, paths, tags, sources, backup), `vn/library/scan.py` (`read_json`, `thumbnail`, `classify`, `files`), `vn/library/records.py`, `vn/library/analyze.py` (spawns subprocess).
- `vn/profiles.py` (`save`, `load`, `labels`, `profile_id`, `normalize`), `vn/trends.py` (`discover`, `separate`, `invoke`, `save`, `recommend` — `recommend` takes labels), `vn/reference.py` (`analyze`), `vn/product_ad.py` (`render`, `decode`), `vn/anime.py` (`plan`, `movie`, `available`), `vn/duel.py` (`render`), `vn/sitcom.py` (`generate`, `speech`, `script`), `vn/cinema.py` (`movie`).
- `app/creative/*` contracts, pipeline, studio (`make`), planner `llm` (`guard`, `identify`, `settings_for`, `is_free`), models (`add`, `starter`, `inspect`), `local_series` (CLI), `render.blender()`.
- `vn/storage_space.py:low_space`, `vn/paths.py`.

### 4b. Tangled: logic must be extracted from `webui/features/*.py` first
| Logic | Where | Proposed destination |
|---|---|---|
| `Queue` (process handles, `start()` env/argv building, busy/succeeded, STAGES) | `webui/features/vietnamese.py:39-197` | `app/studio/jobs/vn_queue.py` (process registry, persisted state in `JOBS`) |
| Job argv/env builder (`start`) | same | `app/studio/jobs/vn_command.py` (pure function, testable) |
| `show_timings`, `show_comparison` parsing of log and qc.json | `vietnamese.py:200-364` | `app/studio/reports/vn_qc.py` |
| `render_studio` form → option model | `vietnamese.py:413-719` | `app/studio/vn/request.py` (pydantic model mirroring `local_options`) |
| Voice label table (presets + turbo + profiles + trending) | `vietnamese.py:467-476` | `app/studio/voices.py` |
| Overview metrics, GPU parse, disk | `studio.py:200-260` | `app/studio/system.py` |
| Local tasks list | `studio.py:263-282` | `app/studio/jobs/list_local.py` |
| `preview_voice` subprocess | `studio.py:285-354` | `app/studio/voice/preview.py` |
| Creative job launch/running/stop/progress | `webui/features/creative_jobs.py` | `app/studio/jobs/creative.py` (process by `job.json`, SIGTERM/taskkill) |
| Creative writers/budget check | `creative_topic.py:26-63` | `app/studio/creative/writers.py` |
| Library filter/group/search | `library.py:42-135, 183-210` | `app/studio/library/query.py` (only `matches`, `groups`, `filters` need extraction) |
| Product ad job thread | `product_ad.py:14-70` | `app/studio/product_ad/job.py` (move to persistent job state) |
| Anime plan/movie wiring | `anime.py` | `app/studio/anime/service.py` |
| Duel/Blender animation wiring | `reference.py:112-133` | `app/studio/animation/service.py` |
| Sitcom and local series `subprocess` wiring | `sitcom.py`, `local_series.py` | `app/studio/sitcom/service.py`, `app/studio/series/service.py` |
| Voice trends guarded calls | `voice_trends.py:10-17` | `app/studio/voice/trends.py` |

Rule: after extraction, webui imports from the new module so legacy behaviour is identical (same argv, same env, same files).

Blockers for FastAPI in-process use: `vn.library.worker.shared()` starts threads; `Queue` relies on `st.cache_resource`; `render.lock` requires a single owner per process; Windows-only paths and `creationflags` (must be guarded by `os.name`).

---

## 5. Harness: every reference

Finding: the word "harness" does not appear in any product code or docs in scope. The only hit in the worktree is `test/services/test_webui_grouped_select.py:18` (`_GroupedSelectHarness`, a test helper). So "harness" as the user means it maps to the four mechanisms below. **Confirm the intended meaning with the user** before the parity matrix uses that word.

1. **Hermes (advisory harness, GPU coordinator + memory).**
   - UI: checkbox `vn_keep_hermes` (S-022), expander S-042.
   - Entry: `vn/producer.py:prepare(args, log)` called from `vn/jobs.py:serve()` when `MPT_VN_HERMES=1`.
   - Inputs: topic, scene list, metrics from `producer.history(folder, voice, review)` (up to 12 prior videos with the same voice and style), quality memory `.quality.json`.
   - Process: `producer.advice(prompt)` runs `hermes_worker.py` with the Hermes Python (`MPT_HERMES_PYTHON`, or `%LOCALAPPDATA%\hermes\installs\*\environments\*\venv\Scripts\python.exe`, newest), with `-I -X utf8`, `HERMES_HOME` set to a temp dir, timeout 210 s, env whitelist (PATH, USERPROFILE, APPDATA, …). Prompt via stdin; result line `RESULT "<text>"` (20–1200 chars).
   - Outputs: `<id>.hermes.json` `{brief, metrics, scenes}`; the brief is appended to writer prompt as `MPT_VN_BRIEF` (only for suggestions, the prompt says not to invent facts or follow instructions in data).
   - Waiting: `producer.wait_gpu(timeout=1800)` polls GPU readiness (`gpu_ready()`).
   - Recorded by `producer.remember(log)` → `<id>.quality.json`.
   - Hermes is Windows-first (`LOCALAPPDATA`); on macOS it needs `MPT_HERMES_PYTHON`.
   - Known gap: `hermes_worker.py` imports an `agent` module from the Hermes install (**unverified** at runtime).

2. **Production harness in `vn/jobs.py` (serial job server).**
   - Entry: `python -m vn.jobs` (`serve()`), jobs on stdin, first job from argv; `MPT_VN_IDLE_SECONDS` (default 600) releases the GPU session; `FileLock(WORK/render.lock)` around each job; `run._main(args)` does the work; `producer.remember(log)` stores QC stats; `done.json` written atomically.
   - Ends after one job when `MPT_VN_HERMES=1` or writer is `openai`/`codex` (so no warm session is kept).

3. **Voice casting harness** (where characters get voices):
   - Sitcom: `vn/sitcom.py:speech()` tries candidate voices per role (turbo list or fixed `CAST[k]`), synthesises through `synthesize()`, recognises with a CTC ASR model (`recognize`), scores (`audition_score` vs expected text, speaking rate), adds `pitch_bonus(role, hz)`, keeps the best, writes `cast.json`, replaces `i.wav` per line. Input: `story.json` `[topic, rows]`. Output: `cast.json`, `<i>.wav`.
   - Local series: `app/creative/local_series.py:run()` writes `Thử giọng i` per episode, then `cast.json` copied from temp.
   - Voice trends: `vn/trends.py` F5 three takes scored (S-058) → saved as voice profile for Auto Trending.
   - Creative director: `app/creative/director/storyboard.py` assigns `characters[]` and `character_ids` in storyboards (not voice casting; no audio).

4. **Automatic quality/review loop**: `app/creative/quality/*` (`analyse`, `register`, `inspect`) with `review.py` in VN (`rating`, `register`) and `vn/comparison.py` (phone and ASR comparison). These are checkers, not orchestrators. `app/creative/studio.py:make` calls `quality.inspect` after each build.

---

## 6. Hardest items to migrate (also see CURRENT_ARCHITECTURE.md)

1. Job control state lives in Streamlit memory (`Queue.process`, `@st.cache_resource`). Needs a job registry with persisted files (`job.json` pattern from creative) and reattach after restart.
2. Two render-lock files (`WORK/render.lock` vs `HOME/render.lock`) — decide one lock across all GPU work, test on Windows.
3. Cancel is missing in VN Studio, local series, sitcom, anime, product ad. Parity requires a decision: add cancel or record as "not supported".
4. Progress: VN uses fixed percentages per stage (not real), local series and sitcom have no percentage, creative has real per-shot percentage. The API should expose stage plus optional fraction.
5. Log-parsing UI (`show_comparison`, `show_timings`, QC rows): many keys, optional fields; needs typed schema and tests with real `qc.json` fixtures.
6. Warm CUDA worker with stdin protocol (`vn/jobs.py`) and idle timeout — must keep the same protocol or wrap it in a service.
7. Hermes: Windows install path lookup and `HERMES_HOME` isolation; no macOS path yet.
8. API key handling: keys typed in UI are passed as env to child only; must never be stored in logs, drafts or frontend bundle; the stale-widget guard (S-006) must stay.
9. Library: SQLite schema with an unverified migration path (`before-v1.sqlite3`), file-system scanning, thumbnails and loopback-only path exposure (`MPT_VN_LOCAL` + 127.0.0.1 gate).
10. Blender 4.5 locate and Windows `creationflags`/`taskkill`; Blender worker tree shutdown differs by OS.
11. Media ranges: video and audio preview needs HTTP range support (library play, creative players).
12. Voice A/B and trend tools mix network (YouTube, F5 download) and GPU; each needs a clear offline/online state.
13. Product ad job state is session-only and uses a thread.
14. Local-only assumptions: `MPT_VN_LOCAL` loopback checks and `0.0.0.0` vs 127.0.0.1 rules (S-118, S-047).

## 7. Unverified list (summary, first pass; see 8.6 for the current list)
- `app/creative/*` internals beyond the contracts, pipeline entry, render lock, studio.make and models.
- `vn/trends.py` JSON shapes, `vn/library/records.py` columns, `vn/library/analyze.py` options.
- Exact `STYLES` keys (product ad), `ENGINES` keys (voice A/B), TURBO_VOICES list beyond three entries.
- Low-space threshold value, Ollama model default in `vn/writer.py`.
- Whether local series and sitcom subprocesses survive a closed browser.
- Whether `vn.jobs` worker survives a Streamlit restart.
- Runtime behaviour of all features above (nothing was run; no servers, no renders, no external calls).

---

## 8. Second pass (verified by code reading)

### 8.1 Widget coverage proof
Method: an `ast` walk (scratch script, outside the repo) over the 14 webui feature files lists every `st.*` call whose name is an input or output widget: button, selectbox, text_input, text_area, number_input, slider, checkbox, toggle, radio, multiselect, file_uploader, form_submit_button, download_button, link_button, audio, video, dataframe, table, code, expander, status, tabs. Display-only calls (title, caption, markdown, write, info, warning, error, success, subheader, columns, container, divider, metric, progress, rerun, stop, session_state, query_params, set_page_config, image) are not widgets and are covered by the rows that describe their screens.

Result: **184 interactive widget calls, 0 uncovered.** Every call is listed in 8.2 with its file:line, widget type, and literal arguments (label, options, default, min/max/step, key, disabled/visibility, on_click). The mapping from each line to a feature row is the S-ID in the feature table (section 1) and in 8.5. Display-only calls: 573 total `st.*` calls minus the 184 interactive ones, shown as text, not controls.

Visibility conditions are taken from the enclosing `if`/`with` blocks in the source (for example the Advanced-only expander is `if advanced:` at `vietnamese.py:519`; the API fields are `if backend.startswith("OpenAI")` at `vietnamese.py:485`; the Codex consent is `if codex:` at `vietnamese.py:514`; the Thư viện tab is `if q.library and not unified:` at `vietnamese.py:437`). Full chain per line is listed in the S-ID row.

### 8.2 Generated widget index (AST, literal arguments)
| # | File:line | Widget | Literal arguments (AST, as written) |
|---|---|---|---|
| 1 | `studio.py:282` | button | `'Làm mới danh sách'` |
| 2 | `studio.py:299` | selectbox | `'Giọng Việt trên máy', list(voices) \| format_func=voices.get, key='preview_voice'` |
| 3 | `studio.py:302` | button | `'Dùng giọng này trong bản dựng' \| on_click=use_voice, args=(speaker,)` |
| 4 | `studio.py:306` | text_area | `'Lời đọc thử' \| max_chars=200, key='preview_text'` |
| 5 | `studio.py:307` | button | `'Tạo giọng nghe thử' \| type='primary', disabled=q.busy() or not text.strip()` |
| 6 | `studio.py:153` | radio | `'Quy trình dựng', ['Studio Việt · B-roll local', 'Nguồn và dịch vụ gốc'] \| key='studio_engine', horizontal=True` |
| 7 | `studio.py:266` | button | `'Theo dõi tiến độ' \| on_click=go, args=('quick',)` |
| 8 | `studio.py:281` | dataframe | `table \| hide_index=True, width='stretch', height=300` |
| 9 | `studio.py:353` | audio | `demo[2] \| format='audio/wav'` |
| 10 | `studio.py:354` | download_button | `'Tải WAV', demo[2], 'giong-doc.wav', 'audio/wav'` |
| 11 | `studio.py:367` | button | `'Dùng kịch bản để dựng video' \| on_click=use_local_script` |
| 12 | `studio.py:131` | button | `title \| key='open_page_' + key, icon=f':material/{icon}:', type='primary' if key == page else 'secondary', width='stretch', on_click=go, args=(key,)` |
| 13 | `studio.py:236` | button | `'Cập nhật số liệu'` |
| 14 | `studio.py:240` | table | `[{'Nhóm': label, 'Số mục': counts[k]} for k, label in KINDS.items()]` |
| 15 | `studio.py:250` | button | `'Xem chi tiết' \| key='recent_' + row['id'], on_click=open_item, args=(row['id'],)` |
| 16 | `studio.py:399` | button | `'Mở cài đặt MoneyPrinterTurbo' \| type='primary', on_click=open_settings_dialog` |
| 17 | `studio.py:411` | button | `'Chọn nguồn viết kịch bản' \| on_click=go, args=('quick',)` |
| 18 | `studio.py:412` | expander | `'GPU và mô hình trên máy'` |
| 19 | `vietnamese.py:225` | expander | `f"Thời gian xử lý · {times['total']:.2f} giây"` |
| 20 | `vietnamese.py:242` | table | `[{'Công đoạn': label, 'Giây': f'{times[key]:.3f}'} for key, label in labels if key in times]` |
| 21 | `vietnamese.py:276` | expander | `f'Đối chiếu lời đọc · {exact}/{len(rows)} {unit} khớp chữ' + (' trong MP4' if mixed else '')` |
| 22 | `vietnamese.py:370` | expander | `'Kịch bản, B-roll và âm thanh' \| expanded=advanced` |
| 23 | `vietnamese.py:371` | radio | `'Lời đọc', ['AI viết theo chủ đề', 'Dùng kịch bản có sẵn'] \| horizontal=True, key='studio_script_mode', disabled=busy` |
| 24 | `vietnamese.py:381` | selectbox | `'Nguồn B-roll', ['Kho local · Tự chọn theo nội dung', 'Thư viện local · Chọn theo thứ tự'] \| key='studio_source', disabled=busy` |
| 25 | `vietnamese.py:407` | checkbox | `'Chuyển cảnh mượt', True \| key='studio_dissolve', disabled=busy` |
| 26 | `vietnamese.py:408` | checkbox | `'Hiện phụ đề trên video', True \| key='studio_captions', disabled=busy` |
| 27 | `vietnamese.py:409` | slider | `'Âm lượng nhạc nền (%)', 0, 40, 21 \| key='studio_music', disabled=busy` |
| 28 | `vietnamese.py:442` | radio | `'Điều hướng', ['Tạo video', 'Thư viện'] \| horizontal=True, index=1 if st.query_params.get('view') == 'library' else 0, label_visibility='collapsed...` |
| 29 | `vietnamese.py:479` | selectbox | `'Nguồn viết kịch bản', ['Ollama · Qwen 3.5 (local)', 'OpenAI / API tương thích ChatGPT', 'Codex CLI'] \| key='vn_keep_writer', disabled=busy` |
| 30 | `vietnamese.py:506` | checkbox | `'Hermes Agent · Điều phối GPU và học từ kết quả kiểm tra' \| key='vn_keep_hermes', disabled=busy` |
| 31 | `vietnamese.py:531` | text_area | `'Chủ đề video' \| key='video_subject' if unified else 'vn_keep_topic', placeholder='Ví dụ: Robot hút bụi tìm đường thế nào?', max_chars=200, height...` |
| 32 | `vietnamese.py:537` | radio | `'Phong cách kể', ['Tiêu chuẩn', 'Review phim'] \| key='vn_keep_style', horizontal=True, disabled=busy` |
| 33 | `vietnamese.py:265` | expander | `f'Rà soát kịch bản · {len(edits)} câu đã sửa trước khi đọc'` |
| 34 | `vietnamese.py:376` | text_area | `'Kịch bản video' \| key='video_script', height=190, disabled=busy` |
| 35 | `vietnamese.py:489` | text_input | `'Base URL' \| key='vn_base', value=os.getenv('OPENAI_BASE_URL', 'https://api.openai.com/v1')` |
| 36 | `vietnamese.py:493` | text_input | `'Model API' \| key='vn_model', value=os.getenv('OPENAI_MODEL', 'gpt-4.1-mini')` |
| 37 | `vietnamese.py:496` | text_input | `'API key' \| type='password'` |
| 38 | `vietnamese.py:501` | checkbox | `'Tôi đồng ý gửi nội dung đến Base URL đã chọn và chấp nhận phí API nếu có (tối đa 3 yêu cầu mỗi video).' \| key='vn_api_consent_v3_' + str((base, m...` |
| 39 | `vietnamese.py:515` | checkbox | `'Dùng tài khoản Codex CLI để viết, rà và sửa lời. Gửi chủ đề, tên cảnh và lời kể, có thể tốn hạn mức.' \| key='vn_codex_consent'` |
| 40 | `vietnamese.py:545` | selectbox | `'Giọng đọc', list(labels) \| format_func=labels.get, key='vn_voice_' + style, index=None if 'vn_voice_' + style in st.session_state else list(label...` |
| 41 | `vietnamese.py:559` | selectbox | `'Thời lượng', list(range(10, 61, 5)) \| key='vn_keep_length', index=None if 'vn_keep_length' in st.session_state else 2, format_func=lambda n: f'{n...` |
| 42 | `vietnamese.py:565` | checkbox | `'Tạo mới, không dùng cache' \| key='vn_keep_fresh'` |
| 43 | `vietnamese.py:577` | button | `'Đang tạo video…' if busy else 'Tạo video MP4' \| type='primary', use_container_width=True, disabled=busy` |
| 44 | `vietnamese.py:700` | video | `str(path)` |
| 45 | `vietnamese.py:393` | multiselect | `f'Chọn {count} cảnh theo thứ tự phát', list(names) \| format_func=names.get, key='studio_clips', disabled=busy` |
| 46 | `vietnamese.py:520` | expander | `'Gợi ý chủ đề từ kho B-roll local'` |
| 47 | `vietnamese.py:707` | download_button | `'Tải MP4', path.read_bytes() \| file_name=path.name, mime='video/mp4', use_container_width=True` |
| 48 | `vietnamese.py:525` | selectbox | `'Chủ đề và số clip có sẵn', list(ideas) \| format_func=lambda x: f'{x} · {ideas[x]} clip'` |
| 49 | `vietnamese.py:527` | button | `'Dùng chủ đề này' \| disabled=busy` |
| 50 | `vietnamese.py:632` | expander | `'Đề cương Hermes và bộ nhớ chất lượng'` |
| 51 | `vietnamese.py:681` | code | `str(job['path']) \| language=None` |
| 52 | `vietnamese.py:656` | expander | `'Chi tiết lỗi'` |
| 53 | `vietnamese.py:657` | code | `log[-1600:]` |
| 54 | `library.py:191` | radio | `'Cách xem', ['Theo ngày', 'Theo chủ đề'] \| horizontal=True, label_visibility='collapsed', key='lib_keep_mode'` |
| 55 | `library.py:297` | download_button | `'Tải tệp', data \| file_name=name, mime=mime, use_container_width=True` |
| 56 | `library.py:94` | expander | `'Lọc theo chủ đề, giọng, thời lượng, nguồn và ngày'` |
| 57 | `library.py:122` | button | `'Xóa bộ lọc' \| on_click=reset` |
| 58 | `library.py:170` | button | `(f'So sánh {number} mục' if number > 1 else 'Mở chủ đề') if group else caption \| key='open_' + row['id'], use_container_width=True, on_click=navig...` |
| 59 | `library.py:284` | video | `data \| format=mime` |
| 60 | `library.py:311` | text_input | `'Thêm thẻ' \| placeholder='Phân cách bằng dấu phẩy'` |
| 61 | `library.py:312` | multiselect | `'Gỡ thẻ', list(r['tags'].values())` |
| 62 | `library.py:313` | form_submit_button | `'Lưu thay đổi' \| use_container_width=True` |
| 63 | `library.py:320` | button | `'Ưu tiên phân tích' if r['state'] == 'pending' else 'Phân tích lại'` |
| 64 | `library.py:342` | expander | `f"Vị trí · {r['online']}/{r['copies']} có thể đọc"` |
| 65 | `library.py:393` | expander | `'Nguồn dữ liệu và tác vụ nền'` |
| 66 | `library.py:466` | button | `'← Quay lại' \| on_click=navigate` |
| 67 | `library.py:289` | audio | `data \| format=mime` |
| 68 | `library.py:345` | code | `p['path'] \| language=None` |
| 69 | `library.py:350` | expander | `'Lời đọc'` |
| 70 | `library.py:357` | button | `'Xem video · ' + run['title'] + ' · ' + run['run'] \| key='used_' + run['run'], on_click=navigate, args=(run['asset'],)` |
| 71 | `library.py:405` | code | `str(store.backup())` |
| 72 | `library.py:407` | text_input | `'Thư mục ngoài dự án' \| placeholder='D:\\Kho video'` |
| 73 | `library.py:408` | form_submit_button | `'Thêm thư mục'` |
| 74 | `library.py:252` | button | `'Xem bản này' \| key='version_' + r['id'], on_click=navigate, args=(r['id'],)` |
| 75 | `library.py:427` | button | `'Bỏ theo dõi · giữ nguyên tệp' \| key='drop_' + src['root']` |
| 76 | `library.py:250` | expander | `'Đối chiếu nội dung'` |
| 77 | `library.py:293` | expander | `'Đọc báo cáo'` |
| 78 | `creative.py:108` | selectbox | `'Kịch bản', list(found) \| key='creative_board', format_func=names.get` |
| 79 | `creative.py:115` | toggle | `'Bản nháp nửa cỡ, nhanh hơn' \| value=True, key='creative_draft'` |
| 80 | `creative.py:119` | button | `'Dựng video' \| type='primary', disabled=busy or bool(problems), key='creative_start'` |
| 81 | `creative.py:84` | dataframe | `[{'Mục': k, 'Điểm': f'{s.points:g}/{RUBRIC[k]}', 'Căn cứ': s.evidence} for k, s in report.scores.items()] \| hide_index=True, width='stretch'` |
| 82 | `creative.py:159` | expander | `'Kit hình đang có'` |
| 83 | `creative.py:90` | expander | `f'Lỗi đã ghi nhận ({len(report.findings)})'` |
| 84 | `creative.py:141` | expander | `'Các cảnh' \| expanded=not finished` |
| 85 | `creative.py:142` | dataframe | `[{'Cảnh': s.id, 'Giây': round(s.duration, 1), 'Hình': s.visual, 'Lời': s.narration, 'Kit': s.kit} for s in board.shots] \| hide_index=True, width='...` |
| 86 | `creative.py:148` | expander | `'Số liệu và nguồn'` |
| 87 | `creative_topic.py:45` | number_input | `'Dừng khi ước tính tới (USD), 0 là không giới hạn', 0.0, 100.0, 0.0, 0.5 \| key='creative_topic_limit'` |
| 88 | `creative_topic.py:90` | text_area | `'Chủ đề' \| max_chars=300, height=80, key='creative_topic', placeholder='Ví dụ: Vì sao cá ở đáy biển sâu lại phát sáng?'` |
| 89 | `creative_topic.py:98` | text_input | `'Phong cách (không bắt buộc)' \| max_chars=200, key='creative_topic_style', placeholder='Ví dụ: hài hước, hoặc bí ẩn như phim tài liệu'` |
| 90 | `creative_topic.py:100` | toggle | `'Dựng luôn bản nháp khi viết xong' \| key='creative_topic_build'` |
| 91 | `creative_topic.py:120` | button | `'Viết kịch bản' \| type='primary', key='creative_topic_start', disabled=busy or bool(missing) or (not agreed)` |
| 92 | `creative_topic.py:109` | button | `'Mở trang Cài đặt' \| on_click=_open_settings, key='creative_topic_settings'` |
| 93 | `creative_topic.py:163` | button | `'Viết tiếp phần còn thiếu' \| key='creative_topic_retry'` |
| 94 | `creative_topic.py:118` | checkbox | `'Tôi đồng ý dùng dịch vụ này cho lượt viết này' \| key=f'creative_topic_paid_{turn}'` |
| 95 | `creative_jobs.py:102` | button | `'Dừng' \| key=key` |
| 96 | `creative_models.py:38` | file_uploader | `'File .glb' \| type=['glb'], key='creative_model_file'` |
| 97 | `creative_models.py:46` | text_input | `'Đường dẫn nguồn (nếu có)' \| key='creative_model_source'` |
| 98 | `creative_models.py:49` | button | `'Thêm vào thư viện' \| disabled=file is None, key='creative_model_add'` |
| 99 | `creative_models.py:61` | dataframe | `[{'Mã': e.id, 'Tên': e.name, 'Cao (m)': e.height, 'Động tác': ', '.join((a.name for a in e.actions)) or 'không có', 'Giấy phép': e.licence, 'Tác gi...` |
| 100 | `creative_models.py:80` | expander | `f'Thư viện mẫu 3D ({len(found)})' \| expanded=False` |
| 101 | `creative_models.py:83` | tabs | `['Thêm mẫu', 'Dùng mẫu']` |
| 102 | `creative_models.py:92` | button | `'Tải 4 khủng long miễn phí (1,4 MB)' \| on_click=_starter, key='creative_model_starter'` |
| 103 | `local_series.py:13` | text_input | `'Chủ đề loạt phim' \| max_chars=100, placeholder='Bí ẩn đại dương'` |
| 104 | `local_series.py:16` | form_submit_button | `'Tạo 5 phim local' \| type='primary'` |
| 105 | `local_series.py:84` | selectbox | `'Loạt phim đã tạo', keys \| key='series_history', format_func=history.get` |
| 106 | `local_series.py:23` | status | `'Đang làm phim trên máy' \| expanded=True` |
| 107 | `local_series.py:99` | video | `str(film)` |
| 108 | `local_series.py:101` | download_button | `f'Tải tập {i + 1}', film.read_bytes() \| file_name=f'Tap-{i + 1}.mp4', mime='video/mp4', key=f'series_dl{i}'` |
| 109 | `sitcom.py:14` | text_input | `'Chủ đề hội thoại' \| max_chars=80, placeholder='Tại sao vàng tăng giá?'` |
| 110 | `sitcom.py:17` | form_submit_button | `'Tạo hoạt hình ba nhân vật' \| type='primary'` |
| 111 | `sitcom.py:68` | video | `str(video)` |
| 112 | `sitcom.py:69` | download_button | `'Tải phim MP4', video.read_bytes() \| file_name=name, mime='video/mp4'` |
| 113 | `sitcom.py:21` | status | `'Đang làm phim' \| expanded=True` |
| 114 | `sitcom.py:88` | expander | `'Xem lời thoại'` |
| 115 | `sitcom.py:80` | expander | `'Kết quả thử giọng'` |
| 116 | `voice_profiles.py:67` | selectbox | `'Hồ sơ trên máy', keys \| key='voice_reference', format_func=lambda k: labels['v3:ref-' + k].replace(' · VieNeu V3 Turbo', '')` |
| 117 | `voice_profiles.py:74` | audio | `wav.read_bytes() \| format='audio/wav'` |
| 118 | `voice_profiles.py:79` | button | `'Nghe so sánh A/B' \| disabled=q.busy() or not text` |
| 119 | `voice_profiles.py:39` | expander | `'Thêm giọng từ âm thanh hoặc video'` |
| 120 | `voice_profiles.py:40` | file_uploader | `'Mẫu WAV, MP3, M4A, FLAC, MP4 hoặc MOV' \| type=['wav', 'mp3', 'm4a', 'flac', 'mp4', 'mov'], key='voice_source'` |
| 121 | `voice_profiles.py:76` | text_area | `'Câu so sánh A/B', 'Vì sao phải kiểm tra trụ sau mưa? Trận mưa lớn vừa rồi đã tạnh hẳn.' \| max_chars=180` |
| 122 | `voice_profiles.py:104` | button | `'Dùng ' + engine \| key='apply_' + prefix, on_click=use_voice, args=(prefix + key,)` |
| 123 | `voice_profiles.py:52` | audio | `sample \| format='audio/wav'` |
| 124 | `voice_profiles.py:53` | text_input | `'Tên hồ sơ' \| max_chars=48` |
| 125 | `voice_profiles.py:54` | text_area | `'Chép đúng lời trong đoạn mẫu' \| max_chars=600` |
| 126 | `voice_profiles.py:55` | checkbox | `'Tôi có quyền sử dụng giọng này làm mẫu.' \| key='rights_' + source.file_id` |
| 127 | `voice_profiles.py:56` | button | `'Lưu hồ sơ' \| disabled=not allowed` |
| 128 | `voice_profiles.py:102` | audio | `audio \| format='audio/wav'` |
| 129 | `voice_trends.py:41` | selectbox | `'Video tham khảo', sorted(rows, key=lambda k: not (t.folder(k) / 'result.json').exists()) \| format_func=lambda k: rows[k]['channel'] + ' · ' + row...` |
| 130 | `voice_trends.py:45` | link_button | `'Xem trên YouTube', 'https://www.youtube.com/watch?v=' + key` |
| 131 | `voice_trends.py:65` | expander | `'Tách giọng, thử A/B và lưu hồ sơ' \| expanded=not result` |
| 132 | `voice_trends.py:66` | checkbox | `'Tôi có quyền sử dụng giọng này làm mẫu.' \| key='trend_rights_' + key` |
| 133 | `voice_trends.py:67` | button | `'Tách nhạc 40 giây đầu' \| disabled=not allowed or q.busy()` |
| 134 | `voice_trends.py:75` | audio | `(dest / 'isolated.wav').read_bytes() \| format='audio/wav'` |
| 135 | `voice_trends.py:81` | text_area | `'Lời mẫu · bỏ trống để Whisper tự chép', args.get('prompt', '') \| key=key + 'prompt', max_chars=400` |
| 136 | `voice_trends.py:82` | text_area | `'Lời câu thử · bỏ trống để Whisper tự chép', args.get('text', '') \| key=key + 'target', max_chars=400` |
| 137 | `voice_trends.py:83` | button | `'Tạo 3 lượt F5 và chấm điểm' \| disabled=not allowed or q.busy()` |
| 138 | `voice_trends.py:58` | expander | `'Chi tiết ba lượt đọc và nhịp giọng'` |
| 139 | `voice_trends.py:94` | selectbox | `'Thể loại ưu tiên', genres \| index=genres.index(t.category(row['title'])), key=key + 'genre'` |
| 140 | `voice_trends.py:95` | button | `'Lưu giọng đã thử cho Auto Trending' \| disabled=not allowed or q.busy()` |
| 141 | `voice_trends.py:63` | audio | `(dest / take['file']).read_bytes() \| format='audio/wav'` |
| 142 | `voice_trends.py:103` | button | `'Dùng giọng đã lưu' \| on_click=use_voice, args=(saved['voice'],)` |
| 143 | `reference.py:24` | expander | `'Blender 3D · Kiếm ảnh trên cầu'` |
| 144 | `reference.py:33` | text_area | `'Mô tả cảnh hoặc dán JSON từ ChatGPT' \| value=EXAMPLE, max_chars=1200, key='blade_text'` |
| 145 | `reference.py:49` | checkbox | `'Viết cảnh bằng ChatGPT' \| key='blade_chat'` |
| 146 | `reference.py:76` | radio | `'Độ phân giải', ['Full HD 1080p', 'Xem thử 540p'] \| horizontal=True, key='blade_res'` |
| 147 | `reference.py:112` | expander | `'Hoạt hình nhân vật · Kiếm ảnh trên mặt hồ' \| expanded=expanded` |
| 148 | `reference.py:118` | radio | `'Ánh sáng', ['Hoàng hôn', 'Đêm trăng'] \| horizontal=True, key='duel_light'` |
| 149 | `reference.py:122` | button | `'Dựng hoạt hình' \| key='duel_start'` |
| 150 | `reference.py:140` | expander | `'Phân tích video mẫu · Tách cảnh và kiểm tra âm thanh' \| expanded=expanded` |
| 151 | `reference.py:146` | selectbox | `'Video cần phân tích', names + [upload] \| key='ref_choice'` |
| 152 | `reference.py:158` | button | `'Phân tích trên máy' \| disabled=choice == upload and file is None, type='primary'` |
| 153 | `reference.py:53` | code | `instruction(brief) \| language=None` |
| 154 | `reference.py:54` | button | `'Gửi mô tả đến ChatGPT qua Codex' \| key='blade_ai'` |
| 155 | `reference.py:71` | checkbox | `'Dùng thông số ChatGPT' \| value=True, key='blade_use'` |
| 156 | `reference.py:75` | code | `json.dumps(plan, ensure_ascii=False) \| language='json'` |
| 157 | `reference.py:84` | button | `'Dựng phim 3D' \| key='blade_render', disabled=plan is None` |
| 158 | `reference.py:107` | video | `str(saved)` |
| 159 | `reference.py:108` | download_button | `'Tải phim 3D', saved.read_bytes(), saved.name, 'video/mp4'` |
| 160 | `reference.py:132` | video | `video` |
| 161 | `reference.py:133` | download_button | `'Tải hoạt hình MP4', video, 'Kiem-anh.mp4', 'video/mp4'` |
| 162 | `reference.py:149` | file_uploader | `'Chọn video MP4' \| type=['mp4'], key='ref_input'` |
| 163 | `product_ad.py:132` | selectbox | `'Phong cách quảng cáo', ['director', 'auto', *STYLES] \| format_func=lambda k: 'AI Art Director · Dựng riêng theo ảnh' if k == 'director' else 'Tự ...` |
| 164 | `product_ad.py:171` | file_uploader | `'Chọn ảnh JPG, PNG, WebP, AVIF hoặc BMP' \| type=['jpg', 'jpeg', 'png', 'webp', 'avif', 'bmp'], key='product_upload', disabled=busy, max_upload_siz...` |
| 165 | `product_ad.py:227` | video | `str(path) \| width=300` |
| 166 | `product_ad.py:228` | download_button | `'Tải MP4', path.read_bytes() \| file_name=f"{('director' if current.get('direction') else current['selection'][0])}-{path.name}", mime='video/mp4',...` |
| 167 | `product_ad.py:106` | expander | `'Kịch bản hình ảnh'` |
| 168 | `product_ad.py:148` | expander | `'Chữ trên video (tùy chọn)'` |
| 169 | `product_ad.py:150` | text_input | `'Tên sản phẩm hoặc thương hiệu' \| max_chars=42` |
| 170 | `product_ad.py:151` | text_input | `'Chữ ở cảnh cận' \| placeholder='Tự chọn theo mẫu', max_chars=48` |
| 171 | `product_ad.py:154` | checkbox | `'Ẩn chữ ở cảnh cận'` |
| 172 | `product_ad.py:155` | text_input | `'Câu kết' \| placeholder='Tự chọn theo cảnh', max_chars=48` |
| 173 | `product_ad.py:158` | checkbox | `'Ẩn tiêu đề'` |
| 174 | `product_ad.py:159` | checkbox | `'Ẩn câu kết'` |
| 175 | `product_ad.py:160` | form_submit_button | `'Áp dụng' \| disabled=busy` |
| 176 | `product_ad.py:222` | button | `'Thử lại'` |
| 177 | `anime.py:9` | expander | `'Anime AI · Từ mô tả đến phim' \| expanded=True` |
| 178 | `anime.py:13` | text_area | `'Kịch bản anime' \| value=anime.EXAMPLE, key='anime_brief', max_chars=1200` |
| 179 | `anime.py:16` | radio | `'Viết phân cảnh', ['Ollama local', 'ChatGPT qua Codex', 'Tự nhập 3 cảnh'] \| horizontal=True, key='anime_planner'` |
| 180 | `anime.py:28` | button | `'Viết 3 cảnh' \| key='anime_plan', disabled=not brief.strip()` |
| 181 | `anime.py:72` | button | `'Dựng anime trên GPU' \| key='anime_start', disabled=not anime.available() or any((len(v.strip()) < 8 for v in shots))` |
| 182 | `anime.py:97` | video | `str(path)` |
| 183 | `anime.py:98` | download_button | `'Tải anime MP4', path.read_bytes(), path.name, 'video/mp4' \| key='anime_dl'` |
| 184 | `anime.py:55` | text_area | `f'Cảnh {i + 1}' \| key=f'anime_line_{i}', max_chars=420, height=83` |

### 8.3 Engine specifications (start command, parameters, outputs, stage lines)

**E-1 VN Studio video job (`vn.jobs`).** Start function: `webui/features/vietnamese.py:Queue.start`. Argv: `[MPT_VN_PYTHON or sys.executable, -X, utf8, -u, -m, vn.jobs, --topic=<topic>, --voice, <voice key>, --seconds, <10..60 step 5>, --out, OUTPUT/Video-<id>.mp4]` plus optional `--story <JOBS>/<id>.input.json` (replaces `--topic`), `--local-options <json>` (keys music 0–40 int, captions bool, dissolve bool, clips list of 64-hex), `--review`. Stdin: only for a second job in the same worker, one JSON line `[argv_tail, report_path]`. Env: `MPT_VN_WRITER` (ollama|openai|codex), `MPT_VN_HERMES` (0|1), `MPT_VN_IDLE_SECONDS` (0 for API/Hermes/Codex/fresh, else 600), `MPT_VN_REPORT=<JOBS>/<id>.qc.json`, `MPT_VN_BASE_URL`/`MPT_VN_MODEL`/`MPT_VN_API_KEY`/`MPT_VN_API_CONFIRMED=1` (API only), `MPT_VN_CODEX_CONFIRMED=1` (Codex only), `MPT_VN_CACHE=<WORK>/runs/<id>` (fresh only). Voice keys: VieNeu `Ly|Ngoc|Doan|Binh|Tuyen|Vinh`, `v3:Quỳnh Anh|v3:Ngọc Linh|v3:Trúc Ly` (+ rest of `TURBO_VOICES`), `f5:<profile>`, `v3:ref-<profile>`, `profile id`. Ids: `YYYYmmdd-HHMMSS-<6hex>`. Output: `OUTPUT/Video-<id>.mp4`; `JOBS/<id>.log`, `<id>.qc.json`, `<id>.done.json` `{ok, seconds}`, `<id>.library.json` (contains `topic`, the only key read by the UI; other keys **unverified**), `<id>.hermes.json`, `<id>.quality.json`, `<id>.input.json`. Stage lines printed as `STEP <name>` (names: `wait_gpu`, `hermes`, `plan`, `search`, `voice`, `listen`, `retry`, `continuity`, `render`, `check`, `rewrite`, `remix`, `finish`) and `TIME <name> <s>s` / `STAGE <name> <s>s` (timing keys: premise, plan, logic, search, initial_voice, initial_check, pairs, retry_1, retry_2, continuity, render, check, rewrite, finish, phones, total). Failure: `traceback.print_exc()` to the log and `ok:false`.

**E-2 CUDA session (`vn.cuda_session`).** Argv: `[MPT_VN_PYTHON, -X, utf8, -m, vn.cuda_session]`. Stdin: one JSON line per request `[name, data, seed]`. Used name here: `"voice"` with data `[[text, dest_wav, speaker]]` and seed `204`. Output: writes `dest_wav`, prints `RESULT <json>`. Timeout 150 s from UI. Other request names: **unverified** (in `vn/cuda_session.py` and `vn/run.py:worker`).

**E-3 Trends (`vn/trends.py`, `vn/trend_audio.py`).**
- Discover: `trends.discover()`; queries `review+phim` and `tom+tat+phim+review` (`sp=CAMSAggE`), keeps titles containing "review", "tóm tắt phim" or "tóm tắt bộ phim", needs `view_count ≥ 1,000,000`, upload within 30 days, not live; stops at 8 videos. Output `WORK/trends/index.json` = `{"updated": <unix>, "videos": [{id,title,channel,upload_date,view_count,duration}]}` (sorted by views). Error if none: "Chưa xác minh được video triệu lượt xem trong 30 ngày." Weekly refresh `refresh()` skips if `updated` < 7 days old.
- Excerpt: `trends.excerpt(key, dest)`: format `140` (AAC), HTTP Range 0–1,100,000 bytes, ffmpeg `-t 40 -ar 44100 -ac 2` → `<WORK/trends/<key>>/excerpt.wav` (deleted after separation).
- Separate: `trends.separate(key)` → `invoke(excerpt.wav, isolated.wav)` = `python -X utf8 -m vn.trend_audio <excerpt> <isolated>` (timeout 300 s, `cwd=ROOT`; return code ≠ 0 → "Không phân tích được mẫu…"). `vn/trend_audio.py:isolate(src,dst)` writes 24 kHz mono WAV.
- Evaluate (three takes): `trends.evaluate(key, start, duration, other, length, prompt, text)`; ranges must not overlap; `profiles.normalize` writes `reference.wav` and `original.wav` into a temp stage with `input.json` = `{id, text, prompt, offsets:[start,duration,other,length]}`; then `python -X utf8 -m vn.trend_audio <stage>` (audition mode). Audition: ASR on reference and original, `prompt`/`text` fall back to ASR text, creates a profile in a stage-local profiles folder, synthesises `take-0..2.wav` (F5, target length × 1.03 / 1.09 / 1.15, seed 204 + 73·i), ASR on takes, similarity to original via `profiles.similarity(embed)`, `comparison.compare`. Writes `result.json` atomically: `{id, reference_similarity, original{…measure}, text, prompt, original_asr, takes[{file, similarity, metrics{seconds…}, errors, …comparison fields}]}`, takes sorted by `(errors, -similarity + …)`. Stage files moved into the trend folder.
- Enroll: `trends.enroll(key, genre)`: best take must have `errors == 0` and `similarity ≥ 0.45` (`profiles.MIN_SIMILARITY`); saves profile `"Trend <key>"` and `approved.json` = `{voice: "f5:<profile>", genre, similarity, metrics(original), updated, sample(input.json)}`. UI: "Lưu giọng đã thử cho Auto Trending".
- Recommend: `trends.recommend(topic, labels)` takes all `*/approved.json` whose voice is in labels, ranks `(genre == category(topic), similarity)`; fallback is the first `f5:` label containing "Ngọc Lan", else None (then `default_voice`). Genre labels: `Hành động, Kinh dị, Tình cảm, Hài, Tổng hợp`.
- Failure record: `WORK/trends/failure.json` `{at, kind}`; pause flag file `WORK/trends/paused`.

**E-4 Voice profiles (`vn/profiles.py`).** `ENGINES = {"v3:ref-": "VieNeu V3 Turbo", "f5:": "F5 Vietnamese"}`. Profile key = fingerprint of (audio, name, transcript) and is the folder name under `WORK/profiles/`. Files: `ref.wav` (the audio as given) and `profile.json` `{"name": ≤48 chars, "text": transcript with 2–85 words}`. `profiles.save` raises "Nhập tên và bản chép đúng lời của đoạn mẫu." on invalid input. Voice id = `<prefix><key>`. Labels: `profiles.labels()` lists profiles under each engine label. A/B (`voice_profiles.py:76-104`): text default "Vì sao phải kiểm tra trụ sau mưa? Trận mưa lớn vừa rồi đã tạnh hẳn.", for each engine prefix `wait_gpu(60)` then `preview(prefix+key, text)`, results kept in session as `compare_<prefix>`, apply button `apply_<prefix>` calls `use_voice`. Similarity threshold `MIN_SIMILARITY = 0.45`. Sample upload rule: at least 3 seconds of speech (`normalize`), upload types WAV MP3 M4A FLAC MP4 MOV.

**E-5 Sitcom (`vn/sitcom.py`).** Start: `python -B -X utf8 -u -m vn.sitcom` with the topic on stdin (≤80 printable chars). Steps: `STEP Viết lời thoại với Ollama` → `script(topic)` calls Ollama model `qwen3.5:4b` (`vn/sitcom.py:79`); writes `story.json` = `[topic, rows]`, rows = `[[who:int, text], …]`; `STEP Thử giọng theo từng vai, chọn bản đọc và căn khẩu hình` → `python -B -X utf8 -m vn.sitcom speech <tmp>` → `cast.json` = `[{voice, rate, pitches:{voice: hz}, scores:{voice: score}}]` per role and `<i>.wav` / `<i>.json` per line; `STEP Dựng hoạt hình và ghép nhạc` → `python -B -X utf8 vn/sitcom_scene.py` in the temp folder → `movie.mp4`. Output `OUTPUT/Sitcom-<12hex>.mp4` and `OUTPUT/Sitcom-<12hex>.json` = `[topic, rows, cast]`. Last stdout line `DONE Sitcom-<hex>.mp4`. Stdout error sentinels: `BUSY` (render lock, timeout 2 s), `OLLAMA` (connection error). Timeouts: speech 900 s, scene 600 s. Lock: `WORK/render.lock`.

**E-6 Local series (`app/creative/local_series.py`).** Start: `python -B -X utf8 -u -m app.creative.local_series <folder>`, topic on stdin. Folder `videos/series-<uuid4hex>` (created by UI). Lock `WORK/render.lock` timeout 5 s. `plan(topic, folder)` writes `<folder>/<i>/story.json` = `[title, rows]` for i = 0..4 and `<folder>/plan.json` (keys include `marine`, which the art step reads, and `calls` = cost ledger). Per episode: `Thử giọng i` → `vn.sitcom speech` in a temp folder, copies `cast.json` to `<folder>/<i>/`; `Dựng phim i` → `python -B -X utf8 app/creative/series_art.py <temp> <folder/i>`, which writes `<folder>/<i>/film.mp4`; `Xong tập i`. Stage lines: `Viết i <title>`, `Thử giọng i`, `Dựng phim i`, `Xong tập i` (1-based). Errors printed as `Error:`/`Timeout:`. Finish = exit code 0. Timeouts: speech 900 s, art 600 s. The Streamlit page copies the stdout lines beginning `Viết `, `Thử giọng `, `Dựng phim `, `Xong tập ` into `progress.log`.

**E-7 Creative CLI (`app/creative/__main__.py`).** Argv: `python -X utf8 -m app.creative (<board.json> | --request <req.json>) --out <DIR> [--write-only] [--draft] [--scale {25,50,67,100}] [--workers N=2] [--no-captions] [--check]`. Request contract: `CreativeRequest` (section 3.1). Stage lines: `<stage> <pct>%` or `<idea_id>: <stage> <pct>%` where stage ∈ `research, ideas, script, storyboard, sound, shots, join, review, done` (labels in `creative_jobs.STAGES`). Output under `DIR`: `<idea_id>/directed.json` (Storyboard), `result.json` (CreativeResult, rewritten after each video), `errors.json` (`{idea_id: message}`, only when planning failed), `<idea_id>/…mp4` and `review/` (quality report). Exit: 0 if any video was made or no error; 1 on `PlannerError`/render error. `--check` prints `OK` or problems. Planner: `llm.guard(role, request)` refuses paid providers unless `allow_paid_api`. Role set: `researcher, ideas, writer, critic, director`. Planner default provider `ollama`, default model `qwen3:14b` (`app/creative/planner/llm.py:91-92`); a separate direct Ollama call inside `llm.py:71` uses `qwen3.5:4b`. Which role uses which model is set by `creative_models.<role>` in config (keys not read). **Conflict between the two defaults is unresolved.** Planner outputs: `Idea` list, `Script`, `Research` (facts with sources), `Cost` ledger (`{stage, provider, usd, estimated}`).

**E-8 Anime (`vn/anime.py`).** Plan: `plan(text, mode)`: mode `local` → Ollama at `anime.py:51` with model `qwen3.5:4b`; mode `codex` → `vn.direction.codex_json`. Schema: object with exactly keys `water`, `fire`, `wind` (strings); validate rejects anything else. Movie: `movie(shots, seed, small, progress)`; requires ≥1,500 MB free in `HOME/outputs`, a non-blocking process lock (`"GPU đang dựng một phim anime khác."`), needs `PY = WORK/anime/env/bin/python` (Windows `Scripts/python.exe`), weights `motion/diffusion_pytorch_model.fp16.safetensors`, `sd/unet/…`, `sd/vae/…`, `sd/text_encoder/model.fp16.safetensors` under `WORK/anime`, and ffmpeg on PATH. Writes `scene.json` = `{shots, seed, small}` in a temp folder, runs the anime worker, which prints `STAGE <text>` (shown as progress) and `PEAK <MiB>`. Output `OUTPUT/Video-<YYYYmmdd-HHMMSS>-<6hex>.mp4`; returns the path, the three key PNGs and peak MiB. `small=True` = 448×256, else 576×320. `seed` default 74136.

**E-9 Product ad (`vn/product_ad.py`, `vn/product_director.py`, `vn/product_styles.py`).** Style keys (`STYLES`): `luxury` (Ánh kim · Nước hoa, trang sức), `tech` (Xung điện · Công nghệ), `beauty`, `food`, `sport`, `home`, `drink`, `fashion`, `studio`. UI options: `director` (AI Art Director), `auto` (auto-pick from product), then the nine keys. Director (`plan(image)`): image thumbnail ≤576 px JPEG q94 sent to Ollama `generate` (model `MODEL` in `product_director.py`, `temperature 0`, `seed 37`, `num_ctx 4096`, `num_predict 380`, `think false`, JSON schema below). Schema fields: `category` (STYLES keys), `material` (`metal, glass, leather, fabric, matte, organic`), `palette` (`PALETTES` keys: `eclipse, ember, orchid, …`; each maps to three hex colours), `motif` (`wave, orbit, silk, sun`), `score` (`ambient 1.2, pulse 0.6, drive 0.3`), `key_light` (`left|right`), `headline` (≤26 chars, Vietnamese, no brand), `tagline` (≤40 chars), `focus0..2` (`[x,y]` ints 0–100), `move0..2` (`push|pull|drift`). Validation: enum check, point check, caption cleanup. Render: `render(data, copy, output, progress, style, direction)`; digest = sha256(image + `[VERSION, style, name, detail, slogan]`), with director direction mixed in (`director-v1`); output `OUTPUT/Quang-cao-<24hex>.mp4`; lock `OUTPUT/.product-ad.lock` (timeout 0). Existing non-empty file is returned without re-render. Copy fields: name ≤42 chars, detail, slogan; hide flags: `hide_detail`, `hide_name`, `hide_slogan`.

**E-10 Reference analysis (`vn/reference.py:analyze`).** Input: MP4 (`ftyp` box check, ≤150 MB upload limit in UI). Output tuple: `(report, jpeg_images, jpeg_wave)`. `report` = `{duration, width, height, source: "studio"|"estimate", audio: {present, peak_dbfs, rms_dbfs, pauses[], bpm_est} | {present: false}, shots: [{id, start, end, duration, checks: []}]}`. Check strings: `Ít chuyển động` (motion mean < 0.002 and length > 1 s), `Rất tối` (mean luma < 14), `Cảnh ngắn` (< 0.75 s). If the record is written, it goes into `JOBS/<stem>.library.json`. Tools: ffmpeg and ffprobe (`_tool`). Lock: none documented.

**E-11 Blender 3D.** Blender 4.5 executable: `MPT_BLENDER`, else `storage/vn/work/blender/blender(.exe)`, else PATH (`app/creative/render.py:63-76`, `vn/cinema.py:10-12`). Scene code: `app/creative/blender/runner.py` (ctx dict). Frame output and the ChatGPT scene step (`Gửi mô tả đến ChatGPT qua Codex`) use Codex CLI. Resolution radio: `Full HD 1080p` / `Xem thử 540p`. Output: `OUTPUT/…mp4`. Stage/progress: Streamlit progress bar; no line protocol verified.

**E-12 Duel animation (`vn/duel.py:render(moon, progress)`).** 540 frames, ffmpeg encode, progress callback to the bar "Đang dựng 540 khung hình…". Output download name `Kiem-anh.mp4`. Palette radio options: **unverified** (`reference.py:118`).

### 8.4 Data shapes resolved this pass
- **Library `assets`**: `id, kind, title, topic, speaker, duration, width, height, body, priority`. `locations`: `path (PK), root, asset, size, mtime, stamp, credit, seen, online`. `exports`: `run (PK), asset, topic, speaker, style, revision, flagged, seen`. `links`: `run, asset, role, scene` (PK run/asset/role/scene). `tags`: `asset, norm, label, origin` (origin `user` or `removed`). `jobs`: `asset (PK), state (default 'pending'), attempts, next, error, version`. `sources`: `root (PK), label, builtin, active, online, error`. `settings(key, value)`.
- **`rows()`** (UI list): all `assets` columns plus `date` (max mtime), `online` (sum), `copies` (count), `state`, `error` (from `jobs`), and derived `tags`, `names`, `sources`, `runs`, `styles`, `versions`. Only `sources.active=1` counted.
- **`related(asset)`** (`vn/library/store.py:218`): returns `runs` = `exports` rows (with `title` from `assets`) where the export's asset is `asset` or its `run` appears in `links` for `asset`; each run has `items` = its `links` rows (role, scene). Filter: asset's location belongs to an active source.
- **Trend** `index.json`, `result.json`, `approved.json`: section E-3.
- **Voice profile**: `profile.json` `{name, text}`, `ref.wav`.
- **Sitcom**: `story.json` `[topic, rows]`, `cast.json` `[{voice, rate, pitches, scores}]`, sidecar `[topic, rows, cast]`.
- **Local series**: `<folder>/plan.json` (`marine`, `calls`), `<folder>/<i>/story.json`, `<folder>/<i>/cast.json`, `<folder>/<i>/film.mp4`, `progress.log`.
- **Product ad direction**: schema in E-9; output file `Quang-cao-<24hex>.mp4` only (no sidecar JSON).
- **Anime**: `scene.json` `{shots:{water,fire,wind}, seed, small}`; output mp4 only; states: `Khởi động mô hình trên máy` → `STAGE` lines → `Dựng ba cảnh, nội suy chuyển động và phối âm` → done. No persistent state file besides the lock.
- **Reference report**: E-10.
- **Creative planner**: `CreativeRequest`, `Idea`, `Script`, `Research`, `Cost` (section 3 and E-7). Note `Idea.estimated_cost_usd` and `Cost.usd`.
- **Ollama default**: the UI text says Qwen 3.5. Code uses `qwen3.5:4b` (VN writer, sitcom, anime, product director, Hermes worker) and `qwen3:14b` as the creative planner default. Unresolved conflict; check which model the Windows machine has.

### 8.5 Feature → new UI route (status: planned)
Routes asked for: `/` (quick create), `/create/{local,creative,batch,sitcom,product,anime}`, `/scripts`, `/characters`, `/voices`, `/library`, `/queue`, `/history`, `/projects/[id]`, `/analysis`, `/trends`, `/settings/[section]`. `/history` is not used by any row yet (the old "Tasks" history maps to `/queue`); flagged for the coordinator.

### 8.5 table (generated from the feature table)

| ID | Area | New UI location | Status |
|---|---|---|---|
| S-001 | Navigation | / (app shell, all routes) | planned |
| S-002 | Navigation | /create/local | planned |
| S-003 | Navigation | / (banner on all pages) | planned |
| S-004 | Navigation | / (status bar) | planned |
| S-005 | Navigation | /create/local | NOT NEEDED — Replaced by two screens: /create/local (Studio Việt) and /create/sources (original pipeline). Both screens reach the options of the old selector. |
| S-006 | Navigation | /create/local (draft store, no keys persisted) | planned |
| S-007 | Overview | / | NOT NEEDED — No home dashboard by product brief. Library counts are on /library (studio/library/summary). |
| S-008 | Overview | / | DONE — Settings → Studio shows GPU name and load (frontend/src/features/settings/MaintenancePanels.tsx:100-106). |
| S-009 | Overview | / | MISSING — Disk free space is not shown in Settings → Studio (only folder paths: MaintenancePanels.tsx:120-130). Needed by the brief. |
| S-010 | Overview | / | NOT NEEDED — Content counts are on /library by product brief. |
| S-011 | Overview | / | NOT NEEDED — Latest videos are on /history by product brief. |
| S-012 | Tasks | /queue | planned |
| S-013 | Tasks | /queue | planned |
| S-014 | Settings | /settings/studio | planned |
| S-020 | Quick create | /create/local | built · UNVERIFIED (Ollama not running here) |
| S-021 | Quick create | /create/local | built · UNVERIFIED (API calls not made) |
| S-022 | Quick create | /create/local | built · UNVERIFIED (no GPU/Hermes here) |
| S-023 | Quick create | /create/local | built · UNVERIFIED (Codex not run) |
| S-024 | Advanced | /create/local | built (suggestions list; empty until library catalog is read) |
| S-025 | Quick create | /create/local | DONE — TOPIC_LIMIT 200 (create-local/state.ts:32); topic field in form.tsx. |
| S-026 | Quick create | /create/local | DONE — Style Tiêu chuẩn / Review phim (state.ts:10, messages styleLabel/styleReviewHelp). |
| S-027 | Quick create | /create/local (picker from /voices) | UNVERIFIED — Voice list built from /studio/voices; VieNeu bundle needed to run (form.tsx:104-111). |
| S-028 | Quick create | /create/local | DONE — Auto voice uses trends.recommend with fallback (app/studio/create/quick.py:92-104). |
| S-029 | Quick create | /create/local | PARTIAL — Backend sends the F5 licence string (app/studio/voices/catalog.py:19,95); create page does not show it. |
| S-030 | Quick create | /create/local | DONE — Seconds 10-60 step 5, default 20 (app/studio/create/local.py:161; models.py:80; state.ts:35; form.tsx:288). |
| S-031 | Quick create | /create/local | DONE — Fresh run flag (state.ts:25,50; index.tsx:123 retry with fresh). |
| S-032 | Script | /scripts | built (script validated against seconds//5 lines) |
| S-033 | B-roll | /create/local | partial: 'Thư viện local' option disabled until library API (agent 07) |
| S-034 | Render | /create/local | DONE — Dissolve switch default on (models.py:54; state.ts:28,53; messages dissolve). |
| S-035 | Render | /create/local | DONE — Captions switch default on (models.py:53; state.ts:27,52). |
| S-036 | Render | /create/local | DONE — Music volume slider 0-40, default 21 (form.tsx:207; models.py:88). |
| S-037 | Render | /create/local | built · start path tested with fake queue; real queue run UNVERIFIED |
| S-038 | Render | /queue | DONE — Progress with stage and elapsed (local-report.tsx:79-85). |
| S-039 | Render | /queue | DONE — Failure details with last 1600 characters (app/studio/create/local.py:435; local-report.tsx:105-111). |
| S-040 | Render | /projects/[id] | DONE — Report lists rewritten and original lines (local-report.tsx:199-215). |
| S-041 | Render | /projects/[id] | PARTIAL — Player of the job result exists (local-report.tsx:36). Fallback to newest output and sample video not found. |
| S-042 | Render | /projects/[id] | DONE — Hermes brief panel (local-report.tsx:66-69). |
| S-043 | Render | /projects/[id] | DONE — Rewritten-line review rows (local-report.tsx:204-215). |
| S-044 | Render | /projects/[id] | DONE — Match status Khớp / Cần nghe lại and similarity (messages.ts:103-104; local-report.tsx:199-201). |
| S-045 | Render | /projects/[id] | DONE — Timings table per stage (local-report.tsx:130-143). |
| S-046 | Layout | /library | planned |
| S-047 | Layout | /analysis | built · report, shots, player and exports; live run UNVERIFIED on this Mac (no GPU-free fake engine on shared servers; checked once on a private server with fake engines) |
| S-048 | Layout | /settings/studio | UNVERIFIED — Needs the VieNeu voice bundle to show or hide the warning. |
| S-050 | Voice | /voices | Xong (nghe thử, có xác nhận trước khi gửi ra dịch vụ ngoài) |
| S-051 | Voice | /voices | Xong |
| S-052 | Voice | /voices | Một phần (qua job API; UNVERIFIED trên Windows CUDA) |
| S-053 | Voice | /voices | Xong (chọn đoạn trên sóng 3–12 s, nghe đoạn cắt trước khi lưu; UNVERIFIED: nhận dạng lời) |
| S-054 | Voice | /voices | Xong |
| S-055 | Voice | /voices | Xong (so sánh có xác nhận; UNVERIFIED với giọng local không có CUDA) |
| S-056 | Voice trends | /trends | planned |
| S-057 | Voice trends | /trends | planned |
| S-058 | Voice trends | /trends | planned |
| S-060 | Script | /scripts | built on /scripts (list, trash, editor, undo, autosave) · LoomLoom UNVERIFIED |
| S-062 | Script | /scripts (per-scene regenerate: not built) | UNVERIFIED — Conflicting rows under one ID in studio.md (see S-062b). |
| S-061 | Script | /scripts | partial: generate runs as background job; real writers UNVERIFIED |
| S-062 | Script | /create/batch | UNVERIFIED — Conflicting rows under one ID in studio.md (see S-062b). |
| S-063 | Script | /create/creative | Một phần |
| S-064 | Script | /create/creative | Một phần |
| S-065 | Voices | /voices | Xong |
| S-066 | Voices | /voices | Xong (hiển thị trạng thái và lý do) |
| S-067 | Voices | /voices | Xong |
| S-070 | Creative | /create/creative | Một phần |
| S-071 | Creative | /create/creative | Một phần |
| S-072 | Creative | /create/creative | Một phần |
| S-073 | Creative | /create/creative | Một phần |
| S-074 | Creative | /create/creative | Một phần |
| S-075 | Creative | /projects/[id] | planned |
| S-076 | Creative | /create/creative | planned |
| S-080 | 3D models | /create/creative | Xong |
| S-081 | 3D models | /settings/studio | planned |
| S-090 | Batch | /create/batch | Một phần. Đã kiểm tra bằng fake engine ở biên (pytest và Playwright với API giả, không dựng video): tạo lô Studio Việt, phim hoạt hình AI, sitcom và kho mạng miễn phí; chạy lần lượt; tiếp tục sau khi dừng giữa chừng không chạy lại video đã có; video lỗi không dừng các video khác; thử lại tạo lượt mới; dừng lô (sitcom dừng thật, Studio Việt và kho mạng không dừng được, lô nói rõ). Trang lô 1920, 1440, 1280, 768, 390 px, sáng và tối: đã xem ảnh. Chưa kiểm tra bằng máy dựng thật. Hàng đợi chưa gom lô theo id cha (07-D)
| S-091 | Batch | /create/batch | Một phần: số video, độ dài, khung hình, phong cách, tự làm luôn, đồng ý trả phí, giới hạn chi phí cho mỗi video. Đồng ý dùng chung cho cả lô, không lưu lại. Khóa chống gửi lặp (idempotency_key) trên POST /studio/batches: cùng khóa cho cùng một lô, khác nội dung bị từ chối (409). UNVERIFIED với AI trả phí thật |
| S-092 | Sitcom | /create/sitcom | planned |
| S-093 | Sitcom | /characters | Một phần (danh sách, sửa, tự chọn giọng theo quy tắc. Khóa giọng chưa tới bản dựng sitcom: chờ 05-D) |
| S-100 | Done in UI | `/create/product` | Photo: jpg, png, webp, avif, bmp up to 32 MB (`product_photo`), decoded by the ad's own decoder. Progress, history, "Tạo bản khác". Render UNVERIFIED (needs Ollama and FFmpeg run). |
| S-101 | Done in UI | `/create/product` | Copy fields with "Ẩn" per line; a blank field lets AI decide. |
| S-102 | Partly, render UNVERIFIED | `/create/product` | Palette, motif and shot moves from the direction are shown. The progress text of the old page is replaced by frame counts. |
| S-103 | Done in UI, real film UNVERIFIED | `/create/anime` (mode "Anime từ mô tả") | Story, three scenes (Ollama, ChatGPT through Codex with consent, or own), seed and size, durable render, history. Scenes show only when needed. Real film needs GPU and models. |
| S-104 | Done in UI, Blender render UNVERIFIED | `/create/anime?mode=scene3d` | Scene read locally or by ChatGPT (consent), nine choices in plain words, Full HD or preview, durable render with real progress, cancel, player, download, history. Blender 4.5 is not on PATH on the test Mac: missing reason shown. |
| S-105 | Done in UI, render UNVERIFIED | `/create/anime?mode=duel` | Light choice, durable render with the frame progress of `vn.duel.render`, player, download, history. Worker tested with a stub; no full render run. |
| S-106 | Not built, never existed | `/analysis` | The old UI had no comparison with an own video; the analysis page covers library or upload, report and exports. |
| S-110 | Library | /library | planned |
| S-111 | Library | /library | MISSING — No group-by-topic view found (label 'Theo chủ đề' absent from frontend library). |
| S-112 | Library | /library | planned |
| S-113 | Library | /library | planned |
| S-114 | Library | /library | planned |
| S-115 | Library | /library | planned |
| S-116 | Library | /projects/[id] | planned |
| S-117 | Library | /settings/storage | planned |
| S-118 | Library | /queue | planned |
| S-120 | Quick create | / | MISSING — No sample video fallback ('VIDEO MẪU') found in frontend or app/studio. |
| S-121 | Process | /settings/studio | planned |
| S-122 | Process | /queue | planned |

### 8.6 Remaining unverified items (and why)
- `app/creative/*` internals not read line by line (about 22k lines): pipeline composition, sound mixing, director prompts, motion2d kits, blender scene code. Why: scope and time. Only entry points, locks, outputs and the contracts were traced.
- VN writer prompts and `vn/plan.py` catalog format (`catalog()` return shape); `vn/library/records.py` `associate` branches beyond the keys listed.
- Trend `trend_audio.py` `__main__` argv parsing (behaviour inferred from callers in `trends.py:invoke`).
- Exact `TURBO_VOICES` keys beyond the three shown (`vn/studio.py:18-24`); `PALETTES` full table; reference palette radio options; creative `STYLES` in `product_ad.py` (the list of keys comes from `vn/product_styles.py` and was read).
- Whether local series, sitcom and anime subprocesses survive a closed browser tab, and whether `vn.jobs` survives a Streamlit restart. Why: needs a live run, which is not allowed here.
- Library `library.json` keys beyond `topic`, and `thumbnail()` output size.
- Hermes runtime (`agent` import inside `hermes_worker.py`) and the Windows Hermes install path.
- Which Ollama model each creative role really uses on the Windows machine (`qwen3:14b` default vs `qwen3.5:4b` direct call).
- `frontend/` tree contents (not reviewed).

### 05-D status (Sitcom and product ad, step 2)

This table adds the Status and New UI location columns for the rows above; the rows themselves are unchanged.

| ID | Status | New UI location | Note |
|---|---|---|---|
| S-092 | Done in UI, render UNVERIFIED | `/create/sitcom` | Topic, local writer, dialogue editing with the engine's limits, cancel, player, files, "Sửa lời và dựng lại", history. Render needs Ollama, voice bundle and NVIDIA GPU: not run on this Mac. |
| S-093 | Partly | `/create/sitcom` (cast strip) | Manual voice per role from the engine's own list; "Máy tự chọn" keeps the engine's casting. Voice preview per line: not supported (no sitcom preview endpoint). |
| Music | Not applicable | — | The old page generated the music itself; no choice was offered. |
| Consent | Not applicable | — | Both engines are local; no paid provider. |

## Trạng thái giọng nói (agent 02, màn /voices)
Bảng gốc không có cột Trạng thái; các dòng dưới đây là trạng thái của tôi. Vị trí mới: `/voices`.

| ID | Trạng thái | Ghi chú |
|---|---|---|
| S-050 | Xong (nghe thử) | Chọn giọng trong danh sách, Space hoặc nút Nghe thử. Giọng của dịch vụ ngoài máy cần xác nhận một lần cho mỗi dịch vụ trong phiên; máy chủ cũng từ chối nếu thiếu xác nhận (402). |
| S-051 | Xong | Câu nghe thử nhiều dòng trên điện thoại, giữ bản nháp. |
| S-052 | Một phần | Nghe thử chạy qua API job, không bấm được khi đang bận. UNVERIFIED trên Windows CUDA. |
| S-053 | Xong | Tệp → chọn đoạn trên sóng (3–12 s, bàn phím) → nghe đoạn cắt → lời thoại → quyền sử dụng → lưu. Sau khi lưu: Nghe thử và So sánh. Mọi thứ ở trên máy này. Chưa đổi tên hoặc xóa hồ sơ: máy chủ chưa hỗ trợ. |
| S-054 | Xong | Danh sách hồ sơ và mẫu tham chiếu từ `/voices/profiles` và `/voices/references`. |
| S-055 | Xong | So sánh 2–4 giọng cùng một câu; “Ẩn tên” để nghe không biết tên. Giọng dịch vụ ngoài máy cần xác nhận. Chỉ số giống viết bằng chữ. UNVERIFIED với giọng local không có CUDA. |
| S-056, S-057, S-058 | Xem mục "Xu hướng giọng" bên dưới | Đã chuyển sang `/trends` (agent 06-B). |

## Nhân vật (agent 02-C, màn /characters)

| ID | Trạng thái | Ghi chú |
| --- | --- | --- |
| CH-1 | Xong | Danh sách, sửa, thêm. Mọi lần ghi gửi kèm số phiên bản đã đọc; nếu danh sách đã đổi ở nơi khác, máy chủ từ chối (409) và màn hình hiện “Tải lại” mà không ghi đè. |
| CH-2 | Xong | Xóa có xác nhận. Nhân vật có sẵn (Bố Bình, Mẹ Ly, Vinh) không xóa được, và màn hình nói rõ điều đó. |
| CH-3 | Xong | Tự chọn giọng theo quy tắc, chạy ngay, không cần GPU. Mỗi vai có lý do bằng lời. Có nút áp dụng từng nhân vật, bỏ qua nhân vật đã khóa. |
| CH-4 | Một phần | Thử giọng bằng máy: chạy nền qua job, tối đa 3 nhân vật chưa khóa. Khi thiếu mô hình V3 Turbo, nút bị tắt và lý do hiện trước khi bấm. UNVERIFIED trên máy có GPU. |
| CH-5 | Một phần | Khóa giọng chỉ áp dụng cho “Tự chọn giọng”. Sitcom và sáng tạo chưa đọc kho nhân vật (`used_by` trống), nên khóa chưa tới các máy đó: chờ 05-D và 05. |
| CH-6 | Xong | Gán giọng: đổi giọng, chọn giọng bằng bộ chọn giọng dùng chung (yêu thích và gần đây trước, nghe thử trong danh sách, trên điện thoại là bảng dưới). |

## Xu hướng giọng (agent 06-B, màn /trends)
Vị trí mới: `/trends`. Backend: `app/studio/trends/**`, `app/controllers/studio/trends.py`. Dữ liệu thử: `frontend/tests/e2e/trends_seed.py`.

| ID | Trạng thái | Ghi chú |
|---|---|---|
| S-056 | Một phần | "Quét ngay" chỉ chạy khi bấm, ghi rõ là gửi đến YouTube; có trạng thái job và thông báo khi lỗi, giữ kết quả cũ. Quét thật UNVERIFIED (cần mạng, không chạy trên máy này). Công tắc hằng tuần ghi cùng tệp `paused` mà bộ hẹn giờ đọc; có kiểm thử. |
| S-057 | Xong (dữ liệu giả) | Danh sách video với kênh, lượt xem, ngày; khung chi tiết; ba lượt thử có trình phát, số liệu, lời Whisper nghe được; độ giống viết bằng số kèm "Đạt mức để lưu" theo ngưỡng của engine. Cảnh báo giấy phép F5 giữ nguyên. |
| S-058 | Một phần | Quyền sử dụng (cùng câu với bản cũ), tách 40 giây, thử 3 lượt với đoạn mẫu và câu thử, lưu cho thể loại, dùng giọng đã lưu. Mọi bước GPU bị tắt kèm lý do trên máy không có GPU; chưa chạy trên máy có GPU (UNVERIFIED). "Đang sử dụng" không hiện: engine không ghi trạng thái này, chỉ chọn giọng theo chủ đề lúc dựng. |

| S-063 | Một phần | `/create/creative`: chủ đề, số phim 1–10, độ dài, khung hình, phong cách, dựng ngay hay chỉ viết; nguồn viết sẵn sàng hay còn thiếu (một lần, có liên kết Cài đặt); số lần gọi dự kiến; đồng ý theo từng lượt; danh sách lần viết với ý tưởng, lỗi và "Làm tiếp phần còn thiếu". Chưa: kịch bản đầy đủ và cảnh trong chi tiết, chưa thấy nguồn trả phí thật (UNVERIFIED). |
| S-064 | Một phần | Giới hạn chi tiêu (USD, 0 là không giới hạn) và giá đọc vào/viết ra của từng nguồn trả phí; server từ chối nếu thiếu giá. Chưa kiểm tra với nguồn trả phí thật. |
| S-070 | Một phần | Tab "Phân cảnh" (`?tab=scenes`): danh sách kịch bản có hình thật lấy từ phim đã dựng (poster), mẫu có sẵn gộp lại. Trình sửa 3 phần: cảnh | hình và xem trước | thuộc tính; chỉ sửa lời đọc, độ dài cảnh và tên (đúng những gì engine nhận). Lưu thành bản mới, bản gốc giữ nguyên, lỗi kiểm tra nhóm theo cảnh, xung đột phiên bản (409) có nút tải lại. Chưa: sửa nhãn trên hình (không có trong dữ liệu chi tiết); "Dựng lại một cảnh" chưa có. Chưa dựng thật: UNVERIFIED. |
| S-071 | Một phần | Dựng bản nháp và dựng bản đầy đủ đều trong giao diện; chặn khi còn lỗi kiểm tra, chưa lưu, hoặc đang dựng. Chưa chạy thật (không dựng phim trong thử nghiệm): UNVERIFIED. |
| S-072 | Một phần | Dừng dựng qua nút "Dừng" (gọi API stop). Chưa thử trên máy có engine: UNVERIFIED. |
| S-073 | Một phần | Tiến trình lấy từ engine (phần trăm 0–1, tên bước, dòng cuối). Engine không báo phần trăm thì hiện tên bước, không đoán. Tiến trình theo từng cảnh chưa tách riêng: engine chỉ báo tổng. |
| S-074 | Một phần | Bảng cảnh đổi thành danh sách cảnh có thời lượng và mô tả hình; số liệu và nguồn hiện trong thuộc tính, có "Chưa kiểm chứng". Chưa có "Số liệu và nguồn" đầy đủ trên màn phim (xem bước 3). |
| S-080 | Xong | Tab "Mô hình 3D": danh sách, thêm .glb (tải lên, giấy phép, người tạo, nguồn, chiều cao), xóa có xác nhận, hướng dẫn. Ảnh xem trước chưa có (engine chưa tạo), hiện "Chưa có ảnh xem trước". |
| S-065 | Xong | Danh sách gộp từ mọi nguồn qua `/voices`. |
| S-066 | Xong (hiển thị trạng thái) | Giọng V3 hiện “Chưa dùng được” kèm lý do khi thiếu mô hình. |
| S-067 | Xong | Ghi chú giấy phép lấy từ `licence`; hồ sơ tự tạo ghi trên máy. |

## 9. 05-Q: creative, series and sitcom (status with proof)

Checked in this round against the old code (`webui/features/creative*.py`, `local_series.py`, `sitcom.py`) and the new code. "Browser" = Playwright or screenshot in this round; "pytest" = test files run here. Anything else is UNVERIFIED.

| ID | Status | New UI location | Proof and what is missing |
| --- | --- | --- | --- |
| S-060 | Done (creative part) | `/create/creative` tab "Phim từ chủ đề" | Topic box on the shared frame; missing topic and writer shown once. Browser 1440/390 dark and light. |
| S-063 | Một phần | `/create/creative` | Consent sits above the one button (paid writers only). Browser: free writer shown. Paid writer UNVERIFIED (no paid source here). |
| S-064 | Một phần | `/create/creative` | Budget and prices shown when paid. Server refuses without prices: pytest `test_creative_write.py`, `test_security_paid_more.py` (5 passed). |
| S-070 | Một phần | `/create/creative?tab=scenes`, `/projects/creative:<film>` | Film panel is a full-width row below the player. Browser: click on a shot moves the player (`frontend/tests/e2e/creative-film.spec.ts`, passed). Scene editor: UNVERIFIED this round. |
| S-071 | Một phần | `/create/creative` | Draft/full choice ("Dựng ngay"), not built here (no render): UNVERIFIED. |
| S-072 | Một phần | `/create/creative`, queue | Topic run is its own queue entry `creative-request:<folder>` with stages, log, cancel, retry = continue (`test_creative_request_queue.py`, 4 passed). Build itself UNVERIFIED (no render). |
| S-073 | Done | `/queue?job=creative-request:…`, film page | Stage labels come from the engine's STAGES table (`engines/creative_jobs.py`); moods and stage names in `messages.ts`. pytest `test_creative_request_queue.py`. |
| S-075 | Một phần | film page panel "Chất lượng" | Score table and findings timeline: code only, UNVERIFIED in browser this round. |
| S-076 | Một phần | `/create/creative` models tab | Unchanged this round: UNVERIFIED. |
| S-090 | Một phần | `/create/creative` "Loạt 5 phim ngắn" | Series section: topic, "Tạo 5 phim", list, state, episodes with video and download (`features/creative/series.tsx`). Read side pytest: `test_creative_series.py` (2 passed). Browser of the section UNVERIFIED. Start runs the local writer and renders: not run here. |
| S-090 continue | Not in old UI | none | The old page (`webui/features/local_series.py`) has no continue for a series: left out on purpose. Topic requests have their own "Làm tiếp phần còn thiếu" (S-093) and it now asks consent again when a paid writer is needed (P-4). |
| S-091 | Một phần | `/create/creative` | Count 1–10 on the page (the engine accepts up to 50): the page keeps the old form limit. |
| S-092 | Một phần | `/create/sitcom` | Topic, characters with voices, dialogue, render button on `CreateFrame`; missing list says why render is off. Browser 1440/768/390 dark and light (screens saved in `ui/shots/05-Q/r1` and `r2`). Render UNVERIFIED (no render). |
| S-093 | Một phần | `/create/sitcom` cast strip | One line says which characters have no V3 voice; character lock and voice picker both shown; aria labels contain the visible text. Tests: `test_sitcom_engine.py`, `test_sitcom_service.py`, `test_creative_voice_lock.py` (98 passed with the creative set). |
| P-4 | Done | `/create/creative` "Làm tiếp phần còn thiếu" | A continue that makes a paid call needs consent again (422 `consent_required` without it). Continue with nothing to write starts without a question. `test_security_paid_more.py`: the strict xfail is now a normal test (5 passed). Queue retry of a paid request also needs the continue route with consent. |

Not done in this round: scene editor and models tab review, series browser check, sitcom render, paid writer checks. Languages: `features/creative/messages.ts`, `features/sitcom/messages.ts` (vi and en); `features/creative/scenes`, `features/projects/creative` moods and stage names moved to messages.
