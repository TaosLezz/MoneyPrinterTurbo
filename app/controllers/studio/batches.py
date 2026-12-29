"""One topic, several videos: /api/v1/studio/batches. See app/studio/batches.py."""

from app.controllers.studio import new_router
from app.studio import batches as service

router = new_router("batches")


@router.get("", response_model=list[service.BatchSummary], summary="Batches, newest first")
def list_batches() -> list[service.BatchSummary]:
    return service.list_batches()


@router.post("", response_model=service.BatchDetail, summary="Write ideas for a batch of films from one topic")
def create(body: service.BatchIn) -> service.BatchDetail:
    return service.create(body)


@router.get("/{batch_id}", response_model=service.BatchDetail, summary="One batch, item by item")
def get(batch_id: str) -> service.BatchDetail:
    return service.get(batch_id)


@router.post("/{batch_id}/build", response_model=service.BatchDetail, summary="Build the ideas, one video after another")
def build(batch_id: str, body: service.BuildIn) -> service.BatchDetail:
    return service.build(batch_id, body)


@router.post("/{batch_id}/items", response_model=service.BatchDetail, summary="Add one more video to the batch")
def add_item(batch_id: str, body: service.ItemIn) -> service.BatchDetail:
    return service.add_item(batch_id, body)


@router.patch("/{batch_id}/items/{n}", response_model=service.BatchDetail, summary="Change the idea of a video not built yet")
def edit_item(batch_id: str, n: int, body: service.ItemEdit) -> service.BatchDetail:
    return service.edit_item(batch_id, n, body)


@router.delete("/{batch_id}/items/{n}", response_model=service.BatchDetail, summary="Remove a video not built yet")
def remove_item(batch_id: str, n: int) -> service.BatchDetail:
    return service.remove_item(batch_id, n)


@router.post("/{batch_id}/cancel", response_model=service.BatchDetail, summary="Stop the rest of the batch")
def cancel(batch_id: str) -> service.BatchDetail:
    return service.cancel(batch_id)


@router.post("/{batch_id}/items/{n}/cancel", response_model=service.BatchDetail, summary="Stop one video")
def cancel_item(batch_id: str, n: int) -> service.BatchDetail:
    return service.cancel_item(batch_id, n)


@router.post("/{batch_id}/items/{n}/retry", response_model=service.BatchDetail, summary="Build again one video that failed")
def retry(batch_id: str, n: int) -> service.BatchDetail:
    return service.retry(batch_id, n)


@router.post("/angles", response_model=service.AnglesOut,
             summary="Different angles for one topic, written by the configured writer (409 when none is ready)")
def angles(body: service.AnglesIn) -> service.AnglesOut:
    return service.angles(body)
