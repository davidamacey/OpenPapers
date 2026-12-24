"""``classify`` through the runner: dates, tags, pairs, and where it sits in the pipeline."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from pathlib import Path

import pikepdf
from catalogue_fakes import MemoryCatalogue
from test_stages import SHA, FakeEngine, MemoryRecords, Queue, _blob, _context, plain_codec

from openpapers.pipeline import runner
from openpapers.pipeline.catalogue import Candidate, Holder, TagRules
from openpapers.pipeline.context import Context
from openpapers.pipeline.rows import PageRow
from openpapers.repos.duplicates import Pair
from openpapers.services.classify import Rule

__all__ = ["plain_codec"]

CLAUSES = " ".join(f"Clause {n} covers item {n} of the schedule." for n in range(40))
POLICY_2026 = f"Car insurance 2026 policy POL-4471902 premium 431.50. {CLAUSES}"
POLICY_2025 = f"Car insurance 2025 policy POL-4471902 premium 400.00. {CLAUSES}"


def _ready(tmp_path: Path, lines: list[tuple[str, float]]) -> tuple[Context, MemoryCatalogue]:
    records = MemoryRecords(_blob())
    for stage in ("store", "analyze", "chunk"):
        records.states[1, stage] = "done"
    records.states[1, "ocr"] = records.states[1, "convert"] = records.states[1, "layout"] = (
        "skipped"
    )
    records.page_rows[1] = [PageRow(1, 600, 800, 0, "pdf", "not_needed", 0x0F0F)]
    context = _context(tmp_path, records, FakeEngine(), Queue())
    catalogue = context.catalogue
    assert isinstance(catalogue, MemoryCatalogue)
    catalogue.held = [Holder(7, "Renewal", None, None)]
    target = context.paths.geometry(SHA.hex(), 1)
    target.parent.mkdir(parents=True)
    made = [{"t": text, "b": [0.1, top, 0.6, top + 0.02]} for text, top in lines]
    target.write_bytes(
        json.dumps({"pages": [{"n": 1, "w_pt": 600, "h_pt": 800, "lines": made}]}).encode()
    )
    return context, catalogue


def test_the_date_written_at_the_top_becomes_the_documents(tmp_path: Path) -> None:
    context, catalogue = _ready(tmp_path, [("Printed 2 May 2024", 0.7), ("4 January 2026", 0.1)])

    runner.run_stage(context, 1, "classify")

    assert catalogue.dates == {7: date(2026, 1, 4)}


def test_without_a_written_date_the_pdf_says(tmp_path: Path) -> None:
    context, catalogue = _ready(tmp_path, [("No date here", 0.1)])
    original = context.paths.blob(SHA.hex())
    original.parent.mkdir(parents=True)
    with pikepdf.new() as pdf:
        pdf.add_blank_page()
        pdf.docinfo["/CreationDate"] = "D:20230305120000Z"
        pdf.save(original)

    runner.run_stage(context, 1, "classify")

    assert catalogue.dates == {7: date(2023, 3, 5)}


def test_without_either_the_library_files_time_is_used(tmp_path: Path) -> None:
    context, catalogue = _ready(tmp_path, [])
    catalogue.held = [Holder(7, "Scan", None, datetime(2022, 8, 9, 10, tzinfo=UTC))]

    runner.run_stage(context, 1, "classify")

    assert catalogue.dates == {7: date(2022, 8, 9)}


def test_rules_tag_the_document_and_sensitive_reaches_attachments(tmp_path: Path) -> None:
    context, catalogue = _ready(tmp_path, [])
    catalogue.texts[1] = POLICY_2026
    catalogue.tag_rules = TagRules(
        [Rule("insurance", "any", 3), Rule("renewal", "exact", 4), Rule("boat", "any", 5)],
        frozenset({4}),
    )

    runner.run_stage(context, 1, "classify")

    # "renewal" is only in the title.
    assert catalogue.tagged == [(7, 3, False), (7, 4, True)]


def test_a_new_year_of_a_policy_is_paired_and_a_look_alike_page_is_not(tmp_path: Path) -> None:
    context, catalogue = _ready(tmp_path, [("4 January 2026", 0.1)])
    catalogue.texts[1] = POLICY_2026
    catalogue.others = [
        Candidate(5, 0x0F0F, date(2025, 1, 3), POLICY_2025),
        Candidate(6, 0x0F0F, date(2025, 6, 1), "Allotment society minutes about the shed roof."),
    ]

    runner.run_stage(context, 1, "classify")

    assert [(p.a_blob_id, p.b_blob_id, p.kind) for p in catalogue.pairs] == [(1, 5, "version")]
    assert isinstance(catalogue.pairs[0], Pair)


def test_classify_comes_after_the_chunks_and_before_the_vectors(tmp_path: Path) -> None:
    context, _ = _ready(tmp_path, [])
    records = context.records
    assert isinstance(records, MemoryRecords)
    del records.states[1, "chunk"]
    queued = context.enqueue
    assert isinstance(queued, Queue)

    runner.run_stage(context, 1, "chunk", handler=lambda _context, _blob: None)
    runner.run_stage(context, 1, "classify")

    assert queued == [("classify", 1), ("embed", 1)]
