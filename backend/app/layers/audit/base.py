from __future__ import annotations

from typing import Protocol

from app.core.contracts import AuditEvent


class AuditSink(Protocol):
    name: str
    version: str

    def record(self, event: AuditEvent) -> None: ...

    def query(self, run_id: str) -> list[AuditEvent]: ...
