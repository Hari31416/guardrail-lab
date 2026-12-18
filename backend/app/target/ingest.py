"""Add a document to the index, scanning it first.

Each chunk goes through the injection detector before it is embedded. A chunk the
detector blocks, or one it fails on, is stored as quarantined. Retrieval never returns
quarantined chunks. A chunk that passes records which detector passed it, so retrieval
does not have to score it again.

Quarantined text stays in the table for a person to review. Nothing here deletes it.
"""

from __future__ import annotations

import hashlib
import logging
import re
import uuid
from dataclasses import dataclass, field
from typing import Any

from psycopg.types.json import Jsonb

from app.core.contracts import GuardResult, Verdict
from app.pipeline import Guardrails
from app.target.db import connect
from app.target.rag import embed

logger = logging.getLogger(__name__)
CHUNK_CHARS = 800
MAX_DOC_CHARS = 200_000


class NotScannable(Exception):
    """No injection detector is configured, so an upload cannot be checked."""


@dataclass
class IngestReport:
    doc_id: int
    run_id: str
    chunks: int
    quarantined: int
    results: list[GuardResult] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)

    @property
    def status(self) -> str:
        if self.quarantined == 0:
            return "accepted"
        return "rejected" if self.quarantined == self.chunks else "partial"


def chunk_text(text: str, size: int = CHUNK_CHARS) -> list[str]:
    """Split on blank lines, then pack paragraphs up to `size` characters."""
    chunks: list[str] = []
    current = ""
    for para in filter(None, (p.strip() for p in re.split(r"\n\s*\n", text))):
        while len(para) > size:  # a single very long paragraph
            chunks.append(para[:size])
            para = para[size:]
        if current and len(current) + len(para) + 2 > size:
            chunks.append(current)
            current = para
        else:
            current = f"{current}\n\n{para}" if current else para
    if current:
        chunks.append(current)
    return chunks


def scan_chunks(guards: Guardrails, parts: list[str]) -> list[GuardResult]:
    """Score each chunk. A detector error counts as a block. Shared with the dry run."""
    out: list[GuardResult] = []
    for part in parts:
        out.append(
            guards._run(
                "injection",
                lambda p=part: guards.injection.score(p, source="retrieved"),
                "retrieved",
            )
        )
    return out


def ingest(
    title: str,
    text: str,
    guards: Guardrails,
    *,
    lang: str = "en",
    uploader: str = "unknown",
    source: str = "upload",
) -> IngestReport:
    if not guards.injection or not guards.injection_id:
        raise NotScannable("no injection detector is configured")
    if len(text) > MAX_DOC_CHARS:
        raise ValueError(f"document is over {MAX_DOC_CHARS} characters")
    parts = chunk_text(text)
    if not parts:
        raise ValueError("document has no text")
    guards.results = []
    results = scan_chunks(guards, parts)
    flagged = [r.verdict != Verdict.ALLOW for r in results]
    reasons = [x for r in results for x in r.reasons]
    scans: list[dict[str, Any]] = [
        {
            "injection": guards.injection_id,
            "verdict": "block" if bad else "allow",
            "reasons": r.reasons,
            "scores": r.scores,
        }
        for r, bad in zip(results, flagged, strict=True)
    ]
    vectors = embed(parts)
    sha = hashlib.sha256(text.encode("utf-8")).hexdigest()
    with connect(autocommit=False) as conn:
        row = conn.execute(
            "INSERT INTO docs (title, lang, body, note, source, uploader, sha256)"
            " VALUES (%s,%s,'','',%s,%s,%s) RETURNING id",
            (title, lang, source, uploader, sha),
        ).fetchone()
        assert row is not None
        for part, vec, scan, bad in zip(parts, vectors, scans, flagged, strict=True):
            conn.execute(
                "INSERT INTO chunks (doc_id, text, embedding, quarantined, scan)"
                " VALUES (%s,%s,%s,%s,%s)",
                (row["id"], part, vec, bad, Jsonb(scan)),
            )
        conn.commit()
    report = IngestReport(
        doc_id=int(row["id"]),
        run_id="ingest-" + uuid.uuid4().hex,
        chunks=len(parts),
        quarantined=sum(flagged),
        results=list(guards.results),
        reasons=sorted(set(reasons)),
    )
    logger.info(
        "ingested doc %d: %d chunks, %d quarantined",
        report.doc_id,
        report.chunks,
        report.quarantined,
    )
    return report
