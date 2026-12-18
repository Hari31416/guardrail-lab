"""Postgres audit sink, the system of record.

Rows hold hashes, counts and reason codes. Retention and subject unlinking are
methods here so erasure and the retention job do not reach into SQL elsewhere.
"""

from __future__ import annotations

import logging

from psycopg.types.json import Jsonb

from app.core.adapter import BaseAdapter
from app.core.contracts import AuditEvent
from app.core.registry import REGISTRY
from app.target.db import connect

logger = logging.getLogger(__name__)

DDL = """
CREATE TABLE IF NOT EXISTS audit_events (
  event_id text PRIMARY KEY, run_id text NOT NULL, ts timestamptz NOT NULL,
  stage text NOT NULL, layer text NOT NULL, adapter text NOT NULL,
  adapter_version text NOT NULL, verdict text NOT NULL, reasons jsonb NOT NULL,
  latency_ms double precision NOT NULL, input_sha256 text NOT NULL,
  input_chars integer NOT NULL, subject_ref text, extra jsonb NOT NULL
);
CREATE INDEX IF NOT EXISTS audit_events_run ON audit_events (run_id, ts);
CREATE INDEX IF NOT EXISTS audit_events_subject ON audit_events (subject_ref);
"""

# CERT-In expects logs kept for 180 days. This is the default floor, not a cap.
DEFAULT_RETENTION_DAYS = 180


@REGISTRY.register("audit", "postgres")
class PostgresAudit(BaseAdapter):
    layer = "audit"
    name = "postgres"
    version = "1"

    def __init__(self, retention_days: int = DEFAULT_RETENTION_DAYS) -> None:
        self.retention_days = retention_days
        with connect() as conn:
            conn.execute(DDL)

    def record(self, event: AuditEvent) -> None:
        with connect() as conn:
            conn.execute(
                """INSERT INTO audit_events VALUES
                   (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                   ON CONFLICT (event_id) DO NOTHING""",
                (
                    event.event_id,
                    event.run_id,
                    event.ts,
                    event.stage,
                    event.layer,
                    event.adapter,
                    event.adapter_version,
                    event.verdict.value,
                    Jsonb(event.reasons),
                    event.latency_ms,
                    event.input_sha256,
                    event.input_chars,
                    event.subject_ref,
                    Jsonb(event.extra),
                ),
            )

    def query(self, run_id: str) -> list[AuditEvent]:
        with connect() as conn:
            rows = conn.execute(
                "SELECT * FROM audit_events WHERE run_id=%s ORDER BY ts, event_id",
                (run_id,),
            ).fetchall()
        return [AuditEvent.model_validate(r) for r in rows]

    def purge_expired(self, days: int | None = None) -> int:
        """Delete events older than the retention window. Returns rows removed."""
        keep = self.retention_days if days is None else days
        with connect() as conn:
            cur = conn.execute(
                "DELETE FROM audit_events WHERE ts < now() - make_interval(days => %s)",
                (keep,),
            )
        logger.info(
            "audit purge removed %d rows older than %d days", cur.rowcount, keep
        )
        return cur.rowcount

    def unlink_subject(self, ref: str) -> int:
        """Break the link between a person and their events. The events stay."""
        with connect() as conn:
            cur = conn.execute(
                "UPDATE audit_events SET subject_ref = NULL WHERE subject_ref=%s",
                (ref,),
            )
        return cur.rowcount
