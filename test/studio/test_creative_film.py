"""Film page data: real stills, the narration voice, characters, subtitles and the scene-editor link.

Tiny generated clips only (a few KB, made by ffmpeg in the test); nothing is rendered.
"""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from app.studio.creative import films as films_service

EXAMPLE = Path(__file__).resolve().parents[2] / "app" / "creative" / "examples" / "ocean" / "drained_ocean.json"


@pytest.fixture
def film(studio_home):
    folder = studio_home / "videos" / "f1"
    folder.mkdir(parents=True)
    board = json.loads(EXAMPLE.read_text("utf-8"))
    (folder / "directed.json").write_text(json.dumps(board, ensure_ascii=False), "utf-8")
    total = sum(s["duration"] for s in board["shots"])
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        pytest.skip("ffmpeg not installed")
    subprocess.run([ffmpeg, "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c=0x3080a0:s=160x284:d={total}:r=30",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(folder / "f1.mp4")], check=True, timeout=120)
    return folder


def test_film_detail_has_stills_characters_and_board_token(client, film):
    detail = client.get("/api/v1/studio/creative/films/f1").json()
    assert detail["board_token"]
    shots = detail["shots"]
    assert shots and shots[0]["index"] == 0
    assert shots[0]["still_url"] == "/api/v1/studio/creative/films/f1/stills/0"
    assert detail["characters"] == []  # this example has no cast
    assert detail["subtitles"] is False


def test_characters_list_the_shots_they_appear_in(studio_home):
    folder = studio_home / "videos" / "lumo"
    folder.mkdir(parents=True)
    shutil.copy(EXAMPLE.parent / "lumo_glowing_world.json", folder / "directed.json")
    (folder / "lumo.mp4").write_bytes(b"0" * 10)
    detail = films_service.get_film("lumo")
    assert len(detail.characters) == 1
    assert detail.characters[0].shots  # the shots the character is in, by id
    assert set(detail.characters[0].shots) <= {s.id for s in detail.shots}


def test_still_is_a_real_jpeg_of_the_shot(client, film):
    response = client.get("/api/v1/studio/creative/films/f1/stills/1")
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/jpeg"
    assert response.content[:2] == b"\xff\xd8"  # JPEG start marker
    again = client.get("/api/v1/studio/creative/films/f1/stills/1")
    assert again.content == response.content


def test_still_index_out_of_range_is_not_found(client, film):
    response = client.get("/api/v1/studio/creative/films/f1/stills/999")
    assert response.status_code == 404


def test_film_without_directed_board_has_no_editor_link(client, studio_home):
    folder = studio_home / "videos" / "old"
    folder.mkdir(parents=True)
    shutil.copy(EXAMPLE, folder / "storyboard.json")
    (folder / "old.mp4").write_bytes(b"0" * 10)
    detail = films_service.get_film("old")
    assert detail.board_token is None  # storyboard.json is shown, not edited
    assert detail.shots and all(s.still_url for s in detail.shots)  # the still is made on request


def test_voice_name_is_the_name_a_person_reads(film):
    assert films_service._voice_name("vi-VN-NamMinhNeural") == "Nam Minh"
    assert films_service._voice_name("v3:Thanh Bình") == "Thanh Bình"
    assert films_service._voice_name("") == ""


def test_subtitles_flag_when_a_vtt_exists(film):
    (film / "f1.vtt").write_text("WEBVTT\n", "utf-8")
    assert films_service.get_film("f1").subtitles is True
