"""Account logins of the LLM providers (ChatGPT, Codex, Kimi Code), as the old UI runs them.

The engines in ``app/services`` keep the tokens. This module only starts, polls, cancels and
disconnects, and answers with what the screen may show: a status, the address to open and a short
code for the device flows. No token, no refresh value and no raw error leaves this module.

Flows, per provider:
- chatgpt: browser login. ``start`` returns the authorize address (the browser opens it); the
  engine's own local listener receives the redirect, so redirect addresses are unchanged.
- codex: device code. ``start`` returns the code and the verification address.
- kimi: device code, for the region chosen in the screen. ``start`` returns the code and the address.

Polling is done by the screen (``poll``), one bounded request per call.
"""

import threading
import time
from dataclasses import dataclass, field

from app.services import chatgpt_oauth, codex_oauth, kimi_code_oauth
from app.studio.errors import StudioError

PROVIDERS = ("chatgpt", "codex", "kimi")

_lock = threading.Lock()
_flows: dict[str, dict] = {}
_messages: dict[str, tuple[str, str]] = {}


@dataclass
class _Shown:
    level: str = ""
    text: str = ""
    extra: dict = field(default_factory=dict)


def _check(provider: str) -> None:
    if provider not in PROVIDERS:
        raise StudioError(404, "unknown_login", "Không có đăng nhập này.", "Tải lại trang cài đặt.")


def _text_of(error) -> str:
    """The old UI's text for an engine error key, in Vietnamese when the table has it."""
    from app.studio.settings import labels

    key = getattr(error, "key", "") or ""
    if key:
        text = labels.label(key, "vi", "")
        if text:
            return text
    return "Đăng nhập chưa hoàn tất. Thử lại sau."


def _status_chatgpt() -> dict:
    d = chatgpt_oauth.account_details()
    return {"connected": bool(d.get("connected")), "authorized": bool(d.get("authorized")),
            "account": str(d.get("email") or "")}


def _status_codex() -> dict:
    try:
        authorized = bool(codex_oauth.account_status())
    except codex_oauth.CodexError as error:
        return {"connected": False, "authorized": False, "account": "", "error": _text_of(error)}
    return {"connected": authorized, "authorized": authorized, "account": ""}


def _status_kimi() -> dict:
    authorized = bool(kimi_code_oauth.is_authorized())
    return {"connected": authorized, "authorized": authorized, "account": ""}


STATUS = {"chatgpt": _status_chatgpt, "codex": _status_codex, "kimi": _status_kimi}


def status(provider: str) -> dict:
    _check(provider)
    body = STATUS[provider]()
    with _lock:
        flow = _flows.get(provider)
        shown = _messages.pop(provider, None)
    body.update({"provider": provider, "pending": flow is not None, "user_code": "", "open_url": "",
                 "level": "", "message": ""})
    if flow:
        body["user_code"] = flow.get("user_code", "")
        body["open_url"] = flow.get("open_url", "")
    if shown:
        body["level"], body["message"] = shown
    return body


def start(provider: str, region: str = "") -> dict:
    _check(provider)
    with _lock:
        already = provider in _flows
    if already:
        return status(provider)
    try:
        if provider == "chatgpt":
            flow = chatgpt_oauth.begin_login(enable_plan=bool(chatgpt_oauth.account_details().get("connected")))
            new = {"ref": flow, "open_url": flow.get("authorize_url", ""), "user_code": ""}
        elif provider == "codex":
            flow = codex_oauth.request_device_code()
            flow["next_poll_at"] = time.time() + flow["interval"]
            new = {"ref": flow, "open_url": codex_oauth.VERIFY_URL, "user_code": flow.get("user_code", "")}
        else:
            chosen = region if region in kimi_code_oauth.region_ids() else kimi_code_oauth.resolve_region()
            prepared = kimi_code_oauth.request_device_code(chosen)
            new = {"ref": {"region": chosen,
                           "device_code": prepared["device_code"], "expires_at": time.time() + float(prepared.get("expires_in", 600)),
                           "interval": max(int(prepared.get("interval", 5)), 2), "next_poll_at": time.time() + 2,
                           "generation": kimi_code_oauth.authorization_generation()},
                   "open_url": prepared.get("verification_uri_complete", ""), "user_code": prepared.get("user_code", "")}
    except (codex_oauth.CodexError, chatgpt_oauth.ChatGPTError, ValueError) as error:
        _set_message(provider, "error", _text_of(error))
        return status(provider)
    except Exception:
        _set_message(provider, "error", "Không mở được đăng nhập. Kiểm tra mạng rồi thử lại.")
        return status(provider)
    with _lock:
        _flows[provider] = {"open_url": new["open_url"], "user_code": new["user_code"], "ref_obj": new["ref"]}
    return status(provider)


def _set_message(provider: str, level: str, text: str) -> None:
    with _lock:
        _messages[provider] = (level, text)


def _finish(provider: str, level: str, text: str) -> None:
    with _lock:
        _flows.pop(provider, None)
    _set_message(provider, level, text)


def poll(provider: str) -> dict:
    """One bounded check of a pending login. Finished logins are reported once, then the flow is gone."""
    _check(provider)
    with _lock:
        flow = _flows.get(provider)
    if flow is None:
        return status(provider)
    ref = flow["ref_obj"]
    try:
        if provider == "chatgpt":
            if chatgpt_oauth.poll_login(ref):
                _finish(provider, "success", "Đã đăng nhập.")
        elif provider == "codex":
            if time.time() >= ref["expires_at"]:
                raise codex_oauth.CodexError("codex.oauth.expired")
            if time.time() >= ref["next_poll_at"]:
                completed = codex_oauth.poll_login(ref)
                ref["next_poll_at"] = time.time() + ref["interval"]
                if completed:
                    _finish(provider, "success", "Đã đăng nhập.")
        else:
            if time.time() >= ref["expires_at"]:
                _finish(provider, "warning", "Hết hạn đăng nhập. Bấm đăng nhập lại.")
            elif time.time() >= ref["next_poll_at"]:
                payload = kimi_code_oauth.poll_token(ref["region"], ref["device_code"])
                ref["next_poll_at"] = time.time() + ref["interval"]
                if payload.get("expired"):
                    _finish(provider, "warning", "Hết hạn đăng nhập. Bấm đăng nhập lại.")
                elif payload.get("denied"):
                    _finish(provider, "warning", "Bạn đã từ chối đăng nhập.")
                elif payload.get("pending"):
                    if payload.get("slow_down"):
                        ref["interval"] += 5
                else:
                    kimi_code_oauth.store_token_bundle(ref["region"], payload, expected_generation=ref["generation"])
                    _finish(provider, "success", "Đã đăng nhập.")
    except (codex_oauth.CodexError, chatgpt_oauth.ChatGPTError, ValueError) as error:
        _finish(provider, "error", _text_of(error))
    except Exception:
        _finish(provider, "error", "Không kiểm tra được đăng nhập. Thử lại.")
    return status(provider)


def cancel(provider: str) -> dict:
    _check(provider)
    with _lock:
        flow = _flows.pop(provider, None)
    if flow is not None and provider == "chatgpt":
        try:
            chatgpt_oauth.cancel_login(flow["ref_obj"])
        except Exception:
            pass
    return status(provider)


def disconnect(provider: str) -> dict:
    _check(provider)
    cancel(provider)
    try:
        if provider == "chatgpt":
            confirmed = bool(chatgpt_oauth.disconnect())
            if not confirmed:
                _set_message(provider, "warning", "Chưa xác nhận được việc thu hồi quyền. Kiểm tra lại trong tài khoản OpenAI.")
        elif provider == "codex":
            codex_oauth.disconnect()
        else:
            kimi_code_oauth.clear_credentials()
    except Exception:
        _set_message(provider, "error", "Không ngắt kết nối được. Thử lại.")
    return status(provider)
