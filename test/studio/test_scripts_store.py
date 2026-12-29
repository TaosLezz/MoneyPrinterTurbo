"""Saved scripts: versioned JSON, revision checks, trash, search, import and export."""

import json

import pytest

from app.studio.create import script_store
from app.studio.create.models import ImportIn, ScriptLine, ScriptSaveIn
from app.studio.errors import StudioError


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(script_store, "root", lambda: tmp_path / "scripts")
    return tmp_path / "scripts"


def _body(title="Vàng tăng giá", lines=("Vàng là kim loại quý.", "Giá tăng khi lạm phát cao."), **extra):
    data = dict(title=title, topic="Vàng", lines=[ScriptLine(text=t) for t in lines])
    data.update(extra)
    return ScriptSaveIn(**data)


def test_create_then_update_bumps_revision_and_keeps_created_at(store):
    first = script_store.save(_body())
    assert first.revision == 1 and len(first.id) == 12
    second = script_store.save(_body(title="Vàng tăng giá (sửa)", base_revision=1), first.id)
    assert second.revision == 2 and second.created_at == first.created_at
    assert second.title.endswith("(sửa)")


def test_stale_revision_is_refused_not_overwritten(store):
    first = script_store.save(_body())
    script_store.save(_body(base_revision=1), first.id)
    with pytest.raises(StudioError) as caught:
        script_store.save(_body(title="Từ tab cũ", base_revision=1), first.id)
    assert caught.value.status == 409 and caught.value.code == "revision_conflict"
    assert script_store.get(first.id).title == "Vàng tăng giá"


def test_file_is_versioned_json_with_schema(store):
    record = script_store.save(_body())
    data = json.loads((store / f"{record.id}.json").read_text("utf8"))
    assert data["schema"] == 1 and data["revision"] == 1 and data["lines"][0]["id"]


def test_newer_schema_is_not_shown(store):
    record = script_store.save(_body())
    path = store / f"{record.id}.json"
    data = json.loads(path.read_text("utf8"))
    data["schema"] = 99
    path.write_text(json.dumps(data), encoding="utf8")
    assert script_store.list_scripts().total == 0


def test_search_matches_title_topic_and_lines_case_insensitively(store):
    script_store.save(_body(title="Vàng tăng giá"))
    script_store.save(_body(title="Ngủ", topic="Giấc ngủ", lines=("Con người cần ngủ bảy tiếng.",)))
    assert script_store.list_scripts("VÀNG").total == 1
    assert script_store.list_scripts("bảy tiếng").total == 1
    assert script_store.list_scripts("không có").total == 0


def test_duplicate_gets_new_id_and_copy_suffix(store):
    original = script_store.save(_body())
    copy = script_store.duplicate(original.id)
    assert copy.id != original.id and copy.title.endswith("(bản sao)")
    assert copy.revision == 1 and [item.text for item in copy.lines] == [item.text for item in original.lines]


def test_delete_moves_to_trash_and_nothing_is_lost(store):
    record = script_store.save(_body())
    script_store.delete(record.id)
    assert script_store.list_scripts().total == 0
    trashed = list((store / "trash").glob(f"{record.id}-*.json"))
    assert len(trashed) == 1
    with pytest.raises(StudioError):
        script_store.get(record.id)


def test_bad_ids_are_not_found_and_never_become_paths(store):
    for bad in ("../../etc/passwd", "ABC", "", "a" * 12 + "x"):
        with pytest.raises(StudioError) as caught:
            script_store.get(bad)
        assert caught.value.status == 404


def test_import_text_splits_non_empty_lines_without_saving(store):
    draft = script_store.from_text(ImportIn(text="Dòng một.\n\n   Dòng   hai  \n", title="T"))
    assert [line.text for line in draft.lines] == ["Dòng một.", "Dòng hai"]
    assert script_store.list_scripts().total == 0


def test_export_text_uses_speaker_when_set(store):
    record = script_store.save(_body(lines=()))
    record = script_store.save(ScriptSaveIn(
        title="X", lines=[ScriptLine(speaker="An", text="Chào."), ScriptLine(text="Tạm biệt.")],
        base_revision=1,
    ), record.id)
    assert script_store.export_text(record) == "An: Chào.\nTạm biệt.\n"


def test_reading_time_and_word_count(store):
    stats = script_store.stats([ScriptLine(text="một hai ba bốn"), ScriptLine(text="năm sáu")])
    assert stats.word_count == 6 and stats.line_count == 2
    assert stats.reading_seconds == round(6 / script_store.WORDS_PER_SECOND, 1)
    assert script_store.line_seconds(ScriptLine(text="a b c d", seconds=2.5)) == 2.5


def test_safe_name_keeps_vietnamese_and_strips_separators():
    assert script_store.safe_name("Vàng: tăng/giá?") == "Vàng-tăng" + "giá"
    assert script_store.safe_name("   ") == "kich-ban"


def test_too_many_lines_is_refused_by_the_model(store):
    lines = [ScriptLine(text="x") for _ in range(script_store.MAX_LINES + 1)]
    with pytest.raises(ValueError):  # pydantic ValidationError is a ValueError
        ScriptSaveIn(title="x", lines=lines)


def test_trash_lists_and_restores(store):
    record = script_store.save(_body())
    script_store.delete(record.id)
    rows = script_store.list_trash()
    assert len(rows) == 1 and rows[0]["script_id"] == record.id
    restored = script_store.restore(rows[0]["trash_id"])
    assert restored.id == record.id and restored.title == "Vàng tăng giá"
    assert script_store.list_trash() == []


def test_restore_refuses_when_the_id_is_taken_and_bad_ids(store):
    record = script_store.save(_body())
    script_store.delete(record.id)
    again = script_store.save(_body(title="Mới"))  # new id, not the same one
    trash_id = script_store.list_trash()[0]["trash_id"]
    script_store.restore(trash_id)
    with pytest.raises(StudioError) as caught:
        script_store.restore(trash_id)
    assert caught.value.status in (404, 409)
    with pytest.raises(StudioError):
        script_store.restore("../../secret-1")
    assert again.id != record.id
