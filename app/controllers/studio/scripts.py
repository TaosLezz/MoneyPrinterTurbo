"""Script routes: the saved scripts, text import and export, the LLM writer and LoomLoom runs."""

import json
import re
import sys
from typing import Literal
from urllib.parse import quote

from fastapi import Path, Query, Response

from app.controllers.studio import new_router
from app.studio.create import loomloom_scripts, script_store
from app.studio.errors import StudioError, not_found
from app.studio.create import scripts as script_service
from app.studio.create.models import (
    GenerateIn,
    GenerateOut,
    GenerateProblem,
    GenerateRun,
    ImportIn,
    LoomQuoteIn,
    LoomQuoteOut,
    LoomRunIn,
    LoomRunOut,
    ScriptBody,
    ScriptOptions,
    ScriptPage,
    ScriptRecord,
    ScriptSaveIn,
    ScriptStats,
    TrashItem,
    TrashPage,
)

router = new_router("scripts")
SCRIPT_ID = Path(..., pattern=r"^[a-f0-9]{12}$", description="Saved script id")
RUN_ID = Path(..., min_length=1, max_length=120, description="LoomLoom run id")


@router.get("/options", response_model=ScriptOptions, summary="Writer readiness and the script options")
def get_options() -> ScriptOptions:
    return script_service.options()


@router.post("/import-text", response_model=ScriptBody, summary="Plain text → script lines (not saved yet)")
def post_import_text(body: ImportIn) -> ScriptBody:
    return script_store.from_text(body)


@router.post("/estimate", response_model=ScriptStats, summary="Word count and reading time of a draft")
def post_estimate(body: ScriptBody) -> ScriptStats:
    return script_store.stats(body.lines)


@router.get("", response_model=ScriptPage, summary="Saved scripts, newest first, with search")
def list_scripts(
    q: str = Query("", max_length=200),
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
) -> ScriptPage:
    return script_store.list_scripts(q, offset, limit)


@router.post("", response_model=ScriptRecord, status_code=201, summary="Save a new script")
def create_script(body: ScriptSaveIn) -> ScriptRecord:
    return script_store.save(body, None)


@router.get("/trash", response_model=TrashPage, summary="Deleted scripts that can be restored")
def list_trash() -> TrashPage:
    rows = script_store.list_trash()
    return TrashPage(items=[TrashItem(**row) for row in rows], total=len(rows))


@router.post("/trash/{trash_id}/restore", response_model=ScriptRecord, summary="Restore a deleted script")
def restore_script(trash_id: str = Path(..., min_length=14, max_length=40)) -> ScriptRecord:
    return script_store.restore(trash_id)


@router.get("/{script_id}", response_model=ScriptRecord, summary="One saved script")
def get_script(script_id: str = SCRIPT_ID) -> ScriptRecord:
    return script_store.get(script_id)


@router.put("/{script_id}", response_model=ScriptRecord, summary="Save changes; needs base_revision")
def update_script(body: ScriptSaveIn, script_id: str = SCRIPT_ID) -> ScriptRecord:
    return script_store.save(body, script_id)


@router.post("/{script_id}/duplicate", response_model=ScriptRecord, status_code=201, summary="Copy a script")
def duplicate_script(script_id: str = SCRIPT_ID) -> ScriptRecord:
    return script_store.duplicate(script_id)


@router.delete("/{script_id}", status_code=204, summary="Move a script to the trash")
def delete_script(script_id: str = SCRIPT_ID) -> Response:
    script_store.delete(script_id)
    return Response(status_code=204)


@router.get("/{script_id}/export", summary="Export as txt or json")
def export_script(
    script_id: str = SCRIPT_ID,
    format: Literal["txt", "json"] = Query("txt"),  # noqa: A002 - the query name is part of the API
) -> Response:
    record = script_store.get(script_id)
    stem = script_store.safe_name(record.title)
    if format == "json":
        body = record.model_dump_json(indent=1)
        media = "application/json; charset=utf-8"
    else:
        body = script_store.export_text(record)
        media = "text/plain; charset=utf-8"
    name = f"{stem}.{format}"
    disposition = f"attachment; filename=\"{stem.encode('ascii', 'ignore').decode() or 'kich-ban'}.{format}\"; filename*=UTF-8''{quote(name)}"
    return Response(content=body, media_type=media, headers={"Content-Disposition": disposition})


# --- LoomLoom ------------------------------------------------------------------------

@router.post("/loomloom/quote", response_model=LoomQuoteOut, summary="Quote a LoomLoom script batch (no charge)")
def loomloom_quote(body: LoomQuoteIn) -> LoomQuoteOut:
    return loomloom_scripts.quote(body)


@router.post("/loomloom/runs", response_model=LoomRunOut, summary="Run a quoted batch (charges, once per quote)")
def loomloom_run(body: LoomRunIn) -> LoomRunOut:
    return loomloom_scripts.run(body)


@router.get("/loomloom/runs/{run_id}", response_model=LoomRunOut, summary="Status and candidates of a run")
def loomloom_status(run_id: str = RUN_ID) -> LoomRunOut:
    return loomloom_scripts.status(run_id)


@router.post("/loomloom/runs/{run_id}/resume", response_model=LoomRunOut, summary="Resume checking a paused run")
def loomloom_resume(run_id: str = RUN_ID) -> LoomRunOut:
    return loomloom_scripts.resume(run_id)


@router.delete("/loomloom/runs/{run_id}", status_code=204, summary="Stop tracking a run here (does not cancel it)")
def loomloom_forget(run_id: str = RUN_ID) -> Response:
    loomloom_scripts.forget(run_id)
    return Response(status_code=204)


# --- script writing as a cancellable background job ------------------------------------

GENERATE_ENGINE = "script-writer"


def _generate_folder(job_id: str):
    from app.studio import background

    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,159}", job_id):
        raise not_found("lượt viết này")
    folder = background.engine_dir(GENERATE_ENGINE) / job_id
    if not folder.is_dir():
        raise not_found("lượt viết này")
    return folder


def _generate_view(folder) -> GenerateRun:
    from app.studio import background

    record = background.read_record(folder)
    state = background.derive_state(folder, record)
    result = None
    problem = None
    if state == "done" or state == "failed":
        text, _ = background.tail(folder, lines=5)
        for line in reversed(text.splitlines()):
            if line.startswith("RESULT "):
                try:
                    answer = json.loads(line[len("RESULT "):])
                except ValueError:
                    break
                if answer.get("ok"):
                    result = GenerateOut(**answer["result"])
                    state = "done"
                else:
                    problem = GenerateProblem(**answer["problem"])
                    state = "failed"
                break
        else:
            problem = GenerateProblem(code="script_failed", message="Chưa viết được kịch bản.",
                                      hint="Thử lại sau.")
    if state == "cancelled" or state == "interrupted" and problem is None:
        problem = GenerateProblem(
            code="cancelled" if state == "cancelled" else "interrupted",
            message="Đã dừng việc viết kịch bản." if state == "cancelled" else "Việc viết kịch bản bị gián đoạn.",
            hint="Bấm Viết lại để thử lần nữa.")
    return GenerateRun(job_id=folder.name, state=state, result=result, problem=problem)


@router.post("/generate", response_model=GenerateRun, status_code=202,
             summary="Start writing a script with the configured LLM (background, cancellable)")
def start_generate(body: GenerateIn) -> GenerateRun:
    from app.studio import background

    ready = script_service.writer_readiness(script_service.snapshot())
    if not ready.ready:
        raise StudioError(424, "llm_not_ready", ready.reason, ready.hint)
    payload = body.model_dump_json(exclude={"idempotency_key"})
    argv = [sys.executable, "-X", "utf8", "-m", "app.studio.create.script_worker", payload]
    folder = background.start(GENERATE_ENGINE, "Viết kịch bản", argv,
                              idempotency_key=body.idempotency_key)
    return _generate_view(folder)


@router.get("/generate/{job_id}", response_model=GenerateRun, summary="State and result of a script write")
def get_generate(job_id: str = Path(..., min_length=1, max_length=160)) -> GenerateRun:
    return _generate_view(_generate_folder(job_id))


@router.delete("/generate/{job_id}", response_model=GenerateRun, summary="Cancel a script write")
def cancel_generate(job_id: str = Path(..., min_length=1, max_length=160)) -> GenerateRun:
    from app.studio import background

    folder = _generate_folder(job_id)
    background.cancel(folder)
    return _generate_view(folder)
