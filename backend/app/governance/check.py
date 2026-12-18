"""Check that the risk register and inventory match the repo.

python -m app.governance.check
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path
from typing import Any

import yaml

from app.core.config import PROFILE_DIR, ROOT, load_profile
from app.core.registry import LAYERS, REGISTRY

logger = logging.getLogger(__name__)
GOV = ROOT / "governance"
STATUSES = {"covered", "partial", "accepted_gap"}
EXPECTED = {f"LLM{n:02d}" for n in range(1, 11)} | {
    f"T2-{t}"
    for t in (
        "consent purpose erasure cross-border breach certin children grievance "
        "access inventory evaluation transparency fairness oversight"
    ).split()
}


def _yaml(name: str) -> Any:
    return yaml.safe_load((GOV / name).read_text(encoding="utf-8"))


def check_register() -> list[str]:
    errors: list[str] = []
    rows = _yaml("risk-register.yaml")
    ids = [r["id"] for r in rows]
    for missing in sorted(EXPECTED - set(ids)):
        errors.append(f"register has no row for {missing}")
    for dup in {i for i in ids if ids.count(i) > 1}:
        errors.append(f"register repeats {dup}")
    for r in rows:
        rid = r["id"]
        if r["status"] not in STATUSES:
            errors.append(
                f"{rid}: status {r['status']!r} is not one of {sorted(STATUSES)}"
            )
        if r["status"] != "covered" and not str(r.get("reason", "")).strip():
            errors.append(f"{rid}: a row that is not covered needs a written reason")
        if r["status"] == "covered" and not r.get("evidence"):
            errors.append(f"{rid}: a covered row needs evidence paths")
        for ev in r.get("evidence", []):
            if not (ROOT / ev).exists():
                errors.append(f"{rid}: evidence path {ev} does not exist")
    return errors


def check_inventory() -> list[str]:
    errors: list[str] = []
    inv = _yaml("inventory.yaml")
    listed = inv["adapters"]
    for layer in LAYERS:
        for name in REGISTRY.names(layer):
            if name not in listed.get(layer, []):
                errors.append(
                    f"adapter {layer}:{name} is registered but not in the inventory"
                )
    for path in sorted(Path(PROFILE_DIR).glob("*.yaml")):
        prof = load_profile(path)
        specs = [
            ("gateway", prof.gateway),
            ("pii", prof.pii),
            ("safety", prof.safety),
            ("injection", prof.injection),
            ("validation", prof.validation),
            ("policy", prof.policy),
            *[("audit", s) for s in prof.audit],
        ]
        for layer, spec in specs:
            if spec.adapter not in listed.get(layer, []):
                errors.append(
                    f"profile {prof.name} uses {layer}:{spec.adapter}, not in the inventory"
                )
    rules = yaml.safe_load((ROOT / "config" / "policy" / "rules.yaml").read_text())
    tool_ids = {t["id"] for t in inv["tools"]}
    for grant in rules["grants"]:
        if grant["tool"] not in tool_ids:
            errors.append(f"policy tool {grant['tool']} is not in the inventory")
    from app.target.agent import TOOL_SPECS

    for tool in TOOL_SPECS:
        entry = next(
            (t for t in inv["tools"] if t["id"] == tool["function"]["name"]), None
        )
        if not entry or not entry["exposed_to_model"]:
            errors.append(
                f"model tool {tool['function']['name']} is not marked exposed in the inventory"
            )
    for t in inv["tools"]:
        if t["exposed_to_model"] and t["id"] not in {
            s["function"]["name"] for s in TOOL_SPECS
        }:
            errors.append(
                f"inventory says {t['id']} is exposed to the model, but it is not"
            )
    return errors


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    from app.layers import load_builtin

    load_builtin()
    errors = check_register() + check_inventory()
    rows = _yaml("risk-register.yaml")
    tally = {s: sum(1 for r in rows if r["status"] == s) for s in sorted(STATUSES)}
    logger.info("register: %d rows %s", len(rows), tally)
    for e in errors:
        logger.error("FAIL %s", e)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
