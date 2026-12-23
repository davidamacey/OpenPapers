"""Moving a blob on: record what does not apply, queue what comes next, or close it."""

from __future__ import annotations

from ..services.formats import SPREADSHEET_MIMES
from .context import Context
from .planner import Facts, plan


def advance(context: Context, blob_id: int) -> None:
    """Safe to call at any time: claiming the run keeps two workers apart."""
    records = context.records
    blob = records.blob(blob_id)
    if blob is None:
        return
    facts = Facts(
        kind=blob.kind,
        page_count=blob.page_count or 0,
        pages_to_ocr=sum(page.ocr_state == "pending" for page in records.pages(blob_id)),
        layout_enabled=context.docling is not None,
        text_fallback=context.tika is not None,
        spreadsheet=blob.mime in SPREADSHEET_MIMES,
    )
    step = plan(records.runs(blob_id), facts)
    if step.skip:
        records.skip(blob_id, step.skip)
    if step.run is not None:
        records.set_state(blob_id, "processing")
        context.enqueue(step.run, blob_id)
    elif step.outcome == "failed":
        records.set_state(blob_id, "failed")
    elif step.outcome == "ready" and records.set_state(blob_id, "ready"):
        records.touch_documents(blob_id)
