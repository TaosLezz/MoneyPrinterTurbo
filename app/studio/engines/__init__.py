"""Built-in job sources. Importing this package registers them with ``app.studio.jobs``.

One source per engine name. Services that own a richer adapter (``SOURCE`` in their module)
are registered from there; everything else uses the generic background source.
Add an engine: see docs/migration/API_CONTRACT.md, section "Add a job type".
"""

from app.studio.engines import classic, creative, vietnamese  # noqa: F401
from app.studio.engines.background import register_background
from app.studio.jobs import register

# Cartoon services with their own adapter (one source per engine name).
_OWN_SOURCES = {
    "app.studio.cartoons.sitcom": "sitcom",
    "app.studio.cartoons.product": "product-ad",
}
for _module_name in _OWN_SOURCES:
    try:
        import importlib

        register(importlib.import_module(_module_name).SOURCE)
    except Exception:  # a broken optional service must not hide the other engines
        from loguru import logger

        logger.exception(f"job source left out: {_module_name}")

# Generic background engines started through app.studio.background.start(engine, ...).
for _name, _label in (
    ("local-series", "Phim nhiều tập"),
    ("anime", "Hoạt hình"),
    ("sample-analysis", "Phân tích video mẫu"),
    ("voice-preview", "Nghe thử giọng"),
    ("voice-clone", "Tạo giọng"),
    ("trends", "Xu hướng"),
):
    register_background(_name, _label)
