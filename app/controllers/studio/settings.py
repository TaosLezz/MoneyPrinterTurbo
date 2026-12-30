"""Settings routes: catalogue, live values and a partial save through app/config/config.py."""

from typing import Literal

from fastapi import Query
from pydantic import BaseModel, ConfigDict, Field

from app.studio.errors import StudioError
from app.studio.settings import desktop, labels, links, service
from app.studio.settings.catalogue import CATALOGUE, all_fields, find
from app.controllers.studio import new_router

router = new_router("settings")


class FieldOut(BaseModel):
    path: str
    label: str
    type: str
    default: object = None
    options: list[str] = []
    unset_ok: bool = Field(False, description="A null value removes the key (the first choice is the app default)")
    option_labels: dict[str, str] = Field(default_factory=dict, description="Name shown for an option id, when the id is a provider")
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


class ServiceRegion(BaseModel):
    id: str
    base_url: str
    key_url: str
    docs_url: str


class ProviderEntryOut(BaseModel):
    regions: list[ServiceRegion] = []
    references: dict[str, str] = {}
    material_group: str = ""
    id: str
    label: str
    section: str = Field(description="Section that lists it: llm | tts | material")
    has_fields: bool = Field(description="False: nothing to fill in on this screen; the row still selects it")
    lane: str = Field("", description="free: free or on this machine | recommended: suggested first | '' otherwise")
    help: str = Field("", description="One plain sentence on what the provider is, from the old guide text")
    key_url: str = Field("", description="Where to get a key (Lấy khóa ở đâu); empty when unknown")
    tip: str = Field("", description="LLM only: one short tip on what to fill in (llm_help.provider_tip)")
    badge: str = Field("", description="Material only, from registry data: free | local | paid | price_unknown ('' for other sections)")
    needs_key: bool = Field(False, description="Material only: the registry lists an API key for it")


class CatalogueOut(BaseModel):
    sections: list[SectionOut]
    providers: list[ProviderEntryOut] = []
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
    model_config = ConfigDict(extra="forbid")

    revision: str = Field("", description="Revision the edit was based on (informational)")
    changes: dict = Field(default_factory=dict, description="Only the fields the user edited; null removes the key of a field marked unset_ok")
    clear: list[str] = Field(default_factory=list, description="Explicitly emptied secrets or text")
    remove: dict[str, list[int]] = Field(default_factory=dict,
                                         description="Single items to delete from a key list, by position")
    confirm_hosts: list[str] = Field(default_factory=list,
                                     description="Hosts the person confirmed for a stored key (key_to_new_host)")


class PatchOut(BaseModel):
    status: str = Field(description="saved | pending")
    revision: str
    pending: list[str] = []
    merged: list[str] = Field(default_factory=list, description="Paths another program changed that were kept")
    message: str


def _option_labels(field) -> dict[str, str]:
    """Provider ids are shown with the label the voice screens use, never the raw id."""
    if field.path == "app.useapi_music_model":
        from app.services import useapi_music

        return useapi_music.MODELS
    if field.path == "ui.tts_server":
        from app.providers.tts.registry import TTS_PROVIDER_REGISTRY

        return {p.provider_id: p.label for p in TTS_PROVIDER_REGISTRY}
    return {}


@router.get("/catalogue", response_model=CatalogueOut)
def get_catalogue(lang: str = Query("vi", max_length=8)):
    lang = lang if lang in ("vi", "en") else "vi"
    return CatalogueOut(sections=[
        SectionOut(id=s.id, title=s.title, fields=[
            FieldOut(path=f.path, label=labels.label(f.label_key, lang, f.label), type=f.type, default=f.default,
                     options=[str(o) for o in f.options], unset_ok=f.unset_ok, option_labels=_option_labels(f),
                     help=f.help, required=f.required,
                     min=f.min, max=f.max, costs=f.costs, sends=f.sends,
                     group=f.group, group_label=labels.label(f.group_label_key, lang, f.group_label),
                     placeholder=f.placeholder, runtime_only=f.runtime_only)
            for f in s.fields
        ]) for s in CATALOGUE
    ], providers=_provider_entries(), aliases=dict(links.ALIASES))


# Providers the old settings page put first (the top of its LLM list and its featured video sources).
RECOMMENDED_LLM = ("moonshot", "kimi_code")
FREE_TTS_GROUPS = ("TTS No Key Required", "TTS Self Hosted")


def _lane_llm(provider_id: str, category: str) -> str:
    if category == "local":
        return "free"
    return "recommended" if provider_id in RECOMMENDED_LLM else ""


def _lane_material(spec, badge: str) -> str:
    if badge in ("free", "local"):
        return "free"
    return "recommended" if spec.featured else ""


def _badge_material(spec) -> str:
    from app.studio.classic.charges import FREE_MATERIAL, MATERIAL_CHARGES

    if spec.group == "local":
        return "local"
    if spec.provider_id in FREE_MATERIAL:
        return "free"
    if spec.provider_id in MATERIAL_CHARGES:
        return "paid"
    return "price_unknown"


def _provider_entries() -> list[ProviderEntryOut]:
    """Every provider the screen can select with ?provider=, including the ones that need no key."""
    from app.models.llm_provider import LLM_PROVIDER_CATEGORIES, LLM_PROVIDER_REGISTRY
    from app.providers.material.registry import MATERIAL_PROVIDER_REGISTRY
    from app.providers.tts.registry import TTS_PROVIDER_REGISTRY

    with_fields = {(f.group) for f in all_fields()}
    from app.studio.settings import provider_help
    from app.studio.settings.llm_help import provider_tip

    out = [ProviderEntryOut(id=p.provider_id, label=p.default_label, section="llm",
                            has_fields=p.provider_id in with_fields,
                            lane=_lane_llm(p.provider_id, LLM_PROVIDER_CATEGORIES.get(p.provider_id, "")),
                            regions=[ServiceRegion(id=e.endpoint_id, base_url=e.base_url, key_url=e.api_key_url,
                                                   docs_url=e.model_docs_url) for e in p.service_endpoints],
                            key_url=p.effective_api_key_url(), tip=provider_tip(p.provider_id))
           for p in LLM_PROVIDER_REGISTRY]
    out += [ProviderEntryOut(id=p.provider_id, label=p.label, section="tts",
                             has_fields=p.provider_id in with_fields,
                             lane="free" if p.group in FREE_TTS_GROUPS else "")
            for p in TTS_PROVIDER_REGISTRY]
    for p in MATERIAL_PROVIDER_REGISTRY:
        badge = _badge_material(p)
        sentence, url = provider_help.for_provider("material", p.provider_id)
        out.append(ProviderEntryOut(id=p.provider_id, label=p.default_label, section="material",
                                    has_fields=p.provider_id in with_fields, lane=_lane_material(p, badge),
                                    references=provider_help.material_links(p.provider_id), material_group=p.group,
                                    help=sentence, key_url=url, badge=badge, needs_key=bool(p.key_list_field)))
    out.append(ProviderEntryOut(id="sonilo", label="Sonilo (nhạc nền theo video)", section="material",
                                has_fields=True, lane="",
                                help="Nhạc nền do AI tạo theo nội dung từng video."))
    return out


@router.get("", response_model=SettingsOut)
def get_settings():
    return SettingsOut(**service.read_view())


@router.patch("", response_model=PatchOut)
def patch_settings(body: PatchIn):
    try:
        result = service.save(body.changes, body.clear, body.revision, body.remove, body.confirm_hosts)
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
    model_config = ConfigDict(extra="forbid")

    file_text: str = Field(description="The same file content that was previewed")
    paths: list[str] = Field(description="The fields the user chose to apply")


@router.get("/backup", summary="Export settings: studio file (no secrets) or the old key file (secrets, after confirm)")
def export_backup(format: str = Query("settings", pattern="^(settings|keys)$"), confirm: bool = Query(False)):
    from app.config import config as app_config

    raw = service.read_raw()
    if format == "keys":
        # The key file holds credentials: only after an explicit confirmation of this action.
        if not confirm:
            raise StudioError(422, "confirm_required", "Tệp khóa chứa mật khẩu và khóa API.",
                              "Xác nhận xuất khóa, rồi thử lại.")
        body = backup.export_keys(raw, str(app_config.project_version))
        name = "moneyprinterturbo-keys.json"
    else:
        body = backup.export(raw, False)
        name = "moneyprinterturbo-settings.json"
    return JSONResponse(body, headers={"Content-Disposition": f'attachment; filename="{name}"'})


class PresetInvalidOut(BaseModel):
    field: str
    reason: str


class PresetPreviewOut(BaseModel):
    params: dict = Field(description="Generation settings of the old preset; not written to configuration")
    count: int
    unknown: list[str] = Field(default_factory=list, description="Names the Studio does not know; not applied")
    excluded: list[str] = Field(default_factory=list, description="Local file fields; never applied")
    invalid: list[PresetInvalidOut] = Field(default_factory=list, description="Values out of range; not applied")
    note: str = "Thiết lập này dùng trên trang Tạo video, không thay đổi cài đặt."


@router.post("/backup/creation-params/preview", response_model=PresetPreviewOut, operation_id="settings_creation_params_preview")
async def preview_preset(request: Request):
    report = backup.read_preset_report(await request.body())
    return PresetPreviewOut(
        params=report["params"], count=report["count"], unknown=report["unknown"],
        excluded=report["excluded"], invalid=[PresetInvalidOut(**i) for i in report["invalid"]],
    )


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


# ---- connection test, model lists, logins, caches, studio status ---------------------------

from app.studio.settings import caches, connection, models, oauth, studio_status  # noqa: E402


class ConnectionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: str = Field(description="LLM provider id, as the screen shows it")
    confirm_paid: bool = Field(False, description="Required: the test may be billed by the provider")


class ConnectionOut(BaseModel):
    id: str
    provider: str
    state: str = Field(description="running | done | cancelled | timeout")
    ok: bool | None = None
    message: str = ""
    elapsed_seconds: float | None = None


@router.post("/connection/llm", response_model=ConnectionOut, operation_id="settings_start_llm_test",
             summary="Start a connection test for an LLM provider (billed; needs confirm_paid)")
def start_llm_test(body: ConnectionIn):
    return ConnectionOut(**connection.start_llm_test(body.provider, body.confirm_paid))


@router.get("/connection/{job_id}", response_model=ConnectionOut, operation_id="settings_get_llm_test")
def get_llm_test(job_id: str):
    return ConnectionOut(**connection.get_test(job_id))


@router.post("/connection/{job_id}/cancel", response_model=ConnectionOut, operation_id="settings_cancel_llm_test")
def cancel_llm_test(job_id: str):
    return ConnectionOut(**connection.cancel_test(job_id))


class ModelListOut(BaseModel):
    supported: bool
    models: list[str] = []
    reason: str = ""
    error: bool = False


@router.get("/models/{kind}", response_model=ModelListOut, operation_id="settings_model_list",
            summary="Models of a provider: kind = llm | tts | video | image. Free input always stays possible.")
def list_models(kind: str, provider: str = Query(..., min_length=1, max_length=120)):
    if kind == "llm":
        return ModelListOut(**models.list_llm_models(provider))
    if kind in ("tts", "video", "image"):
        return ModelListOut(**models.list_media_models(kind, provider))
    raise StudioError(404, "unknown_kind", "Không có loại model này.", "Tải lại trang cài đặt.")


class LoginStateOut(BaseModel):
    provider: str
    connected: bool
    authorized: bool
    account: str = ""
    pending: bool = False
    user_code: str = Field("", description="Short code for the device flows (Codex, Kimi)")
    open_url: str = Field("", description="Address the person opens to approve the login")
    level: str = Field("", description="success | warning | error | empty")
    message: str = ""
    error: str = ""


class LoginStartIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    region: str = Field("", max_length=32, description="Kimi Code region id; empty = default")


@router.get("/logins/{provider}", response_model=LoginStateOut, operation_id="settings_login_status")
def login_status(provider: str):
    return LoginStateOut(**oauth.status(provider))


@router.post("/logins/{provider}/start", response_model=LoginStateOut, operation_id="settings_login_start")
def login_start(provider: str, body: LoginStartIn | None = None):
    return LoginStateOut(**oauth.start(provider, (body.region if body else "")))


@router.post("/logins/{provider}/poll", response_model=LoginStateOut, operation_id="settings_login_poll")
def login_poll(provider: str):
    return LoginStateOut(**oauth.poll(provider))


@router.post("/logins/{provider}/cancel", response_model=LoginStateOut, operation_id="settings_login_cancel")
def login_cancel(provider: str):
    return LoginStateOut(**oauth.cancel(provider))


@router.post("/logins/{provider}/disconnect", response_model=LoginStateOut, operation_id="settings_login_disconnect")
def login_disconnect(provider: str):
    return LoginStateOut(**oauth.disconnect(provider))


class CacheOut(BaseModel):
    cache: str
    file_count: int
    total_size: int
    oldest_mtime: float | None = None


class CachesOut(BaseModel):
    caches: list[CacheOut]
    ranges: list[int | None]


class CacheClearIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    max_age_days: int | None = Field(None, description="None = everything; otherwise 7, 30 or 90")
    confirm: bool = Field(False, description="Required before anything is deleted")


class CacheClearOut(BaseModel):
    cache: str
    deleted_count: int
    deleted_size: int
    failed_count: int
    before_count: int


@router.get("/caches", response_model=CachesOut, operation_id="settings_caches")
def list_caches():
    return CachesOut(**caches.overview())


@router.post("/caches/{cache}/clear", response_model=CacheClearOut, operation_id="settings_cache_clear")
def clear_cache(cache: str, body: CacheClearIn):
    return CacheClearOut(**caches.clear(cache, body.max_age_days, body.confirm))


class StudioStatusOut(BaseModel):
    web_port: int | None = None
    gpu: dict | None
    capabilities: list[dict]
    vn_folders: list[dict]
    comfyui: dict
    desktop: dict
    settings_link: str


@router.get("/studio", response_model=StudioStatusOut, operation_id="settings_studio_status",
            summary="Read-only: GPU, Ollama, FFmpeg, Vietnamese studio folders. Nothing is changed here.")
def read_studio_status():
    return StudioStatusOut(**studio_status.view())


class DesktopStorageOut(BaseModel):
    available: bool
    current: str
    configured: str
    can_open: bool = False
    can_pick: bool
    busy: bool
    restart_needed: bool


class DesktopStorageIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str = Field(min_length=1, max_length=1024)


@router.get("/desktop-storage", response_model=DesktopStorageOut, operation_id="settings_desktop_storage",
            summary="Storage folder of the desktop app (read only outside the desktop app)")
def get_desktop_storage():
    return desktop.state()


@router.put("/desktop-storage", response_model=DesktopStorageOut, operation_id="settings_save_desktop_storage",
            summary="Save the storage folder of the desktop app (refused while a video runs)")
def put_desktop_storage(body: DesktopStorageIn):
    return desktop.save(body.path)


class CheckOut(BaseModel):
    ok: bool
    message: str


@router.post("/checks/{check_id}", response_model=CheckOut, operation_id="settings_run_music_check",
             summary="Free connection check of a background-music service (no credits, no music made)")
def run_music_check(check_id: str):
    from app.studio.settings import music_checks

    result = music_checks.run(check_id)
    return CheckOut(ok=result.ok, message=result.message)


class FolderActionOut(BaseModel):
    path: str


@router.post("/desktop-storage/{action}", response_model=FolderActionOut)
def desktop_folder_action(action: Literal["open", "pick"]):
    return desktop.native_action(action)
