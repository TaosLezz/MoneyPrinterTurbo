"""Routes of the Studio web app, in the same API as /api/v1.

Every module of this package that defines ``router`` (from :func:`new_router`) is mounted
under ``/api/v1/studio``. A module that cannot be imported, for example because an optional
library is missing, is left out and named in ``failed`` instead of stopping the whole API.
"""

import importlib
import os
import pkgutil
import secrets

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from loguru import logger

from app.controllers import base
from app.studio.errors import StudioError

PREFIX = "/api/v1/studio"
failed: dict[str, str] = {}


LOOPBACK_HOSTS = frozenset({"localhost", "127.0.0.1", "[::1]", "::1"})


def _host_name(host_header: str) -> str:
    """The host part of a Host header, without port. ``[::1]:8518`` → ``[::1]``."""
    value = (host_header or "").strip().lower()
    if value.startswith("["):
        end = value.find("]")
        return value[: end + 1] if end != -1 else value
    return value.rsplit(":", 1)[0] if value.count(":") == 1 else value


def allowed_hosts() -> frozenset[str]:
    extra = os.environ.get("MPT_ALLOWED_HOSTS", "")
    return frozenset(h.strip().lower() for h in extra.split(",") if h.strip())


def guard(request: Request):
    """Accept the launcher's token, else apply the rule of the rest of the API.

    ``MPT_STUDIO_TOKEN`` is made anew at each start and shared only between the two local
    servers, so the web app works when ``app.api_key`` is set without the browser ever
    seeing that key.

    With no launch token, a request whose Host is not loopback (or listed in
    ``MPT_ALLOWED_HOSTS``) is refused: this blocks DNS rebinding from a web page. The
    classic ``/api/v1`` routes are not affected.
    """
    expected = os.environ.get("MPT_STUDIO_TOKEN", "")
    given = request.headers.get("x-studio-token", "")
    if expected and secrets.compare_digest(given.encode(), expected.encode()):
        return
    # Review fix: the Host check applies whenever the launch token is missing or wrong.
    # Before, a configured token skipped it, so a DNS-rebinding page could reach the API.
    host = _host_name(request.headers.get("host", ""))
    if host not in LOOPBACK_HOSTS and host not in allowed_hosts():
        raise StudioError(403, "host_refused", "Địa chỉ truy cập này không được phép.",
                          "Mở Studio bằng địa chỉ trên máy này, hoặc thêm địa chỉ vào MPT_ALLOWED_HOSTS.")
    base.verify_token(request)


def new_router(name: str) -> APIRouter:
    """``name`` is the path segment and the tag: ``new_router("voices")``."""
    return APIRouter(prefix=f"/{name}", tags=[f"Studio · {name}"])


def error_response(_: Request, error: StudioError) -> JSONResponse:
    return JSONResponse(
        status_code=error.status,
        content={"status": error.status, "message": error.message,
                 "data": {"code": error.code, "hint": error.hint}},
    )


def build() -> APIRouter:
    root = APIRouter(prefix=PREFIX, dependencies=[Depends(guard)])
    failed.clear()
    for found in sorted(pkgutil.iter_modules(__path__), key=lambda m: m.name):
        try:
            module = importlib.import_module(f"{__name__}.{found.name}")
        except Exception as exc:  # one broken module must not take the API down
            logger.exception(f"studio routes left out: {found.name}")
            failed[found.name] = type(exc).__name__
            continue
        router = getattr(module, "router", None)
        if isinstance(router, APIRouter):
            root.include_router(router)
    return root
