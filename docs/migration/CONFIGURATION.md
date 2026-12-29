# Configuration and data: where settings live and what a save touches

Status: the settings API covers the catalogue (LLM, material keys, TTS keys, publish, privacy, performance, advanced), backup export/import with preview, provider readiness, the LLM connection test (billed, confirmed, job with cancel and timeout), model lists, account logins (ChatGPT, Kimi Code), cache sizes and clearing, and a read-only studio status. Verified by `test/studio/test_settings_*.py` (incl. `test_settings_preservation.py`: the ten rules) and `test/studio/test_config_preservation.py`; frontend by `frontend/src/features/settings/__tests__` (vitest) and `frontend/tests/e2e/settings.spec.ts`. Not done: Codex login screen (no LLM provider entry for it), model lists for TTS and video providers (no fixed list in the old UI; free input only), log level (a top-level key, not editable here), desktop storage change, publishing action, provider connection tests other than the LLM one. See `parity/classic.md` section 1.9.

## Ten rules and the test that proves each one
Tests: `test/studio/test_settings_preservation.py` (fake config with comments, unknown keys, unknown section, absolute and Windows paths, Vietnamese text; real save path; HTTP API).

| Rule | Test |
| --- | --- |
| 1. Starting the app changes no file | `test_rule_start_changes_nothing` |
| 2. Nothing is reset; a save touches only the named fields | `test_rule_never_resets_other_values` (also: no reset route exists) |
| 3. Never overwrite the whole file for one field | `test_rule_never_overwrites_whole_file_for_one_field` |
| 4. Never delete unknown keys | `test_rule_never_deletes_unknown_keys` |
| 5. Never move models, projects or media (save and cache clear) | `test_rule_never_moves_models_or_data` |
| 6. Never change absolute paths | `test_rule_never_changes_absolute_paths` |
| 7. No destructive migration (no other file removed or renamed) | `test_rule_no_destructive_migration` |
| 8. No copies (no backup file, no temp file left) | `test_rule_no_copies_left_behind` |
| 9. No secret in any answer the screen reads | `test_rule_no_secret_in_frontend_answers` |
| 10. A key not edited keeps its value | `test_rule_key_not_edited_keeps_its_value` |

Comments in `config.toml` are kept on a save when `MPT_STUDIO=1` (the Studio server sets it): only the changed value is replaced in place (`app/config/toml_patch.py`). Without it the old full rewrite runs and comments are lost. `test_studio_save_changes_only_the_named_line_byte_for_byte` checks this.

## New actions and what protects them
- Connection test (`app/studio/settings/connection.py`): refused without `confirm_paid`; one running test per provider (double click returns the same job); cancel drops a late answer; the screen stops waiting after 45 s (`timeout`). It does not hold the config lock during the call; it works on a snapshot. Tests: `test_settings_actions.py` (`test_llm_test_*`).
- Model lists (`models.py`): only OpenAI-compatible providers with a stored key call `GET {base}/models`; the key goes only to that address; no key in any answer. TTS and video return an honest "no fixed list" reason.
- Logins (`oauth.py`): start, poll, cancel, disconnect for ChatGPT and Kimi Code; tokens never leave the engines. Tests use fakes only; no real login was opened.
- Caches (`caches.py`): two caches only: `cache_videos` (files `vid-<32 hex>.mp4`, via `cache_manager`) and `cache_material_search` (files `<64 hex>.json`). Clearing needs `confirm: true`; ranges 7, 30, 90 days or all. Tests: `test_cache_*`, and rule 5.
- Studio status (`studio_status.py`): read only; GPU, Ollama, FFmpeg, Blender, writer and voice model state; Vietnamese studio folders shown relative to the project or as "custom folder"; ComfyUI reported as not configured.
- Publish fields (`app.upload_post_*`): auto upload is a separate switch that only works with publishing enabled.

## UNVERIFIED
- Real provider connection tests and real logins (not run on purpose: billed calls and external logins).
- Model list against a real OpenAI-compatible endpoint.
- Windows paths and file mode (see above).
- Caches with real files of the production size.


## Where each kind of setting lives
- Settings: `config.toml` at the runtime root (`config_file` in `app/config/config.py`). Example: `config.example.toml`.
- Providers and their keys: `[app]`, `[azure]`, `[siliconflow]`, and the other provider sections. Editing in the Studio is limited to the fields in `app/studio/settings/catalogue.py`.
- Codex and ChatGPT logins: `storage/auth` (not in `config.toml`, not shown by the settings API).
- Studio data (videos, models, voice profiles, media): not in `config.toml`. Never touched by a settings save.

## How saving works
- `GET /api/v1/studio/settings` returns values. Secrets come back only as `{set, masked}`. Keys outside the catalogue are reported by name in `advanced`.
- `PATCH /api/v1/studio/settings` takes `{revision, changes, clear}`. Only the changed fields are sent. An omitted secret keeps its value. `clear` is the only way to empty a secret.
- `revision` is a hash of the file bytes. A save with a stale revision answers `409 revision_conflict` and writes nothing.
- If a video holds the runtime config lock, the save answers `status: "pending"` and writes nothing. The old Streamlit UI queued the edit in memory and applied it when the lock was released; the new API does not queue. The screen must keep the edit and ask again. (Deviation, to be decided.)
- Saving uses the existing machinery of `app/config/config.py`: `update_config_values_nonblocking` (applies now, or queues in `_pending_config_updates` while a video holds the lock), then `try_save_config()` (`save_config`: temp file, fsync, `os.replace`).
- While a video runs, the response is `status: "pending"` with the paths; the same queue the Streamlit UI uses is shown as pending by `GET` (`pending` list).
- Before saving, the file is merged field by field: keys the request does not touch take the value another program wrote (`merged` in the response). `save_config` writes the whole in-memory configuration, so without this merge an external edit would be overwritten.
- File mode: `save_config` creates the temp file with mkstemp, so a saved file is 0600 (today's behaviour, kept). The test only requires that a save never adds permission bits.

## What a save does to the file (measured, not assumed)
- Every key and value that the save did not change is kept, including unknown keys, arrays, Windows paths and Vietnamese text.
- Comments ARE kept on a Studio save (`MPT_STUDIO=1`): `save_config` patches only the changed lines (`toml_patch.patch`); comment lines, order, unknown keys, inline comments and line ends stay. If the patch cannot be done safely it falls back to the old `toml.dumps` rewrite (`_ConfigTomlEncoder`), which loses comments. The Streamlit page keeps the old rewrite.
- Starting the server never writes the file. Reading never writes the file.
- Repeated BOMs are stripped on read (as `_load_toml_config` does). The saved file has no BOM.

## Guarantees and the test that proves each one
| Guarantee | Test |
| --- | --- |
| Secrets never returned, masked form only | `test_read_view_masks_secret_and_lists_unknown_by_name`, `test_catalogue_and_values_without_secret` |
| Unknown keys preserved and reported by name only | `test_read_view_masks_secret_and_lists_unknown_by_name` |
| Patch one field keeps every other value | `test_patch_one_field_keeps_every_other_value` |
| Omitted secret kept; explicit clear empties it | `test_omitted_secret_is_kept_and_explicit_clear_empties_it` |
| Stale revision refused, file untouched | `test_stale_revision_is_refused_and_file_untouched` |
| Unknown path, bad type, out-of-range refused | `test_unknown_path_and_bad_values_are_refused` |
| File mode never looser after a save (POSIX) | `test_file_mode_never_gets_looser_on_save` |
| Crash during write leaves old file, no temp left | `test_crash_during_write_leaves_old_file` |
| Read never rewrites the file | `test_read_never_writes_the_file` |
| Busy lock queues the edit, writes nothing until released | `test_busy_lock_queues_edit_and_writes_nothing` |
| External edit to an untouched key is kept and reported | `test_external_edit_to_untouched_field_is_kept_and_reported` |
| Memory and file hold the same value after save | `test_memory_and_file_hold_the_same_value` |
| Secret list replaced only when sent | `test_secret_list_is_replaced_only_when_sent` |
| Catalogue keys exist in `config.example.toml` | `test_catalogue_matches_config_example_keys` |
| Export without secrets by default | `test_export_leaves_secrets_out_by_default` |
| Import: unknown keys named, never written | `test_parse_ignores_unknown_keys_by_name_and_never_writes_them` |
| Import: only chosen fields applied; untouched keys kept | `test_apply_writes_only_chosen_fields` |
| Import: empty secret never wipes a key | `test_apply_never_wipes_a_key_with_an_empty_value` |
| Preview never shows a secret in full | `test_preview_shows_secrets_masked_and_marks_changes` |
| Start of the app changes nothing (hash before/after) | `test_rule_start_changes_nothing` |
| Untouched keys, absolute and Windows paths survive a save | `test_rule_untouched_keys_and_absolute_paths_survive_a_save` |
| Key not edited keeps its value | `test_rule_key_not_edited_keeps_its_value` |
| Invalid value refused, nothing written | `test_rule_invalid_value_is_refused_and_nothing_is_written` |
| Two windows do not overwrite each other | `test_rule_two_windows_do_not_overwrite_each_other` |
| Change by the old UI in between is kept | `test_rule_change_by_old_ui_in_between_is_kept` |
| Crash between write and rename keeps the old file | `test_rule_crash_between_write_and_rename_keeps_old_file` |

Not yet proven: Windows paths on a real Windows machine (Codex), file mode on Windows (skipped).

## Not proven here (UNVERIFIED)
- Real Windows machine (Codex runs the Windows checks): paths, file locking while a video runs, mode.
- Two real browser tabs against the live server (the test simulates two views with two saves).

## What the migration never touches
- Models, media, voice profiles, library folders, and absolute paths. The settings API never reads or writes them.
- Keys outside the catalogue, which are preserved byte-for-byte in value (but not in comments; see above).
- The Streamlit UI and `webui/settings/**` are unchanged in this phase.

## Added in the last part (agent 08-C)
- Publishing (`app.upload_post_*`): platforms are a multi-choice (`tiktok`, `instagram`, `youtube`, kept in order); YouTube privacy and "made for kids" show only when YouTube is chosen. The old UI's manual publish action on a finished video does not exist, so none is built here; publishing stays automatic after a video (old `app/services/task.py`).
- Log level: top-level `log_level` (`DEBUG`, `INFO`, `WARNING`, `ERROR`), applied after a restart. Old UI writes `diagnostics.log_level`, which takes priority when present (`app/config/__init__.py`); the Studio does not change that key.
- Interface language: `ui.language` (`vi`, `en`). Choosing a language in Settings also writes it; the old UI reads it at the start of each session. Other old locales are chosen in the old UI only.
- Key lists: a saved key is shown masked with its position; one key can be removed (`PATCH` with `remove: {path: [positions]}`, read and written under the same lock, refused when the position is stale); the whole list can be replaced. Adding one key to a saved list is not offered: paste the full list.
- Key file export (`GET /backup?format=keys&confirm=true`): the old `moneyprinterturbo.key-backup` v1 format, credentials only (same suffix rule as `webui/settings/transfer.py`). Refused without `confirm=true`.
- Studio settings file (`GET /backup?format=settings`, default): no secrets; its own schema, not readable by the old page.
- Old settings preset (`moneyprinterturbo.settings-preset` v1): `POST /backup/creation-params/preview` validates it with `VideoParams` and returns the generation settings. Nothing is written to configuration.

Tests for these: `test/studio/test_settings_publish.py`, `test/studio/test_settings_old_roundtrip.py` (calls the old `webui/settings/transfer.py` functions directly), and `test_settings_store.py` / `test_settings_api.py` for the catalogue.

## Still missing against the old settings pages (08-C audit)
`webui/settings/material*.py`, `tts.py`, `system.py` use 46 config keys that the catalogue does not list, among them: Metaso MiniMax key, base URL and resolution; OFOX key, base URL, model and provider; Infistar, Jalapeno, Muapi, Useapi, Volcengine Seedance, Clipcloud, Aigei keys and base URLs; the Loomloom token; OpenAI image base URL, model, size and prompt template; Codex image model and timeout; ElevenLabs, Fish Audio and MiniMax TTS keys; MiniMax and VoxCPM base URLs; the Mimo TTS model; `ui.hide_log`; `ui.tts_server`; desktop storage folder. Provider guide links and connection tests for material and TTS providers are not built either.
