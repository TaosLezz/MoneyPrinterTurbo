"""Free connection checks of the music services (fakes only; no network, no credits)."""

import pytest

from app.services import elevenlabs_music, sonilo, useapi_music
from app.studio.errors import StudioError
from app.studio.settings import music_checks

FAKE_KEY = "fake-key-0123456789"


def test_sonilo_without_key_makes_no_call(monkeypatch):
    monkeypatch.setattr(sonilo, "get_api_key", lambda: "")
    monkeypatch.setattr(sonilo, "test_connection", lambda: pytest.fail("must not call"))
    r = music_checks.run("sonilo")
    assert r.ok is False and "Nhập khóa" in r.message


def test_sonilo_success_and_failure_keep_the_key_out_of_the_text(monkeypatch):
    monkeypatch.setattr(sonilo, "get_api_key", lambda: FAKE_KEY)
    monkeypatch.setattr(sonilo, "test_connection", lambda: {"services": []})
    ok = music_checks.run("sonilo")
    assert ok.ok is True and ok.message == "Kết nối Sonilo thành công."

    def boom():
        raise sonilo.SoniloError(f"failed with {FAKE_KEY}")

    monkeypatch.setattr(sonilo, "test_connection", boom)
    bad = music_checks.run("sonilo")
    assert bad.ok is False and FAKE_KEY not in bad.message and "Không kết nối" in bad.message


def test_elevenlabs_free_plan_is_explained_not_raised(monkeypatch):
    monkeypatch.setattr(elevenlabs_music, "get_api_key", lambda: FAKE_KEY)

    def paid():
        raise elevenlabs_music.ElevenLabsPaidPlanRequiredError("paid plan")

    monkeypatch.setattr(elevenlabs_music, "test_connection", paid)
    r = music_checks.run("elevenlabs_music")
    assert r.ok is False and "gói trả phí" in r.message


def test_useapi_counts_accounts_with_no_credits(monkeypatch):
    monkeypatch.setattr(useapi_music, "test_connection", lambda settings=None: 2)
    r = music_checks.run("useapi_music")
    assert r.ok is True and "2 tài khoản" in r.message


def test_unknown_check_is_refused():
    with pytest.raises(StudioError) as err:
        music_checks.run("elevenlabs_paid_music")
    assert err.value.status == 404


def test_no_paid_check_is_offered():
    # Every check here is free by design (old bgm_panel.py). A paid one must be added with a consent step.
    assert set(music_checks.CHECKS) == {"sonilo", "elevenlabs_music", "useapi_music"}
