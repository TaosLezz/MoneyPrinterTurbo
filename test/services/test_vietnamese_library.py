import json
import sqlite3
import threading
from types import SimpleNamespace

import pytest
from PIL import Image

from vn.library import scan, worker
from vn.library.scan import Scan, subtitle
from vn.library.store import Store, digest, fold, put_tags


@pytest.fixture
def env(tmp_path):
    data = SimpleNamespace(
        **{
            key: tmp_path / key
            for key in ("ROOT", "HOME", "WORK", "SRC", "ASSETS", "HISTORY")
        }
    )
    for folder in vars(data).values():
        folder.mkdir()
    return Store(data.WORK / "library"), data


def picture(path, color="red"):
    path.parent.mkdir(exist_ok=True, parents=True)
    Image.new("RGB", (32, 18), color).save(path)
    return path


def test_nested_sources_duplicates_and_override(env, tmp_path, monkeypatch):
    store, data = env
    folder = tmp_path / "outside"
    a = picture(folder / "a.png")
    b = picture(folder / "inside/b.png")
    c = picture(folder / "inside/sub/a.png")
    d = picture(folder / "inside/a.png", "green")
    key = digest(a)
    stats = [p.stat().st_mtime_ns for p in (a, b, c, d)]
    store.add(folder)
    store.add(folder / "inside")

    def update():
        return Scan(store, data, [], 0).run()

    assert update() == 4
    assert len(store.rows()) == 2
    assert len(store.paths(key)) == 3
    assert {r["n"] for r in store.sources() if not r["builtin"]} == {1, 3}
    store.edit(key, ["Mặt trời", "Biển"])
    store.edit(key, ["Bình minh"], ["mat troi"])
    with store.connect() as db:
        put_tags(db, key, ["Mặt trời", "Đám mây"], "ai")
    with monkeypatch.context() as m:
        m.setattr(
            scan, "digest", lambda p: pytest.fail("unchanged file was hashed again")
        )
        update()
    assert set(dict(Store(store.root).tags(key))) >= {"Bình minh", "Biển", "Đám mây"}
    assert "Mặt trời" not in dict(store.tags(key))
    assert [p.stat().st_mtime_ns for p in (a, b, c, d)] == stats
    assert store.file(key)
    folder.rename(tmp_path / "unplugged")
    update()
    assert not store.file(key)
    assert all(not r["online"] for r in store.rows())
    (tmp_path / "unplugged").rename(folder)
    update()
    assert store.file(key)
    store.remove(folder / "inside")
    update()
    assert len(store.paths(key)) == 3
    store.remove(folder)
    update()
    assert not store.rows() and a.exists()
    with sqlite3.connect(store.backup()) as db:
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


def test_file_replacement_and_safety(env, tmp_path):
    store, data = env
    folder = tmp_path / "files"
    p = picture(folder / "scene.png")
    store.add(folder)
    with pytest.raises(ValueError):
        store.add(folder)
    with pytest.raises(ValueError):
        store.add(store.root)
    picture(folder / ".cache/x.png")
    picture(folder / "out.part.png")
    s = Scan(store, data, [], 0)
    assert s.run() == 1
    old = digest(p)
    store.edit(old, ["Cảnh cũ"])
    picture(p, "blue")
    assert store.file(old) is None
    s.run()
    assert store.file(old) is None
    assert "Cảnh cũ" not in dict(store.tags(digest(p)))
    assert fold(" ĐÁM  MÂY ") == "dam may"


def save(path, data):
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(json.dumps(data), encoding="utf8")


def test_version_links_only_final_assets(env, monkeypatch):
    store, data = env
    monkeypatch.setattr(scan, "media", lambda *args: dict(duration=30))
    output = data.HOME / "outputs"
    output.mkdir()
    jobs = data.WORK / "web_jobs"
    clip = data.SRC / "clip.mp4"
    clip.write_bytes(b"source")
    revision = "a" * 32
    ids = []
    for i in range(4):
        run = f"20261227-123456-abcde{i}"
        out = output / f"Video-{run}.mp4"
        out.write_bytes(bytes([i]))
        ids.append(digest(out))
        if i == 3:
            continue
        save(jobs / f"{run}.done.json", dict(ok=i != 2))
        save(
            jobs / f"{run}.qc.json",
            [dict(expected="Đã sửa", original="Loại bỏ", review=False)],
        )
        story = dict(
            title="Biển",
            speaker=["Ly", "Quỳnh Anh", "Ly"][i],
            review=True,
            scenes=[dict(narration="Đã sửa", timing=dict(parts=["Đã sửa"], cuts=[]))],
        )
        save(
            jobs / f"{run}.library.json",
            dict(
                output=digest(out),
                project="vi-12",
                story=story,
                render=dict(seconds=30, marks=[0], revision=revision),
                selection=[dict(file=str(clip))],
                originals=[digest(clip)],
            ),
        )
    s = Scan(store, data, stable=0, previews=False)
    s.run()
    assert store.get("errors") == "[]"
    assert not store.file(ids[2])
    assert store.file(ids[3]) and not store.related(ids[3])[0]["items"]
    runs = store.related(digest(clip))
    assert {r["speaker"] for r in runs} == {"Ly", "Quỳnh Anh"}
    for r in runs:
        assert r["revision"] == revision
        items = {k["role"]: k for k in r["items"]}
        assert items["B-roll"]["scene"] == 1
        assert store.file(items["Kịch bản"]["id"]).read_text("utf8") == "Đã sửa"
        assert "00:00:30,000" in store.file(items["Phụ đề"]["id"]).read_text("utf8")
    assert subtitle({"scenes": [{}]}, {"marks": [0]}) == ""
    store.file(ids[0]).write_bytes(b"unrelated")
    s.run()
    assert len(store.related(digest(clip))) == 1


def test_bad_srt_never_linked(env):
    store, data = env
    path = data.SRC / "test.srt"
    path.write_text("1\n00:00:01,000 --> 00:00:01,000\nA\n", encoding="utf8")
    Scan(store, data, stable=0).run()
    assert not store.rows()
    assert "test.srt" in store.get("errors")


def test_scheduler_interrupt_and_resume(env, monkeypatch):
    store, data = env
    img = picture(data.SRC / "frame.png")
    Scan(store, data, stable=0).run()
    key = digest(img)
    lib = worker.Library(store=store, autostart=False)
    monkeypatch.setattr(worker, "idle", lambda _: False)
    lib.tick()
    assert "Chờ GPU" in lib.status
    monkeypatch.setattr(worker, "idle", lambda _: True)

    def fake(row):
        assert lib.request.wait(3)
        return ["Đang xử lý"]

    monkeypatch.setattr(lib.ai, "tags", fake)
    t = threading.Thread(target=lib.tick)
    t.start()
    assert lib.analyzing.wait(3)
    with lib.priority():
        assert not lib.analyzing.is_set()
        assert store.rows()[0]["state"] == "pending"
    t.join()
    lib.refresh.clear()
    store.edit(key, remove=["Đã xóa"])
    monkeypatch.setattr(lib.ai, "tags", lambda row: ["Đã xóa", "Đã giữ"])
    lib.tick()
    assert store.rows()[0]["state"] == "done"
    assert "Đã xóa" not in dict(store.tags(key))
    assert "Đã giữ" in dict(store.tags(key))
    assert lib.tick() == 3
    lib.pause(True)
    assert worker.Library(store=store, autostart=False).paused
