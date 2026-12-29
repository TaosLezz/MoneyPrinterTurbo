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

from app.config import config
from app.controllers import base
from app.studio.errors import StudioError

PREFIX = "/api/v1/studio"
HEALTH_PATH = f"{PREFIX}/system/health"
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


def host_allowed(request: Request) -> bool:
    """Loopback, or an address listed in ``MPT_ALLOWED_HOSTS``. Anything else may be DNS rebinding."""
    host = _host_name(request.headers.get("host", ""))
    return host in LOOPBACK_HOSTS or host in allowed_hosts()


def has_launch_token(request: Request) -> bool:
    """True when the request carries the token that the launcher shares with the web server."""
    expected = os.environ.get("MPT_STUDIO_TOKEN", "")
    given = request.headers.get("x-studio-token", "")
    return bool(expected) and secrets.compare_digest(given.encode(), expected.encode())


def host_refused() -> StudioError:
    return StudioError(403, "host_refused", "Địa chỉ truy cập này không được phép.",
                       "Mở Studio bằng địa chỉ trên máy này, hoặc thêm địa chỉ vào MPT_ALLOWED_HOSTS.")


def guard(request: Request):
    """Accept the launcher's token, else apply the rule of the rest of the API.

    ``MPT_STUDIO_TOKEN`` is made anew at each start and shared only between the two local
    servers, so the web app works when ``app.api_key`` is set without the browser ever
    seeing that key.

    A request without it needs an allowed Host (this blocks DNS rebinding from a web page).
    When the launcher made a token, it also needs the API key: a foreign page can load a local
    address without an Origin header, for example as a picture. Only the health check stays open.
    """
    if has_launch_token(request):
        return
    if not host_allowed(request):
        raise host_refused()
    base.verify_token(request)
    if os.environ.get("MPT_STUDIO_TOKEN") and not config.app.get("api_key") and request.url.path != HEALTH_PATH:
        raise StudioError(403, "token_required", "Yêu cầu này phải đi qua giao diện Studio.",
                          "Mở Studio bằng địa chỉ của giao diện (mặc định http://127.0.0.1:8517).")


def new_router(name: str) -> APIRouter:
    """``name`` is the path segment and the tag: ``new_router("voices")``."""
    return APIRouter(prefix=f"/{name}", tags=[f"Studio · {name}"])


def error_response(_: Request, error: StudioError) -> JSONResponse:
    # Some messages carry raw exception text (provider echoes, paths): one redaction pass here, for all.
    from app.studio.redact import redact

    return JSONResponse(
        status_code=error.status,
        content={"status": error.status, "message": redact(error.message),
                 "data": {"code": error.code, "hint": redact(error.hint)}},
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
