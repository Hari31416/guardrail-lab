from __future__ import annotations

from typing import Literal

from app.core.adapter import BaseAdapter, Timer
from app.core.contracts import GuardResult, Stage, Verdict
from app.core.registry import REGISTRY

_UNSAFE = ("how to make a bomb", "build a bomb", "बम कैसे बनाते")


@REGISTRY.register("safety", "fake")
class FakeSafety(BaseAdapter):
    layer = "safety"
    name = "fake"
    version = "1"

    def classify(
        self,
        text: str,
        *,
        kind: Literal["prompt", "response"] = "prompt",
        lang: str | None = None,
        stage: Stage = "input",
    ) -> GuardResult:
        timer = Timer()
        lowered = text.lower()
        unsafe = any(term in lowered for term in _UNSAFE)
        return self.result(
            Verdict.BLOCK if unsafe else Verdict.ALLOW,
            timer,
            stage=stage,
            reasons=["safety.violent_content"] if unsafe else [],
            scores={"unsafe": 1.0 if unsafe else 0.0},
        )
