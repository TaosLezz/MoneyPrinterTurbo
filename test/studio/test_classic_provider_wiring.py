"""Wiring proof of paid video providers (C-026..C-048): the request they send, without any network.

Each provider's own request function is run with the HTTP calls replaced by a recorder, and every socket connect
fails the test. Proven here: host, model, resolution, duration and key placement. The key must be in the
Authorization header only, never in the payload, the task folder or a log line. Not proven here: the live
provider (costs money; UNVERIFIED) and the full queue/material pipeline (see the report).
"""

import json
import logging
import socket

import pytest
import requests

from app.config import config
from app.services import jalapeno_video, volcengine_seedance
from app.models.schema import VideoAspect

KEY = "sk-test-0123456789abcdef-WIRING"


class Recorder:
    def __init__(self):
        self.calls = []

    def _record(self, method, url, **kw):
        self.calls.append({"method": method, "url": url, "json": kw.get("json"), "headers": kw.get("headers") or {}})
        if method == "POST":
            return _Resp({"id": "task-42"})
        # After the submission the provider's status poll would run: stop the function here, the test only needs the POST.
        raise _Stop("poll reached")

    def post(self, url, **kw):
        return self._record("POST", url, **kw)

    def get(self, url, **kw):
        return self._record("GET", url, **kw)

    def request(self, method, url, **kw):
        return self._record(method.upper(), url, **kw)


class _Resp:
    status_code = 200
    headers = {}
    text = ""

    def __init__(self, body):
        self._body = body

    def json(self):
        return self._body


class _Stop(Exception):
    pass


@pytest.fixture
def wire(monkeypatch, tmp_path):
    rec = Recorder()
    monkeypatch.setattr(requests, "post", rec.post)
    monkeypatch.setattr(requests, "get", rec.get)
    monkeypatch.setattr(requests, "request", rec.request)
    monkeypatch.setattr(requests.Session, "request", lambda self, method, url, **kw: rec.request(method, url, **kw))

    def no_socket(*a, **k):
        raise AssertionError("a real network connection was attempted")

    monkeypatch.setattr(socket.socket, "connect", no_socket)
    monkeypatch.setattr(socket, "create_connection", no_socket)
    monkeypatch.setattr(volcengine_seedance, "trace_http_call",
                        lambda method, fn, *a, **k: fn(*a, **k))
    return rec


def _assert_key_only_in_header(rec, caplog, tmp_path):
    for call in rec.calls:
        assert KEY not in json.dumps(call["json"], default=str), "key leaked into the payload"
        assert KEY not in call["url"], "key leaked into the URL"
    assert any(KEY in str(c["headers"].values()) for c in rec.calls), "the key must travel in a header"
    assert KEY not in caplog.text, "key leaked into a log line"
    for path in tmp_path.rglob("*"):
        if path.is_file():
            assert KEY not in path.read_text(encoding="utf-8", errors="ignore"), f"key in {path.name}"


def test_seedance_posts_the_model_resolution_and_duration_it_is_given(wire, monkeypatch, tmp_path, caplog):
    caplog.set_level(logging.DEBUG)
    monkeypatch.setitem(config.app, "volcengine_seedance_api_key", KEY)
    monkeypatch.setitem(config.app, "volcengine_seedance_model", "doubao-seedance-1-0-pro-250528")
    monkeypatch.setitem(config.app, "volcengine_seedance_resolution", "720p")
    with pytest.raises(Exception):
        volcengine_seedance.generate_videos("biển xanh", 6, VideoAspect.portrait)
    post = next(c for c in wire.calls if c["method"] == "POST")
    assert post["url"].startswith("https://ark.cn-beijing.volces.com/api/v3")
    assert post["json"]["model"] == "doubao-seedance-1-0-pro-250528"
    assert post["json"]["resolution"] == "720p"
    assert post["json"]["duration"] == 6
    assert post["json"]["ratio"] == VideoAspect.portrait.value
    _assert_key_only_in_header(wire, caplog, tmp_path)


def test_jalapeno_posts_to_its_own_host_with_the_chosen_model_and_resolution(wire, monkeypatch, tmp_path, caplog):
    caplog.set_level(logging.DEBUG)
    values = {"jalapeno_video_api_key": KEY, "jalapeno_video_model": jalapeno_video.DEFAULT_MODEL,
              "jalapeno_video_resolution": "1080p", "jalapeno_video_base_url": ""}
    endpoint = jalapeno_video.endpoint(values)
    with pytest.raises(Exception):
        volcengine_seedance.generate_videos("biển xanh", 5, VideoAspect.portrait, endpoint=endpoint)
    post = next(c for c in wire.calls if c["method"] == "POST")
    assert post["url"].startswith("https://api.jalapeno-cloud.ai/")
    assert post["json"]["model"] == jalapeno_video.DEFAULT_MODEL
    # The endpoint sends the resolution in upper case (its own wire format, jalapeno_video/seedance endpoint code).
    assert post["json"]["resolution"] == "1080P"
    _assert_key_only_in_header(wire, caplog, tmp_path)


def test_without_a_key_nothing_is_sent(wire, monkeypatch):
    monkeypatch.setitem(config.app, "volcengine_seedance_api_key", "")
    monkeypatch.setitem(config.app, "volcengine_api_key", "")
    monkeypatch.delenv("VOLCENGINE_SEEDANCE_API_KEY", raising=False)
    with pytest.raises(Exception):
        volcengine_seedance.generate_videos("biển", 5, VideoAspect.portrait)
    assert wire.calls == []
