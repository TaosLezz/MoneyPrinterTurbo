"""Walk-over of the old page: every VideoParams field and every widget key of webui/Main.py + webui/features/**.

A new option that nobody added to the catalogue (or to a reasoned exclusion here) makes these tests fail.
Known gaps are listed with their reason and reported, not hidden.
"""

import ast
from pathlib import Path

from app.models.schema import VideoParams
from app.studio.classic.catalogue import EXCLUDED_PARAMS, build_catalogue

ROOT = Path(__file__).resolve().parents[2]
WEBUI_FILES = [ROOT / "webui" / "Main.py", *sorted((ROOT / "webui" / "features").rglob("*.py"))]
WIDGET_CALLS = {"button", "checkbox", "radio", "selectbox", "slider", "text_input", "text_area", "number_input",
                "toggle", "file_uploader", "color_picker", "multiselect", "date_input", "container", "tabs",
                "download_button", "stable_selectbox", "stable_segmented_control", "date_input", "segmented_control"}

# Classic-form keys: key -> VideoParams field or catalogue param (or the config key the widget writes).
PARAM = {
    "paragraph_number_input": "paragraph_number", "script_language_select": "video_language",
    "video_subject": "video_subject", "video_script": "video_script", "video_terms": "video_terms",
    "video_script_prompt": "video_script_prompt", "custom_system_prompt": "custom_system_prompt",
    "video_clip_duration_select": "video_clip_duration", "video_concat_mode_select": "video_concat_mode",
    "video_transition_mode_select": "video_transition_mode", "video_count_select": "video_count",
    "video_fit_mode_select": "video_fit_mode", "image_motion_select": "image_motion",
    "voice_volume_select": "voice_volume", "voice_rate_select": "voice_rate",
    "bgm_type_select": "bgm_type", "bgm_volume_select": "bgm_volume", "custom_bgm_uploader": "bgm_file",
    "custom_bgm_file_input": "bgm_file", "preset_song_select": "preset_song",
    "elevenlabs_music_prompt_input": "video_music_prompt", "useapi_music_prompt_input": "video_music_prompt",
    "sonilo_bgm_prompt_input": "sonilo_bgm_prompt", "custom_audio_file_uploader": "custom_audio_file",
    "match_materials_to_script": "match_materials_to_script", "subtitle_enabled_checkbox": "subtitle_enabled",
    "subtitle_position_select": "subtitle_position", "custom_position_input": "custom_position",
    "font_color_picker": "text_fore_color", "font_size_slider": "font_size", "stroke_color_picker": "stroke_color",
    "stroke_width_slider": "stroke_width", "subtitle_animation_select": "subtitle_animation",
    "subtitle_display_mode_select": "subtitle_display_mode", "subtitle_background_color_picker": "text_background_color",
    "subtitle_background_enabled_checkbox": "text_background_color",
    "rounded_subtitle_background_checkbox": "rounded_subtitle_background",
    "local_video_materials_uploader": "video_materials", "infistar_video_model_select": "infistar_video_model",
}

# Keys that are on the old page but not in the catalogue. They are reported, and the test lists them.
KNOWN_GAPS = {
    "useapi_music_model_select": "Mô hình nhạc useapi.net: chưa có trong danh mục.",
    "voice_mode_control": "Chế độ giọng (TTS hay file riêng): chưa có trong danh mục.",
    "voxcpm_reference_audio_uploader": "Mẫu giọng VoxCPM: cần trường trong VideoParams và bước chạy; chưa có.",
    "voxcpm_prompt_audio_uploader": "Âm thanh mẫu VoxCPM (chế độ chất lượng cao): cần trường trong VideoParams; chưa có.",
    "transcribe_voxcpm_prompt_audio_button": "Phiên âm âm thanh mẫu VoxCPM: chưa có.",
    "script_generation_backend_select": "Nguồn tạo kịch bản: thuộc bước kịch bản (LLM), chưa có trong danh mục.",
    "aigei_regenerate_chinese_keywords": "Từ khóa tiếng Trung: thuộc bước kịch bản, chưa có trong danh mục.",
}
KNOWN_GAP_PREFIXES: dict[str, str] = {}

# Reasoned exclusions: not a form field of this page (other page, consent, settings, secret, performance, action).
EXCLUDED = {
    "preview_final_script_prompt": "Xem prompt cuối: đã có POST /classic/script-prompt/preview (chỉ đọc).",
    "restore_default_system_prompt": "Khôi phục prompt mặc định: đã có GET /classic/script-prompt/default (chỉ đọc).",
    "auto_generate_script": "Tự viết kịch bản: đã có POST /studio/scripts/generate (job); nút nằm ở bước kịch bản.",
    "auto_generate_terms": "Tự tạo từ khóa: cùng job viết kịch bản (trả về từ khóa); nút nằm ở bước kịch bản.",
    "top_language_code_selector": "Ngôn ngữ giao diện: vỏ ứng dụng, không thuộc form.",
    "video_encoder_select": "Bộ mã hóa: cài đặt hiệu năng trong Cài đặt.",
    "clip_rendering_concurrency_select": "Số luồng dựng clip: cài đặt hiệu năng trong Cài đặt.",
    "material_concurrency_select": "Số luồng tải tư liệu: cài đặt hiệu năng trong Cài đặt.",
    "sonilo_api_key_input": "Khóa API: không bao giờ hiện trong danh mục.",
    "configure_elevenlabs_music": "Nút mở cài đặt nhạc.", "configure_useapi_music": "Nút mở cài đặt nhạc.",
    "test_elevenlabs_music_connection_button": "Kiểm tra kết nối: hành động Cài đặt.",
    "test_sonilo_connection_button": "Kiểm tra kết nối: hành động Cài đặt.",
    "test_useapi_music_connection_button": "Kiểm tra kết nối: hành động Cài đặt.",
    "refresh_elevenlabs_voice_catalog": "Làm mới danh sách giọng: bộ chọn giọng dùng chung.",
    "refresh_aniwaffle_voice_catalog": "Làm mới danh sách giọng: bộ chọn giọng dùng chung.",
    "load_minimax_voices_button": "Tải danh sách giọng: bộ chọn giọng dùng chung.",
    "restore_default_subtitle_settings": "Đặt lại phụ đề: hành động của bước phụ đề.",
    "preview_voice": "Nghe thử giọng: có route riêng (narration).",
    "preview_text": "Nghe thử giọng: có route riêng (narration).",
    "play_voice_button": "Nghe thử giọng: có route riêng (narration).",
    "generate_full_voiceover_preview_button": "Nghe thử giọng: có route riêng (narration).",
    "voice_reference": "Hồ sơ giọng: trang Giọng.", "voice_source": "Hồ sơ giọng: trang Giọng.",
    "generate_video_button": "Nút tạo video: hành động của trang.",
    "generation_status": "Khối trạng thái: hiển thị, không nhập liệu.",
    "task_manager_entry": "Khối quản lý tác vụ: hiển thị.", "task_manager_status_tabs": "Tab quản lý tác vụ: hiển thị.",
    "open_desktop_storage": "Mở thư mục trên máy: hành động desktop.",
    "tour_manual": "Hướng dẫn: hành động giao diện.", "open_vn_studio": "Mở Studio Việt: điều hướng.",
    "open_settings_dialog_button": "Mở Cài đặt: điều hướng.",
    "top_bar": "Thanh trên: vỏ ứng dụng.", "top_bar_actions": "Thanh trên: vỏ ứng dụng.",
    "main_settings_grid": "Lưới cài đặt: bố cục.", "advanced_settings_script": "Khối script: bố cục.",
    "close_task_video_preview": "Đóng xem trước tác vụ: hành động của lịch sử.",
    "cancel_task_delete": "Hủy xóa tác vụ: lịch sử.", "confirm_task_delete": "Xác nhận xóa tác vụ: lịch sử.",
    "cancel_task_restore": "Hủy khôi phục: lịch sử.", "confirm_task_restore": "Xác nhận khôi phục: lịch sử.",
    "cancel_invalid_task_restore": "Hủy khôi phục: lịch sử.",
}
# Paid consents travel through /check (consent ids), not as widget values.
CONSENT_SUFFIX = "_confirm_charge"
# Keys of other pages of the app, by prefix (the owner of each page is named in the reason).
OTHER_PAGE_PREFIXES = {
    "anime_": "Trang anime.", "creative_": "Trang phim sáng tạo.", "blade_": "Trang tham chiếu.",
    "duel_": "Trang tham chiếu.", "ref_": "Trang tham chiếu.", "lib_keep_": "Thư viện.",
    "vn_": "Studio Việt.", "studio_": "Studio Việt.", "product_": "Trang quảng cáo sản phẩm.",
    "series_history": "Lịch sử loạt phim.", "cancel_": "Lịch sử tác vụ.", "confirm_task_": "Lịch sử tác vụ.",
    "load_": "Bộ chọn giọng dùng chung.", "refresh_": "Bộ chọn giọng dùng chung.",
    "creative_model_": "Trang phim sáng tạo.",
    # LoomLoom video source: its own panel on /create/sources with the API /studio/loomloom/* (quote, consent, runs).
    "loomloom_": "Panel LoomLoom (model, số cảnh, báo giá, xác nhận): /create/sources + /studio/loomloom/*.",
}


def discovered_keys() -> dict[str, set[str]]:
    """Every literal widget key passed to a Streamlit widget call in the old page."""
    found: dict[str, set[str]] = {}
    for path in WEBUI_FILES:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
            if name not in WIDGET_CALLS:
                continue
            for keyword in node.keywords:
                if keyword.arg == "key" and isinstance(keyword.value, ast.Constant) and isinstance(keyword.value.value, str):
                    found.setdefault(keyword.value.value, set()).add(str(path.relative_to(ROOT)))
    return found


def _classify(key: str) -> str:
    if key in PARAM:
        return "param"
    if key in KNOWN_GAPS or any(key.startswith(p) for p in KNOWN_GAP_PREFIXES):
        return "gap"
    if key in EXCLUDED or key.endswith(CONSENT_SUFFIX) or any(key.startswith(p) for p in OTHER_PAGE_PREFIXES):
        return "excluded"
    return "unknown"


def _catalogue_params() -> set[str]:
    catalogue = build_catalogue("vi")
    names = {f.param for g in catalogue.groups for f in g.fields}
    names |= {f.param for s in catalogue.sources for f in s.fields}
    names |= {f.param for t in catalogue.tts for f in t.fields}
    return names


def test_every_videoparams_field_is_in_the_catalogue_or_excluded_with_reason():
    shown = _catalogue_params()
    missing = set(VideoParams.model_fields) - shown - set(EXCLUDED_PARAMS)
    assert not missing, f"VideoParams fields neither shown nor excluded: {sorted(missing)}"
    assert all(reason.strip() for reason in EXCLUDED_PARAMS.values())


def test_every_widget_key_of_the_old_page_is_mapped():
    unknown = sorted(k for k in discovered_keys() if _classify(k) == "unknown")
    assert not unknown, f"widget keys of the old page with no catalogue entry or reason: {unknown}"


def test_mapped_keys_exist_and_reasons_are_written():
    keys = set(discovered_keys())
    stale = sorted((set(PARAM) | set(KNOWN_GAPS) | set(EXCLUDED)) - keys)
    assert not stale, f"mapped keys the old page no longer has: {stale}"
    allowed = set(VideoParams.model_fields) | _catalogue_params() | set(EXCLUDED_PARAMS)
    bad = {k: p for k, p in PARAM.items() if p not in allowed}
    assert not bad, f"keys mapped to a param that is not in VideoParams or the catalogue: {bad}"
    for mapping in (KNOWN_GAPS, EXCLUDED):
        assert all(reason.strip() for reason in mapping.values())


def test_known_gaps_are_reported():
    gaps = sorted(k for k in discovered_keys() if _classify(k) == "gap")
    print("\nKNOWN GAPS (classic page widgets not yet in the catalogue):", gaps)
    assert gaps, "no gaps left: remove this check"
