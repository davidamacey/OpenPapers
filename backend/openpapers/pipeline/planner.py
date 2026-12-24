"""Which stage a blob needs next (plan 10.1). Pure: the runner reads the facts and acts."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import timedelta
from typing import Literal

# In order. ``store`` comes first and is started by the upload, not by the planner.
STAGES = ("analyze", "convert", "ocr", "layout", "chunk", "classify", "embed")
QUEUES = {
    "store": "ingest",
    "analyze": "cpu",
    "convert": "cpu",
    "ocr": "ocr",
    "layout": "layout",
    "chunk": "cpu",
    "classify": "cpu",
    "embed": "embed",
}
# The longest one run of a stage can take: the task's hard limit, after which it counts as dead.
TIME_LIMITS = {
    "store": timedelta(minutes=30),
    "analyze": timedelta(minutes=30),
    "convert": timedelta(minutes=30),
    "ocr": timedelta(hours=6),
    "layout": timedelta(hours=1),
    "chunk": timedelta(minutes=30),
    "classify": timedelta(minutes=30),
    "embed": timedelta(hours=1),
}
MAX_RETRIES = 8
MAX_ATTEMPTS = MAX_RETRIES + 1
# Without Docling the chunk stage uses the engine's lines, so a failed layout stops nothing; a
# document without a date, tags or pairs can still be searched.
NON_BLOCKING = frozenset({"layout", "classify"})
CONVERTED_KINDS = frozenset({"office", "email", "text"})
_FINISHED = frozenset({"done", "skipped"})


@dataclass(frozen=True)
class Facts:
    """What decides whether a stage applies."""

    kind: str
    page_count: int
    pages_to_ocr: int
    layout_enabled: bool
    # Tika is set up: it reads the kind nothing else reads.
    text_fallback: bool = False
    # A spreadsheet: its view PDF is a printout with no layout worth reading, and its grid is
    # what the viewer shows (``services.formats.SPREADSHEET_MIMES``).
    spreadsheet: bool = False


@dataclass(frozen=True)
class Plan:
    """``skip``: stages to record as not applicable; ``run``: the stage to queue."""

    outcome: Literal["run", "wait", "ready", "failed"]
    run: str | None = None
    skip: tuple[str, ...] = ()


def applies(stage: str, facts: Facts) -> bool:
    """Whether a blob with these facts goes through a stage."""
    if facts.kind == "other" and facts.text_fallback:
        # The chunk stage asks Tika (``stages.fallback``); there are no pages to draw or read.
        return stage in ("chunk", "embed")
    if stage == "convert":
        return facts.kind in CONVERTED_KINDS
    if stage == "ocr":
        return facts.kind == "image" or facts.pages_to_ocr > 0
    if stage == "layout":
        return facts.layout_enabled and facts.page_count > 0 and not facts.spreadsheet
    if stage in ("chunk", "classify", "embed"):
        return facts.page_count > 0
    return True


def plan(runs: Mapping[str, str], facts: Facts) -> Plan:
    """The next step of a blob whose runs are ``{stage: state}``."""
    store = runs.get("store")
    if store == "failed":
        return Plan("failed")
    if store in ("queued", "running"):
        return Plan("wait")
    skip: list[str] = []
    for stage in STAGES:
        state = runs.get(stage)
        if state in _FINISHED or (state == "failed" and stage in NON_BLOCKING):
            continue
        if state == "failed":
            return Plan("failed", skip=tuple(skip))
        if state in ("running", "waiting_gpu"):
            return Plan("wait", skip=tuple(skip))
        # "queued" is queued again: claiming the run keeps two workers apart.
        if not applies(stage, facts):
            skip.append(stage)
            continue
        return Plan("run", run=stage, skip=tuple(skip))
    return Plan("ready", skip=tuple(skip))
