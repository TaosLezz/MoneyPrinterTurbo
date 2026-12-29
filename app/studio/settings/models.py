"""Model lists for the settings screen. The screen always keeps a free input: a list is a help, not a limit.

LLM: an OpenAI-compatible provider is asked for ``GET {base_url}/models`` with the stored key. The
key goes only to that provider's own address, never to the browser. A provider whose list is not
available here says so in plain words; the free input still works.
"""

import requests

from app.studio.settings.address import plain_http_to_public

from app.studio.errors import StudioError
from app.studio.settings import service

TIMEOUT_SECONDS = 10
MAX_MODELS = 500


def _llm_provider(provider_id: str):
    from app.models.llm_provider import LLM_PROVIDER_REGISTRY

    for p in LLM_PROVIDER_REGISTRY:
        if p.provider_id == provider_id:
            return p
    raise StudioError(422, "unknown_provider", "Nhà cung cấp này không có trong danh sách.",
                      "Chọn nhà cung cấp khác trong danh sách.")


def _parse_ids(payload) -> list[str]:
    data = payload.get("data", []) if isinstance(payload, dict) else []
    ids = set()
    for item in data:
        if isinstance(item, dict) and isinstance(item.get("id"), str) and item["id"].strip():
            ids.add(item["id"].strip())
    return sorted(ids, key=str.lower)[:MAX_MODELS]


def list_llm_models(provider_id: str) -> dict:
    p = _llm_provider(provider_id)
    if provider_id == "openai_chatgpt":
        return _chatgpt_models()
    if not p.show_api_key or p.adapter != "openai_compatible":
        return _unsupported("Nhà cung cấp này không cung cấp danh sách model qua API. Nhập tên model vào ô bên dưới.")
    key = service._live_value("app", p.config_key("api_key"))
    if not isinstance(key, str) or not key.strip():
        return _unsupported("Nhập khóa API trước để tải danh sách model.")
    base = p.resolve_base_url(service._live_value("app", p.config_key("base_url")) or "")
    url = base.rstrip("/") + "/models"
    if plain_http_to_public(url):
        return _unsupported("Không gửi khóa qua http tới máy chủ công cộng. Đổi địa chỉ API sang https.", error=True)
    try:
        response = requests.get(url, headers={"Authorization": f"Bearer {key.strip()}"}, timeout=TIMEOUT_SECONDS)
    except requests.RequestException:
        return _unsupported("Không kết nối được tới nhà cung cấp. Kiểm tra địa chỉ API và mạng, rồi thử lại.", error=True)
    if response.status_code in (401, 403):
        return _unsupported("Khóa API không được chấp nhận. Kiểm tra lại khóa.", error=True)
    if response.status_code >= 400:
        return _unsupported("Nhà cung cấp chưa trả danh sách model. Nhập tên model vào ô bên dưới.", error=True)
    try:
        ids = _parse_ids(response.json())
    except ValueError:
        return _unsupported("Nhà cung cấp trả về dữ liệu không đọc được.", error=True)
    return {"supported": True, "models": ids, "reason": "", "error": False}


def _chatgpt_models() -> dict:
    from app.services import chatgpt_oauth

    try:
        if not chatgpt_oauth.account_details().get("authorized"):
            return _unsupported("Đăng nhập ChatGPT trước để xem danh sách model.")
        payload = chatgpt_oauth.get_models()
        items = payload.get("models") or payload.get("data") or []
        ids = [str(m.get("slug") or m.get("id") or "") if isinstance(m, dict) else str(m) for m in items]
    except Exception:
        return _unsupported("Không tải được danh sách model ChatGPT. Thử lại sau.", error=True)
    ids = sorted({i for i in ids if i}, key=str.lower)
    return {"supported": True, "models": ids, "reason": "", "error": False}


def _unsupported(reason: str, error: bool = False) -> dict:
    return {"supported": False, "models": [], "reason": reason, "error": error}


def list_media_models(kind: str, provider_id: str) -> dict:
    """TTS and video providers: the options the old UI offers, when it has a fixed list.

    Providers that choose their model on their own service (for example a voice per video) return a
    plain reason instead of a made-up list. Codex images use the Codex catalogue the old page loads
    (``app/services/codex_models.py``, cached, refreshed on TTL), filtered the same way.
    """
    if kind == "image" and provider_id == "codex_image":
        from app.services import codex_models

        try:
            catalog = codex_models.get_catalog()
        except codex_models.CatalogError:
            return _unsupported("Không tải được danh sách model Codex. Nhập tên model vào ô bên dưới.", error=True)
        ids = sorted({m.id for m in catalog.models if m.id}, key=str.lower)
        return {"supported": True, "models": ids[:MAX_MODELS], "reason": "", "error": False}
    return _unsupported("Nhà cung cấp này không có danh sách model cố định. Chọn giọng hoặc model trong màn hình tạo video.")
