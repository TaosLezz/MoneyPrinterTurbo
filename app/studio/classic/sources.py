"""Per-source options for the classic page: material models, TTS servers, publish settings.

Streamlit-free. Values mirror the old panels (webui/features/material/video_providers.py,
webui/features/audio/*, webui/settings/publish.py). Nothing here reads a secret value.
"""

from __future__ import annotations

import importlib
from typing import Any, Callable

from app.providers.tts.registry import TTSProviderSpec
from app.studio.classic.models import FieldOut, OptionOut

# Model selectors the old material panel renders: provider id -> (service module, config key written).
# The config key is the one `render_*_model_selector` saves with `_set_runtime_config("app", key, model)`.
MODEL_SELECTORS: dict[str, tuple[str, str]] = {
    "infistar": ("app.services.infistar_video", "infistar_video_model"),
    "martllm": ("app.services.martllm_video", "martllm_video_model"),
    "imagineart": ("app.services.imagineart_video", "imagineart_video_model"),
    "studiorouter": ("app.services.studiorouter_video", "studiorouter_video_model"),
    "beatapi": ("app.services.beatapi_video", "beatapi_video_model"),
    "modelflare": ("app.services.modelflare_video", "modelflare_video_model"),
    "pixelrouter": ("app.services.pixelrouter_video", "pixelrouter_video_model"),
}

# Sources that the old page shows without a model selector; the reason is shown in the catalogue.
NO_MODEL_NOTES: dict[str, str] = {
    "pexels": "Nguồn kho video: không có model. Tỷ lệ khung hình và độ dài clip nằm ở mục Video.",
    "pixabay": "Nguồn kho video: không có model. Tỷ lệ khung hình và độ dài clip nằm ở mục Video.",
    "coverr": "Nguồn kho video: không có model. Tỷ lệ khung hình và độ dài clip nằm ở mục Video.",
    "aigei": "Nguồn kho video: không có model. Tỷ lệ khung hình và độ dài clip nằm ở mục Video.",
    "local": "Dùng clip đã tải lên. Không có tùy chọn riêng.",
}
# Any other source without a model selector on this page: its settings live in Cài đặt.
DEFAULT_NO_MODEL_NOTE = "Không có tùy chọn riêng trên trang này. Cấu hình của dịch vụ nằm trong Cài đặt."


def material_model_field(provider_id: str, t: Callable[[str, str], str]) -> FieldOut | None:
    """The model choice of one video/image source (values the old panel writes to config.app)."""
    found = model_options(provider_id)
    if found is None:
        return None
    config_key, options, default = found
    return FieldOut(
        param=config_key, label=t("Video model", "Mô hình video"),
        help=t("Model used by this service.", "Mô hình dùng cho dịch vụ này."), type="choice",
        options=[OptionOut(value=value, label=label) for value, label in options], default=default,
    )


def _model_label(key: str, value: Any) -> str:
    if isinstance(value, dict):
        return str(value.get("label") or key)
    return str(getattr(value, "label", "") or key)


def model_options(provider_id: str) -> tuple[str, list[tuple[str, str]], str] | None:
    """Return (config key, [(model id, label)], default) for a source with a model selector."""
    selector = MODEL_SELECTORS.get(provider_id)
    if selector is None:
        return None
    module_path, config_key = selector
    module = importlib.import_module(module_path)
    models = getattr(module, "MODELS")
    options = [(key, _model_label(key, value)) for key, value in models.items()]
    return config_key, options, str(module.DEFAULT_MODEL)


def tts_fields(spec: TTSProviderSpec, t: Callable[[str, str], str]) -> list[FieldOut]:
    """Fields the old audio panel shows for one TTS server: model choice and speaking speed."""
    fields: list[FieldOut] = []
    if spec.model_field or spec.model_choices:
        param = spec.model_field[1] if spec.model_field else "model_id"
        options = [OptionOut(value=m, label=m) for m in spec.model_choices]
        fields.append(FieldOut(
            param=param, label=t("Model", "Mô hình"),
            help=t("Model used by this voice service.", "Mô hình giọng đọc của dịch vụ."),
            type="choice" if options else "text", options=options, default=spec.default_model,
        ))
    if not spec.speed_help:
        fields.append(FieldOut(
            param="voice_rate", label=t("Voice speed", "Tốc độ đọc"), type="slider",
            default=1.0, min=0.5, max=2.0, step=0.05, advanced=True,
        ))
    return fields


def publish_fields(t: Callable[[str, str], str]) -> list[FieldOut]:
    """Upload-Post options (webui/settings/publish.py). The API key and username are never listed here."""
    platform_options = [OptionOut(value="tiktok", label="TikTok"), OptionOut(value="instagram", label="Instagram"),
                        OptionOut(value="youtube", label="YouTube Shorts")]
    youtube = {"upload_post_platforms": ["youtube"]}
    return [
        FieldOut(param="upload_post_auto_upload", label=t("Upload automatically", "Tự động đăng"),
                 type="switch", default=False),
        FieldOut(param="upload_post_platforms", label=t("Platforms", "Nền tảng"), type="multichoice",
                 options=platform_options, default=["tiktok", "instagram"]),
        FieldOut(param="upload_post_youtube_privacy_status", label=t("YouTube privacy", "Quyền riêng tư YouTube"),
                 type="choice", default="public", visible_when=youtube, options=[
                     OptionOut(value="public", label=t("Public", "Công khai")),
                     OptionOut(value="private", label=t("Private", "Riêng tư")),
                     OptionOut(value="unlisted", label=t("Unlisted", "Không công khai trong danh sách")),
                 ]),
        FieldOut(param="upload_post_youtube_made_for_kids", label=t("YouTube audience", "Đối tượng YouTube"),
                 type="choice", default=False, visible_when=youtube, options=[
                     OptionOut(value=False, label=t("Not made for kids", "Không dành cho trẻ em")),
                     OptionOut(value=True, label=t("Made for kids", "Dành cho trẻ em")),
                 ]),
    ]
