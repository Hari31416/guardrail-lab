"""OPA as the policy engine.

Rego lives in infra/opa/policies/tools.rego and holds no per role rules. This adapter
pushes config/policy/rules.yaml to OPA as data when it starts, then asks OPA for a
decision on each call. Reasons come straight from the Rego rule.
"""

from __future__ import annotations

import logging
from typing import Any

import httpx

from app.core.adapter import BaseAdapter, Timer
from app.core.contracts import GuardResult, PolicyRequest, Verdict
from app.core.registry import REGISTRY
from app.layers.policy.rules import APPROVAL, load_rules

logger = logging.getLogger(__name__)


@REGISTRY.register("policy", "opa")
class OPAPolicy(BaseAdapter):
    layer = "policy"
    name = "opa"
    version = "1"

    def __init__(
        self, url: str = "http://localhost:8181", timeout: float = 5.0
    ) -> None:
        self._http = httpx.Client(base_url=url.rstrip("/"), timeout=timeout)
        self.load()

    def load(self) -> None:
        """Send the rules to OPA. Called at start and again whenever rules.yaml changes."""
        resp = self._http.put("/v1/data/guardrail/rules", json=load_rules())
        resp.raise_for_status()

    def decide(self, request: PolicyRequest) -> GuardResult:
        timer = Timer()
        resp = self._http.post(
            "/v1/data/guardrail/tools/decision",
            json={"input": request.model_dump(exclude_none=True)},
        )
        resp.raise_for_status()
        result: dict[str, Any] | None = resp.json().get("result")
        if result is None:  # undefined means the policy did not answer, so deny
            return self.result(
                Verdict.BLOCK, timer, stage="tool_args", reasons=["policy.no_decision"]
            )
        allowed = bool(result["allow"])
        reasons = list(result["reasons"])
        if allowed and result.get("approval"):
            reasons = [APPROVAL]
        return self.result(
            Verdict.ALLOW if allowed else Verdict.BLOCK,
            timer,
            stage="tool_args",
            reasons=reasons,
        )
