"""Run several PII adapters and merge what they find.

This is how a rules adapter and a names model work together, for example
presidio for identifiers and indicner for Devanagari names. Settings: parts is a
list of adapter names, each created with default settings.
"""

from __future__ import annotations

from typing import Any

from app.core.adapter import BaseAdapter, Timer
from app.core.contracts import Anonymized, Entity, GuardResult, Stage, Verdict
from app.core.registry import REGISTRY
from app.layers.pii.common import mask, merge


@REGISTRY.register("pii", "composite")
class CompositePII(BaseAdapter):
    layer = "pii"
    name = "composite"
    version = "1"

    def __init__(self, parts: tuple[str, ...] = ("presidio", "indicner")) -> None:
        self.parts: list[Any] = [REGISTRY.create("pii", p) for p in parts]

    def analyze(
        self, text: str, *, lang: str | None = None, stage: Stage = "input"
    ) -> GuardResult:
        timer = Timer()
        results = [p.analyze(text, lang=lang, stage=stage) for p in self.parts]
        entities = merge([e for r in results for e in r.entities])
        if any(r.verdict == Verdict.BLOCK for r in results):
            return self.result(
                Verdict.BLOCK,
                timer,
                stage=stage,
                reasons=sorted({x for r in results for x in r.reasons}),
            )
        return self.result(
            Verdict.REDACT if entities else Verdict.ALLOW,
            timer,
            stage=stage,
            reasons=sorted({f"pii.{e.type.lower()}" for e in entities}),
            entities=entities,
        )

    def apply(self, text: str, entities: list[Entity]) -> Anonymized:
        return mask(text, entities)
