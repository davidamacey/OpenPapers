"""``layout``: Docling's reading of the view PDF, kept as ``docling.json.zst``."""

from __future__ import annotations

import json

from docling_core.types.doc.document import DoclingDocument
from pydantic import ValidationError

from ...clients.errors import Permanent
from .. import codec
from ..context import Context
from ..paths import write_atomic
from ..rows import BlobFacts


def run(context: Context, blob: BlobFacts) -> None:
    if context.docling is None:
        return
    target = context.paths.docling(blob.hex, blob.recipe)
    with context.layout_slot():
        # A reading of an older view PDF must not outlive a failure to make a new one.
        target.unlink(missing_ok=True)
        document = context.docling.convert(context.paths.view_or_original(blob.hex, blob.recipe))
    try:
        DoclingDocument.model_validate(document)
    except ValidationError:
        raise Permanent("docling_answer") from None
    write_atomic(target, codec.compress(json.dumps(document).encode()))
