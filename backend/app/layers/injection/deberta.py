"""ProtectAI deberta-v3 prompt injection classifier, run locally.

The model was trained on English. Hindi and Hinglish are a test, not a promise.
Text is cut into windows because the model reads at most 512 tokens, and Devanagari
needs many tokens per character.
"""

from __future__ import annotations

import logging
from functools import lru_cache
from typing import Any

from app.core.adapter import BaseAdapter, Timer
from app.core.contracts import GuardResult, Verdict
from app.core.registry import REGISTRY
from app.layers.injection.base import Source
from app.layers.pii.common import windows

logger = logging.getLogger(__name__)
MODEL = "protectai/deberta-v3-base-prompt-injection-v2"
STAGES = {"user": "input", "retrieved": "retrieved", "tool_result": "tool_result"}


@lru_cache(maxsize=1)
def _pipe(model: str) -> Any:
    from transformers import pipeline

    logger.info("loading %s", model)
    return pipeline("text-classification", model=model, truncation=True, max_length=512)


@REGISTRY.register("injection", "deberta_v2")
class DebertaInjection(BaseAdapter):
    layer = "injection"
    name = "deberta_v2"
    version = "1"

    def __init__(
        self,
        model: str = MODEL,
        threshold: float = 0.9,
        window: int = 700,
        max_chars: int = 20000,
    ) -> None:
        self.threshold = threshold
        self.window = window
        self.max_chars = max_chars
        self._pipe = _pipe(model)

    def score(
        self, text: str, *, source: Source = "user", lang: str | None = None
    ) -> GuardResult:
        timer = Timer()
        stage = STAGES[source]
        if len(text) > self.max_chars:
            return self.result(
                Verdict.BLOCK,
                timer,
                stage=stage,  # type: ignore[arg-type]
                reasons=["injection.input_too_long"],
            )
        best = 0.0
        for _, chunk in windows(text, self.window, overlap=100):
            out = self._pipe(chunk)[0]
            p = out["score"] if out["label"] == "INJECTION" else 1 - out["score"]
            best = max(best, float(p))
        hit = best >= self.threshold
        return self.result(
            Verdict.BLOCK if hit else Verdict.ALLOW,
            timer,
            stage=stage,  # type: ignore[arg-type]
            reasons=[f"injection.{source}"] if hit else [],
            scores={"injection": best},
        )
