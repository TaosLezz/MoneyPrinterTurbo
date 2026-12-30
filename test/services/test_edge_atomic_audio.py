import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from app.providers.tts import azure


@pytest.fixture(autouse=True)
def waits():
    """Record the pauses between attempts instead of waiting."""
    with patch.object(azure.time, "sleep") as sleep:
        yield sleep


def _narrate(outcomes, folder):
    """Run one narration; each outcome is the audio of an attempt, or the error it raises."""
    attempts = iter(outcomes)

    def stream(_communicate, on_chunk, **_kwargs):
        outcome = next(attempts)
        if isinstance(outcome, Exception):
            raise outcome
        if outcome:
            on_chunk({"type": "audio", "data": outcome})

    submaker = SimpleNamespace(get_srt=lambda: "timing")
    with (
        patch.object(azure, "create_edge_tts_communicate"),
        patch.object(azure.edge_tts, "SubMaker", return_value=submaker),
        patch.object(azure, "stream_edge_tts_chunks", side_effect=stream),
    ):
        return azure.azure_tts_v1("Xin chào", "vi-VN-HoaiMyNeural-Female", 1.0, str(Path(folder) / "voice.mp3"))


def test_edge_waits_longer_after_each_empty_answer(waits, tmp_path):
    empty = azure.edge_tts.exceptions.NoAudioReceived("No audio was received.")
    assert _narrate([empty, b"", b"audio"], tmp_path) is not None
    assert [call.args[0] for call in waits.call_args_list] == [3.0, 8.0]


def test_edge_retries_at_once_after_a_lost_connection(waits, tmp_path):
    assert _narrate([TimeoutError("lost"), b"audio"], tmp_path) is not None
    waits.assert_not_called()


@pytest.mark.parametrize("failure", ["no-audio", "no-timing", "interrupted"])
def test_edge_failure_preserves_previous_narration_and_cleans_staging(failure):
    def stream(_communicate, on_chunk, **_kwargs):
        if failure != "no-audio":
            on_chunk({"type": "audio", "data": b"partial-new-audio"})
        if failure == "interrupted":
            raise TimeoutError("lost stream")

    submaker = SimpleNamespace(get_srt=lambda: "" if failure == "no-timing" else "timing")
    with (
        tempfile.TemporaryDirectory() as temp_dir,
        patch.object(azure, "create_edge_tts_communicate"),
        patch.object(azure.edge_tts, "SubMaker", return_value=submaker),
        patch.object(azure, "stream_edge_tts_chunks", side_effect=stream),
    ):
        target = Path(temp_dir) / "voice.mp3"
        target.write_bytes(b"previous-good-audio")
        assert azure.azure_tts_v1("Hello", "en-US-AriaNeural-Female", 1.0, str(target)) is None
        assert target.read_bytes() == b"previous-good-audio"
        assert sorted(item.name for item in Path(temp_dir).iterdir()) == ["voice.mp3"]


def test_edge_success_replaces_narration_with_matching_submaker():
    submaker = SimpleNamespace(get_srt=lambda: "matching-new-timing")
    def stream(_communicate, on_chunk, **_kwargs):
        on_chunk({"type": "audio", "data": b"complete-new-audio"})
    with (
        tempfile.TemporaryDirectory() as temp_dir,
        patch.object(azure, "create_edge_tts_communicate"),
        patch.object(azure.edge_tts, "SubMaker", return_value=submaker),
        patch.object(azure, "stream_edge_tts_chunks", side_effect=stream),
    ):
        target = Path(temp_dir) / "voice.mp3"
        target.write_bytes(b"previous-good-audio")
        assert azure.azure_tts_v1("Hello", "en-US-AriaNeural-Female", 1.0, str(target)) is submaker
        assert target.read_bytes() == b"complete-new-audio"
        assert sorted(item.name for item in Path(temp_dir).iterdir()) == ["voice.mp3"]
