"""Error bodies must not echo keys or absolute paths (SECURITY_REVIEW round 2, item 2)."""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.controllers import studio
from app.studio.errors import StudioError

FAKE = "sk" + "-proj-FAKE0123456789ABCDEFGHIJ"


def _client(message, hint=""):
    app = FastAPI()
    app.add_exception_handler(StudioError, studio.error_response)

    @app.get("/boom")
    def boom():
        raise StudioError(422, "provider_echo", message, hint)

    return TestClient(app)


def test_provider_echo_of_a_key_is_redacted_in_the_body():
    r = _client(f"Incorrect API key provided: {FAKE}", f"thử lại với {FAKE}").get("/boom")
    assert FAKE not in r.text


def test_absolute_path_in_the_message_is_shortened():
    r = _client("không đọc được /Users/someone/Movies/a.mp4").get("/boom")
    assert "someone" not in r.text and "a.mp4" in r.text
