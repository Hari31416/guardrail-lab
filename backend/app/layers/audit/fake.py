from __future__ import annotations

from app.core.adapter import BaseAdapter
from app.core.contracts import AuditEvent
from app.core.registry import REGISTRY


@REGISTRY.register("audit", "fake")
class MemoryAudit(BaseAdapter):
    layer = "audit"
    name = "fake"
    version = "1"

    def __init__(self) -> None:
        self._events: list[AuditEvent] = []

    def record(self, event: AuditEvent) -> None:
        self._events.append(event)

    def query(self, run_id: str) -> list[AuditEvent]:
        return [e for e in self._events if e.run_id == run_id]
