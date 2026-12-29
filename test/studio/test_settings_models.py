

def test_codex_image_models_come_from_the_codex_catalogue(monkeypatch):
    """C-046: the Codex image model list loads on the material screen (fake catalogue, no network)."""
    from app.services import codex_models
    from app.studio.settings import models

    monkeypatch.setattr(codex_models, "get_catalog", lambda force_refresh=False: codex_models.Catalog(
        models=(codex_models.Model("gpt-5.5", "GPT-5.5"), codex_models.Model("gpt-5.4", "GPT-5.4")),
        fetched_at=0.0))
    out = models.list_media_models("image", "codex_image")
    assert out["supported"] is True and out["models"] == ["gpt-5.4", "gpt-5.5"]


def test_codex_image_models_say_so_when_the_catalogue_fails(monkeypatch):
    from app.services import codex_models
    from app.studio.settings import models

    def fail(force_refresh=False):
        raise codex_models.CatalogError("codex.models.failed")

    monkeypatch.setattr(codex_models, "get_catalog", fail)
    out = models.list_media_models("image", "codex_image")
    assert out["supported"] is False and out["error"] is True and out["reason"]
