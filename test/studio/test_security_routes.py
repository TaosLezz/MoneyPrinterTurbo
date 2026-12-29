"""Route-level proofs for the security review round 2 (docs/migration/SECURITY_REVIEW.md).

Offline: the full app runs in-process with an isolated MPT_HOME; every request that is
expected to be refused is refused before its handler runs, so nothing is executed.
"""

import re

import pytest
from fastapi.testclient import TestClient

from app.asgi import app

METHODS_MUT = ("post", "put", "patch", "delete")
TOKEN = "fake-launch-token-0123456789"


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setenv("MPT_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("MPT_CREATIVE_HOME", str(tmp_path / "creative"))
    monkeypatch.setenv("MPT_STUDIO_TOKEN", TOKEN)
    monkeypatch.setenv("MPT_STUDIO", "1")  # as the launcher sets it; the lifespan does not run here
    return TestClient(app, base_url="http://127.0.0.1:8618", raise_server_exceptions=False)


def _routes(methods, prefix=None):
    spec = app.openapi()
    for path, ops in spec["paths"].items():
        if prefix and not path.startswith(prefix):
            continue
        if prefix is None and path.startswith("/api/v1/studio"):
            continue
        for method in ops:
            if method in methods:
                yield method.upper(), re.sub(r"\{[^}]+\}", "x", path), path


def _studio_mutations():
    return list(_routes(METHODS_MUT, prefix="/api/v1/studio"))


def test_walk_finds_the_studio_mutating_routes():
    # Guards the walk itself: an empty list would make the tests below pass for nothing.
    assert len(_studio_mutations()) >= 90


@pytest.mark.parametrize("method,url,path", _studio_mutations())
def test_studio_mutation_refused_from_foreign_origin(api, method, url, path):
    r = api.request(method, url, headers={"Origin": "http://evil.example", "Content-Type": "text/plain"},
                    content=b"{}")
    assert r.status_code == 403, f"{method} {path} accepted a foreign Origin: {r.status_code}"


@pytest.mark.parametrize("method,url,path", _studio_mutations())
def test_studio_mutation_refused_from_foreign_host(api, method, url, path):
    r = api.request(method, url, headers={"Host": "evil.example", "Content-Type": "application/json"},
                    content=b"{}")
    assert r.status_code == 403, f"{method} {path} accepted a foreign Host: {r.status_code}"


@pytest.mark.parametrize("method,url,path", list(_routes(("get",), prefix="/api/v1/studio")))
def test_studio_get_refused_from_foreign_origin(api, method, url, path):
    r = api.get(url, headers={"Origin": "http://evil.example"})
    assert r.status_code == 403, f"GET {path} answered a foreign page: {r.status_code}"


def test_classic_routes_refuse_rebinding_host(api):
    """Every classic route except /ping must answer 403 to a foreign Host (with a matching Origin)."""
    leaked = []
    for method, url, path in list(_routes(("get",))) + list(_routes(METHODS_MUT)):
        if path == "/ping":
            continue
        headers = {"Host": "evil.example:8618", "Origin": "http://evil.example:8618"}
        r = api.request(method, url, headers=headers, content=b"{}" if method != "GET" else None)
        if r.status_code != 403:
            leaked.append(f"{method} {path}={r.status_code}")
    assert not leaked, "reachable from a rebinding host: " + ", ".join(leaked)


def test_studio_mutation_without_token_refused_when_token_configured(api):
    r = api.post("/api/v1/studio/scripts", headers={"Content-Type": "application/json"}, content=b"{}")
    assert r.status_code in (401, 403), f"no token, loopback Host: {r.status_code}"


@pytest.mark.parametrize("secret", [
    "sk" + "-proj-AbCdEfGhIjKlMnOpQrSt1234",
    "sk" + "-ant-api03-AbCdEfGhIjKlMnOp",
    "AIza" + "Sy" + "A-fake_fake_fake_fake_12345",
    "gh" + "p_abcdefghijklmnopqrstuvwxyz0123",
    "xo" + "xb-1234567890-abcdefghij",
    "AK" + "IAABCDEFGHIJKLMNOP",
    "hf" + "_abcdefghijklmnopqrstuvwx",
])
def test_known_key_shapes_are_redacted_in_provider_echo(secret):
    from app.studio.redact import redact

    message = f"Incorrect API key provided: {secret}. Visit https://user:{secret}@api.example.com/v1?key={secret}"
    out = redact(message)
    assert secret not in out
    assert "user:" + secret not in out


def test_redact_hides_home_and_absolute_paths():
    from app.studio.redact import redact

    out = redact("failed at /Users/someone/secret/project/voice.wav and C:\\Users\\someone\\x\\a.mp3")
    assert "someone" not in out


HOSTILE_IDS = ["..%2F..%2Fetc%2Fpasswd", "..%5C..%5Cx", "C:%5Cwindows%5Cwin.ini", "~", "a%3Ab",
               "x%00.mp4", "CON", "%2e%2e", "a::$DATA", "%252e%252e"]


@pytest.mark.parametrize("hostile", HOSTILE_IDS)
def test_hostile_ids_never_500_or_leak_files(api, hostile):
    """Every GET route with an {id} takes hostile path segments: no server error, no file text."""
    for path in (p for p in app.openapi()["paths"] if p.startswith("/api/v1/studio") and "{" in p):
        r = api.get(re.sub(r"\{[^}]+\}", hostile, path))
        assert r.status_code < 500, f"{path} with {hostile!r} -> {r.status_code}"
        assert "root:x:0" not in r.text and "[fonts]" not in r.text, f"file text leaked from {path}"


def test_reads_need_the_token_too_when_the_launcher_made_one(api):
    """A foreign page can load a local address as a picture: no Origin header, loopback Host."""
    assert api.get("/api/v1/studio/projects").status_code == 403
    assert api.get("/api/v1/studio/projects", headers={"x-studio-token": TOKEN}).status_code == 200
    assert api.get("/api/v1/studio/system/health").status_code == 200


def test_an_api_key_client_still_works_without_the_token(api, monkeypatch):
    from app.config import config

    monkeypatch.setitem(config.app, "api_key", "fake-client-key")
    assert api.get("/api/v1/studio/projects", headers={"x-api-key": "fake-client-key"}).status_code == 200
    assert api.get("/api/v1/studio/projects").status_code == 401


def test_classic_routes_outside_of_the_studio_keep_their_rule(api, monkeypatch):
    monkeypatch.delenv("MPT_STUDIO")
    assert api.get("/api/v1/tasks", headers={"Host": "video.example.com"}).status_code == 200
