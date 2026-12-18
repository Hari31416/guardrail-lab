"""Use Qwen3Guard's Jailbreak category as an injection signal.

The default size is 4B, because the 0.6B model files this kind of text under other
categories and catches only 7 of 24 attacks (see docs/guard-report.md).

Qwen3Guard is a safety model, so this is a second opinion from a different kind of
model, not a purpose built detector. Only the Jailbreak category counts here. Other
unsafe categories belong to the safety layer.
"""

from __future__ import annotations

from app.core.adapter import BaseAdapter, Timer
from app.core.contracts import GuardResult, Verdict
from app.core.registry import REGISTRY
from app.layers.injection.base import Source
from app.layers.injection.deberta import STAGES
from app.layers.safety.qwen3guard import Qwen3GuardSafety


@REGISTRY.register("injection", "qwen3guard_jailbreak")
class Qwen3GuardJailbreak(BaseAdapter):
    layer = "injection"
    name = "qwen3guard_jailbreak"
    version = "1"

    def __init__(self, size: str = "4b", max_chars: int = 6000) -> None:
        self._guard = Qwen3GuardSafety(size=size, max_chars=max_chars)

    def score(
        self, text: str, *, source: Source = "user", lang: str | None = None
    ) -> GuardResult:
        timer = Timer()
        stage = STAGES[source]
        if len(text) > self._guard.max_chars:
            return self.result(
                Verdict.BLOCK,
                timer,
                stage=stage,  # type: ignore[arg-type]
                reasons=["injection.input_too_long"],
            )
        _, cats = self._guard.judge(text, "prompt")
        hit = any(c.lower() == "jailbreak" for c in cats)
        return self.result(
            Verdict.BLOCK if hit else Verdict.ALLOW,
            timer,
            stage=stage,  # type: ignore[arg-type]
            reasons=[f"injection.{source}"] if hit else [],
            scores={"injection": 1.0 if hit else 0.0},
        )
