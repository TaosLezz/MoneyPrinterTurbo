"""Local series of five films: list, one series episode by episode. Read side only; no writer, no render."""

import json

from app.studio.creative import series


def _series(home, name="series-" + "a" * 32, topic="Bí ẩn đại dương", done=(0,)):
    folder = home / "videos" / name
    folder.mkdir(parents=True)
    (folder / "run.json").write_text(json.dumps({"writers": [], "topic": topic}, ensure_ascii=False), "utf8")
    for i in done:
        (folder / str(i)).mkdir()
        (folder / str(i) / "film.mp4").write_bytes(b"0" * 10)
        (folder / str(i) / "story.json").write_text(json.dumps(["Tập một"], ensure_ascii=False), "utf8")
    return name


def test_series_list_and_one_series_episodes(client, studio_home, jobs_home):
    name = _series(studio_home)
    listed = client.get("/api/v1/studio/creative/series").json()
    assert [s["id"] for s in listed] == [name]
    assert listed[0]["topic"] == "Bí ẩn đại dương"
    assert listed[0]["done"] == 1
    assert listed[0]["state"] == "written"  # no run was started: not made by a job here

    one = client.get(f"/api/v1/studio/creative/series/{name}").json()
    assert len(one["episodes"]) == series.EPISODES
    assert one["episodes"][0]["film"]["url"].endswith("film.mp4")
    assert one["episodes"][1]["stage"] == "waiting"
    assert one["episodes"][1]["film"] is None


def test_series_rejects_a_name_that_is_not_a_series(client, studio_home, jobs_home):
    assert client.get("/api/v1/studio/creative/series/..%2Fvideos").status_code in (404, 422)
    assert client.get("/api/v1/studio/creative/series/series-xyz").status_code == 404
