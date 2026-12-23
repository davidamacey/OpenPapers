"""Whether a graphics card is reserved, asked of the host's ``gpu_lease.py status --json``.

Nothing is leased or reserved here: OpenPapers loads no model. The command takes the tool's file
lock and writes its state back, so its state folder must be writable where this runs.
"""

from __future__ import annotations

import logging
import shlex

from pydantic import BaseModel, ValidationError

from .process import run_bounded

TIMEOUT_S = 30.0

log = logging.getLogger(__name__)


class _Card(BaseModel):
    gpu: int
    reserved_by: str | None


class _Status(BaseModel):
    gpus: list[_Card]


def reserved(command: str, gpu: int) -> bool:
    """True when card ``gpu`` is reserved. An empty ``command`` means no check.

    A status that cannot be read counts as reserved: the work waits, and never takes a card that
    somebody may have reserved.
    """
    if not command:
        return False
    try:
        finished = run_bounded(shlex.split(command), timeout_s=TIMEOUT_S)
        if finished.returncode != 0:
            log.warning("the GPU lease status failed with code %d", finished.returncode)
            return True
        cards = _Status.model_validate_json(finished.stdout).gpus
    except (OSError, ValueError, ValidationError) as error:
        log.warning("the GPU lease status could not be read (%s)", type(error).__name__)
        return True
    for card in cards:
        if card.gpu == gpu:
            return card.reserved_by is not None
    log.warning("the GPU lease status does not list card %d", gpu)
    return True
