# Classic Web UI parity inventory (Streamlit → Next.js)

Current status and named checks are in the feature tables. See [Feature parity](../FEATURE_PARITY.md) for the definitions and totals. The architecture notes and widget indexes describe the legacy baseline.

Scope: `webui/Main.py`, `webui/core`, `webui/accounts`, `webui/settings`, `webui/components`, `webui/features/{audio,material,script,subtitle,generation,tasks,loomloom.py}`, `webui/i18n`, `app/controllers`, `app/models`, `app/services`, `app/config`, `app/providers`, `cli.py`, `desktop/`, `docs/video-projects.md`, `docs/development/webui-architecture.md`, `config.example.toml`.
Out of scope (covered by 01-B): `webui/features/{studio,vietnamese,library,creative*,local_series,sitcom,voice_profiles,voice_trends,reference,product_ad,anime}.py`, `vn/`, `app/creative/`.

Verification legend: **V** = read in code during this audit (file:line given). **U** = unverified (named from grep or from file names only; a line-level read is still needed before the row is treated as complete).

Line numbers refer to the worktree at branch `claude/nextjs-studio` as of this audit. They drift as code changes; the feature names and function names are the stable anchors.

---

## 1. Feature table

Columns: **ID** · **Area** · **Feature** (what the user can do; option values listed) · **Old UI location** (file:line) · **Backend function(s)** · **Existing REST** · **State** (config key path `section.key`, or `session:` / `task:` field) · **Needs new API?** · **Cost / safety**.

Conventions used below: "paid" = a provider that bills per generation; "confirm" = an explicit checkbox that must be ticked before submit; "dedupe" = the submit path reuses an already active task id.

### 1.1 Script (LLM) — `webui/Main.py`, `webui/features/script/panel.py`

| ID | Area | Feature | Old UI location | Backend function(s) | Existing REST | State | Needs new API? | Cost / safety | Status | Current evidence |
|---|---|---|---|---|---|---|---|---|---|---|
| C-001 | script | Enter video subject (free text, optional if script given; min/both-empty rule enforced at submit) | `webui/Main.py:562` (`video_subject` text_area), admission `webui/features/generation/admission.py:44` | `admission.prepare_generation_inputs` | `POST /api/v1/videos` (`video_subject`) | `params.video_subject` | no | Both subject and script empty → `GenerationAdmissionError` | DONE | `create-sources/steps/script.tsx:143`. `test_subject_or_script_required` |
| C-002 | script | Script language select: "Auto Detect" (`""`) + every value of `video_languages` | `webui/Main.py:579` (`script_language_select`) | `stable_selectbox`, `webui/core/widgets.py` | `video_language` in request models | `params.video_language`, `ui.*` saved choice (`_saved_ui_choice`) | no | none | DONE | `create-sources/steps/script.tsx:157`. `test_catalogue_lists_script_languages_bgm_sources_and_font_urls` |
| C-003 | script | Script generation backend: `local` (Local LLM) or `loomloom` (Shengsuan Cloud batch) | `webui/Main.py:607` (`script_generation_backend_select`) | `effective_script_generation_backend()` (`webui/core/settings.py`) | none (REST always uses local LLM) | `ui.script_generation_backend` (U: exact key) | no (UI-only choice) | loomloom path costs money; batch | DONE | `create-sources/loomloom/script-writer.tsx:53`. `the script writer stays selected across a reload` |
| C-004 | script | Main LLM provider selector (`_render_main_llm_selector`) — lists configured providers and `custom` endpoint, shows "LLM Batch Backend Notice" when loomloom | `webui/Main.py:529` | `webui/settings/provider_manager.py` (`llm_selector_sections`), `app/models/llm_provider.py` | none | `app.llm_provider` (+ `localized_widget_key("main_llm_provider_select")`) | no | none | PARTIAL | `create-sources/steps/script.tsx:182`. Add the provider picker here. Only Settings changes the provider. Legacy webui/Main.py:529. browser check pending |
| C-005 | script | Paragraph number slider `MIN_SCRIPT_PARAGRAPH_NUMBER`..`MAX_SCRIPT_PARAGRAPH_NUMBER` (schema: 1–10) | `webui/Main.py:619` (`paragraph_number_input`) | `app/services/llm.py` (constants) | request field `paragraph_number` (`VideoScriptParams`) | `params.paragraph_number` | no | none | DONE | `create-sources/steps/script.tsx:225`. `test_preview_is_the_prompt_the_script_step_sends` |
| C-006 | script | Custom script requirements text (max 2000 chars) | `webui/Main.py:629` (`video_script_prompt`) | `app/services/llm.py` prompt builder | `video_script_prompt` (`VideoScriptParams`) | `params.video_script_prompt` | no | none | DONE | `create-sources/steps/script.tsx:233`. `test_preview_is_the_prompt_the_script_step_sends` |
| C-007 | script | Custom system prompt (max 8000) with "Restore Default System Prompt" button and default-equality check | `webui/Main.py:639` (`custom_system_prompt`, `restore_default_system_prompt`) | `llm.DEFAULT_SCRIPT_SYSTEM_PROMPT` | `custom_system_prompt` (`VideoScriptParams`) | `params.custom_system_prompt` | no | Restore only resets the widget; toast "Default System Prompt Restored" | DONE | `create-sources/steps/script.tsx:238`. `test_default_system_prompt_is_the_service_default` |
| C-008 | script | "Preview Final Prompt" button → dialog with rendered prompt (markdown code block) | `webui/Main.py:476-479, 667-676` (`render_script_prompt_preview`, `preview_final_script_prompt`) | `app/services/llm.py` prompt composition (U: exact function) | none | session only | yes: a `POST /api/v1/scripts/preview` or reuse of `/scripts` with dry-run flag (new) | none (no LLM call expected — U) | DONE | `create-sources/steps/script.tsx:254`. `test_preview_is_the_prompt_the_script_step_sends` |
| C-009 | script | Video script text area (editable, help text "Video Script Help") | `webui/Main.py:700-ish` (`video_script`) | `app/services/task.generate_script` (`task.py:497`) | `video_script` in `TaskVideoRequest` | `params.video_script` | no | none | DONE | `create-sources/steps/script.tsx:189`. `test_subject_or_script_required` |
| C-010 | script | Generate script via LLM (`POST /scripts`) — results written into `video_script` | `webui/features/script/panel.py:1-123`, `webui/Main.py` (`_render_script_settings`) | `app/services/llm.generate_video_script` (U: exact name) | `POST /api/v1/scripts` (`llm.py:22`) | `params.video_script` | no | LLM call (paid if remote). Run through `_run_llm_read_operation` (`Main.py:128`) | UNVERIFIED | `create-sources/steps/script.tsx:183`. `test_generate_keeps_script_when_keywords_fail`. Needs a configured writer |
| C-011 | script | Generate video keywords (terms) via LLM, button `auto_generate_terms`; shows spinner, toasts/errors "Video Keywords Generation Failed" | `webui/Main.py:718` (`auto_generate_terms`) | `app/services/llm.generate_video_terms` (U) | `POST /api/v1/terms` (`llm.py:44`) | `params.video_terms`, `session:video_terms` | no | LLM call; needs subject (warning "Please Enter the Video Subject") | DONE | `create-sources/steps/script.tsx:205`. `test_keywords_call_generate_terms_with_the_old_arguments` |
| C-012 | script | Video keywords text area (comma-separated; Aigei variant labels "Aigei Video Keywords") | `webui/Main.py:733` (`video_terms`) | `app/services/task.py:518` (`generate_terms`) | `video_terms` | `params.video_terms` | no | Aigei keywords regenerate in Chinese for Aigei (see C-051) | DONE | `create-sources/steps/script.tsx:199`. `test_keywords_call_generate_terms_with_the_old_arguments` |
| C-013 | script | LoomLoom script generation panel: candidate list, run progress, poll error handling | `webui/features/script/loomloom_panel.py:161` (`render_loomloom_script_generation`), candidates `:27`, progress `:97`, poll error `:69` | `app/services/loomloom.py`, `app/services/loomloom` run API (U) | none (classic UI-only) | `session:loomloom_*` run id; `task.*` after pick | yes | Paid batch cloud; polls remote run; error handling on poll | DONE | `create-sources/loomloom/script-writer.tsx:109`. `test_quote_run_poll_and_candidates` |
| C-014 | script | Pick LoomLoom candidate and apply its script/terms (`_render_loomloom_candidates`) | `webui/features/script/loomloom_panel.py:27` | `webui/features/loomloom.py` (22 lines; helper) | none | `params.video_script`, `params.video_terms` | yes | none | UNVERIFIED | `create-sources/loomloom/script-writer.tsx:153`. Check applying both text and keywords from a mocked candidate. browser check pending |
| C-015 | script | Local script panel (non-LoomLoom) helper `render_local_script_generation`, `render_script_prompt`-style | `webui/features/script/panel.py:1-123` | `app/services/llm.py` | `POST /scripts`, `POST /terms` | session | no | LLM call | DONE | `create-sources/steps/script.tsx:183`. `test_generate_keeps_script_when_keywords_fail` |
| C-016 | script | Social metadata (title/caption) generation for a platform | `app/controllers/v1/llm.py:65` (`/social-metadata`) — classic UI: U (not verified as a visible control in classic UI) | `app/services/llm.generate_social_metadata` (U) | `POST /api/v1/social-metadata` | none | no | LLM call; `platform` (default `tiktok`), `language` (default `auto`) | NOT NEEDED | `app/controllers/v1/llm.py:65`. REST operation only |
| C-017 | script | Dedupe: script/terms generation runs under `runtime_config_lock` via `_run_llm_read_operation` (`Main.py:128-145`); if lock not acquired, read-only snapshot used | `webui/Main.py:128` | `app/config/config.py:305/323` (`runtime_config_lock`, `try_runtime_config_lock`) | — | — | no | Must be preserved in API layer | DONE | `create-sources/steps/script.tsx:183`. `test_busy_config_is_not_waited_for_and_the_caller_gets_a_snapshot_instead` |

### 1.2 Material sources — `webui/features/material/panel.py`, `webui/features/material/video_providers.py`, `webui/settings/material*.py`

Registry: `app/providers/material/registry.py` (`MaterialProviderSpec`, 28 entries; `VIDEO_SOURCE_GROUPS`, `SUPPORTED_VIDEO_SOURCES`, `CLI_VIDEO_SOURCES`, `MATERIAL_DOWNLOAD_SOURCES` at lines 69-78).
Groups: `stock_video`, `ai_video`, `ai_image`, `local`.

| ID | Area | Feature | Old UI location | Backend function(s) | Existing REST | State | Needs new API? | Cost / safety | Status | Current evidence |
|---|---|---|---|---|---|---|---|---|---|---|
| C-020 | material | Video source select, grouped (Stock Video / AI Video / AI Image / Local Material); only configured providers shown ("Provider Configured" / "Provider Configure First") | `webui/features/material/panel.py:80-125` (`video_source_select`, `grouped_selectbox`) | `material_provider_labels()` (`registry.py:81`), `webui/settings/provider_readiness.py` | `video_source` in `VideoParams` (`schema.py:132`) | `params.video_source`, `ui.video_source` | no | none. Unconfigured provider → admission error "Please Select a Valid Video Source" | DONE | `create-sources/steps/image.tsx:91`. `test_every_material_source_and_tts_server_is_listed` |
| C-021 | material | Link "Configure Material Sources" opens settings dialog at material tab | `webui/features/material/panel.py:123`, `webui/settings/navigation.py:45` (`open_material_settings_dialog`) | — | — | `session:settings_dialog_open` | no | none | DONE | `create-sources/steps/image.tsx:109`. `test_unready_source_points_to_its_settings_section` |
| C-022 | material | **Pexels** stock video (key `pexels_api_keys`, required; key error "Please Enter the Pexels API Key") | `webui/features/material/panel.py:105-125`; key field `webui/settings/material.py:180` | `app/providers/material/pexels.py` | `video_source=pexels` | `app.pexels_api_keys` (U: exact key) | no | free; key required | DONE | `create-sources/steps/image.tsx:91`. `test_every_material_source_checks_without_500` |
| C-023 | material | **Pixabay** stock video (key required; error "Please Enter the Pixabay API Key") | same; `webui/settings/material.py:182` | `app/providers/material/pixabay.py` | `video_source=pixabay` | `app.pixabay_api_keys` (U) | no | free; key required | DONE | `create-sources/steps/image.tsx:91`. `test_every_material_source_checks_without_500` |
| C-024 | material | **Coverr** stock video (key required; error "Please Enter the Coverr API Key") | `webui/features/material/admission` (`admission.py:89`); settings `webui/settings/material.py` (U line) | `app/providers/material/coverr.py` | `video_source=coverr` | `app.coverr_api_keys` (U) | no | free; key required | DONE | `create-sources/steps/image.tsx:91`. `test_every_material_source_checks_without_500` |
| C-025 | material | **Aigei** stock video: billing notice, confirm checkbox `aigei_confirm_charge` (required; "Confirm Aigei Charge Required"), Chinese-keyword regenerate button (`aigei_regenerate_chinese_keywords`, disabled without subject), English-keyword caption, key-required caption, asset library link | `webui/features/material/panel.py:127-160`; settings `webui/settings/material.py:AIGEI_WEBUI_UTM` (line 15) | `app/services/aigei.py`, `app/services/material_billing.py` | `confirm_aigei_charge` (`TaskVideoRequest` line ~310) | `session:aigei_confirm_charge`, `app.aigei_api_key` (U) | no | **Paid**. Confirm required; scope = `material_charge_scope` (`video_providers.py:42`) | DONE | `create-sources/steps/image.tsx:91`. `test_aigei_refused_without_consent` |
| C-026 | material | **ClipCloud** AI images/video: price check (`clipcloud_price.py`, "ClipCloud Price Changed" warning), confirm checkbox `Confirm ClipCloud Charge` | `webui/features/material/video_providers.py:94-155`; `webui/features/material/clipcloud_price.py` (86 lines) | `app/services/clipcloud.py` | `confirm_clipcloud_charge` (line ~315) | `session:clipcloud_*`, `app.clipcloud_*` (U) | no | **Paid**; price re-quote on change | UNVERIFIED | `create-sources/steps/image.tsx:96`. `test_changed_price_asks_again`. Needs a live paid source |
| C-027 | material | **Metaso · MiniMax H3** AI video: API key (`metaso_minimax_api_key`), base url, resolution select (`metaso_resolution` options from provider; invalid → error), help links | `webui/settings/material_video.py:34-120`; `webui/features/material/panel.py:200` | `app/services/metaso_minimax.py` | `video_source=metaso_minimax` | `app.metaso_minimax_api_key`, `app.metaso_minimax_base_url`, `app.metaso_minimax_resolution` (U) | no | **Paid** (billing notice "Metaso MiniMax Billing Notice", uploaded-audio variant). Charge estimate via `estimate_paid_material_count` (`video_providers.py:52`) | UNVERIFIED | `create-sources/steps/image.tsx:96`. `test_source_hands_its_choices_to_the_queue`. Needs a live paid source |
| C-028 | material | **OFox AI** video: API key, model name, base URL, upstream vendor select (`byteplus`, `volcengine`, `""`=Auto) | `webui/settings/material_video.py:129-208`; `webui/features/material/panel.py:198` | `app/services/ofox.py` | `video_source=ofox` | `app.ofox_api_key`, `app.ofox_model`, `app.ofox_base_url`, `app.ofox_upstream_vendor` (U) | no | Paid; referral link `OFOX_REFERRAL_URL` (`settings/material.py:19`) | UNVERIFIED | `create-sources/steps/image.tsx:96`. `test_source_hands_its_choices_to_the_queue`. Needs a live paid source |
| C-029 | material | **Infistar AI** video: API key, base url, model select (`render_infistar_model_selector`, invalid model error), spec caption, MiniMax landscape help, billing notice + confirm `infistar_confirm_charge`, charge scope `infistar_charge_scope` | `webui/features/material/video_providers.py:175-250`; settings `material_video.py:341-360` | `app/services/infistar_video.py` | `video_source=infistar` (+ model in settings) | `app.infistar_video_api_key`, `app.infistar_video_base_url`, `app.infistar_video_model` (U) | no | **Paid**; confirm | UNVERIFIED | `create-sources/steps/image.tsx:96`. `test_source_hands_its_choices_to_the_queue`. Needs a live paid source |
| C-030 | material | **ModelFlare** video: key, model select (`render_video_model_selector`), spec caption; billing via generic confirm | `webui/features/material/video_providers.py:200-225`; `app/services/modelflare_video.py` | `app/services/modelflare_video.py` | `video_source=modelflare` | `app.modelflare_*` (U) | no | Paid (U: confirm applies) | UNVERIFIED | `create-sources/steps/image.tsx:96`. `test_source_hands_its_choices_to_the_queue`. Needs a live paid source |
| C-031 | material | **HiAPI** video: key, model, billing confirm `hiapi_confirm_charge`, charge scope `hiapi_charge_scope` | `webui/features/material/video_providers.py:250-268`; settings (U) | `app/services/hiapi_video.py` | `video_source=hiapi`, `confirm_hiapi_charge` (U: field list) | `app.hiapi_*`, `session:hiapi_confirm_charge` | no | **Paid**; confirm | UNVERIFIED | `create-sources/steps/image.tsx:96`. `test_source_hands_its_choices_to_the_queue`. Needs a live paid source |
| C-032 | material | **Jalapeno Cloud** video: key (reuses LLM Jalapeno key when set: "Jalapeno Cloud Video Key Reused"), model select (`_change_jalapeno_model`), base URL with validation ("Jalapeno Cloud Video Invalid Base URL"), resolution select, spec caption showing resolution, billing notice + minimum clip duration note, confirm `jalapeno_confirm_charge`, charge signature `jalapeno_charge_signature` | `webui/settings/material_video.py:473-560`; `webui/features/material/panel.py:186-190`; `video_providers.py:154-170` | `app/services/jalapeno_video.py` | `video_source=jalapeno` | `app.jalapeno_video_*` (U) | no | **Paid**; `video_clip_duration` minimum applies | UNVERIFIED | `create-sources/steps/image.tsx:96`. `test_jalapeno_posts_to_its_own_host_with_the_chosen_model_and_resolution`. Needs a live paid source |
| C-033 | material | **HotAPI** video: billing estimate (min/max counts), uploaded-audio note, confirm `hotapi_confirm_charge` | `webui/features/material/video_providers.py:442-463` | `app/services/hotapi_video.py` | `confirm_hotapi_charge` | `session:hotapi_confirm_charge`, `app.hotapi_*` (U) | no | **Paid** | UNVERIFIED | `create-sources/steps/image.tsx:96`. `test_source_hands_its_choices_to_the_queue`. Needs a live paid source |
| C-034 | material | **WaveSpeed AI** video: API key with required-key error, help text | `webui/settings/material.py:314` (`render_wavespeed_settings`), `video_providers.py`; admission `admission.py:106` | `app/providers/material/wavespeed.py`, `app/services/...` (U) | `video_source=wavespeed` | `app.wavespeed_*` (U) | no | key required; no paid confirm verified (U) | UNVERIFIED | `create-sources/steps/image.tsx:96`. `test_source_hands_its_choices_to_the_queue`. Needs a live paid source |
| C-035 | material | **Volcano Engine Seedance** video: Ark API key (may reuse LLM key: "Reusing LLM API Key"), Seedance model text field, base URL | `webui/settings/material_video.py:248-330`; admission `admission.py:113` | `app/services/volcengine_seedance.py` | `video_source=seedance` (U: exact id) | `app.seedance_*`, `app.volcengine_*`(U) | no | none verified | UNVERIFIED | `create-sources/steps/image.tsx:96`. `test_seedance_posts_the_model_resolution_and_duration_it_is_given`. Needs a live paid source |
| C-036 | material | **MuAPI** AI video: API key, base url, video endpoint, resolution text | `webui/settings/material_video.py:372-460`; `app/services/muapi.py` | `app/services/muapi.py` | `video_source=muapi` | `app.muapi_*` (U) | no | none verified | UNVERIFIED | `create-sources/steps/image.tsx:96`. `test_source_hands_its_choices_to_the_queue`. Needs a live paid source |
| C-037 | material | **useapi.net** AI video (+ Nano Banana images): token field "Please Enter the useapi.net API Token" (admission line ~278), help texts | `webui/features/material/panel.py:204-206`; `app/services/useapi.py` | `app/services/useapi.py` | `video_source=useapi` | `app.useapi_*` (U) | no | Token required; paid features behind useapi charge (see C-060) | UNVERIFIED | `create-sources/steps/image.tsx:96`. `test_source_hands_its_choices_to_the_queue`. Needs a live paid source |
| C-038 | material | **Yir** video: API key, model select (`render_yir_model_selector`), spec caption, billing + confirm `yir_confirm_charge`, scope `yir_charge_scope` | `video_providers.py:269-307`; settings `material_video.py:576-586` | `app/services/yir_video.py` | `video_source=yir`, `confirm_yir_charge` | `app.yir_*` (U) | no | **Paid**; confirm | UNVERIFIED | `create-sources/steps/image.tsx:96`. `test_source_hands_its_choices_to_the_queue`. Needs a live paid source |
| C-039 | material | **Pixel Router** video: API key, model select, spec, billing confirm `pixelrouter_confirm_charge` (+ `render_pixelrouter_charge_confirmation`) | `video_providers.py:310-330, 425-440`; settings `material_video.py:587-597` | `app/services/pixelrouter_video.py` | `confirm_pixelrouter_charge` | `app.pixelrouter_*` (U) | no | **Paid**; confirm | UNVERIFIED | `create-sources/steps/image.tsx:96`. `test_source_hands_its_choices_to_the_queue`. Needs a live paid source |
| C-040 | material | **MartLLM** video: API key, model select, `max_usd` cap display (`{max_usd:g}`), confirm `martllm_confirm_charge` | `video_providers.py:331-355, 466-481`; settings `material_video.py:598+` | `app/services/martllm_video.py` | `confirm_martllm_charge` | `app.martllm_*` (U) | no | **Paid**; spend cap | UNVERIFIED | `create-sources/steps/image.tsx:96`. `test_source_hands_its_choices_to_the_queue`. Needs a live paid source |
| C-041 | material | **ImagineArt** video: API key, model select, spec, billing confirm `imagineart_confirm_charge` | `video_providers.py:359-383, 483-496` | `app/services/imagineart_video.py` | `confirm_imagineart_charge` | `app.imagineart_*` (U) | no | **Paid**; confirm | UNVERIFIED | `create-sources/steps/image.tsx:96`. `test_source_hands_its_choices_to_the_queue`. Needs a live paid source |
| C-042 | material | **Loopling** video: API key (`loopling API Key Help`), billing confirm `loopling_confirm_charge` | `webui/settings/material.py:133` (guide), admission (U) | `app/services/loopling_video.py` | `confirm_loopling_charge` | `app.loopling_*` (U) | no | **Paid**; confirm | UNVERIFIED | `create-sources/steps/image.tsx:96`. `test_source_hands_its_choices_to_the_queue`. Needs a live paid source |
| C-043 | material | **Studio Router** video: model select, spec, billing confirm `studiorouter_confirm_charge`, charge signature | `video_providers.py:386-424` | `app/services/studiorouter_video.py` | `confirm_studiorouter_charge` | `app.studiorouter_*` (U) | no | **Paid**; confirm | UNVERIFIED | `create-sources/steps/image.tsx:96`. `test_source_hands_its_choices_to_the_queue`. Needs a live paid source |
| C-044 | material | **BeatAPI** video: model select (`render_beatapi_model_selector`), billing confirm `beatapi_confirm_charge`, errors for unsupported model | `video_providers.py:498-520`; settings (U) | `app/services/beatapi_video.py` | `confirm_beatapi_charge` | `app.beatapi_*` (U) | no | **Paid**; confirm | UNVERIFIED | `create-sources/steps/image.tsx:96`. `test_source_hands_its_choices_to_the_queue`. Needs a live paid source |
| C-045 | material | **Shengsuan Cloud AI video** (LoomLoom-backed, `loomloom_video.py`): model picker with prices (`LOOMLOOM_VIDEO_MODEL_PRICES`, line 27), coverage plan (`_loomloom_video_coverage_plan`), quote refresh with retry (`_retry_loomloom_video_quote`), capability fetch `load_loomloom_video_capability` (token, force), not CLI-supported | `webui/features/generation/loomloom_video.py:27-482`; `app/services/loomloom.py` | `app/services/loomloom.py` | none (classic-only path; not in REST `video_source` as CLI-unsupported) | `session:loomloom_video_*`, `app.loomloom_*` token (U) | yes (quote, capability, model list) | **Paid**; quote required before submit | DONE | `create-sources/loomloom/index.tsx:78`. `chọn LoomLoom, xem giá, xác nhận rồi bắt đầu`. Quote and confirmation. Live run in C-222. Clip selection in test_choice_is_saved_and_shown |
| C-046 | material | **Codex image** (AI image, OpenAI Codex account): model name, timeout (`codex_image_timeout`, default 300), see OAuth C-120 | `webui/settings/material.py:197-226` | `app/services/codex_image.py`, `app/services/codex_models.py` | `video_source=codex_image` | `app.codex_image_model_name`, `app.codex_image_timeout` | no | account-based, U billing | UNVERIFIED | `create-sources/steps/image.tsx:96`. `test_codex_image_models_come_from_the_codex_catalogue`. Needs Codex login |
| C-047 | material | **OpenAI-compatible image** settings: base URL, API key, model, advanced expander: size, prompt template (`OpenAI Image Size Help`, `OpenAI Image Prompt Template Help`) | `webui/settings/material.py:229-300` | `app/providers/material/image.py` | `video_source=openai_image` (U id) | `app.openai_image_base_url`, `app.openai_image_api_key`, `app.openai_image_model`, `app.openai_image_size`, `app.openai_image_prompt_template` (U exact keys) | no | key required | UNVERIFIED | `create-sources/steps/image.tsx:96`. `test_provider_config_keys_are_on_a_screen_or_listed_as_advanced`. Needs a live paid source |
| C-048 | material | **Useapi image** (Nano Banana) and **ClipCloud image**: help links, shared useapi token | `webui/features/material/panel.py:206-208` | `app/services/useapi.py`, `app/services/clipcloud.py` | `video_source=useapi_image`, `clipcloud_image` (U) | — | no | paid where billed | UNVERIFIED | `create-sources/steps/image.tsx:96`. `test_source_hands_its_choices_to_the_queue`. Needs a live paid source |
| C-049 | material | **Local material** source: upload (`local_video_materials_uploader`, extensions = `material_upload_service.SUPPORTED_MATERIAL_EXTENSIONS`), listing with `GET /video_materials`, selection of existing | `webui/features/material/panel.py:65-79`; `webui/features/generation/staging.py:37` (`save_uploaded_local_materials`) | `app/services/material_upload.py:299` (`save_material_upload`), `app/services/material.py` | `GET /api/v1/video_materials`, `POST /api/v1/video_materials`, `video_materials` in `VideoParams` (line 133) | `session:local_video_materials_uploader`, `params.video_materials` | no | staged upload; validation of image/video; dedupe by digest (`submission.py:24`) | DONE | `create-sources/steps/image.tsx:125`. `a generated file uploads as a material and shows its name count` |
| C-050 | material | **Match materials to script order** checkbox | `webui/features/material/panel.py:232` (`match_materials_to_script`) | `app/services/material.py` (`_SCRIPT_ORDER_MAX_REPLACEMENTS = 2`, line 75) | `match_materials_to_script` | `params.match_materials_to_script` | no | none | DONE | `create-sources/steps/script.tsx:265`. `test_every_shown_option_round_trips_through_restore` |
| C-051 | material | Aigei keyword regeneration (Chinese) and "Aigei Current Keywords Are English" caption | `webui/Main.py:724` | `app/services/aigei.py` | none | `session:aigei_keywords_pending` | yes (keyword regen endpoint) | LLM call; disabled without subject | DONE | `create-sources/steps/script.tsx:209`. `test_keywords_call_generate_terms_with_the_old_arguments` |
| C-052 | material | Material concurrency select (`material_concurrency_select`, `concurrency_options`; help key varies by provider) | `webui/features/material/panel.py:495-506` | `app/services/material.py` (`_DEFAULT_MATERIAL_CONCURRENCY = 1`) | none (config only) | `app.material_concurrency` (U exact) | no | none | DONE | `settings/SettingsField.tsx:28`. `test_int_choice_takes_listed_numbers_and_refuses_others` |
| C-053 | material | Clip rendering concurrency select | `webui/features/material/panel.py:508-518` | `app/services/video.py` (`_CLIP_PROCESSING_CONCURRENCY = 1`) | none | `app.clip_rendering_concurrency` (U) | no | CPU/GPU load | DONE | `settings/SettingsField.tsx:28`. `test_int_choice_takes_listed_numbers_and_refuses_others` |

### 1.3 Uploads (cross-cutting) — `webui/features/generation/staging.py`, `submission.py`, `webui/features/audio/voiceover_panel.py`, `bgm_panel.py`

| ID | Area | Feature | Old UI location | Backend function(s) | Existing REST | State | Needs new API? | Cost / safety | Status | Current evidence |
|---|---|---|---|---|---|---|---|---|---|---|
| C-060 | uploads | Local material uploads: staged into the task directory (`build_uploaded_file_path`, `staging.py:14`) with allowed-extension filter | `webui/features/generation/staging.py:14-37` | `app/services/material_upload.py:235` `_stage_material_upload`, `:299` `save_material_upload` | `POST /api/v1/video_materials` (`video.py:203`) | task dir | no | staged then renamed; rollback on failure (see flow 5) | DONE | `create-sources/steps/image.tsx:125`. `test_uploads_are_staged_into_the_run_and_the_request_is_untouched` |
| C-061 | uploads | Custom voiceover audio upload (`VOICE_MODE_UPLOAD`, `uploaded_audio`), extensions `CUSTOM_AUDIO_EXTENSIONS` = mp3, wav, m4a, aac, flac, ogg (`webui/features/audio/__init__.py:7`) | `webui/features/audio/voiceover_panel.py:46-74` | `app/services/task.resolve_custom_audio_file` (`task.py:571`), `stage_task_audio` (`staging.py:74`) | `custom_audio_file` in `VideoParams` (line 137) | `params.custom_audio_file`, `session:uploaded_audio_file` | no | ffprobe-validated (U); digest dedupe `submission.py:24` | DONE | `create-sources/steps/voice.tsx:90`. `test_uploads_are_staged_into_the_run_and_the_request_is_untouched` |
| C-062 | uploads | BGM upload (`uploaded_bgm_file`): `app/services/bgm.save_bgm_upload` (line 341), filename sanitization `sanitize_upload_filename` (116) | `webui/features/audio/bgm_panel.py` (U exact line) | `app/services/bgm.py` | `POST /api/v1/musics` (`video.py:126`) | `bgm_file`, `app/services/bgm` upload dir | no | validated with ffmpeg (`validate_audio_file`, 253); staged removal on failure (`_remove_staged_file`, 101) | DONE | `create-sources/steps/music.tsx:55`. `test_bgm_upload_is_stored_under_a_new_id_not_the_browser_name` |
| C-063 | uploads | Upload size/type errors shown inline; uploads are checked again at submit | `webui/features/generation/submission.py:29` `stage_generation_uploads` | same | same | — | no | rollback of task-local audio on failure (`submission.py:71-83`) | DONE | `create-sources/steps/image.tsx:125`. `test_rejected_upload_is_a_vietnamese_error_and_leaves_nothing` |

### 1.4 Video output settings — `webui/features/material/panel.py`, `webui/Main.py`

| ID | Area | Feature | Old UI location | Backend function(s) | Existing REST | State | Needs new API? | Cost / safety | Status | Current evidence |
|---|---|---|---|---|---|---|---|---|---|---|
| C-070 | video | Video concat mode: Sequential (`sequential`) / Random (`random`) | `webui/features/material/panel.py:88-125, 217-224` (`video_concat_mode_select`) | `app/services/video.py` concat (U exact) | `video_concat_mode` (`VideoConcatMode`, `schema.py:25`) | `ui.video_concat_mode` (U) | no | none | DONE | `create-sources/steps/image.tsx:161`. `test_every_shown_option_round_trips_through_restore` |
| C-071 | video | Transition mode: None, Shuffle, FadeIn, FadeOut, SlideIn, SlideOut, ZoomIn, ZoomOut | `webui/features/material/panel.py:252-269` (`video_transition_mode_select`) | `app/services/video.py` (U exact) | `video_transition_mode` (`VideoTransitionMode`, `schema.py:30`) | `ui.video_transition_mode` (U) | no | none | DONE | `create-sources/steps/image.tsx:173`. `test_every_shown_option_round_trips_through_restore` |
| C-072 | video | Aspect ratio: Portrait (9:16), Landscape (16:9), Square (only when offered) | `webui/features/material/panel.py:282-310` (`video_aspect_for_<source>`) | `app/services/video_orientation.py` (U) | `video_aspect` (`VideoAspect`, `schema.py:41`) | `ui.video_aspect` per source key | no | Jalapeno/Infistar specs may restrict aspect (U) | DONE | `create-sources/steps/image.tsx:160`. `test_every_shown_option_round_trips_through_restore` |
| C-073 | video | Fit mode: Fill and Crop (`cover`), Fit with Black Bars (`contain`) | `webui/features/material/panel.py:321-332` (`video_fit_mode_select`) | `app/services/video.py` | `video_fit_mode` (`VideoFitMode`, `schema.py:56`) | `ui.video_fit_mode` (U) | no | none | DONE | `create-sources/steps/image.tsx:164`. `test_every_shown_option_round_trips_through_restore` |
| C-074 | video | Image motion: Static Image (`static`), Slow Zoom (`zoom`) | `webui/features/material/panel.py:347-362` (`image_motion_select`) | `app/services/video.py` (`_ZOOM_CACHE_TAG`, line 2171) | `image_motion` (`ImageMotion`, `schema.py:63`) | `ui.image_motion` (U) | no | applies to image materials (`codex_image` etc.) | DONE | `create-sources/steps/image.tsx:165`. `test_every_shown_option_round_trips_through_restore` |
| C-075 | video | Clip duration select (`video_clip_durations`, 1–15 s in REST) | `webui/features/material/panel.py:412-422` (`video_clip_duration_select`) | `app/services/video.py` | `video_clip_duration` (`schema.py:127`, REST `le=15`) | `ui.video_clip_duration` (U) | no | Jalapeno minimum clip duration (C-032) | DONE | `create-sources/steps/image.tsx:174`. `test_source_offers_only_its_own_lengths` |
| C-076 | video | Clip speed slider (`clip_speed_key`, `video_clip_speed`, default 1.0) | `webui/features/material/panel.py:437-444` | `app/services/video.py` | `video_clip_speed` (`schema.py:128`) | `params.video_clip_speed` | no | none | DONE | `create-sources/steps/image.tsx:175`. `test_every_shown_option_round_trips_through_restore` |
| C-077 | video | Number of videos generated simultaneously (`video_count_select`, options `video_count_options`, REST 1–5) | `webui/features/material/panel.py:449-454` | `app/services/task.start` (`task.py:2367`), `webui_task._run_generation` (`webui_task.py:162`) | `video_count` (REST `ge=1, le=5`) | `params.video_count` | no | multiplies paid charges (charge estimate uses count) | DONE | `create-sources/steps/image.tsx:176`. `test_every_shown_option_round_trips_through_restore` |
| C-078 | video | Video encoder: "Default Video Encoder" (`__default__`) + saved codec list | `webui/features/material/panel.py:459-483` (`video_encoder_select`) | `app/services/video.py` (`_SUPPORTED_VIDEO_CODECS` line 113, default `libx264` line 102) | none (config/CLI) | `app.video_codec` (U) | no | encoder availability depends on hardware (no NVIDIA assumed) | DONE | `settings/SettingsField.tsx:28`. `test_null_removes_only_that_line_and_keeps_every_other_line` |
| C-079 | video | Concat timeout / heartbeat | `app/services/video.py:105-109` | `app/services/video.py` | — | config (U key) | no | `ffmpeg concat timeout` default 3600 s | NOT NEEDED | `app/services/video.py:105`. Engine heartbeat and timeout with no page controls |
| C-080 | video | Subtitle timing spring constants (not user-visible) | `app/services/video.py:110-112` | — | — | — | no | internal only | NOT NEEDED | `app/services/video.py:110`. Engine constant with no control |
| C-081 | video | Video render stage heartbeat (not user-visible) | `app/services/video.py:108` | — | — | — | no | internal only | NOT NEEDED | `app/services/video.py:108`. Engine constant with no control |
| C-082 | video | Video cache clean-up is in Settings (see C-150) | — | `app/services/cache_manager.py` | — | — | — | — | DONE | `settings/MaintenancePanels.tsx:15`. `test_cache_clear_touches_only_cache_files` |
| C-083 | video | Max video download bytes 512 MB (`MAX_VIDEO_DOWNLOAD_BYTES`), generated-video retries (2) | `app/services/material.py:64, 70` | `app/services/material.py` | — | internal | no | Download safety | NOT NEEDED | `app/services/material.py:64`. Engine download limit |

### 1.5 Audio — `webui/features/audio/*`, `webui/settings/tts.py`

TTS registry: `app/providers/tts/registry.py` (`TTS_PROVIDER_REGISTRY`, `TTS_PROVIDER_LABELS` at line 133, `TTS_PROVIDER_GROUPS` at line 134). Default provider `DEFAULT_TTS_PROVIDER_ID = "azure-tts-v1"` (line 9). Synthesizer map: `app/services/voice.py:225` `SYNTHESIZERS` (keys listed below). Provider list for the UI is defined only by the registry (U for full list).

SYNTHESIZERS keys (V, `voice.py:225-242`): `azure-tts-v1`, `azure-tts-v2`, `siliconflow`, `gemini-tts`, `mimo-tts`, `minimax-tts`, `elevenlabs`, `fish_audio`, `voxcpm`, `aniwaffle`, `useapi-kling`, `useapi-vids`, `useapi-minimax`, `useapi-mureka`, `chatterbox`, `kokoro`.

| ID | Area | Feature | Old UI location | Backend function(s) | Existing REST | State | Needs new API? | Cost / safety | Status | Current evidence |
|---|---|---|---|---|---|---|---|---|---|---|
| C-090 | audio | Voice mode radio: TTS (`VOICE_MODE_TTS`), Upload voiceover (`VOICE_MODE_UPLOAD`), No voice (`VOICE_MODE_NONE`) | `webui/features/audio/voiceover_panel.py:16-44` (`render_voice_mode`); constants `webui/features/audio/__init__.py:3-5` | `voice.NO_VOICE_NAME = "no-voice"` (`voice.py:36`) | `voice_name` (`"no-voice"` / provider-qualified id) | `session:voice_mode`, `ui.voice_mode`(U) | no | none | DONE | `create-sources/steps/voice.tsx:105`. `test_none_mode_runs_without_voice_and_drops_an_uploaded_file` |
| C-091 | audio | TTS server select (provider id list from registry, grouped) with saved provider and remembered voice per provider (`remember_tts_voice`, `webui/features/audio/tts_providers.py:6`) | `webui/features/audio/panel.py` (`render_audio_settings`, 345 lines) | `app/providers/tts/registry.py` | `voice_name` (qualified `provider:voice`) | `session:remembered_tts_voice`, `ui.tts_server` (U) | no | none | PARTIAL | `create-sources/steps/voice.tsx:119`. `test_every_material_source_and_tts_server_is_listed`. Remember the last voice for each provider. The picker keeps one selection |
| C-092 | audio | Voice select with picker (grouped/search) per provider, MiniMax/Kokoro/Aniwaffle catalogs, locale-aware sample | `webui/features/audio/voice_select.py:70` (`render_voice_select`); `webui/components/voice_select/` | `app/providers/tts/voices.py`, `app/providers/tts/azure_voices.json`, `webui/features/audio/voice_metadata.py` | `GET` voice list: **none in REST** (REST only accepts `voice_name`) | `session:voice_*` | **yes (voice catalog endpoint)** | none | DONE | `create-sources/steps/voice.tsx:119`. `test_search_ignores_accents_and_filters` |
| C-093 | audio | Voice rate slider/number (REST default 1.2; classic default `voice_rate`) | `webui/features/audio/panel.py` (U exact) | `app/services/voice.tts` (`voice.py:654`) | `voice_rate` (`schema.py:144`, REST `1.2` in `AudioRequest`) | `params.voice_rate` | no | none | DONE | `create-sources/steps/voice.tsx:171`. `test_tts_speed_slider_is_bounded_and_accepted_by_request` |
| C-094 | audio | Voice volume slider/number (default 1.0) | `webui/features/audio/panel.py` (U) | `voice.apply_audio_volume` (`voice.py:352`) | `voice_volume` | `params.voice_volume` | no | none | DONE | `create-sources/steps/voice.tsx:130`. `test_tts_provider_hands_voice_rate_and_volume_to_the_queue` |
| C-095 | audio | Voice preview: short sample (`get_voice_preview_sample`, `preview.py:57`), render (`render_voice_preview`, `preview.py:280`), full-length preview reuse (`get_reusable_full_voice_preview`, `preview.py:505`), fingerprint-based cache (`voice_preview_fingerprint`, 84) | `webui/features/audio/preview.py:1-565` | `synthesize_voice_preview` (`preview.py:194`) | none (preview is UI-only) | `session:voice_preview_*`, cached audio (`media_preview.py`, 8 MB cap `MAX_CACHED_AUDIO_BYTES`) | **yes (preview endpoint + audio stream)** | Paid TTS providers: preview calls provider; fingerprint includes provider signature (`get_voice_preview_provider_signature`, 108) | DONE | `create-sources/narration.tsx:68`. `test_cached_audio_is_returned_without_a_job` |
| C-096 | audio | Full voice-over preview matched to script duration (`matching_full_voice_preview_duration`, 448) | `webui/features/audio/preview.py:448` | `preview.py` | none | session | yes | uses script text and rate | DONE | `create-sources/narration.tsx:68`. `test_full_preview_is_staged_into_the_task_folder` |
| C-097 | audio | Edge/Azure TTS v1 (`azure-tts-v1`, no key: "TTS No Key Required") and Azure v2 (key + region) | `webui/settings/tts.py:351` overrides; `webui/settings/tts.py` (Azure section) | `app/providers/tts/azure.py`, `voice.synthesize_edge` | `voice_name` | `azure.*` (config section `[azure]`, `config.example.toml:1244`) | no | v1 free, v2 paid | UNVERIFIED | `create-sources/steps/voice.tsx:119`. `test_tts_provider_hands_voice_rate_and_volume_to_the_queue`. Needs live speech service |
| C-098 | audio | SiliconFlow TTS: key, base URL, voices | `webui/settings/tts.py:240-290` | `app/providers/tts/siliconflow.py` | `voice_name` | `[siliconflow]` (`config.example.toml:1244`) | no | paid | UNVERIFIED | `create-sources/steps/voice.tsx:119`. `test_tts_provider_hands_voice_rate_and_volume_to_the_queue`. Needs live speech service |
| C-099 | audio | Gemini TTS: shared Gemini key (`_render_shared_tts_key("gemini")`, `tts.py:302`), model (`GEMINI_TTS_MODEL` `gemini-3.8-flash-lite-tts`) | `webui/settings/tts.py:302` | `app/providers/tts/gemini.py` | `voice_name` | `app.gemini_api_key` shared (U) | no | paid | UNVERIFIED | `create-sources/steps/voice.tsx:119`. `test_tts_provider_hands_voice_rate_and_volume_to_the_queue`. Needs live speech service |
| C-100 | audio | MiMo TTS: shared MiMo key, model `mimo-v2.5-tts` | `webui/settings/tts.py:304` | `app/providers/tts/mimo.py` | `voice_name` | shared key (U) | no | paid | UNVERIFIED | `create-sources/steps/voice.tsx:119`. `test_tts_provider_hands_voice_rate_and_volume_to_the_queue`. Needs live speech service |
| C-101 | audio | MiniMax TTS: API key (`MiniMax TTS API Key`, password), model select (`MINIMAX_TTS_MODELS`, default `speech-2.8-hd`), voice catalog fetched and cached per (key, endpoint) (`voice_catalog.py:95-114`) | `webui/settings/tts.py:107-180`; `webui/features/audio/voice_catalog.py` | `app/providers/tts/minimax.py` | `voice_name` | `[minimax_tts]` (`config.example.toml:1248`); cache keys `elevenlabs_voices_*`-style (`tts.py:162`) | yes (catalog endpoint) | paid; API key secret | UNVERIFIED | `create-sources/steps/voice.tsx:119`. `test_tts_provider_hands_voice_rate_and_volume_to_the_queue`. Needs live speech service |
| C-102 | audio | ElevenLabs: API key (password), model (`eleven_multilingual_v2`), voices refreshed from API (`voices` cache key `elevenlabs_voices_*`) | `webui/settings/tts.py:140-200`; `[elevenlabs]` (`config.example.toml:1266`) | `app/providers/tts/elevenlabs.py` | `voice_name` | `[elevenlabs]` | yes (catalog) | paid; secret | UNVERIFIED | `create-sources/steps/voice.tsx:119`. `test_tts_provider_hands_voice_rate_and_volume_to_the_queue`. Needs live speech service |
| C-103 | audio | Fish Audio TTS: key, model/voice settings | `webui/settings/tts.py` (U line), `[fish_audio]` (`config.example.toml:1298`) | `app/providers/tts/fish_audio.py` | `voice_name` | `[fish_audio]` | no | paid; secret | UNVERIFIED | `create-sources/steps/voice.tsx:119`. `test_tts_provider_hands_voice_rate_and_volume_to_the_queue`. Needs live speech service |
| C-104 | audio | VoxCPM (self-hosted, `voxcpm`): base URL (`DEFAULT_VOXCPM_BASE_URL`), API key, model id placeholder, reference audio (`VOXCPM_REFERENCE_AUDIO_SESSION_KEY`), prompt audio + prompt text, high-fidelity toggle, separate prompt audio toggle, example mode | `webui/features/audio/voxcpm_panel.py:1-341`; settings `webui/settings/tts.py:316-320`; `[voxcpm]` (`config.example.toml:1323`) | `app/providers/tts/voxcpm.py`, `voice.synthesize_voxcpm` | `voice_name` + `voxcpm_reference_audio` / `voxcpm_prompt_audio` / `voxcpm_prompt_text` passed to `_single_tts` (`voice.py:245-255`) | `[voxcpm]` | yes (reference audio upload, prompt text, toggles) | self-hosted; no paid. Reference audio capped by staging | UNVERIFIED | `create-sources/steps/voice.tsx:38`. `test_generate_hands_the_voxcpm_bytes_to_the_queue`. Needs a running speech server |
| C-105 | audio | Aniwaffle TTS: voice list (`get_aniwaffle_voice_options`, `voice_catalog.py:66`), key/base URL | `webui/features/audio/voice_catalog.py:66`; `[aniwaffle]` (`config.example.toml:1333`) | `app/providers/tts/aniwaffle.py` | `voice_name` | `[aniwaffle]` | no | U paid? | UNVERIFIED | `create-sources/steps/voice.tsx:119`. `test_tts_provider_hands_voice_rate_and_volume_to_the_queue`. Needs live speech service |
| C-106 | audio | Chatterbox (self-hosted): base URL default `http://127.0.0.1:4123/v1`, voices default `default-Female` | `webui/settings/tts.py:30-31`; `[chatterbox]` (`config.example.toml:1279`) | `app/providers/tts/self_hosted.py: synthesize_chatterbox` | `voice_name` | `[chatterbox]` | no | local | UNVERIFIED | `create-sources/steps/voice.tsx:119`. `test_tts_provider_hands_voice_rate_and_volume_to_the_queue`. Needs a running speech server |
| C-107 | audio | Kokoro (self-hosted): base URL `http://127.0.0.1:8880/v1`, voices list (`get_kokoro_voice_options`, `voice_catalog.py:29`) | `webui/settings/tts.py:32-34`; `[kokoro]` (`config.example.toml:1288`) | `self_hosted.synthesize_kokoro` | `voice_name` | `[kokoro]` | no | local | UNVERIFIED | `create-sources/steps/voice.tsx:119`. `test_tts_provider_hands_voice_rate_and_volume_to_the_queue`. Needs a running speech server |
| C-108 | audio | useapi.net voices: Kling (`get_useapi_kling_voice_options`, emotion picker `render_useapi_kling_emotion`), Vids, MiniMax, Mureka (`useapi_panel.py:23-92`) | `webui/features/audio/useapi_panel.py:1-113` | `app/services/useapi_audio.py`, `app/providers/tts/useapi.py` | `voice_name` (`useapi-*`) | `app.useapi_*` (U) | yes (voice catalogs) | paid — see C-111 | DONE | `create-sources/steps/voice.tsx:132`. `test_useapi_kling_voice_emotion_and_reset`. Settings save and reset |
| C-109 | audio | useapi voice charge confirmation: checkbox `useapi_voice_confirm_charge` (`VOICE_CHARGE_KEY`, `useapi_charge.py:12`) | `webui/features/audio/useapi_charge.py:1-70` | `app/services/useapi_audio_billing.py` | `confirm_*`? (U: no explicit REST confirm for useapi voice) | `session:useapi_voice_confirm_charge` | yes (confirm field) | **Paid**; confirm required | DONE | `create-sources/narration.tsx:68`. `test_useapi_voice_consent_contract` |
| C-110 | audio | useapi music (BGM AI) charge confirmation: `useapi_music_confirm_charge` (`MUSIC_CHARGE_KEY`, `useapi_charge.py:13`) | `webui/features/audio/bgm_panel.py:21-100` (`_render_useapi_music_settings`) | `app/services/useapi_music.py` | — | `session:useapi_music_confirm_charge` | yes | **Paid**; confirm required | DONE | `create-sources/steps/music.tsx:103`. `test_useapi_music_model_choice`. Model save |
| C-111 | audio | Charge-bearing audio duration estimate (`duration.py`, 64 lines) used by charge warnings | `webui/features/audio/duration.py:1-64` | `app/services/voice.get_audio_duration` (`voice.py:1110`) | — | — | no | estimate only | PARTIAL | `create-sources/loomloom/index.tsx:70`. `test_coverage_counts_needed_clips_and_shortfall`. Show the script and speed duration range before preview. Measured previews already reach the quote |
| C-112 | audio | Background music (BGM) type: Random, built-in file list, uploaded file, AI music (useapi / Sonilo / ElevenLabs music, U exact list), "None" (BGM off) | `webui/features/audio/bgm_panel.py:100-426` (`render_background_music_settings`) | `app/services/bgm.py` (`should_use_bgm` line 74, `list_bgm_files` line 409); `app/services/sonilo.py`, `app/services/elevenlabs_music.py`, `app/services/useapi_music.py` | `bgm_type` (`random` default), `bgm_file`, `bgm_volume` (default 0.2), `video_music_prompt` (max 2000), `sonilo_bgm_prompt` (max 2000) (`schema.py:145-151`) | `params.bgm_type`, `params.bgm_file`, `params.bgm_volume`; `ui.bgm_*`(U) | yes (list/upload already in REST; AI music generation needs new call) | **Paid** for AI music (confirm, C-110) | DONE | `create-sources/steps/music.tsx:25`. `test_every_bgm_mode_checks_without_500` |
| C-113 | audio | BGM volume slider (default 0.2) | `webui/features/audio/bgm_panel.py` (U exact) | `app/services/voice.apply_audio_volume`, `bgm` mixing in `video.py` | `bgm_volume` | `params.bgm_volume` | no | none | DONE | `create-sources/steps/music.tsx:112`. `test_every_shown_option_round_trips_through_restore` |
| C-114 | audio | Built-in BGM listing and uploaded BGM listing (`GET /musics`, `POST /musics`) | `webui/features/audio/bgm_panel.py` | `app/services/bgm.list_bgm_files` (409), `save_bgm_upload` (341) | `GET /api/v1/musics` (`video.py:480`), `POST /api/v1/musics` (`video.py:505`) | — | no | ffmpeg validation | DONE | `create-sources/steps/music.tsx:76`. `preset music shows the song list and a preview served by the API` |
| C-115 | audio | Uploaded voiceover (custom audio) with volume: `render_uploaded_voiceover` (`voiceover_panel.py:46`) | `webui/features/audio/voiceover_panel.py:46-74` | `task.resolve_custom_audio_file` (`task.py:571`) | `custom_audio_file` | `params.custom_audio_file` | no | staged; reusable preview `_resolve_reusable_voice_preview` (`task.py:629`) | DONE | `create-sources/steps/voice.tsx:130`. `test_uploads_are_staged_into_the_run_and_the_request_is_untouched` |
| C-116 | audio | Audio preview controls (play/download, MIME detection) | `webui/features/audio/preview.py:32` (`detect_audio_mime`), `media_preview.py` | — | `GET /api/v1/stream/...`, `/download/...` (`video.py:620, 686`) | — | yes (preview stream for audio) | none | DONE | `create-sources/narration.tsx:68`. `test_job_runs_and_its_audio_is_cached_and_served` |
| C-117 | audio | Settings → TTS provider options screen: each TTS provider's fields, "No Key Required" captions, base URL placeholders, shared keys reuse | `webui/settings/tts.py:1-393` | `app/providers/tts/registry.py` | none | `[azure]`…`[aniwaffle]` sections (`config.example.toml:1238-1346`) | no | secrets in config only | DONE | `settings/SettingsPage.tsx:299`. `test_provider_links_open_the_right_section_and_provider` |

### 1.6 Subtitles — `webui/features/subtitle/panel.py`, `font_catalog.py`

Defaults: `DEFAULT_SUBTITLE_SETTINGS` (`subtitle/panel.py:15`). Fonts: `font_catalog.py` (`_LANGUAGE_IDS` 14, `_STYLES` 19), `get_all_fonts` (`panel.py:32`).

| ID | Area | Feature | Old UI location | Backend function(s) | Existing REST | State | Needs new API? | Cost / safety | Status | Current evidence |
|---|---|---|---|---|---|---|---|---|---|---|
| C-120 | subtitles | Subtitle enabled toggle (`subtitle_enabled`) | `webui/features/subtitle/panel.py:82-` (U exact line) | `app/services/subtitle.py`, `app/services/voice.create_subtitle` (`voice.py:1021`) | `subtitle_enabled` (`schema.py:153`) | `params.subtitle_enabled` | no | none | DONE | `create-sources/steps/subtitle.tsx:57`. `test_every_shown_option_round_trips_through_restore` |
| C-121 | subtitles | Subtitle position select (`subtitle_position`, config default `ui.subtitle_position`, REST default `bottom`) — values from `config.ui` (U full list: bottom / top / custom) | `webui/features/subtitle/panel.py` | `app/services/video.py` | `subtitle_position` | `ui.subtitle_position` | no | none | DONE | `create-sources/steps/subtitle.tsx:62`. `offers all five subtitle positions when subtitles are on` |
| C-122 | subtitles | Custom position slider (`custom_position`, used when position = custom) | `webui/features/subtitle/panel.py` | `video.py` | `custom_position` (`schema.py:163`) | `params.custom_position` | no | none | DONE | `create-sources/steps/subtitle.tsx:63`. `test_every_shown_option_round_trips_through_restore` |
| C-123 | subtitles | Display mode (`SubtitleDisplayMode` enum, `_get_valid_ui_choice`, `schema.py`) — U exact values | `webui/features/subtitle/panel.py` | `app/services/video.py` | `subtitle_display_mode` | `ui.subtitle_display_mode` | no | none | DONE | `create-sources/steps/subtitle.tsx:84`. `test_every_shown_option_round_trips_through_restore` |
| C-124 | subtitles | Animation (`SubtitleAnimation` enum, e.g. spring) — U exact values | `webui/features/subtitle/panel.py` | `video.py` (spring constants 110-112) | `subtitle_animation` | `ui.subtitle_animation` | no | none | DONE | `create-sources/steps/subtitle.tsx:85`. `test_every_shown_option_round_trips_through_restore` |
| C-125 | subtitles | Font select from `font_catalog` (name e.g. `STHeitiMedium.ttc` default) | `webui/features/subtitle/panel.py`; `font_catalog.py` | `font_dir` (`Main.py`) | `font_name` | `params.font_name` | no | file must exist in font dir | DONE | `create-sources/steps/subtitle.tsx:66`. `the subtitle preview draws with the video's own font file` |
| C-126 | subtitles | Text foreground colour (`#FFFFFF`) | `webui/features/subtitle/panel.py` (`_saved_ui_color`) | — | `text_fore_color` | `params.text_fore_color` | no | none | DONE | `create-sources/steps/subtitle.tsx:68`. `test_every_shown_option_round_trips_through_restore` |
| C-127 | subtitles | Text background colour, or off (`text_background_color: bool or str`, default `False`) | `webui/features/subtitle/panel.py` | — | `text_background_color` | `params.text_background_color` | no | — | DONE | `create-sources/steps/subtitle.tsx:77`. `test_every_shown_option_round_trips_through_restore` |
| C-128 | subtitles | Rounded subtitle background toggle | `webui/features/subtitle/panel.py` | — | `rounded_subtitle_background` | `params.rounded_subtitle_background` | no | none | DONE | `create-sources/steps/subtitle.tsx:86`. `test_every_shown_option_round_trips_through_restore` |
| C-129 | subtitles | Font size (`font_size`, default 60, ≥1) | `webui/features/subtitle/panel.py` | — | `font_size` | `params.font_size` | no | none | DONE | `create-sources/steps/subtitle.tsx:67`. `test_every_shown_option_round_trips_through_restore` |
| C-130 | subtitles | Stroke colour (`#000000`) and stroke width (`stroke_width`, default 1.5, ≥0) | `webui/features/subtitle/panel.py` | — | `stroke_color`, `stroke_width` | `params.*` | no | none | DONE | `create-sources/steps/subtitle.tsx:69`. `test_every_shown_option_round_trips_through_restore` |
| C-131 | subtitles | Reset subtitle settings button (`reset_subtitle_settings`, `panel.py:36`) | `webui/features/subtitle/panel.py:36` | — | — | `ui.*` subtitle keys | no | none | UNVERIFIED | `create-sources/steps/subtitle.tsx:89`. Check reset against the catalogue defaults. browser check pending |
| C-132 | subtitles | Subtitle-only task (`POST /api/v1/subtitle`, stop at subtitle) | `app/controllers/v1/video.py:218` | `app/services/task.generate_subtitle` (`task.py:792`) | `POST /api/v1/subtitle` (`video.py:218`) | task | no | none | NOT NEEDED | `app/controllers/v1/video.py:218`. Subtitle-only submission is a REST operation outside the classic page |
| C-133 | subtitles | Whisper language from configuration, with automatic detection when empty | `app/services/subtitle.py:32` | Whisper transcription | — | `whisper.language` | no | whisper model may be downloaded (see HF blocked note in repo memory; unverified here) | DONE | `create-sources/steps/subtitle.tsx:57`. `test_c133_whisper_gets_the_configured_language_and_writes_the_subtitle`. Whisper uses configuration. Source in app/services/subtitle.py:32 |

### 1.7 Generation — `webui/features/generation/*`

| ID | Area | Feature | Old UI location | Backend function(s) | Existing REST | State | Needs new API? | Cost / safety | Status | Current evidence |
|---|---|---|---|---|---|---|---|---|---|---|
| C-140 | generation | Admission checks before submit (subject/script, voice selection, provider keys, charge confirms, video_source validity, restored-provider check) | `webui/features/generation/admission.py:38-460` (`prepare_generation_inputs`); `GenerationAdmissionError` line 34 | same | REST: pydantic validation (`schema.py`), plus `create_task` (`video.py:232`) | — | no | errors localised via `tr()` | DONE | `create-sources/index.tsx:365`. `test_subject_or_script_required` |
| C-141 | generation | Generate button (`render_generation_controls`, `controls.py:31`; `prepare_generation_task` line 15) | `webui/features/generation/controls.py:1-86` | `submission.submit_generation_from_webui` (`submission.py:182`) | `POST /api/v1/videos` (`video.py:211`) | `session:pending_generation_task_id`, `session:current_generation_task_id`, query param `generation_task` | no | **Dedupe**: if `pending_generation_task_id` still active, rejoin it, no restage (`submission.py:182-195`) | DONE | `create-sources/index.tsx:365`. `test_double_click_rejoins_the_running_task` |
| C-142 | generation | Charge quote / confirmation gate before submit: `confirm_*_charge` for aigei, clipcloud, modelflare, hiapi, hotapi, yir, pixelrouter, martllm, imagineart, loopling, beatapi, studiorouter, plus jalapeno & infistar UI-only | `webui/features/material/video_providers.py:94-520`; REST `schema.py:310-365` | `webui_task._submission_signature` (`webui_task.py:61`) | `confirm_*_charge` booleans (StrictBool) | `session:<provider>_confirm_charge` | no | Confirmation is scoped to a signature of inputs: change of inputs invalidates confirm. Must be preserved | DONE | `create-sources/index.tsx:368`. `test_paid_source_requires_consent` |
| C-143 | generation | Progress: stage list, percent, elapsed, "last successful check" age, remote phases (`progress.py:10-67`, `_STAGES`) | `webui/features/generation/progress.py`, `panel.py:95-120`, `run_view.py:74-283` | `app/services/generation_progress.py` (state sets lines 15-19), `app/services/task.py:467` (`_stage_progress_reporter`) | `GET /api/v1/tasks/{task_id}` (`video.py:403`) — `progress`, `failed_stage`, `error` | `task:state` | no | none | DONE | `queue/JobDetail.tsx:240`. `test_running_task_shows_stages_skipped_ones_and_elapsed` |
| C-144 | generation | Live logs for a running generation (`_render_generation_logs`, `panel.py:75`; buffer `webui_task._MAX_LOG_RECORDS_PER_TASK = 1000`, 20 tasks) | `webui/features/generation/panel.py:75-94` | `webui_task.get_task_logs` (`webui_task.py:156`) | none (logs not exposed over REST) | `app/services/webui_task` in-memory | **yes** (log endpoint / SSE) | none | DONE | `queue/JobDetail.tsx:312`. `test_log_is_redacted_cut_and_absent_after_a_restart` |
| C-145 | generation | "Stop Tracking Generation" button: stops the UI from following the task; it does **not** cancel the render (verified). No true cancel of a running task was found in the classic UI (grep of generation/ and tasks/ for cancel/stop: only this button and `st.stop()` calls) | `webui/features/generation/run_view.py:275` | none (UI-only) | none | `session:current_generation_task_id` cleared | no | Next.js must label it "stop tracking" to match, and decide separately whether to add real cancel (new feature, not parity) | DONE | `queue/JobDetail.tsx:200`. `queue: sections, row detail with log, keys and closing` |
| C-146 | generation | Remote job ID copy button (`_COPY_REMOTE_ID` JS, `panel.py:34`), remote id render | `webui/features/generation/panel.py:34, 168` | — | — | `task.remote_id` (U) | no | none | DONE | `queue/JobDetail.tsx:99`. `test_remote_phase_provider_check_age_and_id` |
| C-147 | generation | Step list per phase titles (`_PHASE_TITLES`, `panel.py:16`) | `webui/features/generation/panel.py:16-33, 95-119` | `progress.generation_steps` (`progress.py:67`) | — | — | no | — | DONE | `queue/JobDetail.tsx:240`. `test_running_task_shows_stages_skipped_ones_and_elapsed` |
| C-148 | generation | Metadata & summary panel: subject, provider labels, video params, activity (`panel.py:131-200`) | `webui/features/generation/panel.py:131-200` | — | `GET /api/v1/tasks/{id}` | — | no | — | PARTIAL | `queue/JobDetail.tsx:240`. `test_running_task_shows_stages_skipped_ones_and_elapsed`. Add the full provider and video parameter summary beside the stages |
| C-149 | generation | Download & open folder: "open task folder" (`run_view.py:29` `open_task_folder`) — desktop/headless aware (`tasks/actions.py:20` `_is_headless_server`) | `webui/features/generation/run_view.py:29`, `webui/features/tasks/actions.py:47` | `tasks.actions.open_task_path` | `GET /api/v1/download/{file}` (`video.py:686`), `GET /api/v1/stream/{file}` (`video.py:620`) | — | no | OS folder open is local-only (cannot be done from browser) | DONE | `projects/ProjectDetail.tsx:154`. `test_folder_opens_once_on_a_desktop_start`. Automatic opening requires desktop mode. Folder opening mocked |
| C-150 | generation | Cross-posting to social platforms after render (upload-post): states `pending`, `processing`, `complete`, `failed` (`app/models/const.py:38-41`), recovery of interrupted cross-posts on startup (`task.recover_interrupted_cross_posts`, `task.py:1487`, `session.py:19` `recover_cross_posts=True`) | `webui/settings/publish.py`; generation output in `run_view.py` | `app/services/task._run_cross_post` (`task.py:1529`), `app/services/upload_post.py` | `cross_post_state`, `cross_post_results`, `cross_post_error` in `TaskStatusData` (`schema.py:428-432`) | `app.upload_post_*` config; `task:cross_post_*` | no (state already in REST) | Publishing externally: must be opt-in per config (`upload_post_auto_upload`) | UNVERIFIED | `queue/JobDetail.tsx:56`. `test_failed_cross_post_keeps_per_video_results_and_error`. Status and failure warning exist. Live publishing needs an account |
| C-151 | generation | LoomLoom batch video path (`loomloom_video.py`), model price, coverage plan, retry | see C-045 | `app/services/loomloom.py` | none | — | yes | paid | UNVERIFIED | `create-sources/loomloom/index.tsx:78`. `test_start_creates_one_background_run_with_key_only_in_secret_env`. Needs paid LoomLoom video |
| C-152 | generation | Re-run from history / restore (see 1.8) | — | — | — | — | — | — | DONE | `history/index.tsx:81`. `test_restore_round_trip_result_checks_back` |
| C-153 | generation | Clip/video count, aspect, materials and voice are all sent in one `TaskVideoRequest` (`schema.py:304-382`) | — | `task.start` (`task.py:2367`) | `POST /api/v1/videos` | — | no | — | DONE | `create-sources/index.tsx:372`. `test_ready_local_request_generates_once` |

### 1.8 Task manager — `webui/features/tasks/*`

| ID | Area | Feature | Old UI location | Backend function(s) | Existing REST | State | Needs new API? | Cost / safety | Status | Current evidence |
|---|---|---|---|---|---|---|---|---|---|---|
| C-160 | tasks | Task manager entry (button in top bar) with active count | `webui/features/tasks/panel.py:1-290` (`render_task_manager_entry`) | `tasks.history._count_processing_tasks` (`history.py:404`) | `GET /api/v1/tasks` | — | no | — | UNVERIFIED | `frontend/src/components/layout/jobs-indicator.tsx:41`. Check queue count changes. browser check pending |
| C-161 | tasks | History list: summaries of recent tasks (limit 20 default; scanning limit 30) with state filter (`_task_state_filter_key`, `history.py:201`) and processing counts | `webui/features/tasks/history.py:212-404`, `panel.py` | `_collect_task_summaries` (`history.py:276`), `_scan_history_tasks` (`history.py:212`) | `GET /api/v1/tasks?page=&page_size=` (`video.py:380`, page_size ≤1000) | — | no (pagination exists) | — | DONE | `history/index.tsx:92`. `history: intro, search, empty filter and result filter` |
| C-162 | tasks | Task time & subject display (truncated to 30 chars: `_format_task_subject`, `history.py:57`) | `history.py:51-63` | — | `TaskStatusData` | — | no | — | UNVERIFIED | `history/index.tsx:60`. Check full title and time in History. browser check pending |
| C-163 | tasks | Task video preview (`render_task_video_preview`, `actions.py:100`) and open video (`open_task_video`, `actions.py:66`) | `webui/features/tasks/actions.py:66-128` | `read_task_video` (`actions.py:29`) | `GET /api/v1/stream/{task}/{file}` | — | no | — | DONE | `projects/ProjectDetail.tsx:154`. `projects: grid, search, open a project, versions and files` |
| C-164 | tasks | Download video with safe filename (`_build_video_download_name`, `history.py:415`; invalid chars pattern, Windows reserved names) | `webui/features/tasks/history.py:415-428` | `task_output_path` (`history.py:93`) | `GET /api/v1/download/{file}` (`video.py:686`) | — | no | path traversal guard (`task_directory`, `history.py:76`) | DONE | `history/index.tsx:76`. `test_content_disposition_keeps_vietnamese_name` |
| C-165 | tasks | Open task folder (`open_task_path`, `actions.py:47`) | `webui/features/tasks/actions.py:47` | — | none | — | no (local OS action) | desktop/headless only | DONE | `projects/ProjectDetail.tsx:154`. `test_reveal_runs_fixed_argv_for_the_folder` |
| C-166 | tasks | Delete task (`delete_task`, `actions.py:128`) → `DELETE /api/v1/tasks/{task_id}` (`video.py:424`); removes task dir with ownership lock | `webui/features/tasks/actions.py:128` | `task_directory_lock` (`task.py:186`) | `DELETE /api/v1/tasks/{task_id}` | — | no | destructive: owned-task deletion via `_DELETE_OWNED_TASK_SCRIPT` (`state.py:31`); confirm required in UI (U exact dialog) | DONE | `queue/JobDetail.tsx:330`. `test_cancel_retry_delete_flow` |
| C-167 | tasks | Restore task settings (`restore_panel.py:1-51` dialog, `restore.py`): reload params into the form; unmet uploads listed (`_get_unmet_restore_upload_requirements`, `restore.py:27`) | `webui/features/tasks/restore_panel.py`, `restore_state.py:20-194` | `_load_task_restore_payload` (`restore.py:60`) | none (script from `GET /tasks/{id}` only indirectly) | `session:task_restore_candidate_id`, `session:task_restore_succeeded` | yes (restore payload endpoint) | Restore **does not** overwrite unsupported providers: `unavailable_restored_provider` (`webui/features/audio/tts_providers.py:24`) | DONE | `create-sources/index.tsx:237`. `test_restore_round_trip_hides_paths_and_lists_gaps` |
| C-168 | tasks | Pending settings preset applied at next rerun (`apply_pending_settings_preset`, `restore_state.py:185`) | `webui/features/tasks/restore_state.py:185` | — | — | `session:settings_preset_*` | no | — | DONE | `create-sources/index.tsx:246`. `a preset handed over in sessionStorage fills the empty draft once` |
| C-169 | tasks | Active generation tracking (`_add_active_generation_task`, `history.py:186`; `_active_generation_tasks` 178) | `webui/features/tasks/history.py:178-199` | — | — | in-memory | no | — | NOT NEEDED | `webui/features/tasks/history.py:178`. Streamlit session tracking replaced by server job IDs |
| C-170 | tasks | Task state normalise (`_normalize_task_state`, `history.py:165`), final video lookup (`_find_final_task_video`, 135) | `history.py` | — | `state` in `TaskStatusData` | — | no | — | DONE | `queue/JobDetail.tsx:240`. `test_lost_studio_worker_is_interrupted` |

### 1.9 Settings dialog — `webui/settings/*`, `webui/Main.py` (`_render_settings_dialog`, line 497-503)

Tabs are created in `webui/settings/dialog.py:68-107` (`st.tabs`, key `settings_tabs_key`). Tab labels (V from the code path, exact labels U): LLM, Material/Video, TTS/Audio, Publish (Upload-Post), Interface, Cache, Key Backup, System, plus Settings Preset in the transfer expander.

| ID | Area | Feature | Old UI location | Backend function(s) | Existing REST | State | Needs new API? | Cost / safety | Status | Current evidence |
|---|---|---|---|---|---|---|---|---|---|---|
| C-180 | settings | Open/close settings dialog (`dismiss_settings_dialog`, `open_settings_dialog`, `navigation.py:28-40`) | `webui/settings/navigation.py` | — | — | `session:settings_dialog_open`, `session:settings_tabs_key` | no | — | NOT NEEDED | `webui/settings/navigation.py:34`. Settings has its own routes |
| C-181 | settings | Remember last tab (`remember_settings_tab`, `navigation.py:60`) | same | — | — | session | no | — | DONE | `settings/SettingsPage.tsx:100`. `the last opened section is opened again from /settings` |
| C-182 | settings | Provider filter / search in provider manager (`on_provider_filter_change`, `navigation.py:192`, `reset_provider_manager_filters` 18) | `webui/settings/provider_manager.py`, `provider_panel.py:1-127` | — | — | session | no | — | DONE | `settings/SettingsPage.tsx:273`. `search across sections finds a field from another section` |
| C-183 | settings | LLM tab: provider select (grouped: 推荐/常用/gateway/etc; 73 registry entries, 8 featured gateways), per-provider API key, base URL, model name, service endpoint selector (`render_service_endpoint_selector`, `webui/settings/llm.py:141`), custom endpoint (`CUSTOM_LLM_ENDPOINT_ID = "custom"`, llm.py:12) | `webui/settings/llm_panel.py:1-478`, `webui/settings/llm.py:1-209` | `app/models/llm_provider.py` (`LLM_PROVIDERS`, `LLM_PROVIDER_CATEGORIES` line 192) | `POST /api/v1/...` none; connection test via `webui/settings/provider_readiness.py` (see C-190) | `app.llm_provider`, `app.<provider>_api_key`, `app.<provider>_base_url`, `app.<provider>_model_name` (U exact per provider spec) | no (config write only) | secret keys; not sent to frontend in plaintext | PARTIAL | `settings/SettingsPage.tsx:299`. `test_catalogue_and_values_without_secret`. Restore the service endpoint menu and custom endpoint shortcut beside manual URL entry |
| C-184 | settings | LLM provider tips per provider (`get_llm_provider_tips`, `llm.py:15`) and error formatting (`format_llm_connection_error`, `llm.py:69`) | `webui/settings/llm.py` | — | — | — | no | — | DONE | `settings/ProviderExtras.tsx:13`. `test_invalid_key_is_explained_in_plain_vietnamese_and_keeps_redacted_detail` |
| C-185 | settings | LLM provider extra fields from spec `extra_fields` (`LLMProviderField`: key name, label_key, secret, default, options) | `webui/settings/llm_panel.py` | `app/models/llm_provider.py` / `app/providers/llm/spec.py` | — | per provider config keys | no | — | DONE | `settings/SettingsPage.tsx:299`. `test_every_field_has_a_place_on_the_screen` |
| C-186 | settings | ChatGPT (account, OAuth) login: start, poll pending login, profiles, account actions, model selector (`render_chatgpt_model_selector`) | `webui/accounts/chatgpt_login.py:1-78`, `chatgpt_models.py` | `app/services/chatgpt_oauth.py`, `chatgpt_auth.py`, `chatgpt_models.py` | none | `app.chatgpt_*` (U), `app.llm_provider=openai_chatgpt` | yes (OAuth start/poll endpoints) | OAuth tokens: secret; never print | UNVERIFIED | `settings/ProviderExtras.tsx:115`. `test_chatgpt_login_start_poll_cancel_disconnect`. Needs a live account sign-in |
| C-187 | settings | Codex (account, OAuth) login and model selector | `webui/accounts/codex_login.py:13`, `codex_models.py:13` | `app/services/codex_oauth.py`, `codex_models.py` | none | `app.codex_*` (U) | yes | secret | UNVERIFIED | `settings/ProviderExtras.tsx:115`. `test_codex_device_flow_shows_code_only`. Needs a live account sign-in |
| C-188 | settings | Kimi Code login: region choice, prepare link, begin/finish/poll/cancel/disconnect | `webui/accounts/kimi_login.py:16-129` | `app/services/kimi_code_oauth.py` | none | `app.kimi_code_*` (U) | yes | secret; cancel and disconnect actions | UNVERIFIED | `settings/ProviderExtras.tsx:115`. `test_kimi_start_uses_only_a_known_region`. Needs a live account sign-in |
| C-189 | settings | Material tab: each material provider's credentials/URLs/guides (see 1.2) plus "Configure Material Sources" navigation | `webui/settings/material.py`, `material_video.py`, `material_panel.py:1-85` | `app/providers/material/registry.py` | none | `app.*` per provider (U) | no | — | PARTIAL | `settings/SettingsPage.tsx:299`. `test_guide_text_comes_from_the_vietnamese_table_first`. Expand the short material tips to include the old setup guides |
| C-190 | settings | Provider readiness/status badges (configured / not configured, Claude verification TTL `CLAUDE_VERIFICATION_TTL = 300`, `provider_readiness.py:42`) | `webui/settings/provider_readiness.py:1-160`; `navigation.py:112-137` | — | none | — | yes if status should be REST | Claude verification is time-limited | DONE | `settings/SettingsPage.tsx:299`. `provider list shows status and search narrows it` |
| C-191 | settings | Connection test buttons for LLM and materials (U: list each `test` button; they call provider APIs) | `webui/settings/llm_panel.py`, `material*.py` (U) | `app/services/llm.py` (U) | none | — | yes (test endpoints) | makes external calls → must confirm UI-only use; mark UNVERIFIED | DONE | `settings/ProviderExtras.tsx:13`. `test_llm_test_runs_once_and_reports_plain_result`. LLM and music checks. No legacy material test identified |
| C-192 | settings | Interface tab: UI language (`ui_language`, `Main.py:284-321`, change triggers rerun and pending `session` content updates), theme/desktop UI options (`render_interface_settings`, `system.py`) | `webui/Main.py:284-321`; `webui/settings/system.py` | `webui/i18n/*.json` (14 locales: az, ca, de, en, es, fr, id, it, ko, pt, ru, tr, vi, zh) | none | `ui.language` (U exact), `ui_language` session | no | — | DONE | `settings/GeneralPanel.tsx:50`. `the language choice lists all 14 interface languages`. 14 choices. Translation completeness unchecked |
| C-193 | settings | Cache tab: video cache stats (file count, total size, oldest date), refresh stats, open cache directory, cleanup range select (`Cache Older Than 7/30/90 Days`, `All Video Cache`), confirm checkbox, "Clean Cache Now" | `webui/settings/system.py:60-160` | `app/services/cache_manager.py` (`get_video_cache_stats` 145, `clean_video_cache` 180, `video_cache_dir` 61) | none | `cache` dir | yes | **Destructive**: confirm checkbox required; validation `_validate_max_age_days` (133) | DONE | `settings/MaintenancePanels.tsx:15`. `test_cache_stats_read_only` |
| C-194 | settings | Diagnostic logging expander: log level select, trace API requests checkbox, "Apply Logging Settings" form submit (`update_logging_options`, `config.py:138`) | `webui/settings/system.py:175-196` | `app/config/config.py:138`, `app/utils/logging_utils` | none | `diagnostics.log_level` (U), `diagnostics.log_requests` (U) | yes (diagnostics get/set) | — | DONE | `settings/SettingsField.tsx:28`. `test_diagnostics_level_written_by_the_studio_is_the_one_that_runs` |
| C-195 | settings | Hide log checkbox (system tab; hides log view) | `webui/settings/system.py:256` | — | — | `ui.hide_log` (U) | no | — | PARTIAL | `queue/JobDetail.tsx:312`. `test_general_section_shows_its_server_fields_except_language`. Honor hide_log in Studio. Settings currently targets the old UI only |
| C-196 | settings | Desktop storage folder (desktop only): text input `desktop_storage_folder`, choose folder button, open folder, save with busy lock (`webui/settings/system.py:215-247`) | `webui/settings/system.py:200-250`; `app/desktop_storage.py` | `app/desktop_storage.py` | none | `ui.*` storage (U) / `app/paths.py` | yes (choose-folder is native-only; web needs text entry) | Restart required message "Storage Folder Restart"; busy state blocks | PARTIAL | `settings/GeneralPanel.tsx:115`. `test_save_writes_the_preference_file_like_the_old_page`. Desktop accepts typed paths. Add native folder selection and opening |
| C-197 | settings | Publish (Upload-Post) tab: enable checkbox, API key (password, help link `UPLOAD_POST_API_KEYS_URL`), profile username (help link `UPLOAD_POST_MANAGE_USERS_URL`), platforms multi-select, YouTube privacy status select, YouTube "Made for kids" (`False/True` → labels), auto-publish checkbox | `webui/settings/publish.py:1-197` | `app/services/upload_post.py` | none | `app.upload_post_enabled`, `app.upload_post_api_key`, `app.upload_post_username`, `app.upload_post_platforms` (U), `app.upload_post_youtube_privacy_status`, `app.upload_post_auto_upload` (U exact) | yes (save) | **Outward-facing**: auto-upload publishes externally — keep explicit enable | DONE | `create-sources/steps/export.tsx:21`. `test_publish_fields_save_and_old_ui_reads_them` |
| C-198 | settings | Key backup: export keys (`moneyprinterturbo-keys.json`, schema `moneyprinterturbo.key-backup` v1), import keys (file uploader), summary count, warning text | `webui/settings/transfer.py:326-389`; constants lines 21-23 | `_build_key_backup_payload` (146), `_parse_key_backup` (176), `_apply_key_backup` (268) | none | all config sections except `ui` (`KEY_BACKUP_EXCLUDED_SECTIONS`, line 72) | yes | **Secret export**: file contains credentials; keep behind explicit action | DONE | `settings/BackupPanel.tsx:22`. `test_key_backup_from_streamlit_ui_is_read` |
| C-199 | settings | Settings preset export (`moneyprinterturbo-settings.json`, schema `moneyprinterturbo.settings-preset` v1, excludes `PRESET_EXCLUDED_PARAM_KEYS`) and import (≤ 2 MB, `MAX_SETTINGS_TRANSFER_BYTES`) | `webui/settings/transfer.py:211-322, 284-325` | `_build_settings_preset_payload` (211), `_parse_settings_preset` (237), `_load_transfer_payload` (156) | none | `params` snapshot | yes | Import validates schema & version; rejects unsupported providers via `unavailable_restored_provider` | DONE | `create-sources/index.tsx:253`. `replacing the draft applies the preset and lists what was not applied` |
| C-200 | settings | Credentials in presets excluded: `CREDENTIAL_KEY_SUFFIXES`, `CREDENTIAL_COMPANION_KEYS` (`transfer.py:38-66`) | same | same | — | — | — | secrets never in preset | DONE | `settings/BackupPanel.tsx:22`. `test_export_leaves_secrets_out_by_default` |
| C-201 | settings | Setting "Languages" for UI and content (`locales` from `webui/i18n/*.json`) | `webui/Main.py:284-321`, `webui/core/session.py:156` | `session_translators` | — | — | no | — | DONE | `settings/GeneralPanel.tsx:50`. `the language choice lists all 14 interface languages`. 14 choices. Translation completeness unchecked |
| C-202 | settings | Save path for every settings widget: `save_setting_from_widget` (`webui/core/widgets.py`) → `_set_runtime_config` (`webui/core/settings.py:27`) → `update_config_nonblocking` (`config.py:93`) | `webui/core/widgets.py`, `webui/core/settings.py` | `app/config/config.py` | none | config sections | no | Pending/atomic semantics (flow 4) | DONE | `settings/SettingsPage.tsx:64`. `test_busy_lock_queues_edit_and_writes_nothing` |
| C-203 | settings | Desktop-only paths and "is_desktop" branching (`Main.py:109`; `is_desktop` param into dialog) | `webui/Main.py:109`, `webui/settings/dialog.py` | `app/desktop_storage.py`, `desktop/` (Tauri shell) | — | — | no | — | PARTIAL | `settings/GeneralPanel.tsx:82`. `test_read_outside_desktop_app_says_not_available`. Connect desktop mode to the launcher so storage and automatic opening activate |
| C-204 | settings | Publish → auto cross-post result tracking and recovery (see C-150) | `webui/core/session.py:19` | `task.recover_interrupted_cross_posts` | — | — | no | — | DONE | `app/asgi.py:46`. `test_fastapi_startup_recovers_interrupted_cross_posts`. Interrupted posts fail without automatic republishing |

### 1.10 Other entry points, updates, onboarding, i18n

| ID | Area | Feature | Old UI location | Backend function(s) | Existing REST | State | Needs new API? | Cost / safety | Status | Current evidence |
|---|---|---|---|---|---|---|---|---|---|---|
| C-210 | misc | Top bar brand + update available indicator (`_render_brand`, `_render_pending_version_check`, `_render_top_bar`) | `webui/Main.py:171-272` | `app/services/version_checker.py:41` (`get_available_update`), `poll_available_update` (212), `AsyncUpdateChecker` (111) | none | version checker | yes (update status endpoint) | network call to version source (U URL) | UNVERIFIED | `frontend/src/components/layout/shell-notices.tsx:51`. `test_notices_show_only_low_disks_and_a_real_update`. Live release lookup needs network access |
| C-211 | misc | Guided tour targeting provider controls | `webui/Main.py:367-473` (`render_onboarding_tour`) | — | — | `session:ONBOARDING_*` | no (UI-only; port to front-end) | — | PARTIAL | `create/guide.tsx:18`. `is there on the first visit and stays away once it is closed`. The guide links to settings but lacks the guided steps targeting controls |
| C-212 | misc | "Video tiếng Việt" top-bar button switching to VN studio (`?studio=vn`) | `webui/Main.py:273-275` | — | — | query param | out of scope (01-B) | — | NOT NEEDED | `webui/Main.py:273`. Studio is already open. Local creation has a route |
| C-213 | misc | Final prompt preview dialog (see C-008) | `webui/Main.py:476-479` | — | — | — | — | — | DONE | `create-sources/steps/script.tsx:254`. `the final script prompt is shown inline from the server's preview` |
| C-214 | misc | Task restore confirmation dialog (`_render_task_restore_dialog`, `Main.py:162-168`) | `webui/features/tasks/restore_panel.py` | — | — | — | yes | — | DONE | `create-sources/index.tsx:575`. `with a draft that has content, the user is asked inline before it is replaced` |
| C-215 | misc | Startup & CLI: `python cli.py` (2115 lines): headless generation for all `video_source` values in `CLI_VIDEO_SOURCES` (`registry.py:74`) | `cli.py` | `app/services/task.start`, `app/services/video_project.py` (`VideoProject`, `main` 928) | — | — | no | CLI not used by UI; must still work | NOT NEEDED | `cli.py:283`. Independent command line |
| C-216 | misc | Desktop shell (Tauri `desktop/src-tauri`, `backend.py`, `ui/`) | `desktop/` | `desktop/backend.py` (launches FastAPI) | — | — | yes (desktop must load Next.js build) — UNVERIFIED how desktop loads UI | — | MISSING | `desktop/backend.py:13`. Launch Studio in the desktop shell. It still imports Streamlit. See C-233 for the marker |

### 1.11 LoomLoom (cloud batch) — `webui/features/loomloom.py`, `loomloom_panel.py`, `app/services/loomloom.py`

| ID | Area | Feature | Old UI location | Backend function(s) | Existing REST | State | Needs new API? | Cost / safety | Status | Current evidence |
|---|---|---|---|---|---|---|---|---|---|---|
| C-220 | loomloom | Account/credential token (`loomloom` token; "Shengsuan Cloud API Key Help/Placeholder/Reused") | `webui/settings/material_video.py:221-240` | `app/services/loomloom.py` | none | `app.loomloom_api_token` (U) | yes | secret | DONE | `settings/SettingsPage.tsx:299`. `test_provider_keys_named_by_the_old_pages_are_on_the_screen` |
| C-221 | loomloom | Batch script run: create run, poll, candidates, errors | `webui/features/script/loomloom_panel.py:161-351` | `app/services/loomloom.py` | none | session + remote | yes | paid | UNVERIFIED | `create-sources/loomloom/script-writer.tsx:118`. `test_quote_run_poll_and_candidates`. Needs paid LoomLoom script service |
| C-222 | loomloom | Batch video run and quote | `webui/features/generation/loomloom_video.py` | `loomloom.py` | none | session | yes | paid; quote required | UNVERIFIED | `create-sources/loomloom/index.tsx:78`. `test_double_submit_joins_the_same_run`. Needs paid LoomLoom video service |

(The LoomLoom rows are listed under their true areas; the table above is grouped by feature area for reading. The ID sequence is chronological in this file.)

---

### 1.12 CLI-only and desktop-only capabilities (second pass, item 3)

| ID | Area | Feature | Old UI location | Backend function(s) | Existing REST | State | Needs new API? | Cost / safety | Status | Current evidence |
|---|---|---|---|---|---|---|---|---|---|---|
| C-230 | cli | CLI generation: `cli.py` builds a `VideoParams`-style request from flags (`--video-source`, `--video-subject`, `--video-script`, `--video-terms`, `--voice-name`, `--voice-rate`, `--voice-volume`, `--bgm-type`, `--bgm-file`, `--bgm-volume`, `--video-aspect`, `--video-concat-mode`, `--video-transition-mode`, `--video-clip-duration`, `--video-clip-speed`, `--video-count`, `--video-fit-mode`, `--image-motion`, `--n-threads`, `--paragraph-number`, `--stop-at`, `--task-id`, `--batch-file`, `--video-materials`, `--custom-audio-file`, `--match-materials-to-script`, `--video-music-prompt`, `--sonilo-bgm-prompt`) | `cli.py:345-600` (argparse groups content/material/video) | `app/services/task.start` | none | task state | n/a | CLI only. paid `--confirm-*-charge` flags for 20 providers (aigei, beatapi, clipcloud, hiapi, hotapi, imagineart, infistar, jalapeno, loopling, martllm, metaso-minimax, modelflare, muapi, ofox, pixelrouter, seedance, studiorouter, useapi, wavespeed, yir) | NOT NEEDED | `cli.py:344`. Independent command line |
| C-231 | cli | CLI subtitle options: `--subtitle-enabled`, `--subtitle-position`, `--subtitle-display-mode`, `--subtitle-animation`, `--subtitle-background-enabled` / `--no-subtitle-background-enabled`, `--subtitle-background-color`, `--text-fore-color`, `--font-name`, `--font-size`, `--stroke-color`, `--stroke-width`, `--custom-position`, `--rounded-subtitle-background` | `cli.py:696` | `app/services/task` | none | — | n/a | CLI only. none | NOT NEEDED | `cli.py:696`. Independent command line |
| C-232 | cli | Video-project CLI (`app/services/video_project.py`, `main` at line 928; subcommands `plan`, `status`, `render`, `revise`, `compare`, `cancel`): snapshot local footage and narration, immutable revisions, SHA-256 artifact reuse, no API calls, no publishing | `docs/video-projects.md`, `app/services/video_project.py:254-928` | `VideoProject`, `RenderSettings`, `stage_graph` (line 176) | none | project dir with revision JSON, atomic JSON writes (`_atomic_json` line 62), file lock (`_lock` line 76) | n/a | CLI only (opt-in; not in WebUI). local only; renders locally (MoviePy backend `render_backend.py:58`) | NOT NEEDED | `app/services/video_project.py:928`. Independent command line |
| C-233 | desktop | Desktop shell (`desktop/src-tauri`, `desktop/backend.py`, `desktop/ui/index.html`, `startup.js`, `style.css`): the Tauri window waits for the Streamlit page via DOM marker `#mpt-desktop-ready` or `[data-testid="stException"]` (`desktop/ui/startup.js:45`) — the Next.js UI must emit an equivalent ready marker or the desktop splash never closes | `desktop/ui/startup.js:45`, `webui/Main.py:258` (`st.html('<style id="mpt-desktop-ready"></style>')`) | `desktop/backend.py` launches the server | none | — | n/a | desktop only. none | UNVERIFIED | `frontend/src/components/layout/app-shell.tsx:42`. Check the desktop ready marker. browser check pending in the Studio shell |
| C-234 | desktop | Desktop storage folder choice (native folder dialog) — the web UI can only show a text field; choosing the folder must stay native | `webui/settings/system.py:215-247`, `app/desktop_storage.py` | `app/desktop_storage.py` | none | `ui` storage keys (U) | n/a | desktop only | PARTIAL | `settings/GeneralPanel.tsx:115`. `test_save_writes_the_preference_file_like_the_old_page`. Desktop accepts typed paths. Add native folder selection and opening |
| C-235 | cli | Built-in CLI flag `--video-source` values: any `CLI_VIDEO_SOURCES` (`app/providers/material/registry.py:74`) — `cli_supported=False` for Shengsuan Cloud (LoomLoom) and other non-CLI providers | `app/providers/material/registry.py:74` | — | — | — | n/a | CLI only (restriction). none | NOT NEEDED | `cli.py:384`. Independent command line |

## Inventory of 177 classic rows

- script: 17 rows (C-001–C-017)
- material: 34 rows (C-020–C-053)
- uploads: 4 rows (C-060–C-063)
- video: 14 rows (C-070–C-083)
- audio: 28 rows (C-090–C-117)
- subtitles: 14 rows (C-120–C-133)
- generation: 14 rows (C-140–C-153)
- tasks: 11 rows (C-160–C-170)
- settings: 25 rows (C-180–C-204)
- misc: 7 rows (C-210–C-216)
- loomloom: 3 rows (C-220–C-222)
- CLI and desktop: 6 rows (C-230–C-235)

Rows are concise on purpose. Items marked U need a line-level read before they are treated as complete; the largest gaps are the exact per-provider config key names (`app.<provider>_*`), the subtitle/ video option enum values, the TTS voice-list endpoints and the LLM connection-test buttons.

---

## 2. How it works (six key flows)

### Flow 1 — Generate a video end to end (classic UI)

1. Widgets write to `params` (a `VideoParams`/`TaskVideoRequest` instance) and to `st.session_state` (`webui/Main.py`, `_render_script_settings`, line 566; `_render_application`, 176).
2. Generate button → `prepare_generation_task()` (`webui/features/generation/controls.py:15`) → `prepare_generation_inputs()` (`admission.py:38`). Raises `GenerationAdmissionError` for any missing key, unconfirmed charge, or invalid provider. **Invariant:** charge confirm checkboxes are scoped to a signature of inputs (`material_charge_scope`, `video_providers.py:42`; `webui_task._submission_signature`, `webui_task.py:61`). A changed input invalidates the confirm.
3. `submit_generation_from_webui()` (`submission.py:182`):
   - If `session:pending_generation_task_id` is still active (`webui_task.is_generation_active`, `webui_task.py:50`), **rejoin**; do not restage uploads.
   - Else `task_id = uuid4()`, register in `_add_active_generation_task` (`history.py:186`).
   - `stage_generation_uploads()` (`submission.py:29`) writes local materials, custom audio, BGM into the task directory (`staging.py:14-95`). It keeps the digest (`_audio_upload_digest`, 24) so a re-submit can reuse the preview.
   - `webui_task.submit_generation(...)` (`webui_task.py:353`) → `_enqueue_generation` (`webui_task.py:497`) → worker `_run_generation` (`webui_task.py:162`) → `task.start()` (`task.py:2367`) → `_run_pipeline` (`task.py:1789`) → `generate_script` / `generate_terms` (497/518) → `generate_audio` (689) → `generate_subtitle` (792) → `get_video_materials` (870) → `generate_final_videos` (1247) → optional `_schedule_cross_post` (1733).
   - Under `task_directory_lock` (`task.py:186`) the directory is owned by one process; `TaskDirectoryLockError` (156) on conflict.
4. Failure: `submit_generation` failure → `_remove_active_generation_task` (`submission.py:56`); worker failure → `_mark_task_failed` (`task.py:396`), state written with retries (`_TASK_FAILURE_STATE_WRITE_ATTEMPTS = 3`, `task.py:93`).
5. On success, `st.session_state["current_generation_task_id"]` and `st.query_params["generation_task"]` are set (`submission.py:89-90`).

**Preconditions an API adapter must keep:** (a) one active generation per `pending_generation_task_id` (dedupe); (b) charge confirms are per-signature; (c) uploads are staged into the task dir and any task-local audio is deleted if submit fails (`submission.py:71-83`, only paths under the task dir); (d) `video_count` and charges multiply.

REST equivalent today: `POST /api/v1/videos` → `create_task()` (`app/controllers/v1/video.py:232`) → `task.start`. The REST path does not do the classic UI's staging or the per-session dedupe; that gap must be closed (task id idempotency key) in the new API.

### Flow 2 — Progress polling and recovery after refresh

1. The classic UI reads `session:current_generation_task_id` (`run_view.py:47`) and `generation_is_busy` (`run_view.py:60`). After a browser refresh Streamlit reloads the query param `generation_task` (`submission.py:90`) and `initialize_creation_session(..., recover_cross_posts=True)` (`session.py:19`) recovers cross-posts.
2. Progress: `render_running_generation_task` (`run_view.py:241`) → `render_generation_task_snapshot` (`run_view.py:74`) → `progress.generation_steps` (`progress.py:67`) and `elapsed_text`/`last_successful_check_age` (`progress.py:46, 61`).
3. Run state is read from the task store; REST `GET /api/v1/tasks/{task_id}` (`video.py:403`) returns `TaskStatusData` (`schema.py:416-432`) with `progress`, `failed_stage`, `error`, `cross_post_state`.
4. Logs: in-memory `webui_task._append_task_log` (141), capped at 1000 records/20 tasks (`webui_task.py:41-42`), read by `get_task_logs` (156), refreshed every 0.5 s (`TASK_LOG_REFRESH_INTERVAL_SECONDS`, line 47). Logs are **not** exposed over REST.
5. Ownership: `state.py` Lua-like scripts guard task writes (`_PATCH_EXISTING_TASK_SCRIPT` 13, `_WRITE_OWNED_TASK_SCRIPT` 47, `_FAIL_TASK_OF_EXPIRED_SLOT_SCRIPT` 71); `TaskOwnershipLostError` (`state.py:96`) stops a stale worker from overwriting.

**Invariants:** the new API must (a) return the same `progress` and stage list, (b) not allow a stale client to overwrite state (use the same owned-write path), (c) keep the 1 s-ish polling cadence as a client choice (classic used `st.fragment(run_every="1s")`, `Main.py:227`).

### Flow 3 — Voice list and preview

1. Provider list: `TTS_PROVIDER_LABELS` / `TTS_PROVIDER_GROUPS` (`app/providers/tts/registry.py:133-136`).
2. Voice options per provider: `render_voice_select` (`voice_select.py:70`) with `_picker_data` (23); MiniMax via `render_minimax_voice_catalog` (`voice_catalog.py:114`) which caches per (key, endpoint) (`get_cached_minimax_voices` 95, `cache_minimax_voices` 103); Kokoro/Aniwaffle/useapi via `voice_catalog.py:29/66` and `useapi_panel.py:23-92`; Azure from `app/providers/tts/azure_voices.json`.
3. Preview: `render_voice_preview` (`preview.py:280`) → `get_voice_preview_sample` (57) → `synthesize_voice_preview` (194) → `voice.tts` (`voice.py:654`) with provider synthesizer from `SYNTHESIZERS` (`voice.py:225`). Cache fingerprint: `voice_preview_fingerprint` (84) and `get_voice_preview_provider_signature` (108) so that a key/model change invalidates. Cached audio ≤ 8 MB (`media_preview.py`, `MAX_CACHED_AUDIO_BYTES`).
4. Full-length reuse: `get_reusable_full_voice_preview` (`preview.py:505`) and `matching_full_voice_preview_duration` (448) — a full preview is reused as the task audio only if script and rate match. `_resolve_reusable_voice_preview` in `task.py:629` does the same on the backend.

**Invariants:** the voice name is provider-qualified (`provider:voice`, `qualified_provider_id`); "no-voice" is `voice.NO_VOICE_NAME` (`voice.py:36`); paid providers must not be called on render, only on explicit preview; preview cache must be keyed by provider signature.

### Flow 4 — Settings save path (locks, atomic write, pending writes)

1. Widget → `save_setting_from_widget` (`webui/core/widgets.py`) → `_set_runtime_config(section, key, value)` (`webui/core/settings.py:27`) → `config.update_config_nonblocking` / `update_config_values_nonblocking` (`app/config/config.py:93, 107`).
2. `_SynchronizedConfig` (`config.py:31-86`) serialises in-memory writes under `_config_save_lock` (RLock, line 20). `_pending_config_updates` (line 23) queues changes while a video task holds `runtime_config_lock` (`config.py:305`); the comment at `config.py:97` explains that a running video must not switch config mid-run.
3. Non-blocking acquire (`_config_save_lock.acquire(blocking=False)`, `config.py:120, 164`): if busy, the update stays pending; `_schedule_deferred_config_flush` (257) and `_run_deferred_config_flush` (238) flush later.
4. Reads during pending state: `snapshot_config_with_pending` (`config.py:191`) overlays pending values on the snapshot (so the UI sees its own unsaved change).
5. Disk: `save_config()` (`config.py:596`) writes a temp file in the same directory and `os.replace`s it (atomic). Docker Desktop single-file bind mounts fall back to in-place overwrite under the lock (EBUSY case, docstring at `config.py:597-605`).
6. LLM/material reads use `_run_llm_read_operation` (`Main.py:128`) with `try_runtime_config_lock` (`config.py:323`) so a read does not race a run.

**Invariants:** (a) never write `config.toml` directly; (b) a pending write must be visible via `snapshot_config_with_pending`; (c) the new API must use the same two-level lock and the same atomic save; (d) secrets must not be echoed back in responses (see flow 5).

### Flow 5 — Settings import / export

- Settings preset (non-secret): export `_build_settings_preset_payload` (`transfer.py:211`), schema `moneyprinterturbo.settings-preset` v1; import `_parse_settings_preset` (237) → `_load_transfer_payload` (156: size ≤ 2 MB, schema & version check) → `_apply_settings_preset` path in `restore_state.py:185` (`apply_pending_settings_preset`) which sets pending session values and rejects unsupported providers (`unavailable_restored_provider`, `tts_providers.py:24`).
- Preset excludes credentials (`CREDENTIAL_KEY_SUFFIXES` 38, `CREDENTIAL_COMPANION_KEYS` 47, `PRESET_EXCLUDED_PARAM_KEYS` 29).
- Key backup (secret): `_collect_key_backup` (123) reads all config sections except `ui` (`KEY_BACKUP_EXCLUDED_SECTIONS` 72), `_build_key_backup_payload` (146), `_parse_key_backup` (176), then `_apply_key_backup` (268) writes via config API. Schema `moneyprinterturbo.key-backup` v1, file `moneyprinterturbo-keys.json`.
- Limits: 2 MB upload cap (`MAX_SETTINGS_TRANSFER_BYTES`, line 26).

**Invariants:** the key backup is the only path that writes secrets from a file; the new API must (a) require an explicit action, (b) never include the backup in logs, (c) validate schema and version before writing, (d) write through the same lock/atomic path, (e) keep `ui` excluded.

### Flow 6 — Paid video / script quotes

- Script (LLM) cost: none shown; LLM calls are not quoted. The LoomLoom batch script/video path has quotes (`loomloom_video.py:226 current_loomloom_video_quote_context`, `268 _retry_loomloom_video_quote`, `112 load_loomloom_video_capability`).
- Material paid quotes: `estimate_paid_material_count` (`video_providers.py:52`) → `render_estimated_material_charge` (94) shows min/max warnings (`{label} Billing Notice`), then checkbox `Confirm {label} Charge` (149). Scope: `material_charge_scope` (42) combines script, terms, voice mode, voice name, uploaded audio id.
- Per-provider price/charge logic: `app/services/material_billing.py`, `app/services/useapi_audio_billing.py` (U detail), `clipcloud_price.py` (re-quote when changed, "ClipCloud Price Changed").
- REST: `confirm_<provider>_charge` booleans (`schema.py:310-365`) are required (StrictBool) for paid providers; there is no separate quote endpoint (U: check `material_billing.py` for an API).

**Invariants:** quote and confirm must be re-validated server-side at submit (REST currently relies on confirm booleans; the signature scope must also be checked server-side); a quote must expire or be re-checked when inputs change; `video_count` multiplies the quote.

---

## 3. Reusable without Streamlit

### 3.1 Modules that do not import streamlit (verified by grep `^import streamlit|^from streamlit`)

Can be imported by FastAPI directly (after reading their logic for hidden UI coupling):

- `webui/core/settings.py` — runtime config helpers (no streamlit import, but calls `st.session_state`-free functions; reviewed partly → U for hidden session use).
- `webui/settings/provider_manager.py` — provider section builders (pure data).
- `webui/settings/provider_readiness.py` — readiness checks (pure).
- `webui/features/audio/voice_metadata.py`, `tts_providers.py`, `media_preview.py`, `duration.py`.
- `webui/features/subtitle/font_catalog.py`.
- `webui/features/generation/progress.py` (pure progress/steps logic), `staging.py` (file staging; depends on `st` only through uploaded-file objects — its `uploaded_file` argument is a Streamlit `UploadedFile`-like object; needs an adapter).
- `webui/features/tasks/restore.py` (`_build_restore_upload_requirements`, `_get_unmet_restore_upload_requirements`, `_load_task_restore_payload`), `tasks/history.py` (helpers only; the module also has active-task state in-process).
- `webui/features/tasks/manager.py` (10 lines).
- `webui/features/loomloom.py` (22 lines; helper).
- `webui/components/voice_select/contract.py`.
- `webui/accounts/__init__.py` and the OAuth/logic modules in `app/services/` (chatgpt_oauth.py, codex_oauth.py, kimi_code_oauth.py) are outside `webui/` and already backend.

### 3.2 Pure-business logic inside Streamlit files that must be extracted

| Logic | Current location | Problem | Proposed destination |
|---|---|---|---|
| Generation admission rules (`prepare_generation_inputs`, ~460 lines) | `webui/features/generation/admission.py:38` | uses `tr()` for messages and `st`-free but UI-shaped inputs | `app/studio/admission.py` (return error codes, not translated text) |
| Charge confirmation scopes and charge estimates | `webui/features/material/video_providers.py:42-520` (mixed with `st.checkbox`) | scope and estimate are pure; widget rendering in same file | `app/studio/billing.py` (scope + estimate) and keep rendering in UI |
| Submission/dedupe orchestration (`submit_generation_from_webui`) | `webui/features/generation/submission.py:182-274` | `st.session_state`, `st.query_params`, `st.toast` mixed in | `app/studio/submission.py` with an explicit `SubmissionRegistry` (task id idempotency) |
| Staging of uploads with rollback | `webui/features/generation/staging.py`, `submission.py:29-83` | takes `uploaded_file` objects | `app/studio/staging.py` accepting `BinaryIO` + filename |
| Restore payload and unmet-upload rules | `webui/features/tasks/restore.py`, `restore_state.py` (194 lines) | `restore_state` writes `st.session_state` | `app/studio/restore.py` (pure), UI applies result |
| Settings preset/key backup schema | `webui/settings/transfer.py:75-389` | `_render_*` mixed with builders | `app/studio/transfer.py` (pure builders/parsers) |
| Voice preview cache & fingerprint | `webui/features/audio/preview.py:84-194, 505` | cache held in `st.session_state` | `app/studio/voice_preview.py` with cache dir |
| Provider readiness / connection test wiring | `webui/settings/provider_readiness.py`, `navigation.py:112-160` | readiness mixes session | `app/studio/readiness.py` |
| Task history scanning & summaries | `webui/features/tasks/history.py:212-428` | scanning uses `st` only in wrapper; in-process active set | `app/studio/history.py` (move `_active_generation_tasks` into `state` service) |
| Progress steps | `webui/features/generation/progress.py` | already pure | keep, move to `app/studio/progress.py` |
| LLM script/terms orchestration with read-lock fallback | `webui/Main.py:128-145` | streamlit call inside | `app/studio/llm_ops.py` |
| Cache clean-up UI rules | `webui/settings/system.py:60-160` | validation mixed with UI | use `app/services/cache_manager.py` directly (already backend) |

### 3.3 Proposed destination tree

```
app/studio/
  admission.py      # from generation/admission.py
  billing.py        # charge scope & estimate
  submission.py     # dedupe + stage + enqueue
  staging.py        # upload staging with rollback
  restore.py        # restore payload + unmet upload rules
  transfer.py       # presets + key backup (pure)
  voice_preview.py  # preview cache & fingerprint
  readiness.py      # provider readiness
  history.py        # task history
  progress.py       # stage list
  llm_ops.py        # script/terms with runtime lock
```

---

## 4. Data-driven catalogues

| Catalogue | Location (V) | Shape | Generates a form? |
|---|---|---|---|
| LLM providers | `app/models/llm_provider.py` — `LLM_PROVIDER_REGISTRY` (line 191), `LLM_PROVIDERS` dict (196), `LLM_PROVIDER_CATEGORIES` (192), `_PROVIDER_ENTRIES` (110, 73 entries), `_FEATURED_GATEWAYS` (96, 8 entries), `DEFAULT_LLM_PROVIDER_ID = "moonshot"` (92) | `LLMProviderSpec` (`app/providers/llm/spec.py:28`): `provider_id`, `default_label`, `adapter`, `api_key_url`, `default_model`, `default_base_url`, `requires_api_key`, `requires_model_name`, `requires_base_url`, `show_api_key`, `show_base_url`, `deprecated_models`, `request_headers`, `extra_fields: tuple[LLMProviderField]`, `service_endpoints: tuple[LLMProviderEndpoint]`, `default_service_endpoint_id` | **Mostly yes**: keys, labels, flags and extra fields are data; tips and connection error text come from `webui/settings/llm.py` |
| LLM provider field | `app/providers/llm/spec.py:9-13` `LLMProviderField`: `config_suffix`, `label_key`, `required`, `secret`, `default_value`, (options U) | — | yes |
| LLM service endpoint | `spec.py:19-24` `LLMProviderEndpoint`: `endpoint_id`, `default_label`, `base_url`, `api_key_url`, `model_docs_url` | — | yes |
| LLM definitions | `app/providers/llm/definitions/*.py` (one module per provider) | each exports `PROVIDER` | yes |
| LLM adapters | `app/providers/llm/adapters/`, `transport.py`, `response.py` | adapter name in spec | not form |
| Material providers | `app/providers/material/registry.py` — `MATERIAL_PROVIDER_REGISTRY` (28 specs), `MATERIAL_PROVIDERS`, `VIDEO_SOURCE_GROUPS` (69), `SUPPORTED_VIDEO_SOURCES` (73), `CLI_VIDEO_SOURCES` (74), `MATERIAL_DOWNLOAD_SOURCES` (78), `material_provider_labels()` (81) | `MaterialProviderSpec` (frozen dataclass, lines 6-14): `provider_id`, `group`, `default_label`, `key_list_field`, `label_key`, `cli_supported`, `featured` | yes (groups + labels); per-provider credential fields are still hand-written in `webui/settings/material*.py` |
| Material field map | `webui/settings/material.py:179-182` (labels per provider, hard-coded dict) | dict keyed by provider | **should be moved into the registry** |
| TTS providers | `app/providers/tts/registry.py` — `TTS_PROVIDER_REGISTRY`, `TTS_PROVIDER_LABELS` (133), `TTS_PROVIDER_GROUPS` (134), `DEFAULT_TTS_PROVIDER_ID = "azure-tts-v1"` (9), model constants lines 10-16 | provider objects with `provider_id`, `label`, `group` | yes |
| TTS synthesizers | `app/services/voice.py:225-242` `SYNTHESIZERS` dict | provider_id → function | — |
| TTS voice catalogues | `app/providers/tts/voices.py`, `azure_voices.json` | JSON/list | yes |
| TTS config sections | `config.example.toml` `[azure]` 1238, `[siliconflow]` 1244, `[minimax_tts]` 1248, `[elevenlabs]` 1266, `[chatterbox]` 1279, `[kokoro]` 1288, `[fish_audio]` 1298, `[voxcpm]` 1323, `[aniwaffle]` 1333 | TOML tables | partially (settings/tts.py hand-codes fields) |
| Video enums | `app/models/schema.py`: `VideoConcatMode` (25), `VideoTransitionMode` (30), `VideoAspect` (41), `VideoFitMode` (56), `ImageMotion` (63), `SubtitleDisplayMode`, `SubtitleAnimation` (via `_get_valid_ui_choice`, ~line 157) | Enums | yes |
| Video UI label maps | `webui/features/material/panel.py:88-362` (tuples `(tr("…"), VideoX.value)`) | tuple lists in code | yes after moving to data |
| Charge labels | `webui/features/material/video_providers.py:25` `MATERIAL_CHARGE_LABELS` | dict | yes |
| Subtitle defaults & fonts | `webui/features/subtitle/panel.py:15` `DEFAULT_SUBTITLE_SETTINGS`; `font_catalog.py:14-19` `_LANGUAGE_IDS`, `_STYLES` | dict | yes |
| LoomLoom video prices | `webui/features/generation/loomloom_video.py:27` `LOOMLOOM_VIDEO_MODEL_PRICES` | tuple | yes |
| Stage labels | `webui/features/generation/progress.py:10-19` `_STAGES`; `panel.py:16` `_PHASE_TITLES` | tuples | yes |
| Preset/key schema | `webui/settings/transfer.py:18-72` | constants | yes |
| i18n | `webui/i18n/{az,ca,de,en,es,fr,id,it,ko,pt,ru,tr,vi,zh}.json` (14 files) | key → text | yes (already data) |
| Config defaults | `config.example.toml` (1394 lines) and `app/config/config.py` loaders (`_initialize_config_from_example` 496) | TOML | yes |

Verdict: LLM and material registries are already data-driven. Settings forms for LLM can be generated from `LLMProviderSpec` (keys, labels, secret flags, endpoints). Material provider credential forms are **not** fully data-driven today (per-provider `text_input` blocks in `webui/settings/material_video.py` and `material.py`), and the TTS forms are also hand-written in `webui/settings/tts.py`. Those two should be generated from a single spec before the Next.js settings screen is built, or each provider needs a hand-written React form.

---

## 5. Existing REST API (verified)

Base: `/api/v1` (`app/controllers/v1/base.py:7`). Root router mounted in `app/router.py:16-20` (ping, video, llm).

Auth (V, `app/controllers/base.py:47-90`): `verify_token` is a router-level dependency for the `v1` routers (`llm.py:19`, `video.py`). If `app.api_key` is empty → **no auth** (local mode). If set → header `x-api-key` must be present exactly once and match (`secrets.compare_digest`, UTF-8). Failure → 401 `invalid API key`. Non-string config → 500. The same key also guards task-artifact downloads (stream/download). The `ping` route is outside auth (U: check `app/controllers/ping.py`).

| # | Method | Path | Request model | Response | Auth |
|---|---|---|---|---|---|
| R-01 | GET | `/api/v1/ping` | — | (U) | none (U) |
| R-02 | POST | `/api/v1/scripts` | `VideoScriptRequest` (`schema.py:388`: `video_subject`, `video_language`, `paragraph_number` 1–10, `video_script_prompt` ≤2000, `custom_system_prompt` ≤8000) | `BaseResponse` with `VideoScriptData` (`video_script`) (`schema.py:444`) | `verify_token` |
| R-03 | POST | `/api/v1/terms` | `VideoTermsRequest` (`schema.py:392`: subject, script, `amount` 1–50 default 5, `match_materials_to_script`) | `VideoTermsData` (`video_terms: list[str]`) | `verify_token` |
| R-04 | POST | `/api/v1/social-metadata` | `VideoSocialMetadataRequest` (`schema.py:398`: `video_subject` ≤500, `video_script` ≤8000, `language` ≤64 default `auto`, `platform` ≤64 default `tiktok`) | `VideoSocialMetadataData` (`title`, `caption`) | `verify_token` |
| R-05 | POST | `/api/v1/videos` | `TaskVideoRequest` (`schema.py:304`; `VideoParams` + `video_count` 1–5, `video_clip_duration` 1–15, `n_threads` 1–16, 11+ `confirm_*_charge` StrictBool, `voice_name`, `video_aspect`) | `TaskResponse` (`task_id`) | `verify_token`; idempotency: none (U) |
| R-06 | POST | `/api/v1/subtitle` | `SubtitleRequest` (`schema.py:213`) | `TaskResponse` | `verify_token` |
| R-07 | POST | `/api/v1/audio` | `AudioRequest` (`schema.py:240`) | `TaskResponse` | `verify_token` |
| R-08 | GET | `/api/v1/tasks?page&page_size` | Query: `page ≥1` (default 1), `page_size 1–1000` (default 10) | `TaskListResponse` → `TaskListData` (`tasks`, `total`, `page`, `page_size`) (`schema.py:435`) | `verify_token` |
| R-09 | GET | `/api/v1/tasks/{task_id}` | path + `TaskQueryRequest` (`schema.py:384`) via `Depends()` | `TaskQueryResponse` → `TaskStatusData` (`task_id`, `state`, `progress`, `videos`, `combined_videos`, `failed_stage`, `error`, `cross_post_state`, `cross_post_results`, `cross_post_error`) | `verify_token` |
| R-10 | DELETE | `/api/v1/tasks/{task_id}` | path `task_id` | `BaseResponse` | `verify_token` + ownership (`state.py` owned delete) |
| R-11 | GET | `/api/v1/musics` | — | `BgmRetrieveResponse` (file list with name/size) (`video.py:480-500`) | `verify_token` |
| R-12 | POST | `/api/v1/musics` | multipart `file` (`UploadFile`) | BaseResponse (path) (`video.py:505`) | `verify_token` |
| R-13 | GET | `/api/v1/video_materials` | — | `VideoMaterialRetrieveResponse` (`video.py:549`) | `verify_token` |
| R-14 | POST | `/api/v1/video_materials` | multipart `file` | BaseResponse (`video.py:582`) | `verify_token` |
| R-15 | GET | `/api/v1/stream/{file_path:path}` | path; `Range` header supported (416 for unsatisfiable, `video.py:~210`) | streaming `video/*` (`video.py:620`) | `verify_token` (artifacts) |
| R-16 | HEAD | `/api/v1/stream/{file_path:path}` | — | metadata | same |
| R-17 | GET | `/api/v1/download/{file_path:path}` | path | `FileResponse`-like attachment (`video.py:686`) | `verify_token` |
| R-18 | HEAD | `/api/v1/download/{file_path:path}` | — | metadata | same |

Not in REST (classic UI only, must be added for Next.js): voice catalogs and voice previews; settings get/set (LLM/material/TTS/publish/system); provider readiness/connection tests; OAuth start/poll for ChatGPT/Codex/Kimi; cache stats/cleanup; logging settings; settings preset & key backup import/export; task restore payload; task logs; LoomLoom script/video runs and quotes; Aigei keyword regen; update-check status; cancel generation (U: not found in classic UI); paid-material quote endpoint (U).

Behaviour notes (V):
- `verify_token` reads the header from `Request` so duplicate headers are rejected (401) rather than picked.
- Body models are pydantic v2 with strict booleans for `confirm_*`.

---

## 6. Open items and unverified areas

**Second-pass status (coordinator request):**
- Mechanical AST coverage: 631 interactive `st.*` calls in scope (checker: `widgets_ast.py`, kept outside the repo). After the appendix (section 7) every call site is cited: **uncovered = 0**. Note this proves citation, not behaviour: section 7 shows each call's literal arguments as written, but the *visibility condition* (which `if`/`with` gates it) is NOT extracted and remains a manual check per panel.
- Rows now carry `New UI location` and `Status` (all `planned`).
- Still UNVERIFIED (U) in the feature table: exact provider config key names per provider, enum values for subtitle/video (use section 7 expressions and `app/models/schema.py`), voice-list source per TTS provider, connection-test buttons, publish platform values, codecs list, cancel semantics (none found), and rows that say "U". I did not finish the line-by-line semantic read of each panel, so these stay open.
- Not read: `docs/development/webui-architecture.md`, `config.example.toml` key-by-key, `webui/i18n` contents, `desktop/src-tauri`.

- Exact per-provider config key names (`app.<provider>_api_key`, `*_base_url`, `*_model`) — U. Must be enumerated from `app/providers/*/definitions` and `config.example.toml` before the settings screen is built.
- Subtitle position / display / animation enum values — U (defined through `_get_valid_ui_choice` in `schema.py`).
- Cancel generation control — UNVERIFIED (not found in `run_view.py` during this audit).
- LLM & material "test connection" buttons — U (present in `llm_panel.py`/`material*.py` by name only).
- Publish platform list values and YouTube privacy values — U.
- Desktop shell interaction with the UI (`desktop/backend.py`, `desktop/ui`) — U.
- `webui/i18n` key count per locale — U (not counted).
- `cli.py` options — U (not read; 2115 lines).
- `docs/video-projects.md` and `docs/development/webui-architecture.md` — not read in this pass (U).
- `app/controllers/ping.py` auth behaviour — U.

## 7. Widget appendix (mechanical AST pass, all interactive `st.*` calls)

Generated by an AST walk over the in-scope files (script kept outside the repo). Each row is one call site. `label` is the first argument, `options` the `options=` expression, `extras` the other literal kwargs (key, value/default, min/max/step, help, disabled, type, placeholder). Expressions are shown as written in code; a name such as `VideoAspect` means the enum or list it refers to (resolve in section 2 / schema). Visibility conditions are NOT extracted by this pass: each widget sits inside `if`/`with` blocks that gate it, and those gates are a manual step (see section 6).

| Location | Call | Label / title | Options expr | Extras |
|---|---|---|---|---|
| webui/Main.py:17 | st.get_option | 'server.address' |  |  |
| webui/Main.py:21 | st.query_params.get | 'studio' |  |  |
| webui/Main.py:25 | st.stop |  |  |  |
| webui/Main.py:87 | st.set_page_config |  |  |  |
| webui/Main.py:112 | st.markdown | f'<style>{streamlit_style}</style>' |  |  |
| webui/Main.py:162 | st.dialog | tr('Regenerate Task') |  | width='small' |
| webui/Main.py:187 | st.markdown | f'\n        <h1 class="mpt-brand">\n            <span class="mpt-brand__name">Mo… |  |  |
| webui/Main.py:205 | st.session_state.get | ONBOARDING_OFFSET_KEY |  |  |
| webui/Main.py:212 | st.session_state.get | active_key |  |  |
| webui/Main.py:227 | st.fragment |  |  |  |
| webui/Main.py:235 | st.session_state.get | active_key |  |  |
| webui/Main.py:235 | st.session_state.get | f'{key}-auto-started' |  |  |
| webui/Main.py:236 | st.rerun |  |  |  |
| webui/Main.py:249 | st.container |  |  | key='top_bar' |
| webui/Main.py:250 | st.columns | [3.5, 2.0] |  |  |
| webui/Main.py:264 | st.container |  |  | key='top_bar_actions'; width='stretch' |
| webui/Main.py:273 | st.button | 'Video tiếng Việt' |  | key='open_vn_studio' |
| webui/Main.py:275 | st.rerun |  |  |  |
| webui/Main.py:277 | st.button | tr('Settings') |  | key='open_settings_dialog_button'; type='secondary'; width='content' |
| webui/Main.py:289 | st.session_state.get | 'ui_language' |  |  |
| webui/Main.py:292 | st.selectbox | 'Language / 语言' | language_codes | index=selected_index; key='top_language_code_selector'; width=180; label_visibility='collapsed' |
| webui/Main.py:302 | st.session_state.get | 'ui_language' |  |  |
| webui/Main.py:321 | st.rerun |  |  |  |
| webui/Main.py:369 | st.session_state.get | ONBOARDING_OFFSET_KEY |  |  |
| webui/Main.py:370 | st.button | 'Hướng dẫn tạo video' |  | key='tour_manual' |
| webui/Main.py:373 | st.session_state.get | 'settings_dialog_open' |  |  |
| webui/Main.py:377 | st.html | f"<script>try {{ localStorage.setItem('{Tour.STATE_PREFIX}{ONBOARDING_TOUR_KEY}'… |  |  |
| webui/Main.py:427 | st.session_state.get | auto_start_key |  |  |
| webui/Main.py:430 | st.components.v2.component | 'mpt_onboarding_target_ready' |  |  |
| webui/Main.py:476 | st.dialog | tr('Final Prompt Preview') |  | width='large' |
| webui/Main.py:479 | st.code | prompt |  |  |
| webui/Main.py:497 | st.dialog | tr('Settings') |  | width='large' |
| webui/Main.py:535 | st.session_state.get | localized_widget_key('main_llm_provider_select') |  |  |
| webui/Main.py:558 | st.session_state.get | localized_widget_key('script_generation_backend_select') |  |  |
| webui/Main.py:563 | st.caption | tr('LLM Batch Backend Notice') |  |  |
| webui/Main.py:569 | st.container |  |  |  |
| webui/Main.py:570 | st.write | tr('Video Script Settings') |  |  |
| webui/Main.py:572 | st.text_area | tr('Video Subject') |  | key='video_subject'; help=tr('Video Subject Help'); placeholder=tr('Video Subject Placeholder') |
| webui/Main.py:572 | st.text_area(tr('Video Subject'), help=tr('Video Subject Help'), placeholder=tr('Video Subject Placeholder'), height=96, key='video_subject').strip |  |  |  |
| webui/Main.py:604 | st.container |  |  | key='advanced_settings_script' |
| webui/Main.py:605 | st.expander | tr('Advanced Script Settings') |  |  |
| webui/Main.py:614 | st.session_state.get | script_backend_widget_key |  |  |
| webui/Main.py:630 | st.slider | tr('Script Paragraph Number') |  | min_value=llm.MIN_SCRIPT_PARAGRAPH_NUMBER; max_value=llm.MAX_SCRIPT_PARAGRAPH_NUMBER; key='paragraph_number_input' |
| webui/Main.py:639 | st.text_area | tr('Custom Script Requirements') |  | key='video_script_prompt'; placeholder=tr('Custom Script Requirements Placeholder'); max_chars=llm.MAX_SCRIPT_PROMPT_LENGTH |
| webui/Main.py:639 | st.text_area(tr('Custom Script Requirements'), height=100, max_chars=llm.MAX_SCRIPT_PROMPT_LENGTH, placeholder=tr('Custom Script Requirements Placeholder'), key='video_script_prompt').strip |  |  |  |
| webui/Main.py:650 | st.text_area | tr('Custom System Prompt') |  | key='custom_system_prompt'; max_chars=llm.MAX_SCRIPT_SYSTEM_PROMPT_LENGTH |
| webui/Main.py:650 | st.text_area(tr('Custom System Prompt'), height=240, max_chars=llm.MAX_SCRIPT_SYSTEM_PROMPT_LENGTH, key='custom_system_prompt').strip |  |  |  |
| webui/Main.py:667 | st.columns | 2 |  |  |
| webui/Main.py:668 | restore_prompt_col.button | tr('Restore Default System Prompt') |  | key='restore_default_system_prompt' |
| webui/Main.py:675 | st.toast | tr('Default System Prompt Restored') |  |  |
| webui/Main.py:676 | preview_prompt_col.button | tr('Preview Final Prompt') |  | key='preview_final_script_prompt' |
| webui/Main.py:699 | st.text_area | tr('Video Script') |  | key='video_script'; help=tr('Video Script Help') |
| webui/Main.py:705 | st.session_state.get | localized_widget_key('video_source_select') |  |  |
| webui/Main.py:711 | st.session_state.pop | 'aigei_keywords_pending' |  |  |
| webui/Main.py:715 | st.caption | tr('LoomLoom Video Terms Reuse Help') |  |  |
| webui/Main.py:717 | st.button | tr('Generate Video Keywords') |  | key='auto_generate_terms'; type='secondary' |
| webui/Main.py:727 | st.toast | tr('Please Enter the Video Subject') |  |  |
| webui/Main.py:728 | st.warning | tr('Please Enter the Video Subject') |  |  |
| webui/Main.py:730 | st.spinner | tr('Generating Video Keywords') |  |  |
| webui/Main.py:744 | st.error | tr('Video Keywords Generation Failed') |  |  |
| webui/Main.py:748 | st.text_area | tr('Aigei Video Keywords' if is_aigei else 'Video Keywords') |  | key='video_terms'; help=tr('Aigei Video Keywords Help' if is_aigei else 'Video Keywords Help') |
| webui/Main.py:759 | st.session_state.get | 'settings_dialog_open' |  |  |
| webui/Main.py:763 | st.success | tr('Settings Preset Imported') |  |  |
| webui/Main.py:766 | st.session_state.get | 'task_restore_candidate_id' |  |  |
| webui/Main.py:769 | st.session_state.pop | 'task_restore_succeeded' |  |  |
| webui/Main.py:771 | st.success | tr('Task Configuration Loaded') |  |  |
| webui/Main.py:773 | st.container |  |  | key='main_settings_grid' |
| webui/Main.py:774 | st.columns | 4 |  |  |
| webui/Main.py:782 | st.session_state.get | 'match_materials_to_script' |  |  |
| webui/Main.py:788 | left_panel.button | 'Dựng lời này với VieNeu và B-roll local' |  |  |
| webui/Main.py:837 | st.html | '<style id="mpt-desktop-ready"></style>' |  |  |
| webui/accounts/chatgpt_login.py:14 | st.session_state.get | FLOW_KEY |  |  |
| webui/accounts/chatgpt_login.py:20 | st.fragment |  |  |  |
| webui/accounts/chatgpt_login.py:28 | st.session_state.get | 'chatgpt_account_snapshot' |  |  |
| webui/accounts/chatgpt_login.py:33 | st.selectbox | tr('chatgpt.oauth.account') |  | index=None; key='chatgpt_account_picker'; disabled=bool(flow) |
| webui/accounts/chatgpt_login.py:44 | st.rerun |  |  |  |
| webui/accounts/chatgpt_login.py:46 | st.link_button | tr('chatgpt.oauth.manage_usage') |  | type='tertiary' |
| webui/accounts/chatgpt_login.py:52 | st.button | tr('chatgpt.oauth.add_account') |  | key='chatgpt_add_account'; disabled=bool(flow); type='tertiary' |
| webui/accounts/chatgpt_login.py:61 | st.rerun |  |  |  |
| webui/accounts/chatgpt_login.py:62 | st.button | tr('chatgpt.oauth.disconnect') |  | key='chatgpt_disconnect'; type='tertiary' |
| webui/accounts/chatgpt_login.py:70 | st.spinner | tr('chatgpt.oauth.disconnect') + '…' |  |  |
| webui/accounts/chatgpt_login.py:72 | st.session_state.pop | FLOW_KEY |  |  |
| webui/accounts/chatgpt_login.py:75 | st.rerun |  |  |  |
| webui/accounts/chatgpt_login.py:79 | st.caption | tr('chatgpt.oauth.eligibility') |  |  |
| webui/accounts/chatgpt_login.py:81 | st.session_state.get | FLOW_KEY |  |  |
| webui/accounts/chatgpt_login.py:85 | st.session_state.pop | FLOW_KEY |  |  |
| webui/accounts/chatgpt_login.py:86 | st.rerun |  |  |  |
| webui/accounts/chatgpt_login.py:88 | st.session_state.pop | FLOW_KEY |  |  |
| webui/accounts/chatgpt_login.py:89 | st.error | tr(error.key).format(**error.params) |  |  |
| webui/accounts/chatgpt_login.py:94 | st.columns | [1, 0.16] |  |  |
| webui/accounts/chatgpt_login.py:96 | st.caption | tr('chatgpt.oauth.account') |  |  |
| webui/accounts/chatgpt_login.py:97 | st.text | details['email'] or profiles.get(details['active'], 'ChatGPT') |  |  |
| webui/accounts/chatgpt_login.py:99 | st.caption | ':green[●] ' + tr('chatgpt.oauth.connected') |  |  |
| webui/accounts/chatgpt_login.py:102 | actions.button | '⋯' |  | key='chatgpt_account_actions_toggle'; help=tr('chatgpt.oauth.account'); type='tertiary' |
| webui/accounts/chatgpt_login.py:110 | st.session_state.get | 'chatgpt_account_actions_open' |  |  |
| webui/accounts/chatgpt_login.py:111 | st.session_state.get | 'chatgpt_account_actions_open' |  |  |
| webui/accounts/chatgpt_login.py:112 | st.container |  |  | key='chatgpt_account_actions' |
| webui/accounts/chatgpt_login.py:115 | st.info | tr('chatgpt.oauth.plan_required') |  |  |
| webui/accounts/chatgpt_login.py:116 | st.session_state.get | 'chatgpt_revocation_unconfirmed' |  |  |
| webui/accounts/chatgpt_login.py:117 | st.warning | tr('chatgpt.oauth.revocation_unconfirmed') |  |  |
| webui/accounts/chatgpt_login.py:119 | st.caption | tr('chatgpt.oauth.pending') |  |  |
| webui/accounts/chatgpt_login.py:120 | st.container |  |  |  |
| webui/accounts/chatgpt_login.py:121 | st.link_button | tr('chatgpt.oauth.open') |  | type='primary' |
| webui/accounts/chatgpt_login.py:124 | st.button | tr('Cancel') |  | key='chatgpt_cancel'; type='tertiary' |
| webui/accounts/chatgpt_login.py:126 | st.session_state.pop | FLOW_KEY |  |  |
| webui/accounts/chatgpt_login.py:127 | st.rerun |  |  |  |
| webui/accounts/chatgpt_login.py:129 | st.button | tr('chatgpt.oauth.login') |  | key='chatgpt_login'; type='primary' |
| webui/accounts/chatgpt_login.py:135 | st.rerun |  |  |  |
| webui/accounts/chatgpt_login.py:138 | st.info | tr(error.key) |  |  |
| webui/accounts/chatgpt_login.py:139 | st.button | tr('chatgpt.oauth.retry') |  | key='chatgpt_retry' |
| webui/accounts/chatgpt_login.py:140 | st.rerun |  |  |  |
| webui/accounts/chatgpt_login.py:142 | st.error | tr(error.key).format(**error.params) |  |  |
| webui/accounts/chatgpt_models.py:9 | st.session_state.get | 'openai_chatgpt_model_name_select' |  |  |
| webui/accounts/chatgpt_models.py:17 | st.caption | tr('chatgpt.oauth.not_connected') |  |  |
| webui/accounts/chatgpt_models.py:19 | st.columns | [1, 0.13] |  |  |
| webui/accounts/chatgpt_models.py:20 | action.button | '↻' |  | key='chatgpt_models_refresh'; help=tr('chatgpt.models.refresh') |
| webui/accounts/chatgpt_models.py:25 | st.warning | tr(error.key).format(**error.params) |  |  |
| webui/accounts/chatgpt_models.py:28 | st.warning | tr('chatgpt.models.failed') |  |  |
| webui/accounts/chatgpt_models.py:38 | st.warning | tr('chatgpt.models.saved') |  |  |
| webui/accounts/chatgpt_models.py:40 | st.session_state.get | 'chatgpt_model_config_snapshot' |  |  |
| webui/accounts/chatgpt_models.py:41 | st.session_state.get | 'openai_chatgpt_model_name_select' |  |  |
| webui/accounts/chatgpt_models.py:46 | field.selectbox | tr('Model Name') |  | index=None; key='openai_chatgpt_model_name_select'; disabled=not choices; placeholder=tr('chatgpt.models.choose'); on_change=_notify_model_change; args=(on_chan… |
| webui/accounts/chatgpt_models.py:57 | st.caption | tr('chatgpt.models.source') |  |  |
| webui/accounts/codex_login.py:12 | st.fragment |  |  |  |
| webui/accounts/codex_login.py:14 | st.caption | tr('codex.oauth.shared') |  |  |
| webui/accounts/codex_login.py:19 | st.error | tr(error.key).format(**error.params) |  |  |
| webui/accounts/codex_login.py:22 | st.session_state.get | FLOW_KEY |  |  |
| webui/accounts/codex_login.py:33 | st.session_state.pop | FLOW_KEY |  |  |
| webui/accounts/codex_login.py:34 | st.rerun |  |  |  |
| webui/accounts/codex_login.py:36 | st.session_state.pop | FLOW_KEY |  |  |
| webui/accounts/codex_login.py:37 | st.error | tr(error.key).format(**error.params) |  |  |
| webui/accounts/codex_login.py:40 | st.success | tr('codex.oauth.connected') |  |  |
| webui/accounts/codex_login.py:42 | st.button | tr('codex.oauth.disconnect' if authorized or stored_error else 'Cancel') |  | key='codex_disconnect' |
| webui/accounts/codex_login.py:48 | st.session_state.pop | FLOW_KEY |  |  |
| webui/accounts/codex_login.py:49 | st.rerun |  |  |  |
| webui/accounts/codex_login.py:51 | st.info | tr('codex.oauth.pending') |  |  |
| webui/accounts/codex_login.py:52 | st.code | flow['user_code'] |  |  |
| webui/accounts/codex_login.py:53 | st.link_button | tr('codex.oauth.open') |  |  |
| webui/accounts/codex_login.py:55 | st.button | tr('codex.oauth.login') |  | key='codex_login'; type='primary' |
| webui/accounts/codex_login.py:60 | st.rerun |  |  |  |
| webui/accounts/codex_login.py:62 | st.error | tr(error.key).format(**error.params) |  |  |
| webui/accounts/codex_models.py:10 | st.session_state.get | widget_key |  |  |
| webui/accounts/codex_models.py:21 | st.button | tr('codex.models.refresh') |  | key=refresh_key |
| webui/accounts/codex_models.py:25 | st.warning | tr('codex.models.failed') |  |  |
| webui/accounts/codex_models.py:27 | st.text_input | tr('Model Name') |  | value=current_model; key=f'{prefix}_model_name_input'; on_change=_notify_model_change; args=(f'{prefix}_model_name_input', on_change) |
| webui/accounts/codex_models.py:27 | st.text_input(tr('Model Name'), value=current_model, key=f'{prefix}_model_name_input', on_change=_notify_model_change, args=(f'{prefix}_model_name_input', on_change)).strip |  |  |  |
| webui/accounts/codex_models.py:35 | st.caption | tr('codex.models.stale') |  |  |
| webui/accounts/codex_models.py:39 | st.caption | tr('codex.models.saved') |  |  |
| webui/accounts/codex_models.py:41 | st.selectbox | tr('Model Name') | options | index=options.index(current_model) if current_model in choices else None; key=f'{prefix}_model_name_select'; placeholder=tr('codex.models.choose'); on_change=_n… |
| webui/accounts/codex_models.py:51 | st.caption | tr('codex.models.source') |  |  |
| webui/accounts/kimi_login.py:17 | st.session_state.get | PREPARED_KEY |  |  |
| webui/accounts/kimi_login.py:53 | st.session_state.pop | PREPARED_KEY |  |  |
| webui/accounts/kimi_login.py:54 | st.session_state.pop | MESSAGE_KEY |  |  |
| webui/accounts/kimi_login.py:58 | st.session_state.pop | FLOW_KEY |  |  |
| webui/accounts/kimi_login.py:59 | st.session_state.pop | PREPARED_KEY |  |  |
| webui/accounts/kimi_login.py:64 | st.session_state.get | FLOW_KEY |  |  |
| webui/accounts/kimi_login.py:117 | st.session_state.pop | FLOW_KEY |  |  |
| webui/accounts/kimi_login.py:118 | st.session_state.pop | PREPARED_KEY |  |  |
| webui/accounts/kimi_login.py:122 | st.session_state.pop | FLOW_KEY |  |  |
| webui/accounts/kimi_login.py:123 | st.session_state.pop | PREPARED_KEY |  |  |
| webui/accounts/kimi_login.py:124 | st.session_state.pop | MESSAGE_KEY |  |  |
| webui/accounts/kimi_login.py:128 | st.fragment |  |  |  |
| webui/accounts/kimi_login.py:131 | st.session_state.get | FLOW_KEY |  |  |
| webui/accounts/kimi_login.py:134 | st.session_state.pop | FLOW_KEY |  |  |
| webui/accounts/kimi_login.py:139 | st.session_state.get | FLOW_KEY |  |  |
| webui/accounts/kimi_login.py:141 | st.session_state.get | MESSAGE_KEY |  |  |
| webui/accounts/kimi_login.py:151 | st.warning | tr('kimi_code.oauth.region_mismatch').format(authorized=auth_region, selected=re… |  |  |
| webui/accounts/kimi_login.py:157 | st.success | tr('kimi_code.oauth.authorized').format(region=auth_region) |  |  |
| webui/accounts/kimi_login.py:158 | st.button | tr('kimi_code.oauth.disconnect') |  | key='kimi_code_disconnect_button' |
| webui/accounts/kimi_login.py:166 | st.warning | tr('kimi_code.oauth.poll_retry') |  |  |
| webui/accounts/kimi_login.py:167 | st.info | tr('kimi_code.oauth.pending') |  |  |
| webui/accounts/kimi_login.py:169 | st.container |  |  |  |
| webui/accounts/kimi_login.py:170 | st.link_button | tr('kimi_code.oauth.open_page') |  |  |
| webui/accounts/kimi_login.py:173 | st.button | tr('Cancel') |  | key='kimi_code_cancel_login_button' |
| webui/accounts/kimi_login.py:183 | st.error | prepared['error'] |  |  |
| webui/accounts/kimi_login.py:184 | st.button | label |  | key=key; type='primary' |
| webui/accounts/kimi_login.py:189 | st.session_state.pop | PREPARED_KEY |  |  |
| webui/accounts/kimi_login.py:192 | st.link_button | label |  | key=key; type='primary'; args=(prepared,) |
| webui/components/grouped_select/__init__.py:62 | st.session_state.get | key |  |  |
| webui/components/grouped_select/__init__.py:69 | st.session_state.get | component_key |  |  |
| webui/components/grouped_select/__init__.py:69 | st.session_state.get(component_key, {}).get | 'selected' |  |  |
| webui/components/grouped_select/__init__.py:74 | st.components.v2.component | 'mpt_grouped_select' |  |  |
| webui/components/voice_select/__init__.py:29 | st.components.v2.component | 'mpt_voice_select' |  |  |
| webui/components/voice_select/__init__.py:30 | st.container |  |  | key=f'voice_picker_field_{key}' |
| webui/components/voice_select/__init__.py:31 | st.markdown | data['label'] |  | help=data['help']; width='content' |
| webui/core/session.py:21 | st.session_state.get | 'cross_post_recovery_checked' |  |  |
| webui/core/session.py:153 | st.session_state.setdefault | key |  |  |
| webui/core/widgets.py:12 | st.session_state.get | 'ui_language' |  |  |
| webui/core/widgets.py:31 | st.session_state.get | widget_key |  |  |
| webui/core/widgets.py:48 | st.selectbox | label | options | key=widget_key |
| webui/core/widgets.py:68 | st.session_state.get | widget_key |  |  |
| webui/core/widgets.py:71 | st.segmented_control | label | options | key=widget_key |
| webui/core/widgets.py:87 | st.session_state.get | widget_key |  |  |
| webui/features/audio/bgm_panel.py:30 | st.container |  |  |  |
| webui/features/audio/bgm_panel.py:53 | st.error | tr('useapi.net Music Model Unavailable').format(model=model) |  |  |
| webui/features/audio/bgm_panel.py:60 | st.session_state.get | 'useapi_music_prompt_input' |  |  |
| webui/features/audio/bgm_panel.py:63 | st.warning | tr('useapi.net Music Prompt Shortened').format(limit=limit) |  |  |
| webui/features/audio/bgm_panel.py:65 | st.text_input | tr('useapi.net Music Prompt') |  | key='useapi_music_prompt_input'; help=tr('useapi.net Music Prompt Help').format(limit=limit); max_chars=limit |
| webui/features/audio/bgm_panel.py:65 | st.text_input(tr('useapi.net Music Prompt'), key='useapi_music_prompt_input', max_chars=limit, help=tr('useapi.net Music Prompt Help').format(limit=limit)).strip |  |  |  |
| webui/features/audio/bgm_panel.py:73 | st.info | tr(f'useapi_music_credits.{service_id}') |  |  |
| webui/features/audio/bgm_panel.py:75 | st.warning | tr('useapi.net Music Multiple Videos Warning') |  |  |
| webui/features/audio/bgm_panel.py:78 | st.button | tr('Test useapi.net Music Connection') |  | key='test_useapi_music_connection_button'; disabled=not model_available |
| webui/features/audio/bgm_panel.py:90 | st.error | tr('useapi.net Music Connection Test Failed').format(error=str(exc)) |  |  |
| webui/features/audio/bgm_panel.py:92 | st.success | tr('useapi.net Music Connection Test Succeeded').format(service=useapi_music_ser… |  |  |
| webui/features/audio/bgm_panel.py:103 | st.session_state.get | 'last_rendered_bgm_type' |  |  |
| webui/features/audio/bgm_panel.py:104 | st.divider |  |  |  |
| webui/features/audio/bgm_panel.py:130 | st.text_input | tr('Sonilo API Key') |  | value=effective_key; key='sonilo_api_key_input'; type='password' |
| webui/features/audio/bgm_panel.py:130 | st.text_input(tr('Sonilo API Key'), value=effective_key, type='password', key='sonilo_api_key_input').strip |  |  |  |
| webui/features/audio/bgm_panel.py:143 | st.button | tr('Configure ElevenLabs') |  | key='configure_elevenlabs_music'; type='tertiary'; args=('elevenlabs',) |
| webui/features/audio/bgm_panel.py:151 | st.caption | tr('useapi.net Background Music Help') |  |  |
| webui/features/audio/bgm_panel.py:153 | st.button | tr('Configure useapi.net') |  | key='configure_useapi_music'; type='tertiary'; args=('useapi-kling',) |
| webui/features/audio/bgm_panel.py:174 | st.file_uploader | tr('Upload Background Music') |  | key='custom_bgm_uploader'; help=tr('Upload Background Music Help'); type=[extension.removeprefix('.') for extension in bgm_service.SUPPORTED_BGM_EXTENSIONS]; ac… |
| webui/features/audio/bgm_panel.py:198 | st.session_state.get | 'custom_bgm_validation' |  |  |
| webui/features/audio/bgm_panel.py:246 | st.error | tr('Invalid Background Music') |  |  |
| webui/features/audio/bgm_panel.py:249 | st.error | tr('Background Music Validation Failed') |  |  |
| webui/features/audio/bgm_panel.py:259 | st.audio | uploaded_bgm_file |  | format=preview_mime_type |
| webui/features/audio/bgm_panel.py:260 | st.info | f"{tr('Background Music Ready')}: {safe_name}" |  |  |
| webui/features/audio/bgm_panel.py:270 | st.text_input | tr('Custom Background Music File') |  | key='custom_bgm_file_input'; disabled=uploaded_bgm_file is not None |
| webui/features/audio/bgm_panel.py:294 | st.warning | tr('No Background Music Available') |  |  |
| webui/features/audio/bgm_panel.py:298 | st.session_state.get | localized_widget_key('preset_song_select') |  |  |
| webui/features/audio/bgm_panel.py:304 | st.warning | tr('Selected Background Music Unavailable') |  |  |
| webui/features/audio/bgm_panel.py:329 | st.session_state.get | 'preset_bgm_preview_cache' |  |  |
| webui/features/audio/bgm_panel.py:334 | st.session_state.pop | 'preset_bgm_preview_cache' |  |  |
| webui/features/audio/bgm_panel.py:341 | st.warning | tr('Background Music Preview Failed') |  |  |
| webui/features/audio/bgm_panel.py:343 | st.audio | selected_song_bytes |  | format=preview_mime_type |
| webui/features/audio/bgm_panel.py:355 | st.text_input | tr('Sonilo Music Prompt') |  | key='sonilo_bgm_prompt_input'; help=tr('Sonilo Music Prompt Help'); max_chars=sonilo_service.MAX_PROMPT_LENGTH |
| webui/features/audio/bgm_panel.py:355 | st.text_input(tr('Sonilo Music Prompt'), key='sonilo_bgm_prompt_input', max_chars=sonilo_service.MAX_PROMPT_LENGTH, help=tr('Sonilo Music Prompt Help')).strip |  |  |  |
| webui/features/audio/bgm_panel.py:363 | st.warning | tr('Sonilo Multiple Videos Warning') |  |  |
| webui/features/audio/bgm_panel.py:364 | st.button | tr('Test Sonilo Connection') |  | key='test_sonilo_connection_button' |
| webui/features/audio/bgm_panel.py:373 | st.error | tr('Sonilo Connection Test Failed').format(error=str(exc)) |  |  |
| webui/features/audio/bgm_panel.py:375 | st.success | tr('Sonilo Connection Test Succeeded') |  |  |
| webui/features/audio/bgm_panel.py:382 | st.text_input | tr('ElevenLabs Music Prompt') |  | key='elevenlabs_music_prompt_input'; help=tr('ElevenLabs Music Prompt Help'); max_chars=elevenlabs_music_service.MAX_PROMPT_LENGTH |
| webui/features/audio/bgm_panel.py:382 | st.text_input(tr('ElevenLabs Music Prompt'), key='elevenlabs_music_prompt_input', max_chars=elevenlabs_music_service.MAX_PROMPT_LENGTH, help=tr('ElevenLabs Music Prompt Help')).strip |  |  |  |
| webui/features/audio/bgm_panel.py:390 | st.warning | tr('ElevenLabs Multiple Videos Warning') |  |  |
| webui/features/audio/bgm_panel.py:391 | st.button | tr('Test ElevenLabs Connection') |  | key='test_elevenlabs_music_connection_button' |
| webui/features/audio/bgm_panel.py:399 | st.error | tr('ElevenLabs Paid Plan Required') |  |  |
| webui/features/audio/bgm_panel.py:402 | st.error | tr('ElevenLabs Connection Test Failed').format(error=str(exc)) |  |  |
| webui/features/audio/bgm_panel.py:404 | st.success | tr('ElevenLabs Connection Test Succeeded') |  |  |
| webui/features/audio/bgm_panel.py:410 | st.warning | tr('Sonilo API Key Required') |  |  |
| webui/features/audio/bgm_panel.py:416 | st.warning | tr('ElevenLabs API Key Required') |  |  |
| webui/features/audio/bgm_panel.py:424 | st.warning | tr('useapi.net Music Token Required') |  |  |
| webui/features/audio/duration.py:14 | st.session_state.get | localized_widget_key('voice_rate_select') |  |  |
| webui/features/audio/panel.py:50 | st.container |  |  |  |
| webui/features/audio/panel.py:51 | st.write | tr('Audio Settings') |  |  |
| webui/features/audio/panel.py:89 | st.session_state.get | localized_widget_key('tts_server_select') |  |  |
| webui/features/audio/panel.py:133 | st.session_state.get | 'tts_voice_by_provider' |  |  |
| webui/features/audio/panel.py:172 | st.button | tr('Refresh Voice Catalog') |  | key='refresh_elevenlabs_voice_catalog'; disabled=not saved_elevenlabs_api_key |
| webui/features/audio/panel.py:178 | st.session_state.get | cache_key |  |  |
| webui/features/audio/panel.py:185 | st.warning | tr('ElevenLabs Voice Catalog Unavailable') |  |  |
| webui/features/audio/panel.py:263 | st.session_state.get | 'tts_voice_by_provider' |  |  |
| webui/features/audio/panel.py:268 | st.warning | tr('No voices available for the selected TTS server. Please select another serve… |  |  |
| webui/features/audio/panel.py:300 | st.columns | 2 |  |  |
| webui/features/audio/preview.py:187 | st.session_state.get | VOXCPM_HIGH_FIDELITY_SESSION_KEY |  |  |
| webui/features/audio/preview.py:291 | st.caption | tr('Estimated Voiceover Duration').format(min=estimated_range[0], max=estimated_… |  |  |
| webui/features/audio/preview.py:298 | st.caption | tr('Voiceover Script Required') |  |  |
| webui/features/audio/preview.py:307 | st.columns | 2 |  |  |
| webui/features/audio/preview.py:308 | preview_columns[0].button | tr('Play Voice') |  | key='play_voice_button'; disabled=bool(preview_validation_error) or not charge_confirmed |
| webui/features/audio/preview.py:315 | preview_columns[1].button | tr('Generate Full Voiceover Preview') |  | key='generate_full_voiceover_preview_button'; help=tr('Full Voiceover Preview Cost Hint'); disabled=not bool(script_content) or bool(preview_validation_error) o… |
| webui/features/audio/preview.py:362 | st.session_state.get | 'voice_preview_audio' |  |  |
| webui/features/audio/preview.py:368 | st.spinner | tr('Synthesizing Voice') |  |  |
| webui/features/audio/preview.py:394 | st.error | tr('Voice Preview Failed').format(error=str(exc)) |  |  |
| webui/features/audio/preview.py:397 | st.warning | tr('Voice Preview Busy') |  |  |
| webui/features/audio/preview.py:413 | st.rerun |  |  |  |
| webui/features/audio/preview.py:415 | st.error | tr('Voice Preview No Audio') |  |  |
| webui/features/audio/preview.py:417 | st.session_state.get | 'voice_preview_audio' |  |  |
| webui/features/audio/preview.py:433 | st.audio | cached_preview['audio_bytes'] |  | format=cached_preview.get('mime_type', 'audio/mp3') |
| webui/features/audio/preview.py:441 | st.caption | tr('Actual Voiceover Duration').format(duration=f'{duration:.1f}') |  |  |
| webui/features/audio/preview.py:445 | st.warning | tr('Voice Preview Duration Unavailable') |  |  |
| webui/features/audio/preview.py:450 | st.session_state.get | 'voice_preview_audio' |  |  |
| webui/features/audio/preview.py:457 | st.session_state.get | localized_widget_key('tts_server_select') |  |  |
| webui/features/audio/preview.py:461 | st.session_state.get | localized_widget_key(f'speech_synthesis_select_{current_tts_server}') |  |  |
| webui/features/audio/preview.py:478 | st.session_state.get | localized_widget_key('voice_volume_select') |  |  |
| webui/features/audio/preview.py:538 | st.session_state.get | 'voice_preview_audio' |  |  |
| webui/features/audio/useapi_charge.py:38 | st.session_state.get | f'{key}_scope' |  |  |
| webui/features/audio/useapi_charge.py:41 | st.checkbox | label |  | key=key; help=help_text |
| webui/features/audio/useapi_panel.py:39 | st.button | tr('Refresh Voice Catalog') |  | key=f'refresh_useapi_{service}_voice_catalog'; disabled=not api_token |
| webui/features/audio/useapi_panel.py:47 | st.session_state.get | cache_key |  |  |
| webui/features/audio/useapi_panel.py:53 | st.warning | tr(warning) |  |  |
| webui/features/audio/voice_catalog.py:33 | st.session_state.pop | 'kokoro_voice_catalog' |  |  |
| webui/features/audio/voice_catalog.py:43 | st.session_state.get | 'kokoro_voice_catalog' |  |  |
| webui/features/audio/voice_catalog.py:56 | st.warning | tr('Kokoro Voices Unavailable') |  |  |
| webui/features/audio/voice_catalog.py:71 | st.button | tr('Refresh Voice Catalog') |  | key='refresh_aniwaffle_voice_catalog'; disabled=not api_key |
| webui/features/audio/voice_catalog.py:79 | st.session_state.get | cache_key |  |  |
| webui/features/audio/voice_catalog.py:89 | st.warning | tr('Aniwaffle Voices Unavailable') |  |  |
| webui/features/audio/voice_catalog.py:97 | st.session_state.get | 'minimax_tts_voice_catalog_cache' |  |  |
| webui/features/audio/voice_catalog.py:109 | st.session_state.setdefault | 'minimax_tts_voice_catalog_cache' |  |  |
| webui/features/audio/voice_catalog.py:118 | st.button | tr('Load MiniMax Voices') |  | key='load_minimax_voices_button' |
| webui/features/audio/voice_catalog.py:134 | st.error | tr('MiniMax Voices Load Failed').format(error=str(exc)) |  |  |
| webui/features/audio/voice_catalog.py:141 | st.success | tr('MiniMax Voices Loaded').format(count=len(available_voices)) |  |  |
| webui/features/audio/voice_select.py:79 | st.session_state.get | session_key |  |  |
| webui/features/audio/voice_select.py:91 | st.session_state.get | 'voice_picker_native' |  |  |
| webui/features/audio/voice_select.py:101 | st.warning | translate('Voice Picker Assets Unavailable') |  |  |
| webui/features/audio/voice_select.py:107 | st.rerun |  |  |  |
| webui/features/audio/voice_select.py:110 | st.rerun |  |  |  |
| webui/features/audio/voice_select.py:120 | st.button | translate('Voice Enhanced Picker') |  | key=localized_key('voice_picker_enhanced'); type='tertiary' |
| webui/features/audio/voice_select.py:125 | st.rerun |  |  |  |
| webui/features/audio/voiceover_panel.py:50 | st.file_uploader | tr('Upload Voiceover File') |  | key='custom_audio_file_uploader'; help=tr('Upload Voiceover File Help'); type=custom_audio_file_types + [file_type.upper() for file_type in custom_audio_file_ty… |
| webui/features/audio/voiceover_panel.py:68 | st.audio | uploaded_audio_file |  | format='audio/mp3' |
| webui/features/audio/voiceover_panel.py:69 | st.info | tr('Custom audio will be used directly. TTS synthesis will be skipped for this t… |  |  |
| webui/features/audio/voxcpm_panel.py:24 | st.session_state.get | VOXCPM_REFERENCE_AUDIO_SESSION_KEY |  |  |
| webui/features/audio/voxcpm_panel.py:32 | st.session_state.get | VOXCPM_REFERENCE_AUDIO_SESSION_KEY |  |  |
| webui/features/audio/voxcpm_panel.py:40 | st.session_state.get | VOXCPM_PROMPT_AUDIO_SESSION_KEY |  |  |
| webui/features/audio/voxcpm_panel.py:48 | st.session_state.get | VOXCPM_PROMPT_AUDIO_SESSION_KEY |  |  |
| webui/features/audio/voxcpm_panel.py:56 | st.session_state.get | VOXCPM_PROMPT_TEXT_SESSION_KEY |  |  |
| webui/features/audio/voxcpm_panel.py:60 | st.session_state.pop | 'voxcpm_prompt_audio_uploader' |  |  |
| webui/features/audio/voxcpm_panel.py:61 | st.session_state.pop | VOXCPM_PROMPT_AUDIO_SESSION_KEY |  |  |
| webui/features/audio/voxcpm_panel.py:62 | st.session_state.pop | VOXCPM_PROMPT_AUDIO_ERROR_SESSION_KEY |  |  |
| webui/features/audio/voxcpm_panel.py:68 | st.session_state.pop | VOXCPM_SEPARATE_PROMPT_AUDIO_SESSION_KEY |  |  |
| webui/features/audio/voxcpm_panel.py:69 | st.session_state.pop | VOXCPM_PROMPT_EXAMPLE_MODE_SESSION_KEY |  |  |
| webui/features/audio/voxcpm_panel.py:73 | st.session_state.pop | VOXCPM_PROMPT_TEXT_SESSION_KEY |  |  |
| webui/features/audio/voxcpm_panel.py:78 | st.session_state.get | VOXCPM_PROMPT_EXAMPLE_MODE_SESSION_KEY |  |  |
| webui/features/audio/voxcpm_panel.py:86 | st.session_state.get | VOXCPM_HIGH_FIDELITY_SESSION_KEY |  |  |
| webui/features/audio/voxcpm_panel.py:88 | st.session_state.get | VOXCPM_SEPARATE_PROMPT_AUDIO_SESSION_KEY |  |  |
| webui/features/audio/voxcpm_panel.py:94 | st.session_state.get | VOXCPM_HIGH_FIDELITY_SESSION_KEY |  |  |
| webui/features/audio/voxcpm_panel.py:96 | st.session_state.get | VOXCPM_SEPARATE_PROMPT_AUDIO_SESSION_KEY |  |  |
| webui/features/audio/voxcpm_panel.py:102 | st.session_state.get | VOXCPM_HIGH_FIDELITY_SESSION_KEY |  |  |
| webui/features/audio/voxcpm_panel.py:104 | st.session_state.get | VOXCPM_PROMPT_AUDIO_ERROR_SESSION_KEY |  |  |
| webui/features/audio/voxcpm_panel.py:111 | st.session_state.get | VOXCPM_SEPARATE_PROMPT_AUDIO_SESSION_KEY |  |  |
| webui/features/audio/voxcpm_panel.py:125 | st.session_state.get | VOXCPM_REFERENCE_AUDIO_ERROR_SESSION_KEY |  |  |
| webui/features/audio/voxcpm_panel.py:134 | st.session_state.pop | VOXCPM_REFERENCE_AUDIO_SESSION_KEY |  |  |
| webui/features/audio/voxcpm_panel.py:135 | st.session_state.pop | VOXCPM_REFERENCE_AUDIO_ERROR_SESSION_KEY |  |  |
| webui/features/audio/voxcpm_panel.py:137 | st.session_state.pop | VOXCPM_HIGH_FIDELITY_SESSION_KEY |  |  |
| webui/features/audio/voxcpm_panel.py:142 | st.session_state.pop | VOXCPM_REFERENCE_AUDIO_SESSION_KEY |  |  |
| webui/features/audio/voxcpm_panel.py:149 | st.session_state.pop | VOXCPM_REFERENCE_AUDIO_SESSION_KEY |  |  |
| webui/features/audio/voxcpm_panel.py:159 | st.session_state.get | VOXCPM_REFERENCE_AUDIO_SESSION_KEY |  |  |
| webui/features/audio/voxcpm_panel.py:161 | st.session_state.pop | VOXCPM_REFERENCE_AUDIO_ERROR_SESSION_KEY |  |  |
| webui/features/audio/voxcpm_panel.py:165 | st.spinner | tr('Validating VoxCPM Reference Audio') |  |  |
| webui/features/audio/voxcpm_panel.py:174 | st.session_state.pop | VOXCPM_REFERENCE_AUDIO_SESSION_KEY |  |  |
| webui/features/audio/voxcpm_panel.py:186 | st.session_state.get | VOXCPM_SEPARATE_PROMPT_AUDIO_SESSION_KEY |  |  |
| webui/features/audio/voxcpm_panel.py:189 | st.session_state.pop | VOXCPM_REFERENCE_AUDIO_ERROR_SESSION_KEY |  |  |
| webui/features/audio/voxcpm_panel.py:196 | st.session_state.pop | VOXCPM_PROMPT_AUDIO_SESSION_KEY |  |  |
| webui/features/audio/voxcpm_panel.py:197 | st.session_state.pop | VOXCPM_PROMPT_AUDIO_ERROR_SESSION_KEY |  |  |
| webui/features/audio/voxcpm_panel.py:202 | st.session_state.pop | VOXCPM_PROMPT_AUDIO_SESSION_KEY |  |  |
| webui/features/audio/voxcpm_panel.py:208 | st.session_state.pop | VOXCPM_PROMPT_AUDIO_SESSION_KEY |  |  |
| webui/features/audio/voxcpm_panel.py:217 | st.session_state.get | VOXCPM_PROMPT_AUDIO_SESSION_KEY |  |  |
| webui/features/audio/voxcpm_panel.py:219 | st.session_state.pop | VOXCPM_PROMPT_AUDIO_ERROR_SESSION_KEY |  |  |
| webui/features/audio/voxcpm_panel.py:223 | st.spinner | tr('Validating VoxCPM Prompt Audio') |  |  |
| webui/features/audio/voxcpm_panel.py:229 | st.session_state.pop | VOXCPM_PROMPT_AUDIO_SESSION_KEY |  |  |
| webui/features/audio/voxcpm_panel.py:240 | st.session_state.pop | VOXCPM_PROMPT_AUDIO_ERROR_SESSION_KEY |  |  |
| webui/features/audio/voxcpm_panel.py:245 | st.file_uploader | tr('VoxCPM Reference Audio') |  | key='voxcpm_reference_audio_uploader'; help=tr('VoxCPM Reference Audio Help'); type=list(voxcpm.VOXCPM_REFERENCE_AUDIO_FILE_TYPES) |
| webui/features/audio/voxcpm_panel.py:252 | st.caption | tr('VoxCPM Reference Audio Notice') |  |  |
| webui/features/audio/voxcpm_panel.py:253 | st.session_state.get | VOXCPM_REFERENCE_AUDIO_ERROR_SESSION_KEY |  |  |
| webui/features/audio/voxcpm_panel.py:257 | st.error | tr('VoxCPM Reference Audio Invalid').format(error=reference_audio_error) |  |  |
| webui/features/audio/voxcpm_panel.py:264 | st.toggle | tr('VoxCPM High Fidelity Delivery') |  | key=VOXCPM_HIGH_FIDELITY_SESSION_KEY; help=tr('VoxCPM High Fidelity Delivery Help') |
| webui/features/audio/voxcpm_panel.py:270 | st.toggle | tr('VoxCPM Separate Prompt Audio') |  | key=VOXCPM_SEPARATE_PROMPT_AUDIO_SESSION_KEY; help=tr('VoxCPM Separate Prompt Audio Help') |
| webui/features/audio/voxcpm_panel.py:277 | st.file_uploader | tr('VoxCPM Prompt Audio') |  | key='voxcpm_prompt_audio_uploader'; help=tr('VoxCPM Prompt Audio Help'); type=list(voxcpm.VOXCPM_REFERENCE_AUDIO_FILE_TYPES) |
| webui/features/audio/voxcpm_panel.py:287 | st.button | tr('Transcribe VoxCPM Prompt Audio') |  | key='transcribe_voxcpm_prompt_audio_button'; help=tr('Transcribe VoxCPM Prompt Audio Help'); disabled=not bool(effective_prompt_audio) |
| webui/features/audio/voxcpm_panel.py:296 | st.spinner | tr('Transcribing VoxCPM Prompt Audio') |  |  |
| webui/features/audio/voxcpm_panel.py:309 | st.toast | tr('VoxCPM Prompt Audio Transcribed') |  |  |
| webui/features/audio/voxcpm_panel.py:311 | st.error | tr('VoxCPM Prompt Audio Transcription Failed') |  |  |
| webui/features/audio/voxcpm_panel.py:312 | st.text_area | tr('VoxCPM Prompt Text') |  | key=VOXCPM_PROMPT_TEXT_SESSION_KEY; help=tr('VoxCPM Prompt Text Help') |
| webui/features/audio/voxcpm_panel.py:318 | st.caption | tr('VoxCPM Prompt Transcript Review') |  |  |
| webui/features/audio/voxcpm_panel.py:321 | st.error | tr('VoxCPM Prompt Invalid').format(error=prompt_error) |  |  |
| webui/features/audio/voxcpm_panel.py:332 | st.session_state.pop | 'voxcpm_reference_audio_uploader' |  |  |
| webui/features/audio/voxcpm_panel.py:333 | st.session_state.pop | VOXCPM_REFERENCE_AUDIO_SESSION_KEY |  |  |
| webui/features/audio/voxcpm_panel.py:334 | st.session_state.pop | VOXCPM_REFERENCE_AUDIO_ERROR_SESSION_KEY |  |  |
| webui/features/audio/voxcpm_panel.py:335 | st.session_state.pop | 'voxcpm_prompt_audio_uploader' |  |  |
| webui/features/audio/voxcpm_panel.py:336 | st.session_state.pop | VOXCPM_PROMPT_AUDIO_SESSION_KEY |  |  |
| webui/features/audio/voxcpm_panel.py:337 | st.session_state.pop | VOXCPM_PROMPT_AUDIO_ERROR_SESSION_KEY |  |  |
| webui/features/audio/voxcpm_panel.py:338 | st.session_state.pop | VOXCPM_PROMPT_TEXT_SESSION_KEY |  |  |
| webui/features/audio/voxcpm_panel.py:339 | st.session_state.pop | VOXCPM_HIGH_FIDELITY_SESSION_KEY |  |  |
| webui/features/audio/voxcpm_panel.py:340 | st.session_state.pop | VOXCPM_SEPARATE_PROMPT_AUDIO_SESSION_KEY |  |  |
| webui/features/audio/voxcpm_panel.py:341 | st.session_state.pop | VOXCPM_PROMPT_EXAMPLE_MODE_SESSION_KEY |  |  |
| webui/features/generation/admission.py:53 | st.session_state.get | VOXCPM_REFERENCE_AUDIO_ERROR_SESSION_KEY |  |  |
| webui/features/generation/admission.py:98 | st.session_state.get | 'aigei_confirm_charge' |  |  |
| webui/features/generation/admission.py:99 | st.session_state.get | 'aigei_charge_signature' |  |  |
| webui/features/generation/admission.py:119 | st.session_state.get | 'jalapeno_confirm_charge' |  |  |
| webui/features/generation/admission.py:121 | st.session_state.get | 'jalapeno_charge_signature' |  |  |
| webui/features/generation/admission.py:133 | st.session_state.get | 'infistar_confirm_charge' |  |  |
| webui/features/generation/admission.py:134 | st.session_state.get | 'infistar_charge_scope' |  |  |
| webui/features/generation/admission.py:147 | st.session_state.get | 'hiapi_confirm_charge' |  |  |
| webui/features/generation/admission.py:148 | st.session_state.get | 'hiapi_charge_scope' |  |  |
| webui/features/generation/admission.py:163 | st.session_state.get | 'hotapi_confirm_charge' |  |  |
| webui/features/generation/admission.py:164 | st.session_state.get | 'hotapi_charge_scope' |  |  |
| webui/features/generation/admission.py:173 | st.session_state.get | 'yir_confirm_charge' |  |  |
| webui/features/generation/admission.py:174 | st.session_state.get | 'yir_charge_scope' |  |  |
| webui/features/generation/admission.py:184 | st.session_state.get | 'pixelrouter_confirm_charge' |  |  |
| webui/features/generation/admission.py:185 | st.session_state.get | 'pixelrouter_charge_scope' |  |  |
| webui/features/generation/admission.py:195 | st.session_state.get | 'martllm_confirm_charge' |  |  |
| webui/features/generation/admission.py:196 | st.session_state.get | 'martllm_charge_scope' |  |  |
| webui/features/generation/admission.py:209 | st.session_state.get | 'imagineart_confirm_charge' |  |  |
| webui/features/generation/admission.py:210 | st.session_state.get | 'imagineart_charge_scope' |  |  |
| webui/features/generation/admission.py:223 | st.session_state.get | 'studiorouter_confirm_charge' |  |  |
| webui/features/generation/admission.py:224 | st.session_state.get | 'studiorouter_charge_scope' |  |  |
| webui/features/generation/admission.py:237 | st.session_state.get | 'beatapi_confirm_charge' |  |  |
| webui/features/generation/admission.py:238 | st.session_state.get | 'beatapi_charge_scope' |  |  |
| webui/features/generation/admission.py:250 | st.session_state.get | 'modelflare_confirm_charge' |  |  |
| webui/features/generation/admission.py:251 | st.session_state.get | 'modelflare_charge_scope' |  |  |
| webui/features/generation/admission.py:303 | st.session_state.get | f'{key}_scope' |  |  |
| webui/features/generation/admission.py:303 | st.session_state.get | key |  |  |
| webui/features/generation/admission.py:326 | st.session_state.get | 'loomloom_video_batch' |  |  |
| webui/features/generation/admission.py:327 | st.session_state.get | 'loomloom_video_quote' |  |  |
| webui/features/generation/admission.py:332 | st.session_state.get | 'loomloom_video_input_signature' |  |  |
| webui/features/generation/admission.py:337 | st.session_state.get | 'loomloom_video_confirm_charge' |  |  |
| webui/features/generation/admission.py:345 | st.session_state.get | 'loomloom_video_client_request_id' |  |  |
| webui/features/generation/controls.py:24 | st.session_state.get | 'video_script' |  |  |
| webui/features/generation/controls.py:24 | st.session_state.get | 'video_subject' |  |  |
| webui/features/generation/controls.py:42 | st.session_state.get | 'task_restore_upload_requirements' |  |  |
| webui/features/generation/controls.py:46 | st.session_state.get | 'local_video_materials' |  |  |
| webui/features/generation/controls.py:58 | st.warning | tr('Task Restore Local Materials Warning') |  |  |
| webui/features/generation/controls.py:60 | st.warning | tr('Task Restore Custom Audio Warning') |  |  |
| webui/features/generation/controls.py:64 | st.session_state.pop | 'task_restore_upload_requirements' |  |  |
| webui/features/generation/controls.py:69 | st.button | tr('Generate Video') |  | key='generate_video_button'; disabled=generation_busy; type='primary' |
| webui/features/generation/loomloom_video.py:119 | st.session_state.get | 'loomloom_video_capability_fingerprint' |  |  |
| webui/features/generation/loomloom_video.py:126 | st.session_state.get | 'loomloom_video_capability_load_attempt' |  |  |
| webui/features/generation/loomloom_video.py:141 | st.session_state.get | 'loomloom_video_capability' |  |  |
| webui/features/generation/loomloom_video.py:219 | st.session_state.get | 'loomloom_video_model_id' |  |  |
| webui/features/generation/loomloom_video.py:230 | st.session_state.get | 'loomloom_video_capability' |  |  |
| webui/features/generation/loomloom_video.py:233 | st.session_state.get | 'loomloom_video_capability_fingerprint' |  |  |
| webui/features/generation/loomloom_video.py:237 | st.session_state.get | 'loomloom_video_scene_count' |  |  |
| webui/features/generation/loomloom_video.py:278 | st.caption | tr('Shengsuan Cloud AI Video Help') |  |  |
| webui/features/generation/loomloom_video.py:286 | st.caption | tr('Shengsuan Cloud API Key Reused') |  |  |
| webui/features/generation/loomloom_video.py:290 | st.button | tr('Refresh AI Video Models') |  | key='loomloom_refresh_video_models'; disabled=not token |
| webui/features/generation/loomloom_video.py:298 | st.session_state.get | 'loomloom_video_capability_error' |  |  |
| webui/features/generation/loomloom_video.py:301 | st.warning | tr('AI Video Model List Load Failed').format(error=capability_error) |  |  |
| webui/features/generation/loomloom_video.py:306 | st.session_state.get | 'loomloom_video_model_id' |  |  |
| webui/features/generation/loomloom_video.py:331 | st.error | tr('Selected AI Video Model Unavailable') |  |  |
| webui/features/generation/loomloom_video.py:337 | st.caption | tr('AI Video Model Reference Price').format(price=detailed_price) |  |  |
| webui/features/generation/loomloom_video.py:347 | st.error | tr('Selected AI Video Ratio Unavailable') |  |  |
| webui/features/generation/loomloom_video.py:351 | st.session_state.get | 'loomloom_video_scene_autofill_digest' |  |  |
| webui/features/generation/loomloom_video.py:364 | st.number_input | tr('AI Video Scene Count') |  | min_value=1; max_value=loomloom.MAX_VIDEO_SCENES; step=1; key='loomloom_video_scene_count' |
| webui/features/generation/loomloom_video.py:398 | st.warning | coverage_message |  |  |
| webui/features/generation/loomloom_video.py:400 | st.caption | coverage_message |  |  |
| webui/features/generation/loomloom_video.py:404 | st.warning | tr('Shengsuan Cloud API Key Required') |  |  |
| webui/features/generation/loomloom_video.py:406 | st.session_state.get | 'loomloom_video_quote' |  |  |
| webui/features/generation/loomloom_video.py:407 | st.session_state.get | 'loomloom_video_batch' |  |  |
| webui/features/generation/loomloom_video.py:411 | st.session_state.get | 'loomloom_video_input_signature' |  |  |
| webui/features/generation/loomloom_video.py:415 | st.session_state.get | 'loomloom_video_quote_error_signature' |  |  |
| webui/features/generation/loomloom_video.py:418 | st.session_state.get | 'loomloom_video_quote_error' |  |  |
| webui/features/generation/loomloom_video.py:443 | st.session_state.get | 'loomloom_video_quote_error' |  |  |
| webui/features/generation/loomloom_video.py:444 | st.error | st.session_state['loomloom_video_quote_error'] |  |  |
| webui/features/generation/loomloom_video.py:445 | st.button | tr('Retry AI Video Quote') |  | key='loomloom_retry_video_quote' |
| webui/features/generation/loomloom_video.py:451 | st.session_state.get | 'loomloom_video_quote' |  |  |
| webui/features/generation/loomloom_video.py:452 | st.session_state.get | 'loomloom_video_batch' |  |  |
| webui/features/generation/loomloom_video.py:459 | st.warning | tr('AI Video Quote Estimate Incomplete') |  |  |
| webui/features/generation/loomloom_video.py:461 | st.success | tr('AI Video Quote Summary Singular' if quote_result.task_count == 1 else 'AI Vi… |  |  |
| webui/features/generation/loomloom_video.py:473 | st.session_state.get | 'loomloom_video_input_signature' |  |  |
| webui/features/generation/loomloom_video.py:476 | st.warning | tr('LoomLoom Quote Changed Warning') |  |  |
| webui/features/generation/loomloom_video.py:477 | st.checkbox | tr('Confirm AI Video Charge') |  | key='loomloom_video_confirm_charge'; help=tr('Confirm AI Video Charge Help'); disabled=not quote_is_current |
| webui/features/generation/panel.py:82 | st.expander | tr('Generation Logs') |  | key=f'generation_logs_{task_id}'; on_change='rerun' |
| webui/features/generation/panel.py:90 | st.code | '\n'.join(log_records) |  |  |
| webui/features/generation/panel.py:92 | st.caption | tr('Generation Logs Empty') |  |  |
| webui/features/generation/panel.py:117 | st.html | '<ol class="mpt-generation-steps" role="list">' + ''.join(items) + '</ol>' |  |  |
| webui/features/generation/panel.py:125 | st.html | f'<div class="mpt-generation-header {status}"><h3>{html.escape(title)}</h3>{perc… |  |  |
| webui/features/generation/panel.py:137 | st.progress | progress |  |  |
| webui/features/generation/panel.py:158 | st.html | '<div class="mpt-generation-meta">' + ''.join((f'<span>{item}</span>' for item i… |  |  |
| webui/features/generation/panel.py:176 | st.html | f'<div class="mpt-generation-remote"><span>{display}</span><button type="button"… |  |  |
| webui/features/generation/panel.py:193 | st.warning | tr('Generation Poll Retry Hint') |  |  |
| webui/features/generation/panel.py:195 | st.caption | tr('Generation Long Wait Hint') |  |  |
| webui/features/generation/panel.py:198 | st.caption | tr('Generation Downloaded').format(size=f'{downloaded:.1f}') |  |  |
| webui/features/generation/run_view.py:49 | st.session_state.get | 'current_generation_task_id' |  |  |
| webui/features/generation/run_view.py:52 | st.query_params.get | 'generation_task' |  |  |
| webui/features/generation/run_view.py:77 | st.container |  |  |  |
| webui/features/generation/run_view.py:78 | st.warning | tr('Generated Video Files Unavailable') |  |  |
| webui/features/generation/run_view.py:81 | st.container |  |  | key='generation_status' |
| webui/features/generation/run_view.py:88 | st.container |  |  | key='generation_status' |
| webui/features/generation/run_view.py:115 | st.container |  |  | key='generation_status' |
| webui/features/generation/run_view.py:118 | st.error | error |  |  |
| webui/features/generation/run_view.py:120 | st.warning | tr('Generation Existing Task Hint') |  |  |
| webui/features/generation/run_view.py:125 | st.container |  |  | key='generation_status' |
| webui/features/generation/run_view.py:126 | st.error | tr('Video Generation Failed') |  |  |
| webui/features/generation/run_view.py:130 | st.container |  |  | key='generation_status' |
| webui/features/generation/run_view.py:137 | st.warning | tr('Batch Material Reuse Warning').format(index=warning.get('video_index', ''), … |  |  |
| webui/features/generation/run_view.py:143 | st.warning | tr('Sonilo BGM Fallback Warning').format(index=warning.get('video_index', '')) |  |  |
| webui/features/generation/run_view.py:152 | st.warning | tr('ElevenLabs BGM Fallback Warning').format(index=warning.get('video_index', ''… |  |  |
| webui/features/generation/run_view.py:158 | st.warning | tr('useapi.net BGM Fallback Warning').format(index=warning.get('video_index', ''… |  |  |
| webui/features/generation/run_view.py:164 | st.warning | str(warning) |  |  |
| webui/features/generation/run_view.py:182 | st.warning | tr('Generated Video Files Unavailable') |  |  |
| webui/features/generation/run_view.py:187 | st.columns | 3 |  |  |
| webui/features/generation/run_view.py:199 | st.video | videos_by_index[selected_index] |  |  |
| webui/features/generation/run_view.py:211 | st.download_button | download_label |  | key=f'download_generated_video_{task_id}_{video_index}' |
| webui/features/generation/run_view.py:229 | st.session_state.get | 'handled_generation_task_id' |  |  |
| webui/features/generation/run_view.py:240 | st.fragment |  |  |  |
| webui/features/generation/run_view.py:249 | st.session_state.get | _LAST_PROGRESS_SNAPSHOT |  |  |
| webui/features/generation/run_view.py:253 | st.warning | tr('Generation Status Unavailable') |  |  |
| webui/features/generation/run_view.py:260 | st.session_state.pop | _LAST_PROGRESS_SNAPSHOT |  |  |
| webui/features/generation/run_view.py:262 | st.warning | tr('Generation Task Unavailable') |  |  |
| webui/features/generation/run_view.py:268 | st.rerun |  |  |  |
| webui/features/generation/run_view.py:274 | st.warning | tr('Generation Untracked Worker Hint') |  |  |
| webui/features/generation/run_view.py:275 | st.button | tr('Stop Tracking Generation') |  | key=f'stop_tracking_generation_{task_id}' |
| webui/features/generation/run_view.py:278 | st.query_params.pop | 'generation_task' |  |  |
| webui/features/generation/run_view.py:279 | st.rerun |  |  |  |
| webui/features/generation/run_view.py:287 | st.session_state.pop | _LAST_PROGRESS_SNAPSHOT |  |  |
| webui/features/generation/run_view.py:290 | st.session_state.get | _LAST_PROGRESS_SNAPSHOT |  |  |
| webui/features/generation/run_view.py:292 | st.session_state.pop | _LAST_PROGRESS_SNAPSHOT |  |  |
| webui/features/generation/run_view.py:305 | st.session_state.pop | _LAST_PROGRESS_SNAPSHOT |  |  |
| webui/features/generation/run_view.py:306 | st.warning | tr('Generation Task Unavailable') |  |  |
| webui/features/generation/run_view.py:310 | st.session_state.pop | _LAST_PROGRESS_SNAPSHOT |  |  |
| webui/features/generation/submission.py:43 | st.error | tr('Invalid Background Music') |  |  |
| webui/features/generation/submission.py:44 | st.stop |  |  |  |
| webui/features/generation/submission.py:48 | st.error | tr('Background Music Validation Failed') |  |  |
| webui/features/generation/submission.py:49 | st.stop |  |  |  |
| webui/features/generation/submission.py:97 | st.error | tr('Video Generation Failed') |  |  |
| webui/features/generation/submission.py:98 | st.stop |  |  |  |
| webui/features/generation/submission.py:102 | st.error | str(exc) |  |  |
| webui/features/generation/submission.py:103 | st.stop |  |  |  |
| webui/features/generation/submission.py:107 | st.error | str(exc) |  |  |
| webui/features/generation/submission.py:108 | st.stop |  |  |  |
| webui/features/generation/submission.py:111 | st.error | tr('Unsupported Upload File Type') |  |  |
| webui/features/generation/submission.py:112 | st.stop |  |  |  |
| webui/features/generation/submission.py:124 | st.error | str(exc) |  |  |
| webui/features/generation/submission.py:125 | st.stop |  |  |  |
| webui/features/generation/submission.py:129 | st.error | str(exc) |  |  |
| webui/features/generation/submission.py:130 | st.stop |  |  |  |
| webui/features/generation/submission.py:170 | st.error | tr('Video Generation Failed') |  |  |
| webui/features/generation/submission.py:171 | st.stop |  |  |  |
| webui/features/generation/submission.py:188 | st.session_state.get | 'pending_generation_task_id' |  |  |
| webui/features/generation/submission.py:194 | st.rerun |  |  |  |
| webui/features/generation/submission.py:211 | st.error | str(exc) |  |  |
| webui/features/generation/submission.py:212 | st.stop |  |  |  |
| webui/features/generation/submission.py:225 | st.toast | tr('Generating Video') |  |  |
| webui/features/generation/submission.py:238 | st.error | tr('Video Generation Failed') |  |  |
| webui/features/generation/submission.py:239 | st.stop |  |  |  |
| webui/features/generation/submission.py:274 | st.rerun |  |  |  |
| webui/features/material/clipcloud_price.py:18 | st.session_state.get | 'clipcloud_price' |  |  |
| webui/features/material/clipcloud_price.py:19 | st.session_state.get | 'generate_video_button' |  |  |
| webui/features/material/clipcloud_price.py:38 | st.session_state.get | 'clipcloud_price' |  |  |
| webui/features/material/clipcloud_price.py:38 | st.session_state.get('clipcloud_price') or {}.get | 'price' |  |  |
| webui/features/material/clipcloud_price.py:43 | st.session_state.get | charge_key |  |  |
| webui/features/material/clipcloud_price.py:46 | st.session_state.pop | 'clipcloud_confirmed_price' |  |  |
| webui/features/material/clipcloud_price.py:55 | st.session_state.get | 'clipcloud_confirmed_price' |  |  |
| webui/features/material/clipcloud_price.py:75 | st.error | tr('Unsupported ClipCloud Style').format(style=settings.get('clipcloud_style')) |  |  |
| webui/features/material/clipcloud_price.py:79 | st.caption | tr('ClipCloud Price Unknown') |  |  |
| webui/features/material/clipcloud_price.py:86 | st.caption | text |  |  |
| webui/features/material/panel.py:48 | st.session_state.get | 'match_materials_to_script' |  |  |
| webui/features/material/panel.py:51 | st.session_state.get | widget_key |  |  |
| webui/features/material/panel.py:57 | st.session_state.pop | previous_key |  |  |
| webui/features/material/panel.py:71 | st.file_uploader | tr('Upload Local Files') |  | key='local_video_materials_uploader'; type=local_file_types + [file_type.upper() for file_type in local_file_types]; accept_multiple_files=True |
| webui/features/material/panel.py:88 | st.container |  |  |  |
| webui/features/material/panel.py:89 | st.write | tr('Video Settings') |  |  |
| webui/features/material/panel.py:132 | st.container |  |  |  |
| webui/features/material/panel.py:135 | st.caption | tr('Aigei Current Keywords Are English') |  | width='content' |
| webui/features/material/panel.py:139 | st.button | tr('Aigei Regenerate Chinese Keywords') |  | key='aigei_regenerate_chinese_keywords'; help=None if has_narration else tr('Please Enter the Video Subject'); disabled=not has_narration; type='secondary' |
| webui/features/material/panel.py:150 | st.session_state.get | 'aigei_charge_signature' |  |  |
| webui/features/material/panel.py:154 | st.caption | tr('Aigei Billing Notice') |  |  |
| webui/features/material/panel.py:155 | st.checkbox | tr('Confirm Aigei Charge') |  | key='aigei_confirm_charge' |
| webui/features/material/panel.py:157 | st.caption | tr('aigei.key_required') |  |  |
| webui/features/material/panel.py:168 | st.caption | tr('Infistar AI Video Help') |  |  |
| webui/features/material/panel.py:187 | st.caption | tr('Jalapeno Cloud Video Help') |  |  |
| webui/features/material/panel.py:189 | st.caption | tr('Jalapeno Cloud Video Specification').format(model=video_model, resolution=st… |  |  |
| webui/features/material/panel.py:194 | st.caption | tr('WaveSpeed AI Video Help') |  |  |
| webui/features/material/panel.py:196 | st.caption | tr('Volcano Engine Seedance Help') |  |  |
| webui/features/material/panel.py:198 | st.caption | f"[OfoxAI]({OFOX_REFERRAL_URL}) · {tr('OFox AI Video Help')}" |  |  |
| webui/features/material/panel.py:200 | st.caption | tr('Metaso MiniMax H3 Help') |  |  |
| webui/features/material/panel.py:202 | st.caption | tr('MuAPI AI Video Help') |  |  |
| webui/features/material/panel.py:204 | st.caption | tr('useapi.net AI Video Help') |  |  |
| webui/features/material/panel.py:206 | st.caption | tr('useapi.net Nano Banana Images Help') |  |  |
| webui/features/material/panel.py:208 | st.caption | tr('ClipCloud AI Images Help') |  |  |
| webui/features/material/panel.py:228 | st.session_state.get | 'match_materials_to_script' |  |  |
| webui/features/material/panel.py:232 | st.checkbox | tr('Match Materials to Script Order') |  | key='match_materials_to_script'; help=tr('Match Materials to Script Order Help'); on_change=sync_script_order_concat_mode |
| webui/features/material/panel.py:432 | st.session_state.get | clip_speed_key |  |  |
| webui/features/material/panel.py:437 | st.slider | tr('Clip Speed') |  | min_value=0.5; max_value=2.0; step=0.05; key=clip_speed_key; help=tr('Clip Speed Help'); format='%.2fx' |
| webui/features/material/panel.py:540 | st.warning | notice |  |  |
| webui/features/material/panel.py:541 | st.checkbox | tr('Confirm Jalapeno Cloud Charge') |  | key='jalapeno_confirm_charge' |
| webui/features/material/panel.py:549 | st.container |  |  |  |
| webui/features/material/panel.py:551 | st.container |  |  |  |
| webui/features/material/panel.py:555 | st.container |  |  |  |
| webui/features/material/panel.py:557 | st.container |  |  |  |
| webui/features/material/panel.py:562 | st.container |  |  |  |
| webui/features/material/video_providers.py:119 | st.warning | tr(f'{label} Billing Notice').format(min=minimum, max=maximum, **values) |  |  |
| webui/features/material/video_providers.py:122 | st.warning | tr('Metaso MiniMax Billing Notice Uploaded Audio').format(duration=params.video_… |  |  |
| webui/features/material/video_providers.py:126 | st.warning | tr('Material Billing Notice Uploaded Audio') |  |  |
| webui/features/material/video_providers.py:128 | st.warning | tr(f'{label} Billing Notice Without Script').format(**values) |  |  |
| webui/features/material/video_providers.py:138 | st.session_state.get | scope_key |  |  |
| webui/features/material/video_providers.py:148 | st.warning | tr('ClipCloud Price Changed') |  |  |
| webui/features/material/video_providers.py:149 | st.checkbox | tr(f'Confirm {label} Charge') |  | key=key; help=tr(f'Confirm {label} Charge Help') |
| webui/features/material/video_providers.py:158 | st.session_state.get | 'jalapeno_charge_signature' |  |  |
| webui/features/material/video_providers.py:182 | st.error | tr('Infistar Video Invalid Model') |  |  |
| webui/features/material/video_providers.py:188 | st.session_state.get | 'infistar_previous_video_model' |  |  |
| webui/features/material/video_providers.py:194 | st.caption | tr('Infistar Video Specification').format(seconds=profile['seconds'], size=profi… |  |  |
| webui/features/material/video_providers.py:196 | st.info | tr('Infistar MiniMax Landscape Help') |  |  |
| webui/features/material/video_providers.py:211 | st.error | tr(f'Unsupported {label} text-to-video model') |  |  |
| webui/features/material/video_providers.py:221 | st.caption | tr(f'{label} Video Specification').format(seconds=profile.seconds, resolution=pr… |  |  |
| webui/features/material/video_providers.py:239 | st.session_state.pop | 'infistar_charge_scope' |  |  |
| webui/features/material/video_providers.py:240 | st.caption | str(exc) |  |  |
| webui/features/material/video_providers.py:243 | st.session_state.get | 'infistar_charge_scope' |  |  |
| webui/features/material/video_providers.py:246 | st.warning | tr('Infistar Video Billing Notice') |  |  |
| webui/features/material/video_providers.py:247 | st.checkbox | tr('Confirm Infistar Charge') |  | key='infistar_confirm_charge' |
| webui/features/material/video_providers.py:260 | st.caption | tr(str(exc)) |  |  |
| webui/features/material/video_providers.py:263 | st.session_state.get | 'hiapi_charge_scope' |  |  |
| webui/features/material/video_providers.py:266 | st.checkbox | tr('Confirm HiAPI Charge') |  | key='hiapi_confirm_charge' |
| webui/features/material/video_providers.py:274 | st.error | tr('Unsupported Yir text-to-video model') |  |  |
| webui/features/material/video_providers.py:284 | st.caption | tr('Yir Video Specification').format(seconds=profile.seconds, resolution=profile… |  |  |
| webui/features/material/video_providers.py:300 | st.caption | tr(str(exc)) |  |  |
| webui/features/material/video_providers.py:303 | st.session_state.get | 'yir_charge_scope' |  |  |
| webui/features/material/video_providers.py:306 | st.warning | tr('Yir Video Billing Notice') |  |  |
| webui/features/material/video_providers.py:307 | st.checkbox | tr('Confirm Yir Charge') |  | key='yir_confirm_charge' |
| webui/features/material/video_providers.py:315 | st.error | tr('Unsupported Pixel Router text-to-video model') |  |  |
| webui/features/material/video_providers.py:325 | st.caption | tr('Pixel Router Video Specification').format(seconds=profile.seconds, resolutio… |  |  |
| webui/features/material/video_providers.py:337 | st.error | tr('Unsupported MartLLM text-to-video model') |  |  |
| webui/features/material/video_providers.py:350 | st.error | tr(str(exc)) |  |  |
| webui/features/material/video_providers.py:352 | st.caption | tr('MartLLM Video Specification').format(seconds=profile.seconds, resolution=pro… |  |  |
| webui/features/material/video_providers.py:364 | st.error | tr('Unsupported ImagineArt text-to-video model') |  |  |
| webui/features/material/video_providers.py:374 | st.caption | tr('ImagineArt Video Specification').format(seconds=profile.seconds, resolution=… |  |  |
| webui/features/material/video_providers.py:391 | st.error | tr('Unsupported Studio Router text-to-video model') |  |  |
| webui/features/material/video_providers.py:401 | st.caption | tr('Studio Router Video Specification').format(seconds=profile.seconds, resoluti… |  |  |
| webui/features/material/video_providers.py:413 | st.caption | tr(str(exc)) |  |  |
| webui/features/material/video_providers.py:418 | st.session_state.get | 'studiorouter_charge_scope' |  |  |
| webui/features/material/video_providers.py:421 | st.warning | tr('Studio Router Video Billing Notice') |  |  |
| webui/features/material/video_providers.py:422 | st.checkbox | tr('Confirm Studio Router Charge') |  | key='studiorouter_confirm_charge' |
| webui/features/material/video_providers.py:430 | st.caption | tr(str(exc)) |  |  |
| webui/features/material/video_providers.py:435 | st.session_state.get | 'pixelrouter_charge_scope' |  |  |
| webui/features/material/video_providers.py:438 | st.warning | tr('Pixel Router Video Billing Notice') |  |  |
| webui/features/material/video_providers.py:439 | st.checkbox | tr('Confirm Pixel Router Charge') |  | key='pixelrouter_confirm_charge' |
| webui/features/material/video_providers.py:448 | st.caption | tr(str(exc)) |  |  |
| webui/features/material/video_providers.py:453 | st.session_state.get | 'hotapi_charge_scope' |  |  |
| webui/features/material/video_providers.py:458 | st.warning | tr('HotAPI Video Billing Estimate').format(min=counts[0], max=counts[1]) |  |  |
| webui/features/material/video_providers.py:460 | st.warning | tr('Material Billing Notice Uploaded Audio') |  |  |
| webui/features/material/video_providers.py:462 | st.warning | tr('HotAPI Video Billing Notice') |  |  |
| webui/features/material/video_providers.py:463 | st.checkbox | tr('Confirm HotAPI Charge') |  | key='hotapi_confirm_charge' |
| webui/features/material/video_providers.py:471 | st.caption | tr(str(exc)) |  |  |
| webui/features/material/video_providers.py:476 | st.session_state.get | 'martllm_charge_scope' |  |  |
| webui/features/material/video_providers.py:479 | st.warning | tr('MartLLM Video Billing Notice').format(max_usd=f'{settings.max_usd:g}') |  |  |
| webui/features/material/video_providers.py:480 | st.checkbox | tr('Confirm MartLLM Charge') |  | key='martllm_confirm_charge' |
| webui/features/material/video_providers.py:488 | st.caption | tr(str(exc)) |  |  |
| webui/features/material/video_providers.py:491 | st.session_state.get | 'imagineart_charge_scope' |  |  |
| webui/features/material/video_providers.py:494 | st.warning | tr('ImagineArt Video Billing Notice') |  |  |
| webui/features/material/video_providers.py:495 | st.checkbox | tr('Confirm ImagineArt Charge') |  | key='imagineart_confirm_charge' |
| webui/features/material/video_providers.py:503 | st.error | tr('Unsupported BeatAPI text-to-video model') |  |  |
| webui/features/material/video_providers.py:513 | st.caption | tr('BeatAPI Video Specification').format(seconds=profile.seconds, resolution=pro… |  |  |
| webui/features/material/video_providers.py:525 | st.caption | tr(str(exc)) |  |  |
| webui/features/material/video_providers.py:530 | st.session_state.get | 'beatapi_charge_scope' |  |  |
| webui/features/material/video_providers.py:533 | st.warning | tr('BeatAPI Video Billing Notice') |  |  |
| webui/features/material/video_providers.py:534 | st.checkbox | tr('Confirm BeatAPI Charge') |  | key='beatapi_confirm_charge' |
| webui/features/material/video_providers.py:546 | st.session_state.get | widget_key |  |  |
| webui/features/material/video_providers.py:559 | st.caption | tr('Modelflare Video Specification').format(seconds=profile.seconds, resolution=… |  |  |
| webui/features/material/video_providers.py:576 | st.caption | str(exc) |  |  |
| webui/features/material/video_providers.py:579 | st.session_state.get | 'modelflare_charge_scope' |  |  |
| webui/features/material/video_providers.py:582 | st.warning | tr('Modelflare Video Billing Notice') |  |  |
| webui/features/material/video_providers.py:583 | st.checkbox | tr('Confirm Modelflare Charge') |  | key='modelflare_confirm_charge' |
| webui/features/script/loomloom_panel.py:28 | st.session_state.get | 'loomloom_script_candidates' |  |  |
| webui/features/script/loomloom_panel.py:29 | st.session_state.get | 'loomloom_candidate_errors' |  |  |
| webui/features/script/loomloom_panel.py:31 | st.warning | tr('LoomLoom Candidate Errors').format(count=len(errors), details='; '.join((f'#… |  |  |
| webui/features/script/loomloom_panel.py:42 | st.radio | tr('Choose Script Candidate') | list(range(len(candidates))) | key='loomloom_selected_candidate' |
| webui/features/script/loomloom_panel.py:51 | st.code | selected.script |  |  |
| webui/features/script/loomloom_panel.py:52 | st.caption | ', '.join(selected.video_terms) |  |  |
| webui/features/script/loomloom_panel.py:53 | st.button | tr('Use Selected Candidate') |  | key='loomloom_apply_candidate'; type='primary' |
| webui/features/script/loomloom_panel.py:65 | st.toast | tr('LoomLoom Candidate Applied') |  |  |
| webui/features/script/loomloom_panel.py:72 | st.session_state.get | 'loomloom_poll_failure_count' |  |  |
| webui/features/script/loomloom_panel.py:81 | st.rerun |  |  |  |
| webui/features/script/loomloom_panel.py:87 | st.warning | tr('LoomLoom Poll Retry Warning').format(attempt=failure_count, max_attempts=LOO… |  |  |
| webui/features/script/loomloom_panel.py:96 | st.fragment |  |  |  |
| webui/features/script/loomloom_panel.py:98 | st.session_state.get | 'loomloom_run_id' |  |  |
| webui/features/script/loomloom_panel.py:99 | st.session_state.get | 'loomloom_poll_paused' |  |  |
| webui/features/script/loomloom_panel.py:103 | st.session_state.get | 'loomloom_run_account_signature' |  |  |
| webui/features/script/loomloom_panel.py:107 | st.rerun |  |  |  |
| webui/features/script/loomloom_panel.py:109 | st.session_state.get | 'loomloom_poll_retry_after' |  |  |
| webui/features/script/loomloom_panel.py:112 | st.info | tr('LoomLoom Poll Retry Pending').format(seconds=retry_wait_seconds) |  |  |
| webui/features/script/loomloom_panel.py:139 | st.session_state.pop | 'loomloom_run_account_signature' |  |  |
| webui/features/script/loomloom_panel.py:140 | st.rerun |  |  |  |
| webui/features/script/loomloom_panel.py:145 | st.session_state.pop | 'loomloom_run_account_signature' |  |  |
| webui/features/script/loomloom_panel.py:147 | st.rerun |  |  |  |
| webui/features/script/loomloom_panel.py:152 | st.info | tr('LoomLoom Run Progress').format(completed=run.completed_tasks, total=run.tota… |  |  |
| webui/features/script/loomloom_panel.py:162 | st.caption | tr('LoomLoom Batch Script Generation Help') |  |  |
| webui/features/script/loomloom_panel.py:170 | st.warning | tr('Shengsuan Cloud API Key Required') |  |  |
| webui/features/script/loomloom_panel.py:172 | st.columns | 2 |  |  |
| webui/features/script/loomloom_panel.py:173 | candidate_col.number_input | tr('Script Candidate Count') |  | min_value=1; max_value=loomloom.MAX_SCRIPT_CANDIDATES; step=1; key='loomloom_candidate_count' |
| webui/features/script/loomloom_panel.py:180 | duration_col.number_input | tr('Target Script Duration Seconds') |  | min_value=10; max_value=600; step=10; key='loomloom_script_duration_seconds' |
| webui/features/script/loomloom_panel.py:200 | st.button | tr('Get LoomLoom Quote') |  | key='loomloom_quote_scripts'; disabled=not effective_token or bool(st.session_state.get('loomloom_run_id')); type='secondary' |
| webui/features/script/loomloom_panel.py:206 | st.session_state.get | 'loomloom_run_id' |  |  |
| webui/features/script/loomloom_panel.py:209 | st.toast | tr('Please Enter the Video Subject First') |  |  |
| webui/features/script/loomloom_panel.py:210 | st.warning | tr('Please Enter the Video Subject First') |  |  |
| webui/features/script/loomloom_panel.py:224 | st.error | str(exc) |  |  |
| webui/features/script/loomloom_panel.py:231 | st.session_state.pop | 'loomloom_run_account_signature' |  |  |
| webui/features/script/loomloom_panel.py:246 | st.session_state.get | 'loomloom_script_quote' |  |  |
| webui/features/script/loomloom_panel.py:247 | st.session_state.get | 'loomloom_script_batch' |  |  |
| webui/features/script/loomloom_panel.py:253 | st.success | tr('LoomLoom Quote Summary Singular' if quote_result.task_count == 1 else 'LoomL… |  |  |
| webui/features/script/loomloom_panel.py:265 | st.session_state.get | 'loomloom_script_input_signature' |  |  |
| webui/features/script/loomloom_panel.py:268 | st.warning | tr('LoomLoom Quote Changed Warning') |  |  |
| webui/features/script/loomloom_panel.py:269 | st.checkbox | tr('Confirm LoomLoom Charge') |  | key='loomloom_confirm_charge'; disabled=not quote_is_current |
| webui/features/script/loomloom_panel.py:274 | st.session_state.get | 'loomloom_run_id' |  |  |
| webui/features/script/loomloom_panel.py:275 | st.button | tr('Run LoomLoom Batch') |  | key='loomloom_execute_scripts'; disabled=not quote_is_current or not confirm_charge or run_in_progress; type='primary' |
| webui/features/script/loomloom_panel.py:291 | st.error | str(exc) |  |  |
| webui/features/script/loomloom_panel.py:307 | st.toast | tr('LoomLoom Run Submitted') |  |  |
| webui/features/script/loomloom_panel.py:309 | st.session_state.get | 'loomloom_run_error' |  |  |
| webui/features/script/loomloom_panel.py:311 | st.error | tr('LoomLoom Run Failed').format(error=run_error) |  |  |
| webui/features/script/loomloom_panel.py:312 | st.session_state.get | 'loomloom_run_id' |  |  |
| webui/features/script/loomloom_panel.py:313 | st.session_state.get | 'loomloom_run_account_signature' |  |  |
| webui/features/script/loomloom_panel.py:316 | st.warning | tr('LoomLoom Poll Account Changed' if run_identity else 'LoomLoom Poll Account U… |  |  |
| webui/features/script/loomloom_panel.py:319 | st.session_state.get | 'loomloom_poll_paused' |  |  |
| webui/features/script/loomloom_panel.py:320 | st.columns | 2 |  |  |
| webui/features/script/loomloom_panel.py:321 | retry_col.button | tr('Resume LoomLoom Status Check') |  | key='loomloom_resume_status_check'; disabled=identity_mismatch; type='secondary' |
| webui/features/script/loomloom_panel.py:332 | st.rerun |  |  |  |
| webui/features/script/loomloom_panel.py:333 | stop_col.button | tr('Stop Tracking LoomLoom Run') |  | key='loomloom_stop_tracking_run'; help=tr('Stop Tracking LoomLoom Run Help'); type='secondary' |
| webui/features/script/loomloom_panel.py:343 | st.session_state.pop | 'loomloom_run_account_signature' |  |  |
| webui/features/script/loomloom_panel.py:346 | st.rerun |  |  |  |
| webui/features/script/loomloom_panel.py:349 | st.session_state.get | 'loomloom_poll_paused' |  |  |
| webui/features/script/panel.py:67 | st.button | tr('Generate Video Script and Keywords') |  | key='auto_generate_script'; type='secondary' |
| webui/features/script/panel.py:77 | st.toast | tr('Please Enter the Video Subject First') |  |  |
| webui/features/script/panel.py:78 | st.warning | tr('Please Enter the Video Subject First') |  |  |
| webui/features/script/panel.py:81 | st.spinner | tr('Generating Video Script and Keywords') |  |  |
| webui/features/script/panel.py:113 | st.error | tr('Video Script Generation Failed') |  |  |
| webui/features/script/panel.py:123 | st.error | tr('Video Keywords Generation Failed') |  |  |
| webui/features/subtitle/panel.py:31 | st.cache_data |  |  |  |
| webui/features/subtitle/panel.py:85 | st.container |  |  |  |
| webui/features/subtitle/panel.py:86 | st.write | tr('Subtitle Settings') |  |  |
| webui/features/subtitle/panel.py:87 | st.session_state.setdefault | 'subtitle_enabled_checkbox' |  |  |
| webui/features/subtitle/panel.py:94 | st.checkbox | tr('Enable Subtitles') |  | key='subtitle_enabled_checkbox' |
| webui/features/subtitle/panel.py:125 | st.selectbox | tr('Font') | [] | disabled=True |
| webui/features/subtitle/panel.py:218 | st.session_state.setdefault | 'custom_position_input' |  |  |
| webui/features/subtitle/panel.py:221 | st.text_input | tr('Custom Position (% from top)') |  | key='custom_position_input'; disabled=subtitle_settings_disabled |
| webui/features/subtitle/panel.py:229 | st.error | tr('Please enter a value between 0 and 100') |  |  |
| webui/features/subtitle/panel.py:235 | st.error | tr('Please enter a valid number') |  |  |
| webui/features/subtitle/panel.py:239 | st.columns | [0.42, 0.58] |  |  |
| webui/features/subtitle/panel.py:244 | st.session_state.setdefault | 'font_color_picker' |  |  |
| webui/features/subtitle/panel.py:245 | st.color_picker | tr('Font Color') |  | key='font_color_picker'; disabled=subtitle_settings_disabled |
| webui/features/subtitle/panel.py:256 | st.session_state.setdefault | 'font_size_slider' |  |  |
| webui/features/subtitle/panel.py:257 | st.slider | tr('Font Size') |  | key='font_size_slider'; disabled=subtitle_settings_disabled; min=30, max=100 |
| webui/features/subtitle/panel.py:266 | st.columns | [0.42, 0.58] |  |  |
| webui/features/subtitle/panel.py:268 | st.session_state.setdefault | 'stroke_color_picker' |  |  |
| webui/features/subtitle/panel.py:274 | st.color_picker | tr('Stroke Color') |  | key='stroke_color_picker'; disabled=subtitle_settings_disabled |
| webui/features/subtitle/panel.py:281 | st.session_state.setdefault | 'stroke_width_slider' |  |  |
| webui/features/subtitle/panel.py:290 | st.slider | tr('Stroke Width') |  | key='stroke_width_slider'; disabled=subtitle_settings_disabled; min=0.0, max=10.0 |
| webui/features/subtitle/panel.py:300 | st.columns | [0.55, 0.45] |  |  |
| webui/features/subtitle/panel.py:305 | st.session_state.setdefault | 'subtitle_background_enabled_checkbox' |  |  |
| webui/features/subtitle/panel.py:310 | st.checkbox | tr('Enable Subtitle Background') |  | key='subtitle_background_enabled_checkbox'; disabled=subtitle_settings_disabled |
| webui/features/subtitle/panel.py:329 | st.session_state.setdefault | 'subtitle_background_color_picker' |  |  |
| webui/features/subtitle/panel.py:334 | st.color_picker | tr('Subtitle Background Color') |  | key='subtitle_background_color_picker'; disabled=subtitle_settings_disabled or not subtitle_background_enabled |
| webui/features/subtitle/panel.py:360 | st.session_state.setdefault | 'rounded_subtitle_background_checkbox' |  |  |
| webui/features/subtitle/panel.py:364 | st.checkbox | tr('Rounded Subtitle Background') |  | key='rounded_subtitle_background_checkbox'; help=tr('Rounded Subtitle Background Help'); disabled=rounded_background_disabled |
| webui/features/subtitle/panel.py:385 | st.warning | tr('Subtitle Colors Are Indistinguishable') |  |  |
| webui/features/subtitle/panel.py:397 | st.warning | tr('Subtitle Font Does Not Support Text') |  |  |
| webui/features/subtitle/panel.py:399 | st.button | tr('Restore Default Subtitle Settings') |  | key='restore_default_subtitle_settings' |
| webui/features/subtitle/panel.py:406 | st.toast | tr('Default Subtitle Settings Restored') |  |  |
| webui/features/tasks/actions.py:61 | st.toast | f"{tr('Open Task Folder')}: ./storage/{rel_path}" |  |  |
| webui/features/tasks/actions.py:96 | st.session_state.pop | 'task_preview_task_id' |  |  |
| webui/features/tasks/actions.py:97 | st.session_state.pop | 'task_preview_video_file' |  |  |
| webui/features/tasks/actions.py:102 | st.session_state.get | 'task_preview_video_file' |  |  |
| webui/features/tasks/actions.py:106 | st.session_state.get | 'task_preview_task_id' |  |  |
| webui/features/tasks/actions.py:112 | st.divider |  |  |  |
| webui/features/tasks/actions.py:113 | st.columns | [5, 1] |  |  |
| webui/features/tasks/actions.py:116 | preview_cols[1].button | '✕' |  | key='close_task_video_preview'; help=tr('Close') |
| webui/features/tasks/actions.py:125 | st.video | preview_file |  |  |
| webui/features/tasks/history.py:179 | st.session_state.setdefault | 'active_generation_tasks' |  |  |
| webui/features/tasks/history.py:197 | st.session_state.get | 'pending_generation_task_id' |  |  |
| webui/features/tasks/panel.py:44 | st.container |  |  | key=f'task_table_header_{key_prefix}' |
| webui/features/tasks/panel.py:45 | st.columns | [1.1, 1.7, 3.0, 0.8, 1.6] |  |  |
| webui/features/tasks/panel.py:53 | st.info | tr('No Tasks Match Filter') |  |  |
| webui/features/tasks/panel.py:58 | st.session_state.get | page_key |  |  |
| webui/features/tasks/panel.py:62 | st.container |  |  |  |
| webui/features/tasks/panel.py:79 | st.container |  |  | key=f'task_row_{key_prefix}_{safe_task_key}' |
| webui/features/tasks/panel.py:82 | st.columns | [1.1, 1.7, 3.0, 0.8, 1.6] |  |  |
| webui/features/tasks/panel.py:98 | st.button | play_label |  | key=f'play_task_{key_prefix}_{task_id}'; help=play_label; disabled=not has_video |
| webui/features/tasks/panel.py:110 | st.button | open_label |  | key=f'open_task_{key_prefix}_{task_id}'; help=open_label |
| webui/features/tasks/panel.py:125 | st.button | restore_label |  | key=f'restore_task_{key_prefix}_{task_id}'; help=restore_label; disabled=is_processing or not has_restore_data |
| webui/features/tasks/panel.py:142 | st.button | delete_label |  | key=f'delete_task_{key_prefix}_{task_id}'; help=delete_help; disabled=is_busy; args=(task,) |
| webui/features/tasks/panel.py:154 | st.columns | [1, 2, 1] |  |  |
| webui/features/tasks/panel.py:155 | previous.button | tr('Task Previous Page') |  | key=f'task_previous_{key_prefix}'; disabled=page == 0; width='stretch'; args=({page_key: page - 1},) |
| webui/features/tasks/panel.py:163 | following.button | tr('Task Next Page') |  | key=f'task_next_{key_prefix}'; disabled=page + 1 == page_count; width='stretch'; args=({page_key: page + 1},) |
| webui/features/tasks/panel.py:180 | st.session_state.get | 'task_delete_candidate' |  |  |
| webui/features/tasks/panel.py:183 | st.container |  |  |  |
| webui/features/tasks/panel.py:184 | st.warning | tr('Task Delete Confirmation') |  |  |
| webui/features/tasks/panel.py:185 | st.write | _format_task_subject(candidate['subject'], max_length=80) |  |  |
| webui/features/tasks/panel.py:186 | st.columns | 2 |  |  |
| webui/features/tasks/panel.py:187 | cancel.button | tr('Cancel') |  | key='cancel_task_delete'; width='stretch'; args=('task_delete_candidate', None) |
| webui/features/tasks/panel.py:191 | confirm.button | tr('Delete Task') |  | key='confirm_task_delete'; type='primary'; width='stretch' |
| webui/features/tasks/panel.py:197 | st.session_state.pop | 'task_delete_candidate' |  |  |
| webui/features/tasks/panel.py:198 | st.session_state.pop | 'task_manager_history_snapshot' |  |  |
| webui/features/tasks/panel.py:199 | st.session_state.pop | 'task_manager_count_snapshot' |  |  |
| webui/features/tasks/panel.py:200 | st.toast | tr('Task Deleted') |  |  |
| webui/features/tasks/panel.py:201 | st.rerun |  |  |  |
| webui/features/tasks/panel.py:203 | st.error | tr('Task Delete Failed') |  |  |
| webui/features/tasks/panel.py:208 | st.button | tr('Open Storage Folder') |  | key='open_desktop_storage' |
| webui/features/tasks/panel.py:213 | st.info | tr('No Tasks Yet') |  |  |
| webui/features/tasks/panel.py:224 | st.tabs | [label for _, label in status_tabs] |  | key='task_manager_status_tabs'; on_change='rerun' |
| webui/features/tasks/panel.py:248 | st.session_state.get | 'task_manager_history_snapshot' |  |  |
| webui/features/tasks/panel.py:259 | st.session_state.get | 'task_manager_count_snapshot' |  |  |
| webui/features/tasks/panel.py:270 | st.fragment |  |  |  |
| webui/features/tasks/panel.py:272 | st.session_state.get | 'task_manager_popover_nonce' |  |  |
| webui/features/tasks/panel.py:273 | st.session_state.get | key |  |  |
| webui/features/tasks/panel.py:281 | st.container |  |  | key='task_manager_entry'; width='content' |
| webui/features/tasks/panel.py:282 | st.popover | label |  | key=key; width='content'; on_change='rerun' |
| webui/features/tasks/panel.py:289 | st.session_state.pop | 'task_manager_history_snapshot' |  |  |
| webui/features/tasks/panel.py:290 | st.session_state.pop | 'task_delete_candidate' |  |  |
| webui/features/tasks/restore_panel.py:14 | st.session_state.get | 'task_manager_popover_nonce' |  |  |
| webui/features/tasks/restore_panel.py:16 | st.session_state.pop | 'task_delete_candidate' |  |  |
| webui/features/tasks/restore_panel.py:17 | st.rerun |  |  |  |
| webui/features/tasks/restore_panel.py:21 | st.session_state.pop | 'task_restore_candidate_id' |  |  |
| webui/features/tasks/restore_panel.py:27 | st.error | tr('Task Restore Failed') |  |  |
| webui/features/tasks/restore_panel.py:28 | st.button | tr('Cancel') |  | key='cancel_invalid_task_restore' |
| webui/features/tasks/restore_panel.py:29 | st.session_state.pop | 'task_restore_candidate_id' |  |  |
| webui/features/tasks/restore_panel.py:30 | st.rerun |  |  |  |
| webui/features/tasks/restore_panel.py:33 | st.write | tr('Regenerate Task Confirmation') |  |  |
| webui/features/tasks/restore_panel.py:34 | st.caption | _format_task_subject(payload['subject'], max_length=80) |  |  |
| webui/features/tasks/restore_panel.py:35 | st.columns | 2 |  |  |
| webui/features/tasks/restore_panel.py:36 | cancel_col.button | tr('Cancel') |  | key='cancel_task_restore' |
| webui/features/tasks/restore_panel.py:41 | st.session_state.pop | 'task_restore_candidate_id' |  |  |
| webui/features/tasks/restore_panel.py:42 | st.rerun |  |  |  |
| webui/features/tasks/restore_panel.py:43 | load_col.button | tr('Load Task Configuration') |  | key='confirm_task_restore'; type='primary' |
| webui/features/tasks/restore_panel.py:50 | st.session_state.pop | 'task_restore_candidate_id' |  |  |
| webui/features/tasks/restore_panel.py:51 | st.rerun |  |  |  |
| webui/features/tasks/restore_state.py:21 | st.session_state.pop | 'task_restore_payload' |  |  |
| webui/features/tasks/restore_state.py:43 | st.error | tr('Restore Material Provider Unavailable' if unavailable == 'material' else 'Re… |  |  |
| webui/features/tasks/restore_state.py:112 | st.session_state.get | 'tts_voice_by_provider' |  |  |
| webui/features/tasks/restore_state.py:169 | st.session_state.pop | 'local_video_materials_uploader' |  |  |
| webui/features/tasks/restore_state.py:173 | st.session_state.pop | 'custom_audio_file_uploader' |  |  |
| webui/features/tasks/restore_state.py:175 | st.session_state.pop | 'custom_bgm_uploader' |  |  |
| webui/features/tasks/restore_state.py:176 | st.session_state.pop | 'custom_bgm_validation' |  |  |
| webui/features/tasks/restore_state.py:187 | st.session_state.pop | 'settings_preset_payload' |  |  |
| webui/settings/dialog.py:24 | st.container |  |  | key='settings_dialog_content' |
| webui/settings/dialog.py:28 | st.html | '<script>document.querySelector(".driver-popover-close-btn")?.click();</script>' |  |  |
| webui/settings/dialog.py:46 | st.session_state.pop | 'settings_dialog_target_tab' |  |  |
| webui/settings/dialog.py:52 | st.session_state.pop | 'settings_tts_target_provider' |  |  |
| webui/settings/dialog.py:59 | st.session_state.get | 'settings_active_tab' |  |  |
| webui/settings/dialog.py:64 | st.session_state.get | settings_tabs_key |  |  |
| webui/settings/dialog.py:68 | st.tabs | list(settings_tab_targets.values()) |  | key=settings_tabs_key; on_change=remember_settings_tab; args=(settings_tabs_key, settings_tab_targets) |
| webui/settings/llm.py:122 | st.session_state.get | widget_key |  |  |
| webui/settings/llm.py:154 | st.session_state.get | 'ui_language' |  |  |
| webui/settings/llm_panel.py:23 | st.cache_data |  |  |  |
| webui/settings/llm_panel.py:74 | st.session_state.get | 'settings_llm_browse' |  |  |
| webui/settings/llm_panel.py:155 | st.session_state.get | 'ui_language' |  |  |
| webui/settings/llm_panel.py:161 | llm_form_panel.text_input | tr('API Key') |  | value=llm_api_key; key=f'{llm_provider}_api_key_input'; type='password'; on_change=save_setting_from_widget; args=('app', llm_provider_spec.config_key('api_key'… |
| webui/settings/llm_panel.py:177 | llm_form_panel.text_input | tr('Base Url') |  | value=llm_base_url; key=f'{llm_provider}_base_url_{selected_service_endpoint.endpoint_id}_input' if selected_service_endpoint else f'{llm_provider}_base_url_cus… |
| webui/settings/llm_panel.py:226 | st.container |  |  | key='chatgpt_login_panel' |
| webui/settings/llm_panel.py:260 | llm_form_panel.selectbox | tr('Model Name') | groq_models | index=selected_index; key='groq_model_name_select'; on_change=save_setting_from_widget; args=('app', llm_provider_spec.config_key('model_name'), 'groq_model_nam… |
| webui/settings/llm_panel.py:278 | llm_form_panel.text_input | tr('Model Name') |  | value=llm_model_name; key='groq_model_name_input'; on_change=save_setting_from_widget; args=('app', llm_provider_spec.config_key('model_name'), 'groq_model_name… |
| webui/settings/llm_panel.py:301 | llm_form_panel.text_input | tr('Model Name') |  | value=llm_model_name; key=f'{llm_provider}_model_name_input'; on_change=save_setting_from_widget; args=('app', llm_provider_spec.config_key('model_name'), f'{ll… |
| webui/settings/llm_panel.py:345 | llm_form_panel.text_input | tr(field.label_key) |  | value=app_settings.get(field_config_key, '') or field.default_value; key=f'{llm_provider}_{field.config_suffix}_input'; type='password' if field.secret else 'de… |
| webui/settings/llm_panel.py:391 | actions.button | tr('Test LLM Connection') |  | key='test_llm_connection_button'; type='secondary'; width='content' |
| webui/settings/llm_panel.py:406 | st.session_state.pop | 'settings_claude_verification' |  |  |
| webui/settings/material.py:44 | st.session_state.get | widget_key |  |  |
| webui/settings/material.py:170 | st.text_input | material_credential_label('Aigei API Key', tr=tr) |  | value=aigei.api_key(app_settings); key='aigei_api_key_input'; type='password'; on_change=save_setting_from_widget; args=('app', 'aigei_api_key', 'aigei_api_key_… |
| webui/settings/material.py:186 | st.text_input | material_credential_label(labels[provider], tr=tr) |  | value=_get_material_api_keys(config_key); key=f'{config_key}_input'; type='password'; on_change=_save_settings_api_keys; args=(config_key, f'{config_key}_input'… |
| webui/settings/material.py:210 | st.text_input | tr('codex.image.timeout') |  | value=str(app_settings.get('codex_image_timeout') or '300'); key='codex_image_timeout_input'; placeholder='300'; on_change=save_setting_from_widget; args=('app'… |
| webui/settings/material.py:226 | st.container |  |  |  |
| webui/settings/material.py:229 | st.text_input | tr('Base Url') |  | value=str(app_settings.get('openai_image_base_url', '') or ''); key='openai_image_base_url_input'; placeholder='https://api.openai.com/v1'; on_change=save_setti… |
| webui/settings/material.py:247 | st.text_input | material_credential_label('OpenAI Image API Key', tr=tr) |  | value=openai_image_api_key; key='openai_image_api_keys_input'; help=tr('OpenAI Image API Key Help'); type='password'; on_change=_save_settings_api_keys; args=('… |
| webui/settings/material.py:258 | st.text_input | tr('Model Name') |  | value=str(app_settings.get('openai_image_model', '') or ''); key='openai_image_model_input'; placeholder='gpt-image-2'; on_change=save_setting_from_widget; args… |
| webui/settings/material.py:276 | st.expander | tr('OpenAI Image Advanced Settings') |  |  |
| webui/settings/material.py:277 | st.text_input | tr('OpenAI Image Size') |  | value=str(app_settings.get('openai_image_size', '') or ''); key='openai_image_size_input'; help=tr('OpenAI Image Size Help'); placeholder='1024x1536'; on_change… |
| webui/settings/material.py:293 | st.text_input | tr('OpenAI Image Prompt Template') |  | value=str(app_settings.get('openai_image_prompt_template', '') or ''); key='openai_image_prompt_template_input'; help=tr('OpenAI Image Prompt Template Help'); p… |
| webui/settings/material.py:316 | st.text_input | material_credential_label('WaveSpeed API Key', tr=tr) |  | value=wavespeed_api_key; key='wavespeed_api_keys_input'; type='password'; on_change=_save_settings_api_keys; args=('wavespeed_api_keys', 'wavespeed_api_keys_inp… |
| webui/settings/material_panel.py:30 | st.session_state.get | group_key |  |  |
| webui/settings/material_panel.py:31 | st.session_state.get | 'settings_material_group' |  |  |
| webui/settings/material_panel.py:36 | st.segmented_control | tr('Material API Tab') |  | key=group_key; width='content'; label_visibility='collapsed' |
| webui/settings/material_panel.py:50 | st.session_state.get | 'settings_material_providers' |  |  |
| webui/settings/material_video.py:37 | st.text_input | material_credential_label('Metaso MiniMax API Key', tr=tr) |  | value=str(app_settings.get('metaso_minimax_api_key', '') or '').strip(); key='metaso_minimax_api_key_input'; help=tr('Metaso MiniMax API Key Help'); type='passw… |
| webui/settings/material_video.py:59 | st.text_input | tr('Base Url') |  | value='' if configured_metaso_base_url == metaso_minimax.DEFAULT_BASE_URL else configured_metaso_base_url; key='metaso_minimax_base_url_input'; placeholder=meta… |
| webui/settings/material_video.py:101 | st.error | tr('Metaso MiniMax Invalid Resolution').format(value=configured_metaso_resolutio… |  |  |
| webui/settings/material_video.py:107 | st.selectbox | tr('Provider Field Resolution') | metaso_resolution_options | index=metaso_resolution_options.index(configured_metaso_resolution) if resolution_is_valid else None; key='metaso_minimax_resolution_input'; help=tr('Metaso Min… |
| webui/settings/material_video.py:129 | st.text_input | material_credential_label('OFox API Key', tr=tr) |  | value=str(app_settings.get('ofox_api_key', '') or ''); key='ofox_api_key_input'; type='password'; on_change=save_setting_from_widget; args=('app', 'ofox_api_key… |
| webui/settings/material_video.py:143 | st.text_input | tr('Model Name') |  | value=str(app_settings.get('ofox_text_to_video_model', ofox.DEFAULT_MODEL_ID) or ofox.DEFAULT_MODEL_ID); key='ofox_text_to_video_model_input'; on_change=save_se… |
| webui/settings/material_video.py:166 | st.text_input | tr('Base Url') |  | value='' if configured_ofox_base_url == ofox.DEFAULT_BASE_URL else configured_ofox_base_url; key='ofox_base_url_input'; placeholder=ofox.DEFAULT_BASE_URL; on_ch… |
| webui/settings/material_video.py:226 | st.caption | tr('Shengsuan Cloud API Key Reused') |  |  |
| webui/settings/material_video.py:231 | st.text_input | material_credential_label('Shengsuan Cloud API Key', tr=tr) |  | value=configured_loomloom_token; key='loomloom_api_token_input'; help=tr('Shengsuan Cloud API Key Help'); type='password'; placeholder=tr('Shengsuan Cloud API K… |
| webui/settings/material_video.py:231 | st.text_input(material_credential_label('Shengsuan Cloud API Key', tr=tr), value=configured_loomloom_token, type='password', key='loomloom_api_token_input', help=tr('Shengsuan Cloud API Key Help'), placeholder=tr('Shengsuan Cloud API Key Placeholder'), on_change=save_setting_from_widget, args=('app', 'loomloom_api_token', 'loomloom_api_token_input', lambda value: value.strip())).strip |  |  |  |
| webui/settings/material_video.py:262 | st.caption | tr('Reusing LLM API Key') |  |  |
| webui/settings/material_video.py:263 | st.text_input | material_credential_label('Volcano Engine Ark API Key', tr=tr) |  | value=seedance_api_key_value; key='volcengine_seedance_api_key_input'; help=tr('Volcano Engine Ark API Key Help'); type='password'; on_change=save_setting_from_… |
| webui/settings/material_video.py:287 | st.text_input | tr('Volcano Engine Seedance Model') |  | value='' if configured_seedance_model == volcengine_seedance.DEFAULT_MODEL_ID else configured_seedance_model; key='volcengine_seedance_model_input'; placeholder… |
| webui/settings/material_video.py:318 | st.text_input | tr('Base Url') |  | value='' if configured_seedance_base_url == volcengine_seedance.DEFAULT_BASE_URL else configured_seedance_base_url; key='volcengine_seedance_base_url_input'; pl… |
| webui/settings/material_video.py:341 | st.text_input | material_credential_label('Infistar Video API Key', tr=tr) |  | value=str(app_settings.get('infistar_video_api_key', '') or ''); key='infistar_video_api_key_input'; type='password'; on_change=save_setting_from_widget; args=(… |
| webui/settings/material_video.py:355 | st.text_input | tr('Base Url') |  | value=str(app_settings.get('infistar_video_base_url', '') or ''); key='infistar_video_base_url_input'; placeholder=infistar_video.DEFAULT_BASE_URL; on_change=sa… |
| webui/settings/material_video.py:372 | st.text_input | material_credential_label('MuAPI API Key', tr=tr) |  | value=str(app_settings.get('muapi_api_key', '') or ''); key='muapi_api_key_input'; help=tr('MuAPI API Key Help'); type='password'; on_change=save_setting_from_w… |
| webui/settings/material_video.py:391 | st.text_input | tr('Base Url') |  | value='' if configured_muapi_base_url == muapi.DEFAULT_BASE_URL else configured_muapi_base_url; key='muapi_base_url_input'; help=tr('MuAPI Base URL Help'); plac… |
| webui/settings/material_video.py:418 | st.text_input | tr('MuAPI Video Endpoint') |  | value='' if configured_muapi_endpoint == muapi.DEFAULT_ENDPOINT else configured_muapi_endpoint; key='muapi_video_endpoint_input'; help=tr('MuAPI Video Endpoint … |
| webui/settings/material_video.py:445 | st.text_input | tr('Provider Field Resolution') |  | value='' if configured_muapi_resolution == muapi.DEFAULT_RESOLUTION else configured_muapi_resolution; key='muapi_resolution_input'; help=tr('MuAPI Resolution He… |
| webui/settings/material_video.py:480 | st.session_state.get | base_key |  |  |
| webui/settings/material_video.py:480 | st.session_state.get(base_key, '').strip |  |  |  |
| webui/settings/material_video.py:490 | st.text_input | material_credential_label('Jalapeno Cloud Video API Key', tr=tr) |  | value=str(snapshot.get('jalapeno_video_api_key', '') or ''); key='jalapeno_video_api_key_input'; help=tr('Jalapeno Cloud Video Key Help'); type='password'; on_c… |
| webui/settings/material_video.py:490 | st.text_input(material_credential_label('Jalapeno Cloud Video API Key', tr=tr), value=str(snapshot.get('jalapeno_video_api_key', '') or ''), type='password', key='jalapeno_video_api_key_input', help=tr('Jalapeno Cloud Video Key Help'), on_change=save_setting_from_widget, args=('app', 'jalapeno_video_api_key', 'jalapeno_video_api_key_input', lambda value: value.strip())).strip |  |  |  |
| webui/settings/material_video.py:510 | st.caption | tr('Jalapeno Cloud Video Key Reused') |  |  |
| webui/settings/material_video.py:514 | st.selectbox | tr('Model Name') | models | index=models.index(configured_model); key='jalapeno_video_model_input'; on_change=_change_jalapeno_model |
| webui/settings/material_video.py:526 | st.session_state.get | base_key |  |  |
| webui/settings/material_video.py:526 | st.session_state.get(base_key, '').strip |  |  |  |
| webui/settings/material_video.py:528 | st.text_input | tr('Base Url') |  | key=base_key; help=tr('Jalapeno Cloud Video Base URL Help'); on_change=save_setting_from_widget; args=('app', 'jalapeno_video_base_url', base_key, lambda value:… |
| webui/settings/material_video.py:528 | st.text_input(tr('Base Url'), help=tr('Jalapeno Cloud Video Base URL Help'), key=base_key, on_change=save_setting_from_widget, args=('app', 'jalapeno_video_base_url', base_key, lambda value: value.strip())).strip |  |  |  |
| webui/settings/material_video.py:544 | st.warning | tr('Jalapeno Cloud Video Invalid Base URL') |  |  |
| webui/settings/material_video.py:568 | st.text_input | material_credential_label(label, tr=tr) |  | value=str(settings.get(config_key) or ''); key=widget_key; type='password'; on_change=save_setting_from_widget; args=('app', config_key, widget_key, str.strip) |
| webui/settings/material_video.py:579 | st.text_input | material_credential_label('Yir API Key', tr=tr) |  | value=str(settings.get(config_key) or ''); key=widget_key; type='password'; on_change=save_setting_from_widget; args=('app', config_key, widget_key, str.strip) |
| webui/settings/material_video.py:590 | st.text_input | material_credential_label('Pixel Router API Key', tr=tr) |  | value=str(settings.get(config_key) or ''); key=widget_key; type='password'; on_change=save_setting_from_widget; args=('app', config_key, widget_key, str.strip) |
| webui/settings/material_video.py:601 | st.text_input | material_credential_label('MartLLM API Key', tr=tr) |  | value=str(settings.get(config_key) or ''); key=widget_key; type='password'; on_change=save_setting_from_widget; args=('app', config_key, widget_key, str.strip) |
| webui/settings/material_video.py:612 | st.text_input | material_credential_label('ImagineArt API Key', tr=tr) |  | value=str(settings.get(config_key) or ''); key=widget_key; type='password'; on_change=save_setting_from_widget; args=('app', config_key, widget_key, str.strip) |
| webui/settings/material_video.py:624 | st.text_input | material_credential_label('Studio Router API Key', tr=tr) |  | value=str(settings.get(config_key) or ''); key=widget_key; type='password'; on_change=save_setting_from_widget; args=('app', config_key, widget_key, str.strip) |
| webui/settings/material_video.py:641 | st.text_input | material_credential_label(label, tr=tr) if suffix == 'api_key' else tr(label) |  | value=str(snapshot.get(config_key) or ''); key=widget_key; on_change=save_setting_from_widget; args=('app', config_key, widget_key, str.strip) |
| webui/settings/material_video.py:651 | st.text_input | material_credential_label('ClipCloud API Key', tr=tr) |  | value=str(app_settings.get('clipcloud_api_key', '') or ''); key='clipcloud_api_key_input'; help=tr('ClipCloud API Key Help'); type='password'; on_change=save_se… |
| webui/settings/material_video.py:671 | st.error | tr('Unsupported ClipCloud Style').format(style=configured) |  |  |
| webui/settings/material_video.py:692 | st.text_input | material_credential_label('useapi.net API Token', tr=tr, token=True) |  | key=widget_key; help=tr('useapi.net API Token Help'); type='password'; on_change=save_setting_from_widget; args=('app', 'useapi_api_token', widget_key, lambda v… |
| webui/settings/navigation.py:21 | st.session_state.pop | f'provider_manager_{scope}_search' |  |  |
| webui/settings/navigation.py:25 | st.session_state.pop | key |  |  |
| webui/settings/navigation.py:36 | st.session_state.get | 'settings_dialog_open' |  |  |
| webui/settings/navigation.py:52 | st.session_state.get | localized_widget_key('tts_server_select') |  |  |
| webui/settings/navigation.py:61 | st.session_state.get | widget_key |  |  |
| webui/settings/navigation.py:82 | st.session_state.get | 'settings_material_group' |  |  |
| webui/settings/navigation.py:87 | st.session_state.get | 'settings_material_providers' |  |  |
| webui/settings/navigation.py:116 | st.session_state.get | 'settings_claude_verification' |  |  |
| webui/settings/navigation.py:172 | st.session_state.pop | 'settings_provider_activation_error' |  |  |
| webui/settings/navigation.py:184 | st.session_state.get | 'settings_material_providers' |  |  |
| webui/settings/navigation.py:197 | st.session_state.get | filter_key |  |  |
| webui/settings/navigation.py:214 | st.session_state.get | f'provider_manager_{scope}_search' |  |  |
| webui/settings/navigation.py:227 | st.session_state.get | 'settings_material_providers' |  |  |
| webui/settings/provider_panel.py:13 | st.text_input | tr('Provider Search') |  | key=f'provider_manager_{scope}_search'; type='search'; placeholder=tr('Provider Search'); label_visibility='collapsed' |
| webui/settings/provider_panel.py:26 | st.segmented_control | tr('Provider Filter') |  | key=filter_key; width='content'; on_change=on_filter_change; args=(scope, filter_key, providers, labels, selected, on_select, llm_groups, explicit_groups); labe… |
| webui/settings/provider_panel.py:44 | st.container |  |  | key=f'provider_manager_{scope}_list' |
| webui/settings/provider_panel.py:48 | st.caption | tr('Provider No Results') |  |  |
| webui/settings/provider_panel.py:51 | st.container |  |  | key=f'provider_manager_{scope}_section_{section_key}' |
| webui/settings/provider_panel.py:55 | st.caption | tr(section) |  |  |
| webui/settings/provider_panel.py:67 | st.button | labels[provider] |  | key=f'provider_manager_{scope}_item_{provider}'; help=status; type='secondary' if provider == selected else 'tertiary'; width='stretch'; args=(provider,) |
| webui/settings/provider_panel.py:84 | st.container |  |  | key=f'provider_manager_layout_{scope}' |
| webui/settings/provider_panel.py:85 | st.columns | [0.85, 1.15, 1.2] |  |  |
| webui/settings/provider_panel.py:104 | st.markdown | f'**{label}**' |  | width='content' |
| webui/settings/provider_panel.py:106 | st.caption | ' · '.join(status) |  | width='content' |
| webui/settings/provider_panel.py:110 | st.container |  |  | key='provider_manager_guide_title' |
| webui/settings/provider_panel.py:111 | st.markdown | f"**{tr('Provider Setup Guide')}**" |  |  |
| webui/settings/provider_panel.py:114 | st.markdown | message |  |  |
| webui/settings/provider_panel.py:118 | panel.button | tr('Provider Make Active') |  | key=f'provider_manager_activate_{section}_{provider}'; type='primary'; width='content'; args=(section, provider) |
| webui/settings/provider_panel.py:126 | st.session_state.pop | 'settings_provider_activation_error' |  |  |
| webui/settings/publish.py:16 | st.caption | tr('Automatically publish generated videos to social media using upload-post.com… |  |  |
| webui/settings/publish.py:23 | st.container |  |  | key='upload_post_settings' |
| webui/settings/publish.py:24 | st.columns | [2, 1] |  |  |
| webui/settings/publish.py:26 | st.container |  |  | key='upload_post_guide_desktop' |
| webui/settings/publish.py:27 | st.markdown | f'**{title}**' |  |  |
| webui/settings/publish.py:28 | st.markdown | guide |  |  |
| webui/settings/publish.py:30 | st.container |  |  | key='upload_post_guide_mobile' |
| webui/settings/publish.py:31 | st.expander | title |  |  |
| webui/settings/publish.py:32 | st.markdown | guide |  |  |
| webui/settings/publish.py:40 | st.checkbox | tr('Enable Upload-Post Integration') |  | value=is_enabled; key='upload_post_enabled_checkbox'; on_change=save_setting_from_widget; args=('app', 'upload_post_enabled', 'upload_post_enabled_checkbox', la… |
| webui/settings/publish.py:57 | st.text_input | tr('Upload-Post API Key') |  | value=app_settings.get('upload_post_api_key', ''); key='upload_post_api_key_input'; help=tr('Upload-Post API Key Help').format(api_keys_url=UPLOAD_POST_API_KEYS… |
| webui/settings/publish.py:78 | st.text_input | tr('Upload-Post Profile Username') |  | value=app_settings.get('upload_post_username', ''); key='upload_post_username_input'; on_change=save_setting_from_widget; args=('app', 'upload_post_username', '… |
| webui/settings/publish.py:95 | st.caption | tr('Upload-Post Profile Username Help').format(manage_users_url=UPLOAD_POST_MANA… |  |  |
| webui/settings/publish.py:99 | st.multiselect | tr('Platforms') | ['tiktok', 'instagram', 'youtube'] | key='upload_post_platforms_multiselect'; on_change=save_setting_from_widget; args=('app', 'upload_post_platforms', 'upload_post_platforms_multiselect', lambda v… |
| webui/settings/publish.py:128 | st.selectbox | tr('YouTube Privacy Status') | yt_status_options | index=yt_status_options.index(yt_saved); key='upload_post_youtube_privacy_status_selectbox'; on_change=save_setting_from_widget; args=('app', 'upload_post_youtu… |
| webui/settings/publish.py:159 | st.selectbox | tr('YouTube Audience') | [False, True] | index=int(saved_audience) if isinstance(saved_audience, bool) else None; key='upload_post_youtube_made_for_kids_selectbox'; help=tr('YouTube Audience Help'); on… |
| webui/settings/publish.py:182 | st.checkbox | tr('Enable Auto-Publish') |  | value=is_auto; key='upload_post_auto_upload_checkbox'; on_change=save_setting_from_widget; args=('app', 'upload_post_auto_upload', 'upload_post_auto_upload_chec… |
| webui/settings/system.py:31 | st.cache_data |  |  |  |
| webui/settings/system.py:73 | st.session_state.pop | 'video_cache_cleanup_message' |  |  |
| webui/settings/system.py:77 | st.success | message |  |  |
| webui/settings/system.py:79 | st.warning | message |  |  |
| webui/settings/system.py:81 | st.caption | tr('Video Cache Directory') |  |  |
| webui/settings/system.py:82 | st.code | cache_manager.video_cache_dir() |  |  |
| webui/settings/system.py:85 | st.columns | 3 |  |  |
| webui/settings/system.py:97 | st.caption | tr('Video Cache Management Help') |  |  |
| webui/settings/system.py:105 | st.selectbox | tr('Cache Cleanup Range') | cleanup_options | key='video_cache_cleanup_range' |
| webui/settings/system.py:112 | st.info | tr('Cache Cleanup Preview').format(count=cleanup_preview.file_count, size=format… |  |  |
| webui/settings/system.py:119 | st.session_state.get | 'video_cache_cleanup_confirm_nonce' |  |  |
| webui/settings/system.py:120 | st.checkbox | tr('Confirm Cache Cleanup') |  | key=f'video_cache_cleanup_confirm_{confirm_nonce}' |
| webui/settings/system.py:124 | st.columns | 3 |  |  |
| webui/settings/system.py:125 | refresh_col.button | tr('Refresh Cache Stats') |  | key='refresh_video_cache_stats' |
| webui/settings/system.py:132 | st.rerun |  |  |  |
| webui/settings/system.py:134 | open_col.button | tr('Open Cache Directory') |  | key='open_video_cache_directory' |
| webui/settings/system.py:143 | cleanup_col.button | tr('Clean Cache Now') |  | key='clean_video_cache_now'; disabled=cleanup_disabled; type='primary' |
| webui/settings/system.py:170 | st.rerun |  |  |  |
| webui/settings/system.py:175 | st.expander | tr('Diagnostic Logging') |  |  |
| webui/settings/system.py:176 | st.caption | tr('Diagnostic Logging Help') |  |  |
| webui/settings/system.py:177 | st.form | 'diagnostic_logging_form' |  |  |
| webui/settings/system.py:178 | st.selectbox | tr('Log Level') |  | index=LOG_LEVELS.index(level); key='diagnostic_log_level' |
| webui/settings/system.py:184 | st.checkbox | tr('Trace API Requests') |  | value=log_requests; key='diagnostic_log_requests'; help=tr('Trace API Requests Help') |
| webui/settings/system.py:190 | st.form_submit_button | tr('Apply Logging Settings') |  |  |
| webui/settings/system.py:195 | st.success | tr('Logging Settings Applied') |  |  |
| webui/settings/system.py:202 | st.error | tr('Storage Folder Open Failed') |  |  |
| webui/settings/system.py:220 | st.container |  |  |  |
| webui/settings/system.py:221 | st.text_input | tr('Storage Folder') |  | value=saved; key='desktop_storage_folder'; disabled=busy |
| webui/settings/system.py:225 | st.button | tr('Choose Storage Folder') |  | key='choose_desktop_storage'; disabled=busy; args=(current,) |
| webui/settings/system.py:229 | st.button | tr('Open Storage Folder Short') |  | key='open_desktop_storage_settings' |
| webui/settings/system.py:231 | st.button | tr('Save Storage Folder') |  | key='save_desktop_storage'; disabled=busy |
| webui/settings/system.py:239 | st.rerun |  |  |  |
| webui/settings/system.py:241 | st.error | tr('Storage Folder Invalid') |  |  |
| webui/settings/system.py:242 | st.session_state.pop | 'desktop_storage_picker_failed' |  |  |
| webui/settings/system.py:243 | st.error | tr('Storage Folder Open Failed') |  |  |
| webui/settings/system.py:245 | st.caption | tr('Storage Folder Busy') |  |  |
| webui/settings/system.py:247 | st.caption | tr('Storage Folder Restart') |  |  |
| webui/settings/system.py:255 | st.divider |  |  |  |
| webui/settings/system.py:256 | st.checkbox | tr('Hide Log') |  | value=ui_settings.get('hide_log', False); key='hide_log_checkbox'; on_change=save_setting_from_widget; args=('ui', 'hide_log', 'hide_log_checkbox', lambda value… |
| webui/settings/transfer.py:275 | st.session_state.pop | widget_key |  |  |
| webui/settings/transfer.py:278 | st.session_state.keys |  |  |  |
| webui/settings/transfer.py:286 | st.expander | tr('Settings Preset') |  |  |
| webui/settings/transfer.py:287 | st.caption | tr('Settings Preset Help') |  |  |
| webui/settings/transfer.py:291 | st.download_button | tr('Export Settings') |  | key='export_settings_preset_button' |
| webui/settings/transfer.py:302 | st.file_uploader | tr('Import Settings') |  | key='settings_preset_uploader'; type=['json'] |
| webui/settings/transfer.py:311 | st.session_state.get | 'settings_preset_file_id' |  |  |
| webui/settings/transfer.py:319 | st.error | tr('Settings Preset Import Failed') |  |  |
| webui/settings/transfer.py:323 | st.rerun |  |  |  |
| webui/settings/transfer.py:329 | st.session_state.pop | 'key_backup_message' |  |  |
| webui/settings/transfer.py:333 | st.success | message |  |  |
| webui/settings/transfer.py:335 | st.error | message |  |  |
| webui/settings/transfer.py:337 | st.caption | tr('Key Backup Help') |  |  |
| webui/settings/transfer.py:338 | st.warning | tr('Key Backup Warning') |  |  |
| webui/settings/transfer.py:344 | st.caption | tr('Key Backup Summary').format(count=backup_key_count) |  |  |
| webui/settings/transfer.py:345 | st.download_button | tr('Export Keys') |  | key='export_key_backup_button'; disabled=backup_key_count == 0 |
| webui/settings/transfer.py:358 | st.file_uploader | tr('Import Keys') |  | key='key_backup_uploader'; type=['json'] |
| webui/settings/transfer.py:365 | st.session_state.get | 'key_backup_file_id' |  |  |
| webui/settings/transfer.py:389 | st.rerun |  |  |  |
| webui/settings/tts.py:50 | st.session_state.get | 'ui_language' |  |  |
| webui/settings/tts.py:75 | st.session_state.get | widget_key |  |  |
| webui/settings/tts.py:76 | st.session_state.get | 'minimax_tts_displayed_key_signature' |  |  |
| webui/settings/tts.py:107 | st.text_input | tr('MiniMax TTS API Key') |  | key='minimax_tts_api_key_input'; type='password'; on_change=_sync_minimax_tts_api_key_input |
| webui/settings/tts.py:144 | st.session_state.get | widget_key |  |  |
| webui/settings/tts.py:161 | st.session_state.keys |  |  |  |
| webui/settings/tts.py:175 | st.session_state.get | widget_key |  |  |
| webui/settings/tts.py:204 | st.text_input | tr(label_key) |  | key='elevenlabs_api_key_input'; type='password'; on_change=_sync_elevenlabs_api_key_input |
| webui/settings/tts.py:204 | st.text_input(tr(label_key), type='password', key='elevenlabs_api_key_input', on_change=_sync_elevenlabs_api_key_input).strip |  |  |  |
| webui/settings/tts.py:214 | st.session_state.pop | f'{provider_id}_api_key_input' |  |  |
| webui/settings/tts.py:221 | st.text_input | label |  | key=key; type='password'; on_change=_save_shared_tts_key; args=(provider_id, key) |
| webui/settings/tts.py:240 | st.text_input | tr(label) |  | key=key; type='password' if password else 'default'; placeholder=placeholder; on_change=save_setting_from_widget; args=(section, field, key, transform) |
| webui/settings/tts.py:295 | st.caption | tr('TTS No Key Required') |  |  |
| webui/settings/tts.py:316 | st.text_input | tr('VoxCPM API Key') |  | key='voxcpm_api_key_input'; type='password'; on_change=_save_voxcpm_api_key_input |
| webui/settings/tts.py:342 | st.session_state.get | 'settings_tts_browse' |  |  |

## Historical provider notes (05-J2)

The following implementation notes predate the current checks in section 1.

Code: `app/studio/classic/charges.py` (registry), `admission.py` (check), `generation.py`, `app/controllers/studio/classic.py` (`/check`, `/generate`).

Rules the new page follows:
- A **tick (consent)** is required only where the old page required one: a `confirm_*` field (StrictBool) or the named useapi consents `useapi_voice` / `useapi_music`. The tick is the consent itself: the browser returns `{id, signature}`, and `/generate` sets the confirm field on the copy it submits.
- Every other paid part (the writing LLM, paid voices and music that the old page used without a tick) is a **notice** on `/check`: provider, one sentence, estimate or null. Notices never block.
- Signatures are salted HMACs over the charge value and only the inputs that change the price. Raw signatures and keys stay on the server and go to the queue as worker kwargs.
- `/generate` answers 402 `consent_required` when a required consent is missing, 402 `consent_stale` when its signature no longer matches, 409 when the check has problems. A repeated request for the same signature joins the running task (never bought twice).

| Provider (people words) | Part | Old page shows | Passed to queue (`submission.py`) | Worker verifies (`webui_task._run_generation`) | Our `/check` verifies |
|---|---|---|---|---|---|
| Aigei | video | billing notice + tick `confirm_aigei_charge` | `aigei_charge_signature` (`key_fingerprint`) | key fingerprint again | tick + signature over key fingerprint |
| Infistar | video | notice + tick (none in REST) | `infistar_charge_signature` | `infistar_video.charge_signature()` | signature over its settings |
| Modelflare, Yir, Pixel Router, MartLLM, ImagineArt, BeatAPI, Studio Router | video | notice + tick `confirm_<p>_charge` | `<p>_charge_signature` | `<p>.video_settings().charge_signature()` | tick + signature |
| WaveSpeed, Volcengine Ark, OfoxAI, Metaso, MuAPI | video | notice (no tick) | `material_charge_signature` | `material_billing.charge_signature(source)` | signature; a tick is not required |
| useapi.net video | video | credit notice | `material_charge_signature` | `material_billing` | signature |
| Loopling, ClipCloud images | video/image | tick `confirm_loopling_charge` / `confirm_clipcloud_charge` | `material_charge_signature` | `material_billing` | tick + signature |
| useapi.net image | image | credit notice (only if confirmation needed) | `material_charge_signature` | `material_billing` | signature |
| HiAPI, HotAPI | video | tick `confirm_hiapi_charge` / `confirm_hotapi_charge` | settings object (`hiapi_video_settings` / `hotapi_video_settings`) | **not compared** (unchanged `webui_task`; our signature at `/generate` is the protection) | tick + signature |
| Jalapeno Cloud, OpenAI Codex Images, OpenAI-compatible Image API | video/image | notice | settings / codex context | **not compared** (unchanged `webui_task`) | signature over settings |
| Shengsuan Cloud (LoomLoom) | video | per-quote flow, not run on this page | none | none | blocked: "not available on this page yet" |
| Voices: useapi.net (`useapi-vids`, `useapi-minimax`, `useapi-mureka`) | voice | credit tick `useapi_voice` | `useapi_audio_charge_signature` | useapi audio signature | named consent + signature |
| Voices: azure-tts-v2, siliconflow, gemini-tts, mimo-tts, minimax-tts, elevenlabs, fish_audio, aniwaffle | voice | notice | none (keys only) | none (key present) | notice, signature over key values |
| Music: useapi.net | music | credit tick `useapi_music` | `useapi_audio_charge_signature` | useapi audio signature | named consent + signature |
| Music: ElevenLabs, Sonilo | music | notice | none | none | notice |
| Script (writing LLM, any non-local provider) | script | notice | none | none | notice, signature over LLM settings |

### Paid providers: 05-J2 second round (state after the four steps)

**Voices and music (named consents and notices).** `useapi_voice` (useapi-vids, useapi-minimax, useapi-mureka) and `useapi_music` are ticks: the signature covers the useapi.net token and the music model, and changing either asks again. ElevenLabs and Sonilo music, and the other paid voices, are notices: `/check` shows them and they never block. Tests: `test/studio/test_classic_charges.py` (`test_useapi_voice_consent_contract`, `test_useapi_music_consent_contract`, `test_notice_music_is_not_blocking`).

**Retry after a purchase (money rule).** The engine keeps no per-task record of what was bought, and none of the paid on-demand generators skips clips it already bought for a new run. So no run can resume safely. Rule: each consent signature is spent when its run is submitted to the queue. A later request with the same signature and no active task answers 402 `consent_required` ("Lần chạy trước đã mua dịch vụ này"): the person confirms the charge again. A double click or a lost answer while the task is still active joins that task (`rejoined: true`), never a second purchase. A run the queue refused before submission spends nothing and may be retried with the same consent. The spent set lives in memory: a restart makes every old signature invalid (the salt is per process), so a restart also asks again. Known gap, UNVERIFIED on the real engine: notice-only paid parts (no tick) are re-bought on a retry, as the old page did; a retry of those needs its own review.

**Live quote (ClipCloud only).** `POST /studio/classic/quote` makes one free call to the ClipCloud price list when the person presses "Xem giá". It returns price (USD per image), whether a paid balance exists, the free images left, a quote id and an expiry of 300 seconds (as the old page's five-minute cache). `/check?quote_id=` and `/generate` with `quote_id` sign the quote's facts (price, balance, free images, style) into the consent: a changed price or fewer free images asks again, and an expired quote answers "Xem giá lại" (check) and 409 (generate). `/check` itself never calls a provider. LoomLoom: no quote endpoint on this page, because its quote needs a LoomLoom batch that this page does not build; `/quote` answers 422 `quote_not_available`. Tests: `test_quote_is_free_and_only_for_quoted_sources`, `test_clipcloud_needs_a_live_quote_and_signs_its_price`, `test_changed_price_asks_again`, `test_fewer_free_images_asks_again`, `test_expired_quote_is_refused`. All fakes; the real ClipCloud call is UNVERIFIED.

**Registry test.** Every paid material source in the registry gets one generated case (`test_paid_material_consent_contract`), except ClipCloud, which has the quote tests. A new paid source without an entry fails `test_every_registry_provider_has_a_decision`.

Status: the table was written from reading the code. The rows marked 'not compared' and the exact old-page tick per provider are UNVERIFIED against the old page on screen.

Free and not in the table: Pexels, Pixabay, Coverr, local files; voices Azure TTS v1, VoxCPM, Chatterbox, Kokoro, useapi Kling (free); local LLMs (Ollama, Rapid MLX, Dory2 Metal).

Estimates: every `/check` estimate is `null` with "chưa biết giá". The old page shows numbers only after its own live quote (ClipCloud `quote_price`, LoomLoom quotes). `/check` never calls a provider, so no quote is shown here: unverified, not invented.

Test coverage: `test/studio/test_classic_charges.py` (registry completeness, aigei accepted / refused without tick / refused after changed key / refused after changed input, double click buys once), `test/studio/test_classic_admission.py`, `test_classic_generate_uploads.py`, `test_classic_sweep.py`.

## 05-T (classic engine, last gaps): status and proof

| ID | Feature | Status | Proof |
|---|---|---|---|
| T-1 | Paid consent: bare `confirm_*` refused on the studio route (P-1); old REST bare ids unchanged for useapi named consents | done | test_security_paid.py: field consent refused, legacy named consent 200 (11 pass) |
| T-2 | Spent-consent record survives a restart (P-2): salt and digests in `studio/classic-consents.json` (atomic, no key, no raw value) | done | test_security_paid.py restart + file content test; test_classic_charges.py (fixture moved to a temp record) |
| T-3 | Clip lengths 16–30 s where a source offers them (`ClassicVideoRequest`, le=30); REST `TaskVideoRequest` stays at 15; admission refuses a length the source does not offer | done (union over the source's models; the chosen model is not sent to admission) | test_classic_clip_lengths.py (4 pass); test_classic_options.py (17 pass, no gap left) |
| T-4 | Unknown voice id refused in `/classic/check` and before a narration job (`admission.voice_known`: only when the provider's list has been read, i.e. Edge today; other providers: not refused on a guess) | done for Edge; other providers UNVERIFIED (list not read here) | test_classic_voice_known.py (5 pass) |
| T-5 | Walk-over KNOWN_GAPS: endpoint-covered entries moved to reasoned exclusions (final script prompt, default system prompt, auto-generate script and terms) | done | test_classic_walkover.py (4 pass) |
| T-6 | Voice mode (TTS / own file / none): ClassicVideoRequest.voice_mode, catalogue field in the audio group; check and run follow it | done | test_classic_voice_mode.py (5 pass); test_classic_walkover.py |
| T-7 | useapi music model: catalogue field `useapi_music_model` with `writes` app.useapi_music_model (options from useapi_music.MODELS, shown for bgm useapi); the screen saves it with PATCH /studio/settings before the start | catalogue done; screen save UNVERIFIED (05-U) | test_classic_catalogue.py::test_config_backed_controls_say_where_they_are_saved |
| T-8 | VoxCPM: reference and prompt audio as upload ids (purpose voice_reference; wav/mp3/m4a/aac/ogg/flac; 20 MB), high-fidelity and separate-prompt switches, prompt text; normalised by the engine, copied into the run folder (tracked, removed on failure); transcript = POST /classic/voxcpm/transcript on this machine. Audio leaves only in the run or preview, to the VoxCPM address set by the person | done with fakes; real VoxCPM and real whisper UNVERIFIED | test_classic_voxcpm.py (6 pass) |
| T-9 | Aigei Chinese keyword regeneration (C-051): POST /classic/keywords with keyword_language zh; the Aigei button on the screen is 05-U | endpoint done | test_classic_keywords.py (5 pass) |
| T-10 | Script generation backend select (local / LoomLoom), C-003 | See C-003 | KNOWN_GAPS script_generation_backend_select |
| T-11 | LoomLoom source (models, scene count, quote, candidates, consent), C-013, C-014, C-045 | See C-013, C-014 and C-045 | OTHER_PAGE_PREFIXES loomloom_ in test_classic_walkover.py |
| T-13 | Config-backed controls with `writes`: app.useapi_kling_tts_emotion (C-108), app.codex_image_model_name and app.codex_image_timeout (C-046), app.useapi_music_model (T-7). Jalapeno model and resolution (C-032) | See C-032, C-046, C-108 and C-110 | test_classic_catalogue.py |
