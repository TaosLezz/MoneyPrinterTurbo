"""Per-source options for the classic page: material models, TTS servers, publish settings.

Streamlit-free. Values mirror the old panels (webui/features/material/video_providers.py,
webui/features/audio/*, webui/settings/publish.py). Nothing here reads a secret value.
"""

from __future__ import annotations

import importlib
from collections.abc import Mapping
from typing import Any, Callable

from app.config import config
from app.services import metaso_minimax, muapi, useapi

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
    "hiapi": ("app.services.hiapi_video", "hiapi_video_model"),
    "hotapi": ("app.services.hotapi_video", "hotapi_video_model"),
    "loopling": ("app.services.loopling_video", "loopling_video_model"),
    "yir": ("app.services.yir_video", "yir_video_model"),
    "useapi": ("app.services.useapi", "useapi_video_model"),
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

# Clip lengths the old panel offers when the source has no per-model list (webui/features/material/panel.py).
_GENERIC_DURATIONS = tuple(range(2, 11))
_DURATION_DEFAULT_5 = frozenset({"metaso_minimax", "muapi", "useapi"})


def _models(provider_id: str) -> tuple[str, dict, str] | None:
    """(config key, the service's MODELS registry, default model) for a source with a selector."""
    selector = MODEL_SELECTORS.get(provider_id)
    if selector is None:
        return None
    module_path, config_key = selector
    module = importlib.import_module(module_path)
    return config_key, getattr(module, "MODELS"), str(module.DEFAULT_MODEL)


def _profile_value(profile: Any, name: str, default: Any = None) -> Any:
    if isinstance(profile, dict):
        return profile.get(name, default)
    return getattr(profile, name, default)


def model_hint(provider_id: str, value: str) -> str:
    """Plain summary of one model: length and resolution from the service's own registry."""
    found = _models(provider_id)
    if found is None or value not in found[1]:
        return ""
    profile = found[1][value]
    if provider_id == "useapi":
        durations = _profile_value(profile, "durations") or ()
        resolutions = _profile_value(profile, "resolutions") or ()
        parts = [f"{'/'.join(str(d) for d in durations)} giây"] if durations else []
        if resolutions:
            parts.append(str(resolutions[0]))
        return " · ".join(parts)
    seconds = _profile_value(profile, "seconds")
    size = _profile_value(profile, "size") or _profile_value(profile, "resolution")
    parts = [f"{seconds} giây" if seconds else ""]
    parts.append(str(size) if size else "")
    return " · ".join(part for part in parts if part)


def _model_label(key: str, value: Any) -> str:
    if isinstance(value, dict):
        return str(value.get("label") or key)
    return str(getattr(value, "label", "") or key)


def model_options(provider_id: str) -> tuple[str, list[tuple[str, str]], str] | None:
    """Return (config key, [(model id, label)], default) for a source with a model selector."""
    found = _models(provider_id)
    if found is None:
        return None
    config_key, models, default = found
    options = [(key, _model_label(key, value)) for key, value in models.items()]
    return config_key, options, default


def material_model_field(provider_id: str, t: Callable[[str, str], str]) -> FieldOut | None:
    """The model choice of one video/image source (values the old panel writes to config.app)."""
    found = model_options(provider_id)
    if found is None:
        return None
    config_key, options, default = found
    # The default is the person's saved model when the service still offers it (the old panel reads the same key).
    saved = str(config.app.get(config_key, "") or "").strip()
    if saved in dict(options):
        default = saved
    return FieldOut(
        param=config_key, label=t("Video model", "Mô hình video"),
        help=t("Model used by this service.", "Mô hình dùng cho dịch vụ này."), type="choice",
        options=[OptionOut(value=value, label=label, hint=model_hint(provider_id, value))
                 for value, label in options],
        default=default,
    )


def model_aspects(provider_id: str) -> dict[str, list[str]]:
    """Aspect ratios per model. Only the useapi.net registry states them; the others name none."""
    if provider_id != "useapi":
        return {}
    return {key: [str(getattr(aspect, "value", aspect)) for aspect in spec["aspects"]]
            for key, spec in useapi.MODELS.items()}


def _default_for(options: list[int], provider_id: str) -> int:
    wanted = 5 if provider_id in _DURATION_DEFAULT_5 else 3
    return wanted if wanted in options else options[0]


def clip_durations(provider_id: str, settings: Mapping[str, Any] | None = None) -> dict[str, tuple[list[int], int]]:
    """Clip lengths per model value, mirroring the old panel's "Clip Duration" branches.

    The key is the model id; a source without a model selector uses the key "".
    """
    settings = config.app if settings is None else settings
    found = _models(provider_id)
    if found is None:
        if provider_id == "metaso_minimax":
            options = list(range(metaso_minimax.DEFAULT_MIN_DURATION_SECONDS,
                                 metaso_minimax.DEFAULT_MAX_DURATION_SECONDS + 1))
        elif provider_id == "muapi":
            low, high = muapi._duration_bounds(settings)
            options = list(range(low, high + 1))
        else:
            options = list(_GENERIC_DURATIONS)
        return {"": (options, _default_for(options, provider_id))}
    _, models, _ = found
    out: dict[str, tuple[list[int], int]] = {}
    for value, profile in models.items():
        if provider_id == "useapi":
            options = useapi.clip_duration_options(value)
        else:
            options = [int(_profile_value(profile, "seconds", 5))]
        out[value] = (options, _default_for(options, provider_id))
    return out


def useapi_resolution_field(t: Callable[[str, str], str]) -> FieldOut:
    """useapi.net resolution (Kling: quality mode). Only models with resolutions show it."""
    models_with = [key for key, spec in useapi.MODELS.items() if spec.get("resolutions")]
    owner: dict[str, str] = {}
    for key in models_with:
        for value in useapi.MODELS[key]["resolutions"]:
            owner.setdefault(value, key)
    options = [OptionOut(value=v, label=useapi.resolution_label(model, v)) for v, model in owner.items()]
    default_model = useapi.MODELS[useapi.DEFAULT_MODEL]
    default = default_model["resolutions"][0] if default_model.get("resolutions") else None
    return FieldOut(
        param="useapi_resolution", label=t("useapi.net resolution", "Độ phân giải useapi.net"),
        help=t("Only the values the chosen model accepts are sent.", "Chỉ gửi giá trị mà mô hình đã chọn hỗ trợ."),
        type="choice", options=options, default=default,
        visible_when={"useapi_video_model": models_with}, writes="app.useapi_resolution", advanced=True,
    )


def metaso_resolution_field(t: Callable[[str, str], str]) -> FieldOut:
    values = sorted(metaso_minimax.SUPPORTED_RESOLUTIONS, key=lambda v: v != metaso_minimax.DEFAULT_RESOLUTION)
    return FieldOut(
        param="metaso_minimax_resolution", label=t("Resolution", "Độ phân giải"),
        help=t("Resolution changes the price.", "Độ phân giải ảnh hưởng đến giá."), type="choice",
        options=[OptionOut(value=v, label=v) for v in values], default=metaso_minimax.DEFAULT_RESOLUTION,
        writes="app.metaso_minimax_resolution", advanced=True,
    )


def codex_model_field(t: Callable[[str, str], str]) -> FieldOut:
    """Codex image model, from the local model list only (no network here).

    The list is the one the Settings page saved; without it the field names the saved model and says where to load the list.
    """
    from app.services import codex_models

    saved = str(config.app.get("codex_image_model_name", "") or "").strip()
    cached = codex_models._read_cache()
    models = [item.id for item in cached.models] if cached else []
    if saved and saved not in models:
        models.insert(0, saved)
    note = "" if models else t(
        "No model list yet. Load it in Settings, Images.", "Chưa có danh sách mô hình. Tải trong Cài đặt, mục Ảnh.")
    return FieldOut(
        param="codex_image_model_name", label=t("Codex image model", "Mô hình ảnh Codex"),
        help=note or t("Model used for AI images.", "Mô hình dùng để tạo ảnh AI."), type="choice",
        options=[OptionOut(value=m, label=m) for m in models], default=saved or None, writes="app.codex_image_model_name",
    )


def codex_timeout_field(t: Callable[[str, str], str]) -> FieldOut:
    return FieldOut(
        param="codex_image_timeout", label=t("Timeout (seconds)", "Thời gian chờ (giây)"),
        help=t("Stop waiting for an image after this many seconds.", "Dừng chờ ảnh sau số giây này."),
        type="number", default=300, min=1, step=10, advanced=True, writes="app.codex_image_timeout",
    )


def source_extra_fields(provider_id: str, t: Callable[[str, str], str]) -> list[FieldOut]:
    """Config-only options a source shows next to its model (the old panel's own widgets)."""
    if provider_id == "useapi":
        return [useapi_resolution_field(t)]
    if provider_id == "metaso_minimax":
        return [metaso_resolution_field(t)]
    if provider_id == "codex_image":
        return [codex_model_field(t), codex_timeout_field(t)]
    if provider_id == "jalapeno":
        return jalapeno_fields(t)
    return []


def jalapeno_fields(t: Callable[[str, str], str]) -> list[FieldOut]:
    """Jalapeno Cloud model and resolution: saved in Cài đặt (app.jalapeno_video_*), read by the worker.

    The model's shortest clip is stated in the model field's help (the old page shows it as a notice).
    """
    from app.services import jalapeno_video
    from app.services.volcengine_seedance import SUPPORTED_RESOLUTIONS

    models = list(jalapeno_video.MODEL_URLS)
    notes = []
    for model in models:
        low, high = jalapeno_video.duration_bounds(model)
        notes.append(f"{model}: {low}–{high} s")
    return [
        FieldOut(
            param="jalapeno_video_model", label=t("Model Name", "Tên mô hình"), type="choice",
            options=[OptionOut(value=m, label=m) for m in models], default=jalapeno_video.DEFAULT_MODEL,
            help=t("Clip length limits: " + "; ".join(notes) + ". A shorter clip is still trimmed by the editor.",
                   "Độ dài clip: " + "; ".join(notes) + ". Clip ngắn hơn vẫn được cắt theo lựa chọn."),
            writes="app.jalapeno_video_model",
        ),
        FieldOut(
            param="jalapeno_video_resolution", label=t("Resolution", "Độ phân giải"), type="choice",
            options=[OptionOut(value=r, label=r) for r in sorted(SUPPORTED_RESOLUTIONS, key=lambda v: int(v[:-1]))],
            default=jalapeno_video.DEFAULT_RESOLUTION, writes="app.jalapeno_video_resolution",
        ),
    ]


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
