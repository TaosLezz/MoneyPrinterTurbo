"""Hide secrets, credentials, home folders and absolute paths in text the Studio shows.

``redact(text)`` is used for every log, error detail and job message that can reach the
browser. It is fast on large logs (a handful of linear regexes plus one literal pass for
configured secret values) and never raises on odd input.

What is replaced:

* API keys with well-known prefixes (OpenAI, Anthropic, Google, GitHub, Slack, AWS, ...)
* every secret value in the app config and in secret-looking environment variables
* ``Authorization`` headers and ``Bearer`` / ``Basic`` tokens
* credentials inside URLs (``user:pass@host``) and token-like query parameters
* the user's home folder, written as ``~``
* any other absolute path (POSIX, Windows drive, UNC), shortened to its file name
"""

from __future__ import annotations

import os
import re
from functools import lru_cache
from pathlib import Path

MASK = "***"

_KEY_PREFIXES = re.compile(
    r"(?<![A-Za-z0-9_-])("
    r"sk-ant-[A-Za-z0-9_\-]{8,}"
    r"|sk-(?:proj-|live-|test-)?[A-Za-z0-9_\-]{16,}"
    r"|AIza[0-9A-Za-z_\-]{20,}"
    r"|gh[pousr]_[A-Za-z0-9]{20,}"
    r"|github_pat_[A-Za-z0-9_]{20,}"
    r"|xox[abposr]-[A-Za-z0-9-]{10,}"
    r"|AKIA[0-9A-Z]{16}"
    r"|hf_[A-Za-z0-9]{20,}"
    r")(?![A-Za-z0-9_-])"
)
_AUTH_HEADER = re.compile(
    r"(?i)\b(authorization|proxy-authorization|x-api-key|api[-_ ]?key)(\s*[:=]\s*)"
    r"(?:(bearer|basic|token)\s+)?[^\s,;'\"]+"
)
_BEARER = re.compile(r"(?i)\b(bearer|basic)\s+[A-Za-z0-9._~+/=-]{8,}")
_URL_CREDENTIALS = re.compile(r"([A-Za-z][A-Za-z0-9+.-]*://)[^\s/@:]+:[^\s/@]+@")
_URL_USER_ONLY = re.compile(r"([A-Za-z][A-Za-z0-9+.-]*://)[^\s/@:]+@(?=[^\s/])")
_SECRET_QUERY = re.compile(
    r"(?i)([?&](?:token|key|api_key|apikey|access_token|refresh_token|secret|sig|signature|"
    r"password|passwd|auth|x-amz-signature|x-goog-signature)=)[^&\s#'\"]+"
)
# A file name may hold spaces ("Chào bạn.mp4"): take up to the extension, else one word.
_NAME = r"(?:[^\\/:*?\"<>|\r\n]+?\.[A-Za-z0-9]{1,5}(?![A-Za-z0-9])|[^\s\\/:*?\"<>|]+)"
_POSIX_PATH = re.compile(r"(?<![\w.~:/\\-])/(?:[^\s/'\"<>|?*:\\]+/)+(" + _NAME + ")")
_WIN_PATH = re.compile(r"(?<![A-Za-z0-9])[A-Za-z]:[\\/](?:[^\\/:*?\"<>|\r\n]+[\\/])+(" + _NAME + ")")
_UNC_PATH = re.compile(r"\\\\[^\s\\/]+\\[^\s\\]+(?:\\[^\s\\]+)*?\\(" + _NAME + ")")
_SECRET_NAME = re.compile(r"(?i)(key|token|secret|password|passwd|pass|credential|auth)")
_MIN_SECRET = 6


def _home_variants() -> list[str]:
    home = str(Path.home())
    found = {home, home.replace("\\", "/")}
    return sorted((h for h in found if len(h) > 2), key=len, reverse=True)


@lru_cache(maxsize=1)
def _secret_values() -> tuple[str, ...]:
    """Secret values from the app config and secret-looking environment variables."""
    values: set[str] = set()
    for name, value in os.environ.items():
        if _SECRET_NAME.search(name) and len(value.strip()) >= _MIN_SECRET:
            values.add(value.strip())
    try:
        from app.config import config  # imported lazily: config reads files

        for section in ("app", "llm", "azure", "siliconflow", "pexels", "pixabay"):
            table = config.get(section) if hasattr(config, "get") else None
            if not isinstance(table, dict):
                continue
            for key, value in table.items():
                if _SECRET_NAME.search(str(key)) and isinstance(value, str):
                    if len(value.strip()) >= _MIN_SECRET:
                        values.add(value.strip())
    except Exception:
        pass
    return tuple(sorted(values, key=len, reverse=True))


def clear_secret_cache() -> None:
    """Forget the configured secrets (tests and after a config change)."""
    _secret_values.cache_clear()


def _replace_literals(text: str, literals: tuple[str, ...]) -> str:
    for value in literals:
        if value in text:
            text = text.replace(value, MASK)
    return text


def redact(text: str) -> str:
    """Return ``text`` with secrets and personal paths removed. Never raises."""
    if not text:
        return text or ""
    try:
        out = _replace_literals(text, _secret_values())
        out = _KEY_PREFIXES.sub(MASK, out)
        out = _AUTH_HEADER.sub(lambda m: f"{m.group(1)}{m.group(2)}{MASK}", out)
        out = _BEARER.sub(lambda m: f"{m.group(1)} {MASK}", out)
        out = _URL_CREDENTIALS.sub(lambda m: f"{m.group(1)}{MASK}@", out)
        out = _URL_USER_ONLY.sub(lambda m: f"{m.group(1)}{MASK}@", out)
        out = _SECRET_QUERY.sub(lambda m: f"{m.group(1)}{MASK}", out)
        for home in _home_variants():
            out = out.replace(home + "/", "~/").replace(home + "\\", "~\\")
            if out.endswith(home):
                out = out[: -len(home)] + "~"
        out = _UNC_PATH.sub(r"\1", out)
        out = _WIN_PATH.sub(r"\1", out)
        out = _POSIX_PATH.sub(r"\1", out)
        return out
    except re.error:  # defensive: never let a log line break the page
        return MASK
