"""Subtitle fonts: which letters they draw, the automatic choice and the refusal. Uses the fonts of the repository."""

import pytest

from app.config import config
from app.studio.classic import admission, fonts
from app.studio.classic.catalogue import build_catalogue
from app.studio.classic.models import ClassicVideoRequest

VIETNAMESE = "Tại sao giá vàng tăng? Ngân hàng trung ương vẫn mua để dự trữ 😀"
CHINESE = "为什么今天黄金价格上涨"


def test_letters_a_font_cannot_draw():
    # Pillow on Linux shapes text and can build "ẫ" from "â" and a tilde, which this font has: drawable there.
    assert fonts.missing_letters("STHeitiMedium.ttc", VIETNAMESE).replace("ẫ", "") == "ạươểựữ"
    assert fonts.missing_letters("BeVietnamPro-Bold.ttf", VIETNAMESE) == ""  # the emoji does not count
    assert fonts.missing_letters("BeVietnamPro-Bold.ttf", CHINESE) != ""
    assert fonts.missing_letters("../config.toml", VIETNAMESE) == ""


@pytest.mark.parametrize(("text", "language", "font"), [
    (VIETNAMESE, "", "BeVietnamPro-Bold.ttf"),
    ("Gold", "vi-VN", "BeVietnamPro-Bold.ttf"),
    ("Gold", "zh-CN", "STHeitiMedium.ttc"),  # the script will be Chinese although the topic is not
    (CHINESE, "", "STHeitiMedium.ttc"),
])
def test_picked_font_can_draw_the_script(text, language, font):
    assert fonts.pick(text, language) == font


def test_page_default_follows_the_language_and_a_usable_saved_font(monkeypatch):
    monkeypatch.setitem(config.ui, "font_name", "MicrosoftYaHeiBold.ttc")  # the old page saves this one
    assert fonts.default_for("vi") == "BeVietnamPro-Bold.ttf"
    assert fonts.default_for("zh") == "MicrosoftYaHeiBold.ttc"
    monkeypatch.setitem(config.ui, "font_name", "Charm-Bold.ttf")
    assert fonts.default_for("vi") == "Charm-Bold.ttf"
    field = next(f for g in build_catalogue("vi").groups for f in g.fields if f.param == "font_name")
    assert field.default == "Charm-Bold.ttf"


def _problem(**params):
    request = ClassicVideoRequest(video_subject="Vàng", video_script=VIETNAMESE, voice_mode="none", **params)
    return next((p.message for p in admission.check(request).problems if p.field == "font_name"), None)


def test_check_refuses_a_font_without_the_letters_and_names_another():
    message = _problem(font_name="STHeitiMedium.ttc")
    assert "ạ ư ơ" in message and "Be Vietnam Pro" in message
    assert _problem(font_name="BeVietnamPro-Bold.ttf") is None
    assert _problem() is None  # blank: the run picks one
    assert _problem(font_name="STHeitiMedium.ttc", subtitle_enabled=False) is None
