"""Creative Engine read side: storyboards, films and reports, on tmp data with the real examples."""

import json
import shutil
from pathlib import Path

import pytest

from app.creative.contracts import QualityReport
from app.studio.creative import films as films_service

EXAMPLE = Path(__file__).resolve().parents[2] / "app" / "creative" / "examples" / "ocean" / "drained_ocean.json"


@pytest.fixture
def made(studio_home):
    folder = studio_home / "videos" / "t1"
    folder.mkdir(parents=True)
    shutil.copy(EXAMPLE, folder / "directed.json")
    (folder / "t1.mp4").write_bytes(b"0" * 10)
    return folder


def test_examples_are_listed_and_made_board_comes_first(client, made):
    items = client.get("/api/v1/studio/creative/storyboards").json()
    origins = [i["origin"] for i in items]
    assert origins[0] == "made"
    assert "example" in origins
    assert all(i["format_label"] for i in items)
    assert all(isinstance(i["problems"], list) for i in items)


def test_broken_made_board_is_skipped(client, studio_home):
    bad = studio_home / "videos" / "bad"
    bad.mkdir(parents=True)
    (bad / "directed.json").write_text("{not json", "utf-8")
    items = client.get("/api/v1/studio/creative/storyboards").json()
    assert not any(i["origin"] == "made" for i in items)


def test_board_detail_round_trips_token(client, made):
    token = client.get("/api/v1/studio/creative/storyboards").json()[0]["id"]
    detail = client.get(f"/api/v1/studio/creative/storyboards/{token}").json()
    assert detail["origin"] == "made"
    assert len(detail["shots_detail"]) == detail["shots"]
    assert {"start", "seconds", "visual", "narration", "kit"} <= set(detail["shots_detail"][0])


@pytest.mark.parametrize("token", ["%%%", "L2V0Yy9wYXNzd2Q", "dmlkZW9zLy4uLy4uL2V0Yy9wYXNzd2Q"])
def test_foreign_or_traversal_tokens_are_not_found(client, made, token):
    response = client.get(f"/api/v1/studio/creative/storyboards/{token}")
    assert response.status_code in (400, 404)  # refused, never read


def test_film_without_reviewer_says_so(client, made, studio_home):
    report = QualityReport(video="t1.mp4", sha256="0" * 64, metrics={}, scores={})
    (made / "review").mkdir()
    (made / "review" / "report.json").write_text(report.model_dump_json(), "utf-8")
    films = client.get("/api/v1/studio/creative/films").json()
    assert films[0]["id"] == "t1"
    assert films[0]["review_state"] == "technical"  # a report exists, but has no scores
    detail = client.get("/api/v1/studio/creative/films/t1").json()
    assert detail["video"]["url"].endswith("/creative-videos/t1/t1.mp4")
    assert detail["passed"] is False


def test_film_with_scores_reports_total_and_pass_rule(studio_home, made):
    from app.creative.contracts import RUBRIC, Score

    scores = {k: Score(points=v, evidence="đã xem") for k, v in RUBRIC.items()}
    report = QualityReport(video="t1.mp4", sha256="1" * 64, scores=scores, reviewer="người xem",
                           frames_viewed=12)
    (made / "review").mkdir()
    (made / "review" / "report.json").write_text(report.model_dump_json(), "utf-8")
    detail = films_service.get_film("t1")
    assert detail.review_state == "scored"
    assert detail.total == 100.0
    assert detail.passed is True
    assert len(detail.scores) == len(RUBRIC)


def test_film_name_cannot_escape_the_folder(client, studio_home):
    (studio_home / "videos").mkdir(exist_ok=True)
    for name in ["..", ".hidden", "a%2Fb"]:
        assert client.get(f"/api/v1/studio/creative/films/{name}").status_code == 404


def test_unverified_fact_sets_warning(made):
    data = json.loads(made.joinpath("directed.json").read_text("utf-8"))
    data["facts"][0]["check"] = "UNVERIFIED: chưa mở nguồn"  # keeps the shots' fact_ids valid
    made.joinpath("directed.json").write_text(json.dumps(data, ensure_ascii=False), "utf-8")
    detail = films_service.get_film("t1")
    assert detail.facts_warning is True
    assert detail.facts[0].unverified is True
    assert detail.facts[1].unverified is False


def test_research_and_credits(client, made):
    path = made / "directed.json"
    data = json.loads(path.read_text("utf8"))
    data["facts"][0]["check"] = "UNVERIFIED: no source"
    data["credits"] = ["Board credit"]
    path.write_text(json.dumps(data), "utf8")
    token = client.get("/api/v1/studio/creative/storyboards").json()[0]["id"]
    board = client.get(f"/api/v1/studio/creative/storyboards/{token}").json()
    assert board["facts"][0]["verified"] is False
    assert board["facts"][0]["check"] == "UNVERIFIED: no source"
    assert board["credits"] == films_service.get_film("t1").credits == ["Board credit"]
    (made / "output.json").write_text('{"credits":["Final credit"]}', "utf8")
    assert films_service.get_film("t1").credits == ["Final credit"]
