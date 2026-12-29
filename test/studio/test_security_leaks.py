"""Secrets must not appear in published text (SECURITY_REVIEW round 2, item 2): OpenAPI, errors, redaction."""

import json
import re

from app.asgi import app
from app.studio.redact import redact

KEY_SHAPE = re.compile(r"sk-(?:ant-|proj-)?[A-Za-z0-9_-]{16,}|AIza[0-9A-Za-z_-]{20,}|gh[pousr]_[A-Za-z0-9]{20,}|"
                       r"xox[abposr]-[A-Za-z0-9-]{10,}|AKIA[0-9A-Z]{16}")


def test_openapi_has_no_key_shaped_example():
    text = json.dumps(app.openapi(), ensure_ascii=False)
    assert not KEY_SHAPE.search(text), KEY_SHAPE.search(text).group(0)[:8] + "..."


def test_openapi_has_no_absolute_home_path():
    text = json.dumps(app.openapi(), ensure_ascii=False)
    assert "/Users/" not in text and "C:\\\\Users" not in text


def test_error_text_echoing_a_key_is_redacted():
    key = "sk" + "-proj-FAKE0123456789ABCDEFGHIJ"
    out = redact(f"401 Unauthorized: invalid key {key} at /Users/someone/x")
    assert key not in out and "someone" not in out
