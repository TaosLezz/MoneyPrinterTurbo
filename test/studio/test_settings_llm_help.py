from app.studio.settings.llm_help import explain_error, provider_tip


def test_invalid_key_is_explained_in_plain_vietnamese_and_keeps_redacted_detail():
    out = explain_error("Error code: 401 - invalid_api_key sk-abcdef1234567890")
    assert out["message"] == "Khóa API không đúng hoặc đã hết hạn."
    assert "sk-abcdef1234567890" not in out["detail"]
    assert out["hint"]


def test_network_and_model_errors_have_their_own_sentence():
    assert explain_error("Name or service not known")["message"].startswith("Không tìm thấy địa chỉ")
    assert explain_error("Connection refused")["message"].startswith("Không kết nối được")
    assert explain_error("model not found: gpt-x")["message"].startswith("Tên model")


def test_unknown_error_falls_back_without_english_text_as_main_message():
    out = explain_error("weird thing")
    assert out["message"].startswith("Không kiểm tra được")
    assert out["detail"] == "weird thing"


def test_empty_error_has_no_detail():
    assert explain_error(None)["detail"] == ""


def test_provider_tip_per_provider_and_generic_fallback():
    assert "Không cần dán khóa" in provider_tip("openai_codex")
    assert provider_tip("unknown_provider").startswith("Dán khóa API")
