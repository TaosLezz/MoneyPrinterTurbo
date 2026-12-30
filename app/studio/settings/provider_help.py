"""One sentence and one link per provider: "Lấy khóa ở đâu". Streamlit-free.

LLM providers: the address of their key page from the registry. Material providers: the guide text
of the old page (``webui/i18n``, Vietnamese first, English when a key is missing) with its first link,
or the key page constant of the provider's service module. TTS providers: no link here.
"""

import json
import re
from functools import lru_cache
from pathlib import Path


_I18N = Path(__file__).resolve().parents[3] / "webui" / "i18n"
_LINK = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)")

# The guide key the old material page shows for each provider (webui/settings/material.py: render_material_guide).
MATERIAL_GUIDE_KEY = {
    "pexels": "Pexels API Key", "pixabay": "Pixabay API Key", "coverr": "Coverr API Key",
    "metaso_minimax": "Metaso MiniMax API Key Help", "loomloom": "Shengsuan Cloud API Key Help",
    "volcengine_seedance": "Volcano Engine Ark API Key Help", "infistar": "Infistar Video Key Help",
    "hiapi": "HiAPI Video Key Help", "hotapi": "HotAPI Video Key Help",
    "jalapeno": "Jalapeno Cloud Video Key Help", "wavespeed": "WaveSpeed AI Video Help",
    "muapi": "MuAPI API Key Help", "useapi": "useapi.net API Token Help",
    "useapi_image": "useapi.net API Token Help", "clipcloud_image": "ClipCloud API Key Help",
    "codex_image": "codex.image.help", "openai_image": "OpenAI Image API Key Help", "ofox": "OFox AI Video Help",
}
# Key pages of the service modules, for providers whose old guide has no link of its own.
KEY_PAGE = {
    "yir": "yir_video", "pixelrouter": "pixelrouter_video", "martllm": "martllm_video",
    "imagineart": "imagineart_video", "loopling": "loopling_video", "studiorouter": "studiorouter_video",
    "beatapi": "beatapi_video", "modelflare": "modelflare_video",
}


@lru_cache(maxsize=4)
def _table(lang: str) -> dict:
    path = _I18N / f"{lang}.json"
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8-sig")).get("Translation", {})


def _text(key: str, lang: str = "vi") -> str:
    """Vietnamese text only for the sentence; English is used for a link when Vietnamese has none."""
    return _table(lang).get(key) or ""


def _plain(text: str) -> tuple[str, str]:
    """(one plain sentence, first link). Colour tags and bold markers are removed."""
    url = ""
    m = _LINK.search(text)
    if m:
        url = m.group(2)
    body = _LINK.sub(r"\1", text)
    body = re.sub(r":\w+\[([^\]]*)\]", r"\1", body).replace("**", "")
    body = re.sub(r"\s*·\s*", " · ", body).strip()
    # One sentence, without the label part: a label such as "Khóa API X (Lấy khóa)" is not a sentence.
    sentence = re.split(r"(?<=[.!?])\s", body, maxsplit=1)[0].strip()
    sentence = re.sub(r"\s*\([^)]*\)", "", sentence).split(" · ")[0].strip()
    if len(sentence.split()) < 6 or sentence.lower().startswith(("khóa api", "api key")):
        sentence = ""
    return sentence, url


def for_provider(section: str, provider_id: str, llm_key_url: str = "") -> tuple[str, str]:
    """(help sentence, key page link) for one provider entry."""
    if section == "llm":
        return "", llm_key_url
    if section != "material":
        return "", ""
    key = MATERIAL_GUIDE_KEY.get(provider_id, "")
    sentence, url = _plain(_text(key)) if key else ("", "")
    if not url and key:
        url = _plain(_text(key, "en"))[1]
    if not url and provider_id in KEY_PAGE:
        import importlib

        module = importlib.import_module(f"app.services.{KEY_PAGE[provider_id]}")
        url = getattr(module, "API_KEY_URL", "")
    if provider_id == "ofox" and not url:
        url = "https://ofox.ai/?utm_source=github&utm_medium=sponsorship&utm_content=moneyprinterturbo"
    return sentence, url


def material_links(provider_id: str) -> dict[str, str]:
    """Extra setup references from the same services as the material panel."""
    if provider_id in KEY_PAGE:
        import importlib

        module = importlib.import_module(f"app.services.{KEY_PAGE[provider_id]}")
        return {"docs": module.DOCS_URL}
    if provider_id == "jalapeno":
        from app.services.jalapeno_video import MODEL_URLS

        return {model: base + path for model, (base, path) in MODEL_URLS.items()}
    if provider_id == "aigei":
        tracking = "utm_source=webui&utm_medium=sponsorship&utm_campaign=moneyprinterturbo"
        return {"assets": f"https://www.aigei.com/?{tracking}&utm_content=asset_library",
                "key": f"https://www.aigei.com/open/console/apikey?{tracking}&utm_content=api_key"}
    return {}
