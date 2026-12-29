"""Texts of the settings screen, taken from the existing webui/i18n files (no second copy).

A label is the first part of the existing text: ``Khóa API (:red[Bắt Buộc])`` becomes ``Khóa API``.
Missing text falls back to English, then to the given default. Never shows a raw config key.
"""

import json
import re
from functools import lru_cache
from pathlib import Path

_I18N = Path(__file__).resolve().parents[3] / "webui" / "i18n"
_TAG = re.compile(r":\w+\[([^\]]*)\]")
_LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")


@lru_cache(maxsize=32)
def _table(lang: str) -> dict:
    path = _I18N / f"{lang}.json"
    if not path.is_file():
        return {}
    with path.open(encoding="utf-8-sig") as fp:
        return json.load(fp).get("Translation", {})


def clean(text: str) -> str:
    """Drop markdown links, colour tags and help in brackets; keep the name."""
    text = _LINK.sub(r"\1", text)
    text = _TAG.sub(r"\1", text)
    cut = re.search(r"[(\[]", text)
    if cut and cut.start() > 0:
        text = text[: cut.start()]
    return text.replace("**", "").strip()


# Words that keep their own capitals in a sentence: acronyms and brand names.
_KEEP = {
    "api": "API", "url": "URL", "id": "ID", "tts": "TTS", "llm": "LLM", "ai": "AI", "mp3": "MP3",
    "ollama": "Ollama", "openai": "OpenAI", "chatgpt": "ChatGPT", "codex": "Codex", "kimi": "Kimi",
    "azure": "Azure", "google": "Google", "gemini": "Gemini", "elevenlabs": "ElevenLabs",
    "pexels": "Pexels", "pixabay": "Pixabay", "coverr": "Coverr", "kokoro": "Kokoro",
    "minimax": "MiniMax", "fish": "Fish", "audio": "Audio", "edge": "Edge", "microsoft": "Microsoft",
    "cloudflare": "Cloudflare", "chatterbox": "Chatterbox", "siliconflow": "SiliconFlow",
    "volcano": "Volcano", "engine": "Engine", "ark": "Ark", "seedance": "Seedance", "qwen": "Qwen",
    "groq": "Groq", "deepseek": "DeepSeek", "claude": "Claude", "anthropic": "Anthropic",
    "moonshot": "Moonshot", "xiaomi": "Xiaomi", "mimo": "MiMo", "jalapeno": "Jalapeno",
    "wavespeed": "WaveSpeed", "openrouter": "OpenRouter", "ofox": "OfoxAI", "upload-post": "Upload-Post",
    "voxcpm": "VoxCPM", "modelscope": "ModelScope", "cloud": "Cloud", "hiapi": "HiAPI",
}


def sentence(text: str) -> str:
    """Title Case from the old texts → sentence case: first word capital, the rest lower,
    except acronyms and brand names. "Tên Mô Hình" → "Tên mô hình", "Url Cơ Bản" → "URL cơ bản"."""
    out = []
    for i, word in enumerate(text.split(" ")):
        if not word:
            continue
        key = word.lower()
        if key in _KEEP:
            out.append(_KEEP[key])
        elif i == 0:
            out.append(word[:1].upper() + word[1:].lower())
        else:
            out.append(word.lower())
    return " ".join(out)


def label(key: str | None, lang: str, default: str) -> str:
    if not key:
        return default
    for code in (lang, "en"):
        value = _table(code).get(key)
        if value:
            return sentence(clean(value)) or default
    return default
