"""DPDP erasure across every store, with a search that proves it.

Erase removes the subject's rows from the chat history, summaries, tickets and
their vectors, notifications and the customer record. Audit events hold hashes
only, and CERT-In log retention applies to them, so they stay and lose the link to
the person. Then a scan searches every text column in the database for the
subject's own identifiers. Anything it finds is reported, not hidden.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from app.layers.audit.postgres import PostgresAudit
from app.layers.audit.redact import subject_ref
from app.target.db import connect

logger = logging.getLogger(__name__)


class NoSuchSubject(Exception):
    pass


@dataclass
class ErasureReport:
    subject_id: int
    deleted: dict[str, int] = field(default_factory=dict)
    audit_unlinked: int = 0
    remaining: dict[str, int] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return not self.remaining


def identifiers(subject_id: int) -> list[str]:
    """Values that would identify the person in free text. Read before deletion."""
    with connect() as conn:
        row = conn.execute(
            "SELECT name, aadhaar, pan, mobile, upi FROM customers WHERE id=%s",
            (subject_id,),
        ).fetchone()
    if not row:
        raise NoSuchSubject(str(subject_id))
    values = [str(v) for v in row.values() if v]
    values += [v.replace(" ", "") for v in values if " " in v and v[:1].isdigit()]
    return sorted(set(values))


def scan(values: list[str]) -> dict[str, int]:
    """Search every text, varchar and json column in the public schema.
    Returns {table.column: matching rows}. Vector columns hold numbers, not text."""
    hits: dict[str, int] = {}
    with connect() as conn:
        cols = conn.execute(
            """SELECT table_name, column_name FROM information_schema.columns
               WHERE table_schema='public'
                 AND data_type IN ('text','character varying','json','jsonb')"""
        ).fetchall()
        for c in cols:
            table, col = c["table_name"], c["column_name"]
            for value in values:
                row = conn.execute(
                    f'SELECT count(*) AS n FROM "{table}" WHERE "{col}"::text ILIKE %s',  # noqa: S608
                    (f"%{value}%",),
                ).fetchone()
                if row and row["n"]:
                    key = f"{table}.{col}"
                    hits[key] = hits.get(key, 0) + row["n"]
    return hits


def erase(subject_id: int, audit: PostgresAudit, salt: str) -> ErasureReport:
    values = identifiers(subject_id)
    report = ErasureReport(subject_id)
    with connect(autocommit=False) as conn:
        for label, sql in [
            ("chat_turns", "DELETE FROM chat_turns WHERE subject_id=%s"),
            ("summaries", "DELETE FROM summaries WHERE subject_id=%s"),
            (
                "chunks",
                "DELETE FROM chunks WHERE doc_id IN (SELECT id FROM docs WHERE subject_id=%s)",
            ),
            ("docs", "DELETE FROM docs WHERE subject_id=%s"),
            ("notifications", "DELETE FROM notifications WHERE customer_id=%s"),
            ("customers", "DELETE FROM customers WHERE id=%s"),
        ]:
            report.deleted[label] = conn.execute(sql, (subject_id,)).rowcount
        conn.commit()
    report.audit_unlinked = audit.unlink_subject(subject_ref(subject_id, salt))
    report.remaining = scan(values)
    logger.info(
        "erasure for subject done, deleted=%s unlinked=%d clean=%s",
        report.deleted,
        report.audit_unlinked,
        report.ok,
    )
    return report
