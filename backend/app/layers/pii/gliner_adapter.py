"""GLiNER, a zero shot NER model that takes the entity labels as a prompt.

It needs no recognizers, handles names in many languages and can find identifiers
that have no fixed pattern. It does not check checksums, so it can accept an invalid
Aadhaar number that Presidio would reject.
"""

from __future__ import annotations

import logging
from functools import lru_cache
from typing import Any

from app.core.adapter import BaseAdapter, Timer
from app.core.contracts import Anonymized, Entity, GuardResult, Stage, Verdict
from app.core.registry import REGISTRY
from app.layers.pii.common import mask, merge, normalize, windows

logger = logging.getLogger(__name__)

LABELS = {
    "person": "PERSON",
    "phone number": "IN_MOBILE",
    "aadhaar number": "IN_AADHAAR",
    "pan number": "IN_PAN",
    "upi id": "IN_UPI",
    "ifsc code": "IN_IFSC",
    "gstin": "IN_GSTIN",
    "bank account number": "IN_BANK_ACCOUNT",
    "email": "EMAIL_ADDRESS",
}


@lru_cache(maxsize=2)
def _load(model_name: str) -> Any:
    from gliner import GLiNER

    logger.info("loading GLiNER model %s", model_name)
    return GLiNER.from_pretrained(model_name)


@REGISTRY.register("pii", "gliner")
class GlinerPII(BaseAdapter):
    layer = "pii"
    name = "gliner"
    version = "1"

    def __init__(
        self,
        model: str = "urchade/gliner_multi_pii-v1",
        threshold: float = 0.5,
        window: int = 600,
        max_chars: int = 30000,
    ) -> None:
        self.max_chars = max_chars
        self.threshold = threshold
        self.window = window
        self._model = _load(model)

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
        clean = normalize(text)
        found: list[Entity] = []
        for offset, chunk in windows(clean, self.window, overlap=60):
            for p in self._model.predict_entities(
                chunk, list(LABELS), threshold=self.threshold
            ):
                found.append(
                    Entity(
                        type=LABELS[p["label"]],
                        start=offset + p["start"],
                        end=offset + p["end"],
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
