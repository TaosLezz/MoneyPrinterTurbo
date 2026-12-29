"""HTTP behaviour of /api/v1/studio/media: Range, validators, HEAD, errors."""


def _video(studio_home, data=b"0123456789"):
    folder = studio_home / "videos" / "t1"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "clip.mp4").write_bytes(data)
    return "/api/v1/studio/media/creative-videos/t1/clip.mp4"


def test_full_get_has_headers(client, studio_home):
    url = _video(studio_home)
    response = client.get(url)
    assert response.status_code == 200
    assert response.content == b"0123456789"
    assert response.headers["content-type"].startswith("video/mp4")
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["accept-ranges"] == "bytes"
    assert response.headers["etag"]
    assert "attachment" not in response.headers["content-disposition"]


def test_range_returns_206(client, studio_home):
    url = _video(studio_home)
    response = client.get(url, headers={"Range": "bytes=2-5"})
    assert response.status_code == 206
    assert response.content == b"2345"
    assert response.headers["content-range"] == "bytes 2-5/10"


def test_unsatisfiable_range_returns_416(client, studio_home):
    url = _video(studio_home)
    response = client.get(url, headers={"Range": "bytes=50-60"})
    assert response.status_code == 416
    assert response.headers["content-range"] == "bytes */10"


def test_head_has_no_body(client, studio_home):
    url = _video(studio_home)
    response = client.head(url)
    assert response.status_code == 200
    assert response.content == b""
    assert response.headers["content-length"] == "10"


def test_etag_and_if_range(client, studio_home):
    url = _video(studio_home)
    etag = client.get(url).headers["etag"]
    assert client.get(url, headers={"If-None-Match": etag}).status_code == 304
    stale = client.get(url, headers={"Range": "bytes=0-1", "If-Range": '"nope"'})
    assert stale.status_code == 200 and len(stale.content) == 10
    fresh = client.get(url, headers={"Range": "bytes=0-1", "If-Range": etag})
    assert fresh.status_code == 206


def test_refused_paths_return_problem(client, studio_home):
    _video(studio_home)
    response = client.get("/api/v1/studio/media/creative-videos/..%2Fsecret.txt")
    assert response.status_code in (400, 404)
    response = client.get("/api/v1/studio/media/creative-videos/t1/.env")
    assert response.status_code == 400
    assert response.json()["data"]["code"] == "media_path_refused"


def test_download_flag_sets_attachment(client, studio_home):
    url = _video(studio_home)
    response = client.get(url + "?download=1")
    assert response.headers["content-disposition"].startswith("attachment;")


def test_system_health(client):
    response = client.get("/api/v1/studio/system/health")
    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True and "version" in body
