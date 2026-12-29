# Configuration and data: where settings live and what a save touches

Status: Phase A partly done (LLM, material key lists, TTS key fields, general, performance); Phase B first version. Verified by `test/studio/test_settings_*.py` (16 pytest) and `frontend/src/features/settings/__tests__` (11 vitest). Not done: backup export/import, OAuth actions, cache sizes, connection tests, Studio paths, model list fetch, labels beyond vi/en.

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
- Comments are NOT kept. The writer is `toml.dumps` with `_ConfigTomlEncoder`, the same as the existing `save_config()`. Today's behaviour is therefore kept, and comments in `config.toml` are lost on the first save through the Studio. Comments in `config.example.toml` are unaffected.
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

Not yet proven: Windows paths on a real Windows machine (Codex), file mode on Windows (skipped).

## What the migration never touches
- Models, media, voice profiles, library folders, and absolute paths. The settings API never reads or writes them.
- Keys outside the catalogue, which are preserved byte-for-byte in value (but not in comments; see above).
- The Streamlit UI and `webui/settings/**` are unchanged in this phase.

## Not done in Phase A
- Full catalogue (LLM providers, TTS, material, publish, storage paths, backup export/import, OAuth login actions, connection tests). Only `[app]` runtime fields are catalogued.
- The `vn-local.json` path display, cache sizes and clearing.
- Connection tests with `costs` and `sends` flags.
- Frontend (`frontend/src/features/settings/**`).
