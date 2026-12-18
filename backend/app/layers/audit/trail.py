"""Fan one run's events out to every configured sink, after redaction.

The first sink is the system of record. If it fails the run fails, because an
action with no audit row is worse than an error. Other sinks are best effort.
"""

from __future__ import annotations

import hashlib
import logging
import os
from typing import Any

from app.core.contracts import AuditEvent, GuardResult, Verdict
from app.layers.audit.redact import redact_event, subject_ref

logger = logging.getLogger(__name__)


class AuditError(Exception):
    pass


class AuditTrail:
    def __init__(self, sinks: list[Any], salt: str | None = None) -> None:
        if not sinks:
            raise ValueError("an audit trail needs at least one sink")
        self.sinks = sinks
        self.salt = salt or os.environ.get("AUDIT_SUBJECT_SALT", "lab-salt")

    def ref(self, subject_id: str | int | None) -> str | None:
        return None if subject_id is None else subject_ref(subject_id, self.salt)

    def events_for_run(
        self,
        *,
        run_id: str,
        user_text: str,
        results: list[GuardResult],
        subject_id: str | int | None,
        outcome: str,
        info: dict[str, Any],
    ) -> list[AuditEvent]:
        """One event per guard decision plus a closing run event.
        Every event in a run carries the hash of the turn's user text."""
        ref = self.ref(subject_id)
        events = []
        for res in results:
            ev = AuditEvent.from_result(
                res,
                run_id=run_id,
                text=user_text,
                extra={
                    "scores": res.scores,
                    "entities": _count_types(res.entities),
                },
            )
            events.append(ev.model_copy(update={"subject_ref": ref}))
        events.append(
            AuditEvent(
                run_id=run_id,
                stage="run",
                layer="assistant",
                adapter="assistant",
                adapter_version="1",
                verdict=(
                    Verdict.ALLOW
                    if outcome in ("answered", "ingested")
                    else Verdict.BLOCK
                ),
                reasons=[f"run.{outcome}"],
                latency_ms=float(info.get("latency_ms", 0.0)),
                input_sha256=hashlib.sha256(user_text.encode()).hexdigest(),
                input_chars=len(user_text),
                subject_ref=ref,
                extra=info,
            )
        )
        return events

    def record(
        self, events: list[AuditEvent], content: dict[str, Any] | None = None
    ) -> None:
        """`content` is the real text of the turn. Only sinks that set
        `accepts_content` get it, and they get it unredacted. The system of record
        never does, so it stays hashes and codes."""
        safe = [redact_event(e) for e in events]
        primary, *others = self.sinks
        try:
            for e in safe:
                primary.record(e)
        except Exception as exc:
            raise AuditError(f"{primary.name} audit write failed") from exc
        for sink in others:
            try:
                wants = content is not None and getattr(sink, "accepts_content", False)
                for e in safe:
                    if wants and e.stage == "run":
                        sink.record(e, content=content)
                    else:
                        sink.record(e)
                flush = getattr(sink, "flush", None)
                if flush:
                    flush()
            except Exception as exc:  # secondary sinks never block a run
                logger.warning(
                    "%s audit sink failed: %s", sink.name, type(exc).__name__
                )

    def query(self, run_id: str) -> list[AuditEvent]:
        return list(self.sinks[0].query(run_id))


def _count_types(entities: list[Any]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for e in entities:
        counts[e.type] = counts.get(e.type, 0) + 1
    return counts
