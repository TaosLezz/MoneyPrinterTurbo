"""One-time links for a ZIP of library items (item 8: the browser streams the file to disk).

A ticket is random, bound to the item ids chosen when it was issued, valid for ``TTL_SECONDS``
and usable once. It lives in process memory: a restarted server simply asks for a new link.
"""

from __future__ import annotations

import secrets
import threading
import time

TTL_SECONDS = 60
MAX_TICKETS = 256

_lock = threading.Lock()
_tickets: dict[str, tuple[tuple[str, ...], float]] = {}


def _purge(now: float) -> None:
    for key in [k for k, (_, expires) in _tickets.items() if expires <= now]:
        _tickets.pop(key, None)


def issue(ids: list[str]) -> tuple[str, float]:
    """Return (ticket, expiry as unix time) for exactly these ids."""
    now = time.time()
    ticket = secrets.token_urlsafe(32)
    with _lock:
        _purge(now)
        while len(_tickets) >= MAX_TICKETS:  # oldest first; the cap bounds memory
            _tickets.pop(next(iter(_tickets)))
        _tickets[ticket] = (tuple(ids), now + TTL_SECONDS)
    return ticket, now + TTL_SECONDS


def take(ticket: str) -> list[str] | None:
    """Consume the ticket. None when it is unknown, used, or expired. A second call always gets None."""
    now = time.time()
    with _lock:
        _purge(now)
        entry = _tickets.pop(ticket, None)
    if entry is None:
        return None
    ids, expires = entry
    return list(ids) if expires > now else None
