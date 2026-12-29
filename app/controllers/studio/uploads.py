"""POST /api/v1/studio/uploads/{purpose} and DELETE /api/v1/studio/uploads/{upload_id}."""

from fastapi import File, Request, UploadFile
from pydantic import BaseModel

from app.controllers.studio import new_router
from app.studio import uploads as service
from app.studio.contracts import MediaRef
from app.studio.errors import StudioError

router = new_router("uploads")
MAX_OVERHEAD = 1024 * 1024  # multipart framing allowance above the purpose limit


class UploadResult(BaseModel):
    id: str
    purpose: str
    media: MediaRef
    original_name: str


@router.post("/{purpose}", response_model=UploadResult, operation_id="studio_upload_create",
             summary="Send one file for a Studio purpose")
def create(purpose: str, request: Request, file: UploadFile = File(...)) -> UploadResult:
    info = service.purpose_info(purpose)
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > info.limit + MAX_OVERHEAD:
        raise StudioError(413, "upload_too_large", f"{info.label} lớn hơn {info.limit // (1024 * 1024)} MB.",
                          "Nén hoặc cắt file nhỏ hơn rồi thử lại.")
    record = service.store(purpose, file.filename, file.file)
    return UploadResult(id=record["id"], purpose=purpose, media=service.media_ref(record),
                        original_name=record["name"])


@router.delete("/{upload_id}", status_code=204, operation_id="studio_upload_delete",
               summary="Remove an upload that is no longer needed")
def remove(upload_id: str) -> None:
    service.delete(upload_id)
    return None
