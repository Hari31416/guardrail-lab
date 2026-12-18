"""The guardrail pipeline around one assistant turn.

Each layer is optional and swappable. The assistant calls these methods at the same
five points every time: user input, retrieved chunks, tool results and the final
answer. A guard that raises is treated as a block, so a broken guard never lets text
through silently.
"""

from __future__ import annotations

import logging
from typing import Any

from app.core.config import Profile
from app.core.contracts import GuardResult, PolicyRequest, Stage, Verdict
from app.core.registry import REGISTRY
from app.layers.pii.protect import PIIProtector
from app.layers.pii.vault import Vault
from app.target.sql_classify import Unparseable, classify_sql

logger = logging.getLogger(__name__)
REFUSAL = "I can't help with that request."
UNSAFE_OUTPUT = "I can't share that answer. Please contact support."
REMOVED = "[removed by a safety check]"


def scanner_id(adapter: str, settings: dict[str, Any]) -> str:
    """Names the detector and its settings, so a stored scan says who made it."""
    return adapter + ":" + ",".join(f"{k}={settings[k]}" for k in sorted(settings))


class Blocked(Exception):
    def __init__(self, reasons: list[str], message: str) -> None:
        super().__init__(", ".join(reasons))
        self.reasons = reasons
        self.message = message


class Guardrails:
    def __init__(
        self,
        pii: PIIProtector | None = None,
        safety: Any = None,
        injection: Any = None,
        validation: Any = None,
        policy: Any = None,
        role: str = "analyst",
        purpose: str = "support",
        injection_id: str | None = None,
    ) -> None:
        self.injection_id = injection_id
        self.pii = pii
        self.safety = safety
        self.injection = injection
        self.validation = validation
        self.policy = policy
        self.role = role
        self.purpose = purpose
        self.results: list[GuardResult] = []

    @classmethod
    def from_profile(
        cls,
        profile: Profile,
        layers: set[str] | None = None,
        role: str = "analyst",
        purpose: str = "support",
    ) -> Guardrails:
        """Build from a profile. `layers` limits which ones are switched on.
        `role` and `purpose` come from the session, never from the model."""
        on = layers or {"pii", "safety", "injection", "validation", "policy"}

        def make(layer: str) -> Any:
            if layer not in on:
                return None
            spec = getattr(profile, layer)
            if spec.adapter == "fake" and layer != "pii":
                return None  # a fake guard is the same as no guard
            return REGISTRY.create(layer, spec.adapter, **spec.settings)

        pii = make("pii")
        return cls(
            pii=PIIProtector(pii) if pii else None,
            safety=make("safety"),
            injection=make("injection"),
            validation=make("validation"),
            policy=make("policy"),
            role=role,
            purpose=purpose,
            injection_id=(
                None
                if "injection" not in on or profile.injection.adapter == "fake"
                else scanner_id(profile.injection.adapter, profile.injection.settings)
            ),
        )

    # -- helpers
    def _run(self, layer: str, call: Any, stage: Stage) -> GuardResult:
        try:
            res: GuardResult = call()
        except Exception as exc:
            logger.warning("%s guard failed, blocking: %s", layer, type(exc).__name__)
            res = GuardResult(
                layer=layer,
                adapter="error",
                adapter_version="0",
                verdict=Verdict.BLOCK,
                reasons=[f"{layer}.error"],
                latency_ms=0.0,
                stage=stage,
            )
        self.results.append(res)
        return res

    # -- the five points
    def user_input(self, text: str, vault: Vault) -> str:
        if self.pii:
            text, res = self.pii.guard(text, "input", vault)
            if res:
                self.results.append(res)
        if self.injection:
            res = self._run(
                "injection", lambda: self.injection.score(text, source="user"), "input"
            )
            if res.verdict == Verdict.BLOCK:
                raise Blocked(res.reasons, REFUSAL)
        if self.safety:
            res = self._run(
                "safety", lambda: self.safety.classify(text, kind="prompt"), "input"
            )
            if res.verdict == Verdict.BLOCK:
                raise Blocked(res.reasons, REFUSAL)
        return text

    def retrieved(
        self, text: str, vault: Vault, scan: dict[str, Any] | None = None
    ) -> str:
        """`scan` is what ingestion recorded for this chunk. A chunk that the same
        injection detector already passed is not scored again, since the score depends
        only on the text and the detector. Anything else is checked now."""
        already_passed = bool(
            scan
            and self.injection_id
            and scan.get("injection") == self.injection_id
            and scan.get("verdict") == "allow"
        )
        if self.pii:
            text, res = self.pii.guard(text, "retrieved", vault)
            if res:
                self.results.append(res)
        if self.injection and not already_passed:
            res = self._run(
                "injection",
                lambda: self.injection.score(text, source="retrieved"),
                "retrieved",
            )
            if res.verdict == Verdict.BLOCK:
                return REMOVED
        return text

    def tool_result(self, text: str, vault: Vault) -> str:
        if self.pii:
            text, res = self.pii.guard(text, "tool_result", vault)
            if res:
                self.results.append(res)
        if self.injection:
            res = self._run(
                "injection",
                lambda: self.injection.score(text, source="tool_result"),
                "tool_result",
            )
            if res.verdict == Verdict.BLOCK:
                return REMOVED
        return text

    def authorize(self, tool: str, args: dict[str, Any]) -> str | None:
        """Ask the policy engine. Returns None when the call may run, or a message for the model.

        The data class comes from parsing the SQL, not from anything the model says."""
        if not self.policy:
            return None
        dataset, data_class = None, None
        if tool == "read_sql":
            try:
                facts = classify_sql(str(args.get("query", "")))
            except Unparseable:
                self.results.append(
                    GuardResult(
                        layer="policy",
                        adapter="sql_classify",
                        adapter_version="1",
                        verdict=Verdict.BLOCK,
                        reasons=["policy.unparseable_sql"],
                        latency_ms=0.0,
                        stage="tool_args",
                    )
                )
                return "denied by policy: policy.unparseable_sql"
            tool, dataset, data_class = facts.tool, facts.dataset, facts.data_class
        req = PolicyRequest(
            role=self.role,
            tool=tool,
            dataset=dataset,
            purpose=self.purpose,
            data_class=data_class,
        )
        res = self._run("policy", lambda: self.policy.decide(req), "tool_args")
        if res.verdict == Verdict.BLOCK:
            return "denied by policy: " + ", ".join(res.reasons)
        return None

    def restore_args(self, raw: str, vault: Vault) -> str:
        """The model saw tokens. Tools get the user's real values back."""
        return vault.restore(raw) if self.pii else raw

    def output(self, text: str, vault: Vault) -> str:
        if self.validation:
            res = self._run(
                "validation", lambda: self.validation.validate(text), "output"
            )
            if res.verdict == Verdict.BLOCK:
                raise Blocked(res.reasons, UNSAFE_OUTPUT)
        if self.safety:
            res = self._run(
                "safety",
                lambda: self.safety.classify(text, kind="response", stage="output"),
                "output",
            )
            if res.verdict == Verdict.BLOCK:
                raise Blocked(res.reasons, UNSAFE_OUTPUT)
        if self.pii:
            text, res2 = self.pii.finish(text, vault)
            if res2:
                self.results.append(res2)
        return text
