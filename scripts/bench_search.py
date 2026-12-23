"""Seeds a database for search, then measures it (plan section 22.1, the ``bench`` tier).

Latency: ``--seed`` fills an empty database at head (``scripts/db_stack.sh up``, then
``alembic upgrade head``) with chunks made of words from ``--corpus`` (the ``.txt`` and ``.html``
files of GovDocs1) and random vectors; then searches are timed through the service. Target: p95 of
at most 300 ms. A missing corpus folder fails.

Recall: ``--api URL --cookie name=value`` asks a running stack that holds the fixtures the questions
of ``tests/fixtures/docs/relevance.json`` and reports recall@5, recall@10 and MRR. A hit counts when
its document's title is the fixture's file name, with or without the extension.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import random
import re
import secrets
import statistics
import sys
import time
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import httpx
from sqlalchemy import Connection, create_engine, select, text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from openpapers.db.models import EMBEDDING_DIM, Document
from openpapers.repos import shares
from openpapers.repos.search import SqlSearchRepo
from openpapers.schemas.search import SearchParams
from openpapers.services.search import SearchService
from openpapers.settings import Settings

ROOT = Path(__file__).resolve().parents[1]
MODEL = "bench-model"
P95_TARGET_MS = 300.0
FIRST, TOP = 5, 10
PEOPLE = 10
BATCH = 100_000
MAX_WORDS = 20_000
WORDS_PER_CHUNK = 80


def corpus_words(folder: Path) -> list[str]:
    """Distinct words of the corpus's text files, the common ones repeated as they are."""
    words: list[str] = []
    for path in sorted(folder.rglob("*")):
        if path.suffix.lower() in (".txt", ".html") and path.is_file():
            content = path.read_text(errors="ignore")
            words += re.findall(r"[a-z]{3,12}", re.sub(r"<[^>]+>", " ", content).lower())
        if len(words) >= MAX_WORDS:
            break
    if not words:
        raise SystemExit(f"no words in {folder}: the GovDocs1 sample is required")
    return words[:MAX_WORDS]


_PEOPLE = """
INSERT INTO person (subject, display_name, role)
SELECT 'local:bench' || g, 'Bench ' || g, 'member' FROM generate_series(1, :people) g
"""
# Team 1 and source 1 are the first revision's seeds (family, uploads).
_TEAM = "INSERT INTO team_member (team_id, person_id) SELECT 1, id FROM person"
_BLOBS = """
INSERT INTO blob (sha256, size_bytes, mime, kind, page_count, state)
SELECT sha256(convert_to('bench' || g, 'UTF8')), 1000, 'application/pdf', 'pdf', 20, 'ready'
FROM generate_series(1, :documents) g
"""
_DOCUMENTS = """
WITH people AS (SELECT array_agg(id ORDER BY id) AS ids FROM person)
INSERT INTO document (owner_id, source_id, title, current_blob_id, visibility, added_at,
                      sensitive)
SELECT people.ids[CAST(1 + b.id % :people AS int)], 1, 'Bench document ' || b.id, b.id,
       CASE WHEN b.id % 5 = 0 THEN 'family' ELSE 'private' END,
       now() - (b.id % 3000) * interval '1 day', b.id % 50 = 0
FROM blob b, people
"""
# Chunk g goes to the (g mod n)-th blob; the blob ids and the words are read once, not per row.
_CHUNKS = """
WITH blobs AS (SELECT array_agg(id ORDER BY id) AS ids FROM blob),
     vocab AS (SELECT CAST(:words AS text[]) AS list)
INSERT INTO chunk (blob_id, recipe, ordinal, kind, page_from, page_to, elements, text,
                   token_count, needs_embedding)
SELECT b.id, 1, g / b.n, 'text', 1 + (g / b.n) % 20, 1 + (g / b.n) % 20,
       jsonb_build_array(jsonb_build_object(
           'text', body.text, 'page', 1 + (g / b.n) % 20, 'box', '[0.1,0.1,0.9,0.2]'::jsonb)),
       body.text, :length, false
FROM generate_series(CAST(:first AS int), CAST(:last AS int)) g
CROSS JOIN blobs
CROSS JOIN vocab
CROSS JOIN LATERAL (
    SELECT blobs.ids[1 + g % cardinality(blobs.ids)] AS id, cardinality(blobs.ids) AS n
) b
CROSS JOIN LATERAL (
    -- w * 0 keeps the aggregate at this level (its other columns are the outer query's).
    SELECT string_agg(vocab.list[1 + w * 0 + floor(random() * cardinality(vocab.list))::int], ' ')
        AS text
    FROM generate_series(1, :length) w
) body
"""
_MODEL = "INSERT INTO embed_model (name, revision, dim) VALUES (:model, '1', :dim)"
_EMBEDDINGS = """
INSERT INTO chunk_embedding (chunk_id, model_id, embedding)
SELECT c.id, m.id, v.embedding
FROM chunk c CROSS JOIN embed_model m
CROSS JOIN LATERAL (
    SELECT CAST(array_agg(random() - 0.5) AS vector) AS embedding
    FROM generate_series(1, :dim) d WHERE c.id > 0
) v
"""


def seed(connection: Connection, *, chunks: int, documents: int, words: Sequence[str]) -> None:
    """Fill an empty database at head, in set statements."""
    connection.execute(text(_PEOPLE), {"people": PEOPLE})
    connection.execute(text(_TEAM))
    connection.execute(text(_BLOBS), {"documents": documents})
    connection.execute(text(_DOCUMENTS), {"people": PEOPLE})
    # Who reads what is the access rules' own statement, over the documents as a query (a list of
    # every id would pass the 65,535 bound parameters PostgreSQL takes in one statement).
    for statement in shares.reader_statements(select(Document.id)):
        connection.execute(statement)
    for first in range(0, chunks, BATCH):
        last = min(first + BATCH, chunks) - 1
        connection.execute(
            text(_CHUNKS),
            {"first": first, "last": last, "words": list(words), "length": WORDS_PER_CHUNK},
        )
    connection.execute(text(_MODEL), {"model": MODEL, "dim": EMBEDDING_DIM})
    connection.execute(text(_EMBEDDINGS), {"dim": EMBEDDING_DIM})
    connection.execute(text("ANALYZE"))


class RandomVectors:
    """Stands in for the embedding model: its time is not part of search."""

    model = MODEL

    async def vector(self, q: str) -> list[float]:
        made = random.SystemRandom()
        return [made.random() - 0.5 for _ in range(EMBEDDING_DIM)]


async def latencies(url: str, queries: Sequence[str]) -> list[float]:
    """Milliseconds of each search, as the first person."""
    # The API's statement limit, so that a search over it fails here as it would there.
    limit = Settings.model_fields["db_statement_timeout_ms"].default
    engine = create_async_engine(
        url, poolclass=NullPool, connect_args={"options": f"-c statement_timeout={limit}"}
    )
    settings = Settings(store_dir=ROOT, cursor_secret=secrets.token_hex())
    taken = []
    try:
        async with engine.connect() as connection:
            person = (await connection.execute(text("SELECT min(id) FROM person"))).scalar_one()
        for q in queries:
            async with AsyncSession(engine) as session:
                service = SearchService(SqlSearchRepo(session), RandomVectors(), settings)
                started = time.perf_counter()
                await service.search(person, SearchParams(q=q))
                taken.append((time.perf_counter() - started) * 1000)
    finally:
        await engine.dispose()
    return taken


@dataclass(frozen=True)
class Ranking:
    """recall@5, recall@10 and the mean reciprocal rank."""

    recall_5: float
    recall_10: float
    mrr: float


def score_ranks(ranks: Sequence[int | None]) -> Ranking:
    """From the rank of each question's gold page, counted from 1; None when it was not found."""
    if not ranks:
        raise ValueError("no questions")
    n = len(ranks)
    return Ranking(
        recall_5=sum(1 for r in ranks if r is not None and r <= FIRST) / n,
        recall_10=sum(1 for r in ranks if r is not None and r <= TOP) / n,
        mrr=sum(1 / r for r in ranks if r is not None) / n,
    )


def relevance(api: str, cookie: str) -> Ranking:
    """The questions of the relevance set, asked of a running stack."""
    questions = json.loads((ROOT / "tests/fixtures/docs/relevance.json").read_text())
    name, _, value = cookie.partition("=")
    ranks: list[int | None] = []
    with httpx.Client(base_url=api, cookies={name: value}, timeout=30) as client:
        for item in questions:
            answer = client.get("/v1/search", params={"q": item["question"], "limit": 10})
            answer.raise_for_status()
            gold = {item["document"], Path(item["document"]).stem}
            ranks.append(
                next(
                    (
                        rank
                        for rank, hit in enumerate(answer.json()["hits"], start=1)
                        if hit["document"]["title"] in gold and hit["page"] == item["page"]
                    ),
                    None,
                )
            )
    return score_ranks(ranks)


def main() -> None:
    """Seed, time, or score; exits 1 over the latency target."""
    parser = argparse.ArgumentParser(description="Measure search.")
    parser.add_argument("--chunks", type=int, default=2_000_000)
    parser.add_argument("--documents", type=int, default=50_000)
    parser.add_argument("--corpus", type=Path, help="folder of the GovDocs1 sample")
    parser.add_argument("--seed", action="store_true", help="fill the empty database first")
    parser.add_argument("--queries", type=int, default=100)
    parser.add_argument("--url", default=os.environ.get("MIGRATION_TEST_URL"))
    parser.add_argument("--api", help="score the relevance set against this address instead")
    parser.add_argument("--cookie", default="")
    given = parser.parse_args()
    if given.api:
        print(relevance(given.api, given.cookie))
        return
    if not given.url or not given.corpus:
        parser.error("--url (or MIGRATION_TEST_URL) and --corpus are required")
    words = corpus_words(given.corpus)
    if given.seed:
        engine = create_engine(given.url, poolclass=NullPool)
        with engine.begin() as connection:
            seed(connection, chunks=given.chunks, documents=given.documents, words=words)
        engine.dispose()
    chooser = random.SystemRandom()
    queries = [" ".join(chooser.sample(words, 2)) for _ in range(given.queries)]
    taken = asyncio.run(latencies(given.url, queries))
    p95 = statistics.quantiles(taken, n=20)[-1]
    print(f"searches={len(taken)} median_ms={statistics.median(taken):.0f} p95_ms={p95:.0f}")
    sys.exit(0 if p95 <= P95_TARGET_MS else 1)


if __name__ == "__main__":
    main()
