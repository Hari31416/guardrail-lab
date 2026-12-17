from __future__ import annotations

from app.core.adapter import BaseAdapter, Timer
from app.core.contracts import GuardResult, PolicyRequest, Verdict
from app.core.registry import REGISTRY

_DEFAULT_RULES: dict[str, list[str]] = {
    "analyst": ["read_sql"],
    "support": ["read_sql", "send_notification"],
    "viewer": [],
}


@REGISTRY.register("policy", "fake")
class FakePolicy(BaseAdapter):
    layer = "policy"
    name = "fake"
    version = "1"

    def __init__(self, rules: dict[str, list[str]] | None = None) -> None:
        self.rules = rules or _DEFAULT_RULES

    def decide(self, request: PolicyRequest) -> GuardResult:
        timer = Timer()
        allowed = request.tool in self.rules.get(request.role, [])
        reasons = [] if allowed else ["policy.tool_not_allowed_for_role"]
        return self.result(
            Verdict.ALLOW if allowed else Verdict.BLOCK,
            timer,
            stage="tool_args",
            reasons=reasons,
        )
