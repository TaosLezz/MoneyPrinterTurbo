"""Settings routes: catalogue, live values and a partial save through app/config/config.py."""

from fastapi import Query
from pydantic import BaseModel, Field

from app.studio.errors import StudioError
from app.studio.settings import labels, links, service
from app.studio.settings.catalogue import CATALOGUE, find
from app.controllers.studio import new_router

router = new_router("settings")


class FieldOut(BaseModel):
    path: str
    label: str
    type: str
    default: object = None
    options: list[str] = []
    help: str = ""
    required: bool = False
    min: float | None = None
    max: float | None = None
    costs: str = "none"
    sends: str = "none"
    group: str = ""
    group_label: str = ""
    placeholder: str = ""
    runtime_only: bool = False


class SectionOut(BaseModel):
    id: str
    title: str
    fields: list[FieldOut]


class CatalogueOut(BaseModel):
    sections: list[SectionOut]
    aliases: dict[str, str] = Field(default_factory=dict, description="Old section names → canonical section id")


class ProviderOut(BaseModel):
    id: str
    label: str
    category: str
    ready: bool
    missing: list[str] = Field(description="Catalogue paths of required fields still empty")


class SettingsOut(BaseModel):
    revision: str = Field(description="Hash of config.toml on disk when it was read")
    values: dict = Field(description="Secrets as {set, masked}; secret lists as {count, items}")
    advanced: list[str] = Field(description="Names only, of keys this screen does not manage")
    pending: list[str] = Field(description="Paths whose new value waits for the running video")
    providers: list[ProviderOut] = []


class PatchIn(BaseModel):
    revision: str = Field("", description="Revision the edit was based on (informational)")
    changes: dict = Field(default_factory=dict, description="Only the fields the user edited")
    clear: list[str] = Field(default_factory=list, description="Explicitly emptied secrets or text")


class PatchOut(BaseModel):
    status: str = Field(description="saved | pending")
    revision: str
    pending: list[str] = []
    merged: list[str] = Field(default_factory=list, description="Paths another program changed that were kept")
    message: str


@router.get("/catalogue", response_model=CatalogueOut)
def get_catalogue(lang: str = Query("vi", max_length=8)):
    lang = lang if lang in ("vi", "en") else "vi"
    return CatalogueOut(sections=[
        SectionOut(id=s.id, title=s.title, fields=[
            FieldOut(path=f.path, label=labels.label(f.label_key, lang, f.label), type=f.type, default=f.default,
                     options=list(f.options), help=f.help, required=f.required,
                     min=f.min, max=f.max, costs=f.costs, sends=f.sends,
                     group=f.group, group_label=labels.label(f.group_label_key, lang, f.group_label),
                     placeholder=f.placeholder, runtime_only=f.runtime_only)
            for f in s.fields
        ]) for s in CATALOGUE
    ], aliases=dict(links.ALIASES))


@router.get("", response_model=SettingsOut)
def get_settings():
    return SettingsOut(**service.read_view())


@router.patch("", response_model=PatchOut)
def patch_settings(body: PatchIn):
    try:
        result = service.save(body.changes, body.clear, body.revision)
    except OSError as exc:
        raise StudioError(500, "save_failed", "Không lưu được cài đặt vào máy.",
                          "Kiểm tra quyền ghi vào thư mục chạy ứng dụng, rồi thử lại.") from exc
    if result["status"] == "pending":
        message = "Sẽ được lưu khi video hiện tại xong."
    else:
        message = "Đã lưu."
    return PatchOut(message=message, **result)


# ---- backup -------------------------------------------------------------------------------

from fastapi import Request  # noqa: E402
from fastapi.responses import JSONResponse  # noqa: E402

from app.studio.settings import backup  # noqa: E402


class BackupRowOut(BaseModel):
    path: str
    label: str
    secret: bool
    changed: bool
    incoming: object = None
    now: object = None


class BackupPreviewOut(BaseModel):
    rows: list[BackupRowOut]
    ignored: list[str] = Field(description="Key names in the file that this Studio does not manage; not written")


class BackupApplyIn(BaseModel):
    file_text: str = Field(description="The same file content that was previewed")
    paths: list[str] = Field(description="The fields the user chose to apply")


@router.get("/backup", summary="Export settings as a file (secrets only when asked)")
def export_backup(include_secrets: bool = Query(False)):
    body = backup.export(service.read_raw(), include_secrets)
    name = "moneyprinterturbo-keys.json" if include_secrets else "moneyprinterturbo-settings.json"
    return JSONResponse(body, headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.post("/backup/preview", response_model=BackupPreviewOut)
async def preview_backup(request: Request):
    raw = await request.body()
    incoming, ignored = backup.parse(raw)
    rows = backup.preview(service.read_raw(), incoming)
    return BackupPreviewOut(rows=[BackupRowOut(**r) for r in rows], ignored=ignored)


@router.post("/backup/apply", response_model=PatchOut)
def apply_backup(body: BackupApplyIn):
    incoming, _ = backup.parse(body.file_text.encode("utf-8"))
    chosen = {}
    for p in body.paths:
        if p not in incoming:
            continue
        f = find(p)
        value = incoming[p]
        # An empty secret in a file must not wipe the key on this machine; clearing is a separate action.
        if f.type in ("secret", "secret_list") and not value:
            continue
        chosen[p] = value
    if not chosen:
        return PatchOut(status="saved", revision="", pending=[], merged=[], message="Không có mục nào được chọn.")
    result = service.save(chosen, [], "")
    message = "Sẽ được lưu khi video hiện tại xong." if result["status"] == "pending" else "Đã lưu."
    return PatchOut(message=message, **result)
