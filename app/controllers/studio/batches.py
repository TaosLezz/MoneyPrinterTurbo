"""One batch model for the Studio: /api/v1/studio/batches. See app/studio/batches.py."""

from app.controllers.studio import new_router
from app.studio import batches as service

router = new_router("batches")


@router.get("", response_model=list[service.BatchSummary], summary="Batches, newest first")
def list_batches() -> list[service.BatchSummary]:
    return service.list_batches()


@router.post("", response_model=service.BatchDetail, summary="Start a batch of films from one topic")
def create(body: service.BatchIn) -> service.BatchDetail:
    return service.create(body)


@router.get("/{batch_id}", response_model=service.BatchDetail, summary="One batch, item by item")
def get(batch_id: str) -> service.BatchDetail:
    return service.get(batch_id)


@router.post("/{batch_id}/cancel", response_model=service.BatchDetail, summary="Stop the rest of the batch")
def cancel(batch_id: str) -> service.BatchDetail:
    return service.cancel(batch_id)


@router.post("/{batch_id}/items/{n}/retry", response_model=service.BatchDetail, summary="Write or build again one item")
def retry(batch_id: str, n: int) -> service.BatchDetail:
    return service.retry(batch_id, n)
