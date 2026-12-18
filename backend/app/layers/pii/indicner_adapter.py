"""IndicNER from AI4Bharat. A names only pass for Indic scripts.

The model was trained on 11 Indian languages, not on English or romanised Hindi.
Text with no Indic characters is skipped without running the model, so combine it
with a rules or English pass, for example through the composite adapter. The model
is gated on Hugging Face, so HF_TOKEN must belong to an account with access.
"""

from __future__ import annotations

import logging
import os
from functools import lru_cache
from typing import Any

from app.core.adapter import BaseAdapter, Timer
from app.core.config import ROOT
from app.core.contracts import Anonymized, Entity, GuardResult, Stage, Verdict
from app.core.registry import REGISTRY
from app.layers.gateway.setup import read_env
from app.layers.pii.common import has_indic_script, mask, merge, normalize, windows

logger = logging.getLogger(__name__)
MODEL = "ai4bharat/IndicNER"
KINDS = {"PER": "PERSON"}  # LOC and ORG are not personal data on their own


@lru_cache(maxsize=1)
def _pipeline(model: str) -> Any:
    from transformers import (
        AutoModelForTokenClassification,
        AutoTokenizer,
        pipeline,
    )

    token = os.environ.get("HF_TOKEN") or read_env(ROOT / ".env").get("HF_TOKEN")
    logger.info("loading %s", model)
    tok = AutoTokenizer.from_pretrained(model, token=token)  # type: ignore[no-untyped-call]
    net = AutoModelForTokenClassification.from_pretrained(model, token=token)
    return pipeline(
        "token-classification",
        model=net,
        tokenizer=tok,
        aggregation_strategy="first",
    )


@REGISTRY.register("pii", "indicner")
class IndicNERPII(BaseAdapter):
    layer = "pii"
    name = "indicner"
    version = "1"

    def __init__(
        self,
        model: str = MODEL,
        threshold: float = 0.6,
        window: int = 300,
        max_chars: int = 30000,
    ) -> None:
        self.max_chars = max_chars
        self.threshold = threshold
        self.window = window
        self._pipe = _pipeline(model)

    def analyze(
        self, text: str, *, lang: str | None = None, stage: Stage = "input"
    ) -> GuardResult:
        timer = Timer()
        if len(text) > self.max_chars:
            # A model pass over huge text is slow, and skipping the tail would leak.
            # Fail closed and let the caller decide.
            return self.result(
                Verdict.BLOCK,
                timer,
                stage=stage,
                reasons=["pii.input_too_long"],
            )
        found: list[Entity] = []
        if has_indic_script(text):
            for offset, chunk in windows(normalize(text), self.window, overlap=40):
                for p in self._pipe(chunk):
                    kind = KINDS.get(str(p["entity_group"]).upper().removeprefix("B-"))
                    if kind and p["score"] >= self.threshold:
                        found.append(
                            Entity(
                                type=kind,
                                start=offset + int(p["start"]),
                                end=offset + int(p["end"]),
                                score=float(p["score"]),
                                detector=self.name,
                            )
                        )
        entities = merge(found)
        return self.result(
            Verdict.REDACT if entities else Verdict.ALLOW,
            timer,
            stage=stage,
            reasons=sorted({f"pii.{e.type.lower()}" for e in entities}),
            entities=entities,
        )

    def apply(self, text: str, entities: list[Entity]) -> Anonymized:
        return mask(text, entities)
