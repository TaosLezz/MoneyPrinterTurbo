"""Settings service: reads the live configuration and saves through app/config/config.py.

Saving follows the same rules as the Streamlit UI (webui/core/settings.py):
- changes go through ``update_config_values_nonblocking``: applied now when no video holds the
  runtime lock, otherwise queued in ``_pending_config_updates`` and shown as pending;
- the file is written by ``try_save_config`` (``save_config``: temp file, fsync, ``os.replace``);
- ``save_config`` writes the whole in-memory configuration, so before saving we merge the file
  field by field: keys the request does not touch take the value that another program wrote.
"""

import threading
from pathlib import Path

from app.config import config
from app.studio.errors import StudioError
from app.studio.settings import store
from app.studio.settings.catalogue import Field, all_fields, find

_state_lock = threading.Lock()
_last_seen_revision: str | None = None


def config_path() -> Path:
    return Path(config.config_file)


def _section_obj(name: str):
    obj = getattr(config, name, None)
    return obj if isinstance(obj, dict) else None


def _live_value(section: str, key: str):
    if not section:
        # Top-level key (log_level): the runtime keeps it in the raw configuration copy.
        return config._cfg.get(key)
    obj = _section_obj(section)
    if obj is None:
        return config._cfg.get(section, {}).get(key)
    snapshot = config.snapshot_config_with_pending(obj)
    return snapshot.get(key)


def _split(path: str) -> tuple[str, str]:
    """``app.hide_config`` -> ("app", "hide_config"); ``log_level`` -> ("", "log_level")."""
    section, dot, key = path.partition(".")
    return (section, key) if dot else ("", section)


def _pending_paths() -> set[str]:
    """Catalogue paths whose new value is queued behind a running video."""
    out = set()
    with config._pending_config_lock:
        for (section_id, key), _ in config._pending_config_updates.items():
            for name in ("app", "ui", "azure", "siliconflow", "minimax_tts", "elevenlabs",
                         "chatterbox", "kokoro", "fish_audio", "voxcpm", "aniwaffle", "diagnostics"):
                obj = getattr(config, name, None)
                if isinstance(obj, dict) and id(obj) == section_id:
                    out.add(f"{name}.{key}")
    return out


def read_view() -> dict:
    """Live values (with queued edits shown) plus a revision of the file on disk."""
    global _last_seen_revision
    path = config_path()
    rev = store.revision_of(path)
    with _state_lock:
        _last_seen_revision = rev
    values = {}
    for f in all_fields():
        section, key = _split(f.path)
        raw = _live_value(section, key)
        if f.path == "diagnostics.log_level" and raw in (None, ""):
            # diagnostics.log_level has priority over the top-level key (app/config/__init__.py).
            raw = config._cfg.get("log_level")
        if f.type == "secret":
            values[f.path] = store.mask(raw if isinstance(raw, str) else "")
        elif f.type == "secret_list":
            items = raw if isinstance(raw, list) else []
            values[f.path] = {"count": len(items), "items": [store.mask(v if isinstance(v, str) else "")["masked"] for v in items]}
        else:
            values[f.path] = raw if raw is not None else f.default
    known = {f.path for f in all_fields()}
    advanced = []
    for name in config._cfg:
        body = config._cfg.get(name)
        if isinstance(body, dict):
            advanced.extend(f"{name}.{k}" for k in body if f"{name}.{k}" not in known)
    return {"revision": rev, "values": values, "advanced": sorted(advanced),
            "pending": sorted(_pending_paths()), "providers": provider_readiness(values)}


def provider_readiness(values: dict) -> list[dict]:
    """Per LLM provider: ready, or the required fields still missing (by catalogue path).

    A default base URL or model is a placeholder, so it never counts as missing.
    """
    from app.models.llm_provider import LLM_PROVIDER_CATEGORIES, LLM_PROVIDER_REGISTRY

    out = []
    for p in LLM_PROVIDER_REGISTRY:
        missing = []
        for f in all_fields():
            if f.group != p.provider_id or not f.required:
                continue
            if f.type == "secret":
                if not (values.get(f.path) or {}).get("set"):
                    missing.append(f.path)
            elif f.type == "secret_list":
                if not (values.get(f.path) or {}).get("count"):
                    missing.append(f.path)
        out.append({"id": p.provider_id, "label": p.default_label,
                    "category": LLM_PROVIDER_CATEGORIES.get(p.provider_id, ""),
                    "ready": not missing, "missing": missing})
    return out


def _file_values() -> dict:
    """Values as the file on disk has them now, without touching the live configuration."""
    path = config_path()
    if not path.exists():
        return {}
    return config._load_toml_config(str(path))


def _merge_external(changed: set[str]) -> list[str]:
    """Take values another program wrote into the file for paths this request does not change."""
    on_disk = _file_values()
    merged = []
    top_level = {name: body for name, body in on_disk.items() if not isinstance(body, dict)}
    if top_level:
        for key, value in top_level.items():
            path = key
            if path in changed:
                continue
            current = config._cfg.get(key, config._MISSING)
            if current is config._MISSING or current == value:
                continue
            config._cfg[key] = value
            merged.append(path)
    for section, body in on_disk.items():
        if not isinstance(body, dict):
            continue
        for key, value in body.items():
            path = f"{section}.{key}"
            if path in changed:
                continue
            obj = _section_obj(section)
            current = obj.get(key, config._MISSING) if obj is not None else config._cfg.get(section, {}).get(key, config._MISSING)
            if current is config._MISSING or current == value:
                continue
            if obj is not None:
                dict.__setitem__(obj, key, value)
            # save_config() writes the _cfg copy for sections that are not SynchronizedConfig.
            config._cfg.setdefault(section, {})[key] = value
            merged.append(path)
    return merged


def _check_key_addresses(changes: dict, confirm_hosts: list[str]) -> None:
    """A changed address must not take a stored key to a new host without the person's confirmation.

    Same provider group (``Field.group``): when its address changes, the host is compared with the one
    saved before. A different host needs the host in ``confirm_hosts`` (409 ``key_to_new_host``). Plain
    http to a public host is refused (422). A key typed in the same request is the person's own new key
    for that address, so it needs no confirmation.
    """
    from app.studio.settings import address

    for path, value in changes.items():
        f = find(path)
        if f is None or f.type != "url" or not isinstance(value, str):
            continue
        group_keys = [g for g in all_fields() if g.group == f.group and g.type in ("secret", "secret_list")]
        if not any(g.path not in changes and _has_stored_value(g) for g in group_keys):
            continue
        target = value or f.placeholder or str(f.default or "")
        address.refuse_plain_http_to_public(target)
        new_host = address.host_of(target)
        section, key = _split(path)
        old_raw = _live_value(section, key)
        old = old_raw if isinstance(old_raw, str) and old_raw.strip() else (f.default or f.placeholder or "")
        if new_host and new_host != address.host_of(str(old)) and new_host not in confirm_hosts:
            raise StudioError(409, "key_to_new_host", f"Gửi khóa đã lưu tới {new_host}?",
                              "Đánh dấu ô xác nhận địa chỉ mới, rồi lưu lại.")


def _has_stored_value(f: Field) -> bool:
    section, key = _split(f.path)
    raw = _live_value(section, key)
    return bool(raw) if f.type == "secret_list" else isinstance(raw, str) and bool(raw.strip())


def save(changes: dict, clear: list[str], revision: str, remove: dict[str, list[int]] | None = None,
         confirm_hosts: list[str] | None = None) -> dict:
    """Validate, then apply and save. Returns status saved | pending and what was merged.

    ``remove`` drops single items of a key list (``{"app.pexels_api_keys": [1]}``). The list is read
    under the same lock as the write, so the index always refers to the list that is saved.
    """
    global _last_seen_revision
    _check_key_addresses(changes, confirm_hosts or [])
    items: dict[str, object] = {}
    fields: dict[str, Field] = {}
    unset: list[str] = []
    for p, value in changes.items():
        f = find(p)
        if f is None:
            raise StudioError(422, "unknown_setting", "Mục cài đặt này không tồn tại.", "Tải lại trang cài đặt.")
        if value is None:
            # null means "remove the key": only for a field marked unset_ok, never for any other path.
            if not f.unset_ok or _section_obj(_split(p)[0]) is None:
                raise StudioError(422, "not_unsettable", f"{f.label} không thể bỏ khỏi cấu hình.", "Chọn một giá trị khác.")
            unset.append(p)
            continue
        items[p] = store.check(f, value)
        fields[p] = f
    for p in clear:
        f = find(p)
        if f is None:
            raise StudioError(422, "unknown_setting", "Mục cài đặt này không tồn tại.", "Tải lại trang cài đặt.")
        if f.type not in ("secret", "secret_list", "text", "url", "model"):
            raise StudioError(422, "not_clearable", f"{f.label} không thể để trống.", "Chọn một giá trị khác.")
        items[p] = [] if f.type == "secret_list" else ""
        fields[p] = f
    remove = remove or {}
    for p in remove:
        f = find(p)
        if f is None or f.type != "secret_list":
            raise StudioError(422, "not_removable", "Chỉ có thể xóa từng khóa trong danh sách khóa.", "Chọn khóa cần xóa.")
        if p in items:
            raise StudioError(422, "conflicting_edit", "Không thể sửa và xóa cùng một danh sách trong một lần lưu.", "Lưu từng phần một.")

    by_section: dict[str, dict] = {}
    for p, value in items.items():
        section, key = _split(p)
        by_section.setdefault(section, {})[key] = value

    merged: list[str] = []
    with config.try_runtime_config_lock() as acquired:
        if acquired:
            # Holding the lock: merge what the file holds for untouched keys, then apply and save.
            merged = _merge_external(set(items) | set(remove))
        for p, indexes in remove.items():
            section, key = _split(p)
            current = _live_value(section, key)
            current = list(current) if isinstance(current, list) else []
            if any(not isinstance(i, int) or isinstance(i, bool) or i < 0 or i >= len(current) for i in indexes):
                raise StudioError(422, "unknown_key", "Khóa này không còn trong danh sách.", "Tải lại trang cài đặt.")
            kept = [v for n, v in enumerate(current) if n not in set(indexes)]
            by_section.setdefault(section, {})[key] = kept
        for p in unset:
            # Removing a key that is not in the file changes nothing; the queued delete is harmless.
            section, key = _split(p)
            config.delete_config_nonblocking(_section_obj(section), key)
        for section, body in by_section.items():
            if not section:
                # Top-level keys are written only with the lock held; otherwise the save waits as pending.
                if acquired:
                    for key, value in body.items():
                        config._cfg[key] = value
                continue
            obj = _section_obj(section)
            if obj is None:
                config._cfg.setdefault(section, {}).update(body)
                continue
            config.update_config_values_nonblocking(obj, body)
        saved = config.try_save_config() if acquired else False
    if not acquired or not saved:
        pending = sorted(p for p in set(items) | set(remove) | set(unset) if not acquired or p in _pending_paths())
        return {"status": "pending", "pending": pending, "merged": merged,
                "revision": store.revision_of(config_path())}
    with _state_lock:
        _last_seen_revision = store.revision_of(config_path())
    return {"status": "saved", "pending": [], "merged": merged, "revision": _last_seen_revision}


def read_raw() -> dict:
    """Live values for the catalogue, unmasked. Used only by backup export and preview, never returned as is."""
    out = {}
    for f in all_fields():
        section, key = _split(f.path)
        out[f.path] = _live_value(section, key)
    return out
