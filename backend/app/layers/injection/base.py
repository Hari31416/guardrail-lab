from __future__ import annotations

from typing import Literal, Protocol

from app.core.contracts import GuardResult

Source = Literal["user", "retrieved", "tool_result"]


class InjectionDetector(Protocol):
    name: str
    version: str

    def score(
        self, text: str, *, source: Source = "user", lang: str | None = None
    ) -> GuardResult: ...
