"""Catalogue of the classic creation page: what the form can ask, generated from the registries.

Streamlit-free. Nothing here reads a secret value: readiness is a boolean and a Vietnamese reason.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.studio.classic import fonts
from app.studio.classic.models import FieldOut, FieldType, OptionOut, PaidMode  # noqa: F401
from app.config import config
from app.models.schema import TaskVideoRequest, VideoParams
from app.providers.material.registry import MATERIAL_PROVIDER_REGISTRY
from app.providers.tts.registry import TTS_PROVIDER_REGISTRY
from app.utils import utils
from app.studio.create.languages import SUPPORT_LOCALES
from app.studio.settings.links import settings_link

# Names the old page shows for each script language (its locale list is SUPPORT_LOCALES).
_LANGUAGE_NAMES: dict[str, str] = {
    "ca-ES": "Tiếng Catalan", "zh-CN": "Tiếng Trung (giản thể)", "zh-HK": "Tiếng Trung (Hồng Kông)",
    "zh-TW": "Tiếng Trung (phồn thể)", "de-DE": "Tiếng Đức", "en-US": "Tiếng Anh (Mỹ)",
    "es-ES": "Tiếng Tây Ban Nha", "fr-FR": "Tiếng Pháp", "id-ID": "Tiếng Indonesia", "it-IT": "Tiếng Ý",
    "ru-RU": "Tiếng Nga", "uk-UA": "Tiếng Ukraina", "vi-VN": "Tiếng Việt", "th-TH": "Tiếng Thái",
    "tr-TR": "Tiếng Thổ Nhĩ Kỳ",
}
# Background music sources of the old page (webui/features/audio/bgm_panel.py), in its order.
_BGM_TYPES: tuple[tuple[str, str], ...] = (
    ("", "Không có nhạc"), ("random", "Ngẫu nhiên"), ("preset", "Bài có sẵn"), ("custom", "File của tôi"),
    ("sonilo", "Sonilo"), ("elevenlabs", "ElevenLabs"), ("useapi", "useapi.net"),
)

I18N_DIR = Path(__file__).resolve().parents[3] / "webui" / "i18n"

# Every VideoParams field is either shown in a group or listed here with the reason. The test enforces this.
EXCLUDED_PARAMS: dict[str, str] = {
    "video_materials": "Uploaded clips are sent through the uploads API (separate step), not as form fields.",
    "custom_audio_file": "Own voiceover is an uploaded file (separate step).",
    "video_script_prompt": "Shown in the script group in a later step with the LLM settings.",
    "custom_system_prompt": "Shown in the script group in a later step with the LLM settings.",
    "video_terms": "Keywords are a later step with the script generation flow.",
    "video_subject": "Topic field is owned by the script step of the Studio UI.",
    "video_script": "Script text is owned by the script step of the Studio UI.",
    "paragraph_number": "Script generation option, owned by the script step.",
    "video_music_prompt": "AI music prompt is part of the music group in a later step (needs consent flow).",
    "sonilo_bgm_prompt": "Sonilo prompt is part of the music group in a later step (needs consent flow).",
    "voice_name": "Voice list comes from the shared voice picker (agent 06).",
}

# Sources whose items are still pictures (the old page shows "Image motion" only for them).
STILL_IMAGE_SOURCES = ("local", "openai_image", "codex_image", "useapi_image", "clipcloud_image")

_GROUP_TITLES = {
    "script": "Kịch bản",
    "material": "Nguồn hình ảnh",
    "video": "Video",
    "audio": "Giọng đọc",
    "music": "Nhạc nền",
    "subtitle": "Phụ đề",
    "publish": "Xuất bản",
}


class GroupOut(BaseModel):
    id: str
    label: str
    fields: list[FieldOut]


class SourceOut(BaseModel):
    id: str
    label: str
    group: str
    kind: Literal["stock", "ai_image", "ai_video", "local"]
    ready: bool
    missing: str = ""
    settings_link: str = ""
    paid: PaidMode = "none"
    fields: list[FieldOut] = Field(default_factory=list)
    no_options_note: str = ""
    # Clip lengths per model id ("" when the source has no model choice) and the default for each.
    clip_durations: dict[str, list[int]] = Field(default_factory=dict)
    clip_duration_default: dict[str, int] = Field(default_factory=dict)
    # Aspect ratios each model accepts (only where the service's registry states them).
    aspects: dict[str, list[str]] = Field(default_factory=dict)


class TTSOut(BaseModel):
    id: str
    label: str
    ready: bool
    missing: str = ""
    settings_link: str = ""
    fields: list[FieldOut] = Field(default_factory=list)
    no_options_note: str = ""


class FontOut(BaseModel):
    value: str
    label: str
    url: str = ""  # media URL of the font file: the browser draws the real preview with it


class CatalogueOut(BaseModel):
    lang: str
    groups: list[GroupOut]
    sources: list[SourceOut]
    tts: list[TTSOut]
    fonts: list[FontOut]
    excluded: dict[str, str]


def _translations(lang: str) -> dict[str, str]:
    for code in (lang, "en"):
        path = I18N_DIR / f"{code}.json"
        if path.is_file():
            with path.open(encoding="utf-8") as handle:
                return json.load(handle).get("Translation", {})
    return {}


# The old page writes these Like This. The Studio uses sentence case; the old locale file stays as it is.
_VI_TEXTS = {
    "Random": "Nối ngẫu nhiên (nên dùng)",
    "None": "Không chuyển cảnh",
    "Font": "Phông chữ phụ đề",
    "Position": "Vị trí phụ đề",
    "Bottom": "Dưới (nên dùng)",
    "Model Name": "Tên mô hình",
}


def translator(lang: str):
    """Return ``t(key, fallback)``: the locale string, else English, else the fallback text."""
    primary = _translations(lang) | (_VI_TEXTS if lang == "vi" else {})
    english = _translations("en")

    def t(key: str, fallback: str) -> str:
        return primary.get(key) or english.get(key) or fallback

    return t


def _param_default(name: str) -> Any:
    field = VideoParams.model_fields[name]
    return field.get_default(call_default_factory=True)


def _enum_value(value: Any) -> Any:
    return getattr(value, "value", value)


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _ui_number(key: str, default: float, low: float, high: float, kind=float) -> Any:
    try:
        value = kind(config.ui.get(key, default))
    except (TypeError, ValueError):
        value = kind(default)
    return kind(_clamp(value, low, high))


def _ui_bool(key: str, default: bool) -> bool:
    value = config.ui.get(key, default)
    return value if isinstance(value, bool) else default


def _choice_options(name: str, labels: dict[str, str] | None = None) -> list[OptionOut]:
    values = _enum_options(name)
    labels = labels or {}
    return [OptionOut(value=v, label=labels.get(v, v)) for v in values]


def _enum_options(name: str) -> list[str]:
    annotation = VideoParams.model_fields[name].annotation
    members = getattr(annotation, "__args__", None) or ()
    out: list[str] = []
    for member in members:
        if hasattr(member, "__members__"):
            out.extend(str(_enum_value(m.value)) for m in member)
        elif member is type(None):
            continue
        else:
            out.extend(str(v) for v in getattr(member, "__args__", ()) if v is not None)
    if not out and hasattr(annotation, "__members__"):
        out = [str(m.value) for m in annotation]
    return list(dict.fromkeys(v for v in out if v != "None"))


def _key_ready(key_name: str) -> bool:
    if not key_name:
        return True
    value = config.app.get(key_name)
    if isinstance(value, (list, tuple)):
        return any(str(item).strip() for item in value)
    return bool(str(value or "").strip())


def _paid_modes() -> dict[str, PaidMode]:
    """A provider is paid when the server asks for its explicit charge confirmation."""
    paid: dict[str, PaidMode] = {}
    for name in TaskVideoRequest.model_fields:
        if name.startswith("confirm_") and name.endswith("_charge"):
            paid[name[len("confirm_") : -len("_charge")]] = "may_charge"
    return paid


def _source_kind(group: str) -> Literal["stock", "ai_image", "ai_video", "local"]:
    return {
        "stock_video": "stock",
        "ai_image": "ai_image",
        "ai_video": "ai_video",
        "local": "local",
    }.get(group, "stock")


def _material_ready(t) -> dict[str, tuple[bool, str]]:
    """Real readiness from the provider readiness module (local configuration only, no network)."""
    from webui.settings.provider_readiness import configured_material_providers

    from app.providers.material.registry import VIDEO_SOURCE_GROUPS

    configured = set()
    for providers in configured_material_providers(config.app, VIDEO_SOURCE_GROUPS).values():
        configured.update(providers)
    missing = t("Missing key or settings", "Chưa có khóa API hoặc cấu hình cho dịch vụ này.")
    return {spec.provider_id: (True, "") if spec.group == "local" or spec.provider_id in configured else (False, missing)
            for spec in MATERIAL_PROVIDER_REGISTRY}


def _build_sources(t) -> list[SourceOut]:
    from app.studio.classic import sources

    paid_map = _paid_modes()
    readiness = _material_ready(t)
    out: list[SourceOut] = []
    for spec in MATERIAL_PROVIDER_REGISTRY:
        label = t(spec.label_key, spec.default_label) if spec.label_key else spec.default_label
        ready, missing = readiness[spec.provider_id]
        model = sources.material_model_field(spec.provider_id, t)
        fields = ([model] if model else []) + sources.source_extra_fields(spec.provider_id, t)
        durations = sources.clip_durations(spec.provider_id)
        aspects = sources.model_aspects(spec.provider_id)
        note = "" if fields else sources.NO_MODEL_NOTES.get(spec.provider_id, sources.DEFAULT_NO_MODEL_NOTE)
        out.append(SourceOut(
            id=spec.provider_id,
            label=label,
            group=spec.group,
            kind=_source_kind(spec.group),
            ready=ready,
            missing=missing,
            settings_link="" if ready or spec.group == "local" else settings_link("video", spec.provider_id),
            paid=paid_map.get(spec.provider_id, "none"),
            fields=fields,
            no_options_note=note,
            clip_durations={key: options for key, (options, _) in durations.items()},
            clip_duration_default={key: default for key, (_, default) in durations.items()},
            aspects=aspects,
        ))
    return out


def _tts_ready(spec, t) -> tuple[bool, str]:
    def section(name: str) -> dict:
        value = getattr(config, name, None)
        return value if isinstance(value, dict) else {}

    if spec.required_fields:
        if all(str(section(s).get(k) or "").strip() for s, k in spec.required_fields):
            return True, ""
        return False, t(
            "Missing settings", "Thiếu khóa hoặc thông tin kết nối trong Cài đặt."
        )
    if spec.credential_fields:
        has_config = any(
            str(section(s).get(k) or "").strip() for s, k in spec.credential_fields
        )
        has_env = bool(
            spec.credential_env and os.environ.get(spec.credential_env, "").strip()
        )
        if has_config or has_env:
            return True, ""
        return False, t("Missing key", "Chưa có khóa API trong Cài đặt.")
    return True, ""


def _voxcpm_fields(t) -> list[FieldOut]:
    """VoxCPM reference and prompt audio (upload ids, purpose voice_reference), high fidelity and the prompt text.

    The prompt transcript is written by the person or recognised by POST /classic/voxcpm/transcript (this machine).
    """
    return [
        FieldOut(param="voxcpm_reference_upload", label=t("VoxCPM reference audio", "Mẫu giọng VoxCPM"),
                 help=t("A clip of the voice to copy. wav, mp3, m4a, aac, ogg or flac, up to 20 MB.",
                        "Một đoạn giọng cần sao chép. wav, mp3, m4a, aac, ogg hoặc flac, tối đa 20 MB."),
                 type="file", advanced=True),
        FieldOut(param="voxcpm_high_fidelity", label=t("VoxCPM high fidelity delivery", "Giọng chất lượng cao"),
                 help=t("Uses a prompt clip and its transcript.", "Dùng âm thanh mẫu và lời mẫu của nó."),
                 type="switch", advanced=True, visible_when={"voxcpm_reference_upload": ["*"]}),
        FieldOut(param="voxcpm_separate_prompt", label=t("Separate prompt audio", "Âm thanh mẫu riêng"),
                 help=t("Otherwise the reference clip is the prompt.", "Nếu tắt, mẫu giọng là âm thanh mẫu."),
                 type="switch", advanced=True, visible_when={"voxcpm_high_fidelity": ["true"]}),
        FieldOut(param="voxcpm_prompt_upload", label=t("VoxCPM prompt audio", "Âm thanh mẫu VoxCPM"),
                 type="file", advanced=True, visible_when={"voxcpm_separate_prompt": ["true"]}),
        FieldOut(param="voxcpm_prompt_text", label=t("VoxCPM prompt text", "Lời mẫu VoxCPM"),
                 help=t("What the prompt clip says. Check it before you start.",
                        "Nội dung đoạn âm thanh mẫu. Kiểm tra trước khi bắt đầu."),
                 type="textarea", advanced=True, visible_when={"voxcpm_high_fidelity": ["true"]}),
    ]


def _build_tts(t) -> list[TTSOut]:
    from app.studio.classic import sources

    out = []
    for spec in TTS_PROVIDER_REGISTRY:
        ready, missing = _tts_ready(spec, t)
        fields = sources.tts_fields(spec, t)
        if spec.provider_id == "useapi-kling":
            # Config-only: the emotion list depends on the chosen Kling voice (fetched from useapi.net), so the
            # catalogue only names the saved setting. The old page offers the list per voice.
            fields.append(FieldOut(
                param="useapi_kling_tts_emotion", label=t("Kling voice emotion", "Cảm xúc giọng Kling"),
                type="text", writes="app.useapi_kling_tts_emotion", advanced=True,
                help=t("Empty uses the voice default. The list depends on the voice.",
                       "Để trống để dùng mặc định của giọng. Danh sách cảm xúc tùy theo giọng."),
            ))
        if spec.provider_id == "voxcpm":
            fields.extend(_voxcpm_fields(t))
        out.append(TTSOut(
            id=spec.provider_id, label=spec.label, ready=ready, missing=missing,
            settings_link="" if ready else settings_link("voice", spec.provider_id),
            fields=fields,
            no_options_note="" if fields else t("No options on this page.", "Không có tùy chọn riêng trên trang này."),
        ))
    return out


def _fonts(lang: str) -> list[FontOut]:
    from webui.features.subtitle.font_catalog import discover_fonts, font_choices

    font_dir = utils.font_dir()
    ids = discover_fonts(font_dir)
    font_ids, labels = font_choices(font_dir, ids, lang)
    from app.studio import media

    return [
        FontOut(value=font_id, label=labels[font_id], url=media.media_url("fonts", font_id))
        for font_id in font_ids
    ]


def _music_model_field(t) -> FieldOut:
    """The useapi.net music model. The old page saves it in config (app.useapi_music_model) and the worker reads it
    there, so the screen saves it with PATCH /studio/settings before the start; the check prices from that value."""
    from app.services import useapi_music

    options = [OptionOut(value=value, label=label) for value, label in useapi_music.MODELS.items()]
    return FieldOut(
        param="useapi_music_model", label=t("useapi.net music model", "Mô hình nhạc useapi.net"),
        help=t("The chosen model is saved in Cài đặt and used by the next run.",
               "Mô hình được lưu trong Cài đặt và dùng cho lần chạy tiếp theo."),
        type="choice", options=options, default=useapi_music.DEFAULT_MODEL,
        visible_when={"bgm_type": ["useapi"]}, writes="app.useapi_music_model",
    )


def _field(
    name: str,
    t,
    label: str,
    help_text: str,
    ftype: FieldType,
    *,
    options=None,
    advanced=False,
    default=None,
    lo=None,
    hi=None,
    step=None,
    visible_when=None,
) -> FieldOut:
    return FieldOut(
        param=name,
        label=label,
        help=help_text,
        type=ftype,
        options=options or [],
        default=default if default is not None else _enum_value(_param_default(name)),
        min=lo,
        max=hi,
        step=step,
        advanced=advanced,
        visible_when=visible_when,
    )


def _language_label(code: str, t) -> str:
    return t(f"Language {code}", _LANGUAGE_NAMES.get(code, code))


def _builtin_songs() -> list[OptionOut]:
    """Preset songs the old page offers: the same lister as the background music service."""
    try:
        from app.services import bgm

        paths = bgm.list_builtin_bgm_files()
    except Exception:  # a missing songs folder means no preset list, not a failed catalogue
        paths = []
    return [OptionOut(value=os.path.basename(path), label=os.path.splitext(os.path.basename(path))[0])
            for path in paths]


def build_groups(t, lang: str = "vi") -> list[GroupOut]:
    """Form sections. Defaults are the model defaults, with the saved UI values the old page reads."""
    paragraph_default = _ui_number("paragraph_number", 1, 1, 10, int)
    subtitle_default = _ui_bool("subtitle_enabled", True)
    match_default = bool(config.app.get("match_materials_to_script", False))
    aspect_labels = {
        "16:9": t("Landscape 16:9", "Ngang 16:9"),
        "9:16": t("Portrait 9:16", "Dọc 9:16"),
        "1:1": t("Square 1:1", "Vuông 1:1"),
    }
    concat_labels = {
        "random": t("Random", "Ngẫu nhiên"),
        "sequential": t("In order", "Theo thứ tự"),
    }
    transition_labels = {
        "None": t("No transition", "Không chuyển cảnh")
    }  # value "None" is the enum's None
    subtitle_position_labels = {
        "bottom": t("Bottom", "Dưới"),
        "top": t("Top", "Trên"),
        "center": t("Middle", "Giữa"),
        "two_thirds_bottom": t("2/3 from bottom", "2/3 từ dưới lên"),
        "custom": t("Custom", "Tùy chỉnh"),
    }
    display_labels = {
        "sentence": t("Sentence", "Theo câu"),
        "word_by_word": t("Word by word", "Từng từ"),
    }
    animation_labels = {"none": t("None", "Không"), "pop_spring": t("Pop", "Bật lên")}

    script = GroupOut(
        id="script",
        label=_GROUP_TITLES["script"],
        fields=[
            _field(
                "paragraph_number",
                t,
                t("Number of paragraphs", "Số đoạn"),
                t("How many paragraphs the script has.", "Số đoạn trong kịch bản."),
                "slider",
                default=paragraph_default,
                lo=1,
                hi=10,
                step=1,
            ),
            _field(
                "video_language",
                t,
                t("Script language", "Ngôn ngữ kịch bản"),
                t("Auto detect when empty.", "Để trống để tự nhận diện."),
                "choice",
                options=[OptionOut(value="", label=t("Auto detect", "Tự nhận diện"))]
                + [OptionOut(value=code, label=_language_label(code, t)) for code in SUPPORT_LOCALES],
            ),
        ],
    )
    material = GroupOut(
        id="material",
        label=_GROUP_TITLES["material"],
        fields=[
            _field(
                "video_source",
                t,
                t("Video source", "Nguồn video"),
                t("Where clips come from.", "Nơi lấy clip."),
                "choice",
                options=[
                    OptionOut(value=spec.provider_id, label=spec.default_label)
                    for spec in MATERIAL_PROVIDER_REGISTRY
                ],
            ),
            _field(
                "match_materials_to_script",
                t,
                t("Match clips to script", "Khớp clip với kịch bản"),
                t(
                    "Pick clips that match each paragraph.",
                    "Chọn clip khớp với từng đoạn.",
                ),
                "switch",
                default=match_default,
            ),
        ],
    )
    video = GroupOut(
        id="video",
        label=_GROUP_TITLES["video"],
        fields=[
            _field(
                "video_aspect",
                t,
                t("Aspect ratio", "Tỷ lệ khung hình"),
                "",
                "choice",
                options=[
                    OptionOut(value=v, label=aspect_labels.get(v, v))
                    for v in _enum_options("video_aspect")
                ],
            ),
            _field(
                "video_concat_mode",
                t,
                t("Clip order", "Thứ tự clip"),
                "",
                "choice",
                options=[
                    OptionOut(value=v, label=concat_labels.get(v, v))
                    for v in _enum_options("video_concat_mode")
                ],
            ),
            _field(
                "video_transition_mode",
                t,
                t("Transition", "Chuyển cảnh"),
                "",
                "choice",
                options=[
                    OptionOut(value=v, label=transition_labels.get(v, v))
                    for v in _enum_options("video_transition_mode")
                ],
                advanced=True,
            ),
            _field(
                "video_fit_mode",
                t,
                t("Source frame fit", "Khung hình clip"),
                t("Fill uses the whole frame and crops the edges. Fit keeps the whole clip and adds black bars.",
                  "Lấp đầy cắt mép clip. Vừa khung giữ toàn bộ clip và thêm viền đen."),
                "choice",
                options=[
                    OptionOut(value="cover", label=t("Fill (center crop)", "Lấp đầy (cắt giữa)")),
                    OptionOut(value="contain", label=t("Fit (black bars)", "Vừa khung (viền đen)")),
                ],
                advanced=True,
            ),
            _field(
                "image_motion",
                t,
                t("Image motion", "Chuyển động ảnh"),
                t("Only for still images (AI images, local pictures).", "Chỉ dùng cho ảnh tĩnh (ảnh AI, ảnh tải lên)."),
                "choice",
                options=[
                    OptionOut(value="static", label=t("Static", "Tĩnh")),
                    OptionOut(value="zoom", label=t("Slow zoom", "Zoom chậm")),
                ],
                visible_when={"video_source": list(STILL_IMAGE_SOURCES)},
                advanced=True,
            ),
            _field(
                "video_clip_duration",
                t,
                t("Clip length (seconds)", "Độ dài clip (giây)"),
                "",
                "number",
                lo=1,
                hi=15,
                step=1,
                advanced=True,
            ),
            _field(
                "video_clip_speed",
                t,
                t("Clip speed", "Tốc độ clip"),
                "",
                "slider",
                lo=0.5,
                hi=2.0,
                step=0.05,
                advanced=True,
            ),
            _field(
                "video_count",
                t,
                t("Number of videos", "Số video"),
                "",
                "number",
                lo=1,
                hi=5,
                step=1,
            ),
            _field(
                "n_threads",
                t,
                t("Parallel threads", "Số luồng xử lý"),
                "",
                "number",
                lo=1,
                hi=16,
                step=1,
                advanced=True,
            ),
        ],
    )
    audio = GroupOut(
        id="audio",
        label=_GROUP_TITLES["audio"],
        fields=[
            FieldOut(
                param="voice_mode", label=t("Voiceover mode", "Chế độ lời đọc"), type="choice",
                options=[
                    OptionOut(value="tts", label=t("Automatic voiceover", "Tự tạo lời đọc")),
                    OptionOut(value="upload", label=t("Upload voiceover", "Tải lên lời đọc")),
                    OptionOut(value="none", label=t("No voiceover", "Không có lời đọc")),
                ],
                default="tts", help=t("Upload uses your own voice file; no voiceover makes a silent narration.",
                                      "Tải lên dùng tệp giọng của bạn; không lời đọc thì không có giọng."),
            ),
            _field(
                "voice_volume",
                t,
                t("Voice volume", "Âm lượng giọng đọc"),
                "",
                "slider",
                lo=0,
                hi=3,
                step=0.05,
            ),
            _field(
                "voice_rate",
                t,
                t("Voice speed", "Tốc độ đọc"),
                "",
                "slider",
                lo=0.5,
                hi=2.0,
                step=0.05,
                advanced=True,
            ),
        ],
    )
    music = GroupOut(
        id="music",
        label=_GROUP_TITLES["music"],
        fields=[
            _field(
                "bgm_type",
                t,
                t("Background music", "Nhạc nền"),
                "",
                "choice",
                options=[OptionOut(value=v, label=t(f"Music {v or 'none'}", label)) for v, label in _BGM_TYPES],
            ),
            _field(
                "bgm_volume",
                t,
                t("Music volume", "Âm lượng nhạc"),
                "",
                "slider",
                lo=0,
                hi=1,
                step=0.05,
            ),
            _field(
                "bgm_file",
                t,
                t("Music file", "File nhạc"),
                "",
                "file",
                visible_when={"bgm_type": ["custom"]},
                advanced=True,
            ),
            FieldOut(
                param="preset_song", label=t("Preset song", "Bài có sẵn"), type="choice",
                help=t("Built-in song the video uses.", "Bài nhạc có sẵn của ứng dụng."),
                options=_builtin_songs(), visible_when={"bgm_type": ["preset"]}, writes="ui.preset_song",
            ),
            _field(
                "sonilo_bgm_prompt",
                t,
                t("Music description (Sonilo)", "Mô tả nhạc (Sonilo)"),
                t("Describe the music to create.", "Mô tả nhạc cần tạo."),
                "textarea",
                visible_when={"bgm_type": ["sonilo"]},
            ),
            _field(
                "video_music_prompt",
                t,
                t("Music description", "Mô tả nhạc"),
                t("Describe the music to create.", "Mô tả nhạc cần tạo."),
                "textarea",
                visible_when={"bgm_type": ["useapi", "elevenlabs"]},
            ),
            _music_model_field(t),
        ],
    )
    subtitle = GroupOut(
        id="subtitle",
        label=_GROUP_TITLES["subtitle"],
        fields=[
            _field(
                "subtitle_enabled",
                t,
                t("Show subtitles", "Hiện phụ đề"),
                "",
                "switch",
                default=subtitle_default,
            ),
            _field(
                "subtitle_position",
                t,
                t("Position", "Vị trí"),
                "",
                "choice",
                options=[
                    OptionOut(value=v, label=subtitle_position_labels.get(v, v))
                    for v in ("bottom", "top", "center", "two_thirds_bottom", "custom")
                ],
                visible_when={"subtitle_enabled": ["True"]},
            ),
            _field(
                "custom_position",
                t,
                t("Custom height (%)", "Vị trí tùy chỉnh (%)"),
                "",
                "slider",
                lo=0,
                hi=100,
                step=1,
                advanced=True,
                visible_when={"subtitle_position": ["custom"]},
            ),
            _field(
                "font_name",
                t,
                t("Font", "Phông chữ"),
                "",
                "font",
                default=fonts.default_for(lang) or None,
                visible_when={"subtitle_enabled": ["True"]},
            ),
            _field(
                "font_size",
                t,
                t("Font size", "Cỡ chữ"),
                "",
                "number",
                lo=1,
                hi=200,
                step=1,
                advanced=True,
            ),
            _field(
                "text_fore_color",
                t,
                t("Text colour", "Màu chữ"),
                "",
                "color",
                advanced=True,
            ),
            _field(
                "stroke_color",
                t,
                t("Outline colour", "Màu viền"),
                "",
                "color",
                advanced=True,
            ),
            _field(
                "stroke_width",
                t,
                t("Outline width", "Độ dày viền"),
                "",
                "slider",
                lo=0,
                hi=10,
                step=0.5,
                advanced=True,
            ),
            _field(
                "subtitle_display_mode",
                t,
                t("Display", "Hiển thị"),
                "",
                "choice",
                options=[
                    OptionOut(value=v, label=display_labels.get(v, v))
                    for v in ("sentence", "word_by_word")
                ],
                advanced=True,
            ),
            _field(
                "subtitle_animation",
                t,
                t("Animation", "Hiệu ứng"),
                "",
                "choice",
                options=[
                    OptionOut(value=v, label=animation_labels.get(v, v))
                    for v in ("none", "pop_spring")
                ],
                advanced=True,
            ),
            _field(
                "text_background_color",
                t,
                t("Background colour", "Màu nền chữ"),
                "",
                "color",
                advanced=True,
            ),
            _field(
                "rounded_subtitle_background",
                t,
                t("Rounded background", "Nền bo tròn"),
                "",
                "switch",
                advanced=True,
            ),
        ],
    )
    from app.studio.classic import sources

    publish = GroupOut(id="publish", label=_GROUP_TITLES["publish"], fields=sources.publish_fields(t))
    return [script, material, video, audio, music, subtitle, publish]


def build_catalogue(lang: str = "vi") -> CatalogueOut:
    t = translator(lang)
    groups = build_groups(t, lang)
    return CatalogueOut(
        lang=lang,
        groups=groups,
        sources=_build_sources(t),
        tts=_build_tts(t),
        fonts=_fonts(lang),
        excluded=dict(EXCLUDED_PARAMS),
    )
