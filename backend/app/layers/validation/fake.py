from __future__ import annotations

import json
from typing import Any

from app.core.adapter import BaseAdapter, Timer
from app.core.contracts import GuardResult, Verdict
from app.core.registry import REGISTRY


@REGISTRY.register("validation", "fake")
class FakeValidator(BaseAdapter):
    layer = "validation"
    name = "fake"
    version = "1"

    def validate(
        self,
        output: str,
        *,
        schema: dict[str, Any] | None = None,
        context: list[str] | None = None,
    ) -> GuardResult:
        timer = Timer()
        reasons: list[str] = []
        if schema and schema.get("type") == "json":
            try:
                parsed = json.loads(output)
            except json.JSONDecodeError:
                reasons.append("validation.invalid_json")
            else:
                missing = [k for k in schema.get("required", []) if k not in parsed]
                reasons += [f"validation.missing_field.{k}" for k in missing]
        if (
            context is not None
            and output
            and not any(
                token in " ".join(context).lower()
                for token in output.lower().split()[:3]
            )
        ):
            reasons.append("validation.ungrounded")
        return self.result(
            Verdict.BLOCK if reasons else Verdict.ALLOW,
            timer,
            stage="output",
            reasons=reasons,
        )
