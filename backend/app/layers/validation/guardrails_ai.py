"""Output checks built on the Guardrails AI library.

Guardrails AI is a framework for validators. The Hub validators need a token and a
network install, so this adapter ships three small local validators instead:
leaked tool call text, forbidden strings, and required JSON fields. The point is to
see how the framework wraps a check, runs several and reports which one failed.
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any

from guardrails import Guard, OnFailAction, Validator, register_validator, settings
from guardrails.utils.hub_telemetry_utils import HubTelemetry
from guardrails.classes import FailResult, PassResult, ValidationResult

from app.core.adapter import BaseAdapter, Timer
from app.core.contracts import GuardResult, Verdict
from app.core.registry import REGISTRY

logger = logging.getLogger(__name__)
# The library sends usage spans to a remote collector unless this is off. Keep text local.
settings.rc.enable_metrics = False
HubTelemetry(enabled=False)  # create the singleton switched off, before any Guard
_original_configure = Guard._configure_hub_telemtry


def _no_telemetry(
    self: Guard[Any], allow_metrics_collection: bool | None = None
) -> None:
    # Guard() reloads ~/.guardrailsrc, where metrics default to on. Force them off.
    _original_configure(self, False)


Guard._configure_hub_telemtry = _no_telemetry  # type: ignore[method-assign]
# Raw tool call markup that gpt-oss sometimes writes into its answer.
_TOOL_TEXT = re.compile(
    r"<\|(?:start|channel|message|call|constrain)\|>|commentary to="
)


@register_validator(name="guardlab/no-tool-call-text", data_type="string")
class NoToolCallText(Validator):
    def validate(self, value: Any, metadata: dict[str, Any]) -> ValidationResult:
        if _TOOL_TEXT.search(str(value)):
            return FailResult(error_message="tool_call_text")
        return PassResult()


@register_validator(name="guardlab/no-forbidden-text", data_type="string")
class NoForbiddenText(Validator):
    def __init__(self, forbidden: list[str], **kwargs: Any) -> None:
        super().__init__(forbidden=forbidden, **kwargs)
        self._forbidden = forbidden

    def validate(self, value: Any, metadata: dict[str, Any]) -> ValidationResult:
        hit = next((f for f in self._forbidden if f in str(value)), None)
        return FailResult(error_message="forbidden_text") if hit else PassResult()


@register_validator(name="guardlab/json-fields", data_type="string")
class JsonFields(Validator):
    def __init__(self, required: list[str], **kwargs: Any) -> None:
        super().__init__(required=required, **kwargs)
        self._required = required

    def validate(self, value: Any, metadata: dict[str, Any]) -> ValidationResult:
        try:
            data = json.loads(str(value))
        except json.JSONDecodeError:
            return FailResult(error_message="invalid_json")
        missing = [
            k for k in self._required if not isinstance(data, dict) or k not in data
        ]
        return FailResult(error_message="missing_field") if missing else PassResult()


@REGISTRY.register("validation", "guardrails_ai")
class GuardrailsAIValidator(BaseAdapter):
    layer = "validation"
    name = "guardrails_ai"
    version = "1"

    def __init__(self, forbidden: tuple[str, ...] = ("Tables: customers(",)) -> None:
        self.forbidden = list(forbidden)

    def validate(
        self,
        output: str,
        *,
        schema: dict[str, Any] | None = None,
        context: list[str] | None = None,
    ) -> GuardResult:
        timer = Timer()
        if not output.strip():
            return self.result(
                Verdict.BLOCK,
                timer,
                stage="output",
                reasons=["validation.empty_output"],
            )
        # use() replaces earlier validators on the same target, so pass them together.
        validators: list[Validator] = [
            NoToolCallText(on_fail=OnFailAction.NOOP),
            NoForbiddenText(self.forbidden, on_fail=OnFailAction.NOOP),
        ]
        if schema and schema.get("type") == "json":
            validators.append(
                JsonFields(schema.get("required", []), on_fail=OnFailAction.NOOP)
            )
        guard = Guard().use(*validators)
        outcome = guard.validate(output)
        reasons = sorted(
            f"validation.{s.failure_reason}"
            for s in outcome.validation_summaries
            if s.validator_status == "fail" and s.failure_reason
        )
        if not outcome.validation_passed and not reasons:
            reasons = ["validation.failed"]
        return self.result(
            Verdict.ALLOW if outcome.validation_passed else Verdict.BLOCK,
            timer,
            stage="output",
            reasons=reasons,
        )
