"""Config keys of the material and image providers that the old settings pages edit.

Each row is one config key: ``(provider_id, config_key, label, type, default, options, placeholder, required)``.
Defaults and option lists come from the provider service modules (no Streamlit there), so a change
in the engine is picked up here. The provider ids are those of ``MATERIAL_PROVIDER_REGISTRY``; the
walk-over test (test/studio/test_settings_walkover.py) fails if the old pages use a key that is
missing here and not listed as excluded.

Streamlit-free and FastAPI-free.
"""

from app.providers.tts.minimax import MINIMAX_TTS_CN_URL, MINIMAX_TTS_GLOBAL_URL
from app.providers.tts.registry import (
    DEFAULT_CHATTERBOX_MODEL,
    DEFAULT_KOKORO_MODEL,
    ELEVENLABS_TTS_DEFAULT_MODEL,
    FISH_AUDIO_DEFAULT_MODEL,
    FISH_AUDIO_MODELS,
    MINIMAX_TTS_DEFAULT_MODEL,
    MINIMAX_TTS_MODELS,
    MIMO_DEFAULT_TTS_MODEL,
)
from app.providers.tts.voxcpm import VOXCPM_DEFAULT_BASE_URL
from app.services import (
    clipcloud,
    infistar_video,
    jalapeno_video,
    metaso_minimax,
    modelflare_video,
    muapi,
    ofox,
    useapi,
    volcengine_seedance,
)

# (provider_id, config_key, label, type, default, options, placeholder, required)
ProviderKey = tuple

_SECRET = "secret"
_URL = "url"
_TEXT = "text"
_MODEL = "model"
_CHOICE = "choice"
_NUMBER = "number"

_VIDEO_RESOLUTIONS_SEEDANCE = tuple(sorted(volcengine_seedance.SUPPORTED_RESOLUTIONS, key=lambda v: int(v[:-1])))
_USEAPI_VIDEO_RESOLUTIONS = tuple(dict.fromkeys(
    value for model in useapi.MODELS for value in useapi.resolution_options(model)
))
_USEAPI_UPSCALES = ("", *dict.fromkeys(
    value for model in useapi.MODELS for value in useapi.upscale_options(model)
))
_CLIPCLOUD_STYLES = ("", *dict.fromkeys(clipcloud.DEFAULT_STYLES.values()))

PROVIDER_KEYS: tuple[ProviderKey, ...] = (
    # Metaso MiniMax H3
    ("metaso_minimax", "metaso_minimax_api_key", "Khóa API", _SECRET, "", (), "", True),
    ("metaso_minimax", "metaso_minimax_base_url", "Địa chỉ API", _URL, metaso_minimax.DEFAULT_BASE_URL, (),
     metaso_minimax.DEFAULT_BASE_URL, False),
    ("metaso_minimax", "metaso_minimax_resolution", "Độ phân giải", _CHOICE, metaso_minimax.DEFAULT_RESOLUTION,
     tuple(sorted(metaso_minimax.SUPPORTED_RESOLUTIONS)), "", False),
    # OfoxAI
    ("ofox", "ofox_api_key", "Khóa API", _SECRET, "", (), "", True),
    ("ofox", "ofox_base_url", "Địa chỉ API", _URL, ofox.DEFAULT_BASE_URL, (), ofox.DEFAULT_BASE_URL, False),
    ("ofox", "ofox_text_to_video_model", "Tên model", _MODEL, ofox.DEFAULT_MODEL_ID, (),
     ofox.DEFAULT_MODEL_ID, False),
    ("ofox", "ofox_provider", "Nhà cung cấp gốc", _CHOICE, ofox.DEFAULT_PROVIDER_TYPE,
     ("byteplus", "volcengine", ""), "", False),
    # Shengsuan Cloud (loomloom)
    ("loomloom", "loomloom_api_token", "Khóa API", _SECRET, "", (), "", True),
    # Volcengine Ark · Seedance
    ("volcengine_seedance", "volcengine_seedance_api_key", "Khóa API", _SECRET, "", (), "", True),
    ("volcengine_seedance", "volcengine_seedance_model", "Tên model", _MODEL,
     volcengine_seedance.DEFAULT_MODEL_ID, (), volcengine_seedance.DEFAULT_MODEL_ID, False),
    ("volcengine_seedance", "volcengine_seedance_base_url", "Địa chỉ API", _URL,
     volcengine_seedance.DEFAULT_BASE_URL, (), volcengine_seedance.DEFAULT_BASE_URL, False),
    # Infistar
    ("infistar", "infistar_video_api_key", "Khóa API", _SECRET, "", (), "", True),
    ("infistar", "infistar_video_base_url", "Địa chỉ API", _URL, infistar_video.DEFAULT_BASE_URL, (),
     infistar_video.DEFAULT_BASE_URL, False),
    # Jalapeno Cloud
    ("jalapeno", "jalapeno_video_api_key", "Khóa API", _SECRET, "", (), "", True),
    ("jalapeno", "jalapeno_video_model", "Tên model", _MODEL, jalapeno_video.DEFAULT_MODEL,
     (jalapeno_video.DEFAULT_MODEL, jalapeno_video.SEEDANCE_MODEL, jalapeno_video.HAPPYWAN_MODEL), "", False),
    ("jalapeno", "jalapeno_video_base_url", "Địa chỉ API", _URL, jalapeno_video.DEFAULT_BASE_URL, (),
     jalapeno_video.DEFAULT_BASE_URL, False),
    ("jalapeno", "jalapeno_video_resolution", "Độ phân giải", _CHOICE, jalapeno_video.DEFAULT_RESOLUTION,
     _VIDEO_RESOLUTIONS_SEEDANCE, "", False),
    # HotAPI, HiAPI, Modelflare, Yir, PixelRouter, MartLLM, ImagineArt, StudioRouter, Loopling, BeatAPI
    ("hiapi", "hiapi_video_api_key", "Khóa API", _SECRET, "", (), "", True),
    ("hotapi", "hotapi_video_api_key", "Khóa API", _SECRET, "", (), "", True),
    ("modelflare", "modelflare_video_api_key", "Khóa API", _SECRET, "", (), "", True),
    ("modelflare", "modelflare_video_base_url", "Địa chỉ API", _URL, modelflare_video.DEFAULT_BASE_URL, (),
     modelflare_video.DEFAULT_BASE_URL, False),
    ("yir", "yir_api_key", "Khóa API", _SECRET, "", (), "", True),
    ("pixelrouter", "pixelrouter_api_key", "Khóa API", _SECRET, "", (), "", True),
    ("martllm", "martllm_api_key", "Khóa API", _SECRET, "", (), "", True),
    ("imagineart", "imagineart_api_key", "Khóa API", _SECRET, "", (), "", True),
    ("studiorouter", "studiorouter_api_key", "Khóa API", _SECRET, "", (), "", True),
    ("loopling", "loopling_api_key", "Khóa API", _SECRET, "", (), "", True),
    ("beatapi", "beatapi_video_api_key", "Khóa API", _SECRET, "", (), "", True),
    # MuAPI
    ("muapi", "muapi_api_key", "Khóa API", _SECRET, "", (), "", True),
    ("muapi", "muapi_base_url", "Địa chỉ API", _URL, muapi.DEFAULT_BASE_URL, (), muapi.DEFAULT_BASE_URL, False),
    ("muapi", "muapi_video_endpoint", "Đường dẫn tạo video", _TEXT, muapi.DEFAULT_ENDPOINT, (),
     muapi.DEFAULT_ENDPOINT, False),
    ("muapi", "muapi_resolution", "Độ phân giải", _TEXT, muapi.DEFAULT_RESOLUTION, (),
     muapi.DEFAULT_RESOLUTION, False),
    # useapi.net (video and image share one token)
    ("useapi", "useapi_api_token", "Mã truy cập useapi.net", _SECRET, "", (), "", True),
    ("useapi", "useapi_video_model", "Tên model", _CHOICE, useapi.DEFAULT_MODEL, tuple(useapi.MODELS),
     useapi.DEFAULT_MODEL, False),
    ("useapi", "useapi_resolution", "Độ phân giải", _CHOICE, "", _USEAPI_VIDEO_RESOLUTIONS, "", False),
    ("useapi", "useapi_upscale", "Nâng cấp độ phân giải", _CHOICE, "", _USEAPI_UPSCALES, "", False),
    ("useapi_image", "useapi_image_model", "Tên model", _CHOICE, useapi.DEFAULT_IMAGE_MODEL,
     tuple(useapi.IMAGE_MODELS), useapi.DEFAULT_IMAGE_MODEL, False),
    # Aigei
    ("aigei", "aigei_api_key", "Khóa API", _SECRET, "", (), "", True),
    # Sonilo: video-matched background music (not a material source; listed with the sources)
    ("sonilo", "sonilo_api_key", "Khóa API", _SECRET, "", (), "", True),
    ("sonilo", "sonilo_base_url", "Địa chỉ API", _URL, "https://api.sonilo.com", (), "https://api.sonilo.com", False),
    # ClipCloud images
    ("clipcloud_image", "clipcloud_api_key", "Khóa API", _SECRET, "", (), "", True),
    ("clipcloud_image", "clipcloud_style", "Kiểu video", _CHOICE, "", _CLIPCLOUD_STYLES, "", False),
    # OpenAI-compatible image API
    ("openai_image", "openai_image_api_keys", "Khóa API", "secret_list", (), (), "", True),
    ("openai_image", "openai_image_base_url", "Địa chỉ API", _URL, "", (), "", False),
    ("openai_image", "openai_image_model", "Tên model", _MODEL, "", (), "", True),
    ("openai_image", "openai_image_size", "Kích thước ảnh", _TEXT, "", (), "", False),
    ("openai_image", "openai_image_prompt_template", "Mẫu câu lệnh", _TEXT, "", (), "", False),
    # OpenAI Codex images
    ("codex_image", "codex_image_model_name", "Tên model", _MODEL, "", (), "", False),
    ("codex_image", "codex_image_timeout", "Thời gian chờ tối đa (giây)", _NUMBER, 300, (), "300", False),
)

# Text-to-speech keys as full paths (section.key). The TTS registry names the required and credential
# keys; these are the model and endpoint keys the old TTS page also writes.
TTS_KEYS: tuple[ProviderKey, ...] = (
    ("minimax-tts", "minimax_tts.base_url", "Địa chỉ máy chủ MiniMax", _CHOICE, MINIMAX_TTS_GLOBAL_URL,
     (MINIMAX_TTS_GLOBAL_URL, MINIMAX_TTS_CN_URL), "", False),
    ("minimax-tts", "minimax_tts.model_id", "Tên model", _CHOICE, MINIMAX_TTS_DEFAULT_MODEL,
     MINIMAX_TTS_MODELS, MINIMAX_TTS_DEFAULT_MODEL, False),
    ("elevenlabs", "elevenlabs.model_id", "Tên model", _CHOICE, ELEVENLABS_TTS_DEFAULT_MODEL,
     (ELEVENLABS_TTS_DEFAULT_MODEL, "eleven_flash_v2_5", "eleven_v3"), "", False),
    ("fish_audio", "fish_audio.model", "Tên model", _CHOICE, FISH_AUDIO_DEFAULT_MODEL, FISH_AUDIO_MODELS, "", False),
    ("mimo-tts", "app.mimo_tts_model_name", "Tên model", _MODEL, MIMO_DEFAULT_TTS_MODEL, (),
     MIMO_DEFAULT_TTS_MODEL, False),
    ("voxcpm", "voxcpm.base_url", "Địa chỉ API", _URL, VOXCPM_DEFAULT_BASE_URL, (), VOXCPM_DEFAULT_BASE_URL, False),
    ("chatterbox", "chatterbox.model_id", "Tên model", _TEXT, DEFAULT_CHATTERBOX_MODEL, (),
     DEFAULT_CHATTERBOX_MODEL, False),
    ("chatterbox", "chatterbox.api_key", "Khóa API", _SECRET, "", (), "", False),
    ("chatterbox", "chatterbox.voices", "Danh sách giọng", "text_list", ("default-Female",), (), "default-Female", False),
    ("kokoro", "kokoro.api_key", "Khóa API", _SECRET, "", (), "", False),
    ("kokoro", "kokoro.voices", "Danh sách giọng", "text_list", (), (), "", False),
    ("kokoro", "kokoro.model_id", "Tên model", _TEXT, DEFAULT_KOKORO_MODEL, (), DEFAULT_KOKORO_MODEL, False),
)
