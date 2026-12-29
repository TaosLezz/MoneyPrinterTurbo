"""Plain Vietnamese help for the LLM screen: a tip per provider and an explanation of a failed connection test.

Streamlit-free. The old page showed the raw provider error and a zh/en tip block (webui/settings/llm.py:
get_llm_provider_tips, format_llm_connection_error). Here the words are written for Vietnamese readers; the raw
text is kept only as a redacted ``detail`` line, never as the main message.
"""

from __future__ import annotations

import re

from app.studio.redact import redact

# Explanations, checked in order: the first pattern that matches wins.
_ERRORS: tuple[tuple[tuple[str, ...], str, str], ...] = (
    (("401", "unauthorized", "invalid api key", "invalid_api_key", "authentication", "incorrect api key"),
     "Khóa API không đúng hoặc đã hết hạn.",
     "Dán lại khóa đúng từ trang của nhà cung cấp, rồi kiểm tra lại."),
    (("403", "forbidden", "permission denied"),
     "Khóa này không có quyền dùng model đã chọn.",
     "Kiểm tra quyền của khóa trên trang nhà cung cấp, hoặc chọn model khác."),
    (("404", "model not found", "does not exist", "unknown model", "no such model"),
     "Tên model không có ở nhà cung cấp này.",
     "Chọn model trong danh sách hoặc kiểm tra lại tên model trong tài liệu của nhà cung cấp."),
    (("429", "rate limit", "too many requests", "quota"),
     "Đã vượt giới hạn số lần gọi hoặc hết hạn mức.",
     "Chờ vài phút rồi thử lại, hoặc kiểm tra gói và hạn mức trên trang nhà cung cấp."),
    (("402", "insufficient", "balance", "payment required", "billing"),
     "Tài khoản hết số dư hoặc chưa có gói trả phí.",
     "Nạp thêm số dư hoặc kiểm tra gói trên trang nhà cung cấp."),
    (("timed out", "timeout", "read timeout"),
     "Nhà cung cấp trả lời quá chậm.",
     "Thử lại sau ít phút. Nếu lặp lại, kiểm tra mạng hoặc chọn địa chỉ khác."),
    (("name or service not known", "nodename", "getaddrinfo", "nodename nor servname", "no address associated"),
     "Không tìm thấy địa chỉ của nhà cung cấp.",
     "Kiểm tra lại địa chỉ (Base URL) và kết nối mạng."),
    (("connection refused", "connection reset", "connecterror", "failed to establish", "max retries exceeded"),
     "Không kết nối được tới nhà cung cấp.",
     "Kiểm tra địa chỉ, mạng và tường lửa. Nếu dùng máy chủ riêng, kiểm tra máy chủ đang chạy."),
    (("certificate", "ssl", "tls"),
     "Kết nối an toàn (TLS) tới nhà cung cấp bị lỗi.",
     "Kiểm tra lại địa chỉ có https và chứng chỉ của mạng. Không tắt kiểm tra chứng chỉ."),
)
_FALLBACK = ("Không kiểm tra được kết nối với nhà cung cấp này.",
             "Thử lại sau ít phút. Nếu vẫn lỗi, mở chi tiết để xem nguyên nhân.")


def explain_error(raw: str | None) -> dict:
    """Return {"message", "hint", "detail"}: a plain sentence, what to do, and the redacted raw text."""
    text = str(raw or "").strip()
    low = text.lower()
    message, hint = _FALLBACK
    for markers, msg, tip in _ERRORS:
        if any(m in low for m in markers):
            message, hint = msg, tip
            break
    detail = re.sub(r"\s+", " ", redact(text))[:300] if text else ""
    return {"message": message, "hint": hint, "detail": detail}


# One short tip per LLM provider id: what the provider is for, what to fill in. Written for Vietnamese readers;
# providers not listed get the generic tip. Keys are never named here.
_TIPS: dict[str, str] = {
    "openai": "Dán khóa từ trang API của OpenAI. Model mặc định dùng được cho kịch bản và từ khóa tìm cảnh.",
    "openai_codex": "Không cần dán khóa. Đăng nhập bằng tài khoản ChatGPT bằng mã thiết bị bên dưới.",
    "openai_chatgpt": "Không cần dán khóa. Đăng nhập bằng tài khoản ChatGPT, dùng hạn mức của gói đó.",
    "deepseek": "Dán khóa từ trang DeepSeek. Chi phí thấp, phù hợp để thử trước.",
    "moonshot": "Dán khóa từ trang Moonshot. Chọn đúng khu vực (quốc tế hoặc Trung Quốc) của tài khoản.",
    "qwen": "Dán khóa từ trang DashScope của Alibaba Cloud. Kiểm tra khu vực trước khi dùng.",
    "gemini": "Dán khóa từ Google AI Studio. Khóa này dùng để viết kịch bản và tìm từ khóa cảnh.",
    "ollama": "Chạy trên máy này, không cần khóa. Cần cài Ollama và tải model trước.",
    "ollama_cloud": "Dùng model trên đám mây của Ollama. Cần khóa từ tài khoản Ollama.",
    "anthropic": "Dán khóa từ Anthropic Console. Dùng cho kịch bản và từ khóa tìm cảnh.",
}
_GENERIC_TIP = "Dán khóa API từ trang của nhà cung cấp, chọn model, rồi bấm Kiểm tra kết nối."


def provider_tip(provider_id: str) -> str:
    return _TIPS.get(provider_id, _GENERIC_TIP)
