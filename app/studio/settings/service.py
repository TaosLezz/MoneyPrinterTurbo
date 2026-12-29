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
    obj = _section_obj(section)
    if obj is None:
        return config._cfg.get(section, {}).get(key)
    snapshot = config.snapshot_config_with_pending(obj)
    return snapshot.get(key)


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
        section, _, key = f.path.partition(".")
        raw = _live_value(section, key)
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


def save(changes: dict, clear: list[str], revision: str) -> dict:
    """Validate, then apply and save. Returns status saved | pending and what was merged."""
    global _last_seen_revision
    items: dict[str, object] = {}
    fields: dict[str, Field] = {}
    for p, value in changes.items():
        f = find(p)
        if f is None:
            raise StudioError(422, "unknown_setting", "Mục cài đặt này không tồn tại.", "Tải lại trang cài đặt.")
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

    by_section: dict[str, dict] = {}
    for p, value in items.items():
        section, _, key = p.partition(".")
        by_section.setdefault(section, {})[key] = value

    merged: list[str] = []
    with config.try_runtime_config_lock() as acquired:
        if acquired:
            # Holding the lock: merge what the file holds for untouched keys, then apply and save.
            merged = _merge_external(set(items))
        for section, body in by_section.items():
            obj = _section_obj(section)
            if obj is None:
                config._cfg.setdefault(section, {}).update(body)
                continue
            config.update_config_values_nonblocking(obj, body)
        saved = config.try_save_config() if acquired else False
    if not acquired or not saved:
        pending = sorted(p for p in items if not acquired or p in _pending_paths())
        return {"status": "pending", "pending": pending, "merged": merged,
                "revision": store.revision_of(config_path())}
    with _state_lock:
        _last_seen_revision = store.revision_of(config_path())
    return {"status": "saved", "pending": [], "merged": merged, "revision": _last_seen_revision}


def read_raw() -> dict:
    """Live values for the catalogue, unmasked. Used only by backup export and preview, never returned as is."""
    out = {}
    for f in all_fields():
        section, _, key = f.path.partition(".")
        out[f.path] = _live_value(section, key)
    return out
