"""Library API: filters, paging, facets, details, writes, sources, ZIP, and hostile input."""

from __future__ import annotations

import io
import zipfile

import pytest

# ruff: noqa: F811, F401  (pytest fixtures: imported here, then named as test arguments)
from test_library_helpers import Catalogue, api, cat

from app.studio.library import service
from app.studio.library.archive import safe_stem, unique_names


def _titles(body):
    return [item["title"] for item in body["items"]]


def test_list_default_is_newest_first_with_total(cat, api):
    cat.add("a.mp4", title="Cũ nhất")
    cat.add("b.mp4", title="Mới nhất")
    body = api.get("/api/v1/studio/library/items").json()
    assert body["total"] == 2
    assert _titles(body) == ["Mới nhất", "Cũ nhất"]
    assert body["next_cursor"] is None
    assert body["items"][0]["kind_label"] == "Video đã tạo"


def test_search_ignores_diacritics_and_needs_every_word(cat, api):
    cat.add("dai.mp4", title="Đại dương xanh", topic="Biển sâu")
    cat.add("rung.mp4", title="Rừng nhiệt đới", topic="Cây cối")
    assert _titles(
        api.get("/api/v1/studio/library/items", params={"q": "dai duong"}).json()
    ) == ["Đại dương xanh"]
    assert _titles(
        api.get("/api/v1/studio/library/items", params={"q": "BIEN sau"}).json()
    ) == ["Đại dương xanh"]
    assert (
        api.get("/api/v1/studio/library/items", params={"q": "biển rừng"}).json()[
            "total"
        ]
        == 0
    )


def test_search_finds_file_name_and_tags(cat, api):
    cat.add("hoang-hon.mp4", title="Tiêu đề", tags=("hoàng hôn",))
    found = api.get("/api/v1/studio/library/items", params={"q": "hoang-hon"}).json()
    assert found["total"] == 1
    assert found["items"][0]["tags"][0]["origin"] == "meta"


@pytest.mark.parametrize(
    "hostile", ["' OR 1=1 --", "x'; DROP TABLE assets; --", "%", "_", "\x00"]
)
def test_hostile_search_text_is_plain_text(cat, api, hostile):
    cat.add("an-toan.mp4", title="An toàn")
    response = api.get("/api/v1/studio/library/items", params={"q": hostile})
    assert response.status_code == 200
    assert api.get("/api/v1/studio/library/summary").json()["items"] == 1


def test_kind_filter_and_invalid_kind(cat, api):
    cat.add("v.mp4", kind="video", title="Video")
    cat.add("s.srt", kind="sub", title="Phụ đề")
    assert _titles(
        api.get("/api/v1/studio/library/items", params={"kind": "sub"}).json()
    ) == ["Phụ đề"]
    assert (
        api.get(
            "/api/v1/studio/library/items", params={"kind": "video; drop"}
        ).status_code
        == 422
    )


def test_tags_any_and_all(cat, api):
    cat.add("1.mp4", title="Một", tags=("biển", "sâu"))
    cat.add("2.mp4", title="Hai", tags=("biển",))
    all_mode = api.get(
        "/api/v1/studio/library/items", params=[("tag", "bien"), ("tag", "sau")]
    ).json()
    assert _titles(all_mode) == ["Một"]
    any_mode = api.get(
        "/api/v1/studio/library/items",
        params=[("tag", "bien"), ("tag", "sau"), ("tag_mode", "any")],
    ).json()
    assert sorted(_titles(any_mode)) == ["Hai", "Một"]


def test_missing_state_and_state_filter(cat, api):
    cat.add("ok.mp4", title="Có tệp", state="done")
    cat.add("off.mp4", title="Mất tệp", state="pending", online=0)
    assert _titles(
        api.get("/api/v1/studio/library/items", params={"state": "missing"}).json()
    ) == ["Mất tệp"]
    assert _titles(
        api.get("/api/v1/studio/library/items", params={"state": "pending"}).json()
    ) == ["Mất tệp"]
    assert (
        api.get("/api/v1/studio/library/items", params={"state": "other"}).status_code
        == 422
    )


def test_duration_range_and_validation(cat, api):
    cat.add("short.mp4", title="Ngắn", duration=5.0)
    cat.add("long.mp4", title="Dài", duration=90.0)
    found = api.get("/api/v1/studio/library/items", params={"duration_min": 60}).json()
    assert _titles(found) == ["Dài"]
    assert (
        api.get(
            "/api/v1/studio/library/items",
            params={"duration_min": 90, "duration_max": 10},
        ).status_code
        == 422
    )
    assert (
        api.get("/api/v1/studio/library/items", params={"duration_min": -1}).status_code
        == 422
    )


def test_dates_filter_and_validation(cat, api):
    item = cat.add("day.mp4", title="Ngày")
    found = api.get("/api/v1/studio/library/items").json()["items"][0]
    assert found["id"] == item
    stamp = found["created_at"][:10]
    assert _titles(
        api.get(
            "/api/v1/studio/library/items",
            params={"date_from": stamp, "date_to": stamp},
        ).json()
    ) == ["Ngày"]
    assert (
        api.get(
            "/api/v1/studio/library/items", params={"date_from": "29/12/2026"}
        ).status_code
        == 422
    )
    assert (
        api.get(
            "/api/v1/studio/library/items",
            params={"date_from": "2026-12-30", "date_to": "2026-12-01"},
        ).status_code
        == 422
    )


def test_sort_options_and_hostile_sort(cat, api):
    cat.add("b.mp4", title="Bình", duration=10)
    cat.add("a.mp4", title="An", duration=30)
    assert _titles(
        api.get("/api/v1/studio/library/items", params={"sort": "title_asc"}).json()
    ) == ["An", "Bình"]
    assert _titles(
        api.get("/api/v1/studio/library/items", params={"sort": "duration_desc"}).json()
    ) == ["An", "Bình"]
    assert (
        api.get(
            "/api/v1/studio/library/items", params={"sort": "title_asc; drop table"}
        ).status_code
        == 422
    )


def test_paging_by_cursor_has_no_gaps_or_repeats(cat, api):
    for n in range(7):
        cat.add(f"p{n}.mp4", title=f"Mục {n}")
    seen = []
    cursor = None
    pages = 0
    while True:
        params = {"limit": 3, "sort": "title_asc"}
        if cursor:
            params["cursor"] = cursor
        body = api.get("/api/v1/studio/library/items", params=params).json()
        assert body["total"] == 7
        seen.extend(_titles(body))
        pages += 1
        cursor = body["next_cursor"]
        if not cursor:
            break
    assert pages == 3
    assert seen == [f"Mục {n}" for n in range(7)]


def test_invalid_cursor_and_limit(cat, api):
    cat.add("x.mp4", title="X")
    assert (
        api.get("/api/v1/studio/library/items", params={"cursor": "%%%"}).status_code
        == 422
    )
    assert (
        api.get("/api/v1/studio/library/items", params={"limit": 0}).status_code == 422
    )
    assert (
        api.get("/api/v1/studio/library/items", params={"limit": 101}).status_code
        == 422
    )


def test_facets_count_each_value_given_the_other_filters(cat, api):
    cat.add("1.mp4", kind="video", topic="Biển", speaker="Lan", tags=("biển",))
    cat.add("2.mp4", kind="video", topic="Biển", speaker="Minh", tags=("biển",))
    cat.add("3.srt", kind="sub", topic="Rừng", speaker="", tags=("rừng",))
    facets = api.get("/api/v1/studio/library/facets").json()
    kinds = {f["value"]: f["count"] for f in facets["kinds"]}
    assert kinds == {"video": 2, "sub": 1}
    topics = {f["value"]: f["count"] for f in facets["topics"]}
    assert topics == {"Biển": 2, "Rừng": 1}
    narrowed = api.get("/api/v1/studio/library/facets", params={"topic": "Biển"}).json()
    # the topic facet keeps its own alternatives, the kind facet follows the topic
    assert {f["value"]: f["count"] for f in narrowed["topics"]} == {
        "Biển": 2,
        "Rừng": 1,
    }
    assert {f["value"]: f["count"] for f in narrowed["kinds"]} == {"video": 2}
    voices = {f["value"]: f["count"] for f in facets["voices"]}
    assert voices == {"Lan": 1, "Minh": 1}


def test_summary_counts_exports_copies_and_waiting(cat, api):
    video = cat.add("v.mp4", kind="video", state="pending")
    cat.add("c.mp4", kind="clip", state="done")
    cat.export("run-1", video, style="Tiêu chuẩn")
    cat.export("run-2", video, style="Tiêu chuẩn")
    body = api.get("/api/v1/studio/library/summary").json()
    assert body == {"exports": 2, "items": 2, "copies": 2, "waiting": 1}


def test_detail_has_text_locations_without_paths_and_both_directions(cat, api):
    clip = cat.add("clip.mp4", kind="clip", title="Cảnh biển", credit="Nguồn A")
    speech = cat.add(
        "giong.wav",
        kind="speech",
        title="Giọng",
        body="Xin chào các bạn.",
        speaker="Lan",
    )
    video = cat.add(
        "final.mp4",
        kind="video",
        title="Video cuối",
        topic="Biển",
        speaker="Lan",
        body="Kịch bản",
    )
    cat.export(
        "run-7",
        video,
        style="Review",
        topic="Biển",
        speaker="Lan",
        revision="a" * 32,
        flagged="2",
        links=((clip, "Cảnh đã dựng", 1), (speech, "Giọng đọc", 1)),
    )
    detail = api.get(f"/api/v1/studio/library/items/{video}").json()
    assert detail["exports"][0]["run"] == "run-7"
    assert detail["exports"][0]["flagged"] == "2"
    assert {i["role"] for i in detail["exports"][0]["items"]} == {
        "Cảnh đã dựng",
        "Giọng đọc",
    }
    assert detail["body"] == "Kịch bản"
    up = api.get(f"/api/v1/studio/library/items/{clip}").json()
    assert up["used_in"][0]["output_id"] == video
    assert up["used_in"][0]["items"][0]["scene"] == 1
    assert up["credits"] == ["Nguồn A"]
    assert up["locations"][0]["file_name"] == "clip.mp4"
    text = api.get(f"/api/v1/studio/library/items/{clip}").text
    assert str(cat.media) not in text and str(cat.tmp) not in text


def test_detail_rejects_wrong_ids(cat, api):
    cat.add("ok.mp4", title="Có")
    for bad in [
        "../../etc/passwd",
        "ABCDEF12",
        "0" * 65,
        "zz" * 10,
        "1234567",
        "%27%20OR%201%3D1",
    ]:
        assert api.get(f"/api/v1/studio/library/items/{bad}").status_code == 404
    assert api.get("/api/v1/studio/library/items/" + "a" * 16).status_code == 404


def test_patch_tags_respects_removed_and_rejects_empty(cat, api):
    item = cat.add("t.mp4", title="Thẻ", tags=("cũ",))
    body = api.patch(
        f"/api/v1/studio/library/items/{item}",
        json={"add_tags": ["mới"], "remove_tags": ["cũ"]},
    ).json()
    labels = {t["label"] for t in body["tags"]}
    assert labels == {"mới"}
    assert {t["origin"] for t in body["tags"]} == {"user"}
    # the removed label does not come back from the file's own metadata tags
    assert (
        api.get(f"/api/v1/studio/library/items/{item}").json()["tags"][0]["label"]
        == "mới"
    )
    assert api.patch(f"/api/v1/studio/library/items/{item}", json={}).status_code == 422
    assert (
        api.patch(
            f"/api/v1/studio/library/items/{item}", json={"add_tags": ["x"] * 31}
        ).status_code
        == 422
    )
    assert (
        api.patch(
            "/api/v1/studio/library/items/" + "b" * 16, json={"add_tags": ["q"]}
        ).status_code
        == 404
    )


def test_bulk_tags_updates_all_and_refuses_unknown_ids(cat, api):
    a = cat.add("a.mp4", title="A")
    b = cat.add("b.mp4", title="B")
    response = api.post(
        "/api/v1/studio/library/tags/bulk", json={"ids": [a, b, a], "add_tags": ["gộp"]}
    )
    assert response.json() == {"updated": 2}
    assert _titles(
        api.get("/api/v1/studio/library/items", params={"tag": "gop"}).json()
    ) == ["B", "A"]
    assert (
        api.post(
            "/api/v1/studio/library/tags/bulk",
            json={"ids": [a, "c" * 16], "add_tags": ["x"]},
        ).status_code
        == 404
    )
    assert (
        api.post(
            "/api/v1/studio/library/tags/bulk", json={"ids": [], "add_tags": ["x"]}
        ).status_code
        == 422
    )
    assert (
        api.post(
            "/api/v1/studio/library/tags/bulk", json={"ids": [a], "add_tags": []}
        ).status_code
        == 422
    )


def test_retry_only_when_analysis_is_pending_or_failed(cat, api):
    failed = cat.add("f.mp4", title="Lỗi", state="error", error="RuntimeError · GPU")
    done = cat.add("d.mp4", title="Xong", state="done")
    body = api.post(f"/api/v1/studio/library/items/{failed}/retry").json()
    assert body["state"] == "pending"
    assert api.post(f"/api/v1/studio/library/items/{done}/retry").status_code == 409


def test_compare_needs_two_to_four_distinct_items(cat, api):
    ids = [cat.add(f"c{n}.mp4", title=f"Bản {n}") for n in range(5)]
    base = "/api/v1/studio/library/compare"
    assert api.get(base, params={"ids": [ids[0]]}).status_code == 422
    assert api.get(base, params={"ids": ids}).status_code == 422
    assert api.get(base, params={"ids": [ids[0], ids[0]]}).status_code == 422
    two = api.get(base, params={"ids": ids[:2]}).json()
    assert [i["id"] for i in two["items"]] == ids[:2]
    assert api.get(base, params={"ids": [ids[0], "9" * 16]}).status_code == 404


def test_download_streams_stored_zip_with_safe_unique_names(cat, api):
    a = cat.add("uni.mp4", title="Đại dương: phần/1?", data=b"AAAA")
    b = cat.add("uni2.mp4", title="Đại dương: phần/1?", data=b"BBBB")
    missing = cat.add("gone.mp4", title="Đã mất", online=0)
    response = api.post(
        "/api/v1/studio/library/download", json={"ids": [a, b, missing]}
    )
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/zip"
    archive = zipfile.ZipFile(io.BytesIO(response.content))
    assert archive.testzip() is None
    infos = archive.infolist()
    names = sorted(i.filename for i in infos if i.filename != "khong-dua-vao.txt")
    assert len(names) == 2 and len(set(n.casefold() for n in names)) == 2
    assert all(i.compress_type == zipfile.ZIP_STORED for i in infos)
    assert all("/" not in n and ":" not in n and "?" not in n for n in names)
    assert sorted(archive.read(n) for n in names) == [b"AAAA", b"BBBB"]
    manifest = archive.read("khong-dua-vao.txt").decode("utf-8")
    assert "Đã mất" in manifest and str(cat.media) not in manifest


def test_download_refuses_unknown_too_many_and_nothing_readable(cat, api):
    a = cat.add("solo.mp4", title="Một")
    assert (
        api.post(
            "/api/v1/studio/library/download", json={"ids": ["d" * 16]}
        ).status_code
        == 404
    )
    assert (
        api.post("/api/v1/studio/library/download", json={"ids": [a] * 0}).status_code
        == 422
    )
    assert (
        api.post(
            "/api/v1/studio/library/download", json={"ids": ["e" * 16] * 201}
        ).status_code
        == 422
    )
    gone = cat.add("gone2.mp4", title="Mất", online=0)
    assert (
        api.post("/api/v1/studio/library/download", json={"ids": [gone]}).status_code
        == 409
    )


def test_missing_file_on_disk_has_no_media_and_is_skipped_in_zip(cat, api):
    item = cat.add("bien-mat.mp4", title="Biến mất")
    (cat.media / "bien-mat.mp4").unlink()
    listed = api.get("/api/v1/studio/library/items").json()["items"][0]
    assert listed["media"] is None
    assert listed["online"] is True  # the catalogue still says so until the next scan
    assert (
        api.post("/api/v1/studio/library/download", json={"ids": [item]}).status_code
        == 409
    )


def test_file_outside_its_source_is_never_read(cat, api, tmp_path):
    outside = tmp_path / "ngoai-kho" / "bi-mat.mp4"
    outside.parent.mkdir()
    outside.write_bytes(b"SECRET")
    item = cat.add("trong.mp4", title="Trong kho")
    with cat.store.connect() as db:
        db.execute("UPDATE locations SET path=? WHERE asset=?", (str(outside), item))
    listed = api.get("/api/v1/studio/library/items").json()["items"][0]
    assert listed["media"] is None
    assert (
        api.post("/api/v1/studio/library/download", json={"ids": [item]}).status_code
        == 409
    )


def test_sources_list_hides_folder_paths_and_runs_status(cat, api):
    cat.add("s.mp4", title="Một")
    body = api.get("/api/v1/studio/library/sources").json()
    assert body["paused"] is False
    assert body["sources"][0]["label"] == "Kho thử"
    assert body["sources"][0]["files"] == 1
    assert body["sources"][0]["can_remove"] is True
    assert str(cat.media) not in api.get("/api/v1/studio/library/sources").text


def test_add_source_validation(cat, api, monkeypatch, tmp_path):
    from app.controllers.studio import library as controller

    folder = tmp_path / "moi"
    folder.mkdir()
    monkeypatch.setattr(controller, "_is_local", lambda request: True)
    assert (
        api.post(
            "/api/v1/studio/library/sources", json={"path": "tuong-doi"}
        ).status_code
        == 422
    )
    assert (
        api.post(
            "/api/v1/studio/library/sources", json={"path": str(tmp_path / "khong-co")}
        ).status_code
        == 422
    )
    assert (
        api.post("/api/v1/studio/library/sources", json={"path": "/"}).status_code
        == 422
    )
    assert (
        api.post(
            "/api/v1/studio/library/sources", json={"path": str(cat.store.root)}
        ).status_code
        == 422
    )
    assert (
        api.post("/api/v1/studio/library/sources", json={"path": "a\x00b"}).status_code
        == 422
    )
    ok = api.post("/api/v1/studio/library/sources", json={"path": f'"{folder}"'})
    assert ok.status_code == 200
    assert str(folder) not in ok.text
    assert (
        api.post(
            "/api/v1/studio/library/sources", json={"path": str(folder)}
        ).status_code
        == 422
    )


def test_add_source_only_from_this_computer(cat, api, tmp_path):
    folder = tmp_path / "xa"
    folder.mkdir()
    response = api.post("/api/v1/studio/library/sources", json={"path": str(folder)})
    assert response.status_code == 403  # the test client is not a loopback address


def test_remove_source_by_opaque_id(cat, api):
    folder = cat.tmp / "bo-theo-doi"
    folder.mkdir()
    cat.store.add(folder, "Bỏ theo dõi")
    sources = api.get("/api/v1/studio/library/sources").json()["sources"]
    target = next(s for s in sources if s["label"] == "Bỏ theo dõi")
    assert (
        api.delete(f"/api/v1/studio/library/sources/{target['id']}").status_code == 200
    )
    labels = [
        s["label"] for s in api.get("/api/v1/studio/library/sources").json()["sources"]
    ]
    assert "Bỏ theo dõi" not in labels
    assert api.delete("/api/v1/studio/library/sources/" + "0" * 16).status_code == 404
    assert api.delete("/api/v1/studio/library/sources/..%2Fetc").status_code == 404


def test_builtin_source_cannot_be_removed(cat, api):
    folder = cat.tmp / "co-san"
    folder.mkdir()
    cat.store.add(folder, "Có sẵn", builtin=True)
    target = next(
        s
        for s in api.get("/api/v1/studio/library/sources").json()["sources"]
        if s["label"] == "Có sẵn"
    )
    assert target["can_remove"] is False
    assert (
        api.delete(f"/api/v1/studio/library/sources/{target['id']}").status_code == 409
    )


def test_worker_pause_resume_rescan(cat, api):
    worker = service.worker()
    assert (
        api.post("/api/v1/studio/library/worker", json={"action": "pause"}).json()[
            "paused"
        ]
        is True
    )
    assert worker.paused is True
    assert (
        api.post("/api/v1/studio/library/worker", json={"action": "rescan"}).status_code
        == 409
    )
    assert (
        api.post("/api/v1/studio/library/worker", json={"action": "resume"}).json()[
            "paused"
        ]
        is False
    )
    worker.refresh.clear()
    assert (
        api.post("/api/v1/studio/library/worker", json={"action": "rescan"}).status_code
        == 200
    )
    assert worker.refresh.is_set()
    assert (
        api.post("/api/v1/studio/library/worker", json={"action": "delete"}).status_code
        == 422
    )


def test_backup_reports_file_name_only(cat, api):
    cat.add("b.mp4", title="Sao lưu")
    body = api.post("/api/v1/studio/library/backup").json()
    assert body["file_name"] == "backup.sqlite3"
    assert (cat.store.root / "backup.sqlite3").is_file()
    assert str(cat.store.root) not in api.post("/api/v1/studio/library/backup").text


def test_archive_names_are_safe_and_unique():
    assert safe_stem("a/b\\c:d*e?") == "a b c d e"
    assert safe_stem("   ") == "tep"
    assert safe_stem("CON") == "_CON"
    assert safe_stem("x" * 300) == "x" * 120
    assert unique_names([("Một", ".mp4"), ("Một", ".mp4"), ("một", ".MP4")]) == [
        ("Một", ".mp4"),
        ("Một (2)", ".mp4"),
        ("một (3)", ".MP4"),
    ]
    assert unique_names([("khong-dua-vao", ".txt")]) == [("khong-dua-vao (2)", ".txt")]


def test_list_does_not_serve_stale_data_after_a_write(cat, api):
    item = cat.add("w.mp4", title="Trước")
    assert api.get("/api/v1/studio/library/items").json()["items"][0]["tags"] == []
    api.patch(f"/api/v1/studio/library/items/{item}", json={"add_tags": ["mới ngay"]})
    assert [
        t["label"]
        for t in api.get("/api/v1/studio/library/items").json()["items"][0]["tags"]
    ] == ["mới ngay"]


def test_snapshot_is_reused_until_the_catalogue_changes(cat):
    first = service.snapshot()
    assert service.snapshot() is first
    cat.add("moi.mp4", title="Mới")
    service.invalidate()
    assert service.snapshot() is not first


def test_media_reference_points_at_the_library_route(cat, api):
    item = cat.add("clip-ok.mp4", kind="clip", title="Có ảnh", data=b"\x00" * 64)
    listed = api.get("/api/v1/studio/library/items").json()["items"][0]
    assert listed["media"]["url"] == f"/api/v1/studio/media/library/{item}"
    assert listed["media"]["download"].endswith("?download=1")
    assert listed["media"]["kind"] == "video"
    assert (
        listed["media"]["poster"] == f"/api/v1/studio/media/thumb/library/{item}?w=320"
    )
    assert listed["media"]["name"] == "clip-ok.mp4"
    assert str(cat.media) not in listed["media"]["url"]


def test_removed_source_hides_its_items_and_keeps_files(cat, api):
    cat.add("con-o-day.mp4", title="Ở kho bị bỏ")
    assert api.get("/api/v1/studio/library/summary").json()["items"] == 1
    target = api.get("/api/v1/studio/library/sources").json()["sources"][0]["id"]
    api.delete(f"/api/v1/studio/library/sources/{target}")
    assert api.get("/api/v1/studio/library/summary").json()["items"] == 0
    assert (cat.media / "con-o-day.mp4").is_file()


def test_too_many_filter_tags_are_refused(cat, api):
    cat.add("t.mp4", title="Thẻ")
    params = [("tag", f"t{n}") for n in range(21)]
    assert api.get("/api/v1/studio/library/items", params=params).status_code == 422
    assert (
        api.get("/api/v1/studio/library/items", params=params[:20]).status_code == 200
    )


def test_sort_by_topic_puts_items_without_topic_last(cat, api):
    cat.add("c.mp4", title="Không chủ đề", topic="")
    cat.add("b.mp4", title="Biển", topic="Đại dương")
    cat.add("a.mp4", title="An", topic="Anime")
    body = api.get("/api/v1/studio/library/items", params={"sort": "topic_asc"}).json()
    assert _titles(body) == ["An", "Biển", "Không chủ đề"]


def test_home_overview_counts(cat, api):
    for i in range(4):
        video = cat.add(f"{i}.mp4", title=f"Video {i}")
    cat.export("one", video)
    cat.add("clip.mp4", kind="clip", state="pending")
    body = api.get("/api/v1/studio/library/overview").json()
    counts = {row["value"]: row["count"] for row in body["kinds"]}
    assert counts["video"] == 4 and counts["image"] == 0
    assert body["waiting"] == body["exports"] == 1


def test_compare_post_keeps_review_numbers_with_the_export(cat, api):
    video = cat.add("out.mp4", body="Một\nHai")
    clip = cat.add("clip.mp4", kind="clip", body="Khác")
    report = cat.add("out.qc.json", kind="report", data=b'[{"review":false},{"review":true}]')
    cat.export("out", video, flagged="2", links=((clip, "Cảnh", 1), (report, "Kiểm tra giọng", 0)))
    url = "/api/v1/studio/library/compare"
    first, second = api.post(url, json={"ids": [video, clip]}).json()["items"]
    assert first["body"] == "Một\nHai"
    assert first["exports"][0]["flagged"] == "2"
    assert second["exports"] == []
    assert second["used_in"][0]["flagged"] == "2"
    assert api.post(url, json={"ids": [video, video]}).status_code == 422


def test_report_only_by_catalogue_id_redacted_and_bounded(cat, api):
    base = "/api/v1/studio/library/items"
    report = cat.add("out.qc.json", kind="report", data=b'{"expected":"Hello","file":"/private/example/one.wav","token":"omitted"}')
    video = cat.add("out.mp4")
    cat.export("out", video, links=((report, "Kiểm tra giọng", 0),))
    part = api.get(f"{base}/{video}").json()["exports"][0]["items"][0]
    result = api.get(f"{base}/{part['asset_id']}/report").json()["text"]
    assert "Hello" in result and "/private" not in result and "omitted" not in result
    assert api.get(f"{base}/{video}/report").status_code == 404
    large = cat.add("long.qc.json", kind="report", data=b"x" * 131073)
    assert api.get(f"{base}/{large}/report").status_code == 413
    broken = cat.add("bad.qc.json", kind="report", data=b"{")
    assert api.get(f"{base}/{broken}/report").status_code == 422
    (cat.media / "out.qc.json").write_bytes(b"replacement")
    assert api.get(f"{base}/{report}/report").status_code == 404


def test_reveal_checks_peer_desktop_and_current_copy(cat, api, monkeypatch):
    from fastapi.testclient import TestClient
    from app.studio.library import details
    from app.studio.projects import reveal_argv

    calls = []
    monkeypatch.setattr(details.subprocess, "Popen", lambda argv, **kw: calls.append(argv))
    monkeypatch.setattr(details, "local_desktop", lambda: True)
    video = cat.add("out.mp4")
    url = f"/api/v1/studio/library/items/{video}"
    assert not api.get(url).json()["can_reveal"]
    assert api.post(url + "/reveal").status_code == 403
    local = TestClient(api.app, base_url="http://127.0.0.1", client=("127.0.0.1", 8000))
    monkeypatch.setattr(details, "local_desktop", lambda: False)
    assert not local.get(url).json()["can_reveal"]
    assert local.post(url + "/reveal").status_code == 403
    assert not calls
    monkeypatch.setattr(details, "local_desktop", lambda: True)
    assert local.get(url).json()["can_reveal"]
    assert local.post(url + "/reveal", json={"path": "ignored"}).status_code == 204
    assert calls == [reveal_argv(cat.media.resolve())]
    (cat.media / "out.mp4").write_bytes(b"replacement")
    assert not local.get(url).json()["can_reveal"]
    assert local.post(url + "/reveal").status_code == 404
    assert len(calls) == 1


@pytest.mark.parametrize(
    ("size", "label"),
    [((1080, 1920), "9:16"), ((320, 568), "9:16"), ((1000, 700), "10:7"), ((0, 5), None)],
)
def test_ratio_label_ignores_rounding_to_even_pixels(size, label):
    from app.studio.library.query import ratio_label

    assert ratio_label(*size) == label
