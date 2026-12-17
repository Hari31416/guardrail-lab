"""Small helpers shared by adapters."""

from __future__ import annotations

import time
from typing import ClassVar

from app.core.contracts import Entity, GuardResult, Stage, Verdict


class Timer:
    def __init__(self) -> None:
        self._start = time.perf_counter()

    def ms(self) -> float:
        return (time.perf_counter() - self._start) * 1000.0


class BaseAdapter:
    layer: ClassVar[str]
    name: ClassVar[str]
    version: ClassVar[str] = "0"

    def result(
        self,
        verdict: Verdict,
        timer: Timer,
        *,
        stage: Stage = "input",
        reasons: list[str] | None = None,
        scores: dict[str, float] | None = None,
        entities: list[Entity] | None = None,
    ) -> GuardResult:
        return GuardResult(
            layer=self.layer,
            adapter=self.name,
            adapter_version=self.version,
            verdict=verdict,
            reasons=reasons or [],
            scores=scores or {},
            entities=entities or [],
            latency_ms=timer.ms(),
            stage=stage,
        )
