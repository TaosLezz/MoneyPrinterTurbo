"""Read-only script prompt endpoints of the classic page: default system prompt and the final prompt preview."""

from app.services import llm


def test_default_system_prompt_is_the_service_default(client):
    body = client.get("/api/v1/studio/classic/script-prompt/default").json()
    assert body["system_prompt"] == llm.DEFAULT_SCRIPT_SYSTEM_PROMPT.strip()
    assert body["max_length"] == llm.MAX_SCRIPT_SYSTEM_PROMPT_LENGTH


def test_preview_is_the_prompt_the_script_step_sends(client):
    payload = {"video_subject": "Đại dương", "language": "vi-VN", "paragraph_number": 2,
               "video_script_prompt": "Giọng vui", "custom_system_prompt": ""}
    response = client.post("/api/v1/studio/classic/script-prompt/preview", json=payload)
    assert response.status_code == 200
    expected = llm.build_script_prompt(video_subject="Đại dương", language="vi-VN", paragraph_number=2,
                                       video_script_prompt="Giọng vui", custom_system_prompt="")
    assert response.json() == {"prompt": expected}
    assert "Đại dương" in expected


def test_preview_refuses_bad_values_without_side_effects(client):
    too_long = client.post("/api/v1/studio/classic/script-prompt/preview",
                           json={"video_subject": "x", "video_script_prompt": "a" * (llm.MAX_SCRIPT_PROMPT_LENGTH + 1)})
    assert too_long.status_code == 422
    bad_count = client.post("/api/v1/studio/classic/script-prompt/preview",
                            json={"video_subject": "x", "paragraph_number": 99})
    assert bad_count.status_code == 422


def test_narration_consents_route_returns_the_signature_to_send_back(client, monkeypatch):
    from app.services import useapi_audio_billing

    monkeypatch.setattr(useapi_audio_billing, "voice_requires_confirmation", lambda voice: True)
    body = {"text": "Xin chào", "sample": False, "voice_name": "useapi-kling:demo"}
    response = client.post("/api/v1/studio/classic/narration/consents", json=body)
    assert response.status_code == 200
    items = response.json()
    assert items and items[0]["flag"] == "useapi_voice" and len(items[0]["signature"]) == 64
