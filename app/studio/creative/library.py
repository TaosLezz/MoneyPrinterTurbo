"""The 3D model library for the Creative Engine: list, add from an upload, delete, usage.

Logic stays in ``app/creative/models.py`` (checks, starter set, storage). This module only maps
it to the Studio: an upload (purpose ``model_3d``) is checked and copied, and delete removes
exactly that model's own files, never the folder above it.
"""

from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, Field

from app.creative import models as engine
from app.studio import media as media_service
from app.studio import uploads
from app.studio.errors import StudioError

LICENCES = {
    "unknown": "Chưa rõ",
    "CC0": "CC0: dùng tự do",
    "CC-BY": "CC BY: phải ghi tên tác giả",
    "own": "Tôi tự làm",
    "purchased": "Tôi đã mua bản quyền",
}


class ModelItem(BaseModel):
    id: str
    name: str
    height: float | None
    actions: list[str]
    licence: str
    licence_label: str
    author: str
    source: str
    credit: str = Field("", description="The credit a published video owes; empty when none")
    triangles: int
    skinned: bool
    bytes: int
    added: str
    preview: dict | None = Field(None, description="Preview picture; null until the engine writes one")


class AddIn(BaseModel):
    upload_id: str
    name: str = Field("", max_length=80, description="Empty takes the file's name")
    licence: str = "unknown"
    author: str = Field("", max_length=120)
    source: str = Field("", max_length=500)
    height: float | None = Field(None, gt=0, le=200, description="Real standing height in metres")


class Guide(BaseModel):
    licences: dict[str, str]
    max_megabytes: int
    max_triangles: int
    max_texture_pixels: int
    formats: list[str]
    tips: list[str]


def _item(entry: engine.Entry) -> ModelItem:
    return ModelItem(
        id=entry.id, name=entry.name, height=entry.height,
        actions=[a.name for a in entry.actions], licence=entry.licence,
        licence_label=LICENCES.get(entry.licence, entry.licence), author=entry.author,
        source=entry.source, credit=entry.credit, triangles=entry.triangles, skinned=entry.skinned,
        bytes=entry.bytes, added=entry.added, preview=None,
    )


def list_models() -> list[ModelItem]:
    return [_item(e) for e in engine.entries().values()]


def add(body: AddIn) -> ModelItem:
    path: Path = uploads.resolve_upload(body.upload_id, "model_3d")
    name = body.name.strip()
    # Keep the unique upload id for unnamed models so equal filenames cannot overwrite one another.
    model_id = None if name else path.stem
    if not name:
        name = Path(uploads.load(body.upload_id)["name"]).stem[:80].strip()
    try:
        entry = engine.add(path.read_bytes(), name, body.licence, id=model_id, author=body.author,
                           source=body.source, height=body.height)
    except engine.ModelError as exc:
        raise StudioError(422, "model_invalid", str(exc),
                          "Chọn file .glb khác hoặc mở file trong Blender rồi xuất lại dạng glTF Binary.") from None
    except ValueError as exc:
        raise StudioError(422, "model_invalid", str(exc), "Kiểm tra giấy phép và các trường đã nhập.") from None
    uploads.delete(body.upload_id)
    return _item(entry)


def delete(id: str) -> None:
    """Remove this model's own files: its .glb and its model.json. The folder goes only if empty."""
    try:
        entry = engine.get(id)
    except engine.ModelError:
        raise StudioError(404, "not_found", "Không tìm thấy mẫu 3D này.") from None
    folder = entry.path.parent
    for file in (entry.path, folder / "model.json"):
        if file.is_file() and not file.is_symlink():
            file.unlink()
    try:
        folder.rmdir()
    except OSError:
        pass  # something else lives there: leave it


def guide() -> Guide:
    return Guide(
        licences=LICENCES,
        max_megabytes=100,
        max_triangles=engine.MAX_TRIANGLES,
        max_texture_pixels=engine.MAX_PIXELS,
        formats=[".glb"],
        tips=[
            "Chỉ dùng file .glb (glTF 2.0). Với .fbx, .obj hoặc .blend, mở bằng Blender rồi xuất lại dạng glTF Binary.",
            "Ghi rõ giấy phép. Mẫu CC BY phải ghi tên tác giả; video đăng lên sẽ có dòng ghi công.",
            "Nhập chiều cao thật (mét) để các cảnh có người hay vật được đúng tỉ lệ.",
            "Mẫu chưa rõ giấy phép chỉ nên dùng để thử, đừng đăng.",
        ],
    )


def starter_names() -> list[str]:
    """What the starter set would add. Nothing is downloaded by this call."""
    return [row[1] for row in engine.STARTER]


def starter() -> list[ModelItem]:
    """Download the starter set. An explicit action of the user only; the network is used here."""
    try:
        return [_item(e) for e in engine.starter()]
    except (OSError, ValueError) as exc:
        raise StudioError(502, "starter_unavailable", f"Chưa tải được mẫu: {exc}",
                          "Kiểm tra kết nối mạng rồi thử lại.") from None


class TrialOption(BaseModel):
    key: str
    label: str


class TrialOptions(BaseModel):
    places: list[TrialOption]
    times: list[TrialOption]


class TrialIn(BaseModel):
    place: str = Field(max_length=20)
    time: str = Field(max_length=20)


class TrialOut(BaseModel):
    token: str = Field(description="Storyboard token for /creative/storyboards/{token} and the scenes tab")


def trial_options() -> TrialOptions:
    from app.creative.director import trial

    return TrialOptions(
        places=[TrialOption(key=k, label=v) for k, v in trial.PLACES.items()],
        times=[TrialOption(key=k, label=v) for k, v in trial.TIMES.items()],
    )


def make_trial(id: str, body: TrialIn) -> TrialOut:
    """Write the trial storyboard (no render, the same as the old page). The film is built later from the scenes tab."""
    from app.creative.director import trial
    from app.studio.creative import boards as boards_service

    if body.place not in trial.PLACES or body.time not in trial.TIMES:
        raise StudioError(422, "invalid_choice", "Chọn khung cảnh và thời điểm có trong danh sách.",
                          "Mở lại danh sách và chọn lại.")
    try:
        engine.get(id)  # raises when the model is not in the library
    except (engine.ModelError, KeyError, ValueError, OSError):
        raise StudioError(404, "not_found", "Không tìm thấy mẫu này.", "Tải lại trang rồi chọn mẫu khác.") from None
    videos = media_service.root_path("creative-videos")
    path = trial.save(videos, id, body.place, body.time)
    rel = path.relative_to(videos).as_posix()
    return TrialOut(token=boards_service._encode(f"videos/{rel}"))


class KitItem(BaseModel):
    name: str
    summary: str


def kits() -> list[KitItem]:
    """The kits whose files are on this machine, with the one-line summary each module gives."""
    from app.creative import kits as kit_modules

    return [KitItem(name=name, summary=str(getattr(module, "SUMMARY", ""))) for name, module in
            kit_modules.available().items()]
