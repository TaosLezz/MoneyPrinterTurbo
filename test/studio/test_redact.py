"""Redaction: secrets, credentials, home folder, absolute paths, Vietnamese text, speed."""

import time
from pathlib import Path

import pytest

from app.studio import redact as R


@pytest.fixture(autouse=True)
def _no_config(monkeypatch):
    monkeypatch.setattr(R, "_secret_values", lambda: ())
    yield


def test_known_key_prefixes_are_masked():
    text = ("a sk-proj-abcdefghijklmnop1234 b sk-ant-api03-ABCDEFGHIJKLMN "
            "c AIzaSyD-abcdefghijklmnopqrstuv d ghp_abcdefghijklmnopqrstu1234 "
            "e xoxb-1234567890-abcdefgh f AKIAABCDEFGHIJKLMNOP g hf_abcdefghijklmnopqrstuv")
    out = R.redact(text)
    for fragment in ("sk-proj", "sk-ant", "AIza", "ghp_", "xoxb", "AKIA", "hf_abc"):
        assert fragment not in out
    assert out.count(R.MASK) >= 7


def test_configured_secret_values_are_removed(monkeypatch):
    monkeypatch.setattr(R, "_secret_values", lambda: ("hunter2-very-secret",))
    assert "hunter2" not in R.redact("login with hunter2-very-secret now")


def test_authorization_headers_and_bearer():
    out = R.redact("Authorization: Bearer abc.def.ghi-123456\nX-Api-Key: zzzz1234567")
    assert "abc.def" not in out and "zzzz1234567" not in out
    assert "Authorization:" in out and "X-Api-Key" in out
    assert "Bearer ***" in R.redact("header Bearer abcdefgh12345678 sent")


def test_url_credentials_and_token_query_are_removed():
    out = R.redact("GET https://user:pa55word@example.com/x?token=tok123&page=2")
    assert "pa55word" not in out and "tok123" not in out
    assert "example.com/x" in out and "page=2" in out
    assert "user" not in out.split("@")[0]


def test_home_directory_becomes_tilde():
    home = str(Path.home())
    out = R.redact(f"opened {home}/work/file.txt done")
    assert home not in out
    assert "~/work/file.txt" in out


def test_posix_absolute_paths_shortened_to_name():
    out = R.redact("failed reading /opt/data/storage/vn/outputs/Video-1.mp4 at once")
    assert "/opt/data" not in out
    assert "Video-1.mp4" in out


def test_windows_paths_shortened_to_name():
    out = R.redact(r"lỗi tại D:\Kho video\Chào bạn.mp4 và C:/Users/An/x/y.wav")
    assert "D:\\" not in out and "C:/" not in out
    assert "Chào bạn.mp4" in out and "y.wav" in out
    assert "Kho video" not in out


def test_unc_path_shortened():
    out = R.redact(r"share \\server\share\folder\clip.mp4 ok")
    assert "server" not in out and "clip.mp4" in out


def test_vietnamese_text_and_plain_slashes_untouched():
    text = "Tạo video về 'đồng hồ' cho người dùng; đúng/sai, và/hoặc 1/2 nhé."
    assert R.redact(text) == text


def test_urls_keep_host_without_leaking_path_prefix_secrets():
    out = R.redact("see https://cdn.example.com/a/b/c.png")
    assert "https://cdn.example.com" in out


def test_empty_and_none_like_inputs():
    assert R.redact("") == ""


def test_large_log_is_fast():
    line = "2026-12-29 INFO bước 3 /opt/app/x/y.log sk-abcdefghijklmnop1234 Tạo video đẹp\n"
    text = line * (1024 * 1024 // len(line) + 1)
    started = time.perf_counter()
    out = R.redact(text)
    elapsed = time.perf_counter() - started
    assert "abcdefghijklmnop" not in out
    assert elapsed < 3.0, elapsed
