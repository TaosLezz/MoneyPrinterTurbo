"""One-time ZIP links for library items (SECURITY_REVIEW round 2, item 8). Fake rows and files; no network."""

import io
import time
import zipfile
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.controllers import studio
from app.controllers.studio import library
from app.studio import errors
from app.studio.library import tickets


@pytest.fixture
def client(tmp_path, monkeypatch):
    files = {}
    for name in ("a", "b"):
        p = tmp_path / f"{name}.mp4"
        p.write_bytes(name.encode() * 1000)
        files[f"id-{name}"] = p
    rows = {k: SimpleNamespace(id=k, title=k.upper()) for k in files}

    def require(asset_id):
        if asset_id not in rows:
            raise errors.StudioError(404, "not_found", "không có", "")
        return rows[asset_id]

    monkeypatch.setattr(library.service, "require", require)
    monkeypatch.setattr(library.service, "readable_path", lambda row: files[row.id])
    tickets._tickets.clear()
    app = FastAPI()
    app.add_exception_handler(errors.StudioError, studio.error_response)
    app.include_router(studio.build())
    return TestClient(app, base_url="http://127.0.0.1")


def _issue(client, ids):
    r = client.post("/api/v1/studio/library/archive", json={"ids": ids})
    assert r.status_code == 200, r.text
    return r.json()


def test_link_is_one_time_and_streams_a_zip_of_the_bound_ids(client):
    link = _issue(client, ["id-a"])
    assert link["url"].startswith("/api/v1/studio/library/archive/") and link["expires"] - time.time() <= 61
    r = client.get(link["url"])
    assert r.status_code == 200 and r.headers["content-type"] == "application/zip"
    names = zipfile.ZipFile(io.BytesIO(r.content)).namelist()
    assert names , names
    assert client.get(link["url"]).status_code == 404  # second use


def test_link_bound_to_its_ids(client):
    link = _issue(client, ["id-b"])
    ticket = link["url"].rsplit("/", 1)[1]
    assert tickets.take(ticket) == ["id-b"]  # the ids come from the ticket only
    tickets._tickets[ticket] = (("id-b",), time.time() + 60)  # restore to show the binding path
    r = client.get(f"/api/v1/studio/library/archive/{ticket}")
    assert zipfile.ZipFile(io.BytesIO(r.content)).namelist() == ["ID-B.mp4"]


def test_expired_link_refused(client, monkeypatch):
    link = _issue(client, ["id-a"])
    later = time.time() + 3600
    monkeypatch.setattr(tickets.time, "time", lambda: later)
    assert client.get(link["url"]).status_code == 404


def test_unknown_or_malformed_ticket_refused(client):
    assert client.get("/api/v1/studio/library/archive/" + "x" * 40).status_code == 404
    assert client.get("/api/v1/studio/library/archive/..%2F..%2Fetc%2Fpasswd").status_code in (404, 422)


def test_unknown_item_refused_at_issue(client):
    r = client.post("/api/v1/studio/library/archive", json={"ids": ["id-zzz"]})
    assert r.status_code == 404


def test_tickets_are_random_and_distinct():
    tickets._tickets.clear()
    issued = {tickets.issue(["x"])[0] for _ in range(50)}
    assert len(issued) == 50 and all(len(t) >= 40 for t in issued)
