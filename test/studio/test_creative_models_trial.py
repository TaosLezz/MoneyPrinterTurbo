"""3D model library: trial storyboard ("Tạo video thử") and its place/time choices. Fakes only: nothing is rendered."""

from pathlib import Path

from app.creative import models as engine
from app.creative.director import trial


def test_trial_options_list_the_old_places_and_times(client):
    body = client.get("/api/v1/studio/creative/models/trial-options").json()
    assert [p["key"] for p in body["places"]] == list(trial.PLACES)
    assert [t["key"] for t in body["times"]] == list(trial.TIMES)
    assert body["places"][0]["label"] == "Rừng nhiệt đới"
    assert body["times"][3]["label"] == "Trời bão"


def test_trial_refuses_a_place_or_time_that_is_not_listed(client, studio_home):
    response = client.post("/api/v1/studio/creative/models/any/trial", json={"place": "mars", "time": "day"})
    assert response.status_code == 422
    assert response.json()["data"]["code"] == "invalid_choice"


def test_trial_for_an_unknown_model_is_not_found(client, studio_home):
    response = client.post("/api/v1/studio/creative/models/no-such-model/trial", json={"place": "jungle", "time": "day"})
    assert response.status_code == 404


def test_trial_writes_one_storyboard_with_a_fake_model(client, studio_home, monkeypatch):
    written: list[tuple] = []

    def fake_get(id):
        return object()

    def fake_save(folder: Path, id: str, place: str, time: str) -> Path:
        written.append((id, place, time))
        target = Path(folder) / "trial-test" / "directed.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("{}", "utf-8")
        return target

    monkeypatch.setattr(engine, "get", fake_get)
    monkeypatch.setattr(trial, "save", fake_save)
    response = client.post("/api/v1/studio/creative/models/dino/trial", json={"place": "forest", "time": "golden"})
    assert response.status_code == 200, response.text
    assert written == [("dino", "forest", "golden")]
    assert response.json()["token"]
    assert (studio_home / "videos" / "trial-test" / "directed.json").is_file()
