from __future__ import annotations

from typing import Protocol

from app.core.contracts import Anonymized, Entity, GuardResult, Stage


class PIIDetector(Protocol):
    name: str
    version: str

    def analyze(
        self, text: str, *, lang: str | None = None, stage: Stage = "input"
    ) -> GuardResult: ...

    def apply(self, text: str, entities: list[Entity]) -> Anonymized: ...
