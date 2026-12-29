"""Settings backup: export without secrets by default, preview the differences, apply the chosen ones.

Formats:
- ``moneyprinterturbo.studio-settings`` v1 (new): ``{schema, version, values: {path: value}}``.
- ``moneyprinterturbo.key-backup`` v1 (written by the Streamlit UI, webui/settings/transfer.py):
  ``{schema, version, app_version, keys: {section: {key: value}}}``. Read AND written by the Studio
  (``export_keys``), so the old page can import a key file from here. It holds credentials only.
- ``moneyprinterturbo.settings-preset`` v1 (old "Settings Preset", webui/settings/transfer.py): the
  generation parameters of the create screen (``VideoParams``), not configuration. Read by
  ``read_preset`` for a preview only; it is never written to config.toml.

Only catalogue paths are read from a file. Other keys are listed by name as ignored, never written.
Secrets are only ever shown masked in a preview, and only written when the user picked them.
"""

import json

from pydantic import ValidationError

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


# The old UI's rule for which keys a key backup holds (webui/settings/transfer.py: CREDENTIAL_KEY_SUFFIXES,
# CREDENTIAL_COMPANION_KEYS, NON_LLM_COMPANION_KEYS). Copied, not imported: this module stays Streamlit-free,
# and tests/test_settings_old_roundtrip.py checks the copy against the old functions.
OLD_CREDENTIAL_SUFFIXES = ("api_key", "api_keys", "api_token", "access_key", "secret_key", "speech_key")
OLD_COMPANION_KEYS = {"azure": ("speech_region",), "app": ("upload_post_username",)}


def _old_key_rule(section: str, key: str) -> bool:
    return key.endswith(OLD_CREDENTIAL_SUFFIXES) or key in OLD_COMPANION_KEYS.get(section, ())


def export_keys(current: dict, app_version: str) -> dict:
    """The old key-backup file: credentials only, as the old page writes it. Caller must have had consent."""
    keys: dict[str, dict] = {}
    for f in all_fields():
        if "." not in f.path:
            continue
        section, key = f.path.split(".", 1)
        if not _old_key_rule(section, key):
            continue
        value = current.get(f.path)
        if isinstance(value, str):
            value = value.strip()
            if not value:
                continue
        elif isinstance(value, list):
            value = [str(v).strip() for v in value if str(v).strip()]
            if not value:
                continue
        else:
            continue
        keys.setdefault(section, {})[key] = value
    return {"schema": KEY_SCHEMA, "version": KEY_VERSION, "app_version": str(app_version), "keys": keys}


PRESET_SCHEMA = "moneyprinterturbo.settings-preset"
PRESET_VERSION = 1
PRESET_EXCLUDED = frozenset({"video_materials", "custom_audio_file", "bgm_file"})


def read_preset(raw: bytes) -> dict:
    """Validate an old settings preset with the same model the create screen uses. Returns the params only."""
    from app.models.schema import VideoParams

    if len(raw) > MAX_BYTES:
        raise StudioError(413, "file_too_large", "Tệp cài đặt quá lớn.", "Chọn tệp xuất từ Studio.")
    try:
        payload = json.loads(raw.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise StudioError(422, "bad_file", "Tệp không đọc được.", "Chọn đúng tệp đã xuất từ cài đặt.") from exc
    if not isinstance(payload, dict) or payload.get("schema") != PRESET_SCHEMA or payload.get("version") != PRESET_VERSION:
        raise StudioError(422, "bad_file", "Tệp này không phải thiết lập tạo video.",
                          "Chọn tệp moneyprinterturbo-settings.json xuất từ bản cũ.")
    params = payload.get("params")
    if not isinstance(params, dict):
        raise StudioError(422, "bad_file", "Tệp không có phần thiết lập.", "Chọn đúng tệp đã xuất.")
    clean = {k: v for k, v in params.items() if k not in PRESET_EXCLUDED}
    clean.setdefault("video_subject", "")
    try:
        return VideoParams.model_validate(clean).model_dump(mode="json")
    except Exception as exc:  # pydantic ValidationError: name the field, never the stack
        raise StudioError(422, "bad_preset", "Thiết lập này có giá trị không hợp lệ.",
                          "Xuất lại thiết lập từ bản cũ rồi thử lại.") from exc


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


def read_preset_report(raw: bytes) -> dict:
    """Like read_preset, but never drops a value silently: returns the valid params, the unknown names and the
    invalid fields with a plain reason. Checks each field on its own against VideoParams."""
    from app.models.schema import VideoParams

    if len(raw) > MAX_BYTES:
        raise StudioError(413, "file_too_large", "Tệp cài đặt quá lớn.", "Chọn tệp xuất từ Studio.")
    try:
        payload = json.loads(raw.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise StudioError(422, "bad_file", "Tệp không đọc được.", "Chọn đúng tệp đã xuất từ cài đặt.") from exc
    if not isinstance(payload, dict) or payload.get("schema") != PRESET_SCHEMA or payload.get("version") != PRESET_VERSION:
        raise StudioError(422, "bad_file", "Tệp này không phải thiết lập tạo video.",
                          "Chọn tệp moneyprinterturbo-settings.json xuất từ bản cũ.")
    params = payload.get("params")
    if not isinstance(params, dict):
        raise StudioError(422, "bad_file", "Tệp không có phần thiết lập.", "Chọn đúng tệp đã xuất.")

    fields = VideoParams.model_fields
    unknown = sorted(k for k in params if k not in fields and k not in PRESET_EXCLUDED)
    excluded = sorted(k for k in params if k in PRESET_EXCLUDED)
    accepted: dict = {"video_subject": ""}
    invalid: list[dict] = []
    for key, value in params.items():
        if key in PRESET_EXCLUDED or key not in fields:
            continue
        try:
            VideoParams.model_validate({"video_subject": "", key: value})
        except ValidationError:
            invalid.append({"field": key, "reason": "Giá trị không hợp lệ, giữ mặc định."})
            continue
        accepted[key] = value
    try:
        clean = VideoParams.model_validate(accepted).model_dump(mode="json")
    except ValidationError as exc:
        raise StudioError(422, "bad_preset", "Thiết lập này có giá trị không hợp lệ.",
                          "Xuất lại thiết lập từ bản cũ rồi thử lại.") from exc
    return {"params": clean, "unknown": unknown, "excluded": excluded, "invalid": invalid, "count": len(clean)}
