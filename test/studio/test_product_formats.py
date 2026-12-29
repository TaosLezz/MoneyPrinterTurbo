"""Product photos: avif, bmp, jpg, png, webp up to 32 MB, read by the same decoder the ad uses."""

import io

import pytest
from PIL import Image

from app.studio import uploads
from app.studio.cartoons import product
from app.studio.errors import StudioError
from vn import product_ad


@pytest.fixture
def root(tmp_path, monkeypatch):
    monkeypatch.setattr(uploads, "storage_root", lambda: tmp_path / "data")
    return tmp_path


def _image(fmt: str) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (96, 96), (30, 120, 200)).save(buffer, fmt)
    return buffer.getvalue()


@pytest.mark.parametrize("name, fmt", [
    ("san-pham.bmp", "BMP"), ("san-pham.avif", "AVIF"), ("san-pham.webp", "WEBP"),
    ("san-pham.jpg", "JPEG"), ("san-pham.png", "PNG"),
])
def test_product_photo_formats_are_stored_and_decoded(root, name, fmt):
    record = uploads.store("product_photo", name, io.BytesIO(_image(fmt)))
    stored = uploads.resolve_upload(record["id"], "product_photo")
    product_ad.decode(stored.read_bytes())  # the real decoder of the ad, not a stub


def test_product_photo_limit_is_32_mb_and_gif_is_refused(root):
    assert uploads.PURPOSES["product_photo"].limit == 32 * 1024 * 1024
    with pytest.raises(StudioError) as info:
        uploads.store("product_photo", "san-pham.gif", io.BytesIO(b"GIF89a"))
    assert info.value.status == 415


def test_the_product_options_list_the_same_formats_as_the_upload(monkeypatch):
    assert set(product.IMAGE_FORMATS) == {"jpg", "jpeg", "png", "webp", "avif", "bmp"}
    assert uploads.PURPOSES["product_photo"].exts == frozenset(f".{x}" for x in product.IMAGE_FORMATS)
