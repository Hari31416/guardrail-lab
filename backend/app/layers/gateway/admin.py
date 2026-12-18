"""What a gateway must offer for administration, kept separate from the chat client.

Each gateway has its own admin API for keys, budgets and logs. The shared shape
lets one test suite run against all of them.
"""

from __future__ import annotations

from typing import Protocol

from pydantic import BaseModel


class IssuedKey(BaseModel):
    alias: str
    secret: str  # shown once by the gateway, never logged
    token: str  # gateway side identifier used to look up logs and spend


class SpendRecord(BaseModel):
    """One request as the gateway logged it. Metadata only, never prompt text."""

    request_id: str
    model: str
    status: str
    total_tokens: int
    spend: float
    key_alias: str | None = None


class GatewayAdmin(Protocol):
    name: str

    def generate_key(
        self,
        *,
        alias: str,
        models: list[str],
        max_budget: float | None = None,
        budget_duration: str | None = None,
        rpm_limit: int | None = None,
        role: str | None = None,
    ) -> IssuedKey: ...

    def delete_key(self, alias: str) -> None: ...

    def spend_logs(self, token: str) -> list[SpendRecord]: ...
