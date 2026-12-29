"""Validation, masking and revision helpers. Writing is done by app/config/config.py, never here."""

import hashlib
from pathlib import Path

from app.studio.errors import StudioError
from app.studio.settings.catalogue import Field

_MASK_VISIBLE = 4


def revision_of(path: Path) -> str:
    """Hash of the file bytes. Changes when any program writes config.toml."""
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()[:16]
    except FileNotFoundError:
        return "none"


def mask(value: str) -> dict:
    """Set/masked only: enough to recognise a key, never enough to rebuild it."""
    if not value:
        return {"set": False, "masked": ""}
    if len(value) <= _MASK_VISIBLE * 2:
        return {"set": True, "masked": "•" * 6}
    return {"set": True, "masked": f"{value[:3]}…{value[-_MASK_VISIBLE:]}"}


def invalid(f: Field, message: str) -> StudioError:
    return StudioError(422, "invalid_value", f"{f.label}: {message}", "Sửa giá trị rồi lưu lại.")


def check(f: Field, value):
    """Return the value to store, or raise a StudioError that names the field."""
    if f.type in ("secret", "url", "model", "text"):
        if not isinstance(value, str):
            raise invalid(f, "Giá trị phải là chữ.")
        return value.strip()
    if f.type == "secret_list":
        if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
            raise invalid(f, "Danh sách khóa phải là các dòng chữ.")
        return [v.strip() for v in value if v.strip()]
    if f.type == "text_list":
        if isinstance(value, str):
            value = value.split(",")
        if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
            raise invalid(f, "Danh sách giọng phải là các chữ, cách nhau bằng dấu phẩy.")
        return [v.strip() for v in value if v.strip()]
    if f.type == "switch":
        if not isinstance(value, bool):
            raise invalid(f, "Giá trị phải là bật hoặc tắt.")
        return value
    if f.type == "number":
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise invalid(f, "Giá trị phải là số.")
        if (f.min is not None and value < f.min) or (f.max is not None and value > f.max):
            raise invalid(f, f"Giá trị phải từ {f.min:g} đến {f.max:g}.")
        return value
    if f.type == "choice":
        if value not in f.options:
            raise invalid(f, "Lựa chọn này không có trong danh sách.")
        return value
    if f.type == "int_choice":
        # Stored as a number, as the old page does. A value from the file that is not in the list is shown, never rewritten.
        number = int(value) if isinstance(value, str) and value.strip().isdigit() else value
        if isinstance(number, bool) or not isinstance(number, int) or number not in f.options:
            raise invalid(f, "Lựa chọn này không có trong danh sách.")
        return number
    if f.type == "multi":
        if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
            raise invalid(f, "Phải chọn từ danh sách.")
        if any(v not in f.options for v in value):
            raise invalid(f, "Có lựa chọn không có trong danh sách.")
        # Keep the order of the list, drop repeats.
        return list(dict.fromkeys(value))
    raise invalid(f, "Kiểu giá trị không được hỗ trợ.")
