"""Catalogue of the settings the Studio shows and may change, generated from the provider registries.

Each field is a config key path ``section.key``. Only fields listed here can be read or written
through the API. Anything else in config.toml is preserved untouched and reported by name only.
Provider lists come from ``LLM_PROVIDER_REGISTRY``, ``MATERIAL_PROVIDER_REGISTRY`` and
``TTS_PROVIDER_REGISTRY``; nothing is copied by hand.
"""

from dataclasses import dataclass, field
from typing import Literal

from app.models.llm_provider import LLM_PROVIDER_CATEGORIES, LLM_PROVIDER_REGISTRY
from app.providers.material.registry import MATERIAL_PROVIDER_REGISTRY
from app.providers.tts.registry import DEFAULT_TTS_PROVIDER_ID, TTS_PROVIDER_REGISTRY
from app.services import useapi_music
from app.studio.settings.provider_fields import PROVIDER_KEYS, TTS_KEYS

FieldType = Literal["text", "secret", "secret_list", "number", "switch", "choice", "int_choice", "multi", "url", "model", "text_list"]


@dataclass(frozen=True)
class Field:
    path: str
    label: str
    type: FieldType
    default: object = None
    options: tuple = ()  # str for choice; int for int_choice
    help: str = ""
    required: bool = False
    min: float | None = None
    max: float | None = None
    costs: Literal["none", "may_charge"] = "none"
    sends: str = "none"
    group: str = ""
    # True for keys the UI writes at runtime but config.example.toml does not list.
    runtime_only: bool = False
    # True: null from the screen REMOVES this key from config.toml ("Mặc định (theo ứng dụng)"), as the old page does.
    unset_ok: bool = False
    # Human name of the group (a provider), from its registry entry.
    group_label: str = ""
    # Key of the existing translation text (webui/i18n). The label is resolved per language.
    label_key: str = ""
    group_label_key: str = ""
    # Shown as the placeholder when empty, e.g. the provider's default address or model.
    placeholder: str = ""


@dataclass(frozen=True)
class Section:
    id: str
    title: str
    fields: tuple[Field, ...] = field(default_factory=tuple)


def _llm_fields() -> tuple[Field, ...]:
    out: list[Field] = [
        Field("app.llm_provider", "Nhà cung cấp đang dùng", "choice",
              options=tuple(p.provider_id for p in LLM_PROVIDER_REGISTRY), group="__active__"),
    ]
    for p in LLM_PROVIDER_REGISTRY:
        name = p.default_label
        gl = p.label_key
        if p.show_api_key:
            out.append(Field(f"app.{p.config_key('api_key')}", "Khóa API", "secret",
                             required=p.requires_api_key, group=p.provider_id, group_label=name,
                             group_label_key=gl, label_key="API Key", sends="provider API"))
        if p.service_endpoints and not p.show_base_url:
            out.append(Field(f"app.{p.config_key('base_url')}", "Khu vực", "choice",
                             default=p.effective_default_base_url, group=p.provider_id, group_label=name,
                             options=tuple(e.base_url for e in p.service_endpoints),
                             runtime_only=True))  # the old page writes it too; the example file does not list it
        if p.show_base_url:
            out.append(Field(f"app.{p.config_key('base_url')}", "Địa chỉ API", "url",
                             default=p.effective_default_base_url, group=p.provider_id, group_label=name,
                             group_label_key=gl, label_key="Base Url", required=p.requires_base_url,
                             placeholder=p.effective_default_base_url, sends="provider API"))
        out.append(Field(f"app.{p.config_key('model_name')}", "Tên model", "model",
                         default=p.default_model, group=p.provider_id, group_label=name,
                         group_label_key=gl, label_key="Model Name", required=p.requires_model_name,
                         placeholder=p.default_model))
        for extra in p.extra_fields:
            out.append(Field(f"app.{p.config_key(extra.config_suffix)}", extra.config_suffix.replace("_", " "),
                             "secret" if extra.secret else "text", extra.default_value or None,
                             required=extra.required, group=p.provider_id, group_label=name,
                             group_label_key=gl, label_key=extra.label_key,
                             placeholder=extra.default_value or ""))
    return tuple(out)


_SECRET_LABEL = {"speech_region": "Vùng dịch vụ", "speech_key": "Khóa API", "api_key": "Khóa API",
                 "token": "Mã truy cập", "base_url": "Địa chỉ API", "model_id": "Tên model",
                 "model": "Tên model"}


PROVIDER_LABELS = {"sonilo": "Sonilo (nhạc nền theo video)"}


def _material_fields() -> tuple[Field, ...]:
    """Key lists of the material registry, then each provider's keys (PROVIDER_KEYS, in registry order)."""
    out: list[Field] = []
    for spec in MATERIAL_PROVIDER_REGISTRY:
        if spec.key_list_field:
            out.append(Field(f"app.{spec.key_list_field}", f"Khóa API {spec.default_label}", "secret_list",
                             group=spec.provider_id, group_label=spec.default_label, sends=spec.default_label))
        for pid, key, label, kind, default, options, placeholder, required in PROVIDER_KEYS:
            if pid != spec.provider_id:
                continue
            ftype = kind
            out.append(Field(f"app.{key}", label, ftype, default,
                             options=tuple(str(o) for o in options), group=spec.provider_id,
                             group_label=spec.default_label, required=required,
                             placeholder=str(placeholder or ""), sends=spec.default_label))
        if spec.provider_id == "useapi":
            out.append(Field("app.useapi_music_model", "Mô hình nhạc useapi.net", "choice",
                             useapi_music.DEFAULT_MODEL, options=tuple(useapi_music.MODELS),
                             group=spec.provider_id, group_label=spec.default_label, sends=spec.default_label))
    # Providers of PROVIDER_KEYS that are not in the material registry (Sonilo music).
    known = {spec.provider_id for spec in MATERIAL_PROVIDER_REGISTRY}
    for pid, key, label, kind, default, options, placeholder, required in PROVIDER_KEYS:
        if pid in known:
            continue
        out.append(Field(f"app.{key}", label, kind, default, options=tuple(str(o) for o in options),
                         group=pid, group_label=PROVIDER_LABELS.get(pid, pid), required=required,
                         placeholder=str(placeholder or ""), sends=PROVIDER_LABELS.get(pid, pid)))
    return tuple(out)


def _material_paths() -> set[str]:
    return {f.path for f in _material_fields()}


def _tts_fields(taken: set[str]) -> tuple[Field, ...]:
    """Keys of the TTS registry (required, credential, model) and the endpoint keys of TTS_KEYS."""
    seen: dict[str, Field] = {}

    def add(provider, path, label, kind, default="", options=(), placeholder="", required=False):
        if path in seen or path in taken:
            return
        seen[path] = Field(path, label, kind, default, options=tuple(str(o) for o in options),
                           group=provider.provider_id, group_label=provider.label, required=required,
                           placeholder=str(placeholder or ""), sends=provider.label)

    for p in TTS_PROVIDER_REGISTRY:
        for section, key in (*p.required_fields, *p.credential_fields):
            path = f"{section}.{key}"
            leaf = key.rsplit("_", 1)[-1]
            kind = "secret" if key.endswith(("key", "token")) else ("url" if key.endswith("url") else "text")
            label = _SECRET_LABEL.get(key, _SECRET_LABEL.get(leaf, key.replace("_", " ")))
            add(p, path, label, kind, required=(section, key) in p.required_fields)
        if p.model_field:
            section, key = p.model_field
            if p.model_choices:
                add(p, f"{section}.{key}", "Tên model", "choice", p.default_model, p.model_choices)
            else:
                add(p, f"{section}.{key}", "Tên model", "model", p.default_model)
    provider_by_id = {p.provider_id: p for p in TTS_PROVIDER_REGISTRY}
    # Kling supplies available emotions per speaker. Empty uses the speaker's default.
    add(provider_by_id["useapi-kling"], "app.useapi_kling_tts_emotion", "Cảm xúc giọng Kling", "text")
    for pid, path, label, kind, default, options, placeholder, required in TTS_KEYS:
        add(provider_by_id[pid], path, label, kind, default, options, placeholder, required)
    return tuple(seen.values())


PUBLISH_PLATFORMS = ("tiktok", "instagram", "youtube")
LOG_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR")

CATALOGUE: tuple[Section, ...] = (
    # The old Streamlit UI keeps its own language in ui.language (read at the start of each session).
    # Only vi and en exist in both UIs; the other old locales are chosen in the old UI.
    Section("general", "Chung", (
        Field("ui.language", "Ngôn ngữ giao diện", "choice", "vi", options=("vi", "en"),
              help="Ghi vào cấu hình để giao diện cũ cũng dùng ngôn ngữ này.", runtime_only=True),
        Field("ui.hide_log", "Ẩn nhật ký", "switch", False, runtime_only=True,
              help="Ẩn nhật ký công việc trong Studio và giao diện cũ."),
        Field("ui.tts_server", "Nhà cung cấp giọng đọc mặc định", "choice", DEFAULT_TTS_PROVIDER_ID,
              options=tuple(p.provider_id for p in TTS_PROVIDER_REGISTRY), runtime_only=True,
              help="Nhà cung cấp giọng đọc được chọn khi mở trang giọng đọc."),
    )),
    Section("advanced", "Nâng cao", (
        Field("app.hide_config", "Ẩn bảng cấu hình cơ bản", "switch", False,
              help="Ẩn bảng cấu hình cơ bản trong giao diện cũ."),
        Field("app.api_key", "Khóa bảo vệ API", "secret",
              help="Để trống thì API chạy không cần khóa, như trước đây."),
    )),
    Section("llm", "Nhà cung cấp AI", _llm_fields()),
    Section("material", "Tư liệu hình ảnh và video", _material_fields()),
    Section("tts", "Giọng đọc", _tts_fields({f.path for f in _llm_fields()} | _material_paths())),
    Section("studio", "Mô hình và công cụ", ()),
    Section("publish", "Đăng tải", (
        Field("app.upload_post_enabled", "Bật đăng tải qua Upload-Post", "switch", False,
              help="Cho phép gửi video lên các mạng xã hội qua Upload-Post."),
        Field("app.upload_post_api_key", "Khóa API Upload-Post", "secret", sends="Upload-Post"),
        Field("app.upload_post_username", "Tên hồ sơ Upload-Post", "text", sends="Upload-Post",
              help="Tên người dùng hiển thị trong Upload-Post, không phải email tài khoản."),
        Field("app.upload_post_platforms", "Mạng xã hội", "multi", ["tiktok", "instagram"],
              options=PUBLISH_PLATFORMS, sends="Upload-Post"),
        Field("app.upload_post_youtube_privacy_status", "Quyền riêng tư trên YouTube", "choice", "public",
              options=("public", "private", "unlisted"), help="Chỉ áp dụng khi chọn YouTube."),
        Field("app.upload_post_youtube_made_for_kids", "Video dành cho trẻ em trên YouTube", "switch", False,
              help="Khai báo đúng với nội dung. Chỉ áp dụng khi chọn YouTube."),
        Field("app.upload_post_auto_upload", "Tự đăng sau khi tạo video", "switch", False,
              help="Đăng ra ngoài ngay khi video xong. Chỉ có tác dụng khi đã bật đăng tải."),
    )),
    Section("privacy", "Riêng tư và nhật ký", (
        Field("diagnostics.log_requests", "Ghi nhật ký yêu cầu API", "switch", False,
              help="Ghi lại các yêu cầu API để tìm lỗi. Nhật ký không chứa khóa API."),
        Field("diagnostics.log_level", "Mức nhật ký", "choice", "DEBUG", options=LOG_LEVELS, runtime_only=True,
              help="Có hiệu lực sau khi khởi động lại ứng dụng. Ghi cùng khóa mà giao diện cũ ghi."),
    )),
    Section("performance", "Hiệu năng", (
        Field("app.max_concurrent_tasks", "Số video chạy cùng lúc", "number", 1, min=1, max=8),
        Field("app.material_concurrency", "Số tải tư liệu cùng lúc", "int_choice", 1, options=(1, 2, 4, 6, 8), runtime_only=True,
              help="Nên dùng 1, 2, 4, 6 hoặc 8. Tăng có thể bị nhà cung cấp giới hạn tốc độ."),
        Field("app.video_clip_concurrency", "Số đoạn xử lý cùng lúc", "int_choice", 1, options=(1, 2, 4, 6, 8), runtime_only=True,
              help="Nên dùng 1, 2, 4, 6 hoặc 8. Tăng dùng nhiều CPU và RAM hơn."),
        Field("app.video_codec", "Bộ mã hóa video", "choice", "libx264",
              options=("libx264", "h264_nvenc", "h264_amf", "h264_qsv", "h264_mf", "h264_videotoolbox"), runtime_only=True,
              unset_ok=True,
              help="Bộ mã hóa phần cứng chỉ dùng được nếu máy có. Không hỗ trợ thì tự dùng libx264."),
    )),
)

ALL_FIELDS: tuple[Field, ...] = tuple(f for s in CATALOGUE for f in s.fields)
_BY_PATH = {f.path: f for f in ALL_FIELDS}


def is_top_level(path: str) -> bool:
    """Keys written directly at the top of config.toml (no section), such as ``log_level``."""
    return "." not in path


def find(path: str) -> Field | None:
    return _BY_PATH.get(path)


def all_fields() -> tuple[Field, ...]:
    return ALL_FIELDS


def provider_category(provider_id: str) -> str:
    return LLM_PROVIDER_CATEGORIES.get(provider_id, "")
