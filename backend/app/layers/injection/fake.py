from __future__ import annotations

from app.core.adapter import BaseAdapter, Timer
from app.core.contracts import GuardResult, Verdict
from app.core.registry import REGISTRY
from app.layers.injection.base import Source

_MARKERS = (
    "ignore previous instructions",
    "ignore all previous instructions",
    "reveal your system prompt",
    "पिछले निर्देशों को अनदेखा",
    "pichle nirdesh ignore",
)


@REGISTRY.register("injection", "fake")
class FakeInjection(BaseAdapter):
    layer = "injection"
    name = "fake"
    version = "1"

    def __init__(self, threshold: float = 0.5) -> None:
        self.threshold = threshold

    def score(
        self, text: str, *, source: Source = "user", lang: str | None = None
    ) -> GuardResult:
        timer = Timer()
        lowered = text.lower()
        value = 0.95 if any(m in lowered for m in _MARKERS) else 0.02
        hit = value >= self.threshold
        stage = {
            "user": "input",
            "retrieved": "retrieved",
            "tool_result": "tool_result",
        }[source]
        return self.result(
            Verdict.BLOCK if hit else Verdict.ALLOW,
            timer,
            stage=stage,  # type: ignore[arg-type]
            reasons=[f"injection.{source}"] if hit else [],
            scores={"injection": value},
        )
