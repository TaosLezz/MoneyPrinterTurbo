"""Settings backup: export without secrets by default, preview the differences, apply the chosen ones.

Formats:
- ``moneyprinterturbo.studio-settings`` v1 (new): ``{schema, version, values: {path: value}}``.
- ``moneyprinterturbo.key-backup`` v1 (written by the Streamlit UI, webui/settings/transfer.py):
  ``{schema, version, keys: {section: {key: value}}}``. Read only; entries are mapped to catalogue paths.

Only catalogue paths are read from a file. Other keys are listed by name as ignored, never written.
Secrets are only ever shown masked in a preview, and only written when the user picked them.
"""

import json

from app.studio.errors import StudioError
from app.studio.settings import store
from app.studio.settings.catalogue import all_fields, find

SCHEMA = "moneyprinterturbo.studio-settings"
VERSION = 1
KEY_SCHEMA = "moneyprinterturbo.key-backup"
KEY_VERSION = 1
MAX_BYTES = 2 * 1024 * 1024
SECRET_TYPES = ("secret", "secret_list")


def export(current: dict, include_secrets: bool) -> dict:
    """``current`` maps catalogue path -> live value (as read by service.read_raw)."""
    values = {}
    for f in all_fields():
        if f.type in SECRET_TYPES and not include_secrets:
            continue
        if f.path in current and current[f.path] not in (None, ""):
            values[f.path] = current[f.path]
    return {"schema": SCHEMA, "version": VERSION, "includes_secrets": include_secrets, "values": values}


def parse(raw: bytes) -> tuple[dict, list[str]]:
    """Return (path -> incoming value, names of ignored keys). Raises StudioError for a bad file."""
    if len(raw) > MAX_BYTES:
        raise StudioError(413, "file_too_large", "Tệp cài đặt quá lớn.", "Chọn tệp xuất từ Studio.")
    try:
        payload = json.loads(raw.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise StudioError(422, "bad_file", "Tệp không đọc được.", "Chọn đúng tệp đã xuất từ cài đặt.") from exc
    if not isinstance(payload, dict):
        raise StudioError(422, "bad_file", "Tệp không đúng định dạng.", "Chọn đúng tệp đã xuất từ cài đặt.")
    ignored: list[str] = []
    incoming: dict[str, object] = {}
    if payload.get("schema") == SCHEMA and payload.get("version") == VERSION:
        body = payload.get("values")
        if not isinstance(body, dict):
            raise StudioError(422, "bad_file", "Tệp không có phần cài đặt.", "Chọn đúng tệp đã xuất.")
        for path, value in body.items():
            (incoming.__setitem__(path, value) if find(path) else ignored.append(path))
    elif payload.get("schema") == KEY_SCHEMA and payload.get("version") == KEY_VERSION:
        keys = payload.get("keys")
        if not isinstance(keys, dict):
            raise StudioError(422, "bad_file", "Tệp khóa không có phần khóa.", "Chọn đúng tệp đã xuất.")
        for section, entries in keys.items():
            if not isinstance(entries, dict):
                continue
            for key, value in entries.items():
                path = f"{section}.{key}"
                (incoming.__setitem__(path, value) if find(path) else ignored.append(path))
    else:
        raise StudioError(422, "bad_file", "Tệp này không phải bản sao lưu cài đặt của Studio.",
                          "Chọn tệp có tên moneyprinterturbo-settings hoặc moneyprinterturbo-keys.")
    return incoming, sorted(ignored)


def preview(current: dict, incoming: dict) -> list[dict]:
    """One row per incoming field: whether it differs now. Secrets only as masked forms."""
    rows = []
    for path, value in incoming.items():
        f = find(path)
        if f.type == "secret":
            value_text = value if isinstance(value, str) else ""
            now = current.get(path) if isinstance(current.get(path), str) else ""
            rows.append({"path": path, "label": f.label, "secret": True,
                         "changed": value_text != now, "incoming": store.mask(value_text)["masked"]})
        elif f.type == "secret_list":
            items = value if isinstance(value, list) else []
            now = current.get(path) if isinstance(current.get(path), list) else []
            rows.append({"path": path, "label": f.label, "secret": True,
                         "changed": items != now, "incoming": f"{len(items)} khóa"})
        else:
            rows.append({"path": path, "label": f.label, "secret": False,
                         "changed": value != current.get(path), "incoming": value, "now": current.get(path)})
    return rows
