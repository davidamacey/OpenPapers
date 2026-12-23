"""``store``: an upload becomes a blob in the content store (plan 10.1).

The upload's route made the blob row and the document before queueing this; here the bytes are
placed by the engine and the row learns what they are.
"""

from __future__ import annotations

from ...clients.errors import Permanent
from ..context import Context
from ..rows import BlobFacts
from .analyze import link_attachments


def consume(context: Context, blob: BlobFacts, staging_name: str) -> None:
    """Place the staging file, then delete it. Safe to repeat: the engine copies, and the staging
    file goes only when the blob row has what it says; an absent file that is already placed is a
    success."""
    upload = context.paths.staging(staging_name)
    if upload.exists():
        # A link to a library file is not a copy: the upload's bytes take its place.
        placed = context.paths.blob(blob.hex)
        if placed.is_symlink():
            placed.unlink()
        stored = context.engine.store(upload)
        if stored.sha256 != blob.hex:
            raise Permanent("hash_mismatch")
        context.records.set_content(
            blob.id, mime=stored.mime, kind=stored.kind.value, size=stored.size
        )
        upload.unlink(missing_ok=True)
    elif not context.paths.blob(blob.hex).exists():
        raise Permanent("upload_lost")
    # A second upload of an e-mail that was unpacked before needs its own child documents.
    link_attachments(context, blob)
