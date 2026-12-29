"""Clip lengths of the classic page: up to 30 s where a source has them; the public REST request stays at 15 s."""

import pytest
from pydantic import ValidationError

from app.models.schema import TaskVideoRequest
from app.studio.classic import admission
from app.studio.classic.models import ClassicVideoRequest


def test_public_rest_request_still_refuses_above_15_seconds():
    with pytest.raises(ValidationError):
        TaskVideoRequest(video_subject="x", video_clip_duration=16)


def test_classic_request_accepts_up_to_30_and_refuses_31():
    assert ClassicVideoRequest(video_subject="x", video_clip_duration=30).video_clip_duration == 30
    with pytest.raises(ValidationError):
        ClassicVideoRequest(video_subject="x", video_clip_duration=31)


def test_useapi_kling_offers_long_clips_and_a_generic_source_does_not():
    useapi_options = admission._clip_options("useapi")
    assert max(useapi_options) >= 16
    assert max(admission._clip_options("pexels")) <= 10


def test_source_offers_only_its_own_lengths():
    options = admission._clip_options("pexels")
    assert 16 not in options and 5 in options
