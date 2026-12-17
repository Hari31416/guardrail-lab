from __future__ import annotations

from typing import Any, Protocol

from app.core.contracts import GuardResult


class OutputValidator(Protocol):
    name: str
    version: str

    def validate(
        self,
        output: str,
        *,
        schema: dict[str, Any] | None = None,
        context: list[str] | None = None,
    ) -> GuardResult: ...
