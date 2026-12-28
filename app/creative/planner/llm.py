"""One structured model call: role routing, cost guard, repair and disk cache."""

from __future__ import annotations

import hashlib
import ipaddress
import json
import os
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import TypeVar
from urllib.parse import urlsplit

from filelock import FileLock
from loguru import logger
from pydantic import BaseModel, ValidationError

from app.config import config
from app.creative import render
from app.creative.contracts import Cost, CreativeRequest
from app.models.llm_provider import (
    DEFAULT_LLM_PROVIDER_ID,
    LLM_PROVIDER_CATEGORIES,
    get_llm_provider,
)
from app.providers.llm.response import _json_answer
from app.services import llm as service

ROLES = ("researcher", "ideas", "writer", "critic", "director")
REPAIRS = 2
TIMEOUT = 300.0  # Local reasoning models are slow. Override: creative_llm_timeout.
# Registered as local because they run here, but they forward to paid services.
FORWARDERS = {"oneapi", "litellm"}

T = TypeVar("T", bound=BaseModel)


class PlannerError(RuntimeError):
    pass


class CostGuardError(PlannerError):
    """The configured model may cost money and the request does not allow it."""


class ProviderError(PlannerError):
    """The model could not be reached or refused the call."""


class AnswerError(PlannerError):
    """The model answered, but never with a valid document."""


def transport(prompt: str, settings: dict, timeout: float) -> str:
    """The only network call in this package. Tests replace it."""
    # A cut-off answer is caught by JSON parsing. SDK retries stay off so one
    # paid submission is never silently sent twice.
    with _json_answer():
        return service._generate_response(
            prompt, app_config=settings, request_timeout=timeout, max_retries=0
        )


def settings_for(role: str) -> dict:
    """Snapshot of the app configuration with this role's overrides on top.

    [app.creative_models.critic]
    llm_provider = "ollama"
    ollama_model_name = "qwen3:14b"
    """
    if role not in ROLES:
        raise ValueError(f"Unknown role {role!r}. Available: {', '.join(ROLES)}")
    settings = config.snapshot_config_with_pending(config.app)
    models = settings.get("creative_models") or {}
    override = models.get(role) or {} if isinstance(models, dict) else None
    if not isinstance(override, dict):
        raise ValueError(f"creative_models.{role} must be a table")
    return {**settings, **override}


def identify(settings: dict) -> tuple[str, str, str]:
    """(provider, model, base URL) this configuration would really call."""
    name = str(settings.get("llm_provider") or DEFAULT_LLM_PROVIDER_ID).lower()
    spec = get_llm_provider(name)
    if spec is None:
        raise ProviderError(f"Unknown LLM provider {name!r}")
    base = settings.get(spec.config_key("base_url")) or ""
    model = spec.resolve_model_name(settings.get(spec.config_key("model_name")), base)
    return name, model, spec.resolve_base_url(base)


def _on_this_network(url: str) -> bool:
    if not url:  # The provider's own default, which is this machine for Ollama.
        return True
    host = (urlsplit(url).hostname or "").lower()
    try:
        address = ipaddress.ip_address(host)
        return address.is_loopback or address.is_private
    except ValueError:
        return bool(host) and (
            "." not in host or host.endswith((".local", ".internal", ".localhost"))
        )


def is_free(provider: str, model: str, base_url: str) -> bool:
    return (
        LLM_PROVIDER_CATEGORIES.get(provider) == "local"
        and provider not in FORWARDERS
        and _on_this_network(base_url)
        # Ollama forwards names such as "qwen3:480b-cloud" to its hosted service.
        and not model.lower().endswith(("-cloud", ":cloud"))
    )


def guard(role: str, request: CreativeRequest) -> tuple[dict, str, str]:
    """Settings, provider and model for a role, or CostGuardError. No network."""
    settings = settings_for(role)
    provider, model, base_url = identify(settings)
    if not request.allow_paid_api and not is_free(provider, model, base_url):
        raise CostGuardError(
            f"{role}: {provider} ({model or 'default model'}) may cost money and "
            "allow_paid_api is off. Configure a local model such as Ollama for this "
            f"role in creative_models.{role}, or allow paid APIs for this request."
        )
    return settings, provider, model


def _parse(answer: str, model_cls: type[T], check: Callable[[T], None] | None) -> T:
    text = service._strip_code_fence(answer)
    try:
        value = json.loads(text)
    except json.JSONDecodeError:
        value = service._extract_embedded_json(text, "{")
    result = model_cls.model_validate(value)
    if check:
        check(result)
    return result


def _explain(error: ValueError) -> str:
    if not isinstance(error, ValidationError):
        return str(error)[:1500]
    rows = [
        f"- {'.'.join(map(str, e['loc'])) or 'document'}: {e['msg']}"
        for e in error.errors(include_url=False, include_input=False)
    ]
    more = [f"- and {len(rows) - 20} more"] if len(rows) > 20 else []
    return "\n".join(rows[:20] + more)


def _cached(path: Path, model_cls: type[T], check) -> T | None:
    try:
        return _parse(path.read_text("utf-8"), model_cls, check)
    except FileNotFoundError:
        return None
    except (OSError, ValueError):
        logger.warning(f"ignoring unusable planner cache entry {path.name}")
        return None


def ask(
    role: str,
    prompt: str,
    model_cls: type[T],
    *,
    request: CreativeRequest,
    ledger: list[Cost],
    check: Callable[[T], None] | None = None,
) -> T:
    """A validated ``model_cls`` from the model configured for ``role``.

    ``check`` may raise ValueError for rules a schema cannot express; the model
    then gets the message, as it does for a schema error. Every submission adds
    one entry to ``ledger``. A cached answer adds none.
    """
    settings, provider, model = guard(role, request)
    schema = json.dumps(model_cls.model_json_schema(), ensure_ascii=False, sort_keys=True)
    key = hashlib.sha256(
        json.dumps([role, provider, model, prompt, schema], ensure_ascii=False).encode()
    ).hexdigest()
    path = render.HOME / "llm" / f"{role}-{key[:32]}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        timeout = float(settings.get("creative_llm_timeout") or TIMEOUT)
    except (TypeError, ValueError):
        raise ValueError("creative_llm_timeout must be a number of seconds") from None
    base = (
        f"{prompt}\n\n# Output\nReturn exactly one JSON object that satisfies this JSON "
        "Schema. No markdown fence, no comment, no text before or after it. Do not add "
        f"fields.\n{schema}"
    )
    # The lock keeps two workers from paying for the same answer.
    with FileLock(str(path) + ".lock"):
        if (hit := _cached(path, model_cls, check)) is not None:
            return hit
        message, problem = base, ""
        for _ in range(REPAIRS + 1):
            # Recorded before the call: a timed-out request may still be billed.
            # The app has no price list, so a paid call is an unknown, not a guess.
            ledger.append(
                Cost(
                    stage=role,
                    provider=f"{provider}/{model}" if model else provider,
                    usd=0,
                    estimated=not is_free(*identify(settings)),
                )
            )
            answer = transport(message, settings, timeout)
            if not isinstance(answer, str) or not answer.strip():
                raise ProviderError(f"{role}: {provider} returned no text")
            if answer.startswith("Error: "):
                raise ProviderError(f"{role}: {provider}: {answer[7:]}")
            try:
                result = _parse(answer, model_cls, check)
            except ValueError as error:
                problem = _explain(error)
                logger.warning(f"{role}: invalid {model_cls.__name__}: {problem}")
                message = (
                    f"{base}\n\n# Your previous answer was rejected\n{problem}\n\n"
                    "Correct exactly these problems, keep everything else, and return the "
                    f"whole JSON object again.\n\nPrevious answer:\n{answer[:24000]}"
                )
                continue
            temporary = path.with_name(f"{path.name}.{uuid.uuid4().hex}.tmp")
            temporary.write_text(result.model_dump_json(), "utf-8")
            os.replace(temporary, path)
            return result
    raise AnswerError(
        f"{role}: no valid {model_cls.__name__} after {REPAIRS} repairs.\n{problem}"
    )
