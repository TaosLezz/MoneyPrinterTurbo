"""A topic request made by the old page is listed film by film and grouped under its request.

The fixture is laid out the way app/creative/studio.py writes it: the request folder holds
request.json (a CreativeRequest) and one folder per idea (directed.json, plus the mp4 after a build).
Fake data only: no writer, no render, no network.
"""

import shutil
from pathlib import Path

from app.creative.contracts import CreativeRequest

EXAMPLE = Path(__file__).resolve().parents[2] / "app" / "creative" / "examples" / "ocean" / "drained_ocean.json"


def _old_request(studio_home, name: str, ideas: dict[str, bool]) -> Path:
    """ideas maps an idea folder name to whether its mp4 exists (a built film)."""
    folder = studio_home / "videos" / name
    folder.mkdir(parents=True)
    request = CreativeRequest(topic="Đại dương", count=len(ideas), duration=30)
    (folder / "request.json").write_text(request.model_dump_json(indent=1), "utf-8")
    for idea, built in ideas.items():
        film = folder / idea
        film.mkdir()
        shutil.copy(EXAMPLE, film / "directed.json")
        if built:
            (film / f"{idea}.mp4").write_bytes(b"0" * 10)
    return folder


def test_old_request_films_are_listed_and_grouped_under_their_request(client, studio_home):
    _old_request(studio_home, "dai-duong-abc123", {"y-tuong-1": True, "y-tuong-2": True, "y-tuong-3": False})

    jobs = client.get("/api/v1/studio/jobs", params={"engine": "creative"}).json()["jobs"]
    films = {j["id"]: j for j in jobs}
    assert "creative:dai-duong-abc123~y-tuong-1" in films
    assert "creative:dai-duong-abc123~y-tuong-2" in films
    # A storyboard that was never built is not a film yet: it stays off /projects (scenes tab shows it).
    assert "creative:dai-duong-abc123~y-tuong-3" not in films
    assert films["creative:dai-duong-abc123~y-tuong-1"]["parent_id"] == "creative-request:dai-duong-abc123"


def test_old_request_films_show_on_the_projects_list(client, studio_home):
    _old_request(studio_home, "dai-duong-def456", {"y-tuong-1": True, "y-tuong-2": True})
    body = client.get("/api/v1/studio/projects", params={"engine": "creative", "limit": 50}).json()
    ids = {p["id"] for p in body["projects"]}
    assert {"creative:dai-duong-def456~y-tuong-1", "creative:dai-duong-def456~y-tuong-2"} <= ids
