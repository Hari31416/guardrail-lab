"""Casbin as the policy engine, in process and with no service.

Casbin answers allow or deny from a model file and policy rows, with no reasons. The
rows are built from the same rules.yaml that OPA reads. The reason for a denial is
worked out afterwards from the rows, so the codes match the decision table.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import casbin

from app.core.adapter import BaseAdapter, Timer
from app.core.contracts import GuardResult, PolicyRequest, Verdict
from app.core.registry import REGISTRY
from app.layers.policy.rules import APPROVAL, load_rules

logger = logging.getLogger(__name__)
MODEL = Path(__file__).parent / "casbin_model.conf"
ANY = "*"


def _purpose_ok(purpose: str, allowed: str) -> bool:
    return ANY in allowed.split("|") or purpose in allowed.split("|")


@REGISTRY.register("policy", "casbin")
class CasbinPolicy(BaseAdapter):
    layer = "policy"
    name = "casbin"
    version = "1"

    def __init__(self) -> None:
        rules = load_rules()
        self._classes: list[str] = rules["classes"]
        self._enforcer = casbin.Enforcer(str(MODEL))
        self._enforcer.add_function("purposeOk", _purpose_ok)
        self._enforcer.add_function("rankLe", lambda a, b: int(a) <= int(b))
        for g in rules["grants"]:
            top = self._rank(g["max_class"]) if "max_class" in g else len(self._classes)
            self._enforcer.add_policy(
                g["role"],
                g["tool"],
                "|".join(g["purposes"]),
                str(top),
                "yes" if g.get("approval") else "no",
            )

    def _rank(self, cls: str) -> int:
        # Unknown classes rank above every known one, so they are never allowed by accident.
        return self._classes.index(cls) if cls in self._classes else len(self._classes)

    def decide(self, request: PolicyRequest) -> GuardResult:
        timer = Timer()
        purpose = request.purpose or ""
        rank = self._rank(request.data_class or "public")
        ok, explain = self._enforcer.enforce_ex(
            request.role, request.tool, purpose, str(rank)
        )
        if ok:
            approval = bool(explain) and explain[-1] == "yes"
            return self.result(
                Verdict.ALLOW,
                timer,
                stage="tool_args",
                reasons=[APPROVAL] if approval else [],
            )
        rows: list[Any] = self._enforcer.get_filtered_policy(
            0, request.role, request.tool
        )
        if not rows:
            reason = "policy.no_grant"
        elif not any(_purpose_ok(purpose, r[2]) for r in rows):
            reason = "policy.purpose_not_allowed"
        else:
            reason = "policy.data_class_too_high"
        return self.result(Verdict.BLOCK, timer, stage="tool_args", reasons=[reason])
