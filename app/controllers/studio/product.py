"""Product ad routes: options, start a durable ad, follow it, results and history."""

from app.controllers.studio import new_router
from app.studio.cartoons import product as service
from app.studio.cartoons.product import ProductOptions, ProductResult, ProductStart
from app.studio.contracts import Job

router = new_router("product")


@router.get("/options", response_model=ProductOptions, operation_id="product_options",
            summary="Styles, choices, limits and what this machine can run")
def options() -> ProductOptions:
    return service.options()


@router.post("/start", response_model=Job, operation_id="product_start",
             summary="Make one product ad from an uploaded photo (background run, idempotent)")
def start(body: ProductStart) -> Job:
    return service.start(body)


@router.get("/runs/{local}", response_model=Job, operation_id="product_run_get",
            summary="State, stage and frames done of one ad run")
def run(local: str) -> Job:
    return service.job(local)


@router.post("/runs/{local}/cancel", response_model=Job, operation_id="product_run_cancel",
             summary="Stop the run and everything it started")
def cancel(local: str) -> Job:
    return service.cancel(local)


@router.get("/results/{result_id}", response_model=ProductResult, operation_id="product_result_get",
            summary="One finished ad with its direction or selection")
def result(result_id: str) -> ProductResult:
    return service.result(result_id)


@router.get("/history", response_model=list[ProductResult], operation_id="product_history",
            summary="Finished ads, newest first")
def history() -> list[ProductResult]:
    return service.history()
