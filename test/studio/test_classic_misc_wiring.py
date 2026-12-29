"""C-017 (runtime config lock: a busy config is not waited for), C-062 (BGM upload: stored under a new id, the
browser's file name never becomes a path, nothing left when validation fails). Fakes only, no FFmpeg."""

import io
import threading

from app.config import config
from app.services import bgm


def test_busy_config_is_not_waited_for_and_the_caller_gets_a_snapshot_instead():
    seen = {}
    with config.runtime_config_lock():
        def probe():
            with config.try_runtime_config_lock() as acquired:
                seen["acquired"] = acquired
        thread = threading.Thread(target=probe)
        thread.start()
        thread.join(timeout=5)
    assert seen.get("acquired") is False


def test_free_config_is_acquired_at_once():
    with config.try_runtime_config_lock() as acquired:
        assert acquired is True


def test_bgm_upload_is_stored_under_a_new_id_not_the_browser_name(monkeypatch, tmp_path):
    monkeypatch.setattr(bgm, "uploaded_bgm_dir", lambda create=True: str(tmp_path))
    monkeypatch.setattr(bgm, "_validate_audio", lambda path, timeout_seconds=30: None)
    stored = bgm.save_bgm_upload("../../evil name.mp3", io.BytesIO(b"ID3" + b"0" * 64))
    assert "/" not in stored and ".." not in stored and "evil" not in stored
    assert stored.endswith(".mp3")
    assert (tmp_path / stored).read_bytes().startswith(b"ID3")


def test_bgm_upload_that_fails_validation_leaves_no_file(monkeypatch, tmp_path):
    monkeypatch.setattr(bgm, "uploaded_bgm_dir", lambda create=True: str(tmp_path))

    def broken(path, timeout_seconds=30):
        raise bgm.BgmUploadError("uploaded file must contain a decodable audio stream")

    monkeypatch.setattr(bgm, "_validate_audio", broken)
    try:
        bgm.save_bgm_upload("song.mp3", io.BytesIO(b"not audio"))
    except bgm.BgmUploadError:
        pass  # a refused file is reported as an upload error, never kept
    assert [p.name for p in tmp_path.iterdir()] == []
