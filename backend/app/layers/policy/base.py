from __future__ import annotations

from typing import Protocol

from app.core.contracts import GuardResult, PolicyRequest


class PolicyEngine(Protocol):
    name: str
    version: str

    def decide(self, request: PolicyRequest) -> GuardResult: ...
